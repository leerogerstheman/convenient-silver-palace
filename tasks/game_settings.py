"""游戏「设置 → 战斗」自检 / 开启：简化模式 + 五项辅助。

导航（本机 1.0.1.11 实测，1538x870 基准帧）：
  ESC 菜单 → 齿轮图标 (1254,264) → 设置页 → 按 E 切到第 7 个页签「战斗」
  → 逐项 OCR：操作模式（经典模式/简化模式）、辅助化解、进攻辅助、
     自动释放处决、自动释放大招、自动释放切人（开/关，最后一项在下面需滚动）
修改（enable=True）：
  * 操作模式不是简化模式 → 点该行 → 在下拉里点「简化模式」
  * 五项辅助是「关」→ 点该行开关
  * 修改后逐项复核；任何一项未能确认 → ok=False（调用方不应假定是简化模式）
安全：
  * 检测到战斗 HUD（计时 02:xx.xx / 击败所有敌人）时拒绝操作，不按 ESC
  * 不会按「取消/购买」等，只做上面的设置切换
"""
from __future__ import annotations

import re
import time

ASSIST_LABELS = ("辅助化解", "进攻辅助", "自动释放处决", "自动释放大招", "自动释放切人")
WORLD_WORDS = ("召唤马匹", "功能轮盘")
MENU_WORDS = ("破幕", "待办事项")
TIMER_RE = re.compile(r"\d{1,2}[:：]\d{2}\.\d{2}")
GEAR = (1254, 264)
_CACHE: dict = {"ts": 0.0, "res": None}


# ---------------------------------------------------------------- 纯函数（可离线测）
def _norm(s: str) -> str:
    return " ".join(str(s).replace(" ", "").split())


