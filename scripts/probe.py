"""Inspect single Holo replies on saved screenshots: thinking length, content, tool calls, finish reason.
Compares tool_choice "auto" with "required".  python scripts/probe.py results/vmtest2 [n]"""

import base64
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text().splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k, v.strip())

from harness.holo_agent import SYSTEM_PROMPT, TOOLS  # noqa: E402
from harness.llm import CallLog, chat, make_client, reasoning_of  # noqa: E402

shots_dir, n = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 4
tasks = json.loads((ROOT / "tasks" / "g1.json").read_text())["tasks"]
client, log = make_client(), CallLog()
for item in tasks[:n]:
    shot = next((shots_dir / item["task"]).rglob("step_0.png"), None)
    if not shot:
        continue
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": item["instruction"]},
            {"role": "user", "content": [{"type": "text", "text": "<observation>\n"},
             {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(shot.read_bytes()).decode()}},
             {"type": "text", "text": "\n</observation>"}]}]
    for choice in ("auto", "required"):
        r = chat(client, log, model="holo", messages=msgs, tools=TOOLS, tool_choice=choice, temperature=0.8, seed=1)
        m = r.choices[0].message
        calls = [(c.function.name, c.function.arguments) for c in (m.tool_calls or [])]
        u = log.calls[-1]
        print(json.dumps({"task": item["task"][:8], "choice": choice, "finish": r.choices[0].finish_reason,
                          "completion_tokens": u["completion_tokens"], "prompt_tokens": u["prompt_tokens"],
                          "latency_s": u["latency_s"], "reasoning_chars": len(reasoning_of(m)),
                          "content": (m.content or "")[:200], "calls": calls}, ensure_ascii=False))
