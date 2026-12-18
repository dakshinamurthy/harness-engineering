# dashboard-tile: user flows

> Status: approved by the user with changes on 2026-12-18; revised the same day for design amendments PA-1 to PA-8 and spec amendments A-4 to A-6. From the approved spec (R-001 to R-013, N-1 to N-4, amendments A-2 to A-6), the design (D-1 to D-25, DA-1, SA-1 to SA-10, PA-1 to PA-8) and the security review (F-1 to F-11). Screens: prototype `prototype/v4/index.html` (signed off), and the monitor's prototype v9 for the info icon and its tooltip (A-3). Amendment A-1 (moved tiles first) is not in this feature.

## TL;DR

- Main flow: the user runs `python -m pydantic_agent dashboard --as-of DATE`. The command reads the settings, the metrics and the optional `dashboard.toml`, asks the metric layer for every tile, and writes `dashboards/as_of=DATE.html`. The user opens that file from disk and reads the tiles, largest change first.
- 15 flows: 5 primary (build, tiles file, read a tile, Configure switches, Query pop-up), 3 alternative (info icon, keyboard and offline use, the first version's command), 5 error (no curated file, a bad file, the page cannot be written, a tile with its own state, an invalid entry that is ignored), 2 abuse (markup in a text, SQL in a `where` value).
- The command ends in one of three ways: exit 0 with a page, exit 1 with nothing written (no data file, or the page cannot be written), exit 2 with nothing written (a bad settings, metrics or tiles file).
- A tile ends in one of six states: a value (`ok`), "Incomplete period" (`incomplete`), "No data for this period" (`refused`), "No rows for this period" (`no_rows`), "The query failed" (`failed`), "No complete month yet" (`not_yet`). No tile's state stops another tile or the page.
- An invalid entry in `dashboard.toml` is not a tile. It is ignored, reported on the terminal with its position and the reason, and counted in the Configure panel (PA-1).
- No flow waits on a decision. The user's answers to the plan's open points are in the design as PA-1 to PA-8; what is still open is at the end of `tasks.md`.

One actor: the **user** at the command line and then in a browser, with the page opened from disk. Text from `dashboard.toml`, `metrics.toml`, the data and error messages is shown as text, never as markup.

## Flows

| ID | Name | Type | Requirements |
|---|---|---|---|
| UF-001 | Build the dashboard | Primary | R-001, R-002, R-010, R-012, DA-1 |
| UF-002 | No curated file for the date | Error | R-001 |
| UF-003 | A settings, metrics or tiles file is bad | Error | R-003, D-7, D-22, SA-5 |
| UF-004 | The page cannot be written | Error | D-10, SA-6 |
| UF-005 | Add, change or switch off tiles in `dashboard.toml` | Primary | R-003, R-004, R-007 |
| UF-006 | Read a tile and the order of tiles | Primary | R-005, R-006, A-2 |
| UF-007 | A tile with its own state | Error | R-008, A-5, N-4, D-21, D-23, SA-4, PA-2, PA-4, PA-7 |
| UF-008 | Configure: switch tiles on the page and keep the change | Primary | R-007, D-4, D-11, SA-8 |
| UF-009 | Query pop-up and Copy query | Primary | R-009, D-12, D-14, D-24 |
| UF-010 | Info icon: the metric's definition | Alternative | A-3 |
| UF-011 | Keyboard only, offline, narrow screen | Alternative | R-011, N-1 |
| UF-012 | Run it as `python -m harness dashboard` | Alternative | DA-1, D-25 |
| UF-013 | A title, value or description holds markup | Abuse | SC-001, F-1, F-2, F-3 |
| UF-014 | A `where` value holds a quote or SQL | Abuse | SC-003, F-4 |
| UF-015 | An invalid entry in `dashboard.toml` is ignored and reported | Error | R-003, R-008, A-4, PA-1 |

Build-time items with no user step are covered by the test plan: R-013 (offline proof, README), N-2 and N-3 (no SQL of its own, nothing else changed), D-1 (module split), SA-9 (the new `params` field stays out of the agent's tool output).

---

## UF-001: Build the dashboard

**Type:** Primary
**Starts when:** `python -m pydantic_agent dashboard --as-of 2026-05-14` (without `--as-of`: the newest curated file).
**Before it starts:** `harness.toml` and `metrics.toml` are valid; the curated file for the date exists (`init-lake --as-of DATE`). No key and no network are needed.
**Requirements:** R-001, R-002, R-010, R-012, DA-1

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | User | Runs the command | `main` sees `dashboard` and goes to `_dashboard` before `load_config` (D-2). `config.load_settings` gives the root, the lake root and the limits | Nothing |
| 2 | System | Finds the data | `lake.curated_file` returns the file and its date. `--as-of` text becomes a `date` first | Nothing |
| 3 | System | Loads the tiles | `load_metrics`, then `load_tiles`: one automatic tile per metric in `metrics.toml` order, then the entries of `dashboard.toml` if the file exists | Nothing |
| 4 | System | Builds each tile | Opens the file read-only with `sql_runner.connect`. Per tile: resolve the period, check the entry, call `run_metric`, record value, change, status and the queries that ran. Any error stays on that tile | Nothing |
| 5 | System | Ranks and renders | Complete tiles with a change go first, by size of percent change. `render_page` returns one HTML string with every value escaped | Nothing |
| 6 | System | Writes the page | A temporary file in `dashboards/`, then `os.replace` onto `dashboards/as_of=2026-05-14.html` | The page exists or is replaced |
| 7 | System | Prints | The page's path. Then "N tiles have a problem" when N is above 0. One stderr line for each ignored entry of `dashboard.toml` (UF-015) | Exit 0 |
| 8 | User | Opens the file in a browser | Header: as-of date, the orders' last arrival day, "N of M tiles shown", the command that built it. Then the tiles | Nothing |

```mermaid
flowchart TD
    S([dashboard --as-of DATE]) --> A{harness.toml and metrics.toml valid?}
    A -->|no| X2([UF-003: exit 2, nothing written])
    A -->|yes| B{curated file for the date?}
    B -->|no| X1([UF-002: exit 1, run init-lake])
    B -->|yes| C{dashboard.toml present?}
    C -->|no| D[11 automatic tiles]
    C -->|yes, bad as a whole| X2
    C -->|yes| E[automatic tiles plus entries, UF-005]
    D --> F[each tile: run_metric, UF-006 or UF-007]
    E --> F
    F --> G{dashboards/ a real folder, page written?}
    G -->|no| X3([UF-004: exit 1, old page kept])
    G -->|yes| H([exit 0: path printed, problems counted])
```

*Caption: the command's four ends. UF-002, UF-003 and UF-004 are the three failed exits of this diagram.*

**Choices along the way**

| # | Choice | Options | Decided by |
|---|---|---|---|
| 1 | Which date | The one given / the newest curated file | `--as-of` |
| 2 | Which tiles | Automatic only / automatic plus `dashboard.toml` | Whether the file exists |
| 3 | What the header's command says | `python -m pydantic_agent ...` / `python -m harness ...` | The version that ran (DA-1). Rebuilt from the parsed date; never the typed arguments (SA-7) |

**Ways it ends**

| End | When | The user sees |
|---|---|---|
| Success | The page is written | The path, exit 0; a count line when a tile has a problem |
| Failed | UF-002, UF-003, UF-004 | One line on stderr; exit 1 or 2; no new page |

## UF-002: No curated file for the date

**Type:** Error · **Starts when:** UF-001 step 2 finds no `as_of=DATE.duckdb`, or the lake holds none at all. · **Requirements:** R-001

The command prints `LakeError`'s one line, which names `init-lake --as-of DATE`, and exits 1. No `dashboards/` folder or file is made. A date that is not `YYYY-MM-DD`, or before the first day of data, ends the same way with the lake's own line.

| End | When | The user sees |
|---|---|---|
| Failed | No file for the date | `pydantic_agent: error: No curated file for 2026-05-01 in ... Run: python -m harness init-lake --as-of 2026-05-01`; exit 1 |
| Success | After `init-lake`, the user runs the command again | UF-001 |

## UF-003: A settings, metrics or tiles file is bad

**Type:** Error · **Starts when:** UF-001 step 1 or 3 cannot read a file. · **Requirements:** R-003, D-7, D-22, SA-5

| File | What is wrong | The user sees |
|---|---|---|
| `harness.toml` | Missing, not TOML, an unknown `[limits]` setting | `pydantic_agent: error: ...` naming the file (and the line for a TOML error); exit 2 |
| `metrics.toml` | Missing, not TOML, a bad metric | The metric layer's existing line; exit 2 |
| `dashboard.toml` | Not TOML; not UTF-8; over 256 KB; cannot be read; `tile` is not a list of tables; more than 50 tiles with the automatic ones | One line naming the file and what is wrong; exit 2 |

Nothing is queried and nothing is written. A page from an earlier build stays as it was. A problem with **one entry** is not this flow: that entry is ignored and the build goes on (UF-015).

## UF-004: The page cannot be written

**Type:** Error · **Starts when:** UF-001 step 4 or 6 fails. · **Requirements:** D-10, SA-6

| What is wrong | The user sees |
|---|---|
| `dashboards` is a link, or exists and is not a folder | One line saying it must be a real folder; exit 1. The link's target is untouched |
| The write fails (disk full, no permission), or rendering raises | One line with the error's type; exit 1. The old page is unchanged and no `.tmp` file is left |
| The curated file cannot be opened as a database | One line with the error's type; exit 1 |

## UF-005: Add, change or switch off tiles in `dashboard.toml`

**Type:** Primary
**Starts when:** the user writes `[[tile]]` entries in `dashboard.toml` at the project root and builds again.
**Before it starts:** UF-001 works.
**Requirements:** R-003, R-004, R-007

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | User | Adds an entry with a `title`, such as `metric = "net_revenue"`, `title = "Net revenue, EMEA"`, `where = { region = "EMEA" }` | An extra tile, after the automatic ones in file order | 12 tiles |
| 2 | User | Adds an entry without a `title`, such as `metric = "average_order_value"`, `period = "last_complete_quarter"` | It changes that metric's automatic tile, which keeps its place | Still one tile for that metric |
| 3 | User | Sets `period` (one of four names) or `from` and `to` (quoted dates) | The period is resolved against the as-of date. To-date tiles compare with the same days of the previous period. Fixed dates are compared only when they are exactly one calendar month or quarter (D-9) | Period, "vs" label |
| 4 | User | Sets `enabled = false` | The tile is computed and written into the page hidden. The header counts it out: "10 of 11 tiles shown" | Tile hidden |
| 5 | User | Builds | UF-001 | New page |

```mermaid
flowchart TD
    S([entry in dashboard.toml]) --> W{file all right as a whole?}
    W -->|no| X([UF-003: exit 2])
    W -->|yes| T{has a title?}
    T -->|yes| E[extra tile]
    T -->|no| O[changes the automatic tile of its metric]
    E --> C{entry's own checks pass?}
    O --> C
    C -->|no| B([UF-015: entry ignored, no tile, one line printed])
    C -->|yes| EN{enabled?}
    EN -->|yes| V([tile shown])
    EN -->|no| H([tile in the file, hidden])
```

**Ways it ends**

| End | When | The user sees |
|---|---|---|
| Success | The entry is valid | The tile, changed, added or hidden |
| Ignored (one entry) | The entry has a problem of its own | No tile for it; one line on the terminal; every other tile is there; exit 0 (UF-015) |
| Failed (whole build) | The file is bad as a whole | UF-003 |

## UF-006: Read a tile and the order of tiles

**Type:** Primary
**Starts when:** the user looks at the opened page.
**Requirements:** R-005, R-006, A-2

| # | Who | Does | The system shows | Note |
|---|---|---|---|---|
| 1 | User | Reads a card | Title band: title, info icon, rank. Body: value by unit (currency `728,904.25`, percent `4.9%`, count `4,812`); change badge; "vs March 2026"; "April 2026 (last complete month)". Foot: "As of 2026-05-14" and a Query button | Written at build time |
| 2 | User | Reads the change | A count or currency metric: "▼ 8.6% · worse". A rate: "▲ 0.8 points · worse" (A-2). The word comes from `good_when`; a metric without it shows no word | Never colour alone |
| 3 | User | Reads a tile with nothing to compare | "no comparison" and the reason; no percent | Quarter one of the data; a fixed range that is not one month or quarter |
| 4 | User | Scans the order | Ranked tiles first, by size of percent change either way: "#1 · largest change", "#2", ... Then unranked tiles in the configured order | A rate is ranked by its percent change (D-6) |

A tile is ranked when its state is `ok` and it has a change. Incomplete tiles, tiles with no comparison, tiles with no complete period yet and tiles with a problem are never ranked. A change of exactly zero reads "no change", with no arrow and no word (PA-5).

| End | When | The user sees |
|---|---|---|
| Success | The tile has a value | The value and, when there is one, the change |
| Failed | The tile has a state of its own | UF-007 |

## UF-007: A tile with its own state

**Type:** Error
**Starts when:** building one tile does not give a plain value.
**Requirements:** R-008, A-5, N-4, D-21, D-23, SA-4, PA-2, PA-4, PA-6, PA-7, PA-8

```mermaid
flowchart TD
    S([one tile, entry already accepted]) --> NY{a complete period before the as-of date?}
    NY -->|no| NT([No complete month yet])
    NY -->|yes| RM[run_metric]
    RM -->|refused, no cause| RF([No data for this period])
    RM -->|timeout or database error| FL([The query failed])
    RM -->|any other exception| FL
    RM -->|no row, or a null value| NR([No rows for this period])
    RM -->|value with a warning| IN([Incomplete period, value shown])
    RM -->|value| OK([value, change, maybe a rank])
```

*Caption: each end is one tile's state; the loop then goes on to the next tile. Entries that fail a check before any query never get here (UF-015).*

| State | Status | When | The card shows | Counted as a problem |
|---|---|---|---|---|
| Incomplete period | `incomplete` | The period straddles the orders' last arrival day (quarter to date as of 2026-05-14) | The value, the change, and the metric layer's warning. No rank | No |
| No complete month yet (or quarter) | `not_yet` | The as-of date has no complete month or quarter of data before it (any `last_complete_month` tile as of a day in January 2026) | That note. No number, no rank | No |
| No data for this period | `refused` | `run_metric` refuses a request that passed the entry checks (month to date as of 2026-05-14: no orders after 2026-04-30) | That heading, then the metric layer's sentence. No value | Yes |
| No rows for this period | `no_rows` | The query returns no row, or a null value | That line. No value, and never 0 | Yes |
| The query failed | `failed` | A timeout, a database error, or any other exception in that tile | That line and the kind of error only. The full message goes to the terminal, where the error is caught | Yes |

A to-date tile whose previous days hold no data shows its value and "no comparison". If either of its two queries fails, the tile is `failed` (PA-6).

In every case the other tiles build, the page is written and the command exits 0. It prints "1 tile has a problem" or "N tiles have a problem", counting `refused`, `no_rows` and `failed` only (PA-4).

## UF-008: Configure: switch tiles on the page and keep the change

**Type:** Primary
**Starts when:** the user presses "Configure tiles" on the open page.
**Requirements:** R-007, D-4, D-11, SA-8

| # | Who | Does | The page responds | What changes |
|---|---|---|---|---|
| 1 | User | Presses "Configure tiles" | The panel opens. It lists every tile, hidden ones too, each with a Show switch and its source ("automatic" or "dashboard.toml"). One line says "Hidden tiles are still in this file" | Panel open |
| 2 | User | Switches "Show Net revenue" off | The tile leaves the page at once. The header count drops by one. The ranks of the tiles still shown are renumbered | Open page only |
| 3 | System | Shows the lines to keep it | The panel's paste block now includes `[[tile]]`, `metric = "net_revenue"`, `enabled = false` | Open page only |
| 4 | User | Switches a hidden tile on | The tile appears in its place in the order; count and ranks follow; its `enabled = false` line leaves the paste block | Open page only |
| 5 | User | Copies the paste block into `dashboard.toml` and builds again | UF-005 | The change is kept |

```mermaid
flowchart TD
    S([Configure tiles]) --> P[panel: one switch per tile]
    P --> F{flip a switch}
    F -->|off| H[tile hidden, count and ranks updated]
    F -->|on| V[tile shown, count and ranks updated]
    H --> L[paste lines updated]
    V --> L
    L --> K{paste into dashboard.toml and rebuild?}
    K -->|yes| D([kept: UF-005])
    K -->|no| R([reload: the page is as built])
```

| End | When | The user sees |
|---|---|---|
| Success | Lines pasted and the page rebuilt | The same tiles hidden or shown, by the file |
| Cancelled | The page is reloaded or closed | The page as it was built. It remembers nothing (D-11) |
| Failed | The pasted text is not valid TOML | UF-003 on the next build |

The script only sets text and visibility. The paste lines are prepared at build time for each switch, on and off, and the script joins them (SA-1).

## UF-009: Query pop-up and Copy query

**Type:** Primary
**Starts when:** the user presses "Query" on a tile.
**Requirements:** R-009, D-12, D-14, D-24

| # | Who | Does | The page responds | What changes |
|---|---|---|---|---|
| 1 | User | Presses Query | A dialog opens over the page, titled "<tile title> · as of DATE" | Dialog open |
| 2 | User | Reads | The SQL that ran, its parameters, the curated file's name (`as_of=2026-05-14.duckdb`, never a path); the rows returned (first 20, then "N more"); the tile's request with the dates it resolved to. A to-date tile shows its two queries | Nothing |
| 3 | User | Presses "Copy query" | The SQL with its parameters goes to the clipboard and a line says "Copied" | Clipboard |
| 4 | User | Presses Close, Escape, or clicks outside | The dialog closes and focus returns to that tile's Query button | Dialog closed |

```mermaid
flowchart TD
    S([Query]) --> Q{did a query run for this tile?}
    Q -->|no| N[No query ran, and why. Copy disabled]
    Q -->|yes| D[SQL, parameters, file name, rows, request]
    D --> C{Copy query}
    C -->|browser allows| OK[Copied]
    C -->|browser refuses| FB[query selected: press Ctrl or Cmd+C]
    N --> X([Close, Escape or click outside: focus back on Query])
    OK --> X
    FB --> X
```

| End | When | The user sees |
|---|---|---|
| Success | Copy allowed | "Copied" |
| Success (fallback) | Copy refused by the browser, common for a file opened from disk | The query selected and "Could not copy; the query is selected, press Ctrl or Cmd+C" |
| Nothing to copy | The tile's request was refused, the query failed, or there is no complete period yet | "No query ran" with the reason; the copy button is disabled |
| Cancelled | Close, Escape, click outside | Focus on the tile's Query button |

## UF-010: Info icon: the metric's definition

**Type:** Alternative · **Starts when:** the user points at, focuses or taps the info icon beside a tile's title. · **Requirements:** A-3

| # | Who | Does | The page responds |
|---|---|---|---|
| 1 | User | Points at the icon, tabs to it, or taps it | One line appears just above that tile's card, lined up with its left edge: the metric's description from `metrics.toml`, such as "Gross revenue of completed orders minus their refunds, by order date" |
| 2 | User | Moves away, tabs on, presses Escape, or scrolls | The line goes |

```mermaid
flowchart TD
    S([point, focus or tap the icon]) --> T[one line above the card]
    T --> H{move away, Escape or scroll}
    H --> X([hidden])
```

| End | When | The user sees |
|---|---|---|
| Success | The tile's metric is known | The description, covering nothing inside any card |

There is one tooltip element. The script copies the description into it with `textContent`.

## UF-011: Keyboard only, offline, narrow screen

**Type:** Alternative · **Requirements:** R-011, N-1

- **Keyboard.** Tab reaches the Configure button, every switch, every info icon and every Query button, each with a visible focus ring. Enter or Space works each one. Inside a dialog, Tab stays in the dialog; Escape closes it and focus returns.
- **Offline.** With the network off, the page looks and works the same. It loads nothing: no font, script, image or link. The browser console shows no blocked request and no policy violation.
- **Narrow screen.** Cards stack in one column. Better and worse are words with an arrow, readable without colour.

| End | When | The user sees |
|---|---|---|
| Success | Any of the three | The same content and controls |
| Failed | A control cannot be reached or seen | A defect, found at verify (manual cases) |

## UF-012: Run it as `python -m harness dashboard`

**Type:** Alternative · **Requirements:** DA-1, D-25

The first version's command builds the same page, because both versions share `main`. The header's "built by" line and every error line carry the name of the version that ran. The documented form is `python -m pydantic_agent dashboard`.

## UF-013: A title, value or description holds markup (abuse)

**Type:** Abuse · **Requirements:** SC-001, F-1, F-2, F-3 (SA-1 to SA-3)

A `dashboard.toml` title such as `<script>alert(1)</script>` or `"><img src=x onerror=alert(1)>`, a metric description holding `<b>`, or a data value holding markup, is shown as that text. Nothing runs and no element is added: every value is escaped where it is placed; attributes are double-quoted; the script writes with `textContent` only; the policy allows only the page's own style and script blocks.

| End | When | The user sees |
|---|---|---|
| Success | Always | The hostile text as plain text in a title, a tooltip, a pop-up's rows or a tile's note. Hostile text in an ignored entry never reaches the page; its terminal line shows it quoted, with no raw control character |

## UF-014: A `where` value holds a quote or SQL (abuse)

**Type:** Abuse · **Requirements:** SC-003, F-4 (SA-4)

An entry with `where = { region = "x' OR '1'='1" }` or `where = { "region; DROP" = "x" }` never reaches SQL as text. `check_request` refuses an unknown slice name; `value_problem` finds that the slice holds no such value. The entry is ignored: no tile, no query, one terminal line holding the metric layer's sentence with the value quoted. The other tiles build; exit 0.

## UF-015: An invalid entry in `dashboard.toml` is ignored and reported

**Type:** Error · **Starts when:** the file is all right as a whole, but one `[[tile]]` entry fails a check before any query runs. · **Requirements:** R-003, R-008, A-4, PA-1

What makes an entry invalid: an unknown key; a wrong type; a missing or unknown metric; an unknown slice or a value its slice does not hold; a bad period (an unknown name, `period` with `from`, `from` without `to`, dates the metric layer refuses); a bad title (empty, over 80 characters, not printable); a second untitled entry for one metric.

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | System | Reads the entries | The entry's own checks, then `check_request`, then `value_problem`. The first problem ends that entry | No tile for it |
| 2 | System | Goes on | Every well-formed entry becomes a tile. An invalid untitled entry leaves its metric's automatic tile as it was | Page as without that entry |
| 3 | System | Prints | One stderr line per ignored entry: its position in the file (entry 1 is the first `[[tile]]`) and the reason, with any echoed value quoted and cut by `metric_data.show` | Exit 0 |
| 4 | User | Opens Configure | The panel says "1 entry in dashboard.toml was ignored" or "N entries in dashboard.toml were ignored", and that the paste lines leave them out | Nothing |

```mermaid
flowchart TD
    S([one entry]) --> A{entry's own checks pass?}
    A -->|no| I([ignored: line printed, counted on the page])
    A -->|yes| B{check_request finds a problem?}
    B -->|yes| I
    B -->|no| C{value_problem finds a problem?}
    C -->|yes| I
    C -->|no| T([a tile: UF-006 or UF-007])
```

*Caption: the fixed order of checks (SA-4). `value_problem` is never called for an entry refused before it.*

| End | When | The user sees |
|---|---|---|
| Ignored | Any check fails | No tile; a terminal line; the count in the Configure panel; exit 0. Ignored entries are not tiles and not problems |
| Success | Every check passes | A tile |
| Failed (whole build) | The file is bad as a whole | UF-003 |

---

## Check against the designs

Designs exist: prototype v4 (signed off) and the monitor's prototype v9 for the info icon. The flows match the prototype's cards, Configure panel and Query pop-up. Differences:

| Gap | Kind | Flow | Design | What differs | Effect |
|---|---|---|---|---|---|
| G-001 | Not designed | UF-007, UF-015 | none | "The query failed" (SA-4), "No rows for this period" (D-21), "No complete month yet" (PA-2), the "no change" badge (PA-5) and the ignored-entries line (PA-1) have no prototype screen | Built in the style of the other error notes; seen at verify |
| G-002 | Wording | UF-007 | v4 "No data yet" | The heading is "No data for this period" (PA-8) | Settled by the user |
| G-006 | Removed | UF-015 | v4 tile "Units sold, online" reading "Tile could not be built" | An invalid entry is now ignored, not shown as a tile (PA-1) | No such card on the page |
| G-003 | Not built | none | v4 controls: as-of radio, layout A/B, order select, "Prototype state" | Prototype aids, or deferred in the spec | None on the page |
| G-004 | Moved | UF-008 | v4 shows the kept lines under "Prototype state" | The page shows them in the Configure panel, with the line about hidden tiles (SA-8) | Seen at verify |
| G-005 | Other prototype | UF-010, UF-006 | Monitor v9 | The info icon, its tooltip and the "points" badge are not in v4 | Built from v9 and A-2; seen at verify |

## Requirements covered

| Requirement | Flows | Coverage |
|---|---|---|
| R-001 | UF-001, UF-002, UF-012 | Full |
| R-002 | UF-001 | Full |
| R-003, A-4 | UF-005, UF-003, UF-015 | Full |
| R-004 | UF-005 | Full |
| R-005, A-2, A-6 | UF-006 | Full |
| R-006 | UF-006 | Full |
| R-007 | UF-005, UF-008 | Full |
| R-008, A-5 | UF-007, UF-015 | Full |
| R-009 | UF-009 | Full |
| R-010 | UF-001 | Full |
| R-011 | UF-011, UF-008, UF-009, UF-010 | Full |
| R-012 | UF-001, UF-006 | Full (proved by tests, not seen by the user) |
| R-013 | none (build-time) | Test plan: TC-086, the whole suite |
| A-3 | UF-010 | Full |
| N-4 | UF-007 | Full |

## Security hand-off flows

| Review's flow | Here |
|---|---|
| (1) A title holding markup is shown as text | UF-013 |
| (2) A `where` value holding a quote or SQL: now ignored and reported (PA-1), others build | UF-014, UF-015 |
| (3) A query that fails or times out: "The query failed", others build, exit 0, detail on the terminal | UF-007 |
| (4) `dashboards` is a link: exit 1, nothing written | UF-004 |
| (5) `dashboard.toml` not UTF-8, too large or over 50 tiles: exit 2, one line, no page | UF-003 |

LLM Top 10: not applicable. The feature calls no model and builds no prompt (security review, "AI / LLM Risk Assessment").

## Requirements without a flow

None. R-013 has no user step and is covered by the test plan.
