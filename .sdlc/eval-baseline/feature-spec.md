# Eval baseline

Status: Ready for approval

> Follows the BoB documentation standard: readable in 15–20 minutes, TL;DR first.

## TL;DR

- **Problem**: `harness eval` runs each golden question once and only prints the result. Nothing is saved, so no later harness change can be shown to help or hurt.
- **For**: the harness's single user, who is learning harness engineering and will change the harness one increment at a time.
- **MVP**: each run records more about itself (seconds, rejected answers, recovered tool calls, tool errors); `harness eval --repeat N` runs every golden question N times and writes one **scorecard** JSON per eval run to `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json`, with per-run rows, a summary and the setup that produced it; trace file names become unique per run; a test builds a scorecard from scripted runs with no model.
- **Deferred**: a `compare` command, cost in dollars, grading the explanation, per-run time/token budgets, structure-aware SQL lints, new golden questions, writing the scorecard as runs finish.
- **Open questions**: none. Q1–Q9 are resolved (§12).

## Feature Specification

| Field | Value |
|:------|:------|
| **Author** | BoB spec (bob-spec), from the design the user approved in chat |
| **Date** | 2026-12-06 |
| **Status** | Ready for approval |
| **Work Type** | Enhancement — extends the existing golden-question evals (`harness/evals.py`) and the agent loop's run result (`harness/loop.py`) |
| **Issue** | N/A |
| **Feature Flag(s)** | N/A (`--repeat` defaults to 1) |
| **AI-Driven** | Yes |
| **AI Surface** | agent (evaluation of the existing tool-calling agent) |
| **Security Callouts** | 4 total — 2 traditional, 2 AI/LLM. See §11. |

---

## 1. Problem Statement

The harness answers one data question per run over a DuckDB sample warehouse with planted traps, using Claude (Anthropic SDK) or a local model (Ollama, OpenAI-compatible). The user plans a series of harness changes (checking the explanation, run budgets, structure-aware SQL lints) and wants each one to be measured. Today that is impossible:

- `run_evals` prints one line per question and a pass count, then forgets them (`harness/evals.py:58-70`).
- Each question runs once. Models vary between runs, so one pass or fail says little.
- The run result holds steps, tool calls, warnings and token usage only (`harness/loop.py:31-39`). Rejected answers, tool errors and tool calls recovered from text are visible only by reading traces in `runs/`, which are git-ignored (`.gitignore`).

The user chose to build this **before any other harness change**, so every later change has something to be measured against.

### User journey (MVP)

```mermaid
flowchart LR
    A["harness --model P eval --repeat 3"] --> B["For each golden question, 3 runs"]
    B --> C{"Run ends answered\nwith the right number?"}
    C -- yes --> D["Row: passed"]
    C -- "no: wrong number, budget used up,\nmodel unavailable" --> E["Row: failed + reason"]
    D --> F["All runs done"]
    E --> F
    F --> G["Scorecard JSON written to evals/results/\npath printed, summary printed"]
    G --> H["User reviews and commits the scorecard"]
    A -. "bad --repeat value" .-> X["Error message, nothing runs"]
```

*Caption: the MVP journey. A failing run never stops the eval; it becomes a failed row with its reason. An invalid `--repeat` stops before any model call.*

## 2. Business Justification

### Verdict: Adequate (17/25)

| Criterion | Evidence | Score |
|-----------|----------|-------|
| **Problem validity** | Concrete: after any change (e.g. turning `recover_text_tool_calls` off, which the README suggests) there is no saved earlier result to compare with. `runs/` holds two llama3.2:3b traces from today, both reading as trial and error, with no summary. | 4/5 |
| **Why now** | The user decided the baseline comes first, before the three planned increments, so their effect can be shown. | 4/5 |
| **Impact breadth** | One user (personal project), but every later increment depends on it. | 2/5 |
| **Alternatives considered** | (a) Copy console output into notes: loses per-run detail and repeats. (b) **Not raised by the user:** build the scorecard afterwards from the traces in `runs/`, which already hold usage, rejections and timings; no change to `loop.py`. Rejected for the MVP because traces are git-ignored, carry no grade, and their event shapes would become a contract. (c) An external eval framework: a new dependency for 5 questions. | 3/5 |
| **Measurable outcome** | Pass rate per question and overall, per model, saved and committed (§6). | 4/5 |
| **Total** | | **17/25** |

