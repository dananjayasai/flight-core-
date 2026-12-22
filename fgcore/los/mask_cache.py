"""Horizon tables on disk (E3 spec 3.5). One .fcmask file per table, little-endian:

    0   magic b"FCMASK1\\0"            8 bytes
    8   uint32 n_az, uint32 n_range
    16  float64 lat, lon, height_m
    40  float64 ranges_m[n_range]
    ..  float32 angles_deg[n_az * n_range]   row-major by bearing
    ..  uint16  ridge[n_az * n_range]

The viewer (viewer3d/src/masks.cpp) reads the same files. MaskCache keeps them in one folder (beside
the database), named by a SHA-1 of the inputs that decide a table: format version, site rounded to
1e-7 degree, antenna height rounded to 0.01 m, and the terrain fingerprint (every DTED/grid file's
path, size and mtime), so imported terrain rebuilds every table. Writes go to a temporary file and are
renamed into place, so a reader never sees half a file. A bad file is deleted and reported as a miss.
At most MAX_CACHE_FILES files are kept; the least recently used (oldest mtime; a hit touches it) go
first, but never one the caller says is in use."""

import hashlib
import logging
import os
import struct
import threading
from pathlib import Path

import numpy as np

from fgcore.los.terrain_mask import HorizonTable

logger = logging.getLogger(__name__)

MAGIC = b"FCMASK1\0"
FORMAT_VERSION = 1
MAX_CACHE_FILES = 400
_HEADER = struct.Struct("<8sIIddd")  # magic, n_az, n_range, lat, lon, height_m (40 bytes)


def write_fcmask(path, table: HorizonTable) -> None:
    """Writes table to path in the layout above (no temporary file; MaskCache.store adds that)."""
    n_az, n_range = table.angles_deg.shape
    with open(path, "wb") as f:
        f.write(_HEADER.pack(MAGIC, n_az, n_range, table.lat, table.lon, table.height_m))
        f.write(np.ascontiguousarray(table.ranges_m, dtype="<f8").tobytes())
        f.write(np.ascontiguousarray(table.angles_deg, dtype="<f4").tobytes())
        f.write(np.ascontiguousarray(table.ridge, dtype="<u2").tobytes())


def read_fcmask(path) -> HorizonTable:
    """Reads a .fcmask file. Raises ValueError when the magic, the sizes or the file length are wrong."""
    raw = Path(path).read_bytes()
    if len(raw) < _HEADER.size:
        raise ValueError(f"{path}: too short for a header")
    magic, n_az, n_range, lat, lon, height_m = _HEADER.unpack_from(raw, 0)
    if magic != MAGIC:
        raise ValueError(f"{path}: not an .fcmask file")
    if n_az != 720 or not 1 <= n_range <= 65535:
        raise ValueError(f"{path}: bad sizes {n_az} x {n_range}")
    expected = _HEADER.size + 8 * n_range + 6 * n_az * n_range
    if len(raw) != expected:
        raise ValueError(f"{path}: {len(raw)} bytes, expected {expected}")
    offset = _HEADER.size
    ranges = np.frombuffer(raw, dtype="<f8", count=n_range, offset=offset).astype(np.float64)
    offset += 8 * n_range
    angles = np.frombuffer(raw, dtype="<f4", count=n_az * n_range, offset=offset).reshape(n_az, n_range).astype(np.float32)
    offset += 4 * n_az * n_range
    ridge = np.frombuffer(raw, dtype="<u2", count=n_az * n_range, offset=offset).reshape(n_az, n_range).astype(np.uint16)
    return HorizonTable(lat, lon, height_m, ranges, angles, ridge)


def terrain_fingerprint(terrain) -> str:
    """A short text naming the terrain files in use (TerrainLibrary.fingerprint_items), or "none"
    without terrain; part of every cache key."""
    if terrain is None or not hasattr(terrain, "fingerprint_items"):
        return "none"
    digest = hashlib.sha1(repr(terrain.fingerprint_items()).encode("utf-8")).hexdigest()
    return digest


class MaskCache:
    """The folder of cached tables (created on first store). store() and load() share one lock, because
    MaskBuilder runs more than one worker thread: two stores at once could otherwise write the same temporary
    file (two emitters on one spot share a key) or trim the folder under each other, and on Windows a load
    reading a file while a store os.replace()s onto it makes the replace fail (PermissionError) and the
    mask show "failed"."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self._store_lock = threading.Lock()

    def key(self, lat: float, lon: float, height_m: float, fingerprint: str) -> str:
        """SHA-1 hex of the inputs that decide a table (see the module docstring)."""
        text = f"{FORMAT_VERSION}|{lat:.7f}|{lon:.7f}|{height_m:.2f}|{fingerprint}"
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def path(self, key: str) -> Path:
        """Where the table for key lives: folder/<key>.fcmask."""
        return self.folder / f"{key}.fcmask"

    def load(self, key: str) -> HorizonTable | None:
        """The cached table, or None on a miss. A file that fails to read is logged and deleted. A hit
        has its mtime touched, so the cap keeps recently used tables. Holds the store lock (see the class
        docstring), so it never reads a file a store is replacing; a read takes a few milliseconds."""
        path = self.path(key)
        with self._store_lock:
            if not path.is_file():
                return None
            try:
                table = read_fcmask(path)
            except (OSError, ValueError) as exc:
                logger.warning("Mask cache: dropping unreadable %s (%s)", path.name, exc)
                try:
                    path.unlink()
                except OSError:
                    pass
                return None
            try:
                os.utime(path, None)
            except OSError:
                pass
        return table

    def store(self, key: str, table: HorizonTable, in_use=()) -> Path:
        """Writes the table atomically (temporary file, then os.replace) and trims the folder to
        MAX_CACHE_FILES, keeping the files of the keys in in_use. Returns the file's path. One store at a time
        (the lock; see the class docstring)."""
        with self._store_lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.path(key)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            write_fcmask(tmp, table)
            os.replace(tmp, path)
            self._prune({path, *map(self.path, in_use)})
        return path

    def _prune(self, keep: set[Path]) -> None:
        """Deletes the oldest files (by mtime) beyond MAX_CACHE_FILES, never one in keep (the file just
        written and the tables in use, which the 3D viewer may load at any time)."""
        files = sorted(self.folder.glob("*.fcmask"), key=lambda p: p.stat().st_mtime)
        excess = len(files) - MAX_CACHE_FILES
        for old in files:
            if excess <= 0:
                break
            if old in keep:
                continue
            try:
                old.unlink()
                excess -= 1
            except OSError:
                pass
