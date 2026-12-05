"""Full proxy-free set: every task in pool.json (OSWorld test_all minus proxy tasks minus Google Drive tasks,
311 at commit 5123bfd) except 30e3e107, whose checker crashes. 310 tasks.

prior_steps only orders the queue (the runner starts the longest attempts first, so the run doesn't end on a
long tail): the most steps Holo took on the task in g1-holo-v2, g2-holo or g4's base arm, or 30 for tasks Holo
has never run, so those start early too.

    python tasks/make_full.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "OSWorld" / "evaluation_examples"
EXCLUDED = {"30e3e107-1cfb-46ee-a755-2cd080d7ba6a"}  # checker raises TypeError (G2)
UNSEEN_STEPS = 30

pool = json.loads((ROOT / "tasks" / "pool.json").read_text())
prior: dict[str, int] = {}
for run, arm in (("g1-holo-v2", None), ("g2-holo", None), ("g4", "base")):
    for r in map(json.loads, (ROOT / "results" / run / "summary.jsonl").read_text().splitlines()):
        if r.get("status") == "done" and (arm is None or r.get("arm") == arm):
            prior[r["task"]] = max(prior.get(r["task"], 0), r["steps"])

tasks = []
for domain, ids in sorted(pool["tasks"].items()):
    for task in sorted(ids):
        if task in EXCLUDED:
            continue
        spec = json.loads((EXAMPLES / "examples" / domain / f"{task}.json").read_text())
        funcs = spec.get("evaluator", {}).get("func")  # only to flag infeasible tasks, as make_task_lists.py does
        funcs = funcs if isinstance(funcs, list) else [funcs]
        tasks.append({"task": task, "domain": domain, "infeasible": "infeasible" in funcs,
                      "instruction": spec["instruction"], "prior_steps": prior.get(task, UNSEEN_STEPS)})

(ROOT / "tasks" / "full.json").write_text(json.dumps({
    "rule": "pool.json (test_all minus proxy and Google Drive tasks) minus 30e3e107", "osworld_commit": pool["osworld_commit"],
    "excluded": sorted(EXCLUDED), "size": len(tasks), "tasks": tasks}, indent=1))
print(len(tasks), "tasks;", sum(t["task"] in prior for t in tasks), "with prior steps;",
      sum(t["infeasible"] for t in tasks), "infeasible")
