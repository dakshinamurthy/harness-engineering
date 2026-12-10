# Sign-off todo

What each merged feature still needs from the user before it is signed off. Agents add items; only the user ticks them.

## metric-layer (merged to main 2026-12-11, eae793b)

- [ ] Real-model eval before and after: "before" on 2544791 (`main^1`, warehouse, 5 questions), "after" on eae793b or later (curated lake, 6 questions), same `--model` both times. `harness compare` refuses this pair by design (D-8); compare the scorecards side by side. The user will run it towards the end (2026-12-11).
- [ ] F-1: `run_sql` can reach files and URLs outside the lake; deferred to `docs/issues/0001-run-sql-connection-reaches-outside-the-lake.md`.
- [x] Review: Approve after fix round 1; CR-3..CR-14 accepted as-is by the user (2026-12-10).
- [x] Merged to main; README updated.

## explanation-check

- [ ] TC-M01: real-model run, skipped at merge ("Merge without it", 2026-12-07; Gemini free tier too small for an eval).

## lakehouse-data

- [ ] S-1 (I-6) from its review, left for the user (`.sdlc/lakehouse-data/progress.yaml`).
