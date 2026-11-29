# Frozen continuation of the three reported development methods

Authorized 2026-11-28: one repeat per remaining task, estimated $90–120
incremental total. Existing lifetime budgets still apply. No method tuning.
Run name: `remaining253-devmethods-v1`.

## Membership and reuse

Pool 311 = 57 completed development tasks + 253 remaining evaluable tasks +
one excluded broken evaluator (`30e3e107-1cfb-46ee-a755-2cd080d7ba6a`).
`tasks/remaining253.json` contains IDs/domain/repeat only, no evaluator data.
759 new task/method attempts. Reuse repeat 1 from the three original full dev
runs in the 310-task comparison; report original repeat 2 separately. Preserve
all failures. Infrastructure voids remain separately accounted, never silently
discarded. Do not use pilot results to replace these frozen methods' outcomes.

The held-out 100 tasks are included only for final evaluation. Freeze before
launch; no inspection of their outcomes for tuning. Report that stratum separately
from the development/mixed 310-task table.

## Exact method provenance

| Run arm | Display label | Original implementation and evidence |
|---|---|---|
| `dev_vote` | Holo voting + plan + stall advice | `g4-vote60:plan_stall_vote`, reference `109d7475`, unchanged in `f01f3f5` |
| `anirudh_checkpoint` | Completion takeover + assistive checkpoints | `checkpoint-dev60-v1:anirudh_checkpoint`, execution `693eb9d`, reference `33fad6e` |
| `dev_done` | Plan + stall advice + completion takeover | `g4-dev60:plan_stall_check`, reference `8a2baee` |

Pinned modules have source SHA256 checks after undoing only import namespace
rewrites. Shared `harness/llm.py` is unchanged from the original dev implementation.
Only API spending counters are joined so the run-wide stop sees every method.
Existing checkpoint code is unchanged. No recent stall/workflow variants,
additional recovery branches, simplified plans, checkpoint advice context,
new holds, new takeover triggers, or new handback logic.

Settings: Holo-3.1-9B pinned revision, BF16, native tools, temperature 0.8,
1024 thinking tokens / 1536 new tokens, first plus latest five screenshots.
Voting uses one request with n=5 and the original vote selection/history.
Seed key `g4`, repeat 1; 60 steps plus the original completion takeover's late
allowance. Advisor effort medium; takeover effort remains model default, not
an explicit medium override. Original full planning prompt and default check
prompt; modifiers off. Reset wait 60s, action pause 5s, settle 20s.

### Voting plan-cache preparation

The dev voting method consumed repeat-1 plans from `g4-esc60`, extracted using
its committed `tasks/make_plan_cache.py`: retain the first 1500 characters,
and if that limit is reached, trim to the last complete line. Most plans were
shorter. This is a historical cache artifact, not a newly shortened plan prompt.
The 253 new tasks have no such prior trajectories. Generate their step-zero
plans using the same planner, instruction and initial screenshot, persist the
cache with exactly that extraction rule, then call the unchanged voting router's
`use_plan`. No source episode is rerun just to obtain its initial plan. All new
plan charges are counted in physical spending and attributed API cost.

The checkpoint and completion methods keep their original fresh full-plan
policies. Do not impose a shared voting cache on them. This continues three
historical methods; it is not a comparison with identical sampled plans between
all methods. Independently generated model responses cannot be bitwise repeated.

## Operations and limits

One existing controller, eight t3.medium worker slots, one L40S, max sequences 8.
This retains our checkpoint run's infrastructure; upstream dev runs used other
worker counts/H100. Agent settings are unchanged; hardware is recorded rather
than falsely claimed identical. Sample actual GPU utilization each minute.

API dispatch stop $60, with reserve for in-flight calls; absolute GPU/worker
deadline 18 hours; controller deadline 18h15m. Stop sooner on completion or two
agent/evaluator errors. Worker TTL45 minutes. Controller-side watchdog and
deadline operate independently of the assistant/laptop. Never restart or create
duplicate workers to chase benchmark failures. Budget stop may leave incomplete
coverage; do not automatically expand spending.

API estimate about $53, infrastructure estimate $35–65; these are estimates,
not provider-enforced invoice caps. Report GPU and AWS separately. Voting API =
logged advice/takeover cost plus `attributed_plan_usd`; physical plan preparation
is `plan_preparation_usd`. Checkpoint standalone attribution retains its original
shared-plan accounting. Avoid counting a reused plan twice in physical spend.

