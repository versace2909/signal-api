# Car Rental Dynamic Pricing — API Service

FastAPI backend for the Telemax 2026 Hackathon. Handles authentication, fleet management, booking, and dynamic price retrieval via an external prediction service.

---

## Tech Stack

| Component | Choice |
|---|---|
| Framework | FastAPI (Python, async) |
| Database | PostgreSQL 16 + SQLAlchemy async + Alembic |
| Cache | Redis 7 (prediction results, TTL 1h) |
| Auth | JWT access + refresh tokens (python-jose + passlib bcrypt) |
| HTTP client | httpx async (calls prediction-service) |
| Validation | Pydantic v2 |

---

## Prerequisites

- Python 3.12+
- Docker & Docker Compose
- PostgreSQL and Redis running (via docker-compose)

---

## Quick Start

### 1. Clone and set up environment

```bash
cp .env.example .env
# Edit .env if needed (SECRET_KEY, PREDICTION_SERVICE_URL, etc.)
```

### 2. Start infrastructure

```bash
docker-compose up -d postgres redis
```

### 3. Create and activate virtualenv

```bash
python -m venv .venv
source .venv/bin/activate      # macOS/Linux
# .venv\Scripts\activate       # Windows
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Run database migrations

```bash
alembic upgrade head
```

### 6. Seed demo data

```bash
python scripts/seed.py
```

This creates:
- Admin user: `admin@carrental.com` / `Admin1234!`
- Demo users: `alice@example.com`, `bob@example.com` / `Admin1234!`
- 5 suppliers, 16 locations across AU + NZ
- 10 brands, 9 car types, 18 cars

### 7. Start the server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API is available at: `http://localhost:8000/api/v1`
Interactive docs: `http://localhost:8000/docs`
ReDoc: `http://localhost:8000/redoc`

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/car_rental` | PostgreSQL connection string |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `SECRET_KEY` | — | JWT signing secret (min 32 chars) |
| `ALGORITHM` | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |
| `PREDICTION_SERVICE_URL` | `http://localhost:8001` | URL of the prediction microservice |
| `PREDICTION_STUB_MODE` | `true` | Use built-in mock prices instead of calling prediction-service |

---

## API Endpoints

Base URL: `/api/v1`

### Auth
| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/auth/register` | Public | Create account, returns tokens |
| POST | `/auth/login` | Public | Login, returns tokens |
| POST | `/auth/refresh` | Public | Exchange refresh token for new access token |

### Lookup
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/cities?country=AU\|NZ` | Public | Cities with active locations |
| GET | `/car-types` | Public | All car types and fuel classifications |
| GET | `/suppliers?city=X` | Public | Active suppliers, optionally filtered by city |

### Pricing
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/pricing/calendar` | Public | Cheapest price for each of the next 7 days |
| GET | `/pricing/trends` | Public | Price trend over up to 90 days for a city pair + car type |

### Cars
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/cars/available` | Public | Available cars with predicted prices for a date range |
| GET | `/cars/{car_id}` | Public | Single car detail with predicted price |

### Bookings
| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/bookings` | Required | Create booking (re-checks availability, locks price) |
| GET | `/bookings` | Required | List user's bookings |
| GET | `/bookings/{booking_id}` | Required | Single booking detail |
| PUT | `/bookings/{booking_id}/cancel` | Required | Cancel a booking |

### Admin
| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/admin/suppliers` | Admin | Create supplier |
| POST | `/admin/suppliers/{id}/locations` | Admin | Add location to supplier |
| POST | `/admin/car-brands` | Admin | Create car brand |
| POST | `/admin/car-types` | Admin | Create car type |
| POST | `/admin/cars` | Admin | Add car to fleet |
| PUT | `/admin/cars/{id}/status` | Admin | Update car status (active/inactive/maintenance) |

---

## Prediction Service Integration

The api-service calls an external prediction microservice for dynamic pricing. Configure `PREDICTION_SERVICE_URL` in `.env` when the prediction-service is ready.

**Contract:**
```
POST {PREDICTION_SERVICE_URL}/predict/price
{
  "pickup_city": "Brisbane",
  "dropoff_city": "Auckland",
  "pickup_date": "2026-04-10",
  "dropoff_date": "2026-04-14",
  "car_type": "SUV",
  "fuel_type": "hybrid"
}
→ { "price_per_day": 142.50, "currency": "AUD", "confidence": 0.87 }
```

While `PREDICTION_STUB_MODE=true`, the service returns deterministic mock prices based on car type and date (weekends +15%, type multipliers: SUV 1.4×, Sedan 1.0×, Hatchback 0.85×, Van 1.2×).

**Redis cache key format:**
```
prediction:{pickup_city}:{dropoff_city}:{car_type}:{fuel_type}:{date}
```
TTL: 3600 seconds.

---

## Running Tests

```bash
pytest
# or with coverage
pytest --tb=short -q
```

Tests use an in-memory SQLite database, a fake Redis dict, and a stub prediction client — no external services required.

---

## Project Structure

```
api-services/
├── app/
│   ├── main.py              # FastAPI app init, lifespan, router registration
│   ├── config.py            # Settings via pydantic-settings
│   ├── database.py          # Async SQLAlchemy engine + session
│   ├── dependencies.py      # get_db, get_current_user, get_current_admin, etc.
│   ├── models/              # SQLAlchemy ORM models
│   ├── schemas/             # Pydantic request/response schemas
│   ├── routers/             # FastAPI routers by domain
│   ├── services/            # Business logic layer
│   ├── clients/             # prediction_client.py — httpx wrapper
│   └── cache/               # redis_client.py — get/set helpers
├── alembic/                 # Migrations
│   └── versions/
├── scripts/
│   └── seed.py              # Demo data seeder (AU + NZ cities, suppliers, cars)
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_cars.py
│   └── test_bookings.py
├── .env.example
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## Geographic Coverage

**Australia:** Sydney, Melbourne, Brisbane, Perth, Adelaide, Hobart, Darwin, Canberra, Gold Coast, Cairns

**New Zealand:** Auckland, Wellington, Christchurch, Queenstown
