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


def test_checkpoint_checks_do_not_trust_confidence_or_inject_unknown():
    responses = [_resp(tool_calls=[_call(i, "wait")]) for i in range(31)]
    r, holo, adv = _router("checkpoint", responses, ["1. Open Calc; checkpoint: Calc visible",
        "STATUS: UNKNOWN\nEVIDENCE: cannot tell\nADVICE: guess",
        "STATUS: OFF_TRACK\nEVIDENCE: wrong dialog\nADVICE: Close the dialog.",
        "STATUS: ON_TRACK\nEVIDENCE: Calc visible\nADVICE: none"], max_steps=60)
    for _ in range(31):
        r.predict("T", {"screenshot": png("same")})
    assert r.stats["checkpoint_checks"] == 3
    assert r.stats["checkpoint_unknown"] == 1
    assert r.stats["advice"] == 1
    assert r.stats["triggers"][0]["step"] == 20
    assert r.stats["verifies"] == 0


def test_checkpoint_plan_is_identical_across_paired_arms(tmp_path):
    a, ah, aa = _router("checkpoint", [_resp(tool_calls=[_call(1, "wait")])], ["shared plan"],
                         shared_plan_dir=str(tmp_path), seed=42)
    b, bh, ba = _router("plan_stall", [_resp(tool_calls=[_call(1, "wait")])], [],
                         shared_plan_dir=str(tmp_path), seed=42)
    a.predict("T", {"screenshot": png("same")})
    b.predict("T", {"screenshot": png("same")})
    assert ah.task_suffix == bh.task_suffix
    assert len(aa.asked) == 1 and not ba.asked
    assert b.stats["shared_plan_reused"] == 1
    assert b.stats["shared_plan_usd"] == a.stats["opus_usd"]


def test_checkpoint_malformed_status_does_not_trigger():
    from harness.router import parse_checkpoint
    assert parse_checkpoint("probably wrong\nADVICE: click it")[0] == "UNKNOWN"


def test_takeover_continuous_history_and_bounded_actions():
    replies = ['plan', 'STATUS: OFF_TRACK\nEVIDENCE: wrong dialog\nADVICE: close it'] + [
        json.dumps({'name': 'hotkey', 'args': {'keys': ['esc']}}),
        json.dumps({'name': 'click', 'args': {'element': 'font', 'x': 500, 'y': 100}}),
        json.dumps({'name': 'type', 'args': {'text': '12'}})]
    r, holo, adv = _router('checkpoint_takeover', [
        _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'hotkey', keys=['enter'])])], replies)
    r.predict('Task', {'screenshot': png('initial')})
    original = holo.messages[1]
    r.step = 10
    for label in ['wrong dialog', 'closed dialog', 'font selected']:
        response, actions = r.predict('Task', {'screenshot': png(label)})
        assert len(actions) == 1 and json.loads(response)['router'][-1]['actor'] == 'opus'
    assert r.step == 13 and r.stats['repair_actions'] == 3 and len(holo.client.requests) == 1
    r.predict('Task', {'screenshot': png('font repaired')})
    assert r.step == 14 and r.stats['handoffs'] == 1
    assert holo.messages[1] == original and holo.turn == 5
    calls = [c for m in holo.messages for c in (m.get('tool_calls') or []) if c['id'].startswith('repair_')]
    assert [c['function']['name'] for c in calls] == ['hotkey', 'click', 'type']
    results = [m for m in holo.messages if m['role'] == 'tool' and m['tool_call_id'].startswith('repair_')]
    assert len(results) == 3
    assert all('inspect the next screenshot' in m['content'] for m in results)
    assert r.stats['opus_calls'] == 5 and r.stats['opus_usd'] == .05


def test_takeover_invalid_or_finish_cannot_end_episode():
    for reply in ['not json', '{"name":"answer","args":{"content":"done"}}', '[]']:
        r, holo, adv = _router('checkpoint_takeover', [
            _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'wait')])],
            ['plan', 'STATUS: OFF_TRACK\nEVIDENCE: wrong dialog', reply])
        r.predict('Task', {'screenshot': png('initial')})
        r.step = 10
        assert r.predict('Task', {'screenshot': png('wrong')})[1] == ['WAIT']
        assert r.stats['repair_invalid'] == 1 and r.stats['handoffs'] == 1
        assert r.stats['repair_actions'] == 0


