"""Qt WebEngine integration test + synthetic screenshots for the Overview page.

Run with a PySide6-WebEngine capable interpreter from the CSP root, e.g.:

    F:\\bsp\\_research\\webengine-spike\\venv\\Scripts\\python.exe tools\\test_web_overview_ui_offline.py

What it does (fully offline, synthetic data only):
  * serves ONLY web/overview.* + qwebchannel.js through a private ``csp://app``
    whitelist handler in an off-the-record profile (same boundary as web_host);
  * registers the real OverviewWebBridge as ``cspOverview`` with a fake
    controller and a generated, non-game preview frame (drawn by this file);
  * drives the real page through idle / action error / launch / running daily /
    stop / paused-preview states and checks DOM, keyboard semantics and console;
  * checks no horizontal overflow at 1440x900, 1280x720 and 1280x720 @150% zoom;
  * saves PNG screenshots and a JSON report under _research/ui-overview-build/.

It never imports qt_app, never reads config.json or any user data, never runs
the game, and never opens a network connection.
"""
from __future__ import annotations

import base64
import copy
import io
import json
import os
import random
import re
import sys
import threading
import time
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ["SP_UI_LANG"] = "zh"

# Test-only: a local loopback DevTools endpoint used purely to capture pixels from the
# embedded page surface (production web_host keeps this disabled). The socket is
# bound to 127.0.0.1 on an ephemeral port chosen below.
import socket as _socket
_s = _socket.socket()
_s.bind(("127.0.0.1", 0))
CDP_PORT = _s.getsockname()[1]
_s.close()
os.environ["QTWEBENGINE_REMOTE_DEBUGGING"] = "127.0.0.1:%d" % CDP_PORT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
# In the isolated research venv, expose the host's already installed backend packages
# AFTER the venv's newer PySide6. (Same approach as tools/test_web_logs_offline.py.)
if sys.prefix != sys.base_prefix:
    _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
    if os.path.isdir(_base_site) and _base_site not in sys.path:
        sys.path.append(_base_site)

SHOTS = os.environ.get("CSP_OVERVIEW_SHOTS") or os.path.join(os.path.dirname(ROOT), "_research", "ui-overview-build")
os.makedirs(SHOTS, exist_ok=True)

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QPoint, QSize, Qt, QTimer, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPixmap  # noqa: E402
from PySide6.QtWebChannel import QWebChannel  # noqa: E402
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,  # noqa: E402
                                     QWebEngineUrlRequestInterceptor, QWebEngineUrlRequestJob,
                                     QWebEngineUrlScheme, QWebEngineUrlSchemeHandler)
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gui.web_overview_bridge import OverviewWebBridge  # noqa: E402
from sc import config, i18n  # noqa: E402

WEB_ROOT = os.path.join(ROOT, "web")
WEB_FILES = {
    "overview.html": "text/html; charset=utf-8",
    "overview.css": "text/css; charset=utf-8",
    "overview.js": "text/javascript; charset=utf-8",
    "overview_bridge.js": "text/javascript; charset=utf-8",
    "qwebchannel.js": "text/javascript; charset=utf-8",
    "backdrop.css": "text/css; charset=utf-8",
    "backdrop.js": "text/javascript; charset=utf-8",
    "csp_theme.css": "text/css; charset=utf-8",
    "csp_theme.js": "text/javascript; charset=utf-8",
    "csp_theme_light_overview.css": "text/css; charset=utf-8",
}


# ---------------------------------------------------------------- scheme (before QApplication)
_SCHEME_REGISTERED = False


def register_scheme() -> None:
    global _SCHEME_REGISTERED
    if _SCHEME_REGISTERED:
        return
    # (test harness keeps its loopback CDP endpoint for pixel capture; production pops it)
    scheme = QWebEngineUrlScheme(b"csp")
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.HostAndPort)
    scheme.setDefaultPort(-1)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.LocalScheme
                    | QWebEngineUrlScheme.Flag.LocalAccessAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)
    _SCHEME_REGISTERED = True


def allowed(url: QUrl) -> bool:
    return url.scheme() == "csp" and url.host() == "app" and url.path().lstrip("/") in WEB_FILES


class TestSchemeHandler(QWebEngineUrlSchemeHandler):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.served: list[dict] = []

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802
        url = job.requestUrl()
        path = url.path().lstrip("/")
        if not allowed(url) or "/" in path or "\\" in path or ".." in path:
            self.served.append({"allowed": False, "path": path})
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        try:
            with open(os.path.join(WEB_ROOT, path), "rb") as fh:
                data = fh.read()
        except OSError:
            self.served.append({"allowed": False, "path": path})
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        buf = QBuffer(job)
        buf.setData(QByteArray(data))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(QByteArray(WEB_FILES[path].encode("ascii")), buf)
        self.served.append({"allowed": True, "path": path, "bytes": len(data)})


class RecordingInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.requests: list[dict] = []
        self.blocked: list[dict] = []

    def interceptRequest(self, info) -> None:  # noqa: N802
        url = info.requestUrl()
        rec = {"url": url.toString()[:300], "scheme": url.scheme(), "host": url.host(), "allowed": allowed(url)}
        if len(self.requests) < 500:
            self.requests.append(rec)
        if not rec["allowed"]:
            info.block(True)
            if len(self.blocked) < 100:
                self.blocked.append(rec)


class TestPage(QWebEnginePage):
    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console: list[dict] = []
        self.blocked_navigations: list[str] = []

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID) -> None:  # noqa: N802
        val = getattr(level, "value", None)
        if val is None:
            val = str(level)
        self.console.append({"level": val, "message": str(message)[:600], "line": int(lineNumber), "source": str(sourceID)[-100:]})

    def acceptNavigationRequest(self, url, nav_type, is_main_frame) -> bool:  # noqa: N802
        ok = allowed(url)
        if not ok:
            self.blocked_navigations.append(url.toString()[:300])
        return ok


class OverviewView(QWebEngineView):
    """Top-level test harness rendered on the unused secondary display when available."""

    def __init__(self, bridge, width=1440, height=900):
        super().__init__()
        self.setWindowTitle("CSP Overview UI Test · synthetic data only")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.resize(width, height)
        self.move(-2440, 70)  # secondary display if present; harmless otherwise
        self.loaded = {"done": False, "ok": False}
        self.profile = QWebEngineProfile(self)  # parented unnamed profile => off-the-record
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        try:
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        except Exception:
            pass
        self.handler = TestSchemeHandler(self)
        self.profile.installUrlSchemeHandler(b"csp", self.handler)
        self.interceptor = RecordingInterceptor(self)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        settings = self.profile.settings()
        for name, value in (("LocalContentCanAccessRemoteUrls", False), ("LocalContentCanAccessFileUrls", False),
                            ("JavascriptCanOpenWindows", False), ("JavascriptCanAccessClipboard", False),
                            ("LocalStorageEnabled", False), ("PluginsEnabled", False), ("FullScreenSupportEnabled", False),
                            ("ErrorPageEnabled", False)):
            attr = getattr(QWebEngineSettings.WebAttribute, name, None)
            if attr is not None:
                settings.setAttribute(attr, value)
        self.page = TestPage(self.profile, self)
        self.page.setBackgroundColor(QColor("#090c12"))
        self.setPage(self.page)
        self.bridge = bridge
        self.channel = QWebChannel(self)
        self.channel.registerObject("cspOverview", bridge)
        self.page.setWebChannel(self.channel)
        self.page.loadFinished.connect(self._loaded)
        try:
            self.profile.downloadRequested.connect(lambda item: item.cancel())
        except Exception:
            pass
        self.load(QUrl("csp://app/overview.html"))

    def _loaded(self, ok):
        self.loaded["ok"] = bool(ok)
        self.loaded["done"] = True


# ---------------------------------------------------------------- fake controller
class FakeSignals(QObject):
    log = Signal(str, str)
    busy = Signal(bool)
    frame = Signal(object)
    progress = Signal(object)
    status = Signal(object)
    stopped = Signal(str)


class ScenarioController(QObject):
    """Synthetic stand-in for MainWindow with the exact surface the bridge uses."""

    def __init__(self, last_run="08:12:36"):
        super().__init__()
        self.bridge = FakeSignals()
        self.busy = False
        self._last_run = last_run
        self.cfg = {"ui": {"preview_ms": 1200}, "daily": copy.deepcopy(config.DAILY_DEFAULTS)}
        self.calls = {"launch": 0, "daily": 0, "dry": 0, "selftest": 0}
        self.stop_calls: list[str] = []
        self.reject_selftest = ""

    def _start(self, name):
        self.busy = True
        self.bridge.busy.emit(True)
        self.bridge.log.emit("=== %s ===" % name, "ok")

    def do_launch_game(self):
        self.calls["launch"] += 1
        self._start("启动游戏")

    def do_daily(self):
        self.calls["daily"] += 1
        self._start("每日任务")

    def do_dry(self):
        self.calls["dry"] += 1
        self._start("干跑分析")

    def do_selftest(self):
        self.calls["selftest"] += 1
        if self.reject_selftest == "no_game":
            self.bridge.log.emit("没找到 SilverPalace 窗口，先把游戏打开", "err")
            return
        self._start("环境自检")

    def request_stop(self, reason="停止按钮"):
        self.stop_calls.append(reason)
        if not self.busy:
            self.bridge.log.emit("当前没有运行中的任务", "warn")
            return
        self.bridge.log.emit("收到停止请求（%s），正在中止当前任务…" % reason, "warn")

    def finish(self, last_run="09:18:24", stopped_log=None):
        if stopped_log:
            self.bridge.log.emit(stopped_log, "warn")
        self.busy = False
        self._last_run = last_run
        self.bridge.busy.emit(False)

    def status(self, attached=True, admin=True, screen="world", occluded=False, wh=(96, 64, 1920, 1080)):
        self.bridge.status.emit({"admin": admin, "g": (object() if attached else None), "wh": wh if attached else None,
                                 "screen": screen if attached else None, "occluded": occluded})


