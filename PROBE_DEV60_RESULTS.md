# Full development-set comparison

Status: `probe-dev60-v1` launched 2026-11-26 03:05:14 UTC; result pending.
114 attempts queued on eight worker slots; baselines are not being rerun.
All rows below target the same 57 tasks × two repeats. Baselines are reused,
not rerun. See [frozen protocol](PROBE_DEV60_PROTOCOL.md).

| Method | Full passes | API cost | API / success | Source |
|---|---:|---:|---:|---|
| Atharva plan_stall | 85/114 | $3.98012 | $0.04682 | g4-dev60 at 8a2baee |
| Atharva plan_stall_check | 90/114 | $9.88440 | $0.10983 | g4-dev60 at 8a2baee |
| Our older Holo Probe | Pending | Pending | Pending | probe-dev60-v1 |

Historical baselines use different initial plans; completion takeover also has
its preserved late-step allowance. These are development results, not held-out
OSWorld performance. GPU and AWS expenses will be reported separately.

## Progress snapshot — 2026-11-26 03:19 UTC

7/114 attempts scored: five full passes, one partial score (0.99624), one zero.
No terminal agent/evaluator errors; one transient guest connection retry recovered.
At least $0.50264 API recorded in compact trajectories, including in-flight work
(17 paid calls). Cleanup watcher active. This incomplete, completion-order-biased
snapshot does not support ranking methods; the final row remains pending.

## Progress snapshot — 2026-11-26 04:24 UTC

59/114 attempts scored, all status done, no terminal agent/evaluator errors.
Probe: 42 full passes, three partial scores, 14 zeros. On exactly these 59
completed task/repeat keys, historical plan_stall passes46 and plan_stall_check48.
Completed-attempt API: Probe $2.83958, stall $1.85557, check $4.95750.
Probe is currently behind both in full passes and between them in API cost;
this is not evidence of superiority. Completion-order selection remains a caveat.

Including in-flight work, recorded API is at least $3.25761 over110 calls.
Modal metered GPU $2.54916, other CPU/RAM/network $0.13495 before credits;
billing may lag. AWS remains separately estimated. Elapsed about79 minutes,
cleanup watcher active, run continuing under its existing limits.

## Post-run verification — final artifacts pending

Modal confirms this run's GPU stopped at 2026-11-26 05:42:57 UTC, zero tasks.
Local compact sync contains112 scored attempts,81 full passes. Two final outcomes
are not yet retrieved (873cafdd/r2 and adf5e2c3/r1). Do not label this114/114 complete
or invent those scores. Even two additional passes would yield83/114, below both
historical baselines85/114 and90/114. Final API total and stop reason remain pending.
GPU metered $5.12099, other Modal resources $0.28072 before credits.
Controller SSH times out; AWS browser session expired, and restricted credentials
cannot DescribeInstances. Controller/worker final state cannot yet be independently
verified. Existing automatic cleanup and shutdown were armed; this is not proof
of their final state. Need restored AWS console access to retrieve final artifacts.
