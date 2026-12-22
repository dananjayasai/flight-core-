# Code Walkthrough: the viewer process and its connection, Python side (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 365 (`fgcore/view3d/link.py`) + 70 (`tests/fake_fc3d.py`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`link.py` holds `ViewerLink`, the one class in FlightCore that knows about the viewer as a process and as a network peer. It starts `fc3d.exe` with a one-time token, listens on `127.0.0.1` for the viewer to connect back, checks the viewer's first line, then carries JSON lines both ways. It reports the viewer's life through five Qt signals (`ready`, `message`, `failed`, `stopped`, `exited`) and decides, from one place, whether an exit was asked for, a failed start, or a surprise. `View3DController` ([view3d_panel_controller.md](view3d_panel_controller.md)) is its only user.

`tests/fake_fc3d.py` is a stand-in for `fc3d.exe` that speaks the viewer's side of the protocol and draws nothing. The Python checks use it so they need no GPU and no built viewer. The message formats and the C++ end of the link are in [view3d_messages_link.md](view3d_messages_link.md); the whole design and the two traces are in [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 Module level (`link.py` lines 1-44)

Constants: `START_TIMEOUT_MS = 15000` (time from `start()` to a valid ready line), `QUIT_GRACE_MS = 3000` (time a viewer gets to end after `quit` before it is killed), `PROTOCOL_VERSION = "1"`, `_MAX_LINE_BYTES = 4 MiB` (line 37: a received line longer than this without a newline is not the protocol, and `send` refuses to write a longer one). The 4 MiB cap is the viewer's own `kMaxPending` in `viewer3d/src/link.cpp` `Link::readLoop`, which drops a longer line unread; the comment says to keep the two equal and `tests/check_view3d_bugfixes.py` asserts the C++ value is still `4u * 1024 * 1024`.

`_disconnect_all(signal)` (line 37) disconnects every slot from a Qt signal. PySide6 raises `RuntimeError` or `TypeError` (or warns, depending on version) when a signal has no slots; both are caught, so calling it on a signal with none is safe.

### 2.2 `ViewerLink.__init__(command, start_timeout_ms, quit_grace_ms, env, parent)` (line 64)

Stores the command (`[fc3d.exe]` in production, `[python, fake_fc3d.py]` in the checks), the two time limits and the extra environment variables. State: `_warned_non_finite` (message types already warned about, for `send`), `_server`, `_process`, `_socket` (the accepted connection), `_pending` (connections still waiting for their first line, each with its own byte buffer), `_buffer` (bytes received after ready, not yet a full line), `_token`, and four flags: `_is_ready`, `_stopping` (a stop was asked for, or a failure is being handled), `_failed` (failure already reported) and `_refused` (a connection with a wrong first line was refused; used only to add a hint to the time-out message). Two single-shot timers: `_start_timer` (fires `_on_start_timeout`) and `_kill_timer` (fires `_kill`).

### 2.3 Properties `running`, `is_ready`, `pid` (lines 94-106)

`running`: a process object exists and its state is not `NotRunning`. `is_ready`: true from a valid ready line until the process ends. `pid`: `processId()` or 0 when there is no process.

### 2.4 `start(extra_args)` (line 108)

Raises `RuntimeError` if a process object already exists (a programming error; `View3DController._start` checks `running` first). Otherwise it resets the flags and buffer, creates a `QTcpServer` and listens on `127.0.0.1` with port 0 (the OS picks). If listening fails it emits `failed("could not listen on 127.0.0.1: …")` and returns; nothing raises. It then makes the token (`secrets.token_hex(16)`, 128 bits), creates the `QProcess`, copies the system environment and inserts the extra variables (the class only overrides variables; it does not clear any), sends the process's standard output and error to the null device, and connects `finished` and `errorOccurred`. The command line is `command[1:] + ["--port", <port>, "--token", <token>] + extra_args`. It starts the process and the 15 s start timer. The port and token are on the command line, so any local user who can list processes can read them; the token only keeps a stray program from being taken for the viewer (see section 3).

### 2.5 `send(message)` (line 146)

Returns False, sending nothing, when there is no accepted socket, the link is not ready, or the socket is not connected. Otherwise it serialises with `json.dumps(message, separators=(",", ":"), allow_nan=False) + "\n"`. `allow_nan=False` makes Python raise `ValueError` for NaN or infinity, which have no JSON form (the viewer would reject the whole line and the picture would stop updating). The error is caught, a warning naming the message `type` is logged once per type (`_warned_non_finite`), and `send` returns False. Never raises. The line is then encoded as UTF-8; when it is longer than `_MAX_LINE_BYTES` without its newline (line 166), a warning naming the type and the size is logged once per type (`_warned_too_long`) and `send` returns False, because the viewer would drop the line unread. The controller marks a message as sent (`_last_scene`, `_last_masks`, `_last_terrain`, `_last_terrain_ui`) only when `send` returns True, so a refused one is built and tried again on the next change or tick (bug-hunt fix, 2026-12-22; before, the line was written, the viewer dropped it, and FlightCore never resent it). Otherwise the line is written and `send` returns True. The write is queued by Qt and flushed on the event loop.

