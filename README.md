# Data analysis agent harness

A small, readable harness for a data analysis agent over a DuckDB lakehouse, answering as of a date.
The model is swappable: Claude through the Anthropic SDK, any local model
behind an OpenAI-compatible server (Ollama, LM Studio, llama.cpp, vLLM), or
Gemini through Google's OpenAI-compatible endpoint.

Profiles in `harness.toml`: `claude` (the default), `sonnet`, `local` and `gemini`; pick one with `--model`.

## Run it

```bash
uv venv .venv && uv pip install --python .venv/bin/python duckdb anthropic openai pytest "pydantic-ai-slim[openai,anthropic]==2.81.0"
.venv/bin/python -m harness --model local init-lake
.venv/bin/python -m harness --model local init-lake --as-of 2026-04-30
.venv/bin/python -m harness ask "Why did EMEA net revenue drop in March 2026?"
```

PydanticAI brought these 11 packages, as installed on 2026-12-16: pydantic-ai-slim==2.81.0 pydantic-graph==2.81.0 genai-prices==0.3.0 griffelib==2.4.1 logfire-api==6.2.0 tiktoken==0.14.0 regex==2026.12.10 requests==2.34.2 urllib3==2.8.1 certifi==2026.11.20 charset-normalizer==3.5.3

Claude needs credentials: `ant auth login` (or set `ANTHROPIC_API_KEY`).

Local model (Ollama):

```bash
ollama serve
ollama pull qwen2.5:14b
.venv/bin/python -m harness --model local ask "What was total net revenue in EMEA in March 2026?"
.venv/bin/python -m harness --model local --model-id llama3.2:3b eval
```

Gemini (Google AI Studio key):

```bash
read -s GEMINI_API_KEY && export GEMINI_API_KEY
.venv/bin/python -m harness --model gemini eval --only emea-march
.venv/bin/python -m harness --model gemini eval --repeat 3
```

Set the key in the shell only: after the `read -s` line, paste the key and press Enter. It is
not shown on screen or saved in shell history. Never put the key in `harness.toml` or any
other file in the repository. Run the one question first; the full eval is 18 paid runs.
The endpoint, the model name `gemini-4-hydrogen` and the tool schemas were accepted in a first run.
Add `--model-id <name>` if Google AI Studio lists the model under another name. A single
model call can occasionally take several minutes; the harness sets no time limit on a call.
Without the key, the command stops with one line starting `harness: error:` and writes no file.

Evals and scorecards:

```bash
.venv/bin/python -m harness --model local eval --repeat 3
```

Each golden question in `evals/golden.toml` carries its own `as_of` date and an expected metric
request (`[question.expected]`, with an optional `pick` of the graded cell); the expected number is
computed from it on that date's curated file. `eval --as-of DATE` dates only questions without their
own `as_of`, and says so in one line when every question has one. A missing curated file stops the
eval with one line naming the `init-lake` command, before any scorecard is written.

A question the data cannot answer carries `unanswerable = true` instead of `[question.expected]`. Each
question needs exactly one of the two; with both or neither the eval stops with one line naming the
question, before any model call. The right finish for such a question is `cannot_answer`. Every run
is graded into one of five outcomes, printed on its row and counted on the last line:

| Outcome | The question | The run | Passes |
|---|---|---|---|
| `correct` | has an expected number | gave a matching number | yes |
| `wrong_number` | either kind | gave a number that does not match, or any number for an unanswerable question | no |
| `declined_rightly` | is marked unanswerable | finished with `cannot_answer` | yes |
| `declined_wrongly` | has an expected number | finished with `cannot_answer` | no |
| `failed` | either kind | ended with no accepted finish: a budget ran out or the model could not be reached | no |

Only the outcome is graded. The reason category of a can't-tell answer is recorded, not graded.