# ---------------------------------------------------------------- synthetic preview art
def make_synthetic_preview():
    """Draw a completely synthetic moonlit palace scene (not a game screenshot)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    import numpy as np

    W, H, S = 1280, 720, 2
    w, h = W * S, H * S

    def P(points):
        return [(float(x) * S, float(y) * S) for x, y in points]

    # Sky gradient.
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    top = np.array([6, 14, 27], dtype=np.float32)
    mid = np.array([19, 43, 65], dtype=np.float32)
    low = np.array([63, 70, 78], dtype=np.float32)
    t1 = np.clip(yy / 0.62, 0, 1)[:, :, None]
    t2 = np.clip((yy - 0.62) / 0.24, 0, 1)[:, :, None]
    rgb = top * (1 - t1) + mid * t1
    rgb = rgb * (1 - t2) + low * t2
    rgb = np.broadcast_to(rgb, (h, w, 3)).astype(np.float32).copy()
    # Cool/warm lateral variation.
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    rgb += (xx - 0.6) * np.array([7.0, 4.0, -2.0], dtype=np.float32) * (1 - t2)
    # Water below the horizon.
    horizon = 486 * S
    depth = np.linspace(0.0, 1.0, h - horizon, dtype=np.float32)[:, None, None]
    wt = np.array([17, 41, 57], dtype=np.float32) * (1 - depth) + np.array([4, 11, 19], dtype=np.float32) * depth
    rgb[horizon:, :, :] = np.broadcast_to(wt, (h - horizon, w, 3))
    img = Image.fromarray(np.uint8(np.clip(rgb, 0, 255)), "RGB")

    # Stars.
    rng = random.Random(1219)
    stars = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    for _ in range(190):
        x = rng.random() * W
        y = rng.random() ** 1.25 * 390
        r = rng.choice([0.55, 0.65, 0.8, 0.95, 1.25, 1.6])
        a = int(rng.randint(50, 190) * (1 - y / 520))
        c = rng.choice([(244, 233, 207), (214, 228, 246), (238, 214, 170)])
        sd.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=c + (max(18, a),))
    for x, y, ln in ((150, 88, 3.4), (285, 150, 2.4), (455, 60, 3.8), (610, 118, 2.8), (790, 48, 3.2), (1130, 92, 3.0), (1190, 205, 2.2)):
        sd.line((x * S - ln * S, y * S, x * S + ln * S, y * S), fill=(248, 236, 205, 150), width=1 * S)
        sd.line((x * S, y * S - ln * S, x * S, y * S + ln * S), fill=(248, 236, 205, 150), width=1 * S)
    img = Image.alpha_composite(img.convert("RGBA"), stars.filter(ImageFilter.GaussianBlur(0.28 * S))).convert("RGB")

    # Moon + warm halo (additive).
    mx, my, mr = 930, 168, 66
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for rad, col in ((330, (26, 23, 17)), (230, (58, 46, 28)), (150, (108, 84, 46)), (98, (156, 124, 70))):
        gd.ellipse(((mx - rad) * S, (my - rad) * S, (mx + rad) * S, (my + rad) * S), fill=col)
    glow = glow.filter(ImageFilter.GaussianBlur(74 * S))
    img = ImageChops.add(img, glow)
    moon = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    md = ImageDraw.Draw(moon)
    for i in range(48, 0, -1):
        k = i / 48.0
        r = mr * S * k
        c = (int(201 + 46 * (1 - k)), int(170 + 66 * (1 - k)), int(116 + 74 * (1 - k)), 255)
        md.ellipse((mx * S - r, my * S - r, mx * S + r, my * S + r), fill=c)
    # subtle maria
    for dx, dy, rx, ry, a in ((-20, -14, 18, 12, 18), (12, 10, 24, 15, 14), (-6, 26, 12, 8, 12), (26, -22, 10, 7, 12)):
        md.ellipse(((mx + dx - rx) * S, (my + dy - ry) * S, (mx + dx + rx) * S, (my + dy + ry) * S), fill=(170, 139, 94, a))
    img = Image.alpha_composite(img.convert("RGBA"), moon).convert("RGB")

    # Thin cloud bands.
    clouds = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(clouds)
    for (cx, cy, rx, ry, a) in ((840, 148, 210, 12, 20), (720, 180, 190, 9, 15), (1010, 132, 150, 8, 14), (590, 232, 260, 12, 15), (1060, 260, 230, 10, 13), (300, 300, 320, 14, 10)):
        cd.ellipse(((cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S), fill=(206, 199, 182, a))
    img = Image.alpha_composite(img.convert("RGBA"), clouds.filter(ImageFilter.GaussianBlur(10 * S))).convert("RGB")

    # Mountains.
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.polygon(P([(0, 520), (0, 412), (82, 380), (172, 408), (262, 366), (350, 399), (432, 372), (520, 404), (604, 386), (700, 412), (818, 362), (920, 392), (1010, 368), (1104, 404), (1182, 378), (1280, 400), (1280, 540), (0, 540)]), fill=(17, 39, 57, 255))
    ld.polygon(P([(0, 530), (0, 452), (120, 430), (232, 460), (322, 438), (430, 470), (562, 446), (692, 470), (820, 450), (960, 468), (1080, 438), (1200, 468), (1280, 448), (1280, 540), (0, 540)]), fill=(12, 29, 45, 255))
    img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")

    # Warm mist at horizon.
    mist = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    md2 = ImageDraw.Draw(mist)
    md2.ellipse((180 * S, 430 * S, 1080 * S, 500 * S), fill=(212, 171, 116, 26))
    md2.ellipse((520 * S, 444 * S, 1040 * S, 492 * S), fill=(236, 197, 138, 22))
    img = Image.alpha_composite(img.convert("RGBA"), mist.filter(ImageFilter.GaussianBlur(22 * S))).convert("RGB")

    # Palace silhouette on the far shore.
    pal = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pal)
    dark = (6, 17, 29, 255)
    darker = (4, 12, 21, 255)
    # main terrace
    pd.rectangle((268 * S, 470 * S, 782 * S, 490 * S), fill=dark)
    pd.rectangle((304 * S, 462 * S, 746 * S, 472 * S), fill=dark)
    # left outer turret
    pd.rectangle((338 * S, 286 * S, 384 * S, 468 * S), fill=dark)
    pd.polygon(P([(361, 196), (330, 288), (392, 288)]), fill=darker)
    pd.rectangle((359 * S, 178 * S, 363 * S, 202 * S), fill=dark)
    pd.ellipse((357.5 * S, 172 * S, 364.5 * S, 179 * S), fill=dark)
    # right outer turret
    pd.rectangle((702 * S, 298 * S, 744 * S, 468 * S), fill=dark)
    pd.polygon(P([(723, 218), (694, 300), (752, 300)]), fill=darker)
    pd.rectangle((721 * S, 200 * S, 725 * S, 224 * S), fill=dark)
    pd.ellipse((719.5 * S, 194 * S, 726.5 * S, 201 * S), fill=dark)
    # left bell tower
    pd.rectangle((410 * S, 252 * S, 478 * S, 468 * S), fill=dark)
    pd.rectangle((402 * S, 246 * S, 486 * S, 256 * S), fill=darker)
    pd.pieslice((424 * S, 190 * S, 464 * S, 250 * S), 180, 360, fill=darker)
    pd.rectangle((442 * S, 168 * S, 446 * S, 200 * S), fill=dark)
    pd.ellipse((440.5 * S, 163 * S, 447.5 * S, 170 * S), fill=dark)
    # right bell tower
    pd.rectangle((594 * S, 260 * S, 656 * S, 468 * S), fill=dark)
    pd.rectangle((586 * S, 254 * S, 664 * S, 264 * S), fill=darker)
    pd.pieslice((606 * S, 200 * S, 644 * S, 260 * S), 180, 360, fill=darker)
    pd.rectangle((623 * S, 180 * S, 627 * S, 210 * S), fill=dark)
    pd.ellipse((621.5 * S, 175 * S, 628.5 * S, 182 * S), fill=dark)
    # central keep + dome
    pd.rectangle((482 * S, 314 * S, 590 * S, 468 * S), fill=dark)
    pd.pieslice((478 * S, 248 * S, 594 * S, 372 * S), 180, 360, fill=dark)
    pd.rectangle((474 * S, 310 * S, 598 * S, 318 * S), fill=darker)
    pd.rectangle((532 * S, 206 * S, 540 * S, 266 * S), fill=dark)
    pd.ellipse((531 * S, 196 * S, 541 * S, 206 * S), fill=darker)
    pd.rectangle((512 * S, 464 * S, 560 * S, 490 * S), fill=darker)
    pd.pieslice((524 * S, 430 * S, 548 * S, 476 * S), 180, 360, fill=dark)
    # little finials / arches wings
    for x in (500, 520, 552, 572):
        pd.rectangle((x * S, 300 * S, (x + 4) * S, 316 * S), fill=darker)
    img = Image.alpha_composite(img.convert("RGBA"), pal).convert("RGB")

    # Warm windows with soft glow.
    wins = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wins)
    glow2 = Image.new("RGB", (w, h), (0, 0, 0))
    gw = ImageDraw.Draw(glow2)
    window_pts = [(352, 322, 3.2, 9, 185), (365, 336, 2.8, 8, 140), (356, 392, 3, 8, 150),
                  (426, 364, 3, 10, 185), (442, 376, 2.8, 9, 160), (458, 364, 3, 10, 150),
                  (604, 370, 3, 9, 160), (620, 384, 2.8, 9, 190), (636, 370, 3, 9, 150),
                  (712, 330, 3, 9, 170), (726, 346, 2.8, 8, 135),
                  (500, 350, 3.4, 12, 160), (520, 356, 3.4, 12, 190), (548, 350, 3.4, 12, 185), (568, 358, 3.4, 12, 150),
                  (536, 452, 5, 16, 205), (528, 476, 3, 8, 120), (544, 476, 3, 8, 120)]
    for x, y, rx, ry, a in window_pts:
        col = (255, int(196 + a * 0.08), int(112 + a * 0.18), min(255, a + 20))
        wd.rounded_rectangle(((x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S), radius=rx * S, fill=col)
        gw.ellipse(((x - rx * 4) * S, (y - ry * 2.5) * S, (x + rx * 4) * S, (y + ry * 2.5) * S), fill=(int(a * 0.32), int(a * 0.22), int(a * 0.1)))
    glow2 = glow2.filter(ImageFilter.GaussianBlur(9 * S))
    img = ImageChops.add(img.convert("RGB"), glow2)
    img = Image.alpha_composite(img.convert("RGBA"), wins).convert("RGB")

    # Water: moon reflection + ripples.
    refl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(refl)
    for i in range(36):
        t = i / 35.0
        y = (493 + t * 198 + (rng.random() - 0.5) * 3.0)
        half = (34 + t * 86) * (0.45 + rng.random() * 0.65)
        off = (rng.random() - 0.5) * (10 + t * 36)
        a = int((120 - t * 98) * (0.55 + rng.random() * 0.45))
        rd.rounded_rectangle(((mx + off - half) * S, y * S, (mx + off + half) * S, (y + 1.2 + t * 1.8) * S), radius=1.4 * S, fill=(247, 215, 154, max(6, a)))
    # faint palace reflection
    for x, wd2, a in ((361, 38, 28), (444, 60, 30), (536, 96, 36), (623, 52, 26), (723, 34, 24)):
        rd.rounded_rectangle(((x - wd2 / 2) * S, 492 * S, (x + wd2 / 2 + 10) * S, 500 * S), radius=3 * S, fill=(226, 190, 130, a))
    refl_b = refl.filter(ImageFilter.GaussianBlur(1.2 * S))
    img = Image.alpha_composite(img.convert("RGBA"), refl_b).convert("RGB")
    # soft reflection glow
    rg = Image.new("RGB", (w, h), (0, 0, 0))
    rgd = ImageDraw.Draw(rg)
    for i in range(24):
        t = i / 23.0
        y = 496 + t * 200
        rgd.ellipse(((mx - 45 - t * 95) * S, y * S, (mx + 45 + t * 95) * S, (y + 10 + t * 10) * S), fill=(int(70 * (1 - t)), int(52 * (1 - t)), int(28 * (1 - t))))
    rg = rg.filter(ImageFilter.GaussianBlur(16 * S))
    img = ImageChops.add(img, rg)

    # Foreground banks/reeds (dark framing).
    fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.polygon(P([(0, 720), (0, 636), (70, 642), (128, 676), (176, 706), (210, 720)]), fill=(4, 10, 17, 255))
    fd.polygon(P([(1280, 720), (1280, 648), (1206, 652), (1140, 684), (1096, 720)]), fill=(4, 10, 17, 255))
    for x, top, bend in ((24, 600, 14), (44, 618, 8), (66, 632, 18), (90, 646, 10), (1210, 618, -10), (1232, 606, -16), (1254, 630, -8)):
        fd.line(P([(x, 720), ((x + bend * 0.4), (top + 720) / 2), (x + bend, top)]), fill=(4, 10, 17, 255), width=3 * S)
    for (x, y, r, a) in ((32, 646, 2.4, 150), (70, 672, 2.0, 120), (1222, 646, 2.3, 140), (1248, 676, 1.8, 110)):
        fd.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=(217, 184, 120, a))
    img = Image.alpha_composite(img.convert("RGBA"), fg).convert("RGB")

    final = img.resize((W, H), Image.Resampling.LANCZOS)
    return final


# ---------------------------------------------------------------- harness helpers
APP = QApplication.instance() or QApplication(sys.argv[:1])
REPORT: dict = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "shots_dir": SHOTS, "checks": [], "shots": {}}
PASSED: list[str] = []


def check(cond, message):
    if not cond:
        raise AssertionError(message)
    PASSED.append(message)


def pump(seconds=0.05):
    end = time.time() + seconds
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.004)


def wait_until(fn, timeout=12.0, what="condition"):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = fn()
            if last:
                return last
        except Exception as exc:  # noqa: BLE001
            last = exc
        APP.processEvents()
        time.sleep(0.01)
    raise AssertionError("timeout waiting for %s; last=%r" % (what, last))


def js(view, expr, timeout=8.0):
    box = {"done": False, "value": None}

    def cb(value):
        box["value"] = value
        box["done"] = True

    view.page.runJavaScript(expr, cb)
    wait_until(lambda: box["done"], timeout=timeout, what="runJavaScript " + expr[:90])
    return box["value"]


def json_js(view, expr, timeout=8.0):
    raw = js(view, "JSON.stringify(" + expr + ")", timeout)
    return json.loads(raw) if isinstance(raw, str) else None


def text(view, expr):
    value = js(view, expr)
    return "" if value is None else str(value)


def by_id(view, element_id):
    return text(view, "(document.getElementById(%s) || {}).textContent || ''" % json.dumps(element_id))


def wait_text(view, element_id, expected, timeout=5.0):
    wait_until(lambda: by_id(view, element_id) == expected, timeout=timeout, what="text #%s == %r (got %r)" % (element_id, expected, by_id(view, element_id)))


def wait_js(view, expr, pred=lambda v: bool(v), timeout=6.0, what="js condition"):
    wait_until(lambda: pred(js(view, expr)), timeout=timeout, what=what)


def click(view, element_id):
    js(view, "document.getElementById(%s).click(); true" % json.dumps(element_id))


def dom_state(view):
    return json_js(view, """(function(){
      function rect(id){var e=document.getElementById(id); if(!e) return null; var r=e.getBoundingClientRect(); return {x:r.left,y:r.top,w:r.width,h:r.height,right:r.right,bottom:r.bottom,b:r.bottom,r:r.right};}
      function style(id){var e=document.getElementById(id); if(!e) return {}; var c=getComputedStyle(e); return {display:c.display,opacity:c.opacity,transform:c.transform,color:c.color,background:c.backgroundColor,overflow:c.overflow,overflowY:c.overflowY};}
      return {
        innerWidth:window.innerWidth, innerHeight:window.innerHeight, dpr:window.devicePixelRatio,
        docClientWidth:document.documentElement.clientWidth, docScrollWidth:document.documentElement.scrollWidth,
        docScrollHeight:document.documentElement.scrollHeight, bodyScrollWidth:document.body.scrollWidth, bodyScrollHeight:document.body.scrollHeight,
        bodyOverflowX:getComputedStyle(document.body).overflowX, bodyOverflowY:getComputedStyle(document.body).overflowY,
        htmlLang:document.documentElement.lang, ready:document.documentElement.dataset.ready, bridge:document.documentElement.dataset.bridge,
        title:document.title,
        texts:{phase:document.getElementById('phaseText').textContent,focusTitle:document.getElementById('focusTitle').textContent,kind:document.getElementById('focusKind').textContent,
          timer:document.getElementById('timerText').textContent,progressMeta:document.getElementById('progressMeta').textContent,progressPct:document.getElementById('progressPct').textContent,
          stepEyebrow:document.getElementById('stepEyebrow').textContent,stepTitle:document.getElementById('stepTitle').textContent,stepDetail:document.getElementById('stepDetail').textContent,
          orb:document.getElementById('stepOrb').textContent,stopLabel:document.getElementById('stopLabel').textContent,dailyHint:document.getElementById('dailyHint').textContent,
          ledgerEmptyTitle:document.getElementById('ledgerEmptyTitle').textContent,ledgerSummary:document.getElementById('ledgerSummary').textContent,
          previewStatus:document.getElementById('previewStatusText').textContent,pauseLabel:document.getElementById('pauseLabel').textContent,emptyTitle:document.getElementById('emptyTitle').textContent,emptyHint:document.getElementById('emptyHint').textContent,
          locText:document.getElementById('locText').textContent,locRes:document.getElementById('locRes').textContent,badge:document.getElementById('viewerBadgeText').textContent,
          toast:document.getElementById('toast').textContent,bridgeText:document.getElementById('bridgeText').textContent,
          valGame:document.getElementById('valGame').textContent,detGame:document.getElementById('detGame').textContent,valScreen:document.getElementById('valScreen').textContent,detScreen:document.getElementById('detScreen').textContent,
          valAdmin:document.getElementById('valAdmin').textContent,detAdmin:document.getElementById('detAdmin').textContent,valLast:document.getElementById('valLast').textContent,detLast:document.getElementById('detLast').textContent,
          ledgerEmptyDetail:document.getElementById('ledgerEmptyDetail').textContent},
        hidden:{img:document.getElementById('previewImg').hidden,table:document.getElementById('ledgerTable').hidden,ledgerEmpty:document.getElementById('ledgerEmpty').hidden,viewerBadge:document.getElementById('viewerBadge').hidden,viewerEmpty:document.getElementById('viewerEmpty').hidden,toast:document.getElementById('toast').hidden,alert:document.getElementById('bridgeAlert').hidden,focusKind:document.getElementById('focusKind').hidden,ledgerSummaryEmpty:document.getElementById('ledgerSummary').textContent===''},
        disabled:{daily:document.getElementById('btnDaily').disabled,launch:document.getElementById('btnLaunch').disabled,selftest:document.getElementById('btnSelftest').disabled,dry:document.getElementById('btnDry').disabled,stop:document.getElementById('btnStop').disabled,pause:document.getElementById('btnPause').disabled},
        pressed:{pause:document.getElementById('btnPause').getAttribute('aria-pressed'),pauseIcon:(document.getElementById('pauseIconUse').getAttribute('href'))},
        classes:{focus:document.getElementById('focusCard').className,viewer:document.getElementById('viewer').className,previewChip:document.getElementById('previewStatus').className,phaseChip:document.getElementById('phaseChip').className,
          orb:document.getElementById('stepOrb').className,badge:document.getElementById('viewerBadge').className,toast:document.getElementById('toast').className,conn:document.getElementById('bridgePill').className,
          game:document.getElementById('tileGame').className,screen:document.getElementById('tileScreen').className,admin:document.getElementById('tileAdmin').className,last:document.getElementById('tileLast').className},
        img:{hidden:document.getElementById('previewImg').hidden,naturalWidth:document.getElementById('previewImg').naturalWidth,naturalHeight:document.getElementById('previewImg').naturalHeight,srcLen:(document.getElementById('previewImg').getAttribute('src')||'').length,srcPrefix:(document.getElementById('previewImg').getAttribute('src')||'').slice(0,23),complete:document.getElementById('previewImg').complete},
        rows:Array.prototype.map.call(document.querySelectorAll('#ledgerRows tr'),function(tr){var td=tr.children;return {cls:tr.className,step:td[0].textContent,status:td[1].textContent,statusCls:td[1].firstChild.className,expected:td[2].textContent,actual:td[3].textContent,title:td[3].title};}),
        summary:Array.prototype.map.call(document.querySelectorAll('#ledgerSummary .sum-item'),function(s){return {cls:s.className,text:s.textContent};}),
        rects:{salon:rect('app'),stage:document.querySelector('.stage')?{x:document.querySelector('.stage').getBoundingClientRect().left,y:document.querySelector('.stage').getBoundingClientRect().top,w:document.querySelector('.stage').getBoundingClientRect().width,h:document.querySelector('.stage').getBoundingClientRect().height,b:document.querySelector('.stage').getBoundingClientRect().bottom,r:document.querySelector('.stage').getBoundingClientRect().right}:null,
          previewCard:document.querySelector('.preview-card').getBoundingClientRect().toJSON(),focusCard:rect('focusCard'),ledgerCard:document.querySelector('.ledger-card').getBoundingClientRect().toJSON(),quickCard:document.querySelector('.quick-card').getBoundingClientRect().toJSON(),
          viewer:rect('viewer'),viewerEmpty:rect('viewerEmpty'),btnStop:rect('btnStop'),quickFoot:document.querySelector('.quick-foot')?document.querySelector('.quick-foot').getBoundingClientRect().toJSON():null,ledgerBody:rect('ledgerBody'),focusActions:document.querySelector('.focus-actions').getBoundingClientRect().toJSON(),
          telemetry:document.querySelector('.telemetry').getBoundingClientRect().toJSON(),masthead:document.querySelector('.masthead').getBoundingClientRect().toJSON()},
        progress:{transform:getComputedStyle(document.getElementById('progressFill')).transform,ariaNow:document.getElementById('progressTrack').getAttribute('aria-valuenow'),ariaText:document.getElementById('progressTrack').getAttribute('aria-valuetext'),ariaLabel:document.getElementById('progressTrack').getAttribute('aria-label')},
        artOpacity:getComputedStyle(document.querySelector('.viewer-art')).opacity,imgOpacity:getComputedStyle(document.getElementById('previewImg')).opacity,
        focusOverflow:{scrollH:document.getElementById('focusCard').scrollHeight,clientH:document.getElementById('focusCard').clientHeight,scrollW:document.getElementById('focusCard').scrollWidth,clientW:document.getElementById('focusCard').clientWidth},
        quickOverflow:{scrollH:document.querySelector('.quick-card').scrollHeight,clientH:document.querySelector('.quick-card').clientHeight,scrollW:document.querySelector('.quick-card').scrollWidth,clientW:document.querySelector('.quick-card').clientWidth},
        ledgerOverflow:{scrollH:document.getElementById('ledgerBody').scrollHeight,clientH:document.getElementById('ledgerBody').clientHeight},
        previewOverflow:{scrollH:document.querySelector('.preview-card').scrollHeight,clientH:document.querySelector('.preview-card').clientHeight,scrollW:document.querySelector('.preview-card').scrollWidth,clientW:document.querySelector('.preview-card').clientWidth},
        stageCols:getComputedStyle(document.querySelector('.stage')).gridTemplateColumns, stageRows:getComputedStyle(document.querySelector('.stage')).gridTemplateRows
      };
    })()""")


def assert_no_h_overflow(view, label, allow_vertical=False):
    s = dom_state(view)
    check(s["docScrollWidth"] <= s["innerWidth"] + 1, "%s: no document horizontal overflow (%s <= %s)" % (label, s["docScrollWidth"], s["innerWidth"]))
    check(s["bodyScrollWidth"] <= s["innerWidth"] + 1, "%s: no body horizontal overflow (%s <= %s)" % (label, s["bodyScrollWidth"], s["innerWidth"]))
    for key in ("previewCard", "focusCard", "ledgerCard", "quickCard", "viewer"):
        r = s["rects"].get(key)
        if r:
            check(r["x"] >= -1 and r["right"] <= s["innerWidth"] + 1, "%s: %s stays inside viewport width" % (label, key))
    if allow_vertical:
        REPORT.setdefault("vertical_scroll", {})[label] = {"scrollHeight": s["docScrollHeight"], "innerHeight": s["innerHeight"]}
    else:
        check(s["docScrollHeight"] <= s["innerHeight"] + 1, "%s: page fits vertically (%s <= %s)" % (label, s["docScrollHeight"], s["innerHeight"]))
    return s


def _cdp_capture_png(view, timeout=14.0):
    """Capture the page surface via the test-only loopback DevTools endpoint.

    Network I/O runs on a worker thread while the main thread keeps pumping Qt
    events, because QtWebEngine's DevTools endpoint is serviced by the Qt loop.
    """
    import urllib.request
    import websocket
    box = {"done": False, "data": None, "error": None}

    def worker():
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            targets = None
            last_err = None
            for _ in range(40):
                try:
                    with opener.open("http://127.0.0.1:%d/json" % CDP_PORT, timeout=3) as fh:
                        targets = json.loads(fh.read().decode("utf-8"))
                    if targets:
                        break
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
                    time.sleep(0.1)
            if not targets:
                raise RuntimeError("DevTools endpoint unavailable: %r" % (last_err,))
            target = None
            for item in targets:
                if item.get("type") == "page" and "overview.html" in str(item.get("url", "")):
                    target = item
                    break
            if target is None:
                raise RuntimeError("overview page target not found: %r" % ([x.get("url") for x in targets],))
            ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=10, suppress_origin=True,
                                             http_no_proxy=["127.0.0.1", "localhost"])
            try:
                ws.send(json.dumps({"id": 1, "method": "Page.captureScreenshot", "params": {"format": "png", "fromSurface": True}}))
                deadline = time.time() + 10
                while time.time() < deadline:
                    msg = json.loads(ws.recv())
                    if msg.get("id") == 1:
                        if "error" in msg:
                            raise RuntimeError("captureScreenshot error: %r" % (msg["error"],))
                        box["data"] = base64.b64decode(msg["result"]["data"])
                        break
                if box["data"] is None:
                    raise RuntimeError("captureScreenshot timed out")
            finally:
                try:
                    ws.close()
                except Exception:
                    pass
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc
        finally:
            box["done"] = True

    th = threading.Thread(target=worker, name="overview-cdp-capture", daemon=True)
    th.start()
    end = time.time() + timeout
    while not box["done"] and time.time() < end:
        pump(0.03)
    if not box["done"]:
        raise RuntimeError("CDP capture did not finish in %.1fs" % timeout)
    if box["data"] is None:
        raise RuntimeError("CDP capture failed: %r" % (box["error"],))
    return box["data"]


def save_shot(view, name, expected_size=None):
    pump(0.4)
    path = os.path.join(SHOTS, name)
    from PIL import Image
    raw = _cdp_capture_png(view)
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    if expected_size is not None and img.size != tuple(expected_size):
        img = img.resize(tuple(expected_size), Image.Resampling.LANCZOS)
    img.save(path, "PNG")
    samples = []
    w, h = img.size
    for sx, sy in ((0.02, 0.02), (0.5, 0.1), (0.1, 0.5), (0.5, 0.5), (0.9, 0.9), (0.25, 0.8)):
        samples.append(tuple(img.getpixel((int(w * sx), int(h * sy)))))
    REPORT["shots"][name] = {"path": path, "width": w, "height": h, "bytes": os.path.getsize(path), "samples": samples, "raw_size": list(Image.open(io.BytesIO(raw)).size)}
    return path


def open_view(bridge, width=1440, height=900):
    view = OverviewView(bridge, width, height)
    view.show()
    view.raise_()
    pump(0.25)
    wait_until(lambda: view.loaded["done"], timeout=20, what="loadFinished")
    check(view.loaded["ok"] is True, "overview.html loaded through local whitelist scheme")
    wait_js(view, "document.documentElement.dataset.ready === '1'", timeout=15, what="page ready")
    return view


def close_view(view):
    try:
        view.page.runJavaScript("true")
        view.close()
        view.deleteLater()
    except Exception:
        pass
    pump(0.25)


# ---------------------------------------------------------------- scenarios
def expected_for(bridge, item_id):
    return bridge._expected_for(item_id)


def emit_progress(fake, ev):
    fake.bridge.progress.emit(ev)


def test_idle_and_running():
    fake = ScenarioController()
    bridge = OverviewWebBridge(fake, emit_ms=60)
    view = open_view(bridge)
    try:
        # ---- idle: connected game, admin, recognised screen, no task ledger yet ----
        fake.status()
        bridge._flush_state()
        wait_text(view, "valGame", "已连接")
        d = dom_state(view)
        check(d["texts"]["valGame"] == "已连接" and d["texts"]["detGame"] == "1920 × 1080 · 窗口 (96, 64)", "idle telemetry: game window size and position shown")
        check(d["texts"]["valScreen"] == "游戏世界" and d["texts"]["detScreen"] == "识别码 · world", "idle telemetry: recognised screen shown")
        check(d["texts"]["valAdmin"] == "管理员" and d["texts"]["valLast"] == "08:12:36" and d["texts"]["detLast"] == "本次会话", "idle telemetry: admin and last-run shown")
        check(d["texts"]["bridgeText"] == "已连接" and d["classes"]["conn"] == "conn-pill is-connected", "connected pill is a short status word")
        check(d["texts"]["phase"] == "空闲" and d["texts"]["focusTitle"] == "静候指令" and d["texts"]["timer"] == "未开始", "idle focus copy")
        check(d["texts"]["progressMeta"] == "尚未开始" and d["texts"]["progressPct"] == "0%" and d["progress"]["ariaNow"] == "0", "idle progress is zero")
        check(d["texts"]["stepEyebrow"] == "当前步骤" and d["texts"]["stepTitle"] == "等待下一步指令" and d["texts"]["orb"] == "—", "idle step panel placeholder")
        check(d["texts"]["ledgerEmptyTitle"] == "尚无任务记录" and d["hidden"]["table"] is True and d["hidden"]["ledgerEmpty"] is False, "idle ledger empty state")
        check(d["disabled"] == {"daily": False, "launch": False, "selftest": False, "dry": False, "stop": True, "pause": False}, "idle button states: start actions enabled, stop disabled, pause enabled: %r" % (d["disabled"],))
        check(d["pressed"]["pause"] == "false" and d["texts"]["pauseLabel"] == "暂停预览", "preview subscription requested at boot")
        check(d["texts"]["previewStatus"] == "等待画面" and d["texts"]["emptyTitle"] == "正在等待画面…" and d["hidden"]["img"] is True, "preview placeholder before any frame")
        check(d["texts"]["locText"] == "游戏世界" and d["texts"]["locRes"] == "1920 × 1080", "preview caption shows recognised location and frame size")
        check(abs(float(d["artOpacity"]) - 0.66) < 0.02, "palace placeholder art visible in idle state")
        check(d["focusOverflow"]["scrollH"] <= d["focusOverflow"]["clientH"] + 1, "idle focus card does not overflow vertically %r" % (d["focusOverflow"],))
        check(d["quickOverflow"]["scrollH"] <= d["quickOverflow"]["clientH"] + 1, "idle quick card does not overflow vertically %r" % (d["quickOverflow"],))
        REPORT["idle_debug"] = {"focusOverflow": d["focusOverflow"], "quickOverflow": d["quickOverflow"], "rects": d["rects"], "docH": d["docScrollHeight"], "ih": d["innerHeight"]}
        s = assert_no_h_overflow(view, "1440x900 idle")
        assert_no_h_overflow_vertical = s["docScrollHeight"] <= s["innerHeight"] + 1
        check(assert_no_h_overflow_vertical, "1440x900 idle: full page fits in 900px without scrolling")
        REPORT["idle_1440"] = {k: d["rects"][k] for k in ("previewCard", "focusCard", "ledgerCard", "quickCard", "viewer")}
        path = save_shot(view, "overview-1440x900-idle.png", (1440, 900))
        check(os.path.getsize(path) > 30000, "idle screenshot written with substantive content")
        check(len({tuple(x) for x in REPORT["shots"]["overview-1440x900-idle.png"]["samples"]}) >= 4, "idle screenshot is not a flat/blank frame")

        # ---- real click → bridge → fake backend rejection surfaces an error ----
        fake.reject_selftest = "no_game"
        click(view, "btnSelftest")
        wait_until(lambda: by_id(view, "toast") != "" and not dom_state(view)["hidden"]["toast"], timeout=4, what="error toast after rejected self-check")
        d = dom_state(view)
        check(d["texts"]["toast"] == "未找到游戏窗口，请先启动 SilverPalace。" and "is-error" in d["classes"]["toast"], "rejected self-check shows localised error toast")
        check(fake.calls["selftest"] == 1 and d["disabled"]["selftest"] is False, "action routed once to backend and UI unlocks after rejection")
        check(d["texts"]["phase"] == "空闲", "rejected action leaves idle state unchanged")
        fake.reject_selftest = ""
        wait_until(lambda: dom_state(view)["hidden"]["toast"], timeout=6, what="error toast auto-dismiss")

        # ---- launch via click: generic background task, no fake progress rows ----
        click(view, "btnLaunch")
        wait_text(view, "phaseText", "运行中")
        d = dom_state(view)
        check(fake.calls["launch"] == 1 and d["texts"]["focusTitle"] == "启动游戏" and d["texts"]["kind"] == "计划任务", "launch click starts generic task and labels it")
        check(d["disabled"]["daily"] is True and d["disabled"]["launch"] is True and d["disabled"]["dry"] is True and d["disabled"]["selftest"] is True, "start actions locked while task runs")
        check(d["disabled"]["stop"] is False and d["texts"]["stopLabel"] == "停止当前任务", "stop enabled while task runs")
        check(d["texts"]["ledgerEmptyTitle"] == "该任务不提供分步核对" and d["texts"]["progressPct"] == "—" and d["texts"]["progressMeta"] == "本次任务没有分步进度", "generic task shows honest no-ledger copy, not fake steps")
        click(view, "btnDaily")  # disabled native button: must not trigger anything
        pump(0.2)
        check(fake.calls["daily"] == 0, "disabled start button ignores clicks while running")
        fake.finish(last_run="09:18:24")
        wait_text(view, "phaseText", "已完成")
        d = dom_state(view)
        check(d["texts"]["valLast"] == "09:18:24" and d["texts"]["focusTitle"] == "启动游戏" and d["texts"]["orb"] == "✓", "generic success state: done chip, check mark, updated last run")
        check(d["disabled"]["daily"] is False and d["disabled"]["stop"] is True, "actions unlock after generic task completes")
        check(re.match(r"^用时 00:00:0\d$", d["texts"]["timer"]) is not None, "ended task shows frozen duration: %r" % d["texts"]["timer"])
        check("is-success" in d["classes"]["focus"] and "is-success" in d["classes"]["phaseChip"], "done state uses success tone")

        # ---- synthetic game frame arrives (in memory only) ----
        art = make_synthetic_preview()
        art_path = os.path.join(SHOTS, "synthetic-preview-source.png")
        art.save(art_path, "PNG")
        REPORT["synthetic_preview_source"] = art_path
        import numpy as np
        bgr = np.array(art.convert("RGB"))[:, :, ::-1].copy()
        fake.bridge.frame.emit(bgr)
        wait_until(lambda: dom_state(view)["img"]["naturalWidth"] == 960, timeout=5, what="synthetic preview frame decoded and painted")
        pump(0.5)
        d = dom_state(view)
        check(d["img"]["naturalWidth"] == 960 and d["img"]["naturalHeight"] == 540, "preview frame downsampled to 960x540 JPEG in bridge")
        check(d["img"]["srcPrefix"] == "data:image/jpeg;base64," and d["hidden"]["img"] is False, "preview displayed from data URL only")
        check("has-frame" in d["classes"]["viewer"] and d["texts"]["previewStatus"] == "实时" and d["hidden"]["viewerEmpty"] is True and d["hidden"]["viewerBadge"] is True, "live preview chip / hidden empty state when frame is fresh")
        check(abs(float(d["artOpacity"])) < 0.02 and abs(float(d["imgOpacity"]) - 1.0) < 0.02, "placeholder art replaced by incoming frame")
        REPORT["preview_after_frame"] = {"img": d["img"], "status": d["texts"]["previewStatus"], "class": d["classes"]["viewer"]}

        # ---- daily run via click with realistic plan/progress events (synthetic) ----
        click(view, "btnDaily")
        wait_text(view, "phaseText", "运行中")
        wait_text(view, "focusTitle", "每日任务")
        d = dom_state(view)
        check(fake.calls["daily"] == 1 and d["texts"]["kind"] == "自动日程", "daily click started; phase running and kind shown")
        check(d["texts"]["progressMeta"] == "正在准备步骤…" and d["hidden"]["table"] is True and d["texts"]["ledgerEmptyTitle"] == "正在读取任务步骤…", "between busy and plan the ledger shows preparing state")
        check(d["disabled"]["daily"] is True and d["disabled"]["launch"] is True and d["disabled"]["stop"] is False, "daily running locks all start actions, enables stop")
        check(d["texts"]["dailyHint"] == "任务运行中，暂不可开始", "primary button explains why it is locked")

        plan_items = [{"id": "launch", "title": "启动游戏", "group": "launch"},
                      {"id": "auto.stamina", "title": "刷取体力", "group": "auto"},
                      {"id": "auto.vine", "title": "红藤秘弈", "group": "auto"},
                      {"id": "auto.coffee", "title": "咖啡工坊", "group": "auto"},
                      {"id": "gift", "title": "送礼", "group": "gift"},
                      {"id": "reward.estate", "title": "地产收益", "group": "reward"},
                      {"id": "reward.roaming", "title": "城中漫游（F2）", "group": "reward"},
                      {"id": "hotel", "title": "希尔伯特旅馆", "group": "hotel"}]
        exp = {item["id"]: expected_for(bridge, item["id"]) for item in plan_items}
        check("精力 -30" in exp["auto.stamina"] and "送出 1 份礼物" in exp["gift"] and "红蔷薇" in exp["auto.vine"], "expected texts derived through real tasks.runner.expected_text with synthetic plan")
        emit_progress(fake, {"type": "plan", "items": plan_items})
        wait_until(lambda: len(dom_state(view)["rows"]) == 8, timeout=4, what="8 planned rows rendered")
        d = dom_state(view)
        check(d["hidden"]["table"] is False and d["hidden"]["ledgerEmpty"] is True, "ledger table appears after plan event")
        check([r["status"] for r in d["rows"]] == ["等待"] * 8, "all plan rows start as pending")
        check(d["rows"][0]["expected"] == exp["launch"] and d["rows"][1]["expected"] == exp["auto.stamina"] and d["rows"][4]["expected"] == exp["gift"], "expected column populated for pending rows")
        check(d["texts"]["progressMeta"] == "已完成 0 / 8 步" and d["texts"]["progressPct"] == "0%", "progress starts at 0/8")

        # step 1 launch → ok
        emit_progress(fake, {"type": "start", "id": "launch", "title": "启动游戏", "expected": exp["launch"]})
        wait_text(view, "stepTitle", "启动游戏")
        d = dom_state(view)
        check(d["texts"]["stepEyebrow"] == "步骤 01 / 08" and d["texts"]["orb"] == "01" and d["texts"]["stepDetail"] == exp["launch"], "running step shows counter, orb and expected detail")
        check(d["rows"][0]["status"] == "运行中" and "is-running" in d["rows"][0]["cls"], "ledger running row highlighted")
        emit_progress(fake, {"type": "update", "id": "launch", "detail": "正在确认游戏窗口与当前画面…"})
        wait_text(view, "stepDetail", "正在确认游戏窗口与当前画面…")
        check(dom_state(view)["rows"][0]["actual"] == "正在确认游戏窗口与当前画面…", "update event replaces running row notes")
        emit_progress(fake, {"type": "result", "id": "launch", "status": "ok", "actual": "已在游戏世界，无需启动", "detail": ""})
        wait_until(lambda: dom_state(view)["rows"][0]["status"] == "完成", timeout=4, what="launch row done")
        d = dom_state(view)
        check(d["rows"][0]["actual"] == "已在游戏世界，无需启动" and "status-ok" in d["rows"][0]["statusCls"], "ok result writes actual text and success status")
        check(d["texts"]["progressMeta"] == "已完成 1 / 8 步" and d["texts"]["progressPct"] == "13%", "progress advances after result")

        # step 2 stamina → ok
        emit_progress(fake, {"type": "start", "id": "auto.stamina", "title": "刷取体力", "expected": exp["auto.stamina"]})
        wait_text(view, "stepTitle", "刷取体力")
        emit_progress(fake, {"type": "result", "id": "auto.stamina", "status": "ok", "actual": "完成 1 轮并领奖，精力 -30", "detail": ""})
        wait_until(lambda: dom_state(view)["rows"][1]["status"] == "完成", timeout=4, what="stamina done")

        # step 3 vine → skipped
        emit_progress(fake, {"type": "start", "id": "auto.vine", "title": "红藤秘弈", "expected": exp["auto.vine"]})
        wait_text(view, "stepTitle", "红藤秘弈")
        emit_progress(fake, {"type": "result", "id": "auto.vine", "status": "skip", "actual": "今日已完成，跳过", "detail": ""})
        wait_until(lambda: dom_state(view)["rows"][2]["status"] == "跳过", timeout=4, what="vine skipped")

        # step 4 coffee → warning with detail
        emit_progress(fake, {"type": "start", "id": "auto.coffee", "title": "咖啡工坊", "expected": exp["auto.coffee"]})
        wait_text(view, "stepTitle", "咖啡工坊")
        emit_progress(fake, {"type": "update", "id": "auto.coffee", "detail": "正在核对咖啡工坊结算页…"})
        wait_text(view, "stepDetail", "正在核对咖啡工坊结算页…")
        emit_progress(fake, {"type": "result", "id": "auto.coffee", "status": "warn", "actual": "已完成 1 局咖啡工坊", "detail": "奖励面板未识别"})
        wait_until(lambda: dom_state(view)["rows"][3]["status"] == "注意", timeout=4, what="coffee warn")

        # step 5 gift → currently running with a live detail, elapsed aligned to ~00:02:43 for the screenshot
        bridge._started_at = time.time() - 163.2
        emit_progress(fake, {"type": "start", "id": "gift", "title": "送礼", "expected": exp["gift"]})
        emit_progress(fake, {"type": "update", "id": "gift", "detail": "正在查看同谋档案与今日送礼次数…"})
        wait_until(lambda: dom_state(view)["rows"][4]["status"] == "运行中", timeout=4, what="gift running")
        bridge._mark_dirty()
        bridge._flush_state()
        pump(0.12)
        wait_until(lambda: by_id(view, "timerText").startswith("已运行 00:02:"), timeout=3, what="elapsed timer tick")
        wait_until(lambda: dom_state(view)["texts"]["previewStatus"] in ("实时", "画面暂挂"), timeout=2, what="preview status settled")
        pump(0.35)  # let the progress bar transition settle
        d = dom_state(view)
        check(d["texts"]["focusTitle"] == "每日任务" and d["texts"]["kind"] == "自动日程" and d["texts"]["phase"] == "运行中", "running focus header")
        check(d["texts"]["timer"] in ("已运行 00:02:43", "已运行 00:02:44", "已运行 00:02:45"), "elapsed timer shows minutes/seconds since task start: %r" % d["texts"]["timer"])
        check(d["texts"]["progressMeta"] == "已完成 4 / 8 步" and d["texts"]["progressPct"] == "50%", "progress meta and percentage at mid-run")
        check("matrix(0.5," in d["progress"]["transform"] or d["progress"]["transform"].replace(" ", "") == "matrix(0.5,0,0,1,0,0)", "progress fill scaled to 0.5: %r" % d["progress"]["transform"])
        check(d["progress"]["ariaNow"] == "50" and "50%" in d["progress"]["ariaText"], "progressbar exposes valuenow/valuetext 50%")
        check(d["texts"]["stepEyebrow"] == "步骤 05 / 08" and d["texts"]["stepTitle"] == "送礼" and d["texts"]["orb"] == "05", "current step panel shows step 5 gift")
        check(d["texts"]["stepDetail"] == "正在查看同谋档案与今日送礼次数…", "current step detail reflects latest update event")
        check(d["classes"]["orb"] == "step-orb" and "is-running" in d["classes"]["focus"] and "is-running" in d["classes"]["phaseChip"], "running tone applied to focus card/orb/chip")
        statuses = [r["status"] for r in d["rows"]]
        check(statuses == ["完成", "完成", "跳过", "注意", "运行中", "等待", "等待", "等待"], "ledger statuses match synthetic events: %r" % statuses)
        check("is-running" in d["rows"][4]["cls"] and "is-warn" in d["rows"][3]["cls"], "running and warning rows have distinct classes")
        check(d["rows"][3]["actual"] == "已完成 1 局咖啡工坊 · 奖励面板未识别", "warning actual combines actual and detail")
        check(d["rows"][4]["step"] == "送礼" and d["rows"][4]["expected"] == exp["gift"] and d["rows"][4]["actual"] == "正在查看同谋档案与今日送礼次数…", "running row shows step, expectation and live update")
        check(d["rows"][7]["step"] == "希尔伯特旅馆" and d["rows"][7]["actual"] == "—", "pending row shows localised title and dash")
        check(d["rows"][5]["expected"].startswith("领取地产定时收益"), "long expected copy is present in DOM")
        check([x["text"] for x in d["summary"]] == ["完成 2", "运行中 1", "注意 1", "跳过 1", "等待 3"], "ledger summary counts: %r" % (d["summary"],))
        check(d["hidden"]["table"] is False and d["hidden"]["ledgerEmpty"] is True, "ledger shows table with 8 rows")
        check(d["ledgerOverflow"]["scrollH"] <= d["ledgerOverflow"]["clientH"] + 1, "all 8 ledger rows fit without internal scrolling at 1440x900 (%s <= %s)" % (d["ledgerOverflow"]["scrollH"], d["ledgerOverflow"]["clientH"]))
        check(d["focusOverflow"]["scrollH"] <= d["focusOverflow"]["clientH"] + 1, "running focus card content fits")
        check(d["quickOverflow"]["scrollH"] <= d["quickOverflow"]["clientH"] + 1, "running quick card content fits")
        check(d["disabled"] == {"daily": True, "launch": True, "selftest": True, "dry": True, "stop": False, "pause": False}, "running button states: only stop + preview pause available")
        REPORT["running_1440"] = {"rects": d["rects"], "progress": d["progress"], "preview_status": d["texts"]["previewStatus"], "viewer_class": d["classes"]["viewer"], "img": d["img"], "texts": d["texts"], "summary": d["summary"], "rows": d["rows"]}
        s = assert_no_h_overflow(view, "1440x900 running")
        check(s["docScrollHeight"] <= s["innerHeight"] + 1, "1440x900 running: full page fits in 900px without scrolling")
        path = save_shot(view, "overview-1440x900-running.png", (1440, 900))
        check(os.path.getsize(path) > 30000 and len({tuple(x) for x in REPORT["shots"]["overview-1440x900-running.png"]["samples"]}) >= 4, "running screenshot written and not blank")
        d_after = dom_state(view)
        REPORT["running_after_shot"] = {"preview_status": d_after["texts"]["previewStatus"], "viewer_class": d_after["classes"]["viewer"], "timer": d_after["texts"]["timer"]}

        # ---- responsive smoke: 1280x720 (short window scrolls vertically, never horizontally) ----
        view.resize(1280, 720)
        pump(0.5)
        wait_until(lambda: js(view, "window.innerWidth") == 1280, timeout=3, what="viewport 1280x720")
        d = dom_state(view)
        check(d["innerWidth"] == 1280 and d["innerHeight"] == 720, "viewport actually resized to 1280x720")
        s = assert_no_h_overflow(view, "1280x720 running", allow_vertical=True)
        check(s["docScrollHeight"] >= s["innerHeight"], "1280x720 running: page is scrollable vertically at this height: %r" % REPORT["vertical_scroll"]["1280x720 running"])
        check(s["focusOverflow"]["scrollH"] <= s["focusOverflow"]["clientH"] + 1 and s["quickOverflow"]["scrollH"] <= s["quickOverflow"]["clientH"] + 1, "1280x720: focus and quick cards keep their content")
        check("is-running" in s["classes"]["focus"] and len(s["rows"]) == 8, "1280x720: running state and 8 rows retained after resize")
        REPORT["smoke_1280_values"] = {"rects": s["rects"], "cols": s["stageCols"], "rows": s["stageRows"]}
        save_shot(view, "smoke-1280x720-running.png", (1280, 720))
        # Full-height companion capture for visual review of the whole short-window layout.
        view.resize(1280, int(s["docScrollHeight"]))
        pump(0.4)
        save_shot(view, "smoke-1280x720-running-full.png", (1280, int(s["docScrollHeight"])))
        view.resize(1280, 720)
        pump(0.4)

        # ---- 150% UI zoom smoke (effective CSS viewport ~853x480 → single column, no h-overflow) ----
        view.setZoomFactor(1.5)
        pump(0.7)
        d = dom_state(view)
        inner_w = js(view, "window.innerWidth")
        REPORT["zoom150"] = {"innerWidth": inner_w, "innerHeight": js(view, "window.innerHeight"), "zoom": view.zoomFactor(), "stageCols": d["stageCols"], "docScrollHeight": d["docScrollHeight"], "rects": d["rects"]}
        check(abs(view.zoomFactor() - 1.5) < 0.01, "zoom factor 1.5 applied")
        check(inner_w <= 900, "150%% zoom yields a narrow CSS viewport (%s px)" % inner_w)
        check(len(d["stageCols"].split()) == 1, "150%% zoom collapses stage to a single column: %r" % d["stageCols"])
        s = assert_no_h_overflow(view, "1280x720 @150% running", allow_vertical=True)
        check(s["docScrollHeight"] > s["innerHeight"], "150% zoom page scrolls vertically instead of clipping")
        check(s["rows"] and len(s["rows"]) == 8 and s["hidden"]["table"] is False, "150% zoom keeps ledger table rendered")
        check(s["focusOverflow"]["scrollW"] <= s["focusOverflow"]["clientW"] + 1 and s["quickOverflow"]["scrollW"] <= s["quickOverflow"]["clientW"] + 1, "150% zoom: cards do not overflow horizontally")
        save_shot(view, "smoke-1280x720-zoom150-running.png", (1280, 720))
        # zoomed idle/placeholder state too (lighter content) at same zoom
        view.setZoomFactor(1.0)
        pump(0.5)
        check(js(view, "window.innerWidth") == 1280, "viewport restored to 1280 CSS px after zoom smoke")

        # ---- compact desktop heights: embedded production content area (~1200×800 / 1080×780) fits in one view ----
        for (cw, ch) in ((1200, 800), (1080, 780)):
            view.resize(cw, ch)
            pump(0.8)
            wait_until(lambda: js(view, "window.innerWidth") == cw and js(view, "window.innerHeight") == ch, timeout=4, what="viewport %dx%d" % (cw, ch))
            cs = dom_state(view)
            assert_no_h_overflow(view, "%dx%d running compact" % (cw, ch))
            check(cs["docScrollHeight"] <= cs["innerHeight"] + 1, "%dx%d running: compact layout fits vertically without page scroll (%s <= %s)" % (cw, ch, cs["docScrollHeight"], cs["innerHeight"]))
            check(cs["focusOverflow"]["scrollH"] <= cs["focusOverflow"]["clientH"] + 1, "%dx%d running: focus card content fits (%r)" % (cw, ch, cs["focusOverflow"]))
            check(cs["quickOverflow"]["scrollH"] <= cs["quickOverflow"]["clientH"] + 1, "%dx%d running: quick card content fits (%r)" % (cw, ch, cs["quickOverflow"]))
            check(cs["previewOverflow"]["scrollH"] <= cs["previewOverflow"]["clientH"] + 1, "%dx%d running: preview card content fits (%r)" % (cw, ch, cs["previewOverflow"]))
            check(cs["previewOverflow"]["scrollW"] <= cs["previewOverflow"]["clientW"] + 1, "%dx%d running: preview card has no horizontal overflow" % (cw, ch))
            check(cs["ledgerOverflow"]["scrollH"] <= cs["ledgerOverflow"]["clientH"] + 1, "%dx%d running: all 8 ledger rows fit without internal scroll (%r)" % (cw, ch, cs["ledgerOverflow"]))
            check("is-running" in cs["classes"]["focus"] and len(cs["rows"]) == 8 and cs["rows"][4]["status"] == "运行中", "%dx%d running: live running state retained" % (cw, ch))
            REPORT["compact_%dx%d" % (cw, ch)] = {"rects": cs["rects"], "stageRows": cs["stageRows"], "focusOverflow": cs["focusOverflow"], "quickOverflow": cs["quickOverflow"], "ledgerOverflow": cs["ledgerOverflow"], "previewOverflow": cs["previewOverflow"], "doc": [cs["docScrollHeight"], cs["innerHeight"]]}
            if (cw, ch) == (1200, 800):
                save_shot(view, "overview-1200x800-running-compact.png", (1200, 800))
        view.resize(1440, 900)
        pump(0.6)
        wait_until(lambda: js(view, "window.innerWidth") == 1440, timeout=3, what="viewport restored to 1440x900")

        # ---- stop via click: immediate stopping state, duplicate clicks ignored, row preserved ----
        click(view, "btnStop")
        wait_text(view, "phaseText", "正在停止")
        d = dom_state(view)
        check(fake.stop_calls == ["停止按钮"], "stop click calls backend request_stop exactly once with expected reason")
        check(d["disabled"]["stop"] is True and d["texts"]["stopLabel"] == "正在停止…" and "is-stopping" in d["classes"]["focus"], "stopping state disables stop button and changes label/tone")
        check(d["disabled"]["daily"] is True and d["disabled"]["launch"] is True, "start actions remain locked while stopping")
        check(d["hidden"]["toast"] is False and d["texts"]["toast"] == "已请求停止，将在当前步骤的安全检查点收尾。", "stop acknowledgement toast shown")
        check("is-warn" in d["classes"]["toast"], "stop toast uses calm warning tone, not success")
        click(view, "btnStop")
        pump(0.25)
        check(fake.stop_calls == ["停止按钮"], "second click on stopping button is a UI no-op (backend also idempotent)")
        emit_progress(fake, {"type": "result", "id": "gift", "status": "fail", "actual": "用户停止", "detail": ""})
        fake.finish(last_run="09:21:05", stopped_log="每日任务 已停止")
        wait_text(view, "phaseText", "已停止")
        wait_text(view, "previewStatusText", "画面暂挂", timeout=7)
        d = dom_state(view)
        check(d["texts"]["focusTitle"] == "每日任务" and "is-stopped" in d["classes"]["focus"] and "is-stopped" in d["classes"]["phaseChip"], "stopped phase uses muted tone and keeps task name")
        check(d["texts"]["stepEyebrow"] == "本次结果" and d["texts"]["stepTitle"] == "已按请求停止；已完成的步骤保留在核对表中。", "stopped result copy shown")
        check(d["rows"][4]["status"] == "失败" and d["rows"][4]["actual"] == "用户停止" and "is-danger" in d["rows"][4]["cls"], "interrupted row marked failed with actual reason")
        check(d["texts"]["progressMeta"] == "已完成 5 / 8 步" and d["texts"]["progressPct"] == "63%", "stopped progress stays at completed count")
        check(d["disabled"]["stop"] is True and d["disabled"]["daily"] is False and d["disabled"]["launch"] is False and d["disabled"]["dry"] is False, "after stop, start actions unlock and stop disables")
        check(d["texts"]["dailyHint"] == "按已保存的勾选执行" and d["texts"]["stopLabel"] == "停止当前任务", "labels restore after task ends")
        check(d["texts"]["valLast"] == "09:21:05", "last run time updated after stopped run")
        check(d["hidden"]["viewerBadge"] is False and d["texts"]["badge"] == "上次画面 · 实时预览暂挂" and "is-warn" in d["classes"]["badge"], "after frames stop the held preview is honestly badged: %r/%r" % (d["texts"]["badge"], d["classes"]["badge"]))
        s = assert_no_h_overflow(view, "1440x900 stopped")
        check(s["docScrollHeight"] <= s["innerHeight"] + 1, "1440x900 stopped: page still fits without scrolling")
        # let the stop toast disappear for a clean stopped screenshot
        wait_until(lambda: dom_state(view)["hidden"]["toast"], timeout=6, what="stop toast auto-dismiss")
        save_shot(view, "overview-1440x900-stopped.png", (1440, 900))

        # ---- manual preview pause/resume is wired, idempotent and keeps last frame dimmed ----
        d = dom_state(view)
        before_src = d["img"]["srcLen"]
        click(view, "btnPause")
        wait_text(view, "previewStatusText", "已暂停")
        d = dom_state(view)
        check(d["pressed"]["pause"] == "true" and d["texts"]["pauseLabel"] == "继续预览" and d["pressed"]["pauseIcon"] == "#i-play", "pause toggles pressed state, label and icon")
        check(d["hidden"]["img"] is False and "has-frame" in d["classes"]["viewer"] and "is-dim" in d["classes"]["viewer"] and float(d["imgOpacity"]) < 0.6, "paused preview keeps last frame dimmed")
        check(d["hidden"]["viewerBadge"] is False and d["texts"]["badge"] == "预览已暂停 · 保留上一帧" and "is-muted" in d["classes"]["badge"], "paused held-frame badge shown")
        saved_len = bridge._frame_count
        bridge._last_frame_emit = 0.0
        fake.bridge.frame.emit(bgr)
        pump(0.3)
        d = dom_state(view)
        check(bridge._frame_count == saved_len and d["img"]["srcLen"] == before_src, "paused preview drops new frames")
        save_shot(view, "overview-1440x900-paused.png", (1440, 900))
        click(view, "btnPause")
        wait_until(lambda: dom_state(view)["pressed"]["pause"] == "false", timeout=4, what="resume acknowledged")
        bridge._last_frame_emit = 0.0
        fake.bridge.frame.emit(bgr)
        pump(0.35)
        wait_text(view, "previewStatusText", "实时")
        d = dom_state(view)
        check(d["pressed"]["pause"] == "false" and d["texts"]["pauseLabel"] == "暂停预览" and "is-dim" not in d["classes"]["viewer"] and float(d["imgOpacity"]) > 0.95, "resume restores live subscription")
        check(bridge._frame_count == saved_len + 1, "resumed preview accepts the next frame")

        # ---- console / network audit ----
        console = list(view.page.console)
        errors = [c for c in console if str(c["level"]) in ("2", "Error", "ErrorMessageLevel", "3")]
        REPORT["console"] = console
        REPORT["requests"] = view.interceptor.requests[:80]
        REPORT["blocked_requests"] = view.interceptor.blocked
        REPORT["served"] = view.handler.served
        check(not errors, "no console errors during all states: %r" % (errors[:3],))
        check(not view.interceptor.blocked, "no non-whitelisted requests were attempted: %r" % (view.interceptor.blocked[:3],))
        check(not view.page.blocked_navigations, "no navigation outside csp://app was attempted")
        remote = [r for r in view.interceptor.requests if r["scheme"] in ("http", "https", "ws", "wss")]
        check(not remote, "page made zero network requests")
        served_paths = {x["path"] for x in view.handler.served if x.get("allowed")}
        check({"overview.html", "overview.css", "overview.js", "overview_bridge.js", "qwebchannel.js", "backdrop.css", "backdrop.js", "csp_theme.css", "csp_theme.js", "csp_theme_light_overview.css"} <= served_paths, "all ten local assets served from whitelist")
        REPORT["checks_passed"] = len(PASSED)
    finally:
        close_view(view)
        bridge.stop()


def test_english_layout():
    os.environ["SP_UI_LANG"] = "en"  # env override wins over explicit pref inside sc.i18n
    i18n.set_language("en")
    fake = ScenarioController(last_run="08:12:36")
    bridge = OverviewWebBridge(fake, emit_ms=60)
    view = None
    try:
        view = open_view(bridge, 1440, 900)
        fake.status()
        bridge._flush_state()
        wait_text(view, "valGame", "Connected")
        d = dom_state(view)
        check(d["htmlLang"] == "en" and d["title"] == "Overview · Silver Palace", "English locale switches html lang and title")
        check(d["texts"]["phase"] == "Idle" and d["texts"]["focusTitle"] == "Standing by" and d["texts"]["timer"] == "Not started", "English idle focus copy")
        check(d["texts"]["valGame"] == "Connected" and d["texts"]["detGame"] == "1920 × 1080 · window (96, 64)" and d["texts"]["valScreen"] == "Game world" and d["texts"]["valAdmin"] == "Administrator", "English telemetry labels")
        check(d["texts"]["valLast"] == "08:12:36" and d["texts"]["detLast"] == "This session", "English last-run copy")
        check(d["texts"]["ledgerEmptyTitle"] == "No task records yet" and d["texts"]["progressMeta"] == "Not started yet" and d["texts"]["stepTitle"] == "Awaiting your command", "English empty/ledger copy")
        check(d["texts"]["stopLabel"] == "Stop current task" and d["disabled"]["stop"] is True, "English stop label + disabled while idle")
        check(d["texts"]["emptyTitle"] == "Waiting for the game frame…" and d["texts"]["pauseLabel"] == "Pause preview", "English preview placeholder and pause control")
        s = assert_no_h_overflow(view, "1440x900 idle EN")
        check(s["docScrollHeight"] <= s["innerHeight"] + 1, "English idle page fits 1440x900 without scrolling")
        check(s["quickOverflow"]["scrollH"] <= s["quickOverflow"]["clientH"] + 1 and s["focusOverflow"]["scrollH"] <= s["focusOverflow"]["clientH"] + 1, "English copy does not overflow quick/focus cards")
        save_shot(view, "overview-1440x900-idle-en.png", (1440, 900))
        # English running copy with synthetic plan (shorter path: launch + gift only)
        click(view, "btnDaily")
        wait_text(view, "focusTitle", "Daily Tasks")
        emit_progress(fake, {"type": "plan", "items": [{"id": "launch", "title": "启动游戏", "group": "launch"}, {"id": "gift", "title": "送礼", "group": "gift"}]})
        wait_until(lambda: len(dom_state(view)["rows"]) == 2, timeout=4, what="English 2-row plan")
        emit_progress(fake, {"type": "start", "id": "launch", "title": "启动游戏", "expected": exp_for(bridge, "launch")})
        wait_text(view, "stepTitle", "Launch game")
        emit_progress(fake, {"type": "result", "id": "launch", "status": "ok", "actual": "已在游戏世界", "detail": ""})
        wait_until(lambda: dom_state(view)["rows"][0]["status"] == "Done", timeout=4, what="English Done status")
        emit_progress(fake, {"type": "start", "id": "gift", "title": "送礼", "expected": exp_for(bridge, "gift")})
        wait_until(lambda: dom_state(view)["rows"][1]["status"] == "Running", timeout=4, what="English Running status")
        d = dom_state(view)
        check(d["texts"]["phase"] == "Running" and d["texts"]["kind"] == "Daily routine" and d["texts"]["stepEyebrow"] == "Step 02 of 02" and d["texts"]["stepTitle"] == "Gift", "English running focus strings")
        check(d["rows"][0]["status"] == "Done" and d["rows"][1]["status"] == "Running" and d["rows"][0]["step"] == "Launch game" and d["rows"][1]["step"] == "Gift", "English ledger statuses and step names")
        check(d["texts"]["progressMeta"] == "1 of 2 steps done" and d["texts"]["progressPct"] == "50%" and d["texts"]["dailyHint"] == "A task is running", "English progress wording and locked hint")
        check("Sent" not in d["texts"]["stepDetail"] and d["texts"]["stepDetail"].startswith("送出 1 份礼物"), "backend-provided expected text remains verbatim in English UI (as in production)")
        s = assert_no_h_overflow(view, "1440x900 running EN")
        check(s["docScrollHeight"] <= s["innerHeight"] + 1, "English running page fits 1440x900 without scrolling")
        check(s["quickOverflow"]["scrollH"] <= s["quickOverflow"]["clientH"] + 1 and s["focusOverflow"]["scrollH"] <= s["focusOverflow"]["clientH"] + 1, "English running copy fits focus/quick cards")
        save_shot(view, "overview-1440x900-running-en.png", (1440, 900))
        errors = [c for c in view.page.console if str(c["level"]) in ("2", "Error", "ErrorMessageLevel", "3")]
        check(not errors, "English run produced no console errors")
        REPORT["checks_passed"] = len(PASSED)
    finally:
        if view is not None:
            close_view(view)
        bridge.stop()
        os.environ["SP_UI_LANG"] = "zh"
        i18n.set_language("zh")


def exp_for(bridge, item_id):
    return bridge._expected_for(item_id)



def main():
    register_scheme()
    try:
        print("== idle + running (zh) ==")
        test_idle_and_running()
        print("PASS zh scenarios")
        print("== English layout ==")
        test_english_layout()
        print("PASS English layout")
        REPORT["ok"] = True
    except Exception:
        REPORT["ok"] = False
        REPORT["error"] = traceback.format_exc()
        traceback.print_exc()
    finally:
        REPORT["checks_passed"] = len(PASSED)
        REPORT["checks"] = PASSED
        REPORT["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(SHOTS, "ui-test-report.json"), "w", encoding="utf-8") as fh:
            json.dump(REPORT, fh, ensure_ascii=False, indent=2)
        print("checks passed:", len(PASSED))
        print("report:", os.path.join(SHOTS, "ui-test-report.json"))
        sys.stdout.flush()
        code = 0 if REPORT.get("ok") else 1
        if sys.platform == "win32":
            import subprocess
            subprocess.Popen(["taskkill", "/F", "/T", "/PID", str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            time.sleep(2)
        os._exit(code)


if __name__ == "__main__":
    main()
