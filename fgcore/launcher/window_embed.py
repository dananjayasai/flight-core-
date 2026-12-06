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
_kernel32 = ctypes.windll.kernel32

_kernel32.GetCurrentThreadId.restype = wintypes.DWORD
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.AttachThreadInput.restype = wintypes.BOOL
_user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_user32.SetFocus.restype = wintypes.HWND
_user32.SetFocus.argtypes = [wintypes.HWND]
_user32.ShowCursor.restype = ctypes.c_int
_user32.ShowCursor.argtypes = [wintypes.BOOL]
_user32.ReleaseCapture.restype = wintypes.BOOL
_user32.ShowWindow.restype = wintypes.BOOL
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetForegroundWindow.restype = wintypes.BOOL
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]

# GetWindowLongPtrW/SetWindowLongPtrW return/accept a pointer-sized value
# (LONG_PTR - 8 bytes on 64-bit Windows). ctypes.windll defaults every
# function's restype/argtypes to plain 32-bit c_int unless told otherwise,
# which would silently truncate the style bits on any 64-bit machine (i.e.
# every real FlightGear install this project targets), so both are
# declared explicitly here.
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
_SW_RESTORE = 9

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


def _get_window_thread_id(hwnd: int) -> int:
    pid = wintypes.DWORD()
    thread_id = _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return thread_id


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
    """Explicitly sets a foreign window's client-area size. Qt's
    QWidget.createWindowContainer is documented to keep the wrapped
    QWindow's geometry in sync with the container widget's own size
    automatically, and that generally does work - but this project's
    embedded window isn't Qt-created at all, it's a raw foreign HWND
    wrapped via QWindow.fromWinId() pointing at an OpenSceneGraph-owned
    native window (see this module's own docstring), and Qt's resize
    propagation to a fromWinId()-wrapped foreign window is less reliable
    than for a window Qt actually created - not something documented as
    guaranteed either way. Calling SetWindowPos directly, from
    FlightGearViewContainer.set_render_window/resizeEvent, makes the sync
    explicit and no longer dependent on that automatic path.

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
    documented failure mode from VLC-in-Qt embedding prior art).

    A plain `SetFocus(hwnd)` reliably does nothing the first time it's
    called: `SetFocus` can only move focus to a window on the CALLING
    thread's own input queue, and FlightGear's render window belongs to
    fgfs.exe's own thread, a completely different queue - so a bare call
    is silently a no-op regardless of how many times or from where it's
    called, since Windows' foreground-lock rules gate which thread is
    even allowed to steal focus outside of direct user input.

    The standard, documented fix (MSDN's own recommendation for "set
    focus to a window owned by a different thread"): briefly attach the
    two threads' input queues with AttachThreadInput before calling
    SetFocus, then detach again immediately after - this is exactly the
    shared-input-queue mechanism Windows requires for focus (and, not
    coincidentally, mouse capture and cursor visibility - see
    recover_cursor_from_embedded_window below) to move cleanly between
    windows owned by different threads/processes, regardless of
    foreground-lock timing. Detaching is unconditional (`finally`) so a
    failed attach or a SetFocus exception never leaves the two threads
    permanently linked."""
    target_thread_id = _get_window_thread_id(hwnd)
    current_thread_id = _kernel32.GetCurrentThreadId()
    attached = False
    if target_thread_id and target_thread_id != current_thread_id:
        attached = bool(_user32.AttachThreadInput(current_thread_id, target_thread_id, True))
    try:
        _user32.SetFocus(wintypes.HWND(hwnd))
    finally:
        if attached:
            _user32.AttachThreadInput(current_thread_id, target_thread_id, False)


def bring_window_to_front(hwnd: int) -> None:
    """Brings a still-separate, not-yet-embedded FlightGear window to the
    front of the desktop (the "Show FlightGear" button the old
    setup window had, used only before FlightGear's window has been
    embedded into FlightCore - see flightgear_view_container.py). This is
    NOT the thread-input-attach dance set_window_focus above needs: that
    one hands keyboard focus to a window already embedded as a child
    inside this process's own window, which Windows' ordinary focus APIs
    can't reach on their own. This is the opposite, much more ordinary
    case - activating another still-independent top-level window, which
    is exactly ShowWindow(SW_RESTORE) (undo a minimize, if any) followed
    by SetForegroundWindow. Windows' foreground-lock rules normally block
    a background process from stealing focus like this, but allow it
    when the call happens in direct response to the user's own input
    (clicking "Show FlightGear") - calling this from anywhere else
    (e.g. a timer) would likely silently fail to actually raise the
    window, per MSDN's own documented restriction."""
    _user32.ShowWindow(wintypes.HWND(hwnd), _SW_RESTORE)
    _user32.SetForegroundWindow(wintypes.HWND(hwnd))


def recover_cursor_from_embedded_window(hwnd: int) -> None:
    """Click-and-drag "look around" inside FlightGear's own 3D view is a
    standard built-in feature (see this module's own docstring for the
    render window's real class name literally encoding "with cursor"/
    "without cursor" - OSG itself hides the OS cursor for this) that
    calls Win32's own ShowCursor(FALSE)/SetCapture() to hide the pointer
    and capture mouse movement for the duration of the drag, then is
    supposed to reverse both on release. Those calls happen on
    FlightGear's OWN thread/window, and - exactly like set_window_focus's
    focus issue above - Windows only reliably delivers the follow-up
    focus-loss/button-release notification that would normally trigger
    the reverse when the two threads' input queues are attached; without
    that, the hide/capture can survive past the drag and past the mouse
    leaving FlightGear's embedded area entirely, into the rest of
    FlightCore's own UI, where the cursor stays invisible and effectively
    still "belongs" to the foreign window until enough raw movement
    eventually breaks it loose.

    Called whenever FlightCore's own UI regains the user's attention away
    from the embedded view (see FlightGearViewContainer.deactivate/clear)
    - does, deliberately by hand, what AttachThreadInput would otherwise
    have let happen on its own: ReleaseCapture() (bridged the same way
    set_window_focus bridges SetFocus, since capture is exactly the same
    kind of per-thread-queue shared state) to force-drop any stray mouse
    capture the embedded window might still be holding, then ShowCursor
    (TRUE) enough times to guarantee Windows' own per-thread display
    counter is back at zero-or-above on FlightCore's thread regardless of
    how many times FlightGear's thread separately decremented its own -
    harmless if the cursor was never actually hidden (each extra TRUE call
    beyond zero is a no-op once the counter is non-negative), so this is
    safe to call defensively any time the user's attention leaves the
    embedded view, not just when the bug is suspected."""
    target_thread_id = _get_window_thread_id(hwnd)
    current_thread_id = _kernel32.GetCurrentThreadId()
    attached = False
    if target_thread_id and target_thread_id != current_thread_id:
        attached = bool(_user32.AttachThreadInput(current_thread_id, target_thread_id, True))
    try:
        _user32.ReleaseCapture()
    finally:
        if attached:
            _user32.AttachThreadInput(current_thread_id, target_thread_id, False)
    # Bounded, not a single call: ShowCursor's per-thread counter can be
    # decremented more than once by a single stuck drag (or by more than
    # one), so one extra TRUE isn't guaranteed to cross back to >= 0 - 10
    # is far more than any real click-drag sequence should ever need,
    # cheap, and harmless once already non-negative (see docstring above).
    for _ in range(10):
        if _user32.ShowCursor(True) >= 0:
            break
