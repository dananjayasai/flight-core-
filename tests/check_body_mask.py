"""Checks fgcore/los/body_mask.py (E3 spec 4.1-4.5): grid lookup, presets, the body frame turn with
heading/pitch/roll, CSV boxes (with wrap and errors), STK .bmsk import of the two training files,
painting, and the attachment dict round trip with validation. Prints BODY_MASK_OK."""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fgcore.attachments.model import (
    AttachmentType, attachment_from_dict, attachment_to_dict, default_attachment, validate_attachment_dict,
)
from fgcore.los import body_mask as bm


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def check_direction():
    # Level, heading north: world bearing 90 (east) is the right wing, az 90 in the body.
    az, el = bm.body_direction(0.0, 0.0, 0.0, 90.0, 0.0)
    assert close(az, 90.0) and close(el, 0.0)
    # Heading 90: the nose points east, so world east is body az 0.
    az, el = bm.body_direction(90.0, 0.0, 0.0, 90.0, 0.0)
    assert close(az % 360.0, 0.0) and close(el, 0.0)
    # Pitched up 10: straight ahead at world el 0 is 10 degrees below the body's x-y plane.
    az, el = bm.body_direction(0.0, 10.0, 0.0, 0.0, 0.0)
    assert close(az, 0.0) and close(el, -10.0)
    # Right wing down 30: world-level right (az 90, el 0) lies 30 degrees above the tilted wing line: body el +30.
    az, el = bm.body_direction(0.0, 0.0, 30.0, 90.0, 0.0)
    assert close(az, 90.0, 1e-6) and close(el, 30.0, 1e-6)


def check_presets_and_lookup():
    assert bm.presets_for_kind("aircraft") == ["none", "top", "belly", "nose", "tail"]
    assert bm.presets_for_kind("sut") == ["none", "top", "belly", "nose", "tail"]
    assert bm.presets_for_kind("ship") == ["none", "ship_mast"]
    assert bm.presets_for_kind("facility") == ["none"] and bm.presets_for_kind("marine") == ["none"]
    assert bm.preset_mask("none") is None
    top = bm.preset_mask("top")
    assert top.source == "preset:top" and top.blocked.shape == (181, 360)
    assert bm.body_blocked(top, 0.0, -30.0) and not bm.body_blocked(top, 0.0, 0.0)
    assert not bm.body_blocked(top, 123.0, -5.0) and bm.body_blocked(top, 123.0, -6.0)
    nose = bm.preset_mask("nose")
    assert bm.body_blocked(nose, 180.0, 45.0) and bm.body_blocked(nose, 205.0, 0.0) and not bm.body_blocked(nose, 215.0, 0.0)
    tail = bm.preset_mask("tail")
    assert bm.body_blocked(tail, 355.0, 0.0) and bm.body_blocked(tail, 20.0, 0.0) and not bm.body_blocked(tail, 90.0, 0.0)
    ship = bm.preset_mask("ship_mast")
    assert bm.body_blocked(ship, 180.0, 5.0) and not bm.body_blocked(ship, 180.0, 15.0)
    # Lookup rounds to the nearest 1 degree point and clamps elevation.
    assert bm.body_blocked(top, 359.6, -90.4)


def check_csv():
    mask = bm.parse_csv_mask("# az_min, az_max, el_min, el_max\n350, 10, -20, 0\n\n90,90,40,50\n", "file:x.csv")
    assert mask.source == "file:x.csv"
    assert bm.body_blocked(mask, 355.0, -10.0) and bm.body_blocked(mask, 5.0, 0.0) and not bm.body_blocked(mask, 20.0, -10.0)
    assert bm.body_blocked(mask, 90.0, 45.0) and not bm.body_blocked(mask, 91.0, 45.0)
    for bad, word in (("1,2,3\n", "4 numbers"), ("0,10,95,96\n", "elevation"), ("0,400,0,1\n", "azimuth"),
                      ("a,b,c,d\n", "number"), ("0,10,20,10\n", "el_min")):
        try:
            bm.parse_csv_mask(bad, "file:bad.csv")
        except bm.BodyMaskImportError as exc:
            assert "line 1" in str(exc) and word in str(exc), str(exc)
        else:
            raise AssertionError(f"accepted {bad!r}")


def check_bmsk():
    for name in ("BodyMask_hga.bmsk", "hga_Example.bmsk"):
        text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", name), encoding="latin-1").read()
        mask = bm.parse_bmsk(text, f"file:{name}")
        count = int(mask.blocked.sum())
        print(f"  {name}: {count} of {181 * 360} cells blocked")
        assert 0 < count < 181 * 360
    try:
        bm.parse_bmsk("stk.v.5.0\nBegin Exclusion\n LocalZ 0 0 1\n", "file:cut.bmsk")
    except bm.BodyMaskImportError as exc:
        assert "end of file" in str(exc) or "AzElPairs" in str(exc), str(exc)
    else:
        raise AssertionError("accepted a truncated .bmsk")


def check_paint_and_dict():
    mask = bm.BodyMask("custom", (1.0, 0.0, 2.0))
    bm.paint(mask, 10.0, 0.0, 5.0, True)
    assert bm.body_blocked(mask, 10.0, 0.0) and bm.body_blocked(mask, 14.0, 3.0) and not bm.body_blocked(mask, 17.0, 0.0)
    bm.paint(mask, 10.0, 0.0, 2.0, False)
    assert not bm.body_blocked(mask, 10.0, 0.0) and bm.body_blocked(mask, 14.0, 0.0)
    data = bm.body_mask_to_dict(mask)
    assert data["source"] == "custom" and data["mount_m"] == [1.0, 0.0, 2.0] and isinstance(data["bits"], str)
    back = bm.body_mask_from_dict(data)
    assert np.array_equal(back.blocked, mask.blocked) and back.mount_m == (1.0, 0.0, 2.0)
    assert bm.body_mask_dict_errors(data, "x") == []
    assert bm.body_mask_dict_errors({**data, "bits": "AAAA"}, "x")  # wrong bit count
    assert bm.body_mask_dict_errors({**data, "mount_m": [1, 2]}, "x")

    radar = default_attachment(AttachmentType.RADAR, None, None, [])
    assert radar.body_mask is None and "body_mask" not in attachment_to_dict(radar)
    radar.body_mask = bm.preset_mask("belly")
    d = attachment_to_dict(radar)
    assert validate_attachment_dict(d, "a") == []
    assert np.array_equal(attachment_from_dict(d).body_mask.blocked, radar.body_mask.blocked)
    assert validate_attachment_dict({**d, "body_mask": {"source": 3}}, "a")


def check_database():
    """The attachments table keeps the mask: add, reload, update to none, in a temporary database."""
    import tempfile
    from pathlib import Path

    from fgcore.mapping.marker_store import MarkerStore

    with tempfile.TemporaryDirectory() as folder:
        store = MarkerStore(Path(folder) / "t.sqlite3")
        att = default_attachment(AttachmentType.RADAR, None, None, [])
        att.body_mask = bm.preset_mask("nose")
        store.add_attachment(att)
        got = store.load_attachments()[-1]
        assert got.body_mask is not None and np.array_equal(got.body_mask.blocked, att.body_mask.blocked)
        got.body_mask = None
        store.update_attachment(got)
        assert store.load_attachments()[-1].body_mask is None
        store._conn.close()  # Windows cannot delete an open database file


if __name__ == "__main__":
    check_direction()
    check_presets_and_lookup()
    check_csv()
    check_bmsk()
    check_paint_and_dict()
    check_database()
    print("BODY_MASK_OK")
