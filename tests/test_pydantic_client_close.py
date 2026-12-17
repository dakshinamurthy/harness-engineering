"""The second version closes its provider client inside the run's own event loop.

Seen on 2026-12-17 with a real local server: each run has its own event loop, and a client left open was
closed later on a loop that no longer existed, printing "RuntimeError: Event loop is closed" between runs.
"""

import httpx2
import pytest

from pydantic_agent import models
from tests.test_pydantic_requests import ANTHROPIC, DECLINE, KINDS, OPENAI, REPLY, captured_run

PROFILE = {"openai_compatible": OPENAI, "anthropic": ANTHROPIC}


def opened_models(monkeypatch):
    """Every model the run opens, through the real `open_model`."""
    opened, real = [], models.open_model

    def recording(*arguments):
        opened.append(real(*arguments))
        return opened[-1]

    monkeypatch.setattr("pydantic_agent.app.open_model", recording)
    return opened


@pytest.mark.parametrize("kind", KINDS)
def test_the_provider_client_is_closed_when_a_run_ends_with_an_answer(monkeypatch, tmp_path, curated_lake, kind):
    opened = opened_models(monkeypatch)
    profile = PROFILE[kind]
    result, _, _ = captured_run(monkeypatch, tmp_path, curated_lake, profile,
                                [REPLY[profile](("cannot_answer", DECLINE))])
    assert result.status == "cannot_answer"
    assert [model.wrapped.client.is_closed() for model in opened] == [True]


@pytest.mark.parametrize("kind", KINDS)
def test_the_provider_client_is_closed_when_a_run_fails(monkeypatch, tmp_path, curated_lake, kind):
    opened = opened_models(monkeypatch)
    result, _, _ = captured_run(monkeypatch, tmp_path, curated_lake, PROFILE[kind],
                                [httpx2.ConnectError("refused")])
    assert result.status == "failed"
    assert [model.wrapped.client.is_closed() for model in opened] == [True]
