# Code Walkthrough: `fgcore/antennas/pattern_files.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 203
**Requirements traced (if any):** None currently tagged — this file (and the new `fgcore/antennas/` directory, like the whole `fgcore/los/` directory) post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module reads a measured antenna pattern from a file, offline, into the dict that `AntennaSettings.pattern` stores and `fgcore.antennas.patterns._file_gain_dbi` evaluates (design in `docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md` §3.3). It is the only place where user-supplied files enter the antenna code, so it is a trust boundary: every rejection raises `PatternFileError` with a message that names the failing line, and nothing else escapes. Two formats are read:

- **MSI Planet** (`.msi`, `.pln`), the plain-text format antenna makers publish datasheet patterns in: `KEY value` header lines (GAIN required), a `HORIZONTAL 360` block and a `VERTICAL 360` block of exactly 360 `angle attenuation_dB` lines each.
- **CSV**: a header line, then `az_deg,el_deg,gain_dbi` rows forming a complete grid, or `az_deg,gain_dbi` rows (azimuth only).

The module is plain Python with no Qt. `fgcore/gui/widgets/attachment_forms.py` (the "Import pattern..." button) is its caller.

## 2. Walkthrough

### 2.1 Constants and `PatternFileError`

- **What it does:** `MAX_PATTERN_FILE_BYTES = 1 MiB`, `DBD_TO_DBI = 2.15`, and `MAX_PATTERN_POINTS` (100 000, from `fgcore.attachments.model`). `PatternFileError` is the one exception type.
- **Why it's built this way:** The caps bound memory and parse time for a file the user picked; a single exception type lets the form catch exactly one thing and show its message.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The point cap lives in `model.py` because `antenna_field_errors` checks the same limit for a pattern that arrives through a scenario or library file instead.

### 2.2 `_read_lines()`

- **What it does:** Returns the file's lines. Rejects a file over 1 MiB ("File is N bytes; the limit is 1048576 bytes (1 MiB).") and any `OSError` ("Can't read the file: ..."). Decodes as Latin-1, splits on line breaks, and strips a leading UTF-8 byte-order mark (`"\xef\xbb\xbf"` as read in Latin-1, or `"\ufeff"`) from the first line so its key is recognised.
- **Why it's built this way:** The size check happens from `os.path.getsize` before reading anything. Latin-1 maps every byte to a character, so a stray non-ASCII character in a `NAME` line (common in datasheet files) can never raise a decode error that would otherwise reject a usable file.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** A file that grows between the size check and the read is still read in full (a negligible race for a local file). A UTF-8 name is shown as mojibake, which is harmless: the name is only a label.

### 2.3 `_number()`

- **What it does:** Parses a finite float. A non-number gives "Line N: <what> '<text>' is not a number."; `nan` and `inf` give "Line N: <what> must be a finite number."
- **Why it's built this way:** `float()` accepts "nan" and "inf", which would pass every later range comparison in surprising ways (`nan` compares false to everything), so they are rejected at the source.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** None.

### 2.4 `read_msi()`

- **What it does:** Reads lines in order. A non-empty line's first word, upper-cased, is the key. For `HORIZONTAL` or `VERTICAL`: a second block of the same name gives "Line N: a second HORIZONTAL block."; anything other than `360` after it gives "Line N: HORIZONTAL must be followed by 360 (one value per degree)."; then exactly 360 rows are read, each checked: running out of lines gives "Line N: the HORIZONTAL block ends before 360 lines."; fewer than two words "Line N: expected 'angle attenuation'."; an angle that is not a whole degree 0–359 "Line N: angle must be a whole degree from 0 to 359."; a repeated angle "Line N: angle K appears twice."; an attenuation below 0 "Line N: attenuation must be 0 dB or more below the peak." Any other line is a header entry (key, the rest of the line, its line number). After the loop: no `GAIN` gives "The file has no GAIN line."; an empty GAIN "Line N: GAIN has no value."; the unit is the second word (none means `dBd`): `dBi` and `dBic` (any case) keep `value`, `dBd` gives `value + 2.15` (**dBd to dBi**), and any other unit gives "Line N: gain unit 'X' is not dBd, dBi or dBic."; a peak outside −10 to 60 dBi gives "Line N: gain must give a peak between -10 and 60 dBi."; a missing block gives "The file has no VERTICAL 360 block." (or HORIZONTAL); FREQUENCY, if present and non-empty, is read as a number (MHz); NAME, else the file's base name. Returns `{"format": "msi", "name", "frequency_mhz" (None if absent), "peak_dbi", "horizontal", "vertical"}` with each cut a 360-entry list indexed by degree.
- **Why it's built this way:** MSI Planet gain is dBd (relative to a half-wave dipole) unless marked dBi, and a half-wave dipole is 2.15 dBi, hence the conversion. Because every angle must be 0–359, whole and unique, the cut is a complete 360-entry table and the evaluator can index it directly with no sort or fill. **Vertical angles count downward from the horizon** (the format's convention); the evaluator turns an elevation offset e into angle (−e) mod 360.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Findings. (a) The line numbers are 1-based and, for a short block, point at the last line read ("Line index"), which is the last line that exists. (b) Header keys after a block (a `COMMENT` line, say) are accepted, because the loop treats any non-block line as a header; unknown headers are ignored. (c) A cut's attenuation is not capped above (a 200 dB null is accepted); the floor in `gain_dbi` limits it at evaluation. (d) A header repeated (two `GAIN` lines) keeps the last, silently. (e) The peak check uses the dBi value after conversion, so a file with `GAIN 55` (dBd) is rejected (57.15 dBi is within 60, but `GAIN 58` is not).

