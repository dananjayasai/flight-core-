"""AnimationToolbar - the one set of time controls (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 5), in STK's order:
Reset, Step back, Reverse, Play/Pause, Step forward, Slower, speed,
Faster, then the clock.

Two modes:
- live: drives FlightGear (MainWindow turns the signals into
  /sim/freeze/*, /sim/speed-up and the start-position commands). Step
  back, Reverse and Step forward are disabled; the clock shows scenario
  UTC. Every live control is disabled until FlightGear is connected
  (set_live_enabled), because the clock follows FlightGear's.
- replay: a recorded flight is loaded. Everything is enabled, the scrub
  slider and the session name appear, the clock shows position /
  duration, and Exit Replay goes back to live. This replaces the old
  replay transport bar that sat under the Replay panel, so there is
  only one set of time controls.

The toolbar holds no time state: MainWindow decides what each signal
means in the current mode and reports back with set_playing,
set_speed_text, set_clock_text and set_replay_position."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QSlider, QToolBar

from fgcore.gui.icons import icon

REPLAY_SPEEDS = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0)
REPLAY_STEP_SEC = 10.0
_SCRUB_RESOLUTION = 1000


def format_hms(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


class AnimationToolbar(QToolBar):
    reset_requested = Signal()
    play_requested = Signal()
    reverse_requested = Signal()
    pause_requested = Signal()
    step_requested = Signal(float)
    faster_requested = Signal()
    slower_requested = Signal()
    seek_requested = Signal(float)
    exit_replay_requested = Signal()
    # The green Start Scenario button: shown while a scenario sits at its
    # start (set_start_scenario_visible); MainWindow treats it as Play.
    start_scenario_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("Animation", parent)
        self.setObjectName("animationToolbar")
        self.setIconSize(QSize(20, 20))
        self._mode = "live"
        self._live_enabled = False
        self._playing = False
        # True while set_replay_position moves the slider, so that isn't
        # reported back as a user seek.
        self._updating_slider = False

        self._reset_action = self.addAction(icon("reset"), "Reset to Start")
        self._reset_action.triggered.connect(self.reset_requested)
        self._start_scenario_visible = False
        self._start_scenario_action = self.addAction("Start Scenario")
        self._start_scenario_action.triggered.connect(self.start_scenario_requested)
        self.widgetForAction(self._start_scenario_action).setStyleSheet(
            "QToolButton { background: #2e8b57; color: white; font-weight: bold; padding: 2px 10px;"
            " border-radius: 3px; } QToolButton:disabled { background: #5f7f6f; color: #d0d0d0; }"
        )
        self._step_back_action = self.addAction(icon("step_back"), f"Step back {REPLAY_STEP_SEC:.0f} s")
        self._step_back_action.triggered.connect(lambda: self.step_requested.emit(-REPLAY_STEP_SEC))
        self._reverse_action = self.addAction(icon("reverse"), "Play in reverse")
        self._reverse_action.triggered.connect(self.reverse_requested)
        self._play_pause_action = self.addAction(icon("play"), "Play")
        self._play_pause_action.triggered.connect(self._on_play_pause)
        self._step_forward_action = self.addAction(icon("step_forward"), f"Step forward {REPLAY_STEP_SEC:.0f} s")
        self._step_forward_action.triggered.connect(lambda: self.step_requested.emit(REPLAY_STEP_SEC))
        self.addSeparator()
        self._slower_action = self.addAction(icon("slower"), "Slower")
        self._slower_action.triggered.connect(self.slower_requested)
        self._speed_label = QLabel("1x")
        self._speed_label.setObjectName("speedReadout")
        self._speed_label.setToolTip("Simulation speed")
        self.addWidget(self._speed_label)
        self._faster_action = self.addAction(icon("faster"), "Faster")
        self._faster_action.triggered.connect(self.faster_requested)
        self.addSeparator()
        self._clock_label = QLabel("No scenario")
        self._clock_label.setObjectName("clockReadout")
        self.addWidget(self._clock_label)

        self._scrub_slider = QSlider(Qt.Orientation.Horizontal)
        self._scrub_slider.setRange(0, _SCRUB_RESOLUTION)
        self._scrub_slider.setMinimumWidth(240)
        self._scrub_slider.setToolTip("Drag to seek in the recorded flight")
        self._scrub_slider.valueChanged.connect(self._on_scrub_moved)
        self._scrub_action = self.addWidget(self._scrub_slider)
        self._replay_label = QLabel()
        self._replay_label_action = self.addWidget(self._replay_label)
        self._exit_replay_action = self.addAction(icon("exit"), "Exit Replay")
        self._exit_replay_action.triggered.connect(self.exit_replay_requested)
        self._apply_mode()

    def mode(self) -> str:
        return self._mode

    def reset_action(self) -> QAction:
        """The Reset to Start action, so the Scenario menu can show the
        same action (same enabled state, same handler)."""
        return self._reset_action

    def set_mode(self, mode: str, session_label: str = "") -> None:
        """"live" or "replay" (with the loaded session's name)."""
        self._mode = mode
        self._replay_label.setText(f"Replay: {session_label}" if mode == "replay" else "")
        self._playing = False
        self._apply_mode()

    def set_start_scenario_visible(self, visible: bool) -> None:
        """Shows or hides the Start Scenario button (live mode only)."""
        self._start_scenario_visible = visible
        self._apply_mode()

    def start_scenario_action(self) -> QAction:
        return self._start_scenario_action

    def set_speed_locked(self, reason: str | None) -> None:
        """Locks Slower/Faster with reason as their tooltip (the PDW stream
        needs real time), or unlocks them with None."""
        self._speed_lock_reason = reason
        self._apply_mode()

    def set_live_enabled(self, enabled: bool) -> None:
        self._live_enabled = enabled
        self._apply_mode()

    def _apply_mode(self) -> None:
        replay = self._mode == "replay"
        live_ok = replay or self._live_enabled
        for action in (self._reset_action, self._play_pause_action, self._slower_action, self._faster_action):
            action.setEnabled(live_ok)
            action.setToolTip(action.text() if live_ok else f"{action.text()} - connect to FlightGear first")
        reason = getattr(self, "_speed_lock_reason", None)
        if reason and not replay:
            for action in (self._slower_action, self._faster_action):
                action.setEnabled(False)
                action.setToolTip(f"{action.text()} - {reason}")
        for action in (self._step_back_action, self._reverse_action, self._step_forward_action):
            action.setEnabled(replay)
            action.setToolTip(action.text() if replay else f"{action.text()} - replay only")
        for action in (self._scrub_action, self._replay_label_action, self._exit_replay_action):
            action.setVisible(replay)
        self._start_scenario_action.setVisible(self._start_scenario_visible and not replay)
        self._start_scenario_action.setEnabled(live_ok)
        self._start_scenario_action.setToolTip(
            "Un-pause and fly the scenario route" if live_ok else "Start Scenario - connect to FlightGear first"
        )
        self.set_playing(self._playing)

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        self._play_pause_action.setIcon(icon("pause" if playing else "play"))
        self._play_pause_action.setText("Pause" if playing else "Play")
        self._apply_play_pause_tooltip()

    def _apply_play_pause_tooltip(self) -> None:
        """Tooltip follows the Play/Pause text, plus the connect hint while
        the live controls are disabled."""
        action = self._play_pause_action
        action.setToolTip(action.text() if action.isEnabled() else f"{action.text()} - connect to FlightGear first")

    def set_speed_text(self, text: str) -> None:
        self._speed_label.setText(text)

    def set_clock_text(self, text: str) -> None:
        self._clock_label.setText(text)

    def set_replay_position(self, position_sec: float, duration_sec: float) -> None:
        self._updating_slider = True
        try:
            fraction = position_sec / duration_sec if duration_sec > 0 else 0.0
            self._scrub_slider.setValue(int(max(0.0, min(1.0, fraction)) * _SCRUB_RESOLUTION))
        finally:
            self._updating_slider = False
        self._clock_label.setText(f"{format_hms(position_sec)} / {format_hms(duration_sec)}")

    def _on_play_pause(self) -> None:
        (self.pause_requested if self._playing else self.play_requested).emit()

    def _on_scrub_moved(self, value: int) -> None:
        if not self._updating_slider:
            self.seek_requested.emit(value / _SCRUB_RESOLUTION)
