"""Reproducible full G4 comparison, including shared plan attribution."""
import json
import subprocess
from collections import defaultdict
from pathlib import Path
import numpy as np

root=Path('results/checkpoint-dev60-v1')
new=[json.loads(p.read_text()) for p in root.glob('*/*/result.json')]
base=[json.loads(l) for l in Path('results/g4-dev60/summary.jsonl').read_text().splitlines()]
esc=[json.loads(l) for l in subprocess.check_output(['git','show','origin/anirudh/stall-handoff:results/g4-esc60/summary.jsonl'],text=True).splitlines()]
expected={(t['task'],r) for t in json.loads(Path('tasks/g4.json').read_text())['tasks'] for r in (1,2)}
arms=defaultdict(dict)
for r in base+esc+new:
 if r['arm'] not in ('plan_stall','plan_stall_check','plan_stall_escalate','anirudh_checkpoint','anirudh_checkpoint_context'): continue
 if r.get('status')!='done': continue
 key=(r['task'],r['repeat'])
 if key not in expected: continue
 assert key not in arms[r['arm']],(r['arm'],key)
 arms[r['arm']][key]=r
summaries={}
for arm,rows in arms.items():
 assert set(rows)==expected,(arm,len(rows))
 rs=list(rows.values());passed=sum(r['score']>=1 for r in rs)
 paid=sum(r.get('router',{}).get('opus_usd',0) for r in rs)
 attributed=paid+sum(r.get('router',{}).get('shared_plan_usd',0) for r in rs if r.get('router',{}).get('shared_plan_reused'))
 summaries[arm]={'n':len(rs),'passes':passed,'mean_score':sum(r['score'] for r in rs)/len(rs),'api':round(attributed,5),'actual_paid':round(paid,5),'api_per_success':round(attributed/passed,5),'advice_calls':sum(r.get('router',{}).get('advice',0) for r in rs),'takeover_calls':sum(r.get('router',{}).get('takeover_steps',0) for r in rs),'takeover_usd':round(sum(r.get('router',{}).get('takeover_usd',0) for r in rs),5),'enriched':sum(r.get('router',{}).get('checkpoint_advice',0) for r in rs)}
paired={};tasks=sorted({t for t,r in expected})
for a in ('anirudh_checkpoint','anirudh_checkpoint_context'):
 for b in ('plan_stall','plan_stall_check','plan_stall_escalate'):
  diffs=np.array([[int(arms[a][(t,r)]['score']>=1)-int(arms[b][(t,r)]['score']>=1) for r in (1,2)] for t in tasks])
  rng=np.random.default_rng(261127)
  boot=diffs[rng.integers(0,len(tasks),size=(10000,len(tasks)))].mean(axis=(1,2))
  paired[a+'_vs_'+b]={'wins':int((diffs>0).sum()),'losses':int((diffs<0).sum()),'difference':float(diffs.mean()),'task_bootstrap_95ci':np.quantile(boot,[.025,.975]).tolist()}
samples=[]
for l in (root/'gpu_utilization.jsonl').read_text().splitlines():
 d=json.loads(l)
 if d.get('returncode')==0:
  try:samples.append(float(d['sample'].split(',')[0]))
  except (ValueError,KeyError):pass
report={'arms':summaries,'paired':paired,'actual_new_api':round(sum(r.get('router',{}).get('opus_usd',0) for r in new),5),'gpu_samples':{'n':len(samples),'mean_utilization':float(np.mean(samples)),'median_utilization':float(np.median(samples)),'fraction_at_100':sum(x==100 for x in samples)/len(samples)}}
Path('CHECKPOINT_FULL_RESULTS.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
