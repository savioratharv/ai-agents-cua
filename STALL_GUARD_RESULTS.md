# Corrected stall detector: six-task result

`stall-guard6-v1` completed six of six attempts on November27,2026 at17:50:26EST,
with no infrastructure errors, evaluator errors, voids or parse failures.
Only the corrected-detector arm ran; baselines were reused as requested.

| Method | Passed | Standalone API | API/success | Recovery calls |
| --- | ---: | ---: | ---: | ---: |
| Original voting + plan + stall advice (historical, different plans) | 5/6 | $0.10465 | $0.02093 | 0 |
| On-demand recovery, previous detector (same saved plans) | 6/6 | $0.11577 | $0.01930 | 1 |
| On-demand recovery + cache, previous detector (same saved plans) | 6/6 | $0.11733 | $0.01956 | 1 |
| On-demand recovery, corrected detector | 6/6 | $0.09967 | $0.01661 | 0 |

Physical new API spend was $0: all six full plans were reused and no recovery
calls occurred. Standalone cost correctly includes their original $0.09967.
The corrected detector reduced API/success by13.9% versus the previous no-cache
method, with the same observed success on these six development tasks. Two passes
are correct infeasibility judgments (GIMP and VS Code). This is not proof of
superiority over the full-development voting result83.9% or Opus alone.

## Behavior and tradeoff

| Task | Previous no-cache steps | Corrected detector steps | New score |
| --- | ---: | ---: | ---: |
| Chrome | 7 | 8 | 1 |
| Calc | 16 | 17 | 1 |
| Impress | 17 | 19 | 1 |
| VS Code | 8 | 8 | 1 |
| GIMP | 1 | 1 | 1 |
| VLC | 19 | 42 | 1 |

Offline replay suppressed both old VLC false alarms without missing screenshots.
Live execution also made no paid intervention, but it was not faster:95total
steps versus68previously; mean attempt time5.28minutes versus4.77minutes.
VLC accounts for most of the increase. Its trace repeatedly searched/scrolled
through Qt settings, revisited the volume field, edited again, and finally
confirmed200% on the slider. The model's statements about field values are not
independent ground truth; the final evaluator scored success.

This exposes the new detector's limitation: local screen movement can reset the
quiet counter even when searching is unproductive. It suppressed false alarms
but did not flag the extended search loop. Identical plans/seeds do not eliminate
sampling/runtime variation, so the entire23step difference cannot be attributed
to skipping advice. No counterfactual rerun was purchased.

The next hypothesis is to recognize repeated navigation without a new target
or milestone, while allowing legitimate scrolling and field edits. That needs
separate evidence/testing; do not promote this detector as universally better
or expand automatically. Keep the full plan and voting unchanged.

## Compute, preservation and shutdown

Six parallel t3.medium worker slots shared one L40S(maxseq8). Runner duration
17:36:34–17:50:26EST (13minutes52seconds). Twelve nonempty one-minute GPU samples
averaged41.7% utilization, not full utilization. Most tasks finished early while
VLC continued; this small fixed-six workload leaves a long low-concurrency tail.
GPU/AWS costs are separate and not reconciled against provider billing; the
prelaunch total estimate was$2–4, not measured spend.

Compact evidence and all six result files were synced locally before shutdown.
Modal independently confirmed cua-vllm-holo stopped17:50:42EST with zero tasks,
16seconds after runner completion. Runner logs record all six worker instances
terminated. The completion watcher had a300second fetch window followed by
controller shutdown; the controller was unreachable at the next check, consistent
with shutdown, but its final EC2 state could not yet be independently verified.
Chrome control timed out and briefly reported local disk exhaustion. A follow-up
remains solely for final shutdown verification; no new experiments are permitted.
Unrelated Modal applications belong to other work and were left untouched.
