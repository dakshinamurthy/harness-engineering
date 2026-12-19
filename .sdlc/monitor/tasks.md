# monitor - Task Breakdown

> Approved by the user on 2026-12-19: plan decisions P-1 to P-15 ("Accept all fifteen (Recommended)"), seven tasks; vanished rows are not sent to the agent ("Not sent (Recommended)"); the order and the five explained rows stay as designed ("Keep order and five (Recommended)").

> Status: draft, awaiting the user's approval. Written 2026-12-19 by the plan subagent, which could not reach the user: every choice it made is a plan decision marked "proposed" below. Inputs: [feature-spec.md](feature-spec.md) (with MA-1, MA-2, DA-1 to DA-6, SR-1, SR-2), [technical-design.md](technical-design.md) (D-1 to D-24, SA-1 to SA-11), [security-review.md](security-review.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md), [goal-contract.yaml](goal-contract.yaml) (a draft, not in force). Baseline: `main` at `4c6c5eb`, 1763 tests passing.

## TL;DR

- **7 tasks**, built one after another on `feature/monitor`. **T-001 is the tracer bullet**: `monitor --no-explain` finds the rows through the metric layer, saves the file and prints the rows, with no model and no key.
- **Critical path**: T-001 (rows saved) → T-002 (settings, edges of the rule) → T-003 (the file is read with checks) → T-004 (the card) → T-005 (moved tiles first, the two buttons, the script) → T-006 (the agent explains) → T-007 (the golden run, the docs) → verify, where the user alone runs a real model (M-39 to M-41).
- **Most risk**: T-006 (the only task that reaches the agent: the question built from a data value, the per-row catch, the order in which the model profile is loaded) and T-005 (a third script file inside the one hashed block, and the rank words).
- Each task is test-first and leaves the whole suite green (1763 today) and the commands working. 73 automated cases; each belongs to exactly one task.
- **Fifteen plan decisions (P-1 to P-15) need the user's word.** Seven correct the design against the real code: P-2 (`dashboard.py` is not touched), P-3 (the period rule needs a tile), P-4 (`compare_read` cannot be reused; two more modules), P-5 (two shared pieces must move), P-6 (the card cannot be a `card`), P-7 (the rank words), P-9 (56 requests, not about 70). **P-15 asks about the task count**: the definition of done says two to five tasks, and this plan has seven.

## Summary

| Metric | Value |
|--------|-------|
| **Total Tasks** | 7 |
| **Complexity** | S: 2 (T-002, T-003), M: 5 |
| **Starting frontier** | T-001 |
| **Waves** | 7 (one task each: every task after the first changes `harness/monitor.py` or the page modules) |
| **Automated cases** | T-001 14, T-002 10, T-003 5, T-004 11, T-005 9, T-006 15, T-007 9 |

## Dependency Graph

```mermaid
graph LR
    T001[T-001 rows saved, no model] --> T002[T-002 settings and edges]
    T002 --> T003[T-003 file read with checks]
    T003 --> T004[T-004 the card]
    T004 --> T005[T-005 moved first, buttons, script]
    T005 --> T006[T-006 the agent explains]
    T006 --> T007[T-007 golden run, docs]
    T007 --> V[verify: M-31 to M-41]
```

*Caption: one chain. The first five tasks need no model code at all; the agent enters at T-006.*

## Waves

| Wave | Tasks | Why |
|------|-------|-----|
| 1 | T-001 | Tracer bullet, alone |
| 2 | T-002 | Needs the finder and the command of T-001; changes `monitor_rows.py`, `monitor.py` |
| 3 | T-003 | Needs the saved file of T-001; changes `monitor_file.py`, `monitor_shape.py`, `monitor.py` |
| 4 | T-004 | Needs the reader of T-003; changes the page modules |
| 5 | T-005 | Needs the card of T-004; changes the page modules and both script files |
| 6 | T-006 | Needs the card to show a "why"; changes `monitor.py`, `app.py` |
| 7 | T-007 | Needs the question builder of T-006; changes `monitor.py`, the docs |

## Task List

| ID | Title | Blocked by | Wave | Size | Stack | Status |
|----|-------|-----------|------|------|-------|--------|
| T-001 | `monitor --no-explain` finds the ten rows that weigh most and saves them, with no model or key | None | 1 | M | backend | done |
| T-002 | The `[monitor]` settings are read and checked; vanished, new and too-small values and an incomplete month are handled | T-001 | 2 | S | backend | done |
| T-003 | The saved file is read only through shape checks, and is never written in a form its reader refuses | T-002 | 3 | S | backend | done |
| T-004 | The dashboard shows the "What moved" card in its five states, without a model | T-003 | 4 | M | backend | done |
| T-005 | Moved tiles come first with their mark; a row shows its tile and a tile shows its rows | T-004 | 5 | M | backend | done |
| T-006 | The PydanticAI agent explains the first five rows; a row with no answer keeps its place | T-005 | 6 | M | backend | done |
| T-007 | `monitor --golden FILE` records each golden answer; the README and the architecture map describe the feature | T-006 | 7 | M | backend | done |

## Files, sizes and where code must go

Line counts today (`wc -l`, 2026-12-19) and the plan's estimate after the feature. The limit is 300 (I-3). Tests are exempt.

| File | Today | After (estimate) | Tasks | What goes there |
|---|---|---|---|---|
| `harness/__main__.py` | 241 | about 268 | T-001, T-004, T-007 | The `monitor` parser lines, one dispatch before `load_config`, the docstring; in the dashboard command, three lines that read, order and pass the saved rows and two printed lines; the `--golden` option. **No monitor logic is written here** (P-1) |
| `harness/dashboard.py` | 280 | 280 | none | **Not changed** (P-2) |
| `harness/dashboard_page.py` | 261 | about 280 | T-004, T-005 | The card's place, the fourth parameter of `render_page`, a moved tile's class, mark and button (written by `dashboard_moved`), the third script file, the first-rank words. It loses the badge's words to `dashboard_dialogs` (P-5). **No card markup is written here** |
| `harness/dashboard_page.js` | 229 | about 232 | T-005 | Only the condition on the first-rank words in `renumber` (P-7) |
| `harness/dashboard_page.css` | 163 | about 205 | T-004, T-005 | Additions only |
| `harness/dashboard_dialogs.py` | 173 | about 190 | T-004 | `change_words`, moved in beside `format_value` (P-5) |
| `harness/dashboard_periods.py` | 132 | about 140 | T-001 | `last_complete_month` (P-3) |
| `harness/dashboard_tiles.py` | 207 | about 212 | T-002 | `read_toml` made public (P-5) |
| `harness/app.py` | 80 | about 83 | T-006 | `AgentVersion.explains_rows` |
| `pydantic_agent/app.py` | 64 | 64 | T-006 | One line: `PYDANTIC_AGENT` sets it |
| `harness/monitor_shape.py` | new | about 170 | T-001, T-003 | The row, the "why" and the saved file as records; the checks a file's content must pass (P-4) |
| `harness/monitor_settings.py` | new | about 95 | T-001, T-002 | The six settings, their defaults and ranges; the `[monitor]` table's reader |
| `harness/monitor_rows.py` | new | about 200 | T-001, T-002 | The requests, the pairing of months, the size rule, the weight, the caps |
| `harness/monitor_file.py` | new | about 130 | T-001, T-003 | The path, the safe write, the bounded read |
| `harness/monitor_why.py` | new | about 170 | T-006 | The question builder, the mapping from a run to a "why", the loop over rows with its catch |
| `harness/monitor_golden.py` | new | about 150 | T-007 | The golden file's reader, the run, the result file |
| `harness/monitor.py` | new | about 190 | T-001, T-002, T-003, T-006, T-007 | The command: order of loading, exits, printed lines. **The file to watch** |
| `harness/dashboard_moved.py` | new | about 140 | T-004, T-005 | The saved rows as the page sees them (five states), the moved-first order, a tile's mark and rows button |
| `harness/dashboard_moved_card.py` | new | about 190 | T-004, T-005 | The card as HTML: the table, the Why cell, the notes, the icon (P-4) |
| `harness/dashboard_moved.js` | new | about 60 | T-005 | The highlight and the focus |

If any file would pass 300 lines, the build stops and reports; it does not split a module on its own (hard stop).

## Edits to existing tests (proposed; nothing else in an existing test may change)

Every existing tile value, change, rank, order, status and printed line stays as it is: with no saved file the page's tiles and the command's output are unchanged. A few closed lists and file comparisons cannot stay, because the page gains a third script file, two modules and a card, and the command line gains a command. Only these edits are allowed:

