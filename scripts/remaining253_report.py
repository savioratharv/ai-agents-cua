"""Final frozen-method report. Reads saved evidence only; never launches compute."""
import hashlib
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
RUN = 'remaining253-devmethods-v1'
LABELS = {
    'dev_vote': 'Voting + plan + stall advice',
    'anirudh_checkpoint': 'Completion takeover + assistive checkpoints',
    'dev_done': 'Plan + stall advice + completion takeover',
}


def api_cost(row):
    stats = row.get('router') or {}
    cost = float(stats.get('opus_usd', 0))  # Already includes takeover cost.
    method = row.get('comparison_method', row['arm'])
    if method == 'dev_vote':
        cost += float(stats.get('attributed_plan_usd', 0))
    if method == 'anirudh_checkpoint' and stats.get('shared_plan_reused'):
        cost += float(stats.get('shared_plan_usd', 0))
    return cost


def summarize(rows):
    valid = [r for r in rows if r.get('status') == 'done']
    passes = sum(r['score'] >= 1 for r in valid)
    cost = sum(api_cost(r) for r in rows)
    return dict(attempts=len(rows), scored=len(valid), full_passes=passes,
                mean_score=sum(r['score'] for r in valid)/len(valid) if valid else None,
                api_usd=round(cost, 5),
                api_per_attempt=cost/len(rows) if rows else None,
                api_per_full_success=cost/passes if passes else None)


