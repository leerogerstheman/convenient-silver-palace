# -*- coding: utf-8 -*-
"""Offline state-machine tests for post-claim in-place re-entry (刷体力续轮).

No game process / real input / network / real screenshots.  A scripted fake
Live models the open world, hourglass panels, settlement page and battle HUD;
the *real* Trainer.run / enter_battle / reenter_battle_in_place / choose_stage /
claim_reward code runs.  Only low-level navigation (ESC menu → todo → card,
AutoFight, battle-exit) and Paddle OCR are faked; F keys, coordinate clicks,
stage detection, stamina gates and settlement parsing are the production code.

Run:  python tools/test_trainer_inplace_reentry_offline.py
"""
from __future__ import annotations

import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402

from tasks import training, stamina_cost as scost  # noqa: E402
import sc.vision as vision  # noqa: E402

CLAIM_PANEL = ("可消耗精力领取对应奖励 | 消耗x30获取奖励 | 消耗x60获取2倍奖励 | "
               "放弃奖励 | 领取奖励")


class FakeG:
    """Keyboard facade: records every F/W key as an event tied to the screen phase."""

    def __init__(self, live):
        self.live = live
        self.downs = []
        self.ups = []

    def key_down(self, key):
        self.downs.append(key)
        self.live.events.append(("f_down" if key == "f" else "key_down", self.live.phase, key))

    def key_up(self, key):
        self.ups.append(key)
        if key == "f":
            # _tap_f() records key_down → sleep → key_up; the game reacts on release.
            # Record the phase the key was pressed in (before the fake UI reacts).
            ph = self.live.phase
            self.live.on_f_pressed()
            self.live.events.append(("f_up", ph))
        else:
            self.live.events.append(("key_up", self.live.phase, key))


class FakeOcr:
    """Only the reward panel is read through Ocr(); stage rows use real cv2 detection."""

    def __init__(self, live):
        self.live = live

    def read(self, img, min_score=0.3):
        lv = self.live
        if lv.phase != "claim_panel":
            return []
        lv.ocr_count += 1
        if lv.ocr_count % 2 == 1:
            return [("消耗x30获取奖励", 0.95, (500, 500, 200, 30)),
                    ("消耗x60获取2倍奖励", 0.95, (500, 560, 220, 30))]
        return [("领取奖励", 0.95, (850, 600, 100, 40))]


