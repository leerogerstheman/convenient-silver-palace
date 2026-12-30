"""Real Qt WebEngine offline render + interaction test for the HTML gacha page.

Run with the isolated PySide6-WebEngine environment (never the user's running GUI):

    F:\\bsp\\_research\\webengine-spike\\venv\\Scripts\\python.exe tools\\test_web_gacha_render.py

It loads ``web/gacha.html`` through a private ``csp://app`` whitelist handler with
the strict CSP meta tag, registers ``gui.web_gacha_bridge.GachaWebBridge`` as
``cspGacha`` (the same class the production host will use) over a synthetic
history in a temporary directory, and drives the page with real DOM clicks,
keyboard events and QWebChannel round-trips.  Screenshots and a JSON evidence
report are written to ``F:\\bsp\\_research\\ui-gacha-build``.  Only synthetic data
and temporary files are used; the real config, save and game are never touched.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
OUTDIR_DEFAULT = r"F:\bsp\_research\ui-gacha-build"
os.environ.setdefault("SP_NO_HOTKEY", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")  # make the scale explicit and reproducible
if "--smoke" not in sys.argv:
    os.environ.setdefault("QT_SCALE_FACTOR", "1")  # main run: 1 CSS px == 1 physical px

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, QSize, QUrl, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWebChannel import QWebChannel  # noqa: E402
from PySide6.QtWebEngineCore import (  # noqa: E402
    QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler,
)
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402

from gui.web_gacha_bridge import (  # noqa: E402
    GachaWebBridge, NativeGachaController, POOLS, build_view,
)
from tasks import gacha  # noqa: E402
import gui.web_gacha_bridge as wgb  # noqa: E402

SCHEME = b"csp"
HOST = "app"
WEB_ROOT = os.path.join(ROOT, "web")
WEB_FILES = {
    "gacha.html": "text/html; charset=utf-8",
    "gacha.css": "text/css; charset=utf-8",
    "gacha.js": "text/javascript; charset=utf-8",
    "qwebchannel.js": "text/javascript; charset=utf-8",
    "backdrop.css": "text/css; charset=utf-8",
    "backdrop.js": "text/javascript; charset=utf-8",
    "csp_theme.css": "text/css; charset=utf-8",
    "csp_theme.js": "text/javascript; charset=utf-8",
    "csp_theme_light_gacha.css": "text/css; charset=utf-8",
}
_SCHEME_REGISTERED = False
APP = None


def _load_page_i18n():
    """Read the page's own zh/en dictionary so assertions track copy edits."""
    script = ("const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');"
              "const m=s.match(/var I18N = (\\{[\\s\\S]*?\\n  \\});/);"
              "process.stdout.write(JSON.stringify(eval('('+m[1]+')')));")
    out = subprocess.check_output(["node", "-e", script, os.path.join(WEB_ROOT, "gacha.js")],
                                  text=True, encoding="utf-8", timeout=20)
    return json.loads(out)


_DICT = _load_page_i18n()
ZH = _DICT["zh"]
EN = _DICT["en"]


def zh(key, **vars_):
    text = ZH[key]
    for name in vars_:
        text = text.replace("{" + name + "}", str(vars_[name]))
    return text


def en(key, **vars_):
    text = EN[key]
    for name in vars_:
        text = text.replace("{" + name + "}", str(vars_[name]))
    return text


# =========================================================================== scheme host
def register_scheme():
    """Register csp:// through the production web_host helper (before QApplication)."""
    global _SCHEME_REGISTERED
    if _SCHEME_REGISTERED:
        return
    from gui.web_host import register_web_scheme
    register_web_scheme()
    _SCHEME_REGISTERED = True


# The tested host is the shipped gacha host (gui/web_gacha_host.py), not a copy.
from gui.web_gacha_host import GachaWebHost  # noqa: E402


def allowed(url: QUrl) -> bool:
    return url.scheme() == "csp" and url.host() == HOST and url.path().lstrip("/") in WEB_FILES


class Handler(QWebEngineUrlSchemeHandler):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.served = []

    def requestStarted(self, job):  # noqa: N802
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


class Interceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.requests = []
        self.blocked = []

    def interceptRequest(self, info):  # noqa: N802
        url = info.requestUrl()
        ok = allowed(url)
        rec = {"url": url.toString(), "scheme": url.scheme(), "host": url.host(), "allowed": ok}
        if len(self.requests) < 300:
            self.requests.append(rec)
        if not ok:
            info.block(True)
            if len(self.blocked) < 100:
                self.blocked.append(rec)


class Page(QWebEnginePage):
    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console = []
        self.blocked_nav = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
        ok = allowed(url)
        if not ok:
            self.blocked_nav.append(url.toString())
        return ok

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):  # noqa: N802
        if len(self.console) < 200:
            self.console.append({"level": str(level), "message": str(message)[:600],
                                 "line": int(lineNumber), "source": str(sourceID)[-40:]})


class GachaHost(GachaWebHost):
    """Harness adapter: shipped GachaWebHost + harness-selected controller/language."""

    def __init__(self, controller, language="zh", width=1440, height=900):
        bridge = GachaWebBridge(controller, language_getter=lambda: language)
        super().__init__(bridge, None)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("CSP Gacha QA (synthetic)")
        self.resize(int(width), int(height))
        self.page.console = self.page.console_messages
        self.page.blocked_nav = self.page.blocked_navigations


# =========================================================================== pump / js
def pump(seconds=0.05):
    end = time.time() + seconds
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.004)


def wait_until(fn, timeout=15.0, interval=0.03, what="condition"):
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
    raise AssertionError(f"timeout waiting for {what}; last={last!r}")


def run_js(host, expr, timeout=10.0):
    box = {"done": False, "value": None}

    def cb(value):
        box["value"] = value
        box["done"] = True

    host.page.runJavaScript(expr, cb)
    wait_until(lambda: box["done"], timeout=timeout, what="runJavaScript " + expr[:70].replace("\n", " "))
    return box["value"]


def jj(host, expr, timeout=10.0):
    raw = run_js(host, "JSON.stringify(" + expr + ")", timeout)
    return json.loads(raw) if raw is not None else None


def wait_js(host, expr, pred, timeout=10.0, what=None):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        last = jj(host, expr)
        if pred(last):
            return last
        pump(0.04)
    raise AssertionError(f"timeout waiting for JS state {what or expr[:80]}; last={last!r}")


CHECKS = []


def check(cond, name, detail=""):
    if not cond:
        raise AssertionError(f"CHECK FAILED: {name} :: {detail}")
    CHECKS.append(name)


def wait_ready(host, timeout=30.0):
    wait_until(lambda: jj(host, "document.documentElement.dataset.ready") in ("1", "error"),
               timeout=timeout, what="page boot")
    state = jj(host, "({ready:document.documentElement.dataset.ready,bridge:document.documentElement.dataset.bridge,"
                     "title:document.title})")
    if state["ready"] != "1":
        diag = {"state": state, "console": host.page.console[-8:],
                "served": host.handler.served[-8:], "blocked": host.interceptor.blocked[:5]}
        raise AssertionError("gacha page failed to boot: " + json.dumps(diag, ensure_ascii=False))
    pump(0.18)


def close_host(host):
    try:
        host.close()
        host.deleteLater()
    except Exception:
        pass
    pump(0.35)


LAYOUT_JS = r"""(function(){
  var de=document.documentElement, body=document.body, salon=document.querySelector('.salon');
  var rs=document.getElementById('recordsScroll'), table=document.getElementById('recordsTable');
  function R(el){var r=el.getBoundingClientRect();return {left:Math.round(r.left),right:Math.round(r.right),top:Math.round(r.top),bottom:Math.round(r.bottom),width:Math.round(r.width),height:Math.round(r.height)};}
  var offenders=[];
  var els=document.querySelectorAll('.salon *');
  for (var i=0;i<els.length;i++){
    var el=els[i]; var r=el.getBoundingClientRect();
    if (r.width===0 && r.height===0) continue;
    if (el.closest('.lane-track') || el.closest('.records-scroll')) continue;
    var cs=getComputedStyle(el);
    if (cs.position==='fixed') continue;
    if (el.classList.contains('sr-only')) continue;
    var clippedBy=null;
    for (var a=el.parentElement; a && a!==salon; a=a.parentElement){ var acs=getComputedStyle(a); if (acs.overflowX !== 'visible'){ clippedBy=a; break; } }
    if (clippedBy) continue;
    if (r.right > de.clientWidth + 1 || r.left < -1) {
      offenders.push((el.id||el.className||el.tagName)+':'+Math.round(r.right));
      if (offenders.length>10) break;
    }
  }
  var tracks=Array.from(document.querySelectorAll('.lane-track')).map(function(t){return {clientWidth:t.clientWidth,scrollWidth:t.scrollWidth,bars:t.querySelectorAll('.gold-bar').length};});
  var r=null;
  if(rs && table){ var rr=rs.getBoundingClientRect(), tr=table.getBoundingClientRect(); r={rsLeft:Math.round(rr.left),rsRight:Math.round(rr.right),tableLeft:Math.round(tr.left),tableRight:Math.round(tr.right),tableWidth:Math.round(tr.width)}; }
  return {
    dpr: window.devicePixelRatio, vw: window.innerWidth, vh: window.innerHeight,
    docClientWidth: de.clientWidth, docScrollWidth: de.scrollWidth, bodyScrollWidth: body.scrollWidth,
    salonClientWidth: salon.clientWidth, salonScrollWidth: salon.scrollWidth, salonClientHeight: salon.clientHeight, salonScrollHeight: salon.scrollHeight,
    rsClientWidth: rs.clientWidth, rsScrollWidth: rs.scrollWidth, rsClientHeight: rs.clientHeight, rsScrollHeight: rs.scrollHeight,
    table: r, tracks: tracks, offenders: offenders,
    rows: document.querySelectorAll('#recordsBody tr:not(.group-row):not(.empty-row)').length,
    groupRows: document.querySelectorAll('#recordsBody tr.group-row').length,
    activeElement: document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : null
  };
})()"""


def layout_of(host):
    return jj(host, LAYOUT_JS)


def assert_no_horizontal_overflow(layout, label, allow_inner_scroll=True):
    check(layout["docScrollWidth"] <= layout["docClientWidth"] + 1, f"{label}: document has no horizontal overflow",
          f"{layout['docScrollWidth']} > {layout['docClientWidth']}")
    check(layout["bodyScrollWidth"] <= layout["docClientWidth"] + 1, f"{label}: body has no horizontal overflow",
          f"{layout['bodyScrollWidth']} > {layout['docClientWidth']}")
    check(layout["salonScrollWidth"] <= layout["salonClientWidth"] + 1, f"{label}: main surface has no horizontal overflow",
          f"{layout['salonScrollWidth']} > {layout['salonClientWidth']}")
    check(not layout["offenders"], f"{label}: no element escapes the viewport", str(layout["offenders"]))
    if allow_inner_scroll and layout["table"]:
        check(layout["table"]["tableLeft"] >= layout["table"]["rsLeft"] - 1, f"{label}: table starts inside its scroller", str(layout["table"]))
        check(layout["table"]["tableRight"] <= layout["rsRight"] + 1 or layout["rsScrollWidth"] > layout["rsClientWidth"],
              f"{label}: table fits or scrolls only inside records scroller", str(layout["table"]))


def grab(host, outdir, name, report=None):
    pump(0.28)
    pix = host.view.grab()
    path = os.path.join(outdir, name)
    ok = (pix is not None and not pix.isNull() and pix.save(path, "PNG"))
    check(bool(ok) and os.path.isfile(path), f"screenshot saved: {name}")
    layout = layout_of(host)
    item = {"name": name, "file": path, "pixelWidth": int(pix.width()), "pixelHeight": int(pix.height()),
            "dpr": layout["dpr"], "vw": layout["vw"], "vh": layout["vh"],
            "docClientWidth": layout["docClientWidth"], "docScrollWidth": layout["docScrollWidth"],
            "salonScrollWidth": layout["salonScrollWidth"], "salonClientWidth": layout["salonClientWidth"],
            "rsScrollWidth": layout["rsScrollWidth"], "rsClientWidth": layout["rsClientWidth"],
            "rsClientHeight": layout["rsClientHeight"], "rsScrollHeight": layout["rsScrollHeight"],
            "rows": layout["rows"], "groupRows": layout["groupRows"], "offenders": layout["offenders"],
            "tracks": layout["tracks"]}
    if report is not None:
        report["screenshots"].append(item)
    return item, layout


