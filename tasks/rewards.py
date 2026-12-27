"""每日流程「奖励领取」：地产收益 + F2 城中漫游奖励。

两个入口都返回 dict 供状态栏做「预期 / 实际」判定：

* ``estate_claim``  – ESC 菜单 → 地产 → 左上角「当前可领取」；点后徽标消失才算领到。
* ``roaming_claim_f2`` – F2 → 待办事项 → 城中漫游；领取已完成任务、活跃度
  档位礼包（红点），不点「前往」，最后重读活跃度与剩余可领取项。
"""
from __future__ import annotations

import re
import time

from sc.actions import Actions


# ---------------------------------------------------------------- 地产
ESTATE_CLOCK_RE = re.compile(r"(\d{1,2}:\d{2}(?::\d{2})?)\s*后可领取")
ASSIST_COUNTDOWN_RE = re.compile(r"\d{1,2}:\d{2}:\d{2}")
ASSIST_ABORT_WORDS = ("是否召回", "中止协助", "无法获得奖励")


def parse_estate_status(text: str) -> dict:
    """Pure parser for the 城市地产 page."""
    t = text or ""
    m = ESTATE_CLOCK_RE.search(t.replace(" ", ""))
    return {
        "estate": "城市地产" in t,
        "claimable": "当前可领取" in t,
        "next_in": m.group(1) if m else None,
        "assist_counter": "2/2" in t.replace(" ", ""),
        "assist_ready": "协助完成，可领取奖励" in t,
    }


def parse_assist_overview(text: str) -> dict:
    """Pure parser for 协助总览 / 协助报告 (round X 2/2 icon).

    2026-12-27 shipped game showed a completed-assist state titled
    「协助报告」 (rows with rewards, 关闭 / 一键协助, no countdowns) instead of
    the running 「协助总览」.  Treat both as the assist sub-page, while keeping
    the two layouts distinguishable so the caller never probes A on a report.
    """
    t = text or ""
    view = "协助总览" in t
    report = "协助报告" in t
    rows = []
    for name in ("滨河公园", "仲夏夜宴会厅", "光见教堂"):
        if name in t:
            rows.append(name)
    countdowns = ASSIST_COUNTDOWN_RE.findall(t)
    return {
        "assist": view or report,
        "overview": view,
        "report": report,
        "rows": rows,
        "countdowns": countdowns,
        "in_progress": bool(countdowns),
        "abort_warning": any(w in t for w in ASSIST_ABORT_WORDS),
        "limit": "已达到协助上限" in t,
    }


def _read_lines(a: Actions) -> str:
    return "\n".join(h.text for h in a.texts())


def _pad_press(pad, name: str, log=None) -> None:
    pad.press(name, duration=0.08)
    if log:
        log(f"地产：手柄 {name.upper()}")


def _claim_estate_income(a: Actions, log) -> bool:
    """Claim the timed estate income. The on-screen round prompt is Y (gamepad).

    Verified live 2026-12-25 01:22–01:24: pressing gamepad Y while the badge says
    「当前可领取」 reset it to 「04:59后可领取收益」 and increased both displayed
    resources (e.g. 6,9xx and 330). Keyboard Y / mouse click on the badge did
    not work reliably; use the gamepad first, with a mouse click fallback.
    """
    try:
        from sc.gp import Pad
        pad = Pad()
    except Exception as e:  # noqa: BLE001
        pad = None
        log(f"地产：手柄不可用，改用鼠标点击（{e}）")
    for attempt in range(2):
        t = _read_lines(a)
        if "当前可领取" not in t:
            return True
        hits = a.find_text("当前可领取")
        if not hits:
            time.sleep(0.8)
            continue
        if pad is not None:
            _pad_press(pad, "y", log)
        else:
            a.g.click(*hits[0].center)
        time.sleep(1.6)
        t2 = _read_lines(a)
        if "当前可领取" not in t2:
            log("地产：收益已领取（" + ("出现倒计时" if "后可领取" in t2 else "徽标已变化") + "）")
            return True
        # Y may have been swallowed; click the badge itself once as fallback.
        a.log(f"地产：Y 未生效，鼠标点击「当前可领取」@ {hits[0].center}（第 {attempt + 1} 次）")
        a.g.click(*hits[0].center)
        time.sleep(1.8)
        t3 = _read_lines(a)
        if "当前可领取" not in t3:
            log("地产：收益已领取（鼠标点击成功）")
            return True
        time.sleep(0.8)
    return False