Command (after tested preflight and shutdown protection):
```
AWS_INSTANCE_TYPE=t3.medium DEFAULT_TTL_MINUTES=45 python -m harness.runner \
 --agent router --run remaining253-devmethods-v1 --tasks tasks/remaining253.json \
 --arms dev_vote anirudh_checkpoint dev_done --shared-checkpoint-plan \
 --seed-key g4 --queue-seed 261127 --repeats 1 --max-steps 60 \
 --budget-usd 60 --ondemand 8 --spot 0 --stagger 3 \
 --max-consecutive-voids 2 --stop-grace 30
```

Preflight: 19 focused tests passed; complete local suite 200 passed, 2 failed
solely because local OSWorld task fixtures are absent. The complete suite then
passed **202/202 on the controller**, with OSWorld `5123bfd`. All 253 task files
were verified present. No active project workers/GPU existed before launch.

Launch verified **2026-11-28 20:24:06 UTC**, execution code **54d87b2**:
759 attempts, 759 pending, exactly the three listed arms, repeat 1, seed `g4`,
60 steps, API dispatch stop $60. Completion watcher, GPU sampler, 18-hour
GPU/worker deadline, and 18h15m controller shutdown were all active. Controller
is the existing `osworld-controller`; no duplicate controller was created.
Initial cold start completed in 115 seconds. All eight slots then produced
action logs: four completion-takeover, three checkpoint, one voting attempt;
the first voting cache was saved, with zero agent execution errors at that check.
These are startup checks, not completed evaluation results. Compact evidence is
synced separately; controller-side shutdown does not depend on that connection.

## Interrupted session and prepared resume

Session 1 stopped 2026-11-29 01:52:32 UTC (November 28, 8:52 PM EST).
**300 recorded attempts: 299 scored, one evaluator error.** Counts by method:
voting 105, checkpoints 90, completion takeover 105. No agent execution errors.
The run-wide log reports **$20.34 API spend**, including interrupted work;
the completed-row subtotal alone is lower and must not be used as total spending.

Root cause was the API gateway's `budget_exceeded` response: the account/member
had reached its $100 cap. This is cumulative gateway usage, not this run's cost.
The model-availability exceptions triggered the existing two-consecutive-void
stop. The run log confirms worker cleanup. Modal subsequently verified stopped
with zero containers; controller was unreachable and its state could not be
independently queried with the configured CLI permissions.

Resume remains blocked until authorized gateway quota/credentials are restored.
Do not start GPU/workers against an exhausted account. Do not change the model,
gateway protocol, frozen agent modules, prompts, seeds, step limits or methods.

Resume operations prepared and tested:
- Keep the same run directory, full manifest and arms; existing `result.json`
  files are skipped, including failures and the evaluator-error result.
- Local evidence contains 300 such files, leaving **459 unfinished attempts**.
  Verify the controller's authoritative files again before dispatch.
- Preserve interrupted trajectories and previous logs under `resume_archive`
  using `scripts/prepare_run_resume.py`, only while runner/watchers are stopped.
  Keep all saved plan caches. Rotating the old log prevents the watchdog from
  interpreting its old `finished:` marker as completion of the resumed session.
- Resume with `--prior-api-usd 20.35 --budget-usd 60`, rounding prior usage
  upward. This leaves $39.65 to the cumulative dispatch threshold, not a new
  $60 allowance. In-flight reserve and lifetime budgets remain applicable.
- A provider `budget_exceeded` failure now stops dispatch on its first surfaced
  occurrence instead of requeuing it as a transient model outage. The pinned
  model clients and their original request/retry behavior are unchanged.
- Re-arm completion cleanup and a **12-hour maximum remaining compute window**,
  with controller shutdown 15 minutes later. Do not restart the original
  18-hour allowance. Verify all protections before GPU deployment.

Forty focused tests passed for frozen methods, resume preservation, cumulative
budget accounting, permanent-budget failure handling and cleanup. Frozen method
source hashes remain intact. No resume has launched at this update.

## Direct Bedrock preflight: account access blocked

