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

## Final result

3/4 full passes, same as the original voting baseline; Calc failed at60steps.
The three other tasks passed at4,8,15steps. Incremental API spend$0.10795
(four Opus repair calls on Calc). Including the reused plans' original$0.18640,
comparable API cost is$0.29435, or$0.09812 per success, versus baseline$0.06213.
This intervention did NOT improve accuracy and increased comparable API cost.
Do not promote it or expand this configuration. All four task slots ran in parallel.

Calc established Name Box focus before range typing, but created/misplaced pivot
output and later repeatedly switched sheets. One bounded repair episode atstep31
used4calls and handed back; it did not rescue the task.48of56 Holo reports were
missing. Further root-cause analysis must distinguish focus, destination and loop
handling; more generic prompt text alone is not justified by this result.

All4results saved. Project GPU verified stopped with0tasks; project workers absent;
controller shutdown issued immediately after final artifact retrieval. Independent
completion watcher and deadline were also active. No larger run started.
