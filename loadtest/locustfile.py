"""Load tests for the Helpdesk SaaS with Locust (https://locust.io).

    pip install -r loadtest/requirements.txt
    locust -f loadtest/locustfile.py --host http://<VM IP>        # then open http://localhost:8089

Pick a scenario (user class) in the web UI:

  RateLimitProbe  Does the API block me? Each simulated user sends 1 request/s to GET /api/v1/auth/me.
                  The limit is 300/minute per IP (5/s) and every Locust user shares your IP, so
                  10 users = 10 req/s: ~300 requests get through each minute, the rest get 429.
                  Needs no account and writes nothing.

  HelpdeskUser    A signed-in agent browsing: tickets, a ticket, notifications, usage, profile.
                  Needs an existing account:  LOCUST_EMAIL, LOCUST_PASSWORD  (environment variables).
                  Read-only unless LOCUST_WRITE=1, which also creates tickets (real data!).

How results show up:
  - 429 (rate limited) is reported as a FAILURE named "429 rate limited", so the Charts tab shows
    allowed requests and blocked requests as two lines, and the Failures tab counts the blocks.
  - 401 on the probe endpoint is expected (no session) and counts as success.
  - When the test stops, the console prints a summary: status codes, when the first 429 came, and
    the Retry-After the API asked for. Set LOCUST_SUMMARY=file.json to also save it as JSON.
  - Set LOCUST_EXPECT_429=1 to exit 0 only if the API blocked something (for CI). Without it, Locust
    exits 1 whenever any request failed, 429s included.

Your network may cut the connection after ~100 quick requests (some home, campus and antivirus
firewalls do). If every request suddenly times out and other sites stop loading too, run it from
GitHub instead: Actions -> Load test.
"""

import json
import os
import threading
import time
from collections import Counter

from locust import HttpUser, between, constant_throughput, events, tag, task
from locust.exception import StopUser

PROBE_PATH = "/api/v1/auth/me"
RATE_LIMITED = "429 rate limited"


# ---------------------------------------------------------------- results ----


