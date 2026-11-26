# Full development-set comparison — completed

All **114/114 attempts completed**, 57 distinct development tasks × two repeats.
Run `probe-dev60-v1`, unchanged older Holo Probe. Baselines reused byte-for-byte
from Atharva's `g4-dev60` at `8a2baee`; neither baseline was rerun.
See [frozen protocol](PROBE_DEV60_PROTOCOL.md) and committed per-attempt summaries.

| Method | Full passes | Success rate | API cost | API / success |
|---|---:|---:|---:|---:|
| Atharva plan_stall | 85/114 | 74.56% | $3.98012 | $0.04682 |
| Atharva plan_stall_check | 90/114 | 78.95% | $9.88440 | $0.10983 |
| Our older Holo Probe | **82/114** | **71.93%** | **$6.09795** | **$0.07437** |

Probe did not beat either baseline in full-pass accuracy. It costs 53.2% more
API than stall and has 58.8% higher API cost per success. It costs 38.3% less
API than completion takeover, with eight fewer passes. This is a tradeoff
against completion takeover and an unfavorable point estimate against stall.
Do not expand unchanged Probe on the strength of the earlier eight-task pilot.

Probe has 27 zeros and five partial scores; mean score 75.67%. Full passes mean
score>=1. All 114 statuses are done; zero voids, capacity waits, agent errors,
evaluator errors or gave-ups. No missing outcomes or selective reruns remain.

## Paired comparisons and limitations

On identical task/repeat keys, Probe versus stall has 12 Probe-only wins and 15
stall-only wins: difference -2.63 percentage points, task-cluster bootstrap 95%
CI [-13.16,7.89]. Versus completion takeover: 8 wins and 16 losses, difference
-7.02 points, CI [-16.67,2.63]. Bootstrap:10,000 resamples of 57 task clusters,
seed 261126, retaining both repeats. Attempt-level exact McNemar p-values are
0.7011 and0.1516 respectively; repeats are not independent, so these are
secondary diagnostics. The data do not establish statistical superiority.

This is a historical comparison: task IDs, repeats, seed key and nominal 60-step
settings match, but plans and execution conditions differ. Completion takeover
retains its upstream late-step allowance. G4 is a selected development set,
not held-out G5 or a representative OSWorld-wide performance claim.

Probe's 203 paid calls cost $6.09795 including failures. Of $2.44635 in repair
spending, $1.41833 (58.0%) went to attempts that did not fully pass. This is an
association, not a causal measure of wasted repairs. The earlier pilot identified
false completion reports and unfinished repairs; larger-run causal diagnosis
requires inspecting matched failure traces before changing the policy.

## Completion, cost and shutdown evidence

Runner started 2026-11-26 03:05:14 UTC (Nov 25 10:05:14pm EST) and finished
05:42:45 UTC (Nov 26 12:42:45am EST), approximately 2 h 37 m 31 s.
The final log reports `finished: {'done':114,'void':0,'capacity_wait':0,
'agent_error':0,'eval_error':0,'gave_up':0}` and API spend $6.10 over 203 calls.

The completion watcher stopped the Modal GPU at 05:42:57 UTC, **12 seconds after
normal completion**. It did not stop on an error or the 06:34 deadline.
Watcher log: `Stopped worker instances: []` and `WATCHER_FINISHED`.
The runner had already terminated its workers. Controller then shut down.

Local sync stopped at 112 rows; the final two results remained safely on the
controller:873cafdd/r2 passed and adf5e2c3/r1 failed. AWS console access expired,
delaying final retrieval. After access was restored, the existing controller
was briefly restarted solely to fetch artifacts, with a 10-minute shutdown
backstop. All 114 results and final logs were recovered; no GPU or experiment
was restarted. AWS query found zero active run-tagged workers; retrieval
controller was immediately shut down again. AWS console independently verified the controller Stopped after retrieval.

Metered Modal GPU: $5.12099; CPU/RAM/network: $0.28072; total $5.40171 before credits.
AWS billing is inaccessible; allow $1–$3 for run/controller/worker/storage/IP
charges and brief retrieval, not an invoice reconciliation. Estimated total
$12.50–$14.50 including API, within the $26 run reservation. Persistent retained
storage is separate from stopped compute. GPU costs remain separate from the
method's API comparison, as requested for the local-model use case.

The 30-second utilization check during execution measured 100% GPU activity at
all 15 samples. This documents that window, not perfect whole-run efficiency.
