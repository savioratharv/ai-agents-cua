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
  plan_stall_shadow - plan_stall, unchanged, plus a measurement at each done claim: read-only evidence from the VM
            (harness/probes.py: window titles, status bar, dialogs, changed files and their saved contents, the
            active window's visible elements) and two gate scores, screenshot-only (exactly plan_stall_gate's) and
            screenshot + evidence. Nothing acts on them, so each claim's checker score labels both: this run fits
            the evidence gate's threshold.
  plan_stall_vmgate - plan_stall_gate with the evidence gate: same takeover, triggered when P(complete) from
            screenshot + evidence is below the threshold fit on a shadow run (the runner requires --gate-threshold).
            The screenshot-only score is still recorded, for comparison.
  plan_stall_check - plan_stall, plus the same Opus takeover on every done claim, with no gate in front: Opus is told
            the other agent says it finished, checks, and finishes anything missing (TAKEOVER_STEPS within the budget).
            This bounds what any done gate could add, since a gate only picks which claims get this takeover. A claim
            made in the same turn as other actions lets those actions run first; the takeover starts on the next step.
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

from harness.decider import history_line, recent_text
from harness.llm import CallLog, ModelUnavailable
from harness.opus_agent import MODEL, PRICE, SCALED, SPEND, _spend_lock

ARMS = ("base", "verify", "plan", "stall", "random", "plan_stall", "plan_stall_gate", "plan_stall_shadow",
        "plan_stall_vmgate", "plan_stall_check")
PLAN_STALL = ("plan_stall", "plan_stall_gate", "plan_stall_shadow", "plan_stall_vmgate", "plan_stall_check")
TAKEOVER_ARMS = ("plan_stall_gate", "plan_stall_vmgate", "plan_stall_check")  # a done claim can go to Opus
GATE_ARMS = ("plan_stall_gate", "plan_stall_shadow", "plan_stall_vmgate")  # a decision model scores done claims
PROBE_ARMS = ("plan_stall_shadow", "plan_stall_vmgate")  # VM evidence at each done claim
MAX_REJECTIONS, MAX_ADVICE, COOLDOWN = 2, 3, 4
STALL_STEP, REPEAT_N, STILL_N, STILL_FRAC = 15, 3, 3, 0.002
TAKEOVER_STEPS = 10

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


TAKEOVER_TASK = """{instruction}

Note: another agent has been working on this task on this computer and says it has finished, but an automatic check of the screen doubts that. Its last actions were:
{recent}

Start from the current screen. Check whether the task is really complete, and if anything is missing or wrong, finish it. If the task is already complete, reply right away with a short report and no tool call."""

