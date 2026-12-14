# STK-style Property Pages (Sub-project D) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Group every Properties window the way STK does (Basic / 2D Graphics / 3D Graphics) and add the STK pages FlightCore has data for: the scenario's Terrain and Global Attributes pages, a fixed platform's ground/antenna height lines and AzElMask chart, and a Description and Range page on every emitter.

**Architecture:**
- `PropertiesWindow` makes header items for group paths no page owns; a header selects its first child. A binding can name the page its error is on (`EditBinding.error_page`).
- A new `fgcore/gui/widgets/terrain_widgets.py` holds the height lines, the horizon chart and the AzElMask page; `AzElMask.horizon_profile()` exposes the mask line of sight already builds.
- `scenario_property_pages.py` gains `TerrainSourcesPage` and `GlobalAttributesPage` and the new trees; `object_property_pages.py` builds the new emitter trees from three `EmitterForm` groups.
- A per-emitter `description` goes through `MapMarker`, a migrated database column, `MarkerStore` and the scenario file.

**Tech Stack:** Python 3.14 (`python` on PATH), PySide6 6.11, SQLite. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md` (commit `66ac0b3c`). Executors read it.

## Global Constraints

- **No physics changes.** Every Detection %, Signal, RWR, EOIR, link and jamming number stays identical to master `66ac0b3c`; Task 6 checks this against `$SCRATCH/c3b_baseline.json`.
- **Scenario files stay at schema version 4.** `"description"` is optional on an emitter, written only when not empty, and must be a string when present.
- **Offline and our own work.** Only STK's page structure is followed; never copy STK code, help text or data.
- **Never run a recursive `grep -r` over `fgcore/`** (about 300,000 tracked map-tile files). Use `git grep -n "pattern" -- "*.py"` or name the files.
- **Tests:**
  - The in-repo test `tests/check_property_pages.py` is committed. Task 1 creates it; Tasks 2 to 5 each add one numbered section before its final `print("PROPERTY_PAGES_OK")`. Run it as `python tests/check_property_pages.py` from the worktree root. It runs Qt offscreen and uses temporary databases.
  - Earlier throwaway scripts live in the scratchpad `C:\Users\drrad\AppData\Local\Temp\claude\374ed535d24479d6\e5077fcb-6281-46b0-83c4-226377face5e\scratchpad\`, called `SCRATCH` below. In bash: `SCRATCH="/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad"`. Copy one into the worktree root, run it with `python <name>.py` (it prints `ALL_CHECKS_PASSED` last), then delete it. Never commit one.
  - Known harmless quirks after a script's last line: exit code 127, or a 0xC0000409 Qt teardown crash. Both happen on master too.
- **MainWindow in tests:** always `MainWindow(db_path=<a temp file>)` with `QMessageBox` patched. Never launch FlightGear or open the real `flightgear_logs.sqlite3`.
- **How code arrives in this plan.** Each task's change is a unified diff against the previous task's state, generated from a tested draft and saved under `$SCRATCH/ddraft/patches/`. Each task also prints it in full; if the file is missing, recreate it from the block byte for byte with LF line endings.
  - Apply it from the worktree root with `git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/taskN.patch"`.
  - If `git apply` refuses a hunk, stop and report BLOCKED with its message. Do not hand-merge.
  - After applying, **read the whole diff** (`git diff`) against the task's description and the spec section it cites. You own the code you commit: fix anything wrong in a follow-up edit and say so in your report.
