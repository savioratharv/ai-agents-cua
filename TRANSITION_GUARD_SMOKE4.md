# Corrected transition guard: four-task pilot

Status: stopped early at 17:03:53 UTC on Nov 26, after launch at 16:56:14.
All four tasks started; zero scored. Recorded API subtotal $0.26429 (four plans,
five repair calls); interrupted requests may add charges. Not an accuracy result.
User approved up to $3 total; no further pilot launched.

Tasks: tasks/transition_guard_smoke4.json contains the four tasks that started in
the interrupted pilot (Chrome, Calc, multi-app chapter download, terminal settings).
Use the existing same-task plan_stall and Holo Probe results. One repeat, seed g4,
60 steps; arm transition_guard at code 230bda2. No policy changes mid-run.

Launch configuration: four t3.medium workers, one existing t3.medium controller, one
L40S deployment with max_seqs=8. API reactive threshold $0.50, 20-minute deadline,
worker TTL25, controller shutdown backstop35, independent completion watcher with
180-second evidence-fetch window. Reserve the remainder of the $3 for in-flight
API requests and infrastructure. These are operational controls, not a provider
invoice cap. Stop early on repeated protocol loops, two agent/evaluator errors,
or invalid repairs. Preserve interrupted costs separately; report GPU separately.

Before launch: sync the corrected router and all cleanup helpers, run controller
checks, verify no existing project workers/GPU, arm the deadline, then launch and
start the independent watcher. Retrieve compact artifacts before shutdown.


## Live diagnosis

The parser fix did not make the gate design usable:

- Terminal repeatedly supplied ON_TRACK plus visible UUID/current-size evidence
  while proposing the set command. The gate required MET. Opus repair explicitly
  said the precondition was satisfied and no repair was needed, but Holo resumed
  the same blocked report. Task progress and action preconditions are different
  concepts; one status field cannot safely stand for both.
- Calc's G2 selector was the generic OK button intended for Pivot Table Layout.
  It intercepted OK in the earlier Append Sheet dialog. Opus explicitly said G2
  had not been reached. Repeated holds blocked legitimate setup actions and paid
  recovery eventually clicked the button. Gate scope must include the relevant
  UI state; matching a button-label substring alone is insufficient.
- Chrome also invoked repair; the task was interrupted before a score. The
  chapter-download task reached 13 steps without repair. Do not count either as
  a success or failure.

Recorded task subtotals: chapter download $0.03475, Chrome $0.05562, terminal
$0.05713, Calc $0.11679. Baselines on these exact task/repeat keys: historical
plan_stall 4/4 for $0.12720; historical Holo Probe 3/4 for $0.12767. Baseline source
rows are preserved in results/transition-guard-v2/baselines.json. Pilot events
are in diagnostic.json; raw compact trajectories remain local. No claim of
non-inferiority, cost advantage, or improvement can be made from this aborted run.

Infrastructure separately: L40S app deployment lifespan 7m41s including warmup;
this is not measured GPU utilization or an invoice charge. Four t3.medium
workers verified terminated. Modal ap-o7RxZBLpLNcPXQBvwwc2mC independently verified
stopped with zero tasks. Initial cleanup state verification returned uncertain
while stopping propagated; subsequent check and cleanup succeeded. Controller
shutdown command succeeded after retrieval; final console verification was
blocked by a closed native browser-control pipe. Do not claim independently
verified Stopped from stale console data. The separate shutdown backstop remains
armed. No unrelated workloads were modified.

Before any further cloud run: replay these observed false blocks offline. Test
UI-scope collisions (Append Sheet OK versus Pivot Layout OK), distinguish
precondition assessment from ordinary progress, and make a no-repair-needed
handoff resolve rather than repeat the same block. Preserve unknown evidence as
unknown; do not simply accept ON_TRACK as proof. Any revised mechanism must still
prevent actual unmet preconditions without forcing extra paid verification.
Do not expand this version. The older methods remain the measured reference.

Cleanup follow-up: controller Stopped independently confirmed by a later refreshed AWS console. No benchmark restart occurred during screenshot-probe preparation.
