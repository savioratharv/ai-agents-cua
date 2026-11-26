# ai-agents-cua: a small local model with occasional Opus help, on OSWorld

**Goal:** an open-source computer-use agent harness that works well with models people can run on their own machines.

**Problem:** small models (about 9B parameters) handle short desktop tasks but fall well behind frontier models on long, multi-app ones.

**The experiment:** a 9B model (Holo-3.1-9B) takes every action. Claude Opus 5.5 is asked for help only occasionally, and only as an advisor: it never moves the mouse.

**The question:** *how much of the gap between "9B alone" and "Opus alone" does occasional help close, and at what cost* in Opus calls, dollars and screenshots sent to the cloud?

> **Status (2026-11-24):** work in progress. The numbers below come from a dev set. The held-out confirmation run (G5) hasn't been run yet, so treat the dev-set gains as optimistic.
>
> - **Operating rules and setup:** [AGENTS.md](AGENTS.md).
> - **Per-attempt results** behind every table: `results/<run>/summary.jsonl`.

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

### Offline: decision models as a cheap router (no new runs)

Can a closed-question "decision" model, at about $0.0003 a call, tell us when Holo needs help? `scripts/decider_offline.py` replays logged Holo attempts through OpenRouter's `/api/alpha/decisions` and compares the answers with the checker's scores. Only the task instruction and screenshots are sent; checker configs never are.

- **Models:**
  - `google/gemini-decision-1`;
  - `openai/gpt-6-luna-decisions`;
  - `typesafe/jev-1.14`.
- **Inputs:** 1280×720 PNGs, the same bytes for each model.
- **Cost:** $2.49 for 9,366 calls. Median latency: Gemini 0.8–1.1 s, Luna 0.65 s, Jev 0.4 s.

**1. Checking "done" claims.** All 448 final "done" claims from G1-v2, G2, G4, g4-steps60 and g4-gap60, of which 135 were false (score < 1).
- **Inputs:** the task, Holo's last 8 actions, the first and final screenshots, and in one variant Holo's final report.
- **Thresholds:** set on half the tasks, so that at most 10% of true claims are rejected, then applied to the other half, both ways.

| Model | AUROC (95% CI, task bootstrap) | False claims caught (held out) | True claims rejected | Of the 30 false claims Opus verify accepted in G4's verify + stall arms (15 in verify alone) |
|---|---|---|---|---|
| Gemini, no report | 0.81 [0.73, 0.88] | 70/135 | 31/313 | 14 caught (7/79 true rejected) |
| Gemini, with report | 0.82 [0.75, 0.88] | 68/135 | 30/313 | 13 caught (8/79) |
| Luna, with report | 0.81 [0.73, 0.88] | 65/135 | 29/313 | 15 caught (8/79) |
| Luna, no report | 0.75 [0.67, 0.84] | 47/135 | 32/313 | 10 caught (10/79) |
| Jev, no report | 0.78 [0.68, 0.86] | 74/135 | 30/313 | 15 caught (7/79) |

- **About half the false claims are caught,** for roughly 10% of true claims rejected. That includes about half of the ones Opus verify let through, at about 1/50 of a verify call's price.
- **Holo's report doesn't sway Gemini; Luna leans on it.** Luna's probabilities are also coarse (often exactly 0 or 1).
- **The Opus column covers only claims Opus accepted.** A claim Opus rejected was never scored, so Opus's own false-alarm rate is unknown.

**2. A per-step monitor: does it warn early about attempts that will fail?**
- **Data:** G4 base arm (Holo alone), 114 attempts (72 failing), 2,226 steps.
- **Inputs:** the task, the last 8 actions, Holo's reasoning, and the screenshots before and after each action.
- **Questions:** did the action work, is the agent stuck, is it on track, how far along is it.
- **Limits applied:** live flag limits, i.e. a cooldown of 4 steps and at most 3 flags.

