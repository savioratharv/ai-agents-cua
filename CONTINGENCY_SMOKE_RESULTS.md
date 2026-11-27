# Conditional recovery plan smoke results

Run `contingency-vote6-v1`, 2026-11-27. All 12 attempts completed without
infrastructure errors, parse failures or step-cap failures. Six paired tasks,
one repeat, same five-sample voting baseline. Only the initial planning prompt
changed: retain the primary plan and add at most two conditional recovery branches.
See [protocol](CONTINGENCY_SMOKE.md) and [raw summaries](results/contingency-vote6-v1/summary.jsonl).

| Method | Passed | API total | API per success | Mean minutes per attempt | Stall advice calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opus plan + Holo voting + stall advice | 5/6 | $0.10465 | $0.02093 | 5.76 | 0 |
| Same + conditional recovery branches | 6/6 | $0.20716 | $0.03453 | 5.90 | 3 |

API cost is token-accounted, excluding GPU/AWS. Combined API cost $0.31181.
Treatment planning cost $0.15667 and advice cost $0.05049; control planning
cost $0.10465. Thus API cost per success increased about 65%, despite one extra
pass. This is not yet a lower-cost improvement. Both arms correctly rejected two
infeasible tasks (GIMP and VS Code), which the benchmark scores as successes.

| Task | Control score | Recovery score | Control steps | Recovery steps |
| --- | ---: | ---: | ---: | ---: |
| Chrome 2ae9ba84 | 1 | 1 | 10 | 10 |
| Calc 4de54231 | 1 | 1 | 27 | 17 |
| VS Code 7c4cc09e | 1 | 1 | 8 | 8 |
| Impress 841b50aa | 0 | 1 | 16 | 17 |
| GIMP 8ea73f6f | 1 | 1 | 1 | 1 |
| VLC 9195653c | 1 | 1 | 21 | 31 |

## What the traces show

The single paired win was Impress. The control accepted hex `55308d` as purple;
the treatment noticed the mismatch and selected the named Purple swatch,
RGB 128/0/128 (`800080`), before saving. This supports testing precise observable
acceptance evidence in the plan. It does not establish that recovery branches
caused the win: the primary plans were independently generated and Holo sampling
can vary. No explicit fallback use was found for this extra pass.

VLC step 26 explicitly cites the recovery branch when searching for `max-volume`.
This confirms a fallback was used, but both arms passed VLC. Treatment required
two paid stall-advice calls and ten additional steps there. Chrome added another
advice call without changing success. Calc took ten fewer steps, also without
changing success. Total Holo steps were 83 versus 84.

All 15 Opus calls ended with `end_turn`, not an output-token limit. Router event
logs retain only 1,500 characters of plan replies; that logging truncation must
not be mistaken for the model truncating its delivered plan.

## Compute and cleanup

The runner lasted approximately 18 minutes (19:50:25–20:08:35 UTC). One L40S,
six concurrent worker slots. Fifteen nonempty GPU samples averaged 81.6%
utilization; this is sampled utilization, not a continuous measurement or proof
of optimal scheduling. GPU and AWS charges are separate from the table and
remain unreconciled against provider billing; the launch estimate was $3–6 for
the complete smoke, not a measured invoice.

Modal confirmed the project GPU stopped at 20:08:50 UTC with zero tasks.
AWS console subsequently confirmed the controller stopped and smoke workers
terminated. The completion watcher had a cleanup-verification error despite
Modal having stopped; independent checks verified shutdown. No further run
was launched.

## Interpretation and next candidate

One win and zero losses across six development tasks is promising but too small
for a superiority claim. Keep the full primary plan and five-way voting. The
next isolated candidate should add concise acceptance evidence at ambiguous
steps (exact label/value and save persistence), without unconditional alternative
routes or extra completion checks. Preserve existing stall advice and only ask
for clarification after observable non-progress. Test this separately before
combining changes or expanding the benchmark. No new experiment is included in
these results.
