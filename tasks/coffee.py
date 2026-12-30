"""咖啡工坊（日常营业 · 奶与咖的交织）自动化。

实测流程（2026-12-19，v1.0.1.13，1538x870 基准）：
  - Step1 咖啡豆&杯型：按当前订单选咖啡豆 + 杯型（本实现固定大杯，营收更高），下一步；
  - Step2 基础配料：按订单勾选配料（牛奶/冰块/热水；无配料直接下一步），下一步；
  - 没有布粉/火候/奶泡页（本关最简单档；后续“理论与实践”等关卡才可能需要）；
  - 重复接单直到 2:40 倒计时结束；结算「营业完成」后可按预算“领取奖励”
    （本关实测消耗 6 空闲行程，奖励 6000 + 首通道具；跳过后退出回大厅）。
安全策略：
  - 点任何东西之前确认游戏在前台；未知页面/未知配料立即停止并截图，不乱点；
  - 领奖只点一次，并核对扣减；无法核对时不重复提交。
"""
from __future__ import annotations

import os
import re
import time
import traceback

import cv2
import numpy as np

from sc import stop as _stop
from sc.vision import TemplateBank

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT_DIR = os.path.join(ROOT, "shots")

# 1538x870 基准坐标（实测）
BEAN_CLICK = {"fruit": (1208, 210), "wine": (1324, 210), "wood": (1440, 210)}
CUP_CLICK = {"small": (1209, 392), "medium": (1325, 392), "large": (1440, 392)}
CUP_LARGE = CUP_CLICK["large"]
NEXT_BTN = (1326, 796)
EXTRA_CLICK = {
    "milk": (1209, 230),
    "ice": (1325, 230),
    "water": (1441, 230),
    "vanilla": (1209, 405),
    "hazelnut": (1324, 405),
    "caramel": (1440, 405),
    "cream": (1209, 580),
}
START_BTN_REGION = (1100, 700, 420, 150)
LOBBY_CLOSE = (1498, 46)
# 日常营业 7 关在左侧列表的固定行（1538x870 基准）；stage=None 保持当前选中关。
STAGE_ROW_X = 160
STAGE_ROW_Y = {1: 185, 2: 272, 3: 358, 4: 444, 5: 531, 6: 617, 7: 703}
STAGE_NAMES = {
    1: "入门指南", 2: "小杯、中杯、大杯？", 3: "奶与咖的交织", 4: "苦中亦有甜",
    5: "大胆的新尝试", 6: "一点小小的挑战", 7: "理论与实践",
}

# 模板：任务自己的实机截图裁的订单图标（templates/coffee_*.png）
BEAN_TPL = {
    "fruit": "coffee_fruit_bean",
    "wine": "coffee_wine_bean",
    "wood": "coffee_wood_bean",
}
BEAN_THRESHOLD = {"fruit": 0.84, "wine": 0.72, "wood": 0.84}
EXTRA_TPL = {"milk": "coffee_milk", "ice": "coffee_ice", "water": "coffee_water",
             "vanilla": "coffee_vanilla", "hazelnut": "coffee_hazelnut",
             "caramel": "coffee_caramel", "cream": "coffee_cream"}
EXTRA_THRESHOLD = {"milk": 0.80, "ice": 0.80, "water": 0.68,
                   "vanilla": 0.82, "hazelnut": 0.82, "caramel": 0.66,
                   "cream": 0.78}
# 暖色糖浆槽的色相判别（OpenCV HSV H=0..179，仅统计 S>55,V>75 的亮色像素）。
# 真实截图实测（中位数）：左侧榛果槽 18（IQR 15..21，亮部均值 RGB≈224,178,68，
# 饱和金黄）；右侧黄色榛果图 18；焦糖模板/右侧红色焦糖图 10（均值 RGB≈220,133,84，
# 红橙）；左侧红色中杯 5；奶油模板 11；蓝色香草 104。TM_CCOEFF_NORMED 是形状/
# 亮度相关分，红色 caramel 模板在真实黄色榛果槽上也能达到 0.796~0.812 且通过其
# 0.66 低阈值，因此单凭“分数最高的模板名字”会在临界帧把金黄目标判成红色焦糖。
# 对这类有颜色语义的暖色槽，用实测色相做颜色一致性兜底，而不是放宽/收紧单个阈值。
HAZELNUT_HUE_MIN = 16.0          # OpenCV H；低于它的是红橙（焦糖/中杯/奶油）
HAZELNUT_HUE_MAX = 30.0          # 上限排除蓝色香草(104)、冰；榛果 IQR 15..21
HAZELNUT_HUE_MIN_PIXELS = 80     # 足够的有色像素才作数，避免暗空槽误彩色
HAZELNUT_COLOR_SCORE_MIN = 0.66  # 色彩已确认是黄色时，榛果形状分的最低接受线
# 右侧呈红/粉/红橙的候选（焦糖、奶油、热水、中杯）。它们不应吞掉左侧金黄榛果。
# 真实红色像素色相中位数低于阈值，仍保持原判；详见 resolve_warm_extra。
RED_WARM_CANDIDATES = {("extra", "caramel"), ("extra", "cream"),
                       ("extra", "water"), ("cup", "medium")}
# 订单里可能出现的杯型图标（第三步新回目：豆 + 杯 / 豆 + 配料 / 豆 + 杯 + 配料）
ORDER_CUP_TPL = {"small": "coffee_cup_small", "medium": "coffee_cup_medium",
                 "large": "coffee_cup_large"}
CUP_THRESHOLD = {"small": 0.78, "medium": 0.78, "large": 0.78}
SCALES = (0.66, 0.72, 0.78, 0.84, 0.86, 0.92, 0.98, 1.04, 1.10, 1.16, 1.22)
# 快速页面锚点：模板名、在 1538x870 帧中的基准位置、阈值、±搜索边距
PAGE_ANCHORS = {
    "step1": ("coffee_page_step1", (1138, 110), 0.85, 8),
    "step2": ("coffee_page_step2", (1138, 108), 0.85, 8),
    "step3": ("coffee_page_step3", (1322, 790), 0.85, 8),
    # 用右下角大奶泡按钮做锚点：按下空格后左下 Step4 标签会变暗（0.81），按钮仍 0.94+
    "step4": ("coffee_page_step4_button", (1325, 700), 0.88, 10),
    # Step4 连按后/过场时按钮变暗：旧锚点掉到 .84，用变暗态模板兜底（Step3 仅 .59）
    "step4b": ("coffee_page_step4_dim", (1325, 700), 0.82, 10),
    "result": ("coffee_result_ok", (670, 128), 0.80, 10),
}
# 第三步 火候控制（垂直火候条）基准坐标（1538x870）
HEAT_X = (1012, 1038)
HEAT_Y = (260, 640)
HEAT_TARGET_RANGE = (280, 500)
HEAT_FALLBACK_TARGET = 362