def test_takeover_unknown_does_not_act():
    r, holo, adv = _router('checkpoint_takeover', [
        _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'wait')])],
        ['plan', 'STATUS: UNKNOWN\nEVIDENCE: hidden state'])
    r.predict('Task', {'screenshot': png('initial')})
    r.step = 10
    r.predict('Task', {'screenshot': png('different')})
    assert r.stats['takeovers'] == 0 and len(holo.client.requests) == 2


def test_takeover_caps_bursts_and_counts_remaining_episode_steps():
    r, holo, adv = _router('checkpoint_takeover', [
        _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'wait')])],
        ['plan', 'STATUS: OFF_TRACK\nEVIDENCE: wrong dialog\nADVICE: close it'])
    r.predict('Task', {'screenshot': png('initial')})
    r.stats['takeovers'] = 2
    r.step = 10
    r.predict('Task', {'screenshot': png('wrong')})
    assert r.stats['takeovers'] == 2 and r.stats['repair_actions'] == 0
    assert r.stats['advice'] == 1

    r, holo, adv = _router('checkpoint_takeover', [_resp(tool_calls=[_call(1, 'wait')])],
        ['plan', 'STATUS: OFF_TRACK\nEVIDENCE: wrong dialog',
         '{"name":"hotkey","args":{"keys":["esc"]}}'], max_steps=11)
    r.predict('Task', {'screenshot': png('initial')})
    r.step = 10
    r.predict('Task', {'screenshot': png('wrong')})
    assert r.step == 11 and r.repair_left == 0 and r.stats['repair_actions'] == 1


def test_takeover_early_handback_preserves_history():
    r, holo, adv = _router('checkpoint_takeover', [
        _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'wait')])],
        ['plan', 'STATUS: OFF_TRACK\nEVIDENCE: wrong dialog',
         '{"handoff":true,"state":"Dialog now closed; continue formatting."}'])
    r.predict('Task', {'screenshot': png('initial')})
    r.step = 10
    r.predict('Task', {'screenshot': png('closed')})
    assert r.stats['handoffs'] == 1 and r.stats['repair_actions'] == 0
    assert 'Dialog now closed' in json.dumps(holo.messages)
    assert len(holo.messages) > 5 and holo.turn == 2


def _progress(status):
    return {'status': status, 'checkpoint': 'select text', 'evidence': 'current visible selection'}


def test_holo_monitor_uses_action_call_without_opus_checks():
    r, holo, adv = _router('holo_checkpoint', [
        _resp(tool_calls=[_call(1, 'click', element='text', x=500, y=500, progress=_progress('ON_TRACK'))]),
        _resp(tool_calls=[_call(2, 'answer', content='done', progress=_progress('MET'))])], ['plan'])
    r.predict('Task', {'screenshot': png('initial')})
    assert r.predict('Task', {'screenshot': png('finished')})[1] == ['DONE']
    assert r.stats['opus_calls'] == 1 and r.stats['checkpoint_checks'] == 0
    assert r.stats['holo_checks'] == 2 and r.stats['holo_missing'] == 0
    tools = holo.client.requests[0]['tools']
    assert all('progress' in t['function']['parameters']['required'] for t in tools)
    assert 'progress' not in holo.last_parsed[0]['args']


def test_holo_failure_intercepts_action_and_preserves_honest_history():
    r, holo, adv = _router('holo_checkpoint', [
        _resp(tool_calls=[_call(1, 'type', text='DO NOT EXECUTE', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('ON_TRACK'))])],
        ['plan', '{"name":"hotkey","args":{"keys":["esc"]}}',
         '{"handoff":true,"state":"Wrong dialog closed; resume selecting text."}'])
    response, actions = r.predict('Task', {'screenshot': png('wrong dialog')})
    assert actions == ["import pyautogui; pyautogui.hotkey('esc')"]
    assert r.step == 1 and r.stats['takeovers'] == 1 and r.stats['holo_not_met'] == 1
    assert not any('DO NOT EXECUTE' in a for a in actions)
    tool_results = [m for m in holo.messages if m['role'] == 'tool']
    assert tool_results[0]['content'].startswith('NOT EXECUTED:')
    assert len(r.history) == 1 and 'hotkey' in r.history[0]
    r.predict('Task', {'screenshot': png('closed dialog')})
    assert r.stats['handoffs'] == 1 and r.stats['checkpoint_checks'] == 0
    assert 'Wrong dialog closed' in json.dumps(holo.messages)
    assert r.stats['opus_calls'] == 3  # initial plan + two repair responses, no paid checker


