"""Isolated end-to-end acceptance for the unified local HTML front end.

Default (no args): static security/packaging audit + real ``MainWindow``
integration in one subprocess per mode, using the real Qt WebEngine and the
real page bridges/controllers/adapters.  Everything runs on a temporary config
directory, synthetic gacha history and synthetic route presets; background task
execution is replaced at ``MainWindow.run_bg`` so no game, OCR, filesystem
cleanup, Explorer, elevated process or real user data is ever touched.

Modes exercised:
  * default            - no SP_WEB_UI/CSP_WEB_UI: pure native Qt Widgets, no
                         QtWebEngine import at all; flag parsing edge cases.
  * no-engine          - production interpreter without WebEngine (if present):
                         default native start + SP_WEB_UI=all graceful fallback.
  * page:<key>         - one page per process through SP_WEB_UI=<key>: lazy load,
                         real DOM click -> bridge -> MainWindow, state back,
                         native switch, re-entry reuse, load-failure fallback.
  * alt-env            - CSP_WEB_UI=overview (alias variable) real load.
  * all                - SP_WEB_UI=all: visit/interact with all six pages.
  * en                 - SP_WEB_UI=all + language en: all pages load in English.

Usage:
  F:\\bsp\\_research\\webengine-spike\\venv\\Scripts\\python.exe -X utf8 tools\\test_web_integration_offline.py
  ... --out F:\\bsp\\_research\\integration-final
"""
from __future__ import annotations

import argparse
import ast
import copy
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.environ.get("CSP_INTEGRATION_OUT") or r"F:\bsp\_research\integration-final"
BASE_PYTHON = os.environ.get("CSP_BASE_PYTHON") or r"D:\Python312\python.exe"
PAGE_KEYS = ("overview", "daily", "gacha", "independent", "logs", "settings")
PAGE_INDEX = {"overview": 0, "daily": 1, "gacha": 2, "independent": 3, "logs": 4, "settings": 5}

_APP = None
_WINDOWS = []


# =========================================================================== small helpers
class Checks:
    def __init__(self):
        self.items = []

    def ok(self, cond, msg):
        if not cond:
            raise AssertionError("CHECK FAILED: " + str(msg))
        self.items.append(str(msg))


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def pump(seconds=0.05):
    app = _APP
    end = time.time() + seconds
    while time.time() < end:
        if app is not None:
            app.processEvents()
        time.sleep(0.004)


def wait_until(fn, timeout=20.0, interval=0.02, what="condition"):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = fn()
            if last:
                return last
        except Exception as exc:  # noqa: BLE001
            last = exc
        pump(interval)
    raise AssertionError("timeout waiting for %s; last=%r" % (what, last))


def js(host, expr, timeout=10.0):
    box = {"done": False, "value": None}

    def cb(value):
        box["value"] = value
        box["done"] = True

    host.page.runJavaScript(expr, cb)
    end = time.time() + timeout
    while time.time() < end:
        if box["done"]:
            return box["value"]
        pump(0.008)
    raise AssertionError("runJavaScript timeout: " + expr[:140])


def js_json(host, expr, timeout=10.0):
    raw = js(host, "JSON.stringify(" + expr + ")", timeout)
    return json.loads(raw) if raw is not None else None


# =========================================================================== static / packaging audit
def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _strip_js_comments(src):
    src = re.sub(r"/\*[\s\S]*?\*/", "", src)
    # Line comments only when not obviously part of a URL in a string; enough
    # for a static audit because page tests already execute the real scripts.
    src = re.sub(r"(?m)(^|[^:])//[^\n]*$", r"\1", src)
    return src


