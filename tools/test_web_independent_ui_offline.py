"""Playwright UI tests for the Independent Tasks page with a fake QWebChannel backend.

The real production files (independent.html/.css/.js/_bridge.js) are served from
a loopback-only test server to a headless local Chrome.  ``qwebchannel.js`` is
replaced at the network layer with a tiny fake channel; every backend response is
synthetic and driven inside the browser.  No QtWebEngine, CSP production host,
game, config file or task service is touched.

Run with a Python that has Playwright + local Chrome (D:\Python312 here):
    python tools/test_web_independent_ui_offline.py
"""
from __future__ import annotations

import copy
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WEB = os.path.join(ROOT, "web")

try:
    from playwright.sync_api import sync_playwright
except Exception as exc:  # pragma: no cover
    print("SKIP: playwright is not installed in this interpreter:", exc)
    sys.exit(0)

from sc import i18n  # noqa: E402
from gui.web_independent_bridge import ACTIONS, SINGLE_IDS, TOOL_IDS, UI_LABELS, tr  # noqa: E402


# --------------------------------------------------------------------------- fixtures
def _labels(lang):
    i18n.set_language(lang)
    try:
        return {k: tr(k) for k in UI_LABELS}
    finally:
        i18n.set_language("zh")


ZH = _labels("zh")
EN = _labels("en")

CAPTIONS_ZH = {
    "auto.stamina": "日常筹备·实战锻炼·一阶 ×1：完成 1 轮并领奖，精力 -30",
    "auto.vine": "大厅切换为 红蔷薇 并完成 1 局红藤秘弈并领奖 1 次",
    "auto.coffee": "完成 1 局咖啡工坊并领奖 1 次",
    "gift": "送出 1 份礼物；角色今日可接受次数应减少",
    "reward.estate": "领取地产定时收益（「当前可领取」应消失）；协助报告页按「一键协助」并确认出现「协助开始」返回地产（协助总览倒计时中不召回、不放弃奖励）",
    "reward.roaming": "F2 城中漫游：领取已完成任务与活跃档位礼包",
    "hotel": "摩登时代·自动难度·每次 1 间 ×1 次；结算后每周积分应增加（周上限 3000）",
}
CAPTIONS_EN = {
    "auto.stamina": "Daily Prep · Combat Training · Tier I ×1: 1 run with reward, stamina -30",
    "auto.vine": "Switch the hall to Rosalind and win 1 Scarlet Gambit match with 1 claim",
    "auto.coffee": "Run one Coffee House session and claim once",
    "gift": "Send 1 gift; the character's remaining daily gifts should decrease",
    "reward.estate": "Claim timed property income; only after assists finish",
    "reward.roaming": "F2 City Roaming: claim finished tasks and activity rewards",
    "hotel": "Modern Era · Auto difficulty · 1 room ×1 run; stop at 3000 weekly points",
}


def route_dto(rid="mistletoe_bridgehead", *, selected=True, recorded=True, lang="zh", evil=None, long=None):
    i18n.set_language("en" if lang == "en" else "zh")
    try:
        if rid == "draft_roof":
            name = tr("可回收白砂 · 屋顶线") if lang == "en" else "可回收白砂 · 屋顶线"
            d = {"id": rid, "name": "Rooftop draft line" if lang == "en" else "屋顶白砂草稿",
                 "material": "Recyclable White Sand" if lang == "en" else "可回收白砂",
                 "region": "South Church Quarter" if lang == "en" else "教堂南区",
                 "summary": "Site-data draft · 4 candidate points · not recorded yet" if lang == "en" else "站点数据草稿 · 4 个候选点 · 尚未实机录制",
                 "recorded": False, "selected": False, "enabled": False, "reason": "draft",
                 "reason_text": tr("站点数据草稿：还需要在游戏中录制一次才能运行。")}
            return d
        name = "Golden Mistletoe · Bridgehead" if lang == "en" else "金枝槲寄生 · 桥前区"
        mat = "Golden Mistletoe" if lang == "en" else "金枝槲寄生"
        region = "Bridgehead" if lang == "en" else "桥前区"
        summary = ("3 pickups · 9 waypoints · teleport TP0202 · picked live; replay retest pending" if lang == "en"
                   else "3 次拾取 · 9 个路径点 · 传送 TP0202 · 已实机采集 · 自动回放待复测")
    finally:
        i18n.set_language("zh")
    if evil:
        name, mat, summary = evil
    if long:
        name = long
        summary = long
    return {"id": rid, "name": name, "material": mat, "region": region, "summary": summary,
            "recorded": bool(recorded), "selected": bool(recorded and selected), "enabled": True,
            "reason": None, "reason_text": ""}


def actions_dto(*, lang="zh", selected=True, running=None, enabled=True, captions=None, gather_reason=None, play_reason=None,
                teleport_reason=None, long_caption=None):
    i18n.set_language("en" if lang == "en" else "zh")
    caps = CAPTIONS_EN if lang == "en" else CAPTIONS_ZH
    try:
        out = {}
        for aid, meta in ACTIONS.items():
            caption = meta["caption"]
            if meta["group"] == "single":
                caption = (captions or caps).get(aid, meta["caption"])
                if long_caption and aid == "auto.stamina":
                    caption = long_caption
            label = tr(meta["label"])
            title = tr(meta["title"])
            en = bool(enabled) and running is None
            reason = None
            reason_text = ""
            if running is not None:
                en = False
                reason = "busy_self"
                reason_text = tr("任务正在运行，请先等待或停止当前任务。")
            elif aid == "gather" and not selected:
                en = False
                reason = "no_routes"
                reason_text = tr("先在上方勾选至少一条已录制的路线。")
            elif aid == "play" or aid == "teleport":
                pass
            if aid == "gather" and running is None and gather_reason:
                en = False
                reason, reason_text = gather_reason
            out[aid] = {"id": aid, "group": meta["group"], "label": label, "title": title,
                        "caption": tr(caption) if caption in ("退回游戏世界", "返回标题主菜单", "保存当前画面", "识别画面文字", "识别当前画面文字并写入日志", "F9 结束 · 最长 15 分钟", "回放最近录制 · 需确认", "回放最近一次录制 · 需确认", "按思维图钉地点名快速移动") else caption,
                        "icon": meta["icon"], "admin": meta["admin"], "confirm": meta["confirm"],
                        "enabled": en, "reason": reason, "reason_text": reason_text,
                        "running": bool(running == aid)}
        return out
    finally:
        i18n.set_language("zh")


def job_dto(action="gather", title="采集路线", phase="running", elapsed_ms=1200, detail="正在运行采集路线…",
            trail=None, progress=None, status=None, summary="", result=None, error=None, job_id=1, started_at="14:32:05",
            finished_at=""):
    return {"id": job_id, "action_id": action, "title": title, "group": ACTIONS.get(action, {}).get("group", "tool"),
            "phase": phase, "status": status, "started_at": started_at, "elapsed_ms": elapsed_ms,
            "progress": progress or {"mode": "indeterminate", "done": 0, "total": 0, "percent": None},
            "detail": detail, "trail": list(trail or []), "summary": summary, "finished_at": finished_at,
            "result": result, "error": error}


def make_state(*, language="zh", selected=True, routes=None, captions=None, job=None, phase="idle", seq=0,
               context=None, gate_notice="", enabled=True, running=None, status_actions=True, long_caption=None,
               long_route=None, evil=None):
    labels = EN if language == "en" else ZH
    if routes is None:
        routes = [route_dto("mistletoe_bridgehead", selected=selected, lang=language, long=long_route, evil=evil)]
    actions = actions_dto(lang=language, selected=selected, running=running, enabled=enabled, captions=captions,
                          long_caption=long_caption)
    ctx = {"admin": True, "busy": bool(job and job["phase"] in ("running", "stopping")), "busy_other": False,
           "game": True, "recording": {"available": True, "name": "route_20261226_143220.json", "events": 128},
           "routes_total": len(routes), "routes_selected": sum(1 for r in routes if r.get("selected")),
           "single_ready": sum(1 for k in SINGLE_IDS if actions[k]["enabled"])}
    if context:
        ctx.update(context)
    job_phase = job.get("phase") if isinstance(job, dict) else None
    if job_phase in ("running", "stopping") or ctx.get("busy"):
        for r in routes:
            if r.get("recorded"):
                r["enabled"] = False
                r["reason"] = "busy_self" if job_phase in ("running", "stopping") else "busy_other"
                r["reason_text"] = tr("任务运行中，暂不能修改路线选择。") if r["reason"] == "busy_self" else tr("其他任务正在运行，独立任务暂时不可用。")
    return {"ok": True, "seq": seq, "version": "v1.4.2", "language": "en" if language == "en" else "zh",
            "labels": labels, "phase": phase, "job": job, "routes": routes, "actions": actions,
            "context": ctx, "gate_notice": gate_notice}


