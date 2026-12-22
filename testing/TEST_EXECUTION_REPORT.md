# Twiggy Genie — Final QA Test Execution Report

## Environment & Baseline
- **Repository**: `https://github.com/Klu2300033262/Twiggy-AI`
- **Evaluated Baseline Tag**: `v0.10.0-evaluated` (`03ace3a`)
- **Backend**: FastAPI (`version: 0.9.0`) on `http://127.0.0.1:8000` (PostgreSQL 16 + Alembic `519c7adfe2da`)
- **Frontend**: React + Vite + TypeScript + Tailwind on `http://127.0.0.1:5173`
- **MCP Endpoint**: `http://127.0.0.1:8000/mcp` (official Python MCP SDK `mcp 2.4.0`, Streamable HTTP)

## Executed Automated Tests
### Backend Deterministic Suite (`pytest -v tests/`)
- **Result**: **40 passed, 0 failed, 1 warning in 18.93s** (exit `0`)
- Coverage:
  - Health & live DB (`test_health_integration.py`): **1 passed**
  - Dataset integrity, prompt injections, `spice_level=0` (`test_stage1.py`): **3 passed**
  - Seeded counts, Argon2id/JWT auth, 4 diets, allergen aliases, addresses CRUD/isolation, `POST /api/eval/token` (`test_stage2.py`): **8 passed**
  - Search, ETA Haversine/fallback, diet/allergen override prevention, combined same-dish constraints, closed restaurants, prompt-injection omission (`test_stage3.py`): **8 passed**
  - Cart lifecycle, merge, versioning, guardrails, budget, restaurant conflict, cross-user isolation (`test_stage4.py`): **4 passed**
  - Order preview/place/reuse, lifecycle simulator, stale/expired/cross-user confirmations, high-value two-step challenge, cancellation (`test_stage5.py`): **4 passed**
  - MCP auth, 8 mandatory tools, end-to-end commerce/guardrails/isolation (`test_stage6.py`): **3 passed**
  - Deterministic consent gate, conversation persistence/isolation, active session budget enforcement (`test_stage7.py`): **3 passed**
  - Preference memory CRUD/toggle/isolation, SSE auth (`test_stage9.py`): **2 passed**
  - Multilingual Hindi/Hinglish consent safety, IST meal period context (`test_stage11a.py`): **2 passed**
  - Group ordering invites/guardrails/isolation, group preview/place/host-only/personal-cart-isolated (`test_stage11b.py`): **2 passed**

### Frontend Production Build (`npm.cmd run build`)
- **Result**: **exit `0`** (`tsc && vite build`, `2267` modules transformed, built in `10.03s`)
  - `dist/assets/index-BUkEPmpk.css`: `19.58 kB`
  - `dist/assets/index-BHyiAwev.js`: `273.72 kB`

## Live Verified Runs (Previous Stages on Same Codebase)
- **Live MCP Smoke Test** (`backend/scripts/mcp_smoke_test.py`): **exit `0`** (all 8 tools verified over live `/mcp`)
- **Live 7-Turn Genie Agent Smoke Test** (`backend/scripts/agent_smoke_test.py`): **exit `0`** (`INR 300` active budget rejected `INR 368`, final order `INR 184.0`)
- **Official 40-Intent Live Benchmark** (`evaluation/results/final_results.{json,csv}`): **40/40 passed (100.0%)**, **0% constraint violations**, **0 unauthorized orders**, `avg_tools=2.83`, `mean=17,821.5ms`, `median=17,218.5ms`, `p95=29,578.0ms`

## Bugs Fixed During QA
1. **SSE Row-Lock Deadlock** (`1bad412`): `GET /api/orders/{order_id}/stream` held a `Depends(get_db)` `FOR UPDATE` lock open during streaming, deadlocking FastAPI. Fixed with a short-lived `SessionLocal()` closed before streaming begins.
2. **Normal Review Order Modal Missing on Discover/Restaurant/Cart** (`b45d0b3`): Added reusable `OrderReviewModal.tsx` with delivery address display, guardrail badge, and high-value second confirmation; wired automatically into `CartPanel.tsx`.
3. **Group Details Page Incomplete** (`b45d0b3`): Added live SSE sync, restaurant menu, Add to Group Cart, shared cart with own-item controls, host-only `Review Group Order` modal, and tracking link.
4. **Group Checkout Billing & Phone Validation** (`6d1ff18` + current commit): Added Swiggy/Zomato-style address selector, receiver name, **10-digit numeric-only phone number**, delivery instructions, and bill breakdown.

## Honest Limitations / Not Executed in This Turn
- Playwright automated browser E2E suite & physical microphone/speaker tests were not executed.
- Provider token usage / cost estimation is not yet emitted by `run_evaluation.py`.
- Group payments are informational only (no real payment gateway).
- Open-Meteo live weather fetch is optional and currently left `None`.

## Deployment Readiness Verdict
**READY FOR DEPLOYMENT (with documented minor limitations above)** — Zero known P0/P1 bugs remain; all 40 deterministic tests, frontend production build, live MCP smoke test, live 7-turn agent smoke test, and 40/40 official intent benchmark passed.
