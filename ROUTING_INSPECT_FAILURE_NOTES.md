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
