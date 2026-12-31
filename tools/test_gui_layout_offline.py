# -*- coding: utf-8 -*-
"""Offline usability/regression checks for the native six-page Qt layout.

These tests drive the real MainWindow QWidget tree on Qt's offscreen platform:
  * explicit window bounds; independent horizontal & vertical resizing never
    snaps back to the old 1080x700 floor;
  * every native page (overview/daily/gacha/independent/log/settings) in both
    Moonlit dark and Daylight light themes, at large, default, small
    non-fullscreen and minimum sizes: controls stay inside their card/page,
    labels wrap instead of clipping, buttons/fields keep usable sizes, dense
    rows reflow by wrapping whole controls;
  * scrollbars appear (and are visible, styled, QTest-draggable) exactly when
    content exceeds the viewport; populated status/stamina/gacha/gather tables
    wrap long text with enough row height and tooltips;
  * long English copy falls back to reachable horizontal scrolling instead of
    silently cutting off the right side.

No game input, real process, network, user config or user logs are touched:
config.PATH points into a TemporaryDirectory, gacha history is in-memory.
Set SP_LAYOUT_SHOTS=<dir> to also save offscreen screenshots for inspection.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)
os.environ.pop("SP_WEB_UI", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication,  # noqa: E402
                               QCheckBox, QComboBox, QFrame, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QScrollBar,
                               QSizeGrip, QSpinBox, QStyle, QStyleOptionSlider,
                               QTableWidget, QTimeEdit, QWidget)

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_ui_layout_")
TMPDIR = TMP.name
config.PATH = os.path.join(TMPDIR, "config_bootstrap.json")

from gui import qt_app, qt_theme  # noqa: E402
from gui.qt_app import (FlowLayout, MainWindow, StatusPanel, WrappingTable,  # noqa: E402
                        resize_hit_code)
from tasks import gacha  # noqa: E402

APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
APP.setFont(QFont("Microsoft YaHei UI", 9))

SHOT_DIR = os.environ.get("SP_LAYOUT_SHOTS", "")
PAGES = ("overview", "daily", "gacha", "independent", "log", "settings")
MIN_W, MIN_H = 900, 600


def _pump(ms: int = 30) -> None:
    end = time.perf_counter() + ms / 1000.0
    while time.perf_counter() < end:
        APP.processEvents()
        # A pure busy loop can spin through processEvents() without letting
        # Qt's posted LayoutRequest / window-expose work run.  Yield briefly
        # so offscreen layout tests are deterministic instead of depending on
        # OS scheduling (the same events arrive immediately in the real GUI
        # event loop).
        remaining = end - time.perf_counter()
        if remaining > 0:
            time.sleep(min(0.002, remaining))


def _handle_rect(bar: QScrollBar) -> QRect:
    opt = QStyleOptionSlider()
    bar.initStyleOption(opt)
    return bar.style().subControlRect(QStyle.CC_ScrollBar, opt,
                                      QStyle.SC_ScrollBarSlider, bar)


def _flow_lines(flow: FlowLayout) -> int:
    """Number of wrapped lines from the actual item geometries."""
    centers = sorted(r.center().y() for r in (it.geometry() for it in flow._items))
    lines = 0
    last = None
    for c in centers:
        if last is None or c - last > 4:
            lines += 1
        last = c
    return lines


class LayoutRegression(unittest.TestCase):
    def setUp(self):
        self._seq = getattr(self, "_seq", 0) + 1
        self._windows = []

    def tearDown(self):
        for w in self._windows:
            try:
                w.close()
            except Exception:
                pass
        self._windows = []
        _pump(10)

    # ------------------------------------------------------------ helpers
    def new_window(self, lang: str = "zh", theme: str = "dark") -> MainWindow:
        self._seq += 1
        config.PATH = os.path.join(TMPDIR, "config_%s_%d.json" % (lang, self._seq))
        cfg = config.load()
        cfg.setdefault("ui", {})["theme"] = theme
        config.save(cfg)
        i18n.set_language(lang)
        w = MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            timer = getattr(w, name, None)
            if timer is not None:
                timer.stop()
        self._windows.append(w)
        w.show()
        _pump(35)
        return w

    def goto(self, w: MainWindow, idx: int) -> None:
        w.nav_btns[idx].click()
        # Showing a previously hidden page can emit several chained
        # LayoutRequest events (scroll area -> page -> card -> wrapped rows).
        # Give the offscreen loop enough real time to finish all of them.
        _pump(150)

    def resize(self, w: MainWindow, width: int, height: int) -> None:
        w.resize(width, height)
        _pump(150)

    def save_shot(self, w: MainWindow, tag: str) -> None:
        if not SHOT_DIR:
            return
        os.makedirs(SHOT_DIR, exist_ok=True)
        path = os.path.join(SHOT_DIR, tag + ".png")
        pm = w.grab()
        self.assertTrue(pm.save(path), "could not save screenshot " + path)
        self.assertEqual((pm.width(), pm.height()), (w.width(), w.height()))

    def populate(self, w: MainWindow) -> None:
        """In-memory realistic records/status/routes/logs; nothing is written."""
        now = datetime.now()

        def rec(name, typ, ban, color, hours, n):
            return {"name": name, "type": typ, "banner": ban, "color": color, "n": n,
                    "time": (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")}

        names = ["测试角色阿尔法", "同池新动机", "旧日角色贝塔", "新辉动机伽马", "长名字测试角色德尔塔"]
        records = []
        for i in range(45):
            records.append(rec(names[i % len(names)] + str(i), "角色",
                               ["限时剧目", "限时独白", "固定剧目", "固定独白"][i % 4],
                               ["blue", "blue", "blue", "purple", "gold"][i % 5],
                               100 + i, i + 1))
        hist = {"uid": "TESTUID", "updated": "2026-12-26 01:02:03", "records": records}
        enriched = gacha.enrich(copy.deepcopy(records))
        w._gacha_records = lambda: (copy.deepcopy(hist), copy.deepcopy(enriched), 180)
        w._gacha_last_view = None
        w.refresh_gacha()

        rows = []
        for i in range(10):
            rows.append({"id": "item%d" % i,
                         "title": "步骤%d：" % i + ["启动游戏并等待进入世界",
                                                   "自动日常（刷取体力 / 红藤秘弈 / 咖啡工坊）",
                                                   "送礼", "奖励领取", "希尔伯特旅馆", "结束"][i % 6],
                         "expected": "预期：" + ("消耗 60 精力，完成 2 轮实战锻炼，领取双倍奖励"
                                                 if i % 2 else "完成并核对状态")})
        w.status_daily.set_plan(rows)
        for i in range(10):
            status = ["ok", "warn", "mismatch", "fail", "running"][i % 5]
            actual = ("实际：消耗 60 精力，完成 2 轮实战锻炼，领取双倍奖励，并核对周积分已满 3000 停止"
                      if i % 2 else "实际：完成，说明：这是较长的实际说明文字用于检查表格列是否被裁切以及能否完整查看")
            w.status_daily.update_event({"type": "result", "id": "item%d" % i, "status": status,
                                         "actual": actual, "detail": "补充细节" if i % 3 == 0 else ""})
        w.status_overview.set_plan(rows[:4])
        for i, r in enumerate(rows[:4]):
            w.status_overview.update_event({"type": "result", "id": r["id"], "status": "ok",
                                            "actual": "实际：已完成；这是概览页也会出现的较长说明文字，需要完整可读"})

        routes = []
        for i in range(4):
            routes.append({"id": "r%d" % i, "route_name": {"zh": "金枝槲寄生 · 桥前区 · 屋顶花园东侧长路线"},
                           "expected": 3 + i, "collected": 2 + i if i else 3, "ok": i not in (1, 3),
                           "error": "节点可能未刷新/被阻挡，请靠近后重试" if i == 3 else ""})
        w.on_gather_result({"routes": routes})

        for i in range(60):
            w._log_buf.append(("2026-12-27 23:59:59", "info" if i % 3 else "warn",
                               "第%d条日志：这是一条比较长的说明文字，用来测试日志页面在窄窗口下能否完整查看而不被裁切。" % i
                               + "x" * (i * 5 % 80)))
        w._render_logs()
        _pump(30)

    # ------------------------------------------------------- core invariants
    def assert_page_readable(self, rootw: QWidget, label: str) -> None:
        """No control/label may be clipped by its card or the page content."""
        checked = 0
        for c in rootw.findChildren(QWidget):
            if not c.isVisible():
                continue
            tn = type(c).__name__
            if tn in ("QScrollBar", "QHeaderView", "QTableCornerButton", "QSizeGrip",
                      "QProgressBar", "QWidget", "QFrame", "QScrollArea") or tn.startswith("QTable"):
                continue
            par = c.parentWidget()
            if par is not None and type(par).__name__ in (
                    "QTableWidget", "QTableView", "QComboBox", "QSpinBox", "QAbstractSpinBox",
                    "QTimeEdit", "QLineEdit", "QPlainTextEdit"):
                continue  # internal sub-control (spinbox line edit etc.)
            checked += 1
            p = c.mapTo(rootw, QPoint(0, 0))
            self.assertGreaterEqual(p.x(), -1, "%s: %s left outside content" % (label, tn))
            self.assertGreaterEqual(p.y(), -1, "%s: %s top outside content" % (label, tn))
            self.assertLessEqual(p.x() + c.width(), rootw.width() + 1,
                                 "%s: %s right clipped: %s" % (label, tn, getattr(c, "text", lambda: "")()[:40]))
            self.assertLessEqual(p.y() + c.height(), rootw.height() + 1,
                                 "%s: %s bottom clipped" % (label, tn))
            if par is not None and par is not rootw and type(par).__name__ in (
                    "QFrame", "QWidget", "StatCard", "StatusPanel", "TitleBar", "ThemeSwitch") and par.objectName() in (
                    "Card", "", "StatCard", "StatusPanel", "ThemeSwitch", "TitleBar"):
                pp = c.mapTo(par, QPoint(0, 0))
                self.assertGreaterEqual(pp.x(), -1, "%s: %s overflows parent left" % (label, tn))
                self.assertGreaterEqual(pp.y(), -1, "%s: %s overflows parent top" % (label, tn))
                self.assertLessEqual(pp.x() + c.width(), par.width() + 1,
                                     "%s: %s overflows parent right (%d+%d>%d)" % (label, tn, pp.x(), c.width(), par.width()))
                self.assertLessEqual(pp.y() + c.height(), par.height() + 1,
                                     "%s: %s overflows parent bottom (%d+%d>%d)" % (label, tn, pp.y(), c.height(), par.height()))

            if isinstance(c, QLabel):
                txt = c.text()
                if not txt:
                    continue
                fm = c.fontMetrics()
                if c.wordWrap():
                    need_h = c.heightForWidth(c.width())
                    self.assertGreaterEqual(c.height() + 1, need_h,
                                            "%s: wrapped label too short: %r have=%d need=%d" % (label, txt[:30], c.height(), need_h))
                    self.assertGreaterEqual(c.width() + 1, c.minimumSizeHint().width(),
                                            "%s: wrapped label narrower than minimum: %r" % (label, txt[:30]))
                elif "<span" not in txt and "<br" not in txt:
                    need_w = fm.horizontalAdvance(txt)
                    self.assertLessEqual(need_w, c.contentsRect().width() + 1,
                                         "%s: label text clipped: %r need=%d have=%d" % (label, txt[:40], need_w, c.contentsRect().width()))
                self.assertGreaterEqual(c.height() + 2, fm.height(),
                                        "%s: label height below font height: %r" % (label, txt[:30]))
            elif isinstance(c, (QPushButton, QCheckBox, QAbstractButton)):
                mh = c.minimumSizeHint()
                self.assertGreaterEqual(c.width(), mh.width(),
                                        "%s: button/check too narrow: %r have=%d min=%d" % (label, c.text()[:36], c.width(), mh.width()))
                self.assertGreaterEqual(c.height(), mh.height(),
                                        "%s: button/check too short: %r have=%d min=%d" % (label, c.text()[:36], c.height(), mh.height()))
                text = c.text()
                if text:
                    self.assertLessEqual(c.fontMetrics().horizontalAdvance(text), c.width() - 4,
                                         "%s: button text wider than control: %r" % (label, text[:36]))
            elif isinstance(c, QComboBox):
                mh = c.minimumSizeHint()
                self.assertGreaterEqual(c.width(), mh.width(),
                                        "%s: combo too narrow: %s" % (label, c.currentText()[:30]))
                self.assertGreaterEqual(c.height(), mh.height(), "%s: combo too short" % label)
                self.assertLessEqual(c.fontMetrics().horizontalAdvance(c.currentText()) + 36, c.width(),
                                     "%s: combo text clipped: %r width=%d" % (label, c.currentText()[:30], c.width()))
            elif isinstance(c, (QSpinBox, QTimeEdit, QLineEdit)):
                mh = c.minimumSizeHint()
                self.assertGreaterEqual(c.width(), min(mh.width(), 40),
                                        "%s: field too narrow: %s" % (label, type(c).__name__))
                self.assertGreaterEqual(c.height() + 3, mh.height(),
                                        "%s: field too short: %s have=%d min=%d" % (label, type(c).__name__, c.height(), mh.height()))
                if isinstance(c, QLineEdit):
                    txt = c.text()
                    if txt:
                        self.assertLessEqual(c.fontMetrics().horizontalAdvance(txt), c.width() - 4,
                                             "%s: line edit text clipped: %r" % (label, txt[:30]))
        self.assertGreater(checked, 5, label + ": unexpectedly few visible controls")

        # Data tables: every row must be at least as tall as Qt's wrapped size hint.
        for t in rootw.findChildren(QTableWidget):
            if not t.isVisible():
                continue
            self.assertIsInstance(t, WrappingTable, label + ": data table should self-fit rows")
            self.assertTrue(t.wordWrap(), label + ": table wordWrap must stay enabled")
            self.assertEqual(t.horizontalScrollMode(), QAbstractItemView.ScrollPerPixel)
            for r in range(t.rowCount()):
                need = t.sizeHintForRow(r)
                self.assertGreaterEqual(t.rowHeight(r), need,
                                        "%s: table row %d too short have=%d need=%d" % (label, r, t.rowHeight(r), need))
            hh = t.horizontalHeader()
            cols = [hh.sectionSize(c) for c in range(t.columnCount())]
            for c, wdt in enumerate(cols):
                self.assertGreaterEqual(wdt, hh.minimumSectionSize(), "%s: table column %d squeezed" % (label, c))

        # FlowLayout: each wrapped control keeps its preferred size and items never overlap.
        flows = rootw.findChildren(FlowLayout)
        for fl in flows:
            self.assertGreater(len(fl._items), 0)
            rects = [it.geometry() for it in fl._items]
            for it, rect in zip(fl._items, rects):
                hint = it.sizeHint()
                self.assertGreaterEqual(rect.width(), hint.width(), label + ": FlowLayout squeezed item width")
                self.assertGreaterEqual(rect.height(), hint.height(), label + ": FlowLayout squeezed item height")
            for i in range(len(rects)):
                for j in range(i + 1, len(rects)):
                    self.assertFalse(rects[i].intersects(rects[j]),
                                     "%s: FlowLayout items %d/%d overlap" % (label, i, j))
        self._last_flow_count = len(flows)

    def drag_scrollbar(self, bar: QScrollBar, label: str) -> int:
        """Drag the scrollbar slider with QTest and return the new value."""
        self.assertTrue(bar.isVisible(), label + ": scrollbar not visible")
        self.assertGreater(bar.maximum(), 0, label + ": scrollbar has no range")
        self.assertGreaterEqual(bar.width(), 8, label + ": scrollbar too thin")
        bar.setValue(0)
        _pump(20)
        h = _handle_rect(bar)
        self.assertFalse(h.isEmpty(), label + ": empty scrollbar handle")
        self.assertGreaterEqual(h.width(), 28 if bar.orientation() == Qt.Horizontal else 6,
                                label + ": handle too small " + str(h))
        self.assertGreaterEqual(h.height(), 28 if bar.orientation() == Qt.Vertical else 6,
                                label + ": handle too small " + str(h))
        start = h.center()
        if bar.orientation() == Qt.Vertical:
            end = QPoint(start.x(), bar.height() - 1)
        else:
            end = QPoint(bar.width() - 1, start.y())
        QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, start)
        self.assertTrue(bar.isSliderDown(), label + ": press did not grab slider")
        QTest.mouseMove(bar, end, 15)
        _pump(35)
        QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, end)
        _pump(45)
        self.assertFalse(bar.isSliderDown(), label + ": slider stayed held")
        self.assertGreater(bar.value(), 0, label + ": QTest drag did not move slider")
        return bar.value()

    # ------------------------------------------------------------- 1. window
    def test_window_resizes_both_axes_with_explicit_bounds(self):
        w = self.new_window("zh", "dark")
        self.assertEqual((w.width(), w.height()), (1300, 880), "default size contract")
        self.assertEqual((w.minimumWidth(), w.minimumHeight()), (MIN_W, MIN_H))
        self.assertGreaterEqual(w.maximumWidth(), 100000)
        self.assertGreaterEqual(w.maximumHeight(), 100000)
        self.assertGreaterEqual(w.maximumWidth(), 3000)
        self.assertGreaterEqual(w.maximumHeight(), 2000)

        # Horizontal-only, vertical-only, diagonal: all independent and sticky.
        for width, height in ((1600, 1000), (1440, 880), (1200, 700), (1024, 720),
                              (1000, 640), (960, 680), (900, 600), (1200, 600),
                              (900, 760), (1500, 640), (910, 610), (1920, 1080)):
            self.resize(w, width, height)
            self.assertEqual((w.width(), w.height()), (width, height),
                             "window did not keep requested size %dx%d" % (width, height))
            self.assertGreaterEqual(w.width(), MIN_W)
            self.assertGreaterEqual(w.height(), MIN_H)
            # Titlebar theme entry + window controls always stay inside the window.
            bar = w._titlebar
            for child in [bar.theme_switch, bar.theme_switch.btn_light,
                          bar.theme_switch.btn_dark] + list(bar.window_buttons):
                self.assertTrue(child.isVisible())
                top_left = child.mapTo(w, QPoint(0, 0))
                self.assertGreaterEqual(top_left.x(), 0)
                self.assertGreaterEqual(top_left.y(), 0)
                self.assertLessEqual(top_left.x() + child.width(), w.width())
                self.assertLessEqual(top_left.y() + child.height(), w.height())
            for name, btn in bar.theme_switch.buttons().items():
                self.assertGreaterEqual(btn.width(), 72)
                self.assertGreaterEqual(btn.height(), 26)
            self.assertGreaterEqual(bar.window_buttons[0].width(), 30)
        # A request below the explicit floor clamps to it, not to the old 1080x700.
        w.resize(500, 300)
        _pump(55)
        self.assertEqual((w.width(), w.height()), (MIN_W, MIN_H))

        # Visible size grip for discoverable diagonal resizing.
        grip = w.findChild(QSizeGrip)
        self.assertIsNotNone(grip)
        self.assertTrue(grip.isVisible())
        self.assertEqual(grip.size().width(), 18)
        self.assertEqual(grip.size().height(), 18)
        gp = grip.mapTo(w, QPoint(0, 0))
        self.assertGreaterEqual(gp.x(), 0)
        self.assertLessEqual(gp.x() + grip.width(), w.width())
        self.assertLessEqual(gp.y() + grip.height(), w.height())
        self.assertGreaterEqual(gp.y(), w.height() - 32)

        # Pure Win32 hit-test mapping: eight borders/corners + interior + maximized.
        W, H = 900, 600
        self.assertEqual(resize_hit_code(W, H, 0, 300), 10)       # HTLEFT
        self.assertEqual(resize_hit_code(W, H, W - 1, 300), 11)   # HTRIGHT
        self.assertEqual(resize_hit_code(W, H, 450, 0), 12)       # HTTOP
        self.assertEqual(resize_hit_code(W, H, 450, H - 1), 15)   # HTBOTTOM
        self.assertEqual(resize_hit_code(W, H, 0, 0), 13)         # HTTOPLEFT
        self.assertEqual(resize_hit_code(W, H, W - 1, 0), 14)     # HTTOPRIGHT
        self.assertEqual(resize_hit_code(W, H, 0, H - 1), 16)     # HTBOTTOMLEFT
        self.assertEqual(resize_hit_code(W, H, W - 1, H - 1), 17) # HTBOTTOMRIGHT
        for x, y in ((6, 6), (W - 7, 6), (6, H - 7), (W - 7, H - 7),
                     (W // 2, H // 2), (200, 300)):
            self.assertEqual(resize_hit_code(W, H, x, y), 0)
        self.assertEqual(resize_hit_code(W, H, 0, 0, maximized=True), 0)
        # Drag code is unchanged: only the theme switch layout became two-line on error.
        self.assertTrue(hasattr(w._titlebar, "mouseMoveEvent"))
        self.assertTrue(hasattr(w, "nativeEvent"))

    # ---------------------------------------------- 2. themes/pages/reflow
    def test_six_pages_reflow_in_dark_and_light_at_all_sizes(self):
        counts = {}
        for theme in ("dark", "light"):
            w = self.new_window("zh", theme)
            self.assertEqual(w.styleSheet(), qt_theme.qss_for(theme))
            self.assertEqual(APP.styleSheet(), "")
            self.populate(w)
            for width, height in ((1600, 1000), (1300, 880), (1080, 700), (1024, 720), (900, 600)):
                self.resize(w, width, height)
                for idx, name in enumerate(PAGES):
                    label = "%s/%s/%dx%d" % (theme, name, width, height)
                    self.goto(w, idx)
                    page = w.stack.currentWidget()
                    self.assertIsInstance(page, QScrollArea, label + ": every page must be scrollable")
                    rootw = page.widget()
                    vp = page.viewport()
                    self.assertTrue(vp.width() > 0 and vp.height() > 0)
                    self.assert_page_readable(rootw, label)
                    hb, vb = page.horizontalScrollBar(), page.verticalScrollBar()

                    # Chinese copy reflows without any horizontal overflow, even at 900x600.
                    if rootw.minimumSizeHint().width() <= vp.width():
                        self.assertEqual(hb.maximum(), 0, label + ": unexpected horizontal overflow")
                        self.assertFalse(hb.isVisible(), label + ": hidden-width horizontal bar")
                        self.assertLessEqual(rootw.width(), vp.width() + 1)
                    else:
                        # If copy/DPI ever makes a page wider, it must be reachable, never clipped.
                        self.assertGreater(hb.maximum(), 0)
                        self.assertTrue(hb.isVisible(), label + ": overflow without visible horizontal bar")

                    # Vertical range is exact and visible whenever content is taller.
                    need_v = max(0, rootw.height() - vp.height())
                    if need_v > 1:
                        self.assertGreater(vb.maximum(), 0, label + ": taller content without scroll range")
                        self.assertTrue(vb.isVisible(), label + ": vertical scrollbar hidden")
                        self.assertEqual(vb.maximum(), need_v, label + ": scroll range != content overflow")
                    if rootw.height() <= vp.height():
                        self.assertEqual(vb.maximum(), 0, label + ": spurious vertical range")

                    if name == "log":
                        # The console is the vertical scroller on this page; long logs stay readable.
                        self.assertGreater(w.console.verticalScrollBar().maximum(), 0)
                    if name == "daily":
                        # Dense plan rows wrap whole controls; narrower window => more lines / taller page.
                        flows = rootw.findChildren(FlowLayout)
                        # 5 dense rows + the daily Stamina recovery row (toggle +
                        # two finite limits) + the Coffee House row.
                        self.assertEqual(len(flows), 7)
                        counts[(width, theme)] = sum(_flow_lines(fl) for fl in flows)
                    self.save_shot(w, "%s_zh_%dx%d_%s" % (theme, width, height, name))
            # Restore dark/cleanup for next window happens in tearDown.

        # The stamina row (13 controls) and action rows actually wrap more at narrow widths.
        self.assertGreater(counts[(900, "dark")], counts[(1300, "dark")],
                           "dense daily rows did not reflow at 900px")
        self.assertGreater(counts[(1024, "dark")], counts[(1600, "dark")],
                           "dense daily rows did not reflow at 1024px")

    # ------------------------------------------- 3. populated tables + logs
    def test_tables_logs_and_status_cells_are_complete_at_small_sizes(self):
        w = self.new_window("zh", "dark")
        self.populate(w)
        for width, height in ((1300, 880), (1080, 700), (1024, 720), (900, 600)):
            label = "populated/%dx%d" % (width, height)
            self.resize(w, width, height)

            self.goto(w, 2)  # gacha: 49 rows incl. grouped headings & images
            rootw = w.stack.currentWidget().widget()
            self.assert_page_readable(rootw, label + "/gacha")
            t = w.g_table
            self.assertEqual(t.rowCount(), 49)
            self.assertEqual((t.verticalScrollBar().maximum() > 0, t.verticalScrollBar().isVisible()), (True, True))
            self.assertEqual(t.item(1, 1).toolTip(), t.item(1, 1).text())
            self.assertEqual(w.g_table_title.text(), "全部记录（按卡池分区）")
            # Internal table scrollbar is real, visible and draggable.
            val = self.drag_scrollbar(t.verticalScrollBar(), label + "/gacha-table-vbar")
            self.assertGreater(val, 0)
            t.verticalScrollBar().setValue(t.verticalScrollBar().maximum())
            _pump(25)
            last = t.visualItemRect(t.item(t.rowCount() - 1, 1))
            self.assertTrue(t.viewport().rect().intersects(last), label + ": last gacha row unreachable")
            self.save_shot(w, "dark_zh_%dx%d_gacha_table_bottom" % (width, height))
            t.verticalScrollBar().setValue(0)

            self.goto(w, 1)  # daily plan + status table
            page = w.stack.currentWidget()
            rootw = page.widget()
            self.assert_page_readable(rootw, label + "/daily")
            self.assertEqual(w.tr_table.rowCount(), 1)
            self.assertGreaterEqual(w.tr_table.rowHeight(0), w.tr_table.sizeHintForRow(0))
            status = w.status_daily.table
            self.assertEqual(status.rowCount(), 10)
            self.assertIn("3000", status.item(1, 3).text())
            self.assertEqual(status.item(1, 3).toolTip(), status.item(1, 3).text())
            if width <= 1080:
                self.assertTrue(status.verticalScrollBar().isVisible(),
                                label + ": wrapped status rows should scroll inside the fixed-height table")
                self.drag_scrollbar(status.verticalScrollBar(), label + "/status-table-vbar")
                status.verticalScrollBar().setValue(status.verticalScrollBar().maximum())
                _pump(25)
                last = status.visualItemRect(status.item(status.rowCount() - 1, 3))
                self.assertTrue(status.viewport().rect().intersects(last), label + ": last status row unreachable")
                status.verticalScrollBar().setValue(0)
            # The page itself scrolls vertically and its QTest-dragged slider shifts content 1:1.
            vb = page.verticalScrollBar()
            self.assertTrue(vb.isVisible())
            dragged = self.drag_scrollbar(vb, label + "/daily-page-vbar")
            self.assertGreater(dragged, 0)
            vb.setValue(vb.maximum())
            _pump(30)
            pos = rootw.mapTo(page.viewport(), QPoint(0, 0))
            self.assertEqual(pos.y(), -vb.value(), label + ": vertical scroll did not move content")
            # Bottom-most control must be inside the viewport at max scroll.
            bottom_widgets = [c for c in rootw.findChildren(QWidget)
                              if c.isVisible() and isinstance(c, (QPushButton, QCheckBox, QComboBox, QSpinBox))
                              and type(c.parentWidget()).__name__ not in ("QTableWidget", "QComboBox", "QSpinBox")]
            bottom_edges = [c.mapTo(rootw, QPoint(0, 0)).y() + c.height() for c in bottom_widgets]
            self.assertLessEqual(max(bottom_edges), vb.value() + page.viewport().height() + 1)
            self.save_shot(w, "dark_zh_%dx%d_daily_bottom" % (width, height))
            vb.setValue(0)
            _pump(20)

            self.goto(w, 3)  # independent / gather result table
            rootw = w.stack.currentWidget().widget()
            self.assert_page_readable(rootw, label + "/independent")
            self.assertEqual(w.gather_table.rowCount(), 4)
            self.assertIn("不符", w.gather_table.item(1, 4).text())
            self.assertEqual(w.gather_table.item(3, 4).toolTip(), w.gather_table.item(3, 4).text())

        # Logs: internal console scrollbar is visible and QTest-draggable; auto-scroll toggles.
        self.resize(w, 1080, 700)
        self.goto(w, 4)
        page = w.stack.currentWidget()
        self.assert_page_readable(page.widget(), "logs")
        console = w.console
        bar = console.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        self.assertTrue(bar.isVisible())
        dragged = self.drag_scrollbar(bar, "log-console-vbar")
        self.assertGreater(dragged, 0)
        self.assertLessEqual(dragged, bar.maximum())

    # ------------------------------------------ 4. scrollbars both directions
    def test_qtest_scrollbars_move_content_on_all_scrollable_pages(self):
        w = self.new_window("zh", "dark")
        self.populate(w)
        self.resize(w, 1080, 700)
        seen = []
        for idx, name in enumerate(PAGES):
            if name == "log":
                continue  # console exercised above
            self.goto(w, idx)
            page = w.stack.currentWidget()
            rootw = page.widget()
            vb = page.verticalScrollBar()
            self.assertTrue(vb.isVisible(), name + ": expected visible vertical scrollbar at 1080x700")
            self.assertGreater(vb.maximum(), 0, name)
            before = vb.value()
            moved = self.drag_scrollbar(vb, name + "-vbar")
            self.assertGreater(moved, before)
            self.assertEqual(rootw.mapTo(page.viewport(), QPoint(0, 0)).y(), -vb.value())
            observed = _handle_rect(vb)
            self.assertGreaterEqual(observed.height(), 28)
            vb.setValue(vb.maximum())
            _pump(25)
            self.assertEqual(rootw.mapTo(page.viewport(), QPoint(0, 0)).y(), -vb.maximum())
            vb.setValue(0)
            seen.append(name)
        self.assertEqual(seen, ["overview", "daily", "gacha", "independent", "settings"])

        # The dark and light stylesheets both style horizontal + vertical handles visibly.
        for theme, qss in (("dark", qt_theme.DARK_QSS), ("light", qt_theme.LIGHT_QSS)):
            for selector in ("QScrollBar:vertical", "QScrollBar:horizontal",
                             "QScrollBar::handle:vertical", "QScrollBar::handle:horizontal",
                             "QScrollBar::handle:vertical:hover", "QScrollBar::handle:horizontal:hover",
                             "QScrollBar::handle:vertical:pressed", "QScrollBar::handle:horizontal:pressed"):
                self.assertIn(selector, qss, "%s missing %s" % (theme, selector))
            self.assertIn("width: 10px", qss)
            self.assertIn("height: 10px", qss)

    # ------------------------------------- 5. English long copy -> scroll, not clip
    def test_english_long_copy_uses_visible_scrollable_fallback(self):
        w = self.new_window("en", "dark")
        self.assertEqual(w.styleSheet(), qt_theme.DARK_QSS)
        self.assertEqual(APP.styleSheet(), "")
        self.populate(w)
        self.resize(w, 1300, 880)
        self.goto(w, 5)
        rootw = w.stack.currentWidget().widget()
        self.assert_page_readable(rootw, "en/1300/settings")
        hb = w.stack.currentWidget().horizontalScrollBar()
        self.assertGreater(hb.maximum(), 0, "English long checkbox labels should overflow scrollably")
        self.assertTrue(hb.isVisible())
        self.save_shot(w, "en_dark_1300x880_settings")

        # At the 900x600 floor several English pages are wider than the viewport.
        # Every overflowing page must expose a visible, draggable horizontal bar.
        self.resize(w, 900, 600)
        overflow = []
        for idx, name in enumerate(PAGES):
            self.goto(w, idx)
            page = w.stack.currentWidget()
            rootw = page.widget()
            label = "en/900/" + name
            self.assert_page_readable(rootw, label)
            hb, vb = page.horizontalScrollBar(), page.verticalScrollBar()
            need_h = max(0, rootw.width() - page.viewport().width())
            if need_h > 1:
                overflow.append(name)
                self.assertGreater(hb.maximum(), 0, label + ": horizontal overflow but zero range")
                self.assertTrue(hb.isVisible(), label + ": horizontal scrollbar not visible")
                self.assertEqual(hb.maximum(), need_h, label + ": horizontal range mismatch")
                self.save_shot(w, "en_dark_900x600_%s_x0" % name)
                # QTest drag the horizontal handle: content shifts left by the new value.
                before_pos = rootw.mapTo(page.viewport(), QPoint(0, 0)).x()
                moved = self.drag_scrollbar(hb, label + "-hbar")
                self.assertGreater(moved, 0)
                self.assertEqual(rootw.mapTo(page.viewport(), QPoint(0, 0)).x(), -hb.value())
                self.assertLess(rootw.mapTo(page.viewport(), QPoint(0, 0)).x(), before_pos)
                hb.setValue(hb.maximum())
                _pump(30)
                self.assertEqual(rootw.mapTo(page.viewport(), QPoint(0, 0)).x(), -hb.maximum())
                # Rightmost visible control is now inside the viewport's right edge.
                rights = []
                for c in rootw.findChildren(QWidget):
                    if not c.isVisible():
                        continue
                    if not isinstance(c, (QPushButton, QCheckBox, QComboBox, QLabel, QSpinBox, QLineEdit)):
                        continue
                    if type(c.parentWidget()).__name__ in ("QTableWidget", "QComboBox", "QSpinBox", "QTimeEdit", "QLineEdit"):
                        continue
                    if isinstance(c, QLabel) and (not c.text() or c.wordWrap()):
                        continue
                    p = c.mapTo(page.viewport(), QPoint(0, 0))
                    rights.append(p.x() + c.width())
                self.assertLessEqual(max(rights), page.viewport().width() + 1,
                                     label + ": far-right control unreachable even at max scroll")
                self.save_shot(w, "en_dark_900x600_%s_xmax" % name)
                hb.setValue(0)
                _pump(20)
            if vb.maximum() > 0:
                self.assertTrue(vb.isVisible(), label + ": vertical scrollbar hidden")
        self.assertIn("settings", overflow)
        self.assertIn("daily", overflow)
        self.assertIn("overview", overflow)
        self.assertGreaterEqual(len(overflow), 4)
        # Logs use FlowLayout for the toolbar and fit horizontally at the floor.
        logs = [name for name in overflow if name == "log"]
        self.assertEqual(logs, [], "log toolbar should wrap rather than scroll horizontally")

    # ------------------------------------------- 6. titlebar error + entry
    def test_titlebar_keeps_theme_entry_uncramped_at_small_widths(self):
        for lang in ("zh", "en"):
            w = self.new_window(lang, "dark")
            bar = w._titlebar
            sw = bar.theme_switch
            for width, height in ((1300, 880), (1080, 700), (960, 640), (900, 600)):
                self.resize(w, width, height)
                # Normal state: decorative brand visible when it fits.
                for btn in (sw.btn_light, sw.btn_dark):
                    self.assertTrue(btn.isVisible())
                    self.assertGreaterEqual(btn.width(), btn.minimumSizeHint().width())
                    self.assertGreaterEqual(btn.width(), 72)
                    self.assertLessEqual(btn.mapTo(w, QPoint(btn.width(), 0)).x(), w.width())
                self.assertEqual(sw.caption.isVisible(), True)
                self.assertGreaterEqual(sw.caption.width(), sw.caption.minimumSizeHint().width(),
                                        "%s %dx%d: caption squeezed" % (lang, width, height))
                if bar.title.isVisible():
                    tx = bar.title.mapTo(bar, QPoint(0, 0)).x()
                    sx = sw.mapTo(bar, QPoint(0, 0)).x()
                    self.assertGreater(sx, tx + bar.title.width())

            # Inline save error must be fully visible without hiding/truncating theme controls.
            self.resize(w, 1080, 700)
            real_save = w._theme_controller._save
            w._theme_controller._save = lambda _cfg: (_ for _ in ()).throw(OSError("disk full"))
            try:
                QTest.mouseClick(sw.btn_light, Qt.LeftButton)
                _pump(50)
                self.assertTrue(sw.error.isVisible())
                self.assertGreaterEqual(sw.error.height(), 18)
                self.assertGreaterEqual(sw.error.width(), sw.error.minimumSizeHint().width())
                self.assertGreaterEqual(sw.error.height() + 2, sw.error.fontMetrics().height())
                ep = sw.error.mapTo(w, QPoint(0, 0))
                self.assertLessEqual(ep.x() + sw.error.width(), w.width())
                self.assertLessEqual(ep.y() + sw.error.height(), w.height())
                self.assertTrue(sw.caption.isVisible())
                self.assertGreaterEqual(sw.caption.width(), sw.caption.minimumSizeHint().width())
                self.assertGreaterEqual(sw.btn_light.width(), sw.btn_light.minimumSizeHint().width())
                self.assertGreaterEqual(sw.btn_dark.width(), sw.btn_dark.minimumSizeHint().width())
                self.assertIs(w.childAt(sw.btn_light.mapTo(w, sw.btn_light.rect().center())), sw.btn_light)
            finally:
                w._theme_controller._save = real_save
            # Error clears and the title returns at large sizes.
            self.resize(w, 1300, 880)
            QTest.mouseClick(sw.btn_light, Qt.LeftButton)
            _pump(40)
            self.assertTrue(sw.error.isHidden())
            self.assertTrue(bar.title.isVisible())
            self.assertGreaterEqual(sw.caption.width(), sw.caption.minimumSizeHint().width())


if __name__ == "__main__":
    unittest.main(verbosity=2)
