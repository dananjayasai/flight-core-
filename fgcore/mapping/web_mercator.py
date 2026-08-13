"""Web Mercator projection + XYZ tile-index math - the same projection
every standard map tile provider (Esri, Google, Bing, OSM) publishes
imagery in, which is why fgcore/gui/widgets/map_view.py switched to it
(session 13) when real high-resolution world imagery was asked for: the
previous plate-carrée (equirectangular) projection would visibly warp
that imagery, since tiles aren't captured in that projection.

Pure functions, no Qt - shared by map_view.py (rendering) and
scripts/fetch_map_tiles.py (downloading), so the tile-index math only
exists in one place. Out of DO-178C certification scope (map rendering is
explicitly excluded per certification/PSAC.md sec 1.2, same as the rest of
map_view.py) - not because it's untested, just not requirements-tracked.
"""

import math

# Every major XYZ tile provider uses 256x256 tiles - the "world" at a given
# zoom level is TILE_SIZE_PX * 2**zoom pixels square.
TILE_SIZE_PX = 256

# Ground resolution at zoom 0, meters/pixel at the equator - Earth's
# circumference (40075016.7 m) / 256 px. Standard constant used by every
# Web Mercator implementation for scale-bar/resolution calculations.
_EQUATOR_METERS_PER_PX_AT_ZOOM_0 = 156543.03392

# Web Mercator's y-projection (ln(tan+sec)) is undefined at the poles -
# clamped to this latitude (the actual Web Mercator standard's own limit,
# where the projected square becomes exactly square) rather than letting
# math.log blow up near +-90.
_MAX_MERCATOR_LAT_DEG = 85.05112878


def lonlat_to_world_px(lon_deg: float, lat_deg: float, zoom: float) -> tuple[float, float]:
    """Projects a lon/lat point to pixel coordinates in the "world image"
    at the given zoom level (top-left = (0, 0), size = TILE_SIZE_PX *
    2**zoom square) - the standard Web Mercator forward projection."""
    lat_deg = max(-_MAX_MERCATOR_LAT_DEG, min(_MAX_MERCATOR_LAT_DEG, lat_deg))
    world_size = TILE_SIZE_PX * (2.0**zoom)
    x = (lon_deg + 180.0) / 360.0 * world_size
    lat_rad = math.radians(lat_deg)
    y = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * world_size
    return x, y


def world_px_to_lonlat(x_px: float, y_px: float, zoom: float) -> tuple[float, float]:
    """Inverse of lonlat_to_world_px."""
    world_size = TILE_SIZE_PX * (2.0**zoom)
    lon_deg = x_px / world_size * 360.0 - 180.0
    n = math.pi - 2.0 * math.pi * y_px / world_size
    lat_deg = math.degrees(math.atan(math.sinh(n)))
    return lon_deg, lat_deg


def lonlat_to_tile(lon_deg: float, lat_deg: float, zoom: int) -> tuple[int, int]:
    """Which integer tile (x, y) a point falls in at an integer zoom
    level - used both to render the right tiles and to know which tiles
    to download for a given area."""
    x_px, y_px = lonlat_to_world_px(lon_deg, lat_deg, zoom)
    max_index = 2**zoom - 1
    tile_x = max(0, min(max_index, int(x_px // TILE_SIZE_PX)))
    tile_y = max(0, min(max_index, int(y_px // TILE_SIZE_PX)))
    return tile_x, tile_y


def tile_bounds(tile_x: int, tile_y: int, zoom: int) -> tuple[float, float, float, float]:
    """A tile's own geographic corners: (min_lon, min_lat, max_lon,
    max_lat) - used to place its image at the right spot on screen."""
    min_lon, max_lat = world_px_to_lonlat(tile_x * TILE_SIZE_PX, tile_y * TILE_SIZE_PX, zoom)
    max_lon, min_lat = world_px_to_lonlat((tile_x + 1) * TILE_SIZE_PX, (tile_y + 1) * TILE_SIZE_PX, zoom)
    return min_lon, min_lat, max_lon, max_lat


def meters_per_pixel(lat_deg: float, zoom: float) -> float:
    """Local ground resolution at a given latitude/zoom - Web Mercator's
    scale varies with latitude (unlike the plate-carrée projection this
    replaced, which was constant everywhere), so the map's scale bar needs
    this rather than a single fixed conversion factor."""
    lat_deg = max(-_MAX_MERCATOR_LAT_DEG, min(_MAX_MERCATOR_LAT_DEG, lat_deg))
    return _EQUATOR_METERS_PER_PX_AT_ZOOM_0 * math.cos(math.radians(lat_deg)) / (2.0**zoom)
