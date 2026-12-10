"""A temporary refusal waits and is retried; the trace and the run result show it (model-retry T-002)."""

import dataclasses
import json

import httpx2
import openai
import pytest

from harness.loop import run_agent
from harness.models import ModelUnavailable
from harness.models.openai_compatible_model import OpenAICompatibleSession
from tests.conftest import warehouse_toolbox
from harness.trace import Trace
from tests.test_api_key_env import FAKE_KEY
from tests.test_loop import EMEA_MARCH, ScriptedSession, call, march_total, run, submit
from tests.test_model_errors import LOCAL, OPENAI_REQUEST, refused

BUSY = "Model server error 429: slow down"


def busy(status=429, retry_after=None):
    return ModelUnavailable(f"Model server error {status}: slow down", status=status, retry_after=retry_after)


def good_turns(con):
    return [call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(march_total(con))]


def retry_events(tmp_path):
    (trace,) = tmp_path.glob("*.jsonl")
    lines = [json.loads(line) for line in trace.read_text().splitlines()]
    return [line for line in lines if line["kind"] == "model_retry"]


# TC-008
def test_a_429_then_success_answers_with_one_retry_and_the_same_steps(con, limits, tmp_path, no_real_waiting):
    result, session = run(con, limits, tmp_path, [busy(), *good_turns(con)])
    assert result.status == "answered" and result.steps == 2
    assert (result.model_retries, result.retry_wait_seconds) == (1, 15)
    assert no_real_waiting == [15] and session.turns == []


# TC-009
@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 529])
def test_each_temporary_status_is_retried(con, limits, tmp_path, no_real_waiting, status):
    result, _ = run(con, limits, tmp_path, [busy(status), *good_turns(con)])
    assert result.status == "answered" and result.model_retries == 1 and no_real_waiting == [15]


# TC-009
@pytest.mark.parametrize("status", [400, 401, 403, 404, None])
def test_any_other_failure_fails_after_one_call_with_its_reason_unchanged(
        con, limits, tmp_path, no_real_waiting, status):
    result, session = run(con, limits, tmp_path, [busy(status), *good_turns(con)])
    assert result.status == "failed" and result.reason == f"Model server error {status}: slow down"
    assert len(session.turns) == 2 and no_real_waiting == []
    assert (result.model_retries, result.retry_wait_seconds, result.steps) == (0, 0, 1)


# TC-010
def test_three_failures_then_success_wait_15_30_60(con, limits, tmp_path, no_real_waiting):
    result, _ = run(con, limits, tmp_path, [busy(), busy(), busy(), *good_turns(con)])
    assert result.status == "answered" and result.steps == 2
    assert no_real_waiting == [15, 30, 60]
    assert (result.model_retries, result.retry_wait_seconds) == (3, 105)


# TC-011
@pytest.mark.parametrize("retry_after, waited", [(40.0, 40), (900.0, 120), (5.0, 15), (None, 15)])
def test_the_providers_retry_after_is_used_when_longer_and_capped(
        con, limits, tmp_path, no_real_waiting, retry_after, waited):
    result, _ = run(con, limits, tmp_path, [busy(retry_after=retry_after), *good_turns(con)])
    assert result.status == "answered" and no_real_waiting == [waited]
    assert result.retry_wait_seconds == waited


# TC-012
def test_a_user_schedule_is_not_capped_and_its_last_entry_repeats(con, limits, tmp_path, no_real_waiting):
    patient = dataclasses.replace(limits, model_retry_waits=[200])
    result, _ = run(con, patient, tmp_path, [busy(), busy(retry_after=900.0), busy(), *good_turns(con)])
    assert result.status == "answered" and no_real_waiting == [200, 200, 200]
    assert (result.model_retries, result.retry_wait_seconds) == (3, 600)


# TC-012
def test_more_retries_than_schedule_entries_repeat_the_last_entry(con, limits, tmp_path, no_real_waiting):
    keen = dataclasses.replace(limits, max_model_retries=4, model_retry_waits=[1, 2.5])
    result, _ = run(con, keen, tmp_path, [busy()] * 4 + good_turns(con))
    assert result.status == "answered" and no_real_waiting == [1, 2.5, 2.5, 2.5]


# TC-013
def test_four_429s_with_three_retries_give_up(con, limits, tmp_path, no_real_waiting):
    result, session = run(con, limits, tmp_path, [busy(), busy(), busy(), busy(), *good_turns(con)])
    assert result.status == "failed" and result.reason == BUSY + " (after 3 retries)"
    assert len(session.turns) == 2 and result.steps == 1
    assert (result.model_retries, result.retry_wait_seconds) == (3, 105)
    assert no_real_waiting == [15, 30, 60]


