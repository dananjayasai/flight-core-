"""One height file in E2's on-disk format (spec 3.3): raw little-endian float32 rows, north to south
(`.flt`), described by a GDAL EHdr text header (`.hdr`) and a WGS84 `.prj` beside it. -32768 marks a void;
heights are metres above mean sea level. Imports and baked edit tiles both use it, so Python, GDAL and the
3D viewer all read the same files.

Post convention: post (row, col) sits at lon = west + col * step, lat = north - row * step, the centre of
GDAL's pixel (row, col) (EHdr's ULXMAP/ULYMAP name the centre of the upper-left pixel). A point is covered
when it lies within half a step of the outer posts, so files that abut leave no gap between them.

HeightRaster opens a file with numpy.memmap, so a large import costs memory only for the pages it reads.
heights_m answers by nearest post (as DTED does); grid_heights answers bilinearly on a lat/lon grid (the
bake uses it so 30 m data leaves no stair steps in a 10 m tile). Voids and points outside the file are NaN."""

import os
from pathlib import Path

import numpy as np

VOID = -32768.0
# The .prj GDAL writes for EPSG:4326 (ESRI WKT), written beside every height file.
WGS84_PRJ = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
             'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')


def read_header(hdr_path) -> dict:
    """The keys of an EHdr .hdr file, upper-cased, values as text. Raises ValueError when NROWS, NCOLS,
    ULXMAP, ULYMAP, XDIM or YDIM is missing, or the pixel type is not 32-bit little-endian float."""
    keys = {}
    for line in Path(hdr_path).read_text(encoding="ascii", errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            keys[parts[0].upper()] = parts[1]
    missing = [k for k in ("NROWS", "NCOLS", "ULXMAP", "ULYMAP", "XDIM", "YDIM") if k not in keys]
    if missing:
        raise ValueError(f"{hdr_path}: header lacks {', '.join(missing)}")
    if keys.get("PIXELTYPE", "FLOAT").upper() != "FLOAT" or keys.get("NBITS", "32") != "32":
        raise ValueError(f"{hdr_path}: not 32-bit float heights")
    if keys.get("BYTEORDER", "I").upper() not in ("I", "LSBFIRST"):
        raise ValueError(f"{hdr_path}: not little-endian")
    return keys


def write_height_raster(path, heights: np.ndarray, west: float, north: float, step: float) -> None:
    """Writes heights (rows north to south, NaN = void) as path (.flt) with its .hdr and .prj. west/north:
    the lon/lat of post (0, 0); step: the post spacing in degrees (both axes). Each file goes through a
    temporary name and os.replace, so a reader never sees half a file; the .flt is renamed last."""
    path = Path(path)
    rows, cols = heights.shape
    data = np.where(np.isfinite(heights), heights, VOID).astype("<f4")
    hdr = (f"BYTEORDER I\nLAYOUT BIL\nNROWS {rows}\nNCOLS {cols}\nNBANDS 1\nNBITS 32\nPIXELTYPE FLOAT\n"
           f"BANDROWBYTES {cols * 4}\nTOTALROWBYTES {cols * 4}\nULXMAP {float(west)!r}\nULYMAP {float(north)!r}\n"
           f"XDIM {float(step)!r}\nYDIM {float(step)!r}\nNODATA {VOID:g}\n")
    for target, write in ((path.with_suffix(".hdr"), lambda p: p.write_text(hdr, encoding="ascii")),
                          (path.with_suffix(".prj"), lambda p: p.write_text(WGS84_PRJ, encoding="ascii")),
                          (path, lambda p: data.tofile(p))):
        tmp = target.with_name(target.name + f".{os.getpid()}.tmp")
        write(tmp)
        os.replace(tmp, target)


class HeightRaster:
    """One .flt/.hdr pair. Bounds (west, east, south, north) are the outer posts' positions; covered
    bounds reach half a step further (see the module docstring)."""

    def __init__(self, path):
        self.path = Path(path)
        keys = read_header(self.path.with_suffix(".hdr"))
        self.rows, self.cols = int(keys["NROWS"]), int(keys["NCOLS"])
        self.west, self.north = float(keys["ULXMAP"]), float(keys["ULYMAP"])
        self.lon_step, self.lat_step = float(keys["XDIM"]), float(keys["YDIM"])
        self.nodata = float(keys.get("NODATA", VOID))
        self.east = self.west + (self.cols - 1) * self.lon_step
        self.south = self.north - (self.rows - 1) * self.lat_step
        expected = self.rows * self.cols * 4
        size = self.path.stat().st_size
        if size != expected:
            raise ValueError(f"{self.path}: {size} bytes, expected {expected}")
        self._data: np.memmap | None = None

    def _open(self) -> np.memmap:
        """The (rows, cols) float32 memory map, opened on first read."""
        if self._data is None:
            self._data = np.memmap(self.path, dtype="<f4", mode="r", shape=(self.rows, self.cols))
        return self._data

    def close(self) -> None:
        """Drops the memory map (Windows refuses to delete a mapped file); the next read reopens it."""
        self._data = None

    @property
    def post_spacing_m(self) -> float:
        """The coarser post spacing in metres (degrees x 111,320 m), as DtedTile reports it."""
        return max(self.lon_step, self.lat_step) * 111_320.0

    def covers_many(self, lats, lons) -> np.ndarray:
        """True where a point lies within half a step of the outer posts."""
        hx, hy = self.lon_step / 2, self.lat_step / 2
        return ((lons >= self.west - hx) & (lons < self.east + hx)
                & (lats > self.south - hy) & (lats <= self.north + hy))

    def _clean(self, values: np.ndarray) -> np.ndarray:
        """float64 copy with the void value (and any non-finite value) as NaN."""
        out = values.astype(np.float64)
        out[(out == self.nodata) | ~np.isfinite(out)] = np.nan
        return out

    def heights_m(self, lats, lons) -> np.ndarray:
        """Nearest-post heights in metres (NaN for voids and for points not covered)."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        out = np.full(lats.shape, np.nan)
        inside = self.covers_many(lats, lons)
        if inside.any():
            rows = np.clip(np.rint((self.north - lats[inside]) / self.lat_step), 0, self.rows - 1).astype(np.intp)
            cols = np.clip(np.rint((lons[inside] - self.west) / self.lon_step), 0, self.cols - 1).astype(np.intp)
            out[inside] = self._clean(self._open()[rows, cols])
        return out

    def grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
        """Bilinear heights on the grid lats_1d x lons_1d (a [len(lats), len(lons)] array, NaN where not
        covered). Reads one contiguous block of posts. Where a corner post is void, the nearest post's value
        is used instead (NaN if that is void too), so a void never bleeds into its neighbours."""
        lats_1d = np.asarray(lats_1d, dtype=np.float64)
        lons_1d = np.asarray(lons_1d, dtype=np.float64)
        out = np.full((lats_1d.size, lons_1d.size), np.nan)
        hx, hy = self.lon_step / 2, self.lat_step / 2
        in_r = (lats_1d > self.south - hy) & (lats_1d <= self.north + hy)
        in_c = (lons_1d >= self.west - hx) & (lons_1d < self.east + hx)
        if not in_r.any() or not in_c.any():
            return out
        fr = np.clip((self.north - lats_1d[in_r]) / self.lat_step, 0, self.rows - 1)
        fc = np.clip((lons_1d[in_c] - self.west) / self.lon_step, 0, self.cols - 1)
        r0 = np.floor(fr).astype(np.intp)
        c0 = np.floor(fc).astype(np.intp)
        r1 = np.minimum(r0 + 1, self.rows - 1)
        c1 = np.minimum(c0 + 1, self.cols - 1)
        rlo, rhi, clo, chi = int(r0.min()), int(r1.max()), int(c0.min()), int(c1.max())
        block = self._clean(np.asarray(self._open()[rlo:rhi + 1, clo:chi + 1]))
        r0, r1, c0, c1 = r0 - rlo, r1 - rlo, c0 - clo, c1 - clo
        tr = (fr - np.floor(fr))[:, None]
        tc = (fc - np.floor(fc))[None, :]
        # A corner with zero weight must not spoil the sum even when it is void (NaN x 0 is NaN).
        value = np.zeros((r0.size, c0.size))
        bad = np.zeros(value.shape, dtype=bool)
        for rows, cols, weight in ((r0, c0, (1 - tr) * (1 - tc)), (r0, c1, (1 - tr) * tc),
                                   (r1, c0, tr * (1 - tc)), (r1, c1, tr * tc)):
            corner = block[np.ix_(rows, cols)]
            void = np.isnan(corner)
            value += np.where(void, 0.0, corner) * weight
            bad |= void & (weight > 0)
        if bad.any():
            nr = np.where(tr >= 0.5, r1[:, None], r0[:, None])
            nc = np.where(tc >= 0.5, c1[None, :], c0[None, :])
            nearest = block[np.broadcast_to(nr, value.shape), np.broadcast_to(nc, value.shape)]
            value[bad] = nearest[bad]
        out[np.ix_(in_r, in_c)] = value
        return out
