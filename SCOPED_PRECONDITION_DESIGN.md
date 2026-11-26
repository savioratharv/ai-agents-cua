# Scoped precondition contract — offline candidate

Status: decision core only; not wired into the runner, tool schema, or live arm.
No new paid calls. Seven offline tests passed. This is not a successful experiment
and does not establish matching Opus or beating plan_stall.

Evidence: transition-guard-v2 contains five G2 holds on actions labeled OK in
Append Sheet. G2's condition instead described Pivot Table Layout. The terminal
trace separately reports ON_TRACK while describing the required precondition;
Opus stated no repair was needed. See TRANSITION_GUARD_SMOKE4.md.

`harness/gate_contract.py` separates:
- task progress (unchanged existing signal),
- current UI context plus visible context evidence,
- gate ID, pre-action satisfied/violated/unknown verdict and evidence.

Gates select tool, target, and explicit scope. Generic labels are permitted only
inside their matching reported scope. Unknown context causes local inspection;
a different evidenced context allows an otherwise matching control. FINISH has
universal scope. Exactly one proposed action and one applicable check are needed.
Only explicit violated preconditions produce a repair-candidate signal. Missing,
ambiguous or unknown reports produce inspection, never a paid-call instruction.
Existing cooldown, call caps, and budget checks must still control actual repair.

These are model-reported observations, not deterministic UI verification. A wrong
scope can bypass a gate; exact scope names can cause false misses. Tests supply
synthetic reports to exercise the decision contract; they are not model replay
successes or predictions that failed tasks would pass. The observed old traces
lack these new fields, so counterfactual task outcomes cannot be inferred.

Before a live test:
1. Integrate the extra report only for a new candidate arm, preserving historical
   methods and their prompt/tool schema.
2. Have Opus name short UI contexts and Holo explicitly distinguish unknown
   context from a different known context. Avoid forcing exact guessed window
   titles or treating model confidence as evidence.
3. Preserve executed action history and explicitly acknowledge repaired gates on
   handoff. A handoff alone must not permanently unlock future actions.
4. Bound repeated local inspections, record exhausted checks as incomplete, and
   stop early rather than paying to correct schema violations indefinitely.
5. Check the real response shape with frozen screenshots before another full
   environment run; account for those model calls separately if used.

This candidate changes the routing interface, not the model's visual accuracy.
If context reports remain unreliable, prefer the measured older Probe/plan_stall
reference rather than layering further brittle mandatory gates on top.
