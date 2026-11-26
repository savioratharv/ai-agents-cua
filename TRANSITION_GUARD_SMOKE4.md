# Corrected transition guard: four-task pilot

Status: launched as transition-guard-v2 on Nov 26 at approximately 16:56 UTC.
User approved up to $3 total. Existing controller reused; remote 117 tests passed.
Preflight found no pending/running project-tagged workers and the Holo GPU app
stopped. Completion watcher and 20-minute deadline verified active; 35-minute
controller backstop armed. Local compact evidence watcher is also running.
No task results yet.

Tasks: tasks/transition_guard_smoke4.json contains the four tasks that started in
the interrupted pilot (Chrome, Calc, multi-app chapter download, terminal settings).
Use the existing same-task plan_stall and Holo Probe results. One repeat, seed g4,
60 steps; arm transition_guard at code 230bda2. No policy changes mid-run.

Launch configuration: four t3.medium workers, one existing t3.medium controller, one
L40S deployment with max_seqs=8. API reactive threshold $0.50, 20-minute deadline,
worker TTL25, controller shutdown backstop35, independent completion watcher with
180-second evidence-fetch window. Reserve the remainder of the $3 for in-flight
API requests and infrastructure. These are operational controls, not a provider
invoice cap. Stop early on repeated protocol loops, two agent/evaluator errors,
or invalid repairs. Preserve interrupted costs separately; report GPU separately.

Before launch: sync the corrected router and all cleanup helpers, run controller
checks, verify no existing project workers/GPU, arm the deadline, then launch and
start the independent watcher. Retrieve compact artifacts before shutdown.
