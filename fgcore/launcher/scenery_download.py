"""Downloads FlightGear scenery for a lat/lon box ahead of time, so
FlightGear can fly there with no internet.

It fetches exactly what FlightGear's own TerraSync downloader would
fetch on demand, laid out the way TerraSync lays it out, into the same
TerraSync folder:
  - Terrain/<10-deg chunk>/<1-deg tile>/  the ground mesh (.btg.gz) and
    its placement files (.stg), for each 1-degree tile in the box.
  - Objects/<chunk>/<tile>/  buildings, masts, navaids for those tiles.
  - Models/...  only the folders of shared 3D models those .stg files
    name (OBJECT_SHARED lines) that neither FG_ROOT nor the TerraSync
    folder already holds.
  - Airports/  the whole-world airport data (runway ends, parking,
    taxi routes), from TerraSync's single Airports_archive.tgz (about
    11 MB). FlightGear needs it to start at an airport.

How a folder is synced (TerraSync's own HTTP protocol):
  - Each server folder has a .dirindex text file. "f:name:sha1:size"
    lines are files, "d:name:sha1" lines are sub-folders.
  - A file is downloaded only when the local copy is missing or its
    SHA-1 differs. Up to _PARALLEL_DOWNLOADS files of a folder download
    at once. Every download is checked against its SHA-1 before it
    replaces anything, so a cut-off download is never kept and running
    again resumes where it stopped.
  - The folder's .dirindex is written last, after all its files are in
    place. That matches what TerraSync expects to find, so FlightGear
    doesn't re-download these files when it is online later.

Only Python's standard library is used (urllib, hashlib, tarfile), so
this runs inside FlightCore itself.
"""

import hashlib
import math
import os
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# FlightGear's "ws2" scenery server, taken from the terrasync.flightgear.org
# DNS NAPTR record ("ws2 ... https://terrasync.b-cdn.net/"), checked
# 2026-12-10. Keep the trailing slash off.
DEFAULT_SERVER = "https://terrasync.b-cdn.net"
AIRPORTS_ARCHIVE = "Airports_archive.tgz"
_TIMEOUT_S = 60
_RETRIES = 3
# Files fetched at once. TerraSync tiles are many small files (Karnataka
# is about 3,500), so one-at-a-time spends most of its time opening
# connections: about 6 MB/min measured, against several times that with 8.
_PARALLEL_DOWNLOADS = 8

# Named boxes offered in the download window: (min_lat, min_lon, max_lat, max_lon).
REGION_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "Karnataka": (11.5, 74.0, 18.5, 78.6),
}


def tile_folders(min_lat: float, min_lon: float, max_lat: float, max_lon: float) -> list[str]:
    """TerraSync's "<chunk>/<tile>" folder names for every 1-degree tile
    the box touches, e.g. "e070n10/e077n12". A chunk is the 10-degree
    square the tile sits in; both are named by their south-west corner."""

    def name(lat: int, lon: int) -> str:
        return f"{'e' if lon >= 0 else 'w'}{abs(lon):03d}{'n' if lat >= 0 else 's'}{abs(lat):02d}"

    folders = []
    for lat in range(math.floor(min_lat), math.ceil(max_lat)):
        for lon in range(math.floor(min_lon), math.ceil(max_lon)):
            chunk = name(math.floor(lat / 10) * 10, math.floor(lon / 10) * 10)
            folders.append(f"{chunk}/{name(lat, lon)}")
    return folders


@dataclass
class DirIndex:
    """A parsed .dirindex: files as {name: (sha1, size)}, sub-folders as
    names, plus the raw text so it can be written to disk unchanged."""

    files: dict[str, tuple[str, int]] = field(default_factory=dict)
    dirs: list[str] = field(default_factory=list)
    text: str = ""


def parse_dirindex(text: str) -> DirIndex:
    index = DirIndex(text=text)
    for line in text.splitlines():
        parts = line.split(":")
        if parts[0] == "f" and len(parts) >= 4:
            index.files[parts[1]] = (parts[2], int(parts[3]))
        elif parts[0] == "d" and len(parts) >= 2:
            index.dirs.append(parts[1])
    return index


def _safe_name(name: str) -> bool:
    """True for a plain file or folder name. Names come from the server's
    .dirindex, so anything that could step out of the folder (empty, ".",
    "..", a separator, a drive colon, NUL) is refused."""
    return bool(name) and name not in (".", "..") and not any(c in name for c in "/\\:\0")


def _safe_rel_path(rel: str) -> bool:
    """True for a relative "a/b/c" path made only of safe names. Model
    paths come from downloaded .stg files, so they're checked the same
    way."""
    return all(_safe_name(part) for part in rel.split("/"))


def _sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class DownloadCancelled(Exception):
    pass


