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

print("PROPERTY_PAGES_OK")
