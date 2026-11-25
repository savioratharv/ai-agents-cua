"""Paired diagnostic report; uses recorded outcomes only, never feeds them to agents."""
import argparse
import json
import math
import random
from collections import defaultdict
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('run',type=Path)
p.add_argument('--treatment', default='checkpoint')
a=p.parse_args()
rows=[json.loads(line) for line in (a.run/'summary.jsonl').read_text().splitlines() if line.strip()]
by_arm=defaultdict(list)
for row in rows:
    by_arm[row['arm']].append(row)
out={'attempts_recorded':len(rows),'treatment':a.treatment,'arms':{}}
for arm,items in by_arm.items():
    valid=[r for r in items if r.get('status')=='done']
    routers=[r.get('router',{}) or {} for r in items]
    out['arms'][arm]={'scored':len(valid),'successes':sum(r.get('score',0)>=1 for r in valid),
      'errors':sum(r.get('status')!='done' for r in items),
      'steps':sum(r.get('steps',0) for r in valid),
      'physical_api_usd':round(sum(r.get('opus_usd',0) for r in routers),5),
      'standalone_api_usd':round(sum(r.get('opus_usd',0)+ (r.get('shared_plan_usd',0) if r.get('shared_plan_reused') else 0) for r in routers),5),
      'checkpoint_checks':sum(r.get('checkpoint_checks',0) for r in routers),
      'checkpoint_unknown':sum(r.get('checkpoint_unknown',0) for r in routers),
      'holo_checks':sum(r.get('holo_checks',0) for r in routers),
      'holo_missing':sum(r.get('holo_missing',0) for r in routers),
      'holo_not_met':sum(r.get('holo_not_met',0) for r in routers),
      'holo_uncertain':sum(r.get('holo_uncertain',0) for r in routers),
      'repair_actions':sum(r.get('repair_actions',0) for r in routers),
      'takeovers':sum(r.get('takeovers',0) for r in routers),
      'handoffs':sum(r.get('handoffs',0) for r in routers),
      'repair_invalid':sum(r.get('repair_invalid',0) for r in routers),
      'advice_interventions':sum(r.get('advice',0) for r in routers)}
pairs=defaultdict(dict)
for r in rows:
    if r.get('status')=='done':pairs[(r['task'],r['repeat'])][r['arm']]=r.get('score',0)>=1
complete=[v for v in pairs.values() if a.treatment in v and 'plan_stall' in v]
out['paired']={'n':len(complete),'checkpoint_only_wins':sum(v[a.treatment] and not v['plan_stall'] for v in complete),
               'plan_stall_only_wins':sum(v['plan_stall'] and not v[a.treatment] for v in complete)}
if complete:
    diffs=[int(v[a.treatment])-int(v['plan_stall']) for v in complete]
    wins=sum(d==1 for d in diffs); losses=sum(d==-1 for d in diffs)
    discordant=wins+losses
    pvalue=min(1.0,2*sum(math.comb(discordant,k) for k in range(min(wins,losses)+1))/2**discordant) if discordant else 1.0
    rng=random.Random(20261124)
    boots=sorted(sum(rng.choice(diffs) for _ in diffs)/len(diffs) for _ in range(10000))
    out['paired'].update(success_difference=sum(diffs)/len(diffs),mcnemar_exact_p=pvalue,
                         task_bootstrap_95_ci=[boots[249],boots[9749]])
out['gap_closed']=None
out['caveat']='Small development diagnostic; bootstrap is especially unreliable with such a small task set. No evidence of non-inferiority or novelty. No matched base/Opus arms for gap-closed. GPU/AWS and initialization costs must be reported separately.'

print(json.dumps(out,indent=2))
