# On-demand recovery and prompt-cache smoke

Authorized 2026-11-27: user requested the new flow and a small test.
Run `demand-recovery6-v1`, six existing tasks from `tasks/vote_paired6.json`,
12 attempts: `vote_recovery` versus `vote_recovery_cache`. Same five-way voting,
original Opus planning prompt, max60 steps, seedg4, repeat1. The two arms share
one fresh full initial plan per task to isolate caching. No speculative branches.

Recovery replaces the existing stall advice call; no extra model call is added.
Triggers retain repeated-action and unchanged-screen signals, cooldown4 and the
existing advice cap. The halfway-budget trigger is disabled: elapsed steps alone
are not evidence of being stuck. These signals remain imperfect indicators.

Opus sees a stable task/plan prefix, current screenshot, previous recovery advice,
and actions since the last call. The first recovery sees all actions so far.
It returns a specific correction, visible success evidence and original-plan
rejoin point. Holo retains its full normal action/advice history. No new takeover.
No evaluator fields enter prompts. No verified checkpoint is invented where the
harness has not independently verified one.

The cache arm adds an ephemeral cache breakpoint to the stable task/plan prefix
only on recovery calls; no cache write is purchased on initial plans. The no-cache
arm sends identical content without that marker. Cache writes cost money and may
not pay back with only one recovery. Record gateway cache-write/read tokens and
actual token-accounted cost, including no-hit outcomes. Do not pad prompts to
qualify for caching. Context retention does not imply free server-side memory.
Official reference: https://platform.claude.com/docs/en/build-with-claude/prompt-caching

Compare to the already-run `vote_control` (5/6, $0.10465) and `vote_contingency`
(6/6, $0.20716) on these tasks; those are historical independently planned runs,
not a fresh identical-plan control. Cache ablation is paired within this run.
Report standalone API cost attributing the shared initial plan once to EACH arm,
and physical spend separately to avoid making reuse look artificially cheap.

Estimate $3–6 additional total; API threshold $1.50 plus in-flight calls. One
existing controller, six concurrent t3.medium workers, one L40S(max sequences8).
45-minute GPU/worker deadline, 55-minute controller deadline, completion watcher
with bounded retrieval window, compact local sync. Stop early on two agent/eval
errors. Record measured utilization and separate API/GPU/AWS accounting. No
larger run or repeated tuning launch is part of this smoke.

Preparation: seven focused tests passed, covering baseline plan preservation,
clock-only trigger suppression, real stall detection, context persistence,
stable cache prefix/current screenshot, task reset and shared-plan accounting.

Broader local suite:184passed,2failed because local OSWorld task-config source
files are absent (the same pre-existing integration prerequisites). Run focused
and available full tests on controller before GPU/worker launch.

Launched 2026-11-27 16:27:36EST (21:27:36UTC), code22fede5. Runner confirmed
12attempts on6slots. Remote checks:184passed,2pre-existing integration tests
excluded. Independent deadline timers and completion watcher confirmed active;
compact result sync and GPU utilization sampling started. Existing controller
reused; no project workers were running before launch.

Completed: [results and accounting](DEMAND_RECOVERY_RESULTS.md). Both arms6/6;
standalone API$0.11577/$0.11733. Cache write875tokens, zero reads. Both recovery
calls were on-track false alarms; no proven rescue. All experiment compute off.
