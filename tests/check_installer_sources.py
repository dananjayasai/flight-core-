"""In-repo test for installer/sources.py (sub-project E0, spec sections 5
and 8): downloading a listed file records its SHA-256 the first time,
never downloads a cached file again, and refuses a file whose content
no longer matches the recorded hash. Downloads come from a small HTTP
server on 127.0.0.1 started by this test, so it needs no internet.
Prints INSTALLER_SOURCES_OK when every check passes.

Run from the repo root:  python tests/check_installer_sources.py
"""

import functools
import hashlib
import http.server
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))

import sources  # noqa: E402


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Serves files from one folder without printing a log line per request."""

    def log_message(self, format, *args):
        pass


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_name:
    tmp = Path(tmp_name)
    served = tmp / "served"
    served.mkdir()
    payload = b"FlightCore offline installer test payload\n" * 1000
    (served / "tool.bin").write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()

    handler = functools.partial(_QuietHandler, directory=str(served))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/tool.bin"
    downloads = tmp / "downloads"

    # 1. A new entry (empty hash) downloads and records the hash.
    item = {"id": "tool", "component": "tool", "url": url, "file": "tool.bin", "sha256": ""}
    assert sources.fetch_entry(item, downloads) is True, "hash recorded on first download"
    assert item["sha256"] == expected, "recorded hash is the file's SHA-256"
    assert (downloads / "tool.bin").read_bytes() == payload, "file cached"
    assert not (downloads / "tool.bin.part").exists(), "no .part file left behind"

    # 2. A cached file is not downloaded again: the server copy can vanish.
    (served / "tool.bin").unlink()
    assert sources.fetch_entry(item, downloads) is False, "nothing new to record"

    # 3. A cached file whose content changed is refused.
    (downloads / "tool.bin").write_bytes(payload + b"tampered")
    try:
        sources.fetch_entry(item, downloads)
        raise AssertionError("a tampered cached file must be refused")
    except sources.SourceError as exc:
        assert "tool.bin" in str(exc) and expected in str(exc), "message names the file and the expected hash"

    # 4. verify_group: every listed file must exist with its hash.
    group_dir = tmp / "group"
    group_dir.mkdir()
    (group_dir / "a.whl").write_bytes(b"a")
    recorded = sources.record_group(group_dir, ["a.whl"])
    assert recorded == {"a.whl": hashlib.sha256(b"a").hexdigest()}, "record_group hashes the named files"
    sources.verify_group(recorded, group_dir, "wheel")
    try:
        sources.verify_group({"missing.whl": "00"}, group_dir, "wheel")
        raise AssertionError("a missing file must be refused")
    except sources.SourceError as exc:
        assert "missing.whl" in str(exc) and "gather" in str(exc), "message says to run the gather stage"

    # 5. read_list drops blank lines and comments.
    listing = tmp / "list.txt"
    listing.write_text("# comment\n\ngcc\n  cmake   # build tool\n", encoding="utf-8")
    assert sources.read_list(listing) == ["gcc", "cmake"], "read_list strips comments and blanks"

    # 6. The committed sources.json is well formed.
    data = sources.load()
    ids = [e["id"] for e in data["files"]]
    assert len(ids) == len(set(ids)), "ids are unique"
    for e in data["files"]:
        assert e["component"] in ("tool", "flightcore", "cppdevkit", "msvc"), e
        assert e["url"].startswith("https://") and e["file"], e
    assert sources.entry(data, "vlc")["sha256"] == "fcf30850371ad10c9373cc4f0f4501e7dee49e3e9ae9f20c72fb2661a1ca6323", "VLC hash pinned"
    server.shutdown()

# 7. build.py --offline (the pen drive copy's office PC) never downloads:
# the gather stage only installs Inno Setup from the cache.
import build  # noqa: E402

calls = []
build.gather = lambda *a: calls.append("gather")
build.ensure_inno_setup = lambda data: calls.append("inno")
assert build.main(["--stage", "gather", "--offline"]) == 0
assert calls == ["inno"], f"offline gather must not download, got {calls}"
calls.clear()
assert build.main(["--stage", "gather"]) == 0
assert calls == ["gather"], f"online gather runs the downloads, got {calls}"

print("INSTALLER_SOURCES_OK")
