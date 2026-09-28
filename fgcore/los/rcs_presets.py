"""Built-in aspect-dependent radar-cross-section (RCS) presets for the
SUT/aircraft side of a detection-probability check. See
docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md's
"RCS source" decision - built-in presets + a future custom override
(the data model already carries an overrides field end to end; a UI to
edit individual numbers is deferred, YAGNI until a real need appears).

Each preset is a small (aspect_deg, rcs_m2) table covering 0 (nose-on)
to 180 (tail-on) degrees - real aircraft RCS patterns are approximately
symmetric left/right, so only this half needs representing; rcs_at_aspect
handles interpolation for any actual aspect angle. The broadside bump
(RCS peaking somewhere around 90 degrees, well above both nose-on and
tail-on) is a real, well-known aspect-dependence pattern - an aircraft
presents far more reflecting surface area side-on than nose- or
tail-on - not an invented shape.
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
            (0.0, 3.0), (30.0, 4.0), (60.0, 8.0), (90.0, 15.0),
            (120.0, 7.0), (150.0, 5.0), (180.0, 4.0),
        ],
    ),
    "Large aircraft": RcsPreset(
        name="Large aircraft",
        aspect_curve=[
            (0.0, 40.0), (30.0, 55.0), (60.0, 90.0), (90.0, 150.0),
            (120.0, 85.0), (150.0, 60.0), (180.0, 45.0),
        ],
    ),
    "Low-observable": RcsPreset(
        name="Low-observable",
        aspect_curve=[
            (0.0, 0.05), (30.0, 0.08), (60.0, 0.3), (90.0, 1.0),
            (120.0, 0.25), (150.0, 0.1), (180.0, 0.07),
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
