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

## v1 early stop and v2 correction

Stopped v1 at ~19:24 EST before scoring: the first two generated contracts
contained six predicates, five unobservable. The remaining predicate only checked
for some underlined text. This is insufficient mechanism coverage; no accuracy
claim is possible. Saved compact traces; AWS API verified zero active workers and
Modal confirmed app ap-KlEuD4KzpPqM4lmad1dODO stopped, zero tasks. GPU deployment
window 333 seconds (~$0.18 GPU-only). Two plans recorded $0.07012; reconcile any
additional interrupted calls from traces. This startup counts against the SAME
$6 round reservation, not a fresh budget. No expansion in task count.

The main problem is schema grounding: filenames alone do not tell the planner
which document parts and object counts exist. v2 supplies both arms with bounded
read-only ZIP part inventory and selected structural counts in the SAME planning
call. Adds OOXML namespace aliases and wildcard part matching, so absent chart
parts are a count of zero rather than an invented filename/unsupported check.
A missing literal part or unsupported inherited attribute remains UNKNOWN.
Nine focused tests pass, including two-chart structure across separate XLSX parts.

v2 uses new run `contract-pilot-v2` and separate cache `contract-v2`; no v1 traces
or scores are overwritten. Same four tasks, two arms, step/repair/API limits.
This changes the shared plan context, not only treatment, and therefore v1/v2
are NOT an isolated performance comparison. Primary comparison remains the two
v2 arms. Controller's original absolute shutdown backstop remains in force.

### v2 partial mechanism finding (not final performance)

Both colour/underline attempts (986fc832) scored 0. Treatment's C1 found one
explicit underlined run and C2 found one slide; both MET. C3 (selective underline)
and C4 (exact palette colour) stayed UNKNOWN. No correction or paid repair was
triggered by these checks. This is a coverage failure: structural evidence did
not establish the requested formatting. The slide-count check was not sufficient
evidence for its quoted 'all text' requirement. Do not count this as a successful
completion verification. The two arms' different step counts also illustrate
sampling variation despite a shared plan. Other tasks remain pending.

## Completed

Final v2: 8/8 scored, evidence 2/4 vs control 1/4, zero document-triggered
interventions. No demonstrated mechanism benefit; no expansion. All compute
stopped and independently verified. See CONTRACT_PILOT_RESULTS.md. v2 cleanup
deadline was shortened to 35 minutes with a 40-minute worker TTL; original
controller backstop stayed armed. Both iterations fit the same $6 reservation.
