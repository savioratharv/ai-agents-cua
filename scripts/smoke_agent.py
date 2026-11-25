"""Historical (early exploration, not used by the current harness): needs an OpenGCUA checkout at 55c33ae in OpenGCUA/.

Offline smoke test of OpenGCUA's OSWorld code agent: no model, no VM, no network.

A scripted stub stands in for the model, and a stub verifier stands in for the
strong-model checker. This exercises the hooks a router will use:
the model callback, the todo ledger, intent parsing and the finish verifier.

Run from the project root:
    OpenGCUA/.venv/bin/python scripts/smoke_agent.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "OpenGCUA/packages/harness/examples/osworld"))

from maiui_code_agent import MaiUICodeAgent  # noqa: E402

SCRIPTED_REPLIES = [
    # Step 1: plan in the ledger and click (batch mode allows several statements).
    "<think>Need to open the file menu.</think>"
    "<intent>open the File menu</intent>"
    "<code>todo.update(id='t1', kind='task', content='open File menu', status='attempted')\n"
    "pyautogui.click(40, 20)</code>",
    # Step 2: claim success; the verifier will reject this one.
    "<intent>finish</intent><code>terminate('success')</code>",
    # Step 3: claim success again; the verifier accepts.
    "<intent>finish after re-check</intent><code>terminate('success', answer='done')</code>",
]


class StubModel:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, messages, options):
        self.calls.append({"messages": messages, "options": options})
        return {"choices": [{"message": {"content": SCRIPTED_REPLIES[len(self.calls) - 1]}}]}


class StubVerifier:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, instruction, turns, action):
        self.calls += 1
        if self.calls == 1:
            return {"judge": False, "analyze": "File menu is not visibly open yet."}
        return {"judge": True, "analyze": "Looks complete."}


async def main() -> int:
    model, verifier = StubModel(), StubVerifier()
    agent = MaiUICodeAgent(
        "stub-model",
        model=model,
        verifier=verifier,
        features={"enable_intent": True, "enable_todo": True, "todo_diff_snapshot": True,
                  "enable_batch_actions": True, "enable_verifier": True},
        screen_size=(1920, 1080),
    )
    agent.initialize("Open the File menu in the text editor.")
    screenshot = Image.new("RGB", (1920, 1080), "white")

    actions, result = [], ""
    for _ in SCRIPTED_REPLIES:
        out = await agent.step(screenshot, execution_result=result)
        action = out["action"]
        actions.append(action)
        print(f"step {len(actions)}: intent={out['intent']!r} action={action['action_type']}"
              + (f" feedback={action['verifier_feedback']!r}" if "verifier_feedback" in action else ""))
        result = "(stub) executed" if action["action_type"] == "code_exec" else ""
        if action["action_type"] == "finished":
            break

    checks = {
        "step 1 is code_exec": actions[0]["action_type"] == "code_exec",
        "todo ledger updated": agent.todos.get("t1") is not None and agent.todos["t1"].status == "attempted",
        "verifier rejected first finish": actions[1]["action_type"] == "wait",
        "verifier accepted second finish": actions[-1]["action_type"] == "finished",
        "screenshot sent to model": any(
            isinstance(part, dict) and part.get("type") == "image_url"
            for part in model.calls[0]["messages"][-1]["content"]
        ),
    }
    print("\nrequest options sent to the model:", model.calls[0]["options"])
    print("system prompt length:", len(agent.system_prompt), "chars")
    for name, ok in checks.items():
        print(("PASS " if ok else "FAIL ") + name)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