RESULT_WORDS = ("营业完成", "营业失败", "经营评分")
LOBBY_WORDS = ("开始制作", "日常营业")
WORLD_WORDS = ("功能轮盘", "召唤马匹")


# ------------------------------------------------------------------ OCR 文本判定
def page_of(t: str) -> str:
    if "是否退出咖啡工坊" in t:
        return "exit_confirm"
    if "是否结束当前的日常营业关卡" in t:
        return "abort_confirm"
    if "结束经营" in t and "是否" in t:
        return "exit_confirm"
    if any(w in t for w in RESULT_WORDS) or ("获得道具" in t and
                                              any(w in t for w in ("领取奖励", "跳过", "退出", "重新挑战"))):
        return "result"
    if "继续制作" in t or "暂停中" in t or ("暂停" in t and "退出经营" in t):
        return "pause"
    if ("基础配料" in t or ("牛奶" in t and "糖浆" in t)) and "下一步" in t:
        return "step2"
    if "火候控制" in t or "精确火候" in t:
        return "step3"
    if "牛奶打发" in t or "奶泡" in t:
        return "step4"
    if "下一步" in t and ("咖啡豆" in t or "果香" in t or "酒香" in t or "木香" in t):
        return "step1"
    if "开始制作" in t or ("日常营业" in t and "峰值营业" in t):
        return "lobby"
    if ("功能轮盘" in t or "召唤马匹" in t or "脱轨" in t) and "咖啡豆" not in t:
        return "world"
    return "unknown"


def parse_energy(t: str) -> int | None:
    m = re.search(r"(\d{1,3})\s*/\s*300", t)
    return int(m.group(1)) if m else None


def parse_cost(t: str) -> int | None:
    m = re.search(r"消耗\s*[：:]\s*(\d{1,3})", t)
    return int(m.group(1)) if m else None


def parse_preview(t: str) -> int | None:
    # 结算页“可能获得”后的 4~6 位数（本关 6000）
    m = re.search(r"\b([1-9]\d{3,6})\b", t.replace(" ", ""))
    return int(m.group(1)) if m else None


# ------------------------------------------------------------------ 订单识别
def warm_hue_median(patch) -> float | None:
    """暖色配料槽的亮色色相中位数（OpenCV H），样本不足返回 None。"""
    if patch is None or not getattr(patch, "size", 0):
        return None
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = (s > 55) & (v > 75)
    if int(mask.sum()) < HAZELNUT_HUE_MIN_PIXELS:
        return None
    return float(np.median(h[mask]))


def resolve_warm_extra(score, kind, name, patch, hazelnut_score):
    """防止把饱和金黄的榛果槽判成红色焦糖。

    只有同时满足以下条件才把红色类候选改判为黄色榛果：
      * 当前最佳是易混淆的红色暖色候选（RED_WARM_CANDIDATES）；这里只改
        名称明确属于暖色类别、且颜色完全冲突的候选，不按“取最高分”重新洗牌；
      * 槽内真实像素的色相中位数达到 HAZELNUT_HUE_MIN；
      * 榛果模板在该槽也有形状响应（>= HAZELNUT_COLOR_SCORE_MIN）。
    真实红色焦糖/中杯/奶油像素色相低于阈值，原判保持不变。
    """
    if ((kind, name) in RED_WARM_CANDIDATES
            and hazelnut_score is not None
            and hazelnut_score >= HAZELNUT_COLOR_SCORE_MIN):
        hue = warm_hue_median(patch)
        if hue is not None and HAZELNUT_HUE_MIN <= hue <= HAZELNUT_HUE_MAX:
            return hazelnut_score, "extra", "hazelnut"
    return score, kind, name


def accept_threshold(kind, name, raw_kind, raw_name):
    """最终验收阈值：暖色守卫依据真实像素改判的榛果不再被形状阈值二次拒绝。

    普通候选仍用 EXTRA_THRESHOLD。只有原始最佳是 RED_WARM_CANDIDATES 里的
    红色暖色候选、resolve_warm_extra 已凭真实金黄色像素改判为榛果时才适用
    HAZELNUT_COLOR_SCORE_MIN（resolve_warm_extra 已要求形状分 >= 该值、色相在
    榛果区间内）。真实红色像素不会进入这个分支，仍按各自阈值判为红/焦糖。
    """
    if kind != "extra":
        return 0.0
    threshold = EXTRA_THRESHOLD[name]
    if (name == "hazelnut"
            and (raw_kind, raw_name) in RED_WARM_CANDIDATES):
        return min(threshold, HAZELNUT_COLOR_SCORE_MIN)
    return threshold


