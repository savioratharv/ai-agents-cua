# Siddharth: checkpoint routing pilot

## Branch and purpose

- Branch: `siddharth/checkpoint-routing`.
- Starting revision: `784978f`.
- Date: 2026-11-24.
- Question: does checkpoint-triggered advice identify recoverable execution
  failures that the existing `plan_stall` policy misses?
- This is a small diagnostic pilot, not a claim of novelty or improved success.

## Proposed first comparison (not launched)

- Ten development tasks, two arms, one repeat: 20 attempts.
- Control: `plan_stall`; treatment: checkpoint-triggered advice.
- Keep task selection, initial plans, Holo seeds, step limits and advisor-call
  allowances paired. Keep the advisor intervention identical; vary the trigger.
- Checkpoint generation and checking have costs of their own. Account for these
  separately, including any generation supplied to both arms for comparability.
- Measure strict task success, partial-credit score, false completion claims,
  advice timing, model calls, latency, and total GPU/VM/API costs.
- Do not use G5 or evaluator information to generate plans or trigger advice.
- Checkpoint implementation, check frequency, and pilot task list remain to be
  finalized before launching. No checkpoint arm has been implemented yet.
- Provisional budget estimate: $5–10, requiring approval before paid activity.
  Initial infrastructure setup/cold starts may change this estimate.

## Atharv's execution setup

- `modal_app/vllm_server.py`: pinned Holo weights on one Modal H100 with vLLM;
  concurrent requests batch across desktop workers.
- `scripts/controller.py`: AWS controller lifecycle, source/config sync, setup,
  tmux runs, status, result fetching and shutdown.
- `harness/runner.py`: parallel spot/on-demand desktop workers, paired seeds,
  resume, infrastructure retries and run-tagged cleanup.
- `scripts/aws_setup.py`: dry run by default; applying creates security groups,
  IAM roles/policy/user, an instance profile and an SSH key pair.
- `scripts/watch_run.sh`: mandatory GPU shutdown and result fetch after a run.
- The runner's Opus budget is not a total GPU + AWS + API spending cap.
- OSWorld source must stay at `5123bfd`; no local VMs or desktop images.
- Four-GB desktop instances are the requested target, but require a smoke test
  and explicit instance-type configuration before scaling. Existing results used
  t3.xlarge desktops. Do not assume parallelism alone guarantees GPU utilization.

## Setup completed

- Cloned the upstream repository into the project workspace and created this
  isolated branch. No push or upstream code changes performed.
- Located existing Modal configuration and the gateway environment file.
- Copied only `MEMGUI_API_KEY` into the harness's expected `CMU_API_KEY` variable
  in a private mode-0600, gitignored `.env`. Generated a local vLLM API secret.
  No credential values are recorded here. No Modal secret was uploaded.
- AWS default-profile authentication succeeded with an IAM user (not root).
- A default VPC exists in us-east-1. The `osworld-vm` and
  `osworld-controller` security groups were not found.

## Blockers and verification status

- Python 3.12 virtual environment was created, but pinned dependency installation
  failed with `No space left on device`; subsequent disk inspection showed
  approximately 270 MiB available.
- OSWorld source clone also failed for insufficient disk space.
- The AWS default profile returned `UnauthorizedOperation` for EC2 instance
  inventory. No `osworld` profile exists locally. Runner permissions and quotas
  are not yet validated.
- Modal service authentication and CMU model access have not been validated.
- `VLLM_BASE_URL` is not configured because no deployment was created.
- No tests, paid model calls, GPU deployments or VM launches have run.
- No IAM, security-group, quota or other AWS account changes were made.

## Resume

1. Free several GB of local space, then install the pinned dependencies and clone
   OSWorld at its pinned revision; run the offline tests.
2. Resolve AWS permissions with an account administrator. Inspect the setup dry
   run and obtain approval before applying IAM/security-group changes.
3. Validate Modal access and finalize the checkpoint arm and frozen dev pilot.
4. Obtain run-specific spending approval with an updated estimate; configure
   endpoint access, smoke-test the requested VM size, and launch with the watcher.
5. Record each actual run's commit, task manifest, arguments, costs and outcome
   here. Commit its summary.jsonl and code changes on this branch; retain private
   trajectories locally and exclude credentials/account configuration from git.

## Controller setup follow-up

The user launched an Ubuntu 24.04 AMD64 t3.large controller with a 60 GB root
volume. SSH works with the user's existing key. Instance identity is saved only
in gitignored `aws/controller.json`.

- Transferred this branch to `/home/ubuntu/cua` using a git bundle.
- Cloned OSWorld directly on the controller at `5123bfd`; local checkout is no
  longer needed. Updated controller sync/setup to retain that arrangement and
  reject an existing OSWorld checkout at an unexpected revision.
- Installed CPU PyTorch, OSWorld requirements, the pinned model clients, Modal
  and pytest on the controller. The original 16 offline tests passed.
- Added an optional `AWS_INSTANCE_TYPE` override to our launch hook, restricted
  to the three instance types allowed by Atharv's runner policy. OSWorld's initial
  allocation hard-codes t3.xlarge, so setting its environment variable alone was
  insufficient. Tests cover both markets, preserving defaults and rejecting an
  unsupported size. No worker has been launched.
- Local AWS credentials match the user's controller account. IAM role inspection
  returns AccessDenied; permission setup needs an account administrator.
- No gateway/Modal credentials have been copied to the controller, no model calls
  made, and no GPU or worker instances launched. The user-launched controller is
  running; its automatic shutdown has not been configured.
- The checkpoint treatment remains unimplemented. Worker smoke test and paid
  benchmark execution remain pending run-specific approval.

Local cleanup: removed approximately 1.03 GiB of re-downloadable Homebrew cache
archives at the user's request. Kept model weights, personal files and staged
application updates. Subsequent setup/dependency work was performed on AWS.

### Restricted AWS access configured (2026-11-24)

With explicit user approval, ran `scripts/setup_existing_controller.py --apply`
in the signed-in AWS CloudShell session (controller/account identifiers are in
ignored `aws/config.json`; the saved script now accepts them as arguments).
Created dedicated owner-tagged controller and TTL roles and a worker security
group. Attached the profile to the existing controller, without changing its
SSH group or creating user access keys. Worker ingress is limited to the
controller's private /32 address. Launch permissions allow the pinned OSWorld
AMI and small T3 sizes in this subnet/group, requiring project and owner tags.
Termination is restricted to workers with both tags. Spot service-linked role
setup remains deferred; the first pilot should use on-demand workers.

