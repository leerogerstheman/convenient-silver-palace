"""自动战斗（参考 BetterGI AutoFight 的思路适配白银之城）。

逻辑：
  1. 每轮 OCR 读 HUD：左上「击败所有敌人 X/N」、顶部计时、提示「化解/闪避/锁定」→ 判定在战斗中
  2. 识别到「历练成功 / 领取奖励」→ 按 F 领奖，结束
  3. 按策略脚本（data/fight_strategy.txt，BetterGI 风格 DSL）循环出招
  4. 可选：画面中央检测黄/红光（detect_warning）→ 黄光按 E 化解、红光按 Shift 闪避
  5. 连续 3 次读不到战斗特征 → 判定已脱战，退出（不主动开怪）

注意：机制（子弹 6 / 势能 100 / 强化 E / E=化解 / Shift=闪避）来自游戏内教学与公开攻略，
尚未做全自动实测，默认策略是保守循环；实机校准后改 data/fight_strategy.txt 即可。
"""
from __future__ import annotations

import os
import re
import time

from sc import stop as _stop
from sc import w32
from sc.actions import Actions
from sc.fightdsl import Step, load, steps_for
from sc.live_guard import GuardAbort, LiveGuard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SCRIPT = os.path.join(ROOT, "data", "fight_strategy.txt")


def read_bullets(frame) -> int:
    """底部 HUD 的 6 颗子弹（白色菱形）亮起数量，0..6。

    2026-12-17 用 train1_obs*.png（1538x870 基准帧）标定：6 个菱形在
    y≈775..781，x≈647/662/676/691/705/720（约 14.4px 一颗）。

    队伍 4 人各有自己的资源条（见 shots/team_sw_montage.png）：1 号（银发）是 6 颗白菱形子弹，
    2/3/4 号是彩色分段条。此时该区域是宽条状白/彩色像素（没有 12px 左右的菱形），
    返回 **-1** 表示「不是子弹条 / 不适用」；真正 0 颗子弹时返回 0（区域里没有白色连通域）。
    """
    try:
        import cv2
    except Exception:
        return -1
    crop = frame[766:792, 636:740]
    if crop.size == 0:
        return -1
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    m = ((hsv[:, :, 2] > 170) & (hsv[:, :, 1] < 150)).astype("uint8")
    n, _lab, st, _c = cv2.connectedComponentsWithStats(m, 8)
    cnt = 0
    for i in range(1, n):
        w, h, a = int(st[i, 2]), int(st[i, 3]), int(st[i, 4])
        if a >= 18 and 4 <= w <= 24 and 4 <= h <= 22:
            cnt += 1
        elif w >= 25 or (h <= 5 and w > 10):
            # 宽条 = 其他角色的资源条（或血条），不是子弹
            return -1
    return min(cnt, 6)


_HP_OCR = None


