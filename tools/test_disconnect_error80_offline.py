"""Offline regression for the real disconnect error-80 recovery strategy.

Fixture: tools/fixtures/network_error80_20261230.png is a desensitised
dialog-only crop (x=480..1419, y=260..839) of
F:\\bsp\\_research\\disconnect-error-20261230\\game_network_error_80.png
(1550x902).  The crop keeps the complete modal (title/body/code/button) and
drops desktop/Explorer text outside the dialog.  The original evidence file is
never modified.  As with the monthly-card fixture, the crop is checked in so
the regression can run without any _research directory.

No game window, launcher, process, network, credentials, user config or real
input is used.  Real OCR runs only on the saved PNG; every guard path is driven
with scripted fake Live/Game objects and a deterministic fake clock.
"""
from __future__ import annotations

import os
import sys
import tempfile
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import sc.live_guard as lg  # noqa: E402
from sc.live_guard import (  # noqa: E402
    GuardAbort, GuardedLive, LiveGuard, NetworkDisconnectUnconfirmed,
    NetworkPromptUnconfirmed, NetworkReloginRecovered, NetworkReloginTimeout,
    NetworkRepeatedDisconnect, NetworkSessionLost, NetworkTransitionTimeout,
    NetworkUnavailable, assess_session_lost_dialog, match_network_dialog,
)
from sc.relogin import classify_recovery_screen  # noqa: E402
from sc.vision import Ocr, imread  # noqa: E402
import tasks.autofight as afmod  # noqa: E402
import tasks.launch as launch  # noqa: E402
import tasks.runner as runner  # noqa: E402

FIXTURE = os.path.join(ROOT, "tools", "fixtures", "network_error80_20261230.png")
W, H = 1538, 870
ZERO_FRAME = np.zeros((H, W, 3), dtype=np.uint8)

# Synthetic OCR geometry normalised to Live's 1538x870 frame, derived from the
# real modal positions (title above, body/code/button in one right-of-centre
# column).  Exact boxes only need to sit inside the production zones.
E80_HITS = [
    ("提示", 0.999, (690, 355, 92, 48)),
    ("网络波动，连接已断开，请重新登录", 0.998, (840, 530, 470, 42)),
    ("错误码：80", 0.999, (1010, 566, 150, 32)),
    ("确认", 0.998, (1039, 726, 90, 44)),
]
E80_CLICK = (1084, 748)

# Real OCR captured from the original full 1550x902 frame (recorded geometry).
RAW_FULL_HITS = [
    ("提示", 0.9997931122779846, (705, 375, 72, 41)),
    ("PSUH", 0.5153482556343079, (847, 379, 165, 45)),
    ("网络波动，连接已断开，请重新登录", 0.9989520870149136, (914, 559, 357, 29)),
    ("错误码：80", 0.9996757805347443, (1032, 586, 120, 27)),
    ("确认", 0.9990293979644775, (1068, 760, 51, 31)),
    ("排序", 0.9998, (10, 52, 82, 25)),
    ("2026/12/3", 0.999, (52, 139, 81, 20)),
]

LOGIN_HITS = [("登入", 0.99, (1330, 60, 80, 30)), ("退出", 0.99, (1330, 780, 80, 30))]
LOGIN_CLICK = (1370, 75)
TITLE_HITS = [("白银之城", 0.99, (650, 200, 240, 60)),
              ("CLICK TO START", 0.99, (669, 450, 200, 40))]
