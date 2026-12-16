# Feature spec: pydantic-agent

> Status: approved by the user on 2026-12-16 ("Approve"), with the shared definition of done. Work type: **new feature** (a second implementation beside the first). AI-driven: **yes**, but the prompt, the tool text and the grading are reused unchanged.
> Request: "Can we build a second version of our data analysis agent in pydanticAI in a separate folder" (user, 2026-12-16).
> Answers Q-A to Q-C chosen by the user on 2026-12-16; the proposed scope accepted with "Yes, write them" on 2026-12-16.

## TL;DR

A new package `pydantic_agent/` sits beside `harness/` and answers the same questions from the same data. PydanticAI runs the step loop, the model calls, the tool schemas and the retries. Everything that touches data or judges an answer is imported from `harness/` and is not rewritten. Both versions run the same golden questions and write the same scorecard, so `harness compare` can put them side by side.

```mermaid
flowchart LR
    Q[question] --> P[pydantic_agent: PydanticAI agent]
    P -->|six tools| T[harness: lake, metric layer, SQL runner, guardrail, lints, result checks]
    T --> P
    P -->|submit_answer or cannot_answer| G[harness: answer gate checks]
    G -->|accepted| A[answer, or can't-tell answer]
    G -. rejected, reason sent back .-> P
    P -. limits reached or model unavailable .-> F[failed run]
    A --> S[same scorecard format]
    F --> S
```

*Caption: the new package owns only the box on the left; the data tools and the gate are the existing harness code. The dotted lines are the error paths.*

## 1. Why

The user is learning harness engineering and has written the loop by hand (`harness/loop.py`, 290 lines; `harness/models/`; `harness/model_retry.py`). The open question is what a framework does for you and what it hides, on the same task. Building the same agent in PydanticAI with everything else held equal answers that with code and with scorecards.

**Users.** The person building the harness (every run and every comparison).

**Business justification: Adequate.** It is a learning goal the user set. Challenged: the work adds a dependency and a second code path to keep in step. Accepted by the user on those terms; the reuse choice (Q-B) keeps the second path small.

**Success, measured offline after the build:** for each of the five outcomes, the same scripted model replies give the same outcome in both versions (5 of 5). The README states the lines of code each version needs for the loop, the model sessions and the retries.

**Success, measured by the user's real-model run (not a merge condition unless the user says so):** both versions at `--repeat 3` on the same model write scorecards that `harness compare` accepts.

## 2. What the code does today

| # | Today | Source |
|---|---|---|
| 1 | `ask` wires one question: curated file, metrics, trace, connection, model session, toolbox, loop. | `harness/app.py:19-40` |
| 2 | The loop runs up to `max_steps` (20) model turns, stops at `max_tool_errors` (6) failed tool calls and `max_submit_attempts` (3) rejected finishes, and nudges a turn with no tool call. | `harness/loop.py:73-120`; `harness.toml:11-14` |
| 3 | The answer gate (form, headline is a number, cited ids exist, headline within tolerance of a cited value, other figures backed) is written as private methods of the loop class. | `harness/loop.py:160-279` |
| 4 | Six tools are described in `TOOL_SPECS`; `Toolbox.call` runs the four data tools and stores each result under a query id. | `harness/tools.py:34`, `:131-201` |
| 5 | A model session is one of two hand-written providers behind `open_session`. | `harness/models/__init__.py:81-87` |
| 6 | A temporary model error (429 or 5xx) is retried on a schedule. | `harness/model_retry.py:10-52` |
| 7 | The eval run grades each question by calling the harness's own `ask`. | `harness/evals.py:142-228` |
| 8 | Model profiles (`claude`, `sonnet`, `local`, `gemini`) and the limits are read from `harness.toml`. | `harness/config.py`; `harness.toml:11-55` |

## 3. Requirements (all P0)

