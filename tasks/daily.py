"""Silver Palace 每日流程（状态机版）。

实机教训（第一次跑出来的）：
* 菜单里按 ESC 会**直接回到游戏世界**，面板里按 ESC 回菜单 —— 所以绝不能盲按 ESC；
* 每个动作前后都要 detect() 确认当前画面，按画面走，不按"第几步"走；
* 里程碑（20/40/60/80/100）到达时自动打勾，不需要点；重点是完成右侧任务攒够 100 步。
"""
from __future__ import annotations

import time

from sc import stop as _stop
from sc.actions import Actions
from sc.screens import detect

# 只允许点击这些字样
SAFE_WORDS = ["go", "claim", "receive", "collect", "confirm", "ok", "accept", "enter",
              "sign in", "give", "send", "use", "submit",
              "领取", "确定", "确认", "前往", "签到", "赠送"]
# 允许点击的"按钮全称"（必须整体匹配，避免点到 "Claim Stocks 1 times." 这种行文本）
BUTTON_LABELS = {
    "go", "claim", "claim all", "receive", "receive all", "collect", "collect all",
    "confirm", "ok", "accept", "enter", "start", "continue", "sign in", "give",
    "send", "use", "submit", "cancel",
    "领取", "全部领取", "领取全部", "一键领取", "待领取", "确定", "确认", "前往", "签到", "赠送", "送出", "开始",
    "继续", "完成", "关闭", "提交",
}
BLOCK_WORDS = ["buy", "purchase", "recharge", "top up", "salvage", "reset", "delete",
               "dismantle", "synthesize", "exchange", "convert", "sell", "购买", "充值",
               "分解", "重置", "删除", "兑换", "出售"]

MENU_ITEMS = {
    "city_events": (297, 367), "agenda": (443, 367), "store": (937, 367),
    "city_affairs": (297, 473), "commissions": (531, 473), "evidence_board": (1268, 473),
    "map": (1268, 367),
}
TOP_ICONS = {"mail": (1134, 265)}
AGENDA_TAB_ROAMING = (296, 198)


def safe_click_text(a: Actions, word: str, region=None, dry: bool = False) -> bool:
    """只点"按钮全称"匹配的短标签（避免把行文本/弹窗句子当成按钮点掉）。"""
    for hit in a.find_text(word, region=region):
        low = " ".join(hit.text.strip().lower().split())
        if low not in BUTTON_LABELS:
            continue
        if any(b in low for b in BLOCK_WORDS):
            a.log(f"跳过危险按钮 {hit.text!r}")
            continue
        a.log(f"点击 {hit.text!r} @ {hit.center}")
        if not dry:
            a.g.click(*hit.center)
            time.sleep(0.6)
        return True
    return False


def close_popup(a: Actions) -> bool:
    """关掉物品详情之类的弹窗（ESC 对模态框有效，且不会把菜单关掉）。"""
    hits = [h for h in a.texts() if "item details" in h.text.lower()]
    if hits:
        a.log("检测到物品详情弹窗，ESC 关闭")
        a.press("esc")
        time.sleep(0.8)
        return True
    return False


# City Roaming activity milestones (BASE 1538x870).  Gift icons run from
# 100 at the top to 20 at the bottom; a claimable gift carries a red dot at
# about (+19,-14) from the icon centre.  Verified against live 1538x870 frames
# on 2026-12-22 (tier 20 red dot at (282,537); claimed tiers show blue ticks).
ACTIVITY_TIER_CENTERS = {
    100: (263, 275),
    80: (263, 344),
    60: (263, 414),
    40: (263, 482),
    20: (263, 551),
}
ACTIVITY_RED_OFFSET = (19, -14)


def activity_tier_has_red(frame, tier: int) -> bool:
    """True when the given activity-tier gift shows its red claimable dot."""
    import cv2
    pos = ACTIVITY_TIER_CENTERS.get(int(tier))
    if frame is None or pos is None:
        return False
    h, w = frame.shape[:2]
    if (h, w) != (870, 1538):
        return False
    cx = pos[0] + ACTIVITY_RED_OFFSET[0]
    cy = pos[1] + ACTIVITY_RED_OFFSET[1]
    box = frame[max(0, cy - 9):min(h, cy + 10), max(0, cx - 9):min(w, cx + 10)]
    if box.size == 0:
        return False
    hsv = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 130, 140), (12, 255, 255)) | \
        cv2.inRange(hsv, (168, 130, 140), (180, 255, 255))
    return int(cv2.countNonZero(mask)) >= 12


