"""Per-task G1 table for one or more runs.  python scripts/summarize.py g1-holo-v2 [g1-uimate ...]"""
import collections, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
g1 = {t["task"]: t for t in json.load(open(ROOT / "tasks/g1.json"))["tasks"]}
for run in sys.argv[1:]:
    rows = [json.loads(l) for l in open(ROOT / "results" / run / "summary.jsonl")]
    by = collections.defaultdict(list)
    for r in rows: by[r["task"]].append(r)
    steps = sum(r["steps"] for r in rows); pf = sum(r.get("parse_failures") or 0 for r in rows)
    print(f"== {run}: {len(rows)} attempts {dict(collections.Counter(r['status'] for r in rows))} "
          f"parse failures {pf}/{steps} ({100*pf/max(steps,1):.1f}%) ends {dict(collections.Counter(r.get('end') for r in rows))}")
    grp = collections.defaultdict(float)
    for t, rs in sorted(by.items(), key=lambda kv: (g1[kv[0]]["group"], g1[kv[0]]["domain"])):
        i = g1[t]; s = [r["score"] for r in sorted(rs, key=lambda r: r["repeat"])]
        grp[i["group"]] += sum(x or 0 for x in s) / len(s)
        print(f"  {i['group']:9} {i['domain'][:12]:12} {t[:8]} {s} steps {[r['steps'] for r in rs]} ends {[r.get('end') for r in rs]}"
              f" | earlier native {i['prior_native']['score']} recall {i['prior_recall']['score']}")
    print(f"  mean over repeats: {sum(grp.values()):.1f}/20  by group {dict(grp)}")
