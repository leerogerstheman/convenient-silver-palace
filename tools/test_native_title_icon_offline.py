"""Offline regression for the in-window brand icon at the top-left.

The default user-facing shell is the pure native Qt Widgets window.  This
suite drives that real window offscreen (temporary config only, no WebEngine,
no game, no running app touched) and pins down:

* the brand mark reuses the project's own adopted app artwork
  (``gui/assets/app_256.png``, identical to the 256px frame of ``app.ico``);
* it is a real, painted, non-empty widget in both the Moonlit (dark) and
  Daylight (light) title bar and sidebar brand area;
* it never overlaps the title text, theme entry, window controls or sidebar
  navigation, at default and minimum sizes and on all six native pages;
* theme switches update the painted marks live and the ring follows the theme;
* the asset is shipped by the PyInstaller spec and checked by the frozen
  runtime self-test; and
* the title bar can still be dragged starting on top of the icon.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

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

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, QSize, Qt  # noqa: E402
from PySide6.QtGui import QIcon, QImage, QMouseEvent, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_native_title_icon_")
config.PATH = os.path.join(TMP.name, "config.json")

from gui import qt_app, qt_theme  # noqa: E402


def _pump(app, seconds=0.08):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def _read_json() -> dict:
    return json.loads(Path(config.PATH).read_text(encoding="utf-8"))


def _as_argb(image: QImage) -> QImage:
    return image.convertToFormat(QImage.Format.Format_ARGB32)


def _ring_sample(mark) -> str:
    """Colour of the theme-aware hairline at the top-centre of the tile."""
    img = _as_argb(mark.grab().toImage())
    return img.pixelColor(img.width() // 2, 0).name()


def _image_stats(image: QImage) -> dict:
    """Pixel facts for a small tile: coverage, warm artwork pixels, variety."""
    img = _as_argb(image)
    w, h = img.width(), img.height()
    covered = warm = 0
    colors = set()
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            r, g, b, a = c.red(), c.green(), c.blue(), c.alpha()
            if a > 0:
                covered += 1
            if a > 200:
                colors.add((r, g, b))
                # The adopted artwork is an apricot/peach chibi illustration:
                # strongly warm (red above blue) and bright inside its tile.
                if r >= 150 and r - b >= 25:
                    warm += 1
    total = max(1, w * h)
    return {"width": w, "height": h, "covered": covered / total,
            "warm": warm / total, "colors": len(colors)}


class NativeTitleIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("zh")
        cls.app = QApplication.instance() or QApplication([])
        cls.base_palette = QPalette(cls.app.palette())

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
    def _assert_tile_looks_like_official_art(self, stats, label):
        self.assertGreaterEqual(stats["covered"], 0.90, label + " is mostly empty: %r" % (stats,))
        self.assertGreaterEqual(stats["warm"], 0.55, label + " is not the warm brand artwork: %r" % (stats,))
        # A flat placeholder/fallback fill would have only a handful of colours;
        # the real scaled illustration keeps hundreds of distinct tones even at 24px.
        self.assertGreaterEqual(stats["colors"], 64, label + " looks flat/blank: %r" % (stats,))

    def _write_cfg(self, theme="dark"):
        if os.path.exists(config.PATH):
            os.remove(config.PATH)
        cfg = config.load()
        ui = cfg.setdefault("ui", {})
        ui["theme"] = theme
        cfg["ui"]["language"] = "zh"
        config.save(cfg)

    def _close_window(self, w):
        try:
            for name in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w, name, None)
                if t is not None:
                    t.stop()
            w.close()
            w.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            _pump(self.app, 0.04)
        except Exception:
            pass

    def _make_window(self, theme="dark"):
        self._write_cfg(theme)
        w = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        self.addCleanup(self._close_window, w)
        w.show()
        _pump(self.app, 0.14)
        return w

    def _marks(self, w):
        title_mark = w._titlebar.brand_icon
        side_mark = w._sidebar_brand_icon
        self.assertIsInstance(title_mark, qt_app.BrandIcon)
        self.assertIsInstance(side_mark, qt_app.BrandIcon)
        return (("titlebar", title_mark, w._titlebar), ("sidebar", side_mark, w._sidebar_frame))

    def _rect(self, widget, container) -> QRect:
        tl = widget.mapTo(container, QPoint(0, 0))
        return QRect(tl.x(), tl.y(), widget.width(), widget.height())

    def _physical_rect(self, widget, window) -> QRect:
        """Logical widget rect mapped onto the (possibly hi-DPI) window grab."""
        rect = self._rect(widget, window)
        dpr = window.devicePixelRatioF()
        x = int(round(rect.x() * dpr))
        y = int(round(rect.y() * dpr))
        return QRect(x, y, max(1, int(round(rect.width() * dpr))),
                     max(1, int(round(rect.height() * dpr))))

    def _physical_size(self, widget) -> tuple[int, int]:
        dpr = widget.devicePixelRatioF()
        return (int(round(widget.width() * dpr)), int(round(widget.height() * dpr)))

    def _assert_rect_inside(self, widget, container, msg):
        self.assertTrue(widget.isVisible(), msg + " not visible")
        self.assertGreater(widget.width(), 0, msg + " zero width")
        self.assertGreater(widget.height(), 0, msg + " zero height")
        rect = self._rect(widget, container)
        self.assertTrue(container.rect().contains(rect),
                        "%s outside container: %r not in %r" % (msg, rect, container.rect()))
        self.assertFalse(widget.visibleRegion().isEmpty(), msg + " clipped/empty visible region")

    def _assert_mark_layout(self, w, msg=""):
        bar = w._titlebar
        side = w._sidebar_frame
        title_mark = w._titlebar.brand_icon
        side_mark = w._sidebar_brand_icon
        # Exact logical sizes chosen for the two brand surfaces.
        self.assertEqual((title_mark.width(), title_mark.height()), (24, 24), msg)
        self.assertEqual((side_mark.width(), side_mark.height()), (44, 44), msg)
        for label, mark, container in (("titlebar", title_mark, bar), ("sidebar", side_mark, side)):
            self.assertEqual(mark.objectName(), "BrandIcon")
            self.assertEqual(mark.sizeHint(), QSize(mark.width(), mark.height()))
            self.assertEqual(mark.minimumSizeHint(), QSize(mark.width(), mark.height()))
            self.assertEqual(mark.focusPolicy(), Qt.FocusPolicy.NoFocus)
            self.assertTrue(mark.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents),
                            label + " brand icon would swallow title-bar drag/clicks")
            self._assert_rect_inside(mark, container, "%s %s brand icon" % (msg, label))
            self.assertTrue(mark.isVisible(), "%s %s brand icon hidden" % (msg, label))
            self.assertEqual(mark.theme(), w._native_theme, "%s %s mark theme" % (msg, label))

        # Title bar: brand icon is leftmost, before the existing gold diamond
        # and title; the title, theme entry and window buttons stay untouched.
        tm = self._rect(title_mark, bar)
        dot = bar.findChild(QLabel, "TitleDot")
        self.assertIsNotNone(dot)
        self.assertTrue(dot.isVisible())
        self.assertTrue(bar.title.isVisible())
        dr = self._rect(dot, bar)
        tr = self._rect(bar.title, bar)
        self.assertLessEqual(tm.right(), dr.left(), "%s brand icon overlaps TitleDot" % msg)
        self.assertLess(dr.right(), tr.left(), msg + " title dot overlaps title")
        self.assertFalse(tm.intersects(tr), msg + " brand icon overlaps title label")
        self.assertLess(tm.left(), 20, "%s brand icon not at left edge: x=%d" % (msg, tm.left()))
        # Nothing visible in the title bar is covered by the icon.
        for widget in list(bar.findChildren(QLabel)) + list(bar.findChildren(QPushButton)):
            if widget is title_mark or not widget.isVisible():
                continue
            self.assertFalse(tm.intersects(self._rect(widget, bar)),
                             "%s brand icon covers %s %r" % (msg, widget.objectName(), widget.text()))
        sw = bar.theme_switch
        self._assert_rect_inside(sw, bar, msg + " theme entry")
        self.assertFalse(tm.intersects(self._rect(sw, bar)), msg + " brand icon covers theme entry")
        controls = [b for b in bar.findChildren(QPushButton) if b not in sw.buttons().values()]
        self.assertGreaterEqual(len(controls), 3, msg + " window controls missing")
        for btn in controls:
            self.assertFalse(tm.intersects(self._rect(btn, bar)),
                             "%s brand icon covers window control %r" % (msg, btn.text()))
        sx, _sy, swd, _sh = self._rect(sw, bar).getRect()
        self.assertLessEqual(sx + swd, min(self._rect(b, bar).left() for b in controls),
                             msg + " theme controls collide with window buttons")
        self.assertGreater(sx, tr.right(), msg + " theme entry overlaps title")

        # Sidebar: larger stacked brand lockup above the unchanged CSP text.
        sm = self._rect(side_mark, side)
        logo = side.findChild(QLabel, "SidebarLogo")
        sub = side.findChild(QLabel, "SidebarSub")
        self.assertEqual(logo.text(), "CSP")
        self.assertTrue(sub.text().startswith("CONVENIENT SILVER"))
        lr = self._rect(logo, side)
        sr = self._rect(sub, side)
        self.assertLessEqual(sm.bottom(), lr.top(), "%s sidebar icon overlaps CSP wordmark" % msg)
        self.assertFalse(sm.intersects(lr), msg + " brand icon overlaps sidebar logo")
        self.assertFalse(sm.intersects(sr), msg + " brand icon overlaps sidebar subtext")
        for widget in list(side.findChildren(QLabel)) + list(side.findChildren(QPushButton)):
            if not widget.isVisible():
                continue
            self.assertFalse(sm.intersects(self._rect(widget, side)),
                             "%s brand icon overlaps sidebar item %r" % (msg, widget.objectName() or widget.text()))
        for btn in w.nav_btns:
            self.assertTrue(btn.isVisible(), msg + " nav button hidden")
            self.assertGreater(self._rect(btn, side).top(), sm.bottom(), msg + " nav starts under brand icon")

    # -------------------------------------------------------------- tests
    def test_brand_mark_reuses_shipped_official_app_icon_asset(self):
        path = qt_app.BRAND_ICON_FILE
        self.assertEqual(os.path.basename(path), "app_256.png")
        self.assertEqual(os.path.dirname(path), qt_app.ASSETS)
        self.assertEqual(os.path.realpath(path),
                         os.path.realpath(os.path.join(ROOT, "gui", "assets", "app_256.png")))
        self.assertTrue(os.path.isfile(path))
        self.assertGreater(os.path.getsize(path), 50_000)
        img = QImage(path)
        self.assertFalse(img.isNull(), "brand asset does not decode")
        self.assertEqual((img.width(), img.height()), (256, 256))
        self.assertTrue(img.hasAlphaChannel())
        # Same artwork family as the window/taskbar/tray icon already shipped.
        ico = os.path.join(qt_app.ASSETS, "app.ico")
        self.assertTrue(os.path.isfile(ico))
        window_icon = QIcon(ico)
        self.assertFalse(window_icon.isNull())
        self.assertIn(QSize(256, 256), window_icon.availableSizes())
        mark = qt_app.BrandIcon(24)
        self.assertTrue(mark.sourceAvailable())
        self.assertFalse(mark._source.isNull())
        self.assertEqual((mark._source.width(), mark._source.height()), (256, 256))
        # No external download / new dependency: only the repo asset is read.
        self.assertTrue(os.path.realpath(path).startswith(os.path.realpath(ROOT)))

    def test_brand_marks_visible_and_layout_clean_in_both_themes(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                w = self._make_window(theme)
                self.assertEqual(w._native_theme, theme)
                self.assertEqual(w._theme_controller.current(), theme)
                marks = self._marks(w)
                self.assertEqual([m[0] for m in marks], ["titlebar", "sidebar"])
                self.assertEqual(len(w.findChildren(qt_app.BrandIcon)), 2)
                self._assert_mark_layout(w, "theme=%s default" % theme)
                # Original copy is preserved (the icon is additive, not a swap).
                self.assertEqual(w._titlebar.title.text(), "CSP · CONVENIENT SILVER PALACE")
                self.assertEqual(w._sidebar_frame.findChild(QLabel, "SidebarLogo").text(), "CSP")

    def test_brand_artwork_is_actually_painted_in_both_themes(self):
        ring_samples = {}
        for theme in ("dark", "light"):
            w = self._make_window(theme)
            full = _as_argb(w.grab().toImage())
            for name, mark, _container in self._marks(w):
                # 1) The widget paints real artwork at the native device-pixel
                #    resolution (36px/66px on a 150% display, not an upscaled
                #    24px/44px bitmap).
                own = _as_argb(mark.grab().toImage())
                expect = self._physical_size(mark)
                self.assertEqual((own.width(), own.height()), expect)
                self.assertGreaterEqual(own.width(), mark.width())
                self._assert_tile_looks_like_official_art(_image_stats(own), "%s %s widget grab" % (theme, name))
                # 2) It is visibly composited in the real full-window frame
                #    (catches hidden/transparent/occluded-by-parent cases).
                rect = self._physical_rect(mark, w)
                crop = _as_argb(full.copy(rect))
                self.assertEqual((crop.width(), crop.height()), expect)
                self._assert_tile_looks_like_official_art(_image_stats(crop), "%s %s window crop" % (theme, name))
                # Frame hairline differs per theme: gold on Moonlit, bronze on Daylight.
                ring_samples[(theme, name)] = crop.pixelColor(crop.width() // 2, 0).name()
        for name in ("titlebar", "sidebar"):
            self.assertNotEqual(ring_samples[("dark", name)], ring_samples[("light", name)],
                                "%s ring did not follow the theme" % name)

    def test_theme_switch_repaints_brand_marks_live_both_directions(self):
        w = self._make_window("dark")
        sw = w._titlebar.theme_switch
        marks = [m[1] for m in self._marks(w)]
        self.assertEqual([m.theme() for m in marks], ["dark", "dark"])
        before = [_ring_sample(m) for m in marks]

        sw.btn_light.click()
        _pump(self.app, 0.12)
        self.assertEqual(w._theme_controller.current(), "light")
        self.assertEqual(w._native_theme, "light")
        self.assertEqual(_read_json()["ui"]["theme"], "light")
        self.assertEqual([m.theme() for m in marks], ["light", "light"])
        light = [_ring_sample(m) for m in marks]
        self._assert_mark_layout(w, "after dark->light")
        self.assertTrue(all(a != b for a, b in zip(before, light)),
                        "ring colour did not repaint: %r -> %r" % (before, light))

        sw.btn_dark.click()
        _pump(self.app, 0.12)
        self.assertEqual(w._theme_controller.current(), "dark")
        self.assertEqual(_read_json()["ui"]["theme"], "dark")
        self.assertEqual([m.theme() for m in marks], ["dark", "dark"])
        back = [_ring_sample(m) for m in marks]
        self.assertEqual(before, back)
        self._assert_mark_layout(w, "after light->dark")

    def test_minimum_window_size_keeps_both_marks_visible_in_both_themes(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                w = self._make_window(theme)
                self.assertEqual((w.width(), w.height()), (1300, 880))
                self.assertEqual(w.minimumSize(), QSize(1080, 700))
                w.resize(1080, 700)
                _pump(self.app, 0.18)
                self.assertEqual((w.width(), w.height()), (1080, 700))
                self._assert_mark_layout(w, "minimum %dx%d theme=%s" % (1080, 700, theme))
                full = _as_argb(w.grab().toImage())
                for name, mark, _container in self._marks(w):
                    rect = self._physical_rect(mark, w)
                    self.assertTrue(full.rect().contains(rect))
                    self.assertTrue(QRect(0, 0, 1080, 700).contains(self._rect(mark, w)))
                    crop = full.copy(rect)
                    self.assertEqual((crop.width(), crop.height()), self._physical_size(mark))
                    self._assert_tile_looks_like_official_art(_image_stats(crop), "minimum %s %s" % (theme, name))

    def test_brand_marks_stay_visible_on_all_six_native_pages(self):
        w = self._make_window("dark")
        self.assertEqual(w._web_pages, set(), "must exercise default pure-native mode")
        self.assertNotIn("PySide6.QtWebEngineWidgets", sys.modules)
        for width, height in ((1300, 880), (1080, 700)):
            w.resize(width, height)
            _pump(self.app, 0.14)
            for idx in range(6):
                w.nav_btns[idx].click()
                _pump(self.app, 0.07)
                msg = "page=%d size=%dx%d" % (idx, width, height)
                self.assertEqual(w.stack.currentIndex(), idx, msg)
                self.assertTrue(w.stack.isVisible(), msg + " not native stack")
                self._assert_mark_layout(w, msg)
                title_mark = w._titlebar.brand_icon
                side_mark = w._sidebar_brand_icon
                # The marks belong to the chrome outside the page stack, so
                # navigating pages never hides or re-parents them.
                self.assertIs(title_mark.parentWidget(), w._titlebar)
                self.assertIs(side_mark.parentWidget(), w._sidebar_frame)
        self.assertEqual(sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine")), [])

    def test_titlebar_drag_still_works_starting_on_the_brand_icon(self):
        w = self._make_window("dark")
        bar = w._titlebar
        mark = bar.brand_icon
        # Hit-testing at the icon centre must fall through to the title bar.
        center_in_window = mark.mapTo(w, mark.rect().center())
        self.assertIsNot(w.childAt(center_in_window), mark)
        self.assertTrue(mark.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        start = w.pos()
        delta = QPoint(47, 23)
        local = QPointF(mark.mapTo(bar, mark.rect().center()))
        global_start = QPointF(mark.mapToGlobal(mark.rect().center()))
        press = QMouseEvent(QEvent.Type.MouseButtonPress, local, global_start,
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(bar, press)
        _pump(self.app, 0.03)
        self.assertIsNotNone(bar._drag, "press on brand icon did not start title-bar drag")
        move = QMouseEvent(QEvent.Type.MouseMove, local + QPointF(delta),
                           global_start + QPointF(delta), Qt.MouseButton.NoButton,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(bar, move)
        _pump(self.app, 0.05)
        self.assertEqual(w.pos(), start + delta, "window did not follow drag from brand icon")
        release = QMouseEvent(QEvent.Type.MouseButtonRelease, local + QPointF(delta),
                              global_start + QPointF(delta), Qt.MouseButton.LeftButton,
                              Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(bar, release)
        _pump(self.app, 0.03)
        self.assertIsNone(bar._drag, "release did not end drag")
        w.move(start)

    def test_asset_is_shipped_by_packager_and_frozen_selftest(self):
        spec = Path(ROOT, "ConvenientSilverPalace.spec").read_text(encoding="utf-8")
        # The whole gui/assets tree is collected into the frozen _internal tree,
        # so the brand mark travels with the existing window icon.
        pattern = re.compile(
            r'\(os\.path\.join\(DATAS_ROOT,\s*"gui",\s*"assets"\),\s*'
            r'os\.path\.join\("gui",\s*"assets"\)\)')
        self.assertRegex(spec, pattern)
        self.assertIn('"gui", "assets", "app.ico"', spec)
        launcher = Path(ROOT, "gui_launcher.py").read_text(encoding="utf-8")
        self.assertRegex(launcher, r'"gui/assets/app\.ico",\s*"gui/assets/app_256\.png"')
        # Both runtime source and frozen self-test resolve to the same shipped file.
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "gui", "assets", "app_256.png")))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "gui", "assets", "app.ico")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
