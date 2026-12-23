"""历练（刷精力）自动化。

已实测的导航链路（2026-12-17，1538x870 基准帧）：
  ESC 菜单 → 双击「待办事项」→ 点「历练」页签 → 点子页签「日常筹备」
  → 三张卡片的「前往」：实战锻炼 (699,371) / 动机分析 (1003,371) / 资金筹集 (1307,371)，各 30 精力
  → 地图页点「快速移动」→ 落地（世界按键提示出现）→ 按住 W ≈0.85s 走近沙漏光柱
  → OCR 出现「开启历练」→ 按 F → 选阶面板（一阶…六阶）→ 点「进入历练」
  → 进入限时 2:30 的战斗：**进入不扣精力**（HUD：`Esc | 02:27.33 | 击败所有敌人：0/10 | 锁定 | 化解 | 闪避Shift`）
  → 战斗交给 tasks.autofight.AutoFight；10/10 后直接回世界（没有结算页，实测）
  → 回世界后原地领奖（2026-12-22 实机）：先按 F；站在沙漏光柱里时提示/光柱会隐藏，
    后退 S 离开再原路小步 W 走回、每步按 F，走到触发圈时打开面板（不重新传送）
    → 面板「可消耗精力领取对应奖励 | 消耗x30获取奖励 | 消耗x60获取2倍奖励 | 放弃奖励 | 领取奖励」
    → 选中 x30 → 点右下「领取奖励」→ 「历练成功」结算页（获得/消耗：30/退出历练/再来一次）→ 点「退出历练」回世界
  → **在 ∞（沙漏）处选「消耗x30」才扣 30 精力**（也才计入城中漫游「累计消耗150点精力」；
     选 x60 是双倍奖励，自动化只选 x30；进入战斗本身不扣精力）
  → 战斗设置默认不调整：只在显式 ensure_settings=True / 勾选任务页选项时才进设置页

安全约定：
  * 默认只跑 1 轮；每轮开始前用 OCR 读「N/240」精力，< 30 就不进（领奖要 30）。
  * 选项（选阶）默认「一阶」（最低难度）；需要别的档用 stage 参数。
  * 进入战斗后如果 AutoFight 返回 not_combat/timeout，直接结束并在结果里说明。
"""
from __future__ import annotations

import os
import re
import time

from sc import stop as _stop
from sc import w32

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

