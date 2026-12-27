"""Offline unit tests for the Independent Tasks bridge and adapter.

No WebEngine, no game, no real config, no real recordings and no automation
service is started.  Everything is synthetic: a FakeController drives the
bridge contract; a FakeWindow + injected services drive the adapter.

Run:
    <python with PySide6> tools/test_web_independent_offline.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402

from gui.web_independent_bridge import (  # noqa: E402
    ACTIONS, SINGLE_IDS, TOOL_IDS, UI_LABELS, EN_EXTRA, IndependentWebBridge, tr,
)
from gui.web_independent_adapter import (  # noqa: E402
    IndependentControllerAdapter, normalize_gather_result, normalize_single_report,
)
from sc import i18n  # noqa: E402


def wait_until(pred, timeout=1.5):
    end = time.time() + timeout
    while time.time() < end:
        QCoreApplication.processEvents()
        if pred():
            return True
        time.sleep(0.004)
    QCoreApplication.processEvents()
    return bool(pred())


class FakeClock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeController:
    """Pure in-memory controller; it never starts a task or touches the disk."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.busy = False
        self.admin = True
        self.game = True
        self.recording = {"available": True, "name": "route_demo.json", "events": 42}
        self.routes = [
            {"id": "mistletoe_bridgehead",
             "name": {"zh": "金枝槲寄生 · 桥前区", "en": "Golden Mistletoe · Bridgehead"},
             "material": {"zh": "金枝槲寄生", "en": "Golden Mistletoe"},
             "region": {"zh": "桥前区", "en": "Bridgehead"},
             "summary": "3 次拾取 · 9 个路径点 · 传送 TP0202", "recorded": True, "selected": False},
            {"id": "draft_roof",
             "name": {"zh": "屋顶白砂草稿", "en": "Rooftop draft"},
             "material": {"zh": "可回收白砂", "en": "Recyclable White Sand"},
             "region": {"zh": "教堂南区", "en": "South Church Quarter"},
             "summary": "草稿", "recorded": False, "selected": True},
        ]
        self.captions = {"auto.vine": "红蔷薇 · 领奖 1 次", "auto.stamina": "日常筹备·实战锻炼·一阶 ×1"}
        self.calls = []
        self.set_route_result = None
        self.execute_result = {"ok": True}
        self.stop_result = {"ok": True}
        self.describe_error = None
        self.stop_error = False
        self.stop_calls = 0
        self.emit = None
        self.sync_finish = None
        self.current_job = None

    def describe(self):
        if self.describe_error:
            raise RuntimeError("synthetic describe failure")
        return {
            "busy": self.busy, "admin": self.admin, "game": self.game,
            "recording": dict(self.recording), "captions": dict(self.captions),
            "routes": copy.deepcopy(self.routes),
        }

    def set_route(self, route_id, selected):
        self.calls.append(("set_route", route_id, selected))
        if self.set_route_result is not None:
            return self.set_route_result
        for r in self.routes:
            if r["id"] == route_id:
                r["selected"] = bool(selected)
        return None

    def execute(self, job_id, action_id, args):
        self.calls.append(("execute", job_id, action_id, copy.deepcopy(args)))
        self.current_job = job_id
        if self.execute_result.get("ok") is True:
            self.busy = True
        if self.sync_finish is not None and callable(self.emit):
            spec = self.sync_finish
            if spec.get("started", True):
                self.emit({"type": "started", "job_id": job_id, "detail": spec.get("detail", "已开始")})
            self.busy = False
            ev = {"type": "finished", "job_id": job_id}
            ev.update(spec.get("finished", {"status": "ok", "summary": "合成任务完成"}))
            self.emit(ev)
        return copy.deepcopy(self.execute_result)

    def stop(self):
        self.stop_calls += 1
        if self.stop_error:
            raise RuntimeError("synthetic stop failure")
        return copy.deepcopy(self.stop_result)


def make_bridge(controller=None, **kw):
    c = controller or FakeController()
    b = IndependentWebBridge(c, **kw)
    c.emit = b.handle_event
    return c, b


def assert_error(resp, code):
    assert isinstance(resp, dict) and resp.get("ok") is False, resp
    assert resp["error"]["code"] == code, (code, resp.get("error"))
    assert isinstance(resp["error"].get("message"), str) and resp["error"]["message"], resp


# --------------------------------------------------------------------------- snapshot / whitelist
def test_snapshot_surface_and_defaults():
    i18n.set_language("zh")
    c, b = make_bridge()
    snap = b.get_snapshot()
    assert snap["ok"] is True and snap["phase"] == "idle" and snap["job"] is None
    assert set(snap["actions"]) == set(ACTIONS), snap["actions"].keys()
    assert len(ACTIONS) == 14
    assert set(SINGLE_IDS) == {"auto.stamina", "auto.vine", "auto.coffee", "gift",
                               "reward.estate", "hotel"}
    assert "reward.roaming" not in ACTIONS
    assert set(TOOL_IDS) == {"back_world", "menu", "shot", "ocr", "record", "play"}
    # 1 recorded route (unselected) + 1 draft; the draft's stale selected flag is neutralised.
    assert [r["id"] for r in snap["routes"]] == ["mistletoe_bridgehead", "draft_roof"]
    assert snap["routes"][0]["selected"] is False and snap["routes"][0]["enabled"] is True
    assert snap["routes"][1]["selected"] is False and snap["routes"][1]["enabled"] is False
    assert snap["routes"][1]["reason"] == "draft" and snap["routes"][1]["reason_text"]
    assert snap["actions"]["gather"]["enabled"] is False and snap["actions"]["gather"]["reason"] == "no_routes"
    for k in SINGLE_IDS:
        assert snap["actions"][k]["enabled"] is True and snap["actions"][k]["group"] == "single", k
    assert snap["actions"]["play"]["enabled"] is True and snap["actions"]["play"]["confirm"] is True
    assert snap["actions"]["teleport"]["enabled"] is True and snap["actions"]["teleport"]["confirm"] is True
    assert snap["actions"]["play"]["caption"].endswith("需确认")
    assert snap["actions"]["auto.vine"]["caption"] == "红蔷薇 · 领奖 1 次"  # live preview caption
    assert snap["actions"]["auto.coffee"]["caption"] == "按独立任务页保存的营业次数与领奖预算执行"  # fallback caption
    assert snap["context"]["recording"] == {"available": True, "name": "route_demo.json", "events": 42}
    assert snap["context"]["admin"] is True and snap["context"]["busy_other"] is False
    assert snap["gate_notice"] == ""
    assert snap["language"] == "zh" and isinstance(snap["labels"], dict)
    assert snap["labels"]["独立任务"] == "独立任务"
    json.dumps(snap, ensure_ascii=False)  # must be pure JSON data
    # Only whitelisted slots are public.  No dynamic dispatch / config / shell helpers.
    for name in ("evaluate_js", "run_shell", "exec", "get_config", "set_config", "read_file",
                 "write_file", "open_url", "delete_all", "start_any", "run_command"):
        assert not hasattr(b, name), name
    from PySide6.QtCore import QMetaMethod
    meta = b.metaObject()
    exposed = set()
    for i in range(meta.methodOffset(), meta.methodCount()):
        m = meta.method(i)
        if m.methodType() in (QMetaMethod.MethodType.Slot, QMetaMethod.MethodType.Signal):
            exposed.add(bytes(m.methodSignature()).decode("ascii"))
    assert exposed == {
        "get_snapshot()", "set_route(QVariant,QVariant)", "request_action(QVariant,QVariant,QVariant)",
        "stop_action()", "cancel_confirm(QVariant)", "state_changed(QVariant)",
    }, exposed
    b._timer.stop()


