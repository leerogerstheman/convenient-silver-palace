"""P0 自动采集离线测试：物品提示识别、WASD 速度分解、采集点位加载。"""
import math
import os
import sys
from unittest import mock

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

# BetterGI 式小地图局部定位：能命中时不用开大地图；识别点跳动过大时回退。
class _FakeLive:
    def frame(self):
        return None


g = object.__new__(gather.GatherCollector)
g.L = _FakeLive()
g.fixed_region = None
with mock.patch.object(gather.minimap, "locate",
                       return_value={"x": 12.0, "y": -3.0, "inliers": 14}):
    got = g._locate_fast((10.0, 0.0))
check(got["source"] == "minimap" and got["x"] == 12.0, "小地图定位直接命中")
g._map_position = lambda debug_name=None: {"x": 99.0, "y": 99.0, "source": "map"}
with mock.patch.object(gather.minimap, "locate",
                       return_value={"x": 500.0, "y": 500.0, "inliers": 20}):
    got = g._locate_fast((0.0, 0.0))
check(got["source"] == "map", "小地图误跳过大时回退大地图")
with mock.patch.object(gather.minimap, "locate", return_value=None):
    got = g._locate_fast((0.0, 0.0))
check(got["source"] == "map", "小地图无匹配时回退大地图")


# 2026-12-26：严格获得行（物品名后紧跟 xN），用于等待延迟提示并避免把场景 OCR 当拾取
check(gather.has_pickup_quantity_toast("Alt | 金枝栅寄生X1 | 抓取"), "严格提示：金枝槲寄生 X1")
check(gather.has_pickup_quantity_toast("小罐螺 x 1 | 护盾"), "严格提示：小罐螺 x 1（允许空格）")
check(gather.has_pickup_quantity_toast("可回收白砂×2"), "严格提示：全角乘号")
check(not gather.has_pickup_quantity_toast("金枝槲寄生 | 抓取 | 观察"), "只有物品名/常驻提示不算数量获得行")
check(not gather.has_pickup_quantity_toast("代理的寻宝冒险 | 661m | 小罐螺"), "任务/场景文字不误报")

# 城市地图 OCR 指纹：收集进度只认 /240，不能把菜单 215/4575 当地图
from tasks import teleport as _teleport
check(_teleport.map_page_visible("丰草区 | 探索度19.48% | 滨河公园"), "地图含探索度")
check(_teleport.map_page_visible("福荣区 | 63/240+ | 及时报亭 | 美食"), "地图 OCR 漏读探索度但含 /240+")
check(not _teleport.map_page_visible("4:59 | 危情等级 | 声望 | 215/4575 | 城中大事 | 待办事项"), "ESC 菜单不是地图")
check(not _teleport.map_page_visible("召唤马匹V | 抓取 | 观察 | 跳跃"), "世界 HUD 不是地图")

# 拾取提示延迟：模拟按 F 后前 4 次 OCR 尚未出现、第 5 次（约 2.5s）才出现 x1
class _FakeG:
    def key_down(self, *_): pass
    def key_up(self, *_): pass
class _DelayedLive:
    def __init__(self):
        self.g = _FakeG(); self.pressed = 0; self.after = 0
    def press(self, k):
        if k == "f": self.pressed += 1
    def text(self):
        if self.pressed == 0: return "Alt | 抓取 | 观察 | 召唤马匹V"
        self.after += 1
        return "Alt | 小罐螺 x1 | 抓取" if self.after >= 5 else "Alt | 抓取 | 观察"
col = object.__new__(gather.GatherCollector)
col.L = _DelayedLive(); col.log = lambda *a: None
col._to_world = lambda *a, **k: True
with mock.patch.object(gather.time, "sleep", lambda s: None):
    check(col._pickup() is True and col.L.pressed == 1, "延迟 2.5s 的 x1 提示仍判定拾取成功（延长等待）")

pts = gather.load_gather_points()
check(len(pts) >= 390, f"自带采集点位 {len(pts)} 个")
check(any(p["region"] == "桥前区" for p in pts), "包含桥前区采集物")
check(len([p for p in pts if p["region"] == "桥前区"]) >= 40, "桥前区采集物数量")
print("\nALL GATHER OFFLINE TESTS OK" if ok else "\nSOME GATHER TESTS FAILED")
sys.exit(0 if ok else 1)