### 2.5 `read_csv()`

- **What it does:** Reads the first non-blank line; if any cell is not a number it is a header and skipped (`_is_header`). The first data row fixes the column count: 2 (az, gain) or 3 (az, el, gain), else "Line N: expected 2 columns (az, gain) or 3 (az, el, gain)."; a later row with a different count gives "Line N: expected K columns like the first row." Each cell is parsed with `_number`. Azimuth must lie in −180 to 360 ("Line N: azimuth must be between -180 and 360 degrees.") and is stored wrapped to [−180, 180); elevation in −90 to 90 ("Line N: elevation must be between -90 and 90 degrees."). More than 100 000 rows gives "Line N: more than 100000 points." No rows gives "The file has no data rows." Azimuth-only: a repeated azimuth (after wrapping, so 190 and −170 collide) gives "Line N: azimuth A appears twice.", except that a row whose azimuth as written is 360° from the first one's (0 and 360, −180 and 180) with a gain equal to within `WRAP_GAIN_TOLERANCE_DB` (0.01 dB, since files are often written with rounding) is dropped as the other end of a closed circle, keeping the first row's gain (`_wrap_duplicate`, bug-hunt fix 2026-12-22; such files used to be refused; a larger gain difference is still "appears twice"); the result is sorted by azimuth. Grid: a repeated (az, el) gives "Line N: azimuth A, elevation E appears twice." (the same equal-gain wrap-end exception applies); the grid must be complete, else "The grid is incomplete: azimuth A, elevation E is missing (every azimuth needs a value at every elevation)." The peak (the highest gain) must be −10 to 60 dBi: "The highest gain in the file is X dBi; it must be between -10 and 60 dBi." Returns `{"format": "csv", "name", "peak_dbi", "az", "el" (None for azimuth-only), "gain"}` with `gain[i][j]` for `az[i]`, `el[j]`.
- **Why it's built this way:** Bilinear interpolation needs a regular grid, so an incomplete grid is refused up front with the first missing point named, rather than guessed at. Wrapping azimuth into one range makes `_wrap_bracket` in `patterns.py` correct for any file's convention (0 to 360 or −180 to 180).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Findings. (a) The CSV peak is the table's maximum, so the beam is assumed to be at the grid's highest point, not necessarily at azimuth 0 / elevation 0; the evaluator measures offsets from the boresight, not from the table's peak, so a table whose peak is off-axis reads its off-axis maximum at the boresight offset the table gives. (b) The 100 000-point cap is checked as rows are read, before the grid is built, so a huge file stops early; the 1 MiB cap normally triggers first (a row is at least about 6 bytes, so 1 MiB holds at most about 170 000 rows). (c) The header test treats a single bad cell on the *first* line as a header; a first data row with a typo is silently skipped as a "header" and the second line then fixes the column count. (d) Blank lines are skipped. (e) Rows are not required in order.

### 2.6 `_checked_peak()` and `_is_header()`

