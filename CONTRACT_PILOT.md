# Saved-document contract pilot v1

Authorized by user 2026-11-25: small test, analyze and improve before expansion;
existing authorization covers spending within lifetime budgets and GitHub updates.
Reserve $6: API $2.50, Modal $2.50, AWS $1. Expected $2–4; usage estimates are
not invoices. Prior $15 API/$8 Modal/$3 AWS confirmation less the interrupted larger run
(API at least $5.79432, GPU ~$2.95) and the 24-attempt pilot (API $1.55962,
GPU ~$2.00, AWS estimated $0.40–$0.70) leaves estimated room for this allocation; other account spend
cannot be read with restricted billing credentials. No duplicate controller.

Eight attempts: four tasks from tasks/contract_pilot.json, repeat 1, two arms,
60 steps, seed g4, at most six paid repair calls per attempt. API reactive stop
$1.50, leaving $1 for concurrent calls; 45-minute independent run stop, 55-minute
controller backstop, 45-minute worker TTL, 4 workers, one L40S. Stop after two
agent/evaluator errors or invalid repairs. Fetch compact evidence; stop GPU and
workers immediately at completion, then controller. No automatic larger run.

## Isolated comparison

- contract_control: existing Probe execution/repair with a fresh Opus contract plan.
- contract_evidence: exactly that plan plus bounded saved-document predicates at
  DONE, allowing one local correction and then existing bounded repair for a
  repeated contradiction. At most two blocked completion claims; final claim is
  scored even if the contract remains unsatisfied. UNKNOWN never triggers repair.

Both arms share one generated plan and the same initial read-only file inventory.
Each planner predicate quotes the task, names a file/ZIP XML part/selector, and
checks node count, text inclusion or direct attribute equality. Unsupported
requirements are explicitly unobservable. Model-generated code is never run;
selectors use a restricted standard-library parser and bounded document reads.
No task evaluator, expected benchmark answer, or scorer feedback reaches agents.

This initial mechanism test covers completion evidence, NOT all intermediate
checkpoints, independently verified repair handback, or a complete verifier.
Checks can be incorrectly specified by Opus; count matches prove only a necessary
property, and missing attributes/inheritance are UNKNOWN. Saved files can lag
unsaved edits. These limitations must be reported alongside outcome scores.
Both arms get additional observation access versus screenshot-only historical
runs; compare the new arms primarily, and use old Probe results descriptively.

## Analysis / advance rule

Record passes, full API costs including the shared plan allocated to each arm,
actual calls billed once, supported/unknown predicates, contradictions, blocked
claims, repair calls, task errors and infrastructure separately. Inspect generated
contracts before interpreting any success as useful detection. More successes
at comparable API cost, or equal successes at lower cost, is a promising pilot
only; four tasks cannot demonstrate superiority. If checks are mostly unsupported
or wrong, stop and fix that failure before buying more benchmark attempts.

Offline validation: local suite initially 65 passed, 2 failed because local
OSWorld task configs are absent; rerun full suite on the existing controller
where OSWorld source is already installed. Eight focused predicate/routing tests
pass, including missing-data UNKNOWN, path limits, real reference nodes versus
plain text, persistent contradiction and bounded correction behavior.

## Launch

2026-11-25 ~19:18 EST: existing controller independently observed Stopped before
restart; same instance reused. AWS API found zero active project workers; Modal
had no active experiment deployment. Controller tests: 69 passed. Watcher was
verified User=ubuntu, ActiveState=active before one L40S deployment. Runner:

```
AWS_INSTANCE_TYPE=t3.medium DEFAULT_TTL_MINUTES=45
--agent router --run contract-pilot-v1 --tasks tasks/contract_pilot.json
--arms contract_control contract_evidence --shared-checkpoint-plan --seed-key g4
--repeats 1 --max-steps 60 --budget-usd 1.5 --ondemand 4 --spot 0
--stagger 3 --max-consecutive-voids 2 --stop-grace 30
```

No results yet. Offline tests are plumbing evidence, not performance evidence.