### Challenges raised (adversarial checks)

| # | Claim | Challenge | Outcome |
|---|-------|-----------|---------|
| C1 | "2 of 3 is a real signal." | With 3 repeats a pass rate can only be 0, 33, 67 or 100%. A move from 2/3 to 3/3 can be chance. | **Acknowledged as risk** (§9). The scorecard shows counts (k/N), not only percentages; cheap local models can run more repeats. |
| C2 | "Scorecards are small enough to commit." | Checked: 5 questions × 3 runs = 15 rows of about 15 short fields, a few KB. | **Answered.** Only per-run numbers and the headline value go in, not answer text or traces. |
| C3 | "About $3–6 for 5 × 3 Opus runs." | An estimate, not a measurement. | **Acknowledged.** The first scorecard records real token counts and replaces the estimate. Dollar cost is Deferred. |
| C4 | Hidden assumption: the headline number is enough to call a run correct. | `emea-driver` asks for a country and channel, but only the number is graded (`harness/evals.py:42-45`). | **Acknowledged as risk.** The baseline measures the number only; "check the explanation" is a deferred increment. |
| C5 | Hidden assumption: expected values don't move between scorecards. | They are computed from `expected_sql` against the current warehouse at eval time (`evals/golden.toml` header). The warehouse is seeded (`harness/warehouse.py:22`, `SEED = 7`), so a rebuild reproduces it. | **Answered.** Each row stores the expected value, so a changed warehouse is visible. |

## 3. Target Users / Personas

| Persona | Role | Need | Frequency |
|---------|------|------|-----------|
| Harness learner (the user) | Builds and tunes the harness; picks models | Know whether a harness or model change made answers better or worse, with evidence saved in the repo | Once per increment and per model tried: a few eval runs a week while building |
| Later BoB phases (design, eval-plan, verify) | Consumers of the scorecard format | A stable, documented scorecard file to read | Each increment |

## 4. Requirements

Terms are defined in §4a.

### P0 - Must Have

