"""Fixed-seed load: python run.py [seconds] [requests_per_second]"""
import random, sys, time
import httpx

QS = ["How does Prometheus link metrics to traces?", "Where does Tempo store traces?",
      "How can Loki keep trace ids?", "How does Grafana provision alert rules?",
      "What does the OpenTelemetry Collector do?", "When does tail sampling decide to keep a trace?"]
random.seed(42)
dur = float(sys.argv[1]) if len(sys.argv) > 1 else 60
rps = float(sys.argv[2]) if len(sys.argv) > 2 else 2
end = time.time() + dur
with httpx.Client(base_url="http://localhost:8000", timeout=30) as c:
    while time.time() < end:
        r = c.post("/chat", json={"question": random.choice(QS)})
        print(r.status_code, r.json().get("quality_score"))
        time.sleep(1 / rps)
