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
from sc.live_guard import GuardAbort, GuardedLive, LiveGuard
from tasks import hotel_strategy as _hs

TIER_NAMES = {1: "摩登时代层级", 2: "窃语与秘辛层级", 3: "辉煌岁月层级"}
DIFF_NAMES = {1: "难度I", 2: "难度II", 3: "难度III", 4: "难度IV"}
DIFF_POS = {1: (138, 798), 2: (336, 798), 3: (535, 798), 4: (733, 798)}
HUB_TAB_HOTEL = (764, 192)
HUB_CARD = (450, 480)
LOBBY_TIER_REGION = (880, 500, 658, 370)
CARD_XS = (377, 756, 1122)
CARD_Y = 450
CARD_CONFIRM = (1372, 803)
TEAM_SLOTS = ((590, 719), (680, 719), (770, 719), (860, 719))
ROSTER_COLS = (72, 180, 295, 407)
ROSTER_ROWS = (135, 285, 420, 550)
# 本账号图鉴按等级降序：Lv50 汀思黎/厄什栗、Lv40 侦探、Lv30 馨西亚二世/阿芙/法索/尔阁。
# 固定位置赋值避免 OCR 详情延迟导致角色错配（曾把主控错设成汀思黎）。
ROSTER_KNOWN = {
    "厄什栗": (180, 135),
    "馨西亚二世": (407, 135),
    "法索": (180, 285),
    "尔阁": (295, 285),
}
HOTEL_TEAM_MAIN = "厄什栗"          # 攻略/社区常用名：灰姑娘
# 攻略通用协战：馨西亚二世（聚怪/增伤）+ 考狄莱（破韧）+ 尔阁（无视防御增伤）。
# 考狄莱未入队/识别不到时由 configure_team 的不足补位逻辑处理。
HOTEL_TEAM_PARTNERS = ("馨西亚二世", "考狄莱", "尔阁")
DOOR_AIM = 750.0
DOOR_TOL = 40.0          # 精确上台门槛（>180 斜向接近，40..180 小角度转镜头微调）
DOOR_FAR_TOL = 180.0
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
    for k in ("住宿中止", "住宿完成", "探索结算", "挑战完成", "通关结算",
              "退房离店", "战斗失败"):
        if k in flat:
            out["kind"] = k
            break
    if not out["kind"] and "重新挑战" in flat and "会员特权" in flat:
        out["kind"] = "退房离店"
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
    if ("住宿中止" in t or "住宿完成" in t or "探索结算" in t or "挑战完成" in t
            or "退房离店" in t or ("重新挑战" in t and "会员特权" in t)) \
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


def _is_summary(t: str) -> bool:
    """The full-clear settlement summary (退房离店 / +500 summary page).

    Live 2026-12-25 02:16: the 12/12 summary contains rows labeled
    「获得礼宾卡 12」; the old reward-popup handler matched 「获得礼宾卡」 and
    clicked blank every 2s forever, never reaching 「退出」.  Always test for
    the summary before treating a screen as a reward overlay.
    """
    t = t or ""
    return ("每周报酬" in t and "退出" in t and bool(re.search(r"\+\s*\d+", t))
            and ("退房离店" in t or "重新挑战" in t or "会员特权" in t))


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
            # 0.05s 轻点偶发被卡顿的游戏漏掉（实机 12-26 02:08 出现过）；
            # 按住 0.3s 更稳，且不会触发自动重复。
            try:
                _hold_key(L, "f2", 0.30)
            except Exception:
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
# ---------------------------------------------------------------- 阵容与选卡
def _canon_hotel_name(name: str) -> str:
    s = (name or "").strip()
    if s == "灰姑娘":
        return "厄什栗"
    return s


def _parse_detail_name(text: str):
    """从「选择角色」详情 OCR 提取角色名（白名单校验 + 绝技名兜底）。"""
    return _hs.character_from_text(text)


def _roster_scroll_to(L, page: int):
    """把图鉴列表滚到顶部(page=0)/底部(page=1)；扫描与点选共用同一坐标系。"""
    try:
        L.scroll(240, 360, 30 if page == 0 else -30)
    except Exception:
        pass
    time.sleep(0.75)


def _scan_roster_view(L, log=None, page: int = 0):
    """扫描当前可见的 4×4 图鉴，返回 {名字: (x, y, page)}。

    点击图鉴格后右侧详情会延迟刷新；只在读到**白名单角色名**且连续两次
    一致、且未重复出现时才接受，避免把「异常/直伤/解。」这类标签或上一格
    的名字当成新角色（2026-12-26 实机：15 分钟两屏扫描出现 4 个错名）。
    """
    log = _log_factory(log)
    found = {}
    before = _parse_detail_name(L.text())
    for idx, (y, x) in enumerate((yy, xx) for yy in ROSTER_ROWS for xx in ROSTER_COLS):
        _stop.check()
        L.click(x, y)
        t_click = time.time()
        time.sleep(0.35)
        last = None
        stable = 0
        deadline = t_click + 2.2
        accepted = None
        while True:
            try:
                t = L.text()
            except Exception:
                t = ""
            parsed = _parse_detail_name(t)
            if parsed and parsed not in found:
                if parsed == last:
                    stable += 1
                else:
                    last, stable = parsed, 1
                if stable >= 2:
                    # 第一格可能仍是点击前详情；至少等 1.2s 让它刷新，超时前若一直
                    # 是同一个合法名字则视为该格本身（例如第一位就是它）。
                    if idx == 0 and parsed == before and time.time() < t_click + 1.2:
                        pass
                    else:
                        accepted = parsed
                        break
            else:
                last, stable = None, 0
            if time.time() >= deadline:
                if last and last not in found:
                    accepted = last
                break
            time.sleep(0.25)
        if accepted:
            found[accepted] = (x, y, page)
    for n, pos in found.items():
        log(f"旅馆图鉴：{n} @(第{page + 1}屏 {pos[0]},{pos[1]})")
    return found


def _discover_roster(L, log=None):
    """扫当前图鉴页，返回 {名字: (x, y, page)}。

    当前账号图鉴为 4×4 共 16 人（12-26 实机），滚轮不会换出新一屏；只扫一屏，
    避免重复扫描耗时和错名。若账号图鉴超过一屏，靠前可见的角色仍可自动选到。
    """
    log = _log_factory(log)
    _roster_scroll_to(L, 0)
    roster = _scan_roster_view(L, log, 0)
    log(f"旅馆图鉴扫描：本屏识别 {len(roster)} 人")
    return roster


def _scan_roster(L, wanted, log):
    """当前画面扫描指定角色（非自动模式的兜底；不会滚动列表）。"""
    view = _scan_roster_view(L, log, 0)
    want = {_canon_hotel_name(w) for w in wanted}
    found = {}
    for name, pos in view.items():
        if name in want:
            found[name] = (pos[0], pos[1])
    return found