def _box_center(box) -> tuple[int, int]:
    x, y, w, h = box
    return int(x + w // 2), int(y + h // 2)


def row_value(entries, label: str):
    """从 OCR 结果 [(text, score, (x,y,w,h)), …] 取某行右侧的值。

    返回 (value, center)。value ∈ {'开','关','经典模式','简化模式', None}。
    """
    ly = None
    want = _norm(label)
    # 先找“整行标签”（文本恰好等于标签）；说明文字里也会出现“操作模式”等词，
    # 不能拿那条长说明的 y 当行坐标（实机踩过：description x=507,y=201 抢先命中）。
    for item in entries:
        t, box = item[0], item[-1]
        if _norm(t) == want:
            ly = box[1]
            break
    if ly is None:
        for item in entries:
            t, box = item[0], item[-1]
            if label in t.replace(" ", "") and box[0] < 400:
                ly = box[1]
                break
    if ly is None:
        return None, None
    cands = []
    for item in entries:
        t, box = item[0], item[-1]
        if box[0] > 1150 and abs(box[1] - ly) < 45:
            cands.append((t.replace(" ", ""), box))
    # 同一列相邻行的 y 也会落在 45px 容差里：先按与本行 label 的垂直距离排序
    cands.sort(key=lambda tb: (abs(tb[1][1] - ly), tb[1][0]))
    for tt, box in cands:
        if tt in ("开", "关"):
            return tt, _box_center(box)
        if "简化模式" in tt:
            return "简化模式", _box_center(box)
        if "经典模式" in tt:
            return "经典模式", _box_center(box)
    return None, None


def looks_combat(text: str) -> bool:
    t = text or ""
    return bool(TIMER_RE.search(t)) or "击败所有敌人" in t or "闪避Shift" in t


def is_world(text: str) -> bool:
    t = text or ""
    return any(w in t for w in WORLD_WORDS)


def is_menu(text: str) -> bool:
    t = text or ""
    return all(w in t for w in MENU_WORDS)


def settings_from_text(text: str) -> dict:
    """仅用于离线/日志：从整段文本粗略给状态（不用于决策）。"""
    t = (text or "").replace(" ", "")
    mode = "简化模式" if "简化模式" in t and "操作模式" in t else (
        "经典模式" if "经典模式" in t and "操作模式" in t else None)
    assists = {}
    for lab in ASSIST_LABELS:
        i = t.find(lab)
        if i < 0:
            assists[lab] = None
            continue
        tail = t[i + len(lab):]
        if tail.startswith("开") or tail.startswith("B开"):
            assists[lab] = "开"
        elif tail.startswith("关") or tail.startswith("B关"):
            assists[lab] = "关"
        else:
            assists[lab] = None
    return {"mode": mode, "assists": assists}


# ---------------------------------------------------------------- 操作实现
class _Ctx:
    def __init__(self, L, log):
        self.L = L
        self.log = log
        self.changed: list[str] = []

    def text(self) -> str:
        return self.L.text()

    def entries(self, min_score: float = 0.3):
        img = self.L.frame()
        return self.L.texts(img, min_score=min_score)

    def rows(self, min_score: float = 0.3):
        ents = self.entries(min_score)
        vals = {lab: row_value(ents, lab) for lab in ("操作模式",) + ASSIST_LABELS}
        return vals, ents

    def wait_rows(self, timeout: float = 5.0, need=("操作模式", "辅助化解")):
        end = time.time() + timeout
        vals, ents = {}, []
        while True:
            vals, ents = self.rows()
            if all(vals.get(k, (None, None))[0] is not None for k in need):
                return vals, ents
            if time.time() >= end:
                return vals, ents
            time.sleep(0.5)

    def click_center(self, c) -> None:
        self.L.click(c[0], c[1])
        time.sleep(0.5)

    # ---- 导航
    def _in_settings(self, t: str) -> bool:
        return "设置" in t and ("图像" in t or "操作模式" in t or "战斗" in t or "基础" in t)

    def _find_combat_tab(self) -> bool:
        for _ in range(10):
            t = self.text()
            if "操作模式" in t and "辅助化解" in t:
                return True
            self.L.press("e")
            time.sleep(1.25)
        t = self.text()
        return "操作模式" in t and "辅助化解" in t

    def open_battle_settings(self) -> tuple[bool, str]:
        try:
            self.L.g.focus()
        except Exception:
            pass
        for _ in range(8):
            t = self.text()
            if looks_combat(t):
                self.log("检测到战斗画面，拒绝打开设置")
                return False, "in_combat"
            if "操作模式" in t and "辅助化解" in t:
                return True, ""
            if self._in_settings(t):
                if self._find_combat_tab():
                    return True, ""
                return False, "combat_tab_not_found"
            if is_menu(t):
                self.log("打开 设置（齿轮）")
                self.click_center(GEAR)
                for _ in range(8):
                    time.sleep(1.0)
                    t2 = self.text()
                    if self._in_settings(t2) or ("操作模式" in t2 and "辅助化解" in t2):
                        break
                continue
            # 世界/其他页面：ESC 回菜单或上一层
            self.L.press("esc")
            time.sleep(1.2)
        return False, "settings_not_reached"

    def leave_settings(self) -> bool:
        """设置页 → (菜单) → 世界。无法确认画面时不盲按 ESC。"""
        for _ in range(4):
            t = self.text()
            if is_world(t):
                return True
            if self._in_settings(t) or "操作模式" in t or ("设置" in t and "战斗" in t) or is_menu(t):
                self.L.press("esc")
                time.sleep(1.15)
                continue
            return False
        return is_world(self.text())

    # ---- 状态
    def state(self) -> dict:
        """滚动检查：前四项在顶部，自动释放切人需下滚。返回 {mode, assists:{...}}。"""
        self.L.scroll(768, 500, 3)
        time.sleep(0.9)
        vals, _ = self.wait_rows(timeout=4.0)
        mode = vals.get("操作模式", (None, None))[0]
        assists = {lab: vals.get(lab, (None, None))[0] for lab in ASSIST_LABELS[:4]}
        last = None
        for _ in range(5):
            v, _c = vals.get("自动释放切人", (None, None))
            if v in ("开", "关"):
                last = v
                break
            self.L.scroll(768, 500, -2)
            time.sleep(1.1)
            vals, _ = self.rows()
        assists["自动释放切人"] = last
        return {"mode": mode, "assists": assists}

    # ---- 修改
    def set_mode_simplified(self) -> bool:
        # state() 为了看最后一项会滚到下方：操作模式在顶部，先滚回去
        self.L.scroll(768, 500, 3)
        time.sleep(0.9)
        vals, ents = self.wait_rows(timeout=4.0, need=("操作模式",))
        cur, c = vals.get("操作模式", (None, None))
        if cur == "简化模式":
            return True
        if c is None:
            self.log("操作模式 行没读到")
            return False
        self.log(f"操作模式当前「{cur}」→ 打开下拉选简化模式")
        self.click_center(c)
        time.sleep(1.0)
        ents = self.entries()
        hit = None
        # 下拉项通常与当前值同列（x > 1100）；仍保留全屏兜底
        for prefer_col in (True, False):
            for item in ents:
                t, box = item[0], item[-1]
                tt = t.replace(" ", "")
                if "简化" not in tt or "模式" not in tt:
                    continue
                if prefer_col and box[0] <= 1100:
                    continue
                if not prefer_col and box[0] > 1100:
                    continue
                hit = _box_center(box)
                break
            if hit:
                break
        if not hit:
            self.log("下拉里没找到「简化模式」；当前文本：" + " ".join(x[0] for x in ents)[:120])
            self.L.press("esc")
            time.sleep(0.8)
            return False
        self.log(f"点击下拉「简化模式」@ {hit}")
        self.click_center(hit)
        for _ in range(4):
            time.sleep(0.9)
            vals, _ = self.rows()
            if vals.get("操作模式", (None, None))[0] == "简化模式":
                self.changed.append("操作模式→简化模式")
                return True
        self.log("选完后复核操作模式仍不是简化模式")
        return False

    def turn_on(self, label: str) -> bool:
        for _attempt in range(2):
            vals, _ = self.wait_rows(timeout=3.0, need=(label,))
            cur, c = vals.get(label, (None, None))
            if cur == "开":
                return True
            if cur != "关" or c is None:
                time.sleep(0.6)
                continue
            self.log(f"{label} 当前「关」→ 点击开启")
            self.click_center(c)
            time.sleep(0.8)
        vals, _ = self.wait_rows(timeout=3.0, need=(label,))
        cur = vals.get(label, (None, None))[0]
        if cur == "开":
            self.changed.append(label)
            return True
        self.log(f"{label} 未能确认开启（最后读到 {cur!r}）")
        return False


def _summary(state: dict) -> str:
    a = state.get("assists") or {}
    on = sum(1 for k in ASSIST_LABELS if a.get(k) == "开")
    return f"{state.get('mode') or '未读到'} · 辅助 {on}/5"


def ensure_simple_mode(live=None, g=None, enable: bool = True, log=print,
                       force: bool = False, cache_seconds: float = 180.0) -> dict:
    """检查（enable=False）或检查并开启（enable=True）简化模式 + 五项辅助。

    返回 dict: {ok, mode, assists, changed, error, cached, summary}
    ok = 复核时 操作模式=简化模式 且 五项辅助=开。
    """
    global _CACHE
    now = time.time()
    if (not force and cache_seconds and _CACHE["res"] and _CACHE["res"].get("ok")
            and now - _CACHE["ts"] < cache_seconds):
        res = dict(_CACHE["res"])
        res["cached"] = True
        return res

    def _log(*a):
        try:
            log(" ".join(str(x) for x in a))
        except Exception:
            pass

    from sc.live import Live
    L = live if live is not None else Live(game=g)
    ctx = _Ctx(L, _log)
    out = {"ok": False, "mode": None, "assists": {}, "changed": [],
           "error": "", "cached": False, "summary": ""}
    opened, err = ctx.open_battle_settings()
    if not opened:
        if err != "in_combat":
            try:
                ctx.leave_settings()
            except Exception:
                pass
        out["error"] = err
        out["summary"] = "未能打开/确认战斗设置" + (f"（{err}）" if err else "")
        _log("简化模式自检失败：" + out["summary"])
        return out
    try:
        state = ctx.state()
        _log("当前战斗设置：" + _summary(state))
        if enable:
            if state.get("mode") != "简化模式":
                ctx.set_mode_simplified()
            # 先滚到顶（state/修改后位置可能在下方）
            L.scroll(768, 500, 3)
            time.sleep(0.8)
            for lab in ASSIST_LABELS[:4]:
                ctx.turn_on(lab)
            # 滚到 自动释放切人
            for _ in range(5):
                vals, _ = ctx.rows()
                v = vals.get("自动释放切人", (None, None))[0]
                if v in ("开", "关"):
                    break
                L.scroll(768, 500, -2)
                time.sleep(1.1)
            ctx.turn_on("自动释放切人")
            final = ctx.state()
        else:
            final = state
        mode = final.get("mode")
        assists = final.get("assists") or {}
        ok = mode == "简化模式" and all(assists.get(k) == "开" for k in ASSIST_LABELS)
        out.update({"ok": ok, "mode": mode, "assists": assists,
                    "changed": list(ctx.changed),
                    "error": "" if ok else "not_all_enabled",
                    "summary": _summary(final)})
        if ctx.changed:
            _log("已修改：" + "、".join(ctx.changed))
        _log(("复核通过：" if ok else "复核未通过：") + out["summary"])
    except Exception as e:  # noqa: BLE001
        out["error"] = f"exception:{e}"
        out["summary"] = f"自检异常：{e}"
        _log(out["summary"])
    finally:
        try:
            ctx.leave_settings()
        except Exception:
            pass
    if out["ok"]:
        _CACHE = {"ts": time.time(), "res": dict(out)}
    return out
