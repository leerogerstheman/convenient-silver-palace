"""Adapter between :class:`IndependentWebBridge` and the live CSP window.

The independent-task page never touches ``MainWindow`` directly: the bridge
validates whitelisted intents and this adapter translates them into the same
services and ``run_bg`` worker pipeline the Qt page uses.

    MainWindow ──(Qt signals)──► IndependentControllerAdapter ──events──► bridge ──► page
        ▲                              │
        └──────── run_bg / services ───┘

* Worker threads never touch the bridge or widgets directly.  They emit
  ``_worker_event`` (a Qt signal) which is queued onto the GUI thread.
* Every action requested here is started through ``win.run_bg(name, fn)`` so
  existing mutex handling, auto-minimise, stop flag clearing, tray notification
  and exception logging stay intact.  The adapter captures the worker outcome
  and waits until ``win.busy`` has dropped before telling the bridge.
* No task code is started at import time.  In production the adapter is created
  lazily together with the host; tests inject fakes for every service.

The bridge side only sees plain dicts; see ``web_independent_bridge`` for the
event / DTO contract.
"""
from __future__ import annotations

import os
import threading
import time

from PySide6.QtCore import QObject, Signal

from sc import i18n
from gui.web_independent_bridge import (ACTIONS, SINGLE_IDS, tr)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STATUS_KEYS = {
    "pending": "等待", "ok": "完成", "skip": "跳过", "warn": "注意",
    "mismatch": "不符", "fail": "失败", "planned": "计划",
}

# Additional English strings used only by adapter-produced summaries.
from gui.web_independent_bridge import EN_EXTRA as _EN_EXTRA

_EN_EXTRA.update({
    "与预期不符 {n} 项": "{n} differ from expectation",
    "失败 {n} 项": "{n} failed",
    "任务出错：{err}": "Task error: {err}",
    "任务出错": "Task error",
    "没有产生结果": "no result",
    "正在返回游戏世界…": "Returning to the game world…",
    "正在返回主菜单…": "Returning to the main menu…",
    "正在保存当前画面…": "Saving the current frame…",
    "正在识别画面文字…": "Recognizing on-screen text…",
    "录制中：在游戏内操作，按 F9 结束": "Recording: play in game, press F9 to stop",
    "正在回放最近录制的路线…": "Replaying the latest recording…",
    "正在打开地图并定位图钉…": "Opening the map and locating a pin…",
    "正在执行：{t}（{i}/{n}）": "Running: {t} ({i}/{n})",
    "{t}：{s} · {a}": "{t}: {s} · {a}",
    "不符": "Mismatch",
    "地图传送": "Map teleport",
    "回放路线": "Replay route",
    "正在执行：{t}": "Running: {t}",
})


def _noop(*_a, **_kw):
    return None


