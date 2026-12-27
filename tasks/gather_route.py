"""Gathering-route presets: record from site data, replay the preset.

Two different things live here:

* ``run_route`` replays the waypoints stored in ``routes/<id>.json``.  It uses
  map-localized closed-loop WASD movement and F interaction, never re-selects
  targets from website data.
* ``record_route`` turns a site-data draft (``sc/routelib.draft_route``) into a
  verified preset by actually walking and picking in game.  The reached
  positions are what gets saved, so the resulting route is a recording, not a
  straight-line guess from map coordinates.

Website points still supply discovery, material filtering, ordering and the
teleport pin.  The live game supplies the reachable waypoints and F actions.
"""
from __future__ import annotations

import copy
import math
import os
import time

from sc import i18n as _i18n
from sc import routelib
from sc import stop as _stop
from sc.i18n import tr
from tasks.gather import GatherCollector, run_gather

ROUTE_LOG_PREFIX = "路线"


def _log_from(cb):
    return cb or (lambda *a: None)


class RouteRunner(GatherCollector):
    """Follow a recorded route's teleport pin and waypoints in order.

    ``fast=True`` uses the minimap SIFT localizer for post-move feedback
    (BetterGI-style frequent mini-map position updates) and falls back to the
    big map on failure.  ``recalibrate=True`` re-measures the camera-relative
    W direction before each step, because the game camera slowly turns to
    follow movement and a many-second straight walk otherwise curves away.
    Pickup waypoints always use the big-map localizer for the final approach.
    """

    def __init__(self, live, log=None, fast: bool = False, recalibrate: bool = False):
        super().__init__(live, log=log, need=1, teleport=False, target_ids=None,
                         max_targets=1, region=None)
        self.fast_position = bool(fast)
        self.recalibrate_each_step = bool(recalibrate)

    def _navigate(self, wp: dict, loc: dict, idx: int, total: int):
        """Closed-loop move to one waypoint.  Returns (reached, loc, reason)."""
        wx, wy = float(wp["x"]), float(wp["y"])
        tol = float(wp.get("tolerance", 3.0) or 3.0)
        stuck = 0
        reason = ""
        # Pickup / tight targets are approached using the precise big map.
        use_fast = (self.fast_position and wp.get("action") != "pickup" and tol >= 5.0)
        dx, dy = wx - loc["x"], wy - loc["y"]
        if math.hypot(dx, dy) <= tol:
            return True, loc, ""
        self._log(tr("路线：前往路径点 {i}/{n} ({x:.1f},{y:.1f})，当前距离 {dist:.1f}",
                     i=idx, n=total, x=wx, y=wy, dist=math.hypot(dx, dy)))
        for step in range(8):
            _stop.check()
            dx, dy = wx - loc["x"], wy - loc["y"]
            dist = math.hypot(dx, dy)
            if dist <= tol:
                return True, loc, ""
            if self.recalibrate_each_step:
                # 离目标 8 单位内不再做 1 秒标定（标定本身会移动 10+ 单位，
                # 在树篱/台阶边会把角色推过目标并来回振荡）；最后几小步沿用
                # 刚标定过的方向，由闭环位移继续收敛。
                if dist > 8.0:
                    cal = self._calibrate_forward(loc)
                    if cal:
                        self.vel = cal["vel"]
                        loc = {"x": cal["to"][0], "y": cal["to"][1]}
                        dx, dy = wx - loc["x"], wy - loc["y"]
                        dist = math.hypot(dx, dy)
                        if dist <= tol:
                            return True, loc, ""
                    else:
                        self._log(tr("路线：本步重标定失败，继续用上次方向"))
            plan = self._move((dx, dy))
            newloc = (self._locate_fast((loc["x"], loc["y"]), "route_move_map")
                      if use_fast else self._map_position("route_move_map"))
            if not newloc:
                return False, loc, "localize_failed"
            moved = math.hypot(newloc["x"] - loc["x"], newloc["y"] - loc["y"])
            ndist = math.hypot(wx - newloc["x"], wy - newloc["y"])
            self._log(tr("路线：本步位移 {moved:.1f}，距路径点 {dist:.1f}",
                         moved=moved, dist=ndist))
            loc = newloc
            if ndist <= tol:
                return True, loc, ""
            if moved < 0.8:
                stuck += 1
                if stuck >= 3:
                    return False, loc, "blocked"
                self._log(tr("路线：位移很小，尝试带跳（{n}/2）", n=stuck))
                self._hop(plan)
                hoploc = (self._locate_fast((loc["x"], loc["y"]), "route_hop_map")
                          if use_fast else self._map_position("route_hop_map"))
                if hoploc:
                    loc = hoploc
                    if math.hypot(wx - loc["x"], wy - loc["y"]) <= tol:
                        return True, loc, ""
            else:
                stuck = 0
        return False, loc, "step_limit"

    def run_route(self, route: dict, need: int | None = None, collect: bool = True,
                  use_teleport: bool = True) -> dict:
        t0 = time.time()
        wps = list(route.get("waypoints") or [])
        pickup_total = sum(1 for w in wps if w.get("action") == "pickup")
        target_need = pickup_total if need is None else max(0, int(need))
        out = {"ok": False, "id": route.get("id", ""), "collected": 0, "picked": [],
               "missed": [], "failed": [], "need": target_need, "expected": pickup_total,
               "waypoints_reached": 0, "waypoints_total": len(wps),
               "start": None, "vel": None, "error": None, "elapsed": 0.0,
               "route_name": route.get("name", {})}
        try:
            _stop.check()
            if not self._to_world():
                out["error"] = "not_world"
                return out
            tp = route.get("teleport") or {}
            if use_teleport and tp.get("pos"):
                trp = self._teleport_pin({"pos": list(tp["pos"]),
                                          "pin": tp.get("pin_id", "")})
                if not trp.get("ok"):
                    why = str(trp.get("text", ""))
                    out["error"] = "teleport_failed: " + why
                    if why == "pin_offscreen":
                        self._log(tr("路线：目标图钉 {pin} 未能在城市地图中移到可点击区域；"
                                     "请确认该图钉已解锁且地图能正常拖动",
                                     pin=tp.get("pin_id", "?")))
                    else:
                        self._log(tr("路线：传送到 {pin} 失败（{why}），已停止",
                                     pin=tp.get("pin_id", "?"), why=why))
                    return out
                time.sleep(1.0)
            loc = self._map_position("route_start_map")
            if not loc:
                out["error"] = "map_localize_failed"
                return out
            out["start"] = {"x": round(loc["x"], 2), "y": round(loc["y"], 2)}
            cal = self._calibrate_forward(loc)
            if not cal:
                out["error"] = "facing_calibration_failed"
                return out
            self.vel = cal["vel"]
            loc = {"x": cal["to"][0], "y": cal["to"][1]}
            out["vel"] = [round(self.vel[0], 2), round(self.vel[1], 2)]
            self._log(tr("路线：[{id}] 开始 · 预计 {n} 次拾取，共 {total} 个路径点",
                         id=route.get("id", "?"), n=pickup_total, total=len(wps)))
            for idx, wp in enumerate(wps, 1):
                _stop.check()
                if collect and out["collected"] >= target_need and target_need > 0:
                    break
                reached, loc, reason = self._navigate(wp, loc, idx, len(wps))
                if not reached:
                    out["failed"].append(wp.get("target_id") or idx)
                    self._log(tr("路线：路径点 {i} 未能到达（{why}），跳过",
                                 i=idx, why=reason))
                    continue
                out["waypoints_reached"] += 1
                action = wp.get("action")
                if action == "pickup":
                    if not collect:
                        self._log(tr("路线：路径点 {i} 已到达（仅走路线，不拾取）", i=idx))
                        continue
                    self._log(tr("路线：到达路径点 {i}，按 F 拾取", i=idx))
                    if self._pickup():
                        out["collected"] += 1
                        tid = wp.get("target_id") or str(idx)
                        out["picked"].append(tid)
                    else:
                        out["missed"].append(wp.get("target_id") or str(idx))
                        self._log(tr("路线：未确认到新的物品提示（可能已经采集过）"))
                else:
                    self._log(tr("路线：路径点 {i} 已到达", i=idx))
            out["ok"] = (not out["failed"]) and (not collect or out["collected"] >= target_need)
            self._log(tr("路线：[{id}] 完成：拾取 {collected}/{need}，跳过 {missed}，用时 {elapsed:.0f}s",
                         id=route.get("id", "?"), collected=out["collected"],
                         need=target_need, missed=len(out["missed"]) + len(out["failed"]),
                         elapsed=time.time() - t0))
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ == "StopRequested" or "停止" in str(e):
                out["error"] = "stopped"
            else:
                out["error"] = f"{type(e).__name__}: {e}"
                self._log(tr("路线：执行异常：") + out["error"])
        finally:
            try:
                self._to_world()
            except Exception:  # noqa: BLE001
                pass
            out["elapsed"] = round(time.time() - t0, 1)
        return out


