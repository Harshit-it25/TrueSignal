# TrueSignal Q&A Sheet

### 1. Why use a stub RAG app instead of a live LLM (e.g., Ollama / OpenAI)?
The spike isolates **observability, sampling, and alerting behavior** with deterministic, reproducible faults (`stale_index`, `bad_prompt`, `slow_model`, `error_burst`, `token_bloat`) and zero external API cost or flakiness. The OpenTelemetry instrumentation (`chat` → `retrieve` / `generate`, `gen_ai.*` attributes, `llm.*` metrics) is standard OTel and works identically when swapping in Ollama or a hosted LLM.

### 2. Why emit `quality.score_pct` (0–100) alongside `quality.score` (0.0–1.0)?
The OpenTelemetry Collector's `tail_sampling` `numeric_attribute` policy compares **integers**. A fractional threshold on `0.0–1.0` silently misbehaves, so emitting `quality.score_pct` as an integer `0–100` lets the Collector cleanly keep all traces with `quality.score_pct <= 30`.

### 3. Does the tail sampler cheat by reading `fault.manifested`?
No. `fault.manifested` is strictly a ground-truth evaluation label read offline by `measure/measure.py` and `measure/alerting.py`. In `otel-collector/config.yaml`, `tail_sampling` only inspects observable runtime signals: `status_code`, `latency`, `quality.score_pct`, and `gen_ai.usage.output_tokens`.

### 4. What happens to Prometheus exemplars when healthy traces are sampled out?
Exemplars attached to healthy baseline metrics may point to traces that were dropped by the 5% probabilistic sampler (returning 404 in Tempo). Exemplars from incident windows (slow, error, low-quality, or token-heavy) always resolve because those traces are kept at 100%.

### 5. Why does Pillar B-lite use a 95% Wilson upper bound + `>= 10` checks instead of a simple mean?
A raw mean (e.g., `< 0.5`) false-pages during low-traffic windows when 1 or 2 borderline requests happen to land in the window. Requiring `>= 10` checks and checking that the 95% Wilson upper bound is `< 0.70` prevents false alerts at 20% and 5% traffic (`0` false alerts vs. `3` and `7` in replay). The tradeoff is **confidence vs. speed**: at very low traffic, collecting 10 checks requires a longer window.

### 6. What is the scaling limitation of tail sampling here?
`tail_sampling` requires all spans of a trace to arrive at the same Collector instance during `decision_wait` (`5s`). That works out of the box for a single-node Collector; multi-Collector deployments would add a trace-ID load-balancing layer in front.
