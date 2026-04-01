import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.car import Car


@pytest.mark.asyncio
async def test_get_available_cars(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get(
        "/api/v1/cars/available",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-05-01",
            "dropoff_date": "2026-05-05",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "cars" in data
    assert "total" in data
    assert data["total"] >= 1

    car = data["cars"][0]
    assert "id" in car
    assert "model" in car
    assert "brand" in car
    assert "car_type" in car
    assert "fuel_type" in car
    assert "price_per_day" in car
    assert "total_price" in car
    assert "duration_days" in car
    assert car["duration_days"] == 4
    assert "currency" in car
    assert car["currency"] == "AUD"
    assert "prediction_confidence" in car
    assert "supplier" in car
    assert "pickup_location" in car
    assert "dropoff_location" in car


@pytest.mark.asyncio
async def test_get_available_cars_filter_by_car_type(async_client: AsyncClient, seed_data: dict):
    car_type_id = str(seed_data["car_type"].id)
    resp = await async_client.get(
        "/api/v1/cars/available",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-05-01",
            "dropoff_date": "2026-05-05",
            "car_type_id": car_type_id,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    for car in data["cars"]:
        assert car["car_type"] == "SUV"


@pytest.mark.asyncio
async def test_get_available_cars_wrong_city(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get(
        "/api/v1/cars/available",
        params={
            "pickup_city": "NoSuchCity",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-05-01",
            "dropoff_date": "2026-05-05",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_get_single_car(async_client: AsyncClient, seed_data: dict):
    car_id = str(seed_data["car"].id)
    resp = await async_client.get(
        f"/api/v1/cars/{car_id}",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-05-01",
            "dropoff_date": "2026-05-03",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == car_id
    assert data["duration_days"] == 2
    assert float(data["total_price"]) == 200.0  # stub: 100/day * 2 days


@pytest.mark.asyncio
async def test_get_single_car_not_found(async_client: AsyncClient):
    resp = await async_client.get(
        f"/api/v1/cars/{uuid.uuid4()}",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-05-01",
            "dropoff_date": "2026-05-03",
        },
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_cities(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get("/api/v1/cities")
    assert resp.status_code == 200
    data = resp.json()
    assert "cities" in data
    city_names = [c["name"] for c in data["cities"]]
    assert "Sydney" in city_names


@pytest.mark.asyncio
async def test_get_cities_filter_by_country(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get("/api/v1/cities", params={"country": "AU"})
    assert resp.status_code == 200
    data = resp.json()
    for city in data["cities"]:
        assert city["country"] == "AU"


@pytest.mark.asyncio
async def test_get_car_types(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get("/api/v1/car-types")
    assert resp.status_code == 200
    data = resp.json()
    assert "car_types" in data
    assert len(data["car_types"]) >= 1
    ct = data["car_types"][0]
    assert "id" in ct
    assert "name" in ct
    assert "fuel_type" in ct


@pytest.mark.asyncio
async def test_get_suppliers(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get("/api/v1/suppliers")
    assert resp.status_code == 200
    data = resp.json()
    assert "suppliers" in data
    assert len(data["suppliers"]) >= 1


@pytest.mark.asyncio
async def test_get_suppliers_by_city(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get("/api/v1/suppliers", params={"city": "Sydney"})
    assert resp.status_code == 200
    data = resp.json()
    assert "suppliers" in data
    assert len(data["suppliers"]) >= 1


@pytest.mark.asyncio
async def test_pricing_calendar(async_client: AsyncClient, seed_data: dict):
    resp = await async_client.get(
        "/api/v1/pricing/calendar",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-05-01",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "calendar" in data
    assert len(data["calendar"]) == 7
    for day in data["calendar"]:
        assert "date" in day
        assert "lowest_price" in day
        assert "currency" in day


@pytest.mark.asyncio
async def test_pricing_trends(async_client: AsyncClient, seed_data: dict):
    car_type_id = str(seed_data["car_type"].id)
    resp = await async_client.get(
        "/api/v1/pricing/trends",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "car_type_id": car_type_id,
            "start_date": "2026-05-01",
            "end_date": "2026-05-10",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["pickup_city"] == "Sydney"
    assert data["dropoff_city"] == "Melbourne"
    assert "trend" in data
    assert len(data["trend"]) == 10  # inclusive: May 1 to May 10


@pytest.mark.asyncio
async def test_pricing_trends_exceeds_90_days(async_client: AsyncClient, seed_data: dict):
    car_type_id = str(seed_data["car_type"].id)
    resp = await async_client.get(
        "/api/v1/pricing/trends",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "car_type_id": car_type_id,
            "start_date": "2026-01-01",
            "end_date": "2026-06-01",  # > 90 days
        },
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_car_not_available_after_booking(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    car_id = str(seed_data["car"].id)
    pickup_loc_id = str(seed_data["pickup_location"].id)
    dropoff_loc_id = str(seed_data["dropoff_location"].id)

    # Book the car
    booking_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": car_id,
            "pickup_location_id": pickup_loc_id,
            "dropoff_location_id": dropoff_loc_id,
            "pickup_date": "2026-06-01",
            "dropoff_date": "2026-06-05",
        },
        headers=auth_headers,
    )
    assert booking_resp.status_code == 201

    # Check availability for overlapping dates
    avail_resp = await async_client.get(
        "/api/v1/cars/available",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2026-06-02",
            "dropoff_date": "2026-06-04",
        },
    )
    assert avail_resp.status_code == 200
    avail_data = avail_resp.json()
    car_ids = [c["id"] for c in avail_data["cars"]]
    assert car_id not in car_ids


@pytest.mark.asyncio
async def test_admin_create_car_brand(async_client: AsyncClient, admin_headers: dict):
    resp = await async_client.post(
        "/api/v1/admin/car-brands",
        json={"name": f"TestBrand_{uuid.uuid4().hex[:6]}"},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert "name" in data


@pytest.mark.asyncio
async def test_admin_create_car_type(async_client: AsyncClient, admin_headers: dict):
    resp = await async_client.post(
        "/api/v1/admin/car-types",
        json={"name": "Convertible", "fuel_type": "petrol"},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Convertible"
    assert data["fuel_type"] == "petrol"


@pytest.mark.asyncio
async def test_admin_create_supplier(async_client: AsyncClient, admin_headers: dict):
    resp = await async_client.post(
        "/api/v1/admin/suppliers",
        json={"name": f"Supplier_{uuid.uuid4().hex[:6]}", "business_number": "99 888 777 666"},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_admin_requires_admin_role(async_client: AsyncClient, auth_headers: dict):
    resp = await async_client.post(
        "/api/v1/admin/car-brands",
        json={"name": "ShouldFail"},
        headers=auth_headers,
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_update_car_status(async_client: AsyncClient, admin_headers: dict, seed_data: dict):
    car_id = str(seed_data["car"].id)
    resp = await async_client.put(
        f"/api/v1/admin/cars/{car_id}/status",
        json={"status": "maintenance"},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "maintenance"

    # Restore
    await async_client.put(
        f"/api/v1/admin/cars/{car_id}/status",
        json={"status": "active"},
        headers=admin_headers,
    )
