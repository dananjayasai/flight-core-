# Code Walkthrough: `fgcore/gui/terrain_import_dialog.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 361 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 5.2 to 5.4. The Import Terrain dialog: one table row per picked file, the import's name, height unit and height offset, the coordinate-system field (shown only when a file needs one), the height-reference warning, and for a text file whose columns could not be guessed three column pickers over a preview.

**Inputs and outputs.** `TerrainImportDialog(entries, reference, parent, user_folder)`: `entries` are the converter's inspect entries (a text file's entry carries its `TextTable` under `"text"`), `reference` is the `(median, suggested offset)` pair of `terrain_import.reference_check`, a bare offset, a function of the unit (`"m"`/`"ft"`), or `None`, and `user_folder` is the `terrain_user` folder the import is built in. On success the dialog closes with `accept()` and `result_entry()` is the import entry for `TerrainEditController.add_import`. The caller owns the controller; the dialog never touches it.

## 2. Walkthrough

- `_ImportWorker` (25): a `QObject` that runs one import off the GUI thread. Signals `progress(fraction, text)`, `done(entry)`, `failed(message)`, `cancelled()`. `cancel` raises the flag that `finish_import` and `run_job` poll; `run` turns the job's outcome into one of the three signals.
- `TerrainImportDialog.__init__` (59) builds the table, the name/unit/offset fields, the coordinate-system field (placeholder `EPSG:32643, or a UTM zone like 43N`), the warning row with its "Use +x.x m offset" button, the pickers and the progress bar. `_fill_row` (167) shows name, format, area, spacing and height range, with a refusal in red. `_fill_pickers` (188) fills the pickers and preview from the first text file, hidden unless its columns could not all be guessed from its header.
- Height reference: `_setup_reference` (213) and `_refresh_reference` (224). The warning reads "These heights sit a median of +x.x m from the terrain already loaded where they overlap. That often means they are measured from the ellipsoid, not from mean sea level." Flipping metres/feet asks a function reference again. The button only fills the offset field when clicked; nothing is applied on its own.
- Coordinate system: `_text_projected` (240), `needs_srs` (254), `_usable` (261), `_update_fields` (269). The field is needed when a file has no coordinate system of its own and its numbers do not fit latitude/longitude (a file that fits is read as WGS84), or a text file's chosen columns are easting/northing. Import is enabled when something is usable and a needed coordinate system is typed.
- `result_entry` (280). `_start_import` (284): reads the text points when the file is text, then runs `finish_import` in the worker; a bad coordinate system text is shown in the status line. `_on_progress` (324), `_end_worker` (329), `_on_done` (337; keeps the entry and accepts), `_on_failed` (343; shows why in red and stays open), `_on_cancelled` (349), `reject` (354; while an import runs Cancel/Esc only asks it to stop and the dialog stays until it has).

## 3. Error handling

A failed import shows the reason in the status line and leaves the dialog open so the user can change the settings and try again; `finish_import` has already removed its temporary folder. A cancel ends the worker, shows that nothing was imported and re-enables the button. A coordinate system the converter cannot read comes back as the job's error text.

## 4. Known limitations

- One import per dialog: a text file is its own import, and several raster files in one dialog become one import with one unit and offset.
- The pickers and preview use the first text file only.
- The reference check compares against the DTED and imports loaded now; where nothing overlaps there is nothing to compare and no warning is shown.

## 5. Verification

`tests/check_terrain_import.py` (`TERRAIN_IMPORT_OK`), `check_dialog`: the table and fields for a mixed batch, the warning and the offset button in metres and feet, the coordinate-system field appearing only when needed, a refused file, the progress and result, cancel and failure paths (offscreen Qt).

## 6. Pros and cons

The strengths of this dialog's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The import runs in `_ImportWorker` (25) off the GUI thread and polls a cancel flag, so a long conversion keeps the window alive and Cancel or Esc stops it (`reject`, line 370).
- A failed import shows its reason in red and leaves the dialog open (`_on_failed`, line 359), so the user can change the settings and try again; `finish_import` has already removed its temporary folder.
- The height-reference warning (`_setup_reference`, `_refresh_reference`) tells the user when new heights sit a median of +x.x m from the terrain already loaded, a typical sign of ellipsoid heights. Its "Use +x.x m offset" button only fills the field and nothing is applied on its own. Since the E2 final fix wave a latitude/longitude text file gets the same check from up to 2,000 of its points (`terrain_text.sample_points`).
- The coordinate-system field appears only when a file needs one (`needs_srs`, `_usable`), so the common case (a file with its own coordinate system, or latitude/longitude) asks for nothing extra.
- A text file whose columns cannot be guessed shows three column pickers over a preview (`_fill_pickers`), so an odd file can still be imported without editing it.
- The dialog never touches the controller; it only returns `result_entry()`. `check_dialog` drives it directly: the file table, the reference warning and its unit switch, the coordinate-system field, the text pickers and a real import through the worker.

**Cons and limits**

- One import per dialog: a text file is its own import, and several raster files in one dialog become one import with one unit and offset.
- The pickers and preview use the first text file only.
- The reference check compares only against the DTED and imports loaded now; where nothing overlaps there is nothing to compare and no warning is shown.
- The warning is advice only: a user who ignores it can load ellipsoid heights that sit tens of metres off, and the dialog will accept them.
- Tests run offscreen Qt, so the real file picker and the look of the dialog are not covered. No check presses Cancel or shows a failed import in the dialog itself; cancel and failure clean-up are checked one level down (`check_cancel_and_leftovers`).
- An easting/northing text file gets no height-reference check, and a latitude/longitude one is sampled from the top of the file only, so a file whose later rows sit at another height is judged by its first 2,000 rows (both marked `ponytail:`).
