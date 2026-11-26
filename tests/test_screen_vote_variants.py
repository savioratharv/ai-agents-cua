import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from harness.offline import png
from scripts import screen_vote_variants as screen


def case():
    return {'id':'one','instruction':'Task','plan':'Existing plan','subgoal':'PRIVILEGED_STAGE',
            'history_text':'clicked menu','review':{'expected':'SECRET_REVIEW'}}


def choice(i=0, text='hello'):
    return SimpleNamespace(message=SimpleNamespace(content='',reasoning='observe then act',
        tool_calls=[SimpleNamespace(id=str(i),function=SimpleNamespace(name='type',arguments=json.dumps({'text':text}))) ]))


def test_prompt_whitelist_and_derived_subgoal():
    text=json.dumps(screen.messages_for(case(),png('a'),'subgoal5'))
    assert 'SECRET_REVIEW' not in text and 'PRIVILEGED_STAGE' not in text
    assert 'clicked menu' in text and 'identify the current plan stage' in text


def test_bounded_run_preserves_candidates_and_has_no_action_execution(monkeypatch,tmp_path):
    requests=[]
    def chat(client,log,**kw):
        requests.append(kw)
        log.calls.append(dict(prompt_tokens=10,completion_tokens=2*kw['n']))
        return SimpleNamespace(choices=[choice(i) for i in range(kw['n'])])
    monkeypatch.setattr(screen,'chat',chat)
    result=screen.run([(case(),png('a'))],object(),tmp_path/'out.jsonl',workers=2,
                      max_requests=9,max_candidates=20)
    assert result['reserved_requests']==8 and result['reserved_candidates']==18
    assert all(r['retries']==0 and r['model']=='holo' for r in requests)
    rows=[json.loads(l) for l in (tmp_path/'out.jsonl').read_text().splitlines()]
    variants=[r for r in rows if 'variant' in r]
    assert len(variants)==4
    assert all(r['actions_executed'] is False and r['opus_calls']==0 for r in rows)
    assert sum(len(r['candidates']) for r in variants)==18
    assert all('raw_tool_calls' in c for r in variants for c in r['candidates'])
    assert {r['variant']:len(r['candidates']) for r in variants}['adaptive3_5']==3
    with pytest.raises(ValueError,match='Output exists'):
        screen.run([(case(),png('a'))],object(),tmp_path/'out.jsonl')


def test_adaptive_expands_and_errors_stop_new_requests(monkeypatch):
    requests=[]
    def chat(client,log,**kw):
        requests.append(kw['n']);return SimpleNamespace(choices=[choice(i,str(i)) for i in range(kw['n'])])
    monkeypatch.setattr(screen,'chat',chat)
    limits=screen.Limits(2,5)
    row=screen.run_variant(object(),limits,case(),png('a'),'adaptive3_5',4)
    assert requests==[3,2] and len(row['candidates'])==5
    def fail(*a,**kw):raise RuntimeError('unlogged secret')
    monkeypatch.setattr(screen,'chat',fail)
    limits=screen.Limits(2,5)
    row=screen.run_variant(object(),limits,case(),png('a'),'baseline5',4)
    assert row['error_type']=='RuntimeError' and 'unlogged secret' not in str(row)
    assert limits.stop.is_set()


def test_validation_and_worst_case_preflight(tmp_path):
    manifest=tmp_path/'cases.json';manifest.write_text(json.dumps({'cases':[dict(case(),screenshot='missing.png')]}))
    with pytest.raises(FileNotFoundError):screen.load_cases(manifest)
    with pytest.raises(ValueError,match='Worst-case'):
        screen.run([(case(),png('a'))],object(),tmp_path/'out',max_requests=8,max_candidates=20)
    assert not (tmp_path/'out').exists()


def test_inspection_only_on_disagreement_reuses_baseline(monkeypatch):
    requests=[]
    def chat(client,log,**kw):
        requests.append(kw);return SimpleNamespace(choices=[choice()])
    monkeypatch.setattr(screen,'chat',chat)
    baseline={'id':'one','variant':'baseline5','vote':{'group':2},'candidates':[{'calls':[{'name':'click','args':{'x':1,'y':2}}]}]}
    row=screen.run_variant(object(),screen.Limits(1,1),case(),png('a'),'inspect_disagreement',0,baseline)
    assert len(requests)==1 and row['baseline_candidate_source']['id']=='one'
    assert 'UNEXECUTED proposals' in str(requests[0]['messages'])
    baseline['vote']['group']=3
    row=screen.run_variant(object(),screen.Limits(1,1),case(),png('a'),'inspect_disagreement',0,baseline)
    assert row['skipped']=='baseline has a majority' and len(requests)==1


def test_individual_variant_budget(monkeypatch,tmp_path):
    def chat(client,log,**kw):return SimpleNamespace(choices=[choice(i) for i in range(kw['n'])])
    monkeypatch.setattr(screen,'chat',chat)
    result=screen.run([(case(),png('a'))],object(),tmp_path/'one.jsonl',
                      max_requests=1,max_candidates=5,variants=['subgoal5'])
    assert result['reserved_requests']==1 and result['reserved_candidates']==5
    with pytest.raises(ValueError,match='requires baseline5'):
        screen.run([(case(),png('a'))],object(),tmp_path/'two.jsonl',inspection=True,variants=['subgoal5'])
