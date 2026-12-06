# Conversation log: spec

Feature: eval-baseline. Append-only record of this phase.

---

## 2026-12-06T00:00:00Z · Orchestrator · user_input

> Use Bob to build this harness

Setup answers: mode moderate, lane full pipeline, exposure personal, branch feature/eval-baseline.

---

## 2026-12-06T00:05:00Z · Orchestrator · definition_of_done

User waived the definition of done for every phase:

> Waive DoD for all phases

---

## 2026-12-06T00:06:00Z · Orchestrator · phase_start

spec phase started in a BoB sandbox (bob-spec). Prototype skipped: command-line feature, nothing to click.

---

## 2026-12-06T13:28:00Z · Subagent (spec) · subagent_question

**Q1 (blocking).** The approved design names scorecards `evals/results/<date>-<profile>-<model>.json`. A second eval run of the same profile and model on the same day would overwrite the first, and model ids such as `qwen2.5:14b` or a `--model-id` containing `/` don't make safe file names. Add the time to the name and replace unsafe characters?

Recommended: yes, e.g. `evals/results/20261206-1930-claude-claude-opus-5-5.json` (date and time, every character outside letters, digits, `.` and `-` replaced by `-`), and never overwrite an existing file. Source: approved design ("a scorecard per eval run"); `harness.toml` profile `local` model `qwen2.5:14b`.

---

## 2026-12-06T13:28:10Z · Subagent (spec) · subagent_question