def test_holo_uncertainty_needs_two_reports_and_repair_cap_holds():
    r, holo, adv = _router('holo_checkpoint', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('UNCERTAIN'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('UNCERTAIN'))])],
        ['plan', '{"name":"hotkey","args":{"keys":["esc"]}}'])
    r.predict('Task', {'screenshot': png('a')})
    assert r.stats['takeovers'] == 0
    r.predict('Task', {'screenshot': png('b')})
    assert r.stats['takeovers'] == 1 and r.step == 2
    assert r.stats['holo_uncertain'] == 2
    r.repair_left = 0
    r.handback_pending = False
    r.stats['takeovers'] = 2
    holo.client.responses.append(_resp(tool_calls=[_call(3, 'wait', progress=_progress('NOT_MET'))]))
    r.predict('Task', {'screenshot': png('c')})
    assert r.stats['takeovers'] == 2 and r.stats['opus_calls'] == 2


def test_holo_missing_reports_are_not_treated_as_success():
    r, holo, adv = _router('holo_checkpoint', [
        _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'wait')])],
        ['plan', '{"handoff":true,"state":"No visible failure."}'])
    r.predict('Task', {'screenshot': png('a')})
    r.predict('Task', {'screenshot': png('b')})
    assert r.stats['holo_missing'] == 2 and r.stats['takeovers'] == 1
    assert r.stats['repair_actions'] == 0 and r.step == 2


def test_holo_repair_accepts_one_json_decision_with_prose_but_not_ambiguity():
    import pytest
    from harness.router import parse_repair
    decision = '{"name":"hotkey","args":{"keys":["ctrl","shift","down"]}}'
    assert parse_repair('I will select the paragraphs.\n\n' + decision)['name'] == 'hotkey'
    assert parse_repair('```json\n' + decision + '\n```')['args']['keys'] == ['ctrl', 'shift', 'down']
    with pytest.raises(ValueError):
        parse_repair(decision + '\n' + decision)
    with pytest.raises(ValueError):
        parse_repair('Just run arbitrary code')
    r, holo, adv = _router('holo_checkpoint', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('NOT_MET'))])],
        ['plan', 'I will select the paragraphs.\n\n' + decision])
    actions = r.predict('Task', {'screenshot': png('wrong')})[1]
    assert len(actions) == 1 and "'ctrl', 'shift', 'down'" in actions[0]
    assert r.stats['repair_invalid'] == 0 and r.stats['repair_actions'] == 1


def _rubric_plan(n=1):
    return json.dumps({'checkpoints': [dict(id=f'C{i}', requirement='requested value',
        action='edit value', **{'pass': 'field shows requested value', 'fail': 'field shows different value'},
        inspect='open properties and read field') for i in range(1, n + 1)]})


def _rubric_progress(status='MET', checkpoint='C1'):
    return dict(status=status, checkpoint=checkpoint, evidence='Properties field visibly reads requested value')


def test_rubric_missing_metadata_does_not_buy_repair():
    r, holo, adv = _router('rubric_repair', [
        _resp(tool_calls=[_call(i, 'wait')]) for i in range(2)], [_rubric_plan()])
    r.predict('T', {'screenshot': png('a')})
    r.predict('T', {'screenshot': png('b')})
    assert r.stats['opus_calls'] == 1 and r.stats['takeovers'] == 0
    assert not r.checkpoint_evidence


def test_rubric_completion_requires_all_checkpoint_evidence():
    r, holo, adv = _router('rubric_repair', [
        _resp(tool_calls=[_call(1, 'answer', content='done', progress=_rubric_progress())]),
        _resp(tool_calls=[_call(2, 'answer', content='done', progress=_rubric_progress(checkpoint='C2'))])],
        [_rubric_plan(2)])
    assert r.predict('T', {'screenshot': png('a')})[1] == ['WAIT']
    assert not r.history
    assert r.predict('T', {'screenshot': png('b')})[1] == ['DONE']
    assert r.stats['opus_calls'] == 1
    assert any(m.get('content', '').startswith('NOT EXECUTED:') for m in holo.messages if m['role'] == 'tool')


