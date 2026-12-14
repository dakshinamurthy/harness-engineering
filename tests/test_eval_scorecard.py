"""`harness eval` end to end with a scripted model: the scorecard it leaves behind."""

import json
import shutil
from datetime import date, datetime
from pathlib import Path

import httpx2
import openai
import pytest

from harness.__main__ import main
from harness.config import Config, ModelProfile
from harness.evals import load_questions, run_evals
from harness.lake import LakeError, build_lake
from harness.models import ModelTurn, ModelUnavailable
from harness.sql_runner import connect
from tests.legacy_metric_sql import PROJECT_METRICS
from tests.test_loop import ScriptedSession, call, submit

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "evals/golden.toml"
ROW_FIELDS = ["question_id", "repeat", "passed", "expected", "headline_value", "steps", "tool_calls", "warnings",
              "rejected_answers", "tool_errors", "recovered_tool_calls", "input_tokens", "output_tokens",
              "seconds", "failure_reason", "trace", "text_rejections", "outcome", "reason_category",
              "model_retries", "retry_wait_seconds"]
PROFILE_FIELDS = {"name", "provider", "model", "effort", "max_tokens", "fallbacks",
                  "recover_text_tool_calls", "base_url"}
USAGE = {"input_tokens": 100, "output_tokens": 10}


# Each golden question's figure written by hand on the curated views, never from build_sql (metric-layer D-6).
EMEA_ORDERS = ("FROM fact_orders AS o JOIN dim_customer AS c ON c.customer_id = o.customer_id "
               "WHERE o.status = 'completed' AND c.region = 'EMEA'")
BY_HAND = {
    "emea-march": f"SELECT SUM(o.net_amount) {EMEA_ORDERS} "
                  "AND o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'",
    "emea-change": "SELECT 100.0 * (SUM(o.net_amount) FILTER (WHERE month(o.order_date) = 3) "
                   "- SUM(o.net_amount) FILTER (WHERE month(o.order_date) = 2)) "
                   f"/ SUM(o.net_amount) FILTER (WHERE month(o.order_date) = 2) {EMEA_ORDERS} "
                   "AND o.order_date BETWEEN DATE '2026-02-01' AND DATE '2026-03-31'",
    "emea-driver": "SELECT SUM(o.net_amount) FILTER (WHERE month(o.order_date) = 3) "
                   f"- SUM(o.net_amount) FILTER (WHERE month(o.order_date) = 2) {EMEA_ORDERS} "
                   "AND c.country = 'DE' AND o.channel = 'wholesale' "
                   "AND o.order_date BETWEEN DATE '2026-02-01' AND DATE '2026-03-31'",
    "completed-orders-jan": "SELECT COUNT(*) FROM fact_orders WHERE status = 'completed' "
                            "AND order_date BETWEEN DATE '2026-01-01' AND DATE '2026-01-31'",
    "online-share-april": "SELECT 100.0 * SUM(net_amount) FILTER (WHERE channel = 'online') / SUM(net_amount) "
                          "FROM fact_orders WHERE status = 'completed' "
                          "AND order_date BETWEEN DATE '2026-04-01' AND DATE '2026-04-30'",
    "march-as-of-april": "SELECT SUM(net_amount) FROM fact_orders WHERE status = 'completed' "
                         "AND order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'",
}
# The curated files of the session lake, by as-of date; filled for every test of a module that imports this.
LAKE = {}


@pytest.fixture(autouse=True)
def curated_files(curated_lake):
    LAKE.update({day.isoformat(): path for day, path in curated_lake.items()})


def curated_project(root):
    """Make `root` a project whose lake holds both curated files and whose metrics.toml is the project's (D-4).

    Built, not copied: a curated file's views read its own lake's clean layer, and the
    connection may read nothing outside that lake (issue 0001).
    """
    for day in LAKE:
        build_lake(root / "data" / "lake", date.fromisoformat(day))
    shutil.copyfile(PROJECT_METRICS, root / "metrics.toml")


def make_config(tmp_path, warehouse_path, limits, **profile_fields):
    fields = {"name": "local", "provider": "openai_compatible", "model": "qwen2.5:14b",
              "api_key": "sk-test-SECRET", **profile_fields}
    curated_project(tmp_path)
    return Config(tmp_path, warehouse_path, limits, ModelProfile(**fields))


