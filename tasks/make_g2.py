"""Draw the G2 screening set: 100 tasks from the pool minus G5 and G1, stratified by app (largest remainder),
at random with a fixed seed and without looking at results. Tasks that hit the 30-step cap in the earlier
UI-Mate runs are kept at their natural rate. Earlier step counts are attached only so the runner can start the
longest tasks first.

    python tasks/make_g2.py
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261123
SIZE = 100
CAP = 30


def main() -> None:
    pool = json.loads((ROOT / "tasks" / "pool.json").read_text())
    g5 = set(json.loads((ROOT / "tasks" / "g5_heldout.json").read_text())["tasks"])
    g1 = {t["task"] for t in json.loads((ROOT / "tasks" / "g1.json").read_text())["tasks"]}
    by_domain = {d: sorted(t for t in ids if t not in g5 and t not in g1) for d, ids in sorted(pool["tasks"].items())}
    left = sum(len(v) for v in by_domain.values())
    quota = {d: SIZE * len(v) / left for d, v in by_domain.items()}
    alloc = {d: int(q) for d, q in quota.items()}
    for d in sorted(quota, key=lambda d: quota[d] - alloc[d], reverse=True)[: SIZE - sum(alloc.values())]:
        alloc[d] += 1
    rng = random.Random(SEED)
    picked = [(d, t) for d in by_domain for t in rng.sample(by_domain[d], alloc[d])]

    prior: dict[str, dict] = defaultdict(dict)
    for name, arm in (("results_paired", "native"), ("results_paired_b", "recall")):
        path = ROOT / name / "summary.jsonl"
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    row = json.loads(line)
                    prior[row["task"]][row.get("arm", arm)] = row
    examples = ROOT / "OSWorld" / "evaluation_examples" / "examples"
    tasks = []
    for d, t in sorted(picked, key=lambda x: x[1]):
        spec = json.loads((examples / d / f"{t}.json").read_text())
        funcs = spec.get("evaluator", {}).get("func")
        funcs = funcs if isinstance(funcs, list) else [funcs]
        item = {"task": t, "domain": d, "infeasible": "infeasible" in funcs, "instruction": spec["instruction"]}
        for arm in ("native", "recall"):
            if arm in prior[t]:
                item[f"prior_{arm}"] = {"score": prior[t][arm].get("score"), "steps": prior[t][arm].get("steps")}
        tasks.append(item)

    out = {"osworld_commit": pool["osworld_commit"], "manifest": pool["manifest"], "pool_rule": pool["pool_rule"],
           "seed": SEED, "rule": "pool minus G5 minus G1, stratified by app, largest remainder, results-blind; "
                                 "step-cap tasks at their natural rate", "size": len(tasks), "tasks": tasks}
    (ROOT / "tasks" / "g2.json").write_text(json.dumps(out, indent=1))
    runs = [i[a] for i in tasks for a in ("prior_native", "prior_recall") if a in i]
    capped = sum(r["steps"] is not None and r["steps"] >= CAP for r in runs)
    print(f"{len(tasks)} tasks from {left}; per app {alloc}; infeasible {sum(i['infeasible'] for i in tasks)}; "
          f"earlier runs at the step cap {capped}/{len(runs)}; earlier mean score "
          f"{sum(r['score'] or 0 for r in runs) / max(len(runs), 1):.2f}")


if __name__ == "__main__":
    main()
