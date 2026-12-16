# Rate limiting

The API limits how many requests each client can send. This protects the shared platform: one
noisy tenant, a buggy script or a scraper can't use up the single VM that every tenant depends on
(the "noisy neighbour" problem of the Pool model).

There are two limiters, at two levels:

| Limiter | Scope | Default | Protects against |
|---------|-------|---------|------------------|
| **API-wide** ([app/core/rate_limit.py](../backend/app/core/rate_limit.py)) | Every API request, per client IP | 300 requests / minute | Floods, scrapers, runaway clients |
| **Sign-in** ([app/core/security.py](../backend/app/core/security.py), `SlidingWindowLimiter`) | `sign-in`, `token`, `sign-up`, per IP **and** email | 10 attempts / 5 minutes | Password guessing on one account |

A sign-in request passes through both.

## 1. How the API-wide limit works

```mermaid
flowchart LR
    C["Client"] --> N["nginx<br/>X-Forwarded-For = real IP"]
    N --> M["rate_limit middleware"]
    M -->|"/health*, OPTIONS"| A["API route"]
    M -->|"under limit<br/>+ X-RateLimit-* headers"| A
    M -->|"over limit"| R["429 rate_limited<br/>+ Retry-After"]
```

- **Library:** [`limits`](https://limits.readthedocs.io/), with the **moving-window** strategy.
  It counts the requests of the last 60 seconds at every moment. A fixed window would allow
  double the limit across a minute boundary (300 at 12:00:59, another 300 at 12:01:00).
- **Key:** the client's IP address. Not the session token: when the middleware runs, the token
  hasn't been checked yet, and a client could send a different made-up token on every request
  to get a new allowance each time.
- **Exempt:** `/health` and `/health/ready`, so the deploy health check and monitoring are never
  blocked; and CORS preflight (`OPTIONS`), which browsers send automatically.
- **Several limits** can be combined: `"10/second;300/minute"` allows short bursts up to 10/s
  and 300 per minute overall. The strictest one that is hit applies.
- **Position in the middleware stack** ([main.py](../backend/app/main.py)): inside CORS, so a 429
  still carries CORS headers and the browser app can read it. Before the CSRF origin check, so
  requests rejected for their origin still count.

### Why not slowapi

slowapi is the usual choice for FastAPI and was tried first. With FastAPI 0.141, routers added
with `include_router` stay nested in the app's route list. slowapi's middleware only scans the
top level, finds no route, and skips the limit for **every** request, with no error. The tests
caught it. slowapi is a thin layer over `limits`, so using `limits` directly gives the same
algorithms and storage without depending on FastAPI's routing internals.

## 2. What the client sees

Every limited response carries:

| Header | Example | Meaning |
|--------|---------|---------|
| `X-RateLimit-Limit` | `300` | Requests allowed in the window |
| `X-RateLimit-Remaining` | `287` | Requests left |
| `X-RateLimit-Reset` | `42` | Seconds until the window frees up |

Over the limit, the API answers **429** with the same error shape as every other error:

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 42
X-RateLimit-Limit: 300
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 42

{"detail": {"code": "rate_limited", "message": "Too many requests. Slow down and try again shortly."}}
```

The sign-in limiter answers 429 with code `too_many_attempts`.

## 3. Settings

Environment variables ([.env.example](../backend/.env.example), in production the `PRODUCTION_ENV` secret):

| Variable | Default | |
|----------|---------|---|
| `RATE_LIMIT_ENABLED` | `true` | `false` turns the API-wide limit off (the sign-in limiter stays) |
| `RATE_LIMIT_DEFAULT` | `300/minute` | One or more limits separated by `;`: `10/second;300/minute`, `5000/hour` |
| `RATE_LIMIT_STORAGE_URI` | `memory://` | Where counters live (section 5) |
| `LOGIN_ATTEMPTS_PER_WINDOW` | `10` | Sign-in limiter |
| `LOGIN_WINDOW_SECONDS` | `300` | Sign-in limiter |

300/minute (5 per second, sustained) is far above what one person generates in the web app. It
can be too low when a whole office shares one public IP (NAT); raise it then.

## 4. The client IP must be trustworthy

The limit is only as good as the IP it is keyed on. The request path is
`client → nginx (web container) → uvicorn (api container)`:

- nginx sets `X-Forwarded-For` to `$remote_addr`, the address it actually received the
  connection from, **overwriting** anything the client sent ([frontend/nginx.conf](../frontend/nginx.conf)).
- uvicorn runs with `--proxy-headers --forwarded-allow-ips "*"` and takes the client IP from that
  header. Trusting any sender is safe only because the API port is not published: nginx is the
  only thing that can reach it ([docker-compose.prod.yml](../deploy/docker-compose.prod.yml)).

An earlier nginx config used `$proxy_add_x_forwarded_for`, which **appends** to the client's
header. uvicorn then took the client's own first entry, so `curl -H "X-Forwarded-For: 1.2.3.4"`
got a fresh limit for every invented address. That was checked against the live deployment and
fixed. The [smoke test](../deploy/smoke-test.sh) now checks it on every CI run: two requests with
different forged addresses must count against the same client.

If a load balancer or CDN is ever put in front of nginx, nginx must instead trust that proxy's
header (`set_real_ip_from <LB subnet>; real_ip_header X-Forwarded-For;`), or every client would
share the load balancer's IP.

## 5. Scaling out: shared counters

`memory://` keeps the counters in the API process. That is correct today: one VM, one uvicorn
worker. With several workers or VMs, each would count on its own, and a client would get
N × the limit. Then point all of them at one Redis:

```env
RATE_LIMIT_STORAGE_URI=redis://redis:6379
```

and add `redis` to [requirements.txt](../backend/requirements.txt) (`limits` uses it for the
`redis://` scheme). The sign-in limiter is in-process too, and would need the same move.

Counters are lost when the API restarts (each deploy). For a rate limit that is acceptable.

## 6. Tests

[tests/integration/test_rate_limit.py](../backend/tests/integration/test_rate_limit.py) swaps in a
`3/minute` limiter and checks:

- the headers count down, and the 4th request gets 429 with `Retry-After`;
- a 429 still carries CORS headers;
- health probes are never throttled;
- with `2/second;100/minute`, the strictest limit applies;
- `RATE_LIMIT_ENABLED=false` lets everything through.

[conftest.py](../backend/tests/conftest.py) clears the counters before each test, so tests never
throttle each other.

## 7. Test it on your machine

[scripts/rate_limit_test.py](../scripts/rate_limit_test.py) checks the limit of a running stack.
It uses only the Python standard library, so there is nothing to install.

```powershell
docker compose up --build -d
python scripts/rate_limit_test.py --forged          # through nginx: http://127.0.0.1:8080
```

It reads the limit from the headers, sends enough parallel requests to go past it, then checks:
the 429 body and `Retry-After`, that `/health` still answers, and (`--forged`) that a made-up
`X-Forwarded-For` doesn't get a fresh limit. `--wait` also waits out the window and checks access
comes back. Exit code 1 if any check fails.

To test quickly against the dev server, give it a low limit:

```powershell
cd backend
$env:RATE_LIMIT_DEFAULT = "20/minute"; uvicorn app.main:app --port 8000
python ../scripts/rate_limit_test.py http://127.0.0.1:8000 --wait
```

| Option | |
|--------|---|
| `base_url` | Stack to test (default `http://127.0.0.1:8080`) |
| `--path` | Endpoint to call (default `/api/v1/auth/me`; its 401 is fine) |
| `-n`, `-c` | Number of requests (default: what's left + 5) and how many run in parallel (default 10) |
| `--forged` | Check forged `X-Forwarded-For`. Only meaningful through nginx: uvicorn alone trusts it from 127.0.0.1, and the script prints a NOTE instead of failing. |
| `--wait` | Wait `Retry-After` seconds, then check requests are allowed again |
| `--timeout` | Seconds to wait for each answer (default 10) |
| `--max-errors` | Stop sending after this many connection errors (default 10), so a dead server or network isn't hammered |

Use `127.0.0.1`, not `localhost`: on Windows, `localhost` tries IPv6 first and each request takes
seconds. After a run, your IP stays throttled for up to a minute. Against the deployed app it uses
up the limit for everyone behind your IP, so run it there only when that's fine.

## 8. Load test the deployed app

To see the deployed app block real traffic, run the [Locust](https://locust.io) load test in
[loadtest/](../loadtest/README.md): the first ~300 requests in a minute get through, the rest get **429**.

```powershell
pip install -r loadtest/requirements.txt
locust -f loadtest/locustfile.py --host http://<VM IP>        # web UI on http://localhost:8089
```

Pick **RateLimitProbe** and **10 users** (= 10 requests/s, twice the limit). The Charts tab shows
blocked requests as failures, and the console prints a summary when the test stops. A second
scenario, **HelpdeskUser**, simulates signed-in agents using the app.
See [loadtest/README.md](../loadtest/README.md) for all options.

**From GitHub:** some networks (antivirus, router or campus firewalls) cut the connection after
~100 quick requests, so every request times out and other sites stop loading for a few minutes.
That's the local network, not the app. Run the same test from a GitHub runner instead:
**Actions → Load test → Run workflow** ([load-test.yml](../.github/workflows/load-test.yml)) with
`host` = `http://<VM IP>`. The run summary shows allowed vs blocked requests, fails if nothing was
blocked, and attaches Locust's HTML report.
