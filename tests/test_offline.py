"""Offline checks: no VM, no model server, no network.  Run: .venv/bin/python -m pytest tests -q"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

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
        self.replies, self.asked = list(replies), []

    def ask(self, system, text, png_bytes):
        self.asked.append((system[:200], text))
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
        self.ps, self.seen, self.evidence = list(ps), [], []

    def check(self, instruction, recent, first_png, final_png, evidence=None):
        self.seen.append((instruction, recent, first_png, final_png))
        self.evidence.append(evidence)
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
    monkeypatch.setattr(Runner, "make_agent", lambda self, calls, seed, arm, env=None: _gate_router(
        [_resp(tool_calls=[_call(1, "answer", content="x")])], [0.1], ["WAIT", "WAIT", "DONE"])[0])
    Runner(args).run()
    row = json.loads((tmp_path / "g" / "summary.jsonl").read_text())
    assert row["status"] == "done" and row["end"] == "DONE" and row["steps"] == 3 and row["score"] == 1.0
    assert row["router"]["takeover_end"] == "DONE" and row["router"]["takeover_steps"] == 3


# -- VM evidence for the done gate (arms plan_stall_shadow, plan_stall_vmgate) ------------------------
_NS = ('xmlns:st="https://accessibility.ubuntu.example.org/ns/state" '
       'xmlns:val="https://accessibility.ubuntu.example.org/ns/value"')
_ON = 'st:showing="true" st:visible="true"'
TREE = f"""<desktop-frame {_NS}>
 <application name="soffice">
  <frame name="report.docx - LibreOffice Writer" st:active="true" {_ON}>
   <panel {_ON}><push-button name="Save" {_ON}/></panel>
   <table-cell name="A1" {_ON}>42</table-cell>
   <table-cell name="B1" {_ON}/>
   <paragraph name="" {_ON}>Hello world</paragraph>
   <paragraph name="hidden" st:visible="true">off screen</paragraph>
   <spin-button name="Font size" val:value="12.0" {_ON}/>
   <status-bar {_ON}><label name="Page 1 of 1" {_ON}/><label name="Document modified" {_ON}/></status-bar>
   <dialog name="Keep current format?" {_ON}><push-button name="Use Word 2007-365!" {_ON}/></dialog>
  </frame>
 </application>
 <application name="gnome-terminal-server"><frame name="Terminal" {_ON}><terminal {_ON}>$ ls</terminal></frame></application>
