# Explanation check

## TL;DR

- Today the harness checks one number of a submitted answer: `headline_value` must be within 0.5% of a cell in a cited query's result (`harness/loop.py:140-149`, `harness/checks.py:73-80`). The `answer` text and the `caveats` can state any other figure unchecked.
- This feature checks the figures written in `answer` and `caveats` against the same cited results. A figure no cited query returned sends the answer back with the figures named and how to fix it. The rejection counts toward the existing submit budget.
- The rule in one sentence: a figure is checked when it is written with digits and is not a date, a year, an identifier, a whole number up to 100 or inside backticks; it passes when a cited result, rounded to the digits written, equals it, or is within 0.5% of it.
- False rejections are the main risk. The spec bounds it with 15 golden answers that must be accepted (at least one per golden question, with dates, ids, rounding and percentages), 9 that must be rejected, and a real-model run by the user in verify.
- Scorecards keep `graded_on: "headline_value"` (a pass still means the same) and gain `setup.answer_checks` and a per-run `text_rejections` count. `compare` shows the difference as a notice and still compares an old scorecard with a new one.
- The system prompt and the `submit_answer` description change, for every question and provider (`prompt.md`).
- Size: one small module or an addition to `checks.py`, about 15 changed lines in `loop.py`, a few in `tools.py`, `scorecard.py`, `evals.py`, `compare.py`, tests, README. 5 open questions for the user (§12), none blocks design.

## Feature Specification