def test_i18n_labels_and_english_snapshot():
    i18n.set_language("en")
    try:
        c, b = make_bridge()
        snap = b.get_snapshot()
        assert snap["language"] == "en"
        for key in UI_LABELS:
            val = snap["labels"][key]
            assert isinstance(val, str) and val, key
            if any(0x4E00 <= ord(ch) <= 0x9FFF for ch in key):
                # No untranslated Chinese-only label should leak into English mode.
                assert val != key, (key, val)
        assert snap["routes"][0]["name"] == "Golden Mistletoe · Bridgehead"
        assert snap["routes"][0]["material"] == "Golden Mistletoe"
        assert "路径点" in snap["routes"][0]["summary"]
        assert snap["actions"]["gather"]["label"] == "Run selected routes"
        assert snap["actions"]["auto.vine"]["caption"] == "红蔷薇 · 领奖 1 次"  # comes from Daily plan, backend-owned
        assert snap["actions"]["auto.coffee"]["caption"] == "Uses the business-session count and claim budget saved on the Independent Tasks page"
        assert snap["labels"]["已取消"] == "Cancelled"
        assert "Daily Tasks" in snap["labels"]["「每日任务」或其他任务正在运行，独立任务已暂时锁定；请等待其完成或按 F8 停止。"]
        # Errors / confirmations are localised too.
        c.routes[0]["recorded"] = True
        c.set_route("mistletoe_bridgehead", True)
        b.set_route("mistletoe_bridgehead", True)
        r = b.request_action("teleport", {"pin": "及时报亭"}, "")
        assert r["error"]["code"] == "confirm_required"
        assert r["confirm"]["title"] == "Teleport to a thought pin?"
        assert "及时报亭" in r["confirm"]["body"] and r["confirm"]["confirm_label"] == "Teleport"
        r2 = b.request_action("nope", {}, "")
        assert r2["error"]["code"] == "invalid_action" and r2["error"]["message"] == "Unknown action."
        b._timer.stop()
    finally:
        i18n.set_language("zh")


# --------------------------------------------------------------------------- route selection
def test_route_selection_validation_and_persistence():
    c, b = make_bridge()
    for bad in [(1, True), ("mistletoe_bridgehead", 1), ("mistletoe_bridgehead", "yes"),
                ("", True), (None, False), ("mistletoe_bridgehead", None)]:
        assert_error(b.set_route(*bad), "invalid_argument")
    assert_error(b.set_route("ghost_route", True), "unknown_route")
    assert_error(b.set_route("draft_roof", True), "route_not_recorded")
    assert c.calls == []
    r = b.set_route("mistletoe_bridgehead", True)
    assert r["ok"] is True and r["state"]["routes"][0]["selected"] is True
    assert c.calls == [("set_route", "mistletoe_bridgehead", True)]
    snap = b.get_snapshot()
    assert snap["actions"]["gather"]["enabled"] is True and snap["context"]["routes_selected"] == 1
    # unselect works and returns to no_routes
    r = b.set_route("mistletoe_bridgehead", False)
    assert r["ok"] is True and r["state"]["actions"]["gather"]["reason"] == "no_routes"
    # controller failure is surfaced and state stays truthful
    c.set_route_result = {"ok": False, "code": "save_failed"}
    r = b.set_route("mistletoe_bridgehead", True)
    assert_error(r, "save_failed")
    assert r["state"]["routes"][0]["selected"] is False
    c.set_route_result = None
    # exceptions become save_failed, not leaked tracebacks
    orig = c.set_route
    c.set_route = lambda *_a: (_ for _ in ()).throw(RuntimeError("disk full at C:/secret/path"))
    r = b.set_route("mistletoe_bridgehead", True)
    assert_error(r, "save_failed")
    assert "secret" not in json.dumps(r, ensure_ascii=False)
    c.set_route = orig
    # route changes are refused while another task or our own job is busy
    c.busy = True
    r = b.set_route("mistletoe_bridgehead", True)
    assert_error(r, "busy_other")
    assert r["state"]["routes"][0]["enabled"] is False
    c.busy = False
    b._timer.stop()


# --------------------------------------------------------------------------- argument whitelist
def test_action_and_payload_whitelist():
    c, b = make_bridge()
    for bad in ["", "launch", "end.close_script", "auto", "AUTO.VINE", "__class__", "gather ", 7, None]:
        assert_error(b.request_action(bad, {}, ""), "invalid_action")
    bad_payloads = [
        ("gather", []), ("gather", "x"), ("gather", {"route_ids": ["mistletoe_bridgehead"]}),
        ("gather", {"pin": "x"}), ("auto.vine", {"role": "x"}),
        ("teleport", []), ("teleport", {"pin": 123}), ("teleport", {"pin": "a\x00b"}),
        ("teleport", {"pin": "x" * 41}), ("teleport", {"pin": "a\nb"}),
        ("teleport", {"pin": "a", "index": 1}), ("teleport", {"pin": ["x"]}),
    ]
    for aid, payload in bad_payloads:
        assert_error(b.request_action(aid, payload, ""), "invalid_payload")
    assert [x for x in c.calls if x[0] == "execute"] == []
    # token must be a bounded string
    assert_error(b.request_action("shot", {}, 123), "invalid_argument")
    r = b.request_action("shot", {}, "x" * 200)
    assert_error(r, "invalid_argument")
    # A stray token on a non-destructive action is refused.
    c.busy = False
    r = b.request_action("shot", {}, "not-issued")
    assert_error(r, "invalid_token")
    assert [x for x in c.calls if x[0] == "execute"] == []
    b._timer.stop()


