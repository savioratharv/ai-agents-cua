"""Offline pilot for self-consistency voting (harness/vote.py): would voting change Holo's bad steps and keep its good ones?

Replays logged Holo steps from local trajectories (rebuilding the prompt Holo saw: task, Opus plan, the advisor notes
it was shown, its calls, and the first + latest five screenshots), samples n replies to that prompt, votes, and
compares the vote with what Holo actually did. Needs the GPU up (VLLM_* in .env); no Opus, no VMs.

    .venv/Scripts/python.exe scripts/vote_pilot.py [--per-class 40] [--n 5] [--runs g4-esc60 g4-check60-ar g4-shadow60]

Step classes (chosen before sampling, from the logs alone; a fixed seed picks which steps):
  bad   repeat     the same call as Holo's previous step (not wait)
        no_effect  a click after which the screen barely changed (the router's own stall measure)
        false_done the attempt's final `answer`, in an attempt that failed (score < 1)
  good  good_click a click in an attempt that passed, after which the screen changed, not a repeat
        true_done  the attempt's final `answer`, in an attempt that passed
Go/no-go: the vote should change bad steps clearly more often than good ones. For the done classes, "changed"
means the vote is no longer `answer`.

Only the task's `instruction` is read from its config; checker scores are used as labels, never sent to the model.
Output: results/vote_pilot/<name>.jsonl (gitignored) and a summary table.
"""
import argparse
import base64
import glob
import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from harness.holo_agent import SYSTEM_PROMPT, TOOLS  # noqa: E402
from harness.llm import CallLog, chat, make_client  # noqa: E402
from harness.router import STILL_FRAC  # noqa: E402
from harness.vote import CLICKS, same_reply, vote  # noqa: E402

BAD, GOOD = ("repeat", "no_effect", "false_done"), ("good_click", "true_done")


def small(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("L").resize((96, 54)), dtype=np.float32)


def instruction(task: str) -> str:
    cfg = glob.glob(str(ROOT / "OSWorld" / "evaluation_examples" / "examples" / "*" / f"{task}.json"))[0]
    return json.load(open(cfg))["instruction"]  # the task text only, never the evaluator


class Attempt:
    """One logged attempt's Holo steps: the prompt at any step, and what Holo did."""

    def __init__(self, d: Path):
        self.d, self.task = d, d.parent.name
        self.score = json.loads((d / "result.json").read_text())["score"]
        rows = [json.loads(line) for line in open(d / "traj.jsonl")]
        self.first = {r["step"]: r for r in rows if r["i"] == 0}
        self.last_i = {}
        for r in rows:
            self.last_i[r["step"]] = max(r["i"], self.last_i.get(r["step"], 0))
        self.resp = {s: (json.loads(r["response"]) if (r["response"] or "").startswith("{") else {}) for s, r in self.first.items()}
        # Holo's steps: replies with `calls` (Opus takeover steps carry `takeover` instead)
        self.holo_steps = [s for s in sorted(self.resp) if "calls" in self.resp[s] and "takeover" not in self.resp[s]]
        # Opus took over at some point: the score is Opus's work, so it can't label Holo's steps good or false-done
        self.took_over = any("takeover" in r for r in self.resp.values())
        events = self.resp.get(1, {}).get("router", [])
        self.plan = next((e["reply"] for e in events if e.get("opus") == "plan"), None)

    def shot_before(self, i: int) -> Path:
        return self.d / ("step_0.png" if i == 1 else f"step_{i - 1}_{self.last_i[i - 1]}.png")

    def shot_after(self, i: int) -> Path:
        return self.d / f"step_{i}_{self.last_i[i]}.png"

    def note(self, i: int) -> str:
        return next((e["reply"] for e in self.resp[i].get("router", []) if e.get("opus") == "advice"), "")

    def obs(self, i: int) -> dict:
        note = self.note(i)
        return {"role": "user", "content": [
            {"type": "text", "text": (f"<advisor>\n{note}\n</advisor>\n" if note else "") + "<observation>\n"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(self.shot_before(i).read_bytes()).decode()}},
            {"type": "text", "text": "\n</observation>"}]}

    def messages(self, k: int) -> list[dict]:
        msgs = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": instruction(self.task) + (
                    f"\n\nA more capable assistant suggests this plan:\n{self.plan}" if self.plan else "")}]
        for i in range(1, k):
            msgs.append(self.obs(i))
            calls = [{"id": f"c{i}_{j}", "type": "function",
                      "function": {"name": c["name"], "arguments": json.dumps(c.get("args") or {})}}
                     for j, c in enumerate(self.resp[i]["calls"]) if "args" in c]
            msgs.append({"role": "assistant", "content": self.resp[i].get("content") or "", **({"tool_calls": calls} if calls else {})})
            msgs += [{"role": "tool", "tool_call_id": c["id"], "content": "ok"} for c in calls]
        msgs.append(self.obs(k))
        imgs = [c for m in msgs if m["role"] == "user" and isinstance(m["content"], list) for c in m["content"]
                if c.get("type") == "image_url"]
        for c in imgs[1:-5]:  # the agent's own window: step-0 screenshot plus the latest five
            c.clear()
            c.update({"type": "text", "text": "[screenshot evicted]"})
        return msgs

    def calls(self, i: int) -> list[dict]:
        return [c for c in self.resp[i]["calls"] if "args" in c]


