"""每日流程「奖励领取」：地产收益 + F2 城中漫游奖励。

两个入口都返回 dict 供状态栏做「预期 / 实际」判定：

* ``estate_claim``  – ESC 菜单 → 地产 → 左上角「当前可领取」；点后徽标消失才算领到。
  右上角协助入口打开的「协助报告」是两段式流程：先按对应按钮『一键协助』，
  确认出现「协助开始」并回到城市地产，才算重新派遣成功。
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
# 2026-12-29 live OCR of the shipped 城市地产「协助报告」page (native 1920x1080):
#   title 协助报告; rows 光见教堂 / 仲夏夜宴会厅 / 滨河公园;
#   bottom buttons: [B] 关闭   [Y] 一键协助.
# Only these exact observed labels authorise the second click.  The user's
# recollection 「重新派遣 / 一键派遣」 did NOT match the real screen, so they
# are deliberately not guessed as clickable labels.
ASSIST_DISPATCH_LABEL = "一键协助"
ASSIST_DISPATCH_START_WORDS = ("协助开始", "协助已开始")
ASSIST_RECALL_WORDS = ("召回", "中止协助", "放弃奖励")
_BUTTON_PREFIX_RE = re.compile(
    r"^[A-Za-z\u2460-\u24ff\u2600-\u27bf\u00b7\u2022\u25cf\u25cb\u25c6\u25c7\s]+")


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


def _assist_button_tokens(text: str) -> set[str]:
    """OCR button labels as exact normalised tokens (never prose substrings).

    ``Actions.texts()`` returns one OCR box per line; synthetic tests separate
    boxes with ``|``.  We remove whitespace and an optional leading controller
    glyph (Y / B / circled glyphs), so ``"Y 一键协助"`` -> ``"一键协助"``.
    Other wording stays unknown and is never mapped to the dispatch button.
    """
    out: set[str] = set()
    for raw in re.split(r"[\r\n|｜]+", text or ""):
        c = re.sub(r"\s+", "", raw)
        c = _BUTTON_PREFIX_RE.sub("", c).strip("·•.,，。:：;；")
        if c:
            out.add(c)
    return out


def parse_assist_overview(text: str) -> dict:
    """Pure parser for 协助总览 / 协助报告 (upper-right circular X entry).

    Historical layouts:
    * 2026-12-25 「协助总览」: running helpers have countdowns + 召回 controls;
      pressing A early only warns 「召回协助角色将中止协助，无法获得奖励，是否召回？」 — B cancels
      immediately and no reward is sacrificed.
    * 2026-12-27/29 「协助报告」: completed rows with rewards, no countdowns,
      bottom buttons are really B 关闭 and Y 一键协助.  The report is NOT
      read-only any more: one-key assist is the required second stage and
      starts a fresh dispatch (live: toast 协助开始, back on 城市地产, badge
      3/3, re-opening X shows 协助总览 with three countdowns).

    Keep the layouts distinguishable.  ``dispatch_ready`` is true only for a
    report whose exact action label and no recall/abort wording were read.
    """
    t = text or ""
    view = "协助总览" in t
    report = "协助报告" in t
    rows = []
    for name in ("滨河公园", "仲夏夜宴会厅", "光见教堂"):
        if name in t:
            rows.append(name)
    countdowns = ASSIST_COUNTDOWN_RE.findall(t)
    tokens = _assist_button_tokens(t)
    abort_warning = any(w in t for w in ASSIST_ABORT_WORDS)
    recall_or_abort = abort_warning or any(w in t for w in ASSIST_RECALL_WORDS)
    dispatch_label = ASSIST_DISPATCH_LABEL in tokens
    close_label = "关闭" in tokens
    return {
        "assist": view or report,
        "overview": view,
        "report": report,
        "rows": rows,
        "countdowns": countdowns,
        "in_progress": bool(countdowns),
        "abort_warning": abort_warning,
        "limit": "已达到协助上限" in t,
        # Exact buttons read from this frame; used to refuse unknown pages.
        "dispatch_label": dispatch_label,
        "close_label": close_label,
        "recall_or_abort": bool(recall_or_abort),
        "dispatch_ready": bool(report and dispatch_label and not recall_or_abort),
    }


def _is_estate_main(text: str, st: dict | None = None) -> bool:
    """True only for the plain 城市地产 main screen (no report/overview/warning)."""
    st = st if st is not None else parse_assist_overview(text)
    return bool("城市地产" in (text or "") and not st.get("assist")
                and not st.get("abort_warning") and not st.get("recall_or_abort"))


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


def _dispatch_from_report(a: Actions, pad, log) -> dict:
    """Second stage of the report flow: press Y only on a confirmed safe page.

    Live verified 2026-12-29 16:36 on PID 12556: one Y on 「协助报告」 produced
    the transient toast 「协助开始」, automatically returned to 城市地产, then
    X opened 「协助总览」 with three running countdowns (3/3).  This is a real
    dispatch, not a reward claim and not an abort.

    Safety / acceptance contract:
    * requires report title + exact OCR label 一键协助 + no recall/abort words;
    * sends Y at most once (never A, never a guessed coordinate/label);
    * success is confirmed only by BOTH returning to the estate main page AND
      reading the 协助开始/协助已开始 toast captured after that single Y;
    * timeout, partial return without the toast, unknown labels or a warning
      report confirmed=False without another click.
    """
    res = {"attempted": False, "confirmed": False, "returned": False,
           "toast_seen": False, "detail": ""}
    st = parse_assist_overview(_read_lines(a))
    # Bottom buttons may finish rendering a moment after the title/list.
    for i in range(3):
        if st.get("dispatch_ready") or st.get("recall_or_abort") or not st.get("report"):
            break
        if i < 2:
            time.sleep(0.45)
            st = parse_assist_overview(_read_lines(a))
    if st.get("recall_or_abort") or st.get("abort_warning"):
        res["detail"] = "协助报告页出现召回/中止警告，未按 Y、未点击『一键协助』"
        return res
    if not st.get("report"):
        res["detail"] = "等待确认时已不在协助报告页，未点击"
        return res
    if not st.get("dispatch_ready"):
        res["detail"] = ("协助报告页未确认到完整的『一键协助』按钮"
                         "（按钮未知或 OCR 未读全），未点击")
        return res

    res["attempted"] = True
    a.log("地产：协助报告页已确认『一键协助』按钮，按手柄 Y 一次（不按 A、不点召回）")
    _pad_press(pad, "y", log)
    # The live toast was present in the first frame captured about 1 s after Y.
    # A normal OCR read takes ~1-2 s, so capture with a short settle, then read.
    time.sleep(0.8)
    returned_reads = 0
    for i in range(5):
        if i:
            time.sleep(0.55)
        t = _read_lines(a)
        st2 = parse_assist_overview(t)
        if any(w in t for w in ASSIST_DISPATCH_START_WORDS):
            res["toast_seen"] = True
        if _is_estate_main(t, st2):
            res["returned"] = True
            returned_reads += 1
            if res["toast_seen"]:
                break
            # Arrived before the toast was drawn: allow one more read for it.
            if returned_reads >= 2:
                break
        elif st2.get("report"):
            # Still the report (possibly mid-transition): keep polling, never re-press.
            returned_reads = 0
        elif st2.get("abort_warning"):
            break
    res["confirmed"] = bool(res["returned"] and res["toast_seen"])
    if res["confirmed"]:
        res["detail"] = ("协助报告页『一键协助』已生效：出现『协助开始』并自动返回城市地产"
                         "（新协助倒计时已开始）")
    elif res["returned"]:
        res["detail"] = ("按 Y 后已离开协助报告回到城市地产，但未读到『协助开始』提示；"
                         "未确认本次重新派遣成功，未重复点击")
    else:
        res["detail"] = ("按 Y 后超时/画面未确认：未确认出现『协助开始』并返回城市地产；"
                         "未重复点击")
    return res


def _claim_assist_helpers(a: Actions, log) -> dict:
    """X → 协助总览/协助报告: protect running helpers, claim, redispatch safely.

    2026-12-25 「协助总览」: running helpers show countdowns; pressing A early
    only warns 「召回协助角色将中止协助，无法获得奖励，是否召回？」 — B cancels
    immediately and no reward is sacrificed.  This countdown protection is
    unchanged.

    2026-12-27 shipped 「协助报告」 used to be treated as read-only.  2026-12-29
    live shows the report is the first stage of a required two-stage flow:
    after X opens it, the user must activate its gold Y 「一键协助」 button,
    which starts a fresh dispatch and returns to 城市地产.  ``report_settled``
    is kept as a compatibility alias for a confirmed dispatch; new callers
    should read ``dispatch_confirmed`` (and ``dispatched``).  An unconfirmed
    report is reported as such and never counted as success.
    """
    out = {"opened": False, "claimed": 0, "in_progress": False, "report": False,
           "report_settled": False, "dispatched": False,
           "dispatch_confirmed": False, "detail": ""}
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
    report_result = None
    if saw_report:
        a.log("地产：检测到『协助报告』——这是需要点击的新页面，将先核对按钮再按 Y 一键协助")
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
                a.log("地产：出现『协助报告』，将由第二段流程核对按钮后处理")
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

    if saw_report:
        report_result = _dispatch_from_report(a, pad, log)
        if report_result["confirmed"]:
            out["dispatched"] = True
            out["dispatch_confirmed"] = True
            # Compatibility alias: old callers used report_settled for a
            # completed report flow.  It now means verified redispatch only.
            out["report_settled"] = True
            out["in_progress"] = True
            out["detail"] = report_result["detail"]
            a.log("地产：" + out["detail"])
        else:
            out["detail"] = report_result["detail"]
            a.log("地产：" + out["detail"])

    # Close a still-open report/overview with B (safe cancel).  After a
    # confirmed dispatch the game already returned to 城市地产, so this is a
    # no-op.  Never use this cleanup to claim usability or success.
    for _ in range(4):
        t = _read_lines(a)
        if "协助报告" not in t and "协助总览" not in t and "城市地产" in t:
            break
        _pad_press(pad, "b", log)
        time.sleep(1.0)
    return out


def estate_claim(g, log=print) -> dict:
    from tasks.daily import ensure_menu
    a = Actions(g)
    out = {"ok": False, "status": "error", "claimed": 0, "assist_claimed": 0,
           "assist_dispatched": False, "assist_report_settled": False,
           "assist": "", "detail": ""}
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
        log("地产：主页面显示『协助完成，可领取奖励』，进入协助页核对（报告页按两段式流程处理）")
    assist = _claim_assist_helpers(a, log)
    out["assist_claimed"] = assist.get("claimed", 0)
    out["assist_dispatched"] = bool(assist.get("dispatch_confirmed") or assist.get("dispatched"))
    out["assist_report_settled"] = bool(assist.get("report_settled"))
    out["assist"] = assist.get("detail", "")
    a.shot("daily_estate_after")
    if claimed_income:
        out.update(ok=True, status="claimed", claimed=1,
                   detail="已领取地产收益（「当前可领取」标记消失）")
        if out["assist_claimed"]:
            out["detail"] += f"；并领取协助奖励 {out['assist_claimed']} 项"
        elif out["assist_dispatched"]:
            out["detail"] += "；协助报告已确认『一键协助』：出现『协助开始』并返回城市地产（新协助已开始）"
        elif assist.get("in_progress"):
            out["detail"] += "；协助仍在倒计时，未召回（不放弃奖励）"
        elif assist.get("opened"):
            out["detail"] += "；" + (assist.get("detail") or "协助已检查")
    elif out["assist_claimed"] > 0:
        out.update(ok=True, status="claimed", claimed=out["assist_claimed"],
                   detail=f"已领取协助奖励 {out['assist_claimed']} 项")
    elif out["assist_dispatched"]:
        out.update(ok=True, status="claimed", claimed=1,
                   detail="协助报告已确认『一键协助』：出现『协助开始』并返回城市地产（新协助倒计时已开始）")
    elif assist.get("report") and not out["assist_report_settled"]:
        out.update(ok=False, status="error",
                   detail=assist.get("detail") or "协助报告页未确认完成（未计为成功）")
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
