# Contract pilot — final small-test result

Completed November 25, 2026, 19:53 EST. Eight of eight v2 attempts scored;
zero agent/evaluator errors, zero voids. Four outcome-selected development tasks,
one repeat per arm, 60 steps. Both arms share the exact same fresh contract plan
and use Probe's existing execution/repair policy. Only treatment reads saved-file
predicates at DONE. See [protocol and early-stop history](CONTRACT_PILOT.md).

| Method | Full passes | Standalone API | API / success |
|---|---:|---:|---:|
| Shared-contract Probe control | 1/4 | $0.16892 | $0.16892 |
| Shared-contract Probe + saved-file checks | 2/4 | $0.16892 | $0.08446 |
| Historical original Probe, matching four tasks | 2/4 | $0.53721 | $0.26861 |

**Do not interpret the 2-versus-1 result as an improvement caused by verification.**
The treatment made three document checks but found **zero NOT_MET predicates**,
blocked zero completion claims and triggered zero repairs. Neither arm made any
Opus repair call. Until each DONE claim the policies were identical; the checks
then allowed the claims unchanged. The extra Writer pass therefore cannot be
credited to evidence feedback; execution/sampling variation remains. One paired
win and zero losses gives exact McNemar p=1.0. A 10,000-resample paired
task bootstrap (seed 20261125) gives a 95% percentile interval of 0 to +75
percentage points around the +25-point difference. Historical Opus passed these
four tasks; the nominal fraction of the control-to-Opus gap closed is 1/3,
but this is descriptive and cannot be attributed to the inert checks. Four tasks cannot establish a
performance or cost advantage. No larger run was launched.

The historical comparison also changes planning prompts and observation access,
not just routing. Both old and new treatment pass two tasks, but they pass
*different* tasks. Lower observed cost is descriptive; it does not establish
that the new contract method safely removes expensive repairs.

## Outcomes and mechanism audit

| Task | Control | Evidence | What happened |
|---|---:|---:|---|
| 347ef137 — two charts | 0 | 0 | Both hit 60-step cap without DONE; file checks never ran. |
| 986fc832 — selective underline / exact colour | 0 | 0 | Some underlined text and one slide were MET; critical formatting remained UNKNOWN. |
| 9ec204e4 — duplicate slides | 1 | 1 | Evidence confirmed 26 slides; order remained UNKNOWN. No correction. |
| adf5e2c3 — citation and cross-reference | 0 | 1 | Citation text, DOI, field count and bookmark count MET; correct location remained UNKNOWN. No correction. |

The chart trace shows a concrete execution bottleneck: non-contiguous range
selection. At treatment step 47 Holo recognizes that A3:I14 would create several
series instead of just totals, but continues. Checking only at DONE misses this
problem entirely. Chart count/type are not sufficient to verify series ranges.

The formatting checks demonstrate another limitation: a passing partial property
can coexist with a failed task. A slide-count check was associated with an
'all text' requirement but did not verify its formatting. Planner-generated
predicates need semantic review; a literal task quote alone is not validation.

For Writer, the successful trajectory independently searches for the marker,
observes it removed, inspects the citation location, and saves before DONE.
The control also claims success but scores zero. A read-only audit of the live
treatment document found the DOI, no marker, a real REF field and its bookmark;
this audit was not supplied to either agent. We have not independently established
the exact defect in the failed control's final document. Do not infer that its
failure was a missing REF field merely from the treatment's success.

Across all generated v2 contracts: 15 predicates, ten executable and five
explicitly unobservable. Seven executable predicates were reached at DONE:
all seven MET; four UNKNOWN results were also recorded. The three executable
chart predicates were never reached. Thus there is no live detection/recovery
event to evaluate.

## Learning across the two iterations

v1 stopped early, before scores, because five of its first six predicates were
unobservable. It supplied only filenames. v2 added a bounded ZIP-part inventory,
selected structural counts, OOXML namespaces and wildcard XML parts in the same
planning call. That improved executable coverage and made document reads work,
but did not establish useful error detection or recovery. These are genuine
engineering findings, not a successful benchmark result for the routing idea.

A post-run **offline counterexample audit was executed with no paid calls**.
The actual generated chart predicates returned MET for both the intended series
ranges and deliberately incorrect Z99:Z100 ranges. The Writer predicates returned
MET both for a matching REF bookmark and a REF pointing to a missing bookmark.
See [audit output](autoresearch/experiment-261125-contract/counterexamples.json)
and `scripts/audit_contract_counterexamples.py`. These are synthetic detector
counterexamples, not new benchmark scores. They confirm that the current
predicates cannot distinguish important semantic errors.

The next low-cost gate should extend these **offline semantic counterexamples before more
VM runs**: two charts with incorrect series, a REF field pointing to the wrong
citation, correct slide count with wrong order, and formatting inherited through
styles. Prefer typed property checks that expose those distinctions over arbitrary
model-written XPath. Then check relevant properties at a stable intermediate
milestone (after saving a subgoal), not only at DONE. Reuse the same checks for
repair termination. Retain the plan/Holo/exceptional-Opus philosophy; do not add
an always-on paid judge. These changes are proposals, not tested successes.

## Cost, validation and cleanup

- v1 recorded API: $0.07012 (two plans). v2: $0.16892 (four plans).
  **Total actual logged API across both iterations: $0.23904, six calls.**
  Standalone comparison charges each v2 arm the full shared plan; physical spend
  counts it only once. No repair calls were made.
- **GPU-only estimate: $1.06503** at the previously used L40S rate of
  $0.000542/second: 333 seconds v1 + 1,632 seconds v2. Deployment windows include
  startup and are a proxy, not provider-metered allocation. Modal CPU/RAM/storage
  are additional and unreconciled. No utilization percentage is claimed.
- **AWS estimated $0.20–$0.50**, including controller, workers and overhead allowance;
  not invoice verified. Total round roughly $2 with overhead, below the $6
  reservation. This does not reconcile lifetime provider bills; retained EBS and
  caches can still incur storage charges.
- Both experiment Modal apps confirmed stopped with zero tasks. AWS API confirmed
  zero active project workers. All compact results fetched before controller
  shutdown. AWS console independently confirmed controller **Stopped** afterward.
- Full controller suite: **70 passed** before v2. Nine focused tests cover real
  nodes versus plain text, unknown data, path restrictions, bounded corrections,
  and chart predicates across ZIP parts.
- Local disk briefly filled during collection. Removed 80 older local screenshot
  copies (111.1 MiB) only after their SHA-256 hashes matched controller originals.
  Remote originals and all result records retained; compact syncing recovered.

Executed v2 code: 220c1aa. Final scores: [summary.jsonl](results/contract-pilot-v2/summary.jsonl).
Raw trajectories/contracts remain local and on the stopped controller. The stopped
v1 is an interrupted mechanism test, not four failed benchmark scores. G5 untouched.
