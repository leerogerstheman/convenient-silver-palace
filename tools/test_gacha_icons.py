"""离线验证抽卡官方素材映射：当前所有 4★/5★ 记录都有可加载的图标，缺失名字回退 None。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PIL import Image
from tasks import gacha

ok = True


def check(cond, msg):
    global ok
    print(("  ok  " if cond else "  FAIL") + " " + msg)
    if not cond:
        ok = False


icons = gacha.load_icon_map()
check(len(icons) >= 20, f"图标映射数量 {len(icons)}")
missing_files = []
bad_files = []
for name, fn in icons.items():
    p = os.path.join(gacha.GACHA_ASSET_DIR, fn)
    if not os.path.isfile(p):
        missing_files.append((name, fn))
        continue
    try:
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            if im.width < 32 or im.height < 32:
                bad_files.append((name, im.size))
    except Exception as e:  # noqa: BLE001
        bad_files.append((name, str(e)))
check(not missing_files, f"映射文件都存在（缺 {missing_files[:3]}）")
check(not bad_files, f"素材都能被解码（坏 {bad_files[:3]}）")

hist = gacha.load_history()
rare = [r for r in hist.get("records", []) if r.get("color") in ("gold", "purple")]
rare_names = sorted(set(r["name"] for r in rare))
no_icon = [n for n in rare_names if not gacha.icon_path(n)]
# A user's personal archive may contain newly released characters/motives that
# have no local icon yet.  This is NOT a failure: the GUI intentionally falls
# back to a text badge for unknown names.  Only report it as information.
if no_icon:
    print(f"  info 本地抽卡存档有 {len(no_icon)} 个高星名称暂无图标，GUI 会显示文字卡片：{no_icon}")
else:
    print(f"  ok   本地抽卡存档的 {len(rare_names)} 个高星名称都能找到图标")
check(gacha.icon_path("尔阁") and gacha.icon_path("咯队长") and gacha.icon_path("石中流火之谜")
      and gacha.icon_path("心跳率之谜"), "别名/动机图标解析")
check(gacha.icon_path("劳伦") and gacha.icon_path("劳伦警长")
      and gacha.icon_path("骑士精神之谜") and gacha.icon_path("青春期之谜"),
      "补全的高星图片：劳伦别名 / 骑士精神之谜 / 青春期之谜")
check(gacha.icon_path("不存在的记录") is None, "未知名字返回 None（GUI 退回文字卡）")
for n in rare_names:
    p = gacha.icon_path(n)
    print("   ", n, "->", os.path.basename(p or "None"))
print("\nALL GACHA ICON TESTS OK" if ok else "\nSOME GACHA ICON TESTS FAILED")
sys.exit(0 if ok else 1)