- **Comments and docstrings** explain **what the code does and how**, in full sentences, matching the surrounding code.
- **Staging:** stage by explicit path only. Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/` or `fgcore/launcher/flightgear_launcher.py`.
- Commit messages end with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the model that actually made the commit).
- **Theme:** dark theme only, via `fgcore/gui/theme.qss`. No `setStyleSheet(` in new widget code. Field errors use `fgcore/gui/widgets/field_errors.py`.
- **Worktree:** `d:\Project jaitra\FlightGear Saves\Flight Core V2\.claude\worktrees\property-pages-d`, branch `feature/property-pages-d`, cut from `master` (`66ac0b3c` or later).

## Rulings made while writing this plan

1. Header items carry page index `None`; selecting one selects its first child that isn't hidden, so existing `select_page(("Basic",))` callers (Rename) keep landing on the name field. Paths that change: Scenario `("Platform Library",)` → `("3D Graphics", "Models")`; SUT `("Route",)` → `("Basic", "Route")`.
2. `ScenarioBasicForm` keeps one widget for the New Scenario wizard but builds two group widgets (`group("description")`, `group("time")`); the Properties window takes the groups onto two pages and keeps the emptied form alive (parented to the window, hidden).
3. The Position height lines follow unapplied edits (they read the form); the AzElMask chart shows the applied position (it reads `MainWindow._get_az_el_mask` for the stored marker, rebuilt on each show).
4. `GlobalAttributesPage` mirrors controls through their own `toggled`/`setChecked`; the page's checkbox is the receiver of the reverse connection, so Qt drops it with the page.
5. Description is written to scenario files only when not empty, so files without notes are byte-identical to before. It is stored on both load paths (normal and pattern-flown).
6. Four earlier scratch verify scripts assert the old page paths or `marker_fields` keys. Task 6 uses updated copies in `$SCRATCH/ddraft/old_verifies/` (made by `$SCRATCH/ddraft/update_old_verifies.py`); only those paths, page indexes and the new `"description"` key differ.

## File map

| File | Task | Change |
|---|---|---|
| `fgcore/gui/widgets/properties_window.py` | 1 | header items, `error_page` |
| `tests/check_property_pages.py` | 1–5 | new in-repo test, one section per task |
| `fgcore/mapping/models.py`, `fgcore/flightlog/database.py`, `fgcore/mapping/marker_store.py`, `fgcore/mapping/scenario.py`, `fgcore/gui/main_window.py` | 2 | marker description |
| `fgcore/los/engine.py`, `fgcore/gui/widgets/terrain_widgets.py` (new) | 3 | `horizon_profile`, height lines, chart, AzElMask page |
| `fgcore/gui/widgets/emitter_form.py`, `add_emitter_dialog.py`, `object_property_pages.py`, `main_window.py` | 4 | emitter trees |
| `fgcore/gui/widgets/scenario_forms.py`, `scenario_property_pages.py`, `map_panel.py`, `main_window.py` | 5 | scenario and SUT trees |
| docs (walkthrough, INDEX, HOW_TO_USE, PROGRESS_LOG, live checklist) | 6 | docs and full regression |

---

### Task 1: Group headers and error pages in the Properties window

Spec section 3.

**Files:**
- Modify: `fgcore/gui/widgets/properties_window.py`
- Create: `tests/check_property_pages.py`

**Interfaces:**
- Produces: `EditBinding.error_page(errors: dict[str, str]) -> tuple[str, ...] | None` (default `None`); `PropertiesWindow._group_item(path)`; header items with page index `None`. `page_paths()` lists pages only. `select_page(header_path)` selects the header's first visible child.

- [ ] **Step 1: Apply the patch**

The patch (`$SCRATCH/ddraft/patches/task1.patch`):

```diff
diff --git a/fgcore/gui/widgets/properties_window.py b/fgcore/gui/widgets/properties_window.py
index 9bc0cd11..c70e43fc 100644
--- a/fgcore/gui/widgets/properties_window.py
+++ b/fgcore/gui/widgets/properties_window.py
@@ -21,6 +21,10 @@ Pieces:
   window closes.
 - PropertiesWindow's optional title_for callback rebuilds the title after
   each Apply (a renamed object shows its new name at once).
+- Group headers (sub-project D, STK's Basic / 2D Graphics / 3D Graphics):
+  a page at ("Basic", "Time") with no ("Basic",) page gets a header item
+  "Basic" made for it. A header has no page: selecting it, by click or by
+  select_page, selects its first child that isn't hidden.
 - PropertiesWindowManager: one window per object key. open() raises an
   existing window instead of building a second one; close() is used when
   the object is deleted.
@@ -60,6 +64,12 @@ class EditBinding(QObject):
     def validation_errors(self) -> dict[str, str]:
         return {}
 
+    def error_page(self, errors: dict[str, str]) -> tuple[str, ...] | None:
+        """The page Apply should show for these errors when this binding's
+        fields span several pages (the scenario Time and Description
+        pages). None means the binding's first page."""
+        return None
+
     def show_errors(self, errors: dict[str, str]) -> None:
         pass
 
@@ -165,7 +175,7 @@ class PropertiesWindow(QDialog):
         for index, page in enumerate(pages):
             item = QTreeWidgetItem([page.path[-1]])
             item.setData(0, _ROLE_PAGE_INDEX, index)
-            parent_item = self._items_by_path.get(page.path[:-1])
+            parent_item = self._group_item(page.path[:-1])
             if parent_item is None:
                 self._tree.addTopLevelItem(item)
             else:
@@ -199,6 +209,24 @@ class PropertiesWindow(QDialog):
         # Set once the first showEvent has sized the window to its widest page.
         self._fitted = False
 
+    def _group_item(self, path: tuple[str, ...]) -> QTreeWidgetItem | None:
+        """The tree item for path, or None for the root (an empty path).
+        A path no page owns gets a header item (page index None), made
+        once and nested under its own parent the same way."""
+        if not path:
+            return None
+        item = self._items_by_path.get(path)
+        if item is None:
+            item = QTreeWidgetItem([path[-1]])
+            item.setData(0, _ROLE_PAGE_INDEX, None)
+            parent_item = self._group_item(path[:-1])
+            if parent_item is None:
+                self._tree.addTopLevelItem(item)
+            else:
+                parent_item.addChild(item)
+            self._items_by_path[path] = item
+        return item
+
     def showEvent(self, event) -> None:
         """On the first show only, widens the window to its widest page
         (_fit_widest_page). That waits for the show because the theme's
@@ -252,8 +280,20 @@ class PropertiesWindow(QDialog):
         return page.path if page is not None else None
 
     def _on_page_item_changed(self, current, _previous) -> None:
-        if current is not None:
-            self._stack.setCurrentIndex(current.data(0, _ROLE_PAGE_INDEX))
+        """Shows the selected page. A header has no page, so selecting
+        one selects its first child that isn't hidden instead (which
+        calls this again for that child)."""
+        if current is None:
+            return
+        index = current.data(0, _ROLE_PAGE_INDEX)
+        if index is not None:
+            self._stack.setCurrentIndex(index)
+            return
+        for row in range(current.childCount()):
+            child = current.child(row)
+            if not child.isHidden():
+                self._tree.setCurrentItem(child)
+                return
 
     def is_dirty(self) -> bool:
         return any(binding.is_dirty() for binding in self._bindings)
@@ -279,8 +319,10 @@ class PropertiesWindow(QDialog):
             if errors and first_invalid is None:
                 first_invalid = binding
         if first_invalid is not None:
-            page = next(p for p in self._pages if p.binding is first_invalid)
-            self.select_page(page.path)
+            path = first_invalid.error_page(first_invalid.validation_errors())
+            if path is None or tuple(path) not in self._items_by_path:
+                path = next(p for p in self._pages if p.binding is first_invalid).path
+            self.select_page(path)
             return False
         for binding in self._bindings:
             if binding.is_dirty():
diff --git a/tests/check_property_pages.py b/tests/check_property_pages.py
new file mode 100644
index 00000000..259b6075
--- /dev/null
+++ b/tests/check_property_pages.py
@@ -0,0 +1,95 @@
+"""Self-check of the STK-style Properties pages (sub-project D,
+docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md): group
+headers in the page tree, error-page routing, every window's page tree,
+the new Terrain, Global Attributes, Position, AzElMask and Description
+pages, and the per-emitter description's round trip through the database
+and scenario files. Run from the repository root:
+
+    python tests/check_property_pages.py
+
+It runs Qt offscreen, uses a temporary database (never the real
+flightgear_logs.sqlite3), prints PROPERTY_PAGES_OK when every check
+passes and stops at the first failing assert otherwise. Plain asserts,
+no test framework."""
+
+import os
+import sys
+from pathlib import Path
+
+os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
+sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
+
+from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
+
+from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage  # noqa: E402
+
+app = QApplication.instance() or QApplication([])
+
+
+# -- 1. Group headers and error pages (spec section 3) ------------------------
+
+class _Binding(EditBinding):
+    """A binding whose validation errors and error page the test sets."""
+
+    def __init__(self):
+        super().__init__()
+        self.errors: dict[str, str] = {}
+        self.page_for_errors: tuple[str, ...] | None = None
+        self.applied = 0
+
+    def validation_errors(self):
+        return dict(self.errors)
+
+    def error_page(self, errors):
+        return self.page_for_errors
+
+    def apply(self):
+        self.applied += 1
+        self.set_dirty(False)
+
+    def revert(self):
+        self.set_dirty(False)
+
+
+binding = _Binding()
+window = PropertiesWindow("Test", [
+    PropertyPage(("Basic", "Time"), QLabel("time"), binding),
+    PropertyPage(("Basic", "Description"), QLabel("description"), binding),
+    PropertyPage(("2D Graphics", "Range"), QLabel("range"), binding),
+    PropertyPage(("Attachments",), QLabel("attachments")),
+])
+tree = window._tree
+assert [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())] == [
+    "Basic", "2D Graphics", "Attachments"], "headers are created once, in page order"
+basic = tree.topLevelItem(0)
+assert [basic.child(i).text(0) for i in range(basic.childCount())] == ["Time", "Description"]
+assert window.current_page_path() == ("Basic", "Time"), "the first page opens first"
+assert window.page_paths() == [("Basic", "Time"), ("Basic", "Description"), ("2D Graphics", "Range"),
+                               ("Attachments",)], "headers are not pages"
+
+window.select_page(("2D Graphics",))
+assert window.current_page_path() == ("2D Graphics", "Range"), "a header selects its first child"
+window.select_page(("Attachments",))
+tree.setCurrentItem(basic)
+assert window.current_page_path() == ("Basic", "Time"), "clicking a header shows its first child"
+
+window.set_page_hidden(("Basic", "Time"), True)
+window.select_page(("Basic",))
+assert window.current_page_path() == ("Basic", "Description"), "a header skips hidden children"
+window.set_page_hidden(("Basic", "Time"), False)
+
+binding.set_dirty(True)
+binding.errors = {"name": "Enter a name."}
+binding.page_for_errors = ("Basic", "Description")
+window.select_page(("Attachments",))
+assert window.apply() is False and binding.applied == 0
+assert window.current_page_path() == ("Basic", "Description"), "Apply shows the page the binding names"
+binding.page_for_errors = None
+window.select_page(("Attachments",))
+assert window.apply() is False
+assert window.current_page_path() == ("Basic", "Time"), "without an error page, the binding's first page"
+binding.errors = {}
+assert window.apply() is True and binding.applied == 1
+window.reject()
+
+print("PROPERTY_PAGES_OK")
```

```bash
git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/task1.patch"
git diff
```

- [ ] **Step 2: Red, then green**

Check the test fails without the code: `git stash push -- fgcore/gui/widgets/properties_window.py`, run `python tests/check_property_pages.py` (expected: `AssertionError: headers are created once, in page order`), then `git stash pop`. Run it again. Expected: `PROPERTY_PAGES_OK`.

Then copy in and run (then delete) `$SCRATCH/verify_properties_window_t12a.py`, `$SCRATCH/verify_attachment_properties_c1t8.py` and `$SCRATCH/verify_comm_properties_c3t8.py`. Expected: `ALL_CHECKS_PASSED` each (no window uses grouped paths yet, so the original scripts still pass).

- [ ] **Step 3: Commit**

```bash
git add fgcore/gui/widgets/properties_window.py tests/check_property_pages.py
git commit -m "feat(properties): group headers select their first page; bindings name their error page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Per-emitter description through the database and scenario files

Spec section 4.5.

**Files:**
- Modify: `fgcore/mapping/models.py`, `fgcore/flightlog/database.py`, `fgcore/mapping/marker_store.py`, `fgcore/mapping/scenario.py`, `fgcore/gui/main_window.py`, `tests/check_property_pages.py`

**Interfaces:**
- Produces: `MapMarker.description: str = ""` (before `id`); `database.insert_marker(..., description="")`; `"description"` in `database.EDITABLE_MARKER_COLUMNS`; `MarkerStore.load_all` reads NULL as `""`; validator message `emitters[i]: 'description' must be a string if present`; `MainWindow._build_scenario_data` writes `"description"` only when set; `_populate_scenario` stores it on both load paths.

- [ ] **Step 1: Apply the patch**

The patch (`$SCRATCH/ddraft/patches/task2.patch`):

```diff
diff --git a/fgcore/flightlog/database.py b/fgcore/flightlog/database.py
index ea2bbfd7..007f9590 100644
--- a/fgcore/flightlog/database.py
+++ b/fgcore/flightlog/database.py
@@ -215,6 +215,11 @@ def _migrate(conn: sqlite3.Connection) -> None:
     marker_columns = {row[1] for row in conn.execute("PRAGMA table_info(map_markers)")}
     if "mast_height_agl_m" not in marker_columns:
         conn.execute("ALTER TABLE map_markers ADD COLUMN mast_height_agl_m REAL")
+    # description: free-text notes per object (sub-project D, the
+    # Properties window's Basic > Description page). Rows from before it
+    # existed hold NULL, which MarkerStore reads as "".
+    if "description" not in marker_columns:
+        conn.execute("ALTER TABLE map_markers ADD COLUMN description TEXT")
     # The ALTER TABLE columns below are kept so a pre-C1 database can be
     # migrated; no longer read or written outside
     # _migrate_flat_columns_to_attachments.
@@ -501,11 +506,12 @@ def insert_marker(
     range_km: float | None,
     mast_height_agl_m: float | None = None,
     facing_deg: float | None = None,
+    description: str = "",
 ) -> int:
     cur = conn.execute(
-        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, facing_deg) "
-        "VALUES (?, ?, ?, ?, ?, ?, ?)",
-        (kind, name, lat, lon, range_km, mast_height_agl_m, facing_deg),
+        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, facing_deg, description) "
+        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
+        (kind, name, lat, lon, range_km, mast_height_agl_m, facing_deg, description),
     )
     conn.commit()
     return cur.lastrowid
@@ -538,7 +544,7 @@ def update_marker(conn: sqlite3.Connection, marker_id: int, lat: float, lon: flo
 # deliberately not here: changing an object's kind would change which
 # FlightGear model/slot it owns, so a different kind means delete + insert.
 EDITABLE_MARKER_COLUMNS = frozenset({
-    "name", "lat", "lon", "range_km", "mast_height_agl_m", "facing_deg",
+    "name", "lat", "lon", "range_km", "mast_height_agl_m", "facing_deg", "description",
 })
 
 
@@ -673,7 +679,7 @@ def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
     conn.row_factory = sqlite3.Row
     return conn.execute(
         "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
-        "facing_deg FROM map_markers ORDER BY id"
+        "facing_deg, description FROM map_markers ORDER BY id"
     ).fetchall()
 
 
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index 4d492279..97c9e427 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -8014,6 +8014,10 @@ class MainWindow(QMainWindow):
                 "save_id": marker.id,
                 "route": route,
             })
+            # The description is written only when there is one, so files
+            # without notes look exactly as before.
+            if marker.description:
+                emitters[-1]["description"] = marker.description
 
         sut = None
         if self._last_aircraft_position is not None:
@@ -8158,6 +8162,7 @@ class MainWindow(QMainWindow):
                 kind = MarkerKind(emitter["kind"])
                 route = emitter.get("route")
                 attachment_dicts = emitter_attachment_dicts(emitter)
+                description = emitter.get("description") or ""
 
                 # A "pattern" route is reconstructed by _on_pattern_start_requested
                 # alone, the SAME entry point a live "Fly Pattern Here" uses -
@@ -8177,6 +8182,8 @@ class MainWindow(QMainWindow):
                     self._on_pattern_start_requested(route["pattern_kind"], route["params"])
                     marker_id = self._marker_store.load_all()[-1].id
                     self._store_loaded_attachments(marker_id, attachment_dicts, emitter, new_ids_by_save_id)
+                    if description:
+                        self._marker_store.update_fields(marker_id, description=description)
                     continue
 
                 # No presets are passed: the entry's attachments are stored
@@ -8187,6 +8194,8 @@ class MainWindow(QMainWindow):
                     None, None, emitter.get("facing_deg"), None, None,
                 )
                 self._store_loaded_attachments(marker_id, attachment_dicts, emitter, new_ids_by_save_id)
+                if description and marker_id is not None:
+                    self._marker_store.update_fields(marker_id, description=description)
 
                 if route is None or kind is not MarkerKind.EMITTER_AIRBORNE:
                     continue
diff --git a/fgcore/mapping/marker_store.py b/fgcore/mapping/marker_store.py
index 158bc654..e2e2ebdd 100644
--- a/fgcore/mapping/marker_store.py
+++ b/fgcore/mapping/marker_store.py
@@ -45,6 +45,7 @@ class MarkerStore:
                 range_km=row["range_km"],
                 mast_height_agl_m=row["mast_height_agl_m"],
                 facing_deg=row["facing_deg"],
+                description=row["description"] or "",
             )
             for row in rows
         ]
@@ -53,7 +54,7 @@ class MarkerStore:
         marker_id = database.insert_marker(
             self._conn, marker.kind.value, marker.name, marker.lat, marker.lon,
             marker.range_km, marker.mast_height_agl_m,
-            marker.facing_deg,
+            marker.facing_deg, marker.description,
         )
         marker.id = marker_id
         return marker
diff --git a/fgcore/mapping/models.py b/fgcore/mapping/models.py
index 8268b7cf..be5eb16f 100644
--- a/fgcore/mapping/models.py
+++ b/fgcore/mapping/models.py
@@ -79,4 +79,8 @@ class MapMarker:
     arrival. None means no heading was set. Where a radar or sensor
     points is no longer stored here; each attachment carries its own
     pointing (ruling 16 of the attached-objects plan)."""
+    description: str = ""
+    """Free-text notes shown on the Properties window's Basic >
+    Description page (sub-project D). Saved in scenario files for
+    emitters; empty means none."""
     id: int | None = None
diff --git a/fgcore/mapping/scenario.py b/fgcore/mapping/scenario.py
index 6482ef00..20038017 100644
--- a/fgcore/mapping/scenario.py
+++ b/fgcore/mapping/scenario.py
@@ -196,6 +196,11 @@ def _validate_emitter(emitter: object, index: int, schema_version: int) -> list[
             errors.append(f"{prefix}: '{optional_numeric_field}' must be numeric if present")
         elif optional_numeric_field == "sector_width_deg" and not (0 < value <= 360):
             errors.append(f"{prefix}: 'sector_width_deg' must be > 0 and <= 360 if present")
+    # An optional "description" holds the object's free-text notes
+    # (sub-project D); absent means none.
+    description = emitter.get("description")
+    if description is not None and not isinstance(description, str):
+        errors.append(f"{prefix}: 'description' must be a string if present")
     # An optional integer "save_id" records the marker's database id at save
     # time, so the loader can re-point sensor targets at the reloaded ids.
     save_id = emitter.get("save_id")
diff --git a/tests/check_property_pages.py b/tests/check_property_pages.py
index 259b6075..0e322354 100644
--- a/tests/check_property_pages.py
+++ b/tests/check_property_pages.py
@@ -92,4 +92,50 @@ binding.errors = {}
 assert window.apply() is True and binding.applied == 1
 window.reject()
 
+
+# -- 2. Per-emitter description: database, store and scenario file (spec 4.5) --
+
+import sqlite3  # noqa: E402
+import tempfile  # noqa: E402
+
+from fgcore.flightlog import database  # noqa: E402
+from fgcore.mapping.marker_store import MarkerStore  # noqa: E402
+from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
+from fgcore.mapping.scenario import SCHEMA_VERSION, build_scenario_dict, validate_scenario_dict  # noqa: E402
+
+temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
+db_path = Path(temp_dir.name) / "check.sqlite3"
+store = MarkerStore(db_path)
+facility = store.add(MapMarker(MarkerKind.EMITTER_STATIC, "SAM North", 13.0, 77.5, description="SA-6 battery"))
+plain = store.add(MapMarker(MarkerKind.EMITTER_SHIP, "Ship 1", 13.1, 77.6))
+loaded = {m.id: m for m in store.load_all()}
+assert loaded[facility.id].description == "SA-6 battery"
+assert loaded[plain.id].description == "", "a marker without a description reads as empty"
+store.update_fields(plain.id, description="Picket ship\nsecond line")
+assert {m.id: m for m in store.load_all()}[plain.id].description == "Picket ship\nsecond line"
+store.close()
+
+# A database made before the column existed gains it, and its rows read "".
+old_path = Path(temp_dir.name) / "old.sqlite3"
+old = sqlite3.connect(old_path)
+old.execute(
+    "CREATE TABLE map_markers (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, "
+    "lat REAL NOT NULL, lon REAL NOT NULL, range_km REAL, mast_height_agl_m REAL)"
+)
+old.execute("INSERT INTO map_markers (kind, name, lat, lon) VALUES ('emitter_static', 'Old', 1.0, 2.0)")
+old.commit()
+old.close()
+old_store = MarkerStore(old_path)
+assert [m.description for m in old_store.load_all()] == [""]
+old_store.close()
+
+# Scenario files: "description" is optional, and must be a string if present.
+base_emitter = {"kind": "emitter_static", "name": "SAM North", "lat": 13.0, "lon": 77.5, "attachments": []}
+assert validate_scenario_dict(build_scenario_dict("S", [base_emitter], None, None)) == []
+assert validate_scenario_dict(build_scenario_dict("S", [dict(base_emitter, description="notes")], None, None)) == []
+errors = validate_scenario_dict(build_scenario_dict("S", [dict(base_emitter, description=5)], None, None))
+assert errors == ["emitters[0]: 'description' must be a string if present"], errors
+assert SCHEMA_VERSION == 4, "scenario files stay at version 4"
+assert "description" in database.EDITABLE_MARKER_COLUMNS
+
 print("PROPERTY_PAGES_OK")
```

```bash
git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/task2.patch"
git diff
```

- [ ] **Step 2: Red, then green**

`git stash push -- fgcore`, run `python tests/check_property_pages.py` (expected: a `TypeError` about `description`), `git stash pop`, run again. Expected: `PROPERTY_PAGES_OK`.

Then copy in and run (then delete) `$SCRATCH/verify_scenario_v2_c1t5.py`, `$SCRATCH/verify_attachment_storage_c1t3.py` and `$SCRATCH/verify_comm_storage_c3t4.py`. Expected: `ALL_CHECKS_PASSED` each.

- [ ] **Step 3: Commit**

```bash
git add fgcore/mapping/models.py fgcore/flightlog/database.py fgcore/mapping/marker_store.py fgcore/mapping/scenario.py fgcore/gui/main_window.py tests/check_property_pages.py
git commit -m "feat(markers): per-emitter description in the database and scenario files

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Horizon profile, height lines and the AzElMask chart

Spec sections 4.3 and 4.4.

**Files:**
- Modify: `fgcore/los/engine.py`, `tests/check_property_pages.py`
- Create: `fgcore/gui/widgets/terrain_widgets.py`

**Interfaces:**
- Produces: `AzElMask.horizon_profile() -> list[tuple[float, float]]` (azimuth every `AZIMUTH_STEP_DEG` from 0, the last entry of each stored profile); `ground_height_lines(terrain, lat, lon, mast_height_m) -> tuple[str, str]`; `mask_summary(mask) -> str`; `HorizonMaskPlot` (`profile`, `message`, `set_profile`); `AzElMaskPage(get_mask)` (`plot`, `summary`, `refresh()`, refreshes on every show).

- [ ] **Step 1: Apply the patch**

The patch (`$SCRATCH/ddraft/patches/task3.patch`):

```diff
diff --git a/fgcore/gui/widgets/terrain_widgets.py b/fgcore/gui/widgets/terrain_widgets.py
new file mode 100644
index 00000000..9b57843e
--- /dev/null
+++ b/fgcore/gui/widgets/terrain_widgets.py
@@ -0,0 +1,165 @@
+"""Terrain views for the Properties windows (docs/superpowers/specs/
+2026-12-14-stk-property-pages-d-design.md, sections 4.3 and 4.4):
+
+- ground_height_lines: the two read-only lines on a Facility/Ship/Marine
+  Position page (ground height under the site, antenna height above sea
+  level), from the same terrain library and 0 m fallback line of sight
+  uses.
+- HorizonMaskPlot: a chart of an AzElMask's horizon (azimuth 0-360
+  across, elevation angle up, terrain filled below the curve, dashed 0
+  degree line), drawn with QPainter in the palette's colours.
+- AzElMaskPage: the AzElMask page body: the chart, a summary line and a
+  note. It asks for the mask each time it is shown, so it always shows
+  the platform's applied position.
+
+Qt only for the widgets; ground_height_lines and mask_summary are plain
+functions so tests can check the text."""
+
+from typing import Callable
+
+from PySide6.QtCore import QPointF, QRectF, Qt
+from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
+from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
+
+from fgcore.los.engine import AzElMask
+
+
+def ground_height_lines(terrain, lat: float, lon: float, mast_height_m: float) -> tuple[str, str]:
+    """(ground line, antenna line) for a platform at lat/lon with its
+    antenna mast_height_m above the ground. terrain is the line-of-sight
+    terrain library (has_coverage/height_m) or None when none is loaded;
+    without coverage the ground counts as sea level, as line of sight
+    does."""
+    if terrain is not None and terrain.has_coverage(lat, lon):
+        ground_m = terrain.height_m(lat, lon)
+        ground = f"Ground height: {ground_m:.1f} m (DTED)"
+    else:
+        ground_m = 0.0
+        ground = "Ground height: no terrain data here (sea level, 0 m, is used)"
+    return ground, f"Antenna height: {ground_m + mast_height_m:.1f} m above sea level"
+
+
+def mask_summary(mask: AzElMask) -> str:
+    """One line under the chart: the highest and lowest horizon angles
+    with their azimuths, and whether DTED was found at the site."""
+    profile = mask.horizon_profile()
+    high_az, high_el = max(profile, key=lambda point: point[1])
+    low_az, low_el = min(profile, key=lambda point: point[1])
+    source = "DTED terrain" if mask.has_terrain else "no terrain data at the site: smooth earth"
+    return (
+        f"Highest: {high_el:.2f}° at azimuth {high_az:.0f}°.  Lowest: {low_el:.2f}° at azimuth {low_az:.0f}°.  "
+        f"Antenna {mask.height_m:.1f} m above sea level, {source}."
+    )
+
+
+class HorizonMaskPlot(QWidget):
+    """Azimuth across (0 at the left, 360 at the right, ticks every 45),
+    elevation up. The vertical scale spans the profile's lowest to
+    highest angle plus half a degree each side, always including 0. The
+    terrain below the curve is filled with the highlight colour at low
+    alpha; the curve itself is drawn in the highlight colour. profile is
+    the [(azimuth_deg, elevation_deg), ...] list drawn, or empty with
+    message shown instead (tests read both)."""
+
+    _MARGIN_LEFT = 44
+    _MARGIN_BOTTOM = 22
+    _MARGIN = 8
+
+    def __init__(self, parent=None):
+        super().__init__(parent)
+        self.setMinimumSize(360, 200)
+        self.profile: list[tuple[float, float]] = []
+        self.message = "No mask"
+
+    def set_profile(self, profile: list[tuple[float, float]], message: str = "") -> None:
+        self.profile = list(profile)
+        self.message = message
+        self.update()
+
+    def _scale(self) -> tuple[float, float]:
+        """(bottom, top) elevation of the chart in degrees."""
+        values = [el for _az, el in self.profile] + [0.0]
+        return min(values) - 0.5, max(values) + 0.5
+
+    def paintEvent(self, _event) -> None:
+        painter = QPainter(self)
+        painter.setRenderHint(QPainter.Antialiasing)
+        text_color = self.palette().color(QPalette.Text)
+        curve_color = self.palette().color(QPalette.Highlight)
+        painter.setPen(QPen(text_color, 1))
+        if not self.profile:
+            painter.drawText(QRectF(self.rect()), Qt.AlignCenter | Qt.TextWordWrap, self.message)
+            return
+        plot = QRectF(
+            self._MARGIN_LEFT, self._MARGIN,
+            self.width() - self._MARGIN_LEFT - self._MARGIN, self.height() - self._MARGIN - self._MARGIN_BOTTOM,
+        )
+        bottom, top = self._scale()
+
+        def point(az: float, el: float) -> QPointF:
+            return QPointF(plot.left() + plot.width() * az / 360.0,
+                           plot.bottom() - plot.height() * (el - bottom) / (top - bottom))
+
+        painter.drawRect(plot)
+        for az in range(0, 361, 45):
+            x = point(az, bottom).x()
+            painter.drawText(QRectF(x - 20, plot.bottom() + 2, 40, 16), Qt.AlignCenter, f"{az}°")
+        for el in (bottom, 0.0, top):
+            y = point(0.0, el).y()
+            painter.drawText(QRectF(0, y - 8, self._MARGIN_LEFT - 4, 16), Qt.AlignRight | Qt.AlignVCenter,
+                             f"{el:.1f}°")
+        painter.setPen(QPen(text_color, 1, Qt.DashLine))
+        painter.drawLine(point(0.0, 0.0), point(360.0, 0.0))
+
+        # The profile closed at 360 with its 0 degree value, so the curve
+        # spans the full width.
+        points = [point(az, el) for az, el in self.profile] + [point(360.0, self.profile[0][1])]
+        terrain = QPainterPath(point(0.0, bottom))
+        for p in points:
+            terrain.lineTo(p)
+        terrain.lineTo(point(360.0, bottom))
+        terrain.closeSubpath()
+        fill = QColor(curve_color)
+        fill.setAlpha(70)
+        painter.fillPath(terrain, fill)
+        painter.setPen(QPen(curve_color, 2))
+        for a, b in zip(points, points[1:]):
+            painter.drawLine(a, b)
+
+
+class AzElMaskPage(QWidget):
+    """The AzElMask page: get_mask() returns the platform's mask as line
+    of sight uses it (MainWindow._get_az_el_mask for the applied marker),
+    or None when it can't be built. Rebuilt on every show."""
+
+    def __init__(self, get_mask: Callable[[], AzElMask | None], parent=None):
+        super().__init__(parent)
+        self._get_mask = get_mask
+        self.plot = HorizonMaskPlot()
+        self.summary = QLabel()
+        self.summary.setWordWrap(True)
+        note = QLabel(
+            "The terrain horizon line of sight uses for this platform: for each azimuth, the lowest elevation "
+            "angle a target must be above to be seen past terrain within 50 km. It shows the applied position "
+            "and mast height; Apply after changing them."
+        )
+        note.setWordWrap(True)
+        layout = QVBoxLayout(self)
+        layout.setContentsMargins(0, 0, 0, 0)
+        layout.setSpacing(8)
+        layout.addWidget(note)
+        layout.addWidget(self.plot, stretch=1)
+        layout.addWidget(self.summary)
+
+    def refresh(self) -> None:
+        mask = self._get_mask()
+        if mask is None:
+            self.plot.set_profile([], "No mask: this platform has no fixed position yet.")
+            self.summary.setText("")
+            return
+        self.plot.set_profile(mask.horizon_profile())
+        self.summary.setText(mask_summary(mask))
+
+    def showEvent(self, event) -> None:
+        self.refresh()
+        super().showEvent(event)
diff --git a/fgcore/los/engine.py b/fgcore/los/engine.py
index b1b8ea16..595eede1 100644
--- a/fgcore/los/engine.py
+++ b/fgcore/los/engine.py
@@ -171,6 +171,16 @@ class AzElMask:
         distance_m = min(max(horizon_m, start_m), end_m)
         return elevation_angle_deg(self.height_m, 0.0, distance_m)
 
+    def horizon_profile(self) -> list[tuple[float, float]]:
+        """[(azimuth_deg, elevation_deg), ...] every AZIMUTH_STEP_DEG from
+        0: the highest terrain elevation angle seen in that direction out
+        to MAX_MASK_RANGE_KM, which is the last entry of each stored
+        profile (no new terrain sampling). This is the classic Az-El
+        mask the Properties window's AzElMask page draws;
+        required_elevation_deg is the range-dependent form line of sight
+        checks against."""
+        return [(i * AZIMUTH_STEP_DEG, profile[-1]) for i, profile in enumerate(self._profiles)]
+
     def required_elevation_deg(self, azimuth_deg: float, range_km: float) -> float:
         """Minimum elevation angle a target at this azimuth and horizontal
         range needs to be visible. Linearly interpolated between the two
diff --git a/tests/check_property_pages.py b/tests/check_property_pages.py
index 0e322354..1a4f2564 100644
--- a/tests/check_property_pages.py
+++ b/tests/check_property_pages.py
@@ -138,4 +138,64 @@ assert errors == ["emitters[0]: 'description' must be a string if present"], err
 assert SCHEMA_VERSION == 4, "scenario files stay at version 4"
 assert "description" in database.EDITABLE_MARKER_COLUMNS
 
+
+# -- 3. Terrain horizon mask and ground height readout (spec 4.3, 4.4) -------
+
+import math  # noqa: E402
+
+from fgcore.gui.widgets.terrain_widgets import AzElMaskPage, ground_height_lines, mask_summary  # noqa: E402
+from fgcore.los.engine import AZIMUTH_STEP_DEG, AzElMask  # noqa: E402
+
+
+class _Terrain:
+    """A terrain library stand-in: 800 m ground, rising to 1100 m (a
+    300 m ridge) north of 13.05 N, with coverage only south of 14 N."""
+
+    def has_coverage(self, lat, lon):
+        return lat < 14.0
+
+    def height_m(self, lat, lon):
+        return 1100.0 if 13.05 < lat < 14.0 else 800.0
+
+
+class _NoTerrain:
+    def has_coverage(self, lat, lon):
+        return False
+
+    def height_m(self, lat, lon):
+        return 0.0
+
+
+assert ground_height_lines(_Terrain(), 13.0, 77.5, 15.0) == (
+    "Ground height: 800.0 m (DTED)", "Antenna height: 815.0 m above sea level")
+assert ground_height_lines(None, 13.0, 77.5, 10.0) == (
+    "Ground height: no terrain data here (sea level, 0 m, is used)", "Antenna height: 10.0 m above sea level")
+assert ground_height_lines(_Terrain(), 15.0, 77.5, 10.0)[0].startswith("Ground height: no terrain data")
+
+flat = AzElMask(13.0, 77.5, 10.0, _NoTerrain())
+profile = flat.horizon_profile()
+assert len(profile) == round(360 / AZIMUTH_STEP_DEG) and profile[0][0] == 0.0 and profile[1][0] == AZIMUTH_STEP_DEG
+assert len({el for _az, el in profile}) == 1, "smooth earth: every azimuth sees the same horizon"
+# A 10 m mast over a smooth 4/3 earth: horizon dip of about sqrt(2h/R_eff).
+dip_deg = -math.degrees(math.sqrt(2 * 10.0 / (6371000.0 * 4 / 3)))
+assert abs(profile[0][1] - dip_deg) < 0.005, (profile[0][1], dip_deg)
+assert "smooth earth" in mask_summary(flat)
+
+ridge = AzElMask(13.0, 77.5, 815.0, _Terrain())
+by_az = dict(ridge.horizon_profile())
+assert by_az[0.0] > 2.5, "the ridge to the north raises the mask"
+assert by_az[180.0] < 0.0, "flat ground to the south stays below the horizon"
+summary = mask_summary(ridge)
+assert "at azimuth 0°" in summary and "DTED terrain" in summary, summary
+
+masks = [ridge]
+page = AzElMaskPage(lambda: masks[0])
+page.show()
+assert page.plot.profile == ridge.horizon_profile() and page.summary.text() == summary
+masks[0] = None
+page.hide()
+page.show()
+assert page.plot.profile == [] and "No mask" in page.plot.message, "refreshed on every show"
+page.close()
+
 print("PROPERTY_PAGES_OK")
```

```bash
git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/task3.patch"
git diff
```

- [ ] **Step 2: Red, then green**

`git stash push -- fgcore/los/engine.py`, run `python tests/check_property_pages.py` (expected: `AttributeError: 'AzElMask' object has no attribute 'horizon_profile'`), `git stash pop`, run again. Expected: `PROPERTY_PAGES_OK`.

Then copy in and run (then delete) `$SCRATCH/verify_los_attachments_c1t4.py`. Expected: `ALL_CHECKS_PASSED`.

- [ ] **Step 3: Commit**

```bash
git add fgcore/los/engine.py fgcore/gui/widgets/terrain_widgets.py tests/check_property_pages.py
git commit -m "feat(terrain): horizon profile, ground and antenna height lines, AzElMask chart

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Emitter Properties trees

Spec sections 2, 4.3, 4.4, 4.5 and 4.6.

**Files:**
- Modify: `fgcore/gui/widgets/emitter_form.py`, `fgcore/gui/widgets/add_emitter_dialog.py`, `fgcore/gui/widgets/object_property_pages.py`, `fgcore/gui/main_window.py`, `tests/check_property_pages.py`

**Interfaces:**
- Consumes: Task 1 headers; Task 2 `description`; Task 3 `AzElMaskPage`, `ground_height_lines`.
- Produces: `EmitterForm` groups `"basic"` (no range ring), `"range"`, `"description"`, and `description_edit`; `marker_fields()` includes `"description"` (stripped); `build_emitter_properties_window(..., parent=None, get_terrain=lambda: None, get_mask=lambda: None)`; `MainWindow._applied_az_el_mask(marker_id) -> AzElMask | None`. Facility/Ship/Marine paths: `("Basic","Position"), ("Basic","AzElMask"), ("Basic","Description"), ("Attachments",), ("2D Graphics","Range"), ("3D Graphics","Model")`. Aircraft: `("Basic","Definition"), ("Basic","Route"), ("Basic","Description"), ("Attachments",), ("2D Graphics","Range"), ("3D Graphics","Model")`.

- [ ] **Step 1: Apply the patch**

The patch (`$SCRATCH/ddraft/patches/task4.patch`):

```diff
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index 97c9e427..32126b5f 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -3487,8 +3487,21 @@ class MainWindow(QMainWindow):
             marker, model_path, self._make_attachments_page(marker.id), self._apply_marker_fields,
             self._on_platform_library_requested,
             self._emitters_panel.open_control_dialog_for_marker, self,
+            get_terrain=self._get_elevation_grid,
+            get_mask=lambda: self._applied_az_el_mask(marker.id),
         )
 
+    def _applied_az_el_mask(self, marker_id: int) -> AzElMask | None:
+        """The AzElMask page's mask: the one line of sight uses for the
+        marker as stored now (so after an Apply it is rebuilt from the new
+        position). None if the marker is gone or no terrain library can
+        be loaded."""
+        marker = self._marker_by_id(marker_id)
+        elevation_grid = self._get_elevation_grid()
+        if marker is None or elevation_grid is None:
+            return None
+        return self._get_az_el_mask(marker, elevation_grid)
+
     def _apply_marker_fields(self, marker_id: int, fields: dict) -> None:
         """Properties window Apply for one marker: stores the fields, drops
         the emitter's cached Az-El mask (its position or mast height may
diff --git a/fgcore/gui/widgets/add_emitter_dialog.py b/fgcore/gui/widgets/add_emitter_dialog.py
index 1e41b277..a5cfe0f6 100644
--- a/fgcore/gui/widgets/add_emitter_dialog.py
+++ b/fgcore/gui/widgets/add_emitter_dialog.py
@@ -20,7 +20,7 @@ from fgcore.mapping.models import MarkerKind
 
 __all__ = ["AddEmitterDialog", "DEFAULT_EMITTER_RANGE_KM", "DEFAULT_EMITTER_MAST_HEIGHT_M"]
 
-_LEFT_GROUPS = (("basic", "Basic"), ("radar", "Radar"), ("eoir", "EOIR"))
+_LEFT_GROUPS = (("basic", "Basic"), ("range", "Range Ring"), ("radar", "Radar"), ("eoir", "EOIR"))
 _RIGHT_GROUPS = (
     ("mode", "Radar - Mode"), ("antenna", "Radar - Antenna"),
     ("transmitter", "Radar - Transmitter"), ("receiver", "Radar - Receiver"),
diff --git a/fgcore/gui/widgets/emitter_form.py b/fgcore/gui/widgets/emitter_form.py
index 6cee0642..93ec4fe5 100644
--- a/fgcore/gui/widgets/emitter_form.py
+++ b/fgcore/gui/widgets/emitter_form.py
@@ -30,7 +30,7 @@ fields drive the dBm link budget (docs/superpowers/specs/2026-11-11-dbm-
 radar-link-budget-design.md)."""
 
 from PySide6.QtCore import QObject, Signal
-from PySide6.QtWidgets import QComboBox, QLineEdit, QWidget
+from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QWidget
 
 from fgcore.attachments.model import RF_FIELD_NAMES, RadarSettings
 from fgcore.gui.widgets.attachment_forms import FALLBACK_RF_PRESET_NAME, RadarForm, form_widget, make_spin, select_data
@@ -99,6 +99,9 @@ class EmitterForm(QObject):
             0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M,
             "Antenna/mast height above ground - used for real line-of-sight calculations.",
         )
