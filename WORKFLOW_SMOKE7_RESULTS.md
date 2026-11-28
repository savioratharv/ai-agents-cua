# Workflow/completion diagnostic results

Completed November 28, 2026, 03:36:51–04:03:22 EST. Seven attempts, same
saved full plans, seeds and five-way voting as the selected previous attempts.
No execution errors, evaluator errors, voids or parse failures reported.

| Method on these seven tasks | Full passes | API incl. plans | API / success | Steps |
|---|---:|---:|---:|---:|
| Previous local-visual stall guard | 2/7 | $0.19934 | $0.09967 | 293 |
| Workflow guard + bounded completion check | 3/7 | $0.23963 | $0.07988 | 281 |

New physical API spend: **$0.06325** (one advice call $0.02639 and two
verification calls $0.03686). Reused plan attribution: $0.17638. Standalone API
cost rises20.2%; API per observed success falls19.9%. GPU/AWS separate and not
yet reconciled to billing. $2–4 was a prelaunch estimate, not measured spend.
GPU utilization sample mean83.29% across24nonempty samples, not billing-weighted.

## Paired outcomes

| Task | Previous | New | New steps | Interpretation |
|---|---:|---:|---:|---|
| Calc column order `7a4e4bc8` | 0 | 1 | 21 | After completion challenge, inspected individual headers; no Opus calls. |
| Impress formatting `986fc832` | 0 | 1 | 32 | Completion challenge then Opus ACCEPT; passed. |
| Calc hide N/A `6054afcb` | 0 | 0 | 37 | Opus ACCEPT despite score0; screenshot verification is not authoritative. |
| VLC snapshot `efcf0d81` | 0 | 0 | 60 | Repeated snapshot/search route still missed; no advice. |
| Multi-app email sheet `d9b7c649` | 0 | 0 | 60 | Still arranging headers late; no advice. |
| Calc percentage changes `04d9aeaf` | 1 | 0 | 60 | Regression: six-action cycle detected at31; advice did not complete recovery. |
| Control `d68204bf` | 1 | 1 | 11 | Completion inspection retained pass, increased steps from7. |

Two wins, one loss, four unchanged. Exact two-sided McNemar p=1.0 for the
three discordant pairs. This subset deliberately contains five prior zero-score
failures and two passing controls, so it is diagnostic and selected for failures.
Do not extrapolate43%to the benchmark or claim superiority over upstream voting.
Same seeds do not eliminate runtime/model sampling variation. Gains cannot be
causally assigned to completion checks without a controlled ablation.

## What the logs support

Completion checks activated four times. On the column-order task, Holo explicitly
clicked and checked individual header cells after the challenge. That behavior is
useful evidence gathering. However, both paid verification calls accepted, and
one accepted a result that still scored zero. Visual plausibility is insufficient
for exact saved-artifact correctness; do not hide this false acceptance.

The only workflow advice occurred on the regressed Calc control. Opus identified
B1 still being edited and concatenated headers, recommended Escape, Name Box
selection and re-entry, then rejoining the original plan. Holo remained unfinished
at60steps, only preparing to select B2:D6. This was a real obstacle, not clear
proof of an unnecessary trigger; the recovery arrived late and was insufficient.
The two other capped workflows did not repeat identical action sequences closely
enough to trigger. Offline replay success on an older trajectory did not generalize
to the new live trajectory. Do not keep tuning exact coordinate/action patterns
and call that semantic progress detection.

Recommendation: do not expand this combined method yet. Preserve planning and
voting. Isolate the cheap Holo completion challenge from the workflow detector in
a future controlled test; diagnose the Calc regression and use explicit evidence
of subgoal outcomes for escalation rather than adding more sequence heuristics.
No further experiment launched.

## Cleanup

Compact results, plans, trajectories and utilization samples saved locally.
Modal independently confirmed cua-vllm-holo stopped at04:03:35EST,13seconds after
completion,zero tasks. AWS console confirmed all seven worker VMs Terminated.
Completion watcher finished and requested controller shutdown after300seconds;
a refreshed AWS console independently confirmed the controller Stopped.
