"""Built-in aspect-dependent radar-cross-section (RCS) presets for the
SUT/aircraft side of a detection-probability check. See
docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md's
"RCS source" decision - built-in presets + a future custom override
(the data model already carries an overrides field end to end; a UI to
edit individual numbers is deferred, YAGNI until a real need appears).

Each preset is a (aspect_deg, rcs_m2) table covering 0 (nose-on) to 180
(tail-on) degrees in 15-degree steps (13 points - widened from the
original 7-point, 30-degree-step tables as of docs/superpowers/specs/
2026-11-11-dbm-radar-link-budget-design.md's RCS expansion; the original
3 presets' anchor values at 0/30/60/90/120/150/180 are unchanged, only
linearly interpolated at the 6 new intermediate points - a resolution
increase, not a value change) - real aircraft RCS patterns are
approximately symmetric left/right, so only this half needs
representing; rcs_at_aspect handles interpolation for any actual aspect
angle. The broadside bump (RCS peaking somewhere around 90 degrees, well
above both nose-on and tail-on) is a real, well-known aspect-dependence
pattern - an aircraft presents far more reflecting surface area side-on
than nose- or tail-on - not an invented shape.

Illustrative order-of-magnitude presets, not citations to a specific real
airframe. Helicopter's rotor-flash (a large, real, fluctuating RCS spike
from the rotating blades, much bigger than this static curve models) is a
known, deliberately out-of-scope simplification - flagged here the same
way this project's EOIR N50 constant disagreement is flagged in
certification/code_walkthrough/eoir.md, not silently glossed over.
"""

from dataclasses import dataclass


@dataclass
class RcsPreset:
    name: str
    aspect_curve: list[tuple[float, float]]  # (aspect_deg, rcs_m2), sorted, spanning 0-180


RCS_PRESETS: dict[str, RcsPreset] = {
    "Small fighter": RcsPreset(
        name="Small fighter",
        aspect_curve=[
            (0.0, 3.0), (15.0, 3.5), (30.0, 4.0), (45.0, 6.0), (60.0, 8.0), (75.0, 11.5), (90.0, 15.0),
            (105.0, 11.0), (120.0, 7.0), (135.0, 6.0), (150.0, 5.0), (165.0, 4.5), (180.0, 4.0),
        ],
    ),
    "Large aircraft": RcsPreset(
        name="Large aircraft",
        aspect_curve=[
            (0.0, 40.0), (15.0, 47.5), (30.0, 55.0), (45.0, 72.5), (60.0, 90.0), (75.0, 120.0), (90.0, 150.0),
            (105.0, 117.5), (120.0, 85.0), (135.0, 72.5), (150.0, 60.0), (165.0, 52.5), (180.0, 45.0),
        ],
    ),
    "Low-observable": RcsPreset(
        name="Low-observable",
        aspect_curve=[
            (0.0, 0.05), (15.0, 0.065), (30.0, 0.08), (45.0, 0.19), (60.0, 0.3), (75.0, 0.65), (90.0, 1.0),
            (105.0, 0.625), (120.0, 0.25), (135.0, 0.175), (150.0, 0.1), (165.0, 0.085), (180.0, 0.07),
        ],
    ),
    "Bomber/Transport": RcsPreset(
        name="Bomber/Transport",
        aspect_curve=[
            (0.0, 90.0), (15.0, 100.0), (30.0, 120.0), (45.0, 150.0), (60.0, 180.0), (75.0, 230.0), (90.0, 280.0),
            (105.0, 230.0), (120.0, 170.0), (135.0, 150.0), (150.0, 130.0), (165.0, 115.0), (180.0, 100.0),
        ],
    ),
    "Helicopter": RcsPreset(
        name="Helicopter",
        aspect_curve=[
            (0.0, 3.0), (15.0, 3.5), (30.0, 4.0), (45.0, 5.0), (60.0, 6.0), (75.0, 9.0), (90.0, 12.0),
            (105.0, 9.0), (120.0, 6.0), (135.0, 5.0), (150.0, 4.0), (165.0, 3.5), (180.0, 3.0),
        ],
    ),
    "UAV/Drone (small)": RcsPreset(
        name="UAV/Drone (small)",
        aspect_curve=[
            (0.0, 0.3), (15.0, 0.33), (30.0, 0.4), (45.0, 0.55), (60.0, 0.8), (75.0, 1.1), (90.0, 1.5),
            (105.0, 1.1), (120.0, 0.7), (135.0, 0.55), (150.0, 0.5), (165.0, 0.4), (180.0, 0.35),
        ],
    ),
    "Cruise missile (low-RCS)": RcsPreset(
        name="Cruise missile (low-RCS)",
        aspect_curve=[
            (0.0, 0.05), (15.0, 0.06), (30.0, 0.07), (45.0, 0.1), (60.0, 0.15), (75.0, 0.25), (90.0, 0.4),
            (105.0, 0.12), (120.0, 0.1), (135.0, 0.09), (150.0, 0.08), (165.0, 0.07), (180.0, 0.06),
        ],
    ),
}


