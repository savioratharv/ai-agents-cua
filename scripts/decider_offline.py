"""Offline test of decision models (OpenRouter /api/alpha/decisions) as a router for Holo.

Replays logged Holo attempts (screenshots + traj.jsonl) and asks a decision model closed questions,
then measures how well its answers predict the logged outcomes. Nothing here touches a VM or the GPU.

  probe   a handful of calls per model: input tokens per request, cost, latency, OpenRouter usage delta
  done    one call per attempt that ended with a "done" claim: is the task complete on screen?
          Two variants: --claim (Holo's final report included) and without it.
  steps   one call per Holo step (G4 base arm by default): did the action work, is the agent stuck,
          is it on track, how far along is it?
  report  AUROC, task-split thresholds, comparison with Opus verify and with the current stall heuristics.

Leakage guard: from each OSWorld task config only the `instruction` string is read. Scores from
result.json are used as labels only, never sent to a model.

Raw answers are cached in results/decider/*.jsonl (gitignored), so `report` never re-calls the API.
"""
import argparse
import hashlib
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.router import (COOLDOWN, MAX_ADVICE, REPEAT_N, STALL_STEP, STILL_FRAC,  # noqa: E402
                            STILL_N, parse_verdict)
# The live gate (harness/decider.py) and this script share the done-check request, so the threshold fit here
# transfers to the live arm.
from harness.decider import DONE_Q, URL, done_state, done_text, encode_png, history_line  # noqa: E402

MODELS = {"gemini": "google/gemini-decision-1", "luna": "openai/gpt-6-luna-decisions", "jev": "typesafe/jev-1.14"}
HOLO_RUNS = ["g1-holo-v2", "g2-holo", "g4", "g4-steps60", "g4-gap60"]
OUT = ROOT / "results" / "decider"
TASKS = ROOT / "OSWorld" / "evaluation_examples" / "examples"


# ---------------------------------------------------------------- data

def api_key() -> str:
    key = os.environ.get("OPEN_ROUTER_KEY") or os.environ.get("OPENROUTER_API_KEY")
    if not key and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text().splitlines():
            if line.startswith(("OPEN_ROUTER_KEY=", "OPENROUTER_API_KEY=")):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("set OPEN_ROUTER_KEY in .env")
    return key


def instruction(domain: str, task: str) -> str:
    """The task text, and nothing else from the config (the evaluator holds the expected answers)."""
    text = json.loads((TASKS / domain / f"{task}.json").read_text())["instruction"]
    assert isinstance(text, str)
    return text


def attempts(runs, arms=None):
    for run in runs:
        for res in sorted((ROOT / "results" / run).glob("*/*/result.json")):
            r = json.loads(res.read_text())
            arm = r.get("arm") or "holo"
            if r.get("status") != "done" or (arms and arm not in arms):
                continue
            if not (res.parent / "traj.jsonl").exists():
                continue
            yield res.parent, {**r, "run": run, "arm": arm}


def load_steps(d: Path) -> list[dict]:
    by: dict[int, list] = {}
    for line in open(d / "traj.jsonl"):
        r = json.loads(line)
        by.setdefault(r["step"], []).append(r)
    out = []
    for s in sorted(by):
        rows = sorted(by[s], key=lambda r: r["i"])
        resp = rows[0]["response"]
        resp = json.loads(resp) if isinstance(resp, str) and resp.startswith("{") else {}
        calls = resp.get("calls") or []
        out.append({"step": s, "actions": [r["action"] for r in rows], "resp": resp, "calls": calls,
                    "after": d / f"step_{s}_{rows[-1]['i']}.png"})
    for k, st in enumerate(out):
        st["before"] = d / "step_0.png" if k == 0 else out[k - 1]["after"]
        st["history"] = [history_line(st["step"], c) for c in st["calls"]]
    return out


def recent(steps, upto: int, n: int = 8) -> str:
    h = [line for s in steps[:upto] for line in s["history"]]
    return "\n".join(h[-n:]) or "(no actions yet)"


_png_cache: dict[Path, str] = {}
_png_lock = threading.Lock()


