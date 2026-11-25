"""Stand-ins for offline tests and the first VM test: a stub agent (no model) and a fake environment (no VM)."""

from __future__ import annotations

import io
import time

from PIL import Image, ImageDraw


def png(text: str, size=(1920, 1080)) -> bytes:
    img = Image.new("RGB", size, (40, 44, 52))
    ImageDraw.Draw(img).text((40, 40), text, fill=(230, 230, 230))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class StubAgent:
    """Takes a few harmless actions, then DONE. Exercises reset, actions, screenshots and scoring."""

    SCRIPT = ["import pyautogui; pyautogui.moveTo(960, 540)", "WAIT", "DONE"]

    def __init__(self, *_, **__):
        self.turn = 0

    def reset(self, *_args, **_kwargs) -> None:
        self.turn = 0

    def predict(self, instruction: str, obs: dict):
        action = self.SCRIPT[min(self.turn, len(self.SCRIPT) - 1)]
        self.turn += 1
        return f"stub turn {self.turn}", [action]


class FakeEnv:
    """The parts of DesktopEnv the runner uses. `fail_on` makes reset raise, to test void handling."""

    def __init__(self, fail_on: set[str] | None = None, **_):
        self.fail_on = fail_on or set()
        self.task = None
        self.actions: list = []
        self.closed = False

    def reset(self, task_config=None):
        if task_config and task_config["id"] in self.fail_on:
            self.fail_on.discard(task_config["id"])
            raise ConnectionError("simulated spot reclaim")
        self.task, self.actions = task_config, []
        return self._get_obs()

    def _get_obs(self):
        return {"screenshot": png(f"{self.task['id'] if self.task else ''} step {len(self.actions)}")}

    def step(self, action, pause=2):
        self.actions.append(action)
        time.sleep(0.01)
        done = action in ("DONE", "FAIL")
        return self._get_obs(), 0, done, {}

    def evaluate(self):
        return 1.0 if self.actions and self.actions[-1] == "DONE" else 0.0

    def close(self):
        self.closed = True
