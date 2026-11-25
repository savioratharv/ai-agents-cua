"""G4 dev set: every headroom task (Holo 0/2 in G2, Opus solved it in G3), every task Holo failed once in G2,
and 10 tasks Holo passed twice (random, seed 20261124) to catch the router making things worse.

    python tasks/make_g4.py
"""

import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
g2 = {t["task"]: t for t in json.loads((ROOT / "tasks" / "g2.json").read_text())["tasks"]}
g3 = {t["task"]: t for t in json.loads((ROOT / "tasks" / "g3.json").read_text())["tasks"]}
holo = defaultdict(list)
for r in map(json.loads, (ROOT / "results" / "g2-holo" / "summary.jsonl").read_text().splitlines()):
    if r["status"] == "done":
        holo[r["task"]].append(r)
opus = {r["task"]: r["score"] for r in map(json.loads, (ROOT / "results" / "g3-opus" / "summary.jsonl").read_text().splitlines())
        if r["status"] == "done"}

groups = {}
for t, item in g3.items():
    if item["holo_failed_both"]:
        if opus.get(t, 0) > 0:
            groups[t] = "headroom"
    else:
        groups[t] = "holo_once"
always = sorted(t for t, rs in holo.items() if len(rs) == 2 and all(r["score"] >= 1 for r in rs))
for t in random.Random(20261124).sample(always, 10):
    groups[t] = "holo_always"

tasks = []
for t, grp in sorted(groups.items()):
    rs = holo[t]
    tasks.append({**{k: g2[t][k] for k in ("task", "domain", "infeasible", "instruction")}, "group": grp,
                  "holo_g2": [r["score"] for r in sorted(rs, key=lambda r: r["repeat"])], "opus_g3": opus.get(t),
                  "prior_steps": max(r["steps"] for r in rs)})
count = defaultdict(int)
for x in tasks:
    count[x["group"]] += 1
(ROOT / "tasks" / "g4.json").write_text(json.dumps({"rule": __doc__.strip().splitlines()[0], "size": len(tasks),
                                                    "groups": dict(count), "tasks": tasks}, indent=1))
print(len(tasks), dict(count))
