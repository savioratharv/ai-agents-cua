# Simple Probe pilot

Candidate, not a demonstrated accuracy or cost improvement. Same four tasks in
`tasks/transition_guard_smoke4.json`, repeat 1, seed g4, 60 steps. Reuse the frozen
historical baseline rows from `results/transition-guard-v2/baselines.json`.
Historical plan_stall: 4/4, $0.12720 API. Holo Probe: 3/4, $0.12767 API.

Changes: plain-text Opus plan requested under 180 words, at most two WHEN / EXPECT /
IF WRONG checkpoints. Existing Holo progress schema only; no gate IDs, scope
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