+        self.description_edit = QPlainTextEdit()
+        self.description_edit.setPlaceholderText("Optional notes about this object")
+        self.description_edit.setMinimumHeight(120)
         self.eoir_sensor_combo = QComboBox()
         self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
         for preset_name in EOIR_SENSOR_PRESETS:
@@ -119,6 +122,7 @@ class EmitterForm(QObject):
         self._groups = self._build_groups()
 
         self.name_edit.textChanged.connect(self._emit_changed)
+        self.description_edit.textChanged.connect(self._emit_changed)
         self.eoir_sensor_combo.currentIndexChanged.connect(self._emit_changed)
         spins = [self.range_spin, self.mast_height_spin]
         spins += [s for s in (self.lat_spin, self.lon_spin, self.heading_spin) if s is not None]
@@ -144,10 +148,20 @@ class EmitterForm(QObject):
             form.addRow("Longitude:", self.lon_spin)
         if self.heading_spin is not None:
             form.addRow("Heading (°):", self.heading_spin)
-        form.addRow("Detection range ring (km):", self.range_spin)
         form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
         groups["basic"] = widget
 
+        # The range ring is a 2D Graphics > Range page of its own in the
+        # Properties window (sub-project D), and the Add Emitter dialog's
+        # "Range Ring" box.
+        widget, form = form_widget()
+        form.addRow("Detection range ring (km):", self.range_spin)
+        groups["range"] = widget
+
+        widget, form = form_widget()
+        form.addRow("Description:", self.description_edit)
+        groups["description"] = widget
+
         for name in ("radar", "mode", "antenna", "transmitter", "receiver"):
             groups[name] = self.radar_form.group(name)
 
