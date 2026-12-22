"""Measured antenna patterns read from files, offline. See
docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section
3.3. Two formats:

- MSI Planet (.msi, .pln), the plain-text format antenna makers publish
  datasheet patterns in: "KEY value" header lines (GAIN is required, in
  dBd unless followed by "dBi"; NAME and FREQUENCY are optional), then a
  "HORIZONTAL 360" and a "VERTICAL 360" block of exactly 360
  "angle attenuation_dB" lines each (whole-degree angles 0-359, each
  once, attenuation at or above 0 dB below peak). Vertical angles count
  from the horizon downward (90 = straight down).
- CSV: a header line, then "az_deg,el_deg,gain_dbi" rows forming a
  complete regular grid, or "az_deg,gain_dbi" rows (azimuth only).
  Azimuth -180 to 360 (stored as -180 to 180), elevation -90 to 90. A
  file may list both ends of the wrap (0 and 360, or -180 and 180) when
  their gains are equal; the repeat is dropped.

Both readers return the dict that AntennaSettings.pattern stores and
fgcore.antennas.patterns evaluates, and raise only PatternFileError,
whose message names the failing line. Plain Python, no Qt."""

import math
import os

from fgcore.attachments.model import MAX_PATTERN_POINTS

MAX_PATTERN_FILE_BYTES = 1024 * 1024
DBD_TO_DBI = 2.15


class PatternFileError(Exception):
    """A pattern file that can't be used; the message says why and where."""


def _read_lines(path: str) -> list[str]:
    """The file's lines. Rejects a missing or unreadable file and one over
    MAX_PATTERN_FILE_BYTES. Latin-1 decoding accepts any byte, so a stray
    non-ASCII character in a NAME line can't stop the import."""
    try:
        size = os.path.getsize(path)
        if size > MAX_PATTERN_FILE_BYTES:
            raise PatternFileError(f"File is {size} bytes; the limit is {MAX_PATTERN_FILE_BYTES} bytes (1 MiB).")
        with open(path, "r", encoding="latin-1") as handle:
            lines = handle.read().splitlines()
        # A UTF-8 byte-order mark (Excel writes one) reads as "\xef\xbb\xbf"
        # in latin-1; strip it, and the decoded "\ufeff" form, so the first
        # line's key (NAME, GAIN...) is recognised.
        if lines:
            lines[0] = lines[0].removeprefix("\xef\xbb\xbf").removeprefix("\ufeff")
        return lines
    except OSError as error:
        raise PatternFileError(f"Can't read the file: {error}") from error


def _number(text: str, line_number: int, what: str) -> float:
    """text as a finite float, or PatternFileError naming the line."""
    try:
        value = float(text)
    except ValueError:
        raise PatternFileError(f"Line {line_number}: {what} {text!r} is not a number.") from None
    if not math.isfinite(value):
        raise PatternFileError(f"Line {line_number}: {what} must be a finite number.")
    return value


def read_msi(path: str) -> dict:
    """Reads an MSI Planet file into {"format": "msi", "name",
    "frequency_mhz" (None if absent), "peak_dbi", "horizontal",
    "vertical"}, each cut a list of 360 attenuations indexed by degree."""
    lines = _read_lines(path)
    header: dict[str, tuple[str, int]] = {}
    cuts: dict[str, list[float]] = {}
    index = 0
    while index < len(lines):
        line_number = index + 1
        parts = lines[index].split()
        index += 1
        if not parts:
            continue
        key = parts[0].upper()
        if key in ("HORIZONTAL", "VERTICAL"):
            if key in cuts:
                raise PatternFileError(f"Line {line_number}: a second {key} block.")
            if len(parts) < 2 or parts[1] != "360":
                raise PatternFileError(f"Line {line_number}: {key} must be followed by 360 (one value per degree).")
            values: list[float | None] = [None] * 360
            for _ in range(360):
                if index >= len(lines):
                    raise PatternFileError(f"Line {index}: the {key} block ends before 360 lines.")
                row_number = index + 1
                row = lines[index].split()
                index += 1
                if len(row) < 2:
                    raise PatternFileError(f"Line {row_number}: expected 'angle attenuation'.")
                angle = _number(row[0], row_number, "angle")
                if angle != int(angle) or not 0 <= angle <= 359:
                    raise PatternFileError(f"Line {row_number}: angle must be a whole degree from 0 to 359.")
                if values[int(angle)] is not None:
                    raise PatternFileError(f"Line {row_number}: angle {int(angle)} appears twice.")
                attenuation = _number(row[1], row_number, "attenuation")
                if attenuation < 0:
                    raise PatternFileError(f"Line {row_number}: attenuation must be 0 dB or more below the peak.")
                values[int(angle)] = attenuation
            cuts[key] = values
        else:
            header[key] = (" ".join(parts[1:]), line_number)
    if "GAIN" not in header:
        raise PatternFileError("The file has no GAIN line.")
    gain_text, gain_line = header["GAIN"]
    gain_parts = gain_text.split()
    if not gain_parts:
        raise PatternFileError(f"Line {gain_line}: GAIN has no value.")
    gain = _number(gain_parts[0], gain_line, "gain")
    unit = gain_parts[1].lower() if len(gain_parts) > 1 else "dbd"
    if unit not in ("dbd", "dbi", "dbic"):
        raise PatternFileError(f"Line {gain_line}: gain unit {gain_parts[1]!r} is not dBd, dBi or dBic.")
    # dBic (circular-polarised isotropic) is taken as dBi; no unit means dBd.
    is_dbi = unit != "dbd"
    peak_dbi = gain if is_dbi else gain + DBD_TO_DBI
    if not -10.0 <= peak_dbi <= 60.0:
        raise PatternFileError(f"Line {gain_line}: gain must give a peak between -10 and 60 dBi.")
    for key in ("HORIZONTAL", "VERTICAL"):
        if key not in cuts:
            raise PatternFileError(f"The file has no {key} 360 block.")
    frequency = None
    if "FREQUENCY" in header and header["FREQUENCY"][0].split():
        frequency_text, frequency_line = header["FREQUENCY"]
        frequency = _number(frequency_text.split()[0], frequency_line, "frequency")
    name = header["NAME"][0] if "NAME" in header and header["NAME"][0] else os.path.splitext(os.path.basename(path))[0]
    return {"format": "msi", "name": name, "frequency_mhz": frequency, "peak_dbi": peak_dbi,
            "horizontal": cuts["HORIZONTAL"], "vertical": cuts["VERTICAL"]}


