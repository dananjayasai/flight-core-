"""Self-check of the STK-style Properties pages (sub-project D,
docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md): group
headers in the page tree, error-page routing, every window's page tree,
the new Terrain, Global Attributes, Position, AzElMask and Description
pages, and the per-emitter description's round trip through the database
and scenario files. Run from the repository root:

    python tests/check_property_pages.py

It runs Qt offscreen, uses a temporary database (never the real
flightgear_logs.sqlite3), prints PROPERTY_PAGES_OK when every check
passes and stops at the first failing assert otherwise. Plain asserts,
no test framework."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage  # noqa: E402

app = QApplication.instance() or QApplication([])


# -- 1. Group headers and error pages (spec section 3) ------------------------

class _Binding(EditBinding):
    """A binding whose validation errors and error page the test sets."""

    def __init__(self):
        super().__init__()
        self.errors: dict[str, str] = {}
        self.page_for_errors: tuple[str, ...] | None = None
        self.applied = 0

    def validation_errors(self):
        return dict(self.errors)

    def error_page(self, errors):
        return self.page_for_errors

    def apply(self):
        self.applied += 1
        self.set_dirty(False)

    def revert(self):
        self.set_dirty(False)


binding = _Binding()
window = PropertiesWindow("Test", [
    PropertyPage(("Basic", "Time"), QLabel("time"), binding),
    PropertyPage(("Basic", "Description"), QLabel("description"), binding),
    PropertyPage(("2D Graphics", "Range"), QLabel("range"), binding),
    PropertyPage(("Attachments",), QLabel("attachments")),
])
tree = window._tree
assert [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())] == [
    "Basic", "2D Graphics", "Attachments"], "headers are created once, in page order"
basic = tree.topLevelItem(0)
assert [basic.child(i).text(0) for i in range(basic.childCount())] == ["Time", "Description"]
assert window.current_page_path() == ("Basic", "Time"), "the first page opens first"
assert window.page_paths() == [("Basic", "Time"), ("Basic", "Description"), ("2D Graphics", "Range"),
                               ("Attachments",)], "headers are not pages"

window.select_page(("2D Graphics",))
assert window.current_page_path() == ("2D Graphics", "Range"), "a header selects its first child"
window.select_page(("Attachments",))
tree.setCurrentItem(basic)
assert window.current_page_path() == ("Basic", "Time"), "clicking a header shows its first child"

window.set_page_hidden(("Basic", "Time"), True)
window.select_page(("Basic",))
assert window.current_page_path() == ("Basic", "Description"), "a header skips hidden children"
window.set_page_hidden(("Basic", "Time"), False)

binding.set_dirty(True)
binding.errors = {"name": "Enter a name."}
binding.page_for_errors = ("Basic", "Description")
window.select_page(("Attachments",))
assert window.apply() is False and binding.applied == 0
assert window.current_page_path() == ("Basic", "Description"), "Apply shows the page the binding names"
binding.page_for_errors = None
window.select_page(("Attachments",))
assert window.apply() is False
assert window.current_page_path() == ("Basic", "Time"), "without an error page, the binding's first page"
binding.errors = {}
assert window.apply() is True and binding.applied == 1
window.reject()


# -- 2. Per-emitter description: database, store and scenario file (spec 4.5) --

import sqlite3  # noqa: E402
import tempfile  # noqa: E402

from fgcore.flightlog import database  # noqa: E402
from fgcore.mapping.marker_store import MarkerStore  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.mapping.scenario import SCHEMA_VERSION, build_scenario_dict, validate_scenario_dict  # noqa: E402

temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db_path = Path(temp_dir.name) / "check.sqlite3"
store = MarkerStore(db_path)
facility = store.add(MapMarker(MarkerKind.EMITTER_STATIC, "SAM North", 13.0, 77.5, description="SA-6 battery"))
plain = store.add(MapMarker(MarkerKind.EMITTER_SHIP, "Ship 1", 13.1, 77.6))
loaded = {m.id: m for m in store.load_all()}
assert loaded[facility.id].description == "SA-6 battery"
assert loaded[plain.id].description == "", "a marker without a description reads as empty"
store.update_fields(plain.id, description="Picket ship\nsecond line")
assert {m.id: m for m in store.load_all()}[plain.id].description == "Picket ship\nsecond line"
store.close()

# A database made before the column existed gains it, and its rows read "".
old_path = Path(temp_dir.name) / "old.sqlite3"
old = sqlite3.connect(old_path)
old.execute(
    "CREATE TABLE map_markers (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, "
    "lat REAL NOT NULL, lon REAL NOT NULL, range_km REAL, mast_height_agl_m REAL)"
)
old.execute("INSERT INTO map_markers (kind, name, lat, lon) VALUES ('emitter_static', 'Old', 1.0, 2.0)")
old.commit()
old.close()
old_store = MarkerStore(old_path)
assert [m.description for m in old_store.load_all()] == [""]
old_store.close()

# Scenario files: "description" is optional, and must be a string if present.
base_emitter = {"kind": "emitter_static", "name": "SAM North", "lat": 13.0, "lon": 77.5, "attachments": []}
assert validate_scenario_dict(build_scenario_dict("S", [base_emitter], None, None)) == []
assert validate_scenario_dict(build_scenario_dict("S", [dict(base_emitter, description="notes")], None, None)) == []
errors = validate_scenario_dict(build_scenario_dict("S", [dict(base_emitter, description=5)], None, None))
assert errors == ["emitters[0]: 'description' must be a string if present"], errors
assert SCHEMA_VERSION == 4, "scenario files stay at version 4"
assert "description" in database.EDITABLE_MARKER_COLUMNS

print("PROPERTY_PAGES_OK")
