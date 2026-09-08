"""Stable per-airborne-emitter visual identity (session 54).

User ask: "Every airborne emitter must have a unique persistent identity"
(E1, E2, E3...) with "a unique assigned color... the same emitter identity
and color must be used consistently throughout the entire application...
The color assignment should remain stable for the lifetime of the emitter
unless the user explicitly changes it." Before this, every airborne
emitter shared exactly one color (fgcore/gui/widgets/map_view.py's
_MARKER_COLORS[MarkerKind.EMITTER_AIRBORNE]) regardless of how many were
on the map - two or more emitters were genuinely indistinguishable from
each other on the map, in their trails, and in their planned-pattern
previews (confirmed by reading map_view.py's paint methods - not a
guess), matching the user's own complaint that emitters "must never
visually blend together."

Deliberately plain Python with no Qt/PySide6 import - this registry (and
the palette below) is a single source of truth (user ask, section 14:
"one authoritative state representation... consumed by map, live
telemetry, logging, replay, analysis") shared by map_view.py (wraps each
tuple in QColor), emitters_panel.py (table cell backgrounds), and
flightlog/exporters.py (per-emitter log rows) - none of which should have
to agree on a color independently, or depend on Qt just to read a color
tuple. Pure dataclass/dict state, trivially unit-testable without a
QApplication.

Scoped to airborne emitters specifically (not static/marine/ship), which
is what every example and the section's own title in the user's request
names - those other kinds are typically single/stationary points where
kind-level coloring was never reported as a problem, so this doesn't
touch their existing rendering (avoid rewriting something not broken).
"""

from dataclasses import dataclass

# Colors picked for maximum mutual contrast against the map's dark navy
# background AND against each other - and deliberately steering clear of
# every OTHER fixed color already meaningful on the map (SUT white,
# Replay's soft lavender (190,120,255), Waypoint blue (90,170,255),
# Destination green (90,230,130), Airport gold (255,200,60), Static-
# emitter red (255,90,90), Marine light-blue (120,200,255), Ship light-
# purple (190,150,255)) so a specific emitter's own color is never
# confusable with one of those unrelated, fixed meanings.
_PALETTE: tuple[tuple[int, int, int], ...] = (
    (147, 51, 234),   # vivid violet ("E1 - Purple", matching the user's own example)
    (255, 140, 0),    # vivid orange ("E2 - Orange")
    (0, 229, 255),    # cyan ("E3 - Cyan")
    (255, 221, 51),   # gold/yellow ("E4 - Yellow")
    (255, 64, 180),   # hot pink / magenta
    (173, 255, 47),   # chartreuse / lime
    (255, 111, 97),   # coral
    (64, 224, 208),   # turquoise
    (255, 193, 7),    # amber
    (0, 150, 136),    # teal
    (255, 145, 164),  # salmon pink
    (70, 130, 220),   # steel blue
)

# Beyond one full pass through _PALETTE (session ask: "must support any
# number of emitters... without hard-coding a maximum"), later emitters
# reuse the same hues at reduced lightness so a 13th+ emitter still gets a
# color distinct from the 1st rather than an exact repeat - a real limit
# (only so many hues are mutually distinguishable at a glance) but a much
# softer one than refusing to assign a color past 12, and every emitter
# still keeps whatever it was assigned, forever, once given one.
_LIGHTNESS_STEP = 0.72


def _scale(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, round(component * factor))) for component in rgb)


def _color_for_index(index: int) -> tuple[int, int, int]:
    base = _PALETTE[index % len(_PALETTE)]
    cycle = index // len(_PALETTE)
    if cycle == 0:
        return base
    return _scale(base, _LIGHTNESS_STEP**cycle)


@dataclass(frozen=True)
class EmitterIdentity:
    """marker_id: the MapMarker.id this identity belongs to (stable for its
    lifetime - a fresh session always starts every marker id, and
    therefore every identity, from scratch, matching the app's existing
    "clean map every launch" behavior).
    index: 0-based assignment order, never reused even if an earlier
    emitter is removed - two emitters never end up sharing an index/color
    just because one was deleted in between.
    label: the short "E<n>" identity shown everywhere (n = index + 1, so
    the very first emitter placed is always E1).
    color_rgb: (r, g, b), 0-255 each - wrap in QColor(*color_rgb) for Qt
    painting, or use directly for a plain-text/CSV log."""

    marker_id: int
    index: int
    label: str
    color_rgb: tuple[int, int, int]


class EmitterIdentityRegistry:
    """One authoritative marker_id -> EmitterIdentity mapping - see this
    module's own docstring for why every consumer shares one instance
    instead of computing its own label/color independently."""

    def __init__(self) -> None:
        self._by_marker_id: dict[int, EmitterIdentity] = {}
        self._next_index = 0

    def assign(self, marker_id: int) -> EmitterIdentity:
        """Idempotent: calling this again for a marker_id that already has
        an identity returns the SAME identity rather than allocating a new
        index/color - safe to call from more than one place (e.g. both a
        map-click handler and a route-registration handler) without
        worrying about who assigns first."""
        existing = self._by_marker_id.get(marker_id)
        if existing is not None:
            return existing
        index = self._next_index
        self._next_index += 1
        identity = EmitterIdentity(marker_id, index, f"E{index + 1}", _color_for_index(index))
        self._by_marker_id[marker_id] = identity
        return identity

    def get(self, marker_id: int) -> EmitterIdentity | None:
        return self._by_marker_id.get(marker_id)

    def release(self, marker_id: int) -> None:
        """Called when an emitter is removed - purely a memory-bound
        cleanup (an all-session-long map with thousands of add/remove
        cycles shouldn't grow this dict forever). Does NOT free the index/
        color for reuse - see assign()'s own docstring on why indices are
        never recycled."""
        self._by_marker_id.pop(marker_id, None)

    def clear(self) -> None:
        """Called on disconnect/relaunch - matches every OTHER piece of
        per-session emitter state in this app (see MainWindow's own
        disconnect handler), since marker ids themselves reset too."""
        self._by_marker_id.clear()
        self._next_index = 0
