import json
import pytest
from test_offline import FakeAdvisor, FakeClient, _resp, _call
from harness.holo_agent import HoloAgent, PROGRESS_TOOLS
from harness.llm import CallLog
from harness.offline import png
from harness.scoped_guard import ScopedGuard, parse_scoped_plan

PLAN = json.dumps(dict(plan='Create Sheet2, then configure pivot and save.', gates=[dict(
    id='G2', tool='click', target_contains='OK', scope='pivot', scope_description='Pivot Table Layout dialog',
    condition='Destination is Sheet2', inspect='Read destination')]))
PROGRESS = dict(status='ON_TRACK', checkpoint='Configure pivot', evidence='Dialog visible')


def report(context='pivot', status='satisfied', gate='G2'):
    return dict(context=context, context_evidence='Visible dialog title', checks=[dict(id=gate,status=status,evidence='Destination is Sheet2')])


def make(responses, replies=()):
    h=HoloAgent(FakeClient(responses), CallLog())
    a=FakeAdvisor([PLAN, *replies])
    r=ScopedGuard(h,a,max_steps=60)
    r._stall_signal=lambda _:None
    return r,h,a


def click(i, preconditions):
    return _resp(tool_calls=[_call(i,'click',element='OK button',x=500,y=500,progress=PROGRESS,preconditions=preconditions)])


def test_on_track_with_satisfied_precondition_executes_without_repair():
    r,h,a=make([click(1,report())])
    assert r.predict('Task',{'screenshot':png('a')})[1] == ['import pyautogui; pyautogui.click(960, 540)']
    assert len(a.asked)==1 and len(r.history)==1
    assert 'preconditions' not in h.last_parsed[0]['args']


def test_append_sheet_context_does_not_trigger_pivot_gate():
    r,h,a=make([click(1,report('OTHER'))])
    assert r.predict('Task',{'screenshot':png('a')})[1] != ['WAIT']
    assert len(a.asked)==1


def test_missing_report_does_not_reuse_previous_report_and_is_bounded():
    r,h,a=make([click(0,report()),*[click(i,None) for i in range(1,5)]])
    r.predict('Task',{'screenshot':png('a')})
    for i in range(3):
        assert r.predict('Task',{'screenshot':png(str(i))})[1]==['WAIT']
        assert len(r.history)==1
        assert not r._start_local_repair('stalled on same screenshot')
    with pytest.raises(RuntimeError,match='four local holds'):
        r.predict('Task',{'screenshot':png('last')})
    assert len(a.asked)==1 and r.stats['takeovers']==0


def test_violation_repair_and_handback_keep_executed_history():
    r,h,a=make([click(0,report(status='violated')),click(2,report())],
              ['{"name":"click","args":{"element":"destination","x":640,"y":360}}',
               '{"handoff":true,"state":"Destination visibly corrected; inspect current state before continuing."}'])
    assert r.predict('Task',{'screenshot':png('a')})[1]==['WAIT']
    assert not r.history and r.stats['takeovers']==1
    assert r.predict('Task',{'screenshot':png('b')})[1]!=['WAIT']
    assert len(r.history)==1 and r.stats['repair_actions']==1
    assert r.predict('Task',{'screenshot':png('c')})[1]!=['WAIT']
    assert len(r.history)==2 and r.stats['handoffs']==1
    assert any('destination' in str(m) for m in h.messages)


def test_scope_typo_does_not_silently_bypass_gate():
    r,h,a=make([click(0,report('pivto'))])
    assert r.predict('Task',{'screenshot':png('a')})[1]==['WAIT']
    assert len(a.asked)==1


def test_baseline_schema_and_reset_are_unchanged():
    assert all('preconditions' not in t['function']['parameters']['properties'] for t in PROGRESS_TOOLS)
    h=HoloAgent(FakeClient([]),CallLog())
    assert h.precondition_tools is None and h.precondition_prompt==''
    r,h,a=make([])
    r.reset()
    assert h.precondition_tools is not None and r.last_gate_decision is None


def test_same_button_in_different_scope_is_valid_but_same_scope_overlap_is_not():
    plan=json.loads(PLAN)
    plan['gates'].append(dict(plan['gates'][0],id='G1',scope='append'))
    assert len(parse_scoped_plan(json.dumps(plan))['gates'])==3
    plan['gates'][1]['scope']='pivot'
    with pytest.raises(ValueError,match='Overlapping'):
        parse_scoped_plan(json.dumps(plan))
