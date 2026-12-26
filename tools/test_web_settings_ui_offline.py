"""Real Qt WebEngine integration test + screenshot capture for the settings page.

Runs the actual local web/settings.html in a private off-the-record profile with
its own test-only csp:// handler, the real QWebChannel transport, and the real
SettingsWebBridge.  The controller is a synthetic in-memory/temporary-file fake:
no MainWindow, no game, no real config, no Explorer window and no network.

Run with the isolated WebEngine venv, for example:
  F:\\bsp\\_research\\webengine-spike\\venv\\Scripts\\python.exe tools\\test_web_settings_ui_offline.py
Screenshots and JSON evidence are written to F:\\bsp\\_research\\ui-settings-build\\.
"""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1")
os.environ.setdefault("QT_FONT_DPI", "96")  # synthetic 96-DPI baseline, independent of the desktop's native scaling
os.environ.setdefault("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-features=CalculateNativeWinOcclusion")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if sys.prefix != sys.base_prefix:
    _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
    if os.path.isdir(_base_site) and _base_site not in sys.path:
        sys.path.append(_base_site)

WEB_ROOT = os.path.join(ROOT, "web")
OUT = os.environ.get("CSP_SETTINGS_OUT") or os.path.join(os.path.dirname(ROOT), "_research", "ui-settings-build")
os.makedirs(OUT, exist_ok=True)

try:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QUrl, Qt  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWebChannel import QWebChannel  # noqa: E402
    from PySide6.QtWebEngineCore import (  # noqa: E402
        QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
        QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402
except Exception as exc:  # pragma: no cover - lets QtWidgets-only environments skip explicitly
    print("SKIP web settings UI: PySide6 WebEngine is not available here: %r" % (exc,))
    sys.exit(0)

from sc import i18n  # noqa: E402
from gui import web_settings_bridge as ws  # noqa: E402

SCHEME = b"csp"
HOST = "app"
WEB_FILES = {
    "settings.html": "text/html; charset=utf-8",
    "settings.css": "text/css; charset=utf-8",
    "settings.js": "text/javascript; charset=utf-8",
    "settings_bridge.js": "text/javascript; charset=utf-8",
    "qwebchannel.js": "text/javascript; charset=utf-8",
    "backdrop.css": "text/css; charset=utf-8",
    "backdrop.js": "text/javascript; charset=utf-8",
    "csp_theme.css": "text/css; charset=utf-8",
    "csp_theme.js": "text/javascript; charset=utf-8",
    "csp_theme_light_settings.css": "text/css; charset=utf-8",
}
DPR_CHILD = "--dpr150" in sys.argv
EVIDENCE = []


def register_scheme():
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.HostAndPort)
    scheme.setDefaultPort(-1)
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.LocalScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
    )
    QWebEngineUrlScheme.registerScheme(scheme)


# Must be registered before QApplication or any WebEngine object exists.
register_scheme()
APP = QApplication.instance() or QApplication(sys.argv[:1])


def allowed_url(url):
    return url.scheme() == "csp" and url.host() == HOST and url.path().lstrip("/") in WEB_FILES


class TestSchemeHandler(QWebEngineUrlSchemeHandler):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.served = []

    def requestStarted(self, job):  # noqa: N802
        url = job.requestUrl()
        path = url.path().lstrip("/")
        if url.host() != HOST or path not in WEB_FILES or "/" in path or "\\" in path or ".." in path:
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


class TestInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.requests = []
        self.blocked = []

    def interceptRequest(self, info):  # noqa: N802
        url = info.requestUrl()
        ok = allowed_url(url)
        rec = {"url": url.toString(), "scheme": url.scheme(), "host": url.host(), "allowed": ok}
        if len(self.requests) < 500:
            self.requests.append(rec)
        if not ok:
            info.block(True)
            if len(self.blocked) < 100:
                self.blocked.append(rec)


class TestPage(QWebEnginePage):
    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console_messages = []
        self.blocked_navigations = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
        ok = allowed_url(url)
        if not ok:
            self.blocked_navigations.append(url.toString())
        return ok

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):  # noqa: N802
        value = int(level.value) if hasattr(level, "value") else str(level)
        if len(self.console_messages) < 300:
            self.console_messages.append({"level": value, "message": str(message)[:600], "line": int(lineNumber)})


class Harness(QWidget):
    def __init__(self, bridge, width, height):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.resize(width, height)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self.view)
        self.profile = QWebEngineProfile(self)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        try:
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        except Exception:
            pass
        self.handler = TestSchemeHandler(self)
        self.profile.installUrlSchemeHandler(SCHEME, self.handler)
        self.interceptor = TestInterceptor(self)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        settings = self.profile.settings()
        for name, value in (
            ("LocalContentCanAccessRemoteUrls", False), ("LocalContentCanAccessFileUrls", False),
            ("JavascriptCanOpenWindows", False), ("JavascriptCanAccessClipboard", False),
            ("LocalStorageEnabled", False), ("PluginsEnabled", False),
            ("FullScreenSupportEnabled", False), ("ErrorPageEnabled", False),
        ):
            attr = getattr(QWebEngineSettings.WebAttribute, name, None)
            if attr is not None:
                settings.setAttribute(attr, value)
        self.page = TestPage(self.profile, self)
        self.page.setBackgroundColor(QColor("#0a0d12"))
        self.view.setPage(self.page)
        self.channel = QWebChannel(self)
        self.channel.registerObject("cspSettings", bridge)
        self.page.setWebChannel(self.channel)
        self.bridge = bridge
        self.page.loadFinished.connect(self._loaded)
        self.last_load_ok = None

    def _loaded(self, ok):
        self.last_load_ok = bool(ok)

    def load(self):
        self.view.load(QUrl("csp://app/settings.html"))


