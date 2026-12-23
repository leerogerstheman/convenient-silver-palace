"""希尔伯特旅馆（Hilbert Hotel）自动化。

实机流程（2026-12-23 研究，基准 1538×870，中文客户端）：

1. 大世界按 ``F2`` → 待办事项 → ``希尔伯特旅馆`` 页签（显示 每周积分 X/3000）。
2. 点旅馆卡片传送到门口 → ``F`` 交互进入大厅（会员特权 / 每周报酬 / 三个层级）。
3. 点层级（摩登时代 / 窃语与秘辛 / 辉煌岁月）→ 层级页选难度 I–IV。
   - 有进行中的进度时页面显示「续订客房」；新开时先「推荐搭档 → 应用」
     补满 4 人阵容，再「登记入住」。
4. 房间内：``F`` 开启战斗（简化模式自动战斗）→ 催化剂/礼宾卡选择
   （点第 2 张卡 + 确认）→ 「选择一扇门进入下一房间」。
5. 达到本次计划房间数（或找不到门）后：``ESC`` →「退出战斗」→ 确认结算
   → 结算页显示「每周报酬 +N / 会员特权 +N / 积分兑换 +N」→ 退出回世界。
6. 重新打开 F2 旅馆页读取 每周积分 结算后的值，与开始时比较。

每周积分有上限（3000）；只要结算时周积分上涨或已到上限，就视为达成预期。
不点击任何购买、充值、刷新/重置类按钮；房间数默认 1，可在界面调整到 12。
"""
from __future__ import annotations

import re
import time

from sc import stop as _stop

TIER_NAMES = {1: "摩登时代层级", 2: "窃语与秘辛层级", 3: "辉煌岁月层级"}
DIFF_NAMES = {1: "难度I", 2: "难度II", 3: "难度III", 4: "难度IV"}
DIFF_POS = {1: (138, 798), 2: (336, 798), 3: (535, 798), 4: (733, 798)}
HUB_TAB_HOTEL = (764, 192)
HUB_CARD = (450, 480)
LOBBY_TIER_REGION = (880, 500, 658, 370)
CARD_XS = (377, 756, 1122)
CARD_Y = 450
CARD_CONFIRM = (1372, 803)
SETTLE_EXIT = (768, 800)
PAUSE_SAVE_REGION = (0, 560, 470, 300)
SETTLE_CONFIRM_REGION = (650, 520, 400, 200)
BACK_WORLD_TIMEOUT = 50.0

PROGRESS_RE = re.compile(r"进度\D{0,4}(\d{1,2})\s*/\s*(\d{1,2})")
WEEKLY_ANY_RE = re.compile(r"(\d{1,5})\s*/\s*3000")


# ---------------------------------------------------------------- 纯解析
def parse_progress(text: str):
    flat = (text or "").replace(" ", "")
    m = PROGRESS_RE.search(flat)
    if m:
        return int(m.group(1)), int(m.group(2))
    # Settlement header: "难度I 1/12" (OCR may flatten to 难度11/12)
    m = re.search(r"难度(?:IV|III|II|I|[1-4])(\d{1,2})/(\d{1,2})", flat)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None, None


def parse_weekly(text: str):
    flat = (text or "").replace(" ", "").replace("\n", "")
    i = flat.find("每周报酬")
    if i >= 0:
        m = WEEKLY_ANY_RE.search(flat[i:i + 40])
        if m:
            return int(m.group(1)), 3000
    i = flat.find("每周积分")
    if i >= 0:
        m = WEEKLY_ANY_RE.search(flat[i:i + 40])
        if m:
            return int(m.group(1)), 3000
    m = WEEKLY_ANY_RE.search(flat)
    return (int(m.group(1)), 3000) if m else (None, None)


def _plus_after(flat: str, word: str):
    i = flat.find(word)
    if i < 0:
        return None
    m = re.search(r"\+\s*(\d+)", flat[i:i + 160])
    return int(m.group(1)) if m else None