# ---- 战后原地领奖：沙漏模板 + 视角/走位（思路参考 BetterGI AutoDomain）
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

    def __init__(self, live, log=None):
        self.L = live
        self.log = log or live.log
        self.last_settlement_cost = None

    def _log(self, *a):
        """多参数日志：兼容 GUI 的单参数 log 回调。"""
        try:
            self.log(" ".join(str(x) for x in a))
        except Exception:
            pass

    # ---- 文本
    def text(self):
        return self.L.text()

    def wait_until(self, pred, timeout=10.0, interval=0.8):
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
            time.sleep(1.1)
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
        t = self.wait_until(lambda s: "城中漫游" in s or "作战范式" in s, timeout=8)
        if "城中漫游" not in t and "作战范式" not in t:
            self._log("历练：没打开待办事项页")
            return False
        self.L.click_text("历练", region=(400, 150, 300, 90))
        self.wait_until(lambda s: "培养目标" in s or "日常筹备" in s, timeout=6)
        # 左侧分类列表（y 250..680）；先等页面切到目标分类
        self.L.click_text(category, region=(0, 250, 360, 440))
        time.sleep(0.9)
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

    # ---- 战后原地视角/走位领奖（BetterGI 思路）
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
                self._log(f"战后原地：后退 {i + 1} 步后看到沙漏 score={hit['score']} @x={hit['cx']}")
                return hit
        self._log("战后原地：后退几步后还没看到沙漏，开始转视角扫描")
        return None

    def _sweep_hourglass(self):
        """先看当前画面；不是则小步右转找沙漏，最多转约一圈多。"""
        frame = self.L.frame()
        hit = find_hourglass(frame)
        if hit:
            self._log(f"战后原地：起始视角即命中沙漏 score={hit['score']}")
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
                self._log(f"战后原地：右转 {i + 1} 步后命中沙漏 score={hit['score']}")
                return hit
            if (i + 1) % 6 == 0:
                self._log(f"战后原地：已右转 {i + 1} 步，尚未发现沙漏")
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
            self._log(f"战后原地：对准 x={hit['cx']} 偏差 {ex:+.0f}px → 转 {counts} counts")
            self._rotate_camera(counts)
            time.sleep(0.30)
            new = find_hourglass(self.L.frame())
            if not new:
                # 可能转过了头：小步回转再看一眼
                self._log("战后原地：对准后暂时丢失模板，回转半步重找")
                self._rotate_camera(-(counts // 2) if abs(counts) >= 2 else (-60 if counts > 0 else 60))
                time.sleep(0.28)
                new = find_hourglass(self.L.frame())
                if not new:
                    return None
            hit = new
        return hit if abs(float(hit.get("cx", 0)) - HOURGLASS_CENTER_X) <= 150 else None

    def claim_after_battle(self, cost: int = COST, category: str | None = None):
        """战斗结束回世界后：原地退开、再走回沙漏，每步按 F，不重新传送。

        实机（2026-12-22）：战斗结束站在沙漏中心，光柱和交互提示都隐藏；后退约 3s
        再原路走回，第 10 个 0.25s 步按 F 打开领奖面板。成功返回 "claimed"；
        后退/走回/视角找沙漏都失败时返回 None，调用方回退旧菜单→快速移动流程。
        """
        self._log("== 战后原地领奖（退开再走回 + 按 F）==")
        try:
            self.L.g.ensure_foreground()
        except Exception:
            pass
        def is_claim_panel(txt: str) -> bool:
            return ("可消耗精力领取" in txt or "消耗x30" in txt or "消耗x60" in txt)

        def finish_panel(txt: str):
            if not txt:
                return None
            if not is_claim_panel(txt):
                self._log("战后原地：打开的是选阶面板而不是领奖面板 → ESC 回退")
                self.L.press("esc")
                time.sleep(0.8)
                return None
            self._log("战后原地：已打开领奖面板 → 选择档位并领取")
            try:
                self.L.save("postbattle_reward_panel")
            except Exception:
                pass
            ok = self.claim_reward(open_panel=True, cost=cost)
            return "claimed" if ok else None

        try:
            # 1) 战斗刚结束时人在沙漏中心，光柱/提示会隐藏：先原地按 F 试一次
            self._log("战后原地：先原地按 F 试一次")
            self._tap_f()
            t = self.wait_until(lambda s: any(w in s for w in self.PANEL_WORDS),
                                timeout=1.2, interval=0.35)
            if not any(w in t for w in self.PANEL_WORDS):
                # 2) 后退离开光柱，再原路小步走回；每步按 F（本次实测第 10 步开领奖面板）
                self._log("战后原地：后退离开沙漏中心，每步按 F")
                p = self._walk_dir_press_f("s", 3.0, pulse=0.25)
                if not p:
                    self._log("战后原地：原路按 W 走回沙漏，每步按 F")
                    p = self._walk_dir_press_f("w", 5.0, pulse=0.25)
                if not p:
                    # 3) 后退/走回都没开面板：再用沙漏模板找位置做一次视角/走位兜底
                    self._log("战后原地：后退与走回未开面板，转视角找沙漏兜底")
                    hit = self._sweep_hourglass()
                    if hit:
                        hit = self._center_hourglass(hit)
                    if hit:
                        try:
                            self.L.save("postbattle_hourglass_centered")
                        except Exception:
                            pass
                        p = self._walk_and_press_f(budget=2.5)
                t = p
            if not any(w in t for w in self.PANEL_WORDS):
                self._log("战后原地：未打开领奖面板 → 回退菜单重进领奖")
                return None
            return finish_panel(t)
        except _stop.StopRequested:
            raise
        except Exception as e:  # noqa: BLE001
            self._log("战后原地领奖异常：", repr(e))
            return None

    def claim_reward(self, open_panel: bool = False, cost: int = COST) -> bool:
        """沙漏处领奖：面板选「消耗x30获取奖励」或「消耗x60获取2倍奖励」→ 点右下「领取奖励」→ 处理确认。

        cost=30 单倍 / 60 双倍；选不到对应选项就 ESC 返回 False（不默认点某一个）。
        返回 True 表示面板已处理完（不再显示领奖面板）。
        """
        from sc.vision import Ocr
        cost = 60 if int(cost) == 60 else COST
        self.last_settlement_cost = None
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
            time.sleep(0.8)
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
                time.sleep(0.7)
                break
        if not selected:
            self._log(f"领奖面板没找到「消耗x{cost}」选项 → ESC 取消（不默认选档）")
            self.L.press("esc")
            time.sleep(0.8)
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
        time.sleep(1.4)
        t = self.text()
        if "稳定剂" in t or "精力补充" in t or "兑换次数" in t:
            self._log("出现「精力补充/稳定剂」提示 → 取消（不消耗道具）")
            if not self.L.click_text("取消"):
                self.L.press("esc")
            time.sleep(0.8)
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
            time.sleep(1.0)
        # 领奖后出现「历练成功」结算页：获得 / 消耗：30 / 退出历练 / 再来一次
        t = self.wait_until(lambda s: "历练成功" in s, timeout=6)
        if "历练成功" in t:
            self._log("结算页「历练成功」：", t[:180])
            m = re.search(r"消耗[:：]?\s*(\d{1,3})", t.replace(" ", ""))
            if m:
                self.last_settlement_cost = int(m.group(1))
            if self.L.click_text("退出历练"):
                self._log("点「退出历练」")
                time.sleep(1.5)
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
        time.sleep(1.0)
        ok = False
        for _ in range(3):
            t = self.text()
            if sname in t:
                ok = True
                break
            time.sleep(0.5)
        if not ok:
            # 兜底再用 OCR 点一次左侧文字（可能刚才是转场动画）
            if self.L.click_text(sname, region=(0, 60, 360, 460)):
                time.sleep(1.0)
                t = self.text()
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
        # 到沙漏前后：交互提示在站进光柱后会消失，触发圈也很窄。参考 BetterGI
        # WalkToPressF：小步靠近并每步按 F，直接等选阶/领奖面板出现，不再先读提示。
        def is_panel(txt: str) -> bool:
            return any(w in txt for w in self.PANEL_WORDS)

        def is_claim_panel(txt: str) -> bool:
            return ("可消耗精力领取" in txt or "消耗x30" in txt or "消耗x60" in txt)

        if not is_panel(t):
            self._log("沙漏交互：小步靠近并按 F 打开面板")
            t = self.approach_hourglass_and_press_f(budget=2.5) or t
        if not is_panel(t):
            # 极少数画面 OCR 认不出：保留旧版“盲走等提示再按 F”兜底
            for _i in range(12):
                _hold(self.L, "w", 0.2)
                time.sleep(0.35)
                t = self.text()
                if "开启历练" in t or "领取奖励" in t:
                    break
            if "开启历练" in t or "领取奖励" in t:
                self._tap_f()
                t = self.wait_until(is_panel, timeout=4.0, interval=0.4)
        if not is_panel(t):
            self._log("历练：走近并按 F 后没出现选阶/领奖面板", t[:80])
            return "no_panel"

        if is_claim_panel(t):
            self._log(f"沙漏处有未领奖励 → 先领（消耗 {cost} 精力）")
            self.claim_reward(open_panel=True, cost=cost)
            if claim_only:
                return "claimed"
            # 领奖后仍在沙漏旁；小步靠近并按 F 打开选阶面板
            t = self.approach_hourglass_and_press_f(budget=2.5) or self.text()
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
        # 消耗确认（若有）或直接进战斗
        end = time.time() + 30
        while time.time() < end:
            time.sleep(0.9)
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
            return af.run_simple(max_seconds)
        return af.run(max_seconds)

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
                    time.sleep(0.8)
                    break
            else:
                if "击败所有敌人" not in t:
                    self.L.g.click(768, 500)   # 点空白/画面中央跳过结算
            time.sleep(1.0)
        t = self.text()
        return "召唤马匹" in t or "功能轮盘" in t

    def run(self, kind="实战锻炼", stage="一阶", runs=1, max_fight=180.0,
            strategy=None, reactive=False, dry=False, dump_dir=None, simple_mode=True,
            cost: int = COST, category: str | None = None, ensure_settings: bool = False):
        """跑 N 轮历练。返回 dict(summary)。dry=True 只导航到选阶面板前（当前实现仍会进入战斗，勿用）。

        kind = 4 类 24 个普通副本之一；category 可省略（自动按副本名归类）。
        cost=30 单倍 / 60 双倍（每轮领奖扣对应精力）。
        simple_mode=True 用简化模式 AutoFight（默认）；ensure_settings=False（默认）
        不进入游戏设置、不修改任何战斗选项，按游戏当前设置直接开打。只有显式
        ensure_settings=True 才先自检并开启「简化模式 + 五项辅助」。
        """
        results = []
        claimed_costs = []
        t0 = time.time()
        mode_checked = None
        cost = 60 if int(cost) == 60 else COST
        category = category or KIND_CATEGORY.get(kind)
        if kind not in SUPPORTED_KINDS or category not in DUNGEONS or kind not in DUNGEONS[category]:
            msg = (f"历练：不支持的副本「{kind}」（分类 {category}）；"
                   "只支持 日常筹备/潜质探索/行装整顿/手法积累 的 24 个普通副本，重案回顾暂不支持")
            self._log(msg)
            return {"results": ["kind_unsupported"], "stamina_before": read_stamina(self.text()),
                    "elapsed": round(time.time() - t0, 1), "error": msg}
        if simple_mode and ensure_settings and not dry:
            from tasks.game_settings import ensure_simple_mode
            ms = ensure_simple_mode(self.L, enable=True, log=self._log)
            if not ms.get("ok"):
                msg = "简化模式自检未通过：" + str(ms.get("summary", ""))
                self._log(msg + " → 中止历练（避免按错误模式开打）")
                return {"results": ["mode_unverified"], "stamina_before": None,
                        "elapsed": round(time.time() - t0, 1), "error": msg, "mode": ms}
            self._log("战斗设置自检通过：" + str(ms.get("summary", "")))
            mode_checked = ms
        elif simple_mode and not dry:
            self._log("战斗设置：默认不调整（沿用当前游戏设置，不进入设置页；"
                      "需要自动切换时请在任务页勾选或点「检查并开启简化模式+辅助」）")
        t = self.text()
        st = read_stamina(t)
        stamina_before = st
        self._log(f"历练开始：{kind}·{stage}，{runs} 轮，计划每轮消耗 {cost} 精力，当前精力 {st}")
        if dry:
            r = self.enter_battle(kind=kind, stage=stage, cost=cost, category=category)
            return {"dry": True, "enter": r, "results": [], "stamina_before": st}
        for i in range(runs):
            t = self.text()
            st = read_stamina(t)
            if st is not None and st < cost:
                self._log(f"精力不足（{st}<{cost}），停止")
                break
            if "召唤马匹" in t or "功能轮盘" in t:
                can_reenter = "开启历练" in t
                if not can_reenter:
                    self._log(f"第 {i+1} 轮：重新走菜单导航")
            r = self.enter_battle(kind=kind, stage=stage, cost=cost, category=category)
            self._log(f"第 {i+1} 轮进入结果：{r}")
            if r != "battle":
                results.append(r)
                break
            res = self.fight(max_seconds=max_fight, strategy=strategy, reactive=reactive,
                             dump_dir=dump_dir, simple_mode=simple_mode)
            self._log(f"第 {i+1} 轮 AutoFight：{res}")
            results.append(res)
            if res == "timeout":
                self._log("战斗超时未打完，停止")
                break
            if res == "stopped":
                self._log("收到停止请求，停止")
                break
            self.settle_observe()
            ok = self.leave_battle_to_world()
            self._log(f"第 {i+1} 轮回到世界：{ok}")
            if not ok:
                break
            # 每轮打完立刻领奖：不领就再开一轮的话，上一轮的奖励会丢（实测：多轮时只领到最后一轮）
            try:
                direct = self.claim_after_battle(cost=cost, category=category)
            except _stop.StopRequested:
                raise
            except Exception as e:  # noqa: BLE001
                self._log(f"第 {i+1} 轮战后原地领奖异常：{e}")
                direct = None
            if direct:
                self._log(f"第 {i+1} 轮领奖（战后原地）：{direct}")
                results.append(f"claim:{direct}")
            else:
                self._log(f"第 {i+1} 轮：战后原地未完成，回退菜单重进领奖")
                try:
                    r2 = self.enter_battle(kind=kind, stage=stage, claim_only=True, cost=cost,
                                           category=category)
                    self._log(f"第 {i+1} 轮领奖：{r2}")
                    results.append(f"claim:{r2}")
                except _stop.StopRequested:
                    raise
                except Exception as e:  # noqa: BLE001
                    self._log(f"第 {i+1} 轮领奖异常：{e}")
                    results.append("claim:error")
            if results and str(results[-1]) == "claim:claimed":
                sc_cost = getattr(self, "last_settlement_cost", None)
                claimed_costs.append(sc_cost if sc_cost is not None else cost)
            time.sleep(1.0)
        self._log(f"历练结束，用时 {time.time()-t0:.0f}s，结果 {results}")
        out = {"results": results, "stamina_before": stamina_before,
               "elapsed": round(time.time() - t0, 1), "cost": cost,
               "claimed_costs": claimed_costs,
               "planned_cost": sum(1 for r in results if str(r) == "claim:claimed") * cost}
        if mode_checked is not None:
            out["mode"] = mode_checked
        return out


def run_training(g=None, kind="实战锻炼", stage="一阶", runs=1, max_fight=180.0,
                 strategy=None, reactive=False, dry=False, log=None, dump_dir=None,
                 simple_mode=True, cost: int = COST, category: str | None = None,
                 ensure_settings: bool = False):
    from sc.live import Live
    L = Live(game=g) if g is not None else Live()
    tr = Trainer(L, log=log)
    return tr.run(kind=kind, stage=stage, runs=runs, max_fight=max_fight,
                  strategy=strategy, reactive=reactive, dry=dry, dump_dir=dump_dir,
                  simple_mode=simple_mode, cost=cost, category=category,
                  ensure_settings=ensure_settings)
