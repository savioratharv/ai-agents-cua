"""Holo-3.1-9B as an OSWorld agent, following H Company's documented function-calling loop
(hub.hcompany.ai/models-api/build-an-agent): system prompt, the task as a plain user message, one
<observation> screenshot message per step, the step-0 screenshot plus the latest five kept (H recommends
the last 3; we match UI-Mate's window for parity; older ones become "[screenshot evicted]"), temperature 0.8, thinking on, past reasoning dropped
(only content and tool calls go back into the history), one role="tool" result per executed call.

H publishes only `click(element, x, y)` and `answer(content)`; the other tools follow the same style.
Coordinates are integers in [0, 1000], normalized to the screenshot, origin top-left.
`infeasible(reason)` maps to OSWorld's FAIL, `answer` to DONE.

predict(instruction, obs) -> (response_text, [pyautogui code | "WAIT" | "DONE" | "FAIL"]) matches
OSWorld's agent interface, so the same runner drives this agent and UI-Mate's.
"""

from __future__ import annotations

import base64
import copy
import json
import re
from typing import Any

from harness.llm import CallLog, chat, reasoning_of

SYSTEM_PROMPT = """You are a computer-use agent operating an Ubuntu 22.04 desktop (GNOME) to complete the user's task.

Each turn you receive the current screenshot. Call the tool for the single next action. Coordinates are integers from 0 to 1000, normalized to the screenshot, with the origin at the top left.

When the task is complete, call `answer` with a short report; if the task asks for information, include it there. If the task is impossible in this environment, call `infeasible` with the reason. Do not call `answer` until you have checked on screen that the task is actually done."""


def _xy_props(desc: str) -> dict:
    return {
        "element": {"type": "string", "description": f"Detailed description of the target UI element{desc}"},
        "x": {"type": "integer", "description": "X coordinate as integer in [0, 1000]"},
        "y": {"type": "integer", "description": "Y coordinate as integer in [0, 1000]"},
    }


def _tool(name: str, description: str, props: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props, "required": required}}}


TOOLS = [
    _tool("click", "Click at (x, y) coordinates", _xy_props(""), ["element", "x", "y"]),
    _tool("double_click", "Double-click at (x, y) coordinates", _xy_props(""), ["element", "x", "y"]),
    _tool("right_click", "Right-click at (x, y) coordinates", _xy_props(""), ["element", "x", "y"]),
    _tool("type", "Type text at the current keyboard focus",
          {"text": {"type": "string", "description": "The text to type"},
           "press_enter": {"type": "boolean", "description": "Press Enter after typing"}}, ["text"]),
    _tool("hotkey", "Press a key or key combination",
          {"keys": {"type": "array", "items": {"type": "string"},
                    "description": 'Keys pressed together, e.g. ["ctrl", "s"] or ["enter"]'}}, ["keys"]),
    _tool("scroll", "Scroll with the mouse over (x, y)",
          {**_xy_props(" to scroll over"),
           "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
           "amount": {"type": "integer", "description": "Number of wheel clicks, 1-20"}},
          ["element", "x", "y", "direction"]),
    _tool("drag", "Press the left mouse button at (x, y) and release it at (to_x, to_y)",
          {**_xy_props(" to drag from"),
           "to_x": {"type": "integer", "description": "Release X coordinate as integer in [0, 1000]"},
           "to_y": {"type": "integer", "description": "Release Y coordinate as integer in [0, 1000]"}},
          ["element", "x", "y", "to_x", "to_y"]),
    _tool("wait", "Wait for the screen to update", {"seconds": {"type": "integer", "description": "1-10"}}, []),
    _tool("answer", "Provide a final answer",
          {"content": {"type": "string", "description": "The answer content"}}, ["content"]),
    _tool("infeasible", "Declare the task impossible in this environment",
          {"reason": {"type": "string", "description": "Why the task cannot be done"}}, ["reason"]),
]

