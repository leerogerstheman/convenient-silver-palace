"""Offline tests for the new daily runner, hotel parsers and hub helpers."""
from __future__ import annotations

import os
import sys
from contextlib import ExitStack
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sc import i18n  # noqa: E402
from sc import live as sc_live  # noqa: E402

i18n.set_language("zh")

import tasks.coffee  # noqa: E402
import tasks.gift  # noqa: E402
import tasks.hotel  # noqa: E402
import tasks.hub  # noqa: E402
import tasks.rewards  # noqa: E402
import tasks.runner as runner  # noqa: E402
import tasks.training  # noqa: E402
import tasks.vine  # noqa: E402
from tasks.hub import parse_weekly_points  # noqa: E402
from tasks.hotel import (classify, parse_progress, parse_settlement,  # noqa: E402
                         parse_weekly)

PLAN = {
    "launch": True, "auto": True,
    "auto_sub": {"stamina": True, "vine": True, "coffee": True},
    "gift": True, "reward": True,
    "reward_sub": {"estate": True, "roaming": True},
    "hotel": True, "end": True,
    "end_sub": {"close_game": False, "close_script": False},
    "stamina": {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
                "runs": 2, "cost": 30, "ensure_settings": False},
    "vine": {"claims": 1}, "coffee": {"claims": 1},
    "hotel_cfg": {"tier": 1, "difficulty": 1, "rooms": 1, "runs": 1},
    "gift_pref": {"mode": "lowest", "preferred": ""},
}


def test_pure_helpers():
    assert runner.enabled_items(PLAN) == [
        "launch", "auto.stamina", "auto.vine", "auto.coffee", "gift",
        "reward.estate", "reward.roaming", "hotel"]
    p = dict(PLAN)
    p["auto_sub"] = {"stamina": False, "vine": False, "coffee": False}
    p["end_sub"] = {"close_game": True, "close_script": True}
    assert runner.enabled_items(p) == ["launch", "gift", "reward.estate",
                                       "reward.roaming", "hotel",
                                       "end.close_game", "end.close_script"]
    p["auto"] = False
    p["reward"] = False
    p["end"] = False
    assert runner.enabled_items(p) == ["launch", "gift", "hotel"]
    rows = runner.plan_rows(PLAN)
    assert [r["id"] for r in rows] == runner.enabled_items(PLAN)
    assert "精力 -60" in runner.expected_text("auto.stamina", PLAN), runner.expected_text("auto.stamina", PLAN)
    assert "每周积分" in runner.expected_text("hotel", PLAN)
    assert runner.is_world_text("Alt | 功能轮盘Tab | 冲刺Shift")
    assert not runner.is_world_text("会员特权 | 每周报酬 | 0/3000 | 功能轮盘Tab")
    assert not runner.is_world_text("进度 | 1/12 | 摩登时代层级 | 功能轮盘Tab")

    assert parse_progress("B | Esc | 进度 | 1/12 | 战斗") == (1, 12)
    assert parse_progress("进度 12/12") == (12, 12)
    assert parse_progress("无") == (None, None)
    assert parse_weekly("会员特权 | 0/54 | 每周报酬 | 200/3000 | Lv.0 | 30/100") == (200, 3000)
    assert parse_weekly("每周报酬 +40 会员特权 +5 积分兑换 +10") == (None, None)
    assert parse_weekly_points("每周积分0/3000") == (0, 3000)
    assert parse_weekly_points("每周积分 137/3000") == (137, 3000)
    assert parse_weekly_points("每周积分200/3000") == (200, 3000)
    st = parse_settlement("住宿中止 | 难度1 1/12 | 每周报酬 | 会员特权 | 积分兑换 | +40 | +5 | +10 | 退出")
    assert st["weekly"] == 40 and st["membership"] == 5 and st["exchange"] == 10, st
    st2 = parse_settlement("住宿中止 | 难度11/12 | 每周报酬 | 会员特权 | 积分兑换 | +40 | +10 | 退出")
    assert st2["weekly"] == 40 and st2["exchange"] == 10 and st2["membership"] is None, st2
    assert st["kind"] == "住宿中止" and st["progress"] == [1, 12], st
    assert classify("暂停中 | 进度 | 1/12 | 继续 | 保留进度 | 退出战斗") == "pause"
    assert classify("催化剂选择 | 烟黄晶 | 确认") == "card"
    assert classify("礼宾卡选择 | 无血的加护 | 确认") == "card"
    assert classify("B | Esc | 进度 | 1/12 | 与目标交互后开启战斗 | 开启战斗") == "room_idle"
    assert classify("B | Esc | 进度 | 1/12 | 选择一扇门进入下一房间") == "room_door"
    assert classify("Esc | 03:35.13 | 击败所有敌人：3/6 | 简化模式") == "combat"
    assert classify("战斗胜利") == "combat_end"
    assert classify("客房寻珍 | 当前进度可获得以上奖励，是否结算？ | 取消 | 确认") == "exit_confirm"
    assert classify("住宿中止 | 难度1 1/12 | 每周报酬 | 会员特权 | 积分兑换 | +40 | 退出") == "settlement"
    assert classify("推荐队伍等级 | 等级30 | 登记入住") == "tier"
    assert classify("会员特权 | 每周报酬 | 0/3000 | 摩登时代层级") == "lobby"
    print("PASS pure helper parsers")


