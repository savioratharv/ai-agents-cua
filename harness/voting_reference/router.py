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
  plan_stall_gate - plan_stall, plus a done gate: when Holo claims done, a cheap decision model
            (harness/decider.py, Gemini Decision 1) scores the screen. Below its threshold, Opus takes over
            and acts (the Opus-alone agent, fresh, told another agent's claim is doubted) for at most
            TAKEOVER_STEPS steps within the attempt's budget, and the attempt ends with Opus's finish or at that
            cap. Holo never gets control back: in G4, rejections sent back to Holo as text rarely recovered.
            `infeasible` claims are not gated (the offline pilot only scored done claims).
  plan_stall_check - plan_stall, plus every done claim goes to the Opus takeover, with no gate (the
            screenshot gate missed most false claims live, g4-gate60). Opus is told only that another agent
            says it has finished; it checks, finishes anything missing, and ends its report with
            RESULT: ALREADY_COMPLETE or RESULT: FIXED. A claim near the cap still gets TAKEOVER_MIN Opus
            steps, past max_steps if needed (the runner reads `extra_steps`).
  plan_stall_escalate - plan_stall until the stall signal fires a second time (its second advice call) by
            step ESCALATE_BY of 60 (two thirds of the budget). Then, instead of that advice, the Opus takeover gets
            the task for the rest of the budget (at most ESCALATE_STEPS), told the other agent seems stuck and given
            its plan and last actions; Holo never resumes. Done claims are not taken over (that is plan_stall_check).
            Before the handover it is plan_stall exactly, so a run pairs with plan_stall on the same seeds. Rule
            chosen from g4-dev60's logs: it fires on 13 of plan_stall's 29 failures (8 of its 10 capped attempts)
            and on 7 of its 85 passes.
  plan_stall_vote - plan_stall with Holo voting: each step samples several replies to the same prompt and keeps the
            one most others agree with (HoloAgent(vote=n), harness/vote.py; the runner's --vote-n, default 5). Opus
            calls are plan_stall's. An offline pilot (scripts/vote_pilot.py) found the vote changes no-effect clicks
            and false done claims clearly more often than good clicks and true claims.
  Any arm with a plan can take it from a cache instead of an Opus call (use_plan; the runner's --plan-cache), so
  two arms compared on the same tasks share one plan per task and plan sampling adds no noise between them.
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

import anthropic
import numpy as np
from PIL import Image

from harness.voting_reference.decider import history_line, recent_text
from harness.llm import CallLog, ModelUnavailable
from harness.voting_reference.opus_agent import MODEL, PRICE, SCALED, SPEND, _spend_lock

ARMS = ("base", "verify", "plan", "stall", "random", "plan_stall", "plan_stall_gate", "plan_stall_check",
        "plan_stall_escalate", "plan_stall_vote")
CLAIM_ARMS = ("plan_stall_gate", "plan_stall_check")  # a done claim can go to the Opus takeover
TAKEOVER_ARMS = CLAIM_ARMS + ("plan_stall_escalate",)  # every arm with an Opus takeover (needs make_opus)
PLAN_STALL_ARMS = ("plan_stall", "plan_stall_vote") + TAKEOVER_ARMS  # plan + stall advice
MAX_REJECTIONS, MAX_ADVICE, COOLDOWN = 2, 3, 4
STALL_STEP, REPEAT_N, STILL_N, STILL_FRAC = 15, 3, 3, 0.002
TAKEOVER_STEPS = 10
TAKEOVER_MIN = 5  # plan_stall_check only; the gate arm keeps its recorded rule (at most the steps left)
ESCALATE_AT, ESCALATE_BY, ESCALATE_STEPS = 2, 40, 30  # plan_stall_escalate: 2nd stall trigger, by step 40 of 60

CONTEXT = ("A smaller model is operating an Ubuntu 22.04 desktop (GNOME) to complete a task. It sees screenshots and "
           "acts with clicks, typing, hotkeys and scrolling, with at most {max_steps} steps. You are its advisor: you only see "
           "what is shown here and you cannot act. The screenshot is the current screen, scaled to 1280x720.")
# With the runner's --modifiers, Holo's click and drag can hold keys; the advisor is told so in every prompt.
MODIFIER_NOTE = " Its clicks and drags can hold Ctrl, Shift or Alt (for multi-select or range select)."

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

# --plan-style short: same plan, but asks for the route with the fewest actions. In the G4 follow-ups, 14 of
# the plan arm's failed attempts ran out of steps while on track, and Opus alone took shorter routes (whole
# blocks of cells typed at once, one-line terminal commands) where Holo clicked through menus.
PLAN_PROMPT_SHORT = CONTEXT + """

Before it starts, write a short plan for this task: at most 8 numbered steps, naming the apps, menus, dialogs and keyboard shortcuts to use.
Choose the route with the fewest actions: every action costs one of its steps, and clicks sometimes miss. Prefer keyboard shortcuts to menus, one `type` action that enters a whole block of text or cells (Tab moves to the next cell, a newline to the next row) to many separate ones, the Name Box to jump to or select a cell range, and a single terminal command (opened with Ctrl+Alt+T) when it does the job more simply than the app's menus. Use the app's own interface when the task depends on how the app saves or formats the result.
Describe UI elements in words, never coordinates. If the task looks impossible in this environment, say so and tell it to call `infeasible`."""
PLAN_STYLES = {"default": PLAN_PROMPT, "short": PLAN_PROMPT_SHORT}


TAKEOVER_TASK = """{instruction}

Note: another agent has been working on this task on this computer and says it has finished, but an automatic check of the screen doubts that. Its last actions were:
{recent}

Start from the current screen. Check whether the task is really complete, and if anything is missing or wrong, finish it. If the task is already complete, reply right away with a short report and no tool call."""

CHECK_TASK = """{instruction}

Note: another agent has been working on this task on this computer and says it has finished. Its last actions were:
{recent}

Before the task is accepted, check that it is really complete, starting from the current screen. Check the result itself, not just what is on screen: if the task creates or edits a file, make sure the saved file has the required content and format. If anything is missing or wrong, finish it. If the task turns out to be impossible here, call `infeasible`. If it is already complete, reply right away with a short report and no tool call.

End your final report with one line: "RESULT: ALREADY_COMPLETE" if you changed nothing, or "RESULT: FIXED" if you changed anything."""

# --check-style reopen: in g4-check60, 6 of 22 ALREADY_COMPLETE verdicts were wrong, mostly checks Opus did not
# carry out ("I didn't reopen the file to confirm"). This version requires the check before that verdict.
CHECK_TASK_REOPEN = """{instruction}

Note: another agent has been working on this task on this computer and says it has finished. Its last actions were:
{recent}

Before the task is accepted, check that it is really complete, starting from the current screen. Check the result itself, not how it looks on screen: if the task creates or edits a file, inspect the saved file (reopen it, or read it from a terminal) and confirm every required value, format and property; for a setting or preference, confirm where it is stored or reopen the place it is set. Do not accept the result on appearance alone. If anything is missing or wrong, finish it. If the task turns out to be impossible here, call `infeasible`.

End your final report with one line: "RESULT: ALREADY_COMPLETE" if you changed nothing, or "RESULT: FIXED" if you changed anything."""
CHECK_STYLES = {"default": CHECK_TASK, "reopen": CHECK_TASK_REOPEN}

# plan_stall_escalate's handover: the other agent has not claimed anything; it looks stuck.
ESCALATE_TASK = """{instruction}

Note: another agent has been working on this task on this computer and seems to be stuck ({why}). It was following this plan:
{plan}

Its last actions were:
{recent}

You now have control. Start from the current screen and complete the task; its earlier work may be partly done, partly wrong, or waiting in an open dialog. If the task turns out to be impossible here, call `infeasible`. When the task is complete, reply with a short report and no tool call."""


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
                 max_steps: int = 30, gate=None, make_opus=None, plan_style: str = "default",
                 check_style: str = "default"):
        """gate: harness.decider.DoneGate (or a stand-in); make_opus(max_steps) -> a fresh OpusAgent.
        plan_style / check_style pick PLAN_STYLES / CHECK_STYLES ("default" = the prompts every earlier run used)."""
        assert arm in ARMS, arm
        assert plan_style in PLAN_STYLES and check_style in CHECK_STYLES, (plan_style, check_style)
        assert (arm == "plan_stall_gate") == (gate is not None), "only the gate arm has a gate"
        assert (arm in TAKEOVER_ARMS) == (make_opus is not None), "takeover arms need make_opus"
        self.holo, self.advisor, self.arm, self.p_random = holo, advisor, arm, p_random
        self.gate, self.make_opus = gate, make_opus
        self.takeover_min = TAKEOVER_MIN if arm == "plan_stall_check" else 0
        self.escalate_by = ESCALATE_BY * max_steps // 60  # 40 at 60 steps
        self.cached_plan: str | None = None  # use_plan(): the step-0 plan, from a cache instead of an Opus call
        self.plan_prompt, self.check_task = PLAN_STYLES[plan_style], CHECK_STYLES[check_style]
        # Every advisor prompt starts with CONTEXT; with Holo's modifier tools it also says what they allow.
        self.context_note = MODIFIER_NOTE if getattr(holo, "modifiers", False) else ""
        self.rng = random.Random(seed)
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
        self.step = 0
        self.history: list[str] = []
        self.prev_small = None
        self.still_run = 0
        self.last_advice_step = -10 ** 6
        self.plan = ""
        self.first_png: bytes | None = None
        self.gate_history: list[str] = []  # Holo's calls in the format the gate was calibrated on
        self.takeover = None
        self.takeover_left = 0
        self.extra_steps = 0  # model calls past max_steps the runner allows (a late claim's takeover)
        self.stats = {"opus_calls": 0, "opus_usd": 0.0, "screens_sent": 0, "advice": 0, "verifies": 0,
                      "rejections": 0, "plan": 0, "triggers": []}
        if self.gate is not None:
            self.stats.update({"gate_p": None, "gate_thr": self.gate.threshold, "gate_usd": 0.0, "gate_error": None,
                               "gate_screens": 0})
        if self.make_opus is not None:
            self.stats.update({"takeover_step": None, "takeover_steps": 0, "takeover_usd": 0.0, "takeover_end": None})
        if self.arm == "plan_stall_check":
            self.stats.update({"takeover_verdict": None, "takeover_extra": 0})
        self.escalate_why = ""
        if self.arm == "plan_stall_escalate":
            self.stats.update({"escalate_step": None, "escalate_why": None})
        if getattr(self.holo, "vote", 1) > 1:
            self.stats.update({"vote_n": self.holo.vote, "vote_steps": 0, "vote_changed": 0, "vote_split": 0})

    def use_plan(self, plan: str) -> None:
        """Use this step-0 plan instead of asking Opus for one (the runner's --plan-cache). Kept across reset()."""
        self.cached_plan = plan

    def _recent(self, n: int = 8) -> str:
        return "\n".join(self.history[-n:]) or "(no actions yet)"

    def _system(self, prompt: str, **kw) -> str:
        """An advisor system prompt, formatted; with the modifier note after CONTEXT when Holo has those tools."""
        system = prompt.format(max_steps=self.max_steps, **kw)
        if self.context_note:
            head = CONTEXT.format(max_steps=self.max_steps)
            assert system.startswith(head)
            system = head + self.context_note + system[len(head):]
        return system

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

    def _takeover_step(self, instruction: str, obs: dict) -> tuple[dict, list[str]]:
        """One Opus step in control. Returns (Opus's parsed response, actions)."""
        if self.takeover_left <= 0:  # cap reached on the previous step: end the attempt
            return {"takeover": "cap"}, ["DONE"]
        text = instruction
        if not self.takeover.messages and self.arm == "plan_stall_escalate":
            text = ESCALATE_TASK.format(instruction=instruction, why=self.escalate_why,
                                        plan=self.plan or "(no plan)", recent=self._recent())
        elif not self.takeover.messages:
            text = (TAKEOVER_TASK if self.gate is not None else self.check_task).format(
                instruction=instruction, recent=self._recent())
        before = self.takeover.usd
        response, actions = self.takeover.predict(text, obs)
        cost = self.takeover.usd - before
        self.takeover_left -= 1
        self.stats["opus_calls"] += 1
        self.stats["opus_usd"] = round(self.stats["opus_usd"] + cost, 5)
        self.stats["screens_sent"] += 1
        self.stats["takeover_steps"] += 1
        self.stats["takeover_usd"] = round(self.stats["takeover_usd"] + cost, 5)
        if actions and actions[-1] in ("DONE", "FAIL"):
            self.stats["takeover_end"] = actions[-1]
        elif self.takeover_left <= 0:
            self.stats["takeover_end"] = "cap"
        out = json.loads(response) if response.startswith("{") else {"raw": response}
        if "takeover_verdict" in self.stats:
            m = re.findall(r"RESULT:\s*(ALREADY_COMPLETE|FIXED)", str(out.get("text") or ""), re.I)
            if m:
                self.stats["takeover_verdict"] = m[-1].upper()
        return out, actions

    def _gate(self, instruction: str, png: bytes, n_before: int) -> bool:
        """Check a done claim; True = hand over to Opus. Any gate error lets the claim stand."""
        res = self.gate.check(instruction, recent_text(self.gate_history[:n_before]), self.first_png, png)
        self.stats.update(gate_p=res["p"], gate_usd=round(self.stats["gate_usd"] + res["usd"], 6),
                          gate_error=res["error"], gate_screens=self.stats["gate_screens"] + 2)
        self.events.append({"gate": res["p"], "threshold": self.gate.threshold, "usd": res["usd"],
                            "latency_s": res["latency_s"], "error": res["error"]})
        return res["p"] is not None and res["p"] < self.gate.threshold

    def _escalate(self, instruction: str, obs: dict, why: str) -> tuple[str, list[str]]:
        """plan_stall_escalate: hand the task to Opus for the rest of the budget, in place of this step's advice."""
        n = min(ESCALATE_STEPS, self.max_steps - self.step)  # this step plus the ones the runner has left
        self.stats["triggers"].append({"step": self.step, "why": why, "escalate": True})
        self.step += 1
        self.escalate_why = why
        self.takeover, self.takeover_left = self.make_opus(n), n
        self.stats.update(takeover_step=self.step, escalate_step=self.step, escalate_why=why)
        out, actions = self._takeover_step(instruction, obs)
        return json.dumps({"takeover": out, "router": self.events}, ensure_ascii=False, default=str), actions

    def predict(self, instruction: str, obs: dict) -> tuple[str, list[str]]:
        self.events: list[dict] = []
        png = obs["screenshot"]
        task_text = f"Task: {instruction}"
        if self.first_png is None:
            self.first_png = png

        if self.takeover is not None:
            self.step += 1
            out, actions = self._takeover_step(instruction, obs)
            return json.dumps({"takeover": out, "router": self.events}, ensure_ascii=False, default=str), actions

        if self.arm in ("plan",) + PLAN_STALL_ARMS and self.step == 0:
            if self.cached_plan is not None:
                self.plan = self.cached_plan
                self.stats["plan_cached"] = 1
            else:
                self.plan = self._opus("plan", self._system(self.plan_prompt), task_text, png)
                self.stats["plan"] += 1
            self.holo.task_suffix = f"\n\nA more capable assistant suggests this plan:\n{self.plan}"

        if self.arm in ("stall", "random") + PLAN_STALL_ARMS and self.step > 0:
            why = self._stall_signal(png) if self.arm != "random" else (
                "a scheduled check-in" if self.rng.random() < self.p_random else None)
            if (why and self.stats["advice"] < self.max_advice and self.step - self.last_advice_step >= COOLDOWN):
                if (self.arm == "plan_stall_escalate" and self.stats["advice"] >= ESCALATE_AT - 1
                        and self.step <= self.escalate_by):
                    return self._escalate(instruction, obs, why)
                advice = self._opus("advice", self._system(ADVICE_PROMPT, why=why),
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
        if getattr(self.holo, "vote", 1) > 1 and self.holo.vote_log:
            v = self.holo.vote_log[-1]
            self.stats["vote_steps"] += 1
            self.stats["vote_changed"] += v["pick"] != 0  # another sample than the seed's own was kept
            self.stats["vote_split"] += v["group"] <= v["n"] // 2  # no majority among the samples
        n_gate = len(self.gate_history)
        for c in getattr(self.holo, "last_parsed", []):
            args = {k: v for k, v in (c.get("args") or {}).items()}
            self.history.append(f"step {self.step}: {c.get('name')}({json.dumps(args, ensure_ascii=False)[:200]})"
                                if "args" in c else f"step {self.step}: invalid call {c.get('name')}")
            self.gate_history.append(history_line(self.step, c))

        takeover = None
        if self.arm in CLAIM_ARMS and actions and actions[-1] == "DONE" and self.holo.finish_call:
            # Gate arm: same input as the offline pilot (the screen Holo judged from, its actions before this turn).
            if len(actions) > 1:
                self.stats["unverified_claims"] = self.stats.get("unverified_claims", 0) + 1
            elif self.gate is None or self._gate(instruction, png, n_gate):
                left = self.max_steps - self.step + 1  # this step plus the ones the runner has left
                n = min(TAKEOVER_STEPS, max(left, self.takeover_min))
                self.extra_steps = max(0, n - left)
                if "takeover_extra" in self.stats:
                    self.stats["takeover_extra"] = self.extra_steps
                self.takeover = self.make_opus(n)
                self.takeover_left = n
                self.stats["takeover_step"] = self.step
                takeover, actions = self._takeover_step(instruction, obs)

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
                reply = self._opus("verify", self._system(VERIFY_PROMPT, claim=claim),
                                   f"{task_text}\n\nIts recent actions:\n{self._recent()}", png)
                self.stats["verifies"] += 1
                accept, reason = parse_verdict(reply)
                if not accept:
                    self.stats["rejections"] += 1
                    self.holo.reject_finish(reason)
                    actions = ["WAIT"]
        out = json.loads(response) if response.startswith("{") else {"raw": response}
        out["router"] = self.events
        if takeover is not None:
            out["takeover"] = takeover
        return json.dumps(out, ensure_ascii=False, default=str), actions
