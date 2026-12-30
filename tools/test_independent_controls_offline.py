"""Offline tests for Independent-page round/session controls and real dispatch.

Covers, without any real game input, network or user config:
  * native QWidget controls for Scarlet Gambit rounds / Coffee House sessions
    and claim budgets, persistence, 0 and upper bounds, English copy;
  * Independent dispatch -> DailyRunner plan (including denial of City Roaming
    while daily Reward claiming still keeps working);
  * DailyRunner -> run_vine / run_coffee call parameters, status and counts;
  * CoffeeRunner multi-session loop (shared claim budget, stop, failure, zero);
  * legacy daily plans (no explicit runs) migrate their visible count to real
    business sessions, while the independent page keeps its own semantics.

Run: python -X utf8 tools/test_independent_controls_offline.py
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import time
from contextlib import ExitStack
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QLabel,  # noqa: E402
                               QPushButton)

from sc import config, i18n  # noqa: E402
from sc import live as sc_live  # noqa: E402
from sc import stop as stop_mod  # noqa: E402
from tasks import coffee as coffee_mod  # noqa: E402
from tasks import runner as runner_mod  # noqa: E402
from tasks import vine as vine_mod  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_independent_controls_")
config.PATH = os.path.join(TMP.name, "config.json")

from gui import qt_app  # noqa: E402
from gui.qt_app import MainWindow  # noqa: E402
from gui.qt_value_dropdown import NumericDropdown  # noqa: E402

APP = QApplication.instance() or QApplication([])


def _reset_config():
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    config.save(config.load())


def _stop_timers(w):
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()


def _sync_run_bg(w):
    def rb(name, fn):
        assert not w.busy, f"re-entrant run_bg: {name}"
        w.bridge.busy.emit(True)
        try:
            return fn()
        finally:
            w._last_run = time.strftime("%H:%M:%S")
            w.bridge.busy.emit(False)

    w.run_bg = rb


def new_window():
    _reset_config()
    w = MainWindow()
    _stop_timers(w)
    _sync_run_bg(w)
    return w


# --------------------------------------------------------------------- native UI
def test_native_controls_persistence_and_bounds():
    i18n.set_language("zh")
    w = new_window()
    try:
        assert w.stack.count() == 6
        v_runs, v_claims = w.sp_ind_vine_runs, w.sp_ind_vine_claims
        c_runs, c_claims = w.sp_ind_coffee_runs, w.sp_ind_coffee_claims
        for sp in (v_runs, v_claims, c_runs, c_claims):
            # Integrated with the finite numeric dropdown conversion.
            assert isinstance(sp, NumericDropdown)
            assert (sp.minimum(), sp.maximum()) == (0, 10), (sp.minimum(), sp.maximum())
            assert sp.options() == tuple(range(0, 11)), sp.options()
            assert sp.value() == 1
        assert v_runs.suffix() == " 局" and v_claims.suffix() == " 次"
        assert c_runs.suffix() == " 次" and c_claims.suffix() == " 次"

        page = w.stack.widget(3)
        texts = [b.text() for b in page.findChildren(QAbstractButton)]
        for want in ("刷取体力一次", "▶ 运行红藤秘弈", "▶ 运行咖啡工坊", "送礼一次",
                     "领取地产收益", "希尔伯特旅馆一次"):
            assert want in texts, (want, texts)
        assert not any("城中漫游" in t for t in texts), texts
        assert not hasattr(w, "btn_standalone_roaming")
        labels = [lb.text() for lb in page.findChildren(QLabel)]
        assert not any("城中漫游" in t for t in labels), labels
        assert any("局数" in t for t in labels) and any("营业次数" in t for t in labels)

        # Daily page still exposes and selects City Roaming normally.
        assert w.ck_roaming is not None
        daily0 = w._collect_daily_plan()
        assert "reward.roaming" in runner_mod.enabled_items(daily0), daily0
        assert daily0["vine"] == {"claims": 1, "role": "红蔷薇"}, daily0["vine"]
        assert daily0["coffee"] == {"runs": 1, "claims": 1}, daily0["coffee"]

        # Real widget edits persist to an independent section only.
        v_runs.setValue(3)
        v_claims.setValue(2)
        c_runs.setValue(4)
        c_claims.setValue(1)
        saved = config.load()
        assert saved["independent"] == {
            "vine": {"runs": 3, "claims": 2},
            "coffee": {"runs": 4, "claims": 1},
        }, saved["independent"]
        assert "runs" not in (saved["daily"].get("vine") or {}), saved["daily"].get("vine")
        assert saved["daily"].get("coffee") == daily0["coffee"], saved["daily"].get("coffee")
        daily1 = w._collect_daily_plan()
        assert daily1["vine"] == daily0["vine"] and daily1["coffee"] == daily0["coffee"]

        # Single plans use the independent controls and only the selected item.
        pv = w._single_plan("auto.vine")
        assert runner_mod.enabled_items(pv) == ["auto.vine"]
        assert pv["vine"] == {"runs": 3, "claims": 2, "role": "红蔷薇"}, pv["vine"]
        pc = w._single_plan("auto.coffee")
        assert runner_mod.enabled_items(pc) == ["auto.coffee"]
        assert pc["coffee"] == {"runs": 4, "claims": 1}, pc["coffee"]
        assert runner_mod.enabled_items(w._single_plan("reward.roaming")) == []
        pe = w._single_plan("reward.estate")
        assert runner_mod.enabled_items(pe) == ["reward.estate"]
        assert pe["reward_sub"] == {"estate": True, "roaming": False}

        # Fresh window restores the independent numbers; daily stays unchanged.
        w.close()
        w2 = MainWindow()
        _stop_timers(w2)
        try:
            assert (w2.sp_ind_vine_runs.value(), w2.sp_ind_vine_claims.value()) == (3, 2)
            assert (w2.sp_ind_coffee_runs.value(), w2.sp_ind_coffee_claims.value()) == (4, 1)
            assert w2._collect_daily_plan()["vine"] == daily0["vine"]
            # Bounds: dropdown maps out-of-range selections to nearest legal
            # value like the former QSpinBox clamp; persisted stays 0..10.
            w2.sp_ind_vine_runs.setValue(999)
            w2.sp_ind_coffee_claims.setValue(-7)
            assert w2.sp_ind_vine_runs.value() == 10
            assert w2.sp_ind_coffee_claims.value() == 0
            got = config.load()["independent"]
            assert got["vine"]["runs"] == 10 and got["coffee"]["claims"] == 0, got
        finally:
            w2.close()
        w = None
    finally:
        if w is not None:
            w.close()
    print("PASS native independent controls, daily isolation, persistence, bounds")


def test_native_english_and_themes():
    _reset_config()
    i18n.set_language("en")
    w = None
    w2 = None
    try:
        w = MainWindow()
        _stop_timers(w)
        page = w.stack.widget(3)
        labels = [lb.text() for lb in page.findChildren(QLabel)]
        buttons = [b.text() for b in page.findChildren(QAbstractButton)]
        assert "▶ Run Scarlet Gambit" in buttons and "▶ Run Coffee House" in buttons, buttons
        assert "Rounds" in labels and "Business sessions" in labels, labels
        assert "Claim budget" in labels, labels
        assert w.sp_ind_vine_runs.suffix() == " rounds", w.sp_ind_vine_runs.suffix()
        assert w.sp_ind_coffee_runs.suffix() == " times", w.sp_ind_coffee_runs.suffix()
        assert not any("城中漫游" in t or "City Roaming" in t for t in labels), labels
        assert w.btn_standalone_vine.minimumHeight() >= 36
        assert w.sp_ind_vine_runs.isEnabled() and w.sp_ind_coffee_claims.isEnabled()
    finally:
        if w is not None:
            w.close()
        i18n.set_language("zh")
    # Offscreen light/dark theme application on the real page (no native window).
    w2 = MainWindow()
    try:
        _stop_timers(w2)
        w2._apply_native_theme("light")
        assert w2.sp_ind_vine_runs.isVisibleTo(w2.stack.widget(3)) or w2.stack.widget(3).isVisible()
        assert w2.btn_standalone_coffee.text() == "▶ 运行咖啡工坊"
        w2._apply_native_theme("dark")
        assert w2.btn_standalone_coffee.text() == "▶ 运行咖啡工坊"
    finally:
        w2.close()
    print("PASS native independent English copy and light/dark themes")


# --------------------------------------------------------------- GUI -> runner
class _RecordingRunner:
    calls: list = []

    def __init__(self, ctx, plan, log=None, emit=None, dry=False):
        self.plan = copy.deepcopy(plan)
        self.emit = emit
        self.dry = dry
        self.log = log
        _RecordingRunner.calls.append(self)

    def run(self):
        ids = runner_mod.enabled_items(self.plan)
        for iid in ids:
            self.emit({"type": "start", "id": iid, "title": runner_mod.ITEM_TITLES[iid]})
            self.emit({"type": "result", "id": iid, "status": "ok",
                       "expected": runner_mod.expected_text(iid, self.plan),
                       "actual": "recorded"})
        self.emit({"type": "done", "ok": True, "summary": "recorded",
                   "close_script": False, "report_path": "", "results": []})
        return {"ok": True, "results": [], "close_script": False}


def test_independent_dispatch_to_runner_plan():
    w = new_window()
    try:
        _RecordingRunner.calls = []
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(qt_app, "is_admin", return_value=True))
            stack.enter_context(mock.patch.object(runner_mod, "DailyRunner", _RecordingRunner))
            w.sp_ind_vine_runs.setValue(5)
            w.sp_ind_vine_claims.setValue(3)
            w.btn_standalone_vine.click()
            assert len(_RecordingRunner.calls) == 1
            plan = _RecordingRunner.calls[-1].plan
            assert runner_mod.enabled_items(plan) == ["auto.vine"]
            assert plan["vine"] == {"runs": 5, "claims": 3, "role": "红蔷薇"}, plan["vine"]
            assert _RecordingRunner.calls[-1].dry is False
            assert "5 局" in w.status_daily.table.item(0, 2).text()

            w.sp_ind_coffee_runs.setValue(4)
            w.sp_ind_coffee_claims.setValue(2)
            w.btn_standalone_coffee.click()
            assert len(_RecordingRunner.calls) == 2
            plan = _RecordingRunner.calls[-1].plan
            assert runner_mod.enabled_items(plan) == ["auto.coffee"]
            assert plan["coffee"] == {"runs": 4, "claims": 2}, plan["coffee"]
            assert "4 次咖啡工坊营业" in w.status_daily.table.item(0, 2).text()

            # 0 means no dispatch at all (no runner, no admin prompt, no game touch).
            n = len(_RecordingRunner.calls)
            w.sp_ind_vine_runs.setValue(0)
            w.btn_standalone_vine.click()
            w.sp_ind_coffee_runs.setValue(0)
            w.btn_standalone_coffee.click()
            assert len(_RecordingRunner.calls) == n, len(_RecordingRunner.calls)
            logtext = w.console.toPlainText()
            assert "为 0，未执行" in logtext, logtext[-300:]

            # City Roaming is not an Independent item, even by direct method call.
            w._run_single_item("reward.roaming")
            assert len(_RecordingRunner.calls) == n
            assert "不属于独立单项" in w.console.toPlainText()
            assert "reward.roaming" not in runner_mod.INDEPENDENT_ITEM_IDS

            # Daily run still includes its normal City Roaming reward item.
            w.sp_ind_vine_runs.setValue(3)
            w.btn_run.click()
            assert len(_RecordingRunner.calls) == n + 1
            daily = _RecordingRunner.calls[-1].plan
            assert "reward.roaming" in runner_mod.enabled_items(daily)
            assert "runs" not in daily["vine"] and daily["coffee"] == {"runs": 1, "claims": 1}, daily
    finally:
        w.close()
    print("PASS independent UI -> runner plan, zero no-op, roaming denial, daily intact")


# ------------------------------------------------------------ runner -> backend
class _FakeGame:
    alive = True
    hwnd = 1


class _FakeCtx:
    def __init__(self, game=True):
        self.game = _FakeGame() if game else None
        self.launched = 0
        self.closed = 0

    def get_game(self):
        return self.game

    def launch(self):
        self.launched += 1
        return True

    def close_game(self):
        self.closed += 1
        return True


def _live_text(text):
    class FakeLive:
        def __init__(self, *a, **k):
            self.g = _FakeGame()

        def text(self, *a, **k):
            return text

        def press(self, *a, **k):
            pass

    return FakeLive


def _base_plan():
    return {
        "launch": False,
        "auto": True,
        "auto_sub": {"stamina": False, "vine": False, "coffee": False},
        "gift": False,
        "reward": False,
        "reward_sub": {"estate": False, "roaming": False},
        "hotel": False,
        "end": False,
        "end_sub": {"close_game": False, "close_script": False},
        "vine": {"claims": 1, "role": "红蔷薇"},
        "coffee": {"claims": 1},
    }


def _run_runner(plan, *, dry=False, game=True):
    events = []
    ctx = _FakeCtx(game=game)
    r = runner_mod.DailyRunner(ctx, plan, log=lambda *a: None, emit=events.append, dry=dry)
    with mock.patch.object(sc_live, "Live", _live_text("功能轮盘")):
        report = r.run()
    results = [e for e in events if e.get("type") == "result"]
    return report, results, ctx


def test_runner_vine_parameters_counts_and_status():
    calls = []

    # --- explicit 3 rounds / budget 2 -> exact args, success and truthful counts
    plan = _base_plan()
    plan["auto_sub"]["vine"] = True
    plan["vine"] = {"runs": 3, "claims": 2, "role": "尔阁"}
    with mock.patch.object(vine_mod, "run_vine",
                           lambda live, **kw: (calls.append(kw) or {
                               "stop": "done", "claimed": kw["claims"],
                               "runs": [{"run": i + 1} for i in range(kw["max_runs"])],
                               "world": True})):
        report, results, ctx = _run_runner(plan)
    assert report["ok"] is True, report
    assert len(calls) == 1
    kw = calls[0]
    assert kw["max_runs"] == 3 and kw["claims"] == 2, kw
    assert kw["keep_playing"] is True and kw["role"] == "尔阁", kw
    assert kw["enter"] is True and kw["exit_world"] is True
    res = results[0]
    assert res["status"] == "ok", res
    assert "完成 3/3 局" in res["actual"] and "领奖 2/2 次" in res["actual"], res["actual"]
    assert "3 局" in res["expected"] and "最多成功领奖 2 次" in res["expected"]
    assert ctx.launched == 0

    # --- budget > rounds: effective budget clamps to rounds; never asks for more claims
    calls.clear()
    plan = _base_plan()
    plan["auto_sub"]["vine"] = True
    plan["vine"] = {"runs": 2, "claims": 5, "role": "红蔷薇"}
    with mock.patch.object(vine_mod, "run_vine",
                           lambda live, **kw: (calls.append(kw) or {
                               "stop": "done", "claimed": kw["claims"],
                               "runs": [{"run": 1}, {"run": 2}], "world": True})):
        report, results, _ctx = _run_runner(plan)
    assert report["ok"] is True and calls[0]["max_runs"] == 2 and calls[0]["claims"] == 2, calls
    assert "最多成功领奖 2 次" in results[0]["expected"], results[0]["expected"]

    # --- budget 0: still plays the requested rounds, but no claim budget is sent
    calls.clear()
    plan["vine"] = {"runs": 3, "claims": 0, "role": "红蔷薇"}
    with mock.patch.object(vine_mod, "run_vine",
                           lambda live, **kw: (calls.append(kw) or {
                               "stop": "done", "claimed": 0,
                               "runs": [{"run": 1}, {"run": 2}, {"run": 3}],
                               "world": True})):
        report, results, _ctx = _run_runner(plan)
    assert report["ok"] is True, report
    assert calls[0]["max_runs"] == 3 and calls[0]["claims"] == 0 and calls[0]["keep_playing"] is True
    assert results[0]["status"] == "ok" and "领奖 0/0 次" in results[0]["actual"], results[0]

    # --- idle/budget shortage mid-way: done but fewer claims/rounds => mismatch, never retried
    calls.clear()
    plan["vine"] = {"runs": 3, "claims": 3, "role": "红蔷薇"}
    with mock.patch.object(vine_mod, "run_vine",
                           lambda live, **kw: (calls.append(kw) or {
                               "stop": "done", "claimed": 1,
                               "runs": [{"run": 1}, {"run": 2}, {"run": 3}],
                               "world": True})):
        report, results, _ctx = _run_runner(plan)
    assert len(calls) == 1
    assert report["ok"] is False and results[0]["status"] == "mismatch", results[0]
    assert "完成 3/3 局" in results[0]["actual"] and "领奖 1/3 次" in results[0]["actual"]

    # --- stop/role failure returns partial counts and is failed, not retried
    calls.clear()
    with mock.patch.object(vine_mod, "run_vine",
                           lambda live, **kw: (calls.append(kw) or {
                               "stop": "stopped", "claimed": 0,
                               "runs": [{"run": 1}], "world": False})):
        report, results, _ctx = _run_runner(plan)
    assert len(calls) == 1
    assert report["ok"] is False and results[0]["status"] == "fail", results[0]
    assert "完成 1/3 局" in results[0]["actual"] and "stop=stopped" in results[0]["actual"]

    # --- 0 rounds: backend no-op/skip, no backend call, no game needed
    calls.clear()
    plan["vine"] = {"runs": 0, "claims": 3, "role": "红蔷薇"}
    with mock.patch.object(vine_mod, "run_vine", side_effect=AssertionError("must not run")):
        report, results, ctx = _run_runner(plan, game=False)
    assert report["ok"] is True and results[0]["status"] == "skip", results
    assert "0 局" in results[0]["actual"] and ctx.launched == 0
    assert not calls

    # --- dry run: planned, no backend call
    calls.clear()
    plan["vine"] = {"runs": 2, "claims": 1, "role": "红蔷薇"}
    with mock.patch.object(vine_mod, "run_vine", side_effect=AssertionError("must not run")):
        report, results, _ctx = _run_runner(plan, dry=True)
    assert results[0]["status"] == "planned" and not calls
    assert "计划 2 局" in results[0]["actual"], results[0]["actual"]

    # --- legacy daily plan (no runs key): old call shape and semantics untouched
    calls.clear()
    plan = _base_plan()
    plan["auto_sub"]["vine"] = True
    plan["vine"] = {"claims": 2, "role": "红蔷薇"}
    with mock.patch.object(vine_mod, "run_vine",
                           lambda live, **kw: (calls.append(kw) or {
                               "stop": "done", "claimed": 2,
                               "runs": [{"run": 1}, {"run": 2}], "world": True})):
        report, results, _ctx = _run_runner(plan)
    assert report["ok"] is True, report
    assert calls[0]["claims"] == 2 and "max_runs" not in calls[0] and "keep_playing" not in calls[0], calls
    assert results[0]["expected"] == "大厅切换为 红蔷薇 并完成 1 局红藤秘弈并领奖 2 次"
    print("PASS runner -> Scarlet Gambit args, 0/upper/shortage/stop/dry, legacy")


def test_runner_coffee_parameters_counts_and_status():
    calls = []

    def fake_coffee(live, **kw):
        calls.append(kw)
        runs = kw.get("runs", 1)
        claims = kw.get("claims", 1)
        rounds = []
        left = claims
        served = 0
        for i in range(runs):
            got = 1 if left > 0 else 0
            left -= got
            served += 60
            rounds.append({"run": i + 1, "won": True, "served": 60, "claimed": got,
                           "cost": 6 if got else None, "preview": 6000})
        return {"stop": "done", "won": True, "claimed": claims - left,
                "served": served, "cost": 6, "preview": 6000, "world": True,
                "requested_runs": runs, "completed_runs": len(rounds), "runs": rounds}

    plan = _base_plan()
    plan["auto_sub"]["coffee"] = True
    plan["coffee"] = {"runs": 3, "claims": 2}

    # --- explicit 3 sessions / budget 2
    calls.clear()
    with mock.patch.object(coffee_mod, "run_coffee", fake_coffee):
        report, results, _ctx = _run_runner(plan)
    assert report["ok"] is True, report
    kw = calls[0]
    assert kw["runs"] == 3 and kw["claims"] == 2, kw
    assert kw["enter"] is True and kw["exit_world"] is True
    res = results[0]
    assert res["status"] == "ok", res
    assert "完成 3/3 次营业" in res["actual"] and "出杯 180" in res["actual"], res["actual"]
    assert "领奖 2/2 次" in res["actual"] and "消耗 6,6" in res["actual"], res["actual"]
    assert "3 次咖啡工坊营业" in res["expected"] and "每次为一局营业" in res["expected"]

    # --- budget > sessions clamps to sessions
    calls.clear()
    plan2 = copy.deepcopy(plan)
    plan2["coffee"] = {"runs": 2, "claims": 7}
    with mock.patch.object(coffee_mod, "run_coffee", fake_coffee):
        report, results, _ctx = _run_runner(plan2)
    assert report["ok"] is True and calls[0]["runs"] == 2 and calls[0]["claims"] == 2, calls
    assert "领奖 2/2 次" in results[0]["actual"]

    # --- budget 0 runs all requested sessions without claiming
    calls.clear()
    plan2["coffee"] = {"runs": 2, "claims": 0}
    with mock.patch.object(coffee_mod, "run_coffee", fake_coffee):
        report, results, _ctx = _run_runner(plan2)
    assert report["ok"] is True and calls[0]["runs"] == 2 and calls[0]["claims"] == 0, calls
    assert "出杯 120" in results[0]["actual"] and "领奖 0/0 次" in results[0]["actual"]

    # --- shortage: done but only one claim for budget 3 => mismatch, no second call
    calls.clear()

    def partial(live, **kw):
        calls.append(kw)
        return {"stop": "done", "won": True, "claimed": 1, "served": 180,
                "cost": 6, "preview": 6000, "world": True, "requested_runs": 3,
                "completed_runs": 3, "runs": [
                    {"run": 1, "won": True, "served": 60, "claimed": 1, "cost": 6},
                    {"run": 2, "won": True, "served": 60, "claimed": 0, "cost": None},
                    {"run": 3, "won": True, "served": 60, "claimed": 0, "cost": None}]}

    plan2["coffee"] = {"runs": 3, "claims": 3}
    with mock.patch.object(coffee_mod, "run_coffee", partial):
        report, results, _ctx = _run_runner(plan2)
    assert len(calls) == 1 and report["ok"] is False
    assert results[0]["status"] == "mismatch", results[0]
    assert "完成 3/3 次营业" in results[0]["actual"] and "领奖 1/3 次" in results[0]["actual"]

    # --- failed session stops remaining sessions => fail with truthful partial count
    calls.clear()

    def failed_round(live, **kw):
        calls.append(kw)
        return {"stop": "run_failed", "won": False, "claimed": 1, "served": 120,
                "world": True, "requested_runs": 3, "completed_runs": 2,
                "runs": [{"run": 1, "won": True, "served": 60, "claimed": 1},
                         {"run": 2, "won": False, "served": 60, "claimed": 0}]}

    with mock.patch.object(coffee_mod, "run_coffee", failed_round):
        report, results, _ctx = _run_runner(plan2)
    assert len(calls) == 1 and report["ok"] is False
    assert results[0]["status"] == "fail", results[0]
    assert "完成 2/3 次营业" in results[0]["actual"] and "领奖 1/3 次" in results[0]["actual"]

    # --- user stop: fail, no retry
    calls.clear()

    def stopped(live, **kw):
        calls.append(kw)
        return {"stop": "stopped", "won": False, "claimed": 0, "served": 60,
                "world": False, "completed_runs": 1,
                "runs": [{"run": 1, "won": False, "served": 60, "claimed": 0}]}

    with mock.patch.object(coffee_mod, "run_coffee", stopped):
        report, results, _ctx = _run_runner(plan2)
    assert len(calls) == 1 and report["ok"] is False and results[0]["status"] == "fail"
    assert "完成 1/3 次营业" in results[0]["actual"] and "stop=stopped" in results[0]["actual"]

    # --- 0 sessions: skip without calling backend or needing a game
    calls.clear()
    plan2["coffee"] = {"runs": 0, "claims": 3}
    with mock.patch.object(coffee_mod, "run_coffee", side_effect=AssertionError("must not run")):
        report, results, ctx = _run_runner(plan2, game=False)
    assert report["ok"] is True and results[0]["status"] == "skip", results
    assert "0 次营业" in results[0]["actual"] and not calls and ctx.launched == 0

    # --- dry run: planned, no backend call
    calls.clear()
    plan2["coffee"] = {"runs": 2, "claims": 1}
    with mock.patch.object(coffee_mod, "run_coffee", side_effect=AssertionError("must not run")):
        report, results, _ctx = _run_runner(plan2, dry=True)
    assert results[0]["status"] == "planned" and not calls
    assert "计划 2 次营业" in results[0]["actual"], results[0]["actual"]

    # --- legacy daily plan (no runs key): claims=N was the visible daily count
    # and migrates to N real sessions sharing N claims; the backend is called
    # with an explicit runs count instead of silently defaulting to one.
    calls.clear()
    plan = _base_plan()
    plan["auto_sub"]["coffee"] = True
    plan["coffee"] = {"claims": 1}
    legacy_res = {"stop": "done", "won": True, "served": 61, "claimed": 1, "cost": 6,
                  "preview": 6000, "world": True, "requested_runs": 1,
                  "completed_runs": 1,
                  "runs": [{"run": 1, "won": True, "served": 61, "claimed": 1,
                            "cost": 6, "preview": 6000}]}
    with mock.patch.object(coffee_mod, "run_coffee",
                           lambda live, **kw: (calls.append(kw) or copy.deepcopy(legacy_res))):
        report, results, _ctx = _run_runner(plan)
    assert report["ok"] is True, report
    assert calls[0]["runs"] == 1 and calls[0]["claims"] == 1, calls[0]
    assert results[0]["expected"] == ("完成 1 次咖啡工坊营业（每次为一局营业，可完成多单/杯）；"
                                      "最多成功领奖 1 次（领奖预算 1 次）"), results[0]["expected"]
    assert "完成 1/1 次营业" in results[0]["actual"] and "出杯 61" in results[0]["actual"], results[0]["actual"]
    print("PASS runner -> Coffee House args, 0/upper/shortage/failure/stop/dry, legacy migration")


# --------------------------------------------------- CoffeeRunner multi-session
class _ProbeCoffee(coffee_mod.CoffeeRunner):
    """Drive the real CoffeeRunner.run()/report loop with fake game methods."""

    def __init__(self, *, outcomes=None, claims=1, runs=3, stop_on_start=None,
                 exit_world=False):
        self.outcomes = list(outcomes or [])
        self.stop_on_start = stop_on_start
        self.start_calls = 0
        self.exit_calls = 0
        self.recover_calls = 0
        self.logs = []
        self.shots = []
        self.L = type("L", (), {"text": staticmethod(lambda: "功能轮盘")})()
        self.g = None
        self.log = lambda *a, **k: self.logs.append(" ".join(str(x) for x in a))
        self.claims_budget = max(0, min(10, int(claims)))
        self.enter = True
        self.exit_world = exit_world
        self.vision = None
        self.stage = None
        self.requested_runs = max(0, min(coffee_mod.MAX_COFFEE_RUNS, int(runs)))
        self.served = 0
        self.claimed = 0
        self.won = False
        self.stop_reason = "done"
        self.world_after = None
        self.cost = None
        self.preview = None
        self.rounds = []
        self._idx = 0

    def log_msgs(self, *a, **k):
        pass

    def ensure_ready(self):
        return "lobby"

    def start_run(self):
        self.start_calls += 1
        if self.stop_on_start is not None and self.start_calls == self.stop_on_start:
            raise stop_mod.StopRequested("F8")

    def play(self):
        self.served += 60
        return "营业完成"

    def settle(self, t=""):
        won = bool(self.outcomes[self._idx]) if self._idx < len(self.outcomes) else True
        self._idx += 1
        self.won = won
        self.preview = 6000 if won else 0
        if won and self.claims_budget > 0:
            self.claims_budget -= 1
            self.claimed += 1
            self.cost = 6
        else:
            self.cost = None
        return won, self.claimed

    def _recover_to_lobby(self):
        self.recover_calls += 1
        return "world"

    def _exit_lobby_to_world(self):
        self.exit_calls += 1
        self.world_after = True
        return True

    def _shot(self, *a, **k):
        self.shots.append(a)


def test_coffee_backend_multi_session_loop():
    # Three sessions share one claim budget: only the first succeeds.
    r = _ProbeCoffee(outcomes=[True, True, True], claims=1, runs=3)
    res = r.run()
    assert res["stop"] == "done", res
    assert r.start_calls == 3 and len(res["runs"]) == 3 and res["completed_runs"] == 3
    assert res["claimed"] == 1 and res["served"] == 180 and r.claims_budget == 0, res
    assert [x["claimed"] for x in res["runs"]] == [1, 0, 0], res["runs"]
    assert [x["served"] for x in res["runs"]] == [60, 60, 60], res["runs"]
    assert [x["won"] for x in res["runs"]] == [True, True, True]
    assert [x["cost"] for x in res["runs"]] == [6, None, None]
    assert res["requested_runs"] == 3 and r.exit_calls == 0 and r.recover_calls == 0

    # Budget 0: all requested sessions still run, zero claims.
    r = _ProbeCoffee(outcomes=[True, True], claims=0, runs=2)
    res = r.run()
    assert res["stop"] == "done" and r.start_calls == 2 and res["claimed"] == 0
    assert res["served"] == 120 and [x["claimed"] for x in res["runs"]] == [0, 0]

    # A failed business session stops the remaining sessions (no retry/extra spend).
    r = _ProbeCoffee(outcomes=[True, False, True], claims=3, runs=3)
    res = r.run()
    assert res["stop"] == "run_failed" and r.start_calls == 2 and len(res["runs"]) == 2
    assert res["completed_runs"] == 2 and res["claimed"] == 1 and res["served"] == 120
    assert res["runs"][1]["won"] is False, res["runs"]

    # F8 stop between sessions: no third session starts; partial counts are returned.
    r = _ProbeCoffee(outcomes=[True, True, True], claims=3, runs=3, stop_on_start=2)
    res = r.run()
    assert res["stop"] == "stopped" and r.start_calls == 2 and len(res["runs"]) == 1
    assert res["completed_runs"] == 1 and res["claimed"] == 1 and res["served"] == 60
    assert "error" not in res and r.recover_calls == 1

    # Zero sessions: complete no-op, no game interaction at all.
    r = _ProbeCoffee(outcomes=[True], claims=1, runs=0)
    res = r.run()
    assert res["stop"] == "done" and r.start_calls == 0 and res["runs"] == []
    assert res["served"] == 0 and res["claimed"] == 0 and res["completed_runs"] == 0
    assert r.exit_calls == 0 and r.recover_calls == 0
    print("PASS CoffeeRunner multi-session budget/failure/stop/zero loop")


def main():
    test_native_controls_persistence_and_bounds()
    test_native_english_and_themes()
    test_independent_dispatch_to_runner_plan()
    test_runner_vine_parameters_counts_and_status()
    test_runner_coffee_parameters_counts_and_status()
    test_coffee_backend_multi_session_loop()
    print("test_independent_controls_offline OK")


if __name__ == "__main__":
    main()
