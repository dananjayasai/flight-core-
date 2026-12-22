# Code Walkthrough: `fgcore/models/telemetry.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 99
**Requirements traced (if any):** REQ-TLM-010, REQ-TLM-020, REQ-TLM-030, REQ-TLM-040, REQ-TLM-050, REQ-TLM-060

## 1. Purpose and Role

This is the one place FlightCore turns FlightGear's raw UDP telemetry stream into a structured, typed value the rest of the application can use. PSAC.md §1.1 describes its role as "Telemetry sample structure and one derived flight parameter (coordinated-turn radius from roll angle and airspeed)." Its correctness is coupled by a hard, position-based invariant to `fgcore/protocol/telemetry_protocol.xml` (REQ-IF-030): the wire format is a bare comma-separated line with no field names at all, so `FIELD_ORDER`'s declared sequence is the *only* thing that ties a received value to its meaning. Getting this file's field order out of sync with the XML's `<chunk>` order would silently misattribute every single field (e.g. reading altitude as airspeed) with no parse error to signal the mistake, which is why this coupling is called out explicitly in the module's own docstring and treated as a first-class, hard-invariant interface contract rather than an implementation detail.

## 2. Walkthrough

### 2.1 Module constants (`_G_FPS2`, `_KT_TO_FPS`, `_MIN_BANK_DEG_FOR_TURN`) and `FIELD_ORDER`

- **What it does:** Declares the standard gravitational acceleration in ft/s² (`32.174`), the knots-to-feet-per-second conversion factor (`1.68781`), a 1.0-degree minimum-bank threshold below which turn radius is treated as undefined, and `FIELD_ORDER` — a 15-element tuple giving the exact, positional field sequence the Generic Protocol wire format uses.
- **Why it's built this way:** `CODING_STANDARD.md` §8 explicitly names this file's `_MIN_BANK_DEG_FOR_TURN` (alongside `_G_FPS2`) as the positive example of "a named module-level constant with a comment citing where the value comes from," and the comment here does exactly that: it states the physical reason for the threshold (below it, `tan(bank)` is near zero, which would blow the radius toward infinity), not just the number itself.
- **Requirement trace:** `FIELD_ORDER` directly implements REQ-IF-010/REQ-IF-030's field-order contract and REQ-TLM-010's positional parsing requirement.
- **Observations:** The field order (`sim_time_sec`, `latitude_deg`, `longitude_deg`, `altitude_ft`, `altitude_agl_ft`, `airspeed_kt`, `groundspeed_kt`, `vertical_speed_fps`, `heading_deg`, `pitch_deg`, `roll_deg`, `throttle`, `rpm`, `fuel_lbs`, `on_ground`) was checked field-by-field against `telemetry_protocol.xml`'s `<chunk>` list during this walkthrough (see `telemetry_protocol.md` §2) and the two are in perfect agreement, both in names and in position — the one invariant this whole file depends on currently holds.

### 2.2 `TelemetrySample` dataclass and `__post_init__`

- **What it does:** A 15-field dataclass mirroring `FIELD_ORDER` exactly, plus two additional fields that are *not* part of the wire protocol: `received_at` (the wall-clock receive time, filled in by the UDP receiver, defaulted to `0.0`) and `turn_radius_ft` (declared `field(init=False, default=None)` — meaning it cannot be passed to the constructor and is always computed, never supplied). `__post_init__` sets `self.turn_radius_ft = _turn_radius_ft(self.roll_deg, self.airspeed_kt)` immediately after construction.
- **Why it's built this way:** Using `field(init=False)` for `turn_radius_ft` is a deliberate, correct way to express "this value is always derived, never an input" at the type level — a caller cannot accidentally pass an inconsistent `turn_radius_ft` that doesn't match the sample's own `roll_deg`/`airspeed_kt`, because the constructor simply doesn't accept it as a parameter.
- **Requirement trace:** The dataclass shape as a whole backs REQ-TLM-010/030 (field set and types); `__post_init__`'s derivation call is the entry point for REQ-TLM-040/050/060, implemented in `_turn_radius_ft` (§2.4).
- **Observations:** No concerns — this is a clean, idiomatic use of `dataclasses.field` to enforce a derived-not-supplied invariant, which is a stronger guarantee than a regular attribute with a comment saying "don't set this directly" would provide.

### 2.3 `TelemetrySample.from_csv_line()`