def static_audit(out):
    """Pure static checks (no user data, no Qt object needed)."""
    checks = []
    failures = []

    def check(cond, msg):
        if cond:
            checks.append(msg)
        else:
            failures.append(msg)

    # Read the production whitelists from source through AST/import.  Importing
    # the host modules does not create any Qt object.
    sys.path.insert(0, ROOT)
    from gui import web_host as wh
    from gui import web_gacha_host as gh
    from gui import web_independent_host as ih
    whitelists = {
        "overview": dict(wh.PAGE_FILES["overview"]),
        "daily": dict(wh.PAGE_FILES["daily"]),
        "logs": dict(wh.PAGE_FILES["logs"]),
        "settings": dict(wh.PAGE_FILES["settings"]),
        "gacha": dict(gh.GACHA_WEB_FILES),
        "independent": dict(ih.WEB_FILES),
    }
    expected_union = set()
    for key, files in whitelists.items():
        expected_union |= set(files)
    web_dir = os.path.join(ROOT, "web")
    actual = set(os.listdir(web_dir))
    missing_assets = sorted(expected_union - actual)
    extra_assets = sorted(actual - expected_union)
    check(not missing_assets, "every whitelisted page asset exists in web/ (%d files)%s" %
          (len(expected_union), ("; missing=%r" % missing_assets) if missing_assets else ""))
    # Files from other parallel tasks that are not yet referenced by any page
    # are reported separately (and must not be packaged).  Anything actually
    # referenced by a page but missing from its whitelist is a hard failure.
    referenced_names = set()
    for key in PAGE_KEYS:
        html = _read(os.path.join(web_dir, key + ".html"))
        referenced_names |= set(re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', html))
    referenced_extra = sorted(n for n in extra_assets if n in referenced_names)
    check(not referenced_extra, "no page references an asset outside its whitelist%s" %
          (("; referenced=%r" % referenced_extra) if referenced_extra else ""))
    pending_assets = [n for n in extra_assets if n not in referenced_names]

    # Each HTML loads only its own local CSS/JS (no page depends on another page).
    for key, files in whitelists.items():
        html_name = key + ".html"
        html = _read(os.path.join(web_dir, html_name))
        scripts = re.findall(r'<script\b[^>]*\bsrc="([^"]+)"', html)
        styles = re.findall(r'<link\b[^>]*\brel="stylesheet"[^>]*\bhref="([^"]+)"', html)
        needed = {html_name} | set(scripts) | set(styles)
        check(needed == set(files), "%s whitelist == files actually linked by its HTML (only needed files)" % key)
        if needed != set(files):
            check(False, "%s needed=%r whitelist=%r" % (key, sorted(needed), sorted(files)))
        for ref in scripts + styles:
            check(not re.match(r"^(?:[a-z]+:)?//", ref) and "/" not in ref and "\\" not in ref and ".." not in ref,
                  "%s asset ref is a bare local file: %s" % (key, ref))

    csp_expected = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                    "font-src 'self'; connect-src 'none'; object-src 'none'; frame-src 'none'; "
                    "base-uri 'none'; form-action 'none'")
    for key in PAGE_KEYS:
        html = _read(os.path.join(web_dir, key + ".html"))
        m = re.search(r'<meta\b[^>]*http-equiv="Content-Security-Policy"[^>]*content="([^"]+)"', html)
        check(m is not None and m.group(1) == csp_expected, "%s: exact strict CSP meta (no inline/eval/network)" % key)
        check(not re.search(r"<style\b", html, re.I), "%s.html: no inline <style>" % key)
        check(not re.search(r"\sstyle\s*=", html, re.I), "%s.html: no inline style attribute" % key)
        check(not re.search(r"\son[a-z]+\s*=", html, re.I), "%s.html: no inline event-handler attribute" % key)
        for attrs, body in re.findall(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.I | re.S):
            check(bool(re.search(r'\bsrc="[^"]+"', attrs)) and not body.strip(),
                  "%s.html: every script is external local file with empty body" % key)

    # App-owned HTML/CSS/JS content checks (qwebchannel.js is Qt's vendored file
    # but even it is scanned for network/eval below).
    ns_allow = ("http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml",
                "http://www.w3.org/1999/xlink", "http://www.w3.org/XML/1998/namespace")
    for name in sorted(expected_union):
        text = _read(os.path.join(web_dir, name))
        if name.endswith(".html"):
            scan = re.sub(r"<script\b([^>]*)>[\s\S]*?</script>", "", text, flags=re.I)
            scan = re.sub(r"<style\b[\s\S]*?</style>", "", scan, flags=re.I)
        elif name.endswith(".js"):
            scan = _strip_js_comments(text)
        else:
            scan = re.sub(r"/\*[\s\S]*?\*/", "", text)
        remote = scan
        for ns in ns_allow:
            remote = remote.replace(ns, "")
        check(not re.search(r"https?://|wss?://|//cdn|@import\s", remote, re.I),
              "%s: no external URL/CDN/remote stylesheet import" % name)
        check(not re.search(r"@font-face", scan, re.I), "%s: no @font-face/remote font" % name)
        if name.endswith(".css"):
            urls = re.findall(r"url\(\s*['\"]?([^'\")]+)", scan)
            check(all(u.strip().lower().startswith("data:") for u in urls),
                  "%s: CSS url() targets are data: only (%d)" % (name, len(urls)))
        if name.endswith(".js"):
            check(not re.search(r"\binnerHTML\b|document\.write|\beval\s*\(|new\s+Function\s*\(", scan),
                  "%s: no innerHTML/document.write/eval/new Function in live code" % name)
            check(not re.search(r"\blocalStorage\b|\bsessionStorage\b|\bindexedDB\b|\bWebSocket\b", scan),
                  "%s: no browser persistence/network socket API" % name)
        if name.endswith(".html"):
            check(not re.search(r"<iframe\b|<object\b|<embed\b", text, re.I), "%s: no embedded frames/objects" % name)

    # Production Python: no DevTools switch, no test/research import, no HTTP server.
    gui_dir = os.path.join(ROOT, "gui")
    prod_web_modules = ["web_host.py", "web_pages.py", "web_bridge.py", "web_overview_bridge.py",
                        "web_gacha_bridge.py", "web_gacha_host.py", "web_daily_bridge.py", "web_daily_plan.py",
                        "web_settings_bridge.py", "web_independent_bridge.py", "web_independent_adapter.py",
                        "web_independent_host.py", "web_theme.py", "web_backdrop.py"]
    for mod in prod_web_modules + ["qt_app.py"]:
        text = _read(os.path.join(gui_dir, mod))
        check("_research" not in text and "test_web_" not in text, "%s: no research/test dependency" % mod)
        if "QTWEBENGINE_REMOTE_DEBUGGING" in text:
            hits = [ln.strip() for ln in text.splitlines() if "QTWEBENGINE_REMOTE_DEBUGGING" in ln and not ln.strip().startswith("#")]
            check(hits and all(("os.environ.pop(" in ln) for ln in hits),
                  "%s: remote debugging only removed, never enabled (%r)" % (mod, hits))
        check(not re.search(r"import\s+(?:http\.server|flask|fastapi|uvicorn|websockets)\b", text),
              "%s: no embedded HTTP/WebSocket server" % mod)
    host_src = _read(os.path.join(gui_dir, "web_host.py"))
    check("self.channel.registerObject(self.object_name, bridge)" in host_src and
          "self.profile = QWebEngineProfile(self)" in host_src,
          "generic host registers exactly one page-scoped bridge on an off-record profile")
    for mod in ("web_overview_bridge.py", "web_daily_bridge.py", "web_gacha_bridge.py",
                "web_settings_bridge.py", "web_independent_bridge.py"):
        text = _read(os.path.join(gui_dir, mod))
        check("registerObject" not in text, "%s: bridge never registers objects/other windows" % mod)
    ind_src = _read(os.path.join(gui_dir, "web_independent_host.py"))
    check('registerObject(OBJECT_NAME, bridge)' in ind_src and "QWebEngineProfile(self)" in ind_src,
          "independent host: one cspIndependent object, off-record profile")
    gacha_src = _read(os.path.join(gui_dir, "web_gacha_host.py"))
    check('registerObject(OBJECT_NAME, bridge)' in gacha_src and "QWebEngineProfile(self)" in gacha_src,
          "gacha host: one cspGacha object, off-record profile")
    # No runtime registration of other objects (e.g. MainWindow) anywhere in production.
    for mod in prod_web_modules:
        text = _read(os.path.join(gui_dir, mod))
        regs = re.findall(r"registerObject\(([^)]*)\)", text)
        check(len(regs) <= 1, "%s: at most one registerObject call (%r)" % (mod, regs))

    # PyInstaller spec: all web assets + bridges/hosts are collected; no personal data/research.
    spec = _read(os.path.join(ROOT, "ConvenientSilverPalace.spec"))
    datas_block = spec[spec.index("datas = ["):spec.index("binaries = []")]
    for name in sorted(expected_union):
        check(('os.path.join(DATAS_ROOT, "web", "%s"), "web"' % name) in datas_block,
              "spec datas explicitly collects whitelisted web asset %s" % name)
    for name in pending_assets:
        check(('"%s"' % name) not in datas_block,
              "spec datas does not package unreferenced external asset %s" % name)
    check('(os.path.join(DATAS_ROOT, "web"), "web")' not in datas_block,
          "spec does not sweep the whole web/ directory (no stray/unreferenced files)")
    for bad in ("_research", "tools/", "tools\\", "config.json", "gacha_history", "shots", ".png", ".log"):
        check(bad not in datas_block, "spec datas excludes %r" % bad)
    for mod in ("gui.web_host", "gui.web_pages", "gui.web_bridge", "gui.web_overview_bridge",
                "gui.web_gacha_bridge", "gui.web_gacha_host", "gui.web_daily_bridge", "gui.web_daily_plan",
                "gui.web_settings_bridge", "gui.web_independent_bridge", "gui.web_independent_adapter",
                "gui.web_independent_host", "gui.web_backdrop", "sc.ui_backdrop", "gui.web_theme",
                "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineCore", "PySide6.QtWebChannel"):
        check(('"%s"' % mod) in spec, "spec hiddenimports includes %s" % mod)
    check("devtools_resources.pak" in spec and "QTWEBENGINE_REMOTE_DEBUGGING" not in spec,
          "spec strips DevTools bundle and does not enable remote debugging")

    # Git: every curated web test is explicitly un-ignored.
    gi = _read(os.path.join(ROOT, ".gitignore"))
    for name in sorted(os.listdir(os.path.join(ROOT, "tools"))):
        if name.startswith("test_web_") and name.endswith(".py"):
            check(("!/tools/" + name) in gi, ".gitignore keeps tools/%s" % name)
    # The maintained Daylight theme generator + its design tokens are part of
    # the deliverable referenced by docs/THEMES.md; they must not stay ignored.
    for name in ("theme_build.py", "theme_tokens.json"):
        check(("!/tools/" + name) in gi and os.path.isfile(os.path.join(ROOT, "tools", name)),
              ".gitignore keeps tools/%s" % name)

    return {"ok": not failures, "checks": len(checks), "passed": len(checks), "failures": failures,
            "whitelists": {k: sorted(v) for k, v in whitelists.items()},
            "pending_unintegrated_assets": pending_assets}


# =========================================================================== child: real Qt environment
class FakeRunner:
    """Test double only at the background-execution boundary (win.run_bg).

    Emits the same public Bridge signals a real run would: busy(True), banner
    log, then busy(False) from a short worker.  ``execute`` optionally runs the
    supplied worker function (used for the independent page's fake-game shot,
    which performs no real I/O against any game/window).
    """

    def __init__(self, win):
        self.win = win
        self.calls = []
        self.execute = False
        self.delay = 0.4

    def __call__(self, name, fn):
        w = self.win
        if w.busy:
            w.log("上一个任务还在跑", "warn")
            return
        try:
            from sc import stop as _stop
            _stop.clear()
        except Exception:
            pass
        w.bridge.busy.emit(True)
        w.log("=== %s ===" % name, "ok")
        self.calls.append({"name": name, "at": time.time()})

        def worker():
            time.sleep(self.delay)
            ok = True
            try:
                if self.execute:
                    fn()
            except Exception as exc:  # noqa: BLE001
                ok = False
                try:
                    w.log("%s 出错：%s" % (name, exc), "err")
                except Exception:
                    pass
            try:
                w._last_run = time.strftime("%H:%M:%S")
                try:
                    from sc import stop as _stop2
                    _stop2.clear()
                except Exception:
                    pass
                w.bridge.busy.emit(False)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()


class FakeDialogs:
    def __init__(self, save_path="", open_path=""):
        self.save_path = save_path
        self.open_path = open_path

    def save(self, title, filename, filter_text):
        return self.save_path

    def open(self, title, filter_text):
        return self.open_path


class FakeGame:
    """Only the handful of attributes used by describe()/shot worker."""

    def __init__(self, out_dir):
        self.alive = True
        self._out_dir = out_dir

    def save(self, name):
        os.makedirs(self._out_dir, exist_ok=True)
        return os.path.join(self._out_dir, str(name) + ".png")


