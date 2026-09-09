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

# `ls`'s per-line reply format - CONFIRMED live (session 13) against real
# FlightGear 2024.1.3 over telnet, not just reverse-engineered from source.
# Leaf: "name[idx] =\t'value'\t(type)" (tabs, not spaces, around the value -
# \s below already matches both). Container: "name[idx]/", no "{N}"
# child-count suffix observed in practice, but the pattern still accepts
# one defensively in case another FlightGear version emits it.
_LS_LEAF_RE = re.compile(r"^(?P<name>\S+?)\s*=\s*'(?P<value>.*)'\s*\([^()]*\)\s*$")
_LS_CONTAINER_RE = re.compile(r"^(?P<name>\S+?)/?\s*(?:\{\d+\})?/?\s*$")

# Every reply (get/set/ls alike) is followed by a "/> " prompt with NO
# trailing newline - confirmed live (session 13). Since _read_line()/
# _read_multiline() only ever consume up through the last "\n", this
# prompt is always left dangling in _text_buffer for whatever command
# runs next; stripped explicitly wherever it'd otherwise corrupt parsing
# (list_children's regexes anchor at the start of the line).
_PROMPT = "/> "


@dataclass(frozen=True)
class PropertyNode:
    """One line of an `ls` reply - a child of the path that was listed."""

    name: str
    is_leaf: bool
    value: str | None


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
        # Session 56 - see batch()'s own docstring for what this actually
        # changes about set()'s behavior.
        self._batching = False

    # -- connection lifecycle -------------------------------------------------

    def connect(self) -> None:
        self._sock = socket.create_connection((self._host, self._port), timeout=self._timeout)
        self._sock.settimeout(self._timeout)
        # Session 56, user report: one emitter's update latency measured
        # 3000-4000ms (see command_timed - real numbers, not a guess).
        # TCP_NODELAY disables Nagle's algorithm, which otherwise can hold
        # a small outgoing write (every command this client ever sends is
        # a single short line) waiting to see if more data is about to
        # follow before actually putting it on the wire - the single most
        # common unexplained ~200-400ms-per-request cause on a small
        # request/response protocol like this one. Free and safe to set
        # unconditionally: it only ever removes an artificial wait, never
        # adds one, and this protocol never benefits from Nagle's own
        # "coalesce small writes" goal (each command already needs to be
        # answered before the next one is even known). The other real
        # contributor to that measured 3-4s figure - N emitters each
        # queued as a separate round trip, so the Nth one waits for the
        # other N-1 first - is fixed by batch() below instead, since no
        # socket option can fix a queueing problem.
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
            # Session 61 bug found by review: the socket was already
            # assigned to self._sock above by the time this can raise (a
            # reset/aborted connection while reading the banner) - without
            # closing it here first, the caller's own except-and-return
            # error path (AutopilotController._run) never gets a chance to
            # call close() on a client whose connect() never successfully
            # returned, leaking the OS socket handle. close() is safe to
            # call unconditionally (it no-ops if _sock is already None).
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
        self._send(f"get {path}")
        line = self._read_line()
        match = _VALUE_RE.search(line)
        return match.group(1) if match else line.strip()

    def get_float(self, path: str) -> float:
        return float(self.get(path))

    def set(self, path: str, value) -> None:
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
        """Session 56, user report: one emitter's update latency measured
        3000-4000ms with several emitters active. Root cause: each
        set_airborne_emitter_position() call for a DIFFERENT emitter is
        its own separate label/round trip (see AutopilotController._submit's
        own docstring on why same-label resubmissions coalesce but
        different emitters never do), and set()'s per-call drain makes
        every one of those wait for its own turn at whatever FlightGear's
        real per-command service delay is (documented ~0.3-0.4s live) -
        with N simultaneously pending commands, the Nth one waits roughly
        N times that, not once. FlightGear mostly doesn't reply to `set`
        at all, so there is nothing to lose by not draining between
        several set()s in a row - only ONE shared drain is needed at the
        end to catch up on whatever stray output (if any) the whole burst
        produced, collapsing N round-trip waits into (at most) one.
        AutopilotController._run wraps a burst of several pending
        commands' worth of set() calls in one of these, run back to back,
        instead of running each command's own drain individually.

        Deliberately NOT used for get()/list_children() - those need to
        read back a specific reply tied to their own request, which this
        module doesn't attempt to correctly demultiplex out of a batched
        burst (a real, if narrow, gap: get-heavy call patterns, like the
        1Hz autopilot state poll, don't go through this and keep their
        existing one-at-a-time round trips - a much lower-volume path
        than the airborne-emitter tick this exists for)."""
        self._batching = True
        try:
            yield
        finally:
            self._batching = False
            self._drain_pending()

    def list_children(self, path: str) -> list["PropertyNode"]:
        """Lists path's direct children (FlightGear's `ls` command) - unlike
        get()/set(), the reply is multiple lines with no explicit
        end-of-reply marker, so this reads a quiet window instead of one
        line (same technique as _drain_pending, just keeping the text
        instead of discarding it). See _LS_LEAF_RE/_LS_CONTAINER_RE's
        comment: the exact reply format is NOT YET CONFIRMED against a
        live FlightGear session - any line matching neither pattern is
        kept as an unparsed leaf rather than silently dropped, so nothing
        this doesn't understand yet just disappears.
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
        prompt afterward, confirmed live for get/set/ls alike). Genuinely
        discards: _feed() still has to run (it's what answers IAC
        option-negotiation sequences that arrive during this window), but
        the resulting text is thrown away afterward rather than left in
        _text_buffer.

        Stops as soon as newly-received data makes the buffer end with that
        prompt - the same definitive terminator _read_line()/
        _read_multiline() already rely on - rather than guessing the
        reply's finished from a quiet gap. Deliberately only checks the
        terminator *after* receiving a chunk this call, never before: a
        dangling prompt from the *previous* command is routinely still
        sitting unconsumed in _text_buffer when this runs (see the
        module-level _PROMPT comment), and checking on entry mistook that
        stale leftover for this call's own reply already being complete -
        returning instantly without draining anything and leaving the
        real reply to corrupt the next read. Found by writing a
        verification test for the fix below, not live.

        Previously this used a flat quiet_for timeout for every recv(),
        including the first one: found live (session 12/13, see
        progress/NOTES.md "set()'s 150ms drain can still be too short
        under real FlightGear load") that under real FlightGear load a
        stray reply could still be in flight when that fixed window
        elapsed, so drain gave up early and left it sitting in the socket
        to corrupt the next command's read. Same first-byte-vs-gap timeout
        split as _read_multiline fixes it here too: wait up to the full
        connection timeout for the first byte, then only quiet_for between
        chunks - and if a terminating prompt never shows up at all (e.g.
        scripts/simulate_fg.py's fake telnet server doesn't emit one), a
        quiet_for gap still ends the wait so this can't hang for no
        reason.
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
        arrive (same budget _read_line() gets) - found live (session 13)
        that treating quiet_for as the timeout for the *first* recv() too
        was wrong: if FlightGear's reply hadn't started arriving yet by
        then, this returned empty every time even though the reply showed
        up a moment later, still unread, corrupting whatever command ran
        next. quiet_for only governs the gap *between* chunks once data
        has actually started coming in - that's what signals "reply's
        over", since ls has no explicit end marker.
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
                # Session 61 bug found by review: any bytes already read
                # into self._text_buffer by _recv_more() above (a reply
                # that started arriving but hadn't finished by the
                # deadline) used to survive this raise untouched - unlike
                # _drain_pending, which unconditionally clears its buffer
                # for exactly this reason. If FlightGear's slow reply then
                # finished arriving moments later, the NEXT get()/set()
                # call's _read_line() would silently read those stale
                # bytes first and return them as the answer to a
                # completely different command. Cleared here too, same
                # "never trust a straggler across command boundaries"
                # principle _drain_pending already established.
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
