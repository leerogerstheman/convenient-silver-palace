"""Gucia Library（Hyperlayer / 五号）本地数据读取与采集规划。

Gucia Library 是**浏览器地图**，不是游戏自动化接口：它提供点位、路线与进度勾选，
但不提供“走到点位/自动采集”的执行能力。本模块只读取玩家自己下载解压的
Gucia Library 目录（data.js / surface-routes.js），不联网、不修改其文件，
也不把它的数据/美术素材打进本工具安装包。

数据版权说明（Gucia README）：`data.js` 等点位/路线数据不在其代码许可
（MulanPSL-1.0）内，游戏底图/截图/角色图也不授权转载；本工具只在本机
按用户指定的目录读取，属于本地互操作，不随包分发。
"""
from __future__ import annotations

import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ JS 常量读取
def _extract_js_consts(text: str) -> dict:
    """把 `const X = {...};` / `[...]` 字面量提取为 Python 对象。

    Gucia 的 data.js / surface-routes.js 里的字面量是严格 JSON（双引号字符串、
    无尾逗号），只是包在 JS const 里；这里做一个括号配平后 json.loads。
    """
    out = {}
    for m in re.finditer(r"(?m)^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*", text):
        name, start = m.group(1), m.end()
        depth, i, quote, esc = 0, start, None, False
        while i < len(text):
            ch = text[i]
            if quote:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == quote:
                    quote = None
            else:
                if ch in ("'", '"'):
                    quote = ch
                elif ch in "[{":
                    depth += 1
                elif ch in "]}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
            i += 1
        frag = text[start:i].strip().rstrip(";").strip()
        try:
            out[name] = json.loads(frag)
        except Exception:  # noqa: BLE001 — 不是 JSON 字面量就跳过
            continue
    return out


def region_of(name: str) -> str | None:
    """'金枝槲寄生-桥前区' → '桥前区'；无后缀返回 None。"""
    if not name or "-" not in name:
        return None
    return name.rsplit("-", 1)[-1].strip() or None


# ------------------------------------------------------------------ 读取
def load_library(path: str) -> dict:
    """读取 Gucia Library 目录（或 data.js 路径）。

    返回 {root, markers, pins, gathers, categories, items, routes, regions}；
    文件缺失/格式不符时抛 ValueError，调用方应捕获并提示用户选择正确目录。
    """
    if not path:
        raise ValueError("没有指定 Gucia Library 目录")
    p = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(p):
        p = os.path.dirname(p)
    data_path = os.path.join(p, "data.js")
    if not os.path.isfile(data_path):
        raise ValueError(f"目录里没有 data.js：{p}（请选择解压后的 Gucia Library 玩家包根目录）")
    with open(data_path, encoding="utf-8-sig") as f:
        consts = _extract_js_consts(f.read())
    markers = consts.get("markersData")
    categories = consts.get("categories")
    if not isinstance(markers, list) or not isinstance(categories, list):
        raise ValueError("data.js 里没有 markersData/categories，可能不是 Gucia Library 数据或版本不兼容")
    markers = [m for m in markers if isinstance(m, dict) and m.get("pos")]
    items = {}
    for c in categories:
        for it in (c.get("items") or []):
            if isinstance(it, dict) and it.get("id"):
                items[it["id"]] = {"name": it.get("name", it["id"]),
                                   "category": c.get("name", ""), "cat": c.get("id", "")}
    pins = [m for m in markers
            if m.get("categoryId") == "explore" and m.get("itemId") == "explore_pin"]
    gathers = [m for m in markers if m.get("categoryId") == "gather"]
    routes = {}
    rp = os.path.join(p, "surface-routes.js")
    if os.path.isfile(rp):
        try:
            with open(rp, encoding="utf-8-sig") as f:
                routes = _extract_js_consts(f.read()).get("SURFACE_ROUTES", {}) or {}
        except Exception:  # noqa: BLE001
            routes = {}
    regions = sorted({region_of(m.get("name", "")) for m in markers} - {None})
    return {"root": p, "markers": markers, "pins": pins, "gathers": gathers,
            "categories": categories, "items": items, "routes": routes,
            "regions": regions, "width": 6144, "height": 4096}


# ------------------------------------------------------------------ 采集规划
def gather_clusters(lib: dict, max_dist: float = 120.0, region: str | None = None,
                    min_count: int = 1) -> list[dict]:
    """按【最近图钉】聚合周围采集物，返回可走的采集小簇（不涉及寻路）。

    每个簇：{pin_id, pin_name, region, pos, count, nearest, items, gathers}
    按 (数量多→少, 最近距离近→远, 图钉名) 排序；只保留 count >= min_count。
    """
    items = lib.get("items", {})
    out = []
    for pin in lib.get("pins", []):
        preg = region_of(pin.get("name", ""))
        if region and preg != region:
            continue
        px, py = pin["pos"][0], pin["pos"][1]
        near = []
        for g in lib.get("gathers", []):
            gx, gy = g["pos"][0], g["pos"][1]
            d = math.hypot(px - gx, py - gy)
            if d <= max_dist:
                it = items.get(g.get("itemId", ""), {})
                nm = g.get("name") or it.get("name") or g.get("itemId", "?")
                short = nm.rsplit("-", 1)[0] if "-" in nm else nm
                near.append({"id": g.get("id"), "name": nm, "item": short,
                             "itemId": g.get("itemId"), "pos": [gx, gy], "dist": round(d, 1)})
        if len(near) < min_count:
            continue
        near.sort(key=lambda x: x["dist"])
        cnt = {}
        for n in near:
            cnt[n["item"]] = cnt.get(n["item"], 0) + 1
        out.append({"pin_id": pin.get("id"), "pin_name": pin.get("name", ""),
                    "region": preg, "pos": [px, py], "count": len(near),
                    "nearest": near[0]["dist"], "items": cnt, "gathers": near,
                    "max_dist": max_dist})
    out.sort(key=lambda c: (-c["count"], c["nearest"], c["pin_name"]))
    return out


def cluster_lines(clusters: list[dict], limit: int = 12) -> list[str]:
    lines = []
    for c in clusters[:limit]:
        its = "、".join(f"{k}×{v}" for k, v in c["items"].items())
        lines.append(f"[{c['region']}] {c['pin_name']} ({c['pin_id']})："
                     f"{c['count']} 个（最近 {c['nearest']}px）— {its}")
    return lines


def to_map_points(lib: dict) -> dict:
    """把 Gucia 点位转成本工具地图页的 {width,height,points[]} 结构（仅内存）。"""
    cat_ok = {"chest", "explore", "gather", "collect"}
    pts = []
    for m in lib.get("markers", []):
        name = m.get("name", "")
        cat = m.get("categoryId", "explore")
        if cat not in cat_ok:
            cat = "explore"
        pts.append({"id": m.get("id", ""), "cat": cat, "item": m.get("itemId", ""),
                    "name": name, "pos": list(m["pos"]), "region": region_of(name),
                    "image": m.get("image", ""), "note": m.get("note", "")})
    return {"width": lib.get("width", 6144), "height": lib.get("height", 4096),
            "points": pts, "source": "gucia", "root": lib.get("root", "")}


def summary(lib: dict) -> dict:
    return {"root": lib["root"], "markers": len(lib["markers"]),
            "gathers": len(lib["gathers"]), "pins": len(lib["pins"]),
            "regions": len(lib["regions"]), "routes": len(lib.get("routes", {}))}
