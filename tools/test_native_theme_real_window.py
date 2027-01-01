r"""Real top-level window regression for the native dark/light theme.

Run with the isolated WebEngine venv on an interactive Windows desktop:

    F:\bsp\_research\webengine-spike\venv\Scripts\python.exe -X utf8 ^
        tools\test_native_theme_real_window.py --out <evidence-dir>

Unlike the offscreen tests, this starts the real ``MainWindow`` with the
Windows QPA platform, clicks the real Web theme pill with a physical mouse
event, and captures the whole top-level window from the composited desktop.
It asserts pixels for the top custom title bar (including its three custom
window-control buttons) and the entire left sidebar, not just page content.

It also covers:
  * native-only boot from a saved ``ui.theme=light`` in a fresh child process
    (no QtWebEngine import, no Web page involved);
  * real native page navigation while light stays applied;
  * failed persistence rolls back the Web page and leaves the native shell
    (and its whole-window pixels) light;
  * dark -> light -> dark restores the dark chrome pixels and the DWM
    ``DWMWA_USE_IMMERSIVE_DARK_MODE`` value stays restored after Qt QPA's
    deferred style sync (the old one-shot DWM write was overwritten to 0);
  * zero Web console messages.

Isolation: a temporary config.json, no hotkey/tray, synthetic failure only;
never reads/writes the real config, real gacha history, game or other trees.
The screen capture is cropped from ``ImageGrab.grab(all_screens=True)`` using
the physical HWND rectangle from Win32, and this test brings only its own HWND
to the top for each capture/click (other research windows may share the
desktop).
"""
from __future__ import annotations

import argparse
import copy
import ctypes
import ctypes.wintypes as wt
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _env_clean_real_platform() -> None:
    for key in ("QT_QPA_PLATFORM", "QTWEBENGINE_REMOTE_DEBUGGING", "CSP_WEB_UI"):
        os.environ.pop(key, None)
    os.environ["SP_GUI_TEST"] = "1"
    os.environ["SP_NO_HOTKEY"] = "1"
    os.environ["SP_UI_LANG"] = "zh"


def _env_native_only() -> None:
    _env_clean_real_platform()
    os.environ.pop("SP_WEB_UI", None)


def _env_overview() -> None:
    _env_clean_real_platform()
    os.environ["SP_WEB_UI"] = "overview"


class Checks:
    def __init__(self):
        self.items: list[dict] = []

    def require(self, cond: bool, name: str, detail=None) -> bool:
        entry = {"name": name, "ok": bool(cond)}
        if detail is not None:
            entry["detail"] = detail
        self.items.append(entry)
        if not cond:
            raise AssertionError("%s%s" % (name, (": %r" % (detail,)) if detail is not None else ""))
        return True

    def result(self) -> dict:
        return {"ok": all(i["ok"] for i in self.items), "passed": sum(1 for i in self.items if i["ok"]),
                "total": len(self.items), "checks": self.items}


# --------------------------------------------------------------------------- Win32 helpers
class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _win_rect(hwnd: int) -> dict:
    r = RECT()
    ok = ctypes.windll.user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(r))
    return {"ok": bool(ok), "left": int(r.left), "top": int(r.top), "right": int(r.right),
            "bottom": int(r.bottom), "width": int(r.right - r.left), "height": int(r.bottom - r.top)}


def _dwm_get(hwnd: int, attr: int):
    v = ctypes.c_int(-99)
    hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), wt.DWORD(attr), ctypes.byref(v),
                                                    wt.DWORD(ctypes.sizeof(v)))
    return int(hr), (int(v.value) if hr == 0 else None)


def _dwm_extended_bounds(hwnd: int) -> dict:
    r = RECT()
    hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), wt.DWORD(9), ctypes.byref(r),
                                                    wt.DWORD(ctypes.sizeof(r)))
    if hr != 0:
        return {"hr": int(hr)}
    return {"hr": 0, "left": int(r.left), "top": int(r.top), "right": int(r.right),
            "bottom": int(r.bottom), "width": int(r.right - r.left), "height": int(r.bottom - r.top)}


