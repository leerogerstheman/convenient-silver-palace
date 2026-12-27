# -*- coding: utf-8 -*-
"""Native Qt finite-choice numeric dropdowns.

The default native assistant is a pure Qt Widgets shell.  Several numeric
parameters have a small, well-defined legal set (runs, claim counts, rooms,
retention days, clock time).  This module renders those parameters as real
non-editable ``QComboBox`` controls: the current value is always visible in a
bordered box with a chevron, and one click expands the complete list of
allowed concrete values.

Compatibility is deliberately kept close to the widgets they replace:

* :class:`NumericDropdown` exposes the small ``QSpinBox`` API surface used by
  the native pages (``value``/``setValue``/``minimum``/``maximum``/
  ``singleStep``/``suffix``/``valueChanged``).  Values are always integers
  stored in user data; suffix text is presentation only.
* :class:`TimeSelect` replaces the ``QTimeEdit`` for the daily schedule with
  two adjacent dropdowns (hours ``00``-``23``, minutes ``00``-``59``) and
  exposes ``time``/``setTime``/``timeChanged``.  All 1,440 legal clock times
  remain selectable, so an old config such as ``07:33`` is never rounded.
* :func:`coerce_bounded_int` and :func:`coerce_clock_time` normalise values
  loaded from possibly old/corrupt config files without changing the config
  schema: numeric out-of-range values clamp exactly like a spin box; invalid
  types/text fall back to the field's documented default.

Interaction safety: closed numeric dropdowns ignore mouse-wheel events (the
event is ignored so the surrounding ``QScrollArea`` keeps scrolling instead of
silently changing a saved value).  Clicks, F4/Alt+Down, arrow keys, type-to-
select and Enter/Escape retain normal ``QComboBox`` behaviour.
"""
from __future__ import annotations

import math
from typing import Any

from PySide6.QtCore import QSignalBlocker, QTime, Qt, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QSizePolicy,
                               QWidget)

from sc.i18n import tr as T

__all__ = [
    "DEFAULT_SCHEDULE_TIME",
    "NumericDropdown",
    "TimeSelect",
    "coerce_bounded_int",
    "coerce_clock_time",
]

DEFAULT_SCHEDULE_TIME = QTime(8, 0)


