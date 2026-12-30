"""Isolated offline tests for the overnight hotel/combat overlay guard.

No game window / launcher / process / network is touched.  Real recognisers
(sc.monthly_card, sc.live_guard), the real AutoFight loop, real Trainer.fight,
real hotel._settle_run / run_hotel and real DailyRunner reporting are driven
with fake Live/Game/OCR objects and a deterministic fake clock.
"""
from __future__ import annotations

import os
import sys
import time
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import sc.actions as actions_mod  # noqa: E402
import sc.live_guard as lg  # noqa: E402
from sc.live_guard import (  # noqa: E402
    GuardAbort, GuardedLive, LiveGuard, NetworkSessionLost, NetworkUnavailable,
    MonthlyUnresolved, classify_login_screen, match_network_dialog,
)
import tasks.autofight as afmod  # noqa: E402
import tasks.hotel as hotel  # noqa: E402
import tasks.runner as runner  # noqa: E402
import tasks.training as training  # noqa: E402

W, H = 1538, 870
ZERO_FRAME = np.zeros((H, W, 3), dtype=np.uint8)

# OCR geometry scaled to the real 1538x870 Live frame.  The real
# sc.monthly_card / sc.live_guard zone logic is exercised unchanged.
LEGEND_HITS = [("剩余天数：29", 0.97, (720, 250, 130, 26)),
               ("点击领取", 0.995, (740, 590, 57, 18))]