PROGRESS_PROMPT = """
With every action, report progress against the plan using the required progress object.
Name the current checkpoint and cite concise evidence visible in THIS screenshot, before your next action.
MET means the checkpoint is visibly satisfied. ON_TRACK means ordinary progress toward an unfinished
checkpoint, with no visible failure. NOT_MET means visible contradiction or failed action, not merely
that a future step is unfinished. UNCERTAIN means you cannot assess progress from visible evidence.
Never use your confidence or an attempted click as proof. Report NOT_MET when an action failed or
wrong UI state appeared, so the repair controller can help. Call exactly one action per turn.
"""
PROGRESS_TOOLS = copy.deepcopy(TOOLS)
for _t in PROGRESS_TOOLS:
    _p = _t["function"]["parameters"]
    _p["properties"]["progress"] = {
        "type": "object", "properties": {
            "status": {"type": "string", "enum": ["MET", "ON_TRACK", "NOT_MET", "UNCERTAIN"]},
            "checkpoint": {"type": "string", "description": "Current plan checkpoint"},
            "evidence": {"type": "string", "description": "Short visible evidence from the current screenshot"}},
        "required": ["status", "checkpoint", "evidence"]}
    _p["required"].append("progress")


KEY_ALIASES = {"control": "ctrl", "cmd": "ctrl", "command": "ctrl", "return": "enter", "escape": "esc",
               "super": "win", "meta": "win", "windows": "win", "option": "alt", "del": "delete",
               "pageup": "pgup", "pagedown": "pgdn", "arrowup": "up", "arrowdown": "down",
               "arrowleft": "left", "arrowright": "right", "spacebar": "space", " ": "space"}


def _key(k: str) -> str:
    k = str(k).strip().lower()
    return KEY_ALIASES.get(k, k)


