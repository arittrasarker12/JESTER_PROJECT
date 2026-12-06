# SmartFuel Backend (FastAPI + SQLAlchemy + JWT + SQLite)

Complete REST API backend for the **AI-Based SmartFuel** platform, built strictly according to the SmartFuel Software Requirements Specification (SRS).

## Folder Structure

```text
smartfuel-backend/
├── app/
│   ├── ai/                  # Pluggable AI provider interface & rule-based fallback ("Basic estimate")
│   ├── core/                # Config, salted PBKDF2 hashing, PyJWT auth (30-min expiry), RBAC, exceptions
│   ├── db/                  # SQLAlchemy engine/session (SQLite + PostgreSQL-compatible), safe migrations & seed script
│   ├── models/              # All 16 SRS Section 7.4 ERD entities & integrity constraints
│   ├── routers/             # Modular FastAPI routers (auth, stations, manager, customer, orders, delivery, admin, notifications, ai)
│   ├── schemas/             # Pydantic v2 request/response models
│   ├── services/            # Business logic, atomic stock reservation, order lifecycle, notifications, AI orchestration
│   └── main.py              # FastAPI app factory, CORS, lifespan seeding, exception handlers
├── tests/                   # Pytest suite verifying FRs, NFRs, concurrency, RBAC, AI integration & fallback
├── requirements.txt
└── README.md
```

## Quick Start

```powershell
cd C:\Users\PC\.gemini\antigravity\scratch\smartfuel-backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

Default seeded Admin credentials (for development/demo; override via env vars `SMARTFUEL_ADMIN_EMAIL` / `SMARTFUEL_ADMIN_PASSWORD`):
- Email: `admin@smartfuel.com`
- Password: `Admin@12345`

## AI Module Integration (`NFR-M1`, `AIR1–AIR8`)

The backend does **not** duplicate the AI team member's ML model. Instead, `app/ai/interface.py` discovers an external Python package (`SMARTFUEL_AI_MODULE`, default `smartfuel_ai`) or an in-process provider registered via `register_ai_provider(...)` exposing:
- `is_model_ready() -> bool`
- `forecast(station_id, grade, sales_history, start_time, hours=24)`
- `stockout(station_id, grade, available_litres, hourly_forecasts, start_time)`
- `recommend(customer_lat, customer_lng, grade, candidates)`
- `refuel(vehicle_id, tank_capacity_l, fillups, now)`

Whenever no trained model is available or a station has fewer than 14 days of `SALES_RECORD` history (`AIR7`, `NFR-AI3`), `app/ai/fallback.py` automatically supplies rule-based estimates labelled `"Basic estimate"`.

## Security & Account Lockout

- **Password Hashing (`NFR-S1`):** Salted PBKDF2-HMAC-SHA256 (`200,000` iterations).
- **JWT Sessions (`NFR-S5`):** HS256 tokens with a 30-minute expiry (`SMARTFUEL_TOKEN_EXPIRE_MINUTES`).
- **Account Lockout Protection:** After `5` consecutive incorrect password attempts (`SMARTFUEL_MAX_LOGIN_ATTEMPTS`), the account is locked for `15` minutes (`SMARTFUEL_LOCKOUT_MINUTES`, stored in `users.failed_login_attempts` and `users.locked_until`) across all 4 roles (`admin`, `customer`, `manager`, `delivery_partner`). Even a correct password is rejected during the lockout window (HTTP `423 ACCOUNT_LOCKED` with remaining time). After 15 minutes, the account automatically unlocks, and successful login resets the counter to `0`. Atomic SQL updates prevent race conditions and failed responses do not reveal whether an email exists.

## Delivery Partner Rating System

- **Shared `ratings` Table (`rating_type`: `'station'` | `'delivery_partner'`):** Extends the existing `Rating` model with `partner_id`, `order_id` (unique per order), `rating_type`, and `updated_at` while keeping all station ratings intact.
- **Customer Rating Endpoints:** `POST /api/orders/{order_id}/delivery-rating` (1–5 stars + optional review, only after `delivered`), `PUT /api/orders/{order_id}/delivery-rating` (update existing rating), and `GET /api/orders/{order_id}/delivery-rating`. `OrderOut` exposes `can_rate_delivery_partner`, `delivery_rating`, and `delivery_partner.average_rating`.
- **Delivery Partner Rating Profile & Dashboard:** `GET /api/delivery/partners/{partner_id}/ratings` (5-star average, total ratings, star breakdown, and reviews), `GET /api/delivery/ratings` (partner's own reviews), and `GET /api/delivery/dashboard` (per-partner isolated metrics & review history).

## Running Tests

```powershell
pytest -v
```
