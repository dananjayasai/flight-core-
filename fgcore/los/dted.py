"""Reads DTED elevation files (.dt0 / .dt1 / .dt2, MIL-PRF-89020B) with
plain numpy, and combines any number of them into one terrain source
for the line-of-sight engine.

DTED file layout, as this reader uses it:
  - Bytes 0-79: User Header Label (UHL). It starts "UHL1", then holds
    the south-west corner longitude (bytes 4-11, DDDMMSSH) and latitude
    (bytes 12-19, DDDMMSSH), the post spacing in tenths of an arc-second
    (lon at 20-23, lat at 24-27), the number of longitude lines, or
    columns (47-50), and the number of posts per column (51-54).
  - Bytes 80-3427: the DSI and ACC records. Not needed here.
  - From byte 3428: one data record per column, west to east. Each
    record is an 8-byte header (sentinel 0xAA, block count, longitude and
    latitude counts), then one 2-byte post per row, south to north, then
    a 4-byte checksum. So a record is 12 + 2 * rows bytes long.
  - Posts are big-endian signed-magnitude 16-bit integers in metres:
    the top bit is the sign and the other 15 bits are the size. -32767
    marks a void, a post with no data.

Files are opened with numpy.memmap, so a tile only costs memory for the
pages a lookup actually touches. A DTED Level 2 tile is about 26 MB on
disk, and a whole state's worth stays cheap to have open.
"""

import math
import os
import shutil
from pathlib import Path

import numpy as np

DTED_SUFFIXES = (".dt0", ".dt1", ".dt2")
# Where FlightCore looks for DTED tiles: <project root>/terrain_data/dted.
# Git ignores this folder (a state's worth of Level 2 tiles is about 1 GB),
# so it travels by copying the project folder, not by git.
# fgcore/los/terrain_prep/build_dted_from_copernicus.py writes here, and
# Tools > Terrain > Import DTED... copies files in here.
DEFAULT_DTED_FOLDER = Path(__file__).resolve().parents[2] / "terrain_data" / "dted"
_DATA_OFFSET = 3428
_VOID = -32767


def _parse_dms(text: bytes) -> float:
    """Turns a UHL DDDMMSSH field (e.g. b'0770000E') into signed degrees.
    S and W give negative values."""
    s = text.decode("ascii")
    degrees = int(s[0:3]) + int(s[3:5]) / 60 + int(s[5:7]) / 3600
    return -degrees if s[7] in "SW" else degrees


