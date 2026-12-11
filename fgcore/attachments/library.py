"""Attachment library (docs/superpowers/specs/2026-12-10-attached-objects-
c1-design.md, section 3.2): single radars or sensors saved as files so they
can be attached again elsewhere (Insert > From File..., or the Object
Browser's Save to Library...).

A library file is JSON named "<name>.fcatt.json":
    {"format": "flightcore-attachment", "version": 1,
     "attachment": <attachment_to_dict(...)>}
The attachment dict never holds a database id or an owner, so a file is
independent of the scenario it came from. Files live in LIBRARY_DIR
(attachment_library/ at the repo root, next to scenarios/, created on
first save and git-ignored like other user data), but any path works.

load_from_file never trusts the file: it caps the file size, checks the
format and version, runs the same validator scenario files use, and
raises LibraryFileError with a message the GUI shows as-is. Whatever the
file holds, no other exception type escapes."""

import json
from pathlib import Path

from fgcore.attachments.model import Attachment, attachment_from_dict, attachment_to_dict, validate_attachment_dict

LIBRARY_DIR = Path(__file__).resolve().parents[2] / "attachment_library"
FILE_SUFFIX = ".fcatt.json"
FILE_FORMAT = "flightcore-attachment"
FILE_VERSION = 1
# A real attachment file is a few kilobytes, but an embedded imported
# pattern (up to 100k points) can reach a few MiB as compact JSON; anything
# past this is not an attachment file, and is refused before it is read
# into memory (and before it is written).
MAX_FILE_BYTES = 4 * 1024 * 1024
# Characters Windows does not allow in file names.
_FORBIDDEN_CHARACTERS = '<>:"/\\|?*'


class LibraryFileError(Exception):
    """A library file that can't be used; str(error) says why, for the user."""


def library_path_for(name: str) -> Path:
    """The default library path for an attachment called name:
    LIBRARY_DIR / "<name>.fcatt.json", with each character Windows forbids
    in file names replaced by "_" ("attachment" if nothing is left)."""
    safe = "".join("_" if ch in _FORBIDDEN_CHARACTERS else ch for ch in name).strip() or "attachment"
    return LIBRARY_DIR / f"{safe}{FILE_SUFFIX}"


def save_to_library(attachment: Attachment, path: Path) -> None:
    """Writes attachment to path (UTF-8 compact JSON), creating the folder
    if needed. Raises OSError (which the GUI already reports) when the
    result would exceed MAX_FILE_BYTES, since load_from_file would refuse
    to read it back; nothing is written then."""
    path = Path(path)
    data = {"format": FILE_FORMAT, "version": FILE_VERSION, "attachment": attachment_to_dict(attachment)}
    text = json.dumps(data, separators=(",", ":"))
    size = len(text.encode("utf-8"))
    if size > MAX_FILE_BYTES:
        raise OSError(f"The attachment is {size} bytes as a file; the limit is {MAX_FILE_BYTES} bytes "
                      f"({MAX_FILE_BYTES // (1024 * 1024)} MiB). Use a smaller imported pattern.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_from_file(path: Path) -> Attachment:
    """Reads one library file. Raises LibraryFileError when it is too
    large, can't be read or parsed (including absurdly deep nesting), isn't
    a FlightCore attachment file, has another version, or holds an invalid
    attachment (every validator message, joined)."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise LibraryFileError(f"{path.name} is too large to be an attachment file.")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as exc:
        # ValueError covers json.JSONDecodeError.
        raise LibraryFileError(f"Can't read {path.name}: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FILE_FORMAT:
        raise LibraryFileError(f"{path.name} is not a FlightCore attachment file.")
    if data.get("version") != FILE_VERSION:
        raise LibraryFileError(
            f"{path.name} has version {data.get('version')!r}; this FlightCore reads version {FILE_VERSION}."
        )
    body = data.get("attachment")
    if not isinstance(body, dict):
        raise LibraryFileError(f"{path.name}: attachment must be an object.")
    try:
        errors = validate_attachment_dict(body, "attachment")
        if errors:
            raise LibraryFileError("; ".join(errors))
        return attachment_from_dict(body)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        raise LibraryFileError(f"{path.name}: attachment is malformed ({exc}).") from exc
