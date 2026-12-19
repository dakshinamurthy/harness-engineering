# chart-output: user flows

> Status: draft, awaiting the user's approval. Written 2026-12-19 by the plan subagent from the approved spec (R-001 to R-010, N-1 to N-4), the approved design (D-1 to D-14, SA-1 to SA-6) and the security review (F-1 to F-8). Screens: prototype `prototype/v2/index.html` (signed off). Flow numbers start at 101 so they never clash with the tile's UF-001 to UF-015, which still hold.

## TL;DR

- Main flow: the user runs `python -m pydantic_agent dashboard --as-of DATE` as before. Each tile that has a number now also carries a small line of its metric by complete month, and a Trend button that opens a pop-up with the full chart, a table of every point and the trend's query.
- 10 flows: 4 primary (build, read the line, read a point with the pointer, Trend pop-up), 2 alternative (keyboard, narrow screen and offline), 2 edge (too little history; no number or switched off), 1 error (a trend that fails), 1 abuse (markup in a text).
- A tile's line area ends in one of five states: **drawn**, **drawn with a warning**, **too short** (a note), **failed** (a note with the reason), **none** (nothing at all, because the tile has no number). There is no loading state: the page is complete when written.
- No line state changes a tile's number, change, rank or place, or the command's exit code. The only new output is one line, "N trends could not be drawn".
- Nothing here waits on a decision. Class names used below are the page contract in `test-plan.md` (plan decision P-8).

One actor: the **user**, at the command line and then in a browser on the page opened from disk.

## Flows

| ID | Name | Type | Requirements |
|---|---|---|---|
| UF-101 | Build a page with lines | Primary | R-001, R-008, R-009, D-2, D-7, D-14, SA-3 |
| UF-102 | Read a tile's line: drawn, with a warning, with a gap | Primary | R-001, R-002, D-3, D-4, D-5, D-9 |
| UF-103 | Too little history | Edge case | R-005, D-5 |
| UF-104 | A trend that fails | Error | R-006, N-1, D-12, SA-4, SA-5 |
| UF-105 | A tile with no number; a switched-off tile | Edge case | R-007, D-13 |
| UF-106 | Read a point with the pointer | Primary | R-004, D-10, SA-1 |
| UF-107 | Read a point with the keyboard | Alternative | R-004, spec O-5, design OQ-1 |
| UF-108 | Trend pop-up: open, read, copy, close | Primary | R-003, D-6, SA-6 |
| UF-109 | Narrow screen (375 px) and offline | Alternative | N-2 |
| UF-110 | A title, warning or refusal holds markup | Abuse | SC-001, F-1, F-2 (SA-1, SA-2) |

Build-time items with no user step are in the test plan: R-010 (offline proof, README), N-3 and N-4 (no SQL of its own, nothing else changed), SA-1 (the script tests), SC-002 (no package).

---

## UF-101: Build a page with lines

**Type:** Primary
**Starts when:** `python -m pydantic_agent dashboard --as-of 2026-05-14`.
**Before it starts:** as for the tile's UF-001: valid `harness.toml` and `metrics.toml`, a curated file for the date. No key, no network.
**Requirements:** R-001, R-008, R-009, D-2, D-7, D-14, SA-3

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | User | Runs the command | Tiles are built and ranked exactly as today (`harness/dashboard.py:86-106`) | Nothing |
| 2 | System | For each result with a value | Works out the range: `to` is the last day of the last complete month, `from` is 11 months before, never before the first day of data. Fewer than two complete months: UF-103, no query | Nothing |
| 3 | System | Asks the metric layer | One request `{metric, where, from, to, every: "month"}` through `run_metric`, under the usual timeout and row cap. The headline request is not touched | Nothing |
| 4 | System | Checks the answer | Lays the rows over the months of the range. A month with no row is a gap. Any error or unclean value: UF-104 | The result gains a `Trend` |
| 5 | System | Renders and writes | Card: the small line, its caption, the Trend button. One Trend pop-up per drawn line. The page is written through a temporary file as before | The page exists or is replaced |
| 6 | System | Prints | The path; the tile-problem line if any; then "1 trend could not be drawn" or "N trends could not be drawn" if any shown tile's trend failed | Exit 0 |

```mermaid
flowchart TD
    S([dashboard --as-of DATE]) --> A[tiles built and ranked, unchanged]
    A --> B{tile has a number?}
    B -->|no| N([none: UF-105])
    B -->|yes| C{two or more complete months of data?}
    C -->|no| T([too short: UF-103])
    C -->|yes| D[run_metric: metric by month]
    D --> E{answered and clean?}
    E -->|refused, error, unclean| F([failed: UF-104])
    E -->|yes| G{two or more months with a value?}
    G -->|no| T
    G -->|yes| H([drawn, with the warning if any: UF-102])
```

