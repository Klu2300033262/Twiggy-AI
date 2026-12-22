# Architecture

## High-Level System

1. **Twiggy Commerce API (`backend/`)**
   - FastAPI service backed by PostgreSQL (SQLAlchemy 2.x + Alembic).
   - Authoritative source for restaurants, dishes, carts, orders, and backend-enforced safety rules (diet, allergens, closed restaurants, confirmation gates, address integrity, high-value re-confirmation).
2. **Authenticated Remote MCP Server (planned)**
   - Built with the official Python MCP SDK.
   - Exposes commerce operations as authenticated MCP tools.
3. **Genie AI Web Agent (`frontend/` + LangGraph + Gemini, planned)**
   - React + Vite + TypeScript + Tailwind CSS frontend.
   - Communicates via SSE streaming and consumes actual MCP tools—never bypassing MCP.

## Stage 1 Scope

- Monorepo layout (`frontend`, `backend`, `data`, `tests`, `evals`, `docs`).
- Official `twiggy_genie_v1` dataset preserved unmodified in `data/raw/`.
- Dataset validation script (`data/scripts/validate_dataset.py`) and report (`docs/DATASET_ANALYSIS.md`).
- Minimal FastAPI backend with `/health` endpoint and SQLAlchemy/Alembic wiring.
- Minimal React/Vite/Tailwind frontend displaying backend connectivity.
- Docker Compose configuration for PostgreSQL, backend, and frontend.
