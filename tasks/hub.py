"""F2「待办事项」总览页的只读/导航辅助。

游戏中按 F2 直接打开「待办事项」页（页签：城中漫游 / 历练 / 希尔伯特旅馆 /
假想实验 / 作战范式），右上角显示当前精力 ``134/240``。本模块只做页签切换、
精力与旅馆周积分读取，以及需要时的关闭，不点任何奖励/购买按钮。
"""
from __future__ import annotations

import re
import time

HUB_TABS = ("城中漫游", "历练", "希尔伯特旅馆", "假想实验", "作战范式")
TAB_NAME_X = {"城中漫游": 281, "历练": 523, "希尔伯特旅馆": 764,
              "假想实验": 1000, "作战范式": 1235}
TAB_Y = 192
TAB_REGION = (150, 150, 1240, 100)
STAMINA_RE = re.compile(r"(\d{1,3})\s*/\s*240")
WEEKLY_RE = re.compile(r"每周积分[^0-9]{0,8}(\d{1,5})\s*/\s*(\d{3,5})")


def _live(g=None, live=None):
    if live is not None:
        return live
    from sc.live import Live
    return Live(game=g) if g is not None else Live()


def is_hub(text: str) -> bool:
    """True on the F2 待办事项 page (any tab)."""
    return "待办事项" in (text or "") and any(t in text for t in HUB_TABS)


def open_hub(L, log=None, tries: int = 4) -> bool:
    log = log or (lambda *a: None)
    for _ in range(tries):
        t = L.text()
        if is_hub(t):
            return True
        L.press("f2")
        time.sleep(1.5)
        t = L.text()
        if is_hub(t):
            return True
        # 可能停在弹窗/结算层，ESC 后再试（不会从 F2 页直接按，页面已排除）
        L.press("esc")
        time.sleep(0.8)
    return is_hub(L.text())


def close_hub(L, log=None) -> bool:
    for _ in range(3):
        t = L.text()
        if not is_hub(t):
            return True
        L.press("esc")
        time.sleep(0.8)
    return not is_hub(L.text())


def click_tab(L, name: str, log=None) -> bool:
    if not is_hub(L.text()):
        if not open_hub(L, log):
            return False
    for _ in range(2):
        if L.click_text(name, region=TAB_REGION):
            time.sleep(1.1)
            return True
        x = TAB_NAME_X.get(name)
        if x is None:
            return False
        L.click(x, TAB_Y)
        time.sleep(1.1)
        if name in L.text():
            return True
    return name in L.text()


def _read_stamina_crop(L):
    try:
        import cv2
        frame = L.frame()
        for (y0, y1, x0, x1, fx) in ((26, 80, 1120, 1380, 3), (20, 90, 1080, 1420, 2)):
            crop = frame[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            for img in (cv2.resize(crop, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC),
                        cv2.cvtColor(cv2.resize(crop, None, fx=fx, fy=fx,
                                                interpolation=cv2.INTER_CUBIC),
                                     cv2.COLOR_BGR2GRAY)):
                for t, _s, _b in L.ocr.read(img, min_score=0.2):
                    m = STAMINA_RE.search(str(t).replace(" ", ""))
                    if m:
                        return int(m.group(1))
    except Exception:
        pass
    return None


def read_stamina(L, leave_open: bool = False, log=None) -> int | None:
    """Read current stamina from the F2 page top-right; restores page state.

    The stamina counter is only shown on some hub tabs (the 历练 tab shows
    ``134/240``), so switch to 历练 before reading.
    """
    opened = False
    if not is_hub(L.text()):
        if not open_hub(L, log):
            return None
        opened = True
    if "培养目标" not in L.text():
        click_tab(L, "历练", log)
        time.sleep(0.8)
    t = L.text().replace(" ", "")
    m = STAMINA_RE.search(t)
    val = int(m.group(1)) if m else _read_stamina_crop(L)
    if val is None:
        time.sleep(0.6)
        m = STAMINA_RE.search(L.text().replace(" ", ""))
        val = int(m.group(1)) if m else None
    if opened and not leave_open:
        close_hub(L)
    return val


def parse_weekly_points(text: str):
    """Parse 每周积分 X/3000 from the hotel tab; also accepts spaced OCR."""
    flat = (text or "").replace(" ", "").replace("\n", "")
    m = WEEKLY_RE.search(flat)
    if m:
        return int(m.group(1)), int(m.group(2))
    # OCR may lose the label but keep "X/3000" after the hotel card title.
    m = re.search(r"(\d{1,5})\s*/\s*3000", flat)
    if m:
        return int(m.group(1)), 3000
    return None, None


def read_hotel_tab(L, log=None) -> dict:
    """Open F2 → 希尔伯特旅馆 tab and read weekly points (leaves the tab open)."""
    out = {"ok": False, "weekly": None, "weekly_max": None, "text": ""}
    if not open_hub(L, log):
        return out
    click_tab(L, "希尔伯特旅馆", log)
    time.sleep(0.5)
    t = L.text()
    weekly, wmax = parse_weekly_points(t)
    if weekly is None:
        time.sleep(1.0)
        t = L.text()
        weekly, wmax = parse_weekly_points(t)
    out.update(ok=weekly is not None, weekly=weekly, weekly_max=wmax, text=t[:600])
    return out
