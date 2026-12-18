# Code review: dashboard-tile

> 2026-12-18, on `feature/dashboard-tile` at `54aedbf` against `main` (`c392fbf`): `git diff main...HEAD`, seven commits. Reviewed by Claude Opus 5.5, briefed as a different model from the writer (`.sdlc/config.yaml` has no `models.review`). The skill's installed link is broken; its text was read from `BobTheBuilder-status/bob-review/` and followed. Where it says to ask the user or launch a sub-agent, the reviewer did the work itself and lists the open points at the end. No model was called, nothing was installed, no key was read, no git command that writes was run. Scratch work was under `$TMPDIR` only (`git archive` copies of `main` and `HEAD`, scratch projects reading the main checkout's lake read-only). `evals/results/` and `runs/` were not opened.

## TL;DR

- **Approve, with follow-ups.** No Critical or Major finding. The finding that matters most is **CR-1**: a change that rounds to zero is not "no change". The badge reads "▲ 0.0 points · worse" or "▲ 0.0% · better", which contradicts itself (A-6 covers only an exact zero). Confirmed by running it.
- Findings: **0 Critical, 0 Major, 6 Minor, 10 Nit.** Three of the Minor findings (CR-1, CR-2, CR-3) are places where the approved rule gives a misleading tile. Each needs the user's word before a fix. V-1 and V-2 from verify are confirmed, and each turns out a little wider than reported (CR-4, CR-5).
- Nothing has to change before the PR phase. The follow-ups are small page and period changes, each a task with a test.
- Strong points: the period arithmetic, numbers, ranking, escaping, policy and paste text all held under hostile and edge inputs. 23 of 24 mutations were caught, and the one that survived does not change behaviour. The whole suite passed here: **1558 passed** (129 s).

## Verdict: Approve

## Summary

The code is careful and close to the design and its many amendments. Every value enters the page through one escape function. The script sets text and visibility only. The policy is exactly SA-3's, and its hashes match what is placed. The paste lines round-trip through `tomllib` for every hostile string tried and for 20,000 random strings. Every tile error is that tile's own state, with its detail on the error stream. The shared-code changes are as approved and alter nothing an agent sees. The tests are strong: they go through public seams, take expected numbers from direct `run_metric` calls, and catch almost every behaviour change tried. The open points are about presentation. In three cases the agreed rule gives a misleading tile.

Verification status: verify run-1 is green on `21b8f2c`. The one later commit, `54aedbf`, adds only verify records. The reviewer re-ran the whole suite at `54aedbf`: **1558 passed**. The user's own checks M-10 and M-11 are still open. Not an AI feature: no prompt, no golden data, no evals.

## Findings

### Confirmed defects and gaps

