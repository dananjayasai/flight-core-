"""Procedurally builds FlightCore's own Static-emitter 3D model: a
trailer-mounted ground radar (trailer bed on wheels and a front jack, an
equipment shelter, a mast, a parabolic dish with a feed horn), written as
an AC3D file FlightGear loads directly.

Built from basic parametric shapes (boxes, a cylinder, a paraboloid of
revolution) rather than hand-typed vertices, so every dimension below is
a named real-world size in metres. Geometry is in FlightGear's model frame
(x aft, y right, z up; origin on the ground under the trailer's centre),
so the dish faces model-forward (-x) and a placement heading equal to the
emitter's facing_deg points the dish where the emitter is facing.

Deterministic: running generate() twice produces byte-identical files, so
the committed asset can be checked against a fresh regeneration.

Regenerate the committed asset with:
    python -m fgcore.platform_models.generate_static_emitter
"""

import math
from pathlib import Path

from fgcore.platform_models.ac3d import SURF_SMOOTH_TWO_SIDED, AcMaterial, AcMesh, write_ac

ASSET_PATH = Path(__file__).resolve().parent / "assets" / "static_emitter_ground_radar.ac"

_MATERIALS = [
    AcMaterial("olive_drab", (0.33, 0.36, 0.22)),
    AcMaterial("dish_grey", (0.78, 0.78, 0.74), shininess=64),
    AcMaterial("dark_metal", (0.18, 0.18, 0.18)),
]
_OLIVE, _DISH, _DARK = 0, 1, 2

# Dish: paraboloid radius/depth, back (vertex) position and centre height.
DISH_RADIUS_M = 2.0
DISH_DEPTH_M = 0.6
DISH_BACK_X_M = -1.95
DISH_CENTRE_Z_M = 8.05
# Focal length of a paraboloid of radius R and depth d is R^2 / (4d) -
# where the feed horn sits, in front of the dish.
DISH_FOCAL_LENGTH_M = DISH_RADIUS_M ** 2 / (4.0 * DISH_DEPTH_M)


def _box(name: str, material: int, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> AcMesh:
    """An axis-aligned box spanning [x0,x1] x [y0,y1] x [z0,z1]: 8 corner
    vertices (index = zi*4 + yi*2 + xi) and 6 quad faces."""
    mesh = AcMesh(name, material)
    for z in (z0, z1):
        for y in (y0, y1):
            for x in (x0, x1):
                mesh.add_vertex(x, y, z)
    for face in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        mesh.add_surface(face)
    return mesh


def _cylinder_z(name: str, material: int, cx: float, cy: float, radius: float, z0: float, z1: float,
                segments: int = 16) -> AcMesh:
    """A vertical cylinder centred on (cx, cy) from z0 to z1: a ring of
    `segments` vertices at each end, smooth-shaded side quads between
    them, and a flat cap polygon at each end."""
    mesh = AcMesh(name, material)
    bottom, top = [], []
    for k in range(segments):
        angle = 2.0 * math.pi * k / segments
        x = cx + radius * math.cos(angle)
        y = cy + radius * math.sin(angle)
        bottom.append(mesh.add_vertex(x, y, z0))
        top.append(mesh.add_vertex(x, y, z1))
    for k in range(segments):
        k2 = (k + 1) % segments
        mesh.add_surface((bottom[k], bottom[k2], top[k2], top[k]), SURF_SMOOTH_TWO_SIDED)
    mesh.add_surface(list(reversed(bottom)))
    mesh.add_surface(top)
    return mesh


def _dish(name: str, material: int, rings: int = 8, segments: int = 24) -> AcMesh:
    """A paraboloid of revolution opening toward -x (model-forward): an
    apex vertex at the dish's back, then `rings` concentric rings out to
    DISH_RADIUS_M, each pushed forward by depth * (r/R)^2 - the parabola
    profile. Triangles fan from the apex to the first ring; quad strips
    join every later pair of rings. All smooth-shaded so it reads as one
    curved surface rather than facets."""
    mesh = AcMesh(name, material)
    apex = mesh.add_vertex(DISH_BACK_X_M, 0.0, DISH_CENTRE_Z_M)
    rings_indices = []
    for ring in range(1, rings + 1):
        r = DISH_RADIUS_M * ring / rings
        x = DISH_BACK_X_M - DISH_DEPTH_M * (r / DISH_RADIUS_M) ** 2
        ring_indices = []
        for k in range(segments):
            angle = 2.0 * math.pi * k / segments
            ring_indices.append(mesh.add_vertex(x, r * math.cos(angle), DISH_CENTRE_Z_M + r * math.sin(angle)))
        rings_indices.append(ring_indices)
    first = rings_indices[0]
    for k in range(segments):
        mesh.add_surface((apex, first[k], first[(k + 1) % segments]), SURF_SMOOTH_TWO_SIDED)
    for inner, outer in zip(rings_indices, rings_indices[1:]):
        for k in range(segments):
            k2 = (k + 1) % segments
            mesh.add_surface((inner[k], outer[k], outer[k2], inner[k2]), SURF_SMOOTH_TWO_SIDED)
    return mesh


def build_meshes() -> list[AcMesh]:
    """Every part of the ground radar, in FlightGear model frame metres.
    The wheels block and front jack reach z=0 so the model sits on the
    ground; the dish top reaches DISH_CENTRE_Z_M + DISH_RADIUS_M (~10m)."""
    feed_x = DISH_BACK_X_M - DISH_FOCAL_LENGTH_M
    return [
        _box("trailer", _OLIVE, -3.0, 3.0, -1.25, 1.25, 0.4, 1.2),
        _box("wheels", _DARK, 0.8, 2.0, -1.3, 1.3, 0.0, 0.4),
        _box("front_jack", _DARK, -2.8, -2.4, -0.2, 0.2, 0.0, 0.4),
        _box("shelter", _OLIVE, 0.4, 2.9, -1.15, 1.15, 1.2, 3.4),
        _cylinder_z("mast", _DARK, -1.5, 0.0, 0.25, 1.2, 8.0),
        _box("mast_head", _DARK, -1.9, -1.1, -0.4, 0.4, 7.8, 8.3),
        _dish("dish", _DISH),
        _box("feed_strut", _DARK, feed_x, DISH_BACK_X_M, -0.04, 0.04, DISH_CENTRE_Z_M - 0.04, DISH_CENTRE_Z_M + 0.04),
        _box("feed_horn", _DARK, feed_x - 0.18, feed_x + 0.07, -0.12, 0.12, DISH_CENTRE_Z_M - 0.12, DISH_CENTRE_Z_M + 0.12),
    ]


def generate(path: Path = ASSET_PATH) -> Path:
    """Writes the model to `path` (creating its folder) and returns it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_ac(path, _MATERIALS, build_meshes())
    return path


if __name__ == "__main__":
    print(generate())