def test_teleport_pin_is_trimmed_and_validated_only_for_teleport():
    c, b = make_bridge()
    r = b.request_action("teleport", {"pin": "  及时报亭  "}, "")
    assert r["error"]["code"] == "confirm_required"
    assert "及时报亭" in r["confirm"]["body"] and "  " not in r["confirm"]["body"]
    tok = r["confirm"]["token"]
    # Different pin (or padded to a different digest) cannot reuse the token.
    assert_error(b.request_action("teleport", {"pin": "桥前区"}, tok), "invalid_token")
    r2 = b.request_action("teleport", {"pin": "及时报亭"}, "")
    tok2 = r2["confirm"]["token"]
    assert tok2 != tok
    # New request replaced the old pending token.
    assert_error(b.request_action("teleport", {"pin": "及时报亭"}, tok), "invalid_token")
    ok = b.request_action("teleport", {"pin": "  及时报亭 "}, tok2)
    assert ok["ok"] is True, ok
    execs = [x for x in c.calls if x[0] == "execute"]
    assert execs == [("execute", 1, "teleport", {"pin": "及时报亭"})], execs
    # empty pin is valid = largest anchor in the current view
    c.busy = False
    c.emit({"type": "finished", "job_id": 1, "status": "ok", "summary": "done"})
    r3 = b.request_action("teleport", {}, "")
    assert r3["error"]["code"] == "confirm_required"
    assert "当前视野中面积最大的思维图钉" in r3["confirm"]["body"]
    b._timer.stop()


# --------------------------------------------------------------------------- gating
def test_availability_admin_busy_and_recording():
    c, b = make_bridge()
    c.admin = False
    c.recording = {"available": False, "name": "", "events": 0}
    snap = b.get_snapshot()
    admin_required = {"gather", "play", "teleport", "menu", *SINGLE_IDS}
    for aid in ACTIONS:
        if aid in admin_required:
            assert snap["actions"][aid]["enabled"] is False and snap["actions"][aid]["reason"] == "admin_required", aid
        else:
            # back_world / shot / ocr / record stay usable without elevation
            assert snap["actions"][aid]["enabled"] is True, aid
    assert "管理员" in snap["gate_notice"]
    r = b.request_action("auto.vine", {}, "")
    assert_error(r, "admin_required")
    c.admin = True
    snap = b.get_snapshot()
    assert snap["actions"]["play"]["enabled"] is False and snap["actions"]["play"]["reason"] == "no_recording"
    assert snap["gate_notice"] == ""
    r = b.request_action("play", {}, "")
    assert_error(r, "no_recording")
    # Another task (e.g. Daily Tasks / launch game) owns the pipeline.
    c.busy = True
    snap = b.get_snapshot()
    assert snap["context"]["busy_other"] is True
    assert "正在运行" in snap["gate_notice"]
    for aid in ACTIONS:
        assert snap["actions"][aid]["enabled"] is False and snap["actions"][aid]["reason"] == "busy_other", aid
    assert_error(b.request_action("shot", {}, ""), "busy_other")
    assert [x for x in c.calls if x[0] == "execute"] == []
    # Context push refreshes state when the controller's busy flag changes.
    seen = []
    b.state_changed.connect(lambda dto: seen.append(dto))
    c.busy = False
    b.handle_event({"type": "context"})
    assert seen and seen[-1]["context"]["busy_other"] is False and seen[-1]["actions"]["shot"]["enabled"] is True
    b._timer.stop()


# --------------------------------------------------------------------------- running lifecycle
def test_success_lifecycle_progress_stop_and_idempotence():
    c, b = make_bridge()
    seen = []
    b.state_changed.connect(lambda dto: seen.append(dto))
    b.set_route("mistletoe_bridgehead", True)
    r = b.request_action("gather", {}, "")
    assert r["ok"] is True and r["job_id"] == 1
    job = r["state"]["job"]
    assert job["phase"] == "running" and job["action_id"] == "gather" and job["title"] == "采集路线"
    assert job["progress"]["mode"] == "indeterminate"
    assert [x for x in c.calls if x[0] == "execute"] == [("execute", 1, "gather", {})]
    # Everything else is locked against double execution while this job is active.
    snap = b.get_snapshot()
    for aid in ACTIONS:
        assert snap["actions"][aid]["enabled"] is False and snap["actions"][aid]["reason"] == "busy_self", aid
    assert snap["actions"]["gather"]["running"] is True
    assert_error(b.request_action("gather", {}, ""), "busy_self")
    assert_error(b.request_action("auto.vine", {}, ""), "busy_self")
    assert c.busy is True
    c.emit({"type": "started", "job_id": 1, "detail": "正在运行采集路线…"})
    c.emit({"type": "progress", "job_id": 1, "detail": "路线：到达路径点 1", "progress": {"mode": "determinate", "done": 1, "total": 3}})
    c.emit({"type": "progress", "job_id": 1, "detail": "路线：到达路径点 2", "progress": {"done": 2, "total": 3}})
    job = b.get_snapshot()["job"]
    assert job["progress"] == {"mode": "determinate", "done": 2, "total": 3, "percent": 67}, job["progress"]
    assert job["detail"] == "路线：到达路径点 2"
    assert "路线：到达路径点 1" in job["trail"] and len(job["trail"]) <= 4
    # Stop is immediate, idempotent, and does not ask for confirmation.
    s1 = b.stop_action()
    assert s1["ok"] is True and s1["stopping"] is True and s1["state"]["job"]["phase"] == "stopping"
    assert c.stop_calls == 1
    s2 = b.stop_action()
    assert s2["ok"] is True and s2.get("already") is True and c.stop_calls == 1
    assert "等待当前步骤" in s2["state"]["job"]["detail"]
    # Late progress after the stop request is ignored; terminal event still lands.
    c.emit({"type": "progress", "job_id": 1, "detail": "stale progress", "progress": {"done": 3, "total": 3}})
    assert b.get_snapshot()["job"]["detail"] != "stale progress"
    c.busy = False
    c.emit({"type": "finished", "job_id": 1, "status": "cancelled", "summary": "已停止", "elapsed_s": 3.2,
            "result": {"kind": "notice", "text": "已取消"}})
    done = b.get_snapshot()
    assert done["phase"] == "finished" and done["job"]["status"] == "cancelled"
    assert done["job"]["elapsed_ms"] == 3200 and done["job"]["finished_at"]
    assert done["job"]["result"] == {"kind": "notice", "text": "已取消"}
    # Stale terminal events for the finished job cannot overwrite the result.
    c.emit({"type": "finished", "job_id": 1, "status": "ok", "summary": "wrong"})
    assert b.get_snapshot()["job"]["status"] == "cancelled"
    # A second action is accepted after the job ends and gets a fresh id.
    r2 = b.request_action("shot", {}, "")
    assert r2["ok"] is True and r2["job_id"] == 2 and r2["state"]["job"]["action_id"] == "shot"
    # Events for the old job id are ignored for the new job.
    c.emit({"type": "finished", "job_id": 1, "status": "ok", "summary": "old id"})
    assert b.get_snapshot()["job"]["phase"] == "running"
    c.busy = False
    c.emit({"type": "finished", "job_id": 2, "status": "ok", "summary": "截图已保存",
            "elapsed_s": 0.4, "result": {"kind": "file", "label": "截图已保存", "file": "shots\\shot_120000.png"}})
    fin = b.get_snapshot()
    assert fin["job"]["status"] == "ok" and fin["job"]["result"]["kind"] == "file"
    # Sequence numbers never go backwards on pushes.
    seqs = [s["seq"] for s in seen]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    json.dumps(fin, ensure_ascii=False)
    b._timer.stop()


