# Routing research review and implications for Holo Probe

Reviewed November 26, 2026. Research and offline analysis only: no models called,
no cloud compute started, no new evaluation performed. Recent work below includes
preprints; this is a targeted research review, not a claim of an exhaustive SOTA
leaderboard. Read primary papers, methods, limitations and cost sections.

## What we actually ran

`probe-dev60-v1`, unchanged `holo_probe`, 57 tasks × two repeats, 60 steps.
Opus generated one natural-language plan with at most eight steps and observable
screenshot checkpoints. Holo executed one action per turn and was asked to attach
checkpoint/status/evidence metadata. Statuses: MET, ON_TRACK, NOT_MET, UNCERTAIN.
Missing metadata was logged and requested again, not treated as failure.

Stall signals: three identical non-wait actions, three nearly unchanged screenshots,
or reaching step 30 without finishing. A stall or negative/uncertain report first
requested one ordinary Holo inspection/correction action. A repeated matching
unresolved event could trigger repair, subject to a four-step cooldown and a limit
of two takeovers. Free-text checkpoint matching and disappearing signals could
clear or reset the pending inspection, so this was not a reliable two-observation
proof of failure.

Opus saw task, plan, screenshot and recent 20 actions. Each burst permitted at
most three repair actions, or earlier handback; an explicit handback also costs
an API call. Actions used the Holo-compatible tool interface, not Atharva's native
Opus completion-takeover agent. Executed repair actions were inserted into Holo's
ongoing conversation as tool calls, with dispatch acknowledgments and subsequent
screenshots. Holo then continued. Repair actions counted against the 60-step cap.
The burst ending did not certify recovery.

Crucially, this arm had neither the strict JSON rubric of `rubric_repair` nor
mandatory independent verification of every final DONE claim. The pooled six-call
recovery/assessment variant was `holo_inspect`, not this method.
Source: harness/router.py and harness/holo_agent.py at the frozen execution code.

## New audit of our full run

Derived from all 114 committed result rows and locally retained compact traces:

| Observation | Result | What it supports / does not support |
|---|---:|---|
| Full passes | 82/114 | Below historical stall 85 and check 90; not a causal paired rerun |
| Non-full-pass attempts | 32: 22 DONE, 10 cap | Stalls alone cannot cover the observed failure space; partial scores included |
| Non-full-pass DONE without paid repair | 14 | An important missed-intervention candidate set, not 14 guaranteed recoveries |
| Paid repair attempts | 26; 11 passed | Selected hard states; cannot infer repair caused those 11 passes |
| No-repair attempts | 88; 71 passed | Different difficulty mix; cannot compare these rates causally |
| Missing progress reports | 411/2,811 Holo turns | Self-report channel is incomplete, about 14.6% missing |
| Planning | 114 calls, $3.65160 | Fixed overhead is 59.9% of all API spend |
| Repairs | 89 calls, $2.44635 | $1.41833 went to non-full-pass attempts; not proof those calls were useless |

Total API $6.09795. Planning alone consumed 91.7% of stall's entire $3.98012
baseline bill. At our unchanged total cost, even 114/114 passes would cost
$0.05349 per success, above stall's $0.04682. Improving accuracy alone therefore
cannot beat that observed cost-per-success point. At 90 passes, matching stall's
API/success would require total API <= $4.21424: about 31% below ours.
These are arithmetic comparisons of observed point estimates, not significance
claims or guarantees about future costs.

Domain outcomes also differ: Probe/stall is 12/7 on 14 Impress attempts, but 14/17
on 26 Calc and 18/22 on 30 multi-app attempts. Small, selected groups and different
plans prevent concluding that domain-name routing will generalize. Treat these
as places to inspect operation-level failures, not labels to memorize.

## Closest primary research and evidence limits

