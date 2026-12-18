# Feature spec: dashboard-tile

> Status: approved by the user on 2026-12-17 ("Approve"). Amended on 2026-12-18 by the approved monitor spec: see "Amendments" below. Work type: new feature (the user, 2026-12-17). AI-driven: **no**.
> Request: "Start with the spec for Dashboard tile, monitor and chart output". The user split it into three specs, tile first; chart output and the monitor follow as their own features.
> Inputs: the signed-off prototype `prototype/v4/index.html` (approved 2026-12-17: "This looks good. Approved"), `prototype/feedback.md` (F-1 to F-5), and the approved `docs/warehouse-and-metrics-design.md` (a tile is "a stored metric request").

## TL;DR

- **Problem.** The only way to see a business number today is to ask the agent one question at a time, which needs a model. Nothing shows the main metrics together, or which one moved most.
- **Who.** The user, as the analyst or manager of `docs/agent-brief.md`, looking at the business as of a date.
- **MVP.** `harness dashboard [--as-of DATE]` writes one self-contained HTML page. Every metric in `metrics.toml` gets a tile; an optional `dashboard.toml` adds tiles and changes or switches off automatic ones. A tile shows its value, its change against the previous period, its period and its as-of date. Tiles with the largest change come first. A "Query" button opens a pop-up with the SQL that ran, a copy button and the rows returned. No model is involved.
- **Later.** Charts and the monitor (the next two features), a server that saves switches, sliced tiles, the agent saving a tile.
- **Before design.** Nothing blocks design. Six points are passed to design in §12, and one assumption (A-1) is the orchestrator's, not the user's.

| | |
|:--|:--|
| **Author** | orchestrator (BoB), for the user |
| **Date** | 2026-12-17 |
| **Status** | Approved |
| **Work Type** | New Feature |
| **Issue** | N/A |
| **Feature Flag(s)** | N/A |
| **AI-Driven** | No |
| **AI Surface** | N/A |
| **Security Callouts** | 3 in all: 3 general, 0 AI. See §11. |

---

## 1. Problem statement

The metric layer answers a metric request without a model (`harness/metric_query.py:41`), but only the agent uses it. To see net revenue, refund rate and completed orders for last month, the user asks three questions, pays for three model runs and gets three separate answers. The approved design names a dashboard tile as one of three users of the metric request; it is not built. The user's stated aim (2026-12-09) is "an executive dashboard that refreshes as metrics change": the same page built as of a later date should show how late refunds changed last month.

### The MVP journey

```mermaid
flowchart LR
    A["harness dashboard --as-of DATE"] --> B{Curated file for that date?}
    B -- no --> X["Exit 1: run init-lake --as-of DATE. No page written"]
    B -- yes --> C[Tiles: one per metric, plus dashboard.toml]
    C --> D[Each tile: metric request through the metric layer]
    D -- value --> E[Card: value, change, period, as-of]
    D -- refused or failed --> F[Card with its own error; other tiles still build]
    E --> G[Page: ranked by size of change]
    F --> G
    G --> H["Query button: pop-up with SQL, Copy query, rows, request"]
```

*Caption: the main path, the missing-file stop, and the one-bad-tile path. Screens: prototype v4.*

## 2. Business justification

### Verdict: Adequate (15/25)

| Question | Evidence | Score |
|---|---|---|
| **Is the problem real?** | The user's own aim, stated on 2026-12-09 and repeated by choosing this feature from the backlog. No moment of being blocked was given. | 3/5 |
| **Why now?** | The metric layer and the as-of lake are merged; the tile is the next unbuilt part of the approved design. Hosted model runs are blocked on quota, and this needs no model. | 3/5 |
| **How many, how often?** | One user, on a learning project. | 2/5 |
| **What else was tried?** | Asking the agent per number: one number at a time, paid or slow, no overview and no ordering by what moved. | 3/5 |
| **How will we know it worked?** | Every tile equals what `query_metric` returns for the same request and date at two as-of dates, by offline tests; the user names the biggest mover from the page in under a minute. | 4/5 |
| **Total** | | **15/25** |

Claims challenged in the interview:

| Claim | Challenge | Outcome |
|---|---|---|
| "The tile with the highest deviation gets the highest priority" | In prototype v2 the top tile was -31.5% only because May's data had not arrived. | The user chose to rank only complete periods (R-006). |
| "Dynamically configured instead of everything from dashboard.toml" | A static page cannot write a file. | Automatic tiles from `metrics.toml` plus switches on the page (R-002, R-007). Where a switch is kept was asked once and not answered; see A-1. |

## 3. Target users

