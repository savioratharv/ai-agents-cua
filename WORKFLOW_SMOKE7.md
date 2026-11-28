# Workflow and completion smoke test

Authorized November 28, 2026. Run workflow-smoke7-v1, vote_workflow_guard,
7 tasks, repeat1, seedg4, max60, 7 t3.medium slots, one L40S maxseq8.
Exact saved plans copied from stall-validation16-v1, with task text validated.
Reference results reused: same seven tasks passed2/7. No baseline rerun.
Selection is diagnostic: all five zero-score failures plus two passes, not an
unbiased accuracy estimate or a comparison with the larger upstream voting run.

Plan prompt, plan text, Holo model and five-way voting unchanged. New router:
- Navigation/action recurrence independent of screen motion, ignoring descriptive
  element wording and bucketing coordinates by10 in0–1000 space.
- Three repeated workflows, five identical single actions, ten consecutive clicks
  among at most three targets, or two repeated destructive reset/re-entry cycles.
- Existing visual stall evidence, cooldown and advice cap retained. Workflow
  history cleared on advice so old evidence alone cannot retrigger it.
- First DONE receives one Holo inspection challenge. If it repeats DONE without
  an intervening nonterminal action, at most one Opus verification is allowed.
  This is a bounded heuristic, not deterministic proof that inspection succeeded.
  FAIL/infeasible handling unchanged. No action takeover or replanning added.

17 focused offline tests pass, including vendored source identity, unchanged
planning/voting, productive entry/scrolling and bounded completion review.
Offline replay flags capped failures, but some late, and also flags repetition
in successful tasks. No counterfactual rescue claims. Regression controls matter.

Estimate$2–4incremental; API threshold$1plus in-flight margin. GPU/worker
backstop35minutes,controller45minutes,completion watcher plus compact local sync.
Original plan cost attributed to standalone comparison, new physical spend
reported separately. GPU/AWS separate and not conflated with API. Freeze method
for this test; stop on two execution/evaluator errors. Do not expand automatically.

Launched November28 at03:36:51EST: runner accepted7attempts on7slots.
17focused tests also passed on controller. No active project workers before
launch. Seven saved plans synced before launch. All three cleanup safeguards
verified active. Watcher wrapper also shuts controller after300seconds if its
GPU verification fails, avoiding the previous idle-controller failure path.
Compact sync and completion follow-up active. No scored results at launch.
