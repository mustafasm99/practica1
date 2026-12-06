"""My company (tenant): its details, its agents and its usage. Changes need the tenant admin."""

from typing import Annotated

from fastapi import Depends, Query, status
from sqlalchemy import select

from app.controller.tenant_controller import AgentController, require_tenant, tenant_usage
from app.core.security import AdminUser, CurrentUser, TenantAdmin
from app.db.depend import DBSession
from app.endpoints.base.base_router import BaseRouter
from app.endpoints.base.pagination import PaginationResponse
from app.models.tenant_model import Tenant
from app.schemas.auth import UserOut
from app.schemas.tenant import AgentCreate, AgentPatch, TenantOut, TenantPatch, UsageOut


async def get_agents(user: CurrentUser, session: DBSession) -> AgentController:
    return AgentController(session, user)


Agents = Annotated[AgentController, Depends(get_agents)]


class TenantRouter(BaseRouter):
    def __init__(self):
        super().__init__(prefix="/api/v1/tenant", tags=["tenant"])

    def _register_routes(self) -> None:
        self.add_route("GET", "", self.get_tenant, response_model=TenantOut, summary="My company")
        self.add_route("PATCH", "", self.rename, response_model=TenantOut, summary="Rename my company (tenant admin)")
        self.add_route("GET", "/usage", self.usage, response_model=UsageOut, summary="My company's usage (tenant admin)")
        self.add_route("GET", "/agents", self.list_agents, response_model=PaginationResponse[UserOut], summary="My company's agents")
        self.add_route("POST", "/agents", self.add_agent, response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="Add an agent (tenant admin)")
        self.add_route("PATCH", "/agents/{agent_id}", self.edit_agent, response_model=UserOut, summary="Change an agent's role or deactivate them (tenant admin)")

    @staticmethod
    async def get_tenant(user: CurrentUser, session: DBSession):
        return await require_tenant(session, user.tenant_id)

    @staticmethod
    async def rename(data: TenantPatch, user: TenantAdmin, session: DBSession):
        tenant = await require_tenant(session, user.tenant_id)
        tenant.name = data.name.strip()
        await session.commit()
        return tenant

    @staticmethod
    async def usage(user: TenantAdmin, session: DBSession):
        return await tenant_usage(session, await require_tenant(session, user.tenant_id))

    @staticmethod
    async def list_agents(controller: Agents, page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=100)):
        return await controller.read(page, per_page)

    @staticmethod
    async def add_agent(data: AgentCreate, _admin: TenantAdmin, controller: Agents):
        return await controller.add(data)

    @staticmethod
    async def edit_agent(agent_id: int, data: AgentPatch, _admin: TenantAdmin, controller: Agents):
        return await controller.edit(await controller.require(agent_id), data)


class PlatformRouter(BaseRouter):
    """For the platform operator (role "admin", set through ADMIN_EMAILS): usage across tenants."""

    def __init__(self):
        super().__init__(prefix="/api/v1/admin", tags=["platform"])

    def _register_routes(self) -> None:
        self.add_route("GET", "/usage", self.all_usage, response_model=list[UsageOut], summary="Usage of every tenant (billing)")

    @staticmethod
    async def all_usage(_admin: AdminUser, session: DBSession):
        tenants = (await session.execute(select(Tenant).order_by(Tenant.id))).scalars().all()
        return [await tenant_usage(session, t) for t in tenants]


tenant_router = TenantRouter()
platform_router = PlatformRouter()