| ID | Requirement | Acceptance Criteria |
|----|-------------|---------------------|
| R-001 | Each **run** records, besides steps, tool calls, warnings and usage: its duration in seconds, its rejected answers, its tool errors and its recovered tool calls. | **Given** a scripted run that has one tool error, one rejected answer, then an accepted answer, **when** it ends, **then** the run result reports `tool_errors == 1`, `rejected_answers == 1`, `recovered_tool_calls == 0` and `seconds >= 0`. **Given** a scripted turn marked `recovered_from_text` with 2 tool calls, **then** `recovered_tool_calls == 2`. |
| R-002 | `harness eval --repeat N` runs every selected golden question N times. N defaults to 1. N below 1 is refused before any model call. | **Given** `--repeat 3` and 5 golden questions, **when** the eval runs, **then** 15 runs happen and the scorecard has 15 rows, each with its question id and repeat number 1–3. **Given** `--repeat 0`, **then** the command prints an error naming `--repeat` and exits non-zero with no run started. |
| R-003 | Every **eval run** writes one **scorecard** JSON file named `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json` and prints its path. In the profile and model parts, every character other than letters, digits, `.` and `-` becomes `-`. It never overwrites an existing scorecard and never writes outside `evals/results/` (Q1). | **Given** an eval run with profile `local` and `--model-id qwen2.5:14b` at 19:30 on 2026-12-06, **then** `evals/results/20261206-1930-local-qwen2.5-14b.json` is written and its path printed. **Given** `--model-id ../x/y`, **then** the file is written inside `evals/results/`. **Given** a file with that name exists, **then** the existing file is unchanged and the eval reports the clash instead of overwriting. |
| R-004 | A scorecard holds, per run: question id, repeat number, passed, expected value, headline value (or null), steps, tool calls, warnings, rejected answers, tool errors, recovered tool calls, input and output tokens, seconds, failure reason (empty when passed) and trace file name. It also lists the question ids covered, so a scorecard from `--only` can't be mistaken for the full baseline (Q6). | **Given** a scorecard built from scripted runs, **then** every row has all the fields above with the values of its run. |
| R-005 | A scorecard **summary** gives pass rate per question and overall, as passed/total counts and as a fraction; average steps, average input and output tokens and average seconds per question and overall; and each failure reason with how many runs it ended. | **Given** scripted runs for 2 questions × 3 repeats where question A passes 2 of 3 and question B 0 of 3 (B: twice "wrong number", once a step-budget failure), **then** the summary shows A 2/3, B 0/3, overall 2/6, and failure reasons {"wrong number": 2, step-budget reason: 1}. Averages equal the arithmetic mean of the rows. |
| R-006 | A failed run never stops the eval. Model unavailable, refusal, used-up budgets and wrong numbers each become a failed row with the reason the run gave. The scorecard is still written. | **Given** a scripted model that raises `ModelUnavailable` on every run, **when** the eval runs with `--repeat 2` over 1 question, **then** the scorecard has 2 failed rows whose reason is the model's message, and the overall pass rate is 0/2. |
| R-007 | Token averages count only runs that reported usage. A run with no usage shows null tokens, not 0. | **Given** 3 runs where one reports no usage, **then** its row has null tokens and the average is over the other 2. |
| R-008 | A scorecard never contains `api_key`, `base_url` credentials or any other secret from the model profile. | **Given** a profile with `api_key = "ollama"`, **when** a scorecard is written, **then** the file contains neither an `api_key` field nor the key's value. |
| R-009 | A test builds a scorecard from scripted runs with no model, server or network. | **Given** the test suite runs offline, **then** the scorecard test passes and checks pass rates, averages and failure reasons as in R-005. |
| R-010 | The eval's exit code keeps today's rule: 0 only when every run passed (Q5). | **Given** one failed run among 15, **then** the exit code is 1. |
| R-011 | The scorecard records the setup that produced it: profile name and its settings except `api_key` (provider, model, effort, max_tokens, fallbacks, recover_text_tool_calls, base_url), the `[limits]`, the harness git commit, and the repeat count (Q3). | **Given** two eval runs that differ only in `effort`, **then** their scorecards differ in the recorded `effort`. **Given** any scorecard, **then** it holds the commit of the harness code that ran. |
| R-012 | Each run's trace file name is unique within an eval run: it includes the repeat number, so repeats of one question never share a trace file (Q2, `harness/trace.py`). | **Given** `--repeat 2` over 1 question with a scripted model that fails both runs within the same second, **then** two separate trace files exist and the two scorecard rows name different traces. |

### P1 - Should Have

None. R-100 (record the setup) was promoted to P0 as R-011 after Q3.

### P2 - Nice to Have

None for the MVP.

### 4a. Terms

| Term | Meaning | Source |
|------|---------|--------|
| golden question | One `[[question]]` in `evals/golden.toml`, graded on its headline number | README, `harness/evals.py` |
| run | One question answered once by the agent loop; one trace file | `RunResult`, `harness/trace.py` |
| eval run | One invocation of `harness eval`; produces one scorecard. **New.** | this spec |
| repeat | The Nth run of the same golden question within one eval run. **New.** | this spec |
| scorecard | The JSON file one eval run writes to `evals/results/`: per-run rows plus a summary. **New.** | approved design |
| profile | A `[models.<name>]` entry in `harness.toml`, picked with `--model` | `harness/config.py` |
| headline value | `headline_value` of an accepted `submit_answer` | `harness/tools.py` |
| rejected answer | A `submit_answer` the harness sent back (`answer_rejected` trace event) | `harness/loop.py:128` |
| tool error | A failed tool call counted against `max_tool_errors` | `harness/loop.py:116-119` |
| recovered tool call | A tool call the harness parsed out of plain model text (`recovered_from_text`) | `harness/models/__init__.py:32` |
| failure reason | `RunResult.reason`, or "wrong number" for an answered run with the wrong headline value | `harness/evals.py:53` |
| usage / tokens | `input_tokens` and `output_tokens` summed over a run's turns | `harness/loop.py:75-76` |

## 5. Scope

### In-Scope

