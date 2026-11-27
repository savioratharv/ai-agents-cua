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

def test_context_only_enriches_existing_stall_call_and_preserves_trigger():
    def run(context):
        report={'status':'NOT_MET','expected':'Purple selected','evidence':'Indigo visible'}
        calls=[_resp(tool_calls=[_call(i,'click',element='target',x=100,y=200,progress=report)]) for i in range(5)]
        h=CheckedHolo(FakeClient(calls),CallLog(),checks=True)
        a=FakeAdvisor(['Full plan','Inspect selected color'])
        r=AdditiveRouter(h,a,'plan_stall_check',max_steps=60,make_opus=lambda n:FakeOpus(),checkpoint_advice=context)
        for _ in range(5):
            r.predict('Task',{'screenshot':png('same')})
        return r,a
    control,a=run(False); treatment,b=run(True)
    assert control.stats['triggers']==treatment.stats['triggers']
    assert control.stats['opus_calls']==treatment.stats['opus_calls']==2
    assert a.asked[0]==b.asked[0]
    assert b.asked[1][1].startswith(a.asked[1][1])
    assert 'unverified model reports' in b.asked[1][1]
    assert treatment.stats['checkpoint_advice']==1
    assert control.takeover is treatment.takeover is None


def test_context_includes_latest_valid_report_without_using_it_as_trigger():
    for status in ('ON_TRACK','MET','NOT_MET','UNCERTAIN'):
        r,h,a,actor,c=build(AdditiveRouter,checks=True)
        r.checkpoint_advice=True;r.events=[]
        r.checkpoint_reports=[{'status':status,'expected':'Purple','evidence':'Indigo'}]
        r._opus('advice','system','original',png('a'))
        assert status in a.asked[0][1]
        assert r.stats['checkpoint_advice']==1
        assert r.takeover is None


def test_context_missing_latest_report_does_not_reuse_stale_evidence():
    r,h,a,actor,c=build(AdditiveRouter,checks=True)
    r.checkpoint_advice=True;r.events=[]
    r.checkpoint_reports=[{'status':'NOT_MET','expected':'Purple','evidence':'Indigo'},None]
    r._opus('advice','system','original',png('a'))
    assert a.asked==[('system','original')]
    assert r.stats['checkpoint_advice']==0


def test_plan_cache_separates_repeat_seeds(tmp_path):
    r,h,a,actor,c=build(AdditiveRouter,cache=tmp_path)
    r.plan_seed=11
    r.predict('Task',{'screenshot':png('a')})
    b,bh,ba,bactor,bc=build(AdditiveRouter,checks=True,cache=tmp_path)
    b.plan_seed=12
    b.predict('Task',{'screenshot':png('a')})
    assert len(ba.asked)==1 and not b.stats.get('shared_plan_reused')
    assert len(list(tmp_path.glob('*.json')))==2
