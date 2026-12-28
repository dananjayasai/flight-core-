"""PDW dump of a recorded Flight Log session (PDW live-stream spec 2.6):
the same pulses a live run would have made, built afterwards from the
session's logged positions.

How it works: the session's elapsed time is cut into one-second windows.
For each second the SUT's and every emitter's logged sample nearest that
moment give the geometry (the log is ~1 Hz). Every radar whose platform
has terrain line of sight to the SUT becomes a RadarSource
(fgcore.pdw.pulses.radar_source: link budget plus the antenna's scan and
pattern gain), and one PulseGenerator makes that second's pulses, which
go to a PdwDump (UXG binary, CSV or Excel). Times of arrival count from 0
at the session's first SUT sample.
"""

import bisect

from fgcore.los.attachment_detection import EndState
from fgcore.pdw.pulses import PS_PER_S, PulseGenerator, radar_source

FT_TO_M = 0.3048
# An emitter sample further than this from the second being built is not
# used (the emitter wasn't logged then: added later, or deleted).
MAX_SAMPLE_GAP_S = 2.0


def _nearest(rows: list, times: list[float], t: float):
    """The row whose time is nearest t (times sorted, same order as rows),
    and how far it is from t in seconds."""
    i = bisect.bisect_left(times, t)
    best = min((j for j in (i - 1, i) if 0 <= j < len(rows)), key=lambda j: abs(times[j] - t))
    return rows[best], abs(times[best] - t)


def _sut_state(row) -> EndState:
    """The SUT's EndState from a telemetry_samples row."""
    return EndState(row["latitude_deg"], row["longitude_deg"], (row["altitude_ft"] or 0.0) * FT_TO_M,
                    row["heading_deg"], True)


def _emitter_state(row) -> EndState:
    """An emitter's EndState from an emitter_samples row: an aircraft keeps
    its heading, pitch and bank; a ground or sea platform's logged heading
    is its facing."""
    airborne = row["kind"] == "emitter_airborne"
    heading = row["heading_deg"]
    return EndState(row["lat"], row["lon"], (row["altitude_ft"] or 0.0) * FT_TO_M,
                    heading if airborne else None, airborne,
                    facing_deg=None if airborne else heading,
                    pitch_deg=(row["pitch_deg"] or 0.0) if airborne else 0.0,
                    roll_deg=(row["bank_deg"] or 0.0) if airborne else 0.0)


def export_session_pdws(sut_rows: list, emitter_rows: list, radars: list, line_of_sight, env, dump,
                        sensitivity_dbm: float, track_for=None, progress=None) -> int:
    """Writes the session's pulses into dump and returns how many.

    sut_rows / emitter_rows: fgcore.flightlog.database fetch_session_samples /
    fetch_session_emitter_samples rows. radars: (marker_id, radar Attachment,
    antenna or None, label) for every radar to include. line_of_sight(tx,
    sut) -> bool: terrain check between two EndStates. env: the RF
    environment (rain). track_for(antenna, tx, sut, platforms) -> (az, el)
    or None: a tracking antenna's pointing (None = no tracking antennas).
    progress(done_s, total_s) -> bool: called before each second; False
    stops the export early (what was written so far stays). The export also
    stops if the dump hits a disk error (dump.error says why)."""
    if not sut_rows:
        return 0
    sut_times = [row["wall_time"] for row in sut_rows]
    by_marker: dict = {}
    for row in sorted(emitter_rows, key=lambda r: r["wall_time"]):
        by_marker.setdefault(row["marker_id"], []).append(row)
    marker_times = {marker_id: [row["wall_time"] for row in rows] for marker_id, rows in by_marker.items()}
    start = sut_times[0]
    total = int(sut_times[-1] - start) + 1
    generator = PulseGenerator(sensitivity_dbm)
    written = 0
    for second in range(total):
        if progress is not None and not progress(second, total):
            break
        t = start + second
        sut = _sut_state(_nearest(sut_rows, sut_times, t)[0])
        platforms = {}
        for marker_id, rows in by_marker.items():
            row, gap = _nearest(rows, marker_times[marker_id], t)
            if gap <= MAX_SAMPLE_GAP_S:
                platforms[marker_id] = _emitter_state(row)
        visible: dict = {}          # marker id -> line of sight this second (once per platform)
        sources = []
        for marker_id, radar, antenna, label in radars:
            tx = platforms.get(marker_id)
            if tx is None:
                continue
            if marker_id not in visible:
                visible[marker_id] = line_of_sight(tx, sut)
            if not visible[marker_id]:
                continue
            track = track_for(antenna, tx, sut, platforms) if track_for is not None else None
            sources.append(radar_source(radar, antenna, label, tx, sut, track, env))
        pulses = generator.window(sources, second * PS_PER_S, (second + 1) * PS_PER_S)
        dump.append(pulses)
        written += len(pulses)
        if dump.error:
            break
    return written
