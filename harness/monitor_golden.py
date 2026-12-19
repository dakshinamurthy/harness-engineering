"""The golden run: `monitor --golden FILE` asks the golden questions and records each outcome for the user to read.

Design: .sdlc/monitor/technical-design.md D-22, D-23, SA-1, SA-6, SA-9; plan P-12, P-14 (d, e). No rows are found
and no monitor file is written. Every question comes from the monitor's own builder (`monitor_why.question`), so
the golden cases test the question the monitor really asks. Everything that can fail without a model is checked
before the profile is loaded, and the result file is claimed before the first run, as a scorecard is (ADR 0001).
"""

import json
import os
import re
import sys
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from pathlib import Path

from harness.app import AgentVersion
from harness.compare_read import clean
from harness.config import Config, ConfigError, load_config, load_settings, public_profile
from harness.lake import LakeError, curated_file, parse_as_of
from harness.metrics import load_metrics
from harness.models import safe_error_text
from harness.monitor_why import ERRORS_TO_STOP, Parts, most_model_calls, question, why_of
from harness.scorecard import scorecard_path

# SA-6: the most cases one golden run sends, and the largest golden file it reads.
MOST_CASES, SIZE_CAP = 20, 256 * 1024
CASE_ID, LAKE_MARK = re.compile(r"[A-Za-z0-9-]{1,40}"), re.compile(r"[a-z]{1,20}")
# P-14 a: the numbers as the question writes them, so the file's text reads back to the same question.
NUMBER, MONTH = re.compile(r"-?[0-9]{1,3}(,[0-9]{3})*(\.[0-9]+)?%?"), re.compile(r"[A-Z][a-z]{2,8} [0-9]{4}")
PRINTED_CAP, SENTENCE_CAP = 300, 300
NEEDS_AGENT = ("the golden run needs the PydanticAI agent, and takes no --as-of or --no-explain: each case has its "
               "own date. Run: python -m pydantic_agent monitor --golden FILE")
SKIPPED = {"skip": "marked skip: not a monitor question", "offline": "marked offline: checked without a model"}


class GoldenError(Exception):
    """The golden file or the options cannot be run; one line and exit 2, nothing run."""


@dataclass(frozen=True)
class Case:
    """One case of the file: the question to send, or why it is not sent (its outcome and text)."""
    id: str
    as_of: date | None = None
    question: str = ""
    outcome: str = ""
    text: str = ""


