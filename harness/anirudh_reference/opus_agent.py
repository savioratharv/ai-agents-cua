"""Opus 5.5 alone as an OSWorld agent (G3's upper bound), using Anthropic's own computer-use tool.

- Reached through the CMU AI Gateway (LiteLLM in front of Amazon Bedrock), model `us.anthropic.claude-opus-5-5`.
  That is the only path the experiments used. OPUS_BASE_URL / OPUS_MODEL / OPUS_API_KEY point it elsewhere,
  e.g. Anthropic's API (OPUS_BASE_URL=https://api.anthropic.com, OPUS_MODEL=claude-opus-5-5); untested here,
  and PRICE below (gateway list prices) would then only approximate spend.
  Bedrock still takes the `computer_20251124` tool (beta `computer-use-2025-11-24`); the newer
  `computer_toolset_20260801` form is rejected by the gateway's translation layer (probe, 2026-11-23).
  Anthropic's own API is the reverse for Opus 5.5: it takes only `computer_toolset_20260801`, so with
  OPUS_BASE_URL=https://api.anthropic.com the agent switches to that form (TOOLSET below; probe, 2026-11-25).
- Screenshots are scaled from 1920x1080 to 1280x720 (within the model's image limits); its pixel coordinates
  are mapped back by x1.5.
- Same extra tool as Holo: `infeasible(reason)` -> OSWorld FAIL. A turn with no tool call ends the task (DONE).
- Thinking is always on for Opus 5.5 (adaptive); effort is the model default (medium) unless set.
- Screenshot history: the step-0 screenshot is kept; later ones are kept until there are EVICT_AT of them, then
  all but the latest KEEP are replaced by text in one go. Evicting in batches keeps the prompt-cache prefix
  stable between evictions instead of breaking it on every step.
- One predict() = one model call = one step, as for Holo; several tool calls in one reply all run.

predict(instruction, obs) -> (response_text, [pyautogui code | "WAIT" | "DONE" | "FAIL"]).
"""

from __future__ import annotations

import base64
import io
import json
import os
import random
import threading
import time

import anthropic
from PIL import Image

from harness.llm import CallLog, ModelUnavailable

MODEL = os.environ.get("OPUS_MODEL", "us.anthropic.claude-opus-5-5")
GATEWAY = os.environ.get("OPUS_BASE_URL", "https://ai-gateway.andrew.cmu.edu")
BETA = "computer-use-2025-11-24"
SCALED = (1280, 720)
KEEP, EVICT_AT = 5, 10
# Gateway list prices for this model (per token).
PRICE = {"input": 4.4e-6, "output": 22e-6, "cache_read": 0.22e-6, "cache_write": 5.5e-6}

SYSTEM_PROMPT = """You are a computer-use agent operating an Ubuntu 22.04 desktop (GNOME) to complete the user's task.

After every action you receive a new screenshot automatically, so you never need to request one. Each reply counts as one step, and you have at most {max_steps} steps.

When the task is complete, reply with a short report and no tool call; if the task asks for information, include it there. If the task is impossible in this environment, call `infeasible` with the reason. Do not finish until you have checked on screen that the task is actually done."""

TOOLS = [
    {"type": "computer_20251124", "name": "computer", "display_width_px": SCALED[0], "display_height_px": SCALED[1]},
    {"name": "infeasible", "description": "Declare the task impossible in this environment.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string", "description": "Why the task cannot be done"}},
                      "required": ["reason"]}},
]
# On Anthropic's own API, Opus 5.5 takes only the computer_toolset_20260801 form (no beta header; each action is a
# member tool_use block carrying toolset_name, answered with toolset_name echoed). Everything else is kept as in
# the gateway setup above: same screenshots (1280x720), prompt, infeasible tool, and action mapping; zoom stays off,
# as enable_zoom defaulted to off. OPUS_COMPUTER_TOOL=computer_20251124 / computer_toolset_20260801 overrides.
TOOLSET = os.environ.get("OPUS_COMPUTER_TOOL") == "computer_toolset_20260801" or (
    "OPUS_COMPUTER_TOOL" not in os.environ and "api.anthropic.com" in GATEWAY)