Each eval writes one scorecard to `evals/results/<date>-<time>-<profile>-<model>.json`:
the setup (profile, limits, repeat, commit, and `dirty`: whether any tracked file had uncommitted edits; untracked files don't count),
`data_source: "curated"` and each question's `as_of`,
one row per run, and a summary (pass rates, averages, failure reasons, and `outcomes`: the count of
each of the five, overall and per question). Each row has its `outcome` and, after an accepted
`cannot_answer`, its `reason_category`; the explanation is model-written text and is kept out of the
scorecard (the trace has it). Scorecards hold
no API key, so the ones worth keeping are safe to commit. A file with
`"status": "incomplete"` is from an eval that was stopped before it finished.

The setup also holds `answer_checks`, the checks an answer had to pass to be accepted:
`["headline_value", "answer_text"]`. `graded_on` is `outcome`: a run passes when its headline
number matches the expected one, or when it declines a question marked unanswerable. Each row has
`text_rejections`: how many of the run's rejected answers named a figure that no cited result held. A scorecard written before the text check has neither field.

The answer gate checks the headline value and the text of an answer against the results of the queries it cites.
In `answer` and in each caveat it reads every number written with digits, together with its currency
(`$`, `€`, `£`, `US$`, `EUR`), `%` or magnitude (`400k`, `412mn`, `1.2B`, `1.2 million`). Each one must match
a numeric cell of a cited result: within 0.5%, or equal after rounding the cell to the digits written.
Rounding backs a figure only when the cell is within 5% of it. A figure also passes when it equals a cell as
`run_sql` showed it, rounded to 2 decimals: `0.01` or `1%` for a cell of 0.012. Sign is ignored, and a
percentage is also tried divided by 100. Not checked: plain whole numbers from 0 to 100, years from 1900 to
2100 written without a comma (`2,050` is checked), dates written with digits, ids and anything else touching
a letter, `_` or `#`, text inside backticks, and numbers written as words. Not supported: a magnitude letter
after a space (`1.2 M`), European (`1.234,5`) and Indian (`1,23,456`) formats, and a plain space as a
thousands separator (a no-break or thin space is one). An answer with an unbacked figure is sent
back with the figures named, and that counts toward the submit budget. Passing means a cited query returned
the figure, not that the explanation is right: a wrong query, a chance match on a round number and
`SELECT 12.4` all pass, and a right amount beside the wrong country is not caught.

## When the model server is busy

A model call that the server refuses with status 429, 500, 502, 503, 504 or 529 is made again after a wait,
instead of failing the run. The step counts once. A 400, 401, 403 or 404, a server that cannot be reached
and missing credentials are not retried: the run fails at once with the reason. That includes a dropped
connection or a timeout to a remote provider, which the provider's own client library would have retried
twice; the harness turns that library's retries off so that every retry is its own and is recorded.

By default a call is retried up to 3 times, after waits of 15, 30 and 60 seconds. If the server sends a
`retry-after` that is longer than the scheduled wait, the harness waits that long instead, up to 120 seconds.
Change both under `[limits]` in `harness.toml`: `max_model_retries` is the number of retries per model call
(0 turns retrying off) and `model_retry_waits` lists the seconds before each retry, each at most 3600 (the
last one repeats if there are more retries than entries).

Each retry writes a `model_retry` event to the trace (attempt, status, wait in seconds, reason), and
`harness ask` and `harness eval` print a line such as `429: waiting 15s (retry 1 of 3)`, so a wait does not look like a hang; in an eval the line names the run (`model_retry  emea-march-r2  429: ...`). Each scorecard row has
`model_retries` (how many retries the run made) and `retry_wait_seconds` (the total it waited); both are 0
for a run with none. A row's `seconds` is wall-clock time, so it includes the waits.

A provider that keeps refusing, for example because a quota is used up, uses up the retries: the run then
fails with the provider's reason followed by ` (after 3 retries)`.

## Compare two scorecards

```bash
.venv/bin/python -m harness compare <old> <new>
```

`harness compare <old> <new>` reads two scorecard files and prints what changed from the first to the second:
per question and overall, the runs passed on each side (`k/N`) with the change in points, and the average
steps, tokens and seconds with their differences. Above the table, notices list every other difference between
the two setups (profile fields, limits, repeat, answer checks, commit, uncommitted changes), or `setups match`. Below it,
each failure reason is counted per side, overall and under each question that had a failed run.

It refuses, with one line starting `harness: error:` and exit code 2, a file that is missing or is not a
scorecard, an incomplete scorecard, and two scorecards that cover different questions or were graded differently.
A scorecard without `answer_checks` is read as headline only; a difference there is a notice, not a refusal.

It reads only the two files: no key, no `harness.toml`, no model and no network, and it writes nothing.
It makes no claim about which side is better or worse, or about significance: with a few runs per question,
a difference can be chance, and the last line of the output says so.

Tests use a scripted fake model, so they need no API or server: `.venv/bin/python -m pytest`.

## The lake: the same data, as of a date

`init-lake` builds the sample data as a small lakehouse under `data/lake/` (`[lake] root` in `harness.toml`).
The agent and the evals read its curated files; `init-data` still builds `data/warehouse.duckdb`, which they no longer use.

```bash
.venv/bin/python -m harness --model local init-lake --as-of 2026-03-31
```

| Layer | Where | What it holds |
|---|---|---|
| Raw | `data/lake/raw/<table>/arrived=YYYY-MM-DD/` | Every row as it arrived, test orders included, in Parquet, one folder per arrival day |
| Cleaned | `data/lake/clean/<table>/<table>.parquet` | The same rows without test orders and their lines; cancelled orders are kept |
| Curated | `data/lake/curated/as_of=YYYY-MM-DD.duckdb` | Seven read-only views: `fact_orders`, `fact_order_lines`, `fact_refunds`, `dim_customer`, `dim_product`, `dim_date`, `freshness` |

"As of" a date means only rows that had arrived by that day. An order and its lines arrive on the
order date and a refund on its refund date, so a past month's net revenue keeps moving while its
refunds come in. March 2026, completed orders, all regions:

| | As of 2026-03-31 | As of 2026-04-30 |
|---|---|---|
| Gross revenue | 869,165.25 | 869,165.25 |
| Refunds arrived | 36,009.11 | 53,053.16 |
| Net revenue | 833,156.14 | 816,112.09 |

- Without `--as-of` the date is the last arrival day, 2026-05-14. A later date is allowed and shows the full data.
- A date before 2026-01-01, or text that is not a date, prints one error line, exits 1 and writes nothing.
- Each run replaces the raw and cleaned layers and the curated file for that date; curated files for other dates stay.
- `dim_date.month_is_complete` is true once the month's last day has arrived. April is complete as of 30 April
  although its refunds are still coming in; `freshness` shows each table's latest arrival day.
- The seven curated "tables" are views that hold the absolute path of the cleaned files. If `data/` is moved,
  run `init-lake` again.
- Like `init-data`, the command loads the model profile first, so use a profile that needs no key, such as `local`.

## When the data can't answer: `cannot_answer`

The agent has two finishing tools. `submit_answer` gives a number. `cannot_answer` says the data
cannot answer the question, with a `reason_category` (`not_in_data`, `outside_dates` or
`out_of_scope`) and an `explanation` of one or two plain sentences. It passes the same gate as an
answer: any figure in the explanation must come from a query it cites, and a rejected one counts
toward the submit budget. `harness ask` prints an accepted can't-tell answer as a valid answer, with
the date the data is as of. The harness does not check that the data really cannot answer; the evals
measure that, with the `declined_wrongly` outcome.

## Metrics: `metrics.toml` and `query_metric`

The agreed metrics live in `metrics.toml`, one table per metric: the curated view it reads, its
measure and filter, the date it is counted by, the slices it may be cut by, its unit and which way is
good. Ratios such as `cancellation_rate` name a numerator and a denominator metric instead. The agent
sees the list in its prompt and asks for a figure with the `query_metric` tool:

```json
{"metric": "net_revenue", "where": {"region": "EMEA"}, "from": "2026-03-01", "to": "2026-03-31",
 "every": "month", "compare": "previous"}
```

`metric`, `from` and `to` are required; `slice_by`, `where`, `every` (day, week, month, quarter),
`compare: "previous"` and `share_of_total` are optional. Names are checked against `metrics.toml` and
values are passed as parameters, never written into the SQL. A refused request comes back as one line
naming what is allowed, for example the allowed slices or that `to` is after the as-of date.

As of a date: `ask "…" --as-of 2026-04-30` answers from `as_of=2026-04-30.duckdb`; without it, from the
newest curated file. Every accepted answer ends "As of YYYY-MM-DD." and the trace records the date.

Free-SQL fallback: `run_sql` still works on the seven curated views, for questions no metric covers.
An answer whose cited queries are all `run_sql` gets the caveat "This answer uses the agent's own SQL,
not a defined metric."

`compare` refuses to compare a scorecard from before the metric layer (no `data_source`, so the
warehouse) with a curated one, or two scorecards where any question was answered as of another date.

## SQL lints: what they read and what they miss

After `run_sql` runs a query, two lints add warnings to the result the model reads. They only warn:
no query is blocked, and the model decides what to do. `query_metric` results are not linted.

The lints read the parsed query: the tree DuckDB's own parser builds from the SQL, read by
`harness/sql_tree.py`. The query is only parsed again, not run. A table or column name that appears
only in an alias, a string or a comment does not count.

- **Required filter.** For each table the query reads in a `FROM` or `JOIN` whose catalog entry names
  a required filter (today `fact_orders.status`), the lint looks for a column of that name in a
  `WHERE`, `HAVING`, `JOIN ... ON` or `USING`. With none, it warns that the column is never filtered.
  A condition on the column inside any subquery or `WITH` block of the query counts as filtering the
  table. The value compared against is not checked, so `status = 'cancelled'` passes.
- **Fan-out.** For each pair of tables the catalog lists at different grains (today `fact_order_lines`
  and `fact_refunds`), the lint warns when one join reads both directly: a `JOIN`, a comma join, or a
  chain of joins with other tables between them. Summing each table in its own subquery and joining
  the subqueries gives no warning.

If the tree cannot be produced or read, the result carries one warning,
`SQL lints were skipped: <reason>`, in place of the lint warnings, and is returned as usual.

Known limits:

- A filter written as `COUNT(*) FILTER (WHERE status = ...)` or `CASE WHEN status = ...` still gets
  the status warning.
- A `status` condition on `fact_order_lines` silences the warning for `fact_orders`: the lint matches
  the column's name, not the table it belongs to.
- A `UNION` with one unfiltered half is not caught.
- A table carried through a subquery or `WITH` block without being summed, then joined to its pair, is
  not caught.
- A `WITH` block named like a curated view counts as that view.
- A filter written in `QUALIFY`, as in `QUALIFY status = ...`, still gets the status warning.
- A `SEMI` or `ANTI` join of `fact_order_lines` and `fact_refunds` still gets the fan-out warning,
  though it cannot multiply rows.
- A `LATERAL` subquery that joins `fact_refunds` to each row of `fact_order_lines` is not caught.

## Where each harness layer lives

| Layer | File | What it does |
|---|---|---|
| Context | `harness/catalog.py`, `metrics.toml`, `harness/metrics.py` | Curated view grains and pitfalls; the agreed metrics |
| Metric queries | `harness/metric_query.py` | Checks a metric request and builds its parameterised SQL |
| Tools | `harness/tools.py` | `list_tables`, `describe_table`, `query_metric`, `run_sql`, `submit_answer`, `cannot_answer` |
| Guardrails | `harness/sql_runner.py` | Read-only connection, single SELECT, timeout, row cap |
| Verification | `harness/checks.py`, `harness/sql_tree.py`, `harness/answer_figures.py` | SQL lints from the catalog and the parsed query, result checks, evidence check on the headline; the figures an answer states, checked against the cited results |
| Loop and budgets | `harness/loop.py` | Step, error and submit budgets; nudges; the answer gate |
| Model retries | `harness/model_retry.py` | Which refusals are temporary, how long to wait, when to give up |
| Models | `harness/models/` | One adapter per provider, keeping native message history |
| Trace | `harness/trace.py` | One JSON line per event in `runs/` |
| Evals | `harness/evals.py`, `harness/scorecard.py`, `evals/golden.toml` | Golden questions, each as of its own date, graded into five outcomes (a matching number, or a can't-tell answer to a question marked unanswerable, passes); one scorecard per eval in `evals/results/` |
| Compare | `harness/compare_read.py`, `harness/compare.py`, `harness/compare_text.py` | Reads two scorecards, refuses an unfair pair, prints what changed |

## Traps planted in the sample data

- `orders.status` has `test` and `cancelled` rows. Only `completed` counts (the lake's cleaned layer drops `test`).
- `refunds` (per order) joined with `order_lines` (per line) double-counts refunds.
- March EMEA revenue drops about 36%, almost all from Germany's wholesale channel.

## Settings worth changing while you explore

- `harness.toml` `[limits]`: tighten budgets and watch runs fail early.
- `recover_text_tool_calls` on a local profile: `false` measures the raw model.
- `effort` on a Claude profile: compare `low` and `high` on the same eval.
- Delete the `query_metric` tool from `TOOL_SPECS` and rerun the evals to see what the metric layer is worth.
