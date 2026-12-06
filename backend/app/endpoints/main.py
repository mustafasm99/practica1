from fastapi import APIRouter

from .auth_router import auth_router
from .notifications_router import notifications_router
from .system_router import health_router
from .tenant_router import platform_router, tenant_router
from .tickets_router import tickets_router

router = APIRouter()

router.include_router(health_router.router)
router.include_router(auth_router.router)
router.include_router(tenant_router.router)
router.include_router(tickets_router.router)
router.include_router(notifications_router.router)
router.include_router(platform_router.router)
