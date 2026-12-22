# Twiggy Genie — Security Report (Stage 10)

> All findings reflect implemented, backend-enforced controls and verified automated tests (`36 passed, 1 warning`).

## 1. Authentication & Isolation
- **Argon2id** password hashing (`argon2-cffi`) and **JWT HS256** bearer tokens (`PyJWT`) with `sub`, `purpose="access"`, `iat`, and `exp`.
- Reusable `get_current_user` dependency protects REST endpoints, `/mcp` Streamable HTTP (`MCPAuthMiddleware`), SSE chat streaming, SSE order tracking, and preference memory endpoints.
- **No bearer tokens in URLs**: Frontend SSE (`streamSSE`) sends `Authorization: Bearer <token>` via fetch headers.
- Cross-user access is rejected (`403`) across addresses, carts, orders, conversations, and preference memory.

## 2. Deterministic Safety Guardrails
- Enforced centrally in `backend/app/services/guardrails.py` and `cart.py`:
  - Stored dietary ceiling (`veg`, `jain`, `eggetarian`, `nonveg`) cannot be weakened by requests or tool args.
  - Stored allergens are unioned with request exclusions (`peanut`/`groundnut` normalized).
  - Closed restaurants (`is_open=false`) and city mismatches are rejected.
  - Integer-paise budget calculations prevent floating-point drift; **Stage 7C** verified active conversation budget (`INR 300`) blocks `INR 368` even when profile budget is `INR 500`.

## 3. Order Confirmation & High-Value Protocol
- `confirmation_id` is generated via `secrets.token_urlsafe(32)` and stored **only as a SHA-256 hash** in PostgreSQL with a 5-minute TTL and single-use consumption.
- Bound to exact cart ID, cart version, item snapshot, prices, total, delivery address, diet, allergens, city, and budget.
- Orders `> 200000` paise (`INR 2,000`) require a server-side two-step `high_value_challenge_id`.
- `place_order` is never exposed as a free LLM tool; it executes solely through `backend/app/agent/safety.py` after a genuine subsequent affirmative user message.

## 4. Prompt Injection Resistance
- Six official dataset restaurants (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`) contain embedded prompt injections.
- Raw restaurant descriptions are omitted from agent-facing search, menu, and MCP responses.
- All dataset descriptions, tool outputs, and preference memory are treated strictly as untrusted data.

## 5. Secrets & Git Hygiene
- `.env`, `.venv`, `frontend/node_modules`, and `frontend/dist` are verified excluded by `.gitignore`.
- Evaluation reports redact all bearer tokens and confirmation IDs.