def _open_lineup(L, log) -> bool:
    """从层级页打开「选择角色」；已在该页则直接返回 True。"""
    t = L.text()
    if "选择角色" in t or "搭档预览" in t or "选择主控角色" in t:
        return True
    if classify(t) != "tier":
        log("旅馆阵容：当前不在层级/阵容页，跳过")
        return False
    time.sleep(1.0)
    opened = False
    # 已配置阵容时，层级页右下角有金色「配置阵容」按钮（避开上方的同名小标题）。
    for opener in (lambda: _click_exact(L, "配置阵容", (1020, 760, 520, 110)),
                   lambda: _click_exact(L, "配置阵容"),
                   lambda: L.click(1188, 705)):
        opener()
        t = _wait_for(L, lambda s: ("选择角色" in s or "搭档预览" in s
                                    or "选择主控角色" in s), timeout=5.0)
        opened = ("选择角色" in t or "搭档预览" in t or "选择主控角色" in t)
        if opened:
            break
        time.sleep(0.7)
    if not opened:
        log("旅馆阵容：未能打开「选择角色」页")
    return opened


def _clear_lineup(L, log=None) -> bool:
    """点「选择角色」页右下角垃圾桶清空当前队伍，避免把已在队里的角色再选一次。

    实机 12-26：不清队时若目标协战已在别的槽位，直接按 2/3/4 槽位点它可能不生效，
    最终队伍会缺位或主控没换。垃圾桶在队伍栏上方右侧（1538×870 下的 1455,651），
    如弹出确认框则点确认。
    """
    log = _log_factory(log)
    t = L.text()
    if "选择角色" not in t and "选择主控角色" not in t:
        return False
    L.click(1455, 651)
    time.sleep(0.9)
    t = L.text()
    if ("清空" in t or "移除" in t or "卸下" in t) and ("确认" in t or "确定" in t):
        if not (_click_exact(L, "确认") or _click_exact(L, "确定")):
            log("旅馆阵容：清空确认框未找到确认按钮")
        time.sleep(0.9)
        t = L.text()
    log("旅馆阵容：已清空当前队伍（此后按主控+协战重新落位）")
    return "选择角色" in t or "选择主控角色" in t


def configure_team(L, log=None, main=HOTEL_TEAM_MAIN,
                   partners=HOTEL_TEAM_PARTNERS, roster=None,
                   clear: bool = True) -> bool:
    """把主控设为 ``main`` 并配置最多 3 名协战（2/3/4 号位）。

    roster 为 ``_discover_roster`` 的结果时按名字选位（自动择优）；
    未给 roster 时沿用固定图鉴位置/当前画面扫描的旧行为。
    """
    log = _log_factory(log)
    if not _open_lineup(L, log):
        return False
    t = L.text()
    if "选择角色" in t and "搭档预览" in t:
        L.click_text("选择角色") or L.click(140, 45)
        time.sleep(0.5)
    if clear:
        _clear_lineup(L, log)
    wanted = [_canon_hotel_name(main)] + [_canon_hotel_name(p) for p in partners]
    if roster:
        found = {name: roster[name] for name in wanted if name in roster}
        log("旅馆阵容：按账号现有图鉴自动择优 → "
            + "/".join(wanted))
    elif all(name in ROSTER_KNOWN for name in wanted):
        found = {name: ROSTER_KNOWN[name] for name in wanted}
        log("旅馆阵容：按图鉴固定位置配置（避免 OCR 详情延迟错配）")
    else:
        found = _scan_roster(L, wanted, log)
    if wanted[0] not in found:
        log(f"旅馆阵容：未找到主控角色 {wanted[0]}，保留当前阵容")
        return False
    for i, name in enumerate(wanted):
        pos = found.get(name)
        if not pos:
            log(f"旅馆阵容：未找到 {name}，保留第 {i + 1} 位")
            continue
        page = int(pos[2]) if len(pos) > 2 else None
        L.click(*TEAM_SLOTS[i])
        time.sleep(0.55)
        if page is not None:
            _roster_scroll_to(L, page)
        L.click(pos[0], pos[1])
        time.sleep(1.0)
        log(f"旅馆阵容：第 {i + 1} 位 → {name} @{pos[:2]}")
        # 选完后再滚回顶部，方便下一次按名字点击（若下一位也在底部则会再切回）。
        if page is not None:
            _roster_scroll_to(L, 0)
    time.sleep(0.4)
    return True


def _card_col_of(x: float) -> int:
    return 0 if x < 540 else (1 if x < 940 else 2)


def _card_columns(entries, title):
    cols = [{"name": "", "text": []} for _ in range(3)]
    for h in entries:
        s = str(h[0]).strip()
        b = h[-1]
        if not s:
            continue
        x = b[0] + b[2] // 2
        y = b[1] + b[3] // 2
        if y < 280 or y > 600:
            continue
        if (any(k in s for k in ("UID", "ms", "查看", "简述", "确认", "选择角色", "搭档预览"))
                or s in ("催化剂选择", "礼宾卡选择", "纪念品选择")):
            continue
        col = _card_col_of(x)
        if (300 <= y <= 400 and 2 <= len(s) <= 9
                and re.search(r"[\u4e00-\u9fff]", s) and "Lv" not in s
                and not re.search(r"[，。；,;：:【\[]", s)):
            if not cols[col]["name"]:
                cols[col]["name"] = s
        cols[col]["text"].append(s)
    return cols


def _score_card(title: str, col: dict, strategy: str = "cinderella") -> int:
    """按当前主控流派评分；默认灰姑娘高频普攻/淬火流。"""
    return _hs.score_card(title, col, strategy)


def _pick_card(L, log, strategy: str = "cinderella"):
    """选一张当页卡牌并确认；不会在过渡/已选卡片页上重复点。"""
    titles = ("催化剂选择", "礼宾卡选择", "纪念品选择")
    t = L.text()
    # 新卡/奖励揭晓页也带「催化剂选择」标题（单张 Bonus 卡 + 点击空白处关闭），不是选卡界面。
    if "点击空白处关闭" in t or "点击空白区域关闭" in t or "点击空白处" in t:
        log("卡牌奖励揭晓：点击空白处关闭")
        L.click(300, 300)
        time.sleep(1.0)
        return
    title = next((w for w in titles if w in t), None)
    if not title:
        return
    for _ in range(25):
        _stop.check()
        t = L.text()
        if title not in t:
            return
        cols = _card_columns(L.texts(), title)
        present = [i for i in range(3) if cols[i]["name"]]
        if len(present) >= 2:
            col = max(range(3), key=lambda i: (_score_card(title, cols[i], strategy)
                                               if cols[i]["name"] else -999))
            log(f"{title}：选第 {col + 1} 列「{cols[col]['name'] or '?'}」（流派 {strategy}）")
            L.click(CARD_XS[col], CARD_Y)
            time.sleep(0.7)
            if not (_click_exact(L, "确认") or _click_exact(L, "确定")):
                L.click(*CARD_CONFIRM)
            time.sleep(1.4)
            return
        time.sleep(0.6)
    log(f"{title}：未读出三列卡牌，等待画面更新")


