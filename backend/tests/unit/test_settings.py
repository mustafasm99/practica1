"""Unit tests: building the database URL and the production safety checks."""

import pytest
from pydantic import ValidationError

from app.core.settings import BASE_DIR, Settings


def make(**values) -> Settings:
    # Ignore the environment and .env so each test only sees its own values.
    return Settings(_env_file=None, **{"DATABASE_URL": None, **values})


def test_relative_sqlite_path_is_under_the_backend_folder():
    assert make(DATABASE_NAME="data/app.db").database_url == f"sqlite+aiosqlite:///{(BASE_DIR / 'data/app.db').as_posix()}"


def test_plain_urls_get_async_drivers():
    assert make(DATABASE_URL="postgresql://u:p@db:5432/app").database_url == "postgresql+asyncpg://u:p@db:5432/app"
    assert make(DATABASE_URL="postgres://u:p@db/app").database_url == "postgresql+asyncpg://u:p@db/app"


def test_postgres_parts_are_escaped():
    settings = make(DATABASE_TYPE="postgres", DATABASE_USERNAME="app", DATABASE_PASSWORD="p@ss/word:1", DATABASE_HOST="db", DATABASE_PORT=5432, DATABASE_NAME="helpdesk")
    assert settings.database_url == "postgresql+asyncpg://app:p%40ss%2Fword%3A1@db:5432/helpdesk"


def test_postgres_parts_are_required():
    with pytest.raises(ValueError, match="DATABASE_PASSWORD"):
        _ = make(DATABASE_TYPE="postgres", DATABASE_USERNAME="app").database_url


def test_lists_are_read_from_comma_separated_text():
    settings = make(CORS_ORIGINS="https://a.example, https://b.example", ADMIN_EMAILS="Ops@Example.com,")
    assert settings.CORS_ORIGINS == ["https://a.example", "https://b.example"]
    assert settings.ADMIN_EMAILS == ["ops@example.com"]


@pytest.mark.parametrize(
    "values",
    [
        {"SECRET_KEY": "too-short", "SESSION_COOKIE_SECURE": True},
        {"SECRET_KEY": "x" * 48, "SESSION_COOKIE_SECURE": False},
        {"SECRET_KEY": "x" * 48, "SESSION_COOKIE_SECURE": True, "CORS_ORIGINS": "*"},
    ],
)
def test_production_refuses_unsafe_settings(values):
    with pytest.raises(ValidationError):
        make(PROJECT_STATUS="production", **values)


def test_production_accepts_safe_settings():
    assert make(PROJECT_STATUS="production", SECRET_KEY="x" * 48, SESSION_COOKIE_SECURE=True).PROJECT_STATUS.value == "production"