| # | Severity | Category | Stack | File | Line | Finding | How confirmed | Suggested fix |
|---|---|---|---|---|---|---|---|---|
| CR-1 | Minor | correctness (display) | backend | `harness/dashboard_page.py` | 205-214 | "No change" is shown only when `change == 0` exactly (A-6, PA-5). A change that is not zero but rounds to zero at one decimal gets an arrow and a verdict: "▲ 0.0 points · worse", "▲ 0.0% · better", "▼ 0.0% · worse". The badge contradicts itself. Ranking is not affected. | Ran `_change_lines` on hand-built results: `refund_rate` with change 0.04 points gives `▲ 0.0 points · worse`; `net_revenue` with percent 1e-7 gives `▲ 0.0% · better`. | Treat a size that formats as "0.0" as "no change": compute `size` first and take the `no change` branch when `round(abs(x), 1) == 0`. A-6 says "exactly zero", so this needs the user's word (see Decisions). Add a test with change 0.04 points. |
| CR-2 | Minor | correctness (period rule) | backend | `harness/dashboard_periods.py` | 68-75, 98-102 | A to-date period ending on the last day of its month is compared with the previous period held to that day number. So as of 2026-04-30, month to date is 1 to 30 April against **1 to 30 March** (31 March is left out). As of 2026-05-31, quarter to date is 61 days against 1 January to 28 February (59 days). As of 31 March it is 31 days against 28. This follows the design's rule ("held to that month's last day"), and TC-023 pins `2026-03-30`, so it is not a defect against the design. A reader still expects a whole April against a whole March. | `resolve_period` run for 2026-03-31, 2026-04-30, 2026-05-31, 2024-02-29, 2026-01-31, 2026-12-31 and more (output in the reviewer's scratch run). Every date is otherwise correct, including leap years and year boundaries. | If the user agrees: when `as_of` is the last day of its month, end the previous period on the last day of the month one period back. For example 30 April gives 1 to 31 March, and 31 May for a quarter gives 1 January to 28 February, which is already right. Change TC-023's expectation with the user's word. |
| CR-3 | Minor | correctness (A-2) | backend | `harness/dashboard.py`; `harness/dashboard_page.py` | dashboard.py 127-132, 135-143; dashboard_page.py 202-203 | For a rate (A-2: change shown in points), a previous value of 0.0% gives "no comparison · March 2026 was zero". The points change is well defined, for example 0% to 2% is +2.0 points. BA-6's "was zero" rule was written for percent changes. It removes the badge from rates too. | By reading, plus `change_between(5, 0) == (5, None)` (run). The whole-period path gets the same from the SQL `NULLIF` (`metric_query.py:139`). | For `unit == "percent"`, show the points badge whenever `change` is not None, and leave the tile unranked (no percent). This needs the user's word, since it changes BA-6 for rates. |
| CR-4 | Minor | usability (confirms V-1) | backend | `harness/dashboard_dialogs.py` | 56-64, 89-95 | V-1 is confirmed. In a to-date tile's pop-up the two result tables have no caption. It is wider than reported: the "Request" block shows only the current period's `from` and `to`. The previous period's dates appear only inside the second "Parameters" list, so nothing in words says which query is the comparison. | By reading the code, and the real QTD page built as of 2026-05-14 in a scratch project. | Put a caption on each table with its days (`period.label`, `period.previous_label`). Add `previous_from` and `previous_to` to the request block when there is a previous period. |
| CR-5 | Minor | usability (confirms V-2) | backend (page script) | `harness/dashboard_page.js` | 147-153 | V-2 is confirmed, with a correction. `top = max(EDGE, box.top - height - GAP)` pins the line at 8 px whenever the card's top is less than about 40 px from the window's top. When the card is scrolled partly above the window (`box.top < 0`), the line then covers whatever part of the card is visible, not only its title band. A scroll hides it, so only the resting state matters. | By reading. Not run in a browser by the reviewer. | If there is no room above, place it below the title band: `box.top + band.offsetHeight + TIP_GAP`. Or accept it as monitor O-7 does. |
| CR-6 | Minor | readability (one copy of a rule) | backend | `harness/dashboard_tiles.py`; `harness/dashboard_panel.py` | tiles 84-86; panel 62, 79 | "This tile stands in an automatic tile's place" is coded three times as `tile.key == tile.metric` (once with `position > 0`). Each copy relies on the convention that an extra tile's key is `entry N`. If one changes and the others do not, the paste lines or the panel order go wrong without notice. | By reading. | Use one predicate in `dashboard_tiles` (for example `stands_for_metric(tile)`: `tile.key == tile.metric`), and base `changes_automatic_tile` on it. Use it in `entry_lines` and `_configured_place`. |
| CR-7 | Nit | error handling (pre-existing) | backend | `harness/config.py` | 116-119 | A wrongly typed value inside a valid table, such as `[lake] root = 5`, still ends in a `TypeError` traceback (exit 1) for `dashboard`, and for `ask` too. It does the same on `main`, so it is not a regression. PA-3's "one line everywhere" covers only TOML syntax, a missing file, and (T-001) non-table sections. | Ran both versions with that file: traceback on both. | In `_settings`, check that `root` is a `str` and raise `ConfigError("lake root must be a string ...")`. Optional. |
| CR-8 | Nit | interface size | backend | `harness/dashboard_panel.py`; `harness/dashboard.py` | panel 29, 59; dashboard 127 | `ignored_words` and `entry_lines` are public but no other module or test calls them. `change_between` is public for one unit test (TC-024), which tests the helper rather than the tile. | `grep -rlw` over `harness`, `pydantic_agent` and `tests`. | Make the panel's two names private. Leave `change_between` public or test it through a to-date tile (TC-023 already does). |
| CR-9 | Nit | design (rule keyed on a label) | backend | `harness/dashboard.py`; `harness/dashboard_periods.py`; `harness/dashboard_tiles.py` | dashboard 181-183; periods 17-18, 41-48; tiles 22 | `not_yet` is decided by comparing `period.kind`, a display label ("last complete month"), so renaming a label would change the rule. The period names also live twice: `PERIOD_NAMES` in tiles and the if-chain in periods. | By reading. | Decide `not_yet` on `tile.period`, or on a `Period` field that is not a label. Optional. |
| CR-10 | Nit | dead code / comment | backend | `harness/dashboard_page.py` | 111-113 | `Path.read_text` already turns `\r\n` and `\r` into `\n` (universal newlines), so the two `.replace` calls never change anything. The comment credits them with the normalisation. The behaviour is right: mutation M20 (removing them) is equivalent, which is why it survived. | Mutation M20 and reading. | Keep them as a belt, but reword the comment ("text mode already normalises; kept explicit for SA-3"). Or drop them. |
| CR-11 | Nit | formatting | backend | `harness/dashboard_page.py` | 92-98 | A negative value that rounds to zero keeps its sign: `-0.00`, `-0.0%`, `-0`. The pop-up already fixes this for rows (`dashboard_dialogs.py:83`). The tile does not. | Ran `format_value(-0.004, "currency")`, `(-0.04, "percent")`, `(-0.4, "count")`. | Round first and add `0.0`, as the pop-up does. |
| CR-12 | Nit | docs (stale) | docs | `docs/adr/0005-...md` | 7 | The decision line names `python -m harness dashboard`. DA-1 made `python -m pydantic_agent dashboard` the documented form. | By reading. | Name the `pydantic_agent` form, or say "either version's command line". |
| CR-13 | Nit | docs (missing rule) | docs | `README.md` | Dashboard, `title` row | The README gives the 80-character cap but not that a title must hold printable characters only (SA-5). Such a title is ignored with "title must hold printable characters only." | By reading, and the hostile build in a scratch project (entry 12 ignored). | Add "printable characters only". |
| CR-14 | Nit | message consistency | backend | `harness/config.py` | 85, 100-105 | The same problem reads differently for different commands. `dashboard` prints `harness.toml: lake must be a table ...`. `ask` and `eval` print `lake must be a table ...` with no file name, because `load_config` does not add the prefix that `load_settings` does. | Ran both on a file with `lake = "x"`. | Add the prefix in `_table`, or in `load_config` as well. |
| CR-15 | Nit | error handling | backend | `harness/dashboard_tiles.py` | 57 | A `dashboard.toml` that is a broken link counts as "no file" (`Path.exists` follows the link), so its tiles go silently. | By reading. | `if not path.exists() and not path.is_symlink()`, so that the open fails with one line and exit 2. |
| CR-16 | Nit | robustness (script) | backend (page script) | `harness/dashboard_page.js` | 182 | The click handler calls `event.target.closest("dialog")` without the guard `pressed` has (line 24) for a target with no `closest`. Real clicks always land on an element, so it is harmless. | By reading. | Return early when `!event.target.closest`. |

