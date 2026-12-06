"""Inline field validation display used by every FlightCore form (spec
section 8: "a red border plus a message under the field, not a popup").
theme.qss draws any input with the dynamic property invalid="true" with
a red border and styles QLabel#fieldError as the message."""

from PySide6.QtWidgets import QLabel, QWidget


def make_error_label() -> QLabel:
    """A hidden, word-wrapped QLabel#fieldError to place under one field."""
    label = QLabel()
    label.setObjectName("fieldError")
    label.setWordWrap(True)
    label.setVisible(False)
    return label


def set_field_error(field: QWidget, error_label: QLabel, message: str | None) -> None:
    """Shows message under field and marks field invalid; None or "" clears
    both. unpolish/polish makes Qt re-read the dynamic property at once
    instead of on the next unrelated style refresh."""
    invalid = bool(message)
    field.setProperty("invalid", invalid)
    field.style().unpolish(field)
    field.style().polish(field)
    error_label.setText(message or "")
    error_label.setVisible(invalid)
