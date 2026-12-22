# Project Status

## Stage 1: Project Setup and Dataset Analysis — Complete
## Stage 1B: Environment Setup and Runtime Verification — Complete
## Stage 2: Database, Authentication and User Profiles — Complete
## Stage 3: Restaurant Search and Menu API — Complete

- [x] Deterministic simulated ETA service (`backend/app/services/eta.py`) using Haversine distance × road factor (`1.25`) ÷ speed (`22 km/h`), minimum travel floor (`5 min`), and city-centroid fallback.
- [x] Reusable catalogue service (`backend/app/services/catalogue.py`) enforcing combined same-dish constraints, stored dietary ceilings, allergen union exclusions, integer-paise budget caps, availability checks, deterministic sorting, and pagination.
- [x] REST endpoints (`backend/app/routers/restaurants.py`): `GET /api/restaurants/search`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu` (with `/search` registered before `/{restaurant_id}`).
- [x] Prompt-injection defense: raw restaurant descriptions omitted from agent-facing search and menu responses.
- [x] Stage 3 automated pytest suite (`tests/test_stage3.py`) added alongside Stage 1 and Stage 2 tests.
- [ ] Awaiting approval before proceeding to Stage 4.
