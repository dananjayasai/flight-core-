"""Reads terrain points from text files (CSV, tab-separated or whitespace XYZ) for Tools > Terrain > Import
Terrain (E2 spec 5.1).

sniff_text(path) looks at the top of a file: which separator it uses, whether the first row is a header of
column names, which columns are latitude / longitude / height (or easting / northing / height) judging by
those names, and the first 20 data rows for the import dialog's preview. read_points(path, table, columns)
then reads every row of the chosen columns into numpy arrays (at most MAX_POINTS rows; a bad number names
its row). regular_grid(...) tells whether the points already form a full, evenly spaced grid, so they can be
written as a raster directly instead of being interpolated.

Row numbers in error messages are line numbers of the file (the first line is row 1), as a text editor
shows them. Blank lines and lines starting with '#' are skipped."""

import math
from dataclasses import dataclass, field

import numpy as np

MAX_POINTS = 5_000_000
# What the "too many points" message says (the limit users are told about, whatever MAX_POINTS is patched to).
LIMIT_TEXT = "5,000,000"
PREVIEW_ROWS = 20
_CHUNK = 200_000  # lines parsed per numpy call

# Header names (lower case) that identify a column.
_LAT_NAMES = {"lat", "latitude"}
_LON_NAMES = {"lon", "long", "lng", "longitude"}
_HEIGHT_NAMES = {"h", "height", "elev", "elevation", "alt", "altitude", "z"}
_X_NAMES = {"x", "easting"}
_Y_NAMES = {"y", "northing"}


@dataclass
class TextTable:
    """What sniff_text found. header: column names, or None when the first row is numbers; rows: the first 20
    data rows as text, for the preview; delimiter: ",", "\\t" or None (any whitespace); guess: {"lat": i,
    "lon": i, "height": i} (column indexes) found from the header names, or {} when not all three were found
    (with projected columns the keys are still "lon" = easting and "lat" = northing); projected: the guessed
    columns are easting/northing, so the points need a coordinate system."""

    header: list[str] | None
    rows: list[list[str]]
    delimiter: str | None
    guess: dict = field(default_factory=dict)
    projected: bool = False


def _split(line: str, delimiter: str | None) -> list[str]:
    """Fields of one line (stripped); delimiter None splits on any run of whitespace."""
    if delimiter is None:
        return line.split()
    return [f.strip() for f in line.split(delimiter)]


def _is_number(text: str) -> bool:
    """True when text parses as a float."""
    try:
        float(text)
        return True
    except ValueError:
        return False


def _data_lines(path):
    """Yields (line number, stripped text) of every non-blank, non-comment line of the file."""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
        for number, line in enumerate(handle, start=1):
            text = line.strip()
            if text and not text.startswith("#"):
                yield number, text


def sniff_text(path) -> TextTable:
    """Reads the top of the file: the separator (a comma or tab on the first line, else whitespace), whether
    the first row is a header (any field that is not a number), the first 20 data rows and the columns the
    header names point to. Raises ValueError for a file with no data."""
    first = []
    for _, text in _data_lines(path):
        first.append(text)
        if len(first) > PREVIEW_ROWS + 1:
            break
    if not first:
        raise ValueError("the file holds no data rows")
    delimiter = "," if "," in first[0] else "\t" if "\t" in first[0] else None
    top = [_split(t, delimiter) for t in first]
    header = None
    if not all(_is_number(f) for f in top[0]):
        header, top = [f.strip('"').strip() for f in top[0]], top[1:]
    table = TextTable(header=header, rows=top[:PREVIEW_ROWS], delimiter=delimiter)
    if header:
        names = [h.lower() for h in header]

        def find(wanted):
            """Index of the first column whose name is in wanted, else None."""
            return next((i for i, n in enumerate(names) if n in wanted), None)

        height = find(_HEIGHT_NAMES)
        lat, lon = find(_LAT_NAMES), find(_LON_NAMES)
        x, y = find(_X_NAMES), find(_Y_NAMES)
        if lat is not None and lon is not None and height is not None:
            table.guess = {"lat": lat, "lon": lon, "height": height}
        elif x is not None and y is not None and height is not None:
            table.guess = {"lat": y, "lon": x, "height": height}
            table.projected = True
    return table


