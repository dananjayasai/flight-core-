# Code Walkthrough: `fgcore/los/terrain_text.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 182 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 5.1. Tools > Terrain > Import Terrain also takes text point files: comma-separated, tab-separated or whitespace XYZ with latitude, longitude and height (or easting, northing and height). This module looks at the top of a file, reads every row into numpy arrays and says whether the points already form a regular grid. Turning points into a raster is `terrain_import.py`'s job.

**Inputs and outputs.** `sniff_text(path)` returns a `TextTable`; `read_points(path, table, columns)` returns `(xs, ys, heights)` as numpy arrays (x = the "lon" column, y = the "lat" column; degrees, or metres when projected); `regular_grid(xs, ys, heights)` returns the grid or `None`.

Row numbers in messages are file line numbers (the first line is row 1). Blank lines and lines starting with `#` are skipped.

## 2. Walkthrough

- Constants: `MAX_POINTS = 5_000_000`, `LIMIT_TEXT = "5,000,000"` (what the message says, whatever `MAX_POINTS` is patched to in a test), `PREVIEW_ROWS = 20`, `_CHUNK = 200_000` lines per numpy call. Header names: lat/latitude; lon/long/lng/longitude; h/height/elev/elevation/alt/altitude/z; x/easting; y/northing.
- `TextTable` (33): `header` (names, or `None` for a first row of numbers), `rows` (the first 20 data rows as text, for the dialog's preview), `delimiter` (`","`, tab, or `None` for any whitespace), `guess` (`{"lat", "lon", "height"}` column indexes found from the header names, or `{}` when not all three were found) and `projected` (the guessed columns are easting/northing).
- `_split` (47), `_is_number` (54), `_data_lines` (63): field splitting, number test, and the line iterator that skips blanks and comments.
- `sniff_text(path)` (72): the separator is a comma or tab on the first line, else whitespace; the first row is a header when any field is not a number; returns the preview rows and the header-name guess. `ValueError` for a file with no data.
- `read_points(path, table, columns)` (107): parses 200,000 lines per numpy call. `ValueError` naming the row for a short row or a field that is not a finite number, and `ValueError` mentioning "5,000,000" past the limit.
- `regular_grid(...)` (157): returns `(heights[rows north to south, cols], west, north, step)` when the points form a full evenly spaced grid with the same spacing on both axes. The spacing is the smallest gap between distinct coordinates; every point must sit within a thousandth of a step of its cell, with every cell hit exactly once. Anything else returns `None` and the points are interpolated instead.

## 3. Error handling

All problems are `ValueError` with a message the dialog can show as it stands: a missing-data file, a row number and what is wrong with it, or the point limit. Nothing here touches the disk beyond reading the file.

## 4. Known limitations

- Column guessing is by header name only; a headerless file always needs the dialog's three column pickers.
- A first row that has a non-number in any field counts as a header, so a file whose first data row contains a stray word is read as having no first data row.
- The whole file is read into memory as numpy arrays (5,000,000 points is the limit).

## 5. Verification

`tests/check_terrain_import.py` (`TERRAIN_IMPORT_OK`): `check_text` (separators, header and headerless files, comments, a bad row named by line, the 5,000,000 limit with a patched `MAX_POINTS`, grid detection) and `check_text_import` (the whole text import through `finish_import`).

## 6. Pros and cons

The strengths of the text-point reader, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `read_points` parses 200,000 lines per numpy call (`_CHUNK`), so a multi-million-point file reads quickly without a Python loop per row.
- Every problem is a `ValueError` whose message the dialog can show as it stands, naming the file line number and what is wrong, so the user can find and fix a bad row.
- `sniff_text` accepts commas, tabs or whitespace and skips blank lines and `#` comments, so most XYZ exports load without editing.
- `MAX_POINTS = 5_000_000` caps memory and fails with a clear message instead of exhausting RAM.
- `regular_grid` requires every point within a thousandth of a step of its cell and every cell hit exactly once, so a full grid is passed through as it is and a near-miss is interpolated instead of silently misplaced.
- The module only reads the file and touches nothing else on disk, so it is easy to test (`check_text`).

**Cons and limits**

- Column guessing is by header name only; a headerless file always needs the dialog's three column pickers.
- A first row with a non-number in any field counts as a header, so a first data row with a stray word in it is taken as the header and its numbers are not read.
- The whole file is read into memory as numpy arrays, up to 5,000,000 points.
- `regular_grid` takes the smallest gap between distinct coordinates as the spacing, so a grid with one irregular pair of coordinates is judged not regular and is interpolated instead. A grid also counts as regular only when its step is the same along both axes, so a grid with different x and y steps is interpolated too.
- `sample_points` gives the height-reference check (E2 final fix wave) up to 2,000 rows from the top of the file only, not spread across it, so a survey file whose later rows use another height reference is judged by its start (marked `ponytail:`).