def claim_activity_tiers(a: Actions, dry: bool = False, open_page: bool = True) -> list[int]:
    """Claim 20/40/60/80/100 City Roaming activity milestone gifts.

    Only gifts currently showing a red dot are clicked.  Each click must make
    that red dot disappear (after dismissing a possible 已获得 overlay) before
    the next tier is touched; a tier that cannot be confirmed is never
    clicked a second time.  Free rewards only — no 前往/领取任务 buttons here.
    """
    a.log("== 活跃度档位奖励 ==")
    if dry:
        a.log("(dry) 跳过")
        return []
    if open_page and not ensure_roaming(a, dry):
        a.log("进不去城中漫游，跳过活跃档位奖励")
        return []
    time.sleep(0.6)
    try:
        frame = a.frame()
    except Exception as e:  # noqa: BLE001
        a.log(f"活跃档位：取画面失败 {e!r}")
        return []
    claimable = [t for t in (20, 40, 60, 80, 100) if activity_tier_has_red(frame, t)]
    if not claimable:
        a.log("活跃档位奖励：没有带红点的可领取礼包（可能今日已领完或活跃不足）")
        if open_page:
            ensure_menu(a, dry)
        return []
    a.log(f"活跃档位奖励：发现可领取 {claimable}")
    claimed: list[int] = []
    for tier in claimable:
        try:
            frame = a.frame()
        except Exception:  # noqa: BLE001
            break
        if not activity_tier_has_red(frame, tier):
            continue
        a.log(f"点击活跃礼包 {tier} @ {ACTIVITY_TIER_CENTERS[tier]}")
        a.g.click(*ACTIVITY_TIER_CENTERS[tier])
        time.sleep(1.2)
        a.shot(f"daily_activity_{tier}")
        # A reward overlay may cover the page; dismiss it before checking the
        # red dot.  Never click a random claim/confirm button here.
        for _ in range(2):
            t = " ".join(h.text for h in a.texts())
            if any(k in t for k in ("已获得", "点击空白", "道具详情")):
                a.log("活跃礼包出现奖励弹层，ESC 关闭")
                a.press("esc")
                time.sleep(0.8)
            else:
                break
        gone = False
        for _ in range(6):
            time.sleep(0.55)
            try:
                if not activity_tier_has_red(a.frame(), tier):
                    gone = True
                    break
            except Exception:  # noqa: BLE001
                pass
        if gone:
            claimed.append(tier)
            a.log(f"活跃礼包 {tier}：已领取（红点消失）")
        else:
            a.log(f"活跃礼包 {tier}：点击后红点未消失，停止且不重复点击")
            a.shot(f"daily_activity_{tier}_unconfirmed")
            break
    a.log(f"活跃档位奖励：领取 {len(claimed)} 个" +
          (f"（{claimed}）" if claimed else ""))
    if open_page:
        ensure_menu(a, dry)
    return claimed


# ---------------------------------------------------------------- 导航
def ensure_menu(a: Actions, dry: bool = False, max_steps: int = 6) -> bool:
    for i in range(max_steps):
        s = detect(a.g)
        a.log(f"当前画面: {s}")
        if s == "menu":
            return True
        if s == "menu_page2":
            a.log("菜单在第 2 页，点左箭头翻回第 1 页")
            if dry:
                return False
            a.g.click(170, 396)
            time.sleep(1.2)
            continue
        if dry:
            return False
        a.press("esc")
        time.sleep(1.1)
    return detect(a.g) == "menu"


def ensure_roaming(a: Actions, dry: bool = False) -> bool:
    """进入 City Roaming（待办事项 → 城中漫游）。当前中文界面：鼠标双击格子 + OCR 点标签。"""
    if not ensure_menu(a, dry):
        return False
    if dry:
        return False
    if a.dclick_text("待办事项", settle=0.3):
        time.sleep(3.0)
        txt = " ".join(h.text for h in a.texts())
        if "城中漫游" in txt or "作战范式" in txt or "希尔伯特旅馆" in txt:
            if "城中漫游" in txt:
                a.click_text("城中漫游", settle=0.4)
                time.sleep(1.6)
            t2 = " ".join(h.text for h in a.texts())
            if "待办事项" in t2 or "进度" in t2 or "登录游戏" in t2 or "历练" in t2:
                return True
    # 旧英文界面兜底
    if a.click_template("menu_agenda", threshold=0.85):
        time.sleep(1.6)
    else:
        a.g.click(*MENU_ITEMS["agenda"])
        time.sleep(1.6)
    a.g.click(*AGENDA_TAB_ROAMING)
    time.sleep(1.2)
    for _ in range(3):
        s = detect(a.g)
        a.log(f"Agenda 画面: {s}")
        if s == "roaming":
            return True
        a.g.click(*AGENDA_TAB_ROAMING)
        time.sleep(1.0)
    return detect(a.g) == "roaming"


def back_to_roaming(a: Actions, dry: bool = False) -> bool:
    """从任意子页面回到 City Roaming。"""
    for _ in range(4):
        s = detect(a.g)
        if s == "roaming":
            return True
        if s in ("menu", "menu_page2"):
            return ensure_roaming(a, dry)
        if dry:
            return False
        a.press("esc")
        time.sleep(1.1)
    return detect(a.g) == "roaming"


