"""Replay recorded traces: naive mean-quality alert vs significance-aware (Wilson) alert.
python alerting.py [data_dir]   (needs data/all.jsonl from loadgen/mix.py)
Low traffic is simulated by keeping a random fraction of requests (a replay, not a live run)."""
import json, math, os, random, sys
d = sys.argv[1] if len(sys.argv) > 1 else "data"
W, STEP = 15, 5                      # window and evaluation step in seconds
QFAULTS = {"stale_index", "bad_prompt"}
reqs = []
for line in open(os.path.join(d, "all.jsonl")):
    for rs in json.loads(line).get("resourceSpans", []):
        for ss in rs.get("scopeSpans", []):
            for sp in ss.get("spans", []):
                if sp["name"] != "chat": continue
                a = {x["key"]: x["value"] for x in sp.get("attributes", [])}
                if "quality.score_pct" not in a: continue
                reqs.append((int(sp["startTimeUnixNano"]) / 1e9, int(a["quality.score_pct"]["intValue"]),
                             a.get("fault.manifested", {}).get("stringValue", "none")))
reqs.sort()

def wilson_upper(s, n, z=1.96):
    p = s / n
    return (p + z*z/(2*n) + z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / (1 + z*z/n)

def run(keep, seed=1):
    rnd = random.Random(seed); r = [x for x in reqs if rnd.random() < keep]
    t0, t1 = r[0][0], r[-1][0]; res = {"healthy": [0, 0, 0], "fault": [0, 0, 0]}  # windows, naive alerts, sig alerts
    t = t0 + W
    while t <= t1:
        w = [x for x in r if t - W < x[0] <= t]
        if w:
            faults = [x[2] for x in w]
            kind = "healthy" if all(f == "none" for f in faults) else \
                   "fault" if sum(f in QFAULTS for f in faults) >= 0.8 * len(w) else None
            if kind:
                n = len(w); s = sum(x[1] >= 30 for x in w); mean = sum(x[1] for x in w) / n / 100
                res[kind][0] += 1
                res[kind][1] += mean < 0.5
                res[kind][2] += (n >= 10 and wilson_upper(s, n) < 0.7)
        t += STEP
    return res

print(f"{'traffic kept':>12} | healthy windows: false alerts naive / significance | fault windows: detected naive / significance")
for keep in (1.0, 0.5, 0.2, 0.05):
    r = run(keep); h, f = r["healthy"], r["fault"]
    print(f"{keep*100:>11.0f}% | {h[0]:>4} windows: {h[1]:>4} / {h[2]:<4}           | {f[0]:>4} windows: {f[1]:>4} / {f[2]:<4}")
