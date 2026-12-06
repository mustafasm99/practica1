"""Unit tests: password and token helpers, the sign-in rate limiter and the same-origin check."""

import pytest
from starlette.requests import Request

from app.core.errors import AppError
from app.core.security import SlidingWindowLimiter, _is_same_origin, bearer_token, hash_password, hash_token, new_session_token, verify_password


def request_with(headers: dict[str, str]) -> Request:
    return Request({"type": "http", "method": "POST", "path": "/", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]})


def test_password_hash_verifies_only_the_right_password():
    stored = hash_password("correct horse battery")
    assert stored != "correct horse battery" and stored.startswith("$argon2id$")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong horse battery", stored)


def test_unknown_user_and_broken_hash_never_verify():
    assert not verify_password("anything", None)
    assert not verify_password("anything", "not-a-hash")


def test_session_token_is_random_and_only_its_hash_is_stored():
    token, stored = new_session_token()
    other, _ = new_session_token()
    assert token != other and len(token) >= 40
    assert stored == hash_token(token) and token not in stored and len(stored) == 64


@pytest.mark.parametrize(
    ("header", "expected"),
    [("Bearer abc123", "abc123"), ("bearer abc123", "abc123"), ("Basic abc123", None), ("Bearer ", None), ("", None)],
)
def test_bearer_token(header, expected):
    assert bearer_token(request_with({"Authorization": header} if header else {})) == expected


def test_limiter_blocks_after_the_limit_per_key():
    limiter = SlidingWindowLimiter(attempts=3, window_seconds=60)
    for _ in range(3):
        limiter.check("1.2.3.4|alice")
    with pytest.raises(AppError) as blocked:
        limiter.check("1.2.3.4|alice")
    assert blocked.value.status_code == 429
    limiter.check("1.2.3.4|bob")  # other keys are not affected
    limiter.reset()
    limiter.check("1.2.3.4|alice")


@pytest.mark.parametrize(
    ("origin", "host", "same"),
    [
        ("http://localhost:8080", "localhost:8080", True),
        ("http://LOCALHOST:8080", "localhost:8080", True),
        ("http://localhost:9999", "localhost:8080", False),
        ("https://evil.example", "localhost:8080", False),
        ("null", "localhost:8080", False),
    ],
)
def test_same_origin(origin, host, same):
    assert _is_same_origin(request_with({"Host": host}), origin) is same
