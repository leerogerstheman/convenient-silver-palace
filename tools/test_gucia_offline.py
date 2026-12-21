"""Gucia Library 本地读取/采集簇规划离线测试。
使用 logs/gucia（玩家本地解压数据，不随工具发行）；缺失则跳过解析断言。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tasks import gucia

ok = True


def check(cond, msg):
    global ok
    print(("  ok  " if cond else "  FAIL") + " " + msg)
    if not cond:
        ok = False


# JS 常量提取
c = gucia._extract_js_consts('const A = {"x":[1,2]}; // c\nconst B = ["一","二"];\n')
check(c.get("A") == {"x": [1, 2]} and c.get("B") == ["一", "二"], f"JS 常量解析 {c}")
check(gucia.region_of("金枝槲寄生-桥前区") == "桥前区", "region_of 后缀")
check(gucia.region_of("没有区域") is None, "region_of 无后缀")

GUCIA = os.path.join(ROOT, "logs", "gucia")
if not os.path.isfile(os.path.join(GUCIA, "data.js")):
    print("  skip 本地没有 logs/gucia/data.js（发行包不带 Gucia 数据）；仅跑纯函数测试")
else:
    lib = gucia.load_library(GUCIA)
    s = gucia.summary(lib)
    print("  summary", s)
    check(s["markers"] >= 1500 and s["pins"] == 35, f"点位/图钉数量 {s}")
    check(s["gathers"] >= 400, f"采集物数量 {s['gathers']}")
    check(s["regions"] >= 12 and s["routes"] >= 12, "区域与路线解析")
    clusters = gucia.gather_clusters(lib, max_dist=40)
    c201 = [x for x in clusters if x["pin_id"] == "TP0201"]
    check(bool(c201) and c201[0]["count"] == 3 and c201[0]["items"].get("金枝槲寄生") == 3,
          f"TP0201 40px 内有 3 个金枝槲寄生：{c201[0] if c201 else None}")
    c0402 = [x for x in gucia.gather_clusters(lib, max_dist=200) if x["pin_id"] == "TP0402"]
    check(bool(c0402) and c0402[0]["count"] >= 1, "TP0402 200px 内能找到采集物")
    c_lin = gucia.gather_clusters(lib, max_dist=200, region="临河区")
    check(all(x["region"] == "临河区" for x in c_lin), "region 过滤")
    mp = gucia.to_map_points(lib)
    check(len(mp["points"]) == s["markers"] and mp["width"] == 6144, "转地图点位结构")
    # Gucia 本地点位是只读数据，绝不能写回我们的 data/map_points.json
    check(not os.path.exists(os.path.join(GUCIA, "map_points.json")), "不写回/不混入默认数据")

print("\nALL GUCIA OFFLINE TESTS OK" if ok else "\nSOME GUCIA TESTS FAILED")
sys.exit(0 if ok else 1)
