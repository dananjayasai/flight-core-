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
        # (west, south, east, north) of every edit tile, one row each, made once: edit_spans clips against it
        # on every straight-line check.
        self._tile_boxes = np.array([tile_bounds(k) for k in self.edit_tiles]) if self.edit_tiles else None
        # The edit tiles in order of their key code (_tile_code), so edit_heights_m finds each point's tile with
        # one np.searchsorted. _written: the written boxes in that order (see _written_all), made on first need.
        keys = sorted(self.edit_tiles, key=lambda k: _tile_code(*k))
        self._sorted_keys = keys
        self._codes = np.array([_tile_code(*k) for k in keys], dtype=np.int64)
        self._written = None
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
        still without a height; the base (which answers 0 m where it has nothing) fills the rest. A layer whose
        bounds (for the edits: the box around every written post) miss the points' own box is skipped."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        flat_lat, flat_lon = lats.ravel(), lons.ravel()
        if not flat_lat.size:
            return np.zeros(lats.shape)
        # The points' own box: a layer whose box it misses is not asked at all (a cheap skip for short paths).
        box = (flat_lon.min(), flat_lat.min(), flat_lon.max(), flat_lat.max())
        edits_near = self.edit_tiles and _overlaps(self._written_all()[2], box)
        out = self.edit_heights_m(flat_lat, flat_lon) if edits_near else np.full(flat_lat.size, np.nan)
        for files, bounds in zip(self.imports, self._import_bounds):
            if not _overlaps(bounds, box):
                continue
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
        lat/lon, or (NaN, None) when only the base has one. An edit tile is read only when lat/lon lies in its
        written box (written_info)."""
        if self.edit_tiles:
            raster = self.edit_tiles.get(tile_key(lat, lon))
            if raster is not None and _inside(written_info(raster)[0], lat, lon):  # else no written post near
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
        """Heights from the edit tiles only, NaN wherever no edit wrote a post. Each point's tile is found by
        np.searchsorted on the sorted tile codes; only points inside the box around every written post, and then
        inside their own tile's written box (written_info), are read, through the tile's HeightRaster.heights_m,
        so a read costs little where edits are small."""
        lats = np.asarray(lats, dtype=np.float64).ravel()
        lons = np.asarray(lons, dtype=np.float64).ravel()
        out = np.full(lats.size, np.nan)
        if not self.edit_tiles:
            return out
        per_tile, _, union = self._written_all()
        if union is None:
            return out
        near = np.flatnonzero(_inside(union, lats, lons))  # only points near some written post go further
        if not near.size:
            return out
        # Each point's tile, by its key code looked up in the sorted codes; points on no edit tile drop out.
        codes = _tile_code(np.rint(lats[near] * POSTS_PER_DEG).astype(np.int64) // TILE_POSTS,
                           np.rint(lons[near] * POSTS_PER_DEG).astype(np.int64) // TILE_POSTS)
        tile = np.minimum(np.searchsorted(self._codes, codes), self._codes.size - 1)
        on_tile = self._codes[tile] == codes
        near, tile = near[on_tile], tile[on_tile]
        # Only points inside their tile's written box can have a height, so only they are read.
        box = per_tile[tile]  # west, south, east, north
        keep = ((lons[near] >= box[:, 0]) & (lats[near] >= box[:, 1])
                & (lons[near] <= box[:, 2]) & (lats[near] <= box[:, 3]))
        near, tile = near[keep], tile[keep]
        for i in (np.unique(tile) if near.size else ()):
            idx = near[tile == i]
            out[idx] = self.edit_tiles[self._sorted_keys[i]].heights_m(lats[idx], lons[idx])
        return out

    def edit_spans(self, lat1: float, lon1: float, lat2: float, lon2: float) -> list[tuple[float, float]]:
        """The parts (t0, t1), 0 <= t0 < t1 <= 1, of the straight lat/lon segment from point 1 to point 2
        that lie inside edited tiles, merged where they touch. One vectorised slab clip over every tile's box (made
        once in __init__), skipped when the segment's own box misses the box around all edit tiles."""
        if not self.edit_tiles:
            return []
        w, s, e, n = self._edit_bounds  # a segment whose box misses every edit tile crosses none
        if max(lon1, lon2) < w or min(lon1, lon2) > e or max(lat1, lat2) < s or min(lat1, lat2) > n:
            return []
        t0, t1, ok = _slab(self._tile_boxes, lat1, lon1, lat2, lon2)
        spans = sorted(zip(t0[ok].tolist(), t1[ok].tolist()))
        merged: list[list[float]] = []
        for s, e in spans:
            if merged and s <= merged[-1][1] + 1e-12:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        return [(s, e) for s, e in merged]

    def crosses_written(self, lat1: float, lon1: float, lat2: float, lon2: float) -> bool:
        """True when the straight lat/lon segment from point 1 to point 2 passes through the written box of
        some edit tile (written_info). When it is False, no point on the segment has an edited height, so
        engine.first_edit_block can skip its 7 m samples."""
        boxes = self.written_boxes()
        return bool(boxes.size) and bool(_slab(boxes, lat1, lon1, lat2, lon2)[2].any())

    def written_boxes(self) -> np.ndarray:
        """(west, south, east, north) rows, one per edit tile with at least one written post (written_info).
        An empty (0, 4) array when no edit wrote anything."""
        return self._written_all()[1]

    def _written_all(self):
        """(every tile's written box in _sorted_keys order as an (n, 4) array, the rows of tiles with a written
        post, the (west, south, east, north) box around all of those or None). Made on first need from
        written_info (which the bake's worker thread has usually read already) and kept: the tiles never
        change. Two threads making it at once both store the same answer."""
        if self._written is None:
            per_tile = np.array([written_info(self.edit_tiles[k])[0] for k in self._sorted_keys]).reshape(-1, 4)
            real = per_tile[np.isfinite(per_tile[:, 0])]
            union = (real[:, 0].min(), real[:, 1].min(), real[:, 2].max(), real[:, 3].max()) if real.size else None
            self._written = (per_tile, real, union)
        return self._written

    def edit_block_maxima(self, key: tuple[int, int], block: int):
        """(lats, lons, heights) of one edit tile reduced to block x block post blocks, each giving its
        highest written post (block must divide 540). Blocks with no written post are left out. Kept per
        (tile, block), since every horizon table asks for the same reductions. Only the blocks that hold written
        posts (written_info's rows and columns, rounded out to whole blocks) are read and reduced; every other
        block would be left out anyway, so the answer, in row-major block order, is the same as reducing the
        whole tile."""
        cached = self._blocks.get((key, block))
        if cached is not None:
            return cached
        raster = self.edit_tiles[key]
        posts = written_info(raster)[1]
        if posts is None:
            result = (np.empty(0), np.empty(0), np.empty(0))
            self._blocks[(key, block)] = result
            return result
        r0, c0 = posts[0] // block * block, posts[2] // block * block  # first post of the first block
        nr, nc = posts[1] // block - posts[0] // block + 1, posts[3] // block - posts[2] // block + 1
        heights = raster._clean(np.asarray(raster._open()[r0:r0 + nr * block, c0:c0 + nc * block]))
        work = np.where(np.isnan(heights), -np.inf, heights).reshape(nr, block, nc, block).transpose(0, 2, 1, 3)
        work = work.reshape(nr, nc, block * block)
        best = work.argmax(axis=2)
        top = np.take_along_axis(work, best[..., None], axis=2)[..., 0]
        rows = r0 + np.arange(nr)[:, None] * block + best // block
        cols = c0 + np.arange(nc)[None, :] * block + best % block
        keep = np.isfinite(top)
        lats_axis, lons_axis = tile_axes(key)
        result = (lats_axis[rows[keep]], lons_axis[cols[keep]], top[keep])
        self._blocks[(key, block)] = result
        return result