class FakeSettingsController:
    """Synthetic controller: persisted values live only in memory/temp file."""

    def __init__(self, tmp_root):
        self.values = {key: ws.DEFAULTS[key] for key in ws.FIELDS}
        self.tmp_root = tmp_root
        self.config_path = os.path.join(tmp_root, "config.json")
        self.runtime_language = "zh"
        self.commit_error = None
        self.read_error = None
        self.cleanup_result = {"ran": True, "ok": True, "removed_count": 3, "skipped": False}
        self.cleanup_calls = 0
        self.commit_calls = []
        self.choose_results = []
        self.choose_calls = []
        self.choose_error = False
        self.opened = []
        self.opening_error = False
        self.open_calls = 0
        self.launch_calls = 0
        self.launch_error = None
        self._persist()

    def _persist(self):
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self.values, fh, ensure_ascii=False, indent=2)

    def read(self):
        if self.read_error:
            raise RuntimeError("synthetic read failure")
        return dict(self.values)

    def commit(self, values, changed):
        self.commit_calls.append(tuple(changed))
        if self.commit_error:
            raise ws.SettingsOperationError(self.commit_error)
        self.values = dict(values)
        self._persist()
        cleanup = None
        if any(field in changed for field in ws.SHOT_FIELDS):
            cleanup = copy.deepcopy(self.cleanup_result)
            if values.get("auto_cleanup", True):
                self.cleanup_calls += 1
            else:
                cleanup = {"ran": True, "ok": True, "removed_count": 0, "skipped": True}
        return {"cleanup": cleanup}

    def check_launcher(self, path):
        if "Missing" in path:
            return "launcher_not_found"
        if path.lower().endswith("folder.exe"):
            return "launcher_not_file"
        return None

    def choose_launcher(self, initial):
        self.choose_calls.append(initial)
        if self.choose_error:
            raise RuntimeError("synthetic dialog failure")
        return self.choose_results.pop(0) if self.choose_results else None

    def open_directory(self, kind):
        self.open_calls += 1
        if self.opening_error:
            raise ws.SettingsOperationError("path_missing")
        self.opened.append(kind)

    def launch_game(self):
        self.launch_calls += 1
        if self.launch_error:
            raise ws.SettingsOperationError(self.launch_error)

    def get_backdrop_service(self):
        # Real in-memory backdrop service for the appended appearance section
        # (defaults only; no local image is read by this UI test).
        if not hasattr(self, "_backdrop_service"):
            from types import SimpleNamespace
            from gui.web_backdrop import BackdropService
            from sc import ui_backdrop as ub
            host = SimpleNamespace(cfg={"ui": dict(ub.BACKDROP_DEFAULTS)})
            self._backdrop_host = host
            self._backdrop_service = BackdropService(host)
        return self._backdrop_service

    def get_paths(self):
        return {
            "root": r"D:\CSP-Workspace\SilverPalace",
            "config": "config.json",
            "shots": "shots\\",
            "logs": "logs\\",
            "templates": "templates\\",
        }


def pump(seconds=0.05):
    end = time.time() + seconds
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.004)


def wait_until(fn, timeout=10.0, interval=0.025, what="condition"):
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
        time.sleep(interval)
    raise AssertionError("timeout waiting for %s; last=%r" % (what, last))


def js(h, expr, timeout=8.0):
    box = {"done": False, "value": None}

    def cb(value):
        box["value"] = value
        box["done"] = True

    h.page.runJavaScript(expr, cb)
    wait_until(lambda: box["done"], timeout=timeout, what="runJavaScript " + expr[:80])
    return box["value"]


def js_json(h, expr, timeout=8.0):
    raw = js(h, "JSON.stringify(" + expr + ")", timeout)
    return json.loads(raw) if raw is not None else None


def dom_ready(h):
    return js(h, "document.documentElement.dataset.ready")


def wait_ready(h, timeout=20.0):
    wait_until(lambda: dom_ready(h) in ("1", "error"), timeout=timeout, what="settings page boot")
    state = js_json(h, "({ready:document.documentElement.dataset.ready,bridge:document.documentElement.dataset.bridge,"
                       "status:document.documentElement.dataset.status,title:document.title})")
    if state.get("ready") != "1":
        diag = {"state": state, "console": h.page.console_messages[-12:],
                "blocked": h.interceptor.blocked[:8], "served": h.handler.served[-12:]}
        raise AssertionError("settings page failed to boot: " + json.dumps(diag, ensure_ascii=False))
    pump(0.3)


def snapshot_state(h):
    return js_json(h, "Object.assign({}, document.documentElement.dataset)")


def set_text(h, element_id, value, event="input"):
    code = ("(function(){var el=document.getElementById(%s); el.value=%s; "
            "el.dispatchEvent(new Event(%s,{bubbles:true})); return true;})()"
            % (json.dumps(element_id), json.dumps(value), json.dumps(event)))
    return js(h, code)


def set_select(h, element_id, value):
    code = ("(function(){var el=document.getElementById(%s); el.value=%s; "
            "el.dispatchEvent(new Event('change',{bubbles:true})); return el.value;})()"
            % (json.dumps(element_id), json.dumps(value)))
    return js(h, code)


def click(h, element_id):
    return js(h, "(function(){var el=document.getElementById(%s); el.click(); return true;})()" % json.dumps(element_id))


def input_value(h, element_id):
    return js(h, "document.getElementById(%s).value" % json.dumps(element_id))


def console_errors(h):
    return [m for m in h.page.console_messages if isinstance(m.get("level"), int) and m["level"] >= 2]


def layout_info(h):
    raw = js(h, r"""(function(){
      var vw = window.innerWidth, vh = window.innerHeight, doc = document.documentElement;
      var offenders = [];
      var els = document.querySelectorAll('body *');
      for (var i = 0; i < els.length; i++) {
        var el = els[i];
        if (!(el instanceof HTMLElement || el instanceof SVGElement)) continue;
        if (el.closest('.ambient, .icon-sprite, .skip-link, .toast, [hidden], #cleanupDialog')) continue;
        var cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden' || cs.position === 'fixed') continue;
        var r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) continue;
        if (r.right > vw + 1.5 || r.left < -1.5) {
          var cls = el.className;
          if (cls && typeof cls !== 'string') cls = cls.baseVal || '';
          offenders.push({tag: el.tagName, id: el.id, cls: String(cls).slice(0, 50), left: Math.round(r.left), right: Math.round(r.right)});
        }
      }
      var bar = document.getElementById('savebar').getBoundingClientRect();
      var rail = document.querySelector('.rail').getBoundingClientRect();
      var firstCard = document.querySelector('.settings-card').getBoundingClientRect();
      var pane = document.getElementById('fields');
      var paneRect = pane.getBoundingClientRect();
      return JSON.stringify({
        vw: vw, vh: vh, dpr: window.devicePixelRatio,
        scrollWidth: Math.max(doc.scrollWidth, document.body.scrollWidth),
        bodyScrollWidth: document.body.scrollWidth,
        scrollHeight: doc.scrollHeight, overflow: Math.max(doc.scrollWidth, document.body.scrollWidth) - vw,
        offenders: offenders.slice(0, 12),
        barTop: Math.round(bar.top), barBottom: Math.round(bar.bottom), barVisible: bar.top >= 0 && bar.bottom <= vh + 1,
        fieldsTop: Math.round(paneRect.top), fieldsBottom: Math.round(paneRect.bottom),
        fieldsClientHeight: pane.clientHeight, fieldsScrollHeight: pane.scrollHeight,
        fieldsScrollTop: Math.round(pane.scrollTop),
        fieldsOverflow: Math.max(0, pane.scrollWidth - pane.clientWidth),
        railPosition: getComputedStyle(document.querySelector('.rail')).position,
        railWidth: Math.round(rail.width), firstCardWidth: Math.round(firstCard.width),
        firstCardHeight: Math.round(firstCard.height)
      });
    })()""")
    return json.loads(raw)


def assert_layout(h, label, expect_dpr=None):
    info = layout_info(h)
    assert info["overflow"] <= 0, (label, info)
    assert info["fieldsOverflow"] <= 1, (label, info)
    assert info["offenders"] == [], (label, info["offenders"])
    assert info["barVisible"], (label, info)
    assert info["fieldsBottom"] <= info["barTop"] + 1, ("save bar must not cover the scrolling settings pane", label, info)
    assert info["fieldsScrollHeight"] > info["fieldsClientHeight"] + 10, (label, info)
    if expect_dpr is not None:
        assert abs(info["dpr"] - expect_dpr) < 0.02, (label, info["dpr"])
    return info


