"""G4 report: each router arm against the paired Holo-alone baseline on the same tasks.

    python scripts/g4_report.py g4 [g4-random ...]
    python scripts/g4_report.py g4 g4-dev60

Rows from all the runs given are merged by arm name, so never pass two runs that share an arm on the same tasks
(e.g. g4-gap60 and g4-dev60 both have plan_stall): the later run's rows would silently replace the earlier's.

Per arm: success rate (mean over repeats), paired difference vs `base` with a task-level bootstrap 95% CI,
an exact McNemar test on (task, repeat) pairs (same Holo seed in both arms), gap closed
= (arm - base) / (opus - base), Opus calls / % of steps escalated / screenshots sent / dollars per attempt.
"""

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
tasks = {t["task"]: t for t in json.loads((ROOT / "tasks" / "g4.json").read_text())["tasks"]}
opus = {}
for run in ("g3-opus", "g3-opus-always"):
    p = ROOT / "results" / run / "summary.jsonl"
    if p.exists():
        for r in map(json.loads, p.read_text().splitlines()):
            if r["status"] == "done":
                opus[r["task"]] = r["score"]

rows = []
for run in sys.argv[1:] or ["g4"]:
    rows += [json.loads(l) for l in (ROOT / "results" / run / "summary.jsonl").read_text().splitlines() if l.strip()]
valid = [r for r in rows if r["status"] == "done"]
by = defaultdict(dict)  # arm -> (task, repeat) -> row
for r in valid:
    by[r["arm"]][(r["task"], r["repeat"])] = r
print(f"{len(rows)} attempts, {len(valid)} valid; not valid: "
      f"{[(r['task'][:8], r['arm'], r['repeat'], r['status']) for r in rows if r['status'] != 'done']}")


def task_means(arm, keys=None):
    m = defaultdict(list)
    for (t, rep), r in by[arm].items():
        if keys is None or (t, rep) in keys:
            m[t].append(r["score"])
    return {t: sum(v) / len(v) for t, v in m.items()}


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


base = by.get("base", {})
opus_mean = sum(opus.get(t, 0) for t in tasks) / len(tasks)
print(f"Opus alone (G3, one run): {opus_mean:.3f} over {len(tasks)} tasks")
hdr = f"{'arm':16} {'n':>4} {'success':>8} {'vs base':>8} {'95% CI':>15} {'McNemar p':>10} {'gap closed':>10} " \
      f"{'+/-':>7} {'calls/att':>9} {'%steps':>7} {'shots/att':>9} {'$/att':>7}"
print(hdr)
for arm in ["base", "verify", "plan", "stall", "random", "plan_stall", "plan_stall_check", "plan_stall_escalate", "plan_stall_vote"]:
    if arm not in by:
        continue
    keys = set(by[arm]) & set(base)
    a, b0 = task_means(arm, keys), task_means("base", keys)
    common = sorted(set(a) & set(b0))
    sa, sb = sum(a[t] for t in common) / len(common), sum(b0[t] for t in common) / len(common)
    so = sum(opus.get(t, 0) for t in common) / len(common)
    rng = random.Random(0)
    diffs = []
    for _ in range(4000):
        s = [rng.choice(common) for _ in common]
        diffs.append(sum(a[t] - b0[t] for t in s) / len(s))
    diffs.sort()
    win = sum(by[arm][k]["score"] >= 1 > base[k]["score"] for k in keys)
    loss = sum(base[k]["score"] >= 1 > by[arm][k]["score"] for k in keys)
    rs = [by[arm][k] for k in keys]
    st = [r.get("router") or {} for r in rs]
    steps = sum(r["steps"] for r in rs)
    adv = sum(s.get("advice", 0) for s in st)
    print(f"{arm:16} {len(keys):>4} {sa:>8.3f} {sa - sb:>+8.3f} [{diffs[100]:+.3f},{diffs[3899]:+.3f}] {mcnemar(win, loss):>10.3f} "
          f"{(sa - sb) / (so - sb) if so > sb else float('nan'):>10.2f} {win:>3}/{loss:<3} "
          f"{sum(s.get('opus_calls', 0) for s in st) / len(rs):>9.2f} {100 * adv / max(steps, 1):>6.1f}% "
          f"{sum(s.get('screens_sent', 0) for s in st) / len(rs):>9.2f} {sum(s.get('opus_usd', 0) for s in st) / len(rs):>7.3f}")

print("\nBy group (success, mean over repeats):")
for grp in ("headroom", "holo_once", "holo_always"):
    ts = [t for t in tasks if tasks[t]["group"] == grp]
    line = f"  {grp:12} ({len(ts)}) "
    for arm in ["base", "verify", "plan", "stall", "random", "plan_stall", "plan_stall_check", "plan_stall_escalate", "plan_stall_vote"]:
        if arm in by:
            m = task_means(arm)
            vals = [m[t] for t in ts if t in m]
            line += f"{arm} {sum(vals) / max(len(vals), 1):.2f}  "
    print(line + f"opus {sum(opus.get(t, 0) for t in ts) / len(ts):.2f}")

print("\nVerifier and stall details:")
for arm in ["verify", "stall", "random", "plan_stall"]:
    if arm not in by:
        continue
    rs = list(by[arm].values())
    st = [r.get("router") or {} for r in rs]
    rej = [r for r, s in zip(rs, st) if s.get("rejections")]
    print(f"  {arm}: verifies {sum(s.get('verifies', 0) for s in st)}, rejections {sum(s.get('rejections', 0) for s in st)} "
          f"in {len(rej)} attempts (final score {sum(r['score'] for r in rej):.1f}), "
          f"advice calls {sum(s.get('advice', 0) for s in st)}, "
          f"accepted claims that scored 0: {sum(1 for r, s in zip(rs, st) if r['end'] in ('DONE', 'FAIL') and r['score'] < 1 and s.get('verifies'))}")
    whys = defaultdict(int)
    for s in st:
        for t in s.get("triggers", []):
            w = t["why"]
            whys["repeat" if "repeated" in w else "still screen" if "screen" in w else "step 15" if "steps" in w
                 else "random"] += 1
    if whys:
        print(f"    triggers: {dict(whys)}")