@@ -205,7 +219,8 @@ class EmitterForm(QObject):
 
     def set_from_marker(self, marker: MapMarker) -> None:
         """Shows an existing emitter's Basic values (Properties window):
-        name, latitude/longitude, heading, range ring and mast height. The
+        name, latitude/longitude, heading, range ring, mast height and
+        description. The
         radar and EOIR fields are not touched; they belong to the
         platform's attachments."""
         self._loading = True
@@ -217,6 +232,7 @@ class EmitterForm(QObject):
             if self.heading_spin is not None:
                 self.heading_spin.setValue(marker.facing_deg or 0.0)
             self.range_spin.setValue(marker.range_km or 0.0)
+            self.description_edit.setPlainText(marker.description)
             self.mast_height_spin.setValue(
                 marker.mast_height_agl_m if marker.mast_height_agl_m is not None else DEFAULT_EMITTER_MAST_HEIGHT_M
             )
@@ -225,7 +241,8 @@ class EmitterForm(QObject):
 
     def marker_fields(self) -> dict:
         """The Basic page's values as MarkerStore.update_fields keyword
-        arguments: name, range ring, mast height, latitude/longitude (not
+        arguments: name, range ring, mast height, description,
+        latitude/longitude (not
         for an airborne emitter, whose position its route drives) and
         facing_deg (the heading, when the form has one). Radar and EOIR
         columns are not included, so applying Basic never overwrites them."""
@@ -233,6 +250,7 @@ class EmitterForm(QObject):
             "name": self.name() or self._kind.display_name,
             "range_km": self.range_km(),
             "mast_height_agl_m": self.mast_height_agl_m(),
+            "description": self.description_edit.toPlainText().strip(),
         }
         if self.heading_spin is not None:
             fields["facing_deg"] = self.heading_spin.value()
diff --git a/fgcore/gui/widgets/object_property_pages.py b/fgcore/gui/widgets/object_property_pages.py
index 98966f17..3f3ed415 100644
--- a/fgcore/gui/widgets/object_property_pages.py
+++ b/fgcore/gui/widgets/object_property_pages.py
@@ -1,14 +1,21 @@
 """Properties windows for scenario objects (docs/superpowers/specs/
 2026-12-06-stk-style-workspace-design.md, section 4):
 
-- Emitters (Aircraft, Facility, Ship, Marine craft): Basic (the basic
-  group of one EmitterForm, committed by one EmitterBinding), Attachments
-  (the platform's radars and sensors, each edited in its own Properties
-  window - see attachment_property_pages), Route/Pattern (airborne
-  only), 3D Model. Route/Pattern opens the aircraft's live flight-control dialog (routes
-  and patterns act immediately, so there is nothing to Apply). 3D Model
-  shows the model its kind uses, read-only, with a button to the Platform
-  Library where it is changed.
+- Emitters (Aircraft, Facility, Ship, Marine craft), in STK's groups
+  (sub-project D, docs/superpowers/specs/2026-12-14-stk-property-pages-
+  d-design.md section 2):
+  Basic > Position (Facility/Ship/Marine: name, position, heading, mast
+  height, and the ground and antenna height lines) or Basic > Definition
+  (Aircraft: the same fields, position read-only); Basic > AzElMask
+  (Facility/Ship/Marine: the terrain horizon chart); Basic > Route
+  (Aircraft: opens the live flight-control dialog; routes and patterns
+  act immediately, so there is nothing to Apply); Basic > Description;
+  Attachments (the platform's radars and sensors, each edited in its own
+  Properties window - see attachment_property_pages); 2D Graphics >
+  Range (the range ring); 3D Graphics > Model (the model its kind uses,
+  read-only, with a button to the Platform Library where it is changed).
+  Position/Definition, Description and Range show groups of one
+  EmitterForm, committed together by one EmitterBinding.
 - Map points (waypoint, destination, airport): one Basic page with the
   name editable and the position read-only (ruling 19 of the workspace
   plan: a waypoint is also in FlightGear's route, so it isn't moved from
@@ -25,6 +32,8 @@ from PySide6.QtWidgets import QFormLayout, QLabel, QLineEdit, QPushButton, QVBox
 from fgcore.gui.widgets.emitter_form import EmitterForm
 from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
 from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
+from fgcore.gui.widgets.terrain_widgets import AzElMaskPage, ground_height_lines
+from fgcore.los.engine import AzElMask
 from fgcore.mapping.models import MapMarker, MarkerKind
 
 ApplyFields = Callable[[int, dict], None]
@@ -80,29 +89,70 @@ def _button_page_body(text: str, button_text: str, on_click: Callable[[], None])
     return body
 
 
+def _position_body(form: EmitterForm, get_terrain: Callable[[], object]) -> QWidget:
+    """The Position page body: the form's basic group, then the ground
+    height and antenna height lines (ground_height_lines), refreshed
+    whenever a field changes so they follow the unapplied latitude,
+    longitude and mast height."""
+    body = QWidget()
+    layout = QVBoxLayout(body)
+    layout.setContentsMargins(0, 0, 0, 0)
+    layout.setSpacing(8)
+    ground_label = QLabel()
+    antenna_label = QLabel()
+    layout.addWidget(form.group("basic"))
+    layout.addWidget(ground_label)
+    layout.addWidget(antenna_label)
+    layout.addStretch(1)
+
+    def update() -> None:
+        ground, antenna = ground_height_lines(get_terrain(), form.lat(), form.lon(), form.mast_height_agl_m())
+        ground_label.setText(ground)
+        antenna_label.setText(antenna)
+
+    form.changed.connect(update)
+    update()
+    body.ground_label = ground_label
+    body.antenna_label = antenna_label
+    return body
+
+
 def build_emitter_properties_window(
     marker: MapMarker, model_path: str, attachments_page: QWidget, on_apply: ApplyFields,
     on_open_platform_library: Callable[[], None], on_open_flight_control: Callable[[int], None], parent=None,
+    get_terrain: Callable[[], object] = lambda: None, get_mask: Callable[[], AzElMask | None] = lambda: None,
 ) -> PropertiesWindow:
+    """get_terrain returns the line-of-sight terrain library (or None)
+    for the Position page's height lines; get_mask returns the platform's
+    applied AzElMask for the AzElMask page. Both are only used for a
+    Facility, Ship or Marine craft (an aircraft has no fixed site)."""
     form = EmitterForm(marker.kind, show_position=True)
     binding = EmitterBinding(form, marker, on_apply)
-    pages = [
-        PropertyPage(("Basic",), form.group("basic"), binding),
-        PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on this platform. "
-                     "Add and Remove take effect at once; each one has its own Properties window."),
-    ]
-    if marker.kind is MarkerKind.EMITTER_AIRBORNE:
+    airborne = marker.kind is MarkerKind.EMITTER_AIRBORNE
+    if airborne:
+        pages = [PropertyPage(("Basic", "Definition"), form.group("basic"), binding)]
         pages.append(PropertyPage(
-            ("Route/Pattern",),
+            ("Basic", "Route"),
             _button_page_body(
                 "This aircraft's route, pattern, speed and altitude are set in its flight-control window.",
                 "Open Flight Control...", lambda: on_open_flight_control(marker.id),
             ),
             note="Route and pattern commands take effect immediately.",
         ))
+    else:
+        pages = [
+            PropertyPage(("Basic", "Position"), _position_body(form, get_terrain), binding),
+            PropertyPage(("Basic", "AzElMask"), AzElMaskPage(get_mask)),
+        ]
+    pages += [
+        PropertyPage(("Basic", "Description"), form.group("description"), binding),
+        PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on this platform. "
+                     "Add and Remove take effect at once; each one has its own Properties window."),
+        PropertyPage(("2D Graphics", "Range"), form.group("range"), binding),
+    ]
     model_text = model_path or "(none - this kind is shown on the map only)"
     pages.append(PropertyPage(
-        ("3D Model",),
+        ("3D Graphics", "Model"),
         _button_page_body(
             f"FlightGear model for every {marker.kind.display_name}:\n{model_text}\n\n"
             "Models are assigned per kind in the Platform Library.",
diff --git a/tests/check_property_pages.py b/tests/check_property_pages.py
index 1a4f2564..c38e2c83 100644
--- a/tests/check_property_pages.py
+++ b/tests/check_property_pages.py
@@ -198,4 +198,92 @@ page.show()
 assert page.plot.profile == [] and "No mask" in page.plot.message, "refreshed on every show"
 page.close()
 
+
+# -- 4. Emitter Properties trees, Position lines, Description and MainWindow --
+
+from PySide6.QtWidgets import QMessageBox, QWidget  # noqa: E402
+
+from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog  # noqa: E402
+from fgcore.gui.widgets.object_property_pages import build_emitter_properties_window  # noqa: E402
+
+for _name in ("information", "warning", "critical"):
+    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
+QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
+
+
+def _noop(*_args):
+    return None
+
+
+ground_paths = [("Basic", "Position"), ("Basic", "AzElMask"), ("Basic", "Description"), ("Attachments",),
+                ("2D Graphics", "Range"), ("3D Graphics", "Model")]
+for kind in (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_SHIP, MarkerKind.EMITTER_MARINE):
+    w = build_emitter_properties_window(MapMarker(kind, "E", 13.0, 77.5, id=5), "m.ac", QWidget(), _noop, _noop, _noop)
+    assert w.page_paths() == ground_paths, (kind, w.page_paths())
+    w.reject()
+air = build_emitter_properties_window(
+    MapMarker(MarkerKind.EMITTER_AIRBORNE, "A", 13.0, 77.5, id=6), "", QWidget(), _noop, _noop, _noop)
+assert air.page_paths() == [("Basic", "Definition"), ("Basic", "Route"), ("Basic", "Description"),
+                            ("Attachments",), ("2D Graphics", "Range"), ("3D Graphics", "Model")]
+air.reject()
+
+applied = []
+site = MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.0, 77.5, range_km=40.0, mast_height_agl_m=15.0,
+                 description="old", id=7)
+w = build_emitter_properties_window(site, "m.ac", QWidget(), lambda mid, fields: applied.append((mid, fields)),
+                                    _noop, _noop, get_terrain=_Terrain, get_mask=lambda: ridge)
+w.show()
+w.select_page(("Basic",))
+assert w.current_page_path() == ("Basic", "Position"), "Rename's ('Basic',) lands on the name field"
+position_body = w._pages[0]._scroll.widget()
+assert position_body.ground_label.text() == "Ground height: 800.0 m (DTED)"
+form = w._pages[0].binding._form
+form.lat_spin.setValue(15.0)
+assert position_body.ground_label.text().startswith("Ground height: no terrain data"), "follows unapplied edits"
+assert position_body.antenna_label.text() == "Antenna height: 15.0 m above sea level"
+assert form.description_edit.toPlainText() == "old"
+form.description_edit.setPlainText("  SA-6 battery, seen 12 Dec  ")
+form.range_spin.setValue(60.0)
+assert w.apply()
+assert applied[-1][0] == 7 and applied[-1][1]["description"] == "SA-6 battery, seen 12 Dec"
+assert applied[-1][1]["range_km"] == 60.0 and applied[-1][1]["lat"] == 15.0
+w.select_page(("Basic", "AzElMask"))
+assert w._pages[1]._scroll.widget().plot.profile == ridge.horizon_profile()
+w.reject()
+
+dialog = AddEmitterDialog(MarkerKind.EMITTER_STATIC)
+assert dialog.form.group("range").window() is dialog, "the Add Emitter dialog still shows the range ring"
+dialog.form.range_spin.setValue(33.0)
+assert dialog.range_km() == 33.0
+dialog.reject()
+
+import fgcore.gui.main_window as mw  # noqa: E402
+
+main = mw.MainWindow(db_path=str(Path(temp_dir.name) / "main.sqlite3"))
+main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
+marker_id = [m for m in main._marker_store.load_all() if m.kind.is_emitter][0].id
+main._on_object_properties_requested(marker_id)
+win = main._properties_windows.window(("marker", marker_id))
+assert win.page_paths() == ground_paths
+win.select_page(("Basic", "AzElMask"))
+mask_page = win._pages[1]._scroll.widget()
+assert mask_page.plot.profile and mask_page.plot.profile == main._applied_az_el_mask(marker_id).horizon_profile()
+win._pages[0].binding._form.description_edit.setPlainText("Battery notes")
+assert win.apply()
+assert main._marker_by_id(marker_id).description == "Battery notes"
+win.reject()
+
+data = main._build_scenario_data()
+saved = [e for e in data["emitters"] if e["name"] == "SAM 1"][0]
+assert saved["description"] == "Battery notes" and validate_scenario_dict(data) == []
+main._on_emitter_added(13.3, 77.8, MarkerKind.EMITTER_SHIP, "Ship 2", None, 10.0, None, None, None, None, None)
+assert "description" not in [e for e in main._build_scenario_data()["emitters"] if e["name"] == "Ship 2"][0], \
+    "no description key when there are no notes"
+main._clear_scenario_objects()
+assert main._populate_scenario(data)
+reloaded = [m for m in main._marker_store.load_all() if m.name == "SAM 1"]
+assert len(reloaded) == 1 and reloaded[0].description == "Battery notes", "a description survives save and load"
+main._set_scenario_modified(False)
+main.close()
+
 print("PROPERTY_PAGES_OK")
```

```bash
git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/task4.patch"
git diff
```

- [ ] **Step 2: Red, then green**

`git stash push -- fgcore`, run `python tests/check_property_pages.py` (expected: an `AssertionError` listing the old paths `[('Basic',), ('Attachments',), ('3D Model',)]`), `git stash pop`, run again. Expected: `PROPERTY_PAGES_OK`.

Then copy in and run (then delete) the updated `$SCRATCH/ddraft/old_verifies/verify_emitter_form_t11.py`, `$SCRATCH/ddraft/old_verifies/verify_properties_window_t12a.py`, `$SCRATCH/ddraft/old_verifies/verify_attachment_properties_c1t8.py`, and `$SCRATCH/verify_insert_attachments_c1t10.py`. Expected: `ALL_CHECKS_PASSED` each.

- [ ] **Step 3: Commit**

```bash
git add fgcore/gui/widgets/emitter_form.py fgcore/gui/widgets/add_emitter_dialog.py fgcore/gui/widgets/object_property_pages.py fgcore/gui/main_window.py tests/check_property_pages.py
git commit -m "feat(properties): STK-style emitter pages: Position, AzElMask, Description, Range, Model

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Scenario and SUT trees, Terrain and Global Attributes pages

Spec sections 2, 4.1 and 4.2.

**Files:**
- Modify: `fgcore/gui/widgets/scenario_forms.py`, `fgcore/gui/widgets/scenario_property_pages.py`, `fgcore/gui/widgets/map_panel.py`, `fgcore/gui/main_window.py`, `tests/check_property_pages.py`

**Interfaces:**
- Consumes: Task 1 headers and `error_page`.
- Produces: `ScenarioBasicForm.group("description" | "time")`; `TerrainSourcesPage(get_library, reload, on_import, on_download)` (`table`, `summary`, `skipped`, `refill()`); `GlobalAttributesPage(toggles)` (`boxes` by label); `MapPanel.display_toggles() -> list[tuple[str, QCheckBox]]`; `build_scenario_properties_window(..., parent=None, terrain=None, map_toggles=())`. Scenario paths: `("Basic","Time"), ("Basic","Terrain"), ("Basic","Description"), ("2D Graphics","Global Attributes"), ("3D Graphics","Models"), ("Environment",), ("FlightGear",)`. SUT: `("Basic","Start Position"), ("Basic","Route"), ("Signature",), ("Attachments",)`.

- [ ] **Step 1: Apply the patch**

The patch (`$SCRATCH/ddraft/patches/task5.patch`):

```diff
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index 32126b5f..da7c1fb9 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -3464,7 +3464,7 @@ class MainWindow(QMainWindow):
             self.open_sut_properties()
             return
         if object_id == SUT_ROUTE_OBJECT_ID:
-            self.open_sut_properties(page=("Route",))
+            self.open_sut_properties(page=("Basic", "Route"))
             return
         if object_id < 1:
             return
@@ -7552,8 +7552,9 @@ class MainWindow(QMainWindow):
     def _on_platform_library_requested(self) -> None:
         """Tools > Platform Library, the emitter 3D Model page's button and
         the emitter setup controls' Platform Library button: the Scenario
