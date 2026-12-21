"""小地图定位离线测试（对照大地图定位真值）。"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sc.vision import imread
from sc import minimap

CASES = [
    # 文件, 大地图/步测真值, hint, 允许误差
    (os.path.join(ROOT, "shots", "research_now.png"), (3116.3, 2212.6), (3116.3, 2212.6), 22.0),
    (os.path.join(ROOT, "shots", "p0_third2_0.png"), (3269.0, 1810.5), (3260.2, 1814.7), 25.0),
    (os.path.join(ROOT, "shots", "p0_d2_f0.png"), (3292.5, 1807.0), (3300.1, 1835.8), 30.0),
]
ok = True
for path, truth, hint, tol in CASES:
    if not os.path.isfile(path):
        print("  skip", os.path.basename(path)); continue
    res = minimap.locate(imread(path), hint)
    if not res:
        print("  FAIL no-locate", os.path.basename(path)); ok = False; continue
    dist = ((res["x"] - truth[0]) ** 2 + (res["y"] - truth[1]) ** 2) ** 0.5
    good = dist <= tol
    ok = ok and good
    print(("  ok  " if good else "  FAIL") +
          f" {os.path.basename(path)}: ({res['x']:.1f},{res['y']:.1f}) 真值约({truth[0]},{truth[1]}) "
          f"误差 {dist:.1f} inliers={res['inliers']} rot={res['rotation']:.1f} scale={res['scale']:.2f}")
# 黑帧不应误报
res = minimap.locate(np.zeros((870, 1538, 3), dtype=np.uint8), (3116, 2213))
print(("  ok  " if res is None else "  FAIL") + " 黑帧返回 None")
ok = ok and res is None
print("\nMINIMAP TRACKER TESTS OK" if ok else "\nMINIMAP TRACKER TESTS FAILED")
sys.exit(0 if ok else 1)
