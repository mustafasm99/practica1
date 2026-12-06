from datetime import datetime

from pydantic import BaseModel, Field

from app.models.ticket_model import TicketPriority, TicketStatus


class TicketCreate(BaseModel):
    # No tenant_id here on purpose: it always comes from the signed-in user.
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    priority: TicketPriority = TicketPriority.medium
    assignee_id: int | None = None


class TicketPatch(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assignee_id: int | None = None


class TicketOut(BaseModel):
    id: int
    tenant_id: int
    subject: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    created_by_id: int | None
    assignee_id: int | None
    create_time: datetime
    update_time: datetime


class NotificationOut(BaseModel):
    id: int
    ticket_id: int | None
    message: str
    read_at: datetime | None
    create_time: datetime
