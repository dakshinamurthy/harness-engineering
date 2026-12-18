# ADR 0005: The dashboard is a static page built from metric requests

Date: 2026-12-18 · Status: Accepted · Feature: dashboard-tile (design D-1, D-2, D-10, D-16 to D-19)

## Decision

`python -m pydantic_agent dashboard` writes one self-contained HTML file, `dashboards/as_of=YYYY-MM-DD.html`. Building it calls no model,
needs no API key and uses no network.

Every number on the page comes from a metric request through `metric_query.run_metric` against the curated file as of that date
(ADR 0002, ADR 0003). The dashboard modules write no SQL of their own, and the query a tile shows is the one that ran.

The page is complete HTML when it is written: every value is escaped as it is placed, and the page's one script holds no data.
A content security policy in the page allows only its own style and script blocks, so nothing is loaded from outside.

A tile is a stored metric request. Every metric in `metrics.toml` has one automatically; `dashboard.toml` is optional and holds only
extra tiles and changes.

## Why

A page that is a plain file can be opened, kept and shared without a server, and its build can be tested offline.
Going through the metric layer means a tile and the agent cannot disagree about a number, and no value from a file or the
data reaches SQL as text. Keeping data out of the script closes the markup-injection path for titles, slice values and error texts.

## Consequences

The page cannot save anything: a switch flipped on it is kept by pasting lines into `dashboard.toml` and rebuilding.
A search box that asks the agent, or any live refresh, needs a running server and is a separate decision.
Charts and the monitor's table are added to the same page by their own features and follow the same rules.