def _rel(path) -> str:
    """Workspace-relative display path; never leaks an absolute user path."""
    p = str(path or "")
    if not p:
        return ""
    try:
        rel = os.path.relpath(p, ROOT)
        if rel.startswith(".."):
            return os.path.basename(p)
        return rel.replace("/", "\\")
    except Exception:  # noqa: BLE001
        return os.path.basename(p)


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------
# Pure DTO builders (no I/O; unit-testable)
# --------------------------------------------------------------------------
def normalize_gather_result(res, material_fn=None) -> dict:
    """Mirror ``MainWindow.on_gather_result`` as a structured terminal event."""
    res = res if isinstance(res, dict) else {}
    lang = i18n.current()
    rows = []
    bad = 0
    exp_total = act_total = 0
    raw_routes = res.get("routes") if isinstance(res.get("routes"), list) else []
    for r in raw_routes:
        if not isinstance(r, dict):
            continue
        name = r.get("route_name") or r.get("name") or r.get("id", "")
        if isinstance(name, dict):
            name = name.get(lang) or name.get("zh") or name.get("en") or r.get("id", "")
        mat = r.get("material")
        if isinstance(mat, dict):
            mat = mat.get(lang) or mat.get("zh") or mat.get("en") or ""
        if not mat:
            try:
                mat = material_fn(r.get("id", "")) if callable(material_fn) else ""
            except Exception:  # noqa: BLE001
                mat = ""
        expected = max(0, _int(r.get("expected", r.get("need", 0)), 0))
        actual = max(0, _int(r.get("collected", 0), 0))
        exp_total += expected
        act_total += actual
        ok = bool(r.get("ok")) and actual >= expected
        err = str(r.get("error") or "")
        if expected and actual < expected and not err:
            err = tr("少拾取 {n} 个（节点可能未刷新/被阻挡）", n=expected - actual)
        result_text = tr("完成") if ok else (tr("不符") + (f"：{err}" if err else ""))
        if not ok:
            bad += 1
        rows.append({"name": str(name), "material": str(mat or ""), "expected": expected,
                     "actual": actual, "ok": ok, "result": result_text,
                     "bad_actual": actual < expected})
    if rows:
        summary = tr("采集结束：{n} 条路线，预期拾取 {e}，实际拾取 {a}",
                     n=len(rows), e=exp_total, a=act_total)
        if bad:
            summary += tr("；{b} 条与预期不符", b=bad)
        status = "ok" if bad == 0 else "mismatch"
    else:
        why = str(res.get("error") or tr("没有产生结果"))
        summary = tr("采集未产生结果：{why}", why=why)
        status = "failed"
    out = {
        "status": status, "summary": summary,
        "result": {"kind": "gather", "routes": rows,
                   "totals": {"routes": len(rows), "expected": exp_total,
                              "actual": act_total, "bad": bad}},
    }
    elapsed = res.get("elapsed")
    if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool) and elapsed >= 0:
        out["elapsed_s"] = float(elapsed)
    return out


def normalize_single_report(report) -> dict:
    """Turn a ``DailyRunner.run()`` report into the bridge's terminal event."""
    rep = report if isinstance(report, dict) else {}
    rows = []
    counts: dict[str, int] = {}
    for r in rep.get("results") if isinstance(rep.get("results"), list) else []:
        if not isinstance(r, dict):
            continue
        st = str(r.get("status") or "fail")
        if st not in STATUS_KEYS:
            st = "fail"
        counts[st] = counts.get(st, 0) + 1
        rows.append({
            "title": tr(str(r.get("title") or "")),
            "status": st, "status_text": tr(STATUS_KEYS.get(st, st)),
            "expected": tr(str(r.get("expected") or "")),
            "actual": tr(str(r.get("actual") or "")),
            "detail": tr(str(r.get("detail") or "")),
        })
    bits = []
    if counts.get("ok"):
        bits.append(tr("完成 {n} 项", n=counts["ok"]))
    if counts.get("skip"):
        bits.append(tr("跳过 {n} 项", n=counts["skip"]))
    if counts.get("warn"):
        bits.append(tr("注意 {n} 项", n=counts["warn"]))
    if counts.get("mismatch"):
        bits.append(tr("与预期不符 {n} 项", n=counts["mismatch"]))
    if counts.get("fail"):
        bits.append(tr("失败 {n} 项", n=counts["fail"]))
    if counts.get("planned"):
        bits.append(tr("计划 {n} 项", n=counts["planned"]))
    summary = " · ".join(bits) or tr("没有产生结果")
    if not rows:
        status = "failed"
    elif rep.get("ok") is True:
        status = "ok"
    elif counts.get("fail") or counts.get("mismatch"):
        status = "mismatch"
    else:
        status = "warn"
    out = {"status": status, "summary": summary,
           "result": {"kind": "single", "rows": rows}}
    elapsed = rep.get("elapsed")
    if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool) and elapsed >= 0:
        out["elapsed_s"] = float(elapsed)
    return out