| Who | Role | What they need | How often |
|---|---|---|---|
| The user | Analyst or manager of the sample retail business | The main metrics on one page as of a date, biggest change first, with the query behind any number | Each time the lake is rebuilt as of a new date |

## 4. Requirements

### P0: needed for the MVP

| ID | Requirement | Acceptance criteria |
|---|---|---|
| R-001 | **Command.** `python -m harness dashboard [--as-of DATE]` writes one HTML file for that date and prints its path. Without `--as-of` it uses the newest curated file, as `ask` does. | **Given** a curated file as of 2026-05-14, **when** the command runs with that date, **then** it exits 0, one HTML file exists for that date and its path is printed. **Given** no curated file for the date, **then** exit 1 with the message naming `init-lake --as-of DATE`, and no page is written. |
| R-002 | **Automatic tiles.** Every metric in `metrics.toml` gets a tile with no entry anywhere: period "last complete month", compared with the month before. | **Given** the 11 metrics and no `dashboard.toml`, **then** the page holds 11 tiles. **Given** a twelfth metric is added to `metrics.toml`, **then** the next build holds 12. |
| R-003 | **dashboard.toml (optional).** A list of `[[tile]]` entries with `metric`, and optionally `title`, `where`, `period` (or `from` and `to`), `enabled`. An entry without a `title` changes the automatic tile of its metric; an entry with a `title` is an extra tile. `where` uses the metric request's rules. | **Given** an entry `metric = "net_revenue"`, `title = "Net revenue, EMEA"`, `where = { region = "EMEA" }`, **then** the page holds that tile beside the automatic net revenue tile. **Given** a file that is not valid TOML, **then** exit 2 naming the file and the line; no page is written. (Exit code changed from 1 in design, the user, 2026-12-18.) |
| R-004 | **Periods relative to the as-of date.** `last_complete_month`, `last_complete_quarter`, `month_to_date`, `quarter_to_date`, or fixed `from` and `to`. A month is complete when its last day is on or before the as-of date (`harness/curated.py:109`). | **Given** as of 2026-05-14, **then** `last_complete_month` is 2026-04-01 to 2026-04-30 and `month_to_date` is 2026-05-01 to 2026-05-14. **Given** as of 2026-04-30, **then** `last_complete_month` is April 2026. |
| R-005 | **Tile content** (prototype v4, any card). Title; value formatted by the metric's `unit` (currency: two decimals, thousands separators, no symbol; percent: one decimal and "%"; count: whole number); percent change against the previous period with an arrow and the word "better" or "worse" from `good_when`; "vs" the previous period by name; the period and its kind; "As of DATE". A to-date tile compares with the same days of the previous period. | **Given** refund rate rose 0.8 points and `good_when = "down"`, **then** the tile reads "▲ 0.8 points · worse" (example corrected to points on 2026-12-18, amendment A-2). **Given** a period with no previous period in the data, **then** the tile reads "no comparison" with the reason and shows no percent. |
| R-006 | **Largest change first.** Tiles whose period is complete and that have a change are ordered by the size of the percent change, either direction, largest first, and show their rank ("#1 · largest change", "#2", ...). Equal sizes keep the configured order. Tiles that are incomplete, have no comparison, have no data or failed are not ranked and follow in the configured order (automatic tiles in `metrics.toml` order, then `dashboard.toml` order). | **Given** changes of -8.6%, +14.7% and +2.9%, **then** the order is +14.7%, -8.6%, +2.9%. **Given** an incomplete tile at -31.5%, **then** it carries no rank and sits after every ranked tile. |
| R-007 | **Enable and disable.** `enabled = false` in an entry leaves that tile off the page. The header counts "N of M tiles shown". A "Configure tiles" panel lists every tile with a Show switch and its source (automatic or `dashboard.toml`); flipping a switch shows or hides the tile on the open page and the panel shows the lines to put in `dashboard.toml` to keep it (A-1). | **Given** `metric = "gross_revenue"`, `enabled = false`, **then** the page shows no gross revenue tile and counts 10 of 11. **Given** the user switches Net revenue off in the panel, **then** the tile leaves the page and the lines shown include `metric = "net_revenue"` with `enabled = false`. |
| R-008 | **A tile's own states** (prototype v4: "Active customers, quarter to date", "Completed orders, month to date", "Units sold, online"). Incomplete period: value shown, with the metric layer's warning. No data yet: the metric layer's refusal, no value. Could not be built (unknown metric, slice or value; bad period): the reason and "Fix its entry in dashboard.toml". In every case the other tiles build, the page is written and the command exits 0, printing how many tiles have a problem. | **Given** one entry with `metric = "unit_sold"`, **then** its card shows the reason, every other tile shows its value, and the command prints "1 tile has a problem". |
| R-009 | **Query pop-up** (prototype v4, "Query" on any tile). The button opens a dialog titled with the tile and as-of date, holding: the SQL that ran, its parameters and the curated file's name; a "Copy query" button that copies the SQL with its parameters and says "Copied"; the rows returned; the tile's request with the dates it resolved to. A tile with no query says no query ran and why, with the copy button disabled. Close button, Escape or a click outside closes it and focus returns to the tile's button. | **Given** the net revenue tile, **when** Query is pressed, **then** the dialog shows SQL equal to what the metric layer ran for that tile, and its rows hold the value on the tile. **Given** the copy is refused by the browser, **then** the query is selected and a line says to press Ctrl or Cmd+C. |
| R-010 | **Page header.** The as-of date, the last arrival day, the tiles-shown count and the command that built the page. | **Given** a build as of 2026-05-14 on data that last arrived 2026-04-30, **then** the header names both dates. |
| R-011 | **One file, your design, usable by keyboard.** The page is a single HTML file in the Personal UI sage design (number cards with sage title bands; prototype layout A only). It loads nothing from outside itself. Every control is reachable by keyboard with a visible focus; better and worse are never shown by colour alone; cards stack on a narrow screen. | **Given** the page opened from disk with the network off, **then** it looks and works the same. **Given** only a keyboard, **then** every switch, Query button and the dialog can be used. |
| R-012 | **Same numbers as the agent.** A tile's value and change equal what the metric layer returns for the same request and as-of date. | **Given** builds as of 2026-04-30 and 2026-05-14, **then** every tile value equals `run_metric`'s for its request, in offline tests. |
| R-013 | **Proof and README.** Offline tests cover R-001 to R-012 with no model, key or network. The README gains a "Dashboard" section. | `pytest` is green with no key set; the README names the command and `dashboard.toml`. |