class SceneryDownloader:
    """Syncs scenery into terrasync_dir. progress(message, bytes_done)
    is called as work happens; set cancelled = True from another thread to
    stop at the next file. fg_root lets shared models FlightGear already
    ships be skipped."""

    def __init__(
        self,
        terrasync_dir: str | Path,
        fg_root: str | Path = "",
        server: str = DEFAULT_SERVER,
        progress: Callable[[str, int], None] = lambda message, done: None,
    ):
        self.root = Path(terrasync_dir)
        self.fg_root = Path(fg_root) if fg_root else None
        self.server = server.rstrip("/")
        self.progress = progress
        self.cancelled = False
        self.bytes_done = 0
        self.files_downloaded = 0
        self.files_current = 0
        # Guards the three counters above, which worker threads update.
        self._lock = threading.Lock()

    def _get(self, rel: str) -> bytes:
        """Fetches one server file. A timeout or dropped connection is
        retried (_RETRIES tries in all, 2 s then 4 s apart): on a real
        connection one file in a few thousand stalls, and that used to end
        the whole region download. An HTTP error (404 and the like) is
        the server's answer, so it isn't retried."""
        for attempt in range(_RETRIES):
            if self.cancelled:
                raise DownloadCancelled()
            try:
                with urllib.request.urlopen(f"{self.server}/{rel}", timeout=_TIMEOUT_S) as response:
                    return response.read()
            except urllib.error.HTTPError:
                raise
            except (TimeoutError, urllib.error.URLError, ConnectionError):
                if attempt == _RETRIES - 1:
                    raise
                time.sleep(2 * 2**attempt)
        raise AssertionError("unreachable")

    def _fetch_index(self, rel_dir: str) -> DirIndex | None:
        """The server's .dirindex for rel_dir, or None if the folder
        doesn't exist there (TerraSync has no Objects folder for a tile
        with no objects, for example)."""
        try:
            return parse_dirindex(self._get(f"{rel_dir}/.dirindex").decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise

    def sync_folder(self, rel_dir: str, recursive: bool = True) -> bool:
        """Brings one server folder up to date locally. Returns False when
        the server has no such folder."""
        if not _safe_rel_path(rel_dir):
            raise OSError(f"unsafe folder name from server: {rel_dir!r}")
        index = self._fetch_index(rel_dir)
        if index is None:
            return False
        local_dir = self.root / rel_dir
        # Belt and braces after the name checks: the folder must resolve
        # inside the TerraSync folder.
        if not local_dir.resolve().is_relative_to(self.root.resolve()):
            raise OSError(f"unsafe folder from server: {rel_dir!r}")
        local_dir.mkdir(parents=True, exist_ok=True)
        # A run stopped mid-file (closed app, killed process) leaves a
        # .part file. It's never used, only cleared here.
        for leftover in local_dir.glob("*.part"):
            leftover.unlink(missing_ok=True)
        needed = []
        for name, (sha1, size) in index.files.items():
            if not _safe_name(name):
                raise OSError(f"unsafe file name from server in {rel_dir}: {name!r}")
            target = local_dir / name
            if target.is_file() and target.stat().st_size == size and _sha1(target) == sha1:
                self.files_current += 1
            else:
                needed.append((name, sha1))

        def fetch(item: tuple[str, str]) -> None:
            name, sha1 = item
            data = self._get(f"{rel_dir}/{name}")
            if hashlib.sha1(data).hexdigest() != sha1:
                raise OSError(f"{rel_dir}/{name}: checksum mismatch after download")
            part = local_dir / (name + ".part")
            part.write_bytes(data)
            os.replace(part, local_dir / name)
            with self._lock:
                self.bytes_done += len(data)
                self.files_downloaded += 1
                done = self.bytes_done
            self.progress(f"{rel_dir}/{name}", done)

        if needed:
            with ThreadPoolExecutor(max_workers=_PARALLEL_DOWNLOADS) as pool:
                # list() re-raises the first worker error (checksum, network
                # or DownloadCancelled) here, once the pool has finished.
                list(pool.map(fetch, needed))
        if recursive:
            for sub in index.dirs:
                self.sync_folder(f"{rel_dir}/{sub}", recursive=True)
        (local_dir / ".dirindex").write_text(index.text, encoding="utf-8")
        return True

    def shared_models_needed(self) -> list[str]:
        """Folders (e.g. "Models/Communications") of OBJECT_SHARED models
        named in any downloaded .stg file that neither FG_ROOT nor the
        TerraSync folder already has."""
        folders: set[str] = set()
        for stg in list((self.root / "Objects").rglob("*.stg")) + list((self.root / "Terrain").rglob("*.stg")):
            for line in stg.read_text(encoding="utf-8", errors="replace").splitlines():
                parts = line.split()
                if len(parts) < 2 or parts[0] != "OBJECT_SHARED":
                    continue
                model = parts[1].replace("\\", "/")
                if not model.startswith("Models/") or not _safe_rel_path(model):
                    continue  # only shared models under Models/, never a path out of the folder
                if (self.root / model).exists() or (self.fg_root and (self.fg_root / model).exists()):
                    continue
                folders.add(model.rsplit("/", 1)[0])
        return sorted(folders)

    def sync_airports(self) -> None:
        """Downloads Airports_archive.tgz and unpacks it into the TerraSync
        folder. Skipped when Airports/ already has data. tarfile's "data"
        filter refuses any member that would land outside the folder."""
        airports = self.root / "Airports"
        if airports.is_dir() and any(airports.iterdir()):
            return
        data = self._get(AIRPORTS_ARCHIVE)
        self.bytes_done += len(data)
        self.progress(AIRPORTS_ARCHIVE, self.bytes_done)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / AIRPORTS_ARCHIVE
            archive.write_bytes(data)
            with tarfile.open(archive) as tar:
                names = tar.getnames()
                # The archive's members either start with "Airports/" or
                # are the airport letter folders themselves.
                target = self.root if any(n.split("/")[0] == "Airports" for n in names) else airports
                target.mkdir(parents=True, exist_ok=True)
                tar.extractall(target, filter="data")

    def download_region(self, min_lat: float, min_lon: float, max_lat: float, max_lon: float) -> None:
        """Everything FlightGear needs to fly over the box offline:
        airports, then Terrain and Objects per tile, then missing shared
        models."""
        self.sync_airports()
        for folder in tile_folders(min_lat, min_lon, max_lat, max_lon):
            for kind in ("Terrain", "Objects"):
                self.progress(f"{kind}/{folder}", self.bytes_done)
                self.sync_folder(f"{kind}/{folder}")
        for model_folder in self.shared_models_needed():
            self.progress(model_folder, self.bytes_done)
            self.sync_folder(model_folder, recursive=False)
