# -*- coding: utf-8 -*-
"""Offline state-machine tests for settlement「再来一次」direct continuation.

Runs the *real* Trainer.run / enter_battle / claim_reward / _settle_with_again
against a scripted fake Live (no game process, input, network or screenshots).
The fake models the 2026-12-25 observed path: settlement click「再来一次」→ a
short loading transition → new battle HUD (matching the probe: timer +
「击败所有敌人：0/10」), then the existing AutoFight/leave/claim loop runs again.

Also covered: final budgeted round always exits; per-entry reuse reset; missing
button / missed click / unchanged settlement timeout fall back to「退出历练」→
world → existing in-place F; confirmation prompt is only cancelled, never
confirmed; stuck prompt / unknown screen abort without blind clicks.

Run:  python tools/test_trainer_again_after_claim_offline.py
"""
from __future__ import annotations

import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)

from tasks import training  # noqa: E402
import sc.vision as vision  # noqa: E402
import test_trainer_inplace_reentry_offline as base  # noqa: E402


BATTLE_HUD = ("Esc | 02:27.52 | ? | 击败所有敌人：0/10 | 简化模式 | 锁定 | "
              "化解 | 闪避Shift")
UID = "UID:12345678"


class AgainLive(base.FakeLive):
    """Fake Live whose settlement「再来一次」behaviour is scriptable."""

    def __init__(self, stamina=200, *, again_mode="battle", again_delay_reads=0, **kw):
        super().__init__(stamina=stamina, **kw)
        self.stamina_initial = int(stamina)
        self.again_mode = again_mode
        # 3 = two intermediate「加载中...」reads, third read is battle HUD.
        self.again_delay_reads = int(again_delay_reads)
        self.again_polls = 0
        self.again_delivered = 0
        self.again_loading_reads = 0
        self.again_entries = []       # battles actually started by「再来一次」
        self.fight_starts = []        # OCR phase when each real fight() was called
        self.text_clicks = []         # every click_text(word) attempt: (phase, word)

    def _settlement_text(self):
        return (f"历练成功 | 获得 双倍 | 消耗：{self.last_cost} | 退出历练 | "
                f"再来一次 | {UID}")

    def text(self):
        ph = self.phase
        if ph == "settlement" and self.again_mode == "missing":
            return (f"历练成功 | 获得 双倍 | 消耗：{self.last_cost} | 退出历练 | {UID}")
        if ph == "settlement" and self.again_mode == "missing_both":
            return f"历练成功 | 获得 双倍 | 消耗：{self.last_cost} | {UID}"
        if ph == "settlement_wait":  # click dispatched but game stayed on settlement
            return self._settlement_text()
        if ph == "again_loading":
            self.again_polls += 1
            self.again_loading_reads += 1
            if self.again_polls >= self.again_delay_reads:
                self.phase = "battle"
                return BATTLE_HUD
            return "加载中..."
        if ph == "again_confirm":
            return ("提示 | 是否消耗精力再次进入历练？ | 确认 | 取消 | "
                    + self._settlement_text())
        if ph == "unknown_loading":
            return "加载中..."
        if ph == "battle":
            return BATTLE_HUD
        return super().text()

    def click_text(self, txt, *a, **k):
        self.text_clicks.append((self.phase, txt))
        if txt == "再来一次":
            if self.phase not in ("settlement", "settlement_wait"):
                return False
            mode = self.again_mode
            if mode in ("missing", "missing_both", "click_miss"):
                return False  # no click dispatched
            if mode == "ignored_timeout":
                self.again_delivered += 1
                self.events.append(("again_done", self.phase))
                self.phase = "settlement_wait"
                return True
            if mode == "battle":
                self.again_delivered += 1
                self.events.append(("again_done", self.phase))
                self.again_entries.append((self.current_kind, self.selected))
                self.again_polls = 0
                self.phase = "again_loading" if self.again_delay_reads > 0 else "battle"
                return True
            if mode in ("confirm_cancel", "confirm_stuck"):
                self.again_delivered += 1
                self.events.append(("again_done", self.phase))
                self.phase = "again_confirm"
                return True
            if mode == "unknown":
                self.again_delivered += 1
                self.events.append(("again_done", self.phase))
                self.phase = "unknown_loading"
                return True
            if mode == "world":
                self.again_delivered += 1
                self.events.append(("again_done", self.phase))
                self.phase = "world_after_claim"
                return True
            raise AssertionError("unknown again_mode: %r" % (mode,))
        if txt == "取消":
            if self.phase == "again_confirm":
                self.events.append(("cancel", self.again_mode))
                if self.again_mode == "confirm_cancel":
                    self.phase = "settlement"
                # confirm_stuck: click is dispatched but the dialog does not go away.
                return True
            return False
        if txt in ("确认", "确定"):
            self.events.append(("confirm_clicked", self.phase, txt))
            return False
        if txt == "退出历练" and self.phase == "settlement_wait":
            self.phase = "settlement"
        return super().click_text(txt, *a, **k)


