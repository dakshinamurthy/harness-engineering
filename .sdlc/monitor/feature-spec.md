# Feature spec: monitor

> Status: approved by the user on 2026-12-18 ("Approve"), with the three amendments to the dashboard-tile spec in §7a. Work type: new feature (the user, 2026-12-17). AI-driven: **yes** (the agent writes each row's "why"; `bob-eval` applies).
> Request: "Start with the spec for Dashboard tile, monitor and chart output". Third of three specs; it builds on `dashboard-tile` and `chart-output` (both approved 2026-12-17, neither built).
> Inputs: the signed-off prototype `prototype/v8/index.html` with the one change asked for at sign-off in `prototype/v9/index.html` ("Sign off v8 / Can you shorten the tooltip"), `prototype/feedback.md` (F-1 to F-13), `prompt.md`, `golden-data.md`.

## TL;DR

- **Problem.** The dashboard shows each metric's own change. It does not say which parts of the business moved (a country, a channel), or why.
- **Who.** The user, reading the dashboard as of a date.
- **MVP.** `harness monitor --as-of DATE` compares last complete month with the month before, for every metric and one level down by each slice, keeps the 10 largest changes as rows, asks the agent "why" for the five largest, and saves the rows. `harness dashboard` reads them into a "What moved" table above the tiles and puts the tiles that moved first. Three small additions to tiles ride along: rates change in points, an info icon shows the metric's definition, and a row's "show tile" control is an icon.
- **Later.** The dashboard as an app with a search box (the user's direction), restated history, pairs of slices, alerts.
- **Before design.** Nothing blocks design. Seven points go to design (§12). Three amendments to the approved dashboard-tile spec are listed in §7a; they were applied to that spec on 2026-12-18. Reference answers for the golden cases are owed by the user.

| | |
|:--|:--|
| **Author** | orchestrator (BoB), for the user |
| **Date** | 2026-12-18 |
| **Status** | Approved |
| **Work Type** | New Feature |
| **Issue** | N/A |
| **Feature Flag(s)** | N/A |
| **AI-Driven** | Yes |
| **AI Surface** | agent (existing), and consumer-of-AI-output (the dashboard page) |
| **Security Callouts** | 6 in all: 1 general, 5 AI. See §11. |

---

## 1. Problem statement

A tile can read "net revenue ▼ 23.1%" while the cause sits in one place: on the sample data as of 2026-05-14, March net revenue fell 245,259 and Germany alone fell 269,030. Today the only way to find that is to ask the agent the right question (`evals/golden.toml`, `emea-driver`). The approved data design names a monitor that "finds what moved" as the third user of the metric request.

### The MVP journey

```mermaid
flowchart LR
    A["harness monitor --as-of DATE"] --> B[Every metric, whole and by each slice value: last complete month vs the month before]
    B --> C{Change at or over the threshold?}
    C -- no rows --> Z[Saved: nothing moved]
    C -- yes --> D[Keep the 10 largest rows]
    D --> E[Agent asked why, five largest rows, one run each]
    E -- answer passes the checks --> F[Row saved with its why]
    E -- cannot tell, or run failed --> G[Row saved with a plain status]
    F --> H["harness dashboard: What moved table, moved tiles first"]
    G --> H
    Z --> H
```

*Caption: the monitor step talks to the model; the dashboard only reads what it saved. Screens: prototype v9.*

## 2. Business justification

### Verdict: Adequate (15/25)

| Question | Evidence | Score |
|---|---|---|
| **Is the problem real?** | The `emea-driver` golden question exists because a headline hides its driver; on real sample data Germany's fall exceeds the whole metric's. | 4/5 |
| **Why now?** | It is the last unbuilt part of the approved data design, and the user chose it. | 3/5 |
| **How many, how often?** | One user, on a learning project. | 2/5 |
| **What else was tried?** | Asking the agent "why" one question at a time, knowing in advance what to ask. | 3/5 |
| **How will we know it worked?** | Rows exact offline; on a real model at least 4 of 5 golden explanations name the right driver by the user's reading and none states an unsupported figure. No hosted run has worked since the quota problem. | 3/5 |
| **Total** | | **15/25** |

Claims challenged in the interview:

| Claim | Challenge | Outcome |
|---|---|---|
| The agent should write "why" | A computed "why" needs no model and cannot state an unsupported cause; the agent can, and "why" is its hardest question kind. The orchestrator recommended computing it. | The user chose the agent (F-2). The answer checks stay in force (N-1) and success needs a real-model run. Recorded as the main risk. |
| A 10% threshold picks out what matters | On the real sample data it gives 33 rows and marks all 11 metrics as moved; at 50% still 20 rows. | The user chose to keep the 10 largest rows (R-003). |
| A rate's change reads well as a percent | 3.4% to 4.2% read "22.4% worse". | The user chose points for rates (R-011). |

## 3. Target users

| Who | Role | What they need | How often |
|---|---|---|---|
| The user | Analyst or manager of the sample retail business | To see which parts of the business moved most last month, with a checked reason for the largest | Each time the lake is rebuilt as of a new date |

## 4. Requirements

### P0: needed for the MVP

| ID | Requirement | Acceptance criteria |
|---|---|---|
| R-001 | **Command.** `python -m harness monitor [--as-of DATE]` (with the usual `--model`) finds the rows, asks the agent why, saves them for that date and prints them. Without `--as-of` it uses the newest curated file. | **Given** a curated file as of 2026-05-14, **when** it runs, **then** exit 0, one saved file for that date, the rows printed. **Given** no curated file, **then** exit 1 naming `init-lake --as-of DATE`; nothing saved and no model call. |
| R-002 | **What is compared.** For every metric in `metrics.toml`: the whole metric, and each value of each slice the metric allows, one slice at a time. Last complete month against the month before, as of the date. | **Given** as of 2026-05-14, **then** the comparison is April against March. **Given** net revenue, **then** it is checked whole and by region, country, segment and channel, never by two slices at once. |
| R-003 | **What is a row.** A change of at least the threshold: 10% by default, and for metrics measured in percent 1 point by default. A slice value under 5% of its metric is skipped. At most three rows per metric, and at most 10 rows in all, largest first. All five numbers can be changed in `dashboard.toml`. No rows is a valid result. | **Given** March against February as of 2026-05-14 with the defaults, **then** exactly 10 rows are kept and no metric has more than three. **Given** a threshold no change reaches, **then** zero rows are saved and the run exits 0. |
| R-004 | **A row is a record.** Each row holds the metric, where (whole metric, or slice and value), both months, both values, the change, the as-of date, and its "why" with its state. The saved file also holds when the monitor ran and the settings it used. | **Given** the saved row for net revenue in Germany, March as of 2026-05-14, **then** its values are 76,369.29 and 345,398.92, equal to the metric layer's. |
| R-005 | **The agent explains the five largest rows** through the existing `ask` path: one question per row, built from `prompt.md`; the agent's prompt, tools and answer checks are used as they are. An accepted answer becomes the row's "why", with its as-of date, the model profile, the agent version and the trace file. | **Given** a model that answers, **then** each of the five largest rows has a "why" that passed the answer checks, and its trace exists under `runs/`. |
| R-006 | **Rows with no answer keep their place** (prototype v9: "The agent could not tell", "Explanation failed", "Not explained yet"). A decline is saved with the agent's reason; a failed run with why it failed; a row beyond the five is saved as not explained. | **Given** the agent declines for one row and its run fails for another, **then** both rows are saved with their numbers and their status, and the run exits 0. |
| R-007 | **Bounded.** One monitor run starts at most five agent runs (changeable), each under the existing limits in `harness.toml`. `--no-explain` finds and saves the rows without any model. | **Given** 10 rows, **then** exactly five agent runs start. **Given** `--no-explain` with no key set, **then** the rows are saved, all "Not explained yet". |
| R-008 | **"What moved" on the dashboard** (prototype v9, top card). `harness dashboard` reads the saved rows for its as-of date into a table above the tiles: metric, where, both months, change, why, and a control to show the tile. A note under it gives the rule, the monitor command and the model. No saved file: the card says to run `harness monitor --as-of DATE`. Zero rows: it says nothing moved by the threshold. | **Given** a saved file with 10 rows, **then** the table has 10 rows in the saved order. **Given** no saved file for the date, **then** the card shows the command and the tiles keep their own order. |
| R-009 | **Moved tiles first.** Tiles whose metric has at least one row come first, ordered by their largest row, marked "moved" with a link "N rows in What moved" that highlights them. The rest follow in the order dashboard-tile R-006 gives. | **Given** net revenue changed 0.7% but has a row at -41.2%, and units sold changed -5.1% with no row, **then** net revenue comes before units sold. |
| R-010 | **Show-tile icon.** Each row ends with an icon button named "Show tile: <metric>"; pressing it highlights that tile and moves to it. | **Given** a screen reader on the button, **then** it hears "Show tile: Net revenue". |
| R-011 | **Rates change in points.** For a metric measured in percent, the change is shown in points ("▲ 0.8 points · worse") in the table and on the tile's own badge. | **Given** refund rate 3.66% then 6.09% (the metric layer's figure; 2026-12-19: corrected in the review fix round, CR-12 d), **then** the change reads "▲ 2.4 points · worse". |
| R-012 | **Definition on the info icon** (prototype v9, beside each tile's title). Pointing at the icon, focusing it or tapping it shows the metric's description from `metrics.toml` as one line just above the tile's card; moving away or Escape hides it. Nothing opens inside the tile. | **Given** the pointer on net revenue's icon, **then** "Gross revenue of completed orders minus their refunds, by order date." shows above the card and covers no tile. |
| R-013 | **Evals for "why".** The golden rows in `golden-data.md` run through the monitor's question; each run records whether an answer was accepted, declined or failed. | **Given** the golden rows and a model, **then** a result file lists each row's outcome and text for reading. |
| R-014 | **Proof and README.** Offline tests cover R-001 to R-012 with a scripted model or `--no-explain`, with no key or network. The README gains a "Monitor" section. | `pytest` is green with no key set. |

P1 and P2: none.

## 5. Scope

### In scope

- The `monitor` command, the saved rows, the "What moved" table and the new tile order, the agent's "why" for the largest rows, and the three tile additions (R-010 to R-012).

### Out of scope

- Any change to the agent's system prompt, tools or answer checks.
- Any model call from `harness dashboard`.

### Deferred

- **The dashboard as an app** "where the tiles and the search box sit" (the user's direction, 2026-12-17). A search box that asks the agent needs a running server and is its own feature.
- Restated history: the same month between two as-of dates.
- Rows for two slices at once ("Germany, wholesale").
- A "why" worked out from the data without a model (prototype v2); alerts or scheduled runs; explaining a row on request from the page.
- A chart in the agent's answer (from `chart-output`).

### Must not

Confirmed by the user on 2026-12-17 (all four).

| ID | The feature must not... | Checked by |
|---|---|---|
| N-1 | show a "why" that did not pass the same answer checks as `ask`, or loosen or change those checks, the agent's prompt or its tools for the monitor. | The diff leaves `harness/loop.py`, `tools.py`, `answer_gate.py` and `answer_figures.py` unchanged; a test feeds an answer with an unsupported figure and sees it rejected. |
| N-2 | call a model from `harness dashboard`. Only `harness monitor` talks to a model. | The dashboard-tile test that blocks sockets and sets no key, run with a saved monitor file present. |
| N-3 | lose a row because the agent could not explain it or its run failed. | The R-006 test. |
| N-4 | start more agent runs in one monitor run than the set limit. | The R-007 test counts the runs. |

## 6. Success metrics

| Metric | Target | By when | Measured how |
|---|---|---|---|
| Row values equal the metric layer's | Every saved row, at as of 2026-04-30 and 2026-05-14 | At verify | Offline tests |
| The agent's "why" names the right driver | At least 4 of the 5 happy golden rows, in each of three runs | Before the feature counts as verified | A real-model run of the golden rows; the user reads each text against the facts in `golden-data.md` |
| Unsupported figures in an accepted "why" | 0 | Same run | The answer checks, and the user's reading |

The feature is not verified until the real-model run exists. No hosted run has completed in this project since the quota problem; the local model answered 5 of 8 golden questions.

## 7. Impact analysis

### 7a. What changes for existing users

`dashboard-tile` and `chart-output` are approved but not built, so the baseline is their specs.

| # | Today | After | Intended? | Existing users and data |
|---|---|---|:-:|---|
| 1 | dashboard-tile R-006: tiles are ordered by the size of their own change. | Tiles with a row come first, by their largest row; R-006's order applies to the rest (R-009). | Yes: the user, "Tiles with points first" | **Amendment 1 to the dashboard-tile spec.** |
| 2 | dashboard-tile R-005: every tile's change is a percent. | Rate metrics show points (R-011). | Yes: the user, "In points, for rates" | **Amendment 2.** Its ranking by "size of change" then mixes percent and points (O-1). |
| 3 | A tile's title band holds the title and rank. | It also holds an info icon with the definition (R-012). | Yes: the user, F-8 to F-13 | **Amendment 3.** |
| 4 | The page starts with the tiles. | A "What moved" card sits above them (R-008). | Yes | N/A |
| 5 | The command line has `dashboard` and the five older commands (`harness/__main__.py:23-47`). | A new command, `monitor`. | Yes | N/A |
| 6 | `ask` is called from the command line and the eval run (`harness/app.py:21`, `harness/evals.py:210`). | The monitor calls it too, unchanged. | Yes | Traces of monitor runs land in `runs/` beside the others. |

### 7b. Who can do what

No permission changes.

### 7c. APIs and data other code relies on

| Endpoint, event or table | Change | Backward compatible? | Who uses it |
|---|---|:-:|---|
| Saved monitor rows (one file per as-of date) | New | Yes | Written by `monitor`, read by `dashboard` |
| `dashboard.toml` | New optional `[monitor]` settings | Yes | `monitor` |
| The agent's prompt, tools, answer checks (`harness/loop.py:32`, `harness/tools.py:33`) | None | Yes | `ask`, evals, monitor |
| Scorecards and `evals/golden.toml` | None; the monitor's golden rows are separate (O-5) | Yes | Evals, compare |

### 7d. Rules and workflows already in the product

| Rule or workflow | Today | Change | Action needed |
|---|---|---|---|
| Every figure in an answer must come from a cited query (`harness/answer_gate.py`, `answer_figures.py`) | Applies to `ask` | Applies to every "why" (N-1) | None |
| The agent may decline with `cannot_answer` (`harness/tools.py:21`) | A valid outcome | Shown as "The agent could not tell" | None |
| Run limits (`harness.toml` `[limits]`: steps, tool errors, timeouts, retries) | Per `ask` | Per row; five rows per run | None |
| A month is complete when its last day is on or before the as-of date (`harness/curated.py:109`) | Decides the tile's period | Decides the two months compared | None |

### 7e. Feature flags

None.

## 8. Dependencies

| Dependency | Kind | Owner | Risk |
|---|---|---|---|
| `dashboard-tile` and `chart-output`, built and merged | Technical | This repo | Medium: this feature is built after both |
| A model that can answer "why" questions | External | The user's key or local model | High: hosted runs are blocked by quota; the local model is weak on this kind |
| The metric layer and the `ask` path | Technical | This repo | Low |
| No new package | | | |

## 9. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The agent states a cause the data does not support | Medium | High (the agent brief's worst outcome) | N-1 keeps the figure checks; the cell names the model and date; `cannot_answer` is allowed; the user reads the golden runs. The checks cover figures, not the reasoning that links them. |
| No real-model run can be made, so the feature stays unverified | High | Medium | Rows, table and order are proven offline; `--no-explain` gives a usable page without a model. |
| A local model fails or declines most rows | High | Medium | Each failure is one plain status; the run is bounded to five rows. |
| The sample data swings so much that the top 10 are all extreme | High | Low | The caps are settings; rows are still the largest ones. |
| The saved rows are older than the lake they describe | Medium | Medium | The page shows when the monitor ran; O-4. |
| Text from the model or the data lands in the page as markup | Low | Medium | SC-002, SC-006. |

## 10. AI-driven feature profile

### Verdict: Yes

The monitor runs the existing agent once per row and shows what it wrote.

| Field | Value |
|---|---|
| **AI Surface Kind** | agent (the existing data analyst agent), and consumer-of-AI-output (the dashboard page) |
| **Provider** | Whatever the chosen profile in `harness.toml` names: Anthropic, or an OpenAI-compatible server (local Ollama, Gemini) |
| **Model (planned)** | TBD — design phase. The profile is chosen at run time with `--model` |
| **Mode** | single-shot per row: one agent run of several model calls |
| **Token / cost class** | One `ask` run per row, up to the step limit in `harness.toml`; five rows per monitor run. Size per run: TBD — measure in design |
| **Untrusted-content sources** | Tool results from the lake (table rows, slice values), and the slice value put into the question |
| **Tool calling** | Yes, the existing six: `list_tables`, `describe_table`, `query_metric`, `run_sql`, `submit_answer`, `cannot_answer` |
| **Destructive actions** | None. The lake is read-only; the monitor writes one local file |
| **Data classification in prompts** | internal: generated sample data, no personal data or secrets |

The draft prompt is in `.sdlc/monitor/prompt.md`. The golden cases are in `golden-data.md` and `golden-data.json`.

## 11. Security challenge and callouts

> This doesn't block anything. The verdict belongs to `bob-security`.

### 11a. General

| Area | Status | Note |
|---|---|---|
| Sensitive data | No Concern | Generated sample data |
| New ways in for an attacker | Callout | SC-006 |
| Sign-in and permissions | N/A | |
| Outside services and packages | No Concern | No new package; the model provider is the one `ask` already uses |
| Regulated data or compliance | N/A | |
| Abuse and operations | No Concern | Bounded by N-4 |

### 11b. AI

| Risk | Status | Note |
|---|---|---|
| LLM01a: instructions in user input | No Concern | The question is built by the harness; the user types nothing |
| LLM01b: instructions in content the model reads | Callout | SC-001 |
| LLM02: trusting model output | Callout | SC-002 |
| LLM04: cost and exhaustion | Callout | SC-003 |
| LLM05: supply chain and invented packages | No Concern | No package added |
| LLM06: sensitive data in prompts | Callout | SC-004 |
| LLM07: tool design | No Concern | The existing tools; `run_sql` is confined to the lake (issue 0001) |
| LLM08: too much autonomy | N/A | Nothing can be deleted, sent or published |
| LLM09: overreliance | Callout | SC-005 |
| LLM10: prompt and model theft | N/A | The prompt is in the repo |

### 11c. Callouts

| # | Area | Severity hint | Concern | Why it matters | Suggested direction | For `security`? |
|---|---|---|---|---|---|:-:|
| SC-001 | LLM01b | Medium | A slice value from the data is written into the question, and the agent reads data rows. | A value holding instructions could steer the answer. | Quote the value as data in the question; keep the answer checks; test with the adversarial golden case GD-307. | Yes |
| SC-002 | LLM02 | Medium | The agent's text is saved and written into the dashboard page. | Markup in the text would run when the page opens. | Treat it as plain text, escape it, cap its length. | Yes |
| SC-003 | LLM04 | Low | Each monitor run starts several agent runs. | A paid model costs money per run. | N-4 and the existing limits; print the number of runs before starting. | Yes |
| SC-004 | LLM06 | Info | With a hosted profile, questions and query results leave the machine. | Same as `ask` today; the data is generated. | State it in the README. | No (info only) |
| SC-005 | LLM09 | Medium | A written "why" reads as fact and may be repeated in a report. | The checks cover figures, not the reasoning. | Name the model and date on each cell; keep "could not tell" as a normal outcome; the user reads the golden runs. | Yes |
| SC-006 | New ways in | Low | The saved rows file is a new input to `harness dashboard`. | A hand-edited or damaged file must not break the page or inject markup. | Check its shape on read; escape every value; a bad file gives the card's own error. | Yes |

## 12. Open questions

### Must be answered before design

None.

### For design to settle

- [ ] **O-1** "Largest first" across metrics now mixes percent changes and points (amendment 2). How are a 12% move and a 2.4-point move ordered against each other, in the table and in the tile order?
- [ ] **O-2** The 5% size rule for rates and averages, which have no share of a total.
- [ ] **O-3** Where the rows are saved and in what format (proposed: one JSON file per as-of date beside the dashboard pages).
- [ ] **O-4** When saved rows count as out of date (the lake was rebuilt, or the settings changed) and what the page says then.
- [ ] **O-5** How the golden rows are run and recorded: a mode of `monitor`, or the existing eval run with generated questions; and whether the second agent version (`pydantic_agent`) can be chosen.
- [ ] **O-6** What the agent's required headline number is for a "why" question (proposed: the size of the driver's change).
- [ ] **O-7** The tooltip above the card for tiles in the first row when the page is scrolled so the card's top is at the screen edge.

### Owed by the user

- Reference answers, in the user's own words, for the happy golden cases GD-301 to GD-304 (`golden-data.md`).

## Amendment (2026-12-18)

The user: "Make sure this is being built against pydanticAI and not the local harness", then "PydanticAI version only (Recommended)" and "Yes, PydanticAI is the agent (Recommended)".

| # | Changes | Before | After |
|---|---|---|---|
| MA-1 | R-001, R-005, O-5 | The agent explains rows "through the existing `ask` path"; which agent version runs was open (O-5). | Explanations run only through the PydanticAI version's `ask` (`pydantic_agent/app.py`). The monitor is run and documented as `python -m pydantic_agent monitor`. Run from the first version's command line, it finds and saves rows but explains none, and says why. O-5 keeps only its other half: how the golden rows are run and recorded. |
| MA-2 | N-1 | The agent's prompt, tools and answer checks are unchanged. | Unchanged in meaning: the PydanticAI version shares the prompt, the tools and the answer gate with the first version (ADR 0004), and the monitor changes none of them, nor `pydantic_agent/`'s own run rules. |

Risk this adds (to §9): on the local model the PydanticAI version answered 2 of 8 golden questions against 5 of 8 for the first version, and its fix (`fix/pydantic-text-recovery`) is not merged; no hosted run of it exists. The success bar in §6 is unchanged and now applies to the PydanticAI version.

Design must keep ADR 0004: nothing in `harness/` imports `pydantic_agent`, so the monitor receives the agent version it was started with.

## Amendment (2026-12-19, with the design)

Approved by the user with the technical design ("Yes"). Details and evidence: `technical-design.md`, "Spec amendments".

| # | Changes | Before | After |
|---|---|---|---|
| DA-1 | R-003, R-009 | Rows and moved tiles are ordered "largest first". | Largest by weight in the metric: the size of the change multiplied by the row's share of its metric (design D-4, ADR 0008). Rows still display in percent or points. |
| DA-2 | R-003, R-004, R-011, §1 | The March against February examples are given "as of 2026-05-14". | They hold as of 2026-04-15, where March is the last complete month. On that lake net revenue is 1,061,370.74 then 816,268.48, Germany 345,398.92 then 76,369.29, refund rate +2.4 points. As of 2026-05-14 the comparison is April against March, as R-002 says. |
| DA-3 | R-002 | Each value of each slice is checked. | Each value with a number in the month before. A value that fell to nothing is a row at -100%; a value new this month is counted and not shown (design D-6). |
| DA-4 | §2 | The 10% threshold gives 33 rows. | About 131 rows pass the threshold and the size rule on the sample data. |
| DA-5 | R-011 (the tile's badge), R-012, O-7 | To be built. | Already built with dashboard-tile; nothing to build. |
| DA-6 | R-005 | Each of the five largest rows is explained. | A row whose slice value is not plain text is not sent to the agent and is saved as not explained (design D-15). |

O-1 to O-7 are settled in the design's decision log.

## Amendment (2026-12-19, with the security review)

The user, on the review's findings: "Separate cap of 20 (Recommended)", "Show caveats (Recommended)".

| # | Changes | Before | After |
|---|---|---|---|
| SR-1 | N-4 | One monitor run never starts more agent runs than the set limit. | Unchanged for a normal run. A golden run (`monitor --golden`) is its own kind of run: at most 20 cases, with the count and the model printed first. |
| SR-2 | R-008 | The card's Why cell shows the agent's text. | It also shows the answer's caveats and a label that the text is the agent's; the note says figures were checked and reasoning was not. |

## Definition of done (feature lines, approved with the spec on 2026-12-18)

The phase lines of `.sdlc/definition-of-done.yaml` apply as they are, including a real-model run at verify, because this feature changes what the model is asked. Proposed feature lines:

- `harness monitor --as-of DATE` saves at most 10 rows whose numbers equal the metric layer's, and `harness dashboard` shows them with the moved tiles first, without calling a model.
- Every "why" on the page passed the answer checks; a row the agent could not explain is still shown.
- On a real model, at least 4 of 5 golden explanations name the right driver by the user's reading, in each of three runs.

## Terms

| Term | Meaning | Note |
|---|---|---|
| Row | One record of something that moved: a metric, whole or for one slice value, with both months and its change | The user's "point"; "a row in the table" |
| Moved | A metric that has at least one row | New |
| Why | The agent's accepted answer for a row | New |
| Points | The difference between two percentages | New; for metrics whose unit is percent |
| Slice, as of, curated file, metric request, tile | As in the README and the earlier specs | Unchanged |

## Completeness scorecard

| Section | Score | Note |
|---|---|---|
| Problem and context | 9/10 | Shown on real sample data |
| Business justification | 7/10 | Adequate |
| Users | 7/10 | One persona |
| Requirements | 9/10 | 14 P0, each with a criterion |
| Scope | 9/10 | Four confirmed must-not rules; the user's direction recorded as deferred |
| Success metrics | 8/10 | Depends on a real-model run that may not be possible soon |
| Impact analysis | 8/10 | Three amendments to an approved spec; the baseline is specs, not code |
| Dependencies | 8/10 | Built third; model availability is the weak point |
| Risks | 9/10 | |
| AI profile | 9/10 | Model and size left to design |
| Security callouts | 10/10 | Every area marked; six callouts |
| **Overall** | **93/110** | |
