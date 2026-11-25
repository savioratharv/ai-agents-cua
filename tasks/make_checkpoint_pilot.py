"""Freeze a small dev pilot without inspecting held-out tasks or evaluator data."""
import json
import random
from pathlib import Path
root=Path(__file__).resolve().parent
source=json.loads((root/'g4.json').read_text())['tasks']
rng=random.Random(20261124)
selected=[]
for domain in ('libreoffice_calc','libreoffice_writer'):
    pool=sorted((t for t in source if t['domain']==domain and not t.get('infeasible')),key=lambda t:t['task'])
    for t in rng.sample(pool,2):
        selected.append({'task':t['task'],'domain':t['domain']})
(root/'checkpoint_pilot.json').write_text(json.dumps({'rule':'Seed 20261124: two feasible G4 development tasks each from Calc and Writer; no selection by outcomes within domain. Diagnostic only, not held-out.','tasks':selected},indent=2)+'\n')
