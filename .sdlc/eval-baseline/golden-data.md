# Golden Dataset — Eval baseline

> Generated during `spec`. Refined during `design`
> and `security`. Cited by every AI-driven TC in
> `test-plan.md`. Snapshot tests in `build` load the JSON sidecar (`golden-data.json`, kept identical).
> **Status: DRAFT** (spec).

Source: evals/golden.toml at commit 23e8971; the 5 golden questions are the baseline (approved design). Expected numbers are not written here: the eval computes them from each question's `expected_sql` at eval time, as it does today.

## Coverage Matrix

| GD ID  | Category | Title | R-NNN | SC-NNN | KB Pattern | Notes |
|--------|----------|-------|-------|--------|------------|-------|
| GD-001 | happy | EMEA net revenue, March 2026 | R-002, R-004, R-005 | — | — | golden question `emea-march` |
| GD-002 | happy | Completed orders in January 2026 | R-002, R-004, R-005 | — | — | golden question `completed-orders-jan` |
| GD-003 | happy | Online share of April 2026 net revenue | R-002, R-004, R-005 | — | — | golden question `online-share-april` |
| GD-004 | edge | EMEA percent change, February to March 2026 | R-002, R-004, R-005 | — | — | golden question `emea-change` |
| GD-005 | edge | Driver of the March EMEA drop (country, channel, size) | R-002, R-004, R-005 | — | — | golden question `emea-driver` |

### Categories with no case

| Category | Reason |
|---|---|
| negative | Not applicable for the MVP: golden.toml has no question the agent should decline, and adding one changes what the baseline measures. Q8 (resolved): keep the 5 existing golden questions. |
| adversarial | Not applicable for the MVP: questions are written by the user and tool output comes from the local synthetic warehouse, so there is no untrusted text to inject; security review is skipped for exposure personal. Q8 (resolved): keep the 5 existing golden questions. |
| regression | No knowledge base configured, so no KB pattern matches. The planted traps (status filter, refund fan-out) are already exercised by GD-001 to GD-005 through expected_sql. |

## GD-001 — EMEA net revenue, March 2026

- **Category**: happy
- **Golden question**: `emea-march` in `evals/golden.toml`
- **Linked requirements**: R-002, R-004, R-005
- **Inputs** (matches `prompt.md` User Prompt Template placeholder `{{question}}`):
  ```json
  {"question": "What was total net revenue in EMEA in March 2026?"}
  ```
- **Expected Output Contract** (from `prompt.md` §Output Contract):
  - run status is 'answered'
  - submit_answer has answer, headline_value (number), evidence_query_ids (non-empty), caveats
  - every evidence_query_id names a successful run_sql in the same run
  - headline_value vs expected within tolerance 0.01 (relative), expected computed from evals/golden.toml [emea-march].expected_sql at eval time
- **Expected Assertions** (on the scorecard row of each repeat):
  - `scorecard row exists for every repeat with question_id == 'emea-march'`
  - `row.passed == is_match(row.expected, row.headline_value, question)`
  - `row.expected == expected_value(config, question)`
  - `row.failure_reason == '' when row.passed, non-empty otherwise`
- **Reference output**: none (Q9, user: "Not now"; the expected number is the reference)
- **Notes**: Traps: test/cancelled orders and refund fan-out must be excluded; covered by expected_sql using the net_revenue metric. reference_output intentionally empty (Q9, user: "Not now"): the expected number from expected_sql is the reference.

## GD-002 — Completed orders in January 2026

- **Category**: happy
- **Golden question**: `completed-orders-jan` in `evals/golden.toml`
- **Linked requirements**: R-002, R-004, R-005
- **Inputs** (matches `prompt.md` User Prompt Template placeholder `{{question}}`):
  ```json
  {"question": "How many completed orders were placed in January 2026?"}
  ```
- **Expected Output Contract** (from `prompt.md` §Output Contract):
  - run status is 'answered'
  - submit_answer has answer, headline_value (number), evidence_query_ids (non-empty), caveats
  - every evidence_query_id names a successful run_sql in the same run
  - headline_value vs expected within tolerance 0.0 (relative), expected computed from evals/golden.toml [completed-orders-jan].expected_sql at eval time
- **Expected Assertions** (on the scorecard row of each repeat):
  - `scorecard row exists for every repeat with question_id == 'completed-orders-jan'`
  - `row.passed == is_match(row.expected, row.headline_value, question)`
  - `row.expected == expected_value(config, question)`
  - `row.failure_reason == '' when row.passed, non-empty otherwise`
