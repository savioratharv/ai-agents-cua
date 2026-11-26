"""Offline checks: no VM, no model server, no network.  Run: .venv/bin/python -m pytest tests -q"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness.holo_agent import HoloAgent  # noqa: E402
from harness.llm import CallLog  # noqa: E402
from harness.offline import png  # noqa: E402


def _resp(content="", reasoning="", tool_calls=None):
    msg = SimpleNamespace(content=content, reasoning=reasoning, tool_calls=tool_calls, model_extra={})
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=20, prompt_tokens_details=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")], usage=usage)


def _call(i, name, **args):
    return SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


class FakeClient:
    def __init__(self, responses):
        self.responses, self.requests = list(responses), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        return self.responses.pop(0)


def test_holo_actions_history_and_eviction():
    client = FakeClient([
        _resp(reasoning="look", tool_calls=[_call(1, "click", element="OK button", x=500, y=500)]),
        _resp(tool_calls=[_call(2, "type", text="hi 'there'", press_enter=True)]),
        _resp(tool_calls=[_call(3, "hotkey", keys=["Control", "s"])]),
        _resp(tool_calls=[_call(4, "scroll", element="list", x=0, y=1000, direction="down", amount=3)]),
        *[_resp(tool_calls=[_call(10 + i, "wait")]) for i in range(3)],
        _resp(tool_calls=[_call(5, "answer", content="done")]),
    ])
    agent = HoloAgent(client, CallLog())
    obs = {"screenshot": png("x")}
    acts = [agent.predict("Do the thing", obs)[1] for _ in range(8)]
    assert acts[0] == ["import pyautogui; pyautogui.click(960, 540)"]
    assert acts[1] == ["import pyautogui; pyautogui.write(\"hi 'there'\", interval=0.02); pyautogui.press('enter')"]
    assert acts[2] == ["import pyautogui; pyautogui.hotkey('ctrl', 's')"]
    assert acts[3] == ["import pyautogui; pyautogui.moveTo(0, 1079); pyautogui.scroll(-3)"]
    assert acts[7] == ["DONE"]
    last = client.requests[-1]
    assert last["tool_choice"] == "required" and last["temperature"] == 0.8
    assert last["extra_body"]["thinking_token_budget"] == 1024 and last["max_tokens"] == 1536
    assert last["extra_body"]["chat_template_kwargs"]["enable_thinking"] is True
    msgs = last["messages"]
    assert msgs[0]["role"] == "system" and msgs[1] == {"role": "user", "content": "Do the thing"}
    images = sum(1 for m in msgs if isinstance(m["content"], list) for c in m["content"] if c["type"] == "image_url")
    evicted = sum(1 for m in msgs if isinstance(m["content"], list) for c in m["content"]
                  if c.get("text") == "[screenshot evicted]")
    assert (images, evicted) == (6, 2)  # step-0 screenshot + latest five
    first_obs = next(m for m in msgs if isinstance(m["content"], list))
    assert first_obs["content"][1]["type"] == "image_url"
    roles = [m["role"] for m in msgs[2:]]
    assert roles[:4] == ["user", "assistant", "tool", "user"]
    assert all("look" not in json.dumps(m) for m in msgs if m["role"] == "assistant")  # reasoning dropped


def test_holo_bad_call_is_reported_back():
    client = FakeClient([_resp(tool_calls=[_call(1, "click", element="x")]), _resp(tool_calls=[_call(2, "wait")])])
    agent = HoloAgent(client, CallLog())
    assert agent.predict("t", {"screenshot": png("a")})[1] == ["WAIT"]
    agent.predict("t", {"screenshot": png("b")})
    tool_msgs = [m for m in client.requests[-1]["messages"] if m["role"] == "tool"]
    assert tool_msgs and tool_msgs[0]["content"].startswith("error:") and agent.parse_failures == 1


def test_uimate_agent_runs_with_our_transport():
    from harness.uimate import make_uimate_agent
    content = ("\n\n<action>Click the OK button.</action>\n<tool_call>\n<function=computer_use>\n"
               "<parameter=action>\nleft_click\n</parameter>\n<parameter=coordinate>\n[500, 500]\n</parameter>\n"
               "</function>\n</tool_call>")
    client = FakeClient([_resp(content=content, reasoning="The OK button is in the middle.\n")])
    agent = make_uimate_agent(client, CallLog())
    agent.reset()
    agent.transport.seed = 7
    response, actions = agent.predict("Click OK", {"screenshot": png("ok")})
    req = client.requests[0]
    assert req["seed"] == 7001 and req["temperature"] == 1.0 and req["top_p"] == 0.95 and req["max_tokens"] == 1536
    assert req["extra_body"]["thinking_token_budget"] == 1024
    assert response.startswith("The OK button") and "</think>" in response
    assert len(actions) == 1 and "click" in actions[0].lower(), actions


def test_runner_fake_env_void_and_resume(tmp_path):
    from harness.runner import Runner, build_parser
    args = build_parser().parse_args([
        "--agent", "stub", "--run", "t", "--out", str(tmp_path), "--repeats", "2", "--task-limit", "3",
        "--ondemand", "2", "--spot", "1", "--env", "fake", "--pause", "0", "--wait-after-reset", "0",
        "--settle", "0", "--stagger", "0", "--void-backoff", "0", "--capacity-backoff", "0"])
    first = json.loads((ROOT / "tasks" / "g1.json").read_text())["tasks"][0]["task"]
    args.fake_fail_on = [first]
    r = Runner(args)
    r.run()
    rows = [json.loads(line) for line in (tmp_path / "t" / "summary.jsonl").read_text().splitlines()]
    assert len(rows) == 6 and all(row["score"] == 1.0 and row["end"] == "DONE" for row in rows)
    assert r.counts["void"] >= 1 and r.counts["gave_up"] == 0
    r2 = Runner(args)
    r2.run()
    assert r2.counts["done"] == 0 and r2.counts["void"] == 0  # resumed: nothing left to do


def test_capacity_errors_are_recognised():
    from botocore.exceptions import ClientError
    from harness.runner import StageError, is_capacity_error
    err = ClientError({"Error": {"Code": "VcpuLimitExceeded", "Message": "You have requested more vCPU"}}, "RunInstances")
    try:
        try:
            raise err
        except ClientError as inner:
            raise RuntimeError("revert failed") from inner
    except RuntimeError as wrapped:
        assert is_capacity_error(StageError("env", wrapped).error)
    assert not is_capacity_error(ConnectionError("reset by peer"))


def test_checker_crash_is_recorded_once_not_rerun(tmp_path, monkeypatch):
    from harness import offline
    from harness.runner import Runner, build_parser
    monkeypatch.setattr(offline.FakeEnv, "evaluate", lambda self: 1 / 0)
    args = build_parser().parse_args([
        "--agent", "stub", "--run", "e", "--out", str(tmp_path), "--task-limit", "2", "--ondemand", "2",
        "--env", "fake", "--pause", "0", "--wait-after-reset", "0", "--settle", "0", "--stagger", "0"])
    r = Runner(args)
    r.run()
    rows = [json.loads(line) for line in (tmp_path / "e" / "summary.jsonl").read_text().splitlines()]
    assert [row["status"] for row in rows] == ["eval_error", "eval_error"] and r.counts["void"] == 0


def test_holo_coordinate_pair_in_x():
    agent = HoloAgent(FakeClient([]), CallLog())
    assert agent.to_action("click", {"element": "e", "x": [500, 250], "y": [500, 250]}) == \
        "import pyautogui; pyautogui.click(960, 270)"


# -- G4 router ---------------------------------------------------------------------------------
class FakeAdvisor:
    def __init__(self, replies):
        self.replies, self.asked, self.systems = list(replies), [], []

    def ask(self, system, text, png_bytes):
        self.asked.append((system[:200], text))
        self.systems.append(system)
        return self.replies.pop(0), 0.01


def _router(arm, holo_responses, replies=(), **kw):
    from harness.router import Router
    holo = HoloAgent(FakeClient(holo_responses), CallLog())
    adv = FakeAdvisor(replies) if arm != "base" else None
    return Router(holo, adv, arm, **kw), holo, adv


def test_router_base_is_plain_holo():
    r, holo, _ = _router("base", [_resp(tool_calls=[_call(1, "answer", content="ok")])])
    _, acts = r.predict("T", {"screenshot": png("a")})
    assert acts == ["DONE"] and r.stats["opus_calls"] == 0


def test_router_verify_rejects_then_caps():
    responses = [_resp(tool_calls=[_call(i, "answer", content="done")]) for i in range(4)]
    r, holo, adv = _router("verify", responses, ["VERDICT: REJECT\nREASON: not saved", "VERDICT: REJECT\nREASON: still not",
                                                 "VERDICT: REJECT\nREASON: never"])
    obs = {"screenshot": png("a")}
    assert r.predict("T", obs)[1] == ["WAIT"]
    # the rejection reaches Holo as the answer call's tool result
    assert r.predict("T", obs)[1] == ["WAIT"]
    sent = holo.client.requests[-1]["messages"]
    assert any(m["role"] == "tool" and m["content"] == "rejected: not saved" for m in sent)
    assert r.predict("T", obs)[1] == ["DONE"]  # 2 rejections used up: the claim stands without a call
    assert r.stats["rejections"] == 2 and r.stats["verifies"] == 2 and len(adv.asked) == 2


def test_router_verify_unparseable_reply_accepts():
    r, _, _ = _router("verify", [_resp(tool_calls=[_call(1, "infeasible", reason="no bluetooth")])], ["hmm"])
    assert r.predict("T", {"screenshot": png("a")})[1] == ["FAIL"]


def test_router_plan_goes_into_task_message():
    r, holo, adv = _router("plan", [_resp(tool_calls=[_call(1, "wait")])], ["1. Open Calc"])
    r.predict("Do T", {"screenshot": png("a")})
    assert holo.client.requests[0]["messages"][1]["content"].endswith("1. Open Calc")
    assert r.stats["plan"] == 1


def test_router_stall_trigger_cooldown_and_cap():
    from harness import router as R
    n = 30
    responses = [_resp(tool_calls=[_call(i, "click", element="b", x=10, y=10)]) for i in range(n)]
    r, holo, adv = _router("stall", responses, [f"advice {i}" for i in range(10)])
    obs = {"screenshot": png("same")}
    for _ in range(n):
        r.predict("T", obs)
    steps = [t["step"] for t in r.stats["triggers"]]
    assert len(steps) == R.MAX_ADVICE
    assert all(b - a >= R.COOLDOWN for a, b in zip(steps, steps[1:]))
    # the advice is shown with the next observation
    assert any("<advisor>\nadvice 0\n</advisor>" in c.get("text", "")
               for m in holo.client.requests[steps[0]]["messages"] if isinstance(m["content"], list) for c in m["content"])


def test_router_plan_stall_plans_advises_and_never_verifies():
    n = 12
    responses = [_resp(tool_calls=[_call(i, "click", element="b", x=10, y=10)]) for i in range(n - 1)]
    responses.append(_resp(tool_calls=[_call(n, "answer", content="done")]))
    r, holo, adv = _router("plan_stall", responses, ["1. do it"] + [f"advice {i}" for i in range(10)])
    for _ in range(n):
        _, actions = r.predict("T", {"screenshot": png("same")})
    assert r.stats["plan"] == 1 and r.stats["advice"] >= 1 and r.stats["verifies"] == 0 and actions == ["DONE"]


def test_holo_malformed_coordinates_are_repaired():
    from harness.holo_agent import HoloAgent
    f = HoloAgent._fix_coords
    assert f({"x": "85, 526", "y": [526, 526]}) == {"x": 85.0, "y": 526.0}
    assert f({"x": "85, 526"}) == {"x": 85.0, "y": 526.0}
    assert f({"x": 185, "y": [613]}) == {"x": 185, "y": 613}
    assert f({"x": "526>", "y": "[313"}) == {"x": 526.0, "y": 313.0}
    assert f({"x": 10, "y": 20, "to_x": [30, 40]}) == {"x": 10, "y": 20, "to_x": 30, "to_y": 40}


def test_router_random_rate():
    n = 25
    responses = [_resp(tool_calls=[_call(i, "wait")]) for i in range(n)]
    r, _, adv = _router("random", responses, [f"a{i}" for i in range(10)], seed=3, p_random=1.0)
    for i in range(n):
        r.predict("T", {"screenshot": png(str(i))})
    from harness import router as R
    assert r.stats["advice"] == R.MAX_ADVICE and r.stats["triggers"][0]["step"] == 1


def test_runner_arms_and_paired_seeds(tmp_path):
    from harness.runner import Attempt, load_attempts, seed_of
    tasks = tmp_path / "t.json"
    tasks.write_text(json.dumps({"tasks": [{"task": "aaaa", "domain": "os", "prior_steps": 5}]}))
    atts = load_attempts(tasks, 2, None, None, ["base", "verify"])
    assert sorted(a.tag for a in atts) == ["base-r1", "base-r2", "verify-r1", "verify-r2"]
    a, b = (x for x in atts if x.repeat == 1)
    assert seed_of("g4", a) == seed_of("g4", b)


# -- done gate + Opus takeover (arm plan_stall_gate) ----------------------------------------------
class FakeGate:
    threshold = 0.5

    def __init__(self, ps):
        self.ps, self.seen = list(ps), []

    def check(self, instruction, recent, first_png, final_png):
        self.seen.append((instruction, recent, first_png, final_png))
        p = self.ps.pop(0)
        return {"p": p, "usd": 0.0003 if p is not None else 0.0, "latency_s": 0.1,
                "error": None if p is not None else "HTTP 503"}


class FakeOpus:
    def __init__(self, script):
        self.script, self.messages, self.texts, self.usd = list(script), [], [], 0.0

    def predict(self, text, obs):
        self.texts.append(text)
        self.messages.append(text)
        self.usd += 0.02
        return json.dumps({"stop": "tool_use", "text": "", "calls": []}), [self.script.pop(0)]


def _gate_router(holo_responses, ps, opus_script, max_steps=30, replies=None):
    from harness.router import Router
    holo = HoloAgent(FakeClient(holo_responses), CallLog())
    adv = FakeAdvisor(replies or ["1. plan"] + [f"advice {i}" for i in range(20)])
    gate, made = FakeGate(ps), []

    def make_opus(n):
        made.append((n, FakeOpus(opus_script)))
        return made[-1][1]
    return Router(holo, adv, "plan_stall_gate", max_steps=max_steps, gate=gate, make_opus=make_opus), holo, gate, made


def test_gate_accepts_claim_and_sees_what_the_pilot_saw():
    responses = [_resp(tool_calls=[_call(1, "click", element="File menu", x=10, y=10)]),
                 _resp(tool_calls=[_call(2, "answer", content="saved it")])]
    r, holo, gate, made = _gate_router(responses, [0.9], [])
    first, second = png("start"), png("end")
    r.predict("T", {"screenshot": first})
    _, actions = r.predict("T", {"screenshot": second})
    assert actions == ["DONE"] and not made and r.stats["gate_p"] == 0.9 and r.stats["takeover_step"] is None
    instr, recent, f, final = gate.seen[0]
    # the claim's own answer call (Holo's report) is not shown; the screens are step 0 and the one Holo judged from
    assert recent == 'step 1: click({"element": "File menu", "x": 10, "y": 10})' and "saved it" not in recent
    assert f == first and final == second


def test_gate_rejection_hands_the_attempt_to_opus():
    responses = [_resp(tool_calls=[_call(1, "click", element="b", x=10, y=10)]),
                 _resp(tool_calls=[_call(2, "answer", content="done")])]
    r, holo, gate, made = _gate_router(responses, [0.2], ["import pyautogui; pyautogui.click(1, 1)", "DONE"])
    r.predict("Do T", {"screenshot": png("a")})
    _, actions = r.predict("Do T", {"screenshot": png("b")})
    assert actions == ["import pyautogui; pyautogui.click(1, 1)"]  # Opus acts in the claim's own step
    n_holo = len(holo.client.requests)
    out, actions = r.predict("Do T", {"screenshot": png("c")})
    assert actions == ["DONE"] and len(holo.client.requests) == n_holo  # Holo is never called again
    opus = made[0][1]
    assert made[0][0] == 10 and opus.texts[0].startswith("Do T\n\nNote: another agent") and "click(" in opus.texts[0]
    assert opus.texts[1] == "Do T" and json.loads(out)["takeover"]["stop"] == "tool_use"
    s = r.stats
    assert (s["takeover_step"], s["takeover_steps"], s["takeover_end"]) == (2, 2, "DONE")
    assert s["opus_calls"] == 1 + 2 and abs(s["takeover_usd"] - 0.04) < 1e-9  # plan + 2 takeover steps


def test_takeover_cap_respects_the_step_budget():
    n = 8
    responses = [_resp(tool_calls=[_call(i, "wait")]) for i in range(n - 1)] + [_resp(tool_calls=[_call(n, "answer", content="x")])]
    r, _, _, made = _gate_router(responses, [0.0], ["WAIT"] * 20, max_steps=12)
    for i in range(n):
        r.predict("T", {"screenshot": png(str(i))})
    assert made[0][0] == 12 - n + 1 == 5  # this step plus the 4 the runner has left
    for _ in range(4):
        _, actions = r.predict("T", {"screenshot": png("x")})
    assert r.stats["takeover_steps"] == 5 and r.stats["takeover_end"] == "cap"
    assert r.predict("T", {"screenshot": png("y")})[1] == ["DONE"]  # past the cap: end, never back to Holo


def test_takeover_cap_is_ten_steps_with_budget_left():
    r, _, _, made = _gate_router([_resp(tool_calls=[_call(1, "answer", content="x")])], [0.1], ["WAIT"] * 20, max_steps=60)
    r.predict("T", {"screenshot": png("a")})
    for _ in range(9):
        r.predict("T", {"screenshot": png("b")})
    assert made[0][0] == 10 and r.stats["takeover_steps"] == 10 and r.stats["takeover_end"] == "cap"
    assert r.predict("T", {"screenshot": png("c")})[1] == ["DONE"] and r.stats["takeover_steps"] == 10


def test_gate_error_lets_the_claim_stand():
    r, _, _, made = _gate_router([_resp(tool_calls=[_call(1, "answer", content="x")])], [None], [])
    assert r.predict("T", {"screenshot": png("a")})[1] == ["DONE"] and not made
    assert r.stats["gate_error"] == "HTTP 503"


def test_infeasible_is_not_gated():
    r, _, gate, made = _gate_router([_resp(tool_calls=[_call(1, "infeasible", reason="no")])], [0.0], [])
    assert r.predict("T", {"screenshot": png("a")})[1] == ["FAIL"] and not gate.seen and not made


def test_live_gate_request_matches_the_offline_pilot():
    """Replay logged g4-gap60 claims through the router: the gate's request must equal the pilot's."""
    import pytest
    run = ROOT / "results" / "g4-gap60"
    if not any(run.glob("*/*/traj.jsonl")):
        pytest.skip("logged runs are local only")
    sys.path.insert(0, str(ROOT / "scripts"))
    import decider_offline as D
    from harness.decider import done_state, done_text, encode_png
    from harness.router import Router

    class ReplayHolo:
        parse_failures = 0

        def __init__(self, steps):
            self.steps, self.k, self.task_suffix, self.note, self.finish_call = steps, 0, "", "", None

        def reset(self, *_a, **_k):
            pass

        def predict(self, instruction, obs):
            s = self.steps[self.k]
            self.k += 1
            self.last_parsed = s["calls"]
            self.finish_call = ("id", "answer", {}) if s["actions"][-1] == "DONE" else None
            return json.dumps({"calls": s["calls"]}), s["actions"]

    checked = 0
    for d, r in D.attempts(["g4-gap60"]):
        steps = D.load_steps(d)
        build = D.done_request(d, r, claim=False)
        if build is None:
            continue
        gate = FakeGate([0.9])
        router = Router(ReplayHolo(steps), FakeAdvisor(["plan"] + ["advice"] * 40), "plan_stall_gate",
                        max_steps=60, gate=gate, make_opus=lambda n: None)
        router.predict(D.instruction(r["domain"], r["task"]), {"screenshot": (d / "step_0.png").read_bytes()})
        for s in steps[1:]:
            router.predict(D.instruction(r["domain"], r["task"]), {"screenshot": s["before"].read_bytes()})
        instr, recent, first, final = gate.seen[0]
        live = done_state(done_text(instr, recent), encode_png(first), encode_png(final))
        assert live == build()[0], d
        checked += 1
        if checked == 5:
            break
    assert checked == 5


def test_runner_fake_env_gate_takeover(tmp_path, monkeypatch):
    from harness.runner import Runner, build_parser
    args = build_parser().parse_args([
        "--agent", "router", "--arms", "plan_stall_gate", "--run", "g", "--out", str(tmp_path), "--task-limit", "1",
        "--env", "fake", "--pause", "0", "--wait-after-reset", "0", "--settle", "0", "--stagger", "0", "--max-steps", "60"])
    monkeypatch.setattr("harness.runner.wait_for_model", lambda *a, **k: None)
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.setattr(Runner, "make_agent", lambda self, calls, seed, arm: _gate_router(
        [_resp(tool_calls=[_call(1, "answer", content="x")])], [0.1], ["WAIT", "WAIT", "DONE"])[0])
    Runner(args).run()
    row = json.loads((tmp_path / "g" / "summary.jsonl").read_text())
    assert row["status"] == "done" and row["end"] == "DONE" and row["steps"] == 3 and row["score"] == 1.0
    assert row["router"]["takeover_end"] == "DONE" and row["router"]["takeover_steps"] == 3


# -- every claim to Opus (arm plan_stall_check) ----------------------------------------------------
class FakeOpusReport(FakeOpus):
    """FakeOpus whose finishing step carries a report text."""

    def __init__(self, script, report="Checked.\nRESULT: FIXED"):
        super().__init__(script)
        self.report = report

    def predict(self, text, obs):
        resp, actions = super().predict(text, obs)
        if actions[-1] == "DONE":
            resp = json.dumps({"stop": "end_turn", "text": self.report, "calls": []})
        return resp, actions


def _check_router(holo_responses, opus_script, max_steps=30, report="Checked.\nRESULT: FIXED"):
    from harness.router import Router
    holo = HoloAgent(FakeClient(holo_responses), CallLog())
    adv = FakeAdvisor(["1. plan"] + [f"advice {i}" for i in range(20)])
    made = []

    def make_opus(n):
        made.append((n, FakeOpusReport(opus_script, report)))
        return made[-1][1]
    return Router(holo, adv, "plan_stall_check", max_steps=max_steps, make_opus=make_opus), holo, made


def test_check_arm_sends_every_claim_to_opus_with_a_neutral_prompt():
    r, holo, made = _check_router([_resp(tool_calls=[_call(1, "answer", content="ok")])], ["WAIT", "DONE"])
    assert r.predict("Do T", {"screenshot": png("a")})[1] == ["WAIT"]  # no gate: Opus acts at once
    assert r.predict("Do T", {"screenshot": png("b")})[1] == ["DONE"]
    text = made[0][1].texts[0]
    assert "Before the task is accepted" in text and "doubts" not in text and "RESULT: FIXED" in text
    assert r.stats["takeover_verdict"] == "FIXED" and r.stats["takeover_end"] == "DONE"
    assert "gate_p" not in r.stats and r.extra_steps == 0 and made[0][0] == 10


def test_check_arm_reserves_steps_for_a_late_claim():
    from harness import router as R
    n = 59
    responses = [_resp(tool_calls=[_call(i, "wait")]) for i in range(n - 1)] + [_resp(tool_calls=[_call(n, "answer", content="x")])]
    r, _, made = _check_router(responses, ["WAIT"] * 20, max_steps=60, report="")
    for i in range(n):
        r.predict("T", {"screenshot": png(str(i))})
    assert made[0][0] == R.TAKEOVER_MIN == 5 and r.extra_steps == 3 and r.stats["takeover_extra"] == 3
    assert r.stats["takeover_verdict"] is None  # no RESULT line yet


def test_runner_runs_a_late_takeover_past_the_cap(tmp_path, monkeypatch):
    from harness.runner import Runner, build_parser
    args = build_parser().parse_args([
        "--agent", "router", "--arms", "plan_stall_check", "--run", "c", "--out", str(tmp_path), "--task-limit", "1",
        "--env", "fake", "--pause", "0", "--wait-after-reset", "0", "--settle", "0", "--stagger", "0", "--max-steps", "3"])
    monkeypatch.setattr("harness.runner.wait_for_model", lambda *a, **k: None)
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    holo = [_resp(tool_calls=[_call(1, "wait")]), _resp(tool_calls=[_call(2, "wait")]),
            _resp(tool_calls=[_call(3, "answer", content="x")])]
    monkeypatch.setattr(Runner, "make_agent", lambda self, calls, seed, arm: _check_router(
        holo, ["WAIT"] * 4 + ["DONE"], max_steps=3, report="All good.\nRESULT: ALREADY_COMPLETE")[0])
    Runner(args).run()
    row = json.loads((tmp_path / "c" / "summary.jsonl").read_text())
    # claim at step 3 of 3: Opus still gets 5 steps (3..7), ending with its DONE
    assert row["steps"] == 7 and row["end"] == "DONE" and row["router"]["takeover_extra"] == 4
    assert row["router"]["takeover_steps"] == 5 and row["router"]["takeover_verdict"] == "ALREADY_COMPLETE"


def test_takeover_arms_keep_plan_and_stall_advice():
    """Both takeover arms are plan_stall underneath: a plan at step 0 and stall advice, before any claim."""
    for arm in ("plan_stall_gate", "plan_stall_check"):
        n = 12
        responses = [_resp(tool_calls=[_call(i, "click", element="b", x=10, y=10)]) for i in range(n)]
        if arm == "plan_stall_gate":
            r, holo, _, _ = _gate_router(responses, [], [])
        else:
            r, holo, _ = _check_router(responses, [])
        for _ in range(n):
            r.predict("Do T", {"screenshot": png("same")})
        assert r.stats["plan"] == 1 and r.stats["advice"] >= 1, arm
        assert holo.client.requests[0]["messages"][1]["content"].endswith("1. plan"), arm


# -- step-2 options: --modifiers, --plan-style short, --check-style reopen (all off by default) --------------
def test_holo_modifiers_off_by_default():
    from harness.holo_agent import TOOLS
    agent = HoloAgent(FakeClient([_resp(tool_calls=[_call(1, "click", element="a", x=500, y=500, hold=["ctrl"])])]),
                      CallLog())
    _, acts = agent.predict("T", {"screenshot": png("a")})
    # the earlier runs' tools, unchanged; a stray `hold` is ignored as before
    assert agent.client.requests[0]["tools"] is TOOLS and acts == ["import pyautogui; pyautogui.click(960, 540)"]
    assert all("hold" not in t["function"]["parameters"]["properties"] for t in TOOLS)


def test_holo_modifiers_hold_keys_on_click_and_drag():
    from harness.holo_agent import TOOLS, TOOLS_MODIFIERS
    agent = HoloAgent(FakeClient([_resp(tool_calls=[_call(1, "click", element="file 2", x=500, y=500, hold=["ctrl"])])]),
                      CallLog(), modifiers=True)
    _, acts = agent.predict("T", {"screenshot": png("a")})
    assert agent.client.requests[0]["tools"] is TOOLS_MODIFIERS
    assert acts == ["import pyautogui; pyautogui.keyDown('ctrl'); pyautogui.click(960, 540); pyautogui.keyUp('ctrl')"]
    with_hold = {t["function"]["name"] for t in TOOLS_MODIFIERS if "hold" in t["function"]["parameters"]["properties"]}
    assert with_hold == {"click", "drag"} and len(TOOLS_MODIFIERS) == len(TOOLS)
    assert agent.to_action("click", {"element": "e", "x": 0, "y": 0, "hold": "Control+Shift"}) == (
        "import pyautogui; pyautogui.keyDown('ctrl'); pyautogui.keyDown('shift'); pyautogui.click(0, 0); "
        "pyautogui.keyUp('shift'); pyautogui.keyUp('ctrl')")
    assert agent.to_action("drag", {"element": "e", "x": 0, "y": 0, "to_x": 1000, "to_y": 1000, "hold": ["shift"]}) == (
        "import pyautogui; pyautogui.keyDown('shift'); pyautogui.moveTo(0, 0); "
        "pyautogui.dragTo(1919, 1079, duration=0.5, button='left'); pyautogui.keyUp('shift')")
    assert agent.to_action("click", {"element": "e", "x": 0, "y": 0, "hold": []}) == "import pyautogui; pyautogui.click(0, 0)"
    with pytest.raises(ValueError, match="hold accepts only"):
        agent.to_action("click", {"element": "e", "x": 0, "y": 0, "hold": ["win"]})


def test_router_default_prompts_unchanged_and_options_change_them():
    from harness import router as R
    # default: the plan system prompt is exactly the one every earlier run used
    r, _, adv = _router("plan", [_resp(tool_calls=[_call(1, "wait")])], ["1. plan"])
    r.predict("T", {"screenshot": png("a")})
    assert adv.systems[0] == R.PLAN_PROMPT.format(max_steps=30)
    # short plans, and the modifier note right after CONTEXT when Holo has the modifier tools
    holo = HoloAgent(FakeClient([_resp(tool_calls=[_call(1, "wait")])]), CallLog(), modifiers=True)
    adv = FakeAdvisor(["1. plan"])
    R.Router(holo, adv, "plan", plan_style="short").predict("T", {"screenshot": png("a")})
    head = R.CONTEXT.format(max_steps=30)
    assert adv.systems[0] == head + R.MODIFIER_NOTE + R.PLAN_PROMPT_SHORT.format(max_steps=30)[len(head):]
    assert "fewest actions" in adv.systems[0]
    with pytest.raises(AssertionError):
        R.Router(holo, adv, "plan", plan_style="long")


def test_check_arm_reopen_style():
    from harness.router import Router
    holo = HoloAgent(FakeClient([_resp(tool_calls=[_call(1, "answer", content="ok")])]), CallLog())
    made = []

    def make_opus(n):
        made.append(FakeOpusReport(["DONE"], "Reopened it.\nRESULT: ALREADY_COMPLETE"))
        return made[-1]
    r = Router(holo, FakeAdvisor(["1. plan"]), "plan_stall_check", make_opus=make_opus, check_style="reopen")
    assert r.predict("Do T", {"screenshot": png("a")})[1] == ["DONE"]
    text = made[0].texts[0]
    assert text.startswith("Do T") and "inspect the saved file" in text and "appearance alone" in text
    assert r.stats["takeover_verdict"] == "ALREADY_COMPLETE"


def test_runner_flags_reach_the_agents(monkeypatch):
    from harness.runner import Runner, build_parser
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.setenv("CMU_API_KEY", "unused")
    base = ["--agent", "router", "--run", "x", "--env", "fake"]
    defaults = build_parser().parse_args(base)
    assert (defaults.modifiers, defaults.plan_style, defaults.check_style) == (False, "default", "default")
    args = build_parser().parse_args(base + ["--modifiers", "--plan-style", "short", "--check-style", "reopen"])
    runner = Runner.__new__(Runner)
    runner.args = args
    router = runner.make_agent(CallLog(), 0, "plan_stall_check")
    from harness import router as R
    assert router.holo.modifiers and router.plan_prompt is R.PLAN_PROMPT_SHORT
    assert router.check_task is R.CHECK_TASK_REOPEN


def test_gate_report_keeps_arms_of_one_run_apart(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import gate_report
    rows = [{"task": "t", "repeat": 1, "arm": a, "status": "done", "score": sc} for a, sc in (("plan_stall", 0.0),
                                                                                            ("plan_stall_check", 1.0))]
    (tmp_path / "results" / "r").mkdir(parents=True)
    (tmp_path / "results" / "r" / "summary.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    assert gate_report.load("r:plan_stall", tmp_path)[("t", 1)]["score"] == 0.0
    assert gate_report.load("r:plan_stall_check", tmp_path)[("t", 1)]["score"] == 1.0
    with pytest.raises(SystemExit):
        gate_report.load("r", tmp_path)  # two arms, none named: refuse rather than merge
    with pytest.raises(SystemExit):
        gate_report.load("r:verify", tmp_path)


# -- Opus agent: gateway tool (computer_20251124) vs Anthropic API toolset (computer_toolset_20260801) ----------
class FakeAnthropic:
    """Records create() kwargs on both the beta and the standard namespace; replies with scripted tool_use blocks."""

    def __init__(self, replies):
        from anthropic.types import Message
        self.replies, self.seen = [Message.model_validate(r) for r in replies], []
        self.messages = SimpleNamespace(create=lambda **kw: self._reply("standard", kw))
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: self._reply("beta", kw)))

    def _reply(self, ns, kw):
        import copy
        self.seen.append((ns, copy.deepcopy(kw)))
        return self.replies.pop(0)


def _msg(blocks):
    return {"id": "m", "type": "message", "role": "assistant", "model": "x", "stop_reason": "tool_use",
            "stop_sequence": None, "content": blocks, "usage": {"input_tokens": 10, "output_tokens": 5}}


def test_opus_gateway_request_is_unchanged(monkeypatch):
    from harness import opus_agent as O
    monkeypatch.setattr(O, "TOOLSET", False)
    client = FakeAnthropic([_msg([{"type": "tool_use", "id": "t1", "name": "computer",
                                   "input": {"action": "left_click", "coordinate": [100, 200]}}])])
    agent = O.OpusAgent(client, CallLog())
    _, actions = agent.predict("T", {"screenshot": png("a")})
    ns, kw = client.seen[0]
    assert ns == "beta" and kw["betas"] == [O.BETA] and kw["tools"] == O.TOOLS and "toolset_name" not in json.dumps(kw)
    assert actions == ["import pyautogui; pyautogui.click(150, 300)"]


def test_opus_toolset_maps_members_like_the_gateway_tool(monkeypatch):
    from harness import opus_agent as O
    monkeypatch.setattr(O, "TOOLSET", True)
    blocks = [{"type": "tool_use", "id": "t1", "name": "left_click", "toolset_name": "computer",
               "input": {"coordinate": [100, 200], "text": "ctrl"}},
              {"type": "tool_use", "id": "t2", "name": "key", "toolset_name": "computer", "input": {"text": "Tab", "repeat": 2}},
              {"type": "tool_use", "id": "t3", "name": "screenshot", "toolset_name": "computer", "input": {}}]
    client = FakeAnthropic([_msg(blocks), _msg([{"type": "tool_use", "id": "t4", "name": "infeasible", "input": {"reason": "no"}}])])
    agent = O.OpusAgent(client, CallLog())
    _, actions = agent.predict("T", {"screenshot": png("a")})
    ns, kw = client.seen[0]
    assert ns == "standard" and "betas" not in kw and kw["tools"][0] == {
        "type": "computer_toolset_20260801", "configs": {"zoom": {"enabled": False}}}
    gateway = O.OpusAgent(None, CallLog())  # the same calls as old-style actions
    assert actions == (gateway.to_actions("computer", {"action": "left_click", "coordinate": [100, 200], "text": "ctrl"})
                       + ["import pyautogui; pyautogui.hotkey('tab'); pyautogui.hotkey('tab')", "WAIT"])
    assert agent.predict("T", {"screenshot": png("b")})[1] == ["FAIL"]
    results = client.seen[1][1]["messages"][2]["content"]  # every block answered, toolset_name echoed
    assert [(r["tool_use_id"], r.get("toolset_name")) for r in results] == [("t1", "computer"), ("t2", "computer"),
                                                                            ("t3", "computer")]
    assert results[-1]["content"][-1]["type"] == "image"
    assert client.seen[1][1]["messages"][1]["content"][0]["toolset_name"] == "computer"  # assistant blocks echoed back


# -- plan_stall_escalate: hand the task to Opus on the second stall trigger, by step 40 of 60 --------------------
def _escalate_router(holo_responses, opus_script, max_steps=60, arm="plan_stall_escalate"):
    from harness.router import Router
    holo = HoloAgent(FakeClient(holo_responses), CallLog())
    adv = FakeAdvisor(["1. plan"] + [f"advice {i}" for i in range(20)])
    made = []

    def make_opus(n):
        made.append((n, FakeOpus(list(opus_script))))
        return made[-1][1]
    kw = {"make_opus": make_opus} if arm == "plan_stall_escalate" else {}
    return Router(holo, adv, arm, max_steps=max_steps, **kw), holo, adv, made


def _same_click(n):
    """n identical clicks: the repeat signal fires once there are 3 in the history (step 3), then every step."""
    return [_resp(tool_calls=[_call(i, "click", element="Save button", x=10, y=10)]) for i in range(n)]


def test_escalate_hands_over_on_the_second_trigger():
    r, holo, adv, made = _escalate_router(_same_click(7), ["import pyautogui; pyautogui.click(1, 1)", "DONE"])
    for i in range(4):  # steps 1-4; the first trigger (at the 4th call, after 3 identical clicks) is advice
        assert r.predict("Do T", {"screenshot": png("same")})[1] == ["import pyautogui; pyautogui.click(19, 11)"]
    assert r.stats["advice"] == 1 and not made
    for i in range(3):  # cooldown: steps 5-7 stay with Holo
        r.predict("Do T", {"screenshot": png("same")})
    n_holo, n_adv = len(holo.client.requests), len(adv.asked)
    out, actions = r.predict("Do T", {"screenshot": png("same")})  # 2nd trigger, step 8 <= 40: Opus takes over
    assert actions == ["import pyautogui; pyautogui.click(1, 1)"] and len(made) == 1
    assert len(holo.client.requests) == n_holo and len(adv.asked) == n_adv  # neither Holo nor the advisor this step
    n, opus = made[0]
    assert n == min(30, 60 - 7) == 30  # the rest of the budget, at most ESCALATE_STEPS
    text = opus.texts[0]
    assert text.startswith("Do T\n\nNote: another agent") and "seems to be stuck (" in text
    assert "1. plan" in text and 'click({"element": "Save button"' in text
    assert json.loads(out)["takeover"]["stop"] == "tool_use"
    assert r.predict("Do T", {"screenshot": png("x")})[1] == ["DONE"] and len(holo.client.requests) == n_holo
    s = r.stats
    assert (s["escalate_step"], s["takeover_step"], s["takeover_steps"], s["takeover_end"]) == (8, 8, 2, "DONE")
    assert s["advice"] == 1 and s["triggers"][-1]["escalate"] and s["escalate_why"].startswith("it repeated")
    assert s["opus_calls"] == 1 + 1 + 2  # plan, one advice, two takeover steps


def test_escalate_is_plan_stall_until_the_handover():
    """Same Holo replies and screens: identical requests to Holo and the advisor up to the handover."""
    runs = {}
    for arm in ("plan_stall", "plan_stall_escalate"):
        r, holo, adv, _ = _escalate_router(_same_click(8), ["WAIT"] * 40, arm=arm)
        for _ in range(7):
            r.predict("Do T", {"screenshot": png("same")})
        runs[arm] = (holo.client.requests, adv.asked)
    assert runs["plan_stall"] == runs["plan_stall_escalate"]


def _screen(i: int) -> bytes:
    """A screenshot that differs from the previous one everywhere, so the 'screen unchanged' signal stays quiet."""
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1920, 1080), (i * 97 % 256, i * 57 % 256, i * 31 % 256)).save(buf, "PNG")
    return buf.getvalue()


def test_escalate_not_after_step_40_and_never_on_a_claim():
    # Distinct clicks and screens: only the step trigger (step 30 of 60) fires before step 40, so no handover.
    responses = [_resp(tool_calls=[_call(i, "click", element=f"b{i}", x=10 + i, y=10)]) for i in range(44)]
    responses += _same_click(10)
    r, holo, adv, made = _escalate_router(responses, ["WAIT"] * 40)
    for i in range(44):
        r.predict("T", {"screenshot": _screen(i)})
    assert r.stats["advice"] == 1 and not made  # step 30's trigger was advice
    for _ in range(6):  # repeats from step 47: a 2nd trigger after step 40 is advice, as in plan_stall
        r.predict("T", {"screenshot": png("same")})
    assert r.stats["advice"] == 2 and not made and r.stats["escalate_step"] is None
    r, _, _, made = _escalate_router([_resp(tool_calls=[_call(1, "answer", content="done")])], [])
    assert r.predict("T", {"screenshot": png("a")})[1] == ["DONE"] and not made  # claims stand, as in plan_stall


def test_escalate_budget_and_runner(tmp_path, monkeypatch):
    from harness.router import ESCALATE_STEPS
    r, _, _, made = _escalate_router(_same_click(30), ["WAIT"] * 40, max_steps=12)
    assert r.escalate_by == 8
    for _ in range(8):
        r.predict("T", {"screenshot": png("same")})
    assert made and made[0][0] == 12 - r.stats["escalate_step"] + 1 <= ESCALATE_STEPS  # the rest of the budget
    from harness.runner import Runner, build_parser
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.setenv("CMU_API_KEY", "unused")
    runner = Runner.__new__(Runner)
    runner.args = build_parser().parse_args(["--agent", "router", "--run", "x", "--env", "fake", "--max-steps", "60"])
    agent = runner.make_agent(CallLog(), 0, "plan_stall_escalate")
    assert agent.make_opus is not None and agent.gate is None and agent.escalate_by == 40
    args = build_parser().parse_args([
        "--agent", "router", "--arms", "plan_stall_escalate", "--run", "e", "--out", str(tmp_path), "--task-limit", "1",
        "--env", "fake", "--pause", "0", "--wait-after-reset", "0", "--settle", "0", "--stagger", "0", "--max-steps", "60"])
    monkeypatch.setattr("harness.runner.wait_for_model", lambda *a, **k: None)
    monkeypatch.setattr(Runner, "make_agent", lambda self, calls, seed, arm: _escalate_router(
        _same_click(10), ["WAIT", "DONE"])[0])
    Runner(args).run()
    row = json.loads((tmp_path / "e" / "summary.jsonl").read_text())
    assert row["status"] == "done" and row["end"] == "DONE" and row["router"]["escalate_step"] is not None
    assert row["router"]["takeover_end"] == "DONE" and row["router"]["takeover_steps"] == 2


# -- self-consistency voting (harness/vote.py) ---------------------------------------------------------------
def test_vote_groups_nearby_clicks_and_keeps_a_real_sample():
    from harness.vote import same_call, vote
    c = lambda x, y, name="click": [{"name": name, "args": {"element": "Save", "x": x, "y": y}}]  # noqa: E731
    replies = [c(600, 400), c(510, 90), c(515, 86), c(508, 92), c(512, 89)]
    i, size = vote(replies)
    assert size == 4 and i == 1  # the medoid of the 4 nearby clicks (510, 90), not sample 0
    assert vote([c(510, 90), c(515, 86), c(700, 700)]) == (0, 2)  # sample 0 kept when it's in the largest group
    assert vote([c(100, 100), c(500, 500)]) == (0, 1)  # a tie keeps sample 0
    assert not same_call(c(510, 90)[0], c(510, 90, "double_click")[0])
    assert same_call({"name": "click", "args": {"x": "85, 526"}}, {"name": "click", "args": {"x": 90, "y": 530}})


def test_vote_other_actions_and_empty_replies():
    from harness.vote import same_reply, vote
    t = lambda text, enter=False: [{"name": "type", "args": {"text": text, "press_enter": enter}}]  # noqa: E731
    assert same_reply(t(" Hello "), t("hello")) and not same_reply(t("hello"), t("hello", True))
    h = lambda keys: [{"name": "hotkey", "args": {"keys": keys}}]  # noqa: E731
    assert same_reply(h(["Control", "s"]), h("ctrl+s"))
    done = [{"name": "answer", "args": {"content": "a"}}]
    assert same_reply(done, [{"name": "answer", "args": {"content": "b"}}])
    assert vote([[], done, done]) == (1, 2)  # an empty reply never wins over valid ones
    assert vote([[], []]) == (0, 0)
    assert not same_reply(done, done + done)  # replies must match call for call


def _multi(*replies):
    """One chat response with several choices: each reply is a list of (name, args)."""
    choices = []
    for i, calls in enumerate(replies):
        tcs = [_call(f"{i}_{j}", name, **args) for j, (name, args) in enumerate(calls)]
        msg = SimpleNamespace(content="", reasoning="", tool_calls=tcs, model_extra={})
        choices.append(SimpleNamespace(message=msg, finish_reason="tool_calls"))
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=20 * len(replies), prompt_tokens_details=None)
    return SimpleNamespace(choices=choices, usage=usage)


def test_holo_vote_samples_n_and_keeps_the_majority():
    click = lambda x, y: [("click", {"element": "Save", "x": x, "y": y})]  # noqa: E731
    resp = _multi(click(700, 700), click(510, 90), click(512, 89), click(508, 92), [("answer", {"content": "done"})])
    holo = HoloAgent(FakeClient([resp]), CallLog(), vote=5)
    out, actions = holo.predict("T", {"screenshot": png("a")})
    assert holo.client.requests[0]["n"] == 5
    assert actions == ["import pyautogui; pyautogui.click(979, 97)"]  # (510, 90) on the 1920x1080 screen
    assert json.loads(out)["vote"] == {"pick": 1, "group": 3, "n": 5}
    assert holo.messages[-1]["tool_calls"][0]["id"] == "call_1_0"  # only the kept reply goes into the history
    assert holo.vote_log == [{"turn": 1, "pick": 1, "group": 3, "n": 5}]
    plain = HoloAgent(FakeClient([_resp(tool_calls=[_call(1, "wait")])]), CallLog())
    plain.predict("T", {"screenshot": png("a")})
    assert "n" not in plain.client.requests[0]  # vote=1 sends exactly the earlier request


def test_router_vote_arm_with_a_cached_plan():
    from harness.router import Router
    resp = _multi([("wait", {})], [("wait", {})], [("click", {"element": "b", "x": 1, "y": 1})])
    holo = HoloAgent(FakeClient([resp]), CallLog(), vote=3)
    adv = FakeAdvisor([])
    r = Router(holo, adv, "plan_stall_vote", max_steps=60)
    r.use_plan("1. cached plan")
    r.predict("Do T", {"screenshot": png("a")})
    assert not adv.asked and r.stats["plan"] == 0 and r.stats["plan_cached"] == 1  # no Opus plan call
    assert holo.client.requests[0]["messages"][1]["content"].endswith("1. cached plan")
    assert (r.stats["vote_n"], r.stats["vote_steps"], r.stats["vote_changed"], r.stats["vote_split"]) == (3, 1, 0, 0)
    r2, holo2, adv2 = _router("plan_stall", [_resp(tool_calls=[_call(1, "wait")])], ["1. fresh plan"])
    r2.predict("Do T", {"screenshot": png("a")})
    assert r2.stats["plan"] == 1 and "vote_n" not in r2.stats and holo2.vote == 1  # plan_stall unchanged


def test_runner_vote_and_plan_cache_flags(tmp_path, monkeypatch):
    from harness.runner import Runner, build_parser
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.setenv("CMU_API_KEY", "unused")
    cache = tmp_path / "plans.json"
    tasks = json.loads((ROOT / "tasks" / "g1.json").read_text())["tasks"]
    cache.write_text(json.dumps({"plans": {t["task"]: f"plan for {t['task'][:8]}" for t in tasks}}))
    args = build_parser().parse_args(["--agent", "router", "--run", "v", "--env", "fake", "--plan-cache", str(cache)])
    runner = Runner(args)
    assert len(runner.plans) == len(tasks) and args.vote_n == 5
    assert runner.make_agent(CallLog(), 0, "plan_stall_vote").holo.vote == 5
    assert runner.make_agent(CallLog(), 0, "plan_stall").holo.vote == 1
    cache.write_text(json.dumps({"plans": {}}))
    bad = build_parser().parse_args(["--agent", "router", "--run", "v2", "--env", "fake", "--plan-cache", str(cache),
                                     "--out", str(tmp_path), "--arms", "plan_stall"])
    with pytest.raises(SystemExit):
        Runner(bad).run()  # a task with no cached plan stops the run before anything starts
    import json as _j
    assert set(_j.loads((ROOT / "tasks" / "plans_g4-esc60_r1.json").read_text(encoding="utf-8"))["plans"]) >= {
        t["task"] for t in _j.loads((ROOT / "tasks" / "g4.json").read_text())["tasks"]}
