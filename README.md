# ai-agents-cua: a small local model with occasional Opus help, on OSWorld

**Goal:** an open-source computer-use agent harness that works well with models people can run on their own machines.

**Problem:** small models (about 9B parameters) handle short desktop tasks but fall well behind frontier models on long, multi-app ones.

**The experiment:** a 9B model (Holo-3.1-9B) executes desktop tasks with occasional Claude Opus 5.5 help. The original G0–G4 experiments use text-only advice. This branch also tests bounded Opus action takeover followed by handback to Holo with the full action history.

**The question:** *how much of the gap between "9B alone" and "Opus alone" does occasional help close, and at what cost* in Opus calls, dollars and screenshots sent to the cloud?

> **Status (2026-11-25):** work in progress. The numbers below come from a dev set. The held-out confirmation run (G5) hasn't been run yet, so treat the dev-set gains as optimistic.
>
> - **Operating rules and setup:** [AGENTS.md](AGENTS.md).
> - **Per-attempt results** behind every table: `results/<run>/summary.jsonl`.

The setup table below describes the original experiments. The checkpoint smoke tests on this branch use t3.medium workers and a single Modal L40S; each result section records its own configuration. See [experiment notes](EXPERIMENTS_SIDDHARTH.md) for commands, safeguards, and interrupted-run accounting.

## Workflow/completion diagnostic (2026-11-28)

On seven failure-enriched tasks with identical saved plans, the added workflow
and completion checks passed **3/7 versus 2/7**, with two wins and one regression.
Standalone API **$0.23963 versus $0.19934**; API/success **$0.07988 versus $0.09967**.
New physical API spend **$0.06325**. Do not scale yet: two capped workflows still
missed escalation, and one Opus verification falsely accepted a failing result.
[Full paired results and limitations](WORKFLOW_SMOKE7_RESULTS.md).

## Fixed stall-guard validation (2026-11-27)

Full Opus plan + Holo voting + guarded on-demand advice passed **10/16 (62.5%)**,
with mean partial-credit score **68.73%**, API **$0.41088**, and **$0.04109 per
full success**. Sixteen plans and only one recovery call; all three capped
failures received no advice. No execution errors. This is a standalone subset,
not evidence of beating the larger voting method. [Results and failure analysis](STALL_VALIDATION16_RESULTS.md).

## Focus follow-up (2026-11-26)

The four parallel focus-check attempts finished **3/4**, matching voting alone but
costing more: **$0.10795 new API spend; $0.29435 including reused plans**, or
**$0.09812 per success**. Calc still failed after a bounded repair and60steps.
Do not promote or scale this prompt-only intervention. [Full report](FOCUS_PILOT.md).

## Latest small voting test (2026-11-26)

**Do not promote this variant yet.** Detailed Opus plan + Holo five-sample voting
+ bounded repair passed **3/4**, costing **$0.18640 API ($0.06213/success)**;
the preceding non-voting Simple Probe passed4/4 at$0.19195. Calc unanimously
voted to type into the wrong focus and corrupted a source header despite correct
pivots. Six frozen-screen component tests found no clear action-quality gain;
adaptive sampling used20% fewer candidates but more requests, so GPU savings
remain unproven. No combined or larger run started. See
[complete small-test report](VOTE_COMPONENT_RESULTS.md),
[Calc diagnosis](VOTE_CALC_DIAGNOSIS.md), and committed summaries.

## Setup at a glance

