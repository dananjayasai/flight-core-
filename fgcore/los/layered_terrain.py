"""The terrain every line-of-sight check reads once the user has imports or edits (E2 spec 4.2): layers,
bottom to top, the base (a TerrainLibrary: DTED, then the bundled grid, else 0 m), the enabled imports in
list order (top of the list wins), then the baked edit tiles. At any point the highest layer with a real
height wins; a void (NaN) falls through to the layer below.

LayeredTerrain has TerrainLibrary's methods (has_coverage, height_m, heights_m, post_spacing_m,
fingerprint_items, tiles, skipped, close), so nothing that uses terrain needs to know which one it has.
MainWindow hands out the plain TerrainLibrary when nothing is on, so today's code path stays unchanged.

The edit grid: baked posts lie on one fixed worldwide grid of 1/3 arc-second (POSTS_PER_DEG per degree).
A tile is TILE_POSTS x TILE_POSTS posts. Post (ilat, ilon) = (rint(lat x 10800), rint(lon x 10800));
its tile is (ilat // 540, ilon // 540). Tiles never share a post, so a lookup needs no seam rule.

Two extras serve E2 spec 4.4 (thin shapes far away): edit_spans (where a straight path crosses edited
tiles, for 7 m sampling) and edit_block_maxima (each edited tile reduced to blocks, keeping each block's
highest post, for raising a horizon table)."""

import math

import numpy as np

POSTS_PER_DEG = 10800
STEP_DEG = 1.0 / POSTS_PER_DEG
TILE_POSTS = 540
STEP_M = STEP_DEG * 111_320.0  # the post spacing post_spacing_m reports on edited ground (about 10.3 m)


