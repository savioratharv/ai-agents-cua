# ai-agents-cua: a small local model with occasional Opus help, on OSWorld

**Goal:** an open-source computer-use agent harness that works well with models people can run on their own machines.

**Problem:** small models (about 9B parameters) handle short desktop tasks but fall well behind frontier models on long, multi-app ones.

**The experiment:** a 9B model (Holo-3.1-9B) takes every action. Claude Opus 5.5 is asked for help only occasionally, and only as an advisor: it never moves the mouse.

**The question:** *how much of the gap between "9B alone" and "Opus alone" does occasional help close, and at what cost* in Opus calls, dollars and screenshots sent to the cloud?

> **Status (2026-11-25):** work in progress. The numbers below come from a dev set. The held-out confirmation run (G5) hasn't been run yet, so treat the dev-set gains as optimistic.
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
| G4 | Routing strategies ("arms") on a 57-task dev set, paired with Holo alone on the same seeds. | phase 1, follow-ups, and the full dev set at 60 steps done |
| G5 | Best arm vs Holo alone on 100 held-out tasks (`tasks/g5_heldout.json`, frozen before any run). This is the number to report. | not run |

## Results

### Headline: routing arms on the G4 dev set (57 tasks × 2 repeats, 30 steps unless marked)

| Arm | What Opus does | Success | vs Holo alone (95% CI) | Wins / losses | Gap closed | Opus $ per attempt |
|---|---|---|---|---|---|---|
| base | nothing (Holo alone) | 36.8% | — | — | — | $0 |
| verify | checks every "done" / "impossible" claim; a rejection goes back to Holo | 40.0% | +3.1 [−4.1, +10.2] | 9 / 7 | 0.05 | $0.012 |
| plan | writes one plan at step 0, then nothing | 66.4% | +29.5 [+17.5, +42.1] | 37 / 5 (p < 0.001) | 0.50 | $0.022 |
| stall | verify, plus advice when Holo looks stuck | 50.4% | +13.5 [+5.5, +22.7] | 17 / 4 (p = 0.007) | 0.23 | $0.029 |
| **plan_stall, 60 steps** | **one plan, plus advice when Holo looks stuck (`g4-dev60`)** | **77.5%** | **+40.7 [+27.5, +54.1]** | **49 / 6 (p < 0.001)** | **0.69** | **$0.035** |
| plan_stall_check, 60 steps | the same, plus Opus checks and finishes every "done" claim (`g4-dev60`) | 82.0% | +45.1 [+33.6, +56.7] | 50 / 2 (p < 0.001) | 0.76 | $0.087 |
| Opus alone | does the task itself (G3) | 96.2% | | | 1.00 | ~$0.16 |

The two 60-step rows had twice Holo alone's step budget; they're paired with it on the same seeds. All-in costs, with GPU and VMs, are in the `g4-dev60` block below.

- **How the numbers were computed:**
  - Holo's seed depends only on (task, repeat), so every arm sees the same Holo randomness.
  - Wins and losses are paired attempts, tested with an exact McNemar test.
  - The CI is a task-level paired bootstrap.
  - Gap closed = (arm − base) / (Opus − base).
- **Dev set composition:**
  - 27 "headroom" tasks (Holo failed both G2 runs, Opus solved them);
  - 20 tasks Holo failed once;
  - 10 tasks Holo always passes, to catch harm.
- **Regenerate the table:** `python scripts/g4_report.py g4 g4-dev60`.

**What we learned:**
- **Best value: plan + stall advice at 60 steps.**
  - **Success:** 77.5%, which is 81% of Opus alone's success.
  - **Cost per attempt:** about 7¢ all-in (Opus, GPU and VMs), vs about 17¢ for Opus alone.
  - **Cost per success:** about half of Opus alone's.
  - **Where it loses:** most remaining failures are on the tasks Holo can't do even with help. So the next lever is deciding per task, at the start, who should do it (see `g4-dev60`).
- **A single Opus plan does most of the work.** At 30 steps it closes half the gap, for about 2¢ per attempt and one screenshot sent to the cloud.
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

### Live: Opus checks every done claim (`g4-check60`, 21 gap tasks × 2, 60 steps)