class FakeLive:
    def __init__(self, stamina=200, unlocked=("一阶", "二阶", "三阶", "四阶"), *,
                 ignore_first_inplace_f=0, block_inplace_f=False,
                 uncertain_on_inplace_f=False, fade_after_first_exit=False,
                 reopen_claim_after_claim=False, drop_after_first_claim_to=None,
                 settlement_display_base=False):
        self.g = FakeG(self)
        self.stamina = int(stamina)
        self.unlocked = tuple(unlocked)
        self.phase = "world_start"
        self.events = []          # ordered ("f_up"/"nav_goto_todo"/"click_text"/"exit_done"/...)
        self.nav = []             # only full-route navigation calls
        self.pending = False      # unclaimed reward waiting at the hourglass
        self.current_kind = "实战锻炼"
        self.selected = None
        self.selected_cost = None
        self.last_cost = None
        self.selected_stages = [] # one entry per battle actually entered
        self.battles_entered = []
        self.exits = 0
        self.ocr_count = 0
        # Scripted deviation knobs (all default = healthy path).
        self.ignore_first_inplace_f = int(ignore_first_inplace_f)
        self.block_inplace_f = bool(block_inplace_f)
        self.uncertain_on_inplace_f = bool(uncertain_on_inplace_f)
        self.fade_after_first_exit = bool(fade_after_first_exit)
        self.reopen_claim_after_claim = bool(reopen_claim_after_claim)
        self.drop_after_first_claim_to = drop_after_first_claim_to
        # Real 2026-12-30 x60 shape: click() really charges 60, but the settlement
        # page prints the base price 30 alongside three "双倍" reward badges.
        self.settlement_display_base = bool(settlement_display_base)
        self._dropped = False
        self.frame_arr = np.zeros((870, 1538, 3), np.uint8)
        for i, st in enumerate(training.STAGES):
            if st in self.unlocked:
                y0, y1 = training.STAGE_ROWS[i]
                self.frame_arr[y0:y1, 20:245] = 190

    # ---- Live surface used by Trainer
    def frame(self):
        return self.frame_arr

    def text(self):
        ph = self.phase
        if ph == "world_fade":
            return "加载中..."
        if ph in ("world_start", "world_after_battle", "world_after_claim", "world_landed_full"):
            base = f"召唤马匹 功能轮盘 精力 {self.stamina}/240"
            if ph == "world_landed_full":
                base += " 开启历练"
            return base
        if ph == "map_fastmove":
            return "快速移动 | 前往 | 消耗精力"
        if ph == "stage_panel":
            title = (f"{self.current_kind}·{self.selected}" if self.selected
                     else "请选择阶位")
            return f"{title} | 精力 {self.stamina}/240 | 进入历练"
        if ph == "claim_panel":
            return f"{CLAIM_PANEL} | 精力 {self.stamina}/240"
        if ph == "settlement":
            if self.settlement_display_base and self.selected_cost == 60:
                return ("历练成功 | 获得 | 双倍 | 双倍 | 双倍 | 3800 | 150 | 3800 | 150 | "
                        "消耗：30 | 退出历练 | 再来一次 | UID:12345678")
            return (f"历练成功 | 获得 双倍 | 消耗：{self.last_cost} | 退出历练 | 再来一次 | "
                    "UID:12345678")
        if ph == "battle":
            return "Esc | 02:27.33 | 击败所有敌人 10/10 | 锁定 | 化解 | 闪避Shift"
        if ph == "unknown_loading":
            return "加载中..."
        return ""

    def texts(self):
        return []

    def save(self, *a, **k):
        return None

    def press(self, key):
        self.events.append(("press", self.phase, key))

    def click(self, x, y, *a, **k):
        self.events.append(("click", self.phase, x, y))
        if self.phase == "stage_panel":
            for st, xy in training.STAGE_XY.items():
                if tuple(xy) == (x, y):
                    self.selected = st
                    self.selected_stages.append(st)
                    return
            raise AssertionError(f"click outside stage rows: {(x, y)}")
        if self.phase == "claim_panel":
            if y >= 600:  # 右下「领取奖励」
                cost = self.selected_cost or 60
                self.stamina -= cost
                self.last_cost = cost
                self.pending = False
                if self.drop_after_first_claim_to is not None and not self._dropped:
                    self.stamina = int(self.drop_after_first_claim_to)
                    self._dropped = True
                self.phase = "settlement"
            else:  # 选档：x30 行 y≈515，x60 行 y≈575
                self.selected_cost = 60 if y >= 550 else 30

    def click_text(self, txt, *a, **k):
        self.events.append(("click_text", self.phase, txt))
        if txt == "快速移动" and self.phase == "map_fastmove":
            self.phase = "world_landed_full"
            return True
        if txt == "进入历练" and self.phase == "stage_panel":
            self.battles_entered.append((self.current_kind, self.selected))
            self.phase = "battle"
            return True
        if txt == "退出历练" and self.phase == "settlement":
            self.exits += 1
            self.phase = ("world_fade" if (self.fade_after_first_exit and self.exits == 1)
                          else "world_after_claim")
            self.events.append(("exit_done", self.phase))
            return True
        return False

    # ---- scripted world reactions
    def on_f_pressed(self):
        ph = self.phase
        if ph == "world_after_claim":
            if self.reopen_claim_after_claim:
                self.phase = "claim_panel"
                self.selected_cost = None
                self.ocr_count = 0
                return
            if self.block_inplace_f:
                return  # F lost: world remains, no panel opens
            if self.ignore_first_inplace_f > 0:
                self.ignore_first_inplace_f -= 1
                return  # first F missed, still in open world
            if self.uncertain_on_inplace_f:
                self.phase = "unknown_loading"
                return
            self.phase = "stage_panel"
            self.selected = None
            return
        if ph == "world_landed_full":
            if self.pending:
                self.phase = "claim_panel"
                self.selected_cost = None
                self.ocr_count = 0
            else:
                self.phase = "stage_panel"
                self.selected = None
            return
        # Any other screen: F must NOT have been sent by production code in these tests.