- New run-result fields (R-001) in `harness/loop.py`.
- `--repeat` (R-002), scorecard writing (R-003 to R-008) and the exit code (R-010) in `harness/evals.py` and `harness/__main__.py`.
- Scorecard file naming (R-003, Q1) in `harness/evals.py` and the setup record (R-011, Q3).
- Unique trace file names per run (R-012, Q2) in `harness/trace.py` and its caller `harness/app.py`.
- The scripted scorecard test (R-009) in `tests/`.
- `evals/results/` as a committed folder.

### Out-of-Scope

- Running the real evals, choosing models and setting up credentials: the user's next step after the build.
- Any change to the system prompt, tools, checks, budgets or golden questions: the baseline must measure the harness as it is.
- CI (config: `ci: none`).

### Deferred

- `compare` command for two scorecards side by side (worth building once there are two).
- Cost in dollars per run and per eval run.
- Grading the answer's explanation beyond the headline number.
- Wall-clock and token budget per run.
- Structure-aware SQL lints.
- New golden questions, including negative and adversarial ones (Q8).
- Writing the scorecard after each run so an interrupted eval keeps its results (Q7).
- Grouping similar failure reasons (reasons carry variable text, e.g. the rejected value).
- Confidence intervals or other statistics beyond k/N.

## 6. Success Metrics

| Metric | Target | Timeframe | How Measured |
|--------|--------|-----------|--------------|
| Baseline scorecard committed | 1 scorecard on one Claude profile covering all 5 golden questions × 3 repeats (15 runs) | Within 7 days after the build is merged (Q4: "Claude only") | `git log -- evals/results/` and the file's question ids and repeat count |
| Scorecard test runs without a model | Passes offline in under 5 seconds | At build and verify | `pytest tests/` timing |
| Summary agrees with rows | 0 mismatches between summary and per-run rows | At build | R-005 and R-009 test assertions |

## 7. Impact Analysis

Plan followed: read `harness/loop.py`, `harness/evals.py`, `harness/app.py`, `harness/trace.py`, `harness/__main__.py`, `harness/config.py`, the model adapters, `.gitignore`, `harness.toml`, `evals/golden.toml` and `tests/`. No knowledge base is configured, so there are no known-fragility patterns to cross-reference.

### 7a. Existing Behavior Changes

| # | Existing Behavior | Proposed Change | Intentional? | Migration Plan |
|---|-------------------|-----------------|:------------:|----------------|
| 1 | `RunResult` has status, answer, reason, steps, tool_calls, warnings, usage (`harness/loop.py:31-39`); tool errors and submit attempts live only on `AgentRun` (`loop.py:50-51`). | Adds seconds, rejected answers, tool errors, recovered tool calls. | Yes (R-001) | Additive; `harness ask` output (`harness/__main__.py:38`) unchanged unless design chooses to print the new fields. |
| 2 | `harness eval` only prints (`harness/evals.py:58-70`). | Also writes a scorecard file to `evals/results/` on every invocation. | Yes (R-003) | New folder; the user commits the scorecards they want. |
| 3 | One run per question; console prints one line per question and "passed/total". | Console prints one line per run (with repeat number) and the scorecard path; default `--repeat 1` keeps one run per question. | Yes (R-002) | None. |
| 4 | Exit code 0 only if all questions passed (`harness/__main__.py:53`). | Same rule over all runs. | Yes (R-010, Q5) | None. |
| 5 | `Grade` (`harness/evals.py:17-26`) holds one run's grade. | Replaced or extended by scorecard rows. Tests import only `expected_value`, `is_match`, `load_questions` (`tests/test_config_and_evals.py:6`), which stay. | Yes | None. |
| 6 | Trace file name is `YYYYmmdd-HHMMSS-<question slug>.jsonl`, opened in append mode (`harness/trace.py:16`, `:22`). | With `--repeat`, two runs of one question within the same second (e.g. fast `ModelUnavailable` failures, `loop.py:59-60`) would write into **one** trace file. | Was No; **resolved by Q2** | Trace names include the repeat number (R-012). `harness ask` traces keep today's name. |
| 7 | — | Approved name `evals/results/<date>-<profile>-<model>.json` would let a same-day eval run overwrite another, and model ids like `qwen2.5:14b` (`harness.toml`) or a `--model-id` with `/` are unsafe in file names. | Was No; **resolved by Q1** | Name gains the time, unsafe characters become `-`, no overwrite (R-003). |
| 8 | `.gitignore` ignores `runs/` and `data/`, not `evals/`. | Scorecards are committed; traces stay ignored. Rows name trace files that exist only on the machine that ran them. | Yes | None. |
| 9 | `run_start` writes the whole model profile, including `api_key`, into each trace (`harness/app.py:14-15`). | Unchanged; the scorecard must not copy it (R-008). | Yes (unchanged) | None; see SC-001. |

