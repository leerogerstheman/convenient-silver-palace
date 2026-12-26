"""Integration test: real CSP MainWindow + optional Qt WebEngine logs page.

Requires a PySide6-WebEngine capable environment (see docs/WEB_UI.md). It uses
only a temporary config file, synthetic logs and patched native dialogs; it
never starts the game, touches real user config/gacha data or opens Explorer.
The legacy Widgets UI stays the default; the page is enabled only for this
test via SP_WEB_UI=logs.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from collections import Counter
from unittest import mock

# Qt WebEngine is not reliable under Qt's offscreen QPA on Windows (GPU context loss /
# teardown crash); use the real Windows platform with a non-activating window.
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ["SP_UI_LANG"] = "zh"
os.environ["SP_WEB_UI"] = "logs"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
# When run from the isolated research venv, make the host's already installed
# backend dependencies visible after the venv's own newer PySide6 site-packages.
if sys.prefix != sys.base_prefix:
    _base_site = os.path.join(sys.base_prefix, "Lib", "site-packages")
    if os.path.isdir(_base_site) and _base_site not in sys.path:
        sys.path.append(_base_site)

# Register the custom scheme before creating QApplication / any WebEngine object.
from gui.web_host import register_web_scheme  # noqa: E402
register_web_scheme()

from PySide6.QtCore import QUrl, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sc import config, i18n  # noqa: E402
from gui import qt_app  # noqa: E402
from gui.qt_app import MainWindow  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_web_logs_")
config.PATH = os.path.join(TMP.name, "config.json")
APP = QApplication.instance() or QApplication([])
XSS = '<img src=x onerror="window.__xss=1"> <script>window.__xss=2</script> 中文 & <b>bold</b>'


def pump(seconds: float = 0.05) -> None:
    end = time.time() + seconds
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.004)


def wait_until(fn, timeout: float = 12.0, interval: float = 0.02, what: str = "condition"):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = fn()
            if last:
                return last
        except Exception as e:  # noqa: BLE001
            last = e
        APP.processEvents()
        time.sleep(interval)
    raise AssertionError(f"timeout waiting for {what}; last={last!r}")


def js(w, expr: str, timeout: float = 6.0):
    box = {"done": False, "value": None}

    def cb(value):
        box["value"] = value
        box["done"] = True

    w.web_host.page.runJavaScript(expr, cb)
    if not wait_until(lambda: box["done"], timeout=timeout, what="runJavaScript " + expr[:80]):
        raise AssertionError("js timeout: " + expr[:120])
    return box["value"]


def js_json(w, expr: str, timeout: float = 6.0):
    raw = js(w, "JSON.stringify(" + expr + ")", timeout)
    return json.loads(raw) if raw is not None else None


def stop_timers(w):
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()


def reset_config():
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    config.save(config.load())


def new_window():
    reset_config()
    w = MainWindow()
    stop_timers(w)
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    w.show()
    pump(0.08)
    return w


def close_window(w):
    try:
        if getattr(w, "_web_bridge", None) is not None:
            w._web_bridge.stop()
        w.close()
        w.deleteLater()
    except Exception:
        pass
    pump(0.25)


def wait_web_ready(w, timeout=20.0):
    assert w.web_host is not None, "web host was not created"
    wait_until(lambda: js(w, "document.documentElement.dataset.ready") in ("1", "error"),
               timeout=timeout, what="logs page boot")
    state = js_json(w, "({ready:document.documentElement.dataset.ready,bridge:document.documentElement.dataset.bridge,"
                       "script:document.documentElement.dataset.loaded||null,title:document.title})")
    if state["ready"] != "1":
        diag = {"state": state, "console": w.web_host.page.console_messages[-8:],
                "blocked": w.web_host.interceptor.blocked[:5], "served": w.web_host.handler.served[-8:]}
        raise AssertionError("web logs page failed to boot: " + json.dumps(diag, ensure_ascii=False))
    pump(0.12)


def test_default_off_keeps_native(APP):
    os.environ.pop("SP_WEB_UI", None)
    os.environ.pop("CSP_WEB_UI", None)
    i18n.set_language("zh")
    w = new_window()
    try:
        assert w.web_host is None and w._web_active is False
        assert w._web_pages == set()
        w.goto(4)
        assert w.web_host is None and w._web_active is False
        assert w.stack.isVisible() and w.stack.currentIndex() == 4
        w.log("原生日志合成检查", "ok")
        assert "原生日志合成检查" in w.console.toPlainText()
        assert w.cb_log_level.count() == 5
    finally:
        close_window(w)
    os.environ["SP_WEB_UI"] = "logs"
    print("PASS default-off keeps native Qt Widgets log page")


def test_web_logs_flow(APP):
    i18n.set_language("zh")
    w = new_window()
    try:
        assert w.web_host is None, "WebEngine host must be created lazily only when the page is entered"
        baseline = Counter(level for _ts, level, _msg in w._log_buf)
        levels = list(baseline.elements())
        # Synthetic backlog before the HTML page exists: bridge seeds it from _log_buf.
        for i in range(2800 - len(levels) - 2):
            lv = ("info", "ok", "warn", "info")[i % 4]
            levels.append(lv)
            w.log(f"合成预载日志 #{i + 1:04d} · 路线状态检查 payload={'x' * (i % 23)}", lv)
        levels += ["info", "warn"]
        w.log("合成超长消息：" + ("甲乙丙丁" * 180), "info")
        w.log(XSS, "warn")
        assert sum(Counter(levels).values()) == 2800
        assert w.console.toPlainText() == "", "native QPlainTextEdit should stay untouched while HTML logs are enabled"
        assert w.web_host is None

        w.goto(4)
        assert w.web_host is not None and w._web_active is True
        assert not w.stack.isVisible() and w.web_host.isVisible()
        wait_web_ready(w)
        host = w.web_host
        assert host.profile.isOffTheRecord() is True, "profile must not persist cookies/cache"
        assert host.interceptor.blocked == [], host.interceptor.blocked
        assert host.url() == "csp://app/logs.html?theme=dark", host.url()
        served_paths = [s["path"] for s in host.handler.served]
        assert "logs.html" in served_paths and "logs.js" in served_paths and "logs.css" in served_paths
        assert all(s["allowed"] for s in host.handler.served), host.handler.served
        assert set(served_paths) <= {"logs.html", "logs.css", "logs.js", "csp_bridge.js", "qwebchannel.js", "backdrop.css", "backdrop.js", "csp_theme.css", "csp_theme.js", "csp_theme_light_logs.css"}, served_paths

        ds = js_json(w, "Object.assign({}, document.documentElement.dataset)")
        assert ds["count"] == "2800" and ds["lastSeq"] == "2800" and ds["epoch"] == "1", ds
        assert ds["visibleCount"] == "2800" and ds["filter"] == "all" and ds["language"] == "zh", ds
        # Current page renders native-height rows incrementally with content-visibility,
        # bounded by the backend ring size. (The spike showed naive fixed-height DOM needs
        # bounding; either a virtual window or a ring-bounded row list is acceptable.)
        dom_rows = int(js(w, "document.getElementById('logList').childElementCount"))
        assert 0 < dom_rows <= 3000 and ds["rows"] == str(dom_rows), (dom_rows, ds)
        assert dom_rows == 2800, dom_rows

        # Newest visible row is our hostile-looking message, rendered strictly as text.
        last_msg = js(w, "document.querySelector('#logList .log-row:last-child .log-msg').textContent")
        last_lv = js(w, "document.querySelector('#logList .log-row:last-child .log-level').textContent")
        assert last_msg == XSS and last_lv == "警告", (last_msg, last_lv)
        assert js(w, "typeof window.__xss") == "undefined"
        assert js(w, "document.querySelectorAll('#logList img, #logList script, #logList b').length") == 0
        assert js(w, "document.querySelector('#logList .log-msg').textContent.length") >= 0

        # Bridge façade diagnostics recorded during boot (never create a second QWebChannel:
        # one transport belongs to one page channel, as in production).
        ds = js_json(w, "Object.assign({}, document.documentElement.dataset)")
        assert ds["facadeFrozen"] == "true", ds
        assert ds["deleteLaterRemoved"] == "true", ds
        expected_keys = ["clearLogs", "exportLogs", "getAppearance", "getLogs", "getSnapshot", "onLogBatch", "onNotice", "openLogDir", "report"]
        assert ds["apiKeys"].split(",") == expected_keys, ds["apiKeys"]
        assert js(w, "typeof window.csp") == "undefined"
        assert js(w, "typeof window.__bridgeRaw") == "undefined"
        assert js(w, "typeof window.CspBridge.connect") == "function"
        assert js(w, "Object.isFrozen(window.CspBridge)") is True
        assert js(w, "Object.keys(window.CspBridge).join(',')") == "connect"
        # Python-side whitelist: invalid get_logs calls are rejected with a structured error.
        bad = w._web_bridge.get_logs(-1, 10)
        assert bad["ok"] is False and bad["error"]["code"] == "invalid_argument", bad
        assert w._web_bridge.get_logs(0, 501)["ok"] is False

        # Live stream: 300 more synthetic logs in 100-line bursts (plus 10 later).
        for burst in range(3):
            for j in range(100):
                lv = ("info", "warn", "ok", "err")[j % 4]
                levels.append(lv)
                w.log(f"合成实时日志 burst={burst + 1} item={j + 1}", lv)
            pump(0.14)
        wait_until(lambda: js(w, "document.documentElement.dataset.lastSeq") == "3100" and js(w, "document.documentElement.dataset.count") == "3000",
                   timeout=12, what="live stream reaches seq 3100 with ring-bounded view 3000")
        ds = js_json(w, "Object.assign({}, document.documentElement.dataset)")
        assert ds["lastSeq"] == "3100" and ds["count"] == "3000" and ds["visibleCount"] == "3000" and ds["epoch"] == "1", ds
        dom_rows = int(js(w, "document.getElementById('logList').childElementCount"))
        assert dom_rows == 3000 and ds["rows"] == "3000", (dom_rows, ds)
        snap = w._web_bridge.get_snapshot()
        assert snap["ring_size"] == 3000 and snap["dropped"] == 100 and snap["next_seq"] == 3101, snap
        # Backend ring replay remains bounded and reports the dropped prefix.
        page = w._web_bridge.get_logs(0, 500)
        assert page["ok"] and page["records"][0][0] == 101 and page["dropped_before_first"] == 100, page["dropped_before_first"]

        # Level filter uses real data + localized labels.
        # The page mirrors the backend ring: only the newest ring_max=3000 records stay shown.
        exp_counts = Counter(levels[-3000:])
        assert sum(exp_counts.values()) == 3000
        for lv in ("all", "info", "ok", "warn", "err"):
            expected = sum(exp_counts.values()) if lv == "all" else exp_counts.get(lv, 0)
            assert js(w, f"document.getElementById('cnt-{lv}').textContent") == str(expected), lv
        js(w, "document.querySelector('.chip[data-level=\"warn\"]').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.filter") == "warn", timeout=4, what="warn filter")
        pump(0.12)
        ds = js_json(w, "Object.assign({}, document.documentElement.dataset)")
        assert ds["visibleCount"] == str(exp_counts["warn"]), (ds["visibleCount"], exp_counts["warn"])
        assert js(w, "Array.from(document.querySelectorAll('#logList .log-row')).every(function(r){return r.dataset.level==='warn';})") is True
        assert js(w, "document.querySelector('.chip[data-level=\"warn\"]').getAttribute('aria-pressed')") == "true"
        assert js(w, "document.querySelector('.chip[data-level=\"all\"]').getAttribute('aria-pressed')") == "false"
        assert js(w, "document.querySelector('#logList .log-level').textContent") == "警告"
        js(w, "document.querySelector('.chip[data-level=\"all\"]').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.filter") == "all", timeout=4, what="all filter")
        pump(0.12)
        assert js(w, "document.documentElement.dataset.visibleCount") == "3000"

        # User scrolls up while stream is live: auto-follow pauses, "back to bottom" appears.
        js(w, "var s=document.getElementById('logScroll'); s.scrollTop=0; s.dispatchEvent(new Event('scroll')); true")
        wait_until(lambda: js(w, "document.getElementById('btnBottom').hidden===false && document.getElementById('liveState').classList.contains('paused')"),
                   timeout=4, what="paused follow state")
        for j in range(10):
            lv = "ok" if j % 2 == 0 else "info"
            levels.append(lv)
            w.log(f"合成上翻期间新日志 {j + 1}", lv)
        pump(0.25)
        wait_until(lambda: js(w, "document.documentElement.dataset.lastSeq") == "3110" and js(w, "document.documentElement.dataset.count") == "3000",
                   timeout=6, what="10 more live records -> ring-bounded view 3000 / seq 3110")
        assert int(js(w, "Math.round(document.getElementById('logScroll').scrollTop)")) == 0
        assert js(w, "document.getElementById('liveState').classList.contains('paused')") is True
        live_txt = js(w, "document.getElementById('liveText').textContent")
        assert live_txt == "已暂停", live_txt
        # Status stays a single short word; the checkbox already labels the control.
        assert js(w, "document.querySelector('.follow-label').textContent") == "自动滚动"
        assert js(w, "document.getElementById('liveState').getAttribute('class')").find("paused") >= 0
        # Jump back to bottom resumes following.
        js(w, "document.getElementById('btnBottom').click(); true")
        wait_until(lambda: js(w, "document.getElementById('btnBottom').hidden===true && document.getElementById('liveState').classList.contains('paused')===false"),
                   timeout=4, what="resume follow")
        assert js(w, "document.documentElement.dataset.count") == "3000"
        assert js(w, "document.documentElement.dataset.lastSeq") == "3110"
        snap = w._web_bridge.get_snapshot()
        assert snap["ring_size"] == 3000 and snap["dropped"] == 110 and snap["next_seq"] == 3111, snap

        # Clear from HTML flows through the real native handler, bumps epoch, seq stays monotonic.
        js(w, "document.getElementById('btnClear').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.count") == "0", timeout=6, what="clear reset")
        pump(0.08)
        ds = js_json(w, "Object.assign({}, document.documentElement.dataset)")
        assert ds["epoch"] == "2" and ds["lastSeq"] == "3110" and ds["visibleCount"] == "0", ds
        assert js(w, "document.getElementById('emptyState').hidden") is False
        assert js(w, "document.getElementById('emptyTitle').textContent") == "暂无日志"
        assert js(w, "document.getElementById('emptyHint').hidden") is False
        assert js(w, "document.getElementById('emptyHint').textContent") == "任务开始后显示。"
        assert js(w, "document.getElementById('emptyAction').hidden") is True
        # The subtitle, retention caption and privacy footer were removed, not hidden behind old copy.
        assert js(w, "document.querySelector('.subtitle') === null") is True
        assert js(w, "document.getElementById('limitText') === null && document.querySelector('.privacy') === null") is True
        assert js(w, "document.querySelector('h1').textContent") == "运行日志"
        assert js(w, "document.title") == "运行日志 · Silver Palace"
        assert js(w, "document.querySelectorAll('.log-foot > *').length") == 3, "footer keeps only live state, divider and counts"
        assert js(w, "document.getElementById('logList').childElementCount") == 0
        assert len(w._log_buf) == 0 and w.console.toPlainText() == ""
        assert w._web_bridge.get_snapshot()["ring_size"] == 0
        toast = js(w, "document.getElementById('toast').textContent")
        assert toast == "已清空", toast

        # New logs after clear continue from seq 3111 and render again.
        w.log("清空后的新日志", "ok")
        levels = ["ok"]
        wait_until(lambda: js(w, "document.documentElement.dataset.count") == "1", timeout=5, what="post-clear log")
        ds = js_json(w, "Object.assign({}, document.documentElement.dataset)")
        assert ds["lastSeq"] == "3111" and ds["epoch"] == "2", ds
        assert js(w, "document.querySelector('#logList .log-msg').textContent") == "清空后的新日志"
        assert js(w, "document.getElementById('emptyState').hidden") is True

        # Filter with zero matches shows the filter-specific empty state + "view all" action.
        js(w, "document.querySelector('.chip[data-level=\"err\"]').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.filter") == "err", timeout=4, what="err filter")
        pump(0.1)
        assert js(w, "document.documentElement.dataset.visibleCount") == "0"
        assert js(w, "document.getElementById('emptyState').hidden") is False
        assert js(w, "document.getElementById('emptyTitle').textContent") == "当前筛选下无日志"
        assert js(w, "document.getElementById('emptyHint').hidden") is True and js(w, "document.getElementById('emptyHint').textContent") == "", "filter empty state relies on the action button, not a second explanation"
        assert js(w, "document.getElementById('emptyAction').hidden") is False
        assert js(w, "document.getElementById('emptyAction').textContent") == "查看全部"
        js(w, "document.getElementById('emptyAction').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.filter") == "all" and js(w, "document.getElementById('emptyState').hidden") is True,
                   timeout=4, what="view-all action resets filter")
        pump(0.1)
        assert js(w, "document.documentElement.dataset.visibleCount") == "1"

        # Export uses the native QFileDialog/export_log implementation, patched to a temp file.
        export_path = os.path.join(TMP.name, "logs_export.txt")
        with mock.patch.object(qt_app.QFileDialog, "getSaveFileName", return_value=(export_path, "Text (*.txt)")):
            js(w, "document.getElementById('btnExport').click(); true")
            wait_until(lambda: os.path.exists(export_path) and os.path.getsize(export_path) > 0, timeout=8, what="exported log file")
            pump(0.25)
        exported = open(export_path, encoding="utf-8").read()
        assert "清空后的新日志" in exported and exported.startswith("[") and " [ok] " in exported, exported[:200]
        # exported success log now arrives as a second web record
        wait_until(lambda: js(w, "document.documentElement.dataset.count") == "2", timeout=5, what="export success log arrived")
        assert js(w, "document.getElementById('toast').textContent") == "已导出", js(w, "document.getElementById('toast').textContent")

        # Open log folder delegates to the existing handler, patched so no Explorer window opens.
        calls = []
        with mock.patch.object(qt_app.os, "startfile", side_effect=lambda p: calls.append(p)):
            js(w, "document.getElementById('btnOpenDir').click(); true")
            wait_until(lambda: len(calls) == 1, timeout=5, what="open log dir call")
            pump(0.15)
        assert os.path.normcase(calls[0]) == os.path.normcase(os.path.join(ROOT, "logs")), calls

        # Non-csp / non-whitelisted navigation is denied without leaving the page.
        host = w.web_host
        before_url = host.url()
        host.view.load(QUrl("https://example.invalid/not-allowed"))
        pump(0.5)
        assert host.url() == before_url, (host.url(), before_url)
        assert host.interceptor.blocked or host.page.blocked_navigations, (host.interceptor.blocked, host.page.blocked_navigations)
        host.view.load(QUrl("csp://app/../config.json"))
        pump(0.4)
        assert host.url() == before_url
        assert all(s["path"] in {"logs.html", "logs.css", "logs.js", "csp_bridge.js", "qwebchannel.js", "backdrop.css", "backdrop.js", "csp_theme.css", "csp_theme.js", "csp_theme_light_logs.css"} for s in host.handler.served)
        assert host.interceptor.blocked or host.page.blocked_navigations, "remote navigation must be blocked by interceptor or navigation whitelist"
        assert js(w, "document.documentElement.dataset.ready") == "1", "page should still be alive after blocked navigation"
    finally:
        close_window(w)
    print("PASS web logs: replay/ring-bounded rows/live batching/filter/follow/clear/export/open-dir/whitelist/XSS")


def test_web_logs_i18n_en(APP):
    os.environ["SP_UI_LANG"] = "en"
    i18n.set_language("en")
    w = new_window()
    try:
        assert w.windowTitle() == "Convenient Silver Palace · Daily Assistant", w.windowTitle()
        w.log("English synthetic log entry", "ok")
        w.goto(4)
        wait_web_ready(w)
        assert js(w, "document.documentElement.lang") == "en"
        assert js(w, "document.documentElement.dataset.language") == "en"
        vals = js_json(w, "Array.from(document.querySelectorAll('[data-i18n]')).map(function(n){return [n.dataset.i18n,n.textContent];})")
        table = {k: v for k, v in vals}
        assert table["运行日志"] == "Run log", table
        assert table["打开日志目录"] == "Open log folder"
        assert table["导出日志…"] == "Export logs…"
        assert table["清空"] == "Clear"
        assert table["自动滚动"] == "Auto-scroll"
        assert table["消息"] == "Message" and table["级别"] == "Level" and table["时间"] == "Time"
        assert table["回到底部"] == "Back to bottom"
        assert table["全部"] == "All" and table["信息"] == "Info" and table["成功"] == "Success"
        assert table["警告"] == "Warning" and table["错误"] == "Error"
        # Removed chrome must not come back through the dictionary or DOM.
        assert "运行日志 · 实时流" not in table and "只写入本机 logs\\ 目录，不上传网络" not in table
        assert js(w, "document.querySelector('.subtitle') === null && document.getElementById('limitText') === null && document.querySelector('.privacy') === null") is True
        assert js(w, "document.title") == "Run log · Silver Palace", js(w, "document.title")
        # Accessibility labels are localised as soon as the page is shown.
        assert js(w, "document.querySelector('.filters').getAttribute('aria-label')") == "Filter by log level"
        assert js(w, "document.getElementById('logScroll').getAttribute('aria-label')") == "Log content"
        import re
        leftovers = [k for k, v in table.items() if re.search(r"[\u4e00-\u9fff]", v)]
        assert not leftovers, leftovers
        assert js(w, "document.getElementById('liveText').textContent") == "Following"
        # welcome line + our entry = 2 records
        assert js(w, "document.getElementById('countsText').textContent") == "Showing 2 / 2 entries", js(w, "document.getElementById('countsText').textContent")
        assert js(w, "document.querySelector('#logList .log-row:last-child .log-level').textContent") == "Success"
        assert js(w, "document.getElementById('pillText').textContent") == "Connected"
        # Empty state becomes visible only when needed; it must be fully English then.
        js(w, "document.querySelector('.chip[data-level=\"err\"]').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.filter") == "err", timeout=4, what="en err filter")
        pump(0.15)
        assert js(w, "document.getElementById('emptyState').hidden") is False
        assert js(w, "document.getElementById('emptyTitle').textContent") == "No logs in this filter", js(w, "document.getElementById('emptyTitle').textContent")
        assert js(w, "document.getElementById('emptyHint').hidden") is True and js(w, "document.getElementById('emptyHint').textContent") == ""
        assert js(w, "document.getElementById('emptyAction').textContent") == "View all"
        assert js(w, "document.getElementById('emptyAction').hidden") is False
        assert js(w, "document.getElementById('countsText').textContent") == "Showing 0 / 2 entries"
        js(w, "document.getElementById('emptyAction').click(); true")
        wait_until(lambda: js(w, "document.documentElement.dataset.filter") == "all" and js(w, "document.getElementById('emptyState').hidden") is True,
                   timeout=4, what="en view-all action")
        pump(0.1)
        snap = w._web_bridge.get_snapshot()
        assert snap["language"] == "en" and snap["labels"]["消息"] == "Message"
    finally:
        close_window(w)
        i18n.set_language("zh")
        os.environ["SP_UI_LANG"] = "zh"
    print("PASS web logs English i18n labels")


def main():
    test_default_off_keeps_native(APP)
    test_web_logs_flow(APP)
    test_web_logs_i18n_en(APP)
    APP.quit()
    print("test_web_logs_offline OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