-        Properties window at its Platform Library page."""
-        self.open_scenario_properties(page=("Platform Library",))
+        Properties window at its 3D Graphics > Models page (the Platform
+        Library)."""
+        self.open_scenario_properties(page=("3D Graphics", "Models"))
 
     def _apply_platform_profiles(self, profiles: list) -> None:
         """Platform Library page Apply: saves every profile. Profiles are
@@ -7579,6 +7580,12 @@ class MainWindow(QMainWindow):
             self._platform_profile_store.list_profiles(), self._apply_platform_profiles,
             self._environment_panel, [self._flightgear_launcher_panel, self._emitters_panel.setup_widget()],
             self._hosted_widget_holder, self,
+            terrain=(self._get_elevation_grid, self._reload_terrain, self._on_import_dted_requested,
+                     self._on_download_scenery_requested),
+            map_toggles=self._map_panel.display_toggles() + [
+                ("Sensor coverage (radar sectors and sensor fields of view)", self._show_coverage_action),
+                ("Comm links", self._show_comm_links_action),
+            ],
         ), page)
 
     def open_sut_properties(self, page: tuple[str, ...] | None = None) -> None:
diff --git a/fgcore/gui/widgets/map_panel.py b/fgcore/gui/widgets/map_panel.py
index 3a1080a9..65ca85c7 100644
--- a/fgcore/gui/widgets/map_panel.py
+++ b/fgcore/gui/widgets/map_panel.py
@@ -483,6 +483,17 @@ class MapPanel(QWidget):
 
     # -- state sync (called by MainWindow after any add/remove) ------------------
 
+    def display_toggles(self) -> list[tuple[str, QCheckBox]]:
+        """The map's Show checkboxes with plain labels, for Scenario
+        Properties > 2D Graphics > Global Attributes, which mirrors them."""
+        return [
+            ("SUT aircraft and trail", self._show_aircraft_check),
+            ("Emitter trails", self._show_emitter_trails_check),
+            ("Points on map (waypoints, destinations, airports)", self._show_markers_check),
+            ("Planned patterns", self._show_patterns_check),
+            ("Replay", self._show_replay_check),
+        ]
+
     def set_markers(self, markers: list[MapMarker]) -> None:
         self.map_view.set_markers(markers)
 
diff --git a/fgcore/gui/widgets/scenario_forms.py b/fgcore/gui/widgets/scenario_forms.py
index 9b8c738e..1e782ec4 100644
--- a/fgcore/gui/widgets/scenario_forms.py
+++ b/fgcore/gui/widgets/scenario_forms.py
@@ -96,8 +96,14 @@ def _with_error(field: QWidget, error_label: QLabel) -> QWidget:
 
 class ScenarioBasicForm(QWidget):
     """Name, description, folder and UTC start/stop. show_folder=False
-    hides the folder row (the Properties window's Basic page: an open
-    scenario's folder is its file's folder, changed only by Save As)."""
+    hides the folder row (the Properties window: an open scenario's
+    folder is its file's folder, changed only by Save As).
+
+    The fields sit in two groups, stacked in this widget: group("description")
+    (name, description, folder) and group("time") (start, stop). The
+    Scenario Properties window puts each group on its own page (Basic >
+    Description, Basic > Time); the New Scenario wizard shows the form
+    whole."""
 
     changed = Signal()
 
@@ -123,7 +129,8 @@ class ScenarioBasicForm(QWidget):
         folder_layout.addWidget(self.folder_edit, stretch=1)
         folder_layout.addWidget(browse_button)
 
-        form = QFormLayout(self)
+        self._groups = {name: QWidget() for name in ("description", "time")}
+        form = QFormLayout(self._groups["description"])
         form.setContentsMargins(0, 0, 0, 0)
         form.setSpacing(8)
         form.addRow("Name:", _with_error(self.name_edit, self._error_labels["name"]))
@@ -136,8 +143,16 @@ class ScenarioBasicForm(QWidget):
             # as __init__ returns and set_values would hit a deleted widget.
             folder_row.setParent(self)
             folder_row.hide()
+        form = QFormLayout(self._groups["time"])
+        form.setContentsMargins(0, 0, 0, 0)
+        form.setSpacing(8)
         form.addRow("Start (UTC):", self.start_edit)
         form.addRow("Stop (UTC):", _with_error(self.stop_edit, self._error_labels["stop_utc"]))
+        layout = QVBoxLayout(self)
+        layout.setContentsMargins(0, 0, 0, 0)
+        layout.setSpacing(8)
+        layout.addWidget(self._groups["description"])
+        layout.addWidget(self._groups["time"])
 
         self.name_edit.textChanged.connect(self.changed)
         self.description_edit.textChanged.connect(self.changed)
@@ -145,6 +160,11 @@ class ScenarioBasicForm(QWidget):
         self.start_edit.dateTimeChanged.connect(self.changed)
         self.stop_edit.dateTimeChanged.connect(self.changed)
 
+    def group(self, name: str) -> QWidget:
+        """The "description" or "time" group widget (see the class
+        docstring). Adding it to another layout moves it out of this form."""
+        return self._groups[name]
+
     def _on_browse_folder(self) -> None:
         """Lets the user pick the scenario folder in a directory chooser."""
         path = QFileDialog.getExistingDirectory(self, "Choose the scenario folder", self.folder_edit.text())
diff --git a/fgcore/gui/widgets/scenario_property_pages.py b/fgcore/gui/widgets/scenario_property_pages.py
index 680fc61c..02c8c1a8 100644
--- a/fgcore/gui/widgets/scenario_property_pages.py
+++ b/fgcore/gui/widgets/scenario_property_pages.py
@@ -1,11 +1,18 @@
 """Scenario and SUT Properties windows (docs/superpowers/specs/2026-12-06-
 stk-style-workspace-design.md, section 4).
 
-Scenario: Basic (ScenarioBasicForm without the folder row), Environment
-(the Fuel & Weather panel, live), Platform Library (PlatformLibraryForm),
-FlightGear (the FlightGear launcher panel and the emitter setup controls,
-live). SUT: Basic (StartPositionForm: aircraft and start position),
-Signature (SutSignatureForm, live), Route (the Route Manager, live).
+Both trees follow STK's groups (sub-project D, docs/superpowers/specs/
+2026-12-14-stk-property-pages-d-design.md section 2).
+
+Scenario: Basic > Time and Basic > Description (the two groups of one
+ScenarioBasicForm without the folder row, one binding), Basic > Terrain
+(TerrainSourcesPage: the DTED tiles line of sight uses), 2D Graphics >
+Global Attributes (GlobalAttributesPage: the map display switches,
+live), 3D Graphics > Models (PlatformLibraryForm), Environment (the Fuel &
+Weather panel, live), FlightGear (the FlightGear launcher panel and the
+emitter setup controls, live). SUT: Basic > Start Position
+(StartPositionForm: aircraft and start position), Basic > Route (the
+Route Manager, live), Signature (SutSignatureForm, live), Attachments.
 
 Live pages host panels MainWindow owns (HostedWidgetPage) whose changes
 already take effect immediately; they have nothing to Apply. The two Basic
@@ -16,13 +23,17 @@ plan). A changed start position or start time is used the next time the
 scenario starts or is reset to its start; it doesn't move the aircraft
 now."""
 
+from pathlib import Path
 from typing import Callable
 
-from PySide6.QtWidgets import QWidget
+from PySide6.QtWidgets import (
+    QCheckBox, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
+)
 
 from fgcore.gui.widgets.platform_library_form import PlatformLibraryForm
 from fgcore.gui.widgets.properties_window import EditBinding, HostedWidgetPage, PropertiesWindow, PropertyPage
 from fgcore.gui.widgets.scenario_forms import AirportChoice, ScenarioBasicForm, StartPositionForm
+from fgcore.los.dted import DEFAULT_DTED_FOLDER, level_name
 from fgcore.mapping.scenario_info import ScenarioInfo, validate_scenario_info
 from fgcore.platform_models.platform_profiles import PlatformProfile
 
@@ -30,6 +41,8 @@ GetInfo = Callable[[], ScenarioInfo]
 ApplyInfo = Callable[[ScenarioInfo], None]
 
 _BASIC_ERROR_KEYS = ("name", "stop_utc")
+# The page each Basic error is shown on (EditBinding.error_page).
+_BASIC_ERROR_PAGES = {"name": ("Basic", "Description"), "stop_utc": ("Basic", "Time")}
 _START_ERROR_KEYS = ("airport", "start_point", "altitude_ft", "speed_kt", "heading_deg")
 _LIVE_NOTE = "Changes on this page take effect immediately."
 
