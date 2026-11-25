# routing-inspect-v1 — INCOMPLETE snapshot

| Arm | Scored | Successes | Incomplete | Known standalone API $ | Physical API $ lower bound |
|---|---:|---:|---:|---:|---:|
| holo_guarded | 3/8 | 1 | 5 | 0.33704 | 0.48956 |
| holo_probe | 2/8 | 2 | 6 | 0.16999 | 0.08338 |
| holo_inspect | 3/8 | 1 | 5 | 0.12512 | 0.21993 |

Run physical API lower bound: $0.79287, including $0.00000 in paid cached plans not yet attributed to an arm.

Historical plan_stall repeat 1: 4/8 successes; $0.50241 API.

```json
{
  "statuses": {
    "holo_guarded": {
      "incomplete": 5,
      "done": 3
    },
    "holo_probe": {
      "incomplete": 6,
      "done": 2
    },
    "holo_inspect": {
      "incomplete": 5,
      "done": 3
    }
  },
  "void_events": 0,
  "warnings": []
}
```

- Outcome-informed eight-task development diagnostic; not held out or representative.
- Incomplete means missing final result records, not zero task scores. Errors remain separate from scored failures.
- Shared plans are charged to each standalone arm; physical cost counts recorded calls once, never sums trajectory and stats copies.
- Paid cached plans are included in the run total even before the first trajectory; unattributed cache spend is not assigned to an arm.
- Physical totals are lower bounds while running or when failed/void attempts lost unsaved calls. API usage estimates are not invoice totals.
- Known standalone costs may omit in-flight or unrecorded spend; provisional cost per success is not a final comparison.
- AWS and Modal GPU costs are excluded and must be reported separately.
- Reused historical baseline differs in time and planning protocol; paired descriptive comparisons do not establish causality.
