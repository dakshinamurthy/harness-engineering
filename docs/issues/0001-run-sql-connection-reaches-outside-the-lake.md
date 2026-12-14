# 0001: run_sql connection can read files and URLs outside the lake

- **Status:** fixed on `fix/run-sql-outside-lake` (2026-12-14): `sql_runner.connect` confines the connection to the lake root; tests in `tests/test_sql_runner_confinement.py`.
- **Found:** 2026-12-10, security review of metric-layer (F-1, `.sdlc/metric-layer/security-review.md`)
- **Severity:** Medium. References: OWASP LLM06 (excessive agency), LLM05 (improper output handling), CWE-73, CWE-918.
- **Decision:** the user deferred this to a ticket on 2026-12-10 ("We can log it as a ticket and move on"). It is not part of the metric-layer design.

## Problem

`sql_runner.connect` opens DuckDB with `read_only=True`. That protects only the database file. `run_sql` runs model-written SELECTs, and on that connection:

- `SELECT content FROM read_text('<any file the user can read>')` succeeds.
- `enable_external_access` and `autoload_known_extensions` are on, so httpfs could be loaded and URLs fetched.

Text planted in the data (customer names reach the model in previews) could steer the model into reading local secrets and quoting them in an answer, a trace or a URL. This was true before metric-layer; the curated connection carries it forward.

## Evidence

Checked 2026-12-10 with DuckDB 2.0.1 (project venv) on a scratch file opened `read_only=True`: `read_text` of a file outside the database's folder returned its contents. Both settings above reported `true`.

## Proposed fix

After connecting to the curated file:

```sql
SET allowed_directories = ['<resolved lake root>/'];
SET enable_external_access = false;
SET lock_configuration = true;
```

Also pass `autoload_known_extensions=false` and `autoinstall_known_extensions=false` in the connect config. A scratch test confirmed three things: views over parquet under the allowed folder still work, files outside it and `https://` URLs fail with a Permission Error, and `SET enable_external_access=true` is refused.

## Tests to add with the fix

- `run_sql` with `read_text` outside the lake root is rejected.
- `read_csv('https://…')` is rejected (assert the error; no network).
- Re-enabling external access is refused, and the curated views still return rows.