# ---------------------------------------------------------------- 动作
def claim_mail(a: Actions, dry: bool) -> None:
    a.log("== 邮件 ==")
    if dry:
        a.log("(dry) 跳过")
        return
    if not ensure_menu(a, dry):
        a.log("不在主菜单，跳过邮件")
        return
    from sc.uikit import UiKit
    m = a.g.find("icon_mail", 0.85)

    def _in_menu() -> bool:
        return UiKit.is_grid_text(" ".join(h.text for h in a.texts()))

    pts = []
    if m:
        pts = [(m.cx, m.cy), (m.cx - 25, m.cy), (m.cx - 35, m.cy), (m.cx + 25, m.cy)]
    pts.append(TOP_ICONS["mail"])
    opened = False
    for (x, y) in pts:
        a.g.click(x, y)
        time.sleep(2.2)
        if not _in_menu():
            opened = True
            a.log(f"邮件页已打开（点击 {x},{y}）")
            break
    if not opened:
        a.log("点了图标但邮件页没开，跳过")
        return
    a.shot("daily_mail")
    a.log("邮件页OCR: " + " ".join(h.text for h in a.texts())[:200])
    for _ in range(4):
        ok = False
        for w in ("claim all", "claim", "领取全部", "全部领取", "一键领取", "领取"):
            if safe_click_text(a, w):
                ok = True
                break
        if not ok:
            break
        time.sleep(1.0)
    t = " ".join(h.text for h in a.texts())
    if not UiKit.is_grid_text(t):
        a.press("esc")
        time.sleep(1.0)
    ensure_menu(a, dry)


def claim_store(a: Actions, dry: bool) -> None:
    a.log("== 商店 ==")
    if dry:
        a.log("(dry) 跳过")
        return
    if not ensure_menu(a, dry):
        return
    if not a.click_template("menu_store", threshold=0.85):
        a.g.click(*MENU_ITEMS["store"])
    time.sleep(2.0)
    a.shot("daily_store")
    a.log(f"点商店后画面: {detect(a.g)}")
    for _ in range(2):
        if not safe_click_text(a, "claim"):
            break
        time.sleep(0.9)
    if detect(a.g) != "menu":
        a.press("esc")
        time.sleep(1.0)


TASK_ROWS = [(1218, 284), (1218, 424), (1218, 550), (1218, 700)]  # City Roaming 任务行的 Go
GO_X = (1150, 1295)  # 只认任务列里的 Go，避免点到 Gauntlets 卡片的 Go（会开副本花体力）
GIFT_GO = (1218, 424)


def give_gift(a: Actions, dry: bool) -> None:
    """送礼：自动完成每日「向任意角色送出 1 份礼物」。

    2026-12-19 实机打通：
      待办→城中漫游送礼任务「前往」→角色档案「赠礼」→确认→事务所 NPC
      →滚轮选「对话」+F→F 选「赠送礼物」→逐格选最便宜的可用礼物(默契≤400)
      →赠送并核对可接受次数减少→ESC 回世界。
    今天任务已完成/没有合适礼物时不送、不重试；旧流程已替换。
    """
    a.log("== 送礼 ==")
    if dry:
        a.log("(dry) 跳过送礼")
        return
    from tasks.gift import give_gift_once
    try:
        from sc import config as _cfg
        gp = _cfg.load().get("gift_pref", {}) or {}
    except Exception:  # noqa: BLE001
        gp = {}
    mode = gp.get("mode") or "lowest"
    preferred = gp.get("preferred") or ""
    if preferred:
        a.log(f"送礼偏好：mode={mode}，指定礼物「{preferred}」（角色走同谋上次档案）")
    res = give_gift_once(a.g, log=a.log, mode=mode, preferred=preferred)
    if res.get("ok"):
        a.log(f"送礼完成：{res.get('gift')} +{res.get('trust')} 默契，"
              f"今日可接受 {res.get('before')}→{res.get('after')}，用时 {res.get('elapsed')}s")
    else:
        a.log(f"送礼未完成：{res.get('skipped') or res.get('error') or '未确认'}（不会重试）")


