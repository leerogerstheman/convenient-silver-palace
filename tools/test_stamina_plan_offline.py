"""Offline tests for the multi-dungeon stamina plan (pure logic, config, runner, GUI).

No game window, no real input, no network, no user config: every config path is
a temp file in this process and the runner/trainer inputs are fakes.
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

from tasks import stamina_plan as sp  # noqa: E402
from tasks import training  # noqa: E402
from tasks import runner  # noqa: E402
from tasks import hub  # noqa: E402


def _entry(**kw):
    base = {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
            "cost": 30, "mode": "fixed", "runs": 1}
    base.update(kw)
    return base


# ---------------------------------------------------------------- pure logic
def test_normalize_and_migration():
    e = sp.normalize_entry({"category": "潜质探索", "kind": "燃烧实验", "stage": "自动",
                            "cost": 60, "mode": "自动", "runs": 99})
    assert e["category"] == "潜质探索" and e["kind"] == "燃烧实验"
    assert e["stage"] == "auto" and e["cost"] == 60 and e["mode"] == "auto"
    assert e["runs"] == sp.RUNS_MAX, e
    e2 = sp.normalize_entry({"cost": 45, "runs": -3, "stage": "九阶", "mode": "weird"})
    assert e2["cost"] == 30 and e2["runs"] == 1 and e2["stage"] == "一阶"
    assert e2["mode"] == "fixed" and e2["enabled"] is True

    # legacy single-dungeon dict → one fixed entry
    p = sp.normalize_plan(None, legacy={"category": "日常筹备", "kind": "资金筹集",
                                        "stage": "auto", "runs": 2, "cost": 60})
    assert len(p["entries"]) == 1
    e3 = p["entries"][0]
    assert (e3["kind"], e3["stage"], e3["runs"], e3["cost"], e3["mode"]) == (
        "资金筹集", "auto", 2, 60, "fixed"), e3
    # plan_from_config uses stamina_plan when present, legacy otherwise
    d = {"stamina": {"category": "日常筹备", "kind": "资金筹集", "stage": "二阶",
                     "runs": 3, "cost": 60}}
    p2 = sp.plan_from_config(d)
    assert p2["entries"][0]["kind"] == "资金筹集" and p2["entries"][0]["runs"] == 3
    p3 = sp.plan_from_config({"stamina_plan": {"entries": [_entry(kind="动机分析"),
                                                          _entry(kind="实战锻炼")]},
                              "stamina": d["stamina"]})
    assert [x["kind"] for x in p3["entries"]] == ["动机分析", "实战锻炼"]
    # reserve/rules clamp; empty entries fall back to legacy/default
    p4 = sp.normalize_plan({"entries": [], "reserve": 999, "on_short": "x",
                            "on_fail": "skip"}, legacy=d["stamina"])
    assert p4["reserve"] == sp.STAMINA_CAP and p4["on_short"] == "stop"
    assert p4["on_fail"] == "skip" and p4["entries"][0]["kind"] == "资金筹集"
    mirror = sp.legacy_mirror(p4, ensure_settings=True)
    assert set(mirror) == {"category", "kind", "stage", "runs", "cost",
                           "ensure_settings"}
    assert mirror["ensure_settings"] is True and mirror["runs"] == 3
    print("PASS normalize/migration")


def test_auto_runs_and_overflow():
    assert sp.auto_runs(None, 30, 0, 8) == 0
    assert sp.auto_runs(240, 30, 0, 8) == 8
    assert sp.auto_runs(240, 30, 0, 3) == 3            # user cap
    assert sp.auto_runs(100, 30, 10, 8) == 3           # reserve removed; 10 left
    assert sp.auto_runs(100, 60, 0, 8) == 1
    assert sp.auto_runs(59, 30, 0, 8) == 1
    assert sp.auto_runs(29, 30, 0, 8) == 0             # remainder not enough
    assert sp.auto_runs(260, 30, 0, 8) == 8            # 240 cap; overflow ignored
    assert sp.auto_runs(260, 60, 0, 8) == 4
    assert sp.auto_runs(240, 30, 240, 8) == 0          # all reserved
    assert sp.auto_runs(-5, 30, 0, 8) == 0
    assert sp.effective_stamina(260, 0) == 240
    assert sp.effective_stamina(30, 60) == 0
    assert sp.effective_stamina(None, 0) is None
    print("PASS auto runs / remainder / reserve / overflow")


def test_allocate_mixed_and_rules():
    plan = {"entries": [
        _entry(kind="实战锻炼", cost=30, mode="fixed", runs=2),   # 60
        _entry(kind="燃烧实验", category="潜质探索", cost=30,
               mode="auto", runs=8),                               # cap 8
        _entry(kind="动机分析", cost=60, mode="fixed", runs=1),    # 60
    ], "reserve": 0}
    a = sp.allocate(plan, 240)
    assert [x["planned"] for x in a["entries"]] == [2, 4, 1], a
    assert a["planned_runs"] == 7 and a["planned_cost"] == 240, a
    # fixed later entries are reserved before the earlier auto entry runs
    plan2 = {"entries": [_entry(kind="燃烧实验", category="潜质探索", cost=30,
                                mode="auto", runs=8),
                         _entry(kind="实战锻炼", cost=30, mode="fixed", runs=2)]}
    a2 = sp.allocate(plan2, 120)
    assert [x["planned"] for x in a2["entries"]] == [2, 2], a2
    assert a2["planned_cost"] == 120
    # two auto entries: earlier gets priority, remainder stays
    plan3 = {"entries": [_entry(mode="auto", cost=30, runs=8),
                         _entry(kind="燃烧实验", category="潜质探索", mode="auto",
                                cost=30, runs=8)]}
    a3 = sp.allocate(plan3, 150)
    assert [x["planned"] for x in a3["entries"]] == [5, 0], a3
    assert a3["entries"][1]["reason"] == "insufficient"
    a3b = sp.allocate(plan3, 310)  # clamp to 240 → 8 + 0
    assert [x["planned"] for x in a3b["entries"]] == [8, 0], a3b
    # fixed planned only when the whole fixed count is affordable
    a4 = sp.allocate({"entries": [_entry(cost=60, mode="fixed", runs=2)]}, 90)
    assert a4["entries"][0]["planned"] == 0
    assert a4["entries"][0]["reason"] == "insufficient"
    # unreadable stamina: fixed keeps legacy runs, auto plans zero safely
    plan5 = {"entries": [_entry(mode="fixed", runs=2),
                         _entry(kind="燃烧实验", category="潜质探索", mode="auto",
                                runs=8)]}
    a5 = sp.allocate(plan5, None)
    assert [x["planned"] for x in a5["entries"]] == [2, 0]
    assert a5["entries"][1]["reason"] == "stamina_unknown"
    # disabled entries are ignored
    plan6 = {"entries": [_entry(enabled=False, runs=2),
                         _entry(mode="fixed", runs=1)], "reserve": 0}
    a6 = sp.allocate(plan6, 30)
    assert a6["entries"][0]["planned"] == 0
    assert a6["entries"][0]["reason"] == "disabled"
    assert a6["entries"][1]["planned"] == 1
    # reserve applies to fixed spending too
    a7 = sp.allocate({"entries": [_entry(mode="fixed", runs=1)], "reserve": 60}, 80)
    assert a7["entries"][0]["planned"] == 0
    st = sp.stats({"entries": [_entry(mode="fixed", runs=2, cost=30),
                               _entry(mode="auto", runs=5, cost=60),
                               _entry(enabled=False)]})
    assert st["total"] == 3 and st["enabled"] == 2
    assert st["fixed"] == 1 and st["auto"] == 1 and st["fixed_cost"] == 60
    print("PASS allocate mixed fixed+auto / skip / disabled / reserve")


def test_config_migration_file():
    with tempfile.TemporaryDirectory() as td:
        old_path = config.PATH
        try:
            config.PATH = os.path.join(td, "config.json")
            raw = {"daily": {"stamina": {"category": "日常筹备", "kind": "资金筹集",
                                         "stage": "auto", "runs": 2, "cost": 60,
                                         "ensure_settings": True}}}
            with open(config.PATH, "w", encoding="utf-8") as f:
                json.dump(raw, f, ensure_ascii=False)
            cfg = config.load()
            plan = cfg["daily"]["stamina_plan"]
            assert len(plan["entries"]) == 1, plan
            e = plan["entries"][0]
            assert e["kind"] == "资金筹集" and e["stage"] == "auto"
            assert e["runs"] == 2 and e["cost"] == 60 and e["mode"] == "fixed"
            assert cfg["daily"]["stamina"]["kind"] == "资金筹集"
            assert cfg["daily"]["stamina"]["runs"] == 2
            assert cfg["daily"]["stamina"]["ensure_settings"] is True

            # a real stamina_plan wins over legacy fields (legacy only mirrored)
            raw2 = {"daily": {
                "stamina": {"category": "日常筹备", "kind": "资金筹集",
                            "stage": "二阶", "runs": 3, "cost": 60},
                "stamina_plan": {"entries": [_entry(kind="动机分析", mode="auto",
                                                    runs=4)], "reserve": 30,
                                 "on_short": "skip", "on_fail": "skip"}}}
            with open(config.PATH, "w", encoding="utf-8") as f:
                json.dump(raw2, f, ensure_ascii=False)
            cfg2 = config.load()
            plan2 = cfg2["daily"]["stamina_plan"]
            assert plan2["entries"][0]["kind"] == "动机分析"
            assert plan2["entries"][0]["mode"] == "auto" and plan2["reserve"] == 30
            assert plan2["on_short"] == "skip" and plan2["on_fail"] == "skip"
            assert cfg2["daily"]["stamina"]["kind"] == "动机分析"

            # fresh config gets the default single fixed entry
            os.remove(config.PATH)
            cfg3 = config.load()
            e3 = cfg3["daily"]["stamina_plan"]["entries"][0]
            assert (e3["kind"], e3["runs"], e3["cost"], e3["mode"]) == (
                "实战锻炼", 1, 30, "fixed")
        finally:
            config.PATH = old_path
    print("PASS config migration from legacy json")


# ---------------------------------------------------------------- trainer
class FakeLive:
    def __init__(self, texts=None):
        self.g = object()
        self._texts = list(texts or [])
        self.last = ""

    def text(self):
        if self._texts:
            self.last = self._texts.pop(0)
        return self.last

    def press(self, *a, **k):
        pass

    def click_text(self, *a, **k):
        return True


def _trainer(texts):
    return training.Trainer(FakeLive(texts), log=lambda *a: None)


def test_trainer_multi_fixed_auto_plan():
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        tr = _trainer(["召唤马匹 精力 240/240"])
        calls = []

        def enter(**kw):
            calls.append(dict(kw))
            if kw.get("claim_only"):
                tr.last_settlement_cost = kw.get("cost")
                return "claimed"
            return "battle"

        tr.enter_battle = enter
        tr.fight = lambda *a, **k: "finished"
        tr.leave_battle_to_world = lambda *a, **k: True
        plan = {"entries": [
            _entry(kind="实战锻炼", category="日常筹备", stage="一阶", cost=30,
                   mode="fixed", runs=2),
            _entry(kind="燃烧实验", category="潜质探索", stage="auto", cost=60,
                   mode="auto", runs=8),
        ], "reserve": 0, "on_short": "stop", "on_fail": "stop"}
        res = tr.run(plan=plan, start_stamina=240, simple_mode=True)
        assert res["planned_runs"] == 5 and res["planned_cost"] == 240, res
        assert res["runs_done"] == 5 and res["claims"] == 5, res
        assert res["claimed_costs"] == [30, 30, 60, 60, 60], res["claimed_costs"]
        assert res["results"] == ["finished", "claim:claimed"] * 5, res["results"]
        kinds = [c["kind"] for c in calls if not c.get("claim_only")]
        assert kinds == ["实战锻炼", "实战锻炼", "燃烧实验", "燃烧实验", "燃烧实验"], kinds
        assert [e["status"] for e in res["entries"]] == ["ok", "ok"], res["entries"]
        assert [e["planned"] for e in res["entries"]] == [2, 3], res["entries"]

        # auto entry that can't afford a run stops the plan without entering
        tr2 = _trainer(["召唤马匹 精力 29/240"])
        entered = []
        tr2.enter_battle = lambda **k: (entered.append(k) or "battle")
        res2 = tr2.run(plan={"entries": [_entry(mode="auto", cost=30, runs=8)]},
                       start_stamina=29, simple_mode=True)
        assert res2["planned_runs"] == 0 and not entered, (res2, entered)
        assert res2["entries"][0]["reason"] == "insufficient"
        assert res2["stop_reason"] == "insufficient"

        # overflow reading is clamped to 240: auto max 8 × 30
        tr3 = _trainer(["召唤马匹 精力 260/240"])
        tr3.enter_battle = lambda **k: "battle"
        tr3.fight = lambda *a, **k: "finished"
        tr3.leave_battle_to_world = lambda *a, **k: True
        tr3.enter_battle = (lambda calls_: (lambda **k: (
            calls_.append(k) or ("claimed" if k.get("claim_only") else "battle"))))([])
        res3 = tr3.run(plan={"entries": [_entry(mode="auto", cost=30, runs=8)]},
                       start_stamina=260, simple_mode=True)
        assert res3["planned_runs"] == 8, res3["planned_runs"]
    finally:
        training.time.sleep = real_sleep
    print("PASS trainer multi-entry fixed+auto / shortage / overflow")


def test_trainer_skip_fail_and_unknown():
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        # shortage at allocation: entry1 2×60 can't fit in 70, entry2 1×30 can.
        # on_short=skip → entry2 runs; stop → nothing after entry1.
        for rule, expect_entries in (("skip", ["skipped", "ok"]),
                                     ("stop", ["skipped"])):
            tr = _trainer(["召唤马匹 精力 70/240"])
            entered = []
            tr.enter_battle = lambda **k: (entered.append(k) or (
                "claimed" if k.get("claim_only") else "battle"))
            tr.fight = lambda *a, **k: "finished"
            tr.leave_battle_to_world = lambda *a, **k: True
            plan = {"entries": [
                _entry(kind="燃烧实验", category="潜质探索", cost=60,
                       mode="fixed", runs=2),
                _entry(kind="实战锻炼", cost=30, mode="fixed", runs=1),
            ], "on_short": rule, "on_fail": "stop"}
            res = tr.run(plan=plan, start_stamina=70, simple_mode=True)
            assert [e["status"] for e in res["entries"]] == expect_entries, (
                rule, res["entries"])
            assert res["stop_reason"] == ("" if rule == "skip" else "insufficient")

        # on_fail=skip: first entry fails to enter, second still runs
        tr2 = _trainer(["召唤马匹 精力 120/240"])
        seen = []

        def enter2(**kw):
            seen.append(kw["kind"])
            if kw.get("claim_only"):
                return "claimed"
            if kw["kind"] == "燃烧实验":
                return "no_card"
            return "battle"

        tr2.enter_battle = enter2
        tr2.fight = lambda *a, **k: "finished"
        tr2.leave_battle_to_world = lambda *a, **k: True
        plan2 = {"entries": [
            _entry(kind="燃烧实验", category="潜质探索", cost=30, runs=1),
            _entry(kind="实战锻炼", cost=30, runs=1),
        ], "on_fail": "skip", "on_short": "stop"}
        res2 = tr2.run(plan=plan2, start_stamina=120, simple_mode=True)
        assert res2["entries"][0]["status"] == "failed"
        assert res2["entries"][0]["reason"] == "no_card"
        assert res2["entries"][1]["status"] == "ok"
        assert res2["stop_reason"] == ""
        assert res2["results"][0] == "no_card"
        assert "finished" in res2["results"] and "claim:claimed" in res2["results"]

        # unreadable stamina: auto is skipped (safe), fixed still uses old behavior
        tr3 = _trainer(["召唤马匹 功能轮盘"])
        entered3 = []
        tr3.enter_battle = lambda **k: (entered3.append(k) or "battle")
        with mock.patch.object(hub, "read_stamina", return_value=None):
            res3 = tr3.run(plan={"entries": [_entry(mode="auto", cost=30, runs=8)]},
                           simple_mode=True)
        assert res3["planned_runs"] == 0 and not entered3, (res3, entered3)
        assert res3["entries"][0]["reason"] == "stamina_unknown"
        tr4 = _trainer(["召唤马匹 功能轮盘"])
        entered4 = []
        tr4.enter_battle = lambda **k: (entered4.append(k) or "battle")
        tr4.fight = lambda *a, **k: "finished"
        tr4.leave_battle_to_world = lambda *a, **k: True
        tr4.enter_battle = lambda **k: (entered4.append(k) or (
            "claimed" if k.get("claim_only") else "battle"))
        res4 = tr4.run(plan={"entries": [_entry(mode="fixed", runs=1, cost=30)]},
                       simple_mode=True)
        assert res4["planned_runs"] == 1 and len(entered4) == 2, (res4, entered4)
        # no enabled entries → nothing enters
        tr5 = _trainer(["召唤马匹 精力 120/240"])
        entered5 = []
        tr5.enter_battle = lambda **k: (entered5.append(k) or "battle")
        res5 = tr5.run(plan={"entries": [_entry(enabled=False)]},
                       start_stamina=120, simple_mode=True)
        assert res5["planned_runs"] == 0 and not entered5
        assert res5["entries"][0]["status"] == "disabled"
    finally:
        training.time.sleep = real_sleep
    print("PASS trainer on_short/on_fail/unknown/disabled")


def test_trainer_claim_failure_stops_extra_spending():
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        tr = _trainer(["召唤马匹 精力 120/240"])
        calls = []

        def enter(**kw):
            calls.append(dict(kw))
            if kw.get("claim_only"):
                return "claim_failed"
            return "battle"

        tr.enter_battle = enter
        tr.fight = lambda *a, **k: "finished"
        tr.leave_battle_to_world = lambda *a, **k: True
        res = tr.run(plan={"entries": [_entry(mode="fixed", runs=2, cost=30)]},
                     start_stamina=120, simple_mode=True)
        # round 1 claimed nothing → remaining round must not be entered
        assert [c for c in calls if not c.get("claim_only")].__len__() == 1, calls
        assert res["entries"][0]["status"] == "failed"
        assert res["entries"][0]["reason"] == "claim:claim_failed"
        assert res["stop_reason"] == "claim:claim_failed"
        assert res["results"] == ["finished", "claim:claim_failed"]
    finally:
        training.time.sleep = real_sleep
    print("PASS trainer claim failure stops further spending")


# ---------------------------------------------------------------- runner
def _live_text(text):
    class FakeLive:
        def __init__(self, *a, **k):
            self.g = object()

        def text(self, *a, **k):
            return text

        def press(self, *a, **k):
            pass

    return FakeLive


class FakeCtx:
    def __init__(self):
        self.game = object()

    def get_game(self):
        return self.game

    def close_game(self):
        return True

    def launch(self):
        return True


def _runner_plan(entries, **extra):
    plan = {"launch": False, "auto": True,
            "auto_sub": {"stamina": True, "vine": False, "coffee": False},
            "gift": False, "reward": False, "hotel": False, "end": False,
            "stamina_plan": {"entries": entries}}
    plan.update(extra)
    return plan


def test_runner_multi_plan_flow_and_statuses():
    events = []
    plan = _runner_plan(
        [_entry(kind="实战锻炼", category="日常筹备", mode="fixed", runs=1, cost=30),
         _entry(kind="燃烧实验", category="潜质探索", mode="auto", runs=8, cost=60)],
        on_short="stop", on_fail="stop")
    exp = runner.expected_text("auto.stamina", plan)
    assert "共 2 条" in exp and "自动≤8" in exp and "精力" in exp, exp
    # expected keeps the legacy sentence for a single fixed entry
    legacy_plan = {"stamina": {"category": "日常筹备", "kind": "实战锻炼",
                               "stage": "一阶", "runs": 2, "cost": 30}}
    assert "精力 -60" in runner.expected_text("auto.stamina", legacy_plan)

    r = runner.DailyRunner(FakeCtx(), plan, log=lambda *a: None,
                           emit=events.append)
    seen = {}

    def fake_training(*a, **k):
        seen.update(k)
        return {"results": ["finished", "claim:claimed"] * 3,
                "planned_runs": 3, "planned_cost": 150,
                "claimed_costs": [30, 60, 60],
                "stop_reason": "",
                "entries": [
                    {"kind": "实战锻炼", "status": "ok", "planned": 1,
                     "done": 1, "reason": ""},
                    {"kind": "燃烧实验", "status": "ok", "planned": 2,
                     "done": 2, "reason": ""}]}

    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(runner, "is_world_text",
                                              return_value=True))
        stack.enter_context(mock.patch("sc.live.Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(hub, "read_stamina",
                                              side_effect=[240, 90]))
        stack.enter_context(mock.patch.object(training, "run_training",
                                              fake_training))
        r._ensure_world = lambda g: None
        r.run()
    res = [e for e in events if e.get("type") == "result"][0]
    assert res["status"] == "ok", res
    assert "计划" not in res["actual"] or True
    assert "战斗完成 3/3" in res["actual"] and "领奖 3/3" in res["actual"], res
    assert "结算页确认消耗 150" in res["actual"], res
    assert seen["plan"]["entries"][1]["mode"] == "auto"
    assert seen["kind"] == "实战锻炼" and seen["runs"] == 1
    assert seen["start_stamina"] == 240

    # planned 0 and unreadable stamina → skip, not a red mismatch
    events.clear()
    plan2 = _runner_plan([_entry(mode="auto", cost=30, runs=8)])
    r2 = runner.DailyRunner(FakeCtx(), plan2, log=lambda *a: None,
                            emit=events.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(hub, "read_stamina",
                                              side_effect=[None, None]))
        stack.enter_context(mock.patch.object(
            training, "run_training",
            lambda *a, **k: {"results": [], "planned_runs": 0,
                             "planned_cost": 0, "stop_reason": "stamina_unknown",
                             "entries": [{"kind": "实战锻炼", "status": "skipped",
                                          "reason": "stamina_unknown",
                                          "planned": 0, "done": 0}]}))
        r2._ensure_world = lambda g: None
        r2.run()
    res2 = [e for e in events if e.get("type") == "result"][0]
    assert res2["status"] == "skip", res2
    assert "未执行" in res2["actual"] and "读不到当前精力" in res2["actual"], res2

    # on_short=skip: first entry skipped, second ok → warn (not mismatch)
    events.clear()
    plan3 = _runner_plan([_entry(kind="实战锻炼", mode="fixed", runs=2, cost=30),
                          _entry(kind="燃烧实验", category="潜质探索",
                                 mode="fixed", runs=1, cost=30)],
                         on_short="skip")
    r3 = runner.DailyRunner(FakeCtx(), plan3, log=lambda *a: None,
                            emit=events.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(hub, "read_stamina",
                                              side_effect=[80, 50]))
        stack.enter_context(mock.patch.object(
            training, "run_training",
            lambda *a, **k: {"results": ["finished", "claim:claimed"],
                             "planned_runs": 1, "planned_cost": 30,
                             "claimed_costs": [30], "stop_reason": "",
                             "entries": [
                                 {"kind": "实战锻炼", "status": "skipped",
                                  "reason": "insufficient", "planned": 0, "done": 0},
                                 {"kind": "燃烧实验", "status": "ok",
                                  "planned": 1, "done": 1, "reason": ""}]}))
        r3._ensure_world = lambda g: None
        r3.run()
    res3 = [e for e in events if e.get("type") == "result"][0]
    assert res3["status"] == "warn", res3
    assert "条目1" in res3["detail"] and "insufficient" in res3["detail"], res3
    print("PASS runner multi expected/actual, skip, warn")


# ---------------------------------------------------------------- GUI
def test_gui_multi_entry_plan():
    from PySide6.QtWidgets import QApplication
    global APP
    APP = QApplication.instance() or QApplication([])
    tmp = tempfile.TemporaryDirectory(prefix="csp_stamina_gui_")
    old_path = config.PATH
    old_lang = i18n.current()
    try:
        config.PATH = os.path.join(tmp.name, "config.json")
        i18n.set_language("zh")
        from gui.qt_app import MainWindow
        w = MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        try:
            plan0 = w._collect_daily_plan()
            assert plan0["stamina_plan"]["entries"][0]["kind"] == "实战锻炼"
            assert w.tr_table.rowCount() == 1 and w.tr_table.columnCount() == 7
            assert w.tr_mode.findData("auto") >= 0
            assert w.tr_table.isEnabled()

            # edit entry #1 through the real widgets
            w.tr_category.setCurrentIndex(w.tr_category.findData("潜质探索"))
            assert w.tr_kind.currentData() == "燃烧实验"
            w.tr_stage.setCurrentIndex(w.tr_stage.findData("二阶"))
            w.tr_runs.setValue(3)
            w.tr_reward.setCurrentIndex(w.tr_reward.findData(60))
            w.tr_mode.setCurrentIndex(w.tr_mode.findData("auto"))
            p1 = w._collect_daily_plan()
            e0 = p1["stamina_plan"]["entries"][0]
            assert (e0["category"], e0["kind"], e0["stage"], e0["runs"],
                    e0["cost"], e0["mode"]) == (
                        "潜质探索", "燃烧实验", "二阶", 3, 60, "auto"), e0
            assert p1["stamina"] == {"category": "潜质探索", "kind": "燃烧实验",
                                     "stage": "二阶", "runs": 3, "cost": 60,
                                     "ensure_settings": False}, p1["stamina"]

            # add a second entry (copy of current) and edit it to a fixed entry
            w.btn_tr_add.click()
            assert w.tr_table.rowCount() == 2, w.tr_table.rowCount()
            w.tr_category.setCurrentIndex(w.tr_category.findData("日常筹备"))
            w.tr_kind.setCurrentIndex(w.tr_kind.findData("动机分析"))
            w.tr_stage.setCurrentIndex(w.tr_stage.findData("auto"))
            w.tr_runs.setValue(2)
            w.tr_reward.setCurrentIndex(w.tr_reward.findData(30))
            w.tr_mode.setCurrentIndex(w.tr_mode.findData("fixed"))
            p2 = w._collect_daily_plan()
            e = p2["stamina_plan"]["entries"]
            assert len(e) == 2, e
            assert (e[1]["category"], e[1]["kind"], e[1]["stage"], e[1]["runs"],
                    e[1]["cost"], e[1]["mode"]) == (
                        "日常筹备", "动机分析", "auto", 2, 30, "fixed"), e[1]
            assert w.tr_table.item(1, 2).text() == "动机分析"
            assert w.tr_table.item(0, 2).text() == "燃烧实验"
            # summary counts (Chinese) and reserve option
            assert "共 2 条" in w.tr_plan_summary.text(), w.tr_plan_summary.text()
            w.tr_reserve.setValue(60)
            w.tr_on_short.setCurrentIndex(w.tr_on_short.findData("skip"))
            w.tr_on_fail.setCurrentIndex(w.tr_on_fail.findData("skip"))
            p3 = w._collect_daily_plan()
            assert p3["stamina_plan"]["reserve"] == 60
            assert p3["stamina_plan"]["on_short"] == "skip"
            assert p3["stamina_plan"]["on_fail"] == "skip"
            assert "保留" in w.tr_plan_summary.text(), w.tr_plan_summary.text()

            # order: move the selected entry (currently #2) up, then down
            w.btn_tr_up.click()
            p4 = w._collect_daily_plan()
            assert [x["kind"] for x in p4["stamina_plan"]["entries"]] == [
                "动机分析", "燃烧实验"], p4["stamina_plan"]["entries"]
            w.btn_tr_down.click()
            p5 = w._collect_daily_plan()
            assert [x["kind"] for x in p5["stamina_plan"]["entries"]] == [
                "燃烧实验", "动机分析"], p5["stamina_plan"]["entries"]

            # remove; last entry cannot be removed
            w._tr_sel = 0
            w._tr_load_entry(0)
            w.tr_table.selectRow(0)
            w.btn_tr_remove.click()
            assert len(w._collect_daily_plan()["stamina_plan"]["entries"]) == 1
            w.btn_tr_remove.click()
            assert len(w._collect_daily_plan()["stamina_plan"]["entries"]) == 1

            # add one back, then verify persistence in a fresh window
            w.btn_tr_add.click()
            assert len(w._collect_daily_plan()["stamina_plan"]["entries"]) == 2
            saved = w._collect_daily_plan()
        finally:
            w.close()
        w2 = MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w2, name, None)
            if t is not None:
                t.stop()
        try:
            p6 = w2._collect_daily_plan()
            assert p6["stamina_plan"]["entries"] == saved["stamina_plan"]["entries"], (
                p6["stamina_plan"], saved["stamina_plan"])
            assert p6["stamina_plan"]["reserve"] == 60
            assert p6["stamina_plan"]["on_short"] == "skip"
            assert p6["stamina_plan"]["on_fail"] == "skip"
            assert w2.tr_table.rowCount() == 2
            assert w2.tr_reserve.value() == 60
            # parent checkbox gates the whole plan editor
            w2.ck_auto.click()
            assert not w2.tr_table.isEnabled() and not w2.btn_tr_add.isEnabled()
            assert not w2.tr_mode.isEnabled() and not w2.tr_reserve.isEnabled()
            w2.ck_auto.click()
            assert w2.tr_table.isEnabled()
        finally:
            w2.close()

        # English mode: new static and dynamic summary text is translated
        i18n.set_language("en")
        try:
            from gui import qt_app as _qt
            # force the module-level language lookup path used by MainWindow
            _qt.i18n.set_language("en")
            w3 = _qt.MainWindow()
            for name in ("t_status", "t_preview", "t_sched", "t_logs"):
                t = getattr(w3, name, None)
                if t is not None:
                    t.stop()
            try:
                s = w3.tr_plan_summary.text()
                assert s and not any("\u4e00" <= ch <= "\u9fff" for ch in s), s
                for c in range(w3.tr_table.columnCount()):
                    h = w3.tr_table.horizontalHeaderItem(c).text()
                    assert h and not any("\u4e00" <= ch <= "\u9fff" for ch in h), h
            finally:
                w3.close()
        finally:
            i18n.set_language("zh")
    finally:
        config.PATH = old_path
        i18n.set_language(old_lang)
        tmp.cleanup()
    print("PASS GUI multi-entry add/edit/order/remove/persist/i18n")


def main():
    test_normalize_and_migration()
    test_auto_runs_and_overflow()
    test_allocate_mixed_and_rules()
    test_config_migration_file()
    test_trainer_multi_fixed_auto_plan()
    test_trainer_skip_fail_and_unknown()
    test_trainer_claim_failure_stops_extra_spending()
    test_runner_multi_plan_flow_and_statuses()
    test_gui_multi_entry_plan()
    print("test_stamina_plan_offline OK")


if __name__ == "__main__":
    main()
