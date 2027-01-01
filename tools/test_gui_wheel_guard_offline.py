# -*- coding: utf-8 -*-
"""Offscreen, real-MainWindow regression for wheel-safe native form controls.

Scope: the default pure Qt Widgets shell.  Every interaction below uses real
``QTest`` mouse, keyboard or wheel delivery (wheel goes through the top-level
window's QWindow, not a widget method call) and a throw-away ``config.json``
under the system temp directory.  The real user config, installed build, game
and network are never touched.  Evidence is written only when
CSP_WHEEL_GUARD_EVIDENCE names an output directory.
"""
from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)
os.environ.pop("SP_WEB_UI", None)
os.environ.pop("CSP_WEB_UI", None)

_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if os.name == "nt" and os.path.isdir(_WIN_FONTS):
    os.environ.setdefault("QT_QPA_FONTDIR", _WIN_FONTS)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QEvent, QPoint,  # noqa: E402
                            QPointF, Qt, QTime)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication,  # noqa: E402
                               QComboBox, QDateEdit, QDateTimeEdit, QDial,
                               QDoubleSpinBox, QFontComboBox, QLabel, QScrollArea,
                               QSlider, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_wheel_guard_")
config.PATH = os.path.join(TMP.name, "config.json")

from gui.qt_app import MainWindow  # noqa: E402
from gui.qt_value_dropdown import NumericDropdown  # noqa: E402
from gui.qt_wheel_guard import (WheelSafeComboBox, WheelSafeDateEdit,  # noqa: E402
                                 WheelSafeDateTimeEdit, WheelSafeDial,
                                 WheelSafeDoubleSpinBox, WheelSafeFontComboBox,
                                 WheelSafeSlider, WheelSafeSpinBox, WheelSafeTimeEdit)

APP = QApplication.instance() or QApplication([])
EVIDENCE = os.environ.get("CSP_WHEEL_GUARD_EVIDENCE", "").strip()
SAVED_EVIDENCE: list[dict] = []

ORDINARY_COMBOS = (
    "tr_category", "tr_kind", "tr_stage", "tr_mode", "tr_reward",
    "tr_on_short", "tr_on_fail", "cb_vine_role", "cb_gift_mode",
    "cb_hotel_diff", "g_range", "cb_log_level", "cb_language",
    "native.combo_fit", "native.combo_position",
)
NUMERIC_COMBOS = (
    "tr_runs", "tr_reserve", "sr_max_task", "sr_max_day",
    "sp_vine_claims", "sp_coffee_runs", "sp_coffee_claims",
    "sp_hotel_rooms", "sp_hotel_runs", "sp_shot_days",
    "sp_ind_vine_runs", "sp_ind_vine_claims",
    "sp_ind_coffee_runs", "sp_ind_coffee_claims",
    "time_hour_combo", "time_minute_combo",
)
SLIDER_KEYS = ("background_opacity", "panel_opacity", "scrim_opacity")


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
    panel = getattr(w, "native_appearance_panel", None)
    if panel is not None and getattr(panel, "_timer", None) is not None:
        panel._timer.stop()


def _reset_config() -> None:
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    config.save(config.load())


def _make_window():
    w = MainWindow()
    _stop_timers(w)
    # Smaller than the default 1300x880: pages have real wheel room around
    # controls in both directions, not only decorative vertical clipping.
    w.resize(980, 640)
    w.show()
    _pump(0.32)
    return w


def _close_window(w) -> None:
    try:
        _stop_timers(w)
        w.close()
        w.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _pump(0.06)
    except Exception:
        pass


def _config_bytes() -> bytes:
    path = Path(config.PATH)
    return path.read_bytes() if path.exists() else b""


def _native(w):
    return w.native_appearance_panel


def _controls(w) -> dict[str, object]:
    out = {}
    for name in ORDINARY_COMBOS + NUMERIC_COMBOS:
        if name.startswith("native."):
            out[name] = getattr(_native(w), name.split(".", 1)[1])
        else:
            out[name] = getattr(w, name)
    for key in SLIDER_KEYS:
        out["slider." + key] = _native(w).sliders[key]
    return out


def _state(widget) -> tuple:
    """Comparable observable value: index/data/text, number/text or time."""
    if isinstance(widget, QComboBox):
        return ("combo", widget.currentIndex(), widget.currentData(), widget.currentText())
    if isinstance(widget, QTimeEdit):
        return ("time", widget.time().toString("HH:mm:ss"))
    if isinstance(widget, QDateEdit):
        return ("date", widget.date().toString(Qt.DateFormat.ISODate))
    if isinstance(widget, QDateTimeEdit):
        return ("datetime", widget.dateTime().toString(Qt.DateFormat.ISODateWithMs))
    if isinstance(widget, QSpinBox):
        return ("spin", widget.value())
    if isinstance(widget, QDoubleSpinBox):
        return ("double", round(widget.value(), 6))
    if isinstance(widget, QDial):
        return ("dial", widget.value())
    if isinstance(widget, QSlider):
        return ("slider", widget.value())
    raise TypeError(type(widget))


