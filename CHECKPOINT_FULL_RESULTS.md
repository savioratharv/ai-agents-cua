# Full checkpoint comparison — completed

All228/228 attempts finished normally on2026-11-27 at09:10:54EST. Each new
method ran the same57 G4 development tasks with repeats1and2, seedg4,60steps
and native late-takeover allowance. Zero infrastructure/evaluator errors,
voids, gave-ups or missing outcomes. Baselines were reused, never rerun.

## Summary on 57 development tasks

| Method | Success¹ | All-in per attempt² | Per success¹ ² | Minutes per attempt |
|---|---:|---:|---:|---:|
| Holo alone | 36.8% | ~$0.03 | ~$0.09 | 7.0 |
| Holo + Opus plan + stall advice | 77.5% | ~$0.07 | ~$0.09 | 7.7 |
| Holo + Opus plan + stall advice + check every claim | 82.0% | ~$0.12 | ~$0.15 | 8.2 |
| Holo + Opus plan + stall advice + escalate when stuck | 79.7% | ~$0.09 | ~$0.12 | 8.2 |
| Holo (voting) + Opus plan + stall advice³ | 83.9% | ~$0.09 | ~$0.10 | 8.7 |
| **Holo + Opus plan + stall advice + check every claim + assistive checkpoints** | **83.7%** | **~$0.15–0.16** | **~$0.18–0.19** | **10.7** |
| Holo + Opus plan + stall advice + check every claim + checkpoints + evidence in stall advice | 79.3% | ~$0.14–0.16 | ~$0.18–0.20 | 9.9 |
| Kimi alone³ | 73.7% | ~$0.32 | ~$0.43 | 5.4 |
| Opus alone | 96.2% | ~$0.17 | ~$0.17 | 3.7 |

¹ **Success means mean benchmark score, including partial credit**, matching the reference table. It is not the fraction of fully passed attempts. “Per success” here is all-in cost per attempt divided by mean score. The API-only table below uses full passes instead.

² All-in includes API, GPU and AWS. Historical rows retain their reported estimates and differing serving configurations/step budgets. For the two checkpoint rows, add half of the combined $13–16 estimated compute cost to each arm's fully attributed API cost, then divide by 114 attempts. This equal compute allocation is an approximation, not per-arm metered billing. Minutes are mean logged `total_s / 60`, not whole-run wall time. API-only results remain the appropriate comparison when Holo runs locally.

³ Voting and Kimi figures are transcribed from the supplied reference screenshot; their underlying run artifacts were not independently verified here. Do not infer a statistically significant ranking from these point estimates.

## API-only comparison (full passes)

| Method | Passed | API cost | API cost/success |
|---|---:|---:|---:|
| Opus plan + stall advice | 85/114 | $3.98012 | $0.04682 |
| Opus plan + stall advice + completion takeover | 90/114 | $9.88440 | $0.10983 |
| Opus plan + stall-triggered takeover | 88/114 | $6.52970 | $0.07420 |
| **Completion takeover + assistive checkpoints** | **91/114** | $10.20041 | $0.11209 |
| Completion takeover + checkpoints + evidence in stall advice | 86/114 | $10.02075 | $0.11652 |

API comparison attributes the entire original plan cost to each method, even
though both shared the same freshly generated plan for a task/repeat. Actual
combined experiment API spend was$17.66892 across874paid calls. Failures are
included. GPU and AWS costs are excluded from method API economics.
The historical stall-escalation row includes its114scored attempts; its separate
historical unscored/void spend is not included in that row. All new attempts scored.

## Interpretation

Assistive checkpoints have the highest observed full-pass count among these
rows, but only one additional pass over the original completion-check method,
with3.2%higher API spend and2.1%higher API cost per success. The six-task pilot's
cost reduction did not generalize. This does NOT establish better accuracy at
lower cost, nor statistical superiority. Against the stall-triggered takeover method,
three additional passes cost56.2%more API.

Matched assistive-checkpoint versus completion-check baseline:9wins,8losses,
+0.88percentage points; task-cluster bootstrap95%CI[-6.14,+7.02]points.
Evidence-in-advice versus completion-check baseline:9wins,13losses,
-3.51points;95%CI[-11.40,+4.39]. Bootstrap10,000samples, seed261127, preserves
both repeats within each sampled task. Baselines are historical; serving times
and plans differ. This is selected G4 development data, not held-out G5 evidence.

Evidence enrichment activated45times across66stall-advice calls. It was active
in this full run, unlike the first pilot. Checkpoints alone used87advice calls
and298takeover calls ($5.93024takeover API); evidence variant used66advice calls
and309takeover calls ($6.11631takeover API). Fewer advice calls did not translate
into better accuracy or lower cost per success. These are descriptive counts,
not causal proof that any single mechanism caused a failure.

## Compute and cleanup

Wall runtime:04:09:59–09:10:54EST, about5h1m. OneL40S, eight t3.medium worker
slots and the existing controller.254successful minute-spaced GPU samples:
mean89.5%,median100%,89.0%of samples at100%. Early samples were unavailable
until a CLI separator fix; snapshots are not a time-integrated utilization meter.

GPU/Modal estimate about$10–11; AWS allowance about$3–5, neither reconciled to
per-run billing. Estimated experiment total about$31–34 including actual API,
below$40reservation. These are estimates, not provider invoices; retained storage
can incur charges after compute stops.

Modal reports GPU stopped09:11:09EST,15seconds after runner completion,zero
containers. The completion watcher nevertheless failed GPU-stop verification
and therefore did not execute its immediate controller shutdown. At the final
check, independently verified GPU stopped andzero pending/running/stopping
project workers; sent controller shutdown. AWS console independently confirms
controller i-05fdf1af10644a93a Stopped. No new experiment started.

## Artifacts

- Frozen settings and operational deadline adjustment:CHECKPOINT_FULL_PROTOCOL.md
- Reproducible aggregate and paired statistics:CHECKPOINT_FULL_RESULTS.json
- All228per-attempt rows:results/checkpoint-dev60-v1/summary.jsonl
- Recompute with `.venv/bin/python scripts/checkpoint_full_report.py` while local
  per-attempt result artifacts are present. Baselines sourced from repository
  g4-dev60 plus origin/anirudh/stall-handoff:g4-esc60.

Next research decision should use matched failure traces; do not rerun or expand
unchanged evidence injection on the claim that it is a new best method.
