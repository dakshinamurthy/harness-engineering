# Prototype feedback: dashboard-tile

Questions the prototype answers (agreed 2026-12-17):

1. Which tile layout reads fastest: large number cards in a grid, or compact rows?
2. Is it clear which as-of date the page used, and what changed between 2026-04-30 and 2026-05-14?
3. Is a tile that is incomplete or failed clear without hiding the other tiles?

## v1 (2026-12-17)

The user's message, verbatim: "Can these tiles be dynamically configured instead of everything from dashboard.topml file? How about we add an enable/disable for each? The tile with the highest deviation gets the highest priority"

| # | Feedback | Mark | What v2 does |
|---|---|---|---|
| F-1 | "Can these tiles be dynamically configured instead of everything from dashboard.topml file?" | change | Every metric in `metrics.toml` gets a tile automatically; `dashboard.toml` becomes optional and holds only extra tiles and overrides. A "Configure tiles" panel on the page lists every tile. How a change made on the page is kept is an open question (see below). |
| F-2 | "How about we add an enable/disable for each?" | change | Each tile has a Show switch in the Configure panel; a switched-off tile leaves the page and the header counts shown and hidden tiles. |
| F-3 | "The tile with the highest deviation gets the highest priority" | change | Tiles are ordered by the size of their change against the previous period, largest first, whichever direction; each shows its rank. A control switches back to the configured order for comparison. |

Questions 1 to 3 above were not answered in this round.

## Open after v1

- F-1: where a change made on the page is kept. A static page cannot write `dashboard.toml`. Orchestrator's options: the page shows the lines to paste into the file; the browser remembers it (this browser only); or a small local server writes the file.
- F-3: where tiles with no comparison, no data or an error sit in the order. v2 puts them last (orchestrator's guess).
- F-3: whether a tile with an incomplete period is ranked. In v2, as of 2026-05-14, the top tile is "Active customers, quarter to date" at -31.5%, a drop caused only by data that has not arrived.
- Orchestrator's guesses carried from v1, not yet decided by the user: to-date tiles compare with the same days of the previous period; amounts carry no currency symbol; a bad tile entry fails alone.

## v2 (2026-12-17)

The user's message, verbatim: "Can the dashboard also show the data or query that powered the number?"

| # | Feedback | Mark | What v3 does |
|---|---|---|---|
| F-4 | "Can the dashboard also show the data or query that powered the number?" | change | "Show request" becomes "Show source". It opens three parts under the tile: the request, the SQL the harness wrote for it (with its parameters and the curated file it ran on), and the rows that query returned. A refused tile shows its request and says no query ran. |

The question put after v2 (where a switch made on the page is kept) was not answered; it stays open, as do the two ranking points and questions 1 to 3.

## Open after v2

- F-4: how many rows the source view shows when a later tile returns many (a sliced tile). Every v3 tile returns one row.

## v3 (2026-12-17)

The user's message, verbatim: "Make it like a pop-up with a copy option on click of query button"

| # | Feedback | Mark | What v4 does |
|---|---|---|---|
| F-5 | "Make it like a pop-up with a copy option on click of query button" | change | Each tile has a "Query" button. It opens a pop-up over the page with the query the harness wrote, a "Copy query" button, the rows returned and the request. Close, Escape or a click outside closes it. A refused tile's pop-up says no query ran and its copy button is disabled. |

## Open after v3

- F-5: the copy was not seen succeeding. A scripted click in the preview was refused by the browser and the fallback message showed ("Could not copy; the query is selected, press Ctrl or Cmd+C"); a real click by the user is untested.
- Still open from earlier rounds: questions 1 to 3, where a switch made on the page is kept, and the two ranking points.
