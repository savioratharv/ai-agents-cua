# Voting and candidate-generation pilot — 2026-11-26

## Decision

Stop at the small-test report. No combined variant or larger run launched.
The user requested this review before choosing components. None of these tests
establishes a method that beats the existing baselines. Preserve the detailed
Opus plan and bounded repair design; do not automatically add every component.

## Live benchmark: simple-vote-smoke4

Four diagnostic development tasks from tasks/transition_guard_smoke4.json,
repeat1, seedg4, max60steps, exact unchanged Anirudh five-sample voter.
Configuration and prelaunch safeguards: VOTING_PILOT.md.

| Method on the same four task IDs | Full passes | Opus API dollars | API dollars/success |
|---|---:|---:|---:|
| Historical Atharva plan_stall | 4/4 | 0.12720 | 0.03180 |
| Historical Anirudh stall-handoff | 4/4 | 0.11217 | 0.02804 |
| Earlier simple-probe-smoke4 | 4/4 | 0.19195 | 0.04799 |
| New simple-probe + five-sample voting | 3/4 | 0.18640 | 0.06213 |

Historical rows reused, not rerun. Fresh Opus plans confound the comparison:
this is not an isolated causal estimate of voting. Four selected development
tasks cannot establish general performance. Paired pass difference vs the earlier
Simple Probe is -25 percentage points; exact McNemar p=1 (one discordant pair).

| Task prefix | Domain | Score | Steps | API dollars |
|---|---|---:|---:|---:|
| 13584542 | Terminal | 1 | 7 | 0.04181 |
| 788b3701 | Multi-app | 1 | 11 | 0.05419 |
| 47543840 | Chrome | 1 | 20 | 0.04030 |
| 535364ea | Calc | 0 | 34 | 0.05010 |

Four Opus planning calls, zero repair calls, zero void/agent/evaluator errors.
72 Holo turns,360 candidates; voter selected a sample other than sample0 on5
turns; only1 turn lacked a three-sample majority. Agreement is not correctness.
Calc created both pivots but overwrote the original Date header with A1:G30:
a typing action omitted Name Box focus and all5 candidates agreed. The evaluator
requires preserving the source sheet. See VOTE_CALC_DIAGNOSIS.md.

## Frozen screen: vote-screen-v1

Six preselected frames from our own trajectories. Same fixed condensed prior
plans and executed history across arms. No evaluator labels supplied to models.
24 generated groups; six optional inspection cases all skipped because the
baseline had a majority. 51 requests,114 candidates,0 Opus calls,0 GUI actions.
Two independent model reviewers, blinded to variant identity, agreed on all23
unique selected-action packets. This is plausibility review, not measured task
completion. No clearly wrong selections identified, but uncertain steps are not
successes; screen difficulty is insufficient to demonstrate a quality gain.

| Component | Acceptable selected actions | Uncertain | Candidates | Requests | Finding |
|---|---:|---:|---:|---:|---|
| Original five-sample baseline | 6/6 | 0 | 30 | 6 | Screen control |
| Explicit subgoal reasoning | 5/6 | 1 | 30 | 6 | No improvement; repeated Back uncertain |
| Strategy-diverse sampling | 6/6 | 0 | 30 | 30 | Tied; more request/prompt work |
| Adaptive three, then two if needed | 6/6 | 0 | 24 | 9 | 20% fewer candidates; cost benefit unproven |
| Strict selector on baseline candidates | 5/6 | 1 | 0 extra | 0 extra | Changed one valid source-focus action to uncertain Sheet2 click |
| Inspection after disagreement | Not exercised | — | 0 extra | 0 extra | All six baseline groups had majorities |

Adaptive generated5437 output tokens vs6600 baseline (-17.6%), but reported
prompt tokens44721 vs29814 (+50%) from additional requests. Strategy diversity
reported150024 prompt tokens vs29814. Shared prefix caching and batching mean
these counters are not billed GPU cost. Strict selector was also replayed on
other variants; details in results/vote-screen-v1/summary.jsonl. It added no clear
quality gain. All frames were incomplete; no completion-recall estimate.

## Costs, cleanup, reproducibility

API cost for the new live run: $0.18640. Screen Opus/API cost: $0 (local-model
inference still consumes GPU). GPU and AWS dollars are not included in API cost;
invoice-verified infrastructure charges are unavailable. One shared L40S served
both tests, four t3.medium worker slots, one existing t3.medium controller.
Live run22:36:21–22:51:24UTC; GPU app lifetime22:36:03–22:51:37UTC (~15m34s,
not a measurement of GPU utilization or billable accelerator seconds).

Project GPU stopped with0 tasks and no pending/running/stopping project-tagged
workers verified after completion. Controller confirmed **Stopped** in the AWS console after evidence
retrieval (2026-11-26, approximately22:55UTC). Other projects untouched.
Independent cleanup deadline and controller backstop remained armed throughout.
Raw traces, review packets and screenshots retained locally; compact summaries
committed. Offline tests:165 passed,2 excluded requiring absent local OSWorld
configuration. Candidate-policy wiring and shared-plan reuse are prepared and
unit-tested, but NO combined method has been benchmarked or selected.

Next candidate, subject to this review: general evidence of input focus before
typing, and source-preservation checks. This directly addresses unanimous wrong
actions without repeated Opus calls. Adaptive sampling is a compute hypothesis,
not an accuracy improvement. Do not derive task-specific answers from evaluator
artifacts or inject them into future plans.
