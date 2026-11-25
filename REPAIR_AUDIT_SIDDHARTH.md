# Holo-checkpoint repair audit — 2026-11-25

Scope: recovered `holo-checkpoint-g4-v1` trajectories and historical
`g4-gap60` summaries. No new API calls, GPU deployment, or benchmark attempts.
No evaluator expected answers were used. Screenshots were not downloaded for
this audit; visible-state claims below are agent reports, not independently
verified artifact diagnoses. Execution code: a4a9065.

## Why the cost increased

The scored subset has 57 attempts (29 tasks), 41 full passes, and $4.92854
recorded API spend. Two evaluator-error attempts and seven interrupted
trajectories are excluded from scored comparisons. Full persisted trajectory
spend is $5.79432, a lower bound because in-flight calls may be missing.

| Scored group | Attempts | Planning USD | Repair USD | Repair calls |
|---|---:|---:|---:|---:|
| Passed | 41 | 1.40407 | 1.37118 | 52 |
| Below full pass | 16 | 0.59620 | 1.55709 | 56 |
| Total | 57 | 2.00027 | 2.92827 | 108 |

Repair accounts for 59.4% of scored API spend. The 16 unsuccessful attempts
consume 43.7% of scored spend and 53.2% of repair spend. These are associations:
difficult tasks attract repair; the table does not prove repair causes failure.

On the 25 attempts shared with historical plan_stall: our 12 full passes cost
$2.97574 ($0.89729 planning, $2.07845 repair; 25 plan + 76 repair calls), versus
11 passes for $1.32454. Five paired outcomes differ: our wins are 00fa164e r1/r2
and 986fc832 r2; losses are 0326d92d r1 and 347ef137 r1. A net one-attempt gain
is not persuasive evidence of superior performance, especially with correlated
repeats, historical controls and an outcome-selected development subset.

The original six-task smoke and this comparison use different task mixes.
Do not interpret the new average as a price increase or GPU utilization issue.
GPU costs are separate from API cost.

## Escalation is paying for missing metadata

In scored attempts, 358/1,528 Holo progress checks were missing or invalid.
The implementation maps absence to UNCERTAIN and escalates after two such
reports, discarding the proposed Holo action. All recorded UNCERTAIN counts in
these scored summary rows coincide with missing/invalid reports.

| Trigger | Repair episodes | Opus repair calls | Repair USD |
|---|---:|---:|---:|
| Two missing/invalid progress reports | 31 | 66 | 1.84320 |
| Explicit NOT_MET | 7 | 19 | 0.48025 |
| Repetition/still-screen heuristic | 9 | 23 | 0.60482 |

Ten metadata-triggered episodes immediately hand back without an Opus action;
three immediate handbacks follow other triggers. Some other metadata-triggered
repairs discover real issues, so they cannot all be removed without impact.
Missing metadata is a serialization/protocol problem, not evidence of a wrong
application state. Malformed examples include ONTRACK instead of ON_TRACK,
missing evidence, and invalid strings; most missing reports contain no object.

In the matched 25-attempt subset, metadata-triggered repairs cost $1.30076 over
46 calls. Subtracting that cost arithmetically leaves $1.67498, still above
plan_stall's $1.32454. This is an upper bound on removable recorded calls, NOT
a counterfactual performance/cost prediction: removing calls changes actions.

## Failure trace findings

* **0326d92d, totals/growth charts (both failed):** one repeat consumes both
  repair episodes on missing reports; the other detects real placement/formula
  problems. The second correction ends after selecting the source formula,
  before copying/filling or verifying the chart. Three primitive actions are
  often insufficient for a completed repair.
* **347ef137, two charts (both failed):** one escalation starts at step 57/60.
  Opus spends the final three actions selecting and rewriting a range; there
  is no remaining step to apply or verify it. Another repeat burns its early
  repair budget getting into the wizard. The trace explicitly notes that the
  drag tool cannot perform Ctrl+drag, motivating a tool-compatible plan.
* **04d9aeaf, annual changes (r1 failed, r2 passed):** trace reports concatenated
  spreadsheet headers; recovery later corrects a wrong fill-down formula.
  Holo's text/key handling and table-entry strategy deserve offline tests.
