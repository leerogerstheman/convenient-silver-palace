# -*- coding: utf-8 -*-
"""Real-MainWindow offscreen tests for the native numeric value dropdowns.

Scope: default pure Qt Widgets six-page shell.  Every interaction below goes
through the real ``MainWindow`` and a real ``QTest`` mouse/key event; the only
temporary file is ``config.json`` under a fresh system temp directory.  No
game input, real user config, running v1.2.0 process, network or release
artifact is touched.  Optional screenshots/logs go to the directory named by
``CSP_VALUE_DROPDOWN_EVIDENCE`` (never into the user profile).
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from contextlib import ExitStack
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)
os.environ.pop("SP_WEB_UI", None)
os.environ.pop("CSP_WEB_UI", None)

# Qt's offscreen platform uses a basic font database on Windows; point it at
# the installed system fonts so evidence PNGs show real glyphs (not tofu).
_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if os.name == "nt" and os.path.isdir(_WIN_FONTS):
    os.environ.setdefault("QT_QPA_FONTDIR", _WIN_FONTS)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, Qt, QTime  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox,  # noqa: E402
                               QDoubleSpinBox, QLineEdit, QScrollArea, QSpinBox,
                               QTimeEdit)

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_value_dropdowns_")
config.PATH = os.path.join(TMP.name, "config.json")

from gui import qt_app, qt_theme  # noqa: E402
from gui.qt_app import MainWindow  # noqa: E402
from gui.qt_value_dropdown import (NumericDropdown, TimeSelect,  # noqa: E402
                                   coerce_bounded_int, coerce_clock_time)

APP = QApplication.instance() or QApplication([])
EVIDENCE = os.environ.get("CSP_VALUE_DROPDOWN_EVIDENCE", "").strip()
if EVIDENCE:
    os.makedirs(EVIDENCE, exist_ok=True)
SAVED_EVIDENCE: list[dict] = []
CJK = re.compile(r"[\u4e00-\u9fff]")


def _pump(seconds: float = 0.06) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        APP.processEvents()
        time.sleep(0.003)


def _stop_timers(w) -> None:
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        timer = getattr(w, name, None)
        if timer is not None:
            timer.stop()


def _reset_config(cfg: dict | None = None) -> None:
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    if cfg is None:
        cfg = config.load()
    config.save(cfg)


def _make_window(*, show: bool = True, size: tuple[int, int] | None = None):
    w = MainWindow()
    _stop_timers(w)
    if size is not None:
        w.resize(*size)
    if show:
        w.show()
        _pump(0.14)
    return w


def _close_window(w) -> None:
    try:
        _stop_timers(w)
        w.close()
        w.deleteLater()
        # Actually dispatch DeferredDelete so closed windows (and their child
        # combos/popup views) do not accumulate across this multi-window test;
        # otherwise each later app.setStyleSheet() gets progressively slower.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _pump(0.04)
    except Exception:
        pass


def _goto(w, page: int) -> None:
    w.goto(page)
    _pump(0.10)


def _reveal(w, widget) -> None:
    """Scroll the active native QScrollArea until widget is in the viewport."""
    page = w.stack.currentWidget()
    if isinstance(page, QScrollArea):
        page.ensureWidgetVisible(widget, 28, 28)
        _pump(0.08)
        page.ensureWidgetVisible(widget, 28, 28)
        _pump(0.04)


def _open_popup(widget) -> QAbstractItemView:
    assert widget.isEnabled(), f"{widget.objectName() or type(widget).__name__} is disabled"
    QTest.mouseMove(widget, widget.rect().center())
    QTest.mouseClick(widget, Qt.LeftButton, Qt.NoModifier, widget.rect().center())
    _pump(0.10)
    view = widget.view()
    assert view.isVisible(), f"clicking {widget.objectName() or type(widget).__name__} did not expand its list"
    return view


def _click_option(widget: NumericDropdown, target: int) -> None:
    """Click the box, then press/release the concrete target row in the popup."""
    view = _open_popup(widget)
    idx = widget.findData(target)
    assert idx >= 0, f"target {target!r} missing from options {widget.options()[:5]}..."
    model_index = widget.model().index(idx, 0)
    view.scrollTo(model_index, QAbstractItemView.PositionAtCenter)
    _pump(0.06)
    rect = view.visualRect(model_index)
    viewport = view.viewport()
    assert rect.isValid() and rect.height() > 0, rect
    point = QPoint(max(8, min(viewport.width() // 3, viewport.width() - 8)), rect.center().y())
    assert viewport.rect().contains(point), (point, viewport.rect().getRect(), rect.getRect())
    QTest.mouseMove(viewport, point)
    _pump(0.025)
    QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, point)
    _pump(0.025)
    QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, point)
    _pump(0.12)
    assert widget.currentData() == target, (widget.currentData(), target)
    assert not view.isVisible(), "popup should close after choosing an option"


def _mean_luma(image: QImage) -> float:
    total = 0.0
    count = 0
    step_x = max(1, image.width() // 40)
    step_y = max(1, image.height() // 40)
    for y in range(0, image.height(), step_y):
        for x in range(0, image.width(), step_x):
            color = image.pixelColor(x, y)
            total += 0.2126 * color.red() + 0.7152 * color.green() + 0.0722 * color.blue()
            count += 1
    return total / max(1, count)


def _save_window_shot(w, name: str, note: str) -> str | None:
    if not EVIDENCE:
        return None
    _pump(0.08)
    path = os.path.join(EVIDENCE, name)
    ok = w.grab().save(path, "PNG")
    assert ok and os.path.getsize(path) > 0, path
    SAVED_EVIDENCE.append({"file": name, "kind": "window", "note": note})
    return path


def _save_popup_shot(w, widget: NumericDropdown, name: str, note: str, bg: str) -> str | None:
    """Composite the offscreen window + its separate popup top-level to PNG."""
    if not EVIDENCE:
        return None
    _pump(0.10)
    view = widget.view()
    assert view.isVisible(), "open the popup before taking its evidence shot"
    window_img = w.grab().toImage()
    popup = view.window()
    popup_img = popup.grab().toImage()
    g_popup = popup.mapToGlobal(QPoint(0, 0))
    g_window = w.mapToGlobal(QPoint(0, 0))
    ox = g_popup.x() - g_window.x()
    oy = g_popup.y() - g_window.y()
    min_x = min(0, ox)
    min_y = min(0, oy)
    canvas_w = max(window_img.width(), ox + popup_img.width()) - min_x
    canvas_h = max(window_img.height(), oy + popup_img.height()) - min_y
    canvas = QImage(canvas_w, canvas_h, QImage.Format_ARGB32_Premultiplied)
    canvas.fill(QColor(bg))
    painter = QPainter(canvas)
    painter.drawImage(-min_x, -min_y, window_img)
    painter.drawImage(ox - min_x, oy - min_y, popup_img)
    painter.end()
    path = os.path.join(EVIDENCE, name)
    assert canvas.save(path, "PNG") and os.path.getsize(path) > 0, path
    SAVED_EVIDENCE.append({
        "file": name, "kind": "window+popup", "note": note,
        "popup_luma": round(_mean_luma(popup_img), 1),
        "window_size": [window_img.width(), window_img.height()],
        "popup_size": [popup_img.width(), popup_img.height()],
        "popup_top_left_in_window": [ox, oy],
        "canvas_size": [canvas_w, canvas_h],
    })
    return path

FINITE_DAILY = {
    "tr_runs": (1, 8, 1),
    "tr_reserve": (0, 240, 0),
    "sr_max_task": (0, 10, 1),
    "sr_max_day": (0, 10, 1),
    "sp_vine_claims": (0, 10, 1),
    "sp_coffee_runs": (0, 10, 1),
    "sp_coffee_claims": (0, 10, 1),
    "sp_hotel_rooms": (1, 12, 1),
    "sp_hotel_runs": (1, 5, 1),
}

FINITE_INDEPENDENT = {
    "sp_ind_vine_runs": (0, 10, 1),
    "sp_ind_vine_claims": (0, 10, 1),
    "sp_ind_coffee_runs": (0, 10, 1),
    "sp_ind_coffee_claims": (0, 10, 1),
}


def test_inventory_and_defaults():
    """The default native shell exposes finite values as real dropdowns only."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window(show=True)
    try:
        assert w.stack.count() == 6, w.stack.count()
        assert isinstance(w.time_edit, TimeSelect)
        assert w.time_hour_combo is w.time_edit.hour_combo
        assert w.time_minute_combo is w.time_edit.minute_combo
        for attr, (low, high, default) in FINITE_DAILY.items():
            widget = getattr(w, attr)
            assert isinstance(widget, NumericDropdown), (attr, type(widget))
            assert isinstance(widget, QComboBox) and not widget.isEditable()
            assert widget.options() == tuple(range(low, high + 1)), attr
            assert (widget.minimum(), widget.maximum()) == (low, high), attr
            assert widget.value() == default and widget.currentData() == default, attr
        for attr, (low, high, default) in FINITE_INDEPENDENT.items():
            widget = getattr(w, attr)
            assert isinstance(widget, NumericDropdown), (attr, type(widget))
            assert isinstance(widget, QComboBox) and not widget.isEditable()
            assert widget.options() == tuple(range(low, high + 1)), attr
            assert (widget.minimum(), widget.maximum()) == (low, high), attr
            assert widget.value() == default and widget.currentData() == default, attr
            assert widget.suffix() in (" 次", " 局"), attr
        assert w.sp_shot_days.options() == tuple(range(1, 91))
        assert w.sp_shot_days.value() == 7
        assert w.time_hour_combo.options() == tuple(range(24))
        assert w.time_minute_combo.options() == tuple(range(60))
        assert w.time_hour_combo.value() == 8 and w.time_hour_combo.currentText() == "08"
        assert w.time_minute_combo.value() == 0 and w.time_minute_combo.currentText() == "00"
        assert w.time_edit.time() == QTime(8, 0)
        assert w.time_edit.time().toString("HH:mm") == "08:00"
        assert [w.time_hour_combo.itemText(i) for i in range(24)] == [f"{h:02d}" for h in range(24)]
        assert [w.time_minute_combo.itemText(i) for i in range(60)] == [f"{m:02d}" for m in range(60)]
        assert [w.sp_vine_claims.itemText(i) for i in range(11)] == [f"{n} 次" for n in range(11)]
        assert [w.sp_coffee_runs.itemText(i) for i in range(11)] == [f"{n} 次" for n in range(11)]
        assert [w.sp_coffee_claims.itemText(i) for i in range(11)] == [f"{n} 次" for n in range(11)]
        assert [w.sp_shot_days.itemText(i) for i in range(90)] == [f"{n} 天" for n in range(1, 91)]
        assert w.sp_vine_claims.suffix() == " 次" and w.sp_coffee_runs.suffix() == " 次"
        assert w.sp_coffee_claims.suffix() == " 次"
        assert w.sp_shot_days.suffix() == " 天" and w.tr_runs.suffix() == ""
        # Complete native inventory: old spin/time-edit widgets are all gone.
        # 9 original finite controls + daily coffee sessions + 4 independent-task counters/claim budgets
        # + the two Stabilizer recovery limits (per task / per day).
        assert len(w.findChildren(NumericDropdown)) == 16, len(w.findChildren(NumericDropdown))
        assert not w.findChildren(QSpinBox)
        assert not w.findChildren(QDoubleSpinBox)
        assert not w.findChildren(QTimeEdit)
        # Continuous/free-text inputs stay free QLineEdit controls.
        assert isinstance(w.ed_preview, QLineEdit) and w.ed_preview.text() == "1200"
        for free_text in (w.ed_launcher, w.ed_launch_args, w.ed_tp, w.ed_gift_pref):
            assert isinstance(free_text, QLineEdit) and not isinstance(free_text, NumericDropdown)
        # Existing discrete dropdowns (cost/difficulty/etc.) are untouched.
        assert w.tr_reward.count() == 2 and w.tr_reward.itemData(1) == 60
        assert w.cb_hotel_diff.findData(4) >= 0
        saved = config.load()
        assert saved["daily"]["schedule"] == {"enabled": False, "time": "08:00"}
        assert type(saved["daily"]["vine"]["claims"]) is int
        assert saved["daily"]["coffee"] == {"runs": 1, "claims": 1}
        assert saved["daily"]["hotel_cfg"]["rooms"] == 1 and saved["daily"]["hotel_cfg"]["runs"] == 1
        assert saved["shots"]["keep_days"] == 7 and type(saved["shots"]["keep_days"]) is int
        assert saved["ui"]["preview_ms"] == 1200 and type(saved["ui"]["preview_ms"]) is int
    finally:
        _close_window(w)
    print("PASS inventory: 16 finite numeric controls are non-editable dropdowns; preview_ms stays free text")


