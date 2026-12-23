"""Check: MGRS/UTM and degrees-minutes-seconds text (fgcore/mapping/mgrs.py,
docs/superpowers/specs/2026-12-23-routes-and-positions-design.md section
8.1). Run: python tests/check_mgrs.py  ->  MGRS_OK"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.mapping.geo import haversine_distance_km  # noqa: E402
from fgcore.mapping.mgrs import (  # noqa: E402
    format_dms,
    latlon_to_mgrs,
    latlon_to_utm,
    mgrs_to_latlon,
    parse_dms,
    utm_zone,
)


def close(a, b, tol, what):
    assert abs(a - b) <= tol, f"{what}: {a} != {b}"


def expect_error(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise AssertionError(f"{func.__name__}{args} should have failed")


# Published UTM values: (0 N, 0 E) is 31N 166021.443 m E, 0 m N; a central
# meridian point has easting exactly 500 000 m and, at 45 N, the
# well-known northing 4 982 950.4 m (0.9996 x meridian arc 4 984 944.4 m).
zone, e, n = latlon_to_utm(0.0, 0.0)
assert zone == 31
close(e, 166021.443, 0.01, "easting at 0,0")
close(n, 0.0, 0.01, "northing at 0,0")
zone, e, n = latlon_to_utm(45.0, 9.0)
assert zone == 32
close(e, 500000.0, 1e-6, "central meridian easting")
close(n, 4982950.4, 0.5, "northing at 45 N on the central meridian")

# MGRS lettering (zone set 1: columns A-H, rows from A; even zones start
# their rows at F).
assert latlon_to_mgrs(0.0, 0.0) == "31N AA 66021 00000"
assert latlon_to_mgrs(0.0, 3.0) == "31N EA 00000 00000"
assert latlon_to_mgrs(-0.00001, 3.0).startswith("31M EV 00000 99998")
assert latlon_to_mgrs(0.0, 9.0) == "32N NF 00000 00000"
assert latlon_to_mgrs(0.0, 0.0, digits=3) == "31N AA 660 000"
assert latlon_to_mgrs(85.0, 0.0) is None and latlon_to_mgrs(-81.0, 0.0) is None

# Zone exceptions: south-west Norway is 32V; Svalbard uses 31/33/35/37.
assert utm_zone(60.0, 5.0) == 32 and latlon_to_mgrs(60.0, 5.0).startswith("32V")
assert utm_zone(78.0, 10.0) == 33 and utm_zone(78.0, 20.0) == 33 and utm_zone(78.0, 22.0) == 35
assert utm_zone(78.0, 5.0) == 31 and utm_zone(70.0, 10.0) == 32

# Round trips: the square's south-west corner is within 1.5 m of the point
# (1 m truncation in each axis), across zones, bands and hemispheres.
for lat in (-79.5, -45.3, -12.97, -0.2, 0.3, 12.97, 33.3, 51.5, 60.0, 71.9, 78.2, 83.9):
    for lon in (-179.4, -122.4, -77.03, -3.1, 0.1, 5.0, 10.0, 77.59, 139.7, 179.6):
        text = latlon_to_mgrs(lat, lon)
        back = mgrs_to_latlon(text)
        assert haversine_distance_km(lat, lon, *back) * 1000.0 < 1.5, (lat, lon, text, back)

# Short references and loose spacing.
lat, lon = mgrs_to_latlon("31naa6602100000")
close(haversine_distance_km(lat, lon, 0.0, 0.0) * 1000.0, 0.0, 1.5, "no spaces, lower case")
# centre=True is half a square in, and reads back as the same reference.
lat_c, lon_c = mgrs_to_latlon("31N AA 660 000", centre=True)
assert latlon_to_mgrs(lat_c, lon_c, digits=3) == "31N AA 660 000"
close(latlon_to_utm(lat_c, lon_c)[1], 166050.0, 0.01, "centre easting of a 100 m square")
for ref in ("43P GQ 92771 49758", "31M EV 00000 99998"):
    a, b = mgrs_to_latlon(ref, centre=True)
    assert latlon_to_mgrs(round(a, 6), round(b, 6)) == ref, ref
lat3, lon3 = mgrs_to_latlon("31N AA 660 000")
close(haversine_distance_km(lat3, lon3, 0.0, 0.0) * 1000.0, 21.4, 2.0, "3-digit reference = SW corner")
for bad in ("", "hello", "31N AA 1234 567", "61N AA 1 1", "31N IA 1 1", "31N SA 1 1"):
    expect_error(mgrs_to_latlon, bad)

# Degrees, minutes, seconds.
assert format_dms(12.9726111, True) == "12°58'21.4\"N"
assert format_dms(-77.5944444, False) == "77°35'40.0\"W"
assert format_dms(-0.5, True) == "0°30'00.0\"S"
close(parse_dms("12°58'21.4\"N", True), 12.9726111, 1e-6, "dms")
close(parse_dms("12 58 21.4 S", True), -12.9726111, 1e-6, "dms south")
close(parse_dms("-12.5", True), -12.5, 1e-12, "decimal")
close(parse_dms("77:35:40E", False), 77.5944444, 1e-6, "colons")
close(parse_dms(format_dms(51.4778, True), True), 51.4778, 0.5 / 36000.0 + 1e-9, "format/parse round trip")
for text, is_lat in (("", True), ("12 61 0 N", True), ("95 N", True), ("12 E", True), ("200 E", False), ("1 2 3 4", True)):
    expect_error(parse_dms, text, is_lat)

print("MGRS_OK")