| Piece | What we use |
|---|---|
| Benchmark | [OSWorld](https://github.com/xlang-ai/OSWorld) at commit `5123bfd`, AWS provider. Pool of 311 tasks: `test_all.json` minus tasks that need a proxy or Google Drive (`tasks/pool.json`). |
| VMs | One t3.xlarge per attempt in us-east-1: 14 on-demand + 23 spot, 37 at once. The runner lives on an AWS controller instance next to the VMs. |
| Episode | Reset, wait 60 s, then per step: model call, actions with a 5 s pause, new screenshot. At most 30 model calls (60 in the follow-ups). Then settle 20 s and run OSWorld's checker. |
| Small model | **Holo-3.1-9B** (H Company, Apache-2.0):<br>• vLLM 0.33.0 on one Modal H100, BF16, model revision pinned<br>• native function calling with 0–1000 coordinates, `tool_choice="required"`<br>• temperature 0.8, thinking on: at most 1,024 thinking tokens and 1,536 new tokens per step<br>• sees the first screenshot plus the latest five; past reasoning is dropped from the history |
| Tools for Holo | H publishes `click` and `answer`. We added `type`, `hotkey`, `scroll`, `drag`, `double_click`, `right_click` and `wait` in the same style, plus `infeasible(reason)`, mapped to OSWorld's `FAIL` for impossible tasks. |
| Opus 5.5 as an agent (upper bound) | Anthropic's computer-use tool (`computer_20251124`) with 1280×720 screenshots, effort medium. Same `infeasible` tool. Reached through the CMU AI Gateway (Bedrock). |
| Opus 5.5 as advisor | Text-only calls, effort medium. Opus sees the task, Holo's recent actions and the current screenshot. Its reply reaches Holo as an `<advisor>` block with the next screenshot. |
| Second 9B (G1 only) | UI-Mate-9B (Tencent, Apache-2.0), in its own published agent code, vendored unmodified in `third_party/ui_mate`. |

## Gates

The work is split into gates. Each has a cost estimate and a stop rule.

| Gate | What | Status |
|---|---|---|
| G0 | Plumbing. A do-nothing stub agent runs all 20 G1 tasks on real VMs; no checker passes it. | done |
| G1 | Holo vs UI-Mate, 20 tasks × 2. Pick the 9B. | done: Holo |
| G2 | Holo alone, 100 tasks × 2. Success rate, noise floor, and which logged signals come before a failure. | done |
| G3 | Opus alone on every task Holo failed at least once. Go/no-go: are there ≥10 tasks Holo always fails that Opus solves? | done: 26.8, go |
| G4 | Routing strategies ("arms") on a 57-task dev set, paired with Holo alone on the same seeds. | phase 1 + 2 follow-ups done |
| G5 | Best arm vs Holo alone on 100 held-out tasks (`tasks/g5_heldout.json`, frozen before any run). This is the number to report. | not run |

## Results

### Corrected stall detector smoke (2026-11-27)

[Six-task comparison](STALL_GUARD_RESULTS.md):6/6 with no new paid calls;
$0.09967standalone API including reused plans ($0.01661/success), versus
$0.11577for the previous detector on the same plans. VLC grew from19to42steps,
revealing missed unproductive navigation. API savings do not establish a speed
or general accuracy improvement. GPU stopped; worker termination logged;
independent controller verification pending. No baseline reruns or expansion.

### On-demand recovery smoke (2026-11-27)

[Results and cost accounting](DEMAND_RECOVERY_RESULTS.md): both on-demand
recovery variants passed6/6. Standalone API was$0.11577 without caching and
$0.11733 with caching; total physical API$0.13343 after sharing initial plans.
Each made one VLC advice call, which Opus judged an on-track false alarm.
Caching wrote875tokens but had no reuse. The historical upfront-branch arm
passed6/6 at$0.20716; differing plans prevent a causal improvement claim.
GPU/AWS billing is separate and unreconciled; sampled GPU utilization42.9%.
All experiment compute stopped. No larger run launched.

### Current routing work on this branch

[Opus transfer audit and local-planning ablation](OPUS_TRANSFER_AUDIT.md):
`holo_local_plan` is implemented and offline-tested, not yet benchmarked.
It removes the initial paid plan while retaining Holo Probe repair.

[Research review and exact Holo Probe method](ROUTING_RESEARCH_NOV26.md) (Nov 26):
primary-source routing/verification research, full-run failure and cost audit,
and hypotheses for generalization. Analysis only; no new paid experiment launched.

Completed: [same-task Probe comparison](PROBE_PAIRED_RESULTS.md), 48 attempts.
Older Probe 8/16 ($1.32432 API), shared-plan stall 8/16 ($1.05296),
completion takeover 9/16 ($2.28481). Probe did not beat the cheaper control;
one takeover pass needed the preserved 63-step allowance. Physical API $3.46425,
GPU $3.21973, other Modal $0.17460, AWS estimated $0.70–$1.20. Compute stopped.

Completed: [full 57-task Probe evaluation](PROBE_DEV60_RESULTS.md),114 attempts.
Our unchanged Holo Probe passed **82/114**, $6.09795 API ($0.07437/success).
Reused Atharva baselines: stall85/114, $3.98012; completion takeover90/114,
$9.88440. **Probe did not beat either in accuracy**, and stall is cheaper.
All114 scored with zero infrastructure errors. GPU stopped12seconds after normal
completion. GPU$5.12099, other Modal$0.28072, AWS estimated$1–$3, separately.
Historical plans/execution differ; this is development evidence, not G5.

Completed follow-up: [saved-document contract pilot results](CONTRACT_PILOT_RESULTS.md).
Eight scored attempts: evidence 2/4 vs shared-plan control 1/4, both $0.16892
standalone API. **Zero checks triggered correction or repair**, so the extra pass
cannot be attributed to verification. No larger run; GPU/workers/controller stopped.

Completed: [24-attempt local-inspection pilot](ROUTING_INSPECT_PILOT_RESULTS.md)
on eight existing development tasks, reusing historical plan_stall results.
Best new arm `holo_probe` passed 6/8 versus baseline 4/8, with API cost per
success $0.12943 versus $0.12560 (about 3% higher). This is an accuracy/cost
tradeoff, not established cost superiority or Opus parity.
[Collaborator review](COLLABORATOR_ROUTING_REVIEW.md) records Atharv's latest
completion-gate/takeover findings and which principles this experiment reuses.
The final report records accounting, failure modes and shutdown evidence.

### Larger Holo-checkpoint test: partial result (2026-11-25)

`holo-checkpoint-g4-v1` planned 57 tasks × two repeats, but stopped on two
OSWorld evaluator errors on the same Writer task. Recovered **41 full passes
out of 57 scored attempts**, plus two unscored evaluator errors; only **29
distinct tasks have valid scores**. This is not a completed 57-task result.
On the 25 scored attempts shared with historical 60-step `plan_stall`, our
method passed **12 vs 11**, costing **$2.97574 vs $1.32454 API**. The earlier
six-task API-cost advantage has not held on this partial comparison.
Persisted whole-run API usage is at least $5.79432, including interrupted work;
GPU-only cost roughly $2.95 separately. Sampled GPU utilization averaged 89.8%.
See [recovery and comparison details](EXPERIMENTS_SIDDHARTH.md#57-task-run-interrupted-recovered-results-2026-11-25).

### Rubric-guided repair rerun (2026-11-25)

`rubric-repair-v2` tested six development tasks from `tasks/takeover_smoke.json`
at commit `a4a9065`: **3 passes, 2 scored failures, 1 evaluator error**. Opus API
cost was **$0.75390** (six fresh plans plus 16 recovery calls), including the
unscored attempt. This is **38.7% more API cost** than `holo-checkpoint-v1`.
On the five tasks with valid scores in both runs, both methods passed **3/5**;
historical Opus-only passed **5/5**. There is no demonstrated improvement.

All six plans parsed successfully, but the stricter completion gate blocked
58 completion claims. Holo often put multiple checkpoint confirmations into
free-text evidence while reporting only one checkpoint ID. Two tasks passed at
the step cap after repeated blocked completion. Both targeted hard tasks still
failed; the references recovery ended UNRESOLVED, and the chart task never
received corrective actions. The formatting task has no valid score because
OSWorld postconfiguration failed during evaluation.

GPU-only deployment-window upper estimate: **$1.05690**, reported separately
from API. Worker base compute: **$0.08507**, excluding controller, CPU credits,
disks, IP/network and Modal CPU/RAM/storage. All six workers terminated, Modal
stopped with zero tasks, and the controller independently confirmed stopped.
Do not expand this candidate yet; retain the earlier Holo-checkpoint method as
the stronger smoke-test candidate. These are adaptive development tasks and
historical controls, not a fresh matched Opus-only comparison.

Exact command, per-task costs and limitations: [rerun report](EXPERIMENTS_SIDDHARTH.md#rubric-rerun-result-2026-11-25).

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

### Bounded Opus takeover smoke (6 development tasks, 60 steps)

`checkpoint-takeover-v1` (2026-11-25), execution commit `c843728`, branch
`siddharth/checkpoint-routing`: the prior four diagnostic tasks plus two seeded
G4 tasks (`tasks/takeover_smoke.json`). Twelve paired attempts, shared initial
checkpoint plans, one repeat, eight t3.medium slots, one L40S, and the same
60-step limit including Opus actions. No held-out tasks were used.

| Arm | Success | Total steps | Standalone-equivalent API cost | API cost/success |
|---|---:|---:|---:|---:|
| plan_stall | 2/6 | 220 | $0.51682 | $0.25841 |
| checkpoint_takeover | 4/6 | 226 | $1.28554 | $0.32139 |

The treatment checks every ten steps or on the existing stall signals. A visibly
OFF_TRACK checkpoint permits up to three direct Opus actions, at most twice per
episode. Opus uses Holo's tool schema; the executor appends those actions and
observations to Holo's existing history. Holo retains the task, plan, previous
actions, and fresh screenshot. The log separately records action provenance.
Early handback can include a screenshot-grounded state and next-step summary;
reaching the action cap does not imply successful recovery.

Two treatment-only wins, no control-only wins: paired difference +33.3 percentage
points, exact McNemar p=0.5, task-bootstrap 95% interval [0, +66.7] points (very
unstable at n=6). No matched base/Opus-only arms, so gap closed is not estimated.
This is a promising recovery signal, not evidence of novelty, non-inferiority,
or cost savings: the treatment used about 2.49 times the standalone API cost,
and API cost per success increased about 24%.

All 12 attempts scored, with no voids, capacity waits, agent/evaluator errors, or
invalid repair outputs. There were 23 checkpoint checks, 8 takeover bursts,
18 Opus actions, and 8 handbacks. A Writer selection was visibly repaired in one
action and Holo resumed formatting; the task passed. The added chart task also
passed under takeover but failed under control. Both arms failed the two harder
Writer tasks: repeated waits did not fix an unresponsive font-size dialog, and
the reference/cross-reference workflow remained incomplete. Cap-based handback
therefore still needs a better recovery-completion rule.

Physical logged API cost was $1.58508 over 65 calls, with initial plans generated
once and shared. The app's deployment-to-stop interval bounds GPU-only cost at
about $0.95 using [Modal's L40S rate](https://modal.com/pricing); AWS, CPU/RAM,
storage, and network billing are separate and not yet reconciled. A 20.6-second
sample averaged 80% GPU utilization (peak 100%); it is not a whole-run average.
The run finished at 05:55:07 UTC, the independent watcher completed cleanup at
05:55:12, and Modal reported stopped/zero containers. All 12 workers were verified
terminated, their termination schedules removed, and no run-tagged worker disks
remained. The controller was also verified stopped; AWS reported no running/pending
instances in us-east-1. Retained controller disk and model-cache storage remain.

Caveats: six development tasks, one repeat, adaptive method design after the first
pilot, different seed/plan realization from that pilot, and nondeterministic
screen/GPU trajectories. The original four-task control fell from 4/4 in the
previous pilot to 2/4 here, demonstrating substantial run-to-run variation.
One checkpoint explanation also confused normalized Holo coordinates with the
resized screenshot's pixel dimensions; coordinate conventions need clarification
before another run. No tuning or prompt changes were applied during this run.

Command (after `controller.py run --`; worker TTL and independent deadline 45 min):
```bash
--agent router --run checkpoint-takeover-v1 --tasks /home/ubuntu/cua/tasks/takeover_smoke.json --arms plan_stall checkpoint_takeover --shared-checkpoint-plan --seed-key checkpoint-takeover-v1 --max-steps 60 --budget-usd 3 --ondemand 8 --spot 0 --stagger 3 --max-consecutive-voids 2 --stop-grace 60
```

### Siddharth checkpoint diagnostic (4 development tasks, 60 steps)

`checkpoint-pilot-v1` (2026-11-25), branch `siddharth/checkpoint-routing`: two
seeded Calc and two Writer tasks, one repeat, paired Holo seeds and one shared
Opus checkpoint plan per task. Control uses `plan_stall`; treatment asks Opus to
check screenshot-visible progress every ten steps and injects advice only on
OFF_TRACK. This is a diagnostic, not a novelty or non-inferiority result.

| Arm | Success | Total steps | Standalone-equivalent API cost |
|---|---:|---:|---:|
| plan_stall | 4/4 | 138 | $0.31546 |
| checkpoint | 3/4 | 102 | $0.29553 |

One paired loss and no wins for checkpoints (McNemar exact p=1.0; task-bootstrap
95% interval for success difference [-75, 0] percentage points, unreliable at
n=4). No matched base/Opus arms were run, so gap closed is not estimated. The
control also received the checkpoint-style plan; historical plan_stall numbers
are not directly comparable. Identical seeds do not make concurrent GPU/screen
trajectories deterministic; actions diverged before the first intervention.

The failed Writer attempt received five sensible-looking off-track diagnoses
but could not reliably execute the font-size repair. Three other checkpoint
attempts succeeded without corrective advice. Detection therefore did not imply
recovery. API cost per success was about $0.099 vs $0.079 for plan_stall; the
lower total step count is not evidence of cost-preserving performance.

Logged physical API cost was $0.48297 (plans generated once and shared), plus a
$0.000176 readiness probe. Standalone costs above charge the initial plan to
each arm. One L40S ran for roughly 29 minutes: about $0.94 GPU-only at the listed
[$0.000542/second](https://modal.com/pricing); CPU/memory, storage, build, network and AWS charges are separate
and not yet reconciled to invoices. Four t3.medium slots; all eight attempts
scored, no void/agent/evaluator errors. L40S utilization averaged 69.8% in one
20.6-second sample with four workers (45.4 generated tokens/second); this is not
a whole-run average or a comparison against other GPU types.

Commands, safeguards, related work and limitations are in
[EXPERIMENTS_SIDDHARTH.md](EXPERIMENTS_SIDDHARTH.md). Analyze with
`python scripts/checkpoint_report.py results/checkpoint-pilot-v1`. Do not scale
this fixed-interval version on the strength of this pilot.

### Headline: routing arms on the G4 dev set (57 tasks × 2 repeats, 30 steps)

| Arm | What Opus does | Success | vs Holo alone (95% CI) | Wins / losses | Gap closed | Opus $ per attempt |
|---|---|---|---|---|---|---|
| base | nothing (Holo alone) | 36.8% | — | — | — | $0 |
| verify | checks every "done" / "impossible" claim; a rejection goes back to Holo | 40.0% | +3.1 [−4.1, +10.2] | 9 / 7 | 0.05 | $0.012 |
| **plan** | **writes one plan at step 0, then nothing** | **66.4%** | **+29.5 [+17.5, +42.1]** | **37 / 5 (p < 0.001)** | **0.50** | **$0.022** |
| stall | verify, plus advice when Holo looks stuck | 50.4% | +13.5 [+5.5, +22.7] | 17 / 4 (p = 0.007) | 0.23 | $0.029 |
| Opus alone | does the task itself (G3) | 96.2% | | | 1.00 | ~$0.16 |

- **How the numbers were computed:**
  - Holo's seed depends only on (task, repeat), so every arm sees the same Holo randomness.
  - Wins and losses are paired attempts, tested with an exact McNemar test.
  - The CI is a task-level paired bootstrap.
  - Gap closed = (arm − base) / (Opus − base).
- **Dev set composition:**
  - 27 "headroom" tasks (Holo failed both G2 runs, Opus solved them);
  - 20 tasks Holo failed once;
  - 10 tasks Holo always passes, to catch harm.
- **Regenerate the table:** `python scripts/g4_report.py g4`.

**What we learned:**
- **A single Opus plan is the best value by far.** Half the gap closed, for about 2¢ per attempt and one screenshot sent to the cloud.
  - Against Opus alone on these 57 tasks, the plan arm reaches 66% vs 96%. It uses about 1/7 of the Opus spend, but takes longer: 6.3 vs 3.7 minutes per attempt.
- **Opus checking "done" claims didn't help:**
  - 83 checks, 28 rejections, and the rejected attempts still ended at 4.7/25.
  - It accepted 15 false claims.
  - It hurt tasks Holo already solves (1.00 → 0.80), because Holo "fixed" finished work after a rejection.
- **Stall advice helps.** The triggers came from G2's logs:
  - the same action 3 times in a row;
  - the screen nearly unchanged (<0.2% of pixels) for 3 steps;
  - reaching step 15.

  It used 107 advice calls, on 4.3% of steps. The step-15 trigger fired most often (76).

### G1: choosing the 9B (20 tasks × 2, 30 steps)

| | Success | Notes |
|---|---|---|
| Holo-3.1-9B | 14.5 / 20 | 0.2% unparseable tool calls. Impossible tasks 0/4: Holo never called `infeasible`, and that is its whole deficit. |
| UI-Mate-9B | 15.5 / 20 | Fidelity check vs earlier independent runs: 8.5/9 on tasks those runs always passed. |

- **Decision:** keep Holo (rule: switch only if 4 or more tasks behind). It uses standard function calling, which fits a model-agnostic harness.
- **A first Holo run with `tool_choice="auto"` (`g1-holo`) is superseded.** In it, a third of Holo's steps came back as plain text instead of tool calls.
- **Load test:** one H100 saturates at about 170 calls/min, from about 40 concurrent sessions.

### G2: Holo alone at scale (100 tasks × 2, 30 steps)

- **Success:** 52.7% (197/200 valid attempts).
  - 42 tasks passed both runs, 19 passed one, 37 neither.
  - About 1 task in 5 flips between runs: that's the noise floor.
- **Failures:**
  - 55 attempts hit the 30-step cap;
  - 38 were false "done" claims;
  - impossible tasks 4/18.
- **By app:** chrome 10/10, os 12/14, thunderbird 6/8, writer 8/14, gimp 10/18, impress 16/32, vlc 5/10, vs_code 5/12, multi_apps 22.8/50, calc 9/29.
- **Mean 17.2 steps per attempt, 14 s per step, 50 minutes wall clock.**
- **Task `30e3e107`:** its checker crashes (`TypeError`), so it's excluded from later gates.

### G3: how much headroom is there? (Opus alone, 57 tasks, 30 steps)

- **Headroom H = 26.8 of the 37 tasks Holo failed twice** (stop threshold was ~10). Opus also solved 19 of the 20 tasks Holo failed once.
- **45.8/57 overall**, impossible tasks 7/8.
- **Mean 8.3 model calls per attempt.** Opus never hit the cap: it batches about 1.74 actions per call, vs Holo's 1.0.
- **One run only**, so there's no noise estimate for Opus.

### G4 follow-ups: where does the plan arm lose to Opus?

On 21 tasks Opus beat the plan arm, a gap of 18 task-points from 36 failed plan attempts. Reading every failed attempt:
- **Opus's plans were almost always right; the gap is in Holo's execution.** First-pass breakdown:

| Cause | Attempts |
|---|---|
| ran out of steps while on track | 14 |
| false "done" | 9 |
| loops on a click that doesn't land | 8 |
| no Ctrl/Shift-held click in Holo's tools, so no multi-select | 5 |

- **Opus also takes shorter routes.** It types whole blocks of cells at once and uses terminal commands (a one-line GIMP batch crop, `sed`, `printf` to a CSV), where Holo clicks through menus.

**Follow-up 1: just give it 60 steps** (`g4-steps60`, the 14 "out of steps" attempts, plan arm):
- **Only 2 of 14 recovered.**
- 6 spent the extra steps in loops, 3 finished but were wrong, and 3 were still slowly on track at step 60.
- So most cap failures are loops, not shortage of steps.
- **This run also exposed a harness bug.** Holo sometimes writes coordinates as `x="85, 526"` or with `y` missing. These were parsed as a no-op, and Holo then copied the format. That wasted 5.6% of steps in this run, so it's fixed in `HoloAgent._fix_coords`; replaying all past runs, 150 of 157 malformed calls now parse.

**Follow-up 2: plan + stall advice at 60 steps** (`g4-gap60`, all 21 gap tasks × 2, arm `plan_stall`):

| On the 21 gap tasks | Success | Opus $ per attempt |
|---|---|---|
| Holo alone, 30 steps | 16.7% | $0 |
| plan, 30 steps | 14.3% | $0.022 |
| stall, 30 steps | 32.4% | ~$0.03 |
| **plan_stall, 60 steps** | **52.4%** | **$0.049** |
| Opus alone | 100% | ~$0.16 |

- **Against plan at 30 steps:**
  - 17 wins, 3 losses (p = 0.003), closing 44% of this gap.
  - Cleanest control, the same 14 attempts both at 60 steps: plan 2/14, plan_stall 7/14.
- **Caveats:**
  - These tasks were picked because the plan arm failed them, so any rerun is flattered by regression to the mean.
  - Three things changed at once: stall advice, 60 steps and the coordinate fix.
  - Opus's plan is re-drawn every run, and its quality varies a lot. One task got a one-line terminal command and finished in 4 steps, instead of 30–60 steps of menu clicking. 10 of the 22 wins used no advice and at most 30 steps.
- **The 20 remaining failures:**
  - 11 false "done", now the largest bucket;
  - 9 at the 60-step cap, including both Ctrl/Shift multi-select tasks.

### Costs so far

| Run(s) | Opus | GPU + AWS |
|---|---|---|
| G0 + G1 | — | ~$11 |
| G2 | — | ~$8 |
| G3 (+ smoke, + 10 always-solved tasks) | $10.73 | ~$1 |
| G4 phase 1 | $7.22 | ~$15 |
| G4 follow-ups | $2.41 | ~$12 |

- **Per Holo attempt:** about $0.12–0.20, VM plus GPU share.
- **Opus advisor calls:** about 1–3¢ each.
- **Unit prices:** a Modal H100 is $3.95/h; a t3.xlarge is $0.166/h on-demand and $0.03–0.055/h spot.

## Next steps (tentative)

1. **Fix Holo's tools and prompts**, then rerun on the dev set:
   - a modifier option on click and drag, for Ctrl/Shift multi-select;
   - a plan prompt that asks for few-action routes (Name Box, typing several cells at once, terminal commands);
   - a completion check against false "done": a checklist in the plan, and/or plain rule-based checks such as "saved?" or "dialog closed?".

   When comparing edits that don't touch planning, hold the Opus plan fixed per task, so plan sampling doesn't add noise.
2. **G5:** Holo alone vs the best arm (currently `plan_stall`, 60 steps) on the 100 held-out tasks.
3. **Not run yet:**
   - the random-escalation control for the stall arm;
   - an open-weight advisor (Kimi-K3.1-Pro via Sail) in place of Opus, which tests whether the help needs a closed model;
   - an `ask_advisor` tool, so Holo decides when to ask.
4. **A structured edit ledger.** For each harness change, record the root cause, the edit, the tasks it should fix and the tasks it actually fixed. Use it to pick targeted evaluations. This is a cheap, human-reviewed version of automated harness optimization; the full automated loop would cost about 10× our budget.

## Repository layout

```
harness/
  holo_agent.py    Holo-3.1-9B agent: tool schema, prompt, coordinate repair, router hooks
  opus_agent.py    Opus 5.5 alone, Anthropic computer-use tool (G3 upper bound)
  router.py        G4 arms: base, verify, plan, stall, random, plan_stall
  uimate.py        UI-Mate-9B in its own agent (G1)
  runner.py        many VMs at once: queue, spot/on-demand slots, void and re-queue, resume, paired seeds
  llm.py           vLLM client with the shared output limits; aws_spot.py: spot launches without editing OSWorld
  offline.py       stub agent and fake environment for offline tests
modal_app/vllm_server.py   vLLM on one Modal H100 (Holo or UI-Mate)
scripts/
  aws_setup.py     one-time AWS setup (security groups, roles, restricted IAM user, key pair)
  controller.py    start / sync / set up / run / fetch / stop the AWS controller
  watch_run.sh     wait for a run to end, then stop the GPU and fetch results
  kill_all.py      emergency stop: every OSWorld instance plus the Modal GPU apps
  g4_report.py, summarize.py, signals.py   analysis; load_test.py, probe.py   serving checks
tasks/             frozen task lists (*.json) and the seeded scripts that built them (make_*.py)
results/<run>/summary.jsonl   one line per attempt: task, arm, repeat, score, steps, end, timings, Opus usage
tests/test_offline.py         offline tests (no VM, no network)
third_party/ui_mate/          UI-Mate's agent code, vendored unmodified (Apache-2.0)
```

## Reproducing

See [AGENTS.md](AGENTS.md). It covers:
- one-time AWS, Modal and API-key setup;
- the exact command behind every run above;
- how runs are watched and stopped;
- how to record new results.

You'll need your own AWS account, Modal account and Opus access. OSWorld is cloned separately at `5123bfd`, and its VMs only ever run on AWS.

## Third-party code and models

- **OSWorld:** xlang-ai/OSWorld, not vendored; clone it yourself.
- **UI-Mate agent code:** Tencent, Apache-2.0, vendored in `third_party/ui_mate` with its license.
- **Models:** Holo-3.1-9B (H Company) and UI-Mate-9B (Tencent) are Apache-2.0 open weights, pulled from Hugging Face at pinned revisions.

[Transition guard pilot](TRANSITION_GUARD_PILOT.md): stopped early after checkpoint-ID formatting caused spurious escalation; $0.23377 recorded API, zero scored tasks. Parser fix passes offline tests; not yet cloud-validated.

[Corrected four-task pilot](TRANSITION_GUARD_SMOKE4.md): also stopped early ($0.26429 recorded API, zero scored); generic button gates and progress/precondition confusion caused false blocks. Do not expand this variant.

### Simple checkpoint pilot (November 26)

[Detailed results](SIMPLE_PROBE_PILOT.md): same four development task/repeat keys,
4/4 passes, $0.19195 API ($0.04799/success), four detailed plans and zero repairs.
Format-driven holds removed. Matches Atharva/Anirudh 4/4 but costs more than
their $0.12720/$0.11217 API totals; not a cost win or broad accuracy claim.

## Latest full checkpoint comparison

[Completed results and cost definitions](CHECKPOINT_FULL_RESULTS.md). Existing baselines were reused; no baseline experiment was rerun.

| Method | Success¹ | All-in per attempt² | Per success¹ ² | Minutes per attempt |
|---|---:|---:|---:|---:|
| Holo alone | 36.8% | ~$0.03 | ~$0.09 | 7.0 |
| Holo + Opus plan + stall advice | 77.5% | ~$0.07 | ~$0.09 | 7.7 |
| Holo + Opus plan + stall advice + check every claim | 82.0% | ~$0.12 | ~$0.15 | 8.2 |
| Holo + Opus plan + stall advice + escalate when stuck | 79.7% | ~$0.09 | ~$0.12 | 8.2 |
| Holo (voting) + Opus plan + stall advice³ | 83.9% | ~$0.09 | ~$0.10 | 8.7 |
| Holo + Opus plan + stall advice + check every claim + assistive checkpoints | 83.7% | ~$0.15–0.16 | ~$0.18–0.19 | 10.7 |
| Holo + Opus plan + stall advice + check every claim + checkpoints + evidence in stall advice | 79.3% | ~$0.14–0.16 | ~$0.18–0.20 | 9.9 |
| Kimi alone³ | 73.7% | ~$0.32 | ~$0.43 | 5.4 |
| Opus alone | 96.2% | ~$0.17 | ~$0.17 | 3.7 |

¹ **Success means mean benchmark score, including partial credit**, matching the reference table. It is not the fraction of fully passed attempts. “Per success” here is all-in cost per attempt divided by mean score. The linked full report also contains API-only cost per full success.

² All-in includes API, GPU and AWS. Historical rows retain their reported estimates and differing serving configurations/step budgets. For the two checkpoint rows, add half of the combined $13–16 estimated compute cost to each arm's fully attributed API cost, then divide by 114 attempts. This equal compute allocation is an approximation, not per-arm metered billing. Minutes are mean logged `total_s / 60`, not whole-run wall time. API-only results remain the appropriate comparison when Holo runs locally.

³ Voting and Kimi figures are transcribed from the supplied reference screenshot; their underlying run artifacts were not independently verified here. Do not infer a statistically significant ranking from these point estimates.

The full-pass results are 91/114 for assistive checkpoints and 86/114 for checkpoints with evidence in stall advice, versus 90/114 for the completion-check baseline. The one-pass increase is not statistically conclusive and costs 3.2% more API. Better accuracy at lower cost has not been demonstrated.