def test_rubric_wrong_id_cannot_escalate_or_complete():
    r, holo, adv = _router('rubric_repair', [
        _resp(tool_calls=[_call(1, 'answer', content='done', progress=_rubric_progress('NOT_MET', 'invented'))])],
        [_rubric_plan()])
    assert r.predict('T', {'screenshot': png('a')})[1] == ['WAIT']
    assert r.stats['takeovers'] == 0


def test_rubric_recovery_can_continue_past_three_actions_and_caps_calls():
    r, holo, adv = _router('rubric_repair', [
        _resp(tool_calls=[_call(1, 'wait', progress=_rubric_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_rubric_progress('ON_TRACK'))])],
        [_rubric_plan()] + ['{"name":"hotkey","args":{"keys":["esc"]}}'] * 5 +
        [json.dumps(dict(handoff=True, status='UNRESOLVED', checkpoint='C1',
                        evidence='field still wrong', next_step='inspect properties', state='dialog open'))])
    for i in range(6):
        r.predict('T', {'screenshot': png(str(i))})
    assert r.stats['repair_actions'] == 5 and r.repair_calls == 6
    assert r.stats['opus_calls'] == 7 and not r.recovery_verified
    assert r.stats['handoffs'] == 1
    assert 'UNRESOLVED' in json.dumps(holo.messages)
    for i in range(7):
        holo.client.responses.append(_resp(tool_calls=[_call(i+3, 'wait', progress=_rubric_progress('NOT_MET'))]))
        r.predict('T', {'screenshot': png(str(i+20))})
    assert r.repair_calls == 6 and r.stats['opus_calls'] == 7


def test_rubric_last_repair_call_cannot_execute_unverified_action():
    r, holo, adv = _router('rubric_repair', [], ['{"name":"type","args":{"text":"must not execute"}}'])
    r.rubric = {'C1': {}}
    r.events = []
    r.repair_left = 1
    assert r._repair('T', {'screenshot': png('a')}) is None
    assert r.stats['repair_actions'] == 0 and r.stats['repair_invalid'] == 1


def test_rubric_cache_is_separate_and_invalid_plan_not_cached(tmp_path):
    import pytest
    r, holo, adv = _router('rubric_repair', [], ['not json'], shared_plan_dir=str(tmp_path))
    with pytest.raises(ValueError):
        r.predict('T', {'screenshot': png('a')})
    assert not list(tmp_path.iterdir())
    assert r.stats['opus_calls'] == 1


def test_rubric_new_cache_does_not_reuse_old_plan(tmp_path):
    old = tmp_path / '0-30.json'
    old.write_text(json.dumps(dict(instruction='T', plan='old freeform plan', usd=0.1)))
    r, holo, adv = _router('rubric_repair', [
        _resp(tool_calls=[_call(1, 'wait', progress=_rubric_progress())])],
        [_rubric_plan()], shared_plan_dir=str(tmp_path))
    r.predict('T', {'screenshot': png('a')})
    assert r.stats['plan'] == 1 and (tmp_path / '0-30-rubric-v1.json').exists()
    assert json.loads(old.read_text())['plan'] == 'old freeform plan'


def test_rubric_handoff_requires_evidence_and_rechecks_old_completions():
    r, holo, adv = _router('rubric_repair', [], [
        json.dumps(dict(handoff=True, status='RECOVERED', checkpoint='C1',
                        evidence='dialog closed', next_step='inspect field', state='document visible')),
        '{"handoff":true,"state":"fixed"}'])
    r.rubric = {'C1': {}}
    r.checkpoint_evidence = {'C1': {'evidence': 'old state'}}
    r.events = []
    r._start_local_repair('wrong state')
    assert not r.checkpoint_evidence
    assert r._repair('T', {'screenshot': png('a')}) is None
    assert r.recovery_verified and r.stats['recovery_verified'] == 1
    r._start_local_repair('wrong again')
    assert r._repair('T', {'screenshot': png('b')}) is None
    assert not r.recovery_verified and r.stats['repair_invalid'] == 1


