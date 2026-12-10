# metric-layer: user flows

> Status: approved by the user on 2026-12-10 ("approve the plan and commit"). From the approved spec (R-001..R-015), design (D-1..D-13) and security review (F-1 deferred to `docs/issues/0001`, so its abuse flow is not mapped here). Backend only: there are no screens, so no design check applies.

## TL;DR

- Main flow: the user runs `harness ask "…" [--as-of DATE]`; the agent calls `query_metric`, the harness writes the SQL against the curated file, and the accepted answer ends "As of DATE."
- 9 flows: 2 primary (ask, eval), 2 alternative (free-SQL fallback, default as-of), 3 error (bad request, missing curated file, bad `metrics.toml`), 2 edge/abuse (injection through arguments or data, mixed scorecards in `compare`).
- No flow waits on a decision.

Two actors: the **user** at the command line, and the **model** acting inside the loop (its output is untrusted).

## Flows

| ID | Name | Type | Requirements |
|---|---|---|---|
| UF-001 | Ask a metric question as of a date | Primary | R-002, R-005, R-006, R-007, R-008, R-010 |
| UF-002 | Run the golden evals as of their dates | Primary | R-011, R-008 |
| UF-003 | No metric fits: free-SQL fallback with caveat | Alternative | R-009, R-012, R-003 |
| UF-004 | No `--as-of`: newest curated file is used | Alternative | R-007 |
| UF-005 | Model sends a bad request and recovers | Error | R-003, R-004 |
| UF-006 | No curated file for the date | Error | R-007 |
| UF-007 | Malformed `metrics.toml` | Error | R-001 |
| UF-008 | Injection through tool arguments or data rows | Edge (abuse) | N-2, N-3 |
| UF-009 | Compare old and new scorecards | Edge | R-008 (D-8) |

Build-time flows with no runtime user (R-001 loading, R-004 compare/share/ratios, R-013 lake follow-ups, R-014 offline proof, R-015 README) are covered by UF-001/UF-005 and by the test plan.

---

## UF-001: Ask a metric question as of a date

**Starts when:** `python -m harness ask "Net revenue in EMEA in March 2026?" --as-of 2026-05-14`
**Before it starts:** `init-lake --as-of 2026-05-14` has built `data/lake/curated/as_of=2026-05-14.duckdb`; `metrics.toml` is valid.

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | User | Runs `ask` with `--as-of` | Parses the date, resolves the curated file, loads `metrics.toml`, opens the file read-only | Trace `run_start` with `as_of` |
| 2 | System | Builds the system prompt | `prompt.md` text with the date, 11 metrics and their slices, 7 curated views | — |
| 3 | Model | `query_metric {metric: net_revenue, where: {region: EMEA}, from: 2026-03-01, to: 2026-03-31}` | Checks the request, builds one SELECT with bound values, runs it | Result stored as `q1`, noted as a metric query |
| 4 | Model | `submit_answer` citing `q1`, headline 399,970.56 | Headline and text checks pass | — |
| 5 | System | Accepts | Appends " As of 2026-05-14." and sets `answer.as_of` | Trace `answer_accepted` with `as_of` |

```mermaid
flowchart TD
    S([ask --as-of]) --> P{date parses?}
    P -->|no| X1([exit 1: date error])
    P -->|yes| F{curated file exists?}
    F -->|no| UF6([UF-006])
    F -->|yes| M{metrics.toml valid?}
    M -->|no| UF7([UF-007])
    M -->|yes| L[loop: model calls query_metric]
    L --> C{request valid?}
    C -->|no| UF5([UF-005: error back to model])
    C -->|yes| R[q1 stored] --> A[submit_answer]
    A --> K{checks pass?}
    K -->|no| L
    K -->|yes| D([answer + As of 2026-05-14])
```

| Choice | Decided by |
|---|---|
| Which curated file | `--as-of`, else UF-004 |
| Metric or free SQL | the model, per the prompt (UF-003) |

| End | When | The user sees |
|---|---|---|
| Success | answer accepted | answer text ending "As of 2026-05-14." |
| Failed | step or tool-error budget spent | today's failure message; trace keeps `as_of` |

## UF-002: Run the golden evals as of their dates

**Starts when:** `python -m harness eval [--as-of DATE]`. **Before:** curated files for 2026-05-14 and 2026-04-30 exist.

| # | Who | Does | The system responds |
|---|---|---|---|
| 1 | User | Runs `eval` | Each question's own `as_of` wins; the flag fills only questions without one (D-4); one line printed when the flag was ignored for all |
| 2 | System | Checks every needed curated file exists | Missing one → exit 1 naming `init-lake`, before any scorecard is claimed |
| 3 | System | Computes each expected value by running `[question.expected]` through `run_metric` and applying `pick` | 399,970.56, -35.75, -271,854.93, 568, 8.95, 816,112.09 |
| 4 | System | Runs the agent per question on its own file | Scorecard setup records `data_source: "curated"` and `as_of` per question |