Arm `plan_stall_check`: `plan_stall`, with every Holo "done" claim handed to the Opus takeover and no gate.
- **Opus's prompt:** another agent says it has finished. Check the result itself (for a file, open the saved file), finish anything missing, and end with `RESULT: ALREADY_COMPLETE` or `RESULT: FIXED`.
- **Steps:** a claim near the cap still gets at least 5 Opus steps, up to 4 past step 60; the most is 10.
- **Pairing:** by (task, repeat) with `g4-gap60` (no check) and `g4-gate60` (gate first).
- **Main metric, chosen before the run:** how many of Holo's "done" claims still fail after the check.

| On the 21 gap tasks × 2 | Mean score | Passes | Done claims that still failed | Opus $ per attempt |
|---|---|---|---|---|
| plan_stall (`g4-gap60`) | 52.4% | 20/42 | 13/30 | $0.049 |
| plan_stall_gate (`g4-gate60`) | 51.9% | 20/42 | 10/27 | $0.062 |
| **plan_stall_check (`g4-check60`)** | **56.9%** | **23/42** | **8/30** | **$0.110** |
| Opus alone (G3/G4) | 100% | — | — | ~$0.16 |

- **Fewer false finishes, but overall success isn't significant.**
  - Against `g4-gap60`: +7 points, 95% CI [−7, +24], 7 wins vs 4 losses, McNemar p = 0.55.
  - Against `g4-gate60`: +7 points, CI [−12, +26], p = 0.61.
- **What Opus did with the 30 claims** (3.8 steps on average, max 9; $2.32 in all, about 7.7¢ a claim):
  - **`FIXED`, 6 claims, 5 passed.** These are errors no screenshot shows, found by checking the file:
    - a crop of the wrong size (it checked the pixel dimensions);
    - a `settings.json` left as invalid JSON;
    - slides duplicated in the wrong order;
    - the slideshow loop setting never turned on;
    - blank sender names in an `.xlsx`, rebuilt from the mail folder.

    Two of these tasks had false claims that the screenshot gate confidently accepted in `g4-gate60`.
  - **`ALREADY_COMPLETE`, 22 claims, 16 passed.** The 6 misses were mostly checks Opus didn't follow through: "I didn't reopen the file to confirm", "couldn't confirm bold beyond how it looks", a locale-based decimal format the checker didn't accept.
  - **No tag, 2 claims:** one Opus correctly declared impossible (7882ed6e, scored 1), and one ran out of steps (986fc832 r2, claimed at step 59).
- **The extra Opus cost is the check itself:** plans and advice still cost about $0.055 per attempt, and the claims about the same again.
- **Success per dollar on these tasks still favours Opus alone:** 100% at about $0.16 of Opus per attempt, vs 57% at $0.11 plus Holo's GPU and VM time. But the gap set is exactly the tasks where Opus beats Holo. The test that matters for the project is the full dev set, where Holo already passes many tasks cheaply.
- **Cost:** Opus $4.61, GPU + AWS about $3.
- **An aborted first launch:**
  - A bug in the new arm skipped the plan and stall advice, so that run was really "Holo alone + check".
  - I stopped it after 10 attempts (about $3: $1.29 of Opus plus GPU and VMs) and fixed it, with a regression test.
  - Its partial results stay local as `g4-check60-noplan` and aren't used here.

**What we learned:**
- **Opus checking the finished work is the completion check that works.** It reads files and settings, so it finds the errors a screenshot judge can't.
- **Its "already complete" still misses about 1 in 4.** The prompt could require opening the saved output before answering, at the cost of a step or two.
- **Next (done, `g4-dev60` below):** the full G4 dev set (57 tasks × 2), against Opus alone.

### Live: the full dev set at 60 steps (`g4-dev60`, 57 tasks × 2, two arms)

`plan_stall` and `plan_stall_check` were interleaved in one queue: 57 tasks × 2 repeats each, 60 steps, `--seed-key g4`. That pairs them with each other and with G4's 30-step arms. 228 of 228 attempts were scored; none errored or voided.

**What each attempt costs, all in:**

