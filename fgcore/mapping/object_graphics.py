"""Per-object graphics: the 2D Graphics / 3D Graphics settings of one emitter
or the SUT (docs/superpowers/specs/2026-12-24-object-graphics-design.md).

ObjectGraphics holds every setting; each field may be None, which means
"today's look" (the automatic colour, the kind's glyph, the usual label...),
so an object nobody has styled draws exactly as before. The settings are for
display only: nothing here is read by detection, line of sight or the
Emitters table.

graphics_from_dict is the one way in from a scenario file or the database. It
is lenient (a field of the wrong type or out of range is dropped, never a
crash) and it bounds what it keeps (at most MAX_CONTOURS rings, each
0.1-2000 km, a 40-character label...), so a hand-edited file can neither crash
FlightCore nor make it, or the 3D viewer, draw millions of things.

No Qt here: the 2D Map, the Properties pages, the scenario validator and the
3D scene feed all share it."""

import math
import re
from dataclasses import dataclass, fields, replace

from fgcore.fonts import FONT_SIZES

LABEL_MODES = ("name", "short_id", "both", "custom", "off")
SYMBOLS = ("circle", "square", "diamond", "triangle", "star", "cross")
SYMBOL_SIZES = {"small": 0.7, "medium": 1.0, "large": 1.4}  # glyph scale factor
CONTOUR_STYLES = ("solid", "dashed")
MAX_CONTOURS = 10
CONTOUR_KM_RANGE = (0.1, 2000.0)
LINE_WIDTH_RANGE = (1, 5)
MAX_LABEL_CHARS = 40
_COLOUR_RE = re.compile(r"#[0-9a-fA-F]{6}")
# Control characters (newlines, tabs, escapes) never belong in a one-line label.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class ObjectGraphics:
    """One object's graphics settings; None in any field = today's look.

    colour: "#rrggbb" for the symbol, label, rings, trail and route.
    show: False hides the object from the 2D Map (and the 3D View unless
      show_3d says otherwise).
    label_mode: one of LABEL_MODES; label_text is the text for "custom".
    symbol / symbol_size: the 2D glyph and its size (emitters only).
    line_width: trail and route line width in pixels, 1-5.
    contours_km: extra range rings, sorted, distinct; contour_style,
      contour_labels and contour_ticks say how they are drawn.
    show_3d / label_3d / route_3d: the 3D View's own switches (show_3d None
      follows show; label_3d and route_3d None mean on).
    label_font: which scenario font the label uses, "small" / "medium" /
      "large" (fgcore/fonts.py, group D2); None = Medium. Contour labels
      use one size smaller."""

    colour: str | None = None
    show: bool | None = None
    label_mode: str | None = None
    label_text: str | None = None
    symbol: str | None = None
    symbol_size: str | None = None
    line_width: int | None = None
    contours_km: tuple[float, ...] | None = None
    contour_style: str | None = None
    contour_labels: bool | None = None
    contour_ticks: bool | None = None
    show_3d: bool | None = None
    label_3d: bool | None = None
    route_3d: bool | None = None
    label_font: str | None = None


_ENUMS = {"label_mode": LABEL_MODES, "symbol": SYMBOLS, "symbol_size": tuple(SYMBOL_SIZES),
          "contour_style": CONTOUR_STYLES, "label_font": FONT_SIZES}
_BOOLS = ("show", "contour_labels", "contour_ticks", "show_3d", "label_3d", "route_3d")


def graphics_to_dict(graphics: ObjectGraphics) -> dict:
    """The settings as a JSON-ready dict; unset fields are left out, so an
    unstyled object stores {}."""
    out = {}
    for f in fields(ObjectGraphics):
        value = getattr(graphics, f.name)
        if value is not None:
            out[f.name] = list(value) if f.name == "contours_km" else value
    return out


