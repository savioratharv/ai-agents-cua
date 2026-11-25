"""Build the frozen task lists (README.md, "Gates"): the task pool, the G5 held-out set and the G1 set.

Pool: OSWorld's test_all.json minus tasks that need a proxy and minus Google Drive tasks
(those missing from test_nogdrive.json). At OSWorld commit 5123bfd that leaves 311 tasks,
the same 311 the earlier UI-Mate-9B runs (results_paired*/) covered.

G5: 100 tasks drawn at random, stratified by app, without looking at any results.
G1: 20 hand-picked tasks (2 per app), chosen from outside G5 using the earlier UI-Mate runs.
    Every pick must have finished in fewer than 30 steps in both earlier runs.

Run from the project root:
    python tasks/make_task_lists.py --examples <OSWorld>/evaluation_examples --osworld-commit 5123bfd
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261121
G5_SIZE = 100
STEP_CAP = 30

# Outcome group = what the earlier native and recall runs of UI-Mate-9B did on the task.
G1_PICKS = {
    "both_pass": ["9656a811", "2ad9387a", "0b17a146", "66399b0d", "d38192b0",
                  "3f28fe4f", "c6bf789c", "70745df8", "b3d4a89c"],
    "flip":      ["38f48d40", "51b11269", "ce88f674", "937087b6", "bedcedc4", "5ac2891a"],
    "both_fail": ["06ca5602", "abed40dc", "5d901039", "02ce9a50", "d06f0d4d"],
}


def load_pool(examples: Path) -> dict[str, dict]:
    test_all = json.loads((examples / "test_all.json").read_text())
    nogdrive = {t for ids in json.loads((examples / "test_nogdrive.json").read_text()).values() for t in ids}
    pool = {}
    for domain, ids in test_all.items():
        for task in ids:
            spec = json.loads((examples / "examples" / domain / f"{task}.json").read_text())
            if spec.get("proxy") or task not in nogdrive:
                continue
            funcs = spec.get("evaluator", {}).get("func")
            funcs = funcs if isinstance(funcs, list) else [funcs]
            pool[task] = {"domain": domain, "instruction": spec["instruction"],
                          "infeasible": "infeasible" in funcs}
    return pool


def draw_g5(pool: dict[str, dict]) -> list[str]:
    by_domain: dict[str, list[str]] = defaultdict(list)
    for task in sorted(pool):
        by_domain[pool[task]["domain"]].append(task)
    quota = {d: G5_SIZE * len(ids) / len(pool) for d, ids in by_domain.items()}
    alloc = {d: int(q) for d, q in quota.items()}
    for d in sorted(quota, key=lambda d: quota[d] - alloc[d], reverse=True)[: G5_SIZE - sum(alloc.values())]:
        alloc[d] += 1
    rng = random.Random(SEED)
    return sorted(t for d in sorted(by_domain) for t in rng.sample(sorted(by_domain[d]), alloc[d]))


def load_prior(paths: list[Path]) -> dict[str, dict[str, dict]]:
    prior: dict[str, dict[str, dict]] = defaultdict(dict)
    for path in paths:
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                prior[row["task"]][row["arm"]] = row
    return prior


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", type=Path, required=True, help="OSWorld evaluation_examples directory")
    ap.add_argument("--osworld-commit", required=True)
    ap.add_argument("--prior", type=Path, nargs="+",
                    default=[ROOT / "results_paired/summary.jsonl", ROOT / "results_paired_b/summary.jsonl"])
    ap.add_argument("--out", type=Path, default=ROOT / "tasks")
    args = ap.parse_args()

    pool = load_pool(args.examples)
    g5 = draw_g5(pool)
    prior = load_prior(args.prior)
    source = {"osworld_commit": args.osworld_commit, "manifest": "test_all.json",
              "pool_rule": "test_all minus proxy tasks minus Google Drive tasks (not in test_nogdrive)"}

    g1 = []
    for group, prefixes in G1_PICKS.items():
        for prefix in prefixes:
            [task] = [t for t in pool if t.startswith(prefix)]
            assert task not in g5, task
            arms = prior[task]
            for arm in ("native", "recall"):
                row = arms[arm]
                assert row["status"] == "done" and row["score"] in (0.0, 1.0), (task, arm)
                assert row["steps"] < STEP_CAP, (task, arm, row["steps"])
            g1.append({"task": task, "domain": pool[task]["domain"], "group": group,
                       "infeasible": pool[task]["infeasible"],
                       "prior_native": {"score": arms["native"]["score"], "steps": arms["native"]["steps"]},
                       "prior_recall": {"score": arms["recall"]["score"], "steps": arms["recall"]["steps"]},
                       "instruction": pool[task]["instruction"]})
    per_domain = defaultdict(int)
    for item in g1:
        per_domain[item["domain"]] += 1
    assert len(g1) == 20 and set(per_domain.values()) == {2}, per_domain

    args.out.mkdir(parents=True, exist_ok=True)
    by_domain = defaultdict(list)
    for task in sorted(pool):
        by_domain[pool[task]["domain"]].append(task)
    (args.out / "pool.json").write_text(json.dumps({**source, "size": len(pool), "tasks": by_domain}, indent=1))
    (args.out / "g5_heldout.json").write_text(json.dumps(
        {**source, "seed": SEED, "rule": "stratified by app, largest remainder, results-blind",
         "size": len(g5), "tasks": g5}, indent=1))
    (args.out / "g1.json").write_text(json.dumps(
        {**source, "rule": "2 per app, outside G5, both earlier UI-Mate runs finished in < 30 steps",
         "size": len(g1), "tasks": g1}, indent=1))
    print(f"pool {len(pool)}, G5 {len(g5)}, G1 {len(g1)} -> {args.out}")


if __name__ == "__main__":
    main()