def test_click_select_saves_and_restart_reads_back():
    """QTest clicks on the box -> concrete popup row -> disk -> fresh window."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window(show=True)
    try:
        _goto(w, 1)
        _reveal(w, w.time_hour_combo)
        _click_option(w.time_hour_combo, 7)
        assert w.time_edit.time().toString("HH:mm") == "07:00"
        _reveal(w, w.time_minute_combo)
        _click_option(w.time_minute_combo, 30)
        assert w.time_edit.time().toString("HH:mm") == "07:30"
        assert config.load()["daily"]["schedule"] == {"enabled": False, "time": "07:30"}

        targets = {
            "tr_runs": 8,            # maximum
            "tr_reserve": 240,       # maximum of the full 241-choice list
            "sr_max_task": 10,       # maximum hard cap for automatic Stabilizer confirmations
            "sr_max_day": 0,         # zero is explicitly selectable = never auto-use that day
            "sp_vine_claims": 7,     # middle of 0–10
            "sp_coffee_runs": 6,     # actual business sessions to run
            "sp_coffee_claims": 0,   # minimum remains explicitly selectable
            "sp_hotel_rooms": 12,    # maximum
            "sp_hotel_runs": 4,      # middle of 1–5
        }
        for attr, target in targets.items():
            widget = getattr(w, attr)
            _reveal(w, widget)
            _click_option(widget, target)
            assert widget.value() == target, (attr, widget.value(), target)

        saved = config.load()
        daily = saved["daily"]
        assert daily["stamina_plan"]["entries"][0]["runs"] == 8, daily["stamina_plan"]
        assert daily["stamina_plan"]["reserve"] == 240, daily["stamina_plan"]
        assert daily["stamina"]["runs"] == 8, daily["stamina"]
        assert daily["stamina_recovery"] == {"enabled": False, "max_per_task": 10, "max_per_day": 0}, daily["stamina_recovery"]
        assert daily["vine"]["claims"] == 7 and type(daily["vine"]["claims"]) is int
        assert daily["coffee"]["runs"] == 6 and type(daily["coffee"]["runs"]) is int
        assert daily["coffee"]["claims"] == 0 and type(daily["coffee"]["claims"]) is int
        assert daily["hotel_cfg"]["rooms"] == 12 and type(daily["hotel_cfg"]["rooms"]) is int
        assert daily["hotel_cfg"]["runs"] == 4 and type(daily["hotel_cfg"]["runs"]) is int
        assert daily["schedule"] == {"enabled": False, "time": "07:30"}
        assert type(daily["schedule"]["enabled"]) is bool and type(daily["schedule"]["time"]) is str

        # Independent-page task counts/claim budgets reuse the same dropdown
        # component and persist only to independent.* (never daily.*).
        _goto(w, 3)
        independent_targets = {
            "sp_ind_vine_runs": 3,
            "sp_ind_vine_claims": 2,
            "sp_ind_coffee_runs": 4,
            "sp_ind_coffee_claims": 1,
        }
        for attr, target in independent_targets.items():
            widget = getattr(w, attr)
            _reveal(w, widget)
            _click_option(widget, target)
            assert widget.value() == target, (attr, widget.value(), target)
        assert config.load()["independent"] == {
            "vine": {"runs": 3, "claims": 2},
            "coffee": {"runs": 4, "claims": 1},
        }, config.load().get("independent")

        _goto(w, 5)
        _reveal(w, w.sp_shot_days)
        with mock.patch("sc.shots_cleanup.auto_cleanup", return_value={"removed_count": 0}) as cleanup:
            _click_option(w.sp_shot_days, 90)
            _pump(0.06)
            assert cleanup.call_count >= 1, cleanup.call_count
        assert w.sp_shot_days.value() == 90
        assert config.load()["shots"]["keep_days"] == 90
        assert type(config.load()["shots"]["keep_days"]) is int

        # Unconverted preview_ms stays a continuous free integer input.
        w.ed_preview.setText("1234")
        w.ed_preview.editingFinished.emit()
        _pump(0.06)
        assert config.load()["ui"]["preview_ms"] == 1234
        assert w.t_preview.interval() == 1234
    finally:
        _close_window(w)

    # A completely new MainWindow reads every chosen value back from disk.
    w2 = _make_window(show=False)
    try:
        assert w2.tr_runs.value() == 8 and w2.tr_runs.currentText() == "8"
        assert w2.tr_reserve.value() == 240 and w2.tr_reserve.currentText() == "240"
        assert (w2.sr_max_task.value(), w2.sr_max_day.value(), w2.ck_stamina_recovery.isChecked()) == (10, 0, False)
        assert w2.sp_vine_claims.value() == 7 and w2.sp_vine_claims.currentText() == "7 次"
        assert w2.sp_coffee_runs.value() == 6 and w2.sp_coffee_runs.currentText() == "6 次"
        assert w2.sp_coffee_claims.value() == 0 and w2.sp_coffee_claims.currentText() == "0 次"
        assert w2.sp_hotel_rooms.value() == 12 and w2.sp_hotel_rooms.currentText() == "12"
        assert w2.sp_hotel_runs.value() == 4 and w2.sp_hotel_runs.currentText() == "4"
        assert w2.sp_shot_days.value() == 90 and w2.sp_shot_days.currentText() == "90 天"
        assert w2.time_edit.time() == QTime(7, 30)
        assert w2.time_edit.time().toString("HH:mm") == "07:30"
        assert (w2.time_hour_combo.currentText(), w2.time_minute_combo.currentText()) == ("07", "30")
        assert w2.ed_preview.text() == "1234" and w2.t_preview.interval() == 1234
        assert (w2.sp_ind_vine_runs.value(), w2.sp_ind_vine_claims.value()) == (3, 2)
        assert (w2.sp_ind_coffee_runs.value(), w2.sp_ind_coffee_claims.value()) == (4, 1)
        plan = w2._collect_daily_plan()
        assert plan["stamina_plan"]["entries"][0]["runs"] == 8
        assert plan["stamina_plan"]["reserve"] == 240
        assert plan["vine"]["claims"] == 7 and plan["coffee"] == {"runs": 6, "claims": 0}
        assert plan["hotel_cfg"]["rooms"] == 12 and plan["hotel_cfg"]["runs"] == 4
        assert plan["schedule"] == {"enabled": False, "time": "07:30"}
    finally:
        _close_window(w2)
    print("PASS click-open/select saves every converted field; restart reads identical values/types")

def test_coercion_helpers_cover_invalid_legacy_matrix():
    """Pure normalisation contract for old/corrupt scalar values."""
    int_cases = [
        (None, 7, 1, 90, 7), (True, 7, 1, 90, 7), (False, 7, 1, 90, 7),
        ("", 7, 1, 90, 7), ("abc", 7, 1, 90, 7), ("1.5", 7, 1, 90, 7),
        (14.5, 7, 1, 90, 7), (float("nan"), 7, 1, 90, 7), (float("inf"), 7, 1, 90, 7),
        ({}, 7, 1, 90, 7), ([], 7, 1, 90, 7),
        (14, 7, 1, 90, 14), ("14", 7, 1, 90, 14), (" 14 ", 7, 1, 90, 14),
        (14.0, 7, 1, 90, 14), (0, 7, 1, 90, 1), (-5, 7, 1, 90, 1),
        (95, 7, 1, 90, 90), ("-2", 7, 1, 90, 1), ("999", 7, 1, 90, 90),
        (240, 0, 0, 240, 240), (999, 0, 0, 240, 240), (-1, 0, 0, 240, 0),
    ]
    for raw, default, low, high, expected in int_cases:
        got = coerce_bounded_int(raw, default, low, high)
        assert got == expected, (raw, default, low, high, got, expected)

    time_cases = [
        ("07:30", "07:30"), ("7:5", "07:05"), (" 23:59 ", "23:59"), ("00:00", "00:00"),
        ("24:00", "08:00"), ("25:99", "08:00"), ("-1:00", "08:00"), ("12:60", "08:00"),
        ("", "08:00"), ("abc", "08:00"), ("07:30:15", "08:00"), ("7", "08:00"),
        (None, "08:00"), (1230, "08:00"), ((6, 5), "06:05"), ([6, 5], "06:05"),
        (QTime(23, 58), "23:58"),
    ]
    for raw, expected in time_cases:
        got = coerce_clock_time(raw)
        assert got.isValid() and got.toString("HH:mm") == expected, (raw, got.toString("HH:mm"), expected)
    assert coerce_clock_time(QTime(), QTime(9, 15)).toString("HH:mm") == "09:15"
    assert coerce_clock_time("bad", QTime(9, 15)).toString("HH:mm") == "09:15"
    print(f"PASS coercion matrix: {len(int_cases)} integer + {len(time_cases)} clock cases")


def test_full_range_boundary_values_load_without_narrowing():
    """Every old legal boundary value still survives config -> widgets."""
    _reset_config()
    cfg = config.load()
    plan = cfg["daily"]["stamina_plan"]
    plan["entries"][0]["runs"] = 8
    plan["reserve"] = 240
    cfg["daily"]["vine"] = {"claims": 10}
    cfg["daily"]["coffee"] = {"claims": 0}
    cfg["daily"]["hotel_cfg"].update({"rooms": 12, "runs": 5})
    cfg["daily"]["schedule"] = {"enabled": True, "time": "23:59"}
    cfg["shots"]["keep_days"] = 90
    config.save(cfg)
    w = _make_window(show=False)
    try:
        assert w.tr_runs.value() == 8 and w.tr_runs.maximum() == 8
        assert w.tr_reserve.value() == 240 and w.tr_reserve.maximum() == 240
        assert w.sp_vine_claims.value() == 10 and w.sp_vine_claims.currentText() == "10 次"
        # Raw legacy claims=0 meant "one session without claiming".
        assert w.sp_coffee_runs.value() == 1 and w.sp_coffee_runs.currentText() == "1 次"
        assert w.sp_coffee_claims.value() == 0 and w.sp_coffee_claims.currentText() == "0 次"
        assert w.sp_hotel_rooms.value() == 12 and w.sp_hotel_runs.value() == 5
        assert w.sp_shot_days.value() == 90 and w.sp_shot_days.currentText() == "90 天"
        assert w.chk_sched.isChecked() is True
        assert (w.time_hour_combo.value(), w.time_minute_combo.value()) == (23, 59)
        assert w.time_hour_combo.currentText() == "23" and w.time_minute_combo.currentText() == "59"
        assert w.time_edit.time().toString("HH:mm") == "23:59"
        assert w._collect_daily_plan()["schedule"] == {"enabled": True, "time": "23:59"}
        assert w._collect_daily_plan()["stamina_plan"]["entries"][0]["runs"] == 8
        assert w._collect_daily_plan()["stamina_plan"]["reserve"] == 240
    finally:
        _close_window(w)
    print("PASS old boundary values (max/min) load into complete-option dropdowns unchanged")


def test_invalid_legacy_values_in_real_window_are_safe_and_repaired_on_save():
    """Corrupt old values never crash startup; UI clamps/falls back and saves cleanly."""
    _reset_config()
    cfg = config.load()
    cfg["daily"]["stamina_plan"]["entries"][0]["runs"] = 99
    cfg["daily"]["stamina_plan"]["reserve"] = 999
    cfg["daily"]["vine"] = "oops"                 # non-object legacy shape
    cfg["daily"]["coffee"] = {"claims": 99}       # numeric overflow
    cfg["daily"]["hotel_cfg"].update({"rooms": 0, "runs": -4})
    cfg["daily"]["schedule"] = {"enabled": False, "time": "25:99"}
    cfg["shots"]["keep_days"] = 0
    config.save(cfg)

    i18n.set_language("zh")
    w = _make_window(show=True)
    try:
        # Number range clamps (spin-box semantics) or documented defaults.
        assert w.tr_runs.value() == 8, w.tr_runs.value()
        assert w.tr_reserve.value() == 240, w.tr_reserve.value()
        assert w.sp_vine_claims.value() == 1, w.sp_vine_claims.value()
        assert w.sp_coffee_runs.value() == 10, w.sp_coffee_runs.value()
        assert w.sp_coffee_claims.value() == 10, w.sp_coffee_claims.value()
        assert w.sp_hotel_rooms.value() == 1 and w.sp_hotel_runs.value() == 1
        assert w.sp_shot_days.value() == 1, w.sp_shot_days.value()
        assert w.time_edit.time().toString("HH:mm") == "08:00"
        assert w.time_hour_combo.currentText() == "08" and w.time_minute_combo.currentText() == "00"
        assert w.chk_sched.isChecked() is False

        # A real selection rewrites the same schema with sanitised values.
        _goto(w, 1)
        _reveal(w, w.sp_vine_claims)
        _click_option(w.sp_vine_claims, 3)
        saved = config.load()["daily"]
        assert isinstance(saved["vine"], dict) and saved["vine"]["claims"] == 3, saved["vine"]
        assert isinstance(saved["coffee"], dict) and saved["coffee"] == {"runs": 10, "claims": 10}
        assert saved["hotel_cfg"]["rooms"] == 1 and saved["hotel_cfg"]["runs"] == 1
        assert saved["stamina_plan"]["entries"][0]["runs"] == 8
        assert saved["stamina_plan"]["reserve"] == 240
        assert saved["schedule"] == {"enabled": False, "time": "08:00"}

        _goto(w, 5)
        _reveal(w, w.sp_shot_days)
        with mock.patch("sc.shots_cleanup.auto_cleanup", return_value={"removed_count": 0}):
            _click_option(w.sp_shot_days, 30)
            _pump(0.05)
        assert w.sp_shot_days.value() == 30
        assert config.load()["shots"]["keep_days"] == 30
        assert type(config.load()["shots"]["keep_days"]) is int
    finally:
        _close_window(w)

    # A couple more real-window old-value shapes for the two nullable fields.
    for raw, expected in (("abc", 7), (None, 7), (-5, 1), ("14", 14), (95, 90)):
        _reset_config()
        cfg = config.load()
        cfg["shots"]["keep_days"] = raw
        config.save(cfg)
        w = _make_window(show=False)
        try:
            assert w.sp_shot_days.value() == expected, (raw, w.sp_shot_days.value(), expected)
        finally:
            _close_window(w)
    for raw, expected in (("24:00", "08:00"), ("", "08:00"), (None, "08:00"),
                          ("07:5", "07:05"), ("7:30", "07:30"), ("00:00", "00:00")):
        _reset_config()
        cfg = config.load()
        cfg["daily"]["schedule"]["time"] = raw
        config.save(cfg)
        w = _make_window(show=False)
        try:
            got = w.time_edit.time().toString("HH:mm")
            assert got == expected, (raw, got, expected)
            assert w.time_hour_combo.value() == int(expected[:2])
            assert w.time_minute_combo.value() == int(expected[3:])
        finally:
            _close_window(w)
    print("PASS invalid legacy values: safe defaults/clamps in real window + sanitised save")

def test_english_localisation_and_selection():
    """English starts without CJK in any new dropdown item/tooltip; saving works."""
    _reset_config()
    i18n.set_language("en")
    w = _make_window(show=True)
    try:
        assert w.sp_vine_claims.currentText() == "1 times", w.sp_vine_claims.currentText()
        assert w.sp_coffee_claims.currentText() == "1 times"
        assert w.sp_shot_days.currentText() == "7 days", w.sp_shot_days.currentText()
        assert w.sp_vine_claims.suffix() == " times" and w.sp_coffee_claims.suffix() == " times"
        assert w.sp_shot_days.suffix() == " days"
        assert w.time_hour_combo.toolTip() == "Choose scheduled hour (00–23)"
        assert w.time_minute_combo.toolTip() == "Choose scheduled minute (00–59)"
        assert w.time_hour_combo.accessibleName() == "Choose scheduled hour (00–23)"
        assert w.time_minute_combo.accessibleName() == "Choose scheduled minute (00–59)"
        assert w.time_hour_combo.currentText() == "08" and w.time_minute_combo.currentText() == "00"
        for combo in w.findChildren(NumericDropdown):
            for text in (combo.toolTip(), combo.accessibleName(), combo.suffix()):
                assert not CJK.search(text or ""), (combo.objectName(), text)
            for index in range(combo.count()):
                label = combo.itemText(index)
                assert not CJK.search(label), (combo.objectName(), index, label)
        _goto(w, 1)
        _reveal(w, w.sp_vine_claims)
        _click_option(w.sp_vine_claims, 10)
        assert w.sp_vine_claims.currentText() == "10 times"
        assert config.load()["daily"]["vine"]["claims"] == 10
    finally:
        _close_window(w)
        i18n.set_language("zh")
    print("PASS English labels/tooltips/items and click selection use the same numeric config")


def _send_wheel(widget: NumericDropdown, up: bool, times: int = 4) -> None:
    for _ in range(times):
        local = widget.rect().center()
        event = QWheelEvent(
            QPointF(local), QPointF(widget.mapToGlobal(local)),
            QPoint(0, 0), QPoint(0, 120 if up else -120),
            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(widget, event)
        _pump(0.025)


def test_wheel_guard_and_keyboard_selection():
    """Closed boxes ignore wheel; popup supports arrows+Enter and Escape cancels."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window(show=True)
    try:
        _goto(w, 1)
        claims = w.sp_vine_claims
        assert claims.value() == 1
        _reveal(w, claims)
        claims.setFocus(Qt.OtherFocusReason)
        _pump(0.05)
        assert not claims.view().isVisible()
        saved_before = config.load()["daily"]["vine"]["claims"]
        _send_wheel(claims, True)
        _send_wheel(claims, False)
        assert claims.value() == 1, "wheel over a closed dropdown changed its value"
        assert config.load()["daily"]["vine"]["claims"] == saved_before

        hour = w.time_hour_combo
        _reveal(w, hour)
        hour.setFocus(Qt.OtherFocusReason)
        _send_wheel(hour, True)
        _send_wheel(hour, False)
        assert hour.value() == 8 and w.time_edit.time().toString("HH:mm") == "08:00"

        _reveal(w, w.sp_coffee_claims)
        coffee = w.sp_coffee_claims
        start = coffee.value()
        assert start == 1
        view = _open_popup(coffee)
        assert view.currentIndex().row() == start
        QTest.keyClick(view, Qt.Key_Down)
        _pump(0.04)
        QTest.keyClick(view, Qt.Key_Down)
        _pump(0.04)
        assert view.currentIndex().row() == start + 2, view.currentIndex().row()
        QTest.keyClick(view, Qt.Key_Return)
        _pump(0.12)
        assert not view.isVisible()
        assert coffee.value() == start + 2, coffee.value()
        assert config.load()["daily"]["coffee"]["claims"] == start + 2

        # Escape closes without committing a highlighted row.
        before = coffee.value()
        view = _open_popup(coffee)
        QTest.keyClick(view, Qt.Key_Down)
        _pump(0.04)
        QTest.keyClick(view, Qt.Key_Escape)
        _pump(0.10)
        assert not view.isVisible()
        assert coffee.value() == before, (coffee.value(), before)
        assert config.load()["daily"]["coffee"]["claims"] == before
    finally:
        _close_window(w)
    print("PASS wheel guard (claims/hour unchanged) + keyboard arrow/Enter commit + Escape cancel")

