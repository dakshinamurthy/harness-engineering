# Compare command

## TL;DR

- `harness compare <old> <new>` reads two scorecards and prints what changed: per question and overall, the passes (k of N on each side), average steps, input and output tokens, seconds, and the failure reasons.
- It refuses, with one line and exit code 2, a scorecard that is not `complete`, is not `schema_version` 1 or is malformed, and two scorecards that cover different questions or were graded differently.
- It reads two files and prints. It calls no model, reads no key, does not load `harness.toml`, runs no git and writes no file.
- It reports numbers and makes no claim about whether a difference is real. Samples are small (5 questions, a few repeats).
- One finding in the code changes the design: `main()` loads the config, and with it the selected profile's key rules, before it looks at the command (`harness/__main__.py:54`). `compare` must be dispatched before that (R-006).
- Size: one new module of roughly 100-150 lines, a few lines in `__main__.py`, tests, README lines. 2 open questions for the user (§12), neither blocks design.

## Feature Specification

| Field | Value |
|:------|:------|
| **Author** | BoB spec (bob-spec), from the user's definition of done and the code |
| **Date** | 2026-12-07 |
| **Status** | Ready for approval |
| **Work Type** | Enhancement: a new command over the existing scorecard format (`harness/scorecard.py`, `harness/__main__.py`) |
| **Issue** | N/A |
| **Feature Flag(s)** | N/A |
| **AI-Driven** | No |
| **Security Callouts** | 2 total, both Low. See §11. |

## 1. Problem Statement

Each eval writes a scorecard, and ADR 0001 names the scorecard as "the only input a future compare command reads" (`docs/adr/0001-scorecards-are-claimed-before-the-run.md:9`). Today, judging a harness change (a new lint, a tighter limit, another model) means opening two JSON files and reading the summaries side by side. Nothing checks that the two cover the same questions, so a baseline can be misread.

### User journey (MVP)

```mermaid
flowchart TD
    A[eval before the change: scorecard old] --> B[change the harness or the model]
    B --> C[eval after the change: scorecard new]
    C --> D["harness compare old new"]
    D --> E{both readable, complete, schema 1?}
    E -- no --> F[One line naming the file and the reason; exit 2]
    E -- yes --> G{same questions, same graded_on, same expected values?}
    G -- no --> F
    G -- yes --> H[Setup differences and notices, per-question table, overall line, failure reasons; exit 0]
```

## 2. Business Justification

### Verdict: Adequate

| Criterion | Evidence |
|-----------|----------|
| **Problem validity** | The scorecard was designed for this reader (ADR 0001). The README's "Settings worth changing" list (`README.md:78-83`) is a list of comparisons with no tool to make them. |
| **Why now** | First of four features the user ordered; the next three (explanation check, SQL lints, Claude Code provider) are each judged by comparing scorecards before and after. |
| **Alternatives considered** | (a) Read the two JSON files by hand: no check that they are comparable. (b) `diff` or `jq`: shows text changes, not k of N, and never refuses. (c) **Not raised by the user:** print a comparison at the end of `eval` against the previous scorecard. Rejected for the MVP: `eval` would have to pick "previous" itself, and the user's definition of done names two explicit files. |
| **Measurable outcome** | The next three features each record a compare output in their verify notes (§6). |

### Challenges raised

