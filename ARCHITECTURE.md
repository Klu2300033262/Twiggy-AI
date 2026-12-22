# Architecture

## High-Level System

1. **Twiggy Commerce API (`backend/`)**
   - FastAPI service backed by PostgreSQL 16 (SQLAlchemy 2.x + Alembic).
   - Authoritative source for users, profiles, addresses, restaurants, dishes, carts, orders, and backend-enforced safety rules.
2. **Authenticated Remote MCP Server (planned — Stage 4+)**
   - Official Python MCP SDK, reusing the exact same JWT bearer authentication dependency (`app.security.get_current_user`).
3. **Genie AI Web Agent (`frontend/` + LangGraph + Gemini, planned)**
   - React + Vite + TypeScript + Tailwind CSS frontend with SSE streaming.

## Stage 2 Database Schema

Ten normalized tables managed via Alembic (`c2264e2eb95e_initial_schema.py`):
- `users` (UUID PK, unique normalized email, Argon2id `password_hash`, `is_eval_user`, UTC timestamps)
- `user_profiles` (1:1 `user_id`, `city`, `diet` CHECK enum, `allergens` JSONB, `allergens_raw` JSONB, `default_budget_paise`)
- `user_addresses` (1:N `user_id`, `label`, `address_line`, `city`, optional `lat`/`lng`, `is_default`)
- `restaurants` (original dataset ID PK `R001`–`R120`, `city`, `cuisine`, untrusted `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`)
- `dishes` (original dataset ID PK `D0001`–`D3000`, FK `restaurant_id`, `veg_type`, `jain_friendly`, `spice_level` 0–5, `allergens` JSONB, integer `price_paise`, `prep_minutes`, `rating`)
- `carts`, `cart_items` (ownership-scoped cart schema prepared for Stage 3)
- `orders`, `order_items`, `order_confirmations` (ownership-scoped order schema prepared for Stage 3)

## Dietary Compatibility Matrix

| Profile Diet | `veg` dish | `egg` dish | `nonveg` dish | Requires `jain_friendly` |
| --- | :---: | :---: | :---: | :---: |
| `veg` | Yes | No | No | No |
| `jain` | Yes | No | No | Yes |
| `eggetarian` | Yes | Yes | No | No |
| `nonveg` | Yes | Yes | Yes | No |

## Allergen Normalization

- Common aliases are normalized to canonical identifiers (`peanuts`/`groundnut`/`groundnuts` → `peanut`, `milk`/`lactose` → `dairy`, `wheat` → `gluten`, `soya`/`soybean` → `soy`, `prawn`/`prawns`/`shrimp`/`crab`/`lobster` → `shellfish`, `eggs` → `egg`).
- Unknown allergens are lowercased/underscored and **preserved** (never silently discarded).
- Original user strings are preserved in `allergens_raw`.

## Authentication & User Isolation

- Argon2id hashing (`argon2-cffi`) and JWT bearer tokens (`PyJWT`, HS256, `sub`, `purpose="access"`, `iat`, `exp`).
- Reusable `get_current_user` dependency and `ensure_owner` helper scope all user-owned resources to the authenticated user.
- `POST /api/eval/token` creates a fresh, isolated `is_eval_user=True` account and independent profile on every request, returning `{"token": "<jwt>"}`.
