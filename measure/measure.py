"""Compare all traces vs what the sampler kept. python measure.py [data_dir]"""
import json, os, sys, collections
d = sys.argv[1] if len(sys.argv) > 1 else "data"

def load(name):
    traces, size = {}, os.path.getsize(os.path.join(d, name))
    for line in open(os.path.join(d, name)):
        for rs in json.loads(line).get("resourceSpans", []):
            for ss in rs.get("scopeSpans", []):
                for sp in ss.get("spans", []):
                    t = traces.setdefault(sp["traceId"], {"fault": None})
                    if sp["name"] == "chat":
                        a = {x["key"]: x["value"] for x in sp.get("attributes", [])}
                        t["fault"] = a.get("fault.manifested", {}).get("stringValue", "none")
    return traces, size

alltr, allb = load("all.jsonl"); kept, keptb = load("kept.jsonl")
alltr = {k: v for k, v in alltr.items() if v["fault"] is not None}
kept = {k: v for k, v in kept.items() if v["fault"] is not None}
bad = {k for k, v in alltr.items() if v["fault"] != "none"}
print(f"traces total {len(alltr)}, kept {len(kept)} ({100*len(kept)/len(alltr):.1f}%)")
print(f"bytes total {allb}, kept {keptb}  ->  saved {100*(1-keptb/allb):.1f}%")
print(f"faulty-share of traffic {100*len(bad)/len(alltr):.1f}%")
per = collections.Counter(alltr[k]["fault"] for k in bad); keptper = collections.Counter(alltr[k]["fault"] for k in bad if k in kept)
for f in sorted(per): print(f"  {f:12s} kept {keptper[f]}/{per[f]}")
print(f"faulty traces kept: {sum(keptper.values())}/{len(bad)} ({100*sum(keptper.values())/max(1,len(bad)):.1f}%)")
healthy = [k for k in alltr if k not in bad]
print(f"healthy traces kept: {sum(1 for k in healthy if k in kept)}/{len(healthy)}")
