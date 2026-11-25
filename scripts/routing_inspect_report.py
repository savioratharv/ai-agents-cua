"""Offline snapshot of the routing diagnostic; never reads prompts into its output.

Costs are recorded usage estimates, not invoices. Missing/live trajectory tails are
explicitly incomplete. Router stats and trajectory call costs are alternatives,
never added together. Shared plans are charged to each standalone method.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ('holo_guarded', 'holo_probe', 'holo_inspect')


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def read_rows(path, warnings):
    if not path.exists():
        return []
    rows = []
    for index, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            warnings.append(f'{path.name}: unreadable row {index} (possibly live sync tail)')
    return rows


def trajectory_cost(directory, warnings):
    # Duplicate serialized rows may occur in copied evidence; retain one row per
    # step/action position. Equal-valued independent API calls are NOT deduplicated.
    rows = read_rows(directory / 'traj.jsonl', warnings)
    unique = {(row.get('step'), row.get('i', 0)): row for row in rows}
    calls = [call for row in unique.values() for call in row.get('calls', [])
             if call.get('who') == 'opus']
    error = read_json(directory / 'agent_error.json')
    calls += [call for call in error.get('calls', []) if call.get('who') == 'opus']
    events = list(error.get('events', []))
    for row in unique.values():
        response = row.get('response')
        if isinstance(response, str):
            try:
                response = json.loads(response)
            except json.JSONDecodeError:
                continue
        if isinstance(response, dict):
            events.extend(response.get('router', []))
    return {
        'trajectory_api_usd': round(sum(c.get('cost_usd', 0) for c in calls), 6),
        'trajectory_opus_calls': len(calls),
        'trajectory_rows': len(unique),
        'duplicate_trajectory_rows': len(rows) - len(unique),
        'trajectory_plan_api_usd': round(sum(event.get('usd', 0) for event in events
                                             if event.get('opus') == 'plan'), 6),
    }, error


def build_report(run, manifest, baseline):
    warnings = []
    tasks = [row['task'] for row in read_json(manifest)['tasks']]
    selected = set(tasks)
    config = read_json(run / 'run.json')
    arms = config.get('arms', list(ARMS))
    summary = read_rows(run / 'summary.jsonl', warnings)
    records = {}
    duplicates = 0
    for row in summary:
        key = (row.get('task'), row.get('arm'), row.get('repeat'))
        if key in records:
            duplicates += 1
        records[key] = row
    attempts = []
    for arm in arms:
        for task in tasks:
            directory = run / task / f'{arm}-r1'
            result = read_json(directory / 'result.json') or records.get((task, arm, 1), {})
            ledger, error = trajectory_cost(directory, warnings)
            stats = result.get('router') or error.get('router') or {}
            status = result.get('status', 'incomplete')
            terminal = bool(result)
            recorded = stats.get('opus_usd')
            physical = max(ledger['trajectory_api_usd'], recorded or 0)
            # A final/agent-error stats snapshot records whether this attempt reused
            # a shared plan; in-flight attempts without stats cannot be normalized.
            standalone = (recorded + (stats.get('shared_plan_usd', 0)
                          if stats.get('shared_plan_reused') else 0)) if recorded is not None else None
            attempts.append({
                'task': task, 'arm': arm, 'repeat': 1, 'status': status,
                'terminal_record': terminal, 'score': result.get('score'),
                'success': status == 'done' and (result.get('score') or 0) >= 1,
                'steps': result.get('steps', ledger['trajectory_rows']),
                **ledger, 'stats_api_usd': recorded,
                'physical_api_usd_lower_bound': round(physical, 6),
                'standalone_api_usd_known': standalone,
                'shared_plan_reused': bool(stats.get('shared_plan_reused')),
                'shared_plan_usd': stats.get('shared_plan_usd'),
                'recorded_paid_plan_api_usd': max(ledger['trajectory_plan_api_usd'],
                    (stats.get('shared_plan_usd', 0) or 0) if not stats.get('shared_plan_reused') else 0),
                'takeovers': stats.get('takeovers'), 'repair_actions': stats.get('repair_actions'),
                'holo_missing': stats.get('holo_missing'),
                'inspection_actions': stats.get('inspection_actions'),
            })
    # A plan is paid and cached BEFORE Holo returns its first action. Its cost
    # may therefore be absent from both trajectory and final stats snapshots.
    # Reconcile per task seed so cached and already-logged plan copies count once.
    cached_plans = []
    seed_key = config.get('seed_key') or config.get('run') or run.name
    stems = {f"{int(hashlib.sha256(f'{seed_key}/{task}/1'.encode()).hexdigest()[:8], 16)}-{config.get('max_steps', 60)}": task
             for task in tasks}
    for path in sorted((run / 'shared_plans').glob('*.json')):
        cached = read_json(path)
        cost = cached.get('usd', 0)
        task = stems.get(path.stem)
        recorded = sum(row['recorded_paid_plan_api_usd'] for row in attempts if row['task'] == task)
        cached_plans.append({'task': task, 'api_usd': cost,
                             'additional_unattributed_api_usd': round(max(0, cost - recorded), 6)})
    cached_extra = sum(plan['additional_unattributed_api_usd'] for plan in cached_plans)
    prior = {}
    for row in read_rows(baseline / 'summary.jsonl', warnings):
        if row.get('task') in selected and row.get('repeat') == 1 and row.get('arm') == 'plan_stall':
            prior[row['task']] = row
    baseline_successes = sum(r.get('status') == 'done' and (r.get('score') or 0) >= 1 for r in prior.values())
    baseline_cost = sum(r.get('router', {}).get('opus_usd', 0) for r in prior.values())
    by_arm = {}
    for arm in arms:
        rows = [r for r in attempts if r['arm'] == arm]
        successes = sum(r['success'] for r in rows)
        standalone = sum(r['standalone_api_usd_known'] or 0 for r in rows)
        paired = [r for r in rows if r['status'] == 'done' and prior.get(r['task'], {}).get('status') == 'done']
        by_arm[arm] = {
            'expected': len(tasks), 'terminal': sum(r['terminal_record'] for r in rows),
            'scored': sum(r['status'] == 'done' for r in rows), 'successes': successes,
            'status_counts': dict(Counter(r['status'] for r in rows)),
            'incomplete': any(not r['terminal_record'] for r in rows),
            'trajectory_api_usd': round(sum(r['trajectory_api_usd'] for r in rows), 6),
            'physical_api_usd_lower_bound': round(sum(r['physical_api_usd_lower_bound'] for r in rows), 6),
            'standalone_api_usd_known': round(standalone, 6),
            'standalone_cost_missing_attempts': sum(r['standalone_api_usd_known'] is None for r in rows),
            'provisional_standalone_api_per_success': round(standalone / successes, 6) if successes else None,
            'paired_scored_n': len(paired),
            'wins_vs_baseline': sum(r['success'] and prior[r['task']]['score'] < 1 for r in paired),
            'losses_vs_baseline': sum(not r['success'] and prior[r['task']]['score'] >= 1 for r in paired),
        }
    return {
        'run': run.name, 'incomplete': any(not r['terminal_record'] for r in attempts),
        'expected_attempts': len(attempts), 'arms': by_arm,
        'physical_api_usd_lower_bound': round(sum(r['physical_api_usd_lower_bound'] for r in attempts) + cached_extra, 6),
        'cached_plans': cached_plans,
        'cached_plan_api_usd_not_yet_attributed_to_arm': round(cached_extra, 6),
        'baseline': {'run': baseline.name, 'arm': 'plan_stall', 'repeat': 1,
                     'expected': len(tasks), 'recorded': len(prior),
                     'status_counts': dict(Counter(r.get('status') for r in prior.values())),
                     'successes': baseline_successes, 'api_usd': round(baseline_cost, 6),
                     'api_per_success': round(baseline_cost / baseline_successes, 6) if baseline_successes else None},
        'attempts': attempts,
        'void_events': len(read_rows(run / 'voids.jsonl', warnings)),
        'duplicate_summary_rows': duplicates, 'warnings': warnings,
        'caveats': [
            'Outcome-informed eight-task development diagnostic; not held out or representative.',
            'Incomplete means missing final result records, not zero task scores. Errors remain separate from scored failures.',
            'Shared plans are charged to each standalone arm; physical cost counts recorded calls once, never sums trajectory and stats copies.',
            'Paid cached plans are included in the run total even before the first trajectory; unattributed cache spend is not assigned to an arm.',
            'Physical totals are lower bounds while running or when failed/void attempts lost unsaved calls. API usage estimates are not invoice totals.',
            'Known standalone costs may omit in-flight or unrecorded spend; provisional cost per success is not a final comparison.',
            'AWS and Modal GPU costs are excluded and must be reported separately.',
            'Reused historical baseline differs in time and planning protocol; paired descriptive comparisons do not establish causality.',
        ],
    }


def markdown(report):
    lines = [f"# {report['run']} — {'INCOMPLETE snapshot' if report['incomplete'] else 'all expected results recorded'}", '',
             '| Arm | Scored | Successes | Incomplete | Known standalone API $ | Physical API $ lower bound |',
             '|---|---:|---:|---:|---:|---:|']
    for arm, values in report['arms'].items():
        lines.append(f"| {arm} | {values['scored']}/{values['expected']} | {values['successes']} | {values['expected']-values['terminal']} | {values['standalone_api_usd_known']:.5f} | {values['physical_api_usd_lower_bound']:.5f} |")
    b = report['baseline']
    lines += ['', f"Run physical API lower bound: ${report['physical_api_usd_lower_bound']:.5f}, including ${report['cached_plan_api_usd_not_yet_attributed_to_arm']:.5f} in paid cached plans not yet attributed to an arm.",
              '', f"Historical plan_stall repeat 1: {b['successes']}/{b['expected']} successes; ${b['api_usd']:.5f} API.", '', '```json', json.dumps({'statuses': {a: v['status_counts'] for a, v in report['arms'].items()}, 'void_events': report['void_events'], 'warnings': report['warnings']}, indent=2), '```', '']
    lines += ['- ' + caveat for caveat in report['caveats']]
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', nargs='?', type=Path, default=ROOT / 'results/routing-inspect-v1')
    parser.add_argument('--manifest', type=Path, default=ROOT / 'tasks/routing_inspect_pilot.json')
    parser.add_argument('--baseline', type=Path, default=ROOT / 'results/g4-gap60')
    parser.add_argument('--format', choices=['json', 'markdown'], default='json')
    args = parser.parse_args()
    report = build_report(args.run, args.manifest, args.baseline)
    print(markdown(report) if args.format == 'markdown' else json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