| On the 57 dev tasks × 2 | Mean score | Opus | GPU | VMs | All-in per attempt | Per success | Minutes per attempt |
|---|---|---|---|---|---|---|---|
| Holo alone (30 steps, G4) | 36.8% | $0 | ~$0.033 (GPU + VMs) | | ~$0.033 | ~$0.09 | 7.0 |
| plan (30 steps, G4) | 66.4% | $0.022 | ~$0.033 (GPU + VMs) | | ~$0.055 | ~$0.08 | 6.3 |
| **plan_stall (60 steps)** | **77.5%** | **$0.035** | **$0.021** | **$0.015** | **$0.071** | **$0.091** | **7.7** |
| plan_stall_check (60 steps) | 82.0% | $0.087 | $0.021 | $0.015 | $0.123 | $0.150 | 8.2 |
| Opus alone (30 steps, G3, one run) | 96.2% | ~$0.16 | — | ~$0.006 | ~$0.17 | ~$0.17 | 3.7 |

- **How the costs were measured:**
  - **GPU:** the H100 ran from the first request to the watcher stopping it, 1.2 h × $3.95, split over 228 attempts.
  - **VMs:** the logged attempt times give 14.3 VM-hours on-demand at $0.166/h and 16.0 on spot at about $0.045/h. Disk and public IP add about $0.008 per VM-hour.
  - **Controller:** about $0.001 per attempt.
  - **Earlier runs:** G4's GPU + VM figure is the cost table's estimate, about $15 over 456 attempts.
  - **Estimates, not a bill:** they use list prices and logged times; the restricted AWS user can't read billing.
  - **Smaller runs cost more:** they keep the GPU less busy. The 42-attempt gap runs cost about 7¢ per attempt in GPU and VMs.

**Opus checking every claim, against no check (paired, 114 attempts):**
- **Success:**
  - Passes rose from 85 to 90, and mean score from 77.5% to 82.0%.
  - That's +4.4 points of passes, 95% CI [−2.6, +12.3], 11 wins vs 6 losses, McNemar p = 0.33. Not significant.
- **Done claims that still failed:** 12/90, down from 19/90.
- **Opus's verdicts on the 90 claims:**
  - `ALREADY_COMPLETE` 72, of which 63 passed;
  - `FIXED` 15, of which 12 passed;
  - no tag 3, all passed.
- **Cost of the check:** 3.3 Opus steps per claim, 6.6¢ per claim, $5.97 in all.
- **Tasks Holo always passes:** 0.95 with the check, 0.85 without. Opus alone scores 0.90 on these.

**Against G4's plan arm at 30 steps (paired):**
- plan_stall at 60 steps: 16 wins, 5 losses (p = 0.03).
- plan_stall_check: 19 wins, 3 losses (p < 0.001).
- This adds stall advice, 60 steps and the coordinate fix all at once.

**Where the failures are:**
- **With the check:** 24 failures in all. 18 are on the 27 headroom tasks, 5 on tasks Holo failed once, and 1 on a task Holo always passes.
  - By ending: 12 false "done" after the check, 11 at the step cap, 1 wrong `infeasible`.
- **Without the check:** 29 failures: 19 false "done" and 10 at the cap.
- **Impossible tasks:** both arms got all 14 attempts right.

**Run-to-run noise:**
- The 21 gap tasks were run again here, with the same Holo seeds. Opus's plans differ from run to run.
  - plan_stall: 52.4% in `g4-gap60`, 46.9% here.
  - The check arm: 56.9% in `g4-check60`, 61.1% here.
- Expect about ±5 points between reruns of 42 attempts.

**Is the check worth its cost?** Not at these prices.
- **The alternative:** route attempts at random, half to plan_stall and half to Opus alone. That costs the same 12¢ per attempt and should reach about 87%, against the check's 82%. This estimate is unpaired.
- **The marginal cost:** the check adds 5.2¢ per attempt for +4.5 points.
- **Better uses of Opus:** spend it on a whole task, or on a better plan.

**Where the remaining gain is: choosing who does each task.** Most failures sit on tasks that are hard for Holo even with help. So decide at the start whether Holo or Opus takes the task.

The bounds below use each task's own costs: logged Opus spend, GPU split by Holo steps, and VM time. The hard tasks cost Opus more: $0.236 per attempt on the oracle's 17 tasks, against its $0.164 average.

