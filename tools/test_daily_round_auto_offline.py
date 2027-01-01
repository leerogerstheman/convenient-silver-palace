"""Offline regression for the "auto highest rounds, 60 stamina per round" mode.

No game process, real input, network, user config or real stamina is used:
all config files live in throw-away temp dirs and every game interaction is a
fake. Covers pure planning boundaries, Trainer execution, DailyRunner
configuration/report reconciliation, the real native Qt widgets (visible
option, disabled Runs input, persistence, English) and the optional HTML
schema. Run with QT_QPA_PLATFORM=offscreen.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from contextlib import ExitStack
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from sc import config, i18n  # noqa: E402

i18n.set_language("zh")

from tasks import runner, stamina_plan as sp, training, hub  # noqa: E402
from gui import web_daily_plan as dp  # noqa: E402


def _entry(**kw):
    base = {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
            "cost": 30, "mode": "auto60", "runs": 1}
    base.update(kw)
    return base


# ---------------------------------------------------------------- pure logic
def test_auto60_boundaries():
    for alias in ("auto60", "AUTO60", "auto_60", "max60", "自动最高", "按60精力算"):
        assert sp.normalize_entry({"mode": alias})["mode"] == "auto60", alias
    # Unknown modes still fall back to fixed; legacy auto/fixed are untouched.
    assert sp.normalize_entry({"mode": "weird"})["mode"] == "fixed"
    assert sp.normalize_entry({"mode": "auto"})["mode"] == "auto"
    assert sp.normalize_entry({"mode": "fixed"})["mode"] == "fixed"
    assert sp.MODES == ("fixed", "auto", "auto60")
    assert sp.AUTO60_COST == 60 and sp.AUTO60_MAX_RUNS == 4

    cases = [(None, 0), (-5, 0), (0, 0), (29, 0), (30, 0), (59, 0),
             (60, 1), (89, 1), (90, 1), (119, 1),
             (120, 2), (179, 2), (180, 3), (239, 3),
             (240, 4), (241, 4), (999, 4)]
    for stamina, expected in cases:
        assert sp.auto60_runs(stamina) == expected, (stamina, expected)
        for cost in (30, 60):
            for runs in (1, 8):            # runs is ignored by auto60
                a = sp.allocate({"entries": [_entry(cost=cost, runs=runs)]}, stamina)
                row = a["entries"][0]
                assert row["planned"] == expected, (stamina, cost, runs, row)
                assert row["budget_cost"] == 60, row
                assert row["runs"] == runs, row
                assert a["planned_budget"] == expected * 60, a
                # Actual expected charge still follows the chosen reward tier.
                assert a["planned_cost"] == expected * cost, (stamina, cost, a)
                if stamina is None:
                    assert row["reason"] == "stamina_unknown"
                elif expected == 0:
                    assert row["reason"] == "insufficient"
                else:
                    assert row["reason"] == ""
    # The numeric boundary is 60, not the actual 30 tier: 59/30 -> 0, 119/30 -> 1.
    assert sp.allocate({"entries": [_entry(cost=30)]}, 59)["planned_runs"] == 0
    assert sp.allocate({"entries": [_entry(cost=30)]}, 119)["planned_runs"] == 1
    # 30-cost auto60 at full stamina deliberately plans 4 x 30 = 120 real cost,
    # not the 8 runs that the legacy auto mode would spend.
    a30 = sp.allocate({"entries": [_entry(cost=30)]}, 240)
    assert (a30["planned_runs"], a30["planned_cost"], a30["planned_budget"]) == (4, 120, 240)
    a_auto = sp.allocate({"entries": [_entry(mode="auto", cost=30, runs=8)]}, 240)
    assert (a_auto["planned_runs"], a_auto["planned_cost"], a_auto["planned_budget"]) == (8, 240, 240)
    a60 = sp.allocate({"entries": [_entry(cost=60)]}, 240)
    assert (a60["planned_runs"], a60["planned_cost"], a60["planned_budget"]) == (4, 240, 240)
    # Existing auto_runs keeps its actual-tier semantics.
    assert sp.auto_runs(240, 30, 0, 8) == 8 and sp.auto_runs(240, 60, 0, 8) == 4
    assert sp.auto_runs(119, 30, 0, 8) == 3 and sp.auto_runs(119, 60, 0, 8) == 1

    # Reserve is removed before taking 60-based rounds; overflow is capped at 240.
    reserve_cases = [(240, 0, 4), (240, 30, 3), (240, 60, 3), (240, 120, 2),
                     (240, 180, 1), (240, 239, 0), (240, 240, 0),
                     (239, 60, 2), (119, 60, 0), (300, 60, 3)]
    for stamina, reserve, expected in reserve_cases:
        assert sp.auto60_runs(stamina, reserve) == expected, (stamina, reserve)
        a = sp.allocate({"entries": [_entry(cost=30)], "reserve": reserve}, stamina)
        assert a["planned_runs"] == expected, (stamina, reserve, a)
        assert a["planned_cost"] == expected * 30 and a["planned_budget"] == expected * 60
    # Disabled entries never plan or consume budget.
    a = sp.allocate({"entries": [_entry(enabled=False, cost=30), _entry(mode="fixed")]}, 240)
    assert a["entries"][0]["planned"] == 0 and a["entries"][0]["reason"] == "disabled"
    assert a["entries"][1]["planned"] == 1 and a["planned_runs"] == 1
    print("PASS auto60 pure boundaries / reserve / cap / actual-cost separation")


def test_auto60_multi_entry_priority():
    # Fixed entries (even later) reserve their real cost first. Autos then share
    # the remaining budget in row order, each auto60 round consuming 60.
    plan = {"entries": [
        _entry(kind="实战锻炼", cost=30, runs=8),                 # auto60
        _entry(kind="动机分析", cost=30, mode="fixed", runs=2),    # fixed 60
        _entry(kind="燃烧实验", category="潜质探索", cost=60, mode="auto", runs=8),
        _entry(kind="凝结实验", category="潜质探索", cost=60, runs=8),  # auto60
    ]}
    a = sp.allocate(plan, 240)
    assert [x["planned"] for x in a["entries"]] == [3, 2, 0, 0], a
    assert [x["reason"] for x in a["entries"]] == ["", "", "insufficient", "insufficient"], a
    assert [x["budget_cost"] for x in a["entries"]] == [60, 30, 60, 60], a
    assert a["fixed_required_cost"] == 60
    assert a["planned_runs"] == 5
    assert a["planned_cost"] == 3 * 30 + 2 * 30 == 150   # real expected spend
    assert a["planned_budget"] == 3 * 60 + 2 * 30 == 240  # planning budget
    # Reversed rows: the later fixed row is still protected (2 runs), while the
    # earlier auto60 (cost60) now has priority over the other auto entries and
    # takes the 180 remaining budget as 3 runs (actual 180). The last auto60
    # has no budget left. This is order priority, never an overrun of 240.
    a_rev = sp.allocate({"entries": list(reversed(plan["entries"]))}, 240)
    assert [x["planned"] for x in a_rev["entries"]] == [3, 0, 2, 0], a_rev
    assert a_rev["planned_runs"] == 5 and a_rev["planned_cost"] == 240, a_rev
    assert a_rev["planned_budget"] == 240, a_rev

    # Two auto entries: earlier row wins the shared remainder.
    a2 = sp.allocate({"entries": [
        _entry(mode="auto", cost=30, runs=8),
        _entry(cost=30, runs=8),
    ]}, 240)
    assert [x["planned"] for x in a2["entries"]] == [8, 0], a2
    assert a2["planned_cost"] == 240 and a2["planned_budget"] == 240
    # A capped legacy auto consumes only its actual cost; auto60 uses 60/round.
    a3 = sp.allocate({"entries": [
        _entry(mode="auto", cost=30, runs=2),
        _entry(cost=30, runs=8),
    ]}, 240)
    assert [x["planned"] for x in a3["entries"]] == [2, 3], a3
    assert a3["planned_cost"] == 2 * 30 + 3 * 30 == 150
    assert a3["planned_budget"] == 2 * 30 + 3 * 60 == 240
    # Reserve + fixed: 240 - 60 reserve = 180; fixed 60 leaves 120 -> auto60 x2.
    a4 = sp.allocate({"entries": [
        _entry(kind="动机分析", mode="fixed", cost=60, runs=1),
        _entry(cost=30, runs=8),
    ], "reserve": 60}, 240)
    assert [x["planned"] for x in a4["entries"]] == [1, 2], a4
    assert (a4["planned_runs"], a4["planned_cost"], a4["planned_budget"]) == (3, 120, 180), a4
    # Unreadable stamina: auto60 (like auto) plans 0; fixed keeps legacy planning.
    a5 = sp.allocate({"entries": [_entry(cost=30), _entry(mode="fixed", runs=2)]}, None)
    assert [x["planned"] for x in a5["entries"]] == [0, 2], a5
    assert a5["entries"][0]["reason"] == "stamina_unknown"

    st = sp.stats({"entries": [
        _entry(cost=30, runs=8), _entry(cost=60, runs=2, enabled=False),
        _entry(mode="auto", cost=30, runs=8), _entry(mode="fixed", cost=30, runs=2),
    ]})
    assert st["auto60"] == 1 and st["auto"] == 1 and st["fixed"] == 1, st
    assert st["fixed_cost"] == 60 and st["fixed_runs"] == 2, st
    # Historical stats shape is unchanged when auto60 is not used.
    assert "auto60" not in sp.stats({"entries": [_entry(mode="auto")]})
    print("PASS auto60 multi-entry budget / priority / stats")


def test_auto60_config_roundtrip():
    with tempfile.TemporaryDirectory(prefix="csp_auto60_cfg_") as td:
        old_path = config.PATH
        try:
            config.PATH = os.path.join(td, "config.json")
            raw = {"daily": {"stamina_plan": {
                "entries": [_entry(cost=30, runs=1),
                            _entry(kind="动机分析", mode="fixed", cost=60, runs=2)],
                "reserve": 60, "on_short": "skip", "on_fail": "skip"}}}
            with open(config.PATH, "w", encoding="utf-8") as f:
                json.dump(raw, f, ensure_ascii=False)
            cfg = config.load()
            p = cfg["daily"]["stamina_plan"]
            assert p["entries"][0] == {"enabled": True, "category": "日常筹备",
                                       "kind": "实战锻炼", "stage": "一阶", "cost": 30,
                                       "mode": "auto60", "runs": 1}, p["entries"][0]
            assert p["reserve"] == 60 and p["on_short"] == "skip"
            # Legacy mirror carries the first row's display fields only.
            assert cfg["daily"]["stamina"] == {"category": "日常筹备", "kind": "实战锻炼",
                                               "stage": "一阶", "runs": 1, "cost": 30,
                                               "ensure_settings": False}
            config.save(cfg)
            again = config.load()["daily"]["stamina_plan"]
            assert again == p, (again, p)
        finally:
            config.PATH = old_path
    print("PASS auto60 config load/save roundtrip")


# ---------------------------------------------------------------- trainer fake
class _Live:
    def __init__(self, state, unknown=False):
        self.g = object()
        self.state = state
        self.unknown = unknown
        self.log = lambda *a, **k: None

    def text(self):
        if self.unknown or self.state["stamina"] is None:
            return "召唤马匹 功能轮盘"
        return f"召唤马匹 精力 {self.state['stamina']}/240"

    def press(self, *a, **k):
        pass

    def click_text(self, *a, **k):
        return True


def _fake_methods(state, regen=0, after_claim=None):
    def enter(self, **kw):
        state["entered"].append(dict(kw))
        if kw.get("claim_only"):
            cost = int(kw.get("cost", 0))
            state["stamina"] -= cost
            state["claims"].append(cost)
            self.last_settlement_cost = cost
            if regen:
                state["stamina"] += int(regen)
            if after_claim is not None:
                after_claim(state)
            return "claimed"
        state["battles"] += 1
        return "battle"

    def fight(self, *a, **k):
        return "finished"

    def leave(self, *a, **k):
        return True

    return enter, fight, leave


def _new_state(stamina, unknown=False):
    return {"stamina": None if unknown else stamina, "battles": 0, "claims": [], "entered": []}


def _run_trainer(plan, start, *, regen=0, after_claim=None, unknown=False):
    state = _new_state(start, unknown)
    live = _Live(state, unknown)
    tr = training.Trainer(live, log=lambda *a: None)
    enter, fight, leave = _fake_methods(state, regen, after_claim)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(training.time, "sleep", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(training.Trainer, "enter_battle", enter))
        stack.enter_context(mock.patch.object(training.Trainer, "fight", fight))
        stack.enter_context(mock.patch.object(training.Trainer, "leave_battle_to_world", leave))
        if unknown:
            stack.enter_context(mock.patch.object(hub, "read_stamina", return_value=None))
        res = tr.run(plan=copy.deepcopy(plan), start_stamina=(None if unknown else start),
                     simple_mode=True)
    return res, state


def test_trainer_auto60_real_run_loop():
    cases = [
        # cost, start, reserve, runs, expected_planned, expected_final
        (30, 240, 0, 8, 4, 120),
        (30, 240, 0, 1, 4, 120),     # manual runs=1 is ignored: still highest 4
        (60, 240, 0, 8, 4, 0),
        (30, 239, 0, 8, 3, 149),     # remainder below 60 is kept
        (60, 239, 0, 8, 3, 59),
        (30, 119, 0, 8, 1, 89),
        (30, 300, 0, 8, 4, 180),     # reading above 240 is capped
        (30, 240, 60, 8, 3, 150),    # reserve 60 -> 180 budget; actual only 90
        (60, 240, 60, 8, 3, 60),     # reserve preserved exactly
    ]
    for cost, start, reserve, runs, planned, final in cases:
        plan = {"entries": [_entry(cost=cost, runs=runs)], "reserve": reserve,
                "on_short": "stop", "on_fail": "stop"}
        res, state = _run_trainer(plan, start)
        tag = (cost, start, reserve, runs)
        assert res["planned_runs"] == planned, (tag, res)
        assert res["planned_cost"] == planned * cost, (tag, res)
        assert res["planned_budget"] == planned * 60, (tag, res)
        assert res["runs_done"] == planned and res["claims"] == planned, (tag, res)
        assert res["claimed_costs"] == [cost] * planned, (tag, res["claimed_costs"])
        assert res["results"] == ["finished", "claim:claimed"] * planned, (tag, res["results"])
        assert state["battles"] == planned and state["claims"] == [cost] * planned, (tag, state)
        assert state["stamina"] == final, (tag, state)
        e = res["entries"][0]
        assert (e["status"], e["planned"], e["done"], e["claimed"], e["cost_settled"]) == (
            "ok", planned, planned, planned, planned * cost), (tag, e)
        assert (e["mode"], e["cost"], e["budget_cost"], e["runs_requested"]) == (
            "auto60", cost, 60, runs), (tag, e)
    print("PASS auto60 Trainer actual loops (30/60 tiers, reserve, remainder, cap, runs ignored)")


def test_trainer_auto60_short_unknown_regen_and_guard():
    # 59 stamina cannot fund a 60-based round even at the real 30 tier.
    res, state = _run_trainer({"entries": [_entry(cost=30, runs=8)]}, 59)
    assert res["planned_runs"] == 0 and res["results"] == [], res
    assert state["battles"] == 0 and state["claims"] == [] and state["stamina"] == 59
    e = res["entries"][0]
    assert (e["status"], e["reason"], e["planned"], e["done"]) == ("skipped", "insufficient", 0, 0), e
    assert res["stop_reason"] == "insufficient"

    # Unreadable stamina -> auto60 plans 0, never blindly enters.
    res, state = _run_trainer({"entries": [_entry(cost=30, runs=8)]}, None, unknown=True)
    assert res["planned_runs"] == 0 and state["battles"] == 0 and state["claims"] == [], (res, state)
    assert res["entries"][0]["reason"] == "stamina_unknown"
    assert res["stop_reason"] == "stamina_unknown"

    # Natural regeneration is not assumed while planning: start 239 -> 3 runs,
    # even if generous regen arrives after each claim it does not extend the plan.
    res, state = _run_trainer({"entries": [_entry(cost=30, runs=8)]}, 239, regen=30)
    assert res["planned_runs"] == 3 and res["runs_done"] == 3 and state["battles"] == 3, res
    assert state["stamina"] == 239, state

    # Runtime guard also uses the 60 basis. Planned 3 at 180; an external drop
    # leaves 59 before round 3 (enough for the real 30 cost, not for 60) -> stop.
    def after_claim(state):
        if len(state["claims"]) == 2:
            state["stamina"] = 59

    res, state = _run_trainer({"entries": [_entry(cost=30, runs=8)]}, 180,
                              after_claim=after_claim)
    assert state["battles"] == 2 and state["claims"] == [30, 30], state
    e = res["entries"][0]
    assert res["planned_runs"] == 3 and res["runs_done"] == 2 and res["claims"] == 2, res
    assert (e["status"], e["reason"], e["planned"], e["done"]) == ("short", "insufficient", 3, 2), e
    assert res["stop_reason"] == "insufficient"
    assert state["stamina"] == 59

    # Fixed cost60 first + auto60 cost30 second at 240: auto budget is 180 -> 3.
    plan = {"entries": [_entry(kind="动机分析", mode="fixed", cost=60, runs=1),
                        _entry(cost=30, runs=8)], "on_short": "stop", "on_fail": "stop"}
    res, state = _run_trainer(plan, 240)
    assert [e["planned"] for e in res["entries"]] == [1, 3], res["entries"]
    assert res["planned_runs"] == 4 and res["planned_cost"] == 150 and res["planned_budget"] == 240, res
    assert state["claims"] == [60, 30, 30, 30] and state["stamina"] == 90, state
    assert [e["status"] for e in res["entries"]] == ["ok", "ok"], res["entries"]
    print("PASS auto60 shortage / unknown / regen / runtime guard / mixed costs")


# ---------------------------------------------------------------- runner fake
class _FakeCtx:
    def __init__(self):
        self.game = object()

    def get_game(self):
        return self.game


def _config_plan(entries, reserve=0, on_short="stop"):
    """Build a daily plan through the real config.load() from a temp file."""
    with tempfile.TemporaryDirectory(prefix="csp_auto60_runner_") as td:
        old_path = config.PATH
        try:
            config.PATH = os.path.join(td, "config.json")
            raw = {"daily": {
                "launch": False, "auto": True,
                "auto_sub": {"stamina": True, "vine": False, "coffee": False},
                "gift": False, "reward": False, "hotel": False, "end": False,
                "stamina_plan": {"entries": entries, "reserve": reserve,
                                 "on_short": on_short, "on_fail": "stop"},
            }}
            with open(config.PATH, "w", encoding="utf-8") as f:
                json.dump(raw, f, ensure_ascii=False)
            return copy.deepcopy(config.load()["daily"])
        finally:
            config.PATH = old_path


def _run_runner(plan, start, *, regen=0, after_claim=None, unknown=False):
    state = _new_state(start, unknown)
    live = _Live(state, unknown)
    events = []
    r = runner.DailyRunner(_FakeCtx(), plan, log=lambda *a: None, emit=events.append)
    r._ensure_world = lambda *a, **k: None
    enter, fight, leave = _fake_methods(state, regen, after_claim)
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", lambda *a, **k: live))
        stack.enter_context(mock.patch.object(hub, "read_stamina",
                                              side_effect=lambda *a, **k: state["stamina"]))
        stack.enter_context(mock.patch.object(training.time, "sleep", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(training.Trainer, "enter_battle", enter))
        stack.enter_context(mock.patch.object(training.Trainer, "fight", fight))
        stack.enter_context(mock.patch.object(training.Trainer, "leave_battle_to_world", leave))
        stack.enter_context(mock.patch.object(r, "_write_report", return_value=""))
        report = r.run()
    results = [e for e in events if e.get("type") == "result"]
    assert len(results) == 1 and results[0]["id"] == "auto.stamina", results
    return results[0], state, report


def test_runner_auto60_config_and_report_consistency():
    # 30-cost tier at 240: auto60 plans 4 (real spend 120), not 8/240.
    plan = _config_plan([_entry(cost=30, runs=8)])
    res, state, report = _run_runner(plan, 240)
    assert plan["stamina_plan"]["entries"][0]["mode"] == "auto60"
    assert res["status"] == "ok", res
    assert "战斗完成 4/4" in res["actual"] and "领奖 4/4" in res["actual"], res["actual"]
    assert "结算页确认消耗 120" in res["actual"], res["actual"]
    assert "期间自然恢复" not in res["actual"], res["actual"]
    assert "自动最高" in res["expected"] and "按60精力/轮预算" in res["expected"], res["expected"]
    assert "实际每轮 -30" in res["expected"] and "不设轮数上限" in res["expected"], res["expected"]
    assert state["battles"] == 4 and state["claims"] == [30, 30, 30, 30], state
    assert state["stamina"] == 120
    assert report["ok"] is True and report["results"][0] is res

    # Same start at the real 60 tier spends 240 for 4 runs.
    res, state, report = _run_runner(_config_plan([_entry(cost=60, runs=8)]), 240)
    assert res["status"] == "ok", res
    assert "战斗完成 4/4" in res["actual"] and "结算页确认消耗 240" in res["actual"], res["actual"]
    assert "实际每轮 -60" in res["expected"], res["expected"]
    assert state["claims"] == [60, 60, 60, 60] and state["stamina"] == 0, state

    # Remainder below 60 at 239 -> 3 runs, actual 90, keeps 149.
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)]), 239)
    assert res["status"] == "ok", res
    assert "战斗完成 3/3" in res["actual"] and "领奖 3/3" in res["actual"], res["actual"]
    assert "结算页确认消耗 90" in res["actual"], res["actual"]
    assert state["claims"] == [30, 30, 30] and state["stamina"] == 149, state

    # 119 stamina (< 2*60) -> only 1 run even though 119 could pay 3 x 30.
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)]), 119)
    assert res["status"] == "ok", res
    assert "战斗完成 1/1" in res["actual"] and "结算页确认消耗 30" in res["actual"], res["actual"]
    assert state["battles"] == 1 and state["stamina"] == 89, state

    # Reserve 60: effective 180 -> 3 rounds, actual spend 90, reserve untouched.
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)], reserve=60), 240)
    assert res["status"] == "ok", res
    assert "战斗完成 3/3" in res["actual"] and "结算页确认消耗 90" in res["actual"], res["actual"]
    assert "保留 60 精力" in res["expected"], res["expected"]
    assert state["claims"] == [30, 30, 30] and state["stamina"] == 150, state

    # Reserve 60 at 119: only 59 spendable -> no round, skip (not a red mismatch).
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)], reserve=60), 119)
    assert res["status"] == "skip", res
    assert "未执行（精力不足，计划 0 轮）" in res["actual"], res["actual"]
    assert "保留 60 精力" in res["expected"], res["expected"]
    assert state["battles"] == 0 and state["claims"] == [] and state["stamina"] == 119, state
    assert report["ok"] is True

    # 59 stamina at the 30 tier: still 0 rounds because the basis is 60.
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)]), 59)
    assert res["status"] == "skip" and "计划 0 轮" in res["actual"], res
    assert state["battles"] == 0 and state["stamina"] == 59, state

    # Unreadable stamina: safe skip, no fake rounds, report still consistent.
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)]), None, unknown=True)
    assert res["status"] == "skip", res
    assert "未执行（读不到当前精力，计划 0 轮）" in res["actual"], res["actual"]
    assert state["battles"] == 0 and state["claims"] == [], state
    assert report["ok"] is True

    # Natural regen of +4/round: plan stays 3 runs from 239; actual final 161,
    # delta 78 vs expected 90, reported as about +12 regen and still ok.
    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)]), 239,
                                     regen=4)
    assert res["status"] == "ok", res
    assert "战斗完成 3/3" in res["actual"] and "结算页确认消耗 90" in res["actual"], res["actual"]
    assert "期间自然恢复约 +12" in res["actual"], res["actual"]
    assert state["claims"] == [30, 30, 30] and state["stamina"] == 161, state

    # Runtime guard drops available below 60 before round 3 -> only 2 entered.
    # This must be a truthful mismatch (planned 3, done 2), never a fake pass.
    def drop_to_59(state):
        if len(state["claims"]) == 2:
            state["stamina"] = 59

    res, state, report = _run_runner(_config_plan([_entry(cost=30, runs=8)]), 180,
                                     after_claim=drop_to_59)
    assert state["battles"] == 2 and state["claims"] == [30, 30] and state["stamina"] == 59, state
    assert res["status"] == "mismatch", res
    assert "战斗完成 2/3" in res["actual"] and "领奖 2/3" in res["actual"], res["actual"]
    assert "停止原因 insufficient" in res["detail"], res["detail"]
    assert report["ok"] is False
    print("PASS DailyRunner config -> actual rounds -> report (ok/skip/mismatch/regen)")


def test_optional_web_schema_accepts_auto60():
    entries = [
        {"enabled": True, "category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
         "cost": 30, "mode": "auto60", "runs": 1},
        {"enabled": True, "category": "潜质探索", "kind": "燃烧实验", "stage": "auto",
         "cost": 60, "mode": "fixed", "runs": 2},
    ]
    m = dp.plan_from_config({"daily": {"stamina_plan": {
        "entries": entries, "reserve": 60, "on_short": "skip", "on_fail": "skip"}}})
    assert m["stamina_plan"]["entries"] == entries, m["stamina_plan"]
    st = dp.derive(m)["stamina_stats"]
    assert st["auto60"] == 1 and st["fixed"] == 1 and st["auto"] == 0, st
    assert "保留 60 精力" in dp.derive(m)["rows"][1]["expected"]
    out = dp.validate_plan(copy.deepcopy(m))
    assert out["stamina_plan"]["entries"] == entries, out["stamina_plan"]
    assert out["stamina_plan"]["reserve"] == 60
    assert out["stamina"]["cost"] == 30 and out["stamina"]["runs"] == 1
    # Unknown modes are still rejected by strict validation.
    bad = copy.deepcopy(m)
    bad["stamina_plan"]["entries"][0]["mode"] = "smart"
    try:
        dp.validate_plan(bad)
    except dp.PlanValidationError as exc:
        assert exc.field == "stamina_plan.entries[0].mode" and exc.code == "invalid_value"
    else:
        raise AssertionError("unknown mode must be rejected")
    print("PASS optional HTML plan schema keeps auto60")


# ---------------------------------------------------------------- real Qt UI
def _stop_timers(w):
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()


def _has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in (text or ""))


def test_native_gui_auto60_visible_persisted_and_i18n():
    from PySide6.QtWidgets import QApplication, QLabel
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory(prefix="csp_auto60_ui_") as td:
        old_path, old_lang = config.PATH, i18n.current()
        try:
            config.PATH = os.path.join(td, "config.json")
            i18n.set_language("zh")
            from gui.qt_app import FlowLayout, MainWindow
            w = MainWindow()
            _stop_timers(w)
            try:
                assert w.ck_auto.isChecked() and w.tr_runs.isEnabled()
                # The real widget tree shows 次数 (mode) directly before 轮数 (runs):
                # 分类 → 副本 → 阶数 → 次数 → 轮数 → 领奖, all label/field pairs whole.
                row = next(fl for fl in w.findChildren(FlowLayout)
                           if any(item.widget() is w.ck_stamina for item in fl._items))
                items = [item.widget() for item in row._items]
                assert len(items) == 13, len(items)
                assert items[0] is w.ck_stamina and items[0].text() == "刷取体力"
                pairs = [("分类", w.tr_category), ("副本", w.tr_kind), ("阶数", w.tr_stage),
                         ("次数", w.tr_mode), ("轮数", w.tr_runs), ("领奖", w.tr_reward)]
                for i, (label_text, control) in enumerate(pairs):
                    label, actual = items[1 + 2 * i], items[2 + 2 * i]
                    assert isinstance(label, QLabel) and label.text() == label_text, (label_text, label)
                    assert actual is control, label_text
                mode_at, runs_at = items.index(w.tr_mode), items.index(w.tr_runs)
                assert runs_at == mode_at + 2, (mode_at, runs_at)
                assert items[mode_at + 1].text() == "轮数"
                assert items[runs_at - 1] is items[mode_at + 1]
                others = [w.ck_stamina, w.tr_category, w.tr_kind, w.tr_stage, w.tr_runs, w.tr_reward]
                assert [items.index(x) for x in others] == sorted(items.index(x) for x in others)
                assert w.tr_mode.currentData() == "fixed" and w.tr_runs.value() == 1
                assert "固定次数为执行轮数" in w.tr_runs.toolTip()
                assert w.tr_mode.findData("fixed") >= 0 and w.tr_mode.findData("auto") >= 0
                idx = w.tr_mode.findData("auto60")
                assert idx >= 0, [w.tr_mode.itemData(i) for i in range(w.tr_mode.count())]
                labels = [w.tr_mode.itemText(i) for i in range(w.tr_mode.count())]
                assert labels == ["固定次数", "按精力自动", "自动最高次数（60精力/轮，不改阶位）"], labels
                assert "60" in w.tr_mode.toolTip() and "实际领奖" in w.tr_mode.toolTip()

                # Select the new visible option through the real combo box.
                w.tr_mode.setCurrentIndex(idx)
                e = w._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["mode"], e["cost"], e["runs"]) == ("auto60", 30, 1), e
                assert not w.tr_runs.isEnabled(), "auto60 must ignore the manual Runs input"
                assert "60" in w.tr_runs.toolTip() and "不使用「轮数」" in w.tr_runs.toolTip(), w.tr_runs.toolTip()
                assert w.tr_table.item(0, 5).text() == "自动最高次数(60/轮)"
                assert w.tr_table.item(0, 6).text() == "≤120"       # 4 budgeted runs x actual 30
                s = w.tr_plan_summary.text()
                assert "共 1 条" in s and "固定 0 条 / 自动 1 条" in s, s
                assert "自动最高 1 条" in s and "60 精力/轮" in s and "实际领奖仍按所选 30/60 档" in s, s
                disk = config.load()["daily"]["stamina_plan"]["entries"][0]
                assert disk["mode"] == "auto60" and disk["cost"] == 30 and disk["runs"] == 1, disk

                # Reserve and actual reward tier are edited normally and persist.
                w.tr_reserve.setValue(60)
                w.tr_reward.setCurrentIndex(w.tr_reward.findData(60))
                e = w._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["mode"], e["cost"], e["runs"]) == ("auto60", 60, 1), e
                assert w.tr_table.item(0, 6).text() == "≤240"
                disk = config.load()["daily"]["stamina_plan"]
                assert disk["entries"][0]["mode"] == "auto60" and disk["entries"][0]["cost"] == 60
                assert disk["reserve"] == 60 and disk["on_short"] == "stop"
            finally:
                w.close()

            # Restart: a fresh real MainWindow reloads the persisted mode.
            w2 = MainWindow()
            _stop_timers(w2)
            try:
                assert w2.tr_mode.currentData() == "auto60"
                assert not w2.tr_runs.isEnabled()
                e = w2._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["mode"], e["cost"], e["runs"]) == ("auto60", 60, 1), e
                assert w2.tr_table.item(0, 5).text() == "自动最高次数(60/轮)"
                assert w2.tr_table.item(0, 6).text() == "≤240"
                assert "自动最高 1 条" in w2.tr_plan_summary.text()
                assert w2.tr_reserve.value() == 60
                # Parent checkbox still gates the whole editor; auto60 keeps Runs off.
                w2.ck_auto.click()
                assert not w2.tr_mode.isEnabled() and not w2.tr_runs.isEnabled()
                assert not w2.tr_table.isEnabled() and not w2.tr_reserve.isEnabled()
                w2.ck_auto.click()
                assert w2.tr_mode.isEnabled() and not w2.tr_runs.isEnabled()

                # Existing auto mode: Runs is an editable upper cap, actual cost 60/30.
                w2.tr_mode.setCurrentIndex(w2.tr_mode.findData("auto"))
                assert w2.tr_runs.isEnabled()
                w2.tr_runs.setValue(3)
                e = w2._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["mode"], e["runs"], e["cost"]) == ("auto", 3, 60), e
                assert w2.tr_table.item(0, 5).text() == "自动≤3"
                assert w2.tr_table.item(0, 6).text() == "≤180"
                assert "自动最高 1 条" not in w2.tr_plan_summary.text()
                # Existing fixed mode: exact runs and real cost, unchanged.
                w2.tr_mode.setCurrentIndex(w2.tr_mode.findData("fixed"))
                assert w2.tr_runs.isEnabled()
                e = w2._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["mode"], e["runs"], e["cost"]) == ("fixed", 3, 60), e
                assert w2.tr_table.item(0, 5).text() == "固定 3"
                assert w2.tr_table.item(0, 6).text() == "-180"
                assert config.load()["daily"]["stamina_plan"]["entries"][0]["mode"] == "fixed"
                # Leave auto60 persisted for the English/restart check below.
                w2.tr_mode.setCurrentIndex(w2.tr_mode.findData("auto60"))
                assert not w2.tr_runs.isEnabled()
                assert config.load()["daily"]["stamina_plan"]["entries"][0]["mode"] == "auto60"
            finally:
                w2.close()

            # English mode: new option/tooltips/table/summary are translated.
            i18n.set_language("en")
            try:
                from gui import qt_app as _qt
                _qt.i18n.set_language("en")
                w3 = _qt.MainWindow()
                _stop_timers(w3)
                try:
                    assert w3.tr_mode.currentData() == "auto60"
                    assert not w3.tr_runs.isEnabled()
                    texts = [w3.tr_mode.itemText(i) for i in range(w3.tr_mode.count())]
                    assert texts == ["Fixed runs", "Auto by stamina",
                                     "Auto-max runs (60 stamina/run; stage unchanged)"], texts
                    assert w3.tr_mode.currentText() == "Auto-max runs (60 stamina/run; stage unchanged)"
                    assert not _has_cjk(w3.tr_mode.toolTip()), w3.tr_mode.toolTip()
                    assert not _has_cjk(w3.tr_runs.toolTip()), w3.tr_runs.toolTip()
                    assert "ignores Runs" in w3.tr_runs.toolTip(), w3.tr_runs.toolTip()
                    assert w3.tr_table.item(0, 5).text() == "Auto-max runs (60/run)"
                    assert w3.tr_table.item(0, 6).text() == "≤240"
                    s = w3.tr_plan_summary.text()
                    assert "auto-max" in s and "60 stamina/run budget" in s, s
                    assert "30/60 tier" in s and not _has_cjk(s), s
                    for c in range(w3.tr_table.columnCount()):
                        h = w3.tr_table.horizontalHeaderItem(c).text()
                        assert h and not _has_cjk(h), h
                finally:
                    w3.close()
            finally:
                i18n.set_language("zh")
                _qt.i18n.set_language("zh")
        finally:
            config.PATH = old_path
            i18n.set_language(old_lang)
    app.quit()
    print("PASS native Qt auto60 option / tooltip / Runs gating / summary / persist / EN")


def main():
    test_auto60_boundaries()
    test_auto60_multi_entry_priority()
    test_auto60_config_roundtrip()
    test_trainer_auto60_real_run_loop()
    test_trainer_auto60_short_unknown_regen_and_guard()
    test_runner_auto60_config_and_report_consistency()
    test_optional_web_schema_accepts_auto60()
    test_native_gui_auto60_visible_persisted_and_i18n()
    print("test_daily_round_auto_offline OK")


if __name__ == "__main__":
    main()
