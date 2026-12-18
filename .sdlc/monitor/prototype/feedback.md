# Prototype feedback: monitor

Decided by the user before the prototype (2026-12-17):

| Question | The user's answer |
|---|---|
| Work type | "New feature (Recommended)" |
| What it watches | "Period over period (Recommended)": every metric, and one level down by each slice it allows, last complete month against the month before |
| Where findings appear | "What moved becomes a point and the corresponding tile will be prioritised in the display order." |
| What a point is | "When i meant a point, i mean a row in the table. This record will determine which of the metrics have moved. I didn't mean a point on the chart." |
| What counts as a finding | "A threshold you can set (Recommended)": default 10%, with a minimum size for slices |
| Display order | "Tiles with points first (Recommended)": this changes dashboard-tile R-006 |
| Depth | "One slice at a time (Recommended)" |
| Prototype | "Prototype first (Recommended)" |

Orchestrator's reading of "a row in the table": each thing that moved is one record in a "What moved" table; a metric has moved when it has at least one record; its tile comes first. Whether the table is also kept as a file is not yet asked.

Questions the prototype answers (set by the orchestrator; the user chose a prototype but has not yet agreed these):

1. Is one table of rows, above the tiles, the right place and shape for "what moved"?
2. Is the order clear: tiles with rows first, by their largest row, then the rest by their own change?
3. Does the threshold behave as expected, including a month where nothing passes it?

## v1 (2026-12-17)

Built on chart prototype v2. No feedback yet.

### Feedback on v1

The user's message, verbatim: "Under what moved, can we also have a last column that says why this moved?"

| # | Feedback | Mark | What v2 does |
|---|---|---|---|
| F-1 | "can we also have a last column that says why this moved?" | change | A "Why" column, worked out from the data with no model: for a row about a slice value, the value of another slice inside it that gives most of the change, with its amount and share; for a whole metric, its largest slice value; for a rate, how its two parts moved; "spread, no single driver" when nothing gives more than half. |

The three prototype questions were not answered in this message.

## v2 (2026-12-17)

No feedback yet.

Open after v1:

- F-1: who writes "why". v2 computes it from the data (where the change sits). The alternative is the agent writing an explanation per row, which needs a model and makes the feature AI-driven.
- F-1 reaches two slices deep for the rows that passed the threshold (inside `country = DE`, by channel), although the user chose "one slice at a time" for finding rows.
- Percent change of a rate (3.4% to 4.2% shown as 22.4%); the three-rows-per-metric and 5%-of-metric limits; whether rows are also kept as a file.

### Feedback on v2

Asked: "Should 'why' be computed from the data as in v2, or written by the agent?" The user's message, verbatim: "Written by the agent"

| # | Feedback | Mark | Result |
|---|---|---|---|
| F-2 | "Written by the agent" | change | The agent writes each row's "why". The monitor becomes AI-driven: it needs a prompt, a golden dataset, evals and a real-model run. The orchestrator recommended the computed version; the user chose the agent. |

Consequence to settle with the user: dashboard-tile rule N-1 says building the dashboard calls no model and needs no key. An agent-written "why" on that page either comes from a separate step that runs first, or N-1 changes.

Answers given after F-2 (2026-12-17):

| # | Question | The user's answer | Mark |
|---|---|---|---|
| F-3 | Where does the agent run? | "A separate monitor step (Recommended)": `harness monitor --as-of DATE` finds the rows, asks the agent why and saves them as records; `harness dashboard` only reads them, so dashboard-tile N-1 stays | requirement |
| F-4 | How does the agent explain a row? | "The existing ask path (Recommended)": a question per row, run as `ask` runs, under the same answer checks | requirement |
| F-5 | How many rows per run? | "The five largest (Recommended)", changeable in `dashboard.toml` | requirement |
| F-6 | What does "Why" show with no agent answer? | "A plain status": not explained yet, the agent could not tell, or explanation failed. The computed line of v2 is dropped | change |

## v3 (2026-12-17)

"Why" holds the agent's sentences for the five largest rows, each ending with the as-of date and a line naming the model; the other rows and the two no-answer cases show a plain status. A "Monitor run for this date" switch shows the page when no monitor run exists. No feedback yet.

Open after v2:

- The threshold switch in the prototype stands in for the setting the monitor run uses; on the real page the rows are already saved, so the page has no threshold control.
- Percent change of a rate (3.4% to 4.2% shown as 22.4%); the three-rows-per-metric and 5%-of-metric limits.
- No hosted model run has worked in this project since the quota problem; the local model answered 5 of 8 golden questions.

### Feedback on v3

The user's message, verbatim: "Instead of show tile as text, can we make it an icon?"

| # | Feedback | Mark | What v4 does |
|---|---|---|---|
| F-7 | "Instead of show tile as text, can we make it an icon?" | change | Each row's "Show tile" text becomes an icon button (the Lucide eye, black line, drawn inside the page). Its name for screen readers and its hover text are "Show tile: <metric>". |

## v4 (2026-12-17)

No feedback yet.

### Feedback on v4

The user's message, verbatim: "Can we also add a pill box that shows the definition of the metric?"

| # | Feedback | Mark | What v5 does |
|---|---|---|---|
| F-8 | "Can we also add a pill box that shows the definition of the metric?" | change | Each tile has a "Definition" pill at the top of its card. Pressing it opens the metric's description from `metrics.toml` and the slices it can be split by; pressing it again closes it. Orchestrator's reading: the pill sits on the tile, not in the What moved table, and opens on a press rather than showing the text all the time. |

## v5 (2026-12-17)

No feedback yet.

### Feedback on v5

The user's message, verbatim: "Let's make it an info icon instead of a pill box."

| # | Feedback | Mark | What v6 does |
|---|---|---|---|
| F-9 | "Let's make it an info icon instead of a pill box." | change | The pill is gone. An info icon (the Lucide "info" circle, black line) sits beside each tile's title; pressing it opens the same definition at the top of the card, and pressing it again closes it. Its name and hover text are "Definition of <metric>". |

## v6 (2026-12-17)

No feedback yet.

### Feedback on v6

The user's message, verbatim: "The metric definition can be displayed on hover on the info icon, instead of the tile"

| # | Feedback | Mark | What v7 does |
|---|---|---|---|
| F-10 | "The metric definition can be displayed on hover on the info icon, instead of the tile" | change | Nothing opens inside the tile any more. Pointing at the info icon shows the definition in a small tooltip under the icon; moving away hides it. Orchestrator's addition so it works without a mouse: keyboard focus or a tap on the icon shows it too, and Escape hides it. |

## v7 (2026-12-17)

No feedback yet.

### Feedback on v7

The user's message, verbatim: "The hover text is blocking the text in the box. Can we show it above the box"

| # | Feedback | Mark | What v8 does |
|---|---|---|---|
| F-11 | "The hover text is blocking the text in the box. Can we show it above the box" | change | The tooltip sits just above the tile's card, lined up with its left edge, so it covers nothing inside the card. |

## v8 (2026-12-17)

No feedback yet.

### Feedback on v8

The user's message, verbatim: "Sign off v8 / Can you shorten the tooltip"

| # | Feedback | Mark | What v9 does |
|---|---|---|---|
| F-12 | "Sign off v8" | sign-off | Recorded. |
| F-13 | "Can you shorten the tooltip" | change | The tooltip is one line: the metric's description only. The "can be split by" line and the file name are gone, and it is slim enough to fit in the gap above the card. |

## v9 (2026-12-17)

v8 as signed off, with the one change the user asked for in the same message. The spec is written from v9.