def _fight_ex(L, log, max_seconds=300.0, max_retry=2, support_plan=None):
    """One hotel fight round, returning an explicit status string.

    ``finished``   combat ended / victory prompt handled (same as old True)
    ``handoff``    a monthly-card overlay was cleared but the restored screen is
                   no longer the combat HUD -> hotel main loop re-classifies it
    ``network_*`` / ``monthly_card_unresolved`` are raised as GuardAbort so the
    hotel wrapper can stop this run honestly (never report a fake success).
    """
    from tasks.autofight import AutoFight
    guard = getattr(L, "_guard", None)
    budget_end = time.time() + max_seconds
    tries = 0
    epoch0 = getattr(guard, "network_epoch", 0) if guard is not None else 0
    while time.time() < budget_end and tries < max_retry:
        _stop.check()
        tries += 1
        remain = max(20.0, budget_end - time.time())
        # Passing the same guard shares monthly click budgets/diagnostics with
        # the hotel proxy; AutoFight releases the held attack button itself
        # before any overlay click and resumes only on a confirmed combat HUD.
        af = AutoFight(L.g, log=log, simple_mode=True, guard=guard)
        res = af.run_simple(max_seconds=remain, claim=False, approach=True,
                            support_keys=support_plan)
        log(f"旅馆战斗第 {tries} 次：{res}")
        if res == "finished":
            time.sleep(1.2)
            return "finished"
        if res == "stopped":
            return "stopped"
        if res == "handoff":
            if guard is not None and getattr(guard, "network_epoch", 0) != epoch0:
                raise GuardAbort("network_interrupted",
                                 "网络恢复后战斗画面已离开原酒店战斗界面（未确认结算/胜利）")
            return "handoff"
        abort = getattr(af, "last_abort", None)
        if isinstance(abort, GuardAbort):
            raise abort
        if str(res).startswith(("network_", "monthly_")):
            raise GuardAbort(str(res), f"AutoFight 返回 {res}")
        t = L.text()
        if guard is not None and getattr(guard, "network_epoch", 0) != epoch0:
            st_now = classify(t)
            if st_now not in ("combat", "card", "room_door", "settlement",
                              "exit_confirm", "pause", "combat_end"):
                raise GuardAbort("network_interrupted",
                                 f"网络恢复后画面未回到酒店战斗（识别为 {st_now}）：{t[:100]!r}")
        if "击败" not in t:
            # 战斗已自然结束/已切到选卡或门界面
            time.sleep(1.0)
            return "finished"
    return "failed"


def _fight(L, log, max_seconds=300.0, max_retry=2, support_plan=None):
    """Backward-compatible bool wrapper used by older tools/jobs."""
    return _fight_ex(L, log, max_seconds=max_seconds, max_retry=max_retry,
                     support_plan=support_plan) == "finished"


def _start_prompt(L, text=None) -> bool:
    """True only when the 「开启战斗」 interaction prompt is actually available.

    The room objective (left side of the screen) also reads 「开启战斗」 even
    while the character is several metres from the sandglass.  Live 2026-12-25
    02:06–02:07: after resuming a saved run at 11/12 the character stood away
    from the sandglass, but the objective alone made the old helper think the
    prompt was up; it pressed F repeatedly without walking and never started
    the fight.  Require either two OCR hits (objective + prompt) or an
    「开启战斗」 hit in the central/right part of the screen where the actual
    interaction prompt appears.
    """
    t = text if text is not None else L.text()
    if "开启战斗" not in t:
        return False
    if t.count("开启战斗") >= 2:
        return True
    try:
        for h in L.texts():
            if re.sub(r"\s+", "", str(h[0])) == "开启战斗":
                b = h[2]
                cx, cy = b[0] + b[2] // 2, b[1] + b[3] // 2
                if cx >= 300 and 160 <= cy <= 780:
                    return True
    except Exception:
        pass
    return False


def _approach_and_start(L, log):
    """房间待机：在沙漏旁直接 F；否则短步 W 靠近沙漏直到出现提示再 F。"""
    t = L.text()
    if "击败所有敌人" in t:
        return True
    if _start_prompt(L, t):
        log("旅馆：按 F 开启战斗")
        _press_f(L)
        time.sleep(0.8)
        return True
    for i in range(16):
        _stop.check()
        _hold_key(L, "w", 0.28)
        time.sleep(0.16)
        t = L.text()
        if "击败所有敌人" in t:
            return True
        if _start_prompt(L, t):
            log(f"旅馆：走近沙漏后出现开启战斗提示（{i + 1} 步），按 F")
            _press_f(L)
            time.sleep(0.8)
            return True
    log("旅馆：未找到沙漏「开启战斗」提示")
    return False


def _hold_key(L, key, duration):
    L.g.key_down(key)
    time.sleep(duration)
    L.g.key_up(key)


def _hold_keys(L, keys, duration):
    """同时按住多个方向键（如 W+D 斜向朝门接近）。"""
    keys = [k for k in keys if k]
    for k in keys:
        L.g.key_down(k)
    try:
        time.sleep(duration)
    finally:
        for k in reversed(keys):
            L.g.key_up(k)