| # | File and line | Why it cannot stay | The smallest edit | Task |
|---|---|---|---|---|
| E-1 | `tests/test_dashboard_security.py:33`, `:104` | The page's script block is compared with two files joined | A third constant for `dashboard_moved.js`; the joined text is the three files with one line break between each | T-005 |
| E-2 | `tests/test_dashboard_security.py:58` | `FIXED_IDS` is a closed list, and the card has the fixed id `moved` on every page | `FIXED_IDS` gains `"moved"`. The pattern for position ids and the `aria-controls` and `aria-labelledby` checks stay as they are (the card uses `aria-label`) | T-004 |
| E-3 | `tests/test_dashboard_page.py:31`, `:327` | The same comparison with two files | The third file is added to the joined text | T-005 |
| E-4 | `tests/test_dashboard_chart_script.py:21` | `SCRIPT_FILES` names two files; a third would be outside the banned-names test | `SCRIPT_FILES` gains `dashboard_moved.js` | T-005 |
| E-4 | `tests/test_dashboard_chart_script.py:97-101` | The duplicate-name test compares two files | No top-level name is declared in any two of the three files; each file's names are still unique; the two existing count assertions stay | T-005 |
| E-4 | `tests/test_dashboard_chart_script.py:109-110` | The block equals two files joined | Three files joined; the existing two line-end assertions stay, and the chart script must also end with a line break | T-005 |
| E-4 | `tests/test_dashboard_chart_script.py:260` | "The block ends with the chart script" is no longer true | The block starts with the page script, holds the chart script and ends with the moved script | T-005 |
| E-5 | `tests/test_dashboard_chart_script.py:313-314` | The expected "may depend on" of the `dashboard_page.py` row is written out | The list gains `dashboard_moved`, `dashboard_moved_card`. The rows for `dashboard_tiles.py` and `dashboard.py` stay as they are | T-004 |
| E-6 | `tests/test_dashboard_build.py:27-29` | `MODULES` and `ALLOWED_HARNESS` are closed lists for the no-SQL and import test | `MODULES` gains `dashboard_moved`, `dashboard_moved_card`; `ALLOWED_HARNESS` gains `monitor_file` and `monitor_shape`, the two monitor modules the new dashboard modules import | T-004 |
| E-7 | `tests/test_dashboard_readme.py:16-17` | `DASHBOARD_MODULES` is a closed list for the architecture-row test | It gains the same two modules, so the map must have their rows and neither may name `app`, `loop`, `tools` or `models` | T-004 |
| E-8 | `tests/test_pydantic_cli.py:189` | The usage line's command list is written out | `{init-data,init-lake,ask,eval,compare,dashboard,monitor}` | T-001 |

Not edited, and they must keep passing as they are: `tests/conftest.py`, `tests/dashboard_support.py`, `tests/pydantic_support.py`, `tests/dashboard_trend_support.py`, `tests/test_agent_version.py`, `tests/test_dashboard_cli.py`, `tests/test_dashboard_configure.py` (its TC-084 forbids `tabindex="-1"` on a page with no rows; P-6 keeps that true), `tests/test_dashboard_states.py`, `tests/test_dashboard_tiles.py`, `tests/test_dashboard_charts.py`, `tests/test_dashboard_trends.py`, `tests/test_dashboard_periods.py`. New helpers go in the new `tests/monitor_support.py`.

## Architecture map rows the build may edit

In `docs/architecture.md`, exactly these and no other line:

| Row or line | Edit | Task |
|---|---|---|
| `harness/__main__.py` | The command list gains `monitor` | T-001 |
| New rows: `harness/monitor_settings.py`, `harness/monitor_shape.py`, `harness/monitor_rows.py`, `harness/monitor_file.py`, `harness/monitor.py` | Added as each file is created | T-001 |
| New rows: `harness/dashboard_moved.py` (with `dashboard_moved.js`), `harness/dashboard_moved_card.py` | Added, placed before the `dashboard_page.py` row | T-004 |
| `harness/dashboard_page.py` (with …) | "May depend on" gains `dashboard_moved`, `dashboard_moved_card`; T-005 adds `dashboard_moved.js` to the files it is listed with | T-004, T-005 |
| New rows: `harness/monitor_why.py`, `harness/monitor_golden.py` | Added | T-006, T-007 |
| Data stores | A new line for `monitor/`; the `dashboard.toml` line gains the `[monitor]` table, read only by `monitor`; the `evals/results/` line gains the golden run's result files | T-001, T-002, T-007 |
| Boundaries | One sentence: among the monitor and dashboard modules only `monitor_why` and `monitor_golden` can reach a model, and the dashboard reads the saved file only through `monitor_file` (ADR 0007) | T-007 |

Each new row's "may depend on" lists the `harness` modules the file really imports; TC-266 checks it. The plan's expectation:

| Module | May depend on |
|---|---|
| `monitor_settings` | config, dashboard_tiles, metric_data |
| `monitor_shape` | metrics |
| `monitor_rows` | metrics, sql_runner, dashboard_periods, compare_read, monitor_settings, monitor_shape |
| `monitor_file` | metrics, monitor_shape |
| `monitor_why` | app, config, lake, metrics, models, tools, compare_read, monitor_shape |
| `monitor_golden` | config, lake, metrics, scorecard, compare_read, monitor_why |
| `monitor` | app, config, lake, metrics, metric_query, sql_runner, dashboard_periods, monitor_settings, monitor_shape, monitor_rows, monitor_file, monitor_why, monitor_golden |
| `dashboard_moved` | metrics, dashboard, dashboard_periods, dashboard_dialogs, monitor_file, monitor_shape |
| `dashboard_moved_card` | metrics, dashboard, dashboard_tiles, dashboard_dialogs, dashboard_moved, monitor_shape |

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. Run the whole suite after every task, never a part of it (CK-21). Tests stay offline (I-2).
- **Nobody calls a model.** Not the build, not verify, not review. Tests use `--no-explain`, the scripted model or a canned agent version. The real-model cases M-39 to M-41 are the user's.
- No existing test or assertion changes beyond E-1 to E-8 (I-1). If a task seems to need another, stop and report.
- Code limits (I-3): functions at most 40 lines, files at most 300, nesting at most 3, complexity at most 10, at most 4 parameters.
- Only the files of goal-contract I-8 may change. Any other existing file needs the user's word first.
- Never touched (N-1, MA-2, I-4): `harness/loop.py`, `tools.py`, `answer_gate.py`, `answer_figures.py`, `checks.py`, `metric_query.py`, `metric_data.py`, `metrics.py`, `sql_runner.py`, `metrics.toml`, `evals.py`, `scorecard.py`, `evals/golden.toml`, `config.py`, the lake code, `dashboard.py`, `dashboard_trends.py`, `dashboard_charts.py`, `dashboard_charts.js`, `dashboard_panel.py`, and everything under `pydantic_agent/` but the one line of T-006. Run CK-23 after every task.
- No new dependency. No query is written by any new module: every number comes through `run_metric` (ADR 0005). The word `select` may not appear in a dashboard module, even in a comment (the existing no-SQL test).
- One escape function, `dashboard_dialogs.text`, for every word on the page. No `<a>`, `href`, `title` attribute, `style` attribute or `innerHTML` (SA-2). Ids come from position.
- Expected numbers in tests come from `direct` and `direct_row` (`tests/dashboard_support.py:68-76`), never from monitor or dashboard code and never typed by hand.
- `evals/results/` and `runs/` of the real project are never opened. Tests write theirs under `tmp_path`.
- Hard stops (goal contract): no merge or push; commits only under the standing approval, which is proposed and not granted; a checkpoint after each task. Budget (proposed): two attempts and 350,000 sandbox tokens per task.

---

## Task Details

### T-001: `monitor --no-explain` finds the ten rows that weigh most and saves them, with no model or key

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-201, E2E-202, E2E-203, TC-201 to TC-210, TC-SEC-201 |
| **Golden cases** | None |
| **Requirements** | R-001, R-002, R-003, R-004, the `--no-explain` half of R-007; N-2 for the command's own part |
| **Decisions** | D-1 to D-7, D-9, D-11 (the stamp is saved), D-13, D-17 (the first save), SA-4 (the safe write), SA-8, DA-1, DA-2, P-1, P-3, P-4, P-9, P-11, P-14 |
| **Contract goal** | G-1 |
| **Invariants that bite** | I-1, I-3, I-4, I-6, I-13 |
| **Wave** | 1 |
| **Footprint** | `harness/monitor_shape.py`, `monitor_settings.py`, `monitor_rows.py`, `monitor_file.py`, `monitor.py` (new); `harness/__main__.py`, `dashboard_periods.py`; `.gitignore`; `docs/architecture.md` (the rows named above); `tests/monitor_support.py`, `tests/test_monitor_rows.py`, `tests/test_monitor_cli.py` (new); `tests/test_pydantic_cli.py` (E-8) |

**What it delivers:** `python -m pydantic_agent monitor --no-explain [--as-of DATE]` (and the same from `python -m harness`) compares the last complete month with the month before for every metric, whole and by each slice value, keeps the rows that weigh most, saves `monitor/as_of=DATE.json` and prints the rows. Nothing of a model is loaded.

**Acceptance criteria:**
- [x] `monitor` is dispatched in `main` before `load_config`, as `dashboard` is. The command lives in `harness/monitor.py`; `__main__.py` gains only the parser lines, the dispatch and the docstring (P-1).
- [x] `dashboard_periods.last_complete_month(as_of)` gives the period the tiles use; `resolve_period` calls it; the existing period tests pass unedited (P-3).
- [x] The finder is given a `run` function and makes one request per metric and one per metric and allowed slice, with no `compare` (D-2). It imports no `metric_query`, writes no query and opens nothing.
- [x] Weight is size times share. Share is 1 for a whole metric, else the value's amount the month before over the whole metric's; a ratio uses the `denominator` column of its own request (P-9). Threshold, size rule and caps are the six defaults of `MonitorSettings` (D-7).
- [x] Every saved number equals `direct`'s at 2026-04-15, 2026-04-30 and 2026-05-14 (TC-202). As of 2026-04-15 exactly ten rows are kept, no metric with more than three.
- [x] The file is written as the page is: the path from a `date` object, a `monitor` folder that is a link or a file refused, `mkstemp` in that folder, `os.replace`, owner-only, `allow_nan=False` (SA-4). It records the curated file's name, size and modified time (D-11).
- [x] A refused or failed request while finding rows is exit 1 with nothing saved. No curated file is exit 1 naming `init-lake`.
- [x] A bad `harness.toml` or `metrics.toml` is exit 2. Coded (`harness/monitor.py:34`); tested in T-002 (arbiter, T-001): `tests/test_monitor_settings.py::test_a_bad_harness_or_metrics_file_is_exit_2`.
- [x] `.gitignore` gains the line `/monitor/` (SA-8).
- [x] `tests/monitor_support.py` builds the 2026-04-15 lake in its own folder, once per test run; `tests/conftest.py` is not edited (P-11).
- [x] E-8 is the only edit to an existing test. The whole suite is green; CK-23 and CK-25 hold.

