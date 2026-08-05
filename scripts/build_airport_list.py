"""One-time offline tool: parse FlightGear's apt.dat(.gz) airport database
and extract a compact list of major airports for use as preloaded map
markers when testing without real FlightGear scenery.

Not run automatically - FlightGear's install location is machine-specific
and the full database is huge (tens of thousands of airports, ~25MB
gzipped, X-Plane 1000 apt.dat format). Run this once (or again after
changing FlightGear versions) to regenerate fgcore/data/major_airports.csv,
which IS bundled with the app and is what fgcore/mapping/airports.py
actually loads at runtime.

"Major" = land airport, not marked [X] closed, with at least one hard
-surface (asphalt/concrete) runway >= MIN_RUNWAY_M long. That keeps the
list to a size a QPainter-based map can render without slowing down,
while still covering every airport large enough for airline traffic.

An optional ICAO-prefix filter (--icao-prefix) scopes the output to one
country/region's airspace - e.g. India's four ICAO regions are VA
(Mumbai/west), VE (Kolkata/east), VI (Delhi/north), VO (Chennai/south),
so --icao-prefix VA,VE,VI,VO yields an India-only list. No geocoding or
country database needed - ICAO's regional prefixes already encode this.

Usage:
    python scripts/build_airport_list.py "C:\\path\\to\\Airports\\apt.dat.gz"
    python scripts/build_airport_list.py "C:\\...\\apt.dat.gz" --icao-prefix VA,VE,VI,VO
"""

import csv
import gzip
import math
import sys
from pathlib import Path

MIN_RUNWAY_M = 1500.0
HARD_SURFACES = {1, 2}  # X-Plane surface codes: 1=asphalt, 2=concrete

OUT_PATH = Path(__file__).resolve().parent.parent / "fgcore" / "data" / "major_airports.csv"


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def parse_airports(
    apt_dat_path: Path, icao_prefixes: tuple[str, ...] = ()
) -> list[tuple[str, str, float, float]]:
    opener = gzip.open if apt_dat_path.suffix == ".gz" else open
    airports: list[tuple[str, str, float, float]] = []

    icao: str | None = None
    name = ""
    closed = False
    best_len = 0.0
    best_latlon: tuple[float, float] | None = None

    def flush_current() -> None:
        if icao and best_latlon is not None and best_len >= MIN_RUNWAY_M and not closed:
            if not icao_prefixes or icao.startswith(icao_prefixes):
                airports.append((icao, name, best_latlon[0], best_latlon[1]))

    with opener(apt_dat_path, "rt", encoding="latin-1", errors="replace") as f:
        for line in f:
            tokens = line.split()
            if not tokens:
                continue
            code = tokens[0]

            if code == "1":
                # New airport header: 1 <elev_ft> <has_twr> <deprecated> <ICAO> <name...>
                flush_current()
                icao = tokens[4] if len(tokens) > 4 else None
                name = " ".join(tokens[5:]) if len(tokens) > 5 else (icao or "")
                closed = "[x]" in name.lower()
                best_len = 0.0
                best_latlon = None
            elif code == "100" and icao is not None and len(tokens) >= 20:
                # Land runway: ... surface(2) ... lat1(9) lon1(10) ... lat2(18) lon2(19)
                surface = int(float(tokens[2]))
                lat1, lon1 = float(tokens[9]), float(tokens[10])
                lat2, lon2 = float(tokens[18]), float(tokens[19])
                length = _haversine_m(lat1, lon1, lat2, lon2)
                if surface in HARD_SURFACES and length > best_len:
                    best_len = length
                    best_latlon = ((lat1 + lat2) / 2, (lon1 + lon2) / 2)
            elif code == "99":
                break

        flush_current()

    return airports


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python scripts/build_airport_list.py <path-to-apt.dat.gz> [--icao-prefix VA,VE,VI,VO]")
        return 1

    apt_dat_path = Path(sys.argv[1])
    if not apt_dat_path.exists():
        print(f"not found: {apt_dat_path}")
        return 1

    icao_prefixes: tuple[str, ...] = ()
    if len(sys.argv) > 2:
        if sys.argv[2] != "--icao-prefix" or len(sys.argv) != 4:
            print("usage: python scripts/build_airport_list.py <path-to-apt.dat.gz> [--icao-prefix VA,VE,VI,VO]")
            return 1
        icao_prefixes = tuple(p.strip().upper() for p in sys.argv[3].split(",") if p.strip())

    airports = parse_airports(apt_dat_path, icao_prefixes)
    airports.sort(key=lambda a: a[0])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["icao", "name", "lat", "lon"])
        writer.writerows(airports)

    print(f"Wrote {len(airports)} major airports to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
