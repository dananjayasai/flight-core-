# Code Walkthrough: `fgcore/gui/widgets/terrain_editor_panel.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 682 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 7.1, plan ruling 10. The Terrain Editor dock's contents. Top to bottom: a tool row (Select, a Shape button with a menu for Hill, Ridge, Berm, Pit and Flat pad, Area, Brush, Point, then Undo and Redo); a tree of the terrain imports and elevation edits in three groups (Imports, Everywhere, This scenario) with a check box per row; the Settings form of the selected row, or the starting values of the active drawing tool; the "Save new edits to" choice; and a status line.

**Inputs and outputs.** `TerrainEditorPanel(controller, terrain_source)`; `terrain_source()` returns the composed terrain (or `None`) for the DTED tile count and the Point tool's ground height. The panel never changes the lists itself: every change goes through `TerrainEditController` and the tree and form are rebuilt from its `lists_changed` signal. Outputs are the signals `tool_changed(tool)` and `zoom_requested((west, south, east, north))` and the getters `tool()` and `tool_values()`, which the 2D overlay and the 3D tools read.

## 2. Walkthrough

- Constants: `TOOLS` (select, hill, ridge, berm, pit, pad, area, brush, point), `_SHAPES`, `_GROUPS`, `_RED` (the invalid-field style), `_BRUSH_FRACTION = 0.5` (the starting strength of a smooth or flatten brush).
- Construction: `__init__` (47) builds the widgets; `_default_values` (125) gives each tool its starting values from `terrain_edits.FIELDS` (an area also gets an operation, a brush an operation and a flatten level); `_build_tool_row` (136) makes one exclusive button group, and Ctrl+Z / Ctrl+Y act on the terrain edits while focus is anywhere in the panel.
- Tool state: `tool` (187), `set_tool` (191; a drawing tool drops the selection so Settings show its starting values, and emits `tool_changed` only when the tool changed), `tool_values` (211), `point_height_at` (215; the Point tool remembers the ground height at a click), `set_mask_progress` (224; "Masks rebuilding (done of total)"), `_on_status` / `_show_status` (231, 236), `_on_save_to` (240).
- The tree: `_on_lists_changed` (247), `showEvent` (251) and `_refresh_tiles` (256; the grey "DTED tiles in use: N" line, read only when shown because it can load the DTED library), `_rebuild` (263; keeps the selection and scroll position), `_row` (303), `_on_selection` / `_apply_selection` (309, 318; deferred so the tree is never rebuilt inside its own click handler), `_on_item_changed` / `_apply_enabled` (332, 344; the check box change is deferred out of `itemChanged` and an edit deleted since the tick is quietly skipped), `context_menu_for` (353; Rename, Move up, Move down, Zoom to, Delete (an import: Remove) and, for an edit, Move to the other place), `_rename`, `_remove_import` (asks first, because the import's copied files are deleted, spec 5.4), `_entry`, `_zoom`, `_read_import` (428; files, bounds and spacing read from the file headers and cached).
- The Settings form: `_show_settings` (448; rebuilds only when the form's key changed), `_refresh_in_place` (487; shows stored values without rebuilding so focus stays), `_spin` (499; a wide-range spin box so a typed out-of-range value reaches the validator, shows red with the message as a tooltip, applies on `editingFinished`), `_fill_edit` (523), `_stored` (571), `_same` (578), `_flatten` (586; area operation "set" at `controller.level_inside`), `_combo` (595), `_fill_import` (603; read-only facts), `_fill_tool` (622), `_update_tool_width` (666), `_set_operation` (675; resets the brush strength to suit the operation: metres for raise/lower, a fraction for smooth/flatten).

## 3. Error handling

A change the controller refuses (a `ValueError` listing problems) turns the field red with the message as its tooltip and leaves the stored edit unchanged. A terrain.json save failure stays in the status line. A missing import file greys its row. The check-box and selection handlers defer their work, so deleting the row being clicked cannot free an item Qt is still using (the crash fixed in Task 9).

## 4. Known limitations

- The panel is one widget for both views: the 2D overlay and the 3D tools read its tool and starting values, so a tool picked in the panel is the tool in both views at once.
- The DTED tile count counts the base library only, not imports.

## 5. Verification

`tests/check_terrain_editor_ui.py` (`TERRAIN_EDITOR_UI_OK`), `check_panel`: tools and starting values, the tree groups, check boxes, context menu actions, red fields clearing on a good change, Flatten, the form kept between changes, save-failure status, mask progress; run offscreen. `tests/check_terrain_panel_stress.py` (`TERRAIN_PANEL_STRESS_OK`) ticks, selects and deletes rows repeatedly to catch the use-after-free crash.
