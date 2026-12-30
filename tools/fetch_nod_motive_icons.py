# -*- coding: utf-8 -*-
r"""从第三方社区 wiki nod.wiki 的动机图鉴补齐抽卡记录页缩略图（可重复运行的离线友好工具）。

背景
----
``data/gacha_icons.json`` 原先只收录 4 张动机缩略图，本地存档里另外 18 个真实
抽到的动机名没有图。nod.wiki 的 ``sp=motives`` 图鉴（pg=1、pg=2）服务端渲染了
每张动机卡的中文名与卡面缩略图；本工具把其中原先未收录的 67 个中文名映射到
``gui/assets/gacha/motive_*.jpg``，并保留原有角色图、4 张旧动机图及其来源记录。

    nod.wiki 是第三方社区资料站，不是官方来源；本次只记录了页面 URL/条目编号，
    没有核实其内容许可、授权链或允许再分发的范围，也没有取得官方素材授权。
    图片权利归原权利人（游戏美术版权归 Elementa/乐元素 所有），内置仅用于本地
    抽卡记录页展示。

做法
----
* 索引快照取自 2026-12-30 的 pg=1（36 张卡）与 pg=2（36 张卡），共 72 条：
  14 张 5★、40 张 4★、18 张 3★。其中「洞若观火之谜」出现两次（条目编号
  CI-SP-ITM-A75E58 / CI-SP-ITM-9D2B80，同星级同技能但卡面不同）。图标表只能
  以中文名为键，故采用页面顺序靠前的 A75E58，另一张记录在 nod_wiki.items 的
  alternates 里。站上 72 条 = 71 个不同中文名 = 4 个已有旧图的名字（保留不动）
  + 67 个新增名字。
* 页面缩略图（img[data-ci-r2]）是 1048×588 RGBA WebP。去掉 2px 透明圆角边后，
  裁出 584×584 的正方形（默认水平居中 x0=232；逐张人工抽查后，仅「细针脚之谜」
  与「馥郁之谜」向右移到 x0=282，避免主人物/手持物贴边被切），LANCZOS 缩到
  128×128，存为 JPEG quality=86 optimize，与原有缩略图规格一致。
* 只写 ``motive_*.jpg``（新增 67 个全小写 ASCII 文件名）并更新清单；不覆盖任何
  ``char_*.jpg`` 或原有 4 张 ``motive_*.jpg``。清单 source/note/updated 与
  nod_wiki 块由本工具重写为真实来源（第三方 wiki，非官方，访问日期 2026-12-30）。

用法
----
    D:\Python312\python.exe -X utf8 tools/fetch_nod_motive_icons.py
    D:\Python312\python.exe -X utf8 tools/fetch_nod_motive_icons.py --raw-dir C:\cache\raw

``--raw-dir`` 默认是系统临时目录下的 ``csp_nod_motive_raw``；目录内按条目编号缓存
原始 WebP。缓存完整则完全离线重放裁剪/转码；缺失或不完整时才联网从 nod.wiki
取图（支持 Range 续传，校验 RIFF 声明长度并用 Pillow 真正解码通过后才使用）。
本工具不被应用运行时导入；测试只读产物，不联网。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import struct
import tempfile
import threading
import time
import urllib.request

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "gui", "assets", "gacha")
MANIFEST_PATH = os.path.join(ROOT, "data", "gacha_icons.json")
WIKI_BASE = "https://nod.wiki"
ACCESSED = "2026-12-30"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
THUMB = 128
QUALITY = 86
RAW_SIZE = (1048, 588)
SIDE = 584
Y0 = 2
X0_DEFAULT = 232
# 人工目检全部 67 张后的两处水平偏移：让画面主体/手持道具更居中。
CROP_X = {"细针脚之谜": 282, "馥郁之谜": 282}
PAGES = {
    1: WIKI_BASE + "/zh-cn/silver-palace/wiki?sp=motives&pg=1#wiki-content",
    2: WIKI_BASE + "/zh-cn/silver-palace/wiki?sp=motives&pg=2#wiki-content",
}
RIGHT_NOTE = ("图片取自第三方社区资料站 nod.wiki 的动机图鉴页面缩略图，不是官方发布渠道；"
              "页面/图片的许可、授权链与再分发范围未核实。游戏美术与页面内容权利归各自权利人"
              "（游戏美术版权归 Elementa/乐元素 所有）。仅内置供本地抽卡记录页展示，"
              "本项目未取得再分发授权。")
# (中文显示名, nod.wiki 条目编号, 页面星级, 页码, 页面 img[data-ci-r2] 路径, 输出文件名)
# 顺序与 2026-12-30 抓取的 pg=1 → pg=2 页面顺序一致。
WIKI_MOTIVES = (
    ('镜中你我之谜', 'CI-SP-ITM-3748E5', '5星', 1, '/sp-data/images/33a2aa448394576cf0aa431f.webp?v=hi2', 'motive_jingzhongniwo.jpg'),
    ('秩序与罚之谜', 'CI-SP-ITM-A74015', '5星', 1, '/sp-data/images/700e3bd3abfb4472e53affac.webp?v=hi2', 'motive_zhixuyufa.jpg'),
    ('小飞侠之谜', 'CI-SP-ITM-72E47E', '5星', 1, '/sp-data/images/5858dc90c98512af9450d517.webp?v=hi2', 'motive_xiaofeixia.jpg'),
    ('灰姑娘之谜', 'CI-SP-ITM-CBDFEC', '5星', 1, '/sp-data/images/9b42121f3d190953c6fbd0ed.webp?v=hi2', 'motive_huiguniang.jpg'),
    ('小红帽之谜', 'CI-SP-ITM-549F11', '5星', 1, '/sp-data/images/5b07c4b4ca786d75a2a13c64.webp?v=hi2', 'motive_xiaohongmao.jpg'),
    ('隐秘齿轮之谜', 'CI-SP-ITM-B4438C', '5星', 1, '/sp-data/images/fe6a4efe3d6313c3500bedca.webp?v=hi2', 'motive_yinmichilun.jpg'),
    ('小美人鱼之谜', 'CI-SP-ITM-07F2F6', '5星', 1, '/sp-data/images/2b009aaaaae2b4a7c4250896.webp?v=hi2', 'motive_xiaomeirenyu.jpg'),
    ('血洗礼之谜', 'CI-SP-ITM-03968C', '5星', 1, '/sp-data/images/ae657b10ad41ecfd66ad423b.webp?v=hi2', 'motive_xuexili.jpg'),
    ('爱与死之谜', 'CI-SP-ITM-FE1922', '5星', 1, '/sp-data/images/edec60c3d49e9ec1b3e15c41.webp?v=hi2', 'motive_aiyusi.jpg'),
    ('白雪公主之谜', 'CI-SP-ITM-C965E4', '5星', 1, '/sp-data/images/2335133a5f54d2b87d31a812.webp?v=hi2', 'motive_baixuegongzhu.jpg'),
    ('午间梦之谜', 'CI-SP-ITM-8CBDEE', '5星', 1, '/sp-data/images/73a6ef4a94ee5d2acebbef32.webp?v=hi2', 'motive_wujianmeng.jpg'),
    ('睡美人之谜', 'CI-SP-ITM-0E38B9', '5星', 1, '/sp-data/images/70153087cb618e9b375bf7fa.webp?v=hi2', 'motive_shuimeiren.jpg'),
    ('求知欲之谜', 'CI-SP-ITM-4C51A4', '4星', 1, '/sp-data/images/d23eb1cc5cf2f22a17be042f.webp?v=hi2', 'motive_qiuzhiyu.jpg'),
    ('洞若观火之谜', 'CI-SP-ITM-A75E58', '4星', 1, '/sp-data/images/7269b21c462b608d95320466.webp?v=hi2', 'motive_dongruoguanhuo.jpg'),
    ('白银失窃之谜', 'CI-SP-ITM-28CEE3', '4星', 1, '/sp-data/images/db197987db106d7676606335.webp?v=hi2', 'motive_baiyinshiqie.jpg'),
    ('围猎者之谜', 'CI-SP-ITM-0AB750', '4星', 1, '/sp-data/images/d24a2ea6744aeff33b5d86cf.webp?v=hi2', 'motive_weiliezhe.jpg'),
    ('堇花凋零之谜', 'CI-SP-ITM-E46580', '4星', 1, '/sp-data/images/8354c6a90fac4ab161aa443d.webp?v=hi2', 'motive_jinhuadiaoling.jpg'),
    ('雏鸟破壳之谜', 'CI-SP-ITM-C0AED8', '4星', 1, '/sp-data/images/d7b7fad5cb82f74a0b266609.webp?v=hi2', 'motive_chuniaopoke.jpg'),
    ('形式主义之谜', 'CI-SP-ITM-841D04', '4星', 1, '/sp-data/images/84cfe2786678903bbd56e24a.webp?v=hi2', 'motive_xingshizhuyi.jpg'),
    ('野家族之谜', 'CI-SP-ITM-279EF8', '4星', 1, '/sp-data/images/1e339b681b72804d38286dbc.webp?v=hi2', 'motive_yejiazu.jpg'),
    ('死体苏生之谜', 'CI-SP-ITM-7B0D2E', '4星', 1, '/sp-data/images/60b9de1728b50ee4915964f3.webp?v=hi2', 'motive_siticusheng.jpg'),
    ('无声雨之谜', 'CI-SP-ITM-BC4CC5', '4星', 1, '/sp-data/images/9160d95e29c16d16e2eb0f60.webp?v=hi2', 'motive_wushengyu.jpg'),
    ('生死相依之谜', 'CI-SP-ITM-3CBD8F', '4星', 1, '/sp-data/images/f988e4ac3599dcd5d58c93b6.webp?v=hi2', 'motive_shengsixiangyi.jpg'),
    ('昔日身影之谜', 'CI-SP-ITM-C2DDC4', '4星', 1, '/sp-data/images/c7df9947795c9d5d64919e82.webp?v=hi2', 'motive_xirishenying.jpg'),
    ('死者降灵之谜', 'CI-SP-ITM-122644', '4星', 1, '/sp-data/images/727179f544366147e4ea707a.webp?v=hi2', 'motive_sizhejiangling.jpg'),
    ('办公室之谜', 'CI-SP-ITM-36796C', '4星', 1, '/sp-data/images/71cb982fb2ff39064814b23a.webp?v=hi2', 'motive_bangongshi.jpg'),
    ('机械造物之谜', 'CI-SP-ITM-56B356', '4星', 1, '/sp-data/images/8ce58aa91ff9cc4029afe945.webp?v=hi2', 'motive_jixiezaowu.jpg'),
    ('不朽皮囊之谜', 'CI-SP-ITM-186BE3', '4星', 1, '/sp-data/images/078b05cf780fd90f27d48aa3.webp?v=hi2', 'motive_buxiupinang.jpg'),
    ('劳作群蜂之谜', 'CI-SP-ITM-F5B5A3', '4星', 1, '/sp-data/images/a677e79140c19387a5d77af6.webp?v=hi2', 'motive_laozuoqunfeng.jpg'),
    ('异鳞漂泊之谜', 'CI-SP-ITM-2474D7', '4星', 1, '/sp-data/images/eef6ba829ef5b17d23577fae.webp?v=hi2', 'motive_yilinpiaobo.jpg'),
    ('地下棺椁之谜', 'CI-SP-ITM-47FC37', '4星', 1, '/sp-data/images/2a14fe0d05142f6a1ac8df36.webp?v=hi2', 'motive_dixiaguanguo.jpg'),
    ('繁盛辉光之谜', 'CI-SP-ITM-90D36F', '4星', 1, '/sp-data/images/7a0c7e45fbf4da5d44b10808.webp?v=hi2', 'motive_fanshenghuiguang.jpg'),
    ('旧日圣人之谜', 'CI-SP-ITM-DFE815', '4星', 2, '/sp-data/images/aa3f00ceda167112dd35bd1e.webp?v=hi2', 'motive_jiurishengren.jpg'),
    ('塔间振翅之谜', 'CI-SP-ITM-82A36C', '4星', 2, '/sp-data/images/652cb5f697625c772945e30d.webp?v=hi2', 'motive_tajianzhenchi.jpg'),
    ('新生庆典之谜', 'CI-SP-ITM-1F1BB0', '4星', 2, '/sp-data/images/33e96e388f6a5c911d69dbd5.webp?v=hi2', 'motive_xinshengqingdian.jpg'),
    ('焚尽灰姑娘之谜', 'CI-SP-ITM-F2A393', '4星', 2, '/sp-data/images/0e8c7c08d8946ec72fcf4e31.webp?v=hi2', 'motive_fenjinhuiguniang.jpg'),
    ('象牙塔之谜', 'CI-SP-ITM-28EB26', '4星', 2, '/sp-data/images/c9eb00f060e76fcdbc714486.webp?v=hi2', 'motive_xiangyata.jpg'),
    ('小大人之谜', 'CI-SP-ITM-0FA3B6', '4星', 2, '/sp-data/images/58a6be80c71f128a24e7750b.webp?v=hi2', 'motive_xiaodaren.jpg'),
    ('细针脚之谜', 'CI-SP-ITM-1D4B19', '4星', 2, '/sp-data/images/2efc2e9870e4b480831bd2ef.webp?v=hi2', 'motive_xizhenjiao.jpg'),
    ('空铠甲之谜', 'CI-SP-ITM-420CCD', '4星', 2, '/sp-data/images/7d671dfe13f9ba5473288ed4.webp?v=hi2', 'motive_kongkaijia.jpg'),
    ('思维宫殿之谜', 'CI-SP-ITM-73054C', '4星', 2, '/sp-data/images/cba0d3f7ac1dd22b08aeac1c.webp?v=hi2', 'motive_siweigongdian.jpg'),
    ('始圣母之谜', 'CI-SP-ITM-895D74', '4星', 2, '/sp-data/images/9b7910d74d44db138e8832b3.webp?v=hi2', 'motive_shishengmu.jpg'),
    ('永恒号之谜', 'CI-SP-ITM-105045', '4星', 2, '/sp-data/images/1660db3e709baee6a23acb1a.webp?v=hi2', 'motive_yonghenghao.jpg'),
    ('假真心之谜', 'CI-SP-ITM-8D4500', '4星', 2, '/sp-data/images/300dcac253be8b3f300ae793.webp?v=hi2', 'motive_jiazhenxin.jpg'),
    ('闪光灯之谜', 'CI-SP-ITM-E0D0F5', '4星', 2, '/sp-data/images/75425a3e4b2b8b0427190372.webp?v=hi2', 'motive_shanguangdeng.jpg'),
    ('庆典冷饮之谜', 'CI-SP-ITM-44AE66', '4星', 2, '/sp-data/images/5a57622dd4e728a0f3d8104d.webp?v=hi2', 'motive_qingdianlengyin.jpg'),
    ('小聪明之谜', 'CI-SP-ITM-EEC21F', '4星', 2, '/sp-data/images/53382bbc4f0ac34a15538881.webp?v=hi2', 'motive_xiaocongming.jpg'),
    ('无魂者之谜', 'CI-SP-ITM-BA853E', '4星', 2, '/sp-data/images/4d308e6095fec07ad24b7070.webp?v=hi2', 'motive_wuhunzhe.jpg'),
    ('狩猎眼之谜', 'CI-SP-ITM-80AA0C', '4星', 2, '/sp-data/images/6a25e811e1831368d9a5bcb1.webp?v=hi2', 'motive_shoulieyan.jpg'),
    ('硬币之谜', 'CI-SP-ITM-0E5345', '3星', 2, '/sp-data/images/5c684b249ed01353ba825701.webp?v=hi2', 'motive_yingbi.jpg'),
    ('尖啸之谜', 'CI-SP-ITM-A327BF', '3星', 2, '/sp-data/images/dffdbf492becc46dc257d752.webp?v=hi2', 'motive_jianxiao.jpg'),
    ('功勋之谜', 'CI-SP-ITM-74EADB', '3星', 2, '/sp-data/images/019e2ec4e8a4d8a811285169.webp?v=hi2', 'motive_gongxun.jpg'),
    ('醇厚之谜', 'CI-SP-ITM-597CE0', '3星', 2, '/sp-data/images/5aa1089acf68c8bc4b8da900.webp?v=hi2', 'motive_chunhou.jpg'),
    ('螯肢之谜', 'CI-SP-ITM-4C37F1', '3星', 2, '/sp-data/images/40fd822be2bd1008fc1d838c.webp?v=hi2', 'motive_aozhi.jpg'),
    ('重金之谜', 'CI-SP-ITM-FA3EA2', '3星', 2, '/sp-data/images/86f482a98ae8caa395bace3d.webp?v=hi2', 'motive_zhongjin.jpg'),
    ('异类之谜', 'CI-SP-ITM-81427C', '3星', 2, '/sp-data/images/208999b1b04b837f03963d05.webp?v=hi2', 'motive_yilei.jpg'),
    ('狂速之谜', 'CI-SP-ITM-83A4DA', '3星', 2, '/sp-data/images/84c4ba7998fb36712c8d0cd2.webp?v=hi2', 'motive_kuangsu.jpg'),
    ('断尾之谜', 'CI-SP-ITM-431F94', '3星', 2, '/sp-data/images/ff38b4e7b8c43f970720098b.webp?v=hi2', 'motive_duanwei.jpg'),
    ('守护之谜', 'CI-SP-ITM-134CFD', '3星', 2, '/sp-data/images/2a7ff704a3966942d746352e.webp?v=hi2', 'motive_shouhu.jpg'),
    ('婉歌之谜', 'CI-SP-ITM-DA78BD', '3星', 2, '/sp-data/images/af64a6ac106cdeb0098b3c62.webp?v=hi2', 'motive_wange.jpg'),
    ('秘教之谜', 'CI-SP-ITM-E44DB6', '3星', 2, '/sp-data/images/b8437b3541365785c155aa36.webp?v=hi2', 'motive_mijiao.jpg'),
    ('铅弹之谜', 'CI-SP-ITM-F48818', '3星', 2, '/sp-data/images/43bc094d8cdb6c4b080b88a3.webp?v=hi2', 'motive_qiandan.jpg'),
    ('刃风之谜', 'CI-SP-ITM-46821A', '3星', 2, '/sp-data/images/ed29f3026a6f19c39dedb65a.webp?v=hi2', 'motive_renfeng.jpg'),
    ('炮声之谜', 'CI-SP-ITM-15518A', '3星', 2, '/sp-data/images/6a02956ef44a2cdb926ef6dd.webp?v=hi2', 'motive_paosheng.jpg'),
    ('糊涂之谜', 'CI-SP-ITM-6136ED', '3星', 2, '/sp-data/images/181bf618f44b71cb02ea52cd.webp?v=hi2', 'motive_hutu.jpg'),
    ('馥郁之谜', 'CI-SP-ITM-F91304', '3星', 2, '/sp-data/images/89092edbb0b685552a0a48a1.webp?v=hi2', 'motive_fuyu.jpg'),
    ('宝匣之谜', 'CI-SP-ITM-BCE570', '3星', 2, '/sp-data/images/73325264daffe060d9a229f8.webp?v=hi2', 'motive_baoxia.jpg'),
)
# 同名的第二张卡（站上重复条目），不写入 icons（单中文名只能对应一张图），仅留痕。
ALTERNATES = {
    "洞若观火之谜": ("CI-SP-ITM-9D2B80", "/sp-data/images/dfeac4f461f54198bd0249df.webp?v=hi2"),
}
# 已有的 4 张旧动机图来自原清单的公开页面（官方性未核实），本工具绝不改写。
KEEP_EXISTING = ("石中流火之谜", "心跳率之谜", "骑士精神之谜", "青春期之谜")
NOTE = ("角色缩略图与 4 张旧动机图沿用原有来源（见 source；其官方性、授权链与再分发许可均未核实）。"
        "另 67 张动机缩略图裁剪自第三方社区 wiki nod.wiki 的动机图鉴页面缩略图"
        "（非官方来源，见 nod_wiki；该 wiki 的许可/授权亦未核实）。"
        "全部素材仅内置供本地助手抽卡记录页展示，游戏美术/页面内容权利归各自权利人"
        "（游戏美术版权归 Elementa/乐元素 所有），本项目未取得再分发授权。"
        "缺失名字自动退回文字卡片。")
THREAD_LOCK = threading.Lock()


def _log(*args):
    with THREAD_LOCK:
        print(time.strftime("[%H:%M:%S]"), *args, flush=True)


def _raw_state(path):
    """'ok' / 'missing' / 'partial' / 'bad'：按 RIFF 声明长度 + 真实解码校验。"""
    if not os.path.isfile(path):
        return "missing"
    actual = os.path.getsize(path)
    if actual < 12:
        return "partial"
    with open(path, "rb") as fh:
        head = fh.read(12)
    if head[:4] != b"RIFF" or head[8:12] != b"WEBP":
        return "bad"
    declared = struct.unpack("<I", head[4:8])[0] + 8
    if actual < declared:
        return "partial"
    if actual != declared:
        return "bad"
    try:
        with Image.open(path) as im:
            im.load()
            if im.format != "WEBP":
                return "bad"
    except Exception:
        return "bad"
    return "ok"


def _fetch_raw(card, raw_dir):
    name, ref, _rarity, page, image_path, _filename = card
    path = os.path.join(raw_dir, ref + ".webp")
    for attempt in range(1, 9):
        state = _raw_state(path)
        if state == "ok":
            return path
        if state == "bad":
            os.remove(path)
        have = os.path.getsize(path) if os.path.isfile(path) else 0
        headers = {"User-Agent": UA, "Referer": PAGES[page]}
        if have > 0:
            headers["Range"] = "bytes=%d-" % have
        try:
            req = urllib.request.Request(WIKI_BASE + image_path, headers=headers)
            with urllib.request.urlopen(req, timeout=90) as resp:
                append = have > 0 and getattr(resp, "status", 200) == 206
                with open(path, "ab" if append else "wb") as fh:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fh.write(chunk)
            state = _raw_state(path)
            _log("raw", ref, name, state, os.path.getsize(path) if os.path.isfile(path) else 0)
            if state == "ok":
                return path
        except Exception as exc:  # 网络/半截响应都重试；已写入部分用 Range 续传
            _log("retry", ref, name, attempt, type(exc).__name__, str(exc)[:100])
        time.sleep(min(2 * attempt, 10))
    raise RuntimeError("无法取得完整原图：%s %s" % (ref, name))


def build_icon(raw_path, x0):
    """1048×588 RGBA WebP → 居中/偏移的 584×584 裁切 → 128×128 RGB JPEG 缩略图。"""
    if x0 < 2 or x0 + SIDE > RAW_SIZE[0] - 2:
        raise ValueError("crop x0 out of range: %r" % (x0,))
    with Image.open(raw_path) as src:
        src.load()
        if src.format != "WEBP" or src.size != RAW_SIZE:
            raise ValueError("unexpected raw art %s %r" % (src.format, src.size))
        rgb = src.convert("RGB")  # 4 条 2px 透明圆角边在裁切范围外
        return rgb.crop((x0, Y0, x0 + SIDE, Y0 + SIDE)).resize((THUMB, THUMB), Image.LANCZOS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", default=os.path.join(tempfile.gettempdir(), "csp_nod_motive_raw"),
                        help="原始 WebP 缓存目录（默认 %%TEMP%%\\csp_nod_motive_raw）")
    parser.add_argument("--workers", type=int, default=6, help="并发下载线程数（默认 6）")
    args = parser.parse_args(argv)
    raw_dir = os.path.abspath(args.raw_dir)
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)

    names = [c[0] for c in WIKI_MOTIVES]
    fnames = [c[5] for c in WIKI_MOTIVES]
    if len(names) != 67 or len(set(names)) != 67 or len(set(fnames)) != 67:
        raise RuntimeError("WIKI_MOTIVES 必须恰好是 67 个不重复的名字/文件")
    for name, fn in zip(names, fnames):
        if not (fn.startswith("motive_") and fn.endswith(".jpg") and fn == fn.lower()
                and all(ch.isdigit() or "a" <= ch <= "z" or ch == "_" for ch in fn[:-4])):
            raise RuntimeError("文件名必须唯一、小写 ASCII motive_*.jpg: " + fn)
        if name in KEEP_EXISTING:
            raise RuntimeError("不得覆盖已有旧动机：" + name)

    # 1) 原始 WebP：缓存完整则离线，缺失/不完整才联网。
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, int(args.workers))) as pool:
        futs = {pool.submit(_fetch_raw, card, raw_dir): card for card in WIKI_MOTIVES}
        for fut in concurrent.futures.as_completed(futs):
            card = futs[fut]
            fut.result()
    _log("raw cache ready", len(WIKI_MOTIVES), "files in", raw_dir)

    # 2) 裁剪/缩放/转码并写入素材目录（仅新增的 67 个 motive_*.jpg）。
    items = {}
    for name, ref, rarity, page, image_path, filename in WIKI_MOTIVES:
        x0 = CROP_X.get(name, X0_DEFAULT)
        raw_path = os.path.join(raw_dir, ref + ".webp")
        icon = build_icon(raw_path, x0)
        dst = os.path.join(OUT_DIR, filename)
        tmp = dst + ".tmp"
        icon.save(tmp, "JPEG", quality=QUALITY, optimize=True)
        os.replace(tmp, dst)
        items[name] = {
            "file": filename,
            "ref": ref,
            "rarity": rarity,
            "page": page,
            "image": image_path,
            "crop": [x0, Y0, x0 + SIDE, Y0 + SIDE],
        }
        if name in ALTERNATES:
            alt_ref, alt_image = ALTERNATES[name]
            items[name]["alternates"] = [{"ref": alt_ref, "image": alt_image}]
    _log("wrote icons", len(WIKI_MOTIVES), "->", OUT_DIR)

    # 3) 更新清单：保留一切旧条目（角色/别名/4 张旧动机），追加 67 个名字与真实来源。
    with open(MANIFEST_PATH, encoding="utf-8") as fh:
        manifest = json.load(fh)
    icons = dict(manifest.get("icons", {}))
    sources = dict(manifest.get("source", {}))
    # 可重复运行：同名条目只允许指向本工具自己的同一输出文件；指向别的文件
    # （例如手工维护的其他来源图）则拒绝覆盖。
    clash = sorted((k, icons[k], fn) for k, fn in zip(names, fnames)
                   if k in icons and icons[k] != fn)
    if clash:
        raise RuntimeError("清单已有同名条目指向其他文件，拒绝覆盖：%r" % (clash,))
    for name, ref, rarity, page, image_path, filename in WIKI_MOTIVES:
        icons[name] = filename
        sources[name] = PAGES[page] + "（nod.wiki 第三方图鉴，非官方；%s 访问）" % ACCESSED
    manifest["source"] = sources
    manifest["note"] = NOTE
    manifest["updated"] = ACCESSED
    manifest["nod_wiki"] = {
        "name": "nod.wiki《白银之城》Wiki · 动机图鉴（第三方社区资料站，非官方）",
        "official": False,
        "accessed": ACCESSED,
        "pages": [PAGES[1], PAGES[2]],
        "rights": RIGHT_NOTE,
        "method": ("取每张卡的 img[data-ci-r2] 1048×588 WebP 缩略图；避开 2px 透明圆角边，"
                   "取 584×584 正方形（默认水平居中 x0=232，两处偏移见各条 crop），"
                   "LANCZOS 缩为 128×128 JPEG（quality=%d, optimize）。" % QUALITY),
        "index": {"cards": 72, "unique_names": 71, "existing_names_kept": 4, "new_names_added": len(WIKI_MOTIVES)},
        "notes": [
            "站上 72 条卡中「洞若观火之谜」出现两次（CI-SP-ITM-A75E58、CI-SP-ITM-9D2B80），同为 4★「英雄 · 提升绝技准备效率」但卡面不同；图标表以中文名为键，这里采用页面顺序靠前的 A75E58 并裁剪保存；另一张未随包，记录在该条 alternates。",
            "原有 4 张动机图（石中流火之谜、心跳率之谜、骑士精神之谜、青春期之谜）及全部角色缩略图保持原样，未从 nod.wiki 重抓或覆盖。",
            "nod.wiki 为第三方社区 wiki；未核实该站及图片的许可/授权链，不声明官方来源或已授权。",
        ],
        "items": items,
    }
    manifest["icons"] = dict(sorted(icons.items()))
    tmp_manifest = MANIFEST_PATH + ".tmp"
    with open(tmp_manifest, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp_manifest, MANIFEST_PATH)
    _log("wrote manifest", MANIFEST_PATH, "icons", len(icons), "sources", len(sources))


if __name__ == "__main__":
    main()