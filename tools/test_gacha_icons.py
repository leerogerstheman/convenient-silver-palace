"""离线验证抽卡记录页缩略图：映射、素材文件与来源元数据（不联网、不读写真实存档）。

覆盖：
  * 原有别名 / 4 张旧动机图不被覆盖，未知名字仍返回 None；
  * nod.wiki 动机图鉴 72 条中 4 个已有名字保留，其余 67 个新名字全部有映射与文件；
  * 新增文件均为可解码的 128×128 RGB JPEG、非空、文件名唯一且为小写 ASCII；
  * 清单如实记录第三方来源页/条目/访问日期，不把 nod.wiki 写成官方来源或已授权。
"""
import json
import os
import re
import sys
from collections import Counter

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


# 2026-12-30 从 nod.wiki 动机图鉴 pg=1 / pg=2 的 72 条卡片中，去掉已有旧图的 4 个名字
# 与重复出现的第二个「洞若观火之谜」后，需要新增的 67 个显示名（页面顺序）。
WIKI_NEW_NAMES = (
    '镜中你我之谜', '秩序与罚之谜', '小飞侠之谜', '灰姑娘之谜', '小红帽之谜', '隐秘齿轮之谜',
    '小美人鱼之谜', '血洗礼之谜', '爱与死之谜', '白雪公主之谜', '午间梦之谜', '睡美人之谜',
    '求知欲之谜', '洞若观火之谜', '白银失窃之谜', '围猎者之谜', '堇花凋零之谜', '雏鸟破壳之谜',
    '形式主义之谜', '野家族之谜', '死体苏生之谜', '无声雨之谜', '生死相依之谜', '昔日身影之谜',
    '死者降灵之谜', '办公室之谜', '机械造物之谜', '不朽皮囊之谜', '劳作群蜂之谜', '异鳞漂泊之谜',
    '地下棺椁之谜', '繁盛辉光之谜', '旧日圣人之谜', '塔间振翅之谜', '新生庆典之谜', '焚尽灰姑娘之谜',
    '象牙塔之谜', '小大人之谜', '细针脚之谜', '空铠甲之谜', '思维宫殿之谜', '始圣母之谜',
    '永恒号之谜', '假真心之谜', '闪光灯之谜', '庆典冷饮之谜', '小聪明之谜', '无魂者之谜',
    '狩猎眼之谜', '硬币之谜', '尖啸之谜', '功勋之谜', '醇厚之谜', '螯肢之谜',
    '重金之谜', '异类之谜', '狂速之谜', '断尾之谜', '守护之谜', '婉歌之谜',
    '秘教之谜', '铅弹之谜', '刃风之谜', '炮声之谜', '糊涂之谜', '馥郁之谜',
    '宝匣之谜',
)

# 本地真实存档里此前缺图的 18 个动机名（全部来自 wiki pg=2，均为 3★）。
REAL_SAVE_MISSING = (
    "硬币之谜", "尖啸之谜", "功勋之谜", "醇厚之谜", "螯肢之谜", "重金之谜",
    "异类之谜", "狂速之谜", "断尾之谜", "守护之谜", "婉歌之谜", "秘教之谜",
    "铅弹之谜", "刃风之谜", "炮声之谜", "糊涂之谜", "馥郁之谜", "宝匣之谜",
)

OLD_MOTIVES = {
    "石中流火之谜": "motive_shizhongliuhuo.jpg",
    "心跳率之谜": "motive_xintiaolv.jpg",
    "骑士精神之谜": "motive_qishijingshen.jpg",
    "青春期之谜": "motive_qingchunqi.jpg",
}
OLD_SOURCES = {
    "characters": "https://www.eryou-wiki.com/baiyin/codex.html（立绘版权归 Elementa/乐元素 所有）",
    "石中流火之谜": "https://www.taptap.cn/moment/880752629909556957",
    "心跳率之谜": "https://www.bilibili.com/video/BV1iWx962Eig",
    "骑士精神之谜": "https://www.bilibili.com/video/BV1qKxe64EpK",
    "青春期之谜": "https://www.bilibili.com/video/BV1rByhzXEZm",
}
WIKI_PAGE = "https://nod.wiki/zh-cn/silver-palace/wiki?sp=motives&pg={}#wiki-content"

