# Simple Probe plus Anirudh's five-sample voting

Adds voting to our detailed one-time Opus plan, ordinary Holo progress/ad hoc
checks, and one bounded four-call repair episode with full-history handback.
Voting module copied unchanged from anirudh/holo-vote commit
109d7475d5f18a4d89b4436ac99b2ef4bf5970e0. n=5, temperature0.8. Same largest
neighborhood selection/tie behavior. Only selected sample enters action history
and supplies progress. No majority/unanimity hold or automatic Opus call.

Four tasks: tasks/transition_guard_smoke4.json, repeat1, seedg4,60steps.
Compare historical simple-probe-smoke4 (4/4,$0.19195 API), plus frozen teammate
rows. Fresh Opus plans introduce a confound; not a plan-controlled ablation.
No held-out tasks. API, tokens, steps, voting changes and infrastructure separate.

Allocation $3, reactive API stop$0.50, one L40S, four t3.medium slots, same controller.
Independent20-minute cleanup deadline, workerTTL25, controller35min backstop,
completion watcher with180sec retrieval window.140local tests passed;2config
integration tests unavailable locally. Focused remote tests required prelaunch.

Limits inherited from original voter: click agreement uses coordinate proximity,
typed text comparison ignores case and surrounding whitespace, and all answer
calls agree regardless of content. These are heuristic votes, not verified
correctness. Don't infer successful completion from agreement. Candidate prompt
changes are deferred until this plain integration is measured.

Follow-up hypotheses (screened subsequently; see VOTE_COMPONENT_RESULTS.md): give candidates the same current subgoal
and latest observed evidence; diversify execution strategies rather than jittering
coordinates; vote over intended state change before selecting a concrete action;
use disagreement to request cheap observation, not automatically paid repair.
CATTS (https://arxiv.org/abs/2602.12276) motivates selective compute allocation.
