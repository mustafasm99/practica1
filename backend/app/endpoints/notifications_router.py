"""The signed-in agent's notifications (e.g. a ticket was assigned to them)."""

from typing import Annotated

from fastapi import Depends, Query, Response, status

from app.controller.ticket_controller import NotificationController
from app.core.security import CurrentUser
from app.db.depend import DBSession
from app.endpoints.base.base_router import BaseRouter
from app.endpoints.base.pagination import PaginationResponse
from app.models.notification_model import Notification
from app.schemas.ticket import NotificationOut


async def get_notifications(user: CurrentUser, session: DBSession) -> NotificationController:
    return NotificationController(session, user)


Notifications = Annotated[NotificationController, Depends(get_notifications)]


class NotificationsRouter(BaseRouter):
    def __init__(self):
        super().__init__(prefix="/api/v1/notifications", tags=["notifications"])

    def _register_routes(self) -> None:
        self.add_route("GET", "", self.list_notifications, response_model=PaginationResponse[NotificationOut], summary="My notifications, newest first")
        self.add_route("POST", "/read-all", self.read_all, status_code=status.HTTP_204_NO_CONTENT, summary="Mark all as read")
        self.add_route("POST", "/{notification_id}/read", self.read, response_model=NotificationOut, summary="Mark one as read")

    @staticmethod
    async def list_notifications(controller: Notifications, page: int = Query(1, ge=1), per_page: int = Query(20, ge=1, le=100), unread: bool = False):
        conditions = [Notification.read_at.is_(None)] if unread else []
        return await controller.read(page, per_page, *conditions)

    @staticmethod
    async def read(notification_id: int, controller: Notifications):
        return await controller.mark_read(await controller.require(notification_id))

    @staticmethod
    async def read_all(controller: Notifications) -> Response:
        await controller.mark_all_read()
        return Response(status_code=status.HTTP_204_NO_CONTENT)


notifications_router = NotificationsRouter()
