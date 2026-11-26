from test_offline import FakeAdvisor, FakeClient, _resp, _call
from harness.holo_agent import HoloAgent
from harness.llm import CallLog
from harness.offline import png
from harness.simple_probe import SimpleProbe


def reply(i, status=None):
    args=dict(element='OK in Append Sheet',x=500,y=500)
    if status:
        args['progress']=dict(status=status,checkpoint=f'free text {i}',evidence='Visible current state')
    return _resp(tool_calls=[_call(i,'click',**args)])


def make(responses):
    h=HoloAgent(FakeClient(responses),CallLog())
    a=FakeAdvisor(['Create Sheet2. WHEN Pivot Layout is open, EXPECT correct fields.'])
    r=SimpleProbe(h,a,max_steps=60)
    r._stall_signal=lambda _:None
    return r,h,a


def test_missing_and_ontrack_reports_do_not_hold_or_repair():
    r,h,a=make([reply(1),reply(2,'ON_TRACK'),reply(3)])
    for i in range(3):
        assert r.predict('Task',{'screenshot':png(str(i))})[1]!=['WAIT']
    assert len(a.asked)==1 and r.stats['takeovers']==0
    assert h.precondition_tools is None


def test_uncertainty_allows_local_actions_without_paid_repair():
    r,h,a=make([reply(i,'UNCERTAIN') for i in range(5)])
    for i in range(5):
        assert r.predict('Task',{'screenshot':png(str(i))})[1]!=['WAIT']
    assert len(a.asked)==1


def test_one_contradiction_then_progress_does_not_repair():
    r,h,a=make([reply(1,'NOT_MET'),reply(2,'ON_TRACK'),reply(3,'NOT_MET')])
    for i in range(3):
        assert r.predict('Task',{'screenshot':png(str(i))})[1]!=['WAIT']
    assert r.stats['takeovers']==0


def test_two_contradictions_allow_bounded_recovery_without_exact_ids():
    r,h,a=make([])
    h.last_progress=dict(status='NOT_MET')
    r.previous_status='NOT_MET'
    assert not r._defer_for_inspection('report','contradiction','different prose')
    assert r._start_local_repair('contradiction')
    assert r.repair_left==4
    assert not r._start_local_repair('again')
    assert r._defer_for_inspection('report','contradiction','another label')


def test_real_report_path_repair_handoff_preserves_actions():
    r,h,a=make([reply(1,'NOT_MET'),reply(2,'NOT_MET'),reply(3,'ON_TRACK')])
    a.replies.extend(['{"name":"click","args":{"element":"repair destination","x":640,"y":360}}',
                      '{"handoff":true,"state":"Destination corrected; continue from current screen."}'])
    assert r.predict('Task',{'screenshot':png('a')})[1]!=['WAIT']
    assert r.predict('Task',{'screenshot':png('b')})[1]!=['WAIT']
    assert r.stats['takeovers']==1 and r.stats['repair_actions']==1
    assert r.predict('Task',{'screenshot':png('c')})[1]!=['WAIT']
    assert r.stats['handoffs']==1
    assert any('repair destination' in str(m) for m in h.messages)
    assert len(r.history)==3


def test_same_run_can_reuse_full_detailed_plan(tmp_path):
    r,h,a=make([reply(1,'ON_TRACK')]);r.shared_plan_dir=str(tmp_path)
    r.predict('Task',{'screenshot':png('a')})
    r2,h2,a2=make([reply(1,'ON_TRACK')]);r2.shared_plan_dir=str(tmp_path)
    r2.predict('Task',{'screenshot':png('a')})
    assert not a2.asked and r2.plan==r.plan
    assert r2.stats['shared_plan_reused']==1 and r2.stats['opus_usd']==0
    assert r2.stats['shared_plan_usd']==r.stats['opus_usd']


def test_focus_variant_preserves_normal_actions_and_reset_policy():
    r,h,a=make([reply(1,'ON_TRACK')])
    r.focus_check=True
    r.reset()
    r.predict('Task',{'screenshot':png('a')})
    assert 'Before typing' in h.messages[0]['content']
    assert r.stats['takeovers']==0 and len(a.asked)==1
    assert h.precondition_tools is None
    r.reset()
    assert h.precondition_prompt.count('Before typing')==1