def classify(a: Attempt) -> list[tuple[str, int]]:
    out = []
    for n, s in enumerate(a.holo_steps):
        calls = a.calls(s)
        if not calls or s not in a.last_i:
            continue
        name = calls[0]["name"]
        prev = a.calls(a.holo_steps[n - 1]) if n else []
        if name == "answer" and s == a.holo_steps[-1]:
            if not a.took_over:
                out.append(("true_done" if a.score >= 1 else "false_done", s))
        elif name != "wait" and prev and same_reply(calls, prev) and json.dumps(calls) == json.dumps(prev):
            out.append(("repeat", s))
        elif name in CLICKS and a.shot_after(s).exists():
            changed = float(np.mean(np.abs(small(a.shot_after(s)) - small(a.shot_before(s))) > 8))
            if changed < STILL_FRAC:
                out.append(("no_effect", s))
            elif a.score >= 1 and not a.took_over:
                out.append(("good_click", s))
    return out


def parse(message) -> list[dict]:
    out = []
    for c in message.tool_calls or []:
        try:
            out.append({"name": c.function.name, "args": json.loads(c.function.arguments or "{}")})
        except ValueError:
            pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=["g4-esc60", "g4-check60-ar", "g4-shadow60"])
    ap.add_argument("--per-class", type=int, default=40)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name", default="pilot")
    args = ap.parse_args()

    attempts = [Attempt(Path(p).parent) for run in args.runs
                for p in sorted(glob.glob(str(ROOT / "results" / run / "*" / "*" / "traj.jsonl")))
                if (Path(p).parent / "result.json").exists()]
    pool = {c: [] for c in BAD + GOOD}
    for a in attempts:
        for c, s in classify(a):
            pool[c].append((a, s))
    rng = random.Random(args.seed)
    picked = [(c, a, s) for c in pool for a, s in rng.sample(pool[c], min(args.per_class, len(pool[c])))]
    print(f"{len(attempts)} attempts; candidate steps: { {c: len(v) for c, v in pool.items()} }; sampling {len(picked)} steps x {args.n}",
          flush=True)

    from harness.runner import wait_for_model
    t0 = time.time()
    wait_for_model(os.environ["VLLM_BASE_URL"], os.environ["VLLM_API_KEY"], timeout_s=900)  # cold start: ~2 min
    print(f"model server ready after {time.time() - t0:.0f} s", flush=True)
    client = make_client(timeout=280)

    def run_one(item):
        c, a, s = item
        log = CallLog()
        t0 = time.time()
        try:
            r = chat(client, log, model="holo", messages=a.messages(s), tools=TOOLS, tool_choice="required",
                     temperature=0.8, n=args.n, seed=args.seed * 1000 + s)
        except Exception as e:  # noqa: BLE001
            return {"class": c, "task": a.task, "attempt": a.d.name, "step": s, "error": repr(e)[:200]}
        replies = [parse(ch.message) for ch in r.choices]
        win, size = vote(replies)
        logged = a.calls(s)
        voted = replies[win]
        if c in ("false_done", "true_done"):
            changed = not (voted and voted[0]["name"] == "answer")
        else:
            changed = not same_reply(voted, logged)
        return {"class": c, "task": a.task, "attempt": a.d.name, "run": a.d.parent.parent.name, "step": s,
                "logged": logged, "voted": voted, "group": size, "n": len(replies), "changed": changed,
                "single_differs": [not same_reply(x, logged) for x in replies],
                "latency_s": round(time.time() - t0, 1), "completion_tokens": log.calls[-1]["completion_tokens"]}

    with ThreadPoolExecutor(args.concurrency) as ex:
        results = list(ex.map(run_one, picked))
    out = ROOT / "results" / "vote_pilot"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{args.name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n",
                                         encoding="utf-8")

    print(f"\n{'class':12} {'kind':5} {'steps':>5} {'vote changes':>13} {'one sample differs':>19} {'mean group':>11} {'errors':>6}")
    for c in BAD + GOOD:
        rs = [r for r in results if r["class"] == c and "error" not in r]
        err = sum(1 for r in results if r["class"] == c and "error" in r)
        if not rs:
            print(f"{c:12} {'bad' if c in BAD else 'good':5} {0:>5}")
            continue
        ch = sum(r["changed"] for r in rs) / len(rs)
        single = float(np.mean([x for r in rs for x in r["single_differs"]]))
        print(f"{c:12} {'bad' if c in BAD else 'good':5} {len(rs):>5} {ch:>12.0%} {single:>18.0%} "
              f"{np.mean([r['group'] for r in rs]):>8.1f}/{args.n} {err:>6}")
    lat = [r["latency_s"] for r in results if "latency_s" in r]
    print(f"\nlatency per {args.n}-sample request: median {np.median(lat):.1f} s; saved {out / (args.name + '.jsonl')}")


if __name__ == "__main__":
    main()