def _clean_contours(value: object) -> tuple[float, ...] | None:
    """A list of distances -> sorted distinct finite values inside
    CONTOUR_KM_RANGE, at most MAX_CONTOURS (the first ones given); anything
    that isn't a list gives None."""
    if not isinstance(value, (list, tuple)):
        return None
    low, high = CONTOUR_KM_RANGE
    kept = []
    for item in value[:MAX_CONTOURS * 4]:  # a bounded look at the list, however long it is
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            continue
        km = float(item)
        if math.isfinite(km) and low <= km <= high and km not in kept:
            kept.append(km)
        if len(kept) == MAX_CONTOURS:
            break
    return tuple(sorted(kept))


def graphics_from_dict(data: object) -> ObjectGraphics | None:
    """graphics_to_dict's form back. Not a dict gives None (no graphics). Each
    field is kept only when it has the right type and is in range (section 4
    of the spec); everything else is dropped, so the object falls back to
    today's look for that field."""
    if not isinstance(data, dict):
        return None
    kept = {}
    colour = data.get("colour")
    if isinstance(colour, str) and _COLOUR_RE.fullmatch(colour):
        kept["colour"] = colour
    for name, allowed in _ENUMS.items():
        if data.get(name) in allowed:
            kept[name] = data[name]
    for name in _BOOLS:
        if isinstance(data.get(name), bool):
            kept[name] = data[name]
    text = data.get("label_text")
    if isinstance(text, str):
        kept["label_text"] = _CONTROL_RE.sub("", text[:MAX_LABEL_CHARS * 4]).strip()[:MAX_LABEL_CHARS]
    width = data.get("line_width")
    low, high = LINE_WIDTH_RANGE
    if isinstance(width, int) and not isinstance(width, bool) and low <= width <= high:
        kept["line_width"] = width
    contours = _clean_contours(data.get("contours_km"))
    if contours is not None:
        kept["contours_km"] = contours
    return ObjectGraphics(**kept)


def validate_graphics(graphics: ObjectGraphics) -> dict[str, str]:
    """Field -> message for settings graphics_from_dict would not keep (the
    Properties pages show these; their widgets mostly can't produce them)."""
    errors = {}
    if graphics.label_mode == "custom" and not (graphics.label_text or "").strip():
        errors["label_text"] = "Type the label text, or choose another label."
    back = graphics_from_dict(graphics_to_dict(graphics))
    for f in fields(ObjectGraphics):
        if getattr(back, f.name) != getattr(graphics, f.name) and f.name not in errors:
            errors[f.name] = {
                "colour": "Colour must be #rrggbb.",
                "line_width": "Line width must be 1-5.",
                "contours_km": f"Up to {MAX_CONTOURS} different contours, each 0.1-2000 km.",
                "label_text": f"Label text: up to {MAX_LABEL_CHARS} characters on one line.",
            }.get(f.name, "Not a valid setting.")
    return errors


def label_for(graphics: ObjectGraphics | None, name: str, short_id: str | None) -> str:
    """The 2D label text: per label_mode, "" for off. Unset mode is "both"
    ("A1 Bandit", today's label); without a short id, both and short_id fall
    back to the name."""
    mode = (graphics.label_mode if graphics is not None else None) or "both"
    if mode == "off":
        return ""
    if mode == "custom":
        return (graphics.label_text or "").strip() or name
    if mode == "short_id" and short_id:
        return short_id
    if mode == "both" and short_id:
        return f"{short_id} {name}"
    return name


def label_3d_for(graphics: ObjectGraphics | None, name: str, short_id: str | None) -> str:
    """The 3D label text: "" when label_3d is off; the name when the mode is
    unset or "both" (the 3D View has always shown just the name); otherwise
    label_for's text."""
    if graphics is not None and graphics.label_3d is False:
        return ""
    if graphics is None or graphics.label_mode in (None, "both"):
        return name
    return label_for(graphics, name, short_id)


def effective_show(graphics: ObjectGraphics | None, in_3d: bool = False) -> bool:
    """Whether the object is drawn: show (default on); in the 3D View, show_3d
    when set, else show."""
    if graphics is None:
        return True
    if in_3d and graphics.show_3d is not None:
        return graphics.show_3d
    return graphics.show is not False


def with_changes(graphics: ObjectGraphics | None, **changes) -> ObjectGraphics:
    """graphics (or blank settings) with some fields replaced."""
    return replace(graphics or ObjectGraphics(), **changes)
