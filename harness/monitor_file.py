"""Saves the monitor's rows to <root>/monitor/as_of=DATE.json, and reads them back only through shape checks.

Design: .sdlc/monitor/technical-design.md D-9, D-10, D-11, SA-3, SA-4; ADR 0007. The file is written as the
dashboard's page is (harness/dashboard_page.py `write_page`): a temporary file made in the same folder, then
moved into place, so a run that fails leaves the earlier file as it was. Before the move, the written text is
read back through the same reader the dashboard uses, so the monitor never leaves a file its reader refuses.
"""

import json
import os
import stat
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from harness.monitor_shape import CANNOT_OPEN, LINK, NOT_A_FILE, NOT_JSON, TOO_LARGE, Expected, Saved, as_record, \
    check, from_record

FOLDER_NAME = "monitor"
# SA-3: the most a saved file may hold; the read asks for one byte more, to tell "too large" apart.
SIZE_CAP = 256 * 1024
NO_FILE, UNREADABLE, READ = "no file", "unreadable", "read"


class MonitorFileError(Exception):
    """The saved file cannot be written where it belongs; the command prints it as one line (exit 1)."""


@dataclass(frozen=True)
class Reading:
    """The answer for one date: no file, unreadable with a reason from monitor_shape.REASONS, or the rows."""
    state: str
    reason: str = ""
    saved: Saved | None = None


def saved_path(root: Path, as_of: date) -> Path:
    """Where the rows for this date are saved; the name is built from a plain date only (SA-4)."""
    if type(as_of) is not date:
        raise MonitorFileError(f"{as_of!r} is not a plain date; the saved file's name is built from one")
    return root / FOLDER_NAME / f"as_of={as_of.isoformat()}.json"


def read(root: Path, expected: Expected) -> Reading:
    """The saved rows for expected.as_of. Never raises for anything in or at the file's path (D-10, SA-3)."""
    path = saved_path(root, expected.as_of)
    if path.parent.is_symlink():
        return Reading(UNREADABLE, LINK)
    if not os.path.lexists(path):
        return Reading(NO_FILE)
    record, reason = _load(path, expected)
    if reason:
        return Reading(UNREADABLE, reason)
    return Reading(READ, saved=from_record(record))


def save(root: Path, saved: Saved, expected: Expected) -> Path:
    """Write the rows for expected.as_of and return the file's path; MonitorFileError if its reader would refuse."""
    target = saved_path(root, expected.as_of)
    folder = _safe_folder(target.parent)
    # allow_nan=False: a non-finite number is refused here rather than written as text no JSON reader takes (SA-4).
    text = json.dumps(as_record(saved), indent=2, allow_nan=False) + "\n"
    # A random name, made exclusively and readable by the owner only (mkstemp's mode 0600): a fixed name
    # could already be a link to somewhere else (SA-4).
    handle, temporary = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(text.encode("utf-8"))
        # SA-4: what is on disk, not what was meant, passes the reader before it replaces the earlier file.
        _, reason = _load(Path(temporary), expected)
        if reason:
            raise MonitorFileError(f"the rows to be saved would not be read back ({reason}); nothing was saved")
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return target


def _load(path: Path, expected: Expected) -> tuple:
    """(the checked record, "") or (None, a reason). The reason never holds any text of the file."""
    if path.is_symlink():
        return None, LINK
    raw, reason = _read_bounded(path)
    if reason:
        return None, reason
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_without_duplicates,
                            parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        # ValueError covers bad UTF-8, bad JSON, a duplicate key and an integer too long to convert;
        # RecursionError covers nesting deeper than the parser can follow.
        return None, NOT_JSON
    reason = check(record, expected)
    return (None, reason) if reason else (record, "")


def _read_bounded(path: Path) -> tuple:
    # O_NOFOLLOW: a link swapped in after the check is not followed. O_NONBLOCK: a named pipe opens at once
    # instead of waiting for a writer, and is then refused as not a regular file (SA-3).
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return b"", CANNOT_OPEN
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return b"", NOT_A_FILE
        raw = _read_at_most(handle, SIZE_CAP + 1)
    except OSError:
        return b"", CANNOT_OPEN
    finally:
        os.close(handle)
    return (b"", TOO_LARGE) if len(raw) > SIZE_CAP else (raw, "")


def _read_at_most(handle: int, size: int) -> bytes:
    chunks, remaining = [], size
    while remaining > 0:
        chunk = os.read(handle, remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _without_duplicates(pairs: list) -> dict:
    # A repeated key would let one copy pass the checks while another is what a different reader keeps.
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def _refuse_constant(name: str):
    raise ValueError("NaN and Infinity are not numbers the saved file may hold")


def _safe_folder(folder: Path) -> Path:
    # SA-4: writing through a link would put the rows somewhere else, as write_page refuses for its folder.
    if folder.is_symlink():
        raise MonitorFileError(f"{folder} is a link; the {FOLDER_NAME} folder must be a real folder")
    if folder.exists() and not folder.is_dir():
        raise MonitorFileError(f"{folder} is not a folder; the {FOLDER_NAME} folder must be a real folder")
    folder.mkdir(exist_ok=True)
    return folder