1. **Step-level Optimization for Efficient Computer-use Agents** (April 2026).
Small default policies, learned stuck and milestone monitors, sparse stronger-model
verification, and context-preserving escalation are already tested on OSWorld and
WebArena. The distinction between looping and silent semantic drift is directly
relevant. Its monitors are trained ModernBERT models, not Holo judging itself.
Reported cost uses reference model prices and latency uses two H100s, so do not
transfer the dollar savings to our local-GPU/API accounting. This is close prior
art for our broad architecture, including handoff context.
[Paper, §§4–6](https://arxiv.org/html/2604.27151v1).

2. **VeriCUA: Verification as Agentic Exploration for Computer-Using Agents**
(October 29, 2026). Verification actively gathers evidence, distinguishes attempted
actions from current and persisted state, and tracks unresolved requirements.
This supports inspecting a saved artifact or reopened control instead of trusting
DONE. However, it evaluates verifier agreement, not our policy's causal success
gain. Table C.9 reports substantial verification overhead: 39.2K tokens in one
online suite and 345K–378K offline OSReward tokens. Borrow evidence discipline,
not the full multi-pass verifier as an assumed cheap addition. GUI-only and
code-enabled inspection must be reported as different information settings.
[Paper, §3 and Appendix C.5](https://arxiv.org/html/2610.40578v1).

3. **When to Intervene? An Empirical Study of Errors and Self-Recovery in LLM
Agents** (October 2026). ReInBench contains 1,403 annotated errors, of which 725
self-recover. It motivates allowing recovery when likely and helping persistent
errors. Important limitation: §4.4 explicitly says its intervention-prediction
evaluation does not execute interventions. Predicting non-recovery does not show
that Opus can repair it, nor establish net cost savings. We need continuation
versus intervention evidence before learning a benefit-based router.
[Paper, §§4.3–4.4](https://arxiv.org/html/2610.36471v1).

4. **SWE-Router** (June 2026). Routing after cheap exploratory turns can use more
information than prompt-only routing. The Bayes-optimal value-of-information
argument is not a guarantee for a finite-data learned router or for free
exploration. Its algorithm restarts the strong coding agent; that differs from
repairing a mutated desktop in place. Transfer the use of recent execution
feedback, not the assumption that a desktop restart/handoff is interchangeable.
[Paper, Algorithm 1 and experiments](https://arxiv.org/html/2607.00053v1).

5. **RSI-Router** (September 2026). Routes semantic subtasks and evolves
model-specific skills, evaluating five environments including coding, terminal,
shopping and simulation. This suggests model choice and usable procedures should
be considered together. It does not establish desktop GUI results. Training,
validation and test are separated; routing/skill context enters test cost, but
offline evolution is an additional project investment. Copying the entire search
loop would be expensive for our budget. Skills must generalize across task IDs.
[Paper, §§2–3](https://arxiv.org/html/2609.34712v1).

6. **AgentTether** (July 2026). Diagnoses stateful tool-agent failures using
transition dependencies, generates targeted repair guidance, and evaluates recovery
on tau-bench. Useful principle: repair the earlier unsatisfied prerequisite, not
just the latest symptom. Its post-run diagnosis/re-execution package is different
from our live desktop bursts; reported repair rates cannot be assigned to our
method or taken as proof that each component independently helps.
[Paper](https://arxiv.org/html/2607.06273v1).

7. **RouterXBench / Towards Fair and Comprehensive Evaluation of Routers**
(February 2026). Separates routing ability, deployment tradeoffs and cross-domain
robustness. Our model selection should be tested across held-out task families
and budget settings, not just tuned to one cost-per-success number. Its learned
hidden-state approach is not a validated Holo checkpoint monitor.
[Paper](https://arxiv.org/abs/2602.11877).

8. **Adaptive VLM Routing for Computer Use Agents** (March 2026). Useful discussion
of difficulty, confidence and memory, but §8 explicitly labels CUA cost savings as
projections combining grounding and routing evidence. It is not a demonstrated
end-to-end OSWorld cost win. Confidence still needs calibration on our failures.
[Paper, limitations](https://arxiv.org/html/2603.12823v1).

Search also surfaced CodeRescue. Its current arXiv record is withdrawn because
company review/approval was incomplete; it is excluded as supporting performance
evidence. This is not a judgment that its technical claims are false.
[Withdrawal record](https://arxiv.org/abs/2607.19338).

## Generalizable patterns and proposed direction

These are our synthesis and hypotheses, not claims that a cited paper proves our
new system will work.

- **Error, observability and repair value are separate.** A hidden value calls for
  inspection; a visible contradiction may call for repair; a harmless transient
  error may need time. A low-confidence answer is not itself a repair target.
- **A successful action is not a successful outcome.** Record precondition,
  intended change, post-action observation, evidence age and any save requirement.
  Editing the same object should invalidate earlier evidence about it. Plain
  screen change cannot establish semantic correctness or persistence.
- **Route an operation, not necessarily a whole task or isolated click.** Examples
  include applying and confirming one setting, repairing one formula range, or
  saving and reopening one artifact. Handoff after an observed local outcome can
  avoid splitting tightly dependent actions across models. Keep a hard cost cap.
- **Optimize incremental benefit.** The target is the estimated improvement in
  final completion from intervention, relative to continuing Holo, divided by
  added cost. Current traces do not contain both continuations from the same
  state, so they cannot identify that causal quantity alone.
- **Pay for information only when it may change a decision.** Begin by retaining
  Opus planning but shortening it to essential route and risky requirements;
  test deferred/selective planning separately. Holo handles routine inspection;
  Opus receives a concrete unresolved discrepancy, not a broad progress narrative.
- **Generalize by operation and evidence type.** Examples: wrong-object selection,
  rejected input, unsaved edit, wrong range, focus mismatch, and navigation loop.
  Avoid task-ID rules, desired-answer memorization, or access to evaluator code.

A candidate controller would use four choices: continue, obtain one informative
observation, request bounded Opus repair, or stop unresolved at budget exhaustion.
The handback includes the observed local state, actions actually executed, pending
requirements, and next Holo step. Existing action-history continuity is retained.
A completion claim is an inspection event, not automatic proof of success.

This combination is not established as novel. Detection, active verification,
subtask routing, repair memory and context transfer all have prior art. A possible
contribution would be a measured, low-overhead policy for allocating inspection
versus repair under partial observability, with evidence invalidation and verified
handoff. Its novelty and value must come from a precise difference and ablations,
not renaming the existing architecture.

## Next evidence to collect before another broad run

1. Offline audit the 22 non-full-pass DONE cases and a matched sample of correct
   DONE cases. Label what evidence was available then, what was missing, and the
   cheapest permitted observation. Hide final outcomes from a prospective gate.
   Evaluation labels may be used for analysis, never passed to the acting agent.
2. Separate task-ID groups (both repeats together), and use application-family
   holdouts as a stronger stress test. Keep G5 untouched until final selection.
   Existing 57 tasks are already development data, not newly independent tests.
3. Test compact Opus planning alone and completion inspection alone before their
   combination, under fixed action limits and existing baseline reuse. Where
   policy permits, use fresh same-plan controls for causal questions; label
   historical comparisons honestly when saving baseline rerun costs.
4. For a small stratified set of live states, compare Holo continuation with
   Opus repair from equivalent reset/replayed states. Include recoverable-looking
   errors and harmless transients; account for replay cost and nondeterminism.
   Do not assume screenshots can reconstruct a desktop's hidden state.
5. Report full-pass accuracy, failure-to-pass repairs, interventions that harm
   success, gate false acceptance/rejection, tokens/latency, total API and
   API/success, with GPU separately. Include matched-cost random or fixed-timing
   intervention controls if claiming intelligent timing. Do not classify mere
   post-repair success as a causally rescued task.

Recommendation: no more expansion of unchanged Probe. First test whether one
cheap observation can discriminate false completion and whether compact planning
reduces the dominant fixed expense without harming execution. Better repair
budgets alone do not solve either issue.
