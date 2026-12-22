# Code Walkthrough: `fgcore/protocol/telemetry_protocol.xml`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 115
**Requirements traced (if any):** REQ-IF-010, REQ-IF-020, REQ-IF-030

## 1. Purpose and Role

This is not executable code — it is a FlightGear "Generic Protocol" configuration file, installed into FlightGear's own `Protocol/` directory and activated by a command-line flag at FlightGear launch. PSAC.md §1.1 is explicit that this file is nonetheless treated as in scope and "requirements-bearing": it is an external interface contract that defines the exact 15-field telemetry vector FlightCore consumes, and `BASELINE_REQUIREMENTS.md`'s REQ-IF-* requirements are written directly against its structure. Its correctness matters for exactly one reason, stated plainly in its own header comment and in `fgcore/models/telemetry.py`'s docstring: the wire format it generates carries no field names, only a fixed-order, comma-separated sequence of values, so this file's `<chunk>` order and `fgcore/models/telemetry.py::FIELD_ORDER` must be kept in lock-step by hand, with no mechanical enforcement, no shared schema, and no compiler to catch a mismatch.

## 2. Walkthrough

### 2.1 Header comment (install/launch instructions)

- **What it does:** Documents, in prose, where the file must be copied (FlightGear's `Protocol/` directory, named `telemetry.xml` to match the command-line "generic" protocol name) and that FlightGear must be launched with the corresponding generic-protocol flag. It explicitly notes that the comment itself cannot show the real two-hyphen command-line flag, because a literal `--` is illegal inside a strict XML comment and would break FlightGear's own XML parser.
- **Why it's built this way:** This is a genuinely useful, non-obvious caveat — a less careful author might have pasted the real flag directly into the comment and produced a file that fails to parse at all. Working around a hard constraint of the format it's embedded in (rather than ignoring it and documenting the flag elsewhere) is a small but real piece of defensive authoring.
- **Requirement trace:** Not applicable (deployment documentation, not a field/requirement).
- **Observations:** No concerns.

### 2.2 `<generic><output>` framing: `<line_separator>` and `<var_separator>`

- **What it does:** Declares the output record format: newline-separated lines, comma-separated fields within each line.
- **Why it's built this way:** This is the minimum framing FlightGear's Generic Protocol format requires to produce the plain CSV-like stream `fgcore/models/telemetry.py::from_csv_line` expects (`line.strip().split(",")`).
- **Requirement trace:** Implicit precondition for REQ-IF-010/REQ-TLM-010 (the comma-separated parsing assumption).
- **Observations:** Consistent with the consuming code; no mismatch found.

### 2.3 The 15 `<chunk>` elements

- **What it does:** Each `<chunk>` declares one field: a `<name>` (used only for this file's own readability — the wire format itself carries no names), a `<type>` (`double` for every field except `on_ground`, which is `int`), an optional `<format>` printf-style specifier controlling output precision, and a `<node>` giving the exact FlightGear property path the value is read from. In declaration order: `sim_time_sec` (`/sim/time/elapsed-sec`, `%.3f`), `latitude_deg` (`/position/latitude-deg`, `%.8f`), `longitude_deg` (`/position/longitude-deg`, `%.8f`), `altitude_ft` (`/position/altitude-ft`, `%.2f`), `altitude_agl_ft` (`/position/altitude-agl-ft`, `%.2f`), `airspeed_kt` (`/velocities/airspeed-kt`, `%.2f`), `groundspeed_kt` (`/velocities/groundspeed-kt`, `%.2f`), `vertical_speed_fps` (`/velocities/vertical-speed-fps`, `%.3f`), `heading_deg` (`/orientation/heading-deg`, `%.2f`), `pitch_deg` (`/orientation/pitch-deg`, `%.2f`), `roll_deg` (`/orientation/roll-deg`, `%.2f`), `throttle` (`/controls/engines/engine[0]/throttle`, `%.3f`), `rpm` (`/engines/engine[0]/rpm`, `%.1f`), `fuel_lbs` (`/consumables/fuel/total-fuel-lbs`, `%.2f`), `on_ground` (`int`, `/gear/gear[0]/wow`, no explicit format).
- **Why it's built this way:** The field order, names, and types are exactly what `fgcore/models/telemetry.py::FIELD_ORDER` and `TelemetrySample` declare, field for field — this walkthrough independently cross-checked every one of the 15 entries against `telemetry.md`'s own review of `telemetry.py` and found the order, naming, and `double`/`int` typing to match exactly (REQ-IF-010/020/030 all hold as currently written).
- **Requirement trace:** Satisfies: REQ-IF-010 (field set and order), REQ-IF-020 (per-field type), REQ-IF-030 (order parity with `telemetry.py::FIELD_ORDER`) — all three per `TRACEABILITY.md`'s mapping to "chunk list" / "chunk `<type>`" / the cross-file pairing respectively.
- **Observations:** The engine/fuel/gear property paths (`/controls/engines/engine[0]/throttle`, `/engines/engine[0]/rpm`, `/consumables/fuel/total-fuel-lbs`, `/gear/gear[0]/wow`) all hardcode index `[0]` — the *first* engine and the *first* landing-gear leg. This is a disclosed, reasonable assumption for the single-engine general-aviation aircraft this project is documented elsewhere to target (c172p, Jaguar), but it is a real, silent limitation for any multi-engine aircraft (fuel total is aggregate across all tanks via `total-fuel-lbs`, so that one is fine, but throttle/rpm reflect only engine 0, and `on_ground` reflects only gear leg 0 — a tail-dragger or an aircraft where gear[0] is not the most representative leg could report misleading ground-contact state). This is not flagged anywhere in `BASELINE_REQUIREMENTS.md` or this file's own comments, and is worth surfacing explicitly (see §4) even though it does not affect the aircraft types this project is documented to actually test against today.
- The precision/format choices are sensible and proportionate to each field's own natural precision needs: `%.8f` for lat/lon (sub-meter resolution), `%.2f`/`%.3f` for the rest, `%.1f` for rpm (fractional RPM has no physical meaning). No format-string defect was found.

## 3. Standards Conformance

`CODING_STANDARD.md` is scoped explicitly to Python modules (`fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, and "the requirements-bearing parts of anything new added to that in-scope set" — language broad enough to arguably include this file as a requirements-bearing artifact, even though its rules (type hints, no `eval`, bounded function length, etc.) are written in Python-specific terms that do not map onto an XML configuration file). The one rule that *does* transfer directly and meaningfully is the spirit of §8/§9 — "every constant/external interface point should be named/declared, not buried" — and this file satisfies that spirit completely: every field has an explicit name, type, and sourced FlightGear property path; nothing is implicit or inline-only. No other section of `CODING_STANDARD.md` is meaningfully applicable to a non-Python interface-definition file, and this walkthrough does not force an assessment where none is warranted.

## 4. Pros and cons

The strengths of this protocol file, and its costs and limits as the file stands at master d24a01a2.

**Pros**

- Every one of the 15 `<chunk>` entries names its field, gives a type (`double`, or `int` for `on_ground`) and states the exact FlightGear property path, so nothing is implicit and the file is its own interface documentation.
- The field set, order and types match `FIELD_ORDER` in `telemetry.py` field for field (REQ-IF-010, 020 and 030), checked in this walkthrough.
- Precision is chosen per field: `%.8f` for latitude and longitude (sub-metre), `%.2f` or `%.3f` for the rest, `%.1f` for rpm, so lines stay short without losing useful resolution.
- The framing is the minimum Generic Protocol needs (newline between lines, comma between fields), which gives the plain stream that `line.strip().split(",")` expects.
- The header comment avoids a literal two-hyphen flag, which is illegal inside an XML comment and would stop FlightGear parsing the file.
- It is pure configuration with no logic, so it has nothing to fail at run time once it parses.

**Cons and limits**

- The wire format carries no field names, so the `<chunk>` order must be kept in lock-step with `FIELD_ORDER` by hand: no shared schema, no compiler, and no check at run time.
- `throttle`, `rpm` and `on_ground` read `engine[0]` and `gear[0]` only, so they reflect the first engine and first gear leg; that suits the single-engine aircraft targeted today but would mislead on a multi-engine aircraft. This is not documented in `BASELINE_REQUIREMENTS.md`.
- The file must be copied by hand into FlightGear's own `Protocol/` directory and activated with a launch flag; if it is missing or out of date, FlightGear sends a different stream and FlightCore fails on the field-count check.
- `CODING_STANDARD.md` is written for Python, so only the spirit of §8 and §9 transfers to this XML file and most of the standard cannot be assessed against it.

## 5. Summary Findings

- **Real, previously-unflagged limitation:** the hardcoded `engine[0]`/`gear[0]` property-tree indices mean `throttle`, `rpm`, and `on_ground` only ever reflect the *first* engine/gear leg — correct and sufficient for the single-engine aircraft this project currently targets, but a silent limitation for any multi-engine or unusual-gear-configuration aircraft, not documented anywhere in this file or in `BASELINE_REQUIREMENTS.md`. Worth a requirement/comment addition if multi-engine aircraft are ever brought into scope.
- The field-order/type cross-file invariant with `fgcore/models/telemetry.py::FIELD_ORDER` (REQ-IF-030) was independently verified field-by-field during this walkthrough and holds exactly as of the current baseline.
- No other findings — the file is small, internally consistent, and its header comment's install/launch guidance is correct and genuinely useful.