@@ -38,10 +51,13 @@ class _InfoFormBinding(EditBinding):
     """Applies one of the two scenario forms (both have set_values,
     apply_to, show_errors and changed) to the current ScenarioInfo."""
 
-    def __init__(self, form, error_keys: tuple[str, ...], get_info: GetInfo, on_apply: ApplyInfo, parent=None):
+    def __init__(self, form, error_keys: tuple[str, ...], get_info: GetInfo, on_apply: ApplyInfo, parent=None,
+                 error_pages: dict[str, tuple[str, ...]] | None = None):
         super().__init__(parent)
         self._form = form
         self._error_keys = error_keys
+        # error key -> the page that field is on, when the form spans pages.
+        self._error_pages = error_pages or {}
         self._get_info = get_info
         self._on_apply = on_apply
         # True once Apply has shown errors: from then on every edit
@@ -62,6 +78,14 @@ class _InfoFormBinding(EditBinding):
         errors = validate_scenario_info(self._form.apply_to(self._get_info()))
         return {key: message for key, message in errors.items() if key in self._error_keys}
 
+    def error_page(self, errors: dict[str, str]) -> tuple[str, ...] | None:
+        """The page of the first error (in error_keys order) whose field
+        is on a known page, else None (the binding's first page)."""
+        for key in self._error_keys:
+            if key in errors and key in self._error_pages:
+                return self._error_pages[key]
+        return None
+
     def show_errors(self, errors: dict[str, str]) -> None:
         if errors:
             self._errors_shown = True
@@ -118,26 +142,145 @@ class _PlatformLibraryBinding(EditBinding):
         self.set_dirty(False)
 
 
+class TerrainSourcesPage(QWidget):
+    """Scenario > Basic > Terrain (spec 4.1): one table row per DTED tile
+    the line-of-sight terrain library uses (File, Level, SW/NE corner,
+    post spacing in arc-seconds), the files it skipped with their reason,
+    a summary line, and Import DTED... / Download Region Scenery... /
+    Reload buttons. get_library() returns the library (None if it can't
+    be loaded); reload() makes MainWindow re-scan the folder; on_import
+    and on_download are MainWindow's Tools > Terrain handlers. The table
+    refills after Reload and Import."""
+
+    COLUMNS = ("File", "Level", "SW Latitude", "SW Longitude", "NE Latitude", "NE Longitude", "Spacing")
+
+    def __init__(self, get_library: Callable[[], object], reload: Callable[[], None],
+                 on_import: Callable[[], None], on_download: Callable[[], None], parent=None):
+        super().__init__(parent)
+        self._get_library = get_library
+        self._reload = reload
+        self.summary = QLabel()
+        self.summary.setWordWrap(True)
+        self.table = QTableWidget(0, len(self.COLUMNS))
+        self.table.setHorizontalHeaderLabels(self.COLUMNS)
+        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
+        self.table.setSelectionBehavior(QTableWidget.SelectRows)
+        self.table.verticalHeader().setVisible(False)
+        self.table.setMinimumHeight(220)
+        self.skipped = QLabel()
+        self.skipped.setWordWrap(True)
+        import_button = QPushButton("Import DTED...")
+        import_button.clicked.connect(lambda: (on_import(), self.refill()))
+        download_button = QPushButton("Download Region Scenery...")
+        download_button.clicked.connect(on_download)
+        reload_button = QPushButton("Reload")
+        reload_button.setToolTip("Re-scan the terrain folder for DTED files")
+        reload_button.clicked.connect(lambda: (self._reload(), self.refill()))
+        buttons = QHBoxLayout()
+        buttons.setSpacing(8)
+        for button in (import_button, download_button, reload_button):
+            buttons.addWidget(button)
+        buttons.addStretch(1)
+        layout = QVBoxLayout(self)
+        layout.setContentsMargins(0, 0, 0, 0)
+        layout.setSpacing(8)
+        layout.addWidget(self.summary)
+        layout.addWidget(self.table, stretch=1)
+        layout.addWidget(self.skipped)
+        layout.addLayout(buttons)
+        self.refill()
+
+    def refill(self) -> None:
+        library = self._get_library()
+        tiles = library.tiles if library is not None else []
+        skipped = library.skipped if library is not None else []
+        self.table.setRowCount(len(tiles))
+        for row, tile in enumerate(tiles):
+            cells = (
+                tile.path.name, level_name(tile), f"{tile.origin_lat:.4f}", f"{tile.origin_lon:.4f}",
+                f"{tile.max_lat:.4f}", f"{tile.max_lon:.4f}", f'{tile.spacing_deg * 3600:g}"',
+            )
+            for column, text in enumerate(cells):
+                item = QTableWidgetItem(text)
+                item.setToolTip(str(tile.path))
+                self.table.setItem(row, column, item)
+        self.table.resizeColumnsToContents()
+        if tiles:
+            self.summary.setText(
+                f"Line of sight, detection, RWR and coverage use {len(tiles)} DTED tile(s) from {DEFAULT_DTED_FOLDER}. "
+                "Outside them, the bundled Delhi patch is used, otherwise sea level."
+            )
+        else:
+            self.summary.setText(
+                f"No DTED tiles found in {DEFAULT_DTED_FOLDER}: line of sight treats the ground as sea level "
+                "everywhere except the bundled Delhi patch. Use Import DTED... to add tiles."
+            )
+        self.skipped.setText(
+            "Skipped:\n" + "\n".join(f"{Path(path).name}: {reason}" for path, reason in skipped) if skipped else ""
+        )
+        self.skipped.setVisible(bool(skipped))
+
+
+class GlobalAttributesPage(QWidget):
+    """Scenario > 2D Graphics > Global Attributes (spec 4.2): one checkbox
+    per map display switch, mirrored both ways with the control that
+    already owns it (a map panel QCheckBox or a View menu QAction; both
+    have isChecked, setChecked and toggled). toggles is [(label,
+    control), ...]. The page's connections from each control end with
+    the page, because the receiving checkbox is deleted with it."""
+
+    def __init__(self, toggles: list[tuple[str, object]], parent=None):
+        super().__init__(parent)
+        self.boxes: dict[str, QCheckBox] = {}
+        layout = QVBoxLayout(self)
+        layout.setContentsMargins(0, 0, 0, 0)
+        layout.setSpacing(8)
+        layout.addWidget(QLabel("Show on the 2D map:"))
+        for label, control in toggles:
+            box = QCheckBox(label)
+            box.setChecked(control.isChecked())
+            box.toggled.connect(control.setChecked)
+            control.toggled.connect(box.setChecked)
+            self.boxes[label] = box
+            layout.addWidget(box)
+        layout.addStretch(1)
+
+
 def build_scenario_properties_window(
     get_info: GetInfo, on_apply_info: ApplyInfo, profiles: list[PlatformProfile],
     on_apply_profiles: Callable[[list[PlatformProfile]], None], environment_widget: QWidget,
     flightgear_widgets: list[QWidget], holder: QWidget, parent=None,
+    terrain: tuple[Callable[[], object], Callable[[], None], Callable[[], None], Callable[[], None]] | None = None,
+    map_toggles: list[tuple[str, object]] = (),
 ) -> PropertiesWindow:
+    """terrain is (get_library, reload, on_import, on_download) for the
+    Terrain page (TerrainSourcesPage); None shows an empty table.
+    map_toggles is the Global Attributes page's [(label, control), ...]."""
     basic_form = ScenarioBasicForm(show_folder=False)
-    basic = _InfoFormBinding(basic_form, _BASIC_ERROR_KEYS, get_info, on_apply_info)
+    basic = _InfoFormBinding(basic_form, _BASIC_ERROR_KEYS, get_info, on_apply_info,
+                             error_pages=_BASIC_ERROR_PAGES)
     library_form = PlatformLibraryForm(profiles)
     library = _PlatformLibraryBinding(library_form, profiles, on_apply_profiles)
+    if terrain is None:
+        terrain = (lambda: None, lambda: None, lambda: None, lambda: None)
 
     def title() -> str:
         return f"{get_info().name} - Scenario Properties"
 
     window = PropertiesWindow(title(), [
-        PropertyPage(("Basic",), basic_form, basic),
+        PropertyPage(("Basic", "Time"), basic_form.group("time"), basic,
+                     note="A changed start time is used when the scenario starts or is reset to its start."),
+        PropertyPage(("Basic", "Terrain"), TerrainSourcesPage(*terrain),
+                     note="The terrain line of sight, detection, RWR and coverage use."),
+        PropertyPage(("Basic", "Description"), basic_form.group("description"), basic),
+        PropertyPage(("2D Graphics", "Global Attributes"), GlobalAttributesPage(list(map_toggles)), note=_LIVE_NOTE),
+        PropertyPage(("3D Graphics", "Models"), library_form, library),
         HostedWidgetPage(("Environment",), [environment_widget], holder, note=_LIVE_NOTE),
-        PropertyPage(("Platform Library",), library_form, library),
         HostedWidgetPage(("FlightGear",), flightgear_widgets, holder, note=_LIVE_NOTE),
     ], parent, title_for=title)
     basic.setParent(window)
+    basic_form.setParent(window)
+    basic_form.hide()
     library.setParent(window)
     return window
 
@@ -151,13 +294,13 @@ def build_sut_properties_window(
     start = _InfoFormBinding(start_form, _START_ERROR_KEYS, get_info, on_apply_info)
     window = PropertiesWindow("SUT Properties", [
         PropertyPage(
-            ("Basic",), start_form, start,
+            ("Basic", "Start Position"), start_form, start,
             note="The start position is used when the scenario starts or is reset to its start.",
         ),
+        HostedWidgetPage(("Basic", "Route"), [route_widget], holder, note=_LIVE_NOTE),
         HostedWidgetPage(("Signature",), [signature_widget], holder, note=_LIVE_NOTE),
         PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on the SUT. "
                      "Add and Remove take effect at once; each one has its own Properties window."),
-        HostedWidgetPage(("Route",), [route_widget], holder, note=_LIVE_NOTE),
     ], parent)
     start.setParent(window)
     return window
diff --git a/tests/check_property_pages.py b/tests/check_property_pages.py
index c38e2c83..7573a65e 100644
--- a/tests/check_property_pages.py
+++ b/tests/check_property_pages.py
@@ -286,4 +286,100 @@ assert len(reloaded) == 1 and reloaded[0].description == "Battery notes", "a des
 main._set_scenario_modified(False)
 main.close()
 
+
+# -- 5. Scenario and SUT trees, Terrain and Global Attributes (spec 4.1, 4.2) -
+
+from types import SimpleNamespace  # noqa: E402
+
+from PySide6.QtGui import QAction  # noqa: E402
+from PySide6.QtWidgets import QCheckBox, QPushButton  # noqa: E402
+
+from fgcore.gui.widgets.scenario_property_pages import GlobalAttributesPage, TerrainSourcesPage  # noqa: E402
+
+
+def _tile(name, lat, lon, step):
+    return SimpleNamespace(path=Path("dted") / name, origin_lat=lat, origin_lon=lon, max_lat=lat + 1,
+                           max_lon=lon + 1, lat_step=step, lon_step=step, spacing_deg=step)
+
+
+libraries = [SimpleNamespace(tiles=[_tile("n12.dt2", 12.0, 77.0, 1 / 3600), _tile("n13.dt1", 13.0, 77.0, 3 / 3600)],
+                             skipped=[(Path("bad.dt2"), "not a DTED file")])]
+calls = []
+terrain_page = TerrainSourcesPage(lambda: libraries[0], lambda: calls.append("reload"),
+                                  lambda: calls.append("import"), lambda: calls.append("download"))
+assert terrain_page.table.rowCount() == 2
+assert [terrain_page.table.item(0, c).text() for c in range(7)] == [
+    "n12.dt2", "Level 2", "12.0000", "77.0000", "13.0000", "78.0000", '1"']
+assert terrain_page.table.item(1, 1).text() == "Level 1" and terrain_page.table.item(1, 6).text() == '3"'
+assert "2 DTED tile(s)" in terrain_page.summary.text()
+assert "bad.dt2: not a DTED file" in terrain_page.skipped.text()
+libraries[0] = None
+for button_text, call in (("Reload", "reload"), ("Import DTED...", "import"), ("Download Region Scenery...", "download")):
+    next(b for b in terrain_page.findChildren(QPushButton) if b.text() == button_text).click()
+    assert calls[-1] == call
+assert calls == ["reload", "import", "download"]
+assert terrain_page.table.rowCount() == 0 and "No DTED tiles" in terrain_page.summary.text(), "refilled"
+
+map_box = QCheckBox("map")
+map_box.setChecked(True)
+view_action = QAction("view")
+view_action.setCheckable(True)
+attributes = GlobalAttributesPage([("Trails", map_box), ("Coverage", view_action)])
+assert attributes.boxes["Trails"].isChecked() and not attributes.boxes["Coverage"].isChecked()
+attributes.boxes["Trails"].setChecked(False)
+assert not map_box.isChecked(), "the page drives the map control"
+view_action.setChecked(True)
+assert attributes.boxes["Coverage"].isChecked(), "the menu action drives the page"
+attributes.deleteLater()
+app.processEvents()
+from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
+
+QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
+map_box.setChecked(True)
+view_action.setChecked(False)  # no crash once the page is gone
+
+main = mw.MainWindow(db_path=str(Path(temp_dir.name) / "main2.sqlite3"))
+from fgcore.mapping.scenario_info import ScenarioInfo  # noqa: E402
+
+main._scenario_info = ScenarioInfo(name="Run 1", folder=temp_dir.name)
+main.open_scenario_properties()
+scenario_window = main._properties_windows.window("scenario")
+assert scenario_window.page_paths() == [
+    ("Basic", "Time"), ("Basic", "Terrain"), ("Basic", "Description"), ("2D Graphics", "Global Attributes"),
+    ("3D Graphics", "Models"), ("Environment",), ("FlightGear",)]
+main._on_platform_library_requested()
+assert scenario_window.current_page_path() == ("3D Graphics", "Models")
+main.open_scenario_properties(page=("FlightGear",))
+assert scenario_window.current_page_path() == ("FlightGear",)
+
+attributes = scenario_window._pages[3]._scroll.widget()
+assert len(attributes.boxes) == 7
+trail_box = attributes.boxes["SUT aircraft and trail"]
+trail_box.setChecked(False)
+assert not main._map_panel.map_view._show_aircraft_trail, "the page switches the map layer"
+main._show_coverage_action.setChecked(False)
+assert not attributes.boxes["Sensor coverage (radar sectors and sensor fields of view)"].isChecked()
+main._show_coverage_action.setChecked(True)
+
+basic_form = scenario_window._pages[0].binding._form
+basic_form.name_edit.setText("")
+scenario_window.select_page(("FlightGear",))
+assert not scenario_window.apply()
+assert scenario_window.current_page_path() == ("Basic", "Description"), "a name error opens Description"
+basic_form.name_edit.setText("Run 2")
+basic_form.stop_edit.setDateTime(basic_form.start_edit.dateTime())
+assert not scenario_window.apply()
+assert scenario_window.current_page_path() == ("Basic", "Time"), "a stop-time error opens Time"
+scenario_window.reject()
+app.processEvents()
+
+main.open_sut_properties()
+sut_window = main._properties_windows.window("sut")
+assert sut_window.page_paths() == [("Basic", "Start Position"), ("Basic", "Route"), ("Signature",), ("Attachments",)]
+main._on_object_properties_requested(mw.SUT_ROUTE_OBJECT_ID)
+assert sut_window.current_page_path() == ("Basic", "Route")
+sut_window.reject()
+main._set_scenario_modified(False)
+main.close()
+
 print("PROPERTY_PAGES_OK")
