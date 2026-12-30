"""Shared login/title screen recognition for launch and session recovery.

The only interactive login steps encoded here are the ones already verified in
``tasks/launch.py`` (see docs/_dev/explore-notes.md and night-2026-12-17.md):

* title screen (``CLICK TO START`` / ``白银之城``): click the central prompt;
* known login page (``登入``/``登录`` button texts plus ``退出``): click the
  exact ``登入``/``登录``/``登入游戏``/``登录游戏``/``进入游戏`` hit.

Credential entry, server selection, CAPTCHA, QR login and any page whose text
is not one of the above are intentionally NOT handled here.  Those screens are
returned as ``manual``/``unknown`` so callers stop without guessing or typing.
The functions are pure (OCR hits in, plain dicts out) and never touch a game
window, the network or stored credentials.
"""
from __future__ import annotations

from .monthly_card import _coerce_hits

WORLD_HINTS = ("召唤马匹", "功能轮盘")
LOGIN_BUTTON_LABELS = ("登入", "登录", "登入游戏", "登录游戏", "进入游戏")

# Authentication/server markers that block even the verified 登入 click: an
# account/password/QR/server form is not the token-backed login page exercised
# by tasks.launch.  They never produce a click target.
HARD_MANUAL_MARKERS = (
    "选择服务器", "服务器列表", "切换账号", "输入账号", "记住密码",
    "账号登录", "扫码登录", "验证码", "短信验证", "实名认证", "密码登录",
)
# Softer fallback markers: only reported as manual when no verified login
# button exists.  ``重新登录`` is deliberately included: a literal relogin
# button has no verified live OCR frame yet, so it is not guessed.
MANUAL_MARKERS = HARD_MANUAL_MARKERS + (
    "用户协议", "同意协议", "重新登录", "重新登入", "登录失效", "会话已过期",
    "账号已过期", "登录过期",
)
# Real manual-click observation 2026-12-30 21:30:54–21:31:12: after the login
# page the client ran "正在检查资源完整性" from 0.46% to 100.00% (13/2803 →
# 2803/2803) for ~10s, then faded through short version/flash frames and
# reached the title page on its own.  Resource integrity checking is therefore
# a transient loading stage, NOT a blocking update prompt.  Only genuine
# update/restart notices remain in UPDATE_MARKERS for manual handling.
UPDATE_MARKERS = ("更新已完成", "重新启动游戏", "正在更新", "更新中")
LOADING_MARKERS = ("加载中", "载入中", "读取中", "正在登录", "登录中", "连接中",
                   "检查资源完整性", "正在检查", "重归白银城", "请稍候")


def _text(hits) -> str:
    return " ".join(str(h.get("text") or "") for h in (hits or ()))


def _as_parsed(hits):
    items = list(hits or ())
    if items and isinstance(items[0], dict) and "norm" in items[0] and "cx" in items[0]:
        return items
    return _coerce_hits(items)


def is_world_text(text: str) -> bool:
    """Same strong world-HUD predicate as the runner's cleanup read."""
    t = str(text or "")
    return (("功能轮盘" in t or "召唤马匹" in t)
            and "会员特权" not in t
            and not ("进度" in t and ("层级" in t or "难度" in t)))