*Caption: how one tile's line area gets its state. Every end still writes the page and exits 0.*

| End | When | The user sees |
|---|---|---|
| Success | Always, once the tiles are built | The path, exit 0. As of 2026-05-14 and 2026-04-30 the sample data draws every line and prints no trend line |
| Failed | Only the tile's own failed exits (tile UF-002 to UF-004) | As today; this feature adds none |

## UF-102: Read a tile's line: drawn, with a warning, with a gap

**Type:** Primary · **Starts when:** the user looks at a card whose trend is `drawn`. · **Requirements:** R-001, R-002, D-3, D-4, D-5, D-9

| # | The user sees | Detail |
|---|---|---|
| 1 | A thin green line with a dot on the latest month that has a value | One colour, `#1a8062` (D-4). No axes. The vertical scale fits the data; equal values give a flat line in the middle (D-9) |
| 2 | The caption | "By month, Jan to Apr 2026". When the as-of date is not a month's last day: "… · May 2026 is still open and is not drawn". The open month is never on the line |
| 3 | A screen reader hears the chart's name | "Net revenue by month, 4 points, latest 1,091,527.33" (`aria-label` on the SVG, `role="img"`) |
| 4 | **With a warning** (D-3) | A month has ended but its data has not fully arrived. The metric layer's sentence ("No orders have arrived after 2026-04-30; the period to 2026-05-31 is incomplete.") is shown under the line and in the pop-up |
| 5 | **With a gap** (D-5) | A month in the range with no row or a null value: the line breaks there, the month keeps its place, and the pop-up's table row reads "No rows". A lone month between two gaps is a dot |

Checked on a scratch lake on 2026-12-19: as of 2026-06-15 the metric layer answers a January-to-May request with four rows (no May row) and that warning. So in the sample data, steps 4 and 5 appear together: a warning and May as a gap.

| End | When | The user sees |
|---|---|---|
| Success | Two or more months have a value | The line, the caption, the Trend button |
| Too short | Fewer than two months have a value | UF-103 |

## UF-103: Too little history

**Type:** Edge case · **Starts when:** fewer than two complete months lie between the first day of data and the as-of date (as of 2026-02-10), or fewer than two months of the range have a value. · **Requirements:** R-005, D-5

The card keeps its number. Where the line would be it shows the note "Not enough complete months for a trend". No line, no Trend button, no pop-up. With fewer than two complete months no query runs at all. It is not a problem: nothing is printed and nothing is counted.

## UF-104: A trend that fails

**Type:** Error · **Starts when:** the trend's request is refused, fails, or returns something unclean. · **Requirements:** R-006, N-1, D-12, SA-4, SA-5

| Cause | The note on the card | The terminal |
|---|---|---|
| The metric layer refuses the request (a `QueryRejected` with no cause) | "Trend could not be drawn" and the metric layer's sentence, cut to 300 characters | Nothing on the error stream |
| The query fails or times out, or any other error | "Trend could not be drawn" and the kind of error only (for example `IOException`) | One printable line with the detail on the error stream |
| An unclean answer (SA-4): a value that is not a finite number, a row outside the range, a result cut by the row cap | "Trend could not be drawn" and the kind | One printable line |

In every case: the tile keeps its number, change, rank and place; it has no line and no Trend button; every other tile is unaffected; the page is written; the command exits 0 and prints "1 trend could not be drawn" (or "N trends…") after the path and the tile-problem line. A switched-off tile's failed trend is not counted.

A real case: a tile with fixed dates in April 2026, built as of a date so late that the 12-month range starts after the last arrival day. The tile has its number; the trend is refused ("No orders have arrived after 2026-04-30; the request starts on …").

## UF-105: A tile with no number; a switched-off tile

**Type:** Edge case · **Requirements:** R-007, D-13

- **No number** (refused, no rows, failed, not yet): the card shows only its own state, as today. No line, no trend note, no Trend button, no trend query. As of 2026-01-20 every tile is like this.
- **Switched off**: its trend is built and written into the page inside the hidden card, like its number (tile D-4). Flipping its switch in Configure shows the card with its line at once. Its Trend pop-up is in the page too.

## UF-106: Read a point with the pointer

**Type:** Primary · **Starts when:** the pointer moves over a chart, small or full. · **Requirements:** R-004, D-10, SA-1

| # | Who | Does | The system responds |
|---|---|---|---|
| 1 | User | Moves the pointer over the chart | The script finds the nearest point's marker from the markers' places on screen |
| 2 | System | Shows that marker | The marker (a dot and its vertical line, drawn by the build) gets a class that shows it. The line under the chart reads "Feb 2026: 1,061,370.74", copied from the marker's `data-label` with `textContent` |
| 3 | User | Moves away | The marker is hidden again and the reading line is emptied |

