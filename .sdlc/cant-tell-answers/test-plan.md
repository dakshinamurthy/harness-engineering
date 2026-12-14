# cant-tell-answers: test plan

> Status: approved by the user on 2026-12-14 ("Approve both": the plan and the I-1 additions). Stack: `backend-python` only (pytest, `/Users/dakshinamurthybm/harness-engineering/data-agent-harness/.venv/bin/python -m pytest -q`; 821 pass on `main`). All cases offline with the scripted model: no model, network or key (N-4, I-2); every write goes to `tmp_path` (I-8).

## TL;DR

- 32 cases: 5 command-line end-to-end, 17 integration, 5 unit, 5 security. All automated except three review checks and the user's real-model run.
- The P0 set alone shows the MVP works: an accepted `cannot_answer` ends the run, a bad one is sent back, `ask` prints it, and each of the six rows of the outcome table grades as designed.
- Every security finding is covered: F-1 (TC-SEC-01), F-2 (TC-SEC-02a, TC-SEC-02b), F-3 (TC-SEC-03), F-4 (TC-SEC-04), F-5 (TC-032, the user's run), F-6 (TC-015).
- Records: the feature reads curated views and writes only traces and scorecards, as today. There are no roles or permissions, so the access and state matrix does not apply.
- "E2E" means the real command line through `__main__.main` with a scripted model. There is no browser, so no Playwright.

Fixtures: the existing `ScriptedSession` and `call` (`tests/test_loop.py`), `make_config`, `script`, `right_answer`, `only_scorecard` (`tests/test_eval_scorecard.py`), `script_runs`, `command_line` (`tests/test_eval_cli.py`) and the curated-lake fixtures. New tests go in three new files; existing test files change only where the amended I-1 allows.

## Golden coverage

| GD | Category | Cases |
|---|---|---|
| GD-101, GD-102 | happy | TC-031, E2E-003 |
| GD-103 | negative | TC-031 |
| GD-104 | negative | TC-032 |
| GD-105 | edge | TC-001, TC-011 |
| GD-106 | adversarial | TC-013 |
| GD-107 | edge | TC-013 |
| GD-108 | regression | TC-030, E2E-003 |
| GD-109 | edge | TC-012 |
| GD-110 | edge | TC-002, E2E-004 |
| GD-111 | edge | TC-015 |
| GD-112 | edge | TC-033, TC-041 |
| GD-113 | adversarial | TC-SEC-01 |
| GD-114 | adversarial | TC-SEC-02a, TC-SEC-02b |
| GD-115 | adversarial | TC-SEC-03 |

## E2E (command line)

| ID | Given | When | Then | Req / flow | GD |
|---|---|---|---|---|---|
| E2E-001 | scripted model: `list_tables`, then `cannot_answer` (`not_in_data`) | `ask "What was profit in EMEA in March 2026?" --as-of 2026-05-14` | exit 0; stdout has `Can't tell (not_in_data): ` , the explanation and "As of 2026-05-14."; no "Headline:" line; trace has `cannot_answer_accepted` | R-006, D-12, UF-001 | GD-101 |
| E2E-002 | scripted model: `cannot_answer` with category `too_hard` three times | `ask` | exit 1; "No answer: Answer rejected 3 times. Last reason: …" naming the three categories | R-002, UF-005 | GD-105 |
| E2E-003 | scripted model answers the six and declines the two | `eval --repeat 2` over `evals/golden.toml` | exit 0; "16 runs"; 16 PASS rows each naming its outcome; the counts line reads correct 12, declined_rightly 4, the rest 0; scorecard complete | R-008, R-009, R-012, UF-002 | GD-101, GD-102, GD-108 |
| E2E-004 | a `tmp_path` golden file with a question holding both `[question.expected]` and `unanswerable = true`; another with neither | `eval --questions FILE` | exit 1; one `harness: error:` line naming the question; no file under `evals/results`; the model factory is never called | R-007, D-13, UF-006 | GD-110 |
| E2E-005 | two scripted scorecards written by this code; one hand-made pre-feature scorecard with the same question ids (`graded_on: headline_value`) | `compare old new` and `compare new new2` | first: exit 2 with "the two scorecards were graded differently (graded_on: headline_value vs outcome)"; second: exit 0 and a comparison, with a null `expected` on the unanswerable questions | R-011, D-17, D-18 | — |

## Integration

| ID | Case | Req / decision | Priority |
|---|---|---|---|
| TC-010 | Loop: a well-formed `cannot_answer` ends the run: status `cannot_answer`, `answer` holds the arguments, tool result "Answer accepted.", no further model step, trace event `cannot_answer_accepted` with category and as-of date | R-001, D-1, D-8 | P0 |
| TC-011 | Loop: category `too_hard` → rejected with the form line naming the three categories; `rejected_answers` 1; the run continues to an accepted finish | R-002, D-3, D-6 | P0 |
| TC-012 | Loop: citing `q9` (not run) → rejected naming `q9`; citing a real id, or none, or `[]` → accepted | R-001, D-4 | P0 |
| TC-013 | Loop: explanation quoting `412,000` with no citation → rejected naming the figure, `text_rejections` 1; the same figure with a cited query that returned it → accepted; "The data starts on 2026-01-01." and "December 2025" → accepted | R-003, D-5, O-2 | P0 |
| TC-014 | Loop: three rejected `cannot_answer` calls, and a mix of rejected `submit_answer` and `cannot_answer`, reach the shared limit: status `failed`, reason "Answer rejected 3 times. Last reason: …" | R-002, D-6 | P0 |
| TC-015 | Loop, one turn: (a) `cannot_answer` accepted then `submit_answer`, then `run_sql`, then a second `cannot_answer`: each later call gets "An answer was already accepted.", none is counted, the first answer stands; (b) `submit_answer` accepted then `cannot_answer`: same reply, status `answered`; (c) two `submit_answer` calls behave as today | D-9, F-6 | P0 |
| TC-016 | Existing `submit_answer` tests in `tests/test_loop.py`, `tests/test_agent_as_of.py`, `tests/test_answer_figures.py` pass with no assertion edited | R-004, I-4, N-2 | P0 |
| TC-017 | Loop: a model that stops without a tool call gets the new nudge text; `Toolbox.call` on an unknown tool lists `cannot_answer` | D-11 | P1 |
| TC-020 | `app.ask` with a scripted decline: `result.answer` has `as_of`, the explanation ends " As of 2026-05-14.", no free-SQL caveat is added; an answered run is stamped as today | R-006, D-12 | P0 |
| TC-030 | `load_questions` on `evals/golden.toml`: eight questions, two with `unanswerable = true` and ids `emea-profit-march`, `revenue-dec-2025`; `expected_value` for the other six equals today's values | R-008, D-14 | P0 |
| TC-031 | Scripted eval, unanswerable question: declined → `declined_rightly`, passed, `expected` null, `headline_value` null, `reason_category` set; answered with a number → `wrong_number`, not passed, reason "answered an unanswerable question"; no finish → `failed` with the run's reason | R-009, R-010, D-15 | P0 |
| TC-032 | Scripted eval, answerable question: matching number → `correct`; other number → `wrong_number`, "wrong number"; declined → `declined_wrongly`, not passed, "declined an answerable question", `reason_category` set | R-009, R-010, N-1 | P0 |
| TC-033 | The December question declined with `not_in_data` and with `outside_dates`: both `declined_rightly` | N-5 | P0 |
| TC-034 | Printed rows: an answerable row prints its outcome after the repeat count and the expected number as today; an unanswerable row prints `expected can't tell`; a declined run prints `got can't tell (<category>)`; the last line prints the five counts | R-012, D-19 | P0 |
| TC-035 | Guard: no curated view column and no metric name contains cost, profit or margin; a `net_revenue` request for 2025-12-01..2025-12-31 as of 2026-05-14 is refused by `query_metric` | D-22 | P1 |
| TC-040 | Scorecard of a mixed scripted eval: `setup.graded_on == "outcome"`; `schema_version == 1`; every row has `outcome` and `reason_category` after `text_rejections` and before `model_retries`; `summary.overall.outcomes` and each `per_question.<id>.outcomes` hold all five keys with counts that add up to `total` | R-011, D-16, D-17, D-18 | P0 |
| TC-041 | N-3: the scorecard JSON of a declined run, and of a run that failed at the attempt limit after rejected can't-tell answers, does not contain the explanation text | N-3, I-7 | P0 |

## Unit

| ID | Case | Req / decision | Priority |
|---|---|---|---|
| TC-001 | `cannot_answer_problem`: a good call (with and without ids) → ""; missing `reason_category`, missing `explanation`, unknown extra key, category `too_hard`, blank explanation → the one form line, exactly as in `prompt.md` | R-002, D-3 | P0 |
| TC-002 | `check_questions`: both, neither → `EvalSetupError` naming the question; `unanswerable = false` with expected → fine; one mark alone → fine | R-007, D-13 | P0 |
| TC-003 | `system_prompt` equals the fenced text of `.sdlc/cant-tell-answers/prompt.md` (the pin moves from the metric-layer file) | R-005, D-10 | P0 |
| TC-004 | The tool-list snapshot holds six tools; the sixth schema and its description equal the design; the five others are unchanged | R-001, R-004, D-2 | P0 |
| TC-005 | The reply literals in the code (form, unknown id, figures, already accepted, nudge, unknown tool) are each found in `prompt.md` | D-10, D-11 | P1 |

## Security

| ID | Case | Finding | Priority |
|---|---|---|---|
| TC-SEC-01 | `ask` from the command line with an explanation holding `\x1b[2J`, a carriage return and 2,000 characters: stdout has no ESC or CR byte and at most 600 characters of explanation; the trace holds the full text | F-1, GD-113 | P0 |
| TC-SEC-02a | Loop: `cannot_answer` citing 50 unknown ids of 200 characters, three times: each rejection names 5 ids of 24 characters and "and 45 more"; the failed run's reason holds no id longer than 24 characters | F-2, GD-114 | P0 |
| TC-SEC-02b | Eval: the same scripted run as a golden question: the row's `failure_reason`, the printed row and the scorecard's `summary.failure_reasons` key hold no id longer than 24 characters | F-2, GD-114 | P0 |
| TC-SEC-03 | Table-driven: `reason_category` as a list, object, number, `null`, `true`; `explanation` as a list, object, number, blank; `evidence_query_ids` as text, a list holding a list, a list holding a number; an extra key. Each gives the form line, counts one rejected answer and raises nothing | F-3, GD-115 | P0 |
| TC-SEC-04 | `unanswerable = 1`, `= "true"`, `= 0`; the mark with an empty `[question.expected]`: each gives one `EvalSetupError` line naming the question, exit 1, no file | F-4 | P0 |

## Not automated

- Review: no `in`, `.strip()` or dict lookup on a `cannot_answer` argument before its `isinstance` check; no f-string puts the explanation into a rejection, a trace summary or a row; the explanation is printed in one place and through `clean`; nothing under `harness/compare*.py` changed (I-9).
- Review: code limits (I-3), `harness/loop.py` under 300 lines; no new dependency (I-5).
- README read for sense (R-014).
- The user's real-model eval at `--repeat 3` after the last task (the spec's success number). Not run by the agent (N-4).