- **What it does:** `_checked_peak` returns the table's highest gain if it is −10 to 60 dBi, else raises. `_is_header` is true when any cell fails `float()`.
- **Why it's built this way:** −10 to 60 dBi is the same range the entered peak gain accepts (`ANTENNA_FIELD_RANGES`), so a file cannot smuggle in a value the form would refuse.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `float("nan")` parses, so a first line `nan,nan` is not a header; it then fails `_number` as "must be a finite number".

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set". That scope has never been extended to `fgcore/los/` or `fgcore/antennas/` (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway:

- **§1 (Traceability tag):** Not followed — no `Satisfies:` tag and no REQ-* ID.
- **§2 (Type hints mandatory):** Followed for every signature.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — module constants only.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Followed — the one exception type covers I/O failure and invalid input, both at the file trust boundary; `OSError` is translated, not leaked.
- **§7 (Bounded complexity):** Partly — `read_msi` and `read_csv` are the longest functions here (about 60 lines each) with several nested branches, but each branch is a single rejection rule.
- **§8 (Named constants, cited source):** Mostly followed — the byte cap, the point cap and the dBd offset are named; the −10/60 dBi, 360-entry and azimuth/elevation limits are inline literals.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this file reader's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- It is the one trust boundary for user-supplied pattern files, and only `PatternFileError` escapes: an `OSError` is translated, not leaked, so the form catches one exception type and shows its message.
- Every rejection names its line (or the whole file for a missing GAIN, block or grid point), so a user can find and fix the problem in a datasheet file.
- `_read_lines` checks the size with `os.path.getsize` before reading anything (1 MiB cap) and decodes as Latin-1, so a huge file is refused cheaply and a stray non-ASCII character in a `NAME` line can never reject a usable file.
- `_number` rejects `nan` and `inf` at the source, so they cannot slip past later range comparisons (`nan` compares false to everything).
- `read_msi` requires exactly 360 whole, unique, in-range degrees per cut, so each cut is a complete table that the evaluator can index directly with no sort or fill.
- `read_msi` converts dBd to dBi (+2.15) unless the unit says dBi or dBic, matching how MSI Planet files are written.
- `read_csv` refuses an incomplete grid and names the first missing point, and wraps azimuth into [-180, 180), so the bilinear evaluator is correct for files in either 0 to 360 or -180 to 180 convention. A closed-circle file that lists both ends of the wrap with gains equal to within 0.01 dB is accepted (the repeat is dropped, the first gain kept); ends further apart are still refused, so no materially different gain is silently chosen.
- The peak limit (-10 to 60 dBi) is the same range the form accepts (`ANTENNA_FIELD_RANGES`), so a file cannot carry a value the form would refuse.

**Cons and limits**

- The first-line-as-header test treats any bad cell on the first line as a header, so a mistyped first data row of a headerless CSV is silently skipped.
- A CSV table's peak gain is its highest value wherever it sits, but the beam is not re-centred on it: the evaluator measures offsets from the boresight, so a table whose maximum is off-axis keeps that maximum off the boresight.
- A repeated header (two `GAIN` lines) keeps the last silently, and unknown headers are ignored.
- An MSI attenuation is not capped above (a 200 dB null is accepted); only the floor in `gain_dbi` limits it at evaluation.
- Only two formats are read (MSI Planet and CSV); other vendor formats need converting first.
- A UTF-8 name shows as garbled text because the file is decoded as Latin-1 (harmless, the name is only a label).
- `read_msi` and `read_csv` are about 60 lines each with several nested branches, and the -10/60 dBi, 360-entry and azimuth/elevation limits are inline literals rather than named constants (CODING_STANDARD §7 and §8 only partly followed).
- Neither the module nor the new `fgcore/antennas/` directory carries a `Satisfies:` tag or a requirement ID (the `INDEX.md` scope-gap note).

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** This module reads untrusted files into detection inputs and has no `PSAC.md` §1.1 entry and no requirement IDs.
- **Every rejection names its line** (or the whole file, for a missing GAIN, block or grid point), and only `PatternFileError` escapes; non-finite numbers, duplicate angles, short blocks, wrong column counts, incomplete grids and out-of-range peaks are all refused.
- **dBd to dBi:** MSI GAIN is dBd unless followed by `dBi`; +2.15 converts it.
- **Vertical-angle convention:** MSI vertical angles count downward from the horizon; the evaluator maps an elevation offset e to angle (−e) mod 360.
- **Caps:** 1 MiB and 100 000 points; the byte cap normally triggers first.
- **First-line-as-header heuristic** can swallow a mistyped first data row of a headerless CSV.
- **An off-axis table peak** is not re-centred; the evaluator reads offsets from the boresight.
