# Opus-to-Holo transfer audit — 2026-11-26

Status: offline investigation; no new paid runs. This is a hypothesis, not a demonstrated performance improvement.

## Available evidence

Fetched origin and inspected main, done-gate-takeover, and anirudh/vm-done-check. G2 Holo and G3 Opus summaries are tracked; original trajectories are not. .gitignore explicitly keeps trajectories and screenshots local. Local G2/G3 directories also lack trajectories. The 114 probe-dev60-v1 trajectories are available locally.

Joining G2 scored failures to full-credit G3 results (g3-opus plus g3-opus-always) gives 69 unsuccessful Holo attempts across 44 tasks. Twelve of these pairs have an Opus FAIL termination with full credit: correct infeasibility must be analyzed separately from successful execution. These are historical, outcome-selected comparisons, not a matched controlled experiment.

## Concrete counterexample in our available trace

Task d68204bf-11c1-4b13-b48b-d303c73d4bf6, holo_probe repeat 1, score 0; historical Opus DONE with full credit. Opus original actions are unavailable, so no claim is made about its solution.

Our recorded Holo actions used an image width of 962, computed w=W//3, cropped three equal-width boxes, and created an output of width 3*w=960. The agent subsequently described 960x1280 as matching the original 962x1280. This is a directly observable contradiction in the recorded actions and claims, independent of the benchmark evaluator. It is not established as the sole cause of the score.

The same trace describes blue in the middle as coolest, then declares that warmest-to-coolest ordering is satisfied. This supports investigating contradictory evidence, rather than trusting a MET label. Screenshots have not been inspected here, so visual claims remain agent reports, not independently verified observations.

## Transfer hypothesis

Represent reusable procedures as applicability, prerequisites, operations, invariants, observable completion evidence, and recovery conditions. Retrieve them locally; Holo produces the task-specific plan without a mandatory Opus call. Do not retrieve benchmark solutions, expected evaluator answers, fixed coordinates, or same-task demonstration answers for held-out evaluation.

An example general invariant is preserving image dimensions unless resizing or cropping was requested. Another is treating contradictory measurements as unresolved, even when the status label says MET. These are candidate procedures, not rules validated on live tasks.

Keep Opus takeover available. Its input should contain the unmet objective, observations with provenance, executed actions, relevant procedure, and remaining requirements. Its exit should be an observed recovery condition, bounded by a hard call/token allowance; exhaustion is unresolved, never implicitly successful. Preserve executed actions and explicit verified/unverified state when handing back.

## Experiment sequence

1. Obtain existing G2/G3 trajectories from their owner/storage; no paid Opus regeneration solely for this audit.
2. Compare observable actions, tool results, observation collection, and explicit state; do not rely on hidden reasoning access.
3. Derive procedures on development task families, separating both repeats together. Freeze procedures before evaluation on other development families; leave G5 untouched.
4. First ablation: retrieved procedures plus Holo planning versus the existing method, holding takeover, action tools, and budgets fixed. Reuse historical Atharva baselines only where task/seed/settings align; label historical comparisons.
5. Then independently test recovery-objective takeover. Successful teacher traces alone cannot prove intervention benefit in a diverged state.
6. Report completion, API dollars/success, API dollars/task, offline procedure-construction cost, and GPU/AWS separately. Matching Opus remains unproven until a suitably powered paired evaluation with a predeclared acceptable performance margin.

## Implemented first ablation (not yet live-tested)

`holo_local_plan` removes the paid initial plan, injects a generic local planning
scaffold, and asks Holo to state a short plan alongside its first ordinary action.
Explicit plan text is retained in Holo history and supplied to later Opus repair;
absence is logged, not fabricated. The generic scaffold is manually written,
not a learned/retrieved teacher procedure. This isolates whether removing the
mandatory planner is viable before investing in teacher-trace extraction.

All Holo Probe inspection, escalation, two-takeover allowance, three-action bursts,
repair tools, handoff history and episode accounting remain unchanged. No new
completion gate or recovery policy is bundled into this ablation. Missing plans
and confidently incorrect reports remain possible and must be measured live.

Offline validation: 49 tests passed in tests/test_offline.py, including new tests
for zero initial Opus calls, explicit plan retention/reset, unchanged repair burst,
and executed-action handback. Two existing runner tests could not run successfully
because local OSWorld example JSON files are absent. No live benchmark claim.

## Follow-up from the local planning pilot

The live ablation did not meet its target: seven scores recovered, five passes,
two failures; even a final VLC pass would leave it below historical 7/8. See
LOCAL_PLAN_PILOT.md for complete limitations. Do not expand it as-is.

The Calc repair trajectory explicitly describes a pixel/normalized-coordinate
mistake. A separate `holo_pixel_repair` arm now preserves the original Holo Probe
planning, detection, action allowance and handback, but requests repair coordinates
in the advisor screenshot's 1280x720 pixel space. A strict adapter converts them to
Holo coordinates and logs both representations. Invalid/noninteger/out-of-range
coordinates are rejected, never guessed or clamped. This matches the coordinate
convention of Opus-alone; it still uses the existing JSON advisor interface, NOT
the native Anthropic computer tool. No native-tool equivalence or accuracy gain is
claimed. This arm has NOT been live-tested or selected for a larger run.

Offline validation: 14 adapter/shutdown tests passed and 50 router/offline tests
passed (two local fixture-dependent runner tests deselected). The actual current
controller deployment has only the earlier pilot code, whose 80 tests passed;
the new adapter has not been synced or run there. Tests establish coordinate
conversion and history consistency, not that Opus will locate the right object.

The watcher now supports `--shutdown-delay 180`: cleanup completes first, then
it sleeps before invoking `shutdown -h now`. Future launches must use this option
without an external `shutdown -h +3` suffix, and retain an independent hard timer.
Tests cover ordering and refusal to power off early after a cleanup exception.
This change cannot recover already-missed artifacts or prove current cloud state.
