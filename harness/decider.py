"""Done gate: a cheap decision model checks Holo's "done" claims (router arm `plan_stall_gate`).

One call to OpenRouter's /api/alpha/decisions per claim, about $0.0003. It sees the task text, Holo's last
8 actions before the claim (never its final report), the step-0 screenshot and the screen Holo judged from,
and answers one closed question: P(the task is fully done). Below GATE_THRESHOLD the router hands the
attempt to Opus (harness/router.py).

The request is built exactly as in scripts/decider_offline.py (`done`, no report), which imports these
pieces, because GATE_THRESHOLD was fit on those offline answers: the 10th percentile of P(complete) over
true claims on tasks outside tasks/g4_gap.json (262 true / 75 false claims; README, "Offline: decision models").

Arms plan_stall_shadow / plan_stall_vmgate also pass `evidence`: read-only VM state as text (harness/probes.py),
asked with DONE_Q_EVIDENCE. Without `evidence` the request is unchanged.

Fails open: any error (network, no credits, refusal) lets the claim stand and is recorded, so the gate can
never turn an attempt into an agent_error. The runner checks the key before a gate run starts, so a
missing key can't silently turn the run into a plain plan_stall rerun.
"""

from __future__ import annotations

import base64
import io
import json
import os
import time

import requests
from PIL import Image

from harness.opus_agent import SCALED

URL = "https://openrouter.ai/api/alpha/decisions"
KEY_URL = "https://openrouter.ai/api/v1/key"
GATE_MODEL = "google/gemini-decision-1"
GATE_THRESHOLD = 0.50  # reject a claim when P(complete) < this

DONE_Q = {"complete": {
    "type": "noul",
    "instructions": "Judging by the FINAL screenshot, the task has been fully and correctly completed.",
    "criteria": {"true": "Every requirement of the task is satisfied in the final state.",
                 "false": "At least one requirement is missing or wrong, or the screen shows an error, a wrong "
                          "value, the wrong file or app, or an unfinished step."}}}

# Variant for arms plan_stall_shadow / plan_stall_vmgate: the same question, judged with read-only evidence from the VM
# (harness/probes.py) as well. Its threshold is fit on the shadow run's claims, not on the screenshot-only pilot.
DONE_Q_EVIDENCE = {"complete": {
    "type": "noul",
    "instructions": "Judging by the FINAL screenshot and the EVIDENCE read from the computer just now (window titles, "
                    "status bar, open dialogs, files changed since the task started and their saved contents, visible "
                    "elements of the active window), the task has been fully and correctly completed.",
    "criteria": {"true": "Every requirement of the task is satisfied in the final state, including any file the task "
                         "asks to save or change.",
                 "false": "At least one requirement is missing or wrong: the screen or the evidence shows an error, a "
                          "wrong value, the wrong file or app, unsaved changes that should be saved, saved contents "
                          "that do not match the task, or an unfinished step."}}}


def history_line(step: int, call: dict) -> str:
    """One parsed Holo call as the decision model saw it offline (invalid calls show as name({}))."""
    return f"step {step}: {call.get('name')}({json.dumps(call.get('args') or {}, ensure_ascii=False)[:200]})"


def recent_text(lines: list[str], n: int = 8) -> str:
    return "\n".join(lines[-n:]) or "(no actions yet)"


def done_text(instruction: str, recent: str) -> str:
    return (f"Task given to a computer-use agent:\n{instruction}\n\n"
            f"The agent's last actions (oldest first):\n{recent}\n")


def encode_png(png: bytes) -> str:
    """1280x720 PNG data URL: the same bytes for every model, and what Opus sees."""
    img = Image.open(io.BytesIO(png)).convert("RGB").resize(SCALED, Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def done_state(text: str, first_url: str, final_url: str, evidence: str | None = None) -> list:
    state = [text, "FIRST screenshot (when the task started):", {"type": "image_url", "image_url": {"url": first_url}},
             "FINAL screenshot (now):", {"type": "image_url", "image_url": {"url": final_url}}]
    if evidence is not None:
        state.append("EVIDENCE read from the computer just now (read-only checks):\n" + evidence)
    return state


def api_key() -> str | None:
    return os.environ.get("OPEN_ROUTER_KEY") or os.environ.get("OPENROUTER_API_KEY")


def check_key(key: str | None) -> float | None:
    """Fail fast before a gate run: the key must exist and be accepted. Returns the remaining limit (USD), if any."""
    if not key:
        raise RuntimeError("the gate arm needs OPEN_ROUTER_KEY in the environment")
    r = requests.get(KEY_URL, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"OpenRouter rejected the key: HTTP {r.status_code}")
    return (r.json().get("data") or {}).get("limit_remaining")


class DoneGate:
    def __init__(self, key: str, model: str = GATE_MODEL, threshold: float = GATE_THRESHOLD,
                 timeout: float = 30, tries: int = 3):
        self.model, self.threshold, self.timeout, self.tries = model, threshold, timeout, tries
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {key}", "Content-Type": "application/json"})

    def check(self, instruction: str, recent: str, first_png: bytes, final_png: bytes,
              evidence: str | None = None) -> dict:
        """{"p": P(complete) or None, "usd", "latency_s", "error"}. Never raises.
        Without `evidence` the request is exactly the pilot's (DONE_Q); with it, DONE_Q_EVIDENCE plus the evidence text."""
        t0, err = time.time(), None
        try:
            body = {"model": self.model, "questions": DONE_Q if evidence is None else DONE_Q_EVIDENCE,
                    "state": done_state(done_text(instruction, recent), encode_png(first_png), encode_png(final_png),
                                        evidence)}
        except Exception as error:  # noqa: BLE001
            return {"p": None, "usd": 0.0, "latency_s": 0.0, "error": f"build: {error!r}"[:300]}
        for attempt in range(self.tries):
            try:
                resp = self.session.post(URL, json=body, timeout=self.timeout)
            except requests.RequestException as error:
                err = repr(error)
            else:
                if resp.ok:
                    try:
                        out = resp.json()
                        p = (out.get("answers") or {}).get("complete", {}).get("noul")
                        usd = float((out.get("usage") or {}).get("cost") or 0)
                    except (ValueError, AttributeError, TypeError) as error:
                        return {"p": None, "usd": 0.0, "latency_s": round(time.time() - t0, 3),
                                "error": f"bad reply: {error!r}"[:300]}
                    return {"p": None if p is None else float(p), "usd": usd,
                            "latency_s": round(time.time() - t0, 3), "error": None if p is not None else "no answer"}
                err = f"HTTP {resp.status_code} {resp.text[:200]}"
                if resp.status_code in (400, 401, 402, 403, 404, 413):
                    break
            if attempt + 1 < self.tries:
                time.sleep(2 ** attempt)
        return {"p": None, "usd": 0.0, "latency_s": round(time.time() - t0, 3), "error": str(err)[:300]}