def route_points(route: dict) -> list[dict]:
    """Convert the draft's site targets into point dicts for each route step."""
    zh_region = routelib.route_region(route, "zh") or (route.get("region") or {}).get("zh")
    picks = [w for w in route.get("waypoints", []) if w.get("action") == "pickup"]
    declared = {w.get("target_id"): w for w in picks}
    out = []
    for t in route.get("site_targets") or []:
        tid = t.get("id", "")
        if tid not in declared:
            continue
        item = t.get("item", "") or (route.get("material") or {}).get("zh", "")
        out.append({"id": tid, "name": f"{item}-{zh_region}" if zh_region else item,
                    "region": zh_region, "pos": (float(t["pos"][0]), float(t["pos"][1]))})
    if not out:
        # fall back to waypoint coordinates if a draft lacks site_targets
        for w in picks:
            out.append({"id": w.get("target_id") or "", "name": route.get("material", {}).get("zh", ""),
                        "region": zh_region, "pos": (float(w["x"]), float(w["y"]))})
    return out


def record_route(draft: dict, g=None, live=None, log=None, save: bool = True,
                 allow_partial: bool = False, overwrite_unverified: bool = True) -> dict:
    """Walk a site-data draft in game and save the resulting waypoints.

    Returns the route dict (with ``record_result`` attached).  An existing
    verified preset is never overwritten by a failed/partial recording.
    """
    cb = _log_from(log)
    pts = route_points(draft)
    ids = [p["id"] for p in pts]
    tp = draft.get("teleport") or {}
    region = (draft.get("region") or {}).get("zh", "")
    hint = {"pin": tp.get("pin_id", ""), "pos": tuple(tp.get("pos", [0, 0]))}
    res = run_gather(g=g, live=live, log=cb, need=len(ids), teleport=True,
                     target_ids=ids, max_targets=len(ids), region=region,
                     points=pts, teleport_hint=hint)
    route = copy.deepcopy(draft)
    route["recorded"] = bool(res.get("waypoints"))
    route["verified"] = bool(res.get("ok")) and res.get("collected", 0) >= len(ids)
    if res.get("waypoints"):
        route["waypoints"] = list(res["waypoints"])
    if res.get("teleport"):
        route["teleport"] = res["teleport"]
    route["recorded_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    route["record_stats"] = {
        "collected": res.get("collected", 0), "need": len(ids),
        "attempted": res.get("attempted", []), "picked": res.get("picked", []),
        "elapsed": res.get("elapsed", 0.0), "error": res.get("error"),
    }
    route["record_result"] = res
    if res.get("error") and not res.get("waypoints"):
        cb(tr("路线：录制失败，未写入预设（{err}）", err=res.get("error")))
        return route
    if not allow_partial and not route["verified"]:
        cb(tr("路线：录制未完整完成（{collected}/{need}），未写入预设",
              collected=res.get("collected", 0), need=len(ids)))
        return route
    if save:
        if not route["verified"]:
            tx = time.strftime("%Y%m%d_%H%M%S")
            route["id"] = f"{route['id']}_partial_{tx}"
            route["name"] = {
                "zh": (route.get("name") or {}).get("zh", route["id"]) + "（未完整）",
                "en": (route.get("name") or {}).get("en", route["id"]) + " (partial)",
            }
        path = routelib.save_route(route)
        route["_path"] = path
        cb(tr("路线：已保存 {path}", path=path))
    return route


