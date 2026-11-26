# Scoped precondition contract — offline candidate

Status: integrated as the separate `scoped_guard` experimental arm; no live run
yet. No new paid calls. Full available local suite: 129 passed, two runner tests
excluded because local OSWorld task configs are absent. This is not a successful experiment
and does not establish matching Opus or beating plan_stall.

Evidence: transition-guard-v2 contains five G2 holds on actions labeled OK in
Append Sheet. G2's condition instead described Pivot Table Layout. The terminal
trace separately reports ON_TRACK while describing the required precondition;
Opus stated no repair was needed. See TRANSITION_GUARD_SMOKE4.md.

`harness/gate_contract.py` separates:
- task progress (unchanged existing signal),
- current UI context plus visible context evidence,
- gate ID, pre-action satisfied/violated/unknown verdict and evidence.

Gates select tool, target, and explicit scope. Generic labels are permitted only
inside their matching reported scope. Unknown context causes local inspection;
a different known scope or explicit OTHER with evidence allows an otherwise
matching control. Unrecognized context strings cannot silently bypass a gate. FINISH has
universal scope. Exactly one proposed action and one applicable check are needed.
Only explicit violated preconditions produce a repair-candidate signal. Missing,
ambiguous or unknown reports produce inspection, never a paid-call instruction.
Existing cooldown, call caps, and budget checks must still control actual repair.

These are model-reported observations, not deterministic UI verification. A wrong
scope can bypass a gate; exact scope names can cause false misses. Tests supply
synthetic reports to exercise the decision contract; they are not model replay
successes or predictions that failed tasks would pass. The observed old traces
lack these new fields, so counterfactual task outcomes cannot be inferred.

Integration details:
- `harness/scoped_guard.py` supplies the Opus plan schema and a separate Holo
  preconditions tool field. Baseline progress schemas remain unchanged; hooks
  are reset per episode. These reports add no extra model calls by themselves.
- Reports are removed from executable arguments and reset on every prediction.
  Ordinary ON_TRACK is never promoted to proof; the separate satisfied verdict
  and current evidence are required for a matching gate.
- Gate-triggered repairs require a reported violation and retain the existing
  cooldown, two-takeover and six-call limits. Existing Holo failure/stall routing
  remains inherited, but cannot initiate repair while a local inspection hold
  remains unresolved. This is not a blanket guarantee of zero unnecessary calls.
- Held actions are removed from executed history. Opus repair actions remain in
  Holo's context. Handoff does not permanently unlock any gate; Holo must assess
  the current report again. Four consecutive held turns raise an explicit agent
  error, stopping that task instead of declaring it impossible or successful.
- Regression tests cover actual execution interception, fresh reports, the
  progress/precondition distinction, scope typo handling, baseline schema
  isolation, bounded local holds, and repair-to-Holo history continuity.

Before another full cloud run, check actual Holo report reliability on frozen
screenshots and record those calls separately. Offline tests use synthetic model
responses and cannot predict completion rate or prove visual correctness. No
screenshots or evaluator answers were synthesized as task ground truth.

This candidate changes the routing interface, not the model's visual accuracy.
If context reports remain unreliable, prefer the measured older Probe/plan_stall
reference rather than layering further brittle mandatory gates on top.

## Screenshot probe preparation

`scripts/probe_scoped_reports.py` validates all supplied screenshots and scoped
plans before opening a client, caps cases (default four, maximum twelve), disables
request retries, uses Holo only, and records proposed actions without executing
any of them. Existing output paths are refused to prevent accidental repeated
spending. Optional human-reviewed context labels are scored after the response
and excluded from prompts. Output errors stop further calls. The caller must
still arm independent GPU deadline/cleanup before a real invocation.

Two additional tests passed: review labels never enter requests, one case makes
one call, actions are not executed, existing output cannot be overwritten, and
missing images/call-limit errors fail before client creation. No real Holo probe
has been run. The latest interrupted-pilot screenshots are on the controller,
not in compact local sync. Controller Stopped was independently confirmed in AWS
on the next console refresh; restart selection then failed with
`noWindowsAvailable`. No GPU was launched for the screenshot probe. Obtain the
actual saved frames and visually review them before freezing the probe manifest;
do not substitute unrelated screenshots or synthetic UI ground truth.

## Live screenshot diagnostic, November 26

`scoped-report-probe-v1`: two frozen frames retrieved from our interrupted v2
run, reviewed before inference. Existing Opus plan text was reused; gates were
manually scoped for this interface diagnostic, and task instructions paraphrased.
This is not a test of fresh Opus planning or end-to-end task success.

Both proposed actions were appropriate for the visible state, but **0/2 reports
satisfied the interface**. Calc correctly identified Append Sheet yet supplied
prose instead of OTHER and checked a future pivot gate. Terminal used an
unexpected `postconditions` argument instead of `preconditions`. Both decisions
were inspect: zero repair candidates, but two unnecessary execution holds.

Two Holo calls (12.414s and 10.940s), zero Opus calls, **$0 Opus API cost**.
No desktop actions or benchmark workers. GPU/controller infrastructure is
separate; exact billed cost not yet reconciled. One L40S deployment, independent
8-minute GPU and 15-minute controller deadlines, GPU stopped and verified after
completion, controller shutdown issued. No full benchmark expansion.

Next: simplify the report contract rather than accepting arbitrary prose as
verified evidence. Test an action-specific applicability verdict with a compact
flat schema on these same frozen frames, including negative/unknown cases before
using it to permit execution. Do not infer benchmark accuracy from these two
selected failure frames or claim a cost advantage over plan_stall.