P1 and P2: none. Everything else is under Deferred.

## 5. Scope

### In scope

- The `dashboard` command, automatic tiles, the optional `dashboard.toml`, relative periods, the static page with ranking, the Configure panel and the query pop-up.

### Out of scope

- **Chart output** and **the monitor**: the next two features, each with its own spec.
- Any change to the agent, its prompt, tools, answer checks or evals.

### Deferred

- A local server (`--serve`) or browser memory that keeps a switch without editing the file.
- The compact-rows layout (prototype layout B) and a layout switch.
- Tiles sliced into a breakdown (`slice_by`), and `share_of_total` on a tile.
- The agent saving a tile as its answer.
- Showing what changed between two as-of builds on one page.
- Scheduled or automatic rebuilds; a dark theme.

### Must not

Confirmed by the user on 2026-12-17 (all four).

| ID | The feature must not... | Checked by |
|---|---|---|
| N-1 | call a model, need an API key or make a network request while building; nor may the page load anything from the web (fonts, scripts, images). | A test builds the page with no key set and sockets blocked; a test finds no `http://`, `https://` or `//` reference to load in the page. |
| N-2 | get a tile's number any way but the metric request path (`run_metric`), or write SQL of its own. The query in the pop-up is the one that ran. | Review of the diff (no SQL text in the new modules); a test compares the pop-up's SQL with the metric layer's for the same request. |
| N-3 | change the system prompt, the tools, the answer checks, the golden questions or either agent version, or write to the lake. | The diff touches none of `harness/loop.py`, `tools.py`, `answer_gate.py`, `answer_figures.py`, `evals.py`, `evals/golden.toml`, `pydantic_agent/`; the curated file is opened read-only. |
| N-4 | let one bad tile hide the rest or stop the page from being written. | The R-008 test: one bad entry, every other tile present, exit 0. |

## 6. Success metrics

| Metric | Target | By when | Measured how |
|---|---|---|---|
| Tile values equal the metric layer's | Every tile, at as of 2026-04-30 and 2026-05-14 | At verify | Offline tests (R-012) |
| The user can name the biggest mover from the page | Under 1 minute | At verify | The user opens the built page and says which tile and why |

## 7. Impact analysis

### 7a. What changes for existing users

| # | Today | After | Intended? | Existing users and data |
|---|---|---|:-:|---|
| 1 | The command line has `init-data`, `init-lake`, `ask`, `eval`, `compare` (`harness/__main__.py:23-47`, `:134-160`). | A sixth command, `dashboard`. The others are unchanged. | Yes | N/A |
| 2 | The README has no dashboard section. | One new section. | Yes | N/A |
| 3 | The repo ignores `data/` and `runs/` (`.gitignore`). | A folder of built pages appears. Whether it is ignored is O-4. | Yes | N/A |