def daily_signin(a: Actions, dry: bool) -> None:
    """城中大事（City Events）→ 开幕签到（Opening Sign In）→ 领当天的签到。中英双语。"""
    a.log("== 每日签到 ==")
    if dry:
        a.log("(dry) 跳过")
        return
    if not ensure_menu(a, dry):
        return
    if not a.dclick_text("城中大事", settle=0.3):
        a.g.click(*MENU_ITEMS["city_events"])
    time.sleep(2.8)
    a.shot("daily_events")
    # Strictly match the left event-tab label.  Never search for "签到" as a
    # substring: the 十四日推演 grid contains many "待签到" cells, and clicking
    # one opens an item-detail card instead of signing in (live bug 2026-12-22).
    hits = []
    for w in ("opening sign in", "开幕签到"):
        hits = [h for h in a.find_text(w) if h.center[0] < 360]
        if hits:
            break
    if not hits:
        # Later game versions removed the opening sign-in event.  Fall back to
        # the current 14-day sign-in so a checked "sign-in" daily step still
        # does useful work; never click unknown cells.
        a.log("未找到「开幕签到」活动入口（可能已结束），改领当前「十四日推演」")
        daily_fourteen(a, dry)
        return
    hit = hits[0]
    a.log(f"点签到活动「{hit.text}」@ {hit.center}")
    a.g.click(*hit.center)
    time.sleep(1.8)
    a.shot("daily_signin")
    claimed = 0
    for _ in range(3):
        ok = False
        for w in ("待领取", "sign in", "claim", "领取"):
            if safe_click_text(a, w, region=(330, 90, 1200, 760)):
                ok = True
                claimed += 1
                break
        if not ok:
            break
        time.sleep(1.6)
        t = " ".join(h.text for h in a.texts())
        a.log("签到后画面OCR: " + t[:120])
        a.shot("daily_signin_after")
        if "已获得" in t or "点击空白" in t or "道具详情" in t:
            a.press("esc")  # 关闭奖励/详情弹窗
            time.sleep(0.9)
        close_popup(a)
    a.log(f"签到领取 {claimed} 次")
    ensure_menu(a, dry)


def daily_fourteen(a: Actions, dry: bool) -> None:
    """城中大事 → 十四日推演（14 日签到）：点左侧「十四日推演」，点右区「待领取」。

    2026-12-18 05:20 实机：第 5 天显示「待领取」→ 点 (1023,683) → 弹「已获得 / 点击空白区域关闭」，
    获得演绎弹 ×5；之后该格变已领取。只点「待领取」整词按钮（不含「领取」子串，避免碰活动其它入口）。
    """
    a.log("== 十四日推演签到 ==")
    if dry:
        a.log("(dry) 跳过")
        return
    if not ensure_menu(a, dry):
        a.log("进不了菜单，跳过十四日推演")
        return

    def open_tab():
        if not a.dclick_text("城中大事", settle=0.3):
            a.g.click(*MENU_ITEMS["city_events"])
        time.sleep(2.4)
        for _ in range(5):
            tt = " ".join(h.text for h in a.texts())
            if "十四日推演" in tt:
                break
            time.sleep(0.8)
        a.click_text("十四日推演", region=(0, 60, 330, 230))
        time.sleep(1.6)

    open_tab()
    a.shot("daily_fourteen")
    claimed = 0
    for k in range(6):
        t = " ".join(h.text for h in a.texts())
        hits = [h for h in a.texts()
                if h.text.strip() == "待领取" and h.center[0] > 330]
        if not hits:
            if "已获得" in t or "道具详情" in t or "点击空白" in t:
                a.press("esc")
                time.sleep(0.9)
                a.press("esc")
                time.sleep(0.9)
                if "十四日推演" not in " ".join(h.text for h in a.texts()):
                    ensure_menu(a, dry)
                open_tab()
                continue
            break
        h = hits[0]
        a.log(f"点十四日推演「待领取」@ {h.center}")
        a.g.click(*h.center)
        time.sleep(1.6)
        t = " ".join(hh.text for hh in a.texts())
        a.shot("daily_fourteen_after")
        if "已获得" in t or "点击空白" in t:
            claimed += 1
            a.log("十四日推演：出现「已获得」→ ESC 关闭弹窗")
            a.press("esc")
            time.sleep(1.0)
        t = " ".join(hh.text for hh in a.texts())
        if "道具详情" in t:
            a.press("esc")
            time.sleep(0.9)
        if "十四日推演" not in " ".join(hh.text for hh in a.texts()):
            # ESC 可能把页面也关了：先确保菜单，再重新打开
            ensure_menu(a, dry)
            open_tab()
    a.log(f"十四日推演：领取 {claimed} 次")
    ensure_menu(a, dry)


def task_go_hits(a: Actions):
    """只返回 City Roaming 任务列里的 Go。"""
    return [h for h in a.texts()
            if h.text.strip().lower() == "go" and GO_X[0] <= h.center[0] <= GO_X[1]]


EVENT_LIST_X = 150
EVENT_LIST_Y = [150, 215, 285, 355, 425, 495, 565, 635, 700]