def _entry(**kw):
    base = {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
            "cost": 30, "mode": "fixed", "runs": 1}
    base.update(kw)
    return base


def _plan(entries, **kw):
    p = {"entries": entries, "reserve": 0, "on_short": "stop", "on_fail": "stop"}
    p.update(kw)
    return p


def _trainer(live):
    logs = []
    tr = training.Trainer(live, log=lambda *a: logs.append(" ".join(str(x) for x in a)))

    def goto(category="日常筹备"):
        live.nav.append(("goto_todo_lilian", category))
        live.events.append(("nav_goto_todo", live.phase))
        live.phase = "map_fastmove"
        return True

    def card(name):
        live.nav.append(("click_dungeon_card", name))
        live.events.append(("nav_card", live.phase))
        live.current_kind = name
        return True

    def fight(*a, **k):
        live.events.append(("fight", live.phase))
        return "finished"

    def leave(*a, **k):
        live.events.append(("leave", live.phase))
        live.pending = True
        live.phase = "world_after_battle"
        return True

    tr.goto_todo_lilian = goto
    tr._click_dungeon_card = card
    tr.fight = fight
    tr.leave_battle_to_world = leave
    # Keep timeout-driven negative paths fast; positive paths are immediate.
    tr.IN_PLACE_PANEL_TIMEOUT = 0.03
    tr.IN_PLACE_WORLD_TIMEOUT = 0.03
    return tr, logs


def _run(live, plan, **kw):
    tr, logs = _trainer(live)
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        with mock.patch.object(vision, "Ocr", lambda: FakeOcr(live)):
            res = tr.run(plan=plan, start_stamina=live.stamina, simple_mode=True, **kw)
    finally:
        training.time.sleep = real_sleep
    return res, live, logs, tr


def _f_phases(live, name="f_up"):
    return [e[1] for e in live.events if e[0] == name]


def test_three_rounds_auto60_inplace_after_claim():
    """User's 3-round auto60 run: round 2/3 entries are F→stage→enter only."""
    live = FakeLive(stamina=200)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=3)])
    res, live, logs, tr = _run(live, plan)
    # Planning/gates/reporting unchanged.
    assert res["planned_runs"] == 3 and res["planned_cost"] == 180, res
    assert res["runs_done"] == 3 and res["claims"] == 3, res
    assert res["results"] == ["finished", "claim:claimed"] * 3, res["results"]
    assert res["claimed_costs"] == [60, 60, 60], res["claimed_costs"]
    e = res["entries"][0]
    assert (e["planned"], e["done"], e["claimed"], e["cost_settled"], e["status"]) == (
        3, 3, 3, 180, "ok"), e
    assert live.stamina == 20, live.stamina
    assert res["in_place_attempts"] == 2 and res["in_place_reentries"] == 2, res
    assert res["in_place_fallbacks"] == 0, res
    # auto = highest unlocked; stage validation still runs on every in-place round.
    assert live.selected_stages == ["四阶", "四阶", "四阶"], live.selected_stages
    assert live.battles_entered == [("实战锻炼", "四阶")] * 3, live.battles_entered
    # First entry + each round's post-battle claim keep the original full route;
    # the two next-round entries in between are direct in-place F presses.
    phases = _f_phases(live)
    assert phases == ["world_landed_full", "world_landed_full", "world_after_claim",
                      "world_landed_full", "world_after_claim", "world_landed_full"], phases
    assert sum(1 for x in live.nav if x[0] == "goto_todo_lilian") == 4, live.nav
    assert sum(1 for x in live.nav if x[0] == "click_dungeon_card") == 4, live.nav
    assert sum(1 for ev in live.events if ev[0] == "click_text" and ev[2] == "快速移动") == 4
    # Immediately after each claim's exit-to-world, the next action is one short F:
    # no goto_todo/F2, card, quick-move or coordinate click in between.
    for idx, ev in enumerate(live.events):
        if ev[0] == "f_up" and ev[1] == "world_after_claim":
            prev_exit = max(j for j in range(idx) if live.events[j][0] == "exit_done")
            between = live.events[prev_exit + 1:idx]
            assert [b[0] for b in between] == ["f_down"], between
    # No extra F after the final claim: the last F belongs to the final claim trip.
    last_f = max(i for i, ev in enumerate(live.events) if ev[0] == "f_up")
    last_exit = max(i for i, ev in enumerate(live.events) if ev[0] == "exit_done")
    assert last_f < last_exit and live.exits == 3, (last_f, last_exit, live.exits)
    assert sum(1 for ev in live.events if ev[0] == "f_down") == 6
    assert any("原地重进：原地 F 已打开选阶面板" in x for x in logs), logs
    print("PASS 3 rounds auto60: round2/3 re-enter by in-place F→stage→enter; no extra F on last round")



