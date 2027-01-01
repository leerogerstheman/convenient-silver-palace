# -*- coding: utf-8 -*-
"""Offline regression for the 2027-01-01 stage_locked incident.

Installed config evidence: stage="六阶" was explicit while mode="auto60" was
only the run-count rule. This pins that separation and the safety/reporting
behaviour, with synthetic frames and an isolated config only: no live input,
no real config and no real stamina.

Run: python -X utf8 tools/test_stage_mode_independence_20270101_offline.py
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SP_GUI_TEST", "1")
os.environ.setdefault("SP_NO_HOTKEY", "1")

from unittest import mock  # noqa: E402

import numpy as np  # noqa: E402
from sc import config, i18n  # noqa: E402
from tasks import hub, runner as daily_runner, stamina_plan as sp, training  # noqa: E402


def _entry(stage="六阶", mode="auto60", **kw):
    out = {"enabled": True, "category": "潜质探索", "kind": "凝结实验",
           "stage": stage, "cost": 60, "mode": mode, "runs": 1}
    out.update(kw)
    return out


def _plan_cfg(stage="六阶", mode="auto60"):
    return {"stamina_plan": {"version": 1, "entries": [_entry(stage, mode)],
                             "reserve": 0, "on_short": "skip", "on_fail": "skip"}}


def test_stage_and_run_mode_are_independent():
    p = sp.plan_from_config(_plan_cfg())
    e = p["entries"][0]
    assert (e["stage"], e["mode"]) == ("六阶", "auto60"), e
    alloc = sp.allocate(p, 179)
    assert (alloc["planned_runs"], alloc["planned_cost"], alloc["planned_budget"]) == (2, 120, 120), alloc

    for label in ("auto", "自动", "最高", "自动（最高已解锁）", sp.AUTO_STAGE_LABEL):
        for mode in ("fixed", "auto", "auto60"):
            q = sp.normalize_entry({"stage": label, "mode": mode, "runs": 3, "cost": 60})
            assert (q["stage"], q["mode"]) == ("auto", mode), (label, mode, q)

    auto_cfg = _plan_cfg(stage="auto")
    assert sp.allocate(sp.plan_from_config(auto_cfg), 179)["planned_runs"] == 2
    expected_locked = daily_runner.stamina_expected(_plan_cfg("六阶"))
    assert "阶位=六阶；次数模式=自动最高" in expected_locked, expected_locked
    assert "只决定轮数，不改变阶位" in expected_locked, expected_locked
    expected_auto = daily_runner.stamina_expected(auto_cfg)
    assert f"阶位={sp.AUTO_STAGE_LABEL}；次数模式=自动最高" in expected_auto, expected_auto
    assert "·auto " not in expected_auto and "阶位=auto" not in expected_auto, expected_auto
    print("PASS config/allocator/expected keep stage and run-count mode independent")


def _frame(unlocked_count):
    frame = np.zeros((870, 1538, 3), np.uint8)
    for y0, y1 in training.STAGE_ROWS[:unlocked_count]:
        frame[y0:y1, 20:245] = 190
    return frame


class _StageLive:
    """No OS input: records every click/press and serves one synthetic frame."""

    def __init__(self, frame, text_value=""):
        self._frame = frame
        self._text = text_value
        self.clicks = []
        self.text_clicks = []
        self.presses = []

    def frame(self):
        return self._frame

    def text(self):
        return self._text

    def texts(self):
        return [(self._text, 1.0, (0, 0, 1, 1))]

    def click(self, x, y, button="left", settle=0.0):
        self.clicks.append((x, y, button))

    def click_text(self, word, region=None, button="left"):
        self.text_clicks.append(word)
        return True

    def press(self, key, delay=0.05):
        self.presses.append(key)


def test_locked_sixth_blocks_without_click_and_auto_picks_fourth():
    frame = _frame(4)  # synthetic panel shape: rows I-IV bright, V/VI dark
    assert training.detect_unlocked_stages(frame) == ["一阶", "二阶", "三阶", "四阶"]
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        logs = []
        live = _StageLive(frame)
        tr = training.Trainer(live, log=lambda m: logs.append(str(m)))
        got = tr._enter_from_panel("进入历练 | 精力 179/240", "凝结实验", "六阶", cost=60)
        assert got == "stage_locked", got
        assert live.clicks == [] and live.text_clicks == [], (live.clicks, live.text_clicks)
        assert live.presses == ["esc"], live.presses
        assert tr.last_stage_error == {"code": "stage_locked", "requested": "六阶",
                                       "unlocked": ["一阶", "二阶", "三阶", "四阶"]}
        assert any("所选「六阶」在面板里是上锁的" in x for x in logs), logs
        assert any("未点选任何阶位、未进入战斗、未领奖" in x for x in logs), logs
        assert any("次数模式只决定轮数，不会改阶位" in x for x in logs), logs
        assert any("可能是鼠标滚轮滑过界面下拉框时误改了选项" in x for x in logs), logs

        # auto stage resolves to IV via the existing detector and clicks only that
        # unlocked row's fixed coordinate; auto60 has no say in stage selection.
        live2 = _StageLive(frame, "凝结实验·四阶 | 进入历练")
        tr2 = training.Trainer(live2, log=lambda m: None)
        chosen, err = tr2.choose_stage("凝结实验", "auto")
        assert (chosen, err) == ("四阶", ""), (chosen, err)
        assert live2.clicks == [(140, 312, "left")], live2.clicks
        assert live2.presses == []
    finally:
        training.time.sleep = real_sleep
    print("PASS sixth locked -> absent clicks + ESC only; automatic stage -> detected highest IV")


class _Ctx:
    def __init__(self):
        self.game = object()

    def get_game(self):
        return self.game


def test_runner_reports_actionable_preflight_not_energy_mismatch():
    plan = _plan_cfg()
    plan.update({"launch": False, "auto": True,
                 "auto_sub": {"mail": False, "stamina": True, "vine": False, "coffee": False},
                 "gift": False, "reward": False, "hotel": False, "end": False})
    fake = {
        "results": ["stage_locked"], "stamina_before": 179, "elapsed": 75.0,
        "cost": 60, "planned_runs": 2, "planned_cost": 120, "planned_budget": 120,
        "runs_done": 0, "claims": 0, "claimed_costs": [], "claimed_cost_evidence": [],
        "stop_reason": "", "reserve": 0, "on_short": "skip", "on_fail": "skip",
        "entries": [{
            "index": 0, "category": "潜质探索", "kind": "凝结实验", "stage": "六阶",
            "mode": "auto60", "cost": 60, "budget_cost": 60, "runs_requested": 1,
            "planned": 2, "done": 0, "claimed": 0, "cost_settled": 0,
            "status": "failed", "reason": "stage_locked",
            "reason_detail": {"code": "stage_locked", "requested": "六阶",
                              "unlocked": ["一阶", "二阶", "三阶", "四阶"]},
        }],
    }
    calls = []

    def fake_run_training(*args, **kwargs):
        calls.append((args, kwargs))
        return copy.deepcopy(fake)

    events = []
    r = daily_runner.DailyRunner(_Ctx(), plan, log=lambda *a, **k: None, emit=events.append)
    r._ensure_world = lambda *a, **k: True
    with mock.patch.dict(os.environ, {"CSP_NO_TASK_LOG": "1"}), \
         mock.patch("sc.live.Live", lambda *a, **k: object()), \
         mock.patch.object(hub, "read_stamina", return_value=179), \
         mock.patch.object(training, "run_training", fake_run_training):
        r._run_stamina()
    assert len(calls) == 1 and calls[0][1]["stage"] == "六阶", calls
    assert len(r.results) == 1
    res = r.results[0]
    assert (res["id"], res["status"]) == ("auto.stamina", "warn"), res
    a = res["actual"]
    assert a.startswith("未执行：") and "所选阶位「六阶」未解锁" in a, a
    assert "已解锁阶位：一阶、二阶、三阶、四阶" in a, a
    assert "未进入战斗、未领奖、未消耗精力" in a, a
    assert sp.AUTO_STAGE_LABEL in a and "只决定轮数，不会更改阶位" in a, a
    assert "可能是鼠标滚轮滑过界面下拉框时误改了选项" in a and "鼠标滚轮" in a, a
    assert "分类、副本、次数模式、轮数和领奖档" in a, a
    # Preflight is not a failed 2-round spend: no misleading energy reconciliation.
    assert "实测精力" not in a and "预期消耗" not in a and "相差 120" not in a, a
    assert "stage_locked" not in a and "stage_locked" in res["detail"], res
    assert events and events[-1]["actual"] == a
    print("PASS DailyRunner explains locked stage, zero spend, and the exact setting to change")


def _stop_timers(w):
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()


def test_native_ui_saves_display_and_restarts_with_explicit_six():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    old_path, old_lang = config.PATH, i18n.current()
    with tempfile.TemporaryDirectory(prefix="csp_stage_mode_") as td:
        try:
            config.PATH = os.path.join(td, "config.json")
            i18n.set_language("zh")
            from gui import qt_app
            w = qt_app.MainWindow()
            _stop_timers(w)
            try:
                # Choose stage auto; count mode auto60 stays a separate field.
                w.tr_mode.setCurrentIndex(w.tr_mode.findData("auto60"))
                w.tr_stage.setCurrentIndex(w.tr_stage.findData("auto"))
                e = w._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["stage"], e["mode"]) == ("auto", "auto60"), e
                disk = config.load()["daily"]["stamina_plan"]["entries"][0]
                assert (disk["stage"], disk["mode"]) == ("auto", "auto60"), disk
                assert w.tr_stage.currentData() == "auto"
                assert w.tr_stage.currentText() == sp.AUTO_STAGE_LABEL
                assert w.tr_mode.currentText() == "自动最高次数（60精力/轮，不改阶位）"
                assert w.tr_table.item(0, 5).text() == "自动最高次数(60/轮)"
                assert "次数模式，不改阶位" in w.tr_plan_summary.text()
                assert "不会把阶位改成最高" in w.tr_stage_mode_hint.text()

                # Explicitly pick VI while keeping auto60. Only stage changes.
                w.tr_stage.setCurrentIndex(w.tr_stage.findData("六阶"))
                e = w._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["stage"], e["mode"]) == ("六阶", "auto60"), e
                disk = config.load()["daily"]["stamina_plan"]["entries"][0]
                assert (disk["stage"], disk["mode"]) == ("六阶", "auto60"), disk
                assert w.tr_mode.currentData() == "auto60"
                # The old ambiguous display is now split: VI in stage, count-only in mode.
                assert w.tr_table.item(0, 3).text() == "六阶"
                assert w.tr_table.item(0, 5).text() == "自动最高次数(60/轮)"
            finally:
                w.close()

            # Reopen from disk: neither field is remapped on load.
            w2 = qt_app.MainWindow()
            _stop_timers(w2)
            try:
                assert w2.tr_stage.currentData() == "六阶"
                assert w2.tr_mode.currentData() == "auto60"
                e = w2._collect_daily_plan()["stamina_plan"]["entries"][0]
                assert (e["stage"], e["mode"]) == ("六阶", "auto60"), e
            finally:
                w2.close()

            # English mode translates every renamed control and the new hint.
            i18n.set_language("en")
            qt_app.i18n.set_language("en")
            w3 = qt_app.MainWindow()
            _stop_timers(w3)
            try:
                assert w3.tr_stage.currentData() == "六阶", "isolated disk keeps explicit stage"
                assert w3.tr_mode.currentText() == "Auto-max runs (60 stamina/run; stage unchanged)"
                for text in (w3.tr_stage.currentText(), w3.tr_stage.toolTip(),
                             w3.tr_mode.currentText(), w3.tr_mode.toolTip(),
                             w3.tr_runs.toolTip(), w3.tr_stage_mode_hint.text(),
                             w3.tr_table.item(0, 5).text(), w3.tr_plan_summary.text()):
                    assert text and not any("\u4e00" <= c <= "\u9fff" for c in text), text
                assert "stage unchanged" in w3.tr_plan_summary.text(), w3.tr_plan_summary.text()
            finally:
                w3.close()
        finally:
            config.PATH = old_path
            i18n.set_language(old_lang)
            try:
                qt_app.i18n.set_language(old_lang)
            except Exception:
                pass
    app.quit()
    print("PASS native UI auto stays auto; explicit VI persists/restarts separately from auto60; EN complete")


def main():
    i18n.set_language("zh")
    test_stage_and_run_mode_are_independent()
    test_locked_sixth_blocks_without_click_and_auto_picks_fourth()
    test_runner_reports_actionable_preflight_not_energy_mismatch()
    test_native_ui_saves_display_and_restarts_with_explicit_six()
    print("test_stage_mode_independence_20270101_offline OK")


if __name__ == "__main__":
    main()
