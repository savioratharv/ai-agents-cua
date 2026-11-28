"""G4 router: Holo-3.1-9B takes every action; Opus 5.5 is asked for help only occasionally.

Arms (`ARMS`):
  base    - Holo alone, through this wrapper with every escalation off (the paired baseline).
  verify  - Opus checks every `answer` / `infeasible` claim; a rejection goes back to Holo as that call's
            tool result and the episode continues (at most MAX_REJECTIONS per episode, then claims stand).
  plan    - Opus writes a short plan from the task and the step-0 screenshot; it is appended to Holo's task
            message. No other Opus calls.
  stall   - verify, plus advice when a stall signal fires (signals chosen from G2's logs, scripts/signals.py):
            the same action 3 times in a row, a screen nearly unchanged for 3 steps, or reaching step 15.
            At most MAX_ADVICE advice calls per 30 steps of budget, at least COOLDOWN steps apart; the
            step trigger fires at half the budget (STALL_STEP at 30).
  plan_stall - plan, plus stall advice (no verifier: it did not help in G4). The advisor also sees the plan.
  random  - verify, plus advice at random steps with probability `p_random` per step, same cooldown and cap:
            the control for `stall`. Set p_random from stall's measured rate.

Advice reaches Holo as text in an <advisor> block with its next observation. Opus sees the task, Holo's
recent actions (tool names and arguments, including its element descriptions) and the current screenshot,
and never acts. Opus calls are text-only (no tools), effort medium, via the CMU AI Gateway.
"""

from __future__ import annotations

import base64
import io
import json
import random
import re
import time
import threading
from pathlib import Path

import anthropic
import numpy as np
from PIL import Image

from harness.holo_agent import TOOLS as HOLO_TOOLS
from harness.llm import CallLog, ModelUnavailable
from harness.local_plan import LOCAL_PLAN_GUIDE
from harness.repair_coordinates import pixel_tools, to_holo_coordinates
from harness.opus_agent import MODEL, PRICE, SCALED, SPEND, _spend_lock

ARMS = ("base", "verify", "plan", "stall", "random", "plan_stall", "checkpoint", "checkpoint_takeover", "holo_checkpoint", "rubric_repair", "holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect", "contract_control", "contract_evidence", "paired_stall", "paired_check", "transition_guard", "scoped_guard", "simple_probe", "simple_probe_vote", "simple_probe_combo", "simple_probe_focus", "anirudh_control", "anirudh_checkpoint", "anirudh_checkpoint_context", "vote_control", "vote_contingency", "vote_recovery", "vote_recovery_cache", "vote_recovery_guard", "vote_workflow_guard", "vote_stall_control")
MAX_REJECTIONS, MAX_ADVICE, COOLDOWN = 2, 3, 4
STALL_STEP, REPEAT_N, STILL_N, STILL_FRAC = 15, 3, 3, 0.002

CONTEXT = ("A smaller model is operating an Ubuntu 22.04 desktop (GNOME) to complete a task. It sees screenshots and "
           "acts with clicks, typing, hotkeys and scrolling, with at most {max_steps} steps. You are its advisor: you only see "
           "what is shown here and you cannot act. The screenshot is the current screen, scaled to 1280x720.")

VERIFY_PROMPT = CONTEXT + """

The model has just claimed {claim}. Check the claim against the task and the current screen.
- ACCEPT if the screen shows the task is done (or, for an impossible-claim, the task really cannot be done here), or if you cannot tell.
- REJECT only if you can see that it is not done, or that it is in fact possible.

Reply in exactly this form:
VERDICT: ACCEPT or REJECT
REASON: one or two sentences; if REJECT, say what is missing and what to do next. Describe UI elements in words, never coordinates."""

ADVICE_PROMPT = CONTEXT + """

The model may be stuck ({why}). Look at the screen and its recent actions and tell it what to do next.
Reply with at most four short sentences of concrete instructions. Describe UI elements in words (labels, menus, positions such as "top-right"), never coordinates. If the task is impossible here, say so and tell it to call `infeasible`."""

PLAN_PROMPT = CONTEXT + """

Before it starts, write a short plan for this task: at most 8 numbered steps, naming the apps, menus, dialogs and keyboard shortcuts to use. Describe UI elements in words, never coordinates. If the task looks impossible in this environment, say so and tell it to call `infeasible`."""