def golden_sql(question_id):
    return BY_HAND[question_id]


def golden_value(question_id):
    """The question's figure by hand, on the curated file of its own as_of."""
    question = next(q for q in load_questions(GOLDEN) if q["id"] == question_id)
    con = connect(LAKE[question["as_of"]])
    try:
        return con.execute(BY_HAND[question_id]).fetchone()[0]
    finally:
        con.close()


def right_answer(question_id, usage=None):
    """The turns of a run that answers a golden question from SQL written by hand on its curated file."""
    turns = [call("run_sql", sql=golden_sql(question_id), purpose="answer"), submit(golden_value(question_id))]
    for turn in turns:
        turn.usage = dict(usage or {})
    return turns


def wrong_answer():
    return [call("run_sql", sql="SELECT CAST(123 AS DOUBLE) AS n", purpose="guess"), submit(123.0)]


def script(monkeypatch, turns):
    """Replace the model with scripted turns. Returns the list of sessions opened."""
    opened = []

    def open_scripted(*args):
        opened.append(ScriptedSession(turns))
        return opened[-1]

    monkeypatch.setattr("harness.app.open_session", open_scripted)
    return opened


def results(config):
    folder = config.root / "evals" / "results"
    return sorted(folder.iterdir()) if folder.exists() else []


def only_scorecard(config):
    (path,) = results(config)
    return json.loads(path.read_text())


# TC-007, GD-004
def test_one_question_gives_one_row_and_a_complete_scorecard(monkeypatch, tmp_path, warehouse_path, con, limits, capsys):
    config = make_config(tmp_path, warehouse_path, limits)
    opened = script(monkeypatch, right_answer("emea-change", USAGE))
    rows = run_evals(config, GOLDEN, "emea-change")
    card = only_scorecard(config)
    assert len(opened) == 1 and len(rows) == 1 and card["status"] == "complete"
    (row,) = card["runs"]
    assert list(row) == ROW_FIELDS
    assert (row["question_id"], row["repeat"], row["passed"], row["failure_reason"]) == ("emea-change", 1, True, "")
    assert row["expected"] == row["headline_value"] == golden_value("emea-change")
    assert (row["steps"], row["tool_calls"], row["warnings"]) == (2, 2, 0)
    assert (row["rejected_answers"], row["tool_errors"], row["recovered_tool_calls"]) == (0, 0, 0)
    assert (row["input_tokens"], row["output_tokens"]) == (200, 20) and row["seconds"] >= 0
    assert row["trace"].endswith("-r1.jsonl") and (tmp_path / "runs" / row["trace"]).is_file()
    assert card["setup"]["repeat"] == 1 and card["setup"]["question_ids"] == ["emea-change"]
    assert card["setup"]["graded_on"] == "outcome"
    assert str(results(config)[0]) in capsys.readouterr().out


def test_row_of_a_wrong_number_says_so(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, wrong_answer())
    (row,) = run_evals(config, GOLDEN, "emea-march")
    assert not row.passed and row.failure_reason == "wrong number" and row.headline_value == 123.0
    assert only_scorecard(config)["runs"][0]["failure_reason"] == "wrong number"


def test_row_of_a_failed_run_keeps_its_reason_and_null_tokens(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, [ModelUnavailable("server down")])
    run_evals(config, GOLDEN, "emea-march")
    (row,) = only_scorecard(config)["runs"]
    assert not row["passed"] and row["failure_reason"] == "server down" and row["headline_value"] is None
    assert row["input_tokens"] is None and row["output_tokens"] is None


