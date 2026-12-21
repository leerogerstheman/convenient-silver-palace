"""世界小地图定位（参考 BetterGI 地图追踪的“小地图识别”思路）。

只读左上角圆形小地图，与已旋转的地图底图局部 SIFT 匹配，反算玩家 Gucia 坐标。
不需要打开大地图。方向需要外部提示（最近一次大地图 SIFT 或上一定位）。

实机可行性（2026-12-21，1538×870）：
- `shots/research_now.png`（大地图定位真值约 3116.3,2212.6）小地图匹配 29–32 内点，
  小地图放大 2×、底图局部放大 1.5×；反算误差约 10 单位；单次仅需局部 SIFT。
- 小地图相对于 Gucia 底图有约 90° 旋转；估计仿射时为任意旋转，不依赖朝向。
- 仍缺：小地图黄色箭头朝向识别、全局首帧定位（先用大地图给 hint）、遮挡/过场画面降级。

用于 BetterGI 式“录路回放”：高频位置反馈 + 预先人工/工具录制的路径点与动作，
而不是从 2D 大地图直接 A* 生成街道、屋顶和楼梯路线。
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from sc import worldmap

# 1538×870 基准：小地图圆心/半径（左上圆形区域）
CENTER = (155.0, 121.0)
RADIUS = 68.0
UPSCALE = 2.0
LOCAL_RADIUS = 160.0       # 在 hint 周围取 ±160 Gucia 单位底图
MAP_SCALE = 1.5            # 底图局部放大倍数（与实测匹配尺度）
MIN_INLIERS = 8


def _crop_params(frame):
    h, w = frame.shape[:2]
    cx = CENTER[0] * w / 1538.0
    cy = CENTER[1] * h / 870.0
    r = RADIUS * w / 1538.0
    return cx, cy, r


def _mm_features(frame):
    cx, cy, r = _crop_params(frame)
    r = int(round(r))
    x0, y0 = int(round(cx)) - r, int(round(cy)) - r
    x1, y1 = x0 + 2 * r, y0 + 2 * r
    if x0 < 0 or y0 < 0 or x1 > frame.shape[1] or y1 > frame.shape[0]:
        return None
    mm = frame[y0:y1, x0:x1]
    mm = cv2.resize(mm, None, fx=UPSCALE, fy=UPSCALE, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(mm, cv2.COLOR_BGR2GRAY)
    mask = np.zeros_like(gray)
    cv2.circle(mask, (r * 2, r * 2), int(r * 2 * 0.86), 255, -1)
    cv2.circle(mask, (r * 2, r * 2), max(4, int(r * 2 * 0.16)), 0, -1)
    sift = cv2.SIFT_create(nfeatures=1200)
    kp, desc = sift.detectAndCompute(gray, mask)
    if desc is None or len(kp) < 6:
        return None
    return sift, kp, desc, r * 2


def locate(frame, hint, radius: float = LOCAL_RADIUS, min_inliers: int = MIN_INLIERS):
    """由世界小地图定位；hint=(x,y) 为当前大致 Gucia 坐标。失败返回 None。"""
    if frame is None or hint is None or len(frame.shape) < 2:
        return None
    try:
        feats = _mm_features(frame)
        if not feats:
            return None
        sift, kp2, d2, mm_center = feats
        ext = worldmap.rotated_map()
        x0 = int(round(hint[0] - radius))
        y0 = int(round(hint[1] - radius))
        x1, y1 = x0 + int(2 * radius), y0 + int(2 * radius)
        H, W = ext.shape[:2]
        if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
            return None
        crop = ext[y0:y1, x0:x1]
        crop = cv2.resize(crop, None, fx=MAP_SCALE, fy=MAP_SCALE, interpolation=cv2.INTER_AREA)
        gray2 = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        kp1, d1 = sift.detectAndCompute(gray2, None)
        if d1 is None or len(kp1) < 6:
            return None
        matches = cv2.BFMatcher(cv2.NORM_L2).knnMatch(d2, d1, k=2)
        good = [m for m, n in matches if m.distance < 0.72 * n.distance]
        if len(good) < min_inliers:
            return None
        p_mm = np.float32([kp2[m.queryIdx].pt for m in good])
        p_map = np.float32([kp1[m.trainIdx].pt for m in good])
        M, inl = cv2.estimateAffinePartial2D(p_mm, p_map, method=cv2.RANSAC,
                                             ransacReprojThreshold=3.0, maxIters=5000)
        if M is None or inl is None:
            return None
        inliers = int(inl.sum())
        if inliers < min_inliers:
            return None
        q = M @ np.array([float(mm_center), float(mm_center), 1.0])
        # 还原底图放大与局部裁剪，得到 Gucia 坐标
        gx = x0 + q[0] / MAP_SCALE
        gy = y0 + q[1] / MAP_SCALE
        if not (math.isfinite(gx) and math.isfinite(gy)):
            return None
        rot = math.degrees(math.atan2(M[1, 0], M[0, 0]))
        scale = math.hypot(M[0, 0], M[1, 0])
        return {"x": float(gx), "y": float(gy), "inliers": inliers,
                "good": len(good), "rotation": rot, "scale": scale}
    except Exception:  # noqa: BLE001
        return None