def test_rubric_accepts_one_object_with_trailing_prose_not_two_rubrics():
    import pytest
    from harness.router import parse_rubric
    plan = _rubric_plan()
    assert set(parse_rubric(plan + '\n\nThese checks are screenshot based.')) == {'C1'}
    assert set(parse_rubric('```json\n' + plan + '\n```')) == {'C1'}
    with pytest.raises(ValueError):
        parse_rubric(plan + '\n' + plan)


def test_failed_paid_planning_preserves_cost_and_raw_reply(tmp_path, monkeypatch):
    from harness.runner import Runner, build_parser, load_attempts, StageError
    import pytest
    taskfile = tmp_path / 'tasks.json'
    taskfile.write_text(json.dumps({'tasks': [{'task': 'test', 'domain': 'os'}]}))
    examples = tmp_path / 'examples' / 'os'
    examples.mkdir(parents=True)
    (examples / 'test.json').write_text(json.dumps({'instruction': 'test task'}))
    args = build_parser().parse_args(['--agent', 'router', '--arms', 'rubric_repair', '--run', 'test',
        '--out', str(tmp_path / 'out'), '--tasks', str(taskfile), '--env', 'fake', '--wait-after-reset', '0'])
    runner = Runner(args)
    runner.examples = tmp_path
    class BadAgent:
        stats = {'opus_usd': 0.02}
        events = []
        plan = 'malformed paid plan'
        def __init__(self, calls): self.calls = calls
        def predict(self, instruction, obs):
            self.calls.calls.append({'who': 'opus', 'cost_usd': 0.02})
            raise ValueError('bad plan')
    class Env:
        def reset(self, task_config): pass
        def _get_obs(self): return {'screenshot': png('initial')}
    monkeypatch.setattr(runner, 'make_agent', lambda calls, *args: BadAgent(calls))
    attempt = load_attempts(taskfile, 1, None, None, ['rubric_repair'])[0]
    with pytest.raises(StageError):
        runner.episode(Env(), attempt, 0, {})
    saved = json.loads(next((tmp_path / 'out').rglob('agent_error.json')).read_text())
    assert saved['calls'][0]['cost_usd'] == 0.02
    assert saved['plan'] == 'malformed paid plan'


def _handback(status='RECOVERED'):
    return json.dumps(dict(handoff=True, status=status, state='Dialog closed',
                           evidence='Normal application menus visible', next_step='Select the next cell'))


def test_guarded_missing_metadata_never_buys_repair_but_real_failure_does():
    r, h, a = _router('holo_guarded', [
        _resp(tool_calls=[_call(1, 'wait')]), _resp(tool_calls=[_call(2, 'wait')]),
        _resp(tool_calls=[_call(3, 'wait', progress=_progress('NOT_MET'))])],
        ['plan', '{"handoff":true,"state":"Nothing is broken"}'])
    r._stall_signal = lambda _: None
    for _ in range(2):
        r.predict('Task', {'screenshot': png('a')})
    assert r.stats['holo_missing'] == 2 and r.stats['holo_uncertain'] == 0
    assert r.stats['opus_calls'] == 1 and r.stats['takeovers'] == 0
    r.predict('Task', {'screenshot': png('wrong')})
    assert r.stats['takeovers'] == 1 and r.stats['opus_calls'] == 2


def test_inspect_executes_local_correction_before_persistent_failure_repair():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'hotkey', keys=['esc'], progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(2, 'type', text='must not execute', progress=_progress('NOT_MET'))])],
        ['plan', '{"name":"hotkey","args":{"keys":["enter"]}}'])
    r._stall_signal = lambda _: None
    first = r.predict('Task', {'screenshot': png('wrong')})[1]
    assert "'esc'" in first[0] and r.stats['takeovers'] == 0
    second = r.predict('Task', {'screenshot': png('still wrong')})[1]
    assert "'enter'" in second[0] and r.stats['repair_calls'] == 1
    assert not any('must not execute' in x for x in second)
    assert len(r.history) == 2 and 'esc' in r.history[0] and 'enter' in r.history[1]
    assert 'one local correction' in json.dumps(h.messages)


