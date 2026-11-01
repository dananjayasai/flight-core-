"""One-time offline tool: downloads real high-resolution Web Mercator XYZ
map tiles covering a chosen area/zoom range, for FlightCore's world map
(fgcore/gui/widgets/map_view.py, session 13) to render from.

Not run automatically, and NOT part of the running app's own network
usage - same "one script needs internet, the app itself never does" split
as scripts/fetch_india_map.py (which stays as-is, for a quick single-image
overview - this is the new high-precision path). Uses the same Esri World
Imagery service that script uses, just its standard tiled endpoint instead
of the export/single-image one: real satellite/aerial imagery down to
airport/street-level detail at high zoom (Esri publishes zoom 0-23).

--layer labels (session 31) fetches a second, independent tile set from
Esri's Reference/World_Boundaries_and_Places service instead - mostly-
transparent PNGs of place names and political borders, addressed by the
exact same z/x/y grid as the imagery so map_view.py can draw one directly
on top of the other. Saved to a separate directory (label_tile_cache/)
so it never collides with or overwrites imagery tiles. map_view.py only
ever draws a label tile on top of an imagery tile that's ALSO cached for
that exact zoom level (an overlay is meaningless without imagery under
it) - fetch labels for the same region and zoom range you fetched
imagery for, or label tiles you download for a zoom level with no
matching imagery will silently never render.

"The whole world at maximum precision" is not practically downloadable -
tile count roughly quadruples per zoom level (2**zoom tiles per side), so
this script prints an exact tile-count/storage estimate and asks for
confirmation before fetching anything. Fetch what you actually need: your
operating region at high zoom, wider areas at a coarser zoom - the same
practical reality every tile-based map tool shares.

Downloads are resumable - already-present tile files are skipped, so an
interrupted run can just be re-run to pick up where it left off.

Usage:
    python scripts/fetch_map_tiles.py --region india --min-zoom 4 --max-zoom 11
    python scripts/fetch_map_tiles.py --min-lat 18.8 --max-lat 19.3 --min-lon 72.7 --max-lon 73.1 --min-zoom 4 --max-zoom 16
    python scripts/fetch_map_tiles.py --region india --min-zoom 4 --max-zoom 11 --layer labels
    python scripts/fetch_map_tiles.py --region karnataka --min-zoom 4 --max-zoom 14  # sharper detail for one state
"""

import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Deliberately importing fgcore's own tile-index math rather than
# duplicating it here (unlike fetch_india_map.py, which is fully
# self-contained) - Web Mercator tile-index math is easy to get subtly
# wrong, and this script's tile numbering has to match
# fgcore/gui/widgets/map_view.py's rendering exactly or tiles would be
# saved under the wrong z/x/y and never actually get found/drawn.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fgcore.mapping.web_mercator import lonlat_to_tile  # noqa: E402

_DATA_DIR = Path(__file__).resolve().parent.parent / "fgcore" / "data"

# Layer definitions: url (same {z}/{y}/{x} XYZ addressing for both), the
# on-disk directory, file extension, and a typical-file-size range used
# only for the printed pre-download estimate (imagery tiles are photos;
# label tiles are mostly-transparent text/line PNGs, an order of
# magnitude lighter - sampled live against the real service, not guessed).
LAYERS = {
    "imagery": {
        "url": "https://server.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "out_dir": _DATA_DIR / "tile_cache",
        "ext": "jpg",
        "typical_kb": (15, 80),
    },
    "labels": {
        "url": "https://server.arcgisonline.com/arcgis/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
        "out_dir": _DATA_DIR / "label_tile_cache",
        "ext": "png",
        "typical_kb": (1, 15),
    },
    # "Standard" basemap layer (map_view.py's MapView.set_map_layer) -
    # Esri's road map, same {z}/{y}/{x} grid, already carries its own
    # place-name labels baked in (unlike "imagery" above, which needs the
    # separate "labels" overlay fetched on top of it).
    "standard": {
        "url": "https://server.arcgisonline.com/arcgis/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        "out_dir": _DATA_DIR / "tile_cache_standard",
        "ext": "jpg",
        "typical_kb": (5, 40),
    },
    # "Terrain" basemap layer - Esri's shaded-relief base, unlabeled like
    # "imagery", same grid.
    "terrain": {
        "url": "https://server.arcgisonline.com/arcgis/rest/services/World_Terrain_Base/MapServer/tile/{z}/{y}/{x}",
        "out_dir": _DATA_DIR / "tile_cache_terrain",
        "ext": "jpg",
        "typical_kb": (5, 40),
    },
}

