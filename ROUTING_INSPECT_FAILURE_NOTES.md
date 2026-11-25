# Partial routing-inspect-v1 failure notes

Offline text-trace audit, 2026-11-25. Sources: `results/routing-inspect-v1/summary.jsonl` and each named task/arm's `traj.jsonl`. These are partial results, not a method ranking. No screenshots or saved workbooks were independently inspected; evaluator scores are observed outcomes, while explanations below are trace-supported hypotheses about mechanisms, not proof of the exact artifact defect.

## SalesRep / 0326d92d-d218-48a8-9ca1-981cd6d064c7

| Arm | Evaluator | End | Steps | Repair calls/actions | API including same shared plan |
|---|---:|---|---:|---:|---:|
| holo_guarded | 0 | DONE | 51 | 3 / 3 | $0.13585 |
| holo_probe | 1 | cap | 60 | 3 / 2 | $0.12737 |
| holo_inspect | 0 | cap | 60 | 0 / 0 | $0.04399 |

Shared planning cost is $0.04399. Probe's raw row reports $0.08338 because another arm paid for its reused plan; inspect's raw row reports $0. Zero incremental repair cost is not zero method API cost.

**Probe: useful repair with specific continuation context.** At step 51, the router allows a local action after a screen-stall signal. The persistent stall triggers repair at step 52. Opus selects all in the Growth Categories field, then enters `$Sheet1.$C$1:$G$1` at step 53. Its third call explicitly hands back with series name, Y-values, categories, and remaining steps (Next, title Growth, Finish, exit chart mode, separate if needed, save). Holo follows that sequence and saves at step 60; evaluator returns 1 despite reaching the cap without DONE. The trace is consistent with targeted field correction plus useful handback contributing to success. It does not isolate causality: the three arms already had different trajectories before repair.

**Guarded: successful-looking actions substitute for evidence of the whole result.** It has 19 missing reports among 48 Holo checks, no NOT_MET or UNCERTAIN, and one repair triggered only by a screen stall at step 30. Opus advances the Total chart wizard and types its title (steps 31–33); the three-action allowance ends without an assessment. No traced action enters the planned Total categories `$Sheet1.$B$1:$G$1`. At final step 51 Holo explicitly reasons that the Total chart is not visible and needs verification, then concludes that following the plan means completion and emits MET/DONE. Final MET evidence mentions the Growth chart, not observed Total-chart completion. This is a concrete self-check false negative. Missing categories or chart state are plausible defects, but the evaluator's exact failing condition was not independently verified.

**Inspect: no pooled repair was exercised.** Four local-inspection events and zero paid repairs mean this failure cannot establish that pooled-six repair or compact repair context is worse. Early steps 5 and 6 report the same A12 concatenation defect with different free-form checkpoint labels. The implementation uses exact checkpoint identity; it therefore grants two separate local inspections rather than treating these as persistent failure. Step 7 reports ON_TRACK for a selected cell and intended correction, clearing pending report state before evidence of correction is established. By steps 54–60, repeated Finish clicks/Enter do not close the Total-chart wizard according to Holo's reasoning, yet status stays ON_TRACK. A stall inspection occurs at step 58; at step 59 the router explicitly logs `repair_skipped: insufficient budget for action, assessment and continuation`. The task is still working on the Total chart when the cap arrives.

## SmallBalanceSheet / 04d9aeaf-7bed-4024-bedb-e10e6f00eb7f

At this audit, guarded and inspect both score 0 at the 60-step cap. Probe remains in progress in the locally available trace (30 steps); do not assign its result yet.

**Guarded:** $0.15857 including $0.03851 planning; five repair calls, four actions, two bursts. First repair cancels concatenated headers at step 4 and hands back to retry at step 5. Second burst commits an edit with Tab, types FA changes, then Tabs again (steps 14–16). Both bursts are spent early. At steps 54–60 Holo is still correcting concatenated/missing headers, with no remaining burst allowance. Escaping an edit or entering one header is not durable recovery if the executor repeats the same editing-mode mistake afterward.

**Inspect:** $0.03851 attributable shared planning, no repair calls, two local inspections. Step 4 explicitly reports concatenated headers as NOT_MET, but step 5 changes to ON_TRACK because it is selecting the text and intends to replace it. Step 19 still describes concatenated header text while reporting ON_TRACK. Later, step 54 says formulas did not fill down and step 55 says cells/formulas appear empty, again ON_TRACK. It reaches step 60 still re-entering formulas. Here the monitor follows action intent instead of whether an already expected result remains broken; no repeated exact NOT_MET evidence reaches repair.