def test_stop_failure_is_reported_and_job_keeps_running():
    c, b = make_bridge()
    r = b.request_action("auto.vine", {}, "")
    c.emit({"type": "started", "job_id": r["job_id"], "detail": "红藤秘弈开始"})
    c.stop_error = True
    r = b.stop_action()
    assert_error(r, "stop_failed")
    assert r["state"]["job"]["phase"] == "running"
    c.stop_error = False
    c.stop_result = {"ok": False, "code": "stop_failed"}
    r = b.stop_action()
    assert_error(r, "stop_failed")
    assert b.get_snapshot()["job"]["phase"] == "running"
    c.stop_result = {"ok": True}
    r = b.stop_action()
    assert r["ok"] is True and r["state"]["job"]["phase"] == "stopping"
    # stop when idle is a harmless no-op
    c.emit({"type": "finished", "job_id": 1, "status": "cancelled", "summary": ""})
    c.stop_calls = 0
    r = b.stop_action()
    assert r["ok"] is True and r["already"] is True and c.stop_calls == 0
    b._timer.stop()


# --------------------------------------------------------------------------- receipts / timeouts
def test_start_ack_timeout_releases_and_stops_best_effort():
    c, b = make_bridge(ack_timeout_ms=40, stop_timeout_ms=500)
    r = b.request_action("shot", {}, "")
    assert r["ok"] is True and r["state"]["job"]["phase"] == "running"
    assert wait_until(lambda: b.get_snapshot()["phase"] == "finished", 1.5)
    snap = b.get_snapshot()
    job = snap["job"]
    assert job["status"] == "failed" and job["error"]["code"] == "start_timeout", job
    assert "timed out" in job["error"]["message"] or "超时" in job["error"]["message"]
    assert c.stop_calls == 1
    # Even if the controller still claims busy, the bridge publishes external busy.
    snap = b.get_snapshot()
    assert snap["actions"]["shot"]["reason"] == "busy_other"
    c.busy = False
    assert b.request_action("shot", {}, "")["ok"] is True
    b._timer.stop()


def test_stop_timeout_is_reported_and_late_terminal_is_ignored():
    c, b = make_bridge(ack_timeout_ms=500, stop_timeout_ms=35)
    r = b.request_action("record", {}, "")
    job_id = r["job_id"]
    c.emit({"type": "started", "job_id": job_id, "detail": "录制中：按 F9 结束"})
    s = b.stop_action()
    assert s["ok"] is True and s["state"]["job"]["phase"] == "stopping"
    assert wait_until(lambda: b.get_snapshot()["phase"] == "finished", 1.5)
    job = b.get_snapshot()["job"]
    assert job["status"] == "failed" and job["error"]["code"] == "stop_timeout"
    # The worker is still marked busy by the controller -> actions stay locked.
    assert b.get_snapshot()["actions"]["auto.vine"]["reason"] == "busy_other"
    c.busy = False
    c.emit({"type": "finished", "job_id": job_id, "status": "ok", "summary": "late"})
    assert b.get_snapshot()["job"]["status"] == "failed"
    c.emit({"type": "context"})
    assert b.get_snapshot()["actions"]["auto.vine"]["enabled"] is True
    b._timer.stop()


def test_ack_arriving_after_start_cancels_timeout():
    c, b = make_bridge(ack_timeout_ms=60)
    r = b.request_action("ocr", {}, "")
    c.emit({"type": "started", "job_id": r["job_id"], "detail": "正在识别画面文字…"})
    time.sleep(0.12)
    QCoreApplication.processEvents()
    assert b.get_snapshot()["phase"] == "running"
    c.busy = False
    c.emit({"type": "finished", "job_id": r["job_id"], "status": "ok", "summary": "OCR 识别完成：未识别到文字",
            "elapsed_s": 0.9, "result": {"kind": "ocr", "lines": [], "count": 0}})
    assert b.get_snapshot()["job"]["status"] == "ok"
    b._timer.stop()


# --------------------------------------------------------------------------- confirmation
def test_confirm_cancel_reuse_expiry_and_payload_binding():
    clock = FakeClock()
    c, b = make_bridge(clock=clock, confirm_ttl_s=30)
    r = b.request_action("play", {}, "")
    assert_error(r, "confirm_required")
    dto = r["confirm"]
    assert dto["action_id"] == "play" and dto["tone"] == "caution" and len(dto["token"]) >= 16
    assert "route_demo.json" in dto["body"] and "42" in dto["body"]
    assert dto["confirm_label"] == "确认回放" and dto["cancel_label"] == "取消"
    assert any("42" in line for line in dto["detail"])
    assert [x for x in c.calls if x[0] == "execute"] == []
    assert b.get_snapshot()["phase"] == "idle"
    # wrong token / wrong action / cancel
    assert_error(b.request_action("play", {}, "bogus"), "invalid_token")
    assert_error(b.request_action("teleport", {}, dto["token"]), "invalid_token")
    assert b.cancel_confirm("bogus")["error"]["code"] == "invalid_token"
    assert b.cancel_confirm(dto["token"])["ok"] is True
    assert_error(b.request_action("play", {}, dto["token"]), "invalid_token")
    # fresh token, wrong payload for teleport etc.
    r2 = b.request_action("play", {}, "")
    tok = r2["confirm"]["token"]
    ok = b.request_action("play", {}, tok)
    assert ok["ok"] is True and ok["state"]["job"]["action_id"] == "play"
    assert [x for x in c.calls if x[0] == "execute"] == [("execute", 1, "play", {})]
    # tokens are single-use: after finishing, the same token is dead
    c.busy = False
    c.emit({"type": "finished", "job_id": 1, "status": "ok", "summary": "回放结束"})
    assert_error(b.request_action("play", {}, tok), "invalid_token")
    # expiry
    r3 = b.request_action("play", {}, "")
    tok3 = r3["confirm"]["token"]
    clock.t += 31
    r4 = b.request_action("play", {}, tok3)
    assert_error(r4, "confirm_expired")
    assert len([x for x in c.calls if x[0] == "execute"]) == 1
    # new request after expiry issues a fresh token
    r5 = b.request_action("play", {}, "")
    tok5 = r5["confirm"]["token"]
    r6 = b.request_action("play", {}, tok5)
    assert r6["ok"] is True
    b._timer.stop()


