"""Runtime overlay guard for long hotel / combat automation.

The monthly-card daily notice and transient network-error dialogs can appear on
top of ANY hotel or battle screen (lobby, loading, corridor, combat, card pick,
settlement, ...).  This module keeps all overlay handling in one conservative
place so those task loops share the same recognisers, click budgets and
diagnostics.

Design rules
------------
* Monthly card: reuse ``sc.monthly_card`` detectors / ``MonthlyCardFlow``.
  Stage 1 (legend) and stage 2 (reward) each have their own cooldown and click
  budget.  Nothing is clicked when neither recogniser is confident.
* Network: semantic OCR lines with an explicit central-modal geometry.  A safe
  button is clicked only when its exact (punctuation-normalised) text is in a
  small whitelist AND it sits in the lower-central dialog band below the
  message.  Weak evidence needs two independent lines plus a safe button.
  Unknown screens are never clicked; after the bounded recovery window the
  guard raises a ``network_*`` abort leaving the game untouched.
* Both handlers release held attack input before their first click.
* ``GuardedLive`` is a thin proxy around ``sc.live.Live``; ``AutoFight`` feeds
  the same guard from its own frame/OCR path.
"""
from __future__ import annotations

import re
import time

from .monthly_card import (
    MonthlyCardFlow,
    _coerce_hits,
    detect_monthly_card,
    detect_monthly_reward,
    normalize_ocr_text,
)
from . import relogin as _relogin


class GuardAbort(RuntimeError):
    """Structured abort raised when an overlay cannot be resolved safely."""

    code = "overlay_abort"

    def __init__(self, code: str | None = None, detail: str = "", **info):
        if code:
            self.code = str(code)
        self.detail = str(detail or self.code)
        self.info = dict(info)
        super().__init__(f"{self.code}: {self.detail}")


class MonthlyUnresolved(GuardAbort):
    code = "monthly_card_unresolved"


class NetworkUnavailable(GuardAbort):
    code = "network_unavailable"


class NetworkSessionLost(GuardAbort):
    code = "network_relogin_required"


class NetworkReloginRecovered(GuardAbort):
    """Error-80 dialog handled AND the game was confirmed back in the world.

    This still unwinds the interrupted task: a logout destroys its in-flight
    context (hotel room / training run / combat), so continuing old state would
    be unsafe.  The runner reports it as a structured network abort.
    """
    code = "network_relogin_recovered"


class NetworkDisconnectUnconfirmed(NetworkUnavailable):
    """Error-80 family recognised, but evidence was partial/low confidence."""
    code = "network_disconnect_unconfirmed"


class NetworkPromptUnconfirmed(NetworkUnavailable):
    """One 确认 was sent for this sighting but the dialog never went away."""
    code = "network_prompt_unconfirmed"


class NetworkTransitionTimeout(NetworkUnavailable):
    """Dialog went away but no verified login/title page appeared in time."""
    code = "network_transition_timeout"


class NetworkReloginTimeout(NetworkSessionLost):
    """Reached a verified login flow but did not reach the world in budget."""
    code = "network_relogin_timeout"


class NetworkRepeatedDisconnect(NetworkUnavailable):
    """Error-80 prompt kept returning beyond the bounded confirm budget."""
    code = "network_repeated_disconnect"


# ------------------------------------------------------------------ network OCR
_NET_MIN_SCORE = 0.45
# Evidence (title / message) lives in the central UI, never in bottom battle
# hints or side panels.  Buttons live in the lower-central dialog band.
_EVIDENCE_ZONE = (0.08, 0.92, 0.05, 0.80)
_BUTTON_ZONE = (0.18, 0.82, 0.42, 0.93)

# Exact, punctuation-normalised whitelist.  Never include 取消/退出/返回/关闭/
# 登录/购买/充值/切换账号 etc.  Priority: explicit reconnect first, then retry,
# then neutral acknowledgement.
_BUTTON_PRIORITY = {
    "重新连接": 1, "重新连线": 1, "重新链接": 1, "重连": 1, "reconnect": 1,
    "重试": 2, "再试一次": 2, "重新尝试": 2, "再次尝试": 2, "retry": 2,
    "确定": 3, "确认": 3, "知道了": 3, "ok": 3, "confirm": 3,
}

_NET_SUBJECT = ("网络", "联网", "连线", "连接", "服务器", "伺服器", "network",
                "server", "connection", "internet", "联网")
_NET_PROBLEM = ("断开", "中断", "断线", "断网", "掉线", "失败", "超时", "异常",
                "错误", "出错", "不稳定", "不可用", "无响应", "未响应", "丢失",
                "无法", "不能", "重试", "重连", "重新连接", "关闭", "重置",
                "拒绝", "繁忙", "爆满", "维护", "有问题", "timeout", "failed",
                "error", "disconnect", "lost", "retry", "reconnect", "unreachable",
                "unstable", "offline")

_STRONG_DIAG = [re.compile(p) for p in (
    r"网络(?:连接|连线)?(?:已|被|出现)?(?:断开|断线|中断|异常|错误|出错|超时|失败|不稳定|不可用|无响应|无反应|未响应|未连接|受限|丢失|阻塞|延迟过高|有问题)",
    r"断网|断线|掉线|脱线",
    r"(?:连接|连线)(?:服务器)?(?:已|被)?(?:断开|中断|失败|超时|异常|出错|错误|丢失|关闭|重置|拒绝|不稳定|无响应|未响应|不可用)",
    r"(?:无法|不能|未能|难以)(?:连接|连线|联网)?(?:到)?(?:服务器|伺服器|网络|游戏服务器)",
    r"(?:服务器|伺服器)(?:连接|连线)?(?:已|被)?(?:断开|中断|失败|超时|异常|出错|错误|无响应|未响应|不可用|丢失|关闭|重置|拒绝|繁忙|爆满|维护中|正在维护)",
    r"(?:与|和)(?:服务器|伺服器)(?:的)?(?:连接|连线)?(?:断开|中断|丢失|已断开|已中断|失去)",
    r"(?:失去|丢失)(?:与)?(?:服务器|伺服器)?(?:的)?(?:连接|连线)",
    r"(?:请|建议)?(?:检查|确认|检测)(?:你的)?(?:网络|联网|网络连接|网络设置|连接|wifi|wi-fi)",
    r"(?:网络|联网)(?:环境|质量)(?:异常|不稳定|较差|不佳)",
    r"network(?:connection)?(?:error|disconnect(?:ed|ion)?|lost|unreachable|unstable|timeout|timedout|failure|failed)",
    r"disconnected|connectionlost|connectionfailed|connectiontimedout|connectiontimeout|networkerror|serverunreachable|unabletoconnect",
    r"(?:正在|自动|尝试|开始)?(?:重新)?(?:连接|重连|连线)(?:服务器)?(?:中|请稍候|请稍等|\.\.\.|…)|(?:正在|自动)(?:重新)?(?:连接|重连|连线)(?:服务器)?|(?:正在|自动)重连|reconnecting",
)]


def _button_priority(norm: str) -> int | None:
    return _BUTTON_PRIORITY.get((norm or "").lower())


def _has_any(norm: str, words) -> bool:
    return any(w in norm for w in words)


# --------------------------------------------------- error-80 disconnect family
# Live evidence 2026-12-30 (game_network_error_80.png, 1550x902 game frame):
#   title  提示                              at (0.478, 0.438)
#   body   网络波动，连接已断开，请重新登录      at (0.705, 0.636)
#   code   错误码：80                         at (0.705, 0.664)
#   button 确认                               at (0.705, 0.860)
# The modal is right of centre.  The detector requires every semantic piece
# (title + all three message clauses + exact code 80 + exact button 确认) in
# conservative central zones with relational geometry, not a bitmap.  A
# partial/low-confidence/other-code hit is reported as ``session_lost_uncertain``
# with NO click target so the guard can stop loudly instead of guessing.
_SESSION_LOST_MIN_SCORE = 0.80
_SL_TITLE_ZONE = (0.18, 0.82, 0.16, 0.62)
_SL_MESSAGE_ZONE = (0.20, 0.95, 0.28, 0.84)
_SL_CODE_ZONE = (0.20, 0.95, 0.40, 0.88)
_SL_BUTTON_ZONE = (0.28, 0.90, 0.60, 0.95)
_SL_BUTTON_TEXT = "确认"
_SESSION_WAVE = "网络波动"
_DISCONNECT_RE = re.compile(r"连接(?:已|已经)?断开")
_RELOGIN_RE = re.compile(r"(?:请)?重新登[录陆入]")
_ERROR_CODE_RE = re.compile(r"错误码(\d+)")


