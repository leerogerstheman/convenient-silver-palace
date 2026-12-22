"""Offscreen user-flow tests for the Qt assistant.

Drives real widgets (clicks, checkbox toggles, combos, line edits) and verifies
that the exact user selection is what gets dispatched.  Game/OCR backends are
replaced with recorders; no game input, network or user config is touched.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import time
import types
from contextlib import ExitStack
from datetime import datetime, timedelta
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
from PySide6.QtCore import QTime  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from sc import config, i18n  # noqa: E402

TMP = tempfile.TemporaryDirectory(prefix="csp_ui_actions_")
TMPDIR = TMP.name
config.PATH = os.path.join(TMPDIR, "config.json")

import sc.actions  # noqa: E402
import sc.live  # noqa: E402
import sc.macro  # noqa: E402
import sc.screens  # noqa: E402
import sc.uikit  # noqa: E402
import tasks.autofight  # noqa: E402
import tasks.coffee  # noqa: E402
import tasks.combat  # noqa: E402
import tasks.daily  # noqa: E402
import tasks.gacha  # noqa: E402
import tasks.gather  # noqa: E402
import tasks.gather_route  # noqa: E402
import tasks.game_settings  # noqa: E402
import tasks.launch  # noqa: E402
import tasks.roaming  # noqa: E402
import tasks.teleport  # noqa: E402
import tasks.todo  # noqa: E402
import tasks.training  # noqa: E402
import tasks.vine  # noqa: E402

from gui import qt_app  # noqa: E402
from gui.qt_app import MainWindow  # noqa: E402

APP = QApplication.instance() or QApplication([])
DEFAULT_STEPS = {"mail", "signin", "fourteen", "gift", "store", "roaming", "estate", "detective"}
ROUTE = "mistletoe_bridgehead"


class FakeGame:
    alive = True

    def __init__(self):
        self.saved = []

    def client(self):
        return (0, 0, 1538, 870)

    def frame(self, focus=False):
        return np.zeros((870, 1538, 3), dtype=np.uint8)

    def save(self, name, *a, **k):
        self.saved.append(name)
        return "shots/" + name

    def is_foreground(self):
        return True

    def focus(self):
        return True


def _reset_config():
    if os.path.exists(config.PATH):
        os.remove(config.PATH)
    cfg = config.load()
    config.save(cfg)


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
            fn()
        finally:
            w._last_run = time.strftime("%H:%M:%S")
            w.bridge.busy.emit(False)
    w.run_bg = rb


def new_window():
    _reset_config()
    w = MainWindow()
    _stop_timers(w)
    w.game = FakeGame()
    _sync_run_bg(w)
    return w


def _admin_stack(stack):
    stack.enter_context(mock.patch.object(qt_app, "is_admin", return_value=True))


def _btn_text(buttons, text):
    assert text in buttons, f"missing button {text!r}; have {sorted(buttons)}"
    return buttons[text]


def _click_button_in(widget, text):
    for b in widget.findChildren(QPushButton):
        if b.text() == text:
            b.click()
            return b
    raise AssertionError(f"button not found: {text!r}")


def _button_map(widget):
    return {b.text(): b for b in widget.findChildren(QPushButton)}


# ---------------------------------------------------------------- daily page
def test_daily_selection_and_execution():
    w = new_window()
    with ExitStack() as stack:
        _admin_stack(stack)
        assert len(w.step_boxes) == 11, w.step_boxes.keys()
        checked = {k for k, b in w.step_boxes.items() if b.isChecked()}
        assert checked == DEFAULT_STEPS, checked
        assert "8 个日常步骤" in w.lbl_plan_summary.text(), w.lbl_plan_summary.text()
        assert "0 条采集路线" in w.lbl_plan_summary.text()
        assert w.btn_routes_run.isEnabled() and ROUTE in w.route_boxes
        assert not w.route_boxes[ROUTE].isChecked()

        # 全选 / 清空 only touch steps and persist.
        w.btn_steps_all.click()
        assert all(b.isChecked() for b in w.step_boxes.values())
        assert "11 个日常步骤" in w.lbl_plan_summary.text()
        assert config.load()["steps"]["gacha"] is True
        w.btn_steps_none.click()
        assert not any(b.isChecked() for b in w.step_boxes.values())
        assert "尚未勾选" in w.lbl_plan_summary.text()
        assert config.load()["steps"]["mail"] is False

        # Tick two arbitrary steps + the route through real widget clicks.
        w.step_boxes["mail"].click()
        w.step_boxes["detective"].click()
        w.route_boxes[ROUTE].click()
        assert w._selected_steps() == {"mail", "detective"}
        assert w._selected_routes() == [ROUTE]
        assert "2 个日常步骤" in w.lbl_plan_summary.text()
        assert "1 条采集路线" in w.lbl_plan_summary.text()
        cfg_now = config.load()
        assert cfg_now["steps"]["mail"] and cfg_now["steps"]["detective"]
        assert cfg_now["routes"][ROUTE] is True

        daily_calls, route_calls = [], []

        def fake_daily(g, dry=False, enabled=None):
            daily_calls.append({"g": g, "dry": dry, "enabled": set(enabled or set())})

        def fake_routes(g, route_ids=None, dry=False, log=None, **kw):
            route_calls.append({"g": g, "ids": list(route_ids or []), "dry": dry})
            return {"ok": True, "routes": [{"ok": True}], "collected": 0, "elapsed": 0.1}

        stack.enter_context(mock.patch.object(tasks.daily, "run_daily", fake_daily))
        stack.enter_context(mock.patch.object(tasks.gather_route, "run_routes", fake_routes))

        # 开始每日: checked steps then checked routes.
        w.btn_run.click()
        assert len(daily_calls) == 1 and len(route_calls) == 1
        assert daily_calls[0]["enabled"] == {"mail", "detective"} and daily_calls[0]["dry"] is False
        assert daily_calls[0]["g"] is w.game
        assert route_calls[0]["ids"] == [ROUTE] and route_calls[0]["dry"] is False

        # 干跑: same selection, dry=True for both.
        daily_calls.clear(); route_calls.clear()
        w.btn_dry.click()
        assert len(daily_calls) == 1 and daily_calls[0]["dry"] is True
        assert len(route_calls) == 1 and route_calls[0]["dry"] is True

        # 只运行选中的采集路线: only route, no daily.
        daily_calls.clear(); route_calls.clear()
        w.btn_routes_run.click()
        assert not daily_calls and len(route_calls) == 1
        assert route_calls[0]["ids"] == [ROUTE] and route_calls[0]["dry"] is False

        # Route-only selection in 开始每日 must not run the default daily plan.
        w.btn_steps_none.click()
        daily_calls.clear(); route_calls.clear()
        w.btn_run.click()
        assert not daily_calls and len(route_calls) == 1 and route_calls[0]["ids"] == [ROUTE]

        # Nothing selected: no backend calls, warning shown.
        w.route_boxes[ROUTE].click()
        daily_calls.clear(); route_calls.clear()
        w.btn_run.click()
        w.btn_dry.click()
        w.btn_routes_run.click()
        assert not daily_calls and not route_calls
        assert "没有勾选" in w.console.toPlainText()
        assert "没有勾选任何采集路线" in w.console.toPlainText()

        # 只冲 100 is independent of checkboxes.
        fast2 = []
        stack.enter_context(mock.patch.object(
            tasks.roaming, "run_roaming_fast100",
            lambda g, log=None, target=100, allow_spend=True: (fast2.append(dict(g=g, target=target, allow=allow_spend)) or
                                                               {"points_before": 0, "points_after": 100, "target_met": True,
                                                                "rounds": 1, "claimed": 1, "elapsed": 1.0})))
        w.btn_fast100.click()
        assert len(fast2) == 1 and fast2[0]["target"] == 100 and fast2[0]["allow"] is True
        assert not daily_calls and not route_calls

        # Gift preference controls persist.
        w.cb_gift_mode.setCurrentIndex(w.cb_gift_mode.findData("prefer"))
        w.ed_gift_pref.setText("永生花束")
        w.ed_gift_pref.editingFinished.emit()
        gp = config.load()["gift_pref"]
        assert gp["mode"] == "prefer" and gp["preferred"] == "永生花束", gp

        # Schedule fires once per matching minute.
        w.do_daily = mock.MagicMock()
        now = time.localtime()
        w.chk_sched.click()
        w.time_edit.setTime(QTime(now.tm_hour, now.tm_min))
        sched = config.load()["schedule"]
        assert sched["enabled"] is True and sched["time"] == time.strftime("%H:%M")
        w._last_sched = ""
        w.tick_schedule()
        w.tick_schedule()
        assert w.do_daily.call_count == 1
        w.chk_sched.click()
        assert config.load()["schedule"]["enabled"] is False
        w.tick_schedule()
        assert w.do_daily.call_count == 1

        # Persistence across a fresh window: checked step + checked route stay.
        w.btn_steps_all.click()
        for k in list(w.step_boxes):
            if k not in ("signin", "estate"):
                w.step_boxes[k].click()
        w.route_boxes[ROUTE].click()
        w2 = MainWindow(); _stop_timers(w2)
        try:
            assert w2._selected_steps() == {"signin", "estate"}, w2._selected_steps()
            assert w2._selected_routes() == [ROUTE], w2._selected_routes()
        finally:
            w2.close()
    w.close()
    print("PASS daily selection/dispatch/persistence")


# ---------------------------------------------------------------- task page
def test_task_page_actions():
    w = new_window()
    with ExitStack() as stack:
        _admin_stack(stack)
        w.goto(2)
        # Every category has its own dungeon list; selection carries through.
        for i, cat in enumerate(tasks.training.CATEGORIES):
            w.tr_category.setCurrentIndex(i)
            expected = list(tasks.training.DUNGEONS[cat])
            got = [w.tr_kind.itemData(j) for j in range(w.tr_kind.count())]
            assert got == expected, (cat, got, expected)
            assert w.tr_kind.currentData() == expected[0], (cat, w.tr_kind.currentData())
        assert w.tr_stage.itemData(0) == "一阶"
        assert "auto" in [w.tr_stage.itemData(j) for j in range(w.tr_stage.count())]

        training_calls = []
        def fake_training(g, kind="实战锻炼", stage="一阶", runs=1, cost=30, category=None,
                          log=None, ensure_settings=False):
            training_calls.append({"g": g, "kind": kind, "stage": stage, "runs": runs,
                                   "cost": cost, "category": category, "log": bool(log),
                                   "ensure_settings": bool(ensure_settings)})
            return {"results": ["finished"], "mode": {"ok": True, "summary": "简化模式已开启"}}
        stack.enter_context(mock.patch.object(tasks.training, "run_training", fake_training))

        # Default selections from the widgets.
        w.tr_category.setCurrentIndex(w.tr_category.findData("日常筹备"))
        w.tr_kind.setCurrentIndex(w.tr_kind.findData("实战锻炼"))
        w.tr_stage.setCurrentIndex(w.tr_stage.findData("一阶"))
        w.tr_runs.setValue(1)
        w.tr_reward.setCurrentIndex(w.tr_reward.findData(30))
        w.btn_training.click()
        assert training_calls and training_calls[-1]["kind"] == "实战锻炼"
        assert training_calls[-1]["category"] == "日常筹备"
        assert training_calls[-1]["stage"] == "一阶" and training_calls[-1]["runs"] == 1 and training_calls[-1]["cost"] == 30
        assert training_calls[-1]["ensure_settings"] is False, training_calls[-1]
        assert hasattr(w, "cb_train_auto_settings") and w.cb_train_auto_settings.isChecked() is False
        w.cb_train_auto_settings.setChecked(True)
        w.btn_training.click()
        assert training_calls[-1]["ensure_settings"] is True, training_calls[-1]
        w.cb_train_auto_settings.setChecked(False)

        # Change every control: category → its dungeon, stage, runs, double reward.
        w.tr_category.setCurrentIndex(w.tr_category.findData("潜质探索"))
        w.tr_kind.setCurrentIndex(w.tr_kind.findData("燃烧实验"))
        w.tr_stage.setCurrentIndex(w.tr_stage.findData("二阶"))
        w.tr_runs.setValue(2)
        w.tr_reward.setCurrentIndex(w.tr_reward.findData(60))
        w.btn_training.click()
        c = training_calls[-1]
        assert (c["kind"], c["category"], c["stage"], c["runs"], c["cost"]) == (
            "燃烧实验", "潜质探索", "二阶", 2, 60), c

        # Read-only to-do board populates the table and countdown label.
        def fake_read(g, log=None):
            return {"countdown": "12小时34分",
                    "tasks": [{"name": "领取1次房产证券", "cur": 1, "total": 1,
                               "reward": "+30", "state": "领取"},
                              {"name": "完成1次送礼", "cur": 0, "total": 1,
                               "reward": "+20", "state": "前往"}]}
        todo_calls = []
        stack.enter_context(mock.patch.object(tasks.todo, "read_roaming",
                                              lambda g, log=None: (todo_calls.append(g), fake_read(g))[1]))
        w.btn_todo.click()
        assert len(todo_calls) == 1
        assert w.todo_table.rowCount() == 2
        assert w.todo_table.item(0, 0).text() == "领取1次房产证券"
        assert w.todo_table.item(0, 1).text() == "1/1"
        assert w.todo_table.item(1, 3).text() == "前往"
        assert "12小时34分" in w.lbl_todo.text()

        single = []
        stack.enter_context(mock.patch.object(tasks.daily, "run_single",
                                              lambda g, key: single.append((g, key))))
        w.btn_estate_now.click()
        w.btn_detective_now.click()
        assert [k for _, k in single] == ["estate", "detective"], single

        sim_calls = []
        stack.enter_context(mock.patch.object(sc.live, "Live", lambda *a, **k: object()))
        def fake_simple(L, enable=True, log=None, force=False):
            sim_calls.append((enable, force))
            return {"ok": True, "summary": "简化模式已开启"}
        stack.enter_context(mock.patch.object(tasks.game_settings, "ensure_simple_mode", fake_simple))
        w.btn_combat_check.click()
        assert sim_calls == [(True, True)]
        assert "简化模式已开启" in w.lbl_combat_mode.text()
    w.close()
    print("PASS task page selectors and one-off actions")


# ---------------------------------------------------------------- tools page
def test_tools_page_buttons():
    w = new_window()
    tools_page = w.stack.widget(4)
    with ExitStack() as stack:
        _admin_stack(stack)
        stack.enter_context(mock.patch.object(w, "ensure_game", lambda: w.game))
        buttons = _button_map(tools_page)
        required = ["启动游戏", "回世界", "自动战斗", "抽卡记录", "自动采集3个（实验）",
                    "历练刷精力", "探索截图", "战斗探测", "观战采样", "录制路线", "回放路线",
                    "回主菜单", "截图", "OCR 识别", "打开日志目录"]
        missing = [n for n in required if n not in buttons]
        assert not missing, f"missing tool buttons: {missing}"

        # 启动游戏 → scheduled task query/run
        sub_calls = []
        def fake_run(args, **kw):
            sub_calls.append(list(args))
            return subprocess.CompletedProcess(args, 0, "OK", "")
        stack.enter_context(mock.patch.object(subprocess, "run", fake_run))
        buttons["启动游戏"].click()
        assert len(sub_calls) == 2 and "schtasks" in sub_calls[0] and sub_calls[0][1] == "/Query"
        assert sub_calls[1][1] == "/Run"

        # 回世界 → UiKit.ensure_world
        ui_called = []
        class FakeUiKit:
            def __init__(self, *a, **k): pass
            def ensure_world(self):
                ui_called.append(True); return True
        stack.enter_context(mock.patch.object(sc.uikit, "UiKit", FakeUiKit))
        buttons["回世界"].click()
        assert ui_called == [True]

        # 自动战斗 (simple + classic)
        af_calls = []
        class FakeAF:
            def __init__(self, g, log=None, simple_mode=True, **kw):
                self.simple = simple_mode
            def run_simple(self, sec):
                af_calls.append(("simple", sec)); return "finished"
            def run(self, sec):
                af_calls.append(("classic", sec)); return "finished"
        stack.enter_context(mock.patch.object(tasks.autofight, "AutoFight", FakeAF))
        w.cb_combat_mode.setCurrentIndex(w.cb_combat_mode.findData(True))
        buttons["自动战斗"].click()
        w.cb_combat_mode.setCurrentIndex(w.cb_combat_mode.findData(False))
        buttons["自动战斗"].click()
        assert [x[0] for x in af_calls] == ["simple", "classic"], af_calls

        # 抽卡记录 (also checks that the GUI log adapter accepts the multiple
        # positional log parts used by GachaScraper; live bug 2026-12-22)
        ran_gacha = []
        def fake_run_gacha(g=None, log=None):
            ran_gacha.append(g)
            log("gacha", "part", 3)   # GachaScraper calls log with several args
            return 0, {"records": [], "updated": ""}
        stack.enter_context(mock.patch.object(tasks.gacha, "run_gacha", fake_run_gacha))
        stack.enter_context(mock.patch.object(tasks.gacha, "format_report", lambda h: "报告 OK"))
        buttons["抽卡记录"].click()
        assert ran_gacha == [w.game]
        assert "gacha part 3" in w.console.toPlainText(), w.console.toPlainText()[-200:]
        # Actions.log (used by GachaScraper in the Daily step) also accepts
        # multiple fragments without raising TypeError.
        dummy_a = object.__new__(sc.actions.Actions)
        dummy_a.verbose = False
        dummy_a.log("actions", "multi", 4)

        # 自动采集3个（实验）
        gather_calls = []
        stack.enter_context(mock.patch.object(
            tasks.gather, "run_gather",
            lambda **kw: (gather_calls.append(kw) or {"ok": True, "collected": 0, "need": 3,
                                                      "picked": [], "attempted": [], "elapsed": 0.1})))
        buttons["自动采集3个（实验）"].click()
        assert len(gather_calls) == 1
        assert gather_calls[0]["need"] == 3 and gather_calls[0]["teleport"] is True
        assert gather_calls[0]["g"] is w.game

        # 历练刷精力
        tr_calls = []
        stack.enter_context(mock.patch.object(
            tasks.training, "run_training",
            lambda g=None, **kw: (tr_calls.append(dict(g=g, **kw)) or {"results": ["finished"]})))
        buttons["历练刷精力"].click()
        assert len(tr_calls) == 1 and tr_calls[0]["kind"] == "实战锻炼" and tr_calls[0]["cost"] == 30, tr_calls

        # 探索截图 / 战斗探测 / 观战采样
        ex_calls, pr_calls, wc_calls = [], [], []
        stack.enter_context(mock.patch.object(tasks.daily, "run_explore", lambda g: ex_calls.append(g)))
        stack.enter_context(mock.patch.object(tasks.daily, "run_combat_probe", lambda g: pr_calls.append(g)))
        stack.enter_context(mock.patch.object(tasks.combat, "watch_combat",
                                              lambda g, sec: wc_calls.append((g, sec))))
        buttons["探索截图"].click(); buttons["战斗探测"].click(); buttons["观战采样"].click()
        assert ex_calls == [w.game] and pr_calls == [w.game] and wc_calls == [(w.game, 60)]

        # 录制路线 / 回放路线
        rec_calls, play_calls = [], []
        class FakeRecorder:
            def record(self, duration=900): rec_calls.append(("record", duration))
            def save(self): rec_calls.append(("save",)); return "records/r.json"
        stack.enter_context(mock.patch.object(sc.macro, "Recorder", FakeRecorder))
        buttons["录制路线"].click()
        assert rec_calls == [("record", 900), ("save",)], rec_calls
        stack.enter_context(mock.patch.object(sc.macro, "latest", lambda: "records/r.json"))
        sentinel = object()
        stack.enter_context(mock.patch.object(sc.macro, "load", lambda p: sentinel))
        stack.enter_context(mock.patch.object(sc.macro, "play", lambda p: play_calls.append(p)))
        buttons["回放路线"].click()
        assert play_calls == [sentinel]

        # 回主菜单
        menu_calls = []
        class FakeActions:
            def __init__(self, g): self.g = g
            def texts(self): return [types.SimpleNamespace(score=0.99, text="识别行", box=(1, 2, 3, 4))]
        stack.enter_context(mock.patch.object(sc.actions, "Actions", FakeActions))
        stack.enter_context(mock.patch.object(tasks.daily, "ensure_menu",
                                              lambda a: menu_calls.append(a) or True))
        buttons["回主菜单"].click()
        assert len(menu_calls) == 1 and isinstance(menu_calls[0], FakeActions)

        # 截图 (synchronous)
        buttons["截图"].click()
        assert w.game.saved, "Game.save was not called"

        # OCR 识别
        buttons["OCR 识别"].click()
        assert "识别行" in w.console.toPlainText()

        # 打开日志目录 (do not actually open Explorer)
        opened = []
        stack.enter_context(mock.patch.object(qt_app.os, "startfile", lambda p: opened.append(p), create=True))
        buttons["打开日志目录"].click()
        assert opened and opened[0].endswith("logs"), opened

        # 地图传送
        tp_calls = []
        class FakeMT:
            def __init__(self, L, log=None): self.L = L
            def teleport(self, name=None, index=0):
                tp_calls.append((name, index)); return {"ok": True, "name": name or "自动", "text": "ok"}
        stack.enter_context(mock.patch.object(sc.live, "Live", lambda *a, **k: object()))
        stack.enter_context(mock.patch.object(tasks.teleport, "MapTeleport", FakeMT))
        w.ed_tp.setText("及时报亭")
        w.btn_tp.click()
        w.ed_tp.setText("")
        w.btn_tp.click()
        assert tp_calls == [("及时报亭", 0), (None, 0)], tp_calls

        # 红藤秘弈 / 咖啡工坊 with claims spinners
        vine_calls = []
        stack.enter_context(mock.patch.object(
            tasks.vine, "run_vine",
            lambda L, log=None, claims=1, enter=True, exit_world=True: (vine_calls.append((claims, enter, exit_world)) or
                {"stop": "done", "runs": [1], "claimed": claims, "world": True})))
        w.sp_vine_claims.setValue(2)
        w.btn_vine.click()
        assert vine_calls == [(2, True, True)], vine_calls

        coffee_calls = []
        stack.enter_context(mock.patch.object(
            tasks.coffee, "run_coffee",
            lambda L, log=None, claims=1, enter=True, exit_world=True: (coffee_calls.append((claims, enter, exit_world)) or
                {"stop": "done", "served": 3, "claimed": claims, "cost": [10], "preview": [1], "world": True})))
        w.sp_coffee_claims.setValue(3)
        w.btn_coffee.click()
        assert coffee_calls == [(3, True, True)], coffee_calls

        # Overview: 环境自检 is read-only OCR + detect in the background.
        selftest_calls = []

        class FakeCheckActions:
            def __init__(self, g):
                selftest_calls.append("init")

            def texts(self, frame):
                selftest_calls.append("texts")
                return []

        stack.enter_context(mock.patch.object(sc.actions, "Actions", FakeCheckActions))
        stack.enter_context(mock.patch.object(
            sc.screens, "detect", lambda g, f=None, **k: "world"))
        w.btn_check.click()
        assert selftest_calls == ["init", "texts"], selftest_calls
        assert "画面识别：world" in w.console.toPlainText(), w.console.toPlainText()[-300:]
        # onekey is tested separately.
        assert not w.busy
    w.close()
    print("PASS tools page buttons and selected parameters")


# ---------------------------------------------------------------- onekey
def test_onekey_uses_selection_and_routes():
    w = new_window()
    with ExitStack() as stack:
        _admin_stack(stack)
        order = []
        stack.enter_context(mock.patch.object(tasks.launch, "main", lambda: order.append("launch")))
        stack.enter_context(mock.patch.object(
            tasks.daily, "run_daily",
            lambda g, dry=False, enabled=None: order.append(("daily", set(enabled or set()), dry))))
        stack.enter_context(mock.patch.object(
            tasks.gather_route, "run_routes",
            lambda g, route_ids=None, dry=False, log=None, **kw: (order.append(("routes", list(route_ids or []), dry)) or
                                                                  {"ok": True, "routes": [], "collected": 0, "elapsed": 0})))

        # Nothing selected: no launch, no daily, warning.
        w.btn_steps_none.click()
        if w.route_boxes[ROUTE].isChecked():
            w.route_boxes[ROUTE].click()
        w.btn_onekey.click()
        assert order == [], order
        assert "没有勾选" in w.console.toPlainText()

        # Steps only.
        w.step_boxes["mail"].click()
        w.btn_onekey.click()
        assert order == ["launch", ("daily", {"mail"}, False)], order

        # Steps + route.
        order.clear()
        w.step_boxes["gift"].click()
        w.route_boxes[ROUTE].click()
        w.btn_onekey.click()
        assert order == ["launch", ("daily", {"mail", "gift"}, False), ("routes", [ROUTE], False)], order

        # Route only (no default eight-step plan).
        order.clear()
        w.btn_steps_none.click()
        w.btn_onekey.click()
        assert order == ["launch", ("routes", [ROUTE], False)], order

        # No route.
        order.clear()
        w.route_boxes[ROUTE].click()
        w.btn_onekey.click()
        assert order == [], order
    w.close()

    # Backend guard: explicitly empty set must execute no jobs, while None keeps
    # the historical default plan for CLI/first-run callers.
    with ExitStack() as stack:
        calls = []
        class DummyActions:
            def __init__(self, g): self.g = g
            def log(self, msg): calls.append(("log", str(msg)))
            def texts(self): return []
            def shot(self, name): pass
            def press(self, key): pass
        stack.enter_context(mock.patch.object(tasks.daily, "Actions", DummyActions))
        stack.enter_context(mock.patch.object(tasks.daily, "write_report", lambda *a, **k: "report"))
        class FakeUi:
            @staticmethod
            def is_grid_text(t): return False
        stack.enter_context(mock.patch.object(sc.uikit, "UiKit", FakeUi))
        for name in ("claim_mail", "daily_signin", "daily_fourteen", "claim_city_events",
                     "give_gift", "claim_store", "do_roaming_tasks", "run_roaming_auto",
                     "claim_estate", "claim_detective_order", "collect_gacha"):
            stack.enter_context(mock.patch.object(
                tasks.daily, name, lambda a, dry, _n=name: calls.append((_n, dry))))
        tasks.daily.run_daily(w.game, dry=True, enabled=set())
        assert not [x for x in calls if x[0] not in ("log",)], "empty enabled set ran jobs"
        calls.clear()
        tasks.daily.run_daily(w.game, dry=True, enabled={"mail"})
        ran = [x[0] for x in calls if x[0] not in ("log",)]
        assert ran == ["claim_mail"], ran
        calls.clear()
        tasks.daily.run_daily(w.game, dry=True, enabled=None)
        ran = {x[0] for x in calls if x[0] not in ("log",)}
        assert ran == {"claim_mail", "daily_signin", "daily_fourteen", "give_gift",
                       "claim_store", "do_roaming_tasks", "claim_estate",
                       "claim_detective_order"}, ran
    print("PASS one-key selection/routes and empty-selection backend guard")


# ---------------------------------------------------------------- gacha/map/settings
def test_gacha_filters_import_export():
    w = new_window()
    with ExitStack() as stack:
        _admin_stack(stack)
        now = datetime.now()
        def r(name, typ, ban, color, hours, n):
            return {"name": name, "type": typ, "banner": ban, "color": color, "n": n,
                    "time": (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")}
        store = {"hist": {"uid": "TESTUID", "updated": "2026-12-22 01:00:00", "records": [
            r("测试角色甲", "角色", "限时剧目", "gold", 1, 1),
            r("测试动机乙", "动机", "固定剧目", "purple", 2, 2),
            r("旧动机丙", "动机", "固定独白", "blue", 24 * 40, 3),
        ]}}

        def fake_load(path=None):
            return copy.deepcopy(store["hist"])
        def fake_save(hist, path=None):
            store["hist"] = copy.deepcopy(hist)
            with open(os.path.join(TMPDIR, "saved_history.json"), "w", encoding="utf-8") as f:
                json.dump(hist, f, ensure_ascii=False)
        stack.enter_context(mock.patch.object(tasks.gacha, "load_history", fake_load))
        stack.enter_context(mock.patch.object(tasks.gacha, "save_history", fake_save))
        w.refresh_gacha()
        assert w.g_total.val.text() == "3", w.g_total.val.text()
        assert w.g_five.val.text() == "1" and w.g_four.val.text() == "1"
        assert w.g_table.rowCount() == 3

        # Pool filter through real combo change.
        w.g_pool.setCurrentIndex(w.g_pool.findData("限时剧目"))
        assert w.g_total.val.text() == "1", ("pool", w.g_total.val.text())
        w.g_pool.setCurrentIndex(w.g_pool.findData("all"))
        w.g_type.setCurrentIndex(w.g_type.findData("动机"))
        assert w.g_total.val.text() == "2", ("type", w.g_total.val.text())
        w.g_type.setCurrentIndex(w.g_type.findData("角色"))
        assert w.g_total.val.text() == "1", ("type-role", w.g_total.val.text())
        w.g_type.setCurrentIndex(w.g_type.findData("all"))
        w.g_range.setCurrentIndex(w.g_range.findData("7"))
        assert w.g_total.val.text() == "2", ("7d", w.g_total.val.text())
        w.g_range.setCurrentIndex(w.g_range.findData("30"))
        assert w.g_total.val.text() == "2", ("30d", w.g_total.val.text())
        w.g_range.setCurrentIndex(w.g_range.findData("all"))
        assert w.g_total.val.text() == "3"

        # Empty history (new user, no file).
        empty_copy = {"hist": {"uid": "", "updated": "", "records": []}}
        old_store = store["hist"]
        store["hist"] = empty_copy["hist"]
        w.refresh_gacha()
        assert w.g_total.val.text() == "0" and w.g_table.rowCount() == 0
        store["hist"] = old_store
        w.refresh_gacha()

        # Export JSON / CSV.
        out_json = os.path.join(TMPDIR, "export.json")
        out_csv = os.path.join(TMPDIR, "export.csv")
        stack.enter_context(mock.patch.object(qt_app.QFileDialog, "getSaveFileName",
                                              side_effect=[(out_json, "JSON"), (out_csv, "CSV")]))
        w.btn_g_json.click(); w.btn_g_csv.click()
        assert os.path.exists(out_json) and os.path.exists(out_csv)
        assert len(json.load(open(out_json, encoding="utf-8"))["records"]) == 3
        csv_text = open(out_csv, encoding="utf-8-sig").read()
        assert "测试角色甲" in csv_text

        # Import JSON merges one new record and persists via patched store.
        imp = os.path.join(TMPDIR, "import.json")
        new_rec = r("导入角色丁", "角色", "限时独白", "purple", 0, 4)
        with open(imp, "w", encoding="utf-8") as f:
            json.dump({"uid": "TESTUID", "records": [new_rec]}, f, ensure_ascii=False)
        stack.enter_context(mock.patch.object(qt_app.QFileDialog, "getOpenFileName",
                                              return_value=(imp, "JSON")))
        w.btn_g_import.click()
        assert len(store["hist"]["records"]) == 4, len(store["hist"]["records"])
        assert any(x["name"] == "导入角色丁" for x in store["hist"]["records"])
        assert w.g_total.val.text() == "4", w.g_total.val.text()
    w.close()
    print("PASS gacha filters, empty archive, import/export")


def test_map_page_interactions():
    w = new_window()
    tools = _button_map(w.stack.widget(4))
    with ExitStack() as stack:
        _admin_stack(stack)
        w.goto(5)
        assert w._map_ready and w._map_data and w._map_data.get("points")
        base_n = len(w._marker_items)
        assert base_n > 100, base_n
        # Toggle a category off/on through its checkbox.
        w.map_filters["gather"].click()
        assert len(w._marker_items) < base_n
        w.map_filters["gather"].click()
        assert len(w._marker_items) == base_n
        # "生成路线" button is a real map-page action.
        route_btn = _click_button_in(w.stack.widget(5), "生成路线")
        assert len(w._route_items) == 1
        assert "贪心最近邻路线" in w.console.toPlainText()
    w.close()
    print("PASS map page filters and route preview")


def test_settings_controls():
    w = new_window()
    with ExitStack() as stack:
        _admin_stack(stack)
        w.goto(7)
        # Language selection persists, and its restart notice is shown.
        w.cb_language.setCurrentIndex(w.cb_language.findData("en"))
        assert config.load()["ui"]["language"] == "en"
        assert "Restart to apply" in w.status.text()
        w.cb_language.setCurrentIndex(w.cb_language.findData("auto"))
        assert config.load()["ui"]["language"] == "auto"
        # Auto-minimize.
        before = w.chk_min.isChecked()
        w.chk_min.click()
        assert config.load()["ui"]["auto_minimize"] is (not before)
        # Preview interval.
        w.ed_preview.setText("500"); w.ed_preview.editingFinished.emit()
        assert config.load()["ui"]["preview_ms"] == 500
        assert w.t_preview.interval() == 500
        # Screenshot options (auto cleanup mocked).
        ac_calls = []
        stack.enter_context(mock.patch.object(
            __import__("sc.shots_cleanup", fromlist=["auto_cleanup"]), "auto_cleanup",
            lambda **k: (ac_calls.append(k) or {"removed_count": 0})))
        sh = config.load()["shots"]
        w.chk_shots.click(); w.sp_shot_days.setValue(14); w.chk_mask_uid.click()
        new_sh = config.load()["shots"]
        assert new_sh["auto_cleanup"] is (not sh["auto_cleanup"]), (sh, new_sh)
        assert new_sh["keep_days"] == 14
        assert new_sh["mask_uid"] is (not sh["mask_uid"])
        assert len(ac_calls) >= 3
        # Launcher path save.
        w.ed_launcher.setText(r"D:\Games\Launcher.exe")
        w.btn_launcher_save.click()
        assert config.load()["launch"]["launcher_exe"] == r"D:\Games\Launcher.exe"
    w.close()
    print("PASS settings controls persist")


def main():
    i18n.set_language("zh")
    test_daily_selection_and_execution()
    test_task_page_actions()
    test_tools_page_buttons()
    test_onekey_uses_selection_and_routes()
    test_gacha_filters_import_export()
    test_map_page_interactions()
    test_settings_controls()
    APP.quit()
    print("test_gui_actions_offline OK")


if __name__ == "__main__":
    main()
