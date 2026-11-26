# Same-task Probe comparison — completed

Run `probe-paired-v1`: all 48 attempts completed, eight development tasks × two repeats × three arms. No infrastructure errors or voids. Frozen execution commit `a4b2539`; see [protocol](PROBE_PAIRED_PROTOCOL.md).

| Method | Full passes | Standalone API | API/success |
|---|---:|---:|---:|
| Older Holo Probe | 8/16 | $1.32432 | $0.16554 |
| Shared-plan stall | 8/16 | $1.05296 | $0.13162 |
| Shared-plan completion takeover | 9/16 | $2.28481 | $0.25387 |

Probe matched stall with 25.8% higher API cost. Completion takeover's 347ef137/r1 pass used 63 steps, reflecting its preserved upstream late-repair allowance. Thus its extra pass cannot establish superiority at an identical step budget. These common-plan adaptations are distinct from Atharva's historical plain-plan runs.

Probe versus stall: three treatment-only wins and three control-only wins; difference 0 percentage points, task-bootstrap 95% CI [-18.75,18.75]. Versus completion takeover: one win and two losses; difference -6.25 points, CI [-25,12.5]. Exact McNemar p=1 for both; repeats are clustered within only eight outcome-selected tasks. No held-out or benchmark-wide superiority claim.

Historical reference on these same task/repeat IDs: Atharva plan_stall 7/16 at $0.95262; plan_stall_check 10/16 at $1.91484 (upstream `8a2baee`, g4-dev60). Initial plans and execution conditions differ.

## Failure analysis

Probe made 25 repair calls costing $0.72540; $0.61176 (84.3%) went to failed attempts. Some repairs selected cells without completing the needed edit. Holo omitted 170 structured progress reports, and an Impress attempt declared MET/DONE but scored zero with no repair. Calc chart tasks exhausted 60 steps despite apparent progress. These are failures of detection, repair completion, and action efficiency; additional calls alone are not a demonstrated fix.

Completion takeover also misses failures that reach the step cap before DONE. Six ALREADY_COMPLETE episodes cost $0.39829 in takeover calls. The Writer r2 attempt still scored zero after $0.23799 of takeover calls. A FIXED verdict is not proof of a causal repair benefit.

## Spend and shutdown

Physical API usage: $3.46425 / 139 calls; shared plans paid once, but fully allocated to every arm for standalone comparison above. Modal metered snapshot: GPU $3.21973, CPU/RAM/network $0.17460, total $3.39432 before credits. Worker lifetimes total 12.29278 instance-hours: t3.medium base compute approximately $0.51138, plus controller approximately $0.07280. AWS billing access is unavailable; storage, IPv4 and any CPU surplus charges are additional. Allow $0.70–$1.20 total AWS, making this run approximately $7.56–$8.06, within its $13 reservation, not an invoice reconciliation.

All 48 attempts finished 2026-11-26 02:53:20 UTC. GPU stopped at 02:53:27 with zero tasks. Final worker snapshot: 47 terminated, one shutting-down, none pending/running. Controller shutdown scheduled for 02:56:25 and independently observed Stopped in AWS console. Raw screenshots retained remotely; compact results fetched locally.

Do not interpret the earlier 6/8 pilot as replicated superiority. The user requested a full 57-task development-set evaluation next, reusing historical baselines; that larger evaluation is separate and keeps Probe unchanged.
