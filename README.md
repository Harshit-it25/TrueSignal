# TrueSignal spike (steps 1-2 + one alert)

Run: `docker compose up --build`  then, in another shell: `pip install httpx && python loadgen/run.py 120 2`
Grafana: http://localhost:3000 (anonymous admin) -> Dashboards -> TrueSignal.

Inject a fault: `curl -X POST "localhost:8000/admin/fault?name=slow_model"`
Faults: `none`, `stale_index` (quality drops), `bad_prompt` (quality drops, prompt_version=v2), `slow_model` (latency rises), `error_burst` (50% HTTP 502, error rate rises), `token_bloat` (long answers, cost per request rises).

Verify (success criteria):
1. After ~1 min of load, the dashboard shows all 5 panels with data.
2. Explore -> Tempo: search service `rag-app`; a `chat` trace has child spans `retrieve` and `generate` and attribute `quality.score`.
3. Explore -> Loki: `{service_name="rag-app"}` shows lines with `trace_id=...`; the derived field opens the trace.
4. On the latency panel, exemplar dots appear; clicking one opens the trace.
5. With `slow_model`, the "LLM p95 latency above 1.5 s" alert goes Pending then Firing within a few minutes.
7. With `error_burst`, the "Error rate" panel rises and "LLM error rate above 20%" fires.
8. With `token_bloat`, tokens and cost per request rise and "LLM cost per request above $0.0001" fires.
6. With `stale_index` or `bad_prompt`, latency stays flat but "Mean quality score" drops. This is the gap the pitch is about.

Status: criteria 1-8 verified on WSL2 Docker (29-30 Nov 2026). Sampler (Pillar A) measured on Docker (30 Nov 2026): 73.8% bytes saved, 130/130 faulty traces kept, 18.3% faulty share.

## Pillar A: quality-aware tail sampling (measure it)

The Collector keeps every trace that matches a policy (error status, latency over 1 s, quality at or below 30%,
output tokens at or above 200) plus 5% of the rest. `traces/all` writes every trace to `data/all.jsonl`
only for measurement; `traces/sampled` is what Tempo stores (also copied to `data/kept.jsonl`).

1. Clean start: `rm -f data/*.jsonl && docker compose restart otel-collector`
2. Load with incident windows (about 8 min): `python loadgen/mix.py 60 20 3`
3. Wait 10 s for the sampler to flush, then: `python measure/measure.py data`
4. Report: bytes saved, faulty traces kept (target 100%), faulty share of traffic. Savings depend on that share.

Notes:
- `fault.manifested` is a ground-truth label for measuring recall. No sampling policy reads it.
- The Collector's `numeric_attribute` policy compares integers, so quality is emitted as `quality.score_pct` (0-100). A fractional threshold on `quality.score` silently matched most healthy traces.
- Exemplars on healthy series may point to traces that were sampled out (404 in Tempo). Exemplars from fault windows resolve, because faulty traces are always kept.
- Tail sampling needs all spans of a trace at one Collector: fine for this single-node demo.

Measured in the authoring sandbox (real Collector 0.116, stub app, short run, not your Docker): 238 traces, 39 faulty
(16.4% of traffic), 39/39 faulty kept, 9/199 healthy kept, bytes saved 77.4%. Re-measure on your machine for the deck.

## Pillar B-lite: significance-aware quality alert

The app counts `llm_eval_checks_total` and `llm_eval_passes_total` (a pass is quality of at least 30%).
Alert "LLM quality significantly degraded (95% bound)" fires only when the Wilson upper bound of the pass
rate over 5 min is below 70% AND at least 10 checks exist. Too little data means no alert.

- Unit test (no Docker needed): `cd prometheus && promtool test rules quality_alert_test.yml`
  Cases: healthy traffic no alert, passes stop then alert, 2 failing checks in 5 min no alert.
- Replay comparison on recorded traces: `python measure/alerting.py data` (needs `data/all.jsonl`)
- Verify live: inject `stale_index` or `bad_prompt`; the alert should fire after at least 10 checks in the window and stay quiet on healthy traffic.

Honest result of the replay (15 s windows, authoring sandbox): at full and half traffic the naive "mean quality below 0.5"
rule and this rule behave the same. At 20% and 5% of traffic the naive rule false-alerted in 3 of 34 healthy windows,
while this rule stayed quiet but also could not collect 10 checks in 15 s, so it needs a longer window at low traffic.
It is a tradeoff (confidence versus speed), not a free win.

## Sampler savings versus faulty share (authoring sandbox, plus your Docker run)

| Faulty share of traffic | Trace bytes saved | Faulty traces kept |
|---|---|---|
| 16.4% | 77.4% | 39/39 |
| 18.3% (your Docker) | 73.8% | 130/130 |
| 30.3% | 62.1% | 131/131 |

## Credits & AI-Tools Disclosure

- **Author:** Harshit (`Harshit-it25/TrueSignal`), built as an OpenTelemetry LLM/RAG observability spike.
- **Open-Source Stack:** FastAPI, OpenTelemetry Python SDK & OpenTelemetry Collector Contrib (`0.116.1`), Prometheus (`v2.55.1`), Grafana Tempo (`2.6.1`), Grafana Loki (`3.3.2`), and Grafana (`11.4.0`).
- **AI-Tools Disclosure:** AI coding assistance was used to help draft configuration files, instrumentation boilerplate, documentation, and verification scripts; all stack runs, fault injections, tail-sampling measurements, unit tests, and alert verifications were executed and observed directly on WSL2 Docker.
