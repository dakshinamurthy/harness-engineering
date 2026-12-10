# Code review: lakehouse-data

> Reviewer: Opus 5.5 (different model from the writer, Fable/Sonnet-era sessions). Date: 2026-12-09.
> Scope: `git diff main` on `feature/lakehouse-data` (c8738d3, f202ee2, d86efd3): `harness/lake.py`, `harness/curated.py`, `harness/__main__.py`, `README.md`, `tests/test_lake.py`, checked against the feature spec, technical design, tasks.md (TC-01 to TC-12 and the build log) and goal-contract.yaml.

## TL;DR

**Verdict: Approve.** There are no blockers. One should-fix is a process decision rather than a code change: the I-6 reading about the temporary CSVs needs the user's sign-off. The rest are nits. The suite is green: **651 passed** (12.7 s), and every lake test writes only to pytest tmp folders. Every requirement from R-001 to R-011 has a test or a README line. N-2 and I-4 hold: no protected file is in the diff and `harness/warehouse.py` is untouched. N-4 and I-8 hold: the as-of value reaches SQL and paths only as `date.isoformat()`. Every function is 40 lines or shorter and both source files are under 300 lines.

Counts: blocker 0, should-fix 1, nit 8.

## Inputs not present

- `security-review.md`, `user-flows.md`, `test-plan.md`: absent. The test plan is in `tasks.md`, and spec section 8 has no security callouts, so there are no security findings to trace.
- `docs/architecture.md`: absent from the repo, so the architecture-map check could not run. The design's section 1 records the two new modules.
- No `verify/<run-id>/report.md`. The T-003 build log says the three `verified_means` commands were run with `--model local` and gave the stated results. This review did not re-run them (instructed not to run the harness command).

## Findings

### Should-fix

**S-1. I-6 and N-1 are broken as written: `build_warehouse` writes temporary CSVs outside the lake root.**
- Stack: python. Files: `harness/lake.py:80` calls `harness/warehouse.py:129-132`, which writes to `tempfile.TemporaryDirectory()`.
- Rule: I-6 says "The build writes only under data/lake/ or a folder a test passes in". N-1 says the same.
- Failure scenario: each `init-lake` run writes five CSVs of the sample rows into the system temp folder (`$TMPDIR`). If that folder is not writable or is full, the build fails with a traceback. The files are removed when the build ends, but a crash (kill -9) can leave them behind. The data is synthetic, so the confidentiality impact is nil.
- Fix: the code cannot change this without editing `warehouse.py`, which D-1 and I-7 forbid. The user should record a reading of I-6 in goal-contract.yaml, along the lines of "short-lived files in the system temp folder from the unedited generator are allowed". The build log has flagged this as awaiting the user since T-001. Do not merge until that reading is recorded or rejected.

### Nits (the known items are confirmed and rated)

**N-a. Glob characters in the lake root (known): confirmed, nit.**
- Location: `harness/lake.py:129`, the `'<root>/raw/<table>/*/*.parquet'` pattern. Also `harness/curated.py:48-49`, where `read_parquet` treats `[`, `*` and `?` in a plain path as glob characters.
- Failure: if the warehouse folder's path contains `[` or `?` (for example `~/proj[old]/data`), DuckDB finds no files or the wrong ones. The build stops with a DuckDB traceback, or the curated views fail when read. The default `data/lake` is not affected, and this is not an injection path because quotes are escaped by `sql_text`.
- Fix: refuse such a root up front with `LakeError` (`if set("*?[]{}") & set(str(root))`). Or, for the curated file, pass the file list (`read_parquet([...])`) instead of a pattern.

**N-b. A symlinked lake root is followed (known): confirmed, nit.**
- Location: `harness/lake.py:45` and `:71`, where `root.resolve()` follows the link.
- Failure: if `data/lake` is a symlink to `/elsewhere`, the build writes there and deletes `/elsewhere/{raw,clean,tmp}`. The user created the link, and deletion is still limited to the three fixed names.
- Fix: document it in the README, or refuse `root.is_symlink()` the same way the layer check does. Accept as is if the user agrees.

**N-c. `parse_as_of` accepts compact and week dates (known): confirmed, nit.**
- Location: `harness/lake.py:36`. On Python 3.11 and later, `date.fromisoformat` accepts `20260331` and `2026-W13-2`; verified on the project venv (3.12.7).
- Failure: none for safety, because only a `date` object goes further and the file name is always ISO. Users see looser parsing than the message ("use YYYY-MM-DD") promises.
- Fix: `datetime.strptime(text, "%Y-%m-%d").date()`, or a `len(text) == 10` check, plus one TC-03 case.

