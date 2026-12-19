# ADR 0006: Charts are SVG written at build time, with no chart library

Date: 2026-12-18 · Status: Accepted · Feature: chart-output (design D-1, D-10, D-11)

## Decision

Every chart on the dashboard page is an SVG element that Python writes when the page is built. The project adds no chart
library, in Python or in the page.

The SVG holds coordinates the build works out from the metric layer's values, and words that pass through the page's one
escape function. Each point's marker and label is in the page when it is written.

The page's script draws nothing. It shows one prepared marker at a time and copies that marker's prepared label as text.

## Why

A library in the page would have to be bundled into the file and would build markup in the browser, which the page's rules
forbid (ADR 0005: the script holds no data and the policy allows only the page's own script). Drawing a line and three axis
values is little code, and the output can be tested offline as text.

## Consequences

A new kind of chart (bars, shares) is new drawing code of our own. Hover and keyboard reading work only over points
prepared at build time. If a later feature needs many chart kinds, a library becomes worth its cost and this decision is
revisited then.
