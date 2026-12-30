"""Offline regression: launching from the overview must ignore Qt helper windows."""
from __future__ import annotations

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks import launch  # noqa: E402


class Rect:
    def __init__(self, left, top, right, bottom):
        self.left, self.top, self.right, self.bottom = left, top, right, bottom


class HelperWindow:
    """A Qt top-level helper that must never be restored/focused."""

    def __init__(self, title, handle):
        self._title = title
        self.handle = handle
        self.element_info = types.SimpleNamespace(process_id=2468)
        self.touched = []

    def window_text(self):
        return self._title

    def __getattr__(self, name):
        if name in {"is_minimized", "restore", "set_focus", "descendants"}:
            def touched(*args, **kwargs):
                self.touched.append(name)
                raise AssertionError(f"internal window touched via {name}")

            return touched
        raise AttributeError(name)


class Button:
    def __init__(self):
        self.element_info = types.SimpleNamespace(name="开始游戏")

    def rectangle(self):
        return Rect(1800, 930, 1950, 990)


class MainWindow:
    def __init__(self):
        self._title = "白银之城Global"
        self.handle = 13579
        self.element_info = types.SimpleNamespace(process_id=2468)
        self.called = []

    def window_text(self):
        return self._title

    def is_minimized(self):
        return True

    def restore(self):
        self.called.append("restore")

    def set_focus(self):
        self.called.append("set_focus")

    def descendants(self):
        return [Button()]


main = MainWindow()
helpers = [
    HelperWindow("", 1),
    HelperWindow("QTrayIconMessageWindow", 2),
    HelperWindow("SilverPlaceLauncher", 3),
    HelperWindow("SilverPlaceLauncher", 4),
]
for title in ("", "QTrayIconMessageWindow", "SilverPlaceLauncher"):
    assert launch._is_internal_launcher_window(title)
assert not launch._is_internal_launcher_window("白银之城Global")

logs, clicks, focus = [], [], []
launch.log = lambda msg: logs.append(str(msg))
launch._run = lambda *a, **kw: types.SimpleNamespace(
    stdout="SilverPalaceLauncherGlobal.exe,2468,Console,1,100000\n"
)
launch.time.sleep = lambda _seconds: None
launch.w32.click = lambda x, y: clicks.append((x, y))
launch.w32.is_foreground = lambda _hwnd: False
launch.w32.set_foreground = lambda hwnd: focus.append(hwnd)
sys.modules["pywinauto"] = types.SimpleNamespace(
    Desktop=lambda **kw: types.SimpleNamespace(windows=lambda: [main, *helpers])
)

assert launch.click_start_via_uia() is True
assert main.called == ["restore", "set_focus"], main.called
assert clicks == [(1875, 960)], clicks
assert focus == [13579], focus
assert all(not h.touched for h in helpers), [h.touched for h in helpers]
visible = [line for line in logs if "UIA 窗口" in line]
assert len(visible) == 1 and "白银之城Global" in visible[0], visible
print("PASS launcher main window is the only window restored/focused/clicked")
print("PASS four Qt helper windows (observer/tray/two 1x1) are ignored")
print("ALL LAUNCH WINDOW FILTER TESTS OK")