def claim_city_events(a: Actions, dry: bool = False, pages: int = 9) -> None:
    """City Events 左侧每个活动页都点一遍，只点白名单里的领取按钮。"""
    a.log("== City Events 补领 ==")
    if dry:
        a.log("(dry) 跳过")
        return
    if not ensure_menu(a, dry):
        return
    a.g.click(*MENU_ITEMS["city_events"])
    time.sleep(2.0)
    a.shot("daily_events_all")
    claimed = 0
    for i, y in enumerate(EVENT_LIST_Y[:pages]):
        a.g.click(EVENT_LIST_X, y)
        time.sleep(1.3)
        a.shot(f"daily_event_{i}")
        for _ in range(3):
            if not (safe_click_text(a, "claim") or safe_click_text(a, "receive")
                    or safe_click_text(a, "领取") or safe_click_text(a, "全部领取")):
                break
            claimed += 1
            time.sleep(1.2)
            a.shot(f"daily_event_{i}_claim")
        close_popup(a)
    a.log(f"City Events 扫描完成，点了 {claimed} 次领取")
    ensure_menu(a, dry)


def do_roaming_tasks(a: Actions, dry: bool) -> None:
    """城中漫游（待办事项·城中漫游）：只点「领取」类按钮。

    2026-12-16：旧版按行点 Go 会跳到「历练/消耗精力/战斗」等任务里（可能花资源），
    改为只领已完成任务的奖励；「前往」一律不点。
    """
    a.log("== City Roaming 任务 ==")
    if not ensure_roaming(a, dry):
        a.log("进不去 City Roaming，跳过任务")
        return
    a.shot("daily_roaming")
    claimed = 0
    for _ in range(8):
        ok = False
        for w in ("领取", "全部领取", "claim", "claim all", "receive"):
            if safe_click_text(a, w):
                ok = True
                claimed += 1
                break
        if not ok:
            break
        time.sleep(1.2)
    a.log(f"漫游任务：领取了 {claimed} 次")
    a.shot("daily_roaming_after")
    # Also claim City Roaming's 20-100 activity milestone gifts.  Kept inside
    # the roaming step so existing configs need no new mandatory checkbox.
    claim_activity_tiers(a, dry, open_page=False)
    ensure_menu(a, dry)


def _do_roaming_tasks_legacy(a: Actions, dry: bool) -> None:
    """旧版：按固定行点每个任务的 Go（保留备查，不再调用）。"""
    a.log("== City Roaming 任务 ==")
    if not ensure_roaming(a, dry):
        a.log("进不去 City Roaming，跳过任务")
        return
    a.shot("daily_roaming")

    for i, (x, y) in enumerate(TASK_ROWS):
        if i == 1:  # 送礼由 give_gift 单独处理，这里跳过
            continue
        s = detect(a.g)
        if s != "roaming":
            a.log(f"当前 {s}，先回 City Roaming")
            if not back_to_roaming(a, dry):
                a.log("回不去，停止")
                break
        a.log(f"任务 #{i} Go @ ({x},{y})")
        if dry:
            continue
        if i == 3:
            # Claim Stocks 那行在折叠线以下：滚一次后它的 Go 固定在 (1230,641)
            a.g.scroll(760, 520, -4)
            time.sleep(1.0)
            a.shot("daily_scrolled")
            hits = [h for h in task_go_hits(a) if h.center[1] > 560]
            if hits:
                x, y = hits[0].center
                a.log(f"滚动后找到 Go @ ({x},{y})")
            else:
                x, y = 1230, 641
                a.log("OCR 没认到，用滚动后的固定坐标 (1230,641)")
        a.g.click(x, y)
        time.sleep(2.5)
        a.shot(f"daily_task_{i}")
        s = detect(a.g)
        a.log(f"子页面: {s}")
        if s in ("loading", "unknown", "world"):
            a.log("等待加载/转场...")
            time.sleep(8)
            s = detect(a.g)
            a.shot(f"daily_task_{i}_landed")
            a.log(f"落地画面: {s}")
        # 子页面只尝试领取类按钮，其余交给 back_to_roaming
        for _ in range(2):
            if not (safe_click_text(a, "claim") or safe_click_text(a, "receive")):
                break
            time.sleep(1.2)
            a.shot(f"daily_task_{i}_after")
        back_to_roaming(a, dry)


