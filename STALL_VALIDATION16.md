# Fixed-method validation: standalone 16-task test

User authorized12–20different development tasks using existing voting results
and the same plans, within the standing project budgets. No baseline reruns.

Candidate is frozen at ca39ac3: vote_recovery_guard, unchanged Opus planning,
five-way voting, contextual on-demand advice, local-visual/action stall detector,
no prompt caching, max60steps. No tuning during this comparison.

Sixteen task IDs are frozen in tasks/stall_validation16.json by the deterministic
script tasks/make_stall_validation16.py(seed261127). Selection uses only task IDs,
domains and instructions, excludes recent pilot task lists, and never reads the
held-out set or outcomes. G4 has already been used in broader earlier experiments;
this is a new subset for this detector, not an untouched benchmark.

Prerequisite audit after fetching origin on2026-11-27:
- main and all three available voting/check branches have no raw voting rows
  in their committed summary.jsonl files.
- Only six exact vote_control baseline rows are locally available, all on the
  already-used vote_paired6 tasks.
- No GitHub releases or Actions runs were listed by the authenticated CLI.
- The voting branch contains tasks/plans_g4-esc60_r1.json, derived from a different
  arm; some plans were trimmed from1,500character logs. It is NOT yet established
  that this was the exact cache supplied to the reported83.9% voting run.

Need the full voting run summary, actual run arguments/config and exact plan
cache supplied to it, including plan-cost provenance. Verify frozen16coverage,
repeat/seed,maxsteps,vote sampling,model/prompt versions and cost accounting before
launch. Do not substitute a non-voting baseline or silently reconstruct plans.
If the baseline used the committed trimmed cache, reuse its exact contents and
report that limitation; do not regenerate a stronger plan for the candidate.

Only the candidate will run. Attribute original plan cost to standalone API;
report new physical spend separately, include failures in cost totals, and show
paired wins/losses, success and API/success. Keep model/GPU/AWS charges separate.
Decision: do not expand if success regresses, API/success does not improve, or
steps/runtime materially worsen; inspect every lost task. Statistical evidence
from16tasks remains limited and will be reported without superiority claims.

No GPU, AWS controller, workers or API calls started for this validation.
Launch estimate and independent cleanup deadlines will be recorded after the
actual baseline settings and available budget evidence have been checked.


## Authorized standalone launch (2026-11-27)

The user explicitly authorized proceeding without the larger voting artifacts.
The frozen 16 task IDs and candidate implementation remain unchanged. Run
`stall-validation16-v1`: only `vote_recovery_guard`, repeat 1, seed g4,
queue seed 261127, max 60 steps. Generate the normal full Opus plan once per task
and preserve it for any later matched comparison. No baseline is rerun.
The prerequisite above applies to a matched voting comparison, not this test.

Eight t3.medium worker slots share one L40S with max sequences 8. Expected
incremental cost approximately $3–6 including infrastructure; API stop threshold
$2 plus possible in-flight calls, not a provider-enforced hard dollar cap.
GPU/worker backstop 45 minutes and controller backstop 55 minutes; completion
watcher stops resources earlier. Stop after two agent/evaluator errors. Report
API separately from GPU/AWS, including all failed attempts. No superiority claim
against the larger voting result without verified matching artifacts.

Launch verified: November 27, 2026, 19:49:33 EST. Runner accepted exactly
16 attempts on 8 slots. Eight focused offline tests passed on the controller.
Completion watcher and both shutdown timers independently verified active.
Compact evidence sync and a completion follow-up are running. Initial state:
inference warm-up; no scored attempts yet. No duplicate project workers existed
at preflight. Results will be added after completion; this is not a success claim.