def parse_settlement(text: str) -> dict:
    """结算页：每周报酬/会员特权/积分兑换 的 +N 与结算类型/进度。

    OCR 常把三个标题排在一起、数值排在一起（并且偶尔漏掉一个数值），例如：
    ``每周报酬 | 会员特权 | 积分兑换 | +40 | +10``。因此优先取「积分兑换」之后
    的 +N 序列按顺序对应；只有 2 个时按 每周报酬 -> 积分兑换 对应。
    """
    flat = (text or "").replace(" ", "").replace("\n", "")
    out = {"weekly": None, "membership": None, "exchange": None,
           "progress": list(parse_progress(flat)), "kind": "", "raw_values": []}
    idx = flat.rfind("积分兑换")
    vals = []
    if idx >= 0:
        vals = [int(m.group(1)) for m in re.finditer(r"\+\s*(\d+)", flat[idx:])]
    if len(vals) >= 3:
        out.update(weekly=vals[0], membership=vals[1], exchange=vals[2])
    elif len(vals) == 2:
        out.update(weekly=vals[0], exchange=vals[1])
    elif len(vals) == 1:
        out["weekly"] = vals[0]
    else:
        out.update(weekly=_plus_after(flat, "每周报酬"),
                   membership=_plus_after(flat, "会员特权"),
                   exchange=_plus_after(flat, "积分兑换"))
    out["raw_values"] = vals
    for k in ("住宿中止", "住宿完成", "探索结算", "挑战完成", "通关结算", "战斗失败"):
        if k in flat:
            out["kind"] = k
            break
    return out


def classify(text: str) -> str:
    """Classify the current Hilbert Hotel screen from OCR text."""
    t = (text or "").replace(" ", "")
    if not t:
        return "unknown"
    if "重归白银城" in t or ("加载" in t and "进度" not in t):
        return "loading"
    if "是否结算" in t or ("客房寻珍" in t and "确认" in t):
        return "exit_confirm"
    if ("住宿中止" in t or "住宿完成" in t or "探索结算" in t or "挑战完成" in t) \
            and "退出" in t and "每周报酬" in t:
        return "settlement"
    if "暂停中" in t and "保留进度" in t:
        return "pause"
    if "催化剂选择" in t or "礼宾卡选择" in t or "纪念品选择" in t:
        return "card"
    if "待办事项" in t and "希尔伯特旅馆" in t and ("城中漫游" in t or "作战范式" in t):
        return "hub"
    if "推荐队伍等级" in t or "通关会员印章" in t or ("登记入住" in t or "续订客房" in t):
        return "tier"
    if "会员特权" in t and ("每周报酬" in t or "每周积分" in t):
        return "lobby"
    if "与目标交互后开启战斗" in t or ("开启战斗" in t and "进度" in t):
        return "room_idle"
    if "选择一扇门" in t or "进入下一房间" in t:
        return "room_door"
    if "击败所有敌人" in t or ("战斗" in t and ("简化模式" in t or "化解" in t)):
        return "combat"
    if "战斗胜利" in t or "战斗失败" in t:
        return "combat_end"
    if "进度" in t and ("摩登时代" in t or "窃语与秘辛" in t or "辉煌岁月" in t):
        return "run_other"
    if "功能轮盘" in t or "召唤马匹" in t:
        return "world"
    if "希尔伯特旅馆" in t and ("冲刺" in t or "跳跃" in t):
        return "entrance"
    return "unknown"


# ---------------------------------------------------------------- 工具
class HotelError(RuntimeError):
    pass


def _log_factory(log):
    return log or (lambda *a: None)


def _wait_for(L, pred, timeout=8.0, interval=1.0, tag=""):
    end = time.time() + timeout
    t = ""
    while time.time() < end:
        _stop.check()
        t = L.text()
        if pred(t):
            return t
        time.sleep(interval)
    return t


def _click_exact(L, word, region=None):
    for h in L.texts():
        if h[0].strip() == word:
            b = h[2]
            cx, cy = b[0] + b[2] // 2, b[1] + b[3] // 2
            if region and not (region[0] <= cx <= region[0] + region[2]
                               and region[1] <= cy <= region[1] + region[3]):
                continue
            L.click(cx, cy)
            return True
    return False