def _phases(live, name):
    return [e[1] for e in live.events if e[0] == name]


def _words(live):
    keep = ("再来一次", "退出历练", "取消", "确认", "确定")
    return [(ph, w) for ph, w in live.text_clicks if w in keep]


def _run(live, plan, *, stopped_on=None):
    """Run real Trainer.run; only nav/AutoFight/battle-exit are faked as before."""
    tr, logs = base._trainer(live)
    tr.AGAIN_BATTLE_TIMEOUT = 0.08
    tr.AGAIN_RECOVER_TIMEOUT = 0.04
    tr.AGAIN_POLL_INTERVAL = 0.002
    calls = {"fight": 0}

    def fight(*a, **k):
        live.fight_starts.append(live.phase)
        live.events.append(("fight", live.phase))
        calls["fight"] += 1
        if stopped_on and calls["fight"] in stopped_on:
            return "stopped"
        return "finished"

    tr.fight = fight
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        with mock.patch.object(vision, "Ocr", lambda: base.FakeOcr(live)):
            res = tr.run(plan=plan, start_stamina=live.stamina_initial,
                         simple_mode=True)
    finally:
        training.time.sleep = real_sleep
    return res, logs, tr


def _pairs(n):
    return ["finished", "claim:claimed"] * n


def test_three_rounds_auto60_middle_rounds_use_again_directly():
    live = AgainLive(stamina=200, again_mode="battle", again_delay_reads=3)
    plan = base._plan([base._entry(mode="auto60", stage="auto", cost=60, runs=3)])
    res, logs, tr = _run(live, plan)

    # Budget / accounting / claims are exactly as before; nothing re-charged here.
    assert res["planned_runs"] == 3 and res["planned_cost"] == 180, res
    assert res["runs_done"] == 3 and res["claims"] == 3, res
    assert res["results"] == _pairs(3), res["results"]
    assert res["claimed_costs"] == [60, 60, 60], res["claimed_costs"]
    e = res["entries"][0]
    assert (e["planned"], e["done"], e["claimed"], e["cost_settled"], e["status"]) == (
        3, 3, 3, 180, "ok"), e
    assert live.stamina == 20, live.stamina

    # Round 1 full route chooses auto=highest (四阶) and enters battle.
    # Round 2/3 are already in the new battle HUD: no enter_battle, no stage panel,
    # no exit-to-world, no F. Each one goes straight to the existing AutoFight.
    assert res["again_attempts"] == 2 and res["again_reentries"] == 2, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 0 and res["in_place_reentries"] == 0, res
    assert res["in_place_fallbacks"] == 0, res
    assert live.fight_starts == ["battle"] * 3, live.fight_starts
    assert live.selected_stages == ["四阶"], live.selected_stages
    assert live.battles_entered == [("实战锻炼", "四阶")], live.battles_entered
    assert live.again_entries == [("实战锻炼", "四阶"), ("实战锻炼", "四阶")], live.again_entries
    assert live.exits == 1, live.exits
    # Each click went through real OCR polling: loading frames were not mistaken
    # for battle; only the third read (battle HUD) was accepted.
    assert live.again_loading_reads == 6, live.again_loading_reads

    # Click sequence: again, again, then (final round only) exit. Never F after claim.
    assert _words(live) == [
        ("settlement", "再来一次"),
        ("settlement", "再来一次"),
        ("settlement", "退出历练"),
    ], _words(live)
    assert _phases(live, "cancel") == [] and _phases(live, "confirm_clicked") == []
    assert "world_after_claim" not in _phases(live, "f_up"), _phases(live, "f_up")
    # Full route only for first entry + the three claim trips; no extra F-route entry.
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 4, live.nav
    assert sum(1 for x in live.nav if x[0] == "click_dungeon_card") == 4, live.nav
    assert sum(1 for x in logs if "已确认进入新战斗 HUD" in x) == 2, logs
    assert sum(1 for x in logs if "跳过 enter_battle，直接 AutoFight" in x) == 2, logs
    assert any("点「退出历练」" in x and "回退" not in x for x in logs), logs
    print("PASS 3 rounds auto60: middle rounds click again -> confirm battle HUD -> AutoFight; last round exits")