### 7b. Content Rules Impact

No content rules are affected. The golden-question rules (`tolerance`, `compare = "abs"`, expected value computed from `expected_sql` at eval time) apply unchanged to every run (`harness/evals.py:33-45`).

### 7c. Authorization / Permission Impact

No authorization changes. Single-user local command line; no roles.

### 7d. Approval Workflow Impact

- Introduces content that goes through approval? No (scorecards are committed by the user by hand).
- Changes what triggers approval? No. Affects pending records? No.

### 7e. API Contract Impact

| Endpoint | Change Type | Backward Compatible? | Consumers Affected |
|----------|------------|:--------------------:|-------------------|
| `harness eval` CLI | Modified: new `--repeat` option; writes a file | Yes | The user |
| Scorecard JSON | New format | N/A | Future `compare` command and later eval runs; design should version it |
| `RunResult` (Python) | Modified: new fields | Yes | `harness/evals.py`, `harness/__main__.py` |

### 7f. Shared / Synced Copies Impact

N/A. No shared or synced records.

### 7g. Feature Flag Interactions

| This Feature's Flag | Interacts With | Behavior When Other Flag Is Off |
|---------------------|---------------|-------------------------------|
| none (`--repeat` defaults to 1) | profile setting `recover_text_tool_calls` (`harness.toml`) | When `false`, `recovered_tool_calls` is always 0; text-only turns end in nudges or failures instead. Expected, and exactly what the README suggests comparing. |

## 8. Dependencies

| Dependency | Type | Owner | Risk |
|------------|------|-------|------|
| Existing agent loop, tools and evals (`harness/`) | Technical | User | Low |
| Built warehouse (`harness init-data`) for expected values | Technical | User | Low (seeded, reproducible) |
| Model access for real eval runs (Anthropic credentials or a running Ollama) | External | User | Medium: not needed for the build or tests, only for the baseline itself |

No new packages.

## 9. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| 3 repeats too few to separate a real change from chance (C1) | High | Medium | Show k/N counts; more repeats for free local models; statistics Deferred. |
| Baseline grades only the headline number (C4) | Certain | Medium | Stated in the spec; explanation check is a deferred increment. |
| Paid runs multiply with `--repeat` (SC-003) | Medium | Low–Medium | Print how many runs will happen before starting (design decides). |
| An eval run where every run failed for setup reasons (no credentials) looks like a real 0% baseline | Medium | Medium | Failure reasons in the summary make it visible; the user reviews before committing. |
| Interrupted eval loses its scorecard (Q7, accepted) | Low | Medium | Traces survive; incremental writing Deferred. |
| Trace-name and scorecard-name collisions | Low after Q1, Q2 | Medium | R-003 and R-012. |

### NFRs at MVP depth

- **Performance**: scorecard building and writing is negligible next to model time (15 rows). No change to run speed.
- **Reliability**: one failing run never stops the eval (R-006); the expected value is computed once per question; if the warehouse is missing the eval stops with the existing visible error before any model call.
- **Security**: no secrets in committed files (R-008); file names built from user-supplied profile and model strings are sanitized (Q1, SC-002).
- **Limits correctness depends on**: `[limits]` in `harness.toml` and the profile settings change pass rates, so a scorecard is only comparable with one made under the same settings, which R-011 records; the warehouse seed keeps expected values stable.
- **Code limits** (config): functions ≤ 40 lines, files ≤ 300 lines; `harness/evals.py` (70 lines) and `harness/loop.py` (154 lines) have room.

## 10. AI-Driven Feature Profile

### Verdict: Yes

