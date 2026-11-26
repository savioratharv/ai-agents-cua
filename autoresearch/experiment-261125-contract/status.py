"""Local compact status; no network or paid calls."""
import json
from pathlib import Path
root=Path('results/contract-pilot-v2')
api=0; calls=0
for p in root.glob('*/*/traj.jsonl'):
    rows=[json.loads(x) for x in p.read_text().splitlines()]
    events=[]
    for r in rows:
        if r.get('i',0):continue
        o=json.loads(r.get('response') or '{}')
        for e in o.get('router',[]):
            if 'opus' in e:api+=e.get('usd',0);calls+=1
            if 'document_evidence' in e:events.append(e['document_evidence'])
    result=p.parent/'result.json'
    result=json.loads(result.read_text()) if result.exists() else {}
    print(p.parts[-3][:8],p.parts[-2], 'steps', rows[-1]['step'] if rows else 0,
          'status',result.get('status','running'),'score',result.get('score'), 'evidence',events)
print('Logged physical API',round(api,5),'calls',calls)
