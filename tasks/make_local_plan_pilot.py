"""Freeze an eight-domain planning pilot without selecting on outcome scores."""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = 261126
# This task informed the manually written scaffold; keep it outside this pilot.
EXCLUDED = {'d68204bf-11c1-4b13-b48b-d303c73d4bf6'}

def main():
    source = json.loads((ROOT / 'g4.json').read_text())['tasks']
    by_domain = {}
    for task in source:
        if task['task'] not in EXCLUDED:
            by_domain.setdefault(task['domain'], []).append(task)
    rng = random.Random(SEED)
    domains = sorted(rng.sample(sorted(by_domain), min(8, len(by_domain))))
    selected = []
    for domain in domains:
        task = rng.choice(sorted(by_domain[domain], key=lambda t: t['task']))
        # Preserve only runner inputs, never historical outcome labels.
        selected.append({k: task[k] for k in ('task', 'domain', 'instruction')})
    result = {'rule': 'One task per seeded sampled domain from G4; no outcome selection; excludes scaffold source task.',
              'seed': SEED, 'size': len(selected), 'tasks': selected}
    (ROOT / 'local_plan_pilot.json').write_text(json.dumps(result, indent=2) + '\n')

if __name__ == '__main__':
    main()
