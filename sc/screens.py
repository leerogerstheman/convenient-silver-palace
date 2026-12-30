"""画面状态识别：world / menu / menu_page2 / agenda / roaming / map / estate / info / loading / unknown。

优先用模板匹配（快，但只对特定窗口布局有效）；
匹配不到时用 OCR 关键字兜底（慢 1~2 秒，但分辨率无关）——实测游戏窗口尺寸
会在运行时变化（2308×1305 ↔ 1922×1087 ↔ 1538×870），UI 不是等比缩放。
"""
from __future__ import annotations

import numpy as np

from .game import Game
from .monthly_card import (looks_like_monthly_card_text,
                           looks_like_monthly_reward_text)

SCREENS = ("menu", "menu_page2", "agenda", "roaming", "world", "loading",
           "map", "estate", "info", "monthly_card", "monthly_reward", "unknown")

GRID_WORDS = ("城中大事", "待办事项", "阶段计划", "银河商港", "能力映现", "线索板")

_last_txt: str = ""


def _ocr_text(frame) -> str:
    global _last_txt
    try:
        from .actions import get_ocr
        from .game_lang import canonicalize_text
        hits = get_ocr().read(frame, min_score=0.5)
        _last_txt = " | ".join(canonicalize_text(h[0]) for h in hits)
    except Exception:
        _last_txt = ""
    return _last_txt


def quick_world(frame) -> bool:
    """Fast language-independent world check from the bottom-right key HUD.

    The full-frame OCR fallback costs 1-3 s; the status poll needs a cheap way
    to recognise the world on localised clients/resolutions where the old
    English-only template crops do not match.  OCRing only this 358x350 crop
    takes ~0.3 s and still canonicalises English labels.
    """
    if frame is None or getattr(frame, "shape", (0, 0))[0] < 500:
        return False
    try:
        h, w = frame.shape[:2]
        x0, y0 = max(0, w - 358), max(0, h - 350)
        crop = frame[y0:y0 + 350, x0:x0 + 358]
        from .actions import get_ocr
        from .game_lang import canonicalize_text
        hits = get_ocr().read(crop, min_score=0.45)
        txt = " ".join(canonicalize_text(h[0]) for h in hits)
        low = txt.lower()
    except Exception:
        return False
    return bool(
        ("召唤马匹" in txt and ("观察" in txt or "功能轮盘" in txt))
        or "功能轮盘" in txt
        or "function wheel" in low
        or ("summon mount" in low and "observe" in low)
        or "call mount" in low
        or ("抓取" in txt and "观察" in txt)
    )


def detect(g: Game, frame: np.ndarray | None = None, ocr_fallback: bool = True,
           focus: bool = True) -> str:
    # focus=False：只读截图，不把游戏窗口拉到前台。GUI 状态轮询必须传 False，
    # 否则每次刷新都会抢焦点（原 bug：每 1.5s 把游戏拉回最前）。
    f = frame if frame is not None else g.frame(focus=focus)
    bank = g.bank
    if bank.find(f, "loading", 0.80):
        return "loading"
    if bank.find(f, "world_minimap", 0.65) or bank.find(f, "world_hud", 0.85):
        return "world"
    if bank.find(f, "menu_city_events", 0.90):
        return "menu"
    if bank.find(f, "menu_page2_tag", 0.85):
        return "menu_page2"
    if bank.find(f, "agenda_title", 0.88):
        return "agenda"
    if bank.find(f, "roaming_header", 0.88):
        return "roaming"
    if not ocr_fallback:
        return "unknown"

    # Cheap localised-client world check (~0.3 s) before the full-frame OCR.
    if quick_world(f):
        return "world"

    txt = _ocr_text(f)
    low = txt.lower()
    # Chinese is canonical; the English fallbacks below cover OCR boxes that
    # did not match the exact dictionary spelling in sc/game_lang.py.
    if (("召唤马匹" in txt and ("观察" in txt or "功能轮盘" in txt)) or "功能轮盘" in txt
            or "function wheel" in low or ("summon mount" in low and "observe" in low)
            or "call mount" in low):
        return "world"
    if ("探索度" in txt or "莫戈街" in txt or "日日大道" in txt
            or "exploration" in low or "mogo street" in low or "riri avenue" in low):
        return "map"
    if sum(1 for w in GRID_WORDS if w in txt) >= 3:
        return "menu"
    if (("计划阶段" in txt and ("古塔" in txt or "福荣区" in txt)) or "城市地产" in txt
            or "phase plan" in low or "city property" in low):
        return "estate"
    if "声望与危情" in txt or "reputation and peril" in low or "reputation & peril" in low:
        return "info"
    # Monthly-card daily-first-login overlay is a two-stage page pair, not the
    # title/world/unknown.  OCR fallback only; template-only polling stays cheap.
    if looks_like_monthly_card_text(txt):
        return "monthly_card"
    if looks_like_monthly_reward_text(txt):
        return "monthly_reward"
    return "unknown"
