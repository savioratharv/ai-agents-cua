import copy
import hashlib
import json
from pathlib import Path
from harness.contingency_plan import ContingencyRouter,HoloAgent,RECOVERY,opus
from harness.voting_reference.router import Router,PLAN_PROMPT
from harness.llm import CallLog
from harness.offline import png
from test_offline import FakeClient,FakeAdvisor,_resp,_call

def build(cls,recovery=False):
    responses=[]
    for i in range(5):
        r=_resp(tool_calls=[_call(i,'click',element='target',x=100,y=200)])
        r.choices=[copy.deepcopy(r.choices[0]) for _ in range(5)]
        responses.append(r)
    c=FakeClient(responses);h=HoloAgent(c,CallLog(),vote=5)
    a=FakeAdvisor(['Same plan','Same advice'])
    kw={'recovery':recovery} if cls is ContingencyRouter else {}
    router=cls(h,a,'plan_stall_vote',max_steps=60,**kw)
    return router,c,a

def test_vendored_sources_only_namespace_changes():
    root=Path('harness/voting_reference')
    for name,meta in json.loads((root/'SOURCES.json').read_text()).items():
        s=(root/(name+'.py')).read_text().replace('from harness.voting_reference.','from harness.')
        assert hashlib.sha256(s.encode()).hexdigest()==meta['source_sha256']

def test_control_request_action_and_advice_parity():
    a,c,adv=build(ContingencyRouter);b,bc,badv=build(Router)
    for i in range(5):
        obs={'screenshot':png('same')}
        assert a.predict('Task',obs)==b.predict('Task',obs)
    assert c.requests==bc.requests and adv.asked==badv.asked
    assert all(r['n']==5 for r in c.requests)
    assert a.stats['advice']==1 and a.takeover is None

def test_recovery_only_changes_planning_prompt_not_calls_or_stall_rules():
    a,c,adv=build(ContingencyRouter,True);b,bc,badv=build(ContingencyRouter)
    assert a.plan_prompt==PLAN_PROMPT+RECOVERY
    for i in range(5):
        obs={'screenshot':png('same')}
        a.predict('Task',obs);b.predict('Task',obs)
    assert a.stats['opus_calls']==b.stats['opus_calls']==2
    assert a.stats['triggers']==b.stats['triggers']
    assert c.requests==bc.requests  # same canned plan: downstream mechanism identical
    assert a.max_advice==b.max_advice==6
    assert a.takeover is b.takeover is None

def test_reference_spend_counter_shared():
    from harness.opus_agent import SPEND
    from harness.voting_reference.router import SPEND as router_spend
    assert opus.SPEND is SPEND and router_spend is SPEND
