"""Collectible map data (korv.top 白银城全收集地图) + simple route ordering."""
from __future__ import annotations

import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "map_points.json")
IMAGE = os.path.join(ROOT, "data", "map.webp")

CAT_NAMES = {
    "chest": "宝箱",
    "explore": "探索点",
    "gather": "采集物",
    "collect": "收集品",
}


def load() -> dict:
    if not os.path.exists(DATA):
        return {"width": 6144, "height": 4096, "points": []}
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def points(cat: str | None = None, data: dict | None = None) -> list[dict]:
    data = data or load()
    pts = data.get("points", [])
    if cat:
        return [p for p in pts if p.get("cat") == cat]
    return pts


def stats(data: dict | None = None) -> dict[str, int]:
    data = data or load()
    out: dict[str, int] = {}
    for p in data.get("points", []):
        out[p.get("cat", "?")] = out.get(p.get("cat", "?"), 0) + 1
    return out


def nearest_route(pts: list[dict], start: tuple[float, float] | None = None,
                  limit: int = 30) -> list[dict]:
    """Greedy nearest-neighbour ordering — good enough as a starting route."""
    pts = [p for p in pts if p.get("pos")]
    if not pts:
        return []
    if start is None:
        start = tuple(pts[0]["pos"])
    remaining = pts[:]
    route = []
    cur = start
    for _ in range(min(limit, len(remaining))):
        nxt = min(remaining, key=lambda p: (p["pos"][0] - cur[0]) ** 2 + (p["pos"][1] - cur[1]) ** 2)
        route.append(nxt)
        remaining.remove(nxt)
        cur = tuple(nxt["pos"])
    return route


def route_length(route: list[dict]) -> float:
    total = 0.0
    for a, b in zip(route, route[1:]):
        total += math.dist(a["pos"], b["pos"])
    return total


def summary_lines(data: dict | None = None) -> list[str]:
    data = data or load()
    st = stats(data)
    lines = [f"地图点位 {len(data.get('points', []))} 个：" +
             "，".join(f"{CAT_NAMES.get(k, k)} {v}" for k, v in sorted(st.items()))]
    return lines