def read_hp(frame):
    """血条数字 → (hp, max_hp) 或 None。裁剪 (730..815, 798..822) 放大 4 倍 OCR。"""
    global _HP_OCR
    try:
        import cv2
        if _HP_OCR is None:
            from sc.vision import Ocr
            _HP_OCR = Ocr()
        for y0, y1, x0, x1, fx in ((798, 822, 730, 815, 4), (796, 822, 726, 820, 4), (798, 822, 730, 815, 3)):
            crop = frame[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            up = cv2.resize(crop, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
            for t, _s, _b in _HP_OCR.read(up, min_score=0.25):
                m = re.search(r"(\d{2,5})\s*/\s*(\d{2,5})", t.replace(" ", ""))
                if m:
                    return int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    return None


def read_energy(frame) -> float:
    """「重力势能」条填充比例 0..1（黄蓝亮条最长亮色像素到条尾的比例），读不到返回 -1。"""
    try:
        import cv2
    except Exception:
        return -1
    crop = frame[794:805, 640:900]   # 势能条本体（y 794..805，不含上面的子弹）
    if crop.size == 0:
        return -1
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    m = (h > 95) & (h < 140) & (s > 70) & (v > 120)
    cols = m.sum(axis=0) >= 2
    xs = [i for i, ok in enumerate(cols) if ok]
    if not xs:
        return 0.0
    # 从左起连续段（允许 6px 空隙）
    end = xs[0]
    for x in xs[1:]:
        if x - end <= 6:
            end = x
        else:
            break
    return max(0.0, min(1.0, (end + 1) / float(crop.shape[1])))


def target_defeated(hud: dict) -> bool:
    """战斗目标计数已满且倒计时消失（历练 HUD：击败所有敌人 10/10）。"""
    total = hud.get("total")
    counter = hud.get("counter")
    raw = str(hud.get("raw") or "")
    if not total or counter is None or counter < total:
        return False
    return "击败" in raw and not hud.get("timer")


def parse_hud(text: str) -> dict:
    """从一段 OCR 文本里提取战斗状态。"""
    info = {
        "raw": text[:240],
        "in_combat": False,
        "finished": False,
        "claim_prompt": False,
        "counter": None,
        "total": None,
        "timer": None,
        "exec": False,
    }
    m = re.search(r"(\d+)\s*/\s*(\d+)", text)
    if m:
        info["counter"] = int(m.group(1))
        info["total"] = int(m.group(2))
    tm = re.search(r"\d{1,2}[:：]\d{2}(?:[:：.]\d{2})", text)
    if tm:
        info["timer"] = tm.group(0)
        info["in_combat"] = True
    if any(k in text for k in ("击败", "所有敌人", "击败所有敌人")):
        info["in_combat"] = True
    if any(k in text for k in ("历练成功", "挑战成功", "战斗胜利", "通关成功", "结算")):
        info["finished"] = True
    if "领取奖励" in text:
        info["claim_prompt"] = True
    if "处决" in text:
        info["exec"] = True
        info["in_combat"] = True
    if not info["in_combat"] and any(k in text for k in ("化解", "闪避", "锁定")):
        info["in_combat"] = True
    return info


# Unambiguous post-battle hotel / training UI titles.  Card descriptions on
# these pages may contain 击败/闪避/攻击 etc., which made parse_hud believe the
# fight was still active forever (live 2026-12-30 03:47 Boss dead -> 礼宾卡选择).
# These markers take priority over OCR-derived combat flags and image heuristics.
_POSTBATTLE_MARKERS = (
    "礼宾卡选择", "查看礼宾卡", "催化剂选择", "查看催化剂", "纪念品选择",
    "查看纪念品", "选择一扇门", "进入下一房间", "是否结算", "保留进度",
    "退出战斗", "结算奖励", "选择礼宾卡", "选择催化剂", "选择纪念品",
    "暂停中", "住宿完成", "退房离店", "探索结算", "挑战完成", "通关结算",
)


def is_postbattle_screen(text: str) -> bool:
    """True only for explicit post-fight / card-pick / room-door screens."""
    flat = re.sub(r"\s+", "", str(text or ""))
    if not flat:
        return False
    return any(m in flat for m in _POSTBATTLE_MARKERS)


def detect_warning(frame) -> str | None:
    """在画面中央找大块黄光/红光（敌人攻击预警的启发式）。返回 'yellow'/'red'/None。"""
    try:
        import cv2
    except Exception:
        return None
    h, w = frame.shape[:2]
    crop = frame[int(h * 0.25):int(h * 0.72), int(w * 0.22):int(w * 0.78)]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    yellow = cv2.inRange(hsv, (18, 140, 190), (36, 255, 255))
    red = cv2.bitwise_or(cv2.inRange(hsv, (0, 150, 180), (8, 255, 255)),
                         cv2.inRange(hsv, (172, 150, 180), (180, 255, 255)))
    ya = int(yellow.sum()) // 255
    ra = int(red.sum()) // 255
    if ra > 2500 and ra >= ya:
        return "red"
    if ya > 2500:
        return "yellow"
    return None


class AutoFight:
    def __init__(self, game, script_path: str | None = None, character: str | None = None,
                 log=print, reactive: bool = False, center=(768, 435), text_reader=None,
                 simple_mode: bool = True, guard=None):
        self.g = game
        self.a = Actions(game, verbose=False)
        self.log = log
        # Shared runtime overlay guard (monthly-card daily notice / network
        # disconnect dialog).  Hotel passes its own guard so click budgets
        # survive AutoFight restarts; standalone/training runs get one lazily.
        self.guard = guard
        self.last_abort = None
        # 简化模式（游戏设置→战斗：简化模式 + 五项辅助）：run_simple —— 按住左键 + 响应提示，
        # E/Q/处决/大招/切人由游戏辅助自动放。False = 经典模式，走原来的 DSL 循环 run()。
        self.simple_mode = simple_mode
        self._left_down = False
        self._last_prompt = ""
        self.reactive = reactive
        self.center = center
        self._text_reader = text_reader
        self.scripts = load(script_path or DEFAULT_SCRIPT)
        self.steps = steps_for(self.scripts, character)
        self.idle_exit = 6        # 连续几次读不到战斗特征才退出（OCR 偶发只认出 UID）
        self._last_kills = None
        self.bullets = None       # 最近一次读到的子弹数（0..6，图像读数）
        self.hp = None            # (hp, max_hp) 或 None
        self.energy = None        # 0..1
        self.dump_dir = None      # 非 None 时每轮存一帧（标定用）
        self._last_bullets = None
        self._dump_i = 0
        self._last_kill_at = None  # 上一次击杀计数变化的时间（防卡在远处敌人）
        self._locked = False       # 战斗开始后先按中键锁定（HUD：锁定=鼠标中键图标）
        # 四人队伍：数字键 1-4 切换；左下轮盘，当前角色头像发亮；血量/资源条随角色变
        self.active_char = 1       # 当前角色（1-4；开局默认 1，按过切换后更新）
        self.char_hp: dict[int, tuple[int, int]] = {}   # 角色 → 最近读到的 (hp, max)
        self.team_switch = True    # 低血自动切到血量比例更高的队友
        self._last_switch = 0.0

    # ------------------------------------------------------------ overlay guard
    def _ensure_guard(self):
        if self.guard is None:
            self.guard = LiveGuard(log=self.log)
        return self.guard

    def _guard_capture(self):
        frame = self.a.frame()
        hits = list(self.a.texts(frame) or ())
        return frame, hits

    def _release_for_guard(self):
        # AutoFight holds the left mouse button for auto-attacks.  Release it
        # before a guard click so the click is not swallowed / turned into an
        # attack or skill, and so screenshots are not taken mid-hold.
        if self._left_down:
            self._hold_left(False)

    def _guard_tick(self, initial=None):
        guard = self._ensure_guard()
        return guard.service(self._guard_capture, click=self.g.click,
                             press=getattr(self.g, "press", None),
                             release=self._release_for_guard,
                             initial=initial)

    # ------------------------------------------------------------ HUD
    def read_hud(self) -> dict:
        frame = None
        hits = []
        if self._text_reader is not None:
            text = self._text_reader()
        else:
            frame = self.a.frame()
            hits = list(self.a.texts(frame) or ())
            text = " ".join(h.text for h in hits)
        hud = parse_hud(text)
        if frame is not None:
            hud["frame"] = frame
            hud["hits"] = hits
            hud["bullets"] = read_bullets(frame)
            hud["hp"] = read_hp(frame)
            hud["energy"] = read_energy(frame)
        return hud

    def _switch_to(self, n: int, dry: bool = False) -> None:
        """切到第 n 个角色（1-4，数字键）。实测：切人后 HUD 血量/资源条/头像高亮都换成该角色的。"""
        n = int(n)
        if n not in (1, 2, 3, 4):
            return
        if not dry:
            self.g.press(str(n))
        self.active_char = n
        self._last_switch = time.time()
        self.bullets = None   # 其他角色的资源条不是 6 颗子弹（read_bullets 会返回 -1）
        self.log(f"切换角色 → {n}")
        time.sleep(0.35)

    # ------------------------------------------------------------ 出招
    def _do(self, step: Step, dry: bool = False) -> None:
        n, arg = step.name, step.arg
        if n == "attack":
            end = time.time() + step.seconds(0.3)
            while time.time() < end:
                if not dry:
                    self.g.click(*self.center)
                time.sleep(0.13)
        elif n == "click":
            if not dry:
                self.g.click(*self.center)
        elif n == "charge":
            if not dry:
                sx, sy = self.g.to_screen(*self.center)
                w32.move_mouse(sx, sy)
                time.sleep(0.05)
                w32.mouse_down("left")
                time.sleep(step.seconds(0.5))
                w32.mouse_up("left")
        elif n in ("e", "q"):
            hold = (arg or "").lower() == "hold"
            if n == "e" and not hold and self.bullets == 0:
                self.log("子弹 0 → 跳过 E")
                return
            if not dry:
                if hold:
                    self.g.key_down(n)
                    time.sleep(0.8)
                    self.g.key_up(n)
                else:
                    self.g.press(n)
            time.sleep(0.15)
        elif n in ("shift", "dash"):
            dur = step.seconds(0.2)
            if not dry:
                self.g.key_down("shift")
                time.sleep(dur)
                self.g.key_up("shift")
            time.sleep(0.05)
        elif n in ("w", "a", "s", "d"):
            dur = step.seconds(0.3)
            if not dry:
                self.g.key_down(n)
                time.sleep(dur)
                self.g.key_up(n)
        elif n == "switch":
            if arg:
                try:
                    self._switch_to(int(str(arg)), dry=dry)
                except ValueError:
                    if not dry:
                        self.g.press(str(arg))
        elif n == "key":
            if not dry and arg:
                self.g.press(arg)
        elif n == "wait":
            time.sleep(step.seconds(0.3))
        elif n == "ready":
            time.sleep(1.0)
        elif n == "check":
            pass
        else:
            time.sleep(0.1)

    # ------------------------------------------------------------ 简化模式（游戏自带辅助）
    def _hold_left(self, down: bool) -> None:
        if self._left_down == down:
            return
        try:
            if down:
                w32.mouse_down("left")
            else:
                w32.mouse_up("left")
            self._left_down = down
        except Exception:
            pass

    def run_simple(self, max_seconds: float = 200.0, dry: bool = False,
                   press_q: bool = True, claim: bool = True,
                   approach: bool = False, finish_on_done: bool = False,
                   support_keys: dict | None = None) -> str:
        """简化模式：中键锁定一次 → 按住左键（自动连段）→ 只响应中下方临时提示（右键化解 / Shift 闪避）。

        技能/处决/大招/切人由游戏辅助（设置→战斗，五项辅助）自己放；不按 E。
        press_q=True（默认）：战斗中也每 ~1.1s 按一次 Q（绝技）——实机 04:19 一场简化战斗后
        每日任务「释放3次绝技」仍是 0/3，说明不按 Q 不会推进（挑战进度可能未攒满或游戏辅助不计入）；
        补按 Q 用于推进该任务（招式未就绪时按键应无效果）。需要纯托管可不调用/传 False。
        support_keys：只给旅馆用，{"mob": ["2","3","4"], "boss": ["3","4","2"], "slots": {...}}。
        旅馆 HUD 左下角 2/3/4 号位头像亮起时对应奇袭技；简化模式不会切人，这里按小怪/BOSS
        两种优先级循环按自己的协战键（没有能量时按了应无效果）。普通战斗不要传。
        返回 'finished' / 'not_combat' / 'timeout' / 'stopped'（与 run() 同语义）。
        finish_on_done=True：仅在带「击败 n/n」目标的战斗里启用；目标数满且倒计时
        消失时立即按 finished 返回，不等通用 12s 的无战斗特征空窗（旅馆默认关闭，
        那里要靠 12s 等 boss 入场/转场）。
        """
        from tasks import combat_oksp as ck
        t0 = time.time()
        self.log("简化模式自动战斗：中键锁定 + 按住左键；技能由游戏辅助释放")
        if not dry:
            self.g.click(*self.center, button="middle")
            self.log("锁定目标（鼠标中键）")
            self._hold_left(True)
        last_ocr = 0.0
        last_counter = None
        idle_since = None
        last_fire = 0.0
        n_prompt = 0
        seen_combat = False
        last_q = 0.0
        n_q = 0
        last_progress_at = t0
        last_move_at = 0.0
        last_support = 0.0
        n_support = 0
        support_idx = 0
        hud_total = None
        in_combat = False
        try:
            while time.time() - t0 < max_seconds:
                if _stop.is_set():
                    self.log("收到停止请求，结束简化模式自动战斗")
                    return "stopped"
                frame = self.a.frame()
                gray = ck.to720(frame)
                move, _pt = ck.defense_prompt(gray)
                now = time.time()
                if move and (now - last_fire > 0.9 or move != self._last_prompt):
                    self._last_prompt = move
                    last_fire = now
                    n_prompt += 1
                    if move == "guard":
                        self.log("提示 → 右键 化解")
                        if not dry:
                            self.g.click(*self.center, button="right")
                    else:
                        self.log("提示 → Shift 闪避")
                        if not dry:
                            self.g.press("shift")
                if press_q and not dry and seen_combat and now - last_q >= 1.1:
                    last_q = now
                    n_q += 1
                    if n_q == 1:
                        self.log("每 ~1.1s 按 Q（绝技；用于推进「释放绝技」类任务）")
                    self.g.press("q")
                if (support_keys and not dry and seen_combat and in_combat
                        and now - last_support >= 0.9):
                    order = (support_keys.get("boss") if hud_total == 1 else None) \
                        or support_keys.get("mob") or []
                    if order:
                        last_support = now
                        key = order[support_idx % len(order)]
                        support_idx += 1
                        n_support += 1
                        if n_support == 1:
                            self.log(f"协战奇袭循环：{order}（按{'BOSS' if hud_total == 1 else '小怪'}顺序）")
                        self.g.press(key)
                if now - last_ocr > 0.7:
                    last_ocr = now
                    try:
                        raw_hits = list(self.a.texts(frame))
                    except Exception:
                        raw_hits = []
                    rep = None
                    if not dry:
                        try:
                            rep = self._guard_tick(initial=(frame, raw_hits))
                        except GuardAbort as exc:
                            self.last_abort = exc
                            self._hold_left(False)
                            self.log(f"自动战斗中止（{exc.code}）：{exc.detail}")
                            return exc.code
                        if rep is not None and rep.overlay_seen:
                            # Guard continued until the overlay was cleared and a
                            # stable non-overlay screen returned.  Use that
                            # fresh frame/text for every decision below.
                            if rep.frame is not None:
                                frame = rep.frame
                                gray = ck.to720(frame)
                            raw_hits = rep.hits
                    if rep is not None:
                        text = rep.text
                    else:
                        text = " ".join(getattr(h, "text", h[0] if h else "") for h in raw_hits)
                    hud = parse_hud(text)
                    target_done = finish_on_done and target_defeated(hud)
                    if hud["finished"] or hud["claim_prompt"] or target_done:
                        if target_done and not hud["finished"] and not hud["claim_prompt"]:
                            self.log(f"击败目标已满 {hud['counter']}/{hud['total']} → 结束战斗")
                        else:
                            self.log(f"战斗结束/可领奖：{text[:80]}")
                        self._hold_left(False)
                        if claim and not dry:
                            self.g.press("f")
                            time.sleep(0.3)
                            self.g.press("f")
                        return "finished"
                    if is_postbattle_screen(text):
                        # Boss dead -> card pick / door / pause rendered while
                        # OCR still reads 「击败敌人时…」 on a card description.
                        # Never trust hud["in_combat"] / ck.active here: leave
                        # immediately, release the held attack button and hand
                        # back to the hotel main loop (it picks the card).
                        self._hold_left(False)
                        self.log(f"识别到战后/选卡界面，停止自动战斗并交回主循环：{text[:80]}")
                        return "handoff"
                    if rep is not None and rep.overlay_seen:
                        # Monthly-card / network overlay was advanced.  Resume
                        # only if the original combat HUD is back; otherwise
                        # hand control back explicitly (never fake victory).
                        restored_combat = bool(hud["in_combat"]) or ck.active(gray)
                        if restored_combat:
                            if not dry:
                                self._hold_left(True)   # guard released it
                            idle_since = None
                            last_progress_at = now
                            seen_combat = True
                            self.log("战斗提示处理完毕：已回到战斗画面，继续自动战斗")
                        else:
                            self._hold_left(False)
                            self.log("战斗提示处理完毕：画面已不是战斗 HUD，交回酒店主循环识别")
                            return "handoff"
                    if hud["counter"] is not None and hud["counter"] != last_counter:
                        last_counter = hud["counter"]
                        last_progress_at = now
                        self.log(f"击败 {hud['counter']}/{hud['total']} timer={hud['timer']}")
                    hud_total = hud.get("total")
                    in_combat = bool(hud["in_combat"]) or ck.active(gray)
                    if in_combat:
                        seen_combat = True
                    # 酒店等房间战斗会刷在远处：按住普攻时定期向前靠近，避免只打空气。
                    if approach and seen_combat and in_combat and not move and not dry \
                            and now - last_progress_at > 4.0 and now - last_move_at > 2.5:
                        last_move_at = now
                        self.g.key_down("w")
                        time.sleep(0.35)
                        self.g.key_up("w")
                    if not in_combat:
                        if idle_since is None:
                            idle_since = now
                        # A boss intro / arena loading transition can hide the
                        # combat HUD for several seconds.  Live 2026-12-25 at the
                        # 12/12 boss: 3.5s was too short, AutoFight returned
                        # "finished" before the fight began, and the hotel ended
                        # the run early with +900 instead of the full +1000.  Victory is normally detected by hud.finished;
                        # this fallback only needs to wait out transitions.
                        elif now - idle_since > 12.0:
                            if seen_combat:
                                self.log(f"战斗已结束（离开战斗画面，提示 {n_prompt} 次）")
                                self._hold_left(False)
                                return "finished"
                            self.log(f"画面已不在战斗（提示 {n_prompt} 次）")
                            self._hold_left(False)
                            return "not_combat"
                    else:
                        idle_since = None
                time.sleep(0.06)
        finally:
            self._hold_left(False)
        self.log(f"自动战斗超时（提示 {n_prompt} 次）")
        return "timeout"

    # ------------------------------------------------------------ 主循环
    def run(self, max_seconds: float = 120.0, dry: bool = False,
            finish_on_done: bool = False) -> str:
        t0 = time.time()
        i = 0
        idle = 0
        while time.time() - t0 < max_seconds:
            if _stop.is_set():
                self.log("收到停止请求，结束自动战斗")
                return "stopped"
            hud = self.read_hud()
            frame = hud.get("frame")
            if frame is not None and self.dump_dir:
                try:
                    from sc.vision import imwrite
                    from sc.shots_cleanup import mask_uid, uid_mask_enabled
                    os.makedirs(self.dump_dir, exist_ok=True)
                    img_dump = mask_uid(frame) if uid_mask_enabled() else frame
                    imwrite(os.path.join(self.dump_dir, f"af_{self._dump_i:04d}.png"), img_dump)
                    self._dump_i += 1
                except Exception:
                    pass
            rep = None
            if not dry and frame is not None and hud.get("hits"):
                try:
                    rep = self._guard_tick(initial=(frame, hud["hits"]))
                except GuardAbort as exc:
                    self.last_abort = exc
                    self._hold_left(False)
                    self.log(f"自动战斗中止（{exc.code}）：{exc.detail}")
                    return exc.code
                if rep is not None and rep.overlay_seen:
                    hud = parse_hud(rep.text)
                    if rep.frame is not None:
                        frame = rep.frame
                    hud["frame"] = frame
                    hud["hits"] = rep.hits
                    if not (hud["in_combat"] or hud["finished"] or hud["claim_prompt"]):
                        self.log("战斗提示处理完毕：画面已不是战斗 HUD，交回主循环识别")
                        return "handoff"
                    idle = 0
            target_done = finish_on_done and target_defeated(hud)
            if hud["finished"] or hud["claim_prompt"] or target_done:
                if target_done and not hud["finished"] and not hud["claim_prompt"]:
                    self.log(f"击败目标已满 {hud['counter']}/{hud['total']} → 结束战斗")
                else:
                    self.log(f"战斗结束/可领奖：{hud['raw'][:80]}")
                if not dry:
                    self.g.press("f")
                    time.sleep(0.3)
                    self.g.press("f")
                return "finished"
            if is_postbattle_screen(hud.get("raw", "")) or (
                    rep is not None and is_postbattle_screen(rep.text)):
                self.log(f"识别到战后/选卡界面，停止自动战斗并交回主循环：{hud['raw'][:80]}")
                return "handoff"
            if not hud["in_combat"]:
                idle += 1
                self.log(f"无战斗特征 idle={idle}/{self.idle_exit} OCR={hud['raw'][:60]}")
                if idle >= self.idle_exit:
                    self.log("画面无战斗特征，退出自动战斗")
                    return "not_combat"
                time.sleep(0.8)
                continue
            idle = 0
            if not self._locked:
                self._locked = True
                if not dry:
                    self.g.click(*self.center, button="middle")
                self.log("锁定目标（鼠标中键）")
            # 图像读数状态
            self.bullets = hud.get("bullets")
            self.hp = hud.get("hp")
            self.energy = hud.get("energy")
            if self.bullets != self._last_bullets:
                self._last_bullets = self.bullets
                self.log(f"状态：子弹 {self.bullets}  能量 {self.energy}  HP {self.hp}")
            if hud["counter"] is not None and hud["counter"] != self._last_kills:
                self._last_kills = hud["counter"]
                self._last_kill_at = time.time()
                self.log(f"击败 {hud['counter']}/{hud['total']} timer={hud['timer']}")
            # 防卡：击杀计数 12 秒不动 → 往前走近敌人（最后一只常在远处打不到）
            if self._last_kill_at is None:
                self._last_kill_at = time.time()
            elif time.time() - self._last_kill_at > 12:
                self._last_kill_at = time.time()
                self.log("击杀 12s 无进展 → 中键重锁 + W 靠近 0.5s")
                if not dry:
                    self.g.click(*self.center, button="middle")
                    self.g.key_down("w")
                    time.sleep(0.5)
                    self.g.key_up("w")
                    time.sleep(0.2)
            if hud.get("exec"):
                # 处决提示（打空韧性）：先按 F 试（键位待实测确认）
                self.log("出现「处决」提示 → F")
                if not dry:
                    self.g.press("f")
                time.sleep(0.2)
            # 记录当前角色血量（切人后 HUD 血量数字会变成新角色的）
            if self.hp:
                self.char_hp[self.active_char] = self.hp
            # 低血：记录 + 自动切到血量比例更高的队友（team_switch）
            if self.hp and self.hp[1]:
                ratio = self.hp[0] / self.hp[1]
                if ratio < 0.35:
                    self.log(f"警告：HP 低 {self.hp[0]}/{self.hp[1]}（角色 {self.active_char}）")
                    if self.team_switch and time.time() - self._last_switch > 5.0:
                        best = None
                        for n in (1, 2, 3, 4):
                            if n == self.active_char:
                                continue
                            chp = self.char_hp.get(n)
                            r = (chp[0] / chp[1]) if (chp and chp[1]) else 1.0
                            if best is None or r > best[1]:
                                best = (n, r)
                        if best and best[1] > ratio + 0.1 and not dry:
                            self.log(f"低血自动换人 → {best[0]}（估计 {best[1]:.0%}）")
                            self._switch_to(best[0])
                            continue
            if self.reactive and frame is not None:
                w = detect_warning(frame)
                if w == "yellow":
                    self.log("黄光 → E 化解")
                    self.g.press("e")
                elif w == "red":
                    self.log("红光 → Shift 闪避")
                    self._do(Step("dash", "0.25"), dry=dry)
            step = self.steps[i % len(self.steps)]
            i += 1
            self._do(step, dry=dry)
        self.log("自动战斗超时")
        return "timeout"
