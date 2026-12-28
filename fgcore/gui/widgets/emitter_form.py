"""EmitterForm - the Add Emitter dialog's input widgets and the emitter
Properties window's Basic page
(docs/superpowers/specs/2026-12-06-stk-style-workspace-design.md, section
4).

The radar groups (radar, mode, antenna, transmitter, receiver) are built
by RadarForm in attachment_forms.py and returned unchanged by group(), so
an emitter's radar is edited with exactly the widgets an attached radar
uses. This form adds what is specific to a platform:
- basic: name, latitude/longitude (Properties only - Add Emitter uses the
  clicked map point), heading (Properties only, Facility/Ship/Marine
  craft: which way the platform and its 3D model point), detection range
  ring, mast/antenna height. In the Properties window a Facility, Ship
  or Marine craft also gets: a coordinate format (decimal degrees,
  degrees-minutes-seconds or an MGRS grid reference - text boxes that
  drive the decimal spins), a Pick on Map button, and (Facility only)
  an altitude choice: on the terrain plus the mast, or a fixed altitude
  above sea level
- eoir: EOIR sensor preset

The Properties window shows only the Basic group; a platform's radars and
sensors are attachments, edited elsewhere. The Add Emitter dialog shows
every group at once, and its accessors (radar_preset_id, facing_deg,
sector_width_deg, radar_rf_params) return the same values as before: with
no heading field, facing_deg is the radar's Facing spin, which the dialog
also uses as the platform heading.

group(name) returns each group as a widget with its own form layout. The
host adds the group widgets to its layout, which reparents them; this
object only keeps references.

"Use real RF values" off (the default) means radar_rf_params() is None, so
detection keeps the preset's abstract reference-range model; on, the 8 RF
fields drive the dBm link budget (docs/superpowers/specs/2026-11-11-dbm-
radar-link-budget-design.md)."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QPushButton, QWidget

from fgcore.attachments.model import RF_FIELD_NAMES, RadarSettings
from fgcore.gui.widgets.attachment_forms import FALLBACK_RF_PRESET_NAME, RadarForm, form_widget, make_spin, select_data
from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitSpin, unit_label
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.mgrs import format_dms, latlon_to_mgrs, mgrs_to_latlon, parse_dms
from fgcore.mapping.models import MapMarker, MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0
# The Position page's coordinate formats: (stored value, combo text).
COORDINATE_FORMATS = (("decimal", "Decimal degrees"), ("dms", "Degrees-minutes-seconds"), ("mgrs", "MGRS grid"))
GROUP_NAMES = ("basic", "radar", "mode", "antenna", "transmitter", "receiver", "eoir")
__all__ = [
    "EmitterForm", "GROUP_NAMES", "DEFAULT_EMITTER_RANGE_KM", "DEFAULT_EMITTER_MAST_HEIGHT_M", "RF_FIELD_NAMES",
    "FALLBACK_RF_PRESET_NAME", "COORDINATE_FORMATS",
]


class EmitterForm(QObject):
    """kind: the emitter's MarkerKind. show_position: build latitude,
    longitude and (ground kinds) Heading, as the Properties window needs;
    the Add Emitter dialog leaves them out. coordinate_format: which of
    COORDINATE_FORMATS the Position page starts in (ground kinds with
    show_position only).

    Signals: pick_position_requested (the Pick on Map button: the host
    arms a map click and calls set_position with the clicked point);
    coordinate_format_changed(str) (the user chose another format, for
    the host to remember app-wide)."""

    changed = Signal()
    # The scenario's units changed: owners re-write text built from these fields.
    units_changed = Signal()
    pick_position_requested = Signal()
    coordinate_format_changed = Signal(str)

    def __init__(
        self, kind: MarkerKind, default_radar_preset_id: str | None = None,
        default_eoir_preset_id: str | None = None, show_position: bool = False, parent=None,
        coordinate_format: str = "decimal",
    ):
        super().__init__(parent)
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self._kind = kind
        # True while set_from_marker fills the fields, so that isn't
        # reported as a user change.
        self._loading = False
        airborne = kind is MarkerKind.EMITTER_AIRBORNE

        self.name_edit = QLineEdit(kind.display_name)
        self.name_edit.selectAll()
        self._name_error = make_error_label()
        if show_position:
            self.lat_spin = make_spin(-90.0, 90.0, 6, 0.0, "Latitude in decimal degrees, north positive.")
            self.lon_spin = make_spin(-180.0, 180.0, 6, 0.0, "Longitude in decimal degrees, east positive.")
            if airborne:
                # An airborne emitter's position is driven by its route or
                # pattern every tick, so it is shown but not editable (and
                # marker_fields leaves it out).
                for spin in (self.lat_spin, self.lon_spin):
                    spin.setEnabled(False)
                    spin.setToolTip("Set by this aircraft's route or pattern.")
        else:
            self.lat_spin = None
            self.lon_spin = None
        # Heading is the platform's own direction, shown only in the
        # Properties window and only for a platform that has one fixed
        # heading (an aircraft's comes from its route).
        if show_position and not airborne:
            self.heading_spin = make_spin(
                0.0, 359.9, 1, 0.0,
                "Which way the platform points (compass, 0 = north); turns its FlightGear 3D model.",
            )
        else:
            self.heading_spin = None
        self._build_position_extras(kind, show_position and not airborne, coordinate_format)
        # Range, mast height and fixed altitude follow the scenario's units
        # (UnitSpin); they still read and write km and m.
        self.range_spin = UnitSpin("distance", "km", 0.0, 2000.0)
        self.range_spin.set_value_stored(DEFAULT_EMITTER_RANGE_KM)
        self.range_spin.setToolTip("Detection range ring shown on the map and 3D view. 0 = no ring.")
        self.mast_height_spin = UnitSpin("height", "m", 0.0, 500.0, decimals=1)
        self.mast_height_spin.set_value_stored(DEFAULT_EMITTER_MAST_HEIGHT_M)
        self.mast_height_spin.setToolTip("Antenna/mast height above ground - used for real line-of-sight calculations.")
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText("Optional notes about this object")
        self.description_edit.setMinimumHeight(120)
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to passively detect the SUT "
            "by its visual/thermal signature - no transmission involved. 'None' means no EOIR sensor."
        )

        # The radar widgets: "None" is allowed (geometric LOS only), there
        # is no name/Radiating group (the platform has the name), and an
        # airborne emitter has no Facing/Sector width (it uses its own heading).
        self.radar_form = RadarForm(
            airborne=airborne, allow_none=True, show_identity=False, show_pointing=not airborne, parent=self,
        )
        self.radar_form.changed.connect(self._emit_changed)

        self._groups = self._build_groups()
        if self.format_combo is not None:
            self._show_format_rows()

        self.name_edit.textChanged.connect(self._emit_changed)
        self.description_edit.textChanged.connect(self._emit_changed)
        self.eoir_sensor_combo.currentIndexChanged.connect(self._emit_changed)
        # Each spin, keyed by its marker_fields() key. A user edit of a spin
        # (a new value while not loading, or typing in it even when the
        # value ends up the same) adds its key to _touched, which
        # set_from_marker clears; EmitterBinding.apply writes a touched key
        # even when its value equals the window's baseline, so typing 0 into
        # an unset heading (shown as 0) stores heading 0.
        self._touched: set[str] = set()
        spins = {"range_km": self.range_spin, "mast_height_agl_m": self.mast_height_spin,
                 "lat": self.lat_spin, "lon": self.lon_spin, "facing_deg": self.heading_spin,
                 "altitude_msl_m": self.altitude_msl_spin}
        for key, spin in spins.items():
            if spin is not None:
                spin.valueChanged.connect(lambda *_a, k=key: self._spin_edited(k, by_typing=False))
                spin.lineEdit().textEdited.connect(lambda *_a, k=key: self._spin_edited(k, by_typing=True))

        # Platform Profile defaults for this kind. A radar type that is not
        # a known preset (or None) selects "None".
        self._loading = True
        self.radar_form.set_settings(
            RadarSettings(default_radar_preset_id) if default_radar_preset_id in RADAR_PRESETS else None
        )
        select_data(self.eoir_sensor_combo, default_eoir_preset_id)
        self._loading = False

    def _build_groups(self) -> dict[str, QWidget]:
        groups = {}
        widget, form = form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._name_error)
        if self.format_combo is not None:
            form.addRow("Coordinates:", self.format_combo)
        if self.lat_spin is not None:
            form.addRow("Latitude:", self.lat_spin)
            form.addRow("Longitude:", self.lon_spin)
        if self.format_combo is not None:
            form.addRow("Latitude:", self.lat_text)
            form.addRow("Longitude:", self.lon_text)
            form.addRow("MGRS:", self.mgrs_text)
            form.addRow("", self._coord_error_label)
            form.addRow("", self.pick_button)
        if self.heading_spin is not None:
            form.addRow("Heading (°):", self.heading_spin)
        if self.altitude_combo is not None:
            form.addRow("Altitude:", self.altitude_combo)
            form.addRow(unit_label("Altitude above sea level", "height"), self.altitude_msl_spin)
        form.addRow(unit_label("Mast/antenna height above ground", "height"), self.mast_height_spin)
        self._basic_form = form
        groups["basic"] = widget

        # The range ring is a 2D Graphics > Range page of its own in the
        # Properties window (sub-project D), and the Add Emitter dialog's
        # "Range Ring" box.
        widget, form = form_widget()
        form.addRow(unit_label("Detection range ring", "distance"), self.range_spin)
        groups["range"] = widget

        widget, form = form_widget()
        form.addRow("Description:", self.description_edit)
        groups["description"] = widget

        for name in ("radar", "mode", "antenna", "transmitter", "receiver"):
            groups[name] = self.radar_form.group(name)

        widget, form = form_widget()
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        groups["eoir"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- position extras (coordinate format, fixed altitude, Pick on Map) ------

    def _build_position_extras(self, kind: MarkerKind, ground_site: bool, coordinate_format: str) -> None:
        """Builds the Position page's extra widgets for a Facility, Ship or
        Marine craft in the Properties window; every one stays None
        otherwise. The decimal spins stay the stored values: the DMS and
        MGRS boxes are typed views of them (_coord_text_edited moves the
        spins; _refresh_coord_text rewrites the boxes from the spins)."""
        self.format_combo = self.lat_text = self.lon_text = self.mgrs_text = self.pick_button = None
        self.altitude_combo = self.altitude_msl_spin = None
        self._coord_error: str | None = None
        self._coord_error_label = make_error_label()
        # True while typed text moves the spins, so the spins' change does not rewrite the box being typed in.
        self._text_driving = False
        if not ground_site:
            return
        self.format_combo = QComboBox()
        for value, text in COORDINATE_FORMATS:
            self.format_combo.addItem(text, value)
        select_data(self.format_combo, coordinate_format)
        self.format_combo.setToolTip("How latitude and longitude are shown and typed: the scenario's position "
                                     "setting (Scenario Properties > Basic > Units), so choosing here changes it.")
        self.lat_text = QLineEdit()
        self.lat_text.setPlaceholderText("e.g. 12°58'21.4\"N")
        self.lon_text = QLineEdit()
        self.lon_text.setPlaceholderText("e.g. 77°35'40.1\"E")
        self.mgrs_text = QLineEdit()
        self.mgrs_text.setPlaceholderText("e.g. 43P GQ 12345 67890")
        self.mgrs_text.setToolTip("Military grid reference (80°S to 84°N). Shows - outside that range.")
        self.pick_button = QPushButton("Pick on Map")
        self.pick_button.setToolTip("Click the 2D Map once to move this platform there (Apply or OK to keep it).")
        self.pick_button.clicked.connect(self.pick_position_requested)
        for box in (self.lat_text, self.lon_text, self.mgrs_text):
            box.textEdited.connect(self._coord_text_edited)
        self.format_combo.currentIndexChanged.connect(self._format_changed)
        self.lat_spin.valueChanged.connect(self._refresh_coord_text)
        self.lon_spin.valueChanged.connect(self._refresh_coord_text)
        # Ships and Marine craft float at sea level, so only a Facility gets the altitude choice.
        if kind is MarkerKind.EMITTER_STATIC:
            self.altitude_combo = QComboBox()
            self.altitude_combo.addItem("On terrain + mast height", False)
            self.altitude_combo.addItem("Fixed altitude above sea level", True)
            self.altitude_combo.setToolTip(
                "On terrain: the antenna is the mast height above the ground. Fixed: the antenna is at the "
                "altitude below (a radar on a building or a hilltop, or when no terrain is loaded)."
            )
            self.altitude_msl_spin = UnitSpin("height", "m", -500.0, 30000.0, decimals=1)
            self.altitude_msl_spin.setToolTip(
                "The antenna's altitude above sea level, used by detection, line of sight, masking and the 3D "
                "View instead of ground + mast.")
            self.altitude_msl_spin.setEnabled(False)
            self.altitude_combo.currentIndexChanged.connect(self._altitude_mode_changed)

    def _fixed_altitude(self) -> bool:
        return self.altitude_combo is not None and bool(self.altitude_combo.currentData())

    def _altitude_mode_changed(self, *_args) -> None:
        """Fixed altitude enables the altitude spin and disables the mast
        spin (it no longer places the antenna), and the other way round."""
        fixed = self._fixed_altitude()
        self.altitude_msl_spin.setEnabled(fixed)
        self.mast_height_spin.setEnabled(not fixed)
        if not self._loading:
            self._touched.add("altitude_msl_m")
        self._emit_changed()

    def _format_changed(self, *_args) -> None:
        """Another coordinate format: shows its rows, rewrites them from the
        spins (dropping any half-typed text) and tells the host."""
        self._show_format_rows()
        self.coordinate_format_changed.emit(self.format_combo.currentData())

    def _show_format_rows(self) -> None:
        """Decimal shows the spins; DMS the two text boxes; MGRS the one
        grid box. Rows are hidden with QFormLayout.setRowVisible so their
        labels go too."""
        fmt = self.format_combo.currentData()
        form = getattr(self, "_basic_form", None)
        if form is not None:
            for widget, shown in ((self.lat_spin, fmt == "decimal"), (self.lon_spin, fmt == "decimal"),
                                  (self.lat_text, fmt == "dms"), (self.lon_text, fmt == "dms"),
                                  (self.mgrs_text, fmt == "mgrs")):
                form.setRowVisible(widget, shown)
        self._refresh_coord_text()

    def _refresh_coord_text(self, *_args) -> None:
        """Rewrites the DMS and MGRS boxes from the decimal spins and
        clears any coordinate error. Skipped while typed text is moving
        the spins, so the box being typed in is left alone."""
        if self.format_combo is None or self._text_driving:
            return
        lat, lon = self.lat_spin.value(), self.lon_spin.value()
        self.lat_text.setText(format_dms(lat, True))
        self.lon_text.setText(format_dms(lon, False))
        self.mgrs_text.setText(latlon_to_mgrs(lat, lon) or "-")
        self._set_coord_error(None)

    def _parse_coord_text(self) -> tuple[float, float]:
        """The latitude and longitude typed in the current format's boxes.
        Raises ValueError with a message for the user."""
        if self.format_combo.currentData() == "mgrs":
            # The square's centre, so the stored position shows the same reference when reopened.
            return mgrs_to_latlon(self.mgrs_text.text(), centre=True)
        return parse_dms(self.lat_text.text(), True), parse_dms(self.lon_text.text(), False)

    def _coord_text_edited(self, *_args) -> None:
        """The user typed in a DMS or MGRS box: when the text reads as a
        position the spins move there (marking latitude/longitude as
        edited); otherwise the error shows under the boxes and the spins
        keep their last good value."""
        try:
            lat, lon = self._parse_coord_text()
        except ValueError as exc:
            self._set_coord_error(str(exc))
            self.changed.emit()
            return
        self._set_coord_error(None)
        self._text_driving = True
        try:
            self.lat_spin.setValue(lat)
            self.lon_spin.setValue(lon)
        finally:
            self._text_driving = False
        self._touched |= {"lat", "lon"}
        self.changed.emit()

    def _set_coord_error(self, message: str | None) -> None:
        self._coord_error = message
        # The red mark goes on the MGRS box or the latitude box; the other boxes are cleared.
        active = self.mgrs_text if self.format_combo.currentData() == "mgrs" else self.lat_text
        for box in (self.lat_text, self.lon_text, self.mgrs_text):
            if box is not active:
                set_field_error(box, self._coord_error_label, None)
        set_field_error(active, self._coord_error_label, message)

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _on_units_changed(self, units=None) -> None:
        """The scenario's units changed: the format combo follows its
        position choice (without re-reporting it) and owners re-write their
        derived text."""
        if self.format_combo is not None and units is not None and self.format_combo.currentData() != units.position:
            self.format_combo.blockSignals(True)
            select_data(self.format_combo, units.position)
            self.format_combo.blockSignals(False)
            self._show_format_rows()
        self.units_changed.emit()

    def _spin_edited(self, key: str, by_typing: bool) -> None:
        """A spin's value changed or the user typed in it: unless the form
        is loading, records the key as touched and reports a change.
        textEdited only fires for the user's own typing, so by_typing marks
        the key even if the typed value equals the old one."""
        if by_typing or not self._loading:
            self._touched.add(key)
            self.changed.emit()

    def touched(self) -> set[str]:
        """The marker_fields() keys of the spins the user edited since the
        last set_from_marker or clear_touched."""
        return set(self._touched)

    def clear_touched(self) -> None:
        """Forgets which spins the user edited (after an Apply)."""
        self._touched.clear()

    # -- values ------------------------------------------------------------------

    def name(self) -> str:
        return self.name_edit.text().strip()

    def lat(self) -> float | None:
        return self.lat_spin.value() if self.lat_spin is not None else None

    def lon(self) -> float | None:
        return self.lon_spin.value() if self.lon_spin is not None else None

    def range_km(self) -> float | None:
        value = self.range_spin.value_stored()
        return value if value > 0.0 else None

    def mast_height_agl_m(self) -> float:
        return self.mast_height_spin.value_stored()

    def radar_preset_id(self) -> str | None:
        return self.radar_form.preset_combo.currentData()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.eoir_sensor_combo.currentData()

    def facing_deg(self) -> float | None:
        """The Add Emitter dialog's facing: the radar's Facing spin
        (Facility/Ship/Marine; it also becomes the platform heading,
        ruling 16), None for an aircraft. In the Properties window the
        heading has its own field on the Basic page."""
        if self.heading_spin is not None:
            return self.heading_spin.value()
        return self.radar_form.facing_spin.value() if self.radar_form.facing_spin is not None else None

    def sector_width_deg(self) -> float | None:
        spin = self.radar_form.sector_width_spin
        return spin.value() if spin is not None else None

    def radar_rf_params(self) -> dict | None:
        return self.radar_form.rf_params()

    def set_from_marker(self, marker: MapMarker) -> None:
        """Shows an existing emitter's Basic values (Properties window):
        name, latitude/longitude, heading, range ring, mast height and
        description. The
        radar and EOIR fields are not touched; they belong to the
        platform's attachments. Forgets which spins the user edited."""
        self._touched.clear()
        self._loading = True
        try:
            self.name_edit.setText(marker.name)
            if self.lat_spin is not None:
                self.lat_spin.setValue(marker.lat)
                self.lon_spin.setValue(marker.lon)
            if self.heading_spin is not None:
                self.heading_spin.setValue(marker.facing_deg or 0.0)
            self.range_spin.set_value_stored(marker.range_km or 0.0)
            self.description_edit.setPlainText(marker.description)
            self.mast_height_spin.set_value_stored(
                marker.mast_height_agl_m if marker.mast_height_agl_m is not None else DEFAULT_EMITTER_MAST_HEIGHT_M
            )
            if self.altitude_combo is not None:
                fixed = marker.altitude_msl_m is not None
                self.altitude_msl_spin.set_value_stored(marker.altitude_msl_m if fixed else 0.0)
                self.altitude_combo.setCurrentIndex(1 if fixed else 0)
                self._altitude_mode_changed()
            self._refresh_coord_text()
        finally:
            self._loading = False

    def set_position(self, lat: float, lon: float, facing_deg: float | None,
                     mast_height_m: float | None = None, altitude_msl_m: float | None = None) -> None:
        """Shows a new latitude, longitude and heading, and the mast height
        and fixed altitude when given (a 3D Shift+drag), without touching
        any other field or reporting a user change (the same _loading guard
        set_from_marker uses). Fields the form does not have are skipped;
        the fixed altitude is shown only in fixed-altitude mode. An earlier
        user edit of these spins is overwritten on screen, so their keys
        are dropped from the touched set."""
        self._touched -= {"lat", "lon", "facing_deg", "mast_height_agl_m", "altitude_msl_m"}
        self._loading = True
        try:
            if self.lat_spin is not None:
                self.lat_spin.setValue(lat)
                self.lon_spin.setValue(lon)
            if self.heading_spin is not None:
                self.heading_spin.setValue(facing_deg or 0.0)
            if mast_height_m is not None:
                self.mast_height_spin.set_value_stored(mast_height_m)
            if altitude_msl_m is not None and self._fixed_altitude():
                self.altitude_msl_spin.set_value_stored(altitude_msl_m)
            self._refresh_coord_text()
        finally:
            self._loading = False

    def pick_position(self, lat: float, lon: float) -> None:
        """The Pick on Map click: moves the latitude/longitude spins there
        as a user edit (touched, reported as a change, so Apply keeps it)."""
        self.lat_spin.setValue(lat)
        self.lon_spin.setValue(lon)
        self._touched |= {"lat", "lon"}
        self.changed.emit()

    def marker_fields(self) -> dict:
        """The Basic page's values as MarkerStore.update_fields keyword
        arguments: name, range ring, mast height, description,
        latitude/longitude (not
        for an airborne emitter, whose position its route drives) and
        facing_deg (the heading, when the form has one). Radar and EOIR
        columns are not included, so applying Basic never overwrites them."""
        fields = {
            "name": self.name() or self._kind.display_name,
            "range_km": self.range_km(),
            "mast_height_agl_m": self.mast_height_agl_m(),
            "description": self.description_edit.toPlainText().strip(),
        }
        if self.heading_spin is not None:
            fields["facing_deg"] = self.heading_spin.value()
        if self.lat_spin is not None and self._kind is not MarkerKind.EMITTER_AIRBORNE:
            fields["lat"] = self.lat()
            fields["lon"] = self.lon()
        if self.altitude_combo is not None:
            # None = on the terrain plus the mast (the default placement).
            fields["altitude_msl_m"] = self.altitude_msl_spin.value_stored() if self._fixed_altitude() else None
        return fields

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message. The spin boxes can't hold out-of-range
        values, so only the name and DMS/MGRS text that doesn't read as a
        position can be invalid."""
        errors = {"name": "Enter a name."} if not self.name() else {}
        if self._coord_error:
            errors["coordinates"] = self._coord_error
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        if self.format_combo is not None and "coordinates" in errors:
            self._set_coord_error(errors["coordinates"])
