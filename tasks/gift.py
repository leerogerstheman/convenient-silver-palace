"""每日「向任意角色送出 1 份礼物」自动完成（2026-12-19 实机打通）。

实机流程（PC 1538×870 基准）：
  待办事项→城中漫游→送礼任务「前往」→角色档案「赠礼」→确认返回事务所
  → 事务所 NPC 前提示「互动 F / 对话」：滚轮向下选到「对话」再按 F
  → 对话推进到选项「赠送礼物 / 更换访客 / 离开」→ F 选「赠送礼物」
  → 礼物面板：逐格预览，选默契增量最小（≤max_trust，默认 400，避免误送 +1000 特殊礼物）
  → 点「赠送」；核对当日可接受次数/可赠送次数减少 → ESC 回世界。

安全：今天任务已完成/已领取时直接跳过；没有礼物或只剩高价值礼物时不送；不重试第二次。
礼物偏好（config.json → gift_pref）：lowest=最低默契（默认≤400）；prefer=优先指定礼物
（找不到退回最低默契）；only=只送指定礼物（找不到跳过）。角色固定走同谋上次档案。
"""
from __future__ import annotations

import re
import time

GIFT_SLOTS = ((152, 706), (96, 706), (208, 706), (264, 706), (320, 706))
MAX_GIFT_TRUST = 400


def _wait(L, pred, timeout=8.0, interval=0.35):
    end = time.time() + timeout
    t = ""
    while time.time() < end:
        t = L.text()
        if pred(t):
            return t
        time.sleep(interval)
    return t


def _to_world(L, log=None, max_esc=6) -> bool:
    for _ in range(max_esc):
        t = L.text()
        if ("功能轮盘" in t or "召唤马匹" in t or "脱轨" in t) and "待办事项" not in t:
            return True
        L.press("esc")
        time.sleep(0.9)
    return False


def _parse_limits(t: str):
    """读礼物面板：今日该角色可接受 X/3、今日还可赠送 Y。"""
    acc = None
    left = None
    m = re.search(r"(\d+)\s*/\s*3", t or "")
    if m:
        acc = int(m.group(1))
    m = re.search(r"今日可赠送[：:]\s*(\d+)", t or "")
    if m:
        left = int(m.group(1))
    return acc, left


def parse_gift_preview(t: str, current_trust=None):
    """从选中礼物后的 OCR 文本提取 (礼物名, 默契增量)；无效返回 (None, None)。

    OCR 常把「+200 585/800」粘成「+200585/800」：优先用已知当前默契值 585 对齐切分，
    再退回按 /800 前 3 位切分（如 +1000585/800 → +1000）。
    """
    if not t or "清空选择" not in t or "赠送" not in t:
        return None, None
    name = None
    m = re.search(r"\|\s*([^|]{1,24}?)\s*\|\s*可作为礼物赠送", t)
    if m:
        name = m.group(1).strip()
    gain = None
    if current_trust is not None:
        # Normal case: "+200185/800" (gain joined to the known current trust).
        m = re.search(r"\+\s*(\d+?)\s*" + re.escape(str(current_trust)) + r"\s*/?\s*800", t)
        if m:
            gain = int(m.group(1))
    if gain is None:
        m = re.search(r"\+\s*(\d+?)\s*(\d{3})\s*/\s*800", t)
        if m:
            gain = int(m.group(1))
    if gain is None:
        # 2026-12-22 live: OCR dropped the "/800" suffix entirely and output
        # "+200185" / "+400185".  The old fallback read this as gain=200185,
        # so choose_gift() rejected every affordable gift.  When the raw
        # number is longer than a single gain, split the trailing 3 digits
        # as the current trust (the same split the /800 branch performs).
        # "+1000" alone stays the special +1000 gift and is never split.
        m = re.search(r"\+\s*(\d+)", t)
        if m:
            raw = m.group(1)
            if len(raw) >= 6:
                gain = int(raw[:-3])
            else:
                gain = int(raw)
    if not gain:
        return name, None
    return name, gain


