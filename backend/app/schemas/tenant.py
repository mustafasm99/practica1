from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.auth import PASSWORD_MAX, PASSWORD_MIN


class TenantOut(BaseModel):
    id: int
    name: str
    create_time: datetime


class TenantPatch(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class AgentCreate(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    tenant_role: Literal["admin", "agent"] = "agent"


class AgentPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    tenant_role: Literal["admin", "agent"] | None = None
    is_active: bool | None = None


class UsageOut(BaseModel):
    """Measured service: what one tenant consumes, the basis for pay-per-use billing."""

    tenant_id: int
    tenant_name: str
    agents: int
    tickets_total: int
    tickets_open: int
    tickets_in_progress: int
    tickets_closed: int
    tickets_last_30_days: int