def grab_crop(host, outdir, name, selector, zoom=2, max_css_height=None, report=None):
    """Save an inspection crop of a real host screenshot (optionally enlarged).

    Coordinates come from the live DOM; the source pixels come from the same
    QWebEngine view grab used by the full-page evidence shots.  No DOM is
    changed and the zoom is purely for reviewing small avatar detail.
    """
    pump(0.2)
    r = jj(host, "(function(){var el=document.querySelector(" + json.dumps(selector) + "); if(!el)return null; var b=el.getBoundingClientRect(); return {x:b.left,y:b.top,w:b.width,h:b.height,vw:innerWidth,vh:innerHeight};})()")
    check(r is not None and r["w"] > 0 and r["h"] > 0, f"crop source exists: {selector}", str(r))
    pix = host.view.grab()
    sx, sy = pix.width() / r["vw"], pix.height() / r["vh"]
    x = max(0, int(round(r["x"] * sx)))
    y = max(0, int(round(r["y"] * sy)))
    w = min(pix.width() - x, int(round(r["w"] * sx)))
    h_css = r["h"] if max_css_height is None else min(r["h"], max_css_height)
    h = min(pix.height() - y, int(round(h_css * sy)))
    sub = pix.copy(QRect(x, y, w, h))
    check(not sub.isNull() and w > 0 and h > 0, f"crop rectangle inside real screenshot: {name}", str((x, y, w, h)))
    if zoom != 1:
        sub = sub.scaled(w * zoom, h * zoom, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out_path = os.path.join(outdir, name)
    check(sub.save(out_path, "PNG") and os.path.isfile(out_path), f"screenshot crop saved: {name}")
    item = {"name": name, "file": out_path, "kind": "inspection-crop", "sourceSelector": selector,
            "zoom": zoom, "sourceRectDevicePx": [x, y, w, h],
            "pixelWidth": int(sub.width()), "pixelHeight": int(sub.height())}
    if report is not None:
        report["screenshots"].append(item)
    return item


def collect_err(host, report=None, note=""):
    msgs = list(host.page.console)
    bad = [m for m in msgs if any(k in m["message"] for k in (
        "Refused to", "Content Security Policy", "Mixed Content", "Uncaught", "TypeError",
        "ReferenceError", "SyntaxError", "RangeError", "Not allowed to load"))]
    if report is not None:
        report["console"][note or f"host{len(report['console'])}"] = {"messages": msgs, "bad": bad,
                                                                    "blocked": list(host.interceptor.blocked),
                                                                    "blocked_nav": list(host.page.blocked_nav)}
    check(not bad, f"no console errors/CSP violations ({note})", str(bad[:3]))
    check(not host.interceptor.blocked, f"no blocked remote requests ({note})", str(host.interceptor.blocked[:3]))
    check(not host.page.blocked_nav, f"no blocked navigations ({note})", str(host.page.blocked_nav[:3]))
    served = [s["path"] for s in host.handler.served]
    check(all(s.get("allowed") for s in host.handler.served), f"scheme handler served only whitelisted files ({note})", str(host.handler.served))
    check(set(served) <= set(WEB_FILES), f"only gacha page resources were requested ({note})", str(set(served)))
    check({"gacha.html", "gacha.css", "gacha.js", "qwebchannel.js", "backdrop.css", "backdrop.js", "csp_theme.css", "csp_theme.js", "csp_theme_light_gacha.css"} <= set(served), f"all local gacha + backdrop + theme assets loaded ({note})", str(served))
    check(host.profile.isOffTheRecord(), f"profile is off-the-record ({note})")
    return msgs


# =========================================================================== fixtures
BANNERS = list(POOLS)
GOLD_NAMES = {
    "限时剧目": ["馨西亚二世", "石中流火之谜"],
    "限时独白": ["心跳率之谜", "骑士精神之谜"],
    "固定剧目": ["青春期之谜", "尔阁酒保"],
    "固定独白": ["白蔷薇的誓约"],
}
PURPLE_NAMES = ["法索", "考狄莱", "馨西亚二世", "厄什栗", "塞尔玛", "露米娜", "希尔达",
                "白蔷薇侍从", "银铃之谜", "夜莺之谜", "月见草之谜", "星屑之谜"]
BLUE_NAMES = ["重金之谜", "糊涂之谜", "功勋之谜", "硬币之谜", "白昼梦之谜", "旧约之谜",
              "初雪之谜", "琥珀之谜", "远歌之谜", "流沙之谜", "见习侍从", "档案管理员", "巡夜人"]
OLD_GOLD_NAMES = {"限时剧目": "旧日晨星", "限时独白": "旧日回响", "固定剧目": "往昔余温", "固定独白": "远年的誓约"}


def rec_of(name, banner, color, when, n=0):
    typ = "动机" if name.endswith("之谜") else "角色"
    return {"name": name, "type": typ, "banner": banner, "color": color, "n": n,
            "time": when.strftime("%Y-%m-%d %H:%M:%S")}


def finalize_records(records, uid, updated):
    out = []
    for i, r in enumerate(records):
        rr = dict(r)
        rr["key"] = gacha.record_key(rr)
        rr["first_seen"] = rr["time"]
        out.append(rr)
    out.sort(key=lambda r: (r.get("time", ""), r.get("n", 0)), reverse=True)
    return {"uid": uid, "updated": updated, "records": out}


def spread_positions(n, k, used):
    out = []
    for j in range(k):
        p = int((j + 0.5) * n / k)
        guard = 0
        while p < n and (p in used or p in out):
            p += 1
            guard += 1
            if p >= n:
                p = 0
            if guard > n:
                break
        if guard <= n and p not in used and p not in out:
            out.append(p)
    return sorted(out)


def make_demo_history(now):
    """Synthetic 420 in-range records (132/104/118/66; 7 gold, 62 purple) + 66 old."""
    rng = random.Random(20261226)
    specs = [
        ("限时剧目", 132, [40, 129], 17, 14, 3),
        ("限时独白", 104, [34, 95], 16, 20, 5),
        ("固定剧目", 118, [50, 111], 17, 8, 1),
        ("固定独白", 66, [65], 12, 24, 0),
    ]
    records = []
    cutoff = now - timedelta(days=180)
    updated = (now - timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S")
    for b_idx, (banner, n, gold_pos, n_purple, old_count, old_gold_idx) in enumerate(specs):
        # --- history outside the 180 day window (still drives `since` / full pity)
        old_start = cutoff - timedelta(days=260)
        old_span = timedelta(days=250)
        for i in range(old_count):
            when = old_start + old_span * (i / max(1, old_count - 1)) + timedelta(seconds=b_idx * 3 + i)
            if i == old_gold_idx:
                records.append(rec_of(OLD_GOLD_NAMES[banner], banner, "gold", when))
            else:
                color = "purple" if i % 9 == 4 else ("blue" if rng.random() < 0.7 else "")
                name = PURPLE_NAMES[(i + b_idx) % len(PURPLE_NAMES)] if color == "purple" else BLUE_NAMES[(i + b_idx) % len(BLUE_NAMES)]
                records.append(rec_of(name, banner, color, when))
        # --- inside the window
        used = set(gold_pos)
        purple_pos = spread_positions(n, n_purple, used)
        used |= set(purple_pos)
        start = now - timedelta(days=176)
        end = now - timedelta(hours=2, seconds=b_idx * 3)
        span = end - start
        gold_seen = 0
        purple_cycle = 0
        blue_cycle = 0
        for i in range(n):
            when = start + span * (i / (n - 1))
            if i in gold_pos:
                name = GOLD_NAMES[banner][gold_seen % len(GOLD_NAMES[banner])]
                gold_seen += 1
                records.append(rec_of(name, banner, "gold", when))
            elif i in purple_pos:
                name = PURPLE_NAMES[(purple_cycle + b_idx * 3) % len(PURPLE_NAMES)]
                purple_cycle += 1
                records.append(rec_of(name, banner, "purple", when))
            else:
                if rng.random() < 0.68:
                    name = BLUE_NAMES[blue_cycle % len(BLUE_NAMES)]
                    blue_cycle += 1
                    records.append(rec_of(name, banner, "blue", when))
                else:
                    name = BLUE_NAMES[(blue_cycle + 5) % len(BLUE_NAMES)]
                    blue_cycle += 1
                    records.append(rec_of(name, banner, "", when))
    hist = finalize_records(records, "DEMO-UID-0001", updated)
    return hist


def make_long_history(now):
    records = []
    start = now - timedelta(days=174)
    span = now - timedelta(hours=3) - start
    every = [17, 41, 67, 95]
    for b_idx, banner in enumerate(BANNERS):
        n = 350
        step = every[b_idx]
        for i in range(n):
            when = start + span * (i / (n - 1)) + timedelta(seconds=b_idx)
            is_gold = (i + 1) % step == 0
            long_name = ("流光溢彩的月夜协奏曲与银厅长廊的漫长回声" * 3) + f"·{banner}{i:03d}"
            if is_gold:
                if (i // step) % 4 == 0:
                    name = long_name
                else:
                    name = GOLD_NAMES[banner][((i // step) + 1) % len(GOLD_NAMES[banner])]
                records.append(rec_of(name, banner, "gold", when))
            elif i % 6 == 3:
                name = long_name if (i // 6) % 7 == 0 else PURPLE_NAMES[(i + b_idx) % len(PURPLE_NAMES)]
                records.append(rec_of(name, banner, "purple", when))
            else:
                name = BLUE_NAMES[(i + b_idx) % len(BLUE_NAMES)]
                records.append(rec_of(name, banner, "blue" if i % 3 else "", when))
    return finalize_records(records, "LONG-UID-0002", (now - timedelta(minutes=22)).strftime("%Y-%m-%d %H:%M:%S"))



# =========================================================================== thumbnail matrix fixture
# Explicit synthetic names (never read from the user's saves).  Each entry
# checks a real bundled asset: gold/purple/blue character portraits, gold /
# purple motive card art, 3-star motives now mapped from nod.wiki (重金之谜 /
# 功勋之谜, previously letter fallbacks), alias spellings and deliberately
# unknown names that must keep the letter badge.
ICON_MATRIX_ROWS = [
    ("限时剧目", 1.0, "gold", "馨西亚二世·千金"),
    ("限时剧目", 2.0, "purple", "法索"),
    ("限时剧目", 3.0, "purple", "白蔷薇侍从"),
    ("限时剧目", 4.0, "blue", "蓝舌"),
    ("限时剧目", 5.0, "blue", "重金之谜"),
    ("限时剧目", 6.0, "", "巡夜人"),
    ("限时剧目", 7.0, "purple", "阿芙 女仆"),
    ("限时剧目", 8.0, "gold", "石中流火之谜"),
    ("限时独白", 1.1, "gold", "石中流火之谜"),
    ("限时独白", 2.1, "purple", "阿芙女仆"),
    ("限时独白", 3.1, "purple", "心跳率之谜"),
    ("限时独白", 4.1, "blue", "格林"),
    ("限时独白", 5.1, "blue", "功勋之谜"),
    ("限时独白", 6.1, "gold", "骑士精神之谜"),
    ("限时独白", 7.1, "", "劳伦警长"),
    ("固定剧目", 1.2, "gold", "尔阁酒保"),
    ("固定剧目", 2.2, "purple", "菲斯"),
    ("固定剧目", 3.2, "purple", "不存在四星"),
    ("固定剧目", 4.2, "blue", "侦探（女）"),
    ("固定剧目", 5.2, "", "古科·酒保"),
    ("固定剧目", 6.2, "gold", "青春期之谜"),
    ("固定独白", 1.3, "gold", "白蔷薇的誓约"),
    ("固定独白", 2.3, "purple", "馨西亚二世"),
    ("固定独白", 3.3, "purple", "石中流火之谜"),
    ("固定独白", 4.3, "blue", "蓝舌"),
    ("固定独白", 5.3, "", "未知角色·无图"),
    ("固定独白", 6.3, "gold", "旧日回响"),
]
ICON_MATRIX_EXPECTED = {
    "馨西亚二世·千金": "char_xinxiya.jpg", "馨西亚二世": "char_xinxiya.jpg",
    "法索": "char_fasuo.jpg", "蓝舌": "char_lanshe.jpg",
    "阿芙 女仆": "char_afu.jpg", "阿芙女仆": "char_afu.jpg",
    "石中流火之谜": "motive_shizhongliuhuo.jpg", "心跳率之谜": "motive_xintiaolv.jpg",
    "格林": "char_gelin.jpg", "骑士精神之谜": "motive_qishijingshen.jpg",
    "劳伦警长": "char_laolun.jpg", "尔阁酒保": "char_erge.jpg",
    "菲斯": "char_feisi.jpg", "侦探（女）": "char_detective_f.jpg",
    "古科·酒保": "char_guke.jpg", "青春期之谜": "motive_qingchunqi.jpg",
    "白蔷薇侍从": "", "重金之谜": "motive_zhongjin.jpg", "巡夜人": "", "功勋之谜": "motive_gongxun.jpg",
    "不存在四星": "", "白蔷薇的誓约": "", "未知角色·无图": "", "旧日回响": "",
}


def make_icon_history(now):
    records = []
    for i, (banner, hours_ago, color, name) in enumerate(ICON_MATRIX_ROWS):
        records.append(rec_of(name, banner, color, now - timedelta(hours=hours_ago), n=i))
    return finalize_records(records, "ICON-MATRIX-UID", (now - timedelta(minutes=3)).strftime("%Y-%m-%d %H:%M:%S"))


# =========================================================================== expected DOM (zh)
def expected_table_zh(v, star):
    groups = []
    shown = 0
    for g in v["groups"]:
        rows = [r for r in g["rows"] if not (star == "high" and r["rarity"] < 4) and not (star == "gold" and r["rarity"] != 5)]
        if rows:
            groups.append((g["banner"], rows))
            shown += len(rows)
    if not shown:
        if star != "all" and v["total"] > 0:
            main, sub = zh("emptyStarFilter"), zh("emptyStarHint")
        else:
            e = v["empty"]
            main = zh(e["key"], pool=e["pool"], d=(v["days"] or 180))
            sub = zh("emptyHintAll" if v["range"] == "all" else "emptyHint180")
        rows = [{"empty": True, "main": main, "sub": sub}]
    else:
        rows = []
        for banner, grows in groups:
            for r in grows:
                color = r["color"] or "normal"
                rarity = {"gold": zh("rarityGold"), "purple": zh("rarityPurple"), "blue": zh("rarityBlue")}.get(color, zh("rarityNormal"))
                rows.append({
                    "name": r["name"], "pool": banner, "rarity": rarity,
                    "nameClass": f"record-name {color}", "rarityClass": f"rarity-tag {color}",
                    "since": (zh("sincePullUnit") if color == "gold" else zh("sincePityUnit")) + str(r["since"]),
                    "sinceClass": "since-value is-gold" if color == "gold" else "since-value",
                    "time": r["time"], "icon": r["icon"],
                })
    heads = []
    if shown:
        for banner, grows in groups:
            if v["grouped"]:
                g_gold = sum(1 for r in grows if r["color"] == "gold")
                g_purple = sum(1 for r in grows if r["color"] == "purple")
                heads.append({"name": banner, "meta": "· " + zh("groupMeta", n=len(grows), g=g_gold, p=g_purple)})
    return {"rows": rows, "groups": heads, "caption": zh("orderGrouped") if v["grouped"] else zh("orderTime"),
            "foot": zh("footCounts", save=v["save_count"], shown=shown), "shown": shown}


TABLE_JS = r"""(function(){
  var body=document.getElementById('recordsBody'); var rows=[], groups=[];
  for (var i=0;i<body.children.length;i++){ var tr=body.children[i];
    if (tr.classList.contains('group-row')) { var th=tr.querySelector('th'); groups.push({name: th.querySelector('.group-name').textContent, meta: th.querySelector('.group-meta').textContent}); }
    else if (tr.classList.contains('empty-row')) { rows.push({empty:true, main: tr.querySelector('.empty-main').textContent, sub: tr.querySelector('.empty-sub').textContent}); }
    else {
      var tag=tr.querySelector('.rarity-tag'); var sv=tr.querySelector('.since-value');
      var av=tr.querySelector('.mini-avatar'); var im=av.querySelector('img'); var acs=getComputedStyle(av); var ics=im?getComputedStyle(im):null;
      var avBox=av.getBoundingClientRect();
      rows.push({time:tr.querySelector('td.time').textContent, name:tr.querySelector('.record-label').textContent, nameClass:tr.querySelector('.record-name').className, pool:tr.querySelector('.td-pool').textContent, rarity:tag.textContent, rarityClass:tag.className, since:sv.textContent, sinceClass:sv.className,
        avatar:{hasArt:av.classList.contains('has-art'), top:av.classList.contains('is-top'), icon:av.getAttribute('data-icon')||'', text:av.textContent, ariaHidden:av.getAttribute('aria-hidden'), border:acs.borderTopColor, width:Math.round(avBox.width), height:Math.round(avBox.height),
          img: im ? {alt:im.getAttribute('alt'), complete:im.complete, nw:im.naturalWidth, nh:im.naturalHeight, draggable:im.draggable, fit:ics.objectFit, pos:ics.objectPosition, src:(im.getAttribute('src')||'').slice(0,23)} : null}});
    }
  }
  return {rows:rows, groups:groups, caption:document.getElementById('recordsCaption').textContent, foot:document.getElementById('footCounts').textContent, scrollTop:document.getElementById('recordsScroll').scrollTop};
})()"""

STATS_JS = r"""(function(){
  function t(sel){ var e=document.querySelector(sel); return e? e.textContent : null; }
  return {
    total:t('#statTotalValue'), gold:t('#statGoldValue'),
    purple:t('#statPurpleValue'), avg:t('#statAvgValue'),
    pity:t('#statPityValue'), pityClass:document.getElementById('statPityValue').className,
    chars:t('#statCharsValue'), updated:t('#updatedText'), updatedTitle:document.getElementById('updatedText').title,
    statSubs:document.querySelectorAll('.stat-sub').length, infoNode:!!document.getElementById('infoText'),
    ledgerFoot:document.querySelectorAll('.ledger-foot').length, haloFoot:document.querySelectorAll('.halo-foot').length,
    tableFoot:document.querySelector('.records-foot [data-i18n="tableFoot"]').textContent,
    rarityTitles:Array.from(document.querySelectorAll('.rarity-tag')).filter(function(e){return !!e.title;}).length,
    chip:t('#newChipText'), chipClass:document.getElementById('newChip').className, chipTitle:document.getElementById('newChip').title,
    tabs:Array.from(document.querySelectorAll('.pool-tab')).map(function(b){return {pool:b.getAttribute('data-pool'), count:b.querySelector('.count').textContent, selected:b.getAttribute('aria-selected'), tabindex:b.tabIndex, active:b.classList.contains('is-active')};}),
    ranges:Array.from(document.querySelectorAll('#rangeGroup .seg-btn')).map(function(b){return {range:b.getAttribute('data-range'), pressed:b.getAttribute('aria-pressed'), active:b.classList.contains('is-active')};}),
    stars:Array.from(document.querySelectorAll('#quickFilter [data-star]')).map(function(b){return {star:b.getAttribute('data-star'), pressed:b.getAttribute('aria-pressed'), active:b.classList.contains('is-active')};}),
    panelLabel:document.getElementById('tabPanel').getAttribute('aria-labelledby')
  };
})()"""

LANES_JS = r"""(function(){
  var host=document.getElementById('goldLanes');
  var empty=host.querySelector('.lane-empty-state');
  return {
    empty: empty ? {main: empty.querySelector('.lane-empty-main').textContent, hint: empty.querySelector('.lane-empty-hint').textContent} : null,
    lanes: Array.from(host.querySelectorAll('.gold-lane')).map(function(l){
      var avg=l.querySelector('.lane-avg');
      return {banner:l.getAttribute('data-lane'), count:l.querySelector('.lane-count').textContent,
        bars:Array.from(l.querySelectorAll('.gold-bar')).map(function(b){return {text:b.textContent, grow:b.style.getPropertyValue('--grow'), aria:b.getAttribute('aria-label'), tabindex:b.tabIndex};}),
        avg:l.querySelector('.lane-avg-text').textContent, pity:l.querySelector('.lane-pity').textContent,
        avgPct: avg ? avg.style.getPropertyValue('--avg-pct') : null, aria:l.querySelector('.lane-track').getAttribute('aria-label')};
    })
  };
})()"""

HALO_JS = r"""(function(){
  var host=document.getElementById('haloList');
  var empty=host.querySelector('.halo-empty-state');
  var groups=[];
  var gs=host.querySelectorAll('.halo-group');
  for(var gi=0;gi<gs.length;gi++){
    var g=gs[gi];
    var items=[];
    var rows=g.querySelectorAll('.halo-row');
    for(var ri=0;ri<rows.length;ri++){
      var r=rows[ri];
      var av=r.querySelector('.halo-avatar'); var im=av.querySelector('img'); var acs=getComputedStyle(av); var ics=im?getComputedStyle(im):null; var ab=av.getBoundingClientRect(); var stars=r.querySelector('.halo-stars');
      items.push({name:r.querySelector('.halo-name').textContent, meta:r.querySelector('.halo-meta').textContent, stars:stars.textContent, avatar:av.textContent, color:(stars.className||'').replace('halo-stars ',''), sr:r.querySelector('.sr-only').textContent,
        art:{hasArt:av.classList.contains('has-art'), top:av.classList.contains('is-top'), icon:av.getAttribute('data-icon')||'', text:av.textContent, ariaHidden:av.getAttribute('aria-hidden'), border:acs.borderTopColor, width:Math.round(ab.width), height:Math.round(ab.height),
          img: im ? {alt:im.getAttribute('alt'), complete:im.complete, nw:im.naturalWidth, nh:im.naturalHeight, draggable:im.draggable, fit:ics.objectFit, pos:ics.objectPosition, src:(im.getAttribute('src')||'').slice(0,23)} : null}});
    }
    groups.push({banner:g.getAttribute('data-halo'), head:g.querySelector('.halo-group-name').textContent, gcount:g.querySelector('.halo-group-count').textContent, items:items});
  }
  return {
    count:document.getElementById('haloCount').textContent,
    footNode: !!document.getElementById('haloFootCount') || !!host.querySelector('.halo-foot'),
    multi:document.getElementById('haloCard').classList.contains('is-multi'),
    empty: empty ? {main:empty.querySelector('.halo-empty-main').textContent, sub:empty.querySelector('.halo-empty-sub') ? empty.querySelector('.halo-empty-sub').textContent : null} : null,
    groups:groups
  };
})()"""

AVATAR_LOAD_JS = r"""(function(){
  var imgs=Array.from(document.querySelectorAll('.halo-avatar.has-art img, .mini-avatar.has-art img'));
  var haloRows=document.querySelectorAll('#haloList .halo-row').length;
  var detailRows=document.querySelectorAll('#recordsBody tr:not(.group-row):not(.empty-row)').length;
  return {total:imgs.length, pending:imgs.filter(function(i){return !i.complete;}).length,
    loaded:imgs.filter(function(i){return i.complete && i.naturalWidth>0 && i.naturalHeight>0;}).length,
    broken:imgs.filter(function(i){return i.complete && !(i.naturalWidth>0);}).length,
    imageAvatars:document.querySelectorAll('.halo-avatar.has-art, .mini-avatar.has-art').length,
    fallbackAvatars:document.querySelectorAll('.halo-avatar:not(.has-art), .mini-avatar:not(.has-art)').length,
    avatars:haloRows+detailRows,
    remoteImages:document.querySelectorAll('img[src^="http"],img[src^="https"],img[src^="file"],img[src^="csp"]').length};
})()"""


def check_state(host, hist, pool, rng, star="all", label="state", force_fallback=()):

    v = build_view(hist, pool, rng)
    force_fallback = set(force_fallback)
    # Wait for every inline image to settle (valid ones decode, corrupt ones
    # fire onerror and are replaced by the letter badge before assertions).
    wait_js(host, AVATAR_LOAD_JS, lambda d: d and d["pending"] == 0 and d["broken"] == 0, timeout=8.0,
            what=f"{label}: inline thumbnail decode settle")
    pump(0.04)
    snap = jj(host, STATS_JS)
    check(snap["total"] == str(v["total"]), f"{label}: total pulls = {v['total']}", str(snap["total"]))
    check(snap["gold"] == str(v["gold"]) and snap["purple"] == str(v["purple"]), f"{label}: gold/purple counts", f"{snap['gold']}/{snap['purple']}")
    check(snap["statSubs"] == 0 and snap["infoNode"] is False, f"{label}: stat cards carry values only (no sub-captions, no duplicate toolbar info)", str((snap["statSubs"], snap["infoNode"])))
    check(snap["avg"] == (v["avg_text"] or "—"), f"{label}: average value", snap["avg"])
    if pool == "all":
        check(snap["pity"] == zh("splitPity") and "textual" in snap["pityClass"], f"{label}: all-pool pity reads split label", snap["pity"])
    else:
        check(snap["pity"] == str(v["pity"][pool]) and "textual" not in snap["pityClass"], f"{label}: full-history pity {v['pity'][pool]}", snap["pity"])
    check(snap["chars"] == str(v["chars"]), f"{label}: character count", snap["chars"])
    up = v["updated"][:16] if v["updated"] else "—"
    check(snap["updated"] == zh("updatedAt", t=up), f"{label}: updated line", snap["updated"])
    check(snap["updatedTitle"] == zh("updatedTitle") and "1 小时" in snap["updatedTitle"] and "本机" in snap["updatedTitle"], f"{label}: updated-time tooltip carries the single delay/local note", snap["updatedTitle"])
    check(snap["ledgerFoot"] == 0 and snap["haloFoot"] == 0, f"{label}: ledger and halo footnotes removed", str((snap["ledgerFoot"], snap["haloFoot"])))
    check(snap["tableFoot"] == zh("tableFoot") and "名字颜色" in snap["tableFoot"], f"{label}: one short rarity-inference footnote", snap["tableFoot"])
    check(snap["rarityTitles"] == 0, f"{label}: rarity tags do not repeat the footnote as tooltip", str(snap["rarityTitles"]))
    tab_map = {x["pool"]: x for x in snap["tabs"]}
    check(list(tab_map.keys()) == ["all"] + BANNERS, f"{label}: five pool tabs in production order", str(list(tab_map.keys())))
    for p in ["all"] + BANNERS:
        check(tab_map[p]["count"] == str(v["counts"].get(p, 0)), f"{label}: tab count {p}", tab_map[p]["count"])
        check(tab_map[p]["selected"] == ("true" if p == pool else "false"), f"{label}: aria-selected {p}", tab_map[p]["selected"])
        check(tab_map[p]["tabindex"] == (0 if p == pool else -1), f"{label}: roving tabindex {p}")
        check(tab_map[p]["active"] == (p == pool), f"{label}: active tab style {p}")
    check(snap["ranges"] == [{"range": "180", "pressed": "true" if rng == "180" else "false", "active": rng == "180"},
                             {"range": "all", "pressed": "true" if rng == "all" else "false", "active": rng == "all"}], f"{label}: range segmented state", str(snap["ranges"]))
    check([x["star"] for x in snap["stars"]] == ["all", "high", "gold"] and all(x["pressed"] == ("true" if x["star"] == star else "false") for x in snap["stars"]), f"{label}: quick filter aria-pressed", str(snap["stars"]))
    check(snap["panelLabel"] == {"all": "tab-all", "限时剧目": "tab-limited-play", "限时独白": "tab-limited-monologue",
                                 "固定剧目": "tab-standard-play", "固定独白": "tab-standard-monologue"}[pool], f"{label}: tabpanel labelled by active tab")
    lanes = jj(host, LANES_JS)
    if not v["lanes"]:
        main = zh(v["empty"]["key"], pool=v["empty"]["pool"], d=(v["days"] or 180))
        hint = zh("emptyHintAll" if rng == "all" else "emptyHint180")
        check(lanes["lanes"] == [] and lanes["empty"] == {"main": main, "hint": hint}, f"{label}: ledger empty-state copy", str(lanes))
    else:
        check(lanes["empty"] is None and len(lanes["lanes"]) == len(v["lanes"]), f"{label}: one lane per active banner ({len(v['lanes'])})", str(len(lanes["lanes"])))
        for dom, exp in zip(lanes["lanes"], v["lanes"]):
            check(dom["banner"] == exp["banner"], f"{label}: lane order {exp['banner']}", dom["banner"])
            check(dom["count"] == zh("laneCount", n=exp["count"], g=exp["gold"], p=exp["purple"]), f"{label}: lane count {exp['banner']}", dom["count"])
            check([b["text"] for b in dom["bars"]] == [str(b["since"]) for b in exp["bars"]], f"{label}: bar values = since ({exp['banner']})", str(dom["bars"]))
            check(all(b["tabindex"] == 0 for b in dom["bars"]), f"{label}: bars keyboard focusable ({exp['banner']})")
            if exp["bars"]:
                expected_aria = zh("barAria", name=exp["bars"][0]["name"], time=exp["bars"][0]["time"][5:16], n=exp["bars"][0]["since"])
                check(dom["bars"][0]["aria"] == expected_aria, f"{label}: bar aria label ({exp['banner']})", dom["bars"][0]["aria"])
            check(dom["avg"] == (zh("laneAvg", v=exp["avg_text"]) if exp["avg_text"] else zh("laneAvgNone")), f"{label}: lane average ({exp['banner']})", dom["avg"])
            check(dom["pity"] == zh("lanePity", n=exp["pity"]), f"{label}: lane full-history pity ({exp['banner']})", dom["pity"])
            if exp["bars"]:
                check(abs(float(dom["avgPct"]) - exp["avg_pct"]) < 0.05, f"{label}: average marker position ({exp['banner']})", f"{dom['avgPct']} vs {exp['avg_pct']}")
            else:
                check(dom["avgPct"] is None and dom["bars"] == [], f"{label}: no marker without gold ({exp['banner']})")
            check(dom["aria"] == zh("laneAria", pool=exp["banner"]), f"{label}: lane aria label ({exp['banner']})", dom["aria"])
        for dom, exp in zip(lanes["lanes"], v["lanes"]):
            if not exp["bars"]:
                txt = jj(host, "Array.from(document.querySelectorAll('#goldLanes .gold-lane')).filter(function(l){return l.getAttribute('data-lane')===" + json.dumps(exp["banner"]) + ";})[0].querySelector('.lane-empty-inline').textContent")
                check(txt == zh("laneNoGold"), f"{label}: no-gold lane copy ({exp['banner']})", txt)
    halo = jj(host, HALO_JS)
    check(halo["count"] == zh("haloCount", g=v["gold"], p=v["purple"]) and halo["footNode"] is False, f"{label}: halo header counts only (no footer restatement)", f"{halo['count']} / {halo['footNode']}")
    if not v["high"]:
        check(halo["empty"] == {"main": zh("haloEmpty"), "sub": None} and halo["groups"] == [], f"{label}: halo empty copy without repeated inference line", str(halo))
    else:
        check(halo["empty"] is None and len(halo["groups"]) == len(v["high"]), f"{label}: halo groups per banner", str(len(halo["groups"])))
        for dom, exp in zip(halo["groups"], v["high"]):
            check(dom["banner"] == exp["banner"] and dom["head"] == exp["banner"], f"{label}: halo group banner {exp['banner']}", str(dom))
            check(dom["gcount"] == zh("haloGroupCount", g=exp["gold"], p=exp["purple"]), f"{label}: halo group counts {exp['banner']}", dom["gcount"])
            check([i["name"] for i in dom["items"]] == [i["name"] for i in exp["items"]], f"{label}: halo picks per production limits ({exp['banner']})", str([i["name"] for i in dom["items"]]))
            for di, ei in zip(dom["items"], exp["items"]):
                art = di["art"]
                if ei["icon"] and ei["icon"] not in force_fallback:
                    check(di["avatar"] == "" and art["hasArt"] and art["icon"] == ei["icon"], f"{label}: halo thumbnail id {ei['name']} -> {ei['icon']}", str((di["avatar"], art)))
                    check(art["text"] == "" and art["ariaHidden"] == "true", f"{label}: halo thumbnail is decorative beside the name {ei['name']}", str(art))
                    im = art["img"] or {}
                    check(im.get("complete") is True and im.get("nw", 0) > 0 and im.get("nh", 0) > 0, f"{label}: halo thumbnail decodes {ei['name']} ({ei['icon']})", str(im))
                    check(im.get("alt") == "" and im.get("draggable") is False and im.get("src") == "data:image/jpeg;base64,", f"{label}: halo thumbnail img attrs {ei['name']}", str(im))
                    want_pos = "50% 0%" if ei["icon"].startswith("char_") else "50% 50%"
                    check(im.get("fit") == "cover" and im.get("pos") == want_pos, f"{label}: halo thumbnail crop {ei['name']} ({want_pos})", str(im))
                    check(art["top"] is ei["icon"].startswith("char_"), f"{label}: halo top-anchored class only for char_* {ei['name']}", str(art))
                    check((art["width"], art["height"]) == (30, 30) and {"gold": "248, 219, 157", "purple": "210, 181, 255"}[ei["color"]] in art["border"], f"{label}: halo semantic 30px thumbnail frame {ei['name']}", str((art["width"], art["height"], art["border"])))
                else:
                    check(di["avatar"] == ei["name"][0] and art["hasArt"] is False and art["icon"] == "" and art["img"] is None and art["top"] is False, f"{label}: halo falls back to letter badge {ei['name']}", str((di["avatar"], art)))
                    check((art["width"], art["height"]) == (30, 30), f"{label}: halo fallback keeps 30px box {ei['name']}", str((art["width"], art["height"])))
                check(di["meta"] == f"{ei['banner']} · {ei['time'][5:16]}", f"{label}: halo meta {ei['name']}", di["meta"])
                check(di["stars"] == ("★★★★★" if ei["color"] == "gold" else "★★★★"), f"{label}: halo stars {ei['name']}")
                check(di["sr"] == (zh("fourStarsAria") if ei["color"] == "purple" else zh("fiveStarsAria")), f"{label}: halo screen-reader rarity {ei['name']}")
    check(halo["multi"] == (pool == "all" and len(v["high"]) > 1), f"{label}: halo two-column mode")
    table = jj(host, TABLE_JS)
    exp = expected_table_zh(v, star)
    check(table["groups"] == exp["groups"], f"{label}: detail group headers ({len(exp['groups'])})", f"{table['groups'][:2]} vs {exp['groups'][:2]}")
    check(len(table["rows"]) == len(exp["rows"]), f"{label}: rendered detail rows {len(exp['rows'])}", str(len(table["rows"])))
    art_rows = 0
    plain_rows = 0
    for i, (dom, ex) in enumerate(zip(table["rows"], exp["rows"])):
        if ex.get("empty"):
            check(dom == ex, f"{label}: empty-state row", str(dom))
        else:
            for key in ("time", "name", "pool", "rarity", "nameClass", "rarityClass", "since", "sinceClass"):
                if dom.get(key) != ex.get(key):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} {key}: {dom.get(key)!r} != {ex.get(key)!r}")
            av = dom["avatar"]
            if ex["icon"] and ex["icon"] not in force_fallback:
                art_rows += 1
                im = av["img"] or {}
                glyph = ex["name"].strip()[0] if ex["name"].strip() else "·"
                want_pos = "50% 0%" if ex["icon"].startswith("char_") else "50% 50%"
                color = ex["nameClass"].split()[-1]
                rim = {"gold": "248, 219, 157", "purple": "210, 181, 255", "blue": "137, 207, 243", "normal": "255, 255, 255"}[color]
                if not (av["hasArt"] is True and av["icon"] == ex["icon"] and av["text"] == "" and av["ariaHidden"] == "true"):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} thumbnail binding {ex['name']} -> {ex['icon']}: {av}")
                if not (im.get("complete") is True and im.get("nw", 0) > 0 and im.get("nh", 0) > 0):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} thumbnail did not decode {ex['name']} ({ex['icon']}): {im}")
                if not (im.get("alt") == "" and im.get("draggable") is False and im.get("src") == "data:image/jpeg;base64,"):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} img attributes {ex['name']}: {im}")
                if not (im.get("fit") == "cover" and im.get("pos") == want_pos and av["top"] is ex["icon"].startswith("char_")):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} crop {ex['name']} want {want_pos}: {im} top={av['top']}")
                if not (av["width"] == 24 and av["height"] == 24 and rim in av["border"]):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} semantic 24px frame {ex['name']} {color}: border={av['border']} box={av['width']}x{av['height']}")
            else:
                plain_rows += 1
                glyph = ex["name"].strip()[0] if ex["name"].strip() else "·"
                if not (av["hasArt"] is False and av["icon"] == "" and av["img"] is None and av["top"] is False and av["text"] == glyph):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} letter fallback {ex['name']} want {glyph!r}: {av}")
                if not (av["width"] == 24 and av["height"] == 24 and av["ariaHidden"] == "true"):
                    raise AssertionError(f"CHECK FAILED: {label}: row {i} fallback box/aria {ex['name']}: {av}")
    CHECKS.append(f"{label}: {len(table['rows'])} detail rows verified against DTO")
    if art_rows or plain_rows:
        CHECKS.append(f"{label}: detail thumbnails decoded={art_rows}, letter fallbacks={plain_rows}")
    check(table["caption"] == exp["caption"], f"{label}: records caption", f"{table['caption']} vs {exp['caption']}")
    check(table["foot"] == exp["foot"], f"{label}: records foot counts", f"{table['foot']} vs {exp['foot']}")
    check(table["scrollTop"] == 0, f"{label}: detail list reset to top on view change", str(table["scrollTop"]))
    ds = jj(host, "({ready:document.documentElement.dataset.ready, view:document.documentElement.dataset.view, pool:document.documentElement.dataset.pool, range:document.documentElement.dataset.range, star:document.documentElement.dataset.star, rows:document.documentElement.dataset.rows, total:document.documentElement.dataset.total, save:document.documentElement.dataset.save})")
    check(ds["ready"] == "1" and ds["view"] == f"{pool}|{rng}" and ds["pool"] == pool and ds["range"] == rng and ds["star"] == star, f"{label}: page dataset state", str(ds))
    check(ds["rows"] == str(exp["shown"]) and ds["total"] == str(v["total"]) and ds["save"] == str(v["save_count"]), f"{label}: dataset counters", str(ds))
    load = jj(host, AVATAR_LOAD_JS)
    expected_art = sum(1 for grp in v["high"] for it in grp["items"] if it["icon"] and it["icon"] not in force_fallback) + art_rows
    check(load["pending"] == 0 and load["broken"] == 0 and load["loaded"] == load["total"] == load["imageAvatars"] == expected_art,
          f"{label}: all expected inline thumbnails decoded ({expected_art})", str(load))
    check(load["fallbackAvatars"] == load["avatars"] - load["imageAvatars"] and load["remoteImages"] == 0,
          f"{label}: every remaining avatar is a letter fallback and no remote img exists", str(load))
    return v