class DtedTile:
    """One DTED file. Answers ground height at a lat/lon inside it by
    nearest post."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        with open(self.path, "rb") as f:
            uhl = f.read(80)
        if uhl[:4] != b"UHL1":
            raise ValueError(f"{self.path}: not a DTED file (no UHL1 header)")
        self.origin_lon = _parse_dms(uhl[4:12])
        self.origin_lat = _parse_dms(uhl[12:20])
        # Spacing is stored in tenths of an arc-second.
        self.lon_step = int(uhl[20:24]) / 36000
        self.lat_step = int(uhl[24:28]) / 36000
        self.cols = int(uhl[47:51])
        self.rows = int(uhl[51:55])
        self.max_lon = self.origin_lon + (self.cols - 1) * self.lon_step
        self.max_lat = self.origin_lat + (self.rows - 1) * self.lat_step
        self._posts: np.memmap | None = None

    @property
    def spacing_deg(self) -> float:
        """The coarser of the two post spacings, used to rank tiles so a
        finer one (Level 2 over Level 1) wins where both cover a point."""
        return max(self.lon_step, self.lat_step)

    def covers(self, lat: float, lon: float) -> bool:
        return self.origin_lon <= lon <= self.max_lon and self.origin_lat <= lat <= self.max_lat

    def _open(self) -> np.memmap:
        """Maps the data records as a (cols, 6 + rows) array of big-endian
        uint16: 4 header words, the posts, then 2 checksum words. Opened on
        first lookup, so scanning a folder of tiles only reads headers."""
        if self._posts is None:
            words_per_record = 6 + self.rows
            self._posts = np.memmap(
                self.path, dtype=">u2", mode="r", offset=_DATA_OFFSET, shape=(self.cols, words_per_record)
            )
        return self._posts

    def close(self) -> None:
        """Drops the memory map. Windows refuses to replace or delete a
        file while it's mapped, so callers close a library before
        importing over its files. The next lookup reopens the file."""
        self._posts = None

    def height_m(self, lat: float, lon: float) -> float:
        """Ground height in metres at the nearest post. Points just outside
        the tile clamp to its edge. A void post reads as 0 m (sea level),
        the same value the rest of FlightCore uses where it has no
        terrain."""
        col = min(max(round((lon - self.origin_lon) / self.lon_step), 0), self.cols - 1)
        row = min(max(round((lat - self.origin_lat) / self.lat_step), 0), self.rows - 1)
        raw = int(self._open()[col, 4 + row])
        value = -(raw & 0x7FFF) if raw & 0x8000 else raw
        return 0.0 if value == _VOID else float(value)


class TerrainLibrary:
    """Every DTED tile found under the given folders, plus any
    already-built ElevationGrid (.npz) grids, behind the same two calls
    the line-of-sight code already uses: has_coverage() and height_m().

    Tiles are indexed by the whole-degree cell their south-west corner
    sits in. Where two files cover the same cell, the one with the finer
    post spacing wins (a .dt2 over a .dt1). Grids are only asked when no
    DTED tile covers the point."""

    def __init__(self, dted_folders: list[str | Path], grids: list = ()):
        self._tiles: dict[tuple[int, int], DtedTile] = {}
        self.skipped: list[tuple[Path, str]] = []
        for folder in dted_folders:
            folder = Path(folder)
            if not folder.is_dir():
                continue
            for path in sorted(folder.rglob("*")):
                if path.suffix.lower() not in DTED_SUFFIXES or not path.is_file():
                    continue
                try:
                    tile = DtedTile(path)
                except (OSError, ValueError) as exc:
                    self.skipped.append((path, str(exc)))
                    continue
                key = (math.floor(tile.origin_lat + 1e-9), math.floor(tile.origin_lon + 1e-9))
                current = self._tiles.get(key)
                if current is None or tile.spacing_deg < current.spacing_deg:
                    self._tiles[key] = tile
        self._grids = list(grids)

    @property
    def tiles(self) -> list[DtedTile]:
        """The tiles in use, one per cell, sorted south-west first."""
        return [self._tiles[k] for k in sorted(self._tiles)]

    def close(self) -> None:
        """Releases every tile's memory map (see DtedTile.close)."""
        for tile in self._tiles.values():
            tile.close()

    def _tile_for(self, lat: float, lon: float) -> DtedTile | None:
        tile = self._tiles.get((math.floor(lat), math.floor(lon)))
        if tile is not None and tile.covers(lat, lon):
            return tile
        return None

    def has_coverage(self, lat: float, lon: float) -> bool:
        if self._tile_for(lat, lon) is not None:
            return True
        return any(g.has_coverage(lat, lon) for g in self._grids)

    def height_m(self, lat: float, lon: float) -> float:
        """Ground height in metres from the DTED tile covering the point,
        else from the first grid that covers it, else 0 m. Callers check
        has_coverage() first when they need to tell real data from that
        fallback, the same contract ElevationGrid.height_m has."""
        tile = self._tile_for(lat, lon)
        if tile is not None:
            return tile.height_m(lat, lon)
        for grid in self._grids:
            if grid.has_coverage(lat, lon):
                return grid.height_m(lat, lon)
        return 0.0


def level_name(tile: DtedTile) -> str:
    """DTED level from the latitude post spacing: 1" is Level 2, 3" is
    Level 1, 30" is Level 0. Anything else is shown as its spacing."""
    seconds = round(tile.lat_step * 3600, 1)
    return {1.0: "Level 2", 3.0: "Level 1", 30.0: "Level 0"}.get(seconds, f'{seconds:g}" posts')


def import_dted_files(paths: list[str | Path], dest_root: str | Path) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Copies DTED files into dest_root/imported, renamed by the tile's
    own header (e.g. imported/e077/n12.dt2) so names from any source line
    up. A file that isn't valid DTED is skipped with its reason. An
    existing file of the same tile and level is replaced. Close any
    TerrainLibrary reading dest_root first: Windows refuses to replace a
    memory-mapped file.

    Returns (written destination paths, [(source path, reason skipped)])."""
    written: list[Path] = []
    skipped: list[tuple[Path, str]] = []
    for src in map(Path, paths):
        try:
            tile = DtedTile(src)
        except (OSError, ValueError) as exc:
            skipped.append((src, str(exc)))
            continue
        lat, lon = math.floor(tile.origin_lat + 1e-9), math.floor(tile.origin_lon + 1e-9)
        dest = (
            Path(dest_root) / "imported" / f"{'e' if lon >= 0 else 'w'}{abs(lon):03d}"
            / f"{'n' if lat >= 0 else 's'}{abs(lat):02d}{src.suffix.lower()}"
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        try:
            shutil.copyfile(src, part)
            os.replace(part, dest)
        except OSError as exc:
            part.unlink(missing_ok=True)
            skipped.append((src, str(exc)))
            continue
        written.append(dest)
    return written, skipped
