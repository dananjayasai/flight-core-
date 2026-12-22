"""TerrainEditController: owns the terrain imports and elevation edits for MainWindow (E2 spec 6, 7.3).

What it holds:
- imports: the terrain imports list (terrain_user/terrain.json), top of the list wins;
- everywhere: the "Everywhere" edits (also in terrain.json);
- scenario: the "This scenario" edits (saved in the scenario file; MainWindow loads and reads them
  through set_scenario_edits / scenario_edits);
- an undo and a redo stack of (everywhere, scenario) snapshots, at most UNDO_DEPTH deep. Every edit dict
  is treated as immutable (a change builds a new dict), so a snapshot is just two tuples of references.

How a change reaches the terrain: every change to the lists calls _schedule(), which builds the terrain
below the edits on the GUI thread (base + enabled imports), hashes it, and submits one job to a
single-worker pool. The worker bakes the edits (bake_edits), opens the baked tiles and sends the result
back through a queued signal, tagged with a generation number. _on_baked (GUI thread) drops a result
whose generation is not the newest, otherwise swaps in a new LayeredTerrain and emits terrain_changed
with the area that changed. A failed bake keeps the old terrain and reports the reason, kept as state
(bake_error) until a new bake starts, so the panel can show its Retry button.

One edit id is never in both lists: _apply drops a scenario copy of an Everywhere edit (or renumbers a
different edit that reuses its id), so no edit is baked twice. A removed import's files are closed and
deleted only once a terrain built without it is in use (_finish_removals), never while something reads them.

compose(base) is what MainWindow's _get_elevation_grid returns: the plain base while nothing is on
(so today's code path is untouched), else the newest LayeredTerrain over that same base object.
An old LayeredTerrain is never closed: closing would close the shared base. Its memory maps are freed
when the last user lets go of it."""

import hashlib
import json
import logging
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from fgcore.los import terrain_edits as te
from fgcore.los.height_raster import HeightRaster
from fgcore.los.layered_terrain import STEP_DEG, LayeredTerrain, written_info
from fgcore.los.terrain_store import ID_PATTERN, TerrainStore, validate_import

logger = logging.getLogger(__name__)

UNDO_DEPTH = 100
PRUNE_ABOVE_BYTES = 1_000_000_000  # baked files beyond this are pruned after a bake (spec 6)
LEVEL_MAX_POSTS = 1_000_000  # level_inside samples at most this many posts, coarsening the step if needed


