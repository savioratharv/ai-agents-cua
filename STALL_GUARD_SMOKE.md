# Stall detection comparison

User requested fixing false stalls before comparing with the best method.
Run `stall-guard6-v1`: same six tasks in `tasks/vote_paired6.json`, three arms,
18attempts, repeat1, seedg4, queue-seed261127, max60steps, five-way voting.

- `vote_stall_control`: original voting baseline stall triggers and original
  short advice, unchanged planning and voting. Shared-plan adaptation only.
- `vote_recovery`: prior on-demand recovery with its original detector.
- `vote_recovery_guard`: same on-demand recovery, corrected stall detector.

All three share the same full fresh initial Opus plan per task. Attribute its
cost once to each standalone method; physical spend counts generation once.
No caching arm: the previous smoke showed a write but no read benefit.
No speculative branches, takeover, checkpoint schema or extra model calls.

Corrected detector compares480x270grayscale images in24x27pixel tiles, using
intensity difference>16 and at least1%changed pixels in any tile as progress.
Unlike a whole-screen fraction, this can notice small field edits. Require at
least3quiet observations plus either three identical actions or a repeated
two-action cycle. A distinct focus/select/type/commit sequence alone does not
trigger early recovery. Eight quiet observations remain an escape hatch for
real stalls with varied actions or indefinite waiting. All signals are heuristics,
not semantic proof of success or failure. Moving cursors/animations can still
mask stalls; excessive sensitivity and missed stalls must be inspected.

Regression tests cover small-field changes, normal editing sequences, repeated
failed actions, cycles, long-stall fallback and reset on progress. Baseline
request/action/advice parity is checked. An import-order issue in shared Opus
spend accounting was also fixed by explicitly binding the reference router's
counter to the run-wide counter. No pinned vendored source was edited.
Twelve focused tests pass. Replay previous VLC screenshots remotely before
launch where available, without model calls or evaluator contents.

Comparator choice: voting is the highest reported full-dev hybrid mean score
(83.9%, screenshot-derived); assistive completion takeover has the highest
locally verified hybrid full-pass count91/114but substantially higher API cost.
This smoke compares the exact voting policy and the current cheap candidate,
not an assertion that six tasks establish a new overall best.

Estimated additional total$4–7. API stop threshold$1.50plus in-flight margin.
One existing controller, six concurrent t3.medium workers, one L40S(maxseq8).
45minute GPU/worker deadline,55minute controller deadline; completion watcher
and compact evidence sync. Early stop on two agent/eval errors. Record success,
API/success, advice calls, false and missed stalls, and GPU/AWS separately.
No larger run is authorized by this protocol.

Current status: implementation committed;189offline tests passed,2known local
OSWorld integration prerequisites excluded. Paid comparison NOT launched:
Chrome switched away from AWS and then computer-control state retrieval timed
out. Existing controller/GPU were not restarted. Remote screenshot replay also
awaits controller access. Resume this exact protocol, not another variant, when
AWS browser control is available.
