# chart-output: test plan

> Status: draft, awaiting the user's approval. Written 2026-12-19 by the plan subagent. Stack: `backend` only (pytest, `.venv/bin/python -m pytest -q`; 1594 pass on `main`). Every automated case is offline: no model, no key, no network (N-2, I-2). Every write goes to `tmp_path`. Flows are in `user-flows.md`; tasks in `tasks.md`. Case numbers start at 101 so they never clash with the tile's.

## TL;DR

- The tests prove four things: every point equals the metric layer's own answer at two as-of dates; a trend that fails changes no tile and never loses the page; no text from a title, a warning or an error becomes markup in the SVG or the pop-up; the second script file is held to the same rules as the first.
- **42 automated cases**: 5 command-line end-to-end, 28 integration and unit (12 and 16), 9 security (TC-SEC-11 to TC-SEC-18; TC-SEC-13 is split in two). **9 manual cases** at verify, with real clicks and key presses in the app's Browser pane. **5 checks** that are commands.
- Riskiest areas, security first: the second script file and the joined block (TC-SEC-11, TC-SEC-17), words inside SVG (TC-SEC-12, TC-SEC-13), a bad value reaching the chart module (TC-SEC-15), then the numbers (TC-102, TC-103) and the rule that a trend never changes a tile (TC-108, E2E-102).
- Expected numbers come from `direct` (`tests/dashboard_support.py:68-70`), one `run_metric` call, never from dashboard code.
- The whole suite runs after every task (1594 today plus the new cases), never a part of it. Six existing test files are edited, each only as `tasks.md` "Edits to existing tests" says (plan decision P-5).
- Not automated: anything a browser must do. Pointer reading, arrow keys, focus, the pop-up, the look at 375 px are manual (spec O-5, design OQ-1). No browser test tool is installed and none may be added (I-9), so "E2E" means the real command line, in process.

| | |
|:--|:--|
| **Feature** | chart-output |
| **Date** | 2026-12-19 |
| **Test framework** | pytest; the page is parsed with the standard library's `html.parser` |
| **Cases** | 42 automated, 9 manual, 5 command checks |
| **Stored records** | None: one local user, no roles, so the permissions matrix does not apply |

## How the tests are set up

| Piece | What it is | Where |
|---|---|---|
| Data | `curated_lake` (2026-04-30 and 2026-05-14), unedited | `tests/conftest.py` |
| Project, command, direct answer, page reader | `dashboard_project`, `run_command`, `direct`, `direct_row`, `read_page`, `HOSTILE` | `tests/dashboard_support.py`, as they are |
| Two more lakes | `february_lake` (as of 2026-02-10: one complete month) and `june_lake` (as of 2026-06-15: May has ended, nothing arrived after 2026-04-30), each built once per module with `build_lake`, as `january_lake` is (`tests/dashboard_support.py:50-57`) | `tests/dashboard_trend_support.py` (new, T-001) |
| Chart and pop-up reader | `read_trends(html)`: per card, the line area's state, caption, note, the SVG's name, paths, dots and markers; per Trend pop-up, its heading, table, query block, buttons | `tests/dashboard_trend_support.py` |
| A `run` for one trend | A plain function passed to `tile_trend(run, tile, as_of)`: returns a hand-built `QueryResult`, or raises | each test |
| Failing one tile's trend in a build | `harness.metric_query.run_metric` replaced by a stub that raises for one metric and calls the real one otherwise. Under plan decision P-1 only trend requests go through that name, so the tile's own number is untouched | each test |
| Hand-built trends | `Trend`, `TrendPoint`, `TileResult`, `Dashboard` built in the test, for states real data cannot give | each test |

