from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controller.base_controller import TenantController
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.models.auth.user_model import User
from app.models.tenant_model import Tenant
from app.models.ticket_model import Ticket, TicketStatus
from app.schemas.tenant import AgentCreate, AgentPatch, UsageOut


class AgentController(TenantController[User]):
    """The tenant administrator manages the agents of their own company."""

    entity = "agent"

    def __init__(self, session: AsyncSession, user: User):
        super().__init__(User, session, user)

    async def add(self, data: AgentCreate) -> User:
        email = data.email.lower()
        if (await self.session.execute(select(User.id).where(User.email == email))).first():
            raise ConflictError("email_taken", "An account with this email already exists")
        return await self.create(
            User(tenant_id=self.user.tenant_id, email=email, display_name=data.display_name.strip(), tenant_role=data.tenant_role, password_hash=hash_password(data.password))
        )

    async def edit(self, agent: User, data: AgentPatch) -> User:
        changes = data.model_dump(exclude_unset=True, exclude_none=True)
        # The tenant must always keep an administrator who can sign in.
        if agent.id == self.user.id and (changes.get("tenant_role") == "agent" or changes.get("is_active") is False):
            raise AppError("cannot_demote_self", "You cannot remove your own administrator access")
        return await self.update(agent, changes)


async def tenant_usage(session: AsyncSession, tenant: Tenant) -> UsageOut:
    """Per-tenant consumption (NIST measured service), computed from the tenant's own rows."""
    by_status = dict((await session.execute(select(Ticket.status, func.count()).where(Ticket.tenant_id == tenant.id).group_by(Ticket.status))).all())
    since = datetime.now(timezone.utc) - timedelta(days=30)
    recent = (await session.execute(select(func.count()).select_from(Ticket).where(Ticket.tenant_id == tenant.id, Ticket.create_time >= since))).scalar_one()
    agents = (await session.execute(select(func.count()).select_from(User).where(User.tenant_id == tenant.id, User.is_active.is_(True)))).scalar_one()
    return UsageOut(
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        agents=agents,
        tickets_total=sum(by_status.values()),
        tickets_open=by_status.get(TicketStatus.open.value, 0),
        tickets_in_progress=by_status.get(TicketStatus.in_progress.value, 0),
        tickets_closed=by_status.get(TicketStatus.closed.value, 0),
        tickets_last_30_days=recent,
    )


async def require_tenant(session: AsyncSession, tenant_id: int) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise NotFoundError("tenant")
    return tenant
