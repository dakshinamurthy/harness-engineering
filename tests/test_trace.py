"""Trace file names and what a trace may record about the model profile."""

import json
import re

import pytest

from harness.app import ask
from harness.config import Config, ModelProfile, public_profile
from harness.trace import Trace
from tests.conftest import warehouse_as_lake
from tests.test_loop import EMEA_MARCH, ScriptedSession, call, march_total, submit

PUBLIC_FIELDS = {"name", "provider", "model", "effort", "max_tokens", "fallbacks",
                 "recover_text_tool_calls", "base_url"}


def profile(base_url=""):
    return ModelProfile(name="local", provider="openai_compatible", model="qwen2.5:14b",
                        base_url=base_url, api_key="sk-test-SECRET")


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_labelled_traces_of_one_question_in_one_second_differ(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.trace.time.strftime", lambda pattern: "20261206-193000")
    first = Trace(tmp_path, "Why did EMEA drop?", False, "r1")
    second = Trace(tmp_path, "Why did EMEA drop?", False, "r2")
    assert first.path != second.path
    assert first.path.name == "20261206-193000-why-did-emea-drop-r1.jsonl"
    assert second.path.name == "20261206-193000-why-did-emea-drop-r2.jsonl"


def test_unlabelled_trace_name_is_unchanged(tmp_path):
    name = Trace(tmp_path, "Why did EMEA drop?", False).path.name
    assert re.fullmatch(r"\d{8}-\d{6}-why-did-emea-drop\.jsonl", name)


@pytest.mark.parametrize("base_url, recorded", [
    ("", ""),
    ("http://localhost:11434/v1", "http://localhost:11434/v1"),
    ("https://u:p@api.example.com/v1?key=1", "https://api.example.com/v1"),
    ("https://u:p@api.example.com:8443/v1", "https://api.example.com:8443/v1"),
])
def test_public_profile_has_no_key_and_a_clean_base_url(base_url, recorded):
    public = public_profile(profile(base_url))
    assert set(public) == PUBLIC_FIELDS
    assert "sk-test-SECRET" not in json.dumps(public)
    assert public["base_url"] == recorded
    assert (public["name"], public["model"], public["max_tokens"]) == ("local", "qwen2.5:14b", 16000)


def scripted_ask(monkeypatch, tmp_path, warehouse_path, con, limits, **options):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(march_total(con))]
    monkeypatch.setattr("harness.app.open_session", lambda *args: ScriptedSession(turns))
    secret_url = "https://u:p@api.example.com/v1?key=sk-test-SECRET"
    warehouse_as_lake(tmp_path, warehouse_path)
    config = Config(tmp_path, warehouse_path, limits, profile(secret_url))
    return ask(config, "EMEA March net revenue?", echo=False, **options)


def test_run_start_never_records_the_api_key(monkeypatch, tmp_path, warehouse_path, con, limits):
    result, path = scripted_ask(monkeypatch, tmp_path, warehouse_path, con, limits)
    assert result.status == "answered"
    run_start = path.read_text().splitlines()[0]
    assert '"kind": "run_start"' in run_start
    assert "api_key" not in run_start and "sk-test-SECRET" not in run_start
    assert events(path)[0]["model"] == public_profile(profile("https://api.example.com/v1"))


def test_ask_passes_the_trace_label_through(monkeypatch, tmp_path, warehouse_path, con, limits):
    _, labelled = scripted_ask(monkeypatch, tmp_path, warehouse_path, con, limits, trace_label="r2")
    _, plain = scripted_ask(monkeypatch, tmp_path, warehouse_path, con, limits)
    assert labelled.parent == tmp_path / "runs"
    assert labelled.name.endswith("-emea-march-net-revenue-r2.jsonl")
    assert plain.name.endswith("-emea-march-net-revenue.jsonl")


def test_label_cannot_move_the_trace_out_of_its_folder(tmp_path):
    # Eval labels start with a question id from golden.toml, which is free text.
    path = Trace(tmp_path, "Why did EMEA drop?", False, "../emea/march-r1").path
    assert path.parent == tmp_path
    assert path.name.endswith("-why-did-emea-drop-..-emea-march-r1.jsonl")
