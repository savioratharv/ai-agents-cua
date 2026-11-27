# Assistive checkpoints: frozen full development comparison

Authorized 2026-11-27. Run `checkpoint-dev60-v1`.

57 tasks from unchanged tasks/g4.json, repeats 1 and 2, seed key g4, 60 steps
plus native completion-takeover late allowance. Two arms, 228 total attempts:
- anirudh_checkpoint: unchanged pinned plan_stall_check plus Holo self-reports.
- anirudh_checkpoint_context: same plus latest valid checkpoint evidence supplied
  to an existing stall advice call. Any status qualifies; missing latest reports
  add nothing. Report is explicitly unverified and precedes its last action.

No new advice/takeover triggers, holds, extra model calls or handbacks. Reference
source remains pinned to Anirudh branch 33fad6e. Do not change prompts or routing
mid-run. Preserve failures and report infrastructure errors separately.

Reuse existing results/g4-dev60/summary.jsonl baselines (plan_stall 85/114;
plan_stall_check 90/114). Exact task/repeat membership verified before launch.
This is a historical baseline comparison, not a concurrent randomized control.
Both new arms are interleaved with queue seed 261127. Share freshly generated
full upstream plans per task/repeat (cache includes paired seed); charge the full
plan cost to each method in comparison while reporting actual experiment spend
separately. Do not pool six-task pilots into these results. G5 untouched.

Quick validation: replay saved context-pilot trajectories through new advice
plumbing without paid model calls. This verifies nonzero enrichment and identical
call counts, NOT effectiveness. Offline regression tests also check unchanged
planning/takeover, exact upstream source, missing-report handling and budget
accounting. Inspect enrichment frequency on live full-run results; do not claim
an evidence effect if inactive.

Operations: one existing t3.medium controller, eight t3.medium worker slots,
one L40S at max sequences 8. Eight slots previously saturated this GPU in a
sample window; measure current service throughput/latency and utilization rather
than promise 100% utilization. No duplicate project GPU or workers.

Reserve up to $40 incremental: API $24 (dispatch threshold $20 with in-flight
margin), Modal $11, AWS $5. Estimate $30–40; this is not an invoice hard cap.
Existing project budgets remain AWS $100 / Modal $100 / API $200, not reset by
this run. Billing is not fully accessible; do not claim reconciled balance.
Absolute GPU/worker deadline 300 minutes, controller backstop 315 minutes;
worker TTL45 minutes. Completion watcher stops compute and allows180seconds
artifact fetch before controller shutdown. Stop early on two agent/eval errors.

Report pass count, mean score, API dollars including failed attempts, cost/success,
paired wins/losses, task-cluster confidence interval, enrichment count, advice and
takeover costs. GPU/AWS cost separate from API economics.

Command:
```
AWS_INSTANCE_TYPE=t3.medium DEFAULT_TTL_MINUTES=45 python -m harness.runner \
 --agent router --run checkpoint-dev60-v1 --tasks tasks/g4.json \
 --arms anirudh_checkpoint anirudh_checkpoint_context --shared-checkpoint-plan \
 --seed-key g4 --queue-seed 261127 --repeats 2 --max-steps 60 \
 --budget-usd 20 --ondemand 8 --spot 0 --stagger 3 \
 --max-consecutive-voids 2 --stop-grace 30
```

Launch verified 2026-11-27 04:09:59 EST (09:09:59 UTC), execution code693eb9d:
228 queued on8slots. Completion watcher,300-minute cleanup and315-minute
controller shutdown all active. Validation:176 selected tests passed before
adding the repeat-separation test; all9 focused tests and18 remote focused/
cleanup tests passed afterward. Offline real-trajectory replay enriched5of8
existing advice events;3missing latest reports correctly omitted evidence.
A read-only controller-side sampler records GPU activity/memory/power each minute
while the runner is alive. Startup/pending samples are recorded separately.
No full-run outcomes are available at launch.

Operational deadline adjustment, 2026-11-27 08:50 EST:210/228 attempts complete,
zero infrastructure errors,$16.7694 completed-attempt API spend. The last18
attempts may exceed the initial five-hour wall-time estimate. Replace the original
cleanup timers with approximately30minutes additional grace (worker/GPU stop
around09:39EST, controller around09:54EST). This preserves the existing run,
unchanged methods, $20 API dispatch stop, $40 total allocation, and immediate
completion cleanup. It starts no additional experiment and reruns no task.
GPU/worker and controller timers were armed before disabling the earlier timers.