| Trigger | Failing attempts flagged by step 10 / 15 | Passing attempts flagged by step 10 / ever | Flags per attempt |
|---|---|---|---|
| Current stall checks | 17% / 83% | 10% / 43% | 0.96 |
| Fixed step 12 ("still running") | 0% / 82% | 0% / 48% | 0.69 |
| Fixed step 10 | 88% / 88% | 57% / 57% | 0.76 |
| Random, 5% per step | 38% / 49% | 34% / 45% | 0.84 |
| Gemini "not on track" ≥ 0.49 | 74% / 83% | 40% / 40% | 1.69 |

- **Weak discrimination:**
  - Among attempts still running, "not on track" predicts failure with AUROC 0.63 / 0.58 / 0.58 at steps 5 / 10 / 15 for Gemini, and 0.66 / 0.61 / 0.64 for Luna.
  - "Stuck" and "action had no effect" are near chance for all three models, and Jev is near chance on everything.
- **Most of the signal is elapsed time:**
  - Failing attempts run to the cap (median 30 steps, vs 12 for passing ones).
  - So "Holo is still going at step ~12" flags almost the same attempts as our stall checks, which mostly fire at step 15.
- **What Gemini adds is earlier flags at a similar false-alarm rate,** not better targeting. On 42 passing attempts that difference is within noise. The thresholds here were picked in-sample.
- **Earlier flags cost more:** 1.69 flags per attempt vs 0.96. If each flag meant Opus acting for about 3 steps, that is roughly 10¢ vs 4¢ per attempt.
- **No clear winner on the done check:** the AUROC intervals all overlap. Jev catches the most at this threshold and is the cheapest. Luna's thresholds swing between halves of the data (0.27/0.13; 0.04/0.01 without the report), so a live Luna threshold would be fragile.

**What we learned:**
- **The done check works as a cheap gate.** The step monitor isn't worth wiring in yet.
- **Detection alone hasn't paid off:** when Opus rejected a claim in G4, Holo rarely recovered.
- **So a gate is only useful paired with a stronger response,** such as Opus taking over to finish the task.

### Live: done gate + Opus takeover (`g4-gate60`, 21 gap tasks × 2, 60 steps)

Arm `plan_stall_gate`, which is `plan_stall` plus a gate on every "done" claim, paired by (task, repeat) with `g4-gap60` (same tasks, seed key `g4`). Runner arguments are in AGENTS.md; `scripts/gate_report.py` gives the numbers below.
- **The gate:** Gemini Decision 1 via OpenRouter, sent the same inputs as the offline "no report" variant. A test replays logged claims through the router and checks the request is byte-identical. It rejects when P(complete) < 0.50.
  - That threshold was fit on the 337 pilot claims from tasks *outside* the gap set (at most 10% of true claims rejected) and frozen before the run.
  - `infeasible` claims aren't gated.
- **The takeover:** a fresh Opus-alone agent, told another agent claims the task is done but a check doubts it, gets Holo's last actions and up to 10 steps within the 60-step budget. Holo never gets control back.

| On the 21 gap tasks × 2 | Mean score | Passes (score ≥ 1) | Opus $ per attempt |
|---|---|---|---|
| plan_stall (`g4-gap60`) | 52.4% | 20/42 | $0.049 |
| plan_stall_gate (`g4-gate60`) | 51.9% | 20/42 | $0.062 |

- **No measurable effect.** Each run won 9 paired attempts the other lost (McNemar p = 1.0). The 95% CI on the difference is ±24 points (task bootstrap). The gate could change at most the 8 attempts it rejected, about 19 points, so this run is too noisy to see an effect of that size. The noise comes from Holo's sampling and a re-drawn Opus plan.
- **What the gate saw:** 27 "done" claims (the other attempts ended with 13 caps and 2 `infeasible`). There were no errors, and it cost $0.007 in total.
- **The rejection rate transferred:** 8 of 27 claims live, vs about 11 of 30 predicted from `g4-gap60`'s claims.
- **Rejected 8, and Opus took over** (4.1 steps on average, max 8; $0.62 in all, about 8¢ each). 7 of the 8 passed:
  - **2 real fixes:** body text underlined but still black (986fc832); duplicate charts stacked over a table (347ef137).
  - **5 likely true claims rejected** (00fa164e r1, 9ec204e4 ×2, a53f80cd ×2). Evidence:
    - In each, Holo had saved after its last edit; after that it only scrolled or clicked slide thumbnails.
    - The screen the gate saw had no open dialog.
    - Opus navigated, re-saved, made no content edits, and reported the task complete, in 2–5 steps each.
  - **1 out of budget:** Holo claimed at step 59, leaving Opus 2 steps (415ef462), and it scored 0. The control passed this task.
  - The claims can't be scored as Holo left them, because Opus acted before scoring. So "caught" is judged from what Opus did.
