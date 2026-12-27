"""Gather route execution engine v2.

The engine is intentionally separate from the legacy GatherCollector /
RouteRunner.  It runs a compiled schema-2 route target by target, uses an
injected IO/locator/teleporter for real or simulated play, writes every run
into a RunSession (journal/state/ocr/frames/result), and releases all owned
input in finally.

Real execution is opt-in through ``RouteEngine.from_live``.  Offline tests use
a fake IO object with the same minimal protocol.
"""
from __future__ import annotations

import math
import os
import time
import traceback
from typing import Any, Callable

from sc import route_schema
from sc import stop as _stop
from sc.input_lease import OwnedInput, sleep_interruptible
from sc.pickup_evidence import (
    ToastTracker, new_eligible_episode, parse_weak_items, weak_relevant,
)
from sc.route_session import RunSession, inspect_run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORLD_HUD_TOKENS = ("召唤马匹", "功能轮盘")
INPUT_KEYS = {
    "w", "s", "a", "d", "f", "esc", "space", "shift", "ctrl",
}
GRACE_EPS = 1e-6


def _join_texts(items) -> str:
    parts = []
    for it in items or []:
        if isinstance(it, dict):
            parts.append(str(it.get("text", "")))
        elif isinstance(it, (tuple, list)) and it:
            parts.append(str(it[0]))
        else:
            parts.append(str(it))
    return " | ".join(parts)


def is_world_hud(text: str) -> bool:
    t = text or ""
    return any(tok in t for tok in WORLD_HUD_TOKENS)


class HardAbort(Exception):
    def __init__(self, code: str, message: str = ""):
        self.code = str(code)
        self.message = str(message or "")
        super().__init__(self.code + (": " + self.message if self.message else ""))


class ResumeRejected(Exception):
    def __init__(self, reason: str, message: str = ""):
        self.reason = reason
        self.message = message
        super().__init__(reason + (": " + message if message else ""))


def _norm(v) -> float:
    return math.hypot(float(v[0]), float(v[1]))


def _unit(v):
    n = _norm(v)
    return (v[0] / n, v[1] / n) if n > 1e-9 else (0.0, 0.0)


def _rotate(v, rad: float):
    c, s = math.cos(rad), math.sin(rad)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


# --------------------------------------------------------------------------
# Real Live adapters
# --------------------------------------------------------------------------
class RealLiveIO:
    """Thin adapter around the existing sc.live.Live helper.

    New key/mouse-down calls use Game helpers (which focus the game and pass
    through w32's stop gate).  Releases deliberately call w32.key_up /
    w32.mouse_up directly: they must still work after a stop request and must
    never turn into a new input.
    """

    _virtual_clock = False

    def __init__(self, live=None):
        if live is None:
            from sc.live import Live
            live = Live()
        self.live = live

    def now(self):
        return time.monotonic() * 1000.0

    def sleep_slice(self, ms: float):
        time.sleep(max(0.0, float(ms)) / 1000.0)

    def texts(self):
        return self.live.texts()

    def frame(self):
        return self.live.frame()

    def key_down(self, key: str):
        self.live.g.key_down(key)

    def release_key(self, key: str):
        from sc import w32
        w32.key_up(key)

    def mouse_down(self, button: str):
        from sc import w32
        self.live.g.ensure_foreground()
        w32.mouse_down(button)

    def release_mouse(self, button: str):
        from sc import w32
        w32.mouse_up(button)

    def move_rel(self, dx: int, dy: int):
        from sc import w32
        self.live.g.ensure_foreground()
        w32.move_rel(dx, dy)


