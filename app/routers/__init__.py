from app.routers.auth import router as auth_router
from app.routers.configuration import router as configuration_router
from app.routers.miroshark import router as miroshark_router

__all__ = ["auth_router", "configuration_router", "miroshark_router"]