- **Accepted 19; 9 of them were false.** Four of those got P ≥ 0.86. On this run's 19 accepted claims, raising the threshold wouldn't have helped: at 0.70 it would reject 1 more false claim and 5 more true ones.
- **Against the pilot:** offline, the gate caught about half of all false claims. Here it caught 2, maybe 3, of about 11–12, while rejecting about 5 of about 15 true claims.
- **It's a task-level blind spot, not drift.**
  - The tasks whose false claims got through scored high in the pilot too: 841b50aa's false claims 0.88–0.93, f918266a's 0.92–0.94, 8979838c's 0.81–0.87.
  - On these tasks, true and false claims get about the same P. The errors don't show on screen: file contents, values off-screen, a wrong cell.
  - The gap tasks were picked because they're hard, so they have more of these errors than the pilot's full mix.
- **Cost:** Opus $2.59 (plans, advice, takeovers), OpenRouter $0.007, GPU + AWS about $3. Attempts took 785 s on average, vs 665 s in `g4-gap60`.

**What we learned:**
- **The takeover works and is cheap.** Given control on a doubted claim, Opus either fixes it or confirms in a few steps, for about 8¢. It opened the source file to check when it needed to.
- **The screenshot gate is the weak link on hard tasks.** The false claims it misses look done on screen, on the same tasks every run. On this set it also rejected about a third of the true claims.
- **Two cheap next steps:**
  - Skip the gate and hand every "done" claim to Opus to check and finish: about 27 × 8¢ ≈ $2 per 42 attempts, if Opus also opens files to check, as it did here.
  - Reserve a few steps for a takeover, so a claim at step 59 still gets a real check.

### Shadow: does VM evidence fix the gate's blind spot? (`g4-shadow60`, 21 gap tasks × 2, 60 steps)

Arm `plan_stall_shadow`: `plan_stall` unchanged, plus a measurement at each "done" claim that nothing acts on. Runner arguments are in AGENTS.md; `scripts/probe_report.py g4-shadow60 g4-gap60` gives the numbers below.
- **The evidence** (`harness/probes.py`), read-only, through OSWorld's own VM server:
  - window titles, status-bar text and open dialogs, from the accessibility tree;
  - the visible elements of the active window (role, name, text, value);
  - files under the home directory changed since the attempt started;
  - the saved text of the newest changed documents (docx/xlsx/pptx, odt/ods/odp, plain text): paragraphs, cell values and formulas, slide text.
  - It never sees the task config, so it can't read the checker's answers.
