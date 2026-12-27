"""Gathering-route presets: site point lookup, loading, validation, saving.

A route is a JSON file under ``routes/``.  It is intentionally small and
readable:

    {
      "schema": 1,
      "id": "mistletoe_bridgehead",
      "name": {"zh": "金枝槲寄生 · 桥前区", "en": "Golden Mistletoe · Bridgehead"},
      "material": {"id": "gather_mistletoe", "zh": "金枝槲寄生", "en": "Golden Mistletoe"},
      "region": {"zh": "桥前区", "en": "Bridgehead"},
      "source_sites": ["gucia", "korv.top"],
      "teleport": {"pin_id": "TP0202", "pos": [3304.4, 1823.0]},
      "recorded": true, "verified": true,
      "waypoints": [
        {"x": 3293.4, "y": 1806.2, "action": "pickup", "target_id": "GM0205"},
        ...
      ]
    }

The website/Gucia data only supplies planar marker coordinates.  It is used
for discovery and ordering (and the teleport pin), never trusted as a walking
path.  The waypoints stored as a replayable preset are produced by an actual
in-game recording run; see tasks/gather_route.py.
"""
from __future__ import annotations

import json
import math
import os
import time
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTE_DIR = os.path.join(ROOT, "routes")
SCHEMA = 1

REGION_EN = {
    "首冠区": "First Crown",
    "金融区": "Finance Quarter",
    "公司分部": "UMI Branch Quarter",
    "中心环塔": "Central Toroid",
    "哨区": "Sentinel",
    "桥前区": "Bridgehead",
    "丰草区": "Meadow",
    "临河区": "Riverside",
    "福荣区": "Felix",
    "教堂北区": "North Church Quarter",
    "教堂南区": "South Church Quarter",
    "布客区": "Boutique",
}
MATERIAL_EN = {
    "gather_mistletoe": "Golden Mistletoe",
    "gather_electrocore": "Short-Lived Electro Core",
    "gather_whitesand": "Recyclable White Sand",
    "gather_snail": "Jar Snail",
}
REGION_ZH = {v.lower(): k for k, v in REGION_EN.items()}


def _split_name(name: str) -> tuple[str, str | None]:
    if name and "-" in name:
        base, region = name.rsplit("-", 1)
        return base.strip(), region.strip() or None
    return (name or "").strip(), None


def region_en(zh: str | None) -> str:
    if not zh:
        return ""
    return REGION_EN.get(zh, zh)


def material_en(item_id: str, zh: str = "") -> str:
    return MATERIAL_EN.get(item_id or "", zh or item_id or "")


def point_text(p: dict, key: str, lang: str = "zh") -> str:
    """Pick {'zh','en'} or plain string field, defaulting gracefully."""
    v = p.get(key)
    if isinstance(v, dict):
        return str(v.get(lang) or v.get("en") or v.get("zh") or "")
    return "" if v is None else str(v)


def route_name(route: dict, lang: str = "zh") -> str:
    return point_text(route, "name", lang) or route.get("id", "")


def route_region(route: dict, lang: str = "zh") -> str:
    return point_text(route, "region", lang)


def route_material(route: dict, lang: str = "zh") -> str:
    return point_text(route, "material", lang)


def site_source_labels(lang: str = "zh") -> dict[str, str]:
    if lang == "en":
        return {"gucia": "Gucia Library", "korv.top": "korv.top map",
                "both": "Gucia + korv.top"}
    return {"gucia": "Gucia Library", "korv.top": "korv.top 地图", "both": "Gucia + korv.top"}


