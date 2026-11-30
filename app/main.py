"""TrueSignal spike: stub RAG app instrumented with OpenTelemetry.
Stub retrieval + stub model so it runs anywhere; swap in Ollama later.
Faults: none | stale_index | slow_model | bad_prompt | error_burst | token_bloat  (POST /admin/fault?name=...)
"""
import logging
import random
import re
import time

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

MODEL = "stub-llm-small"
RES = Resource.create({"service.name": "rag-app"})  # endpoint comes from OTEL_EXPORTER_OTLP_ENDPOINT

tp = TracerProvider(resource=RES)
tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(tp)

mp = MeterProvider(
    resource=RES,
    metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=5000)],
    views=[View(instrument_name="gen_ai.client.operation.duration",
                aggregation=ExplicitBucketHistogramAggregation([0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8, 16]))],
)
metrics.set_meter_provider(mp)

lp = LoggerProvider(resource=RES)
lp.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
set_logger_provider(lp)
log = logging.getLogger("rag-app")
log.setLevel(logging.INFO)
log.addHandler(LoggingHandler(logger_provider=lp))

tracer = trace.get_tracer("rag-app")
meter = metrics.get_meter("rag-app")
h_dur = meter.create_histogram("gen_ai.client.operation.duration", unit="s")
h_tok = meter.create_histogram("gen_ai.client.token.usage", unit="{token}")
h_q = meter.create_histogram("llm.quality.score", unit="")
c_cost = meter.create_counter("llm.cost.usd", unit="")
c_chk = meter.create_counter("llm.eval.checks", unit="")
c_pass = meter.create_counter("llm.eval.passes", unit="")

CORPUS = {
    "prometheus": "Prometheus stores metrics as time series and supports exemplars that link a metric sample to a trace id.",
    "tempo": "Tempo stores distributed traces and is queried by trace id or with TraceQL.",
    "loki": "Loki stores logs indexed by labels and can keep trace ids as structured metadata.",
    "grafana": "Grafana provisions dashboards and alert rules from files so a stack starts fully configured.",
    "otel": "The OpenTelemetry Collector receives OTLP, processes telemetry and exports it to several backends.",
    "sampling": "Tail sampling decides whether to keep a trace after it finishes, based on latency, errors or attributes.",
}
STALE = {"old1": "The office cafeteria opens at nine and serves lunch until two.",
         "old2": "Parking permits are renewed every April at the front desk."}

STATE = {"fault": "none"}
app = FastAPI()


class Q(BaseModel):
    question: str


def words(t): return set(re.findall(r"[a-z]{4,}", t.lower()))


def retrieve(q):
    pool = STALE if STATE["fault"] == "stale_index" else CORPUS
    scored = sorted(pool.items(), key=lambda kv: -len(words(q) & words(kv[1])))
    return [t for _, t in scored[:2]]


def generate(q, chunks):
    f = STATE["fault"]
    time.sleep(random.uniform(1.8, 3.0) if f == "slow_model" else random.uniform(0.15, 0.45))
    if f == "bad_prompt":
        return "I am unable to help with that request right now."
    if f == "token_bloat":
        return " ".join(chunks * 8)
    return " ".join(chunks)


@app.post("/admin/fault")
def set_fault(name: str = "none"):
    STATE["fault"] = name
    return STATE


@app.post("/chat")
def chat(body: Q):
    attrs = {"gen_ai.request.model": MODEL, "prompt_version": "v2" if STATE["fault"] == "bad_prompt" else "v1",
             "route": "chat"}
    t0 = time.perf_counter()
    with tracer.start_as_current_span("chat") as span:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.request.model", MODEL)
        span.set_attribute("prompt_version", attrs["prompt_version"])
        if STATE["fault"] == "error_burst" and random.random() < 0.5:
            span.set_attribute("error.type", "upstream_error")
            span.set_attribute("fault.manifested", "error_burst")
            h_dur.record(time.perf_counter() - t0, {**attrs, "error.type": "upstream_error"})
            log.error("chat failed trace_id=%s error=upstream_error", format(span.get_span_context().trace_id, "032x"))
            raise HTTPException(status_code=502, detail="upstream_error")
        with tracer.start_as_current_span("retrieve"):
            chunks = retrieve(body.question)
        with tracer.start_as_current_span("generate"):
            answer = generate(body.question, chunks)
        # deterministic in-app quality proxy: share of question keywords covered by the answer
        qw = words(body.question)
        quality = round(len(qw & words(answer)) / len(qw), 3) if qw else 0.0
        span.set_attribute("quality.score", quality)
        # the Collector's numeric_attribute policy compares integers, so the sampler reads a percentage
        span.set_attribute("quality.score_pct", int(round(quality * 100)))
        c_chk.add(1, attrs)
        if int(round(quality * 100)) >= 30:  # a "pass" is any answer that is not collapsed
            c_pass.add(1, attrs)
        tin, tout = int(len(body.question.split()) * 1.3), int(len(answer.split()) * 1.3)
        span.set_attribute("gen_ai.usage.input_tokens", tin)
        span.set_attribute("gen_ai.usage.output_tokens", tout)
        span.set_attribute("gen_ai.prompt", body.question)  # full content capture: large and sensitive
        span.set_attribute("gen_ai.completion", answer)
        span.set_attribute("rag.chunks", " | ".join(chunks))
        span.set_attribute("fault.manifested", "none" if STATE["fault"] in ("none", "error_burst") else STATE["fault"])
        dur = time.perf_counter() - t0
        h_dur.record(dur, attrs)
        h_tok.record(tin, {**attrs, "gen_ai.token.type": "input"})
        h_tok.record(tout, {**attrs, "gen_ai.token.type": "output"})
        h_q.record(quality, attrs)
        c_cost.add((tin * 0.15 + tout * 0.6) / 1e6, attrs)
        tid = format(span.get_span_context().trace_id, "032x")
        log.info("chat done trace_id=%s quality=%s prompt_version=%s", tid, quality, attrs["prompt_version"])
    return {"answer": answer, "quality_score": quality, "trace_id": tid}