| ID | Requirement | Given / when / then |
|---|---|---|
| R-001 | **Package and command.** `pydantic_agent/` is a package beside `harness/` with `python -m pydantic_agent ask "question" [--as-of DATE]` and `eval [--repeat N] [--only ID]`, and the same `--model` flag. | **Given** the offline test model and a curated file, **when** `ask` runs, **then** it prints the answer, the as-of date and the trace path, with the exit code the first version gives. |
| R-002 | **Same six tools.** `list_tables`, `describe_table`, `query_metric`, `run_sql`, `submit_answer` and `cannot_answer` are registered with PydanticAI, with the names, descriptions and argument schemas the model sees today. | **Given** the registered tools, **then** each name, description and argument list equals the matching entry of `harness.tools.TOOL_SPECS`. |
| R-003 | **Data tools are the harness's.** The four data tools run through `harness.tools.Toolbox`: same guardrail, timeout, row cap, lints, result checks and query ids. | **Given** `run_sql` with two statements, **then** the refusal text is the harness's and nothing runs. **Given** a query with no status filter, **then** the result carries the harness's warning. |
| R-004 | **Same prompt.** The system prompt is `harness.loop.system_prompt(metrics, as_of)`. | **Given** an as-of date, **then** the prompt text sent equals that function's result. |
| R-005 | **Same answer gate.** `submit_answer` is accepted or sent back by the same rules, with the same messages, as in the first version. | **Given** a headline no cited query returned, **then** the answer is sent back naming the figure and the run continues. **Given** a backed headline, **then** the run ends answered. |
| R-006 | **Same decline path.** `cannot_answer` is accepted or sent back by the same rules and messages. | **Given** category `too_hard`, **then** it is sent back listing the three categories. **Given** a listed category and a plain explanation, **then** the run ends with status `cannot_answer`. |
| R-007 | **Same limits.** A run stops at `max_steps` model turns, `max_tool_errors` failed tool calls or `max_submit_attempts` rejected finishes, read from `harness.toml`, each with a failure reason. | **Given** scripted replies that reject four finishes, **then** the run fails after the third with a reason that names the limit. |
| R-008 | **Same profiles.** Each profile in `harness.toml` opens the matching PydanticAI model; the key is read from the environment variable the profile names and from nowhere else. | **Given** profile `gemini` with its variable unset, **then** one error line names the variable, exit code as today, and no model object is built. |
| R-009 | **Temporary model errors.** A 429 or 5xx from the model is retried up to `max_model_retries` times; after that the run fails with a reason that says the model was unavailable. | **Given** an offline model that fails twice with 503 and then replies, **then** the run completes. **Given** one that always fails, **then** the run fails with that reason. |
| R-010 | **Trace.** Each run writes a trace file under `runs/` with the run start, each model turn, each tool call with its result, each rejection and the finish. | **Given** a scripted run of three tool calls, **then** the trace holds those events in order. |
| R-011 | **Same evals.** `eval` runs `evals/golden.toml`, grades with the harness's five outcomes and writes a scorecard in the harness's format, marked so the two versions can be told apart. | **Given** scripted runs of each kind, **then** each row has the outcome the first version gives. **Given** two scorecards, one per version, on the same questions, **then** `harness compare` prints a comparison. |
| R-012 | **Model server down.** `eval` with no model server running writes a complete scorecard of failed rows and exits 1. | **Given** profile `local` and no server, **when** `eval --repeat 2` runs, **then** 16 failed rows are written and the exit code is 1. |
| R-013 | **Parity proof.** One test feeds the same scripted model replies to both versions and compares status, answer and outcome, for each of the five outcomes. | The test passes for `correct`, `wrong_number`, `declined_rightly`, `declined_wrongly` and `failed`. |
| R-014 | **Offline proof.** New tests cover R-001 to R-013 with PydanticAI's offline test model, no network and no key. | `pytest` green with no key set and no network. |
| R-015 | **README.** A section says how to run the second version and compares the two: lines of code for the loop, sessions and retries; what the framework handles; what it hides; any behaviour that differs. | The README names all four. |

## 4. Must not

| ID | Rule | How it is checked |
|---|---|---|
| N-1 | No model API call by the agent building this, and no test that needs a model, a server, a network or a key. | Suite runs with no key set and no network. |
| N-2 | No existing test is deleted or has an assertion weakened; the 991 existing tests stay green. | Diff of `tests/`: existing files unchanged; suite green. |
| N-3 | An answer whose headline no cited query backs is never accepted. | R-005 test, and the parity test's `wrong_number` and `failed` cases. |
| N-4 | No API key in any file; no key in a trace or an error line. | Test: an error text that contains the key is written with the key removed, as today. |
| N-5 | No file under `harness/` changes unless the user approved that change at the design step. | Diff of `harness/` against `main` matches the approved list (empty unless approved). |
| N-6 | No package is installed before the user has approved the list of packages. | The install is one recorded step after the design approval. |

## 5. Impact on existing behaviour

