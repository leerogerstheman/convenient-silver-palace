"""Offline regression for the always-visible native day/night theme entry.

User-confirmed incident 2026-12-27: the shipped v1.1.0 default is pure native
Qt Widgets, but the only theme buttons were injected into the optional HTML
pages.  This suite drives the real default ``MainWindow`` widget tree with
offscreen QTest mouse/keyboard events and a temporary ``config.json`` only.
It never reads the user's config, touches the game/running v1.1.0, or imports
QtWebEngine.
"""
from __future__ import annotations

import copy
import json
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
os.environ.pop("SP_UI_LANG", None)
os.environ.pop("SP_WEB_UI", None)
os.environ.pop("CSP_WEB_UI", None)
os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_native_theme_entry_")
config.PATH = os.path.join(TMP.name, "config.json")

from gui import qt_app, qt_theme  # noqa: E402
from gui.web_theme import ThemeBridge  # noqa: E402

_MISSING = object()
CJK = re.compile(r"[\u4e00-\u9fff]")


def _pump(app, seconds=0.08):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def _lum(hexv: str) -> float:
    h = hexv.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def f(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2])


def _contrast(a: str, b: str) -> float:
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _blend(fg: str, alpha: float, bg: str) -> str:
    f = [int(fg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(bg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(round(alpha * x + (1 - alpha) * y)
                                    for x, y in zip(f, b))


def _mean_luma(img) -> float:
    total = 0.0
    n = 0
    for y in range(0, img.height(), 24):
        for x in range(0, img.width(), 24):
            c = img.pixelColor(x, y)
            total += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
            n += 1
    return total / max(1, n)


def _read_bytes() -> bytes:
    return Path(config.PATH).read_bytes()


def _read_json() -> dict:
    return json.loads(Path(config.PATH).read_text(encoding="utf-8"))


class NativeThemeEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("zh")
        cls.app = QApplication.instance() or QApplication([])
        cls.base_palette = QPalette(cls.app.palette())
        cls.base_window = cls.base_palette.color(QPalette.ColorRole.Window)

    @classmethod
    def tearDownClass(cls):
        try:
            qt_theme.apply_app_theme(cls.app, "dark")
            cls.app.setPalette(cls.base_palette)
        except Exception:
            pass
        i18n.set_language("zh")

    def setUp(self):
        i18n.set_language("zh")
        self.addCleanup(i18n.set_language, "zh")

    # ------------------------------------------------------------ helpers
    def _write_cfg(self, theme="dark", extra_ui=None):
        if os.path.exists(config.PATH):
            os.remove(config.PATH)
        cfg = config.load()
        ui = cfg.setdefault("ui", {})
        if theme is _MISSING:
            ui.pop("theme", None)
        else:
            ui["theme"] = theme
        if extra_ui:
            ui.update(extra_ui)
        config.save(cfg)
        return cfg

    def _close_window(self, w):
        try:
            for name in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w, name, None)
                if t is not None:
                    t.stop()
            w.close()
            w.deleteLater()
            # Offscreen unittest has no exec() loop to drain DeferredDelete;
            # without this, closed windows accumulate and every later
            # app.setStyleSheet() re-polishes all of them.
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            _pump(self.app, 0.04)
        except Exception:
            pass

    def _make_window(self, theme="dark", extra_ui=None):
        self._write_cfg(theme, extra_ui)
        w = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        self.addCleanup(self._close_window, w)
        w.show()
        _pump(self.app, 0.1)
        return w

    def _switches(self, w):
        title = w._titlebar.theme_switch
        settings = w.settings_theme_switch
        self.assertIsInstance(title, qt_app.ThemeSwitch)
        self.assertIsInstance(settings, qt_app.ThemeSwitch)
        return title, settings

    def _assert_checked(self, sw, theme, msg="", error_hidden=True):
        for name, btn in sw.buttons().items():
            self.assertEqual(btn.isChecked(), name == theme,
                             "%s %s checked=%s expected theme=%s" % (msg, name, btn.isChecked(), theme))
        if error_hidden:
            self.assertTrue(sw.error.isHidden(), "%s unexpected error: %r" % (msg, sw.error.text()))
            self.assertEqual(sw.error.text(), "")

    def _rect(self, widget, relative_to):
        tl = widget.mapTo(relative_to, QPoint(0, 0))
        return (tl.x(), tl.y(), widget.width(), widget.height())

    def _assert_rect_inside(self, widget, container, msg):
        self.assertTrue(widget.isVisible(), msg + " not visible")
        self.assertGreater(widget.width(), 0, msg + " zero width")
        self.assertGreater(widget.height(), 0, msg + " zero height")
        x, y, ww, hh = self._rect(widget, container)
        self.assertGreaterEqual(x, 0, "%s x=%d" % (msg, x))
        self.assertGreaterEqual(y, 0, "%s y=%d" % (msg, y))
        self.assertLessEqual(x + ww, container.width(), "%s right=%d container=%d" % (msg, x + ww, container.width()))
        self.assertLessEqual(y + hh, container.height(), "%s bottom=%d container=%d" % (msg, y + hh, container.height()))

    def _assert_titlebar_layout(self, w, msg=""):
        bar = w._titlebar
        sw = bar.theme_switch
        self._assert_rect_inside(sw, bar, msg + " title switch vs titlebar")
        self._assert_rect_inside(bar.title, bar, msg + " title label")
        caption = sw.caption
        self.assertIsNotNone(caption)
        self.assertTrue(caption.isVisible(), msg + " caption hidden")
        self._assert_rect_inside(caption, bar, msg + " caption")
        # The always-visible entry must not collide with the app title or the
        # three window-control buttons, at default/minimum size or with an error.
        tx, _ty, tw, _th = self._rect(bar.title, bar)
        sx, _sy, swd, _sh = self._rect(sw, bar)
        self.assertGreater(sx, tx + tw, "%s theme switch overlaps title: switch x=%d title right=%d" % (msg, sx, tx + tw))
        controls = [b for b in bar.findChildren(QPushButton) if b not in sw.buttons().values()]
        self.assertGreaterEqual(len(controls), 3, msg + " window controls missing")
        ctl_left = min(self._rect(b, bar)[0] for b in controls)
        self.assertLessEqual(sx + swd, ctl_left, "%s theme switch overlaps window controls: right=%d controls left=%d" % (msg, sx + swd, ctl_left))
        for name, btn in sw.buttons().items():
            self._assert_rect_inside(btn, bar, "%s title %s button" % (msg, name))
            self.assertGreaterEqual(btn.width(), 72, "%s title %s too narrow" % (msg, name))
            self.assertGreaterEqual(btn.height(), 26, "%s title %s too short" % (msg, name))
            self.assertFalse(btn.visibleRegion().isEmpty(), "%s title %s clipped region" % (msg, name))
            center = btn.mapTo(w, btn.rect().center())
            self.assertIs(w.childAt(center), btn, "%s title %s button not topmost at its center" % (msg, name))

    # -------------------------------------------------------------- tests
    def test_initial_state_matches_saved_theme_for_both_entries(self):
        # saved dark / saved light / old config without key / invalid value.
        for raw, expected in (("dark", "dark"), ("light", "light"),
                              (_MISSING, "dark"), ("sepia", "dark")):
            with self.subTest(saved=raw if raw is not _MISSING else "<missing>"):
                w = self._make_window(raw)
                before_disk = _read_bytes()
                title, settings = self._switches(w)
                self.assertEqual(w._theme_controller.current(), expected)
                self.assertEqual(w._native_theme, expected)
                self.assertEqual(self.app.styleSheet(), qt_theme.qss_for(expected))
                self.assertIs(title._controller, w._theme_controller)
                self.assertIs(settings._controller, w._theme_controller)
                self._assert_checked(title, expected, "title")
                self._assert_checked(settings, expected, "settings")
                # Constructing the window must not normalize/rewrite the file.
                self.assertEqual(_read_bytes(), before_disk)
                if raw is _MISSING:
                    self.assertNotIn("theme", _read_json()["ui"])
                elif raw == "sepia":
                    self.assertEqual(_read_json()["ui"]["theme"], "sepia")
                if raw in ("dark", "light"):
                    self.assertEqual(w.cfg["ui"]["theme"], expected)
        # Default native boot never pulled in any WebEngine module.
        self.assertEqual(sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine")), [])

    def test_titlebar_click_switches_immediately_and_persists_only_ui_theme(self):
        w = self._make_window("dark", extra_ui={"preview_ms": 777, "language": "auto"})
        title, settings = self._switches(w)
        self.assertEqual(w._web_pages, set(), "default must be pure native")
        self.assertEqual(w.stack.count(), 6)
        self.assertEqual(self.app.styleSheet(), qt_theme.DARK_QSS)
        before = _read_json()
        self.assertEqual(before["ui"]["theme"], "dark")
        dark_luma = _mean_luma(w.grab().toImage())

        QTest.mouseClick(title.btn_light, Qt.LeftButton)
        # Immediate: no restart, no waiting for a timer or WebEngine.
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name().lower(), "#f4f1e9")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.WindowText).name().lower(), "#20252d")
        self.assertEqual(w._native_titlebar.get("theme"), "light")
        for card in w.findChildren(qt_app.StatCard):
            self.assertEqual(card._theme, "light")
        for panel in w.findChildren(qt_app.StatusPanel):
            self.assertEqual(panel._theme, "light")
        self._assert_checked(title, "light", "title after titlebar click")
        self._assert_checked(settings, "light", "settings after titlebar click")

        expected = copy.deepcopy(before)
        expected["ui"]["theme"] = "light"
        self.assertEqual(_read_json(), expected, "only ui.theme may change on disk")
        self.assertEqual(w.cfg["ui"]["theme"], "light")
        self.assertEqual(w.cfg["ui"]["preview_ms"], 777)
        _pump(self.app, 0.12)
        light_luma = _mean_luma(w.grab().toImage())
        self.assertGreater(light_luma, 150.0)
        self.assertGreater(light_luma, dark_luma + 40.0)

    def test_settings_page_top_card_clicks_light_to_dark(self):
        w = self._make_window("light")
        title, settings = self._switches(w)
        self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
        w.nav_btns[5].click()
        _pump(self.app, 0.1)
        self.assertEqual(w.stack.currentIndex(), 5)
        self.assertTrue(w.stack.isVisible())
        self.assertTrue(settings.isVisible())
        card = settings.parentWidget()
        card_texts = [lbl.text() for lbl in card.findChildren(QLabel)]
        self.assertIn("外观主题", card_texts)
        self.assertTrue(any("立即切换" in t and "自动保存" in t for t in card_texts), card_texts)
        self.assertLess(self._rect(settings, w)[1], self._rect(w.chk_min, w)[1],
                        "theme card must be the first, prominent Settings group")
        before = _read_json()
        self.assertEqual(before["ui"]["theme"], "light")

        QTest.mouseClick(settings.btn_dark, Qt.LeftButton)
        self.assertEqual(w._theme_controller.current(), "dark")
        self.assertEqual(w._native_theme, "dark")
        self.assertEqual(self.app.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window), self.base_window)
        self.assertEqual(w._native_titlebar.get("theme"), "dark")
        for card_w in w.findChildren(qt_app.StatCard):
            self.assertEqual(card_w._theme, "dark")
        for panel in w.findChildren(qt_app.StatusPanel):
            self.assertEqual(panel._theme, "dark")
        self._assert_checked(title, "dark", "title after settings click")
        self._assert_checked(settings, "dark", "settings after settings click")
        expected = copy.deepcopy(before)
        expected["ui"]["theme"] = "dark"
        self.assertEqual(_read_json(), expected)
        self.assertEqual(w.cfg["ui"]["theme"], "dark")

    def test_shared_controller_and_bridge_keep_both_controls_synchronized(self):
        w = self._make_window("dark")
        title, settings = self._switches(w)
        seen = []
        bridge = ThemeBridge(w._theme_controller)
        bridge.themeChanged.connect(seen.append)
        self.assertIs(title._controller, settings._controller)
        self.assertIs(title._controller, w._theme_controller)

        self.assertEqual(bridge.set_theme("light"), {"ok": True, "theme": "light"})
        self.assertEqual(seen, ["light"])
        self.assertEqual(bridge.get_theme(), {"ok": True, "theme": "light", "themes": ["dark", "light"]})
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
        self._assert_checked(title, "light", "title after bridge")
        self._assert_checked(settings, "light", "settings after bridge")
        self.assertEqual(_read_json()["ui"]["theme"], "light")

        self.assertEqual(w._theme_controller.set_theme("dark"), {"ok": True, "theme": "dark"})
        self.assertEqual(seen, ["light", "dark"])
        self._assert_checked(title, "dark", "title after controller")
        self._assert_checked(settings, "dark", "settings after controller")
        self.assertEqual(_read_json()["ui"]["theme"], "dark")

        # An invalid foreign call must not move either control or touch disk.
        before = _read_bytes()
        self.assertEqual(bridge.set_theme("neon"), {"ok": False, "error": {"code": "invalid_argument"}})
        self.assertEqual(w._theme_controller.current(), "dark")
        self.assertEqual(_read_bytes(), before)
        self._assert_checked(title, "dark", "title after invalid bridge call")
        self._assert_checked(settings, "dark", "settings after invalid bridge call")

    def test_repeated_and_rapid_clicks_stay_consistent(self):
        w = self._make_window("dark")
        w.nav_btns[5].click()
        _pump(self.app, 0.08)
        title, settings = self._switches(w)
        current = "dark"
        for i in range(31):
            target = "light" if current == "dark" else "dark"
            source = title if i % 2 == 0 else settings
            QTest.mouseClick(source.buttons()[target], Qt.LeftButton)
            current = target
            self.assertEqual(w._theme_controller.current(), current, "click %d" % i)
            self.assertEqual(w._native_theme, current, "click %d" % i)
            for name, btn in title.buttons().items():
                self.assertEqual(btn.isChecked(), name == current, "click %d title %s" % (i, name))
            for name, btn in settings.buttons().items():
                self.assertEqual(btn.isChecked(), name == current, "click %d settings %s" % (i, name))
        _pump(self.app, 0.08)
        self.assertEqual(current, "light")
        self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
        self.assertEqual(_read_json()["ui"]["theme"], "light")
        self.assertTrue(title.error.isHidden() and settings.error.isHidden())
        # Clicking the already-active choice (from either entry) is a no-op:
        # no toggle-off, no error, no redundant config write.
        stable = _read_bytes()
        for sw in (title, settings, title, settings):
            QTest.mouseClick(sw.buttons()["light"], Qt.LeftButton)
        _pump(self.app, 0.05)
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(_read_bytes(), stable)
        self._assert_checked(title, "light", "title after repeated no-op")
        self._assert_checked(settings, "light", "settings after repeated no-op")

    def test_failed_save_rolls_back_controls_and_never_claims_saved(self):
        w = self._make_window("dark", extra_ui={"preview_ms": 777})
        w.nav_btns[5].click()
        _pump(self.app, 0.08)
        title, settings = self._switches(w)
        dirty = _read_bytes()

        def fail(_cfg):
            raise OSError("disk full")

        real_save = w._theme_controller._save
        self.assertTrue(callable(real_save))
        w._theme_controller._save = fail
        try:
            # dark -> light through the always-visible title bar entry
            QTest.mouseClick(title.btn_light, Qt.LeftButton)
            self.assertEqual(w._theme_controller.current(), "dark")
            self.assertEqual(w.cfg["ui"]["theme"], "dark")
            self.assertEqual(w._native_theme, "dark")
            self.assertEqual(self.app.styleSheet(), qt_theme.DARK_QSS)
            self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window), self.base_window)
            self.assertEqual(w._native_titlebar.get("theme"), "dark")
            self.assertEqual(_read_bytes(), dirty, "failed save modified config.json")
            self._assert_checked(title, "dark", "title after failed dark->light", error_hidden=False)
            self._assert_checked(settings, "dark", "settings after failed dark->light", error_hidden=False)
            self.assertTrue(title.error.isVisible())
            self.assertEqual(title.error.text(), "保存失败，当前仍为夜间")
            self._assert_rect_inside(title.error, w._titlebar, "inline titlebar failure notice")
            self.assertTrue(settings.error.isHidden(), "uncouched control must not show a stale error")
            last = list(w._log_buf)[-1]
            self.assertEqual(last[1], "warn")
            self.assertIn("外观主题保存失败，当前仍为夜间", last[2])
            self.assertNotIn("已保存", title.error.text())

            # Save works again -> both controls update and stale errors clear.
            w._theme_controller._save = real_save
            QTest.mouseClick(title.btn_light, Qt.LeftButton)
            self.assertEqual(w._theme_controller.current(), "light")
            self.assertEqual(w._native_theme, "light")
            self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
            self.assertEqual(w._native_titlebar.get("theme"), "light")
            self.assertEqual(_read_json()["ui"]["theme"], "light")
            self._assert_checked(title, "light", "title after recovery")
            self._assert_checked(settings, "light", "settings after recovery")
            light_disk = _read_bytes()

            # light -> dark through the Settings entry fails as well.
            w._theme_controller._save = fail
            QTest.mouseClick(settings.btn_dark, Qt.LeftButton)
            self.assertEqual(w._theme_controller.current(), "light")
            self.assertEqual(w.cfg["ui"]["theme"], "light")
            self.assertEqual(w._native_theme, "light")
            self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
            self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name().lower(), "#f4f1e9")
            self.assertEqual(w._native_titlebar.get("theme"), "light")
            self.assertEqual(_read_bytes(), light_disk, "failed save modified config.json")
            self._assert_checked(title, "light", "title after failed light->dark", error_hidden=False)
            self._assert_checked(settings, "light", "settings after failed light->dark", error_hidden=False)
            self.assertTrue(settings.error.isVisible())
            self.assertEqual(settings.error.text(), "保存失败，当前仍为日间")
            self.assertTrue(title.error.isHidden(), "non-clicked control must stay clean")
            last = list(w._log_buf)[-1]
            self.assertEqual(last[1], "warn")
            self.assertIn("外观主题保存失败，当前仍为日间", last[2])

            # Recovery from the Settings entry too.
            w._theme_controller._save = real_save
            QTest.mouseClick(settings.btn_dark, Qt.LeftButton)
            self.assertEqual(w._theme_controller.current(), "dark")
            self.assertEqual(_read_json()["ui"]["theme"], "dark")
            self.assertEqual(w.cfg["ui"]["preview_ms"], 777)
            self._assert_checked(title, "dark", "title after second recovery")
            self._assert_checked(settings, "dark", "settings after second recovery")
        finally:
            w._theme_controller._save = real_save

    def test_english_labels_tooltips_accessibility_and_layout(self):
        i18n.set_language("en")
        w = self._make_window("dark")
        title, settings = self._switches(w)
        self.assertEqual(title.caption.text(), "Appearance theme:")
        self.assertEqual(title.btn_light.text(), "☀ Day")
        self.assertEqual(title.btn_dark.text(), "☾ Night")
        self.assertEqual(settings.btn_light.text(), "☀ Day")
        self.assertEqual(settings.btn_dark.text(), "☾ Night")
        for sw in (title, settings):
            self.assertEqual(sw.btn_light.accessibleName(), "Appearance theme: Day (light)")
            self.assertEqual(sw.btn_dark.accessibleName(), "Appearance theme: Night (dark)")
            self.assertEqual(sw.btn_light.toolTip(), "Day (light theme): bright warm white, suited to daytime use")
            self.assertEqual(sw.btn_dark.toolTip(), "Night (dark theme): Moonlit Salon, the default look, suited to low light")
            for btn in sw.buttons().values():
                self.assertIsNone(CJK.search(btn.text()), btn.text())
                self.assertIsNone(CJK.search(btn.accessibleName()), btn.accessibleName())
                self.assertIsNone(CJK.search(btn.toolTip()), btn.toolTip())
        card = settings.parentWidget()
        card_labels = [lbl.text() for lbl in card.findChildren(QLabel)]
        self.assertIn("Appearance theme", card_labels)
        self.assertIn("Switches the whole interface immediately and saves automatically; "
                      "the same switch is always at the top right of the window.", card_labels)
        for text in card_labels:
            self.assertIsNone(CJK.search(text), text)
        self._assert_checked(title, "dark", "english title")
        self._assert_checked(settings, "dark", "english settings")

        # Minimum size: English labels and even the inline failure notice fit.
        w.resize(1080, 700)
        _pump(self.app, 0.12)
        self.assertEqual((w.width(), w.height()), (1080, 700))
        self._assert_titlebar_layout(w, "english minimum")
        real_save = w._theme_controller._save
        w._theme_controller._save = lambda _cfg: (_ for _ in ()).throw(OSError("disk full"))
        try:
            before = _read_bytes()
            QTest.mouseClick(title.btn_light, Qt.LeftButton)
            self.assertEqual(title.error.text(), "Not saved; still Night")
            self.assertTrue(title.error.isVisible())
            self.assertIsNone(CJK.search(title.error.text()))
            self.assertEqual(_read_bytes(), before)
            self._assert_rect_inside(title.error, w._titlebar, "english inline failure notice")
            self._assert_titlebar_layout(w, "english minimum with error")
            last = list(w._log_buf)[-1]
            self.assertEqual(last[1], "warn")
            self.assertEqual(last[2], "Failed to save the appearance theme; it is still Night. "
                                      "Check that the configuration file is writable.")
            self.assertIn("Not saved", title.error.text())
            self._assert_checked(title, "dark", "english after failed save", error_hidden=False)
            self._assert_checked(settings, "dark", "english after failed save", error_hidden=False)
        finally:
            w._theme_controller._save = real_save
        QTest.mouseClick(title.btn_light, Qt.LeftButton)
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(_read_json()["ui"]["theme"], "light")
        self._assert_checked(title, "light", "english title after success")
        self._assert_checked(settings, "light", "english settings after success")

    def test_persistent_entry_visible_and_clickable_on_every_native_page_and_size(self):
        w = self._make_window("dark")
        self.assertEqual(w._web_pages, set(), "must exercise default pure-native mode")
        self.assertNotIn("PySide6.QtWebEngineWidgets", sys.modules)
        self.assertNotIn("gui.web_pages", sys.modules)
        title, settings = self._switches(w)
        # Default size is 1300x880 as constructed; then the declared minimum.
        self.assertEqual((w.width(), w.height()), (1300, 880))
        for width, height in ((1300, 880), (1080, 700)):
            w.resize(width, height)
            _pump(self.app, 0.15)
            self.assertEqual((w.width(), w.height()), (width, height))
            for idx in range(6):
                w.nav_btns[idx].click()
                _pump(self.app, 0.06)
                self.assertEqual(w.stack.currentIndex(), idx)
                self.assertTrue(w.stack.isVisible(), "native page %d not shown" % idx)
                msg = "size=%dx%d page=%d" % (width, height, idx)
                self.assertTrue(title.isVisible(), msg)
                self.assertTrue(title.caption.isVisible(), msg)
                self.assertEqual(title.caption.text(), "外观主题：")
                self._assert_titlebar_layout(w, msg)
                if idx == 5:
                    self.assertTrue(settings.isVisible(), msg + " settings switch hidden")
                    self.assertLess(self._rect(settings, w)[1], w.height() // 2,
                                     msg + " settings theme control must be near the top")
                    for name, btn in settings.buttons().items():
                        self._assert_rect_inside(btn, w, "%s settings %s button" % (msg, name))
                        self.assertGreaterEqual(btn.width(), 72)
                        self.assertGreaterEqual(btn.height(), 26)
                        self.assertFalse(btn.visibleRegion().isEmpty())
                        center = btn.mapTo(w, btn.rect().center())
                        self.assertIs(w.childAt(center), btn, "%s settings %s not topmost" % (msg, name))
                    self.assertTrue(settings.parentWidget().isVisible(), msg + " settings card hidden")
                else:
                    self.assertTrue(settings.isHidden() or not settings.isVisible(),
                                    "settings control should belong to the settings page only")
        # Still native after walking all pages/sizes.
        self.assertEqual(sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine")), [])
        # Clicking the persistent entry while on the last native page still works.
        w.nav_btns[4].click()
        _pump(self.app, 0.06)
        QTest.mouseClick(title.btn_light, Qt.LeftButton)
        self.assertEqual(w.stack.currentIndex(), 4)
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(self.app.styleSheet(), qt_theme.LIGHT_QSS)
        self._assert_checked(title, "light", "title on logs page")
        self._assert_checked(settings, "light", "settings on logs page")
        self.assertEqual(_read_json()["ui"]["theme"], "light")

    def test_keyboard_focus_tooltips_and_activation(self):
        w = self._make_window("dark")
        title, settings = self._switches(w)
        for label, sw in (("title", title), ("settings", settings)):
            for name, btn in sw.buttons().items():
                self.assertTrue(btn.isCheckable(), "%s %s checkable" % (label, name))
                self.assertEqual(btn.focusPolicy(), Qt.StrongFocus, "%s %s focusPolicy" % (label, name))
                self.assertTrue(btn.toolTip(), "%s %s tooltip" % (label, name))
                self.assertTrue(btn.accessibleName(), "%s %s accessibleName" % (label, name))
                self.assertIn("外观主题", btn.accessibleName())
                self.assertEqual(btn.text(), "☀ 日间" if name == "light" else "☾ 夜间")
        # Tab order inside the title bar: caption/light -> dark -> window controls;
        # Backtab reverses it.  Buttons are reachable without the mouse.
        title.btn_light.setFocus(Qt.TabFocusReason)
        _pump(self.app, 0.03)
        self.assertIs(w.focusWidget(), title.btn_light)
        QTest.keyClick(title.btn_light, Qt.Key_Tab)
        _pump(self.app, 0.03)
        self.assertIs(w.focusWidget(), title.btn_dark, "Tab must move from Day to Night")
        QTest.keyClick(title.btn_dark, Qt.Key_Backtab)
        _pump(self.app, 0.03)
        self.assertIs(w.focusWidget(), title.btn_light, "Backtab must return from Night to Day")
        # Space/Enter on a focused button performs the same real switch.
        title.btn_light.setFocus(Qt.TabFocusReason)
        _pump(self.app, 0.03)
        QTest.keyClick(title.btn_light, Qt.Key_Space)
        _pump(self.app, 0.05)
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w._native_theme, "light")
        self._assert_checked(title, "light", "title after Space")
        self._assert_checked(settings, "light", "settings after Space")
        self.assertEqual(_read_json()["ui"]["theme"], "light")
        title.btn_dark.setFocus(Qt.TabFocusReason)
        _pump(self.app, 0.03)
        QTest.keyClick(title.btn_dark, Qt.Key_Space)
        _pump(self.app, 0.05)
        self.assertEqual(w._theme_controller.current(), "dark")
        self.assertEqual(w._native_theme, "dark")
        self._assert_checked(title, "dark", "title after second Space")
        self._assert_checked(settings, "dark", "settings after second Space")
        # The Settings-page copy is reachable by keyboard too.
        w.nav_btns[5].click()
        _pump(self.app, 0.08)
        settings.btn_light.setFocus(Qt.TabFocusReason)
        _pump(self.app, 0.03)
        self.assertIs(w.focusWidget(), settings.btn_light)
        QTest.keyClick(settings.btn_light, Qt.Key_Space)
        _pump(self.app, 0.05)
        self.assertEqual(w._theme_controller.current(), "light")
        self._assert_checked(title, "light", "title after settings Space")
        self._assert_checked(settings, "light", "settings after settings Space")
        self.assertEqual(_read_json()["ui"]["theme"], "light")

    def test_theme_choice_qss_states_are_readable_in_both_themes(self):
        for qss in (qt_theme.DARK_QSS, qt_theme.LIGHT_QSS):
            for sel in ("QPushButton#ThemeChoice {", "QPushButton#ThemeChoice:hover {",
                        "QPushButton#ThemeChoice:pressed {", "QPushButton#ThemeChoice:checked {",
                        "QPushButton#ThemeChoice:checked:hover {", "QPushButton#ThemeChoice:focus {",
                        "QLabel#ThemeCaption {", "QLabel#ThemeError {"):
                self.assertIn(sel, qss, sel)
            self.assertNotIn("{gold}", qss)
            self.assertNotIn("{text}", qss)
            self.assertNotIn("{RED}", qss)
        # Contrast of the new control's own palette (text >= 4.5:1; focus ring
        # and border >= 3:1), including translucent checked/hover fills over
        # representative title-bar surfaces in each theme.
        dark_surface = "#080A0E"
        dark_checked = _blend("#C8A25A", 0.26, dark_surface)
        checks = [
            ("dark button text", "#D7DCE5", _blend("#FFFFFF", 0.06, dark_surface), 4.5),
            ("dark hover text", "#E8E6E1", _blend("#FFFFFF", 0.12, dark_surface), 4.5),
            ("dark pressed text", "#D7DCE5", _blend("#C8A25A", 0.30, dark_surface), 4.5),
            ("dark checked text", "#F3D79E", dark_checked, 4.5),
            ("dark checked hover text", "#FFF2D2", _blend("#C8A25A", 0.34, dark_surface), 4.5),
            ("dark caption", "#C7CEDA", dark_surface, 4.5),
            ("dark error", "#EB5757", dark_surface, 4.5),
            ("dark focus ring", "#F0D9A8", dark_surface, 3.0),
            ("dark checked border", "#C8A25A", dark_checked, 3.0),
        ]
        for bg in ("#FFFFFF", "#E5EBF3"):
            checks.extend([
                ("light button text on %s" % bg, "#20252D", _blend("#FFFFFF", 0.80, bg), 4.5),
                ("light hover text on %s" % bg, "#20252D", "#FFFCF4", 4.5),
                ("light pressed text on %s" % bg, "#20252D", _blend("#C8A25A", 0.34, bg), 4.5),
                ("light checked text on %s" % bg, "#3B2A0D", _blend("#C8A25A", 0.30, bg), 4.5),
                ("light checked hover text on %s" % bg, "#2A1E08", _blend("#C8A25A", 0.38, bg), 4.5),
            ])
        for bg in ("#F4F1E9", "#E5EBF3"):
            checks.extend([
                ("light caption on %s" % bg, "#3E4756", bg, 4.5),
                ("light error on %s" % bg, "#B3261E", bg, 4.5),
            ])
        for bg in ("#FFFFFF", "#E5EBF3"):
            checks.append(("light focus ring on %s" % bg, "#7A571D", bg, 3.0))
        for name, fg, bg, minimum in checks:
            self.assertGreaterEqual(_contrast(fg, bg), minimum, "%s: %s on %s" % (name, fg, bg))


if __name__ == "__main__":
    unittest.main(verbosity=2)