def _norm_name(s) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def choose_gift(candidates, mode: str = "lowest", preferred: str = "",
                max_trust: int = MAX_GIFT_TRUST):
    """从 [(默契增量, 格序号, 礼物名)] 里选一份；返回同一元组或 None。

    mode=lowest：默认，选默契增量最低且 ≤max_trust 的礼物（不碰 +1000 特殊礼）。
    mode=prefer：优先指定礼物（玩家点名允许 >max_trust）；找不到则退回最低默契。
    mode=only  ：只送指定礼物；找不到返回 None（跳过不送）。
    """
    cands = list(candidates or [])
    pref = _norm_name(preferred)
    mode = mode if mode in ("lowest", "prefer", "only") else "lowest"
    if mode in ("prefer", "only") and pref:
        exact = [c for c in cands if _norm_name(c[2]) == pref]
        part = [c for c in cands if pref and pref in _norm_name(c[2])]
        hit = exact or part
        if hit:
            return hit[0]
        if mode == "only":
            return None
    safe = [c for c in cands if c[0] <= max_trust]
    if not safe:
        return None
    return min(safe, key=lambda c: (c[0], c[1]))


def give_gift_once(g=None, log=None, live=None, dry: bool = False,
                   max_trust: int = MAX_GIFT_TRUST, probe: bool = False,
                   preferred: str = "", mode: str = "lowest") -> dict:
    """送 1 份礼物完成每日任务；返回 dict(ok, skipped, gift, trust, before, after, elapsed)。

    probe=True：走完整流程到最后选中礼物预览，但不点「赠送」、退出（用于测试）。
    preferred/mode：玩家礼物偏好（见 choose_gift）；角色仍走「同谋」上次查看的档案。
    """
    log = log or (lambda *a: None)
    from sc.live import Live
    from tasks.todo import read_roaming

    mode = mode if mode in ("lowest", "prefer", "only") else "lowest"
    preferred = (preferred or "").strip()
    L = live if live is not None else Live(game=g)
    t0 = time.time()
    out = {"ok": False, "skipped": None, "gift": None, "trust": None,
           "before": None, "after": None, "elapsed": 0.0, "mode": mode,
           "preferred": preferred}

    def done(**kw):
        out.update(kw)
        out["elapsed"] = round(time.time() - t0, 1)
        return out

    data = read_roaming(L.g, log=log)
    tasks = data.get("tasks", [])
    task = next((x for x in tasks if "礼物" in x["name"] or "赠礼" in x["name"]), None)
    if task is None:
        log("[送礼] 今日待办里没有送礼任务，跳过")
        return done(skipped="today_no_gift_task")
    if task["cur"] >= task["total"] and not probe:
        log(f"[送礼] 送礼任务已完成（{task['cur']}/{task['total']}），跳过不重复送")
        return done(skipped="gift_task_already_complete")
    if dry:
        log(f"[送礼] (dry) 待做：{task['name']} {task['cur']}/{task['total']}")
        return done(skipped="dry")

    # 1) 回世界 → ESC 菜单 →「同谋」→（上次查看的）角色档案（2026-12-19 实机：点同谋直接进法索档案）
    if not _to_world(L, log):
        return done(skipped="cannot_reach_world")
    t = ""
    for _ in range(4):
        L.press("esc")
        time.sleep(1.0)
        t = L.text()
        if "同谋" in t and "城中大事" in t:
            break
    else:
        log("[送礼] 打不开主菜单")
        return done(skipped="menu_not_found")
    L.click_text("同谋")
    log("[送礼] 已点菜单「同谋」，等待角色档案")
    t = _wait(L, lambda s: "赠礼" in s and "默契等级" in s, timeout=16.0)
    if "赠礼" not in t:
        return done(skipped="profile_not_found")

    # 2) 赠礼 → 确认 → 传送到事务所
    L.click_text("赠礼")
    t = _wait(L, lambda s: "确认" in s and ("返回事务所" in s or "赠送礼物" in s), timeout=5.0)
    if "确认" not in t:
        log("[送礼] 赠礼确认框没出现")
        return done(skipped="confirm_not_found")
    L.click_text("确认")
    t = _wait(L, lambda s: ("互动" in s and "对话" in s and
                           ("脱轨" in s or "召唤马匹" in s or "功能轮盘" in s)),
              timeout=22.0)
    if "互动" not in t or "对话" not in t:
        log("[送礼] 没等到事务所互动提示")
        return done(skipped="office_prompt_not_found")

    # 3) 选「对话」：滚轮下移后 F；若误开互动动作面板则 ESC 重试
    options = False
    for _attempt in range(3):
        t = L.text()
        if "赠送礼物" in t and ("更换访客" in t or "离开" in t):
            options = True
            break
        L.g.move(1150, 420)
        L.scroll(1150, 420, -2)
        time.sleep(0.55)
        L.press("f")
        time.sleep(1.0)
        t = L.text()
        if "互动动作" in t or ("同行" in t and "身体检查" in t):
            log("[送礼] 第一次 F 打开了互动动作，ESC 后重试对话")
            L.press("esc")
            time.sleep(0.85)
            continue
        # 对话开始：点画面中央推进，直到出现选项
        for _ in range(7):
            if "赠送礼物" in t and ("更换访客" in t or "离开" in t):
                options = True
                break
            L.click(780, 484)
            time.sleep(0.95)
            t = L.text()
        if options:
            break
    if not options:
        log("[送礼] 对话/选项未出现")
        _to_world(L, log)
        return done(skipped="talk_options_not_found")

    # 4) F 选「赠送礼物」→ 礼物选择面板
    L.press("f")
    t = _wait(L, lambda s: "请选择要赠送的礼物" in s or "请选择" in s and "礼物" in s,
              timeout=5.0)
    if "请选择" not in t or "礼物" not in t:
        T = _wait(L, lambda s: "赠送礼物" in s and "今日可接受" in s, timeout=2.0)
        if "今日可接受" not in T:
            log("[送礼] 礼物面板没打开")
            _to_world(L, log)
            return done(skipped="gift_panel_not_found")
        t = T

    acc0, left0 = _parse_limits(t)
    out["before"] = acc0
    mtrust = re.search(r"(\d{1,3})\s*/\s*800", t)
    trust0 = int(mtrust.group(1)) if mtrust else None
    log(f"[送礼] 礼物面板：今日该角色可接受 {acc0}/3，今日还可赠送 {left0}，当前默契 {trust0}")
    if acc0 is not None and acc0 <= 0:
        _to_world(L, log)
        return done(skipped="character_daily_limit")
    if left0 is not None and left0 <= 0:
        _to_world(L, log)
        return done(skipped="daily_gift_limit")

    # 5) 逐格预览：选过礼物后不会自动切换，必须用「清空选择」复位后再试下一格
    def clear_selection():
        hits = [h for h in L.texts() if h[0].strip() == "清空选择"]
        if not hits:
            return False
        b = hits[0][2]
        L.click(int(b[0] + b[2] / 2), int(b[1] + b[3] / 2))
        time.sleep(0.65)
        return True

    candidates = []
    for idx, (sx, sy) in enumerate(GIFT_SLOTS):
        if "清空选择" in L.text():
            clear_selection()
        L.click(sx, sy)
        time.sleep(0.75)
        t = L.text()
        name, gain = parse_gift_preview(t, trust0)
        if gain is None:
            continue
        candidates.append((gain, idx, name or "?"))
        log(f"[送礼] 候选 {idx+1}：{name or '?'} +{gain}")
        clear_selection()
    chosen = choose_gift(candidates, mode=mode, preferred=preferred, max_trust=max_trust)
    if chosen is None:
        if mode == "only" and preferred:
            log(f"[送礼] 只送指定礼物「{preferred}」，但礼物面板里没有（或无可用礼物），不送")
        else:
            log("[送礼] 没有找到默契增量≤%d 的可用礼物（或无可用礼物），不送" % max_trust)
        L.press("esc")
        time.sleep(0.8)
        _to_world(L, log)
        return done(skipped="preferred_gift_not_found" if (mode == "only" and preferred) else "no_affordable_gift")
    gain, idx, gift_name = chosen
    prefer_norm = _norm_name(preferred)
    explicit = bool(prefer_norm and mode in ("prefer", "only") and
                    (prefer_norm == _norm_name(gift_name) or prefer_norm in _norm_name(gift_name)))
    if mode in ("prefer", "only") and preferred:
        log(f"[送礼] 偏好 mode={mode} 指定「{preferred}」→ 选中 {gift_name} +{gain}"
            f"{'（指定礼，允许超过默认默契上限）' if explicit and gain > max_trust else ''}")
    # 复位后重新点中 best，并复核增量完全一致才允许赠送
    name2, gain2 = None, None
    for attempt in range(2):
        if "清空选择" in L.text():
            clear_selection()
        L.click(*GIFT_SLOTS[idx])
        time.sleep(0.8)
        t = L.text()
        name2, gain2 = parse_gift_preview(t, trust0)
        name_ok = (not name2) or _norm_name(name2) == _norm_name(gift_name)
        if gain2 == gain and name_ok:
            break
        log(f"[送礼] 选中复核不一致（期望{gift_name}+{gain}，读到{name2}+{gain2}），重试 {attempt+1}")
    if (gain2 != gain or gain2 is None or (not name_ok) or
            (gain2 > max_trust and not explicit)):
        log("[送礼] 礼物选中复核失败，不盲送")
        if "清空选择" in t:
            clear_selection()
        L.press("esc")
        time.sleep(0.8)
        _to_world(L, log)
        return done(ok=False, skipped="preview_verify_failed")
    if name2:
        gift_name = name2
    acc0, left0 = _parse_limits(t)
    out["before"] = acc0
    out["gift"] = gift_name
    out["trust"] = gain
    if probe:
        log(f"[送礼] probe：已选定礼物 {gift_name} +{gain}（当天次数 {acc0}/3），不点赠送，退出")
        L.press("esc")
        time.sleep(0.9)
        _to_world(L, log)
        return done(ok=False, skipped="probe_stop")

    # 6) 点「赠送」，核对次数减少
    hits = [h for h in L.texts() if h[0].strip() == "赠送" and
            h[2][0] > 1100 and h[2][1] > 700]
    if hits:
        hb = hits[-1][2]
        L.click(int(hb[0] + hb[2] / 2), int(hb[1] + hb[3] / 2))
    else:
        L.click(1400, 797)
    log(f"[送礼] 已点赠送：{gift_name}（+{gain}）")
    after = None
    saw_panel_after = False
    end = time.time() + 11.0
    while time.time() < end:
        time.sleep(0.85)
        tt = L.text()
        if "请选择要赠送的礼物" in tt or ("今日可接受" in tt and "赠送" in tt):
            saw_panel_after = True
            a2, l2 = _parse_limits(tt)
            if a2 is not None:
                after = a2
                out["after"] = a2
                if acc0 is None or a2 < acc0:
                    break
        if "赠送礼物" in tt and "今日可接受" in tt and "请选择" in tt:
            saw_panel_after = True

    ok = after is not None and (acc0 is None or after < acc0)
    if not ok and saw_panel_after and after is None:
        log("[送礼] 礼物面板已返回但次数读不到，按保守判失败（不会重试）")
    log(f"[送礼] 结果：{'成功' if ok else '未确认'} 今日可接受 {acc0}→{after}，"
        f"礼物={gift_name} +{gain}，用时 {time.time()-t0:.1f}s")

    # 7) ESC 回世界（面板→世界一步；若误开菜单再关）
    time.sleep(0.5)
    _to_world(L, log)
    return done(ok=ok)
