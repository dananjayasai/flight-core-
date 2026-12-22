"""The STK-style Properties window (docs/superpowers/specs/2026-12-06-stk-
style-workspace-design.md, section 4): a page tree on the left, the
selected page on the right, OK / Cancel / Apply below (QDialogButtonBox's
Windows order). Apply is enabled only while something is unsaved. The
window is non-modal, so weather or route changes can be made while
flying, and it deletes itself when closed.

Pieces:
- EditBinding: one set of edits that Apply commits together. Pages that
  show parts of the same form share one binding (the emitter Basic, Radar,
  Mode, Antenna, Transmitter, Receiver and EOIR pages all show one
  EmitterForm), so Apply writes that form once. Subclasses implement
  validation_errors, show_errors, apply and revert, and call set_dirty.
- PropertyPage: a page's title, an optional note (for pages whose changes
  take effect at once, such as Fuel & Weather), and its body widget in a
  scroll area. A page without a binding is read-only or applies live.
- HostedWidgetPage: a page that shows one or more existing panels
  MainWindow owns (Fuel & Weather, the Route Manager, the FlightGear
  launcher with the emitter setup controls). The panels must outlive the
  window, so release() hands them back to their holder widget when the
  window closes.
- PropertiesWindow's optional title_for callback rebuilds the title after
  each Apply (a renamed object shows its new name at once).
- Group headers (sub-project D, STK's Basic / 2D Graphics / 3D Graphics):
  a page at ("Basic", "Time") with no ("Basic",) page gets a header item
  "Basic" made for it. A header has no page: selecting it, by click or by
  select_page, selects its first child that isn't hidden.
- PropertiesWindowManager: one window per object key. open() raises an
  existing window instead of building a second one; close() is used when
  the object is deleted.

OK = Apply, then close (stays open if a field is invalid). Cancel and
the title-bar X undo the unapplied edits and close. Apply with an invalid
field shows the message under the field and switches to its page."""

import logging
from typing import Callable, Hashable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

_ROLE_PAGE_INDEX = Qt.ItemDataRole.UserRole
_logger = logging.getLogger(__name__)