### Suspicions (not confirmed)

| # | Area | Where | What might be wrong | Why not confirmed |
|---|---|---|---|---|
| S-1 | numbers | `harness/dashboard.py:132` | `100.0 * change / previous` raises `TypeError` when the metric layer returns `Decimal` values (`float * Decimal`). Every curated column is `DOUBLE` today (`harness/warehouse.py:36-41`), so it does not happen now. If it did, the per-tile catch would show "The query failed · TypeError" on every to-date tile, with exit 0 and the detail on the error stream. That is visible but easy to read as a data problem. | No current metric returns a decimal. Confirmed only with a direct call: `change_between(Decimal("5.5"), Decimal("2"))` raises. |
| S-2 | keyboard | `harness/dashboard_page.js:203-217` | Tabbing to an info icon that is off screen makes the browser scroll it into view. The `scroll` listener may then hide the definition that `focusin` has just shown. | Needs a real browser. Verify focused the icon by script (M-07, M-08). |
| S-3 | wording | `harness/dashboard.py:177-178`, `:91-93` | A programming error in one tile, or in an entry's check, reads "The query failed" with the error's kind, though no query failed. It is not swallowed: it is printed in full on the error stream and counted as a problem. This is exactly what I-12 and PA-7 ask for. Only the heading's words are imprecise. | A choice, not a defect. |

