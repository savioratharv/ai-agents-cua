"""Replay a logged Holo attempt up to step k (its plan, calls and screenshots), then sample Holo's step k with the
old tools and with the --modifiers tools, and count replies that use `hold`. Needs the GPU up (VLLM_* in .env).

    .venv/bin/python scripts/probe_hold.py g4-gap60 6054afcb plan_stall-r1 2     # Ctrl+click row headers
    .venv/bin/python scripts/probe_hold.py g4-gap60 347ef137 plan_stall-r2 3     # Shift+click a cell range
    .venv/bin/python scripts/probe_hold.py g4 <task> plan-r1 2,5,9 3 new        # stray holds on ordinary steps

Arguments: run, task-id prefix, attempt dir, step(s) k (comma list), samples per step (default 4), and
"both" (default) or "new" (modifier tools only). Approximation: advisor notes after step 1 are not replayed.
"""
import base64
import glob
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k, v.strip())

from harness.holo_agent import SYSTEM_PROMPT, TOOLS, TOOLS_MODIFIERS  # noqa: E402
from harness.llm import CallLog, chat, make_client  # noqa: E402

run, prefix, attempt = sys.argv[1], sys.argv[2], sys.argv[3]
ks = [int(k) for k in sys.argv[4].split(",")]
samples = int(sys.argv[5]) if len(sys.argv) > 5 else 4
toolsets = [("old tools", TOOLS), ("modifier tools", TOOLS_MODIFIERS)]
if len(sys.argv) > 6 and sys.argv[6] == "new":
    toolsets = toolsets[1:]
d = Path(glob.glob(str(ROOT / "results" / run / f"{prefix}*" / attempt))[0])
task = d.parent.name
cfg = glob.glob(str(ROOT / "OSWorld" / "evaluation_examples" / "examples" / "*" / f"{task}.json"))[0]
instruction = json.load(open(cfg))["instruction"]  # the task text only, never the evaluator
rows = [json.loads(line) for line in open(d / "traj.jsonl")]
first = {r["step"]: r for r in rows if r["i"] == 0}  # the step's response is on its first action's row
last_i = {}
for r in rows:
    last_i[r["step"]] = max(r["i"], last_i.get(r["step"], 0))
r0 = json.loads(first[1]["response"])
plan = next((e["reply"] for e in r0.get("router", []) if e.get("opus") == "plan"), None)


def obs(i):  # the screenshot Holo saw at step i: after the last action of step i - 1
    shot = d / ("step_0.png" if i == 1 else f"step_{i - 1}_{last_i[i - 1]}.png")
    return {"role": "user", "content": [
        {"type": "text", "text": "<observation>\n"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(shot.read_bytes()).decode()}},
        {"type": "text", "text": "\n</observation>"}]}


def messages(k):
    msgs = [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": instruction + (f"\n\nA more capable assistant suggests this plan:\n{plan}" if plan else "")}]
    for i in range(1, k):
        resp = json.loads(first[i]["response"])
        msgs.append(obs(i))
        calls = [{"id": f"c{i}_{j}", "type": "function",
                  "function": {"name": c["name"], "arguments": json.dumps(c.get("args") or {})}}
                 for j, c in enumerate(resp["calls"])]
        msgs.append({"role": "assistant", "content": resp.get("content") or "", "tool_calls": calls or None})
        if not calls:
            msgs[-1].pop("tool_calls")
        msgs += [{"role": "tool", "tool_call_id": c["id"], "content": "ok"} for c in calls]
    msgs.append(obs(k))
    # the agent's own window: step-0 screenshot plus the latest five
    imgs = [c for m in msgs if m["role"] == "user" and isinstance(m["content"], list) for c in m["content"]
            if c.get("type") == "image_url"]
    for c in imgs[1:-5]:
        c.clear()
        c.update({"type": "text", "text": "[screenshot evicted]"})
    return msgs


client, log = make_client(), CallLog()
for k in ks:
    msgs = messages(k)
    logged = [c["name"] for c in json.loads(first[k]["response"])["calls"]]
    for label, tools in toolsets:
        holds = 0
        for s in range(samples):
            r = chat(client, log, model="holo", messages=msgs, tools=tools, tool_choice="required", temperature=0.8,
                     seed=1000 + s)
            calls = [(c.function.name, c.function.arguments) for c in (r.choices[0].message.tool_calls or [])]
            holds += any('"hold"' in a for _, a in calls)
            print(f"{task[:8]} step {k} {label} s{s}: {calls}")
        print(f"== {task[:8]} step {k} (logged: {logged}) {label}: {holds}/{samples} replies use hold\n")