class LiveLocator:
    """Small-map first, big-map fallback using the already proven SIFT code."""

    def __init__(self, live, helper):
        self.live = live
        self.helper = helper

    def _big(self, debug_name=None):
        pos = self.helper._map_position(debug_name)
        if not pos:
            return None
        return {"x": float(pos["x"]), "y": float(pos["y"]), "source": "worldmap",
                "inliers": pos.get("inliers")}

    def locate(self, hint=None, fast=True, big=False):
        if big or hint is None or not fast:
            return self._big(None)
        try:
            frame = self.live.frame()
            from sc import minimap
            mm = minimap.locate(frame, (float(hint[0]), float(hint[1])))
        except Exception:  # noqa: BLE001 — fallback to the big map
            mm = None
        if mm and math.hypot(float(mm["x"]) - float(hint[0]),
                             float(mm["y"]) - float(hint[1])) <= 120.0:
            return {"x": float(mm["x"]), "y": float(mm["y"]),
                    "source": "minimap", "inliers": mm.get("inliers")}
        return self._big(None)


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------
class RouteEngine:
    def __init__(self, io, route: dict, *, need: int | None = None,
                 session_root: str | None = None, restore_dir: str | None = None,
                 assets_dir: str | None = None, locator=None, teleporter=None,
                 initial_heading=None, log=None, prefer_fast: bool = True):
        if io is None:
            raise ValueError("RouteEngine requires an IO adapter")
        self.io = io
        self.raw_route = route
        self.compiled = route_schema.compile_route(route)
        self.plan = self.compiled["route"]
        self.digest = self.compiled["digest"]
        self.source_schema = self.compiled["source_schema"]
        self.warnings = list(self.compiled["warnings"])
        self.locator = locator
        self.teleporter = teleporter
        self.prefer_fast = bool(prefer_fast)
        self.log_cb = log
        self.need_explicit = need is not None
        self.need_input = int(need) if need is not None else None
        if self.need_input is not None and self.need_input < 0:
            self.need_input = None
            self.need_explicit = False
        self.session_root = session_root or os.path.join(ROOT, "logs", "route_runs")
        self.restore_dir = restore_dir
        self._default_assets_dir = assets_dir
        self._initial_heading = None if initial_heading is None else _unit(initial_heading)
        self._stop_mod = _stop
        self.session: RunSession | None = None
        self.owned = OwnedInput(io, self._sleep, on_event=self._on_input,
                                stop_mod=self._stop_mod)
        self._w_dir = None
        self._speed = 10.0
        self._last_est = None
        self._aim_token = None
        self._tctx: dict | None = None
        self._seq_ocr = 0
        self._frame_seq = 0
        self._current_target_idx = None
        self._abort_reason = None
        self._stopped_early_reason = None
        self._resume_done: set[str] = set()
        self._results: list[dict] = []
        self._confirmed_units = 0
        self._committed_event_ids: set[str] = set()
        self._need_effective = 0
        self._expected_total = sum(int(t.get("expected_units", 0)) for t in self.plan["targets"])
        self._need_effective = self._expected_total if self.need_input is None else self.need_input
        self._target_deadline = None
        self._target_start = None
        self._assets_dir = self._resolve_assets_dir(assets_dir)

    # ------------------------------------------------------------ constructors
    @classmethod
    def from_live(cls, live, route: dict, **kwargs):
        from tasks.gather import GatherCollector
        log = kwargs.pop("log", None)
        helper = GatherCollector(live, log=log)
        io = RealLiveIO(live)
        locator = kwargs.pop("locator", None) or LiveLocator(live, helper)
        teleporter = kwargs.pop("teleporter", None)
        if teleporter is None:
            def teleporter(tp):
                return helper._teleport_pin({"pos": list(tp["pos"]),
                                             "pin": tp.get("pin_id", "")})
        return cls(io, route, locator=locator, teleporter=teleporter,
                   log=log, **kwargs)

    def _resolve_assets_dir(self, explicit):
        if explicit:
            return os.path.abspath(explicit)
        base = self.plan.get("_base_dir")
        if not base and self.plan.get("_path"):
            base = os.path.dirname(str(self.plan.get("_path")))
        if not base:
            base = os.path.join(ROOT, "routes")
        return os.path.join(base, "assets", str(self.plan.get("id", "route")))

    # ------------------------------------------------------------ logging / io
    def _log(self, msg: str) -> None:
        if self.log_cb:
            try:
                self.log_cb(str(msg))
            except Exception:  # noqa: BLE001
                pass

    def _now(self) -> float:
        return float(self.io.now())

    def _sleep(self, ms: float) -> None:
        if ms and float(ms) > 0:
            sleep_interruptible(self.io, float(ms), stop_mod=self._stop_mod, slice_ms=100.0)

    def _event(self, kind: str, /, **fields) -> None:
        if self.session is not None:
            try:
                self.session.append(kind, **fields)
            except Exception as e:  # noqa: BLE001
                self._log(f"[journal] append failed: {e}")

    def _on_input(self, kind: str, **payload) -> None:
        if kind in ("input_down", "input_up"):
            try:
                self._event(kind, t_ms=self._now(), **payload)
            except Exception:  # noqa: BLE001
                pass

    def _read_items(self):
        self._stop_mod.check()
        try:
            return list(self.io.texts() or [])
        except _stop.StopRequested:
            raise
        except Exception as e:  # noqa: BLE001
            msg = f"{type(e).__name__}: {e}"
            code = "foreground_lost" if ("前台" in msg or "foreground" in msg.lower()) else "ocr_error"
            raise HardAbort(code, msg)

    def _record_ocr(self, label: str, items, t_ms: float | None = None) -> None:
        if self.session is None:
            return
        try:
            self.session.record_ocr(label, self._seq_ocr, self._now() if t_ms is None else t_ms, items)
            self._seq_ocr += 1
        except Exception as e:  # noqa: BLE001
            self._log(f"[evidence] record_ocr failed: {e}")

    def _frame(self):
        self._stop_mod.check()
        try:
            fr = self.io.frame()
        except _stop.StopRequested:
            raise
        except Exception as e:  # noqa: BLE001
            self._event("frame_error", error=f"{type(e).__name__}: {e}")
            return None
        if fr is None:
            return None
        try:
            from sc.shots_cleanup import mask_uid, uid_mask_enabled
            if uid_mask_enabled():
                fr = mask_uid(fr)
        except Exception:  # noqa: BLE001
            pass
        return fr

    def _capture_frame(self, label: str):
        fr = self._frame()
        if fr is None or self.session is None:
            return None
        path = self.session.save_frame(label, fr)
        return path

    # ------------------------------------------------------------ passive pickup
    def _begin_target_context(self, i: int, target: dict) -> None:
        """Create target-scoped toast tracking and a pre-movement baseline.

        A new strict item×N gain episode appearing at any point after this
        baseline while the target is active is attributed to this target even
        if it appeared during move/look/wait (proximity auto-collection).
        Pre-existing toasts are in ``baseline_ids`` and never count.
        """
        pol = self.plan["policy"]
        enabled = int(target.get("expected_units", 0)) > 0
        ctx = {
            "target_index": i, "item_id": target["item_id"], "enabled": enabled,
            "tracker": ToastTracker(prefix=f"t{i:02d}", miss_gap_ms=float(pol["miss_gap_ms"])),
            "baseline_ids": set(), "auto_event": None, "auto_evidence": [],
        }
        self._tctx = ctx
        if not enabled:
            return
        for k in range(2):
            self._stop_mod.check()
            items = self._read_items()
            t = self._now()
            ctx["tracker"].observe(items, t)
            self._record_ocr(f"t{i:02d}-passive-base", items, t)
            if k == 0 and float(pol["baseline_ms"]) > 0:
                self._sleep(float(pol["baseline_ms"]))
        ctx["baseline_ids"] = set(ctx["tracker"].active_ids)
        self._event("passive_baseline", target_index=i, target_id=target["target_id"],
                    active_ids=sorted(ctx["baseline_ids"]))

    def _target_eligible_episode(self):
        ctx = self._tctx
        if not ctx or not ctx.get("enabled"):
            return None
        return new_eligible_episode(ctx["tracker"], ctx["baseline_ids"], ctx["item_id"],
                                    float(self._target_start), 0.0)

    def _note_target_auto(self, tag: str = ""):
        """After tracker.observe, latch the first new matching strict episode."""
        ctx = self._tctx
        if not ctx or not ctx.get("enabled") or ctx["auto_event"] is not None:
            return ctx.get("auto_event") if ctx else None
        ep = self._target_eligible_episode()
        if ep is not None and ep.qty > 0:
            ctx["auto_event"] = ep
            frame = self._capture_frame(
                f"t{ctx['target_index']:02d}-passive-gain")
            ctx["auto_evidence"] = [frame] if frame else []
            self._event("passive_gain_observation",
                        target_index=ctx["target_index"], target_id=None,
                        event=ep.snapshot(), evidence=frame, tag=tag)
        return ctx.get("auto_event")

    def _passive_probe(self, tag: str = ""):
        """Read OCR, feed target tracker, return latched auto event (if any)."""
        ctx = self._tctx
        if not ctx or not ctx.get("enabled"):
            return None
        self._stop_mod.check()
        items = self._read_items()
        t = self._now()
        ctx["tracker"].observe(items, t)
        self._record_ocr(f"t{ctx['target_index']:02d}-passive-{tag or 'obs'}", items, t)
        return self._note_target_auto(tag)

    def _settle_passive(self):
        """After a passive gain, keep observing (no input) until qty stabilises."""
        ctx = self._tctx
        ep = ctx.get("auto_event") if ctx else None
        if ep is None:
            return None
        pol = self.plan["policy"]
        settle_until = ep.first_seen + float(pol["event_settle_ms"])
        last_guard = self._now() + float(pol["event_settle_ms"]) + 500.0
        guard = 0
        while guard < 40:
            self._stop_mod.check()
            now = self._now()
            if ep.closed or now >= settle_until or now >= last_guard:
                break
            wait = min(float(pol["poll_ms"]), max(1.0, settle_until - now))
            self._sleep(wait)
            items = self._read_items()
            t = self._now()
            ctx["tracker"].observe(items, t)
            self._record_ocr(f"t{ctx['target_index']:02d}-passive-settle", items, t)
            guard += 1
        return ep

    def _passive_result(self, *, trigger: str = "passive_auto",
                        extra_evidence: list | None = None,
                        attempts: list | None = None) -> dict:
        ctx = self._tctx
        ep = self._settle_passive()
        qty = int(ep.qty) if ep is not None else 0
        conf = ep.qty_confidence if ep is not None else None
        evidence = []
        for p in list(ctx.get("auto_evidence") or []) + list(extra_evidence or []):
            if p and p not in evidence:
                evidence.append(p)
        atts = list(attempts or [])
        if ep is not None:
            atts.append({"n": len(atts) + 1, "method": trigger, "outcome": "picked",
                         "event_id": ep.event_id, "qty": qty, "qty_confidence": conf,
                         "input_sent": False})
            return {"ok": True, "status": "picked", "reason": None,
                    "units": qty, "qty_confidence": conf,
                    "event_ids": [ep.event_id], "attempts": atts,
                    "methods": [trigger], "trigger": trigger,
                    "evidence": evidence, "weak_examples": [], "episode": ep}
        return {"ok": False, "status": "no_gain", "reason": "unclassified",
                "units": 0, "qty_confidence": None, "event_ids": [],
                "attempts": atts, "methods": [trigger], "trigger": trigger,
                "evidence": evidence, "weak_examples": []}

    def _finalize_passive_target(self, tres: dict) -> None:
        ctx = self._tctx
        ep = self._settle_passive()
        if ep is None:
            return
        qty = int(ep.qty)
        conf = ep.qty_confidence
        tres.update(status="picked", reason=None, units_confirmed=qty,
                    qty_confidence=conf, event_ids=[ep.event_id],
                    trigger="passive_auto")
        if "passive_auto" not in tres.setdefault("methods", []):
            tres["methods"].append("passive_auto")
        for p in ctx.get("auto_evidence") or []:
            if p and p not in tres.setdefault("evidence", []):
                tres["evidence"].append(p)
        self._event("passive_target_picked", target_index=ctx["target_index"],
                    event=ep.snapshot(), method="passive_auto",
                    evidence=list(ctx.get("auto_evidence") or []))

    # ------------------------------------------------------------ session
    def _open_session(self) -> RunSession:
        if self.restore_dir:
            rdir = os.path.abspath(self.restore_dir)
            if not os.path.isdir(rdir):
                cand = os.path.join(os.path.abspath(self.session_root), str(self.restore_dir))
                if os.path.isdir(cand):
                    rdir = cand
            if not os.path.isdir(rdir):
                raise ResumeRejected("not_found", rdir)
            manifest_p = os.path.join(rdir, "manifest.json")
            state_p = os.path.join(rdir, "state.json")
            if not os.path.isfile(manifest_p) or not os.path.isfile(state_p):
                raise ResumeRejected("missing_manifest_or_state", rdir)
            try:
                import json
                with open(manifest_p, encoding="utf-8") as f:
                    manifest = json.load(f)
                with open(state_p, encoding="utf-8") as f:
                    st = json.load(f)
            except Exception as e:  # noqa: BLE001
                raise ResumeRejected("unreadable", str(e))
            if manifest.get("route_digest") != self.digest:
                raise ResumeRejected("digest_mismatch", "route executable content changed")
            if st.get("status") != "running":
                raise ResumeRejected("not_unfinished", str(st.get("status")))
            try:
                started = float(manifest.get("started_epoch") or 0.0)
            except Exception:  # noqa: BLE001
                started = 0.0
            max_age = float(self.plan["policy"].get("max_resume_age_s", 7200))
            if not started or time.time() - started > max_age:
                raise ResumeRejected("expired", f"older than {max_age:.0f}s")
            session = RunSession.attach(rdir)
            self._load_resume_state(st)
            return session
        return RunSession.create(self.session_root, self.plan, self.digest,
                                 source_schema=self.source_schema)

    def _load_resume_state(self, st: dict) -> None:
        # ``run`` pre-creates blank results before opening the session; resume
        # replaces that list with the snapshot's target records.
        self._results = []
        self._resume_done = set()
        self._confirmed_units = 0
        self._committed_event_ids = set()
        if not self.need_explicit and st.get("need") is not None:
            try:
                self._need_effective = max(0, int(st["need"]))
            except Exception:  # noqa: BLE001
                pass
        saved = st.get("targets") or {}
        for i, t in enumerate(self.plan["targets"]):
            tid = t["target_id"]
            base = self._base_target_result(i, t)
            info = saved.get(tid) if isinstance(saved, dict) else None
            if isinstance(info, dict):
                if info.get("status") == "picked":
                    base.update({k: info.get(k, base.get(k)) for k in
                                 ("status", "reason", "units_confirmed", "qty_confidence",
                                  "event_ids", "attempts", "methods", "evidence", "steps")})
                    base["target_id"] = tid
                    base["item_id"] = t["item_id"]
                    base["expected_units"] = t["expected_units"]
                    base["_resumed"] = True
                    self._resume_done.add(tid)
                    self._confirmed_units += int(base.get("units_confirmed") or 0)
                    for eid in base.get("event_ids") or []:
                        self._committed_event_ids.add(str(eid))
            self._results.append(base)
        # Be robust to hand-edited snapshots: count only states that are picked.
        self._event_log_resume = True

    def _write_state(self, status: str, current_idx: int | None = None) -> None:
        if self.session is None:
            return
        targets = {}
        for tr in self._results:
            targets[tr["target_id"]] = {
                "status": tr.get("status"), "reason": tr.get("reason"),
                "units_confirmed": tr.get("units_confirmed", 0),
                "qty_confidence": tr.get("qty_confidence"),
                "event_ids": list(tr.get("event_ids") or []),
                "attempts": tr.get("attempts", 0),
                "methods": list(tr.get("methods") or []),
                "evidence": list(tr.get("evidence") or []),
                "steps": tr.get("steps") or [],
            }
        state = {
            "run_id": self.session.run_id, "route_id": self.plan.get("id"),
            "route_digest": self.digest, "status": status,
            "current_target_index": current_idx,
            "confirmed_units": self._confirmed_units,
            "committed_event_ids": sorted(self._committed_event_ids),
            "need": self._need_effective, "expected_units": self._expected_total,
            "targets": targets,
        }
        try:
            self.session.write_state(state)
        except Exception as e:  # noqa: BLE001
            self._log(f"[state] write failed: {e}")

    # ------------------------------------------------------------ result shape
    def _base_target_result(self, i: int, t: dict) -> dict:
        return {
            "index": i, "target_id": t["target_id"], "item_id": t["item_id"],
            "expected_units": int(t.get("expected_units", 0)),
            "status": "pending", "reason": None, "units_confirmed": 0,
            "qty_confidence": None, "event_ids": [], "attempts": 0,
            "methods": [], "trigger": None, "evidence": [], "steps": [], "elapsed_s": 0.0,
        }

    def _base_result(self) -> dict:
        return {
            "ok": False, "id": self.plan.get("id"), "route_name": self.plan.get("name"),
            "schema_version": 2, "schema_used": "2-compiled" if self.source_schema == 1 else "2",
            "status": "failed", "reason": None, "error": None,
            "collected": 0, "need": self._need_effective, "expected": self._expected_total,
            "picked": [], "missed": [], "failed": [],
            "waypoints_reached": 0, "waypoints_total": len(self.plan["targets"]),
            "start": None, "vel": None, "elapsed": 0.0, "run_id": None,
            "evidence_dir": None, "route_digest": self.digest, "resumed": bool(self.restore_dir),
            "targets": [], "warnings": list(self.warnings),
            "held_inputs_released": False, "release_errors": [],
            "units": {"confirmed": 0, "expected": self._expected_total,
                      "need": self._need_effective},
        }

    def _safe_world(self, max_tries: int = 2, *, allow_esc: bool = True) -> bool:
        for i in range(max_tries + 1):
            self._stop_mod.check()
            items = self._read_items()
            if is_world_hud(_join_texts(items)):
                return True
            if i < max_tries and allow_esc:
                self.owned.tap("esc", 60)
                self._sleep(400)
            else:
                break
        return False

    # ------------------------------------------------------------ locate
    def _locate(self, hint=None, *, big: bool = False, fast: bool = True):
        if self.locator is None:
            raise HardAbort("locator_unavailable", "no locator injected for this engine")
        h = None
        if hint is not None:
            h = (float(hint[0]), float(hint[1]))
        try:
            res = self.locator.locate(hint=h, fast=bool(fast and not big), big=bool(big))
        except _stop.StopRequested:
            raise
        except Exception as e:  # noqa: BLE001
            self._event("locate_error", error=f"{type(e).__name__}: {e}", big=bool(big))
            res = None
        if not res:
            self._event("position_failed", big=bool(big), hint=list(h) if h else None)
            return None
        try:
            x = float(res["x"]); y = float(res["y"])
        except Exception:  # noqa: BLE001
            return None
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        est = {"x": x, "y": y, "source": str(res.get("source", "unknown")),
               "inliers": res.get("inliers")}
        self._event("position", x=round(x, 3), y=round(y, 3), source=est["source"],
                    inliers=est["inliers"], big=bool(big))
        return est

    def _locate_required_big(self, hint=None):
        """Big-map locate with retries; raises HardAbort if unavailable."""
        last_err = None
        for attempt in range(2):
            if attempt:
                self._sleep(300)
            est = self._locate(hint=hint, big=True, fast=False)
            if est:
                self._last_est = est
                return est
        raise HardAbort("localization_lost", last_err or "world map localization failed")

    # ------------------------------------------------------------ heading
    def _ensure_heading(self) -> None:
        if self._w_dir is not None:
            return
        if self._initial_heading is not None and _norm(self._initial_heading) > 0.5:
            self._w_dir = self._initial_heading
            self._event("heading_initial", method="injected", vector=list(self._w_dir))
            return
        p0 = self._last_est
        if p0 is None:
            p0 = self._locate(hint=None, big=True, fast=False)
            if p0 is None:
                raise HardAbort("facing_uncalibrated", "initial big-map localization failed")
            self._last_est = p0
        conv = {
            "w": lambda x, y: (x, y),
            "s": lambda x, y: (-x, -y),
            "a": lambda x, y: (-y, x),
            "d": lambda x, y: (y, -x),
        }
        for key in ("w", "s", "a", "d"):
            self._stop_mod.check()
            before = p0
            self._event("calibration_start", key=key, from_xy=[before["x"], before["y"]])
            self.owned.tap(key, 1000.0)
            self._sleep(150)
            after = self._locate(hint=(before["x"], before["y"]), big=True, fast=False)
            if after is None:
                p0 = before
                continue
            vx, vy = after["x"] - before["x"], after["y"] - before["y"]
            speed = math.hypot(vx, vy)
            self._last_est = after
            if speed < 3.0 or speed > 25.0:
                self._event("calibration_invalid", key=key, speed=round(speed, 2),
                            to_xy=[after["x"], after["y"]])
                p0 = after
                continue
            fx, fy = conv[key](vx / speed, vy / speed)
            self._w_dir = (float(fx), float(fy))
            # The one-second calibration already measures the walking speed.
            # Starting at the old 10 u/s default made the first pulses too
            # short and let the EMA decay from an under-estimated speed.
            self._speed = float(speed)
            self._event("heading_initial", method=key, vector=[self._w_dir[0], self._w_dir[1]],
                        from_xy=[before["x"], before["y"]], to_xy=[after["x"], after["y"]],
                        speed=round(speed, 2))
            return
        raise HardAbort("facing_uncalibrated", "W/S/A/D 1s calibration gave no 3–25 unit displacement")

    def _update_heading(self, desired, actual, moved: float, duration_s: float,
                        *, planned_distance: float | None = None) -> None:
        if self._w_dir is None or moved < 2.0 or duration_s <= 0:
            return
        dn, an = _norm(desired), _norm(actual)
        if dn < 1e-6 or an < 1e-6:
            return
        cosang = max(-1.0, min(1.0, (desired[0] * actual[0] + desired[1] * actual[1]) / (dn * an)))
        if cosang < math.cos(math.radians(45.0)):
            return
        cross = desired[0] * actual[1] - desired[1] * actual[0]
        ang = math.atan2(cross, desired[0] * actual[0] + desired[1] * actual[1])
        ang = max(-math.radians(20.0), min(math.radians(20.0), ang * 0.45))
        if abs(ang) < 1e-5:
            return
        self._w_dir = _unit(_rotate(self._w_dir, ang))
        self._event("heading_update", angle_deg=round(math.degrees(ang), 2),
                    vector=[round(self._w_dir[0], 4), round(self._w_dir[1], 4)])
        # A pulse may hold two directions sequentially (e.g. W then D).
        # ``moved / sum(hold)`` is then a net-displacement/sum-of-leg-times
        # ratio, not speed: it shrinks every pulse and makes the controller
        # take progressively shorter steps until it rubs against a wall.
        # Compare actual net motion to the distance the plan predicted at the
        # current speed instead.  If they agree, speed stays where the
        # one-second calibration put it; if terrain slows/speeds movement,
        # adapt proportionally and clamp to the physically observed range.
        if planned_distance is not None and float(planned_distance) > 0.25:
            measured_speed = self._speed * moved / float(planned_distance)
        else:
            measured_speed = moved / duration_s
        if 2.0 <= measured_speed <= 30.0:
            self._speed = 0.6 * self._speed + 0.4 * measured_speed

    def _plan_pulse(self, dx: float, dy: float, dist: float, tol: float,
                    max_pulse_sec: float) -> dict:
        fx, fy = self._w_dir
        lx, ly = (fy, -fx)
        speed = max(2.0, min(30.0, self._speed))
        max_len = speed * max_pulse_sec
        target_len = min(max(0.0, dist - 0.35 * tol), dist * 0.8, max_len)
        if target_len <= 0.02:
            return {"keys": [], "planned_distance": 0.0, "w_key": "w", "a_key": "a",
                    "w_sec": 0.0, "a_sec": 0.0}
        ux, uy = dx / dist, dy / dist
        a = target_len * (ux * fx + uy * fy) / speed
        b = target_len * (ux * lx + uy * ly) / speed
        scale = min(1.0, max_pulse_sec / max(abs(a), abs(b), 1e-9))
        a *= scale
        b *= scale
        keys = []
        # Do not drop a small lateral correction.  At a long straight path
        # near-parallel to the heading, a few degrees of error per pulse
        # integrate into hugging one side of the street.  On 2026-12-28 the
        # live route reached (1949,3613) this way and the dropped 25-30 ms
        # strafe input let it walk into a wall.  Real held-key resolution is
        # milliseconds, so keep even small corrections above 18 ms.
        min_steer_s = 0.018
        if abs(a) >= min_steer_s:
            keys.append(("w" if a >= 0 else "s", abs(a) * 1000.0))
        if abs(b) >= min_steer_s:
            keys.append(("a" if b >= 0 else "d", abs(b) * 1000.0))
        if not keys:
            return {"keys": [], "planned_distance": 0.0, "w_key": "w", "a_key": "a",
                    "w_sec": 0.0, "a_sec": 0.0}
        aw = a if abs(a) >= min_steer_s else 0.0
        bw = b if abs(b) >= min_steer_s else 0.0
        planned_vec = ((fx * aw + lx * bw) * speed, (fy * aw + ly * bw) * speed)
        return {"keys": keys, "planned_distance": math.hypot(*planned_vec),
                "planned_vec": planned_vec, "w_key": "w" if aw >= 0 else "s",
                "a_key": "a" if bw >= 0 else "d", "w_sec": abs(aw), "a_sec": abs(bw)}

    # ------------------------------------------------------------ move
    def _move_step(self, target: dict, step: dict, target_index: int, step_index: int,
                   *, check_gap: bool) -> dict:
        pol = self.plan["policy"]
        to = step["to"]; tx, ty = float(to[0]), float(to[1])
        tol = float(step["tol"])
        now = self._now()
        deadline = min(float(self._target_deadline),
                       now + (float(step.get("max_sec", 1e9)) * 1000.0))
        max_pulses = int(step.get("max_pulses", pol["max_pulses"]))
        hint = (self._last_est["x"], self._last_est["y"]) if self._last_est else None
        est = None
        within = 0
        small = 0
        recon = False
        loc_fail = 0
        pulses = 0
        first_valid = True
        while True:
            self._stop_mod.check()
            # Proximity auto-collection: watch new strict gain toasts while
            # walking.  If one appears, stop walking immediately and let the
            # target finish as a passive pickup (no F/mouse is sent).
            if self._passive_probe("move") is not None:
                return {"ok": True, "auto": True, "reason": "passive_pickup",
                        "pulses": pulses, "position": [est["x"], est["y"]] if est else None}
            est = self._locate(hint=hint, big=False, fast=bool(self.prefer_fast))
            if est is None:
                loc_fail += 1
                if loc_fail > int(pol["locate_retries"]):
                    raise HardAbort("localization_lost", "minimap and world map both failed")
                self._sleep(250)
                continue
            loc_fail = 0
            self._last_est = est
            hint = (est["x"], est["y"])
            dx, dy = tx - est["x"], ty - est["y"]
            dist = math.hypot(dx, dy)
            if first_valid:
                first_valid = False
                if check_gap and dist > float(pol["max_resume_gap"]):
                    return {"ok": False, "reason": "path_gap", "distance": round(dist, 3),
                            "position": [est["x"], est["y"]], "pulses": pulses}
            if dist <= tol:
                within += 1
                if within >= 2:
                    return {"ok": True, "reason": None, "distance": round(dist, 3),
                            "position": [est["x"], est["y"]], "pulses": pulses}
                self._sleep(80)
                continue
            within = 0
            if self._now() > deadline:
                return {"ok": False, "reason": "budget", "distance": round(dist, 3),
                        "position": [est["x"], est["y"]], "pulses": pulses}
            if pulses >= max_pulses:
                return {"ok": False, "reason": "step_limit", "distance": round(dist, 3),
                        "position": [est["x"], est["y"]], "pulses": pulses}
            max_sec = max(0.06, min(float(pol["max_pulse_ms"]) / 1000.0,
                                    max(0.06, (deadline - self._now()) / 1000.0)))
            plan = self._plan_pulse(dx, dy, dist, tol, max_sec)
            keys = plan["keys"]
            pulses += 1
            if not keys:
                small += 1
                if small >= 2:
                    if not recon:
                        recon = True
                        big_est = self._locate(hint=hint, big=True, fast=False)
                        if big_est is None:
                            raise HardAbort("localization_lost", "big-map reconfirm failed")
                        self._last_est = big_est; hint = (big_est["x"], big_est["y"])
                        small = 0
                        self._event("move_reconfirm", target_index=target_index,
                                    x=round(big_est["x"], 3), y=round(big_est["y"], 3))
                        continue
                    return {"ok": False, "reason": "blocked", "distance": round(dist, 3),
                            "position": [est["x"], est["y"]], "pulses": pulses}
                self._sleep(80)
                continue
            for ki, (key, ms) in enumerate(keys):
                self.owned.tap(key, ms)
                if ki + 1 < len(keys):
                    self._sleep(float(pol["key_interval_ms"]))
            total_hold = sum(ms for _k, ms in keys)
            self._sleep(float(pol["move_settle_ms"]))
            est2 = self._locate(hint=hint, big=False, fast=bool(self.prefer_fast))
            if est2 is None:
                loc_fail += 1
                if loc_fail > int(pol["locate_retries"]):
                    raise HardAbort("localization_lost", "post-pulse localization failed")
                self._sleep(150)
                continue
            self._last_est = est2
            moved = math.hypot(est2["x"] - est["x"], est2["y"] - est["y"])
            expected = float(plan.get("planned_distance") or 0.0)
            # Compare what the issued keys were predicted to produce (at the
            # current heading estimate) with what they actually produced.  The
            # remaining vector to the waypoint is a control target, not a
            # measurement of W/A/S/D geometry: using it here feeds steering
            # residual back into heading and makes diagonal pulses drift.
            planned_vec = plan.get("planned_vec") or (dx, dy)
            self._update_heading(planned_vec, (est2["x"] - est["x"], est2["y"] - est["y"]),
                                 moved, total_hold / 1000.0,
                                 planned_distance=plan.get("planned_distance"))
            hint = (est2["x"], est2["y"])
            ndist = math.hypot(tx - est2["x"], ty - est2["y"])
            self._event("move_pulse", target_index=target_index, step_index=step_index,
                        keys=[k for k, _ in keys], hold_ms=[round(ms, 1) for _, ms in keys],
                        from_xy=[round(est["x"], 3), round(est["y"], 3)],
                        to_xy=[round(est2["x"], 3), round(est2["y"], 3)],
                        moved=round(moved, 3), planned=round(expected, 3),
                        distance=round(ndist, 3), source=est2.get("source"),
                        inliers=est2.get("inliers"))
            if ndist <= tol:
                within = 1
                self._sleep(60)
                continue
            if moved < max(0.5, 0.3 * expected):
                small += 1
                if small >= 2:
                    if not recon:
                        recon = True
                        small = 0
                        big_est = self._locate(hint=hint, big=True, fast=False)
                        if big_est is None:
                            loc_fail += 1
                            if loc_fail > int(pol["locate_retries"]):
                                raise HardAbort("localization_lost", "big-map reconfirm failed")
                            continue
                        self._last_est = big_est; hint = (big_est["x"], big_est["y"])
                        self._event("move_reconfirm", target_index=target_index,
                                    x=round(big_est["x"], 3), y=round(big_est["y"], 3))
                        continue
                    return {"ok": False, "reason": "blocked", "distance": round(ndist, 3),
                            "position": [est2["x"], est2["y"]], "pulses": pulses}
            else:
                small = 0

    # ------------------------------------------------------------ look
    def _match_anchor(self, frame, template_path: str):
        try:
            import cv2
            tpl = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
            if tpl is None or frame is None:
                return None
            fr = frame if len(frame.shape) == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if tpl.shape[0] > fr.shape[0] or tpl.shape[1] > fr.shape[1]:
                return 0.0
            res = cv2.matchTemplate(fr, tpl, cv2.TM_CCOEFF_NORMED)
            _minv, maxv, _minl, _maxl = cv2.minMaxLoc(res)
            try:
                v = float(maxv)
            except Exception:  # noqa: BLE001
                return 0.0
            return v if math.isfinite(v) else 0.0
        except Exception:  # noqa: BLE001
            return None

    def _look_step(self, target: dict, step: dict, target_index: int, step_index: int) -> dict:
        if not self._safe_world(2, allow_esc=True):
            return {"ok": False, "status": "ui_blocked", "reason": "ineligible_ui", "evidence": []}
        if self._passive_probe("look-pre") is not None:
            return {"ok": True, "auto": True, "status": "interrupted",
                    "reason": "passive_pickup", "aim_verified": False, "evidence": []}
        dx, dy = int(step.get("dx", 0)), int(step.get("dy", 0))
        if dx or dy:
            self.owned.move_rel(dx, dy)
        self._sleep(float(step.get("settle_ms", 300)))
        if self._passive_probe("look") is not None:
            return {"ok": True, "auto": True, "status": "interrupted",
                    "reason": "passive_pickup", "aim_verified": False, "evidence": []}
        anchor = step.get("anchor")
        if not anchor:
            return {"ok": True, "status": "observed", "reason": "no_anchor",
                    "aim_verified": False, "experimental": True, "evidence": []}
        path = os.path.join(self._assets_dir, str(anchor) + ".png")
        if not os.path.isfile(path):
            return {"ok": False, "status": "aim_unverified", "reason": "anchor_missing",
                    "aim_verified": False, "anchor": anchor, "evidence": []}
        best = None
        ev_path = None
        tries = 1 + int(step.get("retries", 0))
        for k in range(tries):
            if k:
                self._sleep(150)
            frame = self._frame()
            if ev_path is None and frame is not None and self.session is not None:
                ev_path = self.session.save_frame(f"t{target_index:02d}-s{step_index:02d}-look-{k}", frame)
            if frame is None:
                continue
            score = self._match_anchor(frame, path)
            if score is None:
                return {"ok": False, "status": "aim_unverified", "reason": "anchor_unreadable",
                        "aim_verified": False, "anchor": anchor, "evidence": [ev_path] if ev_path else []}
            best = score if best is None else max(best, score)
            if score >= float(step.get("min_score", 0.8)):
                self._event("look_result", target_index=target_index, step_index=step_index,
                            anchor=anchor, score=round(score, 4), matched=True,
                            evidence=ev_path)
                return {"ok": True, "status": "ok", "reason": None, "aim_verified": True,
                        "anchor": anchor, "score": round(score, 4),
                        "evidence": [ev_path] if ev_path else []}
        self._event("look_result", target_index=target_index, step_index=step_index,
                    anchor=anchor, score=round(best, 4) if best is not None else None,
                    matched=False, evidence=ev_path)
        return {"ok": False, "status": "aim_unverified", "reason": "anchor_mismatch",
                "aim_verified": False, "anchor": anchor,
                "score": round(best, 4) if best is not None else None,
                "evidence": [ev_path] if ev_path else []}

    # ------------------------------------------------------------ raw key
    def _raw_key_step(self, target: dict, step: dict, target_index: int, step_index: int) -> dict:
        if not self._safe_world(2, allow_esc=True):
            return {"ok": False, "status": "ui_blocked", "reason": "ineligible_ui", "evidence": []}
        if self._passive_probe("raw-pre") is not None:
            return {"ok": True, "auto": True, "status": "interrupted",
                    "reason": "passive_pickup", "evidence": []}
        key = str(step["key"]).lower()
        hold = int(step["hold_ms"])
        self._event("raw_key_start", target_index=target_index, step_index=step_index,
                    key=key, hold_ms=hold)
        self.owned.tap(key, float(hold))
        released_t = self._now()
        post_wait = int(step.get("wait_ms", 0)) + int(step.get("settle_ms", 200))
        if post_wait:
            self._sleep(post_wait)
        label = f"t{target_index:02d}-s{step_index:02d}-raw-{key}"
        # Evidence is captured strictly after key_up (OwnedInput.tap releases in finally).
        items = self._read_items()
        self._record_ocr(label, items)
        if self._tctx is not None and self._tctx.get("enabled"):
            self._tctx["tracker"].observe(items, self._now())
            self._note_target_auto("raw-" + key)
        ev = self._capture_frame(label)
        rec = {"ok": True, "status": "ok", "reason": None, "key": key,
               "hold_ms": hold, "released_t_ms": round(released_t, 1),
               "evidence_done_t_ms": round(self._now(), 1),
               "evidence_frame": ev, "evidence": [ev] if ev else [],
               "post_release_ocr_recorded": True,
               "auto": bool(self._tctx and self._tctx.get("auto_event") is not None)}
        self._event("raw_key_done", target_index=target_index, step_index=step_index,
                    key=key, hold_ms=hold, released_t_ms=released_t, evidence=ev)
        return rec

    # ------------------------------------------------------------ pickup
    def _pickup_step(self, target: dict, step: dict, target_index: int, step_index: int) -> dict:
        pol = self.plan["policy"]
        method = step.get("method", "interact")
        item = step.get("item_id") or target["item_id"]
        max_attempts = int(step["attempts"])
        wait_ms = int(step["wait_ms"])
        label = f"t{target_index:02d}-s{step_index:02d}"
        # One tracker per target so target-wide passive probes and an explicit
        # input window share baseline/episode IDs (never double-count).
        tracker = None
        if self._tctx is not None:
            tracker = self._tctx.get("tracker")
        if tracker is None:
            tracker = ToastTracker(prefix=f"t{target_index:02d}",
                                   miss_gap_ms=float(pol["miss_gap_ms"]))
        attempts = []
        weak_seen = False
        weak_examples = []
        evidence = []
        deadline = float(self._target_deadline)
        ocr_seq = 0

        def read_frame(attempt: int, tag: str = ""):
            nonlocal ocr_seq
            items = self._read_items()
            t = self._now()
            tracker.observe(items, t)
            if self.session is not None:
                self.session.record_ocr(f"{label}-a{attempt}", ocr_seq, t, items)
                ocr_seq += 1
            return items, t

        result = {"ok": False, "status": "no_gain", "reason": "unclassified",
                  "units": 0, "qty_confidence": None, "event_ids": [],
                  "attempts": attempts, "methods": [method], "evidence": evidence,
                  "weak_examples": weak_examples, "trigger": method}
        if method == "proximity":
            # Zero-input collection: some materials (new live/video evidence:
            # Golden Mistletoe flowerbeds) are collected simply by walking
            # into range.  Never send F/mouse/ESC here; only wait and poll.
            if self._tctx is not None and self._tctx.get("auto_event") is not None:
                return self._passive_result(trigger="proximity", attempts=attempts)
            wait_deadline = min(self._now() + wait_ms, deadline)
            next_poll = self._now() + min(120.0, float(wait_ms))
            while self._now() < wait_deadline:
                self._stop_mod.check()
                now = self._now()
                if now < next_poll:
                    self._sleep(min(next_poll - now, max(1.0, wait_deadline - now)))
                if self._now() >= wait_deadline:
                    break
                if self._passive_probe("proximity") is not None:
                    break
                next_poll = self._now() + float(pol["poll_ms"])
            if self._tctx is not None and self._tctx.get("auto_event") is not None:
                return self._passive_result(trigger="proximity", attempts=attempts)
            attempts.append({"n": 1, "method": "proximity", "outcome": "no_gain",
                             "qty": 0, "input_sent": False})
            result.update(reason="proximity_timeout")
            return result
        if method == "hold_left" and not self._aim_token:
            result.update(status="aim_unverified", reason="aim_unverified")
            return result
        for attempt in range(1, max_attempts + 1):
            if self._now() > deadline:
                result["reason"] = "target_timeout"
                break
            if not self._safe_world(2, allow_esc=True):
                result.update(status="ui_blocked", reason="ineligible_ui")
                return result
            if self._passive_probe(f"pickup-a{attempt}-pre") is not None:
                return self._passive_result(trigger="passive_auto",
                                            extra_evidence=evidence, attempts=attempts)
            ev_base = None
            # Baseline: two OCR frames separated by baseline_ms.  Existing
            # (old) toasts become pre-existing episodes and never qualify.
            items1, t1 = read_frame(attempt)
            if self._note_target_auto("pickup-baseline") is not None:
                return self._passive_result(trigger="passive_auto",
                                            extra_evidence=evidence, attempts=attempts)
            ev_base = self._capture_frame(f"{label}-a{attempt}-baseline")
            if ev_base:
                evidence.append(ev_base)
            self._sleep(float(pol["baseline_ms"]))
            items2, t2 = read_frame(attempt)
            if self._note_target_auto("pickup-baseline-2") is not None:
                return self._passive_result(trigger="passive_auto",
                                            extra_evidence=evidence, attempts=attempts)
            baseline_ids = set(tracker.active_ids)
            baseline_weak = {w.raw for w in parse_weak_items(items2)}
            t_input0 = None
            detected = None
            detected_frame = None
            weak_this = False
            if method == "interact":
                t_input0 = self._now()
                self.owned.tap("f", 60.0)
            elif method == "grab_left":
                # HUD names left mouse "抓取".  A normal grab/click needs no
                # image anchor: aim is judged by the game, never by us.  We
                # record the input and accept only a new strict item×N toast;
                # a hit on scenery/water-platform with no plant gain stays
                # no_gain.  Keep observing while a longer press is HELD:
                # live evidence showed the pickup banner may appear during
                # the press, and waiting until after release can miss it.
                t_input0 = self._now()
                hold_ms = float(step.get("hold_ms", 120))
                self.owned.mouse_down("left")
                try:
                    hold_end = t_input0 + hold_ms
                    next_hold_poll = self._now() + 120.0
                    while self._now() < hold_end:
                        if self._now() < next_hold_poll:
                            self._sleep(next_hold_poll - self._now())
                        if self._now() >= hold_end:
                            break
                        items_h, t_h = read_frame(attempt)
                        ep_h = new_eligible_episode(tracker, baseline_ids, item, t_input0,
                                                    float(pol["clock_grace_ms"]))
                        if ep_h is not None and ep_h.event_id not in self._committed_event_ids:
                            detected = ep_h
                            detected_frame = self._capture_frame(
                                f"{label}-a{attempt}-gain-held")
                            if detected_frame:
                                evidence.append(detected_frame)
                            self._event("gain_observation", target_index=target_index,
                                        attempt=attempt, event=ep_h.snapshot(), phase="during_hold",
                                        evidence=detected_frame)
                            break
                        next_hold_poll = self._now() + float(pol["poll_ms"])
                finally:
                    self.owned.mouse_up("left")
            else:
                # Re-check the aim token immediately before mouse down.
                if not self._aim_token:
                    result.update(status="aim_unverified", reason="aim_unverified")
                    return result
                t_input0 = self._now()
                self.owned.mouse_hold("left", float(step.get("hold_ms", pol["hold_ms"])))
            release_t = self._now()
            self._event("pickup_input", target_index=target_index, step_index=step_index,
                        attempt=attempt, method=method, item_id=item,
                        baseline_ids=sorted(baseline_ids), input_t_ms=t_input0,
                        release_t_ms=release_t, baseline_frame=ev_base)
            window_end = release_t + wait_ms
            next_poll = release_t + 120.0
            while True:
                now = self._now()
                if detected is None:
                    if now >= window_end or now > deadline:
                        break
                else:
                    if detected.closed:
                        break
                    if now >= detected.first_seen + float(pol["event_settle_ms"]):
                        break
                if now < next_poll:
                    self._sleep(next_poll - now)
                items, t = read_frame(attempt)
                if detected is None:
                    ep = new_eligible_episode(tracker, baseline_ids, item, t_input0,
                                              float(pol["clock_grace_ms"]))
                    if ep is not None and ep.event_id not in self._committed_event_ids:
                        detected = ep
                        detected_frame = self._capture_frame(f"{label}-a{attempt}-gain")
                        if detected_frame:
                            evidence.append(detected_frame)
                        self._event("gain_observation", target_index=target_index,
                                    attempt=attempt, event=ep.snapshot(),
                                    evidence=detected_frame)
                    if method == "hold_left":
                        for w in parse_weak_items(items):
                            if weak_relevant(w, item) and w.raw not in baseline_weak:
                                if not weak_this:
                                    weak_this = True
                                    weak_seen = True
                                    weak_examples.append({"raw": w.raw, "kind": w.kind,
                                                          "item_id": w.item_id,
                                                          "t_ms": t, "attempt": attempt})
                                    wf = self._capture_frame(f"{label}-a{attempt}-weak")
                                    if wf:
                                        evidence.append(wf)
                                    self._event("weak_observation", target_index=target_index,
                                                attempt=attempt, raw=w.raw,
                                                kind=w.kind, evidence=wf)
                                break
                next_poll = self._now() + float(pol["poll_ms"])
                if detected is not None and detected.closed:
                    break
            end_t = self._now()
            if detected is not None:
                qty = int(detected.qty)
                conf = detected.qty_confidence
                if qty <= 0:
                    detected = None
                else:
                    if detected.event_id not in self._committed_event_ids:
                        self._committed_event_ids.add(detected.event_id)
                    attempts.append({"n": attempt, "method": method, "outcome": "picked",
                                     "event_id": detected.event_id, "qty": qty,
                                     "qty_confidence": conf, "input_t_ms": t_input0,
                                     "release_t_ms": release_t, "end_t_ms": end_t,
                                     "evidence": [detected_frame] if detected_frame else []})
                    result.update(ok=True, status="picked", reason=None, units=qty,
                                  qty_confidence=conf, event_ids=[detected.event_id],
                                  episode=detected, trigger=method)
                    return result
            attempts.append({"n": attempt, "method": method,
                             "outcome": "weak" if weak_this else "no_gain",
                             "qty": 0, "input_t_ms": t_input0, "release_t_ms": release_t,
                             "end_t_ms": end_t})
            if weak_seen:
                break
            if attempt < max_attempts:
                self._sleep(max(200.0, float(pol["key_interval_ms"])))
        if weak_seen:
            result.update(status="inconclusive", reason="completion_text_unverified")
        else:
            result.update(status="no_gain", reason="unclassified")
        return result

    def _wait_with_probe(self, ms: float, tag: str = "wait") -> bool:
        """Interruptible wait that polls passive gain toasts; returns auto flag."""
        ctx = self._tctx
        if not ctx or not ctx.get("enabled"):
            self._sleep(float(ms))
            return False
        end = self._now() + float(ms)
        poll = float(self.plan["policy"]["poll_ms"])
        while self._now() < end:
            self._stop_mod.check()
            self._sleep(min(poll, max(1.0, end - self._now())))
            if self._passive_probe(tag) is not None:
                return True
        return ctx.get("auto_event") is not None

    # ------------------------------------------------------------ target loop
    def _run_target(self, i: int, target: dict) -> dict:
        tres = self._base_target_result(i, target)
        self._aim_token = None
        tstart = self._now()
        self._target_start = tstart
        self._target_deadline = tstart + float(self.plan["policy"]["target_timeout_ms"])
        self._begin_target_context(i, target)
        move_started = False
        for si, step in enumerate(target["steps"]):
            op = step["op"]
            if self._now() > self._target_deadline:
                tres.update(status="not_reached", reason="target_timeout")
                break
            rec: dict[str, Any] = {"index": si, "op": op}
            # Passive proximity pickup is monitored across every gather target
            # step.  A new strict gain for the target item before the next
            # input means the game already collected it; do not send that input.
            if self._passive_probe("pre-" + op) is not None:
                rec.update(status="interrupted", reason="passive_pickup",
                           before_input=True)
                tres["steps"].append(rec)
                self._finalize_passive_target(tres)
                break
            if op == "move":
                r = self._move_step(target, step, i, si, check_gap=not move_started)
                move_started = True
                if r.get("auto"):
                    rec.update(status="interrupted", reason="passive_pickup",
                               result={k: v for k, v in r.items() if k not in ("ok", "auto")})
                    tres["steps"].append(rec)
                    self._finalize_passive_target(tres)
                    break
                rec.update(status="ok" if r["ok"] else "not_reached",
                           reason=r.get("reason"), result={k: v for k, v in r.items()
                                                          if k not in ("ok", "reason")})
                if r.get("position"):
                    rec["position"] = r["position"]
                tres["steps"].append(rec)
                if not r["ok"]:
                    tres.update(status="not_reached", reason=r.get("reason") or "blocked")
                    break
            elif op == "look":
                r = self._look_step(target, step, i, si)
                if r.get("auto"):
                    rec.update(status="interrupted", reason="passive_pickup",
                               before_input=False, evidence=[])
                    tres["steps"].append(rec)
                    self._finalize_passive_target(tres)
                    break
                rec.update(status=r.get("status"), reason=r.get("reason"),
                           aim_verified=bool(r.get("aim_verified")),
                           experimental=bool(r.get("experimental", False)),
                           anchor=r.get("anchor"), score=r.get("score"))
                evs = [p for p in (r.get("evidence") or []) if p]
                rec["evidence"] = evs
                tres["steps"].append(rec)
                if r.get("aim_verified"):
                    self._aim_token = r
                else:
                    self._aim_token = None
                if r.get("status") in ("aim_unverified", "ui_blocked"):
                    tres.update(status="aim_unverified" if r.get("status") == "aim_unverified"
                                else "ui_blocked", reason=r.get("reason"))
                    break
            elif op == "wait":
                auto_seen = self._wait_with_probe(float(step["ms"]), "wait")
                rec.update(status="interrupted" if auto_seen else "ok",
                           reason="passive_pickup" if auto_seen else None,
                           ms=int(step["ms"]))
                tres["steps"].append(rec)
                if auto_seen:
                    self._finalize_passive_target(tres)
                    break
            elif op == "raw_key":
                r = self._raw_key_step(target, step, i, si)
                rec.update({k: v for k, v in r.items() if k not in ("evidence", "ok")})
                evs = [p for p in (r.get("evidence") or []) if p]
                rec["evidence"] = evs
                rec["ok"] = bool(r.get("ok"))
                tres["steps"].append(rec)
                for p in evs:
                    if p not in tres["evidence"]:
                        tres["evidence"].append(p)
                if r.get("auto"):
                    rec["status"] = "interrupted"
                    rec["reason"] = "passive_pickup"
                    self._finalize_passive_target(tres)
                    break
                if not r.get("ok"):
                    tres.update(status="ui_blocked", reason=r.get("reason") or "ineligible_ui")
                    break
            elif op == "pickup":
                r = self._pickup_step(target, step, i, si)
                status = r.get("status", "no_gain")
                rec.update(status=status, reason=r.get("reason"),
                           method=r.get("method") or r.get("trigger") or step.get("method"),
                           attempts=r.get("attempts", []), units=r.get("units", 0),
                           qty_confidence=r.get("qty_confidence"),
                           event_ids=r.get("event_ids", []),
                           weak_examples=r.get("weak_examples", []),
                           trigger=r.get("trigger"))
                evs = [p for p in (r.get("evidence") or []) if p]
                rec["evidence"] = evs
                tres["steps"].append(rec)
                tres["attempts"] += len(r.get("attempts") or [])
                for m in r.get("methods") or []:
                    if m not in tres["methods"]:
                        tres["methods"].append(m)
                for p in evs:
                    if p not in tres["evidence"]:
                        tres["evidence"].append(p)
                if status == "picked":
                    tres.update(status="picked", reason=None,
                                units_confirmed=int(r.get("units", 0)),
                                qty_confidence=r.get("qty_confidence"),
                                event_ids=list(r.get("event_ids") or []),
                                trigger=r.get("trigger") or r.get("method"))
                elif status == "inconclusive":
                    tres.update(status="inconclusive", reason=r.get("reason"))
                elif status == "ui_blocked":
                    tres.update(status="ui_blocked", reason=r.get("reason") or "ineligible_ui")
                elif status == "aim_unverified":
                    tres.update(status="aim_unverified", reason=r.get("reason"))
                else:
                    tres.update(status="no_gain", reason=r.get("reason") or "unclassified")
                break
        else:
            if int(target.get("expected_units", 1)) == 0:
                tres.update(status="reached_walk_only", reason=None)
            else:
                tres.update(status="no_gain", reason="no_pickup_step")
        tres["elapsed_s"] = round((self._now() - tstart) / 1000.0, 3)
        return tres

    def _replay_resume_moves(self, i: int, target: dict, prev: dict) -> bool:
        """Replay only recorded move steps for an already picked target."""
        # Already-committed targets do not start a new passive window; clear
        # any tracker left from the previous target so move probes cannot
        # attribute a gain to the wrong (old) target.
        self._tctx = None
        self._target_start = self._now()
        self._target_deadline = self._target_start + float(self.plan["policy"]["target_timeout_ms"])
        move_started = False
        for si, step in enumerate(target["steps"]):
            if step["op"] != "move":
                continue
            r = self._move_step(target, step, i, si, check_gap=not move_started)
            move_started = True
            prev.setdefault("steps", []).append(
                {"index": si, "op": "move", "status": "ok" if r["ok"] else "not_reached",
                 "reason": r.get("reason"), "resume_replay": True,
                 "position": r.get("position")})
            if not r["ok"]:
                return False
        return True

    def _run_targets(self) -> None:
        consecutive_nav = 0
        max_nav = int(self.plan["policy"]["max_consecutive_nav_failures"])
        for i, target in enumerate(self.plan["targets"]):
            if self._need_effective > 0 and self._confirmed_units >= self._need_effective:
                break
            self._current_target_idx = i
            self._write_state("running", i)
            self._log(f"[v2] target {target['target_id']} ({i + 1}/{len(self.plan['targets'])})")
            if target["target_id"] in self._resume_done:
                prev = self._results[i]
                ok = self._replay_resume_moves(i, target, prev)
                if not ok:
                    self._stopped_early_reason = "resume_replay_failed"
                    self._event("resume_replay_failed", target_index=i,
                                target_id=target["target_id"])
                    break
                prev["elapsed_s"] = round((self._now() - self._target_start) / 1000.0, 3)
                self._current_target_idx = None
                self._write_state("running", i + 1)
                continue
            res = self._run_target(i, target)
            self._results[i] = res
            self._current_target_idx = None
            if res["status"] == "picked":
                units = int(res.get("units_confirmed") or 0)
                self._confirmed_units += units
                self.session.append("target_committed", durable=True,
                                    target_index=i, target_id=target["target_id"],
                                    status="picked", units_confirmed=units,
                                    qty_confidence=res.get("qty_confidence"),
                                    event_ids=list(res.get("event_ids") or []),
                                    evidence=list(res.get("evidence") or []))
                consecutive_nav = 0
            elif res["status"] == "not_reached":
                self.session.append("target_finished", target_index=i,
                                    target_id=target["target_id"], status=res["status"],
                                    reason=res.get("reason"))
                consecutive_nav += 1
            else:
                self.session.append("target_finished", target_index=i,
                                    target_id=target["target_id"], status=res["status"],
                                    reason=res.get("reason"))
                if res["status"] in ("picked", "reached_walk_only"):
                    consecutive_nav = 0
            self._write_state("running", i + 1)
            if res["status"] != "picked" and target.get("on_fail") == "stop":
                self._stopped_early_reason = "on_fail_stop"
                break
            if max_nav > 0 and consecutive_nav >= max_nav:
                self._stopped_early_reason = "navigation_degraded"
                break

    # ------------------------------------------------------------ finalize
    def _fill_summary(self, result: dict) -> None:
        for i, tr in enumerate(self._results):
            st = tr.get("status")
            if st in ("pending", "running"):
                # A target interrupted by stop/abort is not counted as complete.
                reason = tr.get("abort_reason") or self._abort_reason
                if self._abort_reason == "stopped" or reason == "stopped":
                    tr.update(status="not_attempted", reason="stopped")
                elif self._abort_reason == "localization_lost" and self._current_target_idx == i:
                    tr.update(status="not_reached", reason="localization_lost")
                else:
                    tr.update(status="not_attempted", reason=reason or "not_attempted")
            tr.pop("abort_reason", None)
        result["targets"] = self._results
        result["collected"] = int(self._confirmed_units)
        result["picked"] = [t["target_id"] for t in self._results if t.get("status") == "picked"]
        result["missed"] = [t["target_id"] for t in self._results
                            if t.get("status") in ("no_gain", "inconclusive")]
        result["failed"] = [t["target_id"] for t in self._results
                            if t.get("status") in ("not_reached", "aim_unverified", "ui_blocked")]
        result["waypoints_reached"] = sum(
            1 for t in self._results if t.get("status") in
            ("picked", "no_gain", "inconclusive", "reached_walk_only"))
        result["need"] = self._need_effective
        result["expected"] = self._expected_total
        result["units"] = {"confirmed": self._confirmed_units,
                           "expected": self._expected_total,
                           "need": self._need_effective}
        result["elapsed"] = round((self._now() - self._run_started_t) / 1000.0, 3)
        result["held_inputs_released"] = not self.owned.has_held
        result["release_errors"] = list(self.owned.release_errors)
        if self.session is not None:
            result["run_id"] = self.session.run_id
            result["evidence_dir"] = self.session.run_dir

    def _decide_status(self, result: dict) -> None:
        statuses = [t.get("status") for t in self._results]
        hard_bad = ("not_reached", "aim_unverified", "ui_blocked")
        if self._stopped_early_reason:
            result.update(status="partial", ok=False, error=None,
                          reason=self._stopped_early_reason)
            return
        if self._need_effective <= 0:
            all_ok = all(s in ("picked", "reached_walk_only") for s in statuses)
            if all_ok:
                result.update(status="completed", ok=True, error=None, reason=None)
            else:
                weak = any(s == "inconclusive" for s in statuses)
                result.update(status="needs_review" if weak else "partial",
                              ok=False, error=None,
                              reason="needs_review" if weak else "target_failed")
            return
        if self._confirmed_units >= self._need_effective:
            result.update(status="completed", ok=True, error=None, reason=None)
            return
        weak = any(s == "inconclusive" for s in statuses)
        result.update(status="needs_review" if weak else "partial", ok=False, error=None,
                      reason="needs_review" if weak else "shortfall")

    # ------------------------------------------------------------ main
    def run(self) -> dict:
        self._run_started_t = self._now()
        result = self._base_result()
        self._results = [self._base_target_result(i, t)
                         for i, t in enumerate(self.plan["targets"])]
        session = None
        self._current_target_idx = None
        try:
            session = self._open_session()
            self.session = session
            result["run_id"] = session.run_id
            result["evidence_dir"] = session.run_dir
            if session.resumed:
                self._event("resume_started", digest=self.digest,
                            resume_done=sorted(self._resume_done),
                            confirmed_units=self._confirmed_units)
                self._log(f"[v2] resume {session.run_id}: done={sorted(self._resume_done)}")
            else:
                self._event("run_started", route_id=self.plan.get("id"),
                            digest=self.digest, target_count=len(self.plan["targets"]),
                            need=self._need_effective)
            self._stop_mod.check()
            self._write_state("running", 0)
            # Any first input (including ESC/calibration) only after manifest exists.
            if not self._safe_world(3, allow_esc=True):
                raise HardAbort("not_world", "world HUD could not be confirmed")
            tp = (self.plan.get("start") or {}).get("teleport")
            if tp:
                if self.teleporter is None:
                    raise HardAbort("teleport_unavailable", "no teleporter injected")
                self._event("teleport_start", pin_id=tp.get("pin_id"), pos=tp.get("pos"))
                self._log(f"[v2] teleport {tp.get('pin_id')} -> {tp.get('pos')}")
                tr = self.teleporter(tp) or {}
                if not tr.get("ok"):
                    raise HardAbort("teleport_failed", str(tr.get("text") or "teleport failed"))
                self._sleep(500)
                landing = self._locate(hint=None, big=True, fast=False)
                if landing is None:
                    # One retry after a short settle: the world may still be loading.
                    self._sleep(1000)
                    landing = self._locate(hint=None, big=True, fast=False)
                if landing is None:
                    raise HardAbort("post_teleport_localize_failed", "landing position not localized")
                self._last_est = landing
                result["start"] = {"x": round(landing["x"], 2), "y": round(landing["y"], 2)}
                self._event("teleport_landed", x=round(landing["x"], 3),
                            y=round(landing["y"], 3), source=landing.get("source"))
                lh = tp.get("landing") if isinstance(tp.get("landing"), dict) else None
                if lh:
                    try:
                        lx, ly = float(lh["center"][0]), float(lh["center"][1])
                        rad = float(lh["radius"]); d = math.hypot(landing["x"] - lx, landing["y"] - ly)
                        self._event("landing_check", distance=round(d, 3), radius=rad,
                                    ok=d <= rad)
                        if d > rad:
                            raise HardAbort("start_landing_unexpected",
                                            f"landed {d:.1f} from expected center (radius {rad:.1f})")
                    except HardAbort:
                        raise
                    except Exception:  # noqa: BLE001
                        pass
            else:
                if self._last_est is None and any(
                        any(s.get("op") == "move" for s in t.get("steps", []))
                        for t in self.plan["targets"]):
                    self._last_est = self._locate(hint=None, big=True, fast=False)
                    if self._last_est:
                        result["start"] = {"x": round(self._last_est["x"], 2),
                                           "y": round(self._last_est["y"], 2)}
            if any(any(s.get("op") == "move" for s in t.get("steps", []))
                   for t in self.plan["targets"]):
                self._ensure_heading()
                result["vel"] = [round(self._w_dir[0], 3), round(self._w_dir[1], 3)]
            self._run_targets()
            self._decide_status(result)
        except _stop.StopRequested:
            self._abort_reason = "stopped"
            result.update(status="stopped", ok=False, error="stopped", reason="stopped")
        except ResumeRejected as e:
            self._abort_reason = "resume_rejected"
            result.update(status="failed", ok=False,
                          error=f"resume_rejected: {e.reason}" + (f": {e.message}" if e.message else ""),
                          reason="resume_rejected")
            self._log(f"[v2] resume rejected: {e}")
            session = None  # never touch the existing run directory
            self.session = None
        except HardAbort as e:
            self._abort_reason = e.code
            result.update(status="failed", ok=False,
                          error=e.code + (f": {e.message}" if e.message else ""),
                          reason=e.code)
            self._log(f"[v2] abort {e.code}: {e.message}")
        except Exception as e:  # noqa: BLE001
            self._abort_reason = "internal_error"
            msg = f"{type(e).__name__}: {e}"
            result.update(status="failed", ok=False, error="internal_error: " + msg,
                          reason="internal_error")
            self._log("[v2] internal error: " + msg)
            self._log(traceback.format_exc())
            if self.session is not None:
                try:
                    self.session.append("internal_error", error=msg,
                                        traceback=traceback.format_exc()[-4000:])
                except Exception:  # noqa: BLE001
                    pass
        finally:
            # Always release owned inputs first; cleanup must not send new inputs.
            try:
                self.owned.release_all()
            except Exception as e:  # noqa: BLE001
                self._log(f"[v2] release_all error: {e}")
            if self.session is not None:
                try:
                    self._fill_summary(result)
                    self.session.append(
                        "run_finished", durable=True, status=result.get("status"),
                        ok=bool(result.get("ok")), reason=result.get("reason"),
                        error=result.get("error"), collected=result.get("collected"),
                        held_inputs_released=result.get("held_inputs_released"),
                    )
                    self._write_state(result.get("status") or "failed",
                                      self._current_target_idx, )
                    self.session.write_result(result)
                except Exception as e:  # noqa: BLE001
                    self._log(f"[v2] finalize error: {e}")
                finally:
                    try:
                        self.session.close()
                    except Exception:  # noqa: BLE001
                        pass
            else:
                self._fill_summary(result)
        return result


__all__ = ["RouteEngine", "RealLiveIO", "LiveLocator", "HardAbort",
           "ResumeRejected", "inspect_run", "is_world_hud"]
