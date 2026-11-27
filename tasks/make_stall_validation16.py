"""Freeze a dev-only validation subset without consulting outcomes or held-out data."""
import json
import random
from pathlib import Path
ROOT=Path(__file__).resolve().parent
excluded=set()
for name in ('vote_paired6.json','transition_guard_smoke4.json','takeover_smoke.json'):
    excluded.update(t['task'] for t in json.loads((ROOT/name).read_text())['tasks'])
pool=[t for t in json.loads((ROOT/'g4.json').read_text())['tasks'] if t['task'] not in excluded]
pool=sorted(pool,key=lambda t:t['task'])
random.Random(261127).shuffle(pool)
selected=[{k:t[k] for k in ('task','domain','instruction')} for t in pool[:16]]
assert len(selected)==16
out={'seed':261127,'size':16,'status':'awaiting verification of existing voting baseline coverage and exact plan provenance',
     'rule':'Seeded sample from G4 excluding vote_paired6, transition_guard_smoke4 and takeover_smoke; no outcome filtering; held-out set untouched.',
     'excluded_tasks':sorted(excluded),'tasks':selected}
(ROOT/'stall_validation16.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print('Frozen16tasks; excluded',len(excluded),'previous pilot task IDs')