TOOLS_TOOLSET = [{"type": "computer_toolset_20260801", "configs": {"zoom": {"enabled": False}}}, TOOLS[1]]

XDO_KEYS = {"return": "enter", "kp_enter": "enter", "escape": "esc", "control": "ctrl", "control_l": "ctrl",
            "control_r": "ctrl", "ctrl_l": "ctrl", "alt_l": "alt", "alt_r": "alt", "shift_l": "shift", "shift_r": "shift",
            "super": "win", "super_l": "win", "meta": "win", "cmd": "win", "page_up": "pgup", "prior": "pgup",
            "page_down": "pgdn", "next": "pgdn", "backspace": "backspace", "delete": "delete", "space": "space",
            "minus": "-", "plus": "+", "equal": "=", "comma": ",", "period": ".", "slash": "/", "backslash": "\\",
            "semicolon": ";", "apostrophe": "'", "grave": "`", "bracketleft": "[", "bracketright": "]"}


def _key(k: str) -> str:
    k = k.strip()
    low = k.lower()
    return XDO_KEYS.get(low, low)


# Run-wide spend, shared by every agent in the process; the runner stops when it passes the budget.
_spend_lock = threading.Lock()
SPEND = {"usd": 0.0, "calls": 0}


def make_client() -> anthropic.Anthropic:
    key = os.environ.get("OPUS_API_KEY") or os.environ["CMU_API_KEY"]
    return anthropic.Anthropic(base_url=GATEWAY, api_key=key, max_retries=0, timeout=300)


