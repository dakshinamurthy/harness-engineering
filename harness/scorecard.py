"""The scorecard: one JSON file per eval run, holding the setup that produced it, one row per run and their summary.

The file is claimed before the first model call and completed after the last
(docs/adr/0001-scorecards-are-claimed-before-the-run.md).
"""

import json
import os
import re
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from harness.config import Config, ModelProfile, public_profile

SCHEMA_VERSION = 1
# How a run is graded (cant-tell-answers R-009). Only correct and declined_rightly pass.
OUTCOMES = ("correct", "wrong_number", "declined_rightly", "declined_wrongly", "failed")


@dataclass
class RunRow:
    question_id: str
    repeat: int
    passed: bool
    expected: float | None  # None for a question marked unanswerable (cant-tell-answers D-15)
    headline_value: object  # None when the run gave no answer
    steps: int
    tool_calls: int
    warnings: int
    rejected_answers: int
    tool_errors: int
    recovered_tool_calls: int
    input_tokens: object  # None, not 0, when the run reported no usage (R-007)
    output_tokens: object
    seconds: float
    failure_reason: str
    trace: str
    # Each added after the required fields with a default, so a row built without it is still valid and
    # schema_version stays 1 (explanation-check P-4, model-retry D10).
    text_rejections: int = 0
    # cant-tell-answers D-16: before the retry fields, which an older test pins as the last two.
    outcome: str = ""  # one of OUTCOMES
    reason_category: str = ""  # set only when the run finished with an accepted cannot_answer
    model_retries: int = 0
    retry_wait_seconds: float = 0


def scorecard_path(folder: Path, profile: ModelProfile, started: datetime) -> Path:
    name = f"{started:%Y%m%d-%H%M%S}-{_safe(profile.name)}-{_safe(profile.model)}.json"
    path = folder / name
    # The name is already safe; this also stops a link planted under that name
    # from carrying the write elsewhere (SC-002).
    if path.resolve().parent != folder.resolve():
        raise ValueError(f"Scorecard {path} resolves outside {folder}; nothing was run.")
    return path


def _safe(part: str) -> str:
    # Profile names and model ids come from the config and the command line, e.g. "qwen2.5:14b" or "../x" (SC-002).
    return re.sub(r"[^A-Za-z0-9.-]", "-", part)


def setup_record(config: Config, question_ids: list, repeat: int, as_of_by_question: dict) -> dict:
    """What produced the scorecard. Only public_profile output may describe the model (SC-001)."""
    return {
        "profile": public_profile(config.model),
        "limits": asdict(config.limits),
        "repeat": repeat,
        "question_ids": question_ids,
        # Says what a pass means, so a small baseline is not read as more than it is (SC-004, A2).
        # "outcome" since cant-tell-answers (D-18): a pass is a matching number or a rightly declined question,
        # and compare refuses a scorecard graded on "headline_value" against one graded this way.
        "graded_on": "outcome",
        # What an answer had to pass to be accepted. It does not change what a pass means, so the schema
        # version is unchanged (.sdlc/explanation-check/technical-design.md, D5).
        "answer_checks": ["headline_value", "answer_text"],
        "code": code_version(config.root),
        # metric-layer D-7: what the questions were answered from. New keys, so schema_version stays 1;
        # a scorecard without them is from the warehouse (D-8).
        "data_source": "curated",
        "as_of": dict(as_of_by_question),
    }


def code_version(root: Path) -> dict:
    """The commit the harness ran from, and whether any tracked file had uncommitted edits (D8)."""
    try:
        commit = _git(root, "rev-parse", "HEAD")
        # Untracked files are left out: scorecards in evals/results/ are not ignored, and one waiting
        # to be committed must not mark the code of the next eval as changed.
        status = _git(root, "status", "--porcelain", "--untracked-files=no")
    # Git missing, or a folder that is not a repository: the eval is still worth running, so the
    # version is recorded as unknown. Any other error is a bug and stays visible.
    except (FileNotFoundError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}
    return {"commit": commit.strip(), "dirty": bool(status.strip())}


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True, check=True).stdout


def summarise(rows: list) -> dict:
    """Pass counts and averages over all rows and per question, and how often each failure reason occurred."""
    by_question = {}
    for row in rows:
        by_question.setdefault(row.question_id, []).append(row)
    return {
        "overall": _tally(rows),
        "per_question": {question_id: _tally(group) for question_id, group in by_question.items()},
        "failure_reasons": dict(Counter(row.failure_reason for row in rows if not row.passed)),
    }


def _tally(rows: list) -> dict:
    return {
        # The counts sit beside the rate so a small baseline is read as k of N, not as a percentage (SC-004).
        "passed": sum(row.passed for row in rows),
        "total": len(rows),
        "pass_rate": _average([row.passed for row in rows]),
        "avg_steps": _average([row.steps for row in rows]),
        "avg_input_tokens": _average([row.input_tokens for row in rows]),
        "avg_output_tokens": _average([row.output_tokens for row in rows]),
        "avg_seconds": _average([row.seconds for row in rows]),
        # All five, zeros included, so a reader never has to tell "none" from "not counted" (cant-tell-answers D-16).
        "outcomes": {outcome: sum(row.outcome == outcome for row in rows) for outcome in OUTCOMES},
    }


def _average(values: list):
    # A run that reported no usage has null tokens; counting it as 0 would understate the cost (R-007).
    known = [value for value in values if value is not None]
    if not known:
        return None
    return round(sum(known) / len(known), 3)


def claim(path: Path, setup: dict) -> None:
    """Reserve the scorecard's name before any model call, so a clash never costs paid runs (D9)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"schema_version": SCHEMA_VERSION, "status": "incomplete",
              "started_at": datetime.now().isoformat(timespec="seconds"), "setup": setup}
    try:
        handle = path.open("x")
    except FileExistsError as error:
        raise FileExistsError(f"Scorecard {path} already exists; nothing was run. Move it or run again.") from error
    with handle:
        handle.write(_as_text(record))


def finish(path: Path, setup: dict, rows: list) -> None:
    """Complete a claimed scorecard."""
    claimed = json.loads(path.read_text())
    record = {**claimed, "status": "complete", "setup": setup, "runs": [asdict(row) for row in rows],
              "summary": summarise(rows)}
    # Written beside the scorecard and swapped in, so a reader never sees a half-written file.
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(_as_text(record))
    os.replace(temporary, path)


def _as_text(record: dict) -> str:
    return json.dumps(record, indent=2) + "\n"
