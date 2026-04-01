import uuid

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_success(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"reg_{uuid.uuid4().hex[:8]}@example.com",
            "password": "SecurePass@1",
            "full_name": "New User",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_register_duplicate_email(async_client: AsyncClient):
    email = f"dup_{uuid.uuid4().hex[:8]}@example.com"
    payload = {"email": email, "password": "Pass@1234", "full_name": "User A"}
    resp1 = await async_client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 201

    resp2 = await async_client.post("/api/v1/auth/register", json=payload)
    assert resp2.status_code == 409


@pytest.mark.asyncio
async def test_login_success(async_client: AsyncClient):
    email = f"login_{uuid.uuid4().hex[:8]}@example.com"
    password = "LoginPass@99"
    await async_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Login User"},
    )
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_login_wrong_password(async_client: AsyncClient):
    email = f"badpw_{uuid.uuid4().hex[:8]}@example.com"
    await async_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "CorrectPass@1", "full_name": "User"},
    )
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPass@1"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(async_client: AsyncClient):
    email = f"refresh_{uuid.uuid4().hex[:8]}@example.com"
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "RefreshPass@1", "full_name": "Refresh User"},
    )
    refresh_token = reg.json()["refresh_token"]

    resp = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_refresh_with_access_token_fails(async_client: AsyncClient):
    email = f"badrefresh_{uuid.uuid4().hex[:8]}@example.com"
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Pass@1234", "full_name": "User"},
    )
    # Attempt to use access token as refresh token
    access_token = reg.json()["access_token"]
    resp = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": access_token},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_endpoint_without_token(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/bookings")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_endpoint_with_token(async_client: AsyncClient, auth_headers: dict):
    resp = await async_client.get("/api/v1/bookings", headers=auth_headers)
    assert resp.status_code == 200