def click(host, selector):
    res = run_js(host, "(function(){var el=document.querySelector(" + json.dumps(selector) + "); if(!el) return false; el.click(); return true;})()")
    check(bool(res), f"click target exists: {selector}")


def wait_view(host, pool, rng, timeout=8.0):
    wait_js(host, "({ready:document.documentElement.dataset.ready, view:document.documentElement.dataset.view, busy:document.documentElement.dataset.busy})",
            lambda d: d and d["ready"] == "1" and d["view"] == f"{pool}|{rng}" and d["busy"] == "0", timeout=timeout,
            what=f"view {pool}|{rng}")


class FakeDialogs:
    def __init__(self):
        self.save_path = ""
        self.open_path = ""
        self.calls = []

    def save(self, title, filename, filter_text):
        self.calls.append(("save", title, filename, filter_text))
        return self.save_path

    def open(self, title, filter_text):
        self.calls.append(("open", title, filter_text))
        return self.open_path


SCAN_PULLS = {
    "added": 10, "new_mode": "pulls", "new_count": 10,
    "new_kinds": {"single": 0, "ten": 1, "unknown": 0},
    "new_groups": [{"kind": "ten", "banner": "限时独白", "time": "2026-12-26 18:39:30", "count": 10,
                    "records": [{"name": n} for n in ["夜莺之谜", "白蔷薇侍从", "星屑之谜", "月见草之谜", "银铃之谜",
                                                       "露米娜", "塞尔玛", "希尔达", "档案管理员", "巡夜人"]]}],
    "new_records": [{"name": "x"}] * 10,
}
PULL_NAMES = ["夜莺之谜", "白蔷薇侍从", "星屑之谜", "月见草之谜", "银铃之谜", "露米娜", "塞尔玛", "希尔达", "档案管理员", "巡夜人"]


