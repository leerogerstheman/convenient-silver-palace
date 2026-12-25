"""Offscreen user-flow tests for the restructured Qt assistant (v0.2).

Real widgets are clicked/toggled; the task runner is replaced by a recorder.
No game input, network or user config is touched.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import time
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

from gui import qt_app  # noqa: E402
from gui.qt_app import MainWindow  # noqa: E402
from tasks import runner as runner_mod  # noqa: E402

APP = QApplication.instance() or QApplication([])


class FakeGame:
    alive = True
    hwnd = 1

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
        ret = None
        try:
            ret = fn()
        finally:
            w._last_run = time.strftime("%H:%M:%S")
            w.bridge.busy.emit(False)
        return ret
    w.run_bg = rb


def new_window():
    _reset_config()
    w = MainWindow()
    _stop_timers(w)
    w.game = FakeGame()
    _sync_run_bg(w)
    return w


class FakeRunner:
    calls: list = []

    def __init__(self, ctx, plan, log=None, emit=None, dry=False):
        self.plan = copy.deepcopy(plan)
        self.emit = emit
        self.dry = dry
        self.log = log
        FakeRunner.calls.append(self)

    def run(self):
        ids = runner_mod.enabled_items(self.plan)
        for iid in ids:
            self.emit({"type": "start", "id": iid, "title": runner_mod.ITEM_TITLES[iid]})
            if self.dry:
                self.emit({"type": "result", "id": iid, "status": "planned",
                           "expected": runner_mod.expected_text(iid, self.plan),
                           "actual": "dry"})
            else:
                self.emit({"type": "result", "id": iid, "status": "ok",
                           "expected": runner_mod.expected_text(iid, self.plan),
                           "actual": "done"})
        self.emit({"type": "done", "ok": True, "summary": "test done",
                   "close_script": False, "report_path": ""})
        return {"ok": True, "close_script": False, "results": []}


def _install_runner(stack):
    FakeRunner.calls = []
    stack.enter_context(mock.patch.object(runner_mod, "DailyRunner", FakeRunner))


def _buttons(widget):
    return {b.text(): b for b in widget.findChildren(QPushButton)}


# ------------------------------------------------------------------ daily page
def test_daily_plan_widgets_and_persistence():
    w = new_window()
    try:
        assert w.stack.count() == 6, w.stack.count()
        assert [b.text().split()[-1] for b in w.nav_btns] == [
            "概览", "每日任务", "抽卡记录", "独立任务", "日志", "设置"], [b.text() for b in w.nav_btns]
        plan = w._collect_daily_plan()
        ids = runner_mod.enabled_items(plan)
        assert ids == ["launch", "auto.stamina", "auto.vine", "auto.coffee", "gift",
                       "reward.estate", "reward.roaming", "hotel"], ids
        assert "将执行 8 项" in w.lbl_plan_summary.text(), w.lbl_plan_summary.text()
        assert not w.ck_close_game.isChecked() and not w.ck_close_script.isChecked()

        # Parent checkbox gates children and persists.
        w.ck_auto.click()
        assert not w.tr_kind.isEnabled() and not w.ck_stamina.isEnabled()
        assert runner_mod.enabled_items(w._collect_daily_plan()) == [
            "launch", "gift", "reward.estate", "reward.roaming", "hotel"]
        assert config.load()["daily"]["auto"] is False
        w.ck_auto.click()
        assert w.tr_kind.isEnabled()

        w.ck_vine.click()
        w.ck_coffee.click()
        assert config.load()["daily"]["auto_sub"] == {
            "stamina": True, "vine": False, "coffee": False}
        assert "将执行 6 项" in w.lbl_plan_summary.text(), w.lbl_plan_summary.text()

        # Change every parameter through real widgets and check the saved plan.
        w.tr_category.setCurrentIndex(w.tr_category.findData("潜质探索"))
        assert w.tr_kind.currentData() == "燃烧实验"
        w.tr_kind.setCurrentIndex(w.tr_kind.findData("燃烧实验"))
        w.tr_stage.setCurrentIndex(w.tr_stage.findData("二阶"))
        w.tr_runs.setValue(2)
        w.tr_reward.setCurrentIndex(w.tr_reward.findData(60))
        w.cb_gift_mode.setCurrentIndex(w.cb_gift_mode.findData("prefer"))
        w.ed_gift_pref.setText("永生花束")
        w.ed_gift_pref.editingFinished.emit()
        # 全选三个层级 → 每层固定 12 间；再退回只选「窃语与秘辛」。
        w.ck_hotel_all.click()
        assert all(cb.isChecked() for cb in
                   (w.ck_hotel_t1, w.ck_hotel_t2, w.ck_hotel_t3))
        assert w.sp_hotel_rooms.value() == 12 and not w.sp_hotel_rooms.isEnabled()
        plan_all = w._collect_daily_plan()["hotel_cfg"]
        assert plan_all["tiers"] == [1, 2, 3] and plan_all["rooms"] == 12, plan_all
        w.ck_hotel_t1.click()
        w.ck_hotel_t3.click()
        assert not w.ck_hotel_all.isChecked()
        w.cb_hotel_diff.setCurrentIndex(w.cb_hotel_diff.findData(3))
        w.sp_hotel_rooms.setValue(2)
        w.sp_hotel_runs.setValue(2)
        w.cb_vine_role.setCurrentIndex(w.cb_vine_role.findData("尔阁"))
        w.ck_end.click()
        assert not w.ck_close_game.isEnabled()
        w.ck_end.click()
        w.ck_close_game.click()
        w.ck_close_script.click()

        plan = w._collect_daily_plan()
        assert plan["stamina"] == {"category": "潜质探索", "kind": "燃烧实验",
                                   "stage": "二阶", "runs": 2, "cost": 60,
                                   "ensure_settings": False}, plan["stamina"]
        assert plan["gift_pref"] == {"mode": "prefer", "preferred": "永生花束"}
        assert plan["hotel_cfg"] == {"tier": 2, "tiers": [2], "difficulty": 3,
                                     "rooms": 2, "runs": 2, "cap_stop": True,
                                     "support_skills": True}, plan["hotel_cfg"]
        assert plan["end_sub"] == {"close_game": True, "close_script": True}
        assert plan["vine"]["role"] == "尔阁" and plan["vine"]["claims"] == 1, plan["vine"]
        cfg = config.load()
        assert cfg["daily"]["hotel_cfg"]["difficulty"] == 3
        assert cfg["daily"]["vine"]["role"] == "尔阁", cfg["daily"]["vine"]
        assert cfg["gift_pref"]["preferred"] == "永生花束"
        ids = runner_mod.enabled_items(plan)
        assert ids[-2:] == ["end.close_game", "end.close_script"], ids

        # Hotel / reward / gift parents gate their children too.
        w.ck_hotel.click()
        assert not w.ck_hotel_t1.isEnabled() and not w.ck_hotel_all.isEnabled()
        w.ck_hotel.click()
        w.ck_reward.click()
        assert not w.ck_estate.isEnabled() and not w.ck_roaming.isEnabled()
        assert runner_mod.enabled_items(w._collect_daily_plan()) == [
            "launch", "auto.stamina", "gift", "hotel", "end.close_game", "end.close_script"]
        w.ck_reward.click()

        # Select all / clear.
        w.btn_daily_none.click()
        assert runner_mod.enabled_items(w._collect_daily_plan()) == []
        assert "尚未启用" in w.lbl_plan_summary.text()
        w.btn_daily_all.click()
        assert "launch" in runner_mod.enabled_items(w._collect_daily_plan())
        w.btn_daily_none.click()
        w.btn_daily_all.click()

        # Schedule persists.
        w.chk_sched.click()
        w.time_edit.setTime(QTime(7, 30))
        d = config.load()["daily"]["schedule"]
        assert d["enabled"] is True and d["time"] == "07:30", d

        # Persistence across a fresh window.
        w.ck_coffee.click()
        w.ck_close_script.click()
        w.ck_close_script.click()
        saved = w._collect_daily_plan()
        w2 = MainWindow()
        _stop_timers(w2)
        try:
            p2 = w2._collect_daily_plan()
            assert runner_mod.enabled_items(p2) == runner_mod.enabled_items(saved)
            assert p2["stamina"] == saved["stamina"], (p2["stamina"], saved["stamina"])
            assert p2["vine"] == saved["vine"], (p2["vine"], saved["vine"])
            assert p2["gift_pref"] == saved["gift_pref"]
            assert p2["schedule"] == {"enabled": True, "time": "07:30"}
        finally:
            w2.close()
    finally:
        w.close()
    print("PASS daily plan widgets, gating, persistence")


def test_daily_dispatch_and_status():
    w = new_window()
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(qt_app, "is_admin", return_value=True))
        _install_runner(stack)
        plan = w._collect_daily_plan()
        assert [r.title for r in FakeRunner.calls] == []
        w.btn_run.click()
        assert len(FakeRunner.calls) == 1
        got = FakeRunner.calls[0].plan
        assert runner_mod.enabled_items(got) == runner_mod.enabled_items(plan)
        assert got["hotel_cfg"] == plan["hotel_cfg"]
        assert FakeRunner.calls[0].dry is False
        assert w.status_daily.table.rowCount() == 8
        statuses = [w.status_daily.table.item(i, 1).text() for i in range(8)]
        assert statuses == ["完成"] * 8, statuses
        assert w.ov_progress.value() == 8 and w.ov_progress.maximum() == 8
        assert "test done" in w.status.text(), w.status.text()
        assert w.status_overview.table.rowCount() == 8
        assert not w.busy and not w.btn_stop.isEnabled()

        # Dry run: same selection, dry=True, planned status.
        w.btn_dry.click()
        assert len(FakeRunner.calls) == 2 and FakeRunner.calls[-1].dry is True
        statuses = [w.status_daily.table.item(i, 1).text() for i in range(8)]
        assert statuses == ["计划"] * 8, statuses

        # Single-item action runs only that item (parameters shared).
        w.btn_standalone_estate.click()
        assert len(FakeRunner.calls) == 3
        assert runner_mod.enabled_items(FakeRunner.calls[-1].plan) == ["reward.estate"]
        assert w.status_daily.table.rowCount() == 1
        w.btn_standalone_hotel.click()
        assert runner_mod.enabled_items(FakeRunner.calls[-1].plan) == ["hotel"]

        # Nothing enabled -> no runner call, warning logged.
        w.btn_daily_none.click()
        n = len(FakeRunner.calls)
        w.btn_run.click()
        w.btn_dry.click()
        assert len(FakeRunner.calls) == n
        txt = w.console.toPlainText()
        assert "没有启用任何步骤" in txt or "没有勾选" in txt, txt[-300:]
    w.close()
    print("PASS daily dispatch (run/dry/single), status table, progress")


def test_status_events_red_and_clear():
    w = new_window()
    plan = w._collect_daily_plan()
    rows = runner_mod.plan_rows(plan)
    w._begin_status(rows)
    iid = rows[0]["id"]
    w.on_progress({"type": "start", "id": iid, "title": rows[0]["title"], "expected": "E"})
    assert w.status_daily.table.item(0, 1).text() == "运行中"
    assert "正在执行" in w.status.text()
    w.on_progress({"type": "result", "id": iid, "status": "mismatch",
                   "expected": "E", "actual": "A", "detail": "D"})
    assert w.status_daily.table.item(0, 1).text() == "不符"
    assert w.status_daily.table.item(0, 3).text() == "A（D）"
    fg = w.status_daily.table.item(0, 1).foreground().color().name().upper()
    assert fg == "#EB5757", fg
    assert w.status_overview.table.item(0, 1).text() == "不符"
    assert "#eb5757" in w.status.styleSheet().lower()
    w.on_progress({"type": "result", "id": rows[1]["id"], "status": "skip",
                   "expected": "E", "actual": "S"})
    w.on_progress({"type": "done", "ok": False, "summary": "1 项不符",
                   "close_script": False, "report_path": "", "results": []})
    assert "1 项不符" in w.status.text()
    assert "#eb5757" in w.status.styleSheet().lower()
    w._clear_status()
    assert w.status_daily.table.rowCount() == 0 and w._status_order == []
    w.close()
    print("PASS status events, red mismatch colour, clear")


# ------------------------------------------------------------------ independent
def test_independent_gather_and_tools():
    w = new_window()
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(qt_app, "is_admin", return_value=True))
        stack.enter_context(mock.patch.object(w, "ensure_game", lambda: w.game))
        route_box = w.route_boxes["mistletoe_bridgehead"]
        assert not route_box.isChecked()
        route_box.click()
        assert config.load()["routes"]["mistletoe_bridgehead"] is True
        assert w._selected_routes() == ["mistletoe_bridgehead"]
        assert w.btn_gather_run.isEnabled()

        results = []
        stack.enter_context(mock.patch.object(
            __import__("tasks.gather_route", fromlist=["run_routes"]), "run_routes",
            lambda **kw: (results.append(kw) or {
                "ok": False, "elapsed": 12.0, "collected": 2,
                "routes": [{"id": "mistletoe_bridgehead", "ok": False, "expected": 3,
                            "need": 3, "collected": 2, "picked": ["a", "b"],
                            "missed": ["GM0211"], "error": None,
                            "route_name": {"zh": "金枝槲寄生 · 桥前区",
                                           "en": "Golden Mistletoe · Bridgehead"}}]})))
        w.btn_gather_run.click()
        assert results and results[0]["route_ids"] == ["mistletoe_bridgehead"]
        assert results[0]["g"] is w.game and results[0]["dry"] is False
        assert w.gather_table.rowCount() == 1
        assert w.gather_table.item(0, 2).text() == "3"
        assert w.gather_table.item(0, 3).text() == "2"
        assert "不符" in w.gather_table.item(0, 4).text()
        assert "1 条与预期不符" in w.lbl_gather_status.text()
        assert "#eb5757" in w.lbl_gather_status.styleSheet().lower()
        assert "#eb5757" in w.status.styleSheet().lower()
    # Required tool buttons and entry points.
    btns = _buttons(w.stack.widget(3))
    for name in ("▶  运行选中采集路线", "刷取体力一次", "红藤秘弈一局", "咖啡工坊一局",
                 "送礼一次", "领取地产收益", "城中漫游领取（F2）", "希尔伯特旅馆一次",
                 "回世界", "回主菜单", "截图", "OCR 识别", "录制路线", "回放路线",
                 "传送到图钉"):
        assert name in btns, (name, sorted(btns))
    assert hasattr(w, "ed_tp") and hasattr(w, "btn_tp")
    w.close()
    print("PASS independent gather verification and tool buttons")


# ------------------------------------------------------------------ gacha
def test_gacha_filters_import_export():
    w = new_window()
    with ExitStack() as stack:
        now = datetime.now()

        def rec(name, typ, ban, color, hours, n):
            return {"name": name, "type": typ, "banner": ban, "color": color, "n": n,
                    "time": (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")}
        store = {"hist": {"uid": "TESTUID", "updated": "2026-12-23 01:00:00", "records": [
            rec("测试角色甲", "角色", "限时剧目", "gold", 1, 1),
            rec("测试动机乙", "动机", "固定剧目", "purple", 2, 2),
            rec("旧动机丙", "动机", "固定独白", "blue", 24 * 40, 3),
            rec("超旧动机丁", "动机", "限时独白", "purple", 24 * 200, 4)]}}

        def fake_load(path=None):
            return copy.deepcopy(store["hist"])

        def fake_save(hist, path=None):
            store["hist"] = copy.deepcopy(hist)
            with open(os.path.join(TMPDIR, "saved_history.json"), "w", encoding="utf-8") as f:
                json.dump(hist, f, ensure_ascii=False)
        from tasks import gacha
        stack.enter_context(mock.patch.object(gacha, "load_history", fake_load))
        stack.enter_context(mock.patch.object(gacha, "save_history", fake_save))
        w.refresh_gacha()
        # 默认近 180 天：三条在范围内，200 天前的一条只存档不展示。
        assert w.g_total.val.text() == "3" and w.g_five.val.text() == "1"
        assert w.g_four.val.text() == "1"
        assert w._gacha_visible_rows == 3
        assert w._gacha_visible_sections == ["限时剧目", "固定剧目", "固定独白"], \
            w._gacha_visible_sections
        assert w.g_pool == "all" and w.g_pool_btns["all"].isChecked()
        assert w.g_table.columnCount() == 5
        heads = [w.g_table.horizontalHeaderItem(c).text() for c in range(5)]
        assert "类型" not in heads and "名称" in heads, heads
        # 全部卡池：每个卡池一条分区标题行 + 该池记录，不混成一张流水表。
        assert w.g_table.rowCount() == 6, w.g_table.rowCount()
        assert w.g_table.columnSpan(0, 0) == 5
        assert "限时剧目" in w.g_table.item(0, 0).text(), w.g_table.item(0, 0).text()
        assert w.g_table.item(1, 1).text() == "测试角色甲"
        assert "固定剧目" in w.g_table.item(2, 0).text(), w.g_table.item(2, 0).text()
        assert w.g_table.item(3, 1).text() == "测试动机乙"
        assert len(w.g_gold_charts) == 3, len(w.g_gold_charts)
        assert [len(c.items) for c in w.g_gold_charts] == [1, 0, 0]
        assert w.g_gold_charts[0].items[0].get("time"), "出金图应带日期/时间"
        assert w.g_pity.val.text() == "分池", w.g_pity.val.text()

        # 卡池页签：选中具体卡池时不显示分区标题，仅显示该池记录与表格行。
        w.g_pool_btns["限时剧目"].click()
        assert w.g_pool == "限时剧目" and w.g_pool_btns["限时剧目"].isChecked()
        assert not w.g_pool_btns["all"].isChecked()
        assert w.g_total.val.text() == "1" and w.g_table.rowCount() == 1
        assert w._gacha_visible_sections == ["限时剧目"]
        assert w.g_pity.val.text() == "0", w.g_pity.val.text()
        assert len(w.g_gold_charts) == 1 and len(w.g_gold_charts[0].items) == 1

        w.g_pool_btns["all"].click()
        assert w.g_table.rowCount() == 6 and w.g_total.val.text() == "3"

        w.g_range.setCurrentIndex(w.g_range.findData("7"))
        assert w.g_range.currentData() == "7"
        assert w.g_total.val.text() == "2" and w.g_table.rowCount() == 4
        assert w._gacha_visible_sections == ["限时剧目", "固定剧目"]
        w.g_range.setCurrentIndex(w.g_range.findData("30"))
        assert w.g_total.val.text() == "2" and w.g_table.rowCount() == 4
        w.g_range.setCurrentIndex(w.g_range.findData("180"))
        assert w.g_total.val.text() == "3" and w.g_table.rowCount() == 6
        assert w.g_table.item(4, 0).text().startswith("固定独白"), w.g_table.item(4, 0).text()

        w._gacha_last_result = {
            "new_mode": "pulls", "new_count": 11,
            "new_kinds": {"single": 1, "ten": 1, "unknown": 0},
            "new_groups": [
                {"kind": "single", "banner": "限时剧目", "time": "2026-12-25 12:00:05",
                 "count": 1, "records": [{"name": "测试角色甲"}]},
                {"kind": "ten", "banner": "固定剧目", "time": "2026-12-25 12:00:00",
                 "count": 10, "records": [{"name": f"测试结果{i}"} for i in range(10)]},
            ],
        }
        w._render_gacha_new()
        new_text = w.g_new.text()
        assert "单抽" in new_text and "十连" in new_text and "测试角色甲" in new_text, new_text
        assert "11 条 / 2 组" in new_text, new_text

        out_json = os.path.join(TMPDIR, "export.json")
        out_csv = os.path.join(TMPDIR, "export.csv")
        stack.enter_context(mock.patch.object(
            qt_app.QFileDialog, "getSaveFileName",
            side_effect=[(out_json, "JSON"), (out_csv, "CSV")]))
        w.btn_g_json.click()
        w.btn_g_csv.click()
        assert os.path.exists(out_json) and os.path.exists(out_csv)
        assert len(json.load(open(out_json, encoding="utf-8"))["records"]) == 4
        assert "测试角色甲" in open(out_csv, encoding="utf-8-sig").read()

        imp = os.path.join(TMPDIR, "import.json")
        new_rec = rec("导入角色丁", "角色", "限时独白", "purple", 0, 4)
        with open(imp, "w", encoding="utf-8") as f:
            json.dump({"uid": "TESTUID", "records": [new_rec]}, f, ensure_ascii=False)
        stack.enter_context(mock.patch.object(
            qt_app.QFileDialog, "getOpenFileName", return_value=(imp, "JSON")))
        w.btn_g_import.click()
        assert len(store["hist"]["records"]) == 5
        assert w.g_total.val.text() == "4"
        assert w._gacha_visible_sections == ["限时剧目", "限时独白", "固定剧目", "固定独白"]
        assert w.g_table.rowCount() == 8, w.g_table.rowCount()
    w.close()
    print("PASS gacha banners/time/grouping/export/import")


# ------------------------------------------------------------------ settings
def test_settings_controls():
    w = new_window()
    with ExitStack() as stack:
        for name in ("btn_back_world", "btn_menu", "btn_shot", "btn_ocr",
                     "btn_record_route", "btn_play_route", "btn_tp"):
            assert hasattr(w, name), name
        # Language
        w.cb_language.setCurrentIndex(w.cb_language.findData("en"))
        assert config.load()["ui"]["language"] == "en"
        assert "Restart" in w.status.text()
        w.cb_language.setCurrentIndex(w.cb_language.findData("auto"))
        # Auto minimize / preview interval
        before = w.chk_min.isChecked()
        w.chk_min.click()
        assert config.load()["ui"]["auto_minimize"] is (not before)
        w.ed_preview.setText("500")
        w.ed_preview.editingFinished.emit()
        assert config.load()["ui"]["preview_ms"] == 500
        assert w.t_preview.interval() == 500
        # Screenshot options (auto_cleanup mocked)
        ac_calls = []
        stack.enter_context(mock.patch.object(
            __import__("sc.shots_cleanup", fromlist=["auto_cleanup"]), "auto_cleanup",
            lambda **k: (ac_calls.append(k) or {"removed_count": 0})))
        sh = config.load()["shots"]
        w.chk_shots.click()
        w.sp_shot_days.setValue(14)
        w.chk_mask_uid.click()
        new_sh = config.load()["shots"]
        assert new_sh["auto_cleanup"] is (not sh["auto_cleanup"])
        assert new_sh["keep_days"] == 14
        assert new_sh["mask_uid"] is (not sh["mask_uid"])
        assert len(ac_calls) >= 3
        # Launcher path + extra args
        w.ed_launcher.setText(r"D:\Games\Launcher.exe")
        w.ed_launch_args.setText("--foo bar")
        w.btn_launcher_save.click()
        launch = config.load()["launch"]
        assert launch["launcher_exe"] == r"D:\Games\Launcher.exe", launch
        assert launch["extra_args"] == "--foo bar", launch
        # Immediate launch uses the helper, not the old inline schtasks code
        called = []
        stack.enter_context(mock.patch.object(
            __import__("tasks.launch", fromlist=["launch_game_via_task"]),
            "launch_game_via_task", lambda log=None: (called.append(True) or True)))
        w.btn_launch_now.click()
        assert called == [True], called
        # Logs page filter & clear
        w.log("err line", "err")
        w.log("ok line", "ok")
        w.cb_log_level.setCurrentIndex(w.cb_log_level.findData("err"))
        assert "err line" in w.console.toPlainText()
        assert "ok line" not in w.console.toPlainText()
        w.cb_log_level.setCurrentIndex(w.cb_log_level.findData("all"))
        assert "ok line" in w.console.toPlainText()
    w.close()
    print("PASS settings, launch path, logs filter")


def main():
    i18n.set_language("zh")
    test_daily_plan_widgets_and_persistence()
    test_daily_dispatch_and_status()
    test_status_events_red_and_clear()
    test_independent_gather_and_tools()
    test_gacha_filters_import_export()
    test_settings_controls()
    APP.quit()
    print("test_gui_actions_offline OK")


if __name__ == "__main__":
    main()
