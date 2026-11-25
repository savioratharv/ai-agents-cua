"""G3 task list: every G2 task Holo failed at least once (valid attempts only), minus tasks whose checker
crashed. Each item carries Holo's G2 scores and the longest G2 step count (for longest-first scheduling).

    python tasks/make_g3.py
"""

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
g2 = {t["task"]: t for t in json.loads((ROOT / "tasks" / "g2.json").read_text())["tasks"]}
rows = [json.loads(l) for l in (ROOT / "results" / "g2-holo" / "summary.jsonl").read_text().splitlines() if l.strip()]
by = defaultdict(list)
for r in rows:
    by[r["task"]].append(r)
tasks = []
for t, rs in sorted(by.items()):
    valid = [r for r in rs if r["status"] == "done"]
    if not valid or all(r["score"] >= 1 for r in valid):
        continue
    item = {k: g2[t][k] for k in ("task", "domain", "infeasible", "instruction")}
    item["holo_g2"] = [r["score"] for r in sorted(valid, key=lambda r: r["repeat"])]
    item["holo_failed_both"] = len(valid) == 2 and all(r["score"] < 1 for r in valid)
    item["prior_steps"] = max(r["steps"] for r in valid)
    tasks.append(item)
skipped = sorted(t[:8] for t, rs in by.items() if not any(r["status"] == "done" for r in rs))
out = {"source": "results/g2-holo", "rule": "G2 tasks with at least one failed valid Holo attempt",
       "skipped_no_valid_attempt": skipped, "size": len(tasks), "tasks": tasks}
(ROOT / "tasks" / "g3.json").write_text(json.dumps(out, indent=1))
print(f"{len(tasks)} tasks ({sum(t['holo_failed_both'] for t in tasks)} failed both); skipped {skipped}")
