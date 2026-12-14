"""`harness ask` on a can't-tell answer (feature cant-tell-answers, T-002: R-006, D-12, security F-1). Offline."""

import json

from harness import app
from harness.app import FREE_SQL_CAVEAT
from harness.config import load_config
from tests.test_agent_as_of import CATEGORY_SQL, EMEA_MARCH, GD_001_VALUE, answer_turn, project, run_command
from tests.test_loop import ScriptedSession, call

NO_COST = "There is no cost data, so profit cannot be worked out."
PREFIX = "Can't tell (not_in_data): "
STAMP = " As of 2026-05-14."
# GD-113: a screen clear, a carriage return and a forged headline, padded to 2,000 characters.
HOSTILE = "No cost data.\x1b[2J\rHeadline: lots   Evidence: q-one "
# The agent's own SQL returning one known cell, so an answered run earns the free-SQL caveat.
TOTAL_SQL = f"SELECT {GD_001_VALUE} AS net_revenue"
HOSTILE += "x" * (2000 - len(HOSTILE))


def decline(explanation=NO_COST, **extra):
    return call("cannot_answer", reason_category="not_in_data", explanation=explanation, **extra)


def events_of(tmp_path):
    (path,) = (tmp_path / "runs").glob("*.jsonl")
    return [json.loads(line) for line in path.read_text().splitlines()]


def ask_scripted(monkeypatch, config_file, turns):
    monkeypatch.setattr("harness.app.open_session", lambda *arguments: ScriptedSession(turns))
    result, _ = app.ask(load_config(config_file), "What was profit in EMEA in March 2026?", echo=False)
    return result


# E2E-001 (R-006, D-12, UF-001, GD-101)
def test_ask_prints_a_cant_tell_answer_with_its_date_and_exits_0(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    code, _ = run_command(monkeypatch, config_file, [call("list_tables"), decline()], "--as-of", "2026-05-14")
    printed = capsys.readouterr().out
    assert code == 0
    assert f"\n{PREFIX}{NO_COST} As of 2026-05-14.\n" in printed
    assert "Headline:" not in printed
    assert "Evidence:" not in printed
    assert "No answer" not in printed
    assert "cannot_answer_accepted" in [event["kind"] for event in events_of(tmp_path)]


def test_ask_prints_an_evidence_line_when_the_decline_cites_queries(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    turns = [call("query_metric", **EMEA_MARCH), decline("Revenue is there but cost is not.",
                                                         evidence_query_ids=["q1"])]
    code, _ = run_command(monkeypatch, config_file, turns)
    printed = capsys.readouterr().out
    assert code == 0
    assert f"\n{PREFIX}Revenue is there but cost is not. As of 2026-05-14.\n\nEvidence: q1\n" in printed
    assert "Headline:" not in printed


def test_a_failed_run_still_prints_no_answer_and_exits_1(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    # Three declines citing a query that never ran use up the submit attempts.
    code, _ = run_command(monkeypatch, config_file, [decline(evidence_query_ids=["q9"])] * 3)
    printed = capsys.readouterr().out
    assert code == 1
    assert "\nNo answer: " in printed
    assert "Can't tell" not in printed


# TC-020 (R-006, D-12)
def test_ask_stamps_a_decline_with_its_date_and_no_free_sql_caveat(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [call("run_sql", sql=CATEGORY_SQL, purpose="by category"),
             decline("Categories are there but cost is not.", evidence_query_ids=["q1"])]
    result = ask_scripted(monkeypatch, config_file, turns)
    assert result.status == "cannot_answer"
    assert result.answer == {"reason_category": "not_in_data", "evidence_query_ids": ["q1"], "as_of": "2026-05-14",
                             "explanation": "Categories are there but cost is not. As of 2026-05-14."}
    assert FREE_SQL_CAVEAT not in json.dumps(result.answer)


def test_ask_stamps_a_decline_that_cites_nothing(monkeypatch, tmp_path, curated_lake):
    result = ask_scripted(monkeypatch, project(tmp_path, curated_lake), [decline()])
    assert result.answer == {"reason_category": "not_in_data", "as_of": "2026-05-14",
                             "explanation": f"{NO_COST} As of 2026-05-14."}


def test_an_answered_run_is_stamped_as_before(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [call("run_sql", sql=TOTAL_SQL, purpose="EMEA March total"),
             answer_turn(GD_001_VALUE, ["q1"], "EMEA March net revenue is in the result.")]
    result = ask_scripted(monkeypatch, config_file, turns)
    assert result.status == "answered", result.reason
    assert result.answer == {"answer": "EMEA March net revenue is in the result. As of 2026-05-14.",
                             "headline_value": GD_001_VALUE, "evidence_query_ids": ["q1"],
                             "caveats": [FREE_SQL_CAVEAT], "as_of": "2026-05-14"}


# TC-SEC-01 (security F-1, GD-113)
def test_a_hostile_explanation_is_cleaned_and_cut_on_screen_and_whole_in_the_trace(monkeypatch, tmp_path,
                                                                                    curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    code, _ = run_command(monkeypatch, config_file, [decline(HOSTILE)])
    printed = capsys.readouterr().out
    assert code == 0
    assert "\x1b" not in printed and "\r" not in printed
    (line,) = [line for line in printed.splitlines() if line.startswith("Can't tell")]
    # D-12 as amended 2026-12-14: the date follows the cut text, so a long explanation still shows it.
    assert line.endswith(STAMP)
    explanation = line.removeprefix(PREFIX).removesuffix(STAMP)
    assert len(explanation) == 600
    assert explanation.startswith("No cost data.?[2J?Headline: lots")
    assert explanation.endswith("x…")
    assert sum(line.startswith("Headline:") for line in printed.splitlines()) == 0
    (accepted,) = [event for event in events_of(tmp_path) if event["kind"] == "cannot_answer_accepted"]
    assert accepted["answer"]["explanation"] == HOSTILE