# TC-008, amendment A4
def test_unknown_question_id_is_an_error_before_anything_is_written(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    opened = script(monkeypatch, [])
    with pytest.raises(ValueError, match="no-such-id"):
        run_evals(config, GOLDEN, "no-such-id")
    assert results(config) == [] and opened == []


# TC-009
def test_scorecard_records_the_setup_that_produced_it(monkeypatch, tmp_path, warehouse_path, con, limits):
    cards = {}
    for effort in ("low", "high"):
        config = make_config(tmp_path / effort, warehouse_path, limits, effort=effort)
        script(monkeypatch, right_answer("emea-march"))
        run_evals(config, GOLDEN, "emea-march")
        cards[effort] = only_scorecard(config)
    for effort, card in cards.items():
        assert card["schema_version"] == 1 and card["status"] == "complete"
        assert datetime.fromisoformat(card["started_at"])
        assert set(card["setup"]["profile"]) == PROFILE_FIELDS
        assert card["setup"]["profile"]["effort"] == effort
        assert card["setup"]["limits"] == limits.__dict__ and card["setup"]["repeat"] == 1


# TC-018: the root is a temporary folder, which is not a git repository
def test_scorecard_of_a_root_without_git_has_a_null_code_version(monkeypatch, tmp_path, warehouse_path, con, limits):
    config = make_config(tmp_path / "finished", warehouse_path, limits)
    script(monkeypatch, right_answer("emea-march"))
    run_evals(config, GOLDEN, "emea-march")
    finished = only_scorecard(config)
    assert finished["status"] == "complete" and finished["setup"]["code"] == {"commit": None, "dirty": None}
    stopped = make_config(tmp_path / "stopped", warehouse_path, limits)
    script(monkeypatch, [RuntimeError("bug")])
    with pytest.raises(RuntimeError, match="bug"):
        run_evals(stopped, GOLDEN, "emea-march")
    claimed = only_scorecard(stopped)
    assert claimed["status"] == "incomplete" and claimed["setup"]["code"] == {"commit": None, "dirty": None}


# TC-010
def test_unexpected_error_propagates_and_leaves_the_scorecard_incomplete(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, [RuntimeError("bug")])
    with pytest.raises(RuntimeError, match="bug"):
        run_evals(config, GOLDEN, "emea-march")
    card = only_scorecard(config)
    assert card["status"] == "incomplete" and "runs" not in card
    assert card["setup"]["question_ids"] == ["emea-march"]


# TC-011, amendment A5; metric-layer E2E-007: eval reads the curated files now, not the warehouse
def test_missing_curated_file_fails_before_the_scorecard_is_claimed(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    (tmp_path / "data" / "lake" / "curated" / "as_of=2026-05-14.duckdb").unlink()
    opened = script(monkeypatch, [])
    with pytest.raises(LakeError, match="No curated file for 2026-05-14 .* init-lake --as-of 2026-05-14"):
        run_evals(config, GOLDEN, "emea-march")
    assert results(config) == [] and opened == []


# TC-SEC-001
def test_scorecard_holds_no_key_and_no_url_credentials(monkeypatch, tmp_path, warehouse_path, con, limits):
    config = make_config(tmp_path, warehouse_path, limits, base_url="http://user:pw@host:1/v1?token=abc")
    script(monkeypatch, right_answer("emea-march"))
    run_evals(config, GOLDEN, "emea-march")
    text = results(config)[0].read_text()
    for secret in ("api_key", "sk-test-SECRET", "pw@", "token=abc"):
        assert secret not in text
    assert json.loads(text)["setup"]["profile"]["base_url"] == "http://host:1/v1"


# TC-SEC-001, review F1: the real adapter's outage message, not a scripted one
def test_unreachable_server_leaves_no_url_credentials_in_scorecard_or_trace(monkeypatch, tmp_path, warehouse_path, limits):
    def refuse(*args, **kwargs):
        # httpx2 is the HTTP library this openai SDK is built on; its error needs one of its requests.
        raise openai.APIConnectionError(request=httpx2.Request("POST", "http://host:1/v1/chat/completions"))

    monkeypatch.setattr("openai.resources.chat.completions.Completions.create", refuse)
    config = make_config(tmp_path, warehouse_path, limits, base_url="http://user:pw@host:1/v1?token=abc")
    (row,) = run_evals(config, GOLDEN, "emea-march")
    assert row.failure_reason == "Can't reach http://host:1/v1. Is the local server running?"
    card = results(config)[0].read_text()
    trace = (tmp_path / "runs" / row.trace).read_text()
    assert '"run_failed"' in trace and "Can't reach http://host:1/v1." in trace
    for text in (card, trace):
        for secret in ("pw", "token=abc", "abc", "sk-test-SECRET"):
            assert secret not in text


# R-006, review F2
def test_non_numeric_headline_value_is_a_failed_row_not_a_stopped_eval(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    guess = [call("run_sql", sql="SELECT CAST(399971.56 AS DOUBLE) AS n", purpose="guess")]
    script(monkeypatch, guess + [submit("399,971.56"), submit("about 400k")])
    run_evals(config, GOLDEN, "emea-march")
    card = only_scorecard(config)
    (row,) = card["runs"]
    assert card["status"] == "complete" and not row["passed"] and row["headline_value"] is None
    assert row["rejected_answers"] == 2 and "headline_value must be a number" in row["failure_reason"]


# R-012, review F4
def test_questions_sharing_their_first_40_characters_get_their_own_traces(monkeypatch, tmp_path, warehouse_path, limits):
    shared = "What was the net revenue of the EMEA region in the month of"
    golden = tmp_path / "golden.toml"
    golden.write_text("".join(
        f'[[question]]\nid = "{name}"\nquestion = "{shared} {month}?"\nas_of = "2026-05-14"\ntolerance = 0.01\n'
        '[question.expected]\nmetric = "completed_orders"\nfrom = "2026-01-01"\nto = "2026-01-31"\n'
        for name, month in (("emea-march", "March"), ("emea-april", "April"))))
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, [ModelUnavailable("server down")])
    first, second = run_evals(config, golden)
    assert first.trace.endswith("-emea-march-r1.jsonl") and second.trace.endswith("-emea-april-r1.jsonl")
    assert first.trace != second.trace and len(list((tmp_path / "runs").iterdir())) == 2


def command_line(monkeypatch, tmp_path, warehouse_path):
    curated_project(tmp_path)
    config_file = tmp_path / "harness.toml"
    config_file.write_text(f'default_model = "local"\n[warehouse]\npath = "{warehouse_path}"\n'
                           '[models.local]\nprovider = "openai_compatible"\nmodel = "qwen2.5:14b"\n'
                           'api_key = "sk-test-SECRET"\n')
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "eval",
                                     "--only", "emea-march", "--questions", str(GOLDEN)])


