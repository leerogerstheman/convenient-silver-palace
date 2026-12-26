"""Real Qt WebEngine regression: Overview reload / navigation QWebChannel race.

Run with the isolated WebEngine venv:

    F:\\bsp\\research\\webengine-spike\\venv\\Scripts\\python.exe -X utf8 tools\\test_web_overview_reload_offline.py

Uses production WebPageHost + OverviewWebBridge with a synthetic controller,
synthetic frames and a generated local backdrop image (temp dir only).  The
page is driven through dark/light switches, backdrop active, repeated
QWebEngineView.reload(), hide/show page-switch pause/resume, close and a fresh
reopened host while checking that no console/QWebChannel message appears.
Protocol-level checks also execute the real vendored web/qwebchannel.js in
fresh QtQml QJSEngine realms per simulated document: old request ids live in a
different safe id slot, late/unknown/duplicate responses neither throw nor
steal a live callback, and each live callback still fires exactly once.

Research-only: no remote debugging/DevTools endpoint is enabled; the production
host still pops QTWEBENGINE_REMOTE_DEBUGGING in register_web_scheme().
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
os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
# Research test only: software rasterisation avoids noisy offscreen GPU context logs.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if sys.prefix != sys.base_prefix:
    _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
    if os.path.isdir(_base_site) and _base_site not in sys.path:
        sys.path.append(_base_site)

from PySide6.QtCore import QObject, QTimer, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from sc import config  # noqa: E402
from gui.web_host import WebPageHost, register_web_scheme  # noqa: E402
from gui.web_overview_bridge import OverviewWebBridge  # noqa: E402

TMP = tempfile.mkdtemp(prefix="csp_overview_reload_")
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


def js(host, code: str, timeout: float = 8.0):
    box = {}
    host.page.runJavaScript(code, 0, lambda v: box.setdefault("v", v))
    end = time.time() + timeout
    while "v" not in box and time.time() < end:
        QAPP.processEvents()
        time.sleep(0.01)
    return box.get("v")


def doc_attr(host, name: str):
    # Guard against the window between navigation start and documentElement creation:
    # an unguarded runJavaScript would itself raise a console TypeError in the test.
    return js(host, "(function(){var d=document.documentElement; return d ? d.getAttribute(%r) : null;})()" % name)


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
    y = np.linspace(0, 255, 240).astype(np.int32)[:, None]
    x = np.linspace(0, 255, 400).astype(np.int32)[None, :]
    b = (x + i * 7) % 256
    g = (y + 30) % 256
    r = ((x // 2 + y // 2) + i * 3) % 256
    arr = np.dstack([np.broadcast_to(b, (240, 400)), np.broadcast_to(g, (240, 400)),
                     np.broadcast_to(r, (240, 400))]).astype(np.uint8)
    return np.ascontiguousarray(arr)


class FakeSignals(QObject):
    log = Signal(str, str)
    busy = Signal(bool)
    frame = Signal(object)
    progress = Signal(object)
    status = Signal(object)
    stopped = Signal(str)


class FakeController(QObject):
    def __init__(self, backdrop_path: str):
        super().__init__()
        self.bridge = FakeSignals()
        self.busy = False
        self._last_run = "08:12:36"
        self.cfg = {"ui": copy.deepcopy(config.DEFAULTS["ui"])}
        self.cfg["ui"]["preview_ms"] = 60
        self.cfg["ui"]["theme"] = "dark"
        self.cfg["ui"]["background_image"] = backdrop_path
        self.cfg["ui"]["background_opacity"] = 0.9
        self.cfg["ui"]["panel_opacity"] = 0.9
        self.cfg["ui"]["scrim_opacity"] = 0.45

    def do_launch_game(self):
        pass

    def do_daily(self):
        pass

    def do_dry(self):
        pass

    def do_selftest(self):
        pass

    def request_stop(self, reason="停止按钮"):
        pass


class FrameSource:
    def __init__(self, fake: FakeController, app):
        self.fake = fake
        self.app = app
        self.n = 0
        self.running = True
        self.timer = QTimer()
        self.timer.setInterval(45)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def tick(self):
        if not self.running:
            return
        self.n += 1
        self.fake.bridge.frame.emit(make_frame(self.n))

    def stop(self):
        self.running = False
        self.timer.stop()



def _channel_dispatch_checks():
    """Execute the vendored dispatcher in independent JS realms (one per document).

    This is deliberately separate from the real WebEngine reload loop: it makes
    the late-response contract deterministic (seeded Web Crypto words) instead
    of only observing that no console error happened to appear.
    """
    from PySide6.QtQml import QJSEngine

    with open(os.path.join(ROOT, "web", "qwebchannel.js"), encoding="utf-8") as fh:
        source = fh.read()

    def make_document(seed):
        engine = QJSEngine()
        prelude = ("var window = { crypto: { getRandomValues: function (buf) { buf[0] = %d; } } };\n" % seed)
        loaded = engine.evaluate(prelude + source)
        check(not loaded.isError(), "vendored qwebchannel.js parses in QJSEngine (seed %d): %s" % (seed, loaded.toString()))
        setup = engine.evaluate(r"""
            (function () {
                var sent = [];
                var transport = {
                    send: function (data) {
                        var m = JSON.parse(data);
                        sent.push(m);
                        if (m.type === 3) { // answer the init call synchronously with no objects
                            transport.onmessage({data: JSON.stringify({type: 10, id: m.id, data: {}})});
                        }
                    },
                    onmessage: null
                };
                window.__doc = {sent: sent, got: [], transport: transport, channel: null};
                new QWebChannel(transport, function (channel) { window.__doc.channel = channel; });
            })();
        """)
        if setup.isError():
            raise AssertionError("QWebChannel setup failed: " + setup.toString())
        return engine

    def value(engine, expr):
        result = engine.evaluate("JSON.stringify(" + expr + ")")
        if result.isError():
            raise AssertionError("JS error: " + result.toString())
        raw = result.toString()
        return None if raw == "undefined" else json.loads(raw)

    def inspect(engine):
        return value(engine, """(function () {
            var d = window.__doc;
            return {initId: d.sent[0].id, initType: d.sent[0].type, nextExecId: d.channel.execId};
        })()""")

    def request(engine):
        return value(engine, """(function () {
            var d = window.__doc;
            d.channel.exec({type: 6, object: "cspOverview", method: "review_ping"},
                           function (data) { d.got.push(data); });
            var m = d.sent[d.sent.length - 1];
            return {id: m.id, type: m.type};
        })()""")

    def deliver(engine, request_id, payload):
        # Catch inside JS so a regression is reported as a failed assertion rather
        # than aborting the rest of this research script.
        expr = """(function () {
            try {
                window.__doc.transport.onmessage({data: JSON.stringify({type: 10, id: %d, data: %s})});
                return {threw: null};
            } catch (err) { return {threw: String(err)}; }
        })()""" % (request_id, json.dumps(payload))
        return value(engine, expr)

    def got(engine):
        return value(engine, "window.__doc.got")

    old_doc = make_document(0x12345)
    new_doc = make_document(0x23456)
    info_old, info_new = inspect(old_doc), inspect(new_doc)
    for label, info in (("old", info_old), ("new", info_new)):
        base = info["initId"]
        check(info["initType"] == 3 and isinstance(base, int) and base % 4096 == 0 and
              0x100000 <= base <= 0x7FEFF000 and base + 4096 <= 0x7FFFFFFF,
              "%s document request ids start in a safe 4096-id slot (base=0x%X)" % (label, base if isinstance(base, int) else -1))
        check(info["nextExecId"] == base + 1, "%s channel allocates sequentially inside its slot" % label)
    check(info_new["initId"] != info_old["initId"], "two documents do not reset to the same upstream execId 0/identical slot")

    # 1. No callback yet on the new channel: an old init/destroy response is orphaned.
    orphan0 = deliver(new_doc, info_old["initId"], "STALE_INIT")
    check(orphan0["threw"] is None and got(new_doc) == [], "orphan response without a waiter is ignored without throwing")
    new_doc.evaluate("window.__staleFlag = 42;")  # unrelated state must survive a dropped response

    # 2. Both documents have a live request waiting, with different ids.
    req_old, req_new = request(old_doc), request(new_doc)
    check(req_old["type"] == 6 and req_new["type"] == 6 and req_old["id"] != req_new["id"],
          "old/new live requests use different invoke ids (%r vs %r)" % (req_old["id"], req_new["id"]))
    late = deliver(new_doc, req_old["id"], "STALE_FROM_OLD_DOC")
    check(late["threw"] is None and got(new_doc) == [],
          "late old response does not invoke the new document's pending callback")
    unknown = deliver(new_doc, req_new["id"] + 100, "UNKNOWN_ID")
    check(unknown["threw"] is None and got(new_doc) == [], "unknown response id is ignored without throwing")
    check(value(new_doc, "window.__staleFlag") == 42, "dropping orphan messages leaves other document globals untouched")

    # 3. The genuine response still resolves the right waiter, exactly once.
    fresh = deliver(new_doc, req_new["id"], "FRESH_OK")
    check(fresh["threw"] is None and got(new_doc) == ["FRESH_OK"],
          "correct response reaches new callback once: %r" % (got(new_doc),))
    duplicate = deliver(new_doc, req_new["id"], "DUPLICATE")
    check(duplicate["threw"] is None and got(new_doc) == ["FRESH_OK"],
          "duplicate response after consumption is an ignored orphan")
    check(value(new_doc, "Object.prototype.hasOwnProperty.call(window.__doc.channel.execCallbacks, %d)" % req_new["id"]) is False,
          "resolved callback is removed from execCallbacks")
    old_ok = deliver(old_doc, req_old["id"], "OLD_OK")
    check(old_ok["threw"] is None and got(old_doc) == ["OLD_OK"], "the old document's own callback semantics are unchanged")
    check(got(new_doc) == ["FRESH_OK"], "responding to the old document never touches the new document's callback")


QAPP = None


def main() -> int:
    global QAPP
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    backdrop = os.path.join(TMP, "synthetic_backdrop.png")
    img = Image.new("RGB", (160, 100))
    px = img.load()
    for y in range(100):
        for x in range(160):
            px[x, y] = ((x * 3 + 40) % 256, (y * 2 + 80) % 256, (x + y) % 256)
    img.save(backdrop, "PNG")
    cfg_path = os.path.join(TMP, "config.json")

    QAPP = QApplication.instance() or QApplication([])
    _channel_dispatch_checks()
    register_web_scheme()

    fake = FakeController(backdrop)
    parent = QWidget()
    parent.cfg = fake.cfg
    bridge = OverviewWebBridge(fake, parent, emit_ms=30)
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(0, 0, 0, 0)
    host = WebPageHost(bridge, parent, page="overview")
    layout.addWidget(host)
    parent.resize(1100, 760)
    loads = {"n": 0, "ok": []}
    host.loadState.connect(lambda ok: (loads.__setitem__("n", loads["n"] + 1), loads["ok"].append(bool(ok))))
    saved_calls = []

    def fake_save(cfg):
        saved_calls.append(copy.deepcopy((cfg.get("ui") or {}).get("theme")))
        with open(cfg_path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False)

    host._theme_controller._save = fake_save
    parent.show()
    source = FrameSource(fake, QAPP)

    try:
        check(wait_until(lambda: doc_attr(host, "data-ready") == "1", 20, "initial ready"),
              "initial page ready")
        check(wait_until(lambda: bridge._preview_active and bridge._frame_count >= 2, 10, "initial preview frames"),
              "initial preview is active and frames are delivered")
        check(wait_until(lambda: doc_attr(host, "data-csp-backdrop") == "active", 10, "initial backdrop"),
              "saved local backdrop is active on the page")
        check(doc_attr(host, "data-theme") == "dark", "initial theme is dark")
        check(not host.page.console_messages, "no console messages during initial boot: %r" % (host.page.console_messages,))

        # Switch to light while frames stream (same path as clicking the page switch).
        res = host._theme_controller.set_theme("light")
        check(res == {"ok": True, "theme": "light"}, "controller switches to light: %r" % (res,))
        check(fake.cfg["ui"]["theme"] == "light", "isolated config in memory is light")
        check(saved_calls == ["light"], "only the theme change was persisted through the isolated writer")
        check(wait_until(lambda: doc_attr(host, "data-theme") == "light", 5, "web light"),
              "web page follows the light broadcast")
        check(wait_until(lambda: doc_attr(host, "data-csp-theme-persist") == "config", 5, "web persist config"),
              "web theme records a confirmed persisted state")
        check(wait_until(lambda: doc_attr(host, "data-csp-backdrop") == "active", 5, "backdrop after light"),
              "backdrop remains active after switching to light")
        pump(QAPP, 0.25)

        for i in range(rounds):
            before = len(host.page.console_messages)
            target = loads["n"] + 1
            fc = bridge._frame_count
            host.view.reload()
            ok = wait_until(lambda: loads["n"] >= target, 15, "reload %d loadFinished" % i)
            check(ok, "reload %d loadFinished fired" % i)
            check(wait_until(lambda: doc_attr(host, "data-ready") == "1", 15, "reload ready %d" % i),
                  "reload %d page ready" % i)
            check(wait_until(lambda: bridge._preview_active and bridge._frame_count >= fc + 1, 10, "reload frames %d" % i),
                  "reload %d resumes preview frames (active=%r frames=%d->%d)" % (i, bridge._preview_active, fc, bridge._frame_count))
            check(wait_until(lambda: doc_attr(host, "data-theme") == "light", 5, "reload theme %d" % i),
                  "reload %d keeps the light theme" % i)
            check(wait_until(lambda: doc_attr(host, "data-csp-backdrop") == "active", 6, "reload backdrop %d" % i),
                  "reload %d re-applies the active backdrop" % i)
            pump(QAPP, 0.2)
            new = host.page.console_messages[before:]
            check(not new, "reload %d produced no console/QWebChannel messages: %r" % (i, new))

        # Back to dark while the page is alive, then reload once more.
        res = host._theme_controller.set_theme("dark")
        check(res == {"ok": True, "theme": "dark"}, "controller switches back to dark: %r" % (res,))
        check(wait_until(lambda: doc_attr(host, "data-theme") == "dark", 5, "web dark"),
              "web page returns to dark")
        before = len(host.page.console_messages)
        target = loads["n"] + 1
        fc = bridge._frame_count
        host.view.reload()
        check(wait_until(lambda: loads["n"] >= target, 15, "dark reload loadFinished"), "dark reload loadFinished")
        check(wait_until(lambda: doc_attr(host, "data-theme") == "dark", 8, "dark reload theme"),
              "dark reload ends in dark (boot hint ?theme=light reconciled by get_theme)")
        check(wait_until(lambda: bridge._preview_active and bridge._frame_count >= fc + 1, 10, "dark reload frames"),
              "dark reload resumes preview frames")
        pump(QAPP, 0.25)
        check(not host.page.console_messages[before:], "dark reload produced no console messages: %r" % (host.page.console_messages[before:],))

        # Normal page switch: hiding the host pauses preview, showing resumes it.
        check(wait_until(lambda: bridge._preview_active, 5, "visible active"), "preview active before hide")
        host.hide()
        check(wait_until(lambda: not bridge._preview_active, 6, "hide pauses"), "hiding the page (normal page switch) pauses preview")
        pump(QAPP, 0.25)
        frozen = bridge._frame_count
        pump(QAPP, 0.5)
        check(bridge._frame_count == frozen, "no preview frames are delivered while the page is hidden (%d vs %d)" % (bridge._frame_count, frozen))
        host.show()
        check(wait_until(lambda: bridge._preview_active and bridge._frame_count > frozen, 10, "show resumes"),
              "showing the page again resumes preview frames")
        check(wait_until(lambda: js(host, "document.hidden") is False, 5, "document visible"), "document is visible after show")
        before = len(host.page.console_messages)
        pump(QAPP, 0.3)
        check(not host.page.console_messages[before:], "hide/show produced no console messages: %r" % (host.page.console_messages[before:],))

        # Closing the host releases preview immediately from the native side.
        before = len(host.page.console_messages)
        host.close()
        check(wait_until(lambda: not bridge._preview_active, 4, "close releases preview"), "closing the host releases preview")
        pump(QAPP, 0.25)
        check(not host.page.console_messages[before:], "closing the host produced no console messages: %r" % (host.page.console_messages[before:],))
        source.stop()
        bridge.stop()
        host.deleteLater()
        parent.hide()
        pump(QAPP, 0.2)

        # Close/reopen: a fresh host on a new parent works and the old bridge stays paused.
        fake2 = FakeController(backdrop)
        parent2 = QWidget()
        parent2.cfg = fake2.cfg
        bridge2 = OverviewWebBridge(fake2, parent2, emit_ms=30)
        layout2 = QVBoxLayout(parent2)
        layout2.setContentsMargins(0, 0, 0, 0)
        host2 = WebPageHost(bridge2, parent2, page="overview")
        layout2.addWidget(host2)
        parent2.resize(1100, 760)
        parent2.show()
        source2 = FrameSource(fake2, QAPP)
        check(wait_until(lambda: doc_attr(host2, "data-ready") == "1", 20, "reopen ready"),
              "reopened host page ready")
        check(wait_until(lambda: bridge2._preview_active and bridge2._frame_count >= 2 and bridge2._frame_count > 0, 10, "reopen frames"),
              "reopened host activates preview and delivers frames")
        check(wait_until(lambda: doc_attr(host2, "data-theme") == "dark", 5, "reopen theme"),
              "reopened host boots dark from the persisted config")
        check(not bridge._preview_active, "old closed host bridge remains paused after reopen")
        check(not host2.page.console_messages, "reopened host has no console messages: %r" % (host2.page.console_messages,))
        source2.stop()
        host2.close()
        bridge2.stop()
        pump(QAPP, 0.25)
        parent2.hide()
        host2.deleteLater()
        pump(QAPP, 0.2)
        total_console = len(host.page.console_messages) + len(host2.page.console_messages)
        check(total_console == 0, "zero console/QWebChannel messages across initial boot, theme switches, %d reloads, hide/show, close and reopen (got %d: host=%r host2=%r)" % (rounds, total_console, host.page.console_messages, host2.page.console_messages))
    finally:
        try:
            source.stop()
        except Exception:
            pass
        try:
            bridge.stop()
        except Exception:
            pass
        try:
            parent.hide()
            parent.close()
        except Exception:
            pass
        pump(QAPP, 0.25)

    passed = sum(1 for ok, _ in CHECKS if ok)
    failed = [msg for ok, msg in CHECKS if not ok]
    print(json.dumps({"ok": passed == len(CHECKS), "passed": passed, "total": len(CHECKS),
                      "rounds": rounds, "failures": failed}, ensure_ascii=False))
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
