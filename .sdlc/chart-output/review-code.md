# Code review: chart-output

> 2026-12-19, on `feature/chart-output` at `c3297e4` against `main` (`34524a2`): `git diff main..HEAD`, four commits (T-001 to T-004). Reviewed by Claude Opus 5.5, briefed as a different model from the writer. The skill at `BobTheBuilder-status/bob-review/` was followed; where it says to launch a sub-agent, the reviewer did the work itself. No model was called, no key read, no network used, no git write. Scratch work (a copy of the worktree for mutations, two scratch lakes) was under `$TMPDIR` and has been deleted. `evals/results/` and `runs/` were not opened.

## TL;DR

- **Verdict: Request Changes.** The one Major finding is a documentation gap: three rows of `docs/architecture.md` do not list modules their files now import (CR-1, the arbiter's H-1 and H-5). The skill counts an architecture-map gap as Major. The fix is three table cells, but it needs the user's yes, because the goal contract (I-8) did not list those edits.
- Findings: **0 Critical, 1 Major, 6 Minor, 3 Nit.**
- The code itself is sound. Every requirement R-001 to R-010 is built and tested. The range, gaps, open month, failure isolation, escaping and the joined script hash all held under edge and hostile inputs. **18 of 20 mutations were caught**; the 2 that survived are in the browser-only pointer and arrow-key logic. The whole suite passed here: **1744 passed** (149 s).
- Before the PR phase: fix CR-1 once the user says yes. The Minor findings are each small and can be follow-up tasks or accepted.

## Verdict: Request Changes

## Summary

The feature is close to the design and all six security amendments. Points come only through `run_metric`. A trend is added after ranking, so it cannot move a tile. Every error in `tile_trend` becomes that tile's own `failed` state. Every word in the SVG passes through `text`, and every coordinate through `_number`. The script sets classes and `textContent` only. All code limits hold (measured with an AST script: the largest new function is `_card`, 31 lines, 4 parameters; `tile_trend` has complexity 8; no nesting above 2; largest file `dashboard.py`, 280 lines).

The gaps are at the edges: SA-4's clean-points check does not cover values too large to draw or format (CR-2), the plain-words request is worked out twice (CR-3), close values can print the same axis label three times (CR-4), and two accessibility points (CR-5, CR-6).

Verification: verify run-1 is green on `c3297e4`, the commit reviewed. Not an AI feature, so no golden data or evals.

## Findings

| # | Severity | File:line | What is wrong | Failing input or scenario | Proposed fix |
|---|---|---|---|---|---|
| CR-1 | Major | `docs/architecture.md:23`, `:25`, `:28` | The dependency column of three rows is stale. `dashboard_tiles.py` now imports `sql_runner` (`harness/dashboard_tiles.py:18`). `dashboard.py` imports `dashboard_trends` (`harness/dashboard.py:18-19`). `dashboard_page.py` imports `dashboard_charts` and `dashboard_trends` (`harness/dashboard_page.py:22-27`). The skill requires every dependency the code adds to be on the map. | Read the three rows against the imports. TC-145 checks only the two new rows. | Add `sql_runner` to the tiles row, `dashboard_trends` to the dashboard row, and `dashboard_trends, dashboard_charts` to the page row. Needs the user's yes on H-1 and H-5 (I-8). |
| CR-2 | Minor | `harness/dashboard_trends.py:117-124`; `harness/dashboard_charts.py:131-137`; `harness/dashboard_dialogs.py:43-45` | SA-4 and I-12 say the chart module gets only clean points, and the arbiter noted that `render_page` has no catch of its own. Two kinds of "clean" value still break it. (a) Finite floats whose spread overflows: `high - low` becomes `inf` and every coordinate is written as `nan`. (b) A `Decimal` of 1e26 or more (currency; 1e27 percent, 1e28 count): `round(value, 2)` raises `decimal.InvalidOperation`, `render_page` raises, no page is written and the command ends with a traceback. That breaks N-1 and I-7. | Confirmed through `tile_trend` with a fake `run`: values `[1e308, -1e308, 1, 2]` give status `drawn` and `d="M6.0,nan L91.3,nan …"`. Values `[Decimal("1e26"), 1, 2, 3]` give `drawn`, then `small_line` raises. Neither can come from the sample data. DuckDB `DECIMAL(38,x)` sums can hold such numbers in principle. The same Decimal as a headline value already breaks the tile's own `format_value` (existing code). | In `_is_clean`, also refuse a value whose size is beyond what the page can draw, for example `abs(value) >= 1e15`, so the trend is `failed`. A test with both inputs. |
| CR-3 | Minor | `harness/dashboard_dialogs.py:169-179` vs `harness/dashboard_trends.py:91-97` | H-3. The Trend pop-up's plain-words request is worked out again from the points' months and the tile, with a different last-day method (`+31 days`, then day 1, minus 1, against month numbers). Today it cannot differ from what ran. Both use the same months tuple and the same `result.tile`, and both add `where` only when it is set. TC-134 pins it on the sample range, and mutation M13 (wrong `to`) was caught. It is still one rule in two places: a later change to `_request` (a new key, a different range) would not show in the pop-up and no test outside the sample range would notice. The tile's own Query pop-up also rebuilds its request words, so this follows the project's existing pattern. | None today. A future change to `_request` alone. | Keep the request on the trend (`Trend.request`, set from `_request`) and print that. Delete `_trend_request_words`. |
| CR-4 | Minor | `harness/dashboard_charts.py:145`, `:148-152` | The pop-up prints three levels whenever the lowest and highest differ. When they are close, the three printed values can be equal, at three heights. This reads as a broken axis. | Ran `trend_body`: percent `[3.21, 3.22, 3.23, 3.24]` prints `3.2%, 3.2%, 3.2%`; count `[10, 11, 10, 11]` prints `10, 10, 11`; currency `[0.001 … 0.004]` prints `0.00` three times. | Drop a level whose formatted text equals the one before it. Test with the percent case. |
| CR-5 | Minor | `harness/dashboard_page.css:135`; `harness/dashboard_charts.py:62` | V-1 is confirmed. The full chart's text is 12 units in a 680-unit view box, so at 375 px wide it is drawn at about 6 px. The table under the chart lists every value at normal size, so nothing is lost. | Verify run-1, 375 px. The arithmetic agrees (about 327/680 × 12 ≈ 5.8 px). | Simplest: accept it, since the table holds the values. If it is fixed: a narrow-screen rule raising `.chart.full .tick, .chart.full .month` to about 20 units, with more left room in `FULL` (`left=80` is only just wide enough for "1,227,784.17" at 12 units). |
| CR-6 | Minor | `harness/dashboard_charts.py:40` | A screen reader is not told when the arrow keys move the reading. The reading line has no live-region role, and the chart's `aria-label` does not change. R-004's keyboard reading works for sighted keyboard users only. The plan raised this, but progress.yaml records it as "not asked". The pop-up's table covers the values. | Reading the code. A screen reader was not tried (verify did not either). | Ask the user. If yes: `aria-live="polite"` on `.reading`, one attribute added to the allow-list and to SA-2's closed set. |
| CR-7 | Minor | `harness/dashboard_charts.js:54-66`, `:75-84` | The pointer and arrow-key logic has no automated test. A wrong tie-break (`<=` picks the later month) and an off-by-one at the first month (`next > 0`) both survive the suite. Verify checked both by hand once. | Mutations M15 and M16 survived. | Accept it: the project has no JS test runner, and adding one is a new dependency. Re-run M-22 and M-23 at verify after any change to this file. |
| CR-8 | Nit | `harness/dashboard_page.py:203-204` | `_trend_body` is a two-line wrapper with one caller. The user's rules say no indirection without a second use. | — | Call `trend_body(...)` inline in `render_page`. |
| CR-9 | Nit | `.sdlc/chart-output/technical-design.md` D-9 | D-9 says the three printed values "are the data's own, so nothing is invented". The middle one is a midpoint, not a data value. The code and tests are right. | — | Correct the wording in the design. |
| CR-10 | Nit | `harness/dashboard_page.css:118` | H-2: `--chart-grid` is declared in T-002 but first used in T-003. Harmless now that both are in. | — | None. |

### Meta-review

- Severity: CR-1 is Major only because of the skill's rule on the architecture map. Its effect is a reader trusting a stale dependency list. CR-2 is Minor, not Major, because no real input in this project reaches it.
- Passes re-checked: escaping was checked in every place a word lands (`aria-label`, `data-label`, element text, the pop-up heading, the warning, the refusal), not only for titles. I also checked that geometry attributes hold only `_number` output and fixed words. Script safety was checked on each file and on the joined block.
- Missed area found and checked: the fixed-date tile far after the data (M-27) was not run at verify. I ran it through the public build: as of 2027-07-10 the tile keeps its number, its trend is `failed` with "No orders have arrived after 2026-04-30; the request starts on 2026-07-01.", and the count is 1. As of 2027-03-10 it is drawn with two values, ten gaps and the warning.

## Edge cases checked (R-001 to R-010)

All behaved as specified: a range across a year end (Mar 2026 to Feb 2027), the 12-month cap, START clamp, as-of on a month's last day (no open month), as-of in the first month (too short, no query), gaps at the start, middle and end, exactly one value (too short), equal values (flat, one level), zero and negative values, Decimal and int values, a tile with `where` (request carries it, pop-up params show EMEA), to-date and quarter tiles, a switched-off tile (trend built, hidden, not counted), a ranked tile (no change to rank), and refusal vs error wording.

## Security review findings

| Finding | Addressed | Evidence |
|---|:-:|---|
| F-1 (Medium) script rules on both files | Yes | TC-SEC-11 on each file and the built block; TC-SEC-17; `dashboard_charts.js` uses `getAttribute`, `classList`, `textContent` only; mutation M11 (`innerHTML`) caught |
| F-2 words and SVG allow-list | Yes | `text` on every word, `_number` on every coordinate; TC-SEC-12, TC-SEC-13a/b; M09 caught |
| F-3 only `run_metric` | Yes | TC-SEC-14, TC-111 |
| F-4 clean points | Partly | CR-2 |
| F-5 one failure line | Yes | TC-SEC-16 |
| F-6 one `.queries`, one `.status` | Yes | TC-SEC-18 |
| F-7, F-8 | Accepted | — |

## Tests

- Expected numbers come from `direct` (a `run_metric` call) or are written by hand. The `formatted` helper formats independently of `format_value`. Geometry tests check properties (order, spacing, inside the view box), not the code's formula.
- Edits E-1 to E-6 to existing tests: each is what the plan approved, and none loosens an assertion. E-3's count is exact (`1 + 14*4 + 13*3`) and its comment explains the 13.
- H-4, this feature's own `tests/test_dashboard_charts.py` edited in T-004: I diffed `b6fa788..c3297e4`. Every change widens a closed set by exactly the T-004 names (`g`, `data-label`, `tabindex`, `marker`, `cross`, `point`, `reading`, `x1`… on the small chart) or replaces an exact value with the new exact value (`"tabindex" not in` becomes `== "0"`; 5 elements becomes `5 + 4*3 + 1`). No assertion was removed. Nothing was weakened.
- A test that passes with the feature removed: only the negative ones (no trend, no line area), which is their job.

## Mutation check

On a copy under `$TMPDIR`, 20 single changes, each run against all `tests/test_dashboard*.py`: **18 caught, 2 survived.**

Caught: range 13 months, no START clamp, gap read as zero, no finite check, catch narrowed to `ValueError`, count includes hidden tiles, caption drops the open month, middle level wrong, hostile title unescaped in `aria-label`, marker label unformatted, `innerHTML` in the chart script, files joined by two line breaks, wrong `to` in the pop-up request, open month always set, no row-cap check, one value drawn, warning dropped, refusal printed to stderr.

Survived: the JS tie-break and the JS first-month step (CR-7).

## Arbiter's held points

- **H-1, H-5:** say yes. Updating the three cells is the fix for CR-1. Bending the code to avoid the import would be worse.
- **H-2:** accept (CR-10).
- **H-3:** not a defect today, and it cannot differ from what ran. It is a maintenance risk, so it is CR-3 (Minor): record the request on the trend.
- **H-4:** accept. Nothing was weakened (see Tests). The arbiter was right that it should have gone to the user, but no rework is needed.
- **V-1:** Minor, confirmed (CR-5). Accepting it is reasonable, because the table carries every value.

## Suspicions not confirmed

- Currency axis labels of 10,000,000.00 or more may be clipped at the chart's left edge (about 92 units of room at 12 units per character). Not rendered.
- On touch, `pointerout` on lift may clear the reading at once. Not tried.

## What I did not check

A real browser (I relied on verify run-1), a screen reader, touch, a second browser, and building pages in the real worktree (I read the three built pages only).

## Hand-off to PR plan

One PR is enough (about 1,600 lines of code and tests). The four task commits are in dependency order. `.sdlc/chart-output/verify/` is untracked and `progress.yaml` is modified: commit them with the review record. No file is out of scope.