| # | Claim | Challenge | Outcome |
|---|-------|-----------|---------|
| C1 | "A baseline can be used to judge a harness change." | With 5 questions and 2-3 repeats, one flaky run moves a question from 3/3 to 2/3. A percentage or a "regressed" label would overstate that. | **Answered**: counts on both sides, no verdict words, a fixed line saying what is not claimed (R-002, R-003). Exit code does not gate (Q-A). |
| C2 | "Same `question_ids` and `graded_on` means comparable." | The setup does not record the question text, tolerance or expected SQL. `evals/golden.toml` or the warehouse can change under the same ids. | **Partly answered**: each run row carries `expected` (`harness/scorecard.py:26`), so a changed expected value is detected and refused (R-005). A changed tolerance or question wording cannot be detected from a schema 1 scorecard: **acknowledged as a limit** (§9). |
| C3 | "It needs no model and no key." | Every command goes through `load_config` first, which enforces key rules for the selected profile. | **Checked in code** (§7a #1); R-006. |

## 3. Target Users

| Persona | Need | Frequency |
|---------|------|-----------|
| Harness learner (the user) | See what a harness or model change did to the eval results, without misreading a mismatched pair | After each eval that follows a change; a few times per increment |

## 4. Requirements

### P0 - Must Have

| ID | Requirement | Acceptance Criteria |
|----|-------------|---------------------|
| R-001 | `harness compare <old> <new>` takes two scorecard file paths, reads both and prints a comparison to standard output. `<old>` is the baseline; every change is new minus old. It writes no file and exits 0 when the comparison was printed, whatever the comparison shows (Q-A). | **Given** two complete schema 1 scorecards over the same questions, **when** `harness compare old.json new.json` runs, **then** the exit code is 0, the output names both files, and no file is created or changed anywhere. |
| R-002 | Per question (in the order of old's `question_ids`) and overall, the output shows: passes as `k/N` for old and for new and the change in pass rate in percentage points; and for average steps, input tokens, output tokens and seconds, the old value, the new value and the difference. Figures are the ones in each scorecard's `summary` (`passed`, `total`, `avg_*`). No percentage is shown without its `k/N`. | **Given** old with `emea-march` 1/2 passed, avg steps 4.0, and new with 2/2, avg steps 3.0, **when** compared, **then** the `emea-march` line contains `1/2`, `2/2`, `+50` and steps `4.0`, `3.0`, `-1.0`; the overall line shows the summed counts from `summary.overall`. |
| R-003 | The output makes no statistical claim. It uses no word that judges a difference (such as "regression", "improved", "significant") and ends with one fixed line stating the number of runs per question on each side and that differences this small may be chance. | **Given** any successful comparison, **then** the last line states both repeat counts and the caution; the words "regression", "improved" and "significant" appear nowhere in the output. |
| R-004 | A token average that is `null` on a side (no run reported usage, `scorecard.py:112-117`) is shown as `n/a`, and the difference for that figure is `n/a`. It is never shown or subtracted as 0. | **Given** old with `avg_input_tokens: null` and new with `1200.0`, **then** the line shows `n/a`, `1200.0` and difference `n/a`. |
| R-005 | `compare` refuses, with one line on standard error starting `harness: error:` and exit code 2, printing no comparison, when: (a) either file is missing, is not JSON or lacks the fields the comparison reads; (b) either `status` is not `complete`; (c) either `schema_version` is not 1; (d) the two `setup.question_ids` are not the same set (order does not matter); (e) the two `setup.graded_on` differ; (f) a question's `expected` value differs between the two scorecards' runs. The line names the file, or both files, and the reason; for (d) it lists the ids found on one side only; for (f) the question and both values. No traceback in any of these cases. | **Given** a scorecard with `"status": "incomplete"`, **then** exit 2 and the message names that file and says it is from an eval that did not finish. **Given** new covering `emea-march` only and old covering five questions, **then** exit 2 and the message lists the four ids missing from new. **Given** `graded_on` `headline_value` against any other value, **then** exit 2 and both values are shown. **Given** `schema_version: 2` in one file, **then** exit 2 and the message names the file and the version. **Given** a path to a file that is not JSON, **then** exit 2, one line, no traceback. In every case standard output is empty. |
| R-006 | `compare` needs no model, no key and no usable profile. It does not load `harness.toml`, read any environment variable, open the warehouse, run git or make a network call. The global options `--config`, `--model` and `--model-id` are accepted and ignored. | **Given** no `harness.toml` in the working folder, **when** `harness compare old new` runs, **then** it succeeds. **Given** a `harness.toml` whose default profile names a key variable that is unset (today's `ConfigError`, `harness/config.py:126-127`), **then** it succeeds. **Given** a test that makes `load_config`, `subprocess.run` and `os.environ.get` raise, **then** it still succeeds. |
| R-007 | Setup differences are shown before the table and never stop the comparison. Profile fields that differ (`name`, `provider`, `model`, `effort`, `max_tokens`, `fallbacks`, `recover_text_tool_calls`, `base_url`) are listed as old and new values: comparing models is a main use. Each of these is a notice line: a `limits` value that differs (named, with both values); a different `repeat`; a different `code.commit`; `code.dirty` true on either side (the commit does not fully identify that code); `code.commit` null on either side (version unknown). When nothing in the setup differs, one line says so. | **Given** old on `claude` and new on `gemini`, **then** the output shows both names, providers and models. **Given** `max_steps` 20 against 8, **then** a notice names `max_steps`, 20 and 8, and the table is still printed with exit 0. **Given** old `dirty: true`, **then** a notice names the old file. **Given** identical setups, **then** one line says the setups match. |
| R-008 | Failure reasons are shown with counts for old and new: overall from `summary.failure_reasons`, and per question from the failed rows in `runs` (`failure_reason`), for every question that has a failed run on either side. Reasons are matched by exact text, as the scorecard counts them (`scorecard.py:95`). A reason on one side only shows 0 on the other. Characters that are not printable are replaced before printing (SC-001). | **Given** `emea-driver` failing twice with "wrong number" in old and once with "Step budget of 8 used up without an accepted answer." in new, **then** under `emea-driver` both reasons appear, as 2 and 0, and as 0 and 1. **Given** a question that passed every run on both sides, **then** it has no failure-reason lines. **Given** a reason containing an escape character, **then** that character is not in the output. |
| R-009 | All tests run offline with scorecards built in the test. The README gains the command, one sentence on what is refused and one on what the output does not claim; the command list in the module docstring (`harness/__main__.py:1`) names `compare`. | **Given** no network and no key, **when** `pytest` runs, **then** the new tests and the existing 87 pass. **Given** the README, **then** it shows `harness compare <old> <new>`. |

### P1 - Should Have

None.

### 4a. Terms

Uses the eval-baseline terms unchanged: scorecard, setup, run, repeat, question, profile, failure reason, summary. New: **old** and **new** (the two scorecards, in argument order; old is the baseline), **notice** (a line about a setup difference that does not stop the comparison), **refusal** (the comparison is not printed, exit 2). "Baseline" is not a separate object: it is whichever scorecard is given first.

## 5. Scope

### In-Scope

- The `compare` command, its refusals, notices, plain-text output, offline tests and README lines.

### Out-of-Scope

- Any statistics: confidence intervals, significance tests, a verdict per question.
- A machine-readable output (Q-B). Colour. Writing the comparison to a file.
- Choosing scorecards for the user ("latest two in `evals/results/`"): paths only, as the definition of done words it.
- Comparing more than two scorecards. Reading traces. Comparing individual runs or headline values.
- Any change to the scorecard format, to `eval` or to `schema_version`.

### Deferred

- A flag that makes a lower pass count exit non-zero, for gating a change (Q-A).
- A flag to compare scorecards that would be refused. The `claude-code-provider` feature's definition of done needs one ("refuses to mix them with API scorecards unless told to"); it arrives with that feature's label.
- Recording tolerance and question wording in the setup so C2's limit can be closed (a `schema_version` 2 matter).
- The per-run counters the summary does not average (`tool_calls`, `warnings`, `rejected_answers`, `tool_errors`, `recovered_tool_calls`).

## 6. Success Metrics

| Metric | Target | Timeframe | How Measured |
|--------|--------|-----------|--------------|
| Used to judge the next features | 3 of 3 (explanation-check, sql-lints, claude-code-provider) have a `compare` output in their verify notes | Until the last of them is verified | Read each `.sdlc/<feature>/` verify folder |
| Offline command-line run | `harness compare` on two committed example scorecards exits 0 with no `harness.toml` profile usable | At verify | Run from the command line |
| Wrong comparisons let through | 0: every refusal case in R-005 has a test | At build | `pytest` |

## 7. Impact Analysis

### 7a. Existing Behavior Changes

| # | Existing Behavior | Proposed Change | Intentional? |
|---|-------------------|-----------------|:------------:|
| 1 | `main()` calls `load_config(args.config, args.model, args.model_id)` for every command before dispatch (`harness/__main__.py:52-58`). `load_config` reads the file (`harness/config.py:56`; a missing file is a traceback), raises a plain `ValueError` for an unknown profile (`config.py:60-61`) and a `ConfigError` for wrong key settings or an unset key variable (`config.py:67`, `:76-82`, `:121-134`). So today even `init-data` fails without a usable profile. | `compare` is dispatched before `load_config`. `init-data`, `ask` and `eval` are unchanged. | Yes (R-006). Without this the definition of done ("needs no model and no key") fails. |
| 2 | The parser has three commands and three global options (`__main__.py:13-27`). The module docstring lists the commands (`__main__.py:1`). | A fourth command with two positional paths; docstring updated. Global options are ignored by `compare`. | Yes |
| 3 | Exit codes: 0 or 1 for `ask` and `eval` by result (`__main__.py:65-67`), 2 for a `ConfigError` (`:55-58`) and for parser errors. | `compare`: 0 when printed, 2 when refused, in the same `harness: error:` one-line form. It never returns 1. | Yes (Q-A) |
| 4 | `finish` writes `status: complete`, `runs` and `summary` (`harness/scorecard.py:133-141`); `claim` writes `status: incomplete` with no `runs` or `summary` (`scorecard.py:120-130`). ADR 0001: "Readers must skip scorecards that are not `complete`" (`docs/adr/0001-...md:18`). | `compare` is the first reader and refuses rather than skips (R-005 b). Scorecard writing is unchanged. | Yes |
| 5 | The summary has `overall`, `per_question` (each `passed`, `total`, `pass_rate`, `avg_steps`, `avg_input_tokens`, `avg_output_tokens`, `avg_seconds`) and `failure_reasons` for all runs together (`scorecard.py:87-109`). There are no per-question failure reasons. | Unchanged. `compare` takes per-question reasons from `runs[].failure_reason` (R-008). | Yes (unchanged) |
| 6 | Token averages are `null` when no run reported usage, and otherwise average only the runs that did (`scorecard.py:112-117`). The committed example has `null` on every line (`.sdlc/eval-baseline/verify/run-1/scorecard.json`). | Unchanged; shown as `n/a` (R-004). | Yes (unchanged) |
| 7 | `setup` holds `profile` (the eight `public_profile` fields, `config.py:137-149`), `limits`, `repeat`, `question_ids`, `graded_on` (always `"headline_value"` today) and `code` with `commit` and `dirty`, both `null` when git cannot be read (`scorecard.py:56-80`). | Unchanged; read by R-005 and R-007. Since `graded_on` has one value today, refusal (e) is only reachable with a hand-made file until another feature adds a value. | Yes (unchanged) |
| 8 | `question_ids` is a list in `golden.toml` order, or one id with `--only` (`harness/evals.py:23-28`, `:91`). Tolerance and the `abs` mode live only in `evals/golden.toml` and are not recorded. Each row records `expected` (`evals.py:53`). | Unchanged. Ids compared as sets; `expected` compared per question (R-005 d, f). | Yes (unchanged) |
| 9 | A failure reason can hold a model server's text, with the key removed and cut to 300 characters (`harness/models/__init__.py:19`). | Unchanged; `compare` prints it (SC-001). | Yes (unchanged) |
| 10 | `harness/__main__.py` imports `harness.app` at the top (`:7`), which leads to the provider SDK imports (`harness/models/anthropic_model.py:7`, `openai_compatible_model.py:11`). | Unchanged. `compare` is not required to run without the project's packages installed; "no model" means no model call. | Yes (unchanged) |

No unintentional conflict was found.

### 7e. Contract Impact

| Surface | Change | Backward Compatible? |
|---------|--------|:--------------------:|
| CLI | New command `compare <old> <new>` | Yes |
| Scorecard JSON | None (`schema_version` 1); now has a reader that depends on it | Yes |
| `harness.toml` | None | Yes |

7b, 7c, 7d, 7f, 7g: not applicable (local single-user command line, no flags).

## 8. Dependencies

None new. Standard library only (`json`, `argparse`, `pathlib`).

## 9. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| A small difference is read as proof a change helped or hurt | High | Medium | R-002 (counts), R-003 (no verdict words, fixed caution line), exit code does not gate. |
| Two scorecards with the same ids but a changed tolerance or question wording are compared | Low | Medium | `expected` check catches a changed expected value (R-005 f). The rest is a stated limit; the commit notice (R-007) points at it. |
| `expected` differs in the last decimal between machines, causing a false refusal | Low | Low | Same warehouse and DuckDB give the same value; the message shows both values. Design decides exact or near-exact equality. |
| Long failure reasons make the output hard to read | Medium | Low | Reasons go below the table, one per line (R-008). |

## 10. AI-Driven Feature Profile

### Verdict: No

No AI surface. `compare` makes no model call, builds no prompt and its output is fully determined by the two files. So there is no `prompt.md`, no `golden-data.md` or `.json`, and no eval plan for this feature; ordinary tests are the whole proof. The verify phase needs no real-model run (definition of done, `phases.verify` item 3: the feature does not change what the model sees or how its answer is judged).

## 11. Security Challenge & Callouts

### 11a. Traditional

| Category | Status | Notes |
|----------|--------|-------|
| Sensitive data | No Concern | Scorecards hold no key (`config.py:137-149`). `compare` reads no environment variable and no config (R-006). `base_url` is already stored without credentials. |
| New attack surface | Callout | SC-001, SC-002 |
| AuthN / AuthZ | N/A | Local single-user command line. |
| External dependencies | No Concern | None; no network. |
| Compliance | N/A | Synthetic data. |
| Operational / abuse | No Concern | Reads two files, writes none. |

### 11b. AI / LLM

N/A: no AI surface.

### 11c. Callouts Table

| # | Category | Severity Hint | Concern | Why | Suggested Direction | For `security` |
|---|----------|---------------|---------|-----|---------------------|:--------------:|
| SC-001 | Output handling | Low | Text from a scorecard (failure reasons that may hold a model server's words, profile and model names, question ids) is printed to the terminal. A file from elsewhere could carry terminal escape sequences. | A scorecard may be shared or committed by someone else; escape sequences can rewrite what the terminal shows. | R-008: replace non-printable characters in every string taken from a file before printing. | Yes |
| SC-002 | Input handling | Low | The paths are the user's own arguments, so reading any file they name is intended. A malformed or very large file must fail with one line, and an error must not print the file's contents. | A traceback or a dump of a wrong file (for example a `.env` named by mistake) would show its content. | R-005 a: message names the path and the reason only. | Yes |

Spec does not block on these. `progress.yaml` notes the security review is offered before plan.

## 12. Open Questions

### Blocking

None.

### Non-blocking (the user's call)

Design can proceed on the recommended answers; changing either later is a small, local change.

| # | Question | Recommended |
|---|----------|-------------|
| Q-A | Should `compare` exit 0 whenever it printed a comparison, even when new passed fewer runs than old, with a gating flag left for later? (With 2-3 repeats, one flaky run would fail a gate.) | Yes |
| Q-B | Is plain text the only output for now, with no `--json` form? (The scorecards themselves are the machine-readable data.) | Yes |

### Resolved (moderate autonomy)

| # | Question | Answer | Lands in |
|---|----------|--------|----------|
| Q1 | What "the change in pass rate" means with repeats | `k/N` on both sides plus the change in percentage points; never a percentage alone | R-002 |
| Q2 | What the command claims | Numbers only. No verdict words, no statistics, one fixed caution line | R-003 |
| Q3 | Different profile or model | Shown as the setup difference; this is a main use | R-007 |
| Q4 | Different limits, repeat, commit, or `dirty` | Notice, comparison still printed. With different repeats the `k/N` pairs have different N, which the counts make visible | R-007 |
| Q5 | Different `question_ids` or `graded_on` | Refused, per the definition of done. Ids compared as sets | R-005 |
| Q6 | `schema_version` | Only version 1 is read; any other value on either side is refused, naming the file and version | R-005 |
| Q7 | Same ids but a different `expected` value | Refused as "graded differently"; it is the only grading change a schema 1 scorecard can show | R-005, C2 |
| Q8 | Null token averages | `n/a` for the value and for the difference | R-004 |
| Q9 | A question that failed for different reasons on each side | Both reasons listed under the question with a count per side; exact-text match | R-008 |
| Q10 | Where the scorecards are named from | Two paths. No "latest two" | §5 |
| Q11 | Must `compare` work with no usable profile or key? | Yes: dispatched before `load_config`; global options ignored | R-006, §7a #1 |
| Q12 | Exit code on refusal | 2, the code `ConfigError` and parser errors already use | R-005 |
| Q13 | Numbers from `summary` or recomputed from `runs` | From `summary` (it is the scorecard's own statement); `runs` only for per-question reasons and `expected` | R-002, R-008 |
| Q14 | The same file given twice | Allowed; shows no change | R-001 |

### Completeness

Problem, user, metric with number and method, testable criteria for all nine requirements, scope with out-of-scope and deferred lists, impact with citations, AI verdict and security triage are all present. Not covered by choice: exact column layout and wording of messages (design).
