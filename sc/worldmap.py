"""游戏大地图 ↔ Gucia 平面坐标标定（SIFT）。

实机 + SIFT 结论（2026-12-20，1538×870）：
- 把 `data/map.webp` 顺时针旋转 90° 后与游戏城市地图截图做 SIFT+单应；
- 单应 H 直接以 Gucia 平面坐标（本工具 data/map_points.json 的 pos）为输入、
  输出游戏地图截图上的像素坐标；玩家箭头在地图页中心 ≈ (768,435)。
- 实测 TP0201(3316.4,2265.5) / TP0202(3304.4,1823.0) 投影与地图蓝四角星
  误差 <3px；反算玩家 Gucia 坐标与手工移动/SIFT 估计一致。
- 需要：游戏地图处于城市视图、正常缩放（打开地图后默认），截图来自当前游戏窗口。
"""
from __future__ import annotations

import math
import os
import threading

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_WEBP = os.path.join(ROOT, "data", "map.webp")
PLAYER_CENTER = (768.0, 435.0)

_LOCK = threading.Lock()
_EXT = {"img": None, "sift": None, "kp": None, "desc": None}


def _ext_features():
    """懒加载旋转后的外部地图及其 SIFT 特征（跨调用缓存）。"""
    with _LOCK:
        if _EXT["desc"] is not None:
            return _EXT["kp"], _EXT["desc"]
        if not os.path.isfile(MAP_WEBP):
            raise FileNotFoundError(f"缺少地图底图：{MAP_WEBP}")
        img = cv2.imread(MAP_WEBP)
        if img is None:
            raise RuntimeError("读取地图底图失败")
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        sift = cv2.SIFT_create(nfeatures=4000)
        kp, desc = sift.detectAndCompute(gray, None)
        if desc is None or not kp:
            raise RuntimeError("无法从地图底图提取 SIFT 特征")
        _EXT.update({"img": img, "sift": sift, "kp": kp, "desc": desc})
        return kp, desc


def rotated_map():
    """已按实机同方向旋转的地图底图（Gucia 坐标 = 该图像素坐标）。"""
    _ext_features()
    return _EXT["img"]


def align(frame) -> dict | None:
    """对齐游戏地图截图；返回 {'H','inliers','good'} 或 None。

    H：3×3，把 Gucia 平面坐标映射到截图坐标；输入需为 BGR uint8 帧。
    """
    if frame is None or getattr(frame, "shape", (0, 0))[0] < 200:
        return None
    try:
        kp1, desc1 = _ext_features()
        sift = _EXT["sift"]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        kp2, desc2 = sift.detectAndCompute(gray, None)
        if desc2 is None or not kp2:
            return None
        matches = cv2.BFMatcher(cv2.NORM_L2).knnMatch(desc1, desc2, k=2)
        good = [m for m, n in matches if m.distance < 0.75 * n.distance]
        if len(good) < 15:
            return None
        pts1 = np.float32([kp1[m.queryIdx].pt for m in good])
        pts2 = np.float32([kp2[m.trainIdx].pt for m in good])
        H, mask = cv2.findHomography(pts1, pts2, cv2.RANSAC, 5.0)
        if H is None or mask is None:
            return None
        inliers = int(mask.sum())
        if inliers < 20:
            return None
        return {"H": H, "inliers": inliers, "good": len(good)}
    except Exception:  # noqa: BLE001
        return None


def locate(frame, center=PLAYER_CENTER) -> dict | None:
    """由已打开的城市地图截图反算玩家 Gucia 坐标。"""
    a = align(frame)
    if not a:
        return None
    try:
        H = a["H"]
        Hi = np.linalg.inv(H)
        q = Hi @ np.array([float(center[0]), float(center[1]), 1.0])
        x, y = float(q[0] / q[2]), float(q[1] / q[2])
        if not (math.isfinite(x) and math.isfinite(y)) or not (-2000 < x < 9000 and -2000 < y < 8000):
            return None
        out = dict(a)
        out.update({"x": x, "y": y})
        return out
    except Exception:  # noqa: BLE001
        return None


def project(align_result: dict, pos) -> tuple[float, float] | None:
    """Gucia 坐标 → 截图像素（供调试/可视化）。"""
    try:
        H = align_result["H"]
        q = H @ np.array([float(pos[0]), float(pos[1]), 1.0])
        return float(q[0] / q[2]), float(q[1] / q[2])
    except Exception:  # noqa: BLE001
        return None
