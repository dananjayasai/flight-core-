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
from contextlib import contextmanager
from dataclasses import dataclass

_IAC = 0xFF
_DONT = 0xFE
_DO = 0xFD
_WONT = 0xFC
_WILL = 0xFB
_SB = 0xFA
_SE = 0xF0

_VALUE_RE = re.compile(r"=\s*'([^']*)'")

# `ls`'s per-line reply format, matching real FlightGear 2024.1.3 telnet
# output. Leaf: "name[idx] =\t'value'\t(type)" (tabs, not spaces, around
# the value - \s below already matches both). Container: "name[idx]/", no
# "{N}" child-count suffix observed in practice, but the pattern still
# accepts one defensively in case another FlightGear version emits it.
_LS_LEAF_RE = re.compile(r"^(?P<name>\S+?)\s*=\s*'(?P<value>.*)'\s*\([^()]*\)\s*$")
_LS_CONTAINER_RE = re.compile(r"^(?P<name>\S+?)/?\s*(?:\{\d+\})?/?\s*$")

# Every reply (get/set/ls alike) is followed by a "/> " prompt with NO
# trailing newline. Since _read_line()/_read_multiline() only ever consume
# up through the last "\n", this prompt is always left dangling in
# _text_buffer for whatever command runs next; stripped explicitly
# wherever it'd otherwise corrupt parsing (list_children's regexes anchor
# at the start of the line).
_PROMPT = "/> "


@dataclass(frozen=True)
class PropertyNode:
    """One line of an `ls` reply - a child of the path that was listed."""

    name: str
    is_leaf: bool
    value: str | None


class TelnetError(RuntimeError):
    pass


def _require_single_line(text: str, what: str) -> None:
    """Guards against telnet command injection. The property server reads
    one command per line, so a carriage return, line feed or any other
    control character (code point below 0x20, or 0x7f) inside a path, value
    or command would let text such as "VOBL\r\nrun exit" smuggle a second
    command to FlightGear. Values can come from a scenario file, so this
    raises ValueError for any such character before anything is sent."""
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
        raise ValueError(f"{what} contains a control character and was not sent: {text!r}")


