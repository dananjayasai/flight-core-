import sys
from pathlib import Path

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets.scenario_setup_window import ScenarioSetupWindow

_STYLE_PATH = Path(__file__).resolve().parent / "theme.qss"
_ICONS_DIR = Path(__file__).resolve().parent / "icons"
_APP_ICON_PATH = _ICONS_DIR / "flightcore_logo.ico"


def main() -> int:
    app = QApplication(sys.argv)
    # One UI font for every widget (spec section 8). Segoe UI ships with
    # Windows; nothing is downloaded. Numeric readouts pick their
    # monospace face in theme.qss.
    app.setFont(QFont("Segoe UI", 10))
    if _APP_ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(_APP_ICON_PATH)))
    # QSS url(...) paths resolve relative to the process's current working
    # directory, not theme.qss's own location - substituting an absolute
    # path here means icons still resolve correctly no matter where/how
    # main.py gets launched from (a plain "python main.py" from the repo
    # root happens to work either way, but e.g. an IDE "run" button that
    # uses a different cwd would otherwise silently show blank icons).
    stylesheet = _STYLE_PATH.read_text(encoding="utf-8").replace(
        "{ICONS_DIR}", _ICONS_DIR.as_posix()
    )
    app.setStyleSheet(stylesheet)
    setup_window = ScenarioSetupWindow()
    setup_window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