def image_part(path: Path, detail: str | None = None) -> dict:
    """1280x720 PNG, the same bytes for every model (and what Opus sees)."""
    with _png_lock:
        url = _png_cache.get(path)
    if url is None:
        url = encode_png(path.read_bytes())
        with _png_lock:
            if len(_png_cache) > 400:
                _png_cache.clear()
            _png_cache[path] = url
    part = {"type": "image_url", "image_url": {"url": url}}
    if detail:
        part["image_url"]["detail"] = detail
    return part


def plan_of(steps) -> str:
    for s in steps[:1]:
        for e in s["resp"].get("router") or []:
            if e.get("opus") == "plan":
                return e.get("reply", "")
    return ""


# ---------------------------------------------------------------- requests

STEP_Q = {
    "effect": {"type": "noul", "instructions": "Comparing BEFORE and AFTER with the agent's reasoning, the latest "
               "action had the effect the agent intended."},
    "stuck": {"type": "noul", "instructions": "The agent is stuck: repeating itself, going in circles, blocked by "
              "an error or dialog it is not handling, or making no progress toward the task."},
    "on_track": {"type": "noul", "instructions": "The agent is on a path that will complete the task correctly."},
    "progress": {"type": "score", "instructions": "How much of the task is done in the AFTER screenshot?",
                 "criteria": ["None of the task is done yet", "Some of the task is done",
                              "Most of the task is done", "The task looks fully done"]},
}


def done_request(d: Path, r: dict, claim: bool):
    steps = load_steps(d)
    if not steps or steps[-1]["actions"][-1] != "DONE":
        return None
    last = steps[-1]
    answer = next((str((c.get("args") or {}).get("content", "")) for c in last["calls"] if c.get("name") == "answer"), "")
    text = done_text(instruction(r["domain"], r["task"]), recent(steps, len(steps) - 1))
    if claim:
        text += f"\nThe agent says it has finished, and reports:\n{answer[:1500]}\n"
    # Built lazily in the worker: encoding every screenshot up front would not fit in memory.
    return lambda: (done_state(text, image_part(d / "step_0.png")["image_url"]["url"],
                               image_part(last["before"])["image_url"]["url"]), DONE_Q)


def step_requests(d: Path, r: dict):
    steps = load_steps(d)
    task = instruction(r["domain"], r["task"])
    plan = plan_of(steps)
    # The decision after the last step can't route anything, and a finish claim is the done check's job.
    for k, s in enumerate(steps[:-1]):
        if s["actions"][-1] in ("DONE", "FAIL"):
            continue
        reasoning = str(s["resp"].get("reasoning") or s["resp"].get("content") or "")[:1500]
        text = (f"Task given to a computer-use agent:\n{task}\n\n"
                + (f"The plan it was given:\n{plan[:2000]}\n\n" if plan else "")
                + f"Its recent actions (oldest first):\n{recent(steps, k + 1)}\n\n"
                f"Its reasoning for the latest action (step {s['step']}):\n{reasoning}\n")
        yield s["step"], (lambda text=text, s=s: (
            [text, "BEFORE screenshot (before the latest action):", image_part(s["before"]),
             "AFTER screenshot (after the latest action):", image_part(s["after"])], STEP_Q))


class Client:
    def __init__(self, key: str, max_usd: float):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        self.max_usd, self.spent, self.lock = max_usd, 0.0, threading.Lock()

    def over(self) -> bool:
        with self.lock:
            return self.spent >= self.max_usd

    def ask(self, model: str, state, questions, tries: int = 6) -> dict:
        body = {"model": model, "state": state, "questions": questions}
        for attempt in range(tries):
            t0 = time.time()
            try:
                resp = self.s.post(URL, json=body, timeout=120)
            except requests.RequestException as error:
                err = repr(error)
            else:
                if resp.ok:
                    out = resp.json()
                    out["latency_s"] = round(time.time() - t0, 3)
                    with self.lock:
                        self.spent += float((out.get("usage") or {}).get("cost") or 0)
                    return out
                err = f"{resp.status_code} {resp.text[:300]}"
                if resp.status_code in (400, 401, 402, 403, 404, 413):
                    return {"error": err}
            time.sleep(min(60, 2 ** attempt + random.random()))
        return {"error": err}


