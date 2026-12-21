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

    def heights_m(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorised height_m for points already known to lie in this tile: the same nearest post
        (numpy rint rounds half to even, like Python's round), the same edge clamp, the same sign/void
        decoding, read from the memory map with fancy indexing."""
        cols = np.clip(np.rint((lons - self.origin_lon) / self.lon_step), 0, self.cols - 1).astype(np.intp)
        rows = np.clip(np.rint((lats - self.origin_lat) / self.lat_step), 0, self.rows - 1).astype(np.intp)
        raw = self._open()[cols, 4 + rows].astype(np.int32)
        value = np.where(raw & 0x8000, -(raw & 0x7FFF), raw)
        return np.where(value == _VOID, 0.0, value).astype(np.float64)

    @property
    def post_spacing_m(self) -> float:
        """The coarser post spacing in metres (degrees x 111,320 m), the step a horizon table uses
        near an emitter on this tile."""
        return self.spacing_deg * 111_320.0

    def grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
        """Bilinear heights on the grid lats_1d x lons_1d, every point already inside this tile: reads one
        contiguous block of the memory map (columns are longitudes, posts within a column run south to north),
        decodes sign and voids as height_m does (a void reads 0 m), then blends the four posts around each point.
        Returns a [len(lats), len(lons)] array."""
        fr = np.clip((np.asarray(lats_1d, dtype=np.float64) - self.origin_lat) / self.lat_step, 0, self.rows - 1)
        fc = np.clip((np.asarray(lons_1d, dtype=np.float64) - self.origin_lon) / self.lon_step, 0, self.cols - 1)
        r0 = np.floor(fr).astype(np.intp)
        c0 = np.floor(fc).astype(np.intp)
        r1 = np.minimum(r0 + 1, self.rows - 1)
        c1 = np.minimum(c0 + 1, self.cols - 1)
        rlo, rhi, clo, chi = int(r0.min()), int(r1.max()), int(c0.min()), int(c1.max())
        raw = np.asarray(self._open()[clo:chi + 1, 4 + rlo:4 + rhi + 1]).astype(np.int32)  # [col, row]
        value = np.where(raw & 0x8000, -(raw & 0x7FFF), raw)
        block = np.where(value == -32767, 0.0, value).astype(np.float64).T  # [row (south to north), col]
        r0, r1, c0, c1 = r0 - rlo, r1 - rlo, c0 - clo, c1 - clo
        # Separable bilinear: blend the two rows around each latitude, then the two columns around each
        # longitude (the same result as blending four corners, at a fraction of the cost).
        tr = (fr - np.floor(fr))[:, None]
        tc = (fc - np.floor(fc))[None, :]
        rows = block[r0] * (1 - tr) + block[r1] * tr
        return rows[:, c0] * (1 - tc) + rows[:, c1] * tc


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
        self._fingerprint: list[tuple[str, int, int]] | None = None  # fingerprint_items' answer, once asked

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

    def heights_m(self, lats, lons) -> np.ndarray:
        """Vectorised height_m: the same tile (finest wins, by whole-degree cell), then grid, then 0 m
        rule for every point. Points are grouped by cell with one argsort, so each tile's memory map is
        read once per call. Returns an array of lats' shape."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        flat_lat, flat_lon = lats.ravel(), lons.ravel()
        out = np.zeros(flat_lat.size)
        done = np.zeros(flat_lat.size, dtype=bool)
        cell_lat = np.floor(flat_lat).astype(np.int64)
        cell_lon = np.floor(flat_lon).astype(np.int64)
        keys = (cell_lat + 90) * 400 + (cell_lon + 180)
        order = np.argsort(keys, kind="stable")
        sorted_keys = keys[order]
        starts = np.flatnonzero(np.r_[True, sorted_keys[1:] != sorted_keys[:-1]])
        ends = np.r_[starts[1:], sorted_keys.size]
        for start, end in zip(starts, ends):
            idx = order[start:end]
            tile = self._tiles.get((int(cell_lat[idx[0]]), int(cell_lon[idx[0]])))
            if tile is None:
                continue
            la, lo = flat_lat[idx], flat_lon[idx]
            inside = (lo >= tile.origin_lon) & (lo <= tile.max_lon) & (la >= tile.origin_lat) & (la <= tile.max_lat)
            sel = idx[inside]
            if sel.size:
                out[sel] = tile.heights_m(flat_lat[sel], flat_lon[sel])
                done[sel] = True
        for grid in self._grids:
            todo = np.flatnonzero(~done)
            if not todo.size:
                break
            covered = grid.covers_many(flat_lat[todo], flat_lon[todo])
            sel = todo[covered]
            if sel.size:
                out[sel] = grid.heights_m(flat_lat[sel], flat_lon[sel])
                done[sel] = True
        return out.reshape(lats.shape)

    def post_spacing_m(self, lat: float, lon: float) -> float | None:
        """Post spacing in metres of the data covering lat/lon (the DTED tile, else the first grid that
        covers it), or None where there is none."""
        tile = self._tile_for(lat, lon)
        if tile is not None:
            return tile.post_spacing_m
        for grid in self._grids:
            if grid.has_coverage(lat, lon):
                return grid.post_spacing_m(lat, lon)
        return None

    def fingerprint_items(self) -> list[tuple[str, int, int]]:
        """(path, size, mtime_ns) of every tile and grid file in use, sorted: what the mask cache key
        hashes so changed terrain rebuilds every table. The files are read once per library and the
        answer kept, because a mask request can come every tick; a terrain reload makes a new library."""
        if self._fingerprint is not None:
            return self._fingerprint
        items = []
        for path in [t.path for t in self.tiles] + [g.path for g in self._grids if getattr(g, "path", None)]:
            try:
                st = Path(path).stat()
                items.append((str(path), st.st_size, st.st_mtime_ns))
            except OSError:
                items.append((str(path), -1, -1))
        self._fingerprint = sorted(items)
        return self._fingerprint

    def grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
        """Heights on the grid lats_1d x lons_1d with height_m's rule (the DTED tile of each whole-degree
        cell, bilinear; else the first grid that covers the point; else 0 m). Returns [len(lats), len(lons)]."""
        lats_1d = np.asarray(lats_1d, dtype=np.float64)
        lons_1d = np.asarray(lons_1d, dtype=np.float64)
        out = np.zeros((lats_1d.size, lons_1d.size))
        done = np.zeros(out.shape, dtype=bool)
        cell_lat = np.floor(lats_1d).astype(np.int64)
        cell_lon = np.floor(lons_1d).astype(np.int64)
        for cl in np.unique(cell_lat):
            rows = np.flatnonzero(cell_lat == cl)
            for cn in np.unique(cell_lon):
                cols = np.flatnonzero(cell_lon == cn)
                tile = self._tiles.get((int(cl), int(cn)))
                if tile is None:
                    continue
                r_in = rows[(lats_1d[rows] >= tile.origin_lat) & (lats_1d[rows] <= tile.max_lat)]
                c_in = cols[(lons_1d[cols] >= tile.origin_lon) & (lons_1d[cols] <= tile.max_lon)]
                if r_in.size and c_in.size:
                    out[np.ix_(r_in, c_in)] = tile.grid_heights(lats_1d[r_in], lons_1d[c_in])
                    done[np.ix_(r_in, c_in)] = True
        if not done.all():
            lon_g, lat_g = np.meshgrid(lons_1d, lats_1d)
            for grid in self._grids:
                todo = ~done & grid.covers_many(lat_g, lon_g)
                if todo.any():
                    out[todo] = grid.heights_m(lat_g[todo], lon_g[todo])
                    done |= todo
        return out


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
