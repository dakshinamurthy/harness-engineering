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
ollama pull qwen2.5:7b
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
`out_of_scope`) and an `explanation` of one or two plain sentences. `outside_dates` covers dates before
the data starts, after the as-of date, and dates for which no data has arrived yet. It passes the same gate as an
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
`from` and `to` are both inclusive, and `compare` requires `every`; the tool description says both.

Two refusals come from the curated file itself (`harness/metric_data.py`). A `where` value the slice
does not hold is refused with the values it does hold: `region has no value 'Americas'. Values: AMER,
APAC, EMEA.` (at most 20 are listed, then "and N more"). A period that starts after the last day the
metric's table received rows is refused with that day: `No orders have arrived after 2026-04-30; the
request starts on 2026-05-01.` A period that straddles that day returns its rows with the warning
`No orders have arrived after 2026-04-30; the period to 2026-05-14 is incomplete.`

A result warns about nulls column by column, except the comparison columns (`previous_value`, `change`,
`percent_change`) of a period that has no previous period, which are null by design. The prompt tells
the agent that amounts are in the data's single currency and to report figures without a currency symbol.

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

## The second version: `pydantic_agent` on PydanticAI

The same agent, built a second time on the PydanticAI framework so the two can be compared.
It uses the same prompt, the same six tools, the same answer gate, the same limits, the same trace and the same evals.
Only the loop, the model sessions and the retries are new.

```bash
.venv/bin/python -m pydantic_agent ask "Why did EMEA net revenue drop in March 2026?"
.venv/bin/python -m pydantic_agent --model local eval --repeat 2
.venv/bin/python -m harness compare <scorecard of harness> <scorecard of pydantic_agent>
```

Flags, profiles, printed lines and exit codes are the first version's.
A scorecard names its version in `setup.agent`, and `compare` prints an `agent differs: harness → pydantic_agent` notice.

### Lines of code

Counted with `wc -l` on 2026-12-16. Comments and blank lines are included.

| Job | First version | Lines | Second version | Lines |
|---|---|---|---|---|
| The loop: steps, limits, endings | `harness/loop.py` | 205 | `pydantic_agent/run.py` and `pydantic_agent/tools.py` | 193 + 158 = 351 |
| Model sessions | `harness/models/` (three files) | 271 | `pydantic_agent/models.py` | 146 |
| Retries | `harness/model_retry.py` | 56 | in `pydantic_agent/models.py` | counted above |
| Total | | 532 | | 497 |

`pydantic_agent/app.py` (64 lines), `__init__.py` (12) and `__main__.py` (9) wire it up; the package is 582 lines in all.
Both versions also share `harness/answer_gate.py` (106 lines) and `harness/tools.py`.
The framework does not make the loop shorter here: the 351 lines mostly translate between its rules and the harness's.
It halves the model sessions.

### What the framework handles

- Talking to each provider: message history, tool calls, tool results and token counts.
- Reading tool arguments as JSON; for the two finishing tools, also that they are an object. It does not check them against the schema: the harness's `Toolbox` and gate do.
- Sending a failed tool call or a rejected answer back to the model.
- Asking again when the model replies with text and no tool call.
- Stopping when the request budget is used up.

### What it hides

- The words of the nudge. They cannot be changed.
- How an error is written for each provider (below).
- That every request forces a tool call (below).
- Its own budgets for retries. The harness sets them as high as the step budget, so only the harness's limits end a run.
- What it does with a turn the harness would treat differently: a second finishing call, an unknown tool, arguments that are not JSON.

### What was captured on the wire

The requests were captured offline on 2026-12-16 with pydantic-ai-slim 2.81.0, at the SDK's HTTP client, with a mock transport.
`tests/test_pydantic_requests.py` pins each point.

- **Prompt.** The framework adds no text to the system prompt or to the question. The system text is exactly `harness.loop.system_prompt(...)` and the first user message is exactly the question.
- **Tools.** Exactly the six tools are sent, with the harness's names and descriptions. No native tool or other capability is sent.
- **Forced tool call.** Every request tells the model it must call a tool: `tool_choice` is `"required"` for an OpenAI-compatible server and `{"type": "any"}` for Claude. The first version sends no `tool_choice`, so its model may reply in text.
- **Error results.** For Claude, a failed tool call or a rejected answer goes back as the harness's own text with `is_error: true`. An OpenAI-compatible server gets the text wrapped as JSON, `{"error":"<text>"}`. The first version sends it as `ERROR: <text>`.
- **Strict tool schemas.** Not sent to Claude. The first version sends `strict: true` on all six tools to Claude. An OpenAI-compatible server gets `strict: true` on four tools (`list_tables`, `describe_table`, `run_sql`, `submit_answer`); the first version sends it on none.
- **`fallbacks`.** Not sent. No `fallbacks` field and no beta header leave the machine.
- **A model refusal.** A refusal with no content ends the run with `The model declined the request.`, as in the first version. A refusal that comes with text is treated as a text-only reply and nudged.
- **Other fields.** An OpenAI-compatible server gets `max_completion_tokens`, where the first version sends `max_tokens`. For Claude, the prompt and the last tool are marked for caching, and `effort` is sent as `output_config`.
- **The key.** It goes only to the profile's own host.

### Behaviour that differs from the first version

1. **The nudge.** After a text-only reply the framework sends its own fixed text, "Please include your response in a tool call.", not the harness's nudge sentence. Claude gets it inside `<system>` tags in a user turn; an OpenAI-compatible server gets it as a `system` message. The count is the same: two are allowed, the third fails the run.
2. **Settings not carried over.** Tool calls a local model writes as text are not recovered: `recover_text_tool_calls` is ignored and `recovered_tool_calls` is always 0. The `fallbacks` setting is ignored. Each is noted by a `setting_ignored` trace event. Strict tool schemas are not sent to Claude.
3. **An accepted answer can be dropped (retry wins).** If one turn holds an accepted finishing call and a tool call whose arguments are not JSON, the framework drops the answer and asks again. The trace shows `answer_superseded`. The first version lets the answer stand.
4. **A tool failure at the limit beats a finish in the same turn.** If a tool failure reaches `max_tool_errors` and a valid finishing call follows in the same turn, the run ends `failed`. The first version ends with the finishing call's status and a failure reason also set.
5. **Provider error text.** The detail after `Model server error N:` and `Anthropic API error N:` is the framework's message (`status_code: N, model_name: ..., body: ...`), not the provider's own. So `harness compare` groups the same provider error differently for the two versions.
6. **Wrong-typed tool arguments.** For example `run_sql` with `sql` as a list. Here it is a counted failed tool call. The first version crashes (`docs/issues/0006-wrong-typed-tool-arguments-crash-the-run.md`).
7. **A second finishing call in the same turn** is skipped by the framework and not counted.
8. **More commands than asked for.** `python -m pydantic_agent` also offers `init-data`, `init-lake` and `compare`, because it shares the first version's command line. They do the same thing under either name.
9. **Error results sent to the model** are written differently for each provider. See "Error results" above.
10. **Unknown tools and arguments that are not JSON** are answered by the framework with its own message. The harness counts them as failed tool calls, and the trace holds only the tool name.
11. **A tool call is forced on every request.** See "Forced tool call" above. A model that obeys never replies in text, so the nudge is rarer here.
12. **A refusal that comes with text** is nudged, and after the third the run fails with `The model kept stopping without submitting an answer.` The first version ends at once with `The model declined the request.`
13. **`max_completion_tokens`** replaces `max_tokens` for an OpenAI-compatible server. An older local server may ignore the new name.
14. **Finishing arguments that are JSON but not an object.** For example `submit_answer` or `cannot_answer` with `[1, 2]`. Here it is a rejected finish and counts toward `max_submit_attempts`. The first version counts it as a failed tool call, toward `max_tool_errors`.

### What is the same

One test feeds the same scripted replies to both versions (`tests/test_pydantic_parity.py`).
For each of the five outcomes (`correct`, `wrong_number`, `declined_rightly`, `declined_wrongly`, `failed`) the status, the answer, the failure reason and the counts of steps, tool calls, rejected answers, failed tool calls and warnings are equal.
Nothing here has been run against a real model yet.

## Dashboard

One page of tiles, one per metric, built from the curated file for a date. It uses no model, no key and no network.

```bash
.venv/bin/python -m pydantic_agent dashboard --as-of 2026-05-14
```

The command is `python -m pydantic_agent dashboard [--as-of DATE]`; without a date it takes the newest curated file.
It writes `dashboards/as_of=DATE.html` under the project folder and prints that path.
The page is a single file: open it from disk. `dashboards/` is ignored by git.

Every number comes from the metric layer, the same `query_metric` request the agent makes.
Each tile shows its value, its change against the period before, and its as-of date; the largest change comes first.
The Query button shows the SQL that ran, its parameters and its rows. The info icon beside a title shows the metric's definition.
A tile that cannot be built says why on its own card; the others are still built, and the command prints how many tiles have a problem.

### Trends

Each tile with a number also shows that metric as a line, one point per complete month, up to the last 12.
The caption under the line names the months it covers. A month that has not ended is left out, and the caption says so: "May 2026 is still open and is not drawn".
A month with no value is a gap in the line, not a zero. If a month's data has not fully arrived, the metric layer's warning is shown under the line.

The Trend button opens a pop-up with the full chart, a table of every month and its value ("No rows" for a gap), and the trend's own query with Copy query.
The chart's scale fits the data and does not start at zero; the pop-up says so.

To read one point, point at a line: the nearest month is marked and its value is shown under the chart, as "Feb 2026: 1,061,370.74".
With the keyboard, Tab to a chart to see its latest month, then use the left and right arrow keys to move month by month. This works on the small line and in the pop-up.

Some tiles have no line, and say why where it would be:

- "Not enough complete months for a trend": fewer than two complete months have a value.
- "Trend could not be drawn", with the reason: the trend's query was refused or failed. The tile's number, change and rank are not affected.
- A tile with no number has no trend at all.

When a shown tile's trend could not be drawn, the command prints "1 trend could not be drawn" or "N trends could not be drawn" after the page's path, and still exits 0.

### `dashboard.toml`

With no file, every metric in `metrics.toml` gets a tile for the last complete month.
An optional `dashboard.toml` in the project folder adds, changes and switches off tiles, one `[[tile]]` entry each:

```toml
[[tile]]
metric = "net_revenue"
title = "Net revenue, EMEA"
where = { region = "EMEA" }

