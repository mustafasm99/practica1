from datetime import datetime, timezone

from sqlalchemy import DateTime
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DbBaseModel(SQLModel):
    id: int | None = Field(default=None, primary_key=True)
    create_time: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True), nullable=False)
    update_time: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True), nullable=False)


class TenantModel(DbBaseModel):
    """A row that belongs to one tenant (Pool model: shared schema + tenant_id column).
    TenantController filters every query on tenant_id, so a tenant only ever reads or changes its
    own rows. Deleting the tenant deletes them."""

    tenant_id: int = Field(foreign_key="tenants.id", ondelete="CASCADE", index=True, nullable=False)
