# Tasks and test plan: lakehouse-data

> Status: approved by the user on 2026-12-09 ("Yes, start T-001"). Built test-first, one task at a time, each in its own sandbox, with a checkpoint after each. No new decision is taken here; every choice comes from `technical-design.md`.

## TL;DR

Three tasks, each ending in something that runs: the raw and cleaned layers, then the curated file, then the command and the README. Twelve tests in `tests/test_lake.py`, all offline.

```mermaid
flowchart LR
    T1[T-001 raw and cleaned layers] --> T2[T-002 curated file as of a date] --> T3[T-003 command and README]
```

*Caption: each task needs the one before it.*

## User flow

The only user is the person at the command line.

1. They run `harness --model local init-lake --as-of 2026-03-31`.
2. The three layers are built under `data/lake/` and the curated file's path is printed.
3. Error path: a date that is not a date, or before 2026-01-01, prints one line naming the first valid day, exits 1, and writes nothing.

## Tasks

| ID | Task | Files | Blocked by | Done when |
|---|---|---|---|---|
| T-001 | Raw and cleaned layers. `LakeError`, `parse_as_of`, and the part of `lake.py` that runs `build_warehouse` into `<root>/tmp/`, writes raw Parquet by arrival day and cleaned Parquet, then removes `tmp/`. The tests call this part through one function, `lake.build_layers(root)`, which T-002's `build_lake` then calls. | `harness/lake.py`, `tests/test_lake.py` | none | TC-01 to TC-04 pass; 611 old tests pass |
| T-002 | Curated file. `curated.write_curated` with the seven views, one small function per view; `lake.build_lake(root, as_of)` ties the layers together, checks the date itself and returns the file. | `harness/curated.py`, `harness/lake.py`, `tests/test_lake.py` | T-001 | TC-05 to TC-10 pass; whole suite passes |
| T-003 | Command and docs. `init-lake [--as-of DATE]` in `__main__.py`; README section on the three layers, the command, "as of" with the March figures, that the seven curated "tables" are views holding absolute paths, so a moved `data/` needs the command run again. | `harness/__main__.py`, `README.md`, `tests/test_lake.py` | T-002 | TC-11 and TC-12 pass; whole suite passes; the three `verified_means` commands give the stated results |

## Tests

All in the new `tests/test_lake.py`. The old warehouse comes from the existing `warehouse_path` fixture (`tests/conftest.py:9`), which is not edited.

| ID | Test | Requirement | Task |
|---|---|---|---|
| TC-01 | Raw `orders` has 2,292 rows; the `arrived=2026-05-14` folder exists for refunds and for no other table | R-002 | T-001 |
| TC-02 | Cleaned `orders` has 2,207 rows, none with test status; no cleaned line belongs to a test order; cancelled orders are kept | R-003 | T-001 |
| TC-03 | `parse_as_of` refuses `not-a-date` and `2025-12-31` with a message naming 2026-01-01, and accepts 2026-06-30 | R-008 | T-001 |
| TC-04 | After a build, a warehouse built by `build_warehouse` has the same five row counts as before; the lake root holds no `tmp` folder; the lake root's parent folder holds nothing new; a symlink named `raw`, `clean` or `tmp` under the root is refused with `LakeError` | R-009, N-1, D-4 | T-001 |
| TC-05 | A lake root whose path contains a single quote builds, and its curated views read | D-8 | T-002 |
| TC-06 | As of 2026-05-20, row counts of the five curated source views equal the old warehouse's, less 85 test orders and their lines | R-001 | T-002 |
| TC-07 | March net revenue of completed orders is 833,156.14 as of 31 March and 816,112.09 as of 30 April; gross is 869,165.25 at both | R-004 | T-002 |
| TC-08 | Through `sql_runner.connect`, a `CREATE TABLE` and an `INSERT` are refused, and a `SELECT` works | R-005 | T-002 |
| TC-09 | April is incomplete as of 15 April and complete as of 30 April; `dim_date` ends on the "as of" date; `freshness` shows refunds' latest arrival on or before the date | R-006 | T-002 |
| TC-10 | `build_lake` twice gives the same figures; with no date it uses 2026-05-14; with 2025-12-31 it raises `LakeError` and leaves the root empty | R-007, R-008 | T-002 |
| TC-11 | The command with a good date exits 0 and prints the curated file's path, which exists | R-007 | T-003 |
| TC-12 | The command with `2025-12-31` exits 1 with one `harness: error:` line and creates no lake folder | R-008 | T-003 |

## Not automated

- N-1: the reviewer reads every write and delete path in `lake.py` and `curated.py`.
- N-3 and R-010: the suite is run with no key variable set and no network; the reviewer confirms no model client is imported by the new modules.
- N-4: the reviewer reads each use of the date in SQL and in paths.
- Reading the README section for sense (the user).
- `git diff --stat main` at the end lists none of the files in N-2 (the orchestrator, at review).

## Arbiter (Sonnet, 2026-12-09)

Verdict: inside (G-1 to G-4), no hard stop, no invariant broken, figures agree with spec and design. Five wording gaps were found and are fixed above: T-001's entry point named; the quoted-path test moved to T-002; an outside-the-root and symlink check added to TC-04; N-1, N-3, N-4 and R-010 listed as manual checks; the README's "tables are views" note and the reused fixture stated. T-002 is the largest task; if it runs past its budget, splitting it is a plan change for the user.

## Build log

| Task | Status | Files changed | Tests | Open points for review |
|---|---|---|---|---|
| T-001 | done 2026-12-09 | `harness/lake.py` (new), `tests/test_lake.py` (new) | 20 new (TC-01 to TC-04), suite 631 | I-6 reading: the unedited `build_warehouse` writes short-lived CSVs in the system temp folder (user to confirm). Known limits: glob characters in the lake root; a symlinked lake root is followed; `parse_as_of` also accepts compact dates. |
| T-002 | done 2026-12-09 | `harness/curated.py` (new), `harness/lake.py`, `tests/test_lake.py` | 16 new (TC-05 to TC-10), suite 647 | `sql_text` moved to `curated.py` and is public there (not in design section 3). `build_lake` also refuses a symlinked `curated` folder (beyond D-4's list). A `datetime` passed to `build_lake` is not refused cleanly. I-6 reading still awaits the user. |
| T-003 | done 2026-12-09 | `harness/__main__.py`, `README.md`, `tests/test_lake.py` | 4 new (TC-11, TC-12), suite 651 | The three `verified_means` commands were run with `--model local` and gave the stated results. `init-lake` exits 1 on a bad date (spec), while key and compare errors exit 2. I-6 reading still awaits the user. |
| Review fix round | done 2026-12-09 | `harness/lake.py`, `harness/__main__.py`, `tests/test_lake.py` | 12 new, suite 663 | Fixes security F-1, F-2, F-3, F-8 and code review N-a to N-d, N-h: dates only as YYYY-MM-DD; a `datetime` refused; a symlinked root, a root that is a file, or a root holding glob characters refused; OS and DuckDB errors print one line, exit 1. Extends D-4 and D-10 additively. Left as follow-ups: N-e atomic rebuild (before the metric layer), N-g dim_date cap, F-4, F-5, F-7, N-f. |
| Follow-up N-e | done 2026-12-09 | `harness/lake.py`, `tests/test_lake.py` | 2 new, suite 665 | On branch `fix/lake-atomic-rebuild`. New layers are written whole in `tmp/`, then renamed into place; a failed build or a failed rename keeps the old layers. Known limit: a few milliseconds between the two renames where `raw/` is new and `clean/` is old. |
