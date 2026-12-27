"""Gather route schema v2: validation, defaults and v1 compilation.

This module is pure (no game, OCR, cv2 or filesystem I/O).  A route is data:
an ordered list of targets, each with an explicit sequence of movement and
action steps.  Unknown *optional* fields are kept and reported as warnings so
future route metadata remains editable; unknown executable ops/methods/modes
are errors and are never approximated.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from typing import Any

SCHEMA_V2 = 2


class RouteValidationError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors or [])
        super().__init__("; ".join(self.errors))


POLICY_DEFAULTS: dict[str, Any] = {
    "on_target_fail": "continue",
    "max_consecutive_nav_failures": 2,
    "move_default_tol": 1.5,
    "locate_retries": 3,
    "pickup_attempts": 2,
    "pickup_wait_ms": 6000,
    "proximity_wait_ms": 1500,
    "hold_attempts": 1,
    "hold_ms": 4000,
    "hold_wait_ms": 8000,
    "target_timeout_ms": 120000,
    "max_resume_gap": 40.0,
    "max_pulses": 16,
    "max_pulse_ms": 700,
    "key_interval_ms": 180,
    "move_settle_ms": 180,
    "baseline_ms": 500,
    "poll_ms": 250,
    "event_settle_ms": 900,
    "miss_gap_ms": 700,
    "clock_grace_ms": 250,
    "max_resume_age_s": 7200,
}

RAW_KEYS = ("w", "a", "s", "d", "shift", "space", "ctrl")
STEP_OPS = ("move", "look", "pickup", "wait", "raw_key")
LOOK_ANCHOR_RE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
RESERVED_TOP = {"schema", "id", "name", "material", "region", "origin", "recorded",
                "start", "policy", "targets", "verification", "source"}
RESERVED_TARGET = {"target_id", "item_id", "expected_units", "steps", "on_fail",
                   "notes", "legacy_id"}
RESERVED_STEP = {
    "move": {"op", "to", "tol", "mode", "max_sec", "max_pulses", "id"},
    "look": {"op", "dx", "dy", "anchor", "min_score", "retries", "settle_ms", "id"},
    "pickup": {"op", "method", "attempts", "wait_ms", "hold_ms", "item_id", "id"},
    "wait": {"op", "ms", "id"},
    "raw_key": {"op", "key", "hold_ms", "wait_ms", "settle_ms", "id"},
}
RESERVED_POLICY = set(POLICY_DEFAULTS)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _is_int(v: Any) -> bool:
    return _is_num(v) and float(v).is_integer()


def _as_int(v: Any) -> int:
    return int(v)


def _xy(v: Any) -> tuple[float, float] | None:
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        return None
    if not all(_is_num(q) for q in v):
        return None
    return float(v[0]), float(v[1])


def _check_range(errs: list[str], label: str, v: Any, lo, hi) -> None:
    if not _is_num(v) or v < lo or v > hi:
        errs.append(f"{label} 应为数值且在 [{lo}, {hi}] 内")


def _normalize_policy(raw: Any, errs: list[str], warns: list[str]) -> dict:
    pol = dict(POLICY_DEFAULTS)
    if raw is None:
        return pol
    if not isinstance(raw, dict):
        errs.append("policy 应为对象")
        return pol
    for k in raw:
        if k not in POLICY_DEFAULTS:
            warns.append(f"policy 未知可选字段已保留但不执行: {k}")
    for k, v in raw.items():
        if k in POLICY_DEFAULTS:
            pol[k] = v
    if pol.get("on_target_fail") not in ("continue", "stop"):
        errs.append("policy.on_target_fail 应为 continue 或 stop")
    ranges = {
        "max_consecutive_nav_failures": (0, 20), "locate_retries": (0, 20),
        "pickup_attempts": (1, 2), "pickup_wait_ms": (100, 60000),
        "proximity_wait_ms": (100, 60000),
        "hold_attempts": (1, 2), "hold_ms": (50, 10000), "hold_wait_ms": (100, 60000),
        "target_timeout_ms": (1000, 1800000), "max_resume_age_s": (60, 7 * 86400),
        "max_pulses": (1, 100), "max_pulse_ms": (60, 3000), "key_interval_ms": (0, 2000),
        "move_settle_ms": (20, 2000), "baseline_ms": (0, 5000), "poll_ms": (30, 2000),
        "event_settle_ms": (50, 5000), "miss_gap_ms": (100, 10000),
        "clock_grace_ms": (0, 2000),
    }
    for k, (lo, hi) in ranges.items():
        v = pol[k]
        if not _is_int(v) or not (lo <= int(v) <= hi):
            errs.append(f"policy.{k} 应为整数且在 [{lo}, {hi}] 内")
    for k, lo, hi in (("move_default_tol", 0.1, 50.0), ("max_resume_gap", 0.5, 5000.0)):
        v = pol[k]
        if not _is_num(v) or not (lo <= float(v) <= hi):
            errs.append(f"policy.{k} 应为数值且在 [{lo}, {hi}] 内")
    # Normalised numeric types.
    for k in list(ranges):
        if _is_int(pol.get(k)):
            pol[k] = int(pol[k])
    for k in ("move_default_tol", "max_resume_gap"):
        if _is_num(pol.get(k)):
            pol[k] = float(pol[k])
    # Keep unknown policy keys in a separate namespaced block so they are not
    # mistaken for executable options; the route file itself is untouched.
    extras = {k: v for k, v in raw.items() if k not in POLICY_DEFAULTS}
    if extras:
        pol["_unknown"] = extras
    return pol


def _normalize_look(st: dict, errs: list[str], label: str) -> dict:
    dx, dy = st.get("dx", 0), st.get("dy", 0)
    if not (_is_int(dx) and _is_int(dy)) or abs(int(dx)) > 8000 or abs(int(dy)) > 8000:
        errs.append(f"{label}.dx/dy 应为整数且绝对值 ≤8000")
    out = {"op": "look", "dx": int(dx) if _is_int(dx) else 0,
           "dy": int(dy) if _is_int(dy) else 0,
           "settle_ms": st.get("settle_ms", 300)}
    if not _is_int(out["settle_ms"]) or not 0 <= int(out["settle_ms"]) <= 5000:
        errs.append(f"{label}.settle_ms 应为 [0,5000] 的整数")
    out["settle_ms"] = int(out["settle_ms"]) if _is_int(out["settle_ms"]) else 300
    if "anchor" in st and st.get("anchor") is not None:
        a = st["anchor"]
        if not isinstance(a, str) or not LOOK_ANCHOR_RE.fullmatch(a):
            errs.append(f"{label}.anchor 应为 1–80 位 [A-Za-z0-9_.-] 名称")
        else:
            out["anchor"] = a
    if "min_score" in st:
        ms = st["min_score"]
        if not _is_num(ms) or not 0 < float(ms) <= 1:
            errs.append(f"{label}.min_score 应在 (0,1]")
        else:
            out["min_score"] = float(ms)
    else:
        out["min_score"] = 0.80
    r = st.get("retries", 0)
    if not _is_int(r) or not 0 <= int(r) <= 5:
        errs.append(f"{label}.retries 应为 [0,5] 整数")
        r = 0
    out["retries"] = int(r)
    return out


def _normalize_step(st: Any, policy: dict, item_id: str, errs: list[str],
                    warns: list[str], label: str, seen_anchor_look: bool,
                    allow_pickup: bool) -> tuple[dict | None, bool]:
    if not isinstance(st, dict):
        errs.append(f"{label} 不是对象")
        return None, seen_anchor_look
    op = st.get("op")
    if op not in STEP_OPS:
        errs.append(f"{label}.op 不支持: {op!r}（允许 {', '.join(STEP_OPS)}）")
        return None, seen_anchor_look
    allowed = RESERVED_STEP[op]
    for k in st:
        if k not in allowed:
            warns.append(f"{label} 未知可选字段已保留但不执行: {k}")
    out: dict[str, Any] = {"op": op}
    if "id" in st and st["id"] is not None:
        if not isinstance(st["id"], str) or len(st["id"]) > 80:
            errs.append(f"{label}.id 应为 ≤80 字符串")
        else:
            out["id"] = st["id"]
    if op == "move":
        to = _xy(st.get("to"))
        if to is None:
            errs.append(f"{label}.to 应为有限数值 [x,y]")
        else:
            out["to"] = [to[0], to[1]]
        mode = st.get("mode", "walk")
        if mode != "walk":
            errs.append(f"{label}.mode 不支持: {mode!r}（当前执行器只支持 walk）")
        out["mode"] = "walk"
        tol = st.get("tol", policy.get("move_default_tol", 1.5))
        if not _is_num(tol) or not 0.1 <= float(tol) <= 50:
            errs.append(f"{label}.tol 应为 [0.1,50] 数值")
            tol = 1.5
        out["tol"] = float(tol)
        if "max_sec" in st and st["max_sec"] is not None:
            if not _is_num(st["max_sec"]) or not 0.2 <= float(st["max_sec"]) <= 600:
                errs.append(f"{label}.max_sec 应为 [0.2,600] 数值")
            else:
                out["max_sec"] = float(st["max_sec"])
        mp = st.get("max_pulses", policy.get("max_pulses", 16))
        if not _is_int(mp) or not 1 <= int(mp) <= 100:
            errs.append(f"{label}.max_pulses 应为 [1,100] 整数")
            mp = 16
        out["max_pulses"] = int(mp)
    elif op == "look":
        look = _normalize_look(st, errs, label)
        has_anchor = bool(look.get("anchor"))
        out.update(look)
        out["_had_anchor"] = has_anchor
        if has_anchor:
            seen_anchor_look = True
    elif op == "wait":
        ms = st.get("ms")
        if not _is_int(ms) or not 0 <= int(ms) <= 15000:
            errs.append(f"{label}.ms 应为 [0,15000] 整数")
            ms = 0
        out["ms"] = int(ms)
    elif op == "raw_key":
        key = st.get("key")
        if not isinstance(key, str) or key.lower() not in RAW_KEYS:
            errs.append(f"{label}.key 不支持: {key!r}（只允许 {', '.join(RAW_KEYS)}）")
        else:
            out["key"] = key.lower()
        hm = st.get("hold_ms", 80)
        if not _is_int(hm) or not 20 <= int(hm) <= 5000:
            errs.append(f"{label}.hold_ms 应为 [20,5000] 整数")
            hm = 80
        out["hold_ms"] = int(hm)
        wm = st.get("wait_ms", 0)
        if not _is_int(wm) or not 0 <= int(wm) <= 5000:
            errs.append(f"{label}.wait_ms 应为 [0,5000] 整数")
            wm = 0
        out["wait_ms"] = int(wm)
        sm = st.get("settle_ms", 200)
        if not _is_int(sm) or not 0 <= int(sm) <= 5000:
            errs.append(f"{label}.settle_ms 应为 [0,5000] 整数")
            sm = 200
        out["settle_ms"] = int(sm)
    elif op == "pickup":
        if not allow_pickup:
            errs.append(f"{label} pickup 仅允许用于 expected_units>0 的采集 target")
        method = st.get("method", "interact")
        if method not in ("interact", "hold_left", "grab_left", "proximity"):
            errs.append(f"{label}.method 不支持: {method!r}（允许 interact, hold_left, grab_left, proximity）")
        out["method"] = method
        if method == "hold_left" and not seen_anchor_look:
            errs.append(f"{label} hold_left 之前必须在同一 target 内有一个带 anchor 的 look")
        att_default = (policy.get("pickup_attempts", 2) if method in ("interact", "grab_left")
                       else policy.get("hold_attempts", 1) if method == "hold_left" else 1)
        att = st.get("attempts", att_default)
        if method == "hold_left":
            if not _is_int(att) or not 1 <= int(att) <= 2:
                errs.append(f"{label}.attempts 应为 [1,2] 整数")
                att = 1
        elif method == "proximity":
            if not _is_int(att) or int(att) != 1:
                errs.append(f"{label}.attempts 对 proximity 只能为 1（纯等待只执行一次）")
                att = 1
        else:
            if not _is_int(att) or not 1 <= int(att) <= 2:
                errs.append(f"{label}.attempts 应为 [1,2] 整数")
                att = 2
        out["attempts"] = int(att)
        wm_default = (policy.get("hold_wait_ms", 8000) if method == "hold_left"
                      else policy.get("proximity_wait_ms", 1500) if method == "proximity"
                      else policy.get("pickup_wait_ms", 6000))
        wm = st.get("wait_ms", wm_default)
        if not _is_int(wm) or not 100 <= int(wm) <= 60000:
            errs.append(f"{label}.wait_ms 应为 [100,60000] 整数")
            wm = 6000
        out["wait_ms"] = int(wm)
        if method == "hold_left":
            hm = st.get("hold_ms", policy.get("hold_ms", 4000))
            if not _is_int(hm) or not 50 <= int(hm) <= 10000:
                errs.append(f"{label}.hold_ms 应为 [50,10000] 整数")
                hm = 4000
            out["hold_ms"] = int(hm)
        elif method == "grab_left":
            # Left-button "抓取" (the HUD's primary grab control).  Unlike the
            # easier-to-overfit hold_left, a normal local grab needs no image
            # anchor.  The duration is configurable because the live game may
            # want a short click or a longer hold; success still requires a
            # new strict item×N gain toast.
            hm = st.get("hold_ms", 120)
            if not _is_int(hm) or not 50 <= int(hm) <= 10000:
                errs.append(f"{label}.hold_ms 应为 [50,10000] 整数")
                hm = 120
            out["hold_ms"] = int(hm)
        elif "hold_ms" in st:
            warns.append(f"{label}.hold_ms 对 {method} 无意义，已忽略")
        if "item_id" in st and st["item_id"] is not None:
            if not isinstance(st["item_id"], str) or not st["item_id"].strip():
                errs.append(f"{label}.item_id 应为非空字符串")
            else:
                out["item_id"] = st["item_id"].strip()
    # Preserve unknown optional fields; they are not executable.
    unknown = {k: copy.deepcopy(st[k]) for k in st if k not in allowed}
    if unknown:
        out["_extra"] = unknown
    return out, seen_anchor_look


def _normalize_target(raw: Any, policy: dict, errs: list[str], warns: list[str],
                      idx: int, known_items: set[str] | None) -> dict | None:
    label = f"targets[{idx}]"
    if not isinstance(raw, dict):
        errs.append(f"{label} 不是对象")
        return None
    tid = raw.get("target_id")
    if not isinstance(tid, str) or not tid.strip() or len(tid) > 80:
        errs.append(f"{label}.target_id 应为 1–80 位非空字符串")
        tid = f"target_{idx}"
    item = raw.get("item_id")
    if not isinstance(item, str) or not item.strip() or len(item) > 80:
        errs.append(f"{label}.item_id 应为 1–80 位非空字符串")
        item = "unknown"
    elif known_items is not None and item not in known_items:
        warns.append(f"{label}.item_id={item!r} 不在内置 OCR 材料别名表中；不会猜别名，自动证据将无法证明 picked")
    exp = raw.get("expected_units", 1)
    if not _is_int(exp) or not 0 <= int(exp) <= 100:
        errs.append(f"{label}.expected_units 应为 [0,100] 整数")
        exp = 1
    exp = int(exp)
    on_fail = raw.get("on_fail")
    if on_fail is not None and on_fail not in ("continue", "stop"):
        errs.append(f"{label}.on_fail 应为 continue 或 stop")
        on_fail = None
    steps_raw = raw.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        errs.append(f"{label}.steps 应为非空数组")
        steps_raw = []
    if len(steps_raw) > 64:
        errs.append(f"{label}.steps 超过 64 步上限")
    out: dict[str, Any] = {"target_id": tid.strip(), "item_id": item.strip(),
                           "expected_units": exp, "steps": []}
    if on_fail is not None:
        out["on_fail"] = on_fail
    for k in ("notes", "legacy_id"):
        if k in raw and raw[k] is not None:
            out[k] = copy.deepcopy(raw[k])
    for k in raw:
        if k not in RESERVED_TARGET and k not in ("on_fail", "notes", "legacy_id"):
            warns.append(f"{label} 未知可选字段已保留但不执行: {k}")
    seen_anchor = False
    pickup_seen = False
    for si, st in enumerate(steps_raw):
        slabel = f"{label}.steps[{si}]"
        if pickup_seen:
            errs.append(f"{slabel} 出现在 pickup 之后；pickup 结束该 target，后续步骤不会执行")
        step, seen_anchor = _normalize_step(st, policy, item, errs, warns, slabel,
                                            seen_anchor, allow_pickup=(exp > 0))
        if step is not None:
            if step.get("op") == "pickup":
                pickup_seen = True
            out["steps"].append(step)
    if exp > 0 and not any(s.get("op") == "pickup" for s in out["steps"]):
        errs.append(f"{label}: expected_units>0 但没有 pickup 步骤")
    out["_extra"] = {}
    for k in raw:
        if k not in RESERVED_TARGET and k not in ("on_fail", "notes", "legacy_id"):
            out["_extra"][k] = copy.deepcopy(raw[k])
    if not out["_extra"]:
        out.pop("_extra")
    return out


def normalize_v2(route: Any) -> tuple[dict, list[str]]:
    """Validate + fill defaults.  Raises RouteValidationError on hard errors."""
    errs: list[str] = []
    warns: list[str] = []
    if not isinstance(route, dict):
        raise RouteValidationError(["route 不是 JSON 对象"])
    for k in route:
        if k not in RESERVED_TOP and not str(k).startswith("_"):
            warns.append(f"顶层未知可选字段已保留但不执行: {k}")
    rid = route.get("id")
    if not isinstance(rid, str) or not rid.strip() or len(rid) > 80:
        errs.append("缺少 id（1–80 字符串）")
        rid = "route"
    for key in ("name", "material", "region"):
        val = route.get(key)
        if not isinstance(val, dict) or not isinstance(val.get("zh"), str) or not val.get("zh").strip():
            errs.append(f"缺少 {key}.zh")
    recorded = route.get("recorded", False)
    if not isinstance(recorded, bool):
        errs.append("recorded 应为布尔值")
        recorded = False
    origin = route.get("origin", "manual")
    if origin not in ("manual", "learned", "migrated", "site_draft"):
        warns.append(f"未知 origin={origin!r}，按 manual 保留")
    start = route.get("start") or {}
    norm_start: dict[str, Any] = {}
    if not isinstance(start, dict):
        errs.append("start 应为对象")
        start = {}
    tp = start.get("teleport")
    if tp is not None:
        if not isinstance(tp, dict):
            errs.append("start.teleport 应为对象")
        else:
            pin = tp.get("pin_id", "")
            if not isinstance(pin, str) or len(pin) > 80:
                errs.append("start.teleport.pin_id 应为字符串")
                pin = ""
            pos = _xy(tp.get("pos"))
            if pos is None:
                errs.append("start.teleport.pos 应为有限数值 [x,y]")
            nt: dict[str, Any] = {"pin_id": pin, "pos": list(pos) if pos else [0.0, 0.0]}
            landing = tp.get("landing")
            if landing is not None:
                if not isinstance(landing, dict):
                    errs.append("start.teleport.landing 应为对象")
                else:
                    center = _xy(landing.get("center"))
                    radius = landing.get("radius", 12.0)
                    if center is None:
                        errs.append("start.teleport.landing.center 应为有限数值 [x,y]")
                    if not _is_num(radius) or not 0.1 <= float(radius) <= 500:
                        errs.append("start.teleport.landing.radius 应为 (0,500]")
                    if center is not None and _is_num(radius):
                        nt["landing"] = {"center": [center[0], center[1]],
                                         "radius": float(radius)}
                    else:
                        nt["landing"] = None
            norm_start["teleport"] = nt
            for k in tp:
                if k not in ("pin_id", "pos", "landing"):
                    warns.append(f"start.teleport 未知可选字段已保留但不执行: {k}")
    for k in start:
        if k != "teleport":
            warns.append(f"start 未知可选字段已保留但不执行: {k}")
    policy = _normalize_policy(route.get("policy"), errs, warns)
    targets_raw = route.get("targets")
    if not isinstance(targets_raw, list) or not targets_raw:
        errs.append("targets 应为非空数组")
        targets_raw = []
    if len(targets_raw) > 200:
        errs.append("targets 超过 200 个上限")
    try:
        from sc.pickup_evidence import MATERIAL_ALIASES  # lazy: pure module
        known_items = set(MATERIAL_ALIASES)
    except Exception:  # noqa: BLE001
        known_items = None
    targets: list[dict] = []
    seen_ids: set[str] = set()
    for i, tr in enumerate(targets_raw):
        nt = _normalize_target(tr, policy, errs, warns, i, known_items)
        if nt is None:
            continue
        base = nt["target_id"]
        n = 2
        while nt["target_id"] in seen_ids:
            nt["target_id"] = f"{base}#{n}"
            n += 1
        if nt["target_id"] != base:
            warns.append(f"targets[{i}] 重复 target_id={base!r}，内部改名 {nt['target_id']!r}")
        seen_ids.add(nt["target_id"])
        targets.append(nt)
    total_steps = sum(len(t.get("steps", [])) for t in targets)
    if total_steps > 2000:
        errs.append("全路线 steps 超过 2000 上限")
    if errs:
        raise RouteValidationError(errs)
    out: dict[str, Any] = {
        "schema": SCHEMA_V2, "id": rid.strip(), "name": copy.deepcopy(route.get("name")),
        "material": copy.deepcopy(route.get("material")),
        "region": copy.deepcopy(route.get("region")),
        "origin": origin, "recorded": recorded, "start": norm_start,
        "policy": policy, "targets": targets,
    }
    if "verification" in route:
        out["verification"] = copy.deepcopy(route.get("verification") or {})
    else:
        out["verification"] = {"auto": {"status": "untested"}}
    if "source" in route:
        out["source"] = copy.deepcopy(route.get("source") or {})
    # Preserve unknown top-level optional metadata for future editing, but do
    # not execute it.  Keys starting with '_' are internal (path etc.).
    extra_top = {k: copy.deepcopy(route[k]) for k in route
                 if k not in RESERVED_TOP and not str(k).startswith("_")}
    if extra_top:
        out["_extra"] = extra_top
    for k in ("_path", "_base_dir"):
        if k in route:
            out[k] = route[k]
    return out, warns


def execution_view(route: dict) -> dict:
    """The part of a compiled route that changes execution / resume meaning."""
    return {
        "schema": route.get("schema"), "id": route.get("id"),
        "start": route.get("start"), "policy": route.get("policy"),
        "targets": route.get("targets"),
    }


def plan_digest(route: dict) -> str:
    raw = json.dumps(execution_view(route), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _legacy_item_id(route: dict) -> str:
    mat = route.get("material") if isinstance(route.get("material"), dict) else {}
    mid = str(mat.get("id") or "").strip()
    if mid:
        return mid
    try:
        from sc.routelib import MATERIAL_EN
        zh = str(mat.get("zh") or "").strip()
        for k, en in MATERIAL_EN.items():
            if en.lower() == zh.lower() or k == zh:
                return k
    except Exception:  # noqa: BLE001
        pass
    return str(mat.get("zh") or "unknown").strip() or "unknown"


def _compile_v1(route: dict) -> tuple[dict, list[str]]:
    from sc import routelib
    errs = list(routelib.validate_route(route))
    if errs:
        raise RouteValidationError(errs)
    rid = str(route.get("id", "route"))
    item_id = _legacy_item_id(route)
    origin = "migrated"
    start: dict[str, Any] = {}
    tp = route.get("teleport") or {}
    if isinstance(tp, dict) and tp.get("pos") is not None:
        pos = _xy(tp.get("pos"))
        if pos is None:
            raise RouteValidationError(["teleport.pos 应为有限数值 [x,y]"])
        start["teleport"] = {"pin_id": str(tp.get("pin_id") or ""), "pos": [pos[0], pos[1]]}
    pending: list[dict] = []
    targets: list[dict] = []
    used: set[str] = set()
    for wi, wp in enumerate(route.get("waypoints") or []):
        act = wp.get("action") or "goto"
        x, y = float(wp["x"]), float(wp["y"])
        tol = wp.get("tolerance", 3.0)
        if not _is_num(tol) or not 0.1 <= float(tol) <= 50:
            tol = 3.0
        mv = {"op": "move", "to": [x, y], "tol": float(tol), "mode": "walk"}
        if act == "goto":
            pending.append(mv)
            continue
        if act != "pickup":
            raise RouteValidationError([f"waypoints[{wi}] 不支持 action={act!r}"])
        raw_tid = str(wp.get("target_id") or f"wp{wi + 1}")
        tid = raw_tid
        n = 2
        while tid in used:
            tid = f"{raw_tid}#{n}"
            n += 1
        used.add(tid)
        target: dict[str, Any] = {
            "target_id": tid, "item_id": item_id, "expected_units": 1,
            "steps": pending + [mv, {"op": "pickup", "method": "interact",
                                      "attempts": 2, "wait_ms": 6000}],
        }
        if tid != raw_tid:
            target["legacy_id"] = raw_tid
        targets.append(target)
        pending = []
    if pending:
        used_tid = "__walk"
        k = 2
        base = used_tid
        while used_tid in used:
            used_tid = f"{base}_{k}"
            k += 1
        targets.append({"target_id": used_tid, "item_id": item_id,
                        "expected_units": 0, "steps": pending,
                        "notes": "v1 trailing goto waypoints; walk only"})
    src = {
        "source_sites": copy.deepcopy(route.get("source_sites") or []),
        "data_source_used": route.get("data_source_used"),
        "site_targets": copy.deepcopy(route.get("site_targets") or []),
        "notes": copy.deepcopy(route.get("notes") or {}),
        "expected": route.get("expected"),
        "legacy_verification": {
            k: copy.deepcopy(route[k]) for k in
            ("verified", "auto_replay_verified", "auto_replay_walk_verified",
             "verification", "recorded_at", "record_stats", "site_selection")
            if k in route
        },
    }
    built: dict[str, Any] = {
        "schema": SCHEMA_V2, "id": rid,
        "name": copy.deepcopy(route.get("name")),
        "material": copy.deepcopy(route.get("material")),
        "region": copy.deepcopy(route.get("region")),
        "origin": origin, "recorded": bool(route.get("recorded", False)),
        "start": start, "targets": targets,
        "verification": {"auto": {"status": "untested"}},
        "source": src,
    }
    if route.get("_path"):
        built["_path"] = route["_path"]
    if route.get("_base_dir"):
        built["_base_dir"] = route["_base_dir"]
    return built, ["v1 route compiled in memory to schema 2; original file is not modified"]


def compile_route(route: Any, *, check_assets: bool = False,
                  asset_root: str | None = None) -> dict:
    """Return {'route': normalised plan, 'digest', 'warnings', 'source_schema'}.

    Raises RouteValidationError on hard errors.  Schema 1 is compiled to v2 in
    memory; schema 2 is validated/normalised.  No file or game I/O happens.
    """
    if not isinstance(route, dict):
        raise RouteValidationError(["route 不是 JSON 对象"])
    raw_schema = route.get("schema", 1)
    if isinstance(raw_schema, bool) or not isinstance(raw_schema, int) or raw_schema not in (1, 2):
        raise RouteValidationError([f"schema 应为整数 1 或 2，实际 {raw_schema!r}"])
    schema = raw_schema
    if schema == 2:
        norm, warns = normalize_v2(route)
        source_schema = 2
    else:
        built, warns = _compile_v1(route)
        norm, more = normalize_v2(built)
        warns = warns + more
        source_schema = 1
    if check_assets and asset_root:
        import os
        for tr in norm.get("targets", []):
            for st in tr.get("steps", []):
                a = st.get("anchor")
                if a and not os.path.isfile(os.path.join(asset_root, a + ".png")):
                    warns.append(f"anchor asset 缺失: {a}.png (target {tr['target_id']})")
    warnings = []
    for w in warns:
        if w not in warnings:
            warnings.append(w)
    return {"route": norm, "digest": plan_digest(norm), "warnings": warnings,
            "source_schema": source_schema}


def validate_route_v2(route: Any) -> list[str]:
    try:
        normalize_v2(route)
        return []
    except RouteValidationError as e:
        return list(e.errors)


def validate_route_any(route: Any, *, check_assets: bool = False,
                       asset_root: str | None = None) -> list[str]:
    try:
        compile_route(route, check_assets=check_assets, asset_root=asset_root)
        return []
    except RouteValidationError as e:
        return list(e.errors)
