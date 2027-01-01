# -*- coding: utf-8 -*-
"""Wheel-safe native input controls.

The default native GUI scrolls its pages inside ``QScrollArea`` widgets.  Qt's
ordinary ``QComboBox``, ``QSlider`` and ``QAbstractSpinBox`` subclasses change
their value on a mouse wheel, even when the control merely happens to have
focus or is hovered while the user is scrolling the surrounding page.

The classes here keep every normal interaction (clicking, typing, arrow keys,
Enter/Escape, opening a popup, scrolling a combo popup's own list) but ignore
wheel events on the value control itself.  Ignoring the event lets Qt propagate
it naturally to the enclosing scroll area, so the page keeps scrolling.

Use these classes for every form control that can change a value.  Standalone
scroll bars (including the popup list's scroll bar) are intentionally not
guarded: they are how a wheel scrolls, not form values.
"""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDateEdit, QDateTimeEdit, QDial,
                               QDoubleSpinBox, QFontComboBox, QSpinBox,
                               QSlider, QTimeEdit)

__all__ = [
    "WheelSafeComboBox",
    "WheelSafeDateEdit",
    "WheelSafeDateTimeEdit",
    "WheelSafeDial",
    "WheelSafeDoubleSpinBox",
    "WheelSafeFontComboBox",
    "WheelSafeSlider",
    "WheelSafeSpinBox",
    "WheelSafeTimeEdit",
]


class WheelSafeComboBox(QComboBox):
    """A combo box whose current item can never be wheel-changed.

    Closed boxes ignore the wheel before ``QComboBox`` can step the current
    index, regardless of focus, hover, wheel direction or delta resolution.
    An open popup uses Qt's item-view scrolling instead; final selection stays
    click/keyboard-driven (see the wheel regression tests).
    """

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        event.ignore()


class WheelSafeFontComboBox(QFontComboBox):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeSlider(QSlider):
    """A slider that ignores wheel input but keeps drag/click/keyboard."""

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeDial(QDial):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeDateEdit(QDateEdit):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeDateTimeEdit(QDateTimeEdit):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class WheelSafeTimeEdit(QTimeEdit):
    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()