# ------------------------------------------------------------------ site data
def _gucia_dir(gucia_dir: str | None = None) -> str:
    if gucia_dir:
        return gucia_dir
    try:
        from sc import config
        cfg = config.load()
        return str(cfg.get("gucia_dir") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def gucia_points(gucia_dir: str | None = None) -> tuple[list[dict], list[dict]]:
    """Return (gathers, pins) from the user's local Gucia Library, if present."""
    from tasks import gucia
    root = _gucia_dir(gucia_dir)
    if not root:
        raise FileNotFoundError("gucia_dir 未设置")
    lib = gucia.load_library(root)
    gathers = []
    for m in lib.get("gathers", []):
        name = m.get("name", "")
        base, region = _split_name(name)
        gathers.append({"id": m.get("id", ""), "name": name, "item": base,
                        "item_id": m.get("itemId", ""), "region": region,
                        "pos": (float(m["pos"][0]), float(m["pos"][1])),
                        "source": "gucia"})
    pins = []
    for p in lib.get("pins", []):
        _, region = _split_name(p.get("name", ""))
        pins.append({"id": p.get("id", ""), "name": p.get("name", ""),
                     "region": region,
                     "pos": (float(p["pos"][0]), float(p["pos"][1])),
                     "source": "gucia"})
    return gathers, pins


def korv_points() -> tuple[list[dict], list[dict]]:
    """Return (gathers, pins) from the bundled korv.top point JSON."""
    from sc import mapsite
    data = mapsite.load()
    gathers, pins = [], []
    for p in data.get("points", []):
        if not p.get("pos"):
            continue
        name = p.get("name", "")
        base, region = _split_name(name)
        item_id = p.get("item", "")
        if p.get("cat") == "gather":
            gathers.append({"id": p.get("id", ""), "name": name, "item": base,
                            "item_id": item_id, "region": region,
                            "pos": (float(p["pos"][0]), float(p["pos"][1])),
                            "source": "korv.top"})
        elif p.get("cat") == "explore" and (item_id == "explore_pin"
                                            or p.get("id", "").startswith("TP")):
            pins.append({"id": p.get("id", ""), "name": name, "region": region,
                         "pos": (float(p["pos"][0]), float(p["pos"][1])),
                         "source": "korv.top"})
    return gathers, pins


def site_catalog(source: str = "both", region: str | None = None,
                 material: str | None = None, gucia_dir: str | None = None
                 ) -> tuple[list[dict], list[dict], list[str]]:
    """Combine site sources.

    ``material`` accepts a Gucia item id, Chinese name, or English name.
    Returns (gathers, pins, source_errors); duplicate ids are merged with
    Gucia preferred because it carries the richer marker metadata.
    """
    errors: list[str] = []
    gathers: list[dict] = []
    pins: list[dict] = []
    want_sources = ["gucia", "korv.top"] if source in ("both", "all", "") else [source]
    for src in want_sources:
        try:
            if src == "gucia":
                gs, ps = gucia_points(gucia_dir)
            else:
                gs, ps = korv_points()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{src}: {e}")
            continue
        gathers.extend(gs)
        pins.extend(ps)
    # Gucia first (it was prepended first); keep first occurrence per id.
    dedup: dict[str, dict] = {}
    for g in gathers:
        dedup.setdefault(g["id"], g)
    gathers = list(dedup.values())
    dedup_p: dict[str, dict] = {}
    for p in pins:
        dedup_p.setdefault(p["id"], p)
    pins = list(dedup_p.values())
    if region:
        gathers = [g for g in gathers if g.get("region") == region]
        pins = [p for p in pins if p.get("region") == region]
    if material:
        key = material.strip().lower()
        gathers = [g for g in gathers
                   if g.get("item_id", "").lower() == key
                   or g.get("item", "").lower() == key
                   or material_en(g.get("item_id", ""), g.get("item", "")).lower() == key]
    return gathers, pins, errors


def suggest_cluster(gathers: list[dict], pins: list[dict], radius: float = 120.0) -> dict | None:
    """Pick the pin with the most matching plants inside ``radius``.

    This is a site-data planning hint only.  It deliberately does not claim
    the coordinates are reachable.
    """
    best = None
    for pin in pins:
        near = [g for g in gathers
                if math.dist(tuple(g["pos"]), tuple(pin["pos"])) <= radius]
        if not near:
            continue
        near.sort(key=lambda g: math.dist(tuple(g["pos"]), tuple(pin["pos"])))
        cand = {"pin": pin, "targets": near, "count": len(near),
                "nearest": math.dist(tuple(near[0]["pos"]), tuple(pin["pos"]))}
        score = (-cand["count"], cand["nearest"], pin.get("id", ""))
        if best is None or score < best[0]:
            best = (score, cand)
    return best[1] if best else None


def material_identity(item_id: str, zh: str = "") -> dict:
    return {"id": item_id, "zh": zh or item_id, "en": material_en(item_id, zh)}


def region_identity(zh: str) -> dict:
    return {"zh": zh, "en": region_en(zh)}


def draft_route(route_id: str, material: str, region: str, source: str = "both",
                radius: float = 120.0, gucia_dir: str | None = None) -> dict:
    """Build a *draft* route from site points (needs an in-game recording)."""
    gathers, pins, errors = site_catalog(source, region, material, gucia_dir)
    if not gathers:
        raise ValueError(f"未找到 {material} 在 {region} 的采集点")
    cluster = suggest_cluster(gathers, pins, radius)
    if not cluster:
        raise ValueError(f"{region} 没有位于采集点 {radius:g}px 内的思维图钉")
    pin, targets = cluster["pin"], cluster["targets"]
    g = targets[0]
    src_label = "gucia" if path_is_gucia(source, errors) else source
    route = {
        "schema": SCHEMA, "id": route_id,
        "name": {"zh": f"{g['item']} · {region}",
                 "en": f"{material_en(g.get('item_id', ''), g['item'])} · {region_en(region)}"},
        "material": material_identity(g.get("item_id", ""), g.get("item", "")),
        "region": region_identity(region),
        "source_sites": ["gucia", "korv.top"] if source in ("both", "all", "") else [source],
        "data_source_used": src_label,
        "teleport": {"pin_id": pin.get("id", ""), "pos": list(pin["pos"])},
        "recorded": False, "verified": False,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "expected": len(targets),
        "waypoints": [
            {"x": round(float(t["pos"][0]), 2), "y": round(float(t["pos"][1]), 2),
             "action": "pickup", "target_id": t.get("id", ""), "tolerance": 3.0}
            for t in targets
        ],
        "site_targets": [{"id": t.get("id", ""), "pos": list(t["pos"]),
                          "item": t.get("item", ""), "item_id": t.get("item_id", ""),
                          "source": t.get("source", "")}
                         for t in targets],
        "notes": {"zh": "站点数据草稿，未在游戏中录制，不能直接当作可行路线。",
                  "en": "Draft from site coordinates only; not yet walked in game."},
    }
    return route


def path_is_gucia(source: str, errors) -> bool:
    return source == "gucia" or (source in ("both", "all", "") and
                                 any(e.startswith("korv.top") for e in (errors or [])))


# ------------------------------------------------------------------ files
def route_path(route_id: str, directory: str = ROUTE_DIR) -> str:
    return os.path.join(directory, route_id + ".json")


def validate_route(route: Any) -> list[str]:
    errs: list[str] = []
    if not isinstance(route, dict):
        return ["route 不是 JSON 对象"]
    if route.get("schema") == 2:
        # v2 is defined/validated in sc.route_schema (pure module).  Keep v1
        # behavior below untouched so existing route files/tests remain valid.
        try:
            from sc import route_schema
            return list(route_schema.validate_route_v2(route))
        except Exception as e:  # noqa: BLE001
            return [f"route v2 校验失败: {e}"]
    if int(route.get("schema", SCHEMA)) != SCHEMA:
        errs.append(f"schema 应为 {SCHEMA}")
    rid = route.get("id")
    if not isinstance(rid, str) or not rid.strip():
        errs.append("缺少 id")
    for key in ("name", "material", "region"):
        if not isinstance(route.get(key), dict) or not route.get(key, {}).get("zh"):
            errs.append(f"缺少 {key}.zh")
    tp = route.get("teleport")
    if not isinstance(tp, dict) or not (isinstance(tp.get("pos"), (list, tuple))
                                        and len(tp["pos"]) == 2):
        errs.append("teleport.pos 应为 [x, y]")
    wps = route.get("waypoints")
    if not isinstance(wps, list) or not wps:
        errs.append("waypoints 不能为空")
    else:
        for i, wp in enumerate(wps):
            if not isinstance(wp, dict):
                errs.append(f"waypoints[{i}] 不是对象"); continue
            if not all(isinstance(wp.get(k), (int, float)) for k in ("x", "y")):
                errs.append(f"waypoints[{i}] 缺少数值 x/y")
            if wp.get("action") not in (None, "", "goto", "pickup"):
                errs.append(f"waypoints[{i}] 不支持的 action: {wp.get('action')}")
    return errs


def load_route(path_or_id: str, directory: str = ROUTE_DIR) -> dict:
    path = path_or_id if os.path.isfile(path_or_id) else route_path(path_or_id, directory)
    with open(path, encoding="utf-8") as f:
        route = json.load(f)
    errs = validate_route(route)
    if errs:
        raise ValueError(f"路线 {path} 无效: " + "; ".join(errs))
    return route


def list_routes(directory: str = ROUTE_DIR) -> list[dict]:
    out = []
    if not os.path.isdir(directory):
        return out
    for fn in sorted(os.listdir(directory)):
        if not fn.lower().endswith(".json"):
            continue
        try:
            r = load_route(os.path.join(directory, fn))
            r["_path"] = os.path.join(directory, fn)
            out.append(r)
        except Exception:  # noqa: BLE001 — a broken preset must not break the GUI
            continue
    out.sort(key=lambda r: (not bool(r.get("verified")), r.get("id", "")))
    return out


def save_route(route: dict, path: str | None = None) -> str:
    errs = validate_route(route)
    if errs:
        raise ValueError("路线无效: " + "; ".join(errs))
    path = path or route_path(route["id"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(route, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return path


def route_summary(route: dict, lang: str = "zh") -> str:
    if route.get("schema") == 2:
        targets = route.get("targets") or []
        picks = sum(1 for t in targets if isinstance(t, dict)
                    for s in (t.get("steps") or []) if isinstance(s, dict)
                    and s.get("op") == "pickup")
        tp = ((route.get("start") or {}).get("teleport") or {}).get("pin_id") or "无"
        ver = (route.get("verification") or {}).get("auto") or {}
        st = ver.get("status") if isinstance(ver, dict) else None
        if lang == "en":
            status = {"passed": "auto replay verified",
                      "failed": "auto replay failed"}.get(st, "auto replay not verified")
            return f"{picks} pickups · {len(targets)} targets · teleport {tp} · {status}"
        status = {"passed": "自动回放已验证",
                  "failed": "自动回放未通过"}.get(st, "尚未自动验证")
        return f"{picks} 个拾取动作 · {len(targets)} 个目标 · 传送 {tp} · {status}"
    n = len(route.get("waypoints", []))
    picks = sum(1 for w in route.get("waypoints", []) if w.get("action") == "pickup")
    tp = (route.get("teleport") or {}).get("pin_id", "?")
    verified = route.get("verified")
    auto_ok = route.get("auto_replay_verified", True)
    auto_walk = route.get("auto_replay_walk_verified", False)
    if lang == "en":
        if verified and not auto_ok and auto_walk:
            status = "picked live; cross-quarter teleport/walk replayed; pickup retest pending respawn"
        elif verified and not auto_ok:
            status = "picked live; preset replay pending"
        elif verified:
            status = "verified in game"
        else:
            status = "not verified"
        return f"{picks} pickups · {n} waypoints · teleport {tp} · {status}"
    if verified and not auto_ok and auto_walk:
        status = "已实机采集 · 跨区传送/走位已回放 · 拾取待刷新复测"
    elif verified and not auto_ok:
        status = "已实机采集 · 自动回放待复测"
    elif verified:
        status = "已实机验证"
    else:
        status = "未实机验证"
    return f"{picks} 个采集点 · {n} 个路径点 · 传送 {tp} · {status}"