def _frac(item, width, height):
    return item["cx"] / float(width), item["cy"] / float(height)


def _in_frac(item, zone, width, height) -> bool:
    x0, x1, y0, y1 = zone
    fx, fy = _frac(item, width, height)
    return x0 <= fx <= x1 and y0 <= fy <= y1


def _union_box(items):
    xs = [it["box"][0] for it in items]
    ys = [it["box"][1] for it in items]
    x2 = max(it["box"][0] + it["box"][2] for it in items)
    y2 = max(it["box"][1] + it["box"][3] for it in items)
    return (min(xs), min(ys), x2 - min(xs), y2 - min(ys))


def assess_session_lost_dialog(hits, width: int, height: int,
                               min_score: float = _SESSION_LOST_MIN_SCORE) -> dict:
    """Classify the error-80 "network fluctuation / reconnect" modal.

    Returns ``{"status": "none"}`` when the screen is not this dialog family,
    ``{"status": "target", ...}`` with the exact safe click when every piece is
    present and confident, or ``{"status": "uncertain", "reason": ...}`` with
    no click target.  Pure function over OCR hits with boxes.
    """
    width, height = int(width), int(height)
    if width <= 0 or height <= 0:
        return {"status": "none"}
    parsed = _coerce_hits(hits)
    if not parsed:
        return {"status": "none"}

    central = sorted((it for it in parsed if _in_frac(it, _EVIDENCE_ZONE, width, height)),
                     key=lambda it: (it["cy"], it["cx"]))
    central_join = "".join(it["norm"] for it in central)
    code_any = _ERROR_CODE_RE.search(central_join)
    relogin_any = bool(_RELOGIN_RE.search(central_join))
    disconnect_any = bool(_DISCONNECT_RE.search(central_join))
    family = (_SESSION_WAVE in central_join
              or (disconnect_any and relogin_any)
              or bool(code_any and code_any.group(1) == "80"
                      and (disconnect_any or relogin_any)))
    if not family:
        return {"status": "none"}

    # --- title / message / code / button evidence (exact semantics).
    title_hits = [it for it in parsed if it["norm"] == "提示"
                  and _in_frac(it, _SL_TITLE_ZONE, width, height)]
    title = max(title_hits, key=lambda it: it["score"]) if title_hits else None

    clause_hits = []
    for it in parsed:
        norm = it["norm"]
        if norm == "提示" or _ERROR_CODE_RE.search(norm):
            continue
        if not any((_SESSION_WAVE in norm, _DISCONNECT_RE.search(norm),
                    _RELOGIN_RE.search(norm))):
            continue
        if not _in_frac(it, _SL_MESSAGE_ZONE, width, height):
            continue
        if norm == _SL_BUTTON_TEXT:
            continue
        clause_hits.append(it)
    clause_hits.sort(key=lambda it: (it["cy"], it["cx"]))
    msg_join = "".join(it["norm"] for it in clause_hits)
    have_wave = _SESSION_WAVE in msg_join
    have_disconnect = bool(_DISCONNECT_RE.search(msg_join))
    have_relogin = bool(_RELOGIN_RE.search(msg_join))
    msg_ok = have_wave and have_disconnect and have_relogin
    msg_box = _union_box(clause_hits) if clause_hits else None
    msg_cx = (msg_box[0] + msg_box[2] / 2.0) if msg_box else None
    msg_cy = (msg_box[1] + msg_box[3] / 2.0) if msg_box else None
    observed_msg = " | ".join(it["text"] for it in clause_hits)

    code_hits = [it for it in parsed if _ERROR_CODE_RE.search(it["norm"])
                 and _in_frac(it, _SL_CODE_ZONE, width, height)]
    code_hit = max(code_hits, key=lambda it: it["score"]) if code_hits else None
    code_num = None
    if code_hit is not None:
        m = _ERROR_CODE_RE.search(code_hit["norm"])
        code_num = int(m.group(1)) if m else None

    confirm_hits = [it for it in parsed if it["norm"] == _SL_BUTTON_TEXT]
    confirm_zone = [it for it in confirm_hits
                    if _in_frac(it, _SL_BUTTON_ZONE, width, height)]

    # Observed text for logs (even when incomplete).
    observed_all = " | ".join(it["text"] for it in central)[:180]
    result = {
        "kind": "session_lost_uncertain",
        "status": "uncertain",
        "evidence": "session_lost_uncertain",
        "message": observed_msg or observed_all,
        "box": msg_box,
        "button": None,
        "click": None,
        "button_box": None,
        "error_code": code_num,
        "title": title["text"] if title is not None else None,
        "confidence": 0.0,
        "observed_text": observed_all,
    }

    def uncertain(reason: str, detail: str, **extra):
        out = dict(result)
        out["reason"] = reason
        out["detail"] = detail
        out.update(extra)
        return out

    # A different explicit code is never this error-80 strategy.
    if code_num is not None and code_num != 80:
        return uncertain("other_error_code",
                         f"识别到错误码 {code_num}，不是错误码 80；不自动点击")
    if title is None:
        return uncertain("missing_title",
                         "未识别到位于弹窗上方的标题「提示」")
    if not clause_hits:
        return uncertain("missing_message",
                         "未识别到位于中央正文区的断线说明")
    missing = []
    if not have_wave:
        missing.append("网络波动")
    if not have_disconnect:
        missing.append("连接已断开")
    if not have_relogin:
        missing.append("请重新登录")
    if missing:
        return uncertain("missing_message_clause",
                         "正文缺少关键子句：" + "、".join(missing))
    if code_hit is None:
        return uncertain("missing_error_code", "未识别到位于正文下方的「错误码：80」")
    if code_num != 80:
        return uncertain("other_error_code",
                         f"错误码无法确认为 80（读到 {code_num}）；不自动点击")
    if not confirm_hits:
        others = [it["text"] for it in parsed
                  if it["norm"] in _BUTTON_PRIORITY and _in_frac(it, _SL_BUTTON_ZONE, width, height)]
        detail = ("未识别到精确的「确认」按钮"
                  + (f"（只看到 {'、'.join(others[:4])}，不在本策略白名单）" if others else ""))
        return uncertain("missing_confirm_button", detail)
    if not confirm_zone:
        return uncertain("button_geometry", "「确认」不在弹窗下方中央按钮区")

    # Relational geometry: title above message, code under body, button lower
    # in the same modal column.  Thresholds fit both the raw 1550x902 frame and
    # Live's normalised 1538x870 frame (and the checked-in centre crop).
    if not (title["cy"] < msg_cy - 0.04 * height):
        return uncertain("title_geometry", "标题「提示」不在正文上方")
    if not (msg_cy + 0.01 * height <= code_hit["cy"] <= msg_cy + 0.12 * height):
        return uncertain("code_geometry", "错误码不在正文正下方")
    valid_buttons = []
    for it in confirm_zone:
        if it["cy"] <= code_hit["cy"] + 0.10 * height:
            continue
        if abs(it["cx"] - msg_cx) > 0.10 * width:
            continue
        if abs(it["cx"] - code_hit["cx"]) > 0.10 * width:
            continue
        valid_buttons.append(it)
    if not valid_buttons:
        return uncertain("button_geometry",
                         "「确认」未位于错误码下方并与弹窗正文列对齐")
    if len(valid_buttons) > 1:
        return uncertain("ambiguous_button", "存在多个可能的目标「确认」按钮，拒绝猜测")

    # Confidence gate applies to every piece actually used for the click.
    lows = []
    for label, it in [("标题", title), ("正文", clause_hits[0] if len(clause_hits) == 1 else None),
                      ("错误码", code_hit), ("确认按钮", valid_buttons[0])]:
        if it is not None and it["score"] + 1e-9 < min_score:
            lows.append(f"{label}={it['score']:.2f}")
    low_clause = [it for it in clause_hits if it["score"] + 1e-9 < min_score]
    if low_clause and not any(x.startswith("正文=") for x in lows):
        lows.append("正文=" + ",".join(f"{it['score']:.2f}" for it in low_clause))
    if lows:
        return uncertain("low_confidence",
                         f"OCR 置信度低于 {min_score:.2f}：" + "；".join(lows),
                         confidence=min(it["score"] for it in [title, code_hit, valid_buttons[0]] + clause_hits))
    button = valid_buttons[0]
    confidence = min(it["score"] for it in [title, code_hit, button] + clause_hits)
    return {
        "kind": "session_lost_error80",
        "status": "target",
        "evidence": "session_lost_error80",
        "message": observed_msg,
        "box": msg_box,
        "title": title["text"],
        "title_box": title["box"],
        "body": observed_msg,
        "error_code": 80,
        "code_text": code_hit["text"],
        "code_box": code_hit["box"],
        "button": button["text"],
        "click": (int(button["cx"]), int(button["cy"])),
        "button_box": button["box"],
        "confidence": round(float(confidence), 4),
        "reason": "",
    }