# ---------------------------------------------------------------- main
def claim_estate(a: Actions, dry: bool) -> None:
    """ESC 菜单 → 地产（城市地产页）→ 点左上角「当前可领取」→ 领取。

    2026-12-17 实测：新版城市地产页左上角有「当前可领取」徽标（带红点），
    点一下直接到账（无弹窗）；领完后徽标变成「xx 后可领取收益」、金额归零。
    不再用旧的「城中动向 → 手柄 A/Y」路径。
    """
    a.log("== 地产收益 ==")
    if not ensure_menu(a, dry):
        a.log("进不了菜单，跳过地产")
        return
    if dry:
        a.log("(dry) 不点击")
        return
    if not a.dclick_text("地产", settle=0.4, timeout=4):
        a.log("菜单里没找到 地产")
        return
    # 等城市地产页加载
    end = time.time() + 14
    txt = ""
    while time.time() < end:
        time.sleep(0.8)
        txt = " ".join(h.text for h in a.texts())
        if any(k in txt for k in ("城市地产", "当前可领取", "后可领取", "计划阶段")):
            break
    a.shot("daily_estate")
    if "当前可领取" not in txt:
        a.log("地产：没有可领取的收益（" + ("已领/冷却中" if "后可领取" in txt else txt[:60]) + "）")
    else:
        hits = a.find_text("当前可领取")
        if not hits:
            a.log("地产：这一帧没找到「当前可领取」，跳过")
            ensure_menu(a, dry)
            return
        claimed = False
        for attempt in range(3):
            hits = a.find_text("当前可领取")
            if not hits:
                claimed = True
                break
            a.log(f"点「当前可领取」@ {hits[0].center}（第 {attempt + 1} 次）")
            a.g.click(*hits[0].center)
            time.sleep(2.0)
            a.shot("daily_estate_after")
            t2 = " ".join(h.text for h in a.texts())
            if "当前可领取" not in t2:
                claimed = True
                a.log("地产收益已领取（" + ("出现倒计时" if "后可领取" in t2 else "徽标已变化") + "）")
                break
            a.log("点击后仍显示「当前可领取」，等 1.2s 重试")
            time.sleep(1.2)
        if not claimed:
            a.log("地产：重试后仍是「当前可领取」，可能没领到（截图已留）")
    ensure_menu(a, dry)


def claim_detective_order(a: Actions, dry: bool) -> None:
    """侦探行令（俗称大月卡/战令）：行录页 + 纪事页点所有「领取」。

    2026-12-17 实测结构：ESC 菜单 → 侦探行令 → 顶部 3 个页签（Q/E 切换）：
      行录（等级奖励，已领取显示 ✓ / 未达等级带锁）/ 纪事（当日/本周/本期任务）/ 动机预览
    已领取的条目文字是「已领取」；只点恰好为「领取」「一键领取」「全部领取」的按钮，
    绝不点「等级购买」（付费项）。
    """
    a.log("== 侦探行令 ==")
    if not ensure_menu(a, dry):
        a.log("进不了菜单，跳过侦探行令")
        return
    if dry:
        a.log("(dry) 不点击")
        return
    if not a.dclick_text("侦探行令", settle=0.4, timeout=4):
        a.log("菜单里没找到 侦探行令")
        return
    end = time.time() + 14
    txt = ""
    while time.time() < end:
        time.sleep(0.8)
        txt = " ".join(h.text for h in a.texts())
        if "行录" in txt and ("等级购买" in txt or "已领取" in txt or "本周经验上限" in txt):
            break
    a.shot("daily_xingling")
    claimed = _claim_all(a, ("领取", "一键领取", "全部领取", "领取全部"))
    a.log(f"行录页领取 {claimed} 次")

    # 切到「纪事」页（E 键；页面有「当日纪事/本周纪事/本期纪事」）
    on_jishi = False
    for _ in range(3):
        a.press("e")
        time.sleep(1.6)
        t = " ".join(h.text for h in a.texts())
        if "当日纪事" in t and "本周纪事" in t:
            on_jishi = True
            break
    if on_jishi:
        a.shot("daily_xingling_jishi")
        for sub in ("当日纪事", "本周纪事", "本期纪事"):
            a.click_exact(sub, settle=0.5)
            time.sleep(1.2)
            n = _claim_all(a, ("领取", "一键领取", "全部领取", "领取全部"))
            a.log(f"纪事·{sub} 领取 {n} 次")
    else:
        a.log("没切到纪事页（跳过）")
    a.press("esc")
    time.sleep(1.0)
    ensure_menu(a, dry)


def _claim_all(a: Actions, words, max_clicks: int = 12) -> int:
    """反复点「领取」类按钮直到找不到（已领取不算：safe_click_text 只认整词）。"""
    n = 0
    for _ in range(max_clicks):
        if any(safe_click_text(a, w) for w in words):
            n += 1
            time.sleep(1.0)
        else:
            break
    return n


def collect_gacha(a: Actions, dry: bool) -> None:
    """破幕记录采集（约 3-5 分钟）：菜单 → 破幕 → 记录图标 → 4 个类型逐页 OCR → 存档。"""
    a.log("== 破幕记录采集 ==")
    if not ensure_menu(a, dry):
        a.log("进不了菜单，跳过破幕记录")
        return
    if dry:
        a.log("(dry) 不点击")
        return
    if not a.dclick_text("破幕", settle=0.4, timeout=4):
        a.log("菜单里没找到 破幕")
        return
    end = time.time() + 15
    txt = ""
    while time.time() < end:
        time.sleep(0.9)
        txt = " ".join(h.text for h in a.texts())
        if "破幕" in txt and ("限时剧目" in txt or "破幕1次" in txt or "破幕记录" in txt):
            break
    from sc.live import Live
    from tasks.gacha import GachaScraper, fetch_uid_from_ocr, load_history, merge_records, save_history, format_report

    L = Live(game=a.g)
    scr = GachaScraper(L, log=a.log)
    rows = scr.scrape()
    hist = load_history()
    hist, added = merge_records(hist, rows, uid=fetch_uid_from_ocr(L))
    save_history(hist)
    scr.close_dialog()
    a.log(f"抽卡记录：OCR {len(rows)} 行，新增 {added} 条，共 {len(hist['records'])} 条")
    a.log(format_report(hist))
    a.press("esc")
    time.sleep(1.0)
    ensure_menu(a, dry)


