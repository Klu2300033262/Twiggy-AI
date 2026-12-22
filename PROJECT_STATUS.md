# Project Status

## Stage 1: Project Setup and Dataset Analysis — Complete
## Stage 1B: Environment Setup and Runtime Verification — Complete
## Stage 2: Database, Authentication and User Profiles — Complete
## Stage 3: Restaurant Search and Menu API — Complete
## Stage 4: Cart Management and Centralized Safety Guardrails — Complete

- [x] Added `carts.version` via Alembic migration (`d5e8814afdc4_add_cart_version.py`).
- [x] Centralized deterministic guardrail engine (`backend/app/services/guardrails.py`).
- [x] Transactional cart service (`backend/app/services/cart.py`) with row locking (`FOR UPDATE`), single-restaurant active cart policy, exact integer-paise budget checks, parallel max-prep ETA, and version increments only on successful mutations.
- [x] REST cart API (`backend/app/routers/cart.py`): `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`.
- [x] Structured error codes (`DIET_VIOLATION`, `ALLERGEN_VIOLATION`, `ALLERGEN_DATA_UNKNOWN`, `RESTAURANT_CLOSED`, `CITY_MISMATCH`, `BUDGET_EXCEEDED`, `RESTAURANT_CONFLICT`, `INVALID_QUANTITY`, `DISH_NOT_FOUND`, `CART_ITEM_NOT_FOUND`, `FORBIDDEN`).
- [x] Full Stage 1–4 pytest suite added (`tests/test_stage4.py`).
- [ ] Awaiting approval before proceeding to Stage 5.