The feature evaluates a model: it drives the existing tool-calling agent loop N times per golden question and persists the AI-generated headline values and run metrics in a committed scorecard. It adds no new prompt, model call or tool; the prompt it sends is the harness's current one, which must stay unchanged so the baseline measures it.

### AI Surface Profile

| Field | Value |
|-------|-------|
| **AI Surface Kind** | agent (evaluation of the existing single-turn data analysis agent) |
| **Provider** | anthropic (profiles `claude`, `sonnet`); OpenAI-compatible local server, Ollama (profile `local`) — not in the provider list, recorded as written |
| **Model (planned)** | Baseline on one Claude profile (Q4: "Claude only"): `claude-opus-5-5` (profile `claude`) or `claude-sonnet-5-5` (profile `sonnet`), the user picks. Local models stay possible but are not part of the success metric. |
| **Mode** | batch: 5 questions × N repeats, run one after another; each run is a multi-turn tool loop of up to `max_steps` = 20 turns |
| **Token / cost class** | Per run: a few thousand to tens of thousands of input tokens across turns (a local trace shows ~800 in / ~36 out on the first turn). User's estimate: ~$0.20–0.40 per Opus run, ~$3–6 per 5 × 3 eval run |
| **Untrusted-content sources** | tool output only: query results over the locally generated synthetic warehouse |
| **Tool calling** | Yes: `list_tables`, `describe_table`, `get_metric_definition`, `run_sql`, `submit_answer` (`harness/tools.py`) |
| **Destructive actions allowed** | No: read-only DuckDB connection, single SELECT, timeout, row cap (`harness/sql_runner.py`; `tests/test_guardrails_and_checks.py`) |
| **Data classification in prompts** | internal, synthetic sample data; no PII, secrets or customer data |

### Prompt Artifact

- File: `.sdlc/eval-baseline/prompt.md` (mirrors the current prompt in `harness/loop.py`; this feature must not change it)
- Golden dataset: `.sdlc/eval-baseline/golden-data.md` and `golden-data.json` (the 5 golden questions)
- Status: Draft (spec) — refined in `design`; `security` is skipped for exposure `personal` unless the user asks.

## 11. Security Challenge & Callouts

> **Non-blocking.** This section surfaces concerns early. The formal verdict (Approve / Request Changes / Block) belongs to `security`.

### 11a. Traditional Security Categories

| Category | Status | Notes |
|----------|--------|-------|
| Sensitive data (PII / PHI / PCI / secrets) | Callout | SC-001: the profile carries `api_key`; scorecards are committed. |
| New attack surface | Callout | SC-002: file name built from profile and model strings. No new endpoint or network surface. |
| AuthN / AuthZ | N/A | Local single-user command line. |
| External dependencies | No Concern | No new packages; same outbound calls as today (Anthropic API or localhost). |
| Compliance / regulated data | N/A | Synthetic data only. |
| Operational / abuse | Callout | SC-003 (filed under LLM04): `--repeat` multiplies paid calls. |

### 11b. AI / LLM Categories

| Category | Status | Notes |
|----------|--------|-------|
| LLM01a — Direct prompt injection | No Concern | Questions come from `evals/golden.toml`, written by the user. |
| LLM01b — Indirect prompt injection | No Concern | Tool output comes from the locally generated synthetic warehouse. |
| LLM02 — Insecure output handling | No Concern | Model SQL runs under existing read-only guardrails; only the numeric headline value is persisted, as JSON. |
| LLM06 — Sensitive data in prompts | No Concern | Prompts hold the catalog and synthetic query results; no secrets. |
| LLM08 — Excessive agency | No Concern | No tool can change state. |
| LLM07 — Insecure tool / plugin design | No Concern | `run_sql` is general SQL but read-only, single-statement, time- and row-capped (`harness/sql_runner.py`). Unchanged. |
| LLM04 — Token / cost amplification | Callout | SC-003. |
| LLM05 — Supply chain / slopsquatting | No Concern | No new packages or model weights; local models are pulled by the user. |
| LLM09 — Hallucination / overreliance | Callout | SC-004. |
| LLM10 — Model / prompt theft | N/A | Personal project; the prompt is in the repo. |

### 11c. Callouts Table