# "india" matches fgcore/gui/widgets/map_view.py's INDIA_BOUNDS.
# "karnataka" is a sharper-detail sub-region within it (same bounds the
# scenario save/load design spec's own example scenario uses) - meant to
# be fetched at a HIGHER --max-zoom than the rest of India gets, for
# closer-in clarity there specifically, not a replacement for the India
# fetch.
#
# Session 97: dropped the former "world" named region (genuinely the
# whole globe) - this app is India-only now, and the explicit --min-lat/
# --max-lat/--min-lon/--max-lon flags below still cover any one-off
# region someone might actually need outside these two shortcuts.
NAMED_REGIONS = {
    "india": {"min_lat": 6.0, "max_lat": 37.5, "min_lon": 67.5, "max_lon": 98.0},
    "karnataka": {"min_lat": 11.5, "max_lat": 18.5, "min_lon": 74.0, "max_lon": 78.6},
}


def _parse_args() -> tuple[argparse.Namespace, dict]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--region", choices=sorted(NAMED_REGIONS), help="Named region shortcut instead of explicit bounds")
    parser.add_argument("--min-lat", type=float)
    parser.add_argument("--max-lat", type=float)
    parser.add_argument("--min-lon", type=float)
    parser.add_argument("--max-lon", type=float)
    parser.add_argument("--min-zoom", type=int, default=4, help="Coarsest zoom to fetch (default 4)")
    parser.add_argument(
        "--max-zoom", type=int, default=11,
        help="Finest zoom to fetch (default 11 - already thousands of tiles for a country-sized area; "
        "raise for closer detail, at real storage/time cost - see the printed estimate before confirming)",
    )
    parser.add_argument("--yes", action="store_true", help="Skip the tile-count confirmation prompt")
    parser.add_argument(
        "--layer", choices=sorted(LAYERS), default="imagery",
        help="'imagery' (default) fetches Esri World Imagery satellite tiles into tile_cache/; "
        "'labels' fetches the matching place-names/borders overlay into label_tile_cache/; "
        "'standard' fetches Esri's road map into tile_cache_standard/; "
        "'terrain' fetches Esri's shaded-relief base into tile_cache_terrain/",
    )
    args = parser.parse_args()

    if args.region:
        bounds = NAMED_REGIONS[args.region]
    elif None not in (args.min_lat, args.max_lat, args.min_lon, args.max_lon):
        bounds = {"min_lat": args.min_lat, "max_lat": args.max_lat, "min_lon": args.min_lon, "max_lon": args.max_lon}
    else:
        parser.error("Specify --region, or all four of --min-lat/--max-lat/--min-lon/--max-lon")
    return args, bounds


def _tiles_needed(bounds: dict, zoom: int) -> list[tuple[int, int]]:
    x0, y0 = lonlat_to_tile(bounds["min_lon"], bounds["max_lat"], zoom)  # top-left corner
    x1, y1 = lonlat_to_tile(bounds["max_lon"], bounds["min_lat"], zoom)  # bottom-right corner
    x_lo, x_hi = sorted((x0, x1))
    y_lo, y_hi = sorted((y0, y1))
    return [(x, y) for x in range(x_lo, x_hi + 1) for y in range(y_lo, y_hi + 1)]


def main() -> int:
    args, bounds = _parse_args()
    if args.min_zoom > args.max_zoom:
        print("--min-zoom must be <= --max-zoom")
        return 1

    layer = LAYERS[args.layer]
    url_template = layer["url"]
    out_dir = layer["out_dir"]
    ext = layer["ext"]
    kb_low, kb_high = layer["typical_kb"]

    plan: dict[int, list[tuple[int, int]]] = {}
    total = 0
    for zoom in range(args.min_zoom, args.max_zoom + 1):
        tiles = _tiles_needed(bounds, zoom)
        plan[zoom] = tiles
        total += len(tiles)

    print(f"Layer: {args.layer} -> {out_dir}")
    print(f"Bounds: {bounds}")
    print(f"Zoom {args.min_zoom}-{args.max_zoom}: {total} tiles total "
          f"(roughly {total * kb_low / 1024:.0f}-{total * kb_high / 1024:.0f} MB)")
    if not args.yes:
        answer = input("Continue? [y/N] ").strip().lower()
        if answer != "y":
            print("Cancelled.")
            return 1

    downloaded = 0
    skipped = 0
    failed = 0
    for zoom in sorted(plan):
        for tile_x, tile_y in plan[zoom]:
            out_path = out_dir / str(zoom) / str(tile_x) / f"{tile_y}.{ext}"
            if out_path.exists():
                skipped += 1
                continue
            url = url_template.format(z=zoom, x=tile_x, y=tile_y)
            try:
                with urllib.request.urlopen(url, timeout=30) as response:
                    data = response.read()
            except urllib.error.URLError as exc:
                print(f"  FAILED z{zoom}/{tile_x}/{tile_y}: {exc}")
                failed += 1
                continue
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(data)
            downloaded += 1
            if downloaded % 50 == 0:
                print(f"  ...{downloaded} downloaded, {skipped} already cached, {failed} failed")

    print(f"Done: {downloaded} downloaded, {skipped} already cached (skipped), {failed} failed.")
    if failed:
        print("Re-run the same command to retry failed tiles - already-downloaded ones are skipped.")
    print(f"Tiles saved under: {out_dir}")
    print("Restart FlightCore (or Load Map.../Clear Map to toggle) to see the new tiles.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
