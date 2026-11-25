"""The 14 plan-arm attempts that ran out of steps in G4 (gap-analysis category A), for a rerun at 60 steps.

    python tasks/make_g4_steps60.py   ->  tasks/g4_steps60.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PICK = {"0326d92d": [1, 2], "21ab7b40": [1], "a53f80cd": [1, 2], "bf4e9888": [1, 2], "adf5e2c3": [1],
        "91190194": [1, 2], "d9b7c649": [1, 2], "415ef462": [1, 2]}
g4 = json.loads((ROOT / "g4.json").read_text())
out = [dict(t, repeats=PICK[t["task"][:8]]) for t in g4["tasks"] if t["task"][:8] in PICK]
assert len(out) == len(PICK) and sum(len(t["repeats"]) for t in out) == 14
(ROOT / "g4_steps60.json").write_text(json.dumps({"note": __doc__.strip().splitlines()[0], "tasks": out}, indent=1))
print(len(out), "tasks,", sum(len(t["repeats"]) for t in out), "attempts")
