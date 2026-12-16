"""Check the API rate limit of a running Helpdesk stack, from your own machine.

Standard library only: runs with any Python 3.10+, no install needed.

    python scripts/rate_limit_test.py                          # docker compose stack (nginx, :8080)
    python scripts/rate_limit_test.py http://127.0.0.1:8000    # uvicorn dev server
    python scripts/rate_limit_test.py http://<VM IP> --wait    # the deployed app

What it does:
  1. One request to read the limit from the X-RateLimit-* headers.
  2. Sends enough requests (in parallel) to go past the limit, and counts the answers.
  3. Checks the 429 response: body, Retry-After, CORS-friendly error shape.
  4. Checks /health still answers while this client is throttled.
  5. Optional checks:
     --forged   a made-up X-Forwarded-For must not give a fresh limit (meaningful through
                nginx only: uvicorn alone trusts that header from 127.0.0.1)
     --wait     waits Retry-After seconds, then checks requests are allowed again

Exit code 0 when every check passes, 1 otherwise.

Use 127.0.0.1 rather than localhost on Windows: localhost tries IPv6 first and makes each
request take seconds.

Your IP will be throttled for up to a minute afterwards. To test quickly against a local dev
server, start it with a low limit:  RATE_LIMIT_DEFAULT=20/minute uvicorn app.main:app
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field


@dataclass
class Reply:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: str = ""


def send(url: str, headers: dict[str, str] | None = None, timeout: float = 10) -> Reply:
    request = urllib.request.Request(url, headers={"User-Agent": "rate-limit-test", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return Reply(response.status, {k.lower(): v for k, v in response.headers.items()}, response.read().decode(errors="replace"))
    except urllib.error.HTTPError as error:  # 4xx/5xx still carry headers and a body
        return Reply(error.code, {k.lower(): v for k, v in error.headers.items()}, error.read().decode(errors="replace"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        return Reply(0, body=str(getattr(error, "reason", error)))


class Report:
    def __init__(self):
        self.failed = 0

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"  ({detail})" if detail else ""))
        self.failed += not ok
        return ok

    @staticmethod
    def info(text: str) -> None:
        print(f"  ....  {text}")


def remaining(reply: Reply) -> int | None:
    value = reply.headers.get("x-ratelimit-remaining")
    return int(value) if value and value.isdigit() else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the API rate limit of a running stack.", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8080", help="stack to test (default: http://127.0.0.1:8080, the docker compose web app)")
    parser.add_argument("--path", default="/api/v1/auth/me", help="limited endpoint to call (default: /api/v1/auth/me; 401 without a session is fine)")
    parser.add_argument("-n", "--requests", type=int, help="how many requests to send (default: what is left of the limit + 5)")
    parser.add_argument("-c", "--concurrency", type=int, default=10, help="parallel requests (default: 10)")
    parser.add_argument("--forged", action="store_true", help="also check that a forged X-Forwarded-For gets no fresh limit")
    parser.add_argument("--wait", action="store_true", help="after being throttled, wait Retry-After and check access comes back")
    parser.add_argument("--max", type=int, default=5000, help="safety cap on requests sent (default: 5000)")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    url = base + args.path
    report = Report()

    print(f"Rate limit test: {url}\n")

    # 1. Read the limit
    print("1. Current limit")
    first = send(url)
    if first.status == 0:
        print(f"  FAIL  cannot reach {url}: {first.body}")
        return 1
    if not report.check("x-ratelimit-limit" in first.headers, "responses carry X-RateLimit-* headers", f"HTTP {first.status}"):
        print("\n  Is RATE_LIMIT_ENABLED=false, or is this path exempt? Nothing more to test.")
        return 1
    limit, left = int(first.headers["x-ratelimit-limit"]), remaining(first)
    report.info(f"limit {limit} per window, {left} left, window frees up in {first.headers.get('x-ratelimit-reset')} s")

    # 2. Go past it
    total = args.requests if args.requests is not None else (left or 0) + 5
    if total > args.max:
        print(f"\n  {total} requests needed, more than --max {args.max}. Lower the server's RATE_LIMIT_DEFAULT, or raise --max.")
        return 1
    print(f"\n2. Sending {total} requests, {args.concurrency} at a time")
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        replies = list(pool.map(lambda _: send(url), range(total)))
    elapsed = time.perf_counter() - started
    counts = Counter(r.status for r in replies)
    report.info("answers: " + ", ".join(f"{count} x HTTP {status or 'error'}" for status, count in sorted(counts.items())) + f"  in {elapsed:.1f} s")
    throttled = [r for r in replies if r.status == 429]
    allowed = total - len(throttled) - counts.get(0, 0)
    report.check(counts.get(0, 0) == 0, "no connection errors")
    report.check(bool(throttled), "requests over the limit get HTTP 429")
    if left is not None and args.requests is None:
        # Other clients behind the same IP (or earlier runs) may have used some of the window.
        report.check(allowed <= left, f"no more than the {left} remaining requests were allowed", f"{allowed} allowed")

    # 3. The 429 response
    if throttled:
        print("\n3. The 429 response")
        sample = throttled[0]
        try:
            body = json.loads(sample.body)
        except ValueError:
            body = None
        report.check(isinstance(body, dict) and body.get("detail", {}).get("code") == "rate_limited", 'body is {"detail": {"code": "rate_limited", ...}}', sample.body[:120])
        retry = sample.headers.get("retry-after", "")
        report.check(retry.isdigit() and int(retry) > 0, "Retry-After header present", f"Retry-After: {retry or 'missing'}")
        report.check(remaining(sample) == 0, "X-RateLimit-Remaining is 0")

    # 4. Health probes are exempt
    print("\n4. Health probes while throttled")
    health = send(base + "/health")
    report.check(health.status == 200, "/health still answers 200", f"HTTP {health.status}")
    report.check("x-ratelimit-limit" not in health.headers, "/health is not rate limited")

    # 5. Forged X-Forwarded-For
    if args.forged:
        print("\n5. Forged X-Forwarded-For")
        a = send(url, {"X-Forwarded-For": "203.0.113.1"})
        b = send(url, {"X-Forwarded-For": "203.0.113.2"})
        fresh = a.status != 429 or b.status != 429
        if fresh and "uvicorn" in a.headers.get("server", "").lower():
            # No nginx in front: uvicorn trusts X-Forwarded-For from 127.0.0.1 by design.
            print(f"  NOTE  made-up addresses got a fresh limit (HTTP {a.status}, {b.status}), as expected without nginx:")
            report.info("uvicorn alone trusts X-Forwarded-For from 127.0.0.1. Test through nginx (:8080) for a real result.")
        elif not report.check(not fresh, "made-up addresses are still throttled as this client", f"HTTP {a.status}, {b.status}"):
            report.info("The proxy passes the client's X-Forwarded-For on. Check proxy_set_header X-Forwarded-For in frontend/nginx.conf.")

    # 6. Recovery
    if args.wait and throttled:
        wait = int(throttled[-1].headers.get("retry-after", "60") or 60) + 1
        print(f"\n6. Waiting {wait} s for the window to free up")
        time.sleep(wait)
        again = send(url)
        report.check(again.status != 429, "requests are allowed again", f"HTTP {again.status}, {remaining(again)} left")

    print(f"\n{'All checks passed.' if not report.failed else f'{report.failed} check(s) failed.'}")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