def plan_route(route_id: str, material: str, region: str, source: str = "both",
               radius: float = 120.0, gucia_dir: str | None = None) -> dict:
    """Site-data planning only: returns a draft, does not touch the game."""
    return routelib.draft_route(route_id, material, region, source=source,
                                radius=radius, gucia_dir=gucia_dir)


def run_routes(g=None, route_ids=None, dry: bool = False, log=None, live=None,
               need: int | None = None, collect: bool = True,
               use_teleport: bool = True, fast: bool = False,
               recalibrate: bool = False, resume: str | None = None,
               session_root: str | None = None) -> dict:
    """Execute one or more saved presets in order.

    ``route_ids`` may be a single id, a list of ids, or route dicts.  With
    ``dry=True`` nothing is sent to the game; the selected presets are just
    validated and summarized.

    Since v1.3.0-v2, live execution goes through ``tasks.gather_v2_engine``:
    schema 1 routes are compiled in memory, schema 2 routes run directly.
    ``collect=False`` retains the legacy walk-only behavior.  ``resume`` is a
    run directory/run id for an explicitly resumed v2 single-route run and is
    never automatic.  ``session_root`` defaults to logs/route_runs.
    """
    cb = _log_from(log)
    routes: list[dict] = []
    load_errors: list[str] = []
    if route_ids is None:
        routes = routelib.list_routes()
    else:
        if isinstance(route_ids, (str, dict)):
            route_ids = [route_ids]
        for item in route_ids:
            if isinstance(item, dict):
                routes.append(item)
                continue
            try:
                r = routelib.load_route(item)
                # Keep the source path on the in-memory dict so route assets
                # (look anchor templates) resolve next to the route file.
                if not r.get("_path"):
                    r["_path"] = item if os.path.isfile(item) else routelib.route_path(item)
                routes.append(r)
            except Exception as e:  # noqa: BLE001 — report one bad preset, keep others
                load_errors.append(f"{item}: {e}")
                cb(tr("路线：读取预设失败：{err}", err=e))
    if not routes:
        cb(tr("路线：未选择任何路线"))
        return {"ok": False, "routes": [], "error": "no_routes", "load_errors": load_errors}
    ui_lang = _i18n.LANG
    if dry:
        from sc import route_schema
        dry_rows = []
        for r in routes:
            try:
                route_schema.compile_route(r)
            except Exception as e:  # noqa: BLE001
                load_errors.append(f"{r.get('id', '?')}: {e}")
                cb(tr("路线：读取预设失败：{err}", err=e))
                continue
            cb(tr("路线（干跑）：{name} · {summary}",
                  name=routelib.route_name(r, ui_lang),
                  summary=routelib.route_summary(r, ui_lang)))
            dry_rows.append({"id": r.get("id"), "name": r.get("name"), "ok": True})
        return {"ok": not load_errors, "dry": True, "load_errors": load_errors, "routes": [
            x for x in dry_rows]}
    if resume and len(routes) != 1:
        return {"ok": False, "routes": [], "load_errors": load_errors,
                "error": "resume_requires_single_route", "collected": 0, "elapsed": 0.0}
    if not collect:
        # Legacy walk-only behavior is intentionally left on the old runner.
        live_obj = live
        if live_obj is None:
            from sc.live import Live
            live_obj = Live(game=g) if g is not None else Live()
        results: list[dict] = []
        for r in routes:
            _stop.check()
            res = RouteRunner(live_obj, log=cb, fast=fast,
                              recalibrate=recalibrate).run_route(
                                  r, need=need, collect=False,
                                  use_teleport=use_teleport)
            results.append(res)
        return {"ok": (not load_errors) and all(x.get("ok") for x in results),
                "routes": results, "load_errors": load_errors,
                "collected": 0, "elapsed": round(sum(x.get("elapsed", 0.0) for x in results), 1)}
    results: list[dict] = []
    live_obj = live
    if live_obj is None:
        from sc.live import Live
        live_obj = Live(game=g) if g is not None else Live()
    from tasks.gather_v2_engine import RouteEngine
    for r in routes:
        _stop.check()
        cb(tr("路线：开始预设 {name}", name=routelib.route_name(r, ui_lang)))
        route_for_engine = r
        if not use_teleport:
            route_for_engine = copy.deepcopy(r)
            if route_for_engine.get("schema") == 2:
                (route_for_engine.get("start") or {}).pop("teleport", None)
            else:
                route_for_engine.pop("teleport", None)
        try:
            engine = RouteEngine.from_live(
                live_obj, route_for_engine, need=need, log=cb,
                session_root=session_root, restore_dir=resume)
            res = engine.run()
        except Exception as e:  # noqa: BLE001 — one bad route must not kill the batch
            cb(tr("路线：执行异常：{err}", err=e))
            res = {"ok": False, "id": r.get("id"), "route_name": r.get("name"),
                   "status": "failed", "reason": "invalid_route",
                   "error": f"invalid_route: {type(e).__name__}: {e}",
                   "collected": 0, "need": need or 0,
                   "expected": sum(int(t.get("expected_units", 0))
                                   for t in (r.get("targets") or []) if isinstance(t, dict)),
                   "picked": [], "missed": [], "failed": [], "targets": [],
                   "evidence_dir": None, "run_id": None, "elapsed": 0.0}
        results.append(res)
    ok = (not load_errors) and all(x.get("ok") for x in results)
    return {"ok": ok, "routes": results, "load_errors": load_errors,
            "collected": sum(x.get("collected", 0) for x in results),
            "elapsed": round(sum(x.get("elapsed", 0.0) for x in results), 1)}