class EditBinding(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dirty = False

    def is_dirty(self) -> bool:
        return self._dirty

    def set_dirty(self, dirty: bool) -> None:
        if dirty != self._dirty:
            self._dirty = dirty
            self.changed.emit()

    def validation_errors(self) -> dict[str, str]:
        return {}

    def error_page(self, errors: dict[str, str]) -> tuple[str, ...] | None:
        """The page Apply should show for these errors when this binding's
        fields span several pages (the scenario Time and Description
        pages). None means the binding's first page."""
        return None

    def show_errors(self, errors: dict[str, str]) -> None:
        pass

    def apply(self) -> None:
        raise NotImplementedError

    def revert(self) -> None:
        raise NotImplementedError


class PropertyPage(QWidget):
    def __init__(
        self, path: tuple[str, ...], body: QWidget, binding: EditBinding | None = None, note: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.path = path
        self.binding = binding
        title = QLabel(" - ".join(path))
        title.setObjectName("pageTitle")
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        self._scroll.setWidget(body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 8)
        layout.setSpacing(8)
        layout.addWidget(title)
        if note:
            note_label = QLabel(note)
            note_label.setObjectName("liveNote")
            note_label.setWordWrap(True)
            layout.addWidget(note_label)
        layout.addWidget(self._scroll, stretch=1)

    def body_minimum_width(self) -> int:
        """The narrowest the page body can be without a sideways scroll
        bar (its minimumSizeHint width); PropertiesWindow sizes itself to
        the widest page."""
        return self._scroll.widget().minimumSizeHint().width()

    def release(self) -> None:
        """Called once when the window closes. Plain pages own their body,
        which closes with them."""


class HostedWidgetPage(PropertyPage):
    def __init__(
        self, path: tuple[str, ...], widgets: list[QWidget], holder: QWidget, binding: EditBinding | None = None,
        note: str | None = None, parent=None,
    ):
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(16)
        for widget in widgets:
            body_layout.addWidget(widget)
            # Reparenting hides a widget (QWidget.setParent), so show it
            # again inside this page.
            widget.show()
        body_layout.addStretch(1)
        super().__init__(path, body, binding, note, parent)
        self._hosted = list(widgets)
        self._holder = holder

    def release(self) -> None:
        """Moves the panels back into the hidden holder (addWidget
        reparents them), so deleting the window doesn't delete them. Each
        panel is handed back on its own, so one failure is logged and the
        remaining panels are still returned."""
        hosted, self._hosted = self._hosted, []
        for widget in hosted:
            try:
                self._holder.layout().addWidget(widget)
            except Exception:
                _logger.exception("Could not hand %r back to its holder", widget)


class PropertiesWindow(QDialog):
    def __init__(
        self, title: str, pages: list[PropertyPage], parent=None, title_for: Callable[[], str] | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        # Called after every Apply, so a rename shows in the title bar.
        self._title_for = title_for
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(780, 540)
        self._pages = pages
        self._released = False
        self._bindings: list[EditBinding] = []
        for page in pages:
            if page.binding is not None and page.binding not in self._bindings:
                self._bindings.append(page.binding)

        self._tree = QTreeWidget()
        self._tree.setObjectName("propertiesPageTree")
        self._tree.setHeaderHidden(True)
        self._tree.setFixedWidth(190)
        self._stack = QStackedWidget()
        self._items_by_path: dict[tuple[str, ...], QTreeWidgetItem] = {}
        for index, page in enumerate(pages):
            item = QTreeWidgetItem([page.path[-1]])
            item.setData(0, _ROLE_PAGE_INDEX, index)
            parent_item = self._group_item(page.path[:-1])
            if parent_item is None:
                self._tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            self._items_by_path[page.path] = item
            self._stack.addWidget(page)
        self._tree.expandAll()
        self._tree.currentItemChanged.connect(self._on_page_item_changed)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        self._apply_button = buttons.button(QDialogButtonBox.Apply)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._apply_button.clicked.connect(self.apply)

        body = QHBoxLayout()
        body.setSpacing(8)
        body.addWidget(self._tree)
        body.addWidget(self._stack, stretch=1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addLayout(body, stretch=1)
        layout.addWidget(buttons)

        for binding in self._bindings:
            binding.changed.connect(self._update_apply_button)
        if pages:
            self._tree.setCurrentItem(self._items_by_path[pages[0].path])
        self._update_apply_button()
        # Set once the first showEvent has sized the window to its widest page.
        self._fitted = False

    def _group_item(self, path: tuple[str, ...]) -> QTreeWidgetItem | None:
        """The tree item for path, or None for the root (an empty path).
        A path no page owns gets a header item (page index None), made
        once and nested under its own parent the same way."""
        if not path:
            return None
        item = self._items_by_path.get(path)
        if item is None:
            item = QTreeWidgetItem([path[-1]])
            item.setData(0, _ROLE_PAGE_INDEX, None)
            parent_item = self._group_item(path[:-1])
            if parent_item is None:
                self._tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            self._items_by_path[path] = item
        return item

    def showEvent(self, event) -> None:
        """On the first show only, widens the window to its widest page
        (_fit_widest_page). That waits for the show because the theme's
        padding and fonts reach the page bodies only once they are
        polished (show polishes the whole window first), and the minimum
        widths change with them."""
        if not self._fitted:
            self._fitted = True
            self._fit_widest_page()
        super().showEvent(event)

    def _fit_widest_page(self) -> None:
        """Widens the window past its 780 px default when a page's body
        needs more room (the hosted Fuel & Weather and FlightGear panels
        and the Platform Library grid do), so no page opens with a
        sideways scroll bar. The width is the page tree, the widest body's
        minimum width and the page and window margins, capped at the
        screen's available width."""
        widest = max((page.body_minimum_width() for page in self._pages), default=0)
        margins = 8 + 8 + 8 + 16 + 16 + 20  # window, tree-to-page gap, page margins, scroll bar
        needed = self._tree.width() + widest + margins
        screen = self.screen()
        if screen is not None:
            needed = min(needed, screen.availableGeometry().width())
        if needed > self.width():
            self.resize(needed, self.height())

    def bindings(self) -> list[EditBinding]:
        """The distinct bindings behind this window's pages, so the host can
        push a change made elsewhere (a 3D edit) into them."""
        return list(self._bindings)

    def page_paths(self) -> list[tuple[str, ...]]:
        return [page.path for page in self._pages]

    def select_page(self, path: tuple[str, ...]) -> None:
        item = self._items_by_path.get(tuple(path))
        if item is not None:
            self._tree.setCurrentItem(item)

    def set_page_hidden(self, path: tuple[str, ...], hidden: bool) -> None:
        """Hides or shows one page's entry in the page tree (C3b: a jammer
        has no Signal or Relay page, an ESM receiver no Link or Performance
        page). Hiding the page on show selects the first page still
        listed."""
        item = self._items_by_path[tuple(path)]
        item.setHidden(hidden)
        if hidden and self._tree.currentItem() is item:
            self._tree.setCurrentItem(next(i for i in self._items_by_path.values() if not i.isHidden()))

    def is_page_hidden(self, path: tuple[str, ...]) -> bool:
        return self._items_by_path[tuple(path)].isHidden()

    def current_page_path(self) -> tuple[str, ...] | None:
        page = self._stack.currentWidget()
        return page.path if page is not None else None

    def _on_page_item_changed(self, current, previous) -> None:
        """Shows the selected page. A header has no page, so selecting
        one selects its first child that isn't hidden instead (which
        calls this again for that child). If the user arrived at the
        header from its first child (pressing Up), that
        redirect would trap them in the group, so the item above the
        header is selected instead."""
        if current is None:
            return
        index = current.data(0, _ROLE_PAGE_INDEX)
        if index is not None:
            self._stack.setCurrentIndex(index)
            return
        if previous is not None and self._tree.itemAbove(previous) is current:
            above = self._tree.itemAbove(current)
            if above is not None:
                self._tree.setCurrentItem(above)
                return
        for row in range(current.childCount()):
            child = current.child(row)
            if not child.isHidden():
                self._tree.setCurrentItem(child)
                return

    def is_dirty(self) -> bool:
        return any(binding.is_dirty() for binding in self._bindings)

    def _update_apply_button(self) -> None:
        """Apply is enabled only while some page has unapplied changes;
        its tooltip says what it does, or why it is greyed out."""
        dirty = self.is_dirty()
        self._apply_button.setEnabled(dirty)
        self._apply_button.setToolTip(
            "Apply the changes and keep this window open" if dirty else "Apply - nothing has changed yet"
        )

    def apply(self) -> bool:
        """Validates every changed (dirty) binding, showing each message
        under its field, and commits them only if all are valid. A clean
        binding is not committed, so it is not validated either: its
        messages are cleared, and a stale value on a page the user didn't
        touch (a model file moved away since) never blocks an edit on
        another page. Returns False, showing the first page with a problem,
        or when a commit was refused (the binding stays dirty); otherwise
        True."""
        first_invalid = None
        for binding in self._bindings:
            errors = binding.validation_errors() if binding.is_dirty() else {}
            binding.show_errors(errors)
            if errors and first_invalid is None:
                first_invalid = binding
        if first_invalid is not None:
            path = first_invalid.error_page(first_invalid.validation_errors())
            if path is None or tuple(path) not in self._items_by_path:
                path = next(p for p in self._pages if p.binding is first_invalid).path
            self.select_page(path)
            return False
        for binding in self._bindings:
            if binding.is_dirty():
                binding.apply()
        self.refresh_title()
        self._update_apply_button()
        # A binding whose commit was refused (AttachmentBinding.apply when
        # MainWindow._apply_attachment returns False) stays dirty: report
        # failure so OK keeps the window open.
        return not self.is_dirty()

    def refresh_title(self) -> None:
        """Rebuilds the window title from title_for (when the window has
        one), e.g. after Apply or after the object was renamed elsewhere."""
        if self._title_for is not None:
            self.setWindowTitle(self._title_for())

    def accept(self) -> None:
        if self.apply():
            super().accept()

    def reject(self) -> None:
        for binding in self._bindings:
            if binding.is_dirty():
                binding.revert()
        super().reject()

    def done(self, result: int) -> None:
        """Every way the window closes ends here (OK, Cancel, X, and
        PropertiesWindowManager.close), so hosted panels are handed back
        before Qt deletes the window. A release error is logged and never
        keeps the window open or skips the other pages' panels."""
        try:
            if not self._released:
                self._released = True
                for page in self._pages:
                    try:
                        page.release()
                    except Exception:
                        _logger.exception("Properties page %r failed to release its panels", page.path)
        finally:
            super().done(result)


class PropertiesWindowManager(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._windows: dict[Hashable, PropertiesWindow] = {}

    def open(
        self, key: Hashable, factory: Callable[[], PropertiesWindow], page: tuple[str, ...] | None = None,
    ) -> PropertiesWindow:
        """Shows key's window, building it with factory() the first time;
        a second open() just brings the existing window to the front. page
        selects a page (e.g. ("FlightGear",))."""
        window = self._windows.get(key)
        if window is None:
            window = factory()
            self._windows[key] = window
            window.finished.connect(lambda _result, k=key, w=window: self._forget(k, w))
        if page is not None:
            window.select_page(page)
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _forget(self, key: Hashable, window: PropertiesWindow) -> None:
        if self._windows.get(key) is window:
            del self._windows[key]

    def window(self, key: Hashable) -> PropertiesWindow | None:
        return self._windows.get(key)

    def windows(self) -> list[PropertiesWindow]:
        """Every open window (a copy of the list, so a window closing while
        the caller loops doesn't disturb it)."""
        return list(self._windows.values())

    def close(self, key: Hashable) -> None:
        """Closes key's window without applying (the object was deleted or
        the scenario closed)."""
        window = self._windows.get(key)
        if window is not None:
            window.reject()

    def close_all(self) -> None:
        for key in list(self._windows):
            self.close(key)
