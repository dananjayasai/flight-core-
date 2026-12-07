"""TimelineView and TimelinePanel - the Timeline dock (docs/superpowers/
specs/2026-12-06-stk-style-workspace-design.md, section 6).

TimelineView paints one row per emitter against a time axis: a red band
(upper half of the row) where that emitter detects the SUT, an amber band
(lower half) where the SUT's RWR detects that emitter, and a cyan cursor
at the current time. Times are seconds from the axis origin: the scenario
start in live mode (tick labels in UTC) or the recording start in Replay
(tick labels as elapsed time). The widget holds no detection logic:
MainWindow turns TimelineModel rows into ViewRow values and pushes them
here, and a row with a note (Replay's "not recorded") shows the note
instead of bars.

Zoom: Ctrl+wheel around the mouse, or the panel's Zoom in/Zoom out
buttons around the centre. Pan: the plain wheel. Fit shows the whole axis
again. A left click in the plot reports the clicked time (time_clicked);
Replay uses it to seek."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from fgcore.gui.widgets.animation_toolbar import format_hms

NAME_COLUMN_WIDTH = 170
HEADER_HEIGHT = 24
ROW_HEIGHT = 24
MIN_SPAN_SEC = 60.0
_RIGHT_MARGIN = 8
_BAND_INSET = 3
_MIN_TICK_SPACING_PX = 90
_TICK_STEPS_SEC = (10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400)
_WHEEL_ZOOM_STEP = 1.25
_WHEEL_PAN_FRACTION = 0.1

# Same palette as theme.qss: background, hairlines, text, accent.
BACKGROUND_COLOR = "#070b11"
GRID_COLOR = "#23374a"
TEXT_COLOR = "#c9d6e3"
MUTED_TEXT_COLOR = "#7f93a8"
CURSOR_COLOR = "#52dcf5"
DETECT_COLOR = "#ff5d5d"
RWR_COLOR = "#ffb020"


@dataclass(frozen=True)
class ViewRow:
    """One Timeline row: intervals are (start_sec, end_sec) from the axis
    origin. A non-empty note is shown instead of bars."""

    name: str
    detect: tuple[tuple[float, float], ...] = ()
    rwr: tuple[tuple[float, float], ...] = ()
    note: str = ""


class TimelineView(QWidget):
    time_clicked = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("timelineView")
        self._rows: list[ViewRow] = []
        self._axis_span_sec = 3600.0
        self._origin_utc: datetime | None = None
        self._view_start_sec = 0.0
        self._view_span_sec = 3600.0
        # True while the whole axis is shown. set_axis then keeps it
        # fitted as the axis grows (Extend, Keep flying); zooming in clears
        # it so the user's view stays where they put it.
        self._fitted = True
        self._cursor_sec: float | None = None
        self._empty_text = ""
        self._update_height()

    # -- data ------------------------------------------------------------------

    def set_axis(self, span_sec: float, origin_utc: datetime | None) -> None:
        """The axis runs from 0 to span_sec seconds after origin_utc (None:
        label ticks as elapsed time). A new origin always refits."""
        span_sec = max(span_sec, MIN_SPAN_SEC)
        if span_sec == self._axis_span_sec and origin_utc == self._origin_utc:
            return
        if origin_utc != self._origin_utc:
            self._fitted = True
        self._axis_span_sec = span_sec
        self._origin_utc = origin_utc
        if self._fitted:
            self.fit()
        else:
            self._view_span_sec = min(self._view_span_sec, span_sec)
            self._set_view_start(self._view_start_sec)
            self.update()

    def set_rows(self, rows: list[ViewRow]) -> None:
        self._rows = list(rows)
        self._update_height()
        self.update()

    def set_cursor(self, sec: float | None) -> None:
        if sec != self._cursor_sec:
            self._cursor_sec = sec
            self.update()

    def set_empty_text(self, text: str) -> None:
        """Shown in the plot area while there are no rows."""
        if text != self._empty_text:
            self._empty_text = text
            self.update()

    def _update_height(self) -> None:
        self.setMinimumHeight(HEADER_HEIGHT + max(len(self._rows), 2) * ROW_HEIGHT)

    # -- view window -----------------------------------------------------------

    def fit(self) -> None:
        self._view_start_sec = 0.0
        self._view_span_sec = self._axis_span_sec
        self._fitted = True
        self.update()

    def zoom(self, factor: float, anchor_sec: float | None = None) -> None:
        """factor > 1 zooms in, < 1 out. anchor_sec (default: the centre of
        the view) stays at the same x position."""
        if anchor_sec is None:
            anchor_sec = self._view_start_sec + self._view_span_sec / 2.0
        ratio = (anchor_sec - self._view_start_sec) / self._view_span_sec
        self._view_span_sec = min(max(self._view_span_sec / factor, MIN_SPAN_SEC), self._axis_span_sec)
        self._set_view_start(anchor_sec - ratio * self._view_span_sec)
        self._fitted = self._view_span_sec >= self._axis_span_sec
        self.update()

    def pan(self, fraction: float) -> None:
        """Moves the view by fraction of its width (positive = later)."""
        self._set_view_start(self._view_start_sec + fraction * self._view_span_sec)
        self.update()

    def _set_view_start(self, start_sec: float) -> None:
        self._view_start_sec = min(max(start_sec, 0.0), self._axis_span_sec - self._view_span_sec)

    # -- geometry --------------------------------------------------------------

    def _plot_width(self) -> float:
        return max(1.0, self.width() - NAME_COLUMN_WIDTH - _RIGHT_MARGIN)

    def x_for(self, sec: float) -> float:
        return NAME_COLUMN_WIDTH + (sec - self._view_start_sec) / self._view_span_sec * self._plot_width()

    def sec_for(self, x: float) -> float:
        return self._view_start_sec + (x - NAME_COLUMN_WIDTH) / self._plot_width() * self._view_span_sec

    def band_y(self, row_index: int, channel: int) -> tuple[int, int]:
        """(top, height) of a row's band: channel 0 = detection (red,
        upper half), 1 = SUT RWR (amber, lower half)."""
        height = (ROW_HEIGHT - 2 * _BAND_INSET) // 2
        return HEADER_HEIGHT + row_index * ROW_HEIGHT + _BAND_INSET + channel * height, height

    def _tick_step(self) -> int:
        px_per_sec = self._plot_width() / self._view_span_sec
        for step in _TICK_STEPS_SEC:
            if step * px_per_sec >= _MIN_TICK_SPACING_PX:
                return step
        return _TICK_STEPS_SEC[-1]

    def _tick_label(self, sec: float, step: int) -> str:
        if self._origin_utc is None:
            return format_hms(sec)
        return (self._origin_utc + timedelta(seconds=sec)).strftime("%H:%M:%S" if step < 60 else "%H:%M")

    # -- painting --------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(BACKGROUND_COLOR))
        plot_left = float(NAME_COLUMN_WIDTH)
        plot_right = float(self.width() - _RIGHT_MARGIN)
        self._paint_axis(painter, plot_left, plot_right)
        for index, row in enumerate(self._rows):
            self._paint_row(painter, index, row, plot_left, plot_right)
        if not self._rows and self._empty_text:
            painter.setPen(QColor(MUTED_TEXT_COLOR))
            painter.drawText(
                QRectF(plot_left, HEADER_HEIGHT, plot_right - plot_left, self.height() - HEADER_HEIGHT),
                Qt.AlignCenter | Qt.TextWordWrap, self._empty_text,
            )
        if self._cursor_sec is not None:
            x = self.x_for(self._cursor_sec)
            if plot_left <= x <= plot_right:
                painter.setPen(QPen(QColor(CURSOR_COLOR), 1))
                painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        painter.end()

    def _paint_axis(self, painter: QPainter, plot_left: float, plot_right: float) -> None:
        painter.setPen(QColor(GRID_COLOR))
        painter.drawLine(QPointF(0, HEADER_HEIGHT - 1), QPointF(self.width(), HEADER_HEIGHT - 1))
        painter.drawLine(QPointF(plot_left - 1, 0), QPointF(plot_left - 1, self.height()))
        step = self._tick_step()
        sec = math.ceil(self._view_start_sec / step) * step
        view_end = self._view_start_sec + self._view_span_sec
        while sec <= view_end:
            x = self.x_for(sec)
            painter.setPen(QColor(GRID_COLOR))
            painter.drawLine(QPointF(x, HEADER_HEIGHT - 6), QPointF(x, self.height()))
            painter.setPen(QColor(TEXT_COLOR))
            painter.drawText(QPointF(x + 3, HEADER_HEIGHT - 8), self._tick_label(sec, step))
            sec += step

    def _paint_row(self, painter: QPainter, index: int, row: ViewRow, plot_left: float, plot_right: float) -> None:
        top = HEADER_HEIGHT + index * ROW_HEIGHT
        painter.setPen(QColor(GRID_COLOR))
        painter.drawLine(QPointF(0, top + ROW_HEIGHT - 1), QPointF(self.width(), top + ROW_HEIGHT - 1))
        painter.setPen(QColor(TEXT_COLOR))
        name = QFontMetrics(self.font()).elidedText(row.name, Qt.ElideRight, NAME_COLUMN_WIDTH - 16)
        painter.drawText(QRectF(8, top, NAME_COLUMN_WIDTH - 16, ROW_HEIGHT), Qt.AlignVCenter | Qt.AlignLeft, name)
        if row.note:
            painter.setPen(QColor(MUTED_TEXT_COLOR))
            painter.drawText(
                QRectF(plot_left + 8, top, plot_right - plot_left - 8, ROW_HEIGHT),
                Qt.AlignVCenter | Qt.AlignLeft, row.note,
            )
            return
        for channel, intervals, color in ((0, row.detect, DETECT_COLOR), (1, row.rwr, RWR_COLOR)):
            band_top, band_height = self.band_y(index, channel)
            for start_sec, end_sec in intervals:
                left = max(self.x_for(start_sec), plot_left)
                right = min(self.x_for(end_sec), plot_right)
                if right < plot_left or left > plot_right:
                    continue
                # A single sample is a zero-length interval; 2 px keeps it visible.
                painter.fillRect(QRectF(left, band_top, max(right - left, 2.0), band_height), QColor(color))

    # -- input -----------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        x = event.position().x()
        if event.button() == Qt.LeftButton and x >= NAME_COLUMN_WIDTH:
            self.time_clicked.emit(min(max(self.sec_for(x), 0.0), self._axis_span_sec))
        super().mousePressEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta()
        steps = (delta.y() or delta.x()) / 120.0
        if event.modifiers() & Qt.ControlModifier:
            x = event.position().x()
            self.zoom(_WHEEL_ZOOM_STEP ** steps, self.sec_for(x) if x >= NAME_COLUMN_WIDTH else None)
        else:
            self.pan(-_WHEEL_PAN_FRACTION * steps)
        event.accept()


class TimelinePanel(QWidget):
    """The Timeline dock's contents: a legend and Zoom in / Zoom out / Fit
    buttons above the TimelineView, which scrolls vertically when there are
    more rows than fit."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = TimelineView()
        header = QHBoxLayout()
        header.setContentsMargins(4, 2, 4, 2)
        for color, text in ((DETECT_COLOR, "Emitter detects SUT"), (RWR_COLOR, "SUT RWR detects emitter")):
            header.addWidget(QLabel(f'<span style="color:{color}">&#9632;</span> {text}'))
        header.addStretch(1)
        hint = QLabel("Wheel: scroll  ·  Ctrl+wheel: zoom")
        hint.setObjectName("mutedLabel")
        header.addWidget(hint)
        for text, slot in (("Zoom in", lambda: self.view.zoom(2.0)), ("Zoom out", lambda: self.view.zoom(0.5)),
                           ("Fit", self.view.fit)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            header.addWidget(button)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.view)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(header)
        layout.addWidget(scroll, stretch=1)
