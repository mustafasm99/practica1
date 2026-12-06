# Helpdesk SaaS — Backend

FastAPI + SQLModel + Alembic, built on
[fastapi_template](https://github.com/mustafasm99/fastapi_template).

One API service (a modular monolith) that implements the core of the project:
multi-tenant support tickets with **Pool isolation** (shared schema plus a `tenant_id`
column on every tenant table).

## How isolation works

- Signing up registers a **company (tenant)** and makes the user its administrator.
- Every tenant table extends `TenantModel` (`tenant_id` column).
- Every controller for tenant data extends `TenantController`, which:
  - adds `WHERE tenant_id = <signed-in user's tenant>` to every get, list and count;
  - sets `tenant_id` from the session on create, ignoring any value in the body.
- Another tenant's resource returns **404, not 403**, so ids cannot be probed.
- Isolation tests: [tests/test_tickets.py](tests/test_tickets.py) and [tests/test_tenant.py](tests/test_tenant.py).

## Roles

| Role | Who | Can |
|------|-----|-----|
| agent (`tenant_role=agent`) | Support agent of a company | Work on the company's tickets; read notifications |
| tenant admin (`tenant_role=admin`) | Whoever registered the company, or a promoted agent | Everything an agent can do, plus add, promote and deactivate agents, rename the company, see usage |
| platform operator (`role=admin`) | Emails listed in `ADMIN_EMAILS` | See every tenant's usage (billing) |

## API (`/docs` for the full Swagger)

| Method | Path | Who | What |
|--------|------|-----|------|
| POST | `/api/v1/auth/sign-up` | anyone | Register a company + its admin (`company_name`, `email`, `password`, `display_name`) |
| POST | `/api/v1/auth/sign-in` | anyone | Sign in (session cookie) |
| POST | `/api/v1/auth/token` | anyone | Sign in, get a bearer token |
| POST | `/api/v1/auth/sign-out` | signed in | End the session |
| GET | `/api/v1/auth/me` | signed in | Current user |
| GET | `/api/v1/tenant` | signed in | My company |
| PATCH | `/api/v1/tenant` | tenant admin | Rename it |
| GET | `/api/v1/tenant/agents` | signed in | Colleagues (to assign tickets) |
| POST | `/api/v1/tenant/agents` | tenant admin | Add an agent |
| PATCH | `/api/v1/tenant/agents/{id}` | tenant admin | Change role / deactivate |
| GET | `/api/v1/tenant/usage` | tenant admin | Usage of my company |
| GET | `/api/v1/tickets` | signed in | List (`status`, `priority`, `assignee_id`, `mine`, `page`, `per_page`) |
| POST | `/api/v1/tickets` | signed in | Open a ticket (`subject`, `description`, `priority`, `assignee_id`) |
| GET / PATCH / DELETE | `/api/v1/tickets/{id}` | signed in | Read, update / assign / close, delete |
| GET | `/api/v1/notifications` | signed in | My notifications (`unread=true`) |
| POST | `/api/v1/notifications/{id}/read`, `/read-all` | signed in | Mark as read |
| GET | `/api/v1/admin/usage` | platform operator | Usage of every tenant |
| GET | `/health`, `/health/ready` | anyone | Liveness / readiness |

Assigning a ticket to someone else creates a notification for that agent. Notifications
stay within the agent's own tenant.

## Run

With Docker (API + PostgreSQL), from the repository root:

    docker compose up --build        # http://localhost:8000/docs

Locally (SQLite, Python 3.12+):

    cd backend
    python -m venv .venv
    .venv\Scripts\activate           # Linux/macOS: source .venv/bin/activate
    pip install -r requirements-dev.txt
    uvicorn app.main:app --reload    # migrations run on startup

Tests and lint (the same checks CI runs):

    pytest tests/unit -q          # no database
    pytest tests/integration -q   # the API end to end, on a temporary SQLite file
    ruff check . && ruff format --check .

CI runs the integration tests against PostgreSQL. To do the same locally:

    docker run -d --name test-pg -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=helpdesk_test -p 55432:5432 postgres:17-alpine
    TEST_DATABASE_URL=postgresql://test:test@localhost:55432/helpdesk_test pytest tests/integration -q

New table? Add the model, import it in `app/models/__init__.py`, then
`alembic revision --autogenerate -m "..."`.

## Out of scope for now (see the main readME)

Splitting into microservices, an API gateway, a message broker for notifications,
PostgreSQL Row-Level Security, the Bridge (schema-per-tenant) model, and
Prometheus/Grafana metering. The code is laid out so each can be added later:
for example, RLS can back up `TenantController` without changing the API.
