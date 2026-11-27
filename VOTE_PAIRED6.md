# Paired voting follow-up on six different tasks — 2026-11-27

Question: does Anirudh's unchanged five-sample voting help our simplified
Opus-plan + Holo-checks + bounded-repair method on different tasks?
The earlier3/4 versus4/4 is insufficient evidence that voting hurts generally.

Two unchanged arms: simple_probe and simple_probe_vote. No focus instruction,
subgoal prompt, strict voter, diversity or adaptive sampling. One complete Opus
plan per task shared exactly between arms; same seedg4, repeat1,max60steps.
Each arm starts from a separately reset VM.12 attempts,6 parallel t3.medium slots,
one L40S(maxsequences8),existing t3.medium controller. Historical teammate
baselines are reused separately; the direct control is run because this exact
simplified method has no results on these six tasks.

Outcome-blind deterministic selection in tasks/make_vote_paired6.py(seed261127):
one task in each of six sampled G4 domains, excluding all four earlier smoke
tasks. Uses only IDs/domain/instruction; no success-conditioned selection.
Task list frozen before inference in tasks/vote_paired6.json. These are new to
the simplified-method smoke comparison, not held-out from the project's G4 data.

| Domain | Task prefix |
|---|---|
| Chrome | 2ae9ba84 |
| GIMP | 8ea73f6f |
| Calc | 4de54231 |
| Impress | 841b50aa |
| VLC | 9195653c |
| VS Code | 7c4cc09e |

Command:
```
python -m harness.runner --agent router --arms simple_probe simple_probe_vote \
 --run vote-paired6-v1 --tasks tasks/vote_paired6.json \
 --shared-checkpoint-plan --seed-key g4 --repeats 1 --max-steps 60 \
 --ondemand 6 --spot 0 --budget-usd 2.0 --max-consecutive-voids 2 --stop-grace 20
```

Cost allocation up to$6, reactive API stop$2 plus in-flight allowance.35min
independent cleanup deadline, workerTTL40, controller45minbackstop, completion
watcher with180s retrieval window. Stop on two agent/evaluator errors. No extra
instances or GPU replicas; stop compute on completion even if client disconnects.
Pricing invoices not guaranteed by reactive runner thresholds; do not describe
this as an account-level hard billing cap.

Report each paired outcome, full-pass rates, exact McNemar p-value, repair calls,
steps and API cost per success. Charge the same original planning cost to each
method for comparable deployment economics, but count that spend only once in
actual experiment spending. Holo GPU/AWS costs separate, not included in API.
Six pairs are a pilot and cannot establish small gains or broad superiority.
Execution status: prepared; launch verification will be recorded below.

Launched November27 shortly before05:05UTC (00:05EST),12 attempts on6slots.
All166 available local tests passed (2 OSWorld-config tests excluded);20 focused
remote tests passed. No active project workers or Holo deployment before startup.
Controller reused after console-confirmed Stopped. Completion watcher active;
independent cleanup at05:38:37UTC and controller backstop05:48:25UTC verified.
Results pending; no accuracy/cost conclusion yet.

## Completed result

All12 attempts completed.

| Method | Full passes | Comparable API cost | API/success |
|---|---:|---:|---:|
| simple_probe | 3/6 | $0.70154 | $0.23385 |
| simple_probe_vote | 2/6 | $0.46596 | $0.23298 |

Comparable cost charges each method its complete shared plan once. Actual total
experiment API spending was $0.93058. GPU/AWS separate.
This six-pair pilot does not establish that voting generally hurts. No new run
started. Cleanup watcher finished, worker cleanup reported no remaining instances,
and Modal independently verified stopped with0tasks. Controller SSH unavailable
after automatic shutdown window; EC2 state not independently refreshed yet.