# TC-014
def test_zero_retries_fails_on_the_first_429_with_todays_reason(con, limits, tmp_path, no_real_waiting):
    off = dataclasses.replace(limits, max_model_retries=0)
    result, session = run(con, off, tmp_path, [busy(), *good_turns(con)])
    assert result.status == "failed" and result.reason == BUSY
    assert len(session.turns) == 2 and no_real_waiting == []
    assert (result.model_retries, result.retry_wait_seconds) == (0, 0)
    assert retry_events(tmp_path) == []


# TC-015
def test_a_429_then_a_401_fails_with_the_401s_own_reason(con, limits, tmp_path, no_real_waiting):
    denied = ModelUnavailable("Model server error 401: bad key", status=401)
    result, _ = run(con, limits, tmp_path, [busy(), denied])
    assert result.status == "failed" and result.reason == "Model server error 401: bad key"
    assert (result.model_retries, result.retry_wait_seconds) == (1, 15)


# TC-016
def test_each_retry_writes_a_trace_event_and_prints_a_line(con, limits, tmp_path, capsys):
    session = ScriptedSession([busy(), busy(503, retry_after=40.0), *good_turns(con)])
    result = run_agent(session, warehouse_toolbox(con, limits), limits, Trace(tmp_path, "test", echo=True))
    assert result.status == "answered"
    first, second = retry_events(tmp_path)
    assert {key: first[key] for key in ("attempt", "status", "wait_seconds", "reason")} == {
        "attempt": 1, "status": 429, "wait_seconds": 15, "reason": BUSY}
    assert {key: second[key] for key in ("attempt", "status", "wait_seconds", "reason")} == {
        "attempt": 2, "status": 503, "wait_seconds": 40, "reason": "Model server error 503: slow down"}
    printed = capsys.readouterr().out
    assert "model_retry    429: waiting 15s (retry 1 of 3)\n" in printed
    assert "model_retry    503: waiting 40s (retry 2 of 3)\n" in printed


# TC-016, amendment A1: a quiet run still says it is waiting, so a long wait does not look like a hang
def test_a_quiet_run_prints_only_the_retry_line(con, limits, tmp_path, capsys):
    run(con, limits, tmp_path, [busy(), *good_turns(con)])
    assert len(retry_events(tmp_path)) == 1
    assert capsys.readouterr().out == "model_retry  429: waiting 15s (retry 1 of 3)\n"


# Amendment A1: the quiet line names the run through the trace's label
def test_a_quiet_labelled_run_names_itself_in_the_retry_line(con, limits, tmp_path, capsys):
    session = ScriptedSession([busy(), *good_turns(con)])
    trace = Trace(tmp_path, "test", echo=False, label="emea-march-r2")
    run_agent(session, warehouse_toolbox(con, limits), limits, trace)
    assert capsys.readouterr().out == "model_retry  emea-march-r2  429: waiting 15s (retry 1 of 3)\n"


# TC-017
def test_a_refusal_that_echoes_the_key_is_only_ever_seen_cleaned(con, limits, tmp_path, capsys, monkeypatch):
    def refuse(*args, **kwargs):
        raise openai.APIStatusError(f"quota for {FAKE_KEY} used up", response=refused(OPENAI_REQUEST, 429), body=None)

    monkeypatch.setattr("openai.resources.chat.completions.Completions.create", refuse)
    session = OpenAICompatibleSession(LOCAL, "system", [], "question")
    result = run_agent(session, warehouse_toolbox(con, limits), limits, Trace(tmp_path, "test", echo=True))
    cleaned = "Model server error 429: quota for [key removed] used up"
    assert result.status == "failed" and result.reason == cleaned + " (after 3 retries)"
    events = retry_events(tmp_path)
    assert [event["reason"] for event in events] == [cleaned] * 3
    printed = capsys.readouterr()
    assert printed.out.count("429: waiting") == 3
    (trace,) = tmp_path.glob("*.jsonl")
    for text in (trace.read_text(), printed.out, printed.err, result.reason):
        assert FAKE_KEY not in text and "sk-test" not in text


# TC-018
def test_a_run_with_no_failure_has_no_retries_and_no_retry_event(con, limits, tmp_path, no_real_waiting):
    result, _ = run(con, limits, tmp_path, good_turns(con))
    assert result.status == "answered"
    assert (result.model_retries, result.retry_wait_seconds) == (0, 0)
    assert retry_events(tmp_path) == [] and no_real_waiting == []


# TC-018
def test_seconds_stays_wall_clock_and_does_not_add_the_recorded_wait(con, limits, tmp_path, no_real_waiting):
    result, _ = run(con, limits, tmp_path, [busy(retry_after=120.0), *good_turns(con)])
    assert no_real_waiting == [120] and result.retry_wait_seconds == 120
    assert 0 <= result.seconds < 60
