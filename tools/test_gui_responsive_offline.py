"""Offscreen test: the periodic status poll never blocks the Qt event loop.

We make detection artificially slow (0.4 s) and verify that a 30 ms UI timer
still fires while detection is in flight, and that the poll passes a captured
frame with ocr_fallback=False (no multi-second OCR, no focus theft).
"""
from __future__ import annotations

import os
import sys
import threading
import time
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ["SP_UI_LANG"] = "zh"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sc import i18n  # noqa: E402


def main():
    app = QApplication([])
    i18n.set_language("zh")
    from gui.qt_app import MainWindow
    w = MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()
    assert w.t_status.interval() == 2500

    class FakeGame:
        alive = True

        def client(self):
            return (0, 0, 1538, 870)

        def is_visible(self):
            return True

        def frame(self, focus=True):
            return np.zeros((8, 8, 3), dtype=np.uint8)

    w.game = FakeGame()
    entered = threading.Event()
    finished = threading.Event()
    calls = []

    def slow_detect(g, frame=None, ocr_fallback=True, focus=True):
        entered.set()
        calls.append({"frame": frame, "ocr_fallback": ocr_fallback, "focus": focus})
        time.sleep(0.4)
        finished.set()
        return "world"

    beat = {"fired": False, "at": None}
    t0 = time.perf_counter()

    def heartbeat():
        beat["fired"] = True
        beat["at"] = time.perf_counter() - t0

    with mock.patch("sc.screens.detect", slow_detect):
        # tick_status itself must return immediately.
        s = time.perf_counter()
        w.tick_status()
        assert time.perf_counter() - s < 0.05, "tick_status blocked the caller"
        QTimer.singleShot(30, heartbeat)
        QTimer.singleShot(750, app.quit)
        app.exec()

    assert entered.is_set(), "detector was never called"
    assert finished.is_set(), "detector did not finish"
    assert beat["fired"] and beat["at"] is not None and beat["at"] < 0.4, beat
    assert not w._status_running
    assert calls and calls[0]["frame"] is not None
    assert calls[0]["ocr_fallback"] is False
    assert w.c_screen.val.text() == "游戏世界", w.c_screen.val.text()
    w.close()
    app.quit()
    print("test_gui_responsive_offline OK; heartbeat at", round(beat["at"], 3), "s")
    print("status:", w.c_win.val.text(), "/", w.c_screen.val.text(), "/", w.c_screen.sub.text())


if __name__ == "__main__":
    main()
