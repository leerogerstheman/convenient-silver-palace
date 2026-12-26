"""Offline unit tests for the Overview HTML page bridge (no WebEngine needed).

Run from the CSP root with a PySide6-capable interpreter, e.g.:

    F:\\bsp\\_research\\webengine-spike\\venv\\Scripts\\python.exe tools\\test_web_overview_bridge_offline.py

Only synthetic controller state, synthetic frames and temporary in-memory data
are used.  Nothing here reads the real config, game, screenshots or user data.
"""
from __future__ import annotations

import ast
import base64
import copy
import json
import os
import re
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402

from gui.web_overview_bridge import (PREVIEW_MAX_WIDTH, STRINGS, OverviewWebBridge,  # noqa: E402
                                     localized_strings)
from sc import config, i18n  # noqa: E402

APP = QCoreApplication.instance() or QCoreApplication([])
WEB = os.path.join(ROOT, "web")


def read(name: str) -> str:
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class FakeSignals(QObject):
    log = Signal(str, str)
    busy = Signal(bool)
    frame = Signal(object)
    progress = Signal(object)
    status = Signal(object)
    stopped = Signal(str)


class FakeController(QObject):
    """Mimics only the confirmed MainWindow surface used by the bridge."""

    def __init__(self):
        super().__init__()
        self.bridge = FakeSignals()
        self.busy = False
        self._last_run = "—"
        self.cfg = {"ui": {"preview_ms": 1200}, "daily": copy.deepcopy(config.DAILY_DEFAULTS)}
        self.calls = {"launch": 0, "daily": 0, "dry": 0, "selftest": 0}
        self.stop_calls: list[str] = []
        self.raise_launch = False
        self.raise_selftest = False
        self.reject_daily = ""
        self.reject_selftest = ""
        self.raise_stop = False

    # --- same ordering as MainWindow.run_bg: busy(True), then the banner log ---
    def _start_task(self, name: str) -> None:
        self.busy = True
        self.bridge.busy.emit(True)
        self.bridge.log.emit(f"=== {name} ===", "ok")

    def do_launch_game(self):
        self.calls["launch"] += 1
        if self.raise_launch:
            raise RuntimeError("synthetic launch failure")
        self._start_task("启动游戏")

    def do_daily(self):
        self.calls["daily"] += 1
        if self.reject_daily == "raise":
            raise RuntimeError("synthetic daily failure")
        if self.reject_daily == "no_steps":
            self.bridge.log.emit("没有启用任何步骤。请先勾选要执行的项目。", "warn")
            return
        if self.reject_daily == "admin":
            self.bridge.log.emit("需要管理员权限：游戏以管理员运行，正在请求提权", "warn")
            return
        if self.reject_daily == "silent":
            return
        self._start_task("每日任务")

    def do_dry(self):
        self.calls["dry"] += 1
        if self.reject_daily == "no_steps_dry":
            self.bridge.log.emit("没有启用任何步骤。请先勾选要执行的项目。", "warn")
            return
        self._start_task("干跑分析")

    def do_selftest(self):
        self.calls["selftest"] += 1
        if self.raise_selftest:
            raise RuntimeError("synthetic self-check failure")
        if self.reject_selftest == "no_game":
            self.bridge.log.emit("没找到 SilverPalace 窗口，先把游戏打开", "err")
            return
        if self.reject_selftest == "silent":
            return
        self._start_task("环境自检")

    def request_stop(self, reason="停止按钮"):
        self.stop_calls.append(reason)
        if self.raise_stop:
            raise RuntimeError("synthetic stop failure")
        if not self.busy:
            self.bridge.log.emit("当前没有运行中的任务", "warn")
            return
        self.bridge.log.emit(f"收到停止请求（{reason}），正在中止当前任务…", "warn")

    # --- synthetic lifecycle helpers -------------------------------------
    def finish_task(self, last_run="09:15:42", stopped_log=None):
        if stopped_log:
            self.bridge.log.emit(stopped_log, "warn")
        self.busy = False
        self._last_run = last_run
        self.bridge.busy.emit(False)

    def finish_stopped(self, name="每日任务"):
        self.finish_task(last_run="09:16:08", stopped_log=f"{name} 已停止")


def new_bridge(controller=None, **kw):
    fake = controller or FakeController()
    bridge = OverviewWebBridge(fake, emit_ms=60000, **kw)
    return fake, bridge


def snap(bridge):
    s = bridge.get_snapshot()
    assert s["ok"] is True
    json.dumps(s, ensure_ascii=False)  # must stay JSON-safe
    return s


def emit_progress(fake, ev):
    fake.progress = ev
    fake.bridge.progress.emit(ev)


