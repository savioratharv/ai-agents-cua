"""Paired diagnostic report; uses recorded outcomes only, never feeds them to agents."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('run',type=Path)
a=p.parse_args()
rows=[json.loads(line) for line in (a.run/'summary.jsonl').read_text().splitlines() if line.strip()]
by_arm=defaultdict(list)
for row in rows:
    by_arm[row['arm']].append(row)
out={'attempts_recorded':len(rows),'arms':{}}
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
      'advice_interventions':sum(r.get('advice',0) for r in routers)}
pairs=defaultdict(dict)
for r in rows:
    if r.get('status')=='done':pairs[(r['task'],r['repeat'])][r['arm']]=r.get('score',0)>=1
complete=[v for v in pairs.values() if 'checkpoint' in v and 'plan_stall' in v]
out['paired']={'n':len(complete),'checkpoint_only_wins':sum(v['checkpoint'] and not v['plan_stall'] for v in complete),
               'plan_stall_only_wins':sum(v['plan_stall'] and not v['checkpoint'] for v in complete)}
out['caveat']='Small development diagnostic, not evidence of non-inferiority or novelty. GPU/AWS and initialization costs must be reported separately.'
print(json.dumps(out,indent=2))
