"""Load-test the vLLM server with realistic agent sessions (no VMs).

Each virtual session is a real agent (Holo or UI-Mate) fed saved OSWorld screenshots for --turns steps,
so prompts grow and prefix caching behaves as in a run. Sessions run --concurrency at a time.
Reports per-call latency (p50/p90), calls/min, tokens and cache hit rate per concurrency level.

    python scripts/load_test.py --agent holo --shots results/vmtest1 --levels 20 40 60
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness.llm import CallLog, make_client  # noqa: E402


def env_file() -> None:
    import os
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v.strip())


def session(agent_kind: str, shots: list[bytes], turns: int, seed: int) -> list[dict]:
    log = CallLog()
    client = make_client()
    if agent_kind == "holo":
        from harness.holo_agent import HoloAgent
        agent = HoloAgent(client, log)
        agent.seed = seed
    else:
        from harness.uimate import make_uimate_agent
        agent = make_uimate_agent(client, log)
        agent.reset()
        agent.transport.seed = seed
    rng = random.Random(seed)
    for _ in range(turns):
        _, actions = agent.predict("Open the settings and change the theme to dark.", {"screenshot": rng.choice(shots)})
        if actions and actions[-1] in ("DONE", "FAIL"):
            break
    return log.calls


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["holo", "uimate"], default="holo")
    ap.add_argument("--shots", type=Path, required=True, help="dir searched for step_*.png")
    ap.add_argument("--levels", type=int, nargs="+", default=[20, 40, 60])
    ap.add_argument("--turns", type=int, default=8)
    args = ap.parse_args()
    env_file()
    shots = [p.read_bytes() for p in sorted(args.shots.rglob("step_*.png"))[:200]]
    assert shots, "no screenshots found"
    report = []
    for level in args.levels:
        t0 = time.time()
        with ThreadPoolExecutor(level) as pool:
            calls = [c for r in pool.map(lambda s: session(args.agent, shots, args.turns, s), range(level)) for c in r]
        wall = time.time() - t0
        lat = sorted(c["latency_s"] for c in calls)
        prompt = sum(c["prompt_tokens"] or 0 for c in calls)
        cached = sum(c["cached_tokens"] or 0 for c in calls)
        row = {"concurrency": level, "calls": len(calls), "wall_s": round(wall, 1),
               "calls_per_min": round(60 * len(calls) / wall, 1),
               "p50_s": round(statistics.median(lat), 2), "p90_s": round(lat[int(0.9 * (len(lat) - 1))], 2),
               "prompt_tok_mean": round(prompt / len(calls)),
               "completion_tok_mean": round(sum(c["completion_tokens"] or 0 for c in calls) / len(calls)),
               "cache_hit": round(cached / prompt, 3) if prompt else None,
               "finish_length": sum(c["finish_reason"] == "length" for c in calls)}
        print(json.dumps(row), flush=True)
        report.append(row)
    out = ROOT / "results" / f"loadtest-{args.agent}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
