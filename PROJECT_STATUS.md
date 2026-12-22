# Project Status

## Stages 1–12 (Final Enhancement & Verification) — Complete

- Baseline evaluated tag preserved: `v0.10.0-evaluated` (`03ace3a` — 40/40 official intents passed).
- Deployed pre-final backup tag: `v0.11.4-pre-final` (`dbf1049`).
- **Stage 11A**: Voice hooks (`useSpeechRecognition.ts`, `useTextToSpeech.ts`), `en-IN`/`hi-IN` language selector, Hindi/Hinglish consent safety, `Asia/Kolkata` meal context + cached Open-Meteo advisory weather (`backend/app/services/context.py`).
- **Stage 11B–11C (Group Ordering)**: Normalized tables (`group_orders`, `group_members`, `group_invites`, `group_cart_items`), SHA-256 hashed invites, per-participant safety validation, host-only preview/place/cancel, high-value two-step confirmation (`> INR 2,000`), and SSE tracking.
- **Final Enhancement & Verification**:
  - Compiled LangGraph `StateGraph` (`genie_graph`) wired directly into `run_genie_turn` (`backend/app/agent/graph.py` + `runner.py`).
  - Genuine Gemini `astream` SSE streaming (`tool_start`, `tool_end`, `text_delta`, `recommendations`, `cart_update`, `confirmation_required`, `high_value_confirmation_required`, `order_placed`, `message_end`).
  - Real Gemini `usage_metadata` capture (`input_tokens`, `output_tokens`, `total_tokens`, `model_calls`) and cost estimation (`$0.30/1M` input, `$2.50/1M` output).
  - Preference memory (`UserPreferenceMemory`) + delivered order history wired into Genie when `memory_enabled=True` (strictly isolated per user).
  - Backend 10-digit ASCII phone validation on `PlaceOrderRequest` and `GroupPlaceRequest`.
  - Deterministic pytest suite: **46 passed, 1 warning in 10.84s**.
  - Frontend production build (`tsc && vite build`): **passed in 10.74s**.
  - Live MCP smoke test (`mcp_smoke_test.py`): **passed** (all 8 tools over Streamable HTTP).
  - Live Gemini + MCP agent smoke test (`agent_smoke_test.py`): **passed in 46s** (7-turn ordering + budget guardrail + tracking).
  - Final 40-intent release evaluation (`release_results.{json,csv}`): **40/40 passed (100.0%)**, `0%` constraint violations, `0` unauthorized orders, `3.45` avg MCP calls, `16,184.8 ms` mean latency, `1,566,456` input / `6,237` output tokens, estimated standard API cost **\$0.485531** (**\$0.012138/intent**).
  - Playwright browser suite: **Not installed locally** (`playwright` Python package absent, `npx.ps1` blocked by PowerShell execution policy).