def test_confirm_is_blocked_by_gates_before_issuing_token():
    c, b = make_bridge()
    c.busy = True
    assert_error(b.request_action("teleport", {"pin": "x"}, ""), "busy_other")
    c.busy = False
    c.admin = False
    assert_error(b.request_action("teleport", {"pin": "x"}, ""), "admin_required")
    c.admin = True
    r = b.request_action("teleport", {"pin": "x"}, "")
    assert r["error"]["code"] == "confirm_required"
    tok = r["confirm"]["token"]
    c.busy = True
    assert_error(b.request_action("teleport", {"pin": "x"}, tok), "busy_other")
    # token was not consumed by the refused attempt; it still works when free.
    c.busy = False
    assert b.request_action("teleport", {"pin": "x"}, tok)["ok"] is True
    b._timer.stop()


# --------------------------------------------------------------------------- controller failures / sanitising
def test_execute_refusal_restores_previous_job_and_hides_tracebacks():
    c, b = make_bridge()
    c.execute_result = {"ok": True}
    r = b.request_action("shot", {}, "")
    c.emit({"type": "finished", "job_id": r["job_id"], "status": "ok", "summary": "截图已保存", "elapsed_s": 1})
    c.busy = False
    first = b.get_snapshot()["job"]
    c.execute_result = {"ok": False, "code": "game_missing"}
    r = b.request_action("ocr", {}, "")
    assert_error(r, "game_missing")
    assert r["state"]["phase"] == "finished" and r["state"]["job"]["id"] == first["id"]
    c.execute_result = {"ok": False, "code": "weird_internal_code"}
    r = b.request_action("ocr", {}, "")
    assert_error(r, "controller_error")
    assert "weird_internal_code" not in json.dumps(r)
    # exceptions become controller_error, never a stack trace or path
    c.execute_result = None
    orig = c.execute
    def boom(*_a):
        raise RuntimeError("C:/users/real/secret.txt exploded")
    c.execute = boom
    r = b.request_action("ocr", {}, "")
    assert_error(r, "controller_error")
    assert "secret" not in json.dumps(r) and "Traceback" not in json.dumps(r)
    c.execute = orig
    # describe failure at snapshot time is a soft error, not an exception
    c.describe_error = True
    r = b.get_snapshot()
    assert r["ok"] is False and r["error"]["code"] == "context_unavailable"
    assert_error(b.request_action("shot", {}, ""), "context_unavailable")
    c.describe_error = False
    b._timer.stop()


def test_synchronous_finish_and_event_sanitising_and_terminals():
    c, b = make_bridge()
    c.sync_finish = {"started": True, "finished": {"status": "ok", "summary": "同步完成", "elapsed_s": 0.2,
                                                    "result": {"kind": "text", "detail": "ok"}}}
    r = b.request_action("back_world", {}, "")
    assert r["ok"] is True and r["state"]["phase"] == "finished" and r["state"]["job"]["status"] == "ok"
    json.dumps(r, ensure_ascii=False)
    c.sync_finish = None
    c.busy = False
    # huge/unsupported payloads are bounded into JSON primitives
    huge = {"kind": "ocr", "lines": ["<script>alert(1)</script> " + "x" * 5000] * 300, "count": 300,
            "nested": {"a": [1, 2.5, float("nan"), float("inf"), object()]}}
    r = b.request_action("ocr", {}, "")
    c.busy = False
    c.emit({"type": "finished", "job_id": r["job_id"], "status": "weird", "summary": "X" * 2000,
            "elapsed_s": "bad", "result": huge, "error": {"code": "task_error", "message": "secret stack"}})
    job = b.get_snapshot()["job"]
    assert job["status"] == "failed"  # unknown status normalised
    assert len(job["summary"]) <= 600
    assert job["error"] == {"code": "task_error", "message": tr("任务执行失败，详情见日志页。")}
    assert "secret stack" not in json.dumps(job["error"])
    lines = job["result"]["lines"]
    assert len(lines) <= 160 and len(lines[0]) <= 1200
    assert lines[0].startswith("<script>")  # preserved as plain text; page renders with textContent
    json.dumps(job, ensure_ascii=False, allow_nan=False)
    # default summaries per status
    for st in ("ok", "warn", "mismatch", "failed", "cancelled"):
        b2c, b2 = make_bridge()
        rr = b2.request_action("shot", {}, "")
        b2c.emit({"type": "finished", "job_id": rr["job_id"], "status": st, "summary": ""})
        j = b2.get_snapshot()["job"]
        assert j["status"] == st and j["summary"] == tr({"ok": "任务完成", "warn": "任务完成，但需要注意",
                                                         "mismatch": "结果与预期不符", "failed": "任务失败",
                                                         "cancelled": "已取消"}[st]), (st, j["summary"])
        b2._timer.stop()
    # controller can never inject HTML execution into DTO strings; they stay strings
    assert isinstance(job["result"]["lines"][0], str)
    b._timer.stop()


def test_malformed_controller_context_is_tolerated():
    c, b = make_bridge()
    c.recording = {"available": "yes", "name": 123, "events": "lots"}
    c.routes = [
        {"id": "ok_route", "name": None, "recorded": True, "selected": True},
        {"id": "bad id with spaces", "recorded": True},
        {"id": "", "recorded": True},
        "not-a-dict",
        {"id": "long_route"},
    ]
    c.captions = {"auto.vine": 123, "gift": "  赠送偏好：最低  "}
    snap = b.get_snapshot()
    assert [r["id"] for r in snap["routes"]] == ["ok_route", "long_route"], snap["routes"]
    assert snap["routes"][0]["name"] == "ok_route"  # falls back to id
    assert snap["routes"][1]["recorded"] is False and snap["routes"][1]["enabled"] is False
    assert snap["actions"]["auto.vine"]["enabled"] is True  # caption change ignored, does not break
    assert snap["actions"]["gift"]["caption"] == "赠送偏好：最低"
    assert snap["context"]["recording"] == {"available": True, "name": "123", "events": 0}
    json.dumps(snap, ensure_ascii=False)
    # recording huge events bounded in view/token
    c.recording = {"available": True, "name": "x" * 500, "events": 10 ** 12}
    r = b.request_action("play", {}, "")
    assert r["error"]["code"] == "confirm_required"
    assert len(r["confirm"]["token"]) > 10
    b._timer.stop()


