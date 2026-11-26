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
