"""FlightCore's own icon set: hand-written SVGs in fgcore/gui/icons/
(24x24, theme text colour), drawn through Qt's SVG renderer. Nothing is
downloaded or taken from another product. Call icon() only after
QApplication exists.

The glyphs are light grey for the dark theme, which would nearly vanish on
anything light (a Windows dialog, a light row). So icon() draws each one
with a thin dark outline: a copy of the glyph filled with the theme's
window colour, stamped one pixel out in all eight directions behind the
glyph. On the dark theme the outline matches the background and can't be
seen; on a light background it frames the glyph so it stays readable."""

from functools import lru_cache
from pathlib import Path

# Importing QtSvg loads Qt6Svg.dll up front. Without it, Qt's SVG icon
# engine is not found when QIcon opens a .svg file and every icon comes
# back null, so this import is needed even though QtSvg is never used by
# name here.
from PySide6 import QtSvg  # noqa: F401  (imported for its side effect only)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ICONS_DIR = Path(__file__).resolve().parent / "icons"

ICON_NAMES: tuple[str, ...] = (
    "new", "open", "save", "insert", "reset", "step_back", "play", "pause", "step_forward", "reverse",
    "slower", "faster", "aircraft", "sut", "facility", "ship", "marine", "waypoint", "destination", "airport",
    "radar", "sensor", "scenario", "properties", "delete", "rename", "zoom_to", "follow", "connect",
    "disconnect", "layout_map", "layout_3d", "timeline", "help", "warning", "launch", "exit",
    "screenshot",
)


# The outline colour: the theme's window background, almost opaque.
_OUTLINE = QColor(7, 11, 17, 230)
# Pixel sizes each icon is pre-drawn at (menus 16, toolbars 20-24, the
# Insert dialog 32-48, and the in-between sizes Windows display scaling
# asks for); QIcon picks the nearest one for any other size.
_SIZES = (16, 20, 24, 32, 36, 48)
# The eight one-pixel offsets the outline is stamped at.
_OFFSETS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0))


def _outlined(renderer: QSvgRenderer, size: int) -> QPixmap:
    """The SVG drawn at size x size pixels with its dark outline behind it."""
    glyph = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    glyph.fill(Qt.transparent)
    painter = QPainter(glyph)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter)
    painter.end()
    # The outline stamp: the glyph's shape (its alpha) in the outline colour.
    stamp = glyph.copy()
    painter = QPainter(stamp)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
    painter.fillRect(stamp.rect(), _OUTLINE)
    painter.end()
    result = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    for dx, dy in _OFFSETS:
        painter.drawImage(dx, dy, stamp)
    painter.drawImage(0, 0, glyph)
    painter.end()
    return QPixmap.fromImage(result)


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    """The QIcon for fgcore/gui/icons/<name>.svg, cached so every caller
    shares one instance. Raises FileNotFoundError for a name with no
    file, so a typo fails loudly instead of showing a blank button."""
    path = ICONS_DIR / f"{name}.svg"
    if not path.is_file():
        raise FileNotFoundError(f"no icon named {name!r} in {ICONS_DIR}")
    renderer = QSvgRenderer(str(path))
    result = QIcon()
    for size in _SIZES:
        result.addPixmap(_outlined(renderer, size))
    return result