def tile_key(lat: float, lon: float) -> tuple[int, int]:
    """The (lat index, lon index) of the edit tile holding the post nearest lat/lon."""
    return (int(round(lat * POSTS_PER_DEG)) // TILE_POSTS, int(round(lon * POSTS_PER_DEG)) // TILE_POSTS)


def tile_axes(key: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """(lats north to south, lons west to east) of a tile's 540 rows and 540 columns of posts."""
    ti, tj = key
    lats = (ti * TILE_POSTS + TILE_POSTS - 1 - np.arange(TILE_POSTS)) / POSTS_PER_DEG
    lons = (tj * TILE_POSTS + np.arange(TILE_POSTS)) / POSTS_PER_DEG
    return lats, lons


def tile_bounds(key: tuple[int, int]) -> tuple[float, float, float, float]:
    """(west, south, east, north) of a tile's covered area: its outer posts plus half a step."""
    lats, lons = tile_axes(key)
    h = STEP_DEG / 2
    return lons[0] - h, lats[-1] - h, lons[-1] + h, lats[0] + h


class LayeredTerrain:
    """See the module docstring. base: a TerrainLibrary. imports: one list of HeightRaster per enabled
    import, top of the list first. edit_tiles: tile key -> HeightRaster of a baked tile."""

    def __init__(self, base, imports: list, edit_tiles: dict):
        self.base = base
        self.imports = [list(files) for files in imports]
        self.edit_tiles = dict(edit_tiles)
        self._import_bounds = [self._union_bounds(files) for files in self.imports]
        self._edit_bounds = self._union_bounds([_BoundsOf(k) for k in self.edit_tiles]) if self.edit_tiles else None
        self._fingerprint = None
        self._blocks: dict = {}  # (tile key, block size) -> (lats, lons, heights) of block maxima

    @staticmethod
    def _union_bounds(rasters) -> tuple[float, float, float, float] | None:
        """(west, south, east, north) around every raster's covered area, or None for none."""
        if not rasters:
            return None
        return (min(r.west - r.lon_step / 2 for r in rasters), min(r.south - r.lat_step / 2 for r in rasters),
                max(r.east + r.lon_step / 2 for r in rasters), max(r.north + r.lat_step / 2 for r in rasters))

    # --- TerrainLibrary's interface ----------------------------------------------------------------

    @property
    def tiles(self):
        """The base's DTED tiles (Terrain Status lists them)."""
        return self.base.tiles

    @property
    def skipped(self):
        """The base's unreadable DTED files."""
        return self.base.skipped

    def close(self) -> None:
        """Releases every memory map: the base's, the imports' and the edit tiles'. Only
        MainWindow._reload_terrain calls it, before replacing DTED files."""
        self.base.close()
        for files in self.imports:
            for raster in files:
                raster.close()
        for raster in self.edit_tiles.values():
            raster.close()

    def heights_m(self, lats, lons) -> np.ndarray:
        """Vectorised heights: edit tiles first, then each import top-first, each asked only for points
        still without a height; the base (which answers 0 m where it has nothing) fills the rest."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        flat_lat, flat_lon = lats.ravel(), lons.ravel()
        out = self.edit_heights_m(flat_lat, flat_lon) if self.edit_tiles else np.full(flat_lat.size, np.nan)
        for files, bounds in zip(self.imports, self._import_bounds):
            todo = np.flatnonzero(np.isnan(out) & _inside(bounds, flat_lat, flat_lon))
            for raster in files:
                if not todo.size:
                    break
                got = raster.heights_m(flat_lat[todo], flat_lon[todo])
                ok = ~np.isnan(got)
                out[todo[ok]] = got[ok]
                todo = todo[~ok]
        todo = np.flatnonzero(np.isnan(out))
        if todo.size:
            out[todo] = self.base.heights_m(flat_lat[todo], flat_lon[todo])
        return out.reshape(lats.shape)

    def _top_height(self, lat: float, lon: float) -> tuple[float, float | None]:
        """(height, post spacing in metres) from the highest import or edit layer with a real height at
        lat/lon, or (NaN, None) when only the base has one."""
        if self.edit_tiles:
            raster = self.edit_tiles.get(tile_key(lat, lon))
            if raster is not None:
                h = float(raster.heights_m(np.array([lat]), np.array([lon]))[0])
                if not math.isnan(h):
                    return h, STEP_M
        for files, bounds in zip(self.imports, self._import_bounds):
            if not _inside(bounds, lat, lon):
                continue
            for raster in files:
                h = float(raster.heights_m(np.array([lat]), np.array([lon]))[0])
                if not math.isnan(h):
                    return h, raster.post_spacing_m
        return math.nan, None

    def has_coverage(self, lat: float, lon: float) -> bool:
        """True where an import or an edit has a real height, else the base's answer."""
        return not math.isnan(self._top_height(lat, lon)[0]) or self.base.has_coverage(lat, lon)

    def height_m(self, lat: float, lon: float) -> float:
        """The top layer's height at lat/lon (the base's, 0 m where it has nothing)."""
        h = self._top_height(lat, lon)[0]
        return self.base.height_m(lat, lon) if math.isnan(h) else h

    def post_spacing_m(self, lat: float, lon: float) -> float | None:
        """The post spacing of the layer that supplies the height at lat/lon."""
        h, spacing = self._top_height(lat, lon)
        return self.base.post_spacing_m(lat, lon) if math.isnan(h) else spacing

    def fingerprint_items(self) -> list[tuple[str, int, int]]:
        """The base's items, then each import file's (path, size, mtime) tagged with its place in the list
        (order decides which layer wins), then each edit tile's name. Tile names are hashes of their content,
        so an undo gives back the same items and the mask cache finds the old tables."""
        if self._fingerprint is None:
            items = list(self.base.fingerprint_items())
            for i, files in enumerate(self.imports):
                for raster in files:
                    try:
                        st = raster.path.stat()
                        items.append((f"import:{i}:{raster.path}", st.st_size, st.st_mtime_ns))
                    except OSError:
                        items.append((f"import:{i}:{raster.path}", -1, -1))
            items += sorted((f"edit:{r.path.name}", 0, 0) for r in self.edit_tiles.values())
            self._fingerprint = items
        return self._fingerprint

    # --- below the edits (what the bake starts from) ------------------------------------------------

    def below_edits_grid(self, lats_1d, lons_1d) -> np.ndarray:
        """Bilinear heights on a lat/lon grid from the base and the imports only (no edit tiles): what a
        bake starts from (E2 spec 4.3, step 1). The base's grid_heights answers 0 m where it has nothing."""
        out = self.base.grid_heights(lats_1d, lons_1d)
        for files in reversed(self.imports):  # bottom import first, so the top one is written last and wins
            for raster in files:
                got = raster.grid_heights(lats_1d, lons_1d)
                ok = ~np.isnan(got)
                out[ok] = got[ok]
        return out

    # --- edited ground (E2 spec 4.4) ---------------------------------------------------------------

    def edit_heights_m(self, lats, lons) -> np.ndarray:
        """Heights from the edit tiles only, NaN wherever no edit wrote a post."""
        lats = np.asarray(lats, dtype=np.float64).ravel()
        lons = np.asarray(lons, dtype=np.float64).ravel()
        out = np.full(lats.size, np.nan)
        if not self.edit_tiles:
            return out
        near = np.flatnonzero(_inside(self._edit_bounds, lats, lons))
        if not near.size:
            return out
        ti = np.rint(lats[near] * POSTS_PER_DEG).astype(np.int64) // TILE_POSTS
        tj = np.rint(lons[near] * POSTS_PER_DEG).astype(np.int64) // TILE_POSTS
        keys = ti * 100_000 + tj
        order = np.argsort(keys, kind="stable")
        sorted_keys = keys[order]
        starts = np.flatnonzero(np.r_[True, sorted_keys[1:] != sorted_keys[:-1]])
        for start, end in zip(starts, np.r_[starts[1:], sorted_keys.size]):
            idx = near[order[start:end]]
            raster = self.edit_tiles.get((int(ti[order[start]]), int(tj[order[start]])))
            if raster is not None:
                out[idx] = raster.heights_m(lats[idx], lons[idx])
        return out

    def edit_spans(self, lat1: float, lon1: float, lat2: float, lon2: float) -> list[tuple[float, float]]:
        """The parts (t0, t1), 0 <= t0 < t1 <= 1, of the straight lat/lon segment from point 1 to point 2
        that lie inside edited tiles, merged where they touch. One vectorised slab clip over every tile."""
        if not self.edit_tiles:
            return []
        b = np.array([tile_bounds(k) for k in self.edit_tiles])  # west, south, east, north
        d_lon, d_lat = lon2 - lon1, lat2 - lat1
        t0 = np.zeros(len(b))
        t1 = np.ones(len(b))
        ok = np.ones(len(b), dtype=bool)
        for start, delta, lo, hi in ((lon1, d_lon, b[:, 0], b[:, 2]), (lat1, d_lat, b[:, 1], b[:, 3])):
            if abs(delta) < 1e-15:
                ok &= (start >= lo) & (start <= hi)
                continue
            a, c = (lo - start) / delta, (hi - start) / delta
            t0 = np.maximum(t0, np.minimum(a, c))
            t1 = np.minimum(t1, np.maximum(a, c))
        ok &= t0 < t1
        spans = sorted(zip(t0[ok].tolist(), t1[ok].tolist()))
        merged: list[list[float]] = []
        for s, e in spans:
            if merged and s <= merged[-1][1] + 1e-12:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        return [(s, e) for s, e in merged]

    def edit_block_maxima(self, key: tuple[int, int], block: int):
        """(lats, lons, heights) of one edit tile reduced to block x block post blocks, each giving its
        highest written post (block must divide 540). Blocks with no written post are left out. Kept per
        (tile, block), since every horizon table asks for the same reductions."""
        cached = self._blocks.get((key, block))
        if cached is not None:
            return cached
        raster = self.edit_tiles[key]
        heights = raster._clean(np.asarray(raster._open()))
        n = TILE_POSTS // block
        work = np.where(np.isnan(heights), -np.inf, heights).reshape(n, block, n, block).transpose(0, 2, 1, 3)
        work = work.reshape(n, n, block * block)
        best = work.argmax(axis=2)
        top = np.take_along_axis(work, best[..., None], axis=2)[..., 0]
        rows = np.arange(n)[:, None] * block + best // block
        cols = np.arange(n)[None, :] * block + best % block
        keep = np.isfinite(top)
        lats_axis, lons_axis = tile_axes(key)
        result = (lats_axis[rows[keep]], lons_axis[cols[keep]], top[keep])
        self._blocks[(key, block)] = result
        return result


class _BoundsOf:
    """A tile key dressed as a raster (west/east/south/north and steps) so _union_bounds can take it."""

    def __init__(self, key):
        lats, lons = tile_axes(key)
        self.west, self.east, self.north, self.south = lons[0], lons[-1], lats[0], lats[-1]
        self.lon_step = self.lat_step = STEP_DEG


def _inside(bounds, lats, lons):
    """True where lat/lon lies inside (west, south, east, north); False everywhere for None."""
    if bounds is None:
        return np.zeros(np.shape(lats), dtype=bool) if np.ndim(lats) else False
    w, s, e, n = bounds
    return (lons >= w) & (lons <= e) & (lats >= s) & (lats <= n)
