# Backend API Plan — Car Rental Dynamic Pricing

## Overview

The backend consists of two services:

- **api-service** — the service we are building. FastAPI (Python). Handles all business logic, authentication, database access, and orchestration.
- **prediction-service** — built by another developer. Receives context about a rental request and returns a predicted price per day.

The `api-service` calls the `prediction-service` internally. The frontend only ever talks to the `api-service`.

---

## Technology Stack

| Component | Choice | Notes |
|---|---|---|
| Framework | FastAPI (Python) | Async by default, ideal for calling prediction-service concurrently |
| Database | PostgreSQL | Recommended — strong support for date range queries and UUID PKs |
| ORM | SQLAlchemy (async) | With Alembic for migrations |
| Cache | Redis | Cache prediction results by (city, date, car_type). TTL: 1 hour |
| Auth | JWT (access + refresh tokens) | `python-jose` + `passlib` |
| HTTP client | `httpx` (async) | For calling prediction-service |
| Validation | Pydantic v2 | Built into FastAPI |

---

## Service Architecture

```
┌─────────────────────────────────────────────────────┐
│                  backend system                     │
│                                                     │
│  ┌─────────────────┐         ┌────────────────────┐ │
│  │   api-service   │ ──────► │ prediction-service │ │
│  │  FastAPI :8000  │ ◄─────  │  (other dev)       │ │
│  └────────┬────────┘         └────────────────────┘ │
│           │                           ▲              │
│           ▼                           │              │
│  ┌─────────────────┐     ┌────────────────────────┐ │
│  │   PostgreSQL    │     │        Redis           │ │
│  │ primary database│     │  prediction cache 1h   │ │
│  └─────────────────┘     └────────────────────────┘ │
└─────────────────────────────────────────────────────┘
         ▲
         │
┌─────────────────┐
│ frontend client │
└─────────────────┘
```

**Why Redis?** The 7-day calendar view calls the prediction-service up to 7 times per page load. Caching predictions keyed by `(pickup_city, dropoff_city, car_type, date)` with a 1-hour TTL prevents hammering the prediction-service and keeps the calendar response fast.

---

## Database Schema

### Design decisions

- `cars` represents a **specific physical unit** — a vehicle in a supplier's fleet. There is no `price` column on `cars` because price is always computed at query time via the prediction-service.
- `cars.status` is a supplier-controlled enum (`active`, `inactive`, `maintenance`). This is the manual availability gate. Booking-overlap is the second gate — both must pass for a car to be available.
- `cars.home_location_id` records which branch a car normally lives at. This is separate from `bookings.pickup_location_id` because a car can be picked up away from its home branch (one-way rental).
- `bookings.predicted_price_per_day` is stored at booking creation time to lock in the price the user was shown. Future model changes do not affect historical bookings.

### Tables

#### `users`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `email` | VARCHAR | Unique, not null |
| `password_hash` | VARCHAR | bcrypt hash |
| `full_name` | VARCHAR | |
| `is_admin` | BOOLEAN | Default `false`. Gates admin endpoints |
| `created_at` | TIMESTAMP | |

#### `car_suppliers`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `name` | VARCHAR | e.g. "Hertz Australia" |
| `abn` | VARCHAR | Australian Business Number |
| `is_active` | BOOLEAN | Soft disable a supplier |
| `created_at` | TIMESTAMP | |

#### `supplier_locations`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `supplier_id` | UUID | FK → `car_suppliers` |
| `city` | VARCHAR | e.g. "Brisbane", "Auckland" |
| `country` | VARCHAR | `AU` or `NZ` |
| `address` | VARCHAR | Street address of branch |
| `is_active` | BOOLEAN | |

#### `car_brands`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `name` | VARCHAR | e.g. "Toyota", "BMW" |

#### `car_types`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `name` | VARCHAR | e.g. "SUV", "Sedan", "Van" |
| `fuel_type` | VARCHAR | `hybrid`, `petrol`, `diesel`, `electric` |

