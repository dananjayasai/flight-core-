# Code Walkthrough: the STK-style Properties pages (sub-project D)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing, sub-project D):** 166 (`fgcore/gui/widgets/terrain_widgets.py`) + 412 (`properties_window.py`) + 306 (`scenario_property_pages.py`) + 228 (`object_property_pages.py`), plus the sub-project D additions to `fgcore/los/engine.py`, `fgcore/gui/widgets/emitter_form.py`, `scenario_forms.py`, `map_panel.py`, `add_emitter_dialog.py`, the marker description in `fgcore/mapping/models.py`, `marker_store.py`, `scenario.py`, `fgcore/flightlog/database.py` and `fgcore/gui/main_window.py`.
**Requirements traced (if any):** None currently tagged — these GUI files have no `BASELINE_REQUIREMENTS.md` REQ-* entries. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

The Properties windows were flat page lists. Sub-project D (design in `docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md`) groups them the way STK groups its object pages (Basic / 2D Graphics / 3D Graphics) and adds the STK pages FlightCore has real data for: the scenario's **Terrain** and **Global Attributes** pages, a fixed platform's **Position** height lines and **AzElMask** chart, and a **Description** and **Range** page on every emitter. No detection, line-of-sight or link maths changes: the AzElMask page reads the mask line of sight already builds.

## 2. Walkthrough

### 2.1 Group headers and error pages (`properties_window.py`)

Each page has a path such as `("Basic", "Time")`. `PropertiesWindow.__init__` adds one tree item per page under `_group_item(path[:-1])`. `_group_item` returns the item for a path, creating a **header** item (page index `None`) for any path no page owns, recursively, so `("Basic",)` is made once and every Basic page nests under it. Headers are kept in `_items_by_path` like pages, so `select_page(("Basic",))` finds them.