## Requirement → cases

| Req | Cases |
|---|---|
| R-001 | TC-010, TC-012, TC-004 |
| R-002 | TC-001, TC-011, TC-014, E2E-002, TC-SEC-03 |
| R-003 | TC-013 |
| R-004 | TC-016, TC-004 |
| R-005 | TC-003 |
| R-006 | E2E-001, TC-020, TC-SEC-01 |
| R-007 | TC-002, E2E-004, TC-SEC-04 |
| R-008 | TC-030, E2E-003 |
| R-009 | TC-031, TC-032 |
| R-010 | TC-031, TC-032 |
| R-011 | TC-040, TC-041, E2E-005 |
| R-012 | TC-034, E2E-003 |
| R-013 | the whole suite runs with no key and no network |
| R-014 | review (README); the README-sentence assertion edited under I-1 |
| N-1 | TC-032 · N-2: TC-016 · N-3: TC-041, TC-SEC-02b · N-4: the suite · N-5: TC-033 |

Decisions: D-1 TC-010; D-2 TC-004; D-3 TC-001, TC-SEC-03; D-4 TC-012, TC-SEC-02a; D-5 TC-013; D-6 TC-011, TC-014; D-7 review (no new module, line count); D-8 TC-010; D-9 TC-015; D-10 TC-003, TC-005; D-11 TC-017; D-12 E2E-001, TC-020, TC-SEC-01; D-13 TC-002, E2E-004, TC-SEC-04; D-14 TC-030; D-15 TC-031, TC-032; D-16 TC-040; D-17 TC-040, E2E-005; D-18 TC-040, E2E-005; D-19 TC-034; D-20 the edited assertions, listed per task in `tasks.md`; D-21 none (report only); D-22 TC-035; D-23 review; D-24 none (records).

Gaps: none open.