def run_roaming_auto(a: Actions, dry: bool) -> None:
    """【P0 快速冲 100】城中漫游自动做任务：优先房产证券/绝技，达到 100 立刻停。

    旧行为（先按列表顺序刷 150 精力，约 20+ 分钟）已换成 run_roaming_fast100：
      * 按奖励/预计耗时选组合；
      * 训练一轮一读进度（实测 2 次绝技/轮，0/3 只需 2 轮）；
      * 到 100 即停，不再刷满全部任务；仍会消耗精力。
    """
    from tasks.roaming import run_roaming_fast100

    a.log("== 城中漫游 快速冲 100（优先房产证券/送礼/绝技，达 100 即停）==")
    summary = run_roaming_fast100(a.g, log=a.log, target=100, allow_spend=not dry, dry=dry)
    if dry:
        a.log(f"快速100 干跑：当前活跃 {summary.get('points_before')}，"
              f"方案 {summary.get('plan')}")
        return
    a.log("快速100：" + f"活跃 {summary.get('points_before')}→{summary.get('points_after')}"
          f"（{'达成' if summary.get('target_met') else '未达成'}），"
          f"领 {summary.get('claimed')} 次；训练 {summary.get('rounds')} 轮；"
          f"动作 {len(summary.get('acted', []))}；跳过 {summary.get('skipped')}")
    ensure_menu(a, dry)


def run_daily(g, dry: bool = False, enabled: set[str] | None = None) -> None:
    a = Actions(g)
    t0 = time.time()
    if enabled is None:
        # First-run / legacy default plan.  An explicitly empty set means
        # "nothing selected" and must never silently expand to this default.
        enabled = {"mail", "signin", "fourteen", "gift", "store", "roaming",
                   "estate", "detective"}
    else:
        enabled = set(enabled)
    a.log(f"开始每日流程 dry={dry} 步骤={sorted(enabled)}")
    if not g.is_foreground():
        a.log("游戏不在前台，尝试前置")
        g.focus()

    jobs = [
        ("mail", claim_mail),
        ("signin", daily_signin),
        ("fourteen", daily_fourteen),
        ("events", claim_city_events),
        ("gift", give_gift),
        ("store", claim_store),
        ("roaming", do_roaming_tasks),
        ("roaming_auto", run_roaming_auto),
        ("estate", claim_estate),
        ("detective", claim_detective_order),
        ("gacha", collect_gacha),
    ]
    results: list[tuple[str, str]] = []
    for name, fn in jobs:
        if name not in enabled:
            a.log(f"跳过步骤 {name}")
            results.append((name, "skipped"))
            continue
        try:
            fn(a, dry)
            results.append((name, "ok"))
        except _stop.StopRequested:
            a.log(f"步骤 {name} 被用户停止")
            results.append((name, "stopped"))
            raise
        except Exception as e:  # noqa: BLE001
            a.log(f"步骤 {name} 出错: {e}")
            a.shot(f"daily_err_{name}")
            results.append((name, f"error: {e}"))

    elapsed = time.time() - t0
    a.log(f"每日流程结束，用时 {elapsed:.0f}s")
    try:
        write_report(results, dry, elapsed)
    except Exception as e:  # noqa: BLE001
        a.log(f"写报告失败: {e}")
    # 收尾：若停在 ESC 菜单，回世界（不盲按：只认菜单九宫格文字）
    try:
        from sc.uikit import UiKit
        t = " ".join(h.text for h in a.texts())
        if UiKit.is_grid_text(t) or ("待办事项" in t and "侦探行令" in t and "破幕" in t):
            a.log("每日流程结束：菜单 → ESC 回世界")
            a.press("esc")
            time.sleep(1.2)
    except Exception as e:  # noqa: BLE001
        a.log(f"收尾回世界失败: {e}")


def run_single(g, key: str) -> None:
    """单独执行每日流程里的某一步（GUI「待办」页按钮用）。"""
    a = Actions(g)
    jobs = {
        "estate": claim_estate,
        "detective": claim_detective_order,
        "roaming": do_roaming_tasks,
        "roaming_auto": run_roaming_auto,
        "mail": claim_mail,
        "signin": daily_signin,
        "fourteen": daily_fourteen,
        "gift": give_gift,
        "store": claim_store,
        "events": claim_city_events,
        "gacha": collect_gacha,
    }
    fn = jobs.get(key)
    if fn is None:
        raise ValueError(f"unknown step: {key}")
    t0 = time.time()
    a.log(f"单独执行步骤 {key}")
    fn(a, False)
    a.log(f"步骤 {key} 完成，用时 {time.time() - t0:.0f}s")


