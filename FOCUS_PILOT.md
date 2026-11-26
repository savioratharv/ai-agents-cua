# Focus-check pilot — 2026-11-26

Hypothesis: unanimous candidates can share a stale input-focus assumption.
A general focus-and-observed-effect instruction may prevent wrong-target edits
without extra Holo/Opus inference calls, schema holds, or automatic escalation.

Arm simple_probe_focus keeps the original five-sample voter, detailed Opus plan,
ordinary progress/ad hoc checks, bounded repair and full-history handback. The
only intervention is a generic Holo system instruction: establish current input
focus before typing, use an ordinary action if uncertain, and check actual
visible effects while preserving unrelated content. No task-specific coordinates,
reference values or evaluator fields are added. This is a prompting intervention,
not deterministic focus verification; it may fail or add redundant actions.

Four tasks: tasks/transition_guard_smoke4.json; repeat1,seedg4,max60steps.
Reuse all four exact Opus plans from simple-vote-smoke4 via shared plan cache.
Reuse its baseline outcomes; no control rerun. Plans are extracted solely from
logged Opus plan events, with original cost retained. The failed Calc task was
used to design the intervention: results are development evidence, not held-out.
The other three tasks check regressions. Sampling and external state still vary.

Command:
```
python -m harness.runner --agent router --arms simple_probe_focus \
 --run focus-vote-smoke4 --tasks tasks/transition_guard_smoke4.json \
 --shared-checkpoint-plan --seed-key g4 --repeats 1 --max-steps 60 \
 --ondemand 4 --spot 0 --budget-usd 0.50 --max-consecutive-voids 2 --stop-grace 20
```

Allocation up to$3 total,1L40S,maxsequences8,4t3.medium worker slots,existing
controller. Reactive API threshold$0.50 plus in-flight margin; exact cached plans
avoid new planning calls. Report both incremental spend and original-plan cost
for comparable method economics. WorkerTTL25min,independent20mincleanup,
controller35minbackstop,completionwatcher stopsGPU/workers and shuts controller
after180s retrieval window. No duplicate project workers found before launch.
166 local tests passed,2 excluded for absent local OSWorld config.

Keep only if Calc is repaired without regressions, excessive steps or repairs;
otherwise discard or diagnose. Even4/4 would not prove superiority to teammates.
No larger evaluation is automatically justified by this selected four-task pilot.

## Progress check (2026-11-26 23:17 UTC)

All four attempts launched on separate slots. Terminal, multi-app and Chrome
passed in4,8,15steps with zero incremental Opus calls. Calc reached58steps
with repeated sheet switching; the prompt-only focus intervention is not yet
a success. Existing60stepcap and20mincleanup remain unchanged.
