"""Check: the start-up splash screen (fgcore/gui/splash.py).

1. The splash picture is the right size and the logo loads.
2. track_imports moves the bar while modules import, never past 95%,
   and removes its finder afterwards (also when an import fails).
3. set_progress clamps to 0..1 and keeps the last message.
4. Every in-app icon loads, and its dark outline makes it readable on a
   light background (fgcore/gui/icons.py).

Prints SPLASH_OK when everything passes. Runs offscreen; nothing is shown.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from fgcore.gui import splash as splash_module  # noqa: E402
from fgcore.gui.icons import ICONS_DIR, icon  # noqa: E402
from fgcore.gui.splash import Splash, track_imports  # noqa: E402

# 1. Picture and logo.
splash = Splash()
assert splash.pixmap().width() == splash_module.WIDTH and splash.pixmap().height() == splash_module.HEIGHT
assert splash_module.LOGO_PATH.is_file()

# 2. The bar follows imports. Importing a fresh batch of stdlib modules
# grows sys.modules by well over _STEP_MODULES.
seen = []
original = splash.set_progress
splash.set_progress = lambda fraction, message=None: (seen.append(fraction), original(fraction, message))
before = list(sys.meta_path)
with track_imports(splash):
    import email.mime.multipart  # noqa: F401
    import xml.dom.minidom  # noqa: F401
    import http.server  # noqa: F401
assert seen, "the bar never moved during the imports"
assert all(0.0 < f <= 0.95 for f in seen), seen
assert seen == sorted(seen), seen
assert sys.meta_path == before, "finder left behind"
try:
    with track_imports(splash):
        import fgcore_no_such_module  # noqa: F401
except ImportError:
    pass
assert sys.meta_path == before, "finder left behind after a failed import"
splash.set_progress = original

# 3. Clamping and the message.
splash.set_progress(1.7, "Done")
assert splash.fraction == 1.0 and splash.status == "Done"
splash.set_progress(-1.0)
assert splash.fraction == 0.0 and splash.status == "Done"


# 4. Icons: each loads, and on white its darkest pixel is dark (the
# outline) while on the theme's dark background it still shows light.
def darkest_and_lightest(name: str, background: str) -> tuple[int, int]:
    image = QImage(24, 24, QImage.Format_ARGB32)
    image.fill(QColor(background))
    painter = QPainter(image)
    icon(name).paint(painter, 0, 0, 24, 24)
    painter.end()
    values = [QColor(image.pixel(x, y)).lightness() for x in range(24) for y in range(24)]
    return min(values), max(values)


names = sorted(path.stem for path in ICONS_DIR.glob("*.svg"))
assert len(names) >= 40, names
for name in names:
    assert not icon(name).isNull(), name
    dark, _ = darkest_and_lightest(name, "#ffffff")
    assert dark < 110, f"{name}: no dark outline on white (darkest {dark})"
    _, light = darkest_and_lightest(name, "#070b11")
    assert light > 150, f"{name}: invisible on the dark theme (lightest {light})"

print("SPLASH_OK")