# Tile file path -> (written box, written posts) (written_info). Shared by every LayeredTerrain,
# since each bake makes a new one over mostly the same files; one small tuple per baked tile file ever opened.
_WRITTEN_INFO: dict[str, tuple] = {}


def written_info(raster):
    """(written box, written posts) of one baked edit tile (a HeightRaster). The box is (west, south, east,
    north) around the posts an edit actually wrote, widened by one post on every side, so any point whose
    nearest post is written lies inside it; (inf, inf, -inf, -inf), which nothing lies inside, when no post is
    written. The posts are (first row, last row, first column, last column) of the written posts, or None. A
    written post is one with a real height (not the void value, finite), as HeightRaster._clean keeps it.
    Read from the whole tile once and kept in _WRITTEN_INFO by file path: a tile file's name is a hash of its
    content, so a later bake that reuses the file reuses the answer too. The bake's worker thread calls this
    for every tile it opens (TerrainEditController._work), so the first read of a new file (several ms on
    Windows) never lands on the GUI thread."""
    name = str(raster.path)
    info = _WRITTEN_INFO.get(name)
    if info is None:
        data = np.asarray(raster._open())
        written = np.isfinite(data) & (data != raster.nodata)
        rows = np.flatnonzero(written.any(axis=1))
        cols = np.flatnonzero(written.any(axis=0))
        if not rows.size:
            info = ((math.inf, math.inf, -math.inf, -math.inf), None)
        else:
            box = (raster.west + (cols[0] - 1) * raster.lon_step, raster.north - (rows[-1] + 1) * raster.lat_step,
                   raster.west + (cols[-1] + 1) * raster.lon_step, raster.north - (rows[0] - 1) * raster.lat_step)
            info = (box, (int(rows[0]), int(rows[-1]), int(cols[0]), int(cols[-1])))
        _WRITTEN_INFO[name] = info
    return info