| Field | Value |
|:------|:------|
| **Author** | BoB spec (bob-spec), from the user's definition of done and the code |
| **Date** | 2026-12-07 |
| **Status** | Ready for approval |
| **Work Type** | Enhancement: extends the answer gate (`harness/loop.py`, `harness/checks.py`) |
| **Issue** | N/A |
| **Feature Flag(s)** | N/A |
| **AI-Driven** | Yes. AI Surface: agent (changes the prompt, the tool contract and how the model's answer is judged) |
| **Security Callouts** | 3 total, all Low. See §11. |

## 1. Problem Statement

The evidence gate proves one number. A good answer to "why did EMEA drop" quotes six or seven (`evals/golden.toml:26-27`), and the gate checks none of them: `_submit` looks only at the arguments' names, the type of `headline_value` and its evidence (`loop.py:128-129`). An answer with a correct headline and a made-up "up 12.4% on February" is accepted and printed to the user (`harness/__main__.py:48-51`). The system prompt already tells the model to do arithmetic in SQL (`loop.py:23`), but nothing enforces it outside the headline.

### User journey (MVP)

```mermaid
flowchart TD
    A[Model calls submit_answer] --> B{Arguments, headline type, cited ids valid?}
    B -- no --> R[Answer rejected: today's reason]
    B -- yes --> C{headline_value in a cited result?}
    C --> D{Every checked figure in answer and caveats in a cited result?}
    D -- both yes --> E[Answer accepted]
    D -- either no --> F[Answer rejected: headline reason and/or the figures, with how to fix]
    F --> G{Submit budget used up?}
    R --> G
    G -- yes --> H[Run failed: Answer rejected N times. Last reason ...]
    G -- no --> A
```

## 2. Business Justification

### Verdict: Adequate

| Criterion | Evidence |
|-----------|----------|
| **Problem validity** | Read from the code: no check touches `answer` or `caveats` (`loop.py:126-149`). `evals.py` grades the headline only (`evals.py:51`), so an eval cannot see the problem either. |
| **Why now** | Second of the four features the user ordered; `compare` now exists to measure what the change costs in steps and passes. |
| **Alternatives considered** | (a) A second model judging the explanation: costs a call per answer and is itself unverified. (b) **Not raised by the user:** require a structured `claims` list (`value`, `query_id`) instead of parsing text. More exact, but changes the tool schema, and local models already get arguments wrong (`tools.py:59-60`). Deferred. (c) Prompt-only ("quote only figures from results"): nothing is enforced. |
| **Measurable outcome** | §6: 15 of 15 golden answers accepted, 9 of 9 rejected, 0 false rejections in the user's real-model run. |

### Challenges raised

| # | Claim | Challenge | Outcome |
|---|-------|-----------|---------|
| C1 | "A number in none of the cited queries is wrong." | A correct difference or share worked out from two cited results is also in no query. | **Answered**: rejected on purpose, consistent with prompt line 3; the message says to compute it with `run_sql` (R-004). The user's call: Q-A. |
| C2 | "A correct answer is still accepted." | Prose is not data: "about 400k", "36%", "March 2026", "q2", "top 3", "2026-03-01" all hold digits. | **Answered** by R-001 to R-003 and bounded by the golden cases (R-005). Residual false rejections are **acknowledged as the main risk** (§9); the real-model run measures them. |
| C3 | "Passing the check means the explanation is right." | It means each figure was returned by some cited query. A wrong query, a lucky match on a round number, or `SELECT 12.4` all pass. | **Acknowledged as a limit** (§9, SC-002). The headline check has the same limit today. |
| C4 | "A truncated result may not hold the figure." | Checked in code: the stored result holds up to `max_rows_fetched` rows (`sql_runner.py:65-66`), the model sees `preview_rows` of them (`tools.py:74-75`, `:127`). | **Answered**: whatever the model saw is stored. No special case (Q7). |

## 3. Target Users

| Persona | Need | Frequency |
|---------|------|-----------|
| Harness learner (the user) | Trust that every figure in a printed answer was returned by a query the harness ran; see what that gate costs | Every `ask` and every eval run |

## 4. Requirements

### P0 - Must Have

| ID | Requirement | Acceptance Criteria |
|----|-------------|---------------------|
| R-001 | **What is read as a figure.** In the text of `answer` and of each caveat, a figure is a run of digits with optional thousands separators (`399,970`) and decimals (`35.75`), together with what is attached to it: a leading currency sign (`$`, `€`, `£`), a leading minus sign, a trailing `%` or the word `percent`, a magnitude written as `k`, `m`, `bn` directly after the digits or as the word `thousand`, `million`, `billion`. The magnitude multiplies the value (`400k` is 400,000; `1.2 million` is 1,200,000). Each end of a range is its own figure. Numbers written as words (`two`, `ninety percent`, `first`) are not figures. | **Given** "about 400k (roughly $0.4 million), down nearly 36% from 623,000", **then** the figures read are 400,000, 400,000, 36% and 623,000 (GD-006). **Given** "between 4,551.30 and 271,854.93", **then** both are read (GD-011). **Given** "roughly ninety percent", **then** nothing is read (GD-030). |
| R-002 | **What is not checked.** A figure is skipped when it is: (a) a whole number from 0 to 100 written with no `%`, currency sign, decimal point or magnitude (covers "top 3", "2 channels", list numbering "1.", day numbers); (b) a year: a whole number from 1900 to 2100 written the same plain way; (c) part of a date written with digits (`2026-03-01`, `01/03/2026`); (d) touching a letter, an underscore or `#` on either side, other than the units in R-001 (covers `q1`, `Q1`, `1st`, `order_lines2`, `#1042`); (e) inside backticks (quoted SQL or names). Everything else is checked. | **Given** GD-004 ("568 ... January 2026 (2026-01-01 to 2026-01-31)", caveat "Excludes 48 cancelled and 25 test orders") citing a query that returned only 568, **then** it is accepted. **Given** GD-007 (`q2`, "top 3", "1.", "1st", "Q1 2026", two ISO dates), **then** only its three amounts are checked. **Given** GD-010, **then** `1500` inside backticks is not checked. |
| R-003 | **Matching.** A checked figure passes when some numeric cell of some cited query's stored result matches it. Cells are the ones `checks.numbers_in` returns (`checks.py:66-70`: int, float, Decimal; not bool, not text). A cell matches when, comparing sizes without sign, (a) the two are within `EVIDENCE_TOLERANCE` (0.5%, `checks.py:15`) of each other, or (b) the cell rounded to the last digit the figure shows equals the figure, where trailing zeros of a whole number count as rounding (`623,000` is rounded to thousands, `400k` to hundred-thousands, `36%` to units, `35.8%` to tenths). Rule (b) applies only when the cell is also within 5% of the figure (amendment A2, technical-design.md): `100%` does not pass for a cell of 86.66. A percentage is tried both as written and divided by 100, so `8.95%` matches a cell of 8.95 or of 0.0895. | **Given** a cell of 399,970.56, **then** `399,970.56`, `about 400,000`, `400k`, `$0.4 million` pass and `390,000` fails (GD-006, GD-025). **Given** a cell of -35.7526, **then** "fell by 35.75%", "-35.75%" and "nearly 36%" pass (GD-002, GD-006, GD-011). **Given** a cell of 0.0895, **then** `8.95%` and `9%` pass (GD-008). **Given** a `Decimal` cell of -271854.93, **then** `€271,854.93` and `270k` pass (GD-009). |
| R-004 | **No other source counts.** A figure that matches no cited result fails, whatever its origin: made up, worked out by the model from cited results (a difference, a sum, a share, a percent change), or returned by a query that was not cited. The same figure passes once a cited query returns it. | **Given** GD-022 ("about 87% of its February revenue", only the February and March amounts cited), **then** rejected naming `87%`. **Given** GD-012 (the same sentence, with a cited query that returned 86.656), **then** accepted. **Given** GD-023 (GD-002's answer citing only the percent query), **then** rejected naming both amounts. **Given** GD-026 (641 = 568 + 48 + 25), **then** rejected naming `641`. |
| R-005 | **A correct answer is still accepted.** Every golden case marked accept (`golden-data.json`, 17 cases since the review fix round, at least one per question in `evals/golden.toml`) is accepted with no rejection. Every existing test passes with no assertion changed; the loop tests' answer text "EMEA March net revenue." (`tests/test_loop.py:41-43`) holds no figure. | **Given** each accept case built as stored `QueryResult`s and a `submit_answer` call, **when** submitted, **then** the status is `answered`, `rejected_answers` is 0. **Given** the suite before this feature, **when** run after it, **then** all pass unchanged. |
| R-006 | **The gate.** The text check runs in `_submit` after the existing checks and only when the cited ids are valid. When the headline fails and figures fail, one rejection names both. A rejection is the tool result `Answer rejected: <reason>` with `is_error` true, increments `rejected_answers`, writes the `answer_rejected` trace event, and counts toward `max_submit_attempts` exactly as today (`loop.py:134-138`); at the limit the run fails with `Answer rejected N times. Last reason: ...`. The reason lists up to 5 failed figures as written (each cut to 24 characters, then `and N more`), names the cited ids, and says how to fix it: copy from the cited results (rounding to within 5% is fine, amendment A7), cite every query quoted, compute a new figure with `run_sql`, or leave it out (`prompt.md`). The check never raises: an `answer` or caveat that is not text is rejected with a fixed sentence (design D2; this sentence first said it was checked in its text form), and it finishes in time linear in the text length. | **Given** GD-020, **then** the tool result is an error containing `12.4%`, `['q1']` and `run_sql`; the model's next correct submit is accepted. **Given** GD-027, **then** one rejection contains today's `headline_value ... does not appear` sentence and both figures. **Given** `max_submit_attempts` 2 and two text rejections, **then** the run fails with "rejected 2 times" and the last reason. **Given** unknown cited ids, **then** today's "Cite query ids" reason alone. **Given** GD-032 (about 5,000 characters of digits), **then** rejected in under 1 second, one figure listed. **Given** `answer: null` or `caveats: "none"`, **then** no exception. |
| R-007 | **The model is told the rule in advance.** `SYSTEM_PROMPT` gains line 6 and `submit_answer` gains the three description changes given verbatim in `prompt.md`. The tool's schema (names, types, required fields) does not change. | **Given** `system_prompt()`, **then** it contains line 6 and lines 1 to 5 unchanged. **Given** `TOOL_SPECS`, **then** `submit_answer`'s `input_schema` properties, types and `required` equal today's and the descriptions equal `prompt.md`. |
| R-008 | **Scorecards record the check.** `setup` gains `answer_checks: ["headline_value", "answer_text"]`: the checks an answer had to pass to be accepted. `graded_on` stays `"headline_value"` and `schema_version` stays 1, because what a pass means is unchanged (`evals.py:51`). `RunResult` and each run row gain `text_rejections`: how many of the run's rejections named a failed figure. | **Given** an eval run with the fake model, **then** the scorecard's `setup.answer_checks` is that list, `setup.graded_on` is `headline_value` (`tests/test_eval_scorecard.py:90` unchanged), and a run with one text rejection has `text_rejections: 1` and `rejected_answers` at least 1. |
| R-009 | **`compare` treats old and new correctly.** A scorecard without `setup.answer_checks` is read as `["headline_value"]`. When the two differ, `compare` prints a notice naming both lists and still prints the comparison, exit 0 (as for `limits`, compare R-007). It still refuses a different `graded_on` (compare R-005 e, unchanged). | **Given** a scorecard written before this feature and one after, same questions, **when** compared, **then** exit 0, a notice shows `answer_checks` as `headline_value` against `headline_value, answer_text`, and the table is printed. **Given** two new scorecards, **then** no such notice. **Given** `graded_on` differing, **then** refused as today. |
| R-010 | **Proof.** All tests run offline: the check as plain functions over the golden cases, and the loop with the scripted fake model. The README's verification row and its account of the answer gate describe the text check, its limits (R-002, C3) and `answer_checks`. Verify includes a real-model run by the user (§6). | **Given** no network and no key, **when** `pytest` runs, **then** the new tests and the existing suite pass. **Given** the README, **then** it states what is and is not checked. |

### P1 - Should Have

None.

### 4a. Terms

Unchanged: answer, headline value, evidence (the cited queries' results), cited query, caveat, submit budget, rejection, scorecard, setup, run. New: **figure** (a number written with digits in `answer` or a caveat), **checked figure** (a figure not skipped by R-002), **text check** (R-001 to R-004 applied to one submitted answer), **text rejection** (a rejection that names at least one failed figure). "Evidence gate" now means the headline check and the text check together; `answer_checks` names each.

## 5. Scope

### In-Scope

- The text check on `answer` and `caveats`, its rejection message, the prompt and tool-description changes, `answer_checks` and `text_rejections` in scorecards, the `compare` notice, offline tests over the golden cases, README.

### Out-of-Scope

- Checking anything that is not a figure: names ("DE wholesale"), directions ("fell", "largest"), causes. A wrong country beside a right amount is accepted.
- Checking that a figure is used for the right thing (the February amount called March's).
- Numbers written as words. Dates and years as claims.
- A second model judging the explanation. Any change to how a pass is graded (`evals.py`), to `graded_on` or to `schema_version`.
- A warning-only mode or a setting to switch the check off (Q-B).

### Deferred

- A structured `claims` argument (figure plus query id) replacing text parsing.
- Accepting numbers that appear in the question or as literals in a cited query's SQL (a threshold such as "orders over 500"). No golden question has one; `run_agent` does not receive the question today (`loop.py:166`).
- Accepting a cited query's `row_count` ("the query returned 10,000 rows").
- Showing `text_rejections` in `compare` (it shows none of the per-run counters yet; compare spec §5).
- Stricter matching for short round figures (C3).

## 6. Success Metrics

| Metric | Target | Timeframe | How Measured |
|--------|--------|-----------|--------------|
| Correct answers accepted | 17 of 17 accept cases; existing suite unchanged | At build | `pytest` |
| Unbacked figures sent back | 9 of 9 reject cases, each naming the listed figures | At build | `pytest` |
| False rejections with a real model | 0 text rejections that the user judges wrong, over the five golden questions at `--repeat 3` | At verify | The user runs `harness eval --repeat 3` on the commit before and on the feature commit with the same profile, then `harness compare old new`. Verify notes record: the compare output (with the `answer_checks` notice), the sum of `text_rejections`, and for each text rejection the figure and whether the rejection was right, read from the `answer_rejected` trace event. |
| Cost made visible | Compare output shows passes `k/N`, steps and tokens before and after | At verify | Same run. No target: the sample is small and the prompt changed too. |

A false rejection found in verify becomes a new accept case in the golden data before the rule is changed.

## 7. Impact Analysis

### 7a. Existing Behavior Changes

| # | Existing Behavior | Proposed Change | Intentional? |
|---|-------------------|-----------------|:------------:|
| 1 | `_submit` accepts when `argument_problem`, `_headline_problem` and `_evidence_problem` all return no problem (`loop.py:126-133`). Nothing reads `answer` or `caveats`. | A fourth check on their text. Answers accepted today can be rejected. | Yes (R-006) |
| 2 | The three checks are chained with `or`: the first problem is the only one reported (`loop.py:128-129`). A wrong headline and an unbacked figure would cost two attempts. | Headline and figures are reported in one rejection when the cited ids are valid. The headline sentence keeps its wording (`loop.py:147-148`; asserted by `tests/test_loop.py:66`). | Yes (R-006) |
| 3 | Any rejection increments `submit_attempts` and `rejected_answers` and fails the run at `max_submit_attempts`, default 3 (`loop.py:127`, `:134-137`; `config.py:18`). Tests use 2 (`tests/conftest.py:22-23`). | Unchanged; text rejections share the budget. A run can now fail on "Answer rejected 3 times" where it was accepted before. | Yes (Q-B) |
| 4 | `SYSTEM_PROMPT` has five rules; rule 3 asks for arithmetic in SQL, rule 5 for a copied headline (`loop.py:18-27`). | Rule 6 added. Sent on every turn of every question to every provider. | Yes (R-007, Q-E) |
| 5 | `submit_answer`: description and four required properties; `evidence_query_ids` has no description (`tools.py:40-48`). `argument_problem` checks names only, not types (`tools.py:59-67`). | Three descriptions change; schema unchanged. Because types are not checked, the text check must tolerate a non-text `answer` or `caveats`. | Yes (R-006, R-007) |
| 6 | `find_evidence` compares one value with every cell of the cited results at 0.5%, signed (`checks.py:73-80`); `numbers_in` takes int, float and Decimal cells (`checks.py:66-70`). | Unchanged for the headline. The text check reuses `numbers_in` and the tolerance, compares sizes without sign and adds the rounding and percent rules. The headline stays signed and exact to 0.5%. | Yes (R-003) |
| 7 | A query's stored result holds at most `max_rows_fetched` rows (10,000) and `truncated` says more existed (`sql_runner.py:60-66`, `config.py:20`). The model is shown `preview_rows` (20) of them, floats rounded to 2 decimals, plus `row_count` and `truncated` (`tools.py:74-75`, `:124-128`). | Unchanged. The text check reads the stored rows, a superset of what the model saw. A share of 0.0895 is shown to the model as 0.09; R-003's percent and rounding rules accept "9%". | Yes (unchanged) |
| 8 | `setup_record` writes `graded_on: "headline_value"` (`scorecard.py:62-64`); `RunRow` has `rejected_answers` and no finer count (`scorecard.py:22-38`); `grade_one` fills it from `RunResult` (`evals.py:46-58`). | `answer_checks` added to the setup, `text_rejections` to `RunResult` and `RunRow`. | Yes (R-008) |
| 9 | `compare` refuses a different `graded_on` (`compare.py:18-20`), requires only four row fields (`compare_read.py:20`) and builds notices from `profile`, `limits`, `repeat` and `code` only (`compare.py:98-103`). Its tests use `graded_on: "explanation"` as the example of a differing value (`tests/test_compare.py:373`). | A notice for `answer_checks`; absent reads as `["headline_value"]`. This feature does not use the value `explanation`; those tests stay valid. Without the notice, an old and a new scorecard would compare with no sign the gate changed. | Yes (R-009, Q-C) |
| 10 | A failed run's `failure_reason` is the last rejection reason (`loop.py:137`, `evals.py:62-65`), and `compare` counts reasons by exact text (compare R-008). | Text-rejection reasons carry the figures, so two such failures rarely share a reason. Same as headline reasons today. | Yes (accepted) |
| 11 | `ask` prints `answer` and each caveat (`__main__.py:48-51`). | Unchanged; both are now checked (Q-D). | Yes |

No unintentional conflict was found.

### 7e. Contract Impact

| Surface | Change | Backward Compatible? |
|---------|--------|:--------------------:|
| System prompt | One rule added | Behaviour changes for every question |
| `submit_answer` tool | Descriptions only | Yes (schema unchanged) |
| Scorecard JSON | `setup.answer_checks`, `runs[].text_rejections` added; `schema_version` 1 | Yes (old files read as headline only) |
| `compare` output | One more possible notice | Yes |
| `harness.toml` | None | Yes |

7b, 7c, 7d, 7f, 7g: not applicable.

## 8. Dependencies

None new. Standard library only (`re`, `decimal`). Uses `compare` (merged) for verify.

## 9. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| A correct answer is sent back (a prose form the rule misreads, a threshold restated from the question, "100%", a row count) | Medium | High: wastes a step, can fail a run at the submit budget | R-002 skips the common non-claims; R-003 accepts honest rounding; 15 accept cases incl. every golden question; the rule is in the prompt; one rejection carries all problems; real-model run with a 0 target; a found case joins the golden data. |
| A wrong figure passes by luck (a short or round figure such as `5%` or `300,000` matches some cell) or through `SELECT 12.4` | Medium | Low: no worse than today, when nothing is checked | Stated limit (C3, GD-031). The check is named for what it proves: a cited query returned the figure. |
| The model avoids figures, or writes them as words, to pass | Low | Medium | GD-030 records the limit; the user reads answers in the verify run. |
| A change in passes between an old and a new scorecard is credited to the gate when the prompt also changed | High | Low | Stated in `prompt.md` and R-009's notice; `compare` already notes the commit. |
| More steps and tokens per question | Medium | Low | Bounded by the submit and step budgets; shown by `compare`. |

## 10. AI-Driven Feature Profile

### Verdict: Yes

The feature makes no new model call, but it changes what the model is told (system prompt, tool description, a new rejection message) and how its answer is judged. The check itself is plain code with no model in it, so its golden data is input and required decision, testable offline.

| Field | Value |
|---|---|
| AI surface kind | agent (tool-calling loop) |
| Provider / model | the selected profile's; provider-neutral change |
| Mode | single question, multi-step |
| Token / cost class | about 90 more input tokens per turn; one more turn per rejection |
| Untrusted content | the model's `answer` and `caveats`, now parsed |
| Tool calling | yes; five tools, unchanged set |
| Destructive actions | none |
| Data classification | synthetic |

Artifacts: `prompt.md` (exact prompt, tool-description and rejection text), `golden-data.md` and `golden-data.json` (24 cases at the spec, 26 since the review fix round: 5 happy, 7 edge, 8 negative, 3 adversarial, 1 regression; 15 accept, 9 reject; no reference outputs, since nothing is scored by taste). Verify needs a real-model run by the user (definition of done, `phases.verify` item 3). The eval plan decides whether anything beyond §6 is worth scoring.

## 11. Security Challenge & Callouts

### 11a. Traditional

| Category | Status | Notes |
|----------|--------|-------|
| Sensitive data | No Concern | Synthetic data; no key or environment variable is read. |
| New attack surface | Callout | SC-003 |
| AuthN / AuthZ | N/A | Local single-user command line. |
| External dependencies | No Concern | None. |
| Compliance | N/A | |
| Operational / abuse | No Concern | Rejections are bounded by existing budgets. |

### 11b. AI / LLM

| Category | Status | Notes |
|----------|--------|-------|
| Direct prompt injection | No Concern | The question reaches the model as before; the check follows no text. |
| Indirect prompt injection | No Concern | Query results are compared as numbers only. |
| Insecure output handling | Callout | SC-001 |
| Sensitive data in prompts | No Concern | |
| Excessive agency / tool design | N/A | No new tool or permission. |
| Token / cost amplification | No Concern | At most `max_submit_attempts` rejections per run. |
| Supply chain | N/A | |
| Hallucination / overreliance | Callout | SC-002 |
| Model / prompt theft | N/A | The prompt is in the repository. |

### 11c. Callouts Table

| # | Category | Severity Hint | Concern | Why | Suggested Direction | For `security` |
|---|----------|---------------|---------|-----|---------------------|:--------------:|
| SC-001 | LLM02 Output handling | Low | Pieces of the model's answer are echoed into the rejection message, the trace and, through `failure_reason`, the scorecard that `compare` prints. | Model text could carry control characters or instructions back into its own context or a terminal. | R-006: echo only the matched figure text (digits, separators, unit), at most 5, each cut to 24 characters. `compare` already cleans what it prints. | Yes |
| SC-002 | LLM09 Overreliance | Low | "Checked" may be read as "correct". The check proves a cited query returned each figure, nothing more; words, lucky matches and `SELECT <literal>` pass. | A reader may trust the explanation more than the check supports. | README and `answer_checks` name the check for what it proves; GD-030 and GD-031 keep the limits visible. | Yes |
| SC-003 | Input handling | Low | The harness now runs pattern matching over model-written text of any length. | A slow pattern on a long or odd answer would hang the run. | R-006: linear-time matching, never raises; GD-032. | Yes |

Spec does not block on these. `progress.yaml` notes the security review is offered before plan.

## 12. Open Questions

### Blocking

None.

### Non-blocking (the user's call)

Design can proceed on the recommended answers. Each is worded so "yes" accepts the recommendation.

| # | Question | Recommended |
|---|----------|-------------|
| Q-A | Should a figure the model worked out in its head from cited results (a difference, a share, a percent change) be rejected like a made-up one, so it must be computed with `run_sql`? (Consistent with prompt rule 3; the alternative, trying sums and ratios of cells, lets almost any figure match.) | Yes |
| Q-B | Should the check be a hard gate from the start: it rejects and counts toward the submit budget of 3? (The definition of done says "sent back". A warning on an accepted answer never reaches the model, because the run ends on acceptance. Middle option if you prefer: reject, but never on the last allowed attempt.) | Yes |
| Q-C | Should scorecards keep `graded_on: "headline_value"` and record the new check in `setup.answer_checks`, with `compare` showing a notice and still comparing old with new? (Changing `graded_on` would make `compare` refuse every before/after pair, including the one that measures this feature.) | Yes |
| Q-D | Should `caveats` be checked by the same rule as `answer`? (Otherwise a rejected figure can simply move there; `ask` prints both.) | Yes |
| Q-E | Should the rule be stated up front in the system prompt and the `submit_answer` description (`prompt.md`), accepting that this changes the prompt for every question and provider? (Without it the model learns the rule only by being rejected.) | Yes |

### Resolved (moderate autonomy)

| # | Question | Answer | Lands in |
|---|----------|--------|----------|
| Q1 | Which written forms are figures | Digits with separators, decimals, `%`/`percent`, currency signs, `k`/`m`/`bn`/`thousand`/`million`/`billion`, minus sign; each end of a range. Words are not | R-001 |
| Q2 | Dates, years, ids, list numbering, "top 3" | One predictable skip list: plain whole numbers up to 100, plain years 1900 to 2100, digit dates, anything touching a letter, `_` or `#`, anything in backticks | R-002 |
| Q3 | A plain id such as "order 1042" | Checked like any figure; it passes when the cited result holds it. Accepted limit | R-002, §9 |
| Q4 | Tolerance | The headline's 0.5%, or equal after rounding the result to the digits written | R-003 |
| Q5 | Sign ("a drop of 35.75%" against -35.75) | Sizes are compared; sign is ignored, as `compare = "abs"` does in `golden.toml:34` | R-003 |
| Q6 | "35.75%" against 0.3575 or 35.75 | Both forms tried | R-003 |
| Q7 | Which cells, and truncated results | Any numeric cell of any cited query's stored rows. No special case for `truncated`: the stored rows include every row the model saw | R-003, C4 |
| Q8 | Numbers restating the question, SQL literals, row counts | Not treated specially beyond Q2; deferred | §5 |
| Q9 | What the rejection says | The figures as written (up to 5), the cited ids, four ways to fix it | R-006, `prompt.md` |
| Q10 | Submit budget | Shared with today's rejections; headline and figures in one rejection so one bad answer costs one attempt | R-006 |
| Q11 | An `answer` or `caveats` of the wrong type | Checked in its text form; never an exception | R-006 |
| Q12 | `schema_version` | Stays 1: fields are added, none changes meaning | R-008 |
| Q13 | Real-model run in verify | Required (the feature changes what the model sees and how its answer is judged); protocol and 0-false-rejection target in §6 | §6, R-010 |
| Q14 | Reference outputs in the golden data | None: the cases are inputs with a required decision, written from real warehouse results | `golden-data.md` |

### Completeness

Problem, user, metrics with numbers and method, testable criteria for all ten requirements, scope with out-of-scope and deferred lists, impact with citations, AI profile with `prompt.md` and golden data, and security triage are all present. Not covered by choice: where the check lives (`checks.py` or a new module) and the exact matching code (design).
