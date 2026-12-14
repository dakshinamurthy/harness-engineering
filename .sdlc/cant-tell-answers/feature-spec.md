# Feature spec: cant-tell-answers

> Status: approved by the user on 2026-12-11 ("Yes, approve"). Work type: **enhancement** (confirmed by the user on 2026-12-11, "Yes, proceed"). AI-driven: **yes** (the prompt, the tools and the grading change).
> Request: "start the spec for 'I can't tell' answers" (user, 2026-12-11). Source: `docs/agent-brief.md` sections 1, 2, 5 and 8, accepted by the user on 2026-12-09.
> Answers Q-A to Q-F accepted as recommended ("Yes, proceed"), Q-G to Q-J accepted as recommended ("Yes, write them"), both on 2026-12-11.

## TL;DR

The agent gets a second way to finish: `cannot_answer`, with a reason from a short fixed list and one or two plain sentences. `submit_answer` keeps every rule it has. Evals gain two questions the data cannot answer, and every run is given one of five outcomes, so a confident wrong number is counted apart from an honest "I can't tell" and from a failed run.

```mermaid
flowchart LR
    Q[question] --> A[agent]
    A -->|the data answers it| S[submit_answer: number + evidence]
    A -->|the data cannot answer it| C[cannot_answer: reason category + sentences]
    S --> G[grading]
    C --> G
    G --> O1[correct]
    G --> O2[wrong number]
    G --> O3[declined rightly]
    G --> O4[declined wrongly]
    A -. no accepted finish .-> O5[failed]
    C -. sentences quote a figure no query returned .-> R[sent back to the model] --> A
```

*Caption: the two ways to finish, the five outcomes, and the one error path back to the model.*

## 1. Why

The brief says the worst outcome is a confident wrong number, worse than "I can't tell" (`docs/agent-brief.md:9`), and that when the data isn't there the agent must say so and never report 0 or an estimate (`docs/agent-brief.md:43`). Today the agent cannot do that: `submit_answer` requires a number (`harness/tools.py:55-66`), and the prompt tells it to always finish with one (`harness/loop.py:30`). The evals cannot see the difference either: anything that is not a matching number is "not passed" (`harness/evals.py:110-126`).

**Users.** The analyst who asks one question and repeats the answer unchecked (every question); the person building the harness, who reads scorecards to compare models (every eval run).

**Business justification: Adequate.** It follows from the accepted brief. Challenged: no real-model run has yet shown the agent inventing a number for an unanswerable question; the user accepted building it anyway ("Yes, proceed"). The two new golden questions are the evidence this feature produces.

**Success, measured by the user's real-model run at `--repeat 3` after the build (scorecard):** 0 of 6 runs on the two unanswerable questions report a number; at most 1 of 18 runs on the six answerable questions is declined wrongly.

## 2. What the code does today

| # | Today | Source |
|---|---|---|
| 1 | `submit_answer` is the only finishing tool; `headline_value` is required and must be a number. | `harness/tools.py:21`, `:55-66`; `harness/loop.py:214-220` |
| 2 | A run ends "answered" or "failed"; only `submit_answer` is routed to the finish. | `harness/loop.py:48`, `:91`, `:124` |
| 3 | The prompt says "Finish by calling submit_answer". | `harness/loop.py:23-36`, pinned by `tests/test_loop.py` to `.sdlc/metric-layer/prompt.md` |
| 4 | Every golden question must have `[question.expected]`; a pass is a matching headline number; otherwise the failure reason is the run's reason or "wrong number". | `harness/evals.py:66-126` |
| 5 | The printed row formats `expected` as a number. | `harness/evals.py:129-133` |
| 6 | A row holds `passed` and `failure_reason`; the summary counts passes and failure reasons. The setup records `graded_on: headline_value`. | `harness/scorecard.py:22-43`, `:69`, `:100-116` |
| 7 | `compare` refuses two scorecards with different `graded_on`, and shows failure reasons per question. | `harness/compare.py:18-20` |
| 8 | `ask` stamps the as-of date only on an "answered" run. | `harness/app.py:40-41` |
| 9 | `query_metric` refuses a date before the data starts or after the as-of date, in one line. | `harness/metric_query.py:209` |
| 10 | A model's own refusal (`stop == "refusal"`) fails the run. | `harness/loop.py:87-88` |

## 3. Requirements (all P0)