Nothing else that works today changes.

### 7b. Who can do what

No permission changes; the tool has one local user.

### 7c. APIs and data other code relies on

| Endpoint, event or table | Change | Backward compatible? | Who uses it |
|---|---|:-:|---|
| `dashboard.toml` (project root) | New, optional | Yes | The dashboard command only |
| `metrics.toml` | Read only; no field added | Yes | Agent, evals, dashboard |
| Metric request (`harness/metric_query.py:21`) | Reused as it is where it fits; see O-1 | Yes | Agent, evals, dashboard |

### 7d. Rules and workflows already in the product

| Rule or workflow | Today | Change | Action needed |
|---|---|---|---|
| A request past the last arrival day is refused; one that straddles it is warned (`harness/metric_data.py:41`) | Applies to the agent | None: the same texts appear on tiles (R-008) | None |
| `compare` needs `every` (`harness/metric_query.py:232`) | Applies to the agent | None for month and quarter tiles; a to-date comparison does not fit it (O-1) | Design decides |
| Query timeout and row cap (`harness.toml` `[limits]`) | Apply to every query | Apply to tile queries too | None |

### 7e. Feature flags

None.

## 8. Dependencies

| Dependency | Kind | Owner | Risk |
|---|---|---|---|
| The metric layer (`harness/metric_query.py`, `metric_data.py`, `metrics.py`) and the curated file (`harness/lake.py:62`) | Technical | This repo | Low |
| Personal UI sage tokens (`~/.claude/design/personal-ui/tokens.css`), copied into the page | Technical | The user | Low |
| No new package | | | |

## 9. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A percent change on a small base outranks a large absolute move | Medium | Low | The tile shows the value beside the percent; ranking by another measure is a later change. |
| To-date comparisons need more than the metric request's `compare` offers | High | Medium | O-1: design picks two requests per tile or leaves to-date comparison out, and asks the user if it drops what the prototype shows. |
| The page is shared and shows SQL and file names | Low | Low | SC-002: only the curated file's name, never an absolute path. |
| Text from `dashboard.toml` or the data lands in the page as markup | Low | Medium | SC-001: every value is escaped; a test feeds a title with markup. |
| Copy fails on a page opened from disk | Medium | Low | R-009's fallback selects the query; not yet seen working on a real click (O-6). |

## 10. AI-driven feature profile

### Verdict: No

No model, agent, retrieval or AI-generated content in this feature.

## 11. Security challenge and callouts

> This doesn't block anything. The verdict belongs to `bob-security`.

### 11a. General

| Area | Status | Note |
|---|---|---|
| Sensitive data | Callout | SC-002 |
| New ways in for an attacker | Callout | SC-001, SC-003 |
| Sign-in and permissions | N/A | One local user, no accounts |
| Outside services and packages | No Concern | No new package; N-1 forbids network use |
| Regulated data or compliance | N/A | Generated sample data |
| Abuse and operations | No Concern | Local command; tile queries run under the existing timeout and row cap |

### 11c. Callouts

| # | Area | Severity hint | Concern | Why it matters | Suggested direction | For `security`? |
|---|---|---|---|---|---|:-:|
| SC-001 | New ways in | Medium | Titles and values from `dashboard.toml`, slice values from the data and error texts are written into HTML and into an inline script. | A title or data value holding markup would run as script when the page is opened or shared. | Escape every value for its context; keep data out of executable script; add a content security policy that allows no outside source. | Yes |
| SC-002 | Sensitive data | Low | The page shows SQL, parameters and where the data came from. | A shared page could reveal local paths or more of the schema than intended. | Show the curated file's name only; no absolute path, no environment detail. | Yes |
| SC-003 | New ways in | Low | `dashboard.toml` is a new input that reaches the metric layer (`where` values, dates). | A crafted value must not reach SQL as text. | Send every tile through `check_request` and `run_metric` unchanged (N-2), so values stay bound parameters; cap the number of tiles. | Yes |

## 12. Open questions

### Must be answered before design

None.

### For design to settle (ask the user where it changes what the prototype shows)