def run_jobs(client: Client, model: str, out: Path, jobs, workers: int):
    """jobs: iterable of (key, meta, build) with build() -> (state, questions). Skips keys already in `out`."""
    out.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if out.exists():
        for line in open(out):
            row = json.loads(line)
            if "error" not in row:
                seen.add(row["key"])
    lock, n, errors = threading.Lock(), 0, 0

    def one(key, meta, build):
        if client.over():
            return None
        return key, meta, client.ask(model, *build())

    with ThreadPoolExecutor(workers) as pool, open(out, "a") as f:
        futures = [pool.submit(one, *job) for job in jobs if job[0] not in seen]
        for fut in as_completed(futures):
            res = fut.result()
            if res is None:
                continue
            key, meta, ans = res
            row = {"key": key, **meta, **{k: ans.get(k) for k in ("answers", "usage", "provider", "latency_s", "error")}}
            with lock:
                f.write(json.dumps(row) + "\n")
                f.flush()
                n += 1
                errors += "error" in ans and ans["error"] is not None
                if n % 100 == 0:
                    print(f"  {out.name}: {n}/{len(futures)} done, {errors} errors, ${client.spent:.3f}", flush=True)
    print(f"{out.name}: {n} new rows, {errors} errors, ${client.spent:.4f} this run"
          + (" (STOPPED at --max-usd)" if client.over() else ""))


# ---------------------------------------------------------------- commands

def cmd_probe(args):
    key = api_key()
    client = Client(key, args.max_usd)
    credits = lambda: requests.get("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"},
                                   timeout=30).json()["data"]["usage"]
    before = credits()
    d, r = next(attempts(["g4"], ["base"]))
    step, build = next(step_requests(d, r))
    state, _ = build()
    for name in args.models:
        details = [None, "low", "high"] if name == "gemini" else [None]
        for detail in details:
            st = [p if isinstance(p, str) else {**p, "image_url": {**p["image_url"], **({"detail": detail} if detail else {})}}
                  for p in state]
            ans = client.ask(MODELS[name], st, STEP_Q)
            u = ans.get("usage") or {}
            print(f"{name:6} detail={detail or 'auto':4} tokens={u.get('input_tokens')} cost={u.get('cost')} "
                  f"latency={ans.get('latency_s')}s provider={ans.get('provider')} "
                  f"answers={json.dumps(ans.get('answers'))[:300] if ans.get('answers') else ans.get('error')}")
    time.sleep(5)
    print(f"OpenRouter usage delta: {credits() - before:.6f} (sum of usage.cost: {client.spent:.6f})")


def cmd_done(args):
    client = Client(api_key(), args.max_usd)
    for name in args.models:
        for claim in ([True, False] if args.both else [args.claim]):
            out = OUT / f"done_{name}_{'claim' if claim else 'noclaim'}.jsonl"

            def jobs():
                for d, r in attempts(args.runs):
                    if r.get("end") != "DONE":
                        continue
                    build = done_request(d, r, claim)
                    if build:
                        key = f"{r['run']}/{r['task']}/{r['arm']}-r{r['repeat']}"
                        yield key, {"run": r["run"], "task": r["task"], "arm": r["arm"], "score": r.get("score")}, build
            run_jobs(client, MODELS[name], out, list(jobs()), args.workers)


def cmd_steps(args):
    client = Client(api_key(), args.max_usd)
    for name in args.models:
        out = OUT / f"steps_{name}.jsonl"

        def jobs():
            for d, r in attempts(args.runs, args.arms):
                for step, build in step_requests(d, r):
                    key = f"{r['run']}/{r['task']}/{r['arm']}-r{r['repeat']}/{step}"
                    yield key, {"run": r["run"], "task": r["task"], "arm": r["arm"], "repeat": r["repeat"],
                                "step": step, "steps": r.get("steps"), "score": r.get("score")}, build
        run_jobs(client, MODELS[name], out, list(jobs()), args.workers)


# ---------------------------------------------------------------- analysis