## What was checked and found sound

1. **Periods** (`dashboard_periods.py`). `resolve_period` was run for 13 as-of dates (month ends of 28 to 31 days, 2024-02-29, 1 January, 31 December, 1 July, quarter first months) and for nine fixed ranges. Month and quarter ends, leap years, year wraps in `_months_back` (January minus 1 or 3) and labels are all right. Quarter to date in a quarter's first month (as of 2026-04-30 or 2026-07-01) compares with the same days of the quarter's first month one quarter back. Fixed ranges are compared only when they are exactly one month or quarter (D-9). A reversed range or a week date (`2026-W14-3`, which `date.fromisoformat` accepts) is caught by `check_request` first and ignored with the metric layer's sentence. An as-of date before the data exits 1 (`parse_as_of`). A last complete month or quarter before `START` is `not_yet`. The one questionable rule is CR-2.
2. **Numbers.** Whole periods take `change` and `percent_change` from the metric layer's own SQL (`metric_query.py:137-139`). To-date tiles use the same formula, `100 × change / previous`, with a signed divisor, which matches `NULLIF(previous_value, 0)`. With a negative previous value the arrow follows `change` and the size is `abs(percent)`: -100 to -50 reads "▲ 50.0% · better". A previous of zero gives no percent, and a null value is `no_rows`. Currency, percent and count formats were checked on negative, 1e15 and 1e-9 values, with CR-1 and CR-11 as the only oddities. A real build as of 2026-05-14 with QTD and MTD tiles for currency, count, rate and ratio metrics gave the expected states: QTD `incomplete` and unranked, MTD `refused` with the metric layer's sentence.
3. **Ranking.** `sorted` is stable, so equal sizes keep their configured order. Only `ok` tiles with a percent are ranked. A switched-off tile keeps its place among the ranked tiles, takes no number and has an empty rank element. The script's `renumber` walks the cards in page order over the tiles that carry a rank element, which is exactly the build's numbering (`rank_results`, `_rank`). Mutations M02, M12 and M16 were caught.
4. **Escaping and injection.** Every f-string that builds markup in `dashboard_page.py`, `dashboard_dialogs.py` and `dashboard_panel.py` was read. Values pass through `text` only. The only unescaped pieces are constants (`INFO_ICON`, `hidden`, `disabled`, `checked`) or strings already built with `text`. A scratch build used all nine `HOSTILE` strings as titles, a `where` value holding `"</script>`, U+202E and ESC, an entry key holding ESC, a title holding U+202E, a reversed range and a typo metric. The page holds exactly the template's tags and attributes, no `on*` or `style` attribute, one `script`, one `style`, and ids `t\d+` only, and every hostile title reads back as text. Terminal lines were checked with `cat -v` and come out as `repr` escapes, with no raw control characters. A title cannot hold NUL, control or direction characters (`isprintable`). A `where` value that is not in the data never reaches the page: it is ignored, and the terminal shows it through `show`. A 10,000-character title is refused, and a long value is cut by `show` (60) and `clean` (600). **Paste text:** `entry_lines` and `_toml_string` round-trip through `tomllib` for 22 hostile strings in `title` and in `where` (scalar and list) and for 20,000 random strings, including NUL, DEL, U+2028, NBSP and astral characters. No input adds a key or a second `[[tile]]`. A key that is not bare is quoted correctly, though `check_request` lets through only bare slice names, so that branch is defensive. The whole paste block and every switch's off lines parse back with `tomllib`. `text` living in `dashboard_dialogs.py` is the lowest module of the three, which avoids a cycle. Its docstring says why. A module of its own would be cleaner, but it would be a fourth module for one line (no change suggested).
5. **Policy and script.** The policy string is exactly SA-3's, and the hashes recomputed from the parsed blocks match. The head order is charset, policy, title, style, script. The CSS holds no `url(`, `@import` or `@font-face`, and `[hidden]` is `display: none !important`, so no rule can override a hidden tile. The script uses `textContent`, `hidden`, `classList`, `setAttribute("aria-expanded")` and `style.setProperty("left"/"top")` only (BA-12). It finds elements by id from build-written `aria-controls` and with fixed selectors. No page text becomes a selector, an attribute name or markup.
6. **Error handling.** Run with the command: no `metrics.toml` (exit 2, one line), `dashboard.toml` as a folder (2), not UTF-8 (2), not TOML with a line number (2), `tile = "x"` (2), a corrupt curated file (1, `IOException`), `dashboards` as a file (1), a project folder that cannot be written (1, `PermissionError`), no `harness.toml` (2), an unknown `[limits]` key (2), and as-of dates before the data, with no file, or written badly (1). By reading and by TC-SEC-07 with a failing `os.replace`: the temporary file is made with `mkstemp` in `dashboards/` and removed in `finally`, and the old page is kept. The page is mode 0600. No exception is swallowed: the two per-tile catches print their detail to stderr and mark the tile `failed` (S-3). The browser's clipboard refusal is the one intentional catch, and the code falls back to selecting the query.
7. **Shared code.** `config.py`: `ask` on `main` and on the branch, given six malformed `harness.toml` files. The only changes are the approved ones (PA-3 and T-001): a missing file, a TOML error and a non-table `lake` or `limits` are now one line with exit 2 where `main` gave a traceback. The `[limits]` messages and the profile error are unchanged in wording and order. `sql_runner.py`: `params` is the last field, defaulted, and a copy. No `asdict` or `__dict__` of a `QueryResult` exists, and TC-SEC-10 pins the tool output's keys. `metric_data.py`: `last_arrival` is the old two lines, bound, with names from `SOURCE_TABLES` only. `__main__.py`: `dashboard` is dispatched before `load_config`, and `--model` is ignored. N-3 holds: `git diff --stat` touches none of `loop.py`, `tools.py`, `answer_gate.py`, `answer_figures.py`, `evals.py`, `evals/`, `pydantic_agent/`, `lake.py` or `metrics.toml`.
8. **Design fit.** Six modules, each on the map with the dependencies it really imports. No SQL in any of them (TC-009 and grep). Code limits hold: no function over 40 lines, complexity 10 or more, nesting over 3 or more than 4 parameters, and no file over 300 lines (`dashboard.py` 243). Names are the product's terms (tile, as of, slice, entry, metric request). The small issues are CR-6, CR-8 and CR-9.
9. **README and architecture.** The README's example `dashboard.toml` was built at both dates with `python -m pydantic_agent` and `python -m harness`. Both exit 0. The headers name each version's command, and the counts read "11 of 12 tiles shown". The README matches the amendments: invalid entries are ignored and reported, hidden tiles stay in the file, and the command is the `pydantic_agent` form. `docs/architecture.md` has the six rows (BA-13) and the two data stores. The only doc nits are CR-12 and CR-13.
10. **Tests.** **Mutations** were run in a scratch copy from `git archive HEAD`, each break alone, against the 8 dashboard test files (241 tests):

