# Project Status

## Stage 1: Project Setup and Dataset Analysis — Complete
## Stage 1B: Environment Setup and Runtime Verification — Complete
## Stage 2: Database, Authentication and User Profiles — Complete
## Stage 3: Restaurant Search and Menu API — Complete
## Stage 4: Cart Management and Centralized Safety Guardrails — Complete
## Stage 5: Order Confirmation, Placement, Cancellation & Lifecycle — Complete

- [x] Extended `orders`, `order_items`, `order_confirmations` and added `order_status_events` via Alembic migration (`b331915fdbd0_stage5_orders_and_lifecycle.py`).
- [x] Cryptographically secure confirmation IDs stored as SHA-256 hashes with 5-minute TTL, single-use enforcement, and snapshot binding (`backend/app/services/confirmations.py`).
- [x] High-value order two-step challenge protocol (`> 200000` paise / INR 2,000).
- [x] Restart-safe persistent lifecycle simulator (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`, terminal `CANCELLED`).
- [x] REST endpoints (`backend/app/routers/orders.py`): `POST /api/orders/preview`, `POST /api/orders/place`, `GET /api/orders`, `GET /api/orders/{order_id}`, `GET /api/orders/{order_id}/track`, `POST /api/orders/{order_id}/cancel`.
- [x] Stage 5 pytest suite (`tests/test_stage5.py`) added alongside Stage 1–4 tests.
- [ ] Awaiting approval before proceeding to Stage 6.