The user authorized a two-GPU resume only with the same model and methods.
The latest us-east-1 preflight requested `us.anthropic.claude-opus-5-5`,
`computer_20251124`, and the original beta header. Bedrock returned HTTP 403:
`anthropic.claude-opus-5-5 is not available for this account.` This supersedes
the earlier authentication-error diagnosis for the saved credential. Exact-model
account access is still unverified/denied; no alternative model was selected.
No GPU or worker was started for this preflight. Completed results and caches
remain intact; 459 attempts are pending. Resume needs access to this exact model
on the authorized endpoint. Two-GPU launch controls have not yet been deployed.
The local `.env.bedrock` is mode 0600 and explicitly Git-ignored; it is never
part of published artifacts.

## CMU credential restored; two-GPU resume prepared

The replacement CMU key passed a bounded live preflight through the original
gateway. The response model was exactly `us.anthropic.claude-opus-5-5`; the
request used the original `computer_20251124` tool and beta header. Direct
Bedrock is no longer the selected transport. No model substitution is needed.

Authorized resume infrastructure: `CUA_REPLICAS=2 CUA_GPU=L40S CUA_MAX_SEQS=8`.
Both identical replicas belong to the existing `cua-vllm-holo` app, so stopping
that app stops both. Each accepts at most eight concurrent requests. One runner
uses 16 on-demand t3.medium worker slots, one central queue and one shared API
counter. Existing result-file skipping excludes all 300 recorded attempts,
including failed outcomes. No separate runners can duplicate the work or each
spend the full allowance. The original vLLM launch body is bytecode-independent
AST-hash checked; all agent methods, prompts and seeds remain unchanged.

Two replicas are pinned warm and therefore require armed shutdown controls
**before deployment**. The remaining deadline is **6 hours for both GPUs/workers**
(12 aggregate GPU-hours), with controller shutdown 15 minutes later. This
replaces the previously proposed 12-hour, single-GPU remaining window, rather
than doubling that allowance. Sample both GPUs individually. Completion,
permanent provider-budget failure, or existing error-stop rules end the run
earlier. A hard deadline can leave unfinished work; do not silently extend it.

Resume uses `--prior-api-usd 20.40 --budget-usd 60`, reserving a rounded amount
for prior session spend and successful credential preflights. Remaining dispatch
allowance is $39.60 plus the already reserved in-flight margin. GPU/AWS spending
remains separate and within the previously authorized overall estimate; lifetime
budgets are not reset by replacing the API key.

45 focused offline checks passed: two-replica bounds, unchanged inference body,
16-worker queue uniqueness/completed-work skipping, frozen sources, API budget
carry-forward, archival preservation, and cleanup. No resumed compute launched
at this update: the existing controller's saved address is unreachable and CLI
EC2 access is denied. Await its current public IP and a restart of that same
controller, then validate authoritative result files, archive the prior session,
run remote preflight, arm the independent deadlines, and deploy/resume.

### Session 2 launch verified

Resumed **2026-11-29 05:21:33 UTC (12:21 AM EST)**, execution code `3650419`.
The controller's authoritative evidence contained exactly 300 recorded results.
Preparation archived interrupted attempts, prior run metadata/logs and stale
environment-allocation cache without altering completed results or plan caches.
All **211 offline tests passed on the controller**, and a live controller-side
CMU preflight confirmed the exact model and original computer-use schema.

Live manifest: 759 total attempts, **459 to do**, arms `dev_vote`,
`anirudh_checkpoint`, `dev_done`, repeat 1, seed key `g4`, 60 steps, 16 worker
slots, prior API allowance $20.40 included in the $60 cumulative dispatch stop.
Two L40S containers were observed cold-starting under one deployment, visible
to the controller's cleanup credentials. The completion watcher, both-GPU/worker
deadline, controller shutdown deadline and per-GPU sampler were all active.
Compact evidence syncing resumed. Startup verification is not a completed result.

Post-start verification: both GPU containers ready, exactly 16 running
t3.medium workers, and fresh action logs from all three methods (five resumed
attempts at that check). Zero new agent errors or runner errors. Completion
watcher and both shutdown timers remained active. Startup GPU samples precede
most inference work and are not evidence of sustained utilization.

### Session 3: confirmed controller OOM and unchanged-method resume

