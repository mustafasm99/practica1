from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

PASSWORD_MIN = 10
PASSWORD_MAX = 256


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("This field is required")
    return value.strip()


class SignUpRequest(BaseModel):
    """Registers a new company (tenant) and its first administrator."""

    company_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    display_name: str = Field(min_length=1, max_length=200)

    _strip = field_validator("company_name", "display_name")(_not_blank)


class SignInRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    new_password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)


class UserOut(BaseModel):
    id: int
    tenant_id: int
    email: str
    display_name: str
    role: str
    tenant_role: str
    is_active: bool
    create_time: datetime


class TokenOut(BaseModel):
    """For clients that cannot use cookies (mobile, scripts): send as Authorization: Bearer <token>."""

    user: UserOut
    token: str
    token_type: str = "bearer"


class SessionOut(BaseModel):
    id: int
    current: bool
    user_agent: str | None
    create_time: datetime
    last_seen_at: datetime | None
    expires_at: datetime
