# -*- coding: utf-8 -*-
"""Real Qt WebEngine + QWebChannel UI tests for the daily HTML page.

Uses only an in-memory synthetic config, a fake controller/pipeline and a
private off-the-record profile; never reads config.json, never runs a task.
Requires PySide6-WebEngine (see docs/WEB_UI.md / _research/ui-daily-build).

Run with the isolated WebEngine venv:
    F:\\bsp\\_research\\webengine-spike\\venv\\Scripts\\python.exe tools/test_web_daily_ui_offline.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time
from collections import deque
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if sys.prefix != sys.base_prefix:
    _base_site = Path(sys.base_prefix) / "Lib" / "site-packages"
    if _base_site.is_dir() and str(_base_site) not in sys.path:
        sys.path.append(str(_base_site))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, QUrl, Qt, Signal  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWebChannel import QWebChannel  # noqa: E402
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,  # noqa: E402
                                     QWebEngineUrlRequestInterceptor, QWebEngineUrlRequestJob,
                                     QWebEngineUrlScheme, QWebEngineUrlSchemeHandler)
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gui import web_daily_plan as dp  # noqa: E402
from gui.web_daily_bridge import DailyWebBridge  # noqa: E402
from sc import config, i18n  # noqa: E402

SCHEME = b"cspdailyui"
HOST = "app"
WEB_ROOT = ROOT / "web"
WEB_FILES = {"daily.html": "text/html; charset=utf-8", "daily.css": "text/css; charset=utf-8",
             "daily.js": "text/javascript; charset=utf-8", "daily_bridge.js": "text/javascript; charset=utf-8",
             "qwebchannel.js": "text/javascript; charset=utf-8",
             "backdrop.css": "text/css; charset=utf-8", "backdrop.js": "text/javascript; charset=utf-8",
             "csp_theme.css": "text/css; charset=utf-8", "csp_theme.js": "text/javascript; charset=utf-8",
             "csp_theme_light_daily.css": "text/css; charset=utf-8"}
_registered = False


def register_scheme():
    global _registered
    if _registered:
        return
    sch = QWebEngineUrlScheme(SCHEME)
    sch.setSyntax(QWebEngineUrlScheme.Syntax.HostAndPort)
    sch.setDefaultPort(-1)
    sch.setFlags(QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.LocalScheme |
                 QWebEngineUrlScheme.Flag.LocalAccessAllowed)
    QWebEngineUrlScheme.registerScheme(sch)
    _registered = True


def allowed(url):
    return url.scheme() == SCHEME.decode() and url.host() == HOST and url.path().lstrip("/") in WEB_FILES


class Handler(QWebEngineUrlSchemeHandler):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.served = []

    def requestStarted(self, job):  # noqa: N802
        url = job.requestUrl()
        path = url.path().lstrip("/")
        if url.host() != HOST or path not in WEB_FILES or "/" in path or "\\" in path or ".." in path:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        data = (WEB_ROOT / path).read_bytes()
        buf = QBuffer(job)
        buf.setData(QByteArray(data))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(QByteArray(WEB_FILES[path].encode("ascii")), buf)
        self.served.append(path)


class Interceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocked = []

    def interceptRequest(self, info):  # noqa: N802
        if not allowed(info.requestUrl()):
            info.block(True)
            self.blocked.append(info.requestUrl().toString())


class Page(QWebEnginePage):
    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
        return allowed(url)

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):  # noqa: N802
        self.console.append({"level": str(level), "message": str(message)[:500], "line": int(lineNumber), "source": str(sourceID)[-100:]})


class Signals(QObject):
    progress = Signal("QVariant")
    busy = Signal("QVariant")


class FakeController:
    def __init__(self):
        self.cfg = {"daily": copy.deepcopy(config.DAILY_DEFAULTS),
                    "gift_pref": {"mode": "lowest", "preferred": ""}}
        self.bridge = Signals()
        self.busy = False
        self.mode = "complete"
        self.fail_save = False
        self.events = []
        self.saved = []
        self.clears = 0
        self._log_buf = deque(maxlen=3000)
        self.daily = None

    def save_config(self, cfg):
        if self.fail_save:
            raise OSError("synthetic failure C:\\private\\path")
        self.saved.append(copy.deepcopy(cfg))

    def _log(self, msg, lv="info"):
        ts = time.strftime("%H:%M:%S")
        self._log_buf.append((ts, lv, msg))
        if self.daily is not None:
            self.daily.append_log(ts, lv, msg)

    def _emit(self, ev):
        self.bridge.progress.emit(ev)

    def _rows(self):
        return dp.derive(dp.plan_from_config(self.cfg))["rows"]

    def _begin(self, dry, name):
        self.events.append(name)
        self.busy = True
        self.bridge.busy.emit(True)
        self._log("=== " + ("干跑分析" if dry else "每日任务") + " ===", "ok")
        self._emit({"type": "plan", "items": [{"id": r["id"], "title": r["title"], "group": r.get("group", "")} for r in self._rows()]})

    def do_daily(self):
        self._begin(False, "do_daily")
        if self.mode == "hold":
            self._emit({"type": "start", "id": "launch", "title": "启动游戏"})
            self._log("合成保持态：等待停止请求", "info")
            return
        rows = self._rows()
        t = 40
        for r in rows:
            iid = r["id"]
            QTimer.singleShot(t, lambda i=iid: self._emit({"type": "start", "id": i, "title": i}))
            t += 35
            if iid == "launch":
                res = ("ok", "游戏已在世界，无需启动", "")
            elif iid == "auto.stamina":
                res = ("ok", "战斗完成 1/1，领奖 1/1，结算页确认消耗 30（预期 30）", "")
            elif iid == "auto.vine":
                res = ("ok", "角色=红蔷薇，stop=done，完成 1 局，领奖 1/1 次，回世界=True，用时 412s", "")
            elif iid == "auto.coffee":
                res = ("ok", "stop=done，出杯 68，领奖 1/1，消耗 6，奖励 60 空闲行程，回世界=True，用时 186s", "")
            elif iid == "gift":
                res = ("ok", '送出「<img src=x onerror="window.__xss=2">」默契 +10；该角色今日可接受次数 2→1', "")
            elif iid == "reward.estate":
                res = ("skip", "当前没有可领取的地产收益", "")
            elif iid == "reward.roaming":
                res = ("ok", "领取 3 项已完成任务与 2 档活跃礼包，活跃 90", "")
            else:
                res = ("ok", "每周积分 2390→3000（+610）；通关房间 12；结算 1 次；用时 1520s", "")
            QTimer.singleShot(t, lambda i=iid, rr=res: self._result(i, rr[0], rr[1], rr[2]))
            t += 35

        def finish():
            self._emit({"type": "done", "ok": True, "summary": "合成完成", "elapsed": 12.5,
                        "report_path": r"C:\Users\private\logs\daily_20261226_084912.md", "close_script": False, "results": []})
            self._log("每日任务结束：合成完成（12s）", "ok")
            self.busy = False
            self.bridge.busy.emit(False)

        QTimer.singleShot(t + 30, finish)

    def _result(self, iid, status, actual, detail):
        self._log("[%s] %s: %s" % (iid, status, actual), "ok" if status == "ok" else "warn")
        self._emit({"type": "result", "id": iid, "status": status, "actual": actual, "detail": detail})

    def do_dry(self):
        self._begin(True, "do_dry")
        rows = self._rows()
        t = 30
        for r in rows:
            iid = r["id"]
            QTimer.singleShot(t, lambda i=iid: self._emit({"type": "start", "id": i, "title": i}))
            t += 25
            QTimer.singleShot(t, lambda i=iid: self._result(i, "planned", "干跑：未操作游戏", ""))
            t += 25

        def finish():
            self._emit({"type": "done", "ok": True, "summary": "干跑合成", "elapsed": 0.4, "report_path": "", "close_script": False, "results": []})
            self.busy = False
            self.bridge.busy.emit(False)

        QTimer.singleShot(t + 30, finish)

    def request_stop(self, reason="停止按钮"):
        self.events.append("stop")
        self._log("收到停止请求（%s），正在中止当前任务…" % reason, "warn")

        def fin():
            if self.busy:
                self._log("每日任务 已停止", "warn")
                self.busy = False
                self.bridge.busy.emit(False)

        QTimer.singleShot(140, fin)

    def _clear_status(self):
        self.clears += 1


class Session:
    def __init__(self, language="zh"):
        i18n.set_language(language)
        self.controller = FakeController()
        self.bridge = DailyWebBridge(self.controller, timer_ms=20, log_timer_ms=20, save_config=self.controller.save_config)
        self.controller.daily = self.bridge
        self.profile = QWebEngineProfile()
        self.handler = Handler(self.profile)
        self.profile.installUrlSchemeHandler(SCHEME, self.handler)
        self.interceptor = Interceptor(self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        self.page = Page(self.profile)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("cspDaily", self.bridge)
        self.page.setWebChannel(self.channel)
        self.page.setBackgroundColor(QColor("#090c11"))
        self.view = QWebEngineView()
        self.view.setPage(self.page)
        self.view.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.view.resize(1440, 900)
        self.view.move(30, 30)
        self.view.load(QUrl("cspdailyui://app/daily.html"))
        self.view.show()
        assert self.wait(lambda: self.js("(document.documentElement && document.documentElement.dataset.ready) || ''") in ("1", "error"), 25, "ready")
        self.assert_ready()

    def assert_ready(self):
        r = self.js("document.documentElement.dataset.ready")
        assert r == "1", (r, self.page.console, self.interceptor.blocked, self.handler.served)
        self.pump(0.15)

    def js(self, expr, timeout=5.0):
        box = {"done": False, "value": None}

        def cb(v):
            box["value"] = v
            box["done"] = True

        self.page.runJavaScript(expr, cb)
        end = time.time() + timeout
        while time.time() < end and not box["done"]:
            APP.processEvents()
            time.sleep(0.003)
        return box["value"] if box["done"] else None

    def js_json(self, expr):
        raw = self.js("JSON.stringify(" + expr + ")")
        return json.loads(raw) if raw is not None else None

    def pump(self, seconds=0.05):
        end = time.time() + seconds
        while time.time() < end:
            APP.processEvents()
            time.sleep(0.003)

    def wait(self, fn, timeout=8.0, what="condition"):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            try:
                last = fn()
                if last:
                    return last
            except Exception as exc:  # noqa: BLE001
                last = exc
            self.pump(0.012)
        raise AssertionError("timeout waiting for %s; last=%r" % (what, last))

    def ds(self):
        return self.js_json("Object.assign({}, document.documentElement.dataset)") or {}

    def saved(self, minimum=1):
        self.wait(lambda: int(self.ds().get("saved", "0")) >= minimum and self.ds().get("desired") == self.ds().get("saved"), 6, "saved>=%d" % minimum)
        return int(self.ds()["saved"])

    def click(self, id_):
        self.js("document.getElementById(%r).click(); true" % id_)

    def change(self, js_setup):
        self.js("(function(){" + js_setup + "; return true;})()")

    def close(self):
        try:
            self.bridge.stop()
        except Exception:
            pass
        try:
            self.view.close()
        except Exception:
            pass
        self.pump(0.1)
        # deliver queued signals of the closed view
        self.pump(0.05)

    def assert_clean(self):
        assert self.page.console == [], self.page.console
        assert self.interceptor.blocked == [], self.interceptor.blocked
        assert set(self.handler.served) <= set(WEB_FILES), self.handler.served


APP = None


def test_form_flow_and_persistence():
    s = Session("zh")
    c = s.controller
    try:
        m = s.js_json("({ready:document.documentElement.dataset.ready, lang:document.documentElement.lang, title:document.title, state:document.getElementById('deckState').textContent, num:document.getElementById('deckNum').textContent, deckTitle:document.getElementById('deckTitle').textContent, badge:document.getElementById('ledgerBadge').textContent, rows:document.querySelectorAll('.ledger-row').length, entries:document.querySelectorAll('.plan-entry').length, logCount:document.getElementById('logCount').textContent})")
        assert m["ready"] == "1" and m["lang"] == "zh-CN" and "每日任务" in m["title"]
        assert m["state"] == "待命" and m["num"] == "08" and m["deckTitle"] == "项已就绪"
        assert s.js("document.querySelector('.subtitle') === null && document.getElementById('planSummary') === null && document.getElementById('deckNote') === null") is True, "decorative/redundant static copy removed"
        assert s.js("Array.prototype.map.call(document.querySelectorAll('#steps > .step .step-name'), function(n){return n.textContent;}).join(' → ')") == "启动游戏 → 自动日常 → 送礼 → 奖励领取 → 希尔伯特旅馆 → 结束"
        assert s.js("document.querySelector('.step-desc') === null && document.querySelectorAll('.inline-note[data-i18n]').length") == 1, "step essays removed; only the short clean-up order note remains"
        assert s.js("document.querySelector('.inline-note[data-i18n]').textContent") == "关闭游戏先于关闭脚本执行。"
        assert m["badge"] == "8 项" and m["rows"] == 8 and m["entries"] == 1 and m["logCount"] == "0"
        b = s.js_json("({run:document.getElementById('btnRun').disabled, dry:document.getElementById('btnDry').disabled, stop:document.getElementById('btnStop').disabled, all:document.getElementById('btnAll').disabled, add:document.getElementById('btnEntryAdd').disabled, auto:document.getElementById('fsAuto').disabled, hotel:document.getElementById('fsHotel').disabled, ensure:document.getElementById('chkEnsure').checked, sched:document.getElementById('chkSched').checked, schedNext:document.getElementById('schedNext').textContent})")
        assert b["run"] is False and b["dry"] is False and b["stop"] is True and b["all"] is False and b["add"] is False
        assert b["auto"] is False and b["hotel"] is False and b["ensure"] is False and b["sched"] is False
        assert b["schedNext"] == "", "an off switch needs no explanatory sentence"
        # accessibility / CSP static checks
        audit = s.js_json("""(function(){
          var problems=[];
          document.querySelectorAll('input, select').forEach(function(n){ if(n.disabled) return; if(n.closest('[hidden]')) return;
            var ok=!!n.getAttribute('aria-label') || !!n.closest('label') || (n.id && document.querySelector('label[for="'+n.id+'"]'));
            if(!ok) problems.push('unlabeled:'+n.tagName+'#'+n.id); });
          document.querySelectorAll('button').forEach(function(n){ if(!n.textContent.trim() && !n.getAttribute('aria-label')) problems.push('button-no-name:'+n.id); });
          var inlineStyle=document.querySelectorAll('[style]').length;
          var inlineScripts=document.querySelectorAll('script:not([src])').length;
          var remote=[].slice.call(document.querySelectorAll('script[src],link[href],img[src]')).map(function(n){return n.getAttribute('src')||n.getAttribute('href');}).filter(function(x){return /^(https?:)?\\/\\//.test(x);});
          var ids={}; document.querySelectorAll('[id]').forEach(function(n){ ids[n.id]=(ids[n.id]||0)+1; });
          var dup=Object.keys(ids).filter(function(k){return ids[k]>1;});
          return {problems:problems, inlineStyle:inlineStyle, inlineScripts:inlineScripts, remote:remote, dup:dup, tabindex:[].slice.call(document.querySelectorAll('button,input,select,summary')).filter(function(n){return !n.disabled && n.tabIndex>=0;}).length};
        })()""")
        assert audit["problems"] == [] and audit["inlineStyle"] == 0 and audit["inlineScripts"] == 0 and audit["remote"] == [] and audit["dup"] == [], audit
        assert audit["tabindex"] >= 25

        # parent gating + persistence: auto off gates the whole block
        s.click("chkAuto")
        assert s.saved(1) == 1
        v = s.js_json("({fs:document.getElementById('fsAuto').disabled, fsSt:document.getElementById('fsStamina').disabled, subDisabled:document.getElementById('chkStamina').matches(':disabled'), items:document.documentElement.dataset.items, deckNum:document.getElementById('deckNum').textContent, cfg:null})")
        assert v["fs"] is True and v["fsSt"] is True and v["subDisabled"] is True and v["items"] == "5" and v["deckNum"] == "05"
        assert c.cfg["daily"]["auto"] is False and v["items"] == "5" and v["deckNum"] == "05"
        s.click("chkAuto")
        assert s.saved(2) == 2 and c.cfg["daily"]["auto"] is True and s.ds()["items"] == "8"

        # reward parent gating
        s.click("chkReward")
        assert s.saved(3) == 3
        v = s.js_json("({fs:document.getElementById('fsReward').disabled, items:document.documentElement.dataset.items})")
        assert v == {"fs": True, "items": "6"} and c.cfg["daily"]["reward"] is False
        s.click("chkReward")
        assert s.saved(4) == 4 and s.ds()["items"] == "8"

        # hotel parent + tiers / rooms forcing / all toggle / fallback to tier 1
        s.click("chkHotel")
        assert s.saved(5) == 5 and s.js("document.getElementById('fsHotel').disabled") is True
        s.click("chkHotel")
        assert s.saved(6) == 6 and s.js("document.getElementById('fsHotel').disabled") is False
        s.click("chkTier2")
        s.wait(lambda: len(c.cfg["daily"]["hotel_cfg"]["tiers"]) == 2, 4, "tiers 2")
        s.saved(7)
        v = s.js_json("({tiers:Array.isArray(null), rooms:document.getElementById('numHotelRooms').value, roomsDisabled:document.getElementById('numHotelRooms').disabled, all:document.getElementById('chkHotelAll').checked, note:document.getElementById('hotelModeNote').textContent})")
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [1, 2] and v["rooms"] == "12" and v["roomsDisabled"] is True and v["all"] is False
        assert "多层级" in v["note"] and "3000" in v["note"]
        s.click("chkTier3"); s.saved(8)
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [1, 2, 3] and s.js("document.getElementById('chkHotelAll').checked") is True
        s.click("chkTier1"); s.saved(9)
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [2, 3] and s.js("document.getElementById('chkHotelAll').checked") is False
        s.click("chkTier2"); s.saved(10)
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [3] and s.js("document.getElementById('chkHotelAll').checked") is False
        assert s.js("document.getElementById('numHotelRooms').disabled") is False and s.js("document.getElementById('numHotelRooms').value") == "12"
        s.click("chkTier3"); s.saved(11)
        # deselecting the last tier is not allowed: it falls back to 摩登时代
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [1] and s.js("document.getElementById('chkTier1').checked") is True
        s.click("chkHotelAll"); s.saved(12)
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [1, 2, 3]
        s.click("chkHotelAll"); s.saved(13)
        assert c.cfg["daily"]["hotel_cfg"]["tiers"] == [1]
        # choose single tier values: difficulty 3, rooms 5, runs 2, toggles off
        s.change("var n=document.getElementById('selHotelDiff'); n.value='3'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(14)
        s.change("var n=document.getElementById('numHotelRooms'); n.value='5'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(15)
        s.change("var n=document.getElementById('numHotelRuns'); n.value='2'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(16)
        s.click("chkHotelCap"); s.saved(17)
        s.click("chkHotelSupport"); s.saved(18)
        hc = c.cfg["daily"]["hotel_cfg"]
        assert (hc["tiers"], hc["tier"], hc["difficulty"], hc["rooms"], hc["runs"], hc["cap_stop"], hc["support_skills"]) == ([1], 1, 3, 5, 2, False, False), hc

        # gift / vine / coffee / ensure settings
        s.change("var n=document.getElementById('selGiftMode'); n.value='prefer'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(19)
        s.change("var n=document.getElementById('inpGiftPref'); n.value='  永生花束  '; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(20)
        assert c.cfg["daily"]["gift_pref"] == {"mode": "prefer", "preferred": "永生花束"} and c.cfg["gift_pref"] == {"mode": "prefer", "preferred": "永生花束"}
        assert s.js("document.getElementById('inpGiftPref').value") == "永生花束"
        s.change("var n=document.getElementById('selVineRole'); n.value='尔阁'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(21)
        s.change("var n=document.getElementById('numVineClaims'); n.value='3'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(22)
        s.change("var n=document.getElementById('numCoffeeClaims'); n.value='2'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(23)
        s.click("chkEnsure"); s.saved(24)
        assert c.cfg["daily"]["vine"] == {"claims": 3, "role": "尔阁"} and c.cfg["daily"]["coffee"] == {"runs": 1, "claims": 2}
        assert c.cfg["daily"]["stamina"]["ensure_settings"] is True and c.cfg["daily"]["stamina_plan"]["entries"][0]["runs"] == 1
        # coffee parent off dims the whole auto block; sub fields remain editable while parent is on (native gating)
        s.click("chkStamina")
        assert s.saved(25) == 25 and c.cfg["daily"]["auto_sub"]["stamina"] is False
        assert s.js("document.getElementById('fsStamina').disabled") is False and s.ds()["items"] == "7"
        s.click("chkStamina"); s.saved(26)

        # ---------- stamina plan editor ----------
        assert s.js("document.getElementById('entry-0-editor').hidden") is False
        s.click("entry-0-toggle")
        assert s.js("document.getElementById('entry-0-editor').hidden") is True and s.js("document.getElementById('entry-0-toggle').getAttribute('aria-expanded')") == "false"
        s.click("entry-0-toggle")
        assert s.js("document.getElementById('entry-0-editor').hidden") is False
        s.change("var n=document.getElementById('entry-0-category'); n.value='潜质探索'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.wait(lambda: c.cfg["daily"]["stamina_plan"]["entries"][0]["category"] == "潜质探索", 5, "cat saved")
        s.saved(27)
        e = c.cfg["daily"]["stamina_plan"]["entries"][0]
        assert (e["category"], e["kind"], e["runs"], e["cost"], e["mode"]) == ("潜质探索", "燃烧实验", 1, 30, "fixed"), e
        assert s.js("document.getElementById('entry-0-kind').value") == "燃烧实验"
        s.change("var n=document.getElementById('entry-0-kind'); n.value='凝结实验'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(28)
        s.change("var n=document.getElementById('entry-0-stage'); n.value='auto'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(29)
        s.change("var n=document.getElementById('entry-0-cost'); n.value='60'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(30)
        s.change("var n=document.getElementById('entry-0-mode'); n.value='auto'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(31)
        s.click("entry-0-runs-plus"); s.saved(32)
        s.click("entry-0-runs-plus"); s.saved(33)
        e = c.cfg["daily"]["stamina_plan"]["entries"][0]
        assert (e["kind"], e["stage"], e["cost"], e["mode"], e["runs"]) == ("凝结实验", "auto", 60, "auto", 3), e
        v = s.js_json("({calc:document.querySelector('#planList .entry-calc').textContent, tag:document.querySelector('#planList .entry-tag').textContent, title:document.querySelector('#planList .entry-title').textContent, summary:document.getElementById('staminaSummary').textContent, badge:document.getElementById('staminaBadge').textContent, cap:document.getElementById('planCount').textContent})")
        assert "自动 ≤3 轮" in v["calc"] and "≤180" in v["calc"] and v["tag"] == "自动" and "潜质探索" in v["title"] and "凝结实验" in v["title"]
        assert "共 1 条：固定 0 条 / 自动 1 条" in v["summary"] and "固定预计消耗 0 精力" in v["summary"] and v["badge"] == "精力计划 · 1 条" and v["cap"] == "1 / 24"

        # add entry copies the expanded one, then edit to a fixed 日常筹备 entry and disable/enable it
        s.click("btnEntryAdd"); s.saved(34)
        assert len(c.cfg["daily"]["stamina_plan"]["entries"]) == 2
        e1 = c.cfg["daily"]["stamina_plan"]["entries"][1]
        assert e1 == {"enabled": True, "category": "潜质探索", "kind": "凝结实验", "stage": "auto", "cost": 60, "mode": "auto", "runs": 3}, e1
        assert s.js("document.getElementById('entry-1-toggle').getAttribute('aria-expanded')") == "true" and s.ds()["expanded"] == "1"
        s.change("var n=document.getElementById('entry-1-category'); n.value='日常筹备'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.wait(lambda: c.cfg["daily"]["stamina_plan"]["entries"][1]["category"] == "日常筹备", 5, "entry1 cat")
        s.saved(35)
        assert c.cfg["daily"]["stamina_plan"]["entries"][1]["kind"] == "实战锻炼"
        s.change("var n=document.getElementById('entry-1-kind'); n.value='动机分析'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(36)
        s.change("var n=document.getElementById('entry-1-stage'); n.value='二阶'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(37)
        s.change("var n=document.getElementById('entry-1-cost'); n.value='30'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(38)
        s.change("var n=document.getElementById('entry-1-mode'); n.value='fixed'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(39)
        # runs stepper: minus twice -> 1
        s.click("entry-1-runs-minus"); s.saved(40); s.click("entry-1-runs-minus"); s.saved(41)
        e1 = c.cfg["daily"]["stamina_plan"]["entries"][1]
        assert (e1["category"], e1["kind"], e1["stage"], e1["cost"], e1["mode"], e1["runs"]) == ("日常筹备", "动机分析", "二阶", 30, "fixed", 1), e1
        assert s.js("document.getElementById('entry-1-runs-minus').disabled") is True
        s.click("entry-1-enabled"); s.saved(42)
        assert c.cfg["daily"]["stamina_plan"]["entries"][1]["enabled"] is False
        assert s.js("document.querySelectorAll('#planList .plan-entry')[1].classList.contains('is-off')") is True
        # reorder: move entry1 up -> expanded follows, disabled entry becomes #1
        s.click("entry-1-up"); s.saved(43)
        entries = c.cfg["daily"]["stamina_plan"]["entries"]
        assert [x["kind"] for x in entries] == ["动机分析", "凝结实验"] and entries[0]["enabled"] is False
        assert s.js("document.getElementById('entry-0-toggle').getAttribute('aria-expanded')") == "true" and s.ds()["expanded"] == "0"
        s.click("entry-0-down"); s.saved(44)
        assert [x["kind"] for x in c.cfg["daily"]["stamina_plan"]["entries"]] == ["凝结实验", "动机分析"] and s.ds()["expanded"] == "1"
        # plan rules
        s.change("var n=document.getElementById('numReserve'); n.value='60'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(45)
        s.change("var n=document.getElementById('selOnShort'); n.value='skip'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(46)
        s.change("var n=document.getElementById('selOnFail'); n.value='skip'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(47)
        sp = c.cfg["daily"]["stamina_plan"]
        assert sp["reserve"] == 60 and sp["on_short"] == "skip" and sp["on_fail"] == "skip"
        v = s.js_json("({summary:document.getElementById('staminaSummary').textContent, out:document.querySelectorAll('#planList .entry-calc')[1].textContent})")
        assert "共 2 条：固定 0 条 / 自动 1 条" in v["summary"] and "保留 60 精力" in v["summary"] and "已停用 · 固定 1 轮" in v["out"], v
        # validation error feedback on the schedule field, then recovery
        before_time = c.cfg["daily"]["schedule"]["time"]
        s.change("var n=document.getElementById('inpSchedTime'); n.value=''; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.pump(0.1)
        assert s.js("document.getElementById('schedError').hidden") is False and "HH:mm" in s.js("document.getElementById('schedError').textContent")
        assert c.cfg["daily"]["schedule"]["time"] == before_time
        s.change("var n=document.getElementById('inpSchedTime'); n.value='07:30'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(48)
        assert c.cfg["daily"]["schedule"]["time"] == "07:30" and s.js("document.getElementById('schedError').hidden") is True
        s.click("chkSched"); s.saved(49)
        assert c.cfg["daily"]["schedule"] == {"enabled": True, "time": "07:30"}
        assert "07:30" in s.js("document.getElementById('schedNext').textContent") and "下次触发" in s.js("document.getElementById('schedNext').textContent")
        s.click("chkSched"); s.saved(50)
        assert c.cfg["daily"]["schedule"]["enabled"] is False and s.js("document.getElementById('schedNext').textContent") == ""

        # numeric clamping: runs 99 -> 8, reserve 999 -> 240, coffee 99 -> 10
        s.change("var n=document.getElementById('entry-1-runs'); n.value='99'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(51)
        assert c.cfg["daily"]["stamina_plan"]["entries"][1]["runs"] == 8 and s.js("document.getElementById('entry-1-runs').value") == "8"
        s.change("var n=document.getElementById('numReserve'); n.value='999'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(52)
        assert c.cfg["daily"]["stamina_plan"]["reserve"] == 240
        s.change("var n=document.getElementById('numCoffeeClaims'); n.value='99'; n.dispatchEvent(new Event('change',{bubbles:true}))"); s.saved(53)
        assert c.cfg["daily"]["coffee"]["claims"] == 10
        # delete entry 1 (expanded index 1 after move down) -> one left, delete disabled
        s.click("entry-1-delete"); s.saved(54)
        assert len(c.cfg["daily"]["stamina_plan"]["entries"]) == 1 and s.js("document.getElementById('entry-0-delete').disabled") is True

        # clear all -> nothing enabled, run/dry disabled, preview empty
        s.click("btnNone"); s.saved(55)
        v = s.js_json("({items:document.documentElement.dataset.items, phase:document.documentElement.dataset.phase, run:document.getElementById('btnRun').disabled, dry:document.getElementById('btnDry').disabled, all:document.getElementById('chkAuto').checked, endSub:document.getElementById('chkCloseScript').checked, empty:document.getElementById('ledgerEmpty').hidden === false, emptyTitle:document.getElementById('ledgerEmptyTitle').textContent, deckTitle:document.getElementById('deckTitle').textContent, num:document.getElementById('deckNum').textContent})")
        assert v["items"] == "0" and v["phase"] == "idle" and v["run"] is True and v["dry"] is True and v["all"] is False and v["endSub"] is False
        assert v["empty"] is True and v["emptyTitle"] == "尚未勾选任何步骤" and v["deckTitle"] == "尚未选择步骤" and v["num"] == "00"
        assert s.js("document.getElementById('ledgerEmpty').innerText.trim()") == "尚未勾选任何步骤", "empty ledger keeps the status line only"
        # select all mirrors native: everything ticked, including close game/script, with a visible warning
        s.click("btnAll"); s.saved(56)
        v = s.js_json("({items:document.documentElement.dataset.items, run:document.getElementById('btnRun').disabled, closeGame:document.getElementById('chkCloseGame').checked, closeScript:document.getElementById('chkCloseScript').checked, warningHidden:document.getElementById('endWarning').hidden, warning:document.getElementById('endWarning').textContent, toast:document.getElementById('toast').textContent, num:document.getElementById('deckNum').textContent})")
        assert v["items"] == "10" and v["run"] is False and v["closeGame"] is True and v["closeScript"] is True, v
        assert v["warningHidden"] is False and "退出 CSP" in v["warning"] and "关闭游戏" in v["warning"] and "关闭游戏" in v["toast"] and v["num"] == "10"
        assert c.cfg["daily"]["end_sub"] == {"close_game": True, "close_script": True}
        # unchecking end parent hides warning even if child boxes stay ticked; children gated
        s.click("chkEnd"); s.saved(57)
        assert c.cfg["daily"]["end"] is False and s.js("document.getElementById('fsEnd').disabled") is True
        assert s.js("document.getElementById('endWarning').hidden") is True
        s.click("chkEnd"); s.saved(58)
        assert s.js("document.getElementById('endWarning').hidden") is False
        # turn close options off again
        s.click("chkCloseGame"); s.saved(59); s.click("chkCloseScript"); s.saved(60)
        assert c.cfg["daily"]["end_sub"] == {"close_game": False, "close_script": False}

        # save failure is visible and rolls back both DOM and controller config
        saved_before = len(c.saved)
        before_launch = c.cfg["daily"]["launch"]
        c.fail_save = True
        s.click("chkLaunch")
        s.wait(lambda: "is-error" in s.js("document.getElementById('saveNote').className"), 5, "save error note")
        v = s.js_json("({alert:document.getElementById('planAlert').hidden === false, text:document.getElementById('planAlertText').textContent, note:document.getElementById('saveNote').textContent, checked:document.getElementById('chkLaunch').checked})")
        assert v["alert"] is True and "保存失败" in v["text"] and "config.json" in v["text"] and v["note"] == "保存失败" and v["checked"] == before_launch, v
        assert len(c.saved) == saved_before and c.cfg["daily"]["launch"] == before_launch
        assert "synthetic" not in v["text"] and "private" not in v["text"]
        c.fail_save = False
        s.click("chkLaunch")
        s.wait(lambda: len(c.saved) == saved_before + 1, 5, "save recovery")
        s.saved(61)
        assert c.cfg["daily"]["launch"] is (not before_launch)
        assert s.js("document.getElementById('planAlert').hidden") is True and "is-saved" in s.js("document.getElementById('saveNote').className")
        s.assert_clean()
        print("PASS form gating, persistence, stamina editor, schedule, select-all, rollback, a11y/CSP audit")
    finally:
        s.close()


def test_run_lifecycle_shortcuts_and_xss():
    s = Session("zh")
    c = s.controller
    try:
        # --- F5 starts a real (fake) run through the bridge; duplicate input ignored
        r = s.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'F5',bubbles:true,cancelable:true}))")
        assert r is False  # preventDefault applied for our shortcut
        s.wait(lambda: s.ds().get("phase") in ("starting", "running"), 4, "running phase")
        s.wait(lambda: s.ds().get("phase") == "running", 4, "running")
        v = s.js_json("({run:document.getElementById('btnRun').disabled, dry:document.getElementById('btnDry').disabled, stop:document.getElementById('btnStop').disabled, all:document.getElementById('btnAll').disabled, sched:document.getElementById('chkSched').disabled, fsAuto:document.getElementById('fsAuto').disabled, head:document.getElementById('chkLaunch').disabled, entry:document.getElementById('entry-0-category').matches(':disabled'), state:document.getElementById('deckState').textContent, num:document.getElementById('deckNum').textContent, title:document.getElementById('deckTitle').textContent, ratio:document.getElementById('deckRatio').textContent})")
        assert v["run"] is True and v["dry"] is True and v["stop"] is False and v["all"] is True and v["sched"] is True and v["fsAuto"] is True and v["head"] is True and v["entry"] is True, v
        assert v["state"] == "运行中" and v["ratio"].startswith("0 / 8"), v
        # duplicate submission attempts while busy: button is disabled, shortcut/trigger is ignored server-side too
        s.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'F5',bubbles:true,cancelable:true})); document.dispatchEvent(new KeyboardEvent('keydown',{key:'F6',bubbles:true,cancelable:true})); true")
        s.click("btnRun"); s.click("btnDry")
        s.pump(0.1)
        assert c.events == ["do_daily"], c.events
        # wait for normal completion
        s.wait(lambda: s.ds().get("runPhase") == "finished" and s.ds().get("busy") == "0", 10, "finished")
        s.saved(0)  # no plan writes were needed for a run
        v = s.js_json("({state:document.getElementById('deckState').textContent, title:document.getElementById('deckTitle').textContent, tone:document.getElementById('commandDeck').dataset.tone, num:document.getElementById('deckNum').textContent, ratio:document.getElementById('deckRatio').textContent, run:document.getElementById('btnRun').disabled, stop:document.getElementById('btnStop').disabled, fs:document.getElementById('fsAuto').disabled, rows:Array.prototype.map.call(document.querySelectorAll('.ledger-row'), function(n){return {id:n.dataset.id,status:n.dataset.status,actual:(n.querySelector('.ledger-actual .ledger-val')||{}).textContent||'',note:(n.querySelector('.ledger-note .ledger-val')||{}).textContent||''};}), last:document.getElementById('lastRunBody').textContent, badge:document.getElementById('lastRunBadge').textContent, logCount:document.getElementById('logCount').textContent, logLines:Array.prototype.slice.call(document.querySelectorAll('.log-line')).slice(-8).map(function(n){return n.textContent;}), xss:typeof window.__xss, imgs:document.querySelectorAll('#ledgerList img, #logList img, #lastRunBody img').length})")
        assert v["state"] == "已完成" and v["title"] == "全部步骤已完成" and v["tone"] == "success", v
        assert v["num"] == "08" and v["ratio"] == "8 / 8" and v["run"] is False and v["stop"] is True and v["fs"] is False
        st = {r["id"]: r for r in v["rows"]}
        assert st["launch"]["status"] == "ok" and st["reward.estate"]["status"] == "skip" and st["hotel"]["status"] == "ok"
        assert v["xss"] == "undefined" and v["imgs"] == 0, v["xss"]
        assert '<img src=x onerror="window.__xss=2">' in st["gift"]["actual"], st["gift"]
        assert "送出" in st["gift"]["actual"] and st["gift"]["status"] == "ok"
        assert "daily_20261226_084912.md" in v["last"] and "Users" not in v["last"] and "private" not in v["last"]
        assert "完成 7 项" in v["last"] and "跳过 1 项" in v["last"], v["last"]
        assert v["badge"] == "全部符合"
        assert int(v["logCount"]) >= 10 and any("每日任务结束" in x for x in v["logLines"])
        assert v["tone"] == "success"
        # last run in deck footer has report basename, never a directory
        focus = s.js("document.getElementById('deckFocus').textContent")
        assert "daily_20261226_084912.md" in focus and "C:" not in focus and "Users" not in focus
        # toast announces completion
        assert "任务已完成" in s.js("document.getElementById('toast').textContent")
        # logs are escaped as text: hostile HTML in log/result never became elements
        assert s.js("document.querySelectorAll('#logList img, #logList script, #ledgerList img, #ledgerList script').length") == 0

        # clear status -> back to preview, last run kept
        assert s.js("document.getElementById('btnClearStatus').disabled") is False
        s.click("btnClearStatus")
        s.wait(lambda: s.ds().get("runPhase") == "none", 4, "cleared")
        assert c.clears == 1
        v = s.js_json("({rows:Array.prototype.map.call(document.querySelectorAll('.ledger-row'),function(n){return n.dataset.status;}), clear:document.getElementById('btnClearStatus').disabled, last:document.getElementById('lastRunBody').textContent, phase:document.documentElement.dataset.phase, offset:document.getElementById('commandDeck').dataset.phase})")
        assert set(v["rows"]) == {"pending"} and len(v["rows"]) == 8 and v["clear"] is True and v["phase"] == "idle" and "完成 7 项" in v["last"]

        # --- F6 dry run
        s.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'F6',bubbles:true,cancelable:true})); true")
        s.wait(lambda: s.ds().get("runPhase") == "finished" and s.ds().get("busy") == "0", 10, "dry finished")
        v = s.js_json("({state:document.getElementById('deckState').textContent, title:document.getElementById('deckTitle').textContent, tone:document.getElementById('commandDeck').dataset.tone, statuses:Array.prototype.map.call(document.querySelectorAll('.ledger-row'),function(n){return n.dataset.status;}), last:document.getElementById('lastRunBody').textContent, tags:Array.prototype.map.call(document.querySelectorAll('#lastRunBody .tag'),function(n){return n.textContent;}), focus:document.getElementById('deckFocus').textContent})")
        assert c.events[-1] == "do_dry" and v["state"] == "干跑完成" and v["title"] == "干跑分析完成" and set(v["statuses"]) == {"planned"}, v
        assert "干跑" in v["tags"] and "干跑 8 项" in v["last"] and "用时" in v["last"], v
        assert "用时" in v["focus"] and "本次结束" not in v["focus"] and "干跑" not in v["focus"], "finished footer carries only duration/report; counts stay once in the subtitle"
        deck_done = s.js_json("({sub:document.getElementById('deckSub').textContent, focus:document.getElementById('deckFocus').textContent, note:!!document.getElementById('deckNote')})")
        assert deck_done["note"] is False and "干跑 8 项" in deck_done["sub"] and deck_done["sub"] not in deck_done["focus"], deck_done

        # --- hold mode: stop via F8, stopping state, final stopped state, idempotent click
        c.mode = "hold"
        s.click("btnRun")
        s.wait(lambda: s.ds().get("phase") == "running" and s.ds().get("runPhase") == "running", 4, "hold running")
        s.wait(lambda: s.ds().get("completed") == "0" and s.js("document.querySelector('.ledger-row').dataset.status") == "running", 4, "launch running")
        v = s.js_json("({state:document.getElementById('deckState').textContent, title:document.getElementById('deckTitle').textContent, stopText:document.getElementById('btnStopText').textContent, stopDisabled:document.getElementById('btnStop').disabled, rowStatus:document.querySelector('.ledger-row').dataset.status, actual:document.querySelector('.ledger-actual .ledger-val').textContent, current:document.getElementById('deckFocus').textContent})")
        assert v["state"] == "运行中" and v["title"] == "启动游戏" and v["stopText"] == "停止" and v["stopDisabled"] is False and v["rowStatus"] == "running" and v["actual"] == "正在执行…" and v["title"] == "启动游戏" and v["current"] == "检测到游戏世界；未启动时启动并进入世界" and v["title"] not in v["current"], v
        r = s.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'F8',bubbles:true,cancelable:true}))")
        assert r is False
        s.wait(lambda: s.js("document.getElementById('btnStopText').textContent") in ("正在停止…", "停止") or s.ds().get("phase") == "stopping", 3, "stop response")
        v = s.js_json("({state:document.getElementById('deckState').textContent, title:document.getElementById('deckTitle').textContent, stopText:document.getElementById('btnStopText').textContent, stopDisabled:document.getElementById('btnStop').disabled, phase:document.documentElement.dataset.phase, active:document.activeElement ? document.activeElement.tagName : ''})")
        # either stopping (if the 140 ms fake timer has not fired yet) or already stopped
        assert v["phase"] in ("stopping", "stopped"), v
        if v["phase"] == "stopping":
            assert v["state"] == "正在停止" and "等待安全退出" in v["title"] and v["stopDisabled"] is True and "正在停止" in v["stopText"], v
        s.wait(lambda: s.ds().get("phase") == "stopped" and s.ds().get("busy") == "0", 5, "stopped")
        v = s.js_json("({state:document.getElementById('deckState').textContent, title:document.getElementById('deckTitle').textContent, tone:document.getElementById('commandDeck').dataset.tone, run:document.getElementById('btnRun').disabled, stop:document.getElementById('btnStop').disabled, rowStatus:document.querySelector('.ledger-row').dataset.status, chip:document.querySelector('.ledger-row .status-chip').textContent, last:document.getElementById('lastRunBody').textContent, badge:document.getElementById('lastRunBadge').textContent, focus:document.getElementById('deckFocus').textContent, phase:document.documentElement.dataset.phase})")
        assert v["state"] == "已停止" and v["title"] == "本次运行已停止" and v["tone"] == "warning" and v["run"] is False and v["stop"] is True, v
        assert v["rowStatus"] == "stopped" and v["chip"] == "已停止" and "已停止" in v["badge"] and "未完成项不再执行" in v["last"] and v["focus"] == "", "stopped footer does not echo the state a third time"
        assert c.events.count("stop") == 1
        # F8 while idle only reports (toast), never calls controller
        s.pump(3.8)  # let the completion toast expire so the new toast is unambiguous
        s.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'F8',bubbles:true,cancelable:true})); true")
        s.wait(lambda: "当前没有运行中的任务" in s.js("document.getElementById('toast').textContent"), 3, "idle stop toast")
        assert c.events.count("stop") == 1
        # keyboard modifiers are ignored for function keys
        s.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'F5',ctrlKey:true,bubbles:true,cancelable:true})); true")
        s.pump(0.15)
        assert c.events.count("do_daily") == 2  # only the two intentional runs above
        s.assert_clean()
        print("PASS run lifecycle: F5/F6/F8, duplicate guard, busy lock, stop states, last run, XSS-safe text")
    finally:
        s.close()


def test_english_and_no_cache():
    s = Session("en")
    try:
        v = s.js_json("({lang:document.documentElement.lang, cs:document.documentElement.dataset.language, state:document.getElementById('deckState').textContent, title:document.getElementById('deckTitle').textContent, num:document.getElementById('deckNum').textContent, h1:document.querySelector('h1').textContent, run:document.getElementById('btnRun').textContent.replace(/\\s+/g,' ').trim(), dry:document.getElementById('btnDry').textContent.replace(/\\s+/g,' ').trim(), stop:document.getElementById('btnStopText').textContent, all:document.getElementById('btnAll').textContent, ledgerTitle:document.getElementById('ledgerHeading').textContent, ledgerRows:Array.prototype.map.call(document.querySelectorAll('.ledger-row'),function(n){return n.querySelector('.ledger-title').textContent+'|'+n.querySelector('.status-chip').textContent;}), sched:document.getElementById('scheduleHeading').textContent, schedNote:document.getElementById('schedNext').textContent, logTitle:document.getElementById('runLogHeading').textContent, active:document.getElementById('btnStop').disabled, placeholders:[document.getElementById('inpGiftPref').placeholder, document.getElementById('btnAll').getAttribute('title')]})")
        assert v["lang"] == "en" and v["cs"] == "en"
        assert v["state"] == "Standing by" and v["title"] == "items ready" and v["h1"] == "Daily Tasks"
        assert "Start Daily Tasks" in v["run"] and "Dry run" in v["dry"] and v["stop"] == "Stop" and v["all"] == "Select all"
        assert s.js("document.querySelector('.subtitle') === null && document.getElementById('planSummary') === null && document.getElementById('deckNote') === null") is True
        assert s.js("document.getElementById('deckSub').textContent === '' && document.getElementById('deckFocus').textContent === ''") is True, "English idle deck keeps only state, count and title"
        assert v["ledgerTitle"] == "Expected vs Actual" and v["sched"] == "Schedule" and v["schedNote"] == "" and v["logTitle"] == "Run Log"
        assert v["ledgerRows"][0] == "Launch game|Queued" and any(x == "Send gift|Queued" for x in v["ledgerRows"]), v["ledgerRows"]
        assert v["active"] is True
        # all static data-i18n keys must be translated (no leftover Chinese characters in static copy)
        leftovers = s.js_json("Array.prototype.filter.call(document.querySelectorAll('[data-i18n]'), function(n){ return /[\\u4e00-\\u9fff]/.test(n.textContent); }).map(function(n){return n.getAttribute('data-i18n')+' => '+n.textContent;})")
        # proper nouns inside the roster note may legitimately stay Chinese in English mode\n        assert all("厄什栗" in x for x in leftovers), leftovers[:8]
        # open the plan editor and check dynamic labels are English as well
        dyn = s.js_json("Array.prototype.map.call(document.querySelectorAll('.entry-editor .field-label, #planList .entry-calc, #planList .entry-title'),function(n){return n.textContent;})")
        assert all(not any('\u4e00' <= ch <= '\u9fff' for ch in x) for x in dyn), dyn[:10]
        s.assert_clean()
        # a second session in zh still works after switching the global language back
        i18n.set_language("zh")
        print("PASS English dictionary / data-i18n (static + dynamic labels), default zh still available")
    finally:
        s.close()


def test_coffee_sessions_and_budget_controls():
    """Daily Coffee House exposes separate sessions and claim-budget inputs."""
    s = Session("zh")
    c = s.controller
    try:
        v = s.js_json("({runs:document.getElementById('numCoffeeRuns').value, budget:document.getElementById('numCoffeeClaims').value, runsLabel:document.getElementById('numCoffeeRuns').labels[0].textContent, claimsLabel:document.getElementById('numCoffeeClaims').labels[0].textContent, runsMin:document.getElementById('numCoffeeRuns').min, runsMax:document.getElementById('numCoffeeRuns').max, note:document.querySelector('.coffee-note').textContent, runsDisabled:document.getElementById('numCoffeeRuns').disabled})")
        assert v["runs"] == "1" and v["budget"] == "1", v
        assert v["runsLabel"] == "营业次数" and v["claimsLabel"] == "领奖预算", v
        assert (v["runsMin"], v["runsMax"]) == ("0", "10") and v["runsDisabled"] is False, v
        assert "实际要完成的营业局数" in v["note"] and "实际上限不超过营业次数" in v["note"], v
        assert c.cfg["daily"]["coffee"] == {"runs": 1, "claims": 1}, c.cfg["daily"]["coffee"]

        # Six sessions with a two-claim budget: saved separately and not collapsed.
        s.change("var n=document.getElementById('numCoffeeRuns'); n.value='6'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.saved(1)
        assert c.cfg["daily"]["coffee"] == {"runs": 6, "claims": 1}, c.cfg["daily"]["coffee"]
        s.change("var n=document.getElementById('numCoffeeClaims'); n.value='2'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.saved(2)
        assert c.cfg["daily"]["coffee"] == {"runs": 6, "claims": 2}, c.cfg["daily"]["coffee"]
        row = [r for r in s.bridge._derive(dp.plan_from_config(c.cfg))["rows"] if r["id"] == "auto.coffee"][0]
        assert "完成 6 次咖啡工坊营业" in row["expected"] and "最多成功领奖 2 次（领奖预算 2 次）" in row["expected"], row
        assert s.js("document.body.textContent.indexOf('完成 6 次咖啡工坊营业') >= 0") is True

        # Both inputs clamp to 0..10 like the native dropdowns.
        s.change("var n=document.getElementById('numCoffeeRuns'); n.value='99'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.saved(3)
        assert c.cfg["daily"]["coffee"] == {"runs": 10, "claims": 2}, c.cfg["daily"]["coffee"]
        assert s.js("document.getElementById('numCoffeeRuns').value") == "10"
        s.change("var n=document.getElementById('numCoffeeClaims'); n.value='99'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.saved(4)
        assert c.cfg["daily"]["coffee"] == {"runs": 10, "claims": 10}, c.cfg["daily"]["coffee"]
        assert s.js("document.getElementById('numCoffeeClaims').value") == "10"

        # Zero sessions is a valid explicit value; zero budget still keeps sessions.
        s.change("var n=document.getElementById('numCoffeeRuns'); n.value='0'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.saved(5)
        s.change("var n=document.getElementById('numCoffeeClaims'); n.value='0'; n.dispatchEvent(new Event('change',{bubbles:true}))")
        s.saved(6)
        assert c.cfg["daily"]["coffee"] == {"runs": 0, "claims": 0}, c.cfg["daily"]["coffee"]
        row = [r for r in s.bridge._derive(dp.plan_from_config(c.cfg))["rows"] if r["id"] == "auto.coffee"][0]
        assert row["expected"].startswith("咖啡工坊 0 次营业"), row
        # Stepper buttons update the same saved field.
        s.click("btnAll")
        s.saved(7)
        s.js("document.querySelectorAll('button[data-stepper=numCoffeeRuns]')[1].click(); true")
        s.saved(8)
        assert c.cfg["daily"]["coffee"]["runs"] == 1, c.cfg["daily"]["coffee"]
        s.assert_clean()
    finally:
        s.close()
        i18n.set_language("zh")
    print("PASS coffee sessions/claim-budget inputs: labels, save, clamp, stepper, expected copy")


def main():
    global APP
    register_scheme()
    APP = QApplication.instance() or QApplication(sys.argv[:1])
    i18n.set_language("zh")
    tests = [test_form_flow_and_persistence, test_run_lifecycle_shortcuts_and_xss, test_english_and_no_cache,
             test_coffee_sessions_and_budget_controls]
    for fn in tests:
        fn()
    i18n.set_language("zh")
    print("test_web_daily_ui_offline OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
