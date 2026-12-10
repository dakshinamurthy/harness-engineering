# ADR 0003: The agent reads the curated file as of a date

Date: 2026-12-10 · Status: Accepted · Feature: metric-layer (design D-5, D-7, D-8)

Supersedes: lakehouse-data design D-9 (lake path derived from the warehouse path) — the lake root is now `[lake] root` in `harness.toml`.

## Decision

`ask` and `eval` open `data/lake/curated/as_of=YYYY-MM-DD.duckdb` read-only, chosen by `--as-of` or, without it, the newest file.
Every accepted answer ends "As of YYYY-MM-DD.", and traces and scorecards record the date and `data_source: "curated"`.
`compare` refuses scorecards with a different data source or as-of date.

## Why

Late refunds change history, so the same question has different right answers on different dates. An answer that
does not state its date cannot be checked.

## Consequences

The old warehouse is kept but unused by the agent. Scorecards from before this change cannot be compared with new ones.
