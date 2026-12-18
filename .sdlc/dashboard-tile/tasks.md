# dashboard-tile - Task Breakdown

> Status: approved by the user with changes on 2026-12-18 ("Approve and start T-001"); revised the same day for design amendments PA-1 to PA-8 and spec amendments A-4 to A-6. The five tasks and their order did not change. Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md) (D-1 to D-25, DA-1, SA-1 to SA-10, PA-1 to PA-8), [security-review.md](security-review.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md), [goal-contract.yaml](goal-contract.yaml).

## TL;DR

- **5 tasks**, all medium, built one after another. **T-001 is the tracer bullet**: `python -m pydantic_agent dashboard --as-of DATE` writes a real page with a tile for every metric, with no model, key or network.
- **Critical path**: T-001 → T-002 → T-003 → T-004 → T-005 → the manual cases at verify (M-01 to M-11).
- **Most risk**: T-004 (the script and the policy: a mistake there undoes the escaping, or leaves the page with no styles) and the size of `harness/dashboard_page.py` (it renders the head, header, panel, cards and dialogs and writes the file; the limit is 300 lines and the design fixes four modules).
- Each task is test-first and leaves the whole suite green (about 1,305 today) and the command runnable. All tests are offline. 78 automated cases; each belongs to exactly one task.
- The user answered the plan's open points (PA-1 to PA-8). Two smaller choices that follow from PA-1 are still open; they are listed at the end.

## Summary

| Metric | Value |
|--------|-------|
| **Total Tasks** | 5 |
| **Complexity** | M: 5 |
| **Starting frontier** | T-001 |
| **Waves** | 5 (one task each: every task changes `harness/dashboard_page.py`) |
| **Automated cases** | T-001 20, T-002 18, T-003 15, T-004 13, T-005 12 |

---

## Dependency Graph

```mermaid
graph LR
    T001[T-001 the command builds a page of automatic tiles] --> T002[T-002 change, states and order]
    T002 --> T003[T-003 dashboard.toml]
    T003 --> T004[T-004 Query pop-up and the locked-down page]
    T004 --> T005[T-005 Configure, info icon, README]
    T005 --> V[verify: M-01 to M-11]
```

*Caption: one chain. Each task widens the page the task before it wrote.*

## Waves

| Wave | Tasks | Why |
|------|-------|-----|
| 1 | T-001 | Tracer bullet, alone |
| 2 | T-002 | Needs T-001's modules; changes `dashboard.py`, `dashboard_periods.py`, `dashboard_page.py` |
| 3 | T-003 | Needs every tile state of T-002; changes `dashboard_tiles.py`, `dashboard.py`, `dashboard_page.py` |
| 4 | T-004 | Needs every kind of tile, so the dialogs and the hostile-text test cover them all |
| 5 | T-005 | Needs the script file and the policy of T-004 |

## Task List

| ID | Title | Blocked by | Wave | Size | Stack | Status |
|----|-------|-----------|------|------|-------|--------|
| T-001 | `python -m pydantic_agent dashboard` writes a page with a tile for every metric, with no model, key or network | None | 1 | M | backend | done |
| T-002 | Each tile shows its change, its state and its rank; a tile that fails never stops the rest | T-001 | 2 | M | backend | done |
| T-003 | `dashboard.toml` adds, changes and switches off tiles; an invalid entry is ignored and reported, a bad file stops the build | T-002 | 3 | M | backend | done |
| T-004 | The Query pop-up shows the query that ran; the page is locked down | T-003 | 4 | M | backend | done |
| T-005 | Configure switches with paste lines, the info icon, the README | T-004 | 5 | M | backend | done |

## Files touched by more than one task

| File | Tasks | How they stay apart |
|---|---|---|
| `harness/dashboard_page.py` | All five | Each task adds one part: T-001 head, header, plain card, writing the file; T-002 badge, note, rank; T-003 hidden tiles, the count and the ignored-entries line; T-004 dialogs, the policy, the script block; T-005 the panel and the info icon. Later tasks add; they change earlier code only where their tests need it |
| `harness/dashboard.py` | T-001, T-002, T-003 | T-001 one request per tile; T-002 to-date tiles, states, the per-tile catch, ranking; T-003 the entry checks before the request, and the list of ignored entries |
| `harness/dashboard_periods.py` | T-001, T-002 | T-001 `last_complete_month` only; T-002 the rest |
| `harness/dashboard_tiles.py` | T-001, T-003 | T-001 automatic tiles; T-003 the file |
| `harness/dashboard_page.css` | T-001, T-002, T-004, T-005 | Additions only |
| `harness/dashboard_page.js` | T-004 (new), T-005 | T-005 adds switches and the tooltip |
| `harness/__main__.py` | T-001, T-002, T-005 | T-001 the sub-command; T-002 the problem count and a failed tile's message; T-003 the ignored-entry lines; T-005 the docstring |
| `tests/dashboard_support.py` | T-001 creates it; later tasks add helpers | Additions only; no helper another task's test uses is changed |

Every other file belongs to one task: `harness/config.py`, `harness/metric_data.py`, `.gitignore` (T-001); `harness/sql_runner.py` (T-004); `README.md`, `docs/architecture.md` (T-005).

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. Run the whole suite, not a part of it. No existing test or assertion changes (I-1). Tests stay offline (I-2).
- Code limits (I-3): functions at most 40 lines, files at most 300, nesting at most 3, complexity at most 10, at most 4 parameters. If `harness/dashboard_page.py` or `dashboard_page.js` nears 300 lines, stop and report; do not split a module without the user's decision (the design fixes four modules, D-1).
- Only these files may change (I-8, D-13): the four new modules, `dashboard_page.css`, `dashboard_page.js`, `harness/__main__.py`, `config.py`, `sql_runner.py`, `metric_data.py`, `.gitignore`, `README.md`, `docs/architecture.md`, and new files under `tests/`. In `README.md`, only the new "Dashboard" section: the file has uncommitted changes that are not this feature's.
- Never touched (N-3, I-4): `harness/loop.py`, `tools.py`, `answer_gate.py`, `answer_figures.py`, `evals.py`, `evals/golden.toml`, `metrics.toml`, anything under `pydantic_agent/`. Run CK-3 after every task.
- No new dependency (I-9). No model call. No key read. The dashboard modules hold no SQL (I-6) and import only the standard library and `harness.config`, `lake`, `metrics`, `metric_query`, `metric_data`, `sql_runner`.
- One escape function for every value written into the page; double-quoted attributes only; no value in a script, a style, a comment, a tag name, an attribute name or a URL attribute (I-10, SA-2).
- Hard stops (goal contract): no merge or push; commits only under standing approval SA-1 on the feature branch; no change to an approved requirement or decision; a checkpoint after each task. Budget: two attempts and 350,000 sandbox tokens per task.
- Tests run the command with `tests.pydantic_support.run_command` (imported, not edited). Expected numbers come from a direct `run_metric` call, never from dashboard code.

