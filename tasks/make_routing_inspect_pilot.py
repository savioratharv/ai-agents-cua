"""Freeze an outcome-informed development diagnostic, never a held-out sample.

Uses task IDs/domains from the historical G4-gap subset only; no OSWorld evaluator configuration is read.
The fixed choices balance four baseline passes and four baseline failures.
"""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = 20261125
# All eight have historical repeat-1 baseline and Holo observations.
PREFIXES = (
    "347ef137",  # Chart range / late recovery, 0/2.
    "04d9aeaf",  # Spreadsheet entry and formula correction, 1/2.
    "adf5e2c3",  # Writer hyperlink/reference mode, 0/2.
    "986fc832",  # Exact named color / false completion, 1/2.
    "00fa164e",  # Cross-application table copy, 2/2.
    "0326d92d",  # Baseline pass / Holo failure: totals and growth charts.
    "415ef462",  # Both repeat-1 methods pass: invoice workflow.
    "9ec204e4",  # Both methods pass: slide duplication harm check.
)
source = json.loads((ROOT / "g4_gap.json").read_text())["tasks"]
selected = []
for prefix in PREFIXES:
    matches = [task for task in source if task["task"].startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one G4-gap task for {prefix}, got {len(matches)}")
    task = matches[0]
    if task.get("infeasible") or task["task"].startswith("b21acd93"):
        raise ValueError("Pilot must contain feasible tasks without the known evaluator error")
    selected.append({"task": task["task"], "domain": task["domain"], "repeats": [1]})
random.Random(SEED).shuffle(selected)
manifest = {
    "rule": "Outcome-informed eight-task G4-gap development diagnostic: four historical plan_stall repeat-1 passes and four failures; three historical Holo repeat-1 passes and five failures. Fixed task IDs in generator; seed only determines serialization order. Not representative or held out. Excludes known b21acd93 evaluator failure. Runner may sort attempts independently.",
    "selection_seed": SEED,
    "source": "tasks/g4_gap.json",
    "tasks": selected,
}
(ROOT / "routing_inspect_pilot.json").write_text(json.dumps(manifest, indent=2) + "\n")
