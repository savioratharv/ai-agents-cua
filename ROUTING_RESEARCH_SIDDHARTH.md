# Routing literature and proposed computer-use experiment

Research date: 2026-11-25. This is a proposed direction, not a novelty or
performance claim. No paid experiment was started. Existing execution remains
unchanged. Read with REPAIR_AUDIT_SIDDHARTH.md.

## Relevant primary sources

| Work | Domain / established idea | Transfer to this project |
|---|---|---|
| [FrugalGPT (2023)](https://arxiv.org/abs/2305.05176) | Learned model cascades trade response quality against cost. | Evaluate a success–cost frontier, not just fewer calls. |
| [RouteLLM (2024; revised 2025)](https://arxiv.org/abs/2406.18665) | Strong/weak routing learned from preference data. | Route for expected benefit of the stronger model; small-model uncertainty alone is insufficient. |
| [KnowNo (CoRL 2023)](https://proceedings.mlr.press/v229/ren23a.html) | Robot planners use conformal uncertainty to seek human help. | Calibrate assistance decisions; its guarantees do not automatically transfer to GUI observations or Opus repair. |
| [SWE-Router (2026)](https://arxiv.org/abs/2607.00053) | Uses cheap-model partial trajectories before routing software-engineering tasks. | Observe actual execution before deciding whether expensive help is worthwhile. |
| [RSI-Router (2026)](https://arxiv.org/abs/2609.34712) | Learns subtask assignments and model-specific skills from accumulated experience. | A complete local operation is a better unit than arbitrary fixed action bursts; its evolution pipeline is too expensive to copy blindly here. |
| [Timeout Cascades (2026)](https://arxiv.org/abs/2611.24324) | Small coding agent first, stronger agent after a timeout; reports GPU-hour savings. | Include a simple fixed-budget escalation baseline; reported savings are not our API savings. |
| [Options framework (1999)](https://people.eecs.berkeley.edu/~russell/classes/cs294/f05/papers/sutton%2Bal-1999.pdf) | Temporally extended actions have initiation and termination conditions. | Define recovery by its exit state, not three primitive clicks. |

## Closest computer-use work and novelty limits

[STEPWISE / Step-level Optimization for Efficient Computer-use Agents](https://arxiv.org/html/2604.27151v1)
already combines a small default policy, learned stuck/milestone monitors,
sparse strong-model verification and takeover. Its inexpensive monitors use
textual reasoning-action windows; milestone verification uses visual evidence.
Consequently checkpoints, stall detection, sparse oversight and strong-model
recovery are not novel on their own.

[Adaptive VLM Routing](https://arxiv.org/abs/2603.12823) routes GUI calls using
estimated difficulty and confidence; its abstract describes projected cost
reductions. It is relevant prior art, not proof of end-to-end OSWorld savings.

[ReTrace / Lost in Recovery](https://arxiv.org/html/2610.27954v1) evaluates
recovery by whether downstream actions behave consistently after recovery.
It also studies end-to-end recovery and post-recovery context. We cannot claim
that verified recovery or continuing after repair is new.

[VAGEN / Agentic Reward Modeling](https://arxiv.org/abs/2602.00575), revised
July 2026, uses progressive trajectory-grounded interactive verification.
Active inspection and cheap-to-expensive verification are also established.

The potential contribution is the combination tested under a fixed API budget:
**a small model actively acquires GUI evidence before escalation, and the same
local state checks determine when a strong-model repair can return control**.
This remains a hypothesis requiring closer related-work comparison and empirical
ablation; an absence in this search is not proof of novelty.

## Proposed method: routing with local inspection and verified handback

Keep one Opus plan and Holo as the default actor. Add an inspection choice
between continuing and escalation. Do not use a global all-checkpoints-MET gate.

1. The initial plan specifies a small number of critical transitions: the
   relevant user requirement, what observable result would establish it, a
   cheap inspection action if hidden, and the state needed for the next action.
   Checks must be derived from the instruction and normal observed state, never
   benchmark evaluator fields or reference answers. Plan coverage is audited
   separately because an incorrect plan can generate an incorrect check.
2. Before high-consequence UI edits, subtask completion, or suspected stalls,
   Holo uses an ordinary action to expose missing evidence: select a cell to
   expose its formula, open a color control, or inspect a chart range dialog.
   The controller may compare exact visible strings with local OCR where
   reliable; it must abstain on ambiguity. No additional paid checker call.
   At most one or two inspection actions per event, counted in the step budget.
3. Distinguish protocol-invalid, unobserved, contradicted and supported evidence.
   Missing JSON gets a formatting reminder, not Opus. Unobserved state gets a
   bounded inspection. A contradicted state gets one local correction when
   feasible; persistent contradiction or a supported stall can trigger repair.
   Holo's MET/confidence alone is not sufficient evidence.
4. A repair targets one observable local exit state, e.g. a corrected chart
   range applied, dialog closed, and chart selected in the intended sheet.
   Opus gets the relevant plan fragment and trace, not an ever-growing dump.
   Pool the existing maximum six recovery calls across the task, with an API
   dollar stop and a remaining-step check. The criterion changes allocation,
   not the total allowance. If exhausted, mark unresolved rather than claim
   recovery. Do not add a paid verification call outside the allowance.
5. Handback preserves executed actions and observations in Holo's history,
   with an explicit summary of observed fixes, remaining work, and uncertainty.
   The next ordinary Holo action checks the continuation precondition. If the
   same failure recurs immediately, do not reset the recovery allowance.

Example: after typing a chart range, today's agent may claim success despite
an unapplied or rejected value. The proposed agent first inspects the actual
range field and any error indicator. Persistent contradiction triggers Opus;
Opus retains control through applying the correction. Holo resumes at the next
subtask only after observing the intended dialog/chart state. This example is
an operational hypothesis, not a demonstrated result.

## Why this is specifically useful for GUI tasks

Application modes, focus, selection and unapplied dialogs can change what the
same next keystroke does. Visible text alone can be misleading. A repair that
looks plausible may leave the next small-model action unsafe or ineffective.
Our endpoint is successful small-model continuation, not only a strong model's
RECOVERED statement or visual similarity. Checks need to cover task semantics
as well as UI mode. Some hidden states cannot be established reliably from a
screenshot; these must remain unknown.

Use the same screenshot/keyboard/mouse interface as the baseline for the main
experiment. OCR or inspection uses observed screenshots, not hidden application
APIs. Any variant using filesystem/DOM/accessibility access beyond the baseline
must be separately labeled and supplied equally to controls. Local inspection
has inference/latency cost even when its API charge is zero.

## Minimal implementation and falsifiable evaluation

First implement the metadata fix as a baseline, independently of the research
contribution. It is a correctness fix, not novelty. Keep repaired Holo history.
Reuse saved trajectories to count false escalations, identify missing evidence,
and check trigger/call-budget invariants. Offline replay cannot establish the
counterfactual success of different actions.

Small controlled evaluation, after cost estimation/authorization:

* A: corrected current holo_checkpoint (metadata alone cannot escalate).
* B: A + bounded local inspection before escalation.
* C: B + handback based on the local exit state, using the same recovery budget.
* Controls: plan_stall, simple timeout takeover, and matched Opus-only reference
  where affordable. Distinguish historical comparisons from fresh paired runs.

Use a frozen development sample containing both successes and failures; do not
pick only known failures. Keep plans fixed across A/B/C when evaluating routing,
but charge the full initial plan cost to each method's standalone total. Keep
seeds, action interface, step budget and task configuration matched. Hold out
all repeats of a task together. Keep the repository's final held-out set unused
until the method is frozen. Calibrating a learned router is premature with only
29 distinct scored tasks and correlated repeats; start with interpretable rules.

Primary: paired task success at matched API spend and API cost per success.
Secondary: false/missed escalations, inspection cost/latency, repair spend,
percentage of handbacks followed by successful next-subtask completion, and
recurrence of the same error within three Holo actions. Human/independent labels
must separate protocol failures from environment failures. Do not train a
repair-value predictor by labeling every failed task's repair as useless: that
is confounded by task difficulty and misses counterfactual benefit.

Decision rule: reject the added mechanisms if they do not improve the measured
success–API-cost frontier over the metadata-fixed baseline. Do not preserve the
idea merely because it sounds novel. Independent checker errors and interrupted
runs stay explicit; fix result syncing before another long experiment.
