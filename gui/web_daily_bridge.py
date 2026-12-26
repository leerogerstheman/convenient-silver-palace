"""Page-scoped QWebChannel bridge for the daily tasks HTML page (daily.html).

Registered by the host as the single object ``cspDaily`` (never the
MainWindow, config or task objects).  Only the explicit @Slot methods below and
two signals are visible to the page:

    get_snapshot() -> DTO
    save_plan(plan) -> DTO                 (full canonical plan, validated)
    select_all(on: bool) -> DTO            (mirrors the native 全选/清空)
    start_run(mode: "run" | "dry") -> DTO
    request_stop() -> DTO                  (idempotent)
    clear_status() -> DTO
    get_logs(after_seq, limit) -> DTO

Signals: ``run_state(dto)`` and ``log_batch(dto)``.

Controller contract (all optional except the start methods):
  * ``cfg`` dict            – existing MainWindow.cfg; fallback config.load().
  * ``bridge.progress`` / ``bridge.busy`` – existing Qt signals; auto-connected.
  * ``request_stop(reason)`` – existing MainWindow.request_stop.
  * ``_clear_status()``     – existing native clear (called when present).
  * ``do_daily()`` / ``do_dry()`` – existing MainWindow entry points, or a
    dedicated ``daily_start(plan, dry) -> {"accepted": True} | None`` hook.
  * ``_load_daily_into_widgets()`` or ``daily_on_saved(plan)`` – optional
    post-save mirror so the native timer/widgets stay in sync with the page.
  * Log feed: call ``append_log(ts, level, msg)`` from MainWindow.on_log.

The default persistence is ``sc.config.save(controller.cfg)`` (exactly what
MainWindow._save_daily_plan does).  Tests and embedded previews can inject
``save_config=fn`` so no real user config is ever touched.  The default
fallback for a controller without ``cfg`` uses config.load(); test doubles
should therefore always provide an in-memory ``cfg``.

No Qt Widgets/WebEngine imports here, so the bridge runs in a Widgets-only
CI interpreter as well as in the WebEngine venv.
"""
from __future__ import annotations

from gui.web_backdrop import BackdropBridgeMixin

import copy
import ntpath
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from sc import i18n
from gui import web_daily_plan as dp

APP_VERSION = "v0.2 Beta"

LOG_RING_MAX = 500
LOG_BATCH_MAX = 100
LOG_MAX_CHARS = 4000
LOG_LEVELS = ("info", "ok", "warn", "err")
TERMINAL = ("ok", "skip", "warn", "mismatch", "fail", "planned")
ACTIVE_PHASES = ("starting", "running", "stopping")
COUNT_KEYS = ("ok", "skip", "warn", "mismatch", "fail", "planned")


def _is_int(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and float(value).is_integer())


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf")


def _error(code: str) -> dict:
    return {"ok": False, "error": {"code": code}}


class _DailySignalSink(QObject):
    """Private main-thread receiver for controller signals / timers.

    It is a separate QObject that is never registered with QWebChannel, so its
    slots do not appear on the page-facing ``cspDaily`` object.  Using a real
    receiver object also keeps queued delivery when the worker thread emits
    ``Bridge.progress`` / ``Bridge.busy``.
    """

    def __init__(self, bridge):
        super().__init__(bridge)
        self._bridge = bridge

    @Slot("QVariant")
    def on_progress(self, ev):
        self._bridge._on_progress_signal(ev)

    @Slot("QVariant")
    def on_busy(self, busy):
        self._bridge._on_busy_signal(busy)

    @Slot()
    def on_logs_tick(self):
        self._bridge._flush_logs()

    @Slot()
    def on_run_tick(self):
        self._bridge._flush_run_updates()


