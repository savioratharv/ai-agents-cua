"""Shadow run (arm plan_stall_shadow): does VM evidence make the done gate better than the screenshot alone?

    .venv/Scripts/python.exe scripts/probe_report.py [shadow_run] [control_run]     # defaults: g4-shadow60 g4-gap60

Each gated done claim in the shadow run has two scores from the same decision model on the same claim:
P(complete) from the screenshots (exactly plan_stall_gate's request) and from screenshots + VM evidence.
Nothing acted on them, so the claim's checker score is a clean label (pass = score >= 1).

Prints, for both gates: AUROC with a task-level bootstrap CI and the paired AUROC difference; at the threshold
rule used for plan_stall_gate (the 10th percentile of P over true claims: at most ~10% of true claims rejected),
how many false claims each would catch. That rule's threshold on the evidence scores is the suggested
--gate-threshold for plan_stall_vmgate (fit in-sample: test it on other tasks). Also: probe errors, latency
and evidence size; gate and Opus cost; and the shadow arm's success vs the control run (plan_stall), paired.
"""
import json
import random
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(run):
    path = ROOT / "results" / run / "summary.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    return {(r["task"], r["repeat"]): r for r in rows if r.get("status") == "done"}


def ok(r):
    return (r.get("score") or 0) >= 1


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)


def auroc(pos, neg):
    """P(a true claim scores higher than a false one), ties count half. None if a class is empty."""
    if not pos or not neg:
        return None
    return sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else "g4-shadow60"
    ctrl = sys.argv[2] if len(sys.argv) > 2 else "g4-gap60"
    rows = load(run)
    if not rows:
        sys.exit(f"no scored attempts in results/{run}/summary.jsonl")
    claims = [r for r in rows.values() if r["router"].get("gate_p_screen") is not None
              and r["router"].get("gate_p_evidence") is not None]
    print(f"{run}: {len(rows)} scored attempts, {len(claims)} done claims with both gate scores "
          f"(ends: { {e: sum(r['end'] == e for r in rows.values()) for e in sorted({r['end'] for r in rows.values()})} })")
    true = [r for r in claims if ok(r)]
    false = [r for r in claims if not ok(r)]
    print(f"  true claims {len(true)}, false claims {len(false)}")

    def scores(rs, kind):
        return [r["router"][f"gate_p_{kind}"] for r in rs]

    tasks = sorted({r["task"] for r in claims})
    rng, boot = random.Random(0), {"screen": [], "evidence": [], "diff": []}
    for _ in range(5000):
        sample = [r for t in rng.choices(tasks, k=len(tasks)) for r in claims if r["task"] == t]
        t_, f_ = [r for r in sample if ok(r)], [r for r in sample if not ok(r)]
        a = {k: auroc(scores(t_, k), scores(f_, k)) for k in ("screen", "evidence")}
        if None not in a.values():
            boot["screen"].append(a["screen"])
            boot["evidence"].append(a["evidence"])
            boot["diff"].append(a["evidence"] - a["screen"])
    print("\n  gate                  AUROC (95% CI, task bootstrap)   threshold*  false caught  true rejected")
    for kind in ("screen", "evidence"):
        a = auroc(scores(true, kind), scores(false, kind))
        thr = pct(scores(true, kind), 0.10)
        caught = sum(p < thr for p in scores(false, kind)) if thr is not None else 0
        rejected = sum(p < thr for p in scores(true, kind)) if thr is not None else 0
        ci = (f"[{pct(boot[kind], 0.025):.2f}, {pct(boot[kind], 0.975):.2f}]" if boot[kind] else "[-]")
        name = "screenshot only" if kind == "screen" else "screenshot + evidence"
        print(f"  {name:<22}{'-' if a is None else f'{a:.2f}':>5} {ci:<27}{'-' if thr is None else f'{thr:.2f}':>10}"
              f"  {caught:>5}/{len(false):<6}  {rejected:>4}/{len(true)}")
    if boot["diff"]:
        print(f"  AUROC difference (evidence - screen): 95% CI [{pct(boot['diff'], 0.025):+.2f}, {pct(boot['diff'], 0.975):+.2f}]")
    thr = pct(scores(true, "evidence"), 0.10)
    print(f"  * 10th percentile of P over true claims (in-sample). Suggested --gate-threshold for plan_stall_vmgate: "
          f"{'-' if thr is None else f'{thr:.2f}'}")

    print("\n  false claims (task, repeat, P screen -> P evidence):")
    for r in sorted(false, key=lambda r: r["router"]["gate_p_evidence"]):
        print(f"    {r['task'][:8]} r{r['repeat']}  {r['router']['gate_p_screen']:.2f} -> {r['router']['gate_p_evidence']:.2f}"
              f"  score {r['score']:.2f}")

    n = len(rows)
    lat = [r["router"]["probe_s"] for r in claims if r["router"].get("probe_s") is not None]
    print(f"\n  probe: errors in {sum(bool(r['router'].get('probe_errors')) for r in claims)}/{len(claims)} claims; "
          f"latency median {pct(lat, 0.5) or 0:.1f} s (max {max(lat, default=0):.1f}); evidence median "
          f"{pct([r['router']['evidence_chars'] for r in claims], 0.5) or 0} chars")
    gate = sum(r["router"].get("gate_usd") or 0 for r in rows.values())
    opus = sum(r["router"]["opus_usd"] for r in rows.values())
    print(f"  cost: gate ${gate:.4f} total (${gate / max(1, len(claims)):.5f} per claim, both variants); "
          f"Opus ${opus:.2f} total, ${opus / n:.3f} per attempt")

    c = load(ctrl)
    keys = sorted(set(rows) & set(c))
    if keys:
        ps, pc = sum(ok(rows[k]) for k in keys), sum(ok(c[k]) for k in keys)
        b = sum(ok(rows[k]) and not ok(c[k]) for k in keys)
        w = sum(ok(c[k]) and not ok(rows[k]) for k in keys)
        print(f"\n  vs {ctrl} (same arm logic, a replicate): passes {ps}/{len(keys)} vs {pc}/{len(keys)}; "
              f"wins {b} / losses {w}, McNemar p = {mcnemar(b, w):.3f}")


if __name__ == "__main__":
    main()
