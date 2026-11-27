import copy
import hashlib
import json
from pathlib import Path
from harness.anirudh_additive import CheckedHolo, AdditiveRouter, opus
from harness.anirudh_reference.holo_agent import HoloAgent
from harness.anirudh_reference.router import Router, PLAN_PROMPT
from harness.llm import CallLog
from harness.offline import png
from test_offline import FakeClient, FakeAdvisor, _resp, _call

class FakeOpus:
    def __init__(self):
        self.messages=[];self.usd=0;self.seen=[]
    def predict(self,instruction,obs):
        self.seen.append(instruction);self.messages.append(instruction)
        return json.dumps({'text':'RESULT: ALREADY_COMPLETE'}),['DONE']

def build(cls, checks=False, cache=None):
    client=FakeClient([_resp(tool_calls=[_call(1,'click',element='target',x=100,y=200)]),
                       _resp(tool_calls=[_call(2,'answer',content='done')])])
    h=CheckedHolo(client,CallLog(),checks=checks) if cls is AdditiveRouter else HoloAgent(client,CallLog())
    a=FakeAdvisor(['Use the exact upstream plan.'])
    actor=FakeOpus()
    kw={'shared_plan_dir':cache} if cls is AdditiveRouter else {}
    r=cls(h,a,'plan_stall_check',max_steps=60,make_opus=lambda n:actor,**kw)
    return r,h,a,actor,client

def test_pinned_sources_only_import_paths_changed():
    root=Path('harness/anirudh_reference')
    for name,meta in json.loads((root/'SOURCES.json').read_text()).items():
        s=(root/(name+'.py')).read_text().replace('from harness.anirudh_reference.','from harness.')
        assert hashlib.sha256(s.encode()).hexdigest()==meta['source_sha256']

def test_control_matches_upstream_requests_actions_and_native_done_takeover():
    r,h,a,actor,c=build(AdditiveRouter)
    b,bh,ba,bactor,bc=build(Router)
    for i in range(2):
        obs={'screenshot':png(str(i))}
        assert r.predict('Task',obs)==b.predict('Task',obs)
    assert c.requests==bc.requests
    assert a.asked==ba.asked and actor.seen==bactor.seen
    assert r.stats['takeover_steps']==b.stats['takeover_steps']==1
    assert 'If the task looks impossible' in PLAN_PROMPT

def test_checkpoint_addition_does_not_change_planning_or_takeover():
    r,h,a,actor,c=build(AdditiveRouter,checks=True)
    b,bh,ba,bactor,bc=build(Router)
    for i in range(2):
        obs={'screenshot':png(str(i))};r.predict('Task',obs);b.predict('Task',obs)
    assert a.asked==ba.asked and r.plan==b.plan
    assert actor.seen==bactor.seen and r.stats['takeover_steps']==1
    assert 'progress' in h.tools[0]['function']['parameters']['properties']
    assert 'progress' not in bh.tools[0]['function']['parameters']['properties']

def test_plan_cache_shares_exact_plan_without_changing_prompt(tmp_path):
    r,h,a,actor,c=build(AdditiveRouter,cache=tmp_path)
    r.predict('Task',{'screenshot':png('a')})
    b,bh,ba,bactor,bc=build(AdditiveRouter,checks=True,cache=tmp_path)
    b.predict('Task',{'screenshot':png('a')})
    assert not ba.asked and b.plan==r.plan and b.stats['shared_plan_reused']==1
    assert b.stats['shared_plan_usd']==r.stats['opus_usd']

def test_budget_counter_is_shared_with_runner():
    from harness.opus_agent import SPEND
    from harness.anirudh_reference.router import SPEND as advisor_spend
    assert opus.SPEND is SPEND and advisor_spend is SPEND