class FrozenClock:
    @staticmethod
    def now():
        return datetime(2026, 12, 6, 19, 30, 0)


# TC-004 (E2E-004)
def test_existing_scorecard_is_never_overwritten(monkeypatch, tmp_path, warehouse_path, con):
    command_line(monkeypatch, tmp_path, warehouse_path)
    monkeypatch.setattr("harness.evals.datetime", FrozenClock)
    opened = script(monkeypatch, right_answer("emea-march"))
    taken = tmp_path / "evals" / "results" / "20261206-193000-local-qwen2.5-14b.json"
    taken.parent.mkdir(parents=True)
    taken.write_text('{"keep": "me"}')
    with pytest.raises(FileExistsError, match=taken.name):
        main()
    assert taken.read_text() == '{"keep": "me"}' and opened == []
    assert list(taken.parent.iterdir()) == [taken]


@pytest.mark.parametrize("answer_right, exit_code", [(True, 0), (False, 1)])
def test_exit_code_is_zero_only_when_every_row_passed(monkeypatch, tmp_path, warehouse_path, con, answer_right, exit_code):
    command_line(monkeypatch, tmp_path, warehouse_path)
    script(monkeypatch, right_answer("emea-march") if answer_right else wrong_answer())
    assert main() == exit_code
    assert len(list((tmp_path / "evals" / "results").iterdir())) == 1


# The explanation check (.sdlc/explanation-check/test-plan.md, TC-019 to TC-022 and TC-026).
import sys  # noqa: E402
from dataclasses import asdict  # noqa: E402

from harness.scorecard import RunRow  # noqa: E402
from tests.test_answer_figures import CASE_BY_ID  # noqa: E402
from tests.test_loop import submit_golden, submit_text  # noqa: E402

ANSWER_CHECKS = ["headline_value", "answer_text"]


def script_runs(monkeypatch, runs):
    """Replace the model with one list of scripted turns per run, in order."""
    waiting = iter(runs)
    monkeypatch.setattr("harness.app.open_session", lambda *args: ScriptedSession(next(waiting)))


def march_query():
    return call("run_sql", sql=golden_sql("emea-march"), purpose="answer")