| # | Break | Caught by (first failing test) |
|---|---|---|
| M01 | `_months_back` not held to the month's last day | `test_a_to_date_period_is_compared_with_the_same_days_before` |
| M02 | Rank by signed percent | `test_ranked_tiles_come_first_by_size_of_percent_change...` |
| M03 | Count hidden tiles' problems | `test_the_problem_count_leaves_out_switched_off_tiles` |
| M04 | PA-6: a refused previous query fails the tile | `test_a_page_as_of_20_january_has_no_complete_month_yet` |
| M05 | No backslash escape in paste strings | `test_the_prepared_lines_load_back_to_the_same_tiles` |
| M06 | No link refusal for `dashboards` | `test_a_dashboards_folder_that_is_a_link_is_refused` |
| M07 | No `-0.0` fix in pop-up rows | `test_the_dialogs_rows_show_decimal_values_rounded...` |
| M08 | A month ending on the as-of day not complete | `test_the_last_complete_month[...]` |
| M09 | TOML dates accepted for `from` and `to` | `test_a_wrong_type_is_an_ignored_entry...` |
| M10 | `not_yet` at `<=` START | `test_the_sample_file_builds_at_both_dates` |
| M11 | Wrong quarter label | `test_the_last_complete_quarter_as_of_14_may` |
| M12 | No empty rank element for a hidden ranked tile | `test_a_switched_off_tile_that_would_be_ranked...` |
| M13 | No `enabled = false` paste line | `test_the_paste_block_is_empty_of_entries...` |
| M14 | Refusal treated as failure | `test_the_sample_file_builds_at_both_dates` |
| M15 | Temporary file not removed | `test_a_failed_build_keeps_the_old_page...[os.replace]` |
| M16 | Exact zero gets an arrow | `test_a_change_of_exactly_zero_reads_no_change` |
| M17 | Rates in percent, not points | `test_each_ranked_tile_shows_its_change...` |
| M18 | `good_when` inverted | `test_each_ranked_tile_shows_its_change...` |
| M19 | `value_problem` before `check_request` | `test_what_the_metric_layers_checks_refuse_is_ignored...` |
| M20 | Line ends not replaced before hashing | **Survived, equivalent**: `read_text` already normalises (CR-10) |
| M21 | Title not trimmed | `test_a_title_is_trimmed_and_holds_at_most_80_characters` |
| M22 | Second untitled entry allowed | `test_each_kind_of_invalid_entry_is_ignored...` |
| M23 | P-8 fallback to the automatic tile dropped | `test_an_untitled_entry_found_invalid_at_build...` |
| M24 | Quarter-to-date previous end moved one month | `test_a_to_date_tiles_dialog_shows_both_queries...` |

