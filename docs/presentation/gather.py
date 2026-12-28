"""Collects the numbers the deck and the workbook show, from the repo itself:
line counts per package and per module, every check with its docstring's
first line, and the preset tables. Writes facts.json next to this file.
Usage: python gather.py <repo root> [suite results file]"""
import ast
import dataclasses
import json
import os
import subprocess
import sys

root = sys.argv[1]
sys.path.insert(0, root)
os.chdir(root)


def lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f)


def first_doc_line(path):
    """First sentence-ish line of a module's docstring, or ''."""
    try:
        doc = ast.get_docstring(ast.parse(open(path, encoding="utf-8").read())) or ""
    except SyntaxError:
        return ""
    return " ".join(doc.split("\n\n")[0].split())[:300]


tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split()
walk_docs = set(os.listdir("certification/code_walkthrough"))

modules = []
for p in tracked:
    if p.startswith("fgcore/") and p.endswith(".py"):
        stem = os.path.splitext(os.path.basename(p))[0]
        doc = next((d for d in walk_docs if d[:-3] == stem or d[:-3].endswith("_" + stem)), "")
        modules.append({"path": p, "package": "/".join(p.split("/")[:2]) if p.count("/") > 1 else "fgcore",
                        "lines": lines(p), "purpose": first_doc_line(p), "walkthrough": doc})
cpp = [{"path": p, "lines": lines(p)} for p in tracked
       if p.startswith("viewer3d/src/") and p.endswith((".cpp", ".h"))]

packages = {}
for m in modules:
    packages[m["package"]] = packages.get(m["package"], 0) + m["lines"]

results = {}
if len(sys.argv) > 2:
    for line in open(sys.argv[2], encoding="utf-8", errors="replace"):
        if ": " in line:
            name, _, rest = line.partition(": ")
            results[name.strip()] = rest.strip()
checks = [{"name": p[6:-3], "purpose": first_doc_line(p), "result": results.get(p[6:-3], "")}
          for p in tracked if p.startswith("tests/check_") and p.endswith(".py")]

from fgcore.los import eoir_presets, radar_presets, rcs_presets, sut_platform_presets


def table(tab):
    out = []
    for key, value in tab.items():
        row = {"id": key}
        for f in dataclasses.fields(value):
            v = getattr(value, f.name)
            row[f.name] = v if isinstance(v, (int, float, str)) or v is None else str(v)
        out.append(row)
    return out


presets = {
    "Radar": table(radar_presets.RADAR_PRESETS),
    "RCS": table(rcs_presets.RCS_PRESETS),
    "EO/IR sensor": table(eoir_presets.EOIR_SENSOR_PRESETS),
    "EO/IR signature": table(eoir_presets.EOIR_SIGNATURE_PRESETS),
    "SUT platform": table(sut_platform_presets.SUT_PLATFORM_PRESETS),
}
commits = subprocess.run(["git", "rev-list", "--count", "HEAD"], capture_output=True, text=True).stdout.strip()
first = subprocess.run(["git", "log", "--reverse", "--format=%as"], capture_output=True, text=True).stdout.split()[0]
facts = {
    "python_lines": sum(m["lines"] for m in modules), "python_files": len(modules),
    "cpp_lines": sum(c["lines"] for c in cpp), "cpp_files": len(cpp),
    "checks": checks, "check_count": len(checks), "commits": int(commits), "first_commit": first,
    "walkthrough_docs": len([d for d in walk_docs if d.endswith(".md") and d != "INDEX.md"]), "packages": packages, "modules": modules, "cpp": cpp, "presets": presets,
}
json.dump(facts, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "facts.json"), "w"), indent=1)
print("python", facts["python_lines"], facts["python_files"], "cpp", facts["cpp_lines"], facts["cpp_files"],
      "checks", facts["check_count"], "commits", commits, "since", first)