- **What it does:** The classmethod that actually parses one line of the wire protocol. Strips and splits on commas; if the resulting part count doesn't exactly equal `len(FIELD_ORDER)` (15), raises `ValueError` with a message including both the expected/actual counts and the offending line itself. Otherwise zips `FIELD_ORDER` against the parts into a `values` dict and constructs the dataclass, converting every field to `float` except `on_ground`, which is parsed as `int` first and then converted to `bool` (i.e., `bool(int("0"))` / `bool(int("1"))`).
- **Why it's built this way:** The strict field-count check exists specifically because position is the only thing tying a value to a meaning in this wire format (per the module's own docstring) — a malformed or truncated line could otherwise be silently zipped against the wrong subset of `FIELD_ORDER` and produce a plausible-looking but wrong `TelemetrySample` instead of a visible error.
- **Requirement trace:** Satisfies: not inline-tagged in this function's own docstring, but `TRACEABILITY.md` traces REQ-TLM-010 and REQ-TLM-020 both to `from_csv_line` explicitly, and REQ-TLM-030 (field typing) is also implemented here.
- **Observations:** The `bool(int(values["on_ground"]))` double-conversion is correct and deliberate — `bool("0")` alone would evaluate to `True` in Python (any non-empty string is truthy), so the intermediate `int()` conversion is load-bearing, not redundant; this is a real, easy-to-get-wrong pitfall that the code correctly avoids. One minor, low-consequence gap: if `on_ground`'s raw value were something other than `"0"`/`"1"` (e.g. a stray `"2"` from a corrupted packet), `int()` would succeed and `bool()` would silently treat it as `True` with no validation that the value is actually binary — REQ-IF-020 documents `on_ground` as "`int` (0 or 1)" but nothing in this function enforces that range. Given this reads directly from FlightGear's own `/gear/gear[0]/wow` boolean property (per `telemetry_protocol.xml`), an out-of-range value is unlikely in practice, but it is not actively guarded against.

### 2.4 `_turn_radius_ft()`

- **What it does:** Implements the standard coordinated-turn radius formula `R = V² / (g·tan(bank))`. If `abs(roll_deg) < _MIN_BANK_DEG_FOR_TURN` (1.0°), returns `None` rather than a near-infinite or unstable value. Otherwise converts airspeed from knots to ft/s via `_KT_TO_FPS`, and returns `velocity_fps**2 / (_G_FPS2 * tan(radians(abs(roll_deg))))`.
- **Why it's built this way:** Using the *magnitude* of roll (`abs(roll_deg)`) rather than its signed value means the result is always a positive radius with no notion of turn direction — this is explicitly called out as a requirement (REQ-TLM-060), not an oversight: the formula is physically symmetric in the sign of bank (a left turn and a right turn of the same bank angle have the same radius), and direction information, where needed elsewhere in the app, comes from heading data, not from this derived field.
- **Requirement trace:** Satisfies: REQ-TLM-040 (the formula itself), REQ-TLM-050 (the `None`-below-threshold guard), REQ-TLM-060 (magnitude-only, no direction) — all three per `TRACEABILITY.md`'s mapping to this function; the docstring itself only states "Standard coordinated-turn radius: R = V^2 / (g * tan(bank))" without an inline `Satisfies:` tag (a minor §1 gap, see §3).
- **Observations:** The formula and unit conversion are correct by inspection: `velocity_fps**2 / (_G_FPS2 * tan(bank))` is the textbook relation, and `_KT_TO_FPS = 1.68781` is the standard knots-to-ft/s conversion factor. The `_MIN_BANK_DEG_FOR_TURN` boundary is a strict `<` comparison (not `<=`), so exactly 1.0° is treated as "turning" and gets a real (very large, but finite) radius rather than `None` — this is a defensible, if slightly arbitrary, boundary choice consistent with REQ-TLM-050's wording ("below this bank angle... undefined"), and the boundary case was not separately flagged as ambiguous by the requirement itself.

### 2.5 `TELEMETRY_FIELD_NAMES`

- **What it does:** A module-level tuple built once, at import time, from `dataclasses.fields(TelemetrySample)` — giving every consumer that needs the *full* field list (including `received_at` and `turn_radius_ft`, unlike `FIELD_ORDER` which is wire-protocol-only) a single canonical source.
- **Why it's built this way:** Deriving this from `fields()` rather than hand-maintaining a second parallel tuple means it can never drift out of sync with the dataclass's actual field list if a field is ever added or removed.
- **Requirement trace:** Not applicable — convenience export, not itself a requirement.
- **Observations:** No concerns; this is a sound, low-risk pattern.

## 3. Standards Conformance