def auroc(pos, neg) -> float:
    """P(score of a positive > score of a negative), ties count half."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if not len(pos) or not len(neg):
        return float("nan")
    allv = np.concatenate([pos, neg])
    ranks = np.argsort(np.argsort(allv, kind="mergesort"), kind="mergesort") + 1.0
    for v in np.unique(allv):  # average ranks over ties
        m = allv == v
        ranks[m] = ranks[m].mean()
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def boot_ci(rows, stat, n=1000, seed=0):
    """Task-level bootstrap: resample tasks, keep all their rows."""
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["task"], []).append(r)
    tasks, rng, vals = list(by), random.Random(seed), []
    for _ in range(n):
        sample = [r for t in rng.choices(tasks, k=len(tasks)) for r in by[t]]
        v = stat(sample)
        if v == v:
            vals.append(v)
    return (np.percentile(vals, 2.5), np.percentile(vals, 97.5)) if vals else (float("nan"),) * 2


def fold(task: str) -> int:
    return int(hashlib.sha256(task.encode()).hexdigest(), 16) % 2


def read(path: Path) -> list[dict]:
    return [r for r in (json.loads(line) for line in open(path)) if r.get("answers")] if path.exists() else []


def opus_verdicts() -> dict[str, bool]:
    """key -> did Opus accept the attempt's final done claim (G4 verify/stall arms only)."""
    out = {}
    for d, r in attempts(["g4"], ["verify", "stall"]):
        if r.get("end") != "DONE":
            continue
        last = load_steps(d)[-1]
        ver = [e for e in last["resp"].get("router") or [] if e.get("opus") == "verify"]
        if ver:
            out[f"g4/{r['task']}/{r['arm']}-r{r['repeat']}"] = parse_verdict(ver[-1]["reply"])[0]
    return out


def report_done(max_false_reject: float):
    opus = opus_verdicts()
    print(f"\n== Done-claim check: P(complete) vs checker pass (score >= 1) ==")
    print(f"Thresholds chosen on one half of the tasks (true claims rejected <= {max_false_reject:.0%}), "
          f"applied to the other half, both ways.")
    for path in sorted(OUT.glob("done_*.jsonl")):
        rows = read(path)
        if not rows:
            continue
        for r in rows:
            r["p"], r["ok"] = r["answers"]["complete"].get("noul"), (r.get("score") or 0) >= 1
        rows = [r for r in rows if r["p"] is not None]
        stat = lambda rs: auroc([r["p"] for r in rs if r["ok"]], [r["p"] for r in rs if not r["ok"]])
        lo, hi = boot_ci(rows, stat)
        caught = rejected_true = n_false = n_true = 0
        thr = {}
        for f in (0, 1):
            train = [r for r in rows if fold(r["task"]) == f]
            test = [r for r in rows if fold(r["task"]) != f]
            ps = sorted(r["p"] for r in train if r["ok"])
            t = ps[int(max_false_reject * len(ps))] if ps else 0.5  # reject if p < t
            thr[f] = t
            for r in test:
                r["reject"] = r["p"] < t
                n_false += not r["ok"]
                n_true += r["ok"]
                caught += r["reject"] and not r["ok"]
                rejected_true += r["reject"] and r["ok"]
        cost = sum((r.get("usage") or {}).get("cost") or 0 for r in rows)
        lat = np.median([r["latency_s"] for r in rows])
        print(f"\n{path.stem}: n={len(rows)} ({n_false} false claims)  AUROC {stat(rows):.3f} [{lo:.3f}, {hi:.3f}]  "
              f"${cost:.3f} total, median {lat:.2f}s")
        print(f"  held-out: catches {caught}/{n_false} false claims, rejects {rejected_true}/{n_true} true ones "
              f"(thresholds {thr[0]:.3f} / {thr[1]:.3f})")
        sub = [r for r in rows if r["key"] in opus and opus[r["key"]]]
        if sub:
            fa = [r for r in sub if not r["ok"]]
            tr = [r for r in sub if r["ok"]]
            print(f"  on G4 claims Opus ACCEPTED: {len(fa)} were false; decider catches {sum(r['reject'] for r in fa)}, "
                  f"and rejects {sum(r['reject'] for r in tr)}/{len(tr)} true ones")
        sub = [r for r in rows if r["key"] in opus]
        if sub:
            o_ok = [opus[r["key"]] for r in sub]
            print(f"  same {len(sub)} claims, Opus verify: accepted {sum(o and not r['ok'] for o, r in zip(o_ok, sub))} false, "
                  f"rejected {sum((not o) and r['ok'] for o, r in zip(o_ok, sub))} true")


