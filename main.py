"""Entry point: launches FlightCore.

See README.md for how to launch FlightGear itself so this app has
something to connect to.

Before the app starts, two log files are opened in logs/ next to this file:
- flightcore.log: every WARNING and ERROR the app logs (Python's logging
  module), plus any uncaught Python error with its traceback.
- flightcore_crash.log: written by faulthandler when the process dies hard
  (a Qt fatal error such as "QThread: Destroyed while thread is still
  running", an access violation); it holds the Python stack of every thread
  at that moment, which is the only record of where a hard crash happened.
"""

import faulthandler
import logging
import sys
import threading
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent / "logs"


def _start_logging() -> None:
    """Opens both log files (appending, so earlier runs are kept) and routes
    uncaught errors from the main thread and from worker threads into
    flightcore.log as well as the console."""
    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(LOG_DIR / "flightcore.log", encoding="utf-8"), logging.StreamHandler()],
    )
    logging.getLogger("flightcore").warning("FlightCore starting")
    # The file object must stay open for the life of the process: faulthandler
    # writes to its descriptor directly when a fatal signal arrives.
    crash_file = open(LOG_DIR / "flightcore_crash.log", "a", encoding="utf-8")
    faulthandler.enable(file=crash_file, all_threads=True)

    def log_uncaught(exc_type, exc, tb):
        logging.getLogger("flightcore").error("Uncaught error", exc_info=(exc_type, exc, tb))

    sys.excepthook = log_uncaught
    threading.excepthook = lambda args: log_uncaught(args.exc_type, args.exc_value, args.exc_traceback)

    # Qt's own fatal errors (qFatal, e.g. "QThread: Destroyed while thread is
    # still running") end the process on Windows without raising a signal
    # faulthandler can catch, so this handler writes the message and every
    # thread's Python stack to the crash log itself before Qt stops the
    # process. Qt warnings go to flightcore.log; the console still shows all.
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    def on_qt_message(kind, context, message):
        print(message, file=sys.stderr)
        if kind == QtMsgType.QtFatalMsg:
            crash_file.write(f"\n=== Qt fatal error: {message}\n")
            crash_file.flush()
            faulthandler.dump_traceback(file=crash_file, all_threads=True)
            crash_file.flush()
            logging.getLogger("flightcore").critical("Qt fatal error: %s (stacks in flightcore_crash.log)", message)
        elif kind in (QtMsgType.QtCriticalMsg, QtMsgType.QtWarningMsg):
            logging.getLogger("qt").warning(message)

    qInstallMessageHandler(on_qt_message)


if __name__ == "__main__":
    _start_logging()
    from fgcore.gui.app import main

    sys.exit(main())