def login_page_action(hits, width: int, height: int,
                      allow_center_fallback: bool = True) -> dict:
    """Return the next title/login click already verified by ``tasks.launch``.

    ``kind`` is ``login``, ``title`` or ``unknown``.  On ``login``,
    ``button_found`` says whether an exact whitelisted label was located;
    ``click`` is absent when no label exists and center fallback is disabled.
    ``allow_center_fallback=True`` preserves the historical launch behaviour.
    """
    width, height = int(width), int(height)
    parsed = _as_parsed(hits)
    if width <= 0 or height <= 0 or not parsed:
        return {"kind": "unknown", "button_found": False, "click": None}
    raw = _text(parsed)
    upper_nospace = raw.upper().replace(" ", "")
    if ("登入" in raw or "登录" in raw) and "退出" in raw and "更新" not in raw:
        hit, label = None, ""
        for it in parsed:
            s2 = str(it["text"]).replace(" ", "")
            if s2 in LOGIN_BUTTON_LABELS:
                hit, label = it, s2
                break
        if hit is not None:
            return {"kind": "login", "label": label, "button_found": True,
                    "click": (int(hit["cx"]), int(hit["cy"]))}
        if allow_center_fallback:
            return {"kind": "login", "label": "", "button_found": False,
                    "click": (width // 2, int(height * 0.6))}
        return {"kind": "login", "label": "", "button_found": False, "click": None}
    # Locate the actual OCR box of the CLICK TO START prompt first.  Live
    # 2026-12-30 frames (1920x1080) put it around x=964,y=763, whereas the
    # historical centre fallback is (960,594).  During the title's shimmer OCR
    # alternates between "CLICKTOSTART" and "LICKTOSTART" (leading C dropped)
    # and may split it into fragments; all non-degenerate forms still contain
    # "KTOSTART" / "TOSTART".  Recognising the prompt itself also keeps the
    # title page identifiable when the logo OCR slips a character.
    prompt = None
    if "更新" not in raw:
        for it in parsed:
            compact = str(it["norm"]).upper()
            if ("KTOSTART" in compact or "TOSTART" in compact
                    or ("CLICK" in compact and "START" in compact)):
                if prompt is None or len(compact) > len(str(prompt["norm"]).upper()):
                    prompt = it
    if "更新" not in raw and (prompt is not None or "CLICK" in upper_nospace
                              or "白银之城" in raw or "白銀之城" in raw):
        if prompt is not None:
            click_pt = (int(prompt["cx"]), int(prompt["cy"]))
            label = "标题画面 CLICK TO START"
        else:
            # Prompt line missed: keep launch's legacy 55%-height centre
            # fallback for synthetic/old frames that only read the logo.
            click_pt = (width // 2, int(height * 0.55))
            label = "标题画面"
        return {"kind": "title", "label": label, "button_found": True,
                "click": click_pt}
    return {"kind": "unknown", "button_found": False, "click": None}


def manual_marker(hits, hard_only: bool = False) -> str | None:
    """First authentication/server/manual marker present, if any."""
    raw = _text(_as_parsed(hits))
    for marker in (HARD_MANUAL_MARKERS if hard_only else MANUAL_MARKERS):
        if marker in raw:
            return marker
    return None


def classify_recovery_screen(hits, width: int, height: int) -> dict:
    """Classify a post-dialog screen for bounded automatic relogin.

    Priority: world HUD > hard authentication/server form > verified login
    page > soft manual marker > title > update > loading > unknown.  Only
    ``login`` with ``button_found`` and ``title`` expose a click.  Manual pages
    never expose a click even if they also contain the game logo.
    """
    parsed = _as_parsed(hits)
    text = _text(parsed)
    if is_world_text(text):
        return {"kind": "world", "text": text, "click": None}
    hard = manual_marker(parsed, hard_only=True)
    if hard:
        return {"kind": "manual", "reason": hard, "text": text, "click": None}
    action = login_page_action(parsed, width, height, allow_center_fallback=False)
    if action["kind"] == "login":
        action = dict(action)
        action["text"] = text
        return action
    marker = manual_marker(parsed)
    if marker:
        return {"kind": "manual", "reason": marker, "text": text, "click": None}
    if action["kind"] == "title":
        action = dict(action)
        action["text"] = text
        return action
    for marker in UPDATE_MARKERS:
        if marker in text:
            return {"kind": "update", "reason": marker, "text": text, "click": None}
    for marker in LOADING_MARKERS:
        if marker in text:
            return {"kind": "transition", "reason": marker, "text": text, "click": None}
    return {"kind": "unknown", "text": text, "click": None}