def _press_f(L):
    L.g.key_down("f")
    time.sleep(0.14)
    L.g.key_up("f")


def _drag_turn(L, dx, steps=8):
    from sc import w32
    w32.mouse_down("right")
    time.sleep(0.06)
    for _ in range(steps):
        w32.move_rel(int(dx), 0)
        time.sleep(0.02)
    w32.mouse_up("right")
    time.sleep(0.35)


def _is_world(t: str) -> bool:
    t = t or ""
    return (("功能轮盘" in t or "召唤马匹" in t) and "会员特权" not in t
            and not ("进度" in t and ("层级" in t or "难度" in t))
            and "待办事项" not in t)


# ---------------------------------------------------------------- 入口
def open_hotel(L, log=None) -> dict:
    """From world/hub: open F2 → hotel tab → card → F → lobby. Returns weekly info."""
    from tasks import hub
    log = _log_factory(log)
    out = {"ok": False, "weekly": None, "weekly_max": None, "error": None}
    # 先回到能用 F2 的地方
    for _ in range(6):
        t = L.text()
        if hub.is_hub(t):
            break
        st = classify(t)
        if st == "lobby":
            w, wm = parse_weekly(t)
            out.update(ok=True, weekly=w, weekly_max=wm, already="lobby")
            return out
        if st == "tier":
            # 层级页可直接点右上角返回大厅，利用已在大厅的状态
            L.click(1478, 51)
            time.sleep(1.5)
            t = L.text()
            if classify(t) == "lobby":
                w, wm = parse_weekly(t)
                out.update(ok=True, weekly=w, weekly_max=wm, already="lobby")
                return out
            continue
        if st in ("pause", "card", "room_idle", "room_door", "combat",
                  "combat_end", "run_other", "settlement"):
            out["error"] = f"start_state:{st}"
            return out
        if _is_world(t):
            L.press("f2")
            time.sleep(1.5)
            if hub.is_hub(L.text()):
                break
            continue
        L.press("esc")
        time.sleep(1.0)
    if not hub.is_hub(L.text()):
        out["error"] = "not_at_hub"
        return out
    tab = hub.read_hotel_tab(L, log)
    if not tab.get("ok"):
        log("旅馆页签没有读到每周积分（继续尝试进入）")
    L.click(*HUB_CARD)
    t = _wait_for(L, lambda s: ("功能轮盘" in s or "召唤马匹" in s
                               or "冲刺" in s or "跳跃" in s) and "希尔伯特旅馆" in s,
                  timeout=14.0)
    if not ("希尔伯特旅馆" in t and ("冲刺" in t or "跳跃" in t or "功能轮盘" in t)):
        out["error"] = "teleport_failed"
        return out
    _press_f(L)
    t = _wait_for(L, lambda s: "会员特权" in s or "每周报酬" in s or "摩登时代层级" in s,
                  timeout=12.0)
    if not ("会员特权" in t or "每周报酬" in t):
        out["error"] = "lobby_not_reached"
        return out
    w, wm = parse_weekly(t)
    if w is None:
        w, wm = tab.get("weekly"), tab.get("weekly_max")
    out.update(ok=True, weekly=w, weekly_max=wm, lobby_text=t[:400])
    log(f"已进入希尔伯特旅馆大厅：每周积分 {w}/{wm}")
    return out


def leave_to_world(L, log=None, tries=8) -> bool:
    """From lobby/tier/hub: click the top-right back arrow (or ESC) until world."""
    log = _log_factory(log)
    for _ in range(tries):
        t = L.text()
        if _is_world(t):
            return True
        st = classify(t)
        if st in ("tier", "lobby"):
            L.click(1478, 51)       # 返回上一层：层级→大厅→大世界
        elif st == "hub":
            L.press("esc")
        elif st == "loading":
            time.sleep(1.5)
            continue
        else:
            L.press("esc")
        time.sleep(1.6)
    return _is_world(L.text())


