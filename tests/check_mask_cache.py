"""Checks fgcore/los/mask_cache.py (E3 spec 3.5): .fcmask round trip, the exact byte layout, the key
changing with the terrain fingerprint, atomic writes, corrupt-file recovery, the 400-file cap, and the
load time. Also writes tests/data/mask_fixture.fcmask (+ .json expected values) for the viewer's
Catch2 test. Prints MASK_CACHE_OK."""

import json
import os
import struct
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.los import mask_cache as mc
from fgcore.los import terrain_mask as tm


class Ridge:
    """Flat sea level with a 300 m ridge 5-6 km east of (12, 77) on every latitude."""

    def heights_m(self, lats, lons):
        d_km = (np.asarray(lons) - 77.0) * 111.195 * np.cos(np.radians(12.0))
        return np.where((d_km >= 5.0) & (d_km <= 6.0), 300.0, 0.0)

    def post_spacing_m(self, lat, lon):
        return 500.0


def main():
    table = tm.build_horizon_table(12.0, 77.0, 25.0, Ridge())
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.fcmask"
        mc.write_fcmask(path, table)
        raw = path.read_bytes()
        assert raw[:8] == b"FCMASK1\0"
        n_az, n_range = struct.unpack_from("<II", raw, 8)
        assert (n_az, n_range) == (720, table.n_range)
        lat, lon, h = struct.unpack_from("<ddd", raw, 16)
        assert (lat, lon, h) == (12.0, 77.0, 25.0)
        assert len(raw) == 40 + 8 * n_range + 4 * n_az * n_range + 2 * n_az * n_range
        back = mc.read_fcmask(path)
        assert np.array_equal(back.ranges_m, table.ranges_m)
        assert np.array_equal(back.angles_deg, table.angles_deg) and np.array_equal(back.ridge, table.ridge)

        cache = mc.MaskCache(Path(tmp) / "cache")
        k1 = cache.key(12.0, 77.0, 25.0, "fpA")
        assert k1 != cache.key(12.0, 77.0, 25.0, "fpB") and k1 != cache.key(12.0, 77.0, 25.01, "fpA")
        assert k1 == cache.key(12.00000001, 77.0, 25.001, "fpA")  # rounding: 1e-7 deg, 0.01 m
        assert cache.load(k1) is None
        cache.store(k1, table)
        assert not list((Path(tmp) / "cache").glob("*.tmp"))  # atomic: no temp file left behind
        start = time.perf_counter()
        loaded = cache.load(k1)
        load_s = time.perf_counter() - start
        print(f"  cached load: {load_s * 1000:.1f} ms")
        assert loaded is not None and load_s <= 0.05
        cache.path(k1).write_bytes(b"FCMASK1\0garbage")
        assert cache.load(k1) is None and not cache.path(k1).exists()  # corrupt: deleted

        small = tm.HorizonTable(0.0, 0.0, 0.0, np.array([1.0, 2.0]), np.zeros((720, 2), np.float32),
                                np.zeros((720, 2), np.uint16))
        for i in range(mc.MAX_CACHE_FILES + 5):
            p = cache.store(f"{i:040x}", small)
            os.utime(p, (i, i))  # strictly increasing mtimes, oldest first
        cache.store("f" * 40, small)
        files = list((Path(tmp) / "cache").glob("*.fcmask"))
        assert len(files) == mc.MAX_CACHE_FILES, len(files)
        assert not cache.path(f"{0:040x}").exists()  # the oldest went first

        # E2 final fix: load takes the store lock, so it never reads a file a store is os.replace()ing onto
        # (on Windows the replace then fails with PermissionError). Deterministic: while the lock is held, a
        # load on another thread must not finish; once released it returns the table.
        import threading
        cache.store(k1, table)
        result = []
        with cache._store_lock:  # noqa: SLF001 - stands in for a store in progress
            reader = threading.Thread(target=lambda: result.append(cache.load(k1)))
            reader.start()
            reader.join(0.3)
            assert reader.is_alive() and not result, "load read the file while a store held the lock"
        reader.join(5)
        assert result and result[0] is not None and np.array_equal(result[0].angles_deg, table.angles_deg)
        # And the real race: two threads, one storing over the key, one loading it, never fail.
        errors, stop = [], threading.Event()

        def hammer_store():
            try:
                while not stop.is_set():
                    cache.store(k1, table)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        writer = threading.Thread(target=hammer_store)
        writer.start()
        end = time.monotonic() + 1.0
        while time.monotonic() < end:
            if cache.load(k1) is None:
                errors.append("a load missed a stored table")
                break
        stop.set()
        writer.join(5)
        assert not errors, errors[:3]

    write_fixture()
    print("MASK_CACHE_OK")


def write_fixture():
    """A tiny table for viewer3d/tests/test_masks.cpp plus the values Python computes from it."""
    table = tm.build_horizon_table(12.0, 77.0, 25.0, Ridge())
    data = Path("tests/data")
    data.mkdir(exist_ok=True)
    mc.write_fcmask(data / "mask_fixture.fcmask", table)
    probes = [(90.0, 0.0), (90.0, 2.0), (90.0, 3.5), (270.0, 0.0), (89.8, 1.0)]
    expected = {
        "cut": [[az, el, tm.cut_range_m(table, az, el)] for az, el in probes],
        "fence90": [float(table.ranges_m[int(table.ridge[180, -1])]), float(table.angles_deg[180, -1])],
        "height_along": [25.0, 10000.0, 1.5, tm.height_along(25.0, 10000.0, 1.5)],
    }
    # JSON has no infinity: write it as null.
    for row in expected["cut"]:
        if row[2] == float("inf"):
            row[2] = None
    (data / "mask_fixture.json").write_text(json.dumps(expected, indent=1))


if __name__ == "__main__":
    main()
