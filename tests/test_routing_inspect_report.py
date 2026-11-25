"""Offline reporting includes incomplete/error spend without double-counting copies."""
import importlib.util
import json
from pathlib import Path


def module():
    spec = importlib.util.spec_from_file_location('routing_report', Path(__file__).resolve().parents[1] / 'scripts/routing_inspect_report.py')
    report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    return report


def put(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))


def test_shared_plan_error_and_live_call_accounting(tmp_path):
    report = module()
    run, baseline = tmp_path / 'run', tmp_path / 'baseline'
    manifest = tmp_path / 'tasks.json'
    put(manifest, {'tasks': [{'task': 't1'}]})
    put(run / 'run.json', {'arms': ['holo_guarded', 'holo_probe', 'holo_inspect']})
    success = {'task': 't1', 'arm': 'holo_guarded', 'repeat': 1, 'status': 'done', 'score': 1,
               'router': {'opus_usd': .2, 'shared_plan_usd': .1}}
    put(run / 't1/holo_guarded-r1/result.json', success)
    (run / 'summary.jsonl').write_text(json.dumps(success) + '\n' + json.dumps(success) + '\n')
    put(run / 't1/holo_probe-r1/result.json', {'status': 'eval_error', 'score': None,
        'router': {'opus_usd': .1, 'shared_plan_usd': .1, 'shared_plan_reused': 1}})
    call = {'step': 1, 'i': 0, 'calls': [{'who': 'opus', 'cost_usd': .05}, {'who': 'opus', 'cost_usd': .05}]}
    live = run / 't1/holo_inspect-r1/traj.jsonl'
    live.parent.mkdir(parents=True)
    live.write_text(json.dumps(call) + '\n' + json.dumps(call) + '\n' + '{')
    baseline.mkdir()
    (baseline / 'summary.jsonl').write_text(json.dumps({**success, 'arm': 'plan_stall'}))
    out = report.build_report(run, manifest, baseline)
    assert out['incomplete'] is True
    assert out['physical_api_usd_lower_bound'] == .4
    assert out['arms']['holo_guarded']['standalone_api_usd_known'] == .2
    assert out['arms']['holo_probe']['standalone_api_usd_known'] == .2
    assert out['arms']['holo_probe']['status_counts'] == {'eval_error': 1}
    assert out['arms']['holo_inspect']['standalone_cost_missing_attempts'] == 1
    assert out['attempts'][2]['trajectory_opus_calls'] == 2  # equal-cost distinct calls retained
    assert out['attempts'][2]['duplicate_trajectory_rows'] == 1
    assert out['duplicate_summary_rows'] == 1
    assert out['warnings']
    assert 'INCOMPLETE' in report.markdown(out)


def test_paid_cached_plan_before_trajectory_then_deduplicated(tmp_path):
    import hashlib
    report = module()
    run, baseline, manifest = tmp_path / 'run', tmp_path / 'baseline', tmp_path / 'tasks.json'
    put(manifest, {'tasks': [{'task': 't1'}]})
    put(run / 'run.json', {'arms': ['holo_guarded', 'holo_probe'], 'seed_key': 'g4', 'max_steps': 60})
    seed = int(hashlib.sha256(b'g4/t1/1').hexdigest()[:8], 16)
    put(run / f'shared_plans/{seed}-60.json', {'instruction': 'private prompt', 'plan': 'private plan', 'usd': .125})
    out = report.build_report(run, manifest, baseline)
    assert out['physical_api_usd_lower_bound'] == .125
    assert out['cached_plan_api_usd_not_yet_attributed_to_arm'] == .125
    assert 'private' not in json.dumps(out)
    directory = run / 't1/holo_guarded-r1'
    directory.mkdir(parents=True)
    (directory / 'traj.jsonl').write_text(json.dumps({'step': 1, 'i': 0,
        'calls': [{'who': 'opus', 'cost_usd': .125}],
        'response': json.dumps({'router': [{'opus': 'plan', 'usd': .125, 'reply': 'private plan'}]})}) + '\n')
    out = report.build_report(run, manifest, baseline)
    assert out['physical_api_usd_lower_bound'] == .125
    assert out['cached_plan_api_usd_not_yet_attributed_to_arm'] == 0
    put(directory / 'result.json', {'status': 'done', 'score': 1,
        'router': {'opus_usd': .125, 'shared_plan_usd': .125}})
    put(run / 't1/holo_probe-r1/result.json', {'status': 'done', 'score': 0,
        'router': {'opus_usd': 0, 'shared_plan_usd': .125, 'shared_plan_reused': 1}})
    out = report.build_report(run, manifest, baseline)
    assert out['physical_api_usd_lower_bound'] == .125
    assert sum(a['standalone_api_usd_known'] for a in out['arms'].values()) == .25
    assert out['incomplete'] is False
