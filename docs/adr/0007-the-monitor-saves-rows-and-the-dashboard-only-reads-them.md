# ADR 0007: The monitor saves rows, and the dashboard only reads them

Date: 2026-12-19 · Status: Accepted · Feature: monitor (design D-9, D-10, D-11, D-17; spec N-2)

## Decision

`monitor` is the only command that finds what moved and the only one that asks the agent why. It saves its rows as one
JSON file per as-of date, `monitor/as_of=YYYY-MM-DD.json`, and replaces that file on each run.

`dashboard` reads the file and nothing else of the monitor's. It checks the file's shape before using any value, and it
compares the curated file's name, size and modified time with those the monitor recorded.

A missing, unreadable or out-of-date file is a state of the "What moved" card. It never stops the page from being built,
and the tiles then keep their own order.

## Why

The dashboard is a static page built with no model and no key (ADR 0005). Explanations need a model, cost money and can
fail, so they cannot run in the page build. A saved file keeps the two apart and lets the page be rebuilt at any time.

The file is a new input written by one command and read by another, possibly much later and possibly after someone
edited it. Reading it with shape checks keeps a damaged file from breaking the page or putting markup into it.

## Consequences

The page can show rows that are older than the lake; it says so and names the command to run again. Explaining a row from
the page itself would need a running server and is a later feature. A change to the file's shape raises its schema
version, and an older file is then shown as unreadable until the monitor runs again.
