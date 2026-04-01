import uuid
from decimal import Decimal
from typing import Any, AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.cache.redis_client import RedisClient
from app.clients.prediction_client import PredictionClient
from app.database import Base
from app.dependencies import get_db, get_prediction_client, get_redis
from app.main import app
from app.models.car import CarBrand, CarType, Car
from app.models.supplier import CarSupplier, SupplierLocation
from app.models.user import User

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test.db"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ---------------------------------------------------------------------------
# Engine & session factory (shared across the test session)
# ---------------------------------------------------------------------------

test_engine = create_async_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestSessionLocal = async_sessionmaker(test_engine, expire_on_commit=False, autoflush=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def create_tables():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ---------------------------------------------------------------------------
# In-memory Redis mock
# ---------------------------------------------------------------------------

class FakeRedis(RedisClient):
    def __init__(self):
        self._store: dict[str, Any] = {}

    async def connect(self):
        pass

    async def disconnect(self):
        pass

    async def get_cached(self, key: str) -> Any | None:
        return self._store.get(key)

    async def set_cached(self, key: str, value: Any, ttl: int = 3600) -> None:
        self._store[key] = value


fake_redis = FakeRedis()


# ---------------------------------------------------------------------------
# Stub prediction client (always returns 100.0)
# ---------------------------------------------------------------------------

class StubPredictionClient(PredictionClient):
    def __init__(self):
        pass  # Don't call super().__init__() to avoid reading settings

    async def get_price(self, pickup_city, dropoff_city, pickup_date, dropoff_date, car_type, fuel_type) -> dict:
        return {
            "price_per_day": Decimal("100.00"),
            "currency": "AUD",
            "confidence": 0.95,
        }


stub_prediction = StubPredictionClient()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture()
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@pytest_asyncio.fixture()
async def async_client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db

    def override_get_redis():
        return fake_redis

    def override_get_prediction_client():
        return stub_prediction

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    app.dependency_overrides[get_prediction_client] = override_get_prediction_client

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest_asyncio.fixture()
async def auth_headers(async_client: AsyncClient) -> dict:
    resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"user_{uuid.uuid4().hex[:8]}@test.com",
            "password": "TestPass@123",
            "full_name": "Test User",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture()
async def admin_headers(async_client: AsyncClient, db: AsyncSession) -> dict:
    email = f"admin_{uuid.uuid4().hex[:8]}@test.com"
    admin = User(
        email=email,
        password_hash=pwd_context.hash("Admin@Test123"),
        full_name="Admin Test User",
        is_admin=True,
    )
    db.add(admin)
    await db.flush()

    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Admin@Test123"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture()
async def seed_data(db: AsyncSession) -> dict:
    """Create minimal seed data for car/booking tests."""
    brand = CarBrand(name=f"TestBrand_{uuid.uuid4().hex[:6]}")
    db.add(brand)
    await db.flush()

    car_type = CarType(name="SUV", fuel_type="petrol")
    db.add(car_type)
    await db.flush()

    supplier = CarSupplier(name=f"TestSupplier_{uuid.uuid4().hex[:6]}", business_number="12 345 678 901")
    db.add(supplier)
    await db.flush()

    pickup_location = SupplierLocation(
        supplier_id=supplier.id,
        city="Sydney",
        country="AU",
        address="1 Test Street, Sydney NSW 2000",
    )
    db.add(pickup_location)
    await db.flush()

    dropoff_location = SupplierLocation(
        supplier_id=supplier.id,
        city="Melbourne",
        country="AU",
        address="2 Test Avenue, Melbourne VIC 3000",
    )
    db.add(dropoff_location)
    await db.flush()

    car = Car(
        supplier_id=supplier.id,
        brand_id=brand.id,
        car_type_id=car_type.id,
        model="Test SUV",
        year=2024,
        plate_number=f"TEST-{uuid.uuid4().hex[:6].upper()}",
        status="active",
        home_location_id=pickup_location.id,
    )
    db.add(car)
    await db.flush()

    return {
        "brand": brand,
        "car_type": car_type,
        "supplier": supplier,
        "pickup_location": pickup_location,
        "dropoff_location": dropoff_location,
        "car": car,
    }