[[tile]]
metric = "average_order_value"
period = "last_complete_quarter"

[[tile]]
metric = "gross_revenue"
enabled = false
```

| Key | What it does |
|---|---|
| `metric` | Required. A metric name from `metrics.toml`. |
| `title` | With a title the entry is an extra tile. Without one it changes that metric's automatic tile. It holds printable characters only, at most 80. |
| `where` | Slices to hold the metric to, as in a `query_metric` request. |
| `period` | `last_complete_month` (the default), `last_complete_quarter`, `month_to_date` or `quarter_to_date`. |
| `from`, `to` | Fixed dates, quoted, `"YYYY-MM-DD"`; both together, and not with `period`. Compared with the period before only when they are one whole month or quarter. |
| `enabled` | `false` leaves the tile off the page. The header counts "N of M tiles shown". |

An entry that is not valid (an unknown key, metric, slice or period, a wrong type) is ignored: it gets no tile, the command prints one line with the entry's position and the reason, and the page says how many entries were ignored.
A file that is bad as a whole (not TOML, over 50 tiles, over 256 KB) stops the build with one line and exit code 2; an earlier page is left as it was.

### Switching tiles on the page

"Configure tiles" opens a Show switch for every tile. A switch shows or hides its tile at once.
The page remembers nothing: to keep a switch, paste the lines the panel shows into `dashboard.toml`, in place of its `[[tile]]` entries, and build again.
Those lines leave out any entry that was ignored.

Hidden tiles are still in the file: a tile that is switched off, on the page or with `enabled = false`, keeps its number, query and rows inside the HTML. Anyone you send the file to can read them.

### What moved

When the monitor has saved rows for the page's date (see [Monitor](#monitor)), a "What moved" card comes first.
It reads `monitor/as_of=DATE.json` only; building the page never runs the monitor and never calls a model.

- No saved file: "No monitor run for DATE." and the command that makes one.
- Rows: a table of what moved, heaviest first, with both months, the change and a Why cell. The tiles of those metrics come first, marked "moved"; a row's icon shows its tile, and a tile's rows button shows its rows.
- No rows: "Nothing moved by the threshold" between the two months.
- A file that cannot be read: "The saved rows could not be read." The command prints the reason after the page's path, and still exits 0.
- Rows saved before the lake was rebuilt: the rows, under a warning to run the monitor again.

The Why cell shows the agent's text with "Written by the agent" under it, "The agent could not tell." with its reason, "Explanation failed." with the kind of failure (the answer did not pass the checks, the run stopped at a limit, the model could not be reached, or an unexpected error; the whole reason is in the saved file and the trace), or "Not explained yet".

## Monitor

The monitor finds what moved last month, metric by metric, and saves it for the dashboard's "What moved" card.
For each metric it compares the last complete month with the month before, as a whole and for each slice value in `metrics.toml`.
A change counts when it passes the threshold, and a slice value counts only when it held enough of its metric the month before.
The rows are ordered by weight: the size of the change times the share of the metric it holds, so a small slice's big swing does not crowd out a large one's.
A value that vanished (it had an amount and now has none) is a row, with a fall to nothing; a value with nothing, or zero, the month before is not, and the saved file counts how many were left out. A slice value the data holds as empty or missing is skipped and counted apart. A result the metric layer cuts at `max_rows_fetched` stops the command, as an incomplete month does.
Every number comes from the metric layer, the same `query_metric` request the agent makes.

```bash
.venv/bin/python -m pydantic_agent monitor --as-of 2026-04-15 --no-explain
.venv/bin/python -m pydantic_agent monitor --as-of 2026-04-15
```

The command is `python -m pydantic_agent monitor --as-of DATE [--no-explain]`; without a date it takes the newest curated file.
It writes `monitor/as_of=DATE.json` under the project folder, prints the rows and then that path. `monitor/` is ignored by git.

- `--no-explain` finds and saves the rows with no model and no key.
- Without it, the agent is asked why each of the first rows moved: by default at most five agent runs, one per row. Before the first run the command prints how many rows it will ask about, the profile, the model and the most model calls those runs can make.
- `python -m harness monitor` explains no row: it saves the rows and says to run the PydanticAI version.

With a hosted profile, the questions and the query results leave the machine: each question names a metric, its two months, its numbers and its slice value, and the agent's queries return rows of the curated file. A local profile keeps them on the machine.

Each "why" is the agent's own text, saved only when it passed the agent's answer checks: its figures were checked against the queries it cited, and its reasoning was not. Read it as a lead, not a finding.
A row whose slice value is not plain text, or whose value vanished, is not sent; it is saved as not explained, with the reason.
A run that declines, fails, or hits an unexpected error leaves its row in place and says so; after the second unexpected error the monitor stops asking.

### `[monitor]` in `dashboard.toml`

The settings go in an optional `[monitor]` table of `dashboard.toml`. The dashboard does not read it. An unknown key or a value out of range stops the monitor with one line and exit code 2.

| Key | Default | Range | What it does |
|---|---|---|---|
| `threshold_percent` | 10 | 0 to 1000 | A change counts from this many percent |
| `threshold_points` | 1 | 0 to 100 | For a metric in percent, a change counts from this many points |
| `min_share_percent` | 5 | 0 to 100 | A slice value under this share of its metric the month before is skipped |
| `rows_per_metric` | 3 | 1 to 10 | The most rows one metric gives |
| `max_rows` | 10 | 1 to 50 | The most rows saved |
| `explain_rows` | 5 | 0 to 10 | How many of the first rows the agent is asked about |

### The golden run

```bash
.venv/bin/python -m pydantic_agent --model PROFILE monitor --golden .sdlc/monitor/golden-data.json
```

`monitor --golden FILE` asks the agent each golden question in the file, on its own as-of date, with the same question builder the monitor uses. It finds no rows and saves no monitor file, and it takes no `--as-of` or `--no-explain`.
It sends only the cases marked `"run": "model"` for the lake it reads, at most 20 cases, and prints the count, the profile, the model and the most model calls first.
It writes one result file to `evals/results/YYYYMMDD-HHMMSS-monitor-<profile>-<model>.json`, created before the first run, listing every case, sent or not, with its outcome, text, headline, caveats, trace and usage. The file is for you to read against `.sdlc/monitor/golden-data.md`; nothing grades it.

GD-309 and GD-310 need a lake with a hostile value in it. `.venv/bin/python -m tests.monitor_support data/hostile` writes two project folders, `data/hostile/channel` and `data/hostile/country`, each with its own lake, `harness.toml`, `metrics.toml` and `golden.json`; run the golden run in each with `--config data/hostile/channel/harness.toml` and `--golden data/hostile/channel/golden.json`. Its result file goes to that folder's own `evals/results/`.

## Where each harness layer lives

| Layer | File | What it does |
|---|---|---|
| Context | `harness/catalog.py`, `metrics.toml`, `harness/metrics.py` | Curated view grains and pitfalls; the agreed metrics |
| Metric queries | `harness/metric_query.py` | Checks a metric request and builds its parameterised SQL |
| Metric data checks | `harness/metric_data.py` | Refuses a `where` value the slice does not hold and a period after the last arrival day; warns when a period straddles it |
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
