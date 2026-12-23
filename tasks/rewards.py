"""每日流程「奖励领取」：地产收益 + F2 城中漫游奖励。

两个入口都返回 dict 供状态栏做「预期 / 实际」判定：

* ``estate_claim``  – ESC 菜单 → 地产 → 左上角「当前可领取」；点后徽标消失才算领到。
* ``roaming_claim_f2`` – F2 → 待办事项 → 城中漫游；领取已完成任务、活跃度
  档位礼包（红点），不点「前往」，最后重读活跃度与剩余可领取项。
"""
from __future__ import annotations

import time

from sc.actions import Actions


# ---------------------------------------------------------------- 地产
def estate_claim(g, log=print) -> dict:
    from tasks.daily import ensure_menu
    a = Actions(g)
    out = {"ok": False, "status": "error", "claimed": 0, "detail": ""}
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
    end = time.time() + 14
    txt = ""
    while time.time() < end:
        time.sleep(0.8)
        txt = " ".join(h.text for h in a.texts())
        if any(k in txt for k in ("城市地产", "当前可领取", "后可领取", "计划阶段")):
            break
    a.shot("daily_estate")
    if "当前可领取" not in txt:
        if "后可领取" in txt or "城市地产" in txt or "地产" in txt:
            out.update(ok=True, status="nothing",
                       detail="没有可领取的收益（已领或在冷却中）")
        else:
            out["detail"] = "未识别到地产页"
        ensure_menu(a)
        return out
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
        time.sleep(1.2)
    if claimed:
        out.update(ok=True, status="claimed", claimed=1,
                   detail="已领取地产收益（「当前可领取」标记消失）")
    else:
        out["detail"] = "重试后「当前可领取」仍在，可能未领到（已留截图）"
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
