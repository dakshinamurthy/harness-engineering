# ADR 0002: Metrics are data, and the harness writes their SQL

Date: 2026-12-10 · Status: Accepted · Feature: metric-layer (design D-1, D-11, D-13)

## Decision

Business metrics are entries in `metrics.toml` (table, measure, filter, time, allowed slices, unit; or a ratio of two metrics).
The agent asks for a metric through `query_metric`; the harness checks the request and writes the SQL.
Table, column and slice names come only from `metrics.toml` and a fixed slice map in code; every value and date is a bound parameter.

## Why

Metric SQL handed to the model as text let it fall into the status-filter and fan-out traps. Defining a metric once,
as data, removes them, and keeping model text out of SQL closes the injection path (N-2).

## Consequences

A question no metric covers goes through `run_sql`, and its answer is marked as using the agent's own definition.
New metrics need an edit to `metrics.toml`, which is checked at load.
