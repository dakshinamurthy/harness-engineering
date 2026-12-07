# Explanation check - build log

## T-001, 2026-12-07 (build sandbox)

- Built test-first: `harness/answer_figures.py` (new, 156 lines: `Figure`, `figures_in`, `unbacked_figures`) and `tests/test_answer_figures.py` (new, 122 tests, TC-001 to TC-008). Red: 67 of the new tests failed on their assertions against an empty skeleton; green: suite 355 passed (233 + 122).
- All 24 golden cases behave as marked, GD-009 also with `Decimal` cells. The guard (TC-003) runs GD-002 q1, GD-004 q1 and GD-026 q2 on the test warehouse and they equal the stored rows.
- Seams: `figures_in` (reading and skipping) and `unbacked_figures` (matching), the two functions T-002 will call.
- Choices made where the rules are silent, for the user to confirm: unit letters and words are read in either case (`400K`, `1.2M`, `Percent`); a thousands separator does not stop a number being "plain" (`2,026` is skipped as a year); a negative plain number (`-5`) is checked, since it is not "from 0 to 100".
- Consequences of the rules as written, not changed: `100%` counts as rounded to hundreds, `$50` to tens (R-003, trailing zeros); `US$5` touches a letter and is skipped (R-002 d).
- Not done here by instruction: tasks.md status and ticks were left for the orchestrator; no git command was run.