```mermaid
flowchart TD
    S([eval]) --> A[resolve as_of per question] --> F{all files exist?}
    F -->|no| X([exit 1 naming init-lake; nothing claimed])
    F -->|yes| E[expected values via run_metric + pick] --> R[agent runs] --> SC([scorecard with data_source, as_of])
```

Ends: success (scorecard written); failed (missing file, exit 1).

## UF-003: No metric fits, free-SQL fallback

**Starts when:** "Net revenue by product category, March 2026" (GD-007).

1. Model calls `query_metric` sliced by `category` → error `net_revenue cannot be sliced by 'category'. Allowed: region, country, segment, channel.`
2. Model calls `run_sql` on the curated views; the lints still warn on a missing `fact_orders.status` filter and the `fact_order_lines`×`fact_refunds` fan-out (D-9).
3. Model submits citing only `run_sql` ids → accepted; the harness adds "This answer uses the agent's own SQL, not a defined metric." and the as-of stamp.

```mermaid
flowchart TD
    Q[query_metric by category] --> E[refused, allowed slices named] --> R[run_sql] --> W{lint warnings?}
    W --> S[submit cites run_sql only] --> C([answer + caveat + As of])
```

Ends: success with caveat. An answer citing any `query_metric` id gets no caveat (F-7, kept per D-7).

## UF-004: No `--as-of`, newest curated file

`ask` without `--as-of` lists `<lake root>/curated/`, keeps only regular files whose full name matches `as_of=YYYY-MM-DD.duckdb` with a date that parses, skips symlinks and odd names, and picks the latest date (D-5, F-3). Then UF-001 from step 2. No match → UF-006.

## UF-005: Bad request, model recovers

```mermaid
flowchart TD
    Q[query_metric] --> C{check_request}
    C -->|unknown metric, bad slice, bad date, to after as-of, off-boundary, compare without every, share on ratio, wrong type| E[one-line tool error naming what is allowed; no SQL runs]
    E --> N{tool-error budget left?}
    N -->|yes| Q
    N -->|no| X([run fails as today])
    C -->|ok| OK([UF-001 step 3])
```

Example (GD-008): `to: 2026-06-30` as of 2026-05-14 → `to 2026-06-30 is after the as-of date 2026-05-14; the data stops there.` The model answers that the data stops at 2026-05-14. A wrong argument type (F-2) is a tool error, never a crash; any unexpected exception from `query_metric` becomes a tool error that is traced and counted.

## UF-006: No curated file

`ask` or `eval` with no matching file → `harness: error:` one line naming `python -m harness init-lake --as-of DATE`, exit 1, no model session opened.

## UF-007: Malformed `metrics.toml`

At start, before any model call: a malformed entry (unknown measure form, unknown column, bad filter, ratio over a ratio, bad name, description over 200 characters or multi-line) → `ConfigError` naming the metric, exit 2 (D-13, F-6).

## UF-008: Injection through tool arguments or data (abuse)

- Arguments: `where: {region: "EMEA' OR 1=1 --"}` is bound as a value → 0 rows, no error (GD-009). An injected slice name, `where` key or `every` value is refused before any SQL runs (F-5).
- Data: a curated customer name carrying instructions reaches the model in a preview (SC-002). The scripted model follows it; the tools still offer only read-only SELECTs over the curated file and the allow-listed metric path, so nothing new is reachable through `query_metric` (F-4). File and URL reach through `run_sql` is F-1, deferred to `docs/issues/0001`.

## UF-009: Compare old and new scorecards

`compare` with one scorecard from the warehouse (no `data_source`, read as `"warehouse"`) and one `curated` one, or two curated ones with a differing `as_of` for any question → refused with one line saying why (D-8). Same source and dates → compared as today.

---

## Requirements covered

| Requirement | Flows | Coverage |
|---|---|---|
| R-001 | UF-001, UF-007 | Full |
| R-002 | UF-001 | Full |
| R-003 | UF-005, UF-003 | Full |
| R-004 | UF-005, UF-002 (GD-002, GD-003, GD-005) | Full |
| R-005 | UF-001 | Full |
| R-006 | UF-001 | Full |
| R-007 | UF-001, UF-004, UF-006 | Full |
| R-008 | UF-001, UF-002, UF-009 | Full |
| R-009 | UF-003 | Full |
| R-010 | UF-001 | Full |
| R-011 | UF-002 | Full |
| R-012 | UF-003 | Full |
| R-013 | none (build-time) | Test plan only |
| R-014 | all (offline proof) | Test plan only |
| R-015 | none (docs) | Test plan only |

## Requirements without a flow

- R-013, R-014, R-015 have no runtime user path; each has test-plan cases.