CHECKPOINT_PLAN_PROMPT = PLAN_PROMPT + """
For each numbered step include an observable checkpoint: what should visibly appear on screen after
that step. Distinguish observations from assumptions. Do not assume that clicking or typing succeeded.
Only include checkpoints that can be checked using screenshots; mark hidden state as unobservable."""

RUBRIC_PLAN_PROMPT = CONTEXT + """
Write a compact verification rubric for the smaller model, at most 6 checkpoints.
Use only the task and screenshot, never invent expected numbers, contents or UI labels.
Each checkpoint must name one task requirement, a concrete pass condition, a visible
contradiction, and the cheapest UI inspection that reveals the difference. A clicked
button, attempted action, matching appearance or confidence is not proof of hidden state.
For hidden state (e.g. a live reference versus plain text), specify a UI inspection;
if no inspection is available, explicitly say UNOBSERVABLE, never invent a test.
Include a short execution instruction. Cover every task requirement, including saving
when requested. Reuse the task's exact requested values; do not estimate derived values.
Return ONLY JSON with this structure (1-6 entries, IDs C1, C2, ...):
{{"checkpoints":[{{"id":"C1","requirement":"...","action":"...",
"pass":"...","fail":"...","inspect":"..."}}]}}
Keep the whole rubric under 700 words. These are observations to check, not guaranteed facts.
"""


def parse_rubric(text: str) -> dict:
    rubric = parse_json_decision(text, ("checkpoints",))
    if not isinstance(rubric, dict):
        raise ValueError("Expected a rubric object")
    items = rubric.get("checkpoints")
    if not isinstance(items, list) or not 1 <= len(items) <= 6:
        raise ValueError("Expected 1-6 rubric checkpoints")
    for index, item in enumerate(items, 1):
        if (not isinstance(item, dict) or item.get("id") != f"C{index}" or
                not all(isinstance(item.get(k), str) and item[k].strip()
                        for k in ("requirement", "action", "pass", "fail", "inspect"))):
            raise ValueError("Malformed rubric checkpoint")
    return {item["id"]: item for item in items}


CHECKPOINT_PROMPT = CONTEXT + """
Compare the current screenshot and recent actions with the plan's observable checkpoints.
Do not trust the smaller model's confidence or treat an attempted action as proof of success.
Assess whether it is making progress toward the next checkpoint. Lack of visible evidence alone is
UNKNOWN, not a failure. OFF_TRACK requires visible evidence of a wrong state or repeated failed progress.
Reply exactly:
STATUS: ON_TRACK, OFF_TRACK, or UNKNOWN
EVIDENCE: one sentence naming visible evidence and the relevant checkpoint
ADVICE: only if OFF_TRACK, at most four short sentences of concrete next actions, without coordinates.
Do not claim to know hidden application state."""
REPAIR_PROMPT = """You temporarily control an Ubuntu desktop to repair a visibly off-track task.
Choose exactly ONE next action using the supplied tool schema. Coordinates are normalized integers
0..1000 relative to the screenshot (not pixels). Use only the screenshot, task, plan and action history.
Do not treat attempted actions as successful. Do not finish the task or provide arbitrary code.
If the visible problem is repaired and the smaller model can continue, return
{"handoff": true, "state": "visible evidence and next unfinished plan step"}.
Otherwise return exactly one JSON object {"name": "tool name", "args": {"tool arguments"}}.
No markdown. Available tools:
""" + json.dumps([t for t in HOLO_TOOLS if t["function"]["name"] not in ("answer", "infeasible")])
PIXEL_REPAIR_PROMPT = """You temporarily control an Ubuntu desktop to repair a visibly off-track task.
Choose exactly ONE next action using the supplied tool schema. Output coordinates in screenshot
PIXELS: x=0..1279, y=0..719, on the supplied 1280x720 image. Do not normalize output coordinates.
Use only the screenshot, task, plan and action history. Do not treat attempted actions as successful.
Do not finish the task or provide arbitrary code.
If the visible problem is repaired and the smaller model can continue, return
{"handoff": true, "state": "visible evidence and next unfinished plan step"}.
Otherwise return exactly one JSON object {"name": "tool name", "args": {"tool arguments"}}.
No markdown. Available tools:
""" + json.dumps(pixel_tools())
_PLAN_LOCK = threading.Lock()