# plan_stall_check: the same handover, worded without a doubting check (there is none).
TAKEOVER_CHECK_TASK = """{instruction}

Note: another agent has been working on this task on this computer and says it has finished. Its last actions were:
{recent}

Start from the current screen. Check whether the task is really complete, and if anything is missing or wrong, finish it. If the task is already complete, reply right away with a short report and no tool call."""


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
                 max_steps: int = 30, gate=None, make_opus=None, probe=None):
        """gate: harness.decider.DoneGate (or a stand-in); make_opus(max_steps) -> a fresh OpusAgent;
        probe: harness.probes.VMProbe (or a stand-in) with start() and collect()."""
        assert arm in ARMS, arm
        assert (arm in GATE_ARMS) == (gate is not None), f"{arm}: gate"
        assert (arm in TAKEOVER_ARMS) == (make_opus is not None), f"{arm}: make_opus"
        assert (arm in PROBE_ARMS) == (probe is not None), f"{arm}: probe"
        self.holo, self.advisor, self.arm, self.p_random = holo, advisor, arm, p_random
        self.gate, self.make_opus, self.probe = gate, make_opus, probe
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
        self.takeover_due = False  # plan_stall_check: claim made with other actions; take over next step
        self.stats = {"opus_calls": 0, "opus_usd": 0.0, "screens_sent": 0, "advice": 0, "verifies": 0,
                      "rejections": 0, "plan": 0, "triggers": []}
        if self.gate is not None:
            self.stats.update({"gate_p": None, "gate_thr": self.gate.threshold, "gate_usd": 0.0, "gate_error": None,
                               "gate_screens": 0})
        if self.gate is not None or self.make_opus is not None:
            self.stats.update({"takeover_step": None, "takeover_steps": 0, "takeover_usd": 0.0, "takeover_end": None})
        if self.probe is not None:
            self.stats.update({"gate_p_screen": None, "gate_p_evidence": None, "probe_s": None, "probe_errors": 0,
                               "evidence_chars": 0})
        self.claims: list[dict] = []  # per gated claim: the raw evidence and both scores (saved as probes.json)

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

    def _takeover_step(self, instruction: str, obs: dict) -> tuple[dict, list[str]]:
        """One Opus step in control. Returns (Opus's parsed response, actions)."""
        if self.takeover_left <= 0:  # cap reached on the previous step: end the attempt
            return {"takeover": "cap"}, ["DONE"]
        text = instruction
        if not self.takeover.messages:
            task = TAKEOVER_CHECK_TASK if self.arm == "plan_stall_check" else TAKEOVER_TASK
            text = task.format(instruction=instruction, recent=self._recent())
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
        return out, actions

    def _start_takeover(self, step: int) -> None:
        """Opus gets control from `step` on, for at most TAKEOVER_STEPS steps within the attempt's budget."""
        n = min(TAKEOVER_STEPS, self.max_steps - step + 1)
        self.takeover, self.takeover_left = self.make_opus(n), n
        self.stats["takeover_step"] = step

    def _gate(self, instruction: str, png: bytes, n_before: int) -> bool:
        """Check a done claim; True = hand over to Opus. Any gate error lets the claim stand."""
        if self.gate is None:  # plan_stall_check: every claim goes to Opus
            return True
        recent = recent_text(self.gate_history[:n_before])
        if self.probe is None:
            res = self.gate.check(instruction, recent, self.first_png, png)
            self._gate_stats(res, "screen")
            return res["p"] is not None and res["p"] < self.gate.threshold
        from harness.probes import render
        ev = self.probe.collect()
        evidence = render(ev)
        screen = self.gate.check(instruction, recent, self.first_png, png)
        rich = self.gate.check(instruction, recent, self.first_png, png, evidence=evidence)
        self._gate_stats(screen, "screen")
        self._gate_stats(rich, "evidence")
        self.stats.update(gate_p_screen=screen["p"], gate_p_evidence=rich["p"], probe_s=ev.get("latency_s"),
                          probe_errors=self.stats["probe_errors"] + len(ev.get("errors") or []),
                          evidence_chars=len(evidence))
        self.claims.append({"step": self.step, "p_screen": screen["p"], "p_evidence": rich["p"],
                            "evidence": ev, "rendered": evidence})
        if self.arm not in TAKEOVER_ARMS:  # shadow: measure only
            return False
        return rich["p"] is not None and rich["p"] < self.gate.threshold

    def _gate_stats(self, res: dict, kind: str) -> None:
        self.stats.update(gate_usd=round(self.stats["gate_usd"] + res["usd"], 6),
                          gate_screens=self.stats["gate_screens"] + 2)
        if kind == ("screen" if self.probe is None else "evidence"):  # the score this arm decides on
            self.stats["gate_error"] = res["error"]
            if self.arm in TAKEOVER_ARMS:
                self.stats["gate_p"] = res["p"]
        self.events.append({"gate": res["p"], "kind": kind, "threshold": self.gate.threshold, "usd": res["usd"],
                            "latency_s": res["latency_s"], "error": res["error"]})

    def predict(self, instruction: str, obs: dict) -> tuple[str, list[str]]:
        self.events: list[dict] = []
        png = obs["screenshot"]
        task_text = f"Task: {instruction}"
        if self.first_png is None:
            self.first_png = png
            if self.probe is not None:
                self.probe.start()

        if self.takeover_due:  # the claim's other actions ran last step; hand over now, on the new screen
            self.takeover_due = False
            self._start_takeover(self.step + 1)
        if self.takeover is not None:
            self.step += 1
            out, actions = self._takeover_step(instruction, obs)
            return json.dumps({"takeover": out, "router": self.events}, ensure_ascii=False, default=str), actions

        if self.arm in ("plan",) + PLAN_STALL and self.step == 0:
            self.plan = self._opus("plan", PLAN_PROMPT.format(max_steps=self.max_steps), task_text, png)
            self.stats["plan"] += 1
            self.holo.task_suffix = f"\n\nA more capable assistant suggests this plan:\n{self.plan}"

        if self.arm in ("stall", "random") + PLAN_STALL and self.step > 0:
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
        n_gate = len(self.gate_history)
        for c in getattr(self.holo, "last_parsed", []):
            args = {k: v for k, v in (c.get("args") or {}).items()}
            self.history.append(f"step {self.step}: {c.get('name')}({json.dumps(args, ensure_ascii=False)[:200]})"
                                if "args" in c else f"step {self.step}: invalid call {c.get('name')}")
            self.gate_history.append(history_line(self.step, c))

        takeover = None
        if self.arm in TAKEOVER_ARMS + GATE_ARMS and actions and actions[-1] == "DONE" and self.holo.finish_call:
            # Same input as the offline pilot: the screen Holo judged from and its actions before this turn.
            if len(actions) > 1 and self.arm == "plan_stall_check" and self.step < self.max_steps:
                actions = actions[:-1]  # run Holo's other actions first; the takeover starts on the next step
                self.takeover_due = True
                self.stats["deferred_claims"] = self.stats.get("deferred_claims", 0) + 1
            elif len(actions) > 1:
                self.stats["unverified_claims"] = self.stats.get("unverified_claims", 0) + 1
            elif self._gate(instruction, png, n_gate):
                self._start_takeover(self.step)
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
        if takeover is not None:
            out["takeover"] = takeover
        return json.dumps(out, ensure_ascii=False, default=str), actions