- **§1 (Traceability tag, mandatory):** Not fully followed at the letter. `_turn_radius_ft` and `from_csv_line` are both correctly traced in `TRACEABILITY.md`, but neither function's own docstring carries the literal `Satisfies: REQ-TLM-0xx` string the standard calls mandatory — the trace currently exists only in the separately-maintained traceability matrix, which is exactly the manual-sync risk §1 is written to avoid.
- **§2 (Type hints mandatory):** Fully followed — every field and every function signature is fully typed, including the `float | None` return type on `_turn_radius_ft` and the `field(init=False, default=None)` declaration.
- **§3 (No dynamic dispatch/eval/exec):** Followed; `fields(TelemetrySample)` is reflection used for a one-time, load-time convenience export, not runtime dynamic dispatch/control flow, and is not the kind of `getattr`/`setattr`-for-control-flow the standard prohibits.
- **§4 (No global mutable state):** Followed — `_turn_radius_ft` is a pure function of its two arguments; `from_csv_line` reads only its own parameters and the immutable `FIELD_ORDER` constant.
- **§5 (No non-deterministic ordering / no clock reads):** Followed. `dict(zip(FIELD_ORDER, parts))` relies on `FIELD_ORDER` being an explicit, ordered tuple (not incidental dict-iteration order) — exactly the practice §5 asks for. No clock reads appear in any pure-computation function (the one wall-clock-adjacent field, `received_at`, is supplied by the caller, not read internally).
- **§6 (Exceptions for I/O failure only):** Followed, and in fact this file is the one the standard's own §6 text cites by name as the model: `_turn_radius_ft` returns `None` for the "turn radius isn't well-defined" case rather than raising, exactly as described. The one exception in the file, `from_csv_line`'s `ValueError` on a field-count mismatch, is arguably not "real I/O failure" in the strictest sense (it's a format/validation failure on already-received data, not a socket failure) — but REQ-TLM-020 explicitly requires this exact behavior ("shall reject... raise `ValueError`"), so the choice is requirement-driven, not a standards violation.
- **§7 (Bounded complexity, ~40 lines):** Followed — every function is well under the guideline, including `from_csv_line`'s full field-by-field construction.
- **§8 (Named constants, cited source):** Followed exhaustively, and credited by name in the standard itself.
- **§9 (External property paths):** Not applicable — this file has no FlightGear property paths of its own (those live in `controller.py` and the protocol XML).

## 4. Pros and cons

The strengths of this module's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `from_csv_line` rejects any line whose field count is not exactly `len(FIELD_ORDER)` (15) with a message naming both counts and the line, which matters because position is the only thing tying a value to its meaning on this wire.
- `turn_radius_ft` is `field(init=False)` and set in `__post_init__`, so a caller cannot pass a turn radius that disagrees with the sample's own roll and airspeed.
- `_turn_radius_ft` returns `None` below a 1.0 degree bank instead of an enormous or unstable radius, and uses the magnitude of roll so the result is a plain positive radius (REQ-TLM-050 and REQ-TLM-060).
- `bool(int(values["on_ground"]))` avoids the trap where `bool("0")` is `True`.
- `TELEMETRY_FIELD_NAMES` is built from `dataclasses.fields(TelemetrySample)`, so the full field list used by loggers and exports cannot drift from the dataclass.
- Constants are named with a comment saying where they come from (`_G_FPS2`, `_KT_TO_FPS`, `_MIN_BANK_DEG_FOR_TURN`); `CODING_STANDARD.md` §8 and §6 cite this file as their positive example.
- The file is pure Python with no Qt, about 99 lines, and every function is typed.

**Cons and limits**

- `FIELD_ORDER` and the `<chunk>` order in `telemetry_protocol.xml` are kept in step by hand: nothing mechanical enforces it, and a mismatch would misattribute every field with no error. The two agree at the time of writing.
- `on_ground` is not range-checked: any integer parses, and anything nonzero becomes `True` (REQ-IF-020 says 0 or 1).
- A non-numeric field raises Python's own `ValueError` from `float()`, which names the bad value but not the field.
- Turn radius is from roll and airspeed only: it assumes a steady coordinated turn and ignores wind, so it is a nominal figure, not the radius actually flown. Exactly 1.0 degree of bank counts as turning and gives a very large radius.
- `_turn_radius_ft` and `from_csv_line` lack the inline `Satisfies:` tag that `CODING_STANDARD.md` §1 requires; the trace exists only in `TRACEABILITY.md`.
- `received_at` is supplied by the caller and is not part of the wire format, so a mistaken caller could stamp a wrong receive time without any check.

## 5. Summary Findings

- **Minor inline-tag gap:** `_turn_radius_ft` and `from_csv_line` lack the inline `Satisfies:` docstring tag `CODING_STANDARD.md` §1 requires, despite being correctly traced in `TRACEABILITY.md` — a documentation-consistency gap, not a behavioral one.
- **Unvalidated `on_ground` range:** `from_csv_line` accepts any integer value for `on_ground` and silently converts anything nonzero to `True`, with no check that the wire value is actually `0` or `1` as REQ-IF-020 specifies. Low practical risk given the field's real FlightGear source is itself a boolean property, but not actively enforced.
- The `FIELD_ORDER`/`telemetry_protocol.xml` cross-file invariant — the single most safety-relevant property of this file — was independently checked field-by-field during this walkthrough and found to hold exactly.
- No formula, unit-conversion, or boundary-condition defects were found in `_turn_radius_ft`.