def _assert_visible_and_unclipped(w, widget) -> None:
    page = w.stack.currentWidget()
    assert isinstance(page, QScrollArea), type(page)
    _reveal(w, widget)
    assert widget.isVisible(), widget.objectName() or type(widget).__name__
    assert widget.width() >= widget.sizeHint().width(), (
        widget.objectName(), widget.width(), widget.sizeHint().width())
    assert widget.height() >= widget.sizeHint().height(), (
        widget.objectName(), widget.height(), widget.sizeHint().height())
    view = page.viewport()
    top_left = widget.mapTo(view, QPoint(0, 0))
    rect = QRect(top_left, widget.size())
    assert view.rect().intersects(rect), (widget.objectName(), rect.getRect(), view.rect().getRect())
    assert top_left.x() >= 0 and top_left.x() + widget.width() <= view.width(), (
        widget.objectName(), top_left.x(), widget.width(), view.width())
    if isinstance(widget, NumericDropdown):
        text_width = widget.fontMetrics().horizontalAdvance(widget.currentText())
        assert text_width <= widget.width() - 24, (
            widget.objectName(), widget.currentText(), text_width, widget.width())


def test_minimum_size_themes_and_evidence():
    """1080x700 (still above the integrated 900x600 floor) keeps controls visible."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window(show=True, size=(1080, 700))
    try:
        assert (w.width(), w.height()) == (1080, 700), (w.width(), w.height())
        # v1.3 integration: the responsive layout deliberately lowers the
        # window floor to 900x600; 1080x700 remains a required readable size.
        assert (w.minimumWidth(), w.minimumHeight()) == (900, 600)
        _goto(w, 1)
        for widget in (w.time_edit, w.time_hour_combo, w.time_minute_combo,
                       w.tr_runs, w.tr_reserve, w.sp_vine_claims, w.sp_coffee_runs, w.sp_coffee_claims,
                       w.sp_hotel_rooms, w.sp_hotel_runs):
            _assert_visible_and_unclipped(w, widget)
        assert w.time_hour_combo.geometry().right() < w.time_edit.width()
        assert w.time_edit.width() >= w.time_edit.sizeHint().width()
        _goto(w, 5)
        _assert_visible_and_unclipped(w, w.sp_shot_days)
        assert w.sp_shot_days.itemText(0) == "1 天" and w.sp_shot_days.itemText(89) == "90 天"

        # ---- Moonlit dark ----
        _goto(w, 1)
        _reveal(w, w.sp_vine_claims)
        assert w._native_theme == "dark" and w.styleSheet() == qt_theme.DARK_QSS
        assert APP.styleSheet() == ""
        _save_window_shot(w, "dark_daily_min_1080x700_claims.png",
                          "Moonlit dark, minimum 1080x700 window, daily page scrolled to claims row")
        view = _open_popup(w.sp_vine_claims)
        dark_popup = view.window().grab().toImage()
        assert _mean_luma(dark_popup) < 90, _mean_luma(dark_popup)
        _save_popup_shot(w, w.sp_vine_claims, "dark_daily_vine_claims_popup.png",
                         "Dark: click on 红藤秘弈 领奖次数 expands concrete 0–10 次 options",
                         "#0a0d12")
        QTest.keyClick(view, Qt.Key_Escape)
        _pump(0.10)
        assert not view.isVisible()

        # ---- Live switch to Daylight light ----
        result = w._theme_controller.set_theme("light")
        _pump(0.35)
        assert result == {"ok": True, "theme": "light"}, result
        assert w._native_theme == "light" and w.styleSheet() == qt_theme.LIGHT_QSS
        assert APP.styleSheet() == ""
        assert config.load()["ui"]["theme"] == "light"
        _goto(w, 1)
        _assert_visible_and_unclipped(w, w.sp_vine_claims)
        view = _open_popup(w.sp_vine_claims)
        _pump(0.08)
        light_popup = view.window().grab().toImage()
        assert _mean_luma(light_popup) > 160, _mean_luma(light_popup)
        _save_popup_shot(w, w.sp_vine_claims, "light_daily_vine_claims_popup.png",
                         "Daylight light: same 领奖次数 dropdown and complete 0–10 次 choices",
                         "#f4f1e9")
        QTest.keyClick(view, Qt.Key_Escape)
        _pump(0.10)
        assert not view.isVisible()

        _reveal(w, w.time_hour_combo)
        assert w.time_hour_combo.isVisible() and w.time_minute_combo.isVisible()
        view = _open_popup(w.time_hour_combo)
        _save_popup_shot(w, w.time_hour_combo, "light_daily_schedule_hour_popup.png",
                         "Daylight light: daily schedule hour box expands 00–23 concrete values",
                         "#f4f1e9")
        QTest.keyClick(view, Qt.Key_Escape)
        _pump(0.10)
        assert not view.isVisible()

        _goto(w, 5)
        _assert_visible_and_unclipped(w, w.sp_shot_days)
        view = _open_popup(w.sp_shot_days)
        _save_popup_shot(w, w.sp_shot_days, "light_settings_shot_days_popup.png",
                         "Daylight light: settings screenshot retention expands 1–90 天 choices",
                         "#f4f1e9")
        QTest.keyClick(view, Qt.Key_Escape)
        _pump(0.10)

        # ---- Back to Moonlit dark: settings evidence + exact QSS restore ----
        result = w._theme_controller.set_theme("dark")
        _pump(0.35)
        assert result == {"ok": True, "theme": "dark"}
        assert w._native_theme == "dark" and w.styleSheet() == qt_theme.DARK_QSS
        assert APP.styleSheet() == ""
        _goto(w, 5)
        _assert_visible_and_unclipped(w, w.sp_shot_days)
        view = _open_popup(w.sp_shot_days)
        _save_popup_shot(w, w.sp_shot_days, "dark_settings_shot_days_popup.png",
                         "Moonlit dark: same settings screenshot-retention dropdown after theme round-trip",
                         "#0a0d12")
        QTest.keyClick(view, Qt.Key_Escape)
        _pump(0.10)
        assert not view.isVisible()
    finally:
        _close_window(w)
    print("PASS minimum 1080x700 layout; dark/light QSS + popup rendering; theme round-trip")


def _write_evidence_manifest() -> None:
    if not EVIDENCE:
        return
    manifest = {
        "scope": "default pure Qt Widgets native six pages (offscreen real MainWindow + QTest, temp config only)",
        "converted": [
            {"widget": "time_edit (TimeSelect)", "config": "daily.schedule.time",
             "kind": "hour dropdown 00–23 + minute dropdown 00–59", "options": "24 + 60 = 1440 complete HH:mm values",
             "default": "08:00", "saved": "HH:mm string (unchanged schema)"},
            {"widget": "tr_runs", "config": "daily.stamina_plan.entries[].runs (mirrored to daily.stamina.runs)",
             "kind": "NumericDropdown", "options": "complete 1–8", "default": 1},
            {"widget": "tr_reserve", "config": "daily.stamina_plan.reserve",
             "kind": "NumericDropdown", "options": "complete 0–240", "default": 0},
            {"widget": "sp_vine_claims", "config": "daily.vine.claims",
             "kind": "NumericDropdown with localized 次/times suffix", "options": "complete 0–10", "default": 1},
            {"widget": "sp_coffee_runs", "config": "daily.coffee.runs",
             "kind": "NumericDropdown with localized 次/times suffix", "options": "complete 0–10", "default": 1},
            {"widget": "sp_coffee_claims", "config": "daily.coffee.claims",
             "kind": "NumericDropdown with localized 次/times suffix", "options": "complete 0–10", "default": 1},
            {"widget": "sp_hotel_rooms", "config": "daily.hotel_cfg.rooms",
             "kind": "NumericDropdown", "options": "complete 1–12 (still forced to 12 and disabled for multi-tier as before)",
             "default": 1},
            {"widget": "sp_hotel_runs", "config": "daily.hotel_cfg.runs",
             "kind": "NumericDropdown", "options": "complete 1–5", "default": 1},
            {"widget": "sp_shot_days", "config": "shots.keep_days",
             "kind": "NumericDropdown with localized 天/days suffix", "options": "complete 1–90", "default": 7},
        ],
        "unconverted": [
            {"widget": "ed_preview", "config": "ui.preview_ms",
             "reason": "continuous free millisecond integer (native accepts any int >=300; web bridge up to 2^31-1); not a finite semantic choice; remains QLineEdit"},
            {"widget": "ed_gift_pref", "config": "gift_pref.preferred", "reason": "free text gift name, not numeric"},
            {"widget": "ed_launcher", "config": "launch.launcher_exe", "reason": "free filesystem path, not numeric"},
            {"widget": "ed_launch_args", "config": "launch.extra_args", "reason": "free launcher arguments, not numeric"},
            {"widget": "ed_tp", "config": "teleport target (transient)", "reason": "free map-pin place name, not numeric"},
            {"widget": "tr_reward/cb_hotel_diff/g_range/tr_mode/etc.", "reason": "already discrete native QComboBoxes before this change; untouched"},
        ],
        "invalid_value_policy": {
            "numeric": "out-of-range integers clamp to nearest legal bound like QSpinBox; malformed types/text fall back to documented field default; bool/None/non-integral floats invalid",
            "clock": "valid QTime/HH:mm accepted including single-digit H:M; malformed/out-of-range falls back to 08:00; never wraps",
            "save": "normal valid selection saves immediately with original keys/types; invalid legacy values are sanitised on the next relevant save",
        },
        "screenshots": SAVED_EVIDENCE,
    }
    path = os.path.join(EVIDENCE, "ui_value_dropdown_inventory.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def main():
    i18n.set_language("zh")
    try:
        test_inventory_and_defaults()
        test_coercion_helpers_cover_invalid_legacy_matrix()
        test_full_range_boundary_values_load_without_narrowing()
        test_invalid_legacy_values_in_real_window_are_safe_and_repaired_on_save()
        test_click_select_saves_and_restart_reads_back()
        test_english_localisation_and_selection()
        test_wheel_guard_and_keyboard_selection()
        test_minimum_size_themes_and_evidence()
    finally:
        i18n.set_language("zh")
        _write_evidence_manifest()
    APP.quit()
    print("test_gui_value_dropdowns_offline OK")


if __name__ == "__main__":
    main()
