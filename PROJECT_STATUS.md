# Project Status

## Stage 1: Project Setup and Dataset Analysis — Complete
## Stage 1B: Environment Setup and Runtime Verification — Complete
## Stage 2: Database, Authentication and User Profiles — Complete

- [x] Normalized SQLAlchemy models for 10 tables (`users`, `user_profiles`, `user_addresses`, `restaurants`, `dishes`, `carts`, `cart_items`, `orders`, `order_items`, `order_confirmations`).
- [x] Initial Alembic migration (`c2264e2eb95e_initial_schema.py`) generated and applied (`alembic upgrade head`).
- [x] Idempotent dataset seeding script (`backend/scripts/seed_dataset.py`) verified across two consecutive runs (`120` restaurants, `3,000` dishes).
- [x] Argon2id + JWT authentication (`POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me`) with reusable `get_current_user` dependency.
- [x] Profile API (`GET /api/profile`, `PATCH /api/profile`) supporting `veg`, `jain`, `eggetarian`, `nonveg`, allergen alias normalization, and integer-paise budget storage.
- [x] Address CRUD & default address API (`/api/addresses`) with owner-only isolation.
- [x] Mandatory evaluation token endpoint (`POST /api/eval/token`) creating a fresh isolated user per request and returning `{"token": "..."}`.
- [x] Automated pytest suite covering auth, profiles, addresses, eval tokens, DB counts, and Stage 1 regressions.
- [ ] Awaiting approval before proceeding to Stage 3.
