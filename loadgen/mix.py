"""Incident-mix load for measuring the sampler: healthy traffic with short fault windows.
python mix.py [healthy_seconds=60] [fault_seconds=20] [rps=3]"""
import random, sys, time
import httpx

QS = ["How does Prometheus link metrics to traces?", "Where does Tempo store traces?",
      "How can Loki keep trace ids?", "How does Grafana provision alert rules?",
      "What does the OpenTelemetry Collector do?", "When does tail sampling decide to keep a trace?"]
H = float(sys.argv[1]) if len(sys.argv) > 1 else 60
F = float(sys.argv[2]) if len(sys.argv) > 2 else 20
rps = float(sys.argv[3]) if len(sys.argv) > 3 else 3
faults = ["slow_model", "stale_index", "bad_prompt", "error_burst", "token_bloat"]
random.seed(42)
with httpx.Client(base_url="http://localhost:8000", timeout=30) as c:
    def phase(fault, secs):
        c.post("/admin/fault", params={"name": fault})
        end, n = time.time() + secs, 0
        while time.time() < end:
            c.post("/chat", json={"question": random.choice(QS)}); n += 1
            time.sleep(1 / rps)
        print(f"{fault:12s} {secs:>4.0f}s {n} requests")
    phase("none", H)
    for f in faults:
        phase(f, F); phase("none", H)
c.post("/admin/fault", params={"name": "none"}) if False else None
