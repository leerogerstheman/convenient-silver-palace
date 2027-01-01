# -*- coding: utf-8 -*-
"""Offscreen unit coverage for CSP's native Windows Snap contract.

The real Windows mouse drag / Snap bar / actual style bits are covered by the
companion interactive evidence and tools/test_native_theme_real_window.py.
This file is deterministic and never opens a native window.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_WEB_UI", None)
os.environ.pop("CSP_WEB_UI", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from sc import config, i18n  # noqa: E402
TMP = tempfile.TemporaryDirectory(prefix="csp_native_snap_")
config.PATH = os.path.join(TMP.name, "config.json")
i18n.set_language("zh")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402
from gui import qt_app, qt_theme, win_native_frame  # noqa: E402
from gui.qt_app import MainWindow, TitleBar  # noqa: E402

QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)
APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
APP.setFont(QFont("Microsoft YaHei UI", 9))


def pump(ms: int = 30) -> None:
    end = time.perf_counter() + ms / 1000.0
    while time.perf_counter() < end:
        APP.processEvents()
        time.sleep(0.001)


class NativeSnapHitContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            timer = getattr(cls.win, name, None)
            if timer is not None:
                timer.stop()
        cls.win.resize(1300, 880)
        cls.win.show()
        pump(80)

    @classmethod
    def tearDownClass(cls):
        cls.win.close()
        cls.win.deleteLater()
        pump(20)
        TMP.cleanup()

    def _global_from_win_local(self, x, y):
        return self.win.mapToGlobal(QPoint(int(x), int(y)))

    def _global_center(self, widget):
        return widget.mapToGlobal(widget.rect().center())

    def _code(self, global_point):
        return self.win._native_hit_code(global_point)

    def test_win32_constants_match_native_contract(self):
        self.assertEqual(win_native_frame.HTCAPTION, 2)
        self.assertEqual(win_native_frame.HTMAXBUTTON, 9)
        self.assertEqual(win_native_frame.WM_NCHITTEST, 0x0084)
        self.assertEqual(win_native_frame.WM_NCLBUTTONDOWN, 0x00A1)
        self.assertEqual(win_native_frame.WM_NCLBUTTONUP, 0x00A2)
        self.assertEqual(win_native_frame.WM_NCLBUTTONDBLCLK, 0x00A3)
        self.assertEqual(win_native_frame.WS_THICKFRAME, 0x00040000)
        self.assertEqual(win_native_frame.WS_MAXIMIZEBOX, 0x00010000)
        self.assertEqual(win_native_frame.WS_MINIMIZEBOX, 0x00020000)
        self.assertEqual(win_native_frame.NATIVE_FRAME_STYLE_BITS,
                         win_native_frame.WS_THICKFRAME | win_native_frame.WS_MAXIMIZEBOX
                         | win_native_frame.WS_MINIMIZEBOX)
        self.assertTrue(win_native_frame.native_windows_qpa.__doc__)

    def test_native_frame_style_includes_taskbar_minimize_box(self):
        add_bits = win_native_frame.native_frame_style
        # Actual v1.5.1-baseline real-HWND observations: Qt's frameless style and the
        # old two-bit Snap style.  Both must gain WS_MINIMIZEBOX; dropping it
        # makes Explorer ignore an active taskbar-button click completely.
        self.assertEqual(add_bits(0x96000000), 0x96070000)
        self.assertEqual(add_bits(0x96050000), 0x96070000)
        self.assertEqual(add_bits(0x96070000), 0x96070000)  # idempotent
        styled = add_bits(0x96050000 | 0x00000080)        # unknown bit preserved
        self.assertEqual(styled & 0x00000080, 0x00000080)
        self.assertEqual(styled & win_native_frame.NATIVE_FRAME_STYLE_BITS, 0x00070000)
        # No native chrome is requested: CAPTION/SYSMENU still absent.
        self.assertEqual(styled & (0x00C00000 | 0x00080000), 0)
        self.assertIn("taskbar", (win_native_frame.enable_native_snap_frame.__doc__ or "").lower())
        self.assertIn("minimize", (win_native_frame.enable_native_snap_frame.__doc__ or "").lower())

    def test_offscreen_does_not_claim_native_style(self):
        info = win_native_frame.enable_native_snap_frame(self.win)
        self.assertFalse(info["applied"])
        self.assertIsNone(info["error"])
        self.assertEqual(info["required_bits"], "0x70000")

    def test_titlebar_blank_and_decorative_widgets_are_caption(self):
        tb = self.win._titlebar
        self.assertIsNotNone(tb)
        # Brand mark, dot and title label are decorative: drags started there
        # must reach the native caption exactly like blank title-bar padding.
        for widget in (tb.brand_icon, tb.dot, tb.title):
            self.assertEqual(self._code(self._global_center(widget)),
                             win_native_frame.HTCAPTION, widget)
        local_blank = tb.mapFrom(self.win, QPoint(500, 30))
        self.assertTrue(tb.draggable_at(local_blank))
        self.assertEqual(self._code(self._global_from_win_local(500, 30)),
                         win_native_frame.HTCAPTION)

    def test_titlebar_interactive_children_stay_client(self):
        tb = self.win._titlebar
        # Theme switch is a control, not a drag handle.
        self.assertFalse(tb.draggable_at(tb.theme_switch.mapTo(tb, QPoint(20, 12))))
        self.assertEqual(self._code(self._global_center(tb.theme_switch)), 0)
        # Minimize and close remain ordinary Qt buttons.  Maximize is the
        # special native HTMAXBUTTON hover target.
        expected = [0, win_native_frame.HTMAXBUTTON, 0]
        for button, code in zip(tb.window_buttons, expected):
            local = tb.mapFrom(self.win, button.mapTo(self.win, button.rect().center()))
            self.assertFalse(tb.draggable_at(local), button.text())
            self.assertEqual(self._code(self._global_center(button)), code, button.text())

    def test_footer_status_text_is_caption_but_grip_is_not(self):
        win = self.win
        status_center = self._global_center(win.status)
        self.assertEqual(self._code(status_center), win_native_frame.HTCAPTION)
        # QSizeGrip remains its own visible resize affordance.
        grip_center = self._global_center(win.size_grip)
        self.assertEqual(self._code(grip_center), 0)
        # The invisible outer border still wins over caption at the extreme
        # bottom edge, so six-direction resize behaviour is unchanged.
        bottom_edge = self._global_from_win_local(win.width() // 2, win.height() - 1)
        self.assertEqual(self._code(bottom_edge), 15)

    def test_resize_edges_take_priority_over_titlebar_caption(self):
        win = self.win
        W, H = win.width(), win.height()
        cases = {
            (0, H // 2): 10, (W - 1, H // 2): 11,
            (W // 2, 0): 12, (W // 2, H - 1): 15,
            (0, 0): 13, (W - 1, 0): 14,
            (0, H - 1): 16, (W - 1, H - 1): 17,
        }
        for point, code in cases.items():
            self.assertEqual(self._code(self._global_from_win_local(*point)), code, point)

    def test_points_outside_window_are_client_zero(self):
        self.assertEqual(self._code(self._global_from_win_local(-40, 30)), 0)
        self.assertEqual(self._code(self._global_from_win_local(30, self.win.height() + 40)), 0)

    def test_toggle_max_consults_real_qt_state_not_stale_flag(self):
        class FakeWindow:
            def __init__(self, maximized, stale_flag):
                self._is_max = maximized
                self._maxed = stale_flag
                self.normal_calls = 0
                self.max_calls = 0

            def isMaximized(self):
                return self._is_max

            def showNormal(self):
                self.normal_calls += 1
                self._is_max = False

            def showMaximized(self):
                self.max_calls += 1
                self._is_max = True

        # Real native drag made it maximized while _maxed was still False:
        # first custom-button click must restore, then synchronize the flag.
        fake = FakeWindow(True, False)
        MainWindow.toggle_max(fake)
        self.assertEqual((fake.normal_calls, fake.max_calls), (1, 0))
        self.assertFalse(fake._maxed)
        # Opposite stale case: flag says maximized but Qt state is restored.
        fake = FakeWindow(False, True)
        MainWindow.toggle_max(fake)
        self.assertEqual((fake.normal_calls, fake.max_calls), (0, 1))
        self.assertTrue(fake._maxed)

    def test_change_event_syncs_maximized_flag(self):
        win = self.win
        win.showNormal()
        pump(30)
        win._maxed = False
        win.showMaximized()
        pump(80)
        self.assertTrue(win.isMaximized())
        self.assertTrue(win._maxed)
        win.toggle_max()
        pump(80)
        self.assertFalse(win.isMaximized())
        self.assertFalse(win._maxed)
        win.resize(1300, 880)
        win.showNormal()
        pump(30)


if __name__ == "__main__":
    unittest.main(verbosity=2)
