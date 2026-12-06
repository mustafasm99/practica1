from enum import Enum

from sqlmodel import Field

from app.models.base_model import TenantModel


class TicketStatus(str, Enum):
    open = "open"
    in_progress = "in_progress"
    closed = "closed"


class TicketPriority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Ticket(TenantModel, table=True):
    __tablename__ = "tickets"

    subject: str = Field(max_length=200)
    description: str = Field(default="", max_length=5000)
    status: str = Field(default=TicketStatus.open.value, max_length=16, index=True)
    priority: str = Field(default=TicketPriority.medium.value, max_length=16)
    created_by_id: int | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL")
    assignee_id: int | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL", index=True)
