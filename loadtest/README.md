# Load tests (Locust)

[locustfile.py](locustfile.py) load-tests the Helpdesk API with [Locust](https://locust.io), and
shows whether the rate limit blocks the traffic ([docs/RateLimit.md](../docs/RateLimit.md)).

## Run it

```powershell
python -m venv loadtest/.venv
loadtest/.venv/Scripts/activate                  # Linux/macOS: source loadtest/.venv/bin/activate
pip install -r loadtest/requirements.txt

locust -f loadtest/locustfile.py --host http://<VM IP>
```

Open **http://localhost:8089**, pick a scenario, set the number of users, press **Start**.

| Scenario | What it does | Needs |
|----------|--------------|-------|
| **RateLimitProbe** | Each user sends 1 request/s to `GET /api/v1/auth/me`. **Users = requests per second.** | Nothing. Writes nothing. |
| **HelpdeskUser** | A signed-in agent: lists tickets, opens one, notifications, profile, usage. Every 1–3 s per user. | An existing account: `LOCUST_EMAIL`, `LOCUST_PASSWORD`. `LOCUST_WRITE=1` also creates tickets (real data). |

```powershell
$env:LOCUST_EMAIL = "you@example.com"; $env:LOCUST_PASSWORD = "..."
locust -f loadtest/locustfile.py --host http://<VM IP>
```

## Does it block me?

The API allows **300 requests per minute per IP** (5/s), and all Locust users share your IP.

- RateLimitProbe with **10 users** (10 req/s): about 300 requests get through, then the rest get
  **429** until the minute frees up. With 4 users (4 req/s) nothing is ever blocked.
- In the web UI, **Charts** shows two lines: requests per second, and failures per second = the
  blocked ones. **Failures** lists them as `429 rate limited`.
- When the test stops, the console prints a summary:

```
=== Rate limit summary ===
  requests sent        700
  not blocked          300
  blocked (429)        400
  status codes         {'429': 400, '401': 300}
  limit (header)       300 per window
  first 429            after 30.1 s, 300 requests in
  Retry-After          1-30 s
  => the rate limit BLOCKED the traffic
```

`401` on the probe is normal: it calls `/auth/me` without signing in, which the rate limit still
counts.

## Without the web UI

```powershell
locust -f loadtest/locustfile.py --host http://<VM IP> --headless -u 10 -r 10 -t 70s --only-summary RateLimitProbe
```

| Option / variable | |
|-------------------|---|
| `-u 10 -r 10` | 10 users, all started in the first second |
| `-t 70s` | Stop after 70 s (a bit more than one rate-limit window) |
| `--html report.html` | Save Locust's report with charts |
| `LOCUST_SUMMARY=summary.json` | Also save the rate limit summary as JSON |
| `LOCUST_EXPECT_429=1` | Exit 0 only if something was blocked (for CI). Without it Locust exits 1 when any request failed, 429s included. |

## If every request times out

Some networks (antivirus, router or campus firewalls) cut the connection after ~100 quick
requests to one server. You then see ~99 answers, then only `ConnectTimeout` errors, and other
websites stop loading for a few minutes too. That's your network, not the app. Run the same test
from GitHub instead: **Actions → Load test → Run workflow**, with `host` = `http://<VM IP>`
([load-test.yml](../.github/workflows/load-test.yml)). The run summary shows the result, and the
HTML report is attached to the run.

Your IP stays throttled for up to a minute after a test. Against the deployed app that also
affects anyone else behind the same IP.
