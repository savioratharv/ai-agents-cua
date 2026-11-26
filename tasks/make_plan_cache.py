"""Cache one Opus step-0 plan per task from a logged run, for the runner's --plan-cache.

    .venv/Scripts/python.exe tasks/make_plan_cache.py [run] [arm] [repeat]    # default: g4-esc60 plan_stall_escalate 1

Fixed rule, decided before any run uses the cache: the plan of the given repeat, for every task, whatever that
attempt's outcome. The plan was written at step 0 from the task instruction and the start screenshot only.
Logged plans are cut at 1,500 characters; those are trimmed back to their last complete line. Needs the run's
trajectories locally (they aren't in git); writes tasks/plans_<run>_r<repeat>.json, which is.
"""
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
run = sys.argv[1] if len(sys.argv) > 1 else "g4-esc60"
arm = sys.argv[2] if len(sys.argv) > 2 else "plan_stall_escalate"
rep = int(sys.argv[3]) if len(sys.argv) > 3 else 1
CUT = 1500  # router events keep reply[:1500]

plans, trimmed = {}, []
for p in sorted(glob.glob(str(ROOT / "results" / run / "*" / f"{arm}-r{rep}" / "traj.jsonl"))):
    task = Path(p).parent.parent.name
    first = next(r for r in map(json.loads, open(p, encoding="utf-8")) if r["step"] == 1 and r["i"] == 0)
    plan = next(e["reply"] for e in json.loads(first["response"])["router"] if e.get("opus") == "plan")
    if len(plan) >= CUT:
        plan = plan.rsplit("\n", 1)[0].rstrip()
        trimmed.append(task)
    plans[task] = plan
out = ROOT / "tasks" / f"plans_{run}_r{rep}.json"
out.write_text(json.dumps({"source": f"results/{run}, arm {arm}, repeat {rep}, step-0 Opus plan",
                           "rule": "every task's plan from that repeat, whatever its outcome",
                           "trimmed_at_1500_chars": trimmed, "plans": plans}, indent=1, ensure_ascii=False) + "\n",
               encoding="utf-8")
print(f"{len(plans)} plans -> {out.relative_to(ROOT)} ({len(trimmed)} trimmed to their last complete line)")
