from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel, select

from app.core.errors import AppError, NotFoundError
from app.endpoints.base.pagination import PaginationResponse
from app.logger.logger import logger
from app.models.auth.user_model import User
from app.models.base_model import TenantModel

ModelT = TypeVar("ModelT", bound=SQLModel)


class BaseController(Generic[ModelT]):
    """Generic CRUD on one model, with the request's session. Not tenant-scoped: use it for
    global tables and TenantController for tenant data."""

    entity: str = "item"  # used in "<entity>_not_found" errors

    def __init__(self, model: type[ModelT], session: AsyncSession):
        self.model = model
        self.session = session

    def scoped(self, query):
        """Restricts every lookup; TenantController narrows it to one tenant."""
        return query

    async def get(self, id: int) -> ModelT | None:
        return (await self.session.execute(self.scoped(select(self.model).where(self.model.id == id)))).scalar_one_or_none()

    async def require(self, id: int) -> ModelT:
        row = await self.get(id)
        if row is None:
            raise NotFoundError(self.entity)
        return row

    async def create(self, data: ModelT) -> ModelT:
        try:
            self.session.add(data)
            await self.session.commit()
        except Exception as e:
            await self.session.rollback()
            # Type only: database error messages can include the inserted values.
            logger.error("Error creating %s: %s", self.model.__name__, type(e).__name__)
            raise AppError("create_failed", f"Could not create {self.entity}") from e
        await self.session.refresh(data)
        return data

    async def update(self, row: ModelT, data: dict[str, Any]) -> ModelT:
        for key, value in data.items():
            setattr(row, key, value)
        if hasattr(row, "update_time"):
            row.update_time = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def delete(self, row: ModelT) -> None:
        await self.session.delete(row)
        await self.session.commit()

    async def read(self, page: int, per_page: int, *conditions) -> PaginationResponse[ModelT]:
        query = self.scoped(select(self.model)).where(*conditions)
        total = (await self.session.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
        rows = (await self.session.execute(query.order_by(self.model.id.desc()).offset((page - 1) * per_page).limit(per_page))).scalars().all()
        return PaginationResponse[ModelT](data=list(rows), total=total, page=page, per_page=per_page, total_pages=-(-total // per_page))


TenantT = TypeVar("TenantT", bound=TenantModel)


class TenantController(BaseController[TenantT]):
    """Tenant isolation (Pool model): every lookup, list and count is restricted to the signed-in
    user's tenant. Another tenant's row is reported as not found (never forbidden), so ids cannot
    be probed. The tenant always comes from the session, never from the request body."""

    def __init__(self, model: type[TenantT], session: AsyncSession, user: User):
        super().__init__(model, session)
        self.user = user

    def scoped(self, query):
        return query.where(self.model.tenant_id == self.user.tenant_id)

    async def create(self, data: TenantT) -> TenantT:
        data.tenant_id = self.user.tenant_id  # never trust a tenant sent by the client
        return await super().create(data)
