# Same-task Probe comparison — running

Incomplete snapshot: 37/48 attempts scored. No method ranking yet.

Same eight tasks, two repeats per arm. See [frozen protocol](PROBE_PAIRED_PROTOCOL.md).

| Arm | Completed / planned | Full passes |
|---|---:|---:|
| holo_probe | 12 / 16 | 7 |
| paired_stall | 13 / 16 | 7 |
| paired_check | 12 / 16 | 8 |

Recorded physical API usage, including cached plans and unfinished traces: at least $2.81960. This is a usage estimate, not an invoice.

Uneven completion means these totals are not directly comparable yet. Final analysis will use matched task/repeat keys, full standalone planning charges, task-cluster uncertainty, and separate GPU/AWS accounting.

Execution policies are unchanged. Runtime-based shutdown amendment is recorded in the protocol.

Early diagnostic observations (not final conclusions):
- Probe 04d9/r1 failed at 60 steps after two repair bursts (five API calls, four actions). The second burst selected cells three times without editing the header; 30 progress reports were missing.
- Probe 0326/r1 failed at 60 steps. Opus corrected the interpretation of a `###` display and handed back at step 40, but the remaining chart work did not finish.
- Completion takeover 04d9/r1 and 0326/r2 reached the cap before a DONE claim, so its completion-triggered takeover could not rescue them.