Facts about the data, checked on a scratch lake on 2026-12-19: a monthly request returns columns `period` (a `date`, the month's first day) and `value` (a `float` or `int`), and ratios add `numerator` and `denominator`; a month with no rows returns no row; as of 2026-06-15 a January-to-May request returns four rows and the warning "No orders have arrived after 2026-04-30; the period to 2026-05-31 is incomplete."; April's point differs between 2026-04-30 and 2026-05-14 for `net_revenue`, `refund_amount` and `refund_rate`, and for no other metric.

### Page contract the tests read (plan decision P-8)

The build may change a name only by changing this table first. No new element inside a card may use a class the tile's reader collects (`title`, `rank`, `value`, `change`, `versus`, `period`, `note`, `asof`; `tests/dashboard_support.py:30`), or the existing tests would read trend text as tile text.

| Part | Hook |
|---|---|
| Line area | `<div class="trend-area" data-trend="drawn|too_short|failed">` inside the card's body; absent when the tile has no number |
| Small chart | `<svg class="chart small" role="img" aria-label="…" viewBox="…">`; `tabindex="0"` from T-004 |
| Line, dots | `<path class="line" d="…">` per unbroken run; `<circle class="dot">` for a lone month; `<circle class="latest">` on the last month with a value |
| Under the chart | `<p class="reading"></p>` (T-004), `<p class="caption">`, `<p class="trend-warning">` when there is a warning |
| Notes | `<p class="trend-note">`; a failed one starts `<strong>Trend could not be drawn</strong>` |
| Trend button | `<button class="trend" type="button" aria-haspopup="dialog" aria-controls="tN-trend">Trend</button>` (T-003) |
| Pop-up | `<dialog id="tN-trend" aria-labelledby="tN-trend-title">`; `<svg class="chart full">` with `<line class="grid">`, `<text class="tick">`, `<text class="month">`; `<p class="scale">`; `<table class="points">`; one `<div class="queries">` with `pre.sql` and `pre.params`; `span.source`; `pre.request`; one `<p class="status" role="status">`; `button.copy`; `button.close` |
| Marker (T-004) | `<g class="marker" data-label="Feb 2026: 1,061,370.74">` holding its dot and its vertical line; hidden by the class, shown by the class `on` |

## Summary

| Level | Cases | Tool |
|---|---|---|
| Command line, in process | 5 | pytest |
| Integration | 12 | pytest |
| Unit | 16 | pytest, `html.parser` |
| Security | 9 | pytest |
| Manual, real browser | 9 | the app's Browser pane |
| **Total** | **51** | |

Automated per task: T-001 16, T-002 10, T-003 8, T-004 8.

## E2E (command line)

Each runs the real command in process in a project folder under `tmp_path`.

| ID | Sets up | Does | Asserts | Covers | Task | Pri |
|---|---|---|---|---|---|---|
| E2E-101 | Project, no `dashboard.toml` | `dashboard --as-of 2026-05-14`, then `2026-04-30` | Exit 0. Stdout is exactly the path: no problem line, no trend line. Stderr is empty | R-006, R-008, D-12, UF-101 | T-001 | P0 |
| E2E-102 | The stub that fails `net_revenue`'s trend with `RuntimeError`; then also `units_sold`'s; then with the tile's own failing-query stub of the existing TC-033 as well | `dashboard --as-of 2026-05-14` | Exit 0. Stdout: the path, then "1 trend could not be drawn"; with two, "2 trends could not be drawn"; with a tile problem, the problem line comes first. One printable stderr line per failed trend. Every tile's value, change, rank and place equal those of a build with no stub | R-006, N-1, D-12, UF-104 | T-001 | P0 |
| E2E-103 | `february_lake` | `dashboard --as-of 2026-02-10` | Exit 0; no trend line printed. Every tile with a number shows it and the note "Not enough complete months for a trend"; no `svg.chart`, no Trend button | R-005, UF-103 | T-002 | P0 |
| E2E-104 | `june_lake`; `dashboard.toml` with a `last_complete_quarter` tile | `dashboard --as-of 2026-06-15` | Exit 0. The quarter tile's line is drawn with the warning under it; its pop-up's table has five rows, May reading "No rows", the others equal to `direct`. The automatic tiles are refused and have no line area at all | D-3, D-5, R-007, UF-102, UF-105 | T-003 | P0 |
| E2E-105 | `harness.toml` with an unset key variable; `load_config`, `open_session`, `open_model` and `socket.socket` replaced to refuse (as the existing E2E-004) | `dashboard --as-of 2026-05-14` on the finished feature | Exit 0; none of the four was called. The page has 11 drawn lines, 11 Trend pop-ups, one style and one script block, and the policy's hashes match the blocks as placed | N-2, I-5, D-11, UF-109 | T-004 | P0 |

## Integration and unit cases

### T-001: a trend for every tile with a number, and the count line

New file `tests/test_dashboard_trends.py`.

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-101 | Unit | The range, table-driven: as of 2026-01-20, 2026-02-10, 2026-04-16, 2026-04-30, 2026-05-14, 2027-03-10 | No range (too short) for the first two. Then Jan–Mar with April open; Jan–Apr with no open month; Jan–Apr with May open; March 2026 to February 2027, 12 months (the "14 complete months" case). `from` is never before 2026-01-01 | R-001, D-7 | P0 |
| TC-102 | Integration | `build_dashboard` on the automatic tiles plus an EMEA tile, at both dates | Every point of every trend equals the row of `direct(con, {metric, where, from, to, every: "month"}, as_of)` for its month; `trend.query.sql` equals the direct result's `sql`. April's `net_revenue` point differs between the two dates, as `direct`'s does | R-009, N-3, D-2 | P0 |
| TC-103 | Integration | The same builds | For each last-complete-month tile, the trend's last point equals the tile's headline value | Design, "Testing approach" | P0 |
| TC-104 | Unit | A `run` whose rows miss a month; one whose row has a null value | The month is a point with `value None`, in its place; the status is `drawn` when two or more values remain | D-5 | P0 |
| TC-105 | Unit | A `run` giving one value in a three-month range; `tile_trend` as of 2026-02-10 with a `run` that fails the test if called | `too_short` both times, `query is None`; in the second, `run` was never called | R-005, D-5, D-7 | P0 |
| TC-106 | Unit | A `run` raising `QueryRejected("no " * 200)`; one raising `RuntimeError("boom")`; one raising `QueryRejected(...) from duckdb.IOException(...)` | `failed` each time. Message: the sentence cut to 300 characters, and nothing on stderr; then `RuntimeError`; then `IOException`, each with one stderr line | R-006, D-12 | P0 |
| TC-107 | Unit | A `run` whose result carries two warnings | `drawn`; `message` is the first warning | D-3 | P0 |
| TC-108 | Integration | A build with a refused tile, a not-yet tile (`january_lake`), an incomplete tile and a switched-off tile; then the same build with every trend failing | `trend is None` exactly where `value is None`; a trend is present for `ok`, `incomplete` and the switched-off tile. With every trend failing, each result's value, change, percent change, rank and place are equal to the first build's | R-007, R-008, N-1, D-8, D-13 | P0 |
| TC-109 | Unit | `trend_failure_count` on hand-built results | Counts `failed` trends of shown tiles only: not `too_short`, not a switched-off tile's, not `None` | D-12 | P0 |
| TC-110 | Unit | `dashboard_periods.last_complete_start` and the short month label | The same dates the private function gave (existing period tests pass unedited); "Jan 2026" to "Dec 2026" from a fixed list, not the locale | Design, "Changes by layer" | P1 |
| TC-111 | Unit | `dashboard_trends.py` as text and as a syntax tree; the existing module test with the new module added (E-4) | No `select`, no `duckdb`, no `build_sql`, no `run_query`, nothing from `harness.dashboard`; at most 300 lines. `harness/dashboard.py` is at most 300 lines | D-14, SA-3, I-3, I-6 | P0 |

### T-002: the small line in the card

New file `tests/test_dashboard_charts.py`.

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-121 | Unit | The caption for hand-built trends: Jan–Mar with April open; Jan–Apr closed; March 2026 to February 2027 | "By month, Jan to Mar 2026 · April 2026 is still open and is not drawn"; "By month, Jan to Apr 2026"; "By month, Mar 2026 to Feb 2027" | R-001, P-9 | P0 |
| TC-122 | Integration | The built page at both dates | Each drawn chart has `role="img"` and the name "<title> by month, 4 points, latest <value>", the value being `direct`'s last value in the unit's format | R-002 | P0 |
| TC-123 | Unit | The small chart for hand-built points: four values; a gap in the middle; a lone month between gaps; all equal; the last month a gap | One path per unbroken run; a dot for the lone month; a flat line at mid-height; every coordinate a finite number inside the view box; `latest` on the last month with a value; no `text` element | R-002, D-5, D-9 | P0 |
| TC-124 | Integration | `render_page` on hand-built results: drawn, drawn with a warning, too short, failed by refusal, failed by error, no trend | The line area's state and words for each; none for `trend=None`. In every case the card's value, change, versus, period, note and as-of texts equal those of the same result rendered with `trend=None` | R-005, R-006, R-007, R-008, D-3 | P0 |
| TC-125 | Integration | A build with `gross_revenue` switched off | Its hidden card holds its drawn line | D-13 | P1 |
| TC-126 | Unit | `harness.dashboard_page.format_value` and `harness.dashboard_dialogs.format_value` | The same function; the existing format tests pass unedited | P-2 | P1 |
| TC-127 | Unit | `dashboard_page.css` | Holds `#1a8062` and `#e3e9e4`, the chart classes of the page contract and a rule that keeps a chart inside its card; no `url(` | D-4, UF-109 | P1 |

### T-003: the Trend pop-up

In `tests/test_dashboard_charts.py`.

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-131 | Integration | The built page; hand-built too-short, failed and no-trend results | A drawn card has one `button.trend` with `aria-haspopup="dialog"` and `aria-controls="tN-trend"`, and that dialog exists. The others have no such button and no such dialog | R-003, R-005, R-006, R-007 | P0 |
| TC-132 | Integration | The Trend pop-ups of the built page at both dates | Heading "<title> by month · as of DATE". The table's columns are Month and Value; its rows are the trend's points in order, each value `direct`'s in the unit's format. The axis prints the lowest, middle and highest value. The line "The scale fits the data and does not start at zero." is there | R-003, R-009, D-9 | P0 |
| TC-133 | Integration | A hand-built trend with a gap and a warning | The gap's row reads "No rows"; the warning is in the pop-up | D-3, D-5 | P0 |
| TC-134 | Integration | The Trend pop-ups of the built page | The SQL equals `trend.query.sql`; the parameters are shown; the source is the curated file's name only; the request holds `metric`, `from`, `to`, `every` and the tile's `where`. Copy query is enabled. The Query pop-ups of the same page hold what they held before (the existing tests, unedited) | D-6 | P0 |
| TC-135 | Unit | `dashboard_page.js` as text | The click handler opens a `trend` button's dialog with `openDialog`; the file is at most 300 lines | Design, "Page", Script row | P0 |

### T-004: reading a point; the second script file; the docs

New file `tests/test_dashboard_chart_script.py`.

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-141 | Integration | The built page, small and full charts | One marker per month with a value, in order; each `data-label` is "<Mon YYYY>: <value>" and equals that month's table row; each marker holds its own vertical line; each chart has `tabindex="0"` and one empty `p.reading` beside it | R-004, D-10, SA-1 | P0 |
| TC-142 | Integration | The built page; the two script files | The page's one script block is `dashboard_page.js`, one line break, `dashboard_charts.js`. The existing policy test passes on it unedited | D-11, SA-1 | P0 |
| TC-143 | Unit | `dashboard_charts.js` as text | It listens for the pointer, focus, leaving and `keydown`; names `ArrowLeft` and `ArrowRight`; reads `data-label` with `getAttribute`; writes with `textContent`; shows with `classList`. No metric name, no title, no "2026". At most 300 lines | R-004, D-10, D-11 | P0 |
| TC-144 | Unit | The README's Dashboard section | It describes the line by complete month, the open month, the Trend pop-up with its table and query, the "not enough months" and "could not be drawn" notes, and the printed count | R-010 | P0 |
| TC-145 | Unit | `docs/architecture.md`; the existing module-row test with the two modules added (E-5) | A row for `dashboard_trends.py` and one for `dashboard_charts.py`; the `dashboard_dialogs.py` row names the Trend pop-up | Design, "Architecture changes" | P0 |

## Security cases

From the security review's hand-off. Each belongs to the task that first writes what it attacks.

| ID | Finding | Sets up / does | Asserts | Task | Pri |
|---|---|---|---|---|---|
| TC-SEC-11 | F-1 (a), (b), (c); SA-1 | Each script file, and the script block parsed from a built page | The existing banned-names list holds for each; no block ender in either file; `style.setProperty` names only `left` and `top` across the block. `dashboard_charts.js` holds no `setAttribute`, `style`, `querySelector` or `.hidden` | T-004 | P0 |
| TC-SEC-12 | F-2 (a), (b), (c), (e); SA-2 | The built page; the existing tag and attribute allow-list (E-1) | The list gains only the closed SVG set each task writes. No element is `foreignobject`, `a`, `use`, `image`, `animate` or `set`; no attribute is `href`, `xlink:href` or `style`; one `<title>` in the page. `d`, `x`, `y`, `cx`, `cy`, `class` and `id` values match numbers and fixed words only | T-002 | P0 |
| TC-SEC-13a | F-2 (d); SA-2 | Each `HOSTILE` string as a title (built), and as a warning, a refusal and an error kind (hand-built), on a drawn and a failed trend | The allow-list holds; the chart's name and the notes equal the input as text | T-002 | P0 |
| TC-SEC-13b | F-2 (d); SA-2 | The same strings through the Trend pop-up | The same; the heading and the warning equal the input as text. A marker's label holds only a month and a number the build formats, so no outside text can reach it (TC-141) | T-003 | P0 |
| TC-SEC-14 | F-3; SA-3 | A spy on `run_metric` during a build | Each trend request's keys are within `metric`, `from`, `to`, `every`, `where`; `every` is "month"; the as-of date, connection, metrics and limits are the build's own | T-001 | P0 |
| TC-SEC-15 | F-4; SA-4 | A `run` returning a value of NaN, infinity, `True`, a string; a row for a month outside the range; a duplicate month; `truncated=True`. A `run` raising inside each step | `failed` every time, never an error out of `tile_trend`; `render_page` on the result does not raise | T-001 | P0 |
| TC-SEC-16 | F-5; SA-5 | A `run` raising `QueryRejected(...) from duckdb.IOException("/abs/path \x1b[2J")`; one raising `OSError("/abs/path")`. A spy on the shared failure-line function | The page holds no path. Each stderr line is one printable line. The tile's `_failed` and `tile_trend` both call the one function; the existing tile failure tests pass unedited | T-001 | P0 |
| TC-SEC-17 | F-1 (d); SA-1 | The two script files | No top-level `const`, `let` or `function` name is declared in both | T-004 | P0 |
| TC-SEC-18 | F-6; SA-6 | Every Trend pop-up of the built page | Exactly one `.queries` element and one `.status` line; the reading line is not `.status` | T-003 | P0 |

F-7 (a slow build) is accepted with no test. F-8 (no package) is covered by TC-111 and the existing import test.

## Manual cases at verify

Done in the app's Browser pane on the page opened from disk, with real clicks, pointer moves and key presses. Reason they are manual: no browser test tool is installed and none may be added (I-9).

**Set-up, once**, with no key set: `init-lake` for 2026-04-30, 2026-05-14, 2026-02-10 and 2027-07-10; a `dashboard.toml` with one tile titled `<b>bold</b>`, one tile with `from = "2026-04-01"`, `to = "2026-04-30"`, and `gross_revenue` switched off; build each date. Not checked while planning: that the 2027-07-10 build gives the failed trend described in M-27.

| ID | Steps | Expected | Covers |
|---|---|---|---|
| M-21 | Open the 2026-05-14 page. Look at the cards and the console | A thin green line with a dot on April in every card with a number; the caption names the range and the open month. The console shows no blocked request and no policy violation | R-001, R-002, D-4, N-2 |
| M-22 | Move the pointer along a small line, then away. Repeat in a Trend pop-up | The nearest month's dot and vertical line show; the line under the chart reads "<Mon YYYY>: <value>"; both clear on leaving | R-004, D-10, UF-106 |
| M-23 | Tab to a chart. Press the left arrow twice, the right arrow three times. Tab away. Repeat in a Trend pop-up | A focus ring; the latest month is read on focus; each key moves one month and stops at the ends; leaving clears it | R-004, spec O-5, OQ-1, UF-107 |
| M-24 | Press Trend. Close with Close; open, press Escape; open, click outside | The pop-up shows the chart with three axis values, the months, the scale line, the table and the query. After each close the focus ring is on that Trend button | R-003, UF-108 |
| M-25 | In the Trend pop-up press Copy query; paste into a text editor | "Copied" and the pasted text is the trend's SQL and parameters, or the fallback line and a selection | D-6, SA-6 |
| M-26 | Narrow the window to 375 px; open a Trend pop-up | One column, no sideways scroll; the chart and table fit the pop-up | UF-109 |
| M-27 | Open the 2026-02-10 page, then the 2027-07-10 page | First: every number, with "Not enough complete months for a trend" and no Trend button. Second: the fixed-dates tile shows its number and "Trend could not be drawn" with the metric layer's sentence; the command printed "1 trend could not be drawn" | R-005, R-006, UF-103, UF-104 |
| M-28 | Read the `<b>bold</b>` tile's line with the pointer and open its pop-up | The title shows as those characters everywhere; nothing is bold | SC-001, UF-110 |
| M-29 | Open Configure and switch Gross revenue on | The card appears with its line; the line can be read and its Trend pop-up opens | D-13, UF-105 |

## Checks that are commands, not tests

| ID | Command | Expect | Covers |
|---|---|---|---|
| CK-11 | `.venv/bin/python -m pytest -q` after every task | All green: 1594 plus the new cases; never a narrower run | I-1, I-2, R-010 |
| CK-12 | `python -m pydantic_agent dashboard --as-of 2026-05-14` and `--as-of 2026-04-30`, no key set | Each prints only a path and exits 0 | G-1, verify |
| CK-13 | `git diff --stat main -- harness/loop.py harness/tools.py harness/answer_gate.py harness/answer_figures.py harness/evals.py evals/golden.toml metrics.toml pydantic_agent/ harness/metric_query.py harness/metric_data.py harness/metrics.py harness/sql_runner.py harness/lake.py harness/curated.py harness/warehouse.py harness/dashboard_panel.py` | Empty | N-4, I-4 |
| CK-14 | `git diff --name-only main` | Only the files of goal-contract I-8 and this feature's `.sdlc` records | I-8 |
| CK-15 | `wc -l harness/dashboard*.py harness/dashboard_*.js` | Each at most 300 | I-3 |

## Failure categories

| Category | Cases |
|---|---|
| Not allowed, feature flags, events, known bugs | Not applicable: one local user, no flag, no events, no knowledge base |
| Not there | TC-105, E2E-103 (no history); TC-108 (no number) |
| Bad input | TC-SEC-13a, TC-SEC-13b, TC-SEC-15 |
| Something it depends on fails | TC-106, TC-SEC-16, E2E-102 |
| Limits | TC-101 (12 months), TC-SEC-15 (the row cap), TC-106 (300 characters) |
| Awkward data | TC-104, TC-123, TC-133, E2E-104 |
| Security | TC-SEC-11 to TC-SEC-18 |

## Coverage

| Item | Cases |
|---|---|
| R-001 | TC-101, TC-121, E2E-101, M-21 |
| R-002 | TC-122, TC-123, M-21 |
| R-003 | TC-131, TC-132, M-24 |
| R-004 | TC-141, TC-143, M-22, M-23 |
| R-005 | TC-105, TC-124, E2E-103, M-27 |
| R-006, N-1 | TC-106, TC-124, E2E-102, M-27 |
| R-007 | TC-108, TC-124, TC-131, E2E-104 |
| R-008 | TC-108, TC-124, E2E-102; every existing dashboard test, CK-11 |
| R-009, N-3 | TC-102, TC-103, TC-132, TC-SEC-14, TC-111 |
| R-010 | TC-144, CK-11 |
| N-2 | E2E-105, TC-SEC-12; the existing E2E-004, TC-012 and TC-SEC-04, unedited, on the page with charts |
| N-4 | CK-13 |
| D-1, SC-002 | TC-111, TC-SEC-12 · D-2 TC-102, E2E-102 · D-3 TC-107, TC-133, E2E-104 · D-4 TC-127, M-21 · D-5 TC-104, TC-123, TC-133 · D-6 TC-134, M-25 · D-7 TC-101 · D-8 TC-108 · D-9 TC-123, TC-132 · D-10 TC-141, TC-143 · D-11 TC-142 · D-12 TC-106, TC-109, E2E-102 · D-13 TC-108, TC-125, M-29 · D-14 TC-111 |
| SA-1 | TC-SEC-11, TC-SEC-17, TC-142 · SA-2 TC-SEC-12, TC-SEC-13a, TC-SEC-13b · SA-3 TC-SEC-14, TC-111 · SA-4 TC-SEC-15 · SA-5 TC-SEC-16 · SA-6 TC-SEC-18 |
| Flows | UF-101 E2E-101 · UF-102 TC-122 to TC-124, E2E-104 · UF-103 E2E-103 · UF-104 E2E-102 · UF-105 TC-108, TC-125 · UF-106 M-22 · UF-107 M-23 · UF-108 TC-131 to TC-134, M-24 · UF-109 E2E-105, M-26 · UF-110 TC-SEC-13a, TC-SEC-13b, M-28 |

## Gaps

| Gap | Why | What to do |
|---|---|---|
| Pointer and keyboard reading have no automated test of behaviour | No browser test tool; none may be installed | TC-143 reads the script's text; M-22 and M-23 at verify. A defect found there is fixed before review |
| A screen reader hearing each month as the arrow keys move | The design does not say the reading line is announced | Listed for the user in `tasks.md` |
| A month that has ended with only part of its data | The sample data gives none: after the last arrival day a month has no rows at all | Stubbed in TC-107; the real warning with a gap is E2E-104 |
| The worst case of 50 slow trends (F-7) | Accepted by the design | None |
