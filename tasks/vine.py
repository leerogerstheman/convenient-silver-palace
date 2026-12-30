"""红藤秘弈自动对局 —— 实验性。

实机 2026-12-18 13:17–13:21 走通：万能事务→红藤秘弈卡片→快速移动→牌桌 F→主界面→挑战→关卡选择→
开始竞秘→回合开始→牌桌。对局中的牌桌状态用 1538x870 基准帧：
  * 手牌：底部白色卡片连通域（红蔷薇等 8 张：约 x=424 起，步进 88，宽 86 高 132，未选中 y≈651；
    尔阁 10 张：同一容器内压缩重叠，步进约 69，按白卡水平范围动态计算槽位）
  * 点数：逐张裁左上角 ×3 OCR；花色：中心大图案按 R/G/B/Y 颜色投票（红玫瑰/绿/蓝/黄）
  * 选中：卡片整体上移 ~50px；抬起集合可直接从白卡顶部 y 判断，不需要 OCR
  * 按钮：弃牌(x≈555,y≈558) / 出牌(x≈983,y≈558)，剩余次数从 OCR 文本 弃牌(n)/出牌(n) 读
  * 牌型/估值：befores 参考规则（族中秘闻/四家族/三二互证/同族/连环/三方/双发/成对/散证）
  * 角色：大厅左侧被动说明 OCR 识别当前角色（红蔷薇/阿芙/劳伦/边沁/尔阁/库拉蒂），
    需要时点右箭头循环切换；每个角色有独立的槽位/手牌上限与商店购买偏好（见 ROLE_INFO）。
只处理牌桌、回合继续、商店购买（知情者/非散证牌型升级）、结算页与大厅选角；遇到未知画面会停下并留影，不盲点。
"""
from __future__ import annotations

import itertools
import os
import re
import time
from collections import Counter

import cv2
import numpy as np

from sc import stop as _stop

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT_DIR = os.path.join(ROOT, "shots")

RANKS = "23456789TJQKA"
RANK_NUM = {c: i + 2 for i, c in enumerate(RANKS)}
# 牌型基础值（游戏内规则；本局升级后由商店另行累计，第一版用基础值）
VALUES = {
    "族中秘闻": (100, 10), "四家族": (80, 8), "三二互证": (60, 6),
    "同族": (50, 6), "连环": (40, 4), "三方": (40, 3),
    "双发": (40, 2), "成对": (30, 2), "散证": (10, 1),
}

# 1538x870 基准帧：手牌槽位与按钮坐标
CARD_XS = (424, 512, 601, 689, 778, 866, 955, 1043)
CARD_Y_UNSELECTED = 651
CARD_W = 86
CARD_H = 132
DISCARD_XY = (555, 558)
PLAY_XY = (983, 558)
RESET_XY = (265, 700)
BLANK_XY = (760, 200)

PLAY_WORDS = ("出牌", "弃牌", "重置", "点数")

# 商店（桌边服务）4 个商品格：名称/效果区、购买按钮区、按钮兜底中心（1538x870 实机校准）
SHOP_SLOTS = {
    "TL": {"label": (465, 220, 800, 410), "btn": (620, 358, 765, 410), "point": (700, 383)},
    "TR": {"label": (895, 220, 1245, 410), "btn": (1040, 358, 1200, 410), "point": (1110, 383)},
    "BL": {"label": (465, 400, 800, 595), "btn": (620, 540, 765, 595), "point": (700, 562)},
    "BR": {"label": (895, 400, 1245, 595), "btn": (1040, 540, 1200, 595), "point": (1110, 562)},
}
UPGRADE_RE = re.compile(
    r"提升([\u4e00-\u9fff]{2,4})等级[，,。.]?\+?(\d+)传闻\+?(\d+)可信度")
# 优先买我们最常用的牌型升级（只作为旧接口的排序参考；实际商店围绕 focus 购买）
SHOP_PRIORITY = ["同族", "族中秘闻", "四家族", "三二互证", "连环", "三方", "双发", "成对", "散证"]
DEFAULT_FOCUS = "同族"

# ---------------------------------------------------------------- 角色与策略
# 参考 MaaSilverPalace data/scarlet_gambit/characters.json 与 ok-sp src/vine_roles.py。
# 角色切换只在大厅进行（右箭头循环 01..06）；每个角色影响：
#   hand       手牌上限（尔阁 10 张相互重叠）
#   slots      可收买知情者上限（阿芙 6、尔阁 4）
#   drop       该角色不要买的知情者（永远不会触发/收益为 0）
#   boost/weaken  知情者购买分调整（在 INFORMANT_DEFS["buy"] 基础上）
#   min_buy    只买不低于此分的知情者（尔阁 4 槽只留强牌）
#   clue_saver 边沁：未用出牌/弃牌都折算线索 → 最后 1 次弃牌接近配额时改为出牌
#   出牌/弃牌次数不写死，仍从牌桌 OCR「弃牌(n)/出牌(n)」读取（阿芙为 3 次出牌）。
ROLE_ORDER = ("红蔷薇", "阿芙", "劳伦", "边沁", "尔阁", "库拉蒂")
DEFAULT_ROLE = "红蔷薇"
# 大厅「>E」右箭头位置（1538x870 基准帧，按参考 1280x720 坐标 (1232,355) 缩放）
ROLE_NEXT_XY = (1480, 427)

ROLE_INFO = {
    "红蔷薇": {
        "order": 1, "hand": 8, "slots": 5, "focus": DEFAULT_FOCUS, "min_buy": 30,
        "passive": (("额外获得",), ("秘密线索", "10")),
        "note": "开局 +10 秘密线索：常规同族路线，5 槽。",
        "drop": (), "boost": {}, "weaken": {}, "clue_saver": False,
    },
    "阿芙": {
        "order": 2, "hand": 8, "slots": 6, "focus": DEFAULT_FOCUS, "min_buy": 30,
        "passive": (("出牌次数",), ("上限", "+1")),
        "note": "知情者上限 6、每回合 3 次出牌：优先单次高倍/最后一手类知情者。",
        "drop": (),
        "boost": {"最后一战": 4, "同谋": 4, "双子之冠": 4, "默契之冠": 4, "偶合之冠": 3,
                  "双射之冠": 2, "二进之冠": 2, "孪生之冠": 2, "储君之冠": 2, "同乐之冠": 2,
                  "三位之冠": 2, "血亲之冠": 2, "奇巧之冠": 2, "顺与从": 2,
                  "首秀": 1, "安可": 1, "上流阶层": 1,
                  "金月之冠": 1, "霜雪之冠": 1, "血蔷之冠": 1, "长风之冠": 1},
        "weaken": {}, "clue_saver": False,
    },
    "劳伦": {
        "order": 3, "hand": 8, "slots": 5, "focus": DEFAULT_FOCUS, "min_buy": 30,
        "passive": (("没有人物",), ("人物传闻",), ("牌组", "没有")),
        "note": "开局牌组没有 J/Q/K：不买依赖人物牌的知情者，改走对子/数字/花色。",
        "drop": ("首秀", "上流阶层", "安可"),
        "boost": {"双子之冠": 5, "默契之冠": 5, "偶数至上": 6, "奇巧之冠": 6, "孪生之冠": 3,
                  "三位之冠": 2, "双射之冠": 2, "二进之冠": 2, "同乐之冠": 3, "偶合之冠": 3,
                  "顺与从": 2, "血亲之冠": 2, "金月之冠": 2, "霜雪之冠": 2,
                  "血蔷之冠": 2, "长风之冠": 2, "节俭": 1},
        "weaken": {}, "clue_saver": False,
    },
    "边沁": {
        "order": 4, "hand": 8, "slots": 5, "focus": DEFAULT_FOCUS, "min_buy": 30,
        "passive": (("剩余出牌", "弃牌"), ("不再获得",)),
        "note": "回合末剩余出牌+弃牌换线索、没有利息：少用资源，优先单次高倍；接近配额时别烧最后一次弃牌。",
        "drop": (),
        "boost": {"双射之冠": 2, "二进之冠": 2, "同谋": 2, "孪生之冠": 2,
                  "双子之冠": 4, "默契之冠": 4, "同乐之冠": 3, "顺与从": 2,
                  "三位之冠": 2, "血亲之冠": 2, "偶数至上": 2, "奇巧之冠": 2,
                  "偶合之冠": 2, "节俭": 4, "首秀": 1, "上流阶层": 1, "安可": 1,
                  "储君之冠": 2, "金月之冠": 2, "霜雪之冠": 2, "血蔷之冠": 2, "长风之冠": 2},
        "weaken": {"最后一战": 5, "穷途之冠": 4}, "clue_saver": True,
    },
    "尔阁": {
        "order": 5, "hand": 10, "slots": 4, "focus": DEFAULT_FOCUS, "min_buy": 60,
        "passive": (("手牌上限",), ("上限", "+2")),
        "note": "手牌上限 10（重叠布局）、知情者只有 4 槽：只留同族/同花高倍核心。",
        "drop": ("二进之冠", "穷途之冠", "孪生之冠", "上流阶层", "双子之冠", "储君之冠",
                 "默契之冠", "安可", "偶合之冠", "霜雪之冠", "长风之冠", "血蔷之冠",
                 "首秀", "偶数至上", "奇巧之冠"),
        "boost": {"同乐之冠": 11, "同谋": 8, "金月之冠": 13, "公信之冠": 20,
                  "双射之冠": 2, "血亲之冠": 8, "节俭": 2, "最后一战": 3, "顺与从": 3},
        "weaken": {}, "clue_saver": False,
    },
    "库拉蒂": {
        "order": 6, "hand": 8, "slots": 5, "focus": DEFAULT_FOCUS, "min_buy": 30,
        "passive": (("月亮", "羽毛"), ("月亮",), ("26张",)),
        "note": "牌组只有月/羽毛各 26 张：同族近乎保底，只买月/羽毛向知情者，不买雪/蔷花色。",
        "drop": ("霜雪之冠", "血蔷之冠"),
        "boost": {"同乐之冠": 12, "金月之冠": 11, "长风之冠": 11, "同谋": 8,
                  "血亲之冠": 8, "公信之冠": 15, "节俭": 3, "双射之冠": 4,
                  "顺与从": 4, "最后一战": 3, "二进之冠": 2, "孪生之冠": 3,
                  "三位之冠": 2, "偶数至上": 2, "奇巧之冠": 2},
        "weaken": {}, "clue_saver": False,
    },
}
# 10 张手牌（尔阁）兜底槽位：同一宽度容器 [424, 1129] 内压缩重叠
HAND_XS_10 = tuple(int(round(424 + i * ((1043 - 424) / 9.0))) for i in range(10))


