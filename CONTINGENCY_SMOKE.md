# Conditional recovery plans on the unchanged voting baseline

Run: contingency-vote6-v1. User authorized a quick smoke test.
Control: exact pinned plan_stall_vote, five samples per Holo step, original
Opus plan, unchanged stall advice, seed g4, 60 steps. No completion takeover.
Treatment: identical, with at most two conditional recovery branches appended
to the planning prompt in the same Opus call. Each gives an observable failure
condition, alternate route, safe reset if needed and rejoin point. No new stall
triggers, checkpoint schema, tool permissions or takeover. Source hashes in
harness/voting_reference/SOURCES.json; only import namespaces changed.

Same six tasks in tasks/vote_paired6.json, both arms, repeat1: 12 attempts.
Fresh plans in both arms because planning is the treatment. Voting-control raw
outcomes for this exact setup are unavailable, so a paired control is necessary.
The historical 83.9% voting score remains screenshot-reported, not independently
verified from raw full-run artifacts. No prior full evaluation is rerun.

One existing controller, six t3.medium workers, one L40S(max sequences8).
Voting requests five candidates/step with original selection/sampling settings.
Estimated additional cost $3–6; API stop threshold $1.50 plus in-flight margin.
45-minute GPU/worker backstop, 55-minute controller backstop; worker TTL50.
Completion watcher and local compact sync; stop early on two agent/eval errors.
Report paired passes, mean scores, API/success, plan/advice costs and calls,
cap failures, latency, vote changes and actual fallback use from trajectories.
Disclose unused branches and truncated plans. No statistical superiority claims
from six development tasks. All larger runs need evidence from this smoke first.

Local focused tests:4passed, including source identity, exact baseline request/
action parity, unchanged stall triggers/call counts, five-candidate sampling and
shared spend accounting. Local disk exhaustion prevented broader tests; generated
Python bytecode was removed and older local logs compressed losslessly. No result
trajectories were deleted. Broader tests run on the controller before launch.

Launched2026-11-27 14:50:25EST (19:50:25UTC), code8897c69. Runner confirmed
12attempts on6slots;181remote tests passed(two existing integration tests excluded).
Watcher, GPU/worker deadline and controller shutdown verified active. Read-only
GPU sampling and local compact result preservation started. Completion follow-up
scheduled every15minutes; no further run is authorized by that monitor.

Completed: [results and trace analysis](CONTINGENCY_SMOKE_RESULTS.md).
Control 5/6, recovery 6/6; recovery had higher API cost per success. Compute off.
