# Security review: lakehouse-data

## TL;DR

- Deferred review, run after build over spec, design and code (c8738d3, f202ee2, d86efd3).
- No Critical or High. SQL built by string is safe as built: the date reaches SQL only as `date.isoformat()`, table names are fixed in code, paths go through one quote-doubling helper (D-8, N-4 hold).
- Deletes are limited to `raw`, `clean`, `tmp` under a resolved root, with symlinks refused (N-1, D-4 hold, apart from the known followed-root item).
- R-005 holds through `sql_runner.connect(read_only=True)`; the file itself is not read-only to other openers (F-4).
- Medium/Low items are robustness and error-output gaps; none blocks the merge.

```mermaid
flowchart LR
  subgraph User["Local user (CLI)"]
    A["--as-of text"]
  end
  subgraph App["harness process"]
    P["parse_as_of -> date"]
    L["build_lake / build_layers"]
    C["write_curated"]
  end
  subgraph FS["Filesystem"]
    T["system temp CSVs (build_warehouse)"]
    R["data/lake/raw, clean, tmp"]
    Q["data/lake/curated/as_of=*.duckdb"]
  end
  subgraph Agent["Agent (read-only connection)"]
    S["sql_runner.connect"]
  end
  A -->|"F-1 parsed, known: datetime/compact"| P --> L
  L -->|"F-2 rmtree fixed names, symlink refused"| R
  L -->|"F-6 0700 temp dir, synthetic data"| T
  C -->|"F-3 F-5"| Q
  Q -->|"F-4 read_only=True"| S
```

## Verdict: Approve

## Executive Summary

Local, single-user CLI over synthetic seeded data; no network, secret, model or multi-tenant surface. The one user input is a date string, parsed before use. Findings are hardening of filesystem edges and of error output.

## Attack Surface

| Surface | Entry point | Who can reach it | What it can affect |
|---|---|---|---|
| CLI | `python -m harness init-lake [--as-of]` (`harness/__main__.py:72`) | Local user | Files under `<warehouse dir>/lake/` |
| Library | `lake.build_lake(root, as_of)`, `lake.build_layers(root)`, `curated.write_curated(...)` | Any Python caller (tests, future metric layer) | Deletes and writes under `root`; curated file path |
| Filesystem | Existing contents of the lake root (symlinks, files in place of folders, stale `.wal`) | Local user / other local process | What gets deleted or read |
| Agent read | Curated file via `sql_runner.connect` | Model agent (SELECT only) | Read of cleaned Parquet by absolute path |
| Temp | `build_warehouse` CSVs in system temp (unedited) | Local user | Short-lived synthetic CSVs |

## Asset & Trust-Boundary Inventory

| Data | Classification | Crosses a boundary | Stored | Logged | Sent to a model or used for training |
|---|---|---|---|---|---|
| Synthetic seeded business rows | Internal (synthetic) | app -> filesystem | `data/lake/` (git-ignored), until next rebuild | No | Read by agent via later features only |
| Lake root path | Internal | printed to stdout/stderr | n/a | Yes (path in messages) | No |
| `--as-of` text | Internal | user -> app | not stored | Echoed in error via `!r` | No |

## Findings

