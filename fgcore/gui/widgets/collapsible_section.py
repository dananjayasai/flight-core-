"""A collapsible container: a clickable header that shows/hides an
arbitrary body widget. Qt has no built-in for this (QToolBox switches
between panels rather than stacking independently collapsible ones) - this
is the standard QToolButton-header + hideable-body pattern.

Used to replace the old fixed Flight/Route Manager/Data Logging/Console tab
split with a single scrollable column on the Map screen where every section
can be independently expanded or collapsed.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSizePolicy, QToolButton, QVBoxLayout, QWidget


class CollapsibleSection(QWidget):
    def __init__(self, title: str, body: QWidget, start_expanded: bool = False, parent=None):
        super().__init__(parent)

        self._toggle = QToolButton()
        self._toggle.setText(title)
        self._toggle.setCheckable(True)
        self._toggle.setChecked(start_expanded)
        self._toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._toggle.setArrowType(Qt.DownArrow if start_expanded else Qt.RightArrow)
        self._toggle.setObjectName("collapsibleSectionHeader")
        self._toggle.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._toggle.toggled.connect(self._on_toggled)

        self._body = body
        self._body.setVisible(start_expanded)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._toggle)
        layout.addWidget(self._body)

    def _on_toggled(self, checked: bool) -> None:
        self._toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        self._body.setVisible(checked)

    def set_expanded(self, expanded: bool) -> None:
        self._toggle.setChecked(expanded)

    def is_expanded(self) -> bool:
        return self._toggle.isChecked()