# =========================================================================== main flow
def run_main(outdir):
    global APP
    os.makedirs(outdir, exist_ok=True)
    register_scheme()
    APP = QApplication.instance() or QApplication([])
    report = {"generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "outdir": outdir,
              "screenshots": [], "console": {}, "checks": CHECKS, "fixtures": {}, "smoke": {}}
    tmp = tempfile.TemporaryDirectory(prefix="csp_web_gacha_render_")
    now = datetime.now().replace(microsecond=0)
    demo = make_demo_history(now)
    empty = {"uid": "", "updated": "", "records": []}
    long_hist = make_long_history(now)
    paths = {"demo": os.path.join(tmp.name, "demo_history.json"), "empty": os.path.join(tmp.name, "empty_history.json"),
             "long": os.path.join(tmp.name, "long_history.json")}
    for name, hist in (("demo", demo), ("empty", empty), ("long", long_hist)):
        with open(paths[name], "w", encoding="utf-8") as fh:
            json.dump(hist, fh, ensure_ascii=False, indent=1)
    report["fixtures"]["demo"] = {"saved": len(demo["records"]), "in_range_180": len([r for r in demo["records"] if r["time"] >= (now - timedelta(days=180)).strftime("%Y-%m-%d %H:%M:%S")])}
    report["fixtures"]["long"] = {"saved": len(long_hist["records"])}
    icon_hist = make_icon_history(now)
    paths["icons"] = os.path.join(tmp.name, "icon_matrix_history.json")
    with open(paths["icons"], "w", encoding="utf-8") as fh:
        json.dump(icon_hist, fh, ensure_ascii=False, indent=1)
    report["fixtures"]["icons"] = {"saved": len(icon_hist["records"]), "synthetic_names": len(ICON_MATRIX_EXPECTED),
                                   "mapped_names": sum(1 for v in ICON_MATRIX_EXPECTED.values() if v)}
    # sanity of the synthetic fixture against the real aggregation
    dv = build_view(demo, "all", "180")
    check((dv["total"], dv["gold"], dv["purple"], dv["save_count"]) == (420, 7, 62, 486), "synthetic demo fixture shape (420/7/62/486)", str((dv["total"], dv["gold"], dv["purple"], dv["save_count"])))
    check(dv["counts"] == {"all": 420, "限时剧目": 132, "限时独白": 104, "固定剧目": 118, "固定独白": 66}, "demo tab counts", str(dv["counts"]))
    check(dv["pity"] == {"限时剧目": 2, "限时独白": 8, "固定剧目": 6, "固定独白": 0}, "demo full-history pity", str(dv["pity"]))
    lv = build_view(long_hist, "all", "180")
    check((lv["total"], lv["save_count"]) == (1400, 1400) and len(lv["lanes"][0]["bars"]) >= 18, "long fixture shape", str((lv["total"], [len(x["bars"]) for x in lv["lanes"]])))

    # ---------------------------------------------------------------- demo host (zh)
    t0 = time.time()
    dialogs = FakeDialogs()
    holder = {"result": SCAN_PULLS, "calls": 0}

    def refresh_hook():
        holder["calls"] += 1
        res = holder["result"]
        if isinstance(res, Exception):
            raise res
        return res

    controller = NativeGachaController(dialogs=dialogs, history_path=paths["demo"], refresh_hook=refresh_hook)
    host = GachaHost(controller, "zh", 1440, 900)
    host.show()
    wait_ready(host)
    report["demo_ready_seconds"] = round(time.time() - t0, 2)
    check(jj(host, "({w:innerWidth,h:innerHeight,dpr:window.devicePixelRatio})") == {"w": 1440, "h": 900, "dpr": 1}, "1440x900 viewport at DPR 1")

    hist_file = paths["demo"]
    hist = demo
    v = check_state(host, hist, "all", "180", "all", "demo default all/180")
    check(v["updated"] == demo["updated"], "updated timestamp comes from history")
    stats = jj(host, STATS_JS)
    check("is-idle" in stats["chipClass"] and stats["chip"] == zh("chipIdle"), "initial chip is idle hint", stats["chip"])
    check(stats["chipTitle"] == zh("defaultHint") and "不判断是否首次获得" in stats["chipTitle"], "initial chip tooltip keeps the latest refresh-inference caveat copy", stats["chipTitle"])
    check(stats["updatedTitle"] == zh("updatedTitle") and "1 小时" in stats["updatedTitle"] and "本机" in stats["updatedTitle"], "updated-time tooltip carries the single delay + local-only note", stats["updatedTitle"])
    check(jj(host, "Array.from(document.querySelectorAll('.gacha-sub [data-i18n]')).filter(function(e){return !e.closest('#newChip');}).length") == 0, "header meta row has no separate delay/local/OCR captions outside the status chip")
    layout = layout_of(host)
    check(layout["rows"] == 420 and layout["groupRows"] == 4, "demo default renders 420 rows + 4 banner group rows", str((layout["rows"], layout["groupRows"])))
    check(layout["docScrollWidth"] <= layout["docClientWidth"] + 1 and layout["salonScrollWidth"] <= layout["salonClientWidth"] + 1, "demo default: no horizontal overflow")
    check(not layout["offenders"], "demo default: no element escapes viewport", str(layout["offenders"]))
    report["demo_layout_default"] = {k: layout[k] for k in ("salonClientHeight", "salonScrollHeight", "rsClientHeight", "rsScrollHeight", "rsClientWidth", "rsScrollWidth", "docClientWidth", "docScrollWidth")}
    grab(host, outdir, "gacha_1440x900_default.png", report)

    # tooltip via keyboard focus on a gold bar, then blur
    tip = jj(host, "(function(){var b=document.querySelector('.gold-bar'); if(!b) return null; b.focus(); b.dispatchEvent(new FocusEvent('focusin',{bubbles:true})); return {active:document.activeElement===b, name:b._bar.name, since:b._bar.since};})()")
    pump(0.15)
    tips = jj(host, "({hidden:document.getElementById('barTip').hidden, name:document.getElementById('tipName').textContent, meta:document.getElementById('tipMeta').textContent, line:document.getElementById('tipLine').textContent, active:document.activeElement ? document.activeElement.className : ''})")
    check(tip is not None and not tips["hidden"] and tips["name"] == tip["name"] and tips["line"] == zh("tipLine", n=tip["since"]), "bar tooltip appears on keyboard focus and matches data", str((tip, tips)))
    check("限时剧目" in tips["meta"], "bar tooltip shows banner and short date", tips["meta"])
    run_js(host, "(function(){var b=document.querySelector('.gold-bar'); if(b){b.blur(); b.dispatchEvent(new FocusEvent('focusout',{bubbles:true}));}})()")
    pump(0.1)
    check(bool(jj(host, "document.getElementById('barTip').hidden")), "bar tooltip hides on blur")
    hide_tip = run_js(host, "(function(){var t=document.getElementById('barTip'); t.hidden=true; return true;})()")

    # tabs: click + keyboard roving
    click(host, '.pool-tab[data-pool="限时剧目"]')
    wait_view(host, "限时剧目", "180")
    v1 = check_state(host, hist, "限时剧目", "180", "all", "demo pool 限时剧目/180")
    check(jj(host, "document.activeElement.id") == "", "programmatic click does not move focus")
    run_js(host, "document.querySelector('.pool-tab.is-active').focus()")
    run_js(host, "document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))")
    wait_view(host, "限时独白", "180")
    v2 = check_state(host, hist, "限时独白", "180", "all", "demo pool 限时独白/180 (ArrowRight)")
    check(v2["pity_value"] == 8 and v2["avg_text"] == "52.0", "限时独白/180 keeps full-history pity 8 and range average 52.0", str((v2["pity_value"], v2["avg_text"])))
    check(jj(host, "document.activeElement.id") == "tab-limited-monologue", "ArrowRight moves focus to the next tab")
    grab(host, outdir, "gacha_1440x900_pool_limited_monologue.png", report)
    # ArrowLeft returns to 限时剧目
    run_js(host, "document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}))")
    wait_view(host, "限时剧目", "180")
    check_state(host, hist, "限时剧目", "180", "all", "demo pool 限时剧目/180 (ArrowLeft)")
    # End / Home
    run_js(host, "document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}))")
    wait_view(host, "固定独白", "180")
    v_last = check_state(host, hist, "固定独白", "180", "all", "demo pool 固定独白/180 (End)")
    lane = v_last["lanes"][0]
    check(lane["bars"][0]["since"] == 89 and v_last["pity_value"] == 0, "固定独白 gold since=89 from full history, current pity 0", str((lane["bars"][0]["since"], v_last["pity_value"])))
    check(v_last["avg_text"] == "66.0", "固定独白 single gold avg 66.0", v_last["avg_text"])
    run_js(host, "document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Home',bubbles:true}))")
    wait_view(host, "all", "180")
    check_state(host, hist, "all", "180", "all", "demo all/180 (Home)")

    # quick filters (client-side over the returned DTO)
    click(host, '.pool-tab[data-pool="限时独白"]')
    wait_view(host, "限时独白", "180")
    check_state(host, hist, "限时独白", "180", "all", "before quick filter")
    click(host, '#quickFilter [data-star="gold"]')
    check_state(host, hist, "限时独白", "180", "gold", "quick filter 仅出金")
    check(jj(host, "document.getElementById('recordsCaption').textContent") == zh("orderTime"), "gold-only caption keeps ordering only (filter button + foot counts carry the rest)")
    check(jj(host, "document.getElementById('footCounts').textContent") == zh("footCounts", save=486, shown=2), "gold-only foot keeps the displayed count")
    grab(host, outdir, "gacha_1440x900_filter_gold.png", report)
    click(host, '#quickFilter [data-star="high"]')
    check_state(host, hist, "限时独白", "180", "high", "quick filter 仅高星")
    check(jj(host, "document.getElementById('recordsCaption').textContent") == zh("orderTime"), "high-only caption keeps ordering only")
    footer = jj(host, "document.getElementById('footCounts').textContent")
    check(footer == zh("footCounts", save=486, shown=18), "quick filter foot counts", footer)
    # switching pool keeps the quick filter and shows only gold in the new pool
    click(host, '.pool-tab[data-pool="固定独白"]')
    wait_view(host, "固定独白", "180")
    check_state(host, hist, "固定独白", "180", "high", "quick filter persists across pool switch")
    click(host, '#quickFilter [data-star="all"]')
    check_state(host, hist, "固定独白", "180", "all", "quick filter reset to all")
    # range switch on a single pool: stats/table/lanes/high all change; pity is unchanged
    pity_before = jj(host, "document.getElementById('statPityValue').textContent")
    click(host, '.pool-tab[data-pool="限时独白"]')
    wait_view(host, "限时独白", "180")
    pity_before = jj(host, "document.getElementById('statPityValue').textContent")
    click(host, '#rangeGroup .seg-btn[data-range="all"]')
    wait_view(host, "限时独白", "all")
    v_all_single = check_state(host, hist, "限时独白", "all", "all", "single pool 限时独白/至今")
    check(jj(host, "document.getElementById('statPityValue').textContent") == pity_before == "8", "pity stays 8 when switching 180 → all time")
    check(v_all_single["total"] == 124 and v_all_single["gold"] == 3 and v_all_single["purple"] == 18, "限时独白/all includes 20 old records (124 total, 3 gold, 18 purple)", str((v_all_single["total"], v_all_single["gold"], v_all_single["purple"])))
    click(host, '.pool-tab[data-pool="all"]')
    wait_view(host, "all", "all")
    check_state(host, hist, "all", "all", "all", "all pools/至今")
    grab(host, outdir, "gacha_1440x900_alltime.png", report)
    click(host, '#rangeGroup .seg-btn[data-range="180"]')
    wait_view(host, "all", "180")
    check_state(host, hist, "all", "180", "all", "back to all/180")

    # refresh: synchronous completion with inferred ten-pull
    click(host, "#btnRefresh")
    wait_js(host, "({mode:document.documentElement.dataset.lastMode, busy:document.documentElement.dataset.busy, chip:document.getElementById('newChipText').textContent, cls:document.getElementById('newChip').className})",
            lambda d: d and d["mode"] == "pulls" and d["busy"] == "0", timeout=8, what="sync refresh result")
    chip = jj(host, "({text:document.getElementById('newChipText').textContent, cls:document.getElementById('newChip').className, title:document.getElementById('newChip').title})")
    check(chip["text"] == " · ".join([zh("chipPulls", n=10), zh("chipTen", n=1)]) and "is-new" in chip["cls"], "refresh chip summarises inferred ten-pull", str(chip))
    check(chip["title"].startswith(zh("reportPulls", n=10, g=1, s=0, t=1, u=0)), "refresh tooltip report header", chip["title"])
    group_line = zh("reportGroupLine", label=zh("kindTen"), names="、".join(PULL_NAMES), pool="限时独白", time="12-26 18:39")
    check(group_line in chip["title"], "refresh tooltip lists names and ambient time", chip["title"])
    check(holder["calls"] == 1, "refresh invoked controller once", str(holder["calls"]))
    wait_until(lambda: jj(host, "document.getElementById('toast').hidden") is True, timeout=6.5, what="toast auto-dismiss")
    grab(host, outdir, "gacha_1440x900_refreshed.png", report)

    # refresh: asynchronous dispatch + host notification
    holder["result"] = None
    click(host, "#btnRefresh")
    wait_js(host, "({busy:document.documentElement.dataset.busy, disabled:document.getElementById('btnRefresh').disabled, label:document.getElementById('refreshLabel').textContent, chip:document.getElementById('newChipText').textContent})",
            lambda d: d and d["busy"] == "1", timeout=6, what="refresh dispatched busy state")
    busy = jj(host, "({disabled:document.getElementById('btnRefresh').disabled, aria:document.getElementById('btnRefresh').getAttribute('aria-busy'), label:document.getElementById('refreshLabel').textContent, chip:document.getElementById('newChipText').textContent, cls:document.getElementById('newChip').className})")
    check(busy["disabled"] and busy["aria"] == "true" and busy["label"] == zh("refreshBusy") and busy["chip"] == zh("refreshing"), "busy refresh disables button and shows progress copy", str(busy))
    check("is-busy" in busy["cls"], "refresh chip pulses while busy")
    click(host, "#btnRefresh")
    pump(0.15)
    check(holder["calls"] == 2, "disabled refresh button ignores a second click while busy", str(holder["calls"]))
    host.bridge.get_snapshot()
    check(host.bridge.get_snapshot()["busy"] is True, "bridge reports busy after dispatch")
    host.bridge.notify_updated({"new_mode": "none", "new_count": 0, "new_groups": []})
    wait_js(host, "({mode:document.documentElement.dataset.lastMode, busy:document.documentElement.dataset.busy, chip:document.getElementById('newChipText').textContent, disabled:document.getElementById('btnRefresh').disabled, label:document.getElementById('refreshLabel').textContent})",
            lambda d: d and d["busy"] == "0" and d["mode"] == "none", timeout=8, what="async refresh completion")
    done = jj(host, "({chip:document.getElementById('newChipText').textContent, disabled:document.getElementById('btnRefresh').disabled, label:document.getElementById('refreshLabel').textContent, toast:document.getElementById('toast').textContent})")
    check(done["chip"] == zh("chipNone") and not done["disabled"] and done["label"] == zh("refresh"), "host notification clears busy state and updates chip", str(done))
    check(zh("refreshDone") in done["toast"], "completion toast shown after notified refresh", done["toast"])

    # refresh failure is reported, never thrown to the page as a crash
    holder["result"] = RuntimeError("C:\\secret\\gacha_history.json is locked")
    click(host, "#btnRefresh")
    wait_js(host, "({busy:document.documentElement.dataset.busy, toast:document.getElementById('toast').textContent, cls:document.getElementById('toast').className})",
            lambda d: d and d["busy"] == "0" and d["toast"] == zh("err_refresh_failed"), timeout=8, what="refresh failure toast")
    fail_state = jj(host, "({toast:document.getElementById('toast').textContent, hidden:document.getElementById('toast').hidden, disabled:document.getElementById('btnRefresh').disabled, ready:document.documentElement.dataset.ready, noticeHidden:document.getElementById('notice').hidden, notice:document.getElementById('notice').textContent})")
    check(fail_state["toast"] == zh("err_refresh_failed") and not fail_state["hidden"] and not fail_state["disabled"], "refresh failure shows localized error toast and re-enables", str(fail_state))
    check("secret" not in fail_state["toast"] and fail_state["noticeHidden"], "refresh failure leaks no path and keeps page usable", str(fail_state))
    wait_until(lambda: jj(host, "document.getElementById('toast').hidden") is True, timeout=9, what="error toast dismiss")
    holder["result"] = None

    # export JSON / CSV always full history
    dialogs.save_path = os.path.join(tmp.name, "export.json")
    click(host, "#btnExportJson")
    wait_js(host, "({text:document.getElementById('toast').textContent, cls:document.getElementById('toast').className, hidden:document.getElementById('toast').hidden})",
            lambda d: d and not d["hidden"] and d["text"].startswith(zh("exportDone", fmt="JSON", n=486)), timeout=8, what="export json toast")
    toast = jj(host, "({text:document.getElementById('toast').textContent, cls:document.getElementById('toast').className})")
    check(toast["text"] == zh("exportDone", fmt="JSON", n=486) and "is-ok" in toast["cls"], "export JSON toast reports full history count", str(toast))
    exported = json.load(open(dialogs.save_path, encoding="utf-8"))
    check(len(exported["records"]) == 486 and exported["uid"] == "DEMO-UID-0001", "exported JSON contains the full 486-record save (not the 420 filtered view)", str(len(exported["records"])))
    check(any(r["time"] < (now - timedelta(days=180)).strftime("%Y-%m-%d %H:%M:%S") for r in exported["records"]), "exported JSON includes records outside 近 180 天")
    dialogs.save_path = os.path.join(tmp.name, "export.csv")
    click(host, "#btnExportCsv")
    wait_js(host, "document.getElementById('toast').textContent",
            lambda d: d == zh("exportDone", fmt="CSV", n=486), timeout=8, what="export csv toast")
    raw_csv = open(dialogs.save_path, encoding="utf-8-sig").read()
    check(raw_csv.startswith("时间,类型,名称,卡池,名称颜色,推断稀有度,距上次金色抽数,同秒序号"), "CSV header uses production export_csv columns")
    rows_csv = list(csv.reader(raw_csv.splitlines()))
    check(len(rows_csv) == 487 and any(r[2] == "旧日晨星" for r in rows_csv), "CSV contains 486 records incl. old gold outside window", str(len(rows_csv)))
    dialogs.save_path = ""
    click(host, "#btnExportJson")
    wait_js(host, "document.getElementById('toast').textContent", lambda d: d == zh("exportCancelled"), timeout=6, what="export cancel toast")
    check(len(dialogs.calls) >= 3 and dialogs.calls[-1][2] == "gacha_history.json", "export dialogs only suggest filenames; the page never passed a path")

    # import JSON: valid record merges & refreshes the current 180-day view
    imp = os.path.join(tmp.name, "import_ok.json")
    new_rec = {"name": "导入角色丁", "type": "角色", "banner": "限时独白", "color": "purple",
               "time": (now - timedelta(minutes=40)).strftime("%Y-%m-%d %H:%M:%S")}
    with open(imp, "w", encoding="utf-8") as fh:
        json.dump({"uid": "OTHER-UID", "records": [new_rec]}, fh, ensure_ascii=False)
    dialogs.open_path = imp
    click(host, "#btnImport")
    wait_js(host, "({text:document.getElementById('toast').textContent, save:document.documentElement.dataset.save, view:document.documentElement.dataset.view})",
            lambda d: d and d["save"] == "487" and d["text"] == zh("importDone", added=1, total=487), timeout=8, what="import success refresh")
    toast = jj(host, "({text:document.getElementById('toast').textContent, cls:document.getElementById('toast').className})")
    check(toast["text"] == zh("importDone", added=1, total=487) and "is-ok" in toast["cls"], "import success toast", str(toast))
    stored = json.load(open(paths["demo"], encoding="utf-8"))
    check(len(stored["records"]) == 487 and stored["uid"] == "DEMO-UID-0001", "import merged into save, kept existing uid", str(len(stored["records"])))
    check(sum(1 for r in stored["records"] if r.get("name") == "导入角色丁") == 1, "imported record present once in saved history")
    hist = stored
    v_imp = check_state(host, hist, "all", "180", "all", "after import all/180")
    check(v_imp["total"] == 421 and v_imp["purple"] == 63 and v_imp["chars"] == v["chars"] + 1, "import updates stats in place (421 pulls, +1 purple, +1 character)", str((v_imp["total"], v_imp["purple"], v_imp["chars"])))
    check(jj(host, "document.documentElement.dataset.view") == "all|180", "import keeps current tab/range (all/180)")

    # invalid import: structured error, toast, page remains fully usable
    bad = os.path.join(tmp.name, "bad_import.json")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write("{not valid json !!!")
    dialogs.open_path = bad
    click(host, "#btnImport")
    wait_js(host, "({text:document.getElementById('toast').textContent, cls:document.getElementById('toast').className, hidden:document.getElementById('toast').hidden, disabled:document.getElementById('btnImport').disabled})",
            lambda d: d and not d["hidden"] and d["text"] == zh("err_import_invalid_json"), timeout=8, what="invalid import toast")
    bad_state = jj(host, "({text:document.getElementById('toast').textContent, cls:document.getElementById('toast').className, ready:document.documentElement.dataset.ready, disabled:document.getElementById('btnImport').disabled, save:document.documentElement.dataset.save, notice:document.getElementById('notice').hidden, role:document.getElementById('toast').getAttribute('role')})")
    check(bad_state["text"] == zh("err_import_invalid_json") and "is-error" in bad_state["cls"] and bad_state["role"] == "alert", "invalid JSON import shows localized error alert", str(bad_state))
    check(bad_state["ready"] == "1" and not bad_state["disabled"] and bad_state["save"] == "487" and bad_state["notice"], "invalid import leaves page usable and save untouched", str(bad_state))
    grab(host, outdir, "gacha_1440x900_import_error.png", report)
    stored = json.load(open(paths["demo"], encoding="utf-8"))
    check(len(stored["records"]) == 487, "save unchanged after invalid import")
    # another invalid shape + duplicate import + cancel
    shape = os.path.join(tmp.name, "shape_import.json")
    with open(shape, "w", encoding="utf-8") as fh:
        json.dump({"records": {"not": "a list"}}, fh)
    dialogs.open_path = shape
    click(host, "#btnImport")
    wait_js(host, "document.getElementById('toast').textContent", lambda d: d == zh("err_import_invalid_shape"), timeout=8, what="invalid shape toast")
    CHECKS.append("invalid import shape shows localized error")
    dialogs.open_path = imp
    click(host, "#btnImport")
    wait_js(host, "({text:document.getElementById('toast').textContent, save:document.documentElement.dataset.save})",
            lambda d: d and d["save"] == "487" and d["text"] == zh("importDone", added=0, total=487), timeout=8, what="duplicate import adds nothing")
    CHECKS.append("duplicate import reports 0 added")
    dialogs.open_path = ""
    click(host, "#btnImport")
    wait_js(host, "document.getElementById('toast').textContent", lambda d: d == zh("importCancelled"), timeout=6, what="import cancel toast")
    CHECKS.append("cancelled import shows neutral notice")

    # English UI on the same page code (local dictionary)
    collect_err(host, report, "demo-zh")
    close_host(host)

    # ---------------------------------------------------------------- thumbnail matrix host (zh)
    # Independent expectation table above -> production DTO -> real DOM decode.
    matrix_v = build_view(icon_hist, "all", "180")
    matrix_rows = {r["name"]: r for g in matrix_v["groups"] for r in g["rows"]}
    check(set(matrix_rows) == set(ICON_MATRIX_EXPECTED), "matrix fixture contains every synthetic category exactly once", str(sorted(set(ICON_MATRIX_EXPECTED) - set(matrix_rows))))
    for name, want in ICON_MATRIX_EXPECTED.items():
        check(matrix_rows[name]["icon"] == want, f"icon map: {name} -> {want or 'letter fallback'}", matrix_rows[name]["icon"])
    _matrix_ids = {v for v in ICON_MATRIX_EXPECTED.values() if v}
    check(set(matrix_v["icons"]) == _matrix_ids, f"matrix icon table holds exactly the {len(_matrix_ids)} referenced bundled files", str(sorted(matrix_v["icons"])))
    check(all(len(u) < 16000 for u in matrix_v["icons"].values()) and all(matrix_rows[n]["icon"] == "" for n, w in ICON_MATRIX_EXPECTED.items() if not w), "mapped DTO stays small and unknown names carry no icon id")
    report["thumbnails"] = {"icons_referenced": sorted(matrix_v["icons"].keys()),
                            "data_url_bytes": {k: len(v) for k, v in matrix_v["icons"].items()}}
    ctrl_matrix = NativeGachaController(dialogs=FakeDialogs(), history_path=paths["icons"])
    host_matrix = GachaHost(ctrl_matrix, "zh", 1440, 900)
    host_matrix.show()
    wait_ready(host_matrix)
    vm = check_state(host_matrix, icon_hist, "all", "180", "all", "thumbnail matrix all/180")
    matrix_load = jj(host_matrix, AVATAR_LOAD_JS)
    report["thumbnails"]["matrix_default"] = matrix_load
    check(matrix_load["loaded"] == matrix_load["total"] == 30 and matrix_load["fallbackAvatars"] == 9,
          "matrix all/180: 30 decoded art avatars (halo+detail) and 9 letter fallbacks", str(matrix_load))
    layout_m = layout_of(host_matrix)
    check(layout_m["docScrollWidth"] <= layout_m["docClientWidth"] + 1 and not layout_m["offenders"], "matrix default: no horizontal overflow", str(layout_m["offenders"]))
    grab(host_matrix, outdir, "gacha_1440x900_thumbnails_matrix.png", report)
    halo_crop = grab_crop(host_matrix, outdir, "gacha_crop_halo_2x.png", "#haloCard", zoom=2, report=report)
    detail_crop = grab_crop(host_matrix, outdir, "gacha_crop_detail_2x.png", ".records-card", zoom=2, max_css_height=350, report=report)
    check(halo_crop["pixelHeight"] > halo_crop["sourceRectDevicePx"][3] and detail_crop["pixelWidth"] > detail_crop["sourceRectDevicePx"][2],
          "inspection crops are enlarged copies of the real render", str((halo_crop, detail_crop)))
    # client-side quick filter keeps the same decoded thumbnails and fallbacks
    click(host_matrix, '#quickFilter [data-star="high"]')
    check_state(host_matrix, icon_hist, "all", "180", "high", "thumbnail matrix high-only filter")
    grab(host_matrix, outdir, "gacha_1440x900_thumbnails_high.png", report)
    click(host_matrix, '.pool-tab[data-pool="固定独白"]')
    wait_view(host_matrix, "固定独白", "180")
    check_state(host_matrix, icon_hist, "固定独白", "180", "high", "thumbnail matrix single-pool high filter")
    click(host_matrix, '#quickFilter [data-star="all"]')
    check_state(host_matrix, icon_hist, "固定独白", "180", "all", "thumbnail matrix missing-fallback mix")
    matrix_focus = jj(host_matrix, "(function(){var h=Array.from(document.querySelectorAll('#haloList .halo-row')).map(function(r){var a=r.querySelector('.halo-avatar');return {name:r.querySelector('.halo-name').textContent,art:a.classList.contains('has-art'),glyph:a.textContent,icon:a.getAttribute('data-icon')||''};});var rows=Array.from(document.querySelectorAll('#recordsBody tr:not(.group-row):not(.empty-row)')).map(function(r){var a=r.querySelector('.mini-avatar');return {name:r.querySelector('.record-label').textContent,color:r.querySelector('.record-name').className.replace('record-name ',''),art:a.classList.contains('has-art'),glyph:a.textContent,icon:a.getAttribute('data-icon')||''};});return {halo:h,rows:rows};})()")
    report["thumbnails"]["missing_fallback_view"] = matrix_focus
    check(any(not x["art"] and x["glyph"] in ("白", "旧") for x in matrix_focus["halo"]) and any(x["art"] for x in matrix_focus["halo"]), "missing-icon halo rows keep gold/purple letter badges beside real art", str(matrix_focus["halo"]))
    check(any(not x["art"] and x["glyph"] == "未" for x in matrix_focus["rows"]) and any(x["art"] for x in matrix_focus["rows"]), "missing-icon detail rows keep their glyph beside real art", str(matrix_focus["rows"]))
    grab(host_matrix, outdir, "gacha_1440x900_missing_fallback.png", report)
    # all-time rerenders with the same local table only; no extra network paths
    click(host_matrix, '#rangeGroup .seg-btn[data-range="all"]')
    wait_view(host_matrix, "固定独白", "all")
    check_state(host_matrix, icon_hist, "固定独白", "all", "all", "thumbnail matrix all-time")
    collect_err(host_matrix, report, "thumbnails-matrix")
    close_host(host_matrix)

    # ---------------------------------------------------------------- corrupt-but-sniffable JPEG -> onerror fallback
    bad_assets = os.path.join(tmp.name, "bad_icons")
    os.makedirs(bad_assets)
    shutil.copyfile(os.path.join(ROOT, "gui", "assets", "gacha", "char_afu.jpg"), os.path.join(bad_assets, "char_afu.jpg"))
    with open(os.path.join(bad_assets, "char_broken.jpg"), "wb") as fh:
        fh.write(b"\xff\xd8\xff\xe0CSP_THUMBNAIL_DELIBERATELY_CORRUPT\xff\xd9")
    bad_map = {"可解码图标": "char_afu.jpg", "损坏图片": "char_broken.jpg"}
    bad_hist = finalize_records([
        rec_of("损坏图片", "限时剧目", "gold", now - timedelta(minutes=3), n=1),
        rec_of("可解码图标", "限时剧目", "purple", now - timedelta(minutes=4), n=2),
        rec_of("未映射名字", "限时剧目", "blue", now - timedelta(minutes=5), n=3),
    ], "BAD-ICON-UID", (now - timedelta(minutes=3)).strftime("%Y-%m-%d %H:%M:%S"))
    paths["bad_icons"] = os.path.join(tmp.name, "bad_icon_history.json")
    with open(paths["bad_icons"], "w", encoding="utf-8") as fh:
        json.dump(bad_hist, fh, ensure_ascii=False)
    wgb._ICON_CACHE.clear()
    with mock.patch.object(gacha, "GACHA_ASSET_DIR", bad_assets), \
         mock.patch.object(gacha, "_ICON_MAP_CACHE", bad_map), \
         mock.patch.object(wgb, "ICON_ASSET_ROOT", os.path.realpath(bad_assets)):
        raw_bad = build_view(bad_hist, "all", "180")
        raw_bad_rows = {r["name"]: r["icon"] for g in raw_bad["groups"] for r in g["rows"]}
        check(set(raw_bad["icons"]) == {"char_afu.jpg", "char_broken.jpg"} and raw_bad_rows["损坏图片"] == "char_broken.jpg",
              "synthetic bad-JPEG fixture reaches the page as a controlled data URL", str(raw_bad_rows))
        check(raw_bad_rows["可解码图标"] == "char_afu.jpg" and raw_bad_rows["未映射名字"] == "", "same fixture maps its valid and missing neighbours correctly", str(raw_bad_rows))
        ctrl_bad = NativeGachaController(dialogs=FakeDialogs(), history_path=paths["bad_icons"])
        host_bad = GachaHost(ctrl_bad, "zh", 1440, 900)
        try:
            host_bad.show()
            wait_ready(host_bad)
            wait_js(host_bad, AVATAR_LOAD_JS, lambda d: d and d["pending"] == 0 and d["broken"] == 0, timeout=8.0, what="corrupt JPEG onerror fallback settles")
            vbad = check_state(host_bad, bad_hist, "all", "180", "all", "corrupt JPEG onerror fallback", force_fallback={"char_broken.jpg"})
            bad_ui = jj(host_bad, "(function(){var h=Array.from(document.querySelectorAll('#haloList .halo-avatar')).map(function(a){return {art:a.classList.contains('has-art'),glyph:a.textContent,icon:a.getAttribute('data-icon')||'',img:!!a.querySelector('img')};});var d=Array.from(document.querySelectorAll('#recordsBody .mini-avatar')).map(function(a){return {art:a.classList.contains('has-art'),glyph:a.textContent,icon:a.getAttribute('data-icon')||'',img:!!a.querySelector('img')};});return {halo:h,detail:d};})()")
            report["thumbnails"]["corrupt_fallback"] = bad_ui
            check(bad_ui["halo"][0] == {"art": False, "glyph": "损", "icon": "", "img": False}, "decode-failing halo thumbnail resets to its gold letter badge in place", str(bad_ui["halo"]))
            check(bad_ui["detail"][0] == {"art": False, "glyph": "损", "icon": "", "img": False} and bad_ui["detail"][1]["art"] is True and bad_ui["detail"][2] == {"art": False, "glyph": "未", "icon": "", "img": False},
                  "onerror fallback is confined to the broken row; valid and unmapped neighbours are unchanged", str(bad_ui["detail"]))
            check(set(vbad["icons"]) == {"char_afu.jpg", "char_broken.jpg"}, "bad fixture still exposes only whitelisted local ids")
            grab(host_bad, outdir, "gacha_1440x900_corrupt_fallback.png", report)
            collect_err(host_bad, report, "corrupt-icon")
        finally:
            close_host(host_bad)
            wgb._ICON_CACHE.clear()

    # ---------------------------------------------------------------- english host
    dialogs_en = FakeDialogs()
    ctrl_en = NativeGachaController(dialogs=dialogs_en, history_path=paths["demo"])
    host_en = GachaHost(ctrl_en, "en", 1440, 900)
    host_en.show()
    wait_ready(host_en)
    hist_now = json.load(open(paths["demo"], encoding="utf-8"))
    en_ui = jj(host_en, "({lang:document.documentElement.lang, dataLang:document.documentElement.dataset.language, title:document.title, h1:document.querySelector('.page-title').textContent, buttons:Array.from(document.querySelectorAll('.gacha-actions .btn')).map(function(b){return b.textContent.trim();}), tabs:Array.from(document.querySelectorAll('.pool-tab .pool-label')).map(function(e){return e.textContent;}), ranges:Array.from(document.querySelectorAll('#rangeGroup .seg-btn')).map(function(e){return e.textContent;}), heads:Array.from(document.querySelectorAll('#recordsTable thead th')).map(function(e){return e.textContent;}), statLabels:Array.from(document.querySelectorAll('.stat-label span:last-child')).map(function(e){return e.textContent;}), chip:document.getElementById('newChipText').textContent, quick:Array.from(document.querySelectorAll('#quickFilter button')).map(function(e){return e.textContent;})})")
    check(en_ui["lang"] == "en" and en_ui["dataLang"] == "en" and en_ui["title"] == en("title") + " · Silver Palace", "English mode sets lang/title", str((en_ui["lang"], en_ui["title"])))
    check(en_ui["h1"] == en("title") and en_ui["buttons"] == [en("refresh"), en("exportJson"), en("exportCsv"), en("importJson")], "English heading and action buttons", str((en_ui["h1"], en_ui["buttons"])))
    check(en_ui["tabs"] == [en("poolAll"), en("poolLimitedPlay"), en("poolLimitedMonologue"), en("poolStandardPlay"), en("poolStandardMonologue")], "English pool tabs", str(en_ui["tabs"]))
    check(en_ui["ranges"] == [en("range180"), en("rangeAll")], "English range labels", str(en_ui["ranges"]))
    check(en_ui["heads"] == [en("colTime"), en("colName"), en("colPool"), en("colRarity"), en("colSince")], "English table headers", str(en_ui["heads"]))
    check(en_ui["statLabels"] == [en("statTotal"), en("statGold"), en("statPurple"), en("statAvg"), en("statPity"), en("statChars")], "English stat labels", str(en_ui["statLabels"]))
    check(en_ui["chip"] == en("chipIdle") and en_ui["quick"] == [en("quickAll"), en("quickHigh"), en("quickGold")], "English chip and quick filters", str((en_ui["chip"], en_ui["quick"])))
    env = build_view(hist_now, "all", "180")
    en_vals = jj(host_en, STATS_JS)
    check(en_vals["total"] == str(env["total"]) == "421" and en_vals["gold"] == "7" and en_vals["purple"] == "63", "English mode shows same real counts", str((en_vals["total"], en_vals["gold"], en_vals["purple"])))
    check(en_vals["statSubs"] == 0 and en_vals["infoNode"] is False and env["avg_text"] == "60.1" and en_vals["avg"] == env["avg_text"], "English stat cards show values only", str((en_vals["statSubs"], en_vals["infoNode"], en_vals["avg"], env["avg_text"])))
    check(en_vals["pity"] == en("splitPity") and "textual" in en_vals["pityClass"], "English all-pool pity reads split label", en_vals["pity"])
    check(en_vals["updated"] == en("updatedAt", t=env["updated"][:16]) and en_vals["updatedTitle"] == en("updatedTitle"), "English updated line + tooltip", str((en_vals["updated"], en_vals["updatedTitle"])))
    check(en_vals["tableFoot"] == en("tableFoot") and en_vals["ledgerFoot"] == 0 and en_vals["haloFoot"] == 0, "English footnote clean-up", str((en_vals["tableFoot"], en_vals["ledgerFoot"], en_vals["haloFoot"])))
    en_lanes = jj(host_en, LANES_JS)
    exp_lane0 = env["lanes"][0]
    check(en_lanes["lanes"][0]["count"] == en("laneCount", n=exp_lane0["count"], g=exp_lane0["gold"], p=exp_lane0["purple"]), "English lane count", en_lanes["lanes"][0]["count"])
    check(en_lanes["lanes"][0]["avg"] == en("laneAvg", v=exp_lane0["avg_text"]) and en_lanes["lanes"][0]["pity"] == en("lanePity", n=exp_lane0["pity"]), "English lane metrics", str((en_lanes["lanes"][0]["avg"], en_lanes["lanes"][0]["pity"])))
    en_halo = jj(host_en, HALO_JS)
    check(en_halo["count"] == en("haloCount", g=env["gold"], p=env["purple"]) and en_halo["footNode"] is False, "English halo header count only", str((en_halo["count"], en_halo["footNode"])))
    en_tbl = jj(host_en, TABLE_JS)
    check(en_tbl["caption"] == en("orderGrouped") and en_tbl["foot"] == en("footCounts", save=487, shown=421), "English table ordering caption + foot counts", str((en_tbl["caption"], en_tbl["foot"])))
    check(len(en_tbl["rows"]) == 421 and len(en_tbl["groups"]) == 4, "English table renders 421 rows and 4 banner groups", str((len(en_tbl["rows"]), len(en_tbl["groups"]))))
    check(all(r["rarity"] in (en("rarityGold"), en("rarityPurple"), en("rarityBlue"), en("rarityNormal")) for r in en_tbl["rows"]), "English rarity labels", str(sorted(set(r["rarity"] for r in en_tbl["rows"]))))
    check(all(r["since"].startswith(en("sincePullUnit")) or r["since"].startswith(en("sincePityUnit")) for r in en_tbl["rows"]), "English since units", str([r["since"] for r in en_tbl["rows"][:4]]))
    check(all(("is-gold" in r["sinceClass"]) == (r["since"].startswith(en("sincePullUnit"))) for r in en_tbl["rows"]), "English since class matches gold rows")
    check(all(r["pool"] in [en("poolLimitedPlay"), en("poolLimitedMonologue"), en("poolStandardPlay"), en("poolStandardMonologue")] for r in en_tbl["rows"]), "English banner names in the detail table")
    layout_en = layout_of(host_en)
    check(layout_en["docScrollWidth"] <= layout_en["docClientWidth"] + 1 and not layout_en["offenders"], "English layout has no horizontal overflow", str(layout_en["offenders"]))
    grab(host_en, outdir, "gacha_1440x900_en.png", report)
    click(host_en, '#quickFilter [data-star="gold"]')
    wait_js(host_en, "document.getElementById('recordsCaption').textContent", lambda d: d == en("orderGrouped"), timeout=5, what="English quick filter caption")
    check(jj(host_en, "({pressed:document.querySelector('#quickFilter [data-star].is-active').getAttribute('data-star'), foot:document.getElementById('footCounts').textContent})") == {"pressed": "gold", "foot": en("footCounts", save=487, shown=env["gold"])}, "English gold filter state stays visible on the button + foot counts")
    CHECKS.append("English quick filter caption localized")
    click(host_en, '.pool-tab[data-pool="限时独白"]')
    wait_view(host_en, "限时独白", "180")
    en_pool = jj(host_en, "({avg:document.querySelector('.lane-avg-text').textContent, pity:document.getElementById('statPityValue').textContent, sub:!!document.getElementById('statPitySub'), caption:document.getElementById('recordsCaption').textContent, rows:document.querySelectorAll('#recordsBody tr:not(.group-row)').length})")
    check(en_pool["avg"] == en("laneAvg", v=build_view(hist_now, "限时独白", "180")["lanes"][0]["avg_text"]) and en_pool["pity"] == str(build_view(hist_now, "限时独白", "180")["pity_value"]) and en_pool["pity"] == "9" and en_pool["sub"] is False, "English single-pool metrics (imported purple raises pity to 9)", str(en_pool))
    check(en_pool["caption"] == en("orderTime") and en_pool["rows"] == 2, "English single-pool gold-only table: ordering caption + rows", str((en_pool["caption"], en_pool["rows"])))
    click(host_en, '#quickFilter [data-star="all"]')
    click(host_en, '#rangeGroup .seg-btn[data-range="all"]')
    wait_view(host_en, "限时独白", "all")
    check(jj(host_en, "({total:document.getElementById('statTotalValue').textContent, subs:document.querySelectorAll('.stat-sub').length})") == {"total": str(build_view(hist_now, "限时独白", "all")["total"]), "subs": 0}, "English all-time view updates the total value and keeps stat cards caption-free")
    bad_en = os.path.join(tmp.name, "bad_en.json")
    with open(bad_en, "w", encoding="utf-8") as fh:
        fh.write("{broken")
    dialogs_en.open_path = bad_en
    click(host_en, "#btnImport")
    wait_js(host_en, "({text:document.getElementById('toast').textContent, cls:document.getElementById('toast').className, hidden:document.getElementById('toast').hidden})",
            lambda d: d and not d["hidden"] and "is-error" in d["cls"], timeout=8, what="English import error")
    t_en = jj(host_en, "({text:document.getElementById('toast').textContent, role:document.getElementById('toast').getAttribute('role')})")
    check(t_en["text"] == en("err_import_invalid_json") and t_en["role"] == "alert", "English error toast localized", str(t_en))
    grab(host_en, outdir, "gacha_1440x900_en_error.png", report)
    collect_err(host_en, report, "demo-en")
    close_host(host_en)

    # ---------------------------------------------------------------- empty host
    ctrl_empty = NativeGachaController(dialogs=FakeDialogs(), history_path=paths["empty"])
    host_empty = GachaHost(ctrl_empty, "zh", 1440, 900)
    host_empty.show()
    wait_ready(host_empty)
    ve = check_state(host_empty, empty, "all", "180", "all", "empty all/180")
    stats_e = jj(host_empty, "({total:document.getElementById('statTotalValue').textContent,gold:document.getElementById('statGoldValue').textContent,purple:document.getElementById('statPurpleValue').textContent,avg:document.getElementById('statAvgValue').textContent,pity:document.getElementById('statPityValue').textContent,chars:document.getElementById('statCharsValue').textContent,subs:document.querySelectorAll('.stat-sub').length,infoNode:!!document.getElementById('infoText')})")
    check(stats_e["total"] == "0" and stats_e["gold"] == "0" and stats_e["purple"] == "0" and stats_e["avg"] == "—", "empty stats values", str(stats_e))
    check(stats_e["pity"] == zh("splitPity") and stats_e["chars"] == "0" and stats_e["subs"] == 0 and stats_e["infoNode"] is False, "empty stats keep values only (no explanatory sub-captions)", str(stats_e))
    grab(host_empty, outdir, "gacha_1440x900_empty.png", report)
    click(host_empty, '.pool-tab[data-pool="固定独白"]')
    wait_view(host_empty, "固定独白", "180")
    ve1 = check_state(host_empty, empty, "固定独白", "180", "all", "empty 固定独白/180")
    check(jj(host_empty, "({pity:document.getElementById('statPityValue').textContent, sub:!!document.getElementById('statPitySub')})") == {"pity": "0", "sub": False}, "empty single pool shows numeric pity 0 with no sub-caption")
    grab(host_empty, outdir, "gacha_1440x900_empty_pool.png", report)
    click(host_empty, '#rangeGroup .seg-btn[data-range="all"]')
    wait_view(host_empty, "固定独白", "all")
    check_state(host_empty, empty, "固定独白", "all", "all", "empty 固定独白/至今")
    click(host_empty, '.pool-tab[data-pool="all"]')
    wait_view(host_empty, "all", "all")
    check_state(host_empty, empty, "all", "all", "all", "empty all/至今")
    collect_err(host_empty, report, "empty")
    close_host(host_empty)

    # ---------------------------------------------------------------- long-list host
    t_long = time.time()
    ctrl_long = NativeGachaController(dialogs=FakeDialogs(), history_path=paths["long"])
    host_long = GachaHost(ctrl_long, "zh", 1440, 900)
    host_long.show()
    wait_ready(host_long)
    report["long_ready_seconds"] = round(time.time() - t_long, 2)
    vl = check_state(host_long, long_hist, "all", "180", "all", "long list all/180")
    lay = layout_of(host_long)
    check(lay["rows"] == 1400 and lay["groupRows"] == 4, "long list renders all 1400 records + 4 group rows", str((lay["rows"], lay["groupRows"])))
    check(lay["docScrollWidth"] <= lay["docClientWidth"] + 1 and lay["salonScrollWidth"] <= lay["salonClientWidth"] + 1 and not lay["offenders"], "long list has no page-level horizontal overflow", str(lay["offenders"]))
    check(lay["rsScrollWidth"] <= lay["rsClientWidth"] + 1, "long list table fits the records scroller width", f"{lay['rsScrollWidth']} > {lay['rsClientWidth']}")
    check(lay["tracks"][0]["bars"] == len(vl["lanes"][0]["bars"]) and lay["tracks"][0]["scrollWidth"] > lay["tracks"][0]["clientWidth"] + 1, "many-gold lane scrolls inside its own track", str(lay["tracks"][0]))
    check(lay["tracks"][3]["scrollWidth"] <= lay["tracks"][3]["clientWidth"] + 1, "short lane does not scroll", str(lay["tracks"][3]))
    ell = jj(host_long, "(function(){var els=Array.from(document.querySelectorAll('#recordsBody .record-label')); var long=els.filter(function(e){return e.textContent.length>20;}); var e=long[0]; var cell=e.closest('td'); var tr=cell.closest('tr'); var table=document.getElementById('recordsTable'); return {count:long.length, text:e.textContent.slice(0,24), clipped:e.scrollWidth>e.clientWidth+1, cellClipped:cell.scrollWidth>cell.clientWidth+1, rowRight:Math.round(tr.getBoundingClientRect().right), tableRight:Math.round(table.getBoundingClientRect().right)};})()")
    check(ell["count"] > 10 and ell["clipped"] and not ell["cellClipped"], "over-long names are ellipsized inside the label without widening the cell", str(ell))
    check(ell["rowRight"] <= ell["tableRight"] + 1, "table row never exceeds the table width", str(ell))
    long_stats = jj(host_long, STATS_JS)
    check(long_stats["total"] == "1400" and long_stats["gold"] == str(vl["gold"]) and long_stats["avg"] == vl["avg_text"], "long list stats match aggregation", str((long_stats["total"], long_stats["gold"], long_stats["avg"])))
    grab(host_long, outdir, "gacha_1440x900_longlist.png", report)
    click(host_long, '.pool-tab[data-pool="限时剧目"]')
    wait_view(host_long, "限时剧目", "180")
    vlp = check_state(host_long, long_hist, "限时剧目", "180", "all", "long list single pool with 20 gold bars")
    lay_p = layout_of(host_long)
    check(lay_p["docScrollWidth"] <= lay_p["docClientWidth"] + 1 and not lay_p["offenders"], "long single-pool view has no page-level horizontal overflow", str(lay_p["offenders"]))
    check(lay_p["tracks"][0]["scrollWidth"] > lay_p["tracks"][0]["clientWidth"] + 1 and lay_p["tracks"][0]["bars"] == len(vlp["lanes"][0]["bars"]), "20-gold lane is horizontally scrollable in its track", str(lay_p["tracks"][0]))
    # keyboard scroll on the ledger still works while the lane overflows only internally
    run_js(host_long, "(function(){var t=document.querySelector('.lane-track'); t.scrollLeft=9999; return t.scrollLeft;})()")
    pump(0.1)
    scrolled = jj(host_long, "(function(){var t=document.querySelector('.lane-track'); return {left:t.scrollLeft,max:t.scrollWidth-t.clientWidth, docX:document.documentElement.scrollLeft, salonX:document.querySelector('.salon').scrollLeft};})()")
    check(scrolled["left"] > 0 and scrolled["left"] <= scrolled["max"] + 1 and scrolled["docX"] == 0 and scrolled["salonX"] == 0, "lane scrolls horizontally without moving the page", str(scrolled))
    grab(host_long, outdir, "gacha_1440x900_longlist_pool.png", report)
    collect_err(host_long, report, "long")
    close_host(host_long)

    # ---------------------------------------------------------------- narrow logical viewport at DPR 1 (1024x576)
    ctrl_narrow = NativeGachaController(dialogs=FakeDialogs(), history_path=paths["demo"])
    host_narrow = GachaHost(ctrl_narrow, "zh", 1024, 576)
    host_narrow.show()
    wait_ready(host_narrow)
    width_actual = jj(host_narrow, "({w:innerWidth,h:innerHeight,dpr:window.devicePixelRatio})")
    report["narrow_viewport"] = width_actual
    check(width_actual["w"] == 1024 and width_actual["h"] == 576, "1024x576 logical viewport", str(width_actual))
    lay_n = layout_of(host_narrow)
    check(lay_n["docScrollWidth"] <= lay_n["docClientWidth"] + 1 and lay_n["salonScrollWidth"] <= lay_n["salonClientWidth"] + 1 and not lay_n["offenders"], "1024x576 responsive layout has no horizontal overflow", str(lay_n["offenders"]))
    grab(host_narrow, outdir, "gacha_1024x576.png", report)
    click(host_narrow, '.pool-tab[data-pool="限时独白"]')
    wait_view(host_narrow, "限时独白", "180")
    lay_n2 = layout_of(host_narrow)
    check(lay_n2["docScrollWidth"] <= lay_n2["docClientWidth"] + 1 and not lay_n2["offenders"], "1024x576 single-pool view has no horizontal overflow", str(lay_n2["offenders"]))
    grab(host_narrow, outdir, "gacha_1024x576_pool.png", report)
    collect_err(host_narrow, report, "narrow")
    close_host(host_narrow)

    # ---------------------------------------------------------------- DPR smoke children
    for scale in ("1.25", "1.50"):
        env = dict(os.environ)
        env["QT_SCALE_FACTOR"] = scale
        env["PYTHONIOENCODING"] = "utf-8"
        env.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
        proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--smoke", scale, "--outdir", outdir],
                              env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        if proc.returncode != 0:
            raise AssertionError(f"DPR smoke {scale} failed rc={proc.returncode}\nSTDOUT tail:\n{proc.stdout[-2500:]}\nSTDERR tail:\n{proc.stderr[-2500:]}")
        line = [ln for ln in proc.stdout.splitlines() if ln.startswith("SMOKE_RESULT ")]
        if not line:
            raise AssertionError(f"DPR smoke {scale} produced no result\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}")
        payload = json.loads(line[-1][len("SMOKE_RESULT "):])
        report["smoke"][scale] = payload
        check(payload.get("ok") is True, f"DPR {scale} smoke passed", str(payload))

    report["ok"] = True
    report["check_count"] = len(CHECKS)
    report["duration_seconds"] = round(time.time() - t0, 1)
    report_path = os.path.join(outdir, "gacha_verify_report.json")
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print(f"GACHA_RENDER_OK checks={len(CHECKS)} screenshots={len(report['screenshots'])} report={report_path}", flush=True)
    try:
        tmp.cleanup()
    except Exception:
        pass


