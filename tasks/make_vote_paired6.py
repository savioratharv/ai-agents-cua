"""Outcome-blind, domain-stratified six-task follow-up excluding prior smoke tasks."""
import json
import random
from pathlib import Path
ROOT = Path(__file__).resolve().parent
rng = random.Random(261127)
old = {x['task'] for x in json.loads((ROOT/'transition_guard_smoke4.json').read_text())['tasks']}
rows = json.loads((ROOT/'g4.json').read_text())['tasks']
groups = {}
for r in rows:
    if r['task'] not in old:
        groups.setdefault(r['domain'], []).append(r)
domains = sorted(rng.sample(sorted(groups), 6))
picked = [rng.choice(sorted(groups[d], key=lambda r:r['task'])) for d in domains]
result = {'seed':261127, 'size':6, 'rule':'One task per six seeded sampled domains from G4; excludes all four prior smoke tasks; no filtering by outcomes. Both arms repeat1 seedg4 share full Opus plans.', 'tasks':[{k:r[k] for k in ('task','domain','instruction')} for r in picked]}
(ROOT/'vote_paired6.json').write_text(json.dumps(result,indent=2)+'\n')
print('\n'.join(r['domain']+' '+r['task'] for r in picked))