with open(gacha.GACHA_ICON_MAP_PATH, encoding="utf-8") as fh:
    manifest = json.load(fh)
icons = gacha.load_icon_map()
assets = gacha.GACHA_ASSET_DIR

# ---------------------------------------------------------------- 映射与文件
check(icons == manifest.get("icons") and isinstance(icons, dict), "load_icon_map() 与清单 icons 一致")
check(len(icons) == 97, f"图标映射共 97 个显示名（实际 {len(icons)}）")
motive_keys = sorted(k for k, v in icons.items() if isinstance(v, str) and v.startswith("motive_"))
char_keys = sorted(k for k, v in icons.items() if isinstance(v, str) and v.startswith("char_"))
check(len(motive_keys) == 71 and len(char_keys) == 26, f"71 个动机名 + 26 个角色名/别名（实际 {len(motive_keys)} + {len(char_keys)}）")
check(len(set(icons.values())) == 91, "映射引用 91 个不同的本地文件（角色别名共享同一文件）")
check(len(WIKI_NEW_NAMES) == 67 and len(set(WIKI_NEW_NAMES)) == 67, "内置期望表：67 个不重复的新增动机名")
check(set(WIKI_NEW_NAMES) <= set(icons), f"清单包含 wiki 新快照全部 67 个名字（缺 {sorted(set(WIKI_NEW_NAMES) - set(icons))[:3]}）")
check(set(WIKI_NEW_NAMES).isdisjoint(OLD_MOTIVES), "新增名字与 4 张旧动机图不重叠")

for name, want in OLD_MOTIVES.items():
    check(icons.get(name) == want and gacha.icon_path(name) == os.path.join(assets, want),
          f"保留旧动机 {name} -> {want}")
check(manifest.get("source", {}).get("characters") == OLD_SOURCES["characters"], "角色图原来源记录保持不变")
check(all(manifest.get("source", {}).get(k) == v for k, v in OLD_SOURCES.items() if k != "characters"),
      "4 张旧动机图原来源记录保持不变")
check(gacha.icon_path("尔阁") and gacha.icon_path("咯队长") and gacha.icon_path("劳伦") and gacha.icon_path("劳伦警长"),
      "角色别名解析保持可用（尔阁 / 咯队长 / 劳伦 / 劳伦警长）")
check(gacha.icon_path("不存在的记录") is None and gacha.icon_path("白蔷薇的誓约") is None,
      "未知名字返回 None（GUI 退回文字卡）")

missing_files, bad_files = [], []
for name, fn in icons.items():
    p = os.path.join(assets, fn)
    if not os.path.isfile(p) or os.path.getsize(p) <= 0:
        missing_files.append((name, fn))
        continue
    try:
        with Image.open(p) as im:
            im.load()
            if im.format != "JPEG" or im.width != 128 or im.height != 128 or im.mode != "RGB":
                bad_files.append((name, fn, im.format, im.size, im.mode))
    except Exception as e:  # noqa: BLE001
        bad_files.append((name, fn, str(e)))
check(not missing_files, f"全部映射文件都存在且非空（缺 {missing_files[:3]}）")
check(not bad_files, f"全部映射文件都是可解码的 128×128 RGB JPEG（坏 {bad_files[:3]}）")

# ---------------------------------------------------------------- 新增的 67 张动机图
items = manifest.get("nod_wiki", {}).get("items", {})
check(isinstance(items, dict) and set(items) == set(WIKI_NEW_NAMES) and len(items) == 67,
      f"nod_wiki.items 恰好记录 67 个新增名字（实际 {len(items) if isinstance(items, dict) else type(items)}）")