| Who does each task | Tasks to Opus | Success | Cost per attempt | Per success |
|---|---|---|---|---|
| Holo + plan + stall advice, every task | 0 | 77.5% | $0.071 | $0.091 |
| Opus on the 27 tasks Holo failed in both G2 runs (a ceiling: needs past runs of each task) | 27 | 90.0% | $0.128 | $0.142 |
| Opus wherever it beat plan_stall (oracle, a ceiling) | 17 | 98.8% | $0.110 | $0.111 |
| Opus alone, every task | 57 | 96.2% | $0.164 | $0.171 |

- **Both middle rows are ceilings, not routers you could deploy:**
  - the oracle picks tasks using the outcomes it's then scored on;
  - the headroom row needs two earlier Holo runs of each task.
- **What they show:** a router that spotted the hard tasks up front would get near-Opus success for about two-thirds of Opus alone's cost.
- **A cheap test:** at step 0, Opus's plan call, or a cheap model, predicts whether Holo will succeed. Score that offline against these logged outcomes. It needs no VMs, and Opus calls cost about 2¢ per task.

**Costs of this run:**
- **Opus:** $13.86 ($3.98 plan_stall, $9.88 check).
- **GPU:** about $4.80.
- **VMs:** about $3.30.
- **Controller:** about $0.20.
- **Total:** about $22, under the $25–35 estimate.

**Caveats:**
- **Opus alone isn't paired:** its figure is one G3 run at 30 steps, so it doesn't share the runs' seeds.
- **The dev set flatters the arms:** it was chosen to stress Holo (27 of 57 are headroom tasks), and the arms were tuned on it. G5, on held-out tasks, is still the number to report.
- **Opus's plans vary:** the gap-set reruns moved by about 5 points.

**Regenerate:** `python scripts/g4_report.py g4 g4-dev60` and `python scripts/gate_report.py g4-dev60:plan_stall_check g4-dev60:plan_stall`.

### Live: Opus takes over a stuck attempt (`g4-esc60`, 57 dev tasks × 2, 60 steps)

Arm `plan_stall_escalate`: `plan_stall` until the stall signal fires a second time by step 40. Then, instead of that advice, the Opus takeover gets the task for the rest of the budget (at most 30 steps).
- **What Opus is told:** the other agent seems stuck, and why; its plan; its last actions. Holo never resumes.
- **Done claims stand**, as in `plan_stall`.
- **The target:** attempts that run out of steps, which no done check reaches.
- **How the rule was chosen:** on `g4-dev60`'s `plan_stall` logs, it fires on 13 of 29 failures (8 of the 10 capped ones) and on 7 of 85 passes.
- **Pairing:** by (task, repeat) with `g4-dev60` (seed key `g4`), the same 57 × 2 design. Runner arguments are in AGENTS.md.
- **Coverage:** all 114 attempts scored, with no errors. Four repeat-2 attempts (347ef137, 57667013, adf5e2c3, d9b7c649) were voided by serving timeouts and cut off by the Opus cap; they were run afterwards in a separate 4-VM launch.

| On the 57 dev tasks × 2, paired | Passes | Mean score | Ran out of steps | Opus $ per attempt |
|---|---|---|---|---|
| plan_stall (`g4-dev60`) | 85/114 | 77.5% | 10 | $0.035 |
| plan_stall_check (`g4-dev60`) | 90/114 | 82.0% | 11 | $0.087 |
| **plan_stall_escalate (`g4-esc60`)** | **88/114** | **79.7%** | **7** | **$0.057** |

- **No significant difference from either arm:**
  - vs plan_stall: +2.2 points of mean score, 95% CI [−5.2, +9.3], 9 wins / 6 losses, McNemar p = 0.61;
  - vs plan_stall_check: −2.3 points, CI [−9.8, +5.0], 8 / 10, p = 0.82.
- **Repeat 1 alone looked better** (85.7% vs 80.4% for plan_stall). With repeat 2 added the gap shrank, as expected from run-to-run noise.
- **What the 18 handovers did** (8.0 Opus steps on average, $3.13 in all, about 17¢ each):
  - 13 of the 18 attempts passed.
  - 3 were rescues (04d9aeaf r1, 415ef462 r2, 6054afcb r2): plan_stall failed them, two at the step cap.
  - 1 was a loss: f918266a r1.
  - The other 14 ended as in plan_stall.
