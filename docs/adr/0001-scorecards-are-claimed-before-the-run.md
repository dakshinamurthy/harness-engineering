# ADR 0001: Scorecards are claimed before the run

Date: 2026-12-06 · Status: Accepted · Feature: eval-baseline (design D5, D9)

## Decision

An eval run creates its scorecard file (exclusive create, `"status": "incomplete"`) before the first model call,
and replaces it with the finished scorecard (`"status": "complete"`) after the last run.
A scorecard carries `schema_version`; it is the only input a future compare command reads.

## Why

A name clash found after the runs would throw away paid model calls. Claiming first makes the clash free.
The status field lets a reader tell a crashed eval from a finished one.

## Consequences

A crashed eval leaves an `incomplete` file that the user deletes. Readers must skip scorecards that are not `complete`.
