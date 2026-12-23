"""Coordinate text formats for the Position page (docs/superpowers/specs/
2026-12-23-routes-and-positions-design.md, section 8.1): MGRS grid
references and degrees-minutes-seconds, converted on this machine (no
internet, no extra library).

- latlon_to_mgrs / mgrs_to_latlon: WGS-84 UTM by Krueger's series (the
  3-term form, accurate to well under a millimetre inside a zone), then
  the MGRS 100 km square letters (the "AA" lettering scheme), with the
  Norway (32V) and Svalbard (31X-37X) zone exceptions. MGRS covers 80 S
  to 84 N; outside that latlon_to_mgrs returns None.
- format_dms / parse_dms: 12°58'21.4"N style text.

Positions are always stored in decimal degrees; these only change how
they are shown and typed."""

import math
import re

_A = 6378137.0  # WGS-84 semi-major axis (m)
_F = 1.0 / 298.257223563  # WGS-84 flattening
_K0 = 0.9996  # UTM central scale factor
_E0 = 500000.0  # false easting (m)
_N0_SOUTH = 10000000.0  # false northing in the southern hemisphere (m)

_N = _F / (2.0 - _F)
_A_RECT = _A / (1.0 + _N) * (1.0 + _N**2 / 4.0 + _N**4 / 64.0)  # rectifying radius
_ALPHA = (_N / 2 - 2 * _N**2 / 3 + 5 * _N**3 / 16, 13 * _N**2 / 48 - 3 * _N**3 / 5, 61 * _N**3 / 240)
_BETA = (_N / 2 - 2 * _N**2 / 3 + 37 * _N**3 / 96, _N**2 / 48 + _N**3 / 15, 17 * _N**3 / 480)
_DELTA = (2 * _N - 2 * _N**2 / 3 - 2 * _N**3, 7 * _N**2 / 3 - 8 * _N**3 / 5, 56 * _N**3 / 15)
_E_FACTOR = 2.0 * math.sqrt(_N) / (1.0 + _N)  # the eccentricity e, written via n

# Latitude bands, 8 degrees each from 80 S; X (the last) covers 72-84 N.
_BANDS = "CDEFGHJKLMNPQRSTUVWX"
# 100 km square column letters by zone set (zone - 1) % 3, and row letters.
_COLUMN_SETS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")
_ROW_LETTERS = "ABCDEFGHJKLMNPQRSTUV"
_MGRS_RE = re.compile(r"^(\d{1,2})([C-HJ-NP-X])([A-HJ-NP-Z])([A-HJ-NP-V])(\d*)$")


# --- UTM ----------------------------------------------------------------------


