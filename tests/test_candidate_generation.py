import copy
import json
from types import SimpleNamespace
import pytest
from harness import candidate_generation as cg
from harness.llm import CallLog
from scripts.screen_vote_variants import STRATEGIES as SCREEN_STRATEGIES, messages_for
from harness.offline import png


def message(text='same',status='ON_TRACK'):
    return SimpleNamespace(content='',tool_calls=[SimpleNamespace(id=text,function=SimpleNamespace(
        name='type',arguments=json.dumps({'text':text,'progress':{'status':status,'checkpoint':'stage','evidence':'visible'}})))])


def request():
    return dict(model='holo',messages=[{'role':'system','content':'system'},
                {'role':'user','content':'Task and plan'},
                {'role':'assistant','content':'Earlier executed action'},
                {'role':'user','content':[{'type':'text','text':'Latest screenshot'}]}],
                tools=[{'test':'schema'}],temperature=.8,seed=100)


def fake(monkeypatch,batches):
    calls=[]
    def chat(client,log,**req):
        calls.append(req)
        batch=batches.pop(0)
        log.calls.append({'prompt_tokens':10,'completion_tokens':len(batch)*3,'cached_tokens':2})
        return SimpleNamespace(choices=[SimpleNamespace(message=m) for m in batch])
    monkeypatch.setattr(cg,'chat',chat)
    return calls


def test_baseline_preserves_only_selected_sample_and_all_usage(monkeypatch):
    batches=[[message('bad','NOT_MET'),message('good'),message('good'),message('good'),message('other')]]
    calls=fake(monkeypatch,batches);req=request();original=copy.deepcopy(req);log=CallLog()
    selected,meta=cg.sample_candidates(object(),log,req)
    assert json.loads(selected.tool_calls[0].function.arguments)['text']=='good'
    assert meta['group']==3 and meta['n']==5 and meta['requests']==1
    assert meta['usage']['completion_tokens']==15 and len(meta['candidate_calls'])==5
    assert req==original and calls[0]['retries']==0
    assert len(log.calls)==1


def test_subgoal_prompt_exact_screen_text_without_mutation(monkeypatch):
    calls=fake(monkeypatch,[[message() for _ in range(5)]])
    req=request();original=copy.deepcopy(req)
    cg.sample_candidates(object(),CallLog(),req,subgoal=True)
    prompt=calls[0]['messages'][1]['content']
    assert cg.SUBGOAL_INSTRUCTION in prompt and req==original
    screen=messages_for({'instruction':'Task','plan':'Plan','review':{'label':'hidden'}},png('a'),'subgoal5')
    assert cg.SUBGOAL_INSTRUCTION in screen[1]['content']


def test_diversity_matches_screen_and_independent_prompts(monkeypatch):
    calls=fake(monkeypatch,[[message(str(i))] for i in range(5)])
    _,meta=cg.sample_candidates(object(),CallLog(),request(),diverse=True)
    assert cg.STRATEGIES==SCREEN_STRATEGIES and meta['requests']==5
    assert [c['seed'] for c in calls]==list(range(100,105))
    for i,c in enumerate(calls):
        assert cg.STRATEGIES[i]+cg.STRATEGY_SUFFIX in c['messages'][1]['content']
        assert all(s not in c['messages'][1]['content'] for j,s in enumerate(cg.STRATEGIES) if i!=j)


def test_adaptive_unanimity_stops_at_three(monkeypatch):
    calls=fake(monkeypatch,[[message() for _ in range(3)]])
    _,meta=cg.sample_candidates(object(),CallLog(),request(),adaptive=True)
    assert [c['n'] for c in calls]==[3] and meta['n']==3


def test_adaptive_disagreement_extends_only_once(monkeypatch):
    calls=fake(monkeypatch,[[message(str(i)) for i in range(3)],[message('1'),message('1')]])
    _,meta=cg.sample_candidates(object(),CallLog(),request(),adaptive=True)
    assert [c['n'] for c in calls]==[3,2] and [c['seed'] for c in calls]==[100,103]
    assert meta['group']==3 and meta['n']==5 and meta['requests']==2


def test_inspection_one_extra_request_and_unexecuted_label(monkeypatch):
    calls=fake(monkeypatch,[[message(str(i)) for i in range(5)],[message('inspect')]])
    selected,meta=cg.sample_candidates(object(),CallLog(),request(),inspect=True)
    assert meta['inspection_proposed'] and meta['n']==6 and meta['pick']==5
    assert meta['requests']==2 and calls[1]['seed']==200
    assert 'UNEXECUTED proposals' in calls[1]['messages'][1]['content']
    assert json.loads(selected.tool_calls[0].function.arguments)['text']=='inspect'


def test_strict_does_not_fold_case_and_does_not_call_extra_judge(monkeypatch):
    calls=fake(monkeypatch,[[message('A'),message('a'),message('a'),message('B'),message('B')]])
    _,meta=cg.sample_candidates(object(),CallLog(),request(),strict=True)
    assert meta['original_group']==3 and meta['group']==2
    assert len(calls)==1 and not meta['inspection_proposed']


def test_reject_bad_configuration_before_calls(monkeypatch):
    calls=fake(monkeypatch,[])
    with pytest.raises(ValueError,match='cannot be combined'):
        cg.sample_candidates(object(),CallLog(),request(),adaptive=True,diverse=True)
    assert not calls