def test_three_rounds_auto60_double_display_base30_books_180():
    """Real 2026-12-30 mismatch shape on the in-place 3-round state machine.

    Each x60 double-reward claim really deducts 60 from stamina, but its settlement
    OCR snapshot prints "消耗：30" with three "双倍" badges.  The real Trainer run must
    book 60/round (180 total, cost_settled 180) while keeping the exact in-place flow.
    """
    live = FakeLive(stamina=200, settlement_display_base=True)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=3)])
    res, live, logs, tr = _run(live, plan)
    assert res["planned_runs"] == 3 and res["planned_cost"] == 180, res
    assert res["runs_done"] == 3 and res["claims"] == 3, res
    assert res["results"] == ["finished", "claim:claimed"] * 3, res["results"]
    assert res["claimed_costs"] == [60, 60, 60], res["claimed_costs"]
    e = res["entries"][0]
    assert (e["planned"], e["done"], e["claimed"], e["cost_settled"], e["status"]) == (
        3, 3, 3, 180, "ok"), e
    # Fake game really charged 60 per claim: bookkeeping now agrees with the balance.
    assert live.stamina == 20, live.stamina
    assert live.exits == 3 and sum(1 for ev in live.events if ev[0] == "f_down") == 6
    assert res["in_place_attempts"] == 2 and res["in_place_reentries"] == 2, res
    assert res["in_place_fallbacks"] == 0, res
    assert live.selected_stages == ["四阶", "四阶", "四阶"], live.selected_stages
    assert live.battles_entered == [("实战锻炼", "四阶")] * 3, live.battles_entered
    phases = _f_phases(live)
    assert phases == ["world_landed_full", "world_landed_full", "world_after_claim",
                      "world_landed_full", "world_after_claim", "world_landed_full"], phases
    ev = res["claimed_cost_evidence"]
    assert len(ev) == 3, ev
    for k, x in enumerate(ev):
        assert x["entry"] == 0 and x["round"] == k + 1 and x["expected"] == 60, x
        assert x["reading"] == 30 and x["displayed_reading"] == 30, x   # raw page still audited
        assert x["effective"] == 60 and x["effective"] * 3 == 180, x    # booked actual charge
        assert x["trusted"] is True and x["converted"] is True and x["repaired"] is False, x
        assert x["conversion"] == scost.DOUBLE_BASE_DISPLAY and x["double_badges"] == 3, x
        assert x["frame"] is None and x["evidence_json"] is None, x     # FakeLive has no save()
    assert tr.last_settlement["reading"] == 30 and tr.last_settlement["effective_cost"] == 60
    assert any("折算 30×2=60/轮 计入实际消耗" in x for x in logs), logs
    print("PASS 3 rounds auto60 double-display: OCR printed 30/badges but 60/round booked (180); in-place flow unchanged")


def test_first_inplace_f_missed_retries_once_then_enters():
    live = FakeLive(stamina=200, ignore_first_inplace_f=1)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=3)])
    res, live, logs, tr = _run(live, plan)
    assert res["runs_done"] == 3 and res["claims"] == 3, res
    assert res["in_place_attempts"] == 2 and res["in_place_reentries"] == 2, res
    assert res["in_place_fallbacks"] == 0, res
    phases = _f_phases(live)
    # Round 2: F missed at world_after_claim, bounded retry succeeds; round 3 one F.
    assert phases == ["world_landed_full", "world_landed_full", "world_after_claim",
                      "world_after_claim", "world_landed_full", "world_after_claim",
                      "world_landed_full"], phases
    assert any("短暂停顿后原地再试一次（最多一次）" in x for x in logs), logs
    assert sum(1 for x in live.nav if x[0] == "goto_todo_lilian") == 4, live.nav
    print("PASS missed first in-place F: short wait + one retry, still no full-route fallback")


