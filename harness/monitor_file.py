"""Saves the monitor's rows to <root>/monitor/as_of=DATE.json.

Design: .sdlc/monitor/technical-design.md D-9, D-11, SA-4; ADR 0007. The file is written as the dashboard's
page is (harness/dashboard_page.py `write_page`): a temporary file made in the same folder, then moved into
place, so a run that fails leaves the earlier file as it was. The bounded, checked read is monitor T-003.
"""

import json
import os
import tempfile
from datetime import date
from pathlib import Path

from harness.monitor_shape import Saved, as_record

FOLDER_NAME = "monitor"


class MonitorFileError(Exception):
    """The saved file cannot be written where it belongs; the command prints it as one line (exit 1)."""


def saved_path(root: Path, as_of: date) -> Path:
    """Where the rows for this date are saved; the name is built from a plain date only (SA-4)."""
    if type(as_of) is not date:
        raise MonitorFileError(f"{as_of!r} is not a plain date; the saved file's name is built from one")
    return root / FOLDER_NAME / f"as_of={as_of.isoformat()}.json"


def save(root: Path, as_of: date, saved: Saved) -> Path:
    """Write the rows for this date and return the file's path."""
    target = saved_path(root, as_of)
    folder = _safe_folder(target.parent)
    # allow_nan=False: a non-finite number is refused here rather than written as text no JSON reader takes (SA-4).
    text = json.dumps(as_record(saved), indent=2, allow_nan=False) + "\n"
    # A random name, made exclusively and readable by the owner only (mkstemp's mode 0600): a fixed name
    # could already be a link to somewhere else (SA-4).
    handle, temporary = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(text.encode("utf-8"))
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return target


def _safe_folder(folder: Path) -> Path:
    # SA-4: writing through a link would put the rows somewhere else, as write_page refuses for its folder.
    if folder.is_symlink():
        raise MonitorFileError(f"{folder} is a link; the {FOLDER_NAME} folder must be a real folder")
    if folder.exists() and not folder.is_dir():
        raise MonitorFileError(f"{folder} is not a folder; the {FOLDER_NAME} folder must be a real folder")
    folder.mkdir(exist_ok=True)
    return folder
