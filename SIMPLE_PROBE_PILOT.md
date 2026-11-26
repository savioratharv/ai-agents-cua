# Simple Probe pilot

Candidate, not a demonstrated accuracy or cost improvement. Same four tasks in
`tasks/transition_guard_smoke4.json`, repeat 1, seed g4, 60 steps. Reuse the frozen
historical baseline rows from `results/transition-guard-v2/baselines.json`.
Historical plan_stall: 4/4, $0.12720 API. Holo Probe: 3/4, $0.12767 API.

Changes: detailed one-time plain-text Opus plan with WHEN / EXPECT / IF WRONG
checkpoints at consequential stages; no artificial word limit. Existing Holo progress schema only; no gate IDs, scope
matching, precondition object, or pre-action report-format holds. Missing reports
cannot request repair. Uncertainty requests ordinary local inspection, not paid
repair. Report-triggered repair requires consecutive NOT_MET reports with a local
action in between; cheap persistent stall detection remains. At most one repair
episode, four calls including handback, with at least five steps left at trigger.
Executed Opus actions remain in Holo history. Reports are model judgments, not
verified facts. Consecutive contradictions can concern different stages; this is
an explicit limitation. False completion remains possible.

First run the two frozen-frame diagnostics with manually compressed prior plans,
no Opus or executed actions. This isolates interface usability, not fresh planning
or task completion. Only expand to four complete attempts if actions are sensible
and no formatting holds occur. Expected diagnostic cost below $0.50; total pilot
reservation $3 including infrastructure and in-flight calls. Benchmark API reactive
threshold $0.50, 20-minute cleanup deadline, worker TTL25, controller backstop35;
independent completion watcher. A reactive threshold is not an invoice guarantee.
Stop on recurring infrastructure failures and do not automatically expand the set.

Validation: 136 local tests passed, two unavailable OSWorld-config tests deselected.
Includes real report→repair→handoff history regression. Benchmark not launched yet.

Additional frozen reference: Anirudh's stall-handoff, same four task/repeat keys,
4/4 for $0.11217 API. All-source rows saved in
results/simple-probe-smoke4/baselines.json. Since both team baselines already
pass all four, this is a regression and cost screen, not evidence of higher
accuracy. Broader paired evaluation is conditional on a promising pilot.

## Saved-frame result

`simple-report-probe-v1`: two Holo calls, zero Opus calls ($0 Opus API), zero
executed desktop actions. Both frames produced appropriate proposed actions, valid
ordinary progress reports, zero holds and zero takeovers. Previous scoped version
held both frames. Input tokens fell from 13,298 to 9,593 (27.9%); combined inference
latency 18.862s versus 23.354s, a single unreplicated diagnostic. This is not a
benchmark accuracy result or evidence of cheaper fresh Opus planning. Plans were
manually compressed from the previous Opus plans to isolate interface behavior.

GPU separately: one short L40S deployment, immediate cleanup followed by an
independent stopped/zero-task verification. Detached seven-minute watchdog armed
before deployment and cancelled only after verified stop. Exact invoice cost not
reconciled. No AWS instances were started this turn.

Four-task live pilot is prepared but not started: the accessible Chrome window
is a different profile and its window menu does not expose the Work AWS window.
An asynchronous request to expose it is pending. No GPU kept idle while waiting.

User steering before live launch: retain a sufficiently detailed one-time Opus
plan. Cost optimization targets repeated takeovers, not plan truncation. The
saved-frame diagnostic used manually compressed plans and does not validate
this updated live planning prompt.

Additional user steering: Holo performs ad hoc checks for unexpected UI states in
ordinary action calls, outside planned checkpoints too. No periodic Opus checks.

Live launch: November 26, 2026, 17:04:51 EST, execution commit d17ec7c.
Four parallel t3.medium worker slots, one existing t3.medium controller, one
L40S max_seqs=8. Detailed planning and ad hoc Holo checks enabled. Remote full
suite 138 passed before final prompt edits; five focused tests passed after
those edits. Independent 20-minute deadline and completion watcher armed,
worker TTL25 and controller backstop35 confirmed. Results pending.

## Completed live pilot

Finished November 26 at 17:17:21 EST (12m30s from runner launch, including
cold start). **4/4 full passes, $0.19195 API, $0.04799 API per success.** Four
Opus plans, zero repair calls/takeovers, zero format holds, one missing progress
report that did not block execution. Zero voids, agent errors or evaluator errors.

| Same task/repeat keys | Full passes | API total | API/success |
|---|---:|---:|---:|
| Our simple_probe | 4/4 | $0.19195 | $0.04799 |
| Atharva plan_stall | 4/4 | $0.12720 | $0.03180 |
| Anirudh stall takeover | 4/4 | $0.11217 | $0.02804 |
| Our historical Holo Probe | 3/4 | $0.12767 | $0.04256 |

Per task: chapter download 7 steps/$0.06229, Terminal 15/$0.03600, Chrome
16/$0.04263, Calc 33/$0.05103. All spend was one-time planning. Accuracy matches
the team baselines here but API cost is 50.9% above Atharva and 71.1% above
Anirudh. Do not call this a cost win. It resolves the observed gating failures;
this tiny selected development set does not establish generalization or prove
takeover quality, because no takeover occurred. Plans were regenerated, so this
is a historical paired task comparison, not a controlled plan ablation.

Infrastructure is separate, exact billed amount not reconciled. One L40S served
the pilot; GPU stopped/zero tasks independently verified. All four tagged worker
instances verified terminated. The controller-side watcher saw a transient
unverified GPU state while stopping and did not reach its shutdown step; the
local watcher verified cleanup, and explicit controller shutdown was issued.
Independent controller shutdown backstop was also armed.

Recommendation: retain detailed planning and the simpler non-blocking reporting
interface. Before expansion, compare on a small mixed set containing baseline
failures too, with a shared frozen plan between repair-policy variants. This will
isolate whether bounded recovery adds value, which this 4/4/no-repair run cannot.
No further paid runs were launched.

Final cleanup confirmation: refreshed AWS console independently showed the
existing controller Stopped. GPU and all pilot workers also verified stopped or
terminated; no project compute intentionally left running.
