# Eval baseline — technical design

Status: Ready for approval · Spec: [feature-spec.md](feature-spec.md) · Date: 2026-12-06

## TL;DR

`harness eval --repeat N` runs each golden question N times and writes one scorecard JSON file to `evals/results/`.
Each run reports four new measurements from the loop. A new module, `harness/scorecard.py`, owns the scorecard.
Three existing bugs found in spec are fixed on the way: trace names that collide under repeats, scorecard names that could overwrite, and the `api_key` written into traces.
No new dependency. About 200 new lines of code and 150 of tests.

## MVP scope

In: R-001 to R-012. Out (unchanged from the spec): a `compare` command, running the real evals, new golden questions, grading beyond the headline number.

## Decision log

| # | Decision | Why | By |
|---|---|---|---|
| D1 | `RunResult` gains `seconds`, `rejected_answers`, `tool_errors`, `recovered_tool_calls`. `AgentRun` counts on the result; `run_agent` times the run with `time.monotonic`. | The counters already exist on `AgentRun` (`harness/loop.py:50-51`) but are lost when the run ends. | Agent |
| D2 | An eval run's trace name ends in `-r<N>`, from an optional `label` on `Trace` passed through `ask`. | Trace names only go to the second (`harness/trace.py:16`), so fast repeats share a file. | Agent (R-012 set by user) |
| D3 | `base_url` is recorded without its `user:password@` part or query string. | R-008. | Agent |
| D4 | `--repeat` below 1 is refused in `__main__.py` by the argument parser, before the config or any model is loaded. | R-002. | Agent |
| D5 | The scorecard carries `schema_version: 1` and `started_at`. | A later `compare` command can tell formats apart. | Agent |
| D6 | New module `harness/scorecard.py` owns rows, summary, setup record and the file. `evals.py` keeps running and grading. | One concept per module; `evals.py` stays small. | User (Q1) |
| D7 | Tests drive the real eval loop by replacing `harness.app.open_session` with `ScriptedSession` (pytest `monkeypatch`). | Exercises the real `ask`, trace and toolbox with no test-only parameter in production code. | User (Q2) |
| D8 | The setup records `commit` and `dirty`. If git can't be read, both are null and the eval still runs. | A commit alone misdescribes code with uncommitted edits. | User (Q3) |
| D9 | The scorecard file name is claimed (exclusive create) before the first run. A clash stops the eval before any model call. | A clash found at the end would throw away paid runs. | User (Q4) |
| D10 | `ask` logs the profile without secrets, using the same function as the scorecard. | Fixes SC-001 in traces; one line in a file already changed. Goes slightly beyond the spec. | User (Q5) |

## How it works

```mermaid
sequenceDiagram
    participant CLI as __main__
    participant E as evals.run_evals
    participant S as scorecard
    participant A as app.ask
    CLI->>E: config, questions, only, repeat
    E->>S: claim(path, setup)
    Note over S: exclusive create, status "incomplete". Clash: stop here.
    loop each question
        E->>E: expected_value (once per question)
        loop repeat 1..N
            E->>A: ask(question, trace_label="r<N>")
            A-->>E: RunResult, trace path
            E->>E: grade → RunRow, print PASS/FAIL line
        end
    end
    E->>S: finish(path, setup, rows)
    Note over S: summary added, status "complete", file replaced
    E-->>CLI: rows
    CLI->>CLI: exit 0 only if every row passed
```

*Caption: one eval run. The file exists from the start; it is complete only after the last run.*

### Scorecard file

Name: `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json`. In the profile and model parts, every character outside `A-Za-z0-9.-` becomes `-`. The resolved path must be inside `evals/results/`, or the eval stops with an error.

```json
{
  "schema_version": 1,
  "status": "complete",
  "started_at": "2026-12-06T19:30:12",
  "setup": {
    "profile": {"name": "claude", "provider": "anthropic", "model": "claude-opus-5-5", "effort": "high",
                "max_tokens": 16000, "fallbacks": "default", "recover_text_tool_calls": false, "base_url": ""},
    "limits": {"max_steps": 20, "...": "..."},
    "code": {"commit": "23e8971…", "dirty": false},
    "repeat": 3,
    "question_ids": ["emea-march", "emea-change", "..."]
  },
  "runs": [
    {"question_id": "emea-march", "repeat": 1, "passed": true, "expected": 399971.0, "headline_value": 399971.0,
     "steps": 6, "tool_calls": 5, "warnings": 0, "rejected_answers": 0, "tool_errors": 0, "recovered_tool_calls": 0,
     "input_tokens": 41200, "output_tokens": 1900, "seconds": 38.2, "failure_reason": "", "trace": "20261206-193012-…-r1.jsonl"}
  ],
  "summary": {
    "overall":      {"passed": 13, "total": 15, "pass_rate": 0.867, "avg_steps": 6.4, "avg_input_tokens": 40100, "avg_output_tokens": 1850, "avg_seconds": 36.0},
    "per_question": {"emea-march": {"passed": 3, "total": 3, "pass_rate": 1.0, "avg_steps": 6.0, "...": "..."}},
    "failure_reasons": {"wrong number": 2}
  }
}
```

Rules:

- `failure_reason` is the run's own reason, or `"wrong number"` when the run answered with a value that doesn't match. Empty when passed.
- `input_tokens` and `output_tokens` are null when the run reported no usage (R-007). Token averages skip null rows; an average over no rows is null.
- The claimed file holds `schema_version`, `status: "incomplete"`, `started_at` and `setup`. `finish` writes the full scorecard to a temporary file in the same folder and replaces the claimed file, so a reader never sees a half-written scorecard.

## Changes by layer

| File | Change |
|---|---|
| `harness/loop.py` | `RunResult` gains the four fields (D1). `AgentRun` drops its own `tool_errors` and counts on the result. `rejected_answers` rises each time `_submit` rejects. `recovered_tool_calls` rises by the number of calls in a turn marked `recovered_from_text`. `run_agent` sets `seconds`. `submit_attempts` stays as the budget counter. |
| `harness/config.py` | New `public_profile(profile) -> dict`: the R-011 fields, no `api_key`, `base_url` cleaned (D3). |
| `harness/trace.py` | `Trace(folder, question, echo, label="")`; a label is appended to the file name. |
| `harness/app.py` | `ask(config, question, echo=True, trace_label="")`. `run_start` logs `public_profile(config.model)` (D10). |
| `harness/scorecard.py` (new) | `RunRow` dataclass; `scorecard_path(folder, profile, started)`; `code_version(root)` (`git rev-parse HEAD`, `git status --porcelain`); `claim(path, setup)`; `summarise(rows)`; `finish(path, setup, rows)`. |
| `harness/evals.py` | `Grade` is replaced by `RunRow` (one name for one concept). `grade_one` takes the precomputed expected value and the repeat number. `run_evals(config, path, only, repeat)` claims, loops, prints one line per run with its repeat number, finishes, prints the path, returns the rows. |
| `harness/__main__.py` | `eval --repeat N` (default 1, a parser type that refuses values below 1). Exit rule unchanged, over all rows. |
| `.gitignore`, `README.md` | `evals/results/` is not ignored, so chosen scorecards can be committed. README gains the `--repeat` example and the scorecard location. |

All files stay under the code limits: `loop.py` about 165 lines, `scorecard.py` about 130, `evals.py` about 80.

## Architecture changes

One new module with a small interface (`claim`, `finish`, `RunRow`). No ADR-worthy change to the layers in the README. After approval I'll propose one short ADR: "scorecards are claimed before the run and are the unit a future compare command reads".

## Security, reliability, performance

- **Secrets (SC-001, R-008)**: only `public_profile` output reaches a scorecard or a trace. A test writes a scorecard from a profile with a known key and asserts the key's value is absent from the file.
- **Paths (SC-002)**: sanitised name plus the resolved-path check; exclusive create means no overwrite.
- **Failures (R-006)**: `ModelUnavailable` is raised in `session.step()` and already becomes a failed result in the loop (`harness/loop.py:59`). Budget failures and refusals do the same. Any other exception is a bug: it propagates, and the claimed file stays marked `incomplete`. Nothing is swallowed.
- **Git**: `code_version` catches only a missing git binary and a non-zero exit, and returns nulls for both.
- **Performance**: the expected value is computed once per question instead of once per run. Runs stay sequential.

## Testing

| Test | Covers |
|---|---|
| Scripted run: one tool error, one rejected answer, then accepted; a recovered turn with 2 calls | R-001 |
| Parser refuses `--repeat 0` | R-002 |
| Name sanitising (`qwen2.5:14b`, `../x/y`); claim on an existing file raises and leaves it unchanged | R-003 |
| Eval over 2 questions × 3 repeats with patched `open_session` (A 2/3, B 0/3): rows, question ids, summary counts, averages, failure reasons | R-004, R-005, R-009 |
| Scripted model raising `ModelUnavailable`, repeat 2: 2 failed rows, file written, rows not all passed | R-006, R-010 |
| A run with no usage: null tokens, average over the others | R-007 |
| Scorecard text holds no `api_key` field or value; `base_url` credentials removed; trace `run_start` holds no key | R-008, D10 |
| Setup record: profile fields, limits, repeat; `code_version` in a non-git folder returns nulls | R-011 |
| Two traces for one question in the same second have different names | R-012 |

All tests are offline and use the existing `ScriptedSession` and warehouse fixture. The golden dataset needs no change.

## Rollout

Local tool; no migration. `harness eval` without `--repeat` behaves as today, plus a scorecard file. The user runs the Claude baseline (5 questions × 3 repeats) after merge.

## Source control

| Repo | Branch | Base | Created at |
|---|---|---|---|
| data-agent-harness | feature/eval-baseline | main | pending — set by orchestrator |

## Stacks in scope

backend (Python, pytest).

## Amendments approved in the plan phase (2026-12-06, user: "Accept and approve")

These override anything above or in the spec that disagrees.

- **A1 File name has seconds**: `evals/results/<YYYYmmdd-HHMMSS>-<profile>-<model>.json` (was `HHMM`), so a rerun in the same minute is not refused.
- **A2 `graded_on`**: the setup record holds `"graded_on": "headline_value"`.
- **A3 No upper bound on `--repeat`**; one line before the first run prints the run count, profile and model (P-3).
- **A4 Empty selection** (unknown `--only`): error before the claim, no file written (P-1).
- **A5 Claim order**: all expected values are computed before the file is claimed (P-2).
- `.gitignore` needs no change.