TITLE_CLICK = (669 + 200 // 2, 450 + 40 // 2)   # (769,470) actual OCR prompt centre
WORLD_HITS = [("功能轮盘", 0.99, (1350, 800, 120, 30)),
              ("召唤马匹", 0.99, (1250, 740, 100, 30))]
COMBAT_HITS = [("进度 1/12", 0.99, (80, 250, 100, 24)),
               ("击败所有敌人 1/3", 0.99, (80, 290, 200, 24)),
               ("战斗", 0.99, (80, 330, 60, 24))]
LOADING_HITS = [("加载中...", 0.99, (760, 420, 160, 30))]

LEGEND_HITS = [("剩余天数：29", 0.97, (720, 250, 130, 26)),
               ("点击领取", 0.995, (740, 590, 57, 18))]
LEGEND_CLICK = (768, 599)
REWARD_HITS = [("获得月卡资源", 0.98, (600, 250, 340, 48))]
REWARD_CLICK = (770, 274)


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = float(start)

    def time(self):
        return self.now

    def sleep(self, seconds):
        if seconds and seconds > 0:
            self.now += float(seconds)


class FakeLive:
    """Only the Live surface used by GuardedLive."""

    def __init__(self, clock, hits_fn):
        self.clock = clock
        self._hits = hits_fn
        self._on_click = None
        self.clicks = []
        self.presses = []

    def frame(self):
        return ZERO_FRAME

    def texts(self, img=None, min_score=0.5):
        return list(self._hits())

    def text(self, img=None, min_score=0.5):
        return " | ".join(h[0] for h in self._hits())

    def click(self, x, y, button="left", settle=0.0):
        self.clicks.append((int(x), int(y), button, round(self.clock.time(), 4)))
        if self._on_click:
            self._on_click(int(x), int(y), button)

    def press(self, key, delay=0.05):
        self.presses.append((key, round(self.clock.time(), 4)))


class ScriptedEnv:
    def __init__(self, clock):
        self.clock = clock
        self.clicks = []
        self.script = lambda s, now: []
        self.on_click = lambda x, y, button: None

    def hits(self):
        return list(self.script(self, self.clock.time()))

    def click(self, x, y, button="left"):
        self.clicks.append((int(x), int(y), button, round(self.clock.time(), 4)))
        self.on_click(int(x), int(y), button)


def run_guard(env, **kwargs):
    clock = env.clock
    logs = []
    live = FakeLive(clock, env.hits)
    live._on_click = env.click
    guard = LiveGuard(clock=clock, log=logs.append, **kwargs)
    exc = None
    try:
        GuardedLive(live, guard).text()
    except GuardAbort as e:
        exc = e
    return exc, guard, logs, live


def _phase_machine(clock, *, mode="normal"):
    """Dialog -> optional title -> login page -> world, driven only by clicks."""
    st = {"phase": "dialog", "until": 0.0, "next": None, "seen": []}

    def set_phase(next_phase, delay=0.0):
        st["next"] = next_phase
        st["until"] = clock.time() + delay
        st["phase"] = "delay" if delay > 0 else next_phase

    def hits(s, now):
        p = st["phase"]
        if p == "delay" and now >= st["until"]:
            p = st["phase"] = st["next"]
        st["seen"].append(p)
        return {
            "dialog": E80_HITS, "login": LOGIN_HITS, "title": TITLE_HITS,
            "world": WORLD_HITS, "legend": LEGEND_HITS, "reward": REWARD_HITS,
            "loading": LOADING_HITS,
        }.get(p, [])

    def onclick(x, y, button):
        p = st["phase"]
        if button != "left":
            return
        if p == "dialog" and (x, y) == E80_CLICK:
            if mode == "dialog_stuck":
                return
            if mode == "title":
                set_phase("title", 0.5)
            elif mode == "login_stuck":
                set_phase("login", 0.4)
            else:
                set_phase("login", 0.4)
        elif p == "title" and (x, y) == TITLE_CLICK:
            set_phase("login", 0.4)
        elif p == "login" and (x, y) == LOGIN_CLICK:
            if mode == "login_stuck":
                return
            if mode == "monthly":
                set_phase("legend", 0.4)
            else:
                set_phase("loading", 0.3)

    def set_world_after_loading(delay=0.5):
        if st["phase"] == "loading":
            set_phase("world", delay)

    st["onclick"] = onclick
    st["set_phase"] = set_phase
    st["finish_loading"] = set_world_after_loading
    return st, hits


# ============================================================ recognition
def test_real_fixture_ocr_and_recorded_full_frame_geometry():
    img = imread(FIXTURE)
    assert img.shape == (580, 940, 3), img.shape
    hits = Ocr().read(img, min_score=0.3)
    joined = " | ".join(h[0] for h in hits)
    assert "提示" in joined and "网络波动" in joined and "连接已断开" in joined
    assert "重新登录" in joined and "错误码" in joined and "80" in joined and "确认" in joined
    assert "UID" not in joined.upper() and "PSUH" not in joined and "排序" not in joined
    verdict = assess_session_lost_dialog(hits, 940, 580)
    assert verdict["status"] == "target" and verdict["kind"] == "session_lost_error80", verdict
    assert verdict["error_code"] == 80 and verdict["button"] == "确认", verdict
    assert verdict["title"] == "提示", verdict
    assert "网络波动" in verdict["body"] and "请重新登录" in verdict["body"], verdict
    assert verdict["confidence"] >= 0.99, verdict
    target = match_network_dialog(hits, 940, 580)
    assert target is not None and target["kind"] == "session_lost_error80", target
    # Exact safe click = centre of the real OCR 确认 box (588..637,501..530).
    assert target["click"] == (613, 516), target
    assert target["button"] == "确认" and target["button_box"] == (588, 501, 50, 30), target

    # Recorded OCR of the original full 1550x902 frame (not a bitmap match):
    # noise lines from outside the modal are ignored and geometry still works.
    full = match_network_dialog(RAW_FULL_HITS, 1550, 902)
    assert full is not None and full["kind"] == "session_lost_error80", full
    assert full["error_code"] == 80 and full["button"] == "确认"
    assert full["click"] == (1093, 775), full          # real 确认 box centre
    assert full["confidence"] >= 0.998, full

    # Mild fade/scale robustness on the real crop: OCR still sees every piece.
    import cv2
    variants = {
        "darker": np.clip(img.astype(np.float32) * 0.86, 0, 255).astype(np.uint8),
        "blurred": cv2.GaussianBlur(img, (3, 3), 0.7),
        "scaled": cv2.resize(img, (1128, 696), interpolation=cv2.INTER_CUBIC),
    }
    for name, frame in variants.items():
        vh = Ocr().read(frame, min_score=0.3)
        vd = assess_session_lost_dialog(vh, frame.shape[1], frame.shape[0])
        assert vd["status"] == "target", (name, vd)
        assert vd["error_code"] == 80 and vd["button"] == "确认", (name, vd)
    print("PASS real error-80 fixture OCR + recorded full-frame geometry + mild variants")


def test_target_variants_and_split_lines():
    # Punctuation/spacing/full-width variants + common OCR 登陆/已经断开 variants.
    hits = [
        ("提 示", 0.99, (690, 355, 92, 48)),
        ("网络波动 , 连接已经断开 ， 请重新登陆", 0.99, (820, 530, 510, 42)),
        ("错误码 : 80", 0.99, (1010, 566, 150, 32)),
        (" 确 认 ", 0.99, (1039, 726, 90, 44)),
    ]
    d = match_network_dialog(hits, W, H)
    assert d is not None and d["kind"] == "session_lost_error80"
    assert d["error_code"] == 80 and d["button"] == " 确 认 " and d["click"] == E80_CLICK, d

    # Message visually wrapped into two OCR hits is joined in reading order.
    wrapped = [
        ("提示", 0.999, (690, 355, 92, 48)),
        ("网络波动，连接已断开", 0.99, (880, 470, 380, 36)),
        ("请重新登录", 0.99, (980, 510, 200, 36)),
        ("错误码：80", 0.999, (1010, 566, 150, 32)),
        ("确认", 0.998, (1039, 726, 90, 44)),
    ]
    d2 = assess_session_lost_dialog(wrapped, W, H)
    assert d2["status"] == "target" and d2["error_code"] == 80, d2
    assert d2["click"] == E80_CLICK and "连接已断开" in d2["body"] and "请重新登录" in d2["body"], d2
    print("PASS target punctuation/OCR variants and wrapped message lines")


def test_non_target_and_uncertain_never_expose_click():
    def no_click(hits, label):
        v = assess_session_lost_dialog(hits, W, H)
        m = match_network_dialog(hits, W, H)
        assert v["status"] in ("none", "uncertain"), (label, v)
        if m is not None and m.get("kind") == "session_lost_uncertain":
            assert m.get("click") is None and m.get("button") is None, (label, m)
        if v["status"] == "uncertain":
            assert v.get("click") is None and v.get("button") is None, (label, v)
        return v, m

    # Ordinary 提示 / 确认 modal (no network semantics) is never this target.
    plain = [("提示", 0.999, (690, 355, 92, 48)),
             ("是否确认执行此操作？", 0.99, (850, 530, 400, 42)),
             ("确认", 0.998, (1039, 726, 90, 44))]
    v, m = no_click(plain, "ordinary prompt")
    assert v["status"] == "none" and m is None, (v, m)

    # Same warning/first clause only, without 请重新登录, is not enough.
    v, m = no_click(E80_HITS[:2] + E80_HITS[3:], "missing code")
    assert v["status"] == "uncertain" and v["reason"] == "missing_error_code", v
    assert m is not None and m["kind"] == "session_lost_uncertain" and m["click"] is None, m

    # Other error codes are never handled as error 80 (80 vs 81 vs 800).
    for bad in ("81", "800", "0"):
        hits = list(E80_HITS)
        hits[2] = ("错误码：" + bad, 0.999, (1010, 566, 150, 32))
        v, m = no_click(hits, "code " + bad)
        assert v["status"] == "uncertain" and v["reason"] == "other_error_code", (bad, v)
        assert v["error_code"] != 80 and m is not None and m["click"] is None, (bad, m)

    # Wrong title: ordinary 提示 is required.
    hits = list(E80_HITS); hits[0] = ("公告", 0.999, (690, 355, 92, 48))
    v, m = no_click(hits, "wrong title")
    assert v["reason"] == "missing_title", v

    # Missing one body clause (network fluctuation) is incomplete evidence.
    hits = list(E80_HITS); hits[1] = ("连接已断开，请重新登录", 0.998, (880, 530, 380, 42))
    v, m = no_click(hits, "missing clause")
    assert v["reason"] == "missing_message_clause" and "网络波动" in v["detail"], v

    # Other acknowledgement buttons are not substituted for exact 确认.
    for label in ("确定", "知道了", "OK", "取消", "退出", "重新连接"):
        hits = list(E80_HITS); hits[3] = (label, 0.998, (1039, 726, 90, 44))
        v, m = no_click(hits, "button " + label)
        assert v["reason"] == "missing_confirm_button", (label, v)
        assert m is not None and m["click"] is None, (label, m)

    # 确认 outside the modal button zone / too high / aligned to nowhere.
    for box, reason in [
        ((100, 726, 90, 44), "button_geometry"),     # side panel, far from column
        ((1039, 560, 90, 44), "button_geometry"),    # same column but above code
        ((300, 726, 90, 44), "button_geometry"),     # central-ish but wrong column
        ((1039, 150, 90, 44), "button_geometry"),    # title band
    ]:
        hits = list(E80_HITS); hits[3] = ("确认", 0.998, box)
        v, m = no_click(hits, "button geom " + str(box))
        assert v["status"] == "uncertain" and v["reason"] == reason, (box, v)
        assert m is not None and m["click"] is None, (box, m)

    # Two plausible 确认 targets in the same band are ambiguous -> no guess.
    hits = list(E80_HITS) + [("确认", 0.998, (1150, 726, 90, 44))]
    v, m = no_click(hits, "ambiguous confirm")
    assert v["reason"] == "ambiguous_button" and m["click"] is None, (v, m)

    # Low OCR confidence on ANY of the four anchors -> uncertain, never click.
    for idx, label in [(0, "标题"), (1, "正文"), (2, "错误码"), (3, "确认按钮")]:
        hits = [list(h) for h in E80_HITS]
        hits[idx][1] = 0.62
        v, m = no_click([tuple(h) for h in hits], "low " + label)
        assert v["status"] == "uncertain" and v["reason"] == "low_confidence", (label, v)
        assert label in v["detail"], (label, v)
        assert m is not None and m["click"] is None and m["button"] is None, (label, m)

    # Same words in the bottom battle-hint band are not a modal (no click).
    bottom = [(t, s, (x, 790 + i * 4, w, h)) for i, (t, s, (x, y, w, h)) in enumerate(E80_HITS)]
    v, m = no_click(bottom, "bottom band")
    assert v["status"] == "none" and m is None, (v, m)

    # Existing generic transient network dialog stays generic (regression).
    generic = [("网络连接已断开", 0.99, (750, 300, 430, 44)),
               ("请检查网络后重试", 0.98, (790, 370, 360, 30)),
               ("退出游戏", 0.98, (560, 610, 160, 44)),
               ("重新连接", 0.99, (850, 600, 220, 50))]
    g = match_network_dialog(generic, W, H)
    assert g is not None and g.get("kind") != "session_lost_error80", g
    assert g["evidence"] == "explicit_message" and g["button"] == "重新连接", g
    print("PASS non-target prompts, other codes/buttons/geometry/confidence and generic dialog separation")


# ============================================================ guard flows
def test_guard_normal_recovery_confirm_once_login_once_world_verified():
    clock = FakeClock()
    env = ScriptedEnv(clock)
    st = {"phase": "dialog", "next": None, "until": 0.0}
    st_delay = 0.8

    def script(s, now):
        p = st["phase"]
        if p == "delay" and now >= st["until"]:
            p = st["phase"] = st["next"]
        return {"dialog": E80_HITS, "login": LOGIN_HITS, "loading": LOADING_HITS,
                "world": WORLD_HITS}.get(p, [])

    def on_click(x, y, button):
        if (x, y) == E80_CLICK and st["phase"] == "dialog":
            st["next"], st["until"], st["phase"] = "login", clock.time() + st_delay, "delay"
        elif (x, y) == LOGIN_CLICK and st["phase"] == "login":
            st["next"], st["until"], st["phase"] = "world", clock.time() + 0.5, "delay"

    env.script, env.on_click = script, on_click
    exc, guard, logs, live = run_guard(env)
    assert isinstance(exc, NetworkReloginRecovered), (type(exc), exc and getattr(exc, "detail", ""))
    assert exc.code == "network_relogin_recovered"
    assert exc.info["error_code"] == 80 and exc.info["world_confirmed"] is True, exc.info
    assert exc.info["confirms"] == 1 and exc.info["relogin_clicks"] == 1 and exc.info["monthly_clicks"] == 0
    assert [(c[0], c[1], c[2]) for c in env.clicks] == [E80_CLICK + ("left",), LOGIN_CLICK + ("left",)], env.clicks
    t_confirm = env.clicks[0][3]
    t_login = env.clicks[1][3]
    assert t_login - t_confirm >= st_delay, (t_confirm, t_login)
    assert live.presses == [], live.presses
    assert guard.tripped and guard.abort is exc and guard.session_relogin_successes == 1
    assert guard.session_lost_events == 1 and guard.session_confirms == 1
    assert guard.session_page_clicks == 1 and guard.session_monthly_clicks == 0
    assert guard.session_relogin_failures == 0 and guard.network_failures == 0
    assert guard.network_clicks == 1 and guard.network_recoveries == 1 and guard.network_epoch == 1
    assert guard.network_outage_started is None
    text = "\n".join(logs)
    for needle in ("检测到错误码 80 断线提示", "本次提示仅点 1 次", "断线提示已消失",
                   "已核实离开断线弹窗并到达登录页", "重新登录：点击登录页 「登入」",
                   "断线自动恢复成功：已确认回到游戏世界", "原任务停止"):
        assert needle in text, (needle, text)
    # Recovery is not declared at click time: the success log comes only after
    # the two stable world reads; the disappearance log explicitly says not yet.
    assert text.index("断线提示已消失") < text.index("已核实离开断线弹窗")
    assert text.index("已核实离开断线弹窗") < text.index("重新登录：点击登录页")
    assert text.index("重新登录：点击登录页") < text.index("断线自动恢复成功")
    assert "尚未计为恢复成功" in text
    # Tripped proxy refuses further input without touching the game.
    n = len(env.clicks)
    live2 = GuardedLive(live, guard)
    try:
        live2.text()
        raise AssertionError("tripped guard must keep raising")
    except NetworkReloginRecovered:
        pass
    assert len(env.clicks) == n
    print("PASS guard: confirm once -> stable login page -> click 登入 -> two world reads -> recovered abort")


def test_guard_title_then_login_with_monthly_prompts():
    clock = FakeClock()
    env = ScriptedEnv(clock)
    st = {"phase": "dialog", "until": 0.0, "next": None}

    def script(s, now):
        p = st["phase"]
        if p == "delay" and now >= st["until"]:
            p = st["phase"] = st["next"]
        return {"dialog": E80_HITS, "title": TITLE_HITS, "login": LOGIN_HITS,
                "legend": LEGEND_HITS, "reward": REWARD_HITS, "world": WORLD_HITS}.get(p, [])

    def go(name, delay):
        st["next"], st["until"], st["phase"] = name, clock.time() + delay, "delay"

    def onclick(x, y, button):
        p = st["phase"]
        if p == "dialog" and (x, y) == E80_CLICK:
            go("title", 0.4)
        elif p == "title" and (x, y) == TITLE_CLICK:
            go("login", 0.4)
        elif p == "login" and (x, y) == LOGIN_CLICK:
            go("legend", 0.4)
        elif p == "legend" and (x, y) == LEGEND_CLICK:
            go("reward", 0.2)
        elif p == "reward" and (x, y) == REWARD_CLICK:
            go("world", 0.5)

    env.script, env.on_click = script, onclick
    exc, guard, logs, _live = run_guard(env)
    assert isinstance(exc, NetworkReloginRecovered), (type(exc), exc and getattr(exc, "detail", ""))
    assert [(c[0], c[1], c[2]) for c in env.clicks] == [
        E80_CLICK + ("left",), TITLE_CLICK + ("left",), LOGIN_CLICK + ("left",),
        LEGEND_CLICK + ("left",), REWARD_CLICK + ("left",),
    ], env.clicks
    assert exc.info == {"error_code": 80, "confirms": 1, "relogin_clicks": 2,
                        "monthly_clicks": 2, "world_confirmed": True, "screen": "world"}, exc.info
    assert guard.session_confirms == 1 and guard.session_page_clicks == 2 and guard.session_monthly_clicks == 2
    assert guard.session_relogin_successes == 1 and guard.session_relogin_failures == 0
    text = "\n".join(logs)
    for needle in ("到达标题页", "点击标题画面中央", "到达登录页", "点击登录页 「登入」",
                   "月卡图例", "月卡奖励页", "已确认回到游戏世界"):
        assert needle in text, (needle, text)
    # Title click happens only after two stable title reads and targets the
    # actual OCR box of CLICK TO START.
    assert TITLE_CLICK == (769, 470)
    print("PASS guard: title click -> 登入 -> two-stage monthly prompts -> world confirmation")


def test_guard_repeated_disconnect_bounded_and_cooldown():
    def build(mode):
        clock = FakeClock()
        env = ScriptedEnv(clock)
        st = {"phase": "dialog", "until": 0.0, "login_since": None, "confirms": 0}

        def script(s, now):
            p = st["phase"]
            if p == "dialog":
                return E80_HITS
            if p == "delay":
                if now >= st["until"]:
                    st["phase"] = "login"
                    st["login_since"] = now
                    return LOGIN_HITS
                return []
            if p == "login":
                if (mode == "always_returns" or st["confirms"] < 2) and now - st["login_since"] >= 0.2:
                    st["phase"] = "dialog"
                    return E80_HITS
                return LOGIN_HITS
            if p == "world_delay":
                if now >= st["until"]:
                    st["phase"] = "world"
                else:
                    return LOADING_HITS
            return WORLD_HITS if p == "world" else []

        def onclick(x, y, button):
            p = st["phase"]
            if p == "dialog" and (x, y) == E80_CLICK:
                st["confirms"] += 1
                st["phase"], st["until"] = "delay", clock.time() + 0.4
            elif p == "login" and (x, y) == LOGIN_CLICK:
                st["phase"], st["until"] = "world_delay", clock.time() + 0.8

        env.script, env.on_click = script, onclick
        return env, st

    kw = dict(network_timeout=30.0, network_click_cooldown=2.0,
              network_confirm_timeout=4.0, network_transition_timeout=5.0,
              network_relogin_timeout=15.0)
    env, st = build("two_then_world")
    exc, guard, logs, _ = run_guard(env, **kw)
    assert isinstance(exc, NetworkReloginRecovered), (type(exc), exc and getattr(exc, "detail", ""))
    assert [(c[0], c[1], c[2]) for c in env.clicks] == [
        E80_CLICK + ("left",), E80_CLICK + ("left",), LOGIN_CLICK + ("left",)], env.clicks
    c1, c2, login_click = env.clicks
    assert c2[3] - c1[3] >= 2.0 - 1e-6, (c1, c2)
    assert login_click[3] - c2[3] >= 0.4, (c2, login_click)
    assert st["confirms"] == 2 and exc.info["confirms"] == 2 and exc.info["relogin_clicks"] == 1
    assert guard.session_confirms == 2 and guard.session_page_clicks == 1
    assert guard.session_relogin_successes == 1 and guard.session_relogin_failures == 0
    assert guard.network_clicks == 2 and guard.network_recoveries == 1
    text = "\n".join(logs)
    assert "已核实离开断线弹窗并到达登录页" in text, text
    assert text.count("断线提示（错误码80）：点击「确认」") == 2, text

    env2, st2 = build("always_returns")
    exc2, guard2, logs2, _ = run_guard(env2, **kw)
    assert isinstance(exc2, NetworkRepeatedDisconnect), (type(exc2), exc2 and exc2.code)
    assert isinstance(exc2, NetworkUnavailable) and exc2.code == "network_repeated_disconnect"
    assert [(c[0], c[1], c[2]) for c in env2.clicks] == [E80_CLICK + ("left",)] * 2, env2.clicks
    assert env2.clicks[1][3] - env2.clicks[0][3] >= 2.0 - 1e-6, env2.clicks
    assert st2["confirms"] == 2 and guard2.session_confirms == 2 and guard2.session_page_clicks == 0
    assert guard2.session_relogin_successes == 0 and guard2.session_relogin_failures == 1
    assert guard2.network_failures == 1 and guard2.tripped
    text2 = "\n".join(logs2)
    assert "确认点击已达上限 2/2 次" in exc2.detail and "网络仍不稳定" in exc2.detail, exc2.detail
    assert "重新登录：点击" not in text2, text2
    print("PASS guard: second disconnect handled after cooldown; endless prompt stops at 2 confirms")


def test_guard_single_confirm_when_dialog_stays_and_transition_failures():
    clock = FakeClock()
    env = ScriptedEnv(clock)
    env.script = lambda s, now: E80_HITS
    exc, guard, logs, _ = run_guard(env, network_timeout=20.0, network_confirm_timeout=5.0)
    assert isinstance(exc, NetworkPromptUnconfirmed) and exc.code == "network_prompt_unconfirmed", exc
    assert [(c[0], c[1], c[2]) for c in env.clicks] == [E80_CLICK + ("left",)], env.clicks
    assert guard.session_confirms == 1 and guard.session_page_clicks == 0
    assert guard.session_relogin_successes == 0 and guard.session_relogin_failures == 1
    assert "不重复点击" in exc.detail and "弹窗仍在" in exc.detail, exc.detail
    assert clock.time() - 1000.0 >= 5.0, clock.time()
    assert any("不重复点击" in l for l in logs)

    # Blank/loading only after confirm -> bounded transition timeout, no extra clicks.
    for label, after in [("blank", []), ("unknown", [("公告", 0.99, (700, 300, 100, 40)),
                                                     ("活动列表", 0.99, (700, 400, 160, 40))]),
                         ("loading", LOADING_HITS)]:
        clock = FakeClock()
        env = ScriptedEnv(clock)
        st = {"phase": "dialog"}

        def script(s, now, st=st, after=after):
            return E80_HITS if st["phase"] == "dialog" else list(after)

        def onclick(x, y, b, st=st):
            if (x, y) == E80_CLICK:
                st["phase"] = "after"

        env.script, env.on_click = script, onclick
        exc, guard, logs, _ = run_guard(env, network_transition_timeout=2.0, network_timeout=15.0)
        assert isinstance(exc, NetworkTransitionTimeout) and exc.code == "network_transition_timeout", (label, exc)
        assert [(c[0], c[1], c[2]) for c in env.clicks] == [E80_CLICK + ("left",)], (label, env.clicks)
        assert guard.session_confirms == 1 and guard.session_page_clicks == 0
        assert guard.session_relogin_failures == 1 and guard.tripped
        assert "未核实到登录/标题" in exc.detail and "未点击未知或过渡画面" in exc.detail, (label, exc.detail)
        assert clock.time() - 1000.0 >= 2.0, (label, clock.time())
    print("PASS guard: stuck dialog single confirm + blank/unknown/loading transition timeouts")


def test_guard_manual_pages_need_human_without_clicks():
    cases = [
        ("server_select", [("选择服务器", 0.99, (720, 360, 180, 36)),
                           ("服务器列表", 0.99, (720, 420, 180, 36)),
                           ("登录游戏", 0.99, (760, 620, 200, 44))], "选择服务器"),
        ("title_with_server", [("选择服务器", 0.99, (760, 360, 200, 36)),
                               ("登录游戏", 0.99, (760, 620, 200, 44))], "选择服务器"),
        ("update_popup", [("更新已完成，请重新启动游戏", 0.99, (600, 300, 500, 40)),
                          ("确认", 0.99, (1039, 726, 90, 44))], "更新已完成"),
    ]
    for name, after, reason in cases:
        clock = FakeClock()
        env = ScriptedEnv(clock)
        st = {"phase": "dialog"}

        def script(s, now, st=st, after=after):
            return E80_HITS if st["phase"] == "dialog" else list(after)

        def onclick(x, y, b, st=st):
            if (x, y) == E80_CLICK:
                st["phase"] = "after"

        env.script, env.on_click = script, onclick
        exc, guard, logs, _ = run_guard(env, network_timeout=15.0)
        assert isinstance(exc, NetworkSessionLost) and exc.code == "network_relogin_required", (name, exc)
        assert [(c[0], c[1], c[2]) for c in env.clicks] == [E80_CLICK + ("left",)], (name, env.clicks)
        assert guard.session_confirms == 1 and guard.session_page_clicks == 0
        assert guard.session_relogin_successes == 0 and guard.session_relogin_failures == 1
        assert reason in exc.detail and ("人工" in exc.detail or "请人工" in exc.detail), (name, exc.detail)
        assert any("人工" in l for l in logs), (name, logs)
    print("PASS guard: server-select / update screens stop as manual, only the confirm click was sent")


def test_guard_login_timeout_click_budget_and_no_safe_button():
    clock = FakeClock()
    env = ScriptedEnv(clock)
    st = {"phase": "dialog"}

    def script(s, now):
        return E80_HITS if st["phase"] == "dialog" else LOGIN_HITS

    def onclick(x, y, b):
        if (x, y) == E80_CLICK:
            st["phase"] = "login"
        # Successful-looking login click deliberately does nothing.

    env.script, env.on_click = script, onclick
    exc, guard, logs, _ = run_guard(
        env, network_timeout=30.0, relogin_click_cooldown=1.0,
        relogin_max_clicks=3, network_relogin_timeout=12.0)
    assert isinstance(exc, NetworkReloginTimeout) and isinstance(exc, NetworkSessionLost), exc
    assert exc.code == "network_relogin_timeout"
    assert [(c[0], c[1], c[2]) for c in env.clicks] == [E80_CLICK + ("left",)] + [LOGIN_CLICK + ("left",)] * 3, env.clicks
    assert env.clicks[1][3] - env.clicks[0][3] >= 0.4, env.clicks   # wait for stable login page
    gaps = [env.clicks[i + 1][3] - env.clicks[i][3] for i in range(1, len(env.clicks) - 1)]
    assert len(gaps) == 2 and all(g >= 1.0 - 1e-6 for g in gaps), gaps
    assert guard.session_confirms == 1 and guard.session_page_clicks == 3
    assert guard.session_relogin_successes == 0 and guard.session_relogin_failures == 1
    assert "已达上限 3/3" in exc.detail and "停止所有输入" in exc.detail, exc.detail
    assert "重新登录：点击登录页" in "\n".join(logs)

    # Login markers present but OCR missed the exact 登入 label: never fall
    # back to a center click (that fallback is launch-only historical behavior).
    for name, login_hits in [
        ("missing_exact_button", [("请先登录", 0.99, (1300, 60, 150, 30)),
                                  ("退出", 0.99, (1330, 780, 80, 30))]),
        ("literal_relogin_button", [("重新登录", 0.99, (620, 500, 260, 50)),
                                    ("退出", 0.99, (1330, 780, 80, 30))]),
    ]:
        clock = FakeClock()
        env = ScriptedEnv(clock)
        st = {"phase": "dialog"}

        def script2(s, now, st=st, login_hits=login_hits):
            return E80_HITS if st["phase"] == "dialog" else list(login_hits)

        def onclick2(x, y, b, st=st):
            if (x, y) == E80_CLICK:
                st["phase"] = "login"

        env.script, env.on_click = script2, onclick2
        exc, guard, logs, _ = run_guard(
            env, network_timeout=12.0, network_relogin_timeout=2.5,
            relogin_click_cooldown=0.8, relogin_max_clicks=4)
        assert isinstance(exc, NetworkReloginTimeout), (name, type(exc), exc and exc.detail)
        assert exc.code == "network_relogin_timeout"
        assert [(c[0], c[1], c[2]) for c in env.clicks] == [E80_CLICK + ("left",)], (name, env.clicks)
        assert guard.session_confirms == 1 and guard.session_page_clicks == 0
        assert guard.session_relogin_failures == 1 and guard.tripped
        assert "最后画面" in exc.detail and "停止所有输入" in exc.detail, (name, exc.detail)
        assert "请先登录" in exc.detail or "重新登录" in exc.detail, (name, exc.detail)
    print("PASS guard: login click budget/timeout; missing exact 登入 or literal 重新登录 gets zero clicks")


def test_guard_uncertain_recognition_zero_clicks():
    cases = []
    low = [list(h) for h in E80_HITS]; low[1][1] = 0.55
    cases.append(("low_confidence", [tuple(h) for h in low], "low_confidence"))
    code = list(E80_HITS); code[2] = ("错误码：81", 0.999, (1010, 566, 150, 32))
    cases.append(("other_code", code, "other_error_code"))
    btn = list(E80_HITS); btn[3] = ("确定", 0.999, (1039, 726, 90, 44))
    cases.append(("other_button", btn, "missing_confirm_button"))
    geom = list(E80_HITS); geom[3] = ("确认", 0.999, (180, 726, 90, 44))
    cases.append(("bad_geometry", geom, "button_geometry"))
    for name, hits, reason in cases:
        clock = FakeClock()
        env = ScriptedEnv(clock)
        env.script = lambda s, now, hits=hits: list(hits)
        exc, guard, logs, live = run_guard(env)
        assert isinstance(exc, NetworkDisconnectUnconfirmed), (name, type(exc), exc and exc.code)
        assert exc.code == "network_disconnect_unconfirmed" and isinstance(exc, NetworkUnavailable)
        assert env.clicks == [] and live.presses == [], (name, env.clicks, live.presses)
        assert exc.info.get("reason") == reason, (name, exc.info)
        assert guard.session_confirms == 0 and guard.network_clicks == 0
        assert guard.session_relogin_successes == 0 and guard.session_relogin_failures == 1
        assert guard.network_failures == 1 and guard.tripped
        text = "\n".join(logs)
        assert "识别不充分" in text and "未发送任何点击/按键" in text, (name, text)
        assert "停止当前任务" in exc.detail, (name, exc.detail)
    print("PASS guard: low-confidence / other-code / other-button / bad-geometry -> zero clicks, explicit stop")


# ============================================================ recorded live page sequence
# Raw OCR lines/boxes recorded during the authorised human click session
# 2026-12-30 21:30:51–21:32:05 (1920x1080 secondary-monitor game client).
# Only text/geometry are kept; no live process or network is used by this test.
LIVE_LOGIN_HITS = [
    ("登入", 1.0, (1827, 218, 54, 35)), ("版本号：1.0.1.21", 1.0, (36, 996, 143, 23)),
    ("退出", 1.0, (1828, 990, 52, 30)),
]
LIVE_RESOURCE_HITS_DOT = [
    ("正在检查资源完整性·", 0.98, (862, 907, 179, 26)), ("0.46%", 1.0, (920, 938, 83, 30)),
    ("版本号：1.0.1.21", 1.0, (36, 996, 143, 23)), ("13/2803", 1.0, (915, 991, 93, 30)),
]
LIVE_RESOURCE_HITS_PLAIN = [
    ("正在检查资源完整性", 1.0, (861, 909, 178, 23)), ("28.65%", 1.0, (918, 940, 87, 27)),
    ("版本号：1.0.1.21", 1.0, (36, 996, 143, 23)), ("803/2803", 1.0, (908, 993, 106, 26)),
]
LIVE_TITLE_HITS = [
    ("新", 1.0, (1864, 202, 24, 20)), ("公告", 1.0, (1837, 259, 54, 34)),
    ("设置", 1.0, (1838, 361, 52, 31)), ("白银之城", 0.8, (756, 433, 386, 130)),
    ("登出", 1.0, (1838, 460, 51, 33)), ("修复", 1.0, (1835, 560, 56, 33)),
    ("CLICKTOSTART", 0.99, (749, 748, 425, 30)), ("Asia", 1.0, (935, 874, 51, 28)),
    ("退出", 1.0, (1835, 981, 55, 32)), ("版本号：1.0.1.21", 1.0, (39, 1012, 176, 25)),
]


def test_recorded_live_resource_integrity_is_transition_then_title_click():
    # A human clicked 确认 before the monitor started.  First observed frame was
    # already the game login page with 登入/退出; later frames were the transient
    # resource-integrity progress, then the title page.  These recorded OCR
    # lines drive the production classifiers directly.
    login = classify_recovery_screen(LIVE_LOGIN_HITS, 1920, 1080)
    assert login["kind"] == "login" and login["label"] == "登入" and login["button_found"], login
    assert login["click"] == (1854, 235), login                   # real 登入 hit centre
    for hits in (LIVE_RESOURCE_HITS_DOT, LIVE_RESOURCE_HITS_PLAIN):
        res = classify_recovery_screen(hits, 1920, 1080)
        assert res["kind"] == "transition" and res["click"] is None, res
        assert res["reason"] == "检查资源完整性", res
    title = classify_recovery_screen(LIVE_TITLE_HITS, 1920, 1080)
    # Recorded prompt box (749,748,425,30) → centre (961.5,763); do not use the
    # legacy 55%-height fallback (960,594), which is above the real prompt.
    assert title["kind"] == "title" and title["click"] == (961, 763), title
    assert "CLICK" in title["label"], title
    # OCR variants seen live: joined words, missing leading C, and split tokens.
    for token, box in [("CLICKTOSTART", (751, 749, 426, 29)),
                       ("LICKTOSTART", (773, 749, 398, 28)),
                       ("KTOSTART", (884, 750, 287, 26))]:
        v = classify_recovery_screen([("白银之城", 0.8, (750, 430, 390, 135)),
                                      (token, 0.99, box)], 1920, 1080)
        cx = box[0] + box[2] // 2
        cy = box[1] + box[3] // 2
        assert v["kind"] == "title" and v["click"] == (cx, cy), (token, v)
    # The animated title really produced logo misreads (中/门/凸/白銀) together
    # with LICKTOSTART; the prompt token alone must keep the page as `title`.
    for logo in ("中银之城", "门银之城", "凸银之城", "白銀之城"):
        v = classify_recovery_screen([(logo, 0.80, (754, 429, 390, 136)),
                                      ("LICKTOSTART", 0.99, (773, 749, 398, 28)),
                                      ("Asia", 1.0, (935, 874, 52, 28)),
                                      ("退出", 1.0, (1835, 981, 56, 32))], 1920, 1080)
        assert v["kind"] == "title" and v["click"] == (972, 763), (logo, v)
        assert v["click"] != (960, 594), v
    # If the prompt line itself was missed, keep the launch-compatible centre
    # fallback for a recognised 白银之城 title-only frame.
    fallback = classify_recovery_screen([("白银之城", 0.95, (800, 280, 200, 60))], 1920, 1080)
    assert fallback["kind"] == "title" and fallback["click"] == (960, 594), fallback
    # A genuine update/restart notice still stays in the manual `update` class.
    upd = classify_recovery_screen([("更新已完成，请重新启动游戏", 0.99, (700, 300, 520, 40)),
                                   ("确认", 0.99, (900, 700, 80, 30))], 1920, 1080)
    assert upd["kind"] == "update" and upd["click"] is None, upd

    # Guard replay of the real order: dialog → 确认 → 登入 page → resource
    # integrity progress → title → verify world.  Before the fix the progress
    # page was misclassified as a blocking update and stopped manual.
    clock = FakeClock()
    env = ScriptedEnv(clock)
    st = {"phase": "dialog", "until": 0.0, "resource_at": None, "next": None}

    def script(s, now):
        p = st["phase"]
        if p == "dialog":
            return E80_HITS
        if p == "delay":
            if now >= st["until"]:
                p = st["phase"] = st["next"]
            else:
                return []
        if p == "login":
            return LOGIN_HITS
        if p == "resource":
            if now - st["resource_at"] < 6.0:
                pct = min(100.0, (now - st["resource_at"]) / 6.0 * 100.0)
                return [("正在检查资源完整性", 0.99, (861, 909, 178, 23)),
                        (f"{pct:.2f}%", 0.99, (918, 940, 87, 27)),
                        ("版本号：1.0.1.21", 0.99, (36, 996, 143, 23)),
                        ("803/2803", 0.99, (908, 993, 106, 26))]
            st["phase"] = "title"
            return TITLE_HITS
        if p == "title":
            return TITLE_HITS
        return WORLD_HITS if p == "world" else []

    def onclick(x, y, button):
        p = st["phase"]
        if p == "dialog" and (x, y) == E80_CLICK:
            st["next"], st["until"], st["phase"] = "login", clock.time() + 0.4, "delay"
        elif p == "login" and (x, y) == LOGIN_CLICK:
            st["phase"], st["resource_at"] = "resource", clock.time()
        elif p == "title" and (x, y) == TITLE_CLICK:
            st["next"], st["until"], st["phase"] = "world", clock.time() + 0.5, "delay"

    env.script, env.on_click = script, onclick
    exc, guard, logs, _ = run_guard(env)
    assert isinstance(exc, NetworkReloginRecovered), (type(exc), exc and getattr(exc, "detail", ""))
    assert [(c[0], c[1], c[2]) for c in env.clicks] == [
        E80_CLICK + ("left",), LOGIN_CLICK + ("left",), TITLE_CLICK + ("left",)], env.clicks
    assert exc.info["confirms"] == 1 and exc.info["relogin_clicks"] == 2 and exc.info["monthly_clicks"] == 0, exc.info
    assert guard.session_page_clicks == 2 and guard.session_relogin_successes == 1 and guard.session_relogin_failures == 0
    assert guard.tripped is True
    t_login, t_title = env.clicks[1][3], env.clicks[2][3]
    assert t_title - t_login >= 6.0, (t_login, t_title)      # waited through the whole progress phase
    text = "\n".join(logs)
    for needle in ("到达登录页", "到达标题页", "点击标题画面中央", "已确认回到游戏世界"):
        assert needle in text, (needle, text)
    assert "需要人工" not in text and "network_relogin_required" not in text, text
    print("PASS recorded live sequence: 登入/退出 -> 检查资源完整性(自动进度) -> CLICK TO START; guard waits and title-clicks")


# ============================================================ task integration
def test_autofight_integration_releases_attack_and_stops_after_world_restore():
    clock = FakeClock()
    env = ScriptedEnv(clock)
    env.frame_arr = ZERO_FRAME
    env.presses = []
    env.mouse = []
    st = {"phase": "combat", "injected": False, "until": 0.0, "inject_at": clock.time() + 0.8}

    def script(s, now):
        p = st["phase"]
        if p == "combat":
            if not st["injected"] and now >= st["inject_at"]:
                st["injected"] = True
                st["phase"] = "dialog"
                return E80_HITS
            return COMBAT_HITS
        if p == "dialog":
            return E80_HITS
        if p == "delay":
            if now >= st["until"]:
                st["phase"] = st["next"]
                p = st["next"]
            else:
                return []
        if p == "login":
            return LOGIN_HITS
        if p == "world":
            return WORLD_HITS
        if p == "loading":
            return LOADING_HITS
        return []

    def onclick(x, y, button):
        if button != "left":
            return
        if st["phase"] == "dialog" and (x, y) == E80_CLICK:
            st["next"], st["until"], st["phase"] = "login", clock.time() + 0.6, "delay"
        elif st["phase"] == "login" and (x, y) == LOGIN_CLICK:
            st["next"], st["until"], st["phase"] = "loading", clock.time() + 0.5, "loading"
            st["loading_began"] = clock.time()

    env.script, env.on_click = script, onclick
    # Loading turns into world on a later read.
    base_hits = env.hits

    def hits_with_loading_end():
        if st["phase"] == "loading" and clock.time() >= st["until"]:
            st["phase"] = "world"
        return base_hits()

    env.hits = hits_with_loading_end

    def w32_down(button="left"):
        env.mouse.append(("down", button, round(clock.time(), 4)))

    def w32_up(button="left"):
        env.mouse.append(("up", button, round(clock.time(), 4)))

    class Actions:
        def frame(self, focus=True):
            return ZERO_FRAME

        def texts(self, frame=None, region=None):
            return env.hits()

    class Game:
        def frame(self, focus=True):
            return ZERO_FRAME

        def click(self, x, y, button="left", settle=0.0):
            return env.click(x, y, button)

        def press(self, key, delay=0.05):
            env.presses.append((key, round(clock.time(), 4)))

        def key_down(self, key):
            env.presses.append((key + "_down", round(clock.time(), 4)))

        def key_up(self, key):
            env.presses.append((key + "_up", round(clock.time(), 4)))

    guard = LiveGuard(clock=clock, log=lambda *a: None)
    af = afmod.AutoFight(Game(), log=lambda *a: None, guard=guard, simple_mode=True)
    af.a = Actions()
    with mock.patch.object(afmod.time, "time", clock.time), \
            mock.patch.object(afmod.time, "sleep", clock.sleep), \
            mock.patch.object(afmod.w32, "mouse_down", side_effect=w32_down), \
            mock.patch.object(afmod.w32, "mouse_up", side_effect=w32_up):
        res = af.run_simple(max_seconds=120.0, claim=False, approach=False)
    assert res == "network_relogin_recovered", (res, af.last_abort and af.last_abort.detail)
    assert isinstance(af.last_abort, NetworkReloginRecovered) and guard.tripped
    assert st["phase"] == "world" and guard.session_relogin_successes == 1
    left_clicks = [c for c in env.clicks if c[2] == "left"]
    assert [(c[0], c[1]) for c in left_clicks] == [E80_CLICK, LOGIN_CLICK], left_clicks
    t_confirm = left_clicks[0][3]
    # Attack hold was released for the guard before 确认, and never re-armed.
    assert any(ev[0] == "up" and ev[2] <= t_confirm for ev in env.mouse), env.mouse
    assert not any(ev[0] == "down" and ev[2] > t_confirm for ev in env.mouse), env.mouse
    assert env.mouse[-1][0] == "up", env.mouse
    assert not any(p[1] > t_confirm for p in env.presses), env.presses
    assert "原任务上下文已因登出中断" in af.last_abort.detail, af.last_abort.detail
    assert "未继续其攻击" in af.last_abort.detail and af.last_abort.info["world_confirmed"] is True
    print("PASS AutoFight: error-80 mid-combat releases attack -> confirm -> relogin -> world; old fight not resumed")


class _LaunchClock:
    def __init__(self, start=1000.0):
        self.now = float(start)

    def time(self):
        return self.now

    def sleep(self, seconds):
        if seconds and seconds > 0:
            self.now += float(seconds)


def _run_launch_error80(hits_for, on_client_click, clock=None):
    clock = clock or _LaunchClock()
    logs = []
    clicks = []

    class W32:
        def client_rect(self, _hwnd):
            return (100, 50, W, H)

        def is_foreground(self, _hwnd):
            return True

        def set_foreground(self, _hwnd):
            return True

        def capture(self, _x, _y, _w, _h):
            return ZERO_FRAME.copy()

        def click(self, x, y):
            clicks.append((int(x), int(y)))
            on_client_click(int(x) - 100, int(y) - 50)

    old_time = launch.time
    if hasattr(launch.main, "_last_click"):
        delattr(launch.main, "_last_click")
    try:
        with tempfile.TemporaryDirectory(prefix="csp-e80-launch-") as tmp:
            with mock.patch.object(launch, "time", clock), \
                    mock.patch.object(launch, "w32", W32()), \
                    mock.patch.object(launch, "game_hwnd", return_value=4321), \
                    mock.patch.object(launch, "ocr_hits", side_effect=lambda _img: list(hits_for())), \
                    mock.patch.object(launch, "log", side_effect=lambda msg: logs.append(str(msg))), \
                    mock.patch.object(launch, "SHOT", tmp), \
                    mock.patch.object(launch._stop, "is_set", return_value=False), \
                    mock.patch("sc.vision.TemplateBank.find", return_value=None):
                ok = bool(launch.main())
        return ok, clicks, logs, clock.now - 1000.0
    finally:
        if hasattr(launch.main, "_last_click"):
            delattr(launch.main, "_last_click")
        launch.time = old_time


def test_launch_main_error80_recovers_and_failed_relogin_stops():
    for mode in ("success", "login_timeout"):
        clock = _LaunchClock()
        st = {"phase": "dialog", "until": 0.0, "next": None}

        def hits_for():
            p = st["phase"]
            if p == "delay" and clock.time() >= st["until"]:
                p = st["phase"] = st["next"]
            return {"dialog": E80_HITS, "login": LOGIN_HITS, "world": WORLD_HITS}.get(p, [])

        def onclick(cx, cy):
            if st["phase"] == "dialog" and (cx, cy) == E80_CLICK:
                st["next"], st["until"], st["phase"] = "login", clock.time() + 0.5, "delay"
            elif mode == "success" and st["phase"] == "login" and (cx, cy) == LOGIN_CLICK:
                st["next"], st["until"], st["phase"] = "world", clock.time() + 0.5, "delay"

        ok, clicks, logs, elapsed = _run_launch_error80(hits_for, onclick, clock=clock)
        text = "\n".join(logs)
        if mode == "success":
            assert ok is True, text
            assert clicks == [(100 + E80_CLICK[0], 50 + E80_CLICK[1]),
                              (100 + LOGIN_CLICK[0], 50 + LOGIN_CLICK[1])], clicks
            assert "检测到错误码 80 断线提示" in text and "断线自动恢复已确认进入游戏世界" in text, text
            assert "更新弹窗" not in text and "标题画面点击" not in text
            assert "已核实离开断线弹窗并到达登录页" in text and "已确认回到游戏世界" in text
            assert elapsed < 30.0, elapsed
        else:
            assert ok is False, text
            assert [(x - 100, y - 50) for x, y in clicks] == [E80_CLICK] + [LOGIN_CLICK] * 4, clicks
            assert "断线自动恢复未完成（network_relogin_timeout）" in text, text
            assert st["phase"] != "world" and elapsed < 60.0, (st, elapsed)
    # Partial/low-confidence launch frame: no click, immediate honest failure.
    bad = [list(h) for h in E80_HITS]; bad[1][1] = 0.5
    ok, clicks, logs, elapsed = _run_launch_error80(lambda: [tuple(h) for h in bad], lambda x, y: None)
    assert ok is False and clicks == [], (ok, clicks)
    text = "\n".join(logs)
    assert "network_disconnect_unconfirmed" in text and "识别不充分" in text, text
    assert elapsed < 1.0, elapsed
    print("PASS launch.main: error-80 auto relogin returns True only at world; timeout/uncertain stop with no blind clicks")


def test_runner_reports_recovered_world_and_skips_later_steps():
    logs, events = [], []

    class Ctx:
        def __init__(self):
            self.game = mock.Mock()
            self.game.alive = True

        def get_game(self):
            return self.game

        def close_game(self):
            raise AssertionError("later close_game step must not run after recovered abort")

    fake_res = {
        "ok": False, "status": "network_relogin_recovered", "error": "network_relogin_recovered",
        "detail": "network_relogin_recovered: 已确认回到游戏世界；原任务上下文已中断，请重新发起任务",
        "settled": False, "partial_settled": False, "weekly_before": 0, "weekly_after": None,
        "rooms_cleared": 0, "rewards": [], "elapsed": 3.0, "runs": [],
    }
    plan = {"hotel": True, "end": True, "end_sub": {"close_game": True, "close_script": False}}
    old = os.environ.get("CSP_NO_TASK_LOG")
    os.environ["CSP_NO_TASK_LOG"] = "1"
    try:
        r = runner.DailyRunner(Ctx(), plan, log=logs.append, emit=events.append)
        with mock.patch.object(r, "_ensure_world", return_value=True), \
                mock.patch("tasks.hotel.run_hotel", return_value=fake_res), \
                mock.patch.object(r, "_write_report", return_value="mem-report"):
            report = r.run()
    finally:
        if old is None:
            os.environ.pop("CSP_NO_TASK_LOG", None)
        else:
            os.environ["CSP_NO_TASK_LOG"] = old
    assert report["ok"] is False and report["abort"] == "network_relogin_recovered", report
    assert report["network_error"] == "network_relogin_recovered" and report["network_restored"] is True, report
    assert report["close_script"] is False and report["cleanup_world"] is False, report
    hotel_ev = [e for e in report["results"] if e.get("type") == "result" and e.get("id") == "hotel"][-1]
    assert hotel_ev["status"] == "fail" and "已自动重新登录并确认回到游戏世界" in hotel_ev["actual"], hotel_ev
    assert "等待外部 watchdog" not in hotel_ev["actual"], hotel_ev
    assert not any(e.get("id") == "end.close_game" for e in report["results"]), report["results"]
    done = [e for e in events if e.get("type") == "done"][-1]
    assert done["abort"] == "network_relogin_recovered" and done.get("network_restored") is True, done
    assert "已自动重新登录并确认回到世界" in done["summary"] and "等待 watchdog" not in done["summary"], done
    text = "\n".join(str(x) for x in logs)
    assert "网络恢复状态 network_relogin_recovered" in text and "原任务上下文已中断" in text, text
    assert any("network_relogin_recovered" in str(x) for x in logs)
    print("PASS runner: recovered-world state reported honestly, later close_game step skipped, no misleading watchdog text")


def main():
    tests = [
        test_real_fixture_ocr_and_recorded_full_frame_geometry,
        test_target_variants_and_split_lines,
        test_non_target_and_uncertain_never_expose_click,
        test_guard_normal_recovery_confirm_once_login_once_world_verified,
        test_guard_title_then_login_with_monthly_prompts,
        test_guard_repeated_disconnect_bounded_and_cooldown,
        test_guard_single_confirm_when_dialog_stays_and_transition_failures,
        test_guard_manual_pages_need_human_without_clicks,
        test_guard_login_timeout_click_budget_and_no_safe_button,
        test_guard_uncertain_recognition_zero_clicks,
        test_recorded_live_resource_integrity_is_transition_then_title_click,
        test_autofight_integration_releases_attack_and_stops_after_world_restore,
        test_launch_main_error80_recovers_and_failed_relogin_stops,
        test_runner_reports_recovered_world_and_skips_later_steps,
    ]
    for t in tests:
        t()
        print("  ok", t.__name__)
    print(f"ALL PASS disconnect error80 offline ({len(tests)} groups)")


if __name__ == "__main__":
    main()