def _norm_cn(text):
    return re.sub(r"[\s|｜]", "", text or "")


def role_from_passive(text):
    """大厅左侧被动说明 OCR → 角色名；识别不了返回 None。"""
    t = _norm_cn(text)
    if not t:
        return None
    # 先判特征最独特的，最后才是红蔷薇的「额外获得」(边沁说明里也有“额外线索”)
    for name in ("阿芙", "劳伦", "边沁", "尔阁", "库拉蒂", "红蔷薇"):
        for group in ROLE_INFO[name]["passive"]:
            if all(k in t for k in group):
                return name
    return None


def role_from_text(passive, full=""):
    """被动说明优先；全页 OCR 里的角色名兜底（被动读不清时）。"""
    name = role_from_passive(passive)
    if name:
        return name
    t = _norm_cn(full)
    for n in ("库拉蒂", "尔阁", "边沁", "劳伦", "阿芙", "红蔷薇"):
        if n in t:
            return n
    return None

# 小丑牌式牌型计分：这里的小数值只有整数，先统一成「筹码 × 可信度」。
POINTS = {r: (11 if r == "A" else min(RANK_NUM[r], 10)) for r in RANKS}
FACE_RANKS = {"J", "Q", "K"}
EVEN_NUMS = {2, 4, 6, 8, 10}
ODD_NUMS = {14, 3, 5, 7, 9}
CONTAINS = {
    "pair": {"成对", "双发", "三方", "三二互证", "四家族"},
    "two_pair": {"双发", "三二互证"},
    "triple": {"三方", "三二互证", "四家族"},
    "full_house": {"三二互证"},
    "four": {"四家族"},
    "flush": {"同族", "族中秘闻"},
    "straight": {"连环", "族中秘闻"},
}

# 只纳入能确定性计分的知情者。cost 是 OCR 价格失败时的兜底；
# buy 是综合强度/触发率/价格的购买优先级；未列出的知情者不会自动买。
# 字段含义（全部是加法，x 系数最后乘）：
#   face_mult/face_chips    每张计分人物牌
#   suit_mult {花色: n}     每张该花色计分牌（R=蔷薇 B=雪花 G=羽毛 Y=月牙）
#   even_mult/odd_chips     每张偶/奇数计分牌
#   card_chips/card_mult    每张计分牌（储君之冠：未强化牌）
#   contains_mult/chips/xmult {牌型类别: 数值}，类别见 CONTAINS
#   non_scoring_chips       每张不计分牌
#   exact_non_scoring       {刚好n张不计分: +可信度}
#   min_discards_mult       {剩余弃牌至少n: +可信度}
#   remaining_discard_chips 每剩余一次弃牌
#   distinct_chips          计分牌点数全不同（至少2张）
#   levels_mult/level_chips 全牌型等级和 / 当前牌型等级
#   informant_mult          每名知情者
#   retrigger_*             额外触发一次
#   scaling                 每打出含某类别的牌，永久增长（双射/节律）
INFORMANT_DEFS = {
    "首秀": {"cost": 5, "buy": 94, "face_mult": 6},
    "储君之冠": {"cost": 5, "buy": 96, "card_chips": 3, "card_mult": 2},
    "公信之冠": {"cost": 6, "buy": 93, "levels_mult": 2},
    "同乐之冠": {"cost": 4, "buy": 92, "contains_mult": {"flush": 10}},
    "血亲之冠": {"cost": 4, "buy": 88, "contains_chips": {"flush": 60}},
    "互斥集": {"cost": 3, "buy": 80, "distinct_chips": 60},
    "高等教育": {"cost": 5, "buy": 78, "level_chips": 15},
    "偶数至上": {"cost": 6, "buy": 76, "retrigger_even": 1},
    "安可": {"cost": 6, "buy": 74, "retrigger_face": 1},
    "霜雪之冠": {"cost": 5, "buy": 72, "suit_mult": {"B": 3}},
    "血蔷之冠": {"cost": 5, "buy": 72, "suit_mult": {"R": 3}},
    "金月之冠": {"cost": 5, "buy": 72, "suit_mult": {"Y": 3}},
    "长风之冠": {"cost": 5, "buy": 72, "suit_mult": {"G": 3}},
    "双子之冠": {"cost": 3, "buy": 70, "contains_mult": {"pair": 8}},
    "二进之冠": {"cost": 4, "buy": 86, "scored_count_mult": {2: 15}},
    "孪生之冠": {"cost": 3, "buy": 68, "contains_chips": {"pair": 50}},
    "默契之冠": {"cost": 5, "buy": 54, "contains_chips": {"two_pair": 60}},
    "众者之冠": {"cost": 4, "buy": 66, "contains_mult": {"triple": 12}},
    "同谋": {"cost": 4, "buy": 66, "informant_mult": 3, "min_owned": 2},
    "镜中之冠": {"cost": 5, "buy": 62, "contains_mult": {"two_pair": 10}},
    "三位之冠": {"cost": 4, "buy": 60, "contains_chips": {"triple": 80}},
    "上流阶层": {"cost": 4, "buy": 60, "face_chips": 30},
    "双射之冠": {"cost": 5, "buy": 58, "scaling": {"contains": "pair", "delta": 8, "stat": "mult"}},
    "偶合之冠": {"cost": 4, "buy": 56, "even_mult": 4},
    "奇巧之冠": {"cost": 4, "buy": 56, "odd_chips": 31},
    "节律之冠": {"cost": 5, "buy": 52, "scaling": {"contains": "straight", "delta": 15, "stat": "chips"}},
    "穷途之冠": {"cost": 5, "buy": 34, "min_discards_mult": {2: 15}},
    "节俭": {"cost": 5, "buy": 34, "remaining_discard_chips": 25},
    "最后一战": {"cost": 6, "buy": 36, "last_play_xmult": 3},
    "亲与爱": {"cost": 6, "buy": 96, "contains_xmult": {"flush": 2}},
    "顺与从": {"cost": 6, "buy": 92, "contains_xmult": {"straight": 3}},
    "稳定结构": {"cost": 6, "buy": 12, "exact_non_scoring": {2: 10}},
    "弃子之冠": {"cost": 3, "buy": 8, "non_scoring_chips": 20},
}


def hand_categories(kind):
    """牌型包含关系：成对/双发/三方等是否包含某一类。"""
    return {cat for cat, kinds in CONTAINS.items() if kind in kinds}


def score5(cards, values=None, *, informants=None, informant_values=None,
           discards=0, plays=None, levels=None):
    """5 张牌 → (牌型, 计分, 计分下标)。values=牌型升级；informants=已知情者名单。

    这是小丑牌式的简化计分：牌型基础筹码 + 逐张牌点数/牌面效果 +
    知情者加算，最后乘可信度；x 倍率类知情者放在最后。不建模卡牌版本/印记。
    """
    ranks = [RANK_NUM[c[0]] for c in cards]
    freq = Counter(ranks)
    flush = len(cards) == 5 and len({c[1] for c in cards}) == 1
    straight = len(freq) == 5 and max(ranks) - min(ranks) == 4
    if straight and flush:
        kind = "族中秘闻"
    elif 4 in freq.values():
        kind = "四家族"
    elif sorted(freq.values()) == [2, 3]:
        kind = "三二互证"
    elif flush:
        kind = "同族"
    elif straight:
        kind = "连环"
    elif 3 in freq.values():
        kind = "三方"
    elif list(freq.values()).count(2) == 2:
        kind = "双发"
    elif 2 in freq.values():
        kind = "成对"
    else:
        kind = "散证"
    if kind == "散证":
        counted = (ranks.index(max(ranks)),)
    elif kind in ("三方", "四家族", "双发", "成对"):
        counted = tuple(i for i, n in enumerate(ranks) if freq[n] > 1)
    else:
        counted = tuple(range(len(cards)))
    chips, mult = (values or VALUES)[kind]
    cats = hand_categories(kind)
    if isinstance(informants, str):
        informants = [informants]
    active = [(n, INFORMANT_DEFS[n]) for n in (informants or []) if n in INFORMANT_DEFS]
    face_extra = sum(int(e.get("retrigger_face", 0)) for _, e in active)
    even_extra = sum(int(e.get("retrigger_even", 0)) for _, e in active)
    odd_extra = sum(int(e.get("retrigger_odd", 0)) for _, e in active)
    scored_ranks = []
    # 1) 计分牌逐张结算（点数 + 知情者 per-card；额外触发会把两者再算一遍）
    for pos in counted:
        card = cards[pos]
        rank, suit = card[0], card[1]
        num = RANK_NUM[rank]
        scored_ranks.append(num)
        trig = 1
        if rank in FACE_RANKS:
            trig += face_extra
        if num in EVEN_NUMS:
            trig += even_extra
        if num in ODD_NUMS:
            trig += odd_extra
        for _ in range(max(1, trig)):
            chips += POINTS[rank]
            for _name, eff in active:
                if rank in FACE_RANKS:
                    chips += int(eff.get("face_chips", 0))
                    mult += int(eff.get("face_mult", 0))
                if num in EVEN_NUMS:
                    chips += int(eff.get("even_chips", 0))
                    mult += int(eff.get("even_mult", 0))
                if num in ODD_NUMS:
                    chips += int(eff.get("odd_chips", 0))
                    mult += int(eff.get("odd_mult", 0))
                mult += int(eff.get("suit_mult", {}).get(suit, 0))
                chips += int(eff.get("card_chips", 0))
                mult += int(eff.get("card_mult", 0))
    non_scoring = len(cards) - len(counted)
    info_count = len(active)
    levels = levels or {k: 1 for k in VALUES}
    xmult = 1.0
    # 2) 牌型条件 / 全局条件 / 永久成长
    for name, eff in active:
        for cat, val in (eff.get("contains_chips") or {}).items():
            if cat in cats:
                chips += int(val)
        for cat, val in (eff.get("contains_mult") or {}).items():
            if cat in cats:
                mult += int(val)
        for cat, val in (eff.get("contains_xmult") or {}).items():
            if cat in cats:
                xmult *= float(val)
        if eff.get("distinct_chips"):
            if len(scored_ranks) >= 2 and len(set(scored_ranks)) == len(scored_ranks):
                chips += int(eff["distinct_chips"])
        if eff.get("non_scoring_chips"):
            chips += int(eff["non_scoring_chips"]) * non_scoring
        for exact, val in (eff.get("exact_non_scoring") or {}).items():
            if non_scoring == int(exact):
                mult += int(val)
        for score_count, val in (eff.get("scored_count_mult") or {}).items():
            if len(counted) == int(score_count):
                mult += int(val)
        for th, val in sorted((eff.get("min_discards_mult") or {}).items(), reverse=True):
            if discards >= int(th):
                mult += int(val)
                break
        if eff.get("remaining_discard_chips"):
            chips += int(eff["remaining_discard_chips"]) * max(0, int(discards))
        if eff.get("levels_mult"):
            mult += int(eff["levels_mult"]) * sum(int(v) for v in levels.values())
        if eff.get("level_chips"):
            chips += int(eff["level_chips"]) * int(levels.get(kind, 1))
        if eff.get("informant_mult"):
            mult += int(eff["informant_mult"]) * info_count
        scaling = eff.get("scaling")
        if scaling and scaling.get("contains") in cats:
            cur = int((informant_values or {}).get(name, 0))
            if scaling.get("stat") == "chips":
                chips += cur
            else:
                mult += cur
        if eff.get("last_play_xmult") and plays == 1:
            xmult *= float(eff["last_play_xmult"])
    return kind, int(chips * mult * xmult), counted