**N-d. A `datetime` passed to `build_lake` is not refused cleanly (known): confirmed, nit.**
- Location: `harness/lake.py:58`. `datetime < date` raises `TypeError` before anything is written.
- Failure: a Python caller gets a TypeError traceback instead of `LakeError`. The command can't trigger it, because it passes only `parse_as_of` output. Nothing is written, so N-1 and N-4 still hold.
- Fix: at the top of `_refuse_early`, `if isinstance(as_of, datetime): raise LakeError(...)`. Or leave it and narrow the docstring.

**N-e. Old layers are deleted before the rebuild succeeds (known): confirmed, nit.**
- Location: `harness/lake.py:73-75`. `raw/` and `clean/` are removed before `build_warehouse` runs.
- Failure: if the generator or a COPY fails partway (disk full, interrupted), the lake has no `clean/`. Every existing `curated/as_of=*.duckdb` (other dates) then fails on read, because its views point at the deleted Parquet. Re-running the command restores everything, the data is seed-fixed, and nothing reads the curated files yet. D-4 chose whole replacement deliberately.
- Fix (when the metric layer starts reading curated files): build into `tmp/raw` and `tmp/clean`, then swap with `os.replace` and delete the old ones only after success.

**N-f. `sql_text` is public in `curated.py`, beyond design section 3 (known): confirmed, nit.**
- Location: `harness/curated.py:16`, imported at `harness/lake.py:12`.
- Failure: none at runtime. It is a second real caller, so it passes the "no indirection without a second use" rule. But the public interface no longer matches design section 3, and path quoting is not part of the curated model's concept.
- Fix: add `sql_text` to design section 3 as an amendment, or rename it `_sql_text` and keep a local copy in `lake.py`. The first is simpler.

**N-g. A far-future `--as-of` makes `dim_date` very large.**
- Location: `harness/curated.py:99`. Spec R-008 allows any date after the last arrival day.
- Failure: `--as-of 9999-12-31` builds instantly, because the views are lazy. But `SELECT * FROM dim_date` then generates about 2.9 million rows, and `month_is_complete` is true for every month.
- Fix: cap the series at `LEAST(as_of, last arrival day)`, or refuse dates beyond some bound. Spec owner's call; acceptable for the MVP.

**N-h. Non-date failures still surface as tracebacks.**
- Location: `harness/__main__.py:315-320`, which catches only `LakeError`.
- Failure: a lake root that is a plain file, a full disk, or a DuckDB IO error prints a stack trace instead of one `harness: error:` line. D-10 only promises one line for date errors, so this is a nit.
- Fix: optionally wrap `OSError` and `duckdb.IOException` in `build_layers` as `LakeError`.

## Checklist results

- **Completeness**: TC-01 to TC-12 are all present in `tests/test_lake.py`, and each maps to its requirement in tasks.md.
- **Correctness**:
  - D-7: lines and refunds are summed per order before the join, so amounts are not counted twice.
  - Q-D: `month_is_complete` uses `last_day(day) <= as_of`.
  - D-6: cleaning removes test orders and their lines only.
  - R-005: the curated file holds only views, and TC-08 checks that writes are refused.
- **Security**: table names and view SQL are fixed in code. Paths are quoted with `''` escaping, and TC-05 tests a root containing a single quote. The date reaches SQL only as ISO text from a `date` object. No model call, no network, no new dependency (I-5). Destructive deletes are limited to `raw`, `clean` and `tmp`, with symlink and plain-file refusal tested.
- **Conventions**: comments give reasons and cite decisions, there is no commented-out code, and no exception is swallowed. `_load` in warehouse.py pastes the temp path unescaped, but that code predates this feature and is untouched.
- **Scope**: refusing a symlinked `curated` folder goes beyond D-4. The extra is harmless and is logged in the build log.
- **Tests**: assertions check exact figures to the cent and exact row counts. Fixtures are module-scoped and use tmp folders. No test touches `data/`.

## Merge recommendation

**Approve to merge once S-1 is settled**, which means the user records the I-6 reading for the generator's temporary CSVs. The nits can go to a follow-up. N-e (non-atomic rebuild) and N-a (glob characters) are worth fixing before the metric layer starts reading curated files.