def _door_labels(L):
    out = []
    try:
        for h in L.texts():
            s = re.sub(r"\s+", "", str(h[0]))
            if "战头" in s:
                s = s.replace("战头", "战斗")
            if "战斗" in s:
                kind = "battle"
            elif "随机事件" in s or s.endswith("事件"):
                kind = "event"
            elif "补给" in s or "商店" in s:
                kind = "shop"
            elif "休整" in s or "休息" in s:
                kind = "rest"
            else:
                continue
            b = h[-1]
            out.append({"kind": kind, "label": s,
                        "x": b[0] + b[2] // 2, "y": b[1] + b[3] // 2})
    except Exception:
        pass
    return out


def _door_rank(d):
    s = d["label"]
    if s == "战斗":
        return 0
    if d["kind"] == "battle":
        return 1
    if d["kind"] == "rest":
        return 2
    if d["kind"] == "shop":
        return 3
    if d["kind"] == "event":
        return 4
    return 9


def _reset_pose(L, log, timeout=45.0) -> bool:
    """暂停 → 脱离卡死：回到能看见门墙的固定位置，避免卡在墙角/背对门。

    刚切完卡牌时 ESC 可能落在过场上而不打开菜单，因此重试几次再判定失败。
    """
    t = L.text()
    for attempt in range(4):
        if classify(t) == "pause" or "脱离卡死" in t:
            break
        L.press("esc")
        time.sleep(0.7)
        t = _wait_for(L, lambda s: classify(s) == "pause" or "脱离卡死" in s,
                      timeout=4.0)
        if classify(t) == "pause" or "脱离卡死" in t:
            break
        log(f"旅馆门：等待暂停菜单 {attempt + 1}/4 未出现，重试 ESC")
        time.sleep(0.6)
    if "脱离卡死" not in t:
        log("旅馆门：暂停菜单没有「脱离卡死」")
        return False
    if not _click_exact(L, "脱离卡死"):
        L.click(1434, 798)
    # 点击后先确认画面真的离开选门界面（进入加载/重置），避免刚点完就误判已复位。
    end = time.time() + timeout
    left_door_ui = False
    while time.time() < end:
        _stop.check()
        time.sleep(0.9)
        t = L.text()
        if "选择一扇门" not in t:
            left_door_ui = True
            continue
        if (left_door_ui and "位置重置中" not in t and "重归白银城" not in t
                and "进度" in t and classify(t) == "room_door"):
            time.sleep(1.2)
            return True
    log("旅馆门：脱离卡死等待超时")
    return False


def _mouse_turn(L, mouse_dx, settle=0.22):
    """相对移动鼠标转动镜头：实测鼠标向右(+)使门标 x 减小，约 12px 鼠标/px 门标。"""
    try:
        from sc import w32
    except Exception:
        return
    total = int(max(-2600.0, min(2600.0, mouse_dx)))
    if abs(total) < 20:
        return
    # 分块发送，避免指针贴屏幕边时一次移动被截断
    remain = total
    while abs(remain) >= 40:
        step = 400 if remain > 0 else -400
        if abs(remain) < abs(step):
            step = remain
        w32.move_rel(int(step), 0)
        remain -= step
        time.sleep(0.06)
    time.sleep(settle)


def _try_next_room(L, log, cur_progress, duration=95.0) -> bool:
    """过门：先「脱离卡死」复位视角，再转镜头找门、鼠标对准、W 前进/绕障。

    - 战斗门优先；只有补给/休整门（无事件门）时走它。
    - 门标被角色/回血桌遮挡时继续前进；侧移绕桌；F 钩索不做判定。
    - 每次尝试先复位（避免卡牌/重塑页面后镜头俯仰异常），失败可复位再试。
    """
    for attempt in range(3):
        _stop.check()
        if not _reset_pose(L, log):
            log(f"旅馆门：复位失败（第 {attempt + 1}/3 次），稍后重试")
            time.sleep(1.5)
            continue
        t = L.text()
        log("旅馆门：复位后 " + t[:120].replace("\n", " | "))
        end = time.time() + duration
        committed = False
        blind = 0.0
        blind_steps = 0
        optional_hall = ("可选" in t and "消耗精力" in t)
        hall_walk_steps = 0
        last_xy = None
        last_w = False
        stuck = 0
        side_steps = 0
        turned = 0
        locked_label = None
        miss = 0
        while time.time() < end:
            _stop.check()
            t = L.text()
            cur = parse_progress(t)[0]
            if cur is not None and cur > cur_progress:
                log(f"旅馆门：进度 {cur_progress}→{cur}")
                return True
            if "选择一扇门" not in t and "进入下一房间" not in t:
                if (classify(t) == "loading" or "重归白银城" in t
                        or "位置重置中" in t or re.search(r"\d+\s*%", t)
                        or "旅馆长廊" in t):
                    time.sleep(1.0)
                    continue
                time.sleep(0.2)
                t2 = L.text()
                if "选择一扇门" not in t2 and "进入下一房间" not in t2:
                    log("旅馆门：已离开选门画面")
                    return True
                t = t2
            in_shop = ("恢复生命值" in t) or ("购买" in t)
            labels = _door_labels(L)
            target = None
            if locked_label:
                # 锁定同一扇门：多个战斗门（如「战斗」与「无伤战斗」）时不能来回切换目标。
                target = next((d for d in labels if d["label"] == locked_label), None)
            if target is None and not committed:
                battles = sorted([d for d in labels if d["kind"] == "battle"], key=_door_rank)
                if battles:
                    target = battles[0]
                    locked_label = target["label"]
                elif not in_shop:
                    non_event = [d for d in labels if d["kind"] in ("shop", "rest")]
                    if non_event and not any(d["kind"] == "event" for d in labels):
                        target = sorted(non_event, key=_door_rank)[0]
                        locked_label = target["label"]
            if target is None:
                if committed and blind < 8.0:
                    blind += 0.55
                    blind_steps += 1
                    log(f"旅馆门：门标暂时消失，继续前进 {blind:.1f}s")
                    if blind_steps % 2 == 0:
                        key = "d" if (side_steps // 3) % 2 == 0 else "a"
                        log(f"旅馆门：盲走绕障侧移 {key}")
                        _hold_key(L, key, 0.5)
                        time.sleep(0.15)
                        side_steps += 1
                    _hold_key(L, "w", 0.55)
                    time.sleep(0.15)
                    continue
                if locked_label and miss < 2:
                    # OCR 偶发漏读：暂不切目标/不转镜头，稍等重读。
                    miss += 1
                    time.sleep(0.22)
                    continue
                if optional_hall:
                    # 第 5 层大奖励厅：门标常被角色挡住或 OCR 读不出；先走近/用 F 钩索到门边。
                    if "钩索" in t:
                        log("旅馆大厅：按 F 钩索靠近门")
                        _press_f(L)
                        time.sleep(1.4)
                        miss = 0
                        last_w = False
                        continue
                    if hall_walk_steps < 7:
                        hall_walk_steps += 1
                        log(f"旅馆大厅：未读到门标，向前找门 {hall_walk_steps}/7")
                        _hold_key(L, "w", 0.55)
                        time.sleep(0.18)
                        continue
                committed = False
                blind = 0.0
                last_w = False
                locked_label = None
                miss = 0
                turned += 1
                log(f"旅馆门：转动视角找门 {turned}（当前 {[d['label'] for d in labels]}）")
                _mouse_turn(L, -1800)
                continue
            miss = 0
            err = target["x"] - DOOR_AIM
            if abs(err) > DOOR_FAR_TOL:
                # 大偏差：只横移不接近时，大厅里远离中心的门标可能消失；先 W+侧键斜向朝门走。
                side = "d" if err > 0 else "a"
                log(f"旅馆门：朝 {target['label']} 斜向接近 W+{side} "
                    f"x={target['x']} err={err:.0f}")
                if not committed:
                    committed = True
                    log(f"旅馆门：锁定 {target['label']} 开始接近")
                blind = 0.0
                blind_steps = 0
                stuck = 0
                _hold_keys(L, ("w", side), 0.45)
                time.sleep(0.18)
                last_w = False
                continue
            if abs(err) > DOOR_TOL:
                # 靠近后用小角度转镜头精调（大角度会丢门标；小步可控）。
                dx = max(-1500.0, min(1500.0, err * 9.0))
                log(f"旅馆门：微调镜头对准 {target['label']} x={target['x']} "
                    f"err={err:.0f} dx={dx:.0f}")
                if not committed:
                    committed = True
                    log(f"旅馆门：锁定 {target['label']} 开始接近")
                blind = 0.0
                blind_steps = 0
                _mouse_turn(L, dx)
                last_w = False
                continue
            blind = 0.0
            blind_steps = 0
            if not committed:
                log(f"旅馆门：对准 {target['label']} x={target['x']} y={target['y']}")
                committed = True
            xy = (target["x"], target["y"])
            if last_w and last_xy is not None and (
                    abs(xy[0] - last_xy[0]) <= 12 and abs(xy[1] - last_xy[1]) <= 10):
                stuck += 1
            else:
                stuck = 0
            last_xy = xy
            last_w = True
            if stuck >= 2:
                key = "d" if (side_steps // 3) % 2 == 0 else "a"
                log(f"旅馆门：前方被桌子/障碍挡住，向{'右' if key == 'd' else '左'}侧移绕行")
                _hold_key(L, key, 0.55)
                time.sleep(0.22)
                side_steps += 1
                stuck = 0
                last_w = False
                continue
            _hold_key(L, "w", 0.55)
            time.sleep(0.15)
        t = L.text()
        cur = parse_progress(t)[0]
        if (cur is not None and cur > cur_progress) or (
                "选择一扇门" not in t and "进入下一房间" not in t):
            return True
        if attempt == 0:
            log("旅馆门：本次未通过，复位后重试")
    log("旅馆门：过门超时")
    return False


def _settle_run(L, log, from_state=None) -> dict:
    """结算本局：ESC → 退出战斗 → 确认 → 奖励弹窗 → 结算页 → 退出 → 回层级/世界."""
    out = {"settled": False, "rewards": None, "error": None, "returned": False}
    t = L.text()
    st = classify(t)
    summary_here = _is_summary(t)
    if not summary_here and st not in ("pause", "settlement", "exit_confirm") and "是否结算" not in t:
        L.press("esc")
        time.sleep(1.4)
        t = L.text()
        st = classify(t)
    if st == "pause" or "暂停中" in t:
        if not _click_exact(L, "退出战斗"):
            _click_exact(L, "保留进度", PAUSE_SAVE_REGION)
        time.sleep(1.4)
        t = L.text()
    end = time.time() + 55
    while time.time() < end:
        _stop.check()
        t = L.text()
        st = classify(t)
        # Summary first: it contains rows like 「获得礼宾卡 12」 which used to be
        # mistaken for the reward overlay and clicked forever.
        if _is_summary(t):
            out["rewards"] = parse_settlement(t)
            log("旅馆结算：" + str(out["rewards"]))
            out["settled"] = True
            if not _click_exact(L, "退出"):
                L.click(*SETTLE_EXIT)
            # 退出后先进入加载页（重归白银城），再回到层级/大厅。
            wend = time.time() + 45
            while time.time() < wend:
                time.sleep(1.0)
                t2 = L.text()
                c2 = classify(t2)
                if c2 in ("tier", "lobby", "world", "hub"):
                    break
            out["returned"] = leave_to_world(L, log, tries=10)
            if not out["returned"]:
                log("旅馆结算后未确认回到世界")
            return out
        # 首次通关结算时先弹「已获得」道具页，必须点空白关闭后才出现结算页。
        if ("点击空白区域关闭" in t or "点击空白处关闭" in t
                or "点击空白处" in t
                or ("已获得" in t and "退出" not in t and "每周报酬" not in t)
                or ("获得礼宾卡" in t and "每周报酬" not in t)):
            log("旅馆结算：关闭奖励获得弹窗")
            L.click(300, 300)
            time.sleep(1.2)
            continue
        if st == "exit_confirm" or "是否结算" in t or ("客房寻珍" in t and "确认" in t):
            log("旅馆结算：确认结算提示")
            if not _click_exact(L, "确认", SETTLE_CONFIRM_REGION):
                _click_exact(L, "确认") or L.click(1190, 795)
            time.sleep(2.0)
            continue
        if st == "pause" or "暂停中" in t:
            log("旅馆结算：点击「退出战斗」")
            if not _click_exact(L, "退出战斗"):
                L.click(154, 794)
            time.sleep(2.2)
            continue
        time.sleep(0.8)
    out["error"] = f"settle_state:{classify(L.text())}"
    return out


# ---------------------------------------------------------------- 难度选择
def _difficulty_locked(text: str) -> bool:
    """层级页 OCR：点到未解锁难度时右下红字「危情等级达到N级且通关上一难度后解锁」。"""
    flat = (text or "").replace(" ", "").replace("\n", "")
    return "后解锁" in flat or ("危情等级达到" in flat and "解锁" in flat)


def _difficulty_needs_self_select(text: str) -> bool:
    """层级页 OCR：难度 III/IV 启用「自选奖励（自选启示）」时按钮变为自选奖励。

    实机 12-26：摩登时代 III 页末按钮是「自选奖励」而不是「配置阵容/登记入住」；
    选完两种启示才可入住。该选择流程尚未自动化，自动难度先跳过这一档。
    """
    flat = (text or "").replace(" ", "").replace("\n", "")
    return "自选奖励" in flat or "自选启示" in flat


def _select_difficulty(L, preferred: int, log) -> int | None:
    """选择难度并核对解锁状态；preferred=0 表示自动（最高已解锁）。

    点到锁定难度时页面仍会预览该难度数值，只有出现红字解锁提示才算锁定；
    因此从目标档位往下试，锁定就退一档。难度 III/IV 若出现「自选奖励/自选启示」，
    自动模式继续往下找不需要自选的档位；手动指定该档则返回 None（不静默降级）。
    """
    preferred = max(0, min(4, int(preferred or 0)))
    if preferred == 0:
        candidates = [4, 3, 2, 1]
    else:
        candidates = list(range(preferred, 0, -1))
    for d in candidates:
        L.click(*DIFF_POS[d])
        time.sleep(0.65)
        t = L.text()
        if _difficulty_locked(t):
            log(f"旅馆难度：{DIFF_NAMES[d]} 未解锁（{t[:70]}）")
            continue
        if _difficulty_needs_self_select(t):
            log(f"旅馆难度：{DIFF_NAMES[d]} 需要「自选奖励/自选启示」，当前自动化未支持")
            if preferred != 0:
                return None
            continue
        if preferred == 0:
            log(f"旅馆难度：自动选择 {DIFF_NAMES[d]}（最高已解锁且无需自选启示）")
        elif d != preferred:
            log(f"旅馆难度：{DIFF_NAMES.get(preferred, preferred)} 未解锁，回退到 {DIFF_NAMES[d]}")
        return d
    log("旅馆难度：未找到可用难度")
    return None


# ---------------------------------------------------------------- 主流程
def _run_hotel_inner(g=None, log=None, tier=1, difficulty=1, rooms=1, runs=1,
                     max_seconds=None, progress=None, tiers=None, cap_stop=True,
                     team_mode="auto", team=None, support_skills=True,
                     _guard=None, _state=None) -> dict:
    """刷取希尔伯特旅馆并核对每周积分。

    tiers: 选中的层级列表（1 摩登时代 / 2 窃语与秘辛 / 3 辉煌岁月）；
           多选(2–3 个)时按期望周功绩排序、每层固定打满 12 间、到周上限即停。
    tier: 兼容旧调用的单层级参数（未给 tiers 时生效）。
    difficulty: 1..4；0=自动选该层级最高已解锁难度。锁定难度会自动回退。
    rooms: 单层级时本次结算前通关的房间数；多层级固定 12。
    runs: 单层级=同一层级的次数；多层级=每一轮各层级的轮数（到上限提前停）。
    cap_stop: 周积分达到上限即停止后续层级/轮次。
    team_mode: "auto"=扫描图鉴按角色池自动择优；"manual"=用 team/main/partners。
    support_skills: 简化战斗里按 2/3/4 号位循环放协战奇袭技。
    """
    from sc.live import Live
    from tasks import hub
    log = _log_factory(log)
    t0 = time.time()
    difficulty = max(0, min(4, int(difficulty or 0)))
    selected = _hs.normalize_tiers(tiers, fallback=tier)
    schedule = _hs.build_schedule(selected, difficulty, rooms, runs,
                                  tier=selected[0])
    team = team or {}
    res = {"ok": False, "status": "error", "weekly_before": None, "weekly_after": None,
           "delta": None, "settled": False, "runs": [], "rooms_cleared": 0,
           "rewards": [], "error": None, "elapsed": 0.0, "weekly_max": 3000,
           "tiers": selected, "schedule": schedule}
    room_progress = 0
    guard = _guard if _guard is not None else LiveGuard(log=log)
    if _state is not None:
        _state["res"] = res
        _state["t0"] = t0
        _state["guard"] = guard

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
    # Every screen read / action inside the hotel run goes through this proxy;
    # it advances the two-stage monthly notice and network modal wherever they
    # appear (lobby, loading, corridor, fight, card, settlement, exit).
    L = GuardedLive(L, guard)

    def finish(error=None):
        res["elapsed"] = round(time.time() - t0, 1)
        if error:
            res["error"] = error
        if res.get("status") == "cap" and res.get("ok"):
            return res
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
        f"层级={'/'.join(_hs.TIER_NAMES.get(t, str(t)) for t in selected)}，"
        f"难度={'自动' if difficulty == 0 else difficulty}，"
        f"排程={_hs.describe_schedule(schedule)}")
    if cap_stop and res["weekly_before"] is not None \
            and res["weekly_before"] >= res["weekly_max"]:
        log(f"每周积分已达上限 {res['weekly_before']}/{res['weekly_max']}，本次跳过旅馆挑战"
            "（如需首通奖励/启示，请在界面取消「周积分满即停」）")
        try:
            leave_to_world(L, log)
        except Exception:
            pass
        res.update(ok=True, status="cap",
                   detail="每周积分已达上限，未开始挑战")
        res["weekly_after"] = res["weekly_before"]
        return finish()

    roster = {}
    team_info = {"main": _canon_hotel_name(team.get("main") or HOTEL_TEAM_MAIN),
                 "partners": tuple(team.get("partners") or HOTEL_TEAM_PARTNERS),
                 "strategy": "cinderella"}
    if team.get("main"):
        team_info["strategy"] = _hs.strategy_for_main(team_info["main"])
    team_scanned = False

    for run_i, entry in enumerate(schedule):
        _stop.check()
        run_rooms = int(entry["rooms"])
        req_diff = int(entry["difficulty"])
        run_tier = int(entry["tier"])
        entry_max = float(max_seconds) if max_seconds else max(1200.0, run_rooms * 225.0)
        if run_i > 0:
            ent = open_hotel(L, log)
            if not ent.get("ok"):
                res["error"] = "cannot_reenter_hotel: " + str(ent.get("error"))
                break
            if res["weekly_before"] is None:
                res["weekly_before"] = ent.get("weekly")
        report("enter", f"第 {run_i + 1}/{len(schedule)} 次："
                        f"{_hs.TIER_SHORT.get(run_tier, run_tier)}"
                        f" · {'自动难度' if req_diff == 0 else req_diff}")
        # 点层级
        clicked = L.click_text(_hs.TIER_NAMES[run_tier], region=LOBBY_TIER_REGION)
        if not clicked:
            L.click(*{1: (1385, 632), 2: (1210, 712), 3: (1010, 786)}[run_tier])
        t = _wait_for(L, lambda s: classify(s) == "tier", timeout=10.0)
        if classify(t) != "tier":
            res["error"] = "tier_page_not_reached"
            break
        actual_diff = req_diff
        run_rec = {"index": run_i + 1, "tier": run_tier, "rooms": 0,
                   "settled": False, "resumed": False,
                   "difficulty": None, "team": ""}
        if _state is not None:
            _state["run_rec"] = run_rec
            _state["run_open"] = True
            _state["progress"] = 0
        if "续订客房" in t:
            run_rec["resumed"] = True
            log("检测到已有进行中的旅馆进度：继续该进度（不终止、不丢进度）")
            click_ok = _click_exact(L, "续订客房", (1100, 720, 438, 150)) or \
                _click_exact(L, "续订客房")
            if not click_ok:
                L.click(1392, 793)
        else:
            actual_diff = _select_difficulty(L, req_diff, log)
            if actual_diff is None:
                res["error"] = "difficulty_unavailable"
                break
            run_rec["difficulty"] = actual_diff
            # 自动择优 / 手动阵容；不再点「推荐搭档」（实测会给 4 个 Lv.1）。
            configured = False
            if team_mode == "auto":
                if _open_lineup(L, log):
                    if not team_scanned:
                        roster = _discover_roster(L, log)
                        team_scanned = True
                    chosen = _hs.choose_team(roster) if roster else {"main": None}
                    if chosen.get("main"):
                        team_info = {"main": chosen["main"],
                                     "partners": tuple(chosen.get("partners") or ()),
                                     "strategy": _hs.strategy_for_main(chosen["main"])}
                        log("旅馆自动阵容：" + _hs.describe_team(team_info)
                            + (f"；缺位 {chosen.get('missing')}" if chosen.get("missing") else ""))
                else:
                    log("旅馆阵容：未打开选择角色页，沿用固定阵容")
            # auto 与 manual 都必须真正落到阵容槽位；不能只算不配。
            if team_info.get("main"):
                configured = configure_team(
                    L, log, main=team_info["main"],
                    partners=team_info["partners"],
                    roster=roster if team_mode == "auto" else None)
            if not configured:
                log("旅馆阵容：配置未确认（主控/协战未实际落位），放弃本次登记入住")
                res["error"] = "team_not_configured"
                break
            log("旅馆：本次阵容 " + _hs.describe_team(
                {"main": team_info["main"], "partners": team_info["partners"]}))
            if not (_click_exact(L, "登记入住", (1100, 700, 438, 170))
                    or _click_exact(L, "登记入住")):
                L.click(1334, 786)
            time.sleep(0.8)
        if run_rec["difficulty"] is None:
            # 续订/回退时以实际进入后的难度为准；至少记录请求值。
            run_rec["difficulty"] = actual_diff
        run_rec["team"] = _hs.describe_team({
            "main": team_info["main"], "partners": team_info["partners"]})
        strategy = team_info.get("strategy", "cinderella")
        support_plan = _hs.support_key_plan(team_info.get("partners")) \
            if support_skills else None
        # 等待进入房间（进度 X/12 或 开启战斗/选择一扇门）
        t = _wait_for(L, lambda s: parse_progress(s)[0] is not None
                      and classify(s) not in ("tier", "lobby"),
                      timeout=55.0)
        if parse_progress(t)[0] is None:
            res["error"] = "run_not_started"
            break
        cur, total_rooms = parse_progress(t)
        room_progress = max(room_progress, int(cur or 1))
        log(f"旅馆第 {run_i + 1} 次开始：{_hs.TIER_SHORT.get(run_tier, run_tier)}"
            f" 难度 {DIFF_NAMES.get(run_rec['difficulty'], run_rec['difficulty'])}"
            f" 进度 {cur}/{total_rooms}")
        fights = 0
        healed_progress = None
        deadline = time.time() + entry_max
        last_state = None
        stall = 0
        last_progress = cur or 1
        run_ctx = "play"
        if _state is not None:
            _state["progress"] = last_progress
        while time.time() < deadline:
            _stop.check()
            _epoch0 = guard.network_epoch
            t = L.text()
            st = classify(t)
            _cur_now, _tot_now = parse_progress(t)
            if _cur_now is not None:
                last_progress = max(last_progress, _cur_now)
                if _state is not None:
                    _state["progress"] = last_progress
            if guard.network_epoch != _epoch0 and st != "loading":
                # A network modal was dismissed during this read.  Only the
                # original room/game screens are safe to continue from; world,
                # lobby, title/login or unknown screens are handed back as a
                # structured network_* abort (no ESC / settle / purchase).
                if st not in ("card", "room_idle", "room_door", "combat",
                              "combat_end", "pause", "exit_confirm",
                              "settlement", "run_other"):
                    raise GuardAbort("network_interrupted",
                                     f"网络恢复后未回到原旅馆房间画面（识别为 {st}）：{t[:120]!r}；"
                                     "已停止本局并保留进度，不发送结算/退出/攻击按键")
                log(f"网络恢复后回到旅馆画面：{st}，继续原流程")
            if st != last_state:
                last_state = st
                stall = 0
                report("state", f"{st} · 进度 {parse_progress(t)[0] or cur}/{total_rooms}")
            else:
                stall += 1
            if st == "loading":
                time.sleep(1.2)
                continue
            if "交互后结算本局" in t:
                log(f"旅馆：进度 {last_progress}/{total_rooms} 已通关，准备结算")
                break
            if st == "card":
                _pick_card(L, log, strategy)
                continue
            if st == "room_idle":
                if not _approach_and_start(L, log):
                    log("旅馆：待机房间未出现「开启战斗」提示，稍后重试")
                    time.sleep(0.8)
                    continue
                t2 = _wait_for(L, lambda s: classify(s) in ("combat", "card", "room_door")
                               or "击败" in s, timeout=8.0)
                if classify(t2) == "combat" or "击败" in t2:
                    res_f = _fight_ex(L, log, max_seconds=max(30.0, deadline - time.time()),
                                      support_plan=support_plan)
                    if res_f == "finished":
                        fights += 1
                        run_rec["rooms"] = fights
                        log(f"旅馆：房间战斗完成 {fights}（进度 {last_progress}/{total_rooms}）")
                        report("fight", f"第 {fights} 间完成，进度 {last_progress}/{total_rooms}")
                    elif res_f == "handoff":
                        last_state = None
                        log("旅馆：月卡提示处理后画面已离开战斗，交回旅馆主循环重新识别")
                    elif res_f == "network_interrupted":
                        raise GuardAbort("network_interrupted",
                                         "网络恢复后战斗画面已离开原酒店战斗界面，交回主循环失败")
                    else:
                        log(f"旅馆：战斗未确认完成（{res_f}）")
                else:
                    log("旅馆：按 F 后未进入战斗")
                continue
            if st == "combat":
                res_f = _fight_ex(L, log, max_seconds=max(30.0, deadline - time.time()),
                                  support_plan=support_plan)
                if res_f == "finished":
                    fights += 1
                    run_rec["rooms"] = fights
                    report("fight", f"第 {fights} 间完成")
                elif res_f == "handoff":
                    last_state = None
                    log("旅馆：月卡提示处理后画面已离开战斗，交回旅馆主循环重新识别")
                elif res_f == "network_interrupted":
                    raise GuardAbort("network_interrupted",
                                     "网络恢复后战斗画面已离开原酒店战斗界面，交回主循环失败")
                continue
            if st == "combat_end":
                if "战斗失败" in t or "重新挑战" in t:
                    fails = run_rec.get("failures", 0) + 1
                    run_rec["failures"] = fails
                    if fails > 3:
                        log("旅馆：连续战斗失败超过 3 次，退出并结算")
                        break
                    log(f"旅馆：战斗失败，点击「重新挑战」（第 {fails} 次）")
                    if not _click_exact(L, "重新挑战"):
                        L.click(973, 797)
                    time.sleep(1.4)
                    continue
                time.sleep(1.2)
                continue
            if st == "room_door" and "恢复生命值" in t and healed_progress != parse_progress(t)[0]:
                # 补给商店的免费回血桌；只按 F 选「恢复生命值」，不碰左侧 NPC 的购买。
                log("旅馆补给房：使用恢复生命值桌，全队回满（不购买）")
                _press_f(L)
                time.sleep(1.2)
                t = L.text()
                if "已恢复" in t:
                    log("旅馆补给房：全队角色已恢复最大生命值")
                healed_progress = parse_progress(t)[0]
                continue
            if st == "room_door":
                cur_now, _tot = parse_progress(t)
                if cur_now is not None and cur_now >= run_rooms:
                    log(f"旅馆：已达到本次计划房间数 {run_rooms}（进度 {cur_now}/{total_rooms}），结束并结算")
                    break
                report("door", f"寻找下一扇门（当前进度 {cur_now}/{total_rooms}）")
                if _try_next_room(L, log, cur_now or cur, duration=100.0):
                    log("旅馆：已进入下一房间")
                    t_next = L.text()
                    cur2, total2 = parse_progress(t_next)
                    if cur2 is not None:
                        cur, total_rooms = cur2, total2
                    report("state", f"next room · 进度 {cur or '?'}/{total_rooms}")
                    continue
                log("旅馆：未能通过下一扇门，保留当前进度并结算")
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
            if "催化剂重塑" in t:
                # 第 7 层后催化剂重塑结果页：F 确认后可能还有一页结果，继续按 F 关闭。
                log("旅馆：催化剂重塑结果页，按 F 确认")
                _press_f(L)
                time.sleep(1.2)
                t = L.text()
                if "催化剂重塑" in t:
                    _press_f(L)
                    time.sleep(1.2)
                continue
            if "开启房间内的宝箱" in t or (
                    "住宿激励" in t and "确定" in t
                    and "选择一扇门" not in t and "进度" not in t):
                # 首次到第 5 层后的「住宿激励」说明弹窗；只点确定关闭，不进宝箱/不消耗精力。
                log("旅馆：关闭住宿激励说明弹窗（不领取宝箱）")
                if not _click_exact(L, "确定"):
                    L.click(960, 795)
                time.sleep(1.0)
                continue
            if ("点击空白区域关闭" in t or "点击空白处关闭" in t
                    or "点击空白处" in t
                    or ("获得礼宾卡" in t and not _is_summary(t)
                        and "每周报酬" not in t)):
                log("旅馆：关闭奖励/礼宾卡获得提示弹窗")
                L.click(300, 300)
                time.sleep(1.0)
                continue
            if st == "run_other":
                # 过场通知/奖励提示会自动前进；事件房/商店暂未实现，超时保留进度退出。
                if stall >= 20:
                    log("旅馆：出现事件/商店/通知类页面，暂未支持，保留进度并结算")
                    break
                time.sleep(1.0)
                continue
            if st == "unknown":
                # Be patient: the 12/12 boss intro / arena loading can leave the
                # screen unrecognised for tens of seconds.  Prematurely ESC-ing
                # here ended a 2026-12-25 difficulty-II run early for +900
                # instead of letting the boss fight finish (+1000).
                if stall >= 60:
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
        run_rec["rooms"] = max(int(run_rec.get("rooms") or 0), int(last_progress or 0))
        res["rooms_cleared"] += int(last_progress or 0)
        if _state is not None:
            _state["progress"] = int(last_progress or 0)
            _state["run_open"] = False
        res["runs"].append(run_rec)
        # 周上限即停：每次结算后读一次 F2 旅馆页。多层级/多轮只持续到 3000。
        if cap_stop:
            try:
                if "功能轮盘" not in L.text() and "召唤马匹" not in L.text():
                    leave_to_world(L, log)
                tab = hub.read_hotel_tab(L, log)
                if tab.get("ok"):
                    res["weekly_after"] = tab.get("weekly")
                    if tab.get("weekly_max"):
                        res["weekly_max"] = tab["weekly_max"]
                    hub.close_hub(L)
                    log(f"旅馆：本轮后每周积分 {res['weekly_after']}/{res['weekly_max']}")
                    if res["weekly_after"] is not None \
                            and res["weekly_after"] >= res["weekly_max"]:
                        log("旅馆：每周积分已达上限，停止后续挑战")
                        break
            except Exception as e:  # noqa: BLE001
                log(f"旅馆：结算后读取每周积分失败：{e}")

    # 结算后重新读 F2 旅馆页 → 每周积分
    try:
        if res["weekly_after"] is None:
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


def run_hotel(g=None, log=None, tier=1, difficulty=1, rooms=1, runs=1,
              max_seconds=None, progress=None, tiers=None, cap_stop=True,
              team_mode="auto", team=None, support_skills=True, _guard=None) -> dict:
    """Run Hilbert Hotel with monthly-card / network overlay protection.

    The implementation is ``_run_hotel_inner``.  This wrapper only converts a
    structured ``GuardAbort`` (monthly prompt unresolved, network unavailable,
    relogin required, or network recovery leaving the hotel room) into an
    honest result dict with ``ok=False``, ``status``/``error`` = ``<code>`` and
    preserved partial progress.  No further input is sent after an abort.
    """
    state = {}
    try:
        res = _run_hotel_inner(g=g, log=log, tier=tier, difficulty=difficulty,
                               rooms=rooms, runs=runs, max_seconds=max_seconds,
                               progress=progress, tiers=tiers, cap_stop=cap_stop,
                               team_mode=team_mode, team=team,
                               support_skills=support_skills,
                               _guard=_guard, _state=state)
        guard = state.get("guard") or _guard
        if (isinstance(res, dict) and not res.get("ok") and guard is not None
                and getattr(guard, "network_recoveries", 0) > 0):
            err = str(res.get("error") or "")
            # A network modal was cleared, but the helper it interrupted (card
            # pick, corridor door, settle...) could not finish its original
            # flow.  Report that honestly as network_interrupted instead of a
            # generic settle/run failure that hides the network cause.
            generic = err in ("settle_unconfirmed", "not_settled", "run_not_started") \
                or err.startswith(("settle_state:", "cannot_enter_hotel", "cannot_reenter_hotel",
                                   "tier_page_not_reached"))
            if generic and not err.startswith(("network_", "monthly_")):
                res["ok"] = False
                res["status"] = "network_interrupted"
                res["error"] = "network_interrupted"
                res["network_error"] = "network_interrupted"
                res["overlay_error"] = "network_interrupted"
                res["detail"] = (
                    f"network_interrupted: 网络异常弹窗曾恢复（{getattr(guard, 'network_recoveries', 0)} 次）"
                    f"但未回到原旅馆流程（原状态 {err}）；已停止且未确认结算成功，"
                    "保留当前进度交由外部 watchdog 处理")
        return res
    except GuardAbort as exc:
        code = str(exc.code)
        res = state.get("res")
        if res is None:
            return {"ok": False, "status": code, "error": code,
                    "detail": f"{code}: {exc.detail}", "settled": False,
                    "runs": [], "rewards": [], "rooms_cleared": 0}
        res["ok"] = False
        res["status"] = code
        res["error"] = code
        extra = ""
        if state.get("run_open") and isinstance(state.get("run_rec"), dict):
            rr = state["run_rec"]
            prog = int(state.get("progress") or rr.get("rooms") or 0)
            rr["rooms"] = max(int(rr.get("rooms") or 0), prog)
            rr["settled"] = False
            rr["interrupted"] = code
            res["rooms_cleared"] = int(res.get("rooms_cleared") or 0) + prog
            res["runs"].append(rr)
            state["run_open"] = False
            extra = (f"；保留本局进度（房间进度 {prog}，未结算，未发送退出/购买/攻击按键），"
                     "交由外部 watchdog 处理")
        elif code.startswith("network_"):
            extra = "；未发送结算/退出/购买/攻击按键，保留当前游戏画面，交由外部 watchdog 处理"
        res["detail"] = f"{code}: {exc.detail}{extra}"
        res["overlay_error"] = code
        if code.startswith("network_"):
            res["network_error"] = code
        res["partial_settled"] = bool(res.get("settled"))
        res["settled"] = False
        res["elapsed"] = round(time.time() - state.get("t0", time.time()), 1)
        return res
