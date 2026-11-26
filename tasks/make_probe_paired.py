"""The exact eight previous pilot task IDs, now repeated twice for every arm."""
import json
from pathlib import Path
root = Path(__file__).resolve().parent
original = json.loads((root / 'routing_inspect_pilot.json').read_text())
tasks = [dict(task=t['task'], domain=t['domain'], repeats=[1, 2]) for t in original['tasks']]
(root / 'probe_paired.json').write_text(json.dumps({
    'rule': 'Exact same eight outcome-selected pilot development tasks, two repeats, three arms; no new selection or held-out tasks. Not representative of full G4.',
    'tasks': tasks}, indent=2) + '\n')