def _bring_to_front(hwnd: int) -> None:
    """Topmost only for our own HWND; pointer-width HWND_TOPMOST is (HWND)-1."""
    u = ctypes.windll.user32
    u.ShowWindow(wt.HWND(hwnd), 5)  # SW_SHOW
    # NOSIZE|NOMOVE|SHOWWINDOW; never move/resize or touch another process.
    u.SetWindowPos(wt.HWND(hwnd), wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
    u.SetForegroundWindow(wt.HWND(hwnd))


def _drop_topmost(hwnd: int) -> None:
    try:
        ctypes.windll.user32.SetWindowPos(wt.HWND(hwnd), wt.HWND(-2), 0, 0, 0, 0,
                                          0x0001 | 0x0002 | 0x0004 | 0x0010)
    except Exception:
        pass


def _pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def _js(app, page, code: str, timeout: float = 8.0):
    box = {}
    page.runJavaScript(code, 0, lambda v: box.setdefault("v", v))
    end = time.time() + timeout
    while "v" not in box and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    return box.get("v")


def _doc_attr(app, page, name: str):
    return _js(app, page, "(function(){var d=document.documentElement;return d?d.getAttribute(%r):null;})()" % name)


def _wait(app, pred, timeout: float, what: str) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            if pred():
                return True
        except Exception:
            pass
        app.processEvents()
        time.sleep(0.02)
    print("TIMEOUT waiting for", what, flush=True)
    return False


def _window_meta(win, hwnd: int) -> dict:
    u = ctypes.windll.user32
    style = u.GetWindowLongPtrW(wt.HWND(hwnd), -16) & 0xFFFFFFFF
    exstyle = u.GetWindowLongPtrW(wt.HWND(hwnd), -20) & 0xFFFFFFFF
    r = _win_rect(hwnd)
    screen = win.screen()
    return {
        "hwnd": hwnd, "visible": bool(u.IsWindowVisible(wt.HWND(hwnd))),
        "iconic": bool(u.IsIconic(wt.HWND(hwnd))), "style": hex(style), "exstyle": hex(exstyle),
        "ws_caption": bool(style & 0x00C00000), "ws_sysmenu": bool(style & 0x00080000),
        "ws_thickframe": bool(style & 0x00040000),
        "ws_maximizebox": bool(style & 0x00010000),
        "ws_minimizebox": bool(style & 0x00020000),
        "window_rect_physical": r, "dwm_extended_bounds": _dwm_extended_bounds(hwnd),
        "dwm_attr_20_readback": _dwm_get(hwnd, 20), "dwm_attr_19_readback": _dwm_get(hwnd, 19),
        "qt_size_logical": [win.width(), win.height()], "qt_dpr": win.devicePixelRatioF(),
        "screen_geometry_logical": [screen.geometry().x(), screen.geometry().y(),
                                    screen.geometry().width(), screen.geometry().height()],
        "screen_dpr": screen.devicePixelRatio(),
        "virtual_screen_physical": [u.GetSystemMetrics(76), u.GetSystemMetrics(77),
                                    u.GetSystemMetrics(78), u.GetSystemMetrics(79)],
    }


def _position_own_window(win, checks: Checks) -> None:
    avail = win.screen().availableGeometry()
    if avail.width() < 1100 or avail.height() < 730:
        raise RuntimeError("interactive work area %dx%d is too small for MainWindow's 1080x700 minimum" %
                           (avail.width(), avail.height()))
    width = min(1360, max(1080, avail.width() - 40))
    height = min(920, max(700, avail.height() - 40))
    win.resize(width, height)
    win.move(avail.x() + 20, avail.y() + 20)
    checks.require(win.width() == width and win.height() == height,
                   "MainWindow has the expected logical geometry", [win.width(), win.height()])


# --------------------------------------------------------------------------- image/pixel helpers
def _stats(lum):
    import numpy as np
    return {"pixels": int(lum.size), "mean": round(float(lum.mean()), 2),
            "median": round(float(np.median(lum)), 2), "p10": round(float(np.percentile(lum, 10)), 2),
            "p90": round(float(np.percentile(lum, 90)), 2),
            "p95": round(float(np.percentile(lum, 95)), 2),
            "min": round(float(lum.min()), 2), "max": round(float(lum.max()), 2),
            "range": round(float(lum.max() - lum.min()), 2),
            "bright_fraction": round(float((lum > 180).mean()), 4)}


def _luma_crop(arr, box):
    import numpy as np
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, x1 = max(0, min(W - 1, x0)), max(1, min(W, x1))
    y0, y1 = max(0, min(H - 1, y0)), max(1, min(H, y1))
    sub = arr[y0:y1, x0:x1, :]
    return 0.2126 * sub[:, :, 0] + 0.7152 * sub[:, :, 1] + 0.0722 * sub[:, :, 2]


def _widget_rect(win, widget, dpr: float) -> list[int]:
    from PySide6.QtCore import QPoint
    p = widget.mapTo(win, QPoint(0, 0))
    return [int(round(p.x() * dpr)), int(round(p.y() * dpr)),
            int(round((p.x() + widget.width()) * dpr)), int(round((p.y() + widget.height()) * dpr))]


def _capture_window(win, hwnd: int, app, path: Path):
    """Real screen capture of the whole HWND rectangle (not a widget grab)."""
    from PIL import ImageGrab
    import numpy as np
    _bring_to_front(hwnd)
    _pump(app, 0.28)
    full = ImageGrab.grab(all_screens=True)
    u = ctypes.windll.user32
    vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    r = _win_rect(hwnd)
    box = (r["left"] - vx, r["top"] - vy, r["right"] - vx, r["bottom"] - vy)
    crop = full.crop(box)
    if crop.size != (r["width"], r["height"]):
        raise AssertionError("screen crop %r does not equal physical HWND rect %r" %
                             (crop.size, (r["width"], r["height"])))
    arr = np.asarray(crop.convert("RGB"), dtype=np.float32)
    if float(arr.std()) < 5.0 or (r["width"], r["height"]) != (win.width() * win.devicePixelRatioF(),
                                                               win.height() * win.devicePixelRatioF()):
        raise AssertionError("captured region is not our visible window (uniform or wrong size)")
    path.parent.mkdir(parents=True, exist_ok=True)
    crop.save(path)
    return crop, arr


def _measure_window(win, arr) -> dict:
    from PySide6.QtWidgets import QPushButton
    dpr = win.devicePixelRatioF()
    H, W = arr.shape[:2]
    title = win._titlebar
    sidebar = win._sidebar_frame
    t_rect = _widget_rect(win, title, dpr)
    s_rect = _widget_rect(win, sidebar, dpr)
    top_bottom = min(H, t_rect[3] + 1)
    left_right = min(W, s_rect[2] + 1)
    # Only the three minimize/maximize/close controls; the title bar also
    # hosts the two ThemeSwitch buttons, which are covered by the entry tests.
    buttons = [b for b in title.window_buttons if b.isVisible()]
    controls = []
    for b in buttons:
        rect = _widget_rect(win, b, dpr)
        controls.append({"text": b.text(), "rect": rect, "luma": _stats(_luma_crop(arr, rect))})
    return {
        "top_strip": {"rect": [0, 0, W, top_bottom], "luma": _stats(_luma_crop(arr, [0, 0, W, top_bottom]))},
        "titlebar": {"rect": t_rect, "luma": _stats(_luma_crop(arr, t_rect))},
        "left_strip": {"rect": [0, 0, left_right, H], "luma": _stats(_luma_crop(arr, [0, 0, left_right, H]))},
        "sidebar": {"rect": s_rect, "luma": _stats(_luma_crop(arr, s_rect))},
        "whole": {"rect": [0, 0, W, H], "luma": _stats(_luma_crop(arr, [0, 0, W, H]))},
        "window_controls": controls,
        "window_controls_count": len(buttons),
    }


def _require_chrome(checks: Checks, label: str, metrics: dict, theme: str) -> None:
    top = metrics["top_strip"]["luma"]
    title = metrics["titlebar"]["luma"]
    left = metrics["left_strip"]["luma"]
    side = metrics["sidebar"]["luma"]
    controls = metrics["window_controls"]
    if theme == "dark":
        checks.require(top["mean"] < 70 and top["bright_fraction"] < 0.15,
                       "%s: real screen top strip is dark" % label, top)
        checks.require(title["mean"] < 70 and title["bright_fraction"] < 0.15,
                       "%s: real screen custom TitleBar is dark" % label, title)
        checks.require(left["mean"] < 70 and left["bright_fraction"] < 0.15,
                       "%s: real screen left strip (outer margin + Sidebar) is dark" % label, left)
        checks.require(side["mean"] < 70 and side["bright_fraction"] < 0.15,
                       "%s: real screen Sidebar is dark" % label, side)
        checks.require(len(controls) == 3 and all(c["luma"]["median"] < 70 and c["luma"]["range"] > 30 for c in controls),
                       "%s: three custom top-right window buttons have dark surface + visible glyph" % label,
                       [{"text": c["text"], **c["luma"]} for c in controls])
    else:
        checks.require(top["mean"] > 170 and top["bright_fraction"] > 0.75,
                       "%s: real screen top strip is light" % label, top)
        checks.require(title["mean"] > 170 and title["bright_fraction"] > 0.75,
                       "%s: real screen custom TitleBar is light" % label, title)
        checks.require(left["mean"] > 170 and left["bright_fraction"] > 0.75,
                       "%s: real screen left strip (outer margin + Sidebar) is light" % label, left)
        checks.require(side["mean"] > 170 and side["bright_fraction"] > 0.75,
                       "%s: real screen Sidebar is light" % label, side)
        checks.require(len(controls) == 3 and all(c["luma"]["median"] > 170 and c["luma"]["range"] > 30 for c in controls),
                       "%s: three custom top-right window buttons have light surface + visible glyph" % label,
                       [{"text": c["text"], **c["luma"]} for c in controls])


def _environment(win=None, app=None) -> dict:
    from PySide6 import __version__ as pyside_version
    env = {
        "platform": sys.platform, "platform_platform": platform.platform(),
        "python": sys.version.split()[0], "pyside6": pyside_version,
        "executable": sys.executable, "windows_version": list(sys.getwindowsversion()[:3]) if sys.platform == "win32" else None,
        "qpa": (app.platformName() if app is not None else None),
    }
    if win is not None:
        env["device_pixel_ratio"] = win.devicePixelRatioF()
        env["logical_size"] = [win.width(), win.height()]
    return env


# --------------------------------------------------------------------------- child: native-only boot
def run_child_native_only(config_path: str, outdir: Path) -> int:
    from PySide6.QtGui import QFont, QPalette
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon
    from sc import config, i18n, w32
    config.PATH = config_path
    saved_before = Path(config_path).read_bytes()
    from gui import qt_app, qt_theme
    w32.set_dpi_aware()
    i18n.set_language("zh")
    QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)
    app = QApplication([])
    startup_theme = (config.load().get("ui") or {}).get("theme")
    qt_theme.apply_app_theme(app, startup_theme)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    checks = Checks()
    win = None
    report = {"scenario": "native_only_saved_light"}
    try:
        win = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(win, name, None)
            if t is not None:
                t.stop()
        _position_own_window(win, checks)
        win.show()
        win.raise_()
        win.activateWindow()
        hwnd = int(win.winId())
        _bring_to_front(hwnd)
        _pump(app, 0.95)  # let scheduled DWM re-applies settle
        checks.require(startup_theme == "light" and win._native_theme == "light" and
                       win._theme_controller.current() == "light", "native-only boot reads saved ui.theme=light")
        checks.require(win.styleSheet() == qt_theme.LIGHT_QSS, "native-only window stylesheet is LIGHT_QSS")
        checks.require(app.styleSheet() == "", "theme QSS is window-scoped, not process-wide")
        checks.require(app.palette().color(QPalette.ColorRole.Window).name().lower() == "#f4f1e9",
                       "native-only app palette is the light palette")
        checks.require(not win._web_pages and "gui.web_host" not in sys.modules and
                       not any(m.startswith("PySide6.QtWebEngine") for m in sys.modules),
                       "native-only boot created no WebEngine/Web host", sorted(m for m in sys.modules if "WebEngine" in m))
        checks.require(Path(config_path).read_bytes() == saved_before,
                       "native-only boot did not rewrite config.json")
        crop_path = outdir / "light_native_only.png"
        _img, arr = _capture_window(win, hwnd, app, crop_path)
        metrics = _measure_window(win, arr)
        _require_chrome(checks, "native-only saved light", metrics, "light")
        info = win._native_titlebar or {}
        attr = info.get("attribute") or 20
        hr, val = _dwm_get(hwnd, attr)
        checks.require(info.get("theme") == "light" and hr == 0 and val == 0,
                       "native-only light leaves DWM immersive-dark attr=0 after QPA sync", {"info": info, "readback": [hr, val]})
        report.update({"checks": checks.result(), "capture": {"file": str(crop_path), "size": list(_img.size)},
                       "metrics": metrics, "window_meta": _window_meta(win, hwnd),
                       "native_titlebar": info, "environment": _environment(win, app)})
    except Exception as exc:
        report.update({"checks": checks.result(), "error": repr(exc), "traceback": traceback.format_exc()})
    finally:
        try:
            if win is not None:
                hwnd = int(win.winId())
                _drop_topmost(hwnd)
                win.close()
                _pump(app, 0.2)
                if win.tray is not None:
                    win.tray.hide()
        except Exception:
            pass
        app.quit()
    (outdir / "native_only_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = bool(report.get("checks", {}).get("ok")) and "error" not in report
    print("REAL_WINDOW_NATIVE_ONLY " + json.dumps({"ok": ok, "passed": report.get("checks", {}).get("passed"),
                                                   "total": report.get("checks", {}).get("total"),
                                                   "error": report.get("error")}, ensure_ascii=False), flush=True)
    if not ok:
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 1
    return 0


# --------------------------------------------------------------------------- parent: full overview flow
def _json_state(win, app, host, hwnd, config_path: Path, tag: str) -> dict:
    from PySide6.QtGui import QPalette
    info = win._native_titlebar or {}
    attr = info.get("attribute") or 20
    hr, val = _dwm_get(hwnd, attr)
    title = win._titlebar
    return {
        "tag": tag, "native_theme": win._native_theme, "controller": win._theme_controller.current(),
        "config_memory": (win.cfg.get("ui") or {}).get("theme"),
        "config_disk": json.loads(Path(config_path).read_text(encoding="utf-8")).get("ui", {}).get("theme"),
        "win_is_light_qss": win.styleSheet() == __import__("gui.qt_theme", fromlist=["x"]).LIGHT_QSS,
        "app_has_qss": bool(app.styleSheet()),
        "app_palette_window": app.palette().color(QPalette.ColorRole.Window).name(),
        "dwm_readback": {"attribute": attr, "hr": hr, "value": val},
        "native_titlebar_info": info,
        "titlebar_visible": bool(title is not None and title.isVisible()),
        "titlebar_geometry_logical": [title.x(), title.y(), title.width(), title.height()] if title else None,
        "sidebar_object": win._sidebar_frame.objectName() if win._sidebar_frame else None,
        "sidebar_visible": bool(win._sidebar_frame is not None and win._sidebar_frame.isVisible()),
        "sidebar_geometry_logical": [win._sidebar_frame.x(), win._sidebar_frame.y(),
                                     win._sidebar_frame.width(), win._sidebar_frame.height()] if win._sidebar_frame else None,
        "nav_buttons": [b.text().strip() for b in win.nav_btns],
        "current_index": win.stack.currentIndex(), "stack_visible": win.stack.isVisible(),
        "web": {"url": host.page.url().toString(), "data_theme": _doc_attr(app, host.page, "data-theme"),
                "persist": _doc_attr(app, host.page, "data-csp-theme-persist"),
                "CspTheme.get": _js(app, host.page, "window.CspTheme ? window.CspTheme.get() : null"),
                "console": list(getattr(host.page, "console_messages", []))},
        "window": _window_meta(win, hwnd),
    }


def run_parent(outdir: Path, temp_cfg_dir: Path) -> int:
    checks = Checks()
    report = {"scenario": "overview_real_window"}
    _env_overview()
    cfg_path = temp_cfg_dir / "config.json"
    from sc import config
    config.PATH = str(cfg_path)

    # ---- phase 1: pure-native saved light in fresh child process
    if os.path.exists(cfg_path):
        os.remove(cfg_path)
    cfg = config.load()
    cfg["ui"]["theme"] = "light"
    config.save(cfg)
    child_env = os.environ.copy()
    child_env.pop("SP_WEB_UI", None)
    child_env.pop("CSP_WEB_UI", None)
    child_env.pop("QT_QPA_PLATFORM", None)
    child_report_path = outdir / "native_only_report.json"
    if child_report_path.exists():
        child_report_path.unlink()
    child = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve()),
                            "--child-native-only", "--config", str(cfg_path), "--out", str(outdir)],
                           env=child_env, capture_output=True, text=True, timeout=90)
    child_report = {}
    if child_report_path.exists():
        try:
            child_report = json.loads(child_report_path.read_text(encoding="utf-8"))
        except Exception:
            child_report = {}
    checks.require(child.returncode == 0 and child_report.get("checks", {}).get("ok"),
                   "fresh native-only child boots saved ui.theme=light with no WebEngine",
                   {"returncode": child.returncode, "stdout": child.stdout[-1200:], "stderr": child.stderr[-800:]})
    report["native_only"] = child_report

    # ---- phase 2: real overview + physical click -> native shell follows
    if os.path.exists(cfg_path):
        os.remove(cfg_path)
    cfg = config.load()
    cfg["ui"]["theme"] = "dark"
    config.save(cfg)
    original_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QFont, QIcon, QPalette
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon
    from sc import i18n, w32
    from gui import qt_app, qt_theme
    from gui.web_host import register_web_scheme

    w32.set_dpi_aware()
    i18n.set_language("zh")
    register_web_scheme()
    QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)
    app = QApplication([])
    qt_theme.apply_app_theme(app, "dark")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    icon_path = ROOT / "gui" / "assets" / "app.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    win = None
    host = None
    old_cursor = wt.POINT()
    cursor_saved = False
    try:
        win = qt_app.MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(win, name, None)
            if t is not None:
                t.stop()
        _position_own_window(win, checks)
        win.show()
        win.raise_()
        win.activateWindow()
        hwnd = int(win.winId())
        _bring_to_front(hwnd)
        _pump(app, 0.4)
        host = win.overview_web_host
        checks.require(host is not None and win._overview_bridge is not None,
                       "real MainWindow created the overview Web host/bridge")
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-ready") == "1", 25, "overview ready"),
                       "overview page reached data-ready=1")
        _pump(app, 0.55)
        checks.require(sorted(win._web_pages) == [0], "SP_WEB_UI=overview enables only overview; settings is native")

        # ---- DARK initial
        meta0 = _window_meta(win, hwnd)
        checks.require(meta0["visible"] and not meta0["iconic"], "own top-level MainWindow is visible and not minimized")
        # The visible chrome stays custom Qt (no native CAPTION/SYSMENU).  On
        # real Windows the HWND now opts into WS_THICKFRAME/WS_MAXIMIZEBOX and
        # WS_MINIMIZEBOX so Windows itself runs caption drags/Snap and the
        # standard taskbar minimize/restore toggle (see win_native_frame).
        checks.require(not meta0["ws_caption"] and not meta0["ws_sysmenu"] and
                       meta0["ws_thickframe"] and meta0["ws_maximizebox"] and
                       meta0["ws_minimizebox"],
                       "MainWindow keeps no native CAPTION/SYSMENU but exposes WS_THICKFRAME/WS_MAXIMIZEBOX/WS_MINIMIZEBOX for native Snap and taskbar minimize",
                       {"style": meta0["style"], "exstyle": meta0["exstyle"]})
        checks.require(meta0["dwm_extended_bounds"].get("width") == meta0["window_rect_physical"]["width"] and
                       meta0["dwm_extended_bounds"].get("height") == meta0["window_rect_physical"]["height"],
                       "DWM extended frame bounds equal HWND rect (no hidden native border)",
                       {"extended": meta0["dwm_extended_bounds"], "window": meta0["window_rect_physical"]})
        checks.require(win._titlebar is not None and win._titlebar.isVisible() and
                       win._sidebar_frame is not None and win._sidebar_frame.objectName() == "Sidebar" and
                       win._sidebar_frame.isVisible() and len(win.nav_btns) == 6,
                       "real top chrome is custom Qt TitleBar + QFrame#Sidebar with six Nav buttons")
        st_dark = _json_state(win, app, host, hwnd, cfg_path, "dark_initial")
        checks.require(st_dark["native_theme"] == "dark" and st_dark["controller"] == "dark" and
                       st_dark["win_is_light_qss"] is False and st_dark["app_has_qss"] is False and
                       st_dark["config_disk"] == "dark" and
                       st_dark["web"]["data_theme"] == "dark" and st_dark["web"]["persist"] == "config",
                       "initial native+web+disk state is dark", st_dark)
        hr0, val0 = _dwm_get(hwnd, 20)
        checks.require(hr0 == 0 and val0 == 1, "DWM immersive dark-mode readback is 1 for dark initial", [hr0, val0])
        darkness_img, arr = _capture_window(win, hwnd, app, outdir / "dark_overview.png")
        dark_metrics = _measure_window(win, arr)
        _require_chrome(checks, "dark overview", dark_metrics, "dark")
        report["states"] = [st_dark]
        report["metrics"] = {"dark_overview": dark_metrics}

        # ---- physical mouse click on the real Web pill -> LIGHT
        def click_choice(choice: str) -> list[int]:
            nonlocal cursor_saved
            _bring_to_front(hwnd)
            _pump(app, 0.25)
            expr = ("JSON.stringify((function(){var b=document.querySelector('.csp-theme-btn[data-theme-choice=\"" +
                    choice + "\"]');if(!b)return null;var r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})())")
            raw = _js(app, host.page, expr)
            checks.require(raw and raw != "null", "theme pill '%s' exists in the real page" % choice, raw)
            cx, cy = json.loads(raw)
            dpr = win.devicePixelRatioF()
            origin = host.view.mapTo(win, QPoint(0, 0))
            r = _win_rect(hwnd)
            px = int(round(r["left"] + (origin.x() + cx) * dpr))
            py = int(round(r["top"] + (origin.y() + cy) * dpr))
            if not cursor_saved:
                ctypes.windll.user32.GetCursorPos(ctypes.byref(old_cursor))
                cursor_saved = True
            ctypes.windll.user32.SetCursorPos(px, py)
            _pump(app, 0.15)
            ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0)  # LEFTDOWN
            _pump(app, 0.07)
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)  # LEFTUP
            _pump(app, 0.12)
            ctypes.windll.user32.SetCursorPos(old_cursor.x, old_cursor.y)
            return [px, py]

        click_light = click_choice("light")
        checks.require(_wait(app, lambda: win._native_theme == "light", 8, "native light"),
                       "physical click on 白天 switches native MainWindow to light", {"screen_px": click_light})
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-theme") == "light", 8, "web light"),
                       "physical click switches the overview page to light")
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-csp-theme-persist") == "config", 8, "web persist config"),
                       "overview records data-csp-theme-persist=config after light save")
        _pump(app, 0.98)  # all delayed titlebar re-applies plus compositor settle
        st_light = _json_state(win, app, host, hwnd, cfg_path, "light_after_real_click")
        checks.require(st_light["native_theme"] == "light" and st_light["controller"] == "light" and
                       st_light["win_is_light_qss"] is True and st_light["app_has_qss"] is False and
                       st_light["app_palette_window"].lower() == "#f4f1e9" and
                       st_light["config_disk"] == "light" and st_light["web"]["data_theme"] == "light" and
                       st_light["web"]["CspTheme.get"] == "light",
                       "native QSS/palette, controller, disk, and overview all report light", st_light)
        saved_light = json.loads(cfg_path.read_text(encoding="utf-8"))
        expected_light = copy.deepcopy(original_cfg)
        expected_light["ui"]["theme"] = "light"
        checks.require(saved_light == expected_light, "light switch persisted ONLY ui.theme in the isolated config")
        hr_l, val_l = _dwm_get(hwnd, 20)
        checks.require(hr_l == 0 and val_l == 0, "DWM immersive attr=0 for light after QPA sync", [hr_l, val_l])
        win11 = sys.platform == "win32" and sys.getwindowsversion().build >= 22000
        if win11:
            colors = (st_light["native_titlebar_info"].get("colors") or {})
            checks.require(all(colors.get(k, {}).get("applied") for k in ("caption", "text", "border")),
                           "Windows 11 DWM caption/text/border colours applied for light",
                           {"colors": colors, "build": sys.getwindowsversion().build})
        _light_img, arr_light = _capture_window(win, hwnd, app, outdir / "light_overview.png")
        light_metrics = _measure_window(win, arr_light)
        _require_chrome(checks, "light overview", light_metrics, "light")
        report["states"].append(st_light)
        report["metrics"]["light_overview"] = light_metrics
        checks.require(dark_metrics["top_strip"]["luma"]["mean"] + 100 < light_metrics["top_strip"]["luma"]["mean"] and
                       dark_metrics["left_strip"]["luma"]["mean"] + 100 < light_metrics["left_strip"]["luma"]["mean"],
                       "real-screen top and left strips brighten by >100 luma dark->light",
                       {"top_dark": dark_metrics["top_strip"]["luma"]["mean"], "top_light": light_metrics["top_strip"]["luma"]["mean"],
                        "left_dark": dark_metrics["left_strip"]["luma"]["mean"], "left_light": light_metrics["left_strip"]["luma"]["mean"]})

        # ---- native page while light
        win.goto(5)  # settings is native when only overview is Web
        _pump(app, 0.65)
        checks.require(win.stack.currentIndex() == 5 and win.stack.isVisible() and not host.isVisible(),
                       "navigated to native settings page (stack visible, overview Web host hidden)")
        st_native = _json_state(win, app, host, hwnd, cfg_path, "light_native_settings")
        checks.require(st_native["native_theme"] == "light" and st_native["win_is_light_qss"] is True and
                       st_native["app_has_qss"] is False and
                       st_native["current_index"] == 5, "native settings keeps native light theme")
        _nimg, arr_native = _capture_window(win, hwnd, app, outdir / "light_native_settings.png")
        native_metrics = _measure_window(win, arr_native)
        _require_chrome(checks, "light native settings", native_metrics, "light")
        checks.require(native_metrics["whole"]["luma"]["mean"] > 180,
                       "real-screen native settings page is light overall", native_metrics["whole"]["luma"])
        report["states"].append(st_native)
        report["metrics"]["light_native_settings"] = native_metrics

        # ---- failed save rolls Web back to light; native stays light; chrome pixels stay light
        win.goto(0)
        _pump(app, 0.55)

        def fail_save(_cfg):
            raise OSError("synthetic disk full (real-window test)")

        real_save = win._theme_controller._save
        win._theme_controller._save = fail_save
        disk_before_fail = cfg_path.read_bytes()
        click_choice("dark")
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-csp-theme-persist") == "error", 8, "rollback error"),
                       "failed persistence sets data-csp-theme-persist=error in the real page")
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-theme") == "light", 8, "web rolled back light"),
                       "real overview rolls back optimistically painted dark to confirmed light")
        _pump(app, 0.35)
        st_fail = _json_state(win, app, host, hwnd, cfg_path, "light_after_failed_save")
        checks.require(st_fail["native_theme"] == "light" and st_fail["controller"] == "light" and
                       st_fail["win_is_light_qss"] is True and st_fail["app_has_qss"] is False and
                       st_fail["config_disk"] == "light" and
                       st_fail["web"]["data_theme"] == "light",
                       "failed dark save keeps native shell, controller, disk and page light", st_fail)
        checks.require(cfg_path.read_bytes() == disk_before_fail, "failed save did not modify isolated config.json")
        _fimg, arr_fail = _capture_window(win, hwnd, app, outdir / "light_after_failed_save.png")
        fail_metrics = _measure_window(win, arr_fail)
        _require_chrome(checks, "light after failed save", fail_metrics, "light")
        report["states"].append(st_fail)
        report["metrics"]["light_after_failed_save"] = fail_metrics

        # ---- restore writer: physical click dark succeeds and stays dark incl. DWM after QPA sync
        win._theme_controller._save = real_save
        click_dark = click_choice("dark")
        checks.require(_wait(app, lambda: win._native_theme == "dark", 8, "native dark back"),
                       "physical click on 黑夜 returns native MainWindow to dark", {"screen_px": click_dark})
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-theme") == "dark", 8, "web dark back"),
                       "overview returns to dark")
        checks.require(_wait(app, lambda: _doc_attr(app, host.page, "data-csp-theme-persist") == "config", 8, "web config back"),
                       "overview records config persist after dark save")
        _pump(app, 1.02)  # > max reapply delay 700ms + compositor settle
        st_back = _json_state(win, app, host, hwnd, cfg_path, "dark_roundtrip")
        checks.require(st_back["native_theme"] == "dark" and st_back["controller"] == "dark" and
                       st_back["win_is_light_qss"] is False and st_back["app_has_qss"] is False and
                       st_back["app_palette_window"].lower() == "#f3f3f3" and
                       st_back["config_disk"] == "dark" and st_back["web"]["data_theme"] == "dark",
                       "native QSS/palette, controller, disk, and page restored to dark", st_back)
        checks.require(json.loads(cfg_path.read_text(encoding="utf-8")) == original_cfg,
                       "dark return restores original isolated config content exactly")
        hr_d, val_d = _dwm_get(hwnd, 20)
        checks.require(hr_d == 0 and val_d == 1,
                       "DWM immersive attr readback stays 1 for dark after QPA settle (scheduled reapply)",
                       {"hr": hr_d, "value": val_d, "native_titlebar": st_back["native_titlebar_info"]})
        _dimg, arr_back = _capture_window(win, hwnd, app, outdir / "dark_roundtrip_overview.png")
        back_metrics = _measure_window(win, arr_back)
        _require_chrome(checks, "dark roundtrip overview", back_metrics, "dark")
        checks.require(abs(back_metrics["top_strip"]["luma"]["mean"] - dark_metrics["top_strip"]["luma"]["mean"]) < 3.0 and
                       abs(back_metrics["left_strip"]["luma"]["mean"] - dark_metrics["left_strip"]["luma"]["mean"]) < 3.0,
                       "dark roundtrip restores top and left real-screen luma close to initial dark",
                       {"dark_top": dark_metrics["top_strip"]["luma"]["mean"], "back_top": back_metrics["top_strip"]["luma"]["mean"],
                        "dark_left": dark_metrics["left_strip"]["luma"]["mean"], "back_left": back_metrics["left_strip"]["luma"]["mean"]})
        report["states"].append(st_back)
        report["metrics"]["dark_roundtrip_overview"] = back_metrics
        checks.require(not host.page.console_messages, "zero Web console messages through the whole real-window flow",
                       list(host.page.console_messages))
        report["captures"] = {name: str(outdir / name) for name in (
            "dark_overview.png", "light_overview.png", "light_native_settings.png",
            "light_after_failed_save.png", "dark_roundtrip_overview.png", "light_native_only.png")}
        report["environment"] = _environment(win, app)
        report["click_screen_px"] = {"light": click_light, "dark": click_dark}
    except Exception as exc:
        report["error"] = repr(exc)
        report["traceback"] = traceback.format_exc()
    finally:
        if cursor_saved:
            try:
                ctypes.windll.user32.SetCursorPos(old_cursor.x, old_cursor.y)
            except Exception:
                pass
        try:
            if win is not None:
                hwnd = int(win.winId())
                _drop_topmost(hwnd)
                if win.overview_web_host is not None:
                    win.overview_web_host.close()
                win.close()
                _pump(app, 0.25)
                if win.tray is not None:
                    win.tray.hide()
        except Exception:
            pass
        app.quit()

    result = checks.result()
    if os.path.exists(cfg_path) and win is not None:
        result["isolated_config_path"] = str(cfg_path)
    # Child checks count too; keep its own report for its screenshots/metrics.
    if report.get("native_only", {}).get("checks"):
        child_ck = report["native_only"]["checks"]
        report["checks"] = {"ok": result["ok"] and child_ck.get("ok", False),
                            "passed": result["passed"] + child_ck.get("passed", 0),
                            "total": result["total"] + child_ck.get("total", 0),
                            "overview": result["checks"],
                            "native_only": child_ck.get("checks", [])}
    else:
        report["checks"] = result
    if "error" in report:
        report["checks"]["ok"] = False
    (outdir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {"ok": bool(report["checks"].get("ok")) and "error" not in report,
               "passed": report["checks"].get("passed"), "total": report["checks"].get("total"),
               "out": str(outdir), "error": report.get("error")}
    print("REAL_WINDOW_RESULT " + json.dumps(summary, ensure_ascii=False), flush=True)
    if not summary["ok"]:
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Real top-level MainWindow dark/light whole-window regression")
    ap.add_argument("--out", default="", help="directory for screenshots + report (kept on disk)")
    ap.add_argument("--child-native-only", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--config", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if sys.platform != "win32":
        print(json.dumps({"ok": True, "skipped": True, "reason": "real-window test requires Windows"}, ensure_ascii=False))
        return 0
    if args.child_native_only:
        if not args.config or not args.out:
            raise SystemExit("--child-native-only requires --config and --out")
        return run_child_native_only(args.config, Path(args.out).resolve())
    if args.out:
        outdir = Path(args.out).resolve()
        outdir.mkdir(parents=True, exist_ok=True)
        temp_root = Path(tempfile.mkdtemp(prefix="csp_theme_real_cfg_"))
        try:
            return run_parent(outdir, temp_root)
        finally:
            shutil.rmtree(temp_root, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix="csp_native_theme_real_") as td:
        temp_cfg = Path(tempfile.mkdtemp(prefix="csp_theme_real_cfg_"))
        try:
            return run_parent(Path(td), temp_cfg)
        finally:
            shutil.rmtree(temp_cfg, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