def _slab(boxes, lat1, lon1, lat2, lon2):
    """(t0, t1, ok) arrays, one entry per row of boxes (west, south, east, north): where the straight lat/lon
    segment from point 1 (t = 0) to point 2 (t = 1) enters and leaves each box (the slab clip: the t range
    inside the box's longitudes intersected with the one inside its latitudes, kept within 0..1), and whether
    it passes through the box at all (t0 < t1)."""
    d_lon, d_lat = lon2 - lon1, lat2 - lat1
    t0 = np.zeros(len(boxes))
    t1 = np.ones(len(boxes))
    ok = np.ones(len(boxes), dtype=bool)
    for start, delta, lo, hi in ((lon1, d_lon, boxes[:, 0], boxes[:, 2]), (lat1, d_lat, boxes[:, 1], boxes[:, 3])):
        if abs(delta) < 1e-15:
            ok &= (start >= lo) & (start <= hi)
            continue
        a, c = (lo - start) / delta, (hi - start) / delta
        t0 = np.maximum(t0, np.minimum(a, c))
        t1 = np.minimum(t1, np.maximum(a, c))
    ok &= t0 < t1
    return t0, t1, ok


def _tile_code(ti, tj):
    """One integer per tile key (ti * 100 000 + tj; |tj| stays below 3 600), for ints or numpy arrays."""
    return ti * 100_000 + tj


class _BoundsOf:
    """A tile key dressed as a raster (west/east/south/north and steps) so _union_bounds can take it."""

    def __init__(self, key):
        lats, lons = tile_axes(key)
        self.west, self.east, self.north, self.south = lons[0], lons[-1], lats[0], lats[-1]
        self.lon_step = self.lat_step = STEP_DEG


def _overlaps(bounds, box) -> bool:
    """True when two (west, south, east, north) boxes share any point; False when bounds is None."""
    return bounds is not None and bounds[0] <= box[2] and box[0] <= bounds[2] and bounds[1] <= box[3] and box[1] <= bounds[3]


def _inside(bounds, lats, lons):
    """True where lat/lon lies inside (west, south, east, north); False everywhere for None."""
    if bounds is None:
        return np.zeros(np.shape(lats), dtype=bool) if np.ndim(lats) else False
    w, s, e, n = bounds
    return (lons >= w) & (lons <= e) & (lats >= s) & (lats <= n)