def test_inplace_f_blocked_falls_back_to_original_route_exactly_once():
    live = FakeLive(stamina=120, block_inplace_f=True)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=2)])
    res, live, logs, tr = _run(live, plan)
    # Round 1 normal; round 2 entry: two bounded in-place F attempts fail, then
    # exactly one original full route enters the same dungeon/stage.
    assert res["planned_runs"] == 2, res
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["results"] == ["finished", "claim:claimed"] * 2, res["results"]
    assert res["claimed_costs"] == [60, 60], res["claimed_costs"]
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 0, res
    assert res["in_place_fallbacks"] == 1, res
    phases = _f_phases(live)
    assert phases == ["world_landed_full", "world_landed_full",
                      "world_after_claim", "world_after_claim",
                      "world_landed_full", "world_landed_full"], phases
    # Full route calls: initial entry + claim1 + one fallback entry + claim2.
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 4, live.nav
    assert [x[0] for x in live.nav].count("click_dungeon_card") == 4, live.nav
    assert sum(1 for ev in live.events if ev[0] == "click_text" and ev[2] == "快速移动") == 4
    assert live.selected_stages == ["四阶", "四阶"], live.selected_stages
    assert any("回退原有完整路线一次" in x for x in logs), logs
    assert any("原地 F ×2 后仍未唤出已知面板" in x for x in logs), logs
    print("PASS blocked in-place F: at most 2 F taps then exactly one original-route fallback")


def test_inplace_f_uncertain_screen_no_second_blind_f_and_one_fallback():
    live = FakeLive(stamina=120, uncertain_on_inplace_f=True)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=2)])
    res, live, logs, tr = _run(live, plan)
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 0, res
    assert res["in_place_fallbacks"] == 1, res
    phases = _f_phases(live)
    # Exactly one F at world_after_claim: after it the screen became uncertain, so
    # production code must not tap F a second time; original route recovers once.
    assert phases == ["world_landed_full", "world_landed_full",
                      "world_after_claim", "world_landed_full", "world_landed_full"], phases
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 4, live.nav
    assert any("不再按 F，回退原路线" in x for x in logs), logs
    print("PASS uncertain screen after in-place F: no second blind F, one safe fallback")


def test_claim_exit_not_yet_world_no_f_then_fallback():
    live = FakeLive(stamina=120, fade_after_first_exit=True)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=2)])
    res, live, logs, tr = _run(live, plan)
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 0, res
    assert res["in_place_fallbacks"] == 1, res
    phases = _f_phases(live)
    # No F was sent while the exit transition was still on screen.
    assert "world_after_claim" not in phases, phases
    assert phases == ["world_landed_full", "world_landed_full",
                      "world_landed_full", "world_landed_full"], phases
    assert any("未确认回到开放世界（不按 F）" in x for x in logs), logs
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 4, live.nav
    print("PASS claim exit transition not world: zero blind F, one original-route fallback")


def test_unexpected_claim_panel_after_claim_aborts_without_spending():
    live = FakeLive(stamina=120, reopen_claim_after_claim=True)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=2)])
    res, live, logs, tr = _run(live, plan)
    assert res["runs_done"] == 1 and res["claims"] == 1, res
    assert res["claimed_costs"] == [60], res["claimed_costs"]
    assert res["results"] == ["finished", "claim:claimed", "in_place_unexpected_claim"], res["results"]
    e = res["entries"][0]
    assert (e["status"], e["reason"], e["done"], e["claimed"]) == (
        "failed", "in_place_unexpected_claim", 1, 1), e
    assert res["stop_reason"] == "in_place_unexpected_claim", res
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 0, res
    assert res["in_place_fallbacks"] == 0, res
    # The only in-place F opened a claim panel: ESC closes it; no option/reward
    # coordinate click, no second claim, no new battle and no fallback spending.
    assert _f_phases(live) == ["world_landed_full", "world_landed_full", "world_after_claim"]
    assert sum(1 for ev in live.events if ev[0] == "click_text" and ev[2] == "快速移动") == 2
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 2, live.nav
    assert len(live.battles_entered) == 1 and live.stamina == 60, (live.battles_entered, live.stamina)
    esc = [ev for ev in live.events if ev[0] == "press" and ev[2] == "esc"]
    assert len(esc) == 1, live.events
    assert any("出现领奖面板而非选阶面板" in x for x in logs), logs
    print("PASS unexpected claim panel after claimed: ESC only, no re-claim/no extra spending")


