# Transition guard v1 — small integrated harness pilot

Status: launched Nov 26 at approximately 16:35 UTC (11:35 EST), run transition-guard-v1; no live results yet. Explicit user request: try the new run;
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