# =========================================================================== adapter tests
class FakeBus(QObject):
    busy = Signal(bool)
    progress = Signal(object)
    gather = Signal(object)


class FakePlan(QObject):
    pass


class FakeWindow:
    """Synthetic stand-in for MainWindow; never touches Qt Widgets, config or game."""

    def __init__(self):
        self.cfg = {"routes": {"mistletoe_bridgehead": False}, "ui": {"auto_minimize": True}}
        self.busy = False
        self.bridge = FakeBus()
        self.logs = []
        self.stop_requests = []
        self.games = []
        self.game = None
        self.route_boxes = {}
        self._status_order = []
        self.begin_calls = []
        self.run_single_impl = None
        self.last_gather = None
        self.bridge.gather.connect(lambda res: setattr(self, "last_gather", res))
        self._plans = {}
        self.daily_plans = {}
        self.ensure_game = self._ensure_game

    def _ensure_game(self):
        self.games.append("ensure_game")
        return self.game

    def log(self, msg, level="info"):
        self.logs.append((level, msg))

    def _log_any(self, *parts, **_kw):
        self.logs.append(("info", " ".join(str(p) for p in parts)))

    def request_stop(self, reason="停止按钮"):
        self.stop_requests.append(reason)

    def run_bg(self, name, fn):
        if self.busy:
            self.logs.append(("warn", "上一个任务还在跑"))
            return
        self.busy = True
        self.bridge.busy.emit(True)
        self.logs.append(("ok", "=== %s ===" % name))
        try:
            fn()
        except Exception as exc:  # like the real run_bg, swallow after logging
            self.logs.append(("err", "%s 出错：%s" % (name, exc)))
        finally:
            self.busy = False
            self.bridge.busy.emit(False)

    def _single_plan(self, item):
        plan = {
            "launch": False, "auto": False, "gift": False, "reward": False, "hotel": False, "end": False,
            "gift_pref": {"mode": "lowest", "preferred": ""},
            "vine": {"claims": 1, "role": "红蔷薇"}, "coffee": {"claims": 1},
            "hotel_cfg": {"tier": 1, "tiers": [1], "difficulty": 0, "rooms": 1, "runs": 1, "cap_stop": True},
            "stamina_plan": {"version": 1, "entries": [{"enabled": True, "category": "日常筹备", "kind": "实战锻炼",
                                                         "stage": "一阶", "cost": 30, "mode": "fixed", "runs": 1}],
                             "reserve": 0, "on_short": "stop", "on_fail": "stop"},
        }
        if item == "auto.vine":
            plan["auto"] = True
            plan["auto_sub"] = {"stamina": False, "vine": True, "coffee": False}
        elif item == "auto.stamina":
            plan["auto"] = True
            plan["auto_sub"] = {"stamina": True, "vine": False, "coffee": False}
        elif item == "gift":
            plan["gift"] = True
        elif item == "hotel":
            plan["hotel"] = True
        elif item == "reward.estate":
            plan["reward"] = True
            plan["reward_sub"] = {"estate": True, "roaming": False}
        return plan

    def _begin_status(self, rows):
        self._status_order = [r["id"] for r in rows]
        self.begin_calls.append(self._status_order)

    def _run_plan_worker(self, plan):
        from tasks.runner import enabled_items, ITEM_TITLES
        items = enabled_items(plan)
        self.bridge.progress.emit({"type": "plan", "items": [{"id": i, "title": ITEM_TITLES.get(i, i)} for i in items]})
        for item in items:
            self.bridge.progress.emit({"type": "start", "id": item, "title": ITEM_TITLES.get(item, item),
                                       "expected": "合成预期"})
            self.bridge.progress.emit({"type": "update", "id": item, "detail": "合成中间步骤"})
            self.bridge.progress.emit({"type": "result", "id": item, "title": ITEM_TITLES.get(item, item),
                                       "status": "mismatch", "expected": "合成预期", "actual": "合成实际", "detail": "合成备注"})
        self.bridge.progress.emit({"type": "done", "ok": False, "summary": "合成摘要"})
        return {"ok": False, "results": [{"id": items[-1], "title": ITEM_TITLES.get(items[-1], items[-1]),
                                          "status": "mismatch", "expected": "合成预期", "actual": "合成实际",
                                          "detail": "合成备注"}], "elapsed": 1.2}


def make_adapter_window(**overrides):
    from sc import i18n as _i
    _i.set_language("zh")
    win = FakeWindow()
    win.game = type("SyntheticGame", (), {"alive": True, "save": lambda self, name: "F:/tmp/shots/%s.png" % name})()
    saved = []
    played = []

    def run_routes(g=None, route_ids=None, dry=False, log=None):
        win.run_routes_args = {"g": g, "route_ids": list(route_ids), "dry": dry}
        return {"ok": False, "elapsed": 12.3, "collected": 2,
                "routes": [{"id": "mistletoe_bridgehead", "ok": False, "expected": 3, "need": 3, "collected": 2,
                            "picked": ["a", "b"], "missed": ["GM0211"], "error": None,
                            "route_name": {"zh": "金枝槲寄生 · 桥前区", "en": "Golden Mistletoe · Bridgehead"}}]}

    synthetic_routes = [{
        "id": "mistletoe_bridgehead", "recorded": True, "verified": True,
        "name": {"zh": "金枝槲寄生 · 桥前区", "en": "Golden Mistletoe · Bridgehead"},
        "material": {"zh": "金枝槲寄生", "en": "Golden Mistletoe"},
        "region": {"zh": "桥前区", "en": "Bridgehead"},
        "teleport": {"pin_id": "TP0202", "pos": [3304.4, 1823.0]},
        "waypoints": [{"x": 1, "y": 2, "action": "pickup", "target_id": "GM0205"},
                      {"x": 3, "y": 4, "action": "pickup", "target_id": "GM0206"},
                      {"x": 5, "y": 6, "action": "pickup", "target_id": "GM0207"}],
    }, {"id": "draft_route", "recorded": False,
        "name": {"zh": "草稿路线", "en": "Draft route"}, "material": {"zh": "白砂", "en": "White Sand"},
        "region": {"zh": "屋顶", "en": "Roof"}}]
    services = {
        "list_routes": lambda: copy.deepcopy(synthetic_routes),
        "run_routes": run_routes,
        "config_save": lambda cfg: saved.append(copy.deepcopy(cfg)),
        "latest": lambda: "F:/tmp/records/route_demo.json",
        "load_macro": lambda path: [{"t": 0.1, "k": "w", "down": True}] * 42,
        "play_macro": lambda events: played.append(len(events)),
        "admin_fn": lambda: True,
    }
    services.update(overrides.pop("services", {}))
    win.saved = saved
    win.played = played
    adapter = IndependentControllerAdapter(win, services=services,
                                           admin_fn=overrides.pop("admin_fn", services["admin_fn"] if callable(services.get("admin_fn")) else (lambda: True)))
    bridge = IndependentWebBridge(adapter)
    adapter.bind_emitter(bridge.handle_event)
    return win, adapter, bridge


