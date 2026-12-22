# Code Walkthrough: `fgcore/los/terrain_store.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 118 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 3.2, plan ruling 9. `terrain_user/terrain.json` holds the terrain imports list and the "Everywhere" edits. This module (not in the spec's file list; added so the Qt controller stays small) reads and writes that one file. The "This scenario" edits are not here: they live in the scenario file (schema 5, `terrain_edits`).

**Inputs and outputs.** `TerrainStore(folder)`; `load()` returns `(imports, everywhere_edits, problem)`; `save(imports, edits)` writes `{"version": 1, "imports": [...], "edits": [...], "delete_later": [...]}`.

## 2. Walkthrough

- `STORE_VERSION = 1` and `ID_PATTERN` (`[A-Za-z0-9_-]{1,64}`, line 22): an import id is also a folder name under `imports/`, so `"."`, `".."` and anything with a separator are refused. This closed a real finding of the Task 6 review (a hand-edited id of `".."` could have made `remove_import` delete `terrain_user/`).
- `_is_number` (27): a real finite number (booleans, NaN and infinity are not).
- `validate_import(entry, prefix)` (32): every error in one import entry (`id`, `name`, `enabled`, `files` as plain file names, `sources`, `unit` m or ft, `offset_m` a number). File names must be plain names, so an entry can never point outside `imports/<id>/`.
- `TerrainStore` (60): `delete_later` holds import folders the controller could not delete (Windows refuses while a file is mapped); `load` (69) fills it and `save` (110) writes it back.
  - `load`: a missing file gives empty lists and no problem. An unreadable file, a wrong version or the wrong shape is renamed `terrain.json.bad` (so the user can recover it) and gives empty lists and a one-line problem for the status line. One bad import or edit entry is dropped with a logged reason (edits are checked with `terrain_edits.validate_edit`); the rest load.
  - `save`: writes `terrain.json.tmp`, then `os.replace`, so a crash never leaves a half-written file; raises `OSError` on failure.

## 3. Error handling

`load` never raises; every failure becomes a problem string or a dropped entry plus a log line. `save` raises `OSError`, which `TerrainEditController._save` catches, logs and shows in the panel status until a later save works.

## 4. Known limitations

- A bad entry is dropped on load and the next save writes the file without it, so the entry is gone for good (only the logged reason remains). Only a whole bad file is kept, as `.bad`.
- Two FlightCore processes on one `terrain_user/` folder would overwrite each other's file; nothing locks it.

## 5. Verification

`tests/check_terrain_editor_ui.py` (`TERRAIN_EDITOR_UI_OK`): `check_store` (round trip, bad file set aside, bad entries dropped) and `check_fix_round_1` (unsafe ids `..`, `.`, `a/b`, `C:\x` refused and never deleted). `tests/check_terrain_import.py` uses it for the import entry it builds.

## 6. Pros and cons

The strengths of this store's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `save` writes `terrain.json.tmp` then `os.replace`, so a crash never leaves a half-written file.
- `load` never raises: every failure becomes a problem string or a dropped entry plus a log line, so a damaged file cannot stop FlightCore from starting.
- A whole unreadable, wrong-version or wrong-shape file is renamed `terrain.json.bad`, so the user can recover it by hand.
- `ID_PATTERN` (`[A-Za-z0-9_-]{1,64}`, line 22) and `validate_import` accept only plain names, so a hand-edited id of `..` can no longer make `remove_import` delete `terrain_user/` (a real Task 6 review finding).
- Edits are checked with `terrain_edits.validate_edit` on load, so one bad entry is dropped and the rest load.
- Keeping the file reading in this module (instead of the Qt controller) keeps the controller small and lets `check_store` test the round trip without a GUI.

**Cons and limits**

- A bad entry is dropped on load and the next save writes the file without it, so the entry is gone for good. Since the E2 final fix wave (M4) `load` returns a problem line with the number dropped, which MainWindow shows in a warning box at start-up, but the entries themselves survive only as log lines; only a whole bad file is kept, as `.bad`.
- A second bad file overwrites the earlier `terrain.json.bad` (Task 6 deferred minor).
- Two FlightCore processes on one `terrain_user/` folder would overwrite each other's file; nothing locks it.
- `STORE_VERSION = 1` has no migration code: a different version is set aside as `.bad` and the lists start empty.
- A failed `save` is shown only in the panel status line until a later save works.