def match_network_dialog(hits, width: int, height: int,
                         min_score: float = _NET_MIN_SCORE) -> dict | None:
    """Recognise an explicit network-error modal from OCR hits with boxes.

    Returns a plain dict with evidence / safe button click, or ``None``.
    Pure function (unit-testable without any Live/game).
    """
    width, height = int(width), int(height)
    if width <= 0 or height <= 0:
        return None
    parsed = _coerce_hits(hits)
    if not parsed:
        return None

    # The error-80 session-expired modal has its own strict recogniser and
    # bounded relogin strategy.  Target returns its verified click; uncertain
    # returns a no-click verdict so the generic whitelist can never bypass the
    # stricter confidence / code / geometry checks.
    verdict = assess_session_lost_dialog(hits, width, height)
    if verdict.get("status") == "target":
        return verdict
    if verdict.get("status") == "uncertain":
        return verdict

    def in_zone(item, zone):
        x0, x1, y0, y1 = zone
        return (x0 * width <= item["cx"] <= x1 * width
                and y0 * height <= item["cy"] <= y1 * height)

    # Safe buttons in the lower-central dialog band.
    buttons = []
    for it in parsed:
        if it["score"] + 1e-9 < min_score:
            continue
        prio = _button_priority(it["norm"])
        if prio is None or not in_zone(it, _BUTTON_ZONE):
            continue
        buttons.append((prio, it))

    def is_button_text(it):
        return (_button_priority(it["norm"]) is not None
                and in_zone(it, _BUTTON_ZONE))

    anchors = []
    weak = []
    for it in parsed:
        if it["score"] + 1e-9 < min_score:
            continue
        if not in_zone(it, _EVIDENCE_ZONE):
            continue
        if is_button_text(it):
            continue
        low = it["norm"].lower()
        if any(rx.search(low) for rx in _STRONG_DIAG):
            anchors.append(it)
        elif _has_any(low, _NET_SUBJECT) or _has_any(low, _NET_PROBLEM):
            weak.append(it)

    anchor = None
    evidence_kind = ""
    if anchors:
        # Prefer the longest explicit diagnostic line (message over short title).
        anchor = max(anchors, key=lambda it: (len(it["norm"]), it["score"]))
        evidence_kind = "explicit_message"
    elif len(weak) >= 2:
        joined = [it["norm"].lower() for it in weak]
        has_subject = any(_has_any(s, _NET_SUBJECT) for s in joined)
        has_problem = any(_has_any(s, _NET_PROBLEM) for s in joined)
        # Context corroboration: two distinct central lines, one naming the
        # network/server and another a failure/retry, plus a safe dialog button.
        if has_subject and has_problem and buttons:
            anchor = max(weak, key=lambda it: (len(it["norm"]), it["score"]))
            evidence_kind = "two_line_with_button"
    if anchor is None:
        return None

    # Button must be visibly below the evidence line inside the dialog.
    below = [(prio, it) for prio, it in buttons if it["cy"] > anchor["cy"] + 2]
    below.sort(key=lambda pair: (pair[0], -pair[1]["score"], pair[1]["cy"]))
    chosen = below[0][1] if below else None
    # A lone weak evidence line is never enough even if it is in the centre.
    if evidence_kind == "explicit_message":
        # Single explicit phrase: accept if it is compound (all our patterns
        # are) and optionally reinforced; a whitelisted button text alone was
        # already excluded above.
        pass
    return {
        "message": anchor["text"],
        "evidence": evidence_kind,
        "box": anchor["box"],
        "button": chosen["text"] if chosen is not None else None,
        "click": (int(chosen["cx"]), int(chosen["cy"])) if chosen is not None else None,
        "button_box": chosen["box"] if chosen is not None else None,
    }


def detect_network_dialog(frame, hits=None, min_score: float = _NET_MIN_SCORE) -> dict | None:
    """Frame adapter: geometry comes from the frame, OCR hits are supplied."""
    try:
        height, width = int(frame.shape[0]), int(frame.shape[1])
    except Exception:
        return None
    if hits is None:
        return None
    try:
        return match_network_dialog(list(hits), width, height, min_score=min_score)
    except Exception:
        return None


_LOGIN_MARKERS = ("开始游戏", "点击进入", "进入游戏", "选择服务器", "服务器列表",
                  "账号登录", "登录游戏", "扫码登录", "用户协议", "同意协议",
                  "正在登录", "登录中", "重新登录", "会话已过期", "登录失效",
                  "退出游戏", "切换账号", "记住密码", "输入账号", "公告")
_HOTEL_MARKERS = ("会员特权", "每周报酬", "剩余天数", "获得月卡资源", "摩崖", "摩登时代",
                  "窃语与秘辛", "辉煌岁月", "击败", "选择一扇门", "催化剂", "礼宾卡",
                  "登记入住", "续订客房", "功能轮盘", "召唤马匹", "待办事项", "加载")


def classify_login_screen(text: str) -> str | None:
    """Post-recovery title/login detection.  Only called after a network modal.

    Returns a short kind string when the game clearly fell back to a login /
    title / server-select page instead of the previous in-game screen.
    """
    flat = normalize_ocr_text(text)
    if not flat:
        return None
    if any(k in flat for k in _HOTEL_MARKERS):
        return None
    if any(k in flat for k in ("选择服务器", "服务器列表", "切换账号", "重新登录")):
        return "server_select"
    if any(k in flat for k in ("输入账号", "记住密码", "登录游戏", "账号登录",
                               "扫码登录", "用户协议", "正在登录", "登录中")):
        return "login"
    if any(k in flat for k in ("开始游戏", "点击进入", "进入游戏", "退出游戏", "公告")):
        return "title"
    return None


def _looks_transition(text: str) -> bool:
    flat = normalize_ocr_text(text)
    if len(flat) < 2:
        return True
    return any(k in flat for k in ("加载", "载入", "读取中", "重归白银城"))


def _hit_text(hit):
    try:
        if hasattr(hit, "text"):
            return str(hit.text)
        return str(hit[0])
    except Exception:
        return ""


def join_hits(hits) -> str:
    return " | ".join(_hit_text(h) for h in (hits or ()) if _hit_text(h))