- **Fewer attempts run out of steps:** 7 vs 10, which is the arm's target.
- **Where the rest of the gain came from:** attempts that never escalated passed 75 of 96, against 74 for plan_stall.
- **Cost:**
  - Opus $6.53 in the scored rows, about 1.6× plan_stall's per attempt and 0.66× the check arm's.
  - Logged Opus spend over all launches, including voided attempts: $3.23 for repeat 1, $4.26 for repeat 2, and $0.21 for the last 4.
  - GPU + AWS about $7.

**What we learned:**
- **Handing stuck attempts to Opus does what it targets.** Capped attempts fell from 10 to 7, with 3 rescues against 1 loss.
- **The overall effect is small and not significant on 114 attempts.**
  - It sits between plan_stall and plan_stall_check on success.
  - On cost it sits between them too: about 2¢ more per attempt than plan_stall, about 3¢ less than the check.
- **The second stall trigger is a weak live predictor of failure:** 13 of the 18 attempts that tripped it passed.

**Serving incident (fixed before the scored run):**
- **What happened:** two launches stalled, with Holo requests waiting 400+ s and returning 408 while vLLM sat idle.
  - Yesterday's runs, with the same code and concurrency, had none.
  - The Modal function reserved no CPU, so vLLM's front end (request parsing, image decoding) got only its host's spare CPU.
- **The fix:** `modal_app/vllm_server.py` now reserves `cpu=8.0, memory=32768`.
  - A load test followed: 34 concurrent six-screenshot requests, 0 errors, about 25–32 s each.
  - The scored run then had 0 timeouts.
- **Unchanged:** the model, its revision and every vLLM argument, so outputs aren't affected.
- **What carried over:** 7 attempts finished before the second stall and are kept. The voided attempts were re-run.
- **Cost of the two stalled launches:** about $1.85 of Opus (plans for attempts that then timed out) and about $3.50 of GPU and VMs.

### Live: Holo votes over sampled replies (`g4-vote60`, 57 dev tasks × 2, two arms, cached plans)

