from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import auth_router, configuration_router, miroshark_router


async def _run_migrations() -> None:
    import asyncio
    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config("alembic.ini")
    # upgrade head is idempotent — no-op when already up to date
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _run_migrations()
    yield


app = FastAPI(
    title="Car Rental Dynamic Pricing API",
    description="Backend service for dynamic car rental pricing platform.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(configuration_router, prefix=API_PREFIX)
app.include_router(miroshark_router, prefix=API_PREFIX)


@app.get("/health", tags=["health"])
async def health_check():
    return {"status": "ok"}