def _same(widget, before, note: str) -> None:
    now = _state(widget)
    assert now == before, f"{note}: value changed {before!r} -> {now!r}"


def _send_real_wheel(widget, dy: int = 0, dx: int = 0, pixel=(0, 0),
                     phase=Qt.ScrollPhase.NoScrollPhase) -> None:
    """Deliver a wheel event through the real top-level QWindow route."""
    assert widget.isVisible() and widget.isEnabled(), type(widget).__name__
    top = widget.window()
    handle = top.windowHandle()
    assert handle is not None, "top-level window has no native QWindow handle"
    local = widget.rect().center()
    pos = QPointF(widget.mapTo(top, local))
    QTest.wheelEvent(handle, pos, QPoint(dx, dy), QPoint(*pixel), Qt.KeyboardModifier.NoModifier, phase)
    _pump(0.08)


def _area_for(w, widget) -> tuple[int, QScrollArea]:
    p = widget.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea):
            idx = w.stack.indexOf(p)
            if idx >= 0:
                return idx, p
        p = p.parentWidget()
    raise AssertionError(f"no native page QScrollArea ancestor for {widget!r}")


def _place_in_area(area: QScrollArea, widget, fraction: float = 0.42) -> None:
    area.ensureWidgetVisible(widget, 30, 30)
    _pump(0.06)
    vp = area.viewport()
    sb = area.verticalScrollBar()
    center = widget.mapTo(vp, widget.rect().center())
    want = int(vp.height() * fraction)
    sb.setValue(max(sb.minimum(), min(sb.maximum(), sb.value() + center.y() - want)))
    _pump(0.09)


def _bring(w, widget) -> QScrollArea:
    idx, area = _area_for(w, widget)
    if w.stack.currentIndex() != idx:
        w.goto(idx)
        _pump(0.20)
    assert area.isVisible(), f"native page {idx} did not become visible"
    _place_in_area(area, widget)
    center = widget.mapTo(w, widget.rect().center())
    assert widget.isVisible() and w.rect().contains(center), (idx, center, w.rect())
    return area


def _page_wheel(w, widget, dy: int, dx: int = 0, pixel=(0, 0),
                phase=Qt.ScrollPhase.NoScrollPhase, label: str = "") -> bool:
    """Wheel over a main-window control; return whether page room allowed a move."""
    area = _bring(w, widget)
    sb = area.verticalScrollBar()
    before_sb = sb.value()
    before_state = _state(widget)
    if dy < 0 and before_sb >= sb.maximum():
        return False
    if dy > 0 and before_sb <= sb.minimum():
        return False
    _send_real_wheel(widget, dy=dy, dx=dx, pixel=pixel, phase=phase)
    _same(widget, before_state, f"{label or type(widget).__name__} wheel {dy=} {dx=} {pixel=}")
    after_sb = sb.value()
    if dy < 0:
        assert after_sb > before_sb, f"{label}: page did not keep scrolling down: {before_sb} -> {after_sb}"
    elif dy > 0:
        assert after_sb < before_sb, f"{label}: page did not keep scrolling up: {before_sb} -> {after_sb}"
    return True