check(Counter(v.get("rarity") for v in items.values()) == Counter({"4星": 37, "3星": 18, "5星": 12}),
      f"新增条目星级分布 5★12 / 4★37 / 3★18（实际 {dict(Counter(v.get('rarity') for v in items.values()))}）")
check(Counter(v.get("page") for v in items.values()) == Counter({1: 32, 2: 35}),
      f"新增条目来自 pg=1 32 条、pg=2 35 条（实际 {dict(Counter(v.get('page') for v in items.values()))}）")
check(len({v.get("ref") for v in items.values()}) == 67, "67 个新增条目编号互不重复")

bad_names, bad_meta, bad_source, bad_new = [], [], [], []
new_files = []
for name, info in items.items():
    fn = info.get("file", "")
    new_files.append(fn)
    if not re.fullmatch(r"motive_[a-z0-9_]+\.jpg", fn or ""):
        bad_names.append((name, fn))
    if icons.get(name) != fn or gacha.icon_path(name) != os.path.join(assets, fn):
        bad_new.append((name, "map", icons.get(name), fn))
    asset_path = os.path.join(assets, fn)
    if not os.path.isfile(asset_path) or os.path.getsize(asset_path) < 3000:
        bad_new.append((name, "missing/tiny", fn))
        continue
    try:
        with Image.open(asset_path) as im:
            im.load()
            if (im.format, im.size, im.mode) != ("JPEG", (128, 128), "RGB"):
                bad_new.append((name, im.format, im.size, im.mode))
            elif im.convert("L").getextrema()[1] - im.convert("L").getextrema()[0] < 32:
                bad_new.append((name, "near-blank"))
    except Exception as e:  # noqa: BLE001
        bad_new.append((name, str(e)))
    if not re.fullmatch(r"CI-SP-ITM-[0-9A-F]{6}", info.get("ref", "")):
        bad_meta.append((name, "ref", info.get("ref")))
    if not (isinstance(info.get("image"), str) and re.fullmatch(r"/sp-data/images/[0-9a-f]{24}\.webp\?v=hi2", info["image"])):
        bad_meta.append((name, "image", info.get("image")))
    if info.get("rarity") not in ("3星", "4星", "5星") or info.get("page") not in (1, 2):
        bad_meta.append((name, "rarity/page"))
    crop = info.get("crop")
    if not (isinstance(crop, list) and len(crop) == 4 and crop[1] == 2 and crop[3] == 586
            and crop[2] - crop[0] == 584 and 2 <= crop[0] <= 462):
        bad_meta.append((name, "crop", crop))
    src = manifest.get("source", {}).get(name, "")
    if not (src.startswith(WIKI_PAGE.format(info.get("page"))) and "nod.wiki 第三方图鉴，非官方" in src
            and "2026-12-30 访问" in src):
        bad_source.append((name, src))
check(not bad_names, f"新增文件名均唯一格式 motive_[a-z0-9_]+.jpg（异常 {bad_names[:3]}）")
check(len(set(new_files)) == 67 and set(new_files).isdisjoint(OLD_MOTIVES.values()), "67 个新增文件名互不重复且未占用旧动机文件")
check(not bad_new, f"67 张新图均映射成功、非空、非近纯色、可解码为 128×128 RGB JPEG（异常 {bad_new[:3]}）")
check(not bad_meta, f"每个条目的编号/页面图片路径/星级/页码/裁剪框完整有效（异常 {bad_meta[:3]}）")
check(not bad_source, f"每个新增名字的 source 指向真实 wiki 页面并注明第三方、非官方、访问日期（异常 {bad_source[:3]}）")
check(items.get("洞若观火之谜", {}).get("ref") == "CI-SP-ITM-A75E58"
      and items.get("洞若观火之谜", {}).get("alternates") == [{"ref": "CI-SP-ITM-9D2B80",
                                                               "image": "/sp-data/images/dfeac4f461f54198bd0249df.webp?v=hi2"}],
      "同名重复卡：采用页面靠前的 A75E58，另一张作为 alternates 留痕")
