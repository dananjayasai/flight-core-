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
  ring, mast/antenna height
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
from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QWidget

from fgcore.attachments.model import RF_FIELD_NAMES, RadarSettings
from fgcore.gui.widgets.attachment_forms import FALLBACK_RF_PRESET_NAME, RadarForm, form_widget, make_spin, select_data
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MapMarker, MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0
GROUP_NAMES = ("basic", "radar", "mode", "antenna", "transmitter", "receiver", "eoir")
__all__ = [
    "EmitterForm", "GROUP_NAMES", "DEFAULT_EMITTER_RANGE_KM", "DEFAULT_EMITTER_MAST_HEIGHT_M", "RF_FIELD_NAMES",
    "FALLBACK_RF_PRESET_NAME",
]


class EmitterForm(QObject):
    """kind: the emitter's MarkerKind. show_position: build latitude,
    longitude and (ground kinds) Heading, as the Properties window needs;
    the Add Emitter dialog leaves them out."""

    changed = Signal()

    def __init__(
        self, kind: MarkerKind, default_radar_preset_id: str | None = None,
        default_eoir_preset_id: str | None = None, show_position: bool = False, parent=None,
    ):
        super().__init__(parent)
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
        self.range_spin = make_spin(
            0.0, 2000.0, 1, DEFAULT_EMITTER_RANGE_KM, "Detection range ring shown on the map and 3D view. 0 = no ring."
        )
        self.mast_height_spin = make_spin(
            0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M,
            "Antenna/mast height above ground - used for real line-of-sight calculations.",
        )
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
                 "lat": self.lat_spin, "lon": self.lon_spin, "facing_deg": self.heading_spin}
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
        if self.lat_spin is not None:
            form.addRow("Latitude:", self.lat_spin)
            form.addRow("Longitude:", self.lon_spin)
        if self.heading_spin is not None:
            form.addRow("Heading (°):", self.heading_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        groups["basic"] = widget

        # The range ring is a 2D Graphics > Range page of its own in the
        # Properties window (sub-project D), and the Add Emitter dialog's
        # "Range Ring" box.
        widget, form = form_widget()
        form.addRow("Detection range ring (km):", self.range_spin)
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

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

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
        value = self.range_spin.value()
        return value if value > 0.0 else None

    def mast_height_agl_m(self) -> float:
        return self.mast_height_spin.value()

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
            self.range_spin.setValue(marker.range_km or 0.0)
            self.description_edit.setPlainText(marker.description)
            self.mast_height_spin.setValue(
                marker.mast_height_agl_m if marker.mast_height_agl_m is not None else DEFAULT_EMITTER_MAST_HEIGHT_M
            )
        finally:
            self._loading = False

    def set_position(self, lat: float, lon: float, facing_deg: float | None) -> None:
        """Shows a new latitude, longitude and heading without touching any
        other field or reporting a user change (the same _loading guard
        set_from_marker uses). Fields the form does not have are skipped.
        An earlier user edit of these three spins is overwritten on screen,
        so their keys are dropped from the touched set."""
        self._touched -= {"lat", "lon", "facing_deg"}
        self._loading = True
        try:
            if self.lat_spin is not None:
                self.lat_spin.setValue(lat)
                self.lon_spin.setValue(lon)
            if self.heading_spin is not None:
                self.heading_spin.setValue(facing_deg or 0.0)
        finally:
            self._loading = False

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
        return fields

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message. The spin boxes can't hold out-of-range
        values, so only the name can be invalid."""
        return {"name": "Enter a name."} if not self.name() else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