Added owner tagging to instance and volume launches, preserving existing name
tags, and configuration-based availability-zone selection. Remote offline suite:
21 passed. `scripts/verify_worker_access.py` uses AWS DryRun: tagged t3.medium
accepted; oversized, untagged and wrong-group launches rejected; controller
termination rejected. On-demand regional quota is 256 vCPUs. A disabled schedule
with a nonexistent instance target verified create/get/delete and PassRole;
it was deleted immediately. This verifies permissions, not live TTL execution.
No worker/GPU/model call was started. Credentials remain local.

Scheduled controller shutdown for 2026-11-25 12:17:11 UTC (07:17 EST), eight hours
from setup, via `sudo shutdown -h +480`. Cancel with `sudo shutdown -c` before a
run that would cross that deadline. Worker TTL remains 180 minutes when workers
are launched. Checkpoint arm implementation and paid run approval are pending.

### Project-wide AWS budget (user confirmed 2026-11-24)

The total AWS budget for the entire project is **$100**, including AWS costs
already incurred. This is not a per-run allowance or authorization to spend the
full amount on the checkpoint pilot. The research objective is a novel method
that reduces cost while maintaining task performance; neither outcome is yet
established. Modal GPU and CMU/model API charges are separate from this AWS
budget and still need explicit limits before paid runs.

Plan against a provisional $70 AWS working ceiling, keeping $30 unallocated
for billing lag, storage/network charges, mistakes and final completion. Reduce
the remaining allocation by all prior project charges. Do not promise an exact
cloud billing cap: alerts and cost reports lag, and stopped instances retain
billable storage. Keep runs small, bounded in duration and concurrency, with
worker TTLs and the required watcher. Stop idle compute. Run-specific cost
estimates and approval remain required by AGENTS.md.

A read-only Cost Explorer query on 2026-11-24 was denied for the local IAM user
(`ce:GetCostAndUsage`). Actual AWS spend is therefore not yet reconciled; do not
assume the full $100 remains. No paid pilot is authorized or launched by this
budget clarification. Before launch, reconcile existing spend and agree on
separate Modal/API limits and a concrete pilot estimate.

### Authorized initial checkpoint diagnostic

User confirmed project-wide totals: AWS $100, Modal $100, API $200, then requested
immediate setup and experiment execution. First diagnostic retains the previously
quoted $5–10 estimate; allocate at most 45 minutes of one L40S, four t3.medium
worker slots, and a $3 API stopping threshold (in-flight calls can overshoot that
threshold; project-wide API limit is $200). Prior spend is still unreconciled.
The tiny gateway readiness call used 15 input and 5 output tokens.

Treatment: Opus checks visible progress against its own checkpoint plan every
10 Holo steps, at most five times within 60 steps. UNKNOWN/ON_TRACK never inject
advice; OFF_TRACK with advice does. No small-model confidence score is used.
Control: existing plan_stall trigger. Both receive the exact same initial Opus
checkpoint plan, cached by paired seed within the run. Plan generation is paid
once physically; analysis must attribute its cost to each standalone arm. This
changes the control's planning prompt from historical plan_stall, so comparisons
are within this run, not directly against previously reported numbers.

Four seeded G4 development tasks (two Calc, two Writer), two arms, one repeat:
eight attempts. No held-out/evaluator data was read for task selection or routing.
This small diagnostic cannot establish maintained performance or novelty.
24 offline tests pass. L40S uses max_num_seqs=8 with existing model/context limits.
Controller watcher and independent systemd deadline stop the dedicated GPU app
and this run's tagged workers; the repository's local watcher also fetches results.

### Related work checked before launch

- Step-level Optimization for Efficient Computer-use Agents (2026-04-29):
  https://arxiv.org/abs/2604.27151 . Learned stuck and milestone monitors trigger
  strong-model recovery/verification. Its paper reports event-driven monitoring
  outperforming fixed-interval checking. Our fixed ten-step checks are a simple
  diagnostic control, not a new monitoring contribution.
- Falsifiable Commitment Planning for Self-Correcting Web Agents (2026-07-27):
  https://arxiv.org/abs/2607.24167 . Plan steps carry confirming/falsifying evidence;
  lightweight tests plus LLM diagnosis trigger localized repair on WebArena.
  Planning plus evidence checkpoints alone is not novel.
- LEASH (2026-10-15): https://arxiv.org/abs/2610.22280 . Latent-state uncertainty
  routes weak-to-strong execution and supports post-handoff oversight. This uses
  reference success/failure trajectories, not simply self-reported confidence.

Potential subsequent contribution (unproven): training-free screenshot-only
checkpoint tests with an explicit abstention state, calibrated event-triggered
verification and bounded advice, evaluated at matched total costs. Need a direct
comparison against fixed-interval checks and matched-call controls; cannot claim
novelty or maintained performance from the initial eight attempts.

Run `checkpoint-pilot-v1` launched at 2026-11-25 04:29 UTC from local commit
`410f252`. Controller deadline: 05:14:25 UTC. Exact runner arguments:

```
--agent router --run checkpoint-pilot-v1 --tasks tasks/checkpoint_pilot.json
--arms plan_stall checkpoint --shared-checkpoint-plan --seed-key checkpoint-pilot-v1
--max-steps 60 --budget-usd 3 --ondemand 4 --spot 0 --stagger 3
--max-consecutive-voids 2 --stop-grace 60
```

Environment: AWS_INSTANCE_TYPE=t3.medium, DEFAULT_TTL_MINUTES=45;
Modal CUA_MODEL=holo CUA_GPU=L40S CUA_MAX_SEQS=8, one container maximum.
The default half-hour model-readiness loop occurs before worker allocation.
Local `scripts/watch_run.sh checkpoint-pilot-v1` is running, along with controller
systemd watcher and independent deadline. Secret values are not recorded.


### Completed result and operational findings

Finished at 2026-11-25 04:58:14 UTC: eight scored attempts, no void, capacity,
agent or evaluator errors. plan_stall 4/4, checkpoint 3/4. Checkpoint made eight
checks, five OFF_TRACK interventions on the failed Writer task and three
ON_TRACK checks; no UNKNOWN responses. Initial plans were shared. Logged API
cost $0.48297 plus $0.000176 readiness; standalone-equivalent costs $0.31546
(control) and $0.29553 (checkpoint). Total steps 138 vs 102. Failure reflects
inability to execute repeated font-size repairs, not a failure to notice drift.
See README for paired statistics and caveats. Research conclusion: do not scale
this version; detecting an error does not establish that text advice can fix it.