The script holds no number and builds nothing: every label is already in the page.

## UF-107: Read a point with the keyboard

**Type:** Alternative · **Requirements:** R-004, spec O-5, design OQ-1

Tab reaches each chart (`tabindex="0"`), with a visible focus ring. On focus the latest point is shown with its label. Left arrow moves one month back, right arrow one month forward; at either end the key does nothing. Months that are gaps are skipped. Leaving the chart hides the marker. This is checked with real key presses at verify (M-23): the prototype never showed it working on one.

## UF-108: Trend pop-up: open, read, copy, close

**Type:** Primary · **Starts when:** the user presses Trend on a card. · **Requirements:** R-003, D-6, SA-6

| # | Who | Does | The system responds |
|---|---|---|---|
| 1 | User | Presses Trend | The dialog `tN-trend` opens, titled "Net revenue by month · as of 2026-05-14" |
| 2 | User | Reads | The full chart with three values on the vertical axis (lowest, middle, highest) and the months below; "The scale fits the data and does not start at zero."; the warning if any; a table, Month and Value, one row per month ("No rows" for a gap) |
| 3 | User | Reads on | Below the table: the request, the SQL, its parameters and the source file's name, in the Query pop-up's form |
| 4 | User | Presses Copy query | As in the Query pop-up: "Copied", or the query is selected and the line says which keys to press |
| 5 | User | Closes with Close, Escape or a click outside | The dialog closes and focus returns to that card's Trend button |

The Query pop-up is unchanged. Pointer and keyboard reading (UF-106, UF-107) work on the full chart too.

| End | When | The user sees |
|---|---|---|
| Success | The trend is drawn | The pop-up |
| Not offered | Too short, failed or none | No Trend button |

## UF-109: Narrow screen (375 px) and offline

**Type:** Alternative · **Requirements:** N-2

At 375 px the cards stack in one column, each small line fits its card with no sideways scroll, and the Trend pop-up fits the window with its chart scaled down and its table readable. With the network off the page looks and works the same; the console shows no blocked request and no policy violation.

## UF-110: A title, warning or refusal holds markup (abuse)

**Type:** Abuse · **Requirements:** SC-001, F-1, F-2 (SA-1, SA-2)

A tile titled `<script>alert(1)</script>`, a warning or a refusal sentence holding `"><img src=x onerror=alert(1)>`: each is shown as that text in the chart's name, the warning, the note and the pop-up's title. Nothing runs and no element is added. Words go only into element text, `aria-label` and one `data-` attribute per marker; the SVG's geometry holds only numbers the build formats.

## Check against the designs

Prototype v2 is signed off. Differences, all decided in the design:

| Gap | Kind | Flow | Prototype v2 | What differs | Effect |
|---|---|---|---|---|---|
| G-101 | Changed | UF-102 | Grey line, green latest point | One green for both (D-4) | Seen at verify |
| G-102 | Not designed | UF-103, UF-102 | none | The "not enough months" note, the warning under the line, a gap in the line | Built in the style of the page's notes; seen at verify |
| G-103 | Added | UF-108 | Table with a Note column; no query | Table is Month and Value; the trend's query sits below it (D-6) | Seen at verify |
| G-104 | Changed | UF-106 | A tooltip that follows the pointer | A fixed line under the chart; the script moves nothing (D-10, SA-1) | Seen at verify |

## Requirements covered

| Requirement | Flows | Coverage |
|---|---|---|
| R-001 | UF-101, UF-102 | Full |
| R-002 | UF-102 | Full |
| R-003 | UF-108 | Full |
| R-004 | UF-106, UF-107 | Full; real key presses at verify |
| R-005 | UF-103 | Full |
| R-006, N-1 | UF-104 | Full |
| R-007 | UF-105 | Full |
| R-008 | UF-101, UF-104 | Full (proved by tests) |
| R-009 | UF-101 | Full (proved by tests, not seen by the user) |
| R-010 | none (build-time) | Test plan |
| N-2 | UF-109 | Full |

## Security hand-off flows

| Review's note | Here |
|---|---|
| A marker's label holding `<b>` reads as text | UF-110; M-28 at verify. A label holds only a month and a formatted number, so the check is made on the title in the chart's name and the pop-up's heading |
| No policy violation with charts drawn | UF-109; M-21 at verify |
| A failing or unclean trend never loses the page (F-4) | UF-104 |

LLM Top 10: not applicable. The feature calls no model and builds no prompt.

## Requirements without a flow

None. R-010, N-3 and N-4 have no user step and are covered by the test plan.
