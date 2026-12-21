"""历练（刷精力）自动化。

已实测的导航链路（2026-12-17，1538x870 基准帧）：
  ESC 菜单 → 双击「待办事项」→ 点「历练」页签 → 点子页签「日常筹备」
  → 三张卡片的「前往」：实战锻炼 (699,371) / 动机分析 (1003,371) / 资金筹集 (1307,371)，各 30 精力
  → 地图页点「快速移动」→ 落地（世界按键提示出现）→ 按住 W ≈0.85s 走近沙漏光柱
  → OCR 出现「开启历练」→ 按 F → 选阶面板（一阶…六阶）→ 点「进入历练」
  → 进入限时 2:30 的战斗：**进入不扣精力**（HUD：`Esc | 02:27.33 | 击败所有敌人：0/10 | 锁定 | 化解 | 闪避Shift`）
  → 战斗交给 tasks.autofight.AutoFight；10/10 后直接回世界（没有结算页，实测）
  → 回世界后再走一遍「前往→快速移动→走近沙漏」：沙漏提示变成「领取奖励」→ F
    → 面板「可消耗精力领取对应奖励 | 消耗x30获取奖励 | 消耗x60获取2倍奖励 | 放弃奖励 | 领取奖励」
    → 选中 x30 → 点右下「领取奖励」→ 「历练成功」结算页（获得/消耗：30/退出历练/再来一次）→ 点「退出历练」回世界
  → **在 ∞（沙漏）处选「消耗x30」才扣 30 精力**（也才计入城中漫游「累计消耗150点精力」；
     选 x60 是双倍奖励，自动化只选 x30；进入战斗本身不扣精力）

安全约定：
  * 默认只跑 1 轮；每轮开始前用 OCR 读「N/240」精力，< 30 就不进（领奖要 30）。
  * 选项（选阶）默认「一阶」（最低难度）；需要别的档用 stage 参数。
  * 进入战斗后如果 AutoFight 返回 not_combat/timeout，直接结束并在结果里说明。
"""
from __future__ import annotations

import re
import time

from sc import stop as _stop

