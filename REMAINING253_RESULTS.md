# Frozen three-method continuation results

All 759 new attempts are recorded. Reusing dev repeat 1 gives 930 attempts over 310 distinct tasks. The matched accuracy comparison contains 309 tasks scored for all three methods.

| Method | Matched mean score | Full passes | New-task API/attempt | New-task API/full success |
|---|---:|---:|---:|---:|
| Voting + plan + stall advice | 76.5% | 227/309 | $0.030 | $0.042 |
| Completion takeover + assistive checkpoints | 82.7% | 246/309 | $0.086 | $0.107 |
| Plan + stall advice + completion takeover | 79.9% | 236/309 | $0.084 | $0.110 |

Mean score includes partial credit; a full pass requires score 1. Cost columns cover the 253 new attempts per method, including recorded evaluation errors. They exclude interrupted-attempt overhead and infrastructure. The combined historical voting cost lacks original cached-plan creation charges, so it is not used for fresh-plan cost comparisons.

Logged API calls across sessions, including interrupted evidence: **$51.01**. This is not provider-reconciled billing. GPU and AWS charges are separate.

The known broken evaluator excluded from the 311-task pool is `30e3e107-1cfb-46ee-a755-2cd080d7ba6a`. Other recorded evaluation errors are listed in the JSON report. The held-out stratum and paired full-pass comparisons are reported separately there. No method tuning occurred during this continuation.

Reproduce from saved evidence with `python scripts/remaining253_report.py`. The merged summary preserves original run/arm fields and adds comparison method and stratum.

## Interpretation

The checkpoint variant has the highest observed mean score and full-pass count. Voting remains the cheapest method. Against completion takeover without checkpoints, the checkpoint variant has 20 paired full-pass wins and 10 losses (two-sided exact McNemar p = 0.099); that full-pass difference is not conclusive at 0.05. Against voting it has 26 wins and 7 losses (p = 0.0013). These tests concern full passes, not partial-credit mean scores. No matched Opus-only full-set comparison was run.

## Held-out stratum

| Method | Matched tasks | Mean score | Full passes |
|---|---:|---:|---:|
| Voting + plan + stall advice | 99 | 73.6% | 69 |
| Completion takeover + assistive checkpoints | 99 | 84.7% | 79 |
| Plan + stall advice + completion takeover | 99 | 77.7% | 72 |

The held-out set has 100 tasks; one recorded evaluator error leaves 99 tasks scored by all methods. Its outcomes were not used to change the methods.

## Execution and cleanup

The final resumed session completed all 349 pending attempts with zero voids, agent errors or evaluator errors. The one evaluator error predates the resume. All 410 earlier results were retained. The controller OOM was fixed with persistent swap, without changing agent code.

Both GPU containers are verified stopped and the controller-side AWS query found zero pending, running or stopping experiment workers. The controller accepted the shutdown command and became unreachable; its post-shutdown EC2 state could not be independently queried with local permissions. Raw screenshots remain on its retained EBS volume; compact evidence is synced locally.

The two GPUs averaged about 90% utilization in the final session's minute samples, including startup and the final tail. GPU-only cost is estimated at $12.88 for that session and roughly $27.30 across the continuation sessions, using the [Modal L40S list rate](https://modal.com/pricing). CPU/RAM and AWS billing are separate and have not been reconciled. These infrastructure figures are estimates.

The final runner budget counter was $52.75, including the conservative $30 prior reserve; it is not an additional charge or a provider invoice.