def _claim_assist_helpers(a: Actions, log) -> dict:
    """Open the assist sub-page with X and safely collect finished assists.

    Historical live behaviour (2026-12-25, 协助总览): running helpers show
    countdowns; pressing A early warns 「召回协助角色将中止协助，无法获得
    奖励，是否召回？」 — B cancels immediately and no reward is sacrificed.
    Completed helpers could be claimed with A and the estate hint disappeared.

    2026-12-27: with helpers completed, X showed 「协助报告」 (rows with reward
    amounts + 关闭 / 一键协助) rather than the old countdown list.  We now
    recognise it, never press A / click 一键协助 there (which could dispatch
    new assists), close it with B and verify on 城市地产 whether the
    「协助完成，可领取奖励」 hint disappeared.  If it still remains we report
    "not confirmed" instead of claiming success or repeatedly clicking.
    """
    out = {"opened": False, "claimed": 0, "in_progress": False, "report": False,
           "report_settled": False, "detail": ""}
    try:
        from sc.gp import Pad
        pad = Pad()
    except Exception as e:  # noqa: BLE001
        out["detail"] = f"手柄不可用：{e}"
        return out
    st = {}
    for _ in range(2):
        _pad_press(pad, "x", log)
        time.sleep(1.5)
        t = _read_lines(a)
        st = parse_assist_overview(t)
        if st.get("assist"):
            out["opened"] = True
            out["report"] = bool(st.get("report"))
            break
    if not out["opened"]:
        out["detail"] = "未打开协助总览/协助报告（跳过）"
        return out
    title = "协助报告" if out["report"] else "协助总览"
    out["in_progress"] = bool(st.get("in_progress"))
    out["detail"] = f"{title} {len(st['rows'])} 项；倒计时 {st['countdowns']}"
    a.log(f"地产：{title} rows={st['rows']} countdowns={st['countdowns']}")
    saw_report = bool(out["report"])
    if saw_report:
        a.log("地产：检测到『协助报告』，只读关闭并回到地产页核对（不按 A、不点一键协助）")
    else:
        # Probe at most twice. A warning means "not finished yet": cancel and stop.
        for _ in range(2):
            _pad_press(pad, "a", log)
            time.sleep(1.5)
            t = _read_lines(a)
            # Reward/claim popup after pressing A: dismiss and read on.
            for _wait in range(3):
                if "点击空白处关闭" in t or "点击空白区域关闭" in t:
                    a.log("地产：关闭协助奖励弹窗")
                    a.g.click(300, 300)
                    time.sleep(0.8)
                    t = _read_lines(a)
                else:
                    break
            st2 = parse_assist_overview(t)
            if st2["abort_warning"] or "是否召回" in t or "中止协助" in t:
                _pad_press(pad, "b", log)
                time.sleep(1.0)
                out["in_progress"] = True
                out["detail"] = "协助仍在进行中；已取消召回，未放弃奖励"
                a.log("地产：协助仍在倒计时，按 B 取消召回（不放弃奖励）")
                break
            if st2.get("report"):
                # A completed claim opened the report/settlement screen.
                saw_report = True
                a.log("地产：出现『协助报告』，停止探测，返回地产页核对提示")
                break
            if st2.get("overview"):
                if len(st2["countdowns"]) < len(st["countdowns"]):
                    out["claimed"] += 1
                    st = st2
                    a.log("地产：已领取 1 项协助奖励")
                    continue
                out["detail"] = "已探测协助项；未确认可领取状态"
                break
            if "城市地产" in t:
                if "协助完成，可领取奖励" not in t:
                    out["claimed"] += 1
                    out["in_progress"] = False
                    out["detail"] = "已领取协助奖励（可领取提示消失）"
                    a.log("地产：已领取协助奖励（页面返回地产，可领取提示消失）")
                else:
                    out["detail"] = "协助完成提示仍在；未重复点击"
                break
            out["detail"] = "已探测协助项；未确认可领取状态"
            break
    # Close report/overview with B until the estate main page is back.
    for _ in range(4):
        t = _read_lines(a)
        if "协助报告" not in t and "协助总览" not in t and "城市地产" in t:
            break
        _pad_press(pad, "b", log)
        time.sleep(1.0)
    t = _read_lines(a)
    if saw_report:
        if "城市地产" in t and "协助完成，可领取奖励" not in t:
            out["report_settled"] = True
            out["in_progress"] = False
            out["detail"] = "协助报告已结算（地产页可领取提示消失）"
            a.log("地产：协助报告关闭后『协助完成，可领取奖励』已消失")
        elif "城市地产" in t:
            out["detail"] = ("已关闭协助报告；地产页仍显示『协助完成，可领取奖励』"
                             "（未确认领取，未继续点击）")
            a.log("地产：" + out["detail"])
        else:
            out["detail"] = "已关闭协助报告（未回到城市地产页）"
    return out


