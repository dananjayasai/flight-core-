"""A stand-in for fc3d.exe in the Python checks. It speaks the viewer's
side of the 3D View protocol (docs/superpowers/plans/
2026-12-16-osgearth-3d-view-e1.md, Task 2) without drawing anything.

Started like the real viewer (--port N --token T, other flags ignored).
FAKE_FC3D_MODE picks its behaviour:
    ok          connect, send ready (hwnd 12345), read lines until quit, exit 0
    silent      never connect (FlightCore's start time-out must fire)
    badtoken    connect and send ready with a wrong token, then wait
    crash       send ready, then exit with code 3 after 0.5 s
    userclose   send ready, then exit 0 after 0.5 s (the user closed it)
    ignorequit  send ready, then ignore quit (FlightCore must kill it)
    chatty      send ready, then one of each viewer message, one bad line
                and one unknown type, then behave like ok
    terrain     send ready, then a terrain click at 13.335, 77.61 right away; once a terrain_ui
                with one outline has arrived, select that outline, move it by +0.001 degrees
                of latitude, send Undo, then one malformed gesture; then behave like ok
    finalpose   like ok, but on quit send a camera_pose (lat 20, lon 80) and exit at once, as
                fc3d.exe's App::run does
FAKE_FC3D_RECORD, when set, is a file each received line is appended to.
Exits 4 when FlightCore closes the connection (as fc3d.exe does)."""

import json
import os
import socket
import sys
import time


def send(sock: socket.socket, message: dict) -> None:
    """Writes one JSON line."""
    sock.sendall((json.dumps(message) + "\n").encode("utf-8"))


def main() -> int:
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    port, token = int(args["--port"]), args["--token"]
    mode = os.environ.get("FAKE_FC3D_MODE", "ok")
    record = os.environ.get("FAKE_FC3D_RECORD")
    if mode == "silent":
        time.sleep(60)
        return 0
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    if mode == "badtoken":
        send(sock, {"type": "ready", "token": "wrong", "hwnd": 1, "version": "1"})
        time.sleep(60)
        return 0
    send(sock, {"type": "ready", "token": token, "hwnd": 12345, "version": "1"})
    if mode in ("crash", "userclose"):
        time.sleep(0.5)
        return 3 if mode == "crash" else 0
    if mode == "chatty":
        send(sock, {"type": "selected", "id": "7"})
        send(sock, {"type": "edit", "id": "7", "lat": 13.1, "lon": 77.2})
        send(sock, {"type": "edit", "id": "7", "facing_deg": 90})
        send(sock, {"type": "key", "key": "F11"})
        send(sock, {"type": "camera_pose", "lat": 13.0, "lon": 77.0, "alt_m": 900.0, "heading_deg": 10.0,
                    "pitch_deg": -40.0, "range_m": 5000.0})
        sock.sendall(b"this is not json\n")
        send(sock, {"type": "mystery"})
    if mode == "terrain":
        send(sock, {"type": "terrain_gesture", "tool": "click", "points": [[13.335, 77.61]]})
    terrain_done = False
    sock.settimeout(None)
    for line in sock.makefile("r", encoding="utf-8"):
        if record:
            with open(record, "a", encoding="utf-8") as f:
                f.write(line)
        message = json.loads(line)
        if mode == "terrain" and not terrain_done and message.get("type") == "terrain_ui" \
                and len(message.get("outlines", [])) == 1:
            # The new edit's id and handle come from the outlines FlightCore sent (the fake knows nothing else).
            terrain_done = True
            outline = message["outlines"][0]
            lat, lon = outline["handle"]
            send(sock, {"type": "terrain_select", "id": outline["id"]})
            send(sock, {"type": "terrain_move", "id": outline["id"], "from": [lat, lon], "to": [lat + 0.001, lon]})
            send(sock, {"type": "terrain_key", "key": "Undo"})
            send(sock, {"type": "terrain_gesture", "tool": "line", "points": "not a list"})
        if message.get("type") == "quit" and mode != "ignorequit":
            if mode == "finalpose":
                send(sock, {"type": "camera_pose", "lat": 20.0, "lon": 80.0, "alt_m": 1.0, "heading_deg": 2.0,
                            "pitch_deg": -3.0, "range_m": 4000.0})
            return 0
    if mode == "ignorequit":
        time.sleep(60)
    return 4


if __name__ == "__main__":
    sys.exit(main())
