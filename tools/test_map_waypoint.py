"""地图图钉识别离线测试：蓝色四角星（竖长）被识别，普通蓝色事件方块被排除。"""
import os
import sys
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks.teleport import MapTeleport

img = np.zeros((870, 1538, 3), dtype=np.uint8)
# 思维图钉样式：约 19×24 竖长蓝色四角星
star = np.array([[109, 91], [113, 101], [119, 105], [113, 109],
                 [109, 119], [105, 109], [99, 105], [105, 101]], dtype=np.int32)
cv2.fillPoly(img, [star], (255, 220, 140))  # BGR 蓝青色
# 普通蓝色事件图标：约 23×23 圆角方块
cv2.rectangle(img, (300, 100), (322, 122), (220, 150, 90), -1)
# 一个更大的蓝色方块（模拟页面其他蓝色按钮），不应被当前宽高/面积过滤意外命中
cv2.rectangle(img, (600, 100), (700, 200), (255, 120, 50), -1)
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

pts = MapTeleport.find_waypoints(img)
print("waypoints:", pts)
star_ok = any(abs(p[0] - 109) <= 2 and abs(p[1] - 106) <= 2 for p in pts)
block_bad = any(abs(p[0] - 311) <= 2 and abs(p[1] - 111) <= 2 for p in pts)
big_bad = any(abs(p[0] - 650) <= 2 for p in pts)
print("star_ok", star_ok, "block_bad", block_bad, "big_bad", big_bad)
ok = star_ok and not block_bad and not big_bad
print("MAP WAYPOINT SHAPE TEST OK" if ok else "MAP WAYPOINT SHAPE TEST FAILED")
sys.exit(0 if ok else 1)
