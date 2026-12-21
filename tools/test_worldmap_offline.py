"""离线：用真实地图截图验证 SIFT 标定（玩家坐标/Target 投影）。"""
import sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sc.vision import imread
from sc import worldmap

ok = True


def check(cond, msg):
    global ok
    print(("  ok  " if cond else "  FAIL") + " " + msg)
    if not cond:
        ok = False


cur = os.path.join(ROOT, "shots", "p0_map_after_walk.png")
if not os.path.isfile(cur):
    print("  skip 缺少 shots/p0_map_after_walk.png")
else:
    a = worldmap.locate(imread(cur))
    check(a is not None, f"align+locate: {None if not a else (round(a['x'], 1), round(a['y'], 1), a['inliers'])}")
    if a:
        check(abs(a["x"] - 3301.2) < 3 and abs(a["y"] - 2299.9) < 3,
              f"已知玩家坐标(3301.2,2299.9)，实际 ({a['x']:.1f},{a['y']:.1f})")
        p = worldmap.project(a, (3316.4, 2265.5))   # TP0201
        check(p and abs(p[0] - 722.0) < 5 and abs(p[1] - 414.8) < 5,
              f"TP0201 应投影到 (722,415)，实际 {p}")
        p2 = worldmap.project(a, (3304.4, 1823.0))  # TP0202
        check(p2 and abs(p2[0] - 169.1) < 5 and abs(p2[1] - 429.8) < 5,
              f"TP0202 应投影到 (169,430)，实际 {p2}")

# 低级防护：空帧/纯色帧不应误报
import numpy as np
check(worldmap.locate(np.zeros((870, 1538, 3), dtype=np.uint8)) is None, "黑帧返回 None")
print("\nWORLDMAP SIFT TESTS OK" if ok else "\nWORLDMAP SIFT TESTS FAILED")
sys.exit(0 if ok else 1)
