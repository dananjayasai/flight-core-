"""Compact media-player-style transport bar for session Replay (session 27),
docked directly under the map (Flight tab) - the actual moment-to-moment
playback controls (seek/play/pause/step/stop/speed) belong next to what
they're controlling, not tucked away in the System tab's own ReplayPanel,
which stays focused on the one-time "pick a session and load it" setup
plus the "Drive FlightGear (ghost)" toggle. Both widgets are driven by the
same MainWindow handlers (see main_window.py's "session replay" section) -
this one never touches the database or FlightGear itself.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

_SPEED_OPTIONS = [
    ("0.5x", 0.5),
    ("1x", 1.0),
    ("2x", 2.0),
    ("5x", 5.0),
    ("10x", 10.0),
    ("20x", 20.0),
]
_SCRUB_RESOLUTION = 1000  # slider steps across the whole session duration
_SKIP_SECONDS = 10.0


def _format_hms(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class ReplayTransportBar(QWidget):
    play_requested = Signal()
    pause_requested = Signal()
    stop_requested = Signal()
    seek_requested = Signal(float)  # fraction 0..1 of session duration
    skip_requested = Signal(float)  # seconds, signed (+forward/-back)
    speed_changed = Signal(float)  # multiplier

    def __init__(self, parent=None):
        super().__init__(parent)

        self._is_playing = False
        # Guards set_playback_state's programmatic slider updates from
        # re-emitting seek_requested - QSlider.setValue() fires
        # valueChanged the same as a user drag would, with no built-in way
        # to tell the two apart.
        self._updating_slider = False

        self._label = QLabel("Replay:")
        self._session_label = QLabel("no session loaded")
        self._session_label.setObjectName("hoverReadout")

        self._scrub_slider = QSlider(Qt.Horizontal)
        self._scrub_slider.setRange(0, _SCRUB_RESOLUTION)
        self._scrub_slider.sliderMoved.connect(self._on_scrub_moved)
        self._time_label = QLabel("00:00 / 00:00")

        seek_row = QHBoxLayout()
        seek_row.addWidget(self._scrub_slider, stretch=1)
        seek_row.addWidget(self._time_label)

        self._restart_button = QPushButton("⏮")  # |<< restart
        self._restart_button.setToolTip("Jump to the start")
        self._restart_button.clicked.connect(lambda: self.seek_requested.emit(0.0))

        self._skip_back_button = QPushButton(f"⏪ {_SKIP_SECONDS:.0f}s")
        self._skip_back_button.setToolTip(f"Back {_SKIP_SECONDS:.0f} seconds")
        self._skip_back_button.clicked.connect(lambda: self.skip_requested.emit(-_SKIP_SECONDS))

        self._play_pause_button = QPushButton("▶ Play")
        self._play_pause_button.setObjectName("primaryButton")
        self._play_pause_button.setToolTip("Play / Pause")
        self._play_pause_button.clicked.connect(self._on_play_pause_clicked)

        self._skip_forward_button = QPushButton(f"{_SKIP_SECONDS:.0f}s ⏩")
        self._skip_forward_button.setToolTip(f"Forward {_SKIP_SECONDS:.0f} seconds")
        self._skip_forward_button.clicked.connect(lambda: self.skip_requested.emit(_SKIP_SECONDS))

        self._jump_end_button = QPushButton("⏭")  # >>| jump to end
        self._jump_end_button.setToolTip("Jump to the end")
        self._jump_end_button.clicked.connect(lambda: self.seek_requested.emit(1.0))

        self._stop_button = QPushButton("⏹ Stop")
        self._stop_button.setToolTip("Stop and reset to the start")
        self._stop_button.clicked.connect(self.stop_requested)

        self._speed_combo = QComboBox()
        for label, _value in _SPEED_OPTIONS:
            self._speed_combo.addItem(label)
        self._speed_combo.setCurrentIndex(1)  # 1x
        self._speed_combo.currentIndexChanged.connect(self._on_speed_changed)

        controls_row = QHBoxLayout()
        controls_row.addWidget(self._label)
        controls_row.addWidget(self._session_label)
        controls_row.addStretch(1)
        controls_row.addWidget(self._restart_button)
        controls_row.addWidget(self._skip_back_button)
        controls_row.addWidget(self._play_pause_button)
        controls_row.addWidget(self._skip_forward_button)
        controls_row.addWidget(self._jump_end_button)
        controls_row.addWidget(self._stop_button)
        controls_row.addWidget(QLabel("Speed:"))
        controls_row.addWidget(self._speed_combo)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(seek_row)
        layout.addLayout(controls_row)

        self.set_loaded(False)

    # -- user interaction -------------------------------------------------------

    def _on_play_pause_clicked(self) -> None:
        if self._is_playing:
            self.pause_requested.emit()
        else:
            self.play_requested.emit()

    def _on_speed_changed(self, index: int) -> None:
        self.speed_changed.emit(_SPEED_OPTIONS[index][1])

    def _on_scrub_moved(self, value: int) -> None:
        if self._updating_slider:
            return
        self.seek_requested.emit(value / _SCRUB_RESOLUTION)

    # -- state sync (called by MainWindow) ---------------------------------------

    def set_loaded(self, loaded: bool, session_label: str = "", duration_sec: float = 0.0) -> None:
        """Enables/disables every control - nothing to play until a
        session's samples have actually been fetched (MainWindow._on_replay_
        session_load_requested)."""
        for widget in (
            self._restart_button, self._skip_back_button, self._play_pause_button,
            self._skip_forward_button, self._jump_end_button, self._stop_button,
            self._scrub_slider,
        ):
            widget.setEnabled(loaded)
        self._session_label.setText(session_label if loaded else "no session loaded")
        if not loaded:
            self._time_label.setText("00:00 / 00:00")
            self._scrub_slider.setValue(0)
            self.set_playback_state(0.0, 0.0, is_playing=False)

    def set_playback_state(self, position_sec: float, duration_sec: float, is_playing: bool) -> None:
        """Called every replay tick while playing (or after a seek/pause/
        stop) to keep the slider/time/play-pause button in sync - does NOT
        re-emit seek_requested (see _updating_slider)."""
        self._is_playing = is_playing
        self._play_pause_button.setText("⏸ Pause" if is_playing else "▶ Play")
        self._updating_slider = True
        try:
            fraction = position_sec / duration_sec if duration_sec > 0 else 0.0
            self._scrub_slider.setValue(int(max(0.0, min(1.0, fraction)) * _SCRUB_RESOLUTION))
        finally:
            self._updating_slider = False
        self._time_label.setText(f"{_format_hms(position_sec)} / {_format_hms(duration_sec)}")
