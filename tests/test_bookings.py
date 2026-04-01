import uuid

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_booking_success(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2026-07-01",
            "dropoff_date": "2026-07-05",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "confirmed"
    assert float(data["predicted_price_per_day"]) == 100.0
    assert float(data["total_price"]) == 400.0  # 4 days * 100
    assert "id" in data
    assert "created_at" in data


@pytest.mark.asyncio
async def test_create_booking_conflict(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    common_payload = {
        "car_id": str(seed_data["car"].id),
        "pickup_location_id": str(seed_data["pickup_location"].id),
        "dropoff_location_id": str(seed_data["dropoff_location"].id),
        "pickup_date": "2026-08-01",
        "dropoff_date": "2026-08-05",
    }

    resp1 = await async_client.post("/api/v1/bookings", json=common_payload, headers=auth_headers)
    assert resp1.status_code == 201

    # Overlapping dates → 409
    resp2 = await async_client.post("/api/v1/bookings", json=common_payload, headers=auth_headers)
    assert resp2.status_code == 409


@pytest.mark.asyncio
async def test_list_bookings(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    # Create a booking first
    await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2026-09-01",
            "dropoff_date": "2026-09-03",
        },
        headers=auth_headers,
    )

    resp = await async_client.get("/api/v1/bookings", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "bookings" in data
    assert "total" in data
    assert data["total"] >= 1


@pytest.mark.asyncio
async def test_get_booking_by_id(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    create_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2026-10-01",
            "dropoff_date": "2026-10-04",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.json()["id"]

    get_resp = await async_client.get(f"/api/v1/bookings/{booking_id}", headers=auth_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == booking_id


@pytest.mark.asyncio
async def test_get_booking_not_found(async_client: AsyncClient, auth_headers: dict):
    resp = await async_client.get(f"/api/v1/bookings/{uuid.uuid4()}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_booking_wrong_owner(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    # Create booking with user 1
    create_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2026-11-01",
            "dropoff_date": "2026-11-03",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.json()["id"]

    # Register a second user
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other_{uuid.uuid4().hex[:8]}@test.com",
            "password": "OtherPass@123",
            "full_name": "Other User",
        },
    )
    other_token = reg.json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}

    resp = await async_client.get(f"/api/v1/bookings/{booking_id}", headers=other_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_cancel_booking(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    create_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2026-12-01",
            "dropoff_date": "2026-12-05",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.json()["id"]

    cancel_resp = await async_client.put(
        f"/api/v1/bookings/{booking_id}/cancel", headers=auth_headers
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_cancel_booking_already_cancelled(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    create_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2027-01-01",
            "dropoff_date": "2027-01-05",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.json()["id"]

    await async_client.put(f"/api/v1/bookings/{booking_id}/cancel", headers=auth_headers)
    second_cancel = await async_client.put(
        f"/api/v1/bookings/{booking_id}/cancel", headers=auth_headers
    )
    assert second_cancel.status_code == 400


@pytest.mark.asyncio
async def test_cancel_booking_wrong_owner(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    create_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(seed_data["car"].id),
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2027-02-01",
            "dropoff_date": "2027-02-03",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.json()["id"]

    reg = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other2_{uuid.uuid4().hex[:8]}@test.com",
            "password": "OtherPass@123",
            "full_name": "Other User 2",
        },
    )
    other_token = reg.json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}

    resp = await async_client.put(f"/api/v1/bookings/{booking_id}/cancel", headers=other_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_bookings_require_auth(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": str(uuid.uuid4()),
            "pickup_location_id": str(uuid.uuid4()),
            "dropoff_location_id": str(uuid.uuid4()),
            "pickup_date": "2026-05-01",
            "dropoff_date": "2026-05-05",
        },
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_car_available_after_cancellation(async_client: AsyncClient, seed_data: dict, auth_headers: dict):
    car_id = str(seed_data["car"].id)

    # Book the car
    create_resp = await async_client.post(
        "/api/v1/bookings",
        json={
            "car_id": car_id,
            "pickup_location_id": str(seed_data["pickup_location"].id),
            "dropoff_location_id": str(seed_data["dropoff_location"].id),
            "pickup_date": "2027-03-01",
            "dropoff_date": "2027-03-05",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.json()["id"]

    # Verify not available
    avail_resp1 = await async_client.get(
        "/api/v1/cars/available",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2027-03-01",
            "dropoff_date": "2027-03-05",
        },
    )
    car_ids_before = [c["id"] for c in avail_resp1.json()["cars"]]
    assert car_id not in car_ids_before

    # Cancel booking
    await async_client.put(f"/api/v1/bookings/{booking_id}/cancel", headers=auth_headers)

    # Now should be available again
    avail_resp2 = await async_client.get(
        "/api/v1/cars/available",
        params={
            "pickup_city": "Sydney",
            "dropoff_city": "Melbourne",
            "pickup_date": "2027-03-01",
            "dropoff_date": "2027-03-05",
        },
    )
    car_ids_after = [c["id"] for c in avail_resp2.json()["cars"]]
    assert car_id in car_ids_after