# =========================================================================== DPR smoke child
def run_smoke(scale_text, outdir):
    global APP
    scale = float(scale_text)
    os.makedirs(outdir, exist_ok=True)
    register_scheme()
    APP = QApplication.instance() or QApplication([])
    tmp = tempfile.TemporaryDirectory(prefix="csp_web_gacha_smoke_")
    now = datetime.now().replace(microsecond=0)
    hist = make_demo_history(now)
    path = os.path.join(tmp.name, "demo.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(hist, fh, ensure_ascii=False)
    width, height = int(round(1280 / scale)), int(round(720 / scale))
    ctrl = NativeGachaController(dialogs=FakeDialogs(), history_path=path)
    host = GachaHost(ctrl, "zh", width, height)
    host.show()
    wait_ready(host)
    pump(0.25)
    info = jj(host, "({vw:innerWidth, vh:innerHeight, dpr:window.devicePixelRatio, ready:document.documentElement.dataset.ready, total:document.documentElement.dataset.total, save:document.documentElement.dataset.save})")
    art1 = wait_js(host, AVATAR_LOAD_JS, lambda d: d and d["pending"] == 0 and d["broken"] == 0, timeout=8.0, what="smoke thumbnail decode")
    layout = layout_of(host)
    # Verify no overflow, then exercise a pool switch + all-time at this DPR.
    ok = True
    problems = []
    if info["ready"] != "1" or info["total"] != "420" or info["save"] != "486":
        ok = False
        problems.append(f"unexpected state {info}")
    if abs(info["dpr"] - scale) > 0.03:
        ok = False
        problems.append(f"dpr {info['dpr']} != {scale}")
    if art1["total"] <= 0 or art1["loaded"] != art1["total"] or art1["remoteImages"] or art1["fallbackAvatars"] + art1["imageAvatars"] != art1["avatars"]:
        ok = False
        problems.append(f"default thumbnails not decoded at this DPR: {art1}")
    if layout["docScrollWidth"] > layout["docClientWidth"] + 1 or layout["salonScrollWidth"] > layout["salonClientWidth"] + 1 or layout["offenders"]:
        ok = False
        problems.append(f"horizontal overflow {layout['offenders']} doc {layout['docScrollWidth']}/{layout['docClientWidth']} salon {layout['salonScrollWidth']}/{layout['salonClientWidth']}")
    tag = "125" if scale < 1.4 else "150"
    name1 = f"gacha_1280x720_dpr{tag}.png"
    pix = host.view.grab()
    p1 = os.path.join(outdir, name1)
    if pix is None or pix.isNull() or not pix.save(p1, "PNG"):
        ok = False
        problems.append("failed to save first screenshot")
    shot1 = {"file": p1, "pixelWidth": int(pix.width()) if pix is not None and not pix.isNull() else 0, "pixelHeight": int(pix.height()) if pix is not None and not pix.isNull() else 0,
             "layout": {k: layout[k] for k in ("dpr", "vw", "vh", "docClientWidth", "docScrollWidth", "salonClientWidth", "salonScrollWidth", "salonScrollHeight", "rsClientWidth", "rsScrollWidth", "rsClientHeight", "rsScrollHeight", "offenders", "rows")}}
    # switch to single pool + all time
    click(host, '.pool-tab[data-pool="限时独白"]')
    wait_view(host, "限时独白", "180")
    layout2 = layout_of(host)
    if layout2["docScrollWidth"] > layout2["docClientWidth"] + 1 or layout2["salonScrollWidth"] > layout2["salonClientWidth"] + 1 or layout2["offenders"]:
        ok = False
        problems.append(f"single-pool overflow {layout2['offenders']}")
    click(host, '#rangeGroup .seg-btn[data-range="all"]')
    wait_view(host, "限时独白", "all")
    art2 = wait_js(host, AVATAR_LOAD_JS, lambda d: d and d["pending"] == 0 and d["broken"] == 0, timeout=8.0, what="smoke all-time thumbnail decode")
    if art2["total"] <= 0 or art2["loaded"] != art2["total"] or art2["remoteImages"] or art2["fallbackAvatars"] + art2["imageAvatars"] != art2["avatars"]:
        ok = False
        problems.append(f"all-time thumbnails not decoded at this DPR: {art2}")
    layout3 = layout_of(host)
    if layout3["docScrollWidth"] > layout3["docClientWidth"] + 1 or layout3["salonScrollWidth"] > layout3["salonClientWidth"] + 1 or layout3["offenders"]:
        ok = False
        problems.append(f"all-time overflow {layout3['offenders']}")
    pump(0.2)
    pix2 = host.view.grab()
    name2 = f"gacha_1280x720_dpr{tag}_pool_alltime.png"
    p2 = os.path.join(outdir, name2)
    if pix2 is None or pix2.isNull() or not pix2.save(p2, "PNG"):
        ok = False
        problems.append("failed to save second screenshot")
    shot2 = {"file": p2, "pixelWidth": int(pix2.width()) if pix2 is not None and not pix2.isNull() else 0, "pixelHeight": int(pix2.height()) if pix2 is not None and not pix2.isNull() else 0,
             "layout": {k: layout3[k] for k in ("dpr", "vw", "vh", "docClientWidth", "docScrollWidth", "salonClientWidth", "salonScrollWidth", "salonScrollHeight", "rsClientWidth", "rsScrollWidth", "rsClientHeight", "rsScrollHeight", "offenders", "rows")}}
    bad = [m for m in host.page.console if any(k in m["message"] for k in ("Refused to", "Content Security Policy", "Uncaught", "TypeError", "ReferenceError"))]
    if bad or host.interceptor.blocked or host.page.blocked_nav:
        ok = False
        problems.append(f"console/request problems console={bad[:2]} blocked={host.interceptor.blocked[:2]}")
    result = {"ok": ok, "scale": scale, "problems": problems, "info": info, "shots": [shot1, shot2],
              "thumbnails": {"default": art1, "all_time": art2},
              "console": host.page.console[:20], "blocked": host.interceptor.blocked[:5]}
    close_host(host)
    print("SMOKE_RESULT " + json.dumps(result, ensure_ascii=False), flush=True)
    try:
        tmp.cleanup()
    except Exception:
        pass
    sys.exit(0 if ok else 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", default="")
    parser.add_argument("--outdir", default=OUTDIR_DEFAULT)
    args = parser.parse_args()
    outdir = os.path.abspath(args.outdir)
    if args.smoke:
        run_smoke(args.smoke, outdir)
    else:
        run_main(outdir)


if __name__ == "__main__":
    main()