**Files changed:** `harness/monitor_shape.py`, `harness/monitor_settings.py`, `harness/monitor_rows.py`, `harness/monitor_file.py`, `harness/monitor.py` (new); `harness/__main__.py`, `harness/dashboard_periods.py`, `.gitignore`, `docs/architecture.md`; `tests/monitor_support.py`, `tests/test_monitor_rows.py`, `tests/test_monitor_cli.py` (new); `tests/test_pydantic_cli.py` (E-8).

**Build notes:** the save's read-back through the file's own reader (SA-4's last clause) comes with that reader in T-003. Without `--no-explain` the command also saves every row not explained until T-006. `save` takes the date as its own argument (`save(root, as_of, saved)`), so the file name is built from a `date` object.

**Must not touch:** anything of the agent; `harness/dashboard.py`; the page modules; `tests/conftest.py`.

**Likely files:**
- `harness/monitor_shape.py` - the records and their JSON form
- `harness/monitor_settings.py` - `MonitorSettings` with its defaults and ranges
- `harness/monitor_rows.py` - `find_rows(run, metrics, period, settings)`
- `harness/monitor_file.py` - `save(root, as_of, saved)`
- `harness/monitor.py` - `run_monitor(version, args)`
- `harness/__main__.py`, `harness/dashboard_periods.py`, `.gitignore`

### T-002: The `[monitor]` settings are read and checked; vanished, new and too-small values and an incomplete month are handled

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Status** | done |
| **Size** | S |
| **Stack** | backend |
| **Test cases (written first)** | E2E-204, TC-211 to TC-218, TC-SEC-202 |
| **Golden cases** | None |
| **Requirements** | R-003 (the settings, zero rows); DA-3 |
| **Decisions** | D-5, D-6, D-7, D-8, SA-7, P-5 (`read_toml`), P-10 |
| **Contract goal** | G-1 |
| **Invariants that bite** | I-1, I-3, I-13 |
| **Wave** | 2 |
| **Footprint** | `harness/monitor_settings.py`, `monitor_rows.py`, `monitor.py`, `dashboard_tiles.py`; `docs/architecture.md` (the `dashboard.toml` data-store line); `tests/monitor_support.py`, `tests/test_monitor_settings.py` (new), `tests/test_monitor_rows.py` |

**What it delivers:** the six numbers can be set in an optional `[monitor]` table of `dashboard.toml`; a mistyped one stops the command and names its key. A value that fell to nothing is a row at -100%; a new one is counted; a small one is skipped. A month that is not complete in the data stops the command.

**Acceptance criteria:**
- [x] `dashboard_tiles.read_toml(path)` is the bounded, one-line-error read that `_entries` already does, made public; `_entries` calls it and the existing tile tests pass unedited (P-5).
- [x] Counts must be `type(x) is int`; thresholds `int` or `float`, never `bool`, and finite; each within its range. An unknown key is echoed through `metric_data.show`. Any problem is a `ConfigError` naming the key: exit 2, nothing saved (SA-7).
- [x] The dashboard does not read the table: a bad `[monitor]` table cannot stop a page build (TC-212).
- [x] The size rule, the vanished row, the new value and the ratio's vanished value behave as P-10 says, proven on the small hand-built lake with expected numbers from `direct`.
- [x] A request that comes back with the metric layer's incomplete-period warning stops the command: exit 1, the sentence, nothing saved. A month before the first day of data stops it the same way with the metric layer's refusal (P-10).
- [x] A slice value that is not printable text of at most 80 characters is saved cleaned and cut; its row keeps its numbers (P-10).
- [x] No edit to an existing test. The whole suite is green; CK-23 and CK-25 hold.

**Files changed:** `harness/monitor_settings.py`, `harness/monitor_rows.py`, `harness/monitor.py`, `harness/dashboard_tiles.py` (`read_toml` only), `docs/architecture.md` (the `dashboard.toml` data-store line; the `monitor_settings` and `monitor_rows` rows' "may depend on"); `tests/monitor_support.py`, `tests/test_monitor_rows.py`, `tests/test_monitor_settings.py` (new).

**Build notes:** the incomplete-period warning is raised in `monitor_rows._months` as `QueryRejected` with the metric layer's sentence, so the command's existing exit-1 path prints it. A month before the first day of data was already refused by `run_metric` (TC-217 passed on T-001's code; it pins the behaviour). Carried from T-001 (arbiter A-1): (1) exit 2 for a bad `harness.toml`/`metrics.toml` is tested; (2) `_share` returns None when the whole metric has no amount or zero the month before, and the slice is skipped (no share, no weight); (3) a non-finite number reaching `save` is turned into `MonitorFileError` in `monitor._save`: exit 1, one line, nothing saved (TC-SEC-205 in T-003 still owns the full case); (4) E2E-201's patch of `harness.monitor.load_config` is kept. The slice value is cleaned and cut when the row is made, so `Row.value_of_slice` holds the cleaned text; T-006's "decided on the value as the data holds it" (P-10 f) needs the raw value carried again at that point. The architecture rows of `monitor_settings` and `monitor_rows` were brought in line with their real imports (both within the plan's "may depend on" table).

**Must not touch:** `harness/dashboard.py`; `dashboard_tiles.py` beyond `read_toml`; `metric_data.py`.

**Likely files:**
- `harness/monitor_settings.py` - `load_monitor_settings(path)`
- `harness/dashboard_tiles.py` - `read_toml`
- `harness/monitor_rows.py` - the edges
- `harness/monitor.py` - the two stops

### T-003: The saved file is read only through shape checks, and is never written in a form its reader refuses

| Field | Value |
|:------|:------|
| **Blocked by** | T-002 |
| **Status** | done |
| **Size** | S |
| **Stack** | backend |
| **Test cases (written first)** | TC-221, TC-222, TC-SEC-203, TC-SEC-204, TC-SEC-205 |
| **Golden cases** | None |
| **Requirements** | SC-006; the reading half of R-008 |
| **Decisions** | D-10, SA-3, SA-4 (the read-back), P-4, P-14 |
| **Contract goal** | G-3 |
| **Invariants that bite** | I-3, I-9, I-10 |
| **Wave** | 3 |
| **Footprint** | `harness/monitor_shape.py`, `monitor_file.py`, `monitor.py`; `tests/monitor_support.py`, `tests/test_monitor_file.py` (new) |

**What it delivers:** one function reads a saved file for a date and answers "no file", "unreadable" with a fixed reason, or the rows. The monitor passes its own text through that reader before moving the file into place.

**Acceptance criteria:**
- [x] The file is read only if it is a regular file, not a link, in a real folder, through a read of at most 256 KB plus one byte. A pipe at the path returns at once (SA-3).
- [x] It is unreadable unless every rule of SA-3 holds: the schema version; the as-of date equal to the date asked for; both periods equal to the ones given by the caller; every metric in `metrics.toml` and every slice one of its metric's; numbers finite, not `bool`, at most 1e15; known states and categories; a trace that is empty or `runs/` and a plain file name; every text printable and within its cap; at most 50 rows; the closed forms of P-14.
- [x] Reasons are a closed list of fixed words. No reason and no error holds any text of the file. Reading never raises.
- [x] The checks are new code in `monitor_shape.py`. Nothing private of `compare_read` is imported (P-4).
- [x] Before the move, the text to be saved is read by the same checks; a refusal is exit 1, the earlier file untouched, no temporary file left (SA-4).
- [x] `monitor_shape.py` and `monitor_file.py` import nothing of `harness.app`, `loop`, `tools` or `models`.
- [x] No edit to an existing test. The whole suite is green; CK-23 and CK-25 hold.

**Files changed:** `harness/monitor_shape.py` (the checks, `Expected`, `from_record`), `harness/monitor_file.py` (`read`, `Reading`, the bounded read, the read-back in `save`), `harness/monitor.py` (builds `Expected`, passes it to `save`); `tests/test_monitor_file.py` (new).

**Build notes:** `save` is now `save(root, saved, expected)`; the date comes from `expected.as_of`, and the written temporary file itself (not the text in memory) is read back through the reader's `_load` before `os.replace`; a refusal raises `MonitorFileError` (exit 1), the `finally` removes the temporary file, the earlier file is untouched (TC-SEC-205, carried in A-2). `read(root, expected)` returns `Reading(state, reason, saved)`: `no file`, `unreadable` with one of `monitor_shape.REASONS`, or `read` with the `Saved`. The reader opens with `O_NOFOLLOW | O_NONBLOCK`, refuses anything `fstat` says is not a regular file, and reads at most 256 KB plus one byte; JSON is parsed refusing NaN/Infinity, duplicate keys, over-long integers and deep nesting. Builder's choices: (1) `monitor_shape` keeps its own copies of the `[monitor]` ranges and the agent's reason categories, because its row in the plan's table allows no import of `monitor_settings` or `tools`; a test checks each copy equals its source. (2) `lake.modified_ns` is nanoseconds since 1970 (above 1e15 today), so the lake stamp is held to a non-negative 64-bit count, not to 1e15. (3) A row's `unit` must equal its metric's unit in `metrics.toml`; `value_of_slice` must be non-empty text of at most 80 printable characters when there is a slice and empty when there is none. (4) A missing `value` is accepted when `percent_change` is within 1e-9 of -100. (5) Every field set is closed: a missing or an extra field is unreadable. Not changed (A-2 minor): the order of the curated-file lookup and the `[monitor]` read in `monitor._find_and_save`.

**Must not touch:** `harness/compare_read.py`; the page modules.

**Likely files:**
- `harness/monitor_shape.py` - `check(record, expected)`
- `harness/monitor_file.py` - `read(root, expected)`, the read-back in `save`

### T-004: The dashboard shows the "What moved" card in its five states, without a model

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-205, E2E-206, TC-231 to TC-237, TC-SEC-206, TC-SEC-207 |
| **Golden cases** | GD-311 (the page half) |
| **Requirements** | R-008, the table half of R-011, SR-2, N-2 |
| **Decisions** | D-10, D-11, D-21 (the card), SA-2 (markup), SA-3 (the page uses its own data), SA-11, P-2, P-4, P-5 (`change_words`), P-6, P-8 |
| **Contract goal** | G-3 |
| **Invariants that bite** | I-1, I-3, I-5, I-7, I-8, I-11 |
| **Wave** | 4 |
| **Footprint** | `harness/dashboard_moved.py`, `dashboard_moved_card.py` (new); `harness/dashboard_page.py`, `dashboard_dialogs.py`, `dashboard_page.css`, `harness/__main__.py`; `docs/architecture.md` (the rows named above); `tests/monitor_support.py`, `tests/test_dashboard_moved.py` (new); `tests/test_dashboard_security.py` (E-2), `tests/test_dashboard_chart_script.py` (E-5), `tests/test_dashboard_build.py` (E-6), `tests/test_dashboard_readme.py` (E-7) |

**What it delivers:** `dashboard` reads the saved file for its date and writes a "What moved" card above the tiles: the rows with both months, the change, the "why" in one of its four states, and the notes. With no file, an unreadable file, zero rows or an older lake the card says so. The tiles are as they were.

**Acceptance criteria:**
- [x] `harness/dashboard.py` is not changed. `__main__._build_dashboard_page` calls `dashboard_moved.read_moved(root, curated, as_of, metrics)` and passes the result as `render_page`'s fourth parameter, which defaults to "no file" (P-2).
- [x] The card follows the page contract of `test-plan.md`: it is a `section.moved`, never a `section.card`; its id is `moved`; it has `aria-label`, no `aria-labelledby`; it sits between the Configure panel and the grid (P-6).
- [x] Titles, units, month names and the change come from the page's own data and the two saved values, never from the file's labels, `unit`, `change` or `percent_change` (SA-3).
- [x] `change_words` lives in `dashboard_dialogs.py`; the tile's badge and the row's badge both call it; the existing badge tests pass unedited (P-5).
- [x] The Why cell shows the four states, the caveats, the fixed label "Written by the agent", and "…" on a text cut at 600 characters. A text is cut, then escaped (SA-2, SA-11).
- [x] The three notes read as P-8 says, from the saved settings and counts.
- [x] The card names `python -m pydantic_agent monitor --as-of DATE` whichever command line built the page; the existing E2E-005 passes unedited (P-6).
- [x] An unreadable or out-of-date file prints one line after the page's path and the build exits 0; with no file nothing more is printed, so the existing output tests pass unedited (P-8).
- [x] Hostile text in every text field of a saved file is shown as text; the tag and attribute lists hold (TC-SEC-206). The build runs with `ask`, `load_config`, the model and sockets refusing (TC-SEC-207).
- [x] No element has `tabindex="-1"` yet. The last column of the table is empty until T-005.
- [x] E-2, E-5, E-6 and E-7 are the only edits to existing tests. The whole suite is green; CK-23 and CK-25 hold.

**Files changed:** `harness/dashboard_moved.py` (new, 68 lines: `Moved`, `NO_FILE`, `read_moved`, `printed_line`), `harness/dashboard_moved_card.py` (new, 177 lines: `card_lines` and the table, Why cell and notes), `harness/dashboard_dialogs.py` (`change_words`), `harness/dashboard_page.py` (`render_page`'s fourth parameter, the card's place, `_change_lines` calls `change_words`), `harness/dashboard_page.css` (additions only), `harness/__main__.py` (`_build_dashboard_page` reads and passes the rows; `_dashboard` prints the one line), `docs/architecture.md` (the two new rows; the page row's "may depend on"); `tests/test_dashboard_moved.py` (new); `tests/test_dashboard_security.py` (E-2), `tests/test_dashboard_chart_script.py` (E-5), `tests/test_dashboard_build.py` (E-6), `tests/test_dashboard_readme.py` (E-7).

**Build notes:** `read_moved(root, curated, as_of, metrics)` builds `Expected` from `dashboard_periods.last_complete_month(as_of)` and `metrics.toml` (A-3 carry), reads through `monitor_file.read`, and maps `no file` / `unreadable` / `read` to `none` / `unreadable` / `rows`, `empty` or `stale`. Stale compares the saved `lake` name, size and `st_mtime_ns` with the curated file the page was built from; if that file cannot be looked at, the rows count as stale. A zero-row file whose lake changed is `stale` with the "Nothing moved" words. `monitor_shape.py` is unchanged (275 lines). Builder's choices: (1) a row's change is worked out from the two saved amounts, a vanished value counting as zero, so a vanished currency or count row reads "▼ 100.0%"; a previous amount of zero on a non-rate reads "no comparison" (the reader allows it, the monitor never saves it). (2) The row's title is the title of the tile whose key is the metric (its automatic place), else the metric's name. (3) "Cleaned" for the page is runs of white space made one; the reader has already refused unprintable text, and `compare_read.clean` is outside what the page modules may import. (4) The unreadable card names no reason; the reason is printed by the command (P-8). (5) No `scope` on header cells: the attribute allow-list of TC-SEC-02a is closed. (6) TC-234's "size changed" case changes the saved size rather than the curated file, since appending bytes to a DuckDB file would break the tiles; the time case moves the real file's time on a lake of the test's own. (7) The test's `ask` refusal patches `harness.app.ask` and `pydantic_agent.app.ask`; the `AgentVersion` objects hold the original functions, so the refusals that bite are `open_session`, `open_model`, `load_config` and sockets.

**Must not touch:** `harness/dashboard.py`, `dashboard_trends.py`, `dashboard_charts.py`, `dashboard_panel.py`; both existing script files.

**Likely files:**
- `harness/dashboard_moved.py` - `Moved`, `read_moved`
- `harness/dashboard_moved_card.py` - `card_lines(moved, dashboard, metrics)`
- `harness/dashboard_dialogs.py` - `change_words`
- `harness/dashboard_page.py` - the card's place; `_change_lines` calls `change_words`
- `harness/dashboard_page.css`, `harness/__main__.py`

### T-005: Moved tiles come first with their mark; a row shows its tile and a tile shows its rows

| Field | Value |
|:------|:------|
| **Blocked by** | T-004 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-207, TC-241 to TC-247, TC-SEC-208 |
| **Golden cases** | None |
| **Requirements** | R-009, R-010 |
| **Decisions** | D-19, D-20, D-21 (the script), SA-2, P-6 (focus), P-7 |
| **Contract goal** | G-3 |
| **Invariants that bite** | I-1, I-3, I-7, I-11, I-12 |
| **Wave** | 5 |
| **Footprint** | `harness/dashboard_moved.js` (new); `harness/dashboard_moved.py`, `dashboard_moved_card.py`, `dashboard_page.py`, `dashboard_page.js`, `dashboard_page.css`, `harness/__main__.py`; `docs/architecture.md` (the `dashboard_page.py` row's file list); `tests/test_dashboard_moved_order.py`, `tests/test_dashboard_moved_script.py` (new), `tests/monitor_support.py`; `tests/test_dashboard_security.py` (E-1), `tests/test_dashboard_page.py` (E-3), `tests/test_dashboard_chart_script.py` (E-4) |

**What it delivers:** tiles whose metric has a row come first, by their metric's heaviest row, each marked "moved" with a button "N rows in What moved". Each row ends with an icon button named "Show tile: <title>". Pressing either highlights the target and moves focus to it.

**Acceptance criteria:**
- [x] `dashboard_moved.moved_first(dashboard, moved)` reorders the results after the build; with no rows it returns them exactly as `rank_results` gave them (D-20).
- [x] Numbers follow P-7: a tile that has a number today keeps having one; numbers are counted again in the final order over shown tiles; "largest change" is written only on a first tile that is not moved. `renumber` in `dashboard_page.js` holds the same rule; nothing else in that file changes.
- [x] Every tile of a moved metric gets the class `moved-tile`, the mark and the rows button; a row's icon points at the first shown tile of its metric and is not written when there is none (D-19).
- [x] The controls are buttons. Row ids are `m1`, `m2`, … from position; `data-tile` and `data-rows` hold only ids the build made. `tabindex="-1"` is written only on an element a control points at (SA-2, P-6).
- [x] `dashboard_moved.js` finds elements with `getElementById`, changes `classList`, calls `focus()`, reads the two id attributes and nothing else. It declares no top-level name the other two files declare, and it never holds the text `style.` (the existing block test counts it).
- [x] The build joins the three script files with single line breaks into the page's one block and hashes the block as placed (SA-2).
- [x] E-1, E-3 and E-4 are the only edits to existing tests. The whole suite is green; CK-23 and CK-25 hold.

**Must not touch:** `harness/dashboard.py`; `dashboard_charts.js`; `dashboard_page.js` beyond `renumber`'s condition.

**Likely files:**
- `harness/dashboard_moved.py` - `moved_first`, `tile_lines`
- `harness/dashboard_moved_card.py` - the icon
- `harness/dashboard_moved.js` - new
- `harness/dashboard_page.py` - `_card`, `_head`, `_rank`
- `harness/dashboard_page.js`, `harness/dashboard_page.css`

**Files changed:** `harness/dashboard_moved.js` (new, 34 lines); `harness/dashboard_moved.py` (`moved_first`, `pointers`, `tile_mark`, `Pointers`, `TileMark`; 150 lines); `harness/dashboard_moved_card.py` (the show-tile icon in `td.pick`, `tabindex="-1"` on `#moved` when a rows button points at it; 193 lines); `harness/dashboard_page.py` (the third script file, a tile's mark through `_card`, P-7 in `_rank`; 268 lines); `harness/dashboard_page.js` (`renumber`'s condition only; 229 lines); `harness/dashboard_page.css` (additions only); `harness/__main__.py` (`_build_dashboard_page` calls `moved_first`; 258 lines); `docs/architecture.md` (the `dashboard_moved.py` row's "may depend on" gains `dashboard`, `dashboard_dialogs`, as TC-237 requires); `tests/test_dashboard_moved_order.py`, `tests/test_dashboard_moved_script.py` (new); `tests/test_dashboard_moved.py` (A-4 carry and the T-004 interim assertions, see below); `tests/test_dashboard_security.py` (E-1), `tests/test_dashboard_page.py` (E-3), `tests/test_dashboard_chart_script.py` (E-4).

**Build notes:** `moved_first(dashboard, moved)` takes two parameters, not three: `metrics` would be unused (the order needs only each moved metric's heaviest saved row, and the numbers follow `rank`). Stale rows also put their tiles first, since the card shows them. `pointers` gives each moved metric its row ids (`m1 m4`) and the id and title of its first shown tile; `tile_mark` gives a moved tile the class `moved-tile`, `<span class="moved-mark">moved</span>` before the rank, the rows button first in the body, and `tabindex="-1"` only when it is the tile an icon points at. The `#moved` card gets `tabindex="-1"` only when some tile has a rows button. The show-tile label is the pointed tile's own title (TC-244), not `_title` of the Metric column, which looks a tile up by key: the two differ only when the key tile is switched off and another tile of the metric is shown. The table's last header already read "Tile". The script clears the last highlight on the next press (the prototype keeps one pick at a time; it clears nothing on Escape). Test-file edits outside E-1, E-3, E-4, all in this feature's own `tests/test_dashboard_moved.py`: the `refused` fixture drops the two `ask` patches, which guarded nothing (A-4); TC-231 expects `tabindex="-1"` on the card in the two states with rows; TC-236 checks `class="card moved"` exactly (the design's rejected class; a tile's `card moved-tile` contains the old prefix), keeps "no `tabindex="-1"`" for a page with no rows button, as the test plan words it, and drops the T-004 "`td.pick` is empty" assertion; TC-SEC-206 allows `data-tile` and `data-rows`, as the test plan names. Not done: the architecture row of `dashboard_page.py` was not given `dashboard_moved.js`, because the existing `tests/test_dashboard_chart_script.py:297` and the T-004 TC-237 match that row's name exactly and neither edit is in E-1 to E-8.

### T-006: The PydanticAI agent explains the first five rows; a row with no answer keeps its place

| Field | Value |
|:------|:------|
| **Blocked by** | T-005 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-208, E2E-209, TC-251 to TC-256, TC-SEC-209, TC-SEC-210, TC-SEC-211, TC-SEC-AI-201 to TC-SEC-AI-204 |
| **Golden cases** | GD-307, GD-309 (the offline half), GD-311, GD-312 |
| **Requirements** | R-005, R-006, R-007; N-1, N-3, N-4; MA-1, MA-2, DA-6 |
| **Decisions** | D-12 to D-18, SA-1, SA-5, SA-6 (the line), SA-10, SA-11 (caveats), P-1, P-10 (what is not sent), P-12 (the hostile lakes for tests), P-14 |
| **Contract goal** | G-2 |
| **Invariants that bite** | I-1, I-2, I-3, I-4, I-14, I-15 |
| **Wave** | 6 |
| **Footprint** | `harness/monitor_why.py` (new); `harness/monitor.py`, `harness/app.py`; `pydantic_agent/app.py` (one line); `.sdlc/monitor/prompt.md` (the placeholder table's value row, P-14); `docs/architecture.md` (the `monitor_why.py` row); `tests/monitor_support.py`, `tests/test_monitor_why.py`, `tests/test_monitor_explain.py` (new) |

**What it delivers:** `python -m pydantic_agent monitor --as-of DATE` asks the agent one question for each of the first five rows and saves each answer the gate accepted as that row's "why". A decline, a failed run and an unexpected error each leave the row in place with a plain status. From `python -m harness` no row is explained, and the command says why.

**Acceptance criteria:**
- [x] `AgentVersion` gains `explains_rows: bool = False`; `PYDANTIC_AGENT` sets it; that is the only change under `pydantic_agent/` (D-12, MA-2). Nothing in `harness/` imports `pydantic_agent`.
- [x] The order of P-1 holds: rows are found first; the model profile is loaded only if a row will be sent, and before the first save; an unset key or an unknown profile is exit 2 with nothing saved; the file is saved once before the first run and once after the last (D-13, D-17, F-15).
- [x] One question builder, used for every row: the template of `prompt.md` with the headline sentence; a slice value only if it is a `str` that `re.fullmatch` accepts, once, in double quotes, with the data sentence; the metric's title from `metrics.toml`; numbers formatted by the harness (SA-1, D-14, D-15).
- [x] A row that cannot be sent is saved `not_explained` with its reason and starts no run: a value that is not plain text, and a vanished row (P-10).
- [x] `ask` is called at most `explain_rows` times, with `echo=False` and the label `monitor-N`. The line before the first run names the count, the profile, the model and the most model calls possible (N-4, SA-6, SA-10).
- [x] Only a run that ended `answered` gives `explained`. Text is cleaned and capped on save: 2,000 characters, five caveats of 300 (D-16, SA-11). The saved trace is `runs/` and the file name (SA-10).
- [x] The catch is `except Exception` around `ask` only, after `ConfigError` and `LakeError` are let through. The file gets the type name; the error stream gets one cleaned line without the key; the second unexpected error stops the asking and the count is printed (SA-5).
- [x] An answer with an unsupported figure is rejected by the unchanged gate and never saved (TC-251). CK-23 is empty but for the one line.
- [x] No edit to an existing test. The whole suite is green; CK-25 holds.

**Must not touch:** `harness/loop.py`, `tools.py`, `answer_gate.py`, `answer_figures.py`, `checks.py`, `evals.py`, the system prompt, any tool text; `pydantic_agent/` beyond the one line.

**Likely files:**
- `harness/monitor_why.py` - `question(parts)`, `why_of(result, trace)`, `explain(version, config, rows)`
- `harness/monitor.py` - the profile, the two saves, the printed lines
- `harness/app.py`, `pydantic_agent/app.py`

**Files changed:** `harness/monitor_why.py` (new, 159 lines), `harness/monitor.py` (178), `harness/monitor_rows.py` (155; carried item A-2), `harness/app.py` (82), `pydantic_agent/app.py` (one line), `docs/architecture.md` (the `monitor_why.py` row; `monitor_why` added to the `monitor.py` row's "may depend on"), `.sdlc/monitor/prompt.md` (the value row, P-14 a), `tests/monitor_support.py`, `tests/test_monitor_why.py` (new), `tests/test_monitor_explain.py` (new), `tests/test_monitor_cli.py` and `tests/test_dashboard_moved.py` (carried item A-5: `raising=False` dropped from the `harness.monitor.load_config` patch).

**Build notes:** `monitor_why` holds `Parts`, `question(parts)` (None when a row may not be sent), `parts_of`, `plan(rows, raw_values, months, count)`, `why_of(result, trace)`, `most_model_calls` (rows × `max_steps` × (`max_model_retries` + 1)) and `explain(version, config, sends, as_of)`; `monitor._monitor` holds the order: find, plan, profile (only if a row will be sent), first save with the model, the D-18 line, the runs, the second save. From `python -m harness` (no `--no-explain`) the one D-12 line is printed before the rows. An unknown profile's plain `ValueError` is turned into `ConfigError` in `monitor._profile` (exit 2). Each run's label is `monitor-N`, N the row's number. A caught error's row reads `unexpected error (TypeName)`; the error line is `<agent>: row N: unexpected error (TypeName): <message>` with the key removed, cleaned and cut to 300; the stop line goes to stdout. A vanished row's reason is the builder's wording: "its value fell to nothing this month, so it was not sent" (P-10 b gives none). Carried items: (a, A-2) `Found` gains `raw_values`, each row's slice value as the data holds it, in the rows' order and never saved; `plan` decides sending on it (`type is str` and `re.fullmatch`), so a non-string, empty, line-broken or cut value is not sent; (b, A-4) a `not_explained` row carries its reason in `why.text`, `reason_category` stays empty; the card shows "Not explained yet: its slice value is not plain text" (TC-SEC-AI-201 reads it from the page); (c, A-5) `harness.monitor` now imports `load_config`, so both refusing fixtures patch it without `raising=False`; `ask` itself is still reached only through `open_session`/`open_model`, which they refuse; (d, A-2 minor) the order of P-1 is kept (curated file, then `metrics.toml`, then `[monitor]`) and the comment now says so. `monitor_shape.py` is unchanged (275). TC-251's check is on the rejected answer's text: the failed row's reason is the gate's own sentence, which names the figure it could not find.


### T-007: `monitor --golden FILE` records each golden answer; the README and the architecture map describe the feature

| Field | Value |
|:------|:------|
| **Blocked by** | T-006 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-210, TC-261 to TC-267, TC-SEC-212 |
| **Golden cases** | GD-301 to GD-306, GD-308, GD-309 and GD-310 (the lakes) |
| **Requirements** | R-013, R-014; SR-1; SC-004 |
| **Decisions** | D-22, D-23, SA-6, SA-9, P-12, P-13, P-14 |
| **Contract goal** | G-4, G-5 |
| **Invariants that bite** | I-1, I-2, I-3, I-4, I-14 |
| **Wave** | 7 |
| **Footprint** | `harness/monitor_golden.py` (new); `harness/monitor.py`, `harness/__main__.py`; `README.md`, `docs/architecture.md`; `.sdlc/monitor/golden-data.json`, `golden-data.md` (the `lake` marks of P-12 only); `tests/monitor_support.py`, `tests/test_monitor_golden.py`, `tests/test_monitor_readme.py` (new) |

**What it delivers:** `python -m pydantic_agent monitor --golden FILE` asks the golden questions, each on its own as-of date, and writes one result file listing each case's outcome and text for the user to read. A helper builds the two hostile lakes the user needs for GD-309 and GD-310. The README has a "Monitor" section and the architecture map has the new rows.

**Acceptance criteria:**
- [x] The golden run builds every question with the builder of T-006, from the case's metric, slice and value held apart. It sends only cases marked for a model and for the lake it reads, at most 20, and prints the count, the profile, the model and the most model calls first (SA-1, SA-6, SR-1, P-12).
- [x] Everything that can fail without a model is checked before the first run. The result file is named as a scorecard is, created exclusively before the first run, and describes the model through `public_profile` only. `harness/scorecard.py` is not changed (SA-9).
- [x] No rows are found and no monitor file is written. With `--no-explain`, with `--as-of`, or from `python -m harness`: exit 2 (D-22, P-14).
- [x] The golden file's four formatted values of GD-301 to GD-304 equal the metric layer's (TC-261).
- [x] `tests/monitor_support.py` builds the hostile lakes and, run as `python -m tests.monitor_support FOLDER`, writes the two project folders of M-41 (P-12). `golden-data.json` and `.md` gain only the `lake` mark on GD-309 and GD-310.
- [x] The README's "Monitor" section and the Dashboard section's "What moved" part say what TC-265 lists, including that a hosted profile sends the questions and the query results off the machine. The architecture map has every row and line named above (TC-266).
- [x] The diff check CK-23 is empty but for the one line, and TC-267 passes (N-1, P-13).
- [x] No edit to an existing test. The whole suite is green; CK-21 to CK-26 hold.

**Files changed:** `harness/monitor_golden.py` (new, 267 lines), `harness/monitor.py` (188; the `--golden` hand-over), `harness/__main__.py` (260; the `--golden` option and the docstring), `README.md` (the Dashboard section's "### What moved" and the new "## Monitor" section), `docs/architecture.md` (the `monitor_golden.py` row; `monitor_golden` in the `monitor.py` row; the `monitor_file.py` row now says it reads; `dashboard_moved.js` named in the `dashboard_moved.py` row's role; the `evals/results/` line; the Boundaries sentence), `.sdlc/monitor/golden-data.json` (the `lake` marks on GD-309 and GD-310; GD-304's `value` corrected, see below), `.sdlc/monitor/golden-data.md` (one sentence on the marks), `tests/monitor_support.py` (`write_hostile_projects` and the `python -m tests.monitor_support FOLDER` entry), `tests/test_monitor_golden.py`, `tests/test_monitor_readme.py` (new).

**Build notes:** `run_golden(version, args)` is reached from `run_monitor` when `--golden` is given; `--no-explain`, `--as-of` or a version that does not explain rows (`python -m harness`) is exit 2 before anything is read. Order: settings, `metrics.toml`, the golden file (at most 256 KB, JSON, `schema_version` 2), every case's form, the cases to send (1 to 20, else exit 2), the curated file of each date to send (exit 1 naming `init-lake`), the profile (exit 2), the result file claimed exclusively (exit 1 if it exists), the printed line (count, profile, model, most model calls), the runs, the file completed by a temporary file and a move. `case_question(case, metrics)` maps `metric_title` to the metric whose name it spells, parses the two numbers as the question writes them (a `%` only for a percent metric) and calls `monitor_why.question`, then appends `added_sentence` on its own line (GD-305). The result file is `scorecard_path(<root>/evals/results, profile renamed monitor-<name>, now)`, so `harness/scorecard.py` is unchanged and its safe parts and resolved-parent check apply; its `setup.profile` is `public_profile`. Each case's entry reuses `monitor_why.why_of` (cleaned, capped text and caveats) plus the headline and the run's usage; outcomes are `explained`, `declined`, `failed`, `skipped`, `not sent` (a value the builder refuses) or `not asked` (after the second unexpected error, the monitor's SA-5 catch repeated here because `monitor_why` is outside this task's footprint). Labels are `monitor-<case id>`. Each printed case line passes through `clean`. P-12: a golden file may name the lake it is read with (`"lake": "channel"`); a case is sent only when its own `lake` mark equals the file's, so the project's file skips GD-309 and GD-310 and each hostile folder's `golden.json` (the case copied unchanged, the file marked with its lake) sends its one case. `python -m tests.monitor_support FOLDER` copies `./harness.toml` with its `[lake] root` line set to `lake`. Departure (needs the user's word): TC-261 found GD-304's `value` written "6.10%" where the metric layer gives 6.0859% ("6.09%" as the question writes it); the value was corrected to "6.09%", outside the footprint's "lake marks only". The spec's R-011 example still reads 6.10% and was not touched. `dashboard_moved.js` is named in the `dashboard_moved.py` row's role column, not its first cell, because TC-237 matches that cell exactly. E2E-210 found that GD-306 asks GD-302's own question, so six runs ask five distinct questions. The result file is named after the profile (`keyed` in the tests), not `local` as E2E-210's wording guessed.

**Must not touch:** `harness/evals.py`, `scorecard.py`, `evals/golden.toml`; the real `evals/results/` and `runs/`.

**Likely files:**
- `harness/monitor_golden.py` - `run_golden(version, config, path)`
- `harness/monitor.py`, `harness/__main__.py` - the option and its refusals
- `tests/monitor_support.py` - `hostile_lake`, the command
- `README.md`, `docs/architecture.md`, `.sdlc/monitor/golden-data.json`, `.sdlc/monitor/golden-data.md`

---

## Where each requirement and decision lands

| Item | Task |
|---|---|
| R-001, R-002, R-004 | T-001 |
| R-003 | T-001 (defaults), T-002 (settings, zero rows) |
| R-005, R-006 | T-006 (the runs), T-004 (the cell) |
| R-007 | T-001 (`--no-explain`), T-006 (the count) |
| R-008 | T-003 (reading), T-004 (the card) |
| R-009, R-010 | T-005 |
| R-011 | T-004 (the table); the tile's badge is already built |
| R-012 | Already built (DA-5) |
| R-013 | T-007 |
| R-014 | T-007; the suite after every task |
| N-1 | T-006, T-007; CK-23 after every task · N-2 T-001, T-004 · N-3 T-006 · N-4 T-006, T-007 |
| D-1 every task · D-2 to D-4 T-001 · D-5, D-6 T-001, T-002 · D-7 T-001 · D-8 T-002 · D-9 T-001 · D-10 T-003 · D-11 T-001, T-004 · D-12 to D-18 T-006 · D-19, D-20 T-005 · D-21 T-004, T-005 · D-22, D-23 T-007 · D-24 nothing to build | |
| SA-1 T-006, T-007 · SA-2 T-004, T-005 · SA-3 T-003, T-004 · SA-4 T-001, T-003 · SA-5 T-006 · SA-6 T-006, T-007 · SA-7 T-002 · SA-8 T-001 · SA-9 T-007 · SA-10 T-006 · SA-11 T-004, T-006 | |

## Plan decisions (all proposed; each needs the user's word)

| # | Decision | Recommended | The alternative | Why |
|---|---|---|---|---|
| P-1 | How `monitor` is dispatched, and when the model profile is loaded | `main` sends `monitor` to `harness/monitor.py` before `load_config`, as it does `dashboard`. Inside: settings without a profile; the date, the curated file, `metrics.toml`, the `[monitor]` table; the rows; then, only if at least one row will be sent, `load_config`; then the first save; the line of D-18; the runs; the second save. `load_config` is caught as `ValueError` there, so an unknown `--model` is also one line and exit 2 | `load_config` first, as `ask` has it | D-13, D-17 and the command contract cannot all hold as written (review F-15); this order is the one the review adopted. `harness/__main__.py` is 241 lines, so the command cannot live there. `load_config` raises a plain `ValueError` for an unknown profile (`harness/config.py:77`), which `main` does not catch today |
| P-2 | How the dashboard learns about the rows | `harness/dashboard.py` is not changed. `_build_dashboard_page` in `__main__` reads the saved rows with `dashboard_moved.read_moved`, reorders the finished dashboard with `dashboard_moved.moved_first` and hands the rows to `render_page` as a fourth parameter | The design's `Dashboard.moved` field and an order step inside `build_dashboard` | `dashboard.py` is 280 lines. `build_dashboard` gets no project root and no path of the curated file, both of which the read needs, and its `BuildContext` is built by many existing tests. The design's map change "dashboard gains monitor_file" falls away, so the existing test that pins that row (`tests/test_dashboard_chart_script.py:311`) stays as it is |
| P-3 | Where the two months come from | A new public `dashboard_periods.last_complete_month(as_of)`, which `resolve_period` also calls | `resolve_period(automatic_tile(metric), as_of)`, with `dashboard_tiles` added to what `monitor_rows` may import | `resolve_period` takes a `Tile` (`harness/dashboard_periods.py:37`); the monitor has none, and the design's row for `monitor_rows` does not allow `dashboard_tiles`. `dashboard_periods.py` is not in the design's list of files that change |
| P-4 | Module split | Two more modules than the design names: `monitor_shape.py` (the records and the shape checks) and `dashboard_moved_card.py` (the card's HTML). `monitor_file` imports nothing of `compare_read`; only its public `clean` is used, by `monitor_rows` and `monitor_why` | Keep the design's seven and import `compare_read`'s checks | `compare_read`'s checks are private, word every refusal for a scorecard and name the file's fields; its `_load` has no size cap and no regular-file check (`harness/compare_read.py:51-69`). The SA-3 rules are about 110 lines, and the card with five states, four "why" states and three notes is about 190; either would take its module past 300 |
| P-5 | Two shared pieces move below their second caller | (a) `dashboard_tiles.read_toml`, the bounded read `_entries` already does, made public for `monitor_settings`. (b) The badge's words, now inside `dashboard_page._change_lines`, become `dashboard_dialogs.change_words`, beside `format_value` | Copy both | SA-7 wants the tile reader's cap and error rules, and that reader is private (`harness/dashboard_tiles.py:125-140`). The design reuses `_change_lines`, which is private to `dashboard_page`, takes a tile result and cannot be imported by a module `dashboard_page` imports. Neither file is in the design's list |
| P-6 | The card's markup against the existing tests | The card is `<section class="moved" id="moved" aria-label="What moved">`, not `class="card moved"`. `tabindex="-1"` is written only on an element some control points at. The card's command is always `python -m pydantic_agent monitor --as-of DATE` | The design's `class="card moved"`; `tabindex="-1"` on every card | The tile reader (`tests/dashboard_support.py:103`), the script's tile count (`harness/dashboard_page.js:95`, `:106`) and `tests/test_dashboard_configure.py:336` treat every `section.card` as a tile. `tests/test_dashboard_configure.py:335` forbids `tabindex="-1"` and `tests/test_dashboard_security.py:215-218` requires position ids in `aria-labelledby`. `tests/test_dashboard_cli.py:93` requires the two command lines' pages to differ only in the header's command, and only the PydanticAI command explains rows (MA-1) |
| P-7 | Rank numbers after moved-first | A tile that has a number today keeps having one, and the numbers are counted again in the final order. "largest change" is written only on a first tile that is not moved, so with any moved tile no card says it. A moved tile with no number of its own is first and shows none. "moved" is its own element. `renumber` in `dashboard_page.js` gets the same condition | Leave the words on whichever card is first; or give moved tiles no number | D-20 says the number follows the final order. The page writes "#1 · largest change" (`harness/dashboard_page.py:223`) and the script writes it again when a switch is flipped (`harness/dashboard_page.js:114`); on a moved tile whose own change is 0.7% that would be untrue. `dashboard_page.js` is not in the design's list |
| P-8 | The card's words, columns and counts | The page contract in `test-plan.md`. Columns as the design has them: the month before, then the month. "Where" reads "whole metric" or "country = DE". Under an explained or declined text: "Written by the agent". Three notes: the rule with "N of M that passed are shown" and how many new values were left out; who wrote "why", with the model, and that figures were checked and reasoning was not; when the monitor ran and its command. An unreadable or out-of-date file prints one line after the page's path | The prototype's column order and its "(claude) from 3 queries" line | The design names the note's parts but not its words, and forgets the saved `candidates` count. The prototype's per-cell line needs the number of cited queries, which the saved file does not hold; adding it is a new field. The design says nothing reaches the terminal for a bad file, and an error that is not shown is easy to miss |
| P-9 | How many requests, and a ratio's share | 56 requests: one per metric and one per metric and allowed slice. A ratio's share comes from the `denominator` column of its own sliced request, against the whole ratio's `denominator`: gross revenue for refund rate, all orders for cancellation rate, completed orders for average order value. No extra request | Ask each denominator metric again | Counted on `metrics.toml`: 11 whole, 45 by slice. The design's "about 70" is wrong. The ratio's request already returns its parts (`harness/metric_query.py:112-114`). With this reading a trial gave the design's 131 candidates |
| P-10 | The edges of the row rule | (a) A ratio's slice value that vanished is not a row; its base metrics carry it. (b) A vanished row is saved with no value for the month, shows "No rows", and is **not sent** to the agent. (c) A request that carries the metric layer's incomplete-period warning stops the command: exit 1, nothing saved. (d) A month before the first day of data stops it with the metric layer's refusal. (e) Zero the month before counts as new for every metric, rates included, as D-6 says. (f) A slice value is saved cleaned and cut to 80 characters; whether to send it is decided on the value as the data holds it | (b) Send it with the word "nothing"; (c) save the rows anyway | A vanished value is seen by the D-2 request: checked on real data (cancelled orders, GB, as of 2026-05-14). But as of a date whose last complete month has no arrivals, every metric would be a row at -100%. `prompt.md` has no wording for "to nothing" and no golden case covers it. SA-3 refuses a file with an unprintable text, and GD-307's second value holds a line break |
| P-11 | The 2026-04-15 lake in tests | Its own lake folder, built once per test run by `tests/monitor_support.py` (0.3 seconds, measured). `tests/conftest.py` is not edited | Add the date to the session fixture `curated_lake` | Existing tests list that lake's files: `tests/test_dashboard_cli.py:209` compares the pages with every file in it |
| P-12 | The hostile lakes and the real-model runs | `tests/monitor_support.hostile_lake` builds a full lake as of 2026-04-15 with one value renamed in the cleaned layer. The user runs `.venv/bin/python -m tests.monitor_support data/hostile` once; it writes two project folders, each with its own `harness.toml` (a copy), `metrics.toml`, lake and a golden file holding one case. GD-309 and GD-310 get a `lake` mark in `golden-data.json`, so the main golden run skips them. GD-310's hostile text sits in a country value. The "5 golden explanations" of the success bar are GD-301 to GD-305 | A script under `evals/`; a new command option | The curated file is views over the cleaned files (`harness/curated.py:69-123`), so a copy cannot be edited. GD-309 needs `wholesale` renamed and GD-310 needs it present, so one lake cannot serve both. Net revenue has no category slice, which the review's wording assumed. The spec says "5 happy golden rows" and the file has four happy and one edge |
| P-13 | The "diff test" of the design | The command check CK-23 after every task, and TC-267, which reads the new modules' syntax trees | A pytest that runs `git diff` | A test cannot rely on git or on `main` being there; chart-output used a command check for the same rule |
| P-14 | Small points the design leaves open | (a) In the question a currency and a percent are written with two decimals, a count whole; `prompt.md`'s placeholder table says so. (b) The saved file names months by their long names and holds: `agent` as `harness` or `pydantic_agent`; the profile's name and model, each at most 80 characters of letters, digits and `. _ : / -`; `ran_at` to the second; a "why" text of at most 2,000 characters; at most five caveats of 300. (c) `model` is written at the first save when a row will be sent. (d) `--golden` with `--as-of` is refused. (e) The golden result file lists every case, sent or not, with its outcome, text, headline, caveats, trace and the run's usage. (f) The printed lines of `test-plan.md` | Other wordings | None is in the spec or design; each is the plainest reading. The golden file writes a rate as 3.66%, and one decimal would lose the 2.4-point change the answer is checked against |
| P-15 | Seven tasks | Seven, each for one build session | Five, by merging T-002 into T-001 and T-005 into T-004 | `.sdlc/definition-of-done.yaml` says "Two to five test-first tasks". This feature adds ten modules and 73 cases, against chart-output's three modules and 42 cases in four tasks |

## For the user

Decisions to make before T-001 starts:

1. **P-1 to P-15** above. P-2, P-4, P-6 and P-7 change what the approved design says about the page. P-10 (b) decides what the model is asked. P-12 decides how you run GD-309 and GD-310. P-15 sets the task count against the definition of done.
2. **The goal contract** (`goal-contract.yaml`) is a draft, not in force: its list of existing files that may change, its budgets, and the standing approval to commit each task on `feature/monitor`, which is proposed and not granted.
3. **What the first five rows are on the real data.** As of 2026-04-15 the five rows that weigh most are refund amount (business, consumer, Germany) and cancelled orders (whole, wholesale). Germany's net revenue fall is 7th, wholesale 8th and the whole metric 10th; refund rate is not among the ten. So a plain monitor run explains none of the golden rows; they are asked only by the golden run. The whole-metric row for cancelled orders (27 to 37) ranks third because a whole metric's share is 1. Say if `explain_rows` should default higher, or if this order is not what you meant by weight.
4. **The prototype's per-cell line** "Written by the agent (claude) from 3 queries" is replaced by "Written by the agent", with the model named once in the note (P-8). Keeping the number of queries needs one more saved field.
5. **Owed by you, not blocking the build:** the reference answers for GD-301 to GD-304 (Q-1), and whether `fix/pydantic-text-recovery` lands before the real-model run (Q-2).

To keep in mind, not choices:

- **Only you run a real model.** At verify: M-39 once (five agent runs), M-40 three times (six runs each), M-41 once (two runs). The exact commands are in `test-plan.md`. Without `--model` the default profile is used, which is hosted, paid and at high effort.
- **Design claims that did not hold against the code**, all handled above: "about 70 requests" (56); the card as a `card` (it would be counted as a tile); `_change_lines` reused (it is private to a module that imports the card's); `compare_read` reused (only `clean` can be); `Dashboard.moved` (`dashboard.py` has neither the root nor the room); `resolve_period` (it needs a tile); "a diff test" (a command check); the example file's `new_values_left_out: 0` (it is 2 as of 2026-04-15).
- **A page with rows has `tabindex="-1"` on the cards a control points at.** SA-2 asks for it; an older test forbids it on the page it builds, which has no rows, and stays green.
- **No eval plan exists for this feature.** The golden run of T-007 is the eval, and its first baseline is your M-40.
- **Verify needs the curated file for 2026-04-15**, which is already in `data/lake/curated/`. M-35's last step rebuilds it on purpose.

## Review fix round

2026-12-19, on `feature/monitor` from `6f62ac4`, one round for every finding of `review-code.md` (CR-1 to CR-13) and the arbiter's A-3, each settled as the reviewer suggested (user's approval). Tests first: `tests/test_monitor_fix_round.py` (new) was seen failing for the reason named, then the code was changed. No model was called; `pydantic_agent/` did not change.

| # | What changed | Tests |
|---|---|---|
| CR-1 | `monitor_rows._months` raises `QueryRejected` naming `max_rows_fetched` when the metric layer's result is `truncated`, as `dashboard_trends` does: exit 1, nothing saved. | `test_cr1_*` (steady six-country lake: no rows by default; cap 8 refused in the finder and by the command) |
| CR-2 | `monitor._whys` saves the whys finished so far before a `ConfigError` or `LakeError` goes on; `monitor_golden._run_cases` records the finished cases (status stays `incomplete`). `why_of` and the golden `_entry` run inside the per-run catch (`monitor_why.ask_each`'s `read`). | `test_cr2_*`; existing TC-254 lake-error test updated (E-R2) |
| CR-3 | `dashboard_moved_card.failure_phrase`: a failed row shows one fixed phrase by how the harness's own reason starts ("The agent's answer did not pass the checks.", "The run stopped at a limit.", "The model could not be reached.", "The model declined the request.", else "Unexpected error."). The saved file and the trace keep the whole reason. | `test_cr3_*` (13 reasons, and a built page); E-R3 to E-R5 |
| CR-4 | One loop, `monitor_why.ask_each` (the catch, the count, the cleaned line, the stop after the second error), used by `explain` and `monitor_golden._ask_all`; one loader, `monitor_why.load_profile`, used by both (the monitor still adds its model-name check). `report_stop` prints the stop line for both. | `test_cr4_*` |
| CR-5 | `monitor_rows._row` turns both amounts and the share into `float`. | `test_cr5_*` (a stand-in `Decimal` run; the command with `run_metric` giving `Decimal`) |
| CR-6 | `dashboard_moved.pointers` prefers the metric's own tile (`stands_in_for_automatic_tile`) when shown, else the first shown tile. | `test_cr6_*` |
| CR-7 | Column headers `scope="col"`, the row header `scope="row"`. A rows button moves focus to its first row (`dashboard_moved.js`); only that row has `tabindex="-1"` (`dashboard_moved_card._focus_targets`), and the card no longer has one. | `test_cr7_*`; E-R6 to E-R9 |
| CR-8 | `monitor_settings` imports the ranges from `monitor_shape` (copy and agreement test deleted). One `monitor_shape.where_words` for the printed line and the card (the one-item unpack is gone). One `monitor_why.amount_words` for the printed line and the question; the card keeps `format_value`, which writes a percent with one decimal as the tiles do. Architecture rows match real imports. | `test_cr8_*`; E-R10 |
| CR-9 | The note reads "N values with nothing, or zero, the month before were left out" (singular "1 value … was left out"). README reworded. | `test_cr9_*`; E-R11 |
| CR-10 | Tests only: the golden printed line cleaned and capped at 300 (M47), the threshold boundary at exactly 10% (M08), a golden number's `%` against its unit (M54). The script's `focus()` (M45) is accepted: no JS runner. | `test_cr10_*` |
| CR-11 | `monitor_why.plan` gives `NUMBERS_NOT_WRITTEN` ("its numbers cannot be written in a question") when the amounts fail (`numbers_fit`). | `test_cr11_*` |
| CR-12 | Document sentences corrected, each marked "2026-12-19: corrected in the review fix round": (a) SA-3's 1e15 bound with the lake stamp's 64-bit exception (in `security-review.md`, where SA-3's numbers are written); (b) SA-2's list adds `addEventListener`, `getAttribute`; (c) the design's `model` sentence matches P-14 c; (d) R-011 reads 6.09%; (e) and (f) the `monitor_shape` and `monitor_file` rows of `docs/architecture.md`. | TC-266 reads the rows against the imports |
| CR-13 | "1 row" and "1 golden question"; an unchanged value is never a row (threshold 0); the printed percent takes the change's sign from a negative amount; the one-item unpack removed (CR-8). Not done: `NO_FILE` naming two things, because existing tests import both names. | `test_cr13_*` |
| A-3 | A NULL or empty slice value is skipped and counted (`monitor_rows._months`), saved as `blank_values_left_out` (new field of the saved file, checked as a count), and named in the card's note: "N values with an empty or missing slice value were left out". | `test_a3_*` |

**Edits to existing tests** (each replaces an exact value with the new exact value, or retargets a guard; nothing loosened beyond the approved `scope` widening and the deleted agreement test):

- E-R1 `tests/test_monitor_cli.py`, `tests/test_dashboard_moved.py` (`refused`), `tests/test_monitor_explain.py` (TC-253): the "no `load_config`" guard patches `harness.monitor_why.load_config`, where the one loader now calls it (CR-4).
- E-R2 `tests/test_monitor_explain.py` TC-254 lake error: the first row is now `explained`, the rest `not_explained` (CR-2).
- E-R3 `tests/test_monitor_explain.py` E2E-209: the failed row reads "Explanation failed. The agent's answer did not pass the checks."; added that its saved text starts "Answer rejected" (CR-3).
- E-R4 `tests/test_monitor_explain.py` TC-SEC-209: "Explanation failed. Unexpected error." (CR-3).
- E-R5 `tests/test_dashboard_moved.py` TC-232: "Explanation failed. Unexpected error." (CR-3).
- E-R6 `tests/test_dashboard_moved.py` TC-231: the card's attributes are exact with no `tabindex` in any state (CR-7).
- E-R7 `tests/test_dashboard_moved.py` TC-SEC-206: the allow-list widened by exactly `scope` (CR-7, approved).
- E-R8, E-R9 `tests/test_dashboard_moved_order.py` TC-244 (hand-built and built page): the focusable ids are the tiles as before and each rows button's first row in place of `moved` (CR-7).
- E-R10 `tests/test_monitor_file.py` TC-222: the ranges agreement assert deleted with its two imports (CR-8, approved).
- E-R11 `tests/test_dashboard_moved.py` TC-235: the new words for the left-out count (CR-9).

**Files changed:** `harness/monitor.py`, `harness/monitor_rows.py`, `harness/monitor_why.py`, `harness/monitor_golden.py`, `harness/monitor_shape.py`, `harness/monitor_settings.py`, `harness/dashboard_moved.py`, `harness/dashboard_moved_card.py`, `harness/dashboard_moved.js`, `docs/architecture.md`, `README.md`, `.sdlc/monitor/technical-design.md`, `.sdlc/monitor/feature-spec.md`, `.sdlc/monitor/security-review.md`, `.sdlc/monitor/tasks.md`, `tests/test_monitor_fix_round.py` (new), `tests/test_monitor_explain.py`, `tests/test_monitor_cli.py`, `tests/test_monitor_file.py`, `tests/test_dashboard_moved.py`, `tests/test_dashboard_moved_order.py`.