def read_points(path, table: TextTable, columns: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(xs, ys, heights) of every data row: xs = the "lon" column, ys = the "lat" column, heights = the
    "height" column of `columns` ({"lat": i, "lon": i, "height": i}); lon/lat in degrees, or easting/northing
    when the table is projected. Parses 200,000 lines per numpy call. Raises ValueError naming the row for a
    short row or a field that is not a finite number, and ValueError (mentioning 5,000,000) past MAX_POINTS."""
    cols = [columns["lon"], columns["lat"], columns["height"]]
    need = max(cols) + 1
    skip_header = table.header is not None
    out = [[], [], []]
    pending: list[tuple[int, list[str]]] = []
    count = 0

    def flush():
        """Converts the pending lines to three float arrays; a failure is re-scanned row by row to name the row."""
        if not pending:
            return
        try:
            block = [np.array([fields[c] for _, fields in pending], dtype=np.float64) for c in cols]
            bad = ~(np.isfinite(block[0]) & np.isfinite(block[1]) & np.isfinite(block[2]))
            if bad.any():
                raise ValueError
        except ValueError:
            for number, fields in pending:
                for c in cols:
                    if not _is_number(fields[c]) or not np.isfinite(float(fields[c])):
                        raise ValueError(f"row {number}: '{fields[c]}' is not a number") from None
            raise
        for k in range(3):
            out[k].append(block[k])
        pending.clear()

    for number, text in _data_lines(path):
        if skip_header:
            skip_header = False
            continue
        fields = _split(text, table.delimiter)
        if len(fields) < need:
            raise ValueError(f"row {number}: has {len(fields)} columns, expected at least {need}")
        count += 1
        if count > MAX_POINTS:
            raise ValueError(f"the file has more than {LIMIT_TEXT} points, which is the most one import takes")
        pending.append((number, fields))
        if len(pending) >= _CHUNK:
            flush()
    flush()
    if not out[0]:
        raise ValueError("the file holds no data rows")
    return tuple(np.concatenate(a) for a in out)


REFERENCE_SAMPLES = 2000  # points read from the top of a text file for the height-reference check


def sample_points(path, table: TextTable, columns: dict, limit: int = REFERENCE_SAMPLES) -> list[list[float]]:
    """Up to `limit` [lat, lon, height] rows read from the top of the file with the chosen columns
    ({"lat": i, "lon": i, "height": i}), for terrain_import.reference_check (spec 5.3). Rows that are short,
    not numbers, or not a latitude/longitude (|lat| > 90, |lon| > 180) are skipped, so a bad row never
    blocks the warning. Reads only as many lines as it needs.
    ponytail: the first rows only, not an even spread over the file; a survey file that changes its height
    reference half-way through is not caught. Read a stride over the whole file if that ever matters."""
    out: list[list[float]] = []
    skip_header = table.header is not None
    for _, text in _data_lines(path):
        if skip_header:
            skip_header = False
            continue
        fields = _split(text, table.delimiter)
        try:
            row = [float(fields[columns["lat"]]), float(fields[columns["lon"]]), float(fields[columns["height"]])]
        except (ValueError, IndexError):
            continue
        if all(math.isfinite(v) for v in row) and abs(row[0]) <= 90.0 and abs(row[1]) <= 180.0:
            out.append(row)
            if len(out) >= limit:
                break
    return out


def regular_grid(xs, ys, heights):
    """(heights[rows north to south, cols], west, north, step) when the points form a full, evenly spaced grid
    with the same spacing along both axes, else None. The spacing is the smallest gap between distinct
    coordinates; every point must then sit within a thousandth of a step of its cell, with every cell hit
    exactly once."""
    xs, ys, heights = (np.asarray(a, dtype=np.float64) for a in (xs, ys, heights))
    ux, uy = np.unique(xs), np.unique(ys)
    if ux.size < 2 or uy.size < 2 or ux.size * uy.size != xs.size:
        return None
    step = min(np.diff(ux).min(), np.diff(uy).min())
    if step <= 0:
        return None
    west, north = ux[0], uy[-1]
    cols = np.rint((xs - west) / step).astype(np.int64)
    rows = np.rint((north - ys) / step).astype(np.int64)
    if (cols.max() != ux.size - 1 or rows.max() != uy.size - 1
            or np.abs(west + cols * step - xs).max() > step * 1e-3
            or np.abs(north - rows * step - ys).max() > step * 1e-3):
        return None
    grid = np.full((uy.size, ux.size), np.nan)
    seen = np.zeros(grid.shape, dtype=bool)
    grid[rows, cols] = heights
    seen[rows, cols] = True
    if not seen.all():
        return None
    return grid, float(west), float(north), float(step)