def test_inspect_resolved_report_avoids_repair_and_reset_clears_state():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('UNCERTAIN'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('MET'))])], ['plan'])
    r._stall_signal = lambda _: None
    r.predict('Task', {'screenshot': png('hidden')})
    assert r.inspection_pending
    r.predict('Task', {'screenshot': png('shown')})
    assert r.inspection_pending is None and r.stats['opus_calls'] == 1
    r.inspection_pending = {'key': ('report', 'x')}
    r.repair_calls = 5
    r.reset()
    assert r.inspection_pending is None and r.repair_calls == 0


def test_inspect_missing_report_is_not_persistent_failure_evidence():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(2, 'wait')]), _resp(tool_calls=[_call(3, 'wait')])], ['plan'])
    r._stall_signal = lambda _: None
    for _ in range(3):
        r.predict('Task', {'screenshot': png('same')})
    assert r.stats['opus_calls'] == 1 and r.stats['takeovers'] == 0
    assert r.stats['holo_missing'] == 2


def test_inspect_stall_requires_persistence_after_one_local_action():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('ON_TRACK'))]),
        _resp(tool_calls=[_call(2, 'hotkey', keys=['esc'], progress=_progress('ON_TRACK'))])],
        ['plan', '{"name":"hotkey","args":{"keys":["enter"]}}'])
    r._stall_signal = lambda _: 'screen unchanged'
    r.predict('Task', {'screenshot': png('a')})
    r.predict('Task', {'screenshot': png('a')})
    assert r.stats['takeovers'] == 0 and r.inspection_pending
    r.predict('Task', {'screenshot': png('a')})
    assert r.stats['takeovers'] == 1 and r.stats['repair_calls'] == 1


def test_inspect_pooled_budget_reserves_assessment_and_preserves_history():
    repair = '{"name":"hotkey","args":{"keys":["esc"]}}'
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(3, 'wait', progress=_progress('ON_TRACK'))]),
        _resp(tool_calls=[_call(4, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(5, 'wait', progress=_progress('NOT_MET'))])],
        ['plan'] + [repair] * 5 + [_handback()])
    r._stall_signal = lambda _: None
    r.predict('Task', {'screenshot': png('start')})
    for i in range(5):
        r.predict('Task', {'screenshot': png(str(i))})
    r.predict('Task', {'screenshot': png('fixed')})
    assert r.stats['repair_calls'] == 6 and r.stats['repair_actions'] == 5
    assert r.stats['handoffs'] == 1 and r.stats['opus_calls'] == 7
    external = [c for m in h.messages for c in m.get('tool_calls', []) if c['id'].startswith('repair_')]
    assert len(external) == 5
    r.step += 4  # cooldown passes; exhausted pooled allowance must still hold
    r.predict('Task', {'screenshot': png('new problem')})
    r.predict('Task', {'screenshot': png('same new problem')})
    assert r.stats['repair_calls'] == 6 and r.stats['takeovers'] == 1


def test_inspect_late_repair_cannot_spend_without_continuation_margin():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('NOT_MET'))])], ['plan'], max_steps=2)
    r._stall_signal = lambda _: None
    r.predict('Task', {'screenshot': png('wrong')})
    r.predict('Task', {'screenshot': png('wrong')})
    assert r.stats['takeovers'] == 0 and r.stats['opus_calls'] == 1


def test_inspect_final_call_rejects_action_and_records_unresolved_handback():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('ON_TRACK'))])],
        ['{"name":"type","args":{"text":"must not run"}}'])
    r.step = 5
    r.repair_left = 1
    r.repair_calls = 5
    r.handback_pending = True
    r._stall_signal = lambda _: None
    actions = r.predict('Task', {'screenshot': png('not fixed')})[1]
    assert actions == ['WAIT'] and r.stats['repair_calls'] == 6
    assert r.stats['repair_invalid'] == 1 and r.stats['repair_actions'] == 0
    assert 'UNRESOLVED' in json.dumps(h.messages)