def screenshot(h, name, layout=None):
    pump(0.45)
    pix = h.view.grab()
    assert not pix.isNull(), name
    path = os.path.join(OUT, name)
    ok = pix.save(path, "PNG")
    assert ok and os.path.exists(path) and os.path.getsize(path) > 5000, (path, ok)
    img = pix.toImage()
    entry = {
        "name": name, "path": path, "pixel_width": pix.width(), "pixel_height": pix.height(),
        "device_pixel_ratio": pix.devicePixelRatio(), "layout": layout or layout_info(h),
        "captured_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    EVIDENCE.append(entry)
    print("SHOT %s %sx%s dpr=%s" % (name, pix.width(), pix.height(), entry["device_pixel_ratio"]), flush=True)
    return entry


def write_evidence(name="ui-evidence.json"):
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "screenshots": EVIDENCE}, fh, ensure_ascii=False, indent=2)
    print("EVIDENCE %s" % path, flush=True)


def static_security_audit():
    with open(os.path.join(WEB_ROOT, "settings.html"), encoding="utf-8") as fh:
        html = fh.read()
    with open(os.path.join(WEB_ROOT, "settings.css"), encoding="utf-8") as fh:
        css = fh.read()
    with open(os.path.join(WEB_ROOT, "settings.js"), encoding="utf-8") as fh:
        jsrc = fh.read()
    with open(os.path.join(WEB_ROOT, "settings_bridge.js"), encoding="utf-8") as fh:
        bsrc = fh.read()
    csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
    assert csp, "CSP meta must be present"
    csp_text = csp.group(1)
    for part in ("default-src 'none'", "script-src 'self'", "style-src 'self'", "img-src 'self' data:",
                 "font-src 'self'", "connect-src 'none'", "object-src 'none'", "frame-src 'none'",
                 "base-uri 'none'", "form-action 'none'"):
        assert part in csp_text, part
    assert "unsafe-inline" not in csp_text and "unsafe-eval" not in csp_text and "http" not in csp_text
    for name, text in (("html", html), ("css", css), ("settings.js", jsrc), ("settings_bridge.js", bsrc)):
        assert "http://" not in text and "https://" not in text and "//cdn" not in text.lower(), name
    assert "style=" not in html, "inline style attribute found"
    assert not re.search(r"\son[a-z]+\s*=", html), "inline event handler attribute found"
    for attrs, body in re.findall(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.S | re.I):
        assert "src=" in attrs and body.strip() == "", attrs
    assert "javascript:" not in html.lower()
    assert len(re.findall(r"<script\b", html)) == 5
    assert re.findall(r'<script src="([^"]+)"', html) == ["csp_theme.js", "backdrop.js", "qwebchannel.js", "settings_bridge.js", "settings.js"]
    assert re.findall(r'<link[^>]+href="([^"]+)"', html) == ["settings.css", "backdrop.css", "csp_theme.css", "csp_theme_light_settings.css"]
    for needle in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                   "fetch(", "XMLHttpRequest", "WebSocket", "localStorage", "sessionStorage", "import("):
        assert needle not in jsrc, needle
        assert needle not in bsrc, needle
    assert "innerHTML" not in css
    assert "@import" not in css and "@font-face" not in css and "expression(" not in css
    assert not re.search(r"url\(", css), "no external url() is needed"
    assert "data:text/css" not in html
    assert "http" not in csp_text
    assert "<iframe" not in html.lower() and "<object" not in html.lower()
    print("PASS static security audit: strict CSP, local assets only, no inline script/style/handlers, no HTML sinks", flush=True)


def run_dpr_child():
    """1280x720 CSS at 150% (expected 1920x1080 physical screenshot)."""
    os.environ["SP_UI_LANG"] = "zh"
    i18n.set_language("zh")
    with tempfile.TemporaryDirectory(prefix="csp_settings_dpr_") as tmp:
        ctl = FakeSettingsController(tmp)
        bridge = ws.SettingsWebBridge(ctl)
        h = Harness(bridge, 1280, 720)
        h.show()
        pump(0.15)
        h.load()
        wait_ready(h)
        info = assert_layout(h, "1280x720@150%", expect_dpr=1.5)
        assert 1270 <= info["vw"] <= 1290 and 710 <= info["vh"] <= 730, info
        assert info["fieldsScrollHeight"] > info["fieldsClientHeight"] + 10, info
        entry = screenshot(h, "settings-1280x720-dpr150.png", layout=info)
        assert info["dpr"] == entry["device_pixel_ratio"] or abs(info["dpr"] - 1.5) < 0.02
        assert entry["pixel_width"] >= 1900 and entry["pixel_height"] >= 1070, entry
        errs = console_errors(h)
        assert not errs, errs
        assert h.interceptor.blocked == [], h.interceptor.blocked
        h.close()
        pump(0.2)
        write_evidence("ui-evidence-dpr150.json")
        print("PASS 1280x720 @ 150%%: viewport=%sx%s dpr=%s pixels=%sx%s no horizontal overflow, save bar visible"
              % (info["vw"], info["vh"], info["dpr"], entry["pixel_width"], entry["pixel_height"]), flush=True)
    return 0


