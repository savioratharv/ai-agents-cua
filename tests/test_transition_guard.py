import json
import pytest
from test_offline import FakeAdvisor, FakeClient, _resp, _call
from harness.holo_agent import HoloAgent
from harness.llm import CallLog
from harness.offline import png
from harness.transition_guard import TransitionGuard, parse_plan, checkpoint_matches

PLAN = json.dumps({'plan': 'G1: verify destination, then apply. FINISH: inspect result.', 'gates': [
    dict(id='G1', tool='click', target_contains='Apply', condition='Destination is separate from source.', inspect='Read destination field.')]})


def router(responses, replies=()):
    h = HoloAgent(FakeClient(responses), CallLog())
    a = FakeAdvisor([PLAN, *replies])
    r = TransitionGuard(h, a, max_steps=60)
    r._stall_signal = lambda _: None
    return r, h, a


def progress(key='G1'):
    return dict(checkpoint=key, status='MET', evidence='Destination field visibly names output sheet.')


def test_holds_commit_before_execution_then_requires_fresh_evidence():
    responses = [
        _resp(tool_calls=[_call(1, 'click', element='Apply', x=500, y=500)]),
        _resp(tool_calls=[_call(2, 'click', element='Apply', x=500, y=500, progress=progress())]),
        _resp(tool_calls=[_call(3, 'answer', content='done')])]
    r, h, a = router(responses)
    assert r.predict('Task', {'screenshot': png('a')})[1] == ['WAIT']
    assert not r.history and 'NOT EXECUTED' in h.pending_tool_results[0][1]
    assert r.predict('Task', {'screenshot': png('b')})[1] == ['import pyautogui; pyautogui.click(960, 540)']
    assert len(r.history) == 1 and not r.holds
    assert r.predict('Task', {'screenshot': png('c')})[1] == ['WAIT']
    assert len(r.history) == 1  # previous G1 evidence cannot authorize completion
    assert len(a.asked) == 1  # holds themselves buy no Opus call


def test_changing_drag_coordinates_without_progress_still_triggers_inspection():
    r, h, a = router([_resp(tool_calls=[_call(i, 'drag', element='shape', x=i*100,
                         y=500, to_x=500, to_y=500)]) for i in range(1, 5)])
    for i in range(3):
        assert r.predict('Task', {'screenshot': png(str(i))})[1] != ['WAIT']
    response, actions = r.predict('Task', {'screenshot': png('four')})
    assert actions == ['WAIT'] and len(r.history) == 3 and len(a.asked) == 1
    assert any(e.get('transition_held') == 'MISSING_PROGRESS' for e in json.loads(response)['router'])


def test_persistent_hold_schedules_bounded_repair_and_preserves_action_history():
    r, h, a = router([_resp(tool_calls=[_call(i, 'click', element='Apply', x=500, y=500)])
                     for i in (1, 2)], ['{"name":"click","args":{"element":"field","x":640,"y":360}}'])
    for i in range(2):
        assert r.predict('Task', {'screenshot': png(str(i))})[1] == ['WAIT']
    assert r.stats['takeovers'] == 1 and len(a.asked) == 1
    assert r.predict('Task', {'screenshot': png('repair')})[1] == ['import pyautogui; pyautogui.click(960, 540)']
    assert len(r.history) == 1 and r.stats['repair_calls'] == 1
    r.repair_calls = 6
    assert r._repair('Task', {'screenshot': png('cap')}) is None
    assert len(a.asked) == 2
    r.repair_calls = 0
    r.step = 57
    assert r._start_local_repair('late') is False


def test_overlapping_gate_selectors_are_rejected():
    plan = json.loads(PLAN)
    plan['gates'].append(dict(plan['gates'][0], id='G2', target_contains='Apply changes'))
    with pytest.raises(ValueError):
        parse_plan(json.dumps(plan))


@pytest.mark.parametrize('checkpoint', ['G1', 'G1 verified - destination checked', 'G1 - Destination checked', 'G1: checked'])
def test_descriptive_checkpoint_does_not_buy_spurious_repair(checkpoint):
    r, h, a = router([_resp(tool_calls=[_call(i, 'click', element='Apply', x=500, y=500,
                                            progress=progress(checkpoint))]) for i in (1, 2)])
    for i in range(2):
        assert r.predict('Task', {'screenshot': png(str(i))})[1] != ['WAIT']
    assert not r.holds and len(a.asked) == 1 and r.stats['takeovers'] == 0


@pytest.mark.parametrize('checkpoint', ['G10 verified', 'G1_other', 'G2 verified', 'G1 and G2 verified', 'Previous G1 met', 'G1 then FINISH'])
def test_checkpoint_parser_rejects_wrong_partial_or_ambiguous_ids(checkpoint):
    assert not checkpoint_matches(checkpoint, 'G1', [{'id': i} for i in ('G1', 'G2', 'FINISH')])


def test_protocol_only_holds_do_not_escalate_and_do_not_unlock_finish():
    r, h, a = router([_resp(tool_calls=[_call(i, 'answer', content='done',
                     progress=progress('G1 verified'))]) for i in range(4)])
    for i in range(4):
        response, actions = r.predict('Task', {'screenshot': png(str(i))})
        assert actions == ['WAIT']
        assert json.loads(response)['router'][-1]['hold_kind'] == 'protocol'
    assert len(a.asked) == 1 and r.stats['takeovers'] == 0 and not r.history


def test_real_missing_evidence_can_escalate_after_protocol_correction():
    responses = [_resp(tool_calls=[_call(0, 'click', element='Apply', x=500, y=500,
                                       progress=progress('destination checked'))])]
    responses += [_resp(tool_calls=[_call(i, 'click', element='Apply', x=500, y=500)]) for i in (1, 2)]
    r, h, a = router(responses)
    for i in range(3):
        assert r.predict('Task', {'screenshot': png(str(i))})[1] == ['WAIT']
        assert r.stats['takeovers'] == (1 if i == 2 else 0)