def write_report(results: list[tuple[str, str]], dry: bool, elapsed: float) -> str:
    """把本次运行结果写一份 markdown 到 logs/。"""
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log_dir = os.path.join(root, "logs")
    os.makedirs(log_dir, exist_ok=True)
    path = os.path.join(log_dir, time.strftime("report_%Y%m%d_%H%M%S.md"))
    lines = [
        f"# 每日流程报告 {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"- 模式: {'干跑（不点击）' if dry else '实际执行'}",
        f"- 用时: {elapsed:.0f}s",
        "",
        "| 步骤 | 结果 |",
        "| --- | --- |",
    ]
    for name, res in results:
        lines.append(f"| {name} | {res} |")
    lines += ["", "截图都在 `shots/` 下，失败步骤会留 `daily_err_*`。"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    from sc.logbus import emit
    emit(f"报告已写入 {path}", "ok")
    return path


# ---------------------------------------------------------------- combat probe
GAUNTLETS_TAB = (523, 198)
STAGE_CARDS = [(683, 372), (990, 372), (1300, 372)]  # Combat Training / Motive Analysis / Funds Gathering


def run_combat_probe(g, card: int = 0, frames: int = 12, interval: float = 3.0) -> None:
    """进一次副本，连拍战斗界面，再尝试退出。会消耗 30 体力。"""
    a = Actions(g)
    a.log("=== 战斗探测（会消耗 30 体力）===")
    if not ensure_menu(a):
        a.log("不在主菜单，退出")
        return
    if not a.click_template("menu_agenda", threshold=0.85):
        a.g.click(*MENU_ITEMS["agenda"])
    time.sleep(1.6)
    a.g.click(*GAUNTLETS_TAB)
    time.sleep(1.5)
    a.shot_jpg("probe_stages")
    a.log(f"画面: {detect(a.g)}")

    x, y = STAGE_CARDS[card]
    a.log(f"点副本卡片 Go @ ({x},{y})")
    a.g.click(x, y)
    time.sleep(2.2)
    a.shot_jpg("probe_after_card")

    # 可能有消耗体力的确认框
    for w in ("confirm", "start", "challenge", "enter"):
        if safe_click_text(a, w):
            a.log(f"确认框: 点了 {w}")
            break
    time.sleep(3)

    for i in range(frames):
        a.shot_jpg(f"probe_combat_{i:02d}")
        a.log(f"combat frame {i}: {detect(a.g)}")
        time.sleep(interval)

    # 尝试退出：ESC → 可能的离开确认
    a.press("esc")
    time.sleep(1.5)
    a.shot_jpg("probe_after_esc")
    for w in ("leave", "exit", "confirm", "ok"):
        if safe_click_text(a, w):
            a.log(f"离开确认: 点了 {w}")
            break
    time.sleep(2)
    a.shot_jpg("probe_after_leave")
    a.log("战斗探测结束")
def run_explore(g) -> None:
    """把每个面板/每个任务的子页面都截一遍，用于离线补全流程。只截图，不乱点。"""
    a = Actions(g)
    a.log("开始探索截图")

    if not ensure_menu(a):
        a.log("不在主菜单，退出")
        return
    a.shot_jpg("ex_menu")

    panels = [("mail", TOP_ICONS["mail"]), ("city_events", MENU_ITEMS["city_events"]),
              ("store", MENU_ITEMS["store"]), ("commissions", MENU_ITEMS["commissions"]),
              ("city_affairs", MENU_ITEMS["city_affairs"]),
              ("evidence_board", MENU_ITEMS["evidence_board"]), ("map", MENU_ITEMS["map"])]
    for name, (x, y) in panels:
        if not ensure_menu(a):
            break
        a.g.click(x, y)
        time.sleep(2.0)
        a.shot_jpg(f"ex_{name}")
        a.log(f"{name}: {detect(a.g)}")
        ensure_menu(a)

    if ensure_roaming(a):
        a.shot_jpg("ex_roaming")
        for i, (x, y) in enumerate(TASK_ROWS):
            if detect(a.g) != "roaming" and not back_to_roaming(a):
                break
            a.g.click(x, y)
            time.sleep(2.5)
            a.shot_jpg(f"ex_go_{i}")
            a.log(f"go_{i}: {detect(a.g)}")
            if detect(a.g) == "loading":
                time.sleep(6)
                a.shot_jpg(f"ex_go_{i}_loaded")
            back_to_roaming(a)
    a.log("探索结束")
