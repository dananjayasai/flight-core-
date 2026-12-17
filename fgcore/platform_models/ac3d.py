"""Minimal writer and structural validator for the AC3D (.ac) text model
format - FlightGear's native model format, loadable directly by
FlightGear's model manager with no add-on and no network access.

Coordinate frames: callers build geometry in FlightGear's own model frame
(metres; x = aft, y = right, z = up; the model's "forward" is -x). AC3D
files are Y-up, and SimGear's model loader rotates every .ac file from
Y-up to Z-up as it loads it (SimGear's AC3D model-processing policy in
simgear/scene/model/ModelRegistry.cxx), so write_ac() converts every
vertex with _fg_to_ac() on the way out: ac_x = fg_x, ac_y = fg_z,
ac_z = -fg_y. That rotation is a proper rotation (determinant +1), so
polygon winding is preserved; every surface is written two-sided anyway
so a winding mistake can never make a face invisible.

The validator only checks structure (header, vertex/surface counts,
in-range vertex and material references) - it does not render anything.
It accepts real-world .ac files too (e.g. exported from Blender), which
carry extra per-object lines (data/texture/loc/rot/crease) this writer
never emits - those are skipped.
"""

from dataclasses import dataclass, field
from pathlib import Path

# AC3D SURF flag values: low nibble 0 = polygon; 0x10 = smooth shaded;
# 0x20 = two-sided (rendered from both faces).
SURF_FLAT_TWO_SIDED = 0x20
SURF_SMOOTH_TWO_SIDED = 0x30


@dataclass
class AcMaterial:
    name: str
    rgb: tuple[float, float, float]
    shininess: int = 32


@dataclass
class AcMesh:
    """One AC3D "OBJECT poly": a vertex list plus polygons (surfaces) that
    index into it. material_index is the position of this mesh's
    AcMaterial in the list passed to write_ac()."""

    name: str
    material_index: int
    vertices: list[tuple[float, float, float]] = field(default_factory=list)
    surfaces: list[tuple[int, list[int]]] = field(default_factory=list)

    def add_vertex(self, x: float, y: float, z: float) -> int:
        """Appends a vertex (FlightGear model frame) and returns its index."""
        self.vertices.append((x, y, z))
        return len(self.vertices) - 1

    def add_surface(self, indices, flags: int = SURF_FLAT_TWO_SIDED) -> None:
        """Appends one polygon whose corners are the given vertex indices,
        in order around the polygon."""
        self.surfaces.append((flags, list(indices)))


def _fg_to_ac(vertex: tuple[float, float, float]) -> tuple[float, float, float]:
    """FlightGear frame (x aft, y right, z up) -> AC3D's Y-up frame - the
    inverse of the rotation SimGear applies when loading an .ac file."""
    x, y, z = vertex
    return (x, z, -y)


def write_ac(path, materials: list[AcMaterial], meshes: list[AcMesh]) -> None:
    """Writes materials + meshes as one AC3D file: a header, one MATERIAL
    line per material, then a single "world" group whose kids are one
    "poly" object per mesh. Texture coordinates are written as 0 0 since
    these models are solid-colour only (no textures)."""
    lines = ["AC3Db"]
    for material in materials:
        r, g, b = material.rgb
        lines.append(
            f'MATERIAL "{material.name}" rgb {r:.3f} {g:.3f} {b:.3f}  amb {r:.3f} {g:.3f} {b:.3f}  '
            f"emis 0 0 0  spec 0.2 0.2 0.2  shi {material.shininess}  trans 0"
        )
    lines.append("OBJECT world")
    lines.append(f"kids {len(meshes)}")
    for mesh in meshes:
        lines.append("OBJECT poly")
        lines.append(f'name "{mesh.name}"')
        lines.append(f"numvert {len(mesh.vertices)}")
        for vertex in mesh.vertices:
            ax, ay, az = _fg_to_ac(vertex)
            # +0.0 turns any -0.0 into 0.0 so the output text is stable.
            lines.append(f"{ax + 0.0:.4f} {ay + 0.0:.4f} {az + 0.0:.4f}")
        lines.append(f"numsurf {len(mesh.surfaces)}")
        for flags, indices in mesh.surfaces:
            lines.append(f"SURF 0x{flags:02x}")
            lines.append(f"mat {mesh.material_index}")
            lines.append(f"refs {len(indices)}")
            for index in indices:
                lines.append(f"{index} 0 0")
        lines.append("kids 0")
    # newline="\n": the same bytes on every OS (Path.write_text would turn
    # "\n" into "\r\n" on Windows), so the committed asset is reproducible.
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


class AcFormatError(ValueError):
    """Raised by validate_ac_file for a file FlightGear could not load as
    a usable AC3D model."""