def run_main_flow():
    old_env = os.environ.get("SP_UI_LANG")
    old_lang = i18n.LANG
    os.environ["SP_UI_LANG"] = "zh"
    i18n.set_language("zh")
    static_security_audit()
    tmp = tempfile.TemporaryDirectory(prefix="csp_settings_ui_")
    ctl = FakeSettingsController(tmp.name)
    bridge = ws.SettingsWebBridge(ctl)
    h = Harness(bridge, 1440, 900)
    try:
        h.show()
        pump(0.15)
        h.load()
        wait_ready(h)
        assert h.view.url().toString() == "csp://app/settings.html", h.view.url().toString()
        assert h.profile.isOffTheRecord() is True
        assert h.interceptor.blocked == [], h.interceptor.blocked
        served = [entry["path"] for entry in h.handler.served if entry.get("allowed")]
        assert set(served) == set(WEB_FILES), served
        assert all(entry.get("allowed") for entry in h.handler.served), h.handler.served
        assert console_errors(h) == [], h.page.console_messages
        ds = snapshot_state(h)
        assert ds["ready"] == "1" and ds["bridge"] == "connected" and ds["status"] == "clean", ds
        assert ds["language"] == "zh" and ds["dirty"] == "0" and ds["saving"] == "0", ds

        # --- default state, DOM values, accessibility wiring ------------------
        defaults = js_json(h, """({
          language: document.getElementById('language').value,
          minimize: document.getElementById('autoMinimize').checked,
          preview: document.getElementById('previewMs').value,
          launcher: document.getElementById('launcherPath').value,
          args: document.getElementById('launchArgs').value,
          cleanup: document.getElementById('autoCleanup').checked,
          days: document.getElementById('keepDays').value,
          mask: document.getElementById('maskUid').checked,
          minimizeState: document.getElementById('minimizeState').textContent,
          cleanupState: document.getElementById('cleanupState').textContent,
          maskState: document.getElementById('maskState').textContent,
          runtimeInline: document.getElementById('runtimeInline').textContent,
          summaryLanguage: document.getElementById('summaryLanguage').textContent,
          summaryRetention: document.getElementById('summaryRetention').textContent,
          summaryMask: document.getElementById('summaryMask').textContent,
          rootPath: document.getElementById('rootPath').textContent,
          footerTitle: document.getElementById('saveStateTitle').textContent,
          footerDetailHidden: document.getElementById('saveStateDetail').hidden,
          saveDisabled: document.getElementById('saveChanges').disabled,
          resetDisabled: document.getElementById('resetChanges').disabled,
          pill: document.getElementById('pillText').textContent,
          title: document.title,
          htmlLang: document.documentElement.lang
        })""")
        assert defaults["language"] == "auto" and defaults["minimize"] is True, defaults
        assert defaults["preview"] == "1200" and defaults["launcher"] == "" and defaults["args"] == "", defaults
        assert defaults["cleanup"] is True and defaults["days"] == "7" and defaults["mask"] is True, defaults
        assert defaults["minimizeState"] == "已开启" and defaults["cleanupState"] == "已开启" and defaults["maskState"] == "已开启", defaults
        assert defaults["runtimeInline"] == "当前界面：简体中文", defaults
        assert defaults["summaryLanguage"] == "简体中文" and defaults["summaryRetention"] == "7 天" and defaults["summaryMask"] == "已开启", defaults
        assert defaults["rootPath"] == r"D:\CSP-Workspace\SilverPalace", defaults
        assert defaults["footerTitle"] == "所有更改已保存" and defaults["footerDetailHidden"] is True, defaults
        assert defaults["saveDisabled"] is True and defaults["resetDisabled"] is True, defaults
        assert defaults["pill"] == "已连接" and defaults["title"] == "设置 · Silver Palace" and defaults["htmlLang"] == "zh-CN", defaults
        # every form control is labelled; errors/status are live regions
        a11y = js_json(h, """({
          unlabelled: Array.from(document.querySelectorAll('input,select')).filter(function(el){
            if (el.id === '') return true;
            if (el.getAttribute('aria-labelledby')) return false;
            if (el.getAttribute('aria-label')) return false;
            return !document.querySelector('label[for="' + el.id + '"]') && !el.closest('label');
          }).map(function(el){return el.id;}),
          focusables: Array.from(document.querySelectorAll('a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled)')).map(function(el){
            return {id: el.id || null, tag: el.tagName, text: (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 40)};
          }),
          fieldsetDisabled: document.getElementById('fields').disabled,
          savebarRole: document.querySelector('.save-status').getAttribute('role'),
          savebarLive: document.querySelector('.save-status').getAttribute('aria-live'),
          alertCount: document.querySelectorAll('[role="alert"]').length,
          toastRole: document.getElementById('toast').getAttribute('role'),
          dialogRole: document.getElementById('cleanupDialog').tagName,
          cssFocusVisible: Array.from(document.styleSheets).some(function(sheet){
            try { return Array.from(sheet.cssRules).some(function(r){return r.cssText && r.cssText.indexOf(':focus-visible') >= 0;}); }
            catch(e){ return false; }
          })
        })""")
        assert a11y["unlabelled"] == [], a11y["unlabelled"]
        assert a11y["fieldsetDisabled"] is False and a11y["savebarRole"] == "status" and a11y["savebarLive"] == "polite", a11y
        # 4 original settings alerts + the live appearance-preview error region mounted by backdrop.js.
        assert a11y["alertCount"] == 5 and a11y["dialogRole"] == "DIALOG" and a11y["cssFocusVisible"] is True, a11y
        assert any(item["id"] == "language" for item in a11y["focusables"])
        assert any(item["id"] == "browseLauncher" for item in a11y["focusables"])
        assert not any(item["id"] == "saveChanges" for item in a11y["focusables"]), "clean page keeps submit disabled"
        raw_globals = js(h, "JSON.stringify({csp:typeof window.csp,cspSettings:typeof window.cspSettings,__bridgeRaw:typeof window.__bridgeRaw,bridgeKeys:Object.keys(window.CspSettingsBridge),frozen:Object.isFrozen(window.CspSettingsBridge)})")
        raw_globals = json.loads(raw_globals)
        assert raw_globals == {"csp": "undefined", "cspSettings": "undefined", "__bridgeRaw": "undefined", "bridgeKeys": ["connect"], "frozen": True}, raw_globals

        # --- default screenshot 1440x900 -------------------------------------
        info = assert_layout(h, "1440x900 default", expect_dpr=1.0)
        assert 1430 <= info["vw"] <= 1450 and 890 <= info["vh"] <= 910, info
        assert info["railPosition"] == "relative" and info["railWidth"] >= 190, info
        assert info["fieldsScrollHeight"] > info["fieldsClientHeight"] + 10, info
        shot_default = screenshot(h, "settings-1440x900.png", info)
        assert shot_default["pixel_width"] == 1440 and shot_default["pixel_height"] == 900, shot_default
        print("PASS 1440x900 default: %s" % json.dumps(info, ensure_ascii=False), flush=True)

        # supplemental evidence: the lower half (screenshots/privacy + local storage) in the inner scroll pane
        js(h, "(function(){var f=document.getElementById('fields'); f.scrollTo({top:f.scrollHeight,behavior:'instant'}); return true;})()")
        wait_until(lambda: js(h, "(function(){var f=document.getElementById('fields'); return f.scrollTop + f.clientHeight >= f.scrollHeight - 3;})()"), 4, what="settings pane scrolled to bottom")
        pump(0.25)
        info_lower = assert_layout(h, "1440x900 lower")
        assert info_lower["fieldsScrollTop"] > 300 and info_lower["fieldsTop"] >= info["fieldsTop"], info_lower
        # The appearance section was appended after storage; the bottom of the pane is now its section.
        assert js(h, "document.querySelector('.rail-link.is-active').getAttribute('data-target')") == "section-appearance"
        shot_lower = screenshot(h, "settings-1440x900-lower.png", info_lower)
        assert shot_lower["pixel_width"] == 1440 and shot_lower["pixel_height"] == 900, shot_lower
        js(h, "(function(){var f=document.getElementById('fields'); f.scrollTo({top:0,behavior:'instant'}); return true;})()")
        wait_until(lambda: js(h, "document.getElementById('fields').scrollTop") <= 1, 4, what="settings pane scrolled back to top")
        pump(0.25)

        # --- responsive smoke at DPR 1 ----------------------------------------
        for width, height, shot_name in ((1280, 720, "settings-1280x720.png"), (1024, 720, None), (900, 600, None), (800, 600, None)):
            h.resize(width, height)
            pump(0.28)
            inf = assert_layout(h, "%dx%d@100%%" % (width, height), expect_dpr=1.0)
            assert abs(inf["vw"] - width) <= 2 and abs(inf["vh"] - height) <= 2, (width, height, inf)
            if width <= 1020:
                assert inf["railPosition"] == "static", inf
            if shot_name:
                shot = screenshot(h, shot_name, inf)
                assert shot["pixel_width"] == width and shot["pixel_height"] == height, shot
            print("PASS responsive %dx%d: overflow=%s rail=%s card=%spx" % (width, height, inf["overflow"], inf["railPosition"], inf["firstCardWidth"]), flush=True)
        h.resize(1440, 900)
        pump(0.3)
        assert js(h, "window.innerWidth") == 1440

        # --- client-side numeric validation -----------------------------------
        set_text(h, "previewMs", "250")
        click(h, "saveChanges")
        wait_until(lambda: js(h, "document.documentElement.dataset.status") == "error", 5, what="range validation status")
        err = js_json(h, "({msg:document.getElementById('previewError').textContent,hidden:document.getElementById('previewError').hidden,invalid:document.getElementById('previewMs').getAttribute('aria-invalid'),title:document.getElementById('saveStateTitle').textContent,detail:document.getElementById('saveStateDetail').textContent,commits:0})")
        # expected localized range error uses backend limits
        assert "300" in err["msg"] and "2147483647" in err["msg"], err
        assert err["hidden"] is False and err["invalid"] == "true", err
        assert err["title"] == "保存失败" and err["detail"] == "请检查标记的字段。", err
        assert ctl.commit_calls == [], ctl.commit_calls
        assert snapshot_state(h)["status"] == "error"

        set_text(h, "keepDays", "91")
        click(h, "saveChanges")
        pump(0.1)
        assert js(h, "document.getElementById('keepDays').getAttribute('aria-invalid')") == "true"
        assert ctl.commit_calls == [], ctl.commit_calls
        msg_days = js(h, "document.getElementById('keepDaysError').textContent")
        assert "1" in msg_days and "90" in msg_days, msg_days

        set_text(h, "keepDays", "")
        click(h, "saveChanges")
        pump(0.08)
        assert js(h, "document.getElementById('keepDaysError').textContent") == "请输入整数天数，例如 7。", js(h, "document.getElementById('keepDaysError').textContent")
        set_text(h, "previewMs", "abc")
        click(h, "saveChanges")
        pump(0.08)
        assert js(h, "document.getElementById('previewError').textContent") == "请输入整数毫秒值，例如 1200。"
        assert ctl.commit_calls == []

        # editing clears the field error and recomputes dirty state
        set_text(h, "previewMs", "500")
        assert js(h, "document.getElementById('previewError').hidden") is True
        inv = js(h, "document.getElementById('previewMs').getAttribute('aria-invalid')")
        assert not inv, repr(inv)
        set_text(h, "keepDays", "14")
        assert js(h, "document.getElementById('keepDaysError').hidden") is True
        assert snapshot_state(h)["status"] == "dirty"
        dirty_text = js(h, "document.getElementById('saveStateTitle').textContent")
        assert dirty_text == "有 2 项未保存的更改", dirty_text
        assert js(h, "document.getElementById('saveChanges').disabled") is False

        # discard restores the baseline and clears errors
        click(h, "resetChanges")
        assert input_value(h, "previewMs") == "1200" and input_value(h, "keepDays") == "7"
        assert snapshot_state(h)["status"] == "clean"
        assert js(h, "document.getElementById('saveChanges').disabled") is True

        # --- browse mediator, staged edits, confirmation, real commit ----------
        ctl.choose_results = [r"D:\Games\SilverPalaceLauncherGlobal.exe"]
        click(h, "browseLauncher")
        wait_until(lambda: input_value(h, "launcherPath") == r"D:\Games\SilverPalaceLauncherGlobal.exe", 6, what="browse fills launcher path")
        assert ctl.choose_calls == [""], ctl.choose_calls
        assert ctl.commit_calls == [], "browsing must only stage the path, not save"
        assert snapshot_state(h)["status"] == "dirty"
        assert input_value(h, "language") == "auto"
        set_select(h, "language", "en")
        click(h, "autoMinimize")
        set_text(h, "previewMs", "500")
        set_text(h, "launchArgs", '--profile "work"')
        set_text(h, "keepDays", "14")
        click(h, "maskUid")
        assert js(h, "document.getElementById('minimizeState').textContent") == "已关闭"
        assert js(h, "document.getElementById('maskState').textContent") == "已关闭"
        assert js(h, "document.getElementById('cleanupState').textContent") == "已开启"
        dirty7 = js(h, "document.getElementById('saveStateTitle').textContent")
        assert dirty7 == "有 7 项未保存的更改", dirty7
        assert js(h, "document.getElementById('runtimeInline').textContent") == "当前界面：简体中文", "runtime stays zh until restart"
        assert js(h, "document.getElementById('summaryLanguage').textContent") == "简体中文", "summary shows saved active values, not draft"

        click(h, "saveChanges")
        wait_until(lambda: js(h, "document.getElementById('cleanupDialog').open") is True, 8, what="cleanup confirmation dialog")
        pump(0.25)
        dlg = js_json(h, "({open:document.getElementById('cleanupDialog').open,title:document.getElementById('cleanupDialogTitle')?document.getElementById('cleanupDialogTitle').textContent:'',detail:document.getElementById('cleanupDialogDetail').textContent,active:document.activeElement&&document.activeElement.id,modal:document.getElementById('cleanupDialog').matches(':modal')})")
        # title id in markup is cleanupTitleDialog
        dlg2 = js_json(h, "({title:document.getElementById('cleanupTitleDialog').textContent,cancel:document.getElementById('dialogCancel').textContent,confirm:document.getElementById('dialogConfirm').textContent,cancelDisabled:document.getElementById('dialogCancel').disabled,confirmDisabled:document.getElementById('dialogConfirm').disabled})")
        assert dlg["open"] is True and dlg["modal"] is True, dlg
        assert dlg2["title"] == "确认清理旧截图？" and dlg2["cancel"] == "取消，暂不保存" and dlg2["confirm"] == "确认清理并保存", dlg2
        assert "14" in dlg["detail"] and "shots\\" in dlg["detail"], dlg["detail"]
        assert dlg2["cancelDisabled"] is False and dlg2["confirmDisabled"] is False, dlg2
        assert ctl.commit_calls == [], "confirmation preflight must not write anything"
        assert snapshot_state(h)["status"] == "dirty"
        assert ctl.values["preview_ms"] == 1200 and ctl.values["keep_days"] == 7
        shot_confirm = screenshot(h, "settings-1440x900-confirm.png")
        assert shot_confirm["pixel_width"] == 1440 and shot_confirm["pixel_height"] == 900

        click(h, "dialogCancel")
        wait_until(lambda: js(h, "document.getElementById('cleanupDialog').open") is False, 4, what="dialog cancel closes")
        pump(0.1)
        assert ctl.commit_calls == [] and ctl.values["preview_ms"] == 1200, "cancel must not save"
        assert snapshot_state(h)["status"] == "dirty"
        assert input_value(h, "previewMs") == "500" and input_value(h, "keepDays") == "14"
        assert js(h, "document.getElementById('saveChanges').disabled") is False
        assert js(h, "document.getElementById('cleanupState').textContent") == "已开启"

        # Save again -> confirm -> commit through the real bridge
        click(h, "saveChanges")
        wait_until(lambda: js(h, "document.getElementById('cleanupDialog').open") is True, 6, what="cleanup dialog reopened")
        pump(0.15)
        click(h, "dialogConfirm")
        wait_until(lambda: snapshot_state(h)["status"] == "saved", 10, what="save success state")
        pump(0.15)
        assert js(h, "document.getElementById('cleanupDialog').open") is False
        assert len(ctl.commit_calls) == 1 and ctl.cleanup_calls == 1, (ctl.commit_calls, ctl.cleanup_calls)
        assert ctl.values["language"] == "en" and ctl.values["auto_minimize"] is False and ctl.values["preview_ms"] == 500, ctl.values
        assert ctl.values["launcher_exe"] == r"D:\Games\SilverPalaceLauncherGlobal.exe" and ctl.values["extra_args"] == '--profile "work"', ctl.values
        assert ctl.values["keep_days"] == 14 and ctl.values["mask_uid"] is False and ctl.values["auto_cleanup"] is True, ctl.values
        # synthetic config was really persisted by the fake controller
        with open(ctl.config_path, encoding="utf-8") as fh:
            persisted = json.load(fh)
        assert persisted == ctl.values
        with open(os.path.join(tmp.name, "config.json"), encoding="utf-8") as fh:
            assert json.load(fh) == ctl.values
        saved_dom = js_json(h, "({title:document.getElementById('saveStateTitle').textContent,detail:document.getElementById('saveStateDetail').textContent,detailHidden:document.getElementById('saveStateDetail').hidden,saveDisabled:document.getElementById('saveChanges').disabled,resetDisabled:document.getElementById('resetChanges').disabled,fieldsDisabled:document.getElementById('fields').disabled,label:document.getElementById('saveLabel').textContent,state:document.getElementById('savebar').dataset.state,dirty:document.documentElement.dataset.dirty,runtime:document.getElementById('runtimeInline').textContent,summaryLang:document.getElementById('summaryLanguage').textContent,summaryRetention:document.getElementById('summaryRetention').textContent,summaryMask:document.getElementById('summaryMask').textContent})")
        assert saved_dom["title"] == "设置已保存" and saved_dom["state"] == "saved" and saved_dom["dirty"] == "0", saved_dom
        assert saved_dom["saveDisabled"] is True and saved_dom["resetDisabled"] is True and saved_dom["fieldsDisabled"] is False, saved_dom
        assert saved_dom["label"] == "保存更改", saved_dom
        assert "界面语言将在重启 CSP 后生效。" in saved_dom["detail"], saved_dom["detail"]
        assert "预览刷新间隔已立即应用。" in saved_dom["detail"] and "已按新策略清理 3 张旧截图。" in saved_dom["detail"], saved_dom["detail"]
        assert "UID 遮挡设置将用于之后保存的截图。" in saved_dom["detail"] and "启动器设置将在下次启动游戏时使用。" in saved_dom["detail"], saved_dom["detail"]
        assert saved_dom["runtime"] == "当前界面：简体中文" and saved_dom["summaryLang"] == "简体中文", "language preference saved, runtime still old until restart"
        assert saved_dom["summaryRetention"] == "14 天" and saved_dom["summaryMask"] == "已关闭", saved_dom
        assert js(h, "document.getElementById('savebar').getAttribute('aria-busy')") is None or js(h, "document.getElementById('settingsForm').getAttribute('aria-busy')") == "false"
        assert_layout(h, "1440x900 with multi-line save notices")
        shot_saved = screenshot(h, "settings-1440x900-saved.png")
        assert shot_saved["pixel_width"] == 1440 and shot_saved["pixel_height"] == 900

        # --- simulated restart: new page boot in English from the saved values --
        os.environ["SP_UI_LANG"] = "en"
        i18n.set_language("en")
        ctl.runtime_language = "en"
        js(h, "document.documentElement.dataset.ready='stale'; true")
        h.view.reload()
        pump(0.5)
        wait_ready(h)
        assert h.view.url().toString() == "csp://app/settings.html"
        assert console_errors(h) == [], h.page.console_messages
        assert h.interceptor.blocked == [], h.interceptor.blocked
        en = js_json(h, """({
          lang: document.documentElement.lang, datasetLang: document.documentElement.dataset.language,
          title: document.title, h1: document.getElementById('pageTitle').textContent,
          save: document.getElementById('saveLabel').textContent, reset: document.getElementById('resetChanges').textContent.trim(),
          launch: document.getElementById('launchNow').textContent.trim(),
          footer: document.getElementById('saveStateTitle').textContent, footerDetailHidden: document.getElementById('saveStateDetail').hidden,
          pill: document.getElementById('pillText').textContent, pillClass: document.getElementById('bridgePill').className,
          preview: document.getElementById('previewMs').value, language: document.getElementById('language').value,
          minimizeState: document.getElementById('minimizeState').textContent, cleanupState: document.getElementById('cleanupState').textContent,
          maskState: document.getElementById('maskState').textContent, summaryLanguage: document.getElementById('summaryLanguage').textContent,
          summaryRetention: document.getElementById('summaryRetention').textContent, summaryMask: document.getElementById('summaryMask').textContent,
          runtimeInline: document.getElementById('runtimeInline').textContent,
          launcher: document.getElementById('launcherPath').value, args: document.getElementById('launchArgs').value,
          minimize: document.getElementById('autoMinimize').checked, cleanup: document.getElementById('autoCleanup').checked,
          mask: document.getElementById('maskUid').checked, days: document.getElementById('keepDays').value,
          placeholder: document.getElementById('launcherPath').getAttribute('placeholder'),
          keepAria: document.getElementById('keepDays').getAttribute('aria-label'),
          navLabel: document.querySelector('.rail-nav').getAttribute('aria-label'),
          sectionTitle: document.getElementById('title-launch').textContent,
          removed: {summaryNote: document.querySelector('.summary-note') === null, defaults: document.querySelectorAll('.setting-default').length, quietNote: document.querySelector('.quiet-note') === null, storageHero: document.querySelector('.storage-hero') === null, descCount: document.querySelectorAll('.setting-desc').length},
          visible: document.body.innerText
        })""")
        assert en["lang"] == "en" and en["datasetLang"] == "en" and en["title"] == "Settings · Silver Palace", en
        assert en["h1"] == "Settings" and en["save"] == "Save changes" and en["reset"] == "Discard changes" and en["launch"] == "Launch game now", en
        assert en["footer"] == "All changes saved" and en["footerDetailHidden"] is True, en
        assert en["pill"] == "Connected" and "connected" in en["pillClass"], en
        assert en["preview"] == "500" and en["language"] == "en" and en["days"] == "14", en
        assert en["minimize"] is False and en["mask"] is False and en["cleanup"] is True, en
        assert en["minimizeState"] == "Off" and en["maskState"] == "Off" and en["cleanupState"] == "On", en
        assert en["summaryLanguage"] == "English" and en["summaryRetention"] == "14 days" and en["summaryMask"] == "Off", en
        assert en["runtimeInline"] == "Current interface: English", en
        assert en["launcher"] == r"D:\Games\SilverPalaceLauncherGlobal.exe" and en["args"] == '--profile "work"', en
        assert en["placeholder"] == "Leave empty to auto-detect, or choose SilverPalaceLauncherGlobal.exe", en["placeholder"]
        assert en["keepAria"] == "Screenshot retention in days (1–90)", en["keepAria"]
        assert en["navLabel"] == "Settings section navigation" and en["sectionTitle"] == "Game launch", en
        assert en["removed"] == {"summaryNote": True, "defaults": 0, "quietNote": True, "storageHero": True, "descCount": 4}, en["removed"]
        visible = en["visible"].replace("简体中文 (Chinese)", "")
        assert not re.search(r"[\u4e00-\u9fff]", visible), [line for line in visible.splitlines() if re.search(r"[\u4e00-\u9fff]", line)][:12]
        assert js(h, "document.getElementById('fields').disabled") is False
        en_layout = assert_layout(h, "English 1440x900")
        assert en_layout["offenders"] == [] and en_layout["fieldsOverflow"] == 0, en_layout
        shot_en = screenshot(h, "settings-en-1440x900.png")
        assert shot_en["pixel_width"] == 1440 and shot_en["pixel_height"] == 900
        print("PASS English restart snapshot: labels, placeholders, aria labels, summary and saved values switched from bridge labels", flush=True)

        # --- English runtime: browse cancel, launcher errors, XSS, persist error --
        ctl.choose_results = [None]
        click(h, "browseLauncher")
        wait_until(lambda: len(ctl.choose_calls) == 2, 5, what="second browse call")
        pump(0.15)
        assert input_value(h, "launcherPath") == r"D:\Games\SilverPalaceLauncherGlobal.exe"
        assert snapshot_state(h)["status"] == "clean"

        set_text(h, "launcherPath", "relative\\launcher.exe")
        click(h, "saveChanges")
        pump(0.12)
        assert js(h, "document.getElementById('launcherError').textContent") == "Enter an absolute path, for example D:\\Games\\SilverPalaceLauncherGlobal.exe."
        assert js(h, "document.getElementById('launcherPath').getAttribute('aria-invalid')") == "true"
        assert len(ctl.commit_calls) == 1, "invalid path must not reach commit"

        set_text(h, "launcherPath", r"D:\Games\Missing.exe")
        click(h, "saveChanges")
        wait_until(lambda: js(h, "document.getElementById('launcherError').textContent") == "The launcher file was not found. Check the path.", 8, what="backend launcher_not_found")
        assert snapshot_state(h)["status"] == "error"
        assert len(ctl.commit_calls) == 1
        assert js(h, "document.activeElement && document.activeElement.id") == "launcherPath"

        # a valid-but-not-on-disk path is accepted by the fake controller; XSS payload is text only
        payload = r'--flag "<img src=x onerror=window.__xss=1> & 中文"'
        set_text(h, "launcherPath", r"D:\Games\SilverPalaceLauncherGlobal.exe")
        set_text(h, "launchArgs", payload)
        click(h, "saveChanges")
        wait_until(lambda: snapshot_state(h)["status"] == "saved", 8, what="save XSS-shaped arguments as text")
        pump(0.15)
        assert ctl.values["extra_args"] == payload, ctl.values["extra_args"]
        assert input_value(h, "launchArgs") == payload
        xss = js_json(h, "({xss:typeof window.__xss,imgs:document.querySelectorAll('img').length,scripts:document.body.querySelectorAll('script').length,argEls:document.querySelectorAll('#launchArgs img, #settingsCard img').length,value:document.getElementById('launchArgs').value})")
        # Baseline now includes the shared backdrop runtime script plus its one preview <img>; the payload must not add any element.
        assert xss["xss"] == "undefined" and xss["imgs"] == 1 and xss["scripts"] == 4 and xss["argEls"] == 0 and xss["value"] == payload, xss
        assert js(h, "document.getElementById('launcherError').hidden") is True
        assert len(ctl.commit_calls) == 2 and ctl.cleanup_calls == 1, "launcher/args save must not trigger cleanup"

        # backend persistence failure is surfaced; edited value remains for retry; no false success
        ctl.commit_error = "persist_failed"
        set_text(h, "previewMs", "700")
        click(h, "saveChanges")
        wait_until(lambda: snapshot_state(h)["status"] == "error", 8, what="persist_failed error status")
        pump(0.1)
        fail_dom = js_json(h, "({title:document.getElementById('saveStateTitle').textContent,detail:document.getElementById('saveStateDetail').textContent,detailHidden:document.getElementById('saveStateDetail').hidden,value:document.getElementById('previewMs').value,dirty:document.documentElement.dataset.dirty,saveDisabled:document.getElementById('saveChanges').disabled,fieldsDisabled:document.getElementById('fields').disabled,summaryRetention:document.getElementById('summaryRetention').textContent})")
        assert fail_dom["title"] == "Save failed" and fail_dom["detail"] == "Could not write configuration; nothing was saved.", fail_dom
        assert fail_dom["detailHidden"] is False and fail_dom["value"] == "700" and fail_dom["dirty"] == "1", fail_dom
        assert fail_dom["saveDisabled"] is False and fail_dom["fieldsDisabled"] is False, fail_dom
        assert fail_dom["summaryRetention"] == "14 days", "saved summary must not pretend the failed edit was applied"
        assert ctl.values["preview_ms"] == 500
        with open(ctl.config_path, encoding="utf-8") as fh:
            assert json.load(fh)["preview_ms"] == 500
        assert len(ctl.commit_calls) == 3
        # retry succeeds and the status/dirty state clears honestly
        ctl.commit_error = None
        set_text(h, "previewMs", "650")
        click(h, "saveChanges")
        wait_until(lambda: snapshot_state(h)["status"] == "saved", 8, what="retry save succeeds")
        pump(0.1)
        assert ctl.values["preview_ms"] == 650
        retry_dom = js_json(h, "({title:document.getElementById('saveStateTitle').textContent,detail:document.getElementById('saveStateDetail').textContent,dirty:document.documentElement.dataset.dirty,saveDisabled:document.getElementById('saveChanges').disabled})")
        assert retry_dom["title"] == "Settings saved" and retry_dom["dirty"] == "0" and retry_dom["saveDisabled"] is True, retry_dom
        assert "Preview refresh interval applied immediately." in retry_dom["detail"], retry_dom["detail"]

        # auto-cleanup off: no confirmation, no removal, clear scope notice
        click(h, "autoCleanup")
        pump(0.08)
        assert js(h, "document.getElementById('cleanupState').textContent") == "Off"
        assert js(h, "document.getElementById('keepField').classList.contains('is-dormant')") is True
        click(h, "saveChanges")
        wait_until(lambda: snapshot_state(h)["status"] == "saved", 8, what="disable auto cleanup without confirmation")
        pump(0.15)
        assert js(h, "document.getElementById('cleanupDialog').open") is False
        assert ctl.values["auto_cleanup"] is False and ctl.cleanup_calls == 1, (ctl.values, ctl.cleanup_calls)
        assert "Auto-clean is off; existing old screenshots were not removed." in js(h, "document.getElementById('saveStateDetail').textContent")

        # re-enabling auto-cleanup with new days requires confirmation again; details reflect new days
        click(h, "autoCleanup")
        pump(0.08)
        assert js(h, "document.getElementById('autoCleanup').checked") is True
        assert js(h, "document.getElementById('cleanupState').textContent") == "On"
        set_text(h, "keepDays", "10")
        click(h, "saveChanges")
        wait_until(lambda: js(h, "document.getElementById('cleanupDialog').open") is True, 8, what="re-enable cleanup dialog")
        assert "10" in js(h, "document.getElementById('cleanupDialogDetail').textContent")
        assert ctl.cleanup_calls == 1
        click(h, "dialogCancel")
        wait_until(lambda: js(h, "document.getElementById('cleanupDialog').open") is False, 4, what="cancel second dialog")
        # Discard reverts the draft and leaves the saved config intact
        click(h, "resetChanges")
        assert input_value(h, "keepDays") == "14" and js(h, "document.getElementById('autoCleanup').checked") is False
        assert snapshot_state(h)["status"] == "clean"
        assert ctl.values["auto_cleanup"] is False and ctl.values["keep_days"] == 14

        # --- folder actions: fixed whitelist only ------------------------------
        opened_before = len(ctl.opened)
        for kind in ("root", "shots", "logs", "templates"):
            js(h, "document.querySelector('[data-open-dir=\"%s\"]').click(); true" % kind)
            wait_until(lambda: len(ctl.opened) == opened_before + (1 if kind == "root" else 2 if kind == "shots" else 3 if kind == "logs" else 4), 5, what="open dir " + kind)
            pump(0.08)
        assert ctl.opened == ["root", "shots", "logs", "templates"], ctl.opened
        assert js(h, "document.getElementById('toast').hidden") is True
        ctl.opening_error = True
        js(h, "document.querySelector('[data-open-dir=\"shots\"]').click(); true")
        wait_until(lambda: js(h, "document.getElementById('toast').hidden") is False, 5, what="open dir error toast")
        assert js(h, "document.getElementById('toast').textContent") == "The folder to open could not be found."
        assert js(h, "document.getElementById('toast').getAttribute('role')") == "alert"
        ctl.opening_error = False

        # --- launch action: dirty guard, busy error, accepted request ----------
        set_text(h, "previewMs", "640")
        click(h, "launchNow")
        pump(0.1)
        assert js(h, "document.getElementById('toast').textContent") == "Save your changes before launching the game."
        assert ctl.launch_calls == 0
        click(h, "resetChanges")
        ctl.launch_error = "busy"
        click(h, "launchNow")
        wait_until(lambda: js(h, "document.getElementById('toast').textContent") == "A task is currently running. Try launching the game again when it finishes.", 5, what="busy launch toast")
        assert ctl.launch_calls == 1
        ctl.launch_error = None
        click(h, "launchNow")
        wait_until(lambda: js(h, "document.getElementById('toast').textContent") == "Launch requested; see Logs for progress.", 5, what="launch requested toast")
        assert ctl.launch_calls == 2 and js(h, "document.getElementById('toast').getAttribute('role')") == "status"
        assert js(h, "document.getElementById('launchNow').disabled") is False
        pump(0.1)

        # --- Ctrl+S shortcut saves a pending valid edit ------------------------
        set_text(h, "launchArgs", "--safe-mode")
        assert snapshot_state(h)["status"] == "dirty"
        js(h, "document.dispatchEvent(new KeyboardEvent('keydown',{key:'s',ctrlKey:true,bubbles:true,cancelable:true})); true")
        wait_until(lambda: snapshot_state(h)["status"] == "saved", 8, what="Ctrl+S save")
        pump(0.1)
        assert ctl.values["extra_args"] == "--safe-mode"
        assert input_value(h, "launchArgs") == "--safe-mode"

        # --- navigation spy + focus visible smoke ------------------------------
        js(h, "document.getElementById('section-storage').scrollIntoView({behavior:'auto',block:'start'}); true")
        js(h, "(function(){var f=document.getElementById('fields'); f.scrollTop=f.scrollHeight; return true;})()")
        # At the pane's bottom the appended appearance section is the active rail item.
        wait_until(lambda: js(h, "document.querySelector('.rail-link.is-active') && document.querySelector('.rail-link.is-active').getAttribute('data-target')") == "section-appearance", 5, what="scroll spy appearance active at bottom")
        assert js(h, "document.querySelector('.rail-link.is-active').getAttribute('aria-current')") == "location"
        js(h, "document.querySelector('[data-target=\"section-general\"]').focus(); true")
        assert js(h, "document.activeElement && document.activeElement.getAttribute('data-target')") == "section-general"
        reduced = js(h, "Array.from(document.styleSheets).some(function(sheet){try{return Array.from(sheet.cssRules).some(function(r){return r.conditionText && r.conditionText.indexOf('prefers-reduced-motion')>=0;});}catch(e){return false;}})")
        assert reduced is True, "reduced-motion media rule missing"
        js(h, "(function(){var f=document.getElementById('fields'); f.scrollTop=0; return true;})()")
        pump(0.25)

        # --- final hygiene ------------------------------------------------------
        assert console_errors(h) == [], h.page.console_messages
        assert h.interceptor.blocked == [], h.interceptor.blocked
        assert all(entry.get("allowed") for entry in h.handler.served), h.handler.served
        served_final = {entry["path"] for entry in h.handler.served if entry.get("allowed")}
        assert served_final == set(WEB_FILES), served_final
        assert h.page.blocked_navigations == [], h.page.blocked_navigations
        urls = [r["url"] for r in h.interceptor.requests]
        assert all(u.startswith("csp://app/") for u in urls), urls
        write_evidence("ui-evidence.json")
        print("PASS real WebEngine settings flow: boot/validation/browse/confirm+cancel/commit/restart-en/XSS/persist-failure/retry/cleanup-scope/open-dir/launch/Ctrl+S/scroll-spy", flush=True)
        return tmp
    finally:
        try:
            h.close()
            h.deleteLater()
        except Exception:
            pass
        pump(0.3)
        if old_env is None:
            os.environ.pop("SP_UI_LANG", None)
        else:
            os.environ["SP_UI_LANG"] = old_env
        i18n.LANG = old_lang


def main():
    if DPR_CHILD:
        return run_dpr_child()
    # Keep temp dir alive until process exit; ignore its name deliberately.
    _tmp_holder = run_main_flow()
    # Run the 150% DPR smoke in a fresh process so Qt picks up the scale factor.
    env = os.environ.copy()
    env["QT_SCALE_FACTOR"] = "1.5"
    env["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"
    env["SP_UI_LANG"] = "zh"
    env["CSP_SETTINGS_OUT"] = OUT
    env.setdefault("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen"))
    cmd = [sys.executable, "-u", os.path.abspath(__file__), "--dpr150"]
    proc = subprocess.run(cmd, env=env, cwd=ROOT, capture_output=True, timeout=180)
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    print(out, end="")
    if proc.returncode != 0:
        print(err[-6000:], file=sys.stderr)
        raise SystemExit("DPR 150% child failed with exit code %s" % proc.returncode)
    assert "PASS 1280x720 @ 150%" in out, out[-2000:]
    print("ALL WEB SETTINGS UI TESTS PASSED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