STAMINA_CAP = 240
COST = 30
KINDS = {"实战锻炼": 699, "动机分析": 1003, "资金筹集": 1307}   # 旧版固定坐标（仅保留兼容，不再使用）
DUNGEONS = {
    "日常筹备": ("实战锻炼", "动机分析", "资金筹集"),
    "潜质探索": ("燃烧实验", "凝结实验", "电激实验", "重力实验", "辐射实验", "纯化实验", "腐化实验"),
    "行装整顿": ("狼王的狩猎", "督察的管制", "乱党的骚动", "滚石的炮火"),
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


def read_stamina(text: str):
    m = STAMINA_RE.search(text)
    return int(m.group(1)) if m else None


def _hold(L, key, seconds):
    L.g.key_down(key)
    time.sleep(seconds)
    L.g.key_up(key)


class Trainer:
    def __init__(self, live, log=None):
        self.L = live
        self.log = log or live.log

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
        """在当前分类页面按 OCR 找到副本标题，点最近的那个「前往」（不再用旧固定坐标）。"""
        want = name.replace(" ", "")
        for _ in range(6):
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
                    d = (gcx - tcx) ** 2 + (gcy - tcy) ** 2
                    if best is None or d < best[0]:
                        best = (d, (gcx, gcy))
            if best:
                self._log(f"副本「{name}」的 前往 @ {best[1]}（距标题 {best[0] ** 0.5:.0f}px）")
                self.L.click(*best[1])
                time.sleep(1.1)
                return True
            time.sleep(0.7)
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

    def claim_reward(self, open_panel: bool = False, cost: int = COST) -> bool:
        """沙漏处领奖：面板选「消耗x30获取奖励」或「消耗x60获取2倍奖励」→ 点右下「领取奖励」→ 处理确认。

        cost=30 单倍 / 60 双倍；选不到对应选项就 ESC 返回 False（不默认点某一个）。
        返回 True 表示面板已处理完（不再显示领奖面板）。
        """
        from sc.vision import Ocr
        cost = 60 if int(cost) == 60 else COST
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
            self._log(f"历练：不支持的副本「{kind}」（分类 {category}）；只支持 4 类 20 个普通副本")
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
        # 走近沙漏（提示可能是「开启历练」，或上一轮遗留的「领取奖励」）
        if "开启历练" not in t and "领取奖励" not in t:
            for _i in range(12):
                _hold(self.L, "w", 0.2)
                time.sleep(0.35)
                t = self.text()
                if "开启历练" in t or "领取奖励" in t:
                    break
        if "领取奖励" in t and "开启历练" not in t:
            self._log(f"沙漏处有未领奖励 → 先领（消耗 {cost} 精力）")
            self.claim_reward(cost=cost)
            if claim_only:
                return "claimed"
            t = self.wait_until(lambda s: "开启历练" in s, timeout=6)
            if "开启历练" not in t:
                for _i in range(4):
                    _hold(self.L, "w", 0.2)
                    time.sleep(0.35)
                    t = self.text()
                    if "开启历练" in t:
                        break
        if claim_only:
            self._log("没有待领奖励")
            return "no_reward"
        if "开启历练" not in t:
            self._log("历练：没走到光柱（没有『开启历练』提示）")
            return "no_prompt"
        self.L.g.key_down("f")
        time.sleep(0.12)
        self.L.g.key_up("f")
        t = self.wait_until(lambda s: "进入历练" in s or "可消耗精力领取" in s, timeout=6)
        if "可消耗精力领取" in t:
            # F 打开的其实是领奖面板（提示文字没认出来）
            self.claim_reward(open_panel=True, cost=cost)
            if claim_only:
                return "claimed"
            t = self.wait_until(lambda s: "开启历练" in s, timeout=6)
            if "开启历练" in t:
                self.L.g.key_down("f")
                time.sleep(0.12)
                self.L.g.key_up("f")
                t = self.wait_until(lambda s: "进入历练" in s, timeout=6)
        if "进入历练" not in t:
            self._log("历练：按 F 后没出现选阶面板", t[:80])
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
            cost: int = COST, category: str | None = None):
        """跑 N 轮历练。返回 dict(summary)。dry=True 只导航到选阶面板前（当前实现仍会进入战斗，勿用）。

        kind = 4 类 20 个普通副本之一；category 可省略（自动按副本名归类）。
        cost=30 单倍 / 60 双倍（每轮领奖扣对应精力）。simple_mode=True 时会先自检并
        开启游戏「简化模式 + 五项辅助」，无法确认时中止（不按错误模式开打）。
        """
        results = []
        t0 = time.time()
        cost = 60 if int(cost) == 60 else COST
        category = category or KIND_CATEGORY.get(kind)
        if kind not in SUPPORTED_KINDS or category not in DUNGEONS or kind not in DUNGEONS[category]:
            msg = (f"历练：不支持的副本「{kind}」（分类 {category}）；"
                   "只支持 日常筹备/潜质探索/行装整顿/手法积累 的 20 个普通副本，重案回顾暂不支持")
            self._log(msg)
            return {"results": ["kind_unsupported"], "stamina_before": read_stamina(self.text()),
                    "elapsed": round(time.time() - t0, 1), "error": msg}
        if simple_mode and not dry:
            from tasks.game_settings import ensure_simple_mode
            ms = ensure_simple_mode(self.L, enable=True, log=self._log)
            if not ms.get("ok"):
                msg = "简化模式自检未通过：" + str(ms.get("summary", ""))
                self._log(msg + " → 中止历练（避免按错误模式开打）")
                return {"results": ["mode_unverified"], "stamina_before": None,
                        "elapsed": round(time.time() - t0, 1), "error": msg, "mode": ms}
            self._log("战斗设置自检通过：" + str(ms.get("summary", "")))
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
                r2 = self.enter_battle(kind=kind, stage=stage, claim_only=True, cost=cost,
                                       category=category)
                self._log(f"第 {i+1} 轮领奖：{r2}")
                results.append(f"claim:{r2}")
            except _stop.StopRequested:
                raise
            except Exception as e:  # noqa: BLE001
                self._log(f"第 {i+1} 轮领奖异常：{e}")
                results.append("claim:error")
            time.sleep(1.0)
        self._log(f"历练结束，用时 {time.time()-t0:.0f}s，结果 {results}")
        return {"results": results, "stamina_before": stamina_before,
                "elapsed": round(time.time() - t0, 1), "cost": cost}


def run_training(g=None, kind="实战锻炼", stage="一阶", runs=1, max_fight=180.0,
                 strategy=None, reactive=False, dry=False, log=None, dump_dir=None,
                 simple_mode=True, cost: int = COST, category: str | None = None):
    from sc.live import Live
    L = Live(game=g) if g is not None else Live()
    tr = Trainer(L, log=log)
    return tr.run(kind=kind, stage=stage, runs=runs, max_fight=max_fight,
                  strategy=strategy, reactive=reactive, dry=dry, dump_dir=dump_dir,
                  simple_mode=simple_mode, cost=cost, category=category)
