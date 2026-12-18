# Feature spec: chart-output

> Status: approved by the user on 2026-12-17 ("Yes"). Work type: new feature (the user, 2026-12-17). AI-driven: **no**.
> Request: "Start with the spec for Dashboard tile, monitor and chart output". Second of three specs; it builds on `dashboard-tile` (spec approved 2026-12-17, not yet built).
> Inputs: the signed-off prototype `prototype/v2/index.html` ("Sign off v2", 2026-12-17), `prototype/feedback.md`, and `.sdlc/dashboard-tile/feature-spec.md`.

## TL;DR

- **Problem.** A dashboard tile shows one month against the month before. It cannot show whether a metric has been rising or falling over several months.
- **Who.** The user, reading the dashboard as of a date.
- **MVP.** Every tile gets a small line of its metric by complete month (up to the last 12). A "Trend" button opens a pop-up with the full chart, labelled axes and a table of every point. The month still open is not drawn. A trend that fails leaves the tile's number in place.
- **Later.** A chart in the agent's answer, other grains (week, day), bars by slice, share of total.
- **Before design.** Nothing blocks design. Five points are passed to design in §12. This feature is built after `dashboard-tile`.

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
| **Security Callouts** | 2 in all: 2 general, 0 AI. See §11. |

---

## 1. Problem statement

The approved dashboard answers "what is the number and how did it change from last month". It does not answer "is this a one-month blip or a trend". The metric layer can already return a metric by month (`every: "month"`, `harness/metric_query.py:23`), but nothing draws it. The approved data design lists charts as a later user of the metric request.

### The MVP journey

```mermaid
flowchart LR
    A[Dashboard build, per tile with a number] --> B[Metric by complete month, same filter, up to 12 months]
    B -- two or more months --> C[Small line in the tile, with its caption]
    B -- fewer than two --> D[Note: not enough complete months]
    B -- request fails --> E[Note: trend could not be drawn; number and rank unchanged]
    C --> F["Trend button: pop-up with full chart, axis values, table of points"]
```

*Caption: the main path and the two ways a tile ends up without a line. Screens: prototype v2.*

## 2. Business justification

### Verdict: Adequate (14/25)

| Question | Evidence | Score |
|---|---|---|
| **Is the problem real?** | The user's aim of 2026-12-09 names a chart as one of three answers to an analyst's question. No blocked moment. | 3/5 |
| **Why now?** | It is cheap once the tile exists: the same page, the same metric request. | 3/5 |
| **How many, how often?** | One user, on a learning project. | 2/5 |
| **What else was tried?** | Building the dashboard as of several dates and comparing by eye. | 3/5 |
| **How will we know it worked?** | Every point equals the metric layer's value, by offline tests (the user's choice). | 3/5 |
| **Total** | | **14/25** |

Claims challenged in the interview:

| Claim | Challenge | Outcome |
|---|---|---|
| The newest data should be on the line | In prototype v1, as of 2026-04-16, April showed about half of March on every summed metric: a dive that is not a drop. | The user chose to leave the open month off the line (R-001). |
| By week gives a better line than four monthly points | The user compared both in prototype v1. | By month (R-001); by week is Deferred. |
| A fitted scale is honest enough | On the small line a 1% move looks like a swing. | The user kept the fitted scale; the pop-up prints the axis values and says the scale does not start at zero (R-003). |

## 3. Target users

| Who | Role | What they need | How often |
|---|---|---|---|
| The user | Analyst or manager of the sample retail business | To see each metric's direction over recent months, and the exact monthly values on request | Each time the dashboard is built |

## 4. Requirements

### P0: needed for the MVP

