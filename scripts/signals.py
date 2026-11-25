"""Offline G2 analysis: which per-step signals come before a failure.  python scripts/signals.py g2-holo"""
import hashlib, json, sys, collections as C
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
run = sys.argv[1] if len(sys.argv) > 1 else "g2-holo"
rows = {(r["task"], r["repeat"]): r for r in map(json.loads, open(ROOT / "results" / run / "summary.jsonl")) if r["status"] == "done"}
feats = []
for (task, rep), r in rows.items():
    d = ROOT / "results" / run / task / f"r{rep}"
    steps = [json.loads(l) for l in open(d / "traj.jsonl")] if (d / "traj.jsonl").exists() else []
    first = {}
    prev_act, prev_hash, same_act, same_scr, run_same_scr = None, None, 0, 0, 0
    h0 = hashlib.md5((d / "step_0.png").read_bytes()).hexdigest()
    prev_hash = h0
    for s in steps:
        if s["i"] != 0:
            continue
        n = s["step"]
        p = d / f"step_{n}_0.png"
        h = hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else None
        act = s["action"]
        same_act = same_act + 1 if act == prev_act and act not in ("WAIT",) else 0
        run_same_scr = run_same_scr + 1 if h == prev_hash else 0
        try:
            resp = json.loads(s["response"] or "{}")
        except Exception:
            resp = {}
        err = any("error" in c for c in resp.get("calls", []))
        for name, cond in (("repeat_action_2", same_act >= 1), ("repeat_action_3", same_act >= 2),
                           ("screen_unchanged_2", run_same_scr >= 2), ("screen_unchanged_3", run_same_scr >= 3),
                           ("parse_error", err), ("wait_action", act == "WAIT"),
                           ("step_10", n >= 10), ("step_15", n >= 15), ("step_20", n >= 20)):
            if cond and name not in first:
                first[name] = n
        prev_act, prev_hash = act, h
    feats.append({"task": task, "rep": rep, "score": r["score"], "steps": r["steps"], "end": r["end"], "first": first})
names = ["repeat_action_2", "repeat_action_3", "screen_unchanged_2", "screen_unchanged_3", "parse_error", "wait_action", "step_10", "step_15", "step_20"]
n_fail = sum(f["score"] < 1 for f in feats); n_pass = len(feats) - n_fail
print(f"{len(feats)} attempts: {n_pass} pass, {n_fail} fail")
print(f"{'signal':20} {'fires on fail':>14} {'fires on pass':>14} {'P(fail|fires)':>14} {'median first step':>18}")
for nm in names:
    fired = [f for f in feats if nm in f["first"]]
    ff = sum(f["score"] < 1 for f in fired); fp = len(fired) - ff
    med = sorted(f["first"][nm] for f in fired)[len(fired) // 2] if fired else None
    print(f"{nm:20} {ff:>6}/{n_fail:<7} {fp:>6}/{n_pass:<7} {ff / max(len(fired), 1):>14.2f} {str(med):>18}")
# combined candidate: any of repeat_action_2 / screen_unchanged_2 / step_15
for combo in (("repeat_action_2", "screen_unchanged_2"), ("repeat_action_2", "screen_unchanged_2", "step_15"),
              ("repeat_action_3", "screen_unchanged_3", "step_15")):
    fired = [f for f in feats if any(c in f["first"] for c in combo)]
    ff = sum(f["score"] < 1 for f in fired)
    print("any of", combo, f"fail {ff}/{n_fail}, pass {len(fired) - ff}/{n_pass}")
json.dump(feats, open(ROOT / "results" / run / "signals.json", "w"))