check(not [k for k, v in items.items() if "alternates" in v and k != "洞若观火之谜"], "只有「洞若观火之谜」存在同名第二张卡")
check(items.get("细针脚之谜", {}).get("crop") == [282, 2, 866, 586]
      and items.get("馥郁之谜", {}).get("crop") == [282, 2, 866, 586],
      "两处人工微调裁剪（细针脚之谜、馥郁之谜）已记录在清单")

# ---------------------------------------------------------------- 来源/权利措辞
nw = manifest.get("nod_wiki", {})
check(nw.get("official") is False and nw.get("accessed") == "2026-12-30" and manifest.get("updated") == "2026-12-30",
      "访问日期/更新日期为 2026-12-30，且 official=false")
check(nw.get("pages") == [WIKI_PAGE.format(1), WIKI_PAGE.format(2)], "nod_wiki.pages 记录 pg=1、pg=2 两个真实来源页")
note = manifest.get("note", "")
check("官方公开物料" not in note and "第三方社区 wiki nod.wiki" in note and "非官方" in note and "未取得再分发授权" in note,
      "清单 note 不再笼统称官方公开物料，明确第三方/非官方/未取得再分发授权")
rights = nw.get("rights", "")
check("不是官方发布渠道" in rights and "未核实" in rights and "未取得再分发授权" in rights, "nod_wiki.rights 如实声明权利与授权未核实")
check("nod.wiki" in nw.get("name", "") and "第三方" in nw.get("name", "") and "非官方" in nw.get("name", ""),
      "nod_wiki.name 标明第三方社区资料站、非官方")
check(nw.get("index") == {"cards": 72, "unique_names": 71, "existing_names_kept": 4, "new_names_added": 67},
      "快照计数自洽：72 张卡 / 71 个不同名字 / 保留 4 / 新增 67")
check(isinstance(nw.get("notes"), list) and len(nw["notes"]) >= 2, "清单保留重复卡与未覆盖旧图的文字说明")

# ---------------------------------------------------------------- 真实存档此前缺图的 18 个名字
bad_18 = []
for n in REAL_SAVE_MISSING:
    p = gacha.icon_path(n)
    if not p or not os.path.isfile(p) or os.path.basename(p) != items.get(n, {}).get("file"):
        bad_18.append((n, os.path.basename(p or "None")))
check(not bad_18, f"真实存档此前缺图的 18 个 3★ 动机现在全部有对应缩略图（异常 {bad_18[:3]}）")
check(all(items[n]["page"] == 2 and items[n]["rarity"] == "3星" for n in REAL_SAVE_MISSING), "18 个真实缺图名字在 wiki 均为 pg=2 的 3★ 动机")

# 若本机存在个人存档，只做信息性统计；不读取/不写入真实存档路径，也不因未知新名字失败。
hist = gacha.load_history()
rare = [r for r in hist.get("records", []) if r.get("color") in ("gold", "purple")]
rare_names = sorted(set(r["name"] for r in rare))
no_icon = [n for n in rare_names if not gacha.icon_path(n)]
if no_icon:
    print(f"  info 离线测试存档有 {len(no_icon)} 个高星名称暂无图标，GUI 会显示文字卡片：{no_icon}")
else:
    print(f"  ok   离线测试存档的 {len(rare_names)} 个高星名称都能找到图标")

for n in ("硬币之谜", "尖啸之谜", "宝匣之谜"):
    print("   ", n, "->", os.path.basename(gacha.icon_path(n) or "None"))
print("\nALL GACHA ICON TESTS OK" if ok else "\nSOME GACHA ICON TESTS FAILED")
sys.exit(0 if ok else 1)