class HoloAgent:
    def __init__(self, client, log: CallLog, model: str = "holo", screen_size=(1920, 1080),
                 temperature: float = 0.8, images_to_keep: int = 5, keep_first_image: bool = True,
                 tool_choice: str = "required", vote: int = 1):
        # H's documented setting. With "auto", G1 run 1 showed Holo often ending with a plain-text report
        # instead of calling `answer` (193 of 584 steps), looping until the step cap. A probe on saved
        # screenshots showed "required" leaves its reasoning and tool calls unchanged.
        self.client, self.log, self.model, self.tool_choice = client, log, model, tool_choice
        self.width, self.height = screen_size
        # Screenshot window matches UI-Mate's for parity: step-0 screenshot plus the latest five (6 in all).
        # H recommends at most the last 3; G1 uses the same window for both models instead.
        self.temperature, self.images_to_keep, self.keep_first_image = temperature, images_to_keep, keep_first_image
        if vote not in (1, 5):
            raise ValueError("vote must be 1 or 5")
        self.vote = vote
        self.candidate_policy = None
        self.seed = 0
        self.reset()

    def reset(self, *_args, **_kwargs) -> None:
        self.messages: list[dict] = []
        self.pending_tool_results: list[tuple[str, str]] = []
        self.turn = 0
        self.check_progress = False
        self.last_progress = None
        self.precondition_tools = None
        self.precondition_prompt = ""
        self.last_preconditions = None
        self.parse_failures = 0
        # Router hooks (unused when Holo runs alone): text added to the task message before step 1, a note
        # shown with the next observation, and the id/args of a finishing call the router may reject.
        self.task_suffix = ""
        self.note = ""
        self.finish_call: tuple[str, str, dict] | None = None

    # -- helpers -------------------------------------------------------------------------------
    def _px(self, x: Any, y: Any) -> tuple[int, int]:
        fx = min(max(float(x), 0.0), 1000.0) / 1000.0
        fy = min(max(float(y), 0.0), 1000.0) / 1000.0
        return min(round(fx * self.width), self.width - 1), min(round(fy * self.height), self.height - 1)

    def _trim_images(self) -> None:
        chunks = [c for m in self.messages if m["role"] == "user" and isinstance(m["content"], list)
                  for c in m["content"] if c.get("type") == "image_url"]
        pinned = id(chunks[0]) if self.keep_first_image and chunks else None
        seen = 0
        for msg in reversed(self.messages):
            if msg["role"] != "user" or not isinstance(msg["content"], list):
                continue
            for chunk in msg["content"]:
                if chunk.get("type") != "image_url" or id(chunk) == pinned:
                    continue
                seen += 1
                if seen > self.images_to_keep:
                    chunk["type"] = "text"
                    chunk["text"] = "[screenshot evicted]"
                    chunk.pop("image_url", None)

    @staticmethod
    def _fix_coords(args: dict) -> dict:
        """Repair the malformed coordinate forms Holo writes now and then (each would otherwise be a lost step,
        and Holo tends to copy the form from its own history): x=[210, 70]; x="85, 526" with y missing or junk;
        y=[613]; stray characters such as "526>" or "[313". Anything without numbers still fails parsing."""
        def nums(v):
            if isinstance(v, (int, float)):
                return [v]
            if isinstance(v, (list, tuple)):
                return [n for e in v for n in nums(e)]
            return [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", str(v))] if v is not None else []
        for kx, ky in (("x", "y"), ("to_x", "to_y")):
            if kx not in args:
                continue
            nx, ny = nums(args[kx]), nums(args.get(ky))
            if len(nx) == 2:  # the pair was written into x
                args = {**args, kx: nx[0], ky: nx[1]}
            elif len(nx) == 1 and ny:
                args = {**args, kx: nx[0], ky: ny[0]}
        return args

    def to_action(self, name: str, args: dict) -> str:
        args = self._fix_coords(args)
        if name in ("click", "double_click", "right_click"):
            x, y = self._px(args["x"], args["y"])
            fn = {"click": "click", "double_click": "doubleClick", "right_click": "rightClick"}[name]
            return f"import pyautogui; pyautogui.{fn}({x}, {y})"
        if name == "type":
            code = f"import pyautogui; pyautogui.write({str(args.get('text', ''))!r}, interval=0.02)"
            return code + ("; pyautogui.press('enter')" if args.get("press_enter") else "")
        if name == "hotkey":
            keys = args.get("keys") or []
            if isinstance(keys, str):
                keys = keys.replace("+", " ").split()
            keys = [_key(k) for k in keys if str(k).strip()]
            if not keys:
                raise ValueError("hotkey without keys")
            return f"import pyautogui; pyautogui.hotkey({', '.join(repr(k) for k in keys)})"
        if name == "scroll":
            x, y = self._px(args["x"], args["y"])
            amount = max(1, min(int(args.get("amount") or 5), 20))
            direction = str(args.get("direction", "down")).lower()
            call = {"up": f"scroll({amount})", "down": f"scroll({-amount})",
                    "left": f"hscroll({-amount})", "right": f"hscroll({amount})"}[direction]
            return f"import pyautogui; pyautogui.moveTo({x}, {y}); pyautogui.{call}"
        if name == "drag":
            x, y = self._px(args["x"], args["y"])
            tx, ty = self._px(args["to_x"], args["to_y"])
            return (f"import pyautogui; pyautogui.moveTo({x}, {y}); "
                    f"pyautogui.dragTo({tx}, {ty}, duration=0.5, button='left')")
        if name == "wait":
            return "WAIT"
        if name == "answer":
            return "DONE"
        if name == "infeasible":
            return "FAIL"
        raise ValueError(f"unknown tool {name}")

    def reject_finish(self, feedback: str) -> None:
        """The router rejected the last answer/infeasible call: report that as the call's tool result."""
        if self.finish_call:
            self.pending_tool_results.append((self.finish_call[0], f"rejected: {feedback}"))
            self.finish_call = None

    # -- OSWorld agent interface ---------------------------------------------------------------
    def observe(self, instruction: str, obs: dict) -> None:
        if not self.messages:
            self.messages = [{"role": "system", "content": SYSTEM_PROMPT + (PROGRESS_PROMPT if self.check_progress else "") + self.precondition_prompt},
                             {"role": "user", "content": instruction + self.task_suffix}]
        for call_id, result in self.pending_tool_results:
            self.messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
        self.pending_tool_results = []
        b64 = base64.b64encode(obs["screenshot"]).decode()
        note, self.note = self.note, ""
        self.messages.append({"role": "user", "content": [
            {"type": "text", "text": (f"<advisor>\n{note}\n</advisor>\n" if note else "") + "<observation>\n"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            {"type": "text", "text": "\n</observation>"},
        ]})
        self._trim_images()

    def record_external_action(self, instruction: str, obs: dict, name: str, args: dict) -> str:
        """Continue the same trajectory with a controller-selected action, without a Holo call.

        The runner executes the returned command. The next observation supplies its outcome;
        the tool result records dispatch, never claims that the intended UI change succeeded.
        """
        action = self.to_action(name, args)
        if action in ("DONE", "FAIL"):
            raise ValueError("Repair actions cannot finish the episode")
        self.observe(instruction, obs)
        self.turn += 1
        call_id = f"repair_{self.turn}"
        self.messages.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": call_id, "type": "function", "function": {
                "name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]})
        self.pending_tool_results.append((call_id, "Action dispatched; inspect the next screenshot for its outcome."))
        self.last_parsed = [{"name": name, "args": args}]
        return action

    def discard_last_actions(self, feedback: str) -> None:
        """A router intercepted this response before execution; close every proposed tool call honestly."""
        calls = self.messages[-1].get("tool_calls") or []
        self.pending_tool_results = [(c["id"], "NOT EXECUTED: " + feedback) for c in calls]
        self.finish_call = None

    def predict(self, instruction: str, obs: dict) -> tuple[str, list[str]]:
        self.last_progress = None
        self.last_progress_raw = None
        self.last_preconditions = None
        self.observe(instruction, obs)
        self.turn += 1
        self.finish_call = None
        request = dict(model=self.model, messages=self.messages,
                       tools=self.precondition_tools or (PROGRESS_TOOLS if self.check_progress else TOOLS),
                       tool_choice=self.tool_choice, temperature=self.temperature,
                       seed=self.seed * 1000 + self.turn)
        vote_metadata = None
        if self.candidate_policy is not None:
            from harness.candidate_generation import sample_candidates
            msg, vote_metadata = sample_candidates(self.client, self.log, request, **self.candidate_policy)
        else:
            resp = chat(self.client, self.log, **request, **({"n": self.vote} if self.vote > 1 else {}))
            pick, group = 0, 1
            if self.vote > 1:
                from harness.vote import parse_message, vote
                pick, group = vote([parse_message(c.message) for c in resp.choices])
                vote_metadata = {"pick": pick, "group": group, "n": len(resp.choices)}
            msg = resp.choices[pick].message
        calls = list(msg.tool_calls or [])
        self.messages.append({"role": "assistant", "content": msg.content or "",
                              "tool_calls": [{"id": c.id, "type": "function",
                                              "function": {"name": c.function.name,
                                                           "arguments": c.function.arguments}} for c in calls]
                              if calls else None})
        if not calls:
            self.messages[-1].pop("tool_calls")
        actions, parsed = [], []
        for call in calls:
            try:
                args = json.loads(call.function.arguments or "{}")
                if self.precondition_tools is not None:
                    self.last_preconditions = args.pop("preconditions", None)
                if self.check_progress:
                    progress = args.pop("progress", None)
                    self.last_progress_raw = progress
                    if (isinstance(progress, dict) and progress.get("status") in
                            ("MET", "ON_TRACK", "NOT_MET", "UNCERTAIN") and
                            all(isinstance(progress.get(k), str) and progress[k].strip() for k in ("checkpoint", "evidence"))):
                        self.last_progress = {k: progress[k][:600] for k in ("status", "checkpoint", "evidence")}
                action = self.to_action(call.function.name, args)
            except (ValueError, KeyError, TypeError) as error:
                self.parse_failures += 1
                parsed.append({"name": call.function.name, "raw": call.function.arguments, "error": str(error)})
                self.pending_tool_results.append((call.id, f"error: {error}"))
                continue
            parsed.append({"name": call.function.name, "args": args})
            actions.append(action)
            if action in ("DONE", "FAIL"):
                self.finish_call = (call.id, call.function.name, args)
                break
            self.pending_tool_results.append((call.id, "ok"))
        if not calls:
            self.parse_failures += 1
        self.last_parsed = parsed
        response = json.dumps({"reasoning": reasoning_of(msg), "content": msg.content or "", "calls": parsed,
                               **({"preconditions": self.last_preconditions} if self.precondition_tools is not None else {}),
                               **({"raw_progress": self.last_progress_raw} if self.check_progress else {}),
                               **({"vote": vote_metadata} if vote_metadata is not None else {})},
                              ensure_ascii=False)
        return response, actions or ["WAIT"]