def coerce_bounded_int(raw: Any, default: int, minimum: int, maximum: int) -> int:
    """Return a safe in-range integer for a persisted finite-choice value.

    Mirrors the view-model normalisation used by the local settings bridge:
    booleans/``None``/other objects and non-integral floats are invalid; a
    finite integral float or a base-10 integer string is accepted.  Numeric
    values outside ``[minimum, maximum]`` clamp to the nearest legal bound,
    while malformed values fall back to ``default`` (which is itself clamped).
    """
    lo, hi = int(minimum), int(maximum)
    if hi < lo:
        lo, hi = hi, lo
    fallback = max(lo, min(hi, int(default)))
    if isinstance(raw, bool) or raw is None:
        return fallback
    if isinstance(raw, int):
        number = raw
    elif isinstance(raw, float):
        if not math.isfinite(raw) or not raw.is_integer():
            return fallback
        number = int(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return fallback
        try:
            number = int(text, 10)
        except ValueError:
            return fallback
    else:
        return fallback
    return max(lo, min(hi, number))


def coerce_clock_time(raw: Any, default: QTime | None = None) -> QTime:
    """Parse a persisted ``HH:mm`` value into a valid :class:`QTime`.

    Accepts a valid ``QTime``, a two-item ``(hour, minute)`` sequence, or a
    string with exactly one colon.  Anything else (wrong shape, non-numeric,
    out-of-clock-range like ``25:99``) falls back to ``default`` or ``08:00``
    instead of wrapping around or raising during window construction.
    """
    if isinstance(default, QTime) and default.isValid():
        fallback = QTime(default.hour(), default.minute())
    else:
        fallback = QTime(DEFAULT_SCHEDULE_TIME)

    if isinstance(raw, QTime):
        return QTime(raw.hour(), raw.minute()) if raw.isValid() else fallback
    if isinstance(raw, str):
        text = raw.strip()
        parts = text.split(":")
    elif isinstance(raw, (tuple, list)) and len(raw) == 2:
        parts = list(raw)
    else:
        return fallback
    if len(parts) != 2:
        return fallback
    try:
        hour = int(str(parts[0]).strip(), 10)
        minute = int(str(parts[1]).strip(), 10)
    except (TypeError, ValueError):
        return fallback
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return QTime(hour, minute)
    return fallback

class NumericDropdown(QComboBox):
    """A non-editable, wheel-safe dropdown over a finite integer range.

    ``minimum``/``maximum`` are inclusive.  With the default ``step=1`` every
    integer in the range is present as a concrete option.  The displayed label
    is the number plus an optional localised suffix; item user data always
    stays the raw integer.  Signals mirror ``QSpinBox.valueChanged(int)``.
    """

    valueChanged = Signal(int)

    def __init__(self, minimum: int = 0, maximum: int = 0, value: int | None = None,
                 *, step: int = 1, suffix: str = "", zero_pad: int = 0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._minimum = int(minimum)
        self._maximum = max(self._minimum, int(maximum))
        self._step = max(1, int(step))
        self._suffix = str(suffix or "")
        self._zero_pad = max(0, int(zero_pad or 0))
        self._values: list[int] = []
        self._ready = False
        self.setEditable(False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMaxVisibleItems(12)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        initial = self._minimum if value is None else value
        self._rebuild(initial)
        self.currentIndexChanged.connect(self._emit_value_changed)
        self._ready = True

    # -- model ---------------------------------------------------------------
    def _build_values(self) -> list[int]:
        values = list(range(self._minimum, self._maximum + 1, self._step))
        if not values or values[-1] != self._maximum:
            values.append(self._maximum)
        return values

    def _label_for(self, number: int) -> str:
        digits = f"{number:0{self._zero_pad}d}" if self._zero_pad else str(number)
        if not self._suffix:
            return digits
        return digits + T(self._suffix)

    def _index_for(self, number: int) -> int:
        if not self._values:
            return -1
        target = max(self._minimum, min(self._maximum, int(number)))
        return min(range(len(self._values)),
                   key=lambda i: (abs(self._values[i] - target), self._values[i] > target))

    def _rebuild(self, requested: Any) -> None:
        old_value = None
        if self._ready and self._values and self.currentIndex() >= 0:
            old_value = self.value()
        try:
            target_number = int(requested)
        except (TypeError, ValueError, OverflowError):
            target_number = self._minimum
        self._values = self._build_values()
        blocked = self.blockSignals(True)
        try:
            self.clear()
            for number in self._values:
                self.addItem(self._label_for(number), number)
            self.setCurrentIndex(self._index_for(target_number))
        finally:
            self.blockSignals(blocked)
        if self._ready and old_value is not None and self.value() != old_value:
            self.valueChanged.emit(self.value())

    # -- QSpinBox-style compatibility API ------------------------------------
    def value(self) -> int:
        if self.currentIndex() < 0:
            return int(self._minimum)
        data = self.currentData()
        try:
            return int(data)
        except (TypeError, ValueError):
            return int(self._minimum)

    def setValue(self, value: Any) -> None:
        try:
            number = int(value)
        except (TypeError, ValueError, OverflowError):
            return
        index = self._index_for(number)
        if index >= 0 and index != self.currentIndex():
            self.setCurrentIndex(index)

    def minimum(self) -> int:
        return int(self._minimum)

    def maximum(self) -> int:
        return int(self._maximum)

    def singleStep(self) -> int:
        return int(self._step)

    def suffix(self) -> str:
        return T(self._suffix) if self._suffix else ""

    def setSuffix(self, suffix: str) -> None:
        self._suffix = str(suffix or "")
        self._rebuild(self.value() if self._values else self._minimum)

    def setRange(self, minimum: int, maximum: int) -> None:
        current = self.value() if self._values else int(minimum)
        self._minimum = int(minimum)
        self._maximum = max(self._minimum, int(maximum))
        self._rebuild(current)

    def setMinimum(self, minimum: int) -> None:
        self.setRange(int(minimum), self._maximum)

    def setMaximum(self, maximum: int) -> None:
        self.setRange(self._minimum, int(maximum))

    def setSingleStep(self, step: int) -> None:
        self._step = max(1, int(step))
        self._rebuild(self.value() if self._values else self._minimum)

    def options(self) -> tuple[int, ...]:
        """Raw integer values in display order (for inventory/tests)."""
        return tuple(self._values)

    # -- signals / interaction ----------------------------------------------
    def _emit_value_changed(self, index: int) -> None:
        if not self._ready:
            return
        data = self.itemData(index)
        if data is None:
            return
        try:
            self.valueChanged.emit(int(data))
        except (TypeError, ValueError):
            return

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        # Ignored events propagate to the enclosing QScrollArea: scrolling a
        # page past a closed dropdown must never alter a persisted value.
        event.ignore()

class TimeSelect(QWidget):
    """Hour + minute dropdown pair representing a 24-hour ``HH:mm`` time.

    Hours expose every value ``00``-``23`` (24 options); minutes expose every
    value ``00``-``59`` (60 options).  The original native control was a
    minute-resolution ``QTimeEdit`` with format ``HH:mm``, so retaining all 60
    minutes preserves every previously selectable/persisted time exactly.
    """

    timeChanged = Signal(QTime)

    def __init__(self, value: QTime | str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("TimeSelect")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._initializing = True
        self._current = QTime(DEFAULT_SCHEDULE_TIME)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.hour_combo = NumericDropdown(0, 23, 8, zero_pad=2, parent=self)
        self.minute_combo = NumericDropdown(0, 59, 0, zero_pad=2, parent=self)
        self.hour_combo.setObjectName("ScheduleHourDropdown")
        self.minute_combo.setObjectName("ScheduleMinuteDropdown")
        hour_tip = T("选择定时小时（00–23）")
        minute_tip = T("选择定时分钟（00–59）")
        self.hour_combo.setToolTip(hour_tip)
        self.hour_combo.setAccessibleName(hour_tip)
        self.minute_combo.setToolTip(minute_tip)
        self.minute_combo.setAccessibleName(minute_tip)
        self.colon = QLabel(":")
        self.colon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.colon.setObjectName("TimeColon")
        layout.addWidget(self.hour_combo)
        layout.addWidget(self.colon)
        layout.addWidget(self.minute_combo)
        self.hour_combo.valueChanged.connect(self._on_part_changed)
        self.minute_combo.valueChanged.connect(self._on_part_changed)
        self.setTime(value if value is not None else QTime(DEFAULT_SCHEDULE_TIME))
        self._initializing = False

    def _on_part_changed(self, _value: int = 0) -> None:
        if self._initializing:
            return
        new_time = QTime(self.hour_combo.value(), self.minute_combo.value())
        if not new_time.isValid() or new_time == self._current:
            return
        self._current = new_time
        self.timeChanged.emit(QTime(new_time))

    def time(self) -> QTime:
        return QTime(self._current)

    def setTime(self, value: Any) -> None:
        """Set from QTime/``HH:mm``/tuple; invalid input becomes ``08:00``."""
        new_time = coerce_clock_time(value)
        changed = new_time != self._current
        self._current = new_time
        block_hour = QSignalBlocker(self.hour_combo)
        block_minute = QSignalBlocker(self.minute_combo)
        try:
            self.hour_combo.setValue(new_time.hour())
            self.minute_combo.setValue(new_time.minute())
        finally:
            del block_hour
            del block_minute
        if changed and not self._initializing:
            self.timeChanged.emit(QTime(new_time))