def test_stamina_guard_before_inplace_f_does_not_touch_f_or_nav():
    live = FakeLive(stamina=120, drop_after_first_claim_to=29)
    plan = _plan([_entry(mode="auto60", stage="auto", cost=60, runs=2)])
    res, live, logs, tr = _run(live, plan)
    assert res["runs_done"] == 1 and res["claims"] == 1, res
    e = res["entries"][0]
    assert (e["status"], e["reason"], e["done"], e["claimed"]) == (
        "short", "insufficient", 1, 1), e
    assert res["results"] == ["finished", "claim:claimed"], res["results"]
    assert res["in_place_attempts"] == 0 and res["in_place_reentries"] == 0, res
    assert res["in_place_fallbacks"] == 0, res
    # Only initial entry + round-1 claim F remain; no F after the stamina gate stopped round 2.
    assert _f_phases(live) == ["world_landed_full", "world_landed_full"]
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 2, live.nav
    assert any("不再进入" in x for x in logs), logs
    print("PASS runtime stamina guard stops before in-place F / navigation")


def test_multi_entry_resets_reuse_and_keeps_auto_highest():
    live = FakeLive(stamina=120)
    plan = _plan([
        _entry(kind="实战锻炼", category="日常筹备", stage="二阶", mode="fixed", cost=30, runs=2),
        _entry(kind="燃烧实验", category="潜质探索", stage="auto", mode="fixed", cost=30, runs=1),
    ])
    res, live, logs, tr = _run(live, plan)
    assert res["planned_runs"] == 3 and res["runs_done"] == 3 and res["claims"] == 3, res
    assert res["claimed_costs"] == [30, 30, 30], res["claimed_costs"]
    assert [(e["status"], e["done"], e["claimed"]) for e in res["entries"]] == [
        ("ok", 2, 2), ("ok", 1, 1)], res["entries"]
    # Entry 1 round 2 uses in-place F (requested 二阶 honoured); entry 2's FIRST round
    # is a different kind/category and must NOT reuse: full route, auto=四阶.
    assert live.selected_stages == ["二阶", "二阶", "四阶"], live.selected_stages
    assert live.battles_entered == [("实战锻炼", "二阶"), ("实战锻炼", "二阶"),
                                    ("燃烧实验", "四阶")], live.battles_entered
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 1, res
    assert res["in_place_fallbacks"] == 0, res
    phases = _f_phases(live)
    # in-place only once (entry1 round2); all other entries/claims are full-route F.
    assert phases.count("world_after_claim") == 1, phases
    assert phases == ["world_landed_full", "world_landed_full", "world_after_claim",
                      "world_landed_full", "world_landed_full", "world_landed_full"], phases
    gotos = [x for x in live.nav if x[0] == "goto_todo_lilian"]
    assert [(cat) for _, cat in gotos] == ["日常筹备"] * 3 + ["潜质探索"] * 2, gotos
    # The second entry's first F comes from world_landed_full (full route), never stale in-place.
    assert phases[4] == "world_landed_full"
    print("PASS multi-entry: reuse reset across entries/dungeons; fixed stage & auto-highest both honoured")


if __name__ == "__main__":
    test_three_rounds_auto60_inplace_after_claim()
    test_three_rounds_auto60_double_display_base30_books_180()
    test_first_inplace_f_missed_retries_once_then_enters()
    test_inplace_f_blocked_falls_back_to_original_route_exactly_once()
    test_inplace_f_uncertain_screen_no_second_blind_f_and_one_fallback()
    test_claim_exit_not_yet_world_no_f_then_fallback()
    test_unexpected_claim_panel_after_claim_aborts_without_spending()
    test_stamina_guard_before_inplace_f_does_not_touch_f_or_nav()
    test_multi_entry_resets_reuse_and_keeps_auto_highest()
    print("ALL PASS trainer in-place re-entry offline state machine")
