"""The 21 G4 tasks where Opus alone (G3) beat the plan arm: the plan-vs-Opus gap set.

    python tasks/make_g4_gap.py   ->  tasks/g4_gap.json
"""
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
opus = {}
for run in ("g3-opus", "g3-opus-always"):
    for r in map(json.loads, (ROOT / "results" / run / "summary.jsonl").read_text().splitlines()):
        if r["status"] == "done":
            opus[r["task"]] = r["score"]
plan = defaultdict(list)
for r in map(json.loads, (ROOT / "results" / "g4" / "summary.jsonl").read_text().splitlines()):
    if r["arm"] == "plan" and r["status"] == "done":
        plan[r["task"]].append(r["score"])
gap = {t for t, v in plan.items() if opus.get(t, 0) > sum(v) / len(v)}
g4 = json.loads((ROOT / "tasks" / "g4.json").read_text())
out = [t for t in g4["tasks"] if t["task"] in gap]
assert len(out) == 21, len(out)
(ROOT / "tasks" / "g4_gap.json").write_text(json.dumps({"note": __doc__.strip().splitlines()[0], "tasks": out}, indent=1))
print(len(out), "tasks")