# TC-019
def test_scorecard_names_the_checks_an_answer_had_to_pass(monkeypatch, tmp_path, warehouse_path, con, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, right_answer("emea-march"))
    run_evals(config, GOLDEN, "emea-march")
    card = only_scorecard(config)
    assert card["setup"]["answer_checks"] == ANSWER_CHECKS
    assert card["setup"]["graded_on"] == "outcome" and card["schema_version"] == 1
    (row,) = card["runs"]
    assert row["passed"] and row["text_rejections"] == 0 and row["rejected_answers"] == 0


# TC-020
def test_eval_shows_an_answer_sent_back_for_an_unbacked_figure_then_accepted(
        monkeypatch, tmp_path, warehouse_path, con, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path)
    monkeypatch.setattr("sys.argv", [*sys.argv, "--repeat", "2"])
    sent_back = [march_query(), submit_golden(CASE_BY_ID["GD-020"]), submit_golden(CASE_BY_ID["GD-001"])]
    script_runs(monkeypatch, [right_answer("emea-march"), sent_back])
    assert main() == 0
    (path,) = (tmp_path / "evals" / "results").iterdir()
    card = json.loads(path.read_text())
    first, second = card["runs"]
    assert card["setup"]["answer_checks"] == ANSWER_CHECKS and card["setup"]["graded_on"] == "outcome"
    assert first["passed"] and second["passed"]
    assert (first["text_rejections"], first["rejected_answers"]) == (0, 0)
    assert (second["text_rejections"], second["rejected_answers"]) == (1, 1)
    assert list(first) == list(second) == ROW_FIELDS
    printed = [line for line in capsys.readouterr().out.splitlines() if line.startswith("PASS")]
    assert printed == [
        f"PASS  {'emea-march':<22} repeat {row['repeat']}/2  correct           expected {row['expected']:,.2f}  "
        f"got {row['headline_value']}  steps {row['steps']}  calls {row['tool_calls']}  "
        f"warnings {row['warnings']}  {row['trace']}" for row in (first, second)]


# TC-021
def test_a_run_that_ends_on_text_rejections_is_a_failed_row_with_that_reason(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, [march_query(), submit_text("Up 12.4% on February."), submit_text("Up 12.5% on February.")])
    run_evals(config, GOLDEN, "emea-march")
    card = only_scorecard(config)
    (row,) = card["runs"]
    assert not row["passed"] and row["text_rejections"] == 2 and row["rejected_answers"] == 2
    assert row["failure_reason"].startswith("Answer rejected 2 times. Last reason: these figures")
    assert card["summary"]["failure_reasons"] == {row["failure_reason"]: 1}


# TC-022
# After the merge with model-retry its two fields follow, so text_rejections is no longer the very last.
def test_text_rejections_follows_the_required_row_fields_and_defaults_to_0():
    row = RunRow(question_id="emea-march", repeat=1, passed=True, expected=1.0, headline_value=1.0, steps=2,
                 tool_calls=2, warnings=0, rejected_answers=0, tool_errors=0, recovered_tool_calls=0,
                 input_tokens=None, output_tokens=None, seconds=0.1, failure_reason="", trace="t.jsonl")
    assert row.text_rejections == 0
    assert list(asdict(row)) == ROW_FIELDS and ROW_FIELDS[ROW_FIELDS.index("trace") + 1] == "text_rejections"


# TC-026
def test_readme_states_the_text_check_and_its_limits():
    readme = (ROOT / "README.md").read_text()
    (verification,) = [line for line in readme.splitlines() if line.startswith("| Verification |")]
    assert "`harness/answer_figures.py`" in verification and "`harness/checks.py`" in verification
    # The README wraps its lines, so each paragraph is read as one line.
    paragraphs = [" ".join(paragraph.split()) for paragraph in readme.split("\n\n")]
    (rule,) = [paragraph for paragraph in paragraphs if "a cited query returned the figure" in paragraph]
    for checked in ("`answer`", "caveat", "cited", "0.5%", "5%", "rounding"):
        assert checked in rule, checked
    for skipped in ("whole numbers", "100", "years", "dates", "ids", "backticks", "words"):
        assert skipped in rule, skipped
    assert "not that the explanation is right" in rule
    scorecards = paragraphs[paragraphs.index("Evals and scorecards:"):paragraphs.index("## Compare two scorecards")]
    (fields,) = [paragraph for paragraph in scorecards if "`answer_checks`" in paragraph]
    assert "`text_rejections`" in fields and '`["headline_value", "answer_text"]`' in fields
    assert "`graded_on` is `outcome`" in fields