#### `cars`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `supplier_id` | UUID | FK → `car_suppliers` |
| `brand_id` | UUID | FK → `car_brands` |
| `car_type_id` | UUID | FK → `car_types` |
| `model` | VARCHAR | e.g. "Camry", "RAV4" |
| `year` | INTEGER | Manufacturing year |
| `plate_number` | VARCHAR | Unique |
| `status` | VARCHAR | enum: `active`, `inactive`, `maintenance` |
| `home_location_id` | UUID | FK → `supplier_locations` |
| `created_at` | TIMESTAMP | |

#### `bookings`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `user_id` | UUID | FK → `users` |
| `car_id` | UUID | FK → `cars` |
| `pickup_location_id` | UUID | FK → `supplier_locations` |
| `dropoff_location_id` | UUID | FK → `supplier_locations` |
| `pickup_date` | DATE | |
| `dropoff_date` | DATE | |
| `predicted_price_per_day` | DECIMAL | Locked at booking creation time |
| `total_price` | DECIMAL | `predicted_price_per_day × duration_days` |
| `status` | VARCHAR | enum: `confirmed`, `cancelled`, `completed` |
| `created_at` | TIMESTAMP | |

### Relationships

```
car_suppliers   ||--o{  supplier_locations   (has many locations)
car_suppliers   ||--o{  cars                 (owns fleet)
car_brands      ||--o{  cars                 (categorises)
car_types       ||--o{  cars                 (categorises)
cars            ||--o{  bookings             (reserved in bookings)
supplier_locations ||--o{ bookings           (pickup location)
supplier_locations ||--o{ bookings           (dropoff location)
supplier_locations ||--o{ cars               (home branch of car)
users           ||--o{  bookings             (user places bookings)
```

---

## Prediction-Service Contract

This is the agreed interface between `api-service` and `prediction-service`.

### Request

```
POST /predict/price
Content-Type: application/json
```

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

> **Note:** `pickup_city` and `dropoff_city` span both AU and NZ cities. Cross-country rentals (e.g. Brisbane → Auckland) are valid inputs — the prediction-service is responsible for interpreting them.

### Response

```json
{
  "price_per_day": 142.50,
  "currency": "AUD",
  "confidence": 0.87
}
```

**Design note:** The prediction-service does not receive individual car IDs or supplier IDs. It only receives market context (city pair, dates, car type). This keeps the services decoupled — the prediction model does not need to know about the fleet database.

**Communication method:** To be confirmed (REST HTTP assumed for now). The `api-service` wraps the prediction-service call behind an internal `PredictionClient` class so the transport layer can be swapped to gRPC or a message queue later with no change to business logic.

---

## API Endpoints

Base URL: `http://localhost:8000/api/v1`

All authenticated endpoints require `Authorization: Bearer <token>` header.

---

### Auth

#### `POST /auth/register`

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

#### `POST /auth/login`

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

#### `POST /auth/refresh`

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

### Reference / Lookup Data

#### `GET /cities`

List all cities that have at least one active supplier location. Used to populate the pickup and drop-off city dropdowns in the UI. Covers Australian capitals, NZ capitals, and regional centres.

**Auth:** Public

**Query params:**

| Param | Type | Required | Notes |
|---|---|---|---|
| `country` | string | No | Filter by country code: `AU` or `NZ` |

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

> **Seeded cities:** The above list represents the minimum coverage for a good demo. All must have at least one active supplier location seeded via the admin endpoints.

---

#### `GET /car-types`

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

---

#### `GET /suppliers`

List active suppliers, optionally filtered by city. Returns name and ID only — used for the optional supplier filter in the search UI.

**Auth:** Public

**Query params:**

| Param | Type | Required | Notes |
|---|---|---|---|
| `city` | string | No | Filter by city name |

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

### Pricing Calendar — 7-Day View

#### `GET /pricing/calendar`

Returns the **cheapest available price** across all suppliers and car types for each of the next 7 days starting from `pickup_date`. This powers the date picker calendar in the UI.

**Auth:** Public

**How it works internally:**
1. For each of the 7 days, check Redis cache for `(pickup_city, dropoff_city, date)`.
2. Cache miss: call prediction-service with the most common car type as a baseline, take the result as the day's cheapest price. Store in Redis with TTL of 1 hour.
3. Return all 7 days in a single response.

**Query params:**

| Param | Type | Required | Notes |
|---|---|---|---|
| `pickup_city` | string | Yes | e.g. "Brisbane" |
| `dropoff_city` | string | Yes | e.g. "Sydney" |
| `pickup_date` | date | Yes | ISO 8601, e.g. "2026-04-10" |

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