class CoffeeVision:
    def __init__(self, bank: TemplateBank | None = None):
        self.bank = bank or TemplateBank()
        self.tpls = {}
        for name in (list(BEAN_TPL.values()) + list(EXTRA_TPL.values())
                     + list(ORDER_CUP_TPL.values())):
            self.tpls[name] = self.bank.get(name)
        self._page = {}
        for pg, (name, (ax, ay), thr, pad) in PAGE_ANCHORS.items():
            tpl = self.bank.get(name)
            self._page[pg] = (tpl, ax, ay, thr, pad)
        self._scaled = {}
        for name, tpl in self.tpls.items():
            for s in SCALES:
                self._scaled[(name, s)] = cv2.resize(
                    tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)

    def page_fast(self, frame):
        """毫秒级锚点判页：step1 / step2 / result / None（不跑 OCR，用于营业主循环）。"""
        best = (0.0, None)
        for pg, (tpl, ax, ay, thr, pad) in self._page.items():
            th, tw = tpl.shape[:2]
            h, w = frame.shape[:2]
            x0, y0 = max(0, ax - pad), max(0, ay - pad)
            x1, y1 = min(w, ax + tw + pad), min(h, ay + th + pad)
            if x1 - x0 < tw or y1 - y0 < th:
                continue
            r = cv2.matchTemplate(frame[y0:y1, x0:x1], tpl, cv2.TM_CCOEFF_NORMED)
            s = float(r.max())
            if s >= thr and s > best[0]:
                best = (s, "step4" if pg.startswith("step4") else pg)
        return best[1]

    def _scan(self, frame, name, box):
        """在 box=(x0,y0,x1,y1) 内多尺度匹配，返回 (score,cx,cy,scale) 或 None。"""
        h, w = frame.shape[:2]
        x0, y0, x1, y1 = box
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(w, int(x1)), min(h, int(y1))
        if x1 - x0 < 12 or y1 - y0 < 12:
            return None
        roi = frame[y0:y1, x0:x1]
        best = (0.0, 0, 0, 0.0)
        for s in SCALES:
            q = self._scaled[(name, s)]
            qh, qw = q.shape[:2]
            if qh > roi.shape[0] or qw > roi.shape[1]:
                continue
            r = cv2.matchTemplate(roi, q, cv2.TM_CCOEFF_NORMED)
            _, mx, _, ml = cv2.minMaxLoc(r)
            if mx > best[0]:
                best = (float(mx), x0 + ml[0] + qw // 2, y0 + ml[1] + qh // 2, s)
        return best if best[0] > 0 else None

    def _row_candidates(self, frame):
        """扫描左栏咖啡豆槽（x 115..220, y 150..430），返回按 y 排序的活跃订单行。"""
        x0, y0, x1, y1 = 115, 150, 220, 430
        peaks = []
        for cls, name in BEAN_TPL.items():
            roi = frame[y0:y1, x0:x1]
            for s in SCALES:
                q = self._scaled[(name, s)]
                qh, qw = q.shape[:2]
                if qh > roi.shape[0] or qw > roi.shape[1]:
                    continue
                r = cv2.matchTemplate(roi, q, cv2.TM_CCOEFF_NORMED)
                for _ in range(6):
                    _, mx, _, ml = cv2.minMaxLoc(r)
                    if mx < 0.66:
                        break
                    cx, cy = x0 + ml[0] + qw // 2, y0 + ml[1] + qh // 2
                    peaks.append((float(mx), cx, cy, cls, s))
                    ya, yb = max(0, ml[1] - 24), min(r.shape[0], ml[1] + 25)
                    xa, xb = max(0, ml[0] - 24), min(r.shape[1], ml[0] + 25)
                    r[ya:yb, xa:xb] = -1
        peaks.sort(key=lambda p: -p[0])
        rows = []
        for p in peaks:
            for row in rows:
                if abs(row["y"] - p[2]) < 28 and abs(row["x"] - p[1]) < 26:
                    break
            else:
                rows.append({"x": p[1], "y": p[2], "score": p[0], "bean": p[3], "scale": p[4]})
        rows.sort(key=lambda r: r["y"])
        return rows

    def active_rows(self, frame):
        rows = self._row_candidates(frame)
        return [r for r in rows if r["score"] >= BEAN_THRESHOLD.get(r["bean"], 0.84)]

    def read_active_order(self, frame):
        """读取最上面一张活跃订单（咖啡豆 + 配料列表）。无订单返回 None。

        返回 dict: bean, extras(list), x, y, score；若某槽有图标但模板不认识，
        extras 里会出现 'unknown:<bright>'，调用方必须停止。
        """
        rows = self.active_rows(frame)
        if not rows:
            return None
        row = rows[0]
        bean, rx, ry = row["bean"], row["x"], row["y"]
        extras = []
        cup = None
        for i in range(3):
            ex = 163 + 82 * (i + 1)   # 245, 327, 409
            box = (ex - 45, ry - 42, ex + 45, ry + 42)
            best = (0.0, None, None)   # score, kind, name
            hazelnut_score = 0.0
            for en, tname in EXTRA_TPL.items():
                b = self._scan(frame, tname, box)
                if en == "hazelnut" and b:
                    hazelnut_score = b[0]
                if b and b[0] > best[0]:
                    best = (b[0], "extra", en)
            for cn, tname in ORDER_CUP_TPL.items():
                b = self._scan(frame, tname, box)
                if b and b[0] > best[0]:
                    best = (b[0], "cup", cn)
            # 有图标的槽一定有白色圆环（低饱和亮像素），空槽为 0；
            # 深色糖浆瓶的亮像素可能只有 ~112，所以必须用“圆环亮像素”判定未知配料。
            patch = frame[max(0, ry - 40):ry + 40, max(0, ex - 35):ex + 35]
            if patch.size:
                ring = int(((patch.min(axis=2) > 150) &
                            ((patch.max(axis=2) - patch.min(axis=2)) < 55)).sum())
            else:
                ring = 0
            raw_kind, raw_name = best[1], best[2]
            score, kind, name = resolve_warm_extra(*best, patch, hazelnut_score)
            threshold = accept_threshold(kind, name, raw_kind, raw_name)
            if kind == "extra" and score >= threshold:
                extras.append(name)
            elif kind == "cup" and score >= CUP_THRESHOLD[name]:
                if cup is None:
                    cup = name
                else:
                    extras.append(f"unknown:{ring}")
            elif ring >= 100:
                extras.append(f"unknown:{ring}")
        return {"bean": bean, "cup": cup, "extras": extras,
                "x": rx, "y": ry, "score": row["score"]}


# ------------------------------------------------------------------ 火候控制（Step3）
def heat_target_y(frame):
    """火候条上的“精确火候”目标线 y（1538 基准）。空条时读白色横线，读不到用实测 362。"""
    y0, y1 = HEAT_TARGET_RANGE
    x0, x1 = HEAT_X
    strip = frame[y0:y1, x0 + 4:x1 - 4].astype(np.float32)
    means = strip.mean(axis=(1, 2))
    rows = np.flatnonzero(means > 80)
    if len(rows):
        return int(y0 + int(rows[0]))
    return HEAT_FALLBACK_TARGET


def heat_fill_top(frame):
    """从底部向上连续金色填充的顶边 y；未开始/读不到返回 None。"""
    x0, x1 = HEAT_X
    y0, y1 = HEAT_Y
    strip = frame[y0:y1, x0 + 4:x1 - 4].astype(np.int32)
    b, g, r = strip[..., 0], strip[..., 1], strip[..., 2]
    # 与 ok-sp 的火候条填充色判据同量级（R 高、G 高、B>60）
    rowfill = ((r > 150) & (g > 115) & (b > 55)).mean(axis=1)
    filled = rowfill > 0.45
    n = len(filled)
    end = None
    for j in range(n - 1, max(n - 14, 0) - 1, -1):
        if filled[j]:
            end = j
            break
    if end is None:
        return None
    i = end
    while i >= 0 and filled[i]:
        i -= 1
    top = i + 1
    if end - top < 3:
        return None
    return y0 + top


# ------------------------------------------------------------------ 牛奶打发（Step4）
FOAM_RAIL_X = (1015, 1033)
FOAM_RAIL_Y = (225, 645)
FOAM_ARROW_X = (975, 1003)
FOAM_ARROW_Y = (217, 645)


def foam_band_center(frame):
    """Step4 奶泡目标带中心 y（暖金色带 60~120px）；读不到返回 None。"""
    x0, x1 = FOAM_RAIL_X
    y0, y1 = FOAM_RAIL_Y
    strip = frame[y0:y1, x0:x1].astype(np.float32)
    m = strip.mean(axis=1)  # BGR
    band = (m[:, 2] > 115) & (m[:, 1] > 90) & (m[:, 0] > 45)
    idx = np.flatnonzero(band)
    if len(idx) < 20:
        return None
    runs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
    runs = [r for r in runs if 55 <= len(r) <= 125]
    if not runs:
        return None
    r = max(runs, key=len)
    return int((y0 + r[0] + y0 + r[-1]) // 2)


def foam_pointer_y(frame):
    """Step4 白色箭头指针的 y（只利用亮黄/白箭头；无把握返回 None）。"""
    x0, x1 = FOAM_ARROW_X
    y0, y1 = FOAM_ARROW_Y
    strip = frame[y0:y1, x0:x1]
    m = cv2.inRange(strip, (129, 216, 241), (226, 255, 255))
    width = (m > 0).sum(axis=1).astype(np.float32)
    if len(width) < 32 or width.max() < 9:
        return None
    scores = width[15:-15] - 0.5 * (width[:-30] + width[30:])
    mx = float(scores.max())
    if mx < 9:
        return None
    return int(scores.argmax() + y0 + 15)


# ------------------------------------------------------------------ 主逻辑
MAX_COFFEE_RUNS = 10


class CoffeeRunner:
    def __init__(self, L, claims: int = 1, log=print, enter: bool = True,
                 exit_world: bool = False, vision: CoffeeVision | None = None,
                 stage: int | None = None, runs: int = 1):
        self.L = L
        self.g = L.g
        self.log = log
        self.claims_budget = max(0, min(10, int(claims)))
        self.enter = enter
        self.exit_world = exit_world
        self.vision = vision or CoffeeVision()
        self.stage = int(stage) if stage else None
        # One run = one complete daily-business session (many orders/cups).
        # Explicit runs share claims_budget across sessions; 0 is a no-op.
        self.requested_runs = max(0, min(MAX_COFFEE_RUNS, int(runs)))
        self.served = 0
        self.claimed = 0
        self.won = False
        self.stop_reason = "done"
        self.world_after = None
        self.shots = []
        self.cost = None
        self.preview = None
        self.rounds: list[dict] = []

    # ---- 基础
    def _shot(self, name, frame=None):
        try:
            p = self.L.save(name, frame)
            self.shots.append(p)
            return p
        except Exception:
            return ""

    def _guard_focus(self):
        if not self.g.is_foreground():
            self.g.focus()
            time.sleep(0.12)
        if not self.g.is_foreground():
            raise RuntimeError("游戏不在前台，咖啡工坊暂停操作")

    def _wait(self, pred, timeout=8.0, interval=0.25):
        end = time.time() + timeout
        last = ""
        while time.time() < end:
            _stop.check()
            last = self.L.text()
            if pred(last):
                return last
            time.sleep(interval)
        return last

    def _click_item(self, word, exact=False, region=None):
        for t, _s, box in self.L.texts():
            tt = t.strip()
            if (tt == word) if exact else (word in tt):
                cx, cy = box[0] + box[2] // 2, box[1] + box[3] // 2
                if region and not (region[0] <= cx <= region[0] + region[2]
                                   and region[1] <= cy <= region[1] + region[3]):
                    continue
                self._guard_focus()
                self.g.click(cx, cy)
                self.log(f"[咖啡] 点击「{tt}」@({cx},{cy})")
                return True
        return False

    def _click_skip_exit(self):
        """Click the settlement's explicit discard/skip-exit label.

        Live 2026-12-31 settlement showed one combined button
        ``跳过并退出``; older frames/tests use ``跳过``.  Exact matching keeps
        this conservative: explanatory text or the adjacent claim/replay
        buttons can never match.
        """
        for label in ("跳过并退出", "跳过"):
            if self._click_item(label, exact=True):
                return label
        return ""

    # ---- 进入/退出场所
    def _ensure_world_ui(self):
        """从任意菜单尽量 ESC 回世界（世界判定：右下角有功能轮盘/召唤马匹）。"""
        for _ in range(8):
            t = self.L.text()
            if page_of(t) == "world":
                return True
            if page_of(t) == "exit_confirm":
                self._click_item("返回", exact=True)
            elif page_of(t) == "lobby":
                self._exit_lobby_to_world()
                return page_of(self.L.text()) == "world"
            else:
                self._guard_focus()
                self.L.press("esc")
            time.sleep(0.9)
        return page_of(self.L.text()) == "world"

    def enter_shop(self):
        """世界 → 城中动向 → 万能事务 → 咖啡工坊 → 快速移动 → 靠近按 F。"""
        if not self._ensure_world_ui():
            raise RuntimeError("咖啡工坊：无法回到世界")
        self._guard_focus()
        self.L.press("esc")
        t = ""
        for _ in range(10):
            time.sleep(0.7)
            t = self.L.text()
            if "城中动向" in t:
                break
        if "城中动向" not in t:
            raise RuntimeError("咖啡工坊：菜单没找到 城中动向")
        self._click_item("城中动向")
        t = ""
        for _ in range(10):
            time.sleep(0.6)
            t = self.L.text()
            if "万能事务" in t:
                break
        if "万能事务" not in t:
            raise RuntimeError("咖啡工坊：城中动向页没找到 万能事务")
        self._click_item("万能事务")
        t = ""
        for _ in range(10):
            time.sleep(0.6)
            t = self.L.text()
            if "咖啡工坊" in t:
                break
        if "咖啡工坊" not in t:
            raise RuntimeError("咖啡工坊：万能事务页没找到 咖啡工坊")
        self._click_item("咖啡工坊")
        t = ""
        for _ in range(12):
            time.sleep(0.7)
            t = self.L.text()
            if "快速移动" in t:
                break
        if "快速移动" not in t:
            raise RuntimeError("咖啡工坊：详情页没有 快速移动")
        # 快速移动（地图页右下）
        self._guard_focus()
        for tt, _s, box in self.L.texts():
            if "快速移动" in tt:
                cx, cy = box[0] + box[2] // 2, box[1] + box[3] // 2
                if 1000 <= cx <= 1520 and 700 <= cy <= 870:
                    self.g.click(cx, cy)
                    break
        else:
            self.g.click(1296, 797)
        t = ""
        for _ in range(25):
            time.sleep(0.8)
            t = self.L.text()
            if "是否快速移动" in t:
                self._click_item("确认", exact=False) or self._click_item("确定", exact=False)
            if page_of(t) == "world":
                break
        if page_of(t) != "world":
            raise RuntimeError("咖啡工坊：快速移动后没有落地")
        # 落地走到店门口：实测 W→D→W 后 F
        self._guard_focus()
        for key, sec in (("w", 0.24), ("d", 0.24), ("w", 0.24)):
            self.g.key_down(key)
            time.sleep(sec)
            self.g.key_up(key)
            time.sleep(0.25)
        self._guard_focus()
        self.g.press("f", 0.14)
        t = self._wait(lambda s: page_of(s) == "lobby", timeout=5.0)
        if page_of(t) != "lobby":
            # 再补一小步 W + F
            self._guard_focus()
            self.g.key_down("w"); time.sleep(0.18); self.g.key_up("w"); time.sleep(0.25)
            self.g.press("f", 0.14)
            t = self._wait(lambda s: page_of(s) == "lobby", timeout=5.0)
        if page_of(t) != "lobby":
            raise RuntimeError("咖啡工坊：按 F 后没有进入大厅")

    def _exit_lobby_to_world(self):
        """大厅右上 X → 确认「退出」→ 世界。等世界 HUD 真正出现再返回。"""
        end = time.time() + 22.0
        last = ""
        while time.time() < end:
            _stop.check()
            t = self.L.text()
            last = t
            pg = page_of(t)
            if pg == "world":
                self.world_after = True
                return True
            if pg == "exit_confirm":
                self._click_item("退出", exact=True)
                time.sleep(0.8)
            elif pg == "lobby":
                self._guard_focus()
                self.g.click(*LOBBY_CLOSE)
                time.sleep(0.8)
            else:
                # 加载/转场
                time.sleep(0.5)
        self.world_after = page_of(last) == "world"
        return self.world_after

    def _recover_to_lobby(self):
        """把正在营业/暂停/结算/退出确认等状态拉回大厅或世界。"""
        for _ in range(10):
            t = self.L.text()
            pg = page_of(t)
            if pg in ("lobby", "world"):
                return pg
            if pg == "exit_confirm":
                self._click_item("返回", exact=True)
            elif pg == "abort_confirm":
                # 暂停里点“退出经营”后的确认框：确认结束当前营业关卡
                self._click_item("确认", exact=True)
            elif pg == "pause":
                self._click_item("退出经营")
            elif pg == "result":
                if not self._click_skip_exit() and not self._click_item("退出", exact=True):
                    self._guard_focus(); self.L.press("esc")
            elif pg in ("step1", "step2"):
                self._guard_focus()
                self.L.press("esc")
            else:
                self._guard_focus()
                self.L.press("esc")
            time.sleep(0.9)
        return page_of(self.L.text())

    def ensure_ready(self):
        """返回 'lobby'（已在大厅）或 'world'（尚未进入大厅）。需要时进场。"""
        t = self.L.text()
        pg = page_of(t)
        if pg == "exit_confirm":
            # 大厅退出确认弹窗：点“返回”取消，留在大厅
            self._click_item("返回", exact=True)
            time.sleep(0.7)
            pg = page_of(self.L.text())
        if pg == "lobby":
            return "lobby"
        if pg in ("result", "pause", "step1", "step2", "unknown", "abort_confirm"):
            pg = self._recover_to_lobby()
            if pg == "lobby":
                return "lobby"
            if pg != "world":
                raise RuntimeError(f"咖啡工坊：当前界面无法识别（{self.L.text()[:120]}）")
        if pg == "world":
            if not self.enter:
                raise RuntimeError("咖啡工坊：需要 enter=True 才能从世界进入")
            self.enter_shop()
            return "lobby"
        raise RuntimeError(f"咖啡工坊：未知起始界面（{self.L.text()[:120]}）")

    # ---- 一局营业
    def select_stage(self, stage: int) -> bool:
        """Select a daily-business stage from the lobby list (1..7).

        Live 2026-12-25: the currently selected stage was 理论与实践 (stage 7) even
        though it showed 「需要通关前置关卡」; clicking 开始制作 still ran it.
        Clicking a left card switches the right-hand details. Verify the header
        so an OCR/layout change cannot silently run the wrong stage/cost.
        """
        name = STAGE_NAMES.get(stage)
        y = STAGE_ROW_Y.get(stage)
        if not name or not y:
            raise RuntimeError(f"咖啡工坊：未知关卡编号 {stage}")
        for attempt in range(2):
            self._guard_focus()
            self.g.click(STAGE_ROW_X, y)
            time.sleep(1.2)
            try:
                hits = self.L.texts()
            except Exception:  # noqa: BLE001
                hits = []
            for tt, _s, b in hits:
                cx, cy = b[0] + b[2] // 2, b[1] + b[3] // 2
                if name.replace(" ", "") in tt.replace(" ", "") and cx > 430 and 140 <= cy <= 290:
                    self.log(f"[咖啡] 已选关卡 {stage}「{name}」")
                    return True
            time.sleep(0.5)
        raise RuntimeError(f"咖啡工坊：未能确认选中关卡 {stage}「{name}」")

    def start_run(self):
        t = self.L.text()
        if page_of(t) != "lobby":
            raise RuntimeError("咖啡工坊：不在大厅，不能开始制作")
        if self.stage:
            self.select_stage(self.stage)
        hit = self._click_item("开始制作", region=START_BTN_REGION)
        if not hit:
            self._guard_focus()
            self.g.click(1336, 750)
        # 主循环用锚点判页（不再每步整屏 OCR）：加载/转场时轮流看锚点
        end = time.time() + 22.0
        last = None
        while time.time() < end:
            _stop.check()
            last = self.g.frame(focus=False)
            if self.vision.page_fast(last) == "step1":
                self.log("[咖啡] 进入营业 Step1")
                return last
            time.sleep(0.12)
        t = self.L.text()
        if page_of(t) != "step1":
            raise RuntimeError(f"咖啡工坊：开始制作后没进入 Step1（{t[:100]}）")
        self.log("[咖啡] 进入营业 Step1")

    def _wait_fast(self, allowed, timeout):
        """纯视觉轮询：捕获帧并检查锚点，返回 (最后一帧, 命中的页或 None)。"""
        end = time.time() + timeout
        frame, pg = None, None
        while time.time() < end:
            _stop.check()
            frame = self.g.frame(focus=False)
            pg = self.vision.page_fast(frame)
            if pg in allowed:
                return frame, pg
            time.sleep(0.06)
        return frame, pg if pg in allowed else None

    def _click_step1(self, order):
        self._guard_focus()
        bx, by = BEAN_CLICK[order["bean"]]
        self.g.click(bx, by)
        time.sleep(0.07)
        cx, cy = CUP_CLICK[order.get("cup") or "large"]
        self.g.click(cx, cy)
        time.sleep(0.07)
        self.g.click(*NEXT_BTN)

    def _click_step2(self, extras):
        self._guard_focus()
        for en in extras:
            if en not in EXTRA_CLICK:
                self._shot("coffee_err_unknown_extra_step2")
                raise RuntimeError(f"咖啡工坊 Step2：不认识的配料 {en!r}")
            self.g.click(*EXTRA_CLICK[en])
            time.sleep(0.07)
        self.g.click(*NEXT_BTN)

    def _do_heat(self, frame):
        """按住空格，等火候条填充到“精确火候”线附近再松开（约 0.8s）。"""
        target = heat_target_y(frame)
        self._guard_focus()
        t0 = time.time()
        top = None
        try:
            self.g.key_down("space")
            while time.time() - t0 < 2.6:
                _stop.check()
                f = self.g.frame(focus=False)
                top = heat_fill_top(f)
                if top is not None and top <= target + 10:
                    break
                time.sleep(0.004)
        finally:
            self.g.key_up("space")
        self.log(f"[咖啡] 火候：目标y={target} 松键时填充顶={top} 用时={time.time()-t0:.2f}s")
        if top is None:
            self.log("[咖啡] 警告：火候条没有读到填充")
        return top

    def _do_foam(self, frame):
        """Step4 牛奶打发：指针进入金色带中心附近时短按空格；离开 Step4 为止。返回 (帧, 新页锚点)。"""
        self._guard_focus()
        t0 = time.time()
        presses = 0
        armed = True
        f = frame
        pf = self.vision.page_fast(f)
        while time.time() - t0 < 12.0:
            _stop.check()
            f = self.g.frame(focus=False)
            pf = self.vision.page_fast(f)
            if pf in ("step1", "step2", "step3", "result"):
                self.log(f"[咖啡] 奶泡完成：按 {presses} 次，用时 {time.time()-t0:.2f}s")
                return f, pf
            if pf is None:
                # 离开 Step4 后的过场：等最多 1 秒看它落到哪一页
                end = time.time() + 1.0
                while time.time() < end:
                    time.sleep(0.03)
                    f = self.g.frame(focus=False)
                    pf = self.vision.page_fast(f)
                    if pf is not None:
                        break
                if pf is None:
                    self.log(f"[咖啡] 奶泡：离开Step4但锚点未知（按 {presses} 次）")
                    return f, None
                continue
            center = foam_band_center(f)
            py = foam_pointer_y(f)
            if center is not None and py is not None:
                off = py - center
                if abs(off) > 40:
                    armed = True
                elif abs(off) <= 20 and armed:
                    armed = False
                    self.g.press("space", 0.065)
                    presses += 1
                    self.log(f"[咖啡] 奶泡命中 offset={off}（第 {presses} 次）")
            time.sleep(0.008)
        self.log(f"[咖啡] 奶泡超时：按 {presses} 次，仍未见切页")
        return f, pf

    def _after_step2(self, frame, pf):
        """处理 Step2 之后的火候/奶泡连锁步骤；返回 (帧, 页锚点/None)。"""
        for _ in range(5):
            if pf == "step3":
                self._do_heat(frame)
                frame, pf = self._wait_fast({"step1", "step2", "step4", "result"}, timeout=3.2)
                continue
            if pf == "step4":
                frame, pf = self._do_foam(frame)
                continue
            return frame, pf
        return frame, pf

    def _grace_page(self, max_wait=16.0):
        """营业结束过场/结算淡入：等结果页或回到 Step1/Step2/暂停；必要时慢速 OCR 辅助。

        返回 (page, frame)：page in result/step1/step2/pause/None。
        """
        end = time.time() + max_wait
        last = None
        last_ocr = 0.0
        while time.time() < end:
            _stop.check()
            f = self.g.frame(focus=False)
            last = f
            pf = self.vision.page_fast(f)
            if pf in ("result", "step1", "step2"):
                return pf, f
            if time.time() - last_ocr > 2.2:
                last_ocr = time.time()
                pg = page_of(self.L.text())
                if pg == "result":
                    return "result", f
                if pg in ("step1", "step2", "pause"):
                    return pg, f
            time.sleep(0.1)
        return None, last

    def _play_fail(self, msg, frame=None):
        if frame is not None:
            self._shot("coffee_err_page", frame)
        else:
            self._shot("coffee_err_page")
        raise RuntimeError(msg)

    def _evidence_shot(self, name):
        """Save a masked screenshot without stealing focus or sending input."""
        try:
            frame = self.g.frame(focus=False)
        except Exception as cap_err:  # noqa: BLE001
            self.log(f"[咖啡] 取证截图失败（{name}）：{cap_err}")
            return ""
        path = self._shot(name, frame)
        if not path:
            self.log(f"[咖啡] 取证截图未保存（{name}）")
        return path or ""

    def _ocr_snapshot(self):
        """Structured copy of the last real OCR response, if any (local logs)."""
        last = getattr(self.L, "last_ocr", None)
        if not isinstance(last, dict):
            return None
        items = []
        for hit in last.get("items") or []:
            try:
                text, score, box = hit
                items.append({"text": str(text), "score": round(float(score), 4),
                              "box": [int(v) for v in box]})
            except Exception:  # noqa: BLE001
                continue
        return {"ts": last.get("ts"), "items": items}

    def _read_order_with_retry(self, timeout=1.5):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            _stop.check()
            frame = self.g.frame(focus=False)
            order = self.vision.read_active_order(frame)
            last = order
            if order is not None:
                return order, frame
            time.sleep(0.12)
        return last, None

    def _log_order(self, order):
        ex = ",".join(order["extras"]) if order["extras"] else "-"
        self.log(f"[咖啡] 订单 豆={order['bean']} 杯={order.get('cup') or '-'} "
                 f"配料={ex} 位置=({order['x']},{order['y']}) 分={order['score']:.2f}")

    def _do_step1(self, order):
        self._log_order(order)
        if any(str(e).startswith("unknown") for e in order["extras"]):
            self._shot("coffee_err_unknown_extra")
            raise RuntimeError(f"咖啡工坊：订单里有不认识的配料（{order['extras']}），已停止")
        self._guard_focus()
        bx, by = BEAN_CLICK[order["bean"]]
        self.g.click(bx, by)
        time.sleep(0.09)
        self.g.click(*CUP_LARGE)
        time.sleep(0.09)
        self.g.click(*NEXT_BTN)
        # 等到 Step2 或结算/其它页面
        t = self._wait(lambda s: page_of(s) in ("step2", "result"), timeout=3.5, interval=0.16)
        return t

    def _do_step2(self, extras):
        self._guard_focus()
        for en in extras:
            if en not in EXTRA_CLICK:
                self._shot("coffee_err_unknown_extra_step2")
                raise RuntimeError(f"咖啡工坊 Step2：不认识的配料 {en!r}")
            self.g.click(*EXTRA_CLICK[en])
            time.sleep(0.09)
        self.g.click(*NEXT_BTN)
        t = self._wait(lambda s: page_of(s) in ("step1", "result"), timeout=4.0, interval=0.16)
        return t

    def play(self):
        """营业主循环：全视觉锚点 + 图标匹配，不做整屏 OCR（每单 <1 秒）。"""
        start = time.time()
        frame, pf = None, None
        no_order_since = None
        unknown_since = None
        retries = 0
        last_text = ""
        while time.time() - start < 200:
            _stop.check()
            if frame is None:
                frame = self.g.frame(focus=False)
                pf = self.vision.page_fast(frame)
            if pf == "result":
                return ""
            if pf == "step1":
                no_order_since = None
                order = self.vision.read_active_order(frame)
                if order is None:
                    if retries < 8:
                        retries += 1
                        time.sleep(0.07)
                        frame, pf = None, None
                        continue
                    self._shot("coffee_err_no_order", frame)
                    raise RuntimeError("咖啡工坊：Step1 上读不到活跃订单")
                retries = 0
                self._log_order(order)
                if any(str(e).startswith("unknown") for e in order["extras"]):
                    self._shot("coffee_err_unknown_extra", frame)
                    raise RuntimeError(f"咖啡工坊：订单里有不认识的配料（{order['extras']}），已停止")
                self._click_step1(order)
                f2, pf2 = self._wait_fast({"step2", "result"}, timeout=2.2)
                if pf2 == "result":
                    return ""
                if pf2 != "step2":
                    retries += 1
                    self.log(f"[咖啡] Step1 下一步没切到 Step2（{pf2}），重试 {retries}")
                    if retries > 6:
                        self._play_fail("咖啡工坊：Step1 下一步反复未生效", f2)
                    frame, pf = f2, None
                    continue
                retries = 0
                self._click_step2(order["extras"])
                f3, pf3 = self._wait_fast({"step1", "step3", "step4", "result"}, timeout=2.6)
                if pf3 == "result":
                    return ""
                if pf3 is not None:
                    f3, pf3 = self._after_step2(f3, pf3)
                    if pf3 == "result":
                        return ""
                    if pf3 == "step1":
                        self.served += 1
                        self.log(f"[咖啡] 完成订单 {self.served}（累计）")
                        frame, pf = f3, "step1"
                        continue
                    if pf3 == "step2":
                        frame, pf = f3, "step2"
                        continue
                # 没等到 Step1/result：可能是结算过场/额外步骤；给它最多 16 秒落到已知页
                t = self.L.text()
                pg = page_of(t)
                if pg == "result":
                    return ""
                if pg == "pause":
                    self._guard_focus()
                    self._click_item("继续制作")
                    time.sleep(0.4)
                    frame, pf = None, None
                    continue
                pg, fg = self._grace_page(16.0)
                if pg == "result":
                    return ""
                if pg == "step1":
                    self.served += 1
                    self.log(f"[咖啡] 完成订单 {self.served}（累计）")
                    frame, pf = fg, "step1"
                    continue
                if pg == "step2":
                    frame, pf = fg, "step2"
                    continue
                if pg == "pause":
                    self._guard_focus()
                    self._click_item("继续制作")
                    time.sleep(0.4)
                    frame, pf = None, None
                    continue
                self._play_fail(f"咖啡工坊：Step2 之后页面无法识别（{pg}）", fg)
            if pf == "step2":
                # 直接落在 Step2（上一步时序没接上）：从当前画面读订单
                order = self.vision.read_active_order(frame)
                if order is None:
                    if retries < 8:
                        retries += 1
                        time.sleep(0.07)
                        frame, pf = None, None
                        continue
                    self._shot("coffee_err_no_order_step2", frame)
                    raise RuntimeError("咖啡工坊：Step2 上读不到活跃订单")
                retries = 0
                self._log_order(order)
                if any(str(e).startswith("unknown") for e in order["extras"]):
                    self._shot("coffee_err_unknown_extra", frame)
                    raise RuntimeError(f"咖啡工坊：订单里有不认识的配料（{order['extras']}），已停止")
                self._click_step2(order["extras"])
                f3, pf3 = self._wait_fast({"step1", "step3", "step4", "result"}, timeout=2.6)
                if pf3 == "result":
                    return ""
                if pf3 is not None:
                    f3, pf3 = self._after_step2(f3, pf3)
                    if pf3 == "result":
                        return ""
                    if pf3 == "step1":
                        self.served += 1
                        self.log(f"[咖啡] 完成订单 {self.served}（累计）")
                        frame, pf = f3, "step1"
                        continue
                    if pf3 == "step2":
                        frame, pf = f3, "step2"
                        continue
                pg, fg = self._grace_page(16.0)
                if pg == "result":
                    return ""
                if pg in ("step1", "step2"):
                    if pg == "step1":
                        self.served += 1
                        self.log(f"[咖啡] 完成订单 {self.served}（累计）")
                    frame, pf = fg, pg
                    continue
                if pg == "pause":
                    self._guard_focus()
                    self._click_item("继续制作")
                    time.sleep(0.4)
                    frame, pf = None, None
                    continue
                self._play_fail("咖啡工坊：Step2（意外页）之后页面无法识别", fg)
            if pf in ("step3", "step4"):
                f4, pf4 = self._after_step2(frame, pf)
                if pf4 == "result":
                    return ""
                if pf4 == "step1":
                    self.served += 1
                    self.log(f"[咖啡] 完成订单 {self.served}（累计）")
                    frame, pf = f4, "step1"
                    continue
                if pf4 == "step2":
                    frame, pf = f4, "step2"
                    continue
                pg, fg = self._grace_page(16.0)
                if pg == "result":
                    return ""
                if pg == "step1":
                    self.served += 1
                    self.log(f"[咖啡] 完成订单 {self.served}（累计）")
                    frame, pf = fg, "step1"
                    continue
                if pg == "step2":
                    frame, pf = fg, "step2"
                    continue
                if pg == "pause":
                    self._guard_focus()
                    self._click_item("继续制作")
                    time.sleep(0.4)
                    frame, pf = None, None
                    continue
                self._play_fail(f"咖啡工坊：{pf} 后出现未识别页面（{pg}）", fg)
            # 锚点都没命中：可能是加载/暂停/提前退出；3 秒后慢速 OCR 定性并报警
            if unknown_since is None:
                unknown_since = time.time()
            if time.time() - unknown_since > 3.0:
                t = self.L.text()
                pg = page_of(t)
                last_text = t
                if pg == "result":
                    return ""
                if pg == "pause":
                    self._guard_focus()
                    self._click_item("继续制作")
                    time.sleep(0.4)
                    unknown_since = None
                    frame, pf = None, None
                    continue
                if pg in ("lobby", "world"):
                    self.log("[咖啡] 已不在营业界面（提前退出？）")
                    return ""
                if time.time() - unknown_since > 16.0:
                    self._play_fail(f"咖啡工坊：营业画面无法识别（{t[:100]}）", frame)
            time.sleep(0.08)
            frame, pf = None, None
        raise RuntimeError("咖啡工坊：营业超时（超过 200 秒）")

    # ---- 结算/领奖
    def settle(self, t=""):
        """处理结算页：按预算领奖/跳过→退出→大厅。返回 (won, claimed)。"""
        t = self._wait(lambda s: page_of(s) == "result" and
                       (any(w in s for w in ("领取奖励", "跳过", "退出", "重新挑战"))),
                       timeout=6.0, interval=0.2)
        if page_of(t) != "result":
            t = self.L.text()
        if page_of(t) != "result":
            raise RuntimeError(f"咖啡工坊：计时结束后没出现结算页（{t[:120]}）")
        self.won = ("营业完成" in t) or ("营业失败" not in t and "经营评分" in t)
        preview = parse_preview(t)
        self.preview = preview
        self.log(f"[咖啡] 结算：{'营业完成' if self.won else '营业失败'} 奖励预览={preview}")
        self._shot("coffee_result")

        # 领奖：只点一次，核对扣减
        if self.won and "领取奖励" in t and self.claims_budget > 0:
            energy = parse_energy(t)
            cost = parse_cost(t)
            self.cost = cost
            if energy is None or cost is None or energy < cost or cost <= 0:
                self.log(f"[咖啡] 无法核对领奖消耗（空闲={energy} 消耗={cost}），跳过领奖")
            else:
                before = energy
                if self._click_item("领取奖励"):
                    time.sleep(0.55)
                    t_after = self.L.text()
                    # 等一小会儿以防界面刷新较慢；只读，不重复点击
                    for _ in range(4):
                        if "领取奖励" not in t_after and parse_energy(t_after) is not None:
                            break
                        time.sleep(0.25)
                        t_after = self.L.text()
                    after = parse_energy(t_after)
                    if after is not None and after == before - cost and "领取奖励" not in t_after:
                        self.claimed += 1
                        self.claims_budget -= 1
                        self.log(f"[咖啡] 领奖成功：空闲 {before}→{after}（消耗 {cost}），奖励预览={preview}")
                        self._shot("coffee_claimed")
                        t = t_after
                    else:
                        self._shot("coffee_claim_uncertain")
                        raise RuntimeError(f"咖啡工坊：领奖后扣减未核对（前 {before}，现 {after}，消耗 {cost}），停止不重试")
                else:
                    self.log("[咖啡] 没找到『领取奖励』可点击项")
        else:
            if not self.won:
                self.log("[咖啡] 营业失败，不领奖")
            elif self.claims_budget <= 0:
                self.log("[咖啡] 本次预算不领奖（claims=0）")
            elif "领取奖励" not in t:
                self.log("[咖啡] 结算页没有『领取奖励』（今日奖励可能已领过）")

        # 跳过（若需要）→ 退出
        if "领取奖励" in t and ("跳过" in t or "退出" in t):
            if self._click_skip_exit():
                time.sleep(0.8)
                t = self.L.text()
        # 退出：只点精确的「退出」，不要点到「退出经营」
        clicked_exit = False
        for _ in range(4):
            t = self.L.text()
            if page_of(t) in ("lobby", "world"):
                break
            if page_of(t) == "result" or "重新挑战" in t or "退出" in t:
                if self._click_item("退出", exact=True):
                    clicked_exit = True
                    break
                # 可能还停留在跳过前的结算页
                if self._click_skip_exit():
                    time.sleep(0.4)
                    continue
            time.sleep(0.4)
        t = self._wait(lambda s: page_of(s) in ("lobby", "world"), timeout=8.0, interval=0.3)
        pg = page_of(t)
        if pg not in ("lobby", "world"):
            raise RuntimeError(f"咖啡工坊：结算退出后未回大厅（{t[:100]}）")
        self.log(f"[咖啡] 已退出到 {'大厅' if pg == 'lobby' else '世界'}")
        return self.won, self.claimed

    # ---- 总入口
    def run(self):
        result = {"stop": "done", "won": False, "claimed": 0, "served": 0,
                  "cost": None, "preview": None, "world": None, "shot": "",
                  "requested_runs": self.requested_runs, "completed_runs": 0,
                  "runs": self.rounds}
        try:
            for idx in range(self.requested_runs):
                _stop.check()
                # Per-round fields feed the round report; totals stay cumulative.
                self.won = False
                self.cost = None
                self.preview = None
                served_before = self.served
                claimed_before = self.claimed
                self.ensure_ready()
                self.start_run()
                t = self.play()
                round_won, _claimed = self.settle(t)
                self.rounds.append({
                    "run": idx + 1, "won": bool(round_won),
                    "served": self.served - served_before,
                    "claimed": self.claimed - claimed_before,
                    "cost": self.cost, "preview": self.preview,
                })
                result.update(won=bool(round_won), claimed=self.claimed,
                              served=self.served, cost=self.cost,
                              preview=self.preview,
                              completed_runs=len(self.rounds))
                if not round_won and self.requested_runs > 1:
                    # A failed business is not retried, and explicit multi-run
                    # mode does not keep spending rounds after a lost session.
                    self.stop_reason = "run_failed"
                    result["stop"] = "run_failed"
                    break
            if self.exit_world and self.requested_runs > 0:
                self._exit_lobby_to_world()
                end = time.time() + 4.0
                while time.time() < end and not self.world_after:
                    time.sleep(0.4)
                    if page_of(self.L.text()) == "world":
                        self.world_after = True
                result["world"] = self.world_after
            return result
        except Exception as e:  # noqa: BLE001
            stack = traceback.format_exc()
            stopped = isinstance(e, _stop.StopRequested)
            reason_text = (str(e).strip() or type(e).__name__)
            self.stop_reason = "stopped" if stopped else "error"
            # Diagnostics only: the task flow/result contract is unchanged.
            # StopRequested is also an incident: keep reason, full stack and
            # current frame instead of the old terse line with no disk evidence.
            if stopped:
                self.log(f"[咖啡] 收到停止请求：{reason_text}（全局停止原因：{_stop.reason() or '未知'}）")
            else:
                self.log(f"[咖啡] 出错：{e}")
            self.log(f"[咖啡] {type(e).__name__}: {reason_text}")
            self.log("[咖啡] 异常栈：\n" + stack.rstrip())
            shot = self._evidence_shot("coffee_err_stopped" if stopped else "coffee_err_final")
            ocr = self._ocr_snapshot()
            if ocr is not None:
                self.log(f"[咖啡] 最后 OCR {len(ocr.get('items') or [])} 条："
                         + " | ".join(f"{h['text']}@{h['score']:.2f}" for h in ocr["items"][:20]))
            try:
                pg = self._recover_to_lobby()
                if pg not in ("lobby", "world") or (self.exit_world and pg == "lobby"):
                    if self.exit_world:
                        self._exit_lobby_to_world()
                self.world_after = page_of(self.L.text()) == "world"
            except Exception as e2:  # noqa: BLE001
                pg = None
                self.log(f"[咖啡] 清理状态时又出错：{type(e2).__name__}: {e2}")
            result.update(stop=("stopped" if stopped else "error"),
                          claimed=self.claimed, served=self.served,
                          cost=self.cost, preview=self.preview,
                          world=self.world_after,
                          completed_runs=len(self.rounds),
                          stop_reason=reason_text,
                          error_type=type(e).__name__,
                          traceback=stack,
                          recovery_page=pg,
                          evidence_shot=shot)
            if ocr is not None:
                result["last_ocr"] = ocr
            if not stopped:
                result["error"] = str(e)
            return result
        finally:
            if self.shots:
                result["shot"] = self.shots[-1]


def run_coffee(L, claims: int = 1, log=print, enter: bool = True,
               exit_world: bool = False, stage: int | None = None,
               runs: int = 1) -> dict:
    """跑咖啡工坊日常营业。

    claims: 可领奖次数总预算（0~10；实测本关 1 次消耗 6 空闲行程）。
    runs: 营业局数（0~10，默认 1）。一次营业=一局日常营业，可完成 60+ 单/杯；
          多次营业共用同一领奖预算，每局结算最多领 1 次。runs=0 不操作游戏。
    stage: 1..7 指定日常营业关卡；None=沿用大厅当前选中的关卡。
    """
    runner = CoffeeRunner(L, claims=claims, log=log, enter=enter, exit_world=exit_world,
                          stage=stage, runs=runs)
    res = runner.run()
    log(f"[咖啡] 结果：{res}")
    return res
