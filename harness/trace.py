"""Trace log: every model turn, tool call and decision, one JSON line each.

Read a trace when an answer is wrong; diff two traces to compare models.
"""

import json
import re
import time
from pathlib import Path


class Trace:
    def __init__(self, folder: Path, question: str, echo: bool = True, label: str = ""):
        folder.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", question.lower())[:40].strip("-")
        # The stamp only goes to the second, so repeats of one question need the label to get their own file (D2).
        # A label can carry a question id from golden.toml, so it is kept to file-name characters.
        suffix = "-" + re.sub(r"[^A-Za-z0-9.-]", "-", label) if label else ""
        self.path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}{suffix}.jsonl"
        self.echo = echo
        self.label = label
        self.started = time.monotonic()

    def event(self, kind: str, summary: str = "", **data) -> None:
        record = {"t": round(time.monotonic() - self.started, 2), "kind": kind, **data}
        with self.path.open("a") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
        if self.echo and summary:
            print(f"[{record['t']:>6}s] {kind:<14} {summary}")

    def notice(self, kind: str, summary: str, **data) -> None:
        """An event the user must see even in a quiet run: a long wait would otherwise look like a hang
        (model-retry amendment A1). A quiet run prints it with the trace's label, which names the eval run."""
        self.event(kind, summary, **data)
        if not self.echo:
            print("  ".join(part for part in (kind, self.label, summary) if part))