def running_state(action="gather", title="采集路线", elapsed_ms=1200, detail="正在运行采集路线…", trail=None,
                  progress=None, seq=1, language="zh", selected=True, long_caption=None):
    job = job_dto(action=action, title=title, phase="running", elapsed_ms=elapsed_ms, detail=detail, trail=trail,
                  progress=progress)
    return make_state(language=language, selected=selected, job=job, phase="running", seq=seq, running=action,
                      long_caption=long_caption)


def finished_state(action="gather", title="采集路线", status="ok", summary="任务完成", elapsed_ms=47600, result=None,
                   error=None, seq=2, language="zh", selected=True, long_caption=None, long_route=None, evil=None,
                   detail="", trail=None):
    job = job_dto(action=action, title=title, phase="finished", elapsed_ms=elapsed_ms, status=status, summary=summary,
                  result=result, error=error, finished_at="14:33:10", detail=detail, trail=trail)
    return make_state(language=language, selected=selected, job=job, phase="finished", seq=seq, running=None,
                      long_caption=long_caption, long_route=long_route, evil=evil)


# --------------------------------------------------------------------------- fake QWebChannel (browser side)
FAKE_QWEBCHANNEL_JS = """
window.QWebChannel = function (transport, cb) {
  setTimeout(function () { cb({ objects: { cspIndependent: window.__fakeRaw } }); }, 4);
};
"""

