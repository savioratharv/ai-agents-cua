"""Matched same-task comparison; cost logs include native Opus calls without `who`."""
import argparse
from collections import Counter
import hashlib
import itertools
import json
import math
from pathlib import Path
import random

ARMS = ('holo_probe', 'paired_stall', 'paired_check')


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def lines(path):
    out = []
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass  # live tail; final validation checks completion separately
    return out


def paired(a, b):
    keys = sorted(a.keys() & b.keys())
    diffs = {k: int(a[k]['score'] >= 1) - int(b[k]['score'] >= 1) for k in keys}
    win, loss = sum(v > 0 for v in diffs.values()), sum(v < 0 for v in diffs.values())
    n = win + loss
    p = min(1., 2 * sum(math.comb(n, k) for k in range(min(win, loss)+1))/2**n) if n else 1.
    tasks = sorted({k[0] for k in keys})
    rng = random.Random(261125)
    boot = []
    for _ in range(10000 if tasks else 0):
        sample = rng.choices(tasks, k=len(tasks))
        values = [d for t in sample for k, d in diffs.items() if k[0] == t]
        boot.append(sum(values)/len(values))
    boot.sort()
    # Task-level sign-flip also respects clustering when repeats disagree.
    task_sums = [sum(d for k, d in diffs.items() if k[0] == t) for t in tasks]
    observed = abs(sum(task_sums))
    perm = [abs(sum(s*v for s,v in zip(signs,task_sums)))
            for signs in itertools.product((-1,1), repeat=len(tasks))]
    return {'paired_attempts': len(keys), 'task_clusters': len(tasks), 'a_only_pass': win,
            'b_only_pass': loss, 'pass_rate_difference': sum(diffs.values())/len(keys) if keys else None,
            'mcnemar_exact_p_attempts_not_independent': p,
            'task_sign_flip_p': sum(v >= observed for v in perm)/len(perm) if keys else None,
            'task_bootstrap_95ci': [boot[249], boot[9749]] if boot else None}


def build(root, manifest):
    config = read(root/'run.json')
    rows = {(r['task'], r['arm'], r['repeat']): r for r in lines(root/'summary.jsonl')}
    attempts, seen_plan_cost = [], Counter()
    physical = 0.
    paid_calls = 0
    for item in read(manifest)['tasks']:
        for repeat in item['repeats']:
            seed = int(hashlib.sha256(f"{config.get('seed_key','g4')}/{item['task']}/{repeat}".encode()).hexdigest()[:8],16)
            stem = f"{seed}-{config.get('max_steps',60)}"
            for arm in ARMS:
                directory = root/item['task']/f'{arm}-r{repeat}'
                row = read(directory/'result.json') or rows.get((item['task'],arm,repeat),{})
                error = read(directory/'agent_error.json')
                stats = row.get('router') or error.get('router') or {}
                traj = {(t.get('step'),t.get('i',0)): t for t in lines(directory/'traj.jsonl')}
                calls = [c for t in traj.values() for c in t.get('calls',[]) if 'cost_usd' in c]
                calls += [c for c in error.get('calls',[]) if 'cost_usd' in c]
                paid_calls += len(calls)
                logged = sum(c['cost_usd'] for c in calls)
                physical += max(logged, stats.get('opus_usd',0))
                events = list(error.get('events',[]))
                for t in traj.values():
                    try:
                        events.extend(json.loads(t.get('response') or '{}').get('router',[]))
                    except (ValueError,TypeError):
                        pass
                paid_plan = sum(e.get('usd',0) for e in events if e.get('opus') == 'plan')
                if stats and not stats.get('shared_plan_reused'):
                    paid_plan = max(paid_plan, stats.get('shared_plan_usd',0))
                seen_plan_cost[stem] += paid_plan
                standalone = stats.get('opus_usd')
                if standalone is not None and stats.get('shared_plan_reused'):
                    standalone += stats.get('shared_plan_usd',0)
                attempts.append({'task':item['task'], 'repeat':repeat, 'arm':arm,
                    'status':row.get('status','incomplete'), 'score':row.get('score'),
                    'end':row.get('end'), 'steps':row.get('steps',len(traj)),
                    'standalone_api_usd':round(standalone,5) if standalone is not None else None,
                    'logged_api_usd':round(logged,5), 'paid_calls':len(calls),
                    'plan_api_usd':stats.get('shared_plan_usd'),
                    'repair_api_usd':round(sum(e.get('usd',0) for e in events if e.get('opus') == 'repair'),5),
                    'advice_api_usd':round(sum(e.get('usd',0) for e in events if e.get('opus') == 'advice'),5),
                    'takeover_api_usd':stats.get('takeover_usd',0),
                    'takeover_steps':stats.get('takeover_steps',stats.get('repair_actions',0)),
                    'takeover_verdict':stats.get('takeover_verdict'),
                    'stats':stats})
    # A completed cache write can precede the first logged Holo action.
    extra = sum(max(0,read(p).get('usd',0)-seen_plan_cost[p.stem]) for p in (root/'shared_plans').glob('*.json'))
    summaries, completed = {}, {}
    for arm in ARMS:
        rs = [r for r in attempts if r['arm'] == arm]
        scored = [r for r in rs if r['status']=='done' and isinstance(r['score'],(int,float))]
        completed[arm] = {(r['task'],r['repeat']):r for r in scored}
        passes = sum(r['score']>=1 for r in scored)
        cost = sum(r['standalone_api_usd'] or 0 for r in scored)
        summaries[arm] = {'expected':len(rs), 'scored':len(scored), 'passes':passes,
            'mean_score':sum(r['score'] for r in scored)/len(scored) if scored else None,
            'standalone_api_usd_scored':round(cost,5),
            'api_per_success_scored':round(cost/passes,5) if passes else None,
            'mean_steps_scored':round(sum(r['steps'] for r in scored)/len(scored),2) if scored else None,
            'probe_repair_calls':sum(r['stats'].get('repair_calls',0) for r in scored),
            'native_takeover_calls':sum(r['stats'].get('takeover_steps',0) for r in scored),
            'holo_missing_reports':sum(r['stats'].get('holo_missing',0) for r in scored),
            'statuses':dict(Counter(r['status'] for r in rs))}
    common = set.intersection(*(set(x) for x in completed.values()))
    return {'arms':summaries,'all_arm_common_completed':len(common),
            'physical_api_usd_lower_bound':round(physical+extra,5), 'logged_paid_calls':paid_calls,
            'cached_plan_unlogged_usd':round(extra,5),
            'paired':{f'{a}_vs_{b}':paired(completed[a],completed[b]) for a,b in itertools.combinations(ARMS,2)},
            'attempts':attempts}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path)
    p.add_argument('--manifest',type=Path,default=Path('tasks/probe_paired.json'))
    args=p.parse_args()
    print(json.dumps(build(args.run,args.manifest),indent=2))