class TelnetPropertyClient:
    def __init__(self, host: str, port: int, timeout: float = 3.0):
        self._host = host
        self._port = port
        self._timeout = timeout
        self._sock: socket.socket | None = None
        self._raw_buffer = bytearray()
        self._text_buffer = bytearray()
        # See batch()'s own docstring for what this changes about set()'s
        # behavior.
        self._batching = False

    # -- connection lifecycle -------------------------------------------------

    def connect(self) -> None:
        self._sock = socket.create_connection((self._host, self._port), timeout=self._timeout)
        self._sock.settimeout(self._timeout)
        # TCP_NODELAY disables Nagle's algorithm, which otherwise can hold
        # a small outgoing write (every command this client ever sends is
        # a single short line) waiting to see if more data is about to
        # follow before actually putting it on the wire - the single most
        # common unexplained ~200-400ms-per-request cause on a small
        # request/response protocol like this one. Free and safe to set
        # unconditionally: it only ever removes an artificial wait, never
        # adds one, and this protocol never benefits from Nagle's own
        # "coalesce small writes" goal (each command already needs to be
        # answered before the next one is even known). The other latency
        # contributor - N emitters each queued as a separate round trip,
        # so the Nth one waits for the other N-1 first - is addressed by
        # batch() below instead, since no socket option can fix a queueing
        # problem.
        try:
            self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass  # Some platforms/socket types don't support it - harmless to skip.
        # Real FlightGear prints an unsolicited welcome banner ("Hello, this
        # is the FlightGear property server...") right after accepting the
        # connection - our dev simulator doesn't, which is why this only
        # bites against the real thing. Without draining it here, the first
        # get()/set() call reads the banner as if it were that command's
        # reply, and every reply after that is off by one.
        try:
            self._drain_pending(quiet_for=0.3)
        except OSError:
            # self._sock is already assigned by the time this can raise (a
            # reset/aborted connection while reading the banner), so a
            # caller whose connect() never successfully returned would
            # otherwise have no way to close() a client it never got back.
            # Close it here before re-raising; close() is safe to call
            # unconditionally (it no-ops if _sock is already None).
            self.close()
            raise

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
        _require_single_line(path, "property path")
        self._send(f"get {path}")
        line = self._read_line()
        match = _VALUE_RE.search(line)
        return match.group(1) if match else line.strip()

    def get_float(self, path: str) -> float:
        return float(self.get(path))

    def run(self, command: str) -> str:
        """Runs a FlightGear command (an "fgcommand", for example
        reposition) through the property server's `run` verb and returns
        its reply line: <completed> when the command ran, <failed>
        otherwise. The caller decides what a failure means."""
        _require_single_line(command, "command")
        self._send(f"run {command}")
        return self._read_line().strip()

    def set(self, path: str, value) -> None:
        # FlightGear's property parser reads a bool node as true only for
        # exactly "true" or a non-zero number, so Python's str(True)
        # ("True") would silently write false. Booleans are therefore sent
        # as lowercase true/false; every other type keeps its plain text
        # form.
        if isinstance(value, bool):
            value = "true" if value else "false"
        _require_single_line(path, "property path")
        _require_single_line(str(value), "property value")
        self._send(f"set {path} {value}")
        # Most FlightGear versions don't reply to `set`. Do a quick
        # best-effort drain so a stray reply doesn't corrupt the next read
        # - skipped while inside a batch() block, which does exactly one
        # shared drain for the whole burst instead (see batch()'s own
        # docstring for why).
        if not self._batching:
            self._drain_pending()

    @contextmanager
    def batch(self):
        """Suppresses set()'s per-call drain for the duration of the block,
        replacing it with a single shared drain at the end.

        Each set_airborne_emitter_position() call for a DIFFERENT emitter
        is its own separate label/round trip (see AutopilotController.
        _submit's own docstring on why same-label resubmissions coalesce
        but different emitters never do). Without batching, set()'s
        per-call drain makes every one of those wait its turn behind
        FlightGear's own per-command service delay (~0.3-0.4s) - with N
        simultaneously pending commands, the Nth one waits roughly N times
        that, not once. FlightGear mostly doesn't reply to `set` at all,
        so nothing is lost by skipping the drain between several set()s in
        a row - one shared drain at the end catches up on whatever stray
        output (if any) the whole burst produced, collapsing N round-trip
        waits into at most one. AutopilotController._run wraps a burst of
        pending commands' set() calls in one of these instead of draining
        after each command individually.

        Deliberately NOT used for get()/list_children() - those need to
        read back a specific reply tied to their own request, which this
        module doesn't attempt to demultiplex out of a batched burst.
        Get-heavy call patterns, like the 1Hz autopilot state poll, don't
        go through this and keep their one-at-a-time round trips - a much
        lower-volume path than the airborne-emitter tick this exists for.

        Reentrant: nesting this (e.g. a single action within _run's own
        outer batched burst that opens its own inner batch() too, as
        AutopilotController.reposition_aircraft's action does) must not
        let the INNER block's exit prematurely end the OUTER block's own
        suppression - only the outermost call actually flips _batching
        back to False and drains. A real bug found by this project's own
        final-review process: without this, the inner exit silently broke
        batching for every command still pending in the outer burst.
        """
        was_already_batching = self._batching
        self._batching = True
        try:
            yield
        finally:
            if not was_already_batching:
                self._batching = False
                self._drain_pending()

    def list_children(self, path: str) -> list["PropertyNode"]:
        """Lists path's direct children (FlightGear's `ls` command) - unlike
        get()/set(), the reply is multiple lines with no explicit
        end-of-reply marker, so this reads a quiet window instead of one
        line (same technique as _drain_pending, just keeping the text
        instead of discarding it). Any line matching neither
        _LS_LEAF_RE nor _LS_CONTAINER_RE is kept as an unparsed leaf rather
        than silently dropped, so a reply variant this doesn't recognize
        yet still shows up instead of disappearing.
        """
        self._send(f"ls {path}")
        nodes: list[PropertyNode] = []
        for line in self._read_multiline():
            line = line.strip()
            if not line:
                continue
            leaf_match = _LS_LEAF_RE.match(line)
            if leaf_match:
                nodes.append(PropertyNode(name=leaf_match.group("name"), is_leaf=True, value=leaf_match.group("value")))
                continue
            container_match = _LS_CONTAINER_RE.match(line)
            if container_match:
                nodes.append(PropertyNode(name=container_match.group("name"), is_leaf=False, value=None))
                continue
            nodes.append(PropertyNode(name=line, is_leaf=True, value=None))
        return nodes

    # -- wire-level helpers -----------------------------------------------------

    def _send(self, line: str) -> None:
        if self._sock is None:
            raise TelnetError("not connected")
        self._sock.sendall((line + "\r\n").encode("ascii"))

    def _drain_pending(self, quiet_for: float = 0.15) -> None:
        """Reads and discards whatever's waiting - used to eat FlightGear's
        welcome banner (connect()) and any stray reply after set() (most
        FlightGear versions don't send a value line for set, but per the
        module-level _PROMPT comment they still send the dangling "/> "
        prompt afterward). Genuinely discards: _feed() still has to run
        (it's what answers IAC option-negotiation sequences that arrive
        during this window), but the resulting text is thrown away
        afterward rather than left in _text_buffer.

        Stops as soon as newly-received data makes the buffer end with that
        prompt - the same definitive terminator _read_line()/
        _read_multiline() already rely on - rather than guessing the
        reply's finished from a quiet gap. The terminator is checked only
        *after* receiving a chunk this call, never before: a dangling
        prompt from the *previous* command is routinely still sitting
        unconsumed in _text_buffer when this runs (see the module-level
        _PROMPT comment), and checking on entry would mistake that stale
        leftover for this call's own reply already being complete -
        returning instantly without draining anything and leaving the real
        reply to corrupt the next read.

        Uses a first-byte-vs-gap timeout split, the same one _read_multiline
        uses: wait up to the full connection timeout for the first byte,
        then only quiet_for between subsequent chunks. A flat quiet_for
        timeout applied to every recv() (including the first) can expire
        while FlightGear's reply is still in flight under load, ending the
        drain early and leaving the reply sitting in the socket to corrupt
        the next command's read. If a terminating prompt never shows up at
        all (e.g. a test double that doesn't emit one), the quiet_for gap
        still ends the wait so this can't hang indefinitely.
        """
        assert self._sock is not None
        prompt = _PROMPT.encode("ascii")
        deadline = time.monotonic() + self._timeout
        got_any = False
        self._sock.settimeout(quiet_for)
        try:
            while True:
                try:
                    chunk = self._sock.recv(4096)
                except socket.timeout:
                    if got_any or time.monotonic() > deadline:
                        break
                    continue
                if not chunk:
                    break
                got_any = True
                self._feed(chunk)
                if bytes(self._text_buffer).endswith(prompt):
                    break
        finally:
            self._sock.settimeout(self._timeout)
        self._text_buffer = bytearray()

    def _read_multiline(self, quiet_for: float = 0.2) -> list[str]:
        """Like _drain_pending, but returns the decoded lines instead of
        discarding them - for replies like `ls` that span multiple lines
        with no explicit terminator, only a gap once FlightGear stops
        sending more.

        Waits up to the full connection timeout for the FIRST byte to
        arrive (same budget _read_line() gets). Applying quiet_for to that
        first recv() too would be wrong: if FlightGear's reply hadn't
        started arriving yet, this would return empty even though the
        reply shows up a moment later, still unread, corrupting whatever
        command runs next. quiet_for only governs the gap *between* chunks
        once data has actually started coming in - that's what signals
        "reply's over", since ls has no explicit end marker.
        """
        assert self._sock is not None
        deadline = time.monotonic() + self._timeout
        got_any = False
        self._sock.settimeout(quiet_for)
        try:
            while True:
                try:
                    chunk = self._sock.recv(4096)
                except socket.timeout:
                    if got_any or time.monotonic() > deadline:
                        break
                    continue
                if not chunk:
                    break
                got_any = True
                self._feed(chunk)
        finally:
            self._sock.settimeout(self._timeout)

        lines: list[str] = []
        while b"\n" in self._text_buffer:
            line, _, rest = self._text_buffer.partition(b"\n")
            self._text_buffer = bytearray(rest)
            text = line.decode("ascii", errors="replace").rstrip("\r")
            if text.startswith(_PROMPT):
                text = text[len(_PROMPT):]
            if text:
                lines.append(text)
        # Whatever's left has no trailing newline yet - normally just this
        # reply's own dangling "/> " prompt (FlightGear never newline-
        # terminates it). Discard it here rather than leaving it to glue
        # onto the front of the next command's first line.
        if bytes(self._text_buffer) == _PROMPT.encode("ascii"):
            self._text_buffer = bytearray()
        return lines

    def _read_line(self) -> str:
        deadline = time.monotonic() + self._timeout
        while b"\n" not in self._text_buffer:
            if time.monotonic() > deadline:
                # Clear any bytes _recv_more() already read into
                # _text_buffer (a reply that started arriving but hadn't
                # finished by the deadline) before raising - same
                # never-trust-a-straggler-across-command-boundaries
                # principle _drain_pending follows. Without this, a slow
                # reply that finishes arriving moments later would sit in
                # the buffer and get silently read by the NEXT get()/set()
                # call's _read_line(), returned as the answer to a
                # completely different command.
                self._text_buffer = bytearray()
                raise TelnetError(f"timed out waiting for reply from {self._host}:{self._port}")
            self._recv_more()

        line, _, rest = self._text_buffer.partition(b"\n")
        self._text_buffer = bytearray(rest)
        text = line.decode("ascii", errors="replace").rstrip("\r")
        if text.startswith(_PROMPT):
            text = text[len(_PROMPT):]
        return text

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