`_on_page_item_changed` shows the selected page's stack index. For a header (index `None`) it instead selects the header's first child that isn't hidden, which re-enters the handler for that child. This is how a click on "Basic", and every existing `select_page(("Basic",))` caller (Rename's redirect in `MainWindow._on_object_rename_requested`), lands on the page with the name field. `page_paths()` still lists pages only. Keyboard navigation: when the previous item is the one directly below the header (the user pressed Up from the group's first child), redirecting to the first child would trap them in the group, so the handler selects `itemAbove(header)` instead; a click from anywhere else still lands on the first child.

`EditBinding.error_page(errors)` (default `None`) lets a binding whose fields span pages say where an error is. `apply()` asks the first invalid binding for its error page and falls back to the binding's first page when it returns `None` or a path the window doesn't have.

### 2.2 Scenario and SUT trees (`scenario_property_pages.py`, `scenario_forms.py`)

`ScenarioBasicForm` now lays its fields out in two group widgets, `group("description")` (name, description, folder) and `group("time")` (start, stop), stacked in the form. The New Scenario wizard still shows the form whole; the Scenario Properties window puts each group on its own page. Both pages share one `_InfoFormBinding`, whose new `error_pages` map (`_BASIC_ERROR_PAGES`) sends a `name` error to Basic > Description and a `stop_utc` error to Basic > Time. The emptied form widget is parented to the window and hidden so it lives as long as the binding that reads it.

`TerrainSourcesPage` fills a read-only table from `get_library()`: one row per tile in `library.tiles` with the file name (full path in the tooltip), `level_name(tile)`, the south-west and north-east corners to 4 decimals and the post spacing in arc-seconds (`spacing_deg * 3600`). Skipped files are listed under it with their reason. Import calls MainWindow's Import DTED handler then refills; Reload calls `MainWindow._reload_terrain` (closes the library and clears the Az-El mask cache) then refills, which re-opens the library through `_get_elevation_grid`. Download only starts the download.

`GlobalAttributesPage` takes `[(label, control), ...]`. For each control (a map panel `QCheckBox` from `MapPanel.display_toggles()` or a View menu `QAction`; both have `isChecked`, `setChecked` and `toggled`) it makes a checkbox, copies the state, and connects `box.toggled → control.setChecked` and `control.toggled → box.setChecked`. `setChecked` with an unchanged value emits nothing, so the pair doesn't loop. The second connection's receiver is the page's checkbox, so Qt drops it when the page is deleted (checked by toggling the controls after the page is gone in `tests/check_property_pages.py`).

The SUT tree is a rename only: Basic > Start Position and Basic > Route. `MainWindow` opens the Route page at `("Basic", "Route")` from the Object Browser's SUT route row and the Platform Library at `("3D Graphics", "Models")`.

### 2.3 Emitter trees (`object_property_pages.py`, `emitter_form.py`)

`EmitterForm` builds three groups where it had one: `basic` (name, position, heading, mast height), `range` (the range ring) and `description` (a `QPlainTextEdit`). `set_from_marker` fills the description and `marker_fields` returns it stripped, so the existing `EmitterBinding` commits it with everything else. The Add Emitter dialog shows the `range` group in a "Range Ring" box; it never uses the description group.

`build_emitter_properties_window` builds Basic > Position and Basic > AzElMask for a Facility, Ship or Marine craft, and Basic > Definition and Basic > Route for an aircraft (an aircraft's position comes from its route, so it has no site to show heights or a mask for). Every kind then gets Basic > Description, Attachments, 2D Graphics > Range and 3D Graphics > Model. Position, Definition, Description and Range share the one binding.

`_position_body` puts the `basic` group above two labels and refreshes them from `ground_height_lines(get_terrain(), form.lat(), form.lon(), form.mast_height_agl_m())` on every `form.changed`, so they follow unapplied edits.

### 2.4 Terrain widgets (`terrain_widgets.py`, `engine.py`)

`ground_height_lines` uses the same rule as `MainWindow._get_az_el_mask`: the library's height where `has_coverage` is true, otherwise 0 m (sea level). The antenna line is ground plus mast.

`AzElMask.horizon_profile()` returns `(i * AZIMUTH_STEP_DEG, profile[-1])` for each stored azimuth profile. Each profile entry is a running maximum of terrain elevation angles outward in 0.5 km steps, so the last entry is the highest angle out to `MAX_MASK_RANGE_KM` (50 km): the classic Az-El mask. No terrain is sampled again. Over smooth earth every azimuth shares one profile, and the value is the horizon dip of the antenna height over the 4/3 earth (about −0.088° for 10 m, checked in the test).

`HorizonMaskPlot` draws azimuth 0–360 across and elevation up, scaled to the profile's range plus half a degree each side and always including 0°. The terrain under the curve is filled and the curve is closed at 360° with the 0° value. `AzElMaskPage.refresh` runs on every `showEvent`, and `build_emitter_properties_window` also calls it from `binding.changed` when the page is visible and the binding is clean (just applied; `EmitterBinding.apply` calls `on_apply`, which drops the cached mask, before `set_dirty(False)` emits), so Apply pressed on the AzElMask page itself redraws the chart. When `get_mask()` returns None the page says the terrain library is unavailable or the platform was deleted. Otherwise it asks `get_mask()`, which `MainWindow._applied_az_el_mask` answers with the cached mask for the marker as stored (the cache entry is dropped on Apply, so the next show rebuilds it from the new position). `mask_summary` names the highest and lowest angles with their azimuths and whether DTED was found at the site.

### 2.5 The marker description (`models.py`, `database.py`, `marker_store.py`, `scenario.py`, `main_window.py`)

`MapMarker.description: str = ""`. The `_migrate` step adds a nullable `description TEXT` column to `map_markers` when it is missing, so old and new databases both gain it; `MarkerStore.load_all` reads NULL as `""`. `insert_marker` writes it and `EDITABLE_MARKER_COLUMNS` allows Apply to update it.

`MainWindow._build_scenario_data` writes `"description"` on an emitter only when it is not empty, so files without notes are unchanged. `validate_scenario_dict` accepts it when it is a string and reports `'description' must be a string if present` otherwise. `_populate_scenario` stores it after creating each emitter, on both the normal path and the pattern-flown path (which builds its own marker). Scenario files stay at schema version 4.

## 3. Known limitations

- The AzElMask chart shows the applied position only; the page says so.
- Group headers have no page of their own (STK shows an empty page there).
- Only pages backed by existing data were built (spec section 8 lists what was left out: Units, Constraints, Attitude, RF Environment and others).
- ~~Pattern-flown aircraft still lose their saved name on load~~: fixed in the bug-fix update below (name, range ring and mast height are restored).

## 4. Verification

`tests/check_property_pages.py` (offscreen Qt, temporary databases) checks the header tree, first-child selection and Up past a header, the chart refreshing after Apply, error-page routing, every window's page paths per kind, the Position lines with and without terrain, the flat-earth horizon and a ridge mask, the AzElMask page refreshing on show, Global Attributes mirroring both ways and surviving the page's deletion, the Terrain table, buttons and refill, the description through MarkerStore, an old database's migration, the scenario validator and a real `MainWindow` save and reload. The scratch verify scripts from earlier sub-projects that open pages by their old paths were updated test-side.

## E3 update (terrain and body masking): what changed in the pages and their storage

Counted as E3 additions in the `INDEX.md` row: `terrain_widgets.py` +25, `object_property_pages.py` +68, `models.py` +2, `database.py` +58, `marker_store.py` +15, `scenario.py` +9.

- **AzElMask page (`terrain_widgets.py` line 130, `refresh` line 167)** shows the background builder's status line and a "building" placeholder; the chart note now says the mask runs to the radio horizon of a 20 km target (about 600 km) instead of 50 km. `horizon_profile()` is now 720 points. Detail in `gui_body_mask_page.md` 2.6.
- **3D viewshed box (`object_property_pages.py`, `ViewshedForm` line 45)** on ground and sea emitters, committed by `EmitterBinding` (line 93); `AzElMaskPage` is built with the form (line 249). Detail in `gui_body_mask_page.md` 2.7.
- **Storage.** `MapMarker.viewshed` (`models.py` line 82); `map_markers.viewshed TEXT` (`database.py` line 282, JSON text, NULL = off) read and written by `marker_store.py` (lines 49, 59, 77) and validated in scenario files (`scenario.py` line 199: `on` bool, `mode` sut/msl/agl, `height_m` 0 to 30000). `attachments.body_mask TEXT` is described in `los_body_mask.md` 2.11.
- **Findings:** the viewshed column migration splits the `facing_deg` / `sector_width_deg` pair in `database.py` (deferred note). `check_body_mask.py` opens a pre-E3 database, also from two threads at once.

## Bug-fix update (Properties windows bug hunt A-I, branch fix/bugs-a)

Nine confirmed bugs fixed; regressions in `tests/check_properties_bugfixes.py` (`PROPERTIES_BUGFIXES_OK`, offscreen, temporary database).

- **Scenario/SUT Basic Apply writes only what was changed in the window (A, B, G; `scenario_property_pages.py`).** `_InfoFormBinding._load()` fills the form and keeps `form.apply_to(info)` as a baseline (it carries the form's rounding). `_result()` = `_merge_changes(get_info(), baseline, form.apply_to(baseline))`: a field (and, inside `StartPosition`, a sub-field) is taken from the form only where it differs from the baseline, so Extend 1 h's stop time, a Save As name and a start point stored with more precision than the form shows are kept. A field the scenario has as `None` (an airborne start with no point) still takes the form's filled-in value, as before. Validation checks the same merged result; Apply and Cancel refill the form from the stored scenario. `MainWindow._refresh_scenario_window()` (called by `_on_stop_time_extend` and `save_scenario_as`) refills the open Scenario window's clean pages and rebuilds its title via the new `PropertiesWindow.refresh_title()`.
- **Apply validates only edited pages (F; `properties_window.py` `apply`).** A clean binding isn't committed, so it isn't validated either (its messages are cleared). A model file moved away on an untouched Models page no longer blocks a Description edit; an edited Models page is still checked in full.
- **Emitter Apply writes only what was changed in the window (D and review I1/I2; `object_property_pages.py` `EmitterBinding`, `emitter_form.py` `EmitterForm`).** `EmitterBinding` keeps `_baseline = form.marker_fields()`, the form's own (rounded) reading of the marker, taken in `__init__`, `apply` and `revert`; `update_position` replaces the baseline's `lat`/`lon`/`facing_deg` with the form's reading of the moved marker. `apply` writes a key only when its form value differs from the baseline or its spin is in `EmitterForm.touched()`. `EmitterForm` adds a spin's `marker_fields` key to `_touched` when its value changes outside loading (`valueChanged`) or when the user types in it (`lineEdit().textEdited`, which fires even if the typed value equals the shown one); `set_from_marker` and `clear_touched` (called by `apply`) empty it, and `set_position` drops `lat`/`lon`/`facing_deg` from it. So an untouched field keeps its stored value exactly: a map-click latitude/longitude with more decimals than the 6-decimal spins, a 3D turn's 123.4567 heading on the 1-decimal spin, and an unset (`None`) heading or mast height that the form shows as 0 degrees / `DEFAULT_EMITTER_MAST_HEIGHT_M`. A Description-only Apply therefore no longer moves the emitter or drops its horizon mask (`_apply_marker_fields` compares exact values). A deliberate edit to heading 0 or mast 10 m on an unset marker (changed away and back, or retyped) is touched, so it is stored.
- **Pattern-flown aircraft keep their name, range ring and mast height (C; `main_window.py` `_populate_scenario`).** The pattern branch writes the saved `name`, `range_km` and `mast_height_agl_m` onto the marker `_on_pattern_start_requested` creates, then refreshes the markers.
- **Body Mask preset can be picked again after painting (E; `body_mask_page.py` `_on_painted`).** See `gui_body_mask_page.md` 2.4.
- **Terrain change refreshes every open emitter window (H; `main_window.py` `_on_terrain_changed`).** It loops over the new `PropertiesWindowManager.windows()` instead of only the selected marker's window.
- **Model page follows a Platform Library Apply (I).** `build_emitter_properties_window` accepts `model_path` as a string or a function; the window's `refresh_model_text()` re-reads it into the 3D Graphics > Model label. `MainWindow` passes `lambda: self._emitter_model_path(kind)` and `_apply_platform_profiles` calls `refresh_model_text()` on every open window that has it.

## 5. Pros and cons

The strengths of the Properties pages design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `_group_item` creates header items recursively, so any page path such as `("Basic", "Time")` nests under its group. `_on_page_item_changed` sends a header selection to its first visible child, so `select_page(("Basic",))` and its existing callers (such as Rename's redirect) still land on the page with the name field.
- Keyboard navigation is handled: pressing Up from a group's first child selects the item above the header instead of trapping the user in the group.
- `EditBinding.error_page` and the `error_pages` map send a validation error to the page that holds the bad field, so Apply on a multi-page form does not leave the user hunting for it.
- The Global Attributes checkboxes mirror the map panel and View menu both ways without looping (`setChecked` with an unchanged value emits nothing), and the connection is dropped when the page is deleted, which a test checks.
- `ground_height_lines` uses the same rule as `MainWindow._get_az_el_mask` (library height where `has_coverage` is true, else 0 m), and `horizon_profile()` reads the mask line of sight already builds, so the pages cannot disagree with detection and no detection maths changes.
- The marker description is backward compatible: `_migrate` adds a nullable column, `MarkerStore.load_all` reads NULL as `""`, scenario files carry `"description"` only when it is not empty, and the schema stays at version 4.
- The Terrain page lists every tile with level, corners and spacing, and lists skipped files with their reason, so a user can see what the terrain library actually loaded.
- The Scenario and SUT Basic bindings write back only fields changed in the window, so an open window can't undo Extend 1 h or a Save As rename, nor round untouched start values; Apply validates only edited pages, so a stale value on another page doesn't block an edit.

**Cons and limits**

- The AzElMask chart shows the applied position only, not unapplied edits; the page says so.
- Group headers have no page of their own (STK shows an empty page there), and a click on one works by selecting its first visible child through a re-entrant call of the page-changed handler.
- Only pages backed by existing data were built; Units, Constraints, Attitude, RF Environment and others from STK are left out (spec section 8).
- An edited Scenario/SUT field is still written at the form's precision (5-decimal latitude, whole feet); only untouched fields keep extra precision.
- A new marker field touches many files (`models.py`, `database.py`, `marker_store.py`, `scenario.py`, `main_window.py`), so adding another one means edits in every layer.
- The E3 viewshed column migration splits the `facing_deg` / `sector_width_deg` pair in `database.py` (a deferred note).
- The tests run offscreen with temporary databases, so the real look and keyboard feel of the pages are not covered by them.