def test_probe_inspection_preserves_legacy_three_call_burst():
    repair = '{"name":"hotkey","args":{"keys":["esc"]}}'
    r, h, a = _router('holo_probe', [
        _resp(tool_calls=[_call(1, 'wait')]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(3, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(4, 'wait', progress=_progress('ON_TRACK'))])],
        ['plan'] + [repair] * 3)
    r._stall_signal = lambda _: None
    r.predict('Task', {'screenshot': png('start')})
    assert r.stats['holo_uncertain'] == 0
    r.predict('Task', {'screenshot': png('wrong')})
    assert r.stats['takeovers'] == 0 and r.inspection_pending
    for _ in range(3):
        r.predict('Task', {'screenshot': png('still wrong')})
    r.predict('Task', {'screenshot': png('fixed')})
    assert r.stats['repair_calls'] == 3 and r.stats['repair_actions'] == 3
    assert r.stats['handoffs'] == 1 and r.repair_left == 0


def test_inspect_report_does_not_erase_persistent_independent_stall():
    r, h, a = _router('holo_inspect', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('ON_TRACK'))]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('NOT_MET'))])],
        ['plan', '{"name":"hotkey","args":{"keys":["esc"]}}'])
    r._stall_signal = lambda _: 'screen unchanged'
    r.predict('Task', {'screenshot': png('a')})
    r.predict('Task', {'screenshot': png('a')})
    assert r.inspection_pending['key'][0] == 'stall'
    r.predict('Task', {'screenshot': png('a')})
    assert r.stats['takeovers'] == 1 and r.stats['repair_calls'] == 1


def test_local_plan_makes_no_initial_opus_call_and_retains_explicit_plan():
    r, h, a = _router('holo_local_plan', [
        _resp(content='Inspect setting, change it, reopen to verify.',
              tool_calls=[_call(1, 'wait', progress=_progress('ON_TRACK'))])])
    r.predict('Change a setting', {'screenshot': png('start')})
    assert not a.asked and r.stats['opus_calls'] == 0 and r.stats['plan'] == 0
    assert r.stats['local_plan_emitted']
    assert 'Inspect setting, change it, reopen to verify.' in r.plan
    assert 'Local planning guidance' in json.dumps(h.messages)
    r.reset()
    assert r.plan == '' and r.stats['opus_calls'] == 0


def test_local_plan_still_repairs_and_hands_back_executed_actions():
    repair = '{"name":"hotkey","args":{"keys":["esc"]}}'
    r, h, a = _router('holo_local_plan', [
        _resp(tool_calls=[_call(1, 'wait')]),
        _resp(tool_calls=[_call(2, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(3, 'wait', progress=_progress('NOT_MET'))]),
        _resp(tool_calls=[_call(4, 'wait', progress=_progress('ON_TRACK'))])],
        [repair] * 3)
    r._stall_signal = lambda _: None
    r.predict('Task', {'screenshot': png('start')})
    assert not a.asked and not r.stats['local_plan_emitted']
    r.predict('Task', {'screenshot': png('wrong')})
    assert not a.asked and r.inspection_pending
    for _ in range(3):
        r.predict('Task', {'screenshot': png('still wrong')})
    r.predict('Task', {'screenshot': png('fixed')})
    assert r.stats['repair_actions'] == 3 and r.stats['opus_calls'] == 3
    assert r.stats['handoffs'] == 1 and r.repair_left == 0
    external = [c for m in h.messages for c in m.get('tool_calls', [])
                if c['id'].startswith('repair_')]
    assert len(external) == 3
    assert 'does not prove the problem is fixed' in json.dumps(h.messages)


def test_pixel_repair_executes_converted_action_and_retains_holo_history():
    r, h, a = _router('holo_pixel_repair', [
        _resp(tool_calls=[_call(1, 'wait', progress=_progress('ON_TRACK'))])],
        ['checkpoint plan', '{"name":"click","args":{"element":"target","x":640,"y":360}}'])
    r._stall_signal = lambda _: None
    r.predict('Task', {'screenshot': png('start')})
    r._start_local_repair('visible failure')
    response, actions = r.predict('Task', {'screenshot': png('wrong')})
    assert actions == ['import pyautogui; pyautogui.click(960, 540)']
    assert r.stats['plan'] == 1 and r.stats['repair_actions'] == 1
    assert '"x": 500' in r.history[-1]
    adapter = next(e for e in json.loads(response)['router'] if 'coordinate_adapter' in e)
    assert adapter['pixel_args']['x'] == 640 and adapter['normalized_args']['x'] == 500
    external = [c for m in h.messages for c in m.get('tool_calls', []) if c['id'].startswith('repair_')]
    assert json.loads(external[-1]['function']['arguments'])['x'] == 500
