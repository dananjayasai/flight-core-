"""Reads a GeoTIFF's embedded georeferencing (if present), with no new
dependency: rasterio/GDAL can't be a main-app runtime dependency (see
fgcore/los/elevation_grid.py's own docstring - no Windows wheel for this
project's Python version), so this hand-parses just the handful of TIFF
tags GeoTIFF actually needs - the same "binary container header is a
small, stable, documented format" reasoning model_manager.py's own
_validate_glb already uses for glTF.

Deliberately narrow: only resolves a GeoTIFF already in a GEOGRAPHIC
(plain lat/lon degree) coordinate system. A projected CRS (UTM, etc.)
would need real reprojection (pyproj/GDAL) to turn into lat/lon bounds,
which this module doesn't attempt. Returns None for anything it can't
confidently resolve - no georeferencing tags at all, a projected/
geocentric CRS, BigTIFF, or a malformed/unsupported file - rather than
guessing. The caller falls back to the existing manual bounds-entry
dialog in that case, exactly as it already does for a plain BMP/PNG/JPG
with no georeferencing capability at all.
"""

import struct

_TAG_IMAGE_WIDTH = 256
_TAG_IMAGE_LENGTH = 257
_TAG_MODEL_PIXEL_SCALE = 33550
_TAG_MODEL_TIEPOINT = 33922
_TAG_MODEL_TRANSFORMATION = 34264
_TAG_GEO_KEY_DIRECTORY = 34735

_GEO_KEY_MODEL_TYPE = 1024
_MODEL_TYPE_GEOGRAPHIC = 2

# TIFF field type -> byte size of one value. Only the types this module
# actually needs to read (SHORT/LONG for ImageWidth/Length and the geo
# key directory, DOUBLE for the model tiepoint/scale/transformation
# tags) are read; others are skipped.
_FIELD_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


def read_geographic_bounds(path: str) -> dict | None:
    """Returns {"min_lat", "max_lat", "min_lon", "max_lon"} if path is a
    GeoTIFF with embedded georeferencing in a plain geographic (lat/lon
    degree) coordinate system, else None - never raises."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    try:
        return _parse(data)
    except (struct.error, IndexError, ValueError):
        return None


def _parse(data: bytes) -> dict | None:
    if len(data) < 8:
        return None
    byte_order = data[0:2]
    if byte_order == b"II":
        endian = "<"
    elif byte_order == b"MM":
        endian = ">"
    else:
        return None  # not a TIFF
    magic = struct.unpack_from(endian + "H", data, 2)[0]
    if magic != 42:
        return None  # BigTIFF (43) or not a TIFF - unsupported

    ifd_offset = struct.unpack_from(endian + "I", data, 4)[0]
    tags = _read_ifd(data, ifd_offset, endian)

    width_vals = tags.get(_TAG_IMAGE_WIDTH)
    height_vals = tags.get(_TAG_IMAGE_LENGTH)
    geo_keys = tags.get(_TAG_GEO_KEY_DIRECTORY)
    if not width_vals or not height_vals or not geo_keys:
        return None
    width, height = width_vals[0], height_vals[0]

    model_type = _geo_key_value(geo_keys, _GEO_KEY_MODEL_TYPE)
    if model_type != _MODEL_TYPE_GEOGRAPHIC:
        return None  # projected/geocentric/unknown - needs real reprojection, not attempted here

    transform = tags.get(_TAG_MODEL_TRANSFORMATION)
    if transform is not None and len(transform) >= 8:
        # Row-major 4x4 ModelTransformationTag: model_x = a*col + b*row + c,
        # model_y = d*col + e*row + f, where [a,b,_,c] is transform[0:4] and
        # [d,e,_,f] is transform[4:8]. At (col=0, row=0): model = (c, f).
        origin_lon, origin_lat = transform[3], transform[7]
        pixel_w, pixel_h = transform[0], transform[5]
    else:
        pixel_scale = tags.get(_TAG_MODEL_PIXEL_SCALE)
        tiepoint = tags.get(_TAG_MODEL_TIEPOINT)
        if not pixel_scale or not tiepoint or len(pixel_scale) < 2 or len(tiepoint) < 6:
            return None
        # ModelTiepointTag: (I, J, K, X, Y, Z) - raster pixel (I, J) maps to
        # model-space point (X, Y). Only the first tiepoint is used (a
        # GeoTIFF this module can handle has exactly one - a multi-tiepoint
        # file would use ModelTransformationTag instead, handled above).
        i, j, _k, x, y, _z = tiepoint[0:6]
        scale_x, scale_y = pixel_scale[0], pixel_scale[1]
        # Per the GeoTIFF spec: moving right one pixel adds scale_x to X;
        # moving down one row SUBTRACTS scale_y from Y. Pixel (0, 0)'s own
        # model-space coordinate follows by walking back from the tiepoint.
        origin_lon = x - i * scale_x
        origin_lat = y + j * scale_y
        pixel_w = scale_x
        pixel_h = -scale_y

    min_lon = origin_lon
    max_lon = origin_lon + pixel_w * width
    max_lat = origin_lat
    min_lat = origin_lat + pixel_h * height
    if min_lon >= max_lon or min_lat >= max_lat:
        return None

    return {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon}


def _read_ifd(data: bytes, offset: int, endian: str) -> dict[int, list]:
    count = struct.unpack_from(endian + "H", data, offset)[0]
    entry_offset = offset + 2
    tags: dict[int, list] = {}
    for _ in range(count):
        tag_id, field_type, value_count = struct.unpack_from(endian + "HHI", data, entry_offset)
        value_offset_field = entry_offset + 8
        size = _FIELD_SIZES.get(field_type)
        entry_offset += 12
        if size is None:
            continue
        total_size = size * value_count
        values_at = value_offset_field if total_size <= 4 else struct.unpack_from(endian + "I", data, value_offset_field)[0]
        values = _read_values(data, values_at, field_type, value_count, endian)
        if values is not None:
            tags[tag_id] = values
    return tags


def _read_values(data: bytes, offset: int, field_type: int, count: int, endian: str) -> list | None:
    if field_type == 3:  # SHORT
        return list(struct.unpack_from(f"{endian}{count}H", data, offset))
    if field_type == 4:  # LONG
        return list(struct.unpack_from(f"{endian}{count}I", data, offset))
    if field_type == 11:  # FLOAT
        return list(struct.unpack_from(f"{endian}{count}f", data, offset))
    if field_type == 12:  # DOUBLE
        return list(struct.unpack_from(f"{endian}{count}d", data, offset))
    return None


def _geo_key_value(geo_keys: list[int], key_id: int) -> int | None:
    """GeoKeyDirectoryTag layout: [KeyDirectoryVersion, KeyRevision,
    MinorRevision, NumberOfKeys], then NumberOfKeys * (KeyID,
    TIFFTagLocation, Count, Value_Offset). TIFFTagLocation == 0 means
    Value_Offset IS the value (a plain SHORT) - the only case this
    module needs, since GTModelTypeGeoKey is always stored this way."""
    if len(geo_keys) < 4:
        return None
    num_keys = geo_keys[3]
    for k in range(num_keys):
        base = 4 + k * 4
        if base + 3 >= len(geo_keys):
            break
        this_key_id, tiff_tag_location, _count, value = geo_keys[base : base + 4]
        if this_key_id == key_id:
            return value if tiff_tag_location == 0 else None
    return None
