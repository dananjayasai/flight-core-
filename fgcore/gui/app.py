import sys
from pathlib import Path

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from fgcore.gui.splash import Splash, track_imports

_STYLE_PATH = Path(__file__).resolve().parent / "theme.qss"
_ICONS_DIR = Path(__file__).resolve().parent / "icons"
_APP_ICON_PATH = _ICONS_DIR / "flightcore_logo.ico"
# FlightCore's own Windows app ID. Without one, Windows files FlightCore's
# windows under pythonw.exe, so the taskbar groups them with Python and a
# pinned FlightCore shows the Python logo. The installer's shortcuts carry
# the same ID (installer/flightcore.iss), so pinning a shortcut and the
# running app land on one taskbar button with the FlightCore logo.
APP_USER_MODEL_ID = "FlightCore.FlightCore"


def _set_windows_app_id() -> None:
    """Tells Windows this process is FlightCore (APP_USER_MODEL_ID).
    Must run before the first window exists. Does nothing off Windows."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def main() -> int:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    # One UI font for every widget (spec section 8). Segoe UI ships with
    # Windows; nothing is downloaded. Numeric readouts pick their
    # monospace face in theme.qss.
    app.setFont(QFont("Segoe UI", 10))
    if _APP_ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(_APP_ICON_PATH)))
    # The splash shows first; then the Welcome window's import pulls in
    # the whole app (the slow part of start-up) while the splash's bar
    # follows it.
    splash = Splash()
    splash.show()
    splash.set_progress(0.02, "Loading FlightCore...")
    with track_imports(splash):
        from fgcore.gui.widgets.welcome_window import WelcomeWindow
    splash.set_progress(0.97, "Opening the Welcome window...")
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
    welcome = WelcomeWindow()
    welcome.show_welcome()
    splash.set_progress(1.0)
    splash.finish(welcome)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
