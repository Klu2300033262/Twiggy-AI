# Project Status

## Stages 1–7C — Complete

- [x] **Stage 7C Fix**: Active conversation budget (`INR 300` vs stored profile `INR 500`) is now deterministically extracted, persisted in `context["active_budget_inr"]`, injected into MCP `add_to_cart` for **both** `add` and `set_quantity`, and enforced in PostgreSQL `cart.py` (`update_cart_item` + `add_item_to_cart`).
- [x] Live 7-turn smoke test (`backend/scripts/agent_smoke_test.py`) verified **exit `0`**:
  - Turn 4 (`"Make it two if it fits my budget."`) **rejected** `INR 368` and kept cart at `1x Idli Sambar = INR 184`.
  - Turn 5 (`"Place my order."`) called **only** `preview_order` (no cart mutation).
  - Turn 6 (`"Yes, place the order."`) placed order `4836540c-466c-4a38-b931-6028b4057293` for **INR 184.0**.
  - Turn 7 (`"Where is my order?"`) tracked the exact order (`PLACED`).
- [x] Regression test `test_active_session_budget_extraction_and_enforcement` passed.
- [ ] Awaiting approval before proceeding to **Stage 8** (Light Twiggy Orange Frontend UI).
