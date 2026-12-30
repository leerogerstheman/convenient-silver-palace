r"""Offline regression tests for the native Qt Daylight (light) theme + DWM bridge.

Runs with the project's isolated venv (no WebEngine widget is created or needed):

    F:\bsp\research\webengine-spike\venv\Scripts\python.exe -X utf8 tools\test_native_theme_offline.py

Uses only a temporary config (never the real one), synthetic widget state and
an offscreen QPA platform.  Verifies dark stays pixel-identical across a
light round trip, pure-native saved light boots light, live switching recolours
dynamic labels/tables/charts/logs, persistence failure rolls the native shell
back, and the DWM title-bar attribute falls back safely.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)
os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_native_theme_")
config.PATH = os.path.join(TMP.name, "config.json")

from gui import qt_theme  # noqa: E402
from gui import qt_app  # noqa: E402


def _pump(app, seconds=0.15):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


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


def _mean_luma(img: QImage) -> float:
    total = 0.0
    n = 0
    for y in range(0, img.height(), 24):
        for x in range(0, img.width(), 24):
            c = img.pixelColor(x, y)
            total += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
            n += 1
    return total / max(1, n)


def _img_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def _mean_luma_bytes(png_bytes: bytes) -> float:
    img = QImage()
    img.loadFromData(png_bytes, "PNG")
    return _mean_luma(img)


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class NativeThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("zh")
        cls.app = QApplication.instance() or QApplication([])
        cls.base_palette = QPalette(cls.app.palette())
        cls.base_window = cls.base_palette.color(QPalette.ColorRole.Window)

    def _write_cfg(self, theme=None, extra=None):
        cfg = config.load()
        cfg.setdefault("ui", {})
        if theme is not None:
            cfg["ui"]["theme"] = theme
        else:
            cfg["ui"].pop("theme", None)
        if extra:
            for k, v in extra.items():
                cfg["ui"][k] = v
        if os.path.exists(config.PATH):
            os.remove(config.PATH)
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
            _pump(self.app, 0.05)
        except Exception:
            pass

    def _make_window(self, theme=None):
        cfg = self._write_cfg(theme)
        w = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        self.addCleanup(self._close_window, w)
        return w, cfg

    # ------------------------------------------------------------------ QSS
    def test_dark_qss_is_the_original_moonlit_stylesheet(self):
        self.assertEqual(qt_app.QSS, qt_theme.DARK_QSS)
        self.assertEqual(qt_theme.qss_for("dark"), qt_theme.DARK_QSS)
        self.assertEqual(qt_theme.qss_for("light"), qt_theme.LIGHT_QSS)
        self.assertEqual(qt_theme.qss_for("unexpected"), qt_theme.DARK_QSS)
        dark = qt_theme.DARK_QSS
        for snippet in (
            "QFrame#Sidebar { background: rgba(12, 15, 20, 0.72); border-radius: 14px; }",
            "background: rgba(22, 27, 34, 0.82);",
            "QPushButton#Primary { background: #C8A25A; color: #17140d; font-weight: 700; border: none; }",
            "QPushButton#Nav:hover { background: rgba(255,255,255,0.07); color: #E8E6E1; }",
            "QHeaderView::section {\n    background-color: #151a21; color: #8A94A6; border: none;",
            'QLabel#PreviewCanvas { background: rgba(0, 0, 0, 0.45); border-radius: 10px; color: #5b6472; }',
        ):
            self.assertIn(snippet, dark)
        self.assertNotIn("rgba(255, 253, 248", dark)

    def test_semantic_roles_preserve_dark_and_resolve_light(self):
        c = qt_theme.color
        self.assertEqual(c("gold"), "#C8A25A")
        self.assertEqual(c("green"), "#6FCF97")
        self.assertEqual(c("red"), "#EB5757")
        self.assertEqual(c("amber"), "#F2C94C")
        self.assertEqual(c("text"), "#E8E6E1")
        self.assertEqual(c("muted"), "#8A94A6")
        self.assertEqual(c("#EB5757", "light"), "#B3261E")
        self.assertEqual(c("#6FCF97", "light"), "#17663D")
        self.assertEqual(c("#F2C94C", "light"), "#7A5200")
        self.assertEqual(c("#E0B85C", "light"), "#7A520F")
        self.assertEqual(c("#B58BE0", "light"), "#633B99")
        self.assertEqual(c("#5AC8FA", "light"), "#0B6583")
        self.assertEqual(c("#8A94A6", "light"), "#566172")
        self.assertEqual(c("disabled", "light"), "#59616E")
        self.assertEqual(c("gold", "light"), "#7A571D")
        self.assertEqual(c("gold", "bogus"), "#C8A25A")
        self.assertEqual(qt_theme.role_for("#E8E6E1"), "text")
        self.assertEqual(qt_theme.role_for("gold_bright"), "gold_bright")
        self.assertIsNone(qt_theme.role_for("#123456"))

    def test_light_qss_covers_common_controls_and_contrast(self):
        light = qt_theme.LIGHT_QSS
        for selector in (
            "QFrame#Sidebar", "QFrame#Card", "QPushButton {", "QPushButton:hover",
            "QPushButton:pressed", "QPushButton:disabled", "QPushButton#Primary",
            "QPushButton#Primary:disabled", "QPushButton#PoolTab", "QPushButton#Ghost",
            "QPushButton#Nav", "QCheckBox::indicator:checked", "QPlainTextEdit",
            "QLineEdit", "QTimeEdit", "QScrollBar:vertical", "QScrollBar:horizontal",
            "QScrollBar::handle:vertical", "QScrollBar::handle:horizontal",
            "QComboBox, QSpinBox", "QComboBox QAbstractItemView", "QSpinBox::up-button",
            "QProgressBar", "QTableWidget", "QHeaderView::section",
            "QTabWidget::pane", "QTabBar::tab", "QTabBar::tab:selected",
            "QGroupBox", "QGroupBox::title", "QRadioButton::indicator:checked",
            "QSlider::handle:horizontal", "QMenu::item:selected", "QToolTip",
            "QLabel#PreviewCanvas", "QLabel#TitleDot", "QLabel#SidebarLogo",
            "QLabel#SidebarSub", "QLabel#SidebarVer", "QScrollBar::add-page",
        ):
            self.assertIn(selector, light, selector)
        for token in ("{gold}", "{text}", "{muted}", "{body}", "{disabled}"):
            self.assertNotIn(token, light)
        self.assertIn("chevron_light.png", light)
        self.assertTrue(os.path.isfile(qt_theme.CHEVRON_LIGHT_ICON))
        self.assertGreater(os.path.getsize(qt_theme.CHEVRON_LIGHT_ICON), 0)
        light_roles = qt_theme.ROLE_COLORS["light"]
        for bg in ("#FFFDF8", "#F4F1E9", "#ECE6D8", "#FFFFFF"):
            for role in ("text", "body", "muted", "gold", "green", "red", "amber",
                         "gold_bright", "purple", "blue", "timestamp", "disabled"):
                self.assertGreaterEqual(_contrast(light_roles[role], bg), 4.5,
                                        "%s on %s" % (role, bg))
        # Disabled states must stay readable too: composite translucent QSS fills
        # over the light parent surfaces, then check the actual text/background pair.
        def _over(rgb, alpha, bg):
            return "#%02X%02X%02X" % tuple(round(alpha * x + (1 - alpha) * y)
                                           for x, y in zip(rgb, bg))
        canvas, card = (247, 244, 236), (255, 253, 248)
        states = {
            "primary": ("#17140D", "#C8A25A"),
            "primary:hover": ("#17140D", "#D8B46B"),
            "primary:pressed": ("#17140D", "#B8904A"),
            "button:hover": ("#20252D", "#FFFCF4"),
            "placeholder": ("#667080", "#FFFFFF"),
            "PoolTab:checked on card": ("#5A3F14", _over((200, 162, 90), 0.30, card)),
            "Nav:checked on sidebar": ("#5A3F14", _over((200, 162, 90), 0.28, (252, 252, 252))),
            "Tab:selected on canvas": ("#5A3F14", _over((200, 162, 90), 0.30, canvas)),
            "combo popup:selected": ("#17140D", "#E7D4AC"),
            "menu:selected": ("#17140D", "#E7D4AC"),
            "header:section": ("#4D4433", "#ECE6D8"),
            "button:disabled on canvas": (light_roles["disabled"], _over((236, 236, 232), 0.72, canvas)),
            "button:disabled on card": (light_roles["disabled"], _over((236, 236, 232), 0.72, card)),
            "Primary:disabled on canvas": (light_roles["disabled"], _over((180, 170, 150), 0.32, canvas)),
            "Primary:disabled on card": (light_roles["disabled"], _over((180, 170, 150), 0.32, card)),
            "input:disabled": (light_roles["disabled"], "#EFEFEA"),
            "Ghost:disabled": (light_roles["disabled"], "#FFFDF8"),
            "checkbox:disabled": (light_roles["disabled"], "#FFFDF8"),
        }
        for state, (fg, bg) in states.items():
            self.assertGreaterEqual(_contrast(fg, bg), 4.5, "%s: %s on %s" % (state, fg, bg))
        self.assertIn("QPushButton#Ghost:disabled { color: %s;" % light_roles["disabled"], light)
        self.assertIn("QPushButton#Primary:disabled { background: rgba(180, 170, 150, 0.32); color: %s;" % light_roles["disabled"], light)
        self.assertGreaterEqual(_contrast("#CBD5E1", "#11161E"), 4.5)

    def test_apply_app_theme_roundtrip_palette(self):
        app = self.app
        qt_theme.apply_app_theme(app, "dark")
        self.assertEqual(app.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(app.palette().color(QPalette.ColorRole.Window), self.base_window)
        qt_theme.apply_app_theme(app, "light")
        self.assertEqual(app.styleSheet(), qt_theme.LIGHT_QSS)
        pal = app.palette()
        self.assertEqual(pal.color(QPalette.ColorRole.Window).name().lower(), "#f4f1e9")
        self.assertEqual(pal.color(QPalette.ColorRole.Base).name().lower(), "#ffffff")
        self.assertEqual(pal.color(QPalette.ColorRole.WindowText).name().lower(), "#20252d")
        self.assertEqual(pal.color(QPalette.ColorRole.PlaceholderText).name().lower(), "#667080")
        self.assertEqual(pal.color(QPalette.ColorRole.Highlight).name().lower(), "#b08a3e")
        self.assertEqual(pal.color(QPalette.ColorRole.HighlightedText).name().lower(), "#17140d")
        group = QPalette.ColorGroup.Disabled
        self.assertEqual(pal.color(group, QPalette.ColorRole.WindowText).name().lower(), "#59616e")
        self.assertEqual(pal.color(group, QPalette.ColorRole.ButtonText).name().lower(), "#59616e")
        self.assertEqual(pal.color(group, QPalette.ColorRole.HighlightedText).name().lower(), "#48515e")
        self.assertGreaterEqual(_contrast("#59616E", "#ECE9E1"), 4.5)
        self.assertGreaterEqual(_contrast("#48515E", "#CFC6B4"), 4.5)
        qt_theme.apply_app_theme(app, "dark")
        self.assertEqual(app.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(app.palette().color(QPalette.ColorRole.Window), self.base_window)

    def test_titlebar_dwm_attributes_colors_repaint_and_fallback(self):
        calls = []

        class FakeFn:
            def __init__(self, results=None):
                self.results = list(results or [])
                self.argtypes = None
                self.restype = None
                self.calls = []

            def __call__(self, *args):
                self.calls.append(args)
                return self.results.pop(0) if self.results else 0

        class FakeDwmSet(FakeFn):
            def __call__(self, hwnd, attr, ptr, size):
                if isinstance(ptr, ctypes.c_uint):
                    raw = ptr.value
                else:
                    raw = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint)).contents.value
                calls.append((int(hwnd.value if hasattr(hwnd, "value") else hwnd),
                              int(attr.value if hasattr(attr, "value") else attr), raw))
                return self.results.pop(0) if self.results else -1

        class Win:
            def winId(self):
                return 4242

        fake_user32 = types.SimpleNamespace(
            SetWindowPos=FakeFn([1]), RedrawWindow=FakeFn([1]))

        # Light: attribute 20 rejected -> fallback 19 succeeds; explicit Win11
        # caption/text/border colours are then written; frame is repainted.
        fake_dwm = FakeDwmSet([87, 0, 0, 0, 0])
        fake_windll = types.SimpleNamespace(dwmapi=types.SimpleNamespace(DwmSetWindowAttribute=fake_dwm),
                                            user32=fake_user32)
        with mock.patch.object(ctypes, "windll", fake_windll, create=True):
            info = qt_theme.apply_titlebar_theme(Win(), "light")
        self.assertTrue(info["applied"])
        self.assertEqual(info["attribute"], 19)
        self.assertIsNone(info["error"])
        self.assertEqual([c[1:] for c in calls], [
            (20, 0), (19, 0),
            (35, 0x00E9F1F4),   # caption #F4F1E9 -> COLORREF 0x00BBGGRR
            (36, 0x002D2520),   # text    #20252D
            (34, 0x005588A0),   # border  #A08855
        ])
        self.assertTrue(all(c[0] == 4242 for c in calls))
        self.assertEqual(info["colors"]["caption"]["value"], "#F4F1E9")
        self.assertTrue(info["colors"]["caption"]["applied"])
        self.assertTrue(info["colors"]["text"]["applied"])
        self.assertTrue(info["colors"]["border"]["applied"])
        self.assertTrue(info["repaint"])
        swp_flags = fake_user32.SetWindowPos.calls[0][-1]
        # NOMOVE|NOSIZE|NOZORDER|NOACTIVATE|FRAMECHANGED: only a frame repaint.
        self.assertEqual(swp_flags, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        self.assertEqual(fake_user32.RedrawWindow.calls[0][-1], 0x0400 | 0x0001 | 0x0100 | 0x0020)

        # Dark: attribute 20 succeeds; caption/text/border are restored to DWM
        # default (not hard-coded dark colours); repaint is still requested.
        calls.clear()
        fake_dwm = FakeDwmSet([0, 0, 0, 0])
        fake_user32 = types.SimpleNamespace(SetWindowPos=FakeFn([1]), RedrawWindow=FakeFn([0]))
        with mock.patch.object(ctypes, "windll", types.SimpleNamespace(
                dwmapi=types.SimpleNamespace(DwmSetWindowAttribute=fake_dwm), user32=fake_user32), create=True):
            info = qt_theme.apply_titlebar_theme(Win(), "dark")
        self.assertTrue(info["applied"])
        self.assertEqual(info["attribute"], 20)
        self.assertEqual([c[1:] for c in calls], [
            (20, 1), (35, 0xFFFFFFFF), (36, 0xFFFFFFFF), (34, 0xFFFFFFFF),
        ])
        self.assertEqual([info["colors"][k]["value"] for k in ("caption", "text", "border")],
                         ["default", "default", "default"])
        self.assertTrue(info["repaint"])

        # Every DWM attribute rejected: helper reports the failure, never raises,
        # and still asks for a frame repaint.
        calls.clear()
        fake_dwm = FakeDwmSet([-1, -1, -1, -1, -1])
        fake_user32 = types.SimpleNamespace(SetWindowPos=FakeFn([1]), RedrawWindow=FakeFn([1]))
        with mock.patch.object(ctypes, "windll", types.SimpleNamespace(
                dwmapi=types.SimpleNamespace(DwmSetWindowAttribute=fake_dwm), user32=fake_user32), create=True):
            info = qt_theme.apply_titlebar_theme(Win(), "light")
        self.assertFalse(info["applied"])
        self.assertEqual(info["error"], -1)
        self.assertEqual([c[1] for c in calls], [20, 19, 35, 36, 34])
        self.assertTrue(all(not v["applied"] for v in info["colors"].values()))
        self.assertTrue(info["repaint"])

        # Old Windows/API lacking user32 repaint support still returns safely.
        fake_dwm = FakeDwmSet([0, -1, -1, -1])
        with mock.patch.object(ctypes, "windll", types.SimpleNamespace(
                dwmapi=types.SimpleNamespace(DwmSetWindowAttribute=fake_dwm)), create=True):
            info = qt_theme.apply_titlebar_theme(Win(), "light")
        self.assertTrue(info["applied"])
        self.assertEqual(info["attribute"], 20)
        self.assertIsNone(info["error"])
        self.assertFalse(info["repaint"])
        self.assertTrue(info["colors"]["caption"]["applied"] is False)

        class BadWin:
            def winId(self):
                raise RuntimeError("no handle")

        info = qt_theme.apply_titlebar_theme(BadWin(), "light")
        self.assertFalse(info["applied"])
        self.assertEqual(info["error"], "no_window")
        with mock.patch.object(qt_theme.sys, "platform", "linux"):
            info = qt_theme.apply_titlebar_theme(Win(), "light")
        self.assertFalse(info["applied"])
        self.assertEqual(info["platform"], "linux")
        self.assertIsNone(info["error"])

    def test_mainwindow_reapplies_dwm_titlebar_after_qpa_reset(self):
        # Qt QPA can overwrite DWMWA_USE_IMMERSIVE_DARK_MODE shortly after an
        # app palette/stylesheet swap.  MainWindow schedules delayed re-applies
        # using the *current* theme; verify them on the real event loop.
        w, _cfg = self._make_window("dark")
        w.show()
        _pump(self.app, 0.12)
        seen = []
        real = qt_theme.apply_titlebar_theme

        def spy(win, theme):
            seen.append((win, theme))
            return real(win, theme)

        with mock.patch.object(qt_theme, "apply_titlebar_theme", side_effect=spy):
            w._theme_controller.set_theme("light")
            _pump(self.app, 0.85)
            light_calls = [theme for win, theme in seen if theme == "light"]
            self.assertGreaterEqual(len(light_calls), 3, "immediate + delayed titlebar reapply")
            self.assertTrue(all(win is w for win, _theme in seen))
            # Flip back to dark while older light timers are still pending: they
            # must re-read current state and never restore stale light.
            seen.clear()
            w._theme_controller.set_theme("dark")
            _pump(self.app, 0.95)
            self.assertGreaterEqual(len(seen), 4, "immediate + delayed dark reapply")
            self.assertTrue(all(theme == "dark" for _win, theme in seen))
            self.assertEqual(w._native_titlebar.get("theme"), "dark")
        self.assertEqual(w._native_theme, "dark")
        qt_theme.apply_app_palette(self.app, "dark")

    # -------------------------------------------------------------- MainWindow
    def test_dark_window_pixel_stable_across_light_roundtrip_and_live_roles(self):
        w, cfg = self._make_window(None)
        self.assertEqual(w._native_theme, "dark")
        self.assertEqual(w._theme_controller.current(), "dark")
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(self.app.styleSheet(), "", "window-scoped QSS must not walk QApplication")
        self.assertEqual(w.preview.objectName(), "PreviewCanvas")
        self.assertIn("#151a21", w.g_table.horizontalHeader().styleSheet())

        from tasks.runner import ITEM_TITLES
        rows = [{"id": k, "title": ITEM_TITLES.get(k, k), "expected": "E"} for k in ("launch", "gift")]
        w._begin_status(rows)
        w.on_progress({"type": "start", "id": "launch", "title": rows[0]["title"], "expected": "E"})
        w.on_progress({"type": "result", "id": "launch", "status": "mismatch", "actual": "A", "detail": "D"})
        self.assertIn("#eb5757", w.status.styleSheet().lower())
        self.assertEqual(w.status_daily.table.item(0, 1).foreground().color().name().lower(), "#eb5757")
        self.assertEqual(w.status_daily.table.item(0, 0).foreground().color().name().lower(), "#e8e6e1")
        self.assertIn("#f2c94c", w.lbl_admin.styleSheet().lower())
        w.on_gather_result({"routes": []})
        self.assertIn("#eb5757", w.lbl_gather_status.styleSheet().lower())
        self.assertIn("#eb5757", w.status.styleSheet().lower())
        self.assertIn('color:#E8E6E1', w._log_html("12:00:00", "info", "x"))
        self.assertIn('color:#6B7280', w._log_html("12:00:00", "info", "x"))
        self.assertIn("#E0B85C", w.g_five.val.styleSheet())

        w.show()
        _pump(self.app, 0.15)
        dark_before = _img_bytes(w.grab().toImage())
        dark_before_luma = _mean_luma_bytes(dark_before)
        self.assertIsInstance(w._native_titlebar, dict)
        self.assertEqual(w._native_titlebar.get("theme"), "dark")

        res = w._theme_controller.set_theme("light")
        self.assertEqual(res, {"ok": True, "theme": "light"})
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(w.styleSheet(), qt_theme.LIGHT_QSS)
        self.assertEqual(self.app.styleSheet(), "")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name().lower(), "#f4f1e9")
        self.assertEqual(w._native_titlebar.get("theme"), "light")
        saved = json.loads(_read(config.PATH))
        self.assertEqual(saved["ui"]["theme"], "light")
        self.assertEqual(saved["ui"]["preview_ms"], cfg["ui"]["preview_ms"])
        self.assertIn("#b3261e", w.status.styleSheet().lower())
        self.assertEqual(w.status_daily.table.item(0, 1).foreground().color().name().lower(), "#b3261e")
        self.assertEqual(w.status_overview.table.item(0, 1).foreground().color().name().lower(), "#b3261e")
        self.assertEqual(w.status_daily.table.item(0, 0).foreground().color().name().lower(), "#20252d")
        self.assertIn("#7a5200", w.lbl_admin.styleSheet().lower())
        self.assertIn("#b3261e", w.lbl_gather_status.styleSheet().lower())
        self.assertIn("#20252D", w._log_html("12:00:00", "info", "x"))
        self.assertIn("#17663D", w._log_html("12:00:00", "ok", "x"))
        self.assertIn("#B3261E", w._log_html("12:00:00", "err", "x"))
        self.assertIn("#57626F", w._log_html("12:00:00", "info", "x"))
        self.assertIn("#7A520F", w.g_five.val.styleSheet())
        self.assertIn("#633B99", w.g_four.val.styleSheet())
        self.assertIn("#4d4433", w.g_table.horizontalHeader().styleSheet().lower())
        self.assertIn("#ece6d8", w.g_table.horizontalHeader().styleSheet().lower())
        for chart in w.findChildren(qt_app.GachaChart):
            self.assertEqual(chart._theme, "light")
        for card in w.findChildren(qt_app.StatCard):
            self.assertEqual(card._theme, "light")
        for panel in w.findChildren(qt_app.StatusPanel):
            self.assertEqual(panel._theme, "light")
        _pump(self.app, 0.1)
        light_img = w.grab().toImage()
        self.assertGreater(_mean_luma(light_img), 150.0)
        self.assertGreater(_mean_luma(light_img), dark_before_luma + 40.0)

        res = w._theme_controller.set_theme("dark")
        self.assertEqual(res, {"ok": True, "theme": "dark"})
        self.assertEqual(w._native_theme, "dark")
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(self.app.styleSheet(), "")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window), self.base_window)
        self.assertIn("#eb5757", w.status.styleSheet().lower())
        self.assertEqual(w.status_daily.table.item(0, 1).foreground().color().name().lower(), "#eb5757")
        self.assertIn("#e0b85c", w.g_five.val.styleSheet().lower())
        _pump(self.app, 0.15)
        dark_after = _img_bytes(w.grab().toImage())
        self.assertEqual(dark_before, dark_after, "dark appearance changed across a light round trip")

    def test_pure_native_saved_light_boots_light_without_webengine(self):
        self._write_cfg("light")
        self.assertNotIn("PySide6.QtWebEngineWidgets", sys.modules)
        self.assertNotIn("PySide6.QtWebEngineCore", sys.modules)
        self.assertNotIn("gui.web_host", sys.modules)
        self.assertNotIn("gui.web_pages", sys.modules)
        w = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        self.addCleanup(self._close_window, w)
        self.assertEqual(sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine")), [])
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w.styleSheet(), qt_theme.LIGHT_QSS)
        self.assertEqual(self.app.styleSheet(), "")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name().lower(), "#f4f1e9")
        self.assertIn("#ece6d8", w.g_table.horizontalHeader().styleSheet().lower())
        self.assertIn("#4d4433", w.g_table.horizontalHeader().styleSheet().lower())
        self.assertIn("#7a5200", w.lbl_admin.styleSheet().lower())
        from tasks.runner import ITEM_TITLES
        rows = [{"id": "launch", "title": ITEM_TITLES.get("launch", "launch"), "expected": "E"}]
        w._begin_status(rows)
        w.on_progress({"type": "result", "id": "launch", "title": rows[0]["title"], "status": "fail", "actual": "A"})
        self.assertIn("#b3261e", w.status.styleSheet().lower())
        self.assertEqual(w.status_daily.table.item(0, 1).foreground().color().name().lower(), "#b3261e")
        self.assertEqual(w.status_daily.table.item(0, 3).foreground().color().name().lower(), "#b3261e")
        self._write_cfg("dark")
        qt_theme.apply_app_palette(self.app, "dark")

    def test_persist_failure_keeps_native_shell_unchanged(self):
        w, _cfg = self._make_window("dark")
        w.show()
        _pump(self.app, 0.1)
        self.assertEqual(w._native_theme, "dark")

        def fail(_cfg):
            raise OSError("disk full")

        w._theme_controller._save = fail
        res = w._theme_controller.set_theme("light")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "persist_failed")
        self.assertEqual(w.cfg["ui"]["theme"], "dark")
        self.assertEqual(w._theme_controller.current(), "dark")
        self.assertEqual(w._native_theme, "dark")
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(self.app.styleSheet(), "")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window), self.base_window)
        self.assertEqual(w._native_titlebar.get("theme"), "dark")
        saved = json.loads(_read(config.PATH))
        self.assertEqual(saved["ui"]["theme"], "dark")

        w._theme_controller._save = lambda cfg: None
        self.assertEqual(w._theme_controller.set_theme("light"), {"ok": True, "theme": "light"})
        self.assertEqual(w._native_theme, "light")
        w._theme_controller._save = fail
        res = w._theme_controller.set_theme("dark")
        self.assertFalse(res["ok"])
        self.assertEqual(w.cfg["ui"]["theme"], "light")
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(w.styleSheet(), qt_theme.LIGHT_QSS)
        self.assertEqual(self.app.styleSheet(), "")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name().lower(), "#f4f1e9")
        self.assertEqual(w._native_titlebar.get("theme"), "light")
        qt_theme.apply_app_palette(self.app, "dark")


if __name__ == "__main__":
    unittest.main(verbosity=2)