### Pricing Trends — Analytics View

#### `GET /pricing/trends`

Returns predicted price-per-day for a city pair over a longer date window (up to 90 days). Used by the frontend to render a price trend chart so users can identify cheap periods before they choose specific dates.

**Auth:** Public

**How it works internally:**
1. Generate a date series from `start_date` to `end_date` (max 90 days).
2. For each date, check Redis cache with the standard key format.
3. Cache miss: call prediction-service. Store result with TTL of 1 hour.
4. All calls are made concurrently (`asyncio.gather`).

**Query params:**

| Param | Type | Required | Notes |
|---|---|---|---|
| `pickup_city` | string | Yes | |
| `dropoff_city` | string | Yes | |
| `car_type_id` | UUID | Yes | Which car type to price |
| `start_date` | date | Yes | ISO 8601 |
| `end_date` | date | Yes | ISO 8601. Max 90 days from `start_date` |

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

### Car Search — Date Detail View

#### `GET /cars/available`

Returns all available cars for a selected date range, each with a predicted price per day. This is called when the user clicks a date in the calendar.

**Auth:** Public

**Availability logic (both conditions must be true):**
1. `cars.status = 'active'`
2. No existing booking for that car overlaps the requested `pickup_date` to `dropoff_date`

**Pricing logic:** For each available car, call prediction-service with the car's type, fuel type, and the city/date context. Attach the returned `price_per_day` to the car result.

**Query params:**

| Param | Type | Required | Notes |
|---|---|---|---|
| `pickup_city` | string | Yes | |
| `dropoff_city` | string | Yes | |
| `pickup_date` | date | Yes | ISO 8601 |
| `dropoff_date` | date | Yes | ISO 8601 |
| `car_type_id` | UUID | No | Filter by car type |
| `supplier_id` | UUID | No | Filter by supplier |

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

#### `GET /cars/{car_id}`

Full detail for a single car including specs, supplier info, and predicted price for the given date range.

**Auth:** Public

**Query params:**

| Param | Type | Required | Notes |
|---|---|---|---|
| `pickup_date` | date | Yes | ISO 8601 |
| `dropoff_date` | date | Yes | ISO 8601 |
| `pickup_city` | string | Yes | |
| `dropoff_city` | string | Yes | |

**Response `200`:** Same shape as a single item in `/cars/available` above, plus `plate_number` is omitted (shown only post-booking for security).

**Response `404`:** Car not found.

---

### Bookings

#### `POST /bookings`

Create a booking. The api-service re-checks availability and calls the prediction-service one final time to lock in the price. The `predicted_price_per_day` is stored permanently on the booking record.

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

#### `GET /bookings`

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

#### `GET /bookings/{booking_id}`

Get full detail of a single booking. Only accessible by the booking's owner.

**Auth:** Required

**Response `200`:** Full booking object (same as `POST /bookings` response).

**Response `403`:** Booking belongs to a different user.

**Response `404`:** Booking not found.

---

#### `PUT /bookings/{booking_id}/cancel`

Cancel a booking. Sets `status` to `cancelled`. Does not delete the record. Only the booking owner can cancel.

**Auth:** Required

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

### Admin — Supplier & Fleet Management

> These endpoints are for internal use to seed data and manage the fleet. A basic admin role check (`is_admin` flag on `users`) should gate these endpoints.

#### `POST /admin/suppliers`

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

#### `POST /admin/suppliers/{supplier_id}/locations`

Add a city branch to a supplier.

**Auth:** Required (admin)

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

#### `POST /admin/cars`

Add a car unit to a supplier's fleet.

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

**Response `201`:** Created car object. Default `status` is `active`.

---

#### `PUT /admin/cars/{car_id}/status`

Supplier manually sets a car's status. This is the manual availability control gate.

**Auth:** Required (admin)

**Request body:**
```json
{
  "status": "maintenance"
}
```

Valid values: `active`, `inactive`, `maintenance`

**Response `200`:** Updated car object.

---

## Project Structure

