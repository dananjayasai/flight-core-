"""EmitterPalettePanel - a row of per-kind buttons that place an emitter
on the map two ways, as an alternative to digging through the right-click
"Add Emitter" submenu (see MapView.contextMenuEvent):

- Drag a button onto the map and drop it where you want the emitter -
  MapView.dropEvent decodes the kind and reaches the exact same
  emitter_context_requested signal the right-click submenu already uses.
- Click a button to "arm" it (it stays checked), then click anywhere on
  the map to place one emitter of that kind there - MapView disarms
  itself after one placement (see MapView.set_armed_emitter_kind).

Either path ends up at MapPanel._on_emitter_context -> AddEmitterDialog,
same as the right-click submenu, so placing this way still asks for a
name/range/mast height/presets - no parallel "quick add" path that could
drift out of sync with the real one.
"""

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QWidget

from fgcore.gui.widgets.map_view import EMITTER_DRAG_MIME_TYPE, EMITTER_MENU_KINDS
from fgcore.mapping.models import MarkerKind


class _PaletteButton(QPushButton):
    """A checkable button that also starts a drag once the mouse moves
    past Qt's own drag-start threshold while pressed - short moves (a
    plain click) still toggle it normally, since mouseMoveEvent only
    fires drag.exec() past that threshold."""

    def __init__(self, label: str, kind: MarkerKind, parent=None):
        super().__init__(label, parent)
        self._kind = kind
        self.setCheckable(True)
        self._press_pos = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press_pos = event.position()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._press_pos is not None
            and (event.buttons() & Qt.LeftButton)
            and (event.position() - self._press_pos).manhattanLength() >= QApplication.startDragDistance()
        ):
            self._press_pos = None
            mime = QMimeData()
            mime.setData(EMITTER_DRAG_MIME_TYPE, self._kind.name.encode("ascii"))
            drag = QDrag(self)
            drag.setMimeData(mime)
            drag.exec(Qt.CopyAction)
            return
        super().mouseMoveEvent(event)


class EmitterPalettePanel(QWidget):
    # The armed kind changed (a button was checked) or was cleared (the
    # checked button was clicked again) - None means "nothing armed".
    # MapPanel wires this straight to MapView.set_armed_emitter_kind.
    armed_kind_changed = Signal(object)  # MarkerKind | None

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[MarkerKind, _PaletteButton] = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Place Emitter:"))
        for label, kind in EMITTER_MENU_KINDS:
            button = _PaletteButton(label, kind)
            button.setToolTip(f"Click, then click the map to place a {label.lower()}.\nOr drag this button onto the map.")
            button.clicked.connect(lambda _checked=False, k=kind: self._on_button_clicked(k))
            layout.addWidget(button)
            self._buttons[kind] = button
        layout.addStretch(1)

    def _on_button_clicked(self, kind: MarkerKind) -> None:
        button = self._buttons[kind]
        if button.isChecked():
            for other_kind, other_button in self._buttons.items():
                if other_kind is not kind:
                    other_button.setChecked(False)
            self.armed_kind_changed.emit(kind)
        else:
            self.armed_kind_changed.emit(None)

    def clear_armed(self) -> None:
        """Un-checks whichever button is armed, without re-emitting
        armed_kind_changed - called after MapView has already consumed a
        one-shot placement (or Escape), so the map side is already clear."""
        for button in self._buttons.values():
            button.setChecked(False)