| # | Category | Severity Hint | Concern | Why | Suggested Direction | For `security` |
|---|----------|---------------|---------|-----|---------------------|:------------:|
| SC-001 | Sensitive data | Low | A profile's `api_key` could reach a committed scorecard if the profile is serialized whole, as `run_start` already does for traces (`harness/app.py:14-15`). | Locally the key is a dummy ("ollama"), but an OpenAI-compatible profile could point at a hosted endpoint with a real key; scorecards go to git. | List scorecard fields explicitly; never dump `ModelProfile`; test it (R-008, and R-011 lists the setup fields without `api_key`). Traces are git-ignored; their copy is existing behaviour. | Yes |
| SC-002 | New attack surface — path handling | Low | Scorecard file name is built from the profile name and model id, which can come from `--model-id` and contain `/`, `..` or `:`. | Could write outside `evals/results/` or fail on some file systems. | Replace unsafe characters; resolve the path and check it stays in `evals/results/`. Addressed by R-003 (Q1). | Yes |
| SC-003 | LLM04 — Token / cost amplification (also Operational) | Low | `--repeat N` has no upper bound; each run can take up to 20 paid model turns. | At ~$0.20–0.40 per Opus run, a typo like `--repeat 30` costs ~$30–60. | Print the planned run count and profile before starting; optionally a sane upper bound. Design decides. | Yes |
| SC-004 | LLM09 — Overreliance | Info | A 3-repeat, number-only baseline can be read as more certain than it is. | Later harness decisions rest on it. | Show k/N counts; state in the scorecard that only the headline number is graded. | No (Info only) |

Exposure is `personal`, so the `security` review is skipped unless the user asks; these callouts remain for design to apply.

## 12. Open Questions

### Blocking (must resolve before technical design)

None.

### Non-blocking

None.

### Resolved

| # | Question | Answer | Decided by | Lands in |
|---|----------|--------|------------|----------|
| Q1 | Scorecard file name | `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json`, unsafe characters → `-`, never overwrite | Delegated (moderate mode), recommendation taken | R-003, §7a #7, SC-002 |
| Q2 | Unique trace names under `--repeat` | "Yes, fix it (Recommended)": add the repeat number, in `harness/trace.py` | User | R-012, §7a #6, §5 |
| Q3 | Record the setup | "Yes, record setup (Recommended)": profile settings without `api_key`, limits, git commit | User | R-011 (promoted from P1 R-100) |
| Q4 | Baseline models and date | "Claude only": one Claude profile, 5 × 3, within 7 days of merging | User | §6, §10 |
| Q5 | Exit code with `--repeat` | 0 only when every run passed | Delegated | R-010 |
| Q6 | `--only` writes a scorecard? | Yes, listing the question ids it covers | Delegated | R-004 |
| Q7 | Scorecard lost on interrupt | Accepted for the MVP; incremental writing Deferred | Delegated | §5 Deferred, §9 |
| Q8 | Golden questions | Keep the 5 existing ones | Delegated | §5, golden dataset |
| Q9 | Reference answers | "Not now (Recommended)": the expected number from `expected_sql` is the reference | User | golden dataset |

---

## Completeness Scorecard

| Category | Score | Assessment |
|----------|-------|------------|
| Problem & Context | 9/10 | Specific, grounded in code; why-now is the user's decision. |
| Business Justification | 7/10 | Adequate; single user limits breadth. |
| Users & Personas | 7/10 | One real user plus downstream phases; frequency estimated. |
| Requirements Clarity | 9/10 | Every P0 (R-001..R-012) has Given/When/Then; no pending requirements. |
| Scope Definition | 9/10 | In, out and Deferred explicit. |
| Success Criteria | 9/10 | Numeric target, method and timeframe set by the user (Q4). |
| Impact Analysis | 10/10 | Every change has a file reference; both unintentional ones resolved (Q1, Q2). |
| Dependencies | 8/10 | Few and known. |
| Risks | 8/10 | Statistical and cost risks stated with mitigations. |
| AI-Driven Profile | 10/10 | Verdict Yes with full profile. |
| Security Callouts | 10/10 | All categories triaged; 4 callouts with IDs, severity hints and flags. |
| **Overall** | **96/110** | |