# =========================================================================== static
def test_static_assets_offline_and_i18n_complete():
    html = read("overview.html")
    css = read("overview.css")
    js = read("overview.js")
    facade = read("overview_bridge.js")
    # Strict CSP meta; no inline code or style hooks.
    assert "default-src 'none'" in html and "script-src 'self'" in html and "style-src 'self'" in html
    assert "img-src 'self' data:" in html and "connect-src 'none'" in html
    assert "unsafe-inline" not in html and "unsafe-eval" not in html
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.I)
    assert not re.search(r"\sstyle\s*=", html, re.I)
    assert not re.search(r"\son[a-z]+\s*=", html, re.I)
    assert not re.search(r"https?://", html + css + js + facade, re.I)
    assert not re.search(r"@import\s", css) and "url(" not in css
    js_code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    js_code = re.sub(r"(?m)^\s*//.*$", "", js_code)
    assert "innerHTML" not in js_code and "eval(" not in js_code and "new Function" not in js_code
    assert "localStorage" not in js_code and "sessionStorage" not in js_code and "indexedDB" not in js_code
    assert "console." not in js_code
    # The page references only local same-directory assets.
    for ref in re.findall(r'(?:src|href)="([^"#][^"]*)"', html):
        assert "/" not in ref and ":" not in ref and ref in ("overview.css", "backdrop.css", "backdrop.js", "csp_theme.css", "csp_theme.js", "csp_theme_light_overview.css", "qwebchannel.js", "overview_bridge.js", "overview.js"), ref
    # Every declared localisation key exists in both dictionaries.
    keys = set(re.findall(r'data-i18n(?:-aria|-alt)?="([^"]+)"', html))
    assert len(keys) > 30
    # Round-2 copy reduction: decorative masthead/subtitles, duplicate card
    # subtitles, the preview privacy caption, quick footer and idle essays are gone.
    for gone in ("ov.subtitle", "preview.sub", "ledger.sub", "quick.sub", "quick.footer",
                 "preview.caption.privacy", "focus.step.idleDetail", "ledger.empty.detail"):
        assert gone not in keys, gone
    assert 'class="eyebrow"' not in html and 'class="quick-foot"' not in html and "viewer-privacy" not in html
    assert "月夜静候" not in html and "Convenient Silver Palace" not in html and "常用入口" not in html
    for key in keys:
        assert key in STRINGS and STRINGS[key][0] and STRINGS[key][1], key
    js_keys = set(re.findall(r"'((?:ov|rail|screen|preview|focus|phase|quick|ledger|status|step|task|toast|error)\.[A-Za-z0-9_.]+)'", js))
    missing = sorted(k for k in js_keys if not k.endswith('.') and k not in STRINGS)
    assert not missing, missing
    for key, pair in STRINGS.items():
        assert isinstance(pair, tuple) and len(pair) == 2 and pair[0].strip() and pair[1].strip(), key
        assert pair[0] != pair[1] or not re.search(r"[\u4e00-\u9fff]", pair[0]), key
    en = localized_strings("en")
    zh = localized_strings("zh")
    assert en["ov.title"] == "Overview" and zh["ov.title"] == "概览"
    # Connection status is reduced to short words in both languages.
    assert zh["ov.conn.connecting"] == "连接中…" and en["ov.conn.connecting"] == "Connecting…"
    assert zh["ov.conn.connected"] == "已连接" and en["ov.conn.connected"] == "Connected"
    assert zh["ov.conn.error"] == "连接失败" and en["ov.conn.error"] == "Connection failed"
    # No remote font/CSS or external images in the stylesheet.
    assert "@font-face" not in css and "http" not in css