| # | Severity | Category | Reference | Where | Finding | Mitigation |
|---|---|---|---|---|---|---|
| F-1 | Low (known) | Input validation | CWE-20 | `harness/lake.py:36`, `:46-48` | `date.fromisoformat` accepts compact `20260301` (and week forms) on 3.11+; `build_lake` accepts a `datetime` (a `date` subclass) and a `date` subclass with overridden `isoformat`, which then reaches `DATE '...'` in `curated.py:45` and the file name at `lake.py:54`. Today's only caller passes a real `date`, so no injection is reachable. | In `parse_as_of`, require `re.fullmatch(r"\d{4}-\d{2}-\d{2}", text)` before parsing. In `build_lake` and `_ArrivedRows.__init__`, refuse `type(as_of) is not date` with `LakeError`. Test: compact text, a `datetime`, and a subclass are each refused with one line. |
| F-2 | Medium | Path / link following | CWE-59, CWE-22 | `harness/lake.py:45`, `:71-75` | Known: a symlinked lake root (or symlinked parent) is resolved and followed, so the fixed-name deletes land wherever the link points, outside `data/lake/` (N-1). Also: the `is_symlink` check and `rmtree` are separate steps (TOCTOU, CWE-367); `shutil.rmtree` itself does not follow links inside on macOS/Linux, so the window is only the top-level name. Local single user, so impact is self-inflicted. | Check `root` with `Path(root).is_symlink()` (and each existing parent below the project) before `resolve()`, and refuse with `LakeError`; or document that the root may be a link and N-1 means "under the resolved root". Test: symlinked root is refused and the target is untouched. |
| F-3 | Low | Error handling / output | CWE-209, CWE-755 | `harness/curated.py:23-24`, `harness/lake.py:66`, `:77`, `__main__.py:72-80` | Only `LakeError` is caught. A directory at `curated/as_of=X.duckdb` (`unlink` -> `IsADirectoryError`), a lake root that is a file (`mkdir` -> `FileExistsError`), an empty raw layer (`max([])` -> `ValueError`), or any DuckDB/`OSError` prints a full traceback with absolute paths instead of the one-line D-10 form. No secret is in scope, so disclosure is minor. | Refuse a non-file curated target and a non-folder root with `LakeError`; in `_latest_arrival` raise `LakeError` when no folder is found; in `_init_lake` also catch `OSError` and `duckdb.Error` and print `harness: error: <one line>`, return 1. Test: each case gives one stderr line and exit 1. |
| F-4 | Low | Access control (integrity) | CWE-732, OWASP A01 | `harness/curated.py:26`, spec R-005 | R-005 holds only because `sql_runner.connect` opens with `read_only=True` (test at `tests/test_lake.py:240`). The curated file is a normal writable file, and its views read Parquet by absolute path, so anyone who replaces `clean/` changes what the agent sees with no check. Acceptable for a local, git-ignored folder. | Keep R-005 as a connection rule and record it in the design as such. Optional: `chmod 0o444` the curated file after writing (unlink still works for rebuild). Code review item: every future reader of the curated file must go through `sql_runner.connect`. |
| F-5 | Low | File handling | CWE-459 | `harness/curated.py:24-26` | Only the `.duckdb` file is removed before rebuild; a stale `as_of=X.duckdb.wal` left by a crashed run would be replayed into the fresh file. | Also `unlink(missing_ok=True)` the `.wal` sibling before `duckdb.connect`. Test: a junk `.wal` beside the target does not affect the views. |
| F-6 | Info | Temp files | CWE-377 | `harness/warehouse.py:116`, `:129` (unedited) | `build_warehouse` writes CSVs in `tempfile.TemporaryDirectory()` (mode 0700, auto-removed) and pastes the temp path into `read_csv('{path}')` unescaped; a quote in the system temp path would break the SQL. Data is synthetic; no exposure. With D-1 the warehouse file itself goes under `<lake>/tmp/` and is removed in `finally` (`lake.py:88-89`). | No change in this feature (N-2/I-7 forbid editing `warehouse.py`). Later: route the path through `curated.sql_text`. |
| F-7 | Info | Concurrency | CWE-362 | `harness/lake.py:73-89` | Two concurrent builds on one root delete each other's `tmp/`, `raw/`, `clean/`. | Optional lock file under the root (`O_CREAT|O_EXCL`), refused with `LakeError` when held. |
| F-8 | Info (known) | Injection (glob) | CWE-88 | `harness/lake.py:129`, `curated.py:49` | Known: glob characters (`*`, `?`, `[`) in the lake root are interpreted by `read_parquet`, so the wrong files could be read. Quotes are safely doubled by `sql_text` (`curated.py:18`); DuckDB literals do not treat backslash as escape. | Refuse a root whose string contains `*?[]{}` with `LakeError`. Test: such a root is refused before any write. |

## Spec Callout Resolution

| Callout | Area | Severity hint (spec) | Resolution | Finding | Reason |
|---|---|---|:-:|:-:|---|
| (none) | - | - | - | - | Spec §11 lists no `SC-NNN`; its "path traversal: no concern" note is qualified by F-2 and F-8. |

## AI / LLM Risk Assessment

No AI surface: no prompt, model call or tool definition is touched (N-3); the agent's path to data is unchanged (N-2).

## Mitigation Plan

Threat categories: Injection (A03) Mitigated (date object, fixed table names, quoted paths; residual F-1, F-8). Broken access control (A01) Mitigated for the agent via read-only connection (F-4). Path traversal / link following (CWE-22/59) Gap (F-2). Error handling (CWE-209) Gap (F-3). Crypto, auth, SSRF, deserialization, components, logging of secrets: N/A (no network, secrets or auth).

Fixes are all in `harness/lake.py`, `harness/curated.py`, `harness/__main__.py`, each with the test named in its row above.

## Hand-Off Notes

- **User flows**: failure flows for a symlinked root, a file in place of the root or curated target, and an empty raw layer, each ending in one stderr line and exit 1.
- **Test plan**: TC-SEC cases for F-1 (compact date, `datetime`, subclass), F-2 (symlinked root), F-3 (non-`LakeError` failures print one line), F-5 (stale `.wal`), F-8 (glob root).
- **Implement**: every date reaching SQL is a plain `date`; every path reaching SQL goes through `sql_text`; only `LAYERS` names and the curated file are ever deleted.
- **TDD fixtures**: `tmp_path` roots with symlinks, glob characters and quotes; a fake `.wal`.
- **Code review**: no new f-string SQL without `sql_text` or a `date`; any future curated reader uses `sql_runner.connect`.

## Verdict Rationale

Nothing Critical or High. F-2 is Medium but does not change the flows or test plan shape beyond adding failure cases. Approve; nothing blocks the merge. Recommended before merge (cheap): F-1 type check and F-3 one-line errors. The rest can follow.
