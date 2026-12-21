"""红藤秘弈（红蔷薇）自动对局 —— 实验性。

实机 2026-12-18 13:17–13:21 走通：万能事务→红藤秘弈卡片→快速移动→牌桌 F→主界面→挑战→关卡选择→
开始竞秘→回合开始→牌桌。对局中的牌桌状态用 1538x870 基准帧：
  * 8 张手牌：底部白色卡片连通域（约 x=424 起，步进 88，宽 86 高 132，未选中 y≈651）
  * 点数：逐张裁左上角 ×3 OCR；花色：中心大图案按 R/G/B/Y 颜色投票（红玫瑰/绿/蓝/黄）
  * 选中：卡片整体上移 ~50px；抬起集合可直接从白卡顶部 y 判断，不需要 OCR
  * 按钮：弃牌(x≈555,y≈558) / 出牌(x≈983,y≈558)，剩余次数从 OCR 文本 弃牌(n)/出牌(n) 读
  * 牌型/估值：befores 参考规则（族中秘闻/四家族/三二互证/同族/连环/三方/双发/成对/散证）
只处理牌桌、回合继续、商店跳过（下一回合）、结算页；遇到未知画面会停下并留影，不盲点。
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
# 优先买我们最常用的牌型升级
SHOP_PRIORITY = ["同族", "族中秘闻", "四家族", "三二互证", "连环", "三方", "双发", "成对", "散证"]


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


def score5(cards, values=None):
    """5 张可见牌 → (牌型名, 估值, 参与计分的下标)。values=本局牌型估值（含商店升级）。"""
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
    base, mult = (values or VALUES)[kind]
    value = (base + sum(11 if ranks[i] == 14 else min(ranks[i], 10) for i in counted)) * mult
    return kind, value, counted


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


def choose_action(cards, discards, plays, needed=None, values=None):
    """返回 ('play'|'discard', 选中的可见牌下标 tuple, 说明)。values 可含本局商店升级。"""
    if len(cards) < 5:
        raise ValueError("可见手牌不足 5 张")
    best = None
    for ix in itertools.combinations(range(len(cards)), 5):
        kind, val, counted = score5([cards[i] for i in ix], values=values)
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
    if discards <= 0:
        return "play", tuple(full_ix), f"{kind} 估分{val} 无弃牌次数(配额{quota}，需{needed}/{plays}手)"
    ranks = [RANK_NUM[c[0]] for c in cards]
    keep = _discard_keep(cards, ranks, counted_pos)
    if not keep:
        keep = list(counted_pos)
    toss = sorted((i for i in range(len(cards)) if i not in keep), key=lambda i: ranks[i])[:5]
    if not toss:
        _, _, counted = score5([cards[i] for i in full_ix], values=values)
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


class VineAuto:
    def __init__(self, live, log=print):
        self.L = live
        self.g = live.g
        self.log = log
        self._ocr = None
        self.shot_i = 0
        # 本局牌型估值（含已购商店升级）；每次 --run 新开局重置为基础值
        self.values = dict(VALUES)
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
    def _slots(self, frame):
        """手牌槽位 [(x,y,w,h)]（按 x 排序，8 张）——固定槽位 + 每个槽位白色行首检测。

        实机卡片有时相邻贴在一起（连通域会并成一大块），所以不用连通域当主路径；
        固定槽位 x=CARD_XS，顶部 y 由白像素行检测（未选中 648~652，选中约上移 50）。
        不是手牌画面（8 个槽位都找不到白卡顶）返回 []。
        """
        try:
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            # 实机亮度会变：手牌白面 V≈150~245，低饱和；阈值 150/80 对旧、实机截图都稳定
            mask = (hsv[:, :, 2] > 150) & (hsv[:, :, 1] < 80)
            boxes = []
            for x0 in CARD_XS:
                # 不能让上方「出牌」按钮的亮面干扰（选牌后它变亮金色，y≈544~575），
                # 也不能让角色衣服的亮边干扰：要求连续 6 行都有 ≥60 个白像素才算卡片上沿。
                col = mask[585:800, x0 + 2:x0 + 84]
                rows = col.sum(axis=1)
                run = 0
                top = None
                for yi, v in enumerate(rows):
                    if v >= 60:
                        run += 1
                        if run >= 6:
                            top = 585 + yi - 5
                            break
                    else:
                        run = 0
                if top is None or top > 720:
                    return []
                boxes.append((x0, top, 86, CARD_H))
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
        """读手牌：返回 dict cards/raised/boxes；读不全返回 None。"""
        boxes = self._slots(frame)
        n = len(boxes)
        if n not in (8, 9):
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
            if len(boxes) not in (8, 9):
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
                if len(boxes) not in (8, 9):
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
            if (not self.is_world(t)) and ("红藤秘弈" in t or "红蔷薇" in t or "挑战" in t):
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
            if "挑战" in t or "红蔷薇" in t or "继续游戏" in t:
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

    # ----------------------------------------------------------- 对局
    # ----------------------------------------------------------- 商店（桌边服务）
    def _read_shop_clues(self, frame):
        """左上角秘密线索数（如 25）。读不到返回 None。"""
        for box, sc in (((230, 25, 340, 80), 2.5), ((210, 15, 420, 95), 2.0)):
            txt = self._crop_text(frame, *box, scale=sc).replace(" ", "")
            m = re.search(r"\d{1,3}", txt)
            if m:
                return int(m.group())
        return None

    def read_shop_offers(self, frame):
        """读商店：返回 (clues, offers)。每个 offer 含 slot/kind/dchips/dmult/price/point/label/btn。"""
        clues = self._read_shop_clues(frame)
        offers = []
        for slot, reg in SHOP_SLOTS.items():
            label = self._crop_text(frame, *reg["label"], scale=2.2).replace(" ", "")
            m = UPGRADE_RE.search(label)
            kind = m.group(1) if (m and m.group(1) in VALUES) else None
            dchips = int(m.group(2)) if m else 0
            dmult = int(m.group(3)) if m else 0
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
                # 数字 OCR 失败时的兜底：当前商店的牌型升级价格都是 3
                nums = [int(x) for x in re.findall(r"\d+", btn) if 1 <= int(x) <= 99]
                if nums:
                    price = min(nums)
                elif kind:
                    price = 3
            offers.append({"slot": slot, "kind": kind, "dchips": dchips, "dmult": dmult,
                           "price": price, "point": point, "label": label, "btn": btn})
        return clues, offers

    def do_shop(self, frame=None):
        """按牌型升级购买：只买画面明确写出的「提升XX等级，+N传闻+N可信度」；
        每次购买后核对秘密线索减少；未确认立即停手并留影，绝不重复点。"""
        frame = frame if frame is not None else self.L.frame()
        clues_before, offers = self.read_shop_offers(frame)
        if clues_before is None:
            self.log("商店：读不到秘密线索，跳过购买")
            return {"clues_before": None, "clues_after": None, "bought": []}
        summary = ", ".join(
            f"{o['slot']}:{o['kind'] or '非升级'} {o['price']}线索" for o in offers) or "无"
        self.log(f"商店：线索 {clues_before}；{summary}")
        bought = []
        clues = clues_before
        cands = [o for o in offers if o["kind"] and o["kind"] in VALUES and o["price"]]
        cands.sort(key=lambda o: SHOP_PRIORITY.index(o["kind"]) if o["kind"] in SHOP_PRIORITY else 99)
        for o in cands:
            f2 = self.L.frame()
            t2 = self.L.text(f2)
            c2 = self._read_shop_clues(f2)
            if c2 is None:
                c2 = clues
            price = int(o["price"] or 3)
            if c2 < price:
                self.log(f"商店：线索 {c2} < {price}，跳过 {o['kind']} 升级")
                continue
            if "购买" not in t2 and "桌边服务" not in t2:
                self.log("商店画面已变化，停止购买")
                break
            self.L.click(*o["point"])
            c3 = None
            t3 = ""
            dialog_handled = False
            # 升级动画/结算提示会短暂盖住商店（实测 >0.9s，按钮格短暂变“暂无道具”），
            # 不能只读一次；按钮只点一次，之后只读画面最多 ~3 秒确认线索扣减。
            for _ in range(6):
                time.sleep(0.65)
                f3 = self.L.frame()
                t3 = self.L.text(f3)
                if not dialog_handled and ("确认" in t3 or "确定" in t3) and ("取消" in t3 or "是否" in t3):
                    self._click_exact(f3, ("确认", "确定"))
                    dialog_handled = True
                    time.sleep(0.5)
                    continue
                c3 = self._read_shop_clues(f3)
                if c3 is not None and c3 <= c2 - price:
                    break
            if c3 is not None and c3 <= c2 - price:
                base, mult = self.values.get(o["kind"], VALUES[o["kind"]])
                self.values[o["kind"]] = (base + o["dchips"], mult + o["dmult"])
                bought.append({"slot": o["slot"], "kind": o["kind"], "dchips": o["dchips"],
                               "dmult": o["dmult"], "cost": c2 - c3,
                               "clues": [c2, c3], "value": self.values[o["kind"]]})
                self.shop_bought.append(bought[-1])
                clues = c3
                self.log(f"商店购买 {o['kind']} 升级 +{o['dchips']}传闻+{o['dmult']}可信度："
                         f"线索 {c2}→{c3}，估值→{self.values[o['kind']]}")
            else:
                if self._read_shop_clues(self.L.frame()) is None:
                    self._shot(t3, "vine_shop_unverified")
                self.log(f"商店购买未确认（{o['slot']} {o['kind']}，线索 {c2}→{c3}），停止购买")
                break
        return {"clues_before": clues_before, "clues_after": clues, "bought": bought}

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
            # 手牌画面：按钮文字「弃牌/出牌」在时才读手牌和次数；读手牌 8 张×OCR 很贵，
            # 不要在每个过渡帧都调用（否则一次发牌动画会卡很久）。
            hand = None
            counts = None
            # 注意：「剩余出牌次数」也含“出牌”两字（回合结算页），不能当手牌按钮
            btn_words = (("弃牌" in t or "出牌" in t)
                         and not any(k in t for k in ("竞秘成功", "竞秘失败", "竞秘胜利",
                                                       "剩余出牌次数", "领取奖励")))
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
                            hand["cards"], discards, plays, needed, values=self.values)
                        self.log(f"[{step}] 手牌={hand['cards']} 已选={hand['raised']} "
                                 f"出={plays} 弃={discards} 需={needed} → {action} {chosen} ({why})")
                        if not self._select(chosen):
                            self.log("选牌失败，重读")
                            unknown_hits += 1
                            if unknown_hits >= 4:
                                self._shot(t, "vine_select_fail")
                                return {"stop": "select_fail", "text": t[:160]}
                            continue
                        if not self._action_click(action):
                            return {"stop": "no_button", "text": t[:160]}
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
                    and "竞秘" not in t and "下一回合" not in t:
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
            if "回合开始" in t:
                self._blank()
                time.sleep(0.5)
                started = True
                continue
            # 红藤尽头（最后一回合结束后的结算选择）：选桌边左侧的「结算」
            if "红藤尽头" in t and "结算" in t:
                hits = [h for h in self.L.texts(frame)
                        if h[0].strip() == "结算" and h[1] > 650 and h[2] < 780]
                if hits:
                    b = hits[0][-1]
                    self.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
                    self.log("点「结算」")
                    time.sleep(1.2)
                    continue
            # 商店（秘密交易/桌边服务）：stop_at_shop 时截图返回供布局校准；否则跳过
            if "下一回合" in t:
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
                self.log("商店 → 下一回合（跳过购买）")
                time.sleep(1.4)
                continue
            # 教学页（标题 + 确定）
            if "红藤" in t and "确定" in t and ("教学" in t or "规则" in t or "玩法" in t):
                w = self._click_exact(frame, ("确定",))
                if w:
                    self.log("教学页 → 确定")
                    time.sleep(0.8)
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
            if any(k in t for k in ("竞秘失败", "竞秘成功", "竞秘胜利")) and "退出" in t:
                self._click_exact(frame, ("退出",))
                time.sleep(1.5)
                continue
            if ("是否" in t and ("退出" in t or "确认" in t)) and "取消" in t:
                self._click_exact(frame, ("退出", "确认"))
                time.sleep(1.8)
                continue
            if "红藤" in t and ("挑战" in t or "关卡选择" in t or "红蔷薇" in t or "开始竞秘" in t):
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
            if "红藤" in t and ("挑战" in t or "关卡选择" in t or "红蔷薇" in t):
                self.L.click(1470, 45)
                time.sleep(1.4)
                continue
            self.L.press("esc")
            time.sleep(1.2)
        return self.is_world(self.L.text())


def run_vine(live, log=print, max_steps=800, time_limit=1200, enter=True,
             claims=1, max_runs=None, exit_world=True):
    """完整流程：进入红藤 → 挑战/继续 → 自动对局（商店自动买牌型升级）→ 结算领奖（上限 claims 次）→ 退出回世界。

    claims=0 表示只玩不领；默认 1。领奖消耗 = 结算道具数 ×5 空闲行程（实测 2件=10、4件=20、5件=25）。
    一局约 10~15 分钟（动画已用点空白跳过；OCR 仍是主要耗时）。返回 dict。
    """
    v = VineAuto(live, log=log)
    claims_left = max(0, int(claims))
    if max_runs is None:
        max_runs = max(1, claims_left)
    results = []
    claimed = 0
    runs = 0
    try:
        while runs < max_runs:
            t = v.L.text()
            # 大世界 HUD 里也可能带着“红藤秘弈”目标/交互提示，不能算已在活动界面
            in_activity = (not v.is_world(t)) and any(
                k in t for k in ("红藤秘弈", "红蔷薇", "竞秘", "关卡选择", "回合"))
            if enter and not in_activity:
                if not v.is_world(t) and "红藤" not in t:
                    v.ensure_world()
                if not v.goto_lobby():
                    return {"stop": "no_lobby", "runs": results, "claimed": claimed}
                t = v.L.text()
            # 结果页（可能是上一轮保留的）：直接进入结算
            is_result = any(k in t for k in ("竞秘失败", "竞秘成功", "竞秘胜利")) and (
                "领取奖励" in t or "重新挑战" in t)
            if not is_result:
                # 关卡选择 / 主界面 / 继续进度
                if "开始竞秘" in t or "继续竞秘" in t or "继续游戏" in t:
                    v.start_game()
                    time.sleep(1.0)
                elif "挑战" in t and ("红蔷薇" in t or "已通关" in t):
                    v.open_stage_select()
                    t = v.L.text()
                    if "开始竞秘" in t or "继续竞秘" in t or "继续游戏" in t:
                        v.start_game()
                        time.sleep(1.0)
                    else:
                        # 可能已经在关卡选择，按钮文本换行了
                        v.start_game()
                        time.sleep(0.8)
                res = v.play(max_steps=max_steps, time_limit=time_limit)
                results.append({"run": runs + 1, "play": res})
                if res.get("stop") != "result":
                    return {"stop": res.get("stop"), "runs": results, "claimed": claimed}
            runs += 1
            if not results:
                results.append({"run": runs, "play": {"stop": "result_existing"}})
            # 结算领奖
            t = v.L.text()
            if claims_left > 0:
                cr = v.claim_result(allowed=True)
                results[-1]["claim"] = cr
                if cr.get("claimed"):
                    claims_left -= 1
                    claimed += 1
                else:
                    log(f"领奖未完成：{cr}")
                    # 不在未确认时重复点击/重试
                    if claims_left > 0:
                        break
            # 还要继续下一局：点「重新挑战」直接再开（已验证有该按钮时）
            if claims_left > 0 and runs < max_runs:
                t = v.L.text()
                if "重新挑战" in t:
                    hits = [h for h in v.L.texts() if h[0].strip() == "重新挑战"]
                    if hits:
                        b = hits[0][-1]
                        v.L.click(int(b[0] + b[2] // 2), int(b[1] + b[3] // 2))
                        log("重新挑战 → 下一局")
                        # 新一局游戏内升级清零，本地估值也回到基础值
                        v.values = dict(VALUES)
                        v.shop_bought = []
                        time.sleep(1.6)
                        continue
                log("没有重新挑战按钮，结束")
                break
            break
        # 收尾：退出活动回世界
        if exit_world:
            t = v.L.text()
            if not v.is_world(t):
                v.exit_activity()
        return {"stop": "done", "runs": results, "claimed": claimed,
                "world": v.is_world(v.L.text())}
    except _stop.StopRequested:
        log("收到停止请求")
        return {"stop": "stopped", "runs": results, "claimed": claimed}
    finally:
        pass
