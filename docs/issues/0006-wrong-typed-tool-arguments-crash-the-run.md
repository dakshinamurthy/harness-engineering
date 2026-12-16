# 0006: wrong-typed tool arguments crash the run in the first version

- **Status:** open.
- **Found:** 2026-12-16, security review of the pydantic-agent feature (`.sdlc/pydantic-agent/security-review.md`, finding F-10). Read from the code by the reviewer; the orchestrator saw the same crash in the second version's probe, not in the first version.
- **Severity:** Low. No wrong answer and no data exposed: the run stops with a traceback where it should count one failed tool call. In an eval it leaves the scorecard incomplete.
- **Decision:** the user approved a ticket on 2026-12-16 ("Approved"). Nothing is built. The pydantic-agent feature may not change `harness/tools.py` (its contract, I-4 and I-6).

## What happens

Only Claude's strict mode guarantees that tool arguments match the schema. A local model or Gemini can send `run_sql` with `sql` as a list, a number or null, or `describe_table` with `table` as a list.

| Tool | Today | Where |
|---|---|---|
| `run_sql` | Catches only `QueryRejected`. DuckDB raises `TypeError` for SQL that is not text, and it leaves `Toolbox.call` | `harness/tools.py:183-189` |
| `describe_table` | `table not in TABLES` raises `TypeError` for a list (unhashable) | `harness/tools.py:161-163` |
| `query_metric` | Already safe: any exception becomes a failed tool call | `harness/tools.py:170-176` |

`argument_problem` checks that the required keys are present, not their types (`harness/tools.py:92-100`).

## Proposed fix

Give `run_sql` and `describe_table` the handling `query_metric` has: an unexpected exception becomes a failed tool call with a short message, counted by the loop and written to the trace. Or check argument types in `argument_problem` before the tool runs.

## Tests to add with the fix

- `run_sql` with `sql` as a list, a number and null: one failed tool call each, no exception, the run goes on.
- `describe_table` with `table` as a list: the same.
- An eval run that meets one of these writes a complete scorecard.

## Related

The second version (`pydantic_agent/`) handles this in its own tool wrapper (technical design D-5), so the two versions differ here until this ticket is fixed.
