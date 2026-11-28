# Full-run candidate selection — November 28, 2026

Selection audit only: no paid experiment or infrastructure started.
Fetched voting branch at93114d0; its raw g4-vote60 summaries now resolve the
previous missing-artifact limitation. Full target is57G4development tasks ×
2repeats=114attempts per method. This is not the full OSWorld benchmark or G5.

## Verified large-run results

| Method | Full passes | Status |
|---|---:|---|
| Full Opus plan + five-way Holo voting + native stall advice | 92/114 | Complete; reuse |
| Completion takeover + assistive checkpoints | 91/114 | Complete; reuse |
| Plan + stall advice + completion takeover | 90/114 | Complete; reuse |
| Plan + stall-triggered takeover | 88/114 | Complete; reuse |
| Plan + stall advice, cached-plan voting-run control | 87/114 | Complete; reuse |
| Plan + stall advice, earlier fresh-plan control | 85/114 | Complete; reuse |
| Older Holo Probe | 82/114 | Complete; reuse; unfavorable point estimate |

Voting mean score83.87%includes partial credit; full-pass rate80.70%.
Its logged$1.53848API is advice-only; cached planning must be attributed before
comparing standalone API costs. The cache is explicitly the same task plan for
both repeats and both arms, sourced from g4-esc60 repeat1. Some entries were
trimmed to1500characters; retain and disclose this when matching the baseline.
Do not substitute fresh plans and label the comparison identical-plan.

## Incomplete candidates and exact missing coverage

| Candidate | Existing distinct tasks / attempts | Full passes | Voting passes on same keys | Missing distinct tasks for57×1 | Missing attempts for57×2 |
|---|---:|---:|---:|---:|---:|
| Voting + contextual on-demand advice (`vote_recovery`, no cache) | 6 / 6 | 6/6 | 6/6 | 51 | 108 |
| Voting + local-visual stall guard (`vote_recovery_guard`) | 22 / 22 | 16/22 | 18/22 | 35 | 92 |
| Voting + workflow/completion checks (`vote_workflow_guard`) | 7 / 7 | 3/7 | 5/7 | 50 | 107 |

The guard22are six stall-guard6-v1 plus sixteen stall-validation16-v1, all
unique task IDs at repeat1. Workflow7is diagnostic/failure-enriched. Contextual
on-demand6comes from demand-recovery6-v1, not the prompt-cache arm. These runs
use different plans from the newly available full voting baseline; same-task
comparisons are descriptive, not isolated causal effects.

## Recommendation

Keep the already-complete voting method as the main reference and completion
checkpoints as the higher-API comparison row. Do not rerun either.

First expansion candidate: contextual on-demand advice without the strict visual
guard. It matched voting on its six observed tasks and preserves action-repetition
escalation that the strict visual gate suppresses. This is a hypothesis supported
only by six tasks, not an established winner. Complete51remaining repeat1tasks
first, then assess whether repeat2is justified; full114coverage needs108newattempts.

Optional second arm, only if measuring the API/accuracy tradeoff is worth the
cost: complete the unchanged local-visual guard (35remaining repeat1tasks,
92newattempts for both repeats). Its existing22task evidence is weaker than voting,
so do not prioritize it as an accuracy winner. It answers whether aggressive
suppression of advice saves enough API to justify lost accuracy.

Do not expand workflow/completion checks as a combined arm now: it is behind
voting on all seven matched keys (zero candidate-only wins, two losses). The
2/7→3/7gain was against our previous guard, not against voting. A completion-only
addition to native voting/stall logic would be a new method needing its own small
pilot; its outcomes cannot be merged into either existing arm.

## Rules for completing datasets

Freeze code, model, voting, plan policy, seeds and accounting before launch.
Reuse all completed outcomes including failures; queue only missing(task,repeat)
keys. Never splice a modified detector or new plan policy into an old row.
If we switch to the exact published voting plan cache, that is a separate
matched-plan experiment and old attempts with different plans cannot count toward
its completion. Remaining-only historical continuation and exact-plan causal
comparison are different designs; report which is used.

All standalone costs include attributed plan cost and unsuccessful attempts;
actual newly billed API reported separately; GPU/AWS separately. Existing spend
records and budget headroom must be reconciled before pricing or launching the
chosen continuation. No numerical superiority claim from these small subsets.