def test_adapter_describe_and_route_persistence_without_real_config():
    saved = []
    win, adapter, bridge = make_adapter_window(services={"config_save": lambda cfg: saved.append(copy.deepcopy(cfg))})
    snap = bridge.get_snapshot()
    assert snap["ok"] is True
    assert [r["id"] for r in snap["routes"]] == ["mistletoe_bridgehead", "draft_route"]
    assert snap["routes"][0]["name"] == "金枝槲寄生 · 桥前区"
    assert snap["routes"][0]["material"] == "金枝槲寄生" and snap["routes"][0]["region"] == "桥前区"
    assert "路径点" in snap["routes"][0]["summary"] and "TP" in snap["routes"][0]["summary"]
    assert snap["routes"][0]["selected"] is False and snap["routes"][1]["recorded"] is False
    assert snap["context"]["recording"] == {"available": True, "name": "route_demo.json", "events": 42}
    assert snap["context"]["admin"] is True and snap["context"]["game"] is True
    # Live captions come from the shared Daily plan (expected_text).
    captions = {k: snap["actions"][k]["caption"] for k in SINGLE_IDS}
    assert "红蔷薇" in captions["auto.vine"] and "领奖 1 次" in captions["auto.vine"], captions
    assert "日常筹备" in captions["auto.stamina"] and "实战锻炼" in captions["auto.stamina"], captions
    assert "礼物" in captions["gift"], captions
    assert "摩登时代" in captions["hotel"], captions
    assert "希尔伯特旅馆一次" not in captions["hotel"]
    # Route toggle is persisted through the injected save function only.
    r = bridge.set_route("mistletoe_bridgehead", True)
    assert r["ok"] is True and r["state"]["routes"][0]["selected"] is True
    assert win.cfg["routes"]["mistletoe_bridgehead"] is True
    assert saved and saved[-1]["routes"]["mistletoe_bridgehead"] is True
    assert win.games == [] and win.begin_calls == []  # describe/toggle never touch the game or runner
    # Save failure rolls the in-memory selection back so the page stays truthful.
    def boom(cfg):
        raise PermissionError("C:/real/user/config.json denied")
    adapter._services["config_save"] = boom
    r = bridge.set_route("mistletoe_bridgehead", False)
    assert r["ok"] is False and r["error"]["code"] == "save_failed"
    assert win.cfg["routes"]["mistletoe_bridgehead"] is True
    assert r["state"]["routes"][0]["selected"] is True
    assert "real/user" not in json.dumps(r)
    bridge._timer.stop()


def test_adapter_gather_end_to_end_with_injected_service():
    win, adapter, bridge = make_adapter_window()
    win.cfg["routes"]["mistletoe_bridgehead"] = True
    snap = bridge.get_snapshot()
    assert snap["actions"]["gather"]["enabled"] is True
    r = bridge.request_action("gather", {}, "")
    assert r["ok"] is True, r
    # FakeWindow.run_bg is synchronous: start -> started -> worker -> finished -> busy False
    job = bridge.get_snapshot()["job"]
    assert job["phase"] == "finished" and job["status"] == "mismatch", job
    assert job["action_id"] == "gather" and job["title"] == "采集路线"
    assert job["elapsed_ms"] == 12300
    res = job["result"]
    assert res["kind"] == "gather" and res["routes"][0]["name"] == "金枝槲寄生 · 桥前区"
    assert res["routes"][0]["expected"] == 3 and res["routes"][0]["actual"] == 2
    assert res["routes"][0]["material"] == "金枝槲寄生"
    assert res["routes"][0]["ok"] is False and res["routes"][0]["bad_actual"] is True
    assert "少拾取 1 个" in res["routes"][0]["result"]
    assert res["routes"][0]["result"].startswith("不符")
    assert job["summary"] == "采集结束：1 条路线，预期拾取 3，实际拾取 2；1 条与预期不符", job["summary"]
    assert win.run_routes_args == {"g": win.game, "route_ids": ["mistletoe_bridgehead"], "dry": False}
    assert win.last_gather is not None and win.last_gather["routes"][0]["id"] == "mistletoe_bridgehead"
    assert win.games and win.busy is False
    # The page-visible running state was seen mid-flight via state_changed.
    # (sync fake emits started/finished before request_action returns, so check logs/trail)
    assert job["started_at"] and job["finished_at"]
    bridge._timer.stop()


def test_adapter_single_end_to_end_progress_and_partial_failure():
    win, adapter, bridge = make_adapter_window()
    r = bridge.request_action("auto.vine", {}, "")
    assert r["ok"] is True, r
    job = bridge.get_snapshot()["job"]
    assert job["phase"] == "finished" and job["status"] == "mismatch"
    assert job["action_id"] == "auto.vine" and job["title"] == "红藤秘弈"
    assert job["elapsed_ms"] == 1200
    rows = job["result"]["rows"]
    assert rows[0]["title"] == "红藤秘弈" and rows[0]["status"] == "mismatch"
    assert rows[0]["status_text"] == "不符" and rows[0]["expected"] == "合成预期" and rows[0]["actual"] == "合成实际"
    assert rows[0]["detail"] == "合成备注"
    assert job["summary"] == "与预期不符 1 项", job["summary"]
    assert win.begin_calls == [["auto.vine"]]
    assert win.busy is False
    # running trail captured the intermediate updates delivered over win.bridge.progress
    assert any("红藤秘弈" in t for t in job["trail"]), job["trail"]
    bridge._timer.stop()