class DailyWebBridge(BackdropBridgeMixin):
    """The daily page's only business bridge (registered as ``cspDaily``).

    The shared ``cspTheme`` object sits beside it on the same channel; it can
    only read/switch the theme and never reaches daily state.
    """

    run_state = Signal("QVariant")
    log_batch = Signal("QVariant")

    def __init__(self, controller, parent=None, *, timer_ms: int = 60,
                 log_timer_ms: int = 60, save_config=None):
        super().__init__(parent)
        self._controller = controller
        self._save_config = save_config
        self._busy = bool(getattr(controller, "busy", False))
        self._run: dict | None = None
        self._last_run: dict | None = None
        self._request_seq = 0
        self._stop_sent = False
        self._run_dirty = False
        self._t0 = 0.0
        self._cfgs_cache: dict | None = None

        # ---- log ring (thread-safe producer side) ----
        self._log_lock = threading.Lock()
        self._ring: deque[tuple[int, str, str, str]] = deque(maxlen=LOG_RING_MAX)
        self._log_pending: deque[tuple[int, str, str, str]] = deque()
        self._next_seq = 1
        self._log_dropped = 0
        buf = getattr(controller, "_log_buf", None)
        if buf:
            try:
                self.seed_logs(list(buf)[-LOG_RING_MAX:])
            except Exception:
                pass
        self._log_timer = QTimer(self)
        self._log_timer.setInterval(max(10, int(log_timer_ms)))
        self._sink = _DailySignalSink(self)
        self._log_timer.timeout.connect(self._sink.on_logs_tick)
        self._log_timer.start()

        # coalesce high-frequency progress updates (latest-wins)
        self._emit_timer = QTimer(self)
        self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(max(10, int(timer_ms)))
        self._emit_timer.timeout.connect(self._sink.on_run_tick)

        # ---- controller signals (existing Bridge.progress / Bridge.busy) ----
        try:
            sigs = getattr(controller, "bridge", None)
            if sigs is not None:
                prog = getattr(sigs, "progress", None)
                if prog is not None and hasattr(prog, "connect"):
                    prog.connect(self._sink.on_progress)
                busy_sig = getattr(sigs, "busy", None)
                if busy_sig is not None and hasattr(busy_sig, "connect"):
                    busy_sig.connect(self._sink.on_busy)
        except Exception:
            pass

    # ================================================================ config access
    def _cfg(self) -> dict | None:
        cfg = getattr(self._controller, "cfg", None)
        if isinstance(cfg, dict):
            return cfg
        if self._cfgs_cache is None:
            try:
                from sc import config as config_mod
                self._cfgs_cache = config_mod.load()
            except Exception:
                return None
        return self._cfgs_cache

    def _current_plan(self) -> dict:
        return dp.plan_from_config(self._cfg() or {})

    def _persist(self, plan: dict) -> bool:
        cfg = self._cfg()
        if cfg is None:
            return False
        had_daily = "daily" in cfg
        had_gift = "gift_pref" in cfg
        old_daily = copy.deepcopy(cfg.get("daily")) if had_daily else None
        old_gift = copy.deepcopy(cfg.get("gift_pref")) if had_gift else None
        try:
            cfg["daily"] = copy.deepcopy(plan)
            cfg["gift_pref"] = copy.deepcopy(plan["gift_pref"])
        except Exception:
            return False
        try:
            if callable(self._save_config):
                self._save_config(cfg)
            else:
                hook = getattr(self._controller, "daily_save_config", None)
                if callable(hook):
                    hook(cfg)
                else:
                    from sc import config as config_mod
                    config_mod.save(cfg)
        except Exception:
            # roll back the in-memory block as well so UI and controller agree
            try:
                if had_daily:
                    cfg["daily"] = old_daily
                else:
                    cfg.pop("daily", None)
                if had_gift:
                    cfg["gift_pref"] = old_gift
                else:
                    cfg.pop("gift_pref", None)
            except Exception:
                pass
            return False
        self._sync_after_save(plan)
        return True

    def _sync_after_save(self, plan: dict) -> None:
        """Best-effort mirror into native widgets/timer; never fails a save."""
        try:
            hook = getattr(self._controller, "daily_on_saved", None)
            if callable(hook):
                hook(copy.deepcopy(plan))
                return
            native = getattr(self._controller, "_load_daily_into_widgets", None)
            if callable(native):
                native()
        except Exception:
            pass

    # ================================================================ derived views
    def _derive(self, plan: dict) -> dict:
        raw = dp.derive(plan)
        rows = []
        for r in raw.get("rows", []):
            rr = dict(r)
            rr["title"] = i18n.tr(str(rr.get("title", "")))
            rr["expected"] = i18n.tr(str(rr.get("expected", "")))
            rr["status"] = "pending"
            rr["actual"] = ""
            rr["detail"] = ""
            rows.append(rr)
        return {"items": list(raw.get("items", [])), "rows": rows,
                "stamina_stats": raw.get("stamina_stats", {})}

    def _meta(self) -> dict:
        raw = dp.catalog()
        return {
            "roles": [{"value": r, "label": i18n.tr(r)} for r in raw["roles"]],
            "categories": [
                {"value": c["value"], "label": i18n.tr(c["value"]),
                 "dungeons": [{"value": d, "label": i18n.tr(d)} for d in c["dungeons"]]}
                for c in raw["categories"]],
            "stages": list(raw["stages"]),
            "gift_modes": list(raw["gift_modes"]),
            "difficulties": list(raw["difficulties"]),
            "tiers": [{"value": t["value"], "name": t["name"], "label": i18n.tr(t["name"])}
                      for t in raw["tiers"]],
            "limits": dict(raw["limits"]),
        }

    @staticmethod
    def _recount(run: dict) -> None:
        counts = {k: 0 for k in COUNT_KEYS}
        for row in run.get("rows", []):
            st = row.get("status")
            if st in counts:
                counts[st] += 1
        run["counts"] = counts
        run["completed"] = sum(counts.values())

    def _new_run(self, plan: dict, mode: str, rid: int) -> dict:
        rows = self._derive(plan)["rows"]
        for r in rows:
            r["status"] = "pending"
            r["actual"] = ""
            r["detail"] = ""
        run = {
            "id": rid,
            "mode": mode,
            "dry": mode == "dry",
            "phase": "starting",
            "ok": None,
            "summary": None,
            "counts": {k: 0 for k in COUNT_KEYS},
            "completed": 0,
            "total": len(rows),
            "rows": rows,
            "current": None,
            "requested_at": time.strftime("%H:%M:%S"),
            "finished_at": None,
            "finished_clock": None,
            "elapsed": None,
            "report_name": None,
            "close_script": False,
        }
        self._recount(run)
        return run

    def _last_run_from(self, run: dict) -> dict:
        d = copy.deepcopy(run)
        d["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        d["finished_clock"] = time.strftime("%H:%M:%S")
        return d

    def _envelope(self) -> dict:
        return {"run": copy.deepcopy(self._run), "busy": bool(self._busy),
                "last_run": copy.deepcopy(self._last_run)}

    def _emit_now(self) -> None:
        if self._emit_timer.isActive():
            self._emit_timer.stop()
        self._run_dirty = False
        self.run_state.emit(self._envelope())

    def _flush_run_updates(self) -> None:
        if self._run_dirty:
            self._emit_now()

    def _run_active(self) -> bool:
        return self._run is not None and self._run.get("phase") in ACTIVE_PHASES

    # ================================================================ controller signal handlers
    def _on_busy_signal(self, busy) -> None:
        busy = bool(busy)
        self._busy = busy
        run = self._run
        if busy:
            if run is not None and run.get("phase") == "starting":
                run["phase"] = "running"
            self._emit_now()
            return
        # busy finished: a completed runner already emitted ``done``
        if run is not None and run.get("phase") in ACTIVE_PHASES:
            stopped = bool(self._stop_sent or run.get("phase") == "stopping")
            run["phase"] = "stopped" if stopped else "ended"
            run["ok"] = False
            for row in run.get("rows", []):
                if row.get("status") == "running":
                    row["status"] = "stopped"
            self._recount(run)
            run["elapsed"] = round(max(0.0, time.monotonic() - self._t0), 1)
            run.setdefault("finished_at", None)
            self._last_run = self._last_run_from(run)
        self._stop_sent = False
        self._emit_now()

    def _synthetic_run(self) -> dict:
        """A run started outside the page (native F5 / tray) while we listen."""
        plan = self._current_plan()
        self._request_seq += 1
        run = self._new_run(plan, "run", self._request_seq)
        run["phase"] = "running"
        self._run = run
        self._t0 = time.monotonic()
        return run

    def _on_progress_signal(self, ev) -> None:
        if not isinstance(ev, dict):
            return
        typ = ev.get("type")
        if typ not in ("plan", "start", "update", "result", "done"):
            return
        if self._run is None or self._run.get("phase") in ("finished", "stopped", "ended"):
            # ignore a late done/result that belongs to an already closed run
            if typ in ("update", "result"):
                return
            self._synthetic_run()
        run = self._run
        rows = run.get("rows", [])
        by_id = {r.get("id"): r for r in rows}
        if typ == "plan":
            self._emit_now()
            return
        if typ == "start":
            iid = str(ev.get("id") or "")
            row = by_id.get(iid)
            if row is not None:
                row["status"] = "running"
                row["actual"] = ""
                row["detail"] = ""
                run["current"] = iid
            if run.get("phase") == "starting" and not self._stop_sent:
                run["phase"] = "running"
            self._emit_now()
            return
        if typ == "update":
            iid = str(ev.get("id") or "")
            row = by_id.get(iid)
            if row is not None and row.get("status") == "running":
                row["actual"] = str(ev.get("detail", "") or "")
                run["current"] = iid
                self._run_dirty = True
                if not self._emit_timer.isActive():
                    self._emit_timer.start()
            return
        if typ == "result":
            iid = str(ev.get("id") or "")
            row = by_id.get(iid)
            if row is None:
                return
            st = str(ev.get("status") or "fail")
            if st not in TERMINAL:
                st = "fail"
            row["status"] = st
            row["actual"] = str(ev.get("actual", "") or "")
            row["detail"] = str(ev.get("detail", "") or "")
            if isinstance(ev.get("expected"), str) and ev.get("expected"):
                row["expected"] = i18n.tr(ev["expected"])
            run["current"] = iid
            self._recount(run)
            if st == "planned":
                run["mode"] = "dry"
                run["dry"] = True
            self._emit_now()
            return
        if typ == "done":
            ok = bool(ev.get("ok"))
            run["phase"] = "finished"
            run["ok"] = ok
            run["summary"] = str(ev.get("summary", "") or "")[:500]
            run["close_script"] = bool(ev.get("close_script", False))
            elapsed = ev.get("elapsed")
            if _is_number(elapsed) and float(elapsed) >= 0:
                run["elapsed"] = round(float(elapsed), 1)
            else:
                run["elapsed"] = round(max(0.0, time.monotonic() - self._t0), 1)
            # keep only the base name of a report; never expose local directories
            rp = ev.get("report_path")
            run["report_name"] = (ntpath.basename(str(rp))[:200] if isinstance(rp, str) and rp else None)
            self._recount(run)
            counts = run["counts"]
            if counts.get("planned", 0) and not any(counts.get(k, 0) for k in ("ok", "skip", "warn", "mismatch", "fail")):
                run["mode"] = "dry"
                run["dry"] = True
            run["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            run["finished_clock"] = time.strftime("%H:%M:%S")
            self._last_run = self._last_run_from(run)
            self._stop_sent = False
            self._emit_now()
            return

    # ================================================================ log ring producer side
    def seed_logs(self, rows) -> None:
        """Seed the ring from existing history without emitting live batches."""
        with self._log_lock:
            for row in rows:
                try:
                    ts, level, msg = row[0], row[1], row[2]
                except Exception:
                    continue
                self._store_log_locked(str(ts), str(level), str(msg), emit=False)

    def append_log(self, ts, level, msg) -> None:
        with self._log_lock:
            self._store_log_locked(str(ts), str(level), str(msg), emit=True)

    def _store_log_locked(self, ts: str, level: str, msg: str, *, emit: bool) -> None:
        lv = str(level or "info").lower()
        if lv not in LOG_LEVELS:
            lv = "info"
        text = str(msg if msg is not None else "")
        if len(text) > LOG_MAX_CHARS:
            text = text[:LOG_MAX_CHARS] + " …"
        rec = (self._next_seq, ts, lv, text)
        self._next_seq += 1
        if len(self._ring) == self._ring.maxlen:
            self._log_dropped += 1
        self._ring.append(rec)
        if emit:
            self._log_pending.append(rec)

    def _flush_logs(self) -> None:
        batches = []
        with self._log_lock:
            while self._log_pending:
                recs = []
                while self._log_pending and len(recs) < LOG_BATCH_MAX:
                    r = self._log_pending.popleft()
                    recs.append([r[0], r[1], r[2], r[3]])
                batches.append({"ok": True, "reset": False, "records": recs,
                                "next_seq": self._next_seq, "ring_size": len(self._ring)})
        for batch in batches:
            self.log_batch.emit(batch)

    def stop(self) -> None:
        for timer in (self._log_timer, self._emit_timer):
            try:
                timer.stop()
            except Exception:
                pass

    # ================================================================ QWebChannel slots
    @Slot(result="QVariant")
    def get_snapshot(self):
        try:
            plan = self._current_plan()
            with self._log_lock:
                log_next = self._next_seq
                log_ring = len(self._ring)
            return {
                "ok": True,
                "version": APP_VERSION,
                "language": i18n.current(),
                "busy": bool(self._busy),
                "plan": copy.deepcopy(plan),
                "derived": self._derive(plan),
                "run": copy.deepcopy(self._run),
                "last_run": copy.deepcopy(self._last_run),
                "meta": self._meta(),
                "log_next_seq": log_next,
                "log_ring_size": log_ring,
                "capabilities": ["daily.read", "daily.edit", "daily.run", "daily.dry",
                                 "daily.stop", "daily.logs"],
            }
        except Exception:
            return _error("snapshot_failed")

    @Slot("QVariant", result="QVariant")
    def save_plan(self, payload):
        if self._busy or self._run_active():
            return _error("busy")
        try:
            existing = self._current_plan()
            plan = dp.validate_plan(payload, existing_plan=existing)
        except dp.PlanValidationError as exc:
            return {"ok": False, "error": {"code": "validation_failed",
                                           "field": exc.field, "reason": exc.code}}
        except Exception:
            return _error("invalid_argument")
        if not self._persist(plan):
            return _error("save_failed")
        return {"ok": True, "plan": copy.deepcopy(plan), "derived": self._derive(plan)}

    @Slot("QVariant", result="QVariant")
    def select_all(self, on):
        if not isinstance(on, bool):
            return _error("invalid_argument")
        if self._busy or self._run_active():
            return _error("busy")
        try:
            existing = self._current_plan()
            plan = dp.select_all(existing, on)
            plan = dp.validate_plan(plan, existing_plan=existing)
        except Exception:
            return _error("invalid_argument")
        if not self._persist(plan):
            return _error("save_failed")
        return {"ok": True, "plan": copy.deepcopy(plan), "derived": self._derive(plan)}

    @Slot("QVariant", result="QVariant")
    def start_run(self, mode):
        if mode not in ("run", "dry"):
            return _error("invalid_argument")
        if self._busy or self._run_active() or bool(getattr(self._controller, "busy", False)):
            return _error("busy")
        try:
            plan = self._current_plan()
            derived = dp.derive(plan)
        except Exception:
            return _error("snapshot_failed")
        if not derived.get("items"):
            return _error("no_steps")
        hook = getattr(self._controller, "daily_start", None)
        if not callable(hook):
            hook = getattr(self._controller, "daily_run", None)
        if callable(hook):
            def fn():
                return hook(copy.deepcopy(plan), mode == "dry")
        else:
            method = getattr(self._controller, "do_dry" if mode == "dry" else "do_daily", None)
            if not callable(method):
                return _error("unsupported")
            fn = method

        self._request_seq += 1
        rid = self._request_seq
        self._run = self._new_run(plan, mode, rid)
        self._stop_sent = False
        self._t0 = time.monotonic()
        self._emit_now()
        try:
            ret = fn()
        except Exception:
            if self._run is not None and self._run.get("id") == rid:
                self._run = None
            self._emit_now()
            return _error("start_failed")
        if isinstance(ret, dict) and ret.get("ok") is False:
            if self._run is not None and self._run.get("id") == rid:
                self._run = None
            self._emit_now()
            return _error("start_failed")
        run = self._run
        accepted = (run is not None and run.get("id") == rid and
                    run.get("phase") in ("running", "stopping", "finished"))
        if isinstance(ret, dict) and ret.get("accepted") is True:
            accepted = True
        if ret is True:
            accepted = True
        if not accepted:
            if run is not None and run.get("id") == rid:
                self._run = None
            self._emit_now()
            return _error("not_started")
        return {"ok": True, "accepted": True, "request_id": rid,
                "run": copy.deepcopy(self._run), "busy": bool(self._busy),
                "last_run": copy.deepcopy(self._last_run)}

    @Slot(result="QVariant")
    def request_stop(self):
        controller_busy = bool(getattr(self._controller, "busy", False))
        if not (self._busy or controller_busy or self._run_active()):
            return _error("not_running")
        if self._stop_sent:
            return {"ok": True, "already": True, "run": copy.deepcopy(self._run),
                    "busy": bool(self._busy), "last_run": copy.deepcopy(self._last_run)}
        hook = getattr(self._controller, "daily_stop", None)
        if not callable(hook):
            hook = getattr(self._controller, "request_stop", None)
        if not callable(hook):
            return _error("unsupported")
        prev_phase = self._run.get("phase") if self._run is not None else None
        self._stop_sent = True
        if self._run_active():
            self._run["phase"] = "stopping"
        try:
            hook("停止按钮")
        except Exception:
            self._stop_sent = False
            if self._run is not None and prev_phase in ACTIVE_PHASES:
                self._run["phase"] = prev_phase
            self._emit_now()
            return _error("stop_failed")
        self._emit_now()
        return {"ok": True, "already": False, "run": copy.deepcopy(self._run),
                "busy": bool(self._busy), "last_run": copy.deepcopy(self._last_run)}

    @Slot(result="QVariant")
    def clear_status(self):
        if self._busy or self._run_active():
            return _error("busy")
        try:
            hook = getattr(self._controller, "daily_clear_status", None)
            if not callable(hook):
                hook = getattr(self._controller, "_clear_status", None)
            if callable(hook):
                hook()
        except Exception:
            return _error("clear_failed")
        self._run = None
        self._stop_sent = False
        self._emit_now()
        return {"ok": True, "run": None, "busy": bool(self._busy),
                "last_run": copy.deepcopy(self._last_run)}

    @Slot("QVariant", "QVariant", result="QVariant")
    def get_logs(self, after_seq, limit):
        if not _is_int(after_seq) or not _is_int(limit):
            return _error("invalid_argument")
        after = int(after_seq)
        cap = int(limit)
        if after < 0 or cap < 1 or cap > LOG_RING_MAX:
            return _error("invalid_argument")
        with self._log_lock:
            rows = list(self._ring)
            next_seq = self._next_seq
        picked = [[r[0], r[1], r[2], r[3]] for r in rows if r[0] > after][:cap]
        first = rows[0][0] if rows else None
        last = rows[-1][0] if rows else None
        has_more = bool(picked) and last is not None and picked[-1][0] < last
        next_after = picked[-1][0] if picked else after
        dropped_before = (first - 1 - after) if (first is not None and first > after + 1) else 0
        return {
            "ok": True,
            "records": picked,
            "next_after": next_after,
            "has_more": bool(has_more),
            "first_seq": first,
            "last_seq": last,
            "next_seq": next_seq,
            "ring_size": len(rows),
            "dropped_before_first": dropped_before,
        }