**Q2 (blocking).** `harness/trace.py:16` names each trace by the second plus the question. With `--repeat`, two runs of the same question that end within one second (for example every run failing fast because the model is unreachable) append to the same trace file. Make trace names unique per run (a small change to `trace.py`, which the approved design doesn't list)?

Recommended: yes, add the repeat number to the trace file name. Source: `harness/trace.py:16-17`, `harness/loop.py:59-60` (ModelUnavailable fails a run immediately).

---

## 2026-12-06T13:28:20Z · Subagent (spec) · subagent_question

**Q3 (non-blocking, P1).** The scorecard name records only profile and model. A later change to `effort`, `recover_text_tool_calls` or `[limits]` (the comparisons the README suggests) would produce scorecards that look alike. Record the setup in each scorecard: the profile's settings without `api_key`, the limits, and the harness git commit?

Recommended: yes, as R-100. Source: README "Settings worth changing while you explore"; `harness/app.py:14-15` already writes model and limits into each trace.

---

## 2026-12-06T13:28:30Z · Subagent (spec) · subagent_question

**Q4 (non-blocking).** Success metric timeframe and models: by when should the baseline scorecards exist, and for which models?

Recommended: within 7 days after the build is merged, one committed scorecard per chosen model, 5 questions x 3 repeats each, at least one Claude profile and one local model. Source: approved design (running real evals is the user's next step; models discussed: Opus 5.5, Sonnet 5.5, llama3.2:3b, qwen2.5:14b). The models and the date are the user's call.

---

## 2026-12-06T13:28:40Z · Subagent (spec) · subagent_question

**Q5 (non-blocking).** Exit code of `harness eval` with `--repeat`: today it is 0 only when every question passed (`harness/__main__.py:52-53`).

Recommended: keep the rule, 0 only when every run passed. Source: `harness/__main__.py:53`.

---

## 2026-12-06T13:28:50Z · Subagent (spec) · subagent_question

**Q6 (non-blocking).** `--only <id>` runs a single question. Should it still write a scorecard?

Recommended: yes, and the scorecard lists the question ids it covers so a partial scorecard can't be mistaken for the baseline; you choose which scorecards to commit. Source: approved design ("a scorecard per eval run"); `harness/__main__.py:23`.

---

## 2026-12-06T13:29:00Z · Subagent (spec) · subagent_question

**Q7 (non-blocking).** If an eval run is interrupted (Ctrl-C, crash) the MVP writes the scorecard only at the end, so a half-finished paid run leaves traces but no scorecard. Accept for the MVP?

Recommended: accept; writing after every run goes to Deferred. Source: approved design describes one scorecard written per eval run.

---

## 2026-12-06T13:29:10Z · Subagent (spec) · subagent_question

**Q8 (non-blocking).** Golden dataset: the baseline runs the 5 existing golden questions only. There is no negative case (a question the agent should decline) or adversarial case. Keep the baseline to the 5 questions for now?

Recommended: yes; adding questions changes what the baseline measures, so do it as a later increment. Source: approved design ("the 5 golden questions"); `evals/golden.toml`.

---

## 2026-12-06T13:29:20Z · Subagent (spec) · subagent_question

**Q9 (non-blocking).** Reference outputs: the skill asks you, not the agent, for one good answer per happy case (GD-001..GD-003), in your words. Grading today is numeric only (`harness/evals.py:42-45`), with the expected number computed from `expected_sql`.

Recommended: leave `reference_output` empty for now; the expected number is the reference. Write prose references when the deferred "check the explanation" increment starts. Source: `harness/evals.py` docstring; deferred increments in the user's decisions.

---

## 2026-12-06T13:35:00Z · Subagent (spec) · subagent_summary

Wrote, with status DRAFT pending approval:

- `feature-spec.md` (349 lines): Enhancement; P0 R-001..R-010, P1 R-100; business justification Adequate (17/25); completeness 91/110; 9 behaviour changes, 2 of them unintentional and blocking (Q1, Q2).
- `prompt.md` (121 lines): AI-driven, surface `agent`. Mirrors the current prompt in `harness/loop.py` and `harness/tools.py`, which this feature must not change.
- `golden-data.md` (136 lines) and `golden-data.json` (194 lines): GD-001..GD-003 happy and GD-004..GD-005 edge, built from the 5 golden questions. Negative, adversarial and regression have one-line reasons instead of cases. All reference outputs are empty.

Key decisions taken from the approved design: the baseline is the 5 golden questions unchanged; `--repeat` defaults to 1; there is one scorecard per eval run under `evals/results/` and it is committed; traces stay git-ignored; `compare` is deferred.

There were no live user answers, so the checkpoints at Steps 1, 2, 4 and 8 used the recommended answers from the approved design and the code.

Open for the next phase:
- Blocking: Q1 (scorecard file name: same-day overwrite and unsafe characters) and Q2 (trace file names collide under `--repeat`).
- Non-blocking: Q3..Q9.
- Security callouts SC-001..SC-004 go to design. The `security` phase is skipped for exposure personal.
- Gap: `templates/phase-contract.md`, `templates/definition-of-done.md` and `templates/conversation-protocol.md` are not installed. Entries follow the format given in the sandbox prompt.

---

## 2026-12-06T00:20:00Z · Orchestrator · autonomy_decision

Moderate mode. Took the sandbox's recommended answer where it is clear and consistent with the approved design:

- Q1: scorecard name `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json`, unsafe characters replaced with `-`, never overwrite. Fixes a real overwrite and a `:` in `qwen2.5:14b`; refines, does not change, the approved "<date>-<profile>-<model>" name.
- Q5: exit code 0 only when every run passed. Matches today's `harness/__main__.py`.
- Q6: `--only` still writes a scorecard that lists the question ids it covers.
- Q7: losing the scorecard on interrupt is accepted for the MVP; incremental writing stays Deferred (approved design writes one scorecard per eval run).
- Q8: baseline stays on the 5 existing golden questions (approved design).

Sent to the user (scope beyond the approved design, or the user's call by BoB's rules): Q2, Q3, Q4, Q9.

---

## 2026-12-06T00:25:00Z · Orchestrator · user_input

User's answers to the questions sent to them:

> Q2 trace names: "Yes, fix it (Recommended)"
> Q3 setup record: "Yes, record setup (Recommended)"
> Q4 baseline: "Claude only"
> Q9 references: "Not now (Recommended)"

---

## 2026-12-06T13:38:30Z · Subagent (spec) · user_answer

**Q2** (trace file names unique per run under `--repeat`), relayed by the orchestrator:

> Yes, fix it (Recommended)

---

## 2026-12-06T13:38:40Z · Subagent (spec) · user_answer

**Q3** (record the setup in the scorecard), relayed by the orchestrator:

> Yes, record setup (Recommended)

---

## 2026-12-06T13:38:50Z · Subagent (spec) · user_answer

**Q4** (baseline models and date for the success metric), relayed by the orchestrator:

> Claude only

---

## 2026-12-06T13:39:00Z · Subagent (spec) · user_answer

**Q9** (reference answers for GD-001..GD-003), relayed by the orchestrator:

> Not now (Recommended)

---

## 2026-12-06T13:45:00Z · Subagent (spec) · subagent_summary

I finished the spec with the Q1–Q9 answers. Status is now **Ready for approval**.

Files:
- `feature-spec.md` is 357 lines.
- `prompt.md` (121 lines), `golden-data.md` (136 lines) and `golden-data.json` (194 lines) got small updates.

Changes:
- **R-003 (Q1):** scorecards are named `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json`. Unsafe characters become `-`. A scorecard never overwrites another and never lands outside `evals/results/`.
- **R-011, new P0 (Q3):** the scorecard records the profile settings without `api_key`, the limits, the git commit and the repeat count. This was R-100 at P1; P1 is now empty.
- **R-012, new P0 (Q2):** trace file names include the repeat number. The change is in `harness/trace.py` and `harness/app.py`.
- **R-004 (Q6):** the question ids a scorecard covers are listed, so a scorecard from `--only` can't pass for the full baseline.
- **Impacts §7a #6 and #7:** marked resolved by Q2 and Q1.
- **Success metric (Q4):** one Claude profile, 5 questions × 3 repeats, committed within 7 days of merging.
- **Golden data and prompt:** the Q8 and Q9 notes are recorded, the reference outputs are deliberately empty, and the planned model is now one Claude profile.

Completeness is 96/110, up from 91. No questions are open.

---

## 2026-12-06T00:40:00Z · Orchestrator · approval

Approved by the orchestrator in moderate mode. Evidence: DoD waived by the user; every step's Done when met (sandbox report S1–S9); no open questions (§12); highest security callout Low; user answered Q2, Q3, Q4, Q9 and the delegated answers Q1, Q5–Q8 are logged above. The user can overturn this.

---

## 2026-12-06T00:40:30Z · Orchestrator · back_prop_decision

[N] No upstream impact (delegated): spec is the first phase.

---

## 2026-12-06T00:41:00Z · Orchestrator · phase_end

Status: completed.
Artefact: feature-spec.md (357 lines), prompt.md (121), golden-data.md (136), golden-data.json (194).
Tokens: about 312k across two sandbox runs (split not reported). Model: claude-opus-5-5.

---
