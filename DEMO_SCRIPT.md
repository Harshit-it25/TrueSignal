# TrueSignal Demo Script (~3 minutes)

## 0. Setup Check (Before Recording)
- Ensure all 6 containers are up: `docker compose ps` (`app`, `otel-collector`, `tempo`, `prometheus`, `loki`, `grafana`).
- Open Grafana (`http://localhost:3000`) → **Dashboards → TrueSignal: LLM app baseline** (Last 15m, auto-refresh 10s).
- Keep a second tab on **Alerting → Alert rules** (`TrueSignal / truesignal`).

---

## 1. Hook & Problem Statement (0:00 – 0:40)
- **Say:** "Traditional observability watches latency, HTTP errors, and cost. For LLM and RAG apps, that misses silent quality regressions—where the model returns `200 OK` in 400 ms, but the answer is useless."
- **Show:** Point to the baseline dashboard (`p95 latency` ~0.48 s, `Error rate` 0%, `Mean quality score` ~0.65–0.80).

## 2. Cross-Signal Correlation (0:40 – 1:15)
- **Action:** Click a green **exemplar diamond** on `p95 latency` → click **Query with Tempo**.
- **Show:** Trace opens with `chat` parent span and `retrieve` + `generate` child spans, plus `quality.score` and `prompt_version` attributes.
- **Say:** "Every metric sample links straight to the trace, and Loki logs carry `trace_id` links to Tempo as well."

## 3. Silent Quality Regression (`stale_index`) (1:15 – 2:00)
- **Action:** Inject `stale_index` (`POST /admin/fault?name=stale_index`).
- **Show:** On the dashboard, `p95 latency` stays flat (~0.48 s) and `Error rate` stays 0%—latency and error alerts stay **Normal**. Meanwhile, `Mean quality score` collapses to `0.0`.
- **Switch tab:** Show **Alerting → Alert rules**: **"LLM quality significantly degraded (95% bound)"** transitions **Pending → Firing**, while the latency, error, and cost alerts stay quiet.

## 4. Pillar A & Pillar B-lite Results (2:00 – 3:00)
- **Show:** Savings-versus-faulty-share chart (low ~7%, medium 18.3%, high ~35% faulty share):
  - **Pillar A (Quality-Aware Tail Sampling):** Collector keeps 100% of faulty traces (errors, latency > 1 s, `quality.score_pct <= 30`, `output_tokens >= 200`) and 5% of healthy traces, saving ~74% trace bytes at 18.3% faulty share with **100% faulty-trace recall**.
  - **Pillar B-lite (Significance-Aware Alerting):** 95% Wilson upper bound `< 0.70` with `>= 10` checks eliminates false alerts at low traffic (`0` false alerts at 20% and 5% traffic vs. `3` and `7` for a naive `< 0.5` mean rule).