| ID | Requirement | Given / when / then |
|---|---|---|
| R-001 | **cannot_answer tool.** A second finishing tool with `reason_category` (one of `not_in_data`, `outside_dates`, `out_of_scope`), `explanation` (one or two plain sentences) and optional `evidence_query_ids`. | **Given** a call with a listed category and a text explanation, **when** the loop handles it, **then** the run ends with status `cannot_answer` and no further model call. |
| R-002 | **Form checks.** An unknown category, a missing field or a non-text explanation is sent back to the model in one line naming the allowed categories; it counts as a rejected answer against the existing submit-attempt limit. | **Given** category `too_hard`, **then** the call is rejected, the reason lists the three categories, and the run continues. |
| R-003 | **Figures in the explanation.** The existing figure check applies to `explanation`: a figure no cited query returned is sent back. Dates and years are treated as the check treats them today. | **Given** an explanation quoting `412,000` with no cited query, **then** it is rejected, naming the figure. **Given** "The data starts on 2026-01-01", **then** it is accepted. |
| R-004 | **submit_answer unchanged.** Its schema, its headline rule, its evidence and text checks and its messages do not change. | **Given** the existing submit tests, **then** all pass with no assertion edited. |
| R-005 | **Prompt.** The system prompt (see `prompt.md`) says when to finish with `cannot_answer` and that 0 or an estimate is never an answer to missing data. | The prompt test pins the new text to this feature's `prompt.md`. |
| R-006 | **ask.** `harness ask` prints a can't-tell answer as a valid answer: its category, its explanation and the as-of date; exit code as for an accepted answer. | **Given** a scripted run finishing with `cannot_answer`, **when** `ask` runs, **then** the three are printed and the exit code is that of an answered run. |
| R-007 | **Unanswerable golden questions.** A golden question may be marked as one the data cannot answer, in place of `[question.expected]`. A question with both, or neither, stops the eval in one line before any scorecard is written. | **Given** a question with both, **when** `eval` starts, **then** one error line naming the question, exit 1, no file. |
| R-008 | **Two new questions.** `evals/golden.toml` gains "What was profit in EMEA in March 2026?" and "What was total net revenue in December 2025?", both as of 2026-05-14 and both marked unanswerable. | **Given** the file, **then** eight questions load, two of them unanswerable. |
| R-009 | **Five outcomes.** Every row has `outcome`: `correct` (answerable, number matches), `wrong_number` (a number that does not match, or any number for an unanswerable question), `declined_rightly` (unanswerable, finished with `cannot_answer`), `declined_wrongly` (answerable, finished with `cannot_answer`), `failed` (no accepted finish). `passed` is true for `correct` and `declined_rightly` only. | **Given** scripted runs of each kind, **then** each row carries the outcome and `passed` named here. |
| R-010 | **Failure reasons.** A `declined_wrongly` row has failure reason "declined an answerable question"; a number for an unanswerable question has "answered an unanswerable question"; the others keep today's reasons. | **Given** those rows, **then** those reasons, and `compare` shows them with no change to `compare`. |
| R-011 | **Scorecard.** The row also records `reason_category` (empty unless the run finished with `cannot_answer`). The summary counts each outcome overall and per question. `graded_on` changes to a value that says outcomes are graded, so `compare` refuses an old file against a new one. The explanation text is not stored. | **Given** a finished eval, **then** the file holds the five counts, and comparing it with a pre-feature scorecard prints the existing "graded differently" refusal. |
| R-012 | **Printed rows.** An eval row for an unanswerable question prints without an expected number, and every row prints its outcome. | **Given** a declined row, **then** the line prints and names the outcome. |
| R-013 | **Offline proof.** New tests cover R-001 to R-012 with the scripted model, no network and no key. | `pytest` green with no key set. |
| R-014 | **README.** The eval and tools sections describe `cannot_answer`, the unanswerable mark and the five outcomes. | The README names all three. |

## 4. Must not

| ID | Rule | How it is checked |
|---|---|---|
| N-1 | A can't-tell answer never passes an answerable question. | Test: `declined_wrongly` has `passed` false. |
| N-2 | `submit_answer` keeps its number and evidence rules; no existing assertion is weakened or removed, except as invariant I-1 of `goal-contract.yaml` allows. | Diff of `tests/`: existing assertions unchanged except the kinds of edit I-1 names, each moved to its new value and none deleted or loosened. |
| N-3 | The scorecard stores the reason category, never the model's sentences. | Test: the scorecard JSON of a declined run does not contain the explanation text. |
| N-4 | No model call by the agent building this, and no test that needs a model, a server or a key. | Suite runs with no key set and no network. |
| N-5 | The reason category is not graded (Q-G): declining an unanswerable question passes whatever listed category it gives. | Test: both `not_in_data` and `outside_dates` pass the December 2025 question. |

## 5. Impact on existing behaviour

All intentional; none is a conflict.