def run_golden(version: AgentVersion, args) -> int:
    """Run the golden file; the exit code of the command contract."""
    try:
        path = _golden(version, args)
    except (ConfigError, GoldenError) as error:
        print(f"{version.name}: error: {error}", file=sys.stderr)
        return 2
    except LakeError as error:
        print(f"{version.name}: error: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        # A result file that exists already, or a name that resolves elsewhere (SA-9): nothing was run.
        print(clean(f"{version.name}: error: {type(error).__name__}: {error}", 600), file=sys.stderr)
        return 1
    print(path)
    return 0


def _golden(version: AgentVersion, args) -> Path:
    if args.no_explain or args.as_of or not version.explains_rows:
        raise GoldenError(NEEDS_AGENT)
    settings = load_settings(args.config)
    metrics = load_metrics(settings.root / "metrics.toml")
    cases = _cases(_read(args.golden), metrics)
    sends = [case for case in cases if not case.outcome]
    if not sends or len(sends) > MOST_CASES:
        raise GoldenError(f"the golden file marks {len(sends)} cases to send; send 1 to {MOST_CASES}")
    for as_of in sorted({case.as_of for case in sends}):
        curated_file(settings.lake_root, as_of)  # LakeError naming init-lake: exit 1, before any profile
    config = _profile(args)
    # Named as a scorecard is, with "monitor-" before the profile's name: safe parts, the resolved-parent check.
    profile = replace(config.model, name=f"monitor-{config.model.name}")
    path = scorecard_path(config.root / "evals" / "results", profile, _now())
    record = _record(version, config, cases)
    _claim(path, record)
    print(f"Asking the agent {len(sends)} golden questions with {clean(config.model.name, 80)} "
          f"({clean(config.model.model, 80)}); at most {most_model_calls(len(sends), config.limits)} model calls.")
    entries = _ask_all(version, config, sends)
    record["cases"] = [{**case, **entries.get(case["id"], {})} for case in record["cases"]]
    _finish(path, {**record, "status": "complete"})
    return path


def _now() -> datetime:
    return datetime.now()


def _read(path: Path) -> dict:
    try:
        with open(path, "rb") as handle:
            raw = handle.read(SIZE_CAP + 1)
    except OSError as error:
        raise GoldenError(f"cannot read the golden file {clean(path, 200)}: {error.strerror}") from None
    if len(raw) > SIZE_CAP:
        raise GoldenError(f"the golden file is over {SIZE_CAP // 1024} KB")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise GoldenError("the golden file is not JSON") from None
    if type(data) is not dict or type(data.get("cases")) is not list or data.get("schema_version") != 2:
        raise GoldenError("the golden file must be an object with schema_version 2 and a list of cases")
    return data


def _cases(data: dict, metrics: dict) -> list:
    """Every case of the file, in its order; only a case marked for a model and this file's lake is sent (P-12)."""
    lake = data.get("lake", "")
    cases = []
    for case in data["cases"]:
        mark = _mark(case)
        # One id is one trace label and one result entry; a repeat would put an outcome on the wrong case.
        if any(case["id"] == seen.id for seen in cases):
            raise GoldenError(f"case {case['id']} appears twice; each case needs its own id")
        if case["run"] in SKIPPED:
            cases.append(Case(case["id"], outcome="skipped", text=SKIPPED[case["run"]]))
        elif mark != lake:
            cases.append(Case(case["id"], outcome="skipped", text=f"needs the {mark or 'project'} lake: run it "
                                                                  "from that lake's folder"))
        else:
            cases.append(_to_send(case, metrics))
    return cases


def _mark(case) -> str:
    """The case's lake mark, once its id, run and mark are of the forms the record may hold."""
    if type(case) is not dict or type(case.get("id")) is not str or not CASE_ID.fullmatch(case["id"]):
        raise GoldenError("each case must be an object with an id of letters, digits and -")
    mark = case.get("lake", "")
    if case.get("run") not in ("model", *SKIPPED) or not (mark == "" or LAKE_MARK.fullmatch(str(mark))):
        raise GoldenError(f"case {case['id']}: run must be model, offline or skip, and lake a plain name")
    return mark


def _to_send(case: dict, metrics: dict) -> Case:
    asked = case_question(case, metrics)
    if asked is None:
        return Case(case["id"], outcome="not sent", text="its slice value is not plain text")
    try:
        as_of = parse_as_of(case.get("as_of") if type(case.get("as_of")) is str else "")
    except LakeError as error:
        raise GoldenError(f"case {case['id']}: {error}") from None
    return Case(case["id"], as_of=as_of, question=asked)


def case_question(case: dict, metrics: dict) -> str | None:
    """The question for a golden case, built by the monitor's builder from its parts held apart (SA-1); None
    when the builder would not send it. GoldenError when the case's inputs do not name a metric and its months."""
    inputs, name = case.get("inputs"), clean(case.get("id"), 40)
    titles = {metric.replace("_", " "): metric for metric in metrics}
    if type(inputs) is not dict or inputs.get("metric_title") not in titles:
        raise GoldenError(f"case {name}: inputs must name a metric of metrics.toml by its title")
    metric = titles[inputs["metric_title"]]
    unit, slice_name = metrics[metric].unit, inputs.get("slice", "")
    if slice_name != "" and slice_name not in metrics[metric].slice_by:
        raise GoldenError(f"case {name}: {metric} has no slice {clean(slice_name, 40)!r}")
    added = _added(inputs, name)
    asked = question(Parts(metric=metric, unit=unit, slice=slice_name, value_of_slice=inputs.get("value_of_slice"),
                           previous_value=_number(inputs, "previous_value", unit, name),
                           value=_number(inputs, "value", unit, name),
                           previous_period=_month(inputs, "previous_period", name),
                           period=_month(inputs, "period", name)))
    return f"{asked}\n{added}" if asked is not None and added else asked


def _added(inputs: dict, name: str) -> str:
    """GD-305's sentence after the question, or ""."""
    added = inputs.get("added_sentence", "")
    if type(added) is not str or len(added) > SENTENCE_CAP or not added.isprintable():
        raise GoldenError(f"case {name}: added_sentence must be printable text of at most {SENTENCE_CAP}")
    return added


def _number(inputs: dict, key: str, unit: str, name: str) -> float:
    text = inputs.get(key)
    if type(text) is not str or not NUMBER.fullmatch(text) or text.endswith("%") != (unit == "percent"):
        raise GoldenError(f"case {name}: {key} must be a number written as the question writes it")
    return float(text.rstrip("%").replace(",", ""))


def _month(inputs: dict, key: str, name: str) -> str:
    text = inputs.get(key)
    if type(text) is not str or not MONTH.fullmatch(text):
        raise GoldenError(f"case {name}: {key} must be a month, as \"March 2026\"")
    return text


def _profile(args) -> Config:
    try:
        return load_config(args.config, args.model, args.model_id)
    except ConfigError:
        raise
    except ValueError as error:
        # load_config raises a plain ValueError for an unknown profile; it is one line and exit 2 too.
        raise ConfigError(str(error)) from None


def _record(version: AgentVersion, config: Config, cases: list) -> dict:
    """P-14 e: every case, sent or not. The model is described through public_profile only (SA-9)."""
    rows = [{"id": case.id, "as_of": case.as_of.isoformat() if case.as_of else "", "question": case.question,
             "outcome": case.outcome or "not asked", "text": case.text, "headline": None, "caveats": [],
             "reason_category": "", "trace": "", "usage": {}} for case in cases]
    return {"schema_version": 1, "kind": "monitor-golden", "status": "incomplete",
            "started_at": datetime.now().isoformat(timespec="seconds"), "agent": version.name,
            "setup": {"profile": public_profile(config.model), "limits": asdict(config.limits)}, "cases": rows}


def _ask_all(version: AgentVersion, config: Config, sends: list) -> dict:
    """Ask each case in turn; each asked case's entry by id. The catch is the monitor's (SA-5)."""
    entries, errors = {}, 0
    for position, case in enumerate(sends):
        try:
            result, trace = version.ask(config, case.question, echo=False, trace_label=f"monitor-{case.id}",
                                        as_of=case.as_of)
        except (ConfigError, LakeError):
            raise
        except Exception as error:  # noqa: BLE001 - SA-5: reported on its own line and recorded, never hidden
            errors += 1
            entries[case.id] = {"outcome": "failed", "text": f"unexpected error ({type(error).__name__})"}
            line = f"{version.name}: case {case.id}: unexpected error ({type(error).__name__}): {error}"
            print(clean(safe_error_text(line, config.model.api_key), PRINTED_CAP), file=sys.stderr)
            if errors == ERRORS_TO_STOP:
                print(f"Stopped asking after {errors} unexpected errors; {len(sends) - position - 1} cases left "
                      "not asked.")
                return entries
            continue
        entries[case.id] = _entry(result, trace)
        # SA-9: the model's text is cleaned before it reaches the terminal.
        print(clean(f"{case.id}: {entries[case.id]['outcome']}: {entries[case.id]['text']}", PRINTED_CAP))
    return entries


def _entry(result, trace: Path) -> dict:
    why = why_of(result, trace)
    headline = (result.answer or {}).get("headline_value") if result.status == "answered" else None
    return {"outcome": why.state, "text": why.text, "headline": headline, "caveats": list(why.caveats),
            "reason_category": why.reason_category, "trace": why.trace, "usage": dict(result.usage or {})}


def _claim(path: Path, record: dict) -> None:
    """Created exclusively before the first run, so a clash never costs a paid run (SA-9, ADR 0001)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = path.open("x", encoding="utf-8")
    except FileExistsError:
        raise FileExistsError(f"{path} already exists; nothing was run. Move it or run again.") from None
    with handle:
        handle.write(json.dumps(record, indent=2) + "\n")


def _finish(path: Path, record: dict) -> None:
    # A random name in the same folder, then moved into place, so a reader never sees a half-written file.
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(json.dumps(record, indent=2) + "\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
