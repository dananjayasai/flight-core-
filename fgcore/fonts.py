"""Scenario label fonts (STK group D2, docs/superpowers/specs/
2026-12-25-scenario-settings-design.md section 4): Scenario Properties >
2D Graphics > Fonts and 3D Graphics > Fonts. Each view has three fonts,
Small / Medium / Large (family, size, bold, italic); the 3D View also has
a text outline. Object labels use Medium unless their Label font says
otherwise; their contour labels use one size smaller.

Stored as ScenarioInfo.fonts = {"2d": {...}, "3d": {...}}, each view a
dict of "small" / "medium" / "large" -> {"family", "size", "bold",
"italic"} (2D sizes in points, 3D in pixels), plus "outline" ->
{"style", "colour"} in "3d". Any missing part takes DEFAULT_FONTS'.
Pure Python, no Qt: the map view turns a spec into a QFont itself.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache

FONT_SIZES = ("small", "medium", "large")
OUTLINE_STYLES = ("none", "thin", "thick")
# osgText halo offset of each outline style (a fraction of the glyph size); "none" draws none.
OUTLINE_OFFSETS = {"none": 0.0, "thin": 0.07, "thick": 0.14}
# Size limits: 2D in points, 3D in pixels.
SIZE_RANGES = {"2d": (4, 48), "3d": (6, 96)}
MAX_FAMILY_CHARS = 64


def _font(family: str, size: int) -> dict:
    return {"family": family, "size": size, "bold": False, "italic": False}


DEFAULT_FONTS = {
    "2d": {"small": _font("Segoe UI", 7), "medium": _font("Segoe UI", 8), "large": _font("Segoe UI", 11)},
    "3d": {"small": _font("Arial", 12), "medium": _font("Arial", 14), "large": _font("Arial", 20),
           "outline": {"style": "thin", "colour": "#000000"}},
}
_COLOUR_RE = re.compile(r"#[0-9a-fA-F]{6}")


def font_value(fonts: dict | None, view: str, size: str | None) -> dict:
    """One font of a view ("2d"/"3d") as a full {"family", "size", "bold",
    "italic"} dict: the scenario's (fonts = ScenarioInfo.fonts, may be
    None) over the default. size None means Medium (an object's default)."""
    size = size or "medium"
    stored = ((fonts or {}).get(view) or {}).get(size) or {}
    return {**DEFAULT_FONTS[view][size], **stored}


def outline_value(fonts: dict | None) -> dict:
    """The 3D label outline {"style", "colour"}, the scenario's over the default."""
    return {**DEFAULT_FONTS["3d"]["outline"], **(((fonts or {}).get("3d") or {}).get("outline") or {})}


def smaller(size: str | None) -> str:
    """The size one step down from size (None = Medium): a contour label's
    font next to its object's label. Small stays Small."""
    index = FONT_SIZES.index(size or "medium")
    return FONT_SIZES[max(index - 1, 0)]


def fonts_errors(data) -> dict[str, str]:
    """Field key -> message for a scenario's fonts block; never raises.
    None (never set) is fine; any part may be left out."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        return {"fonts": "Must be a table of settings."}
    errors = {}
    for view, entries in data.items():
        if view not in DEFAULT_FONTS:
            errors[f"fonts.{view}"] = "Unknown view (2d or 3d)."
            continue
        if not isinstance(entries, dict):
            errors[f"fonts.{view}"] = "Must be a table of settings."
            continue
        low, high = SIZE_RANGES[view]
        for size, spec in entries.items():
            where = f"fonts.{view}.{size}"
            if size == "outline" and view == "3d":
                if not isinstance(spec, dict):
                    errors[where] = "Must be a table of settings."
                    continue
                if spec.get("style", "thin") not in OUTLINE_STYLES:
                    errors[f"{where}.style"] = "Must be none, thin or thick."
                colour = spec.get("colour", "#000000")
                if not (isinstance(colour, str) and _COLOUR_RE.fullmatch(colour)):
                    errors[f"{where}.colour"] = "Must be a colour like #000000."
                continue
            if size not in FONT_SIZES:
                errors[where] = "Unknown font (small, medium or large)."
                continue
            if not isinstance(spec, dict):
                errors[where] = "Must be a table of settings."
                continue
            family = spec.get("family", "x")
            if not (isinstance(family, str) and 0 < len(family.strip()) <= MAX_FAMILY_CHARS):
                errors[f"{where}.family"] = f"Must be a font name of 1-{MAX_FAMILY_CHARS} characters."
            value = spec.get("size", low)
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                errors[f"{where}.size"] = f"Must be a whole number from {low} to {high}."
            for key in ("bold", "italic"):
                if not isinstance(spec.get(key, False), bool):
                    errors[f"{where}.{key}"] = "Must be on or off."
    return errors


# -- font files for the 3D View (group D2 Task 4) --------------------------------

_FONTS_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"


@lru_cache(maxsize=1)
def _registry_fonts() -> dict[str, str]:
    """Registry name -> font file path for every installed font: the
    machine-wide key, then the per-user one (Windows 10+ per-user installs).
    A relative value is a file in the Windows Fonts folder. Empty off
    Windows. Read once per run (fonts installed meanwhile need a restart)."""
    try:
        import winreg
    except ImportError:
        return {}
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    found = {}
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, _FONTS_KEY) as key:
                index = 0
                while True:
                    try:
                        name, value, _type = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    index += 1
                    if isinstance(value, str):
                        found[name.lower()] = value if os.path.isabs(value) else os.path.join(fonts_dir, value)
        except OSError:
            continue
    return found


def font_file(family: str, bold: bool, italic: bool, _fonts: dict[str, str] | None = None) -> str:
    """The .ttf/.otf file of an installed font: the registry entry
    "<family>[ Bold][ Italic] (TrueType)" (or OpenType), falling back to
    the family's regular face, then to Arial. The file is read by the 3D
    View from disk; nothing is downloaded."""
    fonts = _registry_fonts() if _fonts is None else _fonts
    style = " ".join(part for part, on in (("Bold", bold), ("Italic", italic)) if on)
    for name in ([f"{family} {style}"] if style else []) + [family, "Arial"]:
        for kind in ("(TrueType)", "(OpenType)"):
            path = fonts.get(f"{name} {kind}".lower())
            if path and os.path.isfile(path):
                return path
    return os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")


def scene_fonts(fonts: dict | None) -> dict:
    """The 3D scene message's font fields from a scenario's fonts (None =
    the defaults): {"fonts": {"small"/"medium"/"large": {"file", "size_px"}},
    "outline": {"style", "colour"}}, each font's file found on disk by
    font_file."""
    out = {}
    for size in FONT_SIZES:
        spec = font_value(fonts, "3d", size)
        out[size] = {"file": font_file(spec["family"], spec["bold"], spec["italic"]), "size_px": spec["size"]}
    return {"fonts": out, "outline": outline_value(fonts)}
