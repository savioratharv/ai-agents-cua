"""Extend the frozen four-task pilot with two seeded, outcome-independent G4 tasks."""
import json
import random
from pathlib import Path
root = Path(__file__).resolve().parent
selected = json.loads((root / 'checkpoint_pilot.json').read_text())['tasks']
seen = {t['task'] for t in selected}
source = json.loads((root / 'g4.json').read_text())['tasks']
rng = random.Random(20261125)
for domain in ('libreoffice_calc', 'libreoffice_writer'):
    pool = sorted((t for t in source if t['domain'] == domain and not t.get('infeasible') and t['task'] not in seen), key=lambda t: t['task'])
    t = rng.choice(pool)
    selected.append({'task': t['task'], 'domain': t['domain']})
(root / 'takeover_smoke.json').write_text(json.dumps({'rule': 'Original four checkpoint pilot tasks plus one feasible G4 Calc and Writer task each, sampled from remaining tasks with seed 20261125 without reading outcomes. Development diagnostic only.', 'tasks': selected}, indent=2) + '\n')
