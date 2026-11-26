"""Frozen four-task mechanism pilot; no held-out tasks or evaluator access."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent
prefixes = ('347ef137', 'adf5e2c3', '9ec204e4', '986fc832')
source = json.loads((ROOT / 'routing_inspect_pilot.json').read_text())
tasks = [t for prefix in prefixes for t in source['tasks'] if t['task'].startswith(prefix)]
assert len(tasks) == 4
(ROOT / 'contract_pilot.json').write_text(json.dumps({
    'rule': 'Fixed diagnostic: two Probe failures and two passes; outcome-selected, not representative. One repeat, both arms share a fresh contract plan. Selection order fixed; no random selection.',
    'tasks': tasks}, indent=2) + '\n')
