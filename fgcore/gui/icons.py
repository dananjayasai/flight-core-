"""FlightCore's own icon set: hand-written SVGs in fgcore/gui/icons/
(24x24, theme text colour), loaded through QIcon via Qt's SVG image
plugin. Nothing is downloaded or taken from another product. Call icon()
only after QApplication exists."""

from functools import lru_cache
from pathlib import Path

# Importing QtSvg loads Qt6Svg.dll up front. Without it, Qt's SVG icon
# engine is not found when QIcon opens a .svg file and every icon comes
# back null, so this import is needed even though QtSvg is never used by
# name here.
from PySide6 import QtSvg  # noqa: F401  (imported for its side effect only)
from PySide6.QtGui import QIcon

ICONS_DIR = Path(__file__).resolve().parent / "icons"

ICON_NAMES: tuple[str, ...] = (
    "new", "open", "save", "insert", "reset", "step_back", "play", "pause", "step_forward", "reverse",
    "slower", "faster", "aircraft", "sut", "facility", "ship", "marine", "waypoint", "destination", "airport",
    "radar", "sensor", "scenario", "properties", "delete", "rename", "zoom_to", "follow", "connect",
    "disconnect", "layout_split", "layout_map", "layout_3d", "timeline", "help", "warning", "launch", "exit",
    "screenshot",
)


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    """The QIcon for fgcore/gui/icons/<name>.svg, cached so every caller
    shares one instance. Raises FileNotFoundError for a name with no
    file, so a typo fails loudly instead of showing a blank button."""
    path = ICONS_DIR / f"{name}.svg"
    if not path.is_file():
        raise FileNotFoundError(f"no icon named {name!r} in {ICONS_DIR}")
    return QIcon(str(path))