def estate_claim(g, log=print) -> dict:
    from tasks.daily import ensure_menu
    a = Actions(g)
    out = {"ok": False, "status": "error", "claimed": 0, "assist_claimed": 0,
           "assist_report_settled": False, "assist": "", "detail": ""}
    if not ensure_menu(a):
        out["detail"] = "进不了主菜单"
        return out
    if not a.dclick_text("地产", settle=0.4, timeout=4):
        out["detail"] = "菜单里没找到「地产」"
        try:
            ensure_menu(a)
        except Exception:
            pass
        return out
    end = time.time() + 16
    txt = ""
    while time.time() < end:
        time.sleep(0.8)
        txt = _read_lines(a)
        if any(k in txt for k in ("城市地产", "当前可领取", "后可领取", "计划阶段")):
            break
    a.shot("daily_estate")
    if "城市地产" not in txt and "当前可领取" not in txt and "计划阶段" not in txt:
        out["detail"] = "未识别到地产页"
        ensure_menu(a)
        return out
    claimed_income = False
    if "当前可领取" in txt:
        claimed_income = _claim_estate_income(a, log)
    elif "后可领取" in txt or "城市地产" in txt:
        log("地产：没有可领取的收益（已领或在冷却中）")
    if "协助完成，可领取奖励" in txt:
        log("地产：主页面显示『协助完成，可领取奖励』，进入协助总览领取")
    assist = _claim_assist_helpers(a, log)
    out["assist_claimed"] = assist.get("claimed", 0)
    out["assist_report_settled"] = bool(assist.get("report_settled"))
    out["assist"] = assist.get("detail", "")
    a.shot("daily_estate_after")
    if claimed_income:
        out.update(ok=True, status="claimed", claimed=1,
                   detail="已领取地产收益（「当前可领取」标记消失）")
        if out["assist_claimed"]:
            out["detail"] += f"；并领取协助奖励 {out['assist_claimed']} 项"
        elif out["assist_report_settled"]:
            out["detail"] += "；协助报告已结算（可领取提示消失）"
        elif assist.get("in_progress"):
            out["detail"] += "；协助仍在倒计时，未召回（不放弃奖励）"
        elif assist.get("opened"):
            out["detail"] += "；" + (assist.get("detail") or "协助已检查")
    elif out["assist_claimed"] > 0:
        out.update(ok=True, status="claimed", claimed=out["assist_claimed"],
                   detail=f"已领取协助奖励 {out['assist_claimed']} 项")
    elif out["assist_report_settled"]:
        out.update(ok=True, status="claimed", claimed=1,
                   detail="协助报告已结算（地产页可领取提示消失）")
    elif "当前可领取" in txt:
        out["detail"] = "重试后「当前可领取」仍在，可能未领到（已留截图）"
    else:
        out.update(ok=True, status="nothing",
                   detail="没有可领取的地产收益" + (
                       "；协助仍在倒计时（未召回）" if assist.get("in_progress") else ""))
    ensure_menu(a)
    return out


# ---------------------------------------------------------------- 城中漫游（F2）
_CLAIM_WORDS = ("领取", "一键领取", "全部领取", "领取全部", "待领取")


def _dismiss_overlay(L) -> None:
    t = L.text()
    if "点击空白区域关闭" in t:
        L.click(768, 470)
        time.sleep(0.5)
    elif "已获得" in t or "道具详情" in t:
        L.press("esc")
        time.sleep(0.6)