def parse_json_decision(text: str, keys: tuple[str, ...]) -> dict:
    """Extract one structured decision; reject ambiguity and never execute surrounding prose."""
    decoder = json.JSONDecoder()
    decisions = []
    pos = 0
    while pos < len(text):
        start = text.find("{", pos)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(text[start:])
        except ValueError:
            pos = start + 1
            continue
        pos = start + end
        if isinstance(value, dict) and any(key in value for key in keys):
            decisions.append(value)
    if len(decisions) != 1:
        raise ValueError("Expected exactly one repair decision")
    return decisions[0]


def parse_repair(text: str) -> dict:
    return parse_json_decision(text, ("name", "handoff"))


def parse_checkpoint(text: str) -> tuple[str, str]:
    status = re.search(r"^STATUS:\s*(ON_TRACK|OFF_TRACK|UNKNOWN)\s*$", text, re.M | re.I)
    advice = re.search(r"^ADVICE:\s*(.+)", text, re.M | re.S | re.I)
    return (status.group(1).upper() if status else "UNKNOWN",
            advice.group(1).strip()[:1200] if advice else "")


def _png_block(png: bytes) -> dict:
    img = Image.open(io.BytesIO(png)).convert("RGB").resize(SCALED, Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                        "data": base64.b64encode(buf.getvalue()).decode()}}


def _small(png: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(png)).convert("L").resize((96, 54)), dtype=np.float32)


class Advisor:
    """Text-only Opus calls with retries; spend is added to the run-wide SPEND counter."""

    def __init__(self, client: anthropic.Anthropic, log: CallLog, effort: str = "medium", retries: int = 6):
        self.client, self.log, self.effort, self.retries = client, log, effort, retries

    def ask(self, system: str, text: str, png: bytes) -> tuple[str, float]:
        kwargs = dict(model=MODEL, max_tokens=8000, system=system,
                      messages=[{"role": "user", "content": [{"type": "text", "text": text}, _png_block(png)]}],
                      output_config={"effort": self.effort})
        last = None
        for attempt in range(self.retries + 1):
            t0 = time.time()
            try:
                resp = self.client.messages.create(**kwargs)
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
                self.log.calls.append({"who": "opus", "latency_s": round(time.time() - t0, 3),
                                       "prompt_tokens": u.input_tokens, "completion_tokens": u.output_tokens,
                                       "cached_tokens": read, "cache_write_tokens": write, "cost_usd": round(cost, 5),
                                       "finish_reason": resp.stop_reason, "attempt": attempt})
                return "".join(b.text for b in resp.content if b.type == "text").strip(), cost
            time.sleep(min(5 * 2 ** attempt, 60) * (0.5 + random.random()))
        raise ModelUnavailable(f"opus advisor call failed after {self.retries + 1} attempts: {last}")


def parse_verdict(text: str) -> tuple[bool, str]:
    """(accept, reason). Anything unparseable counts as ACCEPT, so a bad reply never blocks a finish."""
    m = re.search(r"VERDICT:\s*(ACCEPT|REJECT)", text, re.I)
    reason = re.search(r"REASON:\s*(.+)", text, re.I | re.S)
    reason_text = (reason.group(1).strip() if reason else text.strip())[:600]
    return (not (m and m.group(1).upper() == "REJECT")), reason_text


