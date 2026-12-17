"""Checks body-mask generation from a 3D model (E3 spec 4.6): an .ac file written with ac3d.write_ac
reads back to the same triangles (frame round trip), a square plate in front of the mount blocks the
expected solid angle and nothing else, the ignore radius skips the antenna's own housing, wrapper
offsets move the model, and a 50,000-triangle model is done in 5 s. Prints BODY_MASK_MODEL_OK."""

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fgcore.los import body_mask as bm
from fgcore.platform_models.ac3d import AcMaterial, AcMesh, read_ac_triangles, write_ac


def plate_mesh(x_aft: float, half: float) -> AcMesh:
    """A square plate at FG x = x_aft (aft positive), y and z in [-half, half], as two triangles."""
    mesh = AcMesh("plate", 0)
    a = mesh.add_vertex(x_aft, -half, -half)
    b = mesh.add_vertex(x_aft, half, -half)
    c = mesh.add_vertex(x_aft, half, half)
    d = mesh.add_vertex(x_aft, -half, half)
    mesh.add_surface([a, b, c, d])
    return mesh


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "plate.ac"
        write_ac(path, [AcMaterial("grey", (0.5, 0.5, 0.5))], [plate_mesh(-10.0, 1.0)])  # 10 m in FRONT
        tris = read_ac_triangles(path)
        assert tris.shape == (2, 3, 3)
        assert np.allclose(sorted(set(np.round(tris[:, :, 0].ravel(), 6))), [-10.0])  # FG x stays -10 (forward)

        body = bm.model_triangles_body({"path": str(path), "offsets": {"x_m": 0, "y_m": 0, "z_m": 0,
                                                                         "heading_deg": 0, "pitch_deg": 0, "roll_deg": 0}})
        assert np.allclose(body[:, :, 0], 10.0)  # body x forward = +10
        mask = bm.generate_from_triangles(body, (0.0, 0.0, 0.0))
        assert mask.source == "model"
        # atan(1/10) = 5.7 degrees: az/el within +-5 blocked, 7 not.
        assert bm.body_blocked(mask, 0.0, 0.0) and bm.body_blocked(mask, 5.0, 0.0) and bm.body_blocked(mask, 355.0, -5.0)
        assert not bm.body_blocked(mask, 7.0, 0.0) and not bm.body_blocked(mask, 0.0, 7.0)
        assert not bm.body_blocked(mask, 180.0, 0.0)
        # The same plate 0.3 m away is the antenna's own housing: ignored.
        near = bm.generate_from_triangles(body * 0.03, (0.0, 0.0, 0.0), ignore_within_m=0.5)
        assert not near.blocked.any()
        # Offsets: x_m = +20 moves the model 20 m aft, so the plate is 10 m BEHIND the mount.
        moved = bm.model_triangles_body({"path": str(path), "offsets": {"x_m": 20.0, "y_m": 0, "z_m": 0,
                                                                          "heading_deg": 0, "pitch_deg": 0, "roll_deg": 0}})
        back = bm.generate_from_triangles(moved, (0.0, 0.0, 0.0))
        assert bm.body_blocked(back, 180.0, 0.0) and not bm.body_blocked(back, 0.0, 0.0)

    # Timing: 50,000 small random triangles around the mount.
    rng = np.random.default_rng(3)
    centres = rng.normal(0.0, 8.0, (50_000, 1, 3))
    tris = centres + rng.normal(0.0, 0.3, (50_000, 3, 3))
    start = time.perf_counter()
    calls = []
    bm.generate_from_triangles(tris, (0.0, 0.0, 0.0), progress=lambda done, total: calls.append(done))
    seconds = time.perf_counter() - start
    print(f"  50k triangles: {seconds:.2f} s")
    assert seconds <= 5.0 and calls and calls[-1] == 50_000
    print("BODY_MASK_MODEL_OK")


if __name__ == "__main__":
    main()