def rcs_at_aspect(preset: RcsPreset, aspect_deg: float) -> float:
    """Linear interpolation between the two nearest table points for the
    given aspect angle (expected in [0, 180] - the caller is responsible
    for folding a full 0-360 bearing-based aspect into this range, since
    the curve is left/right symmetric by construction)."""
    curve = preset.aspect_curve
    if aspect_deg <= curve[0][0]:
        return curve[0][1]
    if aspect_deg >= curve[-1][0]:
        return curve[-1][1]
    for i in range(len(curve) - 1):
        a0, r0 = curve[i]
        a1, r1 = curve[i + 1]
        if a0 <= aspect_deg <= a1:
            t = (aspect_deg - a0) / (a1 - a0)
            return r0 + t * (r1 - r0)
    return curve[-1][1]  # unreachable given the bounds checks above, kept as a safe fallback


# -- scenario default (group D2, scenario-settings spec section 6) ------------

# The first entry of the SUT's and each Platform Profile's RCS list: "use
# the scenario's RCS" (Scenario Properties > RF > Radar Cross Section).
SCENARIO_RCS_ID = "Scenario default"
# A scenario that never set its RCS: a constant 1 m2 at every aspect.
DEFAULT_SCENARIO_RCS = {"preset": None, "m2": 1.0}
SCENARIO_RCS_M2_RANGE = (0.0001, 100000.0)


def scenario_rcs_errors(rcs) -> dict[str, str]:
    """Problems in a scenario's rf_environment["rcs"]: None, or a dict with
    preset (None = constant, else an RCS_PRESETS name) and m2 within
    SCENARIO_RCS_M2_RANGE."""
    if rcs is None:
        return {}
    if not isinstance(rcs, dict):
        return {"rcs": "Must be a table of settings."}
    errors = {}
    preset = rcs.get("preset")
    if preset is not None and not (isinstance(preset, str) and preset in RCS_PRESETS):
        errors["rcs.preset"] = "Unknown RCS preset."
    m2 = rcs.get("m2", DEFAULT_SCENARIO_RCS["m2"])
    low, high = SCENARIO_RCS_M2_RANGE
    if isinstance(m2, bool) or not isinstance(m2, (int, float)) or not low <= m2 <= high:
        errors["rcs.m2"] = f"Must be between {low:g} and {high:g} m²."
    return errors


def resolve_rcs(preset_id: str | None, scenario_rcs: dict | None) -> RcsPreset:
    """The RCS an object is seen with: its own preset when it is a known
    one; otherwise (SCENARIO_RCS_ID, None, or a saved name FlightCore no
    longer knows) the scenario's RCS - its preset, or a constant m2 as a
    flat aspect curve."""
    if preset_id in RCS_PRESETS:
        return RCS_PRESETS[preset_id]
    rcs = {**DEFAULT_SCENARIO_RCS, **(scenario_rcs or {})}
    if rcs["preset"] in RCS_PRESETS:
        return RCS_PRESETS[rcs["preset"]]
    m2 = float(rcs["m2"])
    return RcsPreset(name=f"Constant {m2:g} m²", aspect_curve=[(0.0, m2), (180.0, m2)])
