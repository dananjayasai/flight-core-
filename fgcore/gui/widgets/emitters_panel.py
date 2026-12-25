"""Live table of every emitter (static/airborne/marine/ship) added via the
map's right-click "Add Emitter" menu, showing type, range, and Angle of
Arrival (AOA) relative to the main aircraft - computed by
fgcore/mapping/emitters.py each telemetry sample. Adding an emitter itself
happens on the map (see map_view.py's contextMenuEvent), not here.

Also hosts the one-time "install the airborne emitter control script into
FlightGear" flow (fgcore/protocol/flightcore_emitters.nas -> the user's
FlightGear $FG_HOME/Nasal/ folder - see that file's own header comment)
and, for airborne emitters specifically, a double-click control dialog:
manual lat/lon/altitude/heading/speed, a waypoint-route mode (custom
points or a generated circle/racetrack/figure-8 pattern - see
fgcore/mapping/emitters.py's advance_along_route/generate_*_waypoints),
and a live readout that keeps updating while the dialog stays open
(non-modal, unlike a typical Qt dialog).
"""

import math
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QInputDialog,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.widgets.export_pdw_dialog import ExportPdwDialog
from fgcore.attachments.model import ROLE_ESM, Attachment, AttachmentType
from fgcore.comms.report import format_ber, status_text
from fgcore.los.attachment_detection import REASON_NOT_PAINTED, REASON_TERRAIN
from fgcore.gui.widgets.table_export import write_table
from fgcore.gui.widgets.table_utils import set_cell, set_tree_cell
from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitColumn, UnitSpin, unit_label
from fgcore.units import fmt
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.emitters import (
    CrossReading,
    EmitterReading,
    bank_to_turn_radius_ft,
    bank_to_turn_radius_km,
    generate_circle_waypoints,
    generate_figure8_waypoints,
    generate_racetrack_waypoints,
)
from fgcore.los.chains import ChainEvent
from fgcore.mapping.geo import haversine_distance_km, initial_bearing_deg
from fgcore.mapping.models import MapMarker, MarkerKind

_TABLE_COLUMNS = (
    "#", "Type", "Name", "Lat", "Lon", "Altitude (ft)", "Heading (deg)", "Speed (kt)", "Range (km)", "AOA (deg)",
    "Roll (deg)", "Pitch (deg)", "Turn Radius (km)",
    # Per-emitter telnet round-trip time (how long the last position push
    # actually took) and how long ago that was - only meaningful for an
    # airborne emitter that has had a position pushed at least once; "--"
    # for a static/marine/ship row, which never goes through telnet at all.
    "Update RTT (ms)", "Data Age (ms)",
    # Shows the running pattern for an emitter right here, alongside its
    # other live data, instead of requiring a switch to the Patterns panel.
    # "--" for a static/marine/ship row or an airborne emitter with no
    # tagged pattern (manual control, or a plain hand-built route - see
    # MainWindow._on_pattern_start_requested's own comment on what
    # "tagged" means).
    "Pattern",
    # Same value as "Turn Radius (km)" above, in feet - appended rather
    # than placed next to it so every existing column's fixed numeric
    # index (used throughout this file's row-population code) stays
    # unchanged.
    "Turn Radius (ft)",
    # Session 76: probability (fgcore.los.detection) that the SUT would
    # actually be detected by this emitter's radar right now, given real
    # terrain occlusion, slant range, and the SUT's own aspect-dependent
    # RCS - "--" when either side has no detection configuration (the
    # best Pd over this platform's radar attachments, see
    # fgcore.los.attachment_detection.radar_detects and
    # combine_platform). Appended at the
    # end for the same fixed-index reason as "Turn Radius (ft)" above.
    "Detection %",
    # Real received power in dBm (fgcore.los.detection.
    # compute_detection_probability_from_rf) - only populated for an
    # emitter with a radar attachment using the opt-in real-RF path (that
    # radar's "Use real RF values" checked); "--" for every emitter still on the legacy radar_k
    # path, same convention as every other not-applicable column here.
    # See docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-
    # design.md.
    "Signal (dBm)",
    # One-way RWR passive-detection result (fgcore.los.rwr), a genuinely
    # different physical mechanism from Detection % above (which is
    # monostatic/reflection-based) - see
    # docs/superpowers/specs/2026-09-30-rwr-link-physics-design.md.
    # Binary "Yes"/"No"/"--" rather than a percentage, deliberately
    # visually distinct from Detection % so the two mechanisms aren't
    # confused for the same number. "--" means no SUT telemetry has
    # arrived yet, or the relevant side's own preset (Radar type/
    # Transmit profile) is "None" - as of session 104 both columns are
    # computed for every emitter kind, not just Airborne.
    "SUT RWR",       # does the SUT's own antenna array passively detect this emitter's radar, for every emitter kind - never gated by that emitter's own facing/sector
    "Emitter RWR",   # does this emitter detect the SUT's radar - Airborne via its own antenna array, Static/Marine/Ship via a facing/sector + range + LOS gate instead
    # One-way-signature EOIR detection (fgcore.los.eoir) - a third,
    # physically distinct detection mechanism (resolution + radiometric/
    # atmospheric, no transmission involved at all) from both Detection %
    # (monostatic radar) and SUT RWR/Emitter RWR (one-way RF). Computed
    # for every platform type: an EOIR sensor attachment shows its Pd, a
    # platform with only geometry-only sensors shows Yes/No, and "--"
    # means no sensor attachment. See
    # docs/superpowers/specs/2026-10-06-eoir-detection-design.md.
    "EOIR %",
    # Does any radar or sensor attached to the SUT detect this platform
    # right now (uses the platform type's target signature from the
    # Platform Library) - Yes/No, "--" when the SUT has no attachments.
    # The opposite direction from Detection %, which is this platform
    # detecting the SUT.
    "SUT detects",
    # C2 antenna patterns (docs/superpowers/specs/2026-12-11-antenna-patterns-
    # c2-design.md section 3.6), filled on a radar's own child row only: the
    # radar antenna's gain toward the SUT relative to its peak, and for a
    # scanning antenna how long ago its beam last painted the SUT. Appended
    # at the end for the same fixed-index reason as "Turn Radius (ft)".
    "Gain to target",
    "Painted",
    # C3a communication links (docs/superpowers/specs/2026-12-12-comm-links-
    # jamming-c3-design.md section 3.3), filled on Transmitter and Receiver
    # child rows; "--" on radar and sensor rows. Appended at the end for the
    # same fixed-index reason as "Turn Radius (ft)".
    "Eb/N0 (dB)",
    "BER",
    "Margin (dB)",
    "Link",
    # C3b jamming (spec section 4.7), filled on a platform radar's own
    # child row while a jammer is in its band; "--" otherwise. Appended at
    # the end for the same fixed-index reason as "Turn Radius (ft)".
    "J/S (dB)",
    "Burn-through (km)",
    # E3: why an attachment does or doesn't detect; a terrain block names the ridge
    "Reason",
)
# Plain-English tooltips for _TABLE_COLUMNS headers that aren't
# self-explanatory from the label alone - an acronym (AOA, RTT, RWR,
# EOIR) or a term that's easy to confuse with a DIFFERENT column that
# sounds similar (Detection % vs SUT RWR vs EOIR % are three physically
# distinct detection mechanisms, easy to read as the same thing at a
# glance). Reuses the exact explanations already written as comments
# next to each column's own definition above - those never reached the
# UI itself before this, only ever visible to someone reading the
# source. Columns left out here (Type, Name, Lat, Lon, Altitude,
# Heading, Speed, Range, Roll, Pitch, Turn Radius) are already clear
# from their own label.
_TABLE_COLUMN_TOOLTIPS = {
    "#": "This emitter's identity label (E1, E2, ...) for an airborne emitter, or just its row number otherwise.",
    "AOA (deg)": "Angle of Arrival: the direction this emitter is from the main aircraft's own nose, in degrees.",
    "Update RTT (ms)": "How long the last position push to FlightGear actually took (telnet round-trip time). "
    "\"--\" for a static/marine/ship emitter, which never goes through telnet.",
    "Data Age (ms)": "How long ago that last position update happened. \"--\" for a static/marine/ship emitter.",
    "Pattern": "The pattern this airborne emitter is currently flying (circle/racetrack/figure-8), if any. "
    "\"--\" for manual control or a plain hand-built route.",
    "Detection %": "The best probability, over this platform's own radars, that one of them detects the SUT right now "
    "(monostatic/reflection-based; accounts for terrain occlusion, range, each radar's sector and the SUT's RCS). "
    "\"--\" if this platform has no radiating radar or the SUT has no radar cross-section set.",
    "Signal (dBm)": "Real received power at the SUT, computed from this emitter's own real transmit power/antenna "
    "gain/frequency via the standard radar range equation - only shown when one of this emitter's radars has \"Use real RF "
    "values\" checked. \"--\" means this emitter is still using the older, "
    "abstract Detection % calculation instead.",
    "SUT RWR": "Does the SUT's own antenna array passively detect this emitter's radar? (One-way RF, a different "
    "mechanism from Detection % above - not the same number.) Works for every emitter kind, including static/marine/ship, "
    "and is never affected by that emitter's own Facing/Sector width - a scanning intercept doesn't depend on the emitter's "
    "instantaneous facing. \"--\" means no SUT telemetry yet, or this emitter's own Radar type preset is \"None\".",
    "Emitter RWR": "Does THIS emitter detect the SUT's radar? For an airborne emitter, same one-way antenna-array mechanism "
    "as SUT RWR, just the other direction. For a static/marine/ship emitter (whose antenna array would be aircraft-mount-"
    "shaped and doesn't apply), this is instead a terrain line-of-sight + range check gated by that emitter's own "
    "Facing/Sector width - outside the sector this reads a hard \"No\" regardless of range or line-of-sight.",
    "EOIR %": "Electro-optical/infrared detection probability - a third, physically distinct mechanism from both Detection % "
    "(radar) and SUT/Emitter RWR (passive RF): resolution and atmospheric/radiometric, no radio transmission involved at all. "
    "Computed for every platform type; a platform with only geometry-only sensors shows Yes/No instead of a "
    "percentage. \"--\" when it has no sensor attachment.",
    "SUT detects": "Does any radar or sensor attached to the SUT detect this platform right now? Uses the platform "
    "type's target signature from the Platform Library. \"--\" when the SUT has no attachments.",
    "Gain to target": "A radar's antenna gain toward the SUT, in dB relative to the beam's peak, and whether the SUT "
    "is inside the -3 dB main lobe or in a sidelobe. Blank for a legacy sector antenna, which has no pattern.",
    "Painted": "For a rotating or sector-scanning radar: how long ago its beam last swept over the SUT. Its Detection % "
    "is held from that paint; \"not painted\" means the beam hasn't reached the SUT recently (for example, the SUT is "
    "outside a sector scan). Blank for a fixed or tracking antenna.",
    "Eb/N0 (dB)": "A Receiver's energy per bit over noise density for its link, end to end through any relays.",
    "BER": "A Receiver's bit error rate for its link, from the modulation, the Eb/N0 and any coding gain.",
    "Margin (dB)": "How far a Receiver's Eb/N0 is above the Eb/N0 its target BER needs. Below the receiver's "
    "\"Marginal below\" value the link reads Marginal; below 0 it is Down.",
    "Link": "A Receiver: Up, Marginal, or Down with the reason (\"Down: jammed\" when jamming or interference "
    "takes away a margin it would otherwise have). A Transmitter: transmitting, relaying, no input (a relay whose "
    "input is down) or off; a jammer: jamming or off. An ESM receiver: how many emitters it hears (hover for the "
    "list).",
    "J/S (dB)": "A radar's jamming-to-signal ratio: the jamming power in its band over the SUT's echo. \"--\" when "
    "no jammer is in its band.",
    "Burn-through (km)": "The range from this radar at which the SUT's echo would be strong enough again for a 50% "
    "Detection % under the current jamming. A jammer on the SUT itself moves with it; any other jammer stays "
    "where it is. \"--\" when no jammer is in its band.",
}
_COL_ID, _COL_KIND, _COL_NAME = 0, 1, 2
_COL_TURN_RADIUS_FT = _TABLE_COLUMNS.index("Turn Radius (ft)")
# The tree's numeric columns written in the scenario's units (group D), by
# column index; _TABLE_COLUMNS keeps the original titles as stable keys (the
# tooltips and _COL_* indexes use them), _tree_headers() shows these.
_TREE_UNIT_COLUMNS = {
    _TABLE_COLUMNS.index("Altitude (ft)"): UnitColumn("Altitude", "altitude", "ft"),
    _TABLE_COLUMNS.index("Speed (kt)"): UnitColumn("Speed", "speed", "kt"),
    _TABLE_COLUMNS.index("Range (km)"): UnitColumn("Range", "distance", "km", 2),
    _TABLE_COLUMNS.index("Turn Radius (km)"): UnitColumn("Turn Radius", "distance", "km", 3),
    _COL_TURN_RADIUS_FT: UnitColumn("Turn Radius", "short", "ft", 0),
    _TABLE_COLUMNS.index("Burn-through (km)"): UnitColumn("Burn-through", "distance", "km", 1),
}
_CROSS_RANGE_COLUMN = UnitColumn("Range", "distance", "km", 2)


