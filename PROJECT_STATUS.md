# Project Status

## Stages 1–10B — Complete

- [x] **Stages 1–1B**: Monorepo, official `twiggy_genie_v1` dataset preserved & validated, PostgreSQL 16 + Alembic + FastAPI + Vite verified.
- [x] **Stage 2**: 10-table schema, idempotent seeding (`120` restaurants, `3,000` dishes), Argon2id + JWT auth, profiles, addresses, `POST /api/eval/token`.
- [x] **Stage 3**: Safe restaurant search, menu API, deterministic Haversine ETA service, prompt-injection defense.
- [x] **Stage 4**: Transactional cart management (`FOR UPDATE`), versioning, centralized guardrails, single-restaurant policy.
- [x] **Stage 5**: SHA-256 hashed confirmation IDs, high-value two-step challenge (`> INR 2,000`), persistent lifecycle simulator (`PLACED -> DELIVERED` / `CANCELLED`).
- [x] **Stage 6–6B**: Official Python MCP SDK (`mcp 2.4.0`) remote Streamable HTTP server at `/mcp` with all 8 mandatory tools verified live.
- [x] **Stage 7–7C**: Gemini (`gemini-3.5-flash-lite`) + MCP agent runner, deterministic consent gate, persistent conversations, and verified active conversation budget fix (`INR 300` blocked `INR 368`, final order `INR 184`).
- [x] **Stage 8**: Light Twiggy Orange React + Vite + TypeScript + Tailwind frontend matching the reference mockup.
- [x] **Stage 9–9B**: SSE streaming for chat (`POST /api/chat/conversations/{id}/stream`) and order tracking (`GET /api/orders/{order_id}/stream`), Preference Memory API + **"Genie remembers"** UI.
- [x] **Stage 10–10B**: Deterministic test suite passing (**36 passed, 1 warning in 9.63s**), official intent evaluation runner executed live on 6 official intents (**6/6 passed, 0 violations, avg_tools=2.83, mean_latency=17716.2ms**), saved in `evaluation/results/initial_results.{json,csv}` and `evaluation/reports/evaluation_summary.md`.
- [ ] Full 40-intent benchmark (`--all`) and token usage cost tracking remain optional follow-ups before Stage 11.
