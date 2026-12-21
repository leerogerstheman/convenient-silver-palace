"""待办事项 → 城中漫游：只读读取今日任务列表（OCR 解析），前端「待办」页用。

2026-12-17 实测的 OCR 版式（1538x870 基准帧）：
  任务名        ( ~585, 283 )    e.g. 领取1次房产证券
  奖励          ( ~1094, 308 )   +30
  按钮/状态     ( ~1265, 311 )   领取 / 前往 / 进行中 / 已完成
  进度          ( ~527, 343 )    进度1/1
  下一行任务名约 +135px；列表可滚动（底部会截断）
  右下角倒计时  ( ~1293, 732 )   23小时45分
解析策略：以「进度 a/b」行作锚点，向上找最近的任务名，同一水平带找 +奖励 与 状态/按钮。
"""
from __future__ import annotations

import re
import time

PROG_RE = re.compile(r"^进度\s*(\d+)\s*/\s*(\d+)$")
REWARD_RE = re.compile(r"^\+\s*\d+$")
COUNTDOWN_RE = re.compile(r"(\d+)\s*小时\s*(\d+)\s*分")
TAB_REGION = (180, 150, 320, 90)
STATE_WORDS = ("领取", "前往", "进行中", "已完成", "未完成", "等待中", "未开始", "已领取", "已领取奖励")


def parse_roaming(items):
    """items: [(text, score, (x,y,w,h))] → {"tasks":[{name,cur,total,reward,state}], "countdown": str}"""
    def center(b):
        return b[0] + b[2] / 2, b[1] + b[3] / 2

    tasks = []
    for t, _s, b in items:
        m = PROG_RE.match((t or "").strip())
        if not m:
            continue
        px, py = center(b)
        if px > 830 or py < 250:
            continue
        cur, total = int(m.group(1)), int(m.group(2))
        # 任务名：上方 20~85px、x 430..830 里最靠近进度的那一条
        name, name_y = None, -1
        for t2, _s2, b2 in items:
            if t2 is t or PROG_RE.match((t2 or "").strip()):
                continue
            cx, cy = center(b2)
            if not (430 <= cx <= 830):
                continue
            if not (py - 85 <= cy <= py - 25):
                continue
            if cy > name_y:
                name, name_y = t2.strip(), cy
        # 奖励与状态：同一水平带
        reward, state = "", ""
        band = (py - 85, py - 20)
        for t2, _s2, b2 in items:
            cx, cy = center(b2)
            if not (band[0] <= cy <= band[1]):
                continue
            txt = (t2 or "").strip()
            if cx > 1200 and txt and not REWARD_RE.match(txt):
                state = txt
            elif cx > 980 and REWARD_RE.match(txt):
                reward = txt.replace(" ", "")
        if name:
            tasks.append({"name": name, "cur": cur, "total": total,
                          "reward": reward, "state": state})
    cd = ""
    for t, _s, b in items:
        m = COUNTDOWN_RE.search((t or "").replace(" ", ""))
        if m:
            cd = f"{m.group(1)} 小时 {m.group(2)} 分"
            break
    # 左下角大号当前活跃度（20/40/... 节点数字在 y≈250..555，活跃合计在 y≈620..690）
    points, best_y = None, -1
    for t, _s, b in items:
        txt = (t or "").strip()
        if not re.fullmatch(r"\d{1,3}", txt):
            continue
        cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
        if cx < 450 and cy > 575 and cy > best_y:
            points, best_y = int(txt), cy
    # 去重（同一任务只留一条）
    seen, out = set(), []
    for tk in tasks:
        k = (tk["name"], tk["cur"], tk["total"])
        if k in seen:
            continue
        seen.add(k)
        out.append(tk)
    return {"tasks": out, "countdown": cd, "points": points}


# Labels that the parser can mistake for a task name after a scroll cuts a
# row: they are tab names, progress words or old tab leftovers, never tasks.
_BAD_TASK_NAMES = {"待办事项", "城中漫游", "历练", "希尔伯特旅馆", "假想实验",
                   "作战范式", "进度", "任务"}
_SCROLL_POINT = (1000, 470)   # inside the task-list panel
_SCROLL_DOWN = 4              # wheel notches per page (negative = toward bottom)
_SCROLL_UP = 20               # enough to clamp back to the top of the list