# ---------------------------------------------------------------- 房间与结算
def _pick_card(L, log):
    L.click(CARD_XS[1], CARD_Y)
    time.sleep(0.7)
    L.click(*CARD_CONFIRM)
    time.sleep(1.5)
    log("已选择中间卡片并确认")


def _fight(L, log, max_seconds=300.0, max_retry=2):
    from tasks.autofight import AutoFight
    budget_end = time.time() + max_seconds
    tries = 0
    while time.time() < budget_end and tries < max_retry:
        _stop.check()
        tries += 1
        remain = max(20.0, budget_end - time.time())
        af = AutoFight(L.g, log=log, simple_mode=True)
        res = af.run_simple(max_seconds=remain, claim=False)
        log(f"旅馆战斗第 {tries} 次：{res}")
        if res == "finished":
            time.sleep(1.2)
            return True
        if res == "stopped":
            return False
        t = L.text()
        if "击败" not in t:
            # 战斗已自然结束/已切到选卡或门界面
            time.sleep(1.0)
            return True
    return False


def _try_next_room(L, log, cur_progress, duration=40.0) -> bool:
    """Best-effort: find and pass one of the next-room doors.

    Uses short forward bursts, rotates the camera when the view stops
    changing, and reacts to F prompts.  Returns True once 进度 advances.
    """
    end = time.time() + duration
    direction = 1
    bursts_in_dir = 0
    while time.time() < end:
        _stop.check()
        t = L.text()
        cur, total = parse_progress(t)
        if cur is not None and cur > cur_progress:
            return True
        prompt = ""
        for k in ("钩索", "开门", "进入下一", "调查", "交互"):
            if k in t and k not in ("选择一扇门",):
                prompt = k
                break
        if prompt:
            log(f"旅馆门：发现提示「{prompt}」，按 F 并前进")
            _press_f(L)
            time.sleep(0.7)
        before = L.frame()
        L.g.key_down("w")
        time.sleep(1.0)
        L.g.key_up("w")
        time.sleep(0.35)
        t = L.text()
        cur2, _ = parse_progress(t)
        if cur2 is not None and cur2 > cur_progress:
            return True
        if "选择一扇门" not in t and "进入下一房间" not in t:
            # 可能进入战斗/加载/事件；交给上层状态机
            return True
        # 视图是否几乎没变（撞墙）
        try:
            import numpy as np
            small_b = before[200:700:8, 300:1240:8].astype("float32")
            small_a = L.frame()[200:700:8, 300:1240:8].astype("float32")
            diff = float(np.abs(small_a - small_b).mean())
        except Exception:
            diff = 10.0
        if diff < 2.0:
            bursts_in_dir += 1
            if bursts_in_dir >= 2:
                log("旅馆门：前进被挡住，转动视角再试")
                _drag_turn(L, 85 * direction, steps=8)
                bursts_in_dir = 0
                if diff < 1.0:
                    direction = -direction
        else:
            bursts_in_dir = 0
    return False


def _settle_run(L, log, from_state=None) -> dict:
    """Finish the current run: ESC → 退出战斗 → 确认 → 结算 → 退出 → 世界。"""
    out = {"settled": False, "rewards": None, "error": None}
    t = L.text()
    st = classify(t)
    if st == "pause" or (from_state or "") == "pause":
        pass
    elif st != "settlement" and st != "exit_confirm":
        L.press("esc")
        time.sleep(1.4)
        t = L.text()
        st = classify(t)
    if st == "pause":
        if not _click_exact(L, "退出战斗") and not _click_exact(L, "保留进度", PAUSE_SAVE_REGION):
            L.click(154, 722)
        time.sleep(1.4)
        t = L.text()
        st = classify(t)
    if st == "exit_confirm" or "是否结算" in t:
        if not _click_exact(L, "确认", SETTLE_CONFIRM_REGION):
            L.click(907, 615)
        t = _wait_for(L, lambda s: classify(s) == "settlement" or "住宿" in s,
                      timeout=8.0)
        st = classify(t)
    if st != "settlement":
        # maybe already in world or unknown; try once more via ESC
        t = L.text()
        if classify(t) == "settlement":
            st = "settlement"
    if st == "settlement":
        out["rewards"] = parse_settlement(t)
        log("旅馆结算：" + str(out["rewards"]))
        if not _click_exact(L, "退出") and not _click_exact(L, "确定"):
            L.click(*SETTLE_EXIT)
        # 结算页退出后回到层级页/大厅（或经加载页），再点右上角回到大世界。
        end = time.time() + 15
        while time.time() < end:
            time.sleep(0.8)
            t2 = L.text()
            c2 = classify(t2)
            if c2 in ("tier", "lobby") or _is_world(t2):
                break
        out["settled"] = leave_to_world(L, log, tries=8)
        if not out["settled"]:
            log("旅馆结算后未确认回到世界")
        return out
    out["error"] = f"settle_state:{classify(t)}"
    return out