def lines(text):
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def main():
    out = ROOT/'results'/RUN
    new = [json.loads(p.read_text()) for p in out.glob('*/*/result.json')]
    tasks = {r['task'] for r in json.loads((ROOT/'tasks/remaining253.json').read_text())['tasks']}
    expected = {(t, arm, 1) for t in tasks for arm in LABELS}
    actual = {(r['task'], r['arm'], r['repeat']) for r in new}
    assert len(new) == len(actual) == 759 and actual == expected, 'Incomplete or duplicate coverage'
    dev_tasks = {r['task'] for r in json.loads((ROOT/'tasks/g4.json').read_text())['tasks']}
    assert len(dev_tasks) == 57 and not tasks & dev_tasks
    sources = {
        'dev_vote': ('plan_stall_vote', subprocess.check_output(
            ['git', 'show', 'f01f3f5:results/g4-vote60/summary.jsonl'], cwd=ROOT, text=True)),
        'anirudh_checkpoint': ('anirudh_checkpoint', (ROOT/'results/checkpoint-dev60-v1/summary.jsonl').read_text()),
        'dev_done': ('plan_stall_check', (ROOT/'results/g4-dev60/summary.jsonl').read_text()),
    }
    combined = [dict(r, comparison_method=r['arm'], comparison_stratum='remaining253') for r in new]
    hashes = {}
    for method, (source_arm, text) in sources.items():
        rows = [r for r in lines(text) if r['arm'] == source_arm and r['repeat'] == 1]
        assert len(rows) == 57 and {r['task'] for r in rows} == dev_tasks
        assert all(r['status'] == 'done' for r in rows)
        hashes[method] = hashlib.sha256(text.encode()).hexdigest()
        combined.extend(dict(r, comparison_method=method, comparison_stratum='reused_dev57') for r in rows)
    assert len(combined) == 930
    grouped = {a: {r['task']: r for r in combined if r['comparison_method'] == a} for a in LABELS}
    assert all(len(g) == 310 for g in grouped.values())
    common = set.intersection(*({t for t, r in g.items() if r['status'] == 'done'} for g in grouped.values()))
    heldout = {r['task'] if isinstance(r, dict) else r
               for r in json.loads((ROOT/'tasks/g5_heldout.json').read_text())['tasks']}
    report = dict(run=RUN, recorded_new=len(new), combined_attempts=len(combined),
        distinct_tasks=310, matched_scored_tasks=len(common), labels=LABELS,
        excluded_broken_task='30e3e107-1cfb-46ee-a755-2cd080d7ba6a',
        dev_source_sha256=hashes, dev_voting_source='f01f3f5',
        reused_repeat=1, second_dev_repeat_excluded=True,
        errors=[{'task': r['task'], 'method': r['comparison_method'], 'status': r['status']}
                for r in combined if r['status'] != 'done'],
        matched_full={}, new_attempts={}, heldout_matched={}, paired={})
    for a, g in grouped.items():
        report['matched_full'][a] = summarize([g[t] for t in sorted(common)])
        report['new_attempts'][a] = summarize([g[t] for t in sorted(tasks)])
        report['heldout_matched'][a] = summarize([g[t] for t in sorted(common & heldout)])
    for a, b in [('anirudh_checkpoint', 'dev_vote'), ('anirudh_checkpoint', 'dev_done')]:
        wins = sum(grouped[a][t]['score'] >= 1 > grouped[b][t]['score'] for t in common)
        losses = sum(grouped[b][t]['score'] >= 1 > grouped[a][t]['score'] for t in common)
        n = wins + losses
        p = min(1., 2*sum(math.comb(n, i) for i in range(min(wins, losses)+1))/2**n) if n else 1.
        report['paired'][a+'_vs_'+b] = dict(wins=wins, losses=losses, exact_mcnemar_p=p)
    paid = 0.
    unreadable_call_records = []
    for path in list(out.rglob('traj.jsonl')) + list(out.rglob('agent_error.json')):
        chunks = path.read_text().splitlines() if path.suffix == '.jsonl' else [path.read_text()]
        for number, chunk in enumerate(chunks, 1):
            if not chunk.strip():
                continue
            try:
                record = json.loads(chunk)
            except ValueError:
                unreadable_call_records.append({'path':str(path.relative_to(out)), 'record':number})
                continue  # A killed process can leave a partial last line; retain and disclose it.
            paid += sum(float(c.get('cost_usd', 0) or 0) for c in record.get('calls', []))
    report['logged_api_usd_including_archived_calls'] = round(paid, 5)
    report['unreadable_call_records'] = unreadable_call_records
    report['cost_notes'] = [
        'New-attempt API metrics include initial plan attribution, including reused checkpoint plans.',
        'Old dev voting plans were reused without recorded creation cost: combined API metrics are lower bounds.',
        'Use new_attempts for fresh-plan cost comparisons; GPU/AWS costs are separate.',
        'Logged API total includes archived interrupted calls; it is not a reconciled provider invoice.',
        'Accuracy uses the same scored tasks for all methods; evaluator errors are retained, not rerun or scored zero.',
    ]
    status_path = ROOT/'REMAINING253_STATUS.json'
    if status_path.exists():
        status = json.loads(status_path.read_text())
        if status.get('state') == 'completed':
            report['operations'] = status
    merged = ROOT/'results/full310-devmethods-v1'
    merged.mkdir(parents=True, exist_ok=True)
    (merged/'summary.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in sorted(
        combined, key=lambda r: (r['task'], r['comparison_method']))))
    (ROOT/'REMAINING253_RESULTS.json').write_text(json.dumps(report, indent=2)+'\n')
    table = ['# Frozen three-method continuation results', '',
        f'All 759 new attempts are recorded. Reusing dev repeat 1 gives 930 attempts over 310 distinct tasks. '
        f'The matched accuracy comparison contains {len(common)} tasks scored for all three methods.', '',
        '| Method | Matched mean score | Full passes | New-task API/attempt | New-task API/full success |',
        '|---|---:|---:|---:|---:|']
    for a, label in LABELS.items():
        full, fresh = report['matched_full'][a], report['new_attempts'][a]
        table.append(f"| {label} | {full['mean_score']:.1%} | {full['full_passes']}/{len(common)} | "
                     f"${fresh['api_per_attempt']:.3f} | ${fresh['api_per_full_success']:.3f} |")
    table += ['', 'Mean score includes partial credit; a full pass requires score 1. '
        'Cost columns cover the 253 new attempts per method, including recorded evaluation errors. '
        'They exclude interrupted-attempt overhead and infrastructure. The combined historical voting '
        'cost lacks original cached-plan creation charges, so it is not used for fresh-plan cost comparisons.', '',
        f'Logged API calls across sessions, including interrupted evidence: **${paid:.2f}**. '
        'This is not provider-reconciled billing. GPU and AWS charges are separate.', '',
        'The known broken evaluator excluded from the 311-task pool is '
        '`30e3e107-1cfb-46ee-a755-2cd080d7ba6a`. Other recorded evaluation errors are listed in the JSON report. '
        'The held-out stratum and paired full-pass comparisons are reported separately there. '
        'No method tuning occurred during this continuation.', '',
        'Reproduce from saved evidence with `python scripts/remaining253_report.py`. '
        'The merged summary preserves original run/arm fields and adds comparison method and stratum.', '']
    table += ['## Interpretation', '',
        'The checkpoint variant has the highest observed mean score and full-pass count. '
        'Voting remains the cheapest method. Against completion takeover without checkpoints, '
        'the checkpoint variant has 20 paired full-pass wins and 10 losses '
        '(two-sided exact McNemar p = 0.099); that full-pass difference is not conclusive at 0.05. '
        'Against voting it has 26 wins and 7 losses (p = 0.0013). '
        'These tests concern full passes, not partial-credit mean scores. '
        'No matched Opus-only full-set comparison was run.', '',
        '## Held-out stratum', '',
        '| Method | Matched tasks | Mean score | Full passes |',
        '|---|---:|---:|---:|']
    for a, label in LABELS.items():
        h = report['heldout_matched'][a]
        table.append(f"| {label} | {h['scored']} | {h['mean_score']:.1%} | {h['full_passes']} |")
    table += ['', 'The held-out set has 100 tasks; one recorded evaluator error leaves '
        '99 tasks scored by all methods. Its outcomes were not used to change the methods.', '']
    if 'operations' in report:
        table += ['## Execution and cleanup', '',
            'The final resumed session completed all 349 pending attempts with zero voids, '
            'agent errors or evaluator errors. The one evaluator error predates the resume. '
            'All 410 earlier results were retained. The controller OOM was fixed with persistent '
            'swap, without changing agent code.', '',
            'Both GPU containers are verified stopped and the controller-side AWS query found '
            'zero pending, running or stopping experiment workers. The controller accepted '
            'the shutdown command and became unreachable; its post-shutdown EC2 state could '
            'not be independently queried with local permissions. Raw screenshots remain '
            'on its retained EBS volume; compact evidence is synced locally.', '',
            'The two GPUs averaged about 90% utilization in the final session\'s minute samples, '
            'including startup and the final tail. GPU-only cost is estimated at $12.88 for '
            'that session and roughly $27.30 across the continuation sessions, using the '
            '[Modal L40S list rate](https://modal.com/pricing). CPU/RAM and AWS billing are '
            'separate and have not been reconciled. These infrastructure figures are estimates.', '',
            'The final runner budget counter was $52.75, including the conservative $30 prior '
            'reserve; it is not an additional charge or a provider invoice.', '']
    (ROOT/'REMAINING253_RESULTS.md').write_text('\n'.join(table))
    print(json.dumps({'recorded': len(new), 'matched_tasks':len(common),
                      'logged_api_usd':round(paid,5), 'matched_full':report['matched_full'],
                      'new_attempts':report['new_attempts']}, indent=2))


if __name__ == '__main__':
    main()
