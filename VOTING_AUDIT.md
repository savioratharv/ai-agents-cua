# Voting integration audit — 2026-11-27

Requested during vote-paired6-v1. No live agent/code configuration changed.
Fetched origin/anirudh/holo-vote; head109d7475d5f18a4d89b4436ac99b2ef4bf5970e0.
Our harness/vote.py is byte-for-byte identical, Git blob
0c7a785bd7a2f0d6718872e6756c92f48861782c. Remote controller SHA256 for vote.py,
holo_agent.py and runner.py matches the local versions used for this run.

Verified paths:
- Runner sets vote5 only for simple_probe_vote; plain simple_probe remains1.
- Router reset preserves vote5 and re-enables the existing progress schema.
- Holo requests n5,temperature0.8,required tools,seed episode_seed*1000+turn,
  same model/thinking/output limits as the upstream sampling path.
- Every choice is parsed and passed to the unchanged voter. Chosen index is
  used for both executable actions and checkpoint report. Only its assistant
  action and corresponding tool result enter history; rejected samples do not.
- No adaptive/diverse/strict/inspection candidate policy is active in either arm.
- Prior plain-vote pilot: all72 logged voting rows report5 returned choices;
  allindices/groupcounts valid,5 rows picked a nonzero sample. Focus pilot:
  all83 logged voting rows report5 returned choices (trajectory rows may repeat
  metadata across action records). This checks telemetry, not candidate truth.

Added regression tests verify request n/temp/seed, majority winner execution
against a different sample0, exclusion of losers from history, and persistence
through router reset.13 targeted tests passed, including selected progress and
shared-plan/repair handback checks. Tests added locally; no midrun sync/redeploy.

No selection or wiring defect identified. This is not proof of absence of bugs.
Raw nonselected candidate text is not retained by the original live logging path,
so the historic5/5 bad action cannot be independently reconstructed from all raw
samples. Future logging should retain candidates for audit; current experiment
remains frozen rather than modifying it while it runs.

Important method interactions/limits, not differences in copied voter code:
- Our progress tool schema/system instructions change candidate generation versus
  Anirudh's plan_stall_vote harness. A correct code transplant does not establish
  equivalent behavior or benefits in a different harness.
- The original voter compares actions, not checkpoint evidence; the selected
  candidate's report alone reaches the repair router.
- Nearby click targets can be grouped within30/1000 screen coordinates; text
  agreement ignores case/edge whitespace; all answer/infeasible/wait calls of
  the same kind agree. Consensus is not verified success.
- Sample0 is retained if it belongs to the largest neighborhood; medoid selection
  applies otherwise. This is upstream behavior, not a new selection rule.
- Old voting/no-voting comparisons had independently generated plans. The current
  six-task paired test shares exactly one plan per task and avoids that confound.

Keep the six-task test running within its existing budget/deadline. Do not infer
from four tasks that voting hurts generally, or that it must help here because
it helped another harness.
