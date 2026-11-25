# Collaborator routing review — 2026-11-25

Reviewed fetched branches `origin/anirudh/vm-done-check` and
`origin/done-gate-takeover`. Both point to
[`ed1c46d`](https://github.com/savioratharv/ai-agents-cua/commit/ed1c46d8d7b325c3b73b5f49a675e4f5ac726cd0),
so these are one implementation/result, not independent replications.
Source: that commit's README, code and committed g4-gate60 summary.

## What they tested

`plan_stall_gate` adds a Gemini Decision 1 completion gate to plan_stall.
Rejected done claims transfer control to a fresh Opus agent for up to ten
remaining steps; Holo does not resume. The gate's threshold was fitted outside
the 21 gap tasks. Live evaluation used those 21 tasks twice, with 60 steps.

| Historical comparison | Full passes | Reported Opus cost/attempt |
|---|---:|---:|
| plan_stall | 20/42 | $0.049 |
| plan_stall_gate | 20/42 | $0.062 |

The gate itself cost only $0.007. Eight rejected claims caused takeovers;
seven passed afterward. Their trace audit identifies two substantive fixes,
five likely unnecessary checks and one takeover without enough steps. Seven
of eight passing after takeover is not a seven-task causal gain. Each run won
nine paired attempts that the other lost; independently sampled plans and Holo
sampling confound interpretation.

Nineteen claims were accepted, nine incorrectly. Their analysis attributes
several misses to facts unavailable in the current screenshot: file contents,
off-screen values or the wrong cell. Raising the threshold to 0.70 would catch
only one additional false claim while rejecting five additional true claims.

The offline per-step monitor mostly predicted elapsed episode length rather
than actionable failures. Its earlier flags also increased paid interventions.
This is evidence against importing that monitor as a cost-saving mechanism now.

## Principles to reuse

1. **Expose evidence through actions.** Open the relevant field, source file or
   selection before judging it. Our probe prompt asks for local inspection;
   this is a hypothesis to test, not yet a reliable verifier. False MET reports
   may still bypass it entirely, so it does not solve the completion-gate issue.
2. **Allow recovery to reach a stable state.** Their two substantive repairs
   support testing direct actions. Our pooled recovery arm tests assessment and
   handback within six calls, preserving all executed actions in Holo's history.
3. **Reserve time to continue.** Their step-59 failed takeover supports our
   explicit action/assessment/continuation margin. Our policy skips repair too
   late; it does not extend the common 60-step cap.
4. **Hold plans fixed across new arms.** Our three new variants share a plan per
   task. Historical controls retain independently sampled plans and remain
   descriptive comparisons.
5. **Fix tool limitations separately.** Their proposed modifier-click/drag
   support matches our chart trace concerns, but it is not a measured result.
   Keep it out of this routing ablation to avoid changing two mechanisms at once.

Do not import the screenshot gate or claim our method is a novel takeover
architecture. The current experiment isolates metadata handling, local
inspection, and pooled recovery allocation. A later experiment could test
task-specific evidence gathering on completion claims if these variants leave
false completion as the main failure mode. It would need its own frozen protocol.

## Current status

Three arms are implemented and offline-tested; no new paid run has started.
See [pilot protocol](ROUTING_INSPECT_PILOT_PROTOCOL.md) for the 24-attempt design,
historical baseline reuse, costs and limitations. No collaborator code was
merged wholesale, and no independent result is claimed from their report.
