# Coding Standard — In-Scope Algorithmic Modules

Applies to the four components listed in `PSAC.md` §1.1
(`fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`,
`fgcore/models/telemetry.py`, and the requirements-bearing parts of anything
new added to that in-scope set). Does **not** apply to GUI/persistence/perf
code, which stays under normal project style.

Written for "Python today, portable logic for a qualified-target port
tomorrow" — the rules exist to keep the in-scope logic easy to translate
faithfully to C/Ada later and easy to verify now (statement coverage is
Level C's structural coverage requirement — see `PSAC.md` §3, §7 OI-1), not
as general Python style preferences.

Applies to **new and modified code going forward**, per `PSAC.md` §5.3.
Existing code is captured as-is in `requirements/BASELINE_REQUIREMENTS.md`
and is not required to be retrofitted to this standard as part of this pass.

---

## 1. Traceability tag (mandatory)

Every function implementing in-scope logic must carry a docstring tag
referencing the requirement ID(s) it satisfies, so `TRACEABILITY.md` can be
kept in sync mechanically rather than by memory:

```python
def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial great-circle bearing from point 1 to point 2, in degrees true.

    Satisfies: REQ-NAV-010
    """
```

A function with no `Satisfies:` tag is, by definition, not in scope for this
standard — either it's genuinely GUI/plumbing code, or it's in-scope logic
missing its requirement, which is itself a defect to fix (write the
requirement, then add the tag).

## 2. Type hints are mandatory

Every function signature (parameters and return type) must be fully typed.
No bare `Any`, no untyped `**kwargs` passthrough. This is the cheapest
mechanical check available in Python for the kind of interface mismatch that
would be a compile error in the eventual C/Ada target — it should be one
here too, via a type checker in CI once one exists (not yet set up — no
`mypy.ini`/`pyproject.toml` currently exists in the repo, tracked as a
follow-up, not blocking this pass).

## 3. No dynamic dispatch, `eval`/`exec`, or monkeypatching

In-scope functions must not use `eval`, `exec`, `getattr`/`setattr` for
control flow, dynamic attribute injection, or metaclass tricks. A qualified
target language's compiler needs to be able to see every call site
statically; code that can't be translated that way isn't representable in
the eventual reimplementation, so it shouldn't exist in the reference logic
either.

## 4. No global mutable state

In-scope functions must be pure with respect to module-level state: no
reads or writes of module-level mutable variables. `fgcore/mapping/geo.py`
already satisfies this (pure functions of their arguments only) — that's the
pattern to hold new in-scope code to. `fgcore/autopilot/controller.py`'s
`AutopilotController` is a stateful class (necessarily — it owns a queue and
a thread for the telnet link); the mode-selection *decision* logic within it
(e.g. which mode/target/lock values to write for a given axis) should stay
factored so it doesn't itself depend on unrelated instance state beyond its
own explicit parameters.

## 5. No reliance on non-deterministic ordering

No dependence on dict iteration order for anything semantically meaningful
(Python 3.7+ dicts are ordered, but explicit `list`/`tuple` should carry any
ordering the logic actually relies on, not incidental dict behavior), no
dependence on hash randomization, no wall-clock reads inside pure
computation functions (`fgcore/autopilot/controller.py`'s
`_kap140_activate`'s `time.sleep`/`time.perf_counter` calls are I/O
sequencing for the telnet link, not part of the in-scope decision logic
itself, and are exempt on that basis — but any *new* in-scope function
should not need to read the clock to compute its result).

## 6. Explicit control flow — exceptions are for I/O failure only

In-scope pure-computation functions should not use exceptions to signal
normal/expected outcomes; return a sentinel (e.g. `None`, as
`_turn_radius_ft` already does when bank angle is too shallow to define a
turn radius) instead. Exceptions remain appropriate for what they're already
used for elsewhere in these modules: real I/O failure
(`TelnetError`/`OSError` around the telnet socket calls) — that boundary is
correct as-is and shouldn't be blurred by also using exceptions for
in-band computation results.

## 7. Bounded complexity

No in-scope function should exceed roughly 40 lines or a cyclomatic
complexity that isn't obviously reviewable at a glance (no hard tool-enforced
number yet — no linter is configured in this repo currently, tracked as a
follow-up). If a new in-scope function is getting long, that's a signal it's
doing more than one requirement's worth of work — split it so each function
maps to a reviewable, traceable unit.

## 8. Magic numbers get named constants with a cited source

Every constant used in in-scope computation must be a named module-level
constant with a comment citing where the value comes from — this repo
already does this well (`_EARTH_RADIUS_KM = 6371.0`, `_G_FPS2 = 32.174`,
`_MIN_BANK_DEG_FOR_TURN` with its rationale comment in
`fgcore/models/telemetry.py`). Continue that pattern; a bare numeric literal
inline in a formula is not acceptable for new in-scope code.

## 9. External property/interface paths stay declared, not inline

`fgcore/autopilot/controller.py` already does this correctly — every
FlightGear property path is a named module-level constant
(`HEADING_LOCK_PATH`, `KAP140_STATE_PATH`, etc.), not a string literal
buried in a function body. Keep doing this for any new external interface
point; it's what makes `fgcore/protocol/telemetry_protocol.xml`'s coupling
to `telemetry.py::FIELD_ORDER` (and any future equivalent) auditable by
grep instead of by trust.