- [ ] **O-1** To-date comparison. `compare: "previous"` compares calendar periods given by `every` (`harness/metric_query.py:226-233`); "1 to 14 May against 1 to 14 April" is not one of them. Two requests per tile, or no comparison on to-date tiles?
- [ ] **O-2** Switched-off tiles on the open page. The prototype shows a tile the moment its switch is flipped on. Does the build compute tiles that are off so the page can show them, or does switching one on wait for the next build?
- [ ] **O-3** The command loads a model profile and its key today (`harness/config.py:59-76`); `dashboard` must run without either (N-1), as `compare` does.
- [ ] **O-4** Where pages are written (proposed `dashboards/as_of=DATE.html`) and whether the folder is ignored by git.
- [ ] **O-5** How many returned rows the pop-up shows; every MVP tile returns one.
- [ ] **O-6** "Copy query" was not seen succeeding on a real click in the prototype; confirm at verify.

### Assumption the user has not confirmed

- **A-1** A switch flipped on the page is kept by pasting the lines the panel shows into `dashboard.toml`. This is the orchestrator's recommendation; the user was asked once and did not answer. A local server or browser memory is under Deferred.

## Amendments (2026-12-18)

Approved by the user with the monitor spec ("Approve", 2026-12-18; `.sdlc/monitor/feature-spec.md` §7a). The requirement rows above keep their original wording; where an amendment differs, the amendment holds.

| # | Changes | Before | After | Built with |
|---|---|---|---|---|
| A-1 | R-006, order | Complete tiles are ordered by the size of their own change. | Tiles whose metric has a row in "What moved" come first, by their largest row, marked "moved"; R-006 orders the rest. With no monitor rows, R-006 applies to all tiles as written. | monitor (R-009) |
| A-2 | R-005, change badge | Every tile's change is a percent. | A metric measured in percent shows its change in points ("▲ 0.8 points · worse"). How percent and point changes are ranked against each other is monitor O-1. | monitor (R-011), or dashboard-tile if its design takes it first |
| A-3 | New: definition | A tile has no definition. | An info icon beside the tile's title; pointing at it, focusing it or tapping it shows the metric's description from `metrics.toml` as one line above the card (monitor prototype v9). | monitor (R-012), or dashboard-tile if its design takes it first |

A-2 and A-3 are tile behaviour. Design of dashboard-tile may build them at once to avoid reworking the tile later; that choice is the user's.

## Amendments approved with the plan (2026-12-18)

| # | Changes | Before | After |
|---|---|---|---|
| A-4 | R-003, R-008 | A bad entry in `dashboard.toml` shows a tile "Tile could not be built ... Fix its entry in dashboard.toml". | An invalid entry is ignored: it gets no tile. The command prints one line per ignored entry with its position and the reason, and the page says how many entries were ignored. Only well-formed entries become tiles. The user: "Ignore such entries while reading dashboard.toml. Only well formed entries must be considered." |
| A-5 | R-008 | Three tile states besides a clean number. | The states are: incomplete period, no data for this period, no rows, the query failed, and no complete month yet. The printed problem count covers no data, no rows and failed. |
| A-6 | R-005 | A change of zero was not defined. | It shows "no change" with no arrow. |

Details are in `technical-design.md`, amendments PA-1 to PA-8.

## Definition of done (feature lines, approved with the spec on 2026-12-17)

The phase lines of `.sdlc/definition-of-done.yaml` apply as they are. Proposed feature lines:

- `harness dashboard --as-of DATE` writes one self-contained page with a tile for every metric, without a model, key or network.
- Every tile's value equals the metric layer's for the same request and date, and the pop-up shows the query that ran.
- Complete tiles are ordered by size of change; one bad tile never hides the rest.

## Terms

| Term | Meaning | Note |
|---|---|---|
| Tile | One stored metric request shown as a card | New; from the approved design |
| Automatic tile | A tile that exists because its metric is in `metrics.toml` | New |
| Change | The percent difference from the previous period (`percent_change` in the metric layer) | The user's "deviation"; the product's word is kept |
| As of, curated file, metric request, slice, arrival day | As in the README and the metric layer | Unchanged |

## Completeness scorecard

| Section | Score | Note |
|---|---|---|
| Problem and context | 8/10 | From the user's stated aim; no blocked moment |
| Business justification | 7/10 | Adequate; a learning project with one user |
| Users | 7/10 | One persona |
| Requirements | 9/10 | 13 P0, each with a criterion and a prototype screen where one exists |
| Scope | 9/10 | In, out, deferred and four confirmed must-not rules |
| Success metrics | 8/10 | Two, one of them a reading by the user |
| Impact analysis | 9/10 | Additive; three small changes cited |
| Dependencies | 9/10 | No new package |
| Risks | 8/10 | O-1 is the one that can change the journey |
| AI profile | 10/10 | Explicit No |
| Security callouts | 10/10 | Every area marked; three callouts |
| **Overall** | **94/110** | |
