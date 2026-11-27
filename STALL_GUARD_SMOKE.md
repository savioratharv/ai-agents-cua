# Stall detection comparison — six new attempts

User narrowed the launch to six new attempts; do not rerun baselines.
Run `stall-guard6-v1`, only `vote_recovery_guard`, six tasks from
`tasks/vote_paired6.json`, repeat1, seedg4, max60steps, five-way voting.
Copy and validate all six saved full plans from `demand-recovery6-v1/recovery_plans`
into this run before launch. No new planning calls. Attribute the original
$0.09967 planning cost to the standalone result, separate from physical spend.
Reuse `demand-recovery6-v1` no-cache recovery as the identical-plan comparator.
Reuse earlier voting control as historical context only: its initial plans differ.

Estimate $2–4 additional total; API threshold$1plus in-flight margin. Six t3.medium
slots, one L40S(maxseq8), one existing controller. Independent35minute GPU/worker
and45minute controller deadlines plus normal-completion cleanup. No larger run.

Corrected detector compares480x270grayscale images in24x27pixel tiles, using
intensity difference>16 and at least1%changed pixels in any tile as progress.
Unlike a whole-screen fraction, this can notice small field edits. Require at
least3quiet observations plus either three identical actions or a repeated
two-action cycle. A distinct focus/select/type/commit sequence alone does not
trigger early recovery. Eight quiet observations remain an escape hatch for
real stalls with varied actions or indefinite waiting. All signals are heuristics,
not semantic proof of success or failure. Moving cursors/animations can still
mask stalls; excessive sensitivity and missed stalls must be inspected.

Regression tests cover small-field changes, normal editing sequences, repeated
failed actions, cycles, long-stall fallback and reset on progress. Baseline
request/action/advice parity is checked. An import-order issue in shared Opus
spend accounting was also fixed by explicitly binding the reference router's
counter to the run-wide counter. No pinned vendored source was edited.
Twelve focused tests pass. Replay previous VLC screenshots remotely before
launch where available, without model calls or evaluator contents.

Comparator choice: voting is the highest reported full-dev hybrid mean score
(83.9%, screenshot-derived); assistive completion takeover has the highest
locally verified hybrid full-pass count91/114but substantially higher API cost.
This smoke compares the exact voting policy and the current cheap candidate,
not an assertion that six tasks establish a new overall best.


Launched2026-11-27 17:36:34EST (22:36:34UTC): exactly6attempts on6slots,
only vote_recovery_guard. All six saved plans validated against task instructions
and copied before launch. Remote12focused tests passed. Offline screenshot replay
of all12prior trajectories had no missing images, suppressed both old VLC advice
signals, and produced no new signals. This is replay evidence, not a live rescue
or success guarantee. No project workers were active before launch. Watcher,
35minute cleanup deadline and45minute controller stop verified active; compact
sync, utilization sampling and completion follow-up started.

Completed: [six-task results](STALL_GUARD_RESULTS.md).6/6, no new API calls;
standalone API$0.09967including saved plans. API cheaper, VLC slower(42steps).
GPU stopped; workers terminated per runner logs; controller verification pending.
