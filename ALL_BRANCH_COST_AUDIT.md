# Every-branch accuracy/cost audit — November 28, 2026

Read all six remote branches after fetch: main784978f,
anirudh/holo-vote f01f3f5, anirudh/stall-handoff33fad6e,
anirudh/vm-done-check138c1de, done-gate-takeover8a2baee,
siddharth/checkpoint-routing876ced2. origin/HEAD is only an alias for main.
Deduplicated copied summary files conceptually; they are not independent runs.
No paid test launched. Full development target57tasks×2repeats=114attempts.

## Full-development choices

| Method | Full passes | Full-pass rate | Standalone API total | API/full success |
|---|---:|---:|---:|---:|
| Plan + five-way voting + native stall advice | 92/114 | 80.70% | about$3.99* | about$0.0434* |
| Completion takeover + assistive checkpoints | 91/114 | 79.82% | $10.20041 | $0.11209 |
| Plan + stall advice + completion takeover | 90/114 | 78.95% | $9.88440 | $0.10983 |
| Plan + stall-triggered takeover | 88/114 | 77.19% | $6.52970 | $0.07420 |
| Plan + native stall advice, fresh-plan run | 85/114 | 74.56% | $3.98012 | $0.04682 |
| Completion checkpoints + evidence in advice | 86/114 | 75.44% | $10.02075 | $0.11652 |
| Older Holo Probe | 82/114 | 71.93% | $6.09795 | $0.07437 |

*Voting paid$1.53848advice-only, all plans cached. Its branch estimates about
$0.035/attempt including fresh planning, hence$3.99/114. That is an estimate,
not exact reconstructed plan billing. Do not compare$1.54against other methods'
plan-inclusive totals. The same-cache non-voting control passed87/114and paid
$1.69609advice-only; voting gained5passes while using9.3%less advice API.

The new voting-branch cross-branch README reports checkpoint physical per-arm
spend($8.80285and$8.86607), which allocates shared plan charges to whichever arm
created them. Those are not standalone method costs. The checkpoint report's
fully attributed totals above avoid that discount. Failures count in every total.
GPU/AWS are excluded as requested for the local-Holo deployment assumption.

## Close performance for less API

- Voting has the highest observed full-pass count and roughly60%lower
  plan-inclusive API than completion takeover/checkpoints. Historical plans differ;
  this is a point-estimate comparison, not statistically proven superiority.
- Stall-triggered takeover loses only2/114passes relative to completion takeover
  (1.75percentage points), saves33.94%API and32.44%API per success. Useful cheaper
  takeover reference, although voting's current point estimate is better and cheaper.
- Native stall advice loses5/114passes relative to completion takeover
  (4.39points), saves59.73%API. Useful inexpensive non-voting reference, already
  complete. Voting currently offers a stronger point estimate at similar API cost.
- Plan-only has74/114passes at$2.52225but was30steps. It is not an equal-step
  near-best option; do not present its lower cost as a clean60-step improvement.

## Incomplete research candidates

| Fixed candidate | Observed passes | Voting on same keys | Candidate advice-only API | Voting advice-only API | Remaining for57×1 /57×2 |
|---|---:|---:|---:|---:|---:|
| Voting + contextual on-demand advice, no caching | 6/6 | 6/6 | $0.01610 | $0.13936 | 51tasks /108attempts |
| Voting + strict local-visual stall guard | 16/22 | 18/22 | $0.02296 | $0.33229 | 35tasks /92attempts |

These advice reductions(88.4%and93.1%) are not totalAPI savings. Plans differ
from voting's cache, tasks are small/pilot-selected, and two of the six on-demand
successes are correct infeasibility calls. Do not infer causal superiority.
Guard's9.09point accuracy deficit is material; it may be a useful low-cost tradeoff,
not demonstrated accuracy parity. Its attributed standalone total across22attempts
is$0.51055, or$0.03191/full success; a matched-plan voting total is not established.
On-demand standalone$0.11577, or$0.01930/full success, only six tasks.

Workflow+completion checks are3/7against voting5/7, and lost a passing control.
Do not prioritize their107remaining attempts. Prefix caching got no cache hits;
it cost slightly more than uncached recovery, so no demonstrated saving to scale.

## Other branches and excluded alternatives

VM-evidence/shadow gate:42attempt diagnostic subset,16passes; it measures gates
without changing actions. Saved text misses charts, styles and number formats.
Cheap screenshot-gated takeover:20/42versus native stall20/42at higherAPI;
no demonstrated cheap near-best candidate. The VM branch's completion takeover
variant was21/42at$4.462, with different late-step handling; do not merge it into
the later90/114method. These partial diagnostic runs are not full57task results.
Main's earlier30-step arms and20/100task model-selection sets are not directly
rankable against60-stepG4methods. No verified Kimi full-run raw summaries found;
its screenshot row remains unverified. Opus-alone is an upper reference with
separate task/repeat coverage and must be aligned before reporting exact savings.

## Recommended shortlist

1. Keep completed voting as the primary reference; no rerun.
2. Keep completed native stall and stall-triggered takeover as low-cost reference
   rows; keep completion takeover as the higher-spend accuracy reference.
3. First incomplete candidate to extend: contextual on-demand advice. It is the
   most plausible near-parity lower-advice option, but the evidence is six tasks.
4. Optional second continuation: strict visual guard, explicitly measuring the
   accuracy/cost tradeoff, not claiming it will beat voting.
5. Do not spend on more unchanged Probe, checkpoint evidence injection, cheap
   done gates, caching, or combined workflow checks based on current evidence.

For remaining-only continuations preserve each existing method/plan policy and
all old results including failures. Switching to the published voting plan cache
requires a separately labeled matched-plan run; do not splice changed conditions.
No changes or full runs started by this audit.
