# Data analysis agent harness

A small, readable harness for a data analysis agent over a DuckDB warehouse.
The model is swappable: Claude through the Anthropic SDK, any local model
behind an OpenAI-compatible server (Ollama, LM Studio, llama.cpp, vLLM), or
Gemini through Google's OpenAI-compatible endpoint.

Profiles in `harness.toml`: `claude` (the default), `sonnet`, `local` and `gemini`; pick one with `--model`.

## Run it

```bash
uv venv .venv && uv pip install --python .venv/bin/python duckdb anthropic openai pytest
.venv/bin/python -m harness init-data
.venv/bin/python -m harness ask "Why did EMEA net revenue drop in March 2026?"
```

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
other file in the repository. Run the one question first; the full eval is 15 paid runs.
The endpoint, the model name `gemini-4-hydrogen` and the tool schemas were accepted in a first run.
Add `--model-id <name>` if Google AI Studio lists the model under another name. A single
model call can occasionally take several minutes; the harness sets no time limit on a call.
Without the key, the command stops with one line starting `harness: error:` and writes no file.

Evals and scorecards:

```bash
.venv/bin/python -m harness --model local eval --repeat 3
```

Each eval writes one scorecard to `evals/results/<date>-<time>-<profile>-<model>.json`:
the setup (profile, limits, repeat, commit, and `dirty`: whether any tracked file had uncommitted edits; untracked files don't count),
one row per run, and a summary (pass rates, averages, failure reasons). Scorecards hold
no API key, so the ones worth keeping are safe to commit. A file with
`"status": "incomplete"` is from an eval that was stopped before it finished.

The setup also holds `answer_checks`, the checks an answer had to pass to be accepted:
`["headline_value", "answer_text"]`. `graded_on` stays `headline_value`: a run passes when its headline
number matches the expected one. Each row has `text_rejections`: how many of the run's rejected answers
named a figure that no cited result held. A scorecard written before the text check has neither field.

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

`init-lake` builds the sample data a second way, as a small lakehouse under `data/lake/`.
The agent, the catalog and the evals do not read it yet; they still use `data/warehouse.duckdb`.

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

## Where each harness layer lives

| Layer | File | What it does |
|---|---|---|
| Context | `harness/catalog.py` | Table grains, pitfalls and the agreed `net_revenue` SQL |
| Tools | `harness/tools.py` | `list_tables`, `describe_table`, `get_metric_definition`, `run_sql`, `submit_answer` |
| Guardrails | `harness/sql_runner.py` | Read-only connection, single SELECT, timeout, row cap |
| Verification | `harness/checks.py`, `harness/answer_figures.py` | SQL lints from the catalog, result checks, evidence check on the headline; the figures an answer states, checked against the cited results |
| Loop and budgets | `harness/loop.py` | Step, error and submit budgets; nudges; the answer gate |
| Model retries | `harness/model_retry.py` | Which refusals are temporary, how long to wait, when to give up |
| Models | `harness/models/` | One adapter per provider, keeping native message history |
| Trace | `harness/trace.py` | One JSON line per event in `runs/` |
| Evals | `harness/evals.py`, `harness/scorecard.py`, `evals/golden.toml` | Golden questions graded on the headline number; one scorecard per eval in `evals/results/` |
| Compare | `harness/compare_read.py`, `harness/compare.py`, `harness/compare_text.py` | Reads two scorecards, refuses an unfair pair, prints what changed |

## Traps planted in the sample data

- `orders.status` has `test` and `cancelled` rows. Only `completed` counts.
- `refunds` (per order) joined with `order_lines` (per line) double-counts refunds.
- March EMEA revenue drops about 36%, almost all from Germany's wholesale channel.

## Settings worth changing while you explore

- `harness.toml` `[limits]`: tighten budgets and watch runs fail early.
- `recover_text_tool_calls` on a local profile: `false` measures the raw model.
- `effort` on a Claude profile: compare `low` and `high` on the same eval.
- Delete the `get_metric_definition` tool from `TOOL_SPECS` and rerun the evals to see what the semantic layer is worth.