def _tree_headers() -> list[str]:
    """The results tree's titles, the numeric ones with the current units."""
    return [_TREE_UNIT_COLUMNS[i].header() if i in _TREE_UNIT_COLUMNS else title
            for i, title in enumerate(_TABLE_COLUMNS)]


def _unit_text(col: int, value: float | None) -> str:
    """A results-tree cell for one of _TREE_UNIT_COLUMNS ("--" for None)."""
    return "--" if value is None else _TREE_UNIT_COLUMNS[col].text(value)


def reason_text(reason: str, blocked_at, owner_lat: float | None, owner_lon: float | None) -> str:
    """The Reason cell: the readout's reason, and for a terrain block with a known ridge point the
    ridge's horizontal distance from the owner and its height, e.g.
    "below horizon / terrain (ridge 47.2 km, 812 m)"."""
    if reason != REASON_TERRAIN or blocked_at is None or owner_lat is None or owner_lon is None:
        return reason
    distance_km = haversine_distance_km(owner_lat, owner_lon, blocked_at[0], blocked_at[1])
    return (f"{reason} (ridge {fmt(distance_km, 'distance', 'km', places=1)}, "
            f"{fmt(blocked_at[2], 'height', 'm', places=0)})")


_COL_DETECTION = _TABLE_COLUMNS.index("Detection %")
_COL_SIGNAL = _TABLE_COLUMNS.index("Signal (dBm)")
_COL_SUT_RWR = _TABLE_COLUMNS.index("SUT RWR")
_COL_EMITTER_RWR = _TABLE_COLUMNS.index("Emitter RWR")
_COL_EOIR = _TABLE_COLUMNS.index("EOIR %")
_COL_SUT_DETECTS = _TABLE_COLUMNS.index("SUT detects")
_COL_GAIN = _TABLE_COLUMNS.index("Gain to target")
_COL_PAINTED = _TABLE_COLUMNS.index("Painted")
_COL_EBNO = _TABLE_COLUMNS.index("Eb/N0 (dB)")
_COL_BER = _TABLE_COLUMNS.index("BER")
_COL_MARGIN = _TABLE_COLUMNS.index("Margin (dB)")
_COL_LINK = _TABLE_COLUMNS.index("Link")
_LINK_COLUMNS = (_COL_EBNO, _COL_BER, _COL_MARGIN, _COL_LINK)
_COL_JS = _TABLE_COLUMNS.index("J/S (dB)")
_COL_BURN_THROUGH = _TABLE_COLUMNS.index("Burn-through (km)")
_JAM_COLUMNS = (_COL_JS, _COL_BURN_THROUGH)
_COL_REASON = _TABLE_COLUMNS.index("Reason")
_COMM_TYPES = (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)
# The SUT's top-level row (plan ruling 5) keeps this as its marker-id data;
# marker ids start at 1, so it never collides (the Object Browser uses the
# same -1 for the SUT).
_SUT_ROW_ID = -1
# Item data roles on the results tree: a platform row's marker id, an
# attachment row's attachment id.
_ROLE_MARKER_ID = Qt.ItemDataRole.UserRole
_ROLE_ATTACHMENT_ID = Qt.ItemDataRole.UserRole + 1


def _percent(value: float | None) -> str:
    """0.57 -> "57%", None -> "--"."""
    return f"{value * 100:.0f}%" if value is not None else "--"


def _yes_no(value: bool | None) -> str:
    """True -> "Yes", False -> "No", None -> "--"."""
    return "--" if value is None else ("Yes" if value else "No")


# Speed and distance in the active-routes table, and the altitude in a
# control dialog's route table, follow the scenario's units (group D).
_ROUTES_SPEED_COLUMN = UnitColumn("Speed", "speed", "kt")
_ROUTES_DISTANCE_COLUMN = UnitColumn("Distance to Next", "distance", "km", 2)
_ROUTE_ALT_COLUMN = UnitColumn("Altitude", "altitude", "ft")


def _active_routes_headers() -> list[str]:
    return ["Name", "Waypoint", _ROUTES_SPEED_COLUMN.header(), "Repeat", _ROUTES_DISTANCE_COLUMN.header()]


_ACTIVE_ROUTES_COLUMNS = _active_routes_headers()
_CROSS_READING_COLUMNS = (
    "A", "B", "Range (km)", "Bearing A->B (deg)", "Bearing B->A (deg)", "AOA from A (deg)", "AOA from B (deg)",
    # Always "--" in this plan - emitter-vs-emitter detection probability
    # is a deliberate, documented scope line (only the SUT has an RCS
    # configuration), not an oversight. Column kept so a future
    # enhancement that adds emitter RCS doesn't need a layout change.
    "Detection %",
)
_CHAIN_LOG_COLUMNS = ("Emitter", "Started", "Ended", "Duration")


def _cross_headers() -> list[str]:
    return [_CROSS_RANGE_COLUMN.header() if i == 2 else title for i, title in enumerate(_CROSS_READING_COLUMNS)]


def _unit_spin(quantity: str, stored_in: str, maximum: float, value: float, minimum: float = 0.0) -> UnitSpin:
    """A box shown in the scenario's units, holding value (in stored_in)."""
    s = UnitSpin(quantity, stored_in, minimum, maximum)
    s.set_value_stored(value)
    return s


def _distance_spin(minimum: float, maximum: float, value_km: float) -> UnitSpin:
    return _unit_spin("distance", "km", maximum, value_km, minimum)