---

## Task Details

### T-001: `python -m pydantic_agent dashboard` writes a page with a tile for every metric

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-001, E2E-002, E2E-003, E2E-004, E2E-005, E2E-006, TC-001 to TC-013, TC-SEC-07 |
| **Requirements** | R-001, R-002, R-010, the monthly part of R-005 and R-012; N-1, N-2, N-3 |
| **Decisions** | D-1, D-2, D-8, D-10, D-15, D-16, D-20, D-25, DA-1, SA-6, SA-7, SA-10, PA-3 |
| **Contract goal** | G-1; G-2 for monthly tiles |
| **Invariants that bite** | I-5, I-6, I-8, I-9, I-10 |
| **Wave** | 1 |
| **Footprint** | `harness/dashboard_tiles.py`, `dashboard_periods.py`, `dashboard.py`, `dashboard_page.py`, `dashboard_page.css` (all new); `harness/__main__.py`, `harness/config.py`, `harness/metric_data.py`, `.gitignore`; `tests/dashboard_support.py`, `tests/test_dashboard_cli.py`, `tests/test_dashboard_build.py` (new) |

**What it delivers:**
The user runs the command for a date and gets `dashboards/as_of=DATE.html`: a header and eleven plain cards in `metrics.toml` order, each with its title, value, period and as-of date, every number from `run_metric`. It works with no key set. A missing curated file, a bad settings file or an unsafe output folder stops it with one line.

**Goal:** the thinnest path through every layer: settings, tiles, period, metric layer, page, file.