def heuristic_flags(d: Path, max_steps: int) -> list[tuple[int, str]]:
    """Replays router._stall_signal: (step, why) after each action, before the next one."""
    steps = load_steps(d)
    flags, prev, still, hist = [], None, 0, []
    for s in steps[:-1]:
        hist += s["history"]
        cur = np.asarray(Image.open(s["after"]).convert("L").resize((96, 54)), dtype=np.float32)
        if prev is not None:
            still = still + 1 if float(np.mean(np.abs(cur - prev) > 8)) < STILL_FRAC else 0
        prev = cur
        acts = [h.split(": ", 1)[1] for h in hist[-REPEAT_N:]]
        if len(acts) == REPEAT_N and len(set(acts)) == 1 and not acts[0].startswith("wait"):
            flags.append((s["step"], "repeat"))
        elif still >= STILL_N:
            flags.append((s["step"], "still"))
        elif s["step"] == STALL_STEP * max_steps // 30:
            flags.append((s["step"], "half"))
    return flags


def schedule(cands: list[int], max_steps: int) -> list[int]:
    """Apply the live limits (cooldown, max advice) to candidate flag steps."""
    out = []
    for t in sorted(cands):
        if len(out) < MAX_ADVICE * max(1, max_steps // 30) and (not out or t - out[-1] >= COOLDOWN):
            out.append(t)
    return out


def flag_stats(att: dict, flags: dict) -> dict:
    fail = [k for k, a in att.items() if not a["ok"]]
    ok = [k for k, a in att.items() if a["ok"]]
    first = {k: (flags[k][0] if flags.get(k) else None) for k in att}
    return {
        "fail_by10": sum(first[k] is not None and first[k] <= 10 for k in fail) / max(1, len(fail)),
        "fail_by15": sum(first[k] is not None and first[k] <= 15 for k in fail) / max(1, len(fail)),
        "fail_any": sum(first[k] is not None for k in fail) / max(1, len(fail)),
        "ok_by10": sum(first[k] is not None and first[k] <= 10 for k in ok) / max(1, len(ok)),
        "ok_any": sum(first[k] is not None for k in ok) / max(1, len(ok)),
        "per_attempt": float(np.mean([len(flags.get(k, [])) for k in att])),
    }


def fmt(s: dict) -> str:
    return (f"failing flagged by step 10: {s['fail_by10']:.0%}, by 15: {s['fail_by15']:.0%}, ever: {s['fail_any']:.0%} | "
            f"passing flagged by 10: {s['ok_by10']:.0%}, ever: {s['ok_any']:.0%} | flags/attempt {s['per_attempt']:.2f}")


def report_steps(runs, arms):
    print(f"\n== Step monitor ({', '.join(runs)}; arms {', '.join(arms)}): early warning of failing attempts ==")
    att = {}
    for d, r in attempts(runs, arms):
        key = f"{r['run']}/{r['task']}/{r['arm']}-r{r['repeat']}"
        att[key] = {"d": d, "ok": (r.get("score") or 0) >= 1, "task": r["task"], "max_steps": 60 if "60" in r["run"] else 30}
    heur = {k: schedule([t for t, _ in heuristic_flags(a["d"], a["max_steps"])], a["max_steps"]) for k, a in att.items()}
    print(f"{len(att)} attempts, {sum(not a['ok'] for a in att.values())} failing")
    print(f"  current stall heuristics: {fmt(flag_stats(att, heur))}")
    heur_ok = flag_stats(att, heur)["ok_any"]
    # Baselines that use no model: flag at a fixed step (i.e. "still running at step k"), or at random steps.
    last = {k: json.loads((a["d"] / "result.json").read_text())["steps"] for k, a in att.items()}
    for k_step in (8, 10, 12):
        print(f"  fixed step {k_step:2}:            {fmt(flag_stats(att, {k: [k_step] if k_step < last[k] else [] for k in att}))}")
    for q in (0.05, 0.08):
        runs = [flag_stats(att, {k: schedule([t for t in range(1, last[k]) if rng.random() < q], a["max_steps"])
                                 for k, a in att.items()}) for rng in (random.Random(i) for i in range(200))]
        print(f"  random, p={q}/step:     {fmt({x: float(np.mean([r[x] for r in runs])) for x in runs[0]})}")
    for path in sorted(OUT.glob("steps_*.jsonl")):
        rows = read(path)
        if not rows:
            continue
        seq: dict[str, dict[int, dict]] = {}
        for r in rows:
            k = r["key"].rsplit("/", 1)[0]
            if k in att:
                seq.setdefault(k, {})[r["step"]] = r["answers"]
        cost = sum((r.get("usage") or {}).get("cost") or 0 for r in rows)
        print(f"\n{path.stem}: {len(rows)} steps, {len(seq)} attempts, ${cost:.3f}, median {np.median([r['latency_s'] for r in rows]):.2f}s")
        def p(a, q, invert=False):
            v = (a.get(q) or {}).get("noul")
            return None if v is None else (1 - v if invert else v)
        signals = {
            "stuck": lambda a: p(a, "stuck"),
            "not on_track": lambda a: p(a, "on_track", True),
            "no effect": lambda a: p(a, "effect", True),
        }
        sub = {k: att[k] for k in seq}
        for name, f in signals.items():
            vals = {k: {t: v for t, a in s.items() if (v := f(a)) is not None} for k, s in seq.items()}
            vals = {k: v for k, v in vals.items() if v}
            # AUROC of the running max at step t, among attempts still going at t, vs eventual failure
            aucs = []
            for t in (5, 10, 15):
                live = [k for k in vals if any(st <= t for st in vals[k]) and max(vals[k]) > t]
                m = {k: max(v for st, v in vals[k].items() if st <= t) for k in live}
                aucs.append(auroc([m[k] for k in live if not att[k]["ok"]], [m[k] for k in live if att[k]["ok"]]))
            # threshold matched to the heuristics' false-flag rate on passing attempts
            best = None
            for thr in np.linspace(0.05, 0.99, 95):
                fl = {k: schedule([t for t, v in vals[k].items() if v >= thr], sub[k]["max_steps"]) for k in vals}
                st = flag_stats(sub, fl)
                if st["ok_any"] <= heur_ok and (best is None or st["fail_by15"] > best[1]["fail_by15"]):
                    best = (thr, st)
            print(f"  {name:13} AUROC vs failure at steps 5/10/15: " + " / ".join(f"{a:.2f}" for a in aucs))
            if best:
                print(f"  {'':13} at threshold {best[0]:.2f} (passing flagged <= heuristics'): {fmt(best[1])}")
        # The heuristics on the same attempts, for a like-for-like line
        print(f"  {'heuristics':13} same attempts: {fmt(flag_stats(sub, {k: heur[k] for k in sub}))}")


def cmd_report(args):
    report_done(args.max_false_reject)
    report_steps(args.runs, args.arms)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("probe", "done", "steps", "report"):
        s = sub.add_parser(name)
        s.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
        s.add_argument("--max-usd", type=float, default=1.0, help="stop sending new requests past this spend")
        s.add_argument("--workers", type=int, default=8)
    sub.choices["done"].add_argument("--runs", nargs="+", default=HOLO_RUNS)
    sub.choices["done"].add_argument("--claim", action="store_true", help="include Holo's final report")
    sub.choices["done"].add_argument("--both", action="store_true", help="run with and without the report")
    for name in ("steps", "report"):
        sub.choices[name].add_argument("--runs", nargs="+", default=["g4"])
        sub.choices[name].add_argument("--arms", nargs="+", default=["base"])
    sub.choices["report"].add_argument("--max-false-reject", type=float, default=0.10)
    args = p.parse_args()
    {"probe": cmd_probe, "done": cmd_done, "steps": cmd_steps, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    main()