class Results:
    """Status codes of every request, across all users, for the summary at the end."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.started = time.monotonic()
        self.statuses: Counter[str] = Counter()
        self.first_429_after: float | None = None
        self.requests_before_first_429: int | None = None
        self.retry_after: set[str] = set()
        self.limit_header: str | None = None

    def record(self, response) -> None:
        with self.lock:
            code = getattr(response, "status_code", 0) or 0  # 0: connection error or timeout
            self.statuses[str(code) if code else "no answer"] += 1
            if not code:
                return
            self.limit_header = response.headers.get("X-RateLimit-Limit", self.limit_header)
            if response.status_code == 429:
                if self.first_429_after is None:
                    self.first_429_after = time.monotonic() - self.started
                    self.requests_before_first_429 = sum(self.statuses.values()) - 1
                if response.headers.get("Retry-After"):
                    self.retry_after.add(response.headers["Retry-After"])

    def summary(self) -> dict:
        total = sum(self.statuses.values())
        blocked = self.statuses.get("429", 0)
        return {
            "requests": total,
            "blocked_429": blocked,
            "not_blocked": total - blocked - self.statuses.get("no answer", 0),
            "no_answer": self.statuses.get("no answer", 0),
            "status_codes": dict(self.statuses.most_common()),
            "rate_limit": self.limit_header,
            "first_429_after_seconds": None if self.first_429_after is None else round(self.first_429_after, 1),
            "requests_before_first_429": self.requests_before_first_429,
            "retry_after_seen": sorted(self.retry_after, key=int),
        }


results = Results()


@events.test_start.add_listener
def _on_start(environment, **_kwargs):
    results.reset()


@events.request.add_listener
def _on_request(response=None, **_kwargs):
    results.record(response)


@events.test_stop.add_listener
def _on_stop(environment, **_kwargs):
    data = results.summary()
    if not data["requests"]:
        print("\n=== Rate limit summary: no requests were sent (did Locust fail to start? see the errors above) ===")
        return
    print("\n=== Rate limit summary ===")
    print(f"  requests sent        {data['requests']}")
    print(f"  not blocked          {data['not_blocked']}")
    print(f"  blocked (429)        {data['blocked_429']}")
    if data["no_answer"]:
        print(f"  no answer            {data['no_answer']}   <- server or your network stopped answering")
    print(f"  status codes         {data['status_codes']}")
    print(f"  limit (header)       {data['rate_limit']} per window")
    if data["first_429_after_seconds"] is not None:
        print(f"  first 429            after {data['first_429_after_seconds']} s, {data['requests_before_first_429']} requests in")
        seen = data["retry_after_seen"]
        print(f"  Retry-After          {seen[0]}-{seen[-1]} s" if len(seen) > 1 else f"  Retry-After          {seen[0] if seen else 'missing'} s")
        print("  => the rate limit BLOCKED the traffic")
    else:
        print("  => nothing was blocked (send faster than the limit: more users)")
    if path := os.environ.get("LOCUST_SUMMARY"):
        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
    if os.environ.get("LOCUST_EXPECT_429") == "1":
        # 429s are failures in the stats, which would make Locust exit 1. Here they are the goal.
        environment.process_exit_code = 0 if data["blocked_429"] else 1


def check(response, expected: tuple[int, ...]) -> None:
    """Marks a catch_response request: 429 is a failure of its own, so blocks are easy to count."""
    if response.status_code == 429:
        response.failure(RATE_LIMITED)
    elif response.status_code in expected:
        response.success()
    else:
        response.failure(f"HTTP {response.status_code}")


# -------------------------------------------------------------- scenarios ----


class RateLimitProbe(HttpUser):
    """1 request/s per user to an endpoint that needs no account. Users = requests per second."""

    wait_time = constant_throughput(1)
    weight = 1

    @task
    def probe(self):
        with self.client.get(PROBE_PATH, name="/auth/me (probe)", catch_response=True) as response:
            check(response, (401, 200))


class HelpdeskUser(HttpUser):
    """A signed-in agent using the app. Signs in once (shared by all users): the sign-in endpoint
    allows only 10 attempts per 5 minutes per email, so one sign-in per simulated user would be
    blocked by that limit instead of measuring the API."""

    wait_time = between(1, 3)
    weight = 1

    _token: str | None = None
    _token_lock = threading.Lock()

    def on_start(self):
        email, password = os.environ.get("LOCUST_EMAIL"), os.environ.get("LOCUST_PASSWORD")
        if not email or not password:
            print("HelpdeskUser needs LOCUST_EMAIL and LOCUST_PASSWORD (an existing account). Stopping this user.")
            raise StopUser()
        with HelpdeskUser._token_lock:
            if HelpdeskUser._token is None:
                with self.client.post("/api/v1/auth/token", json={"email": email, "password": password}, name="/auth/token", catch_response=True) as response:
                    check(response, (200,))
                    if response.status_code != 200:
                        raise StopUser()
                    HelpdeskUser._token = response.json()["token"]
        self.client.headers["Authorization"] = f"Bearer {HelpdeskUser._token}"
        self.ticket_ids: list[int] = []

    def get(self, path: str, name: str):
        with self.client.get(path, name=name, catch_response=True) as response:
            check(response, (200,))
            return response

    @task(5)
    def list_tickets(self):
        response = self.get("/api/v1/tickets", "/tickets")
        if response.status_code == 200:
            body = response.json()
            items = body.get("data", []) if isinstance(body, dict) else []
            self.ticket_ids = [t["id"] for t in items if isinstance(t, dict) and "id" in t][:20]

    @task(3)
    def open_ticket(self):
        if self.ticket_ids:
            ticket_id = self.ticket_ids[int(time.time() * 1000) % len(self.ticket_ids)]
            self.get(f"/api/v1/tickets/{ticket_id}", "/tickets/{id}")

    @task(2)
    def notifications(self):
        self.get("/api/v1/notifications", "/notifications")

    @task(1)
    def profile(self):
        self.get("/api/v1/auth/me", "/auth/me")

    @task(1)
    def usage(self):
        with self.client.get("/api/v1/tenant/usage", name="/tenant/usage", catch_response=True) as response:
            check(response, (200, 403))  # 403 for agents: usage is for tenant admins

    @tag("write")
    @task(1)
    def create_ticket(self):
        if os.environ.get("LOCUST_WRITE") != "1":
            return
        payload = {"subject": f"Load test {time.strftime('%H:%M:%S')}", "description": "Created by Locust", "priority": "low"}
        with self.client.post("/api/v1/tickets", json=payload, name="/tickets", catch_response=True) as response:
            check(response, (201, 200))
