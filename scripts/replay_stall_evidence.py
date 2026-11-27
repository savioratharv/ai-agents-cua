"""Replay saved screenshots/actions without model calls; no counterfactual outcome claims."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from harness.stall_evidence import StallEvidence
root=Path('results')/sys.argv[1]
for path in sorted(root.glob('*/*/traj.jsonl')):
    detector=StallEvidence();history=[];previous=path.parent/'step_0.png'
    triggered=[];actual=[];missing=0
    for line in path.read_text().splitlines():
        row=json.loads(line)
        if row['i']==0:
            if row['step']>1:
                if previous.exists():
                    why=detector.observe(previous.read_bytes(),history)
                    if why:triggered.append(row['step']-1)
                else:missing+=1
            response=json.loads(row['response'] or '{}')
            actual.extend(row['step']-1 for e in response.get('router',[]) if e.get('opus')=='advice')
            for c in response.get('calls',[]):
                if 'args' in c:
                    history.append(f"step {row['step']}: {c.get('name')}({json.dumps(c['args'],ensure_ascii=False)[:200]})")
        previous=path.parent/f"step_{row['step']}_{row['i']}.png"
    print(json.dumps({'task':path.parts[-3],'arm':path.parts[-2], 'actual_advice_steps':actual,
                      'guard_signal_steps':triggered,'missing_screens':missing}))