def _prepare_child(out, lang):
    """Set env/temp config/synthetic data; return context dict.  No real data."""
    os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "windows")
    os.environ["SP_GUI_TEST"] = "1"
    os.environ["SP_NO_HOTKEY"] = "1"
    os.environ["SP_UI_LANG"] = lang
    os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
    os.environ.pop("SP_WEB_UI", None)
    os.environ.pop("CSP_WEB_UI", None)
    sys.path.insert(0, ROOT)
    if sys.prefix != sys.base_prefix:
        _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
        if os.path.isdir(_base_site) and _base_site not in sys.path:
            sys.path.append(_base_site)
    tmp = tempfile.mkdtemp(prefix="csp_web_integ_")
    for sub in ("shots", "logs", "templates"):
        os.makedirs(os.path.join(tmp, sub), exist_ok=True)
    from sc import config, i18n
    config.ROOT = tmp
    config.PATH = os.path.join(tmp, "config.json")
    i18n.set_language(lang)
    cfg = config.load()
    cfg["ui"]["preview_ms"] = 60000
    cfg["shots"]["auto_cleanup"] = False
    config.save(cfg)

    # Synthetic gacha archive kept in the temporary directory.  tasks.gacha's
    # load/save functions take path explicitly, so patching the module attrs
    # keeps every native/web path on the synthetic store only.
    from tasks import gacha as gacha_mod
    now = datetime.datetime.now()

    def rec(name, typ, banner, color, hours_ago, n=0, seconds=0):
        when = now - datetime.timedelta(hours=hours_ago) + datetime.timedelta(seconds=seconds)
        return {"name": name, "type": typ, "banner": banner, "color": color, "n": n,
                "time": when.strftime("%Y-%m-%d %H:%M:%S")}

    hist = {"uid": "SYNTHETIC-NO-REAL-ACCOUNT", "updated": now.strftime("%Y-%m-%d %H:%M:%S"), "records": [
        rec("合成角色甲", "角色", "限时剧目", "gold", 1, 1),
        rec("合成动机乙", "动机", "限时剧目", "blue", 2, 1),
        rec("旧记录丙", "角色", "限时独白", "gold", 24 * 250, 1),
        rec("旧记录丁", "动机", "限时独白", "blue", 24 * 200, 2),
        rec("合成动机戊", "动机", "限时独白", "purple", 3, 1),
        rec("远古记录己", "角色", "固定剧目", "gold", 24 * 230, 1),
        rec("远古记录庚", "动机", "固定剧目", "blue", 24 * 220, 2),
        rec("合成动机辛", "动机", "固定剧目", "purple", 4, 1),
        rec("常驻动机壬", "动机", "固定独白", "blue", 24 * 40, 2),
    ]}
    gacha_path = os.path.join(tmp, "gacha_history.json")
    orig_load = gacha_mod.load_history
    orig_save = gacha_mod.save_history
    orig_save(copy.deepcopy(hist), gacha_path)

    def fake_load(path=None):
        return orig_load(gacha_path)

    def fake_save(history, path=None):
        return orig_save(history, gacha_path)

    gacha_mod.load_history = fake_load
    gacha_mod.save_history = fake_save

    # Synthetic route presets for both the native independent page and adapter.
    from sc import routelib
    synth_routes = [
        {"id": "synthetic_route_a", "name": "合成路线 A", "material": "合成材料甲",
         "region": "测试区域", "summary": "仅用于离线集成验收的合成路线", "recorded": True},
        {"id": "synthetic_route_b", "name": "合成路线 B", "material": "合成材料乙",
         "region": "测试区域", "summary": "未录制草稿（不可选）", "recorded": False},
    ]
    routelib.list_routes = lambda: [dict(r) for r in synth_routes]
    routelib.route_name = lambda r, language="zh": str(r.get("name") or r.get("id") or "")
    routelib.route_material = lambda r, language="zh": str(r.get("material") or "")
    routelib.route_region = lambda r, language="zh": str(r.get("region") or "")
    routelib.route_summary = lambda r, language="zh": str(r.get("summary") or "")
    from sc import macro
    macro.latest = lambda: None

    # Never let a settings cleanup or "open directory" touch real folders/Explorer.
    import sc.shots_cleanup as shots_cleanup
    cleanup_calls = []
    shots_cleanup.auto_cleanup = lambda **kw: (cleanup_calls.append(dict(kw)) or
                                               {"skip": True, "removed_count": 0, "removed": []})
    opened_paths = []
    os.startfile = lambda path, *a, **k: opened_paths.append(str(path))

    from gui.web_host import register_web_scheme
    register_web_scheme()
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    global _APP
    _APP = QApplication.instance() or QApplication([])
    import gui.qt_app as qt_app
    qt_app.is_admin = lambda: True
    return {"out": out, "lang": lang, "tmp": tmp, "config": config, "i18n": i18n, "qt_app": qt_app,
            "Qt": Qt, "gacha_path": gacha_path, "gacha_hist": hist, "cleanup_calls": cleanup_calls,
            "opened_paths": opened_paths, "routelib": routelib, "gacha_mod": gacha_mod}


def _new_window(ctx):
    config = ctx["config"]
    qt_app = ctx["qt_app"]
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    cfg = config.load()
    cfg["ui"]["auto_minimize"] = True
    cfg["ui"]["preview_ms"] = 60000
    cfg["shots"]["auto_cleanup"] = False
    config.save(cfg)
    w = qt_app.MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()
    if getattr(w, "tray", None):
        try:
            w.tray.hide()
        except Exception:
            pass
        w.tray = None
    runner = FakeRunner(w)
    w.run_bg = runner
    w.setAttribute(ctx["Qt"].WidgetAttribute.WA_ShowWithoutActivating, True)
    w.resize(1300, 880)
    w.show()
    pump(0.12)
    _WINDOWS.append(w)
    return w, runner


