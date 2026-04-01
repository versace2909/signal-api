# API Documentation — Car Rental Dynamic Pricing Service

## Overview

The **api-service** is a FastAPI (Python) backend that handles all business logic, authentication, database access, and orchestration for the Rental Car Price Prediction Module. It calls the internal **prediction-service** to fetch price forecasts; the frontend only ever communicates with the api-service.

**Base URL:** `http://localhost:8000/api/v1`

**Authentication:** All protected endpoints require a JWT bearer token in the `Authorization` header:
```
Authorization: Bearer <access_token>
```

---

## Table of Contents

1. [Authentication](#authentication)
2. [Reference / Lookup Data](#reference--lookup-data)
3. [Pricing Calendar](#pricing-calendar)
4. [Pricing Trends](#pricing-trends)
5. [Car Search](#car-search)
6. [Bookings](#bookings)
7. [Admin — Supplier & Fleet Management](#admin--supplier--fleet-management)
8. [Internal — Prediction Service Contract](#internal--prediction-service-contract)
9. [Error Codes](#error-codes)

---

## Authentication

### `POST /auth/register`

Create a new user account.

**Auth:** Public

**Request body:**
```json
{
  "email": "user@example.com",
  "password": "securepassword",
  "full_name": "Jane Smith"
}
```

**Response `201`:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

---

### `POST /auth/login`

Authenticate with email and password.

**Auth:** Public

**Request body:**
```json
{
  "email": "user@example.com",
  "password": "securepassword"
}
```

**Response `200`:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

---

### `POST /auth/refresh`

Exchange a refresh token for a new access token.

**Auth:** Public

**Request body:**
```json
{
  "refresh_token": "eyJ..."
}
```

**Response `200`:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer"
}
```

---

## Reference / Lookup Data

### `GET /cities`

List all cities that have at least one active supplier location. Used to populate pickup and drop-off city dropdowns in the UI. Covers Australian capitals, NZ capitals, and regional centres.

**Auth:** Public

**Query parameters:**

| Parameter | Type   | Required | Description                        |
|-----------|--------|----------|------------------------------------|
| `country` | string | No       | Filter by country code: `AU` or `NZ` |

**Response `200`:**
```json
{
  "cities": [
    { "name": "Brisbane", "country": "AU" },
    { "name": "Sydney", "country": "AU" },
    { "name": "Melbourne", "country": "AU" },
    { "name": "Perth", "country": "AU" },
    { "name": "Adelaide", "country": "AU" },
    { "name": "Hobart", "country": "AU" },
    { "name": "Darwin", "country": "AU" },
    { "name": "Canberra", "country": "AU" },
    { "name": "Gold Coast", "country": "AU" },
    { "name": "Cairns", "country": "AU" },
    { "name": "Auckland", "country": "NZ" },
    { "name": "Wellington", "country": "NZ" },
    { "name": "Christchurch", "country": "NZ" },
    { "name": "Queenstown", "country": "NZ" }
  ]
}
```

---

### `GET /car-types`

List all car types with their fuel classification.

**Auth:** Public

**Response `200`:**
```json
{
  "car_types": [
    { "id": "uuid", "name": "SUV", "fuel_type": "petrol" },
    { "id": "uuid", "name": "Sedan", "fuel_type": "hybrid" }
  ]
}
```

Fuel type values: `hybrid`, `petrol`, `diesel`, `electric`

---

### `GET /suppliers`

List active suppliers, optionally filtered by city. Returns name and ID — used for the optional supplier filter in the search UI.

**Auth:** Public

**Query parameters:**

| Parameter | Type   | Required | Description          |
|-----------|--------|----------|----------------------|
| `city`    | string | No       | Filter by city name  |

**Response `200`:**
```json
{
  "suppliers": [
    { "id": "uuid", "name": "Hertz Australia" },
    { "id": "uuid", "name": "Avis Australia" }
  ]
}
```

---

## Pricing Calendar

### `GET /pricing/calendar`

Returns the cheapest available predicted price for each of the next 7 days starting from `pickup_date`. Powers the date picker calendar in the UI.

**Auth:** Public

**How it works:**
1. For each of the 7 days, check Redis cache keyed by `(pickup_city, dropoff_city, date)`.
2. On cache miss, call the prediction-service using the most common car type as a baseline. Store in Redis with a 1-hour TTL.
3. Return all 7 days in a single response.

**Query parameters:**

| Parameter     | Type   | Required | Description                          |
|---------------|--------|----------|--------------------------------------|
| `pickup_city` | string | Yes      | e.g. `"Brisbane"`                    |
| `dropoff_city`| string | Yes      | e.g. `"Sydney"`                      |
| `pickup_date` | date   | Yes      | ISO 8601, e.g. `"2026-04-10"`        |

**Response `200`:**
```json
{
  "calendar": [
    { "date": "2026-04-10", "lowest_price": 89.00, "currency": "AUD" },
    { "date": "2026-04-11", "lowest_price": 94.50, "currency": "AUD" },
    { "date": "2026-04-12", "lowest_price": 142.00, "currency": "AUD" },
    { "date": "2026-04-13", "lowest_price": 138.50, "currency": "AUD" },
    { "date": "2026-04-14", "lowest_price": 91.00, "currency": "AUD" },
    { "date": "2026-04-15", "lowest_price": 88.00, "currency": "AUD" },
    { "date": "2026-04-16", "lowest_price": 86.00, "currency": "AUD" }
  ]
}
```

---

## Pricing Trends

### `GET /pricing/trends`

Returns the predicted price-per-day for a city pair over a date window (up to 90 days). Used by the frontend to render a trend chart so users can identify cheap periods before choosing specific dates.

**Auth:** Public

**How it works:**
1. Generate a date series from `start_date` to `end_date` (max 90 days).
2. For each date, check Redis cache with the standard key format.
3. On cache miss, call the prediction-service and store with a 1-hour TTL.
4. All prediction-service calls are made concurrently via `asyncio.gather`.

**Query parameters:**

| Parameter      | Type   | Required | Description                                    |
|----------------|--------|----------|------------------------------------------------|
| `pickup_city`  | string | Yes      |                                                |
| `dropoff_city` | string | Yes      |                                                |
| `car_type_id`  | UUID   | Yes      | Which car type to price                        |
| `start_date`   | date   | Yes      | ISO 8601                                       |
| `end_date`     | date   | Yes      | ISO 8601. Maximum 90 days from `start_date`    |

**Response `200`:**
```json
{
  "pickup_city": "Brisbane",
  "dropoff_city": "Sydney",
  "car_type": "SUV",
  "currency": "AUD",
  "trend": [
    { "date": "2026-04-10", "price_per_day": 142.50 },
    { "date": "2026-04-11", "price_per_day": 138.00 },
    { "date": "2026-04-12", "price_per_day": 155.00 }
  ]
}
```

**Response `400`:** Date range exceeds 90 days.

---

## Car Search

### `GET /cars/available`

Returns all available cars for a selected date range, each with a predicted price per day. Called when the user selects a date in the calendar.

**Auth:** Public

**Availability logic (both must be true):**
1. `cars.status = 'active'`
2. No existing non-cancelled booking for that car overlaps the requested date range.

**Pricing logic:** For each available car, the prediction-service is called with the car's type, fuel type, and city/date context. The returned `price_per_day` is attached to each car result.

**Query parameters:**

| Parameter      | Type   | Required | Description                        |
|----------------|--------|----------|------------------------------------|
| `pickup_city`  | string | Yes      |                                    |
| `dropoff_city` | string | Yes      |                                    |
| `pickup_date`  | date   | Yes      | ISO 8601                           |
| `dropoff_date` | date   | Yes      | ISO 8601                           |
| `car_type_id`  | UUID   | No       | Filter by car type                 |
| `supplier_id`  | UUID   | No       | Filter by supplier                 |

**Response `200`:**
```json
{
  "cars": [
    {
      "id": "uuid",
      "model": "Toyota RAV4",
      "year": 2023,
      "brand": "Toyota",
      "car_type": "SUV",
      "fuel_type": "hybrid",
      "supplier": {
        "id": "uuid",
        "name": "Hertz Australia"
      },
      "pickup_location": {
        "id": "uuid",
        "city": "Brisbane",
        "address": "123 Adelaide St, Brisbane CBD"
      },
      "dropoff_location": {
        "id": "uuid",
        "city": "Sydney",
        "address": "45 George St, Sydney CBD"
      },
      "price_per_day": 142.50,
      "total_price": 570.00,
      "duration_days": 4,
      "currency": "AUD",
      "prediction_confidence": 0.87
    }
  ],
  "total": 12
}
```

---

### `GET /cars/{car_id}`

Full detail for a single car including specs, supplier info, and predicted price for the given date range.

**Auth:** Public

**Path parameters:**

| Parameter | Type | Description  |
|-----------|------|--------------|
| `car_id`  | UUID | The car's ID |

**Query parameters:**

| Parameter      | Type   | Required | Description |
|----------------|--------|----------|-------------|
| `pickup_date`  | date   | Yes      | ISO 8601    |
| `dropoff_date` | date   | Yes      | ISO 8601    |
| `pickup_city`  | string | Yes      |             |
| `dropoff_city` | string | Yes      |             |

**Response `200`:** Same shape as a single item in `GET /cars/available`. Note: `plate_number` is omitted (shown only post-booking for security).

**Response `404`:** Car not found.

---

## Bookings

### `POST /bookings`

Create a booking. The api-service re-checks availability and calls the prediction-service one final time to lock in the price. The `predicted_price_per_day` is stored permanently on the booking record and is not affected by future model changes.

**Auth:** Required

**Request body:**
```json
{
  "car_id": "uuid",
  "pickup_location_id": "uuid",
  "dropoff_location_id": "uuid",
  "pickup_date": "2026-04-10",
  "dropoff_date": "2026-04-14"
}
```

**Response `201`:**
```json
{
  "id": "uuid",
  "car": { "id": "uuid", "model": "Toyota RAV4", "year": 2023 },
  "pickup_location": { "city": "Brisbane", "address": "123 Adelaide St" },
  "dropoff_location": { "city": "Sydney", "address": "45 George St" },
  "pickup_date": "2026-04-10",
  "dropoff_date": "2026-04-14",
  "duration_days": 4,
  "predicted_price_per_day": 142.50,
  "total_price": 570.00,
  "currency": "AUD",
  "status": "confirmed",
  "created_at": "2026-04-01T10:30:00Z"
}
```

**Response `409`:** Car is no longer available for the selected dates.

---

### `GET /bookings`

List all bookings for the authenticated user, ordered by `created_at` descending.

**Auth:** Required

**Response `200`:**
```json
{
  "bookings": [
    {
      "id": "uuid",
      "car": { "model": "Toyota RAV4", "year": 2023 },
      "pickup_date": "2026-04-10",
      "dropoff_date": "2026-04-14",
      "total_price": 570.00,
      "status": "confirmed"
    }
  ],
  "total": 3
}
```

---

### `GET /bookings/{booking_id}`

Get full detail of a single booking. Only accessible by the booking's owner.

**Auth:** Required

**Path parameters:**

| Parameter    | Type | Description      |
|--------------|------|------------------|
| `booking_id` | UUID | The booking's ID |

**Response `200`:** Full booking object (same shape as `POST /bookings` response).

**Response `403`:** Booking belongs to a different user.

**Response `404`:** Booking not found.

---

### `PUT /bookings/{booking_id}/cancel`

Cancel a booking. Sets `status` to `cancelled`. The record is not deleted. Only the booking owner can cancel.

**Auth:** Required

**Path parameters:**

| Parameter    | Type | Description      |
|--------------|------|------------------|
| `booking_id` | UUID | The booking's ID |

**Response `200`:**
```json
{
  "id": "uuid",
  "status": "cancelled"
}
```

**Response `400`:** Booking is already cancelled or completed.

**Response `403`:** Not the booking owner.

---

## Admin — Supplier & Fleet Management

> These endpoints are for internal use to seed and manage data. Gated by the `is_admin` flag on the user account.

### `POST /admin/suppliers`

Create a new car supplier.

**Auth:** Required (admin)

**Request body:**
```json
{
  "name": "Hertz Australia",
  "abn": "12 345 678 901"
}
```

**Response `201`:** Created supplier object.

---

### `POST /admin/suppliers/{supplier_id}/locations`

Add a city branch to a supplier.

**Auth:** Required (admin)

**Path parameters:**

| Parameter     | Type | Description        |
|---------------|------|--------------------|
| `supplier_id` | UUID | The supplier's ID  |

**Request body:**
```json
{
  "city": "Brisbane",
  "country": "AU",
  "address": "123 Adelaide St, Brisbane CBD"
}
```

**Response `201`:** Created location object.

---

### `POST /admin/cars`

Add a car unit to a supplier's fleet. Default `status` is `active`.

**Auth:** Required (admin)

**Request body:**
```json
{
  "supplier_id": "uuid",
  "brand_id": "uuid",
  "car_type_id": "uuid",
  "model": "RAV4",
  "year": 2023,
  "plate_number": "123ABC",
  "home_location_id": "uuid"
}
```

**Response `201`:** Created car object.

---

### `PUT /admin/cars/{car_id}/status`

Update a car's availability status. This is the manual availability control gate (the second gate is booking-overlap checks).

**Auth:** Required (admin)

**Path parameters:**

| Parameter | Type | Description  |
|-----------|------|--------------|
| `car_id`  | UUID | The car's ID |

**Request body:**
```json
{
  "status": "maintenance"
}
```

Valid values: `active`, `inactive`, `maintenance`

**Response `200`:** Updated car object.

---

## Internal — Prediction Service Contract

The api-service calls the prediction-service internally. The frontend never calls this directly.

### `POST /predict/price`

**Request:**
```json
{
  "pickup_city": "Brisbane",
  "dropoff_city": "Auckland",
  "pickup_date": "2026-04-10",
  "dropoff_date": "2026-04-14",
  "car_type": "SUV",
  "fuel_type": "hybrid"
}
```

> Cross-country rentals (e.g. Brisbane → Auckland) are valid. The prediction-service handles the interpretation.

**Response:**
```json
{
  "price_per_day": 142.50,
  "currency": "AUD",
  "confidence": 0.87
}
```

**Redis cache key format:**
```
prediction:{pickup_city}:{dropoff_city}:{car_type}:{fuel_type}:{date}
```
Example: `prediction:Brisbane:Sydney:SUV:hybrid:2026-04-10`

TTL: `3600` seconds (1 hour)

---

## Error Codes

| Status | Meaning                                                   |
|--------|-----------------------------------------------------------|
| `400`  | Bad request — validation error or invalid state           |
| `401`  | Unauthorized — missing or invalid token                   |
| `403`  | Forbidden — authenticated but not permitted               |
| `404`  | Resource not found                                        |
| `409`  | Conflict — e.g. car no longer available for selected dates |