class OpusAgent:
    def __init__(self, client: anthropic.Anthropic, log: CallLog, model: str = MODEL, effort: str | None = None,
                 screen_size=(1920, 1080), max_tokens: int = 16000, retries: int = 6, max_steps: int = 30):
        self.client, self.log, self.model, self.effort = client, log, model, effort
        self.system = SYSTEM_PROMPT.format(max_steps=max_steps)
        self.usd = 0.0  # this agent's own spend (SPEND is run-wide, shared across threads)
        self.width, self.height = screen_size
        self.sx, self.sy = screen_size[0] / SCALED[0], screen_size[1] / SCALED[1]
        self.max_tokens, self.retries = max_tokens, retries
        self.seed = 0
        self.reset()

    def reset(self, *_args, **_kwargs) -> None:
        self.messages: list[dict] = []
        self.pending: list[tuple[str, str | None]] = []  # (tool_use id, toolset_name) awaiting a result
        self.turn = 0
        self.parse_failures = 0

    # -- helpers -------------------------------------------------------------------------------
    @staticmethod
    def _image(png: bytes) -> dict:
        img = Image.open(io.BytesIO(png)).convert("RGB").resize(SCALED, Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                            "data": base64.b64encode(buf.getvalue()).decode()}}

    def _px(self, xy) -> tuple[int, int]:
        x, y = (float(v) for v in xy)
        return (min(max(round(x * self.sx), 0), self.width - 1), min(max(round(y * self.sy), 0), self.height - 1))

    def _image_slots(self) -> list[tuple[list, int]]:
        """(container list, index) of every image block, oldest first, including images inside tool_results."""
        slots = []
        for m in self.messages:
            if m["role"] != "user" or not isinstance(m["content"], list):
                continue
            for block in m["content"]:
                if block.get("type") == "image":
                    slots.append((m["content"], m["content"].index(block)))
                elif block.get("type") == "tool_result" and isinstance(block.get("content"), list):
                    for i, inner in enumerate(block["content"]):
                        if inner.get("type") == "image":
                            slots.append((block["content"], i))
        return slots

    def _evict(self) -> None:
        slots = self._image_slots()[1:]  # step-0 screenshot stays
        if len(slots) < EVICT_AT:
            return
        for container, i in slots[:-KEEP]:
            container[i] = {"type": "text", "text": "[older screenshot removed]"}

    def _set_cache_point(self) -> None:
        for m in self.messages:
            if isinstance(m["content"], list):
                for block in m["content"]:
                    block.pop("cache_control", None)
        self.messages[-1]["content"][-1]["cache_control"] = {"type": "ephemeral"}

    def to_actions(self, name: str, args: dict, toolset_name: str | None = None) -> list[str]:
        if toolset_name == "computer":  # toolset member call: the member name is the old `action`
            name, args = "computer", {**args, "action": name}
        if name == "infeasible":
            return ["FAIL"]
        if name != "computer":
            raise ValueError(f"unknown tool {name}")
        act = args.get("action")
        mods = [_key(k) for k in str(args.get("text") or "").replace("+", " ").split()] if act and "click" in act else []
        def with_mods(code: str) -> str:
            if not mods:
                return code
            down = "; ".join(f"pyautogui.keyDown({k!r})" for k in mods)
            up = "; ".join(f"pyautogui.keyUp({k!r})" for k in reversed(mods))
            return f"{down}; {code}; {up}"
        if act in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
            pos = ""
            if args.get("coordinate") is not None:
                x, y = self._px(args["coordinate"])
                pos = f"{x}, {y}"
            call = {"left_click": f"click({pos})", "right_click": f"rightClick({pos})",
                    "middle_click": f"middleClick({pos})", "double_click": f"doubleClick({pos})",
                    "triple_click": f"tripleClick({pos})"}[act]
            return ["import pyautogui; " + with_mods(f"pyautogui.{call}")]
        if act == "mouse_move":
            x, y = self._px(args["coordinate"])
            return [f"import pyautogui; pyautogui.moveTo({x}, {y})"]
        if act == "left_click_drag":
            sx, sy = self._px(args["start_coordinate"]) if args.get("start_coordinate") else (None, None)
            x, y = self._px(args["coordinate"])
            start = f"pyautogui.moveTo({sx}, {sy}); " if sx is not None else ""
            return [f"import pyautogui; {start}pyautogui.dragTo({x}, {y}, duration=0.5, button='left')"]
        if act in ("left_mouse_down", "left_mouse_up"):
            pos = ""
            if args.get("coordinate") is not None:
                x, y = self._px(args["coordinate"])
                pos = f"pyautogui.moveTo({x}, {y}); "
            return [f"import pyautogui; {pos}pyautogui.{'mouseDown' if act.endswith('down') else 'mouseUp'}()"]
        if act == "type":
            return [f"import pyautogui; pyautogui.write({str(args.get('text', ''))!r}, interval=0.02)"]
        if act in ("key", "hold_key"):
            combos = str(args.get("text") or "").split()
            if not combos:
                raise ValueError("key without text")
            code = "; ".join(f"pyautogui.hotkey({', '.join(repr(_key(k)) for k in c.split('+'))})" for c in combos)
            repeat = max(1, min(int(args.get("repeat") or 1), 100))  # toolset `key` only; old tool never sends it
            return [f"import pyautogui; {'; '.join([code] * repeat)}"]
        if act == "scroll":
            amount = max(1, min(int(args.get("scroll_amount") or 3), 20))
            direction = str(args.get("scroll_direction", "down")).lower()
            move = ""
            if args.get("coordinate") is not None:
                x, y = self._px(args["coordinate"])
                move = f"pyautogui.moveTo({x}, {y}); "
            call = {"up": f"scroll({amount})", "down": f"scroll({-amount})",
                    "left": f"hscroll({-amount})", "right": f"hscroll({amount})"}[direction]
            return [f"import pyautogui; {move}pyautogui.{call}"]
        if act in ("screenshot", "wait", "cursor_position", "zoom"):
            return ["WAIT"]
        raise ValueError(f"unknown computer action {act}")

    def _call(self) -> anthropic.types.beta.BetaMessage:
        kwargs = dict(model=self.model, max_tokens=self.max_tokens, system=self.system, messages=self.messages)
        kwargs.update(tools=TOOLS_TOOLSET) if TOOLSET else kwargs.update(tools=TOOLS, betas=[BETA])
        create = self.client.messages.create if TOOLSET else self.client.beta.messages.create
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        last = None
        for attempt in range(self.retries + 1):
            t0 = time.time()
            try:
                resp = create(**kwargs)
            except (anthropic.APIConnectionError, anthropic.APITimeoutError, anthropic.RateLimitError,
                    anthropic.InternalServerError) as error:
                last = error
            except anthropic.APIStatusError as error:
                if error.status_code not in (408, 409, 529):
                    raise
                last = error
            else:
                u = resp.usage
                read = getattr(u, "cache_read_input_tokens", 0) or 0
                write = getattr(u, "cache_creation_input_tokens", 0) or 0
                cost = (u.input_tokens * PRICE["input"] + u.output_tokens * PRICE["output"]
                        + read * PRICE["cache_read"] + write * PRICE["cache_write"])
                with _spend_lock:
                    SPEND["usd"] += cost
                    SPEND["calls"] += 1
                self.usd += cost
                self.log.calls.append({"latency_s": round(time.time() - t0, 3), "prompt_tokens": u.input_tokens,
                                       "completion_tokens": u.output_tokens, "cached_tokens": read,
                                       "cache_write_tokens": write, "cost_usd": round(cost, 5),
                                       "finish_reason": resp.stop_reason, "attempt": attempt})
                return resp
            time.sleep(min(5 * 2 ** attempt, 60) * (0.5 + random.random()))
        raise ModelUnavailable(f"opus call failed after {self.retries + 1} attempts: {last}")

    # -- OSWorld agent interface ---------------------------------------------------------------
    def predict(self, instruction: str, obs: dict) -> tuple[str, list[str]]:
        image = self._image(obs["screenshot"])
        if not self.messages:
            self.messages = [{"role": "user", "content": [{"type": "text", "text": instruction}, image]}]
        else:
            results = [{"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": "OK"}],
                        **({"toolset_name": ts} if ts else {})} for tid, ts in self.pending]
            if results:
                results[-1]["content"].append(image)
                self.messages.append({"role": "user", "content": results})
            else:
                self.messages.append({"role": "user", "content": [{"type": "text", "text": "Current screen:"}, image]})
        self.pending = []
        self._evict()
        self._set_cache_point()
        self.turn += 1
        resp = self._call()
        content = [b.model_dump(exclude_none=True) for b in resp.content]
        self.messages.append({"role": "assistant", "content": content})
        calls = [b for b in resp.content if b.type == "tool_use"]
        text = " ".join(b.text for b in resp.content if b.type == "text")
        actions, parsed = [], []
        for call in calls:
            toolset = getattr(call, "toolset_name", None)
            self.pending.append((call.id, toolset))
            try:
                acts = self.to_actions(call.name, dict(call.input), toolset)
            except (ValueError, KeyError, TypeError) as error:
                self.parse_failures += 1
                parsed.append({"name": call.name, "raw": call.input, "error": str(error)})
                continue
            parsed.append({"name": call.name, "args": call.input})
            actions += acts
            if acts[-1] in ("DONE", "FAIL"):
                break
        if not calls:
            actions = ["DONE"]  # a reply with no tool call is Opus's way of finishing
        # A refusal ends the attempt as an unverified finish, never as an infeasible claim.
        response = json.dumps({"stop": resp.stop_reason, "text": text, "calls": parsed}, ensure_ascii=False, default=str)
        return response, actions or ["WAIT"]