def _claim_visible(L, log=None) -> int:
    """Click exact 领取-type buttons currently on the page; never 前往."""
    n = 0
    for _ in range(14):
        hits = [h for h in L.texts()
                if h[0].strip() in _CLAIM_WORDS]
        if not hits:
            break
        b = hits[0][2]
        x, y = int(b[0] + b[2] / 2), int(b[1] + b[3] / 2)
        L.click(x, y)
        if log:
            log(f"领取奖励 @ ({x},{y})")
        n += 1
        time.sleep(1.0)
        _dismiss_overlay(L)
    return n


def _remaining_claimable(tasks) -> list[str]:
    return [t.get("name", "") for t in (tasks or [])
            if (t.get("state") or "") in ("领取", "待领取")
            or (t.get("cur", 0) >= t.get("total", 1) and (t.get("state") or "") == "领取")]


def roaming_claim_f2(g, log=print) -> dict:
    """F2 → 待办事项 → 城中漫游：领取已完成任务与活跃档位礼包。"""
    from sc.live import Live
    from tasks import hub, todo
    from tasks.daily import claim_activity_tiers

    log = log or (lambda *a: None)
    L = Live(game=g)
    out = {"ok": False, "status": "error", "points_before": None, "points_after": None,
           "tasks_claimed": 0, "tiers_claimed": [], "remaining": [], "tasks": [],
           "detail": "", "elapsed": 0.0}
    t0 = time.time()
    # 先尝试直接按 F2；若当前是其他弹窗则退回世界后再开。
    if not hub.open_hub(L, log):
        for _ in range(5):
            L.press("esc")
            time.sleep(0.9)
            if "功能轮盘" in L.text() or "召唤马匹" in L.text():
                break
        if not hub.open_hub(L, log):
            out["detail"] = "打不开 F2 待办事项"
            return out
    hub.click_tab(L, "城中漫游", log)
    time.sleep(1.0)
    data = todo.read_roaming(g, log=log)
    pts0 = data.get("points")
    if pts0 is None:
        try:
            pts0 = todo._active_points_from_crop(L)
        except Exception:
            pts0 = None
    out["points_before"] = pts0
    out["tasks"] = data.get("tasks", [])
    log(f"城中漫游（F2）：开始前活跃度 {pts0}，任务 {len(out['tasks'])} 条")

    claimed = 0
    # 逐页领取（列表较长时下方任务需要滚动）
    for page in range(4):
        claimed += _claim_visible(L, log)
        if page < 3:
            L.scroll(1000, 470, -4)
            time.sleep(0.8)
    L.scroll(1000, 470, 20)
    time.sleep(0.7)
    # 活跃度 20/40/60/80/100 档位礼包（仅红点）
    try:
        tiers = claim_activity_tiers(Actions(g), dry=False, open_page=False)
    except Exception as e:  # noqa: BLE001
        log(f"活跃档位领取异常：{e}")
        tiers = []
    time.sleep(0.8)
    data2 = todo.read_roaming(g, log=log)
    # 第一次领取可能因奖励弹层/红点刷新时序少记了档位；再检查一次红点。
    try:
        more = claim_activity_tiers(Actions(g), dry=False, open_page=False)
        if more:
            tiers = list(tiers) + [t for t in more if t not in tiers]
    except Exception as e:  # noqa: BLE001
        log(f"活跃档位二次核对异常：{e}")
    pts1 = data2.get("points")
    tasks2 = data2.get("tasks", [])
    remaining = _remaining_claimable(tasks2)
    out.update(points_after=pts1, tasks_claimed=claimed, tiers_claimed=list(tiers),
               remaining=remaining, tasks=tasks2, elapsed=round(time.time() - t0, 1))
    total = claimed + len(tiers)
    if total > 0:
        out.update(ok=True, status="claimed",
                   detail=f"领取任务奖励 {claimed} 次、活跃礼包 {len(tiers)} 个"
                          f"（{('、'.join(map(str, tiers)) + ' 档') if tiers else '无档位'}），"
                          f"活跃度 {pts0}→{pts1}")
    elif remaining:
        out["detail"] = f"仍有 {len(remaining)} 条显示可领取但未能点击：{remaining[:3]}"
    else:
        out.update(ok=True, status="nothing",
                   detail=f"目前没有可领取的奖励（活跃度 {pts0}→{pts1}）")
    hub.close_hub(L)
    return out