class IndependentControllerAdapter(QObject):
    """Live controller for :class:`IndependentWebBridge` (created on the GUI thread)."""

    _worker_event = Signal(object)

    def __init__(self, win, parent=None, *, services: dict | None = None, admin_fn=None):
        super().__init__(parent)
        self._win = win
        self._services = dict(services or {})
        self._admin_fn = admin_fn
        self._emitter = None
        self._active: dict | None = None
        self._outcome: dict | None = None
        self._lock = threading.Lock()
        self._worker_event.connect(self._on_worker_event)
        bus = getattr(win, "bridge", None)
        if bus is not None:
            for name, handler in (("busy", self._on_busy), ("progress", self._on_progress)):
                sig = getattr(bus, name, None)
                if sig is not None and hasattr(sig, "connect"):
                    try:
                        sig.connect(handler)
                    except Exception:  # noqa: BLE001
                        pass

    # ------------------------------------------------------------ wiring
    def bind_emitter(self, fn) -> None:
        """Bridge registers its main-thread event sink here."""
        self._emitter = fn if callable(fn) else None

    def _emit(self, ev: dict) -> None:
        fn = self._emitter
        if callable(fn):
            try:
                fn(ev)
            except Exception:  # noqa: BLE001 — UI must never kill a worker
                pass

    def _forget(self) -> None:
        self._active = None
        self._outcome = None

    def _svc(self, name: str, default):
        fn = self._services.get(name)
        return fn if callable(fn) else default

    def _admin(self) -> bool:
        if callable(self._admin_fn):
            try:
                return bool(self._admin_fn())
            except Exception:  # noqa: BLE001
                return False
        try:
            from gui import qt_app
            return bool(qt_app.is_admin())
        except Exception:  # noqa: BLE001
            return False

    def _log(self, msg: str, level: str = "info") -> None:
        fn = getattr(self._win, "log", None)
        if callable(fn):
            try:
                fn(msg, level)
                return
            except Exception:  # noqa: BLE001
                pass
        fn = getattr(self._win, "_log_any", None)
        if callable(fn):
            try:
                fn(msg)
            except Exception:  # noqa: BLE001
                pass

    def _log_any(self, *parts, **_kw) -> None:
        self._log(" ".join(str(p) for p in parts))

    # ------------------------------------------------------------ describe
    def _default_list_routes(self):
        from sc import routelib
        return routelib.list_routes()

    def _default_latest(self):
        from sc import macro
        return macro.latest()

    def _default_load_macro(self, path):
        from sc import macro
        return macro.load(path)

    def _default_config_save(self, cfg):
        from sc import config
        config.save(cfg)

    def _recording_info(self) -> dict:
        try:
            path = self._svc("latest", self._default_latest)()
        except Exception:  # noqa: BLE001
            path = None
        if not path:
            return {"available": False, "name": "", "events": 0}
        name = os.path.basename(str(path))[:120]
        events = 0
        try:
            data = self._svc("load_macro", self._default_load_macro)(path)
            events = len(data) if hasattr(data, "__len__") else 0
        except Exception:  # noqa: BLE001
            events = 0
        return {"available": True, "name": name, "events": max(0, int(events))}

    def _single_captions(self) -> dict:
        caps: dict[str, str] = {}
        win = self._win
        collect = getattr(win, "_single_plan", None)
        if not callable(collect):
            return caps
        try:
            from tasks.runner import expected_text
        except Exception:  # noqa: BLE001
            return caps
        for item in SINGLE_IDS:
            try:
                plan = collect(item)
                text = expected_text(item, plan)
                if isinstance(text, str) and text.strip():
                    caps[item] = text.strip()[:240]
            except Exception:  # noqa: BLE001
                continue
        return caps

    def describe(self) -> dict:
        win = self._win
        lang = i18n.current()
        raw_routes = []
        try:
            raw_routes = self._svc("list_routes", self._default_list_routes)() or []
        except Exception:  # noqa: BLE001
            raw_routes = []
        cfg = getattr(win, "cfg", None)
        sel_cfg = ((cfg or {}).get("routes") if isinstance(cfg, dict) else None) or {}
        if not isinstance(sel_cfg, dict):
            sel_cfg = {}
        routes = []
        try:
            from sc import routelib
            name_fn, mat_fn = routelib.route_name, routelib.route_material
            reg_fn, sum_fn = routelib.route_region, routelib.route_summary
        except Exception:  # noqa: BLE001
            name_fn = mat_fn = reg_fn = sum_fn = None
        for r in raw_routes if isinstance(raw_routes, list) else []:
            if not isinstance(r, dict):
                continue
            rid = r.get("id")
            if not isinstance(rid, str) or not rid:
                continue
            try:
                name = name_fn(r, lang) if name_fn else r.get("name", rid)
                material = mat_fn(r, lang) if mat_fn else r.get("material", "")
                region = reg_fn(r, lang) if reg_fn else r.get("region", "")
                summary = sum_fn(r, lang) if sum_fn else r.get("summary", "")
            except Exception:  # noqa: BLE001
                name, material, region, summary = rid, "", "", ""
            recorded = bool(r.get("recorded"))
            routes.append({
                "id": rid, "name": name, "material": material, "region": region,
                "summary": summary, "recorded": recorded,
                "selected": bool(recorded and sel_cfg.get(rid, False)),
            })
        game = getattr(win, "game", None)
        alive = False
        try:
            alive = bool(game is not None and game.alive)
        except Exception:  # noqa: BLE001
            alive = False
        return {
            "busy": bool(getattr(win, "busy", False)),
            "admin": self._admin(),
            "game": alive,
            "recording": self._recording_info(),
            "routes": routes,
            "captions": self._single_captions(),
        }

    # ------------------------------------------------------------ route selection
    def set_route(self, route_id: str, selected: bool) -> dict:
        win = self._win
        cfg = getattr(win, "cfg", None)
        if not isinstance(cfg, dict):
            return {"ok": False, "code": "save_failed"}
        routes_cfg = cfg.get("routes")
        if not isinstance(routes_cfg, dict):
            routes_cfg = {}
            cfg["routes"] = routes_cfg
        had = route_id in routes_cfg
        old = routes_cfg.get(route_id)
        routes_cfg[route_id] = bool(selected)
        try:
            self._svc("config_save", self._default_config_save)(cfg)
        except Exception:  # noqa: BLE001
            if had:
                routes_cfg[route_id] = old
            else:
                routes_cfg.pop(route_id, None)
            return {"ok": False, "code": "save_failed"}
        # Keep the native Qt page in sync without re-triggering its save slot.
        boxes = getattr(win, "route_boxes", None)
        box = boxes.get(route_id) if isinstance(boxes, dict) else None
        if box is not None:
            try:
                from PySide6.QtCore import QSignalBlocker
                blocker = QSignalBlocker(box)
                box.setChecked(bool(selected))
                del blocker
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True}

    # ------------------------------------------------------------ stop
    def stop(self) -> dict:
        win = self._win
        fn = getattr(win, "request_stop", None)
        try:
            if callable(fn):
                fn("网页停止")
            else:
                from sc import stop as _stop
                _stop.request("网页停止")
        except Exception:  # noqa: BLE001
            return {"ok": False, "code": "stop_failed"}
        return {"ok": True}

    # ------------------------------------------------------------ execute
    def execute(self, job_id: int, action_id: str, args: dict) -> dict:
        if action_id not in ACTIONS or not isinstance(args, dict):
            return {"ok": False, "code": "invalid_action"}
        if self._active is not None or bool(getattr(self._win, "busy", False)):
            return {"ok": False, "code": "busy_other"}
        if ACTIONS[action_id]["admin"] and not self._admin():
            return {"ok": False, "code": "admin_required"}
        self._active = {"job_id": job_id, "action_id": action_id, "t0": time.monotonic(),
                        "started": False}
        self._outcome = None
        try:
            if action_id == "gather":
                res = self._start_gather(job_id, args)
            elif action_id in SINGLE_IDS:
                res = self._start_single(job_id, action_id)
            elif action_id == "back_world":
                res = self._start_back_world(job_id)
            elif action_id == "menu":
                res = self._start_menu(job_id)
            elif action_id == "shot":
                res = self._start_shot(job_id)
            elif action_id == "ocr":
                res = self._start_ocr(job_id)
            elif action_id == "record":
                res = self._start_record(job_id)
            elif action_id == "play":
                res = self._start_play(job_id)
            elif action_id == "teleport":
                res = self._start_teleport(job_id, args)
            else:  # pragma: no cover — registry and dispatch are kept in sync
                res = {"ok": False, "code": "invalid_action"}
        except Exception:  # noqa: BLE001
            res = {"ok": False, "code": "controller_error"}
        if isinstance(res, dict) and res.get("ok") is True:
            return res
        self._forget()
        return res if isinstance(res, dict) else {"ok": False, "code": "controller_error"}

    # ------------------------------------------------------------ preparation helpers
    def _game(self):
        win = self._win
        try:
            if getattr(win, "busy", False):
                return None
            fn = getattr(win, "ensure_game", None)
            if callable(fn):
                return fn()
            return getattr(win, "game", None)
        except Exception:  # noqa: BLE001
            return None

    def _refuse(self, code: str) -> dict:
        return {"ok": False, "code": code}

    def _need_game(self):
        g = self._game()
        if not g:
            self._log(tr("没找到 SilverPalace 窗口，请先把游戏打开并进入可操作画面。"), "err")
            return None
        return g

    def _selected_route_ids(self) -> list[str]:
        try:
            raw = self._svc("list_routes", self._default_list_routes)() or []
        except Exception:  # noqa: BLE001
            raw = []
        cfg = getattr(self._win, "cfg", None)
        sel = ((cfg or {}).get("routes") if isinstance(cfg, dict) else None) or {}
        if not isinstance(sel, dict):
            sel = {}
        out = []
        for r in raw if isinstance(raw, list) else []:
            if isinstance(r, dict) and r.get("recorded") and isinstance(r.get("id"), str) \
                    and sel.get(r["id"], False):
                out.append(r["id"])
        return out

    # ------------------------------------------------------------ worker plumbing
    def _launch(self, job_id: int, title: str, started_detail: str, work, finish) -> dict:
        win = self._win
        t0 = time.monotonic()

        def wrapper():
            self._worker_event.emit({"type": "started", "job_id": job_id,
                                     "detail": started_detail})
            try:
                ret = work()
            except Exception as exc:  # includes StopRequested (re-raised below)
                elapsed = time.monotonic() - t0
                if type(exc).__name__ == "StopRequested":
                    self._worker_event.emit({
                        "type": "finished", "job_id": job_id, "status": "cancelled",
                        "summary": tr("已停止"), "elapsed_s": elapsed,
                        "result": {"kind": "notice", "text": tr("已取消")},
                    })
                    raise
                msg = str(exc)[:160]
                self._worker_event.emit({
                    "type": "finished", "job_id": job_id, "status": "failed",
                    "summary": tr("任务出错：{err}", err=msg) if msg else tr("任务出错"),
                    "elapsed_s": elapsed,
                    "result": {"kind": "notice", "text": tr("任务失败，详情见日志页。")},
                    "error": {"code": "task_error", "message": msg},
                })
                raise
            elapsed = time.monotonic() - t0
            try:
                payload = finish(ret, elapsed) or {}
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)[:160]
                payload = {"status": "failed", "summary": tr("任务出错：{err}", err=msg) if msg else tr("任务出错"),
                           "error": {"code": "task_error", "message": msg},
                           "result": {"kind": "notice", "text": tr("任务失败，详情见日志页。")}}
            ev = {"type": "finished", "job_id": job_id, "elapsed_s": elapsed}
            ev.update(payload)
            self._worker_event.emit(ev)
            return ret

        try:
            win.run_bg(title, wrapper)
        except Exception:  # noqa: BLE001
            return self._refuse("controller_error")
        # Real run_bg emits busy=True synchronously.  A synchronous fake may
        # already be finished (active cleared); anything else means refusal.
        if self._active is not None and self._active.get("job_id") == job_id \
                and not bool(getattr(win, "busy", False)):
            return self._refuse("busy_other")
        return {"ok": True}

    # ------------------------------------------------------------ actions
    def _start_gather(self, job_id: int, args: dict) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")
        route_ids = self._selected_route_ids()
        if not route_ids:
            return self._refuse("no_routes")
        run_routes = self._svc("run_routes", None)
        if not callable(run_routes):
            from tasks.gather_route import run_routes as _rr
            run_routes = _rr
        win = self._win
        log_any = getattr(win, "_log_any", None)
        log_cb = log_any if callable(log_any) else _noop

        def work():
            res = run_routes(g=g, route_ids=list(route_ids), dry=False, log=log_cb)
            bus = getattr(win, "bridge", None)
            try:
                if bus is not None and hasattr(bus, "gather"):
                    bus.gather.emit(res)
            except Exception:  # noqa: BLE001
                pass
            return res

        def material_fn(rid):
            try:
                from sc import routelib
                return routelib.route_material(routelib.load_route(rid), i18n.current())
            except Exception:  # noqa: BLE001
                return ""

        def finish(ret, elapsed):
            out = normalize_gather_result(ret, material_fn=material_fn)
            out.setdefault("elapsed_hint", elapsed)
            return out

        self._active["kind"] = "gather"
        return self._launch(job_id, tr("采集路线"), tr("正在运行采集路线…"), work, finish)

    def _start_single(self, job_id: int, action_id: str) -> dict:
        win = self._win
        try:
            from tasks.runner import enabled_items, plan_rows, ITEM_TITLES
        except Exception:  # noqa: BLE001
            return self._refuse("controller_error")
        try:
            plan = win._single_plan(action_id)
            if not enabled_items(plan):
                return self._refuse("item_disabled")
            rows = plan_rows(plan)
            win._begin_status(rows)
        except Exception:  # noqa: BLE001
            return self._refuse("controller_error")
        title = tr(ITEM_TITLES.get(action_id, action_id))
        try:
            count = max(1, len(rows))
            started = tr("正在执行：{t}（{i}/{n}）", t=title, i=1, n=count)
        except Exception:  # noqa: BLE001
            started = tr("正在执行：{t}", t=title)
        self._active.update(kind="single", total=max(1, len(rows)), done=0)

        def work():
            return win._run_plan_worker(plan)

        def finish(ret, elapsed):
            return normalize_single_report(ret)

        return self._launch(job_id, title, started, work, finish)

    def _start_back_world(self, job_id: int) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")

        def work():
            from sc.uikit import UiKit
            ok = bool(UiKit(g, log=self._log_any).ensure_world())
            self._log("已回到游戏世界" if ok else "没能回到游戏世界（看日志）", "ok" if ok else "warn")
            return {"ok": ok}

        def finish(ret, elapsed):
            ok = bool(isinstance(ret, dict) and ret.get("ok"))
            msg = tr("已回到游戏世界") if ok else tr("没能回到游戏世界（看日志）")
            return {"status": "ok" if ok else "warn", "summary": msg,
                    "result": {"kind": "text", "ok": ok, "detail": msg}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("回世界"), tr("正在返回游戏世界…"), work, finish)

    def _start_menu(self, job_id: int) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")

        def work():
            from sc.actions import Actions
            from tasks.daily import ensure_menu
            ok = bool(ensure_menu(Actions(g)))
            self._log("已回到主菜单" if ok else "没能回到主菜单", "ok" if ok else "warn")
            return {"ok": ok}

        def finish(ret, elapsed):
            ok = bool(isinstance(ret, dict) and ret.get("ok"))
            msg = tr("已回到主菜单") if ok else tr("没能回到主菜单（看日志）")
            return {"status": "ok" if ok else "warn", "summary": msg,
                    "result": {"kind": "text", "ok": ok, "detail": msg}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("回主菜单"), tr("正在返回主菜单…"), work, finish)

    def _start_shot(self, job_id: int) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")

        def work():
            p = g.save(time.strftime("shot_%H%M%S"))
            self._log(f"已保存 {p}", "ok")
            return {"path": p}

        def finish(ret, elapsed):
            rel = _rel((ret or {}).get("path") if isinstance(ret, dict) else "")
            label = tr("截图已保存")
            return {"status": "ok", "summary": f"{label}：{rel}" if rel else label,
                    "result": {"kind": "file", "label": label, "file": rel, "detail": ""}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("截图"), tr("正在保存当前画面…"), work, finish)

    def _start_ocr(self, job_id: int) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")

        def work():
            from sc.actions import Actions
            hits = Actions(g).texts()
            lines = []
            for hit in hits:
                try:
                    text = str(getattr(hit, "text", ""))
                    score = float(getattr(hit, "score", 0.0))
                    box = getattr(hit, "box", ())
                    lines.append(f"{score:.2f} {text!r} @ {box}")
                except Exception:  # noqa: BLE001
                    continue
            for line in lines[:400]:
                self._log("  " + line)
            return {"lines": lines}

        def finish(ret, elapsed):
            lines = (ret or {}).get("lines") if isinstance(ret, dict) else []
            lines = lines if isinstance(lines, list) else []
            n = len(lines)
            summary = tr("OCR 识别完成：共 {n} 条文字", n=n) if n else tr("OCR 识别完成：未识别到文字")
            return {"status": "ok", "summary": summary,
                    "result": {"kind": "ocr", "lines": lines[:80], "count": n, "truncated": n > 80}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("OCR 识别"), tr("正在识别画面文字…"), work, finish)

    def _start_record(self, job_id: int) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")

        def work():
            from sc.macro import Recorder
            rec = Recorder()
            rec.record(duration=900)
            path = rec.save()
            n = len(getattr(rec, "events", []) or [])
            self._log(f"路线已保存：{path}", "ok")
            return {"path": path, "events": n}

        def finish(ret, elapsed):
            d = ret if isinstance(ret, dict) else {}
            rel = _rel(d.get("path"))
            label = tr("路线已保存")
            events = max(0, _int(d.get("events"), 0))
            return {"status": "ok", "summary": label,
                    "result": {"kind": "file", "label": label, "file": rel, "events": events,
                               "detail": tr("共 {n} 个输入事件", n=events)}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("录制路线"), tr("录制中：在游戏内操作，按 F9 结束"), work, finish)

    def _start_play(self, job_id: int) -> dict:
        try:
            path = self._svc("latest", self._default_latest)()
        except Exception:  # noqa: BLE001
            path = None
        if not path:
            return self._refuse("no_recording")
        loader = self._svc("load_macro", self._default_load_macro)
        player = self._svc("play_macro", None)
        if not callable(player):
            from sc import macro as _macro
            player = _macro.play
        base = os.path.basename(str(path))
        self._log(f"回放 {base}")

        def work():
            from sc import stop as _stop
            events = loader(path)
            player(events)
            return {"events": len(events) if hasattr(events, "__len__") else 0,
                    "stopped": bool(_stop.is_set())}

        def finish(ret, elapsed):
            d = ret if isinstance(ret, dict) else {}
            n = max(0, _int(d.get("events"), 0))
            if d.get("stopped"):
                return {"status": "cancelled", "summary": tr("回放已停止"),
                        "result": {"kind": "text", "ok": False, "detail": tr("回放已停止")}}
            msg = tr("回放结束，共 {n} 个输入事件", n=n)
            return {"status": "ok", "summary": msg,
                    "result": {"kind": "text", "ok": True, "detail": msg}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("回放路线"), tr("正在回放最近录制的路线…"), work, finish)

    def _start_teleport(self, job_id: int, args: dict) -> dict:
        g = self._need_game()
        if g is None:
            return self._refuse("game_missing")
        pin = str(args.get("pin") or "")

        def work():
            from sc.live import Live
            from tasks.teleport import MapTeleport
            res = MapTeleport(Live(game=g), log=self._log_any).teleport(name=pin or None, index=0)
            res = res if isinstance(res, dict) else {}
            ok = bool(res.get("ok"))
            name = str(res.get("name") or pin or "")
            text = str(res.get("text") or "")[:80]
            if ok:
                msg = tr("地图传送成功：{name} {detail}", name=name, detail=text).strip()
            else:
                msg = tr("地图传送失败：{name} {detail}", name=name, detail=text).strip()
            self._log(msg, "ok" if ok else "warn")
            return {"ok": ok, "name": name, "text": text, "msg": msg}

        def finish(ret, elapsed):
            d = ret if isinstance(ret, dict) else {}
            ok = bool(d.get("ok"))
            msg = str(d.get("msg") or (tr("地图传送成功：{name} {detail}", name=pin, detail="") if ok
                                       else tr("地图传送失败：{name} {detail}", name=pin, detail="")))
            return {"status": "ok" if ok else "warn", "summary": msg.strip(),
                    "result": {"kind": "teleport", "ok": ok, "target": str(d.get("name") or pin or ""),
                               "detail": str(d.get("text") or "")}}

        self._active["kind"] = "tool"
        return self._launch(job_id, tr("地图传送"), tr("正在打开地图并定位图钉…"), work, finish)

    # ------------------------------------------------------------ queued worker events
    def _on_worker_event(self, ev) -> None:
        active = self._active
        if not isinstance(ev, dict) or active is None or ev.get("job_id") != active["job_id"]:
            return
        typ = ev.get("type")
        if typ == "started":
            active["started"] = True
            self._emit({"type": "started", "job_id": active["job_id"],
                        "detail": str(ev.get("detail") or ""), "progress": ev.get("progress")})
        elif typ == "progress":
            self._emit(ev)
        elif typ == "finished":
            self._outcome = ev
            self._maybe_finalize()

    def _on_progress(self, ev) -> None:
        active = self._active
        if active is None or active["kind"] != "single" or not isinstance(ev, dict):
            return
        if active["job_id"] is None:
            return
        job_id = active["job_id"]
        typ = ev.get("type")
        total = max(1, _int(active.get("total"), 1))
        order = getattr(self._win, "_status_order", None)
        order = order if isinstance(order, list) and order else []
        if order:
            total = max(1, len(order))
        iid = ev.get("id")
        idx = (order.index(iid) + 1) if iid in order else 1
        base = {"type": "progress", "job_id": job_id}
        if typ == "plan":
            items = ev.get("items") if isinstance(ev.get("items"), list) else []
            if items:
                active["total"] = max(1, len(items))
            self._emit({**base, "progress": {"mode": "determinate", "done": 0,
                                              "total": active.get("total", total)}})
        elif typ == "start":
            active["done"] = max(0, idx - 1)
            title = tr(str(ev.get("title") or ""))
            detail = tr("正在执行：{t}（{i}/{n}）", t=title, i=idx, n=total)
            self._emit({**base, "progress": {"mode": "determinate", "done": active["done"],
                                              "total": total}, "detail": detail})
        elif typ == "update":
            detail = str(ev.get("detail") or "").strip()
            if detail:
                self._emit({**base, "progress": {"mode": "determinate", "done": active.get("done", 0),
                                                  "total": total}, "detail": tr(detail)})
        elif typ == "result":
            active["done"] = max(active.get("done", 0), idx)
            st = str(ev.get("status") or "fail")
            title = tr(str(ev.get("title") or ""))
            actual = tr(str(ev.get("actual") or ""))
            detail = tr("{t}：{s} · {a}", t=title, s=tr(STATUS_KEYS.get(st, st)), a=actual)
            self._emit({**base, "progress": {"mode": "determinate", "done": active["done"],
                                              "total": total}, "detail": detail})

    def _on_busy(self, busy: bool) -> None:
        if not busy:
            self._maybe_finalize()
        self._emit({"type": "context"})

    def _maybe_finalize(self) -> None:
        active = self._active
        if active is None or self._outcome is None:
            return
        if bool(getattr(self._win, "busy", False)):
            return
        ev = self._outcome
        self._active = None
        self._outcome = None
        self._emit(ev)
        self._emit({"type": "context"})
