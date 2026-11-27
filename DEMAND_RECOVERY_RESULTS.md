# On-demand recovery smoke results

Run `demand-recovery6-v1`, November 27, 2026. All12attempts completed normally:
zero voids, agent errors, evaluator errors, capacity waits or step-cap failures.
Six development tasks, two paired arms with the same full initial plan and
five-way Holo voting. [Protocol](DEMAND_RECOVERY_SMOKE.md).

| Method | Passed | Standalone API | API per success | Mean minutes/attempt | Recovery calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opus plan + Holo voting + stall advice (historical) | 5/6 | $0.10465 | $0.02093 | 5.76 | 0 |
| Same + upfront conditional branches (historical) | 6/6 | $0.20716 | $0.03453 | 5.90 | 3 |
| Opus plan + Holo voting + on-demand recovery | 6/6 | $0.11577 | $0.01930 | 4.77 | 1 |
| Same on-demand recovery + prefix caching | 6/6 | $0.11733 | $0.01956 | 5.01 | 1 |

Historical rows are from `contingency-vote6-v1`, with independently generated
plans. They are not an identical-plan control for the new flow. New arms share
plans with each other only. Two successes per arm are correct infeasibility
judgments (GIMP and VS Code), not successful UI edits. Six tasks and one repeat
cannot establish superiority or generalization; both new arms agree on all six
successes (zero discordant outcomes).

## Accounting

The six initial plans cost $0.09967 physically, shared between arms. Each
standalone method is charged that full planning cost for fair comparison.
Noncached recovery cost $0.01610; cached recovery cost $0.01766.
Physical spend across the entire experiment: $0.13343 over eight Opus calls,
not the sum of the two standalone rows ($0.23310).
Physical spend recorded under the no-cache arm is $0.07230 and under the cache
arm $0.06113; this allocation depends on which thread generated each shared
plan and must not be used to claim caching savings.

Raw token accounting across eight calls:

| Component | Tokens | Cost using configured gateway rates |
| --- | ---: | ---: |
| Uncached input | 13,454 | $0.0591976 |
| Output | 3,155 | $0.0694100 |
| Cache write | 875 | $0.0048125 |
| Cache read | 0 | $0 |

Token-level total is $0.1334201; summing rounded per-call records gives $0.13343.
All calls finished with `end_turn`, not an output-token cap.

The cache arm wrote 875 prefix tokens on its only recovery call. There was no
second recovery in the same task, hence no cache reuse and no savings. The write
premium relative to ordinary input for those tokens was $0.0009625; the remaining
call-cost difference reflects response length and five additional input tokens.
Gateway support is demonstrated, but useful cache hits are not. Do not pad
prompts or buy extra calls merely to obtain a hit.

## What actually happened

Both new arms passed Chrome, Calc, Impress, VS Code, GIMP and VLC. Steps were:

| Task | On-demand | On-demand + cache |
| --- | ---: | ---: |
| Chrome 2ae9ba84 | 7 | 7 |
| Calc 4de54231 | 16 | 19 |
| Impress 841b50aa | 17 | 17 |
| VS Code 7c4cc09e | 8 | 7 |
| GIMP 8ea73f6f | 1 | 1 |
| VLC 9195653c | 19 | 20 |

Both recovery calls occurred in VLC after the unchanged-screen signal (router
steps11and12 respectively). Both advisors saw that Maximum Volume displayed
already showed200 and explicitly said Holo was on track. They recommended
committing the field, saving and resuming the original plan. Thus neither call
is evidence of a rescued failure; the stall detector produced false positives
while editing a small field. The historical control also passed VLC without
advice. A no-advice counterfactual on these exact new trajectories was not run.

No task needed a second recovery. Therefore persistent prior-advice context was
offline-tested but not exercised across multiple recovery calls in this live
smoke. All attempts ended before step30, so removing the halfway-budget advice
trigger was also not exercised. The newly generated primary plans and execution
variation can explain differences from historical results. In particular, the
extra Impress pass cannot be attributed to recovery, because recovery never ran
on Impress.

## Compute and cleanup

Started16:27:36EST; finished16:43:18EST (15minutes42seconds). Modal confirmed
GPU stopped16:43:37EST,19seconds after completion, with zero tasks. The watcher
finished normally. AWS API confirmed all12task worker instances terminated;
these were sequential task instances across six concurrent slots. Controller
shutdown was sent after compact evidence retrieval and the console verified
Stopped. No further experiment was launched.

GPU and AWS costs are excluded from all API figures and remain unreconciled
against provider billing. The prelaunch $3–6 total was an estimate, not measured
spend. Fourteen nonempty one-minute GPU samples averaged42.9% utilization. This
small run did not maximize GPU utilization; initialization, CPU/UI waits and
remaining-task imbalance can leave the GPU idle. Do not claim perfect batching
or attribute utilization differences solely to the method.

## Decision

The on-demand version used about44% less standalone API cost than upfront
branches while retaining6/6 here. Versus the historical voting control, it used
10.6% more total API but7.8% less API per success because it passed one more task.
Neither comparison establishes a causal method improvement on this small set.

Keep on-demand generation as the leaner candidate; do not promote cache-on as a
cost improvement from this run. The next issue to address is false stalls:
unchanged whole-screen pixels should not by themselves mean a text-field edit
failed. A future isolated test should require corroborating action repetition
or unmet local evidence, while preserving an escape path for genuine stalls.
Do not change the strong initial plan. This report authorizes no larger run.