class GuardReport:
    """Outcome of one guard service pass (also plain attributes for tests)."""

    def __init__(self):
        self.text = ""
        self.frame = None
        self.hits = []
        self.monthly_seen = False
        self.monthly_cleared = False
        self.legend_clicks = 0
        self.reward_clicks = 0
        self.network_seen = False
        self.network_recovered = False
        self.network_clicks = 0
        self.network_kind = None
        self.network_confirms = 0
        self.relogin_page_clicks = 0
        self.relogin_monthly_clicks = 0
        self.network_last_message = None
        self.abort = None

    @property
    def overlay_seen(self):
        return self.monthly_seen or self.network_seen


class LiveGuard:
    """Stateful bounded handler for monthly-card and network overlays."""

    def __init__(self, log=None, *, click_interval: float = 2.0,
                 max_clicks_per_stage: int = 4, monthly_timeout: float = 35.0,
                 network_timeout: float = 60.0, network_max_clicks: int = 3,
                 network_click_cooldown: float = 4.0, poll: float = 0.35,
                 network_confirm_timeout: float = 12.0,
                 network_transition_timeout: float = 15.0,
                 network_relogin_timeout: float = 45.0,
                 network_max_confirms: int = 2,
                 relogin_max_clicks: int = 4,
                 relogin_click_cooldown: float = 3.0,
                 clock=None):
        self.log = log or (lambda *a: None)
        self.clock = clock
        self._now = clock.time if clock is not None else time.time
        self._sleep = clock.sleep if clock is not None else time.sleep
        self.monthly = MonthlyCardFlow(click_interval=click_interval,
                                       max_clicks_per_stage=max_clicks_per_stage)
        self.monthly_timeout = float(monthly_timeout)
        self.poll = float(poll)
        self.network_timeout = float(network_timeout)
        self.network_max_clicks = int(network_max_clicks)
        self.network_click_cooldown = float(network_click_cooldown)
        self.network_clicks = 0
        self.network_attempts_this_outage = 0
        self.network_last_click_at = None
        self.network_outage_started = None
        self.network_recoveries = 0
        self.network_epoch = 0
        self.network_last_message = None
        self.network_failures = 0
        self.network_confirm_timeout = float(network_confirm_timeout)
        self.network_transition_timeout = float(network_transition_timeout)
        self.network_relogin_timeout = float(network_relogin_timeout)
        self.network_max_confirms = max(1, int(network_max_confirms))
        self.relogin_max_clicks = max(0, int(relogin_max_clicks))
        self.relogin_click_cooldown = max(0.0, float(relogin_click_cooldown))
        # Error-80 diagnostics (generic transient dialogs keep their old fields).
        self.session_lost_events = 0
        self.session_confirms = 0
        self.session_page_clicks = 0
        self.session_monthly_clicks = 0
        self.session_relogin_successes = 0
        self.session_relogin_failures = 0
        self.monthly_episodes = 0
        self.monthly_clicks_total = 0
        self.last_report = None
        self.tripped = False
        self.abort = None
        self._released_for_overlay = False

    # -------------------------------------------------------------- helpers
    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:
            pass

    def _trip(self, exc):
        self.tripped = True
        self.abort = exc
        return exc

    @staticmethod
    def _release(release):
        if release is None:
            return
        try:
            release()
        except Exception:
            pass

    # -------------------------------------------------------------- public
    def service(self, capture, click=None, press=None, release=None,
                initial=None, allow_monthly=True, allow_network=True):
        """Handle any overlay currently on screen; return final GuardReport.

        ``capture()`` returns ``(frame, hits)``.  For real frames ``hits`` is
        OCR output with text/score/box.  ``initial`` may reuse a capture that
        the caller already performed for this tick.
        """
        if self.tripped and self.abort is not None:
            raise self.abort
        report = GuardReport()
        if initial is not None:
            frame, hits = initial
        else:
            frame, hits = capture()
        hits = list(hits or ())
        text = join_hits(hits)

        def recapture():
            nonlocal frame, hits, text
            # small settle so the game can react to our click / dialog state
            self._sleep(0.25)
            frame, hits = capture()
            hits = list(hits or ())
            text = join_hits(hits)
            return frame, hits, text

        while True:
            # Network dialog takes priority: it can cover a monthly animation
            # transition or any hotel page.  Never click a non-whitelisted key.
            dialog = None
            if allow_network and frame is not None and hits:
                try:
                    dialog = detect_network_dialog(frame, hits)
                except Exception as exc:  # noqa: BLE001
                    self._log(f"网络异常弹窗识别出错（忽略本次，不点击）：{exc}")
                    dialog = None
            if dialog is not None:
                report.network_seen = True
                report.network_kind = dialog.get("kind") or "generic_transient"
                report.network_last_message = dialog.get("message")
                self._release(release)
                kind = dialog.get("kind")
                if kind == "session_lost_uncertain":
                    self._refuse_session_lost(dialog)
                if kind == "session_lost_error80":
                    # Never returns normally: either raises the structured
                    # recovered/interrupted abort, or a failure subclass.
                    self._recover_session_lost(dialog, capture, click, report)
                    continue
                report.network_clicks += self._recover_network(
                    dialog, capture, click, report, recapture)
                frame, hits, text = recapture()
                continue

            monthly = None
            if allow_monthly and frame is not None and hits:
                try:
                    legend = detect_monthly_card(frame, hits)
                    reward = None if legend is not None else detect_monthly_reward(frame, hits)
                except Exception as exc:  # noqa: BLE001
                    self._log(f"月卡弹窗识别出错（忽略本次，不点击）：{exc}")
                    legend = reward = None
                if legend is not None:
                    monthly = ("legend", legend)
                elif reward is not None:
                    monthly = ("reward", reward)
            if monthly is not None:
                report.monthly_seen = True
                self._release(release)
                frame, hits, text = self._recover_monthly(
                    monthly, capture, click, report, recapture)
                report.monthly_cleared = True
                continue
            break

        report.frame = frame
        report.hits = hits
        report.text = text
        report.legend_clicks = self.monthly.legend_clicks
        report.reward_clicks = self.monthly.reward_clicks
        self.last_report = report
        return report

    # ------------------------------------------------- error-80 relogin flow
    def _refuse_session_lost(self, dialog):
        """Strict recogniser saw the error-80 family but could not verify it."""
        reason = dialog.get("reason") or "unconfirmed"
        detail = dialog.get("detail") or "证据不完整"
        observed = dialog.get("observed_text") or dialog.get("message") or ""
        self.network_failures += 1
        self.session_relogin_failures += 1
        msg = (f"错误码80断线提示识别不充分（{reason}：{detail}）；观测文字={observed[:160]!r}；"
               "为避免误点，未发送任何点击/按键，停止当前任务，请人工确认画面后重新登录")
        self._log(msg)
        raise self._trip(NetworkDisconnectUnconfirmed(
            "network_disconnect_unconfirmed", msg, reason=reason,
            observed=observed, error_code=dialog.get("error_code")))

    def _session_fail(self, exc_cls, detail, **info):
        self.network_failures += 1
        self.session_relogin_failures += 1
        code = getattr(exc_cls, "code", "network_unavailable")
        self._log(f"断线自动恢复失败（{code}）：{detail}")
        return exc_cls(code, detail, **info)

    def _recover_session_lost(self, dialog, capture, click, report):
        """Handle one error-80 outage: confirm once, verify login page, relogin.

        Always raises: ``NetworkReloginRecovered`` only after two stable world
        HUD reads, ``NetworkSessionLost`` when a human/auth step is genuinely
        needed, or a specific timeout/unconfirmed subclass.  The interrupted
        task is never resumed blindly after a logout.
        """
        now = self._now()
        if self.network_outage_started is None:
            self.network_outage_started = now
            self.network_attempts_this_outage = 0
            self.network_last_click_at = None
        self.network_last_message = dialog.get("message")
        self.session_lost_events += 1
        self._log(
            "检测到错误码 80 断线提示：标题={!r} 正文={!r} 错误码={} OCR置信度={:.3f}；"
            "释放按键后每次弹窗只点一次精确「确认」，核实登录页后才自动重新进入世界".format(
                dialog.get("title"), dialog.get("message"), dialog.get("error_code"),
                float(dialog.get("confidence") or 0.0)))

        overall_deadline = self.network_outage_started + self.network_timeout
        confirms_here = 0
        page_clicks = 0
        monthly = MonthlyCardFlow(click_interval=1.5, max_clicks_per_stage=2)
        awaiting_clear = False
        confirm_deadline = None
        last_confirm_at = None
        cleared_at = None
        transition_deadline = None
        login_reached_at = None
        relogin_deadline = None
        logged_kinds = set()
        stable_key = None
        stable_count = 0
        stable_world = 0
        last_page_click_at = None
        last_screen_text = ""
        last_screen_kind = ""

        frame = None
        hits = []
        cur_dialog = dialog
        text = ""

        def grab():
            f, hs = capture()
            hs = list(hs or ())
            try:
                d = detect_network_dialog(f, hs) if f is not None and hs else None
            except Exception as exc:  # noqa: BLE001
                self._log(f"重新登录过程中弹窗识别异常（忽略本帧，不点击）：{exc}")
                d = None
            return f, hs, d, join_hits(hs)

        def timeout_now(remaining):
            if (cur_dialog is not None and cur_dialog.get("kind") == "session_lost_error80"
                    and awaiting_clear):
                return self._session_fail(
                    NetworkPromptUnconfirmed,
                    f"已点击「确认」1 次，但 {self.network_confirm_timeout:.0f}s 内断线弹窗仍在"
                    f"（总时限 {self.network_timeout:.0f}s）；不重复点击，停止当前任务",
                    clicks=confirms_here)
            if login_reached_at is not None:
                tail = ""
                if monthly.total_clicks or monthly.legend_seen or monthly.reward_seen:
                    tail = "；" + monthly.timeout_detail()
                return self._session_fail(
                    NetworkReloginTimeout,
                    f"已核实到达登录/标题流程并等待 {now - login_reached_at:.1f}s，"
                    f"但仍未连续确认回到游戏世界；确认点击 {confirms_here} 次，"
                    f"标题/登录点击 {page_clicks}/{self.relogin_max_clicks} 次，"
                    f"月卡提示点击 {monthly.total_clicks} 次{tail}；最后画面={last_screen_text[:120]!r}；"
                    "已停止所有输入，请人工检查登录状态",
                    clicks=confirms_here, relogin_clicks=page_clicks,
                    monthly_clicks=monthly.total_clicks)
            if cleared_at is not None:
                return self._session_fail(
                    NetworkTransitionTimeout,
                    f"断线弹窗已消失，但 {now - cleared_at:.1f}s 内未核实到登录/标题/世界页面"
                    f"（最后画面={last_screen_text[:120]!r}）；未点击未知/过渡画面，停止当前任务",
                    clicks=confirms_here)
            return self._session_fail(
                NetworkUnavailable,
                f"错误码80断线恢复超过总时限 {self.network_timeout:.0f}s（确认点击 {confirms_here} 次）；"
                "已停止所有输入")

        while True:
            now = self._now()
            remaining = overall_deadline - now
            if remaining <= 0:
                raise self._trip(timeout_now(remaining))

            if cur_dialog is not None:
                kind = cur_dialog.get("kind")
                if kind == "session_lost_error80":
                    # Any sighting resets the login-page/world confirmation.
                    stable_key, stable_count, stable_world = None, 0, 0
                    cleared_at = transition_deadline = None
                    login_reached_at = relogin_deadline = None
                    logged_kinds = set()
                    if not awaiting_clear:
                        # New distinct sighting: one confirm click, bounded by
                        # total confirms per outage and a cooldown between them.
                        if confirms_here >= self.network_max_confirms:
                            raise self._trip(self._session_fail(
                                NetworkRepeatedDisconnect,
                                f"错误码80断线提示重复出现，确认点击已达上限 "
                                f"{confirms_here}/{self.network_max_confirms} 次；"
                                "网络仍不稳定，停止重试与所有输入，请人工检查网络后重新登录",
                                clicks=confirms_here))
                        if last_confirm_at is not None:
                            gap = now - last_confirm_at
                            if gap < self.network_click_cooldown:
                                wait = min(max(0.05, self.poll),
                                           self.network_click_cooldown - gap,
                                           max(0.05, remaining))
                                self._sleep(wait)
                                frame, hits, cur_dialog, text = grab()
                                continue
                        pt = cur_dialog.get("click")
                        if click is None or pt is None:
                            raise self._trip(self._session_fail(
                                NetworkUnavailable,
                                "错误码80断线提示已识别，但当前任务没有可用的安全点击通道；"
                                "未点击，停止当前任务", clicks=confirms_here))
                        last_confirm_at = now
                        self.network_last_click_at = now
                        confirms_here += 1
                        self.network_attempts_this_outage += 1
                        self.network_clicks += 1
                        self.session_confirms += 1
                        report.network_clicks += 1
                        report.network_confirms += 1
                        self._log(
                            f"断线提示（错误码80）：点击「{cur_dialog.get('button')}」@ {pt}"
                            f"（本次提示仅点 1 次；本段恢复第 {confirms_here}/{self.network_max_confirms} 次；"
                            f"OCR置信度 {float(cur_dialog.get('confidence') or 0.0):.3f}）")
                        try:
                            click(int(pt[0]), int(pt[1]))
                        except Exception as exc:  # noqa: BLE001
                            raise self._trip(self._session_fail(
                                NetworkUnavailable,
                                f"断线提示「确认」点击通道异常：{exc}；未确认弹窗关闭，不重试、停止当前任务",
                                clicks=confirms_here)) from exc
                        awaiting_clear = True
                        confirm_deadline = min(now + self.network_confirm_timeout, overall_deadline)
                        wait = min(max(0.05, self.poll),
                                   max(0.05, confirm_deadline - self._now()),
                                   max(0.05, remaining))
                        self._sleep(wait)
                        frame, hits, cur_dialog, text = grab()
                        continue
                    # Already clicked for this sighting: wait, never re-click
                    # the same still-visible prompt.
                    if now >= confirm_deadline:
                        raise self._trip(self._session_fail(
                            NetworkPromptUnconfirmed,
                            f"已点击「确认」1 次，但 {now - last_confirm_at:.1f}s 内弹窗仍在；"
                            "不重复点击，停止当前任务（可人工确认网络后重试）",
                            clicks=confirms_here))
                    wait = min(max(0.05, self.poll),
                               max(0.05, confirm_deadline - now),
                               max(0.05, remaining))
                    self._sleep(wait)
                    frame, hits, cur_dialog, text = grab()
                    continue
                if kind == "session_lost_uncertain":
                    self._refuse_session_lost(cur_dialog)
                # A different/other network dialog during this recovery is
                # unexpected: stop, never silently fall back to generic clicks.
                raise self._trip(self._session_fail(
                    NetworkDisconnectUnconfirmed,
                    "错误码80处理过程中出现其他/无法确认的网络弹窗："
                    f"{cur_dialog.get('message') or cur_dialog.get('observed_text') or ''!r}；"
                    "未继续点击，停止当前任务",
                    reason="unexpected_network_dialog", clicks=confirms_here))

            # Dialog not visible on the latest OCR pass.
            if awaiting_clear:
                awaiting_clear = False
                cleared_at = now
                transition_deadline = min(cleared_at + self.network_transition_timeout,
                                          overall_deadline)
                self._log(
                    f"断线提示已消失（点击「确认」后 {now - last_confirm_at:.1f}s）；"
                    "尚未计为恢复成功，继续核实是否到达重新登录/标题页面")
            if cleared_at is None:
                cleared_at = now
                transition_deadline = min(cleared_at + self.network_transition_timeout,
                                          overall_deadline)

            # The two-stage monthly-card notice can follow a login even after
            # this disconnect; reuse the same strict recognisers/click points.
            legend = reward = None
            if frame is not None and hits:
                try:
                    legend = detect_monthly_card(frame, hits)
                    reward = None if legend is not None else detect_monthly_reward(frame, hits)
                except Exception as exc:  # noqa: BLE001
                    self._log(f"重新登录后月卡提示识别异常（忽略本帧，不点击）：{exc}")
                    legend = reward = None
            if legend is not None or reward is not None:
                stable_key, stable_count, stable_world = None, 0, 0
                if login_reached_at is None:
                    login_reached_at = now
                    relogin_deadline = min(overall_deadline,
                                           now + self.network_relogin_timeout)
                    self._log("断线后已进入登录后月卡提示阶段，等待按两段式提示返回世界")
                if now >= relogin_deadline:
                    raise self._trip(timeout_now(remaining))
                stage = "legend" if legend is not None else "reward"
                item = legend if legend is not None else reward
                if monthly.take_click(stage, now):
                    if click is None:
                        raise self._trip(self._session_fail(
                            NetworkReloginTimeout,
                            "断线后出现月卡提示，但没有可用的点击通道；未点击，停止当前任务",
                            clicks=confirms_here))
                    cx, cy = item.click
                    try:
                        click(int(cx), int(cy))
                    except Exception as exc:  # noqa: BLE001
                        raise self._trip(self._session_fail(
                            NetworkReloginTimeout,
                            f"断线后推进月卡提示点击失败（{stage}）：{exc}；停止当前任务",
                            clicks=confirms_here)) from exc
                    self.session_monthly_clicks += 1
                    report.relogin_monthly_clicks += 1
                    self._log(
                        f"重新登录：月卡{'图例' if stage == 'legend' else '奖励页'} "
                        f"{item.describe()} → 点击「{item.click_reason}」({int(cx)},{int(cy)})，"
                        "等待下一稳定页面")
                wait = min(max(0.05, self.poll),
                           max(0.05, relogin_deadline - self._now()),
                           max(0.05, remaining))
                self._sleep(wait)
                frame, hits, cur_dialog, text = grab()
                continue

            width = int(frame.shape[1]) if frame is not None else 0
            height = int(frame.shape[0]) if frame is not None else 0
            screen = _relogin.classify_recovery_screen(hits, width, height)
            kind = screen.get("kind")
            last_screen_kind = kind
            last_screen_text = screen.get("text") or text

            if kind == "world":
                stable_key, stable_count = None, 0
                stable_world += 1
                if stable_world >= 2:
                    self.network_outage_started = None
                    self.network_recoveries += 1
                    self.network_epoch += 1
                    self.session_relogin_successes += 1
                    detail = (
                        f"错误码80断线提示已安全处理：点击「确认」{confirms_here} 次，"
                        f"核实到达登录流程后按现有登录链路点击 {page_clicks} 次、"
                        f"月卡提示 {monthly.total_clicks} 次，连续两次识别到世界 HUD，"
                        "已确认回到游戏世界。原任务上下文已因登出中断，未继续其攻击/结算/退出等输入；"
                        "请重新发起需要继续的任务")
                    self._log(
                        f"断线自动恢复成功：已确认回到游戏世界（确认 {confirms_here} 次、"
                        f"登录链路 {page_clicks} 次、月卡 {monthly.total_clicks} 次）；"
                        "原任务停止，不盲目续跑旧状态")
                    raise self._trip(NetworkReloginRecovered(
                        "network_relogin_recovered", detail, error_code=80,
                        confirms=confirms_here, relogin_clicks=page_clicks,
                        monthly_clicks=monthly.total_clicks,
                        world_confirmed=True, screen="world"))
                wait = min(max(0.05, self.poll), max(0.05, remaining))
                self._sleep(wait)
                frame, hits, cur_dialog, text = grab()
                continue

            if kind in ("login", "title"):
                stable_world = 0
                if stable_key == kind:
                    stable_count += 1
                else:
                    stable_key, stable_count = kind, 1
                if stable_count < 2:
                    wait = min(max(0.05, self.poll), max(0.05, remaining))
                    self._sleep(wait)
                    frame, hits, cur_dialog, text = grab()
                    continue
                if login_reached_at is None:
                    login_reached_at = now
                    relogin_deadline = min(overall_deadline,
                                           now + self.network_relogin_timeout)
                if kind not in logged_kinds:
                    logged_kinds.add(kind)
                    label = "登录页" if kind == "login" else "标题页"
                    self._log(
                        f"已核实离开断线弹窗并到达{label}（连续两次稳定识别："
                        f"{last_screen_text[:120]!r}）；开始复用现有登录流程自动重新进入游戏")
                if now >= relogin_deadline:
                    raise self._trip(timeout_now(remaining))
                if kind == "login" and not screen.get("button_found"):
                    # OCR missed the verified button label: never center-click.
                    wait = min(max(0.05, self.poll),
                               max(0.05, relogin_deadline - now),
                               max(0.05, remaining))
                    self._sleep(wait)
                    frame, hits, cur_dialog, text = grab()
                    continue
                if page_clicks >= self.relogin_max_clicks:
                    raise self._trip(self._session_fail(
                        NetworkReloginTimeout,
                        f"标题/登录页自动点击已达上限 {page_clicks}/{self.relogin_max_clicks} 次，"
                        f"仍未确认进入世界；最后画面={last_screen_text[:120]!r}；"
                        "停止所有输入，请人工登录",
                        clicks=confirms_here, relogin_clicks=page_clicks))
                if (last_page_click_at is not None
                        and now - last_page_click_at < self.relogin_click_cooldown):
                    wait = min(max(0.05, self.poll),
                               self.relogin_click_cooldown - (now - last_page_click_at),
                               max(0.05, relogin_deadline - now),
                               max(0.05, remaining))
                    self._sleep(wait)
                    frame, hits, cur_dialog, text = grab()
                    continue
                pt = screen.get("click")
                if not pt:
                    raise self._trip(self._session_fail(
                        NetworkReloginTimeout,
                        f"{kind} 页面没有已验证的安全点击目标；未点击，停止当前任务",
                        clicks=confirms_here, relogin_clicks=page_clicks))
                if click is None:
                    raise self._trip(self._session_fail(
                        NetworkReloginTimeout,
                        "已核实到达标题/登录页，但没有可用的点击通道；未点击，停止当前任务",
                        clicks=confirms_here, relogin_clicks=page_clicks))
                last_page_click_at = now
                page_clicks += 1
                self.session_page_clicks += 1
                report.relogin_page_clicks += 1
                if kind == "login":
                    desc = f"登录页 「{screen.get('label')}」@ {pt}"
                else:
                    desc = f"标题画面中央 @ {pt}"
                self._log(
                    f"重新登录：点击{desc}（第 {page_clicks}/{self.relogin_max_clicks} 次；"
                    f"仅在已验证的{'登录' if kind == 'login' else '标题'}页动作，间隔≥"
                    f"{self.relogin_click_cooldown:.0f}s；等待确认进入世界）")
                try:
                    click(int(pt[0]), int(pt[1]))
                except Exception as exc:  # noqa: BLE001
                    raise self._trip(self._session_fail(
                        NetworkReloginTimeout,
                        f"重新登录点击失败（{desc}）：{exc}；停止当前任务",
                        clicks=confirms_here, relogin_clicks=page_clicks)) from exc
                wait = min(max(0.05, self.poll),
                           max(0.05, relogin_deadline - self._now()),
                           max(0.05, remaining))
                self._sleep(wait)
                frame, hits, cur_dialog, text = grab()
                continue

            # Not a world/login/title page: never click here.
            stable_key, stable_count, stable_world = None, 0, 0
            if kind == "manual":
                reason = screen.get("reason") or "人工步骤"
                if login_reached_at is not None:
                    detail = (
                        f"自动重新登录中出现需要人工处理的页面（{reason}）："
                        f"{last_screen_text[:120]!r}；已停止输入，未选择服务器/输入账号/提交凭据，"
                        f"请人工完成该步骤（已确认点击 {confirms_here} 次、"
                        f"登录链路 {page_clicks} 次）")
                else:
                    detail = (
                        f"断线提示已消失，但恢复画面需要人工处理（{reason}）："
                        f"{last_screen_text[:120]!r}；未发送服务器选择/账号/凭据/登录点击，"
                        "请人工登录后重新发起任务")
                self.network_failures += 1
                self.session_relogin_failures += 1
                self._log(f"断线恢复需要人工：{detail}")
                raise self._trip(NetworkSessionLost(
                    "network_relogin_required", detail, screen=kind,
                    reason=reason, clicks=confirms_here, relogin_clicks=page_clicks))
            if kind == "update":
                reason = screen.get("reason") or "更新提示"
                detail = (f"断线恢复画面出现更新/资源检查提示（{reason}）：{last_screen_text[:120]!r}；"
                          "不由断线策略自动点击，停止当前任务，请人工处理更新后重新登录")
                self.network_failures += 1
                self.session_relogin_failures += 1
                self._log(detail)
                raise self._trip(NetworkSessionLost(
                    "network_relogin_required", detail, screen="update",
                    reason=reason, clicks=confirms_here, relogin_clicks=page_clicks))

            if login_reached_at is not None:
                # Loading/unknown transitions after our login/title click are
                # normal; wait until the bounded relogin deadline, no input.
                if now >= relogin_deadline:
                    raise self._trip(timeout_now(remaining))
                wait = min(max(0.05, self.poll),
                           max(0.05, relogin_deadline - now),
                           max(0.05, remaining))
                self._sleep(wait)
                frame, hits, cur_dialog, text = grab()
                continue

            # After confirm but before reaching any known login page: blank /
            # loading / unknown text simply gets polled until a bounded timeout.
            if now >= transition_deadline:
                raise self._trip(self._session_fail(
                    NetworkTransitionTimeout,
                    f"断线弹窗已消失 {now - cleared_at:.1f}s，但未核实到登录/标题页面"
                    f"（最后画面 {kind}/{last_screen_kind}={last_screen_text[:120]!r}）；"
                    "未点击未知或过渡画面，停止当前任务，请人工确认并登录",
                    clicks=confirms_here, screen=kind))
            wait = min(max(0.05, self.poll),
                       max(0.05, transition_deadline - now),
                       max(0.05, remaining))
            self._sleep(wait)
            frame, hits, cur_dialog, text = grab()

    # -------------------------------------------------------------- network
    def _recover_network(self, dialog, capture, click, report, recapture):
        clicks_here = 0
        now = self._now()
        if self.network_outage_started is None:
            self.network_outage_started = now
            self.network_attempts_this_outage = 0
            self.network_last_click_at = None
            self.network_last_message = dialog.get("message")
            self._log(f"检测到网络异常弹窗：{dialog.get('message')!r}；"
                      "暂停自动攻击，仅尝试白名单安全按钮")
        deadline = self.network_outage_started + self.network_timeout
        stable_clear = 0
        cur_dialog = dialog
        cur_frame, cur_hits = None, None
        while True:
            now = self._now()
            if cur_dialog is not None:
                stable_clear = 0
                click_pt = cur_dialog.get("click")
                can_click = (click is not None and click_pt is not None
                             and click is not None
                             and self.network_attempts_this_outage < self.network_max_clicks
                             and (self.network_last_click_at is None
                                  or now - self.network_last_click_at >= self.network_click_cooldown))
                if can_click:
                    self.network_last_click_at = now
                    self.network_attempts_this_outage += 1
                    self.network_clicks += 1
                    clicks_here += 1
                    report.network_clicks = report.network_clicks
                    self._log(f"网络异常：点击安全按钮「{cur_dialog.get('button')}」"
                              f"@ {click_pt}（第 {self.network_attempts_this_outage}/"
                              f"{self.network_max_clicks} 次，间隔≥{self.network_click_cooldown:.0f}s）")
                    try:
                        click(int(click_pt[0]), int(click_pt[1]))
                    except Exception as exc:  # noqa: BLE001
                        self._log(f"网络异常：点击安全按钮失败：{exc}")
                remaining = deadline - now
                if remaining <= 0:
                    self.network_failures += 1
                    detail = (f"网络异常弹窗 {self.network_timeout:.0f}s 内未恢复；"
                              f"已点击白名单安全按钮 {self.network_attempts_this_outage} 次，"
                              f"最后识别文字={cur_dialog.get('message')!r}；"
                              "已停止发键、保留当前进度，交由外部 watchdog 处理")
                    raise self._trip(NetworkUnavailable("network_unavailable", detail,
                                                        clicks=self.network_attempts_this_outage))
                self._sleep(min(self.poll, max(0.05, remaining)))
                frame, hits = capture()
                hits = list(hits or ())
                try:
                    cur_dialog = detect_network_dialog(frame, hits) if hits else None
                except Exception:
                    cur_dialog = None
                cur_frame, cur_hits = frame, hits
                continue

            # Dialog not visible now.  Require a stable, non-transition screen
            # before declaring recovery (brief blank/loading frames are normal).
            text = join_hits(cur_hits or ())
            remaining = deadline - now
            if text and not _looks_transition(text):
                stable_clear += 1
                if stable_clear >= 2:
                    self.network_outage_started = None
                    self.network_recoveries += 1
                    self.network_epoch += 1
                    self._log(f"网络异常弹窗已消失（点击 {clicks_here} 次），恢复画面：{text[:80]!r}")
                    kind = classify_login_screen(text)
                    if kind:
                        detail = (f"网络弹窗消失后落在登录/标题/选服页面（{kind}）："
                                  f"{text[:120]!r}；需要重新登录，已停止本局且不发送任何按键")
                        raise self._trip(NetworkSessionLost("network_relogin_required", detail,
                                                            screen=kind))
                    return clicks_here
                self._sleep(0.3)
            else:
                stable_clear = 0
                if remaining <= 0:
                    self.network_failures += 1
                    self.network_outage_started = None
                    detail = (f"网络异常弹窗消失后 {self.network_timeout:.0f}s 内未出现稳定画面"
                              f"（最后文字={text[:80]!r}）；已停止发键、保留当前进度")
                    raise self._trip(NetworkUnavailable("network_unavailable", detail,
                                                        clicks=clicks_here))
                self._sleep(min(self.poll, max(0.05, remaining)))
            frame, hits = capture()
            hits = list(hits or ())
            cur_frame, cur_hits = frame, hits
            try:
                cur_dialog = detect_network_dialog(frame, hits) if hits else None
            except Exception:
                cur_dialog = None

    # -------------------------------------------------------------- monthly
    def _recover_monthly(self, first, capture, click, report, recapture):
        """Advance legend -> reward -> original screen with bounded clicks."""
        self.monthly_episodes += 1
        deadline = self._now() + self.monthly_timeout
        stage, item = first
        stable_clear = 0
        while True:
            now = self._now()
            if stage is not None and item is not None:
                stable_clear = 0
                # A network dialog may appear mid-animation; hand back to the
                # outer loop instead of clicking through it.
                if self.network_outage_started is not None:
                    return report.frame, report.hits, report.text
                done = (self.monthly.legend_clicks if stage == "legend"
                        else self.monthly.reward_clicks)
                if done >= self.monthly.max_clicks_per_stage:
                    if now >= deadline:
                        raise self._monthly_fail()
                    # Budget exhausted: never click again; idle-poll until the
                    # deadline so the game gets a final chance to animate out.
                    self._sleep(min(self.poll, 0.5))
                elif self.monthly.take_click(stage, now):
                    if click is None:
                        raise self._trip(MonthlyUnresolved(
                            "monthly_card_unresolved", "没有可用的点击通道：" + self.monthly.timeout_detail()))
                    cx, cy = item.click
                    try:
                        click(int(cx), int(cy))
                    except Exception as exc:  # noqa: BLE001
                        self._log(f"月卡提示点击失败（{stage}）：{exc}")
                    else:
                        self.monthly_clicks_total += 1
                        if stage == "legend":
                            report.legend_clicks += 1
                            self._log(f"月卡图例：{item.describe()} → 第1次点击「{item.click_reason}」"
                                      f"({cx},{cy})，等待获得月卡资源提示")
                        else:
                            report.reward_clicks += 1
                            self._log(f"月卡奖励页：{item.describe()} → 第2次点击「{item.click_reason}」"
                                      f"({cx},{cy})，等待恢复原界面")
                    self._sleep(0.45)
                else:
                    # Same prompt still visible: cooldown or budget exhausted.
                    # Never spam; just poll again after a short interval.
                    self._sleep(min(self.poll, 0.5))
                if self._now() >= deadline:
                    raise self._monthly_fail()
                frame, hits = capture()
                hits = list(hits or ())
                report.frame, report.hits = frame, hits
                report.text = join_hits(hits)
                try:
                    legend = detect_monthly_card(frame, hits) if hits else None
                    reward = (None if legend is not None
                              else detect_monthly_reward(frame, hits)) if hits else None
                except Exception:
                    legend = reward = None
                if legend is not None:
                    stage, item = "legend", legend
                elif reward is not None:
                    stage, item = "reward", reward
                else:
                    stage, item = None, None
                continue

            # No monthly prompt visible.  Ignore blank/loading transition frames
            # until a real screen returns; require two stable reads.
            frame, hits = report.frame, report.hits
            text = join_hits(hits or ())
            # A network modal can replace/cover the animation; hand control back
            # to the outer loop which runs the bounded network handler first.
            net_now = None
            try:
                if hits and frame is not None:
                    net_now = detect_network_dialog(frame, hits)
            except Exception:
                net_now = None
            if net_now is not None:
                return frame, hits, text
            if text and not _looks_transition(text):
                stable_clear += 1
                if stable_clear >= 2:
                    kind = classify_login_screen(text)
                    if kind:
                        detail = (f"月卡提示已推进（图例 {self.monthly.legend_clicks} 次/奖励页 "
                                  f"{self.monthly.reward_clicks} 次），但恢复画面是登录/标题/选服页（{kind}）："
                                  f"{text[:100]!r}；未恢复原酒店/战斗流程，已停止发键")
                        raise self._trip(MonthlyUnresolved("monthly_card_unresolved", detail))
                    self._log(f"月卡提示已处理（图例点击 {self.monthly.legend_clicks} 次、"
                              f"奖励页点击 {self.monthly.reward_clicks} 次），恢复画面：{text[:80]!r}")
                    return frame, hits, text
                self._sleep(0.25)
            else:
                stable_clear = 0
                self._sleep(self.poll)
            if self._now() >= deadline:
                raise self._monthly_fail()
            frame, hits = capture()
            hits = list(hits or ())
            report.frame, report.hits = frame, hits
            report.text = join_hits(hits)
            try:
                if hits and frame is not None and detect_network_dialog(frame, hits) is not None:
                    return frame, hits, report.text
                legend = detect_monthly_card(frame, hits) if hits else None
                reward = (None if legend is not None
                          else detect_monthly_reward(frame, hits)) if hits else None
            except Exception:
                legend = reward = None
            if legend is not None:
                stage, item = "legend", legend
            elif reward is not None:
                stage, item = "reward", reward
            else:
                stage, item = None, None

    def _monthly_fail(self):
        detail = (f"{self.monthly.timeout_detail()}；月卡提示点击 图例={self.monthly.legend_clicks}/"
                  f"{self.monthly.max_clicks_per_stage} 奖励页={self.monthly.reward_clicks}/"
                  f"{self.monthly.max_clicks_per_stage}，已停止继续点击并停止本局")
        return self._trip(MonthlyUnresolved("monthly_card_unresolved", detail))


