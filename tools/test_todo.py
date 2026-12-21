"""离线自测：城中漫游 OCR 解析 + 抽卡 enrich/CSV（不需要游戏）。"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sc.vision import Ocr, imread
from tasks import gacha, todo

ok = True


def check(cond, msg):
    global ok
    print(("  ok  " if cond else "  FAIL") + " " + msg)
    if not cond:
        ok = False


def ocr_items(path):
    img = imread(path)
    return Ocr().read(img, min_score=0.35)


root = os.path.join(ROOT, "shots")

# --- 1) 合成 items
items = [
    ("领取1次房产证券", 1.0, (511, 271, 149, 24)),
    ("+30", 1.0, (1072, 295, 44, 27)),
    ("领取", 1.0, (1236, 295, 59, 33)),
    ("进度1/1", 1.0, (481, 328, 93, 31)),
    ("累计消耗150点精力", 1.0, (522, 406, 173, 26)),
    ("+60", 1.0, (1072, 430, 45, 27)),
    ("前往", 1.0, (1237, 430, 60, 33)),
    ("进度0/150", 1.0, (492, 463, 113, 24)),
    ("23小时45分", 1.0, (1293, 732, 91, 26)),
    ("100", 1.0, (324, 277, 35, 23)),
    ("50", 1.0, (264, 629, 48, 46)),
]
d = todo.parse_roaming(items)
check(d.get("points") == 50, f"左下活跃度 50（不误取节点 100）-> {d.get('points')}")
check(len(d["tasks"]) == 2, f"合成 2 条 -> {len(d['tasks'])}")
check(d["tasks"][0]["name"] == "领取1次房产证券" and d["tasks"][0]["cur"] == 1
      and d["tasks"][0]["reward"] == "+30" and d["tasks"][0]["state"] == "领取", f"第 1 条 -> {d['tasks'][0]}")
check(d["tasks"][1]["state"] == "前往" and d["tasks"][1]["total"] == 150, f"第 2 条 -> {d['tasks'][1]}")
check(d["countdown"] == "23 小时 45 分", f"倒计时 -> {d['countdown']!r}")

# --- 2) 真实截图
for fn, n in (("after_train_roaming.png", 3), ("todo_roaming.png", 3)):
    p = os.path.join(root, fn)
    if not os.path.exists(p):
        print("  (skip", fn, ")")
        continue
    its = ocr_items(p)
    dd = todo.parse_roaming(its)
    print("  ", fn, "->", [(t["name"], f"{t['cur']}/{t['total']}", t["reward"], t["state"]) for t in dd["tasks"]])
    check(len(dd["tasks"]) == n, f"{fn}: {n} 条 -> {len(dd['tasks'])}")

# --- 3) gacha.enrich：since 计算
recs = [
    {"type": "动机", "name": "a", "banner": "限时剧目", "time": "2026-01-01 00:00:00", "color": "", "n": 0},
    {"type": "动机", "name": "b", "banner": "限时剧目", "time": "2026-01-01 00:00:01", "color": "", "n": 0},
    {"type": "角色", "name": "c", "banner": "限时剧目", "time": "2026-01-01 00:00:02", "color": "gold", "n": 0},
    {"type": "动机", "name": "d", "banner": "限时剧目", "time": "2026-01-01 00:00:03", "color": "", "n": 0},
    {"type": "动机", "name": "e", "banner": "限时剧目", "time": "2026-01-01 00:00:04", "color": "purple", "n": 0},
    {"type": "动机", "name": "x", "banner": "固定剧目", "time": "2026-01-01 00:00:05", "color": "", "n": 0},
]
en = gacha.enrich(recs)
check([r["name"] for r in en] == ["x", "e", "d", "c", "b", "a"], f"倒序 -> {[r['name'] for r in en]}")
by = {r["name"]: r for r in en}
check((by["a"]["since"], by["b"]["since"], by["c"]["since"], by["d"]["since"], by["e"]["since"], by["x"]["since"])
      == (1, 2, 3, 1, 2, 1), "since 按卡池分别计算")
check(by["c"]["rarity"] == 5 and by["e"]["rarity"] == 4 and by["a"]["rarity"] == 0, "rarity 映射")

with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "g.csv")
    gacha.export_csv(recs, p)
    txt = open(p, encoding="utf-8-sig").read()
    check("时间" in txt and "c" in txt and "5★" in txt, "CSV 导出")
    check(txt.count("\n") >= 7, "CSV 行数")

# --- 4) 用真实存档跑 enrich
hist = gacha.load_history()
if hist.get("records"):
    en2 = gacha.enrich(hist["records"])
    check(len(en2) == len(hist["records"]), f"真实存档 {len(en2)} 条 enrich 不丢")
    since = {r["name"]: r["since"] for r in en2 if r.get("color") == "gold"}
    print("   金色记录 since:", since)

# --- 5) 滚动翻页合并（2026-12-22 实机：首屏只显示 3 条，送礼任务在第 4 行）
from tasks.todo import _merge_roaming_pages
pages = [
    [  # 顶部页
        {"name": "累计消耗150点精力", "cur": 60, "total": 150, "reward": "+60", "state": "前往"},
        {"name": "向任意角色送出1份礼物", "cur": 0, "total": 1, "reward": "+20", "state": "前往"},
    ],
    [  # 下滚后首行被页签裁切，OCR 出了垃圾行
        {"name": "历练", "cur": 60, "total": 150, "reward": "", "state": "前任"},
        {"name": "向任意角色送出1份礼物", "cur": 0, "total": 1, "reward": "", "state": "前往"},
        {"name": "通关1次希尔伯特旅馆", "cur": 0, "total": 1, "reward": "+80", "state": "前往"},
        {"name": "获取3个采集物", "cur": 1, "total": 3, "reward": "+20", "state": "进行中"},
    ],
]
merged = _merge_roaming_pages(pages)
names = [t["name"] for t in merged]
check(names == ["累计消耗150点精力", "向任意角色送出1份礼物", "通关1次希尔伯特旅馆", "获取3个采集物"],
      f"合并后任务顺序/垃圾行剔除 -> {names}")
check(merged[1]["reward"] == "+20", f"后页补齐礼物行奖励 -> {merged[1]}")

print("\nALL OK" if ok else "\nSOME FAILED")
sys.exit(0 if ok else 1)