class Router:
    def __init__(self, holo, advisor: Advisor | None, arm: str, seed: int = 0, p_random: float = 0.0,
                 max_steps: int = 30, shared_plan_dir: str | None = None):
        assert arm in ARMS, arm
        self.holo, self.advisor, self.arm, self.p_random = holo, advisor, arm, p_random
        self.rng = random.Random(seed)
        self.shared_plan_dir, self.plan_seed = shared_plan_dir, seed
        self.max_steps = max_steps
        self.max_advice = MAX_ADVICE * max(1, max_steps // 30)
        self.stall_step = STALL_STEP * max_steps // 30
        self.verify = arm in ("verify", "stall", "random")
        self.reset()

    # The runner reads these like any agent's.
    @property
    def parse_failures(self) -> int:
        return self.holo.parse_failures

    def reset(self, *args, **kwargs) -> None:
        self.holo.reset(*args, **kwargs)
        self.holo.check_progress = self.arm in ("holo_checkpoint", "rubric_repair", "holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect")
        self.rubric = {}
        self.checkpoint_evidence = {}
        self.repair_calls = 0
        self.recovery_verified = False
        self.uncertain_run = 0
        self.inspection_pending = None
        self.step = 0
        self.history: list[str] = []
        self.prev_small = None
        self.still_run = 0
        self.last_advice_step = -10 ** 6
        self.plan = ""
        self.repair_left = 0
        self.repair_reason = ""
        self.handback_pending = False
        self.stats = {"opus_calls": 0, "opus_usd": 0.0, "screens_sent": 0, "advice": 0, "verifies": 0,
                      "rejections": 0, "plan": 0, "checkpoint_checks": 0, "checkpoint_unknown": 0, "takeovers": 0, "repair_actions": 0, "handoffs": 0, "repair_invalid": 0, "holo_checks": 0, "holo_missing": 0, "holo_not_met": 0, "holo_uncertain": 0, "triggers": []}

    def _recent(self, n: int = 8) -> str:
        return "\n".join(self.history[-n:]) or "(no actions yet)"

    def _opus(self, kind: str, system: str, text: str, png: bytes) -> str:
        reply, cost = self.advisor.ask(system, text, png)
        self.stats["opus_calls"] += 1
        self.stats["opus_usd"] = round(self.stats["opus_usd"] + cost, 5)
        self.stats["screens_sent"] += 1
        self.events.append({"opus": kind, "reply": reply[:1500], "usd": round(cost, 5)})
        return reply

    def _stall_signal(self, png: bytes) -> str | None:
        cur = _small(png)
        if self.prev_small is not None:
            changed = float(np.mean(np.abs(cur - self.prev_small) > 8))
            self.still_run = self.still_run + 1 if changed < STILL_FRAC else 0
        self.prev_small = cur
        acts = [h.split(": ", 1)[1] for h in self.history[-REPEAT_N:]]
        if len(acts) == REPEAT_N and len(set(acts)) == 1 and not acts[0].startswith("wait"):
            return f"it repeated the same action {REPEAT_N} times"
        if self.still_run >= STILL_N:
            return f"the screen has barely changed for {STILL_N} steps"
        if self.step == self.stall_step:
            return f"it has used {self.stall_step} of its {self.max_steps} steps without finishing"
        return None

    def _defer_for_inspection(self, kind: str, reason: str, checkpoint: str = "") -> bool:
        """One ordinary Holo action before buying repair for the same unresolved event.

        These are model reports, not a deterministic UI verifier. Missing metadata
        never provides the second observation needed to escalate.
        """
        if self.arm not in ("holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect"):
            return False
        key = (kind, checkpoint)
        # A report in the same turn must not erase a pending independent stall.
        if (kind == "report" and self.inspection_pending and
                self.inspection_pending["key"][0] == "stall"):
            return True
        if self.inspection_pending and self.inspection_pending["key"] == key:
            self.inspection_pending = None
            return False
        self.inspection_pending = {"key": key, "reason": reason}
        self.stats["local_inspections"] = self.stats.get("local_inspections", 0) + 1
        self.holo.note = ("Before requesting expensive repair, use your next ordinary action to inspect "
                          "or make one local correction for this issue: " + reason +
                          " Then report the observed result for the same checkpoint. Do not claim MET "
                          "from an attempted action. Prefer a visible field, selection, error or dialog state.")
        self.events.append({"local_inspection": kind, "checkpoint": checkpoint, "step": self.step})
        return True

    def _start_local_repair(self, reason: str):
        if self.arm == "holo_inspect" and (self.repair_calls >= 5 or self.max_steps - self.step < 3):
            self.events.append({"repair_skipped": "insufficient budget for action, assessment and continuation"})
            return False
        self.inspection_pending = None
        self.stats["takeovers"] += 1
        self.stats["triggers"].append({"step": self.step, "why": reason})
        self.repair_left = min(6 - self.repair_calls if self.arm in ("rubric_repair", "holo_inspect") else 3,
                               self.max_steps - self.step - (1 if self.arm == "holo_inspect" else 0))
        self.repair_reason = reason
        self.recovery_verified = False
        if self.arm == "rubric_repair":
            self.checkpoint_evidence.clear()
        self.handback_pending = True
        self.uncertain_run = 0
        self.holo.note = "Repair trigger (not proof of failure): " + reason
        return True

    def _repair(self, instruction: str, obs: dict):
        prompt = PIXEL_REPAIR_PROMPT if self.arm == "holo_pixel_repair" else REPAIR_PROMPT
        if self.arm in ("holo_checkpoint", "rubric_repair", "holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect"):
            prompt += ("\nThe trigger is an UNVERIFIED Holo report or cheap stall signal. Diagnose it from "
                       "the current screenshot and choose the first repair action in this same response. "
                       "If no repair is warranted, hand back. All recent action coordinates are normalized "
                       "0..1000 in both axes, not 1280x720 pixels.")
        if self.arm in ("holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect"):
            self.repair_calls += 1
            self.stats["repair_calls"] = self.repair_calls
        if self.arm == "holo_inspect":
            prompt += ("\nRepair one local problem through a stable UI state from which Holo can continue. "
                       "Do not hand back merely after entering a value: apply it and inspect its effect. "
                       "Handback must include handoff=true, status=RECOVERED or UNRESOLVED, state, "
                       "evidence and next_step. Describe visible evidence, not confidence. "
                       "RECOVERED concerns this local problem, not completion of the entire task. "
                       "The final permitted call must assess the current state and hand back, not act.")
            if self.repair_left == 1:
                prompt += "\nTHIS IS YOUR LAST CALL: return the handback assessment only."
        if self.arm == "rubric_repair":
            self.repair_calls += 1
            self.stats["repair_calls"] = self.repair_calls
            prompt += ("\nRecover to a stable, visibly verified state, not merely a completed click. "
                       "Continue until the failed rubric condition is satisfied or the trigger is disproved. "
                       "Handback JSON must include handoff=true, status=RECOVERED or UNRESOLVED, "
                       "checkpoint (a rubric ID), evidence (visible observation), next_step and state. "
                       "RECOVERED means the LOCAL problem is resolved, not the whole task. "
                       "Do not excuse a task requirement as cosmetic. UNRESOLVED must explain the blocker. "
                       "Your last permitted call must return a handback assessment, not another action.")
            if self.repair_left == 1:
                prompt += "\nTHIS IS YOUR LAST CALL: assess the current screen and hand back."
        reply = self._opus("repair", prompt,
                           f"Task: {instruction}\nPlan: {self.plan}\n"
                           f"Failure evidence: {self.repair_reason}\n"
                           f"Recent actions (attempts, not proof of success):\n{self._recent(8 if self.arm == "holo_inspect" else 20)}\n"
                           f"Repair actions remaining: {self.repair_left}", obs["screenshot"])
        try:
            choice = parse_repair(reply) if self.arm in ("holo_checkpoint", "rubric_repair", "holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect") else json.loads(reply)
            if choice.get("handoff") is True:
                if self.arm == "holo_inspect":
                    if (choice.get("status") not in ("RECOVERED", "UNRESOLVED") or
                            not all(isinstance(choice.get(k), str) and choice[k].strip()
                                    for k in ("state", "evidence", "next_step"))):
                        raise ValueError("Handback needs observed state, evidence and next step")
                    self.recovery_verified = choice["status"] == "RECOVERED"
                    self.events.append({"recovery_assessment": choice})
                    choice["state"] = json.dumps(choice)
                if self.arm == "rubric_repair":
                    if (choice.get("status") not in ("RECOVERED", "UNRESOLVED") or
                            choice.get("checkpoint") not in self.rubric or
                            not all(isinstance(choice.get(k), str) and choice[k].strip()
                                    for k in ("evidence", "next_step", "state"))):
                        raise ValueError("Handback needs evidence and a next step")
                    self.recovery_verified = choice["status"] == "RECOVERED"
                    self.stats["recovery_verified"] = self.stats.get("recovery_verified", 0) + self.recovery_verified
                    self.events.append({"recovery_assessment": choice})
                    choice["state"] = json.dumps(choice)
                self.repair_left = 0
                self.holo.note = "Recovery observation (verify against current screen): " + str(choice.get("state", ""))[:1000]
                return None
            if self.arm in ("rubric_repair", "holo_inspect") and self.repair_left == 1:
                raise ValueError("Final repair call is reserved for observed handback")
            name, args = choice["name"], choice["args"]
            if not isinstance(args, dict):
                raise ValueError("Repair arguments must be an object")
            if self.arm == "holo_pixel_repair":
                pixel_args = args
                args = to_holo_coordinates(name, args)
                self.events.append({"coordinate_adapter": "pixels_to_holo", "pixel_args": pixel_args,
                                    "normalized_args": args})
            action = self.holo.record_external_action(instruction, obs, name, args)
        except (ValueError, KeyError, TypeError, AttributeError):
            self.stats["repair_invalid"] += 1
            self.events.append({"repair_invalid": True, "step": self.step})
            self.repair_left = 0
            return None
        self.repair_left -= 1
        self.step += 1
        self.stats["repair_actions"] += 1
        self.history.append(f"step {self.step}: {name}({json.dumps(args, ensure_ascii=False)})")
        self.events.append({"actor": "opus", "step": self.step, "name": name, "args": args})
        return json.dumps({"calls": [{"name": name, "args": args}], "router": self.events}), [action]

    def predict(self, instruction: str, obs: dict) -> tuple[str, list[str]]:
        self.events: list[dict] = []
        png = obs["screenshot"]
        task_text = f"Task: {instruction}"

        if self.arm == "holo_local_plan" and self.step == 0:
            self.plan = LOCAL_PLAN_GUIDE
            self.holo.task_suffix = "\n\nLocal planning guidance (not an Opus plan):\n" + self.plan
            self.stats["local_plan"] = 1
            self.events.append({"local_plan": "scaffold-v1", "opus_plan_calls": 0})

        if self.arm in ("plan", "plan_stall", "checkpoint", "checkpoint_takeover", "holo_checkpoint", "rubric_repair", "holo_guarded", "holo_probe", "holo_pixel_repair", "holo_inspect") and self.step == 0:
            prompt = (RUBRIC_PLAN_PROMPT if self.arm == "rubric_repair" else
                      CHECKPOINT_PLAN_PROMPT if self.shared_plan_dir else PLAN_PROMPT)
            # Same initial plan for paired arms, generated only once. Cache is scoped to this run.
            with _PLAN_LOCK:
                cache = Path(self.shared_plan_dir) / f"{self.plan_seed}-{self.max_steps}{'-rubric-v1' if self.arm == 'rubric_repair' else ''}.json" if self.shared_plan_dir else None
                if cache and cache.exists():
                    saved = json.loads(cache.read_text())
                    if saved["instruction"] != instruction:
                        raise ValueError("Shared plan seed collision")
                    self.plan = saved["plan"]
                    self.stats["shared_plan_reused"] = 1
                    self.stats["shared_plan_usd"] = saved["usd"]
                else:
                    self.plan = self._opus("plan", prompt.format(max_steps=self.max_steps), task_text, png)
                    if self.arm == "rubric_repair":
                        parse_rubric(self.plan)  # reject malformed plans without a paid retry
                    if cache:
                        cache.parent.mkdir(parents=True, exist_ok=True)
                        cache.write_text(json.dumps({"instruction": instruction, "plan": self.plan,
                                                    "usd": self.stats["opus_usd"]}))
                        self.stats["shared_plan_usd"] = self.stats["opus_usd"]
                    self.stats["plan"] += 1
            self.holo.task_suffix = f"\n\nA more capable assistant suggests this plan:\n{self.plan}"

            if self.arm == "rubric_repair":
                self.rubric = parse_rubric(self.plan)
                self.holo.task_suffix += (
                    "\nUse exact checkpoint IDs in progress.checkpoint. Compare the observed value "
                    "with the rubric pass/fail condition; cite the actual text/value/control state. "
                    "If hidden, perform its inspect step; UNOBSERVABLE is UNCERTAIN, never MET. "
                    "Report MET only from the current screenshot BEFORE acting. Reinspect conditions "
                    "after edits that could invalidate them. Before answer, inspect every requirement; "
                    "a report of intended actions is not evidence. Missing reports require correction "
                    "in your next ordinary action call, not a request for Opus.")

        local_monitor = self.arm in ("holo_checkpoint", "rubric_repair", "holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect")
        if local_monitor and self.step > 0:
            signal = self._stall_signal(png)
            # No elapsed-step-only escalation: use actual repetition or still-screen evidence.
            if signal and signal.startswith("it has used"):
                signal = None
            if (signal and not self.repair_left and not self.handback_pending
                    and self.stats["takeovers"] < 2 and (self.arm != "rubric_repair" or self.repair_calls < 6)
                    and self.step - self.last_advice_step >= COOLDOWN):
                reason = "Unverified stall signal: " + signal
                if not self._defer_for_inspection("stall", reason, signal):
                    self._start_local_repair(reason)
            elif (self.arm in ("holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect") and not signal and self.inspection_pending
                  and self.inspection_pending["key"][0] == "stall"):
                self.inspection_pending = None

        takeover = self.arm == "checkpoint_takeover"
        why = self._stall_signal(png) if takeover and self.step > 0 else None
        check_due = self.step > 0 and (self.step % 10 == 0 or (takeover and why))
        if (self.arm in ("checkpoint", "checkpoint_takeover") and not self.repair_left
                and not self.handback_pending and check_due
                and self.step - self.last_advice_step >= COOLDOWN
                and self.stats["checkpoint_checks"] < self.max_advice):
            reply = self._opus("checkpoint", CHECKPOINT_PROMPT.format(max_steps=self.max_steps),
                               f"{task_text}\n\nPlan and checkpoints:\n{self.plan}\n\nRecent actions:\n{self._recent()}", png)
            self.last_advice_step = self.step
            self.stats["checkpoint_checks"] += 1
            status, advice = parse_checkpoint(reply)
            self.stats["checkpoint_unknown"] += status == "UNKNOWN"
            self.events.append({"checkpoint_status": status, "step": self.step})
            if status == "OFF_TRACK":
                self.stats["triggers"].append({"step": self.step, "why": "checkpoint visibly off track"})
                if takeover and self.stats["takeovers"] < 2:
                    self.stats["takeovers"] += 1
                    self.repair_left = min(3, self.max_steps - self.step)
                    self.repair_reason = reply
                    self.handback_pending = True
                elif advice:
                    self.holo.note = advice
                    self.stats["advice"] += 1

        if self.repair_left:
            result = self._repair(instruction, obs)
            if result is not None:
                return result
        if self.handback_pending:
            self.handback_pending = False
            self.stats["handoffs"] += 1
            self.last_advice_step = self.step
            self.holo.note += ("\nContinue the original task and plan from the current screenshot. "
                               "The preceding actions are part of this same trajectory. "
                               "Check their visible effects; do not repeat completed work. "
                               "The repair action allowance has ended; this does not prove the problem is fixed.")
            if self.arm in ("rubric_repair", "holo_inspect"):
                self.holo.note += ("\nRecovery assessment: " +
                                   (("Opus reports local recovery; check the current visible condition." if self.arm == "holo_inspect"
                                     else "Opus reports local recovery; verify against the rubric.")
                                    if self.recovery_verified else
                                    "UNRESOLVED: no verified recovery. Inspect the failed condition before proceeding."))
            self.events.append({"handoff": "holo", "step": self.step})

        if self.arm in ("stall", "random", "plan_stall") and self.step > 0:
            why = self._stall_signal(png) if self.arm != "random" else (
                "a scheduled check-in" if self.rng.random() < self.p_random else None)
            if (why and self.stats["advice"] < self.max_advice and self.step - self.last_advice_step >= COOLDOWN):
                advice = self._opus("advice", ADVICE_PROMPT.format(why=why, max_steps=self.max_steps),
                                    f"{task_text}\n\n" + (f"The plan it was given:\n{self.plan}\n\n" if self.plan else "")
                                    + f"Its recent actions:\n{self._recent()}", png)
                self.stats["advice"] += 1
                self.stats["triggers"].append({"step": self.step, "why": why})
                self.last_advice_step = self.step
                self.holo.note = advice
        elif self.arm == "stall":
            self._stall_signal(png)

        self.step += 1
        response, actions = self.holo.predict(instruction, obs)
        if self.arm == "holo_local_plan" and self.step == 1:
            # Explicit assistant text is retained by Holo and supplied to repair.
            # Never substitute hidden reasoning for an observable plan.
            local_text = json.loads(response).get("content", "").strip()
            self.stats["local_plan_emitted"] = bool(local_text)
            if local_text:
                self.plan += "\n\nHolo initial plan (unverified):\n" + local_text[:2000]
        if local_monitor:
            progress = self.holo.last_progress
            self.stats["holo_checks"] += 1
            self.stats["holo_missing"] += progress is None
            status = progress["status"] if progress else "UNCERTAIN"
            if self.arm in ("holo_guarded", "holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect") and progress is None:
                status = "MISSING"
                self.holo.note = "Missing/invalid progress metadata. Include checkpoint, status and visible evidence in your next ordinary action; absence is not task failure."
            self.stats["holo_not_met"] += status == "NOT_MET"
            self.stats["holo_uncertain"] += status == "UNCERTAIN"
            valid_rubric_report = bool(progress and progress["checkpoint"] in self.rubric)
            if self.arm == "rubric_repair":
                if not valid_rubric_report:
                    status = "UNCERTAIN"
                    self.holo.note = "Missing/invalid rubric report. Use an exact checkpoint ID and visible evidence in your next ordinary action."
                else:
                    key = progress["checkpoint"]
                    self.checkpoint_evidence.pop(key, None)
                    if status == "MET":
                        self.checkpoint_evidence[key] = {"step": self.step, "evidence": progress["evidence"]}
                if "DONE" in actions and (len(actions) != 1 or not valid_rubric_report or
                                          set(self.checkpoint_evidence) != set(self.rubric)):
                    self.holo.discard_last_actions("Completion not established. Inspect and report missing rubric conditions: " +
                                                   ", ".join(sorted(set(self.rubric) - set(self.checkpoint_evidence))))
                    self.stats["completion_blocked"] = self.stats.get("completion_blocked", 0) + 1
                    self.events.append({"completion_blocked": True, "evidence": dict(self.checkpoint_evidence)})
                    self.holo.last_parsed = []  # discarded claims must not enter executed action history
                    actions = ["WAIT"]
            self.uncertain_run = (self.uncertain_run + 1 if status == "UNCERTAIN" and
                                  (self.arm != "rubric_repair" or valid_rubric_report) else 0)
            self.events.append({"holo_checkpoint": progress or {"status": status, "evidence": "missing or invalid report"},
                                "step": self.step})
            if (self.arm in ("holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect") and status in ("MET", "ON_TRACK") and
                    self.inspection_pending and self.inspection_pending["key"][0] == "report"):
                self.inspection_pending = None
            report_due = status == "NOT_MET" or self.uncertain_run >= 2
            if self.arm in ("holo_probe", "holo_pixel_repair", "holo_local_plan", "holo_inspect") and status == "UNCERTAIN":
                report_due = True  # first explicit uncertainty gets a cheap inspection
            if (self.stats["takeovers"] < 2 and (self.arm != "rubric_repair" or self.repair_calls < 6)
                    and self.step - 1 - self.last_advice_step >= COOLDOWN and report_due):
                reason = "Unverified Holo checkpoint report: " + json.dumps(progress or {"status": "UNCERTAIN", "evidence": "two missing or uncertain reports"})
                deferred = self._defer_for_inspection("report", reason, progress["checkpoint"] if progress else "")
                if deferred:
                    # Let the proposed local action run; only unsupported finish claims are discarded.
                    if any(a in ("DONE", "FAIL") for a in actions):
                        self.holo.discard_last_actions("Inspect the unresolved condition before finishing.")
                        self.holo.last_parsed = []
                        actions = ["WAIT"]
                elif self.arm != "holo_inspect" or (self.repair_calls < 5 and self.max_steps - (self.step - 1) >= 3):
                    self.holo.discard_last_actions("Repair controller is checking this state before any proposed action runs.")
                    self.step -= 1  # proposed action was not executed; repair uses this episode step
                    self._start_local_repair(reason)
                    repaired = self._repair(instruction, obs)
                    if repaired is not None:
                        return repaired
                    self.step += 1
                    return json.dumps({"router": self.events, "intercepted": True}), ["WAIT"]

        for c in getattr(self.holo, "last_parsed", []):
            args = {k: v for k, v in (c.get("args") or {}).items()}
            self.history.append(f"step {self.step}: {c.get('name')}({json.dumps(args, ensure_ascii=False)[:200]})"
                                if "args" in c else f"step {self.step}: invalid call {c.get('name')}")

        if (self.verify and actions and actions[-1] in ("DONE", "FAIL") and self.holo.finish_call
                and self.stats["rejections"] < MAX_REJECTIONS):
            _, name, args = self.holo.finish_call
            claim = (f"the task is done, with the report: {args.get('content', '')!r}" if name == "answer"
                     else f"the task is impossible, because: {args.get('reason', '')!r}")
            # The screen Holo judged from is the one it just saw; actions before the claim in this turn have
            # not run yet, so verify only when the claim is the turn's only action.
            if len(actions) > 1:
                self.stats["unverified_claims"] = self.stats.get("unverified_claims", 0) + 1
            else:
                reply = self._opus("verify", VERIFY_PROMPT.format(claim=claim, max_steps=self.max_steps),
                                   f"{task_text}\n\nIts recent actions:\n{self._recent()}", png)
                self.stats["verifies"] += 1
                accept, reason = parse_verdict(reply)
                if not accept:
                    self.stats["rejections"] += 1
                    self.holo.reject_finish(reason)
                    actions = ["WAIT"]
        out = json.loads(response) if response.startswith("{") else {"raw": response}
        out["router"] = self.events
        return json.dumps(out, ensure_ascii=False), actions
