"""Tickets (the core). Every route needs a signed-in agent and only sees that agent's tenant."""

from typing import Annotated

from fastapi import Depends, Query, Response, status

from app.controller.ticket_controller import TicketController
from app.core.security import CurrentUser
from app.db.depend import DBSession
from app.endpoints.base.base_router import BaseRouter
from app.endpoints.base.pagination import PaginationResponse
from app.models.ticket_model import Ticket, TicketPriority, TicketStatus
from app.schemas.ticket import TicketCreate, TicketOut, TicketPatch


async def get_tickets(user: CurrentUser, session: DBSession) -> TicketController:
    return TicketController(session, user)


Tickets = Annotated[TicketController, Depends(get_tickets)]


class TicketsRouter(BaseRouter):
    def __init__(self):
        super().__init__(prefix="/api/v1/tickets", tags=["tickets"])

    def _register_routes(self) -> None:
        self.add_route("GET", "", self.list_tickets, response_model=PaginationResponse[TicketOut], summary="My company's tickets, newest first")
        self.add_route("POST", "", self.create, response_model=TicketOut, status_code=status.HTTP_201_CREATED, summary="Open a ticket")
        self.add_route("GET", "/{ticket_id}", self.get, response_model=TicketOut, summary="A ticket (404 if it belongs to another company)")
        self.add_route("PATCH", "/{ticket_id}", self.patch, response_model=TicketOut, summary="Update, assign or close a ticket")
        self.add_route("DELETE", "/{ticket_id}", self.delete, status_code=status.HTTP_204_NO_CONTENT, summary="Delete a ticket")

    @staticmethod
    async def list_tickets(
        controller: Tickets,
        page: int = Query(1, ge=1),
        per_page: int = Query(20, ge=1, le=100),
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        assignee_id: int | None = None,
        mine: bool = Query(False, description="Only tickets assigned to me"),
    ):
        conditions = []
        if status is not None:
            conditions.append(Ticket.status == status.value)
        if priority is not None:
            conditions.append(Ticket.priority == priority.value)
        if mine:
            conditions.append(Ticket.assignee_id == controller.user.id)
        elif assignee_id is not None:
            conditions.append(Ticket.assignee_id == assignee_id)
        return await controller.read(page, per_page, *conditions)

    @staticmethod
    async def create(data: TicketCreate, controller: Tickets):
        return await controller.open_ticket(data)

    @staticmethod
    async def get(ticket_id: int, controller: Tickets):
        return await controller.require(ticket_id)

    @staticmethod
    async def patch(ticket_id: int, data: TicketPatch, controller: Tickets):
        return await controller.edit(await controller.require(ticket_id), data)

    @staticmethod
    async def delete(ticket_id: int, controller: Tickets) -> Response:
        await controller.delete(await controller.require(ticket_id))
        return Response(status_code=status.HTTP_204_NO_CONTENT)


tickets_router = TicketsRouter()
