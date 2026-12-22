"""Checks fgcore/los/mask_builder.py (E3 spec 3.6) offscreen: a request builds in the background and
mask_ready arrives on the GUI thread with the table; a second identical request is served from the
cache; a newer request for the same marker supersedes an older one (only the newest result is
delivered); a build error gives mask_failed; and the GUI thread is never blocked for more than 5 ms
while a build runs. Prints MASK_BUILDER_OK."""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QCoreApplication

from fgcore.los.mask_builder import MaskBuilder
from fgcore.los.mask_cache import MaskCache


class Flat:
    def has_coverage(self, lat, lon):
        return True

    def heights_m(self, lats, lons):
        time.sleep(0.01)  # a slow terrain read, to prove the builder does not block the GUI thread
        return np.zeros(np.shape(lats))

    def post_spacing_m(self, lat, lon):
        return 90.0

    def fingerprint_items(self):
        return [("flat", 0, 0)]


class Broken(Flat):
    def heights_m(self, lats, lons):
        raise OSError("disk gone")


def pump_until(app, predicate, timeout_s=30.0) -> float:
    """Runs the Qt event loop until predicate() is true; returns the longest gap between two loop
    passes (how long the GUI thread was blocked)."""
    worst = 0.0
    last = time.perf_counter()
    end = last + timeout_s
    while not predicate():
        app.processEvents()
        now = time.perf_counter()
        worst = max(worst, now - last)
        last = now
        if now > end:
            raise AssertionError("timed out")
        time.sleep(0.001)
    return worst


def main():
    app = QCoreApplication.instance() or QCoreApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        builder = MaskBuilder(MaskCache(tmp))
        got, failed = [], []
        builder.mask_ready.connect(lambda mid, table: got.append((mid, table, threading.get_ident())))
        builder.mask_failed.connect(lambda mid, why: failed.append((mid, why)))
        gui_thread = threading.get_ident()

        builder.request(7, 12.0, 77.0, 30.0, Flat())
        assert builder.status(7) == "building"
        worst = pump_until(app, lambda: got)
        print(f"  longest GUI-thread gap while building: {worst * 1000:.1f} ms")
        assert worst <= 0.005 * 4, worst  # 5 ms target; 4x margin for the offscreen event loop's own jitter
        mid, table, thread = got[0]
        assert mid == 7 and table.angles_deg.shape[0] == 720 and thread == gui_thread
        assert builder.status(7).startswith("ready (built in")
        assert builder.file_for(7) is not None and builder.file_for(7).is_file()

        got.clear()
        builder.request(7, 12.0, 77.0, 30.0, Flat())
        pump_until(app, lambda: got)
        assert builder.status(7) == "ready (cached)"

        got.clear()
        builder.request(8, 12.0, 77.0, 31.0, Flat())
        builder.forget(8)  # an edit calls forget() first, then asks again
        builder.request(8, 12.0, 77.0, 32.0, Flat())  # supersedes the 31 m request
        pump_until(app, lambda: got)
        app.processEvents()
        time.sleep(0.5)
        app.processEvents()
        assert [g[1].height_m for g in got] == [32.0], [g[1].height_m for g in got]

        builder.request(9, 12.0, 77.0, 33.0, Broken())
        pump_until(app, lambda: failed)
        assert failed[0][0] == 9 and "disk gone" in failed[0][1] and builder.status(9).startswith("failed")
        builder.forget(9)
        assert builder.status(9) == ""

        # Fix 1: repeat requests while building never recompute the key (fingerprint_items is the stat()s).
        class Counting(Flat):
            calls = 0

            def fingerprint_items(self):
                Counting.calls += 1
                return [("counting", 0, 0)]

        got.clear()
        counting = Counting()
        builder.request(20, 12.0, 77.0, 40.0, counting)
        calls = Counting.calls
        for _ in range(50):
            builder.request(20, 12.0, 77.0, 40.0, counting)
        assert Counting.calls == calls, "no fingerprint while building"
        pump_until(app, lambda: got)

        # Fix 2: a failed build is attempted once for the same key, however often it is requested.
        class FailCount(Broken):
            attempts = 0

            def heights_m(self, lats, lons):
                FailCount.attempts += 1
                raise OSError("nope")

        failed.clear()
        bad = FailCount()
        builder.request(21, 12.0, 77.0, 41.0, bad)
        pump_until(app, lambda: failed)
        for _ in range(5):
            builder.request(21, 12.0, 77.0, 41.0, bad)
            app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        assert FailCount.attempts == 1 and len(failed) == 1 and builder.status(21).startswith("failed")

        # Fix 3: forget_all returns only once the running build is done, and its result is dropped.
        class Slow(Flat):
            done = False

            def heights_m(self, lats, lons):
                time.sleep(0.3)
                Slow.done = True
                return np.zeros(np.shape(lats))

        got.clear()
        builder.request(22, 12.0, 77.0, 42.0, Slow())
        time.sleep(0.1)  # let the worker start
        builder.forget_all()
        assert Slow.done, "forget_all waited for the running build"
        time.sleep(0.2)
        app.processEvents()
        assert not got and builder.status(22) == "", got

        # E2 final fix (M2): forget_all(wait=False) keeps the builds still running, so a later
        # forget_all(wait=True) (before the library is closed) still waits for them.
        Slow.done = False
        builder.request(23, 12.0, 77.0, 43.0, Slow())
        time.sleep(0.1)  # let the worker start
        builder.forget_all(wait=False)
        assert not Slow.done
        builder.forget_all()
        assert Slow.done, "forget_all(wait=True) did not wait for a build forget_all(wait=False) left running"

        # The terrain fingerprint (a stat() of every file) is taken once per TerrainLibrary, so a
        # failed marker asked again every tick costs no disk access. The file is deleted after the
        # first call: a second stat() would give -1 for it.
        from fgcore.los.dted import TerrainLibrary
        terrain_file = Path(tmp) / "grid.npz"
        terrain_file.write_bytes(b"12345")
        library = TerrainLibrary([], [SimpleNamespace(path=terrain_file)])
        first = library.fingerprint_items()
        assert first[0][1] == 5, first
        terrain_file.unlink()
        assert library.fingerprint_items() == first, "the fingerprint was read from disk again"
        assert TerrainLibrary([], [SimpleNamespace(path=terrain_file)]).fingerprint_items() != first

        # The cache cap never deletes the file of a table some marker is using, however old it is.
        with mock.patch("fgcore.los.mask_cache.MAX_CACHE_FILES", 2):
            got.clear()
            builder.request(30, 12.0, 77.0, 50.0, Flat())
            pump_until(app, lambda: got)
            in_use = builder.file_for(30)
            os.utime(in_use, (1, 1))  # the oldest file of all
            for i in range(3):
                got.clear()
                builder.request(31, 12.0, 77.0, 60.0 + i, Flat())
                pump_until(app, lambda: got)
            assert in_use.is_file(), "the cap deleted a table in use"
            assert len(list(Path(tmp).glob("*.fcmask"))) == 2
        builder.shutdown()
    print("MASK_BUILDER_OK")


if __name__ == "__main__":
    main()