Expected numbers come from direct `run_metric` calls (`tests/dashboard_support.py:68-76`), and expected words are written out from the spec. TC-024 and TC-085 test a helper or the script's text rather than behaviour. For TC-085 that cannot be avoided without a browser (OQ-1). Tests missing: a change that rounds to zero (CR-1), a rate from 0% (CR-3) and a negative value rounding to zero (CR-11). Leap years are not covered either, but they work (item 1).

### Security review: each finding answered

| Finding | Answered in code | Test |
|---|---|---|
| F-1 (Medium) script writes | `dashboard_page.js`: `textContent`, `hidden`, `classList` only; ids from position | TC-SEC-01, TC-SEC-02 |
| F-2 escaping contexts | one `text`; double-quoted attributes; charset first; fixed `<title>` | TC-SEC-02a/b, TC-SEC-03 |
| F-3 policy | exact string; normalised blocks; head order | TC-SEC-04 (and the reviewer's recomputation) |
| F-4 `dashboard.toml` | `type(x) is`; printable titles; 256 KB cap; check order; per-tile catch; `show` | TC-SEC-05, TC-SEC-06, M09, M19 |
| F-5 writing | date-only name; link and file refused; `mkstemp` and `os.replace`; cleanup | TC-SEC-07, M06, M15 |
| F-6 paths | `failed` state with the kind only; rebuilt command | TC-032, TC-SEC-08 |
| F-7 hidden tiles | panel line and README | TC-SEC-09 |
| F-8 shared code | `params` last, defaulted, a copy | TC-060, TC-SEC-10 |
| F-9 to F-11 (Info) | one `sql_runner.connect`; no package; nothing for the agent to read | TC-010, TC-009 |

Code-review hand-off notes from the security review: the grep for markup without `text` (done, item 4), the grep of the `.js` (done, item 5), "no `QueryResult` serialised whole" (done, item 7), "N-3 files untouched" (done), and the paste-line round trip for hostile titles (done, and it holds).

### Goal contract invariants

I-1 holds: the only edited existing test is the BA-4 usage line. I-2 holds: the suite runs offline. I-3 holds (item 8). I-4 holds (item 7). I-5 holds: E2E-004 blocks sockets, `load_config` and `open_model`, and the page loads nothing. I-6 holds (TC-009, `N-2`). I-7 and I-12 hold (TC-032, TC-033, S-3). I-8 holds for code. For the PR, see "Files out of scope". I-9 holds: no new dependency. I-10 and I-11 hold (items 4 and 5).

## Coverage

### Requirements

| Requirement | Tested | Built | Gap |
|---|:-:|:-:|---|
| R-001 command | Yes | Yes | |
| R-002 automatic tiles | Yes | Yes | |
| R-003 `dashboard.toml` (A-4) | Yes | Yes | |
| R-004 periods | Yes | Yes | CR-2 (month-end rule) |
| R-005 tile content (A-2, A-6) | Yes | Yes | CR-1, CR-3, CR-11 |
| R-006 ranking | Yes | Yes | |
| R-007 switches | Yes, script in the browser | Yes | |
| R-008 states (A-5) | Yes | Yes | |
| R-009 Query pop-up | Yes, copy in the browser | Yes | CR-4 (V-1) |
| R-010 header | Yes | Yes | |
| R-011 one file, keyboard | Yes, partly in the browser | Yes | M-08 full tab path, M-10 |
| R-012 same numbers | Yes | Yes | |
| R-013 tests, README | Yes | Yes | CR-13 |
| A-3 info icon | Yes | Yes | CR-5 (V-2), S-2 |

### Test plan

Every P0 and P1 case listed in `test-plan.md` (E2E-001 to E2E-011, TC-001 to TC-013, TC-020 to TC-035, TC-040 to TC-049, TC-060 to TC-067, TC-080 to TC-088, TC-SEC-01 to TC-SEC-10) has a test carrying its ID, and all of them pass. The plan's own gaps (browser behaviour, a real failing database) are covered at verify or by stubs, as the plan says.

## Verdict Rationale

The verdict is Approve because no finding is Critical or Major. No requirement, must-not rule, invariant or security finding is broken, and every always-Critical item was checked and is absent. The verdict is not Request Changes because the Minor findings concern presentation, and three of them (CR-1 to CR-3) need the user's choice before any fix. The verdict is "with follow-ups" because CR-1 to CR-5 are visible on real pages and each needs a small task with a test.

## Hand-off to PR Plan

### Suggested PR Groupings

| Suggested PR | Why together | Main files | Tasks | Notes |
|---|---|---|---|---|
| A: dashboard command and page | One feature with one command, built on itself. Its parts are not useful alone | `harness/dashboard*.py`, `.css`, `.js`, `harness/__main__.py`, `config.py`, `sql_runner.py`, `metric_data.py`, tests, README, `docs/` | T-001 to T-005 | It may be over a size limit. If it must be split: A1 shared code plus `config` (T-001's `load_settings`, `params`, `last_arrival`) first, then A2 the dashboard modules |

### Cross-PR Concerns

- **Migrations and backfills**: none.
- **API contracts**: `QueryResult.params` is added in the same PR as its only reader.
- **Feature flags**: none.

### Files Out of Scope for PRs

- `.sdlc/chart-output/**`, `.sdlc/monitor/**`, `.sdlc/definition-of-done.yaml` (commit `bcc6e11`): the records of two other features and a shared file, committed on this branch. They belong with their own features, or need the user's word to ride along.

## Could not check

- Browser behaviour: copy, focus return, the full tab path from a fresh page, S-2 and the live V-2 case. The reviewer used no browser, and verify's M-08 and M-10 remain.
- A curated file locked by a writer in another process. By reading, it is the same `duckdb.Error` path as the corrupt-file case (exit 1).
- A disk that fills during the write. Tested only by stubbing `os.replace`. The `finally` covers a failing `write` too, by reading.
- The `not_yet` page on a real January lake. It was not built here (that would have written a lake). TC-035 and E2E-011 cover it with the tests' `january_lake`.

## Decisions for the user

1. **CR-1**: should a change that rounds to 0.0 read "no change"? Recommended: yes (it widens A-6).
2. **CR-2**: should a to-date tile as of a month's last day compare with the whole previous month (30 April against all of March)? Recommended: yes.
3. **CR-3**: should a rate whose previous value was 0% show its points change, unranked? Recommended: yes.
4. **CR-4 and CR-5 (V-1, V-2)**: fix now as small tasks, or carry them to the monitor, where the tooltip is O-7?
5. **Files out of scope**: do the other features' `.sdlc` records go in this PR?
6. For the monitor (known, D-6 and OQ-2): rates rank by percent but show points. On the real page, refund rate is "#1 · largest change" with "▼ 2.1 points" above net revenue's "▲ 33.7%", so a reader cannot see why it is first. That bears on the user's reading test, M-11.
