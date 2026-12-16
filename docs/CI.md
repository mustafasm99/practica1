# Continuous integration

Every push and pull request to `main` runs [.github/workflows/ci.yml](../.github/workflows/ci.yml).
It lints everything, runs every test suite, then builds the two container images, starts them as
the production stack and tests them end to end. Only images that pass all of that are published,
and only those can be deployed ([CD.md](CD.md)).

```mermaid
flowchart LR
    subgraph L["Lint (parallel)"]
      L1["ruff<br/>backend"]
      L2["Biome + tsc<br/>frontend"]
      L3["hadolint<br/>Dockerfiles"]
      L4["terraform fmt<br/>+ validate"]
      L5["actionlint<br/>+ shellcheck"]
    end
    subgraph T["Test (parallel)"]
      T1["backend unit"]
      T2["backend integration<br/>real PostgreSQL"]
      T3["frontend unit"]
    end
    L --> I
    T --> I
    I["images<br/>build · start prod stack · smoke test"] -->|"push / release only"| G["ghcr.io<br/>helpdesk-api · helpdesk-web"]
    G -->|"workflow_run: success"| CD["CD (cd.yml)"]
```

## 1. Triggers

| Event | Runs | Publishes images |
|-------|------|------------------|
| Push to `main` | Everything | Yes: `sha-<7 chars>`, `main` |
| Pull request to `main` | Everything | No (built and tested, then thrown away) |
| Release (`release.yml` calls CI with `workflow_call`) | Everything | Yes: `1.2.3`, `1.2`, `v1.2.3`, `latest` (not for pre-releases), `sha-<7 chars>` |

A new push to a pull request cancels that PR's running checks. Runs on `main` are never cancelled,
so every commit on `main` has a complete result.

## 2. Jobs

### Lint

| Job | Tool | Checks |
|-----|------|--------|
| Lint backend | [ruff](https://docs.astral.sh/ruff/) | Errors, import order, bugbear, pyupgrade (`E F I B UP`), and formatting (`ruff format --check`). Rules are in [backend/pyproject.toml](../backend/pyproject.toml). |
| Lint frontend | [Biome](https://biomejs.dev/), `tsc` | Lint and formatting (`biome ci`), then a full TypeScript type check |
| Lint Dockerfile | [hadolint](https://github.com/hadolint/hadolint) | Both Dockerfiles; any warning fails |
| Lint Terraform | `terraform fmt`, `terraform validate` | Both stacks (`infra`, `infra/bootstrap`). Runs offline (`init -backend=false`), so it needs no Azure credentials. |
| Lint workflows | [actionlint](https://github.com/rhysd/actionlint) | Syntax, expressions and permissions of every workflow, plus shellcheck on every `run:` script |

### Test

| Job | What |
|-----|------|
| Backend unit tests | `pytest tests/unit`: schemas, security helpers, settings validation |
| Backend integration tests | `pytest tests/integration` against a real **PostgreSQL 17** service container (`TEST_DATABASE_URL`). Each test starts from an empty database migrated with Alembic, so the migrations themselves are tested too. Locally the same tests use a SQLite file. |
| Frontend unit tests | `npm test` |

### Images

Runs only when every lint and test job passed.

1. **Build** `helpdesk-api` and `helpdesk-web` with Docker Buildx. Layers are cached in the
   GitHub Actions cache, so unchanged layers aren't rebuilt.
2. **Start the production stack:** [deploy/docker-compose.prod.yml](../deploy/docker-compose.prod.yml),
   started by the real [deploy.sh](../deploy/deploy.sh), with random passwords and a random `SECRET_KEY`.
   This tests the deployment path itself, not just the images.
3. **Smoke test:** [deploy/smoke-test.sh](../deploy/smoke-test.sh) goes through nginx, like a real
   user: health, sign-up of two companies, tickets, tenant isolation (company B can't see A's
   ticket), usage counters, sign-out, client-side routes, and that a forged `X-Forwarded-For`
   can't escape the rate limit ([RateLimit.md](RateLimit.md)).
4. On failure, the last 100 lines of every container's log are printed.
5. **Publish** to GitHub Container Registry (not for pull requests). The run summary lists every
   tag pushed.

Tags are **immutable** in practice: each `sha-…` tag is built once from one commit and never
overwritten, so CD deploys exactly the bytes that were tested.

## 3. Security of the pipeline

- The workflow's default token is `contents: read`. Only the `images` job gets `packages: write`,
  and only it can push images.
- Pull requests never publish, so code from a PR can't reach the registry.
- No cloud credentials exist in CI. Only CD signs in to Azure, with OIDC ([CD.md §5](CD.md#5-secrets-management)).
- Test data is synthetic and lives only in throwaway containers on the runner (GDPR).

## 4. Run the same checks locally

```powershell
# Backend
cd backend
pip install -r requirements-dev.txt
ruff check . ; ruff format --check .
pytest                                    # unit + integration on SQLite

# Integration tests against PostgreSQL, as CI does
$env:TEST_DATABASE_URL = "postgresql://test:test@localhost:5432/helpdesk_test"
pytest tests/integration

# Frontend
cd ../frontend
npm ci ; npx biome ci . ; npm run typecheck ; npm test

# Terraform
cd ../infra
terraform fmt -check -recursive ; terraform init -backend=false ; terraform validate

# Whole stack + smoke test
cd ..
docker compose up --build -d
bash deploy/smoke-test.sh http://localhost:8080
```

## 5. Troubleshooting

| Problem | Fix |
|---------|-----|
| `ruff format --check` fails | Run `ruff format .` in `backend/` and commit |
| `biome ci` fails | Run `npx biome check --write .` in `frontend/` |
| `terraform fmt` fails | Run `terraform fmt -recursive` in `infra/` |
| Integration tests pass locally but fail in CI | CI uses PostgreSQL, locally it's SQLite. Run them with `TEST_DATABASE_URL` as in section 4. |
| Smoke test fails | Open the **Container logs** step of the `images` job |
| CD didn't start after a green CI | CD only follows CI runs for pushes to `main`, never for pull requests |