L40S deployment stopped by the controller watcher at 04:58 UTC, confirmed stopped
with zero containers; the local watcher also confirmed stop and fetched 61 MB
of results/logs. GPU-only runtime estimate about $0.94, not a complete invoice.

Found and fixed a sync hazard: rsync deletion removed files under remote aws/
that were not named in the sync list, including the initially placed Modal
watchdog credential. The local watcher remained available. Before completion,
restored controller Modal authentication in ~/.modal.toml (0600), outside the
synced tree, verified it, and updated the remote stop script. Added receiver-side
protection for aws/* and included the tracked example config. A temporary-tree
rsync check verified config updates and preservation of support files. Added a
fail-closed guard so `controller.py up` cannot create a duplicate when the saved
controller is stopped/stopping. Generated task caches remain untracked/ignored.


Final cleanup verified: all eight pilot workers terminated; no tagged worker
volumes remain; eight obsolete worker schedules removed. The independent pilot
deadline timer was canceled after completion. Controller stopped and resized
from t3.large (8GB) to t3.medium (4GB), left stopped. Console readback verified
zero pending/running EC2 instances in us-east-1; the two older unrelated
instances remain stopped and untouched. Modal project app is stopped with zero
containers. The retained controller disk and Modal caches may still incur storage
charges. Refresh the controller's public IP before reconnecting after restart.

Results and code through ce036e9 are also saved on the controller's branch.
Local final cleanup notes are newer; no GitHub push was performed.

## Checkpoint takeover smoke v1 (prepared 2026-11-25)

User requested bounded direct Opus repair and a continuous handback history, then
expanded the smoke test slightly and requested an early stop for major failures.
Run target: `checkpoint-takeover-v1`, six G4 development tasks from
`tasks/takeover_smoke.json`, paired `plan_stall` and `checkpoint_takeover`, 60 total
steps per attempt. The original four tasks are retained; two additional tasks
were sampled without reading outcomes. This is adaptive development, not held-out.

Treatment: same shared initial checkpoint plan; check every ten steps or on the
existing repeated-action/still-screen signal, with four-step cooldown and at most
six checks. OFF_TRACK starts at most two repair bursts of three actions each.
Opus returns one action in Holo's normalized-coordinate tool schema. The existing
executor runs it, and the action is appended to Holo's assistant/tool history
alongside its observation. No history reset, no fabricated success or private
reasoning. The next screenshot is authoritative. Opus can hand back early;
malformed replies and attempted finish calls hand back without executing them.
After the burst cap, further off-track checks may provide advice only.

Planned envelope: $5–10 across services, API threshold $3, 45-minute independent
cleanup deadline, eight t3.medium worker slots, one existing t3.medium controller,
one L40S with max one container. Watcher additionally stops for two agent/evaluator
failures or two invalid repair outputs. Global API threshold can overshoot by
in-flight calls; the margin is retained within the overall smoke estimate.
Local handoff/router tests pass; two existing runner tests require remote OSWorld
fixtures and must pass on the controller before launch. No run results yet.


### Completed takeover smoke outcome

Run code `c843728`; 05:27:09–05:55:07 UTC, 12/12 scored, no errors/voids. Takeover
4/6 vs plan_stall 2/6; 226 vs 220 steps; standalone API $1.28554 vs $0.51682.
Physical API $1.58508 / 65 calls. Two paired wins and zero paired losses; p=0.5,
bootstrap [0, 0.6667], small adaptive development sample. No cost-savings claim:
API per success $0.32139 vs $0.25841. See README for task mechanisms and caveats.
GPU app `ap-oPBqdRst8q7ECZsRyHaQsd`, deployment 05:26:19 through reported stop
05:55:25; conservative GPU-only upper estimate 1746 seconds * $0.000542 = $0.94633.
Actual GPU residency starts later; CPU/RAM and AWS charges are additional. Sampled
20.6 seconds of GPU usage: mean 80%, max 100%, max allocated memory 43,634 MiB.
AWS dashboard showed $62.04 month-to-date account-wide before this run; this is
not reconciled project spend and includes other usage. Do not treat prior credits
or a filtered zero-cost chart as proof of a fresh $100 allowance.

Cleanup verified: 12 workers terminated, 12 obsolete TTL schedules removed, zero
run-tagged worker volumes; only the existing controller remained running for
saving results. The independent watcher completed at 05:55:12. Modal reports
stopped and zero tasks. Deadline timer canceled after worker cleanup. Controller
will be stopped after preserving the final report and commit. No duplicate
controller or active duplicate inference app was created; unrelated stopped
instances/apps were untouched.

Validation: all 27 tests passed on the controller before launch. Two additional
local tests passed for the burst cap, remaining episode budget, and early handback.
The complete 29-test suite also passed on the controller after the run.
No changes to agent prompts or behavior were applied during the live experiment.
Known next-run issue: an Opus checkpoint explanation compared normalized Holo
coordinates with 1280x720 pixel bounds. Also, a cap-ended burst can hand control
back while the UI remains broken; do not describe that as successful recovery.


Final shutdown verified in AWS CloudShell: `CONTROLLER_STOPPED`, `ACTIVE []`
(us-east-1). Existing controller retained stopped as t3.medium; its last public
IP is stale and must be refreshed on restart. Remote saved results commit is
`9fa7ef6`; this final shutdown note is saved locally afterward. Retained controller
EBS and cached Modal volumes may still have storage charges; no compute remains.
Worker lifetime records total 2.4081 instance-hours, approximately $0.10018 in
base t3.medium compute at $0.0416/hour (AWS official pricing example:
https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/right-size-selection.html).
This excludes controller time, T3 CPU credits, disk/IP/network charges and is not
an invoice. GPU-only deployment-to-stop bound is $0.94633; physical logged API
is $1.58508. Do not report these partial components as a reconciled total bill.

## Holo-monitored repair smoke (authorized 2026-11-25)

User requested a quick test of Opus planning, Holo progress checking, and Opus
repair, specifically to establish a cost benefit. Target additional spend below
$5; six tasks, one new arm `holo_checkpoint`, no fresh control arms. Reuse the six
`takeover_smoke.json` tasks, seed key `checkpoint-takeover-v1`, and exact cached
Opus plans from that run. Physical plan cost is zero on replay, but charge the
original $0.21728 planning cost to this method's standalone comparison. All
comparisons with plan_stall, checkpoint_takeover, and Opus-only are historical,
not concurrent randomized comparisons; do not present them as a fresh paired run.

Holo emits a required progress object within its ordinary action call: checkpoint,
visible evidence, and MET / ON_TRACK / NOT_MET / UNCERTAIN. ON_TRACK distinguishes
normal unfinished progress from a visible failure. A NOT_MET report, two uncertain
or missing reports, or a cheap repeat/still-screen signal can trigger repair.
The first Opus repair call diagnoses the unverified signal and acts (or hands back).
No paid Opus checkpoint checks or subsequent text-only advice. Maximum two bursts
of three repair calls/actions, four-step cooldown after handback, common 60-step
budget. A proposed Holo action intercepted before repair is explicitly recorded
as NOT EXECUTED in its tool history, never as a successful action. The Opus action
then joins the same trajectory and the next screenshot verifies its effects.
Repair prompts explicitly identify normalized 0..1000 coordinates.

Run: `holo-checkpoint-v1`, six t3.medium worker slots, existing t3.medium controller,
one L40S (max one container). API stop threshold $1.25 physical calls, independent
35-minute cleanup deadline and worker TTL, controller shutdown at 50 minutes.
Thresholds can overshoot by in-flight calls; the total-spend estimate retains margin.
Same early-stop watcher for two invalid repairs or two agent/evaluator errors.
Cost accounting must include the GPU, not just the reduction in Opus calls.


### Early-stop and parser correction, same smoke test

The watcher stopped the initial execution at 06:24:06 after two Opus repair
replies included explanatory prose before an otherwise valid JSON action. No
invalid action was executed. One task had completed successfully; five were
interrupted and have no scores. Logged API cost before interruption: $0.09753.
The initial Modal deployment interval 06:16:22–06:24:24 bounds GPU-only cost at
$0.261244. All initial trajectories are preserved in `holo-checkpoint-v1-initial`.
This is an interface failure, not evidence of the method's success rate.

Correction: for holo_checkpoint only, extract exactly one JSON repair decision
from optional surrounding prose; reject ambiguous multiple decisions and continue
using the existing whitelist of actions. Also log raw Holo progress objects to
explain malformed/missing reports. The complete task already finished without
Opus repair and is unaffected by this parser correction; resume only the five
unfinished tasks, with original plans/seeds and the original 35-minute global
deadline. Archive interrupted trajectories before resetting them. This remains
within the original below-$5 smoke envelope; report interruption costs separately.

### Final result and shutdown

### Holo progress checks with Opus repair (6-task smoke, 2026-11-25)

`holo-checkpoint-v1`: Opus plans once, Holo reports progress in its ordinary action
calls, and Opus diagnoses and repairs only after escalation. Holo resumes with
repair actions and observations in its existing history. User's deployment
assumption: Holo runs locally; compare Opus API cost primarily and report our
rented GPU experiment cost separately. Local inference is not assumed free of
hardware or energy costs.

| Method | Success | Standalone Opus API | API per success |
|---|---:|---:|---:|
| plan_stall (previous run) | 2/6 | $0.51682 | $0.25841 |
| Opus checkpoint checks + takeover (previous run) | 4/6 | $1.28554 | $0.32139 |
| Holo progress checks + Opus repair (new) | 4/6 | $0.54368 | $0.13592 |
| Opus-only (historical, cost estimated) | 5/6 | ~$1.38452 | ~$0.27690 |

The new method cuts API cost 57.7% versus the previous takeover method at the
same observed success count. Against plan_stall it costs 5.2% more per six tasks,
but 47.4% less per successful task in these runs. Against historical Opus-only,
estimated API savings are 60.7%, with one fewer success; this is not a performance
parity claim. Opus-only cost is estimated from its 72 calls on these tasks times
the historical aggregate $10.73/558 calls, not measured per-task spend.

New run: 163 steps; 12 physical Opus repair calls, nine actions, five bursts and
five handbacks; zero paid checkpoint checks, zero invalid repairs after the fix.
Standalone API includes $0.32640 execution plus $0.21728 for the six reused plans
(18 call-equivalents including planning). Caching is not credited as a method saving.

| Task prefix | New score | Steps |
|---|---:|---:|
| 7e429b8d | 1 | 6 |
| 0810415c | 1 | 12 |
| 1de60575 | 1 | 19 |
| b21acd93 | 1 | 32 |
| adf5e2c3 | 0 | 34 |
| 0326d92d | 0 | 60 |

Holo is not a trustworthy sole judge yet: among 156 reports, 30 lacked required
metadata and became UNCERTAIN, 119 were ON_TRACK, seven MET, and none NOT_MET.
The references task claimed completion but failed evaluation. The chart task hit
60 steps despite five Opus actions. The formatting task passed without repair,
where the previous takeover run failed; the chart result moved the other way.
Keep the independent stall trigger; do not infer that Holo's checks alone detect
errors or attribute all changes to routing.

**Separate experiment infrastructure and debugging costs:** the resumed Modal
app's deployment-to-stop interval was 06:29:03–06:47:10 UTC, bounding L40S GPU-only
cost at $0.589154. The aborted initial attempt adds $0.261244 GPU and $0.09753 API.
Both deployments together bound GPU-only cost at $0.850398 using
[Modal pricing](https://modal.com/pricing), excluding CPU/RAM/storage. Actual logged
API for this experiment including interruption is $0.42393; initial plans were
reused, so their $0.21728 is comparison accounting, not a new charge. Eleven AWS
workers accumulated 1.28444 instance-hours, about $0.05343 base compute at
$0.0416/hour, excluding controller, CPU credits, disks, public IP and network.
Those tracked components total about $1.33; this is not a reconciled invoice or
remaining lifetime-budget balance. Retained controller/model-cache storage remains.

The initial execution stopped after two prose-wrapped JSON repair responses;
one no-repair success was retained and five unfinished tasks restarted after a
parser-only repair fix plus raw progress logging. Initial evidence is archived.
Execution commits: c6c6a9f for retained task, 63ff735 for resumed five. All 34
controller tests passed before resumption. Same tasks, cached plans and seed key
as prior takeover run; no fresh control/Opus-only arm, one repeat, adaptive six-task
development sample, concurrency and sampling variation. No evidence of novelty or
non-inferiority. No held-out evaluation tasks were used for tuning.

All 11 workers verified terminated; zero run-tagged worker volumes remain; all
11 TTL schedules removed/already absent. Both Modal deployments stopped with zero
tasks. Controller verified stopped through AWS; no running/pending EC2 instances
in us-east-1. Manual fetch completed before shutdown; the redundant local watcher
fetch later failed, but local six-task summaries and cleanup evidence were verified.

Resume command (original deadline unchanged; worker TTL 25 minutes):
```bash
--agent router --run holo-checkpoint-v1 --tasks /home/ubuntu/cua/tasks/takeover_smoke.json --arms holo_checkpoint --shared-checkpoint-plan --seed-key checkpoint-takeover-v1 --max-steps 60 --budget-usd 1.15 --ondemand 5 --spot 0 --stagger 3 --max-consecutive-voids 2 --stop-grace 60
```

### Rubric-guided recovery: implemented, not evaluated (2026-11-25)

New opt-in arm `rubric_repair`; prior measured arms remain unchanged. This is an
untested candidate, not a new result. Opus generates one structured plan with up
to six checkpoint IDs, each specifying the task requirement, execution instruction,
observable pass condition, visible contradiction, and cheapest UI inspection.
The prompt prohibits invented expected values and marks unverifiable hidden state
UNOBSERVABLE. No extra paid planning retry: malformed rubrics fail explicitly.
The rubric cache uses a separate versioned filename, so old freeform plans cannot
silently become rubric plans.

Holo uses its existing action-call progress object with exact checkpoint IDs and
observed evidence. Missing/invalid metadata requests a local correction; it does
not itself buy Opus calls. Actual reported contradictions, two valid uncertainty
reports, or the existing independent stall signal may trigger repair. DONE is
blocked until every rubric ID has a MET observation; new non-MET observations
invalidate that item's prior evidence. Repairs clear the evidence ledger for
reinspection. The ledger enforces coverage, not truth: Holo can still misread a
screen, and intervening edits can invalidate previous observations. The prompt
requires reinspection after relevant edits; there is no general automatic semantic
dependency detector. The rubric itself may omit or misstate a requirement.

Recovery uses a pooled maximum of six Opus decisions per episode, at most two
bursts, rather than forcing every burst to end after three decisions. The last
available decision is reserved for an assessment of the resulting screenshot.
Handback requires RECOVERED/UNRESOLVED, a rubric ID, visible evidence, current state
and next step. Invalid or exhausted recovery is explicitly unverified; it never
becomes proof of success. Actions and observations remain in Holo's continuous
history. Up to five actions plus the final assessment can be used in one burst.
The common episode step cap still applies. There are no periodic paid checkers.
This preserves the previous maximum recovery-call count, not a fixed dollar cost:
prompt/output length and provider retries still affect billing.

Trace motivation: the chart repair corrected an estimated total in the original
plan; another burst ended at opening Data Ranges, before the edit was completed.
The reference trace contains an asserted completion that failed evaluation; its
precise artifact-level cause has not been established. These traces motivate the
candidate, not evidence that it fixes either task.

Validation: 40 offline tests pass. Two existing fake-runner integration tests fail
locally because OSWorld task files are absent, and were excluded from the passing
run. No controller restart, GPU deployment or API call was made for this change.
Before a paid run, validate the complete suite on the existing controller and
estimate/authorize that run under AGENTS.md. Report API and GPU costs separately.

### Rubric smoke authorization and protocol (2026-11-25)

User authorized “test it”; six existing development tasks, new arm rubric_repair,
60 steps, seed key checkpoint-takeover-v1. Generate fresh structured plans and
count their complete API cost. Historical controls only; no claim of a fresh
matched Opus-only comparison. Primary objective is success near Opus-only with
lower API spend under local Holo deployment, not merely a low experiment bill.
Report rented GPU separately. No held-out tasks.

Estimated incremental experiment spend below $3, API stopping threshold $1.25
(with margin for in-flight calls), one L40S, six t3.medium workers, existing
t3.medium controller. Independent cleanup after 35 minutes, worker TTL 35 min,
controller shutdown after 50 min. Stop early for two invalid repair outputs or
two agent/evaluator errors. Full controller tests must pass before deployment.
No automatic paid retry if the candidate has systematic interface failures.

Run name: rubric-repair-v1. Starting code: eb38a56.

### Rubric smoke: stopped on planner parsing failures

`rubric-repair-v1` executed eb38a56; the full controller suite passed (42 tests).
Command: `--agent router --run rubric-repair-v1 --tasks /home/ubuntu/cua/tasks/takeover_smoke.json --arms rubric_repair --shared-checkpoint-plan --seed-key checkpoint-takeover-v1 --max-steps 60 --budget-usd 1.25 --ondemand 6 --spot 0 --stagger 3 --max-consecutive-voids 2 --stop-grace 60`.

Runner started 07:32:10 UTC, model ready 07:33:40, watcher stopped the run at
07:36:49 after two zero-step agent errors (1de60575 and 0810415c). Both were
JSONDecodeError: Extra data, caused by strict whole-response plan parsing. One
rubric parsed and Holo began acting; no task reached evaluation. The other four
attempts were interrupted, not scored failures. This run provides no success-rate
or cost-per-success comparison. No automatic paid rerun was made.

GPU deployment 07:31:47–07:36:53 UTC bounds GPU-only cost at $0.165852. Six workers
were verified terminated, all six TTL schedules removed, and no run-tagged worker
volumes remained. Worker base compute is approximately $0.011995, excluding
controller, CPU credits, disks, IP/network and Modal CPU/RAM/storage.

Only $0.03755 of API cost is persisted in the trajectory. This is a LOWER BOUND,
not the total: planning errors occurred before trajectory logging, and interrupted
in-flight requests may also be billed. Exact API spend needs provider-side
reconciliation. Do not count this failed run as a cheap successful method.

Offline correction: rubric parsing now accepts exactly one rubric object with
surrounding prose/code fences and rejects ambiguous multiple rubric objects.
Runner agent failures now preserve pending call costs, raw plan and router events
in gitignored agent_error.json. Regression tests cover both failures. After the
fix, 42 local tests pass, with two existing integration tests excluded because
OSWorld task files remain on the controller. No model/VM rerun of the fix yet.

Controller `sudo shutdown -h now` returned successfully after results were fetched;
the EC2 page became blank during final verification, so final controller state
was not independently confirmed. The 50-minute shutdown backstop was also armed.

### Authorized rubric rerun (2026-11-25)

User requested “re run quickly”. New run rubric-repair-v2, code a4a9065, same six
tasks/seeds and limits as v1, fresh plans fully charged to this run. No reuse of
failed attempt output. All 44 controller tests passed before launch. Estimated
additional spend below $3; API stopping threshold $1.25, 35-minute independent
cleanup deadline/worker TTL, controller shutdown at 50 minutes, same early-stop
watcher. Prior controller was independently confirmed stopped before this restart.

### Rubric rerun result (2026-11-25)

Run `rubric-repair-v2`, execution commit `a4a9065`. Runner started 08:25:36 UTC
and finished 08:57:34 UTC. All six plans parsed; no agent errors or invalid
repairs. Outcome: **3 passes, 2 scored failures, 1 evaluator error**. Only five
attempts have valid scores. No additional paid retry was started.

```bash
export DEFAULT_TTL_MINUTES=35
.venv/bin/python -u -m harness.runner \
  --agent router --run rubric-repair-v2 \
  --tasks /home/ubuntu/cua/tasks/takeover_smoke.json \
  --arms rubric_repair --shared-checkpoint-plan \
  --seed-key checkpoint-takeover-v1 --max-steps 60 \
  --budget-usd 1.25 --ondemand 6 --spot 0 --stagger 3 \
  --max-consecutive-voids 2 --stop-grace 60
```

| Task prefix | Outcome | Steps | Opus API USD |
|---|---|---:|---:|
| 0810415c — Writer spacing | Pass | 28 | 0.02754 |
| 7e429b8d — Calc lookup | Pass at cap | 60 | 0.02857 |
| 1de60575 — Calc pivot | Pass at cap | 60 | 0.19063 |
| adf5e2c3 — Writer references | Fail | 57 | 0.24804 |
| 0326d92d — Calc chart | Fail at cap | 60 | 0.03548 |
| b21acd93 — Writer formatting | Evaluator error; unscored | 36 | 0.22364 |
| **Total** | **5 valid scores** | **301** | **0.75390** |

API accounting: $0.21649 for six fresh plans, $0.53741 for 16 recovery calls;
22 calls total, reconciled from trajectories with the runner's final spend log.
Costs include the evaluator-error attempt. Its error was `eval: RuntimeError:
Postconfig setup failed` after 20 retries, not an agent error or a scored failure.
The raw summary omits router accounting for that error row. Consequently
`scripts/checkpoint_report.py` currently reports only a **$0.53026 subtotal**
for this run; it must not be interpreted as total spend. The table above adds
that attempt's $0.22364 persisted trajectory accounting. Raw evidence remains
local and the original summary is committed without retroactive alteration.

The router performed 12 Opus actions and four handback assessments: two RECOVERED
and two UNRESOLVED. There were 58 blocked completion claims (lookup 24, pivot 33,
spacing 1). Holo checkpoint reports: 145 ON_TRACK, 72 MET, 69 UNCERTAIN and three
NOT_MET. Zero invalid repairs. These are diagnostics, not correctness labels.

The principal interface problem is that a report names one checkpoint, while
Holo often asserts several checkpoint completions inside its free-text evidence.
The ledger only records the named ID. This repeatedly blocks DONE, even on tasks
whose artifacts pass at the cap. Repeated checking also trips the stall detector
and incurred paid pivot recovery. Adding more Opus calls would not fix this
contract mismatch economically. A future change should first make multi-checkpoint
reporting and the completion gate consistent, with offline trajectory checks.

References recovery used five actions, then Opus marked the handback UNRESOLVED:
its assessment identified a new reference inserted inside the existing entry's
hyperlink, mangling text/URL. It recommended undo/retry; Holo later claimed
completion but evaluation failed. Formatting recovery was also UNRESOLVED. Both
pivot handbacks were RECOVERED. The chart failed without repair actions, so the
new rubric did not reliably catch every important failure.

Comparison: the previous Holo-checkpoint run cost $0.54368 and passed 4/6. On
this run's five valid tasks, both methods passed 3/5; historical Opus-only passed
5/5. New API cost is 38.7% higher, with no demonstrated performance gain. Fresh
rubric plans also differ from the older cached plans, so effects cannot be
attributed solely to recovery. Six adaptively reused development tasks and
historical controls do not establish generalization or performance parity.
Keep the earlier method as the stronger smoke-test candidate; do not launch a
larger rubric run based on this result.

Infrastructure: one L40S deployment 08:25:10–08:57:40 UTC (1,950 seconds) bounds
GPU-only cost at $1.05690 at $0.000542/sec. Six t3.medium workers accumulated
2.045 instance-hours, approximately $0.08507 base compute at $0.0416/hour.
API + these two components total approximately $1.89587; this is not a full
invoice and excludes controller, CPU credits, disks, IP/network and Modal
CPU/RAM/storage. It also excludes all earlier runs. GPU is reported separately
because the intended deployment runs Holo locally.

Cleanup verified: all six workers terminated, six TTL schedules removed, zero
run-tagged worker volumes. Only the controller remained active regionally before
its shutdown. Modal app stopped with zero tasks; local and controller watchers
completed. Controller shutdown returned successfully and the EC2 console then
independently showed Stopped. The independent deadline timer was cancelled only
after worker termination was verified. No duplicate controller was launched.

### Authorized 57-task Holo-checkpoint comparison (2026-11-25)

User authorized our method on Atharv's same 57 tasks, with two repeats as proposed:
114 new attempts. Method frozen as `holo_checkpoint`: one Opus checkpoint plan,
Holo executes and reports progress, Opus repairs on escalation, Holo resumes with
repair actions in its ongoing history. No rubric_repair changes are enabled.
Task list is unchanged `tasks/g4.json`; no held-out tasks. Seed key `g4` matches
historical G4 and g4-gap60. Run name `holo-checkpoint-g4-v1`, 60-step cap.

Reuse historical G4 base/plan/stall/verify results (57 tasks, two repeats,
30-step limit), G3 Opus results (57-task overlap across g3-opus and
 g3-opus-always, single repeat), and g4-gap60 plan_stall (21 tasks, two repeats,
60-step limit). Do not label the full 57-task comparison a matched plan_stall
experiment. Historical controls differ in hardware, code vintage and, for G4,
step limit. The development set was outcome-selected; report that bias and
cluster uncertainty by task rather than treating repeats as independent tasks.

Estimated incremental spend $15–26: API $10–15, Modal $4–8, AWS $1–3. User
confirmed those remaining allocations after restricted AWS billing access was
denied. Eight t3.medium workers, existing t3.medium controller, one L40S,
max_num_seqs=8 and max_containers=1. API stopping threshold $12.50 leaves
$2.50 for in-flight usage against the $15 allocation; this is not a provider
hard billing cap. Independent 180-minute run deadline, 45-minute worker TTL,
controller shutdown backstop at 195 minutes. Stop on two agent/evaluator errors
or two invalid repairs, not on unfavorable success scores. Incomplete attempts
remain explicitly unscored; no automatic paid retries. Complete plans are
charged to method cost, including any caching adjustment. GPU cost separate.

Planned arguments:
`--agent router --run holo-checkpoint-g4-v1 --tasks /home/ubuntu/cua/tasks/g4.json --arms holo_checkpoint --shared-checkpoint-plan --seed-key g4 --repeats 2 --max-steps 60 --budget-usd 12.5 --ondemand 8 --spot 0 --stagger 3 --max-consecutive-voids 2 --stop-grace 30`.

No changes to unrelated active AWS machines; cleanup is scoped to this run's
workers and Modal Holo app, then stops the existing controller.

Launch confirmed at 09:24:22 UTC (04:24 EST), 2026-11-25: runner queued
114 attempts on eight slots. Execution code `a4a9065` (same method code as
protocol commit `3989cb5`); 44/44 controller tests passed. Controller-side watcher
and independent deadline timer were verified active before inference. Modal
reported one Holo container and previous Holo apps stopped. A local watcher also
stops GPU/fetches results; controller cleanup schedules its shutdown three minutes
after completion/early stop, with the original 195-minute backstop retained until
then. GPU utilization sampling runs every 30 seconds against the existing
container, with local logs. Results pending; no performance claims yet.

### 57-task run interrupted: recovered results (2026-11-25)

`holo-checkpoint-g4-v1` stopped around 10:54 UTC when the independent watcher
reached its two-error threshold. Both errors were OSWorld `Postconfig setup
failed` on Writer task b21acd93, repeats 1 and 2. No automatic rerun.
59 result rows were recovered: 57 valid scores across 29 distinct tasks, with
41 full successes (71.9%), plus two evaluator errors. This is NOT the completed
57-task / 114-attempt experiment. Remaining 55 attempts lack final result rows;
seven have partial trajectories. Early stopping and task ordering limit inference.

Matched scored-attempt historical comparisons:

| Historical arm | Matched attempts | Our full passes | Baseline full passes | Our API USD | Baseline API USD |
|---|---:|---:|---:|---:|---:|
| plan_stall, 60 steps | 25 | 12 | 11 | 2.97574 | 1.32454 |
| plan, 30 steps | 57 | 41 | 34 | 4.92854 | 1.41625 |
| base, 30 steps | 57 | 41 | 14 | 4.92854 | 0 |

On the comparable plan_stall subset, API per full success is $0.24798 versus
$0.12041. This partial run does not reproduce the six-task cost-per-success
advantage. Other comparisons have different step caps and all baselines are
historical. Do not claim benchmark-wide superiority or parity with Opus.

Persisted trajectories record $5.79432 across 194 Opus calls, including errored
and interrupted attempts (deduplicating repeated action records by i=0).
This is a lower bound on total billed API usage because the watchdog terminated
in-flight work; $4.92854 is only the scored-attempt subtotal. Full-run dollars
must not be substituted for subset costs in paired comparisons.

Local GPU samples span 09:25:28–10:54:28 UTC: 179 samples, mean utilization
89.8%. Rough GPU-only cost is $2.95 using deployment-to-stop timing, separate
from API; CPU/RAM/storage and AWS billing are not reconciled here.

Automatic local fetching failed after SSH connectivity was lost. The controller
was briefly restarted by the user to recover data. A full screenshot fetch hit
the laptop disk limit; only newly downloaded screenshot copies were removed
(originals retained on controller), and compact JSON/JSONL results plus logs were
successfully fetched. No benchmark/GPU restart occurred. AWS API verified zero
active run-tagged workers; controller shutdown command returned successfully
after retrieval. Raw trajectories remain gitignored; summary rows committed.


### Prepared local-inspection pilot and collaborator review (2026-11-25)

Not launched. See ROUTING_INSPECT_PILOT_PROTOCOL.md: eight G4-gap tasks,
three new arms, one repeat each; historical plan_stall reused without paid rerun.
The new arms isolate guarded metadata, local inspection, and pooled recovery.
Executed Opus actions remain in Holo history. Compact fetching avoids screenshots;
evaluator-error rows retain paid router accounting.

Validation: 50 offline tests passed; two existing tests requiring absent local
OSWorld task configurations were excluded. An initial broader invocation hit
that known missing-file failure. Full controller validation remains required.
No new model calls, VMs or GPU deployment were started.

Reviewed both collaborator branches at ed1c46d (same commit). Recomputed their
summary totals: plan_stall 20/42 for $2.05170 Opus; completion gate plus takeover
20/42 for $2.59086 Opus, plus gate fees. COLLABORATOR_ROUTING_REVIEW.md records
their trace findings, limitations and useful principles. The current pilot does
not yet address all false MET/completion blind spots.

Estimate: $5–8 total, with proposed reservations API $6 / Modal $3 / AWS $1.
No claim of a provider hard spending cap; the $4 API stop is reactive and requires
in-flight margin. Launch authorization and current budget reconciliation pending.


### Authorized launch: routing-inspect-v1 (2026-11-25)

User approved the 24-attempt pilot and budget allocation, baseline reuse and
automatic resource shutdown, and explicitly requested no repeated approval
questions for work within the project budget. This supersedes per-run approval
for that authorized scope; existing project lifetime limits still apply.
This pilot retains the $10 reservation (API6 / Modal3 / AWS1), $4 reactive API
threshold, one L40S, eight t3.medium worker slots and independent cleanup.
Full controller offline suite: 57 passed. Before launch, zero active OSWorld
workers and no active experiment Modal app were verified. The existing
controller was restarted; no duplicate controller was created.

Code commit a2aab02 synced to controller. The exact command is in
ROUTING_INSPECT_PILOT_PROTOCOL.md. Baseline is reused, not rerun.
Results pending; no claim of improved performance.

Launch correction: the systemd watcher was initially started as root, which
could not see Ubuntu's tmux socket. It treated launch as an exit and invoked
cleanup. GPU stop was also confirmed locally. No performance result claimed.
Retry uses systemd --uid=ubuntu for watcher and deadline; failed startup
artifacts are preserved separately. Reconcile any startup worker/API usage.

The second startup failed because the first watcher had left its log root-owned.
Journal confirmed permission denied on log redirection, followed by the shell's
unconditional shutdown. Corrected ownership; shutdown now follows successful
cleanup only. Watch/stop scripts refuse root execution. Both startups stopped
before model readiness: zero workers and zero Opus calls confirmed from logs
and scoped cleanup. GPU startup overhead remains part of total infrastructure cost.

Final start at approximately 21:04 UTC / 16:04 EST: verified watcher User=ubuntu,
ActiveState=active and RUNNER_ALIVE before GPU activation. Compact sync succeeds.
Deadline shortened to 65 minutes to preserve infrastructure margin; controller
shutdown remains independently armed. No scored results yet.

### Running pilot checkpoint, 21:31 UTC / 16:31 EST

8/24 attempts scored, four passes and four failures; no agent/evaluator errors.
All arms pass 00fa; on 0326 only holo_probe passes; guarded/inspect fail 04d
(probe still running). This is incomplete and not a method ranking. Recorded
physical API lower bound $0.79287 includes in-progress attempts.
See ROUTING_INSPECT_PILOT_RESULTS.md and committed partial summary.

Post-run watcher now schedules a three-minute systemd timer for shutdown-now,
instead of shutdown +3 (which immediately blocks new SSH logins). Final-copy
access remains open until actual shutdown. GPU/workers still stop immediately;
absolute run deadline is 22:09 UTC / 17:09 EST, slightly earlier than the original
65-minute deadline. Controller's independent backstop remains armed.

### Final routing-inspect-v1 pilot, 2026-11-25 17:03 EST

All 24 attempts completed: 11 passes, 13 task failures, zero agent/evaluator
errors or voids. Baseline was reused. Probe 6/8, guarded 2/8, inspect 3/8;
historical plan_stall 4/8. Probe API/success $0.12943 vs baseline $0.12560:
accuracy tradeoff, about 3% higher cost per success. Historical Opus 8/8.
Actual logged API $1.55962 over 51 calls with shared plans counted once.
GPU-only estimate ~$2.00 including two failed startups; AWS estimated
$0.40–$0.70, additional Modal overhead unreconciled. Roughly $4–$5 total,
not invoice-verified lifetime spend. Final Modal app stopped with zero tasks;
AWS API returned zero active project workers. All compact results fetched
before controller shutdown-now returned exit 0. AWS console then remained
blank, preventing independent confirmation of the controller EC2 state.
See ROUTING_INSPECT_PILOT_RESULTS.md for full results and limitations.

Post-run watcher fix ensures final compact fetch still executes when Modal
stop returns nonzero (including an already-stopped application). Seven
focused accounting/report/watcher tests passed. No method changes were
applied retrospectively to these results.

### Saved-document contract pilot, November 25 2026, 19:53 EST

Two bounded iterations: v1 stopped early for weak/unsupported predicates, then
v2 completed eight attempts on four tasks. Shared-contract control 1/4 and
evidence treatment 2/4, both $0.16892 standalone API. Actual v1+v2 API $0.23904
over six planning calls; GPU-only estimate $1.06503, AWS estimated $0.20–$0.50,
Modal overhead unreconciled. No paid repairs and no evidence-triggered correction:
the extra pass is not evidence of a routing benefit. No larger run launched.
Full controller tests 70 passed. GPU stopped, zero active workers verified,
controller independently observed Stopped in console after final compact fetch.
See CONTRACT_PILOT_RESULTS.md for per-task outcomes, limitations and next gate.

### Same-task Probe comparison, completed November 25 2026 EST

All 48 attempts scored: Probe 8/16, shared-plan stall 8/16, completion takeover
9/16. Physical API $3.46425; metered GPU $3.21973, other Modal $0.17460;
AWS estimated $0.70–$1.20. Controller independently verified Stopped; no active
workers and GPU stopped. See PROBE_PAIRED_RESULTS.md for standalone costs,
paired uncertainty, late-step allowance and failure analysis. Final summary saved.

### Full development-set Probe, launched November 25 2026 22:05 EST

User requested the older unchanged Probe on all Atharva's prepared tasks,
reusing existing baselines. Exact manifest verified: tasks/g4.json, 57 tasks ×
two repeats, 114 fresh Probe-only attempts. Reuse g4-dev60 at 8a2baee, no baseline
reruns. Execution snapshot 0b6a607; Probe unchanged from a4b2539. All 78 remote
tests passed. Existing controller restarted, zero tagged active workers at
preflight, previous Holo GPU stopped before deployment of one L40S, max sequences8.
Eight t3.medium worker slots, controller t3.medium. Estimate $15–22; reserve
$26 (API15, Modal8, AWS3); API dispatch stop10 with inflight buffer5. Independent
run deadline 06:34:21 UTC, controller backstop06:49:21 UTC. Completion watcher
stops GPU/workers and advances controller shutdown to three minutes after finish.
Compact JSON/log sync active. Modal preflight compute usage ~$13.59 before credits,
free storage excluded. AWS billing unavailable; costs remain estimates.
See PROBE_DEV60_PROTOCOL.md and PROBE_DEV60_RESULTS.md. No claim of superiority.

### Full Probe evaluation completed, November26 2026 00:42:45 EST

Final114/114 scored,82 full passes, five partials,27 zeros; no infrastructure
errors or voids. API$6.09795/203 calls, $0.07437 per success. Reused baselines
85/114 at$3.98012 and90/114 at$9.88440. Probe did not beat either accuracy;
stall is also cheaper. GPU stopped automatically12seconds after normal finish,
not due to errors or deadline. Metered GPU$5.12099, other Modal$0.28072;
AWS estimated$1–$3. See PROBE_DEV60_RESULTS.md for paired uncertainty/caveats.
Local sync missed last two rows. Recovered all final artifacts through a brief
controller-only restart after expired AWS console access was restored; no paid
model reruns. Queried zero active run workers, then shut controller down again.