### 2.6 `stop()` (line 160)

Asks the viewer to end; emits nothing. If no process is running it only closes the network side. Otherwise it sets `_stopping` and stops the start timer. If the viewer is not ready yet there is no connection to send `quit` on, so it kills the process at once and closes the network (`_on_finished` stays silent because `_stopping` is set); `exited` still follows. If ready, it sends `{"type":"quit"}`, flushes the socket, and starts the kill timer (3 s): a viewer that does not end by then is killed through `_kill`. Calling `stop()` twice restarts the kill timer and sends `quit` again (harmless; listed in section 3).

### 2.7 `stop_blocking()` (line 178)

For FlightCore's own shutdown, when no event loop will run afterwards. It remembers whether the link was ready, calls `stop()`, waits up to 500 ms for the `quit` bytes to be written, then `process.waitForFinished` for the grace period (3 s), or only 2 s when the viewer was killed before ready. If it still has not ended it logs a warning, calls `process.kill()` and waits 2 s more. Only that one PID is ever touched.

### 2.8 `_on_new_connection()` (line 198)

Runs for each incoming TCP connection. If a viewer has already been accepted, the new connection is aborted at once. Otherwise it is held in `_pending` with an empty buffer, and its `readyRead` and `disconnected` signals are connected (the latter drops it from `_pending`).

### 2.9 `_on_pending_data(sock)` (line 210)

Reads a held connection's first line. If a stop was requested meanwhile, the connection is aborted (a viewer being killed is never accepted). Bytes are appended to the connection's buffer; with no newline yet, a buffer over 4 MiB aborts the connection and a shorter one waits for more. With a newline, the line is parsed as JSON. It is accepted only when it is an object with `type == "ready"`, `token` equal to this run's token, and `hwnd` an `int` that is not a `bool`. Anything else logs a warning, sets `_refused`, and aborts that connection; the server keeps listening, so the real viewer can still connect. On acceptance: the held entry is removed, its `readyRead` slots are replaced by `_on_data`, every other held connection is aborted and `_pending` cleared, `disconnected` is connected to `_on_socket_lost`, the server is closed (nothing else can connect), `_is_ready` is set, the start timer stopped, a version other than `"1"` logged as a warning, and `ready(hwnd)` emitted. Bytes that arrived after the first newline (`rest`) become the start of `_buffer` and `_drain_lines` runs once, so an early message in the same packet is not lost.

### 2.10 `_on_data()` and `_drain_lines()` (lines 260, 267)

`_on_data` appends what the socket has and drains. `_drain_lines` splits `_buffer` at each `\n`; each line is parsed with `json.loads`; a JSON object whose `type` is a string is emitted as `message(dict)`; anything else (bad JSON, a number, a missing or non-string `type`) is logged (first 200 bytes) and skipped. After the loop, a remaining buffer over 4 MiB with no newline is dropped with a warning. The loop re-partitions the whole buffer per line, which is quadratic for a buffer holding thousands of short lines (see section 3); real traffic is a few messages per read.

### 2.11 `_on_socket_lost()` (line 285)

The connection closed. If the process is still running and nobody asked for the stop, a warning is logged and the kill timer started: the viewer ends on its own when it loses the link, and is killed after 3 s if it does not.

### 2.12 `_on_start_timeout()` and `_fail(reason)` (lines 294, 303)

If no valid ready line has arrived when the start timer fires, `_fail` is called with "the viewer did not answer within 15 s", plus " (a connection with a wrong token was refused)" when `_refused` is set. `_fail` reports a failure once: it returns if `_failed` is already set; otherwise sets `_failed` and `_stopping`, stops the timer, logs an error, kills the process, closes the network side and emits `failed(reason)`.

### 2.13 `_kill()` (line 316)

Logs a warning and calls `QProcess.kill()` on this link's own process, only if it is still running. This is the only place a viewer is killed from a timer or a failure.

### 2.14 `_on_process_error(error)` (line 322)

Only `QProcess.FailedToStart` is handled (the program is missing or cannot run). It drops the process reference (Qt never emits `finished` for that case) and calls `_fail("could not start …")`. Because `finished` never comes, `exited` is not emitted for this case (see section 3).

### 2.15 `_on_finished(exit_code, exit_status)` (line 346)

