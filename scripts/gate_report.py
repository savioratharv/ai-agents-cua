"""Opus takeover arms (plan_stall_gate, plan_stall_check) vs the same tasks without them (plan_stall).

    .venv/bin/python scripts/gate_report.py [run] [control_run]     # defaults: g4-gate60 g4-gap60
    .venv/bin/python scripts/gate_report.py g4-check60 g4-gap60
    .venv/bin/python scripts/gate_report.py g4-dev60:plan_stall_check g4-dev60:plan_stall   # two arms of one run

A run with more than one arm must be named as run:arm, so two arms are never merged into one row per attempt.

Pairs attempts by (task, repeat) across the two runs: success with an exact McNemar p and a task-level
bootstrap CI; Holo's done claims and how many still failed (the check arm's main metric); what happened
to each claim (gate accepted / taken over by Opus, Opus's RESULT tag, score); takeover steps and endings;
Opus, gate and screenshot counts per attempt.
"""
import json
import random
import sys
from collections import Counter
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(spec, root=ROOT):
    """spec is a run name, or run:arm. Returns {(task, repeat): row} for scored attempts."""
    run, _, arm = spec.partition(":")
    rows = [json.loads(line) for line in (root / "results" / run / "summary.jsonl").read_text().splitlines()]
    arms = sorted({r.get("arm") for r in rows})
    if arm:
        rows = [r for r in rows if r.get("arm") == arm]
        if not rows:
            raise SystemExit(f"{run} has no attempts in arm {arm!r} (arms: {arms})")
    elif len(arms) > 1:
        raise SystemExit(f"{run} has several arms {arms}: name one as {run}:<arm>")
    return {(r["task"], r["repeat"]): r for r in rows if r.get("status") == "done"}


def ok(r):
    return (r.get("score") or 0) >= 1


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)


def main():
    gate_run = sys.argv[1] if len(sys.argv) > 1 else "g4-gate60"
    ctrl_run = sys.argv[2] if len(sys.argv) > 2 else "g4-gap60"
    g, c = load(gate_run), load(ctrl_run)
    keys = sorted(set(g) & set(c))
    print(f"{gate_run} vs {ctrl_run}: {len(keys)} paired attempts ({len(g)} / {len(c)} scored)")
    pg, pc = sum(ok(g[k]) for k in keys), sum(ok(c[k]) for k in keys)
    b = sum(ok(g[k]) and not ok(c[k]) for k in keys)
    w = sum(ok(c[k]) and not ok(g[k]) for k in keys)
    tasks = sorted({k[0] for k in keys})
    rng, diffs = random.Random(0), []
    for _ in range(5000):
        ks = [k for t in rng.choices(tasks, k=len(tasks)) for k in keys if k[0] == t]
        diffs.append((sum(ok(g[k]) for k in ks) - sum(ok(c[k]) for k in ks)) / max(1, len(ks)))
    diffs.sort()
    mg, mc = (sum(x[k]["score"] for k in keys) / len(keys) for x in (g, c))
    print(f"  mean score (README's success figure): gate {mg:.1%}   control {mc:.1%}")
    print(f"  passes (score >= 1): gate {pg}/{len(keys)} = {pg / len(keys):.1%}   control {pc}/{len(keys)} = {pc / len(keys):.1%}")
    print(f"  pass difference {(pg - pc) / len(keys):+.1%}, 95% CI [{diffs[125]:+.1%}, {diffs[4875]:+.1%}] (task bootstrap); "
          f"gate-only wins {b}, control-only wins {w}, McNemar p = {mcnemar(b, w):.3f}")

    rows = [g[k] for k in keys]
    gated = [r for r in rows if r["router"].get("gate_p") is not None or r["router"].get("gate_error")]
    rejected = [r for r in rows if r["router"].get("takeover_step") is not None]
    accepted = [r for r in gated if r["router"].get("takeover_step") is None]
    claims = [r for r in rows if r in gated or r in rejected]
    ctrl_claims = [c[k] for k in keys if c[k]["end"] == "DONE"]
    print(f"\n  ends: {dict(Counter(r['end'] for r in rows))}")
    print(f"  Holo's done claims that still failed: {sum(not ok(r) for r in claims)}/{len(claims)} "
          f"(control: {sum(not ok(r) for r in ctrl_claims)}/{len(ctrl_claims)} done-ended attempts failed)")
    if gated:
        print(f"  done claims gated: {len(gated)} (errors: {sum(bool(r['router'].get('gate_error')) for r in gated)})")
        print(f"    accepted: {len(accepted)}, of which passed {sum(ok(r) for r in accepted)}")
    print(f"    taken over by Opus: {len(rejected)}, of which passed {sum(ok(r) for r in rejected)}")
    verdicts = Counter(r["router"].get("takeover_verdict") for r in rejected if "takeover_verdict" in r["router"])
    for v in verdicts:
        vs = [r for r in rejected if r["router"].get("takeover_verdict") == v]
        print(f"      Opus RESULT {v}: {len(vs)}, of which passed {sum(ok(r) for r in vs)}")
    if rejected:
        ts = [r["router"]["takeover_steps"] for r in rejected]
        print(f"    takeover endings {dict(Counter(r['router']['takeover_end'] for r in rejected))}; "
              f"steps mean {sum(ts) / len(ts):.1f} (max {max(ts)}); "
              f"takeover $ {sum(r['router']['takeover_usd'] for r in rejected):.2f} total")
        for r in sorted(rejected, key=lambda r: (r["task"], r["repeat"])):
            cr = c.get((r["task"], r["repeat"]))
            x = r["router"]
            p = f"p={x['gate_p']:.2f} " if x.get("gate_p") is not None else ""
            print(f"      {r['task'][:8]} r{r['repeat']} {p}at step {x['takeover_step']}: {x['takeover_steps']} Opus steps"
                  f"{' (+' + str(x['takeover_extra']) + ' past cap)' if x.get('takeover_extra') else ''}, "
                  f"end {x['takeover_end']}, {x.get('takeover_verdict') or ''} score {r['score']:.2f}"
                  f"  (control: {cr['end'] if cr else '-'}, score {cr['score'] if cr else '-'})")
    n = len(rows)
    opus = sum(r["router"]["opus_usd"] for r in rows)
    gate = sum(r["router"].get("gate_usd") or 0 for r in rows)
    print(f"\n  per attempt: Opus ${opus / n:.3f} (control ${sum(c[k]['router']['opus_usd'] for k in keys) / n:.3f}), "
          f"gate ${gate / n:.5f}, Opus calls {sum(r['router']['opus_calls'] for r in rows) / n:.1f}, "
          f"screens to Opus {sum(r['router']['screens_sent'] for r in rows) / n:.1f}, "
          f"screens to the gate {sum(r['router'].get('gate_screens') or 0 for r in rows) / n:.1f}")
    print(f"  totals: Opus ${opus:.2f}, gate ${gate:.4f}")


if __name__ == "__main__":
    main()