class _PatternGeneratorDialog(QDialog):
    """Small picker for the three preset patterns - each is just a
    dimension form that calls the matching fgcore.mapping.emitters
    generate_*_waypoints function; the result is plain waypoints, same as
    anything typed into the route table by hand."""

    def __init__(self, center_lat: float, center_lon: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Generate Pattern")

        self._kind_combo = QComboBox()
        self._kind_combo.addItems(["Circle", "Racetrack", "Figure-8"])
        self._kind_combo.currentIndexChanged.connect(self._on_kind_changed)

        def spin(minimum, maximum, decimals, value):
            s = QDoubleSpinBox()
            s.setRange(minimum, maximum)
            s.setDecimals(decimals)
            s.setValue(value)
            return s

        # Shared center - defaults to the emitter's current position, but
        # editable so a pattern can be centered anywhere.
        self._center_lat_spin = spin(-90.0, 90.0, 6, center_lat)
        self._center_lon_spin = spin(-180.0, 180.0, 6, center_lon)

        self._circle_radius_spin = _distance_spin(0.1, 500.0, 5.0)

        self._racetrack_orientation_spin = spin(0.0, 359.9, 1, 0.0)
        self._racetrack_length_spin = _distance_spin(0.1, 500.0, 10.0)
        self._racetrack_width_spin = _distance_spin(0.1, 200.0, 4.0)

        self._figure8_orientation_spin = spin(0.0, 359.9, 1, 0.0)
        self._figure8_radius_spin = _distance_spin(0.1, 200.0, 3.0)

        circle_form = QFormLayout()
        circle_form.addRow(unit_label("Radius", "distance"), self._circle_radius_spin)
        circle_page = QWidget()
        circle_page.setLayout(circle_form)

        racetrack_form = QFormLayout()
        racetrack_form.addRow("Orientation (deg):", self._racetrack_orientation_spin)
        racetrack_form.addRow(unit_label("Leg length", "distance"), self._racetrack_length_spin)
        racetrack_form.addRow(unit_label("Width", "distance"), self._racetrack_width_spin)
        racetrack_page = QWidget()
        racetrack_page.setLayout(racetrack_form)

        figure8_form = QFormLayout()
        figure8_form.addRow("Orientation (deg):", self._figure8_orientation_spin)
        figure8_form.addRow(unit_label("Loop radius", "distance"), self._figure8_radius_spin)
        figure8_page = QWidget()
        figure8_page.setLayout(figure8_form)

        self._param_stack = QStackedWidget()
        self._param_stack.addWidget(circle_page)
        self._param_stack.addWidget(racetrack_page)
        self._param_stack.addWidget(figure8_page)

        center_form = QFormLayout()
        center_form.addRow("Center latitude (deg):", self._center_lat_spin)
        center_form.addRow("Center longitude (deg):", self._center_lon_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Pattern:"))
        layout.addWidget(self._kind_combo)
        layout.addLayout(center_form)
        layout.addWidget(self._param_stack)
        layout.addWidget(buttons)

    def _on_kind_changed(self, index: int) -> None:
        self._param_stack.setCurrentIndex(index)

    def generate(self) -> list[tuple[float, float]]:
        """Only meaningful after exec() returns QDialog.Accepted."""
        center_lat = self._center_lat_spin.value()
        center_lon = self._center_lon_spin.value()
        kind = self._kind_combo.currentText()
        if kind == "Circle":
            return generate_circle_waypoints(center_lat, center_lon, self._circle_radius_spin.value_stored())
        if kind == "Racetrack":
            return generate_racetrack_waypoints(
                center_lat, center_lon,
                self._racetrack_orientation_spin.value(),
                self._racetrack_length_spin.value_stored(),
                self._racetrack_width_spin.value_stored(),
            )
        return generate_figure8_waypoints(
            center_lat, center_lon,
            self._figure8_orientation_spin.value(),
            self._figure8_radius_spin.value_stored(),
        )


class WaypointAltitudeSpeedDialog(QDialog):
    """Prompts for altitude/speed at the moment a waypoint is added via the
    map's right-click "Add Route Waypoint To", rather than relying on
    whatever the control dialog's Altitude/Speed spin boxes already happen
    to hold - the same "ask right when it's needed" pattern
    MapPatternParamsDialog uses for starting a pattern. Cancel adds nothing,
    the same convention that dialog uses too.

    Altitude applies to just the new waypoint (the route table already has
    its own per-row Altitude column); speed applies to the WHOLE route
    (there's only one Speed field for an emitter's route, not one per
    waypoint - matches route_speed_spin's own existing meaning)."""

    def __init__(self, altitude_ft: float, speed_kt: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New Waypoint")
        # Shown in the scenario's units, with the unit as the suffix (kept in ft, kt).
        self.altitude_spin = _unit_spin("altitude", "ft", 60000.0, altitude_ft)
        self.speed_spin = _unit_spin("speed", "kt", 2000.0, speed_kt)

        form = QFormLayout()
        form.addRow("Altitude for this waypoint:", self.altitude_spin)
        form.addRow("Speed for the whole route:", self.speed_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def values(self) -> tuple[float, float]:
        return self.altitude_spin.value_stored(), self.speed_spin.value_stored()


class AirborneEmitterControlDialog(QDialog):
    """Manual position/heading/speed control plus a waypoint-route mode
    and a live readout - non-modal (show(), not exec()) so it can stay
    open and keep updating while the emitter moves, instead of blocking
    until closed like a typical Qt dialog."""

    manual_applied = Signal(int, float, float, float, float, float)  # marker_id, lat, lon, altitude_ft, heading_deg, speed_kt
    route_set = Signal(int, list, bool, float)  # marker_id, waypoints, repeat, speed_kt
    route_start_requested = Signal(int)
    route_stop_requested = Signal(int)
    # view_requested carries this dialog's own marker_id; stop_viewing_
    # requested has no target since it just switches FlightGear back to
    # its normal view regardless of which emitter (if any) was being viewed.
    view_requested = Signal(int)
    stop_viewing_requested = Signal()

    def __init__(self, marker_id: int, name: str, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float, parent=None):
        super().__init__(parent)
        self.marker_id = marker_id
        self.name = name
        self.setWindowTitle(f"Control Airborne Emitter - {name}")
        # Non-modal (see class docstring) - without this, closing the
        # window (vs. some explicit "done" action that doesn't exist here)
        # would leave a hidden-but-alive QDialog behind indefinitely.
        self.setAttribute(Qt.WA_DeleteOnClose)

        # -- Manual position/heading/speed --
        def spin(minimum, maximum, decimals, value):
            s = QDoubleSpinBox()
            s.setRange(minimum, maximum)
            s.setDecimals(decimals)
            s.setValue(value)
            return s

        self.lat_spin = spin(-90.0, 90.0, 6, lat)
        self.lon_spin = spin(-180.0, 180.0, 6, lon)
        self.altitude_spin = _unit_spin("altitude", "ft", 60000.0, altitude_ft)
        self.heading_spin = spin(0.0, 359.9, 1, heading_deg)
        self.speed_spin = _unit_spin("speed", "kt", 2000.0, speed_kt)
        apply_manual_btn = QPushButton("Apply Manual Position")
        apply_manual_btn.setToolTip("Speed > 0 moves it continuously along the current heading. Clears any active route.")
        apply_manual_btn.clicked.connect(self._on_apply_manual)

        manual_form = QFormLayout()
        manual_form.addRow("Latitude (deg):", self.lat_spin)
        manual_form.addRow("Longitude (deg):", self.lon_spin)
        manual_form.addRow(unit_label("Altitude", "altitude"), self.altitude_spin)
        manual_form.addRow("Heading (deg):", self.heading_spin)
        manual_form.addRow(unit_label("Speed", "speed"), self.speed_spin)
        manual_group = QGroupBox("Manual")
        manual_layout = QVBoxLayout(manual_group)
        manual_layout.addLayout(manual_form)
        manual_layout.addWidget(apply_manual_btn)

        # -- Route: custom waypoints, or a generated preset pattern ---------
        self._route_table = QTableWidget(0, 3)
        self._on_units_changed()
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self._route_table.verticalHeader().setVisible(False)
        self._route_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        add_wp_btn = QPushButton("Add Waypoint")
        add_wp_btn.setToolTip("Adds the Lat/Lon/Altitude above as a route waypoint. "
                               "You can also right-click a spot on the map and choose "
                               '"Add Route Waypoint To" -> this emitter, while this dialog is open.')
        add_wp_btn.clicked.connect(self._on_add_waypoint)
        remove_wp_btn = QPushButton("Remove Selected")
        remove_wp_btn.clicked.connect(self._on_remove_waypoint)
        clear_wp_btn = QPushButton("Clear Route")
        clear_wp_btn.clicked.connect(lambda: self._route_table.setRowCount(0))
        generate_btn = QPushButton("Generate...")
        generate_btn.clicked.connect(self._on_generate_pattern)

        route_buttons_row = QHBoxLayout()
        route_buttons_row.addWidget(add_wp_btn)
        route_buttons_row.addWidget(remove_wp_btn)
        route_buttons_row.addWidget(clear_wp_btn)
        route_buttons_row.addWidget(generate_btn)

        self.route_speed_spin = _unit_spin("speed", "kt", 2000.0, max(speed_kt, 80.0))
        self.repeat_checkbox = QCheckBox("Repeat Route")
        self.repeat_checkbox.setChecked(True)
        start_route_btn = QPushButton("Start Route")
        start_route_btn.clicked.connect(self._on_start_route)
        stop_route_btn = QPushButton("Stop Route")
        stop_route_btn.clicked.connect(lambda: self.route_stop_requested.emit(self.marker_id))

        route_controls_row = QHBoxLayout()
        route_controls_row.addWidget(unit_label("Speed", "speed"))
        route_controls_row.addWidget(self.route_speed_spin)
        route_controls_row.addWidget(self.repeat_checkbox)
        route_controls_row.addWidget(start_route_btn)
        route_controls_row.addWidget(stop_route_btn)

        route_group = QGroupBox("Route (custom waypoints or a generated pattern)")
        route_layout = QVBoxLayout(route_group)
        route_layout.addLayout(route_buttons_row)
        route_layout.addWidget(self._route_table)
        route_layout.addLayout(route_controls_row)

        # -- Live readout - kept current by MainWindow calling update_live() --
        self._live_label = QLabel("--")
        self._live_label.setWordWrap(True)
        self._live_label.setObjectName("apLiveReadout")
        live_group = QGroupBox("Live")
        live_layout = QVBoxLayout(live_group)
        live_layout.addWidget(self._live_label)

        # Chase view is experimental: it requires the "Enable emitter
        # chase view" setting (Scenario Properties > FlightGear) AND
        # FlightGear having been launched via FlightCore's own launcher
        # (see that setting's own tooltip) - a no-op otherwise, same as
        # every other airborne-emitter telnet command without its
        # prerequisite set up.
        view_btn = QPushButton("View This Emitter (3rd Person)")
        view_btn.setToolTip(
            "Experimental - requires \"Enable emitter chase view\" (Scenario Properties > FlightGear) and "
            "FlightGear launched via FlightCore's own launcher. Switches FlightGear's view to "
            "follow this emitter from the SUT's own vantage point."
        )
        view_btn.clicked.connect(lambda: self.view_requested.emit(self.marker_id))
        stop_viewing_btn = QPushButton("Stop Viewing")
        stop_viewing_btn.clicked.connect(self.stop_viewing_requested)
        view_row = QHBoxLayout()
        view_row.addWidget(view_btn)
        view_row.addWidget(stop_viewing_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(manual_group)
        layout.addWidget(route_group)
        layout.addWidget(live_group)
        layout.addLayout(view_row)

    # -- manual -----------------------------------------------------------------

    def _on_apply_manual(self) -> None:
        self.manual_applied.emit(
            self.marker_id, self.lat_spin.value(), self.lon_spin.value(),
            self.altitude_spin.value_stored(), self.heading_spin.value(), self.speed_spin.value_stored(),
        )

    # -- route --------------------------------------------------------------------

    def _on_add_waypoint(self) -> None:
        self.add_waypoint_at(self.lat_spin.value(), self.lon_spin.value(), self.altitude_spin.value_stored())

    def add_waypoint_at(self, lat: float, lon: float, altitude_ft: float | None = None) -> None:
        """Appends one row to the route table - the shared tail end of both
        the manual "Add Waypoint" button (reads the Lat/Lon/Altitude spin
        boxes above) and MainWindow's map-right-click "Add Route Waypoint
        To" path (passes an explicit lat/lon straight from where the user
        clicked, defaulting altitude to whatever's currently in this
        dialog's altitude spin box, same as Generate... already does for
        every waypoint of a generated pattern)."""
        if altitude_ft is None:
            altitude_ft = self.altitude_spin.value_stored()
        row = self._route_table.rowCount()
        self._route_table.insertRow(row)
        self._route_table.setItem(row, 0, QTableWidgetItem(f"{lat:.6f}"))
        self._route_table.setItem(row, 1, QTableWidgetItem(f"{lon:.6f}"))
        self._route_table.setItem(row, 2, _ROUTE_ALT_COLUMN.item(altitude_ft))

    def _on_units_changed(self, _units=None) -> None:
        """The scenario's units changed: route table header and altitudes re-shown."""
        self._route_table.setHorizontalHeaderLabels(["Lat", "Lon", _ROUTE_ALT_COLUMN.header()])
        for row in range(self._route_table.rowCount()):
            _ROUTE_ALT_COLUMN.rerender(self._route_table.item(row, 2))

    def _on_remove_waypoint(self) -> None:
        for index in sorted({idx.row() for idx in self._route_table.selectedIndexes()}, reverse=True):
            self._route_table.removeRow(index)

    def _on_generate_pattern(self) -> None:
        dialog = _PatternGeneratorDialog(self.lat_spin.value(), self.lon_spin.value(), self)
        if dialog.exec() != QDialog.Accepted:
            return
        waypoints = dialog.generate()
        if self._route_table.rowCount() > 0:
            confirm = QMessageBox.question(
                self, "Generate Pattern", "This replaces the current route table. Continue?"
            )
            if confirm != QMessageBox.Yes:
                return
        self._route_table.setRowCount(0)
        for lat, lon in waypoints:
            row = self._route_table.rowCount()
            self._route_table.insertRow(row)
            self._route_table.setItem(row, 0, QTableWidgetItem(f"{lat:.6f}"))
            self._route_table.setItem(row, 1, QTableWidgetItem(f"{lon:.6f}"))
            self._route_table.setItem(row, 2, _ROUTE_ALT_COLUMN.item(self.altitude_spin.value_stored()))

    def _on_start_route(self) -> None:
        waypoints = []
        for row in range(self._route_table.rowCount()):
            lat = float(self._route_table.item(row, 0).text())
            lon = float(self._route_table.item(row, 1).text())
            waypoints.append((lat, lon))
        if not waypoints:
            QMessageBox.warning(self, "Start Route", "Add at least one waypoint, or use Generate... first.")
            return
        self.route_set.emit(self.marker_id, waypoints, self.repeat_checkbox.isChecked(), self.route_speed_spin.value_stored())
        self.route_start_requested.emit(self.marker_id)

    # -- live readout -------------------------------------------------------------

    def update_live(
        self, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float,
        route_index: int | None, route_len: int, distance_to_next_km: float | None, bank_deg: float = 0.0,
        last_update_rtt_ms: float | None = None, data_age_sec: float | None = None,
    ) -> None:
        text = (f"Lat {lat:.5f}, Lon {lon:.5f}, Alt {fmt(altitude_ft, 'altitude', 'ft')}, Hdg {heading_deg:.0f} deg, "
                f"Speed {fmt(speed_kt, 'speed', 'kt')}")
        # Bank/turn radius is only shown while actually turning - a constant
        # "Bank 0" on every straight leg would just be noise.
        turn_radius_km = bank_to_turn_radius_km(bank_deg, speed_kt)
        if turn_radius_km is not None:
            text += f"\nBank {bank_deg:+.0f} deg (turn radius ~{fmt(turn_radius_km, 'distance', 'km')})"
        if route_len:
            text += f"\nWaypoint {(route_index or 0) + 1} of {route_len}"
            if distance_to_next_km is not None:
                text += f" - {fmt(distance_to_next_km, 'distance', 'km')} to next"
        # Real telnet round-trip time this emitter's last position push
        # actually took, plus how long ago that was (both None until the
        # first push - see MainWindow._register_airborne_emitter's own
        # comment).
        if last_update_rtt_ms is not None:
            text += f"\nLast update: {last_update_rtt_ms:.0f} ms round-trip"
            if data_age_sec is not None:
                text += f", {data_age_sec * 1000.0:.0f} ms ago"
        self._live_label.setText(text)


class EmittersPanel(QWidget):
    fg_home_path_changed = Signal(str)
    emitter_model_path_changed = Signal(str)
    emitter_chase_view_enabled_changed = Signal(bool)
    emitter_feed_enabled_changed = Signal(bool)
    install_script_requested = Signal()
    platform_library_requested = Signal()
    # marker_id, lat, lon, altitude_ft, heading_deg, speed_kt
    airborne_emitter_edited = Signal(int, float, float, float, float, float)
    # marker_id, waypoints, repeat, speed_kt
    airborne_route_set = Signal(int, list, bool, float)
    airborne_route_start = Signal(int)
    airborne_route_stop = Signal(int)
    # Relayed straight through from whichever control dialog's own
    # view_requested/stop_viewing_requested fired.
    airborne_emitter_view_requested = Signal(int)
    airborne_emitter_view_stop_requested = Signal()
    # Coverage Figures of Merit (see docs/superpowers/specs/
    # 2026-10-07-coverage-figures-of-merit-design.md) - this panel never
    # tracks CoverageTracker's real state itself, only which signal its
    # own toggle button should emit next; MainWindow is the only source
    # of truth, pushed back via set_coverage_readout below.
    coverage_start_requested = Signal()
    coverage_stop_requested = Signal()
    coverage_reset_requested = Signal()
    # Chains (multi-hop access) - carries the already-resolved save path
    # (this panel opens the QFileDialog itself, matching LoggingPanel's
    # own export convention) - MainWindow does the actual writing.
    chain_log_export_requested = Signal(str)
    pdw_export_requested = Signal(int, int, int, str)  # marker_id, attachment_id, session_id, save_path
    attachment_properties_requested = Signal(int)  # attachment id
    link_budget_requested = Signal(int)  # a receiver's attachment id

    def __init__(self, parent=None):
        super().__init__(parent)

        self._readings: list[EmitterReading] = []
        self._platform_items: dict[int, QTreeWidgetItem] = {}
        self._attachments_by_owner: dict = {}
        self._link_tick = None
        self._available_sessions: list[tuple[int, str]] = []
        self._airborne_state: dict[int, dict] = {}
        self._active_routes: list[dict] = []
        # marker_id -> the currently-open AirborneEmitterControlDialog for
        # it, if any - push_live_update() looks a dialog up here rather
        # than MainWindow needing to track dialog instances itself.
        self._open_control_dialogs: dict[int, AirborneEmitterControlDialog] = {}
        # The single shared EmitterIdentityRegistry MainWindow owns (see
        # fgcore/mapping/emitter_identity.py's own module docstring for why
        # this is one shared instance, not a color this panel would
        # otherwise have to compute independently from map_view.py's own
        # copy). None until MainWindow calls set_identity_registry right
        # after constructing both - every "#" cell just shows a plain row
        # number until then.
        self._identity_registry: EmitterIdentityRegistry | None = None
        # Purely local UI state: which signal the toggle button should
        # emit next. MainWindow's set_coverage_readout call below is the
        # only thing that ever changes this - this panel does not own or
        # guess CoverageTracker's real running state.
        self._coverage_is_running = False

        # -- FlightGear setup (needed once, for the airborne emitter
        # script) --------------------------------------------------------

        self._fg_home_edit = QLineEdit()
        self._fg_home_edit.setPlaceholderText(r"C:\Users\<you>\AppData\Roaming\flightgear.org")
        self._fg_home_edit.editingFinished.connect(
            lambda: self.fg_home_path_changed.emit(self._fg_home_edit.text().strip())
        )
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._on_browse_fg_home)
        # Model path: a path FlightGear can resolve to a model .xml,
        # relative to FG_ROOT (e.g. an aircraft's own
        # "Aircraft/jaguar/Models/jaguar.xml", or a stock model like the
        # default below). Applies to every emitter slot uniformly - see
        # flightcore_emitters.nas's own FLIGHTCORE_EMITTER_MODEL_PATH
        # comment for why a per-emitter choice would need a much larger
        # redesign. Written into the installed script by "Install Emitter
        # Control Script" below, not live-settable - needs a re-install +
        # FlightGear restart to take effect, same as $FG_HOME itself.
        self._model_path_edit = QLineEdit()
        self._model_path_edit.setPlaceholderText("Models/Aircraft/F-15-lowpoly.xml")
        self._model_path_edit.editingFinished.connect(
            lambda: self.emitter_model_path_changed.emit(self._model_path_edit.text().strip())
        )

        install_btn = QPushButton("Install Emitter Control Script")
        install_btn.setToolTip(
            "One-time step: copies fgcore/protocol/flightcore_emitters.nas (with the model path "
            r"below baked in) into <FlightGear home>\Nasal\ so airborne emitters can be "
            "live-controlled and Static/Marine/Ship emitters show their Platform Library models. "
            "Restart FlightGear afterward if it's already installed."
        )
        install_btn.clicked.connect(self.install_script_requested)

        # Platform Library: per-kind 3D model + default radar/EOIR preset
        # (fgcore/gui/widgets/platform_library_form.py). MainWindow opens
        # it - it owns the PlatformProfileStore. Model changes only reach
        # FlightGear through "Install Emitter Control Script" above.
        self._platform_library_button = QPushButton("Platform Library...")
        self._platform_library_button.setToolTip(
            "Per emitter kind: the 3D model FlightGear shows (Static/Marine/Ship) and the radar/EOIR "
            "preset a newly placed emitter starts with. Re-install the emitter control script and "
            "restart FlightGear after changing a model."
        )
        self._platform_library_button.clicked.connect(self.platform_library_requested)

        # Chase view is off by default: unlike the Nasal script above, this
        # mechanism (a custom FlightGear view loaded via --config=) is
        # experimental. Only takes effect when FlightGear is launched via
        # FlightCore's own launcher (adds the --config= flag
        # there) - an externally-started FlightGear won't pick this up.
        self._chase_view_checkbox = QCheckBox(
            "Enable emitter chase view (experimental - only if FlightGear is launched via FlightCore)"
        )
        self._chase_view_checkbox.setObjectName("experimentalCheckbox")
        self._chase_view_checkbox.toggled.connect(self.emitter_chase_view_enabled_changed)

        # Even a perfectly batched telnet round trip still costs
        # FlightGear's own real per-command service delay (~0.3-0.4s) -
        # getting meaningfully below that needs a fire-and-forget UDP
        # channel instead of a request/response one (see
        # fgcore/protocol/flightcore_emitter_feed.xml's own header comment
        # for the full story). Off by default, same as chase view above,
        # and needs the same one-time install + FlightGear restart (this
        # checkbox's own setting only takes effect on the NEXT connect, and
        # the --generic= flag it adds only takes effect on the NEXT
        # FlightGear launch).
        self._emitter_feed_checkbox = QCheckBox(
            "Enable fast emitter position feed (UDP, experimental - lower latency than telnet)"
        )
        self._emitter_feed_checkbox.setObjectName("experimentalCheckbox")
        self._emitter_feed_checkbox.toggled.connect(self.emitter_feed_enabled_changed)

        # A visual break before the two experimental checkboxes above -
        # they used to sit directly under "Install Emitter Control
        # Script" with nothing (not even a blank line) marking them as
        # optional/separate from that required one-time step, an easy
        # mis-click while doing the actual setup. theme.qss's own
        # #experimentalCheckbox rule (italic, muted) reinforces the same
        # "this one's different" signal on the checkboxes themselves.
        experimental_separator = QFrame()
        experimental_separator.setFrameShape(QFrame.HLine)
        experimental_label = QLabel("Experimental (optional):")
        experimental_label.setObjectName("hoverReadout")

        fg_home_row = QHBoxLayout()
        fg_home_row.addWidget(QLabel("FlightGear home ($FG_HOME):"))
        fg_home_row.addWidget(self._fg_home_edit, stretch=1)
        fg_home_row.addWidget(browse_btn)

        model_path_row = QHBoxLayout()
        model_path_row.addWidget(QLabel("Emitter model (relative to FG_ROOT):"))
        model_path_row.addWidget(self._model_path_edit, stretch=1)

        self._setup_body = QWidget()
        setup_layout = QVBoxLayout(self._setup_body)
        setup_layout.addLayout(fg_home_row)
        setup_layout.addLayout(model_path_row)
        setup_layout.addWidget(install_btn)
        setup_layout.addWidget(self._platform_library_button)
        setup_layout.addWidget(experimental_separator)
        setup_layout.addWidget(experimental_label)
        setup_layout.addWidget(self._chase_view_checkbox)
        setup_layout.addWidget(self._emitter_feed_checkbox)

        # -- live table -----------------------------------------------------

        self._hint = QLabel(
            'Right-click the map and choose "Add Emitter" to add one - it starts '
            "stationary (Speed 0 kt below) until you give it a route. "
            "For a pre-made moving pattern instead, use the Patterns panel (View menu) or the "
            'map\'s right-click "Fly Pattern Here". '
            "Range/AOA update live once connected and receiving telemetry. "
            "Double-click an Airborne Emitter row to control it - with its control "
            'dialog open, right-click anywhere on the map and choose "Add Route '
            'Waypoint To" to build its route by clicking instead of typing lat/lon.'
        )
        self._hint.setWordWrap(True)
        self._hint.setObjectName("hoverReadout")

        # One top-level row per emitter (its combined values) with one
        # child row per attached radar/sensor (that attachment's own
        # values). Rows are reused across refreshes (_sync_platform_items),
        # so an expanded platform stays expanded.
        self._tree = QTreeWidget()
        self._tree.setColumnCount(len(_TABLE_COLUMNS))
        self._tree.setHeaderLabels(_tree_headers())
        for col, label in enumerate(_TABLE_COLUMNS):
            tooltip = _TABLE_COLUMN_TOOLTIPS.get(label)
            if tooltip:
                self._tree.headerItem().setToolTip(col, tooltip)
        self._tree.setEditTriggers(QTreeWidget.NoEditTriggers)
        self._tree.setSelectionMode(QTreeWidget.NoSelection)
        self._tree.setRootIsDecorated(True)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_tree_context_menu)
        header = self._tree.header()
        header.setSectionResizeMode(_COL_ID, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(_COL_KIND, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(_COL_NAME, QHeaderView.Stretch)
        for col in range(3, len(_TABLE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        # Lists every airborne emitter currently flying a route at a glance,
        # without opening each one's control dialog individually.
        # Double-click a row to open/raise that emitter's dialog, same as
        # the main table.
        active_routes_hint = QLabel("Every airborne emitter currently flying a route (custom waypoints or a generated pattern). Double-click to control.")
        active_routes_hint.setWordWrap(True)
        active_routes_hint.setObjectName("hoverReadout")
        self._active_routes_table = QTableWidget(0, len(_ACTIVE_ROUTES_COLUMNS))
        self._active_routes_table.setHorizontalHeaderLabels(_ACTIVE_ROUTES_COLUMNS)
        UNITS_NOTIFIER.changed.connect(self._on_routes_units_changed)
        self._active_routes_table.verticalHeader().setVisible(False)
        self._active_routes_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._active_routes_table.setSelectionMode(QTableWidget.NoSelection)
        self._active_routes_table.cellDoubleClicked.connect(self._on_active_route_row_double_clicked)
        active_header = self._active_routes_table.horizontalHeader()
        active_header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, len(_ACTIVE_ROUTES_COLUMNS)):
            active_header.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        active_routes_group = QGroupBox("Active Routes")
        active_routes_layout = QVBoxLayout(active_routes_group)
        active_routes_layout.addWidget(active_routes_hint)
        active_routes_layout.addWidget(self._active_routes_table)

        # -- emitter-to-emitter cross-reference - range/bearing/
        # AOA between any PAIR of emitters, not just aircraft-to-emitter
        # (which the main table above already covers). "AOA from"
        # columns are blank for a static/marine/ship emitter on that side
        # of the pair - they have no heading to measure the angle against
        # (see CrossReading's docstring in fgcore/mapping/emitters.py).
        cross_hint = QLabel(
            "Range/bearing/AOA between every pair of emitters (not involving the main aircraft - "
            "see the table above for that). AOA is blank on a side with no heading (static/marine/ship)."
        )
        cross_hint.setWordWrap(True)
        cross_hint.setObjectName("hoverReadout")
        self._cross_table = QTableWidget(0, len(_CROSS_READING_COLUMNS))
        self._cross_table.setHorizontalHeaderLabels(_cross_headers())
        self._cross_table.verticalHeader().setVisible(False)
        self._cross_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._cross_table.setSelectionMode(QTableWidget.NoSelection)
        cross_header = self._cross_table.horizontalHeader()
        cross_header.setSectionResizeMode(0, QHeaderView.Stretch)
        cross_header.setSectionResizeMode(1, QHeaderView.Stretch)
        for col in range(2, len(_CROSS_READING_COLUMNS)):
            cross_header.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        cross_group = QGroupBox("Emitter Cross-Reference")
        cross_layout = QVBoxLayout(cross_group)
        cross_layout.addWidget(cross_hint)
        cross_layout.addWidget(self._cross_table)

        # -- Coverage Figures of Merit - see docs/superpowers/specs/
        # 2026-10-07-coverage-figures-of-merit-design.md. A live,
        # manually start/stop/reset-controlled stat: fraction of flown
        # time the SUT was detected by ANY emitter via ANY of radar/RWR/
        # EOIR. Sits directly above the main table, same as the hint
        # label above it.
        self._coverage_toggle_btn = QPushButton("Start")
        self._coverage_toggle_btn.clicked.connect(self._on_coverage_toggle_clicked)
        self._coverage_reset_btn = QPushButton("Reset")
        self._coverage_reset_btn.clicked.connect(self.coverage_reset_requested)
        self._coverage_readout_label = QLabel("Covered: -- (not started)")
        coverage_row = QHBoxLayout()
        coverage_row.addWidget(self._coverage_toggle_btn)
        coverage_row.addWidget(self._coverage_reset_btn)
        coverage_row.addWidget(self._coverage_readout_label, stretch=1)
        self._export_results_btn = QPushButton("Export Results...")
        self._export_results_btn.setToolTip("Save the table as it is now (every row and column, Reason included) "
                                            "to Excel or CSV")
        self._export_results_btn.clicked.connect(self._on_export_results_clicked)
        coverage_row.addWidget(self._export_results_btn)

        # -- Chains (multi-hop access) - see docs/superpowers/specs/
        # 2026-10-08-chains-multi-hop-access-design.md. Shares Coverage
        # Figures of Merit's own Start/Stop/Reset session above - no
        # separate controls here.
        self._chain_readout_label = QLabel("-- (not started)")
        self._chain_log_table = QTableWidget(0, len(_CHAIN_LOG_COLUMNS))
        self._chain_log_table.setHorizontalHeaderLabels(_CHAIN_LOG_COLUMNS)
        self._chain_log_table.verticalHeader().setVisible(False)
        self._chain_log_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._chain_log_table.setSelectionMode(QTableWidget.NoSelection)
        chain_header = self._chain_log_table.horizontalHeader()
        chain_header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, len(_CHAIN_LOG_COLUMNS)):
            chain_header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self._export_chain_log_btn = QPushButton("Export Chain Log...")
        self._export_chain_log_btn.clicked.connect(self._on_export_chain_log_clicked)
        chain_log_group = QGroupBox("Chain Log (SUT Custody)")
        chain_log_layout = QVBoxLayout(chain_log_group)
        chain_log_layout.addWidget(self._chain_readout_label)
        chain_log_layout.addWidget(self._chain_log_table)
        chain_log_layout.addWidget(self._export_chain_log_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(self._hint)
        layout.addLayout(coverage_row)
        layout.addWidget(self._tree)
        layout.addWidget(active_routes_group)
        layout.addWidget(chain_log_group)
        layout.addWidget(cross_group)

    # -- FlightGear setup ---------------------------------------------------

    def set_fg_home_path(self, path: str) -> None:
        self._fg_home_edit.setText(path)

    def set_emitter_model_path(self, path: str) -> None:
        self._model_path_edit.setText(path)

    def set_emitter_chase_view_enabled(self, enabled: bool) -> None:
        self._chase_view_checkbox.setChecked(enabled)

    def set_emitter_feed_enabled(self, enabled: bool) -> None:
        self._emitter_feed_checkbox.setChecked(enabled)

    def _on_browse_fg_home(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select FlightGear home directory", self._fg_home_edit.text())
        if path:
            self._fg_home_edit.setText(path)
            self.fg_home_path_changed.emit(path)

    # -- live table -----------------------------------------------------------

    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        """Called once by MainWindow right after constructing both this
        panel and its shared EmitterIdentityRegistry - see that class's own
        module docstring for why one shared instance, not a color this
        panel would otherwise compute independently from map_view.py."""
        self._identity_registry = registry

    # -- Coverage Figures of Merit ------------------------------------------

    def _on_coverage_toggle_clicked(self) -> None:
        if self._coverage_is_running:
            self.coverage_stop_requested.emit()
        else:
            self.coverage_start_requested.emit()

    def set_coverage_readout(self, text: str, is_running: bool) -> None:
        """MainWindow calls this immediately after Start/Stop/Reset (not
        waiting for the next 1Hz tick, so the button/label feel instant)
        and once per LOS check thereafter. text is MainWindow's own
        already-formatted readout, e.g. "Covered: 38% (4m 32s / 11m 58s)"
        or "Covered: -- (not started)" - this panel does no formatting of
        its own."""
        self._coverage_is_running = is_running
        self._coverage_readout_label.setText(text)
        self._coverage_toggle_btn.setText("Stop" if is_running else "Start")

    # -- Chains (multi-hop access) -------------------------------------------

    def set_chain_readout(self, text: str) -> None:
        """MainWindow calls this immediately after Start/Stop/Reset and
        once per LOS check thereafter, mirroring set_coverage_readout's
        own timing - text is MainWindow's own already-formatted string,
        e.g. "Covered by: E1, E3", "GAP - no coverage", or
        "-- (not started)"."""
        self._chain_readout_label.setText(text)

    def set_available_sessions(self, sessions: list[tuple[int, str]]) -> None:
        """MainWindow calls this the same places it already refreshes
        ReplayPanel/LoggingPanel's own session combos (_refresh_sessions)
        - one query serves all three, same as the existing two already
        share it."""
        self._available_sessions = sessions

    def set_chain_log(self, events: list[ChainEvent], now: float) -> None:
        """events is MainWindow's ChainTracker.all_events (closed history
        + whatever's still open, time-ordered). Rebuilt every call since
        the row count itself changes tick to tick and this table is far
        smaller than the main one, unlike refresh()'s own in-place cell
        updates. Most recent first. A still-open interval's Duration is
        computed live as now - started_at (not frozen at the moment the
        row was first drawn) - this table already repaints every tick
        alongside the readout, same as the Coverage Figures of Merit
        readout's own elapsed time."""
        self._chain_log_table.setRowCount(len(events))
        for row, event in enumerate(reversed(events)):
            started_text = time.strftime("%H:%M:%S", time.localtime(event.started_at))
            ended_text = "" if event.ended_at is None else time.strftime("%H:%M:%S", time.localtime(event.ended_at))
            duration_sec = (now if event.ended_at is None else event.ended_at) - event.started_at
            minutes, seconds = divmod(int(duration_sec), 60)
            duration_text = f"{minutes}m {seconds:02d}s"
            set_cell(self._chain_log_table, row, 0, event.label)
            set_cell(self._chain_log_table, row, 1, started_text)
            set_cell(self._chain_log_table, row, 2, ended_text)
            set_cell(self._chain_log_table, row, 3, duration_text)

    def _on_export_results_clicked(self) -> None:
        """Asks for a file and writes the results tree as shown: every top-level row and its attachment
        rows (names indented by four spaces), every column's text."""
        out_path, _ = QFileDialog.getSaveFileName(self, "Export Results", "", "Excel files (*.xlsx);;CSV files (*.csv)")
        if not out_path:
            return
        if not out_path.lower().endswith((".xlsx", ".csv")):
            out_path += ".xlsx"
        headers = [self._tree.headerItem().text(c) for c in range(self._tree.columnCount())]
        rows = []
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            rows.append([item.text(c) for c in range(len(headers))])
            for k in range(item.childCount()):
                child = item.child(k)
                cells = [child.text(c) for c in range(len(headers))]
                cells[_COL_NAME] = "    " + cells[_COL_NAME]
                rows.append(cells)
        try:
            write_table(out_path, headers, rows)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Exported {len(rows)} rows to:\n{out_path}")

    def _on_export_chain_log_clicked(self) -> None:
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Export Chain Log", "", "Excel files (*.xlsx);;CSV files (*.csv)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith((".xlsx", ".csv")):
            out_path += ".xlsx"
        self.chain_log_export_requested.emit(out_path)

    def refresh(
        self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None,
        detection_by_marker_id: dict[int, float | None] | None = None,
        sut_rwr_by_marker_id: dict[int, bool] | None = None,
        emitter_rwr_by_marker_id: dict[int, bool] | None = None,
        eoir_by_marker_id: dict[int, float | None] | None = None,
        signal_dbm_by_marker_id: dict[int, float | None] | None = None,
        *, sut_detects_by_marker_id: dict[int, bool] | None = None,
        sensor_seen_by_marker_id: dict[int, bool] | None = None,
        attachments_by_owner: dict | None = None,
        attachment_readouts: dict | None = None,
        link_tick=None,
    ) -> None:
        """Each emitter is one top-level row holding its combined values
        (plan ruling 5: the best radar's Pd, any radar heard by the SUT,
        and so on) with one child row per attached radar or sensor holding
        that attachment's own values. link_tick is the latest
        fgcore.comms.links.LinkTick (None before the first tick); it fills
        the Transmitter and Receiver child rows and the SUT row.

        airborne_state maps marker id -> {"altitude_ft", "heading_deg",
        "speed_kt"} (see MainWindow._airborne_emitter_state) - the only
        source for those three fields, since MapMarker only ever persists
        lat/lon. Static/Marine/Ship rows (and any airborne row not yet
        registered there) show "--" for them instead. Kept as
        self._airborne_state too, so _on_item_double_clicked can open the
        control dialog pre-filled with the real last-known values instead
        of placeholder defaults.

        detection_by_marker_id maps marker id -> the probability (0-1) that
        the SUT would be detected by that emitter's radar right now, or
        None if either side has no detection configuration (see
        MainWindow._sut_detection_by_marker_id, filled per tick from
        fgcore.los.attachment_detection.combine_platform). A marker missing
        from the dict entirely (detection never computed for it) renders
        the same as None - "--".

        sut_rwr_by_marker_id/emitter_rwr_by_marker_id map marker id ->
        whether that direction's one-way RWR link is currently detected;
        as of session 104 both are computed for every emitter kind, not
        just Airborne - sut_rwr_by_marker_id via the SUT's own antenna-
        array check (fgcore.los.rwr.check_rwr_detection), never affected
        by that emitter's own facing/sector, and emitter_rwr_by_marker_id
        via the same antenna-array check for Airborne or, for Static/
        Marine/Ship, a facing/sector + range + line-of-sight gate
        instead (see MainWindow._update_los_readings). A marker missing
        from either dict - e.g. no SUT telemetry yet, or the relevant
        side's own preset is "None" - renders "--" the same as
        detection_by_marker_id's missing-key case.

        eoir_by_marker_id maps marker id -> the EOIR detection probability
        (0-1) from fgcore.los.eoir.check_eoir_detection, or None/missing for
        "--" - same missing-key convention as detection_by_marker_id.

        signal_dbm_by_marker_id maps marker id -> the real received power
        in dBm (fgcore.los.detection.compute_detection_probability_from_rf),
        only present for an emitter on the opt-in real-RF path - a marker
        missing from the dict (every emitter still on the legacy radar_k
        path, or with no detection configuration at all) renders "--",
        same missing-key convention as detection_by_marker_id.

        sut_detects_by_marker_id maps marker id -> whether any radar or
        sensor attached to the SUT detects that platform (the "SUT detects"
        column). sensor_seen_by_marker_id maps marker id -> whether any of
        its geometry-only sensors sees the SUT; it fills the EOIR % cell as
        Yes/No when the platform has no EOIR sensor Pd. attachments_by_owner
        maps marker id -> that platform's Attachment list (in display
        order), and attachment_readouts maps attachment id -> its
        AttachmentReadout; together they fill the child rows. Missing keys
        render "--" (or an empty child cell), as everywhere else.

        Called from MainWindow._refresh_emitters_panel, i.e. once per telemetry packet
        (10Hz default). Rebuilding every QTreeWidgetItem for every cell on
        every call would scale badly with emitter count, so each cell is
        updated in place via set_tree_cell (a no-op when the text/color
        hasn't actually changed), and the rows are only rebuilt when the
        list of emitters or attachments itself changed rather than
        unconditionally on every call."""
        airborne_state = airborne_state or {}
        detection_by_marker_id = detection_by_marker_id or {}
        sut_rwr_by_marker_id = sut_rwr_by_marker_id or {}
        emitter_rwr_by_marker_id = emitter_rwr_by_marker_id or {}
        eoir_by_marker_id = eoir_by_marker_id or {}
        signal_dbm_by_marker_id = signal_dbm_by_marker_id or {}
        sut_detects_by_marker_id = sut_detects_by_marker_id or {}
        sensor_seen_by_marker_id = sensor_seen_by_marker_id or {}
        attachments_by_owner = attachments_by_owner or {}
        attachment_readouts = attachment_readouts or {}
        self._airborne_state = airborne_state
        self._readings = readings
        self._attachments_by_owner = attachments_by_owner
        self._link_tick = link_tick
        # The SUT's own row (plan ruling 5): only while it has a transmitter
        # or receiver, whose child rows it holds.
        sut_comm = [a for a in attachments_by_owner.get(None, []) if a.type in _COMM_TYPES]
        items = self._sync_platform_items(readings, with_sut=bool(sut_comm))
        if sut_comm:
            sut_item = self._platform_items[_SUT_ROW_ID]
            set_tree_cell(sut_item, _COL_KIND, "SUT")
            set_tree_cell(sut_item, _COL_NAME, "SUT")
            self._sync_attachment_items(sut_item, sut_comm)
            for child_index, attachment in enumerate(sut_comm):
                self._fill_attachment_item(sut_item.child(child_index), attachment, None, link_tick)

        for index, (item, reading) in enumerate(zip(items, readings)):
            marker = reading.marker
            state = airborne_state.get(marker.id) if marker.id is not None else None
            identity = (
                self._identity_registry.get(marker.id)
                if self._identity_registry is not None and marker.id is not None
                else None
            )
            # "#" column: the persistent per-kind identity badge
            # ("A1"/"S1"/"M1"/"SH1"/...) for an emitter with one assigned,
            # a plain 1-based row number for anything without one.
            set_tree_cell(item, 0, identity.label if identity else str(index + 1), identity.color_rgb if identity else None)
            set_tree_cell(item, 1, marker.kind.display_name)
            set_tree_cell(item, 2, marker.name)
            set_tree_cell(item, 3, f"{marker.lat:.5f}")
            set_tree_cell(item, 4, f"{marker.lon:.5f}")
            set_tree_cell(item, 5, _unit_text(5, state["altitude_ft"] if state else None))
            set_tree_cell(item, 6, f"{state['heading_deg']:.0f}" if state else "--")
            set_tree_cell(item, 7, _unit_text(7, state["speed_kt"] if state else None))
            set_tree_cell(item, 8, _unit_text(8, reading.range_km))
            set_tree_cell(item, 9, f"{reading.aoa_deg:+.1f}")
            # Roll/turn radius are first-class columns here (not only in a
            # control dialog's text blob) but are only meaningful for an
            # airborne emitter actually flying a route/pattern - bank_deg is
            # always 0 for a manually-driven or stationary one, which reads
            # identically to "not turning right now", a correct answer
            # either way. Pitch is a genuinely derived value from
            # state["pitch_deg"] (see
            # fgcore.mapping.emitters.compute_pitch_deg's own docstring) -
            # 0.0 for level flight, and a real, changing number while
            # climbing/descending toward a newly-edited altitude.
            bank_deg = state.get("bank_deg", 0.0) if state else None
            pitch_deg = state.get("pitch_deg", 0.0) if state else None
            speed_kt = state.get("speed_kt", 0.0) if state else 0.0
            turn_radius_km = bank_to_turn_radius_km(bank_deg, speed_kt) if bank_deg is not None else None
            set_tree_cell(item, 10, f"{bank_deg:+.1f}" if bank_deg is not None else "--")
            set_tree_cell(item, 11, f"{pitch_deg:+.1f}" if pitch_deg is not None else "--")
            set_tree_cell(item, 12, _unit_text(12, turn_radius_km))
            # Real telnet round-trip latency (see
            # MainWindow._on_command_timed) - "--" for a static/marine/
            # ship row (state is None - never goes through telnet at all)
            # or an airborne row that hasn't had its first position push
            # answered yet.
            rtt_ms = state.get("last_update_rtt_ms") if state else None
            last_update_wall_time = state.get("last_update_wall_time") if state else None
            data_age_ms = (time.time() - last_update_wall_time) * 1000.0 if last_update_wall_time is not None else None
            set_tree_cell(item, 13, f"{rtt_ms:.0f}" if rtt_ms is not None else "--")
            set_tree_cell(item, 14, f"{data_age_ms:.0f}" if data_age_ms is not None else "--")
            # Live "is a pattern running" readout (see this column's own
            # header comment). Running iff it's tagged AND
            # actually moving (speed_kt > 0) - a Stop Pattern click zeroes
            # speed_kt but leaves the tag in place (see _on_airborne_route_
            # stop) so the row can still say WHICH pattern it was, just
            # marked Stopped instead of Running.
            pattern_kind_label = state.get("pattern_kind_label") if state else None
            if pattern_kind_label:
                pattern_text = f"{pattern_kind_label} ({'Running' if speed_kt > 0 else 'Stopped'})"
            else:
                pattern_text = "--"
            set_tree_cell(item, 15, pattern_text)
            turn_radius_ft = bank_to_turn_radius_ft(bank_deg, speed_kt) if bank_deg is not None else None
            set_tree_cell(item, _COL_TURN_RADIUS_FT, _unit_text(_COL_TURN_RADIUS_FT, turn_radius_ft))
            marker_id = marker.id
            set_tree_cell(item, _COL_DETECTION, _percent(detection_by_marker_id.get(marker_id)))
            signal_dbm = signal_dbm_by_marker_id.get(marker_id)
            set_tree_cell(item, _COL_SIGNAL, f"{signal_dbm:.1f}" if signal_dbm is not None else "--")
            set_tree_cell(item, _COL_SUT_RWR, _yes_no(sut_rwr_by_marker_id.get(marker_id)))
            set_tree_cell(item, _COL_EMITTER_RWR, _yes_no(emitter_rwr_by_marker_id.get(marker_id)))
            # EOIR %: the best EOIR sensor's Pd; with only geometry-only
            # sensors, whether any of them sees the SUT (ruling 5).
            eoir_prob = eoir_by_marker_id.get(marker_id)
            if eoir_prob is None and marker_id in sensor_seen_by_marker_id:
                set_tree_cell(item, _COL_EOIR, _yes_no(sensor_seen_by_marker_id[marker_id]))
            else:
                set_tree_cell(item, _COL_EOIR, _percent(eoir_prob))
            set_tree_cell(item, _COL_SUT_DETECTS, _yes_no(sut_detects_by_marker_id.get(marker_id)))
            # An antenna detects nothing, so it has no results row.
            attachments = [a for a in attachments_by_owner.get(marker_id, []) if a.type is not AttachmentType.ANTENNA]
            self._sync_attachment_items(item, attachments)
            for child_index, attachment in enumerate(attachments):
                self._fill_attachment_item(
                    item.child(child_index), attachment, attachment_readouts.get(attachment.id), link_tick,
                    (state["lat"], state["lon"]) if state else (marker.lat, marker.lon),
                )

    def clear(self) -> None:
        self._readings = []
        self._tree.clear()
        self._platform_items = {}

    def _sync_platform_items(self, readings: list[EmitterReading], with_sut: bool = False) -> list[QTreeWidgetItem]:
        """Makes the tree's top-level rows match readings (one row per
        emitter, same order) and returns them in that order. An emitter
        that already had a row keeps the same QTreeWidgetItem, so its cells
        and children survive. Rows move only when the list of emitters or
        their order changed; then the expanded rows are re-expanded, since
        taking a row out of the tree forgets its expanded state. with_sut:
        put the SUT row first; it is not in the returned list."""
        wanted = ([_SUT_ROW_ID] if with_sut else []) + [reading.marker.id for reading in readings]
        current = [self._tree.topLevelItem(i).data(0, _ROLE_MARKER_ID) for i in range(self._tree.topLevelItemCount())]
        if wanted != current:
            expanded = {marker_id for marker_id, item in self._platform_items.items() if item.isExpanded()}
            while self._tree.topLevelItemCount():
                self._tree.takeTopLevelItem(0)
            items = {}
            for marker_id in wanted:
                item = self._platform_items.get(marker_id) or QTreeWidgetItem()
                item.setData(0, _ROLE_MARKER_ID, marker_id)
                items[marker_id] = item
                self._tree.addTopLevelItem(item)
                item.setExpanded(marker_id in expanded)
            self._platform_items = items
        return [self._platform_items[marker_id] for marker_id in wanted if marker_id != _SUT_ROW_ID]

    @staticmethod
    def _sync_attachment_items(item: QTreeWidgetItem, attachments: list[Attachment]) -> None:
        """Makes item's children one row per attachment, in list order,
        rebuilding them only when the attachment ids or their order
        changed."""
        wanted = [attachment.id for attachment in attachments]
        current = [item.child(i).data(0, _ROLE_ATTACHMENT_ID) for i in range(item.childCount())]
        if wanted == current:
            return
        item.takeChildren()
        for attachment in attachments:
            child = QTreeWidgetItem()
            child.setData(0, _ROLE_ATTACHMENT_ID, attachment.id)
            item.addChild(child)

    @staticmethod
    def _fill_attachment_item(child: QTreeWidgetItem, attachment: Attachment, readout, link_tick=None,
                              owner_pos=(None, None)) -> None:
        """One attachment's own values. A radar fills Detection %, Signal
        and SUT RWR (whether the SUT hears it). A radar also fills Gain to target
        (relative to peak, main lobe or sidelobe; blank for a sector antenna)
        and Painted (a scanning antenna's paint age, or "not painted"). A sensor fills EOIR %: its
        Pd for an EOIR sensor, Yes/No for a geometry-only one. Cells that
        don't apply to the type stay empty. "--" = not computed yet (no
        SUT telemetry). Every cell's tooltip is the readout's reason, such
        as "out of sector". The four link columns read "--" here; a Transmitter or
        Receiver row is filled by _fill_comm_item from link_tick instead.
        A radar also fills J/S (dB) and Burn-through (km) while a jammer is
        in its band; "--" on every other row and when none is. The Reason cell
        is reason_text for the owner's position owner_pos (lat, lon)."""
        set_tree_cell(child, _COL_KIND, attachment.type.display_name)
        set_tree_cell(child, _COL_NAME, attachment.name if attachment.enabled else f"{attachment.name} (off)")
        if attachment.type in _COMM_TYPES:
            EmittersPanel._fill_comm_item(child, attachment, link_tick)
            return
        for col in (*_LINK_COLUMNS, *_JAM_COLUMNS):
            set_tree_cell(child, col, "--")
        if attachment.type is AttachmentType.RADAR:
            js = readout.js_db if readout else None
            burn = readout.burn_through_km if readout else None
            if js is not None:
                set_tree_cell(child, _COL_JS, f"{js:.1f}")
            if burn is not None:
                set_tree_cell(child, _COL_BURN_THROUGH, _unit_text(_COL_BURN_THROUGH, burn))
            set_tree_cell(child, _COL_DETECTION, _percent(readout.pd if readout else None))
            signal = readout.signal_dbm if readout else None
            set_tree_cell(child, _COL_SIGNAL, f"{signal:.1f}" if signal is not None else "--")
            set_tree_cell(child, _COL_SUT_RWR, _yes_no(readout.heard_by_sut if readout else None))
            gain = readout.gain_rel_db if readout else None
            if gain is None:
                gain_text = ""
            elif not math.isfinite(gain):
                gain_text = "below floor"  # -inf: gain is zero or negative linear
            else:
                gain_text = f"{gain:.1f} dB, {'main lobe' if readout.main_lobe else 'sidelobe'}"
            set_tree_cell(child, _COL_GAIN, gain_text)
            if readout is not None and readout.reason == REASON_NOT_PAINTED:
                painted = "not painted"
            elif readout is not None and readout.painted_age_s is not None:
                painted = f"painted {readout.painted_age_s:.0f} s ago"
            else:
                painted = ""
            set_tree_cell(child, _COL_PAINTED, painted)
        elif readout is not None and readout.pd is not None:
            set_tree_cell(child, _COL_EOIR, _percent(readout.pd))
        else:
            set_tree_cell(child, _COL_EOIR, _yes_no(readout.detected if readout else None))
        reason = readout.reason if readout else ""
        set_tree_cell(child, _COL_REASON,
                      reason_text(reason, readout.blocked_at if readout else None, *owner_pos))
        if child.toolTip(_COL_NAME) != reason:
            for col in range(len(_TABLE_COLUMNS)):
                child.setToolTip(col, reason)

    @staticmethod
    def _fill_comm_item(child: QTreeWidgetItem, attachment: Attachment, link_tick) -> None:
        """A Transmitter's or Receiver's own cells (spec 3.3). A Receiver:
        Signal (dBm) is its received power - the carrier power C for a
        Complex receiver, the received isotropic power (RIP) for a Simple
        one, which the cell's tooltip says - then Eb/N0, BER, Margin and
        Link ("Up", "Marginal", "Down: <reason>"). A Transmitter: Link
        reads transmitting, relaying, no input or off; a jammer jamming or
        off. An ESM receiver: Link reads "hears N", with one tooltip line
        per emitter it hears ("Owner / Name (P_r dBm)", loudest first). Cells without a
        value read "--", every one of them before the first tick, and so do
        the columns that don't apply to a comm row (Detection %, SUT RWR,
        Emitter RWR, EOIR %, SUT detects, Gain to target, Painted)."""
        texts = {col: "--" for col in (_COL_DETECTION, _COL_SIGNAL, _COL_SUT_RWR, _COL_EMITTER_RWR, _COL_EOIR,
                                       _COL_SUT_DETECTS, _COL_GAIN, _COL_PAINTED, *_LINK_COLUMNS, *_JAM_COLUMNS)}
        signal_tip = link_tip = link_reason = ""
        if link_tick is not None and attachment.type is AttachmentType.TRANSMITTER:
            texts[_COL_LINK] = link_tick.transmitters.get(attachment.id, "--")
        elif link_tick is not None and attachment.receiver.role == ROLE_ESM:
            hits = link_tick.esm.get(attachment.id)
            if hits is not None:
                texts[_COL_LINK] = f"hears {len(hits)}"
                link_tip = "\n".join(f"{hit.label} ({hit.power_dbm:.1f} dBm)" for hit in hits)
        elif link_tick is not None:
            result = link_tick.results.get(attachment.id)
            texts[_COL_LINK] = status_text(result)
            link_reason = result.reason if result is not None else ""
            if result is not None and result.ebno_db is not None:
                texts[_COL_SIGNAL] = f"{result.received_dbm:.1f}"
                texts[_COL_EBNO] = f"{result.ebno_db:.1f}"
                texts[_COL_BER] = format_ber(result.ber)
                texts[_COL_MARGIN] = f"{result.margin_db:.1f}"
                signal_tip = ("Carrier power C at the receiver (Complex model)"
                              if result.hops[-1].carrier_dbm is not None
                              else "Received isotropic power, RIP (Simple model)")
        for col, text in texts.items():
            set_tree_cell(child, col, text)
        # The receiver's link result carries the reason for any status (Down or Marginal); else empty.
        set_tree_cell(child, _COL_REASON, link_reason)
        if child.toolTip(_COL_SIGNAL) != signal_tip:
            child.setToolTip(_COL_SIGNAL, signal_tip)
        if child.toolTip(_COL_LINK) != link_tip:
            child.setToolTip(_COL_LINK, link_tip)

    def _is_receiver(self, attachment_id: int | None) -> bool:
        """True when attachment_id is a comm Receiver on any owner (from
        the attachments the last refresh was given). An ESM receiver has
        no link budget, so it isn't one."""
        return any(a.id == attachment_id and a.type is AttachmentType.RECEIVER and a.receiver.role != ROLE_ESM
                   for attachments in self._attachments_by_owner.values() for a in attachments)

    def platform_item(self, marker_id: int) -> QTreeWidgetItem | None:
        """The top-level row for one emitter, or None when it isn't listed."""
        return self._platform_items.get(marker_id)

    def _marker_for_item(self, item: QTreeWidgetItem) -> MapMarker | None:
        """The emitter a platform row (top level) belongs to."""
        marker_id = item.data(0, _ROLE_MARKER_ID)
        return next((reading.marker for reading in self._readings if reading.marker.id == marker_id), None)

    def _rf_radars(self, marker_id: int, attachment_id: int | None = None) -> list[Attachment]:
        """The radars with real RF values on one platform (only
        attachment_id's radar when given): the ones a PDW list can be built
        from."""
        return [
            a for a in self._attachments_by_owner.get(marker_id, [])
            if a.type is AttachmentType.RADAR and a.radar.rf is not None
            and (attachment_id is None or a.id == attachment_id)
        ]

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        """A Receiver row asks for its Link Budget, any other attachment row
        for that attachment's Properties; an airborne emitter's row opens
        its live control dialog, as before."""
        if item.parent() is not None:
            attachment_id = item.data(0, _ROLE_ATTACHMENT_ID)
            if self._is_receiver(attachment_id):
                self.link_budget_requested.emit(attachment_id)
            else:
                self.attachment_properties_requested.emit(attachment_id)
            return
        marker = self._marker_for_item(item)
        if marker is not None and marker.kind is MarkerKind.EMITTER_AIRBORNE:
            self._open_control_dialog(marker)

    def _on_tree_context_menu(self, pos) -> None:
        """Right-click menu. A platform row: Export PDW list... from any of
        its real-RF radars. An attachment row: Export PDW list... (a radar
        with real RF values only) and Properties.... A greyed-out export
        says why in its tooltip. An attachment row (the SUT's included):
        Properties..., and Link Budget... for a Receiver."""
        item = self._tree.itemAt(pos)
        if item is None:
            return
        platform_item = item.parent() or item
        marker = self._marker_for_item(platform_item)
        attachment_id = item.data(0, _ROLE_ATTACHMENT_ID) if item.parent() is not None else None
        if marker is None and attachment_id is None:
            return
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        export_action = None
        radars = []
        if marker is not None:
            radars = self._rf_radars(marker.id, attachment_id)
            export_action = menu.addAction("Export PDW list...")
            export_action.setEnabled(bool(radars))
            if not radars:
                export_action.setToolTip(
                    "No radar here uses real RF values - turn on \"Use real RF values\" in the radar's Properties first."
                )
        properties_action = menu.addAction("Properties...") if attachment_id is not None else None
        link_budget_action = menu.addAction("Link Budget...") if self._is_receiver(attachment_id) else None
        chosen = menu.exec(self._tree.viewport().mapToGlobal(pos))
        menu.deleteLater()
        if export_action is not None and chosen is export_action:
            self._open_pdw_export_dialog(marker, radars)
        elif properties_action is not None and chosen is properties_action:
            self.attachment_properties_requested.emit(attachment_id)
        elif link_budget_action is not None and chosen is link_budget_action:
            self.link_budget_requested.emit(attachment_id)

    def _open_pdw_export_dialog(self, marker: MapMarker, radars: list[Attachment]) -> None:
        """Asks which radar when there is more than one (spec 2.4), then the
        session and file, and emits pdw_export_requested for that radar."""
        radar = radars[0]
        if len(radars) > 1:
            # The choices are the radars' names. When two radars share a
            # name, every choice is numbered instead ("1: Radar", "2:
            # Radar"), so each label is unique; the chosen label's position
            # then picks the radar by index, never the first radar that
            # merely has the same name.
            labels = [a.name for a in radars]
            if len(set(labels)) < len(labels):
                labels = [f"{index}: {name}" for index, name in enumerate(labels, start=1)]
            label, ok = QInputDialog.getItem(self, "Export PDW list", f"Radar on {marker.name}:", labels, 0, False)
            if not ok:
                return
            radar = radars[labels.index(label)]
        dialog = ExportPdwDialog(f"{marker.name} - {radar.name}", self._available_sessions, self)
        if dialog.exec() != QDialog.Accepted:
            return
        session_id = dialog.selected_session_id()
        save_path = dialog.selected_save_path()
        if session_id is None or save_path is None:
            return
        self.pdw_export_requested.emit(marker.id, radar.id, session_id, save_path)

    def _open_control_dialog(self, marker: MapMarker) -> None:
        """Opens marker's live control dialog, or raises it if already
        open - shared by double-clicking a row in the main table above and
        double-clicking a row in the Active Routes table below, so there's
        one dialog per emitter no matter which table you got to it from."""
        existing = self._open_control_dialogs.get(marker.id)
        if existing is not None:
            existing.raise_()
            existing.activateWindow()
            return

        # Pre-fill from the real last-known state when available (not
        # persisted in MapMarker, only tracked live - see
        # MainWindow._airborne_emitter_state) - falls back to sensible
        # defaults only for an emitter that's never been registered yet.
        state = self._airborne_state.get(marker.id)
        altitude_ft = state["altitude_ft"] if state else 3000.0
        heading_deg = state["heading_deg"] if state else 0.0
        speed_kt = state["speed_kt"] if state else 0.0

        dialog = AirborneEmitterControlDialog(marker.id, marker.name, marker.lat, marker.lon, altitude_ft, heading_deg, speed_kt, self)
        dialog.manual_applied.connect(self.airborne_emitter_edited)
        dialog.route_set.connect(self.airborne_route_set)
        dialog.route_start_requested.connect(self.airborne_route_start)
        dialog.route_stop_requested.connect(self.airborne_route_stop)
        dialog.view_requested.connect(self.airborne_emitter_view_requested)
        dialog.stop_viewing_requested.connect(self.airborne_emitter_view_stop_requested)
        dialog.destroyed.connect(lambda: self._open_control_dialogs.pop(marker.id, None))
        self._open_control_dialogs[marker.id] = dialog
        dialog.show()

    def _on_active_route_row_double_clicked(self, row: int, _column: int) -> None:
        if row < 0 or row >= len(self._active_routes):
            return
        marker_id = self._active_routes[row]["marker_id"]
        self.open_control_dialog_for_marker(marker_id)

    def setup_widget(self) -> QWidget:
        """The one-time FlightGear setup controls (FG_HOME, emitter model,
        Install Emitter Control Script, Platform Library, chase view, emitter
        feed). Their signals are still this panel's own; MainWindow shows
        the widget on the Scenario Properties > FlightGear page (spec
        section 4) instead of inside this panel."""
        return self._setup_body

    def has_marker(self, marker_id: int) -> bool:
        """True when marker_id is one of the emitters this panel lists."""
        return any(reading.marker.id == marker_id for reading in self._readings)

    def open_pdw_export_dialog_for_marker(self, marker_id: int) -> bool:
        """Analysis > Export PDW for one platform. Returns False (and opens
        nothing) when this panel doesn't list it or it has no radar with
        real RF values."""
        marker = next((reading.marker for reading in self._readings if reading.marker.id == marker_id), None)
        radars = self._rf_radars(marker_id)
        if marker is None or not radars:
            return False
        self._open_pdw_export_dialog(marker, radars)
        return True

    def open_control_dialog_for_marker(self, marker_id: int) -> None:
        """Public entry point for opening/raising marker_id's live control
        dialog from outside this panel - used by PatternsPanel so
        double-clicking a row there reaches the same one-dialog-per-emitter
        behavior as double-clicking a row in either table above, without
        PatternsPanel needing its own copy of the dialog-opening logic or
        direct access to this panel's private state."""
        marker = next((reading.marker for reading in self._readings if reading.marker.id == marker_id), None)
        if marker is not None:
            self._open_control_dialog(marker)

    def _on_routes_units_changed(self, _units=None) -> None:
        """The scenario's units changed: new headers for the results tree,
        active routes and cross readings (the cells follow on the next tick)."""
        self._active_routes_table.setHorizontalHeaderLabels(_active_routes_headers())
        self._tree.setHeaderLabels(_tree_headers())
        self._cross_table.setHorizontalHeaderLabels(_cross_headers())

    def refresh_active_routes(self, active_routes: list[dict]) -> None:
        """Populates a live, at-a-glance list of every airborne emitter
        currently flying a route (custom waypoints or a generated pattern),
        without needing to open each one's control dialog individually.
        active_routes is a list of {"marker_id", "name", "route_index",
        "route_len", "speed_kt", "repeat", "distance_to_next_km"} dicts,
        rebuilt by MainWindow every airborne-emitter tick (1Hz) - empty
        when nothing's currently on an active route."""
        self._active_routes = active_routes
        # See refresh()'s own docstring for why in-place cell updates + a
        # row-count guard replace an unconditional full rebuild here too
        # (this table is rebuilt every airborne-emitter tick, 4Hz - see
        # _AIRBORNE_EMITTER_TICK_INTERVAL_MS - regardless of the 10Hz table
        # above).
        if self._active_routes_table.rowCount() != len(active_routes):
            self._active_routes_table.setRowCount(len(active_routes))
        for row, entry in enumerate(active_routes):
            identity = self._identity_registry.get(entry["marker_id"]) if self._identity_registry is not None else None
            set_cell(self._active_routes_table, row, 0, entry["name"], identity.color_rgb if identity else None)
            set_cell(self._active_routes_table, row, 1, f"{entry['route_index'] + 1} of {entry['route_len']}")
            set_cell(self._active_routes_table, row, 2, _ROUTES_SPEED_COLUMN.text(entry["speed_kt"]))
            set_cell(self._active_routes_table, row, 3, "Yes" if entry["repeat"] else "No")
            distance = entry["distance_to_next_km"]
            set_cell(self._active_routes_table, row, 4,
                     _ROUTES_DISTANCE_COLUMN.text(distance) if distance is not None else "--")

    def refresh_cross_readings(self, cross_readings: list[CrossReading]) -> None:
        """Populates the Emitter Cross-Reference table - rebuilt by
        MainWindow every airborne-emitter tick (1Hz, same cadence as
        refresh_active_routes) from fgcore.mapping.emitters.
        compute_emitter_cross_readings(). One row per unordered pair of
        emitters currently on the map.

        This table grows O(n^2) with emitter count (28 rows at 8 emitters) -
        the worst case for an unconditional per-cell rebuild, so this is
        the biggest single beneficiary of _set_cell's in-place updates
        below."""
        if self._cross_table.rowCount() != len(cross_readings):
            self._cross_table.setRowCount(len(cross_readings))
        for row, reading in enumerate(cross_readings):
            identity_a = self._identity_registry.get(reading.marker_a.id) if self._identity_registry is not None else None
            identity_b = self._identity_registry.get(reading.marker_b.id) if self._identity_registry is not None else None
            set_cell(self._cross_table, row, 0, reading.marker_a.name, identity_a.color_rgb if identity_a else None)
            set_cell(self._cross_table, row, 1, reading.marker_b.name, identity_b.color_rgb if identity_b else None)
            set_cell(self._cross_table, row, 2, _CROSS_RANGE_COLUMN.text(reading.range_km))
            set_cell(self._cross_table, row, 3, f"{reading.bearing_a_to_b_deg:.1f}")
            set_cell(self._cross_table, row, 4, f"{reading.bearing_b_to_a_deg:.1f}")
            aoa_a = reading.aoa_from_a_deg
            aoa_b = reading.aoa_from_b_deg
            set_cell(self._cross_table, row, 5, f"{aoa_a:+.1f}" if aoa_a is not None else "--")
            set_cell(self._cross_table, row, 6, f"{aoa_b:+.1f}" if aoa_b is not None else "--")
            set_cell(self._cross_table, row, len(_CROSS_READING_COLUMNS) - 1, "--")

    def airborne_emitter_names(self) -> dict[int, str]:
        """marker_id -> name for every currently-placed airborne emitter,
        regardless of whether its control dialog happens to be open - the
        provider MapView polls (see set_route_waypoint_targets_provider)
        to populate its right-click "Add Route Waypoint To" menu. Lists
        every airborne emitter regardless of dialog state, matching how
        "Add Waypoint Here" works for the main aircraft - add_route_waypoint
        below opens the dialog itself on demand, so listing an emitter here
        whose dialog isn't open yet is safe."""
        return {
            reading.marker.id: reading.marker.name
            for reading in self._readings
            if reading.marker.kind is MarkerKind.EMITTER_AIRBORNE and reading.marker.id is not None
        }

    def add_route_waypoint(self, marker_id: int, lat: float, lon: float) -> None:
        """Appends (lat, lon) to marker_id's control dialog route table,
        opening (or raising) that dialog first if it isn't already open -
        called by MainWindow when the map's "Add Route Waypoint To" menu
        picks this emitter. Reuses open_control_dialog_for_marker, the
        same path PatternsPanel already uses to open a dialog from outside
        this panel, so there's still only ever one dialog per emitter no
        matter which of the three places (this table, Active Routes,
        or now the map) opened it.

        Pops WaypointAltitudeSpeedDialog first (see its own docstring for
        why), pre-filled from the control dialog's current Altitude/Speed
        values rather than silently reusing them unasked. Cancelling that
        prompt adds nothing, same as dismissing the map's right-click menu
        itself would - the dialog is still raised either way so the user
        can see/edit the route by hand if they cancelled on purpose."""
        self.open_control_dialog_for_marker(marker_id)
        dialog = self._open_control_dialogs.get(marker_id)
        if dialog is None:
            # marker_id no longer exists (removed between the right-click
            # and the menu selection) - open_control_dialog_for_marker's
            # own marker lookup already no-op'd, nothing more to do.
            return
        prompt = WaypointAltitudeSpeedDialog(dialog.altitude_spin.value_stored(), dialog.route_speed_spin.value_stored(), self)
        if prompt.exec() == QDialog.Accepted:
            altitude_ft, speed_kt = prompt.values()
            dialog.route_speed_spin.set_value_stored(speed_kt)
            dialog.add_waypoint_at(lat, lon, altitude_ft)
        dialog.raise_()
        dialog.activateWindow()

    def close_control_dialog(self, marker_id: int) -> None:
        """Closes the live control dialog for marker_id if one's open -
        called when that emitter is removed from the map, so its dialog
        doesn't linger controlling something that no longer exists."""
        dialog = self._open_control_dialogs.get(marker_id)
        if dialog is not None:
            dialog.close()

    def push_live_update(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float,
        route_index: int | None, route_len: int, distance_to_next_km: float | None, bank_deg: float = 0.0,
        last_update_rtt_ms: float | None = None, data_age_sec: float | None = None,
    ) -> None:
        """No-ops if no control dialog is currently open for marker_id -
        called unconditionally by MainWindow every airborne-emitter tick,
        cheaper than MainWindow needing to know whether a dialog exists."""
        dialog = self._open_control_dialogs.get(marker_id)
        if dialog is not None:
            dialog.update_live(
                lat, lon, altitude_ft, heading_deg, speed_kt, route_index, route_len, distance_to_next_km, bank_deg,
                last_update_rtt_ms, data_age_sec,
            )