## Concrete next hypotheses, not changes to the running experiment

1. Use stable, planner-assigned checkpoint IDs or persist the active unresolved condition independently of free-form descriptions. The current exact-string persistence check demonstrably splits the same defect at SalesRep steps 5–6.
2. Clear an unresolved condition only when its outcome is observed; selecting a cell or beginning a correction is progress in activity, not evidence of resolution. Keep this local to the active condition rather than restoring the expensive all-requirements completion gate.
3. Detect repeated action failure before the final step reserve is exhausted. Inspect's final-assessment/continuation reserve prevented a futile late repair spend, but exposed how late escalation can make the reserved recovery path unusable.
4. Preserve bounded repair with concrete field/state and remaining steps. Probe's repair naturally produced an explicit, useful handback within three calls; a larger mandatory allowance is not shown necessary here.
5. Evaluate saved-artifact success separately from DONE: probe succeeded at cap, guarded claimed DONE and failed. Additional completion prose alone is not progress.

Do not infer a winning method from these tasks. Shared plans control planning, but differing action trajectories and single attempts still confound causal comparisons.

## Later partial update: column charts / 347ef137-7eeb-4c80-a3bb-0951f26a8aff

Inspect passes (score 1, DONE at step 40) with six repair calls/four executed repair actions, one invalid repair reply, and two handbacks. Its attributable API cost is $0.21478 ($0.17731 incremental repair + $0.03747 reused plan). Guarded fails at cap 60 with six repair calls/six actions and $0.19514 including plan. Probe was still running when this update was requested; no paired-three-arm conclusion is drawn.

The inspect trace shows a concrete correction path:

- First stall inspection precedes repair at steps 11–12. Opus selects all in an invalid merged range field and replaces it with `$Sheet1.$A$3:$A$14;$Sheet1.$I$3:$I$14`. The next reply contains both an unsupported `triple_click` and a corrected click object; it is rejected, producing the recorded invalid-repair event and early handback. This was not clean recovery.
- A second persistent stall leads to Ctrl+A at step 18 and replacement with the comma-separated `$Sheet1.$A$3:$A$14,$Sheet1.$I$3:$I$14` at step 19. The sixth/final repair call explicitly assesses **UNRESOLVED**, describing the remaining selected options, suspect range state and empty preview. It proposes committing/checking the range, choosing columns, unchecking first-row labels and checking the preview. It does not falsely certify success.
- Holo continues at step 20 by unchecking the first-row label option. At step 21 it reports that bars now appear and chooses columns; at step 22 it reports the correct configuration and finishes the 2019 chart. For the 2020 chart it independently repeats Ctrl+A and uses a comma-separated range at steps 33–34, selects columns, adjusts labels, finishes at 37, saves at 39 and answers at 40. The evaluator reports success.

The guarded branch also identifies the concatenated field and later suspects the separator, but its second three-action burst is spent on field/range-picker/wizard navigation; it does not execute the comma replacement during those repairs. Its budget is exhausted and the episode reaches the cap. This contrast supports investigating repair actions that finish the specific field correction and preserve the lesson for later analogous work, not merely counting more Opus calls.

**Handback caveat:** the structured assessment is present in the event trace, but the current router truncates its serialized handback state to 1,000 characters before passing the note to Holo. The long final assessment's full `next_step` text therefore must not be assumed delivered intact. Executed Opus actions remain in Holo's trajectory; its subsequent comma-range reuse is directly visible. We cannot isolate whether assessment wording, executed-action context or screenshot changes caused continuation success.

This is another observation on the same chart task previously discussed in Atharv's fixes, rather than independent task-level evidence of generalization. It offers a concrete same-task recovery contrast; it does not establish novelty, superiority, or correctness of each intermediate visual claim. No saved-chart artifact was independently inspected for this note.

## Final outcome update

All 24 attempts are now scored; earlier in-progress descriptions above are
time-stamped audit observations, not the final ranking. Probe passed 04d,
invoice and exact-color tasks, finishing 6/8. Its failures were 347ef137 and
adf5e2c3, each using six repair calls. Their $0.38717 combined repair spend
accounts for 82.3% of probe repair spend. Writer failed in all three arms.
See ROUTING_INSPECT_PILOT_RESULTS.md for final outcomes and denominators.
