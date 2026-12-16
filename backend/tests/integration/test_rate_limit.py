import pytest

from app.core import rate_limit
from app.core.rate_limit import RateLimiter


@pytest.fixture
def tight_limit(monkeypatch):
    """Three requests a minute per IP, for this test only."""
    monkeypatch.setattr(rate_limit, "api_limiter", RateLimiter("3/minute"))


async def test_requests_over_the_limit_get_429(anon, tight_limit):
    for remaining in (2, 1, 0):
        response = await anon.get("/api/v1/auth/me")
        assert response.status_code == 401
        assert response.headers["X-RateLimit-Limit"] == "3"
        assert response.headers["X-RateLimit-Remaining"] == str(remaining)

    response = await anon.get("/api/v1/auth/me")
    assert response.status_code == 429
    assert response.json() == {"detail": {"code": "rate_limited", "message": "Too many requests. Slow down and try again shortly."}}
    assert 0 < int(response.headers["Retry-After"]) <= 60


async def test_throttled_responses_keep_cors_headers(anon, tight_limit):
    for _ in range(3):
        await anon.get("/api/v1/auth/me")
    response = await anon.get("/api/v1/auth/me", headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_health_probes_are_never_throttled(anon, tight_limit):
    for _ in range(5):
        assert (await anon.get("/health")).status_code == 200
        assert (await anon.get("/health/ready")).status_code == 200


async def test_the_tightest_of_several_limits_applies(anon, monkeypatch):
    monkeypatch.setattr(rate_limit, "api_limiter", RateLimiter("2/second;100/minute"))
    statuses = [(await anon.get("/api/v1/auth/me")).status_code for _ in range(3)]
    assert statuses == [401, 401, 429]


async def test_disabled_limiter_lets_everything_through(anon, monkeypatch):
    monkeypatch.setattr(rate_limit, "api_limiter", RateLimiter("1/minute", enabled=False))
    for _ in range(3):
        response = await anon.get("/api/v1/auth/me")
        assert response.status_code == 401
        assert "X-RateLimit-Limit" not in response.headers
