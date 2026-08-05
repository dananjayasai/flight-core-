"""Minimal client for FlightGear's telnet property-tree interface.

We deliberately don't use Python's `telnetlib` (removed in 3.13) - FlightGear's
telnet server only needs the bare minimum of the telnet protocol handled:
option negotiation (IAC WILL/WONT/DO/DONT) must be politely declined so it
doesn't get treated as text, everything else is plain line-based text:

    get /position/altitude-ft
    -> /position/altitude-ft = '3502.34' (double)

    set /autopilot/settings/target-altitude-ft 4500
    -> (no reply on most FG versions)

This client is synchronous/blocking by design - callers (e.g. the autopilot
controller) are expected to invoke it from a worker thread, not the GUI
thread, since property sets/gets are infrequent compared to the telemetry
stream.
"""

import re
import socket
import time

_IAC = 0xFF
_DONT = 0xFE
_DO = 0xFD
_WONT = 0xFC
_WILL = 0xFB
_SB = 0xFA
_SE = 0xF0

_VALUE_RE = re.compile(r"=\s*'([^']*)'")


class TelnetError(RuntimeError):
    pass


class TelnetPropertyClient:
    def __init__(self, host: str, port: int, timeout: float = 3.0):
        self._host = host
        self._port = port
        self._timeout = timeout
        self._sock: socket.socket | None = None
        self._raw_buffer = bytearray()
        self._text_buffer = bytearray()

    # -- connection lifecycle -------------------------------------------------

    def connect(self) -> None:
        self._sock = socket.create_connection((self._host, self._port), timeout=self._timeout)
        self._sock.settimeout(self._timeout)
        # Real FlightGear prints an unsolicited welcome banner ("Hello, this
        # is the FlightGear property server...") right after accepting the
        # connection - our dev simulator doesn't, which is why this only
        # bites against the real thing. Without draining it here, the first
        # get()/set() call reads the banner as if it were that command's
        # reply, and every reply after that is off by one.
        self._drain_pending(quiet_for=0.3)

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None

    @property
    def is_connected(self) -> bool:
        return self._sock is not None

    def __enter__(self) -> "TelnetPropertyClient":
        self.connect()
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # -- public property tree API ----------------------------------------------

    def get(self, path: str) -> str:
        self._send(f"get {path}")
        line = self._read_line()
        match = _VALUE_RE.search(line)
        return match.group(1) if match else line.strip()

    def get_float(self, path: str) -> float:
        return float(self.get(path))

    def set(self, path: str, value) -> None:
        self._send(f"set {path} {value}")
        # Most FlightGear versions don't reply to `set`. Do a quick
        # best-effort drain so a stray reply doesn't corrupt the next read.
        self._drain_pending()

    # -- wire-level helpers -----------------------------------------------------

    def _send(self, line: str) -> None:
        if self._sock is None:
            raise TelnetError("not connected")
        self._sock.sendall((line + "\r\n").encode("ascii"))

    def _drain_pending(self, quiet_for: float = 0.15) -> None:
        assert self._sock is not None
        self._sock.settimeout(quiet_for)
        try:
            while True:
                chunk = self._sock.recv(4096)
                if not chunk:
                    break
                self._feed(chunk)
        except socket.timeout:
            pass
        finally:
            self._sock.settimeout(self._timeout)

    def _read_line(self) -> str:
        deadline = time.monotonic() + self._timeout
        while b"\n" not in self._text_buffer:
            if time.monotonic() > deadline:
                raise TelnetError(f"timed out waiting for reply from {self._host}:{self._port}")
            self._recv_more()

        line, _, rest = self._text_buffer.partition(b"\n")
        self._text_buffer = bytearray(rest)
        return line.decode("ascii", errors="replace").rstrip("\r")

    def _recv_more(self) -> None:
        assert self._sock is not None
        try:
            chunk = self._sock.recv(4096)
        except socket.timeout:
            return
        if not chunk:
            raise TelnetError("connection closed by FlightGear")
        self._feed(chunk)

    def _feed(self, chunk: bytes) -> None:
        self._raw_buffer.extend(chunk)
        clean, replies, consumed = self._strip_telnet_iac(bytes(self._raw_buffer))
        self._raw_buffer = bytearray(self._raw_buffer[consumed:])
        self._text_buffer.extend(clean)
        if replies and self._sock is not None:
            self._sock.sendall(replies)

    @staticmethod
    def _strip_telnet_iac(data: bytes) -> tuple[bytes, bytes, int]:
        """Remove/answer IAC negotiation sequences.

        Returns (clean_text_bytes, negotiation_replies_to_send, bytes_consumed).
        Any trailing incomplete sequence is left unconsumed for the next read.
        """
        out = bytearray()
        replies = bytearray()
        i = 0
        n = len(data)
        while i < n:
            b = data[i]
            if b != _IAC:
                out.append(b)
                i += 1
                continue

            if i + 1 >= n:
                break  # incomplete, wait for more data

            cmd = data[i + 1]
            if cmd == _IAC:
                out.append(0xFF)
                i += 2
                continue

            if cmd in (_WILL, _WONT, _DO, _DONT):
                if i + 2 >= n:
                    break  # incomplete, wait for more data
                opt = data[i + 2]
                if cmd == _WILL:
                    replies += bytes([_IAC, _DONT, opt])
                elif cmd == _DO:
                    replies += bytes([_IAC, _WONT, opt])
                i += 3
                continue

            if cmd == _SB:
                j = i + 2
                while j + 1 < n and not (data[j] == _IAC and data[j + 1] == _SE):
                    j += 1
                if j + 1 >= n:
                    break  # subnegotiation not finished yet, wait for more data
                i = j + 2
                continue

            # Other 2-byte IAC commands (NOP, etc.)
            i += 2

        return bytes(out), bytes(replies), i