```

```bash
git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/task5.patch"
git diff
```

- [ ] **Step 2: Red, then green**

`git stash push -- fgcore`, run `python tests/check_property_pages.py` (expected: `ImportError: cannot import name 'GlobalAttributesPage'`), `git stash pop`, run again. Expected: `PROPERTY_PAGES_OK`.

Then copy in and run (then delete) the updated `$SCRATCH/ddraft/old_verifies/verify_scenario_sut_properties_t12b.py` and `$SCRATCH/verify_workspace_smoke_t16.py`. Expected: `ALL_CHECKS_PASSED` each.

- [ ] **Step 3: Commit**

```bash
git add fgcore/gui/widgets/scenario_forms.py fgcore/gui/widgets/scenario_property_pages.py fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py tests/check_property_pages.py
git commit -m "feat(properties): STK-style scenario and SUT pages: Time, Terrain, Description, Global Attributes, Models

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Docs, live checklist, progress log and the full regression

Spec sections 6 and 7.

**Files:**
- Create: `certification/code_walkthrough/property_pages.md`, `docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md`
- Modify: `certification/code_walkthrough/INDEX.md`, `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`

**Interfaces:**
- Consumes: everything above. The docs must match the code as committed: if review fixes changed anything, fix the matching sentence here.

- [ ] **Step 1: Apply the docs patch**

The patch (`$SCRATCH/ddraft/patches/task6.patch`):

```diff
diff --git a/certification/code_walkthrough/INDEX.md b/certification/code_walkthrough/INDEX.md
index a557a69b..7770c3f8 100644
--- a/certification/code_walkthrough/INDEX.md
+++ b/certification/code_walkthrough/INDEX.md
@@ -33,5 +33,6 @@ This folder contains one Code Walkthrough Record per in-scope source file, each
 | `fgcore/comms/modulation.py` | [comms_modulation.md](comms_modulation.md) | 101 | Bit error rate of eleven modulations (Gray-coded AWGN formulas from Sklar and Proakis, Q(x) from `math.erfc`), the required Eb/N0 by 80-step bisection over -10 to 60 dB, and the signal bandwidth; two known simplifications carry `ponytail:` comments (coding gain as a flat shift of the uncoded curve, bandwidth as rules of thumb), M-PSK and M-QAM are nearest-neighbour approximations clamped at 0.5, and `tests/check_comms_physics.py` checks every table value to 0.02 dB. |
 | `fgcore/comms/link_budget.py`, `links.py`, `report.py` | [comms_link_budget.md](comms_link_budget.md) | 629 | Communication link budget: noise temperature (Pozar), G/T, C/N0, Eb/N0, status and margin, Auto and named transmitter pairing, hop gains through C2's beam gain, bent-pipe and regenerative relays with loop and 8-hop limits, per-receiver error isolation in `result_for`, map lines and the Link Budget text; sector and dangling antennas count as 0 dBi, only the arithmetic is checked in the repository (`links.py` and `report.py` rest on scratchpad verify scripts), and free space only. |
 | `fgcore/comms/jamming.py`, `esm.py` (and the C3b jamming paths in `links.py`, `attachment_detection.py`, `main_window.py`) | [comms_jamming.md](comms_jamming.md) | 282 | Noise jamming, interference and ESM receivers: J in a victim's band (overlap share of the ERP, free-space loss at the victim's frequency), S/(N+J), J/S and burn-through by 60-step bisection (checked against the closed form within 0.5%), comm J0 and I0 added to N0 per hop with "Down: jammed", ESM hits by sensitivity replacing an owner's RWR, the tick order (links and ESM before radars) and the map jam lines; noise jamming only, `system_losses_db` not applied to J, radar pulses not counted as comm interference. |
+| `fgcore/gui/widgets/terrain_widgets.py`, `properties_window.py`, `scenario_property_pages.py`, `object_property_pages.py` (and the sub-project D description field) | [property_pages.md](property_pages.md) | 1097 | STK-style Properties pages: group headers that select their first child, error-page routing, the scenario Terrain table and Global Attributes switches mirrored both ways, a fixed platform's ground and antenna height lines and AzElMask chart (the existing mask's last profile entry per azimuth, no new sampling), and the per-emitter description through the database migration and scenario files; the chart shows the applied position only, and only pages backed by existing data were built. |
 
-**Total lines reviewed:** 6,213 across 22 files, every one read and reviewed in full (no excerpting).
+**Total lines reviewed:** 7,310 across 26 files, every one read and reviewed in full (no excerpting).
diff --git a/certification/code_walkthrough/property_pages.md b/certification/code_walkthrough/property_pages.md
new file mode 100644
index 00000000..ab11c3bd
--- /dev/null
+++ b/certification/code_walkthrough/property_pages.md
@@ -0,0 +1,62 @@
+# Code Walkthrough: the STK-style Properties pages (sub-project D)
+
+**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
+**Lines of code (at time of writing):** 165 (`fgcore/gui/widgets/terrain_widgets.py`) + 404 (`properties_window.py`) + 306 (`scenario_property_pages.py`) + 222 (`object_property_pages.py`), plus the sub-project D additions to `fgcore/los/engine.py`, `fgcore/gui/widgets/emitter_form.py`, `scenario_forms.py`, `map_panel.py`, `add_emitter_dialog.py`, the marker description in `fgcore/mapping/models.py`, `marker_store.py`, `scenario.py`, `fgcore/flightlog/database.py` and `fgcore/gui/main_window.py`.
+**Requirements traced (if any):** None currently tagged — these GUI files have no `BASELINE_REQUIREMENTS.md` REQ-* entries. See `INDEX.md`'s scope-gap note.
+
+## 1. Purpose and Role
+
+The Properties windows were flat page lists. Sub-project D (design in `docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md`) groups them the way STK groups its object pages (Basic / 2D Graphics / 3D Graphics) and adds the STK pages FlightCore has real data for: the scenario's **Terrain** and **Global Attributes** pages, a fixed platform's **Position** height lines and **AzElMask** chart, and a **Description** and **Range** page on every emitter. No detection, line-of-sight or link maths changes: the AzElMask page reads the mask line of sight already builds.
+
+## 2. Walkthrough
+
+### 2.1 Group headers and error pages (`properties_window.py`)
+
+Each page has a path such as `("Basic", "Time")`. `PropertiesWindow.__init__` adds one tree item per page under `_group_item(path[:-1])`. `_group_item` returns the item for a path, creating a **header** item (page index `None`) for any path no page owns, recursively, so `("Basic",)` is made once and every Basic page nests under it. Headers are kept in `_items_by_path` like pages, so `select_page(("Basic",))` finds them.
+
+`_on_page_item_changed` shows the selected page's stack index. For a header (index `None`) it instead selects the header's first child that isn't hidden, which re-enters the handler for that child. This is how a click on "Basic", and every existing `select_page(("Basic",))` caller (Rename's redirect in `MainWindow._on_object_rename_requested`), lands on the page with the name field. `page_paths()` still lists pages only.
+
+`EditBinding.error_page(errors)` (default `None`) lets a binding whose fields span pages say where an error is. `apply()` asks the first invalid binding for its error page and falls back to the binding's first page when it returns `None` or a path the window doesn't have.
+
+### 2.2 Scenario and SUT trees (`scenario_property_pages.py`, `scenario_forms.py`)
+
+`ScenarioBasicForm` now lays its fields out in two group widgets, `group("description")` (name, description, folder) and `group("time")` (start, stop), stacked in the form. The New Scenario wizard still shows the form whole; the Scenario Properties window puts each group on its own page. Both pages share one `_InfoFormBinding`, whose new `error_pages` map (`_BASIC_ERROR_PAGES`) sends a `name` error to Basic > Description and a `stop_utc` error to Basic > Time. The emptied form widget is parented to the window and hidden so it lives as long as the binding that reads it.
+
+`TerrainSourcesPage` fills a read-only table from `get_library()`: one row per tile in `library.tiles` with the file name (full path in the tooltip), `level_name(tile)`, the south-west and north-east corners to 4 decimals and the post spacing in arc-seconds (`spacing_deg * 3600`). Skipped files are listed under it with their reason. Import calls MainWindow's Import DTED handler then refills; Reload calls `MainWindow._reload_terrain` (closes the library and clears the Az-El mask cache) then refills, which re-opens the library through `_get_elevation_grid`. Download only starts the download.
+
+`GlobalAttributesPage` takes `[(label, control), ...]`. For each control (a map panel `QCheckBox` from `MapPanel.display_toggles()` or a View menu `QAction`; both have `isChecked`, `setChecked` and `toggled`) it makes a checkbox, copies the state, and connects `box.toggled → control.setChecked` and `control.toggled → box.setChecked`. `setChecked` with an unchanged value emits nothing, so the pair doesn't loop. The second connection's receiver is the page's checkbox, so Qt drops it when the page is deleted (checked by toggling the controls after the page is gone in `tests/check_property_pages.py`).
+
+The SUT tree is a rename only: Basic > Start Position and Basic > Route. `MainWindow` opens the Route page at `("Basic", "Route")` from the Object Browser's SUT route row and the Platform Library at `("3D Graphics", "Models")`.
+
+### 2.3 Emitter trees (`object_property_pages.py`, `emitter_form.py`)
+
+`EmitterForm` builds three groups where it had one: `basic` (name, position, heading, mast height), `range` (the range ring) and `description` (a `QPlainTextEdit`). `set_from_marker` fills the description and `marker_fields` returns it stripped, so the existing `EmitterBinding` commits it with everything else. The Add Emitter dialog shows the `range` group in a "Range Ring" box; it never uses the description group.
+
+`build_emitter_properties_window` builds Basic > Position and Basic > AzElMask for a Facility, Ship or Marine craft, and Basic > Definition and Basic > Route for an aircraft (an aircraft's position comes from its route, so it has no site to show heights or a mask for). Every kind then gets Basic > Description, Attachments, 2D Graphics > Range and 3D Graphics > Model. Position, Definition, Description and Range share the one binding.
+
+`_position_body` puts the `basic` group above two labels and refreshes them from `ground_height_lines(get_terrain(), form.lat(), form.lon(), form.mast_height_agl_m())` on every `form.changed`, so they follow unapplied edits.
+
+### 2.4 Terrain widgets (`terrain_widgets.py`, `engine.py`)
+
+`ground_height_lines` uses the same rule as `MainWindow._get_az_el_mask`: the library's height where `has_coverage` is true, otherwise 0 m (sea level). The antenna line is ground plus mast.
+
+`AzElMask.horizon_profile()` returns `(i * AZIMUTH_STEP_DEG, profile[-1])` for each stored azimuth profile. Each profile entry is a running maximum of terrain elevation angles outward in 0.5 km steps, so the last entry is the highest angle out to `MAX_MASK_RANGE_KM` (50 km): the classic Az-El mask. No terrain is sampled again. Over smooth earth every azimuth shares one profile, and the value is the horizon dip of the antenna height over the 4/3 earth (about −0.088° for 10 m, checked in the test).
+
+`HorizonMaskPlot` draws azimuth 0–360 across and elevation up, scaled to the profile's range plus half a degree each side and always including 0°. The terrain under the curve is filled and the curve is closed at 360° with the 0° value. `AzElMaskPage.refresh` runs on every `showEvent` and asks `get_mask()`, which `MainWindow._applied_az_el_mask` answers with the cached mask for the marker as stored (the cache entry is dropped on Apply, so the next show rebuilds it from the new position). `mask_summary` names the highest and lowest angles with their azimuths and whether DTED was found at the site.
+
+### 2.5 The marker description (`models.py`, `database.py`, `marker_store.py`, `scenario.py`, `main_window.py`)
+
+`MapMarker.description: str = ""`. The `_migrate` step adds a nullable `description TEXT` column to `map_markers` when it is missing, so old and new databases both gain it; `MarkerStore.load_all` reads NULL as `""`. `insert_marker` writes it and `EDITABLE_MARKER_COLUMNS` allows Apply to update it.
+
+`MainWindow._build_scenario_data` writes `"description"` on an emitter only when it is not empty, so files without notes are unchanged. `validate_scenario_dict` accepts it when it is a string and reports `'description' must be a string if present` otherwise. `_populate_scenario` stores it after creating each emitter, on both the normal path and the pattern-flown path (which builds its own marker). Scenario files stay at schema version 4.
+
+## 3. Known limitations
+
+- The AzElMask chart shows the applied position only; the page says so.
+- Group headers have no page of their own (STK shows an empty page there).
+- Only pages backed by existing data were built (spec section 8 lists what was left out: Units, Constraints, Attitude, RF Environment and others).
+- Pattern-flown aircraft still lose their saved name on load (existing behaviour, unchanged here); their description is kept.
+
+## 4. Verification
+
+`tests/check_property_pages.py` (offscreen Qt, temporary databases) checks the header tree and first-child selection, error-page routing, every window's page paths per kind, the Position lines with and without terrain, the flat-earth horizon and a ridge mask, the AzElMask page refreshing on show, Global Attributes mirroring both ways and surviving the page's deletion, the Terrain table, buttons and refill, the description through MarkerStore, an old database's migration, the scenario validator and a real `MainWindow` save and reload. The scratch verify scripts from earlier sub-projects that open pages by their old paths were updated test-side.
diff --git a/docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md b/docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md
new file mode 100644
index 00000000..53cc7ba8
--- /dev/null
+++ b/docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md
@@ -0,0 +1,16 @@
+# Sub-project D live checklist: STK-style property pages
+
+Run in the real app with a scenario open. Tick each line; note anything that differs.
+
+1. **Scenario Properties** (Scenario menu): the tree shows Basic (Time, Terrain, Description), 2D Graphics (Global Attributes), 3D Graphics (Models), Environment, FlightGear. Clicking "Basic" shows Time.
+2. **Time / Description**: clear the name and press Apply: the Description page opens with the error under the name. Set Stop before Start: the Time page opens with the error.
+3. **Terrain**: the Karnataka DTED tiles are listed (about 39 rows, Level 2, 1" spacing). Reload keeps the list. Tools > Terrain > Terrain Status reports the same count.
+4. **Global Attributes**: untick "SUT aircraft and trail": the trail disappears from the map and the map's "Aircraft & Trail" box unticks. Tick View > Show Comm Links off: the page's "Comm links" box unticks.
+5. **3D Graphics > Models**: Tools > Platform Library... opens this page.
+6. **SUT Properties**: Basic (Start Position, Route), Signature, Attachments. The Object Browser's SUT Route row opens Basic > Route.
+7. **Facility at VOBG** (insert one near 13.20 N, 77.70 E): Position shows a ground height of roughly 880–900 m (DTED) and the antenna height = ground + mast. Change the latitude by 0.5° without applying: the ground line changes.
+8. **AzElMask**: the chart is not flat (hills raise it in some directions); the summary names the highest and lowest angles. Move the Facility, Apply, reopen the page: the chart changes.
+9. **Description**: type notes, OK, save the scenario, close it, reopen it: the notes are back.
+10. **2D Graphics > Range**: change the ring to 25 km, Apply: the map ring shrinks. The Add Emitter dialog (map right-click) shows a "Range Ring" box.
+11. **Aircraft emitter**: Basic shows Definition, Route, Description; no AzElMask page.
+12. **Rename** (F2) on an emitter with its Properties window open selects the Position/Definition page.
diff --git a/progress/HOW_TO_USE.md b/progress/HOW_TO_USE.md
index d24d8d7f..aa738571 100644
--- a/progress/HOW_TO_USE.md
+++ b/progress/HOW_TO_USE.md
@@ -215,7 +215,7 @@ between runs.
 ## Object Browser and Properties windows
 
 **The tree.** Top row: the scenario. Under it the **SUT** (your aircraft),
-which has a **Route** row (it opens SUT Properties > Route), then the
+which has a **Route** row (it opens SUT Properties > Basic > Route), then the
 groups **Aircraft**, **Facilities**, **Ships**, **Marine craft** and
 **Map points** (waypoints, destinations, airports). Each emitter has a
 **Radar** and an **EOIR** sensor child row. Each row shows the same icon its
@@ -232,15 +232,45 @@ click on empty map).
 
 **Properties windows** don't block the rest of the app: you can keep flying,
 move the map and open several at once. Each has a page tree on the left and
-the page on the right.
-- Emitter pages: **Basic**, **Radar** (with **Mode**, **Antenna**,
-  **Transmitter**, **Receiver** below it), **EOIR**, **Route/Pattern** (for
-  aircraft) and **3D Model**.
-- Scenario Properties (Scenario menu): **Basic**, **Environment**,
-  **Platform Library**, **FlightGear**.
-- SUT Properties (Scenario menu): **Basic**, **Signature**, **Route**.
+the page on the right, grouped the way STK groups them (**Basic**, **2D
+Graphics**, **3D Graphics**). Clicking a group name shows its first page.
+- Scenario Properties (Scenario menu): **Basic** > **Time** (start and stop),
+  **Terrain** and **Description** (name and notes); **2D Graphics** >
+  **Global Attributes**; **3D Graphics** > **Models** (the Platform
+  Library); **Environment**; **FlightGear**.
+- SUT Properties (Scenario menu): **Basic** > **Start Position** and
+  **Route**; **Signature**; **Attachments**.
+- Facility, Ship and Marine craft: **Basic** > **Position**, **AzElMask** and
+  **Description**; **Attachments**; **2D Graphics** > **Range**; **3D
+  Graphics** > **Model**.
+- Aircraft: **Basic** > **Definition**, **Route** and **Description**;
+  **Attachments**; **2D Graphics** > **Range**; **3D Graphics** > **Model**.
+- Radars, sensors, antennas, transmitters and receivers each have their own
+  window (see their sections below).
 - Map points (waypoint, destination, airport) have a small name-only window.
 
+**What the new pages show:**
+- **Terrain** lists every DTED tile line of sight uses (file, level, corners,
+  post spacing) and any file it skipped. **Import DTED...** and **Download
+  Region Scenery...** are the Tools > Terrain commands; **Reload** re-scans
+  the terrain folder.
+- **Global Attributes** has a tick box for each map layer (SUT aircraft and
+  trail, emitter trails, points on map, planned patterns, replay, sensor
+  coverage, comm links). They are the same switches as the map's Show boxes
+  and the View menu: change one and the other follows.
+- **Position** (Facility, Ship, Marine craft) shows the **ground height**
+  under the site from DTED (or says there is no terrain data, so sea level is
+  used) and the **antenna height above sea level** (ground plus mast). Both
+  follow your edits before you Apply.
+- **AzElMask** charts the terrain horizon around the antenna: for each
+  azimuth, the lowest elevation angle a target must be above to be seen past
+  the terrain within 50 km. It is the mask line of sight uses, so it shows
+  the applied position: Apply first after moving the platform. Under the
+  chart: the highest and lowest angles and their azimuths.
+- **Description** holds free-text notes. Notes are saved in the scenario file.
+- **Range** holds the detection range ring (it used to be on Basic). The Add
+  Emitter dialog shows it in a **Range Ring** box.
+
 Buttons are **OK**, **Cancel** and **Apply**. Closing the window with its X
 acts as Cancel. A field with a problem is outlined and explained underneath,
 and Apply is greyed out (with a tooltip saying why) until something changes.
@@ -759,7 +789,7 @@ data, not something you place or remove.)
 ## Live panels
 
 **Telemetry**, **Autopilot** and **Navigation** are docks, opened from **View**.
-The **Route Manager** is **Scenario > SUT Properties... > Route**.
+The **Route Manager** is **Scenario > SUT Properties... > Basic > Route**.
 
 ### Telemetry
 
@@ -884,7 +914,7 @@ under `/autopilot/route-manager/...`.
 
 Both are docks, opened from **View**. Airborne Emitter Setup moved to
 **Scenario Properties > FlightGear**, and the Platform Library to **Scenario
-Properties > Platform Library** (or **Tools > Platform Library...**). New
+Properties > 3D Graphics > Models** (or **Tools > Platform Library...**). New
 objects can also be added with **Insert > Insert Object...**.
 
 ### Emitters
diff --git a/progress/PROGRESS_LOG.md b/progress/PROGRESS_LOG.md
index 96651ead..f3888b0e 100644
--- a/progress/PROGRESS_LOG.md
+++ b/progress/PROGRESS_LOG.md
@@ -7,6 +7,26 @@ Link" through session 9; renamed to FlightCore in session 10.)
 
 ---
 
+## 2026-12-14 (session 116) - STK-style property pages (sub-project D of 5)
+
+Branch `feature/property-pages-d` (plan `docs/superpowers/plans/2026-12-14-stk-property-pages-d.md`, spec `docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md`), built task by task with a review after each. **The live checklist (`docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md`) has not been run yet.**
+
+**User ask (verbatim):** "continue with next sub porject compltete everything then push". D is the "STK-style Scenario/Aircraft/Facility property pages" from the session 110 split (the user's STK screenshots). The design calls were made without the user and are listed in the spec's section 8.
+
+**What was built:**
+- Properties windows grouped the STK way (Basic / 2D Graphics / 3D Graphics). A group name is a header: clicking it shows its first page, and `select_page(("Basic",))` still lands on the name field. A binding can name the page its error is on (`EditBinding.error_page`).
+- Scenario: Basic > Time, Terrain, Description; 2D Graphics > Global Attributes; 3D Graphics > Models (the Platform Library); Environment; FlightGear. **Terrain** lists the DTED tiles line of sight uses, with Import / Download / Reload. **Global Attributes** mirrors the map's Show boxes and the View menu's coverage and comm-link switches both ways.
+- SUT: Basic > Start Position, Route; Signature; Attachments.
+- Facility, Ship, Marine craft: Basic > Position (now with the ground height from DTED and the antenna height above sea level), AzElMask (a chart of the terrain horizon line of sight already uses, from the new `AzElMask.horizon_profile()`), Description; Attachments; 2D Graphics > Range; 3D Graphics > Model. Aircraft: Basic > Definition, Route, Description; the same lower pages.
+- A per-emitter **description**: `MapMarker.description`, a migrated `description` column, an optional `"description"` string on scenario emitters (written only when set; scenario files stay version 4).
+- The range ring moved to 2D Graphics > Range; the Add Emitter dialog shows it in a "Range Ring" box.
+
+No detection, line-of-sight or link maths changed: the C3b numbers baseline still matches exactly (REGRESSION_OK).
+
+Verify: new in-repo `tests/check_property_pages.py` (PROPERTY_PAGES_OK); every earlier scratch verify script, the two comms tests and the numbers regression pass. Four earlier scratch scripts asserted the old page paths or `marker_fields` keys (`verify_emitter_form_t11.py`, `verify_properties_window_t12a.py`, `verify_scenario_sut_properties_t12b.py`, `verify_attachment_properties_c1t8.py`); their updated copies only change those paths and keys.
+
+---
+
 ## 2026-12-14 (session 115) - Jamming, interference and ESM receivers (sub-project C3b of 5)
 
 Branch `feature/jamming-c3b` (plan `docs/superpowers/plans/2026-12-14-jamming-esm-c3b.md`, spec `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` section 4 and the C3b parts of sections 6 and 7), built task by task with a review after each. **Not yet merged. The live checklist (`docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md`) has not been run yet.** A Transmitter can now be a noise jammer and a Receiver an ESM receiver.
```