Arm `plan_stall_vote`: `plan_stall` with a voting Holo.
- **Each step:** Holo samples 5 replies to the same prompt (one request with vLLM's `n`). It keeps the reply most others agree with (`harness/vote.py`): nearby clicks, the same text, keys or claim. Only the kept reply enters Holo's history.
- **Opus calls are plan_stall's.**
- **Offline pilot first** (`scripts/vote_pilot.py`, 193 logged steps, no Opus): the vote changes 35% of clicks that had no effect vs 15% of clicks that worked, and 21% of false "done" claims vs 2% of true ones.
- **Design:**
  - `plan_stall` and `plan_stall_vote` interleaved, 57 tasks × 2 repeats, seed key `g4`, 60 steps, 20 VMs.
  - Both arms and both repeats take the **same cached Opus plan** per task (`--plan-cache tasks/plans_g4-esc60_r1.json`, `g4-esc60` repeat 1's plan for every task), so plan sampling adds no noise between the arms.
  - Runner arguments are in AGENTS.md.

| On the 57 dev tasks × 2, same cached plans | Passes | Mean score | False "done" | Ran out of steps | Opus $ per attempt (advice only) | Minutes per attempt |
|---|---|---|---|---|---|---|
| plan_stall | 87/114 | 79.3% | 21 | 8 | $0.015 | 8.8 |
| **plan_stall_vote** | **92/114** | **83.9%** | **13** | **13** | **$0.013** | **8.7** |

- **Not significant, but consistent across repeats:**
  - both repeats: +4.6 points of mean score, 95% CI [−2.6, +11.6] (task bootstrap), 10 wins / 5 losses, McNemar p = 0.30;
  - repeat 1: +3.9 (44 → 46 passes); repeat 2: +5.3 (43 → 46).
- **The direction matches the pilot:**
  - false "done" endings fell from 21 to 13;
  - but more attempts ran out of steps (8 → 13), as expected if voting also holds back some true claims and repeats habits.
- **How much the vote acted:** on 2,589 steps it kept a sample other than the default on 11%, and found no majority on 8%.
- **Opus cost per attempt:** both arms cost about the same (1.3–1.5¢, advice only, since plans were cached). A deployment would add the plan call, about 2¢.
- **GPU:** voting ran 5 samples per step at about the same minutes per attempt, with 20 VMs instead of 34.
- **Reference, not paired on plans:** `g4-dev60`'s plan_stall with fresh plans had 85/114 (77.5%), in line with this run's control.
- **Serving:** 9 attempts were voided by brief 408 bursts and re-run; none were lost.
- **Cost:** Opus $3.26 over both repeats, GPU + AWS about $13, plus about $1 of GPU for the pilot.

**What we learned:**
- **Voting is the cheapest gain so far,** with no extra Opus. Over 114 paired attempts it is ahead in both repeats, though not significantly.
- **It trades false finishes for running out of steps.** Pairing it with something that handles stuck attempts (`plan_stall_escalate`) is the natural next combination.

### Comparison across branches: every approach with a full dev-set run (57 tasks × 2, 60 steps, seed key `g4`)

Collected 2026-11-28 from the committed `summary.jsonl` of every branch. Runs of 6–42 attempts are left out as too noisy to rank. Paired = the same (task, repeat) as `g4-dev60`'s plan_stall.

| Approach (branch, run) | Success (mean score) | Passes | vs plan_stall, paired (wins / losses) | Opus $ per attempt | All-in per attempt |
|---|---|---|---|---|---|
| Holo voting + plan + stall (`anirudh/holo-vote`, `g4-vote60`) | 83.9% | 92/114 | +6.4 (14 / 7) | $0.013 paid; ~$0.035 with a fresh plan | ~$0.09 |
| Check every claim + Holo checkpoint reports (`siddharth/checkpoint-routing`, `checkpoint-dev60-v1`) | 83.7% | 91/114 | +6.2 (15 / 9) | $0.077 | ~$0.15–0.16 |
| Plan + stall + check every claim (`done-gate-takeover`, `g4-dev60`) | 82.0% | 90/114 | +4.5 (11 / 6) | $0.087 | $0.12 |
| Plan + stall + escalate when stuck (`anirudh/stall-handoff`, `g4-esc60`) | 79.7% | 88/114 | +2.2 (9 / 6) | $0.057 | ~$0.09 |
| Checkpoints + evidence in stall advice (`siddharth/checkpoint-routing`, `checkpoint-dev60-v1`) | 79.3% | 86/114 | +1.8 (11 / 10) | $0.078 | ~$0.14–0.16 |
| **Plan + stall advice, the baseline** (`done-gate-takeover`, `g4-dev60`) | 77.5% | 85/114 | — | $0.035 | $0.07 |
| Holo probe (`siddharth/checkpoint-routing`, `probe-dev60-v1`) | 75.7% | 82/114 | −1.8 (12 / 15) | $0.053 | — |
| Opus alone (G3, one run) | 96.2% | — | — | ~$0.16 | ~$0.17 |

- **No difference here is statistically significant.** The top three are within about 2 points of each other, and identical arms move about ±5 points between runs.
- **Plans aren't the same across rows:**
  - the voting run used cached plans (its own same-plan control: 79.3%, so +4.6 points, p = 0.30);
  - the checkpoint run shared fresh plans between its two arms;
  - the rest drew a fresh plan per attempt.
- **For a held-out run on a limited budget:**
  - voting (best score, cheapest Opus) and check every claim (close behind, simpler than the checkpoint variant);
  - plus the plan_stall baseline as the control.
  - **Estimate for 100 G5 tasks × 1:** Opus about $3.50 + $8.70 + $3.50 ≈ $16, all-in about $28.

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
| Opus checks every done claim (`g4-check60`) | $4.61 | ~$3 |
| Aborted misconfigured launch (`g4-check60-noplan`) | $1.29 | ~$2 |
| Full dev set at 60 steps, two arms (`g4-dev60`) | $13.86 | ~$8.30 (GPU $4.80, VMs $3.30, controller $0.20) |
| Opus takes over a stuck attempt (`g4-esc60`, both repeats), plus two stalled launches | $7.70 logged + ~$1.85 | ~$8 + ~$3.50 |
| Holo votes over sampled replies (`g4-vote60`, two arms × 2 repeats), plus its offline pilot | $3.26 | ~$14 |

- **Per Holo attempt, GPU and VMs:**
  - about 3.5¢ when a run keeps the GPU busy: in `g4-dev60`, 2.1¢ GPU and 1.5¢ VMs;
  - about 7¢ in small runs (42 attempts).
  - This replaces an earlier, much higher estimate of $0.12–0.20.
- **Opus advisor calls:** about 1–3¢ each.
- **Unit prices:** a Modal H100 is $3.95/h; a t3.xlarge is $0.166/h on-demand and $0.03–0.055/h spot.

## Next steps (tentative)

1. **Choose who does each task, at the start.** In `g4-dev60`, most failures were on tasks that are hard for Holo even with help.
   - **The ceiling:** an oracle that sends those tasks to Opus reaches about 99% at about 11¢ per attempt, vs about 16¢ for Opus alone. That's a ceiling, not a router you could deploy.
   - **First test, offline (no VMs, about $1–2):** at step 0, have Opus's plan call, or a cheap model, predict whether Holo will succeed. Score it against the logged outcomes. Hold out tasks, so the router isn't scored on the outcomes it was tuned on.
   - **If it predicts well:** run it live on the dev set.
2. **Fix Holo's tools and prompts.** Three fixes are built, off by default and tested offline, but not yet run on VMs:
   - **`--modifiers`:** click and drag get a `hold` option for Ctrl/Shift/Alt, for multi-select.
     - Replaying two logged multi-select moments (`scripts/probe_hold.py`), Holo never held a key with the old tools: 0 of 8 samples.
     - With the option offered, it used it in 7 of 8 samples (Ctrl on row headers, Shift on a cell range).
     - On 11 ordinary click steps from tasks Holo always passes, it never added a held key (0 of 33 samples).
       The only other holds came at a step where the plan said to Shift+click a paragraph range (2 of 3).
   - **`--plan-style short`:** the plan prompt asks for the route with the fewest actions: shortcuts, typing a block of cells at once, the Name Box, a one-line terminal command.
   - **`--check-style reopen`:** before answering `ALREADY_COMPLETE`, Opus must inspect the saved result.
   - **Measuring them:** one paired run on the dev set: `plan_stall` with `--modifiers --plan-style short`, 57 × 2 at 60 steps, `--seed-key g4`, against `g4-dev60`'s `plan_stall`. Estimated $8–12.
   - **`--check-style reopen` can wait:** in `g4-dev60` the check arm was beaten on cost by a plain mix of plan_stall and Opus alone.

   When comparing edits that don't touch planning, hold the Opus plan fixed per task, so plan sampling doesn't add noise.
3. **G5:** Holo alone vs the best arm (currently `plan_stall`, 60 steps, or a task router if one is built) vs Opus alone, on the 100 held-out tasks.
4. **Not run yet:**
   - the random-escalation control for the stall arm;
   - an open-weight advisor (Kimi-K3.1-Pro via Sail) in place of Opus, which tests whether the help needs a closed model;
   - an `ask_advisor` tool, so Holo decides when to ask.
5. **A structured edit ledger.** For each harness change, record the root cause, the edit, the tasks it should fix and the tasks it actually fixed. Use it to pick targeted evaluations. This is a cheap, human-reviewed version of automated harness optimization; the full automated loop would cost about 10× our budget.

## Repository layout

```
harness/
  holo_agent.py    Holo-3.1-9B agent: tool schema (opt-in Ctrl/Shift `hold`), prompt, coordinate repair, router hooks
  opus_agent.py    Opus 5.5 alone, Anthropic computer-use tool (G3 upper bound)
  router.py        G4 arms: base, verify, plan, stall, random, plan_stall, plan_stall_gate (done gate + Opus takeover), plan_stall_check (Opus checks every claim),
                   plan_stall_escalate (Opus takes over a stuck attempt: 2nd stall trigger by step 40),
                   plan_stall_vote (Holo votes over 5 sampled replies per step); cached plans via --plan-cache
  vote.py          self-consistency voting over sampled Holo replies (and scripts/vote_pilot.py, its offline pilot)
  decider.py       the done gate: one Gemini Decision 1 call per done claim via OpenRouter (shared with the offline pilot)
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
  probe_hold.py    replay a logged attempt to a step and sample Holo with and without the `hold` option
  decider_offline.py   offline test of decision models (OpenRouter) as a router, on logged runs
  gate_report.py   takeover arms (gate / check) vs the same tasks without them, paired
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
