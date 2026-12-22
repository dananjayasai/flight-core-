"""Builds horizon tables off the GUI thread (E3 spec 3.6). MainWindow owns one MaskBuilder and calls
request() whenever a ground emitter needs a table: on first use, after a move, mast change or Apply,
and after terrain changes. The request's cache key decides everything:
- the work (cache load, else build + store) runs on BUILD_WORKERS worker threads (an executor),
  building chunk by chunk with time.sleep(0) between chunks so the GUI thread gets the GIL. numpy
  releases the GIL inside its large array operations, so two builds at once take about 0.7 of the time
  of one after the other (E2: a change to the terrain rebuilds all 64 tables, spec 10 allows 6 s);
- the finished table comes back through a Qt signal, which Qt queues onto the GUI thread;
- a newer request for the same marker replaces the older one: a result whose key is no longer the
  marker's wanted key is dropped, so a stale table never wins.
While a marker has no table, MainWindow uses the exact straight-line check for it."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait as wait_for_futures
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from fgcore.los.mask_cache import MaskCache, terrain_fingerprint
from fgcore.los.terrain_mask import build_horizon_table

logger = logging.getLogger(__name__)

# Worker threads building tables at once. Measured with 64 emitters on real DTED (E2 task 11 fix): one worker
# 5.7 s, two 4.0 s, three 3.9 s (the rest of a build holds the GIL), so two.
BUILD_WORKERS = 2


class MaskBuilder(QObject):
    """See the module docstring. mask_ready(marker_id, HorizonTable); mask_failed(marker_id, reason)."""
    mask_ready = Signal(int, object)
    mask_failed = Signal(int, str)
    # Internal: carries a finished job from the worker thread to the GUI thread.
    _finished = Signal(int, str, object, str, float, bool)

    def __init__(self, cache: MaskCache, parent=None):
        super().__init__(parent)
        self._cache = cache
        self._pool = ThreadPoolExecutor(max_workers=BUILD_WORKERS, thread_name_prefix="mask-builder")
        self._wanted: dict[int, str] = {}
        self._status: dict[int, str] = {}
        self._files: dict[int, Path] = {}
        self._futures: list = []  # submitted jobs, so forget_all can wait for the running one
        self._finished.connect(self._on_finished)

    def request(self, marker_id: int, lat: float, lon: float, height_m: float, terrain) -> None:
        """Asks for marker_id's table at this site and antenna height (metres above MSL) over terrain.
        Does nothing while the same key is already building; a repeat after it finished is served
        from the cache again (cheap) and re-emits mask_ready."""
        if self._status.get(marker_id) == "building":
            return  # cheap exit before the key (a stat() of every terrain file); edits call forget()
        key = self._cache.key(lat, lon, height_m, terrain_fingerprint(terrain))
        if self._wanted.get(marker_id) == key and self._status.get(marker_id, "").startswith("failed"):
            return  # a failed build is not retried until the key changes or forget() clears it
        self._wanted[marker_id] = key
        self._status[marker_id] = "building"
        self._futures = [f for f in self._futures if not f.done()]
        self._futures.append(self._pool.submit(self._work, marker_id, key, lat, lon, height_m, terrain))

    def _work(self, marker_id, key, lat, lon, height_m, terrain) -> None:
        """Worker thread: cache hit, else build and store. Always ends by emitting _finished."""
        start = time.perf_counter()
        try:
            table = self._cache.load(key)
            cached = table is not None
            if table is None:
                table = build_horizon_table(lat, lon, height_m, terrain, pause=lambda: time.sleep(0))
                # list() copies the GUI thread's dict in one step, safe from this thread.
                self._cache.store(key, table, in_use=list(self._wanted.values()))
            self._finished.emit(marker_id, key, table, "", time.perf_counter() - start, cached)
        except Exception as exc:  # noqa: BLE001 - any failure is reported to the GUI, never lost
            logger.exception("Horizon table build failed for marker %s", marker_id)
            self._finished.emit(marker_id, key, None, f"{type(exc).__name__}: {exc}", 0.0, False)

    def _on_finished(self, marker_id, key, table, error, seconds, cached) -> None:
        """GUI thread: drops superseded results, records the status and file, then emits."""
        if self._wanted.get(marker_id) != key:
            return
        if table is None:
            self._status[marker_id] = f"failed: {error}"
            self.mask_failed.emit(marker_id, error)
            return
        self._status[marker_id] = "ready (cached)" if cached else f"ready (built in {seconds:.1f} s)"
        # Resolved once here: resolving costs ~0.2 ms per call and the masks message asks every tick.
        self._files[marker_id] = self._cache.path(key).resolve()
        self.mask_ready.emit(marker_id, table)

    def status(self, marker_id: int) -> str:
        """The status line the Properties page shows ("" when never requested)."""
        return self._status.get(marker_id, "")

    def file_for(self, marker_id: int) -> Path | None:
        """The .fcmask file of the marker's current table (what the viewer is told to load)."""
        return self._files.get(marker_id)

    def forget(self, marker_id: int) -> None:
        """Drops everything about a marker (deleted, or its table invalidated); a running build's
        result is then ignored."""
        self._wanted.pop(marker_id, None)
        self._status.pop(marker_id, None)
        self._files.pop(marker_id, None)

    def forget_all(self, wait: bool = True) -> None:
        """forget() for every marker (terrain changed, so every table is stale). Also cancels queued
        builds. With wait (the default, used before the terrain library is closed) it
        BLOCKS until the running builds have finished (their results are dropped), so the caller can close the
        library safely afterwards: a build still running would re-open the files. Terrain reload is
        rare, so the short wait is acceptable. With wait=False (an edit changed the
        terrain, nothing is closed) it returns at once; a running build's result is still dropped,
        because its marker is no longer wanted. The builds still running are kept in _futures either way, so a
        later forget_all(wait=True) (before the library is closed) waits for them too."""
        for marker_id in list(self._wanted):
            self.forget(marker_id)
        for f in self._futures:
            f.cancel()
        if wait:
            wait_for_futures(self._futures)
        self._futures = [f for f in self._futures if not f.done()]

    def shutdown(self) -> None:
        """Stops accepting work and cancels queued builds; a running build finishes in the
        background and its result is dropped."""
        self._wanted.clear()
        self._pool.shutdown(wait=False, cancel_futures=True)
