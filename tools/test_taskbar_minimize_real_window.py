# -*- coding: utf-8 -*-
"""Real Windows QPA regression for the taskbar minimize / restore toggle.

v1.5.1 regressed the standard taskbar button contract introduced with the
frameless Qt shell: ``win_native_frame`` added only WS_THICKFRAME and
WS_MAXIMIZEBOX, while Qt's FramelessWindowHint also clears WS_MINIMIZEBOX.
With that bit absent Explorer *does* restore a minimized CSP window from the
taskbar but silently ignores a click on the taskbar button of the already
active window (no message reaches the HWND at all).  Adding the bit makes the
real taskbar click deliver ``WM_SYSCOMMAND / SC_MINIMIZE`` again.

This test starts an isolated, real Windows-QPA ``MainWindow`` in a child
process (temporary config, no tray, no hotkey, no timers, no real tasks), and
locks both halves of the contract:

  * the live HWND advertises WS_MINIMIZEBOX (+ WS_THICKFRAME/WS_MAXIMIZEBOX)
    without gaining native WS_CAPTION/WS_SYSMENU chrome; and
  * the exact shell messages observed from a real taskbar click
    (WM_SYSCOMMAND/SC_MINIMIZE then SC_RESTORE) still drive Qt through
    normal -> minimized -> normal, twice, with the window remaining visible
    (taskbar-eligible) and returning to its exact normal rectangle; and
  * the self-drawn minimize/maximize buttons and restore_window/showMinimized
    paths still work on the same real window.

It sends only Win32 window messages to its own child HWND; it does not move
the desktop cursor, touch the real installed CSP, read the real config or send
game input.  The physical taskbar-click evidence is recorded separately in
docs/RESEARCH_CSP_TASKBAR_MINIMIZE_20270101.md.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000
WS_MINIMIZEBOX = 0x00020000
WS_CAPTION_MASK = 0x00C00000
WS_SYSMENU = 0x00080000
REQUIRED_BITS = WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX
GWL_STYLE = -16
GWL_EXSTYLE = -20
WM_SYSCOMMAND = 0x0112
SC_MINIMIZE = 0xF020
SC_RESTORE = 0xF120
SMTO_ABORTIFHUNG = 0x0002


def _child_main(state_path: str, cmd_path: str, cfg_path: str, hold_s: float) -> int:
    """Run one isolated real-QPA MainWindow and report state to JSON files."""
    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    for key in ("SP_WEB_UI", "CSP_WEB_UI", "QTWEBENGINE_REMOTE_DEBUGGING"):
        os.environ.pop(key, None)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["SP_GUI_TEST"] = "1"
    os.environ["SP_NO_HOTKEY"] = "1"
    os.environ["SP_UI_LANG"] = "zh"
    from sc import config, i18n, w32
    config.PATH = cfg_path
    if os.path.exists(cfg_path):
        os.unlink(cfg_path)
    w32.set_dpi_aware()
    i18n.set_language("zh")
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon
    QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)
    from gui import qt_app, qt_theme

    app = QApplication([])
    qt_theme.apply_app_palette(app, "dark")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    win = qt_app.MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        timer = getattr(win, name, None)
        if timer is not None:
            timer.stop()
    win.setWindowTitle("CSP Taskbar Minimize Isolation Test - OWN TEST")
    win.resize(1000, 680)
    win.move(740, 300)
    win.show()
    win.raise_()
    win.activateWindow()

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.IsWindowVisible.restype = wt.BOOL
    user32.IsIconic.argtypes = [wt.HWND]
    user32.IsIconic.restype = wt.BOOL
    user32.IsZoomed.argtypes = [wt.HWND]
    user32.IsZoomed.restype = wt.BOOL
    user32.GetWindowPlacement.argtypes = [wt.HWND, ctypes.c_void_p]

    class WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [("length", wt.UINT), ("flags", wt.UINT), ("showCmd", wt.UINT),
                    ("ptMinPosition", wt.POINT), ("ptMaxPosition", wt.POINT),
                    ("rcNormalPosition", wt.RECT)]

    hwnd = int(win.winId())
    state_file = Path(state_path)
    cmd_file = Path(cmd_path)
    status = {"last_token": None, "last_action": None, "error": None}

    def dump() -> None:
        try:
            rect = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            wp = WINDOWPLACEMENT()
            wp.length = ctypes.sizeof(WINDOWPLACEMENT)
            user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
            titlebar = win._titlebar
            payload = {
                "pid": os.getpid(), "hwnd": hwnd,
                "style": hex(user32.GetWindowLongPtrW(hwnd, GWL_STYLE) & 0xFFFFFFFF),
                "exstyle": hex(user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF),
                "visible": bool(user32.IsWindowVisible(hwnd)),
                "iconic": bool(user32.IsIconic(hwnd)), "zoomed": bool(user32.IsZoomed(hwnd)),
                "rect": [rect.left, rect.top, rect.right, rect.bottom],
                "show_cmd": int(wp.showCmd),
                "normal_rect": [wp.rcNormalPosition.left, wp.rcNormalPosition.top,
                                wp.rcNormalPosition.right, wp.rcNormalPosition.bottom],
                "qt": {"visible": bool(win.isVisible()), "minimized": bool(win.isMinimized()),
                       "maximized": bool(win.isMaximized()), "active": bool(win.isActiveWindow()),
                       "window_state": int(win.windowState().value), "maxed_flag": bool(win._maxed),
                       "geometry": [win.x(), win.y(), win.width(), win.height()]},
                "native_frame": win._native_frame,
                "titlebar_buttons": [b.text() for b in titlebar.window_buttons] if titlebar else [],
                **status,
            }
            tmp = state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, state_file)
        except Exception as exc:  # noqa: BLE001 - report into the same channel
            status["error"] = type(exc).__name__ + ": " + str(exc)

    def poll() -> None:
        try:
            if cmd_file.exists():
                raw = cmd_file.read_text(encoding="utf-8").strip()
                if raw:
                    token, _, action = raw.partition("|")
                    if token != status["last_token"]:
                        status["last_token"] = token
                        status["last_action"] = action
                        if action == "quit":
                            app.quit()
                            return
                        if action == "self_min":
                            win._titlebar.window_buttons[0].click()
                        elif action == "self_max":
                            win._titlebar.window_buttons[1].click()
                        elif action == "restore_window":
                            win.restore_window()
                        elif action == "auto_min":
                            win.showMinimized()
                        else:
                            status["error"] = "unknown action " + action
            dump()
        except Exception as exc:  # noqa: BLE001 - timer must never kill Qt loop
            status["error"] = type(exc).__name__ + ": " + str(exc)

    timer = QTimer()
    timer.timeout.connect(poll)
    timer.start(20)
    dump()
    QTimer.singleShot(int(hold_s * 1000), app.quit)
    rc = app.exec()
    timer.stop()
    dump()
    return int(rc)


@unittest.skipUnless(sys.platform == "win32", "real Windows QPA regression")
class TaskbarMinimizeRealWindowTests(unittest.TestCase):
    child = None
    tmp = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="csp_taskbar_min_")
        base = Path(cls.tmp.name)
        cls.state_path = base / "state.json"
        cls.cmd_path = base / "command.txt"
        cls.cfg_path = base / "config.json"
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "windows"
        env["SP_GUI_TEST"] = "1"
        env["SP_NO_HOTKEY"] = "1"
        env["SP_UI_LANG"] = "zh"
        for key in ("SP_WEB_UI", "CSP_WEB_UI", "QTWEBENGINE_REMOTE_DEBUGGING"):
            env.pop(key, None)
        cls.child = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(Path(__file__).resolve()),
             "--child", str(cls.state_path), str(cls.cmd_path), str(cls.cfg_path), "180"],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        cls.token = 0
        cls.user32 = ctypes.WinDLL("user32", use_last_error=True)
        cls.send_timeout = cls.user32.SendMessageTimeoutW
        cls.send_timeout.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT,
                                     wt.UINT, ctypes.POINTER(ctypes.c_size_t)]
        cls.send_timeout.restype = ctypes.c_size_t
        try:
            cls.initial = cls._wait(lambda s: bool(s) and s.get("pid") == cls.child.pid,
                                    "isolated real MainWindow ready", timeout=40)
        except Exception:
            cls._dump_child_failure()
            cls._stop_child()
            raise

    @classmethod
    def tearDownClass(cls):
        cls._stop_child()
        if cls.tmp is not None:
            cls.tmp.cleanup()

    @classmethod
    def _dump_child_failure(cls):
        print("--- child diagnostics ---", flush=True)
        try:
            if cls.child is not None and cls.child.poll() is not None:
                out, err = cls.child.communicate(timeout=3)
                print((err or b"").decode("utf-8", "replace")[-4000:], flush=True)
            else:
                print("child still running; state:", cls._read(), flush=True)
        except Exception as exc:  # noqa: BLE001
            print("diagnostics failed:", exc, flush=True)

    @classmethod
    def _stop_child(cls):
        child = cls.child
        if child is None:
            return
        try:
            if child.poll() is None:
                try:
                    cls.cmd_path.write_text("quit|quit\n", encoding="utf-8")
                    child.wait(timeout=4)
                except Exception:
                    child.terminate()
                    child.wait(timeout=5)
        finally:
            for stream in (child.stdout, child.stderr):
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass
            cls.child = None

    @classmethod
    def _read(cls):
        try:
            return json.loads(cls.state_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    @classmethod
    def _wait(cls, pred, what, timeout=5.0):
        deadline = time.monotonic() + timeout
        last = {}
        while time.monotonic() < deadline:
            if cls.child is not None and cls.child.poll() is not None:
                raise AssertionError("child exited early rc=%r while waiting for %s" %
                                     (cls.child.returncode, what))
            last = cls._read()
            if last and pred(last):
                return last
            time.sleep(0.02)
        raise AssertionError("timeout waiting for %s; last state=%s" %
                             (what, json.dumps(last, ensure_ascii=False)[:1800]))

    def setUp(self):
        if not getattr(self, "_reset_done", False):
            self._reset_done = True
            st = self._read()
            if st and (st.get("iconic") or st.get("zoomed")):
                self._command("restore_window")
                self._wait(lambda s: not s["iconic"] and not s["zoomed"] and s["qt"]["visible"],
                           "normal reset")

    def _command(self, action, timeout=5.0):
        type(self).token += 1
        token = "t%03d" % self.token
        tmp = self.cmd_path.with_suffix(".tmp")
        tmp.write_text(token + "|" + action + "\n", encoding="utf-8")
        os.replace(tmp, self.cmd_path)
        return self._wait(lambda s: s.get("last_token") == token, "child ack %s" % action, timeout)

    def _send_syscommand(self, wparam):
        hwnd = self._read()["hwnd"]
        result = ctypes.c_size_t(0)
        ctypes.set_last_error(0)
        ok = self.send_timeout(hwnd, WM_SYSCOMMAND, wparam, 0, SMTO_ABORTIFHUNG, 3000,
                               ctypes.byref(result))
        self.assertTrue(ok, "SendMessageTimeout(WM_SYSCOMMAND %#x) failed gle=%r" %
                        (wparam, ctypes.get_last_error()))

    def _assert_style_contract(self, st):
        style = int(st["style"], 16)
        self.assertEqual(style & REQUIRED_BITS, REQUIRED_BITS,
                         "HWND style %s lacks WS_THICKFRAME/WS_MAXIMIZEBOX/WS_MINIMIZEBOX" % st["style"])
        self.assertTrue(style & WS_MINIMIZEBOX,
                        "Explorer taskbar active-click minimize needs WS_MINIMIZEBOX")
        self.assertEqual(style & (WS_CAPTION_MASK | WS_SYSMENU), 0,
                         "must stay a custom frameless window without native caption/sysmenu: %s" % st["style"])

    def _assert_minimized(self, st):
        self.assertTrue(st["iconic"], st)
        self.assertTrue(st["visible"], "minimized HWND must stay visible (taskbar button kept)")
        self.assertEqual(st["show_cmd"], 2, "GetWindowPlacement.showCmd should be SW_SHOWMINIMIZED")
        self.assertLessEqual(st["rect"][0], -32000)
        self.assertTrue(st["qt"]["visible"])
        self.assertTrue(st["qt"]["minimized"])
        self.assertEqual(st["qt"]["window_state"] & 1, 1)
        self._assert_style_contract(st)
        self.assertIsNone(st.get("error"), st.get("error"))

    def _assert_normal(self, st, expected_rect):
        self.assertFalse(st["iconic"], st)
        self.assertTrue(st["visible"])
        self.assertEqual(st["show_cmd"], 1, "GetWindowPlacement.showCmd should be SW_SHOWNORMAL")
        self.assertEqual(st["rect"], expected_rect, "normal rectangle must be restored exactly")
        self.assertTrue(st["qt"]["visible"])
        self.assertFalse(st["qt"]["minimized"])
        self.assertEqual(st["qt"]["window_state"] & 1, 0)
        self._assert_style_contract(st)
        self.assertIsNone(st.get("error"), st.get("error"))

    def test_01_real_window_carries_taskbar_minimize_box_without_native_chrome(self):
        st = self._read()
        self.assertEqual(st["pid"], self.child.pid)
        self.assertEqual(st["hwnd"], self.initial["hwnd"])
        self.assertTrue(st["visible"])
        self.assertFalse(st["iconic"])
        self._assert_style_contract(st)
        self.assertEqual(len(st["titlebar_buttons"]), 3)
        self.assertEqual(st["titlebar_buttons"][0], "\u2014")
        self.assertIsNotNone(st["native_frame"])
        self.assertTrue(st["native_frame"]["applied"], st["native_frame"])
        self.assertIsNone(st["native_frame"]["error"], st["native_frame"])
        # Cross-check from the parent process: the real HWND itself has the bit.
        style_parent = self.user32.GetWindowLongPtrW(wt.HWND(st["hwnd"]), GWL_STYLE) & 0xFFFFFFFF
        self.assertEqual(hex(style_parent), st["style"])
        self.assertTrue(style_parent & WS_MINIMIZEBOX)
        # Same top-level, unowned: keeps its taskbar identity.
        self.user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
        self.user32.GetWindow.restype = wt.HWND
        self.assertFalse(self.user32.GetWindow(wt.HWND(st["hwnd"]), 4))  # GW_OWNER == NULL

    def test_02_shell_minimize_restore_toggle_twice(self):
        normal = self._wait(lambda s: s.get("visible") and not s.get("iconic"),
                            "initial normal window")
        self._assert_normal(normal, normal["rect"])
        normal_rect = normal["rect"]
        for cycle in range(2):
            with self.subTest(cycle=cycle, phase="minimize"):
                self._send_syscommand(SC_MINIMIZE)
                minimized = self._wait(lambda s: s.get("iconic") and s["qt"]["minimized"],
                                       "SC_MINIMIZE -> iconic", timeout=4)
                self._assert_minimized(minimized)
                self.assertEqual(minimized["qt"]["geometry"], normal["qt"]["geometry"])
            with self.subTest(cycle=cycle, phase="restore"):
                self._send_syscommand(SC_RESTORE)
                restored = self._wait(lambda s: not s.get("iconic") and not s["qt"]["minimized"],
                                      "SC_RESTORE -> normal", timeout=4)
                self._assert_normal(restored, normal_rect)
                self.assertTrue(restored["visible"] and restored["qt"]["visible"])

    def test_03_self_drawn_min_max_and_window_helpers_keep_working(self):
        base = self._wait(lambda s: not s.get("iconic") and s.get("visible"), "normal baseline")
        normal_rect = base["rect"]

        ack = self._command("self_min")
        self.assertEqual(ack["last_action"], "self_min")
        minimized = self._wait(lambda s: s.get("last_token") == ack["last_token"] and s.get("iconic"),
                               "self-drawn minimize button -> iconic", timeout=4)
        self._assert_minimized(minimized)

        ack = self._command("restore_window")
        restored = self._wait(lambda s: s.get("last_token") == ack["last_token"] and not s.get("iconic")
                              and not s["qt"]["minimized"], "restore_window -> normal", timeout=4)
        self._assert_normal(restored, normal_rect)

        ack = self._command("self_max")
        zoomed = self._wait(lambda s: s.get("last_token") == ack["last_token"] and s.get("zoomed")
                            and s["qt"]["maximized"], "self-drawn maximize button -> zoomed", timeout=4)
        self._assert_style_contract(zoomed)
        self.assertTrue(zoomed["qt"]["maxed_flag"])
        self.assertGreaterEqual(zoomed["rect"][2] - zoomed["rect"][0], normal_rect[2] - normal_rect[0])

        ack = self._command("self_max")
        unzoomed = self._wait(lambda s: s.get("last_token") == ack["last_token"] and not s.get("zoomed")
                              and not s["qt"]["maximized"], "self-drawn maximize button -> restored", timeout=4)
        self._assert_normal(unzoomed, normal_rect)
        self.assertFalse(unzoomed["qt"]["maxed_flag"])

        # The auto-task path calls showMinimized() directly; restore_window must
        # bring the same visible/taskbar-eligible window back like the tray does.
        ack = self._command("auto_min")
        auto = self._wait(lambda s: s.get("last_token") == ack["last_token"] and s.get("iconic"),
                          "showMinimized (auto-minimize path) -> iconic", timeout=4)
        self._assert_minimized(auto)
        ack = self._command("restore_window")
        back = self._wait(lambda s: s.get("last_token") == ack["last_token"] and not s.get("iconic")
                          and s["qt"]["visible"] and not s["qt"]["minimized"],
                          "auto restore_window -> normal", timeout=4)
        self._assert_normal(back, normal_rect)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--child":
        # --child <state> <command> <temp config> <hold seconds>
        raise SystemExit(_child_main(sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])))
    unittest.main(verbosity=2)
