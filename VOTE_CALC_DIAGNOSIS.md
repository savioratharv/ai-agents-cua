# Calc failure: source-cell corruption despite unanimous voting

The `simple-vote-smoke4` Calc attempt built both requested pivot tables correctly, but overwrote `Sheet1!A1` from `Date` to the literal text `A1:G30`. This violates source preservation and explains the failed evaluation. The parent agent inspected the task configuration before shutdown: `compare_table` requires both pivot-table comparison on Sheet2 (column/filter/row/data fields and values) and `preserve_cells` on Sheet1.

## Evidence

Offline ZIP/XML comparison of `cache/vote-diagnostic/SummerSales.xlsx` against the original `7ba7e0d9-f75f-5c46-b6c0-7f09b8c94619_SummerSales.xlsx` finds **exactly one changed populated source cell out of 210**, ignoring insignificant floating-point serialization differences: `A1: Date → A1:G30`.

The saved workbook contains two real pivot definitions, both referencing `Sheet1!A1:G30`: Product as row field 5 and Sales Channel as row field 4, each summing Revenue field 6. All 11 product totals and all three sales-channel totals match the reference workbook; both grand totals are 2368.15. The output places the second pivot at E1:F5, while the reference places it at A16:B20; the confirmed source-preservation violation is sufficient to fail regardless of this layout difference.

In `results/simple-vote-smoke4/535364ea-05bd-46ea-9937-9f55c68507e8/simple_probe_vote-r1/traj.jsonl`:

- Step 19 clicks the Sheet1 tab to return from verifying the first pivot.
- Step 20 immediately types `A1:G30` and presses Enter, **without clicking the Name Box first**. All five candidates agree (`group=5, n=5`). The checkpoint reports that the range is selected, but the action writes into the worksheet instead.
- The following steps proceed with the second pivot. Final checks compare totals and save, without detecting the changed source header.

The earlier successful `simple-probe-smoke4` trajectory explicitly clicks the Name Box at pixel (163,183) in step 19 before typing the same range in step 20. The vote run omitted that prerequisite. Intermediate screenshots from the live vote run were not downloaded locally; the action sequence and saved-cell difference independently support this diagnosis.

## Generalizable improvement hypothesis

Agreement is not evidence that the intended input control has focus. Require a grounded focus precondition before text insertion into a field after a navigation or dialog transition: identify the intended control, establish its focus when uncertain, then check the observed post-action change rather than reporting a predicted effect as already observed. Completion checks should also cover plan invariants such as preserving source data, not only matching output totals.

Test this as a general harness rule on a small matched set; do not hardcode this workbook, coordinates, header or reference totals. This diagnosis used reference artifacts only for offline evaluation analysis. No reference values or evaluator details were injected into model prompts, no agent prompts were modified, and no rerun or cloud call was made during diagnosis.
