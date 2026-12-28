"""Check for installer/make_pendrive.ps1 (the pen drive developer copy).

Builds a tiny fake project in a temp folder - a repo with the script, a
local_paths.json naming three fake FlightGear folders, a UXG app folder
beside it, and files the copy must skip - runs the script into a temp
target, and checks that every folder lands at its own path below its drive
letter, the skipped files don't, START-HERE.md is there, and a second run
copies nothing new. Prints MAKE_PENDRIVE_OK.

Run from the repo root:  python tests/check_make_pendrive.py
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory() as tmp_name:
    tmp = Path(tmp_name)
    # <tmp>/jaitra/{Flight Core V2, UXG app - Copy, fg/...} mirrors D:\Project jaitra.
    root = tmp / "jaitra" / "saves"
    repo = root / "Flight Core V2"
    (repo / "installer").mkdir(parents=True)
    for name in ("make_pendrive.ps1", "PENDRIVE.md"):
        shutil.copy(REPO / "installer" / name, repo / "installer" / name)
    fg = {key: tmp / "jaitra" / "fg" / key for key in ("prog", "data", "terra")}
    for folder in fg.values():
        folder.mkdir(parents=True)
        (folder / "f.txt").write_text(folder.name)
    (repo / "installer" / "local_paths.json").write_text(json.dumps({
        "flightgear_program_dir": str(fg["prog"]), "flightgear_data_dir": str(fg["data"]),
        "terrasync_dir": str(fg["terra"])}))
    (tmp / "jaitra" / "UXG app - Copy").mkdir()
    (tmp / "jaitra" / "UXG app - Copy" / "uxg.py").write_text("uxg")
    kept = ["main.py", ".git/HEAD", "installer/cache/downloads/a.exe", "installer/dist/FlightCore-Setup/s.exe"]
    skipped = [".claude/worktrees/w/x.py", "installer/cache/stage/big.bin", "fgcore/__pycache__/m.pyc",
               "fc3d.log", ".git/objects/pack/tmp_pack_x", "installer/dist/CppDevKit-MSVC-Setup/m.exe"]
    for rel in kept + skipped:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(rel)

    target = tmp / "pen"
    drive = str(tmp)[0]
    run = lambda: subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                  str(repo / "installer" / "make_pendrive.ps1"), "-Drive", drive, "-Target", str(target)],
                                 capture_output=True, text=True)
    first = run()
    assert first.returncode == 0 and "PENDRIVE_OK" in first.stdout, first.stdout + first.stderr

    def on_pen(path: Path) -> Path:
        """Where the script puts a folder: <target>/<drive letter>/<rest of path>."""
        return target / str(path)[0] / str(path)[3:]

    for rel in kept:
        assert (on_pen(repo) / rel).is_file(), f"{rel} should be copied"
    for rel in skipped:
        assert not (on_pen(repo) / rel).exists(), f"{rel} should be skipped"
    for folder in fg.values():
        assert (on_pen(folder) / "f.txt").is_file(), f"{folder} should be copied"
    assert (on_pen(tmp / "jaitra" / "UXG app - Copy") / "uxg.py").is_file(), "UXG app beside the project is copied"
    assert (target / "START-HERE.md").is_file(), "the guide is at the top of the copy"
    assert "To copy: 0.0 GB" in run().stdout, "a second run has nothing left to copy"

print("MAKE_PENDRIVE_OK")
