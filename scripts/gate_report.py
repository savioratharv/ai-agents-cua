"""Done gate + Opus takeover (arm plan_stall_gate) vs the same tasks without the gate (plan_stall).

    .venv/bin/python scripts/gate_report.py [gate_run] [control_run]     # defaults: g4-gate60 g4-gap60

Pairs attempts by (task, repeat) across the two runs: success with an exact McNemar p and a task-level
bootstrap CI; what the gate did with each done claim (accepted / rejected -> takeover, and how those
attempts scored); takeover steps and endings; Opus, gate and screenshot counts per attempt.
"""
import json
import random
import sys
from collections import Counter
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(run):
    rows = [json.loads(line) for line in (ROOT / "results" / run / "summary.jsonl").read_text().splitlines()]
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
    print(f"\n  ends: {dict(Counter(r['end'] for r in rows))}")
    print(f"  done claims gated: {len(gated)} (errors: {sum(bool(r['router'].get('gate_error')) for r in gated)})")
    print(f"    accepted: {len(accepted)}, of which passed {sum(ok(r) for r in accepted)}")
    print(f"    rejected -> Opus takeover: {len(rejected)}, of which passed {sum(ok(r) for r in rejected)}")
    if rejected:
        ts = [r["router"]["takeover_steps"] for r in rejected]
        print(f"    takeover endings {dict(Counter(r['router']['takeover_end'] for r in rejected))}; "
              f"steps mean {sum(ts) / len(ts):.1f} (max {max(ts)}); "
              f"takeover $ {sum(r['router']['takeover_usd'] for r in rejected):.2f} total")
        for r in sorted(rejected, key=lambda r: (r["task"], r["repeat"])):
            cr = c.get((r["task"], r["repeat"]))
            print(f"      {r['task'][:8]} r{r['repeat']} p={r['router']['gate_p']:.2f} at step {r['router']['takeover_step']}: "
                  f"{r['router']['takeover_steps']} Opus steps, end {r['router']['takeover_end']}, score {r['score']:.0f}"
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