</desktop-frame>"""


def test_tree_summary_keeps_titles_status_dialogs_and_visible_content():
    from harness.probes import summarize_tree
    s = summarize_tree(TREE)
    assert s["windows"] == ["soffice: frame 'report.docx - LibreOffice Writer' [active]",
                            "gnome-terminal-server: frame 'Terminal'"]
    assert s["dialogs"] == ["dialog 'Keep current format?'"] and s["status"] == ["Page 1 of 1 | Document modified"]
    tree = "\n".join(s["tree"])
    assert "table-cell 'A1' = '42'" in tree and "'B1'" not in tree  # empty cells are dropped
    assert "Hello world" in tree and "off screen" not in tree and "value=12.0" in tree
    assert "$ ls" not in tree  # only the active window's elements


def _zip(files):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_document_text_extraction():
    from harness.probes import extract_text
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    docx = _zip({"word/document.xml": f'<w:document {W}><w:body><w:p><w:r><w:t>Title</w:t></w:r></w:p>'
                 f'<w:p><w:r><w:t>Body </w:t></w:r><w:r><w:t>text</w:t></w:r></w:p></w:body></w:document>'})
    assert extract_text("/home/user/a.docx", docx) == "Title\nBody text"
    M = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    xlsx = _zip({
        "xl/workbook.xml": f'<workbook {M} {R}><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst {M}><si><t>Name</t></si></sst>',
        "xl/worksheets/sheet1.xml": f'<worksheet {M}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                                    '<c r="B1"><f>SUM(1,2)</f><v>3</v></c></row></sheetData></worksheet>'})
    assert extract_text("b.xlsx", xlsx) == "[sheet Data]\nA1='Name'\nB1='3' (=SUM(1,2))"
    O = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
         'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
         'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')
    ods = _zip({"content.xml": f'<office:document-content {O}><office:body><office:spreadsheet><table:table table:name="S">'
                '<table:table-row><table:table-cell table:number-columns-repeated="2"/>'
                '<table:table-cell office:value="7" table:formula="of:=3+4"><text:p>7</text:p></table:table-cell>'
                '</table:table-row><table:table-row table:number-rows-repeated="1000">'
                '<table:table-cell table:number-columns-repeated="1024"/></table:table-row>'
                '</table:table></office:spreadsheet></office:body></office:document-content>'})
    assert extract_text("c.ods", ods) == "[sheet S]\nC1='7' (of:=3+4)"
    assert extract_text("d.csv", b"a,b\n1,2\n") == "a,b\n1,2\n" and extract_text("e.png", b"\x89PNG") == ""


def test_changed_file_filters():
    from harness.probes import is_noise, readable
    assert is_noise("/home/user/.cache/x") and is_noise("/home/user/Desktop/.~lock.a.docx#")
    assert is_noise("/home/user/a.txt~") and not is_noise("/home/user/lockers.docx")
    assert readable("/home/user/Desktop/a.docx", "/home/user") and not readable("/home/user/a.png", "/home/user")
    assert readable("/home/user/.config/Code/User/settings.json", "/home/user")
    assert not readable("/home/user/.local/share/x.txt", "/home/user")


class FakeVM:
    """requests.Session stand-in for the OSWorld VM server; records every request."""

    def __init__(self, tree=TREE, fail=()):
        self.calls, self.tree, self.fail = [], tree, set(fail)

    @staticmethod
    def _resp(payload=None, content=b""):
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload, content=content)

    def get(self, url, timeout=None):
        self.calls.append(("GET", url.rsplit("/", 1)[1], None))
        if "accessibility" in self.fail:
            raise ConnectionError("a11y timeout")
        return self._resp({"AT": self.tree})

    def post(self, url, json=None, data=None, timeout=None):
        endpoint = url.rsplit("/", 1)[1]
        self.calls.append(("POST", endpoint, json or data))
        if endpoint == "execute":
            if json["command"].startswith("date"):
                return self._resp({"status": "success", "output": "1700000000\n"})
            return self._resp({"status": "success", "output": "/home/user\n"
                               "1700000100.5\t20\t/home/user/Desktop/out.csv\n"
                               "1700000090.0\t9\t/home/user/.cache/junk\n"
                               "1700000080.0\t300\t/home/user/pic.png\n"})
        return self._resp(content=b"name,total\nA,3\n")


def test_probe_is_read_only_and_collects_evidence():
    from harness.probes import VMProbe, render
    vm = FakeVM()
    probe = VMProbe(lambda: "http://10.0.0.5:5000", session=vm)
    probe.start()
    ev = probe.collect()
    assert probe.start_ts == 1700000000 and not ev["errors"]
    assert {(m, e) for m, e, _ in vm.calls} == {("POST", "execute"), ("GET", "accessibility"), ("POST", "file")}
    find = [a["command"] for m, e, a in vm.calls if e == "execute" and "find" in a["command"]][0]
    assert "-newermt @1700000000" in find
    assert not any(w in find for w in ("rm ", "mv ", " > ", "touch", "-delete", "-exec"))
    assert [a for m, e, a in vm.calls if e == "file"] == [{"file_path": "/home/user/Desktop/out.csv"}]
    assert len(ev["files"]) == 2 and ev["contents"] == {"/home/user/Desktop/out.csv": "name,total\nA,3\n"}
    text = render(ev)
    assert "Document modified" in text and "Keep current format?" in text and "A,3" in text and "junk" not in text


def test_probe_failures_are_recorded_not_raised():
    from harness.probes import BUDGET, VMProbe, render
    ev = VMProbe("http://x:5000", session=FakeVM(fail={"accessibility"})).collect()
    assert ev["errors"][0].startswith("accessibility") and ev["contents"]
    big = {"windows": ["w"] * 5000, "files": ["f" * 100] * 100, "contents": {"/a.txt": "x" * 100000},
           "tree": ["t" * 50] * 5000, "dialogs": [], "status": [], "errors": []}
    assert len(render(big)) < sum(BUDGET.values()) + 1000
    assert "unavailable" in render(None)


def test_gate_request_unchanged_without_evidence():
    from harness import decider
    bodies = []

    class Session:
        headers = {}

        def post(self, url, json=None, timeout=None):
            bodies.append(json)
            return SimpleNamespace(ok=True, json=lambda: {"answers": {"complete": {"noul": 0.7}},
                                                          "usage": {"cost": 0.0003}})
    gate = decider.DoneGate("k")
    gate.session = Session()
    a, b = png("first"), png("final")
    assert gate.check("T", "step 1: click({})", a, b)["p"] == 0.7
    assert bodies[0]["questions"] is decider.DONE_Q and len(bodies[0]["state"]) == 5
    assert bodies[0]["state"] == decider.done_state(decider.done_text("T", "step 1: click({})"),
                                                    decider.encode_png(a), decider.encode_png(b))
    gate.check("T", "step 1: click({})", a, b, evidence="Status bar: Document modified")
    assert bodies[1]["questions"] is decider.DONE_Q_EVIDENCE and bodies[1]["state"][:5] == bodies[0]["state"]
    assert bodies[1]["state"][5].endswith("Status bar: Document modified")


class FakeProbe:
    def __init__(self):
        self.started, self.collected = 0, 0

    def start(self):
        self.started += 1

    def collect(self):
        self.collected += 1
        return {"windows": ["app: frame 'doc'"], "dialogs": [], "status": [], "tree": [], "files": [],
                "contents": {}, "errors": [], "latency_s": 0.5}


def _probe_router(arm, holo_responses, ps, opus_script=()):
    from harness.router import Router
    holo = HoloAgent(FakeClient(holo_responses), CallLog())
    gate, made, probe = FakeGate(ps), [], FakeProbe()

    def make_opus(n):
        made.append((n, FakeOpus(list(opus_script))))
        return made[-1][1]
    kw = {"make_opus": make_opus} if arm == "plan_stall_vmgate" else {}
    r = Router(holo, FakeAdvisor(["1. plan"] + ["advice"] * 20), arm, max_steps=30, gate=gate, probe=probe, **kw)
    return r, gate, made, probe


def test_shadow_scores_both_and_never_acts():
    responses = [_resp(tool_calls=[_call(1, "click", element="b", x=1, y=1)]),
                 _resp(tool_calls=[_call(2, "answer", content="ok")])]
    r, gate, made, probe = _probe_router("plan_stall_shadow", responses, [0.9, 0.05])
    r.predict("T", {"screenshot": png("a")})
    assert probe.started == 1 and probe.collected == 0
    _, actions = r.predict("T", {"screenshot": png("b")})
    assert actions == ["DONE"] and not made  # a very low evidence score still changes nothing
    assert gate.evidence[0] is None and "frame 'doc'" in gate.evidence[1]
    s = r.stats
    assert (s["gate_p_screen"], s["gate_p_evidence"], s["gate_p"], s["takeover_step"]) == (0.9, 0.05, None, None)
    assert s["gate_screens"] == 4 and abs(s["gate_usd"] - 0.0006) < 1e-9 and s["probe_s"] == 0.5
    assert len(r.claims) == 1 and r.claims[0]["p_evidence"] == 0.05 and r.claims[0]["evidence"]["windows"]


def test_vmgate_acts_on_the_evidence_score():
    claim = [_resp(tool_calls=[_call(1, "answer", content="ok")])]
    r, _, made, _ = _probe_router("plan_stall_vmgate", claim, [0.95, 0.10], ["WAIT", "DONE"])
    r.gate.threshold = 0.3
    assert r.predict("T", {"screenshot": png("a")})[1] == ["WAIT"] and made and r.stats["gate_p"] == 0.10
    r, _, made, _ = _probe_router("plan_stall_vmgate", claim, [0.05, 0.90])
    r.gate.threshold = 0.3
    assert r.predict("T", {"screenshot": png("a")})[1] == ["DONE"] and not made


def test_probe_arms_need_their_parts():
    import pytest
    from harness.router import Router
    holo = HoloAgent(FakeClient([]), CallLog())
    with pytest.raises(AssertionError):
        Router(holo, FakeAdvisor([]), "plan_stall_shadow", gate=FakeGate([]))
    with pytest.raises(AssertionError):
        Router(holo, FakeAdvisor([]), "plan_stall_vmgate", gate=FakeGate([]), probe=FakeProbe())
    with pytest.raises(AssertionError):
        Router(holo, FakeAdvisor([]), "plan_stall", gate=FakeGate([]), probe=FakeProbe())


def test_runner_vmgate_requires_a_threshold_and_saves_probes(tmp_path, monkeypatch):
    import pytest
    from harness.runner import Runner, build_parser
    base = ["--agent", "router", "--run", "s", "--out", str(tmp_path), "--task-limit", "1", "--env", "fake",
            "--pause", "0", "--wait-after-reset", "0", "--settle", "0", "--stagger", "0"]
    with pytest.raises(SystemExit):
        Runner(build_parser().parse_args(base + ["--arms", "plan_stall_vmgate"])).run()
    monkeypatch.setattr("harness.runner.wait_for_model", lambda *a, **k: None)
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.setattr(Runner, "make_agent", lambda self, calls, seed, arm, env=None: _probe_router(
        "plan_stall_shadow", [_resp(tool_calls=[_call(1, "answer", content="x")])], [0.8, 0.4])[0])
    Runner(build_parser().parse_args(base + ["--arms", "plan_stall_shadow"])).run()
    row = json.loads((tmp_path / "s" / "summary.jsonl").read_text())
    assert row["end"] == "DONE" and row["router"]["gate_p_evidence"] == 0.4
    saved = json.loads(next((tmp_path / "s").glob("*/plan_stall_shadow-r1/probes.json")).read_text())
    assert saved[0]["p_screen"] == 0.8 and "rendered" in saved[0]


def test_pptx_slides_follow_presentation_order():
    from harness.probes import extract_text
    P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
    R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    slide = lambda t: f'<p:sld {P} {A}><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:sld>'  # noqa: E731
    pptx = _zip({"ppt/presentation.xml": f'<p:presentation {P} {R}><p:sldIdLst><p:sldId id="1" r:id="rId3"/>'
                 '<p:sldId id="2" r:id="rId2"/></p:sldIdLst></p:presentation>',
                 "ppt/_rels/presentation.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                 'relationships"><Relationship Id="rId2" Target="slides/slide1.xml"/>'
                 '<Relationship Id="rId3" Target="slides/slide2.xml"/></Relationships>',
                 "ppt/slides/slide1.xml": slide("Intro"), "ppt/slides/slide2.xml": slide("Moved first")})
    assert extract_text("deck.pptx", pptx) == "[slide 1] Moved first\n[slide 2] Intro"


def test_terminal_shows_its_latest_output():
    from harness.probes import summarize_tree
    xml = (f'<desktop-frame {_NS}><application name="term"><frame name="Terminal" st:active="true" {_ON}>'
           f'<terminal {_ON}>{"old line " * 200}$ cat result.txt DONE-42</terminal></frame></application></desktop-frame>')
    line = [t for t in summarize_tree(xml)["tree"] if t.startswith("terminal")][0]
    assert line.endswith("DONE-42'") and len(line) < 700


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


# -- plan_stall_check: the Opus takeover on every done claim, no gate ---------------------------------------
def _check_router(holo_responses, opus_script, max_steps=30):
    from harness.router import Router
    holo = HoloAgent(FakeClient(holo_responses), CallLog())
    made = []

    def make_opus(n):
        made.append((n, FakeOpus(list(opus_script))))
        return made[-1][1]
    r = Router(holo, FakeAdvisor(["1. plan"] + [f"advice {i}" for i in range(20)]), "plan_stall_check",
               max_steps=max_steps, make_opus=make_opus)
    return r, holo, made


def test_check_hands_every_claim_to_opus_with_a_neutral_prompt():
    responses = [_resp(tool_calls=[_call(1, "click", element="b", x=10, y=10)]),
                 _resp(tool_calls=[_call(2, "answer", content="done")])]
    r, holo, made = _check_router(responses, ["DONE"])
    r.predict("Do T", {"screenshot": png("a")})
    _, actions = r.predict("Do T", {"screenshot": png("b")})
    assert actions == ["DONE"] and len(made) == 1 and made[0][0] == 10  # Opus confirmed in the claim's own step
    text = made[0][1].texts[0]
    assert text.startswith("Do T\n\nNote: another agent") and "says it has finished." in text
    assert "doubt" not in text and "click(" in text
    s = r.stats
    assert (s["takeover_step"], s["takeover_steps"], s["takeover_end"]) == (2, 1, "DONE") and "gate_p" not in s
    assert s["opus_calls"] == 2  # the plan + one takeover step


def test_check_runs_holos_other_actions_before_taking_over():
    responses = [_resp(tool_calls=[_call(1, "hotkey", keys=["ctrl", "s"]), _call(2, "answer", content="saved")])]
    r, holo, made = _check_router(responses, ["import pyautogui; pyautogui.click(1, 1)", "DONE"])
    _, actions = r.predict("T", {"screenshot": png("a")})
    assert actions == ["import pyautogui; pyautogui.hotkey('ctrl', 's')"] and not made  # the save runs; no DONE
    n_holo = len(holo.client.requests)
    _, actions = r.predict("T", {"screenshot": png("saved")})
    assert actions == ["import pyautogui; pyautogui.click(1, 1)"] and made[0][0] == 10
    assert r.predict("T", {"screenshot": png("c")})[1] == ["DONE"] and len(holo.client.requests) == n_holo
    assert r.stats["deferred_claims"] == 1 and r.stats["takeover_step"] == 2 and r.stats["takeover_steps"] == 2


def test_check_takeover_fits_the_step_budget_and_infeasible_is_not_taken_over():
    responses = [_resp(tool_calls=[_call(i, "wait")]) for i in range(29)] + [_resp(tool_calls=[_call(30, "answer", content="x")])]
    r, _, made = _check_router(responses, ["WAIT"] * 5, max_steps=30)
    for i in range(30):
        actions = r.predict("T", {"screenshot": png(str(i))})[1]
    assert made[0][0] == 1 and actions == ["WAIT"] and r.stats["takeover_end"] == "cap"  # claim at the last step
    r, _, made = _check_router([_resp(tool_calls=[_call(1, "infeasible", reason="no")])], [])
    assert r.predict("T", {"screenshot": png("a")})[1] == ["FAIL"] and not made


def test_runner_check_arm_needs_no_openrouter_key(tmp_path, monkeypatch):
    from harness.runner import Runner, build_parser
    args = build_parser().parse_args([
        "--agent", "router", "--arms", "plan_stall_check", "--run", "c", "--out", str(tmp_path), "--task-limit", "1",
        "--env", "fake", "--pause", "0", "--wait-after-reset", "0", "--settle", "0", "--stagger", "0", "--max-steps", "60"])
    monkeypatch.setattr("harness.runner.wait_for_model", lambda *a, **k: None)
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.delenv("OPEN_ROUTER_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(Runner, "make_agent", lambda self, calls, seed, arm, env=None: _check_router(
        [_resp(tool_calls=[_call(1, "answer", content="x")])], ["WAIT", "DONE"])[0])
    Runner(args).run()
    row = json.loads((tmp_path / "c" / "summary.jsonl").read_text())
    assert row["status"] == "done" and row["end"] == "DONE" and row["steps"] == 2
    assert row["router"]["takeover_end"] == "DONE" and row["router"]["takeover_steps"] == 2


def test_runner_builds_the_check_arm_without_a_gate(monkeypatch):
    from harness import router as R
    from harness.runner import Runner, build_parser
    args = build_parser().parse_args(["--agent", "router", "--run", "c", "--env", "fake", "--max-steps", "60"])
    monkeypatch.setenv("VLLM_BASE_URL", "http://unused")
    monkeypatch.setenv("VLLM_API_KEY", "unused")
    monkeypatch.setenv("CMU_API_KEY", "unused")
    monkeypatch.delenv("OPEN_ROUTER_KEY", raising=False)
    agent = Runner(args).make_agent(CallLog(), 1, "plan_stall_check")
    assert isinstance(agent, R.Router) and agent.gate is None and agent.probe is None and agent.make_opus is not None
