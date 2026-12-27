"""历练（刷精力）自动化。

已实测的导航链路（2026-12-17，1538x870 基准帧）：
  ESC 菜单 → 双击「待办事项」→ 点「历练」页签 → 点子页签「日常筹备」
  → 三张卡片的「前往」：实战锻炼 (699,371) / 动机分析 (1003,371) / 资金筹集 (1307,371)，各 30 精力
  → 地图页点「快速移动」→ 落地（世界按键提示出现）→ W 0.2s 小步 + OCR 直到看到交互提示
    （2026-12-25 动机分析实测：落地后 1 小步即出现「开启历练」；看不到提示才回退沙漏模板）
  → OCR 出现「开启历练」→ 按 F → 选阶面板（一阶…六阶）→ 点「进入历练」
  → 进入限时 2:30 的战斗：**进入不扣精力**（HUD：`Esc | 02:27.33 | 击败所有敌人：0/10 | 锁定 | 化解 | 闪避Shift`）
  → 战斗交给 tasks.autofight.AutoFight；10/10 后直接回世界（没有结算页，实测）
  → 回世界后重新走菜单 → 待办事项 → 历练 → 同一副本 → 前往 → 快速移动 → 小步 W + F 领奖
    （开战与领奖是同一个沙漏交互点；不再原地按 F/S/W 转圈找沙漏）
    → 面板「可消耗精力领取对应奖励 | 消耗x30获取奖励 | 消耗x60获取2倍奖励 | 放弃奖励 | 领取奖励」
    → 选中 x30 或 x60 → 点右下「领取奖励」→ 「历练成功」结算页（获得/消耗/退出历练/再来一次）→ 点「退出历练」回世界
  → **在 ∞（沙漏）处选「消耗x30」或「消耗x60」才扣对应精力**（也才计入城中漫游「累计消耗150点精力」；
     选 x60 是双倍奖励；进入战斗本身不扣精力）
  → 战斗设置默认不调整：只在显式 ensure_settings=True / 勾选任务页选项时才进设置页

安全约定：
  * 默认只跑 1 轮；每轮开始前用 OCR 读「N/240」精力，< 本轮计划消耗（30 或 60）就不进。
  * 选项（选阶）默认「一阶」（最低难度）；需要别的档用 stage 参数。
  * 进入战斗后如果 AutoFight 返回 not_combat/timeout，直接结束并在结果里说明。
"""
from __future__ import annotations

import os
import re
import time

from sc import stop as _stop
from sc import w32
from tasks import stamina_plan as sp
from tasks.stamina_cost import LEGAL_COST_TIERS, parse_settlement_reading, write_settlement_evidence

STAMINA_CAP = 240
COST = 30
KINDS = {"实战锻炼": 699, "动机分析": 1003, "资金筹集": 1307}   # 旧版固定坐标（仅保留兼容，不再使用）
DUNGEONS = {
    "日常筹备": ("实战锻炼", "动机分析", "资金筹集"),
    "潜质探索": ("燃烧实验", "凝结实验", "电激实验", "重力实验", "辐射实验", "纯化实验", "腐化实验"),
    "行装整顿": ("狼王的狩猎", "督察的管制", "乱党的骚动", "滚石的炮火",
                 "异国的挑战", "骑士的决斗", "飞驰的灯影", "逃犯的计谋"),
    "手法积累": ("英雄的道路", "护卫的刚韧", "凶手的执意", "亡者的谕示", "救星的援手", "证人的裁决"),
}
CATEGORIES = tuple(DUNGEONS)
KIND_CATEGORY = {name: cat for cat, names in DUNGEONS.items() for name in names}
SUPPORTED_KINDS = set(KIND_CATEGORY)
STAGES = ("一阶", "二阶", "三阶", "四阶", "五阶", "六阶")
# 选阶面板（1538x870）：左侧 6 行阶位，行的像素亮度能区分已解锁（文字可见）和上锁（暗）
STAGE_ROWS = ((100, 155), (160, 215), (220, 280), (290, 340), (352, 408), (415, 470))
STAGE_XY = {"一阶": (140, 124), "二阶": (140, 187), "三阶": (140, 250),
            "四阶": (140, 312), "五阶": (140, 378), "六阶": (140, 441)}
STAGE_ROW_TEXT_MIN = 60   # 左侧文字区 x=20..245 中灰度>100 的像素数；解锁行实测 164~202，上锁行 19~29


def detect_unlocked_stages(frame) -> list[str]:
    """从选阶面板帧检测已解锁阶位。frame 为空/异常时返回 []。"""
    if frame is None:
        return []
    try:
        import cv2
        import numpy as np  # noqa: F401
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if gray.shape[0] < 500 or gray.shape[1] < 300:
            return []
        out = []
        for st, (y0, y1) in zip(STAGES, STAGE_ROWS):
            region = gray[y0:y1, 20:245]
            if int((region > 100).sum()) >= STAGE_ROW_TEXT_MIN:
                out.append(st)
        return out
    except Exception:
        return []
STAMINA_RE = re.compile(r"(\d{1,3})\s*/\s*240")
TIMER_RE = re.compile(r"\d{1,2}[:：]\d{2}\.\d{2}")

# ---- 沙漏模板兜底：W 小步失败才用；模板 + 视角/走位（思路参考 BetterGI AutoDomain）
# 沙漏（历练光柱）在 1538x870 基准帧里是白色/淡蓝沙漏，领取奖励/开启历练都在它脚下。
# 战斗结束后没必要重走菜单→快速移动：转视角找到沙漏，对准屏幕中心后按 W 走近，
# 等 OCR 出现「领取奖励」再按 F。模板放在 templates/，随安装包分发。
HOURGLASS_TEMPLATE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
HOURGLASS_FILES = {"far": "hourglass_far.png", "near": "hourglass_near.png"}
HOURGLASS_SCALES = {"far": (0.45, 2.05), "near": (0.45, 1.40)}
HOURGLASS_SCALE_STEP = 0.10
HOURGLASS_MIN_SCORE = 0.70
HOURGLASS_CENTER_X = 768.0
HOURGLASS_CENTER_TOL = 75.0
# 小步相对鼠标事件（每次 20 counts）实测旋转；大致 0.12 屏幕像素 / count。
CAMERA_CHUNK = 20
CAMERA_SWEEP_COUNTS = 2400
CAMERA_SWEEP_MAX_STEPS = 24
CAMERA_PX_PER_COUNT = 0.12
_HOURGLASS_TPL: dict = {}
_HOURGLASS_SCALED: dict = {}


