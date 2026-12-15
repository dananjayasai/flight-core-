"""Downloads, records and checks the files FlightCore's setups are built
from (sub-project E0, spec sections 5 and 8).

installer/sources.json lists every file fetched from the internet by id:
its official URL, the name it is cached under in installer/cache/downloads/,
and its SHA-256. An entry may start with an empty "sha256"; the first
download records the hash (taken from the official source), and every
later run checks the cached file against it, so a corrupted or swapped
file stops the build instead of reaching a setup. Groups of files that
are fetched by another tool (the Python wheels by pip, the MSYS2 packages
by pacman) are recorded the same way, as {file name: sha256} maps.

download() is the only function in the installer project that uses the
network, and only build.py's gather stage calls it.
"""

import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

INSTALLER_DIR = Path(__file__).resolve().parent
SOURCES_JSON = INSTALLER_DIR / "sources.json"
CACHE_DIR = INSTALLER_DIR / "cache"
DOWNLOADS_DIR = CACHE_DIR / "downloads"


class SourceError(Exception):
    """A file is missing from the cache, or its content does not match the
    SHA-256 recorded in sources.json."""


def sha256_of(path: Path) -> str:
    """Returns the SHA-256 of a file as lower-case hex, reading it in 1 MiB
    blocks so multi-gigabyte files never sit in memory whole."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load(path: Path = SOURCES_JSON) -> dict:
    """Reads sources.json."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(data: dict, path: Path = SOURCES_JSON) -> None:
    """Writes sources.json back with two-space indentation and a final
    newline, keeping the entries in their existing order so a recorded
    hash shows up as a one-line change in git."""
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def entry(data: dict, entry_id: str) -> dict:
    """Returns the sources.json file entry with this id."""
    for item in data["files"]:
        if item["id"] == entry_id:
            return item
    raise SourceError(f"sources.json has no entry with id '{entry_id}'")


def download(url: str, dest: Path) -> None:
    """Fetches url into dest. The bytes go to dest + ".part" first and are
    renamed only when the whole file has arrived, so an interrupted
    download never leaves a file that looks complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "FlightCore-installer-build"})
    with urllib.request.urlopen(request, timeout=300) as response, open(part, "wb") as out:
        shutil.copyfileobj(response, out, 1 << 20)
    part.replace(dest)


def verify_file(path: Path, expected: str, label: str) -> None:
    """Raises SourceError unless path exists and its SHA-256 equals expected.
    The message names the file and, on a mismatch, both hashes."""
    if not expected:
        raise SourceError(f"{label}: no SHA-256 recorded for {Path(path).name}; run the gather stage")
    if not Path(path).is_file():
        raise SourceError(f"{label}: {path} is missing; run the gather stage")
    actual = sha256_of(path)
    if actual != expected:
        raise SourceError(f"{label}: {Path(path).name} has SHA-256 {actual}, sources.json expects {expected}")


def fetch_entry(item: dict, downloads_dir: Path = DOWNLOADS_DIR) -> bool:
    """Downloads one sources.json file entry unless it is already cached.
    An entry with no hash gets the downloaded file's hash recorded (and
    True is returned so the caller saves sources.json); an entry with a
    hash has the cached file checked against it."""
    dest = Path(downloads_dir) / item["file"]
    if not dest.is_file():
        print(f"  downloading {item['url']}")
        download(item["url"], dest)
    if not item.get("sha256"):
        item["sha256"] = sha256_of(dest)
        print(f"  recorded SHA-256 of {item['file']}: {item['sha256']}")
        return True
    verify_file(dest, item["sha256"], item["id"])
    return False


def verify_group(group: dict, folder: Path, label: str) -> None:
    """Checks every {file name: sha256} pair of a group (the wheels, the
    MSYS2 packages) against the files in folder."""
    for name, expected in group.items():
        verify_file(Path(folder) / name, expected, label)


def record_group(folder: Path, names: list) -> dict:
    """Returns {file name: sha256} for the named files in folder, in name
    order, ready to store in sources.json."""
    return {name: sha256_of(Path(folder) / name) for name in sorted(names)}


def read_list(path: Path) -> list:
    """Reads one of the plain-text package lists: one item per line,
    everything after a "#" ignored, blank lines skipped."""
    items = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            items.append(text)
    return items