def validate_ac_file(path) -> dict:
    """Structurally checks an .ac file and returns counts:
    {"materials", "objects", "vertices", "surfaces"} (objects = "poly"
    objects only). Raises AcFormatError with a human-readable reason for a
    missing/unreadable file, a missing AC3D header, a truncated file, a
    vertex line that isn't three numbers, a surface referencing a vertex
    or material that doesn't exist, or a file with no vertices at all."""
    try:
        lines = Path(path).read_text(encoding="latin-1").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise AcFormatError(f"could not read file: {exc}") from exc
    if not lines or not lines[0].startswith("AC3D"):
        raise AcFormatError("missing AC3D header line (first line must start with 'AC3D')")

    materials = sum(1 for line in lines if line.startswith("MATERIAL "))
    objects = vertices_total = surfaces_total = 0
    i = 1
    try:
        while i < len(lines):
            if lines[i].strip() != "OBJECT poly":
                i += 1
                continue
            objects += 1
            i += 1
            # Skip this object's optional header lines (name/data/texture/
            # loc/rot/crease...) up to its geometry or its kids line.
            while not lines[i].startswith(("numvert", "numsurf", "kids", "OBJECT")):
                i += 1
            numvert = 0
            if lines[i].startswith("numvert"):
                numvert = int(lines[i].split()[1])
                for k in range(numvert):
                    parts = lines[i + 1 + k].split()
                    if len(parts) != 3:
                        raise AcFormatError(f"line {i + 2 + k}: vertex must be 3 numbers, got {lines[i + 1 + k]!r}")
                    [float(p) for p in parts]
                i += 1 + numvert
            vertices_total += numvert
            if lines[i].startswith("numsurf"):
                numsurf = int(lines[i].split()[1])
                i += 1
                for _ in range(numsurf):
                    if not lines[i].startswith("SURF"):
                        raise AcFormatError(f"line {i + 1}: expected SURF, got {lines[i]!r}")
                    i += 1
                    if lines[i].startswith("mat"):
                        mat = int(lines[i].split()[1])
                        if mat >= materials:
                            raise AcFormatError(f"line {i + 1}: material {mat} doesn't exist ({materials} defined)")
                        i += 1
                    if not lines[i].startswith("refs"):
                        raise AcFormatError(f"line {i + 1}: expected refs, got {lines[i]!r}")
                    refs = int(lines[i].split()[1])
                    for k in range(refs):
                        index = int(lines[i + 1 + k].split()[0])
                        if index >= numvert:
                            raise AcFormatError(
                                f"line {i + 2 + k}: vertex {index} doesn't exist (object has {numvert})"
                            )
                    i += 1 + refs
                surfaces_total += numsurf
    except AcFormatError:
        raise
    except (IndexError, ValueError) as exc:
        raise AcFormatError(f"truncated or malformed file near line {i + 1}: {exc}") from exc

    if objects == 0 or vertices_total == 0:
        raise AcFormatError("no polygon objects with vertices - nothing to render")
    return {"materials": materials, "objects": objects, "vertices": vertices_total, "surfaces": surfaces_total}


def read_ac_triangles(path) -> "np.ndarray":
    """Every polygon of an .ac file as triangles [N, 3, 3] in FlightGear's model frame (x aft, y right,
    z up). Walks the OBJECT tree: each object's vertices are placed by its own 'rot' (3x3, row-major)
    and 'loc', then by every parent's, as AC3D defines; polygons (SURF type 0) are fanned into
    triangles from their first corner; line surfaces (types 1 and 2) are skipped. AC3D is Y-up, so each
    point is turned back with fg = (ac_x, -ac_z, ac_y), the inverse of _fg_to_ac. Raises AcFormatError
    for an unreadable or malformed file."""
    import numpy as np

    try:
        lines = Path(path).read_text(encoding="latin-1").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise AcFormatError(f"could not read file: {exc}") from exc
    if not lines or not lines[0].startswith("AC3D"):
        raise AcFormatError("missing AC3D header line (first line must start with 'AC3D')")
    triangles: list = []
    pos = 1

    def read_object(parent_rot, parent_loc):
        """Reads one OBJECT starting at lines[pos] and its kids; appends its triangles."""
        nonlocal pos
        rot = np.eye(3)
        loc = np.zeros(3)
        verts = np.zeros((0, 3))
        pos += 1  # the OBJECT line
        while pos < len(lines):
            words = lines[pos].split()
            if not words:
                pos += 1
                continue
            tag = words[0]
            if tag == "rot":
                rot = np.array([float(v) for v in words[1:10]]).reshape(3, 3)
            elif tag == "loc":
                loc = np.array([float(v) for v in words[1:4]])
            elif tag == "numvert":
                n = int(words[1])
                verts = np.array([[float(v) for v in lines[pos + 1 + k].split()[:3]] for k in range(n)]).reshape(n, 3)
                pos += n
            elif tag == "numsurf":
                world_rot = parent_rot @ rot
                world_loc = parent_rot @ loc + parent_loc
                placed = verts @ world_rot.T + world_loc
                count = int(words[1])
                pos += 1
                for _ in range(count):
                    flags = int(lines[pos].split()[1], 0)
                    pos += 1
                    if lines[pos].startswith("mat"):
                        pos += 1
                    refs = int(lines[pos].split()[1])
                    idx = [int(lines[pos + 1 + k].split()[0]) for k in range(refs)]
                    pos += 1 + refs
                    if flags & 0x0F == 0 and refs >= 3:
                        for k in range(1, refs - 1):
                            triangles.append(placed[[idx[0], idx[k], idx[k + 1]]])
                continue
            elif tag == "kids":
                kids = int(words[1])
                pos += 1
                world_rot = parent_rot @ rot
                world_loc = parent_rot @ loc + parent_loc
                for _ in range(kids):
                    while pos < len(lines) and not lines[pos].startswith("OBJECT"):
                        pos += 1
                    read_object(world_rot, world_loc)
                return
            pos += 1

    try:
        while pos < len(lines):
            if lines[pos].startswith("OBJECT"):
                read_object(np.eye(3), np.zeros(3))
            else:
                pos += 1
    except (IndexError, ValueError) as exc:
        raise AcFormatError(f"truncated or malformed file near line {pos + 1}: {exc}") from exc
    if not triangles:
        return np.zeros((0, 3, 3))
    ac = np.array(triangles)
    return np.stack([ac[..., 0], -ac[..., 2], ac[..., 1]], axis=-1)
