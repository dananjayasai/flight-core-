"""Stable per-emitter visual identity, for every emitter kind.

Each emitter gets a unique, persistent identity (a short label - "A1",
"A2", ... for airborne, "S1", "S2", ... for static, and so on per kind -
see _LABEL_PREFIX) and color that stay fixed for the emitter's lifetime,
so a given emitter is consistently identifiable across the map, its
trail, its planned-pattern preview, live telemetry, logging, replay, and
the RWR Scope. Without a per-emitter color, every emitter of the same
kind would render identically (the single shared color in
fgcore/gui/widgets/map_view.py's _MARKER_COLORS[kind]), making two or
more emitters of the same kind visually indistinguishable from each
other on the map.

Session 97: generalized from airborne-only ("E1"/"E2") to every emitter
kind, each with its own prefix and its own independent numbering - a
static emitter's number has nothing to do with how many airborne
emitters exist. Numbering per kind also now reuses the lowest freed
number immediately (see assign()'s own docstring) instead of
incrementing forever, so removing and re-adding emitters doesn't make
the numbers climb indefinitely.

Deliberately plain Python with no Qt/PySide6 import: this registry (and
the palette below) is the single source of truth shared by map_view.py
(wraps each tuple in QColor), emitters_panel.py (table cell backgrounds),
and flightlog/exporters.py (per-emitter log rows) - none of which should
have to agree on a color independently, or depend on Qt just to read a
color tuple. Pure dataclass/dict state, trivially unit-testable without a
QApplication.
"""

import heapq
from dataclasses import dataclass

from fgcore.mapping.models import MarkerKind

# Each emitter kind gets its own single/short prefix and its own
# independent number sequence - "SH" for ship (not "H") so the label
# reads literally as "ship" rather than needing a mnemonic.
_LABEL_PREFIX: dict[MarkerKind, str] = {
    MarkerKind.EMITTER_AIRBORNE: "A",
    MarkerKind.EMITTER_STATIC: "S",
    MarkerKind.EMITTER_MARINE: "M",
    MarkerKind.EMITTER_SHIP: "SH",
}

# Colors picked for maximum mutual contrast against the map's dark navy
# background AND against each other - and deliberately steering clear of
# every OTHER fixed color already meaningful on the map (SUT white,
# Replay's soft lavender (190,120,255), Waypoint blue (90,170,255),
# Destination green (90,230,130), Airport gold (255,200,60)) so a
# specific emitter's own color is never confusable with one of those
# unrelated, fixed meanings. Shared across every kind - each kind's own
# numbering starts at index 0 independently (see assign()), so e.g. the
# first static emitter and the first airborne emitter can both land on
# palette[0] (vivid violet); their different label prefix and different
# map glyph shape are what disambiguate them, not color exclusivity.
_PALETTE: tuple[tuple[int, int, int], ...] = (
    (147, 51, 234),   # vivid violet
    (255, 140, 0),    # vivid orange
    (0, 229, 255),    # cyan
    (255, 221, 51),   # gold/yellow
    (255, 64, 180),   # hot pink / magenta
    (173, 255, 47),   # chartreuse / lime
    (255, 111, 97),   # coral
    (64, 224, 208),   # turquoise
    (255, 193, 7),    # amber
    (0, 150, 136),    # teal
    (255, 145, 164),  # salmon pink
    (70, 130, 220),   # steel blue
)

# A kind's numbering has no hard-coded maximum. Beyond one full pass
# through _PALETTE, later emitters of that same kind reuse the same hues
# at reduced lightness so e.g. a 13th airborne emitter still gets a color
# distinct from the 1st rather than an exact repeat - a real limit (only
# so many hues are mutually distinguishable at a glance) but a much
# softer one than refusing to assign a color past 12.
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
    kind: which emitter kind this identity was assigned under - needed by
    release() to return this identity's index to the RIGHT kind's free
    pool (each kind numbers independently, see assign()).
    index: 0-based position within this kind's own numbering - may be a
    reused (previously freed) index, not necessarily this kind's highest
    ever assigned.
    label: the short per-kind identity shown everywhere (e.g. "A3" for
    the airborne emitter currently holding airborne index 2 - n = index +
    1, so the first emitter of a given kind is always numbered 1).
    color_rgb: (r, g, b), 0-255 each - wrap in QColor(*color_rgb) for Qt
    painting, or use directly for a plain-text/CSV log."""

    marker_id: int
    kind: MarkerKind
    index: int
    label: str
    color_rgb: tuple[int, int, int]


class EmitterIdentityRegistry:
    """One authoritative marker_id -> EmitterIdentity mapping - see this
    module's own docstring for why every consumer shares one instance
    instead of computing its own label/color independently."""

    def __init__(self) -> None:
        self._by_marker_id: dict[int, EmitterIdentity] = {}
        self._next_index_by_kind: dict[MarkerKind, int] = {}
        # Indices release() has freed, one min-heap per kind - assign()
        # drains the lowest one first (see assign()'s own docstring).
        self._free_indices_by_kind: dict[MarkerKind, list[int]] = {}

    def assign(self, marker_id: int, kind: MarkerKind) -> EmitterIdentity:
        """Idempotent: calling this again for a marker_id that already has
        an identity returns the SAME identity rather than allocating a new
        index/color - safe to call from more than one place without
        worrying about who assigns first.

        Reuses the lowest number release() has freed for this kind, if
        any, rather than always incrementing - so removing an emitter and
        adding a new one of the same kind gets the lowest available
        number back (e.g. remove A1, add a new airborne emitter, it
        becomes A1 again) instead of the numbers climbing forever. This
        is safe for history: every persisted record that references a
        label (fgcore.flightlog.database's pattern_events table, this
        app's Chain Log export) stores it as a snapshot string taken AT
        THE TIME the event happened, alongside a separate, permanent
        marker_id column/field - a label being reused later by a
        different emitter never changes what an already-written row
        means, and export_excel's own sheet-naming already has a
        collision-guard (falls back to a marker-id-qualified name) for
        the case where two groups would otherwise share a display name."""
        existing = self._by_marker_id.get(marker_id)
        if existing is not None:
            return existing
        free = self._free_indices_by_kind.setdefault(kind, [])
        if free:
            index = heapq.heappop(free)
        else:
            index = self._next_index_by_kind.get(kind, 0)
            self._next_index_by_kind[kind] = index + 1
        prefix = _LABEL_PREFIX.get(kind, "E")
        identity = EmitterIdentity(marker_id, kind, index, f"{prefix}{index + 1}", _color_for_index(index))
        self._by_marker_id[marker_id] = identity
        return identity

    def get(self, marker_id: int) -> EmitterIdentity | None:
        return self._by_marker_id.get(marker_id)

    def release(self, marker_id: int) -> None:
        """Called when an emitter is removed - pops its identity and
        returns its index to its own kind's free pool for the next
        assign() of that kind to reuse (see assign()'s own docstring for
        why reuse is safe). A marker_id with no identity (never assigned,
        or already released) is a no-op."""
        identity = self._by_marker_id.pop(marker_id, None)
        if identity is not None:
            heapq.heappush(self._free_indices_by_kind.setdefault(identity.kind, []), identity.index)

    def clear(self) -> None:
        """Called on disconnect/relaunch - matches every OTHER piece of
        per-session emitter state in this app (see MainWindow's own
        disconnect handler), since marker ids themselves reset too."""
        self._by_marker_id.clear()
        self._next_index_by_kind.clear()
        self._free_indices_by_kind.clear()