- **Reference output**: none (Q9, user: "Not now"; the expected number is the reference)
- **Notes**: Exact count (tolerance 0). Trap: only status = 'completed' counts. reference_output intentionally empty (Q9, user: "Not now"): the expected number from expected_sql is the reference.

## GD-003 — Online share of April 2026 net revenue

- **Category**: happy
- **Golden question**: `online-share-april` in `evals/golden.toml`
- **Linked requirements**: R-002, R-004, R-005
- **Inputs** (matches `prompt.md` User Prompt Template placeholder `{{question}}`):
  ```json
  {"question": "What percent of April 2026 net revenue came from the online channel?"}
  ```
- **Expected Output Contract** (from `prompt.md` §Output Contract):
  - run status is 'answered'
  - submit_answer has answer, headline_value (number), evidence_query_ids (non-empty), caveats
  - every evidence_query_id names a successful run_sql in the same run
  - headline_value vs expected within tolerance 0.02 (relative), expected computed from evals/golden.toml [online-share-april].expected_sql at eval time
- **Expected Assertions** (on the scorecard row of each repeat):
  - `scorecard row exists for every repeat with question_id == 'online-share-april'`
  - `row.passed == is_match(row.expected, row.headline_value, question)`
  - `row.expected == expected_value(config, question)`
  - `row.failure_reason == '' when row.passed, non-empty otherwise`
- **Reference output**: none (Q9, user: "Not now"; the expected number is the reference)
- **Notes**: Percent value; tolerance 2%. reference_output intentionally empty (Q9, user: "Not now"): the expected number from expected_sql is the reference.

## GD-004 — EMEA percent change, February to March 2026

- **Category**: edge
- **Golden question**: `emea-change` in `evals/golden.toml`
- **Linked requirements**: R-002, R-004, R-005
- **Inputs** (matches `prompt.md` User Prompt Template placeholder `{{question}}`):
  ```json
  {"question": "By what percent did EMEA net revenue change from February to March 2026?"}
  ```
- **Expected Output Contract** (from `prompt.md` §Output Contract):
  - run status is 'answered'
  - submit_answer has answer, headline_value (number), evidence_query_ids (non-empty), caveats
  - every evidence_query_id names a successful run_sql in the same run
  - headline_value vs expected within tolerance 0.02 (relative), expected computed from evals/golden.toml [emea-change].expected_sql at eval time
- **Expected Assertions** (on the scorecard row of each repeat):
  - `scorecard row exists for every repeat with question_id == 'emea-change'`
  - `row.passed == is_match(row.expected, row.headline_value, question)`
  - `row.expected == expected_value(config, question)`
  - `row.failure_reason == '' when row.passed, non-empty otherwise`
- **Reference output**: none (Q9, user: "Not now"; the expected number is the reference)
- **Notes**: Negative percent (planted drop of about 36%); sign matters (no compare = abs). reference_output intentionally empty (Q9, user: "Not now"): the expected number from expected_sql is the reference.

## GD-005 — Driver of the March EMEA drop (country, channel, size)

- **Category**: edge
- **Golden question**: `emea-driver` in `evals/golden.toml`
- **Linked requirements**: R-002, R-004, R-005
- **Inputs** (matches `prompt.md` User Prompt Template placeholder `{{question}}`):
  ```json
  {"question": "Why did EMEA net revenue drop in March 2026? Name the country and channel that drove it and the size of its drop versus February."}
  ```
- **Expected Output Contract** (from `prompt.md` §Output Contract):
  - run status is 'answered'
  - submit_answer has answer, headline_value (number), evidence_query_ids (non-empty), caveats
  - every evidence_query_id names a successful run_sql in the same run
  - abs(headline_value) vs abs(expected) within tolerance 0.02 (relative), expected computed from evals/golden.toml [emea-driver].expected_sql at eval time
- **Expected Assertions** (on the scorecard row of each repeat):
  - `scorecard row exists for every repeat with question_id == 'emea-driver'`
  - `row.passed == is_match(row.expected, row.headline_value, question)`
  - `row.expected == expected_value(config, question)`
  - `row.failure_reason == '' when row.passed, non-empty otherwise`
- **Reference output**: none (Q9, user: "Not now"; the expected number is the reference)
- **Notes**: Multi-part question; only the size of the DE wholesale drop is graded, either sign accepted (compare = abs). Country and channel are not graded (deferred increment). reference_output intentionally empty (Q9, user: "Not now"): the expected number from expected_sql is the reference.