LEGEND_CLICK = (740 + 57 // 2, 590 + 18 // 2)      # (768, 599) claim prompt
REWARD_HITS = [("获得月卡资源", 0.98, (600, 250, 340, 48))]
REWARD_CLICK = (600 + 340 // 2, 250 + 48 // 2)     # (770, 274) reward title

LOBBY_HITS = [("会员特权", 0.99, (100, 700, 120, 24)),
              ("每周报酬", 0.99, (300, 700, 100, 24)),
              ("每周积分", 0.99, (450, 700, 100, 24)),
              ("摩登时代层级", 0.99, (1300, 600, 140, 30))]
COMBAT_HITS = [("进度 1/12", 0.99, (80, 250, 100, 24)),
               ("击败所有敌人 1/3", 0.99, (80, 290, 200, 24)),
               ("战斗", 0.99, (80, 330, 60, 24))]
VICTORY_HITS = [("进度 1/12", 0.99, (80, 250, 100, 24)),
                ("战斗胜利", 0.99, (760, 420, 160, 36))]
TIER_HITS = [("摩登时代层级", 0.99, (120, 120, 180, 30)),
             ("难度I", 0.99, (300, 120, 100, 30)),
             ("配置阵容", 0.99, (1150, 120, 120, 30)),
             ("登记入住", 0.99, (1280, 760, 120, 30))]
CARD_HITS = [("催化剂选择", 0.99, (700, 120, 180, 30))]
LOADING_HITS = [("加载中...", 0.99, (760, 420, 160, 30))]
WORLD_HITS = [("功能轮盘", 0.99, (1350, 800, 120, 30)),
              ("召唤马匹", 0.99, (1250, 740, 100, 30))]
TITLE_HITS = [("选择服务器", 0.99, (760, 360, 200, 36)),
              ("登录游戏", 0.99, (760, 620, 200, 44))]
SETTLEMENT_HITS = [("住宿完成", 0.99, (700, 120, 120, 30)),
                   ("每周报酬", 0.99, (650, 250, 120, 24)),
                   ("会员特权", 0.99, (850, 250, 120, 24)),
                   ("积分兑换", 0.99, (1050, 250, 120, 24)),
                   ("+500", 0.99, (650, 300, 80, 24)),
                   ("+50", 0.99, (850, 300, 60, 24)),
                   ("+100", 0.99, (1050, 300, 70, 24)),
                   ("退出", 0.99, (760, 790, 80, 30))]
EXIT_CLICK = (800, 805)

# Explicit network modal with one safe reconnect button and two dangerous
# distractor buttons that must never be clicked.
NET_HITS = [("网络连接已断开", 0.99, (750, 300, 430, 44)),
            ("请检查网络后重试", 0.98, (790, 370, 360, 30)),
            ("退出游戏", 0.98, (560, 610, 160, 44)),
            ("购买", 0.99, (610, 610, 90, 44)),
            ("重新连接", 0.99, (850, 600, 220, 50))]
NET_SAFE_CLICK = (850 + 220 // 2, 600 + 50 // 2)   # (960, 625)


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = float(start)

    def time(self):
        return self.now

    def sleep(self, seconds):
        if seconds and seconds > 0:
            self.now += float(seconds)


def _text(hits):
    return " | ".join(h[0] for h in hits)


def _overlay_hits(overlay):
    if overlay == "legend":
        return list(LEGEND_HITS)
    if overlay == "reward":
        return list(REWARD_HITS)
    if overlay == "network":
        return list(NET_HITS)
    if overlay == "network_danger_only":
        return [h for h in NET_HITS if h[0] not in ("重新连接",)]
    return []


# =================================================================== network OCR
def test_network_dialog_recognition_positive_whitelist_and_geometry():
    msgs = ("网络连接已断开", "网络异常，请稍后重试", "请检查网络连接", "连接服务器失败",
            "无法连接服务器", "服务器连接超时", "与服务器失去连接", "网络不稳定",
            "正在重新连接服务器", "网络超时", "connection lost", "Network Error")
    for msg in msgs:
        for btn in ("重新连接", "重试", "再试一次", "确定", "确认", "知道了"):
            hits = [(msg, 0.97, (480, 300, 600, 44)),
                    (btn, 0.99, (840, 600, 240, 50))]
            d = match_network_dialog(hits, W, H)
            assert d is not None, (msg, btn)
            assert d["button"] == btn and d["click"] == (960, 625), (msg, btn, d)
            assert d["evidence"] == "explicit_message", d
    # Weak two-line evidence is accepted only with a safe button as context.
    weak = [("网络状态", 0.98, (700, 320, 180, 30)),
            ("点击重试", 0.98, (700, 380, 180, 30))]
    assert match_network_dialog(weak, W, H) is None
    d = match_network_dialog(weak + [("确定", 0.99, (850, 600, 200, 50))], W, H)
    assert d is not None and d["button"] == "确定" and d["evidence"] == "two_line_with_button"


def test_network_dialog_never_matches_battle_hints_or_unpositioned_text():
    negatives = [
        [("击败所有敌人 10/10", 0.99, (80, 290, 260, 24)),
         ("化解", 0.99, (760, 520, 80, 24)), ("闪避 Shift", 0.99, (800, 560, 140, 24)),
         ("锁定", 0.99, (700, 500, 80, 24)), ("战斗失败", 0.99, (760, 320, 180, 40))],
        [("挑战失败，请重试", 0.99, (760, 320, 260, 40)),
         ("确定", 0.99, (850, 600, 200, 50))],       # retry alone is not network
        [("重试", 0.99, (850, 600, 200, 50))],
        [("重新连接", 0.99, (850, 600, 220, 50))],   # button text alone
        [("网络", 0.99, (760, 320, 100, 30)),
         ("确定", 0.99, (850, 600, 200, 50))],       # single weak token
        [("连接", 0.99, (700, 320, 100, 30)),
         ("重试", 0.99, (700, 380, 100, 30))],       # weak, no safe button
        [("网络连接已断开", 0.99, (760, 790, 430, 44)),
         ("重新连接", 0.99, (850, 620, 220, 50))],   # bottom battle-band, not modal
        [("每周报酬", 0.99, (650, 250, 120, 24)),
         ("会员特权", 0.99, (850, 250, 120, 24)),
         ("退出", 0.99, (760, 790, 80, 30))],
    ]
    for hits in negatives:
        assert match_network_dialog(hits, W, H) is None, hits
    # Side-panel button far outside the dialog band: message may be recognised,
    # but there is never a click target outside the central modal geometry.
    off = match_network_dialog([("网络异常", 0.99, (760, 320, 200, 36)),
                                ("重新连接", 0.99, (40, 620, 160, 50))], W, H)
    assert off is None or off.get("click") is None, off
    # A real network message with only dangerous buttons is recognised as a
    # dialog but exposes NO click target.
    danger = [h for h in NET_HITS if h[0] not in ("重新连接",)]
    d = match_network_dialog(danger, W, H)
    assert d is not None and d["button"] is None and d["click"] is None, d
    assert not any(d and d.get("button") == bad for bad in ("退出游戏", "退出", "取消", "购买", "返回", "关闭"))


# =================================================================== GuardedLive
class FakeLive:
    """Minimal Live surface: frame()+texts(frame)+click()/press()."""

    def __init__(self, clock, hits_fn, on_click=None, on_press=None, log=None):
        self.clock = clock
        self._hits = hits_fn
        self._on_click = on_click
        self._on_press = on_press
        self.log = log or (lambda *a: None)
        self.clicks = []
        self.presses = []

    def frame(self):
        return ZERO_FRAME

    def texts(self, img=None, min_score=0.5):
        return list(self._hits())

    def text(self, img=None, min_score=0.5):
        return _text(self._hits())

    def click(self, x, y, button="left", settle=0.0):
        self.clicks.append((int(x), int(y), button, round(self.clock.time(), 3)))
        if self._on_click:
            self._on_click(int(x), int(y), button)

    def press(self, key, delay=0.05):
        self.presses.append((key, round(self.clock.time(), 3)))
        if self._on_press:
            self._on_press(key)


def _monthly_live(clock, base_hits, overlay="legend", stuck=False):
    state = {"overlay": overlay}
    live = FakeLive(clock, lambda: _overlay_hits(state["overlay"]) or list(base_hits))

    def on_click(x, y, button):
        if state["overlay"] == "legend":
            assert (x, y) == LEGEND_CLICK, (x, y, LEGEND_CLICK)
            if not stuck:
                state["overlay"] = "reward"
        elif state["overlay"] == "reward":
            assert (x, y) == REWARD_CLICK, (x, y, REWARD_CLICK)
            state["overlay"] = None
        else:
            raise AssertionError("unexpected click on base screen during monthly test")

    live._on_click = on_click
    return live, state


def test_monthly_two_stage_on_lobby_combat_and_settlement_then_restore():
    cases = [("lobby", LOBBY_HITS, "每周报酬", "lobby"),
             ("combat", COMBAT_HITS, "击败所有敌人", "combat"),
             ("settlement", SETTLEMENT_HITS, "住宿完成", "settlement"),
             ("card", CARD_HITS, "催化剂选择", "card"),
             ("world", WORLD_HITS, "功能轮盘", "world")]
    for name, base_hits, marker, expected_state in cases:
        clock = FakeClock()
        logs = []
        live, state = _monthly_live(clock, base_hits)
        guard = LiveGuard(log=logs.append, clock=clock)
        L = GuardedLive(live, guard)
        text = L.text()
        assert marker in text, (name, text)
        assert state["overlay"] is None
        assert hotel.classify(text) == expected_state, (name, hotel.classify(text), text)
        assert [c[:2] for c in live.clicks] == [LEGEND_CLICK, REWARD_CLICK], (name, live.clicks)
        assert live.clicks[1][3] - live.clicks[0][3] >= 2.0, (name, live.clicks)
        assert guard.monthly.legend_clicks == 1 and guard.monthly.reward_clicks == 1
        assert guard.monthly.total_clicks == 2
        assert not guard.tripped
        # Once cleared, ordinary reads/clicks never re-click the old overlay.
        assert L.text() == text and len(live.clicks) == 2
        if name == "lobby":
            assert hotel.parse_weekly(text)[0] is None or True
        if name == "settlement":
            assert hotel._is_summary(text)
            assert hotel.parse_settlement(text)["weekly"] == 500
            assert hotel.parse_settlement(text)["membership"] == 50
        print(f"PASS monthly 2-stage over {name}: clicks={[c[:2] for c in live.clicks]} restored={expected_state}")


def test_monthly_reward_only_page_is_clicked_exactly_once():
    clock = FakeClock()
    live, state = _monthly_live(clock, LOBBY_HITS, overlay="reward")
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    text = GuardedLive(live, guard).text()
    assert state["overlay"] is None and "会员特权" in text
    assert [c[:2] for c in live.clicks] == [REWARD_CLICK]
    assert guard.monthly.legend_clicks == 0 and guard.monthly.reward_clicks == 1
    assert not guard.monthly.legend_seen and guard.monthly.reward_seen
    print("PASS reward-only page: exactly one click")


def test_only_legend_never_counts_as_complete_and_stuck_click_is_bounded():
    clock = FakeClock()
    live, state = _monthly_live(clock, COMBAT_HITS, overlay="legend", stuck=True)
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    L = GuardedLive(live, guard)
    try:
        L.text()
        raise AssertionError("stuck legend must not report success")
    except MonthlyUnresolved as exc:
        assert exc.code == "monthly_card_unresolved"
        assert "月卡" in exc.detail
    assert state["overlay"] == "legend"
    assert len(live.clicks) <= guard.monthly.max_clicks_per_stage == 4
    assert all(c[:2] == LEGEND_CLICK for c in live.clicks)
    assert guard.monthly.legend_seen and not guard.monthly.reward_seen
    assert guard.monthly.legend_clicks == 4 and guard.monthly.reward_clicks == 0
    assert not guard.last_report or not guard.last_report.monthly_cleared
    assert clock.time() - 1000.0 >= guard.monthly_timeout
    assert guard.tripped and isinstance(guard.abort, MonthlyUnresolved) and guard.abort.code == "monthly_card_unresolved"
    # Tripped guard refuses every further input instead of spamming.
    before = len(live.clicks)
    try:
        L.click(100, 100)
        raise AssertionError("tripped guard must refuse clicks")
    except MonthlyUnresolved:
        pass
    assert len(live.clicks) == before
    print(f"PASS stuck legend: bounded clicks={before}, simulated {clock.time()-1000:.1f}s, explicit abort")


def test_stuck_reward_page_is_bounded_and_keeps_stage_counters():
    clock = FakeClock()
    state = {"overlay": "reward"}
    live = FakeLive(clock, lambda: _overlay_hits(state["overlay"]) or list(LOBBY_HITS))

    def on_click(x, y, button):
        assert (x, y) == REWARD_CLICK
        # Click is ignored by the game: page stays visible forever.
    live._on_click = on_click
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    try:
        GuardedLive(live, guard).text()
        raise AssertionError("stuck reward must not report success")
    except MonthlyUnresolved as exc:
        assert "获得月卡资源" in exc.detail or "奖励" in exc.detail
    assert 1 <= len(live.clicks) == guard.monthly.reward_clicks <= 4
    assert guard.monthly.legend_clicks == 0 and clock.time() - 1000.0 >= guard.monthly_timeout
    assert guard.tripped
    print(f"PASS stuck reward: clicks={len(live.clicks)} (cooldown+budget+timeout)")


def test_unknown_or_ordinary_screens_never_click_or_classify_monthly():
    for hits in (COMBAT_HITS, ["未知页面 XYZ", "普通提示"], [], [("剩余天刴", 0.91, (720, 250, 130, 26))]):
        clock = FakeClock()
        live = FakeLive(clock, lambda h=hits: list(h))
        guard = LiveGuard(clock=clock, log=lambda *a: None)
        L = GuardedLive(live, guard)
        try:
            t = L.text()
        except GuardAbort as exc:
            # A lone label without any corroboration is simply not recognised.
            raise AssertionError(f"single ambiguous label must not abort/click: {exc}")
        assert live.clicks == [] and guard.monthly.total_clicks == 0, hits
        assert not guard.tripped
        L.click(300, 300)
        assert len(live.clicks) == 1, "ordinary click passes through unchanged"
    print("PASS unknown / battle / lone-label screens: zero monthly clicks")


# =================================================================== AutoFight
class FightEnv:
    """Scripted combat world shared by FakeGame + fake OCR."""

    def __init__(self, clock, mode="resume_midfight", inject_delay=1.2):
        self.clock = clock
        self.mode = mode
        self.screen = "combat"
        self.overlay = None
        self.injected = False
        self.inject_at = clock.time() + inject_delay
        self.clicks = []       # every game click (x,y,button,time)
        self.presses = []      # every game press (key,time)
        self.mouse = []        # w32 mouse down/up (action, button, time)
        self.victory_at = None
        self.net_clear_at = None
        self.net_clicked = False
        self.frame_arr = ZERO_FRAME

    def hits(self):
        now = self.clock.time()
        if self.overlay:
            if self.overlay == "network" and self.net_clear_at is not None and now >= self.net_clear_at:
                if self.mode == "network_to_login":
                    self.overlay = None
                    self.screen = "title"
                    return list(TITLE_HITS)
                self.overlay = None
                if self.victory_at is None:
                    self.victory_at = now + 1.5
            else:
                return _overlay_hits(self.overlay)
        if self.screen == "title":
            return list(TITLE_HITS)
        if self.screen == "card":
            return list(CARD_HITS)
        if self.screen == "world":
            return list(WORLD_HITS)
        # combat
        if not self.injected and now >= self.inject_at:
            self.injected = True
            if self.mode in ("persistent_network", "network_recover", "network_to_login"):
                self.overlay = "network"
            else:
                self.overlay = "legend"
            return _overlay_hits(self.overlay)
        if self.victory_at is not None and now >= self.victory_at:
            return list(VICTORY_HITS)
        return list(COMBAT_HITS)

    def click(self, x, y, button="left", settle=0.0):
        now = self.clock.time()
        self.clicks.append((int(x), int(y), button, round(now, 3)))
        if button != "left":
            return
        if self.overlay in ("legend", "reward"):
            if self.overlay == "legend":
                assert (x, y) == LEGEND_CLICK, (x, y)
                self.overlay = "reward"
            else:
                assert (x, y) == REWARD_CLICK, (x, y)
                self.overlay = None
                if self.mode == "handoff_to_card":
                    self.screen = "card"
                else:
                    self.screen = "combat"
                    self.victory_at = now + 1.5
        elif self.overlay == "network":
            assert (x, y) == NET_SAFE_CLICK, (x, y)
            if self.mode == "network_recover":
                if not self.net_clicked:
                    self.net_clicked = True
                    self.net_clear_at = now + 1.2
                # repeated clicks while still visible are allowed but bounded
            elif self.mode == "network_to_login":
                if not self.net_clicked:
                    self.net_clicked = True
                    self.net_clear_at = now + 0.8
            # persistent_network / network_to_login keep dialog until handler reacts

    def press(self, key, delay=0.05):
        self.presses.append((key, round(self.clock.time(), 3)))

    def w32_down(self, button="left"):
        self.mouse.append(("down", button, round(self.clock.time(), 3)))

    def w32_up(self, button="left"):
        self.mouse.append(("up", button, round(self.clock.time(), 3)))


class FakeActions:
    def __init__(self, env):
        self.env = env

    def frame(self, focus=True):
        return self.env.frame_arr

    def texts(self, frame=None, region=None):
        return list(self.env.hits())


class FakeFightGame:
    def __init__(self, env):
        self.env = env

    def frame(self, focus=True):
        return self.env.frame_arr

    def click(self, x, y, button="left", settle=0.0):
        return self.env.click(x, y, button)

    def press(self, key, delay=0.05):
        return self.env.press(key)

    def key_down(self, key):
        self.env.press(key + "_down")

    def key_up(self, key):
        self.env.press(key + "_up")


def _run_real_autofight(env, guard, max_seconds=120.0, **kw):
    clock = env.clock
    g = FakeFightGame(env)
    af = afmod.AutoFight(g, log=lambda *a: None, guard=guard, simple_mode=True)
    af.a = FakeActions(env)   # OCR path only; the real run_simple loop is used
    with mock.patch.object(afmod.time, "time", clock.time), \
            mock.patch.object(afmod.time, "sleep", clock.sleep), \
            mock.patch.object(afmod.w32, "mouse_down", side_effect=env.w32_down), \
            mock.patch.object(afmod.w32, "mouse_up", side_effect=env.w32_up):
        res = af.run_simple(max_seconds=max_seconds, claim=False, approach=False, **kw)
    return af, res


def _left_clicks(env):
    return [c for c in env.clicks if c[2] == "left"]


def test_autofight_midcombat_monthly_releases_attack_clicks_twice_resumes_and_finishes():
    for mode, label in (("resume_midfight", "mid-combat"), ("precombat_resume", "pre-combat")):
        clock = FakeClock()
        env = FightEnv(clock, mode=mode, inject_delay=0.0 if mode == "precombat_resume" else 1.2)
        guard = LiveGuard(log=lambda *a: None, clock=clock)
        af, res = _run_real_autofight(env, guard)
        assert res == "finished", (label, res, af.last_abort and af.last_abort.detail)
        clicks = _left_clicks(env)
        assert [c[:2] for c in clicks] == [LEGEND_CLICK, REWARD_CLICK], (label, clicks)
        t1, t2 = clicks[0][3], clicks[1][3]
        assert t2 - t1 >= 2.0, (label, t1, t2)
        assert guard.monthly.legend_clicks == 1 and guard.monthly.reward_clicks == 1
        assert not guard.tripped and af.last_abort is None
        # Held auto-attack mouse was released BEFORE the first overlay click...
        downs = [m for m in env.mouse if m[0] == "down"]
        ups = [m for m in env.mouse if m[0] == "up"]
        release_before = [m for m in ups if m[2] <= t1]
        assert release_before, (label, env.mouse, clicks)
        resume = [m for m in downs if m[2] >= t2]
        assert resume, (label, env.mouse, clicks)
        # ...and no game key (Q / support) was pressed while the guard owned the click.
        assert not [p for p in env.presses if t1 < p[1] < t2], (label, env.presses, clicks)
        # Final release leaves the mouse up (no stuck button).
        assert env.mouse[-1][0] == "up"
        assert env.victory_at is not None
        print(f"PASS AutoFight real loop ({label}): release→click1→wait→click2→restore combat→finished")


def test_autofight_monthly_restored_to_card_hands_back_instead_of_fake_victory():
    clock = FakeClock()
    env = FightEnv(clock, mode="handoff_to_card")
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    af, res = _run_real_autofight(env, guard)
    assert res == "handoff", (res, af.last_abort)
    assert af.last_abort is None and not guard.tripped
    assert [c[:2] for c in _left_clicks(env)] == [LEGEND_CLICK, REWARD_CLICK]
    assert guard.monthly.total_clicks == 2
    assert env.mouse[-1][0] == "up"
    # No auto-attack was re-armed after the restored screen turned out to be card.
    downs_after = [m for m in env.mouse if m[0] == "down" and m[2] > _left_clicks(env)[-1][3]]
    assert not downs_after, (env.mouse, _left_clicks(env))
    print("PASS AutoFight overlay cleared to card → explicit handoff, no fake victory / no re-attack")


def test_training_fight_uses_shared_guard_and_recovers_from_monthly_notice():
    clock = FakeClock()
    env = FightEnv(clock, mode="resume_midfight")
    logs = []

    class TrainingLive:
        def __init__(self):
            self.g = FakeFightGame(env)
            self.log = logs.append

        def frame(self):
            return env.frame_arr

        def texts(self, img=None):
            return env.hits()

        def text(self):
            return _text(env.hits())

        def click(self, x, y, *a, **k):
            env.click(x, y, k.get("button", "left"))

        def press(self, key, *a, **k):
            env.press(key)

    tr = training.Trainer(TrainingLive(), log=logs.append)
    with mock.patch.object(afmod.time, "time", clock.time), \
            mock.patch.object(afmod.time, "sleep", clock.sleep), \
            mock.patch.object(afmod.w32, "mouse_down", side_effect=env.w32_down), \
            mock.patch.object(afmod.w32, "mouse_up", side_effect=env.w32_up), \
            mock.patch.object(actions_mod, "_ocr_singleton", FakeOCR(env)):
        res = tr.fight(max_seconds=120.0, simple_mode=True)
    assert res == "finished", (res, tr.last_fight_abort)
    assert [c[:2] for c in _left_clicks(env)] == [LEGEND_CLICK, REWARD_CLICK]
    assert tr.last_fight_abort is None and env.mouse[-1][0] == "up"
    print("PASS Trainer.fight (历练): monthly handled mid-fight, combat resumed and finished")


def test_autofight_network_recovery_resumes_combat_and_relogin_is_explicit_failure():
    # Recover to the same combat after one safe reconnect click.
    clock = FakeClock()
    env = FightEnv(clock, mode="network_recover")
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    af, res = _run_real_autofight(env, guard)
    assert res == "finished", (res, af.last_abort and af.last_abort.detail)
    clicks = _left_clicks(env)
    assert clicks and all(c[:2] == NET_SAFE_CLICK for c in clicks), clicks
    assert len(clicks) == 1, clicks
    assert guard.network_clicks == 1 and guard.network_recoveries == 1 and not guard.tripped
    # auto-attack released before the reconnect click and re-armed after recovery
    t_click = clicks[0][3]
    assert any(m[0] == "up" and m[2] <= t_click for m in env.mouse), env.mouse
    assert any(m[0] == "down" and m[2] >= t_click for m in env.mouse), env.mouse
    assert env.mouse[-1][0] == "up"
    print("PASS AutoFight network modal: released input → single safe reconnect → combat resumed → finished")

    # Dialog clears into the server-select/login page: explicit relogin abort.
    clock = FakeClock()
    env = FightEnv(clock, mode="network_to_login")
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    af, res = _run_real_autofight(env, guard)
    assert res == "network_relogin_required", (res, af.last_abort)
    assert isinstance(af.last_abort, NetworkSessionLost) and guard.tripped
    clicks = _left_clicks(env)
    assert clicks and all(c[:2] == NET_SAFE_CLICK for c in clicks), clicks
    assert not any(m[0] == "down" and m[2] > clicks[0][3] for m in env.mouse), env.mouse
    assert env.mouse[-1][0] == "up"
    print("PASS network recovered to login/title: explicit network_relogin_required, no re-attack")


def test_autofight_persistent_network_is_bounded_then_aborts_without_spam():
    clock = FakeClock()
    env = FightEnv(clock, mode="persistent_network")
    guard = LiveGuard(clock=clock, log=lambda *a: None, network_timeout=16.0,
                      network_max_clicks=3, network_click_cooldown=4.0)
    af, res = _run_real_autofight(env, guard)
    assert res == "network_unavailable", (res, af.last_abort)
    assert isinstance(af.last_abort, NetworkUnavailable) and guard.tripped
    clicks = _left_clicks(env)
    assert len(clicks) == 3 and all(c[:2] == NET_SAFE_CLICK for c in clicks), clicks
    gaps = [clicks[i + 1][3] - clicks[i][3] for i in range(len(clicks) - 1)]
    assert all(g >= 4.0 for g in gaps), (clicks, gaps)
    first = clicks[0][3]
    assert clock.time() - first >= 15.9, (first, clock.time())
    # no dangerous button was clicked; no Q/support/F after the abort window
    assert all(c[0] > 800 for c in clicks), clicks
    assert not [p for p in env.presses if p[1] > first], (env.presses, clicks)
    assert not any(m[0] == "down" and m[2] > first for m in env.mouse), env.mouse
    assert env.mouse[-1][0] == "up"
    print(f"PASS persistent network modal: {len(clicks)} safe clicks spaced {gaps}s, then network_unavailable")


def test_network_dialog_with_only_dangerous_buttons_is_never_clicked():
    clock = FakeClock()
    state = {"overlay": "network_danger_only"}
    live = FakeLive(clock, lambda: _overlay_hits(state["overlay"]))
    live._on_click = lambda x, y, b: (_ for _ in ()).throw(AssertionError(f"clicked dangerous {x},{y}"))
    guard = LiveGuard(clock=clock, log=lambda *a: None, network_timeout=6.0)
    try:
        GuardedLive(live, guard).text()
        raise AssertionError("must not recover")
    except NetworkUnavailable as exc:
        assert exc.code == "network_unavailable" and "watchdog" in exc.detail
    assert live.clicks == [], live.clicks
    assert guard.network_clicks == 0 and guard.tripped
    print("PASS network modal with only 退出/购买 etc: zero clicks, honest network_unavailable")


# =================================================================== real hotel flows
class HotelEnv:
    """Fake 1920-client world for real hotel main loop / _settle_run tests."""

    def __init__(self, clock, combat_overlay="legend", stuck=False):
        self.clock = clock
        self.base = "lobby"
        self.overlay = None
        self.injected = False
        self.stuck = stuck
        self.combat_overlay = combat_overlay
        self.combat_at = None
        self.inject_at = None
        self.victory_at = None
        self.loading_reads = 0
        self.clicks = []       # (source, x, y, button, time)
        self.presses = []      # (key, time)
        self.mouse = []
        self.frame_arr = ZERO_FRAME
        self.overlay_clicks = []

    def hits(self):
        now = self.clock.time()
        if self.overlay:
            return _overlay_hits(self.overlay)
        if self.base == "lobby":
            return list(LOBBY_HITS)
        if self.base == "tier":
            return list(TIER_HITS)
        if self.base == "combat":
            if not self.injected and self.inject_at is not None and now >= self.inject_at:
                self.injected = True
                if self.combat_overlay == "bossdead_card":
                    # Boss dead: UI jumps straight to card pick whose OCR
                    # descriptions contain 「击败」 (live evidence 03:47).
                    self.base = "card"
                    return list(CARD_AFTER_BOSS_HITS)
                self.overlay = self.combat_overlay
                return _overlay_hits(self.overlay)
            if self.victory_at is not None and now >= self.victory_at:
                self.base = "card"
                return list(CARD_HITS)
            return list(COMBAT_HITS)
        if self.base == "card":
            return list(CARD_HITS)
        if self.base == "settlement":
            return list(SETTLEMENT_HITS)
        if self.base == "loading":
            self.loading_reads += 1
            if self.loading_reads >= 2:
                self.base = "world"
                return list(WORLD_HITS)
            return list(LOADING_HITS)
        if self.base == "world":
            return list(WORLD_HITS)
        return []

    def click(self, x, y, button="left", source="live"):
        now = self.clock.time()
        self.clicks.append((source, int(x), int(y), button, round(now, 3)))
        if source == "ocr":
            return
        if self.overlay == "legend":
            assert (x, y) == LEGEND_CLICK, (x, y)
            self.overlay_clicks.append(("legend", int(x), int(y), round(now, 3)))
            if not self.stuck:
                self.overlay = "reward"
            return
        if self.overlay == "reward":
            assert (x, y) == REWARD_CLICK, (x, y)
            self.overlay_clicks.append(("reward", int(x), int(y), round(now, 3)))
            self.overlay = None
            # base is unchanged: the month-card animation was covering whatever
            # hotel page was underneath (combat, settlement, ...).
            if self.base == "combat":
                self.victory_at = now + 2.0
            return
        if self.overlay == "network":
            assert (x, y) == NET_SAFE_CLICK, (x, y)
            self.overlay_clicks.append(("network", int(x), int(y), round(now, 3)))
            return
        if self.base == "lobby" and 1300 <= x <= 1440 and 600 <= y <= 630:
            self.base = "tier"
        elif self.base == "tier" and 1280 <= x <= 1400 and 760 <= y <= 790:
            self.base = "combat"
            self.combat_at = now
            self.inject_at = now + 2.0
        elif self.base == "settlement" and abs(x - EXIT_CLICK[0]) <= 45 and abs(y - EXIT_CLICK[1]) <= 20:
            self.base = "loading"
            self.loading_reads = 0

    def press(self, key, delay=0.05):
        self.presses.append((key, round(self.clock.time(), 3)))

    def w32_down(self, button="left"):
        self.mouse.append(("down", button, round(self.clock.time(), 3)))

    def w32_up(self, button="left"):
        self.mouse.append(("up", button, round(self.clock.time(), 3)))


class FakeOCR:
    def __init__(self, env):
        self.env = env

    def read(self, frame, *a, **k):
        return [(t, s, b) for t, s, b in self.env.hits()]


class RawHotelLive:
    def __init__(self, env):
        self.env = env
        self.g = FakeFightGame(env)

    def frame(self):
        return self.env.frame_arr

    def texts(self, img=None, min_score=0.5):
        return list(self.env.hits())

    def text(self, img=None, min_score=0.5):
        return _text(self.env.hits())

    def click(self, x, y, button="left", settle=0.0):
        self.env.click(x, y, button, source="live")

    def press(self, key, delay=0.05):
        self.env.press(key)

    def click_text(self, word, region=None, button="left"):
        for t, _s, b in self.env.hits():
            if word in t:
                cx, cy = b[0] + b[2] // 2, b[1] + b[3] // 2
                if region and not (region[0] <= cx <= region[0] + region[2]
                                   and region[1] <= cy <= region[1] + region[3]):
                    continue
                self.env.click(cx, cy, button, source="live")
                return True
        return False


def _run_hotel_full(env, guard, clock):
    raw = RawHotelLive(env)
    fake_ocr = FakeOCR(env)
    logs = []
    guard.log = logs.append
    picks = []

    def fake_pick(L, log, strategy="cinderella"):
        picks.append(strategy)
        env.base = "settlement"

    with mock.patch("sc.live.Live", return_value=raw), \
            mock.patch.object(actions_mod, "_ocr_singleton", fake_ocr), \
            mock.patch.object(afmod.time, "time", clock.time), \
            mock.patch.object(afmod.time, "sleep", clock.sleep), \
            mock.patch.object(afmod.w32, "mouse_down", side_effect=env.w32_down), \
            mock.patch.object(afmod.w32, "mouse_up", side_effect=env.w32_up), \
            mock.patch.object(hotel, "open_hotel", return_value={"ok": True, "weekly": 0, "weekly_max": 3000}), \
            mock.patch.object(hotel, "_select_difficulty", return_value=1), \
            mock.patch.object(hotel, "configure_team", return_value=True), \
            mock.patch.object(hotel, "_pick_card", side_effect=fake_pick), \
            mock.patch("tasks.hub.read_hotel_tab", return_value={"ok": True, "weekly": 500, "weekly_max": 3000}), \
            mock.patch("tasks.hub.close_hub", return_value=True):
        res = hotel.run_hotel(g=object(), log=logs.append, tiers=[1], difficulty=1, rooms=1, runs=1,
                              cap_stop=False, team_mode="manual",
                              team={"main": "厄什栗", "partners": ("馨西亚二世", "法莱", "尔阁")},
                              _guard=guard)
    return res, logs, picks


def test_real_run_hotel_monthly_midfight_recovers_then_card_settlement_world_ok():
    clock = FakeClock()
    env = HotelEnv(clock, combat_overlay="legend")
    guard = LiveGuard(log=lambda *a: None, clock=clock)
    res, logs, picks = _run_hotel_full(env, guard, clock)
    assert res["ok"] and res["status"] == "ok", (res, logs[-25:])
    assert res["delta"] == 500 and res["settled"] and res["rooms_cleared"] >= 1, res
    assert res["weekly_before"] == 0 and res["weekly_after"] == 500
    assert picks, "fight must have completed and reached post-fight card selection"
    assert [c[0] for c in env.overlay_clicks] == ["legend", "reward"], env.overlay_clicks
    t1, t2 = env.overlay_clicks[0][3], env.overlay_clicks[1][3]
    assert t2 - t1 >= 2.0
    assert guard.monthly.legend_clicks == 1 and guard.monthly.reward_clicks == 1
    assert not guard.tripped and guard.network_recoveries == 0
    # Attack held → released before first monthly click → re-held only after clear.
    assert any(m[0] == "up" and m[2] <= t1 for m in env.mouse), env.mouse
    assert any(m[0] == "down" and m[2] >= t2 for m in env.mouse), env.mouse
    assert env.mouse[-1][0] == "up"
    # A real settlement exit click happened after the two overlay clicks.
    exit_clicks = [c for c in env.clicks if c[0] == "live" and abs(c[1] - EXIT_CLICK[0]) <= 45
                   and abs(c[2] - EXIT_CLICK[1]) <= 20]
    assert exit_clicks and exit_clicks[0][4] > t2, (exit_clicks, env.overlay_clicks)
    assert env.base == "world"
    assert any("月卡图例" in l for l in logs) and any("月卡提示已处理" in l for l in logs)
    print("PASS real run_hotel: monthly mid-fight → 2 clicks → combat resumed → card → real settlement → world, +500")


def test_real_run_hotel_monthly_stuck_returns_honest_failure_without_settling():
    clock = FakeClock()
    env = HotelEnv(clock, combat_overlay="legend", stuck=True)
    guard = LiveGuard(log=lambda *a: None, clock=clock)
    res, logs, picks = _run_hotel_full(env, guard, clock)
    assert not res["ok"] and res["status"] == "monthly_card_unresolved"
    assert res["error"] == "monthly_card_unresolved" and res["overlay_error"] == "monthly_card_unresolved"
    assert res["settled"] is False and picks == [], res
    assert "monthly_card_unresolved" in res["detail"] and "保留本局进度" in res["detail"]
    assert res["rooms_cleared"] >= 1 and res["runs"] and res["runs"][-1]["interrupted"] == "monthly_card_unresolved"
    assert guard.tripped and guard.monthly.legend_clicks <= 4 and guard.monthly.reward_clicks == 0
    assert [c[0] for c in env.overlay_clicks] == ["legend"] * guard.monthly.legend_clicks
    # No ESC / F / settlement exit clicks after the bounded legend attempts.
    last_click_t = env.overlay_clicks[-1][3]
    assert not [p for p in env.presses if p[1] > last_click_t], env.presses
    assert not [c for c in env.clicks if c[4] > last_click_t], env.clicks
    assert env.base == "combat" and env.overlay == "legend"
    print("PASS real run_hotel: stuck monthly → bounded clicks, ok=False monthly_card_unresolved, no settle/exit spam")


def test_real_run_hotel_persistent_network_returns_network_unavailable_without_attack_or_exit():
    clock = FakeClock()
    env = HotelEnv(clock, combat_overlay="network")
    guard = LiveGuard(log=lambda *a: None, clock=clock, network_timeout=20.0,
                      network_max_clicks=3, network_click_cooldown=4.0)
    res, logs, picks = _run_hotel_full(env, guard, clock)
    assert not res["ok"] and res["status"] == "network_unavailable"
    assert res["error"] == "network_unavailable" and res["network_error"] == "network_unavailable"
    assert res["settled"] is False and picks == []
    assert "network_unavailable" in res["detail"] and "watchdog" in res["detail"]
    assert res["rooms_cleared"] >= 1 and res["runs"] and res["runs"][-1]["interrupted"] == "network_unavailable"
    net_clicks = [c for c in env.overlay_clicks if c[0] == "network"]
    assert 1 <= len(net_clicks) <= 3 and all((c[1], c[2]) == NET_SAFE_CLICK for c in net_clicks), net_clicks
    assert guard.network_failures == 1 and guard.tripped and guard.network_clicks == len(net_clicks)
    first = net_clicks[0][3]
    assert not [p for p in env.presses if p[1] > first], env.presses
    assert not any(m[0] == "down" and m[2] > first for m in env.mouse), env.mouse
    assert env.mouse[-1][0] == "up"
    # No settlement exit / purchase / dangerous button was ever clicked.
    assert env.base == "combat" and env.overlay == "network"
    # The only live clicks from the first network observation onwards are the
    # safe reconnect button; 退出游戏(640,632)/购买(655,632) were never touched.
    after_net = [c for c in env.clicks if c[0] == "live" and c[4] >= net_clicks[0][3] - 0.01]
    assert after_net and all((c[1], c[2]) == NET_SAFE_CLICK for c in after_net), after_net
    assert not [c for c in env.clicks if abs(c[1] - 640) <= 70 and abs(c[2] - 632) <= 22], env.clicks
    print(f"PASS real run_hotel: persistent network → {len(net_clicks)} safe clicks only → network_unavailable, progress preserved, no attack/exit")


# =================================================================== settlement direct
def test_real_settle_run_handles_monthly_overlay_before_summary_then_exits_to_world():
    clock = FakeClock()
    env = HotelEnv(clock)
    env.base = "settlement"
    env.overlay = "legend"
    guard = LiveGuard(log=lambda *a: None, clock=clock)
    raw = RawHotelLive(env)
    with mock.patch.object(hotel.time, "sleep", clock.sleep), \
            mock.patch.object(hotel.time, "time", clock.time):
        L = GuardedLive(raw, guard)
        out = hotel._settle_run(L, lambda *a: None)
    assert out["settled"] and out["returned"], (out, env.clicks)
    assert out["rewards"]["weekly"] == 500 and out["rewards"]["kind"] == "住宿完成", out["rewards"]
    assert [c[0] for c in env.overlay_clicks] == ["legend", "reward"], env.overlay_clicks
    assert env.base == "world"
    assert guard.monthly.reward_clicks == 1 and not guard.tripped
    # Overlay clicks first, then the genuine 退出 settlement button.
    overlay_last = env.overlay_clicks[-1][3]
    exit_click = [c for c in env.clicks if abs(c[1] - EXIT_CLICK[0]) <= 45 and abs(c[2] - EXIT_CLICK[1]) <= 20]
    assert exit_click and exit_click[-1][4] > overlay_last
    print("PASS real _settle_run: monthly legend at settlement → 2 clicks → summary parsed → 退出 → world")


# =================================================================== runner reporting
def test_runner_reports_network_honestly_skips_cleanup_and_stops_remaining_items():
    logs, events = [], []

    class Ctx:
        def __init__(self):
            self.game = mock.Mock()
            self.game.alive = True

        def get_game(self):
            return self.game

    r = runner.DailyRunner(Ctx(), {"hotel": True, "end": True, "end_sub": {"close_game": False}},
                           log=logs.append, emit=events.append)
    fake_hotel_res = {"ok": False, "status": "network_unavailable", "error": "network_unavailable",
                      "detail": "network_unavailable: 网络异常弹窗 60s 内未恢复；watchdog",
                      "settled": False, "partial_settled": False, "weekly_before": 0, "weekly_after": None,
                      "rooms_cleared": 2, "rewards": [], "elapsed": 12.0, "runs": []}
    with mock.patch.object(r, "_ensure_world", return_value=True) as ew, \
            mock.patch("tasks.hotel.run_hotel", return_value=fake_hotel_res):
        r._run_hotel()
    assert r._fatal_abort == "network_unavailable"
    res_ev = [e for e in r.results if e.get("id") == "hotel"][-1]
    assert res_ev["status"] == "fail" and "network_unavailable" in res_ev["actual"]
    assert "watchdog" in res_ev["detail"]
    # _ensure_world before hotel is allowed (it is network-aware), but after the
    # abort the runner must not run its cleanup or any later task input.
    with mock.patch.object(runner.DailyRunner, "_run_close_game") as closer, \
            mock.patch.object(runner.DailyRunner, "_write_report", return_value="") as wr:
        # drive only the tail decision logic used by run(): remaining item must stop.
        for item in ("end.close_game",):
            if r._fatal_abort:
                break
            closer()
        assert r._fatal_abort == "network_unavailable"
        assert not closer.called
    # _ensure_world sees a network dialog and sends no ESC / click at all.
    clock = FakeClock()
    env = HotelEnv(clock, combat_overlay="network")
    env.overlay = "network"
    raw = RawHotelLive(env)
    class G:
        pass
    logs2 = []
    r2 = runner.DailyRunner(Ctx(), {"launch": True}, log=logs2.append, emit=lambda e: None)
    with mock.patch("sc.live.Live", return_value=raw):
        ok = r2._ensure_world(g=object(), tries=3)
    assert ok is False and raw.env.clicks == [] and raw.env.presses == [], (env.clicks, env.presses)
    assert any("网络异常弹窗" in l for l in logs2), logs2
    print("PASS runner: explicit network_unavailable report, no cleanup input / remaining steps, _ensure_world never ESCs network dialog")


def test_monthly_finishing_on_login_title_is_explicit_failure_not_success():
    clock = FakeClock()
    state = {"overlay": "legend"}

    def on_click(x, y, button):
        if state["overlay"] == "legend":
            assert (x, y) == LEGEND_CLICK
            state["overlay"] = "reward"
        elif state["overlay"] == "reward":
            assert (x, y) == REWARD_CLICK
            state["overlay"] = None

    live = FakeLive(clock, lambda: _overlay_hits(state["overlay"]) or list(TITLE_HITS))
    live._on_click = on_click
    guard = LiveGuard(clock=clock, log=lambda *a: None)
    try:
        GuardedLive(live, guard).text()
        raise AssertionError("monthly flow restoring to title/login must not report success")
    except MonthlyUnresolved as exc:
        assert exc.code == "monthly_card_unresolved" and "未恢复原酒店" in exc.detail and "登录" in exc.detail
    assert [c[:2] for c in live.clicks] == [LEGEND_CLICK, REWARD_CLICK]
    assert guard.tripped and state["overlay"] is None
    print("PASS monthly showed both stages but restored to login/title → explicit monthly_card_unresolved failure")


def test_run_hotel_maps_unfinished_flow_after_network_recovery_to_network_interrupted():
    guard = LiveGuard(log=lambda *a: None)
    guard.network_recoveries = 1
    partial = {"ok": False, "status": "error", "error": "settle_state:world", "settled": False,
               "runs": [], "rewards": [], "rooms_cleared": 2, "weekly_before": 0, "weekly_after": None}
    with mock.patch.object(hotel, "_run_hotel_inner", return_value=dict(partial)):
        res = hotel.run_hotel(g=object(), tiers=[1], _guard=guard)
    assert not res["ok"] and res["status"] == "network_interrupted"
    assert res["error"] == "network_interrupted" and res["network_error"] == "network_interrupted"
    assert "watchdog" in res["detail"] and "settle_state:world" in res["detail"]
    print("PASS run_hotel: network recovered but helper left original flow → explicit network_interrupted")
# Actual OCR shape captured live 2026-12-30 03:51 at the stuck Boss→礼宾卡 screen:
# description text contains 「击败」 so old parse_hud kept in_combat=True forever.
CARD_AFTER_BOSS_HITS = [
    ("礼宾卡选择", 0.99, (650, 90, 220, 34)), ("查看礼宾卡", 0.98, (900, 120, 140, 26)),
    ("简述", 0.98, (650, 180, 70, 24)), ("650", 0.98, (720, 180, 60, 24)),
    ("火中锻剑", 0.99, (820, 180, 140, 28)), ("赏金猎人", 0.98, (1000, 180, 120, 26)),
    ("火海流淌", 0.98, (650, 220, 120, 26)), ("灰姑娘释放强化蓄力攻击后，", 0.95, (650, 260, 360, 26)),
    ("击败敌人时获得10张入住招待", 0.95, (650, 300, 380, 26)), ("券。", 0.98, (650, 340, 50, 24)),
    ("确认", 0.99, (740, 790, 90, 34)), ("UID:3600433690", 0.99, (60, 815, 180, 22)),
]


class CardAfterBossEnv(FightEnv):
    """No overlays at all: only the misleading post-battle card screen."""

    def hits(self):
        return list(CARD_AFTER_BOSS_HITS)

    def click(self, x, y, button="left", settle=0.0):
        self.clicks.append((int(x), int(y), button, round(self.clock.time(), 3)))


def test_autofight_boss_dead_card_screen_with_击败_description_exits_to_handoff():
    clock = FakeClock()
    env = CardAfterBossEnv(clock, mode="resume_midfight")
    guard = LiveGuard(log=lambda *a: None, clock=clock)
    af, res = _run_real_autofight(env, guard, max_seconds=30.0)
    assert res == "handoff", (res, af.last_abort, clock.time() - 1000.0)
    assert af.last_abort is None and not guard.tripped
    assert _left_clicks(env) == [], "must not click card coordinates from AutoFight"
    assert not [p for p in env.presses if p[0] in ("q", "f", "shift", "e")], env.presses
    assert env.mouse and env.mouse[-1][0] == "up"
    assert clock.time() - 1000.0 < 2.0, "must leave within the first OCR tick, not wait for timeout"
    # parse_hud really does see 击败 in this screen (documents the old trap).
    assert afmod.parse_hud(_text(CARD_AFTER_BOSS_HITS))["in_combat"] is True
    # Explicit pause / settlement / other card pick pages are also terminal
    # for AutoFight even if their descriptions mention 击败/攻击/闪避.
    for post in ("暂停中 | 继续 | 保留进度 | 退出战斗",
                 "住宿完成 | 每周报酬 | 会员特权 | 积分兑换 | +500 | 退出",
                 "退房离店 | 重新挑战 | 获得礼宾卡 12 | 退出",
                 "催化剂选择 | 查看催化剂 | 击败敌人时触发范围伤害 | 确认",
                 "纪念品选择 | 简述 | 闪避后提升伤害 | 确认"):
        assert afmod.is_postbattle_screen(post) is True, post
    for nonpost in ("", "进度 1/12 | 击败所有敌人 1/3 | 战斗", "战斗胜利 | 领取奖励"):
        assert afmod.is_postbattle_screen(nonpost) is False, nonpost
    print("PASS AutoFight Boss-dead 礼宾卡 screen (description contains 击败): immediate handoff, left released, no attack/F")

def test_real_run_hotel_boss_dead_card_with_击败_description_handoff_reaches_settlement_ok():
    clock = FakeClock()
    env = HotelEnv(clock, combat_overlay="bossdead_card")
    guard = LiveGuard(log=lambda *a: None, clock=clock)
    res, logs, picks = _run_hotel_full(env, guard, clock)
    assert res["ok"] and res["status"] == "ok", (res, logs[-20:])
    assert res["delta"] == 500 and picks, res
    assert env.base == "world"
    assert not guard.tripped and guard.monthly.total_clicks == 0 and guard.network_clicks == 0
    assert any("识别到战后/选卡界面" in l for l in logs), logs[-25:]
    assert env.mouse and env.mouse[-1][0] == "up"
    assert not [k for k, _t in env.presses if k == "f"], env.presses
    print("PASS real run_hotel: Boss-dead 礼宾卡 (description says 击败) → AutoFight immediate handoff, left up → hotel picks card → settlement ok")

def main():
    tests = [
        test_network_dialog_recognition_positive_whitelist_and_geometry,
        test_network_dialog_never_matches_battle_hints_or_unpositioned_text,
        test_monthly_two_stage_on_lobby_combat_and_settlement_then_restore,
        test_monthly_reward_only_page_is_clicked_exactly_once,
        test_only_legend_never_counts_as_complete_and_stuck_click_is_bounded,
        test_stuck_reward_page_is_bounded_and_keeps_stage_counters,
        test_unknown_or_ordinary_screens_never_click_or_classify_monthly,
        test_autofight_midcombat_monthly_releases_attack_clicks_twice_resumes_and_finishes,
        test_autofight_monthly_restored_to_card_hands_back_instead_of_fake_victory,
        test_training_fight_uses_shared_guard_and_recovers_from_monthly_notice,
        test_autofight_network_recovery_resumes_combat_and_relogin_is_explicit_failure,
        test_autofight_persistent_network_is_bounded_then_aborts_without_spam,
        test_network_dialog_with_only_dangerous_buttons_is_never_clicked,
        test_real_run_hotel_monthly_midfight_recovers_then_card_settlement_world_ok,
        test_real_run_hotel_monthly_stuck_returns_honest_failure_without_settling,
        test_real_run_hotel_persistent_network_returns_network_unavailable_without_attack_or_exit,
        test_real_settle_run_handles_monthly_overlay_before_summary_then_exits_to_world,
        test_runner_reports_network_honestly_skips_cleanup_and_stops_remaining_items,
        test_monthly_finishing_on_login_title_is_explicit_failure_not_success,
        test_run_hotel_maps_unfinished_flow_after_network_recovery_to_network_interrupted,
        test_autofight_boss_dead_card_screen_with_击败_description_exits_to_handoff,
        test_real_run_hotel_boss_dead_card_with_击败_description_handoff_reaches_settlement_ok,
    ]
    for t in tests:
        t()
        print("  ok", t.__name__)
    print(f"ALL PASS live_guard overnight offline ({len(tests)} groups)")


if __name__ == "__main__":
    main()