def test_production_controller_surface_is_really_present():
    """The bridge must rely only on signals/methods that exist in qt_app.py."""
    with open(os.path.join(ROOT, "gui", "qt_app.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    bridge_cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Bridge")
    announced = set()
    for node in bridge_cls.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            if isinstance(func, ast.Name) and func.id == "Signal":
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        announced.add(t.id)
    assert {"log", "busy", "frame", "progress", "status", "stopped"} <= announced
    main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
    methods = {n.name for n in main.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert {"do_launch_game", "do_daily", "do_dry", "do_selftest", "request_stop", "on_busy",
            "on_progress", "on_status", "on_frame", "on_hotkey_stop"} <= methods


# =========================================================================== basics
def test_initial_snapshot_labels_and_surface():
    fake, b = new_bridge()
    i18n.set_language("zh")
    s = snap(b)
    assert s["version"] == "v0.2 Beta" and s["language"] == "zh"
    assert s["labels"]["ov.title"] == "概览" and s["labels"]["phase.running"] == "运行中"
    assert s["capabilities"] and "overview.preview" in s["capabilities"]
    assert s["status"] == {"attached": None, "window": None, "screen": None, "occluded": False,
                           "admin": None, "last_run": None, "updated_at": None}
    t = s["task"]
    assert t["busy"] is False and t["phase"] == "idle" and t["kind"] == "idle" and t["rows"] == []
    assert t["total"] == 0 and t["elapsed_ms"] == 0 and t["summary"] == "" and t["report_name"] == ""
    assert s["actions"] == {"launch": True, "selftest": True, "daily": True, "dry": True,
                            "stop": False, "preview": True}
    assert s["preview"]["active"] is False and s["preview"]["interval_ms"] == 1200
    assert s["preview"]["supported"] is True
    blob = json.dumps(s, ensure_ascii=False)
    assert "FakeController" not in blob and "controller" not in blob and "FakeSignals" not in blob

    i18n.set_language("en")
    en = snap(b)
    assert en["language"] == "en" and en["labels"]["ov.title"] == "Overview"
    assert en["labels"]["focus.stop"] == "Stop current task"
    assert en["labels"]["status.mismatch"] == "Mismatch"
    i18n.set_language("zh")

    # Whitelisted Qt meta-object surface: only our slots + two signals (+ inherited deleteLater).
    mo = b.metaObject()
    slots = set()
    signals = set()
    for i in range(mo.methodOffset(), mo.methodCount()):
        m = mo.method(i)
        name = bytes(m.methodSignature()).decode("ascii", "ignore").split("(")[0]
        if m.methodType() == m.MethodType.Slot:
            slots.add(name)
        elif m.methodType() == m.MethodType.Signal:
            signals.add(name)
    assert slots == {"get_snapshot", "launch_game", "run_self_check", "run_daily", "dry_run",
                     "stop_current", "set_preview_active"}, slots
    assert signals == {"state", "preview_frame"}, signals
    for name in ("evaluate_js", "run_shell", "exec", "get_config", "set_config", "read_file", "write_file",
                 "open_url", "launch_game_via_task", "do_daily", "do_launch_game"):
        assert not hasattr(b, name), name
    b.stop()


def test_validation_of_preview_argument_and_state_coalescing():
    fake, b = new_bridge()
    events = []
    b.state.connect(lambda dto: events.append(dto))
    for bad in (1, 0, "true", None, [], {}, 1.0):
        r = b.set_preview_active(bad)
        assert r["ok"] is False and r["error"]["code"] == "invalid_argument" and r["active"] is None, (bad, r)
    assert snap(b)["preview"]["active"] is False
    r = b.set_preview_active(True)
    assert r["ok"] is True and r["active"] is True and r["state"]["preview"]["active"] is True
    # Several rapid producer events collapse into one throttled state push.
    fake.bridge.log.emit("合成日志 1", "info")
    fake.bridge.log.emit("合成日志 2", "info")
    b._dirty = True
    b._flush_state()
    assert len(events) == 1 and events[0]["seq"] == r["state"]["seq"] + 1, events
    b._flush_state()
    assert len(events) == 1  # nothing dirty -> no duplicate push
    b.stop()


# =========================================================================== status
def test_status_normalisation_privacy_and_limits():
    fake, b = new_bridge()
    sentinel = object()
    fake.bridge.status.emit({"admin": True, "g": sentinel, "wh": (10, 20, 1920, 1080), "screen": "world", "occluded": False})
    s = snap(b)
    st = s["status"]
    assert st["attached"] is True and st["admin"] is True and st["occluded"] is False
    assert st["window"] == {"x": 10, "y": 20, "width": 1920, "height": 1080}
    assert st["screen"] == "world" and isinstance(st["updated_at"], (int, float))
    blob = json.dumps(s, ensure_ascii=False)
    assert "object at 0x" not in blob and "sentinel" not in blob
    # Unknown / hostile recognition codes collapse to "unknown"; zero geometry is dropped.
    fake.bridge.status.emit({"admin": False, "g": sentinel, "wh": (1, 2, 0, 0), "screen": "<img src=x onerror=1>", "occluded": False})
    st = snap(b)["status"]
    assert st["screen"] == "unknown" and st["window"] is None and st["admin"] is False
    # Occluded keeps a whitelisted screen code but is flagged.
    fake.bridge.status.emit({"admin": False, "g": sentinel, "wh": (0, 0, 1280, 720), "screen": "menu", "occluded": True})
    st = snap(b)["status"]
    assert st["occluded"] is True and st["screen"] == "menu" and st["window"]["width"] == 1280
    # Detached resets everything derived from the game window.
    fake.bridge.status.emit({"admin": True, "g": None, "wh": None, "screen": None, "occluded": True})
    st = snap(b)["status"]
    assert st["attached"] is False and st["screen"] is None and st["occluded"] is False and st["window"] is None
    before = snap(b)["status"]
    fake.bridge.status.emit("not-a-dict")
    assert snap(b)["status"] == before or snap(b)["status"]["updated_at"] == before["updated_at"]
    # Oversized geometry is rejected, absurd coordinates are bounded out.
    fake.bridge.status.emit({"admin": True, "g": sentinel, "wh": (10**9, 0, 500, 500), "screen": "map", "occluded": False})
    st = snap(b)["status"]
    assert st["window"] is None and st["screen"] == "map"
    b.stop()


# =========================================================================== actions
def test_launch_action_state_and_finish():
    fake, b = new_bridge()
    events = []
    b.state.connect(lambda dto: events.append(dto))
    r = b.launch_game()
    assert r["ok"] is True and r["accepted"] is True and r["action"] == "launch"
    assert fake.calls["launch"] == 1
    st = r["state"]
    assert st["task"]["busy"] is True and st["task"]["phase"] == "running" and st["task"]["kind"] == "launch"
    assert st["task"]["name"] == "启动游戏" and st["task"]["rows"] == []
    assert st["actions"] == {"launch": False, "selftest": False, "daily": False, "dry": False,
                             "stop": True, "preview": True}
    # Duplicate trigger while running is rejected by the bridge without calling MainWindow again.
    for call in (b.launch_game, b.run_daily, b.dry_run, b.run_self_check):
        again = call()
        assert again["ok"] is False and again["error"]["code"] == "busy", again
    assert fake.calls == {"launch": 1, "daily": 0, "dry": 0, "selftest": 0}
    # Generic (non-ledger) task completion.
    fake.finish_task(last_run="09:15:42")
    b._flush_state()
    s = snap(b)
    assert s["task"]["busy"] is False and s["task"]["phase"] == "done" and s["task"]["outcome"] == "ok"
    assert s["task"]["kind"] == "launch" and s["status"]["last_run"] == "09:15:42"
    assert s["task"]["elapsed_ms"] >= 0 and s["actions"]["stop"] is False and s["actions"]["daily"] is True
    assert events and events[-1]["task"]["phase"] == "done"
    b.stop()


def test_all_action_routes_and_rejections():
    # Each whitelisted slot routes to its own existing controller action.
    for slot_name, action, call_key, banner, kind in (
        ("launch_game", "launch", "launch", "启动游戏", "launch"),
        ("run_daily", "daily", "daily", "每日任务", "daily"),
        ("dry_run", "dry", "dry", "干跑分析", "dry"),
        ("run_self_check", "selftest", "selftest", "环境自检", "selftest"),
    ):
        fake, b = new_bridge()
        r = getattr(b, slot_name)()
        assert r["ok"] is True and r["action"] == action and fake.calls[call_key] == 1, (slot_name, r)
        t = r["state"]["task"]
        assert t["kind"] == kind and t["busy"] is True, (slot_name, t)
        expected_name = {"daily": "每日任务", "dry": "干跑分析", "launch": "启动游戏", "selftest": "环境自检"}[kind]
        assert t["name"] == expected_name, (slot_name, t["name"])
        b.stop()

    # Rejections are classified from the controller's own log lines and never fake success.
    fake, b = new_bridge()
    fake.reject_daily = "no_steps"
    r = b.run_daily()
    assert r["ok"] is False and r["accepted"] is False and r["error"]["code"] == "no_steps", r
    assert r["state"]["task"]["busy"] is False and r["state"]["task"]["phase"] == "idle"
    fake.reject_daily = "admin"
    assert b.run_daily()["error"]["code"] == "needs_admin"
    fake.reject_daily = "silent"
    assert b.run_daily()["error"]["code"] == "not_started"
    fake.reject_daily = "raise"
    r = b.run_daily()
    assert r["ok"] is False and r["error"]["code"] == "action_failed" and b._busy is False
    fake.reject_daily = "no_steps_dry"
    assert b.dry_run()["error"]["code"] == "no_steps"
    fake.reject_daily = ""
    fake.reject_selftest = "no_game"
    r = b.run_self_check()
    assert r["ok"] is False and r["error"]["code"] == "game_not_found", r
    fake.reject_selftest = "silent"
    assert b.run_self_check()["error"]["code"] == "not_started"
    fake.reject_selftest = ""
    fake.raise_launch = True
    r = b.launch_game()
    assert r["ok"] is False and r["error"]["code"] == "action_failed"
    assert snap(b)["task"]["busy"] is False
    # No raw exception text or stack leaks into error DTOs.
    assert "synthetic launch failure" not in json.dumps(r, ensure_ascii=False)
    b.stop()

    # The rejection classifier also understands the English controller messages.
    fake, b = new_bridge()
    assert b._classify_rejection([("warn", "No steps enabled. Please tick the items you want first.")]) == "no_steps"
    assert b._classify_rejection([("warn", "Administrator rights required (the game runs elevated); requesting elevation")]) == "needs_admin"
    b.stop()


# =========================================================================== progress
PLAN = [
    {"id": "launch", "title": "启动游戏", "group": "launch"},
    {"id": "auto.stamina", "title": "刷取体力", "group": "auto"},
    {"id": "auto.vine", "title": "红藤秘弈", "group": "auto"},
    {"id": "gift", "title": "送礼", "group": "gift"},
    {"id": "reward.estate", "title": "地产收益", "group": "reward"},
    {"id": "hotel", "title": "希尔伯特旅馆", "group": "hotel"},
]


def test_daily_progress_plan_update_result_done_and_privacy():
    fake, b = new_bridge()
    events = []
    b.state.connect(lambda dto: events.append(dto))
    r = b.run_daily()
    assert r["ok"] is True
    fake.bridge.progress.emit({"type": "plan", "items": PLAN})
    s = snap(b)
    t = s["task"]
    assert t["total"] == 6 and t["completed"] == 0 and len(t["rows"]) == 6
    assert [row["status"] for row in t["rows"]] == ["pending"] * 6
    assert t["counts"]["pending"] == 6 and t["counts"]["running"] == 0
    # Expected text is derived from the controller's real saved plan via tasks.runner.expected_text.
    expected_by_id = {row["id"]: row["expected"] for row in t["rows"]}
    assert expected_by_id["launch"] == "检测到游戏世界；未启动时启动并进入世界"
    assert expected_by_id["auto.stamina"] and "精力" in expected_by_id["auto.stamina"]
    assert expected_by_id["gift"] and "送出 1 份礼物" in expected_by_id["gift"]
    assert expected_by_id["auto.vine"]
    assert all(row["actual"] == "" for row in t["rows"])

    # start -> update -> result for step 1
    exp_launch = "检测到游戏世界；未启动时启动并进入世界"
    fake.bridge.progress.emit({"type": "start", "id": "launch", "title": "启动游戏", "expected": exp_launch})
    t = snap(b)["task"]
    assert t["current_id"] == "launch" and t["current_index"] == 1 and t["current_title"] == "启动游戏"
    assert t["rows"][0]["status"] == "running" and t["step_detail"] == exp_launch
    assert t["completed"] == 0 and t["counts"]["running"] == 1 and t["counts"]["pending"] == 5
    fake.bridge.progress.emit({"type": "update", "id": "launch", "detail": "正在检测游戏世界…"})
    t = snap(b)["task"]
    assert t["rows"][0]["detail"] == "正在检测游戏世界…" and t["step_detail"] == "正在检测游戏世界…"
    fake.bridge.progress.emit({"type": "result", "id": "launch", "status": "ok", "actual": "已在游戏世界，跳过启动", "detail": ""})
    t = snap(b)["task"]
    assert t["rows"][0]["status"] == "ok" and t["rows"][0]["actual"] == "已在游戏世界，跳过启动"
    assert t["completed"] == 1 and t["counts"]["ok"] == 1 and t["counts"]["pending"] == 5 and t["counts"]["running"] == 0

    # result with warning + detail; then a failure with both actual and detail
    fake.bridge.progress.emit({"type": "start", "id": "auto.stamina", "title": "刷取体力", "expected": expected_by_id["auto.stamina"]})
    fake.bridge.progress.emit({"type": "result", "id": "auto.stamina", "status": "warn", "actual": "只完成 0 轮", "detail": "当前精力不足"})
    t = snap(b)["task"]
    assert t["rows"][1]["status"] == "warn" and t["rows"][1]["actual"] == "只完成 0 轮" and t["rows"][1]["detail"] == "当前精力不足"
    assert t["counts"]["warn"] == 1 and t["completed"] == 2
    fake.bridge.progress.emit({"type": "start", "id": "auto.vine", "title": "红藤秘弈", "expected": "完成 1 局"})
    fake.bridge.progress.emit({"type": "result", "id": "auto.vine", "status": "skip", "actual": "今日已完成", "detail": ""})
    fake.bridge.progress.emit({"type": "start", "id": "gift", "title": "送礼", "expected": expected_by_id["gift"]})
    fake.bridge.progress.emit({"type": "update", "id": "gift", "detail": "正在查看同谋档案…"})
    t = snap(b)["task"]
    assert t["current_id"] == "gift" and t["current_index"] == 4 and t["current_title"] == "送礼"
    assert t["step_detail"] == "正在查看同谋档案…" and t["rows"][3]["status"] == "running"
    assert t["completed"] == 3 and t["counts"] == {"pending": 2, "running": 1, "ok": 1, "skip": 1, "warn": 1,
                                                     "mismatch": 0, "fail": 0, "planned": 0}
    # Invalid status becomes fail; unknown ids are ignored.
    fake.bridge.progress.emit({"type": "result", "id": "gift", "status": "exploded", "actual": "未找到同谋", "detail": "超时"})
    fake.bridge.progress.emit({"type": "start", "id": "", "title": "bad"})
    fake.bridge.progress.emit("not-a-dict")
    t = snap(b)["task"]
    assert t["rows"][3]["status"] == "fail" and t["rows"][3]["actual"] == "未找到同谋" and t["rows"][3]["detail"] == "超时"
    assert len(t["rows"]) == 6 and t["counts"]["fail"] == 1 and t["completed"] == 4
    assert t["counts"]["pending"] == 2

    # done arrives before busy(False); the report path must never leak to the page.
    private_path = r"C:\Users\secret-user\AppData\logs\report_20261226.json"
    b._mark_dirty()
    events.clear()
    b._flush_state()
    assert len(events) == 1
    fake.bridge.progress.emit({"type": "done", "ok": False, "summary": "完成 1 项，跳过 1 项，注意 1 项，失败 1 项",
                               "report_path": private_path, "elapsed": 42.1})
    mid = snap(b)
    assert mid["task"]["busy"] is True and mid["task"]["phase"] == "running"  # finalised only on busy(False)
    assert mid["task"]["summary"].startswith("完成 1 项") and mid["task"]["report_name"] == "report_20261226.json"
    assert "secret-user" not in json.dumps(mid, ensure_ascii=False) and "AppData" not in json.dumps(mid, ensure_ascii=False)
    fake.finish_task(last_run="09:31:07")
    s = snap(b)
    t = s["task"]
    assert t["phase"] == "done" and t["outcome"] == "issues" and t["busy"] is False
    assert t["summary"].startswith("完成 1 项") and t["report_name"] == "report_20261226.json"
    assert t["elapsed_ms"] >= 0 and t["counts"]["fail"] == 1 and len(t["rows"]) == 6
    assert s["status"]["last_run"] == "09:31:07" and s["actions"]["daily"] is True and s["actions"]["stop"] is False

    # Starting another run clears the previous ledger atomically.
    fake.raise_launch = False
    r2 = b.launch_game()
    assert r2["ok"] is True
    t2 = r2["state"]["task"]
    assert t2["rows"] == [] and t2["summary"] == "" and t2["report_name"] == "" and t2["completed"] == 0
    assert t2["kind"] == "launch" and t2["phase"] == "running" and t2["outcome"] is None
    b.stop()


def test_dry_run_planned_status_and_early_stop_keeps_rows():
    fake, b = new_bridge()
    assert b.dry_run()["ok"] is True
    fake.bridge.progress.emit({"type": "plan", "items": [{"id": "gift", "title": "送礼", "group": "gift"}]})
    fake.bridge.progress.emit({"type": "start", "id": "gift", "title": "送礼", "expected": "送出 1 份礼物"})
    fake.bridge.progress.emit({"type": "result", "id": "gift", "status": "planned", "actual": "计划：送出 1 份礼物", "detail": ""})
    t = snap(b)["task"]
    assert t["kind"] == "dry" and t["rows"][0]["status"] == "planned" and t["counts"]["planned"] == 1
    assert t["completed"] == 1
    fake.bridge.progress.emit({"type": "done", "ok": True, "summary": "干跑完成，未执行任何点击", "report_path": "", "elapsed": 1.2})
    fake.finish_task(last_run="09:40:00")
    s = snap(b)
    assert s["task"]["phase"] == "done" and s["task"]["outcome"] == "ok"
    assert s["task"]["rows"][0]["status"] == "planned" and s["task"]["report_name"] == ""
    b.stop()

    # Stop mid-run: rows stay, no done event needed.
    fake2, b2 = new_bridge()
    b2.run_daily()
    fake2.bridge.progress.emit({"type": "plan", "items": PLAN})
    fake2.bridge.progress.emit({"type": "start", "id": "launch", "title": "启动游戏", "expected": "e"})
    fake2.bridge.progress.emit({"type": "result", "id": "launch", "status": "ok", "actual": "已在世界", "detail": ""})
    fake2.bridge.progress.emit({"type": "start", "id": "auto.stamina", "title": "刷取体力", "expected": "e2"})
    r = b2.stop_current()
    assert r["ok"] is True and r["stopping"] is True and fake2.stop_calls == ["停止按钮"]
    assert r["state"]["task"]["phase"] == "stopping" and r["state"]["actions"]["stop"] is False
    fake2.bridge.progress.emit({"type": "result", "id": "auto.stamina", "status": "fail", "actual": "用户停止", "detail": ""})
    fake2.finish_stopped("每日任务")
    s2 = snap(b2)
    t2 = s2["task"]
    assert t2["phase"] == "stopped" and t2["outcome"] == "stopped" and t2["busy"] is False
    assert len(t2["rows"]) == 6 and t2["rows"][0]["status"] == "ok" and t2["rows"][1]["status"] == "fail"
    assert t2["counts"]["pending"] == 4 and t2["completed"] == 2
    assert s2["actions"]["stop"] is False and s2["actions"]["daily"] is True
    # Another stop after it ended is a harmless no-op and does not call the backend again.
    r2 = b2.stop_current()
    assert r2["ok"] is True and r2["noop"] is True and fake2.stop_calls == ["停止按钮"]
    b2.stop()


# =========================================================================== stop semantics
def test_stop_is_idempotent_and_recovers_from_failure():
    fake, b = new_bridge()
    r = b.stop_current()  # idle
    assert r["ok"] is True and r["noop"] is True and fake.stop_calls == []
    assert snap(b)["task"]["phase"] == "idle"
    b.stop()

    fake, b = new_bridge()
    b.run_daily()
    fake.raise_stop = True
    r = b.stop_current()
    assert r["ok"] is False and r["error"]["code"] == "stop_failed"
    assert len(fake.stop_calls) == 1 and r["state"]["task"]["phase"] == "running"
    assert r["state"]["actions"]["stop"] is True
    assert "synthetic stop failure" not in json.dumps(r, ensure_ascii=False)
    fake.raise_stop = False
    r = b.stop_current()
    assert r["ok"] is True and r["stopping"] is True and r["duplicate"] is False
    assert len(fake.stop_calls) == 2 and fake.stop_calls[-1] == "停止按钮"
    r2 = b.stop_current()
    assert r2["ok"] is True and r2["stopping"] is True and r2["duplicate"] is True
    assert len(fake.stop_calls) == 2  # no duplicate backend request / log spam
    assert snap(b)["task"]["phase"] == "stopping"
    fake.finish_stopped("每日任务")
    assert snap(b)["task"]["phase"] == "stopped"
    r3 = b.stop_current()
    assert r3["ok"] is True and r3["noop"] is True and len(fake.stop_calls) == 2
    b.stop()

    # Global F8 (Bridge.stopped) also flips the UI to stopping; a later button call is a no-op.
    fake, b = new_bridge()
    b.run_daily()
    fake.bridge.stopped.emit("F8")
    t = snap(b)
    assert t["task"]["phase"] == "stopping" and t["actions"]["stop"] is False
    r = b.stop_current()
    assert r["ok"] is True and r["duplicate"] is True and fake.stop_calls == []
    fake.finish_stopped("每日任务")
    assert snap(b)["task"]["phase"] == "stopped"
    b.stop()

    # If the controller reports that nothing is actually running, do not pretend we are stopping.
    fake, b = new_bridge()
    b.run_daily()
    fake.busy = False  # synthetic desync: request_stop logs "当前没有运行中的任务"
    r = b.stop_current()
    assert r["ok"] is True and r["noop"] is True and r["state"]["task"]["phase"] == "running"
    b.stop()


def test_generic_failure_and_english_banner():
    fake, b = new_bridge()
    i18n.set_language("en")
    b.launch_game()
    t = snap(b)["task"]
    assert t["kind"] == "launch" and t["name"] == "Launch game", (t["kind"], t["name"])
    fake.bridge.log.emit("Launch game failed: synthetic", "err")
    fake.finish_task(last_run="10:00:00")
    s = snap(b)
    assert s["task"]["phase"] == "failed" and s["task"]["outcome"] == "failed"
    assert s["task"]["name"] == "Launch game"
    b.stop()

    fake, b = new_bridge()
    b.run_daily()
    fake.finish_task(last_run="10:00:01", stopped_log="每日任务 已停止")
    assert snap(b)["task"]["phase"] == "stopped"
    b.stop()

    # Unknown background tasks keep their banner name but are clearly generic.
    fake, b = new_bridge()
    fake._start_task("回世界")
    t = snap(b)["task"]
    assert t["kind"] == "generic" and t["name"] == "回世界" and t["rows"] == []
    fake.bridge.log.emit("=== 清洗后的合成名称 ===", "ok")
    assert snap(b)["task"]["name"] == "清洗后的合成名称"
    b.stop()
    i18n.set_language("zh")


# =========================================================================== preview
def _fake_bgr(width=1280, height=720):
    import numpy as np
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    # BGR gradient: synthetic blue/teal field with a warm block; never a real frame.
    xs = np.linspace(20, 210, width, dtype=np.uint8)
    arr[:, :, 0] = xs[None, :]
    arr[:, :, 1] = np.linspace(30, 120, height, dtype=np.uint8)[:, None]
    arr[:, :, 2] = np.linspace(25, 70, height, dtype=np.uint8)[:, None]
    arr[height // 4: height // 2, width // 3: width // 2] = (80, 190, 225)
    return arr


def test_preview_frames_are_opt_in_throttled_in_memory_and_jpeg():
    try:
        import numpy as np  # noqa: F401
        from PySide6.QtGui import QImage
    except Exception as exc:  # pragma: no cover
        raise AssertionError("numpy + PySide6.QtGui are required for preview tests: %r" % (exc,))
    fake, b = new_bridge()
    frames = []
    b.preview_frame.connect(lambda dto: frames.append(dto))
    frame = _fake_bgr()

    # Default: the page has not subscribed, so frames are dropped.
    fake.bridge.frame.emit(frame)
    assert frames == []
    r = b.set_preview_active(True)
    assert r["ok"] is True and r["state"]["preview"]["active"] is True
    fake.bridge.frame.emit(frame)
    assert len(frames) == 1, "first frame after opt-in should be encoded"
    dto = frames[0]
    assert set(dto) == {"mime", "data_b64", "width", "height", "bytes", "ts"}, dto.keys()
    assert dto["mime"] == "image/jpeg" and dto["width"] == PREVIEW_MAX_WIDTH and dto["height"] == 540
    assert isinstance(dto["ts"], float) and dto["bytes"] == len(base64.b64decode(dto["data_b64"]))
    raw = base64.b64decode(dto["data_b64"])
    assert raw[:3] == b"\xff\xd8\xff" and raw[-2:] == b"\xff\xd9"
    img = QImage.fromData(raw, "JPEG")
    assert not img.isNull() and img.width() == 960 and img.height() == 540
    blob = json.dumps(dto)
    assert "data:image" not in blob and "file:" not in blob.lower() and "http" not in blob.lower()
    # No real frame object / numpy data leaks into the DTO.
    assert "array" not in blob and "FakeController" not in blob

    # Throttle: an immediate second frame is dropped, later frames pass again and stay capped at <= 960 px.
    fake.bridge.frame.emit(frame)
    assert len(frames) == 1
    b._last_frame_emit = time.monotonic() - 10
    fake.bridge.frame.emit(frame)
    assert len(frames) == 2
    b._last_frame_emit = time.monotonic() - 10
    fake.bridge.frame.emit(_fake_bgr(640, 360))
    assert len(frames) == 3 and frames[-1]["width"] == 640 and frames[-1]["height"] == 360

    # Malformed frames are ignored without raising or emitting.
    for bad in (None, "not-a-frame", np.zeros((2, 2, 3), dtype=np.uint8), np.zeros((100, 100), dtype=np.uint8),
                np.zeros((100, 100, 4), dtype=np.uint8)):
        b._last_frame_emit = 0.0
        fake.bridge.frame.emit(bad)
    assert len(frames) == 3

    # While a task is busy the controller stops grabbing; the bridge likewise ignores late frames.
    b.launch_game()
    b._last_frame_emit = time.monotonic() - 10
    fake.bridge.frame.emit(frame)
    assert len(frames) == 3
    fake.finish_task()

    # Paused subscription drops frames and resets the throttle; resumed works again.
    r = b.set_preview_active(False)
    assert r["ok"] is True and r["state"]["preview"]["active"] is False
    b._last_frame_emit = 0.0
    fake.bridge.frame.emit(frame)
    assert len(frames) == 3
    b.set_preview_active(True)
    fake.bridge.frame.emit(frame)
    assert len(frames) == 4

    # The configured interval influences the throttle gap: preview_ms=300 is clamped to the hard minimum.
    fake.cfg["ui"]["preview_ms"] = 300
    s = snap(b)
    assert s["preview"]["interval_ms"] == 300
    b._last_frame_emit = time.monotonic() - 0.65  # < 600 ms hard floor would have dropped? 0.65 > 0.6, so passes
    fake.bridge.frame.emit(frame)
    assert len(frames) == 5
    b._last_frame_emit = time.monotonic() - 0.2
    fake.bridge.frame.emit(frame)
    assert len(frames) == 5
    b.stop()


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            import traceback
            print("FAIL", name)
            traceback.print_exc()
    print("\n%d passed, %d failed" % (len(tests) - failed, failed))
    sys.exit(1 if failed else 0)
