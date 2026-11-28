"""Diagnostic subset: all five zero-score tasks plus two named passing controls."""
import json
from pathlib import Path
source=json.loads(Path('tasks/stall_validation16.json').read_text())
prefixes=['6054afcb','d9b7c649','efcf0d81','7a4e4bc8','986fc832','04d9aeaf','d68204bf']
tasks=[t for t in source['tasks'] if t['task'][:8] in prefixes]
assert len(tasks)==7
Path('tasks/workflow_smoke7.json').write_text(json.dumps({'tasks':tasks,'selection':'Five zero-score failures and two passing controls from stall-validation16-v1; diagnostic selection, not unbiased evaluation.'},indent=2)+'\n')
