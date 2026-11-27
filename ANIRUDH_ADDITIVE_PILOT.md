# Exact upstream baseline plus assistive checkpoints

User correction: use the strongest measured method available on Anirudh's branch
unchanged, with assistive checkpoints as the only treatment addition. Do not
replace the planner, takeover, handback rules or add a new voting configuration.

Selection: plan_stall_check is the highest full-set pass result available in
anirudh/stall-handoff at33fad6e:90/114 vs88/114 for stall-escalation and85/114 for
plan_stall. This implementation and result are shared with the repository's earlier
team work; do not claim unique authorship or statistical superiority. The voting
branch has no published full-set outcome establishing it as the strongest method.

Pinned source in harness/anirudh_reference with commit/SHA manifest. Router,
Opus agent and supporting decider code only change internal import namespaces;
Holo is copied exactly. Shared llm transport is identical to the pinned upstream
version. The adapter joins the existing runner's API-spend counter, so paid
reference-agent calls cannot bypass the budget stop.

Control anirudh_control: original plan_stall_check/default plan/default check,
original Holo tools/sampling/history, first-stall advice, Opus check/takeover of
all done claims including native late-step allowance. Original infeasibility
handling retained. No new Holo voting, no four-call repair cap, no custom handback.

Treatment anirudh_checkpoint: identical, plus an ordinary per-action Holo report
of expected state, observed evidence and status. The report tells Holo to inspect
or correct actual mismatches while following the existing plan. Reporting adds
no model call. Missing/malformed reports are recorded but cause no hold, retry or
new Opus escalation. Existing upstream stall advice and done takeover are intact.
No handback to Holo is introduced: the upstream takeover completes the task.
This test isolates whether assistive Holo checking adds value to that foundation.

Same six tasks in tasks/vote_paired6.json, both arms, repeat1,seedg4,max60steps
plus upstream late-takeover allowance.12 attempts,6parallel t3.medium slots,
oneL40S(maxsequences8),same existing controller. Same full upstream Opus plan
shared between arms per task; no old simplified plans reused. Plan caching is an
experiment-control adapter applied equally to both arms. Plans are cached only
inside this run and report original plan cost for per-method economics.

Allocation up to$8 total; reactive API threshold$2 plus in-flight margin.
Independent35minGPU/workercleanup,workerTTL40,controller45minbackstop; completion
watcher shuts compute and allows180s artifact retrieval before controller shutdown.
No invoice hard-cap claim; remaining account billing is not exposed to credentials.
No new GPU/worker launched before code validation and duplicate-resource check.

Five regression tests validate source identity (reversing import-only rewrites),
control request/action parity including native done takeover, unchanged planning
and takeover with checkpoints, shared exact plan reuse, and shared spend accounting.
Historical six-task results are diagnostic; this remains a development pilot.

Command:
```
python -m harness.runner --agent router --arms anirudh_control anirudh_checkpoint \
 --run anirudh-additive6-v1 --tasks tasks/vote_paired6.json \
 --shared-checkpoint-plan --seed-key g4 --repeats 1 --max-steps 60 \
 --ondemand 6 --spot 0 --budget-usd 2 --max-consecutive-voids 2 --stop-grace 20
```

## Launch status

Started 2026-11-27 07:41 UTC from code commit 54a328f. Runner confirmed
12 attempts on 6 slots. Controller-side completion watcher, 35-minute
GPU/worker deadline and 45-minute controller shutdown were verified active.
Local validation: 173 passed, 2 existing integration tests deselected; remote
source-parity and GPU-cleanup validation: 14 passed. Results pending.

## First paired result and additive advice-context extension

All 12 attempts finished: control 6/6, assistive checkpoints 6/6. API cost with
full plan cost attributed to each arm: control $0.48305 ($0.08051/success),
checkpoints $0.41964 ($0.06994/success). Actual paid API across both was $0.79563;
shared planning avoids paying twice. GPU/AWS are separate, not included here.
Six development tasks cannot establish superiority; two are infeasible tasks
where correctly declaring infeasibility counts as benchmark success.

New run: `anirudh-context6-v1`, only `anirudh_checkpoint_context`, the same six
tasks, seed g4, one repeat. Reuse all six exact saved plans from the paired run;
do not rerun either comparison arm. Keep source plan cache files unchanged and
attribute their original plan cost to this method as well. Same L40S and six
parallel t3.medium workers; existing controller only. Incremental allocation
up to $4 total, API threshold $1 plus in-flight margin, 30-minute worker/GPU
backstop and 40-minute controller shutdown; completion cleanup remains armed.

Only change from checkpoint arm: if two consecutive valid Holo reports say
NOT_MET for the same expected state (case-insensitive exact text), enrich an
already-triggered stall advice call with those reports, each field capped at
500 characters. Reports describe previous observations, are explicitly unverified,
and may already have been corrected by the latest action. All triggers, cooldowns,
call limits, planning and final takeover remain identical. Other statuses or
missing reports never trigger calls or suppress independent checks. Exact text
matching is deliberately conservative; record enrichment frequency to distinguish
an inactive treatment from a useful or harmful treatment. No automatic semantic
matching or extra model calls. This is a sequential extension with reused controls,
not a newly randomized concurrent three-arm trial.

## Advice-context result

All six extension attempts finished. `anirudh_checkpoint_context`: 5/6,
actual incremental API $0.30246; comparable API including reused plans $0.40952,
or $0.08190 per success. Impress 841b50aa failed; the other five passed.
Crucially, checkpoint_advice enrichment count was ZERO across all six attempts.
The two-consecutive-NOT_MET/same-expectation condition never enriched an advice
call. This result does not measure a benefit or harm from evidence injection;
it is effectively another stochastic run of assistive checkpoints. Do not scale
this inactive treatment as a validated separate method. Need a development test
that actually exercises enrichment before a full comparison of that addition.

Assistive checkpoints' first paired result remains 6/6 at $0.41964 vs control
6/6 at $0.48305 (13.1% lower API cost). These six-task observations are promising
for cost but do not establish accuracy superiority or reliable savings.
Both controller-side completion logs report WATCHER_FINISHED after cleanup;
local result watcher also confirmed all six extension results and run completion.