def _active_points_from_crop(L):
    """Read the big current-activity number under the left reward track.

    The large stylised digits are often missed or misread by full-frame OCR
    (live 2026-12-22: 70 returned nothing, and 90 was truncated to 9).  A
    tight crop (2x grayscale first, raw second) recognises them reliably, so
    it takes priority over the full-frame comparison result.
    """
    try:
        import cv2
        img = L.frame()
        crop = img[570:680, 210:380]
        variants = []
        if crop.size:
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            # Upscaled grayscale first: raw crop misses the thin-stroked "0"
            # (activity 90 was read as 9) while 2x grayscale reads it cleanly.
            variants.append(cv2.resize(gray, None, fx=2, fy=2,
                                       interpolation=cv2.INTER_CUBIC))
            variants.append(crop)
        for v in variants:
            hits = L.ocr.read(v, min_score=0.3)
            vals = []
            for t, _s, b in hits:
                tt = str(t).strip()
                if re.fullmatch(r"\d{1,3}", tt):
                    vals.append((b[1] + b[3] / 2, int(tt)))
            if vals:
                vals.sort()
                return vals[-1][1]
    except Exception:
        pass
    return None


def _merge_roaming_pages(pages):
    """Union parsed task rows seen while scrolling; preserve top-first order.

    A page's first row can be half-cut under the header, producing garbage
    names/states (e.g. ``历练 / 前任``).  Only rows with a valid state word
    are accepted; a later duplicate can fill a missing reward.
    """
    out = []
    index = {}
    for tasks in pages:
        for t in tasks:
            name = (t.get("name") or "").strip()
            state = (t.get("state") or "").strip()
            if not name or name in _BAD_TASK_NAMES:
                continue
            if state not in STATE_WORDS:
                continue
            if name not in index:
                index[name] = dict(t)
                out.append(index[name])
            elif not index[name].get("reward") and t.get("reward"):
                index[name]["reward"] = t["reward"]
    return out


def read_roaming(g=None, log=None, settle=1.6, full=True):
    """打开 待办事项 → 城中漫游 并读任务列表（只读：不点领取/前往）。

    ``full=True`` scrolls the task panel with the mouse wheel to collect rows
    below the fold, then returns the list to the top.  This is required for
    2026-12-22's daily plan: the gift task was row 4/partly hidden, so the old
    first-screen-only read reported "no gift task" and the gift step skipped.
    """
    log = log or (lambda *a: None)
    from sc.live import Live
    L = Live(game=g) if g is not None else Live()
    for _ in range(8):
        t = L.text()
        if "待办事项" in t and "城中漫游" in t and "作战范式" in t:
            break  # 已在待办事项页面（任意页签）
        if "破幕" in t and "侦探行令" in t and "待办事项" in t:
            L.dclick_text("待办事项")
            time.sleep(1.6)
            continue
        L.press("esc")
        time.sleep(1.2)
    L.click_text("城中漫游", region=TAB_REGION)
    t = L.text()
    end = time.time() + 6.0
    while time.time() < end and "进度" not in t:
        time.sleep(0.8)
        t = L.text()
    pages = []
    # Start from the top even if a previous caller left the list scrolled.
    L.scroll(*_SCROLL_POINT, _SCROLL_UP)
    time.sleep(0.7)
    n_pages = 5 if full else 1
    for i in range(n_pages):
        items = L.texts()
        pages.append(parse_roaming(items))
        if not full:
            break
        if i < n_pages - 1:
            L.scroll(*_SCROLL_POINT, -_SCROLL_DOWN)
            time.sleep(0.8)
    if full:
        # Leave the list at the top for callers that click visible rows.
        L.scroll(*_SCROLL_POINT, _SCROLL_UP)
        time.sleep(0.6)
    data = dict(pages[0])
    if full:
        data["tasks"] = _merge_roaming_pages([p["tasks"] for p in pages])
    # The crop is authoritative: full-frame OCR can drop or truncate the big
    # stylised digits (live 2026-12-22: 90 read as 9), which made fast100 think
    # it was below target and stop early.  Fall back to full-frame only when
    # the crop cannot read a number at all.
    pts = _active_points_from_crop(L)
    if pts is not None:
        data["points"] = pts
    data["text"] = t[:400]
    log(f"城中漫游：读到 {len(data['tasks'])} 条任务，活跃 {data.get('points')}，倒计时 {data['countdown'] or '—'}")
    return data
