"""Offline end-to-end regression for daily Coffee House sessions.

Covers, without any real game/window/config/log access:
  * legacy daily.coffee={"claims": 6} -> config.load / web plan / runner normalize
    migrates to 6 actual business sessions with a 6-claim budget;
  * legacy claims=0 keeps its documented meaning (one session, no claim);
  * explicit daily runs/claims are preserved and the claim budget is capped by runs;
  * config -> normalize -> DailyRunner -> real CoffeeRunner.run loop (fake game
    methods) -> markdown/JSON report states 6/6 sessions and claims truthfully;
  * fewer completed sessions or fewer successful claims remain fail/mismatch
    (never softened to ok);
  * native Qt daily widgets expose both values, save/restore them, and migrate
    a legacy claims-only config in the UI.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from sc import config  # noqa: E402
from sc import live as sc_live  # noqa: E402
from tasks import coffee as coffee_mod  # noqa: E402
from tasks import runner as runner_mod  # noqa: E402
from gui import web_daily_plan as dp  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_daily_coffee_")
config.PATH = os.path.join(TMP.name, "config.json")

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
from gui.qt_app import MainWindow  # noqa: E402
from gui.qt_value_dropdown import NumericDropdown  # noqa: E402

APP = QApplication.instance() or QApplication([])


def _write_raw(raw: dict) -> None:
    with open(config.PATH, "w", encoding="utf-8") as fh:
        json.dump(raw, fh, ensure_ascii=False)


def _fresh() -> dict:
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    return config.load()


def _stop_timers(w) -> None:
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()


def _plan(coffee: dict) -> dict:
    return {
        "launch": False, "auto": True,
        "auto_sub": {"stamina": False, "vine": False, "coffee": True},
        "gift": False, "gift_pref": {"mode": "lowest", "preferred": ""},
        "reward": False, "reward_sub": {"estate": False, "roaming": False},
        "hotel": False, "end": False,
        "end_sub": {"close_game": False, "close_script": False},
        "vine": {"claims": 1, "role": "红蔷薇"}, "coffee": copy.deepcopy(coffee),
    }


# ---------------------------------------------------------------- migration contract
def test_config_and_web_plan_migration():
    assert config.DEFAULTS["daily"]["coffee"] == {"runs": 1, "claims": 1}
    cases = [
        ({"claims": 6}, {"runs": 6, "claims": 6}),
        ({"claims": 3}, {"runs": 3, "claims": 3}),
        ({"claims": 1}, {"runs": 1, "claims": 1}),
        ({"claims": 10}, {"runs": 10, "claims": 10}),
        ({"claims": 0}, {"runs": 1, "claims": 0}),
        ({"claims": 99}, {"runs": 10, "claims": 10}),
        ({"claims": -3}, {"runs": 1, "claims": 0}),
        ({"claims": None}, {"runs": 1, "claims": 0}),
        ({}, {"runs": 1, "claims": 1}),
        # explicit runs always wins over legacy inference
        ({"runs": 2, "claims": 5}, {"runs": 2, "claims": 5}),
        ({"runs": 6, "claims": 0}, {"runs": 6, "claims": 0}),
        ({"runs": 0, "claims": 3}, {"runs": 0, "claims": 3}),
        ({"runs": 1, "claims": 6}, {"runs": 1, "claims": 6}),
    ]
    for raw_coffee, expected in cases:
        _write_raw({"daily": {"coffee": raw_coffee}})
        cfg = config.load()
        assert cfg["daily"]["coffee"] == expected, (raw_coffee, cfg["daily"]["coffee"], expected)
        wp = dp.plan_from_config({"daily": {"coffee": copy.deepcopy(raw_coffee)}})
        assert wp["coffee"] == expected, (raw_coffee, wp["coffee"], expected)
        norm = runner_mod.normalize_coffee_cfg({"coffee": raw_coffee})
        assert norm["runs"] == expected["runs"] and norm["claims"] == expected["claims"], (raw_coffee, norm)
        assert norm["effective_claims"] == min(expected["runs"], expected["claims"]), (raw_coffee, norm)
    # A saved config that went through config.load/load->save stays stable.
    _write_raw({"daily": {"coffee": {"claims": 6}}})
    cfg = config.load()
    config.save(cfg)
    assert config.load()["daily"]["coffee"] == {"runs": 6, "claims": 6}
    assert _fresh()["daily"]["coffee"] == {"runs": 1, "claims": 1}
    print("PASS config/Web plan/runner migration: legacy claims=6 -> runs=6 claims=6, claims=0 -> 1/0")


def test_independent_coffee_semantics_unchanged():
    # Independent page always owned two separate controls. A legacy independent
    # block without runs stays one session with its original claim budget; it
    # must not inherit the daily claims->sessions migration.
    assert runner_mod.normalize_independent_cfg({"coffee": {"claims": 6}})["coffee"] == {
        "runs": 1, "claims": 6}
    assert runner_mod.normalize_independent_cfg({"coffee": {"claims": 0}})["coffee"] == {
        "runs": 1, "claims": 0}
    assert runner_mod.normalize_independent_cfg({})["coffee"] == {"runs": 1, "claims": 1}
    assert runner_mod.normalize_independent_cfg({"coffee": {"runs": 4, "claims": 2}})["coffee"] == {
        "runs": 4, "claims": 2}
    assert runner_mod.normalize_independent_cfg({"coffee": {"runs": 0, "claims": 3}})["coffee"] == {
        "runs": 0, "claims": 3}
    # Explicit independent plan (as built by _single_plan) keeps budget > runs
    # clamped only at execution, exactly as before.
    norm = runner_mod.normalize_coffee_cfg({"coffee": {"runs": 2, "claims": 7}})
    assert norm["runs"] == 2 and norm["claims"] == 7 and norm["effective_claims"] == 2
    print("PASS independent Coffee House legacy/explicit semantics unchanged")


# ---------------------------------------------------------------- fake backend
class _FakeGame:
    alive = True
    hwnd = 1


class _FakeCtx:
    def __init__(self, game=True):
        self.game = _FakeGame() if game else None
        self.launched = 0

    def get_game(self):
        return self.game


def _live_text(text):
    class FakeLive:
        def __init__(self, *a, **k):
            self.g = _FakeGame()

        def text(self, *a, **k):
            return text

        def press(self, *a, **k):
            pass

    return FakeLive


class _FakeCoffeeRunner(coffee_mod.CoffeeRunner):
    """Drive the real CoffeeRunner.run() loop with fake in-memory game methods."""

    COST = 6

    def __init__(self, *, claims=1, runs=1, outcomes=None, claim_cap=None,
                 served_per_run=60, exit_world=False):
        self.outcomes = list(outcomes or [])
        self.claim_cap = claim_cap
        self.served_per_run = served_per_run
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

    def ensure_ready(self):
        return "lobby"

    def start_run(self):
        self.start_calls += 1

    def play(self):
        self.served += self.served_per_run
        return "营业完成"

    def settle(self, t=""):
        won = bool(self.outcomes[self._idx]) if self._idx < len(self.outcomes) else True
        self._idx += 1
        self.won = won
        self.preview = 6000 if won else 0
        allowed = self.claim_cap is None or self.claimed < self.claim_cap
        if won and self.claims_budget > 0 and allowed:
            self.claims_budget -= 1
            self.claimed += 1
            self.cost = self.COST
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


def _backend(calls, **runner_kw):
    def fake_run_coffee(L, claims=1, log=print, enter=True, exit_world=False,
                        stage=None, runs=1):
        kwargs = {"claims": claims, "runs": runs, "enter": enter,
                  "exit_world": exit_world, "stage": stage}
        runner = _FakeCoffeeRunner(claims=claims, runs=runs, exit_world=exit_world,
                                   **runner_kw)
        calls.append({"kwargs": kwargs, "runner": runner})
        return runner.run()
    return fake_run_coffee


def _run_daily(plan, backend, *, dry=False, game=True):
    events = []
    ctx = _FakeCtx(game=game)
    r = runner_mod.DailyRunner(ctx, copy.deepcopy(plan), log=lambda *a, **k: None,
                               emit=events.append, dry=dry)
    with mock.patch.object(coffee_mod, "run_coffee", backend), \
            mock.patch.object(sc_live, "Live", _live_text("功能轮盘")):
        report = r.run()
    results = [e for e in events if e.get("type") == "result"]
    return report, results, ctx


def _read_report(report):
    path = report.get("report_path")
    assert path and os.path.isfile(path), path
    md = Path(path).read_text(encoding="utf-8")
    js = Path(path[:-3] + ".json")
    assert js.is_file(), js
    data = json.loads(js.read_text(encoding="utf-8"))
    return md, data


def test_end_to_end_config_normalize_runner_report():
    old_root = runner_mod.ROOT
    with tempfile.TemporaryDirectory(prefix="csp_daily_coffee_report_") as td:
        runner_mod.ROOT = td
        try:
            # --- The exact production shape: daily.coffee={"claims":6}, no runs.
            _write_raw({"daily": {
                "launch": False, "auto": True,
                "auto_sub": {"stamina": False, "vine": False, "coffee": True},
                "gift": False, "reward": False, "hotel": False, "end": False,
                "coffee": {"claims": 6},
            }})
            cfg = config.load()
            plan = copy.deepcopy(cfg["daily"])
            assert plan["coffee"] == {"runs": 6, "claims": 6}
            assert runner_mod.enabled_items(plan) == ["auto.coffee"]
            # Expected wording is visible before execution and matches six sessions.
            rows = runner_mod.plan_rows(plan)
            assert len(rows) == 1
            assert rows[0]["expected"] == (
                "完成 6 次咖啡工坊营业（每次为一局营业，可完成多单/杯）；"
                "最多成功领奖 6 次（领奖预算 6 次）"), rows[0]["expected"]

            calls = []
            report, results, ctx = _run_daily(plan, _backend(calls))
            assert len(calls) == 1, calls
            kw = calls[0]["kwargs"]
            assert kw["runs"] == 6 and kw["claims"] == 6, kw
            assert kw["enter"] is True and kw["exit_world"] is True, kw
            backend_runner = calls[0]["runner"]
            assert backend_runner.start_calls == 6, backend_runner.start_calls
            assert len(backend_runner.rounds) == 6
            assert all(r["won"] for r in backend_runner.rounds)
            assert [r["served"] for r in backend_runner.rounds] == [60] * 6
            assert [r["claimed"] for r in backend_runner.rounds] == [1] * 6
            assert ctx.launched == 0
            assert report["ok"] is True, report
            assert len(results) == 1
            res = results[0]
            assert res["status"] == "ok", res
            assert res["expected"] == rows[0]["expected"]
            actual = res["actual"]
            assert "stop=done" in actual and "完成 6/6 次营业" in actual, actual
            assert "出杯 360" in actual and "领奖 6/6 次（预算 6 次）" in actual, actual
            assert "回世界=True" in actual, actual
            md, data = _read_report(report)
            rr = [r for r in data["results"] if r["id"] == "auto.coffee"][0]
            assert data["ok"] is True and rr["status"] == "ok", data
            assert rr["expected"] == rows[0]["expected"] and rr["actual"] == actual, rr
            assert "完成 6 次咖啡工坊营业" in md and "完成 6/6 次营业" in md, md
            assert "| 咖啡工坊 | ok |" in md, md

            # --- Explicit runs=6, budget=2: still six sessions, only two claims.
            calls = []
            report, results, _ = _run_daily(_plan({"runs": 6, "claims": 2}), _backend(calls))
            kw = calls[0]["kwargs"]
            assert kw["runs"] == 6 and kw["claims"] == 2, kw
            assert calls[0]["runner"].start_calls == 6
            assert [r["claimed"] for r in calls[0]["runner"].rounds] == [1, 1, 0, 0, 0, 0]
            res = results[0]
            assert report["ok"] is True and res["status"] == "ok", res
            assert res["expected"] == (
                "完成 6 次咖啡工坊营业（每次为一局营业，可完成多单/杯）；"
                "最多成功领奖 2 次（领奖预算 2 次）"), res["expected"]
            assert "完成 6/6 次营业" in res["actual"] and "领奖 2/2 次（预算 2 次）" in res["actual"], res["actual"]
            md, data = _read_report(report)
            assert "完成 6/6 次营业" in md and "完成 6 次咖啡工坊营业" in md, md

            # --- Explicit runs=6, budget=10: budget cannot exceed one claim per session.
            calls = []
            report, results, _ = _run_daily(_plan({"runs": 6, "claims": 10}), _backend(calls))
            kw = calls[0]["kwargs"]
            assert kw["runs"] == 6 and kw["claims"] == 6, kw
            assert calls[0]["runner"].start_calls == 6
            res = results[0]
            assert report["ok"] is True and res["status"] == "ok", res
            assert "最多成功领奖 6 次（领奖预算 10 次）" in res["expected"], res["expected"]
            assert "领奖 6/6 次（预算 10 次）" in res["actual"], res["actual"]

            # --- Explicit runs=6, budget=0: all six sessions still run, no claims.
            calls = []
            report, results, _ = _run_daily(_plan({"runs": 6, "claims": 0}), _backend(calls))
            kw = calls[0]["kwargs"]
            assert kw["runs"] == 6 and kw["claims"] == 0, kw
            assert calls[0]["runner"].start_calls == 6
            assert [r["claimed"] for r in calls[0]["runner"].rounds] == [0] * 6
            res = results[0]
            assert report["ok"] is True and res["status"] == "ok", res
            assert "最多成功领奖 0 次（领奖预算 0 次）" in res["expected"], res["expected"]
            assert "完成 6/6 次营业" in res["actual"] and "领奖 0/0 次（预算 0 次）" in res["actual"], res["actual"]

            # --- Legacy claims=0 (documented "play once, do not claim").
            _write_raw({"daily": {
                "launch": False, "auto": True,
                "auto_sub": {"stamina": False, "vine": False, "coffee": True},
                "gift": False, "reward": False, "hotel": False, "end": False,
                "coffee": {"claims": 0},
            }})
            plan0 = copy.deepcopy(config.load()["daily"])
            assert plan0["coffee"] == {"runs": 1, "claims": 0}
            calls = []
            report, results, _ = _run_daily(plan0, _backend(calls))
            assert calls[0]["kwargs"]["runs"] == 1 and calls[0]["kwargs"]["claims"] == 0
            assert calls[0]["runner"].start_calls == 1
            res = results[0]
            assert report["ok"] is True and res["status"] == "ok", res
            assert "完成 1/1 次营业" in res["actual"] and "领奖 0/0 次（预算 0 次）" in res["actual"], res["actual"]

            # --- Explicit 0 sessions: skip, never touch the game/backend.
            calls = []
            report, results, ctx = _run_daily(_plan({"runs": 0, "claims": 3}),
                                               _backend(calls), game=False)
            res = results[0]
            assert report["ok"] is True and res["status"] == "skip" and not calls, res
            assert "0 次营业" in res["actual"] and ctx.launched == 0, res
            assert res["expected"].startswith("咖啡工坊 0 次营业"), res["expected"]

            # --- Dry run reports the planned real session count without executing.
            calls = []
            report, results, _ = _run_daily(_plan({"runs": 6, "claims": 6}),
                                             _backend(calls), dry=True)
            res = results[0]
            assert report["ok"] is True and res["status"] == "planned" and not calls, res
            assert "计划 6 次营业" in res["actual"] and "领奖预算 6 次" in res["actual"], res["actual"]

            # --- A failed in-game session stops the loop; report stays fail with real counts.
            calls = []
            report, results, _ = _run_daily(_plan({"runs": 6, "claims": 6}),
                                             _backend(calls, outcomes=[True, False]))
            assert calls[0]["runner"].start_calls == 2
            res = results[0]
            assert report["ok"] is False and res["status"] == "fail", res
            assert "stop=run_failed" in res["actual"] and "完成 2/6 次营业" in res["actual"], res["actual"]
            assert "领奖 1/6 次（预算 6 次）" in res["actual"], res["actual"]
            md, data = _read_report(report)
            assert data["ok"] is False and data["results"][0]["status"] == "fail", data
            assert "| 咖啡工坊 | fail |" in md and "完成 2/6 次营业" in md, md

            # --- Six sessions completed but only one claim succeeded: stop=done is
            # NOT enough; this must remain a mismatch, not be softened to success.
            calls = []
            report, results, _ = _run_daily(_plan({"runs": 6, "claims": 6}),
                                             _backend(calls, claim_cap=1))
            assert calls[0]["runner"].start_calls == 6
            assert len(calls[0]["runner"].rounds) == 6
            res = results[0]
            assert report["ok"] is False and res["status"] == "mismatch", res
            assert "stop=done" in res["actual"] and "完成 6/6 次营业" in res["actual"], res["actual"]
            assert "领奖 1/6 次（预算 6 次）" in res["actual"], res["actual"]
            assert res["detail"].startswith("预期：完成 6 次咖啡工坊营业"), res["detail"]
            md, data = _read_report(report)
            assert data["ok"] is False and data["results"][0]["status"] == "mismatch", data
            assert "| 咖啡工坊 | mismatch |" in md and "领奖 1/6 次" in md, md
        finally:
            runner_mod.ROOT = old_root
    print("PASS config->normalize->DailyRunner->CoffeeRunner loop->Markdown/JSON report")


# ---------------------------------------------------------------- native Qt UI
def test_qt_daily_coffee_widgets_save_restore_and_migrate():
    # Legacy production config: claims=6 without runs.
    _write_raw({"daily": {"launch": False, "auto": True,
                          "auto_sub": {"stamina": False, "vine": False, "coffee": True},
                          "gift": False, "reward": False, "hotel": False, "end": False,
                          "coffee": {"claims": 6}}})
    w = MainWindow()
    _stop_timers(w)
    try:
        assert isinstance(w.sp_coffee_runs, NumericDropdown)
        assert isinstance(w.sp_coffee_claims, NumericDropdown)
        assert (w.sp_coffee_runs.minimum(), w.sp_coffee_runs.maximum()) == (0, 10)
        assert (w.sp_coffee_claims.minimum(), w.sp_coffee_claims.maximum()) == (0, 10)
        assert w.sp_coffee_runs.value() == 6 and w.sp_coffee_claims.value() == 6
        assert w.sp_coffee_runs.suffix() == " 次" and w.sp_coffee_claims.suffix() == " 次"
        page = w.stack.widget(1)
        labels = [lb.text() for lb in page.findChildren(QLabel)]
        assert "营业次数" in labels and "领奖预算" in labels, labels
        assert "日常营业局数" in w.sp_coffee_runs.toolTip() and "领奖" in w.sp_coffee_claims.toolTip()
        plan = w._collect_daily_plan()
        assert plan["coffee"] == {"runs": 6, "claims": 6}, plan["coffee"]
        assert runner_mod.enabled_items(plan) == ["auto.coffee"]
        assert "完成 6 次咖啡工坊营业" in runner_mod.expected_text("auto.coffee", plan)

        # Real widget edits persist both numbers as the canonical explicit shape.
        w.sp_coffee_runs.setValue(7)
        w.sp_coffee_claims.setValue(2)
        saved = config.load()
        assert saved["daily"]["coffee"] == {"runs": 7, "claims": 2}, saved["daily"]["coffee"]
        assert saved["daily"]["auto_sub"]["coffee"] is True
    finally:
        w.close()

    # A fresh window restores the persisted independent runs/claims (no migration back).
    w2 = MainWindow()
    _stop_timers(w2)
    try:
        assert w2.sp_coffee_runs.value() == 7 and w2.sp_coffee_claims.value() == 2
        assert w2._collect_daily_plan()["coffee"] == {"runs": 7, "claims": 2}
    finally:
        w2.close()

    # Explicit canonical values are honoured: runs=1 with budget 6 is NOT bumped to 6 runs.
    _write_raw({"daily": {"launch": False, "auto": True,
                          "auto_sub": {"stamina": False, "vine": False, "coffee": True},
                          "gift": False, "reward": False, "hotel": False, "end": False,
                          "coffee": {"runs": 1, "claims": 6}}})
    w3 = MainWindow()
    _stop_timers(w3)
    try:
        assert w3.sp_coffee_runs.value() == 1 and w3.sp_coffee_claims.value() == 6
        assert w3._collect_daily_plan()["coffee"] == {"runs": 1, "claims": 6}
    finally:
        w3.close()

    # Legacy claims=0 keeps its old "one session, claim nothing" meaning in the UI too.
    _write_raw({"daily": {"launch": False, "auto": True,
                          "auto_sub": {"stamina": False, "vine": False, "coffee": True},
                          "gift": False, "reward": False, "hotel": False, "end": False,
                          "coffee": {"claims": 0}}})
    w4 = MainWindow()
    _stop_timers(w4)
    try:
        assert w4.sp_coffee_runs.value() == 1 and w4.sp_coffee_claims.value() == 0
        assert w4._collect_daily_plan()["coffee"] == {"runs": 1, "claims": 0}
    finally:
        w4.close()
    print("PASS Qt daily coffee widgets: input, canonical save, restore, legacy migration")


def main():
    test_config_and_web_plan_migration()
    test_independent_coffee_semantics_unchanged()
    test_end_to_end_config_normalize_runner_report()
    test_qt_daily_coffee_widgets_save_restore_and_migrate()
    APP.quit()
    print("test_daily_coffee_runs_offline OK")


if __name__ == "__main__":
    main()