class GuardedLive:
    """Proxy over ``sc.live.Live`` that services overlays before every read.

    Attribute access is forwarded, so existing helpers keep working unchanged.
    Inputs are refused once an overlay abort has tripped (the raw driver is
    only used internally by the guard for its own bounded safe clicks).
    """

    def __init__(self, inner, guard: LiveGuard):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_guard", guard)
        object.__setattr__(self, "last_report", None)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_inner"), name)

    def _raw_service(self, initial=None):
        inner = object.__getattribute__(self, "_inner")
        guard = object.__getattribute__(self, "_guard")
        if not (hasattr(inner, "frame") and hasattr(inner, "texts")):
            return None

        def capture():
            f = inner.frame()
            try:
                hits = inner.texts(f)
            except TypeError:
                # Legacy / offline fakes expose texts() without an image arg.
                hits = inner.texts()
            return f, list(hits or ())


        def click(x, y, button="left"):
            return inner.click(x, y, button)

        try:
            rep = guard.service(capture, click=click,
                                press=getattr(inner, "press", None),
                                release=None, initial=initial)
        except GuardAbort:
            raise
        object.__setattr__(self, "last_report", rep)
        return rep

    def _blocked(self):
        guard = object.__getattribute__(self, "_guard")
        if guard.tripped and guard.abort is not None:
            raise guard.abort

    def text(self, img=None, min_score: float = 0.5):
        self._blocked()
        if img is not None:
            return object.__getattribute__(self, "_inner").text(img, min_score)
        inner = object.__getattribute__(self, "_inner")
        rep = self._raw_service()
        if rep is not None:
            if rep.text:
                return rep.text
            # OCR hits empty: some legacy fakes/stubs expose only text().  Real
            # Live.text() returns "" for an empty frame as well, so this is
            # equivalent there and keeps old offline doubles faithful.
            return inner.text()
        return inner.text()

    def texts(self, img=None, min_score: float = 0.5):
        self._blocked()
        inner = object.__getattribute__(self, "_inner")
        if img is not None:
            try:
                return inner.texts(img, min_score=min_score)
            except TypeError:
                return inner.texts(img)
        rep = self._raw_service()
        if rep is not None:
            return rep.hits
        return inner.texts()

    def frame(self):
        self._blocked()
        rep = self._raw_service()
        if rep is not None and rep.frame is not None:
            return rep.frame
        return object.__getattribute__(self, "_inner").frame()

    def _pre_action(self):
        """Clear any overlay that appeared since the last read before acting.

        Prevents a stale-coordinate click/ESC from landing on the monthly card
        or a disconnect dialog.  If the overlay cannot be cleared the guard
        trips and this raises instead of forwarding the original action.
        """
        self._blocked()
        rep = self._raw_service()
        return rep

    def click(self, x, y, button="left", settle=0.0):
        self._pre_action()
        inner = object.__getattribute__(self, "_inner")
        try:
            return inner.click(x, y, button, settle=settle)
        except TypeError:
            try:
                return inner.click(x, y, button)
            except TypeError:
                return inner.click(x, y)

    def press(self, key, delay=0.05):
        self._pre_action()
        inner = object.__getattribute__(self, "_inner")
        try:
            return inner.press(key, delay)
        except TypeError:
            return inner.press(key)

    def drag(self, *a, **k):
        self._pre_action()
        return object.__getattribute__(self, "_inner").drag(*a, **k)

    def scroll(self, *a, **k):
        self._pre_action()
        return object.__getattribute__(self, "_inner").scroll(*a, **k)

    def click_text(self, *a, **k):
        self._pre_action()
        return object.__getattribute__(self, "_inner").click_text(*a, **k)

    def dclick_text(self, *a, **k):
        self._pre_action()
        return object.__getattribute__(self, "_inner").dclick_text(*a, **k)

    def wait(self, seconds):
        self._blocked()
        return object.__getattribute__(self, "_inner").wait(seconds)
