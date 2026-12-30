"""Real MainWindow + WebEngine test: web theme clicks drive the native shell.

Run with the isolated WebEngine venv:

    F:\\bsp\\research\\webengine-spike\\venv\\Scripts\\python.exe -X utf8 tools\\test_web_native_theme_offline.py

Isolation: temporary config.json + generated local backdrop image (temp dir),
synthetic preview frames, offscreen QPA, no tray icon/hotkey/game/tasks.  A
real ``MainWindow`` with ``SP_WEB_UI=overview`` is driven through the page's
own theme buttons (DOM click -> cspTheme.set_theme -> shared ThemeController).
Asserts the native Qt shell follows immediately, only ui.theme is persisted,
and a persistence failure rolls back BOTH the web page and the native shell.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ["SP_UI_LANG"] = "zh"
os.environ["SP_WEB_UI"] = "overview"
os.environ.pop("CSP_WEB_UI", None)
os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if sys.prefix != sys.base_prefix:
    _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
    if os.path.isdir(_base_site) and _base_site not in sys.path:
        sys.path.append(_base_site)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from sc import config, i18n  # noqa: E402

TMP = tempfile.mkdtemp(prefix="csp_web_native_theme_")
config.PATH = os.path.join(TMP, "config.json")
CHECKS: list[tuple[bool, str]] = []


def check(cond, msg: str) -> bool:
    CHECKS.append((bool(cond), msg))
    if not cond:
        print("FAIL:", msg, flush=True)
    return bool(cond)


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def js(page, code: str, timeout: float = 8.0):
    box = {}
    page.runJavaScript(code, 0, lambda v: box.setdefault("v", v))
    end = time.time() + timeout
    while "v" not in box and time.time() < end:
        QAPP.processEvents()
        time.sleep(0.01)
    return box.get("v")


def doc_attr(page, name: str):
    return js(page, "(function(){var d=document.documentElement; return d ? d.getAttribute(%r) : null;})()" % name)


def wait_until(pred, timeout: float, what: str) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            if pred():
                return True
        except Exception:
            pass
        QAPP.processEvents()
        time.sleep(0.02)
    print("timeout waiting for:", what, flush=True)
    return False


def make_frame(i: int):
    y = np.linspace(0, 255, 180).astype(np.int32)[:, None]
    x = np.linspace(0, 255, 320).astype(np.int32)[None, :]
    arr = np.dstack([np.broadcast_to((x + i * 5) % 256, (180, 320)),
                     np.broadcast_to((y + 20) % 256, (180, 320)),
                     np.broadcast_to(((x // 2 + y // 2) + i * 3) % 256, (180, 320))]).astype(np.uint8)
    return np.ascontiguousarray(arr)


QAPP = None


def read_cfg_file() -> dict:
    with open(config.PATH, encoding="utf-8") as fh:
        return json.load(fh)


def click_theme(page, choice: str) -> None:
    js(page, "document.querySelector('.csp-theme-btn[data-theme-choice=\"%s\"]').click(); true" % choice)


def main() -> int:
    global QAPP
    i18n.set_language("zh")
    backdrop = os.path.join(TMP, "synthetic_backdrop.png")
    img = Image.new("RGB", (180, 120))
    px = img.load()
    for y in range(120):
        for x in range(180):
            px[x, y] = ((x * 2 + 30) % 256, (y * 2 + 60) % 256, (x + y * 2) % 256)
    img.save(backdrop, "PNG")

    from gui.web_host import register_web_scheme
    register_web_scheme()
    QAPP = QApplication.instance() or QApplication([])
    base_palette = QPalette(QAPP.palette())
    base_window = base_palette.color(QPalette.ColorRole.Window)

    from gui import qt_theme, qt_app
    from tasks import gacha as gacha_mod

    # Never read/write real gacha history or create a real tray icon.
    gacha_mod.load_history = lambda *a, **k: {"records": [], "updated": ""}
    QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)

    cfg = config.load()
    cfg["ui"]["theme"] = "dark"
    cfg["ui"]["preview_ms"] = 60
    cfg["ui"]["background_image"] = backdrop
    cfg["ui"]["background_opacity"] = 0.9
    cfg["ui"]["panel_opacity"] = 0.9
    cfg["ui"]["scrim_opacity"] = 0.45
    cfg["ui"]["background_fit"] = "cover"
    cfg["ui"]["background_position"] = "center"
    config.save(cfg)
    original = read_cfg_file()

    w = qt_app.MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()
    host = w.overview_web_host
    bridge = w._overview_bridge
    state = {"n": 0, "running": True}
    timer = QTimer()

    def tick():
        if state["running"]:
            state["n"] += 1
            w.bridge.frame.emit(make_frame(state["n"]))

    timer.setInterval(45)
    timer.timeout.connect(tick)
    timer.start()
    try:
        check(host is not None and bridge is not None, "real MainWindow created the Web overview host/bridge")
        check(w._overview_bridge is bridge and host._theme_controller is w._theme_controller,
              "overview host shares MainWindow's single ThemeController")
        check(w._native_theme == "dark" and w.styleSheet() == qt_theme.DARK_QSS and QAPP.styleSheet() == "",
              "native shell starts dark with the original Moonlit QSS")
        check(wait_until(lambda: doc_attr(host.page, "data-ready") == "1", 20, "overview ready"), "overview page ready")
        check(wait_until(lambda: bridge._preview_active and bridge._frame_count >= 2, 12, "preview frames"),
              "live preview frames are delivered (active=%r frames=%d)" % (bridge._preview_active, bridge._frame_count))
        check(wait_until(lambda: doc_attr(host.page, "data-csp-backdrop") == "active", 10, "backdrop active"),
              "synthetic backdrop is active on the page")
        check(doc_attr(host.page, "data-theme") == "dark", "page starts in dark")
        check(js(host.page, "!!document.querySelector('.csp-theme-btn[data-theme-choice=\"light\"]')") is True,
              "night/day switch exists in the real page")
        check(not host.page.console_messages, "no console messages before switching: %r" % (host.page.console_messages,))

        # Real page click -> cspTheme.set_theme -> shared controller -> native + web.
        click_theme(host.page, "light")
        check(wait_until(lambda: w._native_theme == "light", 6, "native follows light click"),
              "clicking 白天 in the web page immediately switches the native shell to light")
        check(w.styleSheet() == qt_theme.LIGHT_QSS and QAPP.styleSheet() == "",
              "window QSS is the Daylight native stylesheet")
        check(QAPP.palette().color(QPalette.ColorRole.Window).name().lower() == "#f4f1e9",
              "application light palette is applied")
        check(w._theme_controller.current() == "light" and w.cfg["ui"]["theme"] == "light",
              "shared controller/config state is light")
        check(isinstance(w._native_titlebar, dict) and w._native_titlebar.get("theme") == "light",
              "DWM title-bar helper ran for light: %r" % (w._native_titlebar,))
        check("#ece6d8" in w.g_table.horizontalHeader().styleSheet().lower(),
              "native gacha table header follows light")
        check(wait_until(lambda: doc_attr(host.page, "data-theme") == "light", 6, "web light"),
              "web page shows light after the confirmed save")
        check(wait_until(lambda: doc_attr(host.page, "data-csp-theme-persist") == "config", 6, "web persist config"),
              "web page records data-csp-theme-persist=config")
        check(doc_attr(host.page, "data-csp-backdrop") == "active", "backdrop stays active after the switch")
        saved = read_cfg_file()
        changed = sorted(k for k in set(saved["ui"]) | set(original["ui"]) if saved["ui"].get(k) != original["ui"].get(k))
        check(saved["ui"]["theme"] == "light" and changed == ["theme"],
              "persisted config changed ONLY ui.theme (changed=%r)" % (changed,))
        check(saved == {**original, "ui": {**original["ui"], "theme": "light"}},
              "all other config keys/values are preserved byte-for-value")
        fc = bridge._frame_count
        check(wait_until(lambda: bridge._frame_count > fc, 5, "frames continue after light"),
              "preview frames keep flowing after switching to light")
        pump(QAPP, 0.2)
        check(not host.page.console_messages, "no console messages after light switch: %r" % (host.page.console_messages,))

        # Persistence failure: optimistic web switch must roll back, native must stay light.
        def fail(_cfg):
            raise OSError("disk full")

        w._theme_controller._save = fail
        before_file = read_cfg_file()
        click_theme(host.page, "dark")
        check(wait_until(lambda: doc_attr(host.page, "data-csp-theme-persist") == "error", 6, "web rollback error state"),
              "web page reports data-csp-theme-persist=error after the failed save")
        check(wait_until(lambda: doc_attr(host.page, "data-theme") == "light", 6, "web rolled back light"),
              "web page rolls back to the confirmed light theme")
        pump(QAPP, 0.25)
        check(w._native_theme == "light" and w.styleSheet() == qt_theme.LIGHT_QSS and QAPP.styleSheet() == "",
              "native shell stays light (no optimistic native change on failed save)")
        check(QAPP.palette().color(QPalette.ColorRole.Window).name().lower() == "#f4f1e9",
              "light palette stays applied after failed save")
        check(w._theme_controller.current() == "light" and w.cfg["ui"]["theme"] == "light",
              "controller/config remain light after failed save")
        check(isinstance(w._native_titlebar, dict) and w._native_titlebar.get("theme") == "light",
              "DWM title-bar state remains light after failed save")
        check(read_cfg_file() == before_file and before_file["ui"]["theme"] == "light",
              "config file on disk was not modified by the failed save")
        check(not host.page.console_messages, "failed save/rollback produced no console messages: %r" % (host.page.console_messages,))

        # Restore a working writer: a later dark click succeeds for both sides.
        saves = []

        def good_save(new_cfg):
            saves.append(copy.deepcopy((new_cfg.get("ui") or {}).get("theme")))
            with open(config.PATH, "w", encoding="utf-8") as fh:
                json.dump(new_cfg, fh, ensure_ascii=False)

        w._theme_controller._save = good_save
        click_theme(host.page, "dark")
        check(wait_until(lambda: w._native_theme == "dark", 6, "native follows dark"), "native shell returns to dark")
        check(w.styleSheet() == qt_theme.DARK_QSS and QAPP.styleSheet() == "",
              "window QSS returns to the original Moonlit dark")
        check(QAPP.palette().color(QPalette.ColorRole.Window) == base_window,
              "application original palette is restored exactly")
        check(isinstance(w._native_titlebar, dict) and w._native_titlebar.get("theme") == "dark",
              "DWM title-bar state returns to dark")
        check(wait_until(lambda: doc_attr(host.page, "data-theme") == "dark", 6, "web dark"), "web page returns to dark")
        check(wait_until(lambda: doc_attr(host.page, "data-csp-theme-persist") == "config", 6, "web config again"),
              "web page returns to data-csp-theme-persist=config")
        check(saves == ["dark"], "later dark switch persisted through the working writer: %r" % (saves,))
        check(read_cfg_file()["ui"]["theme"] == "dark", "config file is dark after the successful switch")
        check(doc_attr(host.page, "data-csp-backdrop") == "active", "backdrop still active through all switches")
        pump(QAPP, 0.3)
        check(not host.page.console_messages, "zero console messages through the whole web/native theme flow: %r" % (host.page.console_messages,))
    finally:
        state["running"] = False
        timer.stop()
        try:
            bridge.stop()
        except Exception:
            pass
        try:
            host.close()
        except Exception:
            pass
        pump(QAPP, 0.2)
        try:
            w.close()
        except Exception:
            pass
        pump(QAPP, 0.2)

    passed = sum(1 for ok, _ in CHECKS if ok)
    failed = [m for ok, m in CHECKS if not ok]
    print(json.dumps({"ok": passed == len(CHECKS), "passed": passed, "total": len(CHECKS), "failures": failed}, ensure_ascii=False))
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
