"""Dev-only stand-in for a running FlightGear instance.

Sends fake Generic Protocol telemetry over UDP (matching
fgcore/protocol/telemetry_protocol.xml's field order) and runs a minimal
fake telnet property server - stateful for the autopilot lock/target
properties, so the GUI's live autopilot-state polling has something real
to reflect - so the GUI can be exercised end-to-end without FlightGear
installed. Not part of the shipped app.

Usage:
    .venv\\Scripts\\python.exe scripts\\simulate_fg.py
"""

import math
import socket
import threading
import time

UDP_ADDR = ("127.0.0.1", 5500)
TELNET_PORT = 5501
CENTER_LAT, CENTER_LON = 21.1458, 79.0882  # Nagpur - roughly central India
RADIUS_DEG = 1.5
PERIOD_SEC = 60.0


def run_udp_sender(stop_event: threading.Event) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    t0 = time.time()
    while not stop_event.is_set():
        t = time.time() - t0
        angle = (t / PERIOD_SEC) * 2 * math.pi
        lat = CENTER_LAT + RADIUS_DEG * math.sin(angle)
        lon = CENTER_LON + RADIUS_DEG * math.cos(angle)
        heading = (math.degrees(-angle) + 90) % 360
        altitude = 8000 + 500 * math.sin(angle * 3)

        fields = [
            t,
            lat,
            lon,
            altitude,
            altitude - 50,
            220.0,
            225.0,
            2.0 * math.sin(angle * 5),
            heading,
            2.0,
            5.0 * math.sin(angle * 4),
            0.75,
            2400.0,
            350.0,
            0,
        ]
        line = ",".join(f"{v:.6f}" if isinstance(v, float) else str(v) for v in fields)
        sock.sendto((line + "\n").encode("ascii"), UDP_ADDR)
        time.sleep(0.1)


# Mirrors the property paths fgcore/autopilot/controller.py reads/writes, so
# the GUI's live autopilot-state polling has something real to reflect
# instead of a constant "42" - duplicated here rather than imported so this
# script stays runnable standalone (see module docstring: not part of the
# shipped app, no fgcore import needed).
_ap_properties: dict[str, str] = {
    "/autopilot/locks/heading": "",
    "/autopilot/settings/heading-bug-deg": "0",
    "/autopilot/locks/altitude": "",
    "/autopilot/settings/target-altitude-ft": "0",
    "/autopilot/locks/speed": "",
    "/autopilot/settings/target-speed-kt": "0",
    "/autopilot/locks/vertical-speed": "",
    "/autopilot/settings/vertical-speed-fpm": "0",
}


def _strip_incoming_iac(data: bytes) -> bytes:
    """Drops IAC negotiation-reply bytes a well-behaved client sends back
    after our IAC WILL ECHO (see run_fake_telnet_server below) - e.g. IAC
    DONT ECHO, 3 raw bytes with no line ending. Without this, those bytes
    land in the same buffer as the client's actual text commands and
    corrupt the next line ("\\xff\\xfe\\x01get ..." no longer starts with
    "get ", so it's silently dropped instead of answered) - a real telnet
    server separates negotiation from the data stream properly; this fake
    one is simple enough that it needs to do it explicitly.
    """
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        if data[i] == 0xFF and i + 1 < n:
            if data[i + 1] == 0xFF:  # escaped literal 0xFF
                out.append(0xFF)
                i += 2
                continue
            if i + 2 < n:  # IAC <cmd> <opt> - 3-byte negotiation reply
                i += 3
                continue
            break  # incomplete sequence, wait for more data
        out.append(data[i])
        i += 1
    return bytes(out)


def run_fake_telnet_server(stop_event: threading.Event) -> None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", TELNET_PORT))
    srv.listen(1)
    srv.settimeout(0.5)

    while not stop_event.is_set():
        try:
            conn, _addr = srv.accept()
        except socket.timeout:
            continue

        conn.settimeout(0.5)
        conn.sendall(bytes([255, 251, 1]))  # IAC WILL ECHO - exercises IAC stripping
        buf = b""
        while not stop_event.is_set():
            try:
                chunk = conn.recv(1024)
            except socket.timeout:
                continue
            if not chunk:
                break
            buf += _strip_incoming_iac(chunk)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode("ascii", errors="replace").strip("\r")
                if text.startswith("get "):
                    path = text[4:]
                    value = _ap_properties.get(path, "42")
                    conn.sendall(f"{path} = '{value}' (double)\r\n/> ".encode("ascii"))
                elif text.startswith("set "):
                    path, _sep, value = text[4:].partition(" ")
                    if path in _ap_properties:
                        _ap_properties[path] = value.strip()
                    # No value line for set, but real FlightGear still
                    # sends the dangling "/> " prompt afterward - see
                    # telnet_client.py's _PROMPT comment.
                    conn.sendall(b"/> ")
        conn.close()

    srv.close()


if __name__ == "__main__":
    stop_event = threading.Event()
    threading.Thread(target=run_udp_sender, args=(stop_event,), daemon=True).start()
    threading.Thread(target=run_fake_telnet_server, args=(stop_event,), daemon=True).start()

    print("Simulating FlightGear: telemetry on UDP 5500, telnet on 5501. Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_event.set()