class FakeGame:
    alive = True
    hwnd = 1


class FakeCtx:
    def __init__(self, game=None):
        self.game = game or FakeGame()
        self.launched = 0
        self.closed = 0

    def get_game(self):
        return self.game

    def launch(self):
        self.launched += 1
        return True

    def close_game(self):
        self.closed += 1
        self.game.alive = False
        return True


def _live_text(text):
    class FakeLive:
        def __init__(self, *a, **k):
            self.g = FakeGame()
        def text(self, *a, **k):
            return text
        def press(self, *a, **k):
            pass
    return FakeLive


def test_runner_status_and_dispatch():
    events = []

    def emit(ev):
        events.append(ev)

    plan = dict(PLAN)
    plan["end_sub"] = {"close_game": True, "close_script": True}
    ctx = FakeCtx()
    r = runner.DailyRunner(ctx, plan, log=lambda *a: None, emit=emit)
    seen = {}

    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(sc_live, "Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(tasks.hub, "read_stamina", side_effect=[100, 40]))
        stack.enter_context(mock.patch.object(
            tasks.training, "run_training",
            lambda *a, **k: (seen.update({"stamina": k}) or
                             {"results": ["finished", "claim:claimed",
                                          "finished", "claim:claimed"], "cost": 30})))
        stack.enter_context(mock.patch.object(
            tasks.vine, "run_vine",
            lambda *a, **k: (seen.update({"vine": k}) or
                             {"stop": "done", "runs": [1], "claimed": 1, "world": True})))
        stack.enter_context(mock.patch.object(
            tasks.coffee, "run_coffee",
            lambda *a, **k: (seen.update({"coffee": k}) or
                             {"stop": "done", "won": True, "served": 61, "claimed": 1,
                              "cost": 6, "preview": 100, "world": True,
                              "requested_runs": k.get("runs", 1), "completed_runs": 1,
                              "runs": [{"run": 1, "won": True, "served": 61,
                                        "claimed": 1, "cost": 6, "preview": 100}]})))
        stack.enter_context(mock.patch.object(
            tasks.gift, "give_gift_once",
            lambda *a, **k: (seen.update({"gift": k}) or
                             {"ok": True, "gift": "永生花束", "trust": 200,
                              "before": 3, "after": 2, "elapsed": 60})))
        stack.enter_context(mock.patch.object(
            tasks.rewards, "estate_claim",
            lambda *a, **k: {"ok": True, "status": "claimed", "claimed": 1,
                             "detail": "已领取地产收益"}))
        stack.enter_context(mock.patch.object(
            tasks.rewards, "roaming_claim_f2",
            lambda *a, **k: {"ok": True, "status": "claimed", "points_before": 70,
                             "points_after": 100, "tasks_claimed": 2,
                             "tiers_claimed": [100], "detail": "领取任务奖励 2 次、活跃礼包 1 个"}))
        stack.enter_context(mock.patch.object(
            tasks.hotel, "run_hotel",
            lambda *a, **k: {"ok": True, "status": "ok", "weekly_before": 0,
                             "weekly_after": 40, "delta": 40, "settled": True,
                             "rooms_cleared": 1, "rewards": [{"weekly": 40,
                                                              "membership": 5, "exchange": 10}],
                             "elapsed": 120.0}))
        report = r.run()

    assert report["ok"], report
    assert ctx.launched == 0, "game already in world → no launch"
    assert ctx.closed == 1, "close_game called"
    assert report["close_script"] is True, report
    assert seen["stamina"]["runs"] == 2 and seen["stamina"]["cost"] == 30
    statuses = {e["id"]: e["status"] for e in events if e.get("type") == "result"}
    assert statuses == {"launch": "ok", "auto.stamina": "ok", "auto.vine": "ok",
                        "auto.coffee": "ok", "gift": "ok", "reward.estate": "ok",
                        "reward.roaming": "ok", "hotel": "ok",
                        "end.close_game": "ok", "end.close_script": "ok"}, statuses
    done = [e for e in events if e.get("type") == "done"]
    assert done and done[-1]["ok"] is True
    # No launch when already in world (text contains 功能轮盘).
    print("PASS runner happy path, verification events & close_script flag")


def test_runner_mismatch_detection():
    events = []
    plan = dict(PLAN)
    plan.update({"launch": False, "auto": True,
                 "auto_sub": {"stamina": True, "vine": False, "coffee": False},
                 "gift": False, "reward": False, "hotel": False, "end": False})
    ctx = FakeCtx()
    r = runner.DailyRunner(ctx, plan, log=lambda *a: None, emit=events.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(sc_live, "Live", _live_text("功能轮盘")))
        # Stamina does not drop as expected (100→90 instead of 100→40).
        stack.enter_context(mock.patch.object(tasks.hub, "read_stamina", side_effect=[100, 90]))
        stack.enter_context(mock.patch.object(
            tasks.training, "run_training",
            lambda *a, **k: {"results": ["finished", "claim:claimed"]}))
        r.run()
    res = [e for e in events if e.get("type") == "result"][0]
    assert res["status"] == "mismatch", res
    assert "实测精力仅净减少 10" in res["detail"] and "不足以确认预期消耗 60" in res["detail"], res
    assert "-60" in res["expected"], res["expected"]
    # gift no task → skip, not failure
    events2 = []
    plan2 = dict(plan)
    plan2.update({"auto": False, "gift": True})
    r2 = runner.DailyRunner(FakeCtx(), plan2, log=lambda *a: None, emit=events2.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(sc_live, "Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(
            tasks.gift, "give_gift_once",
            lambda *a, **k: {"ok": False, "skipped": "today_no_gift_task"}))
        r2.run()
    res2 = [e for e in events2 if e.get("type") == "result"][0]
    assert res2["status"] == "skip", res2
    # hotel mismatch when weekly points do not increase
    events3 = []
    plan3 = dict(plan)
    plan3.update({"auto": False, "hotel": True})
    r3 = runner.DailyRunner(FakeCtx(), plan3, log=lambda *a: None, emit=events3.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(sc_live, "Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(
            tasks.hotel, "run_hotel",
            lambda *a, **k: {"ok": False, "status": "mismatch", "weekly_before": 40,
                             "weekly_after": 40, "settled": True, "rooms_cleared": 1,
                             "rewards": [{"weekly": 0}], "elapsed": 50.0,
                             "detail": "结算后每周积分没有增加"}))
        r3.run()
    res3 = [e for e in events3 if e.get("type") == "result"][0]
    assert res3["status"] == "mismatch", res3
    print("PASS runner mismatch/skip detection")


def test_stamina_settlement_cost():
    """Settlement OCR cost is authoritative; natural regen must not false-fail."""
    events = []
    plan = dict(PLAN)
    plan.update({"launch": False, "auto": True,
                 "auto_sub": {"stamina": True, "vine": False, "coffee": False},
                 "gift": False, "reward": False, "hotel": False, "end": False,
                 "stamina": {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
                             "runs": 1, "cost": 30, "ensure_settings": False}})
    r = runner.DailyRunner(FakeCtx(), plan, log=lambda *a: None, emit=events.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(sc_live, "Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(tasks.hub, "read_stamina", side_effect=[144, 115]))
        stack.enter_context(mock.patch.object(
            tasks.training, "run_training",
            lambda *a, **k: {"results": ["finished", "claim:claimed"], "cost": 30,
                             "claimed_costs": [30]}))
        r.run()
    res = [e for e in events if e.get("type") == "result"][0]
    assert res["status"] == "ok", res
    assert "结算页确认消耗 30" in res["actual"], res["actual"]
    assert "自然恢复" in res["actual"], res["actual"]
    # Settlement says 30 but only 20 was actually consumed → mismatch.
    events.clear()
    r2 = runner.DailyRunner(FakeCtx(), plan, log=lambda *a: None, emit=events.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(sc_live, "Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(tasks.hub, "read_stamina", side_effect=[144, 124]))
        stack.enter_context(mock.patch.object(
            tasks.training, "run_training",
            lambda *a, **k: {"results": ["finished", "claim:claimed"], "cost": 30,
                             "claimed_costs": [20]}))
        r2.run()
    res2 = [e for e in events if e.get("type") == "result"][0]
    assert res2["status"] == "mismatch" and "20" in res2["detail"], res2
    print("PASS stamina settlement cost vs natural regeneration")


def test_dry_run_sends_nothing():
    events = []
    ctx = FakeCtx()
    r = runner.DailyRunner(ctx, PLAN, log=lambda *a: None, emit=events.append, dry=True)
    report = r.run()
    assert report["ok"] and ctx.launched == 0 and ctx.closed == 0
    statuses = [e["status"] for e in events if e.get("type") == "result"]
    assert statuses == ["planned"] * len(statuses) and len(statuses) == 8, statuses
    print("PASS dry run is no-op")


def main():
    test_pure_helpers()
    test_runner_status_and_dispatch()
    test_runner_mismatch_detection()
    test_stamina_settlement_cost()
    test_dry_run_sends_nothing()
    print("test_runner_offline OK")


if __name__ == "__main__":
    main()
