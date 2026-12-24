"""Persists map markers (waypoints/destinations/ships/boats/emitters) to the
same SQLite database used for flight logging, so they survive app restarts.

A single sqlite3 connection is opened once and reused for this store's
entire lifetime (the same approach fgcore/flightlog/logger.py's background
writer uses for its own connection), rather than opening a fresh connection
per call. Opening a connection re-runs database.connect()'s full
schema-creation script and migration check, which is wasteful on a hot
path: update_position() is called once per active airborne emitter on
every autopilot tick (4 Hz), and repeating a full open+schema+migrate+
write+commit+close cycle for each call would add real, avoidable disk I/O
and SQL-reparsing cost on the GUI thread - the same thread that also has
to drain the UDP telemetry receiver's queued signals and submit telnet
commands promptly, so blocking it repeatedly risks delaying telemetry
processing or telnet command dispatch.

MarkerStore is only ever used from the GUI thread (MainWindow owns the one
instance), so sqlite3's default check_same_thread=True is left in place
deliberately: it would raise loudly if this were ever called from another
thread, instead of silently corrupting shared state.
"""

import json
from pathlib import Path

from fgcore.attachments.model import Attachment, attachment_from_dict, attachment_to_dict
from fgcore.flightlog import database
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.object_graphics import graphics_from_dict, graphics_to_dict
from fgcore.mapping.planned_route import planned_route_from_dict, planned_route_to_dict


def _graphics_json(graphics) -> str | None:
    """The graphics column value: the settings' dict as JSON text, None = today's look."""
    return json.dumps(graphics_to_dict(graphics)) if graphics is not None else None


def _planned_route_json(route) -> str | None:
    """The planned_route column value: the route's dict as JSON text, None = no plan."""
    return json.dumps(planned_route_to_dict(route)) if route is not None else None


