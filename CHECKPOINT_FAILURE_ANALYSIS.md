# Analysis of checkpoint-dev60-v1

Analysis only: no new paid run or policy change. All228attempts included.

## What the data actually supports

- Assistive checkpoints91/114 versus historical completion-check90/114;API
  $10.20041versus$9.88440. No demonstrated accuracy/cost improvement.
- Direct new-arm comparison: checkpoints-only wins10task/repeat pairs;
  evidence-context wins5. On the31attempts with enrichment, pass counts20vs19;
  on the83without enrichment,71vs67. Four of the five net lost passes occur
  without treatment activation. Do not claim evidence injection caused the gap.
  Activation groups are observational, not randomized causal subgroups.
- Checkpoints-only:89takeovers.78labelled ALREADY_COMPLETE,69fully passed;
  nine did not fully pass, including six zero scores. These78checks cost$4.6818,
  about46%of method API.9FIXEDtakeovers yielded6full passes; this does not prove
  all six were rescues.2takeovers had no parsed verdict and both passed.
- Evidence-context:90takeovers.78ALREADY_COMPLETE,64fully passed,including
  ten zero-score failures among the14non-passes. ALREADY_COMPLETE cost$4.9143.
- Both arms have11attempts ending at the step cap. The existing done-triggered
  takeover never assists those capped trajectories.
- Missing reports:862/2900tracked Holo check turns (29.7%) versus590/2565(23.0%).
  This is report coverage, not a grounding accuracy metric. Overall parse failures
  were2and0; missing checkpoint fields do not imply failed action parsing.
- Mean benchmark scores83.69%and79.29% include partial credit. Some full-pass
  failures are near-perfect (e.g.VLC0.999834); do not treat all non-passes alike.

## Trajectory evidence (not evaluator-derived prompting)

1. Impress841b50aa/context/r1: Holo selected a swatch it identified as Indigo,
   hex55308d, then reported the requested purple condition MET. Opus explicitly
   accepted Indigo as visually purple and said it did not reopen the saved file;
   evaluator score0. This shows loose requirement interpretation and weak
   verification; without inspecting the artifact it does not prove color alone
   caused the failure. No advice evidence was injected on this attempt.
2. Calc4de54231/context/r2: Opus said the saved workbook most likely held the
   expected content because Ctrl+S did nothing, explicitly did not reopen it,
   and returned ALREADY_COMPLETE; score0. Exact artifact failure cause unverified.
3. Impressa53f80cd/checkpoints/r1: Opus checked one title's formatting, inferred
   the other looked the same, did not inspect the saved file, and returned
   ALREADY_COMPLETE; score0. Partial checks were presented as task completion.
4. Calc0326d92d/checkpoints/r1: atstep60Holo was still choosing the second chart's
   line style. Reports repeatedly used expected next action (open menu/select
   style) and visible affordance as evidence, rather than prior-action outcome.
   Ended at cap with no takeover; ordinary-looking progress did not ensure finish.

## Most promising next harness change (hypothesis)

Preserve the full upstream plan and action selection. Add a small one-time
verification section with stable requirement IDs, observable outcomes, and how
to inspect them using allowed environment tools. Do not supply evaluator fields,
hidden answers, new tool privileges, or hardcoded task-specific solutions.

Track observations against those fixed requirements after actions, at milestone
boundaries, rather than ask Holo to invent a new expected state for every action.
Keep intended action, previous observed result, and remaining requirement distinct.
No arbitrary MET text should waive independent completion checking.

Give the existing Opus final check a compact list of unresolved requirements and
concrete verification locations; use its existing action budget for direct
inspection, not broad repeated review. A stronger saved-result prompt alone is
already available upstream as check_style=reopen; do not present that as novel.
The incremental hypothesis is plan-defined verification obligations carried
through the entire harness, with cheaper local evidence gathering. This might
reduce verification calls, but inspection can also increase cost: measure it.

Separate ablation: allocate an existing bounded takeover earlier when repeated
non-progress and remaining requirements predict running out of the fixed step
budget. Avoid unconditional extra calls or larger caps. The current run does not
establish the right trigger or that earlier intervention would rescue capped tasks.

Test in stages: offline report/requirement alignment replay; a small preregistered
same-task comparison including false-completion cases, capped cases and successful
controls; then expand only if accuracy holds and API cost per success improves.
Track false ALREADY_COMPLETE, verified requirement coverage, takeover calls,
cap failures and costs. Selected diagnostic tasks cannot establish benchmark-wide
superiority. Do not combine voting, new planner and routing changes in one first
ablation; the reported voting row still requires raw-run verification.
