# routing-inspect-v1 — final 24-attempt pilot

Completed 2026-11-25 at 22:03:42 UTC (17:03:42 EST). All 24 attempts have final scores: 11 successes, 13 task failures, zero agent/evaluator errors and zero voids. Historical baseline was reused without new baseline calls.

## Comparison

| Method | Successes | Standalone API cost | API cost / success |
|---|---:|---:|---:|
| Historical `plan_stall` | 4/8 | $0.50241 | $0.12560 |
| `holo_guarded` | 2/8 | $0.91176 | $0.45588 |
| **`holo_probe`** | **6/8** | **$0.77657** | **$0.12943** |
| `holo_inspect` | 3/8 | $0.48333 | $0.16111 |

Probe is the most promising new variant: two more successes, but approximately 3.0% **higher** API cost per success and 54.6% higher total API cost than the reused baseline. This is an accuracy/cost tradeoff, not a demonstrated cost-efficiency win. Historical Opus-only (`g3-opus`, repeat 1) passed all eight matching tasks; its summary does not record per-task API dollars. We have not matched Opus performance or established a precise cost saving against it.

Standalone costs charge each arm its full planning cost. Actual logged pilot API usage was **$1.55962 over 51 calls**, because eight plans ($0.30602 total) were generated once and reused across three arms. Summing the standalone totals would double-count $0.61204 of shared planning. Usage-based estimates are not provider invoices.

## Paired task outcomes

| Task prefix | plan_stall | guarded | probe | inspect |
|---|---:|---:|---:|---:|
| 00fa164e | 0 | 1 | 1 | 1 |
| 0326d92d | 1 | 0 | 1 | 0 |
| 04d9aeaf | 0 | 0 | 1 | 0 |
| 347ef137 | 1 | 0 | 0 | 1 |
| 415ef462 | 1 | 0 | 1 | 0 |
| 986fc832 | 0 | 0 | 1 | 0 |
| 9ec204e4 | 1 | 1 | 1 | 1 |
| adf5e2c3 | 0 | 0 | 0 | 0 |

## What worked and what remains broken

Probe gives Holo one ordinary inspection/local-correction action before escalating a persistent problem to Opus. It keeps the original repair allowance. Guarded only removes missing-metadata escalation; inspect adds pooled repair calls, a final assessment reserve and shorter repair context. See [protocol](ROUTING_INSPECT_PILOT_PROTOCOL.md) and [failure audit](ROUTING_INSPECT_FAILURE_NOTES.md).

Probe's two failed tasks (347ef137 charts and adf5e2c3 Writer references) each used six repair calls. Together their repairs cost $0.38717: **82.3% of probe repair spending**, or 49.9% of its entire standalone API cost. Repeated unsuccessful recovery is the main remaining cost problem. Simply deleting those calls retrospectively would not prove a safe routing rule.

The traces also reveal unstable free-text checkpoint identity, ON_TRACK clearing unresolved problems before verification, and MET/DONE claims based on intended actions rather than the whole visible outcome. These can prevent necessary escalation. Short handoff serialization can omit the next step even though executed actions remain in Holo's history. Inspect recovered the chart task that probe failed, but failed five others; its pooled-repair design cannot be declared a general improvement.

Next candidate changes are stable planner-assigned checkpoint IDs, keeping failures open until explicit observed correction, and a bounded repair episode that preserves a concise next action and checks progress before spending another burst. These are hypotheses, not tested improvements. Do not retroactively relabel this run. Probe's color-task success used neither inspection nor repair, so not every gain can be attributed to the router.

## Infrastructure cost and shutdown

- **Modal GPU only: approximately $2.00**, using 3,690 seconds of deployment windows across all three startups at $0.000542/second for L40S. Includes failed-startup overhead; this is a proxy, not metered GPU billing. Modal CPU/RAM/storage are additional and unreconciled.
- **AWS: estimated $0.40–$0.70**, not invoice verified. This includes the controller/workers and allowance for IP/storage/credits. Billing access is unavailable.
- Combined pilot estimate is roughly **$4–$5 including overhead**, below the $10 reservation (API $6 / Modal $3 / AWS $1). This is not a reconciliation of lifetime account spend. Retained EBS and caches can continue storage charges.
- Final Modal app was confirmed `stopped`, zero tasks, at 22:03:45 UTC; both failed-startup apps were also stopped. AWS API confirmed zero active project workers. Final compact results were fetched and all 24 scores verified before the controller accepted `sudo shutdown -h now` (exit 0). Independent EC2 controller-state verification was blocked by a blank AWS console after shutdown; do not equate the accepted command with an independently observed EC2 `Stopped` state.
- No reliable average GPU utilization was captured for this pilot. Concurrency is not utilization; earlier-run utilization figures do not apply here.

## Limits and reproducibility

These are eight outcome-selected development tasks, one repeat per new arm, 60 steps, with the same fresh plan shared among new arms. Historical plan_stall used independently sampled plain plans and older execution conditions; historical Opus also used different conditions. Comparisons are descriptive, not causal or representative. No held-out G5 tasks were used. Sampling variation remains even with shared plans.

Executed code was synced from a2aab02; later commits add monitoring/accounting/reporting fixes. [Compact final scores](results/routing-inspect-v1/summary.jsonl) and the protocol are committed. Compact trajectories, stats and plan cache were retained locally; full artifacts remain on the stopped controller's disk. No screenshots, credentials or private endpoints are published. Offline controller suite passed 57 tests before launch; seven focused report/accounting/watcher tests passed after the final-fetch fix.
