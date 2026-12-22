# Code Walkthrough: the viewer's log and window (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 16 (`viewer3d/src/log.h`) + 28 (`log.cpp`) + 25 (`window.h`) + 46 (`window.cpp`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`log` gives every other file one place to write its record (`spdlog::info/warn/error`) once `openLog` has made a file logger the default. `window` creates the viewer's own native Win32 window and the OpenGL context OSG draws into. The window starts hidden: FlightCore embeds it in its Qt frame with `QWindow::fromWinId`, or tells the viewer to show it as its own top-level window. `log` is in the `fc3dcore` library; `window` is in the `fc3d` program (it needs OSG). Overall design: [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 `openLog(path)` (`log.cpp`)

If `path` is empty it uses `<temp dir>/fc3d.log`. It then creates a multi-threaded file logger named `fc3d` with `spdlog::basic_logger_mt(name, file, truncate=true)`. `truncate=true` empties the file, so each run has its own log. The pattern is `[%Y-%m-%d %H:%M:%S.%e] [%l] %v`, and `flush_on(info)` writes every line of level info or above to disk at once, so a crash never loses the last messages. The logger becomes the default. The multi-threaded sink matters because the link's reader thread logs too. If the file cannot be opened, spdlog throws `spdlog_ex`; the catch installs a null logger as the default, so logging goes nowhere and the viewer still runs. FlightCore passes `--log` (default `<repo>/fc3d.log`).

### 2.2 `createHiddenWindow(width, height)` (`window.cpp`)

Registers a window class `FlightCore3DView` with style `CS_OWNDC` (a private device context, which OpenGL needs), the default window procedure (`DefWindowProcW`; OSG replaces it when the context is made), the arrow cursor and the module's instance handle. `RegisterClassExW` is called every time and fails harmlessly if the class already exists. `AdjustWindowRect` grows the rectangle by the `WS_OVERLAPPEDWINDOW` frame so the client area is exactly `width` x `height` pixels. `CreateWindowExW` makes a window titled "FlightCore 3D View" with `WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS` at `CW_USEDEFAULT`. It is not shown (no `ShowWindow` here), so it is hidden. Returns the handle, or null on failure.

### 2.3 `createContext(hwnd, vsync)` (`window.cpp`)

Reads the client rectangle (at least 1 x 1 pixel) and fills `osg::GraphicsContext::Traits`: position 0,0; no window decoration; double buffered; `vsync` as passed; 24-bit depth; 8-bit stencil. `inheritedWindowData` is set to `osgViewer::GraphicsWindowWin32::WindowData(hwnd)`, which tells OSG to draw into the existing window instead of making its own, and to subclass its window procedure so resize, mouse and key messages reach `osgViewer`. Returns what `osg::GraphicsContext::createGraphicsContext` returns (null on failure). `App::init` passes `vsync = !selftest`.

## 3. Known limitations

- `createHiddenWindow` does not check whether `RegisterClassExW` failed for a reason other than "already registered"; a real failure would show up as `CreateWindowExW` returning null.
- The window is created as a top-level window and is only parented later by FlightCore (`QWindow::fromWinId` plus `SetParent`). Between creation and embedding it is hidden, so nothing flashes, but an embedding that fails leaves it to `showStandalone`.
- Vsync is on in interactive mode, so a frame can wait up to one display refresh (16.7 ms at 60 Hz). That time is part of the sample-to-pixels latency in [view3d_overview.md](view3d_overview.md).
- If no log file can be opened the viewer logs nothing, and FlightCore's failure message that names the log file would point to a file that does not exist.

## 4. Verification

- No Catch2 test covers `log` or `window`.
- `fc3d --selftest` creates the window and context through `App::init` and renders into an off-screen frame-buffer object; the `terrain` and `imagery` lines pass only when a context exists. The Task 1 report shows the log written with the DTED file count and the imagery folder.
- `tests/check_view3d_embed.py` (Task 9) embeds the real window in a Qt frame, which exercises the hidden-window and `WindowData` path with a visible window.

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `openLog` uses a multi-threaded spdlog sink with `flush_on(info)`, so the link's reader thread can log safely and a crash does not lose the last messages.
- `truncate=true` gives each run its own log file, so a log always belongs to one run.
- If the log file cannot be opened, `openLog` installs a null logger and the viewer still runs.
- `createHiddenWindow` uses `AdjustWindowRect` so the client area is exactly the requested size, and the window stays hidden until FlightCore embeds it, so nothing flashes.
- `createContext` passes `WindowData(hwnd)` so OSG draws into the existing window and receives its resize, mouse and key messages, which is what allows FlightCore's Qt embedding.
- Both files are small, and the window and context path is exercised by the self-test and by `tests/check_view3d_embed.py`.

**Cons and limits**

- No Catch2 test covers `log` or `window`; they are checked only by the self-test and the embed check.
- `createHiddenWindow` ignores `RegisterClassExW`'s result (it assumes a failure means "already registered"), so a real failure shows only as `CreateWindowExW` returning null.
- `window.cpp` is Win32-only code (`CreateWindowExW`, `GraphicsWindowWin32`), so the viewer cannot be built for another operating system.
- Vsync is on in interactive mode, so a frame can wait up to one display refresh (16.7 ms at 60 Hz), which adds to the sample-to-pixels latency.
- If no log file can be opened the viewer logs nothing, and FlightCore's failure message would name a log file that does not exist.
- The window is created top-level and only parented later by FlightCore; a failed embedding leaves it to `showStandalone`.