def scaling_triggered(kind, cards):
    """本次出牌后需要永久成长的知情者（目前只保留 双射/节律）。"""
    cats = hand_categories(kind)
    out = []
    for name, eff in INFORMANT_DEFS.items():
        sc = eff.get("scaling")
        if sc and sc.get("contains") in cats:
            out.append((name, int(sc.get("delta", 0))))
    return out


def plan_shop_actions(offers, clues, *, focus=DEFAULT_FOCUS, owned=0,
                      max_informants=5, min_buy=None, upgrade_limit=2, role=None):
    """纯函数：根据商店报价和当前秘密线索，排出要购买的商品。

    优先级：可计分且能触发的知情者 > 牌型升级（focus 优先，散证不买）。
    role 给出角色购买偏好（drop/boost/weaken/min_buy）；max_informants 用该角色槽位上限。
    每个商品只买一次；金钱/槽位在调用方每次购买后再核对。返回 [(type, offer, score), ...]。
    """
    info = ROLE_INFO.get(role or "") or {}
    drop = set(info.get("drop") or ())
    boost = info.get("boost") or {}
    weaken = info.get("weaken") or {}
    if min_buy is None:
        min_buy = int(info.get("min_buy", 30))
    info_cands = []
    up_cands = []
    slots = max(0, int(max_informants) - int(owned))
    for o in offers or []:
        price = int(o.get("price") or 0)
        name = o.get("informant")
        if name and name in INFORMANT_DEFS and name not in drop:
            d = INFORMANT_DEFS[name]
            if price and price > clues:
                continue
            if int(owned) < int(d.get("min_owned", 0)):
                continue
            score = int(d.get("buy", 0)) + int(boost.get(name, 0)) - int(weaken.get(name, 0))
            if score >= min_buy:
                info_cands.append((score, "informant", o))
        elif o.get("kind") in VALUES and o.get("kind") != "散证":
            if price and price > clues:
                continue
            kind = o["kind"]
            if kind == focus:
                score = 70
            else:
                score = max(35, 66 - SHOP_PRIORITY.index(kind) * 3)
            up_cands.append((score, "upgrade", o))
    info_cands.sort(key=lambda x: -x[0])
    # 槽位不足时优先买最值钱的知情者；升级除散证外都可买，focus 排最前。
    up_cands.sort(key=lambda x: -x[0])
    cands = info_cands[:slots] + up_cands[:max(0, int(upgrade_limit))]
    cands.sort(key=lambda x: (-x[0], x[1] != "informant"))
    return [(typ, o, score) for score, typ, o in cands]


def _norm_rank(tok: str):
    tok = (tok or "").strip().upper().replace(" ", "")
    if tok in ("10", "T"):
        return "T"
    # 实机 J 的字体细长：常被 OCR 读成 I / L / 1 / 11 / һ / 一（横）等；都不是合法点数（没有点数1）
    if tok in ("I", "L", "1", "11", "һ", "Һ", "Ι", "一"):
        return "J"
    if tok in ("O",):
        return "Q"
    if len(tok) == 1 and tok in RANKS:
        return tok
    if tok.startswith("10"):
        return "T"
    return None


def _discard_keep(cards, ranks, counted):
    """弃牌时留什么：四张同族 > 三条 > 三张同族 > 双对 > 四张顺子胚 > 当前成牌张。"""
    suits = [tuple(i for i, c in enumerate(cards) if c[1] == s) for s in "RYGB"]
    best_suit = max(suits, key=lambda g: (len(g), sum(ranks[i] for i in g)))
    if len(best_suit) >= 4:
        return sorted(best_suit, key=lambda i: ranks[i], reverse=True)[:4]
    freq = Counter(ranks)
    triple = max((n for n in freq if freq[n] >= 3), default=None)
    if triple is not None:
        return [i for i, n in enumerate(ranks) if n == triple][:3]
    if len(best_suit) == 3:
        return list(best_suit)
    pairs = sorted((n for n in freq if freq[n] == 2), reverse=True)
    if len(pairs) >= 2:
        return [i for i, n in enumerate(ranks) if n in pairs[:2]]
    runs = []
    for high in range(14, 5, -1):
        nums = [n for n in range(high - 4, high + 1) if n in freq]
        if len(nums) == 4:
            both = nums[-1] - nums[0] == 3 and nums[0] > 2 and nums[-1] < 14
            runs.append((both, nums))
    if runs:
        return [ranks.index(n) for n in max(runs)[1]]
    return list(counted)


def choose_action(cards, discards, plays, needed=None, values=None, *, informants=None,
                  informant_values=None, levels=None, clue_saver=False):
    """返回 ('play'|'discard', 选中的可见牌下标 tuple, 说明)。

    values 含本局升级；informants/informant_values 含已知情者，分数会随其增长。
    clue_saver（边沁）：最后一次弃牌也折算 1 线索，手牌接近配额时改为出牌、不烧弃牌。
    """
    if len(cards) < 5:
        raise ValueError("可见手牌不足 5 张")
    best = None
    for ix in itertools.combinations(range(len(cards)), 5):
        kind, val, counted = score5(
            [cards[i] for i in ix], values=values, informants=informants,
            informant_values=informant_values, discards=discards, plays=plays,
            levels=levels)
        item = (val, kind, tuple(ix[i] for i in counted), ix)
        if best is None or item[0] > best[0]:
            best = item
    val, kind, counted_pos, full_ix = best
    if needed is None:
        quota = 240
        if val >= quota and (plays > 1 or discards <= 0):
            return "play", tuple(full_ix), f"{kind} 估分{val} 门槛{quota}"
    else:
        # 每手至少需要打出的分数配额：后期目标 1000~4500，不能再把出牌次数浪费在 200 分的小牌上
        quota = (int(needed) + max(1, plays) - 1) // max(1, plays)
        if val >= quota or val > needed:
            return "play", tuple(full_ix), f"{kind} 估分{val} 达配额{quota}(需{needed}/{plays}手)"
        # 边沁：未用弃牌 = 1 线索。只剩最后 1 次弃牌时，接近配额就别弃了
        if clue_saver and discards == 1 and plays >= 2 and val >= max(1, int(quota * 0.85)):
            return "play", tuple(full_ix), f"{kind} 估分{val} 省线索出牌(配额{quota}，需{needed}/{plays}手)"
    if discards <= 0:
        return "play", tuple(full_ix), f"{kind} 估分{val} 无弃牌次数(配额{quota}，需{needed}/{plays}手)"
    ranks = [RANK_NUM[c[0]] for c in cards]
    keep = _discard_keep(cards, ranks, counted_pos)
    if not keep:
        keep = list(counted_pos)
    toss = sorted((i for i in range(len(cards)) if i not in keep), key=lambda i: ranks[i])[:5]
    if not toss:
        _, _, counted = score5([cards[i] for i in full_ix], values=values, informants=informants,
                               informant_values=informant_values, discards=discards,
                               plays=plays, levels=levels)
        return "play", tuple(full_ix), f"{kind} 估分{val}（无牌可弃）"
    return "discard", tuple(toss), f"{kind} 估分{val}<配额{quota}，弃{len(toss)}张"


def parse_needed(text: str):
    m_opp = re.search(r"(?:对方|对手)[^\d]{0,4}(\d+)", text)
    m_me = re.search(r"(?:我方|找方)[^\d]{0,4}(\d+)", text)
    if not m_opp or not m_me:
        return None
    try:
        return max(0, int(m_opp.group(1)) - int(m_me.group(1)))
    except Exception:
        return None


def parse_counts(text: str):
    md = re.search(r"弃牌[^\d]{0,4}(\d+)", text)
    mp = re.search(r"出牌[^\d]{0,4}(\d+)", text)
    if not md or not mp:
        return None
    return int(md.group(1)), int(mp.group(1))


def is_hand_buttons(text: str) -> bool:
    """当前 OCR 文本是否像牌桌（而不是含“弃牌次数”描述的商店）。

    商店的知情者描述会含「弃牌」「出牌」字样；必须用「下一回合/桌边服务/购买」
    等商店标志排除，否则 2026-12-25 09:19 实机曾把商店误判为手牌而 hand_fail。
    """
    t = text or ""
    if not ("弃牌" in t or "出牌" in t):
        return False
    if "下一回合" in t or "桌边服务" in t or "购买" in t:
        return False
    return not any(k in t for k in ("竞秘成功", "竞秘失败", "竞秘胜利",
                                    "剩余出牌次数", "领取奖励"))


def is_result_page(text: str) -> bool:
    """红藤结算页（成功/失败，可能仍有领奖或重新挑战按钮）。"""
    t = text or ""
    return any(k in t for k in ("竞秘失败", "竞秘成功", "竞秘胜利")) and (
        "领取奖励" in t or "重新挑战" in t)


def is_shop_screen(text: str) -> bool:
    """桌边服务商店。

    商品描述里可能出现「回合开始时」「出牌」等牌桌词（如实机 2026-12-25
    「混沌召唤」）；教学/机制说明页也可能提到「桌边服务」（如「内幕交换」）。
    因此必须要求商店自己的「下一回合」按钮，或「桌边服务」同时带「购买」。
    """
    t = text or ""
    return "下一回合" in t or ("桌边服务" in t and "购买" in t)