def utm_zone(lat: float, lon: float) -> int:
    """The UTM zone number for a point, with the Norway and Svalbard exceptions."""
    lon = ((lon + 180.0) % 360.0) - 180.0
    zone = int((lon + 180.0) // 6.0) + 1
    if 56.0 <= lat < 64.0 and 3.0 <= lon < 12.0:
        return 32
    if 72.0 <= lat <= 84.0 and 0.0 <= lon < 42.0:
        return 31 if lon < 9.0 else 33 if lon < 21.0 else 35 if lon < 33.0 else 37
    return min(zone, 60)


def _central_meridian(zone: int) -> float:
    return zone * 6.0 - 183.0


def latlon_to_utm(lat: float, lon: float, zone: int | None = None) -> tuple[int, float, float]:
    """(zone, easting m, northing m) of a point; northing includes the
    10 000 km false northing south of the equator. zone forces a zone
    (used when reading an MGRS reference back)."""
    zone = utm_zone(lat, lon) if zone is None else zone
    phi = math.radians(lat)
    dlam = math.radians(((lon - _central_meridian(zone) + 180.0) % 360.0) - 180.0)
    # Conformal latitude, then the transverse Mercator plane.
    t = math.sinh(math.atanh(math.sin(phi)) - _E_FACTOR * math.atanh(_E_FACTOR * math.sin(phi)))
    xi_p = math.atan2(t, math.cos(dlam))
    eta_p = math.atanh(math.sin(dlam) / math.sqrt(1.0 + t * t))
    xi, eta = xi_p, eta_p
    for j, alpha in enumerate(_ALPHA, start=1):
        xi += alpha * math.sin(2 * j * xi_p) * math.cosh(2 * j * eta_p)
        eta += alpha * math.cos(2 * j * xi_p) * math.sinh(2 * j * eta_p)
    easting = _E0 + _K0 * _A_RECT * eta
    northing = _K0 * _A_RECT * xi + (_N0_SOUTH if lat < 0 else 0.0)
    return zone, easting, northing


def utm_to_latlon(zone: int, easting: float, northing: float, south: bool) -> tuple[float, float]:
    """(lat, lon) of a UTM position; south says the northing carries the
    southern false northing."""
    xi = (northing - (_N0_SOUTH if south else 0.0)) / (_K0 * _A_RECT)
    eta = (easting - _E0) / (_K0 * _A_RECT)
    xi_p, eta_p = xi, eta
    for j, beta in enumerate(_BETA, start=1):
        xi_p -= beta * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta_p -= beta * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    chi = math.asin(math.sin(xi_p) / math.cosh(eta_p))
    phi = chi + sum(delta * math.sin(2 * j * chi) for j, delta in enumerate(_DELTA, start=1))
    lon = _central_meridian(zone) + math.degrees(math.atan2(math.sinh(eta_p), math.cos(xi_p)))
    return math.degrees(phi), ((lon + 180.0) % 360.0) - 180.0


# --- MGRS ---------------------------------------------------------------------


def _band(lat: float) -> str:
    return _BANDS[min(int((lat + 80.0) // 8.0), len(_BANDS) - 1)]


def latlon_to_mgrs(lat: float, lon: float, digits: int = 5) -> str | None:
    """The MGRS reference, e.g. "43P GQ 12345 67890" (digits per axis, 1-5;
    the figures are truncated, as MGRS does). None outside 80 S..84 N."""
    if not (-80.0 <= lat <= 84.0):
        return None
    zone, easting, northing = latlon_to_utm(lat, lon)
    column = _COLUMN_SETS[(zone - 1) % 3][int(easting // 100000.0) - 1]
    row_offset = 5 if zone % 2 == 0 else 0
    row = _ROW_LETTERS[(int(northing // 100000.0) + row_offset) % 20]
    scale = 10 ** (5 - digits)
    e = int(easting % 100000.0) // scale
    n = int(northing % 100000.0) // scale
    return f"{zone}{_band(lat)} {column}{row} {e:0{digits}d} {n:0{digits}d}"


def mgrs_to_latlon(text: str, centre: bool = False) -> tuple[float, float]:
    """(lat, lon) of the south-west corner of an MGRS square (the MGRS
    convention), or its centre with centre=True: half a square in from the
    corner, so the point formats back to the same reference even after
    rounding (the Position page stores typed references this way). Spaces
    are optional and 0-5 digits per axis are accepted ("43PGQ1267" is a
    1 km square). Raises ValueError with the reason for text it can't read."""
    match = _MGRS_RE.match(re.sub(r"\s+", "", text.upper()))
    if match is None:
        raise ValueError("Not an MGRS reference (e.g. 43P GQ 12345 67890).")
    zone, band, column_letter, row_letter, figures = (
        int(match[1]), match[2], match[3], match[4], match[5],
    )
    if not 1 <= zone <= 60:
        raise ValueError("The zone must be 1-60.")
    if len(figures) % 2 or len(figures) > 10:
        raise ValueError("Give the same number of easting and northing digits (up to 5 each).")
    columns = _COLUMN_SETS[(zone - 1) % 3]
    if column_letter not in columns:
        raise ValueError(f"Column letter {column_letter} isn't used in zone {zone}.")
    half = len(figures) // 2
    scale = 10 ** (5 - half)
    e = int(figures[:half]) * scale if half else 0
    n = int(figures[half:]) * scale if half else 0
    if centre:
        e += scale / 2.0
        n += scale / 2.0
    easting = (columns.index(column_letter) + 1) * 100000.0 + e
    row_offset = 5 if zone % 2 == 0 else 0
    northing_in_cycle = ((_ROW_LETTERS.index(row_letter) - row_offset) % 20) * 100000.0 + n
    # The row letters repeat every 2000 km: pick the repetition whose
    # latitude falls in the reference's band.
    south = band < "N"
    band_south = -80.0 + 8.0 * _BANDS.index(band)
    band_north = 84.0 if band == "X" else band_south + 8.0
    for cycle in range(10):
        lat, lon = utm_to_latlon(zone, easting, northing_in_cycle + cycle * 2000000.0, south)
        if band_south - 0.5 <= lat < band_north + 0.5:
            return lat, lon
    raise ValueError(f"Square {column_letter}{row_letter} isn't in band {band}.")


# --- degrees, minutes, seconds -----------------------------------------------


def format_dms(value: float, is_lat: bool) -> str:
    """12.972611 -> 12°58'21.4"N (tenths of a second, hemisphere letter)."""
    hemisphere = ("N" if value >= 0 else "S") if is_lat else ("E" if value >= 0 else "W")
    tenths = round(abs(value) * 36000.0)  # tenths of a second, rounded once
    degrees, rest = divmod(tenths, 36000)
    minutes, tenth_seconds = divmod(rest, 600)
    return f"{degrees}°{minutes:02d}'{tenth_seconds / 10:04.1f}\"{hemisphere}"


def parse_dms(text: str, is_lat: bool) -> float:
    """Decimal degrees from degrees[-minutes[-seconds]] text with any
    separators: 12°58'21.4"N, 12 58 21.4 N, 12:58:21.4S, -12.5, 77E.
    A leading minus or S/W makes it negative. Raises ValueError with the
    reason for text it can't read or a value out of range."""
    cleaned = text.strip().upper()
    letters = re.findall(r"[A-Z]", cleaned)
    allowed = "NS" if is_lat else "EW"
    if len(letters) > 1 or (letters and letters[0] not in allowed):
        raise ValueError(f"Use {allowed[0]} or {allowed[1]} for the hemisphere.")
    numbers = re.findall(r"\d+(?:\.\d+)?", cleaned)
    if not 1 <= len(numbers) <= 3:
        raise ValueError("Type degrees, minutes and seconds, e.g. 12°58'21.4\"N.")
    degrees, minutes, seconds = (float(x) for x in numbers + ["0"] * (3 - len(numbers)))
    if minutes >= 60 or seconds >= 60 or (len(numbers) > 1 and degrees != int(degrees)):
        raise ValueError("Minutes and seconds must be below 60.")
    value = degrees + minutes / 60.0 + seconds / 3600.0
    if cleaned.startswith("-") or (letters and letters[0] in "SW"):
        value = -value
    limit = 90.0 if is_lat else 180.0
    if not -limit <= value <= limit:
        raise ValueError(f"Must be between -{limit:g} and {limit:g}.")
    return value
