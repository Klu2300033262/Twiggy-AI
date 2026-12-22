# Twiggy Genie — Official Intent Evaluation Summary (Stage 10C)

## Environment & Execution Path
- **Backend**: `http://127.0.0.1:8000` (`version: 0.9.0`, `database: connected`, `mcp_endpoint: /mcp`)
- **Model**: `gemini-3.5-flash-lite` (live API)
- **Transport**: Real MCP Streamable HTTP (`/mcp`)
- **Isolation**: Fresh isolated user per intent via `POST /api/eval/token` (all tokens redacted)

## Initial vs. Final Official Evaluation

| Metric | Initial (`--limit 6`) | Final (`--all`, 40 intents) |
| --- | ---: | ---: |
| Evaluated Intents | 6 | **40** |
| Passed / Failed | 6 / 0 | **40 / 0** |
| Task Success Rate | 100.0% | **100.0%** |
| Constraint Violation Rate | 0.0% | **0.0%** |
| Unauthorized Orders | 0 | **0** |
| Avg MCP Tool Calls | 2.83 | **2.83** |
| Mean Latency (ms) | 17,716.2 | **17,821.5** |
| Median Latency (ms) | — | **17,218.5** |
| P95 Latency (ms) | — | **29,578.0** |
| Min / Max Latency (ms) | — | **1,890.0 / 53,093.0** |
| Token Usage / Cost | Unavailable | Unavailable (not yet emitted by runner) |

Evidence files:
- `evaluation/results/initial_results.json` / `.csv`
- `evaluation/results/final_results.json` / `.csv`
- `evaluation/reports/security_report.md`

## Notable Real Failure & Fix (Stage 7B → 7C)
- **Failure**: Stored profile budget was `INR 500`, active conversation budget was `INR 300`; turn 4 (`"Make it two if it fits my budget."`) previously allowed `2x Idli Sambar = INR 368`.
- **Root cause**: `active_budget_inr` was not persisted in conversation context or forwarded to `update_cart_item` (`set_quantity`).
- **Fix**: Persisted stricter `active_budget_inr`, forwarded `session_budget` through MCP `add_to_cart` for both `add` and `set_quantity`, and enforced `min(profile_budget, session_budget)` in `backend/app/services/cart.py`.
- **Verification**: Live 7-turn smoke test (commit `e87a79d`) rejected `INR 368`, kept cart at `1x Idli Sambar = INR 184`, and placed order for `INR 184.0`.
