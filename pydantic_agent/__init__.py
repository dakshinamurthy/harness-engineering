"""The second version of the data agent, built on PydanticAI and reusing the harness's tools, gate and evals."""

import os

import pydantic_ai

# Both switches are set here, before any module of this package can run an agent (design D-13,
# security F-7): without them a first run prints the framework's banner and writes
# ~/.cache/pydantic-ai/version-check.json, and later runs contact info.pydantic.dev. Nothing but
# model calls may leave the machine (spec SC-003).
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
pydantic_ai.BANNER_ENABLED = False
