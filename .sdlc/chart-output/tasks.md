# chart-output - Task Breakdown

> Status: approved by the user on 2026-12-19: plan decisions P-1 to P-9 ("Accept all nine"), the goal contract with SA-1 ("Approve, with SA-1") and the waves ("Approve, no push"). Where the text below says "proposed", read "approved". Written 2026-12-19 by the plan subagent, which could not reach the user: every choice it made is a plan decision marked "proposed" below. Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md) (D-1 to D-14, SA-1 to SA-6), [security-review.md](security-review.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md), [goal-contract.yaml](goal-contract.yaml) (proposed).

## TL;DR

- **4 tasks**, all medium, built one after another on `feature/chart-output`. **T-001 is the tracer bullet**: every tile with a number gets a trend from the metric layer, and the command prints how many could not be drawn. The page is unchanged, which proves a trend cannot touch a tile.
- **Critical path**: T-001 → T-002 (the small line) → T-003 (the Trend pop-up) → T-004 (reading a point, the second script file, the docs) → the manual cases at verify (M-21 to M-29).
- **Most risk**: T-004 (a second script file inside the one hashed block: a duplicate name stops the whole script, and the old tests look at one file only) and T-001 (the design's wiring would break four existing tests; see P-1).
- Each task is test-first and leaves the whole suite green (1594 today) and the command working. 42 automated cases; each belongs to exactly one task.
- **Nine plan decisions (P-1 to P-9) need the user's word.** Three of them correct the design against the real code: P-1 (which existing tests a trend request would break), P-2 (an import cycle between the chart and pop-up modules) and P-5 (six existing test files must be edited, one of them an expected count).

## Summary

| Metric | Value |
|--------|-------|
| **Total Tasks** | 4 |
| **Complexity** | M: 4 |
| **Starting frontier** | T-001 |
| **Waves** | 4 (one task each: T-002 to T-004 all change the page modules) |
| **Automated cases** | T-001 16, T-002 10, T-003 8, T-004 8 |

## Dependency Graph

```mermaid
graph LR
    T001[T-001 a trend per tile, the count line] --> T002[T-002 the small line in the card]
    T002 --> T003[T-003 the Trend pop-up]
    T003 --> T004[T-004 reading a point, script file, docs]
    T004 --> V[verify: M-21 to M-29]
```

*Caption: one chain. Each task draws more of the trend the first task computes.*

## Waves

| Wave | Tasks | Why |
|------|-------|-----|
| 1 | T-001 | Tracer bullet, alone |
| 2 | T-002 | Needs the `Trend` of T-001; creates `dashboard_charts.py` |
| 3 | T-003 | Needs the chart of T-002; changes `dashboard_charts.py`, `dashboard_dialogs.py`, `dashboard_page.py` |
| 4 | T-004 | Needs both charts; changes `dashboard_charts.py`, `dashboard_page.py` |

## Task List

| ID | Title | Blocked by | Wave | Size | Stack | Status |
|----|-------|-----------|------|------|-------|--------|
| T-001 | Every tile with a number gets its metric by complete month; the command prints how many trends could not be drawn | None | 1 | M | backend | pending |
| T-002 | Each card shows the small line with its caption, or says why there is none | T-001 | 2 | M | backend | pending |
| T-003 | The Trend button opens a pop-up with the full chart, the table of points and the trend's query | T-002 | 3 | M | backend | pending |
| T-004 | A point can be read with the pointer and the arrow keys; the README and the architecture map describe the feature | T-003 | 4 | M | backend | pending |

## Files, sizes and where code must go

Line counts today (`wc -l`, 2026-12-19) and the plan's estimate after the feature. The limit is 300 (I-3).

| File | Today | After (estimate) | Tasks | What goes there |
|---|---|---|---|---|
| `harness/dashboard_trends.py` | new | about 130 | T-001 | `TrendPoint`, `Trend`, the range, `tile_trend`, the clean-points check |
| `harness/dashboard.py` | 263 | about 285 | T-001 | `TileResult.trend`, a helper that adds trends after ranking, `trend_failure_count`. It loses the failure-line code to P-4. **Tight: nothing else may be added here** |
| `harness/dashboard_tiles.py` | 188 | about 205 | T-001 | The shared failure line and the 300-character limit (P-4) |
| `harness/dashboard_periods.py` | 125 | about 135 | T-001 | `last_complete_start` made public, the short month label |
| `harness/__main__.py` | 237 | about 242 | T-001 | The one printed line in `_dashboard` (`:125-151`) |
| `harness/dashboard_charts.py` | new | about 220 | T-002, T-003, T-004 | The chart as SVG in both sizes, the card's line area (P-3), the pop-up's chart-and-table part (P-2), the markers. **The file to watch** |
| `harness/dashboard_dialogs.py` | 119 | about 175 | T-002, T-003 | `format_value` moved in beside `text` (P-2); `trend_dialog`; the query block shared with the Query pop-up |
| `harness/dashboard_page.py` | 240 | about 245 | T-002, T-003, T-004 | Calls into the two modules above; joins the two script files. It loses `format_value` (12 lines). **No chart markup is written here** |
| `harness/dashboard_page.css` | 115 | about 150 | T-002, T-003, T-004 | Additions only |
| `harness/dashboard_page.js` | 223 | about 229 | T-003 | Only the lines that open a `trend` button's dialog |
| `harness/dashboard_charts.js` | new | about 90 | T-004 | Reading a point |

If any file would pass 300 lines, the build stops and reports; it does not split a module on its own (hard stop).

## Edits to existing tests (plan decision P-5, proposed)

The design says no existing test's expected value changes. That holds for every tile value, change, rank, order, status and printed line. It cannot hold for a few structural spots in six files, because the page gains buttons, dialogs, SVG and a second script file. Only these edits are allowed:

| # | File and line | Edit | Task |
|---|---|---|---|
| E-1 | `tests/test_dashboard_security.py:35-44` | The tag and attribute allow-lists gain the closed SVG set, each task adding only what it writes: T-002 `data-trend`; T-003 `line`, `text`, `x`, `y`, `x1`, `x2`, `y1`, `y2`; T-004 `g`, `data-label`, `tabindex` | T-002 to T-004 |
| E-1 | `tests/test_dashboard_security.py:92` | The script block equals the two files joined with one line break, not `dashboard_page.js` alone | T-004 |
| E-2 | `tests/test_dashboard_page.py:325` | The same comparison | T-004 |
| E-3 | `tests/test_dashboard_configure.py:271-272` | The test takes every `svg` in the page as an info icon (14 of them, each `aria-hidden`). It is narrowed to the SVGs that are not charts; the count of 14 stays | T-002 |
| E-3 | `tests/test_dashboard_configure.py:324` | The number of buttons, `1 + 14 * 4`, grows by three (Trend, Copy query, Close) for each drawn trend on that page. **This is an expected number that changes** | T-003 |
| E-4 | `tests/test_dashboard_build.py:27-28` | `MODULES` gains `dashboard_trends` (T-001) and `dashboard_charts` (T-002). The security review cites `tests/test_dashboard_readme.py:15` for the no-SQL test; the no-SQL test is this one | T-001, T-002 |
| E-5 | `tests/test_dashboard_readme.py:15-16` | `DASHBOARD_MODULES` gains both, so the architecture map must have their rows | T-004 |
| E-6 | `tests/dashboard_support.py:237-242` | `read_dialogs` returns the Query pop-ups only (ids ending `-query`), as its own docstring says. Without it `tests/test_dashboard_page.py:136` and `:292` would see the Trend pop-ups too | T-003 |

Everything else in those files, and every other existing test, stays as it is. New helpers go in the new `tests/dashboard_trend_support.py`.

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. Run the whole suite after every task, never a part of it (CK-11). Tests stay offline (I-2).
- No existing test or assertion changes beyond E-1 to E-6 (I-1).
- Code limits (I-3): functions at most 40 lines, files at most 300, nesting at most 3, complexity at most 10, at most 4 parameters.
- Only the files of goal-contract I-8 may change. Any other existing file needs the user's word first.
- Never touched (N-4, I-4): the agent, prompt, tools, checks, evals, `metrics.toml`, `metric_query.py`, `metric_data.py`, `sql_runner.py`, the lake code, `dashboard_panel.py`, anything under `pydantic_agent/`. Run CK-13 after every task.
- No new dependency, no model call, no key read. The dashboard modules hold no SQL; every point comes through `run_metric` (I-6).
- One escape function, `dashboard_dialogs.text`, for every word. Words go only into element text, `aria-label` and one `data-` attribute per marker. No `style=""` attribute, no SVG `<title>` (I-10, SA-2).
- Expected numbers in tests come from `direct` (`tests/dashboard_support.py:68-70`), never from dashboard code.
- Hard stops (goal contract): no merge or push; commits only under the proposed standing approval SA-1 on the feature branch; a checkpoint after each task. Budget (proposed): two attempts and 350,000 sandbox tokens per task.

---

## Task Details

### T-001: Every tile with a number gets its metric by complete month; the command prints how many trends could not be drawn

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | pending |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-101, E2E-102, TC-101 to TC-111, TC-SEC-14, TC-SEC-15, TC-SEC-16 |
| **Requirements** | R-009; the build part of R-001, R-005, R-006, R-007; R-008; N-1, N-3, N-4 |
| **Decisions** | D-2, D-3, D-5, D-7, D-8, D-12, D-13, D-14, SA-3, SA-4, SA-5, P-1, P-4, P-7 |
| **Contract goal** | G-2, G-3 |
| **Invariants that bite** | I-1, I-3, I-6, I-7, I-12 |
| **Wave** | 1 |
| **Footprint** | `harness/dashboard_trends.py` (new); `harness/dashboard.py`, `dashboard_tiles.py`, `dashboard_periods.py`, `harness/__main__.py`; `tests/test_dashboard_trends.py`, `tests/dashboard_trend_support.py` (new); `tests/test_dashboard_build.py` (E-4) |

**What it delivers:** the build computes a `Trend` for every tile with a number, through the metric layer, after the tiles are ranked. The command prints "1 trend could not be drawn" or "N trends could not be drawn" when a shown tile's trend failed. The page looks as it did.

**Acceptance criteria:**
- [ ] `tile_trend(run, tile, as_of)` returns `drawn`, `too_short` or `failed` as the design's four steps say. The range follows D-7; the first day of data comes from `harness.lake` (P-7).
- [ ] Its whole body is inside its catch (SA-4). Before `drawn` it checks that each value is `None` or a finite `int`, `float` or `Decimal` (not `bool`), each period is a month of the range and appears once, and the result was not cut by the row cap. Anything else is `failed`.
- [ ] A refusal (`QueryRejected` with no cause) gives the sentence cut to 300 characters and prints nothing. Any other error gives the kind only and one printable line on the error stream, through the one shared function that the tile's `_failed` also calls (SA-5, P-4). The tile's own failure line reads as it does today.
- [ ] `dashboard_trends.py` imports no `build_sql`, `run_query`, `duckdb` or `harness.dashboard` (SA-3, D-14). The request's keys are within `metric`, `from`, `to`, `every`, `where`.
- [ ] `TileResult.trend` is `None` exactly when the tile has no number; a switched-off tile has its trend (D-13). Trends are added after `rank_results`, so no value, change, rank or place can differ (R-008).
- [ ] Trend requests reach `run_metric` as P-1 says, so the existing tests that replace `harness.dashboard.run_metric` (`tests/test_dashboard_states.py:117`, `:130`, `:265`; `tests/test_dashboard_tiles.py:302`) pass unedited.
- [ ] Every point equals `direct`'s value at 2026-04-30 and 2026-05-14 (TC-102).
- [ ] `trend_failure_count` counts shown tiles only. `_dashboard` prints the line after the tile-problem line and still exits 0 (D-12).
- [ ] `harness/dashboard.py` ends at 300 lines or fewer. The whole suite is green; CK-13 is empty.

**Likely files:**
- `harness/dashboard_trends.py` - new
- `harness/dashboard.py` - the `trend` field, a helper that adds trends, `trend_failure_count`, the function that calls `run_metric` for a trend
- `harness/dashboard_tiles.py` - the shared failure line (P-4)
- `harness/dashboard_periods.py` - `last_complete_start` public; the short month label
- `harness/__main__.py` - one printed line

### T-002: Each card shows the small line with its caption, or says why there is none

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Status** | pending |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-103, TC-121 to TC-127, TC-SEC-12, TC-SEC-13a |
| **Requirements** | R-001, R-002, R-005, the card part of R-006 and R-007; N-1 |
| **Decisions** | D-1, D-3, D-4, D-5, D-9, D-13, SA-2, P-2 (the `format_value` move), P-3, P-8, P-9 |
| **Contract goal** | G-1, G-3 |
| **Invariants that bite** | I-1, I-3, I-9, I-10, I-12 |
| **Wave** | 2 |
| **Footprint** | `harness/dashboard_charts.py` (new); `harness/dashboard_page.py`, `dashboard_dialogs.py`, `dashboard_page.css`; `tests/test_dashboard_charts.py` (new), `tests/dashboard_trend_support.py`; `tests/test_dashboard_security.py` (E-1), `tests/test_dashboard_configure.py` (E-3), `tests/test_dashboard_build.py` (E-4) |

**What it delivers:** a card with a number shows a thin green line with a dot on the latest month, and a caption naming the range and the open month. A warning sits under the line. A card with too little history, or whose trend failed, says so where the line would be. A card with no number shows nothing new.

**Acceptance criteria:**
- [ ] The five states of the line area are written as the page contract says: drawn, drawn with a warning, too short ("Not enough complete months for a trend"), failed ("Trend could not be drawn" and the reason), none.
- [ ] The chart is SVG written by Python: one path per unbroken run, a dot for a lone month, the latest month with a value marked, a fitted scale with a small margin, a flat line in the middle for equal values (D-5, D-9). Every coordinate is a number the module formats.
- [ ] The chart has `role="img"` and the name "<title> by month, N points, latest <value>" (R-002). The caption reads as R-001's examples.
- [ ] The line area is written by `dashboard_charts`, called from `dashboard_page._card` (P-3). `format_value` lives in `dashboard_dialogs.py` and `dashboard_page` still offers it by that name (P-2).
- [ ] No class of the tile's reader is used inside the line area; every card's value, change, period, note and as-of texts are what they were (R-008, TC-124).
- [ ] Line and dot are `#1a8062`; colours are in `dashboard_page.css` only, with no `style` attribute (D-4). A chart never makes its card scroll sideways.
- [ ] The allow-list gains only what this task writes; the refused SVG names are tested; hostile titles, warnings and reasons stay text (SA-2). The chart's `svg` carries no `xmlns`, which `tests/test_dashboard_page.py:359-361` refuses.
- [ ] E-1 (allow-list), E-3 (`:271-272`) and E-4 are the only edits to existing tests in this task.
- [ ] The whole suite is green; CK-13 is empty; CK-15 holds.

**Likely files:**
- `harness/dashboard_charts.py` - new: the small chart and the card's line area
- `harness/dashboard_dialogs.py` - `format_value` moved in
- `harness/dashboard_page.py` - `_card` calls the line area; imports `format_value`
- `harness/dashboard_page.css` - chart classes, one colour variable

### T-003: The Trend button opens a pop-up with the full chart, the table of points and the trend's query

| Field | Value |
|:------|:------|
| **Blocked by** | T-002 |
| **Status** | pending |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-104, TC-131 to TC-135, TC-SEC-13b, TC-SEC-18 |
| **Requirements** | R-003; the "no Trend button" part of R-005, R-006, R-007 |
| **Decisions** | D-3, D-5, D-6, D-9, D-13, SA-2, SA-6, P-2, P-5 (E-3, E-6), P-8 |
| **Contract goal** | G-1 |
| **Invariants that bite** | I-1, I-3, I-10, I-11 |
| **Wave** | 3 |
| **Footprint** | `harness/dashboard_charts.py`, `dashboard_dialogs.py`, `dashboard_page.py`, `dashboard_page.css`, `dashboard_page.js`; `tests/test_dashboard_charts.py`, `tests/dashboard_trend_support.py`; `tests/test_dashboard_security.py` (E-1), `tests/test_dashboard_configure.py` (E-3), `tests/dashboard_support.py` (E-6) |

**What it delivers:** a card with a drawn line has a Trend button. It opens a pop-up titled "<tile> by month · as of DATE" with the full chart, three axis values, the months, the line about the scale, a table of every point, and the trend's request, SQL, parameters and source with Copy query. It closes like the Query pop-up.

**Acceptance criteria:**
- [ ] Only a `drawn` trend has a Trend button and a `tN-trend` dialog; the dialog for a switched-off tile is in the page too.
- [ ] The full chart prints the lowest, middle and highest value in the metric's unit and the month labels; the line "The scale fits the data and does not start at zero." is there (D-9).
- [ ] The table has Month and Value; a gap reads "No rows"; the warning is shown (D-3, D-5). The values are the chart's points and equal `direct`'s.
- [ ] The query block is the Query pop-up's form for one query. The pop-up has exactly one `.queries` and one `.status` (SA-6). The Query pop-ups are unchanged.
- [ ] `trend_dialog` is in `dashboard_dialogs.py` and is given its chart-and-table part by `dashboard_page`, which gets it from `dashboard_charts` (P-2). `dashboard_dialogs` does not import `dashboard_charts`.
- [ ] `dashboard_page.js` opens a `trend` button's dialog with the existing `openDialog`. Nothing else in it changes; it stays under 300 lines.
- [ ] E-3 (`:324`) and E-6 are the only edits to existing tests in this task, besides the allow-list.
- [ ] The whole suite is green; CK-13 is empty; CK-15 holds.

**Likely files:**
- `harness/dashboard_charts.py` - the full size; the chart-and-table part
- `harness/dashboard_dialogs.py` - `trend_dialog`; the query block shared by both pop-ups
- `harness/dashboard_page.py` - one Trend pop-up per drawn trend, after the Query pop-ups
- `harness/dashboard_page.js` - the click handler
- `harness/dashboard_page.css` - the full chart and the table

### T-004: A point can be read with the pointer and the arrow keys; the README and the architecture map describe the feature

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Status** | pending |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-105, TC-141 to TC-145, TC-SEC-11, TC-SEC-17 |
| **Requirements** | R-004, R-010; N-2 |
| **Decisions** | D-10, D-11, SA-1, SA-2 (e), P-5 (E-1, E-2, E-5), P-6, P-9 |
| **Contract goal** | G-1, G-4 |
| **Invariants that bite** | I-1, I-3, I-5, I-10, I-11 |
| **Wave** | 4 |
| **Footprint** | `harness/dashboard_charts.js` (new); `harness/dashboard_charts.py`, `dashboard_page.py`, `dashboard_page.css`; `README.md`, `docs/architecture.md`; `tests/test_dashboard_chart_script.py` (new), `tests/dashboard_trend_support.py`; `tests/test_dashboard_security.py` (E-1), `tests/test_dashboard_page.py` (E-2), `tests/test_dashboard_readme.py` (E-5) |

**What it delivers:** pointing at a line shows the nearest month's dot, its vertical line and "<Mon YYYY>: <value>" under the chart. A focused chart shows its latest point; the left and right arrow keys move along the months. It works on the small line and in the pop-up. The README and the architecture map describe the feature.

**Acceptance criteria:**
- [ ] The build writes one marker per month with a value: its dot, its vertical line and its label in one `data-label`. Each chart has `tabindex="0"` and one empty reading line (D-10).
- [ ] Markers are hidden by a class that keeps their place on screen (`visibility`), never by `display: none` or the `hidden` attribute, because the script finds the nearest point from the markers' places (P-6).
- [ ] `dashboard_charts.js` only adds and removes a class and copies a label with `textContent`. It uses no `setAttribute`, `style`, `querySelector` or `.hidden`, holds no data and builds no markup (SA-1). It declares no top-level name that `dashboard_page.js` declares.
- [ ] The build joins `dashboard_page.js`, one line break and `dashboard_charts.js` into the page's one script block and hashes the block as placed (D-11, SA-1).
- [ ] The banned-names, block-ender and `setProperty` tests run over each script file and over the block of a built page (TC-SEC-11).
- [ ] The README's Dashboard section describes the line, the open month, the Trend pop-up, the two notes and the printed count. `docs/architecture.md` has the two new rows and the edited `dashboard_dialogs.py` row.
- [ ] N-2 holds on the finished page: E2E-105 passes with sockets blocked.
- [ ] The whole suite is green; CK-12 to CK-15 hold.

**Likely files:**
- `harness/dashboard_charts.js` - new
- `harness/dashboard_charts.py` - markers, `tabindex`, the reading line
- `harness/dashboard_page.py` - `_head` joins the two files
- `harness/dashboard_page.css` - marker and reading-line classes
- `README.md`, `docs/architecture.md`

---

## Where each requirement and decision lands

| Item | Task |
|---|---|
| R-001 | T-001 (range), T-002 (line, caption) |
| R-002 | T-002 |
| R-003 | T-003 |
| R-004 | T-004 |
| R-005, R-006, R-007 | T-001 (state), T-002 (card), T-003 (no button) |
| R-008, R-009 | T-001 |
| R-010 | T-004; the suite after every task |
| N-1 | T-001, T-002 · N-2 T-004 · N-3 T-001 · N-4 every task (CK-13) |
| D-1 T-002 · D-2 T-001 · D-3 T-001, T-002, T-003 · D-4 T-002 · D-5 T-001, T-002, T-003 · D-6 T-003 · D-7 T-001 · D-8 T-001 · D-9 T-002, T-003 · D-10 T-004 · D-11 T-004 · D-12 T-001 · D-13 T-001, T-002, T-003 · D-14 T-001 | |
| SA-1 T-004 · SA-2 T-002, T-003, T-004 · SA-3 T-001 · SA-4 T-001 · SA-5 T-001 · SA-6 T-003 | |

## Plan decisions (all proposed; each needs the user's word)

| # | Decision | Recommended | The alternative | Why |
|---|---|---|---|---|
| P-1 | How a trend request reaches `run_metric` | `harness/dashboard.py` calls it for trends as `metric_query.run_metric` (the module's attribute), and keeps the imported name `run_metric` for the tile's own requests | One name for both, and change the expected values of four existing tests | Existing tests replace `harness.dashboard.run_metric` and then assert the exact requests (`tests/test_dashboard_states.py:160`, `:319`), their number (`tests/test_dashboard_tiles.py:309`, `len(ran) == 11`) and an empty error stream after a stub that answers two calls only (`tests/test_dashboard_states.py:258-288`). A trend through that name adds requests to all of them. The cost: one module names one function two ways, with a comment saying why |
| P-2 | The Trend pop-up and the chart module would import each other | `trend_dialog(number, result, dashboard, body)` stays in `dashboard_dialogs.py` as the design says; `dashboard_page` hands it the chart-and-table part from `dashboard_charts`. `format_value` moves from `harness/dashboard_page.py:92-103` to `dashboard_dialogs.py`, and `dashboard_page` still offers it by name | Write the whole Trend pop-up in `dashboard_charts.py` | The design has `dashboard_charts` depend on `dashboard_dialogs` (for `text`) and `dashboard_dialogs.trend_dialog` write the full chart: a cycle. `format_value` is needed by the chart module, which cannot import `dashboard_page` (`dashboard_page` imports it). `tests/test_dashboard_build.py:241` imports `format_value` from `dashboard_page`, so the name must stay |
| P-3 | Where the card's line area is written | In `dashboard_charts.py`, called from `_card` | In `dashboard_page.py`, as the design's table says | `dashboard_page.py` is 240 lines; the five states and the button would take it to about 290 |
| P-4 | Where the shared failure line lives (SA-5) | A public function in `harness/dashboard_tiles.py`, with the 300-character limit now at `harness/dashboard.py:37` | In `dashboard_trends.py` | `dashboard_trends` may not import `dashboard` (D-14), so the function must sit below both. `dashboard_tiles.py` is not in the design's list of files that change |
| P-5 | Edits to existing tests | E-1 to E-6 above, and nothing else | Keep R-008's wording to the letter, which cannot be done once a card has a Trend button | SA-1 and SA-2 already name three of the files. E-3 changes an expected number and narrows what one test counts; E-6 narrows a shared helper |
| P-6 | How a marker is hidden | By a class that sets `visibility: hidden` | The `hidden` attribute (SA-2 allows either) | D-10 reads the markers' places on screen; `harness/dashboard_page.css:52` gives `[hidden]` `display: none`, which has no place |
| P-7 | Where the first day of data is imported from | `harness.lake.START`, as `harness/dashboard.py:18` does | `harness.warehouse`, as the design's dependency list says, with `warehouse` added to the allowed imports | `tests/test_dashboard_build.py:29` allows `lake`, not `warehouse`. It is the same constant (`harness/lake.py:13`) |
| P-8 | The page has fixed class names for the tests to read | The page contract in `test-plan.md`; the trend's notes use `trend-note`, not `note` | The prototype's `note warn` | The tile's reader collects `note` text per card (`tests/dashboard_support.py:30`, `:136-141`); a trend note with that class would change what existing tests read |
| P-9 | Small points the design leaves open | (a) A range over two years reads "Mar 2026 to Feb 2027". (b) "N points" counts months with a value, and "latest" is the last month with one. (c) Arrow keys skip gaps and stop at the ends. (d) A failed trend's terminal line reads "dashboard: trend of tile '<title>' failed: …" | Other wordings | None is in the spec or design; each is the plainest reading |

## For the user

Decisions to make before T-001 starts:

1. **P-1 to P-9** above. P-1, P-2 and P-5 change what the approved design says and matter most.
2. **The goal contract** (`goal-contract.yaml`) is proposed, not in force: its list of existing files that may change, its budgets, and the standing approval SA-1 (commit each task on `feature/chart-output` after a clear arbiter ruling and a green suite; never push, never merge), which must be granted again for this feature.
3. **Two points the security review left for the user** (`security-review.md`, "For the user to decide") that the design took as settled without asking: the crosshair is drawn once per point by the build (SA-1 assumes yes), and up to about 8 more minutes of silent build in the worst case is accepted (F-7).

To keep in mind, not choices:

- **Design errors found against the code**, all handled above: the trend wiring breaks existing tests (P-1); the module cycle (P-2); `warehouse` is not an allowed import (P-7); the no-SQL test is `tests/test_dashboard_build.py:27-29` and `:278`, not `tests/test_dashboard_readme.py:15` (E-4); `tests/test_dashboard_page.py:325` also compares the script block with one file and is not named by SA-1 (E-2).
- **A month that has ended with part of its data** (D-3) cannot come from the sample data: after the last arrival day a month has no rows. The real case is a warning with that month as a gap (E2E-104).
- **A screen reader is not told each month as the arrow keys move.** The design gives the reading line no live-region role. Say if it should have one; it would add one attribute to the allow-list.
- **Verify needs four curated files**: 2026-04-30, 2026-05-14, 2026-02-10 and 2027-07-10.