FAKE_BACKEND_JS = r"""
(function () {
  function FakeSignal() { this.cbs = []; }
  FakeSignal.prototype.connect = function (cb) { if (typeof cb === 'function') this.cbs.push(cb); };
  FakeSignal.prototype.emit = function (v) { this.cbs.slice().forEach(function (cb) { try { cb(v); } catch (e) {} }); };
  function FakeRaw() {
    this.deleteLater = function () { window.__deleteLaterCalled = true; };
    this.state_changed = new FakeSignal();
    this.calls = [];
    this.delay = 0;
    this.snapshot = JSON.parse(JSON.stringify(window.__INITIAL_SNAPSHOT || {}));
    this.onAction = null; this.onSetRoute = null; this.onStop = null; this.onCancel = null;
    this.holdSnapshot = false;
  }
  FakeRaw.prototype.get_snapshot = function (cb) {
    this.calls.push(['get_snapshot']);
    var self = this;
    if (this.holdSnapshot) { this.heldSnapshotCb = cb; return; }
    var snap = JSON.parse(JSON.stringify(this.snapshot));
    setTimeout(function () { cb(snap); }, this.delay);
  };
  FakeRaw.prototype.set_route = function (id, sel, cb) {
    this.calls.push(['set_route', id, sel]);
    if (this.onSetRoute) { this.onSetRoute(id, sel, cb, this); return; }
    setTimeout(function () { cb({ ok: true, state: null }); }, 0);
  };
  FakeRaw.prototype.request_action = function (action, payload, token, cb) {
    this.calls.push(['request_action', action, JSON.parse(JSON.stringify(payload || {})), token || '']);
    if (this.onAction) { this.onAction(action, payload || {}, token || '', cb, this); return; }
    setTimeout(function () { cb({ ok: false, error: { code: 'invalid_action', message: '未知的操作。' } }); }, 0);
  };
  FakeRaw.prototype.stop_action = function (cb) {
    this.calls.push(['stop_action']);
    if (this.onStop) { this.onStop(cb, this); return; }
    setTimeout(function () { cb({ ok: true, already: true, stopping: false, state: null }); }, 0);
  };
  FakeRaw.prototype.cancel_confirm = function (token, cb) {
    this.calls.push(['cancel_confirm', token]);
    if (this.onCancel) { this.onCancel(token, cb, this); return; }
    setTimeout(function () { cb({ ok: true }); }, 0);
  };
  window.__fakeRaw = new FakeRaw();
  window.qt = { webChannelTransport: { tag: 'fake-transport' } };
})();
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass


class Harness:
    def __init__(self):
        handler = functools.partial(QuietHandler, directory=WEB)
        self.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d/independent.html" % self.port
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(channel="chrome", headless=True)

    def close(self):
        try:
            self.browser.close()
        finally:
            self.pw.stop()
            self.httpd.shutdown()
            self.httpd.server_close()

    def new_page(self, snapshot=None, *, reduced_motion=None, offline=False, width=1440, height=900, snapshot_fail=None,
                 viewport=None, dpr=1):
        ctx = self.browser.new_context(viewport=viewport or {"width": width, "height": height}, reduced_motion=reduced_motion,
                                       device_scale_factor=dpr, locale="zh-CN")
        state = {"external": [], "requests": []}

        def router(route, request):
            url = request.url
            state["requests"].append(url)
            if url.endswith("/qwebchannel.js"):
                route.fulfill(status=200, content_type="application/javascript; charset=utf-8", body=FAKE_QWEBCHANNEL_JS)
                return
            if url.startswith("http://127.0.0.1:%d/" % self.port):
                route.continue_()
                return
            state["external"].append(url)
            route.abort()

        ctx.route("**/*", router)
        page = ctx.new_page()
        errors = []
        warnings = []
        page.on("console", lambda msg: (errors if msg.type == "error" else warnings if msg.type == "warning" else []).append(msg.text))
        page.on("pageerror", lambda exc: errors.append("PAGEERROR " + str(exc)))
        if not offline:
            if snapshot is not None:
                page.add_init_script("window.__INITIAL_SNAPSHOT = %s;" % json.dumps(snapshot, ensure_ascii=True))
            if snapshot_fail is not None:
                # get_snapshot never calls back (simulates a hung backend) for the boot-time timeout path.
                page.add_init_script("window.__SNAPSHOT_FAIL = %s;" % json.dumps(snapshot_fail, ensure_ascii=True))
            page.add_init_script(FAKE_BACKEND_JS)
        page.goto(self.url, wait_until="load")
        return page, ctx, errors, warnings, state


H = None


def emit(page, view):
    page.evaluate("(v) => { window.__fakeRaw.state_changed.emit(v); window.__fakeRaw.snapshot = v; }", view)


def wait_page(page, expr, timeout=6000):
    # Poll with CDP Runtime.evaluate; Playwright wait_for_function strings rely on eval, which strict CSP rightly blocks.
    end = time.time() + timeout / 1000.0
    last = None
    while time.time() < end:
        try:
            if page.evaluate(expr):
                return True
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.015)
    raise AssertionError("timeout waiting for: %s (%r)" % (expr[:120], last))


def ready(page, timeout=6000):
    wait_page(page, "document.documentElement.dataset.ready === '1'", timeout)


def no_errors(errors, page):
    assert not errors, "console/page errors: %r" % errors[:6]


def toast_text(page):
    page.wait_for_selector("#toast:not([hidden])", timeout=3000)
    return page.inner_text("#toast")


def hide_toast(page):
    page.evaluate("document.getElementById('toast').hidden = true")


def overflow_report(page):
    return page.evaluate("""() => {
      var de = document.documentElement, w = window.innerWidth;
      var bad = [];
      var all = document.querySelectorAll('body *');
      for (var i = 0; i < all.length; i++) {
        var el = all[i];
        if (el.closest('.icon-sprite') || el.closest('dialog:not([open])') || el.classList.contains('skip-link')) continue;
        var r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        var cs = getComputedStyle(el);
        if (cs.visibility === 'hidden' || cs.display === 'none') continue;
        if (r.right > w + 0.6 || r.left < -0.6) { bad.push({tag: el.tagName, cls: String(el.className).slice(0,60), left: r.left, right: r.right}); if (bad.length > 8) break; }
      }
      return {innerWidth: w, docScrollWidth: de.scrollWidth, bodyScrollWidth: document.body.scrollWidth,
              horizontalOverflow: de.scrollWidth > w + 1 || document.body.scrollWidth > w + 1, offenders: bad};
    }""")


# =========================================================================== tests
def test_static_csp_and_source_hygiene():
    html = open(os.path.join(WEB, "independent.html"), encoding="utf-8").read()
    css = open(os.path.join(WEB, "independent.css"), encoding="utf-8").read()
    js = open(os.path.join(WEB, "independent.js"), encoding="utf-8").read()
    br = open(os.path.join(WEB, "independent_bridge.js"), encoding="utf-8").read()
    assert 'http-equiv="Content-Security-Policy"' in html
    assert "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'" in html
    assert "unsafe-inline" not in html and "unsafe-eval" not in html and "unsafe-inline" not in css
    # no inline script / style / event handlers
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, flags=re.S | re.I):
        assert "src=" in m.group(1) and not m.group(2).strip(), m.group(0)[:80]
        src = re.search(r'src="([^"]+)"', m.group(1)).group(1)
        assert not re.match(r"^(https?:)?//", src) and ".." not in src and not src.startswith("/"), src
    assert not re.search(r"\sstyle\s*=", html, flags=re.I), "inline style attribute found in HTML"
    assert not re.search(r"<style[\s>]", html, flags=re.I)
    assert not re.search(r"\son[a-z]+\s*=", html, flags=re.I), "inline event handler found"
    assert not re.search(r"https?://", html, flags=re.I)
    for href in re.findall(r'(?:href|src)="([^"]+)"', html):
        assert not href.startswith("//") and not re.match(r"^[a-z]+:", href, flags=re.I), href
    # CSS: no remote assets, imports, or inline style injection APIs
    assert not re.search(r"@import|url\s*\(", css, flags=re.I), "CSS must not load url()/@import resources"
    assert not re.search(r"https?://", css, flags=re.I)
    # JS: no HTML injection sinks / eval / remote URLs
    for name, src in (("independent.js", js), ("independent_bridge.js", br)):
        assert not re.search(r"https?://", src, flags=re.I), name
        for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                       "setAttribute('style'", 'setAttribute("style"', "srcdoc"):
            assert banned not in src, (name, banned)
    assert "textContent" in js
    # HTML parses inline SVG symbols only from its own document (no remote namespaces).
    assert "xmlns=" not in html
    no_errors([], None)
    print("  static CSP/source hygiene ok")


def test_boot_idle_render_and_a11y():
    page, ctx, errors, warnings, net = H.new_page(make_state(selected=True, seq=0))
    try:
        ready(page)
        assert page.evaluate("document.documentElement.dataset.boot") == "ready"
        assert page.evaluate("window.__fakeRaw.calls[0][0]") == "get_snapshot"
        assert page.evaluate("typeof window.__fakeRaw.deleteLater") == "undefined", "deleteLater was not removed by facade"
        assert page.title() == "独立任务 · Silver Palace"
        assert page.locator(".route-row").count() == 1
        assert page.locator(".single-tile").count() == 6
        assert page.locator(".tool-btn").count() == 6
        assert page.locator(".route-input").is_checked()
        assert page.locator("#btnGather").is_enabled()
        assert page.locator("#btnTeleport").is_enabled()
        assert page.inner_text("#statePillText") == "空闲"
        assert page.inner_text("#jobPillText") == "空闲"
        assert page.inner_text("#envAdminValue") == "已授权"
        assert page.inner_text("#envGameValue") == "已连接"
        assert "等待选择任务" in page.inner_text("#consoleBody")
        console = page.inner_text("#consoleBody")
        assert "1 / 1" in console.replace("\n", " ") and "6" in console
        assert page.inner_text("#routeMeta") == "1 条预设"
        assert page.inner_text("#singleMeta") == "6 项"
        assert page.inner_text("#gatherHint") == "", "ready route state relies on the checked preset + button, no editorial hint"
        # Round-2 copy reduction: decorative/duplicated prose is gone, the single operational caveat stays.
        assert page.locator(".subtitle").count() == 0 and page.locator(".research").count() == 0
        assert page.locator(".console-foot").count() == 0 and page.locator(".tools-sub").count() == 0
        assert page.locator(".notes, #notes-title").count() == 0 and "NOTES" not in page.inner_text("body") and "运行约定" not in page.inner_text("body")
        assert page.locator(".routes-panel .section-sub").count() == 0
        assert page.locator(".single-panel .section-sub").inner_text() == "不启动游戏、不收尾；红藤/咖啡次数在本页对应设置，其余沿用每日任务页参数。"
        assert "本地优先" not in page.inner_text("body") and "只保存在这台电脑" not in page.inner_text("body")
        idle_body = page.inner_text("#consoleBody")
        assert "等待选择任务" in idle_body and "在上方选择路线或单项" not in idle_body
        assert page.locator(".idle-desc").count() == 0, "normal idle console shows only its title + facts"
        tile = page.locator('.single-tile[data-action="auto.vine"]')
        assert "运行红藤秘弈" in tile.inner_text() and "大厅切换为 红蔷薇" in tile.inner_text()
        # Layout: fits 1440×900 without page scroll or horizontal overflow.
        rep = overflow_report(page)
        assert not rep["horizontalOverflow"] and not rep["offenders"], rep
        assert page.evaluate("document.documentElement.scrollHeight") == 900
        # Accessibility basics: semantic buttons, one h1, labelled input, native dialog, live regions.
        assert page.locator("h1").count() == 1
        assert page.locator("main#main").count() == 1
        assert page.evaluate("Array.from(document.querySelectorAll('button')).every(b => ((b.textContent || '').trim() || b.getAttribute('aria-label') || '').trim().length > 0)") is True
        assert page.evaluate("document.getElementById('pinInput').labels.length === 1 && document.getElementById('pinInput').labels[0].getAttribute('for') === 'pinInput'") is True
        assert page.evaluate("document.getElementById('confirmDialog').tagName === 'DIALOG' && document.getElementById('confirmDialog').getAttribute('aria-labelledby') === 'dlgTitle'") is True
        assert page.locator("#statePill").get_attribute("role") == "status"
        assert page.locator("#statePill").get_attribute("aria-live") == "polite"
        assert page.locator("#consoleBody").get_attribute("aria-live") == "polite"
        assert page.locator("#toast").get_attribute("role") == "status"
        # Keyboard focus: first Tab reaches the skip link, later Tab lands on the route checkbox with visible ring.
        page.keyboard.press("Tab")
        assert "skip-link" in page.evaluate("document.activeElement.className")
        found = False
        for _ in range(14):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement.classList.contains('route-input')"):
                found = True
                break
        assert found, "route checkbox is not keyboard reachable"
        ring = page.evaluate("(() => { var s = getComputedStyle(document.querySelector('.route-box')); return [s.outlineStyle, s.outlineWidth]; })()")
        assert ring[0] == "solid" and ring[1] in ("2px",), ring
        # No external network requests were made by the page (only loopback static files + fake channel).
        assert not net["external"], net["external"]
        assert all(u.startswith("http://127.0.0.1:%d/" % H.port) for u in net["requests"]), net["requests"]
        no_errors(errors, page)
        print("  boot/idle/a11y ok")
    finally:
        ctx.close()


def test_route_toggle_success_lock_and_failure_revert():
    page, ctx, errors, warnings, net = H.new_page(make_state(selected=True))
    try:
        ready(page)
        page.evaluate("""() => {
          window.__routeCalls = [];
          window.__fakeRaw.onSetRoute = function (id, sel, cb, raw) {
            window.__routeCalls.push([id, sel]);
            if (window.__holdRoute) { window.__heldRouteCb = function () { cb(window.__pendingRouteResp); }; if (window.__dropRoute) return; }
            var next = JSON.parse(JSON.stringify(raw.snapshot));
            next.seq += 1; next.routes[0].selected = sel;
            next.context.routes_selected = sel ? 1 : 0;
            next.actions.gather.enabled = sel;
            next.actions.gather.reason = sel ? null : 'no_routes';
            next.actions.gather.reason_text = sel ? '' : '先在上方勾选至少一条已录制的路线。';
            raw.snapshot = next;
            raw.state_changed.emit(JSON.parse(JSON.stringify(next)));
            cb({ ok: true, state: JSON.parse(JSON.stringify(next)) });
          };
        }""")
        page.locator(".route-row").click()
        wait_page(page, "window.__routeCalls.length === 1 && document.querySelector('.route-input').checked === false && !document.querySelector('.route-input').disabled")
        assert page.evaluate("window.__routeCalls[0]") == ["mistletoe_bridgehead", False]
        assert page.locator(".route-row").get_attribute("data-selected") == "false"
        assert not page.locator("#btnGather").is_enabled()
        assert page.inner_text("#gatherHint") == "先在上方勾选至少一条可运行的路线。"
        assert page.locator(".route-input").is_enabled()
        # Failure path: the optimistic tick must snap back to the persisted state and explain why.
        page.evaluate("""() => {
          window.__routeFailNext = true;
          var base = window.__fakeRaw.onSetRoute;
          window.__fakeRaw.onSetRoute = function (id, sel, cb, raw) {
            window.__routeCalls.push([id, sel]);
            if (window.__routeFailNext) {
              window.__routeFailNext = false;
              setTimeout(function () { cb({ ok: false, error: { code: 'save_failed', message: '保存路线选择失败，请检查 config.json 是否可写。' }, state: JSON.parse(JSON.stringify(raw.snapshot)) }); }, 10);
              return;
            }
            base(id, sel, cb, raw);
          };
        }""")
        page.locator(".route-row").click()  # optimistic checked=true while pending
        assert page.locator(".route-input").is_checked()
        wait_page(page, "window.__routeCalls.length === 2")
        wait_page(page, "document.querySelector('.route-input').checked === false && !document.querySelector('.route-input').disabled")
        assert page.evaluate("window.__routeCalls[1]") == ["mistletoe_bridgehead", True]
        msg = toast_text(page)
        assert msg == "保存路线选择失败，请检查 config.json 是否可写。", msg
        assert page.inner_text("#gatherHint") == "先在上方勾选至少一条可运行的路线。"
        assert page.locator(".route-input").is_enabled()
        # No duplicate request while a toggle is in flight (checkbox is locked during the round-trip).
        hide_toast(page)
        page.evaluate("""() => {
          window.__routeCalls = []; window.__holdRoute = true; window.__pendingRouteResp = {ok: true, state: null};
          window.__fakeRaw.onSetRoute = function (id, sel, cb, raw) {
            window.__routeCalls.push([id, sel]);
            window.__heldRouteCb = function () { cb(JSON.parse(JSON.stringify(raw.snapshot))); };
          };
        }""")
        page.locator(".route-row").click()
        assert page.locator(".route-input").is_disabled()
        # A second activation attempt while locked must be ignored (use a DOM click so Playwright does not auto-wait for enabled).
        page.evaluate("document.querySelector('.route-row').click()")
        page.evaluate("document.querySelector('.route-input').click()")
        assert page.evaluate("window.__routeCalls.length") == 1
        assert page.locator(".route-input").is_disabled()
        page.evaluate("window.__heldRouteCb()")
        wait_page(page, "!document.querySelector('.route-input').disabled")
        no_errors(errors, page)
        print("  route toggle/failure-revert/lock ok")
    finally:
        ctx.close()


def test_action_click_double_guard_running_stop_lifecycle():
    idle = make_state(selected=True)
    page, ctx, errors, warnings, net = H.new_page(idle)
    try:
        ready(page)
        page.evaluate("""() => {
          window.__actionCalls = [];
          window.__fakeRaw.onAction = function (action, payload, token, cb, raw) {
            window.__actionCalls.push([action, payload, token]);
            window.__heldActionCb = cb;
          };
        }""")
        page.locator('.single-tile[data-action="auto.vine"]').click()
        wait_page(page, "window.__actionCalls.length === 1")
        # A second click while the first request is in flight must not fire another command.
        page.evaluate("document.querySelector('.single-tile[data-action=\\'auto.vine\\']').click()")
        page.evaluate("document.querySelector('.single-tile[data-action=\\'hotel\\']').click()")
        assert page.evaluate("window.__actionCalls.length") == 1
        assert page.evaluate("document.querySelector('.single-tile[data-action=\\'auto.vine\\']').disabled") is True
        assert page.evaluate("document.querySelector('.single-tile[data-action=\\'auto.vine\\']').getAttribute('aria-busy')") == "true"
        assert page.evaluate("window.__actionCalls[0]") == ["auto.vine", {}, ""]
        # Release with a genuine running DTO pushed through the state signal.
        run1 = running_state("auto.vine", "红藤秘弈", elapsed_ms=1000, detail="正在执行：红藤秘弈（1/1）", seq=1)
        page.evaluate("(s) => { window.__fakeRaw.snapshot = s; window.__heldActionCb({ok: true, job_id: 1, state: s}); window.__fakeRaw.state_changed.emit(JSON.parse(JSON.stringify(s))); }", run1)
        wait_page(page, "document.getElementById('statePillText').textContent === '运行中'")
        assert page.inner_text("#jobPillText") == "运行中"
        assert page.locator(".run-title").inner_text() == "红藤秘弈"
        assert page.locator(".run-kicker").inner_text().strip() == "正在运行"
        assert page.evaluate("Array.from(document.querySelectorAll('.single-tile,.tool-btn,#btnGather,#btnTeleport')).every(b => b.disabled)") is True
        assert page.locator(".route-input").is_disabled()
        assert page.evaluate("document.querySelector('.single-tile[data-action=\\'auto.vine\\']').dataset.running") == "true"
        assert page.locator('.single-tile[data-action="auto.vine"] .tile-flag').is_visible()
        assert page.locator(".run-indeterminate").count() == 1
        t1 = page.inner_text("#elapsedTime")
        assert re.match(r"^00:0[1-2]$", t1), t1
        # Elapsed time ticks locally between snapshots.
        time.sleep(1.15)
        t2 = page.inner_text("#elapsedTime")
        assert t2 != t1 and re.match(r"^00:0[2-3]$", t2), (t1, t2)
        # Determinate progress + activity trail.
        pg = {"mode": "determinate", "done": 0, "total": 1, "percent": 0}
        run2 = running_state("auto.vine", "红藤秘弈", elapsed_ms=2100, detail="正在执行：红藤秘弈（1/1）", progress=pg,
                             trail=["正在启动红藤大厅", "进入红藤秘弈", "正在执行：红藤秘弈（1/1）"], seq=2)
        emit(page, run2)
        page.wait_for_selector(".run-progress")
        assert page.evaluate("document.querySelector('.run-progress').value === 0 && document.querySelector('.run-progress').max === 1")
        assert "步骤 0 / 1" in page.inner_text(".run-progress-row")
        assert page.locator(".run-trail-list li").count() == 2
        assert "正在启动红藤大厅" in page.inner_text(".run-trail-list")
        # Stop: immediate, local busy guard, idempotent.
        page.evaluate("""() => {
          window.__stopCalls = 0;
          window.__fakeRaw.onStop = function (cb) { window.__stopCalls += 1; window.__heldStopCb = cb; };
        }""")
        page.locator("#btnStop").click()
        wait_page(page, "window.__stopCalls === 1")
        assert page.locator("#btnStop").is_disabled()
        assert page.locator("#btnStop").get_attribute("aria-busy") == "true"
        page.evaluate("document.getElementById('btnStop').click()")
        assert page.evaluate("window.__stopCalls") == 1
        stopping = running_state("auto.vine", "红藤秘弈", elapsed_ms=2400, detail="正在安全中止：等待当前步骤让出控制…", progress=pg, seq=3)
        stopping["job"]["phase"] = "stopping"
        stopping["phase"] = "stopping"
        page.evaluate("(s) => { window.__fakeRaw.snapshot = s; window.__heldStopCb({ok: true, stopping: true, state: s}); window.__fakeRaw.state_changed.emit(JSON.parse(JSON.stringify(s))); }", stopping)
        wait_page(page, "document.getElementById('statePillText').textContent === '正在停止…'")
        assert page.inner_text("#jobPillText") == "正在停止…"
        stop_btn = page.locator("#btnStop")
        assert stop_btn.is_disabled() and "正在停止…" in stop_btn.inner_text()
        assert "正在安全中止" in page.inner_text(".run-detail")
        assert page.locator(".run-indeterminate").count() == 1
        assert page.locator(".run-progress").count() == 0
        assert page.locator("#console").get_attribute("data-phase") == "stopping"
        # Terminal cancelled state restores the controls.
        fin = finished_state("auto.vine", "红藤秘弈", status="cancelled", summary="已停止", elapsed_ms=2600, seq=4)
        emit(page, fin)
        wait_page(page, "document.getElementById('statePillText').textContent === '已取消'")
        assert page.inner_text("#jobPillText") == "已取消"
        assert page.locator(".run-title").inner_text() == "红藤秘弈"
        assert page.locator(".run-summary").inner_text() == "已停止"
        assert page.locator("#btnGather").is_enabled() and page.locator("#btnTeleport").is_enabled()
        assert page.locator(".single-tile").first.is_enabled()
        assert page.locator(".run-stop").count() == 0
        assert "上次运行于" in page.inner_text(".run-meta")
        # Rejected action: toast shows the backend reason, pending state clears, console stays put.
        hide_toast(page)
        page.evaluate("""() => {
          window.__fakeRaw.onAction = function (action, payload, token, cb, raw) {
            setTimeout(function () { cb({ok: false, error: {code: 'game_missing', message: '没找到 SilverPalace 窗口，请先把游戏打开并进入可操作画面。'}, state: JSON.parse(JSON.stringify(raw.snapshot))}); }, 5);
          };
        }""")
        page.locator('.single-tile[data-action="auto.coffee"]').click()
        msg = toast_text(page)
        assert msg == "没找到 SilverPalace 窗口，请先把游戏打开并进入可操作画面。", msg
        wait_page(page, "!document.querySelector('.single-tile[data-action=\\'auto.coffee\\']').disabled")
        assert page.locator(".run-title").inner_text() == "红藤秘弈"  # previous terminal result is preserved
        no_errors(errors, page)
        print("  action double-guard/running/progress/stop/cancel ok")
    finally:
        ctx.close()


def confirm_handler_js():
    return r"""() => {
      window.__confirmCalls = []; window.__cancelled = []; window.__executed = []; window.__pendingToken = null;
      window.__holdConfirmExec = false;
      window.__fakeRaw.onCancel = function (token, cb) { window.__cancelled.push(token); if (window.__pendingToken === token) window.__pendingToken = null; cb({ok: true}); };
      window.__fakeRaw.onAction = function (action, payload, token, cb, raw) {
        window.__confirmCalls.push([action, JSON.parse(JSON.stringify(payload)), token]);
        if (!token) {
          var t = 'tok-' + (window.__confirmCalls.length) + '-synthetic';
          window.__pendingToken = t;
          setTimeout(function () { cb({
            ok: false, error: {code: 'confirm_required', message: '需确认'},
            confirm: {token: t, action_id: action, title: '确认要传送到图钉吗？',
                      body: '将打开地图，并传送到思维图钉地点：「' + payload.pin + '」。',
                      detail: ['地图传送: ' + payload.pin], note: '传送会立即移动游戏角色，并可能打断当前操作。请确认角色处于可以离开的状态。',
                      confirm_label: '确认传送', cancel_label: '取消', tone: 'danger', expires_in_ms: 30000},
            state: JSON.parse(JSON.stringify(raw.snapshot))}); }, 5);
          return;
        }
        if (window.__confirmMode === 'expired') {
          setTimeout(function () { cb({ok: false, error: {code: 'confirm_expired', message: '确认已过期，请重新发起操作。'}, state: JSON.parse(JSON.stringify(raw.snapshot))}); }, 5);
          return;
        }
        if (window.__holdConfirmExec) { window.__heldConfirmExec = function () {
            window.__executed.push([action, JSON.parse(JSON.stringify(payload)), token]);
            cb({ok: true, job_id: 1, state: JSON.parse(JSON.stringify(window.__runningState))});
            raw.state_changed.emit(JSON.parse(JSON.stringify(window.__runningState)));
          }; return; }
        window.__executed.push([action, JSON.parse(JSON.stringify(payload)), token]);
        setTimeout(function () {
          cb({ok: true, job_id: 1, state: JSON.parse(JSON.stringify(window.__runningState))});
          raw.state_changed.emit(JSON.parse(JSON.stringify(window.__runningState)));
        }, 5);
      };
    }"""


def test_confirm_cancel_accept_expire_focus():
    idle = make_state(selected=True, seq=0)
    page, ctx, errors, warnings, net = H.new_page(idle)
    try:
        ready(page)
        running = running_state("teleport", "地图传送", elapsed_ms=4200, detail="正在打开地图并定位图钉…", seq=1)
        page.evaluate("(s) => { window.__runningState = s; }", running)
        page.evaluate(confirm_handler_js())
        page.fill("#pinInput", "  及时报亭  ")
        page.locator("#btnTeleport").click()
        wait_page(page, "document.getElementById('confirmDialog').open === true")
        assert page.evaluate("window.__executed.length") == 0
        assert page.evaluate("window.__confirmCalls") == [["teleport", {"pin": "及时报亭"}, ""]]
        assert page.inner_text("#dlgTitle") == "确认要传送到图钉吗？"
        assert page.inner_text("#dlgBody") == "将打开地图，并传送到思维图钉地点：「及时报亭」。"
        assert page.inner_text("#dlgDetail li") == "地图传送: 及时报亭"
        assert "传送会立即移动游戏角色" in page.inner_text("#dlgNote")
        assert page.locator("#dlgCancel").inner_text() == "取消" and page.locator("#dlgConfirm").inner_text() == "确认传送"
        assert page.locator("#confirmDialog").get_attribute("data-tone") == "danger"
        assert page.evaluate("document.activeElement.id") == "dlgCancel", "least destructive action should own initial focus"
        # Escape cancels, invalidates the token server-side, keeps everything idle and returns focus.
        page.keyboard.press("Escape")
        wait_page(page, "document.getElementById('confirmDialog').open === false")
        assert page.evaluate("window.__cancelled") == ["tok-1-synthetic"]
        assert page.evaluate("window.__executed.length") == 0
        assert page.evaluate("document.activeElement.id") == "btnTeleport"
        assert page.inner_text("#statePillText") == "空闲"
        # Cancel button path.
        page.locator("#btnTeleport").click()
        wait_page(page, "document.getElementById('confirmDialog').open === true")
        page.locator("#dlgCancel").click()
        wait_page(page, "document.getElementById('confirmDialog').open === false")
        assert page.evaluate("window.__cancelled.length") == 2
        assert page.evaluate("document.activeElement.id") == "btnTeleport"
        # Close (X) and backdrop click both cancel without executing.
        page.locator("#btnTeleport").click()
        wait_page(page, "document.getElementById('confirmDialog').open === true")
        page.locator("#dlgClose").click()
        wait_page(page, "document.getElementById('confirmDialog').open === false")
        assert page.evaluate("window.__cancelled.length") == 3 and page.evaluate("window.__executed.length") == 0
        page.locator("#btnTeleport").click()
        wait_page(page, "document.getElementById('confirmDialog').open === true")
        page.evaluate("document.getElementById('confirmDialog').click()")  # target === dialog backdrop
        wait_page(page, "document.getElementById('confirmDialog').open === false")
        assert page.evaluate("window.__cancelled.length") == 4
        # Accept: busy guards, single dispatch, dialog closes, running state rendered, focus moves to Stop.
        page.locator("#btnTeleport").click()
        wait_page(page, "document.getElementById('confirmDialog').open === true")
        page.evaluate("window.__holdConfirmExec = true;")
        page.locator("#dlgConfirm").click()
        wait_page(page, "typeof window.__heldConfirmExec === 'function'")
        assert page.locator("#dlgConfirm").is_disabled() and page.locator("#dlgCancel").is_disabled() and page.locator("#dlgClose").is_disabled()
        assert page.locator("#dlgConfirm").get_attribute("aria-busy") == "true"
        page.evaluate("document.getElementById('dlgConfirm').click()")
        assert page.evaluate("window.__confirmCalls.filter(c => c[2] !== '').length") == 1
        page.evaluate("window.__heldConfirmExec()")
        wait_page(page, "document.getElementById('confirmDialog').open === false && document.getElementById('statePillText').textContent === '运行中'")
        executed = page.evaluate("window.__executed")
        assert len(executed) == 1 and executed[0] == ["teleport", {"pin": "及时报亭"}, "tok-5-synthetic"], executed
        assert page.locator(".run-title").inner_text() == "地图传送"
        assert page.locator("#btnStop").count() == 1
        assert page.evaluate("document.activeElement.id") == "btnStop"
        assert page.evaluate("window.__fakeRaw.calls.filter(c => c[0] === 'cancel_confirm').length") == 4  # accept did not cancel
        # Token expiry: backend says expired -> dialog closes, toast explains, controls return, focus restored.
        emit(page, make_state(selected=True, seq=10))
        wait_page(page, "document.getElementById('statePillText').textContent === '空闲'")
        hide_toast(page)
        page.evaluate("window.__confirmMode = 'expired';")
        before = page.evaluate("window.__confirmCalls.length")
        page.locator("#btnTeleport").click()
        wait_page(page, "document.getElementById('confirmDialog').open === true")
        page.locator("#dlgConfirm").click()
        wait_page(page, "document.getElementById('confirmDialog').open === false")
        msg = toast_text(page)
        assert msg == "确认已过期，请重新发起操作。", msg
        assert page.inner_text("#statePillText") == "空闲"
        wait_page(page, "!document.getElementById('btnTeleport').disabled")
        assert page.evaluate("document.activeElement.id") == "btnTeleport"
        assert page.evaluate("window.__executed.length") == 1
        assert page.evaluate("window.__confirmCalls.length") == before + 2
        no_errors(errors, page)
        print("  confirm cancel/accept/expiry/focus ok")
    finally:
        ctx.close()


def test_lock_states_busy_other_and_admin_notice():
    busy_view = make_state(selected=True, enabled=False, job=None,
                           gate_notice="「每日任务」或其他任务正在运行，独立任务已暂时锁定；请等待其完成或按 F8 停止。",
                           context={"busy": True, "busy_other": True, "single_ready": 0})
    for aid, a in busy_view["actions"].items():
        a["enabled"] = False
        a["reason"] = "busy_other"
        a["reason_text"] = "其他任务正在运行，独立任务暂时不可用。"
    page, ctx, errors, warnings, net = H.new_page(busy_view)
    try:
        ready(page)
        assert page.inner_text("#statePillText") == "其他任务运行中"
        assert not page.locator("#gateNote").is_hidden()
        assert "独立任务已暂时锁定" in page.inner_text("#gateNoteText")
        assert page.evaluate("Array.from(document.querySelectorAll('.single-tile,.tool-btn,#btnGather,#btnTeleport,#pinInput,.route-input')).every(b => b.disabled)") is True
        assert page.inner_text("#gatherHint") == "其他任务正在运行，独立任务暂时不可用。"
        assert "其他任务运行中" in page.inner_text("#consoleBody")
        assert page.locator(".single-tile").first.get_attribute("title") == "其他任务正在运行，独立任务暂时不可用。"
        # Context update clears the lock and the notice.
        idle = make_state(selected=True, seq=5)
        emit(page, idle)
        wait_page(page, "document.getElementById('statePillText').textContent === '空闲'")
        assert page.locator("#gateNote").is_hidden()
        assert page.locator(".single-tile").first.is_enabled() and page.locator("#btnGather").is_enabled()
        # Admin missing: only the documented admin-gated actions are locked, with an explanation.
        admin = make_state(selected=True, seq=6)
        admin["context"]["admin"] = False
        admin["context"]["single_ready"] = 0
        admin["gate_notice"] = "当前未以管理员身份运行：采集路线、全部单项、回主菜单、回放路线与地图传送已锁定。请在概览页以管理员重启 CSP。"
        for aid, a in admin["actions"].items():
            if a["admin"]:
                a["enabled"] = False
                a["reason"] = "admin_required"
                a["reason_text"] = "需要管理员权限：请以管理员身份重新启动 CSP。"
        emit(page, admin)
        wait_page(page, "document.getElementById('envAdminValue').textContent === '未授权'")
        assert not page.locator("#gateNote").is_hidden()
        assert page.locator("#envAdmin").get_attribute("data-on") == "false"
        for aid in ("gather", "auto.stamina", "auto.vine", "hotel", "menu", "play", "teleport"):
            assert page.locator('[data-action="%s"]' % aid).is_disabled() if page.locator('[data-action="%s"]' % aid).count() else True
        for aid in ("back_world", "shot", "ocr", "record"):
            assert page.locator('[data-action="%s"]' % aid).is_enabled(), aid
        assert page.locator("#btnTeleport").is_disabled() and page.locator("#pinInput").is_disabled()
        assert page.locator("#btnGather").is_disabled()
        assert page.locator(".single-tile").first.get_attribute("title") == "需要管理员权限：请以管理员身份重新启动 CSP。"
        no_errors(errors, page)
        print("  busy-other/admin lock states ok")
    finally:
        ctx.close()


def test_result_renderers_and_xss_safety():
    page, ctx, errors, warnings, net = H.new_page(make_state(selected=True))
    try:
        ready(page)
        xss = '<img src=x onerror="window.__xss=1">'
        script = '<script>window.__xss=2</script>'
        # ---- gather mismatch with hostile route metadata and summary
        evil_routes = [
            {"name": xss + " 路线", "material": script + " 材料", "expected": 3, "actual": 1, "ok": False,
             "bad_actual": True, "result": "不符：" + xss},
            {"name": "安全路线", "material": "材料", "expected": 2, "actual": 2, "ok": True, "bad_actual": False, "result": "完成"},
        ]
        st = finished_state("gather", "采集路线", status="mismatch", summary="采集结束：" + xss, elapsed_ms=47600,
                            result={"kind": "gather", "routes": evil_routes}, seq=1)
        st["routes"][0]["name"] = evil_routes[0]["name"]
        st["routes"][0]["summary"] = script
        emit(page, st)
        page.wait_for_selector(".ledger tbody tr")
        assert page.evaluate("window.__xss") is None
        assert page.locator("#consoleBody img, #consoleBody script").count() == 0
        assert page.locator(".ledger tbody tr").count() == 2
        first = page.locator(".ledger tbody tr").nth(0).inner_text()
        assert xss in first and script in first and "少拾取" not in first
        assert page.locator(".ledger tbody tr").nth(0).locator(".cell-result").get_attribute("data-ok") == "false"
        assert page.locator(".ledger tbody tr").nth(0).locator("td.is-bad").count() == 1
        assert page.locator(".ledger tbody tr").nth(1).locator("td.is-bad").count() == 0
        assert xss in page.locator(".run-summary").inner_text()
        assert xss in page.locator(".route-name").inner_text()
        assert page.locator(".ledger tbody tr").nth(0).locator(".cell-result").evaluate("e => getComputedStyle(e).color") == "rgb(239, 180, 180)"
        # ---- single mismatch rows
        rows = [{"title": xss + "红藤", "status": "mismatch", "status_text": "不符", "expected": script + "预期",
                 "actual": xss + "实际", "detail": script + "备注"}]
        st = finished_state("auto.vine", xss + "红藤秘弈", status="mismatch", summary="与预期不符 1 项", elapsed_ms=96400,
                            result={"kind": "single", "rows": rows}, seq=2)
        emit(page, st)
        page.wait_for_selector(".result-item")
        assert page.evaluate("window.__xss") is None
        assert page.locator("#consoleBody img, #consoleBody script").count() == 0
        item = page.locator(".result-item").inner_text()
        assert xss in item and script in item
        assert page.locator(".result-item").get_attribute("data-tone") == "danger"
        assert page.locator(".result-item .status-tag").inner_text() == "不符"
        assert page.locator(".run-title").inner_text() == xss + "红藤秘弈"
        assert page.locator(".result-item .kv").count() == 3
        # ---- file result (screenshot / recording)
        for kind_label, res, seq in [
            ("截图", {"kind": "file", "label": "截图已保存", "file": 'shots\\"><img src=x onerror="window.__xss=3">.png', "detail": ""}, 3),
            ("录像", {"kind": "file", "label": "路线已保存", "file": "records\\route_demo.json", "events": 42, "detail": "共 42 个输入事件"}, 4),
        ]:
            st = finished_state("shot" if kind_label == "截图" else "record", kind_label, status="ok",
                                summary=res["label"], elapsed_ms=1200, result=res, seq=seq)
            emit(page, st)
            page.wait_for_selector(".file-result")
            assert page.evaluate("window.__xss") is None
            assert page.locator("#consoleBody img, #consoleBody script").count() == 0
            assert res["file"] in page.locator(".path-chip").inner_text()
            assert res["label"] == page.locator(".file-label").inner_text()
        assert "共 42 个输入事件" in page.locator(".file-detail").inner_text()
        assert page.locator(".path-chip").evaluate("e => getComputedStyle(e).userSelect") in ("text", "all")
        # ---- OCR lines render as plain text in a scrollable, labelled block
        ocr_lines = [xss + " 0.97 及时报亭", script + " 0.88 快速移动", "0.81 思维图钉"]
        st = finished_state("ocr", "OCR 识别", status="ok", summary="OCR 识别完成：共 3 条文字", elapsed_ms=1500,
                            result={"kind": "ocr", "lines": ocr_lines, "count": 3, "truncated": False}, seq=5)
        emit(page, st)
        page.wait_for_selector(".ocr-lines")
        assert page.evaluate("window.__xss") is None
        assert page.locator("#consoleBody img, #consoleBody script").count() == 0
        assert page.locator(".ocr-lines").inner_text() == "\n".join(ocr_lines)
        assert page.locator(".ocr-lines").get_attribute("tabindex") == "0"
        assert "识别到 3 条文字" in page.locator(".result-note").inner_text()
        st = finished_state("ocr", "OCR 识别", status="ok", summary="OCR 识别完成：未识别到文字", elapsed_ms=900,
                            result={"kind": "ocr", "lines": [], "count": 0, "truncated": False}, seq=6)
        emit(page, st)
        page.wait_for_selector(".result-empty")
        assert page.locator(".result-empty").inner_text() == "未识别到文字"
        assert page.locator(".ocr-lines").count() == 0
        # ---- failed task with hostile error/summary
        st = finished_state("teleport", "地图传送", status="failed", summary="失败：" + xss, elapsed_ms=800,
                            result={"kind": "notice", "text": script}, error={"code": "task_error", "message": "前端：" + xss}, seq=7)
        emit(page, st)
        page.wait_for_selector(".run-error")
        assert page.evaluate("window.__xss") is None
        assert page.locator("#consoleBody img, #consoleBody script").count() == 0
        assert xss in page.locator(".run-error").inner_text()
        assert page.locator(".run-kicker").inner_text().strip() == "失败"
        assert page.get_attribute("#statePill", "data-tone") == "danger"
        no_errors(errors, page)
        print("  result renderers + XSS safety ok")
    finally:
        ctx.close()


def test_long_copy_and_responsive_no_horizontal_overflow():
    long_route = "金枝槲寄生 · 桥前区超长路线名称" * 6 + "EXTRA_LONG_UNBROKEN_TOKEN_" + "A" * 80
    long_caption = "日常筹备·实战锻炼·一阶 ×1：完成 1 轮并领奖，精力 -30；" * 6 + "LONGTAIL" * 12
    base = make_state(selected=True, long_route=long_route, long_caption=long_caption, seq=0)
    page, ctx, errors, warnings, net = H.new_page(base)
    try:
        ready(page)
        for w, h in ((1440, 900), (1280, 720), (1024, 768), (853, 480), (760, 600), (600, 640)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(120)
            rep = overflow_report(page)
            assert not rep["horizontalOverflow"] and not rep["offenders"], (w, h, rep)
            # the two-column layout collapses to one column below 1031 CSS px
            cols = page.evaluate("getComputedStyle(document.querySelector('.columns')).gridTemplateColumns")
            if w <= 1030:
                assert len(cols.split(" ")) == 1 or cols.count("px") == 1, (w, cols)
        page.set_viewport_size({"width": 1440, "height": 900})
        # long route name is visually ellipsized inside its own row, full text remains in title attr
        name_info = page.evaluate("(() => { var e = document.querySelector('.route-name'); return [e.scrollWidth, e.clientWidth, e.title]; })()")
        assert name_info[0] > name_info[1] and name_info[2] == long_route
        # Long running detail wraps instead of pushing the card.
        long_detail = "路线：到达路径点 1，按 F 拾取；" * 20 + "UNBROKEN_" + "B" * 120
        run = running_state("gather", "采集路线 " + "超长标题" * 20, elapsed_ms=99000, detail=long_detail, trail=[long_detail] * 1,
                            seq=1, long_caption=long_caption)
        run["routes"][0]["name"] = long_route
        run["routes"][0]["summary"] = long_detail
        emit(page, run)
        page.wait_for_selector(".run-detail")
        page.set_viewport_size({"width": 1280, "height": 720})
        page.wait_for_timeout(120)
        rep = overflow_report(page)
        assert not rep["horizontalOverflow"] and not rep["offenders"], rep
        assert long_detail in page.inner_text(".run-detail")
        assert page.locator(".routes-panel").bounding_box()["width"] < 900
        # Long finished summary/table at the narrowest supported CSS width.
        evil_routes = [{"name": long_route, "material": "材料" * 40, "expected": 123456, "actual": 0, "ok": False,
                        "bad_actual": True, "result": "不符：" + long_detail}]
        st = finished_state("gather", "采集路线", status="mismatch", summary="采集结束：" + long_detail, elapsed_ms=1234567,
                            result={"kind": "gather", "routes": evil_routes}, seq=2, long_route=long_route, long_caption=long_caption)
        for w, h in ((1440, 900), (1280, 720), (853, 480)):
            page.set_viewport_size({"width": w, "height": h})
            emit(page, st)
            page.wait_for_selector(".ledger tbody tr")
            page.wait_for_timeout(120)
            rep = overflow_report(page)
            assert not rep["horizontalOverflow"] and not rep["offenders"], (w, h, rep)
            box = page.locator(".table-wrap").bounding_box()
            assert box["x"] + box["width"] <= w + 1
        assert page.locator(".run-elapsed-value").inner_text() == "20:34:27" or page.locator(".run-elapsed-value").inner_text().startswith("20:34")
        no_errors(errors, page)
        print("  long copy + responsive overflow checks ok")
    finally:
        ctx.close()


def test_english_locale_switch_and_overflow():
    st = make_state(language="en", selected=True, seq=1)
    page, ctx, errors, warnings, net = H.new_page(st)
    try:
        ready(page)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.title() == "Independent Tasks · Silver Palace"
        assert page.inner_text("#statePillText") == "Idle"
        assert page.inner_text("#envAdminValue") == "Granted"
        assert page.locator("#btnGather").inner_text().strip() == "Run selected routes"
        assert page.locator('.single-tile[data-action="auto.stamina"] .tile-label').inner_text() == "Spend stamina once"
        assert page.locator('.single-tile[data-action="hotel"] .tile-label').inner_text() == "Hilbert Hotel once"
        assert page.locator("#btnTeleport").inner_text().strip() == "Teleport to pin"
        assert page.locator('.route-badge').inner_text() == "Recorded · runnable"
        assert page.inner_text("#gatherHint") == "", "English ready route state is also hint-free"
        assert page.locator(".notes, #notes-title").count() == 0 and "Operating notes" not in page.inner_text("body") and "NOTES" not in page.inner_text("body")
        assert page.get_attribute("#pinInput", "placeholder") == "Place name (empty = largest anchor)"
        assert page.get_attribute("#pinInput", "title") is None, "input tooltip no longer repeats the sr-only safety help"
        assert page.locator("#pinHelp").inner_text().startswith("Only pins visible")
        assert page.locator(".single-panel .section-sub").inner_text() == "No game launch or cleanup; Scarlet Gambit/Coffee House counts use the settings saved on the native Independent page, other parameters follow Daily Tasks."
        assert page.locator(".subtitle, .research, .console-foot, .tools-sub, .routes-panel .section-sub, .idle-desc").count() == 0
        by_role = page.locator(".run-title").inner_text()
        assert by_role == "Waiting for a task"
        rep = overflow_report(page)
        assert not rep["horizontalOverflow"] and not rep["offenders"], rep
        # Runtime language swap on a live state push (no reload): everything re-renders.
        emit(page, make_state(language="zh", selected=True, seq=2))
        wait_page(page, "document.documentElement.lang === 'zh-CN'")
        assert page.title() == "独立任务 · Silver Palace" and page.inner_text("#statePillText") == "空闲"
        assert page.locator('.single-tile[data-action="auto.stamina"] .tile-label').inner_text() == "刷取体力一次"
        assert page.get_attribute("#pinInput", "placeholder") == "地点名（留空 = 最大锚点）"
        # English running state fits too.
        emit(page, running_state("auto.vine", "Scarlet Gambit", elapsed_ms=1000, detail="Running: Scarlet Gambit (1/1)", seq=3, language="en"))
        wait_page(page, "document.documentElement.lang === 'en'")
        assert page.locator(".run-title").inner_text() == "Scarlet Gambit"
        assert page.inner_text("#statePillText") == "Running"
        rep = overflow_report(page)
        assert not rep["horizontalOverflow"] and not rep["offenders"], rep
        no_errors(errors, page)
        print("  english locale/switch/re-render ok")
    finally:
        ctx.close()


def test_reduced_motion_and_js_invoke_timeout():
    # Reduced motion: animations collapse to sub-millisecond durations.
    run = running_state("gather", "采集路线", elapsed_ms=4000, detail="正在运行采集路线…", seq=1)
    page, ctx, errors, warnings, net = H.new_page(run, reduced_motion="reduce")
    try:
        ready(page)
        vals = page.evaluate("""() => {
          function dur(sel, prop) { var e = document.querySelector(sel); return e ? getComputedStyle(e)[prop] : null; }
          return {bar: dur('.run-indeterminate-bar', 'animationDuration'), dot: dur('.run-dot', 'animationDuration'),
                  btn: dur('.btn', 'transitionDuration')};
        }""")
        def secs(v):
            v = (v or "0s").split(",")[0].strip()
            return float(v[:-2]) / 1000.0 if v.endswith("ms") else float(v[:-1])
        assert secs(vals["bar"]) <= 0.001 and secs(vals["dot"]) <= 0.001 and secs(vals["btn"]) <= 0.001, vals
        bar = page.evaluate("(() => { var s = getComputedStyle(document.querySelector('.run-indeterminate-bar')); return [s.animationName, s.width, s.opacity, s.transform]; })()")
        assert bar[0] == "none", bar
        no_errors(errors, page)
    finally:
        ctx.close()
    # JS-side invoke timeout: stop_action never calls back -> button re-enables, toast explains, no stuck state.
    page, ctx, errors, warnings, net = H.new_page(run)
    try:
        ready(page)
        page.evaluate("window.__fakeRaw.onStop = function (cb) { window.__neverCalled = cb; };")
        page.locator("#btnStop").click()
        wait_page(page, "document.querySelector('#btnStop').disabled === true && document.querySelector('#btnStop').getAttribute('aria-busy') === 'true'")
        started = time.time()
        page.wait_for_selector("#toast:not([hidden])", timeout=9000)
        elapsed = time.time() - started
        msg = page.inner_text("#toast")
        assert msg.startswith("页面请求已发送，但未在限定时间内收到响应"), msg
        assert 4.5 <= elapsed <= 8.5, elapsed
        wait_page(page, "document.querySelector('#btnStop').disabled === false")
        assert page.inner_text("#statePillText") == "运行中"
        assert page.locator(".run-title").inner_text() == "采集路线"
        assert page.evaluate("window.__fakeRaw.calls.filter(c => c[0] === 'stop_action').length") == 1
        no_errors(errors, page)
        print("  reduced-motion + JS invoke timeout receipt ok (%.1fs)" % elapsed)
    finally:
        ctx.close()


def test_offline_preview_without_transport():
    page, ctx, errors, warnings, net = H.new_page(None, offline=True)
    try:
        ready(page)
        assert page.evaluate("document.documentElement.dataset.boot") == "offline"
        assert page.inner_text("#statePillText") == "离线预览 · 未连接本地界面"
        assert page.locator("#btnGather").is_disabled() and page.locator("#btnTeleport").is_disabled() and page.locator("#pinInput").is_disabled()
        body = page.inner_text("#consoleBody")
        assert "本地界面暂时不可用" in body and "离线预览" in body or "未连接 CSP 本地界面" in body
        assert page.inner_text("#jobPillText") == "连接中断"
        assert page.locator(".single-tile").count() == 0 and page.locator(".tool-btn").count() == 0
        rep = overflow_report(page)
        assert not rep["horizontalOverflow"], rep
        no_errors(errors, page)
        print("  offline preview shell ok")
    finally:
        ctx.close()


def test_boot_snapshot_error_and_hanging_snapshot():
    # Soft error response at boot (describe() failure): offline shell + error toast, no crash.
    bad = {"ok": False, "seq": 0, "version": "v1.4.2", "language": "zh", "labels": ZH, "error": {"code": "context_unavailable", "message": "暂时无法读取运行环境状态。"}}
    page, ctx, errors, warnings, net = H.new_page(bad)
    try:
        ready(page)
        assert page.evaluate("document.documentElement.dataset.boot") == "offline"
        assert page.inner_text("#statePillText") == "离线预览 · 未连接本地界面"
        msg = toast_text(page)
        assert msg == "暂时无法读取运行环境状态。", msg
        assert "本地界面暂时不可用" in page.inner_text("#consoleBody")
        no_errors(errors, page)
        print("  soft snapshot error shell ok")
    finally:
        ctx.close()


TESTS = [
    test_static_csp_and_source_hygiene,
    test_boot_idle_render_and_a11y,
    test_route_toggle_success_lock_and_failure_revert,
    test_action_click_double_guard_running_stop_lifecycle,
    test_confirm_cancel_accept_expire_focus,
    test_lock_states_busy_other_and_admin_notice,
    test_result_renderers_and_xss_safety,
    test_long_copy_and_responsive_no_horizontal_overflow,
    test_english_locale_switch_and_overflow,
    test_reduced_motion_and_js_invoke_timeout,
    test_offline_preview_without_transport,
    test_boot_snapshot_error_and_hanging_snapshot,
]


def main():
    global H
    only = set(sys.argv[1:])
    H = Harness()
    failed = 0
    ran = 0
    try:
        for fn in TESTS:
            if only and fn.__name__ not in only:
                continue
            ran += 1
            t0 = time.time()
            try:
                fn()
                print("PASS %s (%.1fs)" % (fn.__name__, time.time() - t0), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s: %r" % (fn.__name__, exc), flush=True)
                traceback.print_exc()
    finally:
        H.close()
    print("RESULT", ran - failed, "/", ran, "passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