# ---------------------------------------------------------------- 主流程
def run_hotel(g=None, log=None, tier=1, difficulty=1, rooms=1, runs=1,
              max_seconds=900.0, progress=None) -> dict:
    """刷取希尔伯特旅馆并核对每周积分。

    tier: 1 摩登时代 / 2 窃语与秘辛 / 3 辉煌岁月
    difficulty: 1..4（难度 I..IV）
    rooms: 本次通关房间数（1..12）；默认 1，结算仍按当前进度给积分。
    runs: 连续刷取次数（每次重新登记入住）。
    """
    from sc.live import Live
    from tasks import hub
    log = _log_factory(log)
    t0 = time.time()
    tier = max(1, min(3, int(tier or 1)))
    difficulty = max(1, min(4, int(difficulty or 1)))
    rooms = max(1, min(12, int(rooms or 1)))
    runs = max(1, min(5, int(runs or 1)))
    res = {"ok": False, "status": "error", "weekly_before": None, "weekly_after": None,
           "delta": None, "settled": False, "runs": [], "rooms_cleared": 0,
           "rewards": [], "error": None, "elapsed": 0.0, "weekly_max": 3000}
    room_progress = 0

    def report(tag, detail):
        if progress:
            try:
                progress(tag, detail)
            except Exception:
                pass

    try:
        L = Live(game=g) if g is not None else Live()
    except Exception as e:  # noqa: BLE001
        res["error"] = f"game_not_available: {e}"
        return res

    def finish(error=None):
        res["elapsed"] = round(time.time() - t0, 1)
        if error:
            res["error"] = error
        if res["settled"] and res["weekly_before"] is not None and res["weekly_after"] is not None:
            res["delta"] = res["weekly_after"] - res["weekly_before"]
            if res["delta"] > 0:
                res.update(ok=True, status="ok",
                           detail=f"每周积分 {res['weekly_before']}→{res['weekly_after']}"
                                  f"（+{res['delta']}），本次结算 {len(res['rewards'])} 次")
            elif res["weekly_before"] >= res["weekly_max"]:
                res.update(ok=True, status="cap",
                           detail=f"每周积分已达上限 {res['weekly_before']}/{res['weekly_max']}")
            else:
                res.update(ok=False, status="mismatch",
                           detail=f"结算后每周积分没有增加：{res['weekly_before']}→"
                                  f"{res['weekly_after']}（预期 > {res['weekly_before']}）")
        elif res["settled"]:
            res.update(ok=False, status="warn",
                       detail="已结算，但没能读到完整的每周积分前后值")
        elif not res["error"]:
            res["error"] = "not_settled"
        return res

    # 第一轮：从大世界/待办事项页进入旅馆大厅
    ent = open_hotel(L, log)
    if not ent.get("ok"):
        return finish("cannot_enter_hotel: " + str(ent.get("error")))
    res["weekly_before"] = ent.get("weekly")
    if res["weekly_before"] is None:
        # 从大厅也能读：每周报酬 X/3000
        w, wm = parse_weekly(L.text())
        res["weekly_before"] = w
        if wm:
            res["weekly_max"] = wm
    log(f"希尔伯特旅馆开始：每周积分 {res['weekly_before']}/{res['weekly_max']}，"
        f"层级={TIER_NAMES[tier]}，难度={difficulty}，每次房间数={rooms}，次数={runs}")

    for run_i in range(runs):
        _stop.check()
        if run_i > 0:
            ent = open_hotel(L, log)
            if not ent.get("ok"):
                res["error"] = "cannot_reenter_hotel: " + str(ent.get("error"))
                break
            if res["weekly_before"] is None:
                res["weekly_before"] = ent.get("weekly")
        report("enter", f"第 {run_i + 1}/{runs} 次：进入大厅")
        # 点层级
        clicked = L.click_text(TIER_NAMES[tier], region=LOBBY_TIER_REGION)
        if not clicked:
            L.click(*{1: (1385, 632), 2: (1210, 712), 3: (1010, 786)}[tier])
        t = _wait_for(L, lambda s: classify(s) == "tier", timeout=10.0)
        if classify(t) != "tier":
            res["error"] = "tier_page_not_reached"
            break
        run_rec = {"index": run_i + 1, "rooms": 0, "settled": False, "resumed": False}
        if "续订客房" in t:
            run_rec["resumed"] = True
            log("检测到已有进行中的旅馆进度：继续该进度（不终止、不丢进度）")
            click_ok = _click_exact(L, "续订客房", (1100, 720, 438, 150)) or \
                _click_exact(L, "续订客房")
            if not click_ok:
                L.click(1392, 793)
        else:
            # 难度 + 推荐阵容（补满 4 人）+ 登记入住
            L.click(*DIFF_POS[difficulty])
            time.sleep(0.5)
            if "推荐搭档" in L.text():
                if L.click_text("推荐搭档", region=(1100, 600, 438, 260)):
                    time.sleep(1.5)
                    t2 = L.text()
                    if "应用" in t2:
                        hits = [h for h in L.texts() if h[0].strip() == "应用"]
                        if hits:
                            b = (hits[-1])[2]
                            L.click(b[0] + b[2] // 2, b[1] + b[3] // 2)
                            time.sleep(2.0)
                            log("已应用推荐搭档阵容（应用成功）")
                # 弹窗关闭后难度选择可能保留；再点一次所选难度，确保一致
                L.click(*DIFF_POS[difficulty])
                time.sleep(0.4)
            if not (_click_exact(L, "登记入住", (1100, 700, 438, 170))
                    or _click_exact(L, "登记入住")):
                L.click(1314, 797)
            time.sleep(0.8)
        # 等待进入房间（进度 X/12 或 开启战斗/选择一扇门）
        t = _wait_for(L, lambda s: parse_progress(s)[0] is not None
                      and classify(s) not in ("tier", "lobby"),
                      timeout=55.0)
        if parse_progress(t)[0] is None:
            res["error"] = "run_not_started"
            break
        cur, total_rooms = parse_progress(t)
        room_progress = max(room_progress, int(cur or 1))
        log(f"旅馆第 {run_i + 1} 次开始：进度 {cur}/{total_rooms}")
        fights = 0
        deadline = min(time.time() + max_seconds, t0 + max_seconds + 60)
        last_state = None
        stall = 0
        run_ctx = "play"
        while time.time() < deadline:
            _stop.check()
            t = L.text()
            st = classify(t)
            if st != last_state:
                last_state = st
                stall = 0
                report("state", f"{st} · 进度 {parse_progress(t)[0] or cur}/{total_rooms}")
            else:
                stall += 1
            if st == "loading":
                time.sleep(1.2)
                continue
            if st == "card":
                _pick_card(L, log)
                continue
            if st == "room_idle":
                log("旅馆：按 F 开启战斗")
                _press_f(L)
                t2 = _wait_for(L, lambda s: classify(s) in ("combat", "card", "room_door")
                               or "击败" in s, timeout=8.0)
                if classify(t2) == "combat" or "击败" in t2:
                    ok = _fight(L, log, max_seconds=max(30.0, deadline - time.time()))
                    if ok:
                        fights += 1
                        run_rec["rooms"] = fights
                        res["rooms_cleared"] += 1
                        log(f"旅馆：房间战斗完成 {fights}（进度 {cur}/{total_rooms}）")
                        report("fight", f"第 {fights} 间完成，进度 {cur}/{total_rooms}")
                    else:
                        log("旅馆：战斗未确认完成")
                continue
            if st == "combat":
                ok = _fight(L, log, max_seconds=max(30.0, deadline - time.time()))
                if ok:
                    fights += 1
                    run_rec["rooms"] = fights
                    res["rooms_cleared"] += 1
                    report("fight", f"第 {fights} 间完成")
                continue
            if st == "combat_end":
                time.sleep(1.5)
                continue
            if st == "room_door":
                cur_now, _tot = parse_progress(t)
                if fights >= rooms:
                    log(f"已达到本次计划房间数 {rooms}，结束并结算")
                    break
                report("door", f"寻找下一扇门（当前进度 {cur_now}/{total_rooms}）")
                if _try_next_room(L, log, cur_now or cur, duration=45.0):
                    log("旅馆：已进入下一房间")
                    cur, total_rooms = parse_progress(L.text())
                    report("state", f"next room · 进度 {cur}/{total_rooms}")
                    continue
                log("旅馆：45 秒内未找到下一扇门，保留当前进度并结算")
                break
            if st == "settlement":
                sres = _settle_run(L, log, "settlement")
                run_rec["settled"] = sres.get("settled", False)
                if sres.get("rewards"):
                    res["rewards"].append(sres["rewards"])
                res["settled"] = res["settled"] or bool(sres.get("settled"))
                break
            if st == "exit_confirm":
                sres = _settle_run(L, log, "exit_confirm")
                run_rec["settled"] = sres.get("settled", False)
                if sres.get("rewards"):
                    res["rewards"].append(sres["rewards"])
                res["settled"] = res["settled"] or bool(sres.get("settled"))
                break
            if st == "pause":
                sres = _settle_run(L, log, "pause")
                run_rec["settled"] = sres.get("settled", False)
                if sres.get("rewards"):
                    res["rewards"].append(sres["rewards"])
                res["settled"] = res["settled"] or bool(sres.get("settled"))
                break
            if st == "world":
                # 意外回到世界：视为本房间结束
                log("旅馆：已回到大世界")
                break
            if st == "unknown":
                if stall >= 12:
                    log("旅馆：画面长时间未识别，尝试安全退出并结算")
                    sres = _settle_run(L, log)
                    run_rec["settled"] = sres.get("settled", False)
                    if sres.get("rewards"):
                        res["rewards"].append(sres["rewards"])
                    res["settled"] = res["settled"] or bool(sres.get("settled"))
                    break
                time.sleep(1.0)
                continue
            # tier/lobby/hub 等意外页面：等待
            time.sleep(1.0)
        else:
            log("旅馆：达到时间上限，退出并结算")
        # 若尚未结算则执行结算
        if not run_rec.get("settled") and classify(L.text()) not in ("world",):
            sres = _settle_run(L, log)
            run_rec["settled"] = sres.get("settled", False)
            if sres.get("rewards"):
                res["rewards"].append(sres["rewards"])
            res["settled"] = res["settled"] or bool(sres.get("settled"))
        if not run_rec.get("settled"):
            log(f"旅馆第 {run_i + 1} 次未确认结算：{classify(L.text())}")
            res["error"] = res.get("error") or "settle_unconfirmed"
        res["runs"].append(run_rec)

    # 结算后重新读 F2 旅馆页 → 每周积分
    try:
        if "功能轮盘" not in L.text() and "召唤马匹" not in L.text():
            leave_to_world(L, log)
        tab = hub.read_hotel_tab(L, log)
        if tab.get("ok"):
            res["weekly_after"] = tab.get("weekly")
        hub.close_hub(L)
    except Exception as e:  # noqa: BLE001
        log(f"读取旅馆周积分失败：{e}")
    if res["settled"] and res["weekly_before"] is not None and res["weekly_after"] is not None:
        bal = res["weekly_after"] - res["weekly_before"]
        if bal > 0 or res["weekly_before"] >= res["weekly_max"]:
            res["ok"] = True
        else:
            res["status"] = "mismatch"
    return finish()