def test_requested_runs_truncated_by_budget_exits_on_last_budgeted_round():
    # Requested 3 rounds, but auto60 budgets one 60-stamina unit per round and
    # only 120 is available -> budgeted planned=2. The second (last budgeted)
    # round must exit even though runs=3 was requested.
    live = AgainLive(stamina=120, again_mode="battle")
    plan = base._plan([base._entry(mode="auto60", stage="auto", cost=60, runs=3)])
    res, logs, tr = _run(live, plan)
    assert res["planned_runs"] == 2, res
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["results"] == _pairs(2), res["results"]
    assert res["claimed_costs"] == [60, 60], res["claimed_costs"]
    assert res["again_attempts"] == 1 and res["again_reentries"] == 1, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 0, res
    assert live.fight_starts == ["battle", "battle"], live.fight_starts
    assert live.selected_stages == ["四阶"], live.selected_stages
    assert live.exits == 1 and live.stamina == 0, (live.exits, live.stamina)
    assert _words(live) == [("settlement", "再来一次"), ("settlement", "退出历练")], _words(live)
    print("PASS budget-truncated plan: again only while a budgeted round remains; final exits")


def test_single_budgeted_round_never_clicks_again():
    live = AgainLive(stamina=100, again_mode="battle")
    plan = base._plan([base._entry(mode="fixed", stage="二阶", cost=30, runs=1)])
    res, logs, tr = _run(live, plan)
    assert res["planned_runs"] == 1 and res["runs_done"] == 1 and res["claims"] == 1, res
    assert res["results"] == _pairs(1), res["results"]
    assert res["again_attempts"] == 0 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 0, res
    assert live.exits == 1 and live.again_delivered == 0, (live.exits, live.again_delivered)
    assert ("settlement", "再来一次") not in live.text_clicks, live.text_clicks
    assert _words(live) == [("settlement", "退出历练")], _words(live)
    assert not any(e[0] == "again_done" for e in live.events), live.events
    print("PASS single/only budgeted round: exits normally, zero「再来一次」clicks")


def test_multi_entry_resets_again_and_each_entry_final_exits():
    live = AgainLive(stamina=240, again_mode="battle", again_delay_reads=3)
    plan = base._plan([
        base._entry(kind="实战锻炼", category="日常筹备", stage="auto",
                    mode="fixed", cost=30, runs=2),
        base._entry(kind="燃烧实验", category="潜质探索", stage="二阶",
                    mode="fixed", cost=30, runs=2),
    ])
    res, logs, tr = _run(live, plan)
    assert res["planned_runs"] == 4 and res["runs_done"] == 4 and res["claims"] == 4, res
    assert res["results"] == _pairs(4), res["results"]
    assert res["claimed_costs"] == [30, 30, 30, 30], res["claimed_costs"]
    assert [(e["status"], e["done"], e["claimed"], e["cost_settled"]) for e in res["entries"]] == [
        ("ok", 2, 2, 60), ("ok", 2, 2, 60)], res["entries"]
    # Per entry: first round full route selects stage (auto=四阶 / fixed=二阶);
    # its second round comes from again with the same kind/stage; then exits.
    assert live.selected_stages == ["四阶", "二阶"], live.selected_stages
    assert live.battles_entered == [("实战锻炼", "四阶"), ("燃烧实验", "二阶")], live.battles_entered
    assert live.again_entries == [("实战锻炼", "四阶"), ("燃烧实验", "二阶")], live.again_entries
    assert live.fight_starts == ["battle"] * 4, live.fight_starts
    assert res["again_attempts"] == 2 and res["again_reentries"] == 2, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 0 and res["in_place_reentries"] == 0, res
    assert live.exits == 2 and live.stamina == 120, (live.exits, live.stamina)
    assert _words(live) == [
        ("settlement", "再来一次"), ("settlement", "退出历练"),
        ("settlement", "再来一次"), ("settlement", "退出历练"),
    ], _words(live)
    # Entry 1 final exited even though entry 2 remained; entry 2 re-routed fully.
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 6, live.nav
    print("PASS multi-entry: again only within same entry; each entry final exits; auto/stage honoured")