def test_static_source_audit_has_no_raw_wheel_value_constructors():
    """Every value-wheel Qt constructor in production GUI source is replaced."""
    raw = {
        "QComboBox", "QFontComboBox", "QSlider", "QDial", "QSpinBox",
        "QDoubleSpinBox", "QTimeEdit", "QDateEdit", "QDateTimeEdit",
        "QAbstractSpinBox", "QAbstractSlider",
    }
    found: list[tuple[str, int, str]] = []
    for path in sorted((Path(ROOT) / "gui").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if name in raw:
                found.append((str(path.relative_to(ROOT)), node.lineno, name))
    assert not found, f"raw wheel-reactive constructors remain: {found}"
    # The reusable guard must exist and deliberately not guard QScrollBar.
    source = (Path(ROOT) / "gui" / "qt_wheel_guard.py").read_text(encoding="utf-8")
    assert "class WheelSafeComboBox(QComboBox)" in source
    guard_tree = ast.parse(source)
    idents = {n.id for n in ast.walk(guard_tree) if isinstance(n, ast.Name)}
    idents |= {n.attr for n in ast.walk(guard_tree) if isinstance(n, ast.Attribute)}
    assert "QScrollBar" not in idents
    print("PASS static audit: 11 raw wheel-reactive constructor names, 0 remaining in gui/*.py")


def _inventory(w) -> dict:
    combos = w.findChildren(QComboBox)
    sliders = w.findChildren(QSlider)
    ordinary = [c for c in combos if not isinstance(c, NumericDropdown)]
    numeric = [c for c in combos if isinstance(c, NumericDropdown)]
    assert len(combos) == 31 and len(ordinary) == 15 and len(numeric) == 16, (len(combos), len(ordinary), len(numeric))
    assert len(w.findChildren(WheelSafeComboBox)) == 31
    assert all(isinstance(c, WheelSafeComboBox) for c in combos), [type(c) for c in combos if not isinstance(c, WheelSafeComboBox)]
    assert len(sliders) == 3 and len(w.findChildren(WheelSafeSlider)) == 3
    assert all(isinstance(s, WheelSafeSlider) for s in sliders)
    # No spin/date/time or dial controls exist in the default shell; reusable
    # wheel-safe replacements exist for any future native use.
    assert not w.findChildren(QAbstractSpinBox), [type(x) for x in w.findChildren(QAbstractSpinBox)]
    assert not w.findChildren(QDial)
    assert not [f for f in w.findChildren(QFontComboBox) if not isinstance(f, WheelSafeFontComboBox)]
    controls = _controls(w)
    assert set(controls) == set(ORDINARY_COMBOS) | set(NUMERIC_COMBOS) | {"slider." + k for k in SLIDER_KEYS}
    assert all(isinstance(controls[n], type(w.tr_category)) for n in ORDINARY_COMBOS)
    assert all(isinstance(controls[n], NumericDropdown) for n in NUMERIC_COMBOS)
    assert all(isinstance(controls[n], WheelSafeSlider) for n in ("slider." + k for k in SLIDER_KEYS))
    return {
        "combos_total": len(combos), "ordinary_combos": len(ordinary), "numeric_combos": len(numeric),
        "sliders": len(sliders), "spin_date_time_dial_existing": 0,
        "existing_wheel_reactive_controls_covered": len(combos) + len(sliders),
        "ordinary_names": list(ORDINARY_COMBOS), "numeric_names": list(NUMERIC_COMBOS),
        "slider_keys": list(SLIDER_KEYS),
        "reusable_guard_classes": [c.__name__ for c in (WheelSafeComboBox, WheelSafeFontComboBox,
            WheelSafeSlider, WheelSafeDial, WheelSafeSpinBox, WheelSafeDoubleSpinBox,
            WheelSafeDateEdit, WheelSafeDateTimeEdit, WheelSafeTimeEdit)],
    }


def test_inventory_and_safe_default_stage_wheel():
    """Default native window: 31 combos + 3 sliders are guarded; stage stays safe."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window()
    try:
        info = _inventory(w)
        stage = w.tr_stage
        assert stage.currentData() == "一阶", stage.currentData()
        # Put the stage on the explicitly safe automatic choice (temp config).
        auto = stage.findData("auto")
        assert auto == 1 and stage.findData("六阶") == 6
        stage.setCurrentIndex(auto)
        _pump(0.16)
        assert stage.currentData() == "auto"
        disk_before = _config_bytes()
        saved_before = config.load()
        assert saved_before["daily"]  # temp config was really persisted
        config_snapshot = json.dumps(saved_before, ensure_ascii=False, sort_keys=True)

        _bring(w, stage)
        w.nav_btns[0].setFocus(Qt.FocusReason.OtherFocusReason)
        _pump(0.04)
        assert not stage.hasFocus()
        moved = {}
        for dy in (-120, -15, 15, 120):
            moved[dy] = _page_wheel(w, stage, dy, label="tr_stage safe auto unfocused")
        assert moved[-120] and moved[-15] and moved[15] and moved[120], moved
        assert stage.currentData() == "auto"
        assert _config_bytes() == disk_before, "wheel over safe stage wrote the temp config"
        assert json.dumps(config.load(), ensure_ascii=False, sort_keys=True) == config_snapshot

        # Focused: focus held, still safe.
        stage.setFocus(Qt.FocusReason.OtherFocusReason)
        _pump(0.06)
        assert stage.hasFocus()
        for dy in (-120, 120, -15, 15, 0):
            if dy == 0:
                _bring(w, stage)
                before = _state(stage)
                _send_real_wheel(stage, pixel=(0, -30), phase=Qt.ScrollPhase.ScrollUpdate)
                _same(stage, before, "tr_stage focused pixel-only wheel")
                _send_real_wheel(stage, dx=-120)
                _same(stage, before, "tr_stage focused horizontal wheel")
            else:
                assert _page_wheel(w, stage, dy, label="tr_stage safe auto focused")
            assert stage.hasFocus(), "ignored wheel unexpectedly stole focus"
            assert stage.currentData() == "auto"
        assert _config_bytes() == disk_before
        assert not stage.view().isVisible()

        SAVED_EVIDENCE.append({"test": "inventory_and_stage", **info})
        print("PASS inventory: 31 combos (15 ordinary + 16 numeric) + 3 sliders = 34 guarded; raw spin/date/time/dial in GUI = 0")
        print("PASS stage safe(auto): real unfocused/focused vertical, fine, pixel, horizontal wheel unchanged; page moved; temp config byte-identical")
    finally:
        _close_window(w)


def _baseline_for_closed(w, widget) -> None:
    """Move each control to an interior value so an unguarded wheel would bite."""
    if isinstance(widget, NumericDropdown):
        mid = (widget.minimum() + widget.maximum()) // 2
        widget.setValue(mid)
        _pump(0.06)
        assert widget.value() == mid
        return
    if isinstance(widget, QSlider):
        widget.setValue(50)
        _pump(0.08)
        assert widget.value() == 50
        return
    assert isinstance(widget, WheelSafeComboBox)
    area = _bring(w, widget)
    n = widget.count()
    assert n >= 2
    if n == 2:
        # At a page boundary pick the end whose unguarded wheel direction is
        # the one that still has scroll room, so the regression is sensitive.
        sb = area.verticalScrollBar()
        idx = 1 if sb.value() >= sb.maximum() else 0
    else:
        idx = n // 2
    widget.setCurrentIndex(idx)
    _pump(0.10)
    assert widget.currentIndex() == idx


def test_every_closed_control_ignores_wheel_and_page_scrolls():
    """All 31 combos + all 3 appearance sliders, unfocused and focused."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window()
    facts = []
    try:
        toolbar_focus = w.nav_btns[0]
        for name, widget in _controls(w).items():
            label = name
            widget.setEnabled(True)
            _baseline_for_closed(w, widget)
            area = _bring(w, widget)
            page_scrollable = area.verticalScrollBar().maximum() > area.verticalScrollBar().minimum()
            assert widget.isEnabled() and widget.isVisible(), label
            if isinstance(widget, QSlider):
                assert widget.value() == 50 and widget.minimum() < 50 < widget.maximum()
            elif isinstance(widget, NumericDropdown):
                assert widget.minimum() < widget.value() < widget.maximum()
            else:
                assert widget.count() == 2 or 0 < widget.currentIndex() < widget.count() - 1, (label, widget.currentIndex())

            # 1) Unfocused: the mouse merely hovers over the form control while
            # the page scrolls. Standard, fine-grained angle and pixel-only.
            moved_std = {}
            for dy in (-120, 120):
                toolbar_focus.setFocus(Qt.FocusReason.OtherFocusReason)
                _pump(0.04)
                assert not widget.hasFocus(), label
                moved_std[dy] = _page_wheel(w, widget, dy, label=label + " unfocused")
            assert any(moved_std.values()) or not page_scrollable, f"{label}: scrollable page did not move"
            moved_fine = {}
            for dy in (-15, 15):
                toolbar_focus.setFocus(Qt.FocusReason.OtherFocusReason)
                _pump(0.04)
                assert not widget.hasFocus(), label
                moved_fine[dy] = _page_wheel(w, widget, dy, label=label + " fine unfocused")
            assert any(moved_fine.values()) or not page_scrollable, f"{label}: fine wheel never propagated to page"
            for pix in ((0, -30), (0, 30)):
                toolbar_focus.setFocus(Qt.FocusReason.OtherFocusReason)
                _pump(0.04)
                assert not widget.hasFocus(), label
                _bring(w, widget)
                before = _state(widget)
                _send_real_wheel(widget, pixel=pix, phase=Qt.ScrollPhase.ScrollUpdate)
                _same(widget, before, f"{label} unfocused pixel-only {pix}")
            toolbar_focus.setFocus(Qt.FocusReason.OtherFocusReason)
            _pump(0.04)
            assert not widget.hasFocus(), label
            _bring(w, widget)
            before = _state(widget)
            _send_real_wheel(widget, dx=-120)
            _same(widget, before, f"{label} unfocused horizontal")

            # 2) Keyboard-focused control (e.g. after Tab): Qt's default wheel
            # path is especially eager here, so both directions must be inert.
            widget.setFocus(Qt.FocusReason.OtherFocusReason)
            _pump(0.06)
            assert widget.hasFocus(), label
            moved_focus = {dy: _page_wheel(w, widget, dy, label=label + " focused") for dy in (-120, 120)}
            assert any(moved_focus.values()) or not page_scrollable, f"{label}: focused page did not scroll"
            fine_dirs = sorted(moved_fine, key=lambda d: 0 if moved_fine[d] else 1)
            if page_scrollable:
                assert _page_wheel(w, widget, fine_dirs[0], label=label + " fine focused")
            assert widget.hasFocus(), f"{label}: fine wheel stole focus"
            _bring(w, widget)
            before = _state(widget)
            _send_real_wheel(widget, pixel=(0, 30), phase=Qt.ScrollPhase.ScrollUpdate)
            _same(widget, before, f"{label} focused pixel-only")
            _bring(w, widget)
            before = _state(widget)
            _send_real_wheel(widget, dx=120)
            _same(widget, before, f"{label} focused horizontal")
            facts.append({"name": label, "page_scrollable": page_scrollable,
                          "unfocused_std_dirs": [k for k, v in moved_std.items() if v],
                          "fine_dirs": [k for k, v in moved_fine.items() if v],
                          "focused_std_dirs": [k for k, v in moved_focus.items() if v]})

            # 3) Sliders additionally: a real left click just changed the value
            # and kept focus; wheel must still not move it, then keyboard must.
            if isinstance(widget, QSlider):
                _bring(w, widget)
                prior = widget.value()
                point = QPoint(int(widget.width() * 0.3), widget.height() // 2)
                QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
                _pump(0.12)
                clicked = widget.value()
                assert clicked != prior, f"{label}: left click did not move slider"
                assert widget.hasFocus(), f"{label}: clicked slider not focused"
                moved_after_click = {}
                for dy in (-120, 120, -15, 15):
                    moved_after_click[dy] = _page_wheel(w, widget, dy, label=label + " after click")
                    assert widget.value() == clicked, label
                    assert widget.hasFocus(), label
                assert any(moved_after_click.values()), f"{label}: after-click page never scrolled"
                _bring(w, widget)
                _send_real_wheel(widget, pixel=(0, -30), phase=Qt.ScrollPhase.ScrollUpdate)
                assert widget.value() == clicked
                QTest.keyClick(widget, Qt.Key.Key_Right)
                _pump(0.08)
                assert widget.value() > clicked, f"{label}: Right arrow broken"
                QTest.keyClick(widget, Qt.Key.Key_Left)
                _pump(0.08)
                assert widget.value() == clicked, f"{label}: Left arrow did not restore"
                assert widget.hasFocus()
                facts[-1]["clicked_value"] = clicked
                facts[-1]["after_click_scrolled"] = [k for k, v in moved_after_click.items() if v]

        assert len(facts) == 34, len(facts)
        SAVED_EVIDENCE.append({"test": "closed_controls", "controls": facts})
        print("PASS closed controls: 34/34 unfocused+focused; standard±120, fine±15, pixel-only, horizontal wheel never change value")
        scrollable_count = sum(1 for f in facts if f["page_scrollable"])
        assert scrollable_count == 33, scrollable_count  # log filter's page fits its viewport (no range)
        print(f"PASS page propagation: {scrollable_count}/34 controls enclose a scrollable page and moved it for standard and fine angle wheel (cb_log_level page has no overflow/range)")
        print("PASS sliders: all 3 kept click-then-wheel value/focus and Left/Right keyboard")
    finally:
        _close_window(w)


def _click_option(widget, target) -> None:
    """Press/release a concrete popup row through QTest (real mouse route)."""
    idx = widget.findData(target)
    assert idx >= 0, (target, [widget.itemData(i) for i in range(widget.count())])
    view = widget.view()
    model = widget.model()
    mi = model.index(idx, 0)
    view.scrollTo(mi, QAbstractItemView.ScrollHint.PositionAtCenter)
    _pump(0.08)
    rect = view.visualRect(mi)
    vp = view.viewport()
    assert rect.isValid() and rect.height() > 0, rect
    point = QPoint(max(8, min(vp.width() // 3, vp.width() - 8)), rect.center().y())
    assert vp.rect().contains(point), (point, vp.rect().getRect(), rect.getRect())
    QTest.mouseMove(vp, point)
    _pump(0.025)
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    _pump(0.025)
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    _pump(0.15)


def _open_by_click(widget):
    QTest.mouseMove(widget, widget.rect().center())
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, widget.rect().center())
    _pump(0.16)
    view = widget.view()
    assert view.isVisible(), f"click did not open popup for {widget!r}"
    return view


def _popup_wheel(view, popup_window, dy=0, dx=0, pixel=(0, 0),
                 phase=Qt.ScrollPhase.NoScrollPhase) -> None:
    assert popup_window.isVisible()
    handle = popup_window.windowHandle()
    assert handle is not None
    vp = view.viewport()
    pos = QPointF(vp.mapTo(popup_window, vp.rect().center()))
    QTest.wheelEvent(handle, pos, QPoint(dx, dy), QPoint(*pixel), Qt.KeyboardModifier.NoModifier, phase)
    _pump(0.10)


def _assert_popup_state(widget, view, baseline, note: str) -> None:
    _same(widget, baseline, note)
    assert view.isVisible(), note + ": popup closed on wheel"
    assert view.currentIndex().row() == baseline[1], f"{note}: popup highlight moved {baseline[1]} -> {view.currentIndex().row()}"


def test_open_popup_wheel_only_browses_and_click_keyboard_still_commit():
    """Open popup: real wheel scrolls the list, never highlights/commits;
    ordinary closed combo after a real click remains wheel-safe; click, arrows
    and Enter/Escape keep their normal explicit behaviour."""
    _reset_config()
    i18n.set_language("zh")
    w = _make_window()
    try:
        # --- numeric popup with a genuinely scrollable 90-row list
        widget = w.sp_shot_days
        _bring(w, widget)
        widget.setValue(7)
        _pump(0.12)
        disk_before = _config_bytes()
        view = _open_by_click(widget)
        popup_window = view.window()
        bar = view.verticalScrollBar()
        baseline = _state(widget)
        assert baseline[1] == 6 and view.currentIndex().row() == 6
        assert bar.maximum() > bar.pageStep(), (bar.value(), bar.maximum(), bar.pageStep())
        start_bar = bar.value()
        for _ in range(4):
            _popup_wheel(view, popup_window, dy=-120)
            _assert_popup_state(widget, view, baseline, "numeric popup wheel down")
        low_bar = bar.value()
        assert low_bar > start_bar, f"popup list did not scroll down: {start_bar} -> {low_bar}"
        for _ in range(2):
            _popup_wheel(view, popup_window, dy=120)
            _assert_popup_state(widget, view, baseline, "numeric popup wheel up")
        assert bar.value() < low_bar, f"popup list did not scroll up: {low_bar} -> {bar.value()}"
        brow = bar.value()
        for dy in (-15, 15, -15, 15):
            _popup_wheel(view, popup_window, dy=dy)
            _assert_popup_state(widget, view, baseline, f"numeric popup fine wheel {dy}")
        for pix, phase in (((0, -30), Qt.ScrollPhase.ScrollUpdate), ((0, 30), Qt.ScrollPhase.ScrollUpdate),
                           ((0, -15), Qt.ScrollPhase.NoScrollPhase)):
            _popup_wheel(view, popup_window, pixel=pix, phase=phase)
            _assert_popup_state(widget, view, baseline, f"numeric popup pixel wheel {pix}")
        _popup_wheel(view, popup_window, dx=-120)
        _assert_popup_state(widget, view, baseline, "numeric popup horizontal wheel")
        assert _config_bytes() == disk_before, "popup wheel wrote temp config"
        # Escape cancels browsing without committing a different row.
        QTest.keyClick(view, Qt.Key.Key_Escape)
        _pump(0.15)
        assert not view.isVisible() and widget.value() == 7
        assert _config_bytes() == disk_before

        # Reopen, wheel-browse, then explicitly click row 15 -> only click commits.
        widget = w.sp_shot_days
        _bring(w, widget)
        view = _open_by_click(widget)
        popup_window = view.window()
        bar = view.verticalScrollBar()
        baseline = _state(widget)
        for _ in range(3):
            _popup_wheel(view, popup_window, dy=-120)
            _assert_popup_state(widget, view, baseline, "numeric popup browses before click")
        assert bar.value() > start_bar
        _click_option(widget, 15)
        assert widget.value() == 15 and widget.currentData() == 15
        assert not view.isVisible()
        assert config.load()["shots"]["keep_days"] == 15

        # --- ordinary QComboBox popup: stage "auto" stays highlighted/current
        stage = w.tr_stage
        _bring(w, stage)
        stage.setCurrentIndex(stage.findData("auto"))
        _pump(0.16)
        disk_before = _config_bytes()
        view = _open_by_click(stage)
        popup_window = view.window()
        baseline = _state(stage)
        assert baseline[2] == "auto" and view.currentIndex().row() == baseline[1]
        for dy, dx, pix, phase in ((-120, 0, (0, 0), Qt.ScrollPhase.NoScrollPhase),
                                   (-120, 0, (0, 0), Qt.ScrollPhase.NoScrollPhase),
                                   (120, 0, (0, 0), Qt.ScrollPhase.NoScrollPhase),
                                   (120, 0, (0, 0), Qt.ScrollPhase.NoScrollPhase),
                                   (-15, 0, (0, 0), Qt.ScrollPhase.NoScrollPhase),
                                   (15, 0, (0, 0), Qt.ScrollPhase.NoScrollPhase),
                                   (0, 0, (0, -30), Qt.ScrollPhase.ScrollUpdate),
                                   (0, 0, (0, 30), Qt.ScrollPhase.ScrollUpdate),
                                   (0, -120, (0, 0), Qt.ScrollPhase.NoScrollPhase)):
            _popup_wheel(view, popup_window, dy=dy, dx=dx, pixel=pix, phase=phase)
            _assert_popup_state(stage, view, baseline, "ordinary stage popup wheel")
            assert _config_bytes() == disk_before
        # Keyboard highlight is explicit; Enter is the commit, not the wheel.
        QTest.keyClick(view, Qt.Key.Key_Down)
        _pump(0.07)
        assert view.currentIndex().row() == baseline[1] + 1
        assert stage.currentData() == "auto" and _config_bytes() == disk_before
        QTest.keyClick(view, Qt.Key.Key_Return)
        _pump(0.16)
        assert not view.isVisible() and stage.currentData() == "二阶"

        # Mouse choose another row explicitly (temp config only).
        _open_by_click(stage)
        _click_option(stage, "四阶")
        assert stage.currentData() == "四阶" and not stage.view().isVisible()
        _pump(0.12)
        disk_after_click = _config_bytes()

        # Immediately after real clicks, the closed focused stage is inert to
        # all wheel resolutions, keeps focus, and the page still scrolls.
        for dy in (120, -120, 15, -15):
            assert _page_wheel(w, stage, dy, label="stage after real popup click")
            assert stage.currentData() == "四阶" and stage.hasFocus()
        _bring(w, stage)
        before = _state(stage)
        _send_real_wheel(stage, pixel=(0, -30), phase=Qt.ScrollPhase.ScrollUpdate)
        _same(stage, before, "stage after click pixel-only")
        _send_real_wheel(stage, dx=-120)
        _same(stage, before, "stage after click horizontal")
        assert _config_bytes() == disk_after_click, "wheel after click wrote config"

        # Closed-combo keyboard arrows remain normal (Down commits next row).
        idx_before = stage.currentIndex()
        assert stage.hasFocus()
        QTest.keyClick(stage, Qt.Key.Key_Down)
        _pump(0.14)
        assert stage.currentIndex() == idx_before + 1 and stage.currentData() == "五阶"
        QTest.keyClick(stage, Qt.Key.Key_Up)
        _pump(0.14)
        assert stage.currentIndex() == idx_before and stage.currentData() == "四阶"

        SAVED_EVIDENCE.append({"test": "popup_and_explicit", "numeric_popup_bar": [start_bar, low_bar, brow],
                               "numeric_commit_click": 15, "stage_keyboard_commit": "二阶",
                               "stage_click_commit": "四阶"})
        print("PASS popup: real wheel browses 90-row numeric list (bar moved both ways) while value/index/highlight/temp config stay fixed")
        print("PASS popup: ordinary stage list wheel±120/fine/pixel/horizontal unchanged; Escape cancels; Enter and click commit explicitly")
        print("PASS after real click: focused closed stage stays at clicked value under all wheel variants while page scrolls; closed arrows still work")
    finally:
        _close_window(w)


class _ReusableControlsPanel(QWidget):
    """Isolated real window with guarded reusable widgets + raw positive controls."""

    def __init__(self):
        super().__init__()
        self.resize(540, 420)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        outer.addWidget(area)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)
        lay.addSpacing(300)

        def label(text):
            lab = QLabel(text)
            lab.setFixedHeight(16)
            lay.addWidget(lab)

        label("safe spin")
        self.spin = WheelSafeSpinBox()
        self.spin.setRange(0, 100)
        self.spin.setValue(50)
        lay.addWidget(self.spin)
        label("safe double spin")
        self.double = WheelSafeDoubleSpinBox()
        self.double.setRange(0.0, 100.0)
        self.double.setDecimals(1)
        self.double.setSingleStep(0.5)
        self.double.setValue(50.0)
        lay.addWidget(self.double)
        label("safe time")
        self.time = WheelSafeTimeEdit()
        self.time.setTime(QTime(8, 0))
        lay.addWidget(self.time)
        label("safe date")
        self.date = WheelSafeDateEdit()
        self.date.setDate(QDate(2027, 1, 1))
        lay.addWidget(self.date)
        label("safe datetime")
        self.datetime = WheelSafeDateTimeEdit()
        self.datetime.setDateTime(QDateTime(QDate(2027, 1, 1), QTime(8, 0)))
        lay.addWidget(self.datetime)
        label("safe dial")
        self.dial = WheelSafeDial()
        self.dial.setRange(0, 100)
        self.dial.setValue(50)
        lay.addWidget(self.dial)
        label("safe font combo")
        self.font = WheelSafeFontComboBox()
        lay.addWidget(self.font)
        label("raw QComboBox positive control")
        self.raw_combo = QComboBox()
        for i in range(60):
            self.raw_combo.addItem(f"raw item {i}", i)
        self.raw_combo.setMaxVisibleItems(7)
        self.raw_combo.setCurrentIndex(5)
        lay.addWidget(self.raw_combo)
        label("raw QSlider positive control")
        self.raw_slider = QSlider(Qt.Orientation.Horizontal)
        self.raw_slider.setRange(0, 100)
        self.raw_slider.setValue(50)
        lay.addWidget(self.raw_slider)
        label("raw QSpinBox positive control")
        self.raw_spin = QSpinBox()
        self.raw_spin.setRange(0, 100)
        self.raw_spin.setValue(50)
        lay.addWidget(self.raw_spin)

        self.safe_controls = [
            ("spin", self.spin), ("double", self.double), ("time", self.time),
            ("date", self.date), ("datetime", self.datetime), ("dial", self.dial),
            ("font_combo", self.font), ("raw_combo", self.raw_combo),
            ("raw_slider", self.raw_slider), ("raw_spin", self.raw_spin),
        ]
        lay.addSpacing(900)
        area.setWidget(inner)
        self.area = area


def test_reusable_spin_date_time_dial_guards_and_raw_positive_controls():
    """No existing spin/date/time/dial in MainWindow, but reusable classes
    ignore wheel while normal keyboard/click stay; raw Qt controls prove the
    same real QTest wheel would otherwise change values and swallow page scroll."""
    _reset_config()
    panel = _ReusableControlsPanel()
    panel.show()
    _pump(0.30)
    try:
        safe_results = {}
        for label, widget in panel.safe_controls:
            _place_in_area(panel.area, widget)
            sb = panel.area.verticalScrollBar()
            assert widget.isVisible() and sb.maximum() > 0, label
            before = _state(widget)
            is_raw = label.startswith("raw_")
            if is_raw:
                # Positive control: unmodified Qt consumes the event, alters
                # its value and does not scroll the page.
                start_bar = sb.value()
                _send_real_wheel(widget, dy=-120)
                assert _state(widget) != before, f"{label}: raw positive control did not react to real wheel"
                assert sb.value() == start_bar, f"{label}: raw control unexpectedly let page scroll"
                safe_results[label] = {"raw_control_changed": True}
                continue

            # Unfocused: standard±120 and fine±15 propagate to QScrollArea.
            panel.area.setFocus(Qt.FocusReason.OtherFocusReason)
            _pump(0.04)
            assert not widget.hasFocus(), label
            for dy in (-120, 120, -15, 15):
                _place_in_area(panel.area, widget)
                before = _state(widget)
                old_bar = sb.value()
                _send_real_wheel(widget, dy=dy)
                _same(widget, before, f"{label} unfocused {dy=}")
                if dy < 0:
                    assert sb.value() > old_bar, f"{label}: page did not scroll down {old_bar}->{sb.value()}"
                else:
                    assert sb.value() < old_bar, f"{label}: page did not scroll up {old_bar}->{sb.value()}"
            for pix in ((0, -30), (0, 30)):
                _place_in_area(panel.area, widget)
                before = _state(widget)
                _send_real_wheel(widget, pixel=pix, phase=Qt.ScrollPhase.ScrollUpdate)
                _same(widget, before, f"{label} pixel {pix}")
            # Focused: still inert and still scrolls page.
            widget.setFocus(Qt.FocusReason.OtherFocusReason)
            _pump(0.06)
            assert widget.hasFocus(), label
            for dy in (-120, 120, -15, 15):
                _place_in_area(panel.area, widget)
                before = _state(widget)
                old_bar = sb.value()
                _send_real_wheel(widget, dy=dy)
                _same(widget, before, f"{label} focused {dy=}")
                assert widget.hasFocus(), label
                if dy < 0:
                    assert sb.value() > old_bar, f"{label}: focused page did not scroll down {old_bar}->{sb.value()}"
                else:
                    assert sb.value() < old_bar, f"{label}: focused page did not scroll up {old_bar}->{sb.value()}"
            safe_results[label] = {"wheel_safe": True}
            _pump(0.08)

        # Explicit non-wheel interaction still works on guarded numeric inputs.
        _place_in_area(panel.area, panel.spin)
        panel.spin.setFocus(Qt.FocusReason.OtherFocusReason)
        _pump(0.06)
        old = panel.spin.value()
        QTest.keyClick(panel.spin, Qt.Key.Key_Up)
        _pump(0.10)
        assert panel.spin.value() == old + 1, (old, panel.spin.value())
        QTest.keyClick(panel.spin, Qt.Key.Key_Down)
        _pump(0.10)
        assert panel.spin.value() == old

        assert len(safe_results) == 10
        SAVED_EVIDENCE.append({"test": "reusable_guard", "results": safe_results})
        print("PASS reusable guards: QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit, QDateTimeEdit, QDial, QFontComboBox = 7 classes wheel-safe focused/unfocused")
        print("PASS raw positive controls: stock QComboBox/QSlider/QSpinBox really changed on the same QWheelEvent and blocked page scroll")
        print("PASS reusable QSpinBox Up/Down keyboard still edits normally")
    finally:
        panel.close()
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _pump(0.05)


def _write_evidence() -> None:
    if not EVIDENCE:
        return
    os.makedirs(EVIDENCE, exist_ok=True)
    path = os.path.join(EVIDENCE, "native_wheel_guard_offline.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"scope": "default native Qt MainWindow + reusable guarded fixture; temp config only",
                   "qt": "PySide6", "records": SAVED_EVIDENCE}, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def main():
    i18n.set_language("zh")
    try:
        test_static_source_audit_has_no_raw_wheel_value_constructors()
        test_inventory_and_safe_default_stage_wheel()
        test_every_closed_control_ignores_wheel_and_page_scrolls()
        test_open_popup_wheel_only_browses_and_click_keyboard_still_commit()
        test_reusable_spin_date_time_dial_guards_and_raw_positive_controls()
    finally:
        i18n.set_language("auto")
        _write_evidence()
    APP.quit()
    print("test_gui_wheel_guard_offline OK (5 groups)")


if __name__ == "__main__":
    main()
