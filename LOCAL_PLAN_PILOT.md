# Local planning pilot — frozen before launch

Status: launched Nov 26 at 08:05 UTC (03:05 EST), run `local-plan-v1`. No scores yet at launch.

Eight tasks, one per sampled domain, generated with seed 261126 from G4 by
`tasks/make_local_plan_pilot.py`. Selection does not read outcome scores. Excludes
d68204bf, whose trace informed the scaffold. Both scaffold and selection remain
development work; these are not unseen benchmark families or G5 confirmation.

Run only `holo_local_plan`, repeat 1, seed key g4, 60 steps, pinned OSWorld and Holo,
existing L40S configuration. Reuse baseline rows; no new baseline calls.

Frozen historical subset:
- plan_stall: 7/8 full passes, $0.29716 API.
- holo_probe: 5/8 full passes, $0.62694 API.

These baselines were joined after task selection. Hardware, plans and execution
time differ, so comparisons remain historical. Eight attempts diagnose feasibility,
not statistical equivalence to Opus. Report per-task Opus historical coverage and
correct-infeasibility separately; do not assume every historical pass is a GUI solution.

Treatment: no paid initial plan; short Holo plan plus manually written generic
procedural/evidence guidance. Existing Probe repair and handback are unchanged.
Track whether explicit plan text was emitted, missing checkpoints, false DONE,
takeovers, repair actions, API cost and full passes. This is not a teacher-distilled
skill library; original teacher trajectories are still unavailable.

Proposed maximum reservation: $5 additional (API $2, Modal $2, AWS $1), expected
roughly $2–4 using four workers and one L40S. Requires current AWS spend/access
reconciliation before launch, not a new permission request. Use a 45-minute hard
run deadline, existing controller only, scoped worker cleanup, GPU watcher and
controller shutdown after compact result retrieval. Confirm all cleanup mechanisms
before starting inference; stop on two infrastructure/agent errors. An API stop
threshold is reactive and needs in-flight margin; it is not a provider invoice cap.

Infrastructure preflight, Nov 26: browser shows existing osworld-controller stopped,
no OSWorld workers in us-east-1 instance list. Local AWS profile lacks DescribeInstances;
use existing authorized console session to manage controller. Modal current-month
workspace metered total $36.40269850 before credits; workspace contains unrelated
projects, so do not modify their active apps. AWS lifetime cost is not reconciled.

Expand only if the pilot suggests preserved completion and lower API cost; inspect
failures first. Any change after viewing results requires a separately named version.

## Launch evidence

Existing controller reused; no duplicate. Controller suite: 80 passed. No active
project-tagged workers before launch. One L40S deployment with max sequences 8,
four t3.medium slots, eight attempts, reactive API threshold $1 within the $2 API
reservation. Watcher and 45-minute systemd deadline independently verified active;
controller shutdown backstop armed before inference. Compact local watcher started.

AWS console billing was accessible on Nov 26 at 03:01 EST: account-wide EC2 usage
$91.94 before credits, predominantly unrelated m7i/g6e workloads; t3.medium and
t3.large reported $1.02 plus $0.04 T3 credits. Billing lags. Project summaries contain
55.67 episode-hours across 288 attempts, $2.32 medium base-compute proxy and $19.14
API row totals. Startup, idle time, storage and interrupted work are not fully in
these proxies; use overhead allowance, not these figures as invoice totals. The
small new reservation was judged within the standing project budgets. No claim
of an exact provider-enforced lifetime spending guarantee.