def test_missing_again_or_missed_click_falls_back_to_exit_and_inplace_f():
    for mode, expect_log in (("missing", "未见「再来一次」"),
                             ("click_miss", "未能点到「再来一次」")):
        live = AgainLive(stamina=60, again_mode=mode)
        plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=2)])
        res, logs, tr = _run(live, plan)
        assert res["runs_done"] == 2 and res["claims"] == 2, (mode, res)
        assert res["results"] == _pairs(2), (mode, res["results"])
        assert res["claimed_costs"] == [30, 30], (mode, res["claimed_costs"])
        # No again click was counted as delivered; exactly one exit fallback per middle round.
        assert res["again_attempts"] == 0 and res["again_reentries"] == 0, (mode, res)
        assert res["again_fallbacks"] == 1 and res["again_uncertain"] == 0, (mode, res)
        # Existing verifiable fallback: exit -> world -> in-place F -> stage -> battle.
        assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 1, (mode, res)
        assert res["in_place_fallbacks"] == 0, (mode, res)
        assert live.fight_starts == ["battle", "battle"], (mode, live.fight_starts)
        assert live.selected_stages == ["四阶", "四阶"], (mode, live.selected_stages)
        assert live.battles_entered == [("实战锻炼", "四阶")] * 2, (mode, live.battles_entered)
        assert live.again_entries == [], (mode, live.again_entries)
        assert live.exits == 2 and live.stamina == 0, (mode, live.exits, live.stamina)
        expected_words = [("settlement", "退出历练"), ("settlement", "退出历练")]
        if mode == "click_miss":
            # The production code tried OCR once, got no hit; no second attempt.
            expected_words = [("settlement", "再来一次")] + expected_words
        assert _words(live) == expected_words, (mode, _words(live))
        assert sum(1 for x in logs if expect_log in x) == 1, (mode, logs)
        assert any("原地重进：原地 F 已打开选阶面板" in x for x in logs), (mode, logs)
    print("PASS missing again button / missed click: no retry, exit fallback + existing in-place F completes 2 rounds")


def test_missing_both_buttons_stops_without_blind_click():
    live = AgainLive(stamina=60, again_mode="missing_both")
    plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=2)])
    res, logs, tr = _run(live, plan)
    # Reward was claimed and its cost recorded once, but no known button existed.
    assert res["runs_done"] == 1 and res["claims"] == 1 and res["claimed_costs"] == [30], res
    assert res["results"] == ["finished", "claim:claimed", "again_uncertain"], res["results"]
    assert res["again_attempts"] == 0 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 1, res
    assert res["in_place_attempts"] == 0, res
    assert res["stop_reason"] == "again_uncertain" and res["entries"][0]["status"] == "failed", res
    assert live.exits == 0 and live.again_delivered == 0, (live.exits, live.again_delivered)
    assert _words(live) == [], _words(live)
    assert live.fight_starts == ["battle"], live.fight_starts
    assert any("缺「退出历练」或状态不明" in x for x in logs), logs
    print("PASS missing both buttons: no blind click/no retry, claimed cost kept, explicit again_uncertain")


def test_click_sent_but_settlement_stays_times_out_then_exits_once():
    live = AgainLive(stamina=60, again_mode="ignored_timeout")
    plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=2)])
    res, logs, tr = _run(live, plan)
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["results"] == _pairs(2), res["results"]
    assert res["claimed_costs"] == [30, 30], res["claimed_costs"]
    assert res["again_attempts"] == 1 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 1 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 1, res
    assert live.again_delivered == 1 and live.exits == 2, (live.again_delivered, live.exits)
    # One single「再来一次」click, no retry loop; then exactly one fallback exit.
    assert _words(live) == [
        ("settlement", "再来一次"), ("settlement_wait", "退出历练"),
        ("settlement", "退出历练"),
    ], _words(live)
    assert live.fight_starts == ["battle", "battle"], live.fight_starts
    assert any("结算页仍可确认 → 回退「退出历练」" in x for x in logs), logs
    print("PASS click sent but settlement unchanged: bounded timeout, one exit fallback, no repeated again")