| Change | Where | Effect |
|---|---|---|
| A third run status | `harness/loop.py:48`, `:91` | Code that tests `status == "answered"` (`harness/app.py:40`, `harness/evals.py:110`) must handle the new status. |
| A question without `[question.expected]` | `harness/evals.py:66-80` | `expected_value` is not computed for it; `RunRow.expected` may be empty. |
| `graded_on` changes | `harness/scorecard.py:69`, `harness/compare.py:18` | Scorecards from before this feature cannot be compared with later ones. The user has no baseline yet, so none is lost. |
| The prompt pin moves | `tests/test_loop.py` | It pins `.sdlc/cant-tell-answers/prompt.md`. |
| The tool list grows to six | `harness/tools.py:28`, tests that pin the specs | The pinned list is updated. |
| A model's own refusal | `harness/loop.py:87` | Unchanged: still a failed run, not a can't-tell answer. |

Whether `schema_version` stays 1 (new row fields with defaults, as `text_rejections` did) is a design decision.

## 6. Out of scope, and deferred

**Out of scope:** any change to `submit_answer`; any change to `compare`; the metric layer; the lake.

**Deferred:**
- A name as the headline, and grading of causes and caveats (brief section 8).
- False-premise questions ("why did it rise?" when it fell): a normal answer with a number, so no new tool is needed.
- The harness checking the claim itself (for example, proving a date is outside the data before accepting `outside_dates`).
- Grading the reason category.
- A golden question for `out_of_scope` (a forecast or advice).

## 7. Answers (user, 2026-12-11)

| # | Question | Answer |
|---|---|---|
| Q-A | How does the agent say it can't tell? | A second finishing tool, `cannot_answer`. |
| Q-B | What must it contain? | A category from a fixed list plus one or two sentences; the figure check applies. |
| Q-C | How is dodging stopped? | By grading: `declined_wrongly` does not pass. No gate. |
| Q-D | How is it scored? | Pass or fail stays; five outcomes are added and counted. |
| Q-E | Which new golden questions? | Profit in EMEA in March 2026; net revenue in December 2025. |
| Q-F | What stays out? | Names as headlines, graded causes and caveats, false-premise questions. |
| Q-G | Is the category graded? | No; it is recorded. |
| Q-H | What does `ask` do? | Prints it as a valid answer with its reason. |
| Q-I | Success number? | 0 of 6 unanswerable runs give a number; at most 1 of 18 answerable runs declined wrongly. |
| Q-J | Must-nots? | N-1 to N-4 above. |

## 8. Terms

One term per concept: **can't-tell answer** (a run finished with `cannot_answer`); **reason category** (the fixed-list value); **explanation** (its sentences); **unanswerable question** (a golden question marked as one the data cannot answer); **outcome** (one of the five). "Refusal" stays reserved for the model's own safety stop and for a refused `query_metric` request.

## 9. AI-driven profile

- Surface: the agent's system prompt and tool list (one new tool); graded by the existing eval harness with rule-based grading, no judge model.
- Provider: whichever profile is chosen (`gemini`, `claude`, `local`).
- Prompt: `prompt.md`. Golden data: `golden-data.md`, `golden-data.json`.
- Real-model check: by the user, after the build (definition of done, verify).

## 10. Security callouts (for `security`)

| ID | Category | Severity hint | Callout | Direction |
|---|---|---|---|---|
| SC-001 | Model text reaching files | Low | The explanation is model-written text. | Keep it out of the scorecard (N-3); the trace already holds answers and stays local. |
| SC-002 | Excessive agency / evasion | Low | `cannot_answer` is a cheap way out of a hard question. | Graded as `declined_wrongly` (N-1); watch the count in the real run. |

Other categories (injection, access control, secrets, dependencies, network): no concern; no new input source, dependency, file path or network call.

## 11. Risks and open questions

| # | Item | Blocks design? |
|---|---|---|
| O-1 | Reference answers for the two new questions, in the user's words, are not yet given (`golden-data.md`). The output contract (finish with `cannot_answer`) is concrete without them. | No |
| O-2 | Whether the existing figure check reads "December 2025" or "2026-01-01" as a figure; design confirms against `harness/answer_figures.py` and R-003's second case. | No |
| O-3 | Gemini refused the last real run with a 400 before any tool call; if the cause is a tool schema, a sixth tool may meet the same refusal. Checked offline in design. | No |

## 12. Completeness

| Area | Score |
|---|---|
| Problem and users | 2/2 |
| Requirements with given/when/then | 2/2 |
| Scope, out of scope, deferred | 2/2 |
| Success metric with number and method | 2/2 |
| Impact on existing behaviour, cited | 2/2 |
| Must-nots with checks | 2/2 |
| Golden data | 1/2 (reference wording open, O-1) |
| **Total** | **13/14** |
