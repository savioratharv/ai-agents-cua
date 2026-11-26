# Transition guard v1 — small integrated harness pilot

Status: stopped early Nov 26 at 16:43:54 UTC after launch at 16:35 UTC. Four tasks started, zero scored; this is an interrupted diagnostic, not 0/8 accuracy. Explicit user request: try the new run;
Opus planning retained. Same eight tasks as local-plan-v1, repeat 1, seed g4,
60 steps. Reuse historical plan_stall (7/8, $0.29716 API) and Holo Probe
(5/8, $0.62694 API); no baseline reruns. Historical Opus 7/8, cost unavailable.

One Opus call produces a compact execution plan plus at most three pre-action
gates. Deterministic selectors match action tool and target text, not coordinates.
Before a matched action executes, the harness requires a fresh Holo MET report
with the gate ID and visible evidence. Otherwise it discards the action, records
NOT EXECUTED, and asks Holo to inspect. Four same-family operations with missing
progress also cause a hold even when coordinates change. Two unresolved holds
can schedule repair, subject to cooldown, two takeovers, six total repair calls,
and at least five remaining episode steps. Executed repair actions use explicit
pixel conversion and remain in Holo history. Held calls still consume episode steps.
A final FINISH gate applies to every answer; prior milestone evidence cannot unlock it.

This is an integrated feasibility test, not an isolated causal ablation. It
combines compact planning, transition holds, missing-evidence detection, and pixel
repair. It does not repeat the no-Opus-planner experiment. Report all components.
Evidence is still model-reported, not a deterministic UI verifier. Selectors can
miss unexpected labels and reports can be confidently wrong. Do not claim this
solves verification, reproduces native Opus tooling, or establishes novelty.

Budget reservation: $5 additional, API $2 / Modal $2 / AWS $1; expected $2–4.
Four t3.medium slots, one L40S, 45-minute run deadline, worker TTL45, separate
controller shutdown backstop. Reactive API threshold $1 leaves in-flight margin;
this is not a provider-enforced invoice cap. Watcher stops GPU/workers at completion
or two agent/evaluator/invalid-repair errors, then uses --shutdown-delay 180 for
artifact retrieval before powering off. Do not use shutdown -h +3 as the fetch window.

Do not expand without promising same-task completion and cost. Tasks used for
failure analysis are development diagnostics, not held-out confirmation. G5 untouched.
Tests cover pre-execution interception, no stale completion permission, changing
coordinate drags, no Opus cost for initial holds, repair cap, history continuity,
late-repair refusal and selector ambiguity. 18 focused tests passed locally.

Launch: controller 97 tests passed; no active tagged project workers or project GPU
app before launch. Existing controller reused. Watcher service and 45-minute timer
verified active, controller 55-minute shutdown backstop armed. Local compact watcher
started. Modal workspace metered month total $52.74718 before credits, including
unrelated projects; retain project attribution and overhead accounting caveats.
Execution code 87ebbc5; no policy changes during this run.


## Early-stop finding

The exact checkpoint-ID equality caused protocol failures: Holo emitted
`G1 verified - ...` and `G1 - Location shows ...`, with MET and evidence, but the
harness demanded exactly `G1`. Repeated holds triggered paid repair. The terminal
and Chrome traces expose this failure; four active tasks accumulated 12 holds.
We stopped instead of spending through all eight. No completion-rate or
cost-per-success comparison is valid for this interrupted run.

Recorded API calls: four plans $0.12525, four repair calls $0.10852, total
$0.23377. In-flight interrupted requests can be billed without a saved response;
this is a recorded-call subtotal, not an invoice total. Infrastructure is separate:
one L40S deployment lived 8m44s including warmup (not measured GPU busy time),
four t3.medium workers plus the existing controller. Dollar infrastructure
charges remain unreconciled; do not fold them into API cost.

Saved diagnostic: results/transition-guard-v1/diagnostic.json. Compact trajectories
are preserved locally. No policy was changed during execution. Post-stop fix
accepts a leading exact ID followed by prose, rejects partial/wrong/ambiguous IDs,
and still requires a fresh MET report with evidence. 28 focused tests passed.
The fix has not been cloud-tested; no accuracy improvement is claimed.

Cleanup: Modal app ap-n1A4eJdSxxYDvgzs8JwzDa verified stopped with zero tasks;
all four worker instances verified terminated. Controller independently verified Stopped in the refreshed AWS console after
retrieval. Unrelated workloads were left untouched.

## Follow-up fixes (offline)

Descriptive IDs are accepted by the previous parser fix. Additionally, a fresh
MET report with evidence but a mismatched ID or multiple proposed actions now
gets a protocol-only hold: Holo receives an explicit field-format correction,
the action remains unexecuted, and that hold cannot schedule paid repair.
Only repeated evidence holds count toward gate-triggered repair. This does not
verify the truth of Holo's evidence; unresolved formatting can still exhaust the
step budget. Existing independent stall/error routing remains in place.

Cleanup now enumerates the named Modal deployment, stops active matches by app
ID, and verifies stopped state with zero tasks. Concurrent/already-stopped
responses are judged by observed state, not CLI exit code. A stop timeout still
allows state verification and final artifact fetching. Unknown state is reported
as failure. Controller cleanup still attempts worker termination even if GPU
verification fails; it does not report successful cleanup in that case.

Validation: 38 focused tests passed; broader local suite 115 passed, with two
runner integration tests excluded because the local OSWorld task config files
are absent. The full initial invocation exposed those fixture failures and an
outdated watcher mock, which was updated for the verified-stop helper. No paid
run was started for these fixes. Deploy scripts/modal_cleanup.py alongside both
watch_compact_run.py and stop_pilot.py before the next controller run.