def test_confirmation_prompt_is_cancelled_never_confirmed_then_exit_fallback():
    live = AgainLive(stamina=60, again_mode="confirm_cancel")
    plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=2)])
    res, logs, tr = _run(live, plan)
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["results"] == _pairs(2), res["results"]
    assert res["claimed_costs"] == [30, 30], res["claimed_costs"]
    assert res["again_attempts"] == 1 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 1 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 1, res
    assert live.exits == 2 and live.stamina == 0, (live.exits, live.stamina)
    assert _words(live) == [
        ("settlement", "再来一次"),
        ("again_confirm", "取消"),
        ("settlement", "退出历练"),
        ("settlement", "退出历练"),
    ], _words(live)
    assert _phases(live, "confirm_clicked") == [], live.events
    assert _phases(live, "cancel") == ["confirm_cancel"], live.events
    assert any("不点确认" in x for x in logs), logs
    assert any("确认提示已取消" in x for x in logs), logs
    print("PASS confirmation/energy prompt after again: click cancel only, never confirm; exit -> in-place F fallback")


def test_stuck_confirmation_stops_uncertain_once_even_with_on_fail_skip():
    live = AgainLive(stamina=90, again_mode="confirm_stuck")
    plan = base._plan([
        base._entry(kind="实战锻炼", category="日常筹备", stage="auto",
                    mode="fixed", cost=30, runs=2),
        base._entry(kind="燃烧实验", category="潜质探索", stage="auto",
                    mode="fixed", cost=30, runs=1),
    ], on_fail="skip")
    res, logs, tr = _run(live, plan)
    assert res["planned_runs"] == 3, res
    # Only round 1 completed; its reward is still counted/recorded exactly once.
    assert res["runs_done"] == 1 and res["claims"] == 1, res
    assert res["claimed_costs"] == [30] and res["claimed_cost_evidence"][0]["expected"] == 30, res
    assert res["results"] == ["finished", "claim:claimed", "again_uncertain"], res["results"]
    assert res["again_attempts"] == 1 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 1, res
    assert res["in_place_attempts"] == 0, res
    e = res["entries"][0]
    assert (e["status"], e["reason"], e["done"], e["claimed"], e["cost_settled"]) == (
        "failed", "again_uncertain", 1, 1, 30), e
    assert res["stop_reason"] == "again_uncertain", res
    # Unknown dialog state must not continue to the next entry even with on_fail=skip.
    assert len(res["entries"]) == 1, res["entries"]
    assert live.fight_starts == ["battle"] and live.stamina == 60, (live.fight_starts, live.stamina)
    assert live.exits == 0, live.exits
    assert _words(live) == [("settlement", "再来一次"), ("again_confirm", "取消")], _words(live)
    assert _phases(live, "cancel") == ["confirm_stuck"], live.events
    assert _phases(live, "confirm_clicked") == [], live.events
    # Initial entry + its single claim trip only; entry 2 (燃烧实验) was never opened.
    cards = [x[1] for x in live.nav if x[0] == "click_dungeon_card"]
    assert cards == ["实战锻炼", "实战锻炼"], live.nav
    assert any("不再点击，停止本条" in x for x in logs), logs
    print("PASS stuck confirmation: cancel attempted once only, no confirm/exit/retry, uncertain stops plan despite on_fail=skip")


def test_unknown_screen_after_again_times_out_without_any_blind_input():
    live = AgainLive(stamina=60, again_mode="unknown", again_delay_reads=0)
    plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=2)])
    res, logs, tr = _run(live, plan)
    assert res["runs_done"] == 1 and res["claims"] == 1 and res["claimed_costs"] == [30], res
    assert res["results"] == ["finished", "claim:claimed", "again_uncertain"], res["results"]
    assert res["again_attempts"] == 1 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 1, res
    assert res["in_place_attempts"] == 0 and res["in_place_fallbacks"] == 0, res
    assert res["stop_reason"] == "again_uncertain", res
    assert (res["entries"][0]["status"], res["entries"][0]["reason"]) == ("failed", "again_uncertain"), res
    assert live.exits == 0 and live.fight_starts == ["battle"], (live.exits, live.fight_starts)
    # Only the single again click; no exit/cancel/confirm/F after it.
    assert _words(live) == [("settlement", "再来一次")], _words(live)
    assert live.again_delivered == 1, live.again_delivered
    assert any("超时仍无法确认新战斗/世界/可回退结算页" in x for x in logs), logs
    print("PASS unknown loading after again: bounded timeout, zero blind follow-up input, explicit again_uncertain")


