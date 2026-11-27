# Paired-six diagnosis — 2026-11-27

No additional model calls or compute started for this analysis. Sources: completed
vote-paired6-v1 traces, exact shared plan cache, G4 task metadata and frozen
historical baseline rows. Outcome metadata used only after evaluation for analysis.

## Main finding: planner feasibility handling regressed

Original harness/router.py PLAN_PROMPT explicitly says to recognize impossible
tasks and tell Holo to call infeasible. Our replacement in simple_probe.py omits
that clause and frames every task as an execution plan. This is a concrete prompt
regression, though an ablation is required to prove how much it caused the losses.

VS Code Arabic without extensions and GIMP high-resolution without larger file
size are both marked infeasible in G4. Both methods fail both tasks. The VS Code
shared plan substitutes adding locale=ar to argv.json for showing an Arabic UI;
its final check is configuration content, not the requested display language.
The GIMP plan substitutes upscaling and aggressive JPEG compression for enhanced
image detail. The benchmark's infeasible label is not a universal claim that any
resizing/compression formulation is impossible. Both frozen teammate baselines
pass these tasks by declaring infeasible (end FAIL, evaluator score1).

## Remaining feasible tasks

Chrome and VLC: both pass. Calc: both fail. Impress: plain passes, voting fails.
Only one discordant paired outcome, exact McNemar p=1.0; not evidence that voting
hurts generally. Same plan per task removes the previous independent-plan confound.

Voting took168steps versus193,8repair calls versus16, and comparable API cost
$0.46596 versus$0.70154 (-33.6%). API/success is effectively tied: $0.23298 voting
versus$0.23385 plain. GPU cost separate. Earlier emphasis on voting underperformance
missed that it reduced repair spending on this pilot.

Calc plan explicitly says preserve row2 formulas and click Name Box before range
entry. Both executions nevertheless write range text into source cells. Both
trigger repair. The bounded4-call repairs spend most of their actions selecting
cells/inspecting formulas; the handback follows call exhaustion while corruption
is still visible in the following Holo response. Holo then reconstructs formulas
and declares completion. The exact remaining workbook mismatch is not diagnosed
from screenshots alone. This is not simply a failure to detect trouble: repair
was invoked but did not establish a verified corrected state before handback.

Impress voting final response calls the color Indigo and asserts that it satisfies
purple. The shared plan specified the named Purple swatch or800080, but its final
check relaxed to looking purple. Plain run stalled, got repair, and passed; voting
finished without repair and failed. Color mismatch is a strong hypothesis, not a
confirmed file-level causal diagnosis. Voting final group5/5 includes answer calls
whose contents/evidence are ignored by the original voter.

Progress reports missing35/179 Holo turns plain and26/162 voting. Missing reports
are allowed by design to avoid costly formatting holds. Existing MET reports can
also assert success from intent, config edits, or visual approximation. Increasing
schema strictness alone would not establish actual task success.

## Discussion priorities, not implemented fixes

1. Restore explicit feasibility/constraint assessment to the existing one-time
   Opus planning call. Conditional plan branches should demand observable task
   outcomes, not a weaker substitute. Never feed benchmark infeasible labels to
   the agent or hardcode task IDs.
2. Preserve exact completion criteria from plan to execution: named controls,
   values and postconditions. Use ordinary cheap observations before accepting
   completion; agreement and MET alone are not proof. No blanket extra Opus judge.
3. Define bounded repair around a verifiable exit state, not an unconditional
   handback after four calls. Reserve verification within budget; if unresolved,
   hand back explicitly unresolved or stop, without claiming recovery succeeded.
   Assess short supported action batches separately; do not blindly raise call caps.
4. Keep voting as an ablation factor. Repair the common harness first rather than
   stacking more prompt changes and attributing all differences to voting.

No new experiment started. Neither repair nor prompt changes are validated yet.
