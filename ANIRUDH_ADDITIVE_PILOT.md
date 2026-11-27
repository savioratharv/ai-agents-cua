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