def test_again_returns_to_world_uses_existing_inplace_f_not_exit_again():
    live = AgainLive(stamina=60, again_mode="world")
    plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=2)])
    res, logs, tr = _run(live, plan)
    assert res["runs_done"] == 2 and res["claims"] == 2, res
    assert res["results"] == _pairs(2), res["results"]
    assert res["claimed_costs"] == [30, 30], res["claimed_costs"]
    assert res["again_attempts"] == 1 and res["again_reentries"] == 0, res
    assert res["again_fallbacks"] == 1 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 1 and res["in_place_reentries"] == 1, res
    assert res["in_place_fallbacks"] == 0, res
    # Round 1 was already in world -> next round uses existing in-place F (no extra exit).
    assert live.exits == 1 and live.stamina == 0, (live.exits, live.stamina)
    assert live.fight_starts == ["battle", "battle"], live.fight_starts
    assert live.selected_stages == ["四阶", "四阶"], live.selected_stages
    assert _words(live) == [("settlement", "再来一次"), ("settlement", "退出历练")], _words(live)
    assert "world_after_claim" in _phases(live, "f_up"), _phases(live, "f_up")
    assert any("确认已在开放世界（未确认新战斗）" in x for x in logs), logs
    print("PASS again unexpectedly returns to world: next round uses existing in-place F, final still exits")


def test_fight_stopped_in_again_round_stops_without_claim_exit_or_reentry():
    live = AgainLive(stamina=90, again_mode="battle", again_delay_reads=3)
    plan = base._plan([base._entry(mode="fixed", stage="auto", cost=30, runs=3)])
    res, logs, tr = _run(live, plan, stopped_on={2})
    assert res["planned_runs"] == 3 and res["planned_cost"] == 90, res
    assert res["runs_done"] == 1 and res["claims"] == 1, res
    assert res["claimed_costs"] == [30], res["claimed_costs"]
    assert res["results"] == ["finished", "claim:claimed", "stopped"], res["results"]
    e = res["entries"][0]
    assert (e["status"], e["reason"], e["done"], e["claimed"], e["cost_settled"]) == (
        "stopped", "stopped", 1, 1, 30), e
    assert res["stop_reason"] == "stopped", res
    assert res["again_attempts"] == 1 and res["again_reentries"] == 1, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 0, res
    # Round 2 really entered by again and was handed to AutoFight; stopped -> no
    # further claim, exit click, enter_battle or retry in that round.
    assert live.fight_starts == ["battle", "battle"], live.fight_starts
    assert live.exits == 0 and live.stamina == 60, (live.exits, live.stamina)
    assert _words(live) == [("settlement", "再来一次")], _words(live)
    assert [x[0] for x in live.nav].count("goto_todo_lilian") == 2, live.nav
    assert any("AutoFight：stopped" in x for x in logs), logs
    print("PASS AutoFight stopped in again-started round: stop propagates, no extra claim/exit/enter/retry")


if __name__ == "__main__":
    test_three_rounds_auto60_middle_rounds_use_again_directly()
    test_requested_runs_truncated_by_budget_exits_on_last_budgeted_round()
    test_single_budgeted_round_never_clicks_again()
    test_multi_entry_resets_again_and_each_entry_final_exits()
    test_missing_again_or_missed_click_falls_back_to_exit_and_inplace_f()
    test_missing_both_buttons_stops_without_blind_click()
    test_click_sent_but_settlement_stays_times_out_then_exits_once()
    test_confirmation_prompt_is_cancelled_never_confirmed_then_exit_fallback()
    test_stuck_confirmation_stops_uncertain_once_even_with_on_fail_skip()
    test_unknown_screen_after_again_times_out_without_any_blind_input()
    test_again_returns_to_world_uses_existing_inplace_f_not_exit_again()
    test_fight_stopped_in_again_round_stops_without_claim_exit_or_reentry()
    print("ALL PASS trainer again-after-claim direct continuation offline state machine")