Previous-boot kernel journal identifies the interruption at **2026-11-29
06:17:07 UTC**: the controller's Python runner was killed by the kernel OOM
killer at approximately 3.55 GB anonymous resident memory. The t3.medium had
4 GB RAM and no swap. The watcher subsequently terminated all 16 experiment
workers and the GPU deployment; its fallback powered off the controller at
06:22 UTC. This was not an expired experiment deadline or a model change.

Infrastructure correction: added a dedicated **12 GiB swap file**, mode 0600,
with an fstab entry so the protection survives controller restarts. No agent,
prompt, plan, voting, checkpoint, inference or scoring code changed. Keep the
same existing controller and 16 worker slots; do not create duplicate runners.
All **33 targeted checks passed** on the controller, including frozen-source,
factory, shared accounting, queue uniqueness, resume and cleanup tests.

Resumed **2026-11-29 08:34:26 UTC (03:34 AM EST)** with **410 recorded results
preserved and 349 remaining**. Interrupted session-2 attempts and prior metadata
are archived under `resume_archive/session3`; completed failures are not rerun.
Both identical L40S replicas use the existing deployment. The cumulative API
counter starts at **$30**, conservatively reserving prior observed spend
(at least $28.27), preflights and interrupted-call uncertainty, against the same
$60 dispatch threshold. This is an accounting reserve, not a claim of a $30 bill.

Remaining compute deadline is **5 hours**, not a fresh 6-hour allowance; controller
shutdown follows 15 minutes later. The completion watcher and GPU sampler are
active independently of the laptop. Compact evidence synchronization is running.
On infrastructure failure, diagnose and repair without changing the frozen
methods, preserve completed work and carry spending forward before resuming.
Do not bypass quota, budget or access failures; stop idle compute if recovery
cannot proceed. Report completion only after final coverage and cleanup checks.

Recovery watcher update (same session, no runner restart):
`--keep-controller-on-incomplete` stops GPUs/workers on an interrupted run but
keeps the controller available for diagnosis and resume. Only full recorded
coverage permits the normal completion-triggered poweroff. The separate budget
deadline still applies. Removed the watcher shell fallback that powered off on
cleanup verification errors. Nine offline checks passed, including incomplete,
corrupt, archived and complete evidence and both watcher shutdown paths.

### Final completion and cleanup

Completed **2026-11-29 11:51:24 UTC (06:51 AM EST)**. Session 3 completed
349 attempts with zero voids, capacity waits, agent errors, evaluator errors or
give-ups. All **759 unique new attempts** are recorded: 758 scored and one
previously recorded evaluator error. Every one of the 410 pre-resume summary
rows was compared against its final result file and is unchanged.

Reusing the original dev repeat 1 yields 930 method/task attempts across 310
distinct tasks. One recorded evaluator error leaves **309 shared scored tasks**
for the main comparison and 99 for the held-out comparison. The separate known
broken evaluator remains excluded from the 311-task pool. Failed outcomes were
not rerun or replaced. See `REMAINING253_RESULTS.md`, its JSON companion and
`results/full310-devmethods-v1/summary.jsonl`.

Logged API calls, including archived interrupted evidence: **$51.00918**. The
final runner counter was $52.75 including the conservative $30 prior reserve;
it is not an extra bill. Final-session GPU-only estimate is $12.88, and the
whole-continuation GPU-only estimate is roughly $27.30. CPU/RAM and AWS billing
are separate and unreconciled. Both GPUs averaged about 90% in the final
session's minute samples, including startup and tail.

Modal app `cua-vllm-holo` was verified `stopped`, zero tasks, and no GPU
containers; stop time **11:51:32 UTC**. A controller-side EC2 query at
11:53 UTC verified zero pending/running/stopping workers tagged with this run.
Final compact evidence and cleanup verification were fetched before shutdown.
The controller accepted `shutdown -h now` and subsequently became unreachable.
Its EC2 shutdown behavior was verified `stop`, retaining raw screenshots on
EBS. Independent post-shutdown EC2 state verification is unavailable with local
AWS permissions. No temporary AWS credentials were transferred. The temporary
Mac idle-sleep inhibitor was removed. No experiment compute was restarted.

The reporting and watcher checks passed (12 tests). Final report generation
also asserts exact task membership, one repeat per method, no duplicates,
complete dev reuse, and disjoint dev/remaining task sets. No method changed.
