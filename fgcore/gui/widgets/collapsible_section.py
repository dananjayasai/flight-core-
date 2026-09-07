"""A collapsible container: a clickable header that shows/hides an
arbitrary body widget. Qt has no built-in for this (QToolBox switches
between panels rather than stacking independently collapsible ones) - this
is the standard QToolButton-header + hideable-body pattern.

Used to replace the old fixed Flight/Route Manager/Data Logging/Console tab
split with a single scrollable column on the Map screen where every section
can be independently expanded or collapsed.
"""

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import QSizePolicy, QToolButton, QVBoxLayout, QWidget

# Session 51 UI pass: an instant show/hide read as a jump-cut, especially
# for the taller bodies (Emitters/Patterns sections run to several hundred
# pixels) - a quick, snappy slide reads as a deliberate, responsive panel
# instead. Short enough not to feel like it's in the way when a user is
# clicking through several sections in a row.
_ANIMATION_MS = 180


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
        self._toggle.setCursor(Qt.PointingHandCursor)
        self._toggle.toggled.connect(self._on_toggled)

        self._body = body
        self._body.setVisible(start_expanded)
        self._body.setMaximumHeight(16777215 if start_expanded else 0)

        # Animates the body's own maximumHeight between 0 and its natural
        # sizeHint - the standard Qt idiom for an animated expand/collapse
        # (there's no built-in "AnimatedVisibility" property to target
        # directly). Reset back to the Qt-default max (16777215, QWIDGETSIZE_MAX)
        # once fully expanded so the body can still grow/shrink normally
        # afterward (a live table gaining rows, say) instead of staying
        # pinned at whatever height it happened to animate to.
        self._animation = QPropertyAnimation(self._body, b"maximumHeight", self)
        self._animation.setDuration(_ANIMATION_MS)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.finished.connect(self._on_animation_finished)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._toggle)
        layout.addWidget(self._body)

    def _on_toggled(self, checked: bool) -> None:
        self._toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        self._animation.stop()
        if checked:
            self._body.setVisible(True)
            self._body.setMaximumHeight(0)
            target_height = self._body.sizeHint().height()
            self._animation.setStartValue(0)
            self._animation.setEndValue(target_height)
        else:
            self._animation.setStartValue(self._body.height())
            self._animation.setEndValue(0)
        self._animation.start()

    def _on_animation_finished(self) -> None:
        if self._toggle.isChecked():
            # Let the body size freely again now that it's fully open -
            # otherwise its content (a table gaining rows, say) would stay
            # clipped to whatever height it happened to expand to.
            self._body.setMaximumHeight(16777215)
        else:
            self._body.setVisible(False)

    def set_expanded(self, expanded: bool) -> None:
        self._toggle.setChecked(expanded)

    def is_expanded(self) -> bool:
        return self._toggle.isChecked()
