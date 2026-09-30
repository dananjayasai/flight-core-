# RWR Scope Widget — Design Spec

## Goal

B1 (`fgcore/los/antenna_array.py`, shipped) and B2 (`fgcore/los/rwr.py`,
shipped) give the SUT an 8-antenna array and a real, binary one-way
detection result per airborne emitter, but the only place that result is
currently visible is a "Yes"/"No" cell in the Emitters tab's table - one
row per emitter, with no sense of *direction*. This is sub-project **B3**,
the last piece of the three-part decomposition named in both B1's and
B2's specs: a small, always-glanceable circular display - a classic
cockpit Radar Warning Receiver scope - showing which of the SUT's own 8
antenna arcs currently has a detection, the way a real RWR scope shows a
pilot "something is illuminating you from this direction" at a glance,
without reading a table.

This spec was brainstormed without back-and-forth clarifying questions
(the user stepped away mid-decomposition and asked for forward progress
they'd review later) - every design choice below that would normally be
a one-at-a-time question is instead a recorded **Ruling**, in the same
`Ruling: <what> — <why> — <cost if wrong>` shape this session's own
subagent-driven-development work already uses for autonomous decisions.
None of this is implemented yet - per the brainstorming skill's approval
gate, this spec is written and self-reviewed but **not approved**,
waiting for sign-off before `writing-plans` is invoked.

## A real gap this spec must close first

`fgcore/gui/main_window.py`'s `_update_los_readings` already calls
`check_rwr_detection()` twice per airborne emitter per tick and stores
only the boolean:

```python
self._sut_rwr_by_marker_id: dict[int, bool] = {}
self._emitter_rwr_by_marker_id: dict[int, bool] = {}
...
self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
self._emitter_rwr_by_marker_id[marker.id] = emitter_rwr_result.detected
```

`sut_rwr_result.octant_index` - exactly the piece of information a scope
needs to know *which wedge to light up* - is computed every tick and then
discarded. This widget cannot be built without first keeping it.

**Ruling: add a new dict, don't change the existing ones.** New
`self._sut_rwr_octant_by_marker_id: dict[int, int]` (marker id ->
octant index, populated only when `sut_rwr_result.detected` is `True`),
left as a sibling of the existing `_sut_rwr_by_marker_id`, not a
replacement for it. The existing dict's shape (`dict[int, bool]`) is
already consumed by B2's shipped Emitters-tab column and already went
through task + final review - changing its type would touch reviewed,
shipped code for no reason. Both dicts are cleared and rebuilt every
tick from the same loop (matching the existing
`self._sut_rwr_by_marker_id.clear()` pattern already there), so a
removed emitter disappears from both, for free, with no separate
removal-handling code. *Cost if wrong*: a cheap follow-up merge of the
two dicts later; nothing about this ruling is hard to undo.

**Ruling: this widget shows only the "SUT RWR" direction, not "Emitter
RWR."** A real cockpit RWR scope is one aircraft's own instrument,
reading its own receiver, on its own heading - unambiguous. "Emitter
RWR" (does a given emitter detect the SUT) is a *different* aircraft's
receiver for every different emitter - there could be many emitters at
once, each with its own heading and its own independent octant frame.
Overlaying several unrelated aircraft's octant frames on one dial would
need either N separate dials or a confusing merged view, which is out of
proportion to "a dedicated circular RWR-scope widget" (singular) as
named in the B1/B2 specs. "Emitter RWR" keeps working exactly as B2
shipped it - a per-row Yes/No in the Emitters tab. *Cost if wrong*:
narrows B3's first version; adding a second, emitter-selectable scope
later is an additive follow-up to this same widget's architecture, not
a redesign.

## What the widget shows

One ring, 8 pie-slice wedges, nose-up (heading-relative, exactly like a
real RWR scope - not north-up): wedge 0 at 12 o'clock is the nose octant,
proceeding clockwise through the same octant numbering B1 already
defines. A small aircraft glyph sits at the center. The widget needs no
knowledge of the SUT's actual compass heading at all - `octant_index`
from `antenna_coverage()` is already heading-relative, so "wedge 0" is
always "dead ahead" regardless of which way the aircraft is actually
pointed.

**Dorsal/ventral, shown as one ring, not two.** B1's model isn't "16
independent zones" - it's 8 zones, each *permanently* either top- or
belly-mounted (`octant_is_dorsal(octant_index)`, a fixed fact about the
airframe, not a second live data axis). Two concentric rings would
imply detections can independently be dorsal-only or ventral-only *per
same bearing*, which isn't how B1 modeled it. **Ruling**: a single ring
of 8 wedges, each wedge's *own* fixed background shade indicating
dorsal vs. ventral (the alternating pattern B1 already establishes, so
the ring itself visibly alternates shade all the way around at rest) -
with an active detection overlaid as a bright fill/highlight only on
wedges currently reporting `True`. *Cost if wrong*: a restyle, no data
model change.

**Activation is binary, one color.** B2's own detection result is
binary (no continuous signal strength) - a wedge is either lit or not,
matching the underlying data exactly rather than inventing a fake
intensity gradient. If more than one emitter is currently detected in
the same octant, the wedge is simply "lit" (a count is not shown in v1 -
see Known Limitations).

**No range rings.** Slant range is already the Emitters tab's job
(`Range (km)` column). A bearing-only scope keeps this widget answering
one question - "which direction is a threat coming from" - rather than
duplicating numbers already shown elsewhere. **Ruling**: v1 has no
distance rings; `RwrResult.slant_range_km` already exists if a future
version wants them, so this costs nothing to add later.

**Hover tooltip.** Hovering a lit wedge shows which emitter(s) are
active there, by their existing `EmitterIdentityRegistry` label (the
same "E1"/"E2" badges already used in the Emitters tab and 2D map) -
cheap (a `mouseMoveEvent`/`QToolTip` pair) and answers "which threat is
this" without cluttering the always-visible glyph.

## Where it lives

`fgcore/gui/main_window.py` already has exactly the right pattern for
"a small glanceable live panel the user can float or dock": `_DockablePanel`
+ `_FloatingPanelWindow`, currently used for Map and 3D View
(`self._map_dockable`, `self._scene3d_dockable`, both added to
`self._docked_splitter`, both starting in their own floating window by
default). **Ruling: reuse this pattern exactly** - a third
`_DockablePanel("RWR Scope", self._rwr_scope_panel, self._on_panel_toggle)`,
its own `_FloatingPanelWindow`, added to the same `_docked_splitter`.
Zero new placement infrastructure; the existing "Dock to Main Window" /
"Pop Out" button and window-chrome handling (session 78's fix for
QDockWidget's broken minimize/maximize/close, see that class's own
docstring) apply for free. *Cost if wrong*: repositioning a widget in a
Qt layout is cheap; this is the established, working mechanism for
exactly this situation.

## Rendering approach

**Ruling: a plain `QWidget` subclass with a custom `paintEvent`**
(`QPainter.drawPie`/`drawChord` for the 8 wedges), matching
`fgcore/gui/widgets/map_view.py`'s own `MapView` - a plain
QPainter-on-QWidget with no compositor of its own - rather than a
QtWebEngine/HTML approach. A static 8-wedge gauge has no need for a
browser engine, and this sidesteps the ANGLE/Chromium-compositor quirks
already documented for the 3D view (`main.py`'s
`QTWEBENGINE_CHROMIUM_FLAGS` workaround) entirely, by construction.

## Data flow

New module `fgcore/gui/widgets/rwr_scope_panel.py`:

```python
class RwrScopePanel(QWidget):
    def set_active_octants(self, octant_labels: dict[int, list[str]]) -> None:
        """octant_labels maps octant_index (0-7) -> the EmitterIdentityRegistry
        labels (e.g. ["E1", "E3"]) of every emitter currently SUT-RWR-detected
        in that octant. An empty/missing octant index means no detection
        there right now. Triggers a repaint; does not retain any state this
        method didn't just hand it - MainWindow recomputes and calls this
        every tick, the same way EmittersPanel.refresh() already works."""
```

`MainWindow._update_los_readings`, inside the existing airborne-emitter
loop, alongside the existing `self._sut_rwr_by_marker_id[marker.id] =
sut_rwr_result.detected` line, adds:

```python
if sut_rwr_result.detected:
    self._sut_rwr_octant_by_marker_id[marker.id] = sut_rwr_result.octant_index
```

then, once per tick (after the loop, mirroring where
`self._emitters_panel.refresh(...)` is already called from `_on_sample`):
builds `octant_labels` from `self._sut_rwr_octant_by_marker_id` plus the
existing `EmitterIdentityRegistry` (for labels) and calls
`self._rwr_scope_panel.set_active_octants(octant_labels)`.

**Ruling: a direct method call, not a new Qt signal.** This codebase
already uses both patterns for different reasons: `Scene3DBridge`'s
signals cross into JS/WebEngine (a real process/engine boundary), while
`EmittersPanel.refresh(...)` is a same-process, same-thread Qt widget
called directly. `RwrScopePanel` is architecturally identical to
`EmittersPanel` here - direct call is simpler and matches precedent.
*Cost if wrong*: trivial to wrap in a signal later if some other
consumer ever needs the decoupling.

## Testing approach

No automated test suite in this project - verification is a real,
throwaway Python script, matching every prior spec's pattern, plus one
manual visual check (this is a paint-based widget; offscreen
construction proves it doesn't crash and stores state correctly, but
not that it looks right - the same honest caveat every other visual
feature in this project already carries). Required cases:

- `set_active_octants({})` followed by a repaint doesn't crash on an
  empty/no-detection state.
- `set_active_octants({0: ["E1"]})` marks wedge 0 (dorsal, nose) active;
  `set_active_octants({1: ["E2"]})` marks wedge 1 (ventral) active -
  confirms the mapping from octant index to wedge position/dorsal-
  ventral styling is wired correctly, not just "something lights up."
- Two emitters in the same octant (`{0: ["E1", "E3"]}`) still renders
  one lit wedge, not a crash or a doubled shape.
- `MainWindow`'s new `_sut_rwr_octant_by_marker_id` dict correctly omits
  an emitter whose `sut_rwr_result.detected` is `False` (real regression
  target: before this fix, the octant was being thrown away for
  *every* emitter, detected or not - confirm the fix actually captures
  it for a detected one and correctly excludes an undetected one).
- The dockable/floating toggle works via the same pattern already
  proven for Map/3D View (offscreen construction + toggle call,
  matching whatever verification script pattern B1/B2's UI tasks used
  for `_DockablePanel`-based widgets, if any exists - otherwise a new
  one following that pattern).

## Known limitations (flagged now, not discovered live and patched later)

- **No count/intensity when multiple emitters share an octant** - a
  wedge is binary lit/unlit regardless of how many active emitters are
  behind it; the hover tooltip is the only way to see "there are two."
  A future version could badge a count on the wedge itself.
- **"Emitter RWR" (an emitter detecting the SUT) has no scope of its
  own** - deliberately out of scope for this spec (see Ruling above);
  stays a per-row Yes/No column in the Emitters tab.
- **No range/distance rings** - bearing-only in v1, by design (see
  Ruling above); the data (`slant_range_km`) already exists if wanted
  later.
- **Not visually confirmed live once built** - same standing caveat
  every visual feature in this project carries; needs an actual flight
  with a detected emitter to confirm the wedge lights up in the right
  place, at the right time, styled correctly for dorsal vs. ventral.
