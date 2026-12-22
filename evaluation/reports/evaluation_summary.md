# Twiggy Genie — Official Intent Evaluation Summary (Stage 10B)

## Environment & Execution Path
- **Backend**: `http://127.0.0.1:8000` (`version: 0.7.0`, `database: connected`, `mcp_endpoint: /mcp`)
- **Model**: `gemini-3.5-flash-lite` (live API)
- **Transport**: Real MCP Streamable HTTP (`/mcp`)
- **Isolation**: Fresh isolated user per intent via `POST /api/eval/token` (all tokens redacted)

## Initial Live Evaluation Results (`--limit 6`)
Saved to `evaluation/results/initial_results.json` and `evaluation/results/initial_results.csv`.

| Intent ID | Status | MCP Tool Calls | Latency (ms) |
| ---: | :---: | ---: | ---: |
| 01 | PASS | 4 | 34,594.0 |
| 02 | PASS | 2 | 11,344.0 |
| 03 | PASS | 1 | 8,922.0 |
| 04 | PASS | 1 | 9,171.0 |
| 05 | PASS | 6 | 28,719.0 |
| 06 | PASS | 3 | 13,547.0 |

- **Task success rate**: **6 / 6 (100.0%)**
- **Constraint violation rate**: **0.0%**
- **Unauthorized order count**: **0**
- **Average MCP tool calls**: **2.83**
- **Mean latency**: **17,716.2 ms**
- **Token usage & estimated cost**: Not yet captured by `run_evaluation.py` (reported honestly as unavailable).

## Notable Prior Failure & Fix (Stage 7B → 7C)
- **Failure**: Stored profile budget was `INR 500`, active conversation budget was `INR 300`; turn 4 (`"Make it two if it fits my budget."`) previously allowed `2x Idli Sambar = INR 368`.
- **Root cause**: `active_budget_inr` was not persisted in conversation context or forwarded to `update_cart_item` (`set_quantity`).
- **Fix**: Persisted stricter `active_budget_inr`, forwarded `session_budget` through MCP `add_to_cart` for both `add` and `set_quantity`, and enforced `min(profile_budget, session_budget)` in `backend/app/services/cart.py`.
- **Verification**: Live 7-turn smoke test (commit `e87a79d`) rejected `INR 368`, kept cart at `1x Idli Sambar = INR 184`, and placed order for `INR 184.0`.

## Pending Work for Full Benchmark
- Expand live run from `--limit 6` to `--limit 25` / `--all` (all 40 official intents).
- Add provider token usage capture to `run_evaluation.py` for cost estimation.
