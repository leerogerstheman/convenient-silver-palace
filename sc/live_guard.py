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
                report.network_last_message = dialog.get("message")
                self._release(release)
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