class VineAuto:
    def __init__(self, live, log=print, focus=None, role=DEFAULT_ROLE):
        self.L = live
        self.g = live.g
        self.log = log
        self._ocr = None
        self.shot_i = 0
        self.role = role if role in ROLE_INFO else DEFAULT_ROLE
        info = ROLE_INFO[self.role]
        # 本局牌型估值（含已购商店升级）；每次新开局重置为基础值
        self.focus = focus or info.get("focus") or DEFAULT_FOCUS
        self.values = dict(VALUES)
        self.levels = {k: 1 for k in VALUES}
        self.informants = []
        self.info_values = {}
        self.shop_bought = []
        self.reset_run()

    # 角色的固定上限（出牌/弃牌次数仍从牌桌 OCR 读取）
    @property
    def role_info(self):
        return ROLE_INFO.get(self.role, ROLE_INFO[DEFAULT_ROLE])

    @property
    def hand_size(self):
        return int(self.role_info.get("hand", 8))

    @property
    def max_informants(self):
        return int(self.role_info.get("slots", 5))

    def reset_run(self):
        """新开一局：牌型升级、知情者与永久成长全部清零。"""
        self.values = dict(VALUES)
        self.levels = {k: 1 for k in VALUES}
        self.informants = []
        self.info_values = {}
        self.shop_bought = []

    # ----------------------------------------------------------- OCR 工具
    def _ocr_obj(self):
        if self._ocr is None:
            from sc.vision import Ocr
            self._ocr = Ocr()
        return self._ocr

    def _crop_text(self, frame, x0, y0, x1, y1, scale=2.0, min_score=0.25):
        try:
            crop = frame[int(y0):int(y1), int(x0):int(x1)]
            if crop is None or crop.size == 0:
                return ""
            crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            return self.L.text(img=crop, min_score=min_score).replace(" ", "")
        except Exception:
            return ""

    # ----------------------------------------------------------- 手牌识别
    def _hand_span(self, frame):
        """手牌白卡区域水平范围 (left, right_edge)；用于 10 张重叠布局动态算槽位。"""
        try:
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            mask = (hsv[:, :, 2] > 150) & (hsv[:, :, 1] < 80)
            cols = mask[600:780, 380:1180].sum(axis=0)
            idx = np.where(cols >= 30)[0]
            if not idx.size:
                return None
            left, right = 380 + int(idx[0]), 380 + int(idx[-1])
            if not (600 <= right - left + 1 <= 800):
                return None
            return left, right
        except Exception:
            return None

    def _hand_xs(self, frame):
        """按角色手牌上限给出手牌槽位左边缘。8 张用实机标定槽位；10 张在同一容器内压缩重叠。"""
        n = self.hand_size
        if n == 8:
            return CARD_XS
        span = self._hand_span(frame)
        if span:
            left, right = span
            step = (right - CARD_W - left) / max(1, n - 1)
            # 尔阁 10 张重叠时步进约 69；偏离过大说明检测到别的白块，用兜底槽位
            if 58.0 <= step <= 80.0:
                return tuple(int(round(left + i * step)) for i in range(n))
        return HAND_XS_10

    def _slots(self, frame):
        """手牌槽位 [(x,y,w,h)]（按 x 排序）。支持 8 张（红蔷薇等）与 10 张（尔阁）。

        实机卡片有时相邻贴在一起（连通域会并成一大块），所以不用连通域当主路径；
        固定槽位 x + 顶部白像素行检测（未选中 648~652，选中约上移 50）。
        10 张重叠布局只取可见宽度（≈步进），避免点数/花色裁到相邻牌。
        不是手牌画面（槽位都找不到白卡顶）返回 []。
        """
        n = self.hand_size
        xs = self._hand_xs(frame)
        step = ((xs[-1] - xs[0]) / max(1, n - 1)) if n > 1 else CARD_W
        # 10 张重叠：每张只露出约 69px，白卡行阈值相应放宽，裁切宽度限制在可见条内
        vis_w = CARD_W if n == 8 else int(max(48, min(CARD_W, step - 2)))
        need = 60 if n == 8 else 45
        try:
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            # 实机亮度会变：手牌白面 V≈150~245，低饱和；阈值 150/80 对旧、实机截图都稳定
            mask = (hsv[:, :, 2] > 150) & (hsv[:, :, 1] < 80)
            boxes = []
            for x0 in xs:
                # 不能让上方「出牌」按钮的亮面干扰（选牌后它变亮金色，y≈544~575），
                # 也不能让角色衣服的亮边干扰：要求连续 6 行都有足够白像素才算卡片上沿。
                col = mask[585:800, x0 + 2:x0 + 2 + max(30, vis_w - 4)]
                rows = col.sum(axis=1)
                run = 0
                top = None
                for yi, v in enumerate(rows):
                    if v >= need:
                        run += 1
                        if run >= 6:
                            top = 585 + yi - 5
                            break
                    else:
                        run = 0
                if top is None or top > 720:
                    return []
                boxes.append((x0, top, vis_w, CARD_H))
            return boxes
        except Exception:
            return []

    @staticmethod
    def _raised(boxes):
        # 未选中牌顶 y≈648~652；**选中**后整张上移约 55px → y≈594~595；
        # 鼠标悬停/高亮只上移约 36px → y≈610~614，不能算选中！阈值取 605。
        return tuple(i for i, (_x, y, _w, _h) in enumerate(boxes) if y < 605)

    @staticmethod
    def _suit(frame, x, y, w, h):
        try:
            x0, x1 = x + int(w * 0.07), x + int(w * 0.72)
            y0, y1 = y + int(h * 0.14), y + int(h * 0.66)
            a = frame[y0:y1, x0:x1].astype("int16")
            b, g, r = a[:, :, 0], a[:, :, 1], a[:, :, 2]
            masks = {
                "R": (r - b > 38) & (r - g > 37),
                "G": (g - r > 21) & (g - b > 7),
                "B": (b - r > 28) & (b - g > 17),
                "Y": (r - b > 40) & (g - b > 25) & (r - g < 60),
            }
            vals = sorted(((int(v.sum()), k) for k, v in masks.items()), reverse=True)
            if vals[0][0] >= 55 and (vals[1][0] == 0 or vals[0][0] >= 1.3 * vals[1][0]):
                return vals[0][1]
        except Exception:
            pass
        return None

    def _rank(self, frame, x, y, w, h):
        # 顶部白色行检测的是卡片上沿再往下 1~2px；OCR 裁切需要向上补 2px，否则 9 会被认成 6
        y = max(0, int(y) - 2)
        h = int(h) + 2
        card = frame[y:y + h, x:x + w]
        if card is None or card.size == 0:
            return None
        # 多裁切投票 + 提前收敛：同一张牌 9 有时被读成 6，60x60/50x40/36x50 等多数一致即停；
        # 常见牌只做 2 次 OCR，J 约 3 次（50x40 与 36x50 都会读成“一”），9 冲突时再多读两张验证。
        tries = [(60, 60, 4), (50, 40, 4), (36, 50, 5), (60, 60, 5), (40, 40, 4), (40, 36, 4)]
        votes = []
        for rw, rh, scale in tries:
            r = None
            try:
                crop = card[0:min(rh, h), 0:min(rw, w)]
                crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                res = self._ocr_obj().read(crop, min_score=0.15)
                for txt, _sc, _b in res:
                    r = _norm_rank(txt)
                    if r:
                        break
            except Exception:
                r = None
            if r:
                votes.append(r)
                cnt = Counter(votes)
                top = cnt.most_common()
                if top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]):
                    return top[0][0]
        if not votes:
            return None
        top = Counter(votes).most_common()
        if len(top) == 1 or top[0][1] > top[1][1]:
            return top[0][0]
        # 平票：优先 60x60（tries[0]）的读法
        return votes[0]

    def read_hand(self, frame):
        """读手牌：返回 dict cards/raised/boxes；读不全返回 None（张数按角色手牌上限）。"""
        boxes = self._slots(frame)
        n = len(boxes)
        if n != self.hand_size:
            return None
        cards = []
        for (x, y, w, h) in boxes:
            rank = self._rank(frame, x, y, w, h)
            suit = self._suit(frame, x, y, w, h)
            if not rank or not suit:
                return None
            cards.append(rank + suit)
        return {"cards": tuple(cards), "raised": self._raised(boxes), "boxes": boxes}

    # ----------------------------------------------------------- 输入
    def _blank(self):
        self.L.click(*BLANK_XY)
        time.sleep(0.7)

    def _click_exact(self, frame, words):
        try:
            hits = self.L.texts(frame)
        except Exception:
            hits = []
        for w in words:
            for item in hits:
                if str(item[0]).strip() == w:
                    b = item[-1]
                    self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
                    return w
        return None

    def _reset_selection(self, frame=None):
        """点左边「重置」清空选牌（实机点击抬起牌会偶发不落下；重置更稳）。"""
        try:
            frame = frame if frame is not None else self.L.frame()
            hits = [h for h in self.L.texts(frame) if h[0].strip() == "重置"]
            if hits:
                b = hits[0][-1]
                self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
            else:
                self.L.click(283, 655)
            return True
        except Exception:
            return False

    def _select(self, wanted):
        """在当前手牌上把选中集合调成 wanted；必要时先用「重置」清空，最多 3 轮验证。

        验证靠白卡顶部 y 的抬起集合；若像素读数与目标不一致就重读/重试，不盲点出牌。
        """
        wanted = tuple(sorted(wanted))
        for attempt in range(3):
            frame = self.L.frame()
            boxes = self._slots(frame)
            if len(boxes) != self.hand_size:
                time.sleep(0.4)
                continue
            raised = self._raised(boxes)
            if raised == wanted:
                return True
            if raised:
                # 选牌状态不对：先清空全部，再从零选目标（比逐张取消稳）
                self._reset_selection(frame)
                time.sleep(0.55)
                frame = self.L.frame()
                boxes = self._slots(frame)
                if len(boxes) != self.hand_size:
                    continue
                raised = self._raised(boxes)
            for i in wanted:
                if i in raised:
                    continue
                x, y, w, h = boxes[i]
                self.L.click(x + w // 2, y + int(h * 0.52))
                time.sleep(0.34)
            time.sleep(0.45)
            frame = self.L.frame()
            boxes = self._slots(frame)
            if boxes and self._raised(boxes) == wanted:
                return True
        return False

    def _action_click(self, action):
        # 以 OCR 文本找按钮（坐标保底），避免点击禁用状态
        frame = self.L.frame()
        t = self.L.text(frame)
        word = "弃牌" if action == "discard" else "出牌"
        m = re.search(word + r"[^\d]{0,4}(\d+)", t)
        if m and int(m.group(1)) <= 0:
            self.log(f"{word}次数为 0，不能执行 {action}")
            return False
        hits = [h for h in self.L.texts(frame) if h[0].strip().startswith(word)]
        if hits:
            b = hits[0][-1]
            self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
        else:
            self.L.click(*(DISCARD_XY if action == "discard" else PLAY_XY))
        return True

    # ----------------------------------------------------------- 导航
    @staticmethod
    def is_world(t):
        return ("召唤马匹" in t) or ("功能轮盘" in t)

    def ensure_world(self, tries=8):
        for _ in range(tries):
            t = self.L.text()
            if self.is_world(t):
                return True
            if "暂停中" in t and "继续" in t:
                self._click_exact(self.L.frame(), ("继续", "继续制作", "继续游戏"))
                time.sleep(1.0)
                continue
            if "是否退出红藤" in t or ("返回" in t and "退出" in t):
                self._click_exact(self.L.frame(), ("退出", "确认"))
                time.sleep(1.8)
                continue
            self.L.press("esc")
            time.sleep(1.3)
        return self.is_world(self.L.text())

    def goto_lobby(self):
        """世界 → 城中动向 → 万能事务 → 红藤秘弈 → 快速移动 → 牌桌 F → 主界面。"""
        if not self.ensure_world():
            self.log("不在世界，无法进入红藤")
            return False
        self.L.press("esc")
        time.sleep(1.5)
        for _ in range(6):
            t = self.L.text()
            if "城中动向" in t:
                break
            time.sleep(0.7)
        if "城中动向" not in self.L.text():
            self.log("菜单没找到 城中动向")
            return False
        self.L.dclick_text("城中动向")
        for _ in range(10):
            time.sleep(0.7)
            if "万能事务" in self.L.text():
                break
        if "万能事务" not in self.L.text():
            self.log("城中动向页没找到 万能事务")
            return False
        self.L.click_text("万能事务")
        for _ in range(8):
            time.sleep(0.6)
            if "红藤秘弈" in self.L.text():
                break
        if "红藤秘弈" not in self.L.text():
            self.log("万能事务页没找到 红藤秘弈")
            return False
        self.L.click_text("红藤秘弈", region=(350, 380, 340, 260))
        t = ""
        for _ in range(10):
            time.sleep(0.7)
            t = self.L.text()
            if "快速移动" in t:
                break
        if "快速移动" not in t:
            self.log("红藤地图页没有 快速移动", t[:80])
            return False
        self.L.click_text("快速移动", region=(1000, 700, 520, 170))
        for _ in range(30):
            time.sleep(1.0)
            t = self.L.text()
            if self.is_world(t):
                break
        if not self.is_world(t):
            self.log("快速移动后没落地", t[:100])
            return False
        # 走到牌桌前，出现 F 提示（OCR 会再读到一次 红藤秘弈）
        for i in range(12):
            t = self.L.text()
            if t.count("红藤秘弈") >= 2:
                break
            self.g.key_down("w")
            time.sleep(0.24)
            self.g.key_up("w")
            time.sleep(0.35)
        for attempt in range(3):
            self.g.key_down("f")
            time.sleep(0.14)
            self.g.key_up("f")
            time.sleep(1.6)
            t = self.L.text()
            if (not self.is_world(t)) and any(k in t for k in ("红藤秘弈", "挑战", "继续游戏") + ROLE_ORDER):
                break
            # 再靠近一点
            self.g.key_down("w")
            time.sleep(0.22)
            self.g.key_up("w")
            time.sleep(0.4)
        # 等主界面（关卡轮播/挑战/已通关）
        for _ in range(10):
            time.sleep(0.7)
            t = self.L.text()
            if "挑战" in t or "继续游戏" in t or any(r in t for r in ROLE_ORDER):
                return True
        self.log("按 F 后没进红藤主界面", t[:100])
        return False

    def open_stage_select(self):
        """主界面 → 点『挑战』→ 关卡选择页（不点开始/继续）。返回页面文本。"""
        t = self.L.text()
        if "关卡选择" in t:
            return t
        if "挑战" not in t:
            return t
        self.L.click_text("挑战", region=(1050, 700, 450, 150))
        time.sleep(1.5)
        for _ in range(4):
            time.sleep(0.6)
            t = self.L.text()
            if "关卡选择" in t or "开始竞秘" in t or "继续竞秘" in t:
                break
        return t

    def start_game(self):
        """在关卡选择页点『开始竞秘』或『继续竞秘/继续游戏』。"""
        frame = self.L.frame()
        t = self.L.text(frame)
        for w in ("继续竞秘", "继续游戏", "开始竞秘"):
            hits = [h for h in self.L.texts(frame) if w in h[0]]
            if hits:
                b = hits[0][-1]
                self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
                self.log(f"点击「{w}」")
                time.sleep(1.0)
                return True
        self.log("关卡选择页没找到开始/继续按钮")
        return False

    # ----------------------------------------------------------- 角色识别 / 切换
    def _read_role_passive(self, frame):
        """大厅左侧被动说明（清晰印刷体；参考 ROI 1280x720 [85,200,315,185] → 本基准帧）。"""
        if frame is None:
            return ""
        return self._crop_text(frame, 100, 236, 484, 466, scale=2.0, min_score=0.15)

    def lobby_role(self, frame=None, text=None):
        """识别大厅当前角色：{'role','unlocked','passive'}；不像角色大厅返回 None。"""
        if frame is None:
            try:
                frame = self.L.frame()
            except Exception:
                frame = None
        if text is None:
            try:
                text = self.L.text(frame)
            except Exception:
                text = ""
        passive = self._read_role_passive(frame)
        role = role_from_text(passive, text)
        if role is None:
            return None
        return {"role": role, "unlocked": "挑战" in (text or ""), "passive": passive}

    @staticmethod
    def is_lobby(text):
        """角色大厅页（不是关卡选择/对局/结算/世界）。

        注意不能用「回合」一刀切排除：阿芙/边沁的被动说明本身就含“每回合/回合结束”。
        """
        t = text or ""
        if any(k in t for k in ("关卡选择", "开始竞秘", "继续竞秘", "继续游戏", "回合开始",
                                "竞秘成功", "竞秘失败", "竞秘胜利", "红藤尽头", "桌边服务",
                                "领取奖励", "购买", "快速移动", "当信息成为权力",
                                "内幕交换", "教学")):
            return False
        if re.search(r"回合\s*\d+\s*/\s*\d+", t):
            return False
        if "挑战" not in t:
            return False
        return any(k in t for k in ("红藤", "已通关", "挑战赛") + ROLE_ORDER)

    def _click_role_arrow(self):
        """点大厅右箭头（>E）：优先用 OCR 定位右侧箭头文字，实在读不到才按基准坐标点。"""
        try:
            frame = self.L.frame()
            for h in self.L.texts(frame):
                txt = str(h[0]).strip().replace(" ", "")
                b = h[-1]
                cx, cy = int(b[0] + b[2] // 2), int(b[1] + b[3] // 2)
                if cx > 1350 and 330 <= cy <= 520 and re.fullmatch(r"[>》]?[Ee]|[Ee][>》]?", txt):
                    self.L.click(cx, cy)
                    return (cx, cy)
        except Exception:
            pass
        self.L.click(*ROLE_NEXT_XY)
        return ROLE_NEXT_XY

    def switch_role(self, target, max_clicks=8):
        """在大厅把当前角色切到 target（点右箭头循环），核对被动说明后才算成功。

        返回 {'ok', 'role', 'switched', 'clicks', ...}。未解锁/读不清/切不动都返回
        ok=False，由上层停止，不盲点「挑战」。
        """
        if target not in ROLE_INFO:
            return {"ok": False, "reason": "unknown_role", "role": target}
        last = None
        clicks = 0
        for i in range(max_clicks + 1):
            cur = self.lobby_role()
            if cur is None:
                time.sleep(0.8)
                continue
            last = cur
            if cur["role"] == target:
                if not cur["unlocked"]:
                    return {"ok": False, "reason": "locked", "role": target,
                            "passive": cur["passive"]}
                if clicks:
                    self.log(f"角色切换 → {target}（{ROLE_INFO[target]['note']}）")
                return {"ok": True, "role": target, "switched": bool(clicks),
                        "clicks": clicks, "passive": cur["passive"]}
            if i == max_clicks:
                break
            # 点大厅右箭头（>E）：循环到下一个角色
            self._click_role_arrow()
            clicks += 1
            time.sleep(1.0)
            for _ in range(6):
                nxt = self.lobby_role()
                if nxt is not None and nxt["role"] != cur["role"]:
                    break
                time.sleep(0.6)
        reason = "unreadable" if last is None else "not_found"
        return {"ok": False, "reason": reason,
                "role": last["role"] if last else None, "clicks": clicks}

    # ----------------------------------------------------------- 对局
    # ----------------------------------------------------------- 商店（桌边服务）
    def _read_shop_clues(self, frame):
        """左上角秘密线索数（如 25）。读不到返回 None。

        多个裁切框/缩放投票后取最大值：实机里 19 有时被单次 OCR 漏掉十位读成 5、
        把 24 读成 2；同一块画面只含这一个计数器时，较大且不超过 300 的读法更可靠。
        不把 0/5（知情者槽）或商店价格区纳入裁切，避免读到别的数字。
        """
        boxes = (
            ((200, 18, 380, 92), 2.5),
            ((230, 25, 340, 80), 3.0),
            ((180, 10, 430, 100), 2.0),
            ((150, 10, 500, 110), 2.5),
        )
        cands = []
        for box, sc in boxes:
            txt = self._crop_text(frame, *box, scale=sc).replace(" ", "")
            for m in re.finditer(r"\d{1,3}", txt):
                try:
                    v = int(m.group())
                except Exception:
                    continue
                if 0 <= v <= 300:
                    cands.append(v)
        if not cands:
            return None
        return max(cands)

    def _ocr_lines(self, frame, box, scale=2.2, min_score=0.2):
        """给一个带标题/描述的商店格，返回按行 OCR（原始坐标系的相对坐标）。"""
        try:
            x0, y0, x1, y1 = [int(v) for v in box]
            crop = frame[y0:y1, x0:x1]
            crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            out = []
            for txt, sc, b in self._ocr_obj().read(crop, min_score=min_score):
                t = re.sub(r"\s+", "", txt or "")
                if not t:
                    continue
                out.append({"text": t, "x": b[0] / scale, "y": b[1] / scale,
                            "w": b[2] / scale, "h": b[3] / scale, "score": sc})
            out.sort(key=lambda d: (round(d["y"] / 6.0), d["x"]))
            return out
        except Exception:
            return []

    def read_shop_offers(self, frame):
        """读商店：返回 (clues, offers)。

        offer 含 slot/kind/dchips/dmult/title/informant/price/point/label/btn：
        升级由「提升XX等级」识别；知情者由标题精确匹配 INFORMANT_DEFS；
        其余商品（火漆印章等）只记录，不自动买。
        """
        clues = self._read_shop_clues(frame)
        offers = []
        for slot, reg in SHOP_SLOTS.items():
            lines = self._ocr_lines(frame, reg["label"])
            label = "".join(l["text"] for l in lines)
            m = UPGRADE_RE.search(label)
            kind = m.group(1) if (m and m.group(1) in VALUES) else None
            dchips = int(m.group(2)) if m else 0
            dmult = int(m.group(3)) if m else 0
            title = ""
            tops = [l for l in lines if l["y"] <= 42]
            if tops:
                title = min(tops, key=lambda l: l["x"])["text"]
            elif lines:
                title = lines[0]["text"]
            informant = title if title in INFORMANT_DEFS else None
            btn = self._crop_text(frame, *reg["btn"], scale=3.0).replace(" ", "")
            if "购买" not in btn:
                continue
            # 价格/购买点：用按钮区域 OCR 框定位（“购买”左边最近的数字是价格）
            price = None
            point = reg["point"]
            buy_box = None
            digits = []
            try:
                x0, y0, x1, y1 = reg["btn"]
                crop = frame[y0:y1, x0:x1]
                crop = cv2.resize(crop, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)
                for txt, sc, b in self._ocr_obj().read(crop, min_score=0.2):
                    tt = (txt or "").strip()
                    cx, cy = b[0] + b[2] / 2.0, b[1] + b[3] / 2.0
                    if "购买" in tt and buy_box is None:
                        buy_box = (cx, cy, b)
                    if re.fullmatch(r"\d{1,2}", tt):
                        digits.append((cx, cy, int(tt)))
                if buy_box:
                    bx, by, bb = buy_box
                    point = (int(x0 + bx / 3.0), int(y0 + by / 3.0))
                    cand = [d for d in digits if d[0] < bx - 20 and abs(d[1] - by) < 35]
                    if cand:
                        price = max(cand, key=lambda z: z[0])[2]
            except Exception:
                pass
            if price is None:
                # 数字 OCR 失败时的兜底：升级价 3；知情者用图鉴标价
                nums = [int(x) for x in re.findall(r"\d+", btn) if 1 <= int(x) <= 99]
                if nums:
                    price = min(nums)
                elif kind:
                    price = 3
                elif informant:
                    price = int(INFORMANT_DEFS[informant].get("cost", 0) or 0) or None
            offers.append({"slot": slot, "kind": kind, "dchips": dchips, "dmult": dmult,
                           "title": title, "informant": informant,
                           "price": price, "point": point, "label": label, "btn": btn})
        return clues, offers

    def do_shop(self, frame=None):
        """购买知情者/目标牌型升级。

        知情者按 INFORMANT_DEFS 的可计分能力与价格排序购买；牌型升级
        除散证外都可买，focus 优先；火漆印章等其它商品不自动买。
        每次购买后核对秘密线索减少；未确认立即停手并留影，绝不重复点。
        """
        frame = frame if frame is not None else self.L.frame()
        clues_before, offers = self.read_shop_offers(frame)
        if clues_before is None:
            self.log("商店：读不到秘密线索，跳过购买")
            return {"clues_before": None, "clues_after": None, "bought": []}
        summary = ", ".join(
            f"{o['slot']}:{o.get('informant') or o['kind'] or '其他'}:{o.get('title') or ''} {o['price']}线索"
            for o in offers) or "无"
        self.log(f"商店：线索 {clues_before}，角色={self.role}，focus={self.focus}，"
                 f"知情者{len(self.informants)}/{self.max_informants}；{summary}")
        bought = []
        clues = clues_before
        actions = plan_shop_actions(offers, clues, focus=self.focus,
                                    owned=len(self.informants),
                                    max_informants=self.max_informants, role=self.role)
        for typ, o, _score in actions:
            f2 = self.L.frame()
            t2 = self.L.text(f2)
            c2 = self._read_shop_clues(f2)
            if c2 is None:
                c2 = clues
            price = int(o["price"] or 0)
            if not price or c2 < price:
                self.log(f"商店：线索 {c2} < {price}，跳过 {o.get('title') or o.get('kind')}")
                continue
            if typ == "informant" and len(self.informants) >= self.max_informants:
                self.log("商店：知情者槽已满，停止买知情者")
                continue
            if "购买" not in t2 and "桌边服务" not in t2:
                self.log("商店画面已变化，停止购买")
                break
            self.L.click(*o["point"])
            c3 = None
            t3 = ""
            dialog_handled = False
            last_low = None
            # 购买后线索计数器会播放滚动动画；2026-12-25 实机在动画中单次读取曾把
            # 60-9=51 读成 9、64-10=54 读成 10。等首帧动画结束，并要求连续两次
            # 读到同一个已扣款值后再认定，避免把中间帧写进状态/日志。
            for i in range(10):
                time.sleep(2.0 if i == 0 and not dialog_handled else 0.55)
                f3 = self.L.frame()
                t3 = self.L.text(f3)
                if not dialog_handled and ("确认" in t3 or "确定" in t3) and ("取消" in t3 or "是否" in t3):
                    self._click_exact(f3, ("确认", "确定"))
                    dialog_handled = True
                    last_low = None
                    time.sleep(2.0)
                    continue
                val = self._read_shop_clues(f3)
                if val is not None and val <= c2 - price:
                    if last_low == val:
                        c3 = val
                        break
                    last_low = val
                elif val is not None:
                    last_low = None
            if c3 is not None and c3 <= c2 - price:
                clues = c3
                if typ == "informant":
                    name = o["informant"]
                    self.informants.append(name)
                    self.info_values.setdefault(name, 0)
                    rec = {"slot": o["slot"], "type": "informant", "name": name,
                           "cost": c2 - c3, "clues": [c2, c3],
                           "owned": len(self.informants)}
                    self.log(f"商店购买知情者「{name}」：线索 {c2}→{c3}，"
                             f"槽 {len(self.informants)}/{self.max_informants}，当前已买 {self.informants}")
                else:
                    kind = o["kind"]
                    base, mult = self.values.get(kind, VALUES[kind])
                    self.values[kind] = (base + o["dchips"], mult + o["dmult"])
                    self.levels[kind] = self.levels.get(kind, 1) + 1
                    rec = {"slot": o["slot"], "type": "upgrade", "kind": kind,
                           "dchips": o["dchips"], "dmult": o["dmult"],
                           "cost": c2 - c3, "clues": [c2, c3],
                           "value": self.values[kind], "level": self.levels[kind]}
                    self.log(f"商店购买 {kind} 升级（Lv{self.levels[kind]}）"
                             f"+{o['dchips']}传闻+{o['dmult']}可信度："
                             f"线索 {c2}→{c3}，估值→{self.values[kind]}")
                bought.append(rec)
                self.shop_bought.append(rec)
            else:
                if self._read_shop_clues(self.L.frame()) is None:
                    self._shot(t3, "vine_shop_unverified")
                self.log(f"商店购买未确认（{o['slot']} {o.get('title') or typ}，"
                         f"线索 {c2}→{c3}），停止购买")
                break
        return {"clues_before": clues_before, "clues_after": clues,
                "bought": bought, "informants": list(self.informants)}

    def play(self, max_steps=160, time_limit=600, stop_at_shop=False):
        """从竞秘对局/回合开始开始推，直到结算页或未知页面。返回 dict。"""
        end = time.time() + time_limit
        started = False
        unknown_hits = 0
        transient_wait = 0
        transient_since = None
        blank_wait = 0
        hand_fail = 0
        last_skip = 0.0
        last_text = ""
        for step in range(max_steps):
            _stop.check()
            if time.time() > end:
                return {"stop": "timeout", "text": last_text[:160]}
            # 用户切走/桌面 Start 菜单等：不要盲点，先重新拉前台；拉不回来就停
            try:
                if not self.g.is_foreground():
                    self.g.focus()
                    time.sleep(0.4)
                    if not self.g.is_foreground():
                        return {"stop": "not_foreground", "text": last_text[:160]}
            except Exception:
                pass
            # 鼠标停在某张手牌上会让它悬停变金/上移 ~36px，导致点数花色 OCR 失败；先把指针移到空白处
            try:
                self.L.move(760, 200)
                time.sleep(0.12)
            except Exception:
                pass
            frame = self.L.frame()
            t = self.L.text(frame)
            last_text = t
            # 暂停菜单（意外弹出）：继续
            if "暂停中" in t and ("继续" in t or "继续竞秘" in t):
                self._click_exact(frame, ("继续", "继续游戏"))
                time.sleep(0.8)
                continue
            # 加载过场（红藤秘弈 + 当信息成为权力 + 60% 之类）：等
            if "当信息成为权力" in t or (re.search(r"\d+%", t) and "红藤秘弈" in t):
                unknown_hits = 0
                time.sleep(1.2)
                continue
            # 大世界里（未进入活动，或中途被退出）：交给上层重新进入，不在这里乱点
            if self.is_world(t) and "对话" not in t:
                return {"stop": "world", "text": t[:160]}
            # 红藤教学/机制提示页（如实机 2026-12-25 难度提升后的「红藤秘弈-内幕交换」，
            # 正文会提到“桌边服务”）：点「确定」继续，且必须先于商店/手牌判断。
            if "确定" in t and any(k in t for k in ("内幕交换", "教学", "规则", "玩法")):
                w = self._click_exact(frame, ("确定",))
                if w:
                    self.log("红藤提示页 → 确定")
                    time.sleep(0.9)
                    continue
            # 手牌画面：按钮文字「弃牌/出牌」在时才读手牌和次数；读手牌 8 张×OCR 很贵，
            # 不要在每个过渡帧都调用（否则一次发牌动画会卡很久）。
            hand = None
            counts = None
            # 注意：「剩余出牌次数」也含“出牌”两字（回合结算页），商店描述也可能
            # 含“弃牌/出牌”；统一用 is_hand_buttons 排除这些画面。
            btn_words = is_hand_buttons(t)
            if btn_words:
                # 选中的牌会被金色高亮，花色/点数 OCR 都会变差（红玫瑰被染成金黄）。
                # 先点「重置」把所有牌放下再识别，保证每次决策都在未选中的原始牌面上读。
                try:
                    boxes0 = self._slots(frame)
                    if boxes0 and self._raised(boxes0):
                        self._reset_selection(frame)
                        time.sleep(0.55)
                        frame = self.L.frame()
                        t = self.L.text(frame)
                except Exception:
                    pass
                hand = self.read_hand(frame)
                if hand:
                    counts = parse_counts(t)
                    if counts is None:
                        # 读按钮区域兜底
                        td = self._crop_text(frame, 500, 530, 610, 582)
                        tp = self._crop_text(frame, 925, 530, 1040, 582)
                        counts = parse_counts(td + " | " + tp)
                    if counts is not None:
                        discards, plays = counts
                        needed = parse_needed(t)
                        action, chosen, why = choose_action(
                            hand["cards"], discards, plays, needed, values=self.values,
                            informants=self.informants, informant_values=self.info_values,
                            levels=self.levels,
                            clue_saver=self.role_info.get("clue_saver", False))
                        self.log(f"[{step}] 角色={self.role} 手牌={hand['cards']} 已选={hand['raised']} "
                                 f"出={plays} 弃={discards} 需={needed} "
                                 f"知情者={self.informants or '无'} → {action} {chosen} ({why})")
                        if not self._select(chosen):
                            self.log("选牌失败，重读")
                            unknown_hits += 1
                            if unknown_hits >= 4:
                                self._shot(t, "vine_select_fail")
                                return {"stop": "select_fail", "text": t[:160]}
                            continue
                        if not self._action_click(action):
                            return {"stop": "no_button", "text": t[:160]}
                        if action == "play":
                            # 永久成长知情者（双射之冠等）在本次出牌后 +delta。
                            try:
                                played = [hand["cards"][i] for i in chosen]
                                kind0, _, _ = score5(played, values=self.values)
                                for nm, delta in scaling_triggered(kind0, played):
                                    if nm in self.informants:
                                        self.info_values[nm] = self.info_values.get(nm, 0) + delta
                                        self.log(f"知情者成长：{nm} +{delta} → {self.info_values[nm]}")
                            except Exception:
                                pass
                        transient_since = None
                        time.sleep(1.3)
                        continue
                elif "回合" in t or re.search(r"\d+级", t):
                    # 有按钮词但手牌 OCR 读不全：短重试，不进入长动画等待
                    hand_fail += 1
                    if hand_fail >= 6:
                        self._shot(t, "vine_hand_fail")
                        return {"stop": "hand_fail", "text": t[:160]}
                    time.sleep(0.5)
                    continue
            else:
                hand_fail = 0
            # 回合结算/发牌动画：5 张出牌放大展示、剩余手牌在底部补牌中；此时没有按钮文字，
            # OCR 只有 回合/级/我方/对方。给足时间（最多约 120 次 × ~1s），不要提前判未知。
            if ("回合" in t or ("我方" in t and "对方" in t) or re.search(r"\d+级", t)) \
                    and "竞秘" not in t and not is_shop_screen(t):
                if transient_since is None:
                    transient_since = time.time()
                if time.time() - transient_since <= 180:
                    # 发牌/计分动画很慢（实测一轮可等 >60s）：点空白跳过动画；
                    # 760,790 在手牌下方/提示区，不会点飞牌（这里没有手牌按钮文字才会进来）
                    if time.time() - last_skip >= 1.0:
                        self.L.click(760, 790)
                        last_skip = time.time()
                    time.sleep(0.55)
                    continue
            else:
                transient_since = None
            # 红藤终局（12 回合通关后的结算选择）：同样带「竞秘成功/胜利奖励」，
            # 但必须先点「结算」而不是按普通回合处理；位置过滤用真实 box 计算中心。
            if "红藤尽头" in t:
                hits = []
                for h in self.L.texts(frame):
                    if str(h[0]).strip() != "结算":
                        continue
                    b = h[-1]
                    cx = int(b[0] + b[2] // 2)
                    cy = int(b[1] + b[3] // 2)
                    if cy > 650 and cx < 780:
                        hits.append((cx, cy))
                if hits:
                    cx, cy = hits[0]
                    self.L.click(cx, cy)
                    self.log(f"红藤终局 → 点「结算」@ ({cx},{cy})")
                    time.sleep(1.2)
                    continue
                self.log("红藤终局提示页没找到「结算」按钮，停止")
                self._shot(t, "vine_final_prompt_no_settle")
                return {"stop": "no_settle_button", "text": t[:400]}
            # 单回合结算页（竞秘成功/回合 n/8/秘密线索/胜利奖励/剩余出牌次数，底部点击空白继续）
            # OCR 常漏掉底部小字，所以没有“领取奖励/退出/重新挑战”的「竞秘成功」按回合继续处理。
            if any(k in t for k in ("竞秘失败", "竞秘成功", "竞秘胜利")):
                if "领取奖励" in t or ("退出" in t and "重新挑战" in t):
                    return {"stop": "result", "text": t[:400], "frame": frame}
                if ("秘密线索" in t or "胜利奖励" in t or "剩余出牌" in t or "回合" in t
                        or "点击空白" in t or "点击任意处" in t):
                    self.L.click(760, 790)
                    time.sleep(0.9)
                    continue
            if "点击空白" in t or "点击任意处" in t:
                self.L.click(760, 790)
                time.sleep(0.8)
                continue
            if "回合开始" in t and not is_shop_screen(t):
                self._blank()
                time.sleep(0.5)
                started = True
                continue
            # 商店（秘密交易/桌边服务）：stop_at_shop 时截图返回供布局校准；否则跳过
            if is_shop_screen(t):
                if stop_at_shop:
                    self._shot(t, "vine_shop")
                    return {"stop": "shop", "text": t[:600], "frame": frame}
                if any(k in t for k in ("桌边服务", "购买", "更换")):
                    try:
                        self.do_shop(frame)
                    except Exception as e:  # noqa: BLE001
                        self.log(f"商店购买异常，跳过购买：{e}")
                hits = [h for h in self.L.texts(frame) if "下一回合" in h[0]]
                if hits:
                    b = hits[0][-1]
                    self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
                else:
                    self.L.click(950, 780)
                self.log("商店 → 下一回合")
                time.sleep(1.4)
                continue
            # 关卡选择/主界面（被退出后可能停在这）
            if "开始竞秘" in t or "继续竞秘" in t:
                self.start_game()
                continue
            if "关卡选择" in t:
                self.start_game()
                continue
            # 纯 UID/空帧（回合胜利动画、黑屏过场）：不要当未知画面，最多等 ~24s
            clean = re.sub(r"UID[:：]?\d+|\d+\s*ms", "", t)
            if len(re.sub(r"[|｜\s]", "", clean)) < 6:
                blank_wait += 1
                if blank_wait <= 30:
                    if time.time() - last_skip >= 1.0:
                        self.L.click(760, 790)
                        last_skip = time.time()
                    time.sleep(0.55)
                    continue
            else:
                blank_wait = 0
            # 未知：留影并停下，避免盲点
            unknown_hits += 1
            if unknown_hits >= 5:
                self._shot(t, "vine_unknown")
                return {"stop": "unknown", "text": t[:260]}
            time.sleep(0.7)
        return {"stop": "max_steps", "text": last_text[:160]}

    def _shot(self, t, name):
        self.shot_i += 1
        try:
            p = self.L.save(f"{name}_{self.shot_i}")
            self.log(f"截图 {p} | OCR: {t[:200]}")
        except Exception:
            pass

    def claim_result(self, allowed=True):
        """结算页领取红藤奖励：只有确认是结算页、读到消耗且空闲行程足够、点击一次后新画面确认消失。

        返回 {'claimed': bool, 'reason': ..., 'cost': int|None, 'idle_before': int|None, 'idle_after': ...}
        """
        out = {"claimed": False, "reason": "", "cost": None, "idle_before": None, "idle_after": None}
        frame = self.L.frame()
        t = self.L.text(frame)
        if not any(k in t for k in ("竞秘失败", "竞秘成功", "竞秘胜利")) or "领取奖励" not in t:
            out["reason"] = "not_result"
            return out
        mc = re.search(r"消耗[^\d]{0,4}(\d+)", t)
        me = re.search(r"(\d+)\s*/\s*300", t)
        cost = int(mc.group(1)) if mc else None
        idle = int(me.group(1)) if me else None
        out["cost"], out["idle_before"] = cost, idle
        if not allowed:
            out["reason"] = "budget"
            return out
        if cost is None or not (1 <= cost <= 100):
            out["reason"] = "no_cost"
            return out
        if idle is not None and idle < cost:
            out["reason"] = "not_enough_idle"
            return out
        # 点击前再核对一次画面（防止页面已变化）
        frame = self.L.frame()
        t = self.L.text(frame)
        if "领取奖励" not in t or "获得道具" not in t:
            out["reason"] = "page_changed"
            return out
        hits = [h for h in self.L.texts(frame) if h[0].strip() == "领取奖励"]
        if hits:
            b = hits[0][-1]
            self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
        else:
            self.L.click(1054, 804)
        self.log(f"结算页领取奖励：消耗 {cost}，空闲行程 {idle} → 等待确认")
        time.sleep(1.2)
        # 可能有二次确认弹窗
        t2 = self.L.text()
        if ("确认" in t2 or "确定" in t2) and ("是否" in t2 or "取消" in t2):
            w = self._click_exact(self.L.frame(), ("确认", "确定"))
            self.log(f"领取确认弹窗 → {w}")
            time.sleep(1.2)
        # 新画面验证：领取奖励按钮消失 + 获得道具/重新挑战出现
        ok = False
        for _ in range(5):
            t2 = self.L.text()
            me2 = re.search(r"(\d+)\s*/\s*300", t2)
            out["idle_after"] = int(me2.group(1)) if me2 else out["idle_after"]
            if "领取奖励" not in t2 and ("获得道具" in t2 or "重新挑战" in t2):
                ok = True
                break
            time.sleep(0.9)
        if ok:
            out["claimed"] = True
            out["reason"] = "ok"
            # 若读到了行程变化，再记录一次
            me3 = re.search(r"(\d+)\s*/\s*300", self.L.text())
            if me3:
                out["idle_after"] = int(me3.group(1))
            self.log(f"领取成功：消耗 {cost}，空闲行程 {idle} → {out['idle_after']}")
        else:
            out["reason"] = "unverified"
            self.log("领取后未确认到「领取奖励」消失/获得道具画面，保留现场，不重复点击")
            self._shot(t2, "vine_claim_unverified")
        return out

    def exit_activity(self, tries=12):
        """从结算页/活动主界面退出回世界（不点重新挑战/结算）。"""
        for _ in range(tries):
            t = self.L.text()
            if self.is_world(t):
                return True
            frame = self.L.frame()
            if any(k in t for k in ("竞秘失败", "竞秘成功", "竞秘胜利")):
                # 2026-12-31 live: the win settlement offers 领取奖励 / 跳过,
                # with no 退出 button.  If no claim was made (budget 0 or OCR
                # could not safely verify the cost), discard-and-leave is the
                # exact 跳过 button, never 领取奖励/重新挑战.
                if self._click_exact(frame, ("跳过",)):
                    self.log("红藤结算：未领奖，点「跳过」离开结算")
                    time.sleep(1.5)
                    continue
                if "退出" in t:
                    self._click_exact(frame, ("退出",))
                    time.sleep(1.5)
                    continue
            if ("是否" in t and ("退出" in t or "确认" in t)) and "取消" in t:
                self._click_exact(frame, ("退出", "确认"))
                time.sleep(1.8)
                continue
            if "红藤" in t and ("挑战" in t or "关卡选择" in t or "开始竞秘" in t
                                or any(r in t for r in ROLE_ORDER)):
                self.L.click(1470, 45)
                time.sleep(1.4)
                continue
            if "当信息成为权力" in t or re.search(r"\d+%", t):
                time.sleep(1.0)
                continue
            self.L.press("esc")
            time.sleep(1.2)
        return self.is_world(self.L.text())

    def exit_to_world(self, tries=10):
        for _ in range(tries):
            t = self.L.text()
            if self.is_world(t):
                return True
            if "是否退出红藤" in t or ("返回" in t and "退出" in t):
                w = self._click_exact(self.L.frame(), ("退出", "确认"))
                self.log(f"退确认 → {w}")
                time.sleep(2.0)
                continue
            if "是否" in t and ("确认" in t or "退出" in t):
                w = self._click_exact(self.L.frame(), ("确认", "退出"))
                time.sleep(1.8)
                continue
            if "红藤" in t and ("挑战" in t or "关卡选择" in t or any(r in t for r in ROLE_ORDER)):
                self.L.click(1470, 45)
                time.sleep(1.4)
                continue
            self.L.press("esc")
            time.sleep(1.2)
        return self.is_world(self.L.text())


def run_vine(live, log=print, max_steps=800, time_limit=1200, enter=True,
             claims=1, max_runs=None, exit_world=True, keep_playing=False,
             role=DEFAULT_ROLE):
    """完整流程：进入红藤 → 大厅切换角色 → 挑战/继续 → 自动对局（小丑牌式计分；商店按角色偏好购买）
    → 结算领奖（上限 claims 次）→ 退出回世界。

    role：红蔷薇/阿芙/劳伦/边沁/尔阁/库拉蒂（默认红蔷薇）。脚本在大厅按右箭头循环切到目标角色，
    用被动说明 OCR 核对，未解锁或切不动则停止；角色机制影响手牌上限、知情者槽位和商店购买偏好。
    claims=0 表示只玩不领；默认 1。领奖消耗 = 结算道具数 ×5 空闲行程（实测 2件=10、4件=20、5件=25）。
    keep_playing=True 时，领奖预算/空闲行程用完后仍继续「重新挑战」下一局（不再点领奖、不扣行程），
    直到达到 max_runs 或遇到无法确认的画面；默认 False 保持原来的「最多领 claims 次」行为。
    max_runs=None 时：普通模式=最大 1/claims 局；连续模式=100 局。
    一局约 10~15 分钟（动画已用点空白跳过；OCR 仍是主要耗时）。返回 dict。
    """
    role = role or DEFAULT_ROLE
    if role not in ROLE_INFO:
        log(f"未知角色 {role}；可选：{'/'.join(ROLE_ORDER)}")
        return {"stop": "bad_role", "runs": [], "claimed": 0, "role": role}
    v = VineAuto(live, log=log, role=role)
    role_state = {"role": role, "switched": False, "checked": False}
    claims_left = max(0, int(claims))
    if max_runs is None:
        max_runs = 100 if keep_playing else max(1, claims_left)
    else:
        max_runs = max(0, int(max_runs))
    results = []
    claimed = 0
    runs = 0
    started_run = False  # 刚点完「重新挑战」：即使首帧 OCR 空白也直接进入 play，不误走进入链
    try:
        while runs < max_runs:
            t = v.L.text()
            # 大世界 HUD 里也可能带着“红藤秘弈”目标/交互提示，不能算已在活动界面
            in_activity = started_run or (
                (not v.is_world(t)) and any(
                    k in t for k in ("红藤秘弈", "竞秘", "关卡选择", "回合") + ROLE_ORDER))
            started_run = False
            if enter and not in_activity:
                if not v.is_world(t) and "红藤" not in t:
                    v.ensure_world()
                if not v.goto_lobby():
                    return {"stop": "no_lobby", "runs": results, "claimed": claimed,
                            "role": role_state}
                t = v.L.text()
            # 角色：只在大厅页切换（点右箭头循环 + 被动说明核对）；切完再进挑战
            lobby_fn = getattr(v, "is_lobby", None)
            switch_fn = getattr(v, "switch_role", None)
            if callable(lobby_fn) and callable(switch_fn) and lobby_fn(t):
                sw = switch_fn(role)
                role_state = {"role": role, "checked": True,
                              "switched": bool(sw.get("switched")),
                              "clicks": sw.get("clicks", 0),
                              "ok": bool(sw.get("ok"))}
                if not sw.get("ok"):
                    log(f"角色切换失败：{sw}")
                    return {"stop": "role_" + str(sw.get("reason") or "fail"),
                            "runs": results, "claimed": claimed, "role": role_state}
                if sw.get("switched"):
                    log(f"已切换角色 → {role}")
                t = v.L.text()
            # 结果页（可能是上一轮保留的）：直接进入结算
            is_result = is_result_page(t)
            if not is_result:
                # 关卡选择 / 主界面 / 继续进度
                if "开始竞秘" in t or "继续竞秘" in t or "继续游戏" in t:
                    v.start_game()
                    time.sleep(1.0)
                elif "挑战" in t and ("红蔷薇" in t or "已通关" in t
                                     or any(r in t for r in ROLE_ORDER)):
                    v.open_stage_select()
                    t = v.L.text()
                    if "开始竞秘" in t or "继续竞秘" in t or "继续游戏" in t:
                        v.start_game()
                        time.sleep(1.0)
                    else:
                        # 可能已经在关卡选择，按钮文本换行了
                        v.start_game()
                        time.sleep(0.8)
                log(f"第 {runs + 1} 局开始（已领奖 {claimed} 次，累计完成 {runs} 局，"
                    f"领奖预算余 {claims_left}）")
                res = v.play(max_steps=max_steps, time_limit=time_limit)
                results.append({"run": runs + 1, "play": res})
                detail = re.sub(r"\s+", " ", str(res.get("text") or ""))[:220]
                log(f"第 {runs + 1} 局结束：stop={res.get('stop')} | {detail}")
                if res.get("stop") != "result":
                    return {"stop": res.get("stop"), "runs": results, "claimed": claimed}
            runs += 1
            if not results or results[-1].get("run") != runs:
                results.append({"run": runs, "play": {"stop": "result_existing"}})
            # 结算领奖
            hard_stop = False
            if claims_left > 0:
                cr = v.claim_result(allowed=True)
                results[-1]["claim"] = cr
                if cr.get("claimed"):
                    claims_left -= 1
                    claimed += 1
                else:
                    log(f"第 {runs} 局未领奖：{cr.get('reason')} {cr}")
                    # 已经在结算页点过领奖但未能确认时绝不再点；普通模式沿用停手策略。
                    if cr.get("reason") == "unverified" or not keep_playing:
                        hard_stop = True
            if hard_stop:
                if keep_playing:
                    return {"stop": "claim_unverified", "runs": results, "claimed": claimed}
                break
            # 还要继续下一局：仅在还有领奖预算，或连续模式且未到局数上限时点「重新挑战」。
            if runs < max_runs and (claims_left > 0 or keep_playing):
                t = v.L.text()
                if "重新挑战" in t:
                    hits = [h for h in v.L.texts() if h[0].strip() == "重新挑战"]
                    if hits:
                        b = hits[0][-1]
                        v.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
                        log(f"重新挑战 → 第 {runs + 1} 局")
                        # 新一局游戏内升级/知情者清零，本地估值也回到基础值
                        v.reset_run()
                        time.sleep(1.6)
                        # 核对确实离开了结算页；若弹二次确认则确认，仍停结算页则停手留影。
                        new_round = False
                        for _ in range(10):
                            tt = v.L.text()
                            if (("确认" in tt or "确定" in tt)
                                    and ("是否" in tt or "取消" in tt or "放弃" in tt)):
                                w = v._click_exact(v.L.frame(), ("确认", "确定"))
                                log(f"重新挑战确认弹窗 → {w}")
                                time.sleep(1.2)
                                continue
                            if is_result_page(tt):
                                time.sleep(0.8)
                                continue
                            new_round = True
                            break
                        if not new_round:
                            log("重新挑战后仍停在结算页，停止")
                            v._shot(v.L.text(), "vine_rechallenge_stuck")
                            results[-1]["rechallenge"] = "stuck"
                            return {"stop": "rechallenge_stuck", "runs": results,
                                    "claimed": claimed}
                        started_run = True
                        continue
                    log("读到重新挑战但没找到点击坐标，结束")
                    break
                log("没有重新挑战按钮，结束")
                break
            break
        # 收尾：退出活动回世界
        if exit_world:
            t = v.L.text()
            if not v.is_world(t):
                v.exit_activity()
        out = {"stop": "done", "runs": results, "claimed": claimed,
               "world": v.is_world(v.L.text()), "role": role_state}
        log(f"红藤结束：角色 {role_state.get('role')}，完成 {len(results)} 局，"
            f"领奖 {claimed} 次，回世界={out['world']}")
        return out
    except _stop.StopRequested:
        log("收到停止请求")
        return {"stop": "stopped", "runs": results, "claimed": claimed}
    finally:
        pass
