"""Windows-only Win32 interop for embedding FlightGear's own render window
inside FlightCore's window - stdlib `ctypes` only, no new dependency (see
requirements.txt's deliberately minimal PySide6/openpyxl list).

FlightGear renders through OpenSceneGraph's GraphicsWindowWin32 on Windows,
a plain native window with an OpenGL context - not something Qt-based, so
it can't be reached through Qt's own API. Confirmed from OpenSceneGraph's
own source (src/osgViewer/GraphicsWindowWin32.cpp): the window class name
is dynamically generated as "OSG Graphics Window for Win32 [<pid>] with
cursor" (or "... without cursor"), which is what find_flightgear_render_window
below matches against - reliable because it's scoped to the exact child
process id FlightCore itself launched, not a title/text match that could
collide with something else.

Qt's QWindow.fromWinId()/QWidget.createWindowContainer() is the documented
mechanism for wrapping a foreign HWND like the one this module finds - see
fgcore/gui/widgets/flightgear_view_container.py for that half.

Windows-only by construction (ctypes.windll doesn't exist elsewhere) -
consistent with the rest of this project, which is already Windows-only
throughout (PowerShell launch script, %APPDATA%\\flightgear.org paths).
"""

import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32

# GetWindowLongPtrW/SetWindowLongPtrW return/accept a pointer-sized value
# (LONG_PTR - 8 bytes on 64-bit Windows). ctypes.windll defaults every
# function's restype/argtypes to plain 32-bit c_int unless told otherwise,
# which silently truncates the style bits on any 64-bit machine (i.e.
# every real FlightGear install this project targets) - declared
# explicitly here instead of hitting that as a live bug.
_LONG_PTR = ctypes.c_ssize_t
_user32.GetWindowLongPtrW.restype = _LONG_PTR
_user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetWindowLongPtrW.restype = _LONG_PTR
_user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, _LONG_PTR]

_GWL_STYLE = -16
_WS_CAPTION = 0x00C00000
_WS_SYSMENU = 0x00080000
_WS_THICKFRAME = 0x00040000
_SWP_NOMOVE = 0x0002
_SWP_NOSIZE = 0x0001
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020

# The exact prefix OpenSceneGraph's GraphicsWindowWin32 builds its class
# name from (see module docstring) - matched with startswith() rather than
# full equality since the real name also encodes the pid and a cursor-
# visibility suffix that aren't otherwise useful to us.
_RENDER_WINDOW_CLASS_PREFIX = "OSG Graphics Window for Win32"

_EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _get_window_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(wintypes.HWND(hwnd), buf, 256)
    return buf.value


def _get_window_process_id(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return pid.value


def _enumerate_top_level_windows() -> list[int]:
    """One-shot, non-blocking enumeration of every top-level window handle
    currently open - the raw material find_flightgear_render_window()
    filters down. Kept separate so the filtering logic (the part that
    actually needs testing) can be exercised directly against a fake list
    of (hwnd, pid, class_name) tuples without calling real Win32 APIs."""
    handles: list[int] = []

    def _callback(hwnd, _lparam):
        handles.append(int(hwnd))
        return True

    _user32.EnumWindows(_EnumWindowsProc(_callback), 0)
    return handles


def find_flightgear_render_window(pid: int) -> int | None:
    """Finds FlightGear's actual 3D render window among the (possibly
    several, e.g. a console window too) windows owned by the given process
    id - None if it hasn't appeared yet (FlightGear takes 30-90s to load;
    callers are expected to poll this from a QTimer, not block on it)."""
    for hwnd in _enumerate_top_level_windows():
        if _get_window_process_id(hwnd) != pid:
            continue
        if _get_window_class_name(hwnd).startswith(_RENDER_WINDOW_CLASS_PREFIX):
            return hwnd
    return None


def select_render_window(windows: list[tuple[int, int, str]], pid: int) -> int | None:
    """The pure filtering logic behind find_flightgear_render_window(),
    factored out so it's testable without real Win32 calls: windows is a
    list of (hwnd, owner_pid, class_name) tuples."""
    for hwnd, owner_pid, class_name in windows:
        if owner_pid == pid and class_name.startswith(_RENDER_WINDOW_CLASS_PREFIX):
            return hwnd
    return None


def strip_window_decorations(hwnd: int) -> None:
    """Removes the title bar/system menu/resize border from a foreign
    window before embedding it - without this, FlightGear's own native
    chrome renders inside the embedded area, which looked wrong in the
    closest prior art found (a DaVinci Resolve-in-PyQt5 embed hit the
    exact same symptom and fixed it the same way)."""
    style = _user32.GetWindowLongPtrW(wintypes.HWND(hwnd), _GWL_STYLE)
    style &= ~(_WS_CAPTION | _WS_SYSMENU | _WS_THICKFRAME)
    _user32.SetWindowLongPtrW(wintypes.HWND(hwnd), _GWL_STYLE, style)
    _user32.SetWindowPos(
        wintypes.HWND(hwnd), None, 0, 0, 0, 0,
        _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOZORDER | _SWP_FRAMECHANGED,
    )


def resize_window(hwnd: int, width: int, height: int) -> None:
    """Explicitly sets a foreign window's client-area size (session 16) -
    added after the user reported the embedded FlightGear view looking
    "squeezed", not filling the space it actually had available. Qt's
    QWidget.createWindowContainer is documented to keep the wrapped
    QWindow's geometry in sync with the container widget's own size
    automatically, and that generally does work - but this project's
    embedded window isn't Qt-created at all, it's a raw foreign HWND
    wrapped via QWindow.fromWinId() pointing at an OpenSceneGraph-owned
    native window (see this module's own docstring), and relying on that
    automatic path alone left the actual size behind reality often enough
    to be a real complaint (most likely: Qt's own resize propagation to a
    fromWinId()-wrapped foreign window is less reliable than for a window
    Qt actually created, not something documented as guaranteed either
    way). Calling SetWindowPos directly, from
    FlightGearViewContainer.set_render_window/resizeEvent, makes the sync
    explicit and no longer dependent on that assumption.

    0/0 for x/y (position) since this only ever resizes an already-
    embedded child window that createWindowContainer already positioned
    correctly within its parent - SWP_NOMOVE keeps that position, only the
    size changes. SWP_NOZORDER/SWP_NOACTIVATE avoid this resize call
    itself snatching keyboard focus away mid-resize (separate from
    set_window_focus() above, which does that deliberately on purpose)."""
    _user32.SetWindowPos(
        wintypes.HWND(hwnd), None, 0, 0, width, height,
        _SWP_NOMOVE | _SWP_NOZORDER | _SWP_NOACTIVATE,
    )


def set_window_focus(hwnd: int) -> None:
    """Forwards keyboard focus to the embedded foreign window - Qt's own
    focus system has no visibility into a window it didn't create, so
    without this, clicking into the embedded view doesn't actually hand
    FlightGear the keyboard and flight controls silently go nowhere (the
    documented failure mode from VLC-in-Qt embedding prior art)."""
    _user32.SetFocus(wintypes.HWND(hwnd))