```
api-service/
├── app/
│   ├── main.py                  # FastAPI app init, router registration
│   ├── config.py                # Settings (env vars via pydantic-settings)
│   ├── database.py              # SQLAlchemy async engine + session
│   ├── models/                  # SQLAlchemy ORM models
│   │   ├── user.py
│   │   ├── supplier.py
│   │   ├── car.py
│   │   └── booking.py
│   ├── schemas/                 # Pydantic request/response schemas
│   │   ├── auth.py
│   │   ├── car.py
│   │   ├── booking.py
│   │   └── pricing.py
│   ├── routers/                 # FastAPI routers by domain
│   │   ├── auth.py
│   │   ├── lookup.py
│   │   ├── pricing.py
│   │   ├── cars.py
│   │   ├── bookings.py
│   │   └── admin.py
│   ├── services/                # Business logic layer
│   │   ├── auth_service.py
│   │   ├── car_service.py
│   │   ├── booking_service.py
│   │   └── pricing_service.py
│   ├── clients/
│   │   └── prediction_client.py # httpx wrapper for prediction-service
│   ├── cache/
│   │   └── redis_client.py      # Redis get/set helpers
│   └── dependencies.py          # get_db, get_current_user, etc.
├── alembic/                     # Database migrations
│   └── versions/
├── scripts/
│   └── seed.py                  # Seed AU + NZ cities, suppliers, car types, and fleet
├── tests/
│   ├── test_auth.py
│   ├── test_cars.py
│   └── test_bookings.py
├── .env.example
├── requirements.txt
└── docker-compose.yml
```

---

## Build Order (Hackathon Sequence)

1. **Scaffold** — FastAPI app, config, database connection, Alembic init
2. **Models & migrations** — all SQLAlchemy models (including `is_admin` on users, `country` on supplier_locations), run first migration
3. **Auth** — register, login, refresh, JWT middleware, `get_current_user` dependency
4. **Prediction client stub** — `PredictionClient` class returning mock data so all other development is unblocked
5. **Reference endpoints** — `/cities` (with country filter), `/car-types`, `/suppliers`
6. **Admin endpoints** — supplier and fleet management; needed early to seed demo data
7. **Seed script** — populate AU capitals (Brisbane, Sydney, Melbourne, Perth, Adelaide, Hobart, Darwin, Canberra) + regional centres (Gold Coast, Cairns) + NZ cities (Auckland, Wellington, Christchurch, Queenstown) with at least 2 suppliers and varied car types per city
8. **Pricing calendar** — `GET /pricing/calendar` with Redis caching
9. **Pricing trends** — `GET /pricing/trends` (up to 90-day window, concurrent prediction calls)
10. **Car search** — `GET /cars/available`, `GET /cars/{car_id}`
11. **Bookings** — `POST /bookings`, `GET /bookings`, `GET /bookings/{id}`, cancel
12. **Swap stub for real prediction client** — once the other developer is ready

---

## Key Technical Notes

**Availability overlap query (PostgreSQL)**

To check if a car has no conflicting booking, use a date range exclusion query:

```sql
SELECT * FROM cars c
WHERE c.status = 'active'
AND NOT EXISTS (
  SELECT 1 FROM bookings b
  WHERE b.car_id = c.id
  AND b.status != 'cancelled'
  AND b.pickup_date < :dropoff_date
  AND b.dropoff_date > :pickup_date
)
```

**Concurrent prediction calls**

When `/cars/available` returns many cars, call the prediction-service concurrently rather than sequentially:

```python
import asyncio

async def enrich_cars_with_prices(cars, context):
    tasks = [prediction_client.get_price(car, context) for car in cars]
    prices = await asyncio.gather(*tasks)
    for car, price in zip(cars, prices):
        car.price_per_day = price
    return cars
```

**Redis cache key format**

```
prediction:{pickup_city}:{dropoff_city}:{car_type}:{fuel_type}:{date}
```

Example: `prediction:Brisbane:Sydney:SUV:hybrid:2026-04-10`

City names are used as-is (no country prefix needed — city names across AU and NZ are unique in the seeded dataset).

TTL: 3600 seconds (1 hour)

**Database recommendation**

PostgreSQL is strongly recommended over MySQL for this project due to native UUID support, better date range query performance, and `EXCLUDE USING gist` constraint support (which can enforce no overlapping bookings at the database level as a future improvement).