class TerrainEditController(QObject):
    """See the module docstring. Signals:
    lists_changed: any list, the selection or the undo/redo state changed;
    terrain_changed(bounds): new tiles are in use; bounds (w, s, e, n) of what changed, or None for all;
    status_changed(text): "Updating terrain...", "" (done) or an error line;
    scenario_modified: a "This scenario" edit changed (the scenario needs saving)."""

    lists_changed = Signal()
    terrain_changed = Signal(object)
    status_changed = Signal(str)
    scenario_modified = Signal()
    # Internal: a finished bake from the worker thread to the GUI thread: (generation, tiles, error).
    _baked = Signal(int, object, object)

    def __init__(self, folder: Path, parent=None):
        super().__init__(parent)
        self.folder = Path(folder)
        self._store = TerrainStore(self.folder)
        loaded_imports, loaded_everywhere, self.problem = self._store.load()
        self.imports: list[dict] = loaded_imports
        self.everywhere: list[dict] = loaded_everywhere
        self.scenario: list[dict] = []
        self.selected_id: str | None = None
        self.save_to = "scenario"
        self._undo: list[tuple[tuple, tuple]] = []
        self._redo: list[tuple[tuple, tuple]] = []
        self._baked_folder = self.folder / "baked"
        self._base = None  # the terrain base compose() last saw
        self._layered: LayeredTerrain | None = None  # newest baked terrain over _base
        self._interim: tuple | None = None  # (import signature, LayeredTerrain) used while the first bake runs
        self._import_cache: dict[str, tuple] = {}  # import id -> (file names, [HeightRaster])
        self._gen = 0  # newest bake job number; older results are dropped
        self._inflight = 0  # jobs submitted whose result _on_baked has not handled yet
        # What the newest job was built from (an unchanged request is skipped). It starts as the empty
        # signature, so a window with no imports and no edits never bakes, nor drops any mask.
        self._requested_sig = ((), ())
        self._applied = (self._import_sig(), {})  # import signature and {edit id: (index, json)} in use
        self._applied_base = None
        self._first_done = False
        self._save_error: str | None = None  # the last terrain.json save failure, until a save works
        self._bake_error: str | None = None  # the last bake failure, until a new bake starts (the Retry button)
        self._notice: str | None = None  # a one-off note (scenario edits already in Everywhere), until the next change
        # Removed imports whose files the terrain in use may still read: (id, rasters). Closed and deleted by
        # _on_baked once a terrain built without them is in use.
        self._pending_removals: list[tuple[str, list]] = []
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="terrain-bake")
        self._baked.connect(self._on_baked)
        self._finish_deletions()

    # --- helpers ------------------------------------------------------------------------------------

    @staticmethod
    def _enabled(edits) -> list[dict]:
        """The enabled edits of a list, in order."""
        return [e for e in edits if e.get("enabled", True)]

    def _import_rasters(self, entry: dict) -> list[HeightRaster] | None:
        """The HeightRasters of one import (cached per id with its file names), or None when a file is
        missing or unreadable. A miss is cached too (as None), so a missing import is warned about once and
        its headers are not re-read on every terrain request; misses are forgotten at the next import change
        (_imports_changed), so turning the import off and on again looks for the files again."""
        files = tuple(entry["files"])
        cached = self._import_cache.get(entry["id"])
        if cached is not None and cached[0] == files:
            return cached[1]
        folder = self.folder / "imports" / entry["id"]
        try:
            rasters = [HeightRaster(folder / name) for name in files]
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("Terrain import %s unusable: %s", entry["id"], exc)
            rasters = None
        self._import_cache[entry["id"]] = (files, rasters)
        return rasters

    def _usable_imports(self) -> list[tuple[dict, list[HeightRaster]]]:
        """(entry, rasters) of every enabled import whose files are all present, top first."""
        out = []
        for entry in self.imports:
            if entry.get("enabled", True):
                rasters = self._import_rasters(entry)
                if rasters is not None:
                    out.append((entry, rasters))
        return out

    def _import_sig(self) -> tuple:
        """Which imports are in use, in order: (id, file names) of each enabled import with its files."""
        return tuple((e["id"], tuple(e["files"])) for e, _ in self._usable_imports())

    def _signature(self) -> tuple:
        """What the terrain depends on: the import list and each enabled edit minus its name."""
        edits = [json.dumps({k: v for k, v in e.items() if k != "name"}, sort_keys=True)
                 for e in self._enabled(self.everywhere + self.scenario)]
        return self._import_sig(), tuple(edits)

    def _has_layers(self) -> bool:
        """True when an import or an edit is on, so compose must layer."""
        return bool(self._usable_imports()) or bool(self._enabled(self.everywhere + self.scenario))

    def _status(self, text: str) -> None:
        """Emits a status line: text, then each kept message that is set (the last bake failure, the last
        terrain.json save failure, a one-off notice), joined by spaces. The kept messages are state, so a
        later status such as a save's "" cannot wipe them: the bake failure stays until a new bake starts,
        the save failure until a save succeeds, the notice until the next edit change."""
        parts = [text, self._bake_error, self._save_error, self._notice]
        self.status_changed.emit(" ".join(p for p in parts if p))

    def bake_error(self) -> str:
        """The current bake failure ("" when none): the panel shows its Retry button while this is set."""
        return self._bake_error or ""

    def save_problem(self) -> str:
        """The last terrain.json save failure, or "" (a panel built later seeds its status line from it)."""
        return self._save_error or ""

    def _save(self) -> None:
        """Writes terrain.json; a failure is logged, kept in _save_error and shown (never raised: the
        lists stay in memory). A later successful save clears it."""
        try:
            self._store.save(self.imports, self.everywhere)
            self._save_error = None
        except OSError as exc:
            logger.warning("Could not save terrain.json: %s", exc)
            self._save_error = f"Could not save terrain.json: {exc}"
        self._status("")

    def _import_dir(self, import_id: str) -> Path:
        """imports/<id> as a resolved path; raises ValueError unless it lies strictly inside imports/
        (the only folder this controller ever deletes)."""
        root = (self.folder / "imports").resolve()
        target = (root / import_id).resolve()
        if not ID_PATTERN.fullmatch(import_id) or target.parent != root:
            raise ValueError(f"{import_id!r} is not an import folder")
        return target

    def _finish_deletions(self) -> None:
        """Start-up: deletes import folders an earlier remove_import could not delete (a file was mapped)."""
        left = []
        for rel in self._store.delete_later:
            parts = Path(rel).parts
            if len(parts) != 2 or parts[0] != "imports" or not ID_PATTERN.fullmatch(parts[1]):
                continue  # only imports/<id> is ever deleted
            try:
                shutil.rmtree(self._import_dir(parts[1]))
            except (FileNotFoundError, ValueError):
                pass
            except OSError:
                left.append(rel)
        if left != self._store.delete_later:
            self._store.delete_later = left
            self._save()

    # --- edit lists ---------------------------------------------------------------------------------

    def find(self, edit_id: str) -> tuple[str, dict] | None:
        """(place, edit) of the edit with this id; place is "everywhere" or "scenario"; None if absent."""
        for place, edits in (("everywhere", self.everywhere), ("scenario", self.scenario)):
            for edit in edits:
                if edit["id"] == edit_id:
                    return place, edit
        return None

    def _check(self, edit: dict) -> None:
        """Raises ValueError listing every problem when the edit is not valid."""
        errors = te.validate_edit(edit, "edit")
        if errors:
            raise ValueError("; ".join(errors))

    def _lists(self, place: str) -> list[dict]:
        """The edit list for a place name."""
        return self.everywhere if place == "everywhere" else self.scenario

    @staticmethod
    def _without_shared_ids(everywhere: list[dict], scenario: list[dict]) -> tuple[list[dict], int, int]:
        """(scenario, dropped, renamed): the scenario list with no id that is also in everywhere. An edit
        identical to the Everywhere one with its id is dropped (it is already applied everywhere); a
        different edit keeping a used id gets a new id. One id in both lists would be baked twice (a 50 m
        hill read as 100 m), so _apply, which every list change goes through, runs this."""
        taken = {e["id"]: e for e in everywhere}
        out, dropped, renamed = [], 0, 0
        for edit in scenario:
            same = taken.get(edit["id"])
            if same is None:
                out.append(edit)
            elif same == edit:
                dropped += 1
            else:
                out.append({**edit, "id": te.new_edit_id()})
                renamed += 1
        return out, dropped, renamed

    def _apply(self, everywhere: list[dict], scenario: list[dict]) -> None:
        """Makes these the lists: first removes any scenario id also in everywhere (_without_shared_ids,
        telling the user once through the status line), then saves terrain.json when everywhere changed,
        signals, schedules a bake."""
        scenario, dropped, renamed = self._without_shared_ids(everywhere, scenario)
        if dropped or renamed:
            logger.warning("Terrain edits: %d scenario edit(s) already in Everywhere dropped, %d given a new id",
                           dropped, renamed)
            self._notice = " ".join(t for t in (
                f"{dropped} scenario edit(s) were already in Everywhere, so the scenario copy was left out."
                if dropped else "",
                f"{renamed} scenario edit(s) shared an id with an Everywhere edit and got a new id."
                if renamed else "") if t)
            self._status("")  # shown now, even when nothing below changes (no save, no bake)
        ev_changed, sc_changed = everywhere != self.everywhere, scenario != self.scenario
        self.everywhere, self.scenario = everywhere, scenario
        if self.selected_id is not None and self.find(self.selected_id) is None:
            self.selected_id = None
        if ev_changed:
            self._save()
        if sc_changed:
            self.scenario_modified.emit()
        self.lists_changed.emit()
        self._schedule()

    def _change(self, everywhere: list[dict], scenario: list[dict]) -> None:
        """Every edit change: clears a one-off notice, pushes the old snapshot (clearing redo), then applies
        the new lists."""
        self._notice = None
        self._undo.append((tuple(self.everywhere), tuple(self.scenario)))
        del self._undo[:-UNDO_DEPTH]
        self._redo.clear()
        self._apply(list(everywhere), list(scenario))

    def _replace_in_place(self, edit_id: str, make) -> None:
        """Changes one edit through make(edit) -> new edit, keeping its place and position."""
        found = self.find(edit_id)
        if found is None:
            raise KeyError(edit_id)
        place, old = found
        new = make(old)
        self._check(new)
        lists = {"everywhere": list(self.everywhere), "scenario": list(self.scenario)}
        lists[place] = [new if e["id"] == edit_id else e for e in lists[place]]
        self._change(lists["everywhere"], lists["scenario"])

    def select(self, edit_id: str | None) -> None:
        """Selects an edit (None for none); no undo step."""
        self.selected_id = edit_id
        self.lists_changed.emit()

    def add_edit(self, edit: dict) -> None:
        """Validates and adds an edit to the save place (scenario or everywhere) and selects it. Missing
        id, enabled and name get defaults. Raises ValueError for an invalid edit or a duplicate id."""
        edit = {"id": te.new_edit_id(), "enabled": True, "name": te.KIND_NAMES.get(edit.get("kind"), "Edit"), **edit}
        self._check(edit)
        if self.find(edit["id"]) is not None:
            raise ValueError(f"duplicate id {edit['id']!r}")
        lists = {"everywhere": list(self.everywhere), "scenario": list(self.scenario)}
        lists[self.save_to].append(edit)
        self.selected_id = edit["id"]
        self._change(lists["everywhere"], lists["scenario"])

    def add_stroke(self, stroke: dict, name: str = "Brush") -> None:
        """Adds a brush stroke: to the selected brush entry when it is in the save place, else to a new
        brush entry (called name). Each stroke is its own undo step."""
        found = self.find(self.selected_id) if self.selected_id else None
        if found and found[0] == self.save_to and found[1]["kind"] == "brush":
            self._replace_in_place(found[1]["id"], lambda e: {**e, "strokes": list(e["strokes"]) + [stroke]})
        else:
            self.add_edit({"kind": "brush", "name": name, "strokes": [stroke]})

    def replace_edit(self, edit_id: str, edit: dict) -> None:
        """Replaces an edit with a validated new one (same id, same place and position)."""
        self._replace_in_place(edit_id, lambda old: {**edit, "id": edit_id})

    def delete_edit(self, edit_id: str) -> None:
        """Removes an edit."""
        if self.find(edit_id) is None:
            return
        self._change([e for e in self.everywhere if e["id"] != edit_id],
                     [e for e in self.scenario if e["id"] != edit_id])

    def move_edit(self, edit_id: str, d_lat: float, d_lon: float) -> None:
        """Shifts an edit by d_lat/d_lon degrees."""
        self._replace_in_place(edit_id, lambda old: te.move_edit(old, d_lat, d_lon))

    def move_to(self, edit_id: str, place: str) -> None:
        """Moves an edit to the end of the other list ("everywhere" or "scenario")."""
        found = self.find(edit_id)
        if found is None or found[0] == place:
            return
        lists = {"everywhere": list(self.everywhere), "scenario": list(self.scenario)}
        lists[found[0]] = [e for e in lists[found[0]] if e["id"] != edit_id]
        lists[place].append(found[1])
        self._change(lists["everywhere"], lists["scenario"])

    def reorder(self, edit_id: str, delta: int) -> None:
        """Moves an edit up (-1) or down (+1) within its list; a move off either end does nothing."""
        found = self.find(edit_id)
        if found is None:
            return
        place = found[0]
        items = list(self._lists(place))
        i = next(k for k, e in enumerate(items) if e["id"] == edit_id)
        j = i + delta
        if not 0 <= j < len(items):
            return
        items[i], items[j] = items[j], items[i]
        lists = {"everywhere": list(self.everywhere), "scenario": list(self.scenario)}
        lists[place] = items
        self._change(lists["everywhere"], lists["scenario"])

    def set_enabled(self, edit_id: str, on: bool) -> None:
        """Turns an edit on or off."""
        self._replace_in_place(edit_id, lambda e: {**e, "enabled": bool(on)})

    def rename(self, edit_id: str, name: str) -> None:
        """Renames an edit (no terrain change, so no bake)."""
        self._replace_in_place(edit_id, lambda e: {**e, "name": name})

    # --- undo / redo --------------------------------------------------------------------------------

    def can_undo(self) -> bool:
        """True when there is a change to undo."""
        return bool(self._undo)

    def can_redo(self) -> bool:
        """True when there is an undone change to redo."""
        return bool(self._redo)

    def undo(self) -> None:
        """Restores the lists before the last change."""
        if self._undo:
            self._redo.append((tuple(self.everywhere), tuple(self.scenario)))
            everywhere, scenario = self._undo.pop()
            self._apply(list(everywhere), list(scenario))

    def redo(self) -> None:
        """Re-applies the last undone change."""
        if self._redo:
            self._undo.append((tuple(self.everywhere), tuple(self.scenario)))
            everywhere, scenario = self._redo.pop()
            self._apply(list(everywhere), list(scenario))

    # --- scenario hand-over -------------------------------------------------------------------------

    def set_scenario_edits(self, edits: list[dict]) -> None:
        """A scenario was loaded or started: these are its edits. Clears undo and redo and any old notice.
        It emits scenario_modified like any change (through _apply), so callers that load a file reset the
        modified flag afterwards. Every edit is validated here and ids must be unique within the list, so no
        caller can skip validation; raises ValueError (nothing changes) otherwise. An id also in Everywhere
        is handled by _apply (_without_shared_ids): dropped when identical, else given a new id."""
        seen: set = set()
        for i, edit in enumerate(edits):
            errors = te.validate_edit(edit, f"terrain_edits[{i}]")
            if not errors and edit["id"] in seen:
                errors = [f"terrain_edits[{i}]: duplicate id {edit['id']!r}"]
            if errors:
                raise ValueError("; ".join(errors))
            seen.add(edit["id"])
        self._undo.clear()
        self._redo.clear()
        self._notice = None
        self._apply(list(self.everywhere), [dict(e) for e in edits])

    def scenario_edits(self) -> list[dict]:
        """A copy of the "This scenario" edits, for the scenario file."""
        return list(self.scenario)

    # --- imports ------------------------------------------------------------------------------------

    def _imports_changed(self) -> None:
        """After any import change: forget cached misses (missing files are looked for again), save
        terrain.json, signal, rebake."""
        self._import_cache = {k: v for k, v in self._import_cache.items() if v[1] is not None}
        self._save()
        self.lists_changed.emit()
        self._schedule()

    def add_import(self, entry: dict) -> None:
        """Adds a validated import at the top of the list (it wins over the ones below). Raises ValueError."""
        errors = validate_import(entry, "import")
        if errors or any(i["id"] == entry["id"] for i in self.imports):
            raise ValueError("; ".join(errors) or f"duplicate id {entry['id']!r}")
        self.imports = [entry] + self.imports
        self._imports_changed()

    def remove_import(self, import_id: str) -> None:
        """Removes an import from the list and starts a rebake without it. Its files are NOT touched yet:
        the terrain in use (and any running bake or mask build) still reads them until the rebake lands.
        The import goes on _pending_removals; _on_baked closes its rasters and deletes imports/<id> once
        a terrain built without it is in use (_finish_removals). When no bake is needed (the import was off,
        so the terrain in use never read it) or none can run yet, that happens at once. The folder is also
        listed under "delete_later" in terrain.json straight away, so a crash before then still has it
        deleted at the next start-up."""
        if not any(i["id"] == import_id for i in self.imports):
            return
        self._import_dir(import_id)  # refuses an unsafe id before anything changes
        self.imports = [i for i in self.imports if i["id"] != import_id]
        cached = self._import_cache.pop(import_id, None)
        self._pending_removals.append((import_id, (cached[1] or []) if cached else []))
        self._store.delete_later.append(f"imports/{import_id}")
        self._imports_changed()  # saves terrain.json (with delete_later) and schedules the rebake
        if self._inflight == 0:  # no bake queued: nothing in use reads the import any more
            self._finish_removals()

    def _finish_removals(self) -> None:
        """GUI thread, once a terrain without the removed imports is in use (or nothing is layered): closes
        each pending import's rasters and deletes imports/<id>. When Windows refuses (a file is still
        mapped, e.g. by the 3D View) the folder stays listed under "delete_later" in terrain.json (remove_import
        put it there) and is deleted at the next start-up; a folder deleted now is taken off that list."""
        if not self._pending_removals:
            return
        pending, self._pending_removals = self._pending_removals, []
        done = set()
        for import_id, rasters in pending:
            for raster in rasters:
                raster.close()
            try:
                shutil.rmtree(self._import_dir(import_id))
            except FileNotFoundError:
                pass
            except OSError:
                continue
            done.add(f"imports/{import_id}")
        if done:
            self._store.delete_later = [rel for rel in self._store.delete_later if rel not in done]
            self._save()

    def _edit_import(self, import_id: str, make) -> None:
        """Replaces one import entry with make(entry)."""
        self.imports = [make(i) if i["id"] == import_id else i for i in self.imports]
        self._imports_changed()

    def set_import_enabled(self, import_id: str, on: bool) -> None:
        """Turns an import on or off."""
        self._edit_import(import_id, lambda i: {**i, "enabled": bool(on)})

    def rename_import(self, import_id: str, name: str) -> None:
        """Renames an import."""
        self._edit_import(import_id, lambda i: {**i, "name": name})

    def move_import(self, import_id: str, delta: int) -> None:
        """Moves an import up (-1) or down (+1) the list."""
        items = list(self.imports)
        i = next((k for k, e in enumerate(items) if e["id"] == import_id), None)
        if i is None or not 0 <= i + delta < len(items):
            return
        items[i], items[i + delta] = items[i + delta], items[i]
        self.imports = items
        self._imports_changed()

    def import_missing(self, import_id: str) -> bool:
        """True when one of the import's files is gone (the import is then skipped and marked)."""
        entry = next((i for i in self.imports if i["id"] == import_id), None)
        if entry is None:
            return False
        return any(not (self.folder / "imports" / import_id / name).is_file() for name in entry["files"])

    def enabled_import_files(self) -> list[tuple[str, list[Path]]]:
        """(id, files) of every enabled import with all its files, top first (the 3D View's terrain message)."""
        return [(e["id"], [self.folder / "imports" / e["id"] / n for n in e["files"]])
                for e, _ in self._usable_imports()]

    # --- the terrain --------------------------------------------------------------------------------

    def compose(self, base):
        """The terrain every consumer should use: base itself while no import or edit is on, else the
        newest LayeredTerrain over this same base object (while the first bake for this base runs, the
        imports alone, or base). A different base object (after a DTED reload) starts a fresh bake."""
        if base is None:
            return None
        if base is not self._base:
            self._base = base
            self._layered = None
            self._interim = None
            if self._has_layers():
                self._schedule(force=True)
        if not self._has_layers():
            return base
        if self._layered is not None:
            return self._layered
        usable = self._usable_imports()
        if not usable:
            return base
        sig = self._import_sig()
        if self._interim is None or self._interim[0] != sig or self._interim[1].base is not base:
            self._interim = (sig, LayeredTerrain(base, [r for _, r in usable], {}))
        return self._interim[1]

    def tiles_in_use(self) -> dict:
        """tile key -> Path of the baked edit tiles compose() uses (empty while nothing is layered)."""
        if self._layered is None or not self._has_layers():
            return {}
        return {key: raster.path for key, raster in self._layered.edit_tiles.items()}

    def _schedule(self, force: bool = False) -> None:
        """Starts a bake of the current lists unless the terrain they describe is already requested.
        Builds the terrain below the edits on the GUI thread (hashed for the bake's file names), then
        queues the work on the pool under a new generation number."""
        if self._base is None:
            return
        if not self._has_layers() and self._applied != ((), {}):
            # The last layer was just switched off: compose() already hands out the plain base, so the
            # consumers must hear about it now (masks built on the old ground are stale), not only when
            # the (possibly failing) bake of the empty terrain comes back.
            self._layered = None
            self._applied, self._applied_base = ((), {}), self._base
            self.terrain_changed.emit(None)
        sig = self._signature()
        if not force and sig == self._requested_sig:
            return
        self._requested_sig = sig
        self._gen += 1
        below = LayeredTerrain(self._base, [r for _, r in self._usable_imports()], {})
        fingerprint = hashlib.sha1(repr(below.fingerprint_items()).encode("utf-8")).hexdigest()
        edits = list(self.everywhere) + list(self.scenario)
        self._inflight += 1
        self._bake_error = None  # a new bake is the retry: the old failure is no longer current
        self._status("Updating terrain...")
        self._pool.submit(self._work, self._gen, below, edits, fingerprint, self._baked_folder)

    def _work(self, gen: int, below, edits: list[dict], fingerprint: str, folder: Path) -> None:
        """Worker thread: bakes the edits over `below`, opens the tiles and reads each one's written box
        (layered_terrain.written_info, kept by file, so the GUI thread's line-of-sight checks find it ready);
        always ends by emitting _baked."""
        if gen != self._gen:  # a newer job is already queued: skip the work
            self._baked.emit(gen, None, None)
            return
        try:
            tiles = te.open_tiles(te.bake_edits(edits, below.below_edits_grid, fingerprint, folder))
            for raster in tiles.values():  # reads each new tile's written box here, off the GUI thread
                written_info(raster)
            self._baked.emit(gen, tiles, None)
        except Exception as exc:  # noqa: BLE001 - any failure is shown to the user, never lost
            logger.exception("Terrain bake failed")
            self._baked.emit(gen, None, exc)

    def _on_baked(self, gen: int, tiles, error) -> None:
        """GUI thread: drops an out-of-date result (closing its rasters), keeps the old terrain on an
        error, else swaps in the new terrain and signals which area changed."""
        self._inflight -= 1
        if gen != self._gen:
            for raster in (tiles or {}).values():
                raster.close()
            return
        if error is not None:
            self._requested_sig = None  # the next change (or retry) tries again
            self._bake_error = f"Terrain update failed: {error}"
            self._status("")
            return
        usable = self._usable_imports()
        self._layered = LayeredTerrain(self._base, [r for _, r in usable], tiles)
        bounds = self._changed_bounds()
        self._status("")
        self.terrain_changed.emit(bounds)
        self._finish_removals()  # the terrain in use no longer reads a removed import
        self._prune()

    def _changed_bounds(self):
        """Compares what is now in use with what was before: None when the imports or the base changed
        (or nothing differs), else the union of edit_bounds of every edit added, removed or changed."""
        imports = self._import_sig()
        now = {e["id"]: (i, json.dumps(e, sort_keys=True), te.edit_bounds(e))
               for i, e in enumerate(self._enabled(self.everywhere + self.scenario))}
        old_imports, old = self._applied
        old_base = self._applied_base
        self._applied, self._applied_base = (imports, now), self._base
        if imports != old_imports or (old_base is not None and old_base is not self._base):
            return None
        # An edit counts as changed when it is new, gone, or differs in content or list position; its
        # bounds come from whichever side has it (a removed edit's old bounds are kept in `old`).
        boxes = [(now.get(k) or old[k])[2] for k in set(now) | set(old) if now.get(k, (0,))[:2] != old.get(k, (0,))[:2]]
        return self._union(boxes) if boxes else None

    @staticmethod
    def _union(boxes):
        """(w, s, e, n) around every box."""
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    def _prune(self) -> None:
        """Deletes baked files no tile in use belongs to: after the first successful bake (files of other
        scenarios, plan ruling 12), and later only when the folder passes 1 GB."""
        folder = self._baked_folder
        if self._first_done:
            try:
                size = sum(f.stat().st_size for f in folder.iterdir() if f.is_file())
            except OSError:
                return
            if size <= PRUNE_ABOVE_BYTES:
                return
        self._first_done = True
        keep = {path.name.split("_")[0] for path in self.tiles_in_use().values()}
        te.prune_baked(folder, keep)

    def retry(self) -> None:
        """Bakes again after a failure (the panel's Retry button)."""
        self._schedule(force=True)

    def wait_idle(self, timeout_s: float = 10.0) -> bool:
        """True once no bake is queued, running or waiting to be handled by the GUI thread (for checks;
        the caller runs the Qt event loop so results are handled)."""
        end = time.monotonic() + timeout_s
        while self._inflight > 0:
            if time.monotonic() >= end:
                return False
            time.sleep(0.002)
        return True

    def shutdown(self) -> None:
        """Stops the pool without waiting; a running bake's result is dropped."""
        self._gen += 1
        self._pool.shutdown(wait=False, cancel_futures=True)

    def level_inside(self, points: list, base) -> float:
        """The mean ground height (metres) inside a polygon of [lat, lon] points, over a 1/3-arc-second grid
        (coarser when the polygon is huge). The panel's Flatten. It measures the ground WITHOUT any edit: the
        base terrain plus the enabled imports (a LayeredTerrain with no edit tiles, nothing is baked), so
        the level is the natural ground under the polygon, wherever the area now sits.
        ponytail: an area overlapping another edit flattens to the natural ground, not to that edit;
        measure the composed terrain minus only this edit if that is ever needed."""
        lats = np.array([p[0] for p in points], dtype=np.float64)
        lons = np.array([p[1] for p in points], dtype=np.float64)
        lat0, lon0 = float(lats.mean()), float(lons.mean())
        terrain = self._natural(base)
        step = STEP_DEG
        span = max((lats.max() - lats.min()) / step, (lons.max() - lons.min()) / step, 1.0)
        if span * span > LEVEL_MAX_POSTS:
            step *= span / LEVEL_MAX_POSTS ** 0.5
        grid_lat = np.arange(lats.min(), lats.max() + step, step)
        grid_lon = np.arange(lons.min(), lons.max() + step, step)
        x, y = te._local_xy(grid_lat, grid_lon, lat0, lon0)
        px, py = te._local_xy(lats, lons, lat0, lon0)  # px is (1, n), py is (n, 1)
        corners = list(zip(px[0].tolist(), py[:, 0].tolist()))
        inside = te._inside_polygon(x, y, corners)
        mesh_lat, mesh_lon = np.broadcast_arrays(grid_lat[:, None], grid_lon[None, :])
        if not inside.any():  # a polygon thinner than one post: use its centre
            return float(terrain.height_m(lat0, lon0))
        return float(np.nanmean(terrain.heights_m(mesh_lat[inside], mesh_lon[inside])))

    def _natural(self, base):
        """The natural ground: base plus the enabled imports, without any edit (a LayeredTerrain with no
        edit tiles, nothing is baked); base itself when no import is on."""
        usable = self._usable_imports()
        return LayeredTerrain(base, [r for _, r in usable], {}) if usable else base

    def natural_height(self, lat: float, lon: float, base) -> float:
        """The natural ground height (metres) at one point, as level_inside measures it (base plus imports,
        no edit); 0 where nothing covers the point or base is None. The Flat pad's starting level."""
        if base is None:
            return 0.0
        terrain = self._natural(base)
        return float(terrain.height_m(lat, lon)) if terrain.has_coverage(lat, lon) else 0.0
