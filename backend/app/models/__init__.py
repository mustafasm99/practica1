# Import every table model here so Alembic autogenerate sees it.
from app.models.auth.user_model import User, UserSession
from app.models.base_model import DbBaseModel
from app.models.notification_model import Notification
from app.models.tenant_model import Tenant
from app.models.ticket_model import Ticket

__all__ = ["DbBaseModel", "Notification", "Tenant", "Ticket", "User", "UserSession"]
