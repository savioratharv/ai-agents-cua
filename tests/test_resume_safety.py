import json
from pathlib import Path
import pytest

from harness.runner import Runner, Attempt, StageError, build_parser
from harness.llm import ModelUnavailable
from scripts.prepare_run_resume import prepare


def test_resume_preserves_completed_errors_caches_and_interrupted_evidence(tmp_path):
    root = tmp_path
    run = 'test'
    results = root/'results'/run
    tasks = root/'tasks.json'
    tasks.write_text(json.dumps({'tasks':[{'task':t,'domain':'fake'} for t in ['a','b','c']]}))
    for task in ['a','b','c']:
        path = results/task/'method-r1'
        path.mkdir(parents=True)
        (path/'traj.jsonl').write_text('original trajectory')
    for task, status in [('a','done'),('b','eval_error')]:
        (results/task/'method-r1/result.json').write_text(json.dumps({'status':status}))
    (results/'voting_plans').mkdir()
    (results/'voting_plans/plan.json').write_text('cached plan')
    (results/'summary.jsonl').write_text('preserved summary')
    (root/'logs').mkdir()
    (root/'logs/test.log').write_text('old runner INFO finished:')
    report = prepare(root,run,'resume1',tasks,['method'])
    assert report['completed_preserved'] == 2 and report['remaining'] == 1
    assert (results/'a/method-r1/result.json').exists()
    assert (results/'b/method-r1/result.json').exists()
    assert (results/'summary.jsonl').read_text() == 'preserved summary'
    assert (results/'voting_plans/plan.json').read_text() == 'cached plan'
    assert not (results/'c/method-r1').exists()
    assert (results/'resume_archive/resume1/interrupted/c/method-r1/traj.jsonl').read_text() == 'original trajectory'
    assert not (root/'logs/test.log').exists()
    assert (results/'resume_archive/resume1/test.log').exists()
    with pytest.raises(FileExistsError):
        prepare(root,run,'resume1',tasks,['method'])


def test_provider_budget_error_stops_without_requeue(tmp_path, monkeypatch):
    args = build_parser().parse_args(['--agent','stub','--run','x','--env','fake','--out',str(tmp_path)])
    r = Runner(args)
    r.out.mkdir(parents=True)
    r.q.put(Attempt('task','fake',1))
    def fail(*args):
        raise StageError('model',ModelUnavailable('429 budget_exceeded'))
    monkeypatch.setattr(r,'episode',fail)
    r.worker(0,'on-demand')
    assert r.stop.is_set() and r.q.empty()
    assert r.counts['void'] == 1
    assert not list(r.out.glob('*/*/result.json'))


def test_exhausted_cumulative_budget_cannot_start_model_or_workers(tmp_path, monkeypatch):
    args = build_parser().parse_args(['--agent','router','--run','x','--env','fake','--out',str(tmp_path),
                                    '--budget-usd','60','--prior-api-usd','60'])
    r = Runner(args)
    monkeypatch.setattr(r,'worker',lambda *a: pytest.fail('No worker may start'))
    with pytest.raises(ValueError,match='cumulative budget'):
        r.run()
    assert not r.out.exists()


def test_resume_seeds_shared_counter_before_any_dispatch(tmp_path,monkeypatch):
    from harness.opus_agent import SPEND
    monkeypatch.setitem(SPEND,'usd',0)
    tasks = tmp_path/'empty.json';tasks.write_text('{"tasks":[]}')
    args = build_parser().parse_args(['--agent','router','--run','x','--env','fake','--out',str(tmp_path),
        '--tasks',str(tasks),'--budget-usd','60','--prior-api-usd','20.35','--stagger','0'])
    Runner(args).run()
    assert SPEND['usd'] == 20.35