def read_csv(path: str) -> dict:
    """Reads a CSV pattern into {"format": "csv", "name", "peak_dbi",
    "az", "el", "gain"}: az and el sorted ascending (el None for an
    azimuth-only file), gain[i][j] for az[i], el[j] (or gain[i]).
    Azimuths are folded into [-180, 180), so a closed-circle file that
    lists both ends of the wrap (0 and 360, or -180 and 180) gives the
    same azimuth twice: the second row is dropped when its gain equals
    the first's to within WRAP_GAIN_TOLERANCE_DB (_wrap_duplicate), and is
    an error when it differs by more."""
    lines = _read_lines(path)
    # (line number, [az folded, (el,) gain], az as written in the file)
    rows: list[tuple[int, list[float], float]] = []
    columns = None
    first_line = True
    for index, raw in enumerate(lines):
        line_number = index + 1
        text = raw.strip()
        if not text:
            continue
        cells = [cell.strip() for cell in text.split(",")]
        if first_line:
            # The first non-blank line may be a header ("az_deg,el_deg,gain_dbi"); skip it if any cell is text.
            first_line = False
            if _is_header(cells):
                continue
        if columns is None:
            columns = len(cells)
            if columns not in (2, 3):
                raise PatternFileError(f"Line {line_number}: expected 2 columns (az, gain) or 3 (az, el, gain).")
        elif len(cells) != columns:
            raise PatternFileError(f"Line {line_number}: expected {columns} columns like the first row.")
        values = [_number(cell, line_number, name) for cell, name in
                  zip(cells, ("azimuth", "elevation", "gain") if columns == 3 else ("azimuth", "gain"))]
        if not -180.0 <= values[0] <= 360.0:
            raise PatternFileError(f"Line {line_number}: azimuth must be between -180 and 360 degrees.")
        if columns == 3 and not -90.0 <= values[1] <= 90.0:
            raise PatternFileError(f"Line {line_number}: elevation must be between -90 and 90 degrees.")
        raw_az = values[0]
        values[0] = ((values[0] + 180.0) % 360.0) - 180.0
        rows.append((line_number, values, raw_az))
        if len(rows) > MAX_PATTERN_POINTS:
            raise PatternFileError(f"Line {line_number}: more than {MAX_PATTERN_POINTS} points.")
    if not rows:
        raise PatternFileError("The file has no data rows.")
    name = os.path.splitext(os.path.basename(path))[0]
    if columns == 2:
        by_az: dict[float, float] = {}
        raw_by_az: dict[float, float] = {}
        for line_number, (az, gain), raw_az in rows:
            if az in by_az:
                if _wrap_duplicate(raw_by_az[az], raw_az, by_az[az], gain):
                    continue
                raise PatternFileError(f"Line {line_number}: azimuth {az:g} appears twice.")
            by_az[az], raw_by_az[az] = gain, raw_az
        az_values = sorted(by_az)
        gains = [by_az[az] for az in az_values]
        return {"format": "csv", "name": name, "peak_dbi": _checked_peak(max(gains)), "az": az_values, "el": None,
                "gain": gains}
    grid: dict[tuple[float, float], float] = {}
    raw_grid: dict[tuple[float, float], float] = {}
    for line_number, (az, el, gain), raw_az in rows:
        if (az, el) in grid:
            if _wrap_duplicate(raw_grid[(az, el)], raw_az, grid[(az, el)], gain):
                continue
            raise PatternFileError(f"Line {line_number}: azimuth {az:g}, elevation {el:g} appears twice.")
        grid[(az, el)], raw_grid[(az, el)] = gain, raw_az
    az_values = sorted({az for az, _el in grid})
    el_values = sorted({el for _az, el in grid})
    if len(grid) != len(az_values) * len(el_values):
        missing = next((az, el) for az in az_values for el in el_values if (az, el) not in grid)
        raise PatternFileError(
            f"The grid is incomplete: azimuth {missing[0]:g}, elevation {missing[1]:g} is missing "
            "(every azimuth needs a value at every elevation)."
        )
    gains = [[grid[(az, el)] for el in el_values] for az in az_values]
    return {"format": "csv", "name": name, "peak_dbi": _checked_peak(max(max(row) for row in gains)),
            "az": az_values, "el": el_values, "gain": gains}


# How far apart (dB) the gains of the two ends of the azimuth wrap may be
# and still count as one row written twice: files are often written with
# rounding, so 0,10.0 and 360,10.001 are the same direction and gain.
WRAP_GAIN_TOLERANCE_DB = 0.01


def _wrap_duplicate(first_raw_az: float, raw_az: float, first_gain: float, gain: float) -> bool:
    """True when a row that folds onto an azimuth already read is the
    other end of the azimuth wrap with the same gain: the two azimuths as
    written are 360 degrees apart (0 and 360, -180 and 180) and the gains
    differ by at most WRAP_GAIN_TOLERANCE_DB, so the row repeats the first
    and can be dropped (the first row's gain is kept)."""
    return abs(raw_az - first_raw_az) == 360.0 and abs(gain - first_gain) <= WRAP_GAIN_TOLERANCE_DB


def _checked_peak(peak_dbi: float) -> float:
    """The table's highest gain, which must lie between -10 and 60 dBi
    (the same limits as an entered peak gain)."""
    if not -10.0 <= peak_dbi <= 60.0:
        raise PatternFileError(f"The highest gain in the file is {peak_dbi:g} dBi; it must be between -10 and 60 dBi.")
    return peak_dbi


def _is_header(cells: list[str]) -> bool:
    """True when any cell is not a number (a header line such as "az_deg,gain_dbi")."""
    for cell in cells:
        try:
            float(cell)
        except ValueError:
            return True
    return False