def _close_window(w):
    stopped = set()
    objs = list(getattr(w, "web_bridges", {}).values())
    objs += [getattr(w, a, None) for a in ("_web_bridge", "_overview_bridge", "_web_daily_bridge", "_independent_bridge")]
    for obj in objs:
        if obj is None or id(obj) in stopped:
            continue
        stopped.add(id(obj))
        stop = getattr(obj, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                pass
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()
    try:
        w.close()
        w.deleteLater()
    except Exception:
        pass
    pump(0.3)


def _console_errors(host):
    bad = []
    for c in list(host.page.console_messages):
        lv = c.get("level")
        if isinstance(lv, int):
            is_err = lv >= 2
        else:
            s = str(lv)
            is_err = ("Error" in s) or s in ("2", "3", "error")
        if is_err:
            bad.append(c)
    return bad


def _whitelist_for(key):
    if key == "gacha":
        from gui.web_gacha_host import GACHA_WEB_FILES
        return dict(GACHA_WEB_FILES)
    if key == "independent":
        from gui.web_independent_host import WEB_FILES
        return dict(WEB_FILES)
    from gui.web_host import PAGE_FILES
    return dict(PAGE_FILES[key])


def _object_for(key):
    if key == "gacha":
        from gui.web_gacha_host import OBJECT_NAME
        return OBJECT_NAME
    if key == "independent":
        from gui.web_independent_host import OBJECT_NAME
        return OBJECT_NAME
    from gui.web_host import PAGE_OBJECTS
    return PAGE_OBJECTS[key]


def _page_state(host):
    try:
        return js_json(host, "(function(){var h=document.documentElement;var d=h?h.dataset:{};"
                              "return {ready:d.ready||'',bridge:d.bridge||'',boot:d.boot||'',"
                              "lang:h?(h.lang||''):'',title:document.title||''};})()", timeout=4.0)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def _wait_ready(host, key, timeout=35.0):
    wait_until(lambda: _page_state(host).get("ready") in ("1", "error"), timeout=timeout,
               interval=0.03, what="%s page boot" % key)
    state = _page_state(host)
    if state.get("ready") != "1":
        diag = {"state": state, "console": list(host.page.console_messages[-10:]),
                "served": list(host.handler.served[-10:]), "blocked": list(host.interceptor.blocked[:5]),
                "url": host.url()}
        raise AssertionError("%s page failed to boot: %s" % (key, json.dumps(diag, ensure_ascii=False)))
    pump(0.15)
    return state


def _grab(host, key, suffix, out, artifacts, report_pages, w=None):
    """Capture the actual painted page (retry until the compositor has painted) and whole window."""
    os.makedirs(os.path.join(out, "screenshots"), exist_ok=True)

    def sample(img):
        iw, ih = img.width(), img.height()
        cs = set()
        for yy in range(0, ih, max(1, ih // 24)):
            for xx in range(0, iw, max(1, iw // 30)):
                cs.add(img.pixel(xx, yy))
        return len(cs)

    view_path = os.path.join(out, "screenshots", "integration_%s_%s.png" % (key, suffix))
    entry = None
    end_t = time.time() + 8.0
    while True:
        pump(0.2)
        pix = host.view.grab()
        if not pix.isNull():
            img = pix.toImage()
            colors = sample(img)
            if colors > 3 or time.time() >= end_t:
                if not pix.save(view_path, "PNG"):
                    raise AssertionError("could not save screenshot " + view_path)
                entry = {"page": key, "kind": "web_view", "suffix": suffix, "path": view_path,
                         "width": img.width(), "height": img.height(), "bytes": os.path.getsize(view_path),
                         "sampled_colors": colors, "nonuniform": colors > 3}
                break
    artifacts.append(entry)
    if w is not None:
        pump(0.15)
        wpix = w.grab()
        if not wpix.isNull():
            wimg = wpix.toImage()
            wpath = os.path.join(out, "screenshots", "integration_%s_%s_window.png" % (key, suffix))
            if wpix.save(wpath, "PNG"):
                artifacts.append({"page": key, "kind": "main_window", "suffix": suffix, "path": wpath,
                                  "width": wimg.width(), "height": wimg.height(), "bytes": os.path.getsize(wpath),
                                  "sampled_colors": sample(wimg), "nonuniform": sample(wimg) > 3})
    return view_path, entry["nonuniform"]


def _contract(ctx, w, key, checks, lang):
    host = w.web_hosts[key]
    expected_files = _whitelist_for(key)
    expected_obj = _object_for(key)
    served = list(host.handler.served)
    paths = {r["path"] for r in served if r.get("allowed")}
    checks.ok(all(r.get("allowed") for r in served), "%s: every scheme-handler request was allowed" % key)
    checks.ok(paths == set(expected_files), "%s: served exactly its own %d whitelisted assets: %s" %
              (key, len(expected_files), sorted(paths)))
    checks.ok(host.interceptor.blocked == [], "%s: interceptor blocked nothing; got %r" % (key, host.interceptor.blocked[:3]))
    checks.ok(all(r.get("allowed") and r.get("scheme") == "csp" and r.get("host") == "app"
                  for r in host.interceptor.requests),
              "%s: all network requests were local csp://app whitelist only (%d)" % (key, len(host.interceptor.requests)))
    checks.ok(host.page.blocked_navigations == [], "%s: no blocked navigations" % key)
    checks.ok(_console_errors(host) == [], "%s: zero JS console errors; got %r" % (key, _console_errors(host)[:3]))
    checks.ok(host.profile.isOffTheRecord(), "%s: QWebEngineProfile is off-the-record" % key)
    checks.ok(host.profile.persistentCookiesPolicy() == host.profile.persistentCookiesPolicy().NoPersistentCookies,
              "%s: persistent cookies disabled" % key)
    checks.ok(host.url() == "csp://app/%s.html?theme=dark" % key,
              "%s: URL carries the dark boot hint: csp://app/%s.html?theme=dark (got %r)" % (key, key, host.url()))
    reg = host.channel.registeredObjects()
    names = sorted(str(k) for k in reg.keys())
    # Two tightly scoped objects since the theme feature landed: the page's own
    # business bridge + the shared cspTheme bridge (get_theme/set_theme only).
    checks.ok(names == sorted([expected_obj, "cspTheme"]),
              "%s: QWebChannel exposes exactly [%s, cspTheme] (got %r)" % (key, expected_obj, names))
    vals = list(reg.values())
    ids = {id(v) for v in vals}
    theme_bridge = getattr(host, "_csp_theme_bridge", None)
    checks.ok(len(vals) == 2 and id(host.bridge) in ids and theme_bridge is not None and id(theme_bridge) in ids,
              "%s: registered objects are exactly this page bridge + cspTheme, never MainWindow" % key)
    from gui.web_theme import ThemeBridge
    from PySide6.QtCore import QObject
    checks.ok(all(isinstance(v, QObject) for v in vals) and any(isinstance(v, ThemeBridge) for v in vals),
              "%s: theme object is the narrow ThemeBridge QObject" % key)
    state = _page_state(host)
    wanted_lang = "en" if lang == "en" else "zh-CN"
    checks.ok(state.get("lang") == wanted_lang and state.get("ready") == "1",
              "%s: page document lang=%r ready=%r (wanted %r)" % (key, state.get("lang"), state.get("ready"), wanted_lang))
    return {"served": sorted(paths), "object": expected_obj,
            "requests": len(host.interceptor.requests), "blocked": 0,
            "console_errors": 0, "off_record": True, "lang": state.get("lang"), "title": state.get("title")}


def _enter(ctx, w, key, checks, lang, report_pages, all_mode):
    idx = PAGE_INDEX[key]
    before_keys = set(w.web_hosts.keys())
    if key not in before_keys:
        checks.ok(key not in w.web_hosts, "%s: host not created before its page is entered" % key)
    w.goto(idx)
    wait_until(lambda: key in w.web_hosts, timeout=15, what="%s host creation" % key)
    host = w.web_hosts[key]
    checks.ok(host.isVisible(), "%s: host is visible after goto(%d)" % (key, idx))
    checks.ok(not w.stack.isVisible(), "%s: native QStackedWidget hidden while web page active" % key)
    checks.ok(w.stack.currentIndex() == idx and w.nav_btns[idx].isChecked(), "%s: nav button/current index synced" % key)
    for other_key, other_host in w.web_hosts.items():
        if other_key != key:
            checks.ok(not other_host.isVisible(), "%s: other web host %s hidden" % (key, other_key))
    state = _wait_ready(host, key)
    info = _contract(ctx, w, key, checks, lang)
    info["boot_state"] = state
    report_pages[key] = info
    return host, idx


# --------------------------------------------------------------------------- per-page real interactions
def _scenario_logs(ctx, w, host, runner, checks):
    bridge = w.web_bridges["logs"]
    marker = "集成验收实时日志-%d" % int(time.time() * 1000)
    w.log(marker, "ok")
    wait_until(lambda: bridge.get_snapshot()["log_total"] >= 1 and
               js(host, "document.getElementById('logList').textContent.indexOf(%s) >= 0" % json.dumps(marker)),
               timeout=8, what="live log reaches logs DOM")
    checks.ok(bridge.get_snapshot()["language"] == "zh", "logs: bridge snapshot language zh")
    js(host, "document.getElementById('btnClear').click(); true")
    wait_until(lambda: bridge.get_snapshot()["ring_size"] == 0 and len(w._log_buf) == 0,
               timeout=8, what="logs clear button empties ring and native buffer")
    wait_until(lambda: js(host, "document.getElementById('logList').textContent.indexOf(%s) < 0" % json.dumps(marker)),
               timeout=8, what="logs DOM cleared")
    checks.ok(bridge.get_snapshot()["epoch"] >= 2, "logs: clear button advanced epoch through real bridge")
    # Richer replay/export/open-dir coverage lives in test_web_logs_offline.py.
    return {"action": "live log rendered then btnClear cleared ring/native buffer", "epoch": bridge.get_snapshot()["epoch"]}


def _scenario_overview(ctx, w, host, runner, checks):
    bridge = w.web_bridges["overview"]
    events = []
    bridge.state.connect(lambda dto: events.append(dto))
    before = js_json(host, "({phase:document.getElementById('phaseText').textContent,"
                            "title:document.getElementById('focusTitle').textContent})")
    js(host, "document.getElementById('btnLaunch').click(); true")
    wait_until(lambda: any(c["name"] == "启动游戏" for c in runner.calls), timeout=8,
               what="overview btnLaunch -> MainWindow.do_launch_game -> run_bg('启动游戏')")
    wait_until(lambda: len(events) >= 1, timeout=6, what="overview bridge state signal after click")
    checks.ok(any(str(e.get("task", {}).get("kind")) == "launch" and
                  (e.get("task", {}).get("busy") is True or e.get("task", {}).get("phase") in ("running", "done"))
                  for e in events), "overview: bridge state signal carried the running launch task")
    after = wait_until(lambda: (lambda v: v if v != before else None)(
        js_json(host, "({phase:document.getElementById('phaseText').textContent,"
                      "title:document.getElementById('focusTitle').textContent})")), timeout=8,
        what="overview DOM updates from bridge state")
    snap = bridge.get_snapshot()
    checks.ok(snap.get("ok") is True and snap.get("task", {}).get("kind") == "launch",
              "overview: real bridge snapshot task.kind=launch after real button click")
    wait_until(lambda: not w.busy, timeout=8, what="fake launch worker finished")
    events.clear()
    # Stop on idle is an idempotent no-op through the real bridge/MainWindow path.
    stop_res = bridge.stop_current()
    checks.ok(stop_res.get("ok") is True and stop_res.get("noop") is True,
              "overview: stop_current on idle is a real no-op")
    # Preview subscription is handled by the page itself on boot.
    return {"action": "btnLaunch clicked -> do_launch_game -> run_bg('启动游戏'); state/DOM updated",
            "before": before, "after": after, "task_kind": snap["task"]["kind"]}


def _scenario_gacha(ctx, w, host, runner, checks):
    bridge = w.web_bridges["gacha"]
    controller = w._gacha_web_controller
    wait_until(lambda: js(host, "document.documentElement.dataset.ready") == "1", timeout=10, what="gacha ready")
    ds0 = js_json(host, "({pool:document.documentElement.dataset.pool,total:document.documentElement.dataset.total,"
                        "save:document.documentElement.dataset.save,rows:document.documentElement.dataset.rows,"
                        "range:document.documentElement.dataset.range})")
    checks.ok(ds0["pool"] == "all" and ds0["total"] == "5" and ds0["save"] == "9" and ds0["range"] == "180",
              "gacha: snapshot rendered from synthetic archive (all/180: 5 of 9), got %r" % (ds0,))
    checks.ok(bridge.get_snapshot().get("language") == "zh", "gacha: bridge language zh")
    # Real tab click -> QWebChannel get_view -> build_view over synthetic history -> DOM.
    js(host, "document.getElementById('tab-limited-play').click(); true")
    ds1 = wait_until(lambda: (lambda v: v if v.get("pool") == "限时剧目" and v.get("total") == "2" else None)(
        js_json(host, "({pool:document.documentElement.dataset.pool,total:document.documentElement.dataset.total,"
                      "save:document.documentElement.dataset.save})")), timeout=8, what="gacha pool tab updates view")
    checks.ok(bridge._pool == "限时剧目", "gacha: bridge recorded the page-selected pool")
    # Real export click -> bridge -> NativeGachaController -> synthetic history -> temp file.
    export_path = os.path.join(ctx["tmp"], "gacha_export.json")
    controller._dialogs = FakeDialogs(save_path=export_path)
    js(host, "document.getElementById('btnExportJson').click(); true")
    wait_until(lambda: os.path.isfile(export_path) and os.path.getsize(export_path) > 50, timeout=8,
               what="gacha export button wrote temp JSON")
    exported = _read(export_path)
    data = json.loads(exported)
    checks.ok(len(data.get("records", [])) == 9 and data["records"][0]["name"] == "合成角色甲",
              "gacha: export wrote the full synthetic archive (9 records) to temp path")
    # Real refresh click -> do_gacha -> run_bg('破幕记录'); then completion path refresh_gacha -> gacha_updated.
    w.game = FakeGame(os.path.join(ctx["tmp"], "gacha_shots"))
    js(host, "document.getElementById('btnRefresh').click(); true")
    wait_until(lambda: any(c["name"] == "破幕记录" for c in runner.calls), timeout=8,
               what="gacha btnRefresh -> do_gacha -> run_bg('破幕记录')")
    wait_until(lambda: not w.busy, timeout=8, what="fake OCR worker finished")
    updates = []
    bridge.gacha_updated.connect(lambda payload: updates.append(payload))
    w.refresh_gacha()  # the same slot MainWindow.bridge.gacha invokes when real OCR finishes
    wait_until(lambda: len(updates) >= 1, timeout=5, what="gacha_updated emitted by refresh_gacha")
    checks.ok(updates[0].get("ok") is True and updates[0].get("view", {}).get("pool") == "限时剧目",
              "gacha: refresh_gacha notified the page bridge with the current pool view")
    wait_until(lambda: js(host, "document.documentElement.dataset.busy") == "0", timeout=8,
               what="gacha DOM busy cleared by gacha_updated signal")
    w.game = None
    return {"action": "tab-limited-play -> get_view; btnExportJson -> temp JSON; btnRefresh -> do_gacha; notify -> DOM",
            "initial": ds0, "filtered": ds1, "exported_records": len(data["records"])}


def _scenario_daily(ctx, w, host, runner, checks):
    bridge = w.web_bridges["daily"]
    config = ctx["config"]
    checks.ok(js(host, "document.getElementById('chkGift').checked") is True,
              "daily: default plan rendered with gift enabled")
    # Real checkbox -> JS autosave -> save_plan -> daily_on_saved -> native widget + temp config.
    js(host, "document.getElementById('chkGift').click(); true")
    wait_until(lambda: w.cfg.get("daily", {}).get("gift") is False, timeout=8,
               what="daily checkbox autosaved through DailyWebBridge")
    wait_until(lambda: config.load().get("daily", {}).get("gift") is False, timeout=5,
               what="daily plan persisted to temp config.json")
    checks.ok(w.ck_gift.isChecked() is False, "daily: saved plan mirrored into native ck_gift")
    checks.ok(w.cfg["daily"].get("hotel_cfg", {}).get("team_mode") == "auto",
              "daily: canonical plan preserved read-only hotel team_mode after page save")
    # Schedule saved by the page must reach the native widgets the existing
    # tick_schedule timer reads (daily_on_saved -> _load_daily_into_widgets).
    js(host, "(function(){var t=document.getElementById('inpSchedTime');"
             "t.value='07:30';t.dispatchEvent(new Event('change',{bubbles:true}));"
             "var c=document.getElementById('chkSched');if(!c.checked){c.click();}return true;})()")
    wait_until(lambda: w.cfg.get("daily", {}).get("schedule") == {"enabled": True, "time": "07:30"},
               timeout=8, what="daily schedule saved via page form")
    wait_until(lambda: w.chk_sched.isChecked() and w.time_edit.time().toString("HH:mm") == "07:30",
               timeout=6, what="daily saved schedule mirrored into native timer widgets")
    checks.ok(config.load().get("daily", {}).get("schedule") == {"enabled": True, "time": "07:30"},
              "daily: schedule persisted to temp config and visible to native tick_schedule")
    # Run via real button -> daily_start -> _start_plan -> run_bg('每日任务').
    snap0 = bridge.get_snapshot()
    checks.ok(snap0.get("ok") is True and snap0.get("language") == "zh" and snap0.get("busy") is False,
              "daily: initial bridge snapshot ok/zh/idle")
    js(host, "document.getElementById('btnRun').click(); true")
    wait_until(lambda: any(c["name"] == "每日任务" for c in runner.calls), timeout=8,
               what="daily btnRun -> MainWindow.daily_start -> run_bg('每日任务')")
    wait_until(lambda: not w.busy, timeout=8, what="fake daily run finished")
    snap1 = bridge.get_snapshot()
    checks.ok(snap1.get("run") is not None and snap1.get("run", {}).get("mode") == "run",
              "daily: bridge recorded the run started from its real page button")
    wait_until(lambda: js(host, "document.getElementById('btnDry').disabled") is False, timeout=6,
               what="daily run buttons re-enabled after busy(False) state signal")
    checks.ok(True, "daily: run buttons re-enabled after busy(False) state signal")
    # Dry via real button -> daily_start(dry=True) -> run_bg('干跑分析').
    js(host, "document.getElementById('btnDry').click(); true")
    wait_until(lambda: any(c["name"] == "干跑分析" for c in runner.calls), timeout=8,
               what="daily btnDry -> MainWindow.daily_start(dry) -> run_bg('干跑分析')")
    wait_until(lambda: not w.busy, timeout=8, what="fake daily dry finished")
    snap2 = bridge.get_snapshot()
    checks.ok(snap2.get("run") is not None and snap2.get("run", {}).get("mode") == "dry",
              "daily: bridge recorded the dry run started from its real page button")
    # Clear status through the page (idle -> allowed), exercising the native fallback hook too.
    wait_until(lambda: js(host, "document.getElementById('btnClearStatus').disabled") is False, timeout=5,
               what="daily clear-status button enabled after run ended")
    js(host, "document.getElementById('btnClearStatus').click(); true")
    wait_until(lambda: bridge.get_snapshot().get("run") is None, timeout=6,
               what="daily clear_status cleared bridge run via page button")
    checks.ok(not w.busy and w._status_running is False, "daily: native window idle after page-driven runs")
    return {"action": "chkGift + schedule form -> autosave temp config + native sync; btnRun/btnDry -> daily_start -> run_bg; clear",
            "initial_run": snap1["run"].get("mode"), "dry_run": snap2["run"].get("mode")}


def _scenario_settings(ctx, w, host, runner, checks):
    bridge = w.web_bridges["settings"]
    controller = w._settings_web_controller
    config = ctx["config"]
    snap = bridge.get_snapshot()
    checks.ok(snap.get("ok") is True and snap.get("language") == "zh" and
              snap.get("settings", {}).get("auto_minimize") is True,
              "settings: real bridge snapshot from MainWindow.cfg (zh, auto_minimize=True)")
    checks.ok(js(host, "document.getElementById('autoMinimize').checked") is True,
              "settings: page rendered current value from snapshot")
    # Real checkbox toggle + save button -> SettingsWebBridge.save_settings -> real
    # MainWindowSettingsController.commit -> temp config.json + native widget sync.
    js(host, "document.getElementById('autoMinimize').click(); true")
    wait_until(lambda: js(host, "document.getElementById('saveChanges').disabled") is False, timeout=5,
               what="settings save button enabled after dirty form edit")
    js(host, "document.getElementById('saveChanges').click(); true")
    wait_until(lambda: w.cfg.get("ui", {}).get("auto_minimize") is False, timeout=8,
               what="settings save submitted through real bridge/controller")
    wait_until(lambda: config.load().get("ui", {}).get("auto_minimize") is False, timeout=5,
               what="settings change persisted to temp config.json")
    checks.ok(w.chk_min.isChecked() is False, "settings: save mirrored into native chk_min")
    checks.ok(len(ctx["cleanup_calls"]) == 0, "settings: unrelated UI change did not run screenshot cleanup")
    checks.ok(js(host, "document.getElementById('toast').textContent.length >= 0") is True,
              "settings: page still responsive after save")
    # Widgets sync with signals blocked, so no stray native save loop changed it back.
    w.t_preview.stop()
    return {"action": "autoMinimize click + saveChanges -> save_settings -> MainWindowSettingsController.commit -> temp config + native widget"}


def _scenario_independent(ctx, w, host, runner, checks):
    bridge = w.web_bridges["independent"]
    adapter = w._independent_adapter
    config = ctx["config"]
    wait_until(lambda: js(host, "document.documentElement.dataset.ready") == "1", timeout=10, what="independent ready")
    snap = bridge.get_snapshot()
    checks.ok(snap.get("ok") is True and snap.get("language") == "zh" and snap.get("context", {}).get("game") is True,
              "independent: snapshot from real adapter with synthetic game attached")
    routes = snap.get("routes") or []
    checks.ok([r["id"] for r in routes] == ["synthetic_route_a", "synthetic_route_b"] and routes[0]["selected"] is False,
              "independent: adapter listed synthetic route presets")
    checks.ok(snap.get("context", {}).get("admin") is True, "independent: admin context from patched is_admin seam")
    # Real route checkbox -> setRoute -> adapter config save -> temp config + native box sync.
    js(host, "document.querySelector('.route-row[data-route-id=\"synthetic_route_a\"] input').click(); true")
    wait_until(lambda: w.cfg.get("routes", {}).get("synthetic_route_a") is True, timeout=8,
               what="independent route checkbox -> adapter.set_route -> cfg")
    wait_until(lambda: config.load().get("routes", {}).get("synthetic_route_a") is True, timeout=5,
               what="route selection persisted to temp config.json")
    checks.ok(w.route_boxes["synthetic_route_a"].isChecked() is True,
              "independent: selection mirrored into native route_boxes checkbox")
    checks.ok(js(host, "document.querySelector('.route-row[data-route-id=\"synthetic_route_a\"] input').checked") is True,
              "independent: page kept the route checked after state round-trip")
    # Real action button -> request_action -> adapter.execute -> win.run_bg -> worker -> bridge event -> DOM.
    w.game = FakeGame(os.path.join(ctx["tmp"], "shots"))
    events = []
    bridge.state_changed.connect(lambda dto: events.append(dto))
    runner.execute = True
    runner.delay = 0.08
    js(host, "document.querySelector('[data-action=\"shot\"]').click(); true")
    wait_until(lambda: any(c["name"] == "截图" for c in runner.calls), timeout=8,
               what="independent shot button -> adapter.execute -> win.run_bg('截图')")
    final = wait_until(lambda: (lambda s: s if s.get("phase") == "finished" and s.get("job") else None)(
        bridge.get_snapshot()), timeout=12, what="independent shot job finished through bridge event")
    job = final["job"]
    checks.ok(job.get("status") == "ok" and job.get("action_id") == "shot" and "截图已保存" in job.get("summary", ""),
              "independent: finished event with ok summary reached bridge: %r" % (job.get("summary"),))
    checks.ok(job.get("result", {}).get("kind") == "file" and job.get("result", {}).get("file", "").endswith(".png"),
              "independent: structured file result kept (basename only)")
    wait_until(lambda: "截图已保存" in js(host, "document.getElementById('consoleBody').textContent"), timeout=8,
               what="independent shot summary rendered in page console")
    checks.ok(len(events) >= 2, "independent: state_changed signals pushed to page (%d)" % len(events))
    runner.execute = False
    w.game = None
    return {"action": "route checkbox -> setRoute -> temp config/native sync; shot button -> real adapter.execute -> run_bg -> bridge event -> DOM",
            "job_status": job.get("status"), "job_summary": job.get("summary"), "state_events": len(events)}


_SCENARIOS = {"logs": _scenario_logs, "overview": _scenario_overview, "gacha": _scenario_gacha,
              "daily": _scenario_daily, "settings": _scenario_settings, "independent": _scenario_independent}


def _emit_page_failure(w, key):
    host = w.web_hosts[key]
    if key == "gacha":
        host.loadFinished.emit(False)
    else:
        host.loadState.emit(False)


def _run_enabled(mode, out, lang):
    ctx = _prepare_child(out, lang)
    checks = Checks()
    report = {"ok": False, "mode": mode, "language": lang, "checks": [], "artifacts": [], "pages": {}, "error": ""}
    try:
        if mode == "alt-env":
            os.environ["CSP_WEB_UI"] = "overview"
        elif mode in ("all", "en"):
            os.environ["SP_WEB_UI"] = "all"
        elif mode.startswith("page:"):
            key = mode.split(":", 1)[1]
            if key not in PAGE_KEYS:
                raise AssertionError("bad page key " + key)
            os.environ["SP_WEB_UI"] = key
        else:
            raise AssertionError("bad enabled mode " + mode)
        # Only now, with the environment in place, construct the window.
        w, runner = _new_window(ctx)

        if mode == "alt-env":
            checks.ok(set(w._web_pages) == {0}, "CSP_WEB_UI=overview enables overview via the alias env var")
            host, idx = _enter(ctx, w, "overview", checks, lang, report["pages"], False)
            snap = w._overview_bridge.get_snapshot()
            checks.ok(snap.get("ok") is True, "CSP_WEB_UI=overview bridge responds")
            _grab(host, "overview", "alt_env", out, report["artifacts"], report["pages"], w)
        elif mode == "en":
            # English: enable all, visit each page through real navigation and verify
            # the page scripts switched document language from bridge snapshots.
            checks.ok(set(w._web_pages) == set(range(6)), "SP_WEB_UI=all + en enables all six pages")
            for key in PAGE_KEYS:
                idx = PAGE_INDEX[key]
                before = set(w.web_hosts)
                if key == "overview":
                    checks.ok("overview" in w.web_hosts, "en: initial overview page is the local HTML host")
                else:
                    checks.ok(key not in w.web_hosts, "en: %s page stays lazy before first navigation" % key)
                host, idx = _enter(ctx, w, key, checks, lang, report["pages"], True)
                state = _page_state(host)
                checks.ok(state.get("lang") == "en", "en: %s document lang=en (got %r)" % (key, state.get("lang")))
                checks.ok(state.get("ready") == "1", "en: %s booted from bridge snapshot in English" % key)
                path, nonuniform = _grab(host, key, "en", out, report["artifacts"], report["pages"], w)
                report["pages"][key]["screenshot"] = path
                checks.ok(nonuniform, "en: %s screenshot is a real painted page (%d colors)" % (key, report["artifacts"][-1]["sampled_colors"]))
                # No render/layout crash after English switch; page-specific English
                # dictionaries/labels are exhaustively covered by each page's own
                # WebEngine tests.  Here we only require bridge language en.
                bridge = w.web_bridges[key]
                if key == "logs":
                    checks.ok(bridge.get_snapshot().get("language") == "en", "en: logs snapshot language en")
                elif key == "overview":
                    checks.ok(bridge.get_snapshot().get("language") == "en", "en: overview snapshot language en")
                elif key == "gacha":
                    checks.ok(bridge.get_snapshot().get("language") == "en", "en: gacha snapshot language en")
                elif key == "daily":
                    checks.ok(bridge.get_snapshot().get("language") == "en", "en: daily snapshot language en")
                elif key == "settings":
                    checks.ok(bridge.get_snapshot().get("language") == "en", "en: settings snapshot language en")
                elif key == "independent":
                    checks.ok(bridge.get_snapshot().get("language") == "en", "en: independent snapshot language en")
        else:
            all_mode = mode == "all"
            if all_mode:
                checks.ok(set(w._web_pages) == set(range(6)), "SP_WEB_UI=all enables all six pages")
                checks.ok(list(w.web_hosts) == ["overview"],
                          "all: only initial overview host exists right after construction (lazy others)")
                order = list(PAGE_KEYS)
            else:
                key = mode.split(":", 1)[1]
                checks.ok(set(w._web_pages) == {PAGE_INDEX[key]}, "SP_WEB_UI=%s enables only that page" % key)
                order = [key]
            for key in order:
                idx = PAGE_INDEX[key]
                if key == "independent":
                    w.game = FakeGame(os.path.join(ctx["tmp"], "shots"))
                host, idx = _enter(ctx, w, key, checks, lang, report["pages"], all_mode)
                result = _SCENARIOS[key](ctx, w, host, runner, checks)
                report["pages"][key]["scenario"] = result
                suffix = "all" if all_mode else "page"
                path, nonuniform = _grab(host, key, suffix, out, report["artifacts"], report["pages"], w)
                report["pages"][key]["screenshot"] = path
                checks.ok(nonuniform, "%s: screenshot is a real painted page (%d sampled colors)" %
                          (key, report["artifacts"][-1]["sampled_colors"]))
                if not all_mode:
                    # Native page still works and the same host is reused on re-entry.
                    native_idx = 4 if idx == 0 else 0
                    w.goto(native_idx)
                    checks.ok(w.stack.isVisible() and w.stack.currentIndex() == native_idx and not host.isVisible(),
                              "%s: navigating to native page %d shows QStackedWidget and hides host" % (key, native_idx))
                    checks.ok(w._web_active is False, "%s: logs-only active flag cleared on native page" % key)
                    native_text = "原生日志仍可用" if native_idx == 4 else "原生概览仍可用"
                    if native_idx == 0:
                        checks.ok(w.c_win is not None and w.btn_launch is not None, "native overview widgets intact")
                    else:
                        w.log(native_text, "ok")
                        checks.ok(native_text in w.console.toPlainText(), "native logs QPlainTextEdit still receives logs while web page exists")
                    w.goto(idx)
                    checks.ok(w.web_hosts[key] is host and host.isVisible() and not w.stack.isVisible(),
                              "%s: re-entering reuses the same live host and shows it again" % key)
                    checks.ok(len(w._web_bindings) == 1 and len(w.web_hosts) == 1,
                              "%s: only one page/host binding exists in single-page mode" % key)
                    # Simulated Qt load failure after a healthy session: fallback to native + warning.
                    _emit_page_failure(w, key)
                    wait_until(lambda: idx not in w._web_pages and idx not in w._web_bindings, timeout=6,
                               what="%s load-failure fallback removed page" % key)
                    checks.ok(w.stack.isVisible() and w.stack.currentIndex() == idx and not host.isVisible(),
                              "%s: load-failure fallback shows native page, never a blank web view" % key)
                    warn = [m for (_ts, lv, m) in w._log_buf if lv == "warn" and "已回退原生页面" in m]
                    checks.ok(bool(warn), "%s: fallback recorded a warning in _log_buf" % key)
                    if key == "logs":
                        checks.ok(w.web_host is host and w._web_bridge is not None,
                                  "logs: legacy hidden host/bridge references retained for diagnostics")
                    else:
                        checks.ok(key not in w.web_hosts and key not in w.web_bridges,
                                  "%s: failed bridge/host detached from active registries" % key)
                    # Further navigation never resurrects the failed page in this session.
                    w.goto(idx)
                    checks.ok(key not in w.web_hosts and w.stack.isVisible() and w.stack.currentIndex() == idx,
                              "%s: failed page stays on native widget for the rest of the session" % key)
            if all_mode:
                checks.ok(len(w._web_pages) == 6, "all: all six pages stayed enabled after navigation")
                checks.ok(list(w.web_hosts) == list(PAGE_KEYS), "all: all six hosts live after visiting every page")
                ids = [id(w.web_bridges[k]) for k in PAGE_KEYS] + [id(w.web_hosts[k].channel) for k in PAGE_KEYS]
                checks.ok(len(set(ids)) == 12, "all: six distinct bridges and six distinct QWebChannels")
                # Revisit first page: same host, still visible; others hidden.
                first = w.web_hosts["overview"]
                w.goto(0)
                checks.ok(w.web_hosts["overview"] is first and first.isVisible() and w.stack.isHidden(),
                          "all: revisiting overview reuses the original host, other pages hidden")
                # One real load-failure fallback with all other pages still enabled.
                cur_key = "settings"
                w.goto(PAGE_INDEX[cur_key])
                cur_host = w.web_hosts[cur_key]
                _emit_page_failure(w, cur_key)
                wait_until(lambda: 5 not in w._web_pages and 5 not in w._web_bindings, timeout=6,
                           what="all-mode settings failure fallback")
                checks.ok(w.stack.isVisible() and w.stack.currentIndex() == 5 and not cur_host.isVisible(),
                          "all: failing settings page falls back to native settings only")
                checks.ok(5 not in w._web_pages and len(w._web_pages) == 5,
                          "all: failure of one page leaves the other five enabled")
                warn = [m for (_ts, lv, m) in w._log_buf if lv == "warn" and "已回退原生页面" in m]
                checks.ok(bool(warn), "all: failure warning recorded")
                w.goto(0)
                checks.ok(w.web_hosts["overview"] is first and first.isVisible(), "all: other native/web pages remain usable after one failure")
        report["ok"] = True
    except Exception:  # noqa: BLE001
        report["error"] = traceback.format_exc()
    finally:
        report["checks"] = checks.items
        for w in list(_WINDOWS):
            try:
                _close_window(w)
            except Exception:
                pass
        _WINDOWS.clear()
        try:
            shutil.rmtree(ctx["tmp"], ignore_errors=True)
        except Exception:
            pass
    return report


# =========================================================================== child: default / no-engine
def _run_default(out, no_engine=False):
    os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "windows")
    os.environ["SP_GUI_TEST"] = "1"
    os.environ["SP_NO_HOTKEY"] = "1"
    os.environ["SP_UI_LANG"] = "zh"
    os.environ.pop("SP_WEB_UI", None)
    os.environ.pop("CSP_WEB_UI", None)
    sys.path.insert(0, ROOT)
    if sys.prefix != sys.base_prefix:
        _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
        if os.path.isdir(_base_site) and _base_site not in sys.path:
            sys.path.append(_base_site)
    tmp = tempfile.mkdtemp(prefix="csp_web_default_")
    from sc import config, i18n
    config.ROOT = tmp
    config.PATH = os.path.join(tmp, "config.json")
    for sub in ("shots", "logs", "templates"):
        os.makedirs(os.path.join(tmp, sub), exist_ok=True)
    i18n.set_language("zh")
    from sc import routelib
    synth = [{"id": "synthetic_route_a", "name": "合成路线 A", "material": "合成材料甲",
              "region": "测试区域", "summary": "合成", "recorded": True}]
    routelib.list_routes = lambda: [dict(r) for r in synth]
    routelib.route_name = lambda r, language="zh": str(r.get("name") or r["id"])
    routelib.route_material = lambda r, language="zh": str(r.get("material") or "")
    routelib.route_region = lambda r, language="zh": str(r.get("region") or "")
    routelib.route_summary = lambda r, language="zh": str(r.get("summary") or "")
    import gui.qt_app as qt_app
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    global _APP
    _APP = QApplication.instance() or QApplication([])
    checks = Checks()
    report = {"ok": False, "mode": "no-engine" if no_engine else "default", "checks": [], "error": ""}
    try:
        if not no_engine:
            # Flag parsing is pure Python (no Qt WebEngine import).
            cases = [
                ({}, set()), ({"SP_WEB_UI": ""}, set()), ({"SP_WEB_UI": "off"}, set()),
                ({"SP_WEB_UI": "0"}, set()), ({"SP_WEB_UI": "bogus,unknown"}, set()),
                ({"SP_WEB_UI": "logs"}, {"logs"}), ({"CSP_WEB_UI": "gacha;;overview"}, {"gacha", "overview"}),
                ({"SP_WEB_UI": "all"}, set(PAGE_KEYS)),
                ({"CSP_WEB_UI": "ALL"}, set(PAGE_KEYS)),
                ({"SP_WEB_UI": "daily,settings,bogus"}, {"daily", "settings"}),
                ({"SP_WEB_UI": "off", "CSP_WEB_UI": "all"}, set()),
            ]
            for envset, want in cases:
                for name in ("SP_WEB_UI", "CSP_WEB_UI"):
                    os.environ.pop(name, None)
                os.environ.update(envset)
                got = qt_app.web_ui_pages()
                checks.ok(got == want, "web_ui_pages(%r) == %r (got %r)" % (envset, sorted(want), sorted(got)))
            for name in ("SP_WEB_UI", "CSP_WEB_UI"):
                os.environ.pop(name, None)
            checks.ok(set(qt_app.WEB_PAGES) == set(PAGE_KEYS), "WEB_PAGES registers all six page keys")
            w = qt_app.MainWindow()
            for tname in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w, tname, None)
                if t is not None:
                    t.stop()
            if getattr(w, "tray", None):
                try:
                    w.tray.hide()
                except Exception:
                    pass
                w.tray = None
            w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            w.show()
            pump(0.15)
            for idx in range(6):
                w.goto(idx)
                checks.ok(w.stack.isVisible() and w.stack.currentIndex() == idx,
                          "default-off: goto(%d) shows native QStackedWidget page" % idx)
                checks.ok(w.web_host is None and w.web_hosts == {} and w._web_bindings == {} and w.web_bridges == {},
                          "default-off: goto(%d) creates no web host/bridge" % idx)
            checks.ok(w._web_pages == set(), "default-off: _web_pages empty")
            w.goto(4)
            w.log("默认原生回归日志", "ok")
            checks.ok("默认原生回归日志" in w.console.toPlainText(), "default-off: native logs QPlainTextEdit works")
            checks.ok(any(m == "界面就绪 · F5 开始每日任务 · F6 干跑 · F8 停止任务" for _t, _l, m in w._log_buf) or
                      len(w._log_buf) >= 1, "default-off: native logging/pump functional")
            we = sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine"))
            checks.ok(we == [], "default-off: no PySide6.QtWebEngine* module imported: %r" % (we,))
            checks.ok("gui.web_host" not in sys.modules and "gui.web_pages" not in sys.modules,
                      "default-off: gui.web_host/gui.web_pages never imported")
            checks.ok("QTWEBENGINE_REMOTE_DEBUGGING" not in os.environ, "default-off: no remote debugging env created")
            _close_window(w)
            _WINDOWS.clear()
            report["ok"] = True
        else:
            # Production interpreter without WebEngine: default native + graceful
            # fallback for SP_WEB_UI=all with warnings, no crash/blank page.
            checks.ok("PySide6.QtWebEngineWidgets" not in sys.modules, "no-engine: WebEngine absent in this interpreter")
            w = qt_app.MainWindow()
            for tname in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w, tname, None)
                if t is not None:
                    t.stop()
            if getattr(w, "tray", None):
                try:
                    w.tray.hide()
                except Exception:
                    pass
                w.tray = None
            w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            w.show()
            pump(0.1)
            checks.ok(w.web_hosts == {} and w.web_host is None and w._web_pages == set(),
                      "no-engine default-off: native UI with no web host")
            os.environ["SP_WEB_UI"] = "all"
            w2 = qt_app.MainWindow()
            for tname in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w2, tname, None)
                if t is not None:
                    t.stop()
            if getattr(w2, "tray", None):
                try:
                    w2.tray.hide()
                except Exception:
                    pass
                w2.tray = None
            w2.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            w2.show()
            pump(0.15)
            checks.ok(set(w2._web_pages) == {1, 2, 3, 4, 5},
                      "no-engine all: flags parsed, initial overview removed after documented fallback")
            checks.ok(w2.web_hosts == {} and w2._web_bindings == {} and w2.web_host is None,
                      "no-engine all: initial overview absent WebEngine falls back without host")
            checks.ok(w2.stack.isVisible() and w2.stack.currentIndex() == 0 and w2.c_win is not None,
                      "no-engine all: native overview visible after initial fallback")
            for idx in range(6):
                w2.goto(idx)
                checks.ok(w2.stack.isVisible() and w2.stack.currentIndex() == idx,
                          "no-engine all: goto(%d) falls back to visible native page" % idx)
                checks.ok(w2.web_hosts == {} and w2._web_bindings == {} and idx not in w2._web_pages,
                          "no-engine all: page %d removed after bridge/host import failure" % idx)
            warn = [m for (_ts, lv, m) in w2._log_buf if lv == "warn" and "已保留原生页面" in m]
            checks.ok(len(warn) >= 6, "no-engine all: every failed page recorded a warning (%d)" % len(warn))
            # Native pages remain operable.
            w2.goto(4)
            w2.log("无 WebEngine 原生日志仍可用", "ok")
            checks.ok("无 WebEngine 原生日志仍可用" in w2.console.toPlainText(),
                      "no-engine all: native log page still works after fallback")
            w2.goto(1)
            checks.ok(w2.ck_launch is not None and w2.btn_run is not None,
                      "no-engine all: native daily widgets intact after fallback")
            we = sorted(m for m in sys.modules if m.startswith("PySide6.QtWebEngine"))
            checks.ok(we == [], "no-engine all: still no WebEngine module imported after fallback (%r)" % (we,))
            _close_window(w)
            _close_window(w2)
            _WINDOWS.clear()
            report["ok"] = True
    except Exception:  # noqa: BLE001
        report["error"] = traceback.format_exc()
    finally:
        report["checks"] = checks.items
        for w in list(_WINDOWS):
            try:
                _close_window(w)
            except Exception:
                pass
        _WINDOWS.clear()
        shutil.rmtree(tmp, ignore_errors=True)
    return report


# =========================================================================== orchestration
def _child_main(mode, out):
    os.makedirs(os.path.join(out, "evidence"), exist_ok=True)
    if mode == "default":
        report = _run_default(out, no_engine=False)
        slug = "default"
    elif mode == "no-engine":
        report = _run_default(out, no_engine=True)
        slug = "no-engine"
    else:
        lang = "en" if mode == "en" else "zh"
        report = _run_enabled(mode, out, lang)
        slug = mode.replace(":", "-")
    write_json(os.path.join(out, "evidence", slug + ".json"), report)
    if report.get("ok"):
        print("PASS %s (%d checks)" % (mode, len(report.get("checks", []))))
        return 0
    print("FAIL %s" % mode)
    if report.get("error"):
        print(report["error"])
    return 1


def _has_webengine(python):
    try:
        r = subprocess.run([python, "-c", "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('PySide6.QtWebEngineWidgets') else 3)"],
                           timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode == 0
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--child")
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    for sub in ("logs", "evidence", "screenshots"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    if args.child:
        return _child_main(args.child, out)

    report = {"ok": False, "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
              "root": ROOT, "python": sys.executable, "static_audit": {}, "children": []}
    audit = static_audit(out)
    report["static_audit"] = audit
    print("STATIC AUDIT: %s (%d checks passed, %d failures)" %
          ("PASS" if audit["ok"] else "FAIL", audit["passed"], len(audit["failures"])))
    for f in audit["failures"]:
        print("  FAIL:", f)
    if audit.get("pending_unintegrated_assets"):
        print("  NOTE: unreferenced parallel-task assets are NOT whitelisted or packaged: %s" %
              ", ".join(audit["pending_unintegrated_assets"]))

    py = sys.executable
    base_ok = os.path.isfile(BASE_PYTHON) and _has_webengine(BASE_PYTHON) is False
    plan = [("default", py), ("alt-env", py)]
    plan += [("page:" + k, py) for k in ("logs", "overview", "gacha", "daily", "settings", "independent")]
    plan += [("all", py), ("en", py)]
    if base_ok:
        plan.append(("no-engine", BASE_PYTHON))
    else:
        report["children"].append({"mode": "no-engine", "ok": None, "skipped": True,
                                   "reason": "base interpreter without WebEngine not available at %s" % BASE_PYTHON})

    for mode, python in plan:
        slug = mode.replace(":", "-")
        log_path = os.path.join(out, "logs", slug + ".log")
        err_path = os.path.join(out, "logs", slug + ".err.log")
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
        env.pop("SP_WEB_UI", None)
        env.pop("CSP_WEB_UI", None)
        started = time.time()
        with open(log_path, "wb") as fo, open(err_path, "wb") as fe:
            try:
                r = subprocess.run([python, "-X", "utf8", os.path.abspath(__file__), "--child", mode, "--out", out],
                                   cwd=ROOT, env=env, stdout=fo, stderr=fe, timeout=240)
                exit_code = r.returncode
            except subprocess.TimeoutExpired:
                exit_code = -9
        elapsed = round(time.time() - started, 1)
        ev = os.path.join(out, "evidence", slug + ".json")
        child_report = {}
        if os.path.isfile(ev):
            try:
                child_report = json.loads(_read(ev))
            except Exception:
                child_report = {}
        ok = exit_code == 0 and child_report.get("ok") is True
        entry = {"mode": mode, "python": python, "exit": exit_code, "ok": ok, "seconds": elapsed,
                 "checks": len(child_report.get("checks", [])), "evidence": ev, "log": log_path,
                 "error_log": err_path, "error": child_report.get("error", ""),
                 "pages": {k: {"title": v.get("title"), "served": v.get("served"),
                               "screenshot": v.get("screenshot"), "scenario": v.get("scenario")}
                           for k, v in (child_report.get("pages") or {}).items()},
                 "artifacts": [{k: a.get(k) for k in ("page", "path", "width", "height", "bytes", "nonuniform", "sampled_colors")}
                               for a in child_report.get("artifacts", [])]}
        report["children"].append(entry)
        print("%s %-18s %5.1fs  checks=%s  %s" % ("PASS" if ok else "FAIL", mode, elapsed, entry["checks"],
                                                  os.path.join(out, "logs", slug + ".log")))
        if not ok:
            tail = _read(err_path)[-1500:] if os.path.isfile(err_path) else ""
            if tail.strip():
                print("  stderr tail:", tail.replace("\n", "\n    "))
    report["ok"] = bool(audit["ok"]) and all((c.get("ok") is True or c.get("skipped")) for c in report["children"])
    report_path = os.path.join(out, "report.json")
    write_json(report_path, report)
    print("REPORT:", report_path)
    print("OVERALL:", "PASS" if report["ok"] else "FAIL")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
