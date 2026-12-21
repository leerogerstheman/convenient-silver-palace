"""P0 自动采集离线测试：物品提示识别、WASD 速度分解、采集点位加载。"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks import gather

ok = True


def check(cond, msg):
    global ok
    print(("  ok  " if cond else "  FAIL") + " " + msg)
    if not cond:
        ok = False


# 采集物获得提示：OCR 把“槲”读成“栅”也要识别；常驻“抓取/观察”不能误报
check(gather.has_pickup_toast("Alt | 金枝栅寄生X1 | 抓取 | 观察"), "金枝槲寄生 OCR 误读成 栅")
check(gather.has_pickup_toast("金枝槲寄生 x1"), "金枝槲寄生 x1")
check(gather.has_pickup_toast("可回收白砂 x2"), "可回收白砂")
check(gather.has_pickup_toast("短效电激核心 x1 | 抓取"), "短效电激核心")
check(not gather.has_pickup_toast("脱轨 | 抓取 | 观察 | 召唤马匹V"), "常驻按键不误报")

# 速度分解：vel 为当前朝向 W 的速度（Gucia 单位/秒）；A = (fy,-fx)
vel = (-11.5, 3.7)
d = gather.move_durations(vel, vel)
check(abs(d["w_sec"] - 1.0) < 1e-6 and d["w_key"] == "w" and d["a_sec"] < 1e-6, f"前走={d}")
d = gather.move_durations((-vel[0], -vel[1]), vel)
check(abs(d["w_sec"] - 1.0) < 1e-6 and d["w_key"] == "s", "后退=S")
left = (vel[1], -vel[0])
d = gather.move_durations(left, vel)
check(abs(d["a_sec"] - 1.0) < 1e-6 and d["a_key"] == "a", "左移=A")
d = gather.move_durations((-left[0], -left[1]), vel)
check(abs(d["a_sec"] - 1.0) < 1e-6 and d["a_key"] == "d", "右移=D")
# 任意位移可分解回原向量
delta = (17.0, -9.5)
d = gather.move_durations(delta, vel)
f = vel
l = left
rx = d["wd"] * f[0] + d["ad"] * l[0]
ry = d["wd"] * f[1] + d["ad"] * l[1]
check(abs(rx - delta[0]) < 1e-6 and abs(ry - delta[1]) < 1e-6, "速度分解可准确还原位移")

pts = gather.load_gather_points()
check(len(pts) >= 390, f"自带采集点位 {len(pts)} 个")
check(any(p["region"] == "桥前区" for p in pts), "包含桥前区采集物")
check(len([p for p in pts if p["region"] == "桥前区"]) >= 40, "桥前区采集物数量")
print("\nALL GATHER OFFLINE TESTS OK" if ok else "\nSOME GATHER TESTS FAILED")
sys.exit(0 if ok else 1)
