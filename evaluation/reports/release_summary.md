# Twiggy Genie — Final Release Evaluation Summary

- **Evaluation Date**: 2026-12-22
- **Baseline Preserved**: `v0.10.0-evaluated` (`03ace3a`, `evaluation/results/final_results.{json,csv}`)
- **Pre-Final Tag**: `v0.11.4-pre-final` (`dbf1049`)
- **Configured Model**: `gemini-3.5-flash-lite`
- **Pricing Source**: Google AI Studio Official Pricing (`https://ai.google.dev/pricing`, verified 2026-12-22)
  - Input tokens: **\$0.30 / 1M tokens**
  - Output tokens: **\$2.50 / 1M tokens**
  - Note: Estimated standard API cost is reported below even when running on a free-tier key; actual billed cost on the free tier is \$0.00.

## Measured Results (`evaluation/results/release_results.json` & `.csv`)

| Metric | Value |
| --- | --- |
| Total Intents Evaluated | **40 / 40** |
| Passed | **40** (**100.0%**) |
| Failed | **0** (**0.0%**) |
| Constraint Violations | **0%** |
| Unauthorized Orders | **0** |
| Average MCP Tool Calls / Intent | **3.45** |
| Mean Latency | **16,184.8 ms** |
| Median Latency | **8,086.0 ms** |
| P95 Latency | **44,031.0 ms** (includes free-tier 15 RPM retry backoff) |
| Total Input Tokens | **1,566,456** |
| Total Output Tokens | **6,237** |
| Total Tokens | **1,572,693** |
| Estimated Total Standard API Cost | **\$0.485531 USD** |
| Estimated Average Cost / Intent | **\$0.012138 USD** |
