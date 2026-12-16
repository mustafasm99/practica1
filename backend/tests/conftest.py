import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

# Configure before the app (and its settings singleton) is imported; overrides backend/.env.
_TMP = Path(tempfile.mkdtemp(prefix="api-tests-"))
os.environ.update(
    {
        "DATABASE_URL": f"sqlite:///{(_TMP / 'bootstrap.db').as_posix()}",
        "PROJECT_LOGGER_PATH": str(_TMP / "logs"),
        "PROJECT_STATUS": "testing",
        "AUTO_MIGRATE": "false",
        "CORS_ORIGINS": "http://localhost:5173",
        "ADMIN_EMAILS": "admin@example.com",
    }
)

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.core.rate_limit import api_limiter  # noqa: E402
from app.core.security import login_limiter  # noqa: E402
from app.db.engin import database  # noqa: E402
from app.db.migrate import downgrade_to_base, upgrade_to_head  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "correct horse battery"


# Integration tests use a fresh SQLite file per test by default. Set TEST_DATABASE_URL to run
# them against PostgreSQL instead (CI does); that database is wiped before every test.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").replace("postgresql://", "postgresql+asyncpg://", 1)


@pytest.fixture
def db_url(tmp_path) -> str:
    # Sync fixture: Alembic runs its own event loop.
    if TEST_DATABASE_URL:
        downgrade_to_base(TEST_DATABASE_URL)
        upgrade_to_head(TEST_DATABASE_URL)
        return TEST_DATABASE_URL
    url = f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"
    upgrade_to_head(url)
    return url


@pytest.fixture
async def db(db_url):
    await database.rebind(db_url)
    login_limiter.reset()
    await api_limiter.reset()
    yield database
    await database.engine.dispose()


def new_browser() -> httpx.AsyncClient:
    # Each client keeps its own cookie jar: one browser.
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


async def sign_up(c: httpx.AsyncClient, email: str, name: str = "Test", company: str = "Test Co") -> dict:
    """Registers a new company with this user as its administrator."""
    response = await c.post("/api/v1/auth/sign-up", json={"company_name": company, "email": email, "password": PASSWORD, "display_name": name})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
async def anon(db):
    async with new_browser() as c:
        yield c


@pytest.fixture
async def client(db):
    """Signed in as Alice, administrator of tenant Acme."""
    async with new_browser() as c:
        await sign_up(c, "alice@example.com", "Alice", "Acme")
        yield c


@pytest.fixture
async def other(db):
    """Signed in as Bob, administrator of another tenant (Globex), in another browser."""
    async with new_browser() as c:
        await sign_up(c, "bob@example.com", "Bob", "Globex")
        yield c


@asynccontextmanager
async def add_agent(admin: httpx.AsyncClient, email: str, name: str = "Agent"):
    """The admin adds an agent to their tenant; yields the agent and a browser signed in as them."""
    response = await admin.post("/api/v1/tenant/agents", json={"email": email, "display_name": name, "password": PASSWORD})
    assert response.status_code == 201, response.text
    async with new_browser() as browser:
        assert (await browser.post("/api/v1/auth/sign-in", json={"email": email, "password": PASSWORD})).status_code == 200
        yield response.json(), browser
