"""Command line of the second version: python -m pydantic_agent, with the first version's commands (design D-3)."""

import sys

from harness.__main__ import main
from pydantic_agent.app import PYDANTIC_AGENT

if __name__ == "__main__":
    sys.exit(main(PYDANTIC_AGENT))
