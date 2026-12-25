"""Check: per-object graphics settings and their storage
(docs/superpowers/specs/2026-12-24-object-graphics-design.md, sections 3-4).

1  dict round trip; unset fields left out;
2  bad fields dropped and limits enforced when read (a hand-edited file
   can't crash FlightCore or make it draw millions of rings);
3  label text for every mode, 2D and 3D; show/hide;
4  database: an old database upgrades, add/update round trip;
5  scenario files: version 7 round trip with emitter and SUT graphics,
   version 6 loads, the validator rejects bad graphics.

Run: python tests/check_object_graphics.py  ->  OBJECT_GRAPHICS_OK"""

import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.mapping.object_graphics import (  # noqa: E402
    MAX_CONTOURS,
    ObjectGraphics,
    effective_show,
    graphics_from_dict,
    graphics_to_dict,
    label_3d_for,
    label_for,
    validate_graphics,
)

# 1. Round trip; an unstyled object stores {}.
styled = ObjectGraphics(colour="#ff8800", show=True, label_mode="custom", label_text="SAM site", symbol="star",
                        symbol_size="large", line_width=3, contours_km=(10.0, 25.0), contour_style="solid",
                        contour_labels=False, contour_ticks=True, show_3d=False, label_3d=True, route_3d=False)
assert graphics_from_dict(graphics_to_dict(styled)) == styled
assert graphics_to_dict(ObjectGraphics()) == {}
assert graphics_from_dict({}) == ObjectGraphics() and graphics_from_dict("nope") is None

# 2. Bad fields are dropped; limits hold.
bad = graphics_from_dict({
    "colour": "red", "line_width": 9, "symbol": "skull", "show": "yes", "label_mode": 3,
    "contours_km": [5, 1e9, float("nan"), 5, True, "10", -1] + list(range(20, 40)),
    "label_text": "x" * 500 + "\n",
})
assert bad.colour is None and bad.line_width is None and bad.symbol is None and bad.show is None
assert bad.label_mode is None
assert bad.contours_km == (5.0,) + tuple(float(k) for k in range(20, 29)), bad.contours_km
assert len(bad.contours_km) == MAX_CONTOURS
assert bad.label_text == "x" * 40
assert graphics_from_dict({"line_width": True}).line_width is None, "a bool is not a width"
assert graphics_from_dict({"contours_km": [50, 10]}).contours_km == (10.0, 50.0), "sorted"
huge = graphics_from_dict({"contours_km": [1.0] * 10_000_000})  # looks at a bounded part only
assert huge.contours_km == (1.0,)
assert validate_graphics(ObjectGraphics(label_mode="custom", label_text=" ")) == {
    "label_text": "Type the label text, or choose another label."}
assert "contours_km" in validate_graphics(ObjectGraphics(contours_km=tuple(float(k) for k in range(1, 12))))
assert validate_graphics(styled) == {}

# 3. Labels and show.
assert label_for(None, "Bandit", "A1") == "A1 Bandit", "unset = today's label"
assert label_for(ObjectGraphics(label_mode="name"), "Bandit", "A1") == "Bandit"
assert label_for(ObjectGraphics(label_mode="short_id"), "Bandit", "A1") == "A1"
assert label_for(ObjectGraphics(label_mode="short_id"), "Bandit", None) == "Bandit"
assert label_for(ObjectGraphics(label_mode="off"), "Bandit", "A1") == ""
assert label_for(styled, "Bandit", "A1") == "SAM site"
assert label_3d_for(None, "Bandit", "A1") == "Bandit", "the 3D View has always shown the name"
assert label_3d_for(ObjectGraphics(label_mode="short_id"), "Bandit", "A1") == "A1"
assert label_3d_for(ObjectGraphics(label_3d=False), "Bandit", "A1") == ""
assert effective_show(None) and effective_show(None, in_3d=True)
assert not effective_show(ObjectGraphics(show=False)) and not effective_show(ObjectGraphics(show=False), True)
assert effective_show(ObjectGraphics(show=False, show_3d=True), True), "show_3d wins in 3D"
assert not effective_show(styled, in_3d=True) and effective_show(styled)

# 4. Database.
from fgcore.mapping.marker_store import MarkerStore  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:  # the stores keep their SQLite files open
    old_db = Path(folder) / "old.db"
    conn = sqlite3.connect(old_db)
    conn.execute("CREATE TABLE map_markers (id INTEGER PRIMARY KEY, kind TEXT, name TEXT, lat REAL, lon REAL, "
                 "range_km REAL)")
    conn.execute("INSERT INTO map_markers (kind, name, lat, lon, range_km) VALUES ('emitter_static', 'F', 1, 2, 5)")
    conn.commit()
    conn.close()
    store = MarkerStore(old_db)
    marker = store.load_all()[0]
    assert marker.graphics is None
    store.update_fields(marker.id, graphics=styled)
    assert store.load_all()[0].graphics == styled
    store.update_fields(marker.id, graphics=None)
    assert store.load_all()[0].graphics is None
    added = MarkerStore(Path(folder) / "new.db").add(MapMarker(MarkerKind.EMITTER_SHIP, "S", 1.0, 2.0,
                                                               graphics=ObjectGraphics(colour="#00ff00")))
    assert MarkerStore(Path(folder) / "new.db").load_all()[0].graphics == ObjectGraphics(colour="#00ff00")
    assert added.id is not None

# 5. Scenario files.
from fgcore.mapping.scenario import SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS, build_scenario_dict, validate_scenario_dict  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_from_dict, scenario_meta_dict  # noqa: E402

assert SCHEMA_VERSION >= 7 and 7 in SUPPORTED_SCHEMA_VERSIONS
info = ScenarioInfo(name="g", sut_graphics=ObjectGraphics(colour="#123abc", label_mode="off"))
entry = {"kind": "emitter_static", "name": "F", "lat": 1.0, "lon": 2.0, "attachments": [],
         "graphics": graphics_to_dict(styled)}
data = build_scenario_dict("g", [entry], None, None, meta=scenario_meta_dict(info))
assert validate_scenario_dict(data) == [], validate_scenario_dict(data)
assert scenario_info_from_dict(data, "x/g.json").sut_graphics == info.sut_graphics
assert graphics_from_dict(data["emitters"][0]["graphics"]) == styled
for bad_graphics in ({"colour": "red"}, {"contours_km": list(range(1, 12))}, {"contours_km": [1e9]},
                     {"label_text": "x" * 41}, {"sparkle": True}, "blue"):
    bad_data = build_scenario_dict("g", [dict(entry, graphics=bad_graphics)], None, None)
    assert validate_scenario_dict(bad_data), bad_graphics
bad_meta = build_scenario_dict("g", [], None, None, meta={**scenario_meta_dict(info), "sut_graphics": {"show": 1}})
assert validate_scenario_dict(bad_meta), "bad SUT graphics refused"
v6 = build_scenario_dict("g", [dict(entry)], None, None, meta=scenario_meta_dict(ScenarioInfo(name="g")))
v6["schema_version"] = 6
del v6["emitters"][0]["graphics"]
assert validate_scenario_dict(v6) == [] and scenario_info_from_dict(v6, "x/g.json").sut_graphics is None

print("OBJECT_GRAPHICS_OK")