class MarkerStore:
    def __init__(self, db_path: str | Path):
        self._db_path = db_path
        self._conn = database.connect(db_path)

    def load_all(self) -> list[MapMarker]:
        rows = database.list_markers(self._conn)
        return [
            MapMarker(
                id=row["id"],
                kind=MarkerKind(row["kind"]),
                name=row["name"],
                lat=row["lat"],
                lon=row["lon"],
                range_km=row["range_km"],
                mast_height_agl_m=row["mast_height_agl_m"],
                facing_deg=row["facing_deg"],
                description=row["description"] or "",
                viewshed=json.loads(row["viewshed"]) if row["viewshed"] else None,
                planned_route=planned_route_from_dict(json.loads(row["planned_route"])) if row["planned_route"] else None,
                altitude_msl_m=row["altitude_msl_m"],
                graphics=graphics_from_dict(json.loads(row["graphics"])) if row["graphics"] else None,
            )
            for row in rows
        ]

    def add(self, marker: MapMarker) -> MapMarker:
        marker_id = database.insert_marker(
            self._conn, marker.kind.value, marker.name, marker.lat, marker.lon,
            marker.range_km, marker.mast_height_agl_m,
            marker.facing_deg, marker.description,
            json.dumps(marker.viewshed) if marker.viewshed is not None else None,
            _planned_route_json(marker.planned_route), marker.altitude_msl_m, _graphics_json(marker.graphics),
        )
        marker.id = marker_id
        return marker

    def add_many(self, markers: list[MapMarker]) -> None:
        database.insert_markers(
            self._conn,
            [(m.kind.value, m.name, m.lat, m.lon, m.range_km, m.mast_height_agl_m) for m in markers],
        )

    def update_position(self, marker_id: int, lat: float, lon: float) -> None:
        database.update_marker(self._conn, marker_id, lat, lon)

    def update_fields(self, marker_id: int, **fields) -> None:
        """Changes the given columns of one marker, for example
        update_fields(7, name="SAM North", range_km=60.0). See
        database.update_marker_fields for the editable columns."""
        if fields.get("viewshed") is not None:  # the column holds JSON text
            fields = {**fields, "viewshed": json.dumps(fields["viewshed"])}
        if "planned_route" in fields:  # a PlannedRoute (or None), stored as JSON text
            fields = {**fields, "planned_route": _planned_route_json(fields["planned_route"])}
        if "graphics" in fields:  # ObjectGraphics (or None), stored as JSON text
            fields = {**fields, "graphics": _graphics_json(fields["graphics"])}
        database.update_marker_fields(self._conn, marker_id, fields)

    def update_positions_batch(self, updates: list[tuple[int, float, float]]) -> None:
        """Persists several markers' positions in one shared transaction -
        see database.update_markers_batch's own docstring for why this
        matters on the per-tick airborne-emitter path (one commit for the
        whole tick instead of one commit per emitter)."""
        database.update_markers_batch(self._conn, updates)

    def remove(self, marker_id: int) -> None:
        database.delete_marker(self._conn, marker_id)

    def remove_all(self) -> None:
        database.delete_all_markers(self._conn)

    # -- attachments (docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md) --

    @staticmethod
    def _attachment_from_row(row) -> Attachment:
        """Rebuilds an Attachment from one attachments-table row: the
        type/name/enabled columns plus settings_json (the "radar" or
        "sensor" object of attachment_to_dict)."""
        data = {"type": row["type"], "name": row["name"], "enabled": bool(row["enabled"]),
                row["type"]: json.loads(row["settings_json"])}
        if row["body_mask"]:
            data["body_mask"] = json.loads(row["body_mask"])
        attachment = attachment_from_dict(data)
        attachment.id = row["id"]
        attachment.owner_marker_id = row["owner_marker_id"]
        return attachment

    @staticmethod
    def _settings_json(attachment: Attachment) -> str:
        """The settings_json column value for one attachment."""
        data = attachment_to_dict(attachment)
        return json.dumps(data[attachment.type.value])

    @staticmethod
    def _body_mask_json(attachment: Attachment) -> str | None:
        """The body_mask column value: the mask's dict as JSON text, None = no mask."""
        mask = attachment_to_dict(attachment).get("body_mask")
        return json.dumps(mask) if mask is not None else None

    def load_attachments(self) -> list[Attachment]:
        """Every attachment: the SUT's first, then each platform's in list order."""
        return [self._attachment_from_row(row) for row in database.list_attachments(self._conn)]

    def attachments_for(self, owner_marker_id: int | None) -> list[Attachment]:
        """One owner's attachments in list order; None = the SUT's."""
        return [a for a in self.load_attachments() if a.owner_marker_id == owner_marker_id]

    def add_attachment(self, attachment: Attachment) -> Attachment:
        """Stores a new attachment at the end of its owner's list and sets its id."""
        position = len(self.attachments_for(attachment.owner_marker_id))
        attachment.id = database.insert_attachment(
            self._conn, attachment.owner_marker_id, position, attachment.type.value, attachment.name,
            attachment.enabled, self._settings_json(attachment), self._body_mask_json(attachment),
        )
        return attachment

    def update_attachment(self, attachment: Attachment) -> None:
        """Writes an existing attachment's name, on/off state and settings."""
        database.update_attachment(
            self._conn, attachment.id, attachment.name, attachment.enabled, self._settings_json(attachment), self._body_mask_json(attachment),
        )

    def update_attachments(self, attachments: list[Attachment]) -> None:
        """Writes several existing attachments' names, on/off states and
        settings in one database transaction: all of them or none."""
        database.update_attachments(self._conn, [
            (a.id, a.name, a.enabled, self._settings_json(a), self._body_mask_json(a)) for a in attachments
        ])

    def remove_attachment(self, attachment_id: int) -> None:
        """Deletes one attachment."""
        database.delete_attachment(self._conn, attachment_id)

    def replace_attachments(self, owner_marker_id: int | None, attachments: list[Attachment]) -> list[Attachment]:
        """Deletes the owner's attachments and stores these instead, in
        order (scenario load). Returns them with their new ids set."""
        database.delete_attachments_for_owner(self._conn, owner_marker_id)
        stored = []
        for attachment in attachments:
            attachment.owner_marker_id = owner_marker_id
            attachment.id = None
            stored.append(self.add_attachment(attachment))
        return stored

    def close(self) -> None:
        self._conn.close()
