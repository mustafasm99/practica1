from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.controller.base_controller import TenantController
from app.core.errors import AppError
from app.models.auth.user_model import User
from app.models.notification_model import Notification
from app.models.ticket_model import Ticket
from app.schemas.ticket import TicketCreate, TicketPatch


class TicketController(TenantController[Ticket]):
    entity = "ticket"

    def __init__(self, session: AsyncSession, user: User):
        super().__init__(Ticket, session, user)

    async def _check_assignee(self, assignee_id: int | None) -> None:
        """An assignee must be an active agent of the same tenant."""
        if assignee_id is None:
            return
        found = (await self.session.execute(select(User.id).where(User.id == assignee_id, User.tenant_id == self.user.tenant_id, User.is_active.is_(True)))).first()
        if found is None:
            raise AppError("assignee_not_found", "The assignee must be an active agent of your company")

    def _notify_assignee(self, ticket: Ticket) -> None:
        # Nobody needs to be told about a ticket they assigned to themselves.
        if ticket.assignee_id is not None and ticket.assignee_id != self.user.id:
            self.session.add(
                Notification(
                    tenant_id=ticket.tenant_id,
                    user_id=ticket.assignee_id,
                    ticket_id=ticket.id,
                    message=f'{self.user.display_name} assigned you ticket #{ticket.id}: "{ticket.subject}"'[:300],
                )
            )

    async def open_ticket(self, data: TicketCreate) -> Ticket:
        await self._check_assignee(data.assignee_id)
        ticket = await self.create(Ticket(**data.model_dump(mode="json"), tenant_id=self.user.tenant_id, created_by_id=self.user.id))
        if ticket.assignee_id is not None:
            self._notify_assignee(ticket)
            await self.session.commit()
        return ticket

    async def edit(self, ticket: Ticket, data: TicketPatch) -> Ticket:
        changes: dict[str, Any] = data.model_dump(mode="json", exclude_unset=True)
        # Only the assignee may be cleared with null; other fields ignore null.
        changes = {k: v for k, v in changes.items() if v is not None or k == "assignee_id"}
        reassigned = "assignee_id" in changes and changes["assignee_id"] != ticket.assignee_id
        if reassigned:
            await self._check_assignee(changes["assignee_id"])
        for key, value in changes.items():
            setattr(ticket, key, value)
        if reassigned:
            self._notify_assignee(ticket)
        return await self.update(ticket, {})


class NotificationController(TenantController[Notification]):
    """The signed-in agent's own notifications."""

    entity = "notification"

    def __init__(self, session: AsyncSession, user: User):
        super().__init__(Notification, session, user)

    def scoped(self, query):
        return super().scoped(query).where(Notification.user_id == self.user.id)

    async def mark_read(self, notification: Notification) -> Notification:
        if notification.read_at is None:
            notification.read_at = datetime.now(timezone.utc)
            await self.session.commit()
        return notification

    async def mark_all_read(self) -> None:
        await self.session.execute(
            update(Notification)
            .where(Notification.tenant_id == self.user.tenant_id, Notification.user_id == self.user.id, Notification.read_at.is_(None))
            .values(read_at=datetime.now(timezone.utc))
        )
        await self.session.commit()
