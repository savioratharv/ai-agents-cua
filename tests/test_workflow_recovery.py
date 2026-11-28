from harness.workflow_recovery import WorkflowEvidence, WorkflowRecoveryRouter
from harness.voting_reference.router import PLAN_PROMPT
from test_contingency_plan import build
from harness.offline import png


def test_cycle_detected_despite_wording_and_coordinate_jitter():
    d=WorkflowEvidence()
    for _ in range(3):
        d.record([{'name':'click','args':{'x':417,'y':508,'element':'old'}},
                  {'name':'click','args':{'x':498,'y':412,'element':'new'}}])
    assert d.signal()


def test_productive_entry_and_scroll_do_not_trigger():
    d=WorkflowEvidence()
    for i in range(10):
        d.record([{'name':'type','args':{'text':str(i)}},{'name':'hotkey','args':{'keys':['tab']}}])
        assert d.signal() is None
    d=WorkflowEvidence()
    d.record([{'name':'scroll','args':{'direction':'down'}}]*10)
    assert d.signal() is None


def test_plan_and_votes_unchanged_before_intervention():
    a,c,_=build(WorkflowRecoveryRouter)
    assert a.plan_prompt==PLAN_PROMPT
    a.predict('Task',{'screenshot':png('start')})
    assert all(r['n']==5 for r in c.requests)


def test_completion_challenge_then_inspection(monkeypatch):
    from harness.demand_recovery import RecoveryRouter
    r,_,_=build(WorkflowRecoveryRouter)
    r.events=[]
    monkeypatch.setattr(RecoveryRouter,'predict',lambda *a: ('{"router":[]}', ['DONE']))
    r.holo.last_parsed=[{'name':'answer','args':{'content':'done'}}]
    _,actions=r.predict('task',{'screenshot':png('end')})
    assert actions==['WAIT'] and r.stats['completion_checks']==1
    r.inspection_actions=1
    assert r.predict('task',{'screenshot':png('end')})[1]==['DONE']


def test_immediate_repeated_finish_gets_one_verification(monkeypatch):
    from harness.demand_recovery import RecoveryRouter
    r,_,_=build(WorkflowRecoveryRouter)
    r.events=[]
    monkeypatch.setattr(RecoveryRouter,'predict',lambda *a: ('{"router":[]}', ['DONE']))
    monkeypatch.setattr(r,'_opus',lambda *a:'VERDICT: REJECT\nREASON: file was not saved')
    r.holo.last_parsed=[]
    r.predict('task',{'screenshot':png('end')})
    assert r.predict('task',{'screenshot':png('end')})[1]==['WAIT']
    assert r.stats['verifies']==1
    r.predict('task',{'screenshot':png('end')})
    assert r.stats['verifies']==1