def _hourglass_template(name: str, scale: float):
    """读取并缓存半尺寸模板（扫描统一在半尺寸帧上做，速度快 ~4 倍）。"""
    import cv2
    key = (name, round(float(scale), 3))
    if key in _HOURGLASS_SCALED:
        return _HOURGLASS_SCALED[key]
    if name not in _HOURGLASS_TPL:
        path = os.path.join(HOURGLASS_TEMPLATE_DIR, HOURGLASS_FILES[name])
        tpl = cv2.imread(path)
        if tpl is None:
            raise FileNotFoundError(path)
        tpl = cv2.resize(tpl, (max(1, tpl.shape[1] // 2), max(1, tpl.shape[0] // 2)),
                         interpolation=cv2.INTER_AREA)
        _HOURGLASS_TPL[name] = tpl
    tt = cv2.resize(_HOURGLASS_TPL[name], None, fx=float(scale), fy=float(scale),
                    interpolation=cv2.INTER_AREA)
    _HOURGLASS_SCALED[key] = tt
    return tt


def find_hourglass(frame, min_score: float = HOURGLASS_MIN_SCORE):
    """在当前 1538x870 游戏画面里找沙漏。

    返回 ``{score, cx, cy, template, scale}``（cx/cy 为全尺寸基准帧坐标）；
    找不到/分数不足返回 None。调用方只在找到时才尝试走近领奖，找不到就走回退流程。
    """
    if frame is None:
        return None
    try:
        import cv2
        if frame.shape[0] != 870 or frame.shape[1] != 1538:
            frame = cv2.resize(frame, (1538, 870), interpolation=cv2.INTER_AREA)
        small = cv2.resize(frame, (769, 435), interpolation=cv2.INTER_AREA)
        best = (0.0, None)

        def scan(name: str, s: float):
            nonlocal best
            tt = _hourglass_template(name, s)
            if tt.shape[0] > small.shape[0] or tt.shape[1] > small.shape[1]:
                return
            res = cv2.matchTemplate(small, tt, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            if mx > best[0]:
                cx = int((loc[0] + tt.shape[1] // 2) * 2)
                cy = int((loc[1] + tt.shape[0] // 2) * 2)
                best = (float(mx), {"cx": cx, "cy": cy, "template": name,
                                    "scale": round(s, 2)})

        for name, (smin, smax) in HOURGLASS_SCALES.items():
            s = float(smin)
            while s <= float(smax) + 1e-9:
                scan(name, s)
                s += HOURGLASS_SCALE_STEP
        # 粗扫之后在最佳模板附近细化一步，真正沙漏通常能到 0.8~0.95；避免阈值附近误检
        if best[1] is not None:
            name = best[1]["template"]
            s0 = float(best[1]["scale"])
            smin, smax = HOURGLASS_SCALES[name]
            for ds in (-0.06, -0.03, -0.015, 0.015, 0.03, 0.06):
                s = round(s0 + ds, 3)
                if float(smin) <= s <= float(smax):
                    scan(name, s)
        if best[1] is not None and best[0] >= float(min_score):
            out = dict(best[1])
            out["score"] = round(best[0], 3)
            return out
        return None
    except Exception:
        return None


def camera_turn_counts(error_px: float, px_per_count: float = CAMERA_PX_PER_COUNT) -> int:
    """把「沙漏中心 - 屏幕中心」转成相对鼠标 counts（正值使画面物体左移）。"""
    try:
        v = float(error_px) / max(0.01, float(px_per_count))
    except (TypeError, ValueError):
        return 0
    return int(max(-3200, min(3200, v)))


def read_stamina(text: str):
    m = STAMINA_RE.search(text)
    return int(m.group(1)) if m else None


def _hold(L, key, seconds):
    L.g.key_down(key)
    time.sleep(seconds)
    L.g.key_up(key)


class Trainer:
    # 交互面板识别词：选阶面板 / 精力领奖面板
    PANEL_WORDS = ("进入历练", "可消耗精力领取", "消耗x30", "消耗x60")
    # 落地后走近沙漏时只看这些提示，不需要先做沙漏模板匹配
    PROMPT_WORDS = ("开启历练", "领取奖励")

    def __init__(self, live, log=None):
        self.L = live
        self.log = log or live.log
        self.last_settlement_cost = None
        self.last_settlement = None

    def _log(self, *a):
        """多参数日志：兼容 GUI 的单参数 log 回调。"""
        try:
            self.log(" ".join(str(x) for x in a))
        except Exception:
            pass

    # ---- 文本
    def text(self):
        return self.L.text()

    def wait_until(self, pred, timeout=10.0, interval=0.25):
        end = time.time() + timeout
        while True:
            _stop.check()
            t = self.text()
            if pred(t):
                return t
            if time.time() >= end:
                return t
            time.sleep(interval)

    # ---- 导航
    def _click_text_until(self, word, region=None, timeout=6.0, interval=0.25) -> bool:
        """边等页面边点字：轮询到目标文字就点，省掉“等页面 OCR 一次、再 OCR 找字”的一轮。"""
        end = time.time() + timeout
        while True:
            _stop.check()
            for t, _s, box in self.L.texts():
                if word not in t:
                    continue
                cx, cy = box[0] + box[2] // 2, box[1] + box[3] // 2
                if region and not (region[0] <= cx <= region[0] + region[2]
                                   and region[1] <= cy <= region[1] + region[3]):
                    continue
                self._log(f"点击文字「{t}」@ ({cx},{cy})")
                self.L.click(cx, cy)
                return True
            if time.time() >= end:
                return False
            time.sleep(interval)

    def goto_menu(self, tries=8) -> bool:
        for _ in range(tries):
            t = self.text()
            if "历练成功" in t:
                self.L.click_text("退出历练")
                time.sleep(1.5)
                continue
            if "破幕" in t and "侦探行令" in t and "待办事项" in t:
                return True
            if ("城中漫游" in t and "作战范式" in t) or ("召唤马匹" in t) or ("功能轮盘" in t):
                self.L.press("esc")
                time.sleep(1.3)
                continue
            self.L.press("esc")
            time.sleep(1.3)
        t = self.text()
        return "破幕" in t and "侦探行令" in t

    def _click_dungeon_card(self, name: str) -> bool:
        """在当前分类页面按 OCR 找到副本标题，点同一张卡下方的那个「前往」。

        实机（2026-12-23）：
        * 潜质探索是 3 列多行卡片，标题在卡片上方、按钮在卡片底部；按「最近的
          前往」配对会点到上一行卡片的按钮（如点重力实验却进了燃烧实验）。
          必须只配对标题下方、同一列的按钮；腐化实验首屏按钮被裁掉，需要下滚。
        * 行装整顿是横向卡片条（8 张，一屏 4 张），只能左右拖动；鼠标移到
          卡片区向左/向右拖，每次约移动一张卡。
        """
        want = name.replace(" ", "")
        strip = KIND_CATEGORY.get(name) == "行装整顿" and hasattr(self.L, "drag")

        def find_go():
            ents = []
            try:
                ents = self.L.texts()
            except Exception:
                ents = []
            titles, gos = [], []
            for ent in ents:
                tt = str(ent[0]).strip().replace(" ", "")
                box = ent[-1]
                if tt == want or (want in tt and len(tt) <= len(want) + 3):
                    titles.append(box)
                elif tt == "前往":
                    gos.append(box)
            best = None
            for tb in titles:
                tcx, tcy = tb[0] + tb[2] // 2, tb[1] + tb[3] // 2
                for gb in gos:
                    gcx, gcy = gb[0] + gb[2] // 2, gb[1] + gb[3] // 2
                    # 同一张卡：按钮在标题下方，且位于同一列；多行卡片中
                    # 上一行的按钮虽然离标题更近，但它在标题上方，必须排除。
                    if gcy <= tcy or abs(gcx - tcx) > 120:
                        continue
                    d = (gcx - tcx) ** 2 + (gcy - tcy) ** 2
                    if best is None or d < best[0]:
                        best = (d, (gcx, gcy))
            return best

        def click(best):
            self._log(f"副本「{name}」的 前往 @ {best[1]}（距标题 {best[0] ** 0.5:.0f}px）")
            self.L.click(*best[1])
            time.sleep(0.2)
            return True

        def scroll(notches):
            fn = getattr(self.L, "scroll", None)
            if fn is not None:
                try:
                    fn(800, 500, notches)
                    time.sleep(0.5)
                except Exception:
                    time.sleep(0.7)
            else:
                time.sleep(0.7)

        if strip:
            # 当前页先找：游戏会保留上次拖动位置，同一张卡可直接命中。
            best = find_go()
            if best:
                return click(best)

            def drag(direction):
                x1, x2 = (650, 1150) if direction > 0 else (1150, 650)
                try:
                    self.L.drag(x1, 480, x2, 480, duration=0.6)
                    time.sleep(2.0)  # 卡片条有惯性/吸附动画，等它停稳再 OCR
                except Exception:
                    time.sleep(0.7)

            def at_leftmost():
                try:
                    ents = self.L.texts()
                except Exception:
                    return False
                for ent in ents:
                    tt = str(ent[0]).strip().replace(" ", "")
                    box = ent[-1]
                    if tt == "狼王的狩猎" and box[0] < 520 and box[1] < 320:
                        return True
                return False

            # 拖回最左（每次约一张卡；最多 6 次，避免从保留位置开始漏掉前几张）。
            for _ in range(6):
                if at_leftmost():
                    break
                drag(1)
            for attempt in range(7):
                best = find_go()
                if best:
                    return click(best)
                if attempt < 6:
                    drag(-1)
            self._log(f"没找到副本「{name}」的标题/前往按钮（横向卡片条移动后仍未见）")
            return False

        scroll(20)  # 先回到列表顶部，避免上次调用留下的滚动位置
        for attempt in range(8):
            best = find_go()
            if best:
                return click(best)
            if attempt < 7:
                scroll(-4)  # 按钮被视图裁掉 / 目标在下一屏
        self._log(f"没找到副本「{name}」的标题/前往按钮（当前页面可能有变动）")
        return False

    def goto_todo_lilian(self, category: str = "日常筹备") -> bool:
        if category not in DUNGEONS:
            category = "日常筹备"
        if not self.goto_menu():
            self._log("历练：进不了 ESC 菜单")
            return False
        self.L.dclick_text("待办事项")
        # 等页面和点页签合并成一次轮询：页签出现就立即点，不再先 OCR 确认整页再 OCR 找字
        if not self._click_text_until("历练", region=(400, 150, 300, 90), timeout=8):
            self._log("历练：没等到待办事项页的「历练」页签")
            return False
        if not self._click_text_until(category, region=(0, 250, 360, 440), timeout=8):
            self._log(f"历练：没等到分类「{category}」")
            return False
        t = self.wait_until(lambda s: s.count("前往") >= 1, timeout=6)
        return t.count("前往") >= 1

    def goto_todo(self) -> bool:
        if not self.goto_menu():
            return False
        self.L.dclick_text("待办事项")
        t = self.wait_until(lambda s: "城中漫游" in s or "作战范式" in s, timeout=8)
        if "城中漫游" in t:
            self.L.click_text("城中漫游", region=(200, 150, 300, 90))
            t = self.wait_until(lambda s: "进度" in s or "登录游戏" in s or "前往" in s, timeout=6)
        return "进度" in t or "前往" in t or "作战范式" in t

    # ---- 一轮
    def _click_exact_button(self, words=("确认", "确定")) -> str | None:
        """只在 OCR 文本**整词等于**按钮名时点击（防句子里也含「确认」把句心当按钮）。

        例：放弃奖励弹窗正文「将放弃奖励…是否确认？」含「确认」，旧的 click_text('确认') 会点到句子中心，
        真按钮没点到。按钮不存在返回 None，由调用方兜底。
        """
        try:
            hits = list(self.L.texts())
        except Exception:
            return None
        for w in words:
            for item in hits:
                t = str(item[0]).strip()
                if t != w:
                    continue
                b = item[-1]
                cx, cy = int(b[0] + b[2] // 2), int(b[1] + b[3] // 2)
                self.L.click(cx, cy)
                self._log(f"点击按钮「{w}」@ ({cx},{cy})")
                return w
        return None

    # ---- 沙漏模板兜底：视角/走位（BetterGI 思路）
    def _rotate_camera(self, counts: int) -> None:
        """用多枚小相对鼠标事件转视角（单次大 delta 在这个游戏里转得很少）。"""
        n = int(round(float(counts)))
        if n == 0:
            return
        sign = 1 if n > 0 else -1
        left = abs(n)
        while left > 0:
            step = min(CAMERA_CHUNK, left)
            w32.move_rel(sign * step, 0)
            left -= step
            time.sleep(0.004)

    def _tap_f(self) -> None:
        """短按 F（只在交互提示可用时起作用；没有提示时无副作用）。"""
        g = self.L.g
        _stop.check()
        g.key_down("f")
        try:
            time.sleep(0.12)
        finally:
            g.key_up("f")
        # 面板有 0.2~0.5s 淡入，太早 OCR 会把已打开的面板误判成“没开”
        time.sleep(0.28)

    def _walk_and_press_f(self, budget: float = 2.5, pulse: float = 0.08) -> str:
        """小步 W 靠近沙漏，每步按一次 F；一旦 OCR 认出选阶/领奖面板就停。

        不再依赖 OCR 读「开启历练/领取奖励」提示再按 F：站进光柱后提示会消失，
        提示出现的触发圈也很窄，连续走很容易跨过去（会看起来像朝远处蓝点走）。
        """
        g = self.L.g

        def is_panel(txt: str) -> bool:
            return any(w in txt for w in self.PANEL_WORDS)

        self._tap_f()
        t = self.text()
        if is_panel(t):
            return t

        t = self._walk_dir_press_f("w", float(budget), pulse=pulse)
        if t:
            return t
        # 走过头/已经进了光柱：小步后退，每步也按 F（触发圈里按 F 才会开面板）
        return self._walk_dir_press_f("s", 1.5, pulse=pulse)

    def _walk_dir_press_f(self, key: str, max_walk_s: float, pulse: float = 0.10) -> str:
        """朝一个方向小步走，每步按 F；识别到选阶/领奖面板就返回 OCR。"""
        g = self.L.g
        walked = 0.0
        guard = time.time() + max_walk_s * 8.0 + 6.0
        while walked < max_walk_s and time.time() < guard:
            _stop.check()
            g.key_down(key)
            try:
                time.sleep(pulse)
            finally:
                g.key_up(key)
            walked += pulse
            time.sleep(0.06)
            self._tap_f()
            t = self.text()
            if any(w in t for w in self.PANEL_WORDS):
                return t
        return ""

    def _walk_steps_to_prompt(self, max_steps: int = 8, pulse: float = 0.2,
                              pause: float = 0.35,
                              initial_text: str | None = None):
        """小步 W + 每步 OCR，直到出现交互提示或面板。

        返回 (前进步数, 最后 OCR)；步数 0 表示出发时已在提示圈/面板里。
        快速移动后的首选接近方式，不依赖沙漏模板，也不转视角。
        """
        t = initial_text if initial_text is not None else self.text()
        def seen(s: str) -> bool:
            return (any(w in s for w in self.PANEL_WORDS)
                    or any(w in s for w in self.PROMPT_WORDS))
        if seen(t):
            return 0, t
        for i in range(1, int(max_steps) + 1):
            _stop.check()
            _hold(self.L, "w", pulse)
            time.sleep(pause)
            t = self.text()
            if seen(t):
                return i, t
        return int(max_steps), t

    def walk_to_hourglass_panel(self, max_steps: int = 8, pulse: float = 0.2,
                                initial_text: str | None = None) -> str:
        """从快速移动落地点走 W 小步到沙漏，看到「开启历练/领取奖励」后按 F。

        成功返回面板 OCR（选阶或领奖），失败返回最后的 OCR 文本。
        """
        steps, t = self._walk_steps_to_prompt(max_steps=max_steps, pulse=pulse,
                                              initial_text=initial_text)
        has_panel = any(w in t for w in self.PANEL_WORDS)
        has_prompt = any(w in t for w in self.PROMPT_WORDS)
        if not has_panel and has_prompt:
            if steps:
                self._log(f"小步 W ×{steps} 后看到交互提示，按 F")
            else:
                self._log("已在交互位置，按 F")
            self._tap_f()
            t = self.wait_until(lambda s: any(w in s for w in self.PANEL_WORDS),
                                timeout=3.0, interval=0.35)
        elif has_panel and steps:
            self._log(f"小步 W ×{steps} 后直接出现交互面板")
        elif steps and not has_panel:
            self._log(f"小步 W ×{steps} 后仍未见交互提示")
        return t

    def _open_hourglass_panel(self, initial_text: str | None = None) -> str:
        """首选 W 小步接近；失败才回退旧的沙漏模板/转视角接近。"""
        t = self.walk_to_hourglass_panel(initial_text=initial_text)
        if any(w in t for w in self.PANEL_WORDS):
            return t
        self._log("小步 W 未打开面板 → 回退沙漏模板定位")
        return self.approach_hourglass_and_press_f(budget=2.5) or t

    def approach_hourglass_and_press_f(self, budget: float = 2.5) -> str:
        """到沙漏旁并按 F 打开交互面板；返回面板 OCR，失败返回空串。"""
        t = self.text()
        if any(w in t for w in self.PANEL_WORDS):
            return t
        # 可能已经站在提示圈内：先原地按一次 F，并等面板淡入（最多 2s）
        self._tap_f()
        t = self.wait_until(lambda s: any(w in s for w in self.PANEL_WORDS),
                            timeout=2.0, interval=0.35)
        if any(w in t for w in self.PANEL_WORDS):
            return t
        hit = find_hourglass(self.L.frame())
        if not hit:
            hit = self._back_out_of_hourglass()
        if not hit:
            hit = self._sweep_hourglass()
        if not hit:
            return ""
        hit = self._center_hourglass(hit)
        if not hit:
            return ""
        return self._walk_and_press_f(budget=budget)

    def _back_out_of_hourglass(self, pulses: int = 4, pulse_s: float = 0.25):
        """战斗结束时常站在沙漏原位，光柱在脚下/身边会隐藏；先按 S 后退几步。"""
        g = self.L.g
        for i in range(pulses):
            _stop.check()
            g.key_down("s")
            time.sleep(pulse_s)
            g.key_up("s")
            time.sleep(0.25)
            hit = find_hourglass(self.L.frame())
            if hit:
                self._log(f"沙漏兜底：后退 {i + 1} 步后看到沙漏 score={hit['score']} @x={hit['cx']}")
                return hit
        self._log("沙漏兜底：后退几步后还没看到沙漏，开始转视角扫描")
        return None

    def _sweep_hourglass(self):
        """先看当前画面；不是则小步右转找沙漏，最多转约一圈多。"""
        frame = self.L.frame()
        hit = find_hourglass(frame)
        if hit:
            self._log(f"沙漏兜底：起始视角即命中沙漏 score={hit['score']}")
            return hit
        debug = bool(os.environ.get("SP_TRAIN_DEBUG_SWEEP"))
        if debug:
            try:
                self.L.save("postbattle_sweep_000")
            except Exception:
                pass
        for i in range(CAMERA_SWEEP_MAX_STEPS):
            _stop.check()
            self._rotate_camera(CAMERA_SWEEP_COUNTS)
            time.sleep(0.32)
            frame = self.L.frame()
            if debug:
                try:
                    self.L.save(f"postbattle_sweep_{i + 1:03d}")
                except Exception:
                    pass
            hit = find_hourglass(frame)
            if hit:
                self._log(f"沙漏兜底：右转 {i + 1} 步后命中沙漏 score={hit['score']}")
                return hit
            if (i + 1) % 6 == 0:
                self._log(f"沙漏兜底：已右转 {i + 1} 步，尚未发现沙漏")
        return None

    def _center_hourglass(self, hit, tries: int = 8):
        """根据模板中心与屏幕中心的偏差转视角，把沙漏移到画面中间。"""
        for _ in range(tries):
            _stop.check()
            ex = float(hit.get("cx", HOURGLASS_CENTER_X)) - HOURGLASS_CENTER_X
            if abs(ex) <= HOURGLASS_CENTER_TOL:
                return hit
            counts = camera_turn_counts(ex * 0.75)
            if abs(counts) < 80:
                counts = 80 if ex > 0 else -80
            self._log(f"沙漏兜底：对准 x={hit['cx']} 偏差 {ex:+.0f}px → 转 {counts} counts")
            self._rotate_camera(counts)
            time.sleep(0.30)
            new = find_hourglass(self.L.frame())
            if not new:
                # 可能转过了头：小步回转再看一眼
                self._log("沙漏兜底：对准后暂时丢失模板，回转半步重找")
                self._rotate_camera(-(counts // 2) if abs(counts) >= 2 else (-60 if counts > 0 else 60))
                time.sleep(0.28)
                new = find_hourglass(self.L.frame())
                if not new:
                    return None
            hit = new
        return hit if abs(float(hit.get("cx", 0)) - HOURGLASS_CENTER_X) <= 150 else None

    def _record_settlement(self, t: str, planned_cost: int) -> dict:
        """解析结算页消耗并留存同一次 OCR 快照（原文/框/未遮挡前的帧由 Live.save 脱敏）。"""
        raw_t = str(t or "")
        snap = getattr(self.L, "last_ocr", None)
        items = None
        frame = None
        if isinstance(snap, dict):
            snap_items = snap.get("items")
            if snap_items:
                try:
                    joined = " | ".join(str(h[0]) for h in snap_items)
                except Exception:  # noqa: BLE001
                    joined = None
                if joined is not None and joined == raw_t:
                    items = snap_items
                    frame = snap.get("frame")
        parsed = parse_settlement_reading(raw_t, items)
        reading = parsed.get("reading")
        if not isinstance(reading, int) or isinstance(reading, bool):
            reading = None
        planned_cost = int(planned_cost)
        suspicious = bool(parsed.get("status") != "ok" or not parsed.get("valid_tier")
                          or parsed.get("repaired") or reading != planned_cost)
        info = {"status": str(parsed.get("status") or ""),
                "reason": str(parsed.get("reason") or ""),
                "reading": reading, "valid_tier": bool(parsed.get("valid_tier")),
                "repaired": bool(parsed.get("repaired")),
                "planned_cost": planned_cost, "suspicious": suspicious,
                "ocr_text": raw_t, "items": items,
                "frame": None, "json": None}
        if frame is not None:
            saved = write_settlement_evidence(self.L, frame, raw_t, items, parsed,
                                              planned_cost, suspicious=suspicious)
            info.update(saved)
            if saved.get("frame"):
                self._log("结算取证已保存：", saved.get("json") or saved.get("frame"))
        if suspicious:
            self._log(f"结算消耗读数可疑：OCR={reading!r}（{info['status']}；合法档位仅 30/60），"
                      f"计划 {planned_cost}")
        self.last_settlement_cost = reading
        self.last_settlement = info
        return info

    def claim_reward(self, open_panel: bool = False, cost: int = COST) -> bool:
        """沙漏处领奖：面板选「消耗x30获取奖励」或「消耗x60获取2倍奖励」→ 点右下「领取奖励」→ 处理确认。

        cost=30 单倍 / 60 双倍；选不到对应选项就 ESC 返回 False（不默认点某一个）。
        返回 True 表示面板已处理完（不再显示领奖面板）。
        """
        from sc.vision import Ocr
        cost = 60 if int(cost) == 60 else COST
        self.last_settlement_cost = None
        self.last_settlement = None
        if open_panel:
            t = self.text()
        else:
            self.L.press("f")
            t = self.wait_until(lambda s: "可消耗精力领取" in s or "消耗x30" in s, timeout=5)
        if "可消耗精力领取" not in t and "消耗x30" not in t:
            self._log("领奖面板没出现：", t[:80])
            return False
        st = read_stamina(t)
        self._log(f"领奖面板 精力（选择前）：{st}，计划消耗 {cost}")
        if st is not None and st < cost:
            # 精力不够就别点，否则游戏会弹「精力补充 / 稳定剂」——那是消耗道具，自动化不能碰
            self._log(f"精力不足（{st}<{cost}），关闭领奖面板")
            self.L.press("esc")
            time.sleep(0.5)
            return False
        o = Ocr()
        img = self.L.frame()
        selected = False
        for txt, sc, b in o.read(img, min_score=0.3):
            tt = txt.replace(" ", "")
            if cost == 30:
                hit = "30" in tt and ("获取" in tt or "领取" in tt) and "60" not in tt
            else:
                hit = ("60" in tt and ("获取" in tt or "领取" in tt)
                       and ("2倍" in tt or "双倍" in tt or "两倍" in tt))
            if hit:
                self.L.click(b[0] + b[2] // 2, b[1] + b[3] // 2)
                self._log(f"选中「{txt}」@ ({b[0] + b[2] // 2},{b[1] + b[3] // 2})")
                selected = True
                time.sleep(0.45)
                break
        if not selected:
            self._log(f"领奖面板没找到「消耗x{cost}」选项 → ESC 取消（不默认选档）")
            self.L.press("esc")
            time.sleep(0.5)
            return False
        img = self.L.frame()
        clicked = False
        for txt, sc, b in o.read(img, min_score=0.3):
            if txt.replace(" ", "") == "领取奖励" and b[1] > 450:
                self.L.click(b[0] + b[2] // 2, b[1] + b[3] // 2)
                self._log(f"点右下「领取奖励」@ ({b[0] + b[2] // 2},{b[1] + b[3] // 2})")
                clicked = True
                break
        if not clicked:
            self.L.click(906, 614)
            self._log("没识别到右下「领取奖励」，点固定位置 (906,614)")
        # 第一次读画面留给确认/结算页加载；后续用 wait_until 轮询确认
        time.sleep(0.9)
        t = self.text()
        if "稳定剂" in t or "精力补充" in t or "兑换次数" in t:
            self._log("出现「精力补充/稳定剂」提示 → 取消（不消耗道具）")
            if not self.L.click_text("取消"):
                self.L.press("esc")
            time.sleep(0.5)
            return False
        if "确认" in t or "确定" in t:
            w = self._click_exact_button(("确认", "确定"))
            if not w:
                for w2 in ("确认", "确定"):
                    if self.L.click_text(w2):
                        w = w2
                        break
            if w:
                self._log(f"领奖确认 → {w}")
            time.sleep(0.4)
        # 领奖后出现「历练成功」结算页：获得 / 消耗：30 / 退出历练 / 再来一次
        t = self.wait_until(lambda s: "历练成功" in s, timeout=6)
        if "历练成功" in t:
            self._log("结算页「历练成功」：", t[:180])
            self._record_settlement(t, cost)
            if self.L.click_text("退出历练"):
                self._log("点「退出历练」")
                time.sleep(0.8)
            t = self.text()
        else:
            self._log("领奖结果：", t[:160])
        return "可消耗精力领取" not in t

    def leave_to_world(self, tries: int = 5) -> bool:
        """只在非世界画面按 ESC；世界画面不按（避免把菜单又打开）。"""
        for _ in range(tries):
            t = self.text()
            if "召唤马匹" in t or "功能轮盘" in t:
                return True
            self.L.press("esc")
            time.sleep(1.1)
        t = self.text()
        return "召唤马匹" in t or "功能轮盘" in t

    def _detect_unlocked_stages(self) -> list[str]:
        for _ in range(3):
            stages = detect_unlocked_stages(self.L.frame())
            if stages:
                return stages
            time.sleep(0.4)
        return []

    def choose_stage(self, kind: str, stage: str):
        """读取选阶面板 → 校验/选择阶位。返回 (chosen, '') 或 (None, 错误码)。

        错误码：'stage_locked'（用户选的阶未解锁）、'no_stage'（检测不到已解锁行/选后确认不了）、
        'no_panel'。只点击左侧阶位行，不盲点进入。调用方负责在失败时按 ESC。
        """
        unlocked = self._detect_unlocked_stages()
        self._log(f"选阶面板已解锁阶位：{unlocked}")
        if not unlocked:
            return None, "no_stage"
        if stage in ("auto", "自动", "最高", "自动（最高已解锁）"):
            chosen = unlocked[-1]
        elif stage in STAGES:
            if stage not in unlocked:
                self._log(f"所选「{stage}」在面板里是上锁的（已解锁：{unlocked}）→ 中止")
                return None, "stage_locked"
            chosen = stage
        else:
            return None, "no_stage"
        sname = f"{kind}·{chosen}"
        # 固定行坐标点击（选中行高亮时 OCR 可能读不到左侧文字，所以不依赖 OCR 点阶位）
        xy = STAGE_XY[chosen]
        self._log(f"选择阶位「{sname}」@ {xy}")
        self.L.click(*xy)
        # 点完确认标题即可，不先固定睡 1.0s 再查三次
        t = self.wait_until(lambda s: sname in s, timeout=2.5, interval=0.2)
        ok = sname in t
        if not ok:
            # 兜底再用 OCR 点一次左侧文字（可能刚才的点击落在转场动画里）
            if self.L.click_text(sname, region=(0, 60, 360, 460)):
                t = self.wait_until(lambda s: sname in s, timeout=2.0, interval=0.2)
                ok = sname in t
        if not ok:
            self._log(f"点了阶位行但面板标题没出现「{sname}」→ 中止（不使用默认档）")
            return None, "no_stage"
        return chosen, ""

    def enter_battle(self, kind="实战锻炼", stage="一阶", claim_only: bool = False,
                     ignore_stamina: bool = False, cost: int = COST,
                     category: str | None = None) -> str:
        """从任意非战斗界面走到战斗开始。返回 'battle' / 'confirm' / 错误原因。

        kind = DUNGEONS 里的副本名（如 实战锻炼 / 燃烧实验 / 狼王的狩猎…）；
        category 不传则按 KIND_CATEGORY 自动判断。
        """
        cost = 60 if int(cost) == 60 else COST
        category = category or KIND_CATEGORY.get(kind)
        if kind not in SUPPORTED_KINDS or category not in DUNGEONS or kind not in DUNGEONS[category]:
            self._log(f"历练：不支持的副本「{kind}」（分类 {category}）；只支持 4 类 24 个普通副本")
            return "kind_unsupported"
        if not self.goto_todo_lilian(category):
            return "no_todo"
        if not self._click_dungeon_card(kind):
            return "no_card"
        t = self.wait_until(
            lambda s: "快速移动" in s or ("追踪" in s and "前往" in s and "消耗精力" in s),
            timeout=10)
        if "快速移动" not in t and "追踪" in t and "前往" in t:
            # 例：日常筹备的 动机分析/资金筹集，地图只有「前往/追踪」，需要先手动跑到入口
            self._log(f"历练：{kind} 没有「快速移动」（只有 前往/追踪，需手动跑图解锁）→ 跳过")
            self.leave_to_world()
            return "no_quickmove"
        if "快速移动" not in t and "前往" in t and "消耗精力" in t:
            # 个别入口先出详情页（右下「前往」），点完再到地图
            self._log("出现详情页，点右下「前往」")
            self.L.click_text("前往", region=(1000, 700, 400, 180))
            t = self.wait_until(lambda s: "快速移动" in s or ("追踪" in s and "前往" in s), timeout=12)
        if "快速移动" not in t:
            self._log("历练：没到支持快速移动的地图页", t[:80])
            self.leave_to_world()
            return "no_map"
        self.L.click_text("快速移动")
        # 有的入口会弹确认框（例：「是否快速移动到距离最近的思维图钉处并追踪目标？」）
        t = self.wait_until(lambda s: "召唤马匹" in s or "功能轮盘" in s or "是否快速移动" in s, timeout=8)
        if "是否快速移动" in t:
            w = self._click_exact_button(("确认", "确定", "是"))
            if w:
                self._log(f"快速移动确认框 → {w}")
            else:
                for w2 in ("确认", "确定", "是"):
                    if self.L.click_text(w2, region=(500, 380, 600, 300)):
                        self._log(f"快速移动确认框 → {w2}")
                        break
                else:
                    self.L.g.click(768, 560)
                    self._log("快速移动确认框 → 点中心")
        t = self.wait_until(lambda s: "召唤马匹" in s or "功能轮盘" in s, timeout=30)
        if "召唤马匹" not in t and "功能轮盘" not in t:
            self._log("历练：快速移动后没落地")
            return "no_landing"
        # 快速移动落地点：优先 W 小步 + OCR 找「开启历练/领取奖励」提示，再按 F；
        # 小步走不到时才回退旧的沙漏模板/转视角方案（兜底）。
        def is_panel(txt: str) -> bool:
            return any(w in txt for w in self.PANEL_WORDS)

        def is_claim_panel(txt: str) -> bool:
            return ("可消耗精力领取" in txt or "消耗x30" in txt or "消耗x60" in txt)

        if not is_panel(t):
            self._log("沙漏交互：先用小步 W + OCR 找提示，再按 F")
            t = self._open_hourglass_panel(initial_text=t) or t
        if not is_panel(t):
            self._log("历练：走近并按 F 后没出现选阶/领奖面板", t[:80])
            return "no_panel"

        if is_claim_panel(t):
            self._log(f"沙漏处有未领奖励 → 先领（消耗 {cost} 精力）")
            claimed = self.claim_reward(open_panel=True, cost=cost)
            if not claimed:
                self._log("历练：领奖未完成 → 中止本次进入")
                return "claim_failed"
            if claim_only:
                return "claimed"
            # 领奖后仍在沙漏旁；重新用小步 W + F 打开选阶面板
            t = self._open_hourglass_panel() or self.text()
            if is_claim_panel(t) and "进入历练" not in t:
                self._log("历练：领奖后再次出现领奖面板，关闭并中止")
                self.L.press("esc")
                time.sleep(0.8)
                return "no_reward"
        elif claim_only:
            self._log("没有待领奖励（打开的是选阶面板）")
            self.L.press("esc")
            time.sleep(0.8)
            return "no_reward"
        if "进入历练" not in t:
            self._log("历练：面板不是选阶面板", t[:80])
            return "no_panel"
        st = read_stamina(t)
        self._log(f"选阶面板 精力：{st}")
        if st is not None and st < cost and not ignore_stamina:
            self._log(f"历练：精力不足（{st}<{cost}），不进入")
            self.L.press("esc")
            return "no_stamina"
        chosen, err = self.choose_stage(kind, stage)
        if err:
            self._log(f"历练：阶位选择失败（{err}，请求 {stage}）→ 中止，不使用默认档")
            self.L.press("esc")
            time.sleep(0.9)
            return err
        self._log(f"已选阶位：{chosen}")
        self.L.click_text("进入历练", region=(1100, 720, 380, 140))
        # 消耗确认（若有）或直接进战斗；缩短固定等待，每 0.25s 看一眼是否已进 HUD
        end = time.time() + 30
        while time.time() < end:
            time.sleep(0.25)
            t = self.text()
            if "确认" in t and "取消" in t:
                self._log("出现消耗确认框")
                w = self._click_exact_button(("确认", "确定"))
                if not w:
                    for w2 in ("确认", "确定"):
                        if self.L.click_text(w2, region=(600, 400, 400, 250)):
                            w = w2
                            break
                if w:
                    self._log(f"消耗确认 → {w}")
                continue
            if TIMER_RE.search(t) or ("击败所有敌人" in t):
                return "battle"
            if "召唤马匹" in t or "功能轮盘" in t:
                # 还没点进战斗就回到世界 = 没进成
                continue
        if "进入历练" in t:
            return "panel_still"
        return "unknown"

    def fight(self, max_seconds=180.0, strategy=None, reactive=False, dump_dir=None, simple_mode=True):
        from tasks.autofight import AutoFight
        af = AutoFight(self.L.g, script_path=strategy, log=self.log, reactive=reactive,
                       simple_mode=simple_mode)
        af.dump_dir = dump_dir
        if simple_mode:
            # 历练 HUD 有明确「击败所有敌人 n/n」，目标数满即可结束，不必等通用 12s 空窗
            return af.run_simple(max_seconds, finish_on_done=True)
        return af.run(max_seconds, finish_on_done=True)

    def settle_observe(self, n=4, interval=0.8):
        """战斗刚结束：连拍 settle_*.png + OCR，用来认「结算 / 领取奖励」界面。"""
        for i in range(n):
            t = self.text()
            try:
                self.L.save(f"settle_{i}")
            except Exception:
                pass
            self._log(f"settle{i}: {t[:220]}")
            time.sleep(interval)

    def leave_battle_to_world(self, timeout=20.0) -> bool:
        """战斗结束后：处理结算页（点领取/确认/空白）等它回世界。"""
        end = time.time() + timeout
        clicked = 0
        while time.time() < end:
            t = self.text()
            if "召唤马匹" in t or "功能轮盘" in t:
                return True
            for w in ("领取奖励", "领取", "确认", "完成", "继续", "退出"):
                if w in t and self.L.click_text(w):
                    clicked += 1
                    time.sleep(0.4)
                    break
            else:
                if "击败所有敌人" not in t:
                    self.L.g.click(768, 500)   # 点空白/画面中央跳过结算
            time.sleep(0.35)
        t = self.text()
        return "召唤马匹" in t or "功能轮盘" in t

    def run(self, kind="实战锻炼", stage="一阶", runs=1, max_fight=180.0,
            strategy=None, reactive=False, dry=False, dump_dir=None, simple_mode=True,
            cost: int = COST, category: str | None = None, ensure_settings: bool = False,
            plan: dict | None = None, start_stamina: int | None = None):
        """跑历练计划（旧单副本参数或多副本 plan）。返回 dict(summary)。

        不传 plan 时把 kind/stage/runs/cost 当成一条「固定次数」计划，旧用法和返回值
        保持兼容（results 仍按轮平铺，如 ["finished", "claim:claimed"]）。
        plan 为 tasks.stamina_plan 的结构：entries 顺序=优先级；fixed 条目按 runs 次，
        auto 条目用当前精力算（runs 为上限），扣除 reserve；固定条目优先占预算，
        自动条目只花剩余额度。读不到精力时 auto 计划 0 次（安全回退），fixed 沿用
        旧行为（面板/每轮再守卫）。on_short/on_fail 决定不足/失败时停止还是跳过条目。
        """
        results = []
        claimed_costs = []
        claimed_cost_evidence = []
        t0 = time.time()
        mode_checked = None
        if plan is None:
            legacy = {"category": category or KIND_CATEGORY.get(kind) or "日常筹备",
                      "kind": kind, "stage": stage, "runs": runs, "cost": cost,
                      "mode": "fixed"}
            plan = sp.normalize_plan({"entries": [legacy]})
        else:
            plan = sp.normalize_plan(plan)
        entries_all = plan["entries"]
        enabled_idx = [i for i, e in enumerate(entries_all) if e.get("enabled", True)]
        first = entries_all[enabled_idx[0]] if enabled_idx else entries_all[0]
        legacy_cost = 60 if int(first["cost"]) == 60 else COST
        bad = []
        for i in enabled_idx:
            e = entries_all[i]
            if (e["kind"] not in SUPPORTED_KINDS or e["category"] not in DUNGEONS
                    or e["kind"] not in DUNGEONS[e["category"]]):
                bad.append(e)
        if bad:
            b = bad[0]
            msg = (f"历练：不支持的副本「{b['kind']}」（分类 {b['category']}）；"
                   "只支持 日常筹备/潜质探索/行装整顿/手法积累 的 24 个普通副本，重案回顾暂不支持")
            self._log(msg)
            return {"results": ["kind_unsupported"], "stamina_before": read_stamina(self.text()),
                    "elapsed": round(time.time() - t0, 1), "error": msg, "entries": []}
        if simple_mode and ensure_settings and not dry:
            from tasks.game_settings import ensure_simple_mode
            ms = ensure_simple_mode(self.L, enable=True, log=self._log)
            if not ms.get("ok"):
                msg = "简化模式自检未通过：" + str(ms.get("summary", ""))
                self._log(msg + " → 中止历练（避免按错误模式开打）")
                return {"results": ["mode_unverified"], "stamina_before": None,
                        "elapsed": round(time.time() - t0, 1), "error": msg, "mode": ms,
                        "entries": []}
            self._log("战斗设置自检通过：" + str(ms.get("summary", "")))
            mode_checked = ms
        elif simple_mode and not dry:
            self._log("战斗设置：默认不调整（沿用当前游戏设置，不进入设置页；"
                      "需要自动切换时请在任务页勾选或点「检查并开启简化模式+辅助」）")
        t = self.text()
        st = read_stamina(t)
        if st is None and start_stamina is not None:
            try:
                st = int(start_stamina)
            except (TypeError, ValueError):
                st = None
        has_auto = any(entries_all[i]["mode"] in ("auto", "auto60")
                       for i in enabled_idx)
        if has_auto and st is None and not dry:
            try:
                from tasks import hub
                val = hub.read_stamina(self.L, log=self._log)
            except Exception as e:  # noqa: BLE001
                val = None
                self._log(f"自动次数：读取精力异常（{e}）")
            if val is not None:
                st = int(val)
                self._log(f"自动次数：F2 历练页读到当前精力 {st}/{STAMINA_CAP}")
            else:
                self._log("自动次数：读不到当前精力 → 自动条目按 0 次处理（安全回退）")
        stamina_before = st
        alloc = sp.allocate(plan, st)
        budget_note = ""
        if alloc.get("planned_budget", alloc["planned_cost"]) != alloc["planned_cost"]:
            budget_note = f"（按 60 精力/轮规划的预算额度 {alloc['planned_budget']} 精力）"
        self._log(f"历练计划：{len(enabled_idx)} 条启用，计划 {alloc['planned_runs']} 轮，"
                  f"预计消耗 {alloc['planned_cost']} 精力{budget_note}，当前精力 {st}，保留 {plan['reserve']}；"
                  f"不足={plan['on_short']}，失败={plan['on_fail']}")
        if dry:
            r = self.enter_battle(kind=first["kind"], stage=first["stage"],
                                  cost=first["cost"], category=first["category"])
            return {"dry": True, "enter": r, "results": [], "stamina_before": st,
                    "planned_cost": alloc["planned_cost"]}
        entry_results = []
        stop_reason = ""
        for ei, e in enumerate(entries_all):
            info = alloc["entries"][ei]
            er = {"index": ei, "category": e["category"], "kind": e["kind"],
                  "stage": e["stage"], "mode": e["mode"], "cost": e["cost"],
                  "budget_cost": int(info.get("budget_cost") or sp.budget_per_round(e)),
                  "runs_requested": e["runs"], "planned": int(info.get("planned", 0)),
                  "done": 0, "claimed": 0, "cost_settled": 0,
                  "status": "pending", "reason": info.get("reason", "")}
            entry_results.append(er)
            if not e["enabled"]:
                er["status"] = "disabled"
                er["reason"] = "disabled"
                continue
            planned = int(info.get("planned", 0))
            if planned <= 0:
                reason = info.get("reason") or "insufficient"
                er["status"] = "skipped"
                er["reason"] = reason
                self._log(f"条目 {ei + 1} {e['category']}·{e['kind']}·{e['stage']} 跳过：{reason}")
                if plan["on_short"] == "skip":
                    continue
                stop_reason = reason
                break
            t = self.text()
            st_now = read_stamina(t)
            avail = sp.effective_stamina(st_now, plan["reserve"]) if st_now is not None else None
            unit = int(info.get("budget_cost") or sp.budget_per_round(e))
            if e["mode"] in ("auto", "auto60") and avail is not None:
                allowed = min(planned, avail // unit)
                if allowed <= 0:
                    er["status"] = "skipped"
                    er["reason"] = "insufficient"
                    self._log(f"条目 {ei + 1} 精力不足（可用 {avail}，每轮预算 {unit}） → 跳过本条")
                    if plan["on_short"] == "skip":
                        continue
                    stop_reason = "insufficient"
                    break
                planned = allowed
                er["planned"] = planned
            elif e["mode"] == "fixed" and avail is not None and avail < e["cost"] * planned:
                er["status"] = "skipped"
                er["reason"] = "insufficient"
                self._log(f"条目 {ei + 1} 可用精力不足以完成固定 {planned} 轮 → 不开始")
                if plan["on_short"] == "skip":
                    continue
                stop_reason = "insufficient"
                break
            if e["mode"] == "auto60":
                rule_txt = f"自动最高（按 {unit} 精力/轮预算，实际领奖每轮扣 {e['cost']}）"
            elif e["mode"] == "auto":
                rule_txt = "自动"
            else:
                rule_txt = "固定"
            self._log(f"条目 {ei + 1}/{len(enabled_idx)}：{e['category']}·{e['kind']}·{e['stage']} "
                      f"{rule_txt} {planned} 轮")
            entry_short = False
            entry_failed = False
            entry_reason = ""
            for i in range(planned):
                _stop.check()
                t = self.text()
                st_round = read_stamina(t)
                avail_round = (sp.effective_stamina(st_round, plan["reserve"])
                               if st_round is not None else None)
                if avail_round is not None and avail_round < unit:
                    entry_short = True
                    entry_reason = "insufficient"
                    need_txt = (f"{unit}（按 60 精力/轮自动预算）"
                                if e["mode"] == "auto60" else str(unit))
                    self._log(f"条目 {ei + 1} 第 {i + 1}/{planned} 轮：可用精力 "
                              f"{avail_round}<{need_txt} → 不再进入")
                    break
                r = self.enter_battle(kind=e["kind"], stage=e["stage"], cost=e["cost"],
                                      category=e["category"])
                self._log(f"条目 {ei + 1} 第 {i + 1}/{planned} 轮进入结果：{r}")
                if r != "battle":
                    results.append(r)
                    if r == "no_stamina":
                        entry_short = True
                        entry_reason = "no_stamina"
                    else:
                        entry_failed = True
                        entry_reason = r
                    break
                res = self.fight(max_seconds=max_fight, strategy=strategy, reactive=reactive,
                                 dump_dir=dump_dir, simple_mode=simple_mode)
                self._log(f"条目 {ei + 1} 第 {i + 1}/{planned} 轮 AutoFight：{res}")
                results.append(res)
                if res == "stopped":
                    entry_failed = True
                    entry_reason = "stopped"
                    stop_reason = "stopped"
                    break
                if res == "finished":
                    er["done"] += 1
                if res != "finished":
                    entry_failed = True
                    entry_reason = str(res or "fight_failed")
                    self._log("战斗未正常完成，停止本条（不继续白耗）")
                    break
                ok = self.leave_battle_to_world()
                self._log(f"条目 {ei + 1} 第 {i + 1}/{planned} 轮回到世界：{ok}")
                if not ok:
                    entry_failed = True
                    entry_reason = "no_world"
                    break
                # 每轮打完立刻领奖：不领就再开一轮的话，上一轮的奖励会丢（实测：多轮时只领到最后一轮）。
                # 战后直接回菜单重新传送到同一沙漏点，再用小步 W + F 开面板
                # （2026-12-25：原地按 F/S/W 找沙漏又慢又常失败，已移除）。
                try:
                    r2 = self.enter_battle(kind=e["kind"], stage=e["stage"], claim_only=True,
                                           cost=e["cost"], category=e["category"])
                    self._log(f"条目 {ei + 1} 第 {i + 1}/{planned} 轮领奖：{r2}")
                    results.append(f"claim:{r2}")
                except _stop.StopRequested:
                    raise
                except Exception as exc:  # noqa: BLE001
                    self._log(f"条目 {ei + 1} 第 {i + 1}/{planned} 轮领奖异常：{exc}")
                    r2 = "error"
                    results.append("claim:error")
                if r2 == "claimed":
                    er["claimed"] += 1
                    expected_cost = int(e["cost"])
                    info = getattr(self, "last_settlement", None)
                    if isinstance(info, dict):
                        reading = info.get("reading")
                        if not isinstance(reading, int) or isinstance(reading, bool):
                            reading = None
                        trusted = bool(info.get("valid_tier")) and reading in LEGAL_COST_TIERS
                        # A trusted legal-tier OCR reading is authoritative for the
                        # amount charged; an anomalous/missing reading is only a
                        # provisional expected cost that the runner must confirm
                        # against the measured stamina delta.
                        c_cost = reading if trusted else expected_cost
                        ev = {"entry": ei, "round": i + 1, "expected": expected_cost,
                              "reading": reading, "trusted": trusted,
                              "repaired": bool(info.get("repaired")),
                              "status": str(info.get("status") or ("ok" if trusted else "untrusted")),
                              "suspicious": bool(info.get("suspicious")),
                              "frame": info.get("frame"), "evidence_json": info.get("json")}
                    else:
                        # Legacy/monkeypatched callers that only set last_settlement_cost.
                        sc_cost = getattr(self, "last_settlement_cost", None)
                        if isinstance(sc_cost, int) and not isinstance(sc_cost, bool):
                            reading = sc_cost
                            trusted = reading in LEGAL_COST_TIERS
                            c_cost = reading if trusted else expected_cost
                            status = "legacy_ok" if trusted else "legacy_invalid"
                        else:
                            reading, trusted, c_cost, status = None, False, expected_cost, "legacy_missing"
                        ev = {"entry": ei, "round": i + 1, "expected": expected_cost,
                              "reading": reading, "trusted": trusted,
                              "repaired": False, "status": status,
                              "suspicious": not trusted,
                              "frame": None, "evidence_json": None}
                    claimed_costs.append(c_cost)
                    claimed_cost_evidence.append(ev)
                    er["cost_settled"] += c_cost
                else:
                    entry_failed = True
                    entry_reason = f"claim:{r2}"
                    self._log("领奖未成功，停止本条（避免继续消耗）")
                    break
                # 领奖后只留 UI 收尾缓冲；下一轮进入前的状态判断会自行轮询
                time.sleep(0.3)
            if stop_reason == "stopped":
                er["status"] = "stopped"
                er["reason"] = "stopped"
                break
            if entry_short:
                er["status"] = "short"
                er["reason"] = entry_reason
                self._log(f"条目 {ei + 1} 精力不足结束：{entry_reason}，"
                          f"已完成 {er['done']}/{planned} 轮")
                if plan["on_short"] == "skip":
                    continue
                stop_reason = entry_reason
                break
            if entry_failed:
                er["status"] = "failed"
                er["reason"] = entry_reason
                self._log(f"条目 {ei + 1} 失败：{entry_reason}，"
                          f"已完成 {er['done']}/{planned} 轮")
                if plan["on_fail"] == "skip":
                    continue
                stop_reason = entry_reason
                break
            er["status"] = "ok"
        self._log(f"历练结束，用时 {time.time() - t0:.0f}s，结果 {results}")
        out = {"results": results, "stamina_before": stamina_before,
               "elapsed": round(time.time() - t0, 1), "cost": legacy_cost,
               "claimed_costs": claimed_costs,
               "claimed_cost_evidence": claimed_cost_evidence,
               "planned_cost": alloc["planned_cost"],
               "planned_budget": alloc.get("planned_budget", alloc["planned_cost"]),
               "planned_runs": alloc["planned_runs"],
               "runs_done": sum(er["done"] for er in entry_results),
               "claims": sum(er["claimed"] for er in entry_results),
               "entries": entry_results, "stop_reason": stop_reason,
               "reserve": plan["reserve"], "on_short": plan["on_short"],
               "on_fail": plan["on_fail"]}
        if mode_checked is not None:
            out["mode"] = mode_checked
        return out


def run_training(g=None, kind="实战锻炼", stage="一阶", runs=1, max_fight=180.0,
                 strategy=None, reactive=False, dry=False, log=None, dump_dir=None,
                 simple_mode=True, cost: int = COST, category: str | None = None,
                 ensure_settings: bool = False, plan: dict | None = None,
                 start_stamina: int | None = None):
    from sc.live import Live
    L = Live(game=g) if g is not None else Live()
    tr = Trainer(L, log=log)
    return tr.run(kind=kind, stage=stage, runs=runs, max_fight=max_fight,
                  strategy=strategy, reactive=reactive, dry=dry, dump_dir=dump_dir,
                  simple_mode=simple_mode, cost=cost, category=category,
                  ensure_settings=ensure_settings, plan=plan,
                  start_stamina=start_stamina)
