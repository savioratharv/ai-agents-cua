# Fixed stall-guard validation: 16 tasks

Run `stall-validation16-v1`, November 27, 2026, 19:49:33–20:25:46 EST.
Frozen method: full Opus plan + five-way Holo voting + local visual/action stall
signal + contextual on-demand Opus advice. No action takeover in this arm.
16 distinct development tasks, one repeat, g4 seed, 60-step limit, eight
parallel t3.medium slots, one L40S (max sequences 8). See STALL_VALIDATION16.md.

| Metric | Result |
|---|---:|
| Full passes | 10/16 (62.5%) |
| Mean evaluator score including partial credit | 68.73% |
| API cost including all plans and failures | $0.41088 |
| API cost per full success | $0.04109 |
| API cost per attempt | $0.02568 |
| Planning cost: 16 calls | $0.38792 |
| Recovery advice: 1 call | $0.02296 |
| Steps | 462 |
| Step-limit endings | 3 |
| Execution/evaluator errors or voids | 0 |

One task scored 0.99624, which is partial credit, not a full pass. This was a
standalone validation, not a matched comparison to the reported larger voting
run. Its exact plans and raw voting results remain unavailable. The six-task
pilot's 6/6 did not generalize to this subset; do not promote this as a new best.

## Failure evidence

- Calc `7a4e4bc8`: 16 steps, DONE, score 0. Holo claimed reordered columns
  were correct while its final reasoning still noted a conflicting Sales header.
  This is completion verification failure, not a quiet-screen stall.
- Multi-app `47f7c0ce`: 15 steps, DONE, score 0.99624 after extracting a video
  frame and applying it as a slide background. Exact residual checker mismatch
  is not established from compact action logs; do not call it a full pass.
- Calc `6054afcb`: 60-step cap, score 0. Repeated opening/closing of the color
  palette and attempted white selection. Screen transitions prevented escalation.
- Multi-app `d9b7c649`: 60-step cap, score 0. Late trajectory clears the sheet
  and starts re-entering headers. Visible activity is not durable progress.
- Impress `986fc832`: 49 steps, DONE, score 0. Claims correct underline/color
  formatting without satisfying the checker. Exact artifact defect needs inspection.
- VLC `efcf0d81`: 60-step cap, score 0. Repeated snapshot/file-search attempts;
  final reasoning acknowledges no snapshot files found but retries the same route.

None of these six non-full-pass attempts received recovery advice. The sole
advice call was on Calc `04d9aeaf` at step 22: Opus corrected the mistaken belief
that headers were merged, told Holo to check D1 through the formula bar, and
rejoin plan step 3. That task passed at step 41, but without a matched control
we cannot establish that advice caused the pass.

The detector is too dependent on an unchanged screen. It misses cycles across
changing UI states and cannot catch confidently incorrect completion. A next
candidate should preserve planning/voting, detect repeated subgoal/action-state
cycles despite screen changes, and require concrete task evidence before DONE.
These are hypotheses for offline replay first, not validated improvements.

## Infrastructure and cleanup

GPU utilization averaged 88.24% over 34 nonempty samples (sample average,
not token efficiency or a billing-weighted metric). Wall time was 36m13s.
GPU and AWS billing are separate from API costs and have not been reconciled;
the $3–6 prelaunch total was an estimate, not measured spend.

Modal independently reports the project GPU stopped at 20:26:08 EST, 22 seconds
after completion, with zero tasks. AWS console showed all 16 run workers
terminated. The controller-side watcher exited on a failed GPU-stop verification
and did not reach its normal shutdown step. Final compact evidence is saved;
a direct controller shutdown was issued after verifying GPU and workers.
A refreshed AWS console independently confirmed the controller Stopped. Unrelated apps were left untouched.
