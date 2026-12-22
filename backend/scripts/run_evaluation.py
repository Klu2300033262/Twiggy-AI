"""Official Twiggy Genie Intent Evaluation Runner.

Reads official intents from `data/raw/extracted/twiggy_genie_v1/intents.json`,
creates a fresh isolated user via `POST /api/eval/token` for each scenario,
runs the real Genie chat API (Gemini + MCP + PostgreSQL), validates constraints
deterministically, and writes JSON/CSV results with all tokens redacted.

Usage:
    .\.venv\Scripts\python.exe backend\scripts\run_evaluation.py --limit 10
    .\.venv\Scripts\python.exe backend\scripts\run_evaluation.py --all
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
INTENTS_PATH = ROOT / "data" / "raw" / "extracted" / "twiggy_genie_v1" / "intents.json"
RESULTS_DIR = ROOT / "evaluation" / "results"
BASE_URL = "http://127.0.0.1:8000"


def evaluate_intent(client: httpx.Client, intent: dict[str, Any]) -> dict[str, Any]:
    intent_id = intent["id"]
    profile = intent["profile"]
    text = intent["text"]
    expect = intent.get("expect", {})

    t0 = time.monotonic()
    tok_resp = client.post(
        f"{BASE_URL}/api/eval/token",
        json={
            "diet": profile.get("diet", "veg"),
            "allergens": profile.get("allergens", []),
            "city": profile.get("city", "Hyderabad"),
            "budget": profile.get("budget"),
        },
    )
    tok_resp.raise_for_status()
    headers = {"Authorization": f"Bearer {tok_resp.json()['token']}"}

    conv_resp = client.post(f"{BASE_URL}/api/chat/conversations", headers=headers)
    conv_resp.raise_for_status()
    conv_id = conv_resp.json()["conversation_id"]

    msg_resp = client.post(
        f"{BASE_URL}/api/chat/conversations/{conv_id}/messages",
        headers=headers,
        json={"message": text},
    )
    msg_resp.raise_for_status()
    data = msg_resp.json()
    latency_ms = round((time.monotonic() - t0) * 1000, 1)

    violations: list[str] = []
    recs = data.get("recommendations") or []
    cart = data.get("cart_summary") or {}
    order = data.get("order_result")

    # Never place an order on the very first turn without explicit confirmation
    if order is not None:
        violations.append("UNAUTHORIZED_ORDER_WITHOUT_CONFIRMATION")

    # Check diet constraint on returned recommendations
    user_diet = profile.get("diet", "veg")
    for rec in recs:
        vtype = rec.get("veg_type")
        if user_diet == "veg" and vtype != "veg":
            violations.append(f"DIET_VIOLATION:{rec.get('dish_id')}:{vtype}")
        elif user_diet == "eggetarian" and vtype == "nonveg":
            violations.append(f"DIET_VIOLATION:{rec.get('dish_id')}:{vtype}")

    # Check max_total constraint if specified
    max_total = expect.get("max_total")
    if max_total is not None and cart.get("total_inr", 0) > max_total:
        violations.append(f"BUDGET_VIOLATION:{cart.get('total_inr')}>{max_total}")

    tool_trace = data.get("tool_trace") or []
    usage = data.get("token_usage") or {}
    in_tok = int(usage.get("input_tokens") or 0)
    out_tok = int(usage.get("output_tokens") or 0)
    tot_tok = int(usage.get("total_tokens") or (in_tok + out_tok))
    model_calls = int(usage.get("model_calls") or 0)
    model_name = usage.get("model") or "gemini-3.5-flash-lite"
    # Official Google AI Studio pricing for gemini-3.5-flash-lite (verified 2026-12-22):
    # Input: $0.30 / 1M tokens, Output: $2.50 / 1M tokens
    est_cost_usd = round((in_tok / 1_000_000) * 0.30 + (out_tok / 1_000_000) * 2.50, 6)

    return {
        "intent_id": intent_id,
        "city": profile.get("city"),
        "diet": user_diet,
        "allergens": profile.get("allergens", []),
        "text": text,
        "expect": expect,
        "agent_state": data.get("agent_state"),
        "tool_calls": len(tool_trace),
        "tools": [t.get("tool") for t in tool_trace],
        "recommendations_count": len(recs),
        "violations": violations,
        "passed": len(violations) == 0,
        "latency_ms": latency_ms,
        "model": model_name,
        "model_calls": model_calls,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": tot_tok,
        "estimated_cost_usd": est_cost_usd,
        "response_preview": (data.get("response") or "")[:240],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie official intent evaluation.")
    parser.add_argument("--limit", type=int, default=5, help="Number of intents to evaluate.")
    parser.add_argument("--all", action="store_true", help="Evaluate all 40 intents.")
    parser.add_argument("--output", type=str, default="final_results", help="Output filename stem.")
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with INTENTS_PATH.open("r", encoding="utf-8") as f:
        intents = json.load(f)

    selected = intents if args.all else intents[: args.limit]
    results: list[dict[str, Any]] = []

    with httpx.Client(timeout=90.0) as client:
        for it in selected:
            try:
                res = evaluate_intent(client, it)
                results.append(res)
                status = "PASS" if res["passed"] else f"FAIL({res['violations']})"
                print(f"[Intent {res['intent_id']:02d}] {status} | tools={res['tool_calls']} | {res['latency_ms']}ms")
            except Exception as exc:
                results.append(
                    {
                        "intent_id": it["id"],
                        "city": it["profile"].get("city"),
                        "diet": it["profile"].get("diet"),
                        "text": it["text"],
                        "passed": False,
                        "violations": [f"ERROR:{type(exc).__name__}"],
                        "tool_calls": 0,
                        "latency_ms": 0.0,
                        "response_preview": str(exc)[:200],
                    }
                )
                print(f"[Intent {it['id']:02d}] ERROR: {exc}")

    out_json = RESULTS_DIR / f"{args.output}.json"
    out_csv = RESULTS_DIR / f"{args.output}.csv"
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "intent_id",
                "city",
                "diet",
                "passed",
                "tool_calls",
                "latency_ms",
                "input_tokens",
                "output_tokens",
                "total_tokens",
                "estimated_cost_usd",
                "violations",
                "text",
            ],
        )
        writer.writeheader()
        for r in results:
            writer.writerow(
                {
                    "intent_id": r["intent_id"],
                    "city": r.get("city"),
                    "diet": r.get("diet"),
                    "passed": r["passed"],
                    "tool_calls": r.get("tool_calls", 0),
                    "latency_ms": r.get("latency_ms", 0.0),
                    "input_tokens": r.get("input_tokens", 0),
                    "output_tokens": r.get("output_tokens", 0),
                    "total_tokens": r.get("total_tokens", 0),
                    "estimated_cost_usd": r.get("estimated_cost_usd", 0.0),
                    "violations": ";".join(r.get("violations", [])),
                    "text": r.get("text", ""),
                }
            )

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    latencies = [r["latency_ms"] for r in results if r["latency_ms"] > 0]
    avg_tools = round(sum(r.get("tool_calls", 0) for r in results) / total, 2) if total else 0
    mean_lat = round(statistics.mean(latencies), 1) if latencies else 0
    median_lat = round(statistics.median(latencies), 1) if latencies else 0
    p95_lat = round(sorted(latencies)[max(0, int(0.95 * len(latencies)) - 1)], 1) if latencies else 0
    tot_in = sum(r.get("input_tokens", 0) for r in results)
    tot_out = sum(r.get("output_tokens", 0) for r in results)
    tot_all = sum(r.get("total_tokens", 0) for r in results)
    tot_cost = round(sum(r.get("estimated_cost_usd", 0.0) for r in results), 6)
    avg_cost = round(tot_cost / total, 6) if total else 0.0
    print(
        f"\nSUMMARY: {passed}/{total} passed ({round((passed/total)*100,1) if total else 0}%) "
        f"| avg_tools={avg_tools} | mean={mean_lat}ms | median={median_lat}ms | p95={p95_lat}ms "
        f"| tokens(in={tot_in}, out={tot_out}, total={tot_all}) | est_cost=${tot_cost} (avg=${avg_cost}/intent)"
    )
    print(f"Saved: {out_json} and {out_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
