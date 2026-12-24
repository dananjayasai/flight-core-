"""Propagation effects of STK group C (spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md sections 4.3-4.5):
polarization mismatch between a sender and a receiver. Pure Python, no Qt.
"""

from __future__ import annotations

import math

from fgcore.attachments.rf_detail import POL_LINEAR, polarization_value


def polarization_loss_db(sender: dict | None, receiver: dict | None) -> float:
    """The loss in dB (0 or more) from the polarization mismatch between a
    sender and a receiver (spec 4.3), each a polarization dict or None:
    - either side None (not modelled): 0;
    - linear vs linear: -10 log10(cos^2 of the tilt difference), so the
      same tilt loses nothing and horizontal vs vertical loses everything;
    - linear vs circular: 3 dB (half the power);
    - same-hand circular: 0; opposite hands: everything.
    "Everything" is never deeper than the receiver's cross-pol leakage
    floor (its floor_db, -60 dB by default): real antennas always leak a
    little of the other polarization."""
    if sender is None or receiver is None:
        return 0.0
    floor = -polarization_value(receiver, "floor_db")
    sender_type = polarization_value(sender, "type")
    receiver_type = polarization_value(receiver, "type")
    if sender_type == POL_LINEAR and receiver_type == POL_LINEAR:
        difference = math.radians(polarization_value(sender, "tilt_deg") - polarization_value(receiver, "tilt_deg"))
        coupling = math.cos(difference) ** 2
        loss = -10.0 * math.log10(coupling) if coupling > 0.0 else math.inf
    elif POL_LINEAR in (sender_type, receiver_type):
        loss = 10.0 * math.log10(2.0)
    else:
        loss = 0.0 if sender_type == receiver_type else math.inf
    return min(loss, floor)