def busy():
    return ModelUnavailable("Model server error 429: slow down", status=429)


# model-retry TC-019
def test_eval_row_of_a_retried_run_passes_and_records_the_retry(monkeypatch, tmp_path, warehouse_path, con, capsys,
                                                                 no_real_waiting):
    command_line(monkeypatch, tmp_path, warehouse_path)
    script(monkeypatch, [busy(), *right_answer("emea-march")])
    assert main() == 0
    (path,) = (tmp_path / "evals" / "results").iterdir()
    (row,) = json.loads(path.read_text())["runs"]
    assert row["passed"] and row["failure_reason"] == "" and row["steps"] == 2
    assert (row["model_retries"], row["retry_wait_seconds"]) == (1, 15) and no_real_waiting == [15]
    expected = golden_value("emea-march")
    # An eval run is quiet, but a wait is announced (amendment A1); the row's line has no new column.
    assert capsys.readouterr().out.splitlines() == [
        "1 runs (1 questions x 1) with local (qwen2.5:14b)",
        "model_retry  emea-march-r1  429: waiting 15s (retry 1 of 3)",
        f"PASS  {'emea-march':<22} repeat 1/1  correct           expected {expected:,.2f}  got {expected}  "
        f"steps 2  calls 2  warnings 0  {row['trace']}",
        "",
        f"Scorecard: {path}",
        "local (qwen2.5:14b): 1/1 passed",
        "Outcomes: correct 1, wrong_number 0, declined_rightly 0, declined_wrongly 0, failed 0"]


# model-retry TC-020: the limits fixture leaves the retry settings at their defaults (3 retries; 15, 30, 60 s)
def test_eval_row_of_a_run_that_gave_up_fails_with_the_reason_and_its_counts(monkeypatch, tmp_path, warehouse_path,
                                                                              limits, no_real_waiting):
    config = make_config(tmp_path, warehouse_path, limits)
    opened = script(monkeypatch, [busy(), busy(), busy(), busy()])
    run_evals(config, GOLDEN, "emea-march")
    card = only_scorecard(config)
    (row,) = card["runs"]
    assert card["status"] == "complete" and not row["passed"] and row["headline_value"] is None
    assert row["failure_reason"] == "Model server error 429: slow down (after 3 retries)"
    assert row["failure_reason"].endswith(" (after 3 retries)")
    assert (row["model_retries"], row["retry_wait_seconds"]) == (3, 105)
    assert opened[0].turns == [] and no_real_waiting == [15, 30, 60]
    assert card["summary"]["failure_reasons"] == {row["failure_reason"]: 1}


# model-retry TC-021
def test_retry_fields_are_last_default_to_zero_and_keep_schema_version_1(monkeypatch, tmp_path, warehouse_path, con,
                                                                         limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, right_answer("emea-march"))
    (row,) = run_evals(config, GOLDEN, "emea-march")
    last_two = list(type(row).__dataclass_fields__.values())[-2:]
    assert [(field.name, field.type, field.default) for field in last_two] == [
        ("model_retries", int, 0), ("retry_wait_seconds", float, 0)]
    card = only_scorecard(config)
    assert card["schema_version"] == 1
    assert list(card["runs"][0])[-2:] == ROW_FIELDS[-2:] == ["model_retries", "retry_wait_seconds"]
    assert (card["runs"][0]["model_retries"], card["runs"][0]["retry_wait_seconds"]) == (0, 0)
    assert "retries" not in json.dumps(card["summary"])


# model-retry TC-022
def test_readme_names_the_retried_statuses_both_settings_and_both_fields():
    readme = (ROOT / "README.md").read_text()
    for status in ("429", "500", "502", "503", "504", "529"):
        assert status in readme
    for name in ("max_model_retries", "model_retry_waits", "model_retries", "retry_wait_seconds"):
        assert f"`{name}`" in readme