* **6054afcb, hiding missing-data rows (both failed):** repeated per-row UI work
  consumes steps, and Opus reports some non-target rows hidden accidentally.
  Repair begins as late as step 54. Row coordinates change after each hide;
  plans should use stable row references and supported selection controls.
* **adf5e2c3, references (both failed):** Opus diagnoses text appended inside an
  existing hyperlink; later intervention ends after closing dialogs/undoing.
  One early repair explicitly says nothing is broken. Need a narrow, verified
  exit from hyperlink/list editing before inserting a reference, rather than
  more broad repair bursts.
* **a53f80cd, slides (both failed at cap):** r1 gets two immediate handbacks;
  r2 uses all six repair calls on escaping/selecting/deleting objects. Text-edit
  mode versus object-selection mode is not reliably resolved.
* **986fc832, exact slide color (r1 failed without repair):** Holo claims exact
  formatting is complete. The trace lacks sufficient independent evidence to
  identify the artifact defect. Exact named-color/control-state verification
  is more useful than judging that the slide looks dark red.
* **2fe4b718, GIF (r1 failed; r2 partial credit 0.8283):** checks establish file
  existence/type, not all requested clip properties. The plans diverge in
  tool route; verification should address start, duration, animation and task
  tool requirements. Exact evaluator failure cause remains unverified.
* **415ef462, invoice (r2 failed):** a metadata repair immediately hands back
  with bookkeeping instructions. Holo later claims completion. The trace alone
  does not establish which final file/record requirement failed.
* **d68204bf, image sections (r1 failed):** the plan explicitly uses w//3 and
  creates width 3*(w//3): 962 input columns become 960 output columns. Holo
  treats the cropped width as correct, and Opus's handback endorses it. This
  is a concrete plan defect; its contribution to evaluator failure is not
  independently isolated. Preserve all source pixels and inspect ordering.

## Proposed next version, in priority order

1. **Separate metadata validity from task failure.** Missing progress should
   prompt a formatting reminder inside the next ordinary Holo call, not paid
   escalation. Normalize only unambiguous status spellings; never infer MET.
   Retain independent repetition/error evidence so blindness cannot last forever.
2. **Cheap local correction before takeover.** For explicit recoverable errors,
   let Holo try one concrete fix and compare the next observation. Escalate a
   persistent failure, repeated action, or an error Holo cannot explain. Do not
   merely increase the UNCERTAIN threshold.
3. **Spend a pooled recovery budget on a completed local repair.** Replace two
   rigid three-action bursts with at most the same six-call total, available
   to one evidence-backed recovery. Permit a second burst only for a new error.
   Target a visible postcondition and record observed versus attempted actions.
   Budget any assessment within the pool; avoid an extra paid checker call.
   Never start a repair that cannot be applied/checked before the task step cap.
4. **Improve plans without lengthening them.** Use supported shortcuts and tools,
   robust cell/row references, and one concrete final check per task requirement.
   Preserve image dimensions/pixels; check GIF timing rather than existence;
   inspect named color controls; exit hyperlink/text-edit mode deliberately.
   Keep this lightweight: do not reintroduce the failed all-checkpoints-MET gate.
5. **Shorten repeated repair context.** Advisor.ask is stateless and resends the
   full plan plus 20 recent actions each call. Pass the active requirement,
   observed blocker, last few relevant actions and a compact state summary.
   Scored token-cost accounting is approximately $2.568 input / $2.360 output;
   fewer calls is the primary fix, not merely shorter replies. Preserve the
   current screenshot and action continuity on Holo handback.
6. **Fix experiment bookkeeping separately.** Persist cost on evaluator errors;
   sync compact scores incrementally before shutdown. The two failures that
   stopped the run were evaluator setup errors, not model performance failures.

## Validation before another paid run

Offline checks can demonstrate that missing-report sequences no longer trigger
Opus, explicit persistent faults still escalate, repair calls stay bounded,
late repairs respect the step cap, and handback retains all executed actions.
They cannot demonstrate maintained task success. A subsequent authorized paired
development run should use the same failed and successful tasks and seeds;
include harm checks, full planning costs, and historical limitations. Freeze
changes before running. Do not tune on the reserved held-out set.

No agent behavior was changed and no paid run was started during this audit.