def test_adapter_refusals_and_no_task_started():
    win, adapter, bridge = make_adapter_window()
    calls = {"run_routes": 0}
    def counting_run_routes(**kw):
        calls["run_routes"] += 1
        return {"ok": True, "routes": []}
    adapter._services["run_routes"] = counting_run_routes
    # 1) gather without selection -> no_routes, no run_bg
    r = bridge.request_action("gather", {}, "")
    assert r["ok"] is False and r["error"]["code"] == "no_routes"
    assert win.busy is False and calls["run_routes"] == 0
    # 2) game missing -> adapter refuses with game_missing, state stays idle
    win.cfg["routes"]["mistletoe_bridgehead"] = True
    win.game = None
    r = bridge.request_action("gather", {}, "")
    assert r["ok"] is False and r["error"]["code"] == "game_missing", r
    assert r["state"]["phase"] == "idle" and calls["run_routes"] == 0 and win.busy is False
    assert any("没找到" in msg for _lv, msg in win.logs)
    # 3) external busy
    win.game = type("G", (), {"alive": True})()
    win.busy = True
    r = bridge.request_action("gather", {}, "")
    assert r["error"]["code"] == "busy_other" and calls["run_routes"] == 0
    win.busy = False
    # 4) non-admin refused before touching the game or runner
    adapter._admin_fn = lambda: False
    win.games.clear()
    r = bridge.request_action("gather", {}, "")
    assert r["error"]["code"] == "admin_required" and win.games == [] and calls["run_routes"] == 0
    adapter._admin_fn = lambda: True
    # 5) play without latest recording never starts a worker
    adapter._services["latest"] = lambda: None
    r = bridge.request_action("play", {}, "")
    assert r["error"]["code"] == "no_recording" and win.busy is False
    assert bridge.get_snapshot()["job"] is None
    # 6) unknown/malformed args are rejected before reaching the adapter
    assert bridge.request_action("gather", {"x": 1}, "")["error"]["code"] == "invalid_payload"
    bridge._timer.stop()


def test_adapter_tool_adapters_with_injected_services():
    win, adapter, bridge = make_adapter_window()
    # Screenshot: worker returns a synthetic path; DTO uses a relative display path.
    r = bridge.request_action("shot", {}, "")
    assert r["ok"] is True
    job = bridge.get_snapshot()["job"]
    assert job["status"] == "ok" and job["result"]["kind"] == "file"
    assert job["result"]["label"] == "截图已保存"
    assert job["result"]["file"].startswith("shot_") and job["result"]["file"].endswith(".png")
    assert ":" not in job["result"]["file"]  # no absolute synthetic path leaked
    assert job["summary"].startswith("截图已保存：")
    # Play route: admin-gated confirm -> replay uses injected loader/player only.
    r = bridge.request_action("play", {}, "")
    assert r["error"]["code"] == "confirm_required"
    tok = r["confirm"]["token"]
    r = bridge.request_action("play", {}, tok)
    assert r["ok"] is True
    job = bridge.get_snapshot()["job"]
    assert job["status"] == "ok" and win.played == [42]
    assert "42" in job["summary"] and "回放" in job["summary"]
    bridge._timer.stop()


# --------------------------------------------------------------------------- normalisers
def test_normalisers_directly():
    i18n.set_language("zh")
    out = normalize_gather_result({"routes": [
        {"id": "x", "ok": True, "expected": 3, "collected": 3, "error": None, "route_name": {"zh": "路线甲"}},
        {"id": "y", "ok": False, "expected": 2, "collected": 1, "error": "blocked", "route_name": "路线乙"},
    ]}, material_fn=lambda rid: "材料" + rid)
    assert out["status"] == "mismatch"
    assert out["summary"] == "采集结束：2 条路线，预期拾取 5，实际拾取 4；1 条与预期不符"
    a, b = out["result"]["routes"]
    assert a["ok"] is True and a["result"] == "完成" and a["material"] == "材料x" and a["bad_actual"] is False
    assert b["ok"] is False and b["result"] == "不符：blocked" and b["bad_actual"] is True
    empty = normalize_gather_result({"error": "no_routes"})
    assert empty["status"] == "failed" and "no_routes" in empty["summary"] and empty["result"]["routes"] == []
    ok = normalize_gather_result({"routes": [{"id": "x", "ok": True, "expected": 0, "collected": 0}]})
    assert ok["status"] == "ok" and ok["summary"] == "采集结束：1 条路线，预期拾取 0，实际拾取 0"
    rep = normalize_single_report({"ok": True, "results": [
        {"title": "红藤秘弈", "status": "ok", "expected": "E", "actual": "A", "detail": ""},
        {"title": "送礼", "status": "skip", "expected": "E2", "actual": "A2", "detail": "已送过"},
    ]})
    assert rep["status"] == "ok" and rep["summary"] == "完成 1 项 · 跳过 1 项"
    assert [r["status_text"] for r in rep["result"]["rows"]] == ["完成", "跳过"]
    rep2 = normalize_single_report({"ok": False, "results": [{"title": "x", "status": "fail", "actual": "异常"},
                                                              {"title": "y", "status": "unknown-status"}]})
    assert rep2["status"] == "mismatch" and rep2["result"]["rows"][1]["status"] == "fail"
    assert "失败 2 项" in rep2["summary"]
    assert normalize_single_report({})["status"] == "failed"
    i18n.set_language("en")
    try:
        en = normalize_gather_result({"routes": [{"id": "x", "ok": False, "expected": 3, "collected": 1,
                                                  "route_name": {"zh": "甲", "en": "Route A"}, "material": "Mistletoe"}]})
        assert en["status"] == "mismatch" and "Gathering done: 1 routes, expected 3, collected 1" in en["summary"]
        assert "differ from expectation" in en["summary"]
        row = en["result"]["routes"][0]
        assert row["name"] == "Route A" and "fewer than expected" in row["result"]
        assert row["result"].startswith("Mismatch")
        rep_en = normalize_single_report({"ok": False, "results": [{"title": "红藤秘弈", "status": "fail", "actual": "boom"}]})
        assert rep_en["status"] == "mismatch" and "1 failed" in rep_en["summary"]
        assert rep_en["result"]["rows"][0]["status_text"] == "Failed" or rep_en["result"]["rows"][0]["status_text"] == "失败"
    finally:
        i18n.set_language("zh")


def main():
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("PASS", name)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            import traceback
            print("FAIL", name, repr(exc))
            traceback.print_exc()
    try:
        i18n.set_language("zh")
    except Exception:
        pass
    print("RESULT", len(tests) - failed, "/", len(tests), "passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