The process ended. It stops both timers, remembers whether the link had been ready, whether a stop was asked for and whether a failure was already reported. If there is an accepted socket it waits up to 100 ms for data (`waitForReadyRead`, line 358), appends whatever the socket holds to `_buffer` and runs `_drain_lines`, so lines the viewer wrote just before exiting are still emitted. The viewer sends its final `camera_pose` right before it exits, and Qt usually reports `finished` before that line's `readyRead`; during `stop_blocking` no event loop runs at all (bug-hunt fix, 2026-12-22: before, the pose was dropped on every FlightCore quit and on most closes; `tests/check_view3d_bugfixes.py` check 2). Then it closes the network, calls `deleteLater` on the process and clears the reference, clears `_is_ready`, and logs the exit code. Then, only when the stop was not asked for and no failure was reported:
- not ready yet: sets `_failed` and emits `failed("the viewer exited before it was ready (exit code N)")`;
- was ready: emits `stopped(closed_by_user)` where `closed_by_user` is true for a normal exit with code 0 (plan ruling 4: exit 0 nobody asked for means the user closed the viewer's own window), false for a crash or a lost link.

Last of all, on every process end, it emits `exited()`. It is emitted after the process reference is cleared and after `failed` or `stopped`, so a slot connected to it may call `start()` again. `View3DController` uses it to start a fresh viewer when the user reopens the 3D View during the 3 s quit grace.

### 2.16 `_close_network()` (line 352)

Aborts every held connection and clears `_pending`; disconnects, aborts and `deleteLater`s the accepted socket; closes and `deleteLater`s the server. Called from `stop`, `_fail` and `_on_finished`.

### 2.17 `tests/fake_fc3d.py`: `send(sock, message)` and `main()` (lines 25, 30)

`send` writes one JSON line. `main` reads `--port` and `--token` from the arguments and `FAKE_FC3D_MODE` from the environment:

| Mode | What the fake does |
|---|---|
| `ok` (default) | Connects, sends `ready` (hwnd 12345), reads lines until `quit`, exits 0. |
| `silent` | Never connects; sleeps 60 s (the start time-out must fire). |
| `badtoken` | Connects and sends `ready` with a wrong token, then waits. |
| `crash` | Sends `ready`, exits with code 3 after 0.5 s. |
| `userclose` | Sends `ready`, exits 0 after 0.5 s. |
| `ignorequit` | Sends `ready`, then ignores `quit` (FlightCore must kill it). |
| `chatty` | Sends `ready`, then one each of `selected`, an `edit` position, an `edit` facing, `key` F11 and `camera_pose`, then a line that is not JSON and a message of unknown type, then behaves like `ok`. |
| `finalpose` | Like `ok`, but on `quit` sends a `camera_pose` (lat 20, lon 80) and exits at once, as `fc3d.exe`'s `App::run` does. |

`FAKE_FC3D_RECORD`, when set, names a file that each received line is appended to; the checks read it to see what FlightCore sent. The fake exits 4 when FlightCore closes the connection (as the real viewer does). It writes its lines with default `json.dumps`, so it never exercises `allow_nan=False` on its side.

## 3. Known limitations

- `exited` is not emitted after `FailedToStart` (Qt never emits `finished` there). `View3DController._stop_pending` can therefore stay true after a failed start; this is harmless because the next `open()` finds `link.running` false and starts a fresh viewer.
- `stop()` called twice re-sends `quit` and restarts the kill timer.
- The `_drain_lines` loop copies the buffer once per line (`bytes(buffer).partition`), quadratic for a buffer holding a very large number of short lines. A 4 MiB cap bounds it.
- `json.loads` raising `RecursionError` on a deeply nested line is not caught (only `ValueError` is). The viewer never sends nested JSON.
- Refused connections are aborted but stay parented to the server object until the server is deleted at the end of the start.
- The token and port are visible on the process command line to other local users. The check protects against a stray local program connecting first, not against a hostile local user.
- The checks start the fake with `sys.executable`, which on some Windows installs is a launcher stub rather than the interpreter.
- `check_view3d_link.py` check 9 has an odd `else 1` port fallback and the file's docstring does not list checks 9 to 12 (Task 7 minors, deferred).
- No requirement IDs trace to this file (see `INDEX.md`'s scope-gap note).

## 4. Verification

`tests/check_view3d_link.py` (236 lines, Qt offscreen, no window, no GPU; prints `VIEW3D_LINK_OK`) runs thirteen checks against `tests/fake_fc3d.py` (the twelve E1 checks below, plus E2's check 13, which drives the terrain tools through a real MainWindow and controller):
1. Normal start: `ready` carries hwnd 12345; a sent message arrives; a message holding NaN makes `send` return False and writes nothing; `stop()` sends `quit`, the process ends and no `stopped` signal comes; `send` after stop refuses.
2. A silent viewer gives the "did not answer within 1.5 s" reason and is killed.
3. A wrong token is refused, the link is never ready, the reason mentions the refused connection, and the process is killed.
4. A crash after ready gives `stopped(False)` and no `failed`.
5. The user closing the viewer (exit 0 nobody asked for) gives `stopped(True)`.
6. A viewer that ignores `quit` is killed after the grace period (0.5 s in the check).
7. Viewer messages arrive in order (`selected`, `edit`, `edit`, `key`, `camera_pose`, `mystery`), the line that is not JSON is skipped and the unknown type is still passed on.
8. `stop_blocking` returns in under 4 s with the process gone, even when the viewer ignores `quit`.
9. A raw socket with a wrong token while the viewer is starting is closed and never ready; after ready, a second connection is refused or closed and the link stays ready.
10. A program that does not exist gives exactly one `failed` and nothing else.
11. `stop()` before ready ends the process within 1.5 s with no signal, a viewer that would connect during the stop is never accepted, and `stop_blocking` before ready returns in under 2.5 s.
12. `exited()` fires once after a requested stop (which emits neither `failed` nor `stopped`), and `start()` called from that slot gives a second, ready viewer.

The Task 7 report records the real `fc3d.exe` becoming ready in 2.1 s and ending after `quit` in 0.6 s. The 4 MiB line cap and the "refused-token" suffix path through a real time-out are covered only by checks 3 and 9 above. `tests/check_view3d_bugfixes.py` (prints `VIEW3D_BUGFIXES_OK`) checks that `send` refuses a line one byte over 4 MiB and accepts one exactly at it, and that the `finalpose` fake's last `camera_pose` is emitted after both `stop_blocking()` and `stop()`.

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `ViewerLink` is the one class that knows the viewer as a process and a network peer, and it decides in one place whether an end was asked for, a failed start or a surprise, reported through five signals (`ready`, `message`, `failed`, `stopped`, `exited`).
- The listener is on `127.0.0.1` at an OS-picked port with a 128-bit token (`secrets.token_hex(16)`), and a connection is accepted only if its first line is `ready` with the right token and an integer `hwnd` that is not a bool; then the server stops accepting, so nothing else can connect.
- `send` serialises with `allow_nan=False` and catches the `ValueError`: a message holding NaN or infinity is not sent and one warning per message type is logged, so a bad value never reaches the viewer as a line it would reject.
- `send` refuses a line over the viewer's 4 MiB limit and returns False, so the controller retries it instead of counting a line the viewer dropped as sent; `_on_finished` reads what the socket still holds, so the viewer's final `camera_pose` is saved on close and on quit.
- A viewer that ignores `quit` is killed after 3 s by its own PID, and `stop_blocking` has bounded waits (about 0.5 s, 3 s or 2 s, then a 2 s kill wait), so FlightCore's shutdown cannot hang on the viewer.
- A 15 s start time-out turns a viewer that never connects into a `failed` signal with a reason, with a hint when a wrong-token connection was refused.
- `tests/fake_fc3d.py` has nine modes (`ok`, `silent`, `badtoken`, `crash`, `userclose`, `ignorequit`, `chatty`, E2's `terrain`, and `finalpose`), so the thirteen checks in `check_view3d_link.py` run with no GPU and no built viewer.
- `exited` is emitted last, after `failed` or `stopped` and after the process reference is cleared, so a slot can safely call `start()` again.

**Cons and limits**

- `exited` is not emitted after `FailedToStart` (Qt never emits `finished` there), so the controller's `_stop_pending` can stay true after a failed start.
- The token and port are visible on the process command line to other local users; the check stops a stray local program connecting first, not a hostile local user.
- `_drain_lines` copies the buffer once per line, which is quadratic for a buffer of very many short lines (bounded by the 4 MiB cap), and `json.loads` raising `RecursionError` on deeply nested input is not caught.
- `stop()` called twice re-sends `quit` and restarts the kill timer, and refused connections stay parented to the server object until it is deleted.
- No check sends the link a received line over 4 MiB, and the fake writes its lines with default `json.dumps`, so it never exercises `allow_nan=False` on its side.
- `_on_finished` waits up to 100 ms for the socket on every exit, including a crash with nothing left to read; the 4 MiB limit is a copy of the C++ constant, kept equal by a comment and a check, not by a shared definition.
- A message over 4 MiB is refused every time it is built (the scene every 500 ms), with one warning per type; nothing shrinks it, so the viewer keeps its last copy until the message gets smaller.
- The checks start the fake with `sys.executable`, which on some Windows installs is a launcher stub; `check_view3d_link.py` check 9 has an odd `else 1` port fallback and the file's docstring does not list checks 9 to 13.
- The link is tied to `QProcess` and `QTcpServer`, so it can run only inside a Qt application.