```bash
git apply --whitespace=nowarn "$SCRATCH/ddraft/patches/task6.patch"
git diff
```

Read every doc against the code as committed in Tasks 1 to 5 (page paths, function names, the description rules). If the log's top entry is already later than session 116, change the entry's date and session number to the next ones.

- [ ] **Step 2: Full regression**

From the worktree root, in bash:

```bash
for s in verify_comm_model_c3t2.py verify_links_c3t3.py verify_link_budget_report_c3t3.py verify_comm_storage_c3t4.py verify_comm_tick_c3t5.py verify_comm_results_c3t6.py verify_comm_forms_c3t7.py verify_comm_properties_c3t8.py verify_comm_insert_c3t9.py verify_link_budget_window_c3t10.py verify_attachment_model_c1t1.py verify_attachment_detection_c1t2.py verify_attachment_storage_c1t3.py verify_los_attachments_c1t4.py verify_scenario_v2_c1t5.py verify_results_tree_c1t6.py verify_attachment_forms_c1t7.py verify_browser_library_c1t9.py verify_insert_attachments_c1t10.py verify_wedges_library_c1t11.py verify_flat_fields_removed_c1t12.py verify_final_fixes_c1.py verify_antenna_model_c2t1.py verify_patterns_c2t2.py verify_scan_c2t3.py verify_pattern_files_c2t4.py verify_antenna_detection_c2t5.py verify_tick_antennas_c2t6.py verify_antenna_links_c2t7.py verify_antenna_form_c2t8.py verify_antenna_properties_c2t9.py verify_insert_antenna_c2t10.py verify_results_gain_c2t11.py verify_final_fixes_c2.py verify_workspace_smoke_t16.py; do cp "$SCRATCH/$s" . && echo "$s: $(python "$s" 2>&1 | tail -1)"; rm -f "$s"; done
for s in verify_jam_model_c3b2.py verify_radar_jamming_c3b3.py verify_comm_jamming_c3b4.py verify_esm_c3b5.py verify_tick_jamming_c3b6.py verify_results_c3b7.py verify_jam_forms_c3b8.py verify_jam_insert_c3b9.py verify_jam_report_c3b10.py; do cp "$SCRATCH/c3bdraft/$s" . && echo "$s: $(python "$s" 2>&1 | tail -1)"; rm -f "$s"; done
for s in verify_emitter_form_t11.py verify_properties_window_t12a.py verify_scenario_sut_properties_t12b.py verify_attachment_properties_c1t8.py; do cp "$SCRATCH/ddraft/old_verifies/$s" . && echo "$s: $(python "$s" 2>&1 | tail -1)"; rm -f "$s"; done
python tests/check_comms_physics.py
python tests/check_comms_links.py 2>&1 | tail -1
python tests/check_property_pages.py
cp "$SCRATCH/capture_baseline_c1.py" . && python capture_baseline_c1.py "$SCRATCH/d_after.json" | tail -1; rm -f capture_baseline_c1.py
python -c "import json,sys; a=json.load(open(sys.argv[1])); b=json.load(open(sys.argv[2])); assert a==b, 'NUMBERS CHANGED'; print('REGRESSION_OK')" "$SCRATCH/c3b_baseline.json" "$SCRATCH/d_after.json"
```

Expected:
- all 48 scripts print `ALL_CHECKS_PASSED`;
- then `COMMS_PHYSICS_OK`, `COMMS_LINKS_OK` (after intentional guard-test tracebacks), `PROPERTY_PAGES_OK`, `ALL_CHECKS_PASSED` (the capture) and `REGRESSION_OK`.

`verify_final_fixes_c1.py` prints "FAILED: []" before its last line; that is its normal output. `verify_insert_object_t15.py` already fails on master and is not in this list. Record every script's last line in your report.

- [ ] **Step 3: Graph and commit**

Run `graphify update .`. It has failed in several earlier sessions (a segfault, or a silent no-op). If it fails, say so in the report and carry on. Do not stage anything under `graphify-out/`.

```bash
git add certification/code_walkthrough/property_pages.md certification/code_walkthrough/INDEX.md progress/HOW_TO_USE.md progress/PROGRESS_LOG.md docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md
git commit -m "docs(properties): sub-project D walkthrough, user guide, live checklist, progress log

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