| ID | Requirement | Acceptance criteria |
|---|---|---|
| R-001 | **A line on every tile that has a number** (prototype v2, any tile). The line shows the tile's metric, with the tile's own `where` filter, by complete month: up to the last 12 complete months ending at the last complete month as of the date, whatever period the tile's headline uses. The month the as-of date falls in is not drawn. A caption names the range and, when a month is open, says it is not drawn. | **Given** as of 2026-04-16, **then** the net revenue line has three points, January to March, and the caption reads "By month, Jan to Mar 2026 · April 2026 is still open and is not drawn". **Given** as of 2026-04-30, **then** four points to April and no open-month text. **Given** 14 complete months of data, **then** 12 points. |
| R-002 | **The small line's look** (prototype v2). A thin line with the latest point marked; no axes; the vertical scale fits the data. The chart has a text name giving the metric, the number of points and the latest value. | **Given** a tile's line, **then** a screen reader hears, for example, "Net revenue by month, 3 points, latest 806,774.50". |
| R-003 | **Trend pop-up** (prototype v2, "Trend" on a tile). The button opens a dialog titled "<tile> by month · as of DATE" with: the full chart with value labels on the vertical axis and month labels below; a line saying the scale fits the data and does not start at zero; a table of every point (month, value, formatted by the metric's unit). It closes like the Query pop-up (Close, Escape, click outside; focus returns to the button). | **Given** the net revenue tile as of 2026-04-16, **when** Trend is pressed, **then** the table has three rows whose values are the points on the chart. |
| R-004 | **Reading a point.** On both charts, pointing at the line shows the month and its value. With the keyboard, a focused chart shows its latest point and the left and right arrow keys move along the months. | **Given** the pointer over the middle of a three-point line, **then** a label reads "Feb 2026: <value>". **Given** a focused chart and the left arrow, **then** the label moves one month back. |
| R-005 | **Too little history.** With fewer than two complete months there is no line and no Trend button; a note says there are not enough complete months for a trend. | **Given** as of 2026-02-10 (one complete month), **then** every tile shows the note and its number. |
| R-006 | **A failed trend never hides the tile** (prototype v2, "Active customers"). When a tile's trend cannot be built, the tile keeps its number, change and rank, shows "Trend could not be drawn" with the reason where the line would be, and has no Trend button. Other tiles are unaffected; the page is written and the command exits 0, printing how many trends failed. | **Given** one tile's trend request fails, **then** that tile shows the note and its number, every other tile shows its line, and the command prints "1 trend could not be drawn". |
| R-007 | **No number, no line.** A tile with no number (refused, no data, bad entry) shows no line, no trend note and no Trend button. | **Given** the tile with `metric = "unit_sold"`, **then** it shows only its own error. |
| R-008 | **The headline is unchanged.** Adding lines changes no tile's value, change, rank or order. | The dashboard-tile tests pass without edits to their expected values. |
| R-009 | **Same numbers as the metric layer.** Each point equals what the metric layer returns for that metric, filter, month and as-of date. | **Given** builds as of 2026-04-30 and 2026-05-14, **then** every point of every line equals `run_metric`'s value for its month, in offline tests; April's net revenue point differs between the two builds as the metric layer's does. |
| R-010 | **Proof and README.** Offline tests cover R-001 to R-009 with no model, key or network; the README's dashboard section describes the line and the Trend pop-up. | `pytest` is green with no key set. |

P1 and P2: none.

## 5. Scope

### In scope

- The small line on each tile, the Trend pop-up, and the metric requests that feed them, inside the page `harness dashboard` writes.

### Out of scope

- **The monitor**: the third feature.
- Any change to the agent, its prompt, tools, answer checks or evals.

### Deferred

- **A chart in the agent's answer** (the user: "Both, dashboard first"). It changes the prompt, tools and evals, so it is its own AI-driven feature.
- Lines by week or day; a per-tile choice of grain.
- Bars by slice and share of total (they need sliced tiles, deferred in `dashboard-tile`).
- Drawing the open month; a scale that starts at zero; a comparison line (for example last year).
- Saving a chart as an image; a dark theme.

### Must not

The user was offered four rules on 2026-12-17 and kept one. The dashboard page's own rules still bind this feature, because the charts are part of that page.

| ID | The feature must not... | Checked by |
|---|---|---|
| N-1 | let a trend that fails hide a tile or its number, or stop the page from being written. | The R-006 test. |
| N-2 (from dashboard-tile N-1) | call a model, need a key or use the network while building; nor may the page load anything from the web. | The dashboard-tile tests, run on the page with charts. |
| N-3 (from dashboard-tile N-2) | get a point any way but the metric request path, or write SQL of its own. | Review of the diff; the R-009 test. |
| N-4 (from dashboard-tile N-3) | change the agent, its prompt, tools, checks or evals, or write to the lake. | The diff touches none of those files. |

Offered and not kept as chart rules: "no chart library", and "never colour or hover alone". A library is therefore open to design (O-1), within N-2. The table of points (R-003) and keyboard use (R-004) are requirements, not rules.

## 6. Success metrics

| Metric | Target | By when | Measured how |
|---|---|---|---|
| Points equal the metric layer's values | Every point of every line, at as of 2026-04-30 and 2026-05-14 | At verify | Offline tests (R-009) |

The user chose offline tests only; there is no reading test.

## 7. Impact analysis

### 7a. What changes for existing users

| # | Today (after dashboard-tile) | After | Intended? | Existing users and data |
|---|---|---|:-:|---|
| 1 | A tile card holds the value, change, period, as-of date and a Query button (`.sdlc/dashboard-tile/feature-spec.md` R-005, R-009). | The card also holds a line with a caption and a Trend button. | Yes | N/A |
| 2 | The build runs one metric request per tile. | It runs more per tile (O-2), under the same timeout and row cap. | Yes | N/A |
| 3 | The command prints how many tiles have a problem. | It also prints how many trends failed. | Yes | N/A |

`dashboard-tile` is approved but not built, so there is no code to cite yet; its spec is the baseline.

### 7b. Who can do what

No permission changes.

### 7c. APIs and data other code relies on

| Endpoint, event or table | Change | Backward compatible? | Who uses it |
|---|---|:-:|---|
| Metric request with `every: "month"` (`harness/metric_query.py:21-23`) | Reused, unchanged | Yes | Agent, evals, dashboard |
| `dashboard.toml` | No new key | Yes | Dashboard |

### 7d. Rules and workflows already in the product

| Rule or workflow | Today | Change | Action needed |
|---|---|---|---|
| A month is complete when its last day is on or before the as-of date (`harness/curated.py:109`) | Decides `month_is_complete` | Decides which months are drawn | None |
| A request past the last arrival day is refused; one that straddles it is warned (`harness/metric_data.py:41`) | Applies to tiles | A month that is complete by the calendar but has no arrived data needs a rule (O-3) | Design decides |

### 7e. Feature flags

None.

## 8. Dependencies

| Dependency | Kind | Owner | Risk |
|---|---|---|---|
| `dashboard-tile`, built and merged | Technical | This repo | Medium: this feature cannot be built before it |
| The metric layer | Technical | This repo | Low |
| A chart library, only if design proposes one and the user approves it | External | Design | Low |

## 9. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The sample data gives three or four points, so the line says little | High | Low | Accepted by the user after comparing with weekly lines; more history makes it useful. |
| A fitted scale exaggerates small moves | Medium | Low | The tile prints the percent change; the pop-up prints axis values and says the scale does not start at zero. |
| The tile's design changes during its own design phase and this spec's screens no longer fit | Medium | Medium | Design of this feature starts after the tile is built; a mismatch is raised with the user. |
| Build time grows with a second request per tile | Low | Low | O-2; the requests are small and local. |

## 10. AI-driven feature profile

### Verdict: No

No model, agent, retrieval or AI-generated content in this feature.

## 11. Security challenge and callouts

> This doesn't block anything. The verdict belongs to `bob-security`.

### 11a. General

| Area | Status | Note |
|---|---|---|
| Sensitive data | No Concern | The same sample figures the tile already shows |
| New ways in for an attacker | Callout | SC-001 |
| Sign-in and permissions | N/A | |
| Outside services and packages | Callout | SC-002 |
| Regulated data or compliance | N/A | |
| Abuse and operations | No Concern | Up to 12 small local queries more per build |

### 11c. Callouts

| # | Area | Severity hint | Concern | Why it matters | Suggested direction | For `security`? |
|---|---|---|---|---|---|:-:|
| SC-001 | New ways in | Medium | Tile titles and values are written into SVG, its text name and the pop-up's table. | The same injection risk as dashboard-tile SC-001, in new places. | Escape every value for its context; build the SVG from numbers only. | Yes |
| SC-002 | Outside packages | Low | A chart library is open to design. | A package suggested without checking may not exist or may load code from the web. | Prefer drawing the SVG in our own code; if a library is proposed, check that it is real, pin it, bundle it in the page and get the user's approval. | Yes |

## 12. Open questions

### Must be answered before design

None.

### For design to settle

- [ ] **O-1** Draw the SVG in our own code, or use a library bundled into the page? A new package needs the user's approval (definition of done, design phase).
- [ ] **O-2** One metric request that serves both the headline and the line, or one for each; and what the build prints when it is slow.
- [ ] **O-3** A month that is complete by the calendar but has no arrived data (as of 2026-06-15, May): left off the line with a caption, as the open month is?
- [ ] **O-4** The line and marker colours. The prototype uses a grey line and a green latest point; the design kit's deep green failed the chart colour check as a line colour and `#1a8062` passed.
- [ ] **O-5** Keyboard use of the line was not seen working on a real key press in the prototype; confirm at verify.

## Note (2026-12-18)

The user decided that PydanticAI is the project's agent from now on. This feature uses no agent; like the dashboard it is run and documented as `python -m pydantic_agent dashboard` (dashboard-tile design, amendment DA-1). The deferred "chart in the agent's answer" will be built on `pydantic_agent` when it is taken up.

## Definition of done (feature lines, approved with the spec on 2026-12-17)

The phase lines of `.sdlc/definition-of-done.yaml` apply as they are. Proposed feature lines:

- Every dashboard tile with a number shows its metric by complete month, and a Trend pop-up lists every point.
- Every point equals the metric layer's value for its month and as-of date.
- A trend that fails leaves its tile's number in place.

## Terms

| Term | Meaning | Note |
|---|---|---|
| Line, trend | A tile's metric by complete month | New |
| Open month | The month the as-of date falls in; `month_is_complete` is false | The product's word for it is "incomplete"; "open" is used on the page |
| Tile, as of, metric request | As in `dashboard-tile` and the README | Unchanged |

## Completeness scorecard

| Section | Score | Note |
|---|---|---|
| Problem and context | 7/10 | From the user's aim; no blocked moment |
| Business justification | 7/10 | Adequate |
| Users | 7/10 | One persona |
| Requirements | 9/10 | 10 P0, each with a criterion and a prototype screen where one exists |
| Scope | 9/10 | One chart rule kept by the user, three inherited |
| Success metrics | 7/10 | One, by the user's choice |
| Impact analysis | 7/10 | The baseline is a spec, not code |
| Dependencies | 9/10 | Build order stated |
| Risks | 8/10 | |
| AI profile | 10/10 | Explicit No |
| Security callouts | 10/10 | Every area marked; two callouts |
| **Overall** | **90/110** | |
