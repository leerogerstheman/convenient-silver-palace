# -*- coding: utf-8 -*-
"""Offscreen real-MainWindow regression for the native picture backdrop.

Run: python -X utf8 tools/test_native_backdrop_ui_offline.py
Every MainWindow is built with the project's default pure-native launch (no
SP_WEB_UI), against a TemporaryDirectory config and self-made synthetic
images only.  No real user config, screenshot, game process or network is used.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
for _name in ("SP_WEB_UI", "CSP_WEB_UI", "SP_UI_LANG"):
    os.environ.pop(_name, None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox,  # noqa: E402
                               QLabel, QLineEdit, QScrollArea, QSlider, QWidget)

from sc import config, i18n  # noqa: E402
from sc import ui_backdrop as ub  # noqa: E402

_SEED_TMP = tempfile.TemporaryDirectory(prefix="csp_native_backdrop_ui_seed_")
config.PATH = os.path.join(_SEED_TMP.name, "config.json")

from gui import qt_app, qt_theme  # noqa: E402
from gui.native_backdrop import NATIVE_CACHE_MAX_BYTES  # noqa: E402

CJK = re.compile(r"[\u4e00-\u9fff]")


def _pump(seconds: float = 0.05) -> None:
    app = QApplication.instance()
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def _wait_until(predicate, timeout: float = 8.0, msg: str = "condition") -> None:
    app = QApplication.instance()
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.005)
    app.processEvents()
    if predicate():
        return
    raise AssertionError("timed out waiting for " + msg)


def _wait_idle(w, timeout: float = 8.0) -> None:
    svc = w.native_backdrop
    _wait_until(lambda: not svc.is_loading(), timeout, "native backdrop decode")
    _pump(0.03)


def _make_synthetic(path: Path, size=(1600, 1000), *, vivid=True) -> Path:
    """Self-made multi-hue test image (no third-party/art content)."""
    w, h = size
    img = Image.new("RGB", (w, h), (28, 32, 40))
    d = ImageDraw.Draw(img)
    if vivid:
        # bright/dark/high-chroma quadrants with diagonal stripes: worst-case
        # for text legibility and easy to distinguish from the default theme.
        quads = [((0, 0, w // 2, h // 2), (232, 72, 60)),
                 ((w // 2, 0, w, h // 2), (242, 214, 72)),
                 ((0, h // 2, w // 2, h), (36, 164, 214)),
                 ((w // 2, h // 2, w, h), (232, 238, 242))]
        for box, col in quads:
            d.rectangle(box, fill=col)
        for i in range(0, w, 120):
            d.line([(i, 0), (i + 300, h)], fill=(24, 24, 32), width=14)
    else:
        for y in range(0, h, 4):
            v = int(255 * y / max(1, h - 1))
            d.rectangle((0, y, w, y + 3), fill=(v, v, v))
    img.save(path, format="PNG")
    img.close()
    return path


def _mean_luma(img) -> float:
    total = 0.0
    n = 0
    for y in range(0, img.height(), 12):
        for x in range(0, img.width(), 12):
            c = img.pixelColor(x, y)
            total += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
            n += 1
    return total / max(1, n)


def _diff_stats(a, b, step: int = 4):
    assert (a.width(), a.height()) == (b.width(), b.height())
    total = changed = 0
    sum_abs = 0.0
    max_diff = 0
    for y in range(0, a.height(), step):
        for x in range(0, a.width(), step):
            ca, cb = a.pixelColor(x, y), b.pixelColor(x, y)
            dr = abs(ca.red() - cb.red())
            dg = abs(ca.green() - cb.green())
            db = abs(ca.blue() - cb.blue())
            d = max(dr, dg, db)
            total += 1
            sum_abs += (dr + dg + db) / 3.0
            max_diff = max(max_diff, d)
            if d >= 2:
                changed += 1
    return {"total": total, "changed": changed, "fraction": changed / max(1, total),
            "mean_abs": sum_abs / max(1, total), "max": max_diff}


def _grab(w):
    QApplication.instance().processEvents()
    return w.grab().toImage()


class NativeBackdropUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        i18n.set_language("zh")
        self.addCleanup(i18n.set_language, "zh")
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_native_backdrop_ui_")
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self._old_path = config.PATH
        config.PATH = str(self.dir / "config.json")
        self.addCleanup(setattr, config, "PATH", self._old_path)

    # ------------------------------------------------------------ helpers
    def _write_cfg(self, ui_updates=None, raw_ui=None):
        p = Path(config.PATH)
        if p.exists():
            p.unlink()
        if raw_ui is not None:
            p.write_text(json.dumps({"ui": raw_ui}, ensure_ascii=False, indent=2), encoding="utf-8")
            return config.load()
        cfg = config.load()
        cfg["ui"]["preview_ms"] = 777
        if ui_updates:
            cfg["ui"].update(ui_updates)
        config.save(cfg)
        return config.load()

    def _close_window(self, w):
        try:
            for name in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w, name, None)
                if t is not None:
                    t.stop()
            svc = getattr(w, "native_backdrop", None)
            w.close()
            w.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            _pump(0.05)
        except Exception:
            pass

    def _new_window(self, *, fresh=True, ui_updates=None, language="zh", saved=True):
        i18n.set_language(language)
        if fresh:
            self._write_cfg(ui_updates=ui_updates)
        w = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        self.addCleanup(self._close_window, w)
        w.show()
        _pump(0.1)
        if saved:
            _wait_idle(w)
        return w

    @staticmethod
    def _panel(w):
        return w.native_appearance_panel

    @staticmethod
    def _disk_json():
        return json.loads(Path(config.PATH).read_text(encoding="utf-8"))

    def _commit_path(self, w, path: str):
        p = self._panel(w)
        p.path_edit.setText(path)
        p._on_path_committed()

    # ------------------------------------------------------------ tests
    def test_01_default_six_native_pages_have_panel_and_untouched_theme(self):
        w = self._new_window()
        self.assertEqual(w._web_pages, set(), "default must remain pure native")
        self.assertEqual(sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine")), [])
        self.assertEqual(w.stack.count(), 6)
        svc = w.native_backdrop
        self.assertFalse(svc.is_active())
        self.assertFalse(svc.is_loading())
        self.assertEqual(svc.mode(), "saved")
        self.assertIsNone(svc.last_error())
        self.assertFalse(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        p = self._panel(w)
        self.assertEqual(p.path_edit.text(), "")
        self.assertEqual((p.slider_background.value(), p.slider_panel.value(), p.slider_scrim.value()),
                         (90, 90, 45))
        self.assertEqual((p.combo_fit.currentData(), p.combo_position.currentData()), ("cover", "center"))
        self.assertEqual(p.badge_label.text(), "默认主题")
        self.assertEqual(p.status_label.text(), "未启用背景图片，界面保持当前原生主题。")
        self.assertTrue(p.error_label.isHidden())
        self.assertEqual(p.error_label.text(), "")
        self.assertFalse(p.btn_save.isEnabled(), "clean saved state has nothing to save")
        # All interactive controls are reachable, named and tooltipped in zh.
        widgets = [p.path_edit, p.btn_browse, p.btn_clear, p.btn_revert, p.btn_defaults, p.btn_save,
                   p.slider_background, p.slider_panel, p.slider_scrim, p.combo_fit, p.combo_position]
        for widget in widgets:
            self.assertTrue(widget.accessibleName().strip(), widget)
            self.assertTrue(widget.toolTip().strip(), widget)
            self.assertFalse(widget.isHidden(), widget)
        self.assertIn("绝对路径", p.path_edit.placeholderText())
        # Existing native window default painting still uses the old branch.
        img = _grab(w)
        self.assertEqual((img.width(), img.height()), (1300, 880))
        self.assertFalse(svc.is_active())
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)

    def test_02_browse_preview_is_live_visible_not_persisted_and_reuses_asset(self):
        w = self._new_window()
        p = self._panel(w)
        svc = w.native_backdrop
        before_bytes = Path(config.PATH).read_bytes()
        image = _make_synthetic(self.dir / "private family photo.png")
        base_dark = _grab(w)

        with mock.patch("gui.native_appearance.QFileDialog.getOpenFileName",
                        return_value=(str(image), "")):
            QTest.mouseClick(p.btn_browse, Qt.LeftButton)
        _wait_idle(w)
        _pump(0.12)
        # Browse populated the draft and triggered a real preview.
        self.assertEqual(p.path_edit.text(), str(image))
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "preview")
        rt = svc.visible_runtime()
        self.assertEqual((rt.filename, rt.width, rt.height, rt.source_width, rt.source_height, rt.source_format),
                         ("private family photo.png", 1600, 1000, 1600, 1000, "PNG"))
        self.assertEqual(svc.cache_info()["misses"], 1)
        self.assertEqual(svc.cache_info()["entries"], 1)
        # Preview is not persistence: cfg, disk and audit log stay untouched.
        self.assertEqual(w.cfg["ui"]["background_image"], "")
        self.assertEqual(Path(config.PATH).read_bytes(), before_bytes)
        log_text = "\n".join(str(item[2]) for item in list(w._log_buf))
        self.assertNotIn(str(image), log_text)
        self.assertNotIn("private family photo.png", log_text)
        self.assertNotIn(str(self.tmp.name), log_text)
        self.assertNotIn("data:image", log_text)
        # Window switched to active QSS and actual painted pixels changed.
        self.assertTrue(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.9))
        active_dark = _grab(w)
        stats = _diff_stats(base_dark, active_dark)
        self.assertGreater(stats["fraction"], 0.08, stats)
        self.assertGreater(stats["mean_abs"], 1.0, stats)
        self.assertGreaterEqual(stats["max"], 8, stats)
        self.assertIn("预览", p.status_label.text())
        self.assertEqual(p.badge_label.text(), "实时预览")
        self.assertEqual(p.error_label.text(), "")
        # An opacity slider change is live, needs no decode and reuses the QImage.
        first_asset = svc.visible_runtime().asset
        p.slider_background.setValue(45)
        _wait_until(lambda: svc.visible_settings()["background_opacity"] == 0.45, 2.0, "opacity preview")
        self.assertIs(svc.visible_runtime().asset, first_asset)
        self.assertEqual((svc.cache_info()["misses"], svc.is_loading()), (1, False))
        self.assertEqual(p.value_labels["background_opacity"].text(), "45%")
        mid_dark = _grab(w)
        self.assertGreater(_diff_stats(active_dark, mid_dark)["mean_abs"], 0.5)
        # Panel opacity changes the active window stylesheet only, still no decode.
        p.slider_panel.setValue(60)
        _wait_until(lambda: svc.visible_settings()["panel_opacity"] == 0.6, 2.0, "panel preview")
        _pump(0.08)
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.6))
        self.assertNotEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.9))
        self.assertIs(svc.visible_runtime().asset, first_asset)
        self.assertEqual(svc.cache_info()["misses"], 1)
        self.assertFalse(w._native_backdrop_style_on is False)
        # Still nothing written just by previewing.
        self.assertEqual(Path(config.PATH).read_bytes(), before_bytes)
        self.assertEqual(w.cfg["ui"]["background_image"], "")

    def test_03_theme_switch_and_resize_keep_picture_without_redecode(self):
        image = _make_synthetic(self.dir / "active.png")
        w = self._new_window(ui_updates={"background_image": str(image), "background_opacity": 0.9,
                                         "panel_opacity": 0.9, "scrim_opacity": 0.45,
                                         "background_fit": "cover", "background_position": "center"})
        svc = w.native_backdrop
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(svc.cache_info()["misses"], 1)
        asset = svc.visible_runtime().asset
        p = self._panel(w)
        self.assertEqual(p.badge_label.text(), "已应用")
        self.assertEqual(p.path_edit.text(), str(image))
        dark = _grab(w)
        self.assertEqual((dark.width(), dark.height()), (1300, 880))
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.9))
        self.assertTrue(w._native_backdrop_style_on)
        dark_luma = _mean_luma(dark)

        w._theme_controller.set_theme("light")
        _pump(0.15)
        self.assertEqual(w._native_theme, "light")
        self.assertTrue(svc.is_active())
        self.assertIs(svc.visible_runtime().asset, asset)
        self.assertTrue(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("light", 0.9))
        self.assertNotEqual(w.styleSheet(), qt_theme.LIGHT_QSS)
        light = _grab(w)
        light_luma = _mean_luma(light)
        self.assertGreater(light_luma, dark_luma + 40.0)
        stats = _diff_stats(dark, light)
        self.assertGreater(stats["fraction"], 0.5)
        self.assertEqual(p.badge_label.text(), "已应用")
        self.assertTrue(p.error_label.isHidden())

        for size in ((900, 600), (1600, 1000), (1300, 880)):
            with self.subTest(size=size):
                w.resize(*size)
                _pump(0.15)
                self.assertEqual((w.width(), w.height()), size)
                self.assertTrue(svc.is_active())
                self.assertIs(svc.visible_runtime().asset, asset)
                self.assertFalse(svc.is_loading())
                self.assertEqual(svc.cache_info()["misses"], 1)
                img = _grab(w)
                self.assertEqual((img.width(), img.height()), size)
                self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("light", 0.9))
        w._theme_controller.set_theme("dark")
        _pump(0.12)
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.9))
        self.assertEqual(w.cfg["ui"]["background_image"], str(image))

    def test_04_invalid_draft_paths_show_safe_error_and_keep_last_valid(self):
        w = self._new_window()
        p = self._panel(w)
        svc = w.native_backdrop
        good = _make_synthetic(self.dir / "good.png", (640, 400))
        self._commit_path(w, str(good))
        _wait_idle(w)
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.visible_runtime().filename, "good.png")
        last_valid = svc.visible_runtime()
        disk_before = Path(config.PATH).read_bytes()

        missing = self.dir / "missing photo.png"
        corrupt = self.dir / "broken.png"
        corrupt.write_bytes(b"\x89PNG\r\n\x1a\n" + b"not really a png")
        svg = self.dir / "vector.svg"
        svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
        cases = [(str(missing), "not_found", "找不到背景图片"),
                 (str(corrupt), "decode_failed", "损坏"),
                 (str(svg), "unsupported_format", "不支持的图片格式"),
                 ("https://example.com/pic.png", "not_local", "只支持本机图片"),
                 (str(self.dir), "not_file", "不是普通文件")]
        for path, code, message_part in cases:
            with self.subTest(code=code, path=path):
                self._commit_path(w, path)
                _wait_idle(w)
                _pump(0.03)
                self.assertTrue(svc.is_active())
                self.assertIs(svc.visible_runtime(), last_valid)
                self.assertEqual(svc.visible_image().width(), 640)
                self.assertEqual(svc.cache_info()["entries"], 1)
                last = svc.last_error()
                self.assertIsNotNone(last)
                self.assertEqual(last["code"], code)
                self.assertTrue(not p.error_label.isHidden())
                self.assertIn(message_part, p.error_label.text())
                self.assertNotIn(self.tmp.name, p.error_label.text())
                self.assertNotIn(str(self.dir), p.error_label.text())
                self.assertIn("预览失败", p.status_label.text())
                self.assertEqual(p.badge_label.text(), "预览失败")
                self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
                self.assertEqual(w.cfg["ui"]["background_image"], "")
        # Saving an invalid draft must not call config.save at all; visible and
        # controls roll back to the last saved runtime (empty/default theme).
        self.assertTrue(p.btn_save.isEnabled(), "error enables correcting via save attempt")
        with mock.patch.object(config, "save", wraps=config.save) as save_spy:
            QTest.mouseClick(p.btn_save, Qt.LeftButton)
            _pump(0.08)
        self.assertEqual(save_spy.call_count, 0)
        self.assertFalse(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(p.path_edit.text(), "")
        self.assertTrue(not p.error_label.isHidden())
        self.assertEqual(svc.last_error()["code"], "not_file")
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        # Typing a valid path clears the error and previews again.
        self._commit_path(w, str(good))
        _wait_idle(w)
        self.assertTrue(svc.is_active())
        self.assertTrue(p.error_label.isHidden())
        self.assertEqual(p.error_label.text(), "")
        self.assertEqual(p.badge_label.text(), "实时预览")
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)

    def test_05_save_persists_six_keys_neutral_logs_and_restart_restores(self):
        w = self._new_window()
        p = self._panel(w)
        svc = w.native_backdrop
        image = _make_synthetic(self.dir / "holiday.png", (1600, 1000))
        before = self._disk_json()
        before_bytes = Path(config.PATH).read_bytes()
        self._commit_path(w, str(image))
        _wait_idle(w)
        p.slider_background.setValue(80)
        p.slider_panel.setValue(75)
        p.slider_scrim.setValue(60)
        p.combo_fit.setCurrentIndex(p.combo_fit.findData("contain"))
        p.combo_position.setCurrentIndex(p.combo_position.findData("bottom"))
        expected = {"background_image": str(image), "background_opacity": 0.8, "panel_opacity": 0.75,
                    "scrim_opacity": 0.6, "background_fit": "contain", "background_position": "bottom"}
        _wait_until(lambda: svc.visible_settings() == expected and not svc.is_loading(), 3.0, "draft settings")
        _pump(0.15)
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "preview")
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.75))
        self.assertEqual(Path(config.PATH).read_bytes(), before_bytes)
        self.assertTrue(p.btn_save.isEnabled())
        self.assertEqual(p.value_labels["background_opacity"].text(), "80%")
        self.assertEqual(p.value_labels["panel_opacity"].text(), "75%")
        self.assertEqual(p.value_labels["scrim_opacity"].text(), "60%")

        QTest.mouseClick(p.btn_save, Qt.LeftButton)
        _wait_until(lambda: svc.mode() == "saved" and not p.btn_save.isEnabled(), 3.0, "saved mode")
        _pump(0.1)
        self.assertEqual(svc.mode(), "saved")
        self.assertTrue(svc.is_active())
        self.assertIsNone(svc.last_error())
        self.assertEqual(svc.visible_settings(), expected)
        expected_disk = json.loads(json.dumps(before))
        expected_disk["ui"].update(expected)
        self.assertEqual(self._disk_json(), expected_disk)
        self.assertEqual(w.cfg["ui"]["background_image"], str(image))
        self.assertEqual(w.cfg["ui"]["preview_ms"], 777)
        self.assertEqual(p.badge_label.text(), "已应用")
        self.assertEqual(p.status_label.text(), "外观已保存并应用。")
        self.assertTrue(p.error_label.isHidden())
        self.assertTrue(p.btn_revert.isEnabled())
        self.assertFalse(p.btn_save.isEnabled())
        # Only a neutral audit line is added; no path, basename, data URL, or bytes.
        log_text = "\n".join(str(item[2]) for item in list(w._log_buf))
        self.assertIn("界面外观设置已保存并应用。", log_text)
        self.assertNotIn(str(image), log_text)
        self.assertNotIn("holiday.png", log_text)
        self.assertNotIn(self.tmp.name, log_text)
        self.assertNotIn("data:image", log_text)
        self.assertNotIn("base64", log_text)

        # Simulate app restart: a fresh default-native MainWindow reads cfg.
        w2 = self._new_window(fresh=False)
        p2 = self._panel(w2)
        self.assertTrue(w2.native_backdrop.is_active())
        self.assertEqual(w2.native_backdrop.mode(), "saved")
        self.assertEqual(w2.native_backdrop.visible_settings(), expected)
        self.assertEqual(p2.path_edit.text(), str(image))
        self.assertEqual((p2.slider_background.value(), p2.slider_panel.value(), p2.slider_scrim.value()),
                         (80, 75, 60))
        self.assertEqual((p2.combo_fit.currentData(), p2.combo_position.currentData()), ("contain", "bottom"))
        self.assertEqual(p2.badge_label.text(), "已应用")
        self.assertEqual(w2.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.75))
        self.assertEqual(Path(config.PATH).read_bytes(), Path(config.PATH).read_bytes())
        self.assertEqual(self._disk_json(), expected_disk)

    def test_06_clear_revert_defaults_and_saved_clear(self):
        image = _make_synthetic(self.dir / "saved.png", (1400, 900))
        saved = {"background_image": str(image), "background_opacity": 0.8, "panel_opacity": 0.6,
                 "scrim_opacity": 0.3, "background_fit": "contain", "background_position": "bottom"}
        w = self._new_window(ui_updates=saved)
        p = self._panel(w)
        svc = w.native_backdrop
        self.assertTrue(svc.is_active())
        saved_rt = svc.visible_runtime()
        disk_before = Path(config.PATH).read_bytes()
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.6))

        # Clear only edits the draft and previews the untouched default theme.
        QTest.mouseClick(p.btn_clear, Qt.LeftButton)
        _wait_idle(w); _pump(0.08)
        self.assertFalse(svc.is_active())
        self.assertEqual(svc.mode(), "preview")
        self.assertEqual(svc.visible_settings()["background_image"], "")
        self.assertEqual(p.path_edit.text(), "")
        self.assertFalse(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        self.assertTrue(p.btn_save.isEnabled())
        cleared_grab = _grab(w)

        # Revert drops the draft and restores saved picture + active QSS.
        QTest.mouseClick(p.btn_revert, Qt.LeftButton)
        _pump(0.08)
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertIs(svc.visible_runtime(), saved_rt)
        self.assertEqual(p.path_edit.text(), str(image))
        self.assertEqual((p.slider_panel.value(), p.slider_scrim.value()), (60, 30))
        self.assertTrue(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.6))
        self.assertEqual(p.status_label.text(), "已还原为上次保存的外观。")
        self.assertTrue(p.error_label.isHidden())
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        self.assertGreater(_diff_stats(cleared_grab, _grab(w))["mean_abs"], 0.5)

        # Fill defaults previews default values (still unsaved).
        QTest.mouseClick(p.btn_defaults, Qt.LeftButton)
        _wait_until(lambda: svc.mode() == "preview" and not svc.is_active(), 2.0, "default preview")
        _pump(0.08)
        self.assertEqual(svc.visible_settings(), dict(ub.BACKDROP_DEFAULTS))
        self.assertEqual(p.path_edit.text(), "")
        self.assertEqual((p.slider_background.value(), p.slider_panel.value(), p.slider_scrim.value()),
                         (90, 90, 45))
        self.assertEqual((p.combo_fit.currentData(), p.combo_position.currentData()), ("cover", "center"))
        self.assertEqual(p.status_label.text(), "已填入默认值，保存后才会生效。")
        self.assertEqual(p.badge_label.text(), "默认主题")
        self.assertFalse(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)

        # Revert again, then clear + save persists only the cleared path with
        # the previous saved numeric values; other config keys are retained.
        QTest.mouseClick(p.btn_revert, Qt.LeftButton)
        _pump(0.08)
        self.assertIs(svc.visible_runtime(), saved_rt)
        QTest.mouseClick(p.btn_clear, Qt.LeftButton)
        _wait_idle(w); _pump(0.05)
        self.assertTrue(p.btn_save.isEnabled())
        QTest.mouseClick(p.btn_save, Qt.LeftButton)
        _wait_until(lambda: svc.mode() == "saved" and not p.btn_save.isEnabled(), 2.0, "cleared save")
        _pump(0.08)
        self.assertFalse(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertIsNone(svc.last_error())
        expected = dict(saved, background_image="")
        self.assertEqual(svc.saved_runtime().settings, expected)
        disk = self._disk_json()
        self.assertEqual(disk["ui"]["background_image"], "")
        for k in ("background_opacity", "panel_opacity", "scrim_opacity", "background_fit", "background_position"):
            self.assertEqual(disk["ui"][k], saved[k])
        self.assertEqual(disk["ui"]["preview_ms"], 777)
        self.assertFalse(w._native_backdrop_style_on)
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(p.badge_label.text(), "默认主题")
        self.assertIn("外观已保存并应用。", p.status_label.text())
        self.assertFalse(p.btn_save.isEnabled())
        # Restart after saved clear stays inactive default.
        w2 = self._new_window(fresh=False)
        self.assertFalse(w2.native_backdrop.is_active())
        self.assertEqual(w2.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(self._panel(w2).path_edit.text(), "")

    def test_07_save_disk_failure_rolls_back_visible_controls_and_config(self):
        a = _make_synthetic(self.dir / "saved_a.png", (1000, 640))
        b = _make_synthetic(self.dir / "draft_b.png", (1000, 640))
        saved = {"background_image": str(a), "background_opacity": 0.9, "panel_opacity": 0.8,
                 "scrim_opacity": 0.5, "background_fit": "cover", "background_position": "top"}
        w = self._new_window(ui_updates=saved)
        p = self._panel(w)
        svc = w.native_backdrop
        self.assertTrue(svc.is_active())
        saved_rt = svc.visible_runtime()
        disk_before = Path(config.PATH).read_bytes()
        cfg_ui_before = json.loads(json.dumps(w.cfg["ui"]))
        self._commit_path(w, str(b))
        _wait_idle(w)
        self.assertEqual(svc.visible_runtime().filename, "draft_b.png")
        self.assertEqual(svc.mode(), "preview")
        self.assertTrue(p.btn_save.isEnabled())
        logs_before = [m for _lvl, _ts, m in list(w._log_buf)]
        with mock.patch.object(config, "save", side_effect=OSError("simulated disk full")):
            QTest.mouseClick(p.btn_save, Qt.LeftButton)
            _pump(0.12)
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        self.assertEqual(w.cfg["ui"], cfg_ui_before)
        self.assertEqual(w.cfg["ui"]["background_image"], str(a))
        # Visible picture rolled back to saved A, not the failed draft B.
        self.assertTrue(svc.is_active())
        self.assertIs(svc.visible_runtime(), saved_rt)
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(svc.visible_runtime().filename, "saved_a.png")
        self.assertEqual(svc.visible_settings(), ub.normalize_loaded(saved))
        self.assertEqual(svc.last_error()["code"], "persist_failed")
        self.assertEqual(w.styleSheet(), qt_theme.qss_for_native_backdrop("dark", 0.8))
        # Controls also return to saved values and show a visible error.
        self.assertEqual(p.path_edit.text(), str(a))
        self.assertEqual(p.badge_label.text(), "保存失败")
        self.assertIn("保存失败", p.status_label.text())
        self.assertTrue(not p.error_label.isHidden())
        self.assertIn("外观设置保存失败", p.error_label.text())
        self.assertNotIn(self.tmp.name, p.error_label.text())
        self.assertNotIn(str(a), p.error_label.text())
        self.assertIn("上次保存", p.error_label.text())
        self.assertTrue(p.btn_save.isEnabled(), "saved-error state can retry")
        self.assertTrue(p.btn_revert.isEnabled())
        logs_after = [m for _lvl, _ts, m in list(w._log_buf)]
        self.assertEqual(logs_after, logs_before, "failed save must not emit the success audit line")
        self.assertFalse(any("保存并应用" in m and "界面外观" in m for m in logs_after))

    def test_08_english_ui_and_accessibility_names(self):
        w = self._new_window(language="en")
        p = self._panel(w)
        self.assertEqual(p.badge_label.text(), "Default theme")
        self.assertEqual(p.status_label.text(),
                         "No backdrop image is active; the interface keeps the current native theme.")
        self.assertEqual(p.path_edit.placeholderText(),
                         "Paste an absolute path to a local image, e.g. D:\\Pictures\\background.png")
        self.assertEqual(p.btn_browse.text(), "Browse…")
        self.assertEqual(p.btn_clear.text(), "Clear image")
        self.assertEqual(p.btn_revert.text(), "Revert to saved")
        self.assertEqual(p.btn_defaults.text(), "Insert defaults")
        self.assertEqual(p.btn_save.text(), "Save appearance")
        self.assertEqual([p.combo_fit.itemText(i) for i in range(p.combo_fit.count())],
                         ["Fill the window (cover)", "Show the whole image (contain)"])
        self.assertEqual([p.combo_position.itemText(i) for i in range(p.combo_position.count())],
                         ["Center", "Top", "Bottom", "Left", "Right"])
        labels = [x.text() for x in p.findChildren(QLabel)]
        for expected in ("Interface appearance", "Local image", "Backdrop image opacity",
                         "Panel / card opacity", "Theme scrim strength", "Placement", "Anchor"):
            self.assertIn(expected, labels)
        # No leftover Chinese static text/tooltips/placeholders/items in English mode.
        leftovers = []
        for widget in [p] + p.findChildren(QWidget):
            if isinstance(widget, (QLabel, QAbstractButton)):
                text = widget.text()
                if CJK.search(text):
                    leftovers.append(text)
            if hasattr(widget, "toolTip") and CJK.search(widget.toolTip()):
                leftovers.append(widget.toolTip())
            if isinstance(widget, QLineEdit) and CJK.search(widget.placeholderText()):
                leftovers.append(widget.placeholderText())
            if isinstance(widget, QComboBox):
                for i in range(widget.count()):
                    if CJK.search(widget.itemText(i)):
                        leftovers.append(widget.itemText(i))
        self.assertEqual(leftovers, [])
        for widget in (p.path_edit, p.btn_browse, p.btn_clear, p.btn_revert, p.btn_defaults, p.btn_save,
                       p.slider_background, p.slider_panel, p.slider_scrim, p.combo_fit, p.combo_position):
            self.assertTrue(widget.accessibleName().strip(), widget)
            self.assertFalse(CJK.search(widget.accessibleName()), widget.accessibleName())
            self.assertTrue(widget.toolTip().strip(), widget)
            self.assertFalse(CJK.search(widget.toolTip()), widget.toolTip())
        # An English error is localized and keeps the safe basename only.
        p.path_edit.setText(str(self.dir / "missing_en.png"))
        p._on_path_committed()
        _pump(0.08)
        self.assertEqual(p.badge_label.text(), "Preview failed")
        self.assertIn("Background image not found", p.error_label.text())
        self.assertNotIn(str(self.dir), p.error_label.text())
        self.assertFalse(CJK.search(p.status_label.text()))
        self.assertFalse(CJK.search(p.error_label.text()))
        self.assertFalse(CJK.search(p.meta_label.text()))

    def test_09_panel_reachable_no_overlap_at_default_and_min_size(self):
        w = self._new_window()
        p = self._panel(w)
        w.nav_btns[5].click()
        _pump(0.12)
        self.assertEqual(w.stack.currentIndex(), 5)
        self.assertTrue(w.stack.isVisible())
        self.assertTrue(p.isVisible())
        area = w.stack.currentWidget()
        self.assertIsInstance(area, QScrollArea)
        for size in ((1300, 880), (900, 600)):
            with self.subTest(size=size):
                w.resize(*size)
                _pump(0.15)
                area.ensureWidgetVisible(p.btn_save)
                _pump(0.1)
                self.assertGreater(p.width(), 0)
                for widget in (p.path_edit, p.btn_browse, p.btn_clear, p.btn_revert, p.btn_defaults, p.btn_save,
                               p.slider_background, p.slider_panel, p.slider_scrim, p.combo_fit, p.combo_position):
                    self.assertFalse(widget.isHidden(), widget)
                    self.assertGreater(widget.width(), 0, widget)
                    self.assertGreater(widget.height(), 0, widget)
                # Key action buttons stay fully inside the panel width and on
                # screen (scrollable), with no horizontal clipping/overlap.
                for btn in (p.btn_revert, p.btn_defaults, p.btn_save):
                    pos = btn.mapTo(p, QPoint(0, 0))
                    self.assertGreaterEqual(pos.x(), 0, btn.text())
                    self.assertLessEqual(pos.x() + btn.width(), p.width(), btn.text())
                buttons = sorted([p.btn_revert, p.btn_defaults, p.btn_save], key=lambda b: b.x())
                for left, right in zip(buttons, buttons[1:]):
                    self.assertLessEqual(left.x() + left.width(), right.x())
                save_pos = p.btn_save.mapTo(area.viewport(), QPoint(0, 0))
                self.assertGreaterEqual(save_pos.y(), 0)
                self.assertLessEqual(save_pos.y() + p.btn_save.height(), area.viewport().height())
                self.assertFalse(p.btn_save.visibleRegion().isEmpty())
                # Sliders and combo values remain intact after scrolling/resizing.
                self.assertEqual((p.slider_background.value(), p.slider_panel.value(), p.slider_scrim.value()),
                                 (90, 90, 45))
                self.assertEqual((p.combo_fit.currentData(), p.combo_position.currentData()), ("cover", "center"))

    def test_10_native_backdrop_qss_contract_endpoints_gamma_and_chrome_floor(self):
        for theme in ("dark", "light"):
            base = qt_theme.qss_for(theme)
            q = qt_theme.qss_for_native_backdrop(theme, 0.9)
            self.assertTrue(q.startswith(base))
            self.assertNotEqual(q, base)
            for marker in ("native custom picture backdrop", "QFrame#Sidebar", "QFrame#Card",
                           "QWidget#NativeTitleBar", 'QLabel[nativeBackdropFooter="true"]'):
                self.assertIn(marker, q)
            tok = qt_theme.BACKDROP_THEME[theme]
            eff = qt_theme.native_panel_alpha(0.9)
            self.assertAlmostEqual(eff, 0.9 ** 2.2, places=12)
            self.assertLess(eff, 0.9)
            self.assertIn("rgba(%d, %d, %d, %.4f)" % (tok["sidebar"] + (eff,)), q)
            self.assertIn("rgba(%d, %d, %d, %.4f)" % (tok["card"] + (eff,)), q)
            floor = qt_theme.BACKDROP_CHROME_FLOOR[theme]
            self.assertIn("%.4f" % max(0.9, floor), q)
            # Endpoints exact; monotonic; invalid input falls to default mapping.
            self.assertEqual(qt_theme.native_panel_alpha(0.0), 0.0)
            self.assertEqual(qt_theme.native_panel_alpha(1.0), 1.0)
            vals = [qt_theme.native_panel_alpha(v / 10.0) for v in range(11)]
            self.assertEqual(vals, sorted(vals))
            self.assertEqual(qt_theme.native_panel_alpha(float("nan")), 0.9 ** 2.2)
            self.assertEqual(qt_theme.native_panel_alpha("bad"), 0.9 ** 2.2)
            # Chrome floor keeps title/footer surfaces legible even at panel 0.
            low = qt_theme.qss_for_native_backdrop(theme, 0.0)
            self.assertIn("%.4f" % floor, low)
            self.assertIn("rgba(%d, %d, %d, 0.0000)" % tok["card"], low)
            # At panel=1 cards are fully opaque (exact endpoint).
            full = qt_theme.qss_for_native_backdrop(theme, 1.0)
            self.assertIn("rgba(%d, %d, %d, 1.0000)" % tok["card"], full)
        self.assertEqual(qt_theme.qss_for("dark"), qt_theme.DARK_QSS)
        self.assertEqual(qt_theme.qss_for("light"), qt_theme.LIGHT_QSS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