| Change | Where | Effect |
|---|---|---|
| A new dependency: `pydantic-ai` (2.81.0 on PyPI on 2026-12-16, needs Python 3.11 or later; the project runs 3.12.7) and what it pulls in | `.venv` | Intentional. The exact packages are listed for approval at design (N-6). `pydantic` is already installed. |
| A second package in the repo | `pydantic_agent/`, `tests/` | Intentional. The suite covers both. |
| Scorecards gain a mark for the version that wrote them | scorecard `setup` | Intentional. How it is recorded, and whether `compare` shows it, is a design decision (O-3). |
| `harness/` | none planned | See O-1 and O-2: two pieces the new package needs are not importable today. |

## 6. Out of scope, and deferred

**Out of scope:** any change to the prompt, the tool descriptions, the golden questions, the metric layer or the lake; removing or replacing the first version.

**Deferred:**
- PydanticAI's own eval library (`pydantic-evals`) in place of the harness's eval run.
- Multi-turn conversation, streaming, typed result models in place of the two finishing tools.
- Tracing through Logfire or OpenTelemetry.
- A counting real-model comparison of the two versions (the user's run).

## 7. Answers (user, 2026-12-16)

| # | Question | Answer |
|---|---|---|
| Q-A | Where does it live? | A new package in this repo, beside `harness/`. |
| Q-B | How much is reused? | The data and check code is imported; only what PydanticAI replaces is written again. |
| Q-C | Same evals? | Yes: same golden questions, same five outcomes, same scorecard format. |

## 8. Terms

**first version** (the hand-written loop in `harness/`); **second version** (`pydantic_agent/`); **offline test model** (PydanticAI's model that replies from a script with no network). All other terms are the harness's own: answer gate, can't-tell answer, outcome, scorecard, as-of date.

## 9. AI-driven profile

- Surface: the same system prompt and tool list, sent through PydanticAI. No new `prompt.md`: the prompt is `harness.loop.SYSTEM_PROMPT`, unchanged (R-004).
- Golden data: `evals/golden.toml`, unchanged (8 questions, 2 unanswerable). No new golden files.
- Grading: the harness's rule-based grading; no judge model.
- Real-model check: by the user, after the build.

## 10. Security callouts (for `security`)

| ID | Category | Severity hint | Callout | Direction |
|---|---|---|---|---|
| SC-001 | Dependencies | Medium | A new third-party package with its own dependency tree is installed. | List every package and version for approval; pin the version; install only from PyPI. |
| SC-002 | Secrets | Medium | The framework builds its own HTTP clients and may log requests or read keys from its own default variables. | Pass the key explicitly from the profile's variable; confirm no key reaches a trace or error line (N-4). |
| SC-003 | Network | Low | The framework may send telemetry when an instrumentation package is configured. | Confirm from the docs that nothing is sent by default; do not configure any. |
| SC-004 | Excessive agency | Low | Tools registered through the framework could bypass the harness's guardrail if they call DuckDB directly. | Every data tool goes through `Toolbox` (R-003). |

## 11. Risks and open questions

| # | Item | Blocks design? |
|---|---|---|
| O-1 | The answer gate is private methods of the loop class (`harness/loop.py:160-279`), so it cannot be imported as it stands. Design chooses: move it to its own module in `harness/` (a change under N-5, for the user's approval), or copy it. | No; design decides |
| O-2 | The eval run calls the harness's own `ask` (`harness/evals.py:142`). Design chooses: let the eval run take the `ask` to use (a change under N-5), or write a second eval run. | No; design decides |
| O-3 | How a scorecard records which version wrote it, and whether `compare` accepts the two. | No; design decides |
| O-4 | Whether PydanticAI 2.81 can hold the three limits and the nudge exactly (R-007). Not verified: the orchestrator's knowledge of the framework is older than this release, so design reads the current docs first. If a limit cannot be matched, the nearest behaviour goes to the user. | No; design decides |
| O-5 | Whether the offline test model can raise a 503 for R-009, or that case needs a stub at the HTTP layer. | No |

## 12. Completeness

| Area | Score |
|---|---|
| Problem and users | 2/2 |
| Requirements with given/when/then | 2/2 |
| Scope, out of scope, deferred | 2/2 |
| Success metric with number and method | 2/2 |
| Impact on existing behaviour, cited | 2/2 |
| Must-nots with checks | 2/2 |
| Golden data | 2/2 (reused unchanged) |
| **Total** | **14/14** |
