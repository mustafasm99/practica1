"""API-wide rate limit per client IP, built on the `limits` library (moving window).

Keyed by IP, not by session token: a token in the request is unverified at this point, so keying
on it would let a client dodge the limit by sending a fresh made-up token each time. The client IP
comes from uvicorn's --proxy-headers: the X-Forwarded-For that nginx (frontend/nginx.conf) sets to
the address it saw, overwriting anything the client sent.

Health probes are exempt. Sign-in also has its own stricter per-email limiter in app.core.security.

Not slowapi: its middleware cannot see routes nested by FastAPI's include_router and silently
limits nothing."""

import math
import time

from fastapi import Request, status
from fastapi.responses import JSONResponse
from limits import RateLimitItem, parse_many
from limits.aio.storage import Storage
from limits.aio.strategies import MovingWindowRateLimiter
from limits.storage import storage_from_string

from app.core.settings import settings
from app.logger.logger import logger

EXEMPT_PATHS = ("/health",)  # load balancer and orchestrator probes


class RateLimiter:
    def __init__(self, limits: str, storage_uri: str = "memory://", enabled: bool = True):
        self.limits: list[RateLimitItem] = parse_many(limits)
        self.storage: Storage = storage_from_string(storage_uri if storage_uri.startswith("async+") else f"async+{storage_uri}")
        self.strategy = MovingWindowRateLimiter(self.storage)
        self.enabled = enabled

    async def hit(self, key: str) -> tuple[bool, dict[str, str]]:
        """Counts one request for key. Returns (allowed, headers describing the tightest limit)."""
        tightest = None
        for item in self.limits:
            allowed = await self.strategy.hit(item, "api", key)
            stats = await self.strategy.get_window_stats(item, "api", key)
            if not allowed or tightest is None or stats.remaining < tightest[1].remaining:
                tightest = (item, stats)
            if not allowed:
                break
        item, stats = tightest
        reset_in = max(1, math.ceil(stats.reset_time - time.time()))
        headers = {"X-RateLimit-Limit": str(item.amount), "X-RateLimit-Remaining": str(stats.remaining), "X-RateLimit-Reset": str(reset_in)}
        if not allowed:
            headers["Retry-After"] = str(reset_in)
        return allowed, headers

    async def reset(self) -> None:
        await self.storage.reset()


api_limiter = RateLimiter(settings.RATE_LIMIT_DEFAULT, settings.RATE_LIMIT_STORAGE_URI, settings.RATE_LIMIT_ENABLED)


async def rate_limit(request: Request, call_next):
    limiter = api_limiter  # looked up per request so tests can swap it
    if not limiter.enabled or request.method == "OPTIONS" or request.url.path.startswith(EXEMPT_PATHS):
        return await call_next(request)
    allowed, headers = await limiter.hit(request.client.host if request.client else "unknown")
    if not allowed:
        logger.warning("Rate limit hit on %s %s", request.method, request.url.path)
        # Same body shape as every other error (app.core.errors).
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": {"code": "rate_limited", "message": "Too many requests. Slow down and try again shortly."}},
            headers=headers,
        )
    response = await call_next(request)
    response.headers.update(headers)
    return response