**Acceptance criteria:**
- [x] `main` handles `dashboard` before `load_config`, with a comment saying why (D-2). `config.load_settings(path)` returns `Settings(root, lake_root, limits)` and reads no profile or key; `load_config` uses it for the same three values and its existing tests pass unedited. A missing or malformed `harness.toml` is therefore a one-line error with exit 2 for `ask` and `eval` too, in both versions (PA-3, TC-013). *(Built differently, approved by the user as design deviation BA-1: both use the same private helpers.)*
- [x] A missing or malformed `harness.toml`, or a bad `metrics.toml`, is one `<name>: error: ...` line naming the file, exit 2. A missing curated file or a bad date is `LakeError`'s line, exit 1. Nothing is written in either case.
- [x] `load_tiles` gives one automatic tile per metric in file order, titled by D-20. `resolve_period` gives `last_complete_month`. `build_dashboard` opens nothing itself: `_dashboard` opens the file with `sql_runner.connect` and closes it.
- [x] Every tile's value, change and percent change equal a direct `run_metric` call at both as-of dates (TC-006).
- [x] `metric_data.last_arrival(con, source)` is public, is called only with a name from `SOURCE_TABLES`, and `arrival_gap` uses it with unchanged results.
- [x] The header shows the as-of date, the orders' last arrival day, "11 of 11 tiles shown" and a command rebuilt from the parsed date and the version's name; never `sys.argv` or `--config` (SA-7). Both `python -m pydantic_agent dashboard` and `python -m harness dashboard` work (DA-1).
- [x] The path is built from the `date` object only. A `dashboards` that is a link or not a folder is refused with exit 1. The page is written as UTF-8 bytes to a `tempfile.mkstemp` file in `dashboards/`, moved with `os.replace`, and the temporary file is removed if anything fails (SA-6). `.gitignore` gains `dashboards/`.
- [x] `<meta charset="utf-8">` is the first element of the head. The page has no element or attribute that loads anything (TC-012). N-1 holds: E2E-004 passes with sockets blocked.
- [x] The four modules hold no `SELECT` and import nothing outside the allowed list (TC-009).
- [ ] The whole suite is green; CK-3 is empty. *(CK-3 is empty. 1,360 pass and 1 existing test fails: `tests/test_pydantic_cli.py:188` pins the usage line to `{init-data,init-lake,ask,eval,compare}`, which a sixth command changes. The file is outside T-001's footprint, so it was left for a decision.)*

**Likely files:**
- `harness/__main__.py` - `dashboard` sub-parser with `--as-of`; `_dashboard(name, args)`; about 25 lines
- `harness/config.py` - `Settings`, `load_settings`
- `harness/metric_data.py` - `last_arrival`
- `harness/dashboard_tiles.py` - `Tile`, `load_tiles` (automatic tiles; no file yet)
- `harness/dashboard_periods.py` - `Period`, `resolve_period` (one kind)
- `harness/dashboard.py` - `TileResult`, `Dashboard`, `BuildContext`, `build_dashboard`
- `harness/dashboard_page.py`, `dashboard_page.css` - the escape function, value formats, `render_page`, writing the file; sage tokens copied as values

**Files changed:**
- `harness/dashboard_tiles.py` (new) - `Tile`, `load_tiles` (automatic tiles)
- `harness/dashboard_periods.py` (new) - `Period`, `resolve_period` (`last_complete_month`)
- `harness/dashboard.py` (new) - `TileResult`, `Dashboard`, `BuildContext`, `build_dashboard`
- `harness/dashboard_page.py` (new) - `render_page(dashboard, metrics, version)`, `write_page`, `format_value`, `PageError`
- `harness/dashboard_page.css` (new)
- `harness/__main__.py` - the `dashboard` sub-command, `_dashboard`, `_build_dashboard_page`
- `harness/config.py` - `Settings`, `load_settings`; `load_config` reads through the same helpers
- `harness/metric_data.py` - `last_arrival`; `arrival_gap` calls it
- `.gitignore` - `dashboards/`
- `tests/dashboard_support.py`, `tests/test_dashboard_cli.py`, `tests/test_dashboard_build.py` (new)

---

### T-002: Each tile shows its change, its state and its rank

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | TC-020 to TC-035, E2E-011, TC-SEC-08 |
| **Requirements** | R-004 (periods), R-005, R-006, R-008 (every tile state), R-012 for to-date tiles, A-2, A-5, A-6; N-4 |
| **Decisions** | D-3, D-5 (A-2), D-6, D-9, D-21, D-23 (refusal), D-24, SA-4, SA-7, PA-2, PA-4, PA-5, PA-6, PA-7, PA-8 |
| **Contract goal** | G-2, G-3, G-5 (points) |
| **Invariants that bite** | I-6, I-7, I-10, I-12 |
| **Wave** | 2 |
| **Footprint** | `harness/dashboard_periods.py`, `dashboard.py`, `dashboard_page.py`, `dashboard_page.css`, `harness/__main__.py`; `tests/test_dashboard_periods.py`, `tests/test_dashboard_states.py` (new); `tests/dashboard_support.py` |

**What it delivers:**
The page puts the largest change first and numbers the ranked tiles. Each card shows its change with an arrow and "better" or "worse"; a rate shows points. A tile that is incomplete, refused, empty, failed or has no complete period yet says so on its own card, the other tiles still build, and the command prints how many tiles have a problem. All five period kinds resolve, so T-003 can offer them in the file.

**Acceptance criteria:**
- [x] `resolve_period` gives the design's table for all four names and for fixed dates, with labels, the previous period and `every`. A to-date period's previous end is held to that month's last day. A fixed range is compared only when it is exactly one calendar month or quarter (D-9).
- [x] A whole month or quarter is one request with `every` and `compare`. A to-date tile is two requests without `every`; the dashboard works out change and percent with the metric layer's formula, and a previous value of 0 gives no percent (D-3). When the previous days hold no data the tile shows its value and "no comparison"; if either query fails the tile is `failed` (PA-6).
- [x] The badge reads "▲ N.N% · better|worse", or "▲ N.N points · better|worse" for a metric whose unit is percent (A-2). The word comes from `good_when`; with none there is no word. No comparison reads "no comparison" with a reason. A change of exactly zero reads "no change", with no arrow and no word (PA-5).
- [x] A tile is ranked when it is `ok` and has a percent change. Ranked tiles are ordered by the size of percent change, rates included (D-6); equal sizes keep the configured order; every other tile follows in the configured order with no rank. A tile whose previous value is 0 has no percent, so it is unranked and reads "no comparison · <previous period> was zero". *(Wording corrected from "has a change" on 2026-12-18; the user: "Yes, correct the wording".)*
- [x] States: a warning from `run_metric` gives `incomplete` with the warning word for word; a `QueryRejected` with no `__cause__` gives `refused`, shown under the heading "No data for this period" followed by the metric layer's sentence (PA-8); no row or a null value gives `no_rows`; a `QueryRejected` with a cause gives `failed` ("The query failed") with the kind of error only (PA-7).
- [x] With no complete month or quarter before the as-of date, the tile is `not_yet`: the note "No complete month yet" or "No complete quarter yet", no number, no rank, no query (PA-2). The first day of data is read from the metric layer or the lake module, not written again. The tests use their own lake as of 2026-01-20 (`january_lake`), because `curated_lake` holds only two dates.
- [x] One `try/except Exception` around each tile: any other exception is `failed` with its type name, and the loop goes on (I-12, N-4).
- [x] A refusal's sentence shown on a tile is cut to 300 characters. A failed tile's full message goes to stderr as one line with non-printable characters removed, printed where the error is caught; it never reaches the page (PA-7; TC-SEC-08: no project root, lake root or home folder in the page).
- [x] The command exits 0 and prints "1 tile has a problem" or "N tiles have a problem", counting `refused`, `no_rows` and `failed`; not `incomplete`, not `not_yet`; nothing when there are none (PA-4).
- [x] The whole suite is green; CK-3 is empty.

**Likely files:**
- `harness/dashboard_periods.py` - the other kinds, labels, the previous period
- `harness/dashboard.py` - two-request tiles, the six statuses, the per-tile catch, ranking
- `harness/dashboard_page.py`, `.css` - badge, "vs" line, note, rank
- `harness/__main__.py` - the problem count line

**Files changed:**
- `harness/dashboard_periods.py` - all four period names and fixed dates, labels, the previous period; the kind names as constants
- `harness/dashboard.py` - the six statuses, `rank_results`, `problem_count`, `change_between`, `no_comparison_reason`; two requests for a to-date tile; the per-tile catch; a failed tile's detail printed to the error stream
- `harness/dashboard_page.py` - the title band with the rank, the change badge, the "vs" line, the note; `TileResult.period` may be absent
- `harness/dashboard_page.css` - additions: band, rank, change, versus, note and five colour values
- `harness/__main__.py` - the problem count line; a refused or failed query no longer stops the build
- `tests/test_dashboard_periods.py`, `tests/test_dashboard_states.py` (new)
- `tests/dashboard_support.py` - `JANUARY_20`, the `january_lake` fixture (additions)
- `tests/test_dashboard_build.py` - three T-001 expectations that pinned the configured order, now that R-006 orders the tiles (TC-006, TC-007, TC-012); allowed by the orchestrator for interim behaviour T-002 replaces

Notes for later tasks: E2E-011 hands its two extra tiles to the command by replacing `load_tiles`, because `dashboard.toml` is read from T-003 on; T-003 should switch it to a real file. A failed tile's line on the error stream starts `dashboard:`, not the version's name, because it is printed in `harness/dashboard.py` where the error is caught. `harness/dashboard_page.py` is at 193 lines.

---

### T-003: `dashboard.toml` adds, changes and switches off tiles

| Field | Value |
|:------|:------|
| **Blocked by** | T-002 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-007, E2E-008, E2E-009, TC-040 to TC-049, TC-SEC-05, TC-SEC-06 |
| **Requirements** | R-003, R-004 (in the file), R-007 (`enabled`, the count), R-008 as amended by A-4; N-4 |
| **Decisions** | D-4, D-7, D-12 (50 tiles, 80 characters), D-22, D-23, SA-4 (check order), SA-5, PA-1 |
| **Contract goal** | G-4, G-3 |
| **Invariants that bite** | I-6, I-7, I-10, I-12 |
| **Wave** | 3 |
| **Footprint** | `harness/dashboard_tiles.py`, `dashboard.py`, `dashboard_page.py`, `harness/__main__.py`; `tests/test_dashboard_tiles.py` (new); `tests/dashboard_support.py` |

**What it delivers:**
The user writes `[[tile]]` entries and builds again. An entry with a title is an extra tile; one without changes its metric's automatic tile; `enabled = false` hides a tile and the header counts it out. An invalid entry is ignored: it gets no tile, the command prints one line with its position and the reason, and the page says how many entries were ignored. A file that is bad as a whole stops the build with one line and exit 2, and an earlier page stays.

**Acceptance criteria:**
- [x] `load_tiles` reads `dashboard.toml` when it exists: automatic tiles in `metrics.toml` order (changed in place by an untitled entry), then extras in file order. Other top-level tables are ignored. *(After the extras, the returned list also holds each entry that is not well formed, as a `Tile` carrying only its `position` and `problem`; `build_dashboard` turns those into `Dashboard.ignored` and never builds them.)*
- [x] Whole-file problems raise `ConfigError`, printed as one line naming the file, exit 2: not TOML (with the line), not UTF-8, cannot be read, over 256 KB (checked before parsing), `tile` not a list of tables, more than 50 tiles with the automatic ones (every `[[tile]]` entry counts, valid or not; checked before the first query).
- [x] An entry is invalid, and ignored, when it has: an unknown key, a wrong type, a missing or unknown metric, an unknown slice or a value its slice does not hold, a bad period (unknown name, `period` with `from`, `from` without `to`, dates `check_request` refuses), a title that is empty, over 80 characters after trimming, or not printable, or when it is a second untitled entry for one metric (PA-1).
- [x] Order of checks per entry, fixed: the entry's own checks, then `check_request`, and only if it returns "" then `value_problem`. The first problem ends that entry. `value_problem` is never called for an entry refused before it (spy). Only an entry that passes all three reaches `run_metric`; what `run_metric` then refuses is a tile state (`refused`), not an ignored entry.
- [x] Types are checked with `type(x) is`: `metric`, `title`, `period`, `from`, `to` are `str`; `enabled` is `bool`. A TOML date or date-time for `from` or `to` is invalid. `where` is left to `check_request`. No `str()` on a value of unknown type.
- [x] An ignored entry is not a tile and not a problem: no card, no switch, not in the tile count, not in the problem count. An invalid untitled entry leaves its metric's automatic tile as it was. There is no status `bad_entry` and no text "Tile could not be built" anywhere.
- [x] The command prints one stderr line per ignored entry, in file order: the version's name, the entry's position (entry 1 is the first `[[tile]]`) and the reason. Any key or value echoed passes through `metric_data.show`; the line holds no raw control character. Exit stays 0.
- [x] The page holds one element (id `ignored`) reading "1 entry in dashboard.toml was ignored" or "N entries in dashboard.toml were ignored"; it is absent when none was. No text from an ignored entry is written into the page.
- [x] A switched-off tile is computed and written into the page with `hidden` (D-4). The header reads "N of M tiles shown". The ranks written at build count visible tiles only.
- [x] A `where` value holding a quote or SQL reaches no query (TC-048).
- [x] The whole suite is green; CK-3 is empty.

**Likely files:**
- `harness/dashboard_tiles.py` - reading and checking the file; the entries it ignores, with position and reason
- `harness/dashboard.py` - `check_request` and `value_problem` before the request; the full list of ignored entries on the `Dashboard`
- `harness/dashboard_page.py` - hidden tiles, the count, the ignored-entries line
- `harness/__main__.py` - printing the ignored-entry lines

**Files changed:**
- `harness/dashboard_tiles.py` - reads and checks `dashboard.toml`: the whole-file problems (`ConfigError`), the entry's own checks, `Tile.position`, `automatic_tile` and `changes_automatic_tile` (public, used by the build), `FROM_FILE`
- `harness/dashboard.py` - `IgnoredEntry`, `Dashboard.ignored`; `check_request` then `value_problem` for each entry before its tile is built; an invalid untitled entry falls back to the automatic tile (P-8); ranks number the shown tiles only (P-4)
- `harness/dashboard_page.py` - the `hidden` attribute on a switched-off tile; the element `ignored` under the header
- `harness/__main__.py` - one line per ignored entry on the error stream; `_build_dashboard_page` returns the `Dashboard`
- `tests/test_dashboard_tiles.py` (new) - E2E-007 to E2E-009, TC-040 to TC-049, TC-SEC-05, TC-SEC-06 (32 tests)
- `tests/test_dashboard_states.py` - E2E-011 only: its two extra tiles now come from a real `dashboard.toml` instead of a replaced `load_tiles` (T-002's note; asked for by the orchestrator). Its assertions are unchanged. This file is outside the footprint written above.

Notes for later tasks: `tests/dashboard_support.py` did not need to change. A switched-off tile that would be ranked keeps its place in the order but has no `rank` element at build; T-005's script has to number it when its switch is flipped (the rule is `status == ok` with a percent change, private in `harness/dashboard.py`). The element `ignored` sits under the header until T-005 moves it into the Configure panel. TC-048 checks the requests and the SQL of every query; the parameters are recorded from T-004 on. A problem tile that is switched off is still counted in "N tiles have a problem". File sizes: `dashboard.py` 240, `dashboard_page.py` 207, `dashboard_tiles.py` 176, `__main__.py` 237.

---

### T-004: The Query pop-up shows the query that ran; the page is locked down

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | TC-060 to TC-067, TC-SEC-01, TC-SEC-02a, TC-SEC-03, TC-SEC-04, TC-SEC-10 |
| **Requirements** | R-009, R-011 (one file, nothing from outside, dialog structure); N-1, N-2 |
| **Decisions** | D-12 (20 rows), D-13, D-14, D-17, D-18, D-19, D-24, SA-1, SA-2, SA-3, SA-9, SA-10, PA-1 (hostile text in an ignored entry) |
| **Contract goal** | G-2 (the pop-up), G-1 (self-contained) |
| **Invariants that bite** | I-4, I-5, I-10, I-11 |
| **Wave** | 4 |
| **Footprint** | `harness/sql_runner.py`, `harness/dashboard_page.py`, `dashboard_page.css`, `dashboard_page.js` (new); `tests/test_dashboard_page.py`, `tests/test_dashboard_security.py` (new); `tests/dashboard_support.py` |

**What it delivers:**
Every tile has a Query button. Its dialog shows the SQL that ran, its parameters, the curated file's name, the rows and the request, with a "Copy query" button; a tile with no query says so and its copy button is disabled. The page now carries its one script and a content security policy, and hostile text in any tile field is shown as text.

**Acceptance criteria:**
- [x] `QueryResult.params` is the last field, default empty; `run_query` stores `list(params or [])`. The `query_metric` tool output and an offline trace are unchanged (TC-SEC-10). No `QueryResult` is serialised whole.
- [x] One `<dialog>` per tile, written at build time. The SQL and parameters are the recorded `result.sql` and `result.params`, in `<pre>` as escaped text; the source is the curated file's name only; the first 20 rows, then "N more"; the request with its resolved dates. A to-date tile shows both queries.
- [x] A `refused`, `failed` or `not_yet` tile's dialog says no query ran and why, with the copy button `disabled`.
- [x] `dashboard_page.js` only opens and closes dialogs, copies (clipboard first, then selecting the query and `execCommand("copy")`), and writes the fixed lines "Copied" and "Could not copy; the query is selected, press Ctrl or Cmd+C". It writes with `textContent` only, finds elements with `getElementById` or a reference it holds, holds no data, and stores nothing (TC-SEC-01). Focus returns to the tile's Query button on close. *(Built, but left unticked for a ruling on one wording: the script also finds elements from a reference it holds with fixed words, `event.target.closest("button")`, `closest("dialog")` and `getElementsByClassName("status")` / `("queries")`; no selector is put together from text. What is copied is each query's SQL followed by its "Parameters: [...]" line.)* *(Ticked on the arbiter's reading, 2026-12-18: `closest` and `getElementsByClassName` with fixed words on a held reference build no selector from text, which is what the criterion protects.)*
- [x] Head order: charset, policy, title, style, script. The policy is exactly `default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; base-uri 'none'; form-action 'none'`. The `.css` and `.js` are read as UTF-8, line ends normalised to LF, and hashed exactly as placed (TC-SEC-04).
- [x] No `style=""` or `on…=""` attribute; system fonts only; icons as inline `<svg>` with no `xmlns`, `href` or `style`; a fixed `<title>`. Element ids come from the tile's position (`t1`, `t2`, ...).
- [x] Hostile text is tested where it can still land (TC-SEC-02a): as a valid entry's title, and as row values, column names, a warning, a refusal sentence and a failure kind in hand-built results, the parsed page holds only allow-listed tags and attributes and shows each string as text. As a `where` value, a metric name, a period or an unknown key, the entry is ignored: the string is nowhere in the page, and its stderr line holds it only in `metric_data.show`'s quoted form with no raw control character.
- [x] The whole suite is green; CK-3 is empty; `dashboard_page.py` and `dashboard_page.js` are each at most 300 lines.

**Likely files:**
- `harness/sql_runner.py` - the `params` field
- `harness/dashboard_page.py` - dialogs, the policy and its hashes, the script block
- `harness/dashboard_page.js` - dialogs and copy
- `harness/dashboard_page.css` - the dialog, focus ring, narrow-screen rule

**Files changed:**
- `harness/sql_runner.py` - `QueryResult.params` (last field, default empty); `run_query` stores a copy
- `harness/dashboard_page.py` - the Query button on every card; one `<dialog>` per tile (`_dialog`, `_query_lines`, `_rows_table`, `_request_words`); the policy meta tag and its two hashes (`_hash`, `_block`); the script block; `SCRIPT_FILE`, `ROWS_SHOWN`
- `harness/dashboard_page.js` (new) - opens and closes the pop-ups, returns focus, copies the query
- `harness/dashboard_page.css` - additions: buttons, the focus ring, the dialog, a narrow-screen rule
- `tests/test_dashboard_page.py` (new) - TC-060 to TC-067 (19 tests)
- `tests/test_dashboard_security.py` (new) - TC-SEC-01, TC-SEC-02a, TC-SEC-03, TC-SEC-04, TC-SEC-10 (43 tests)
- `tests/dashboard_support.py` - additions: `HOSTILE`, `DIALOG_PARTS`, `Dialogs`, `read_dialogs`
- `tests/test_dashboard_build.py` - TC-012 only: "script" left the list of tags the page must not hold, and the test now expects exactly one; T-004 replaces "the page has no script". This file is outside the footprint written above.

Notes for T-005: `harness/dashboard_page.py` is at 292 of 300 lines, so the panel, the paste lines, the info icon and the tooltip cannot be added to it; where they go needs the user's decision before T-005 starts. `dashboard_page.js` is at 97 lines. The parameters are shown as `Parameters: ` and a JSON list (a date as its ISO text); the request is shown as JSON with `metric`, `where`, `period`, `from`, `to`. The dialogs sit after the grid, outside the cards, so a card's own texts are unchanged. T-004 adds no icon, so there is no `<svg>` in the page yet. The script listens for `click` and for the dialogs' `close` event; Escape is the dialog's own behaviour, so there is no `keydown` listener yet (TC-085 expects one, for the tooltip).

---

### T-005: Configure switches with paste lines, the info icon, the README

| Field | Value |
|:------|:------|
| **Blocked by** | T-004 |
| **Status** | done |
| **Size** | M |
| **Stack** | backend |
| **Test cases (written first)** | E2E-010, TC-080 to TC-088, TC-SEC-02b, TC-SEC-09 |
| **Requirements** | R-007 (the panel, the paste lines), R-011 (controls), R-012 (the full page at both dates), R-013, A-3 |
| **Decisions** | D-4, D-5 (A-3), D-11, D-13, D-17, DA-1, SA-1, SA-2, SA-8, PA-1 (the panel's line) |
| **Contract goal** | G-4, G-5, G-6 |
| **Invariants that bite** | I-8 (the README), I-10, I-11 |
| **Wave** | 5 |
| **Footprint** | `harness/dashboard_page.py`, `dashboard_page.js`, `dashboard_page.css`, `harness/__main__.py` (docstring), `README.md`, `docs/architecture.md`; `tests/test_dashboard_configure.py`, `tests/test_dashboard_readme.py` (new); `tests/dashboard_support.py` |

**What it delivers:**
"Configure tiles" opens a panel with a Show switch for every tile. Flipping one shows or hides the tile at once, updates the count and the ranks, and shows the lines to paste into `dashboard.toml`. An info icon beside each title shows the metric's definition as one line above the card. The README says how to build the page and write the file. After this task the feature is ready for verify.

**Acceptance criteria:**
- [x] The panel lists every tile, hidden ones included, with a labelled checkbox, its source, and the line "Hidden tiles are still in this file" (SA-8). When entries were ignored, the panel holds the element `ignored` ("N entries in dashboard.toml were ignored") and one line saying the paste lines leave them out (PA-1). Each checkbox carries its prepared lines for on and for off, written at build time as escaped attribute values. *(The panel lists the tiles in configured order: `metrics.toml` order, then the file's extra tiles, so the paste lines keep the file's order.)*
- [x] The paste block holds every `[[tile]]` entry the file needs for the switches as they stand: nothing for an untouched automatic tile, `enabled = false` for a tile that is off, the whole entry for an extra or changed tile, and nothing for an ignored entry. Titles and `where` values are written as TOML strings; the text parses with `tomllib` and loads back to the same tiles (TC-082). *(An entry without a title that only switched its tile off needs no entry once the tile is on again, so its on-lines are empty too. With nothing to paste the block shows one TOML comment line, kept in `data-empty`.)*
- [x] The script shows or hides a tile with the `hidden` attribute, rewrites the count and the ranks of visible tiles, and rebuilds the paste block by joining prepared lines; all with `textContent`. The page stores nothing (D-11). *(It also sets `aria-expanded` on the Configure button with `setAttribute`. The header's count is a `<span class="shown">` inside `built`. Checked by text tests and against a stand-in DOM in node; a real browser is M-05.)*
- [x] Each tile has an info button with `aria-label`, `aria-describedby` and the description from `metrics.toml`. One tooltip element; the script fills it with `textContent`, places it above the card with classes or `style.setProperty`, and hides it on leaving, Escape and scroll. If a Lucide icon path is copied in, its ISC licence line is kept as a comment. *(Placed with `style.setProperty("left" | "top")` only. Also shown on a tap and hidden by the next tap elsewhere.)*
- [x] Every control has a name and can take focus; better and worse are words (TC-084).
- [x] `README.md` gains a "Dashboard" section: `python -m pydantic_agent dashboard [--as-of DATE]`, where the page lands, `dashboard.toml` and its keys, the period names, keeping a switch by pasting, that an invalid entry is ignored and reported, and that hidden tiles are still in the file. Nothing else in the README changes.
- [ ] `docs/architecture.md` gains the four module rows, `dashboard` in the `__main__.py` row, and the stores `dashboard.toml` and `dashboards/`. The `__main__` docstring names `dashboard`. *(Met with six module rows, not four: design BA-9 added `dashboard_dialogs.py` and `dashboard_panel.py`. The rest is as written.)*
- [ ] E2E-010 and TC-088 pass at both as-of dates. The whole suite is green; CK-3 and CK-4 pass; CK-5 shows every dashboard file at most 300 lines. *(E2E-010 and TC-088 pass at both dates; 1,558 pass; CK-3 is empty; CK-5: the largest dashboard file is `dashboard.py` at 243 lines, the script 217. CK-4 as written is not met to the letter: the diff also holds the two modules of BA-9, `tests/test_pydantic_cli.py` (BA-4) and ADR 0005, each approved.)*
- [ ] The checkpoint message gives the user the verify set-up and M-01 to M-11 from `test-plan.md`, including rebuilding the lake for both dates first. *(The orchestrator's to send; the build ran as a subagent and cannot reach the user.)*

**Likely files:**
- `harness/dashboard_page.py` - the panel, prepared lines, info buttons, the tooltip element
- `harness/dashboard_page.js` - switches, count, ranks, paste block, tooltip
- `harness/dashboard_page.css` - the panel, the tooltip
- `README.md`, `docs/architecture.md`, `harness/__main__.py` (docstring)

**Files changed:**
- `harness/dashboard_dialogs.py` (new, BA-9) - the Query pop-up markup moved out of `dashboard_page.py` unchanged (`dialog`, `_query_lines`, `_rows_table`, `_request_words`, `ROWS_SHOWN`), and the one escape function, now `text`; BA-10: `_for_reading` rounds a decimal row value to 2 places and the line "Values are rounded to 2 decimal places for display."
- `harness/dashboard_panel.py` (new, BA-9) - `panel_lines` (the Configure button, the panel, one switch per tile, the notes of SA-8 and PA-1, the paste block), `entry_lines` (a tile's `[[tile]]` entry, shown or not), `ignored_words`
- `harness/dashboard_page.py` - keeps the document, header and cards; adds the info button (`_info_button`, `INFO_ICON`), the tooltip element, the count's own element in the header, and an empty rank place on a switched-off tile that would be ranked; the element `ignored` moved into the panel
- `harness/dashboard_page.js` - the Configure button, the switches (count, ranks, paste lines), the definition tooltip, a `keydown` listener
- `harness/dashboard_page.css` - additions: the panel, the switches, the info icon, the tooltip, the rounding line
- `harness/__main__.py` - the docstring names `dashboard [--as-of DATE]`
- `README.md` - the new "Dashboard" section only
- `docs/architecture.md` - six module rows, `dashboard` in the `__main__.py` row, the stores `dashboard.toml` and `dashboards/`
- `tests/test_dashboard_configure.py` (new) - E2E-010, TC-080 to TC-085, TC-088, TC-SEC-02b, TC-SEC-09 (18 tests)
- `tests/test_dashboard_readme.py` (new) - TC-086, TC-087, TC-SEC-09 (12 tests)
- `tests/dashboard_support.py` - additions: `Controls`, `read_controls`
- `tests/test_dashboard_build.py` - `MODULES` only: the two new modules join the list TC-009 checks. This file is outside the footprint written above.
- `tests/test_dashboard_page.py` - BA-10 only: TC-061, TC-062 and TC-064 expect a decimal row value rounded to 2 places (the helper `cells`), TC-061 expects the rounding line, and two new tests pin the rounding. Outside the footprint written above.
- `tests/test_dashboard_security.py` - the allow-lists of TC-SEC-02a gain the tags and attributes the panel and the icon add to the template (`ul`, `li`, `input`, `label`, `svg`, `circle`, `path` and 18 attributes). Outside the footprint written above.

Notes for verify and review: the rule "would be ranked" is written a second time in `dashboard_page._rank` because `dashboard._is_ranked` is private and `dashboard.py` is outside this task's footprint. The escape function lives in `dashboard_dialogs.py`, the lowest of the three page modules, so the other two can import it without a circle. The script could not be run in a real browser from the build's sandbox; M-05, M-07 and M-08 are its first real run.

---

## Where each requirement, decision and case lands

Every automated case belongs to exactly one task: T-001 has E2E-001 to E2E-006, TC-001 to TC-013 and TC-SEC-07; T-002 has TC-020 to TC-035, E2E-011 and TC-SEC-08; T-003 has E2E-007 to E2E-009, TC-040 to TC-049, TC-SEC-05 and TC-SEC-06; T-004 has TC-060 to TC-067, TC-SEC-01, TC-SEC-02a, TC-SEC-03, TC-SEC-04 and TC-SEC-10; T-005 has E2E-010, TC-080 to TC-088, TC-SEC-02b and TC-SEC-09. The manual cases M-01 to M-11 belong to verify.

### Requirements and amendments

| ID | Task | Test cases |
|---|---|---|
| R-001 | T-001 | E2E-001, E2E-002, E2E-003, E2E-005 |
| R-002 | T-001 | TC-004, TC-007, E2E-001 |
| R-003 | T-003 | TC-040, TC-041, TC-042, TC-044, E2E-008 |
| R-004 | T-001, T-002, T-003 | TC-005, TC-020, TC-021, TC-022, TC-042 |
| R-005 | T-001, T-002 | TC-007, TC-025, TC-026 |
| R-006 | T-002 | TC-027, TC-028 |
| R-007 | T-003, T-005 | E2E-009, TC-046, TC-080, TC-081, TC-082; M-05, M-06 |
| R-008 | T-002, T-003 | TC-029 to TC-035, E2E-011, TC-044, E2E-007 |
| R-009 | T-004 | TC-061 to TC-065; TC-085 (T-005); M-02, M-03, M-04 |
| R-010 | T-001 | TC-008, E2E-005 |
| R-011 | T-001, T-004, T-005 | TC-012, TC-066, TC-067, TC-084; M-01, M-08, M-09 |
| R-012 | T-001, T-002, T-005 | TC-006, TC-023, TC-028, TC-088 |
| R-013 | T-005 | TC-086, CK-1 |
| A-2 | T-002 | TC-025 |
| A-3 | T-005 | TC-083, TC-SEC-02b; M-07 |
| A-4 | T-003, T-005 | E2E-007, TC-044, TC-049, TC-080 |
| A-5 | T-002 | TC-029 to TC-035, E2E-011 |
| A-6 | T-002 | TC-025 |
| DA-1 | T-001, T-005 | E2E-001, E2E-005, TC-086 |
| N-1 | T-001, T-004 | E2E-004, TC-012, TC-067, TC-SEC-01 |
| N-2 | T-001, T-004 | TC-009, TC-006, TC-061 |
| N-3 | T-001, every task | TC-010, CK-3 |
| N-4 | T-002, T-003 | TC-032, TC-033, TC-044, E2E-007 |

### Design decisions

| ID | Task | Test cases | | ID | Task | Test cases |
|---|---|---|---|---|---|---|
| D-1 | T-001 | TC-009 | | D-14 | T-004 | TC-060, TC-061 |
| D-2 | T-001 | TC-001, TC-002, E2E-004 | | D-15 | T-001 | TC-003 |
| D-3 | T-002 | TC-020, TC-021, TC-023, TC-024 | | D-16 | T-001, T-004 | TC-009, TC-012, TC-SEC-02a |
| D-4 | T-003, T-005 | TC-046, E2E-009, TC-080 | | D-17 | T-004, T-005 | TC-066, TC-SEC-01, TC-081 |
| D-5 | T-002, T-005 | TC-025, TC-083 | | D-18 | T-004 | TC-066 |
| D-6 | T-002 | TC-027 | | D-19 | T-004 | TC-SEC-04, TC-067 |
| D-7 | T-003 | E2E-008, TC-043 | | D-20 | T-001 | TC-004 |
| D-8 | T-001 | TC-003, TC-008 | | D-21 | T-002 | TC-031 |
| D-9 | T-002 | TC-022, TC-026 | | D-22 | T-003 | TC-043, TC-044, TC-049 |
| D-10 | T-001 | TC-011, TC-SEC-07 | | D-23 | T-002, T-003 | TC-030, TC-045, TC-SEC-05 |
| D-11 | T-005 | TC-081, TC-082; TC-SEC-01 (T-004) | | D-24 | T-002, T-004 | TC-SEC-08, TC-061 |
| D-12 | T-003, T-004 | TC-043, TC-047, TC-064 | | D-25 | T-001 | E2E-005 |
| D-13 | T-001, T-004, T-005 | TC-001, TC-003, TC-060, TC-087, CK-4 | | | | |

### Amendments approved with the plan

| ID | What | Task | Test cases |
|---|---|---|---|
| PA-1 | An invalid entry is ignored and reported | T-003, T-004, T-005 | E2E-007, TC-044, TC-045, TC-048, TC-049, TC-SEC-05, TC-SEC-06, TC-SEC-02a, TC-080 |
| PA-2 | `not_yet`: "No complete month yet" | T-002 | TC-035, E2E-011 |
| PA-3 | A broken `harness.toml` is one line and exit 2 for `ask` and `eval` | T-001 | TC-013, TC-001 |
| PA-4 | What the problem count covers | T-002 | TC-034, E2E-011; E2E-010 (T-005) |
| PA-5 | Zero change reads "no change" | T-002 | TC-025, TC-027 |
| PA-6 | To-date tile with no earlier data | T-002 | E2E-011, TC-033 |
| PA-7 | Failed tile: kind on the tile, message on the terminal | T-002 | TC-032, TC-SEC-08 |
| PA-8 | Heading "No data for this period" | T-002 | TC-030 |

### Security amendments

| ID | Finding | Task | Test cases |
|---|---|---|---|
| SA-1 | F-1 | T-004, T-005 | TC-SEC-01, TC-SEC-03, TC-SEC-02b |
| SA-2 | F-2 | T-004, T-005 | TC-SEC-02a, TC-SEC-02b, TC-SEC-03 |
| SA-3 | F-3 | T-004 | TC-SEC-04, TC-067; M-01 |
| SA-4 | F-4, design point 1 | T-002, T-003 | TC-032, TC-033, TC-SEC-05 |
| SA-5 | F-4 | T-003 | TC-043, TC-SEC-05, TC-SEC-06 |
| SA-6 | F-5 | T-001 | TC-SEC-07 |
| SA-7 | F-6 | T-001, T-002 | E2E-005, TC-SEC-08 |
| SA-8 | F-7 | T-005 | TC-SEC-09, TC-086 |
| SA-9 | F-8 | T-004 | TC-060, TC-SEC-10 |
| SA-10 | design point 4 | T-001, T-004 | TC-012, TC-067 |

**Could not be mapped:** nothing. Three items are proven only in part by pytest and finished by hand at verify, because no browser test tool exists: R-009 (copy, closing, focus return), R-011 (keyboard use, visible focus, stacking) and A-3 (where the tooltip sits). Amendment A-1 and design OQ-2 belong to the monitor and are not planned here.

## Plan decisions

Made by the orchestrator while planning, each grounded in the spec, design or review. None changes an approved requirement or decision. P-1 and P-2 were confirmed by the user with the plan.

| # | Decision | Why |
|---|---|---|
| P-1 | The page has fixed ids and class names for the tests to read (`test-plan.md`, "Page contract") | The page is checked with `html.parser`; without fixed hooks every test would break on a style change |
| P-2 | `harness/sql_runner.py` changes in T-004, not T-001 | The `params` field is first needed by the pop-up; it keeps the tracer bullet thin |
| P-3 | TC-SEC-02 is split into TC-SEC-02a (T-004) and TC-SEC-02b (T-005) | The description and the paste lines reach the page only in T-005; each half belongs to one task |
| P-4 | The page holds every tile, hidden ones too, in display order. Ranks written at build count visible tiles; the script renumbers them when a switch flips | D-4 and R-006 together; matches the prototype |
| P-5 | Hostile text is tested where it can still land after PA-1: a valid title, a description, values and messages in hand-built results (all on the page), and the terminal line of an ignored entry (quoted by `metric_data.show`) | An ignored entry writes nothing into the page, so the review's TC-SEC-02 could no longer place hostile text through one |
| P-6 | Tests reuse `tests.pydantic_support.run_command` and point `[lake] root` at the session lake. The `not_yet` cases build their own lake as of 2026-01-20 once per module | DA-1; `curated_lake` holds only 2026-04-30 and 2026-05-14 and `tests/conftest.py` is not edited |
| P-7 | Ignored-entry lines go to stderr, in file order, one per entry; entry 1 is the first `[[tile]]` in the file. Stdout keeps the path and the problem count | PA-1 says "prints one line"; stderr keeps stdout's first line the path, as R-001 says |
| P-8 | An invalid untitled entry leaves its metric's automatic tile as it was | "Only well formed entries must be considered" (the user, PA-1) |
| P-9 | The 50-tile cap counts every `[[tile]]` entry, valid or not | D-12's cap is a whole-file check made before any entry is checked against the data |

## For the user

Decided with the plan and no longer open: the problem count (PA-4), the invalid entry (PA-1), the to-date tile with no earlier data (PA-6), the failed query's message (PA-7), the zero change (PA-5), `load_config` and a broken `harness.toml` (PA-3), the no-data wording (PA-8), the first month of data (PA-2), R-005's example (corrected), and the missing-file message naming the first version (accepted).

Still open, each with the plan's choice:

1. **Where the list of ignored entries is carried.** Some entries are found invalid while reading the file (shape and types), others only with the as-of date and the data (`check_request`, `value_problem`). The page and the command both need the whole list. Plan: `Dashboard` gains one field, `ignored` (position and reason), filled by `build_dashboard`. This adds a field to the design's data model, which PA-1 implies but does not spell out.
2. **Where the ignored-entry lines print (P-7).** Plan: stderr, so stdout's first line stays the page's path. Say if they should be on stdout.

To keep in mind, not choices:

- **The curated file as of 2026-04-30 on disk is stale.** `units_sold` fails on it with a database error (`fact_order_lines` there has no `order_date`). Verify must start with `init-lake` for both dates, or that tile will read "The query failed". The test fixture builds its own lake and is not affected.
- **`harness/dashboard_page.py` may reach 300 lines.** It renders five parts and writes the file. The build stops and reports if it does; splitting it needs the user's decision.
- **The paste block drops an ignored entry.** The panel says so in one line (PA-1). A user who pastes without reading it loses that entry's text from the file.