- **Two scores per claim** from Gemini Decision 1, on the same claim: screenshots only (exactly `plan_stall_gate`'s request) and screenshots + the evidence as text (median 5.5k characters).
- **Labels:** since nothing acted on the scores, each claim's checker score labels both (pass = score ≥ 1).

| On 31 done claims (14 true, 17 false) | AUROC (95% CI, task bootstrap) | False claims caught | True claims rejected |
|---|---|---|---|
| Screenshot only | 0.42 [0.22, 0.65] | 3/17 | 1/14 |
| Screenshot + VM evidence | 0.58 [0.33, 0.83] | 2/17 | 1/14 |

- **Evidence helps the ranking a little, not enough to use.**
  - On the same claims, evidence minus screenshot AUROC is +0.16, 95% CI [+0.02, +0.28].
  - But 0.58 is near chance, and at a threshold rejecting ~10% of true claims (the 10th percentile, in-sample) it catches no more false claims.
- **The screenshot gate is below chance on these tasks** (0.42), confirming the blind spot seen in `g4-gate60`.
- **Why the evidence misses:** the high-scoring false claims fail on document properties the text extraction doesn't read. Judged from the task instructions only:
  - charts ("create two column bar charts": P = 0.90);
  - slide background colours and speaker notes ("purple background, add a note": P = 0.78, 0.70);
  - number formats and locale ("decimal separator as a comma": P = 0.92, 0.93; the saved cells held plain numbers).
- **Noise:** the changed-file list also carries background files on every claim (dconf, the VM server's own screenshot, recently-used lists, GNOME notifications). They took no content slots but add clutter.
- **The probe itself was reliable:** no errors on 31 claims, median 6.7 s per claim (max 14.7).
- **Success vs `g4-gap60`** (same arm logic, so a replicate):
  - 16/42 vs 20/42 passes (mean score 42.0% vs 52.4%);
  - 4 wins, 8 losses, McNemar p = 0.39: within the noise of Holo's sampling and re-drawn Opus plans.
- **Cost:** Opus $1.82 (plans and advice, about 4¢ per attempt), OpenRouter $0.024 (both scores, ~$0.0008 per claim), GPU + AWS about $4.

**What we learned:**
- **Reading the saved text isn't enough.** The errors that slip through live in charts, fills, notes and number formats, or in values the checker computes from the file.
- **Next options:**
  - extend the extraction (notes, charts, fills, number formats; filter background files) and rerun the shadow arm, noting that these were chosen from this set's failures;
  - or skip detection and let Opus check and finish every "done" claim. That bounds what any gate could add, since a gate only picks which claims get that check.

### Ceiling for any done gate: Opus checks every claim (`g4-check60-ar`, 21 gap tasks × 2, 60 steps)

Arm `plan_stall_check`: `plan_stall`, plus `plan_stall_gate`'s Opus takeover on **every** "done" claim, with no gate in front.
- **Name:** launched as `g4-check60` and renamed afterwards, because a separate run of the same arm idea on the `done-gate-takeover` branch also uses that name. Its rows in `summary.jsonl` still say `"run": "g4-check60"`. The two runs are independent replicates: same tasks and seeds, separately written prompts and step rules.
- **The takeover:** Opus is told the other agent says it has finished, gets Holo's last actions, checks, and finishes anything missing. It has up to 10 steps within the 60-step budget, and Holo never resumes.
- **Why it's the ceiling:** a gate can only choose which claims get this takeover, so this arm bounds what any done gate (screenshot, VM evidence, or other) could add.
- **Comparisons:** paired by (task, repeat) with seed key `g4`, against `g4-gap60` and `g4-shadow60` (both `plan_stall` logic) and `g4-gate60`. Runner arguments are in AGENTS.md.

| On the 21 gap tasks × 2 | Passes (score ≥ 1) | Mean score | Opus $ per attempt |
|---|---|---|---|
| plan_stall (`g4-gap60`) | 20/42 | 52.4% | $0.049 |
| plan_stall (`g4-shadow60`, same logic, a replicate) | 16/42 | 42.0% | $0.043 |
| plan_stall_gate (`g4-gate60`) | 20/42 | 51.9% | $0.062 |
| **plan_stall_check (`g4-check60-ar`)** | **21/42** | **50.0%** | **$0.106** |
| Opus alone | 42/42 | 100% | ~$0.16 |

- **No measurable gain:**
  - vs `g4-gap60`: +2.4 points, 95% CI [−19.0, +23.8], 8 wins / 7 losses, McNemar p = 1.0;
  - vs `g4-shadow60`: +11.9 points, CI [−4.8, +28.6], 10 / 5, p = 0.30;
  - vs the two `plan_stall` runs pooled: 50.0% vs 42.9% passes.
  - Run-to-run noise on these 42 attempts (20 vs 16 for the same logic) is as large as any effect.
- **What the takeovers did:**
  - 26 takeovers (every claim; no claim came with other actions), 3.8 Opus steps on average (max 9), about 8¢ each, $2.18 in all.
  - 17 of the 26 attempts passed.
  - **Opus confirmed 9 claims that still failed** (0326d92d ×2, 21ab7b40, 415ef462, 8979838c ×2, a01fbce3, a53f80cd ×2). Judged from the task instructions, these are mostly formatting properties, the kinds the gate also missed:
    - charts;
    - font colour and bold, and number types;
    - slide backgrounds and notes;
    - decimal separators;
    - plus one multi-app file task.
- **Late claims get little room:** 7 claims came at step 50 or later; 3 of those passed.
- **The other half of the failures is untouched:** 14 attempts ran to the 60-step cap without a claim, so no takeover could start.
- **Cost:** Opus $4.46 (plans, advice, takeovers), about 2.2× `plan_stall`'s; GPU + AWS about $3.5. Attempts took 871 s on average, vs 665 s in `g4-gap60`.

**What we learned:**
- **Done gates have little headroom on these tasks.** Checking every claim with Opus, the most any gate could do, adds a few points at most at this sample size, for about 6¢ more per attempt.
- **Opus's own check is not reliable on these tasks.** About a third of the claims it confirmed still failed, so a stronger detector in front wouldn't change much.
- **The remaining gap is elsewhere:**
  - attempts that never finish (a third of attempts hit the cap);
  - errors that neither the gate nor Opus notices on screen.
  - Holo's tools and plans (next steps, item 1) and capped attempts are the better targets.
- **Caveats:**
  - 42 attempts on tasks chosen because the plan arm failed them.
  - Takeovers start inside the 60-step budget, so late claims get few Opus steps.

### Costs so far

| Run(s) | Opus | GPU + AWS |
|---|---|---|
| G0 + G1 | — | ~$11 |
| G2 | — | ~$8 |
| G3 (+ smoke, + 10 always-solved tasks) | $10.73 | ~$1 |
| G4 phase 1 | $7.22 | ~$15 |
| G4 follow-ups | $2.41 | ~$12 |
| Decision-model offline pilot (OpenRouter) | — | $2.49 |
| Done gate + Opus takeover (`g4-gate60`) | $2.59 | ~$3, plus $0.007 OpenRouter |
| VM-evidence shadow run (`g4-shadow60`) | $1.82 | ~$4, plus $0.024 OpenRouter |
| Opus checks every done claim (`g4-check60-ar`) | $4.46 | ~$3.5 |

- **Per Holo attempt:** about $0.12–0.20, VM plus GPU share.
- **Opus advisor calls:** about 1–3¢ each.
- **Unit prices:** a Modal H100 is $3.95/h; a t3.xlarge is $0.166/h on-demand and $0.03–0.055/h spot.

## Next steps (tentative)

1. **Fix Holo's tools and prompts**, then rerun on the dev set:
   - a modifier option on click and drag, for Ctrl/Shift multi-select;
   - a plan prompt that asks for few-action routes (Name Box, typing several cells at once, terminal commands);
   - a completion check against false "done": a checklist in the plan, plain rule-based checks such as "saved?" or "dialog closed?", or Opus checking and finishing every "done" claim. The screenshot-based Gemini Decision gate caught few of the false claims live (`g4-gate60`), though the Opus takeover behind it worked; adding accessibility-tree and saved-text evidence helped its ranking only slightly (`g4-shadow60`), and even Opus checking every claim added no measurable gain (`g4-check60-ar`), so done checks have little headroom on the gap tasks.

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
  router.py        G4 arms: base, verify, plan, stall, random, plan_stall, plan_stall_gate (done gate + Opus takeover),
                   plan_stall_shadow (VM evidence + both gate scores, measured only), plan_stall_vmgate (gate on evidence),
                   plan_stall_check (Opus takeover on every done claim, no gate)
  decider.py       the done gate: one Gemini Decision 1 call per done claim via OpenRouter (shared with the offline pilot)
  probes.py        read-only VM evidence for the done gate: accessibility tree, changed files, saved document text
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
  decider_offline.py   offline test of decision models (OpenRouter) as a router, on logged runs
  gate_report.py   done gate + takeover run vs the same tasks without it, paired
  probe_report.py  shadow run: screenshot-only vs screenshot + VM evidence gate on the same claims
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
