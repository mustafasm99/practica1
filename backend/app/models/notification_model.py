from datetime import datetime

from sqlalchemy import DateTime
from sqlmodel import Field

from app.models.base_model import TenantModel


class Notification(TenantModel, table=True):
    """An in-app message for one agent, e.g. "ticket #3 was assigned to you"."""

    __tablename__ = "notifications"

    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE", index=True)
    ticket_id: int | None = Field(default=None, foreign_key="tickets.id", ondelete="CASCADE")
    message: str = Field(max_length=300)
    read_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
