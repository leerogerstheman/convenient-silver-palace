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
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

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
            "mail": False, "stamina": True, "vine": False, "coffee": False}
        assert "将执行 6 项" in w.lbl_plan_summary.text(), w.lbl_plan_summary.text()
        # Mail is an opt-in child of Auto dailies: default off for legacy
        # configs, enabled only when its own checkbox is ticked.
        assert not w.ck_mail.isChecked() and w.ck_mail.isEnabled()
        w.ck_mail.click()
        assert config.load()["daily"]["auto_sub"]["mail"] is True
        assert runner_mod.enabled_items(w._collect_daily_plan())[:2] == ["launch", "mail"]
        assert "将执行 7 项" in w.lbl_plan_summary.text()
        w.ck_mail.click()
        assert config.load()["daily"]["auto_sub"]["mail"] is False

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
    for name in ("▶  运行选中采集路线", "刷取体力一次", "▶ 运行红藤秘弈", "▶ 运行咖啡工坊",
                 "送礼一次", "领取地产收益", "希尔伯特旅馆一次",
                 "回世界", "回主菜单", "截图", "OCR 识别", "录制路线", "回放路线",
                 "传送到图钉"):
        assert name in btns, (name, sorted(btns))
    # Independent page no longer offers City Roaming (daily Rewards still does).
    assert "城中漫游领取（F2）" not in btns, sorted(btns)
    assert not hasattr(w, "btn_standalone_roaming")
    assert w.ck_roaming is not None and w._single_plan("reward.estate")["reward_sub"]["roaming"] is False
    for name in ("sp_ind_vine_runs", "sp_ind_vine_claims", "sp_ind_coffee_runs",
                 "sp_ind_coffee_claims"):
        assert hasattr(w, name), name
    assert hasattr(w, "ed_tp") and hasattr(w, "btn_tp")
    w.close()
    print("PASS independent gather verification and tool buttons")


# ------------------------------------------------------------------ gacha
def _gacha_label_texts(layout):
    """Recursively collect QLabel texts owned by widgets in a gacha layout."""
    out = []
    for i in range(layout.count()):
        item = layout.itemAt(i)
        wd = item.widget() if item is not None else None
        if wd is None:
            continue
        if isinstance(wd, QLabel):
            out.append(wd.text())
        else:
            out.extend(lbl.text() for lbl in wd.findChildren(QLabel))
    return out


def _gacha_table_sig(table):
    """Rows as ('HEAD', text) for spanned group rows or (name, banner, rarity, since)."""
    rows = []
    for r in range(table.rowCount()):
        cells = [table.item(r, c).text() if table.item(r, c) is not None else None
                 for c in range(table.columnCount())]
        if cells[1] is None:
            rows.append(("HEAD", cells[0]))
        else:
            rows.append((cells[1], cells[2], cells[3], cells[4]))
    return rows


def test_gacha_filters_import_export():
    w = new_window()
    with ExitStack() as stack:
        now = datetime.now()

        def rec(name, typ, ban, color, hours, n):
            return {"name": name, "type": typ, "banner": ban, "color": color, "n": n,
                    "time": (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")}
        # 9 records in the full save. Five are inside the last 180 days.
        # 限时独白 / 固定剧目 each have an old gold followed by pulls that are now
        # outside the window, so full-history pity must not shrink under 近 180 天.
        store = {"hist": {"uid": "TESTUID", "updated": "2026-12-26 01:02:03", "records": [
            rec("测试角色甲", "角色", "限时剧目", "gold", 1, 1),
            rec("同池新动机", "动机", "限时剧目", "blue", 2, 1),
            rec("旧日角色乙", "角色", "限时独白", "gold", 24 * 250, 1),
            rec("旧日动机丙", "动机", "限时独白", "blue", 24 * 200, 2),
            rec("新辉动机丁", "动机", "限时独白", "purple", 3, 1),
            rec("远古角色戊", "角色", "固定剧目", "gold", 24 * 230, 1),
            rec("远古动机辛", "动机", "固定剧目", "blue", 24 * 220, 2),
            rec("测试动机己", "动机", "固定剧目", "purple", 4, 1),
            rec("常驻动机庚", "动机", "固定独白", "blue", 24 * 40, 2),
        ]}}

        def fake_load(path=None):
            return copy.deepcopy(store["hist"])

        def fake_save(hist, path=None):
            store["hist"] = copy.deepcopy(hist)
            with open(os.path.join(TMPDIR, "saved_history.json"), "w", encoding="utf-8") as fh:
                json.dump(hist, fh, ensure_ascii=False)
        from tasks import gacha
        stack.enter_context(mock.patch.object(gacha, "load_history", fake_load))
        stack.enter_context(mock.patch.object(gacha, "save_history", fake_save))
        w.refresh_gacha()

        # 时间下拉只有两项：默认近 180 天，第二项至今(data=all)。
        opts = [(w.g_range.itemText(i), w.g_range.itemData(i)) for i in range(w.g_range.count())]
        assert opts == [("近 180 天", "180"), ("至今", "all")], opts
        assert w.g_range.currentData() == "180" and w.g_range.currentText() == "近 180 天"
        assert w.g_range.findData("7") == -1 and w.g_range.findData("30") == -1

        def check_all_time_flag():
            return w._gacha_records()[2]

        # 默认：全部卡池 + 近 180 天。
        assert w.g_pool == "all" and w.g_pool_btns["all"].isChecked()
        assert all(not w.g_pool_btns[p].isChecked() for p in gacha.BANNERS)
        assert w.g_table_title.text() == "全部记录（按卡池分区）", w.g_table_title.text()
        assert check_all_time_flag() == 180
        assert w.g_total.val.text() == "5" and w.g_total.sub.text() == "存档共 9 条 · 近 180 天"
        assert w.g_five.val.text() == "1" and w.g_four.val.text() == "2"
        assert w.g_avg.val.text() == "5.0" and w.g_avg.sub.text() == "抽 / 金"
        assert w.g_pity.val.text() == "分池" and w.g_chars.val.text() == "1"
        assert w.g_lbl_info.text() == "更新 2026-12-26 01:02 · 5 条", w.g_lbl_info.text()
        assert w._gacha_visible_rows == 5
        assert w._gacha_visible_sections == list(gacha.BANNERS)
        assert w.g_table.columnCount() == 5
        heads = [w.g_table.horizontalHeaderItem(c).text() for c in range(5)]
        assert heads == ["时间", "名称", "卡池", "稀有度", "距上次五星"], heads
        assert "类型" not in heads

        def head(label, n, g, p):
            return f"{label}  ·  {n} 条  ·  5★ {g}  ·  4★ {p}"

        expected_180_all = [
            ("HEAD", head("限时剧目", 2, 1, 0)),
            ("测试角色甲", "限时剧目", "5★", "抽 2"),
            ("同池新动机", "限时剧目", "3★", "垫 1"),
            ("HEAD", head("限时独白", 1, 0, 1)),
            ("新辉动机丁", "限时独白", "4★", "垫 2"),
            ("HEAD", head("固定剧目", 1, 0, 1)),
            ("测试动机己", "固定剧目", "4★", "垫 2"),
            ("HEAD", head("固定独白", 1, 0, 0)),
            ("常驻动机庚", "固定独白", "3★", "垫 1"),
        ]
        assert w.g_table.rowCount() == 9, w.g_table.rowCount()
        assert _gacha_table_sig(w.g_table) == expected_180_all, _gacha_table_sig(w.g_table)
        for r in range(w.g_table.rowCount()):
            if w.g_table.item(r, 1) is not None:
                assert w.g_table.item(r, 0).text(), ("missing time", r)
        for r in (0, 3, 5, 7):
            assert w.g_table.columnSpan(r, 0) == 5
            assert w.g_table.item(r, 1) is None
        assert [len(c.items) for c in w.g_gold_charts] == [1, 0, 0, 0]
        assert w.g_gold_charts[0].items[0]["name"] == "测试角色甲"
        assert w.g_gold_charts[0].items[0]["since"] == 2
        assert _gacha_label_texts(w.g_gold_sections) == [
            "限时剧目", "2 条 · 5★ 1 · 4★ 0 · 均 2.0 抽 · 垫 0",
            "限时独白", "1 条 · 5★ 0 · 4★ 1 · 均 — 抽 · 垫 2",
            "固定剧目", "1 条 · 5★ 0 · 4★ 1 · 均 — 抽 · 垫 2",
            "固定独白", "1 条 · 5★ 0 · 4★ 0 · 均 — 抽 · 垫 1",
        ], _gacha_label_texts(w.g_gold_sections)

        # 每个卡池页签单独点击：明细表、分区标题行、统计卡、出金段全部即时变化。
        exp_180 = {
            "限时剧目": dict(total=2, five=1, four=0, avg="2.0", avg_sub="抽 / 金", pity="0",
                            chars=1, charts=[1], high_empty=False, rows=[
                ("测试角色甲", "限时剧目", "5★", "抽 2"),
                ("同池新动机", "限时剧目", "3★", "垫 1"),
            ], summary=["限时剧目", "2 条 · 5★ 1 · 4★ 0 · 均 2.0 抽 · 垫 0"]),
            "限时独白": dict(total=1, five=0, four=1, avg="—", avg_sub="范围内暂无金色记录", pity="2",
                            chars=0, charts=[0], high_empty=False, rows=[
                ("新辉动机丁", "限时独白", "4★", "垫 2"),
            ], summary=["限时独白", "1 条 · 5★ 0 · 4★ 1 · 均 — 抽 · 垫 2"]),
            "固定剧目": dict(total=1, five=0, four=1, avg="—", avg_sub="范围内暂无金色记录", pity="2",
                            chars=0, charts=[0], high_empty=False, rows=[
                ("测试动机己", "固定剧目", "4★", "垫 2"),
            ], summary=["固定剧目", "1 条 · 5★ 0 · 4★ 1 · 均 — 抽 · 垫 2"]),
            "固定独白": dict(total=1, five=0, four=0, avg="—", avg_sub="范围内暂无金色记录", pity="1",
                            chars=0, charts=[0], high_empty=True, rows=[
                ("常驻动机庚", "固定独白", "3★", "垫 1"),
            ], summary=["固定独白", "1 条 · 5★ 0 · 4★ 0 · 均 — 抽 · 垫 1"]),
        }

        def check_single_pool(p, exp, all_time):
            assert w.g_pool == p and w.g_pool_btns[p].isChecked()
            for key, btn in w.g_pool_btns.items():
                assert btn.isChecked() == (key == p), (key, p)
            assert w.g_table_title.text() == f"「{p}」记录", w.g_table_title.text()
            assert w._gacha_visible_rows == exp["total"]
            assert w._gacha_visible_sections == [p]
            assert w.g_total.val.text() == str(exp["total"])
            expected_sub = ("存档共 9 条 · 至今（全部历史）" if all_time
                            else "存档共 9 条 · 近 180 天")
            assert w.g_total.sub.text() == expected_sub, w.g_total.sub.text()
            assert w.g_five.val.text() == str(exp["five"])
            assert w.g_four.val.text() == str(exp["four"])
            assert w.g_avg.val.text() == exp["avg"], (p, w.g_avg.val.text())
            assert w.g_avg.sub.text() == exp["avg_sub"], (p, w.g_avg.sub.text())
            assert w.g_pity.val.text() == exp["pity"], (p, all_time, w.g_pity.val.text())
            assert w.g_chars.val.text() == str(exp["chars"])
            assert w.g_lbl_info.text() == f"更新 2026-12-26 01:02 · {exp['total']} 条"
            assert w.g_table.rowCount() == len(exp["rows"]), (p, w.g_table.rowCount())
            # 单池无分区标题行，只列该池记录，卡池列全部是所选池。
            assert _gacha_table_sig(w.g_table) == exp["rows"], (p, _gacha_table_sig(w.g_table))
            for r in range(w.g_table.rowCount()):
                assert w.g_table.item(r, 0).text(), (p, r)
            assert w.g_table.columnSpan(0, 0) == 1
            assert [len(c.items) for c in w.g_gold_charts] == exp["charts"], p
            assert _gacha_label_texts(w.g_gold_sections) == exp["summary"], (
                p, _gacha_label_texts(w.g_gold_sections))
            high_texts = _gacha_label_texts(w.g_high_box)
            has_empty = any("当前范围内还没有四/五星记录" in t for t in high_texts)
            assert has_empty == exp["high_empty"], (p, high_texts)

        for p, exp in exp_180.items():
            w.g_pool_btns[p].click()
            APP.processEvents()
            check_single_pool(p, exp, all_time=False)

        # 回到具体池后切换时间：上下所有区域一起变为完整历史，垫抽数值不因窗口变化。
        w.g_pool_btns["限时独白"].click()
        w.g_range.setCurrentIndex(w.g_range.findData("all"))
        APP.processEvents()
        assert w.g_range.currentData() == "all" and w.g_range.currentText() == "至今"
        assert check_all_time_flag() is None
        check_single_pool("限时独白", dict(
            total=3, five=1, four=1, avg="3.0", avg_sub="抽 / 金", pity="2", chars=1,
            charts=[1], high_empty=False, rows=[
                ("新辉动机丁", "限时独白", "4★", "垫 2"),
                ("旧日动机丙", "限时独白", "3★", "垫 1"),
                ("旧日角色乙", "限时独白", "5★", "抽 1"),
            ], summary=["限时独白", "3 条 · 5★ 1 · 4★ 1 · 均 3.0 抽 · 垫 2"],
        ), all_time=True)
        assert "近" not in w.g_total.sub.text() and "None" not in w.g_total.sub.text()
        assert "近" not in w.g_lbl_info.text() and "None" not in w.g_lbl_info.text()

        # 切回近 180 天：具体池只保留范围内记录，但统计期垫抽仍为完整历史的 2。
        w.g_range.setCurrentIndex(w.g_range.findData("180"))
        APP.processEvents()
        check_single_pool("限时独白", exp_180["限时独白"], all_time=False)

        # 至今：逐个卡池页签点击，均即时显示完整历史中的该池记录。
        exp_all = {
            "限时剧目": exp_180["限时剧目"],
            "限时独白": dict(total=3, five=1, four=1, avg="3.0", avg_sub="抽 / 金", pity="2",
                            chars=1, charts=[1], high_empty=False, rows=[
                ("新辉动机丁", "限时独白", "4★", "垫 2"),
                ("旧日动机丙", "限时独白", "3★", "垫 1"),
                ("旧日角色乙", "限时独白", "5★", "抽 1"),
            ], summary=["限时独白", "3 条 · 5★ 1 · 4★ 1 · 均 3.0 抽 · 垫 2"]),
            "固定剧目": dict(total=3, five=1, four=1, avg="3.0", avg_sub="抽 / 金", pity="2",
                            chars=1, charts=[1], high_empty=False, rows=[
                ("测试动机己", "固定剧目", "4★", "垫 2"),
                ("远古动机辛", "固定剧目", "3★", "垫 1"),
                ("远古角色戊", "固定剧目", "5★", "抽 1"),
            ], summary=["固定剧目", "3 条 · 5★ 1 · 4★ 1 · 均 3.0 抽 · 垫 2"]),
            "固定独白": exp_180["固定独白"],
        }
        w.g_range.setCurrentIndex(w.g_range.findData("all"))
        for p, exp in exp_all.items():
            w.g_pool_btns[p].click()
            APP.processEvents()
            check_single_pool(p, exp, all_time=True)

        # 全部卡池 + 至今：明细表 9 条记录 + 4 个分区标题，按池分段。
        w.g_pool_btns["all"].click()
        APP.processEvents()
        assert w.g_pool == "all" and w.g_pool_btns["all"].isChecked()
        assert w.g_table_title.text() == "全部记录（按卡池分区）"
        assert w._gacha_visible_rows == 9 and w._gacha_visible_sections == list(gacha.BANNERS)
        assert w.g_total.val.text() == "9" and w.g_total.sub.text() == "存档共 9 条 · 至今（全部历史）"
        assert w.g_five.val.text() == "3" and w.g_four.val.text() == "2"
        assert w.g_avg.val.text() == "3.0" and w.g_avg.sub.text() == "抽 / 金"
        assert w.g_pity.val.text() == "分池" and w.g_chars.val.text() == "3"
        assert w.g_lbl_info.text() == "更新 2026-12-26 01:02 · 9 条"
        assert w.g_table.rowCount() == 13, w.g_table.rowCount()
        expected_all_time = [
            ("HEAD", head("限时剧目", 2, 1, 0)),
            ("测试角色甲", "限时剧目", "5★", "抽 2"),
            ("同池新动机", "限时剧目", "3★", "垫 1"),
            ("HEAD", head("限时独白", 3, 1, 1)),
            ("新辉动机丁", "限时独白", "4★", "垫 2"),
            ("旧日动机丙", "限时独白", "3★", "垫 1"),
            ("旧日角色乙", "限时独白", "5★", "抽 1"),
            ("HEAD", head("固定剧目", 3, 1, 1)),
            ("测试动机己", "固定剧目", "4★", "垫 2"),
            ("远古动机辛", "固定剧目", "3★", "垫 1"),
            ("远古角色戊", "固定剧目", "5★", "抽 1"),
            ("HEAD", head("固定独白", 1, 0, 0)),
            ("常驻动机庚", "固定独白", "3★", "垫 1"),
        ]
        assert _gacha_table_sig(w.g_table) == expected_all_time, _gacha_table_sig(w.g_table)
        for r in (0, 3, 7, 11):
            assert w.g_table.columnSpan(r, 0) == 5
            assert w.g_table.item(r, 1) is None
        assert [len(c.items) for c in w.g_gold_charts] == [1, 1, 1, 0]
        assert _gacha_label_texts(w.g_gold_sections) == [
            "限时剧目", "2 条 · 5★ 1 · 4★ 0 · 均 2.0 抽 · 垫 0",
            "限时独白", "3 条 · 5★ 1 · 4★ 1 · 均 3.0 抽 · 垫 2",
            "固定剧目", "3 条 · 5★ 1 · 4★ 1 · 均 3.0 抽 · 垫 2",
            "固定独白", "1 条 · 5★ 0 · 4★ 0 · 均 — 抽 · 垫 1",
        ], _gacha_label_texts(w.g_gold_sections)

        # 导出始终使用完整存档，不受当前页签/时间筛选影响。
        w.g_pool_btns["固定独白"].click()
        w.g_range.setCurrentIndex(w.g_range.findData("180"))
        assert w.g_total.val.text() == "1" and w.g_table.rowCount() == 1
        out_json = os.path.join(TMPDIR, "export.json")
        out_csv = os.path.join(TMPDIR, "export.csv")
        stack.enter_context(mock.patch.object(
            qt_app.QFileDialog, "getSaveFileName",
            side_effect=[(out_json, "JSON"), (out_csv, "CSV")]))
        w.btn_g_json.click()
        w.btn_g_csv.click()
        assert os.path.exists(out_json) and os.path.exists(out_csv)
        exported = json.load(open(out_json, encoding="utf-8"))
        assert len(exported["records"]) == 9
        assert {r["name"] for r in exported["records"]} >= {
            "测试角色甲", "旧日角色乙", "远古角色戊", "常驻动机庚"}
        csv_text = open(out_csv, encoding="utf-8-sig").read()
        assert "测试角色甲" in csv_text and "旧日角色乙" in csv_text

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

        # 导入后沿用当前页签/时间筛选刷新；存档总数与可见统计同步更新。
        w.g_pool_btns["all"].click()
        assert w.g_range.currentData() == "180" and w.g_total.val.text() == "5"
        imp = os.path.join(TMPDIR, "import.json")
        new_rec = rec("导入角色丁", "角色", "限时独白", "purple", 0, 4)
        with open(imp, "w", encoding="utf-8") as fh:
            json.dump({"uid": "TESTUID", "records": [new_rec]}, fh, ensure_ascii=False)
        stack.enter_context(mock.patch.object(
            qt_app.QFileDialog, "getOpenFileName", return_value=(imp, "JSON")))
        w.btn_g_import.click()
        assert len(store["hist"]["records"]) == 10
        assert w.g_pool == "all" and w.g_range.currentData() == "180"
        assert w.g_total.val.text() == "6"
        assert w.g_total.sub.text() == "存档共 10 条 · 近 180 天"
        assert w.g_four.val.text() == "3" and w.g_chars.val.text() == "2"
        assert w._gacha_visible_sections == list(gacha.BANNERS)
        assert w.g_table.rowCount() == 10, w.g_table.rowCount()
        assert any(w.g_table.item(r, 1) is not None
                   and w.g_table.item(r, 1).text() == "导入角色丁"
                   for r in range(w.g_table.rowCount()))
        # merge_records 会把存档 updated 改成导入时刻，信息栏显示新的更新时间与当前筛选条数。
        assert w.g_lbl_info.text() == f"更新 {store['hist']['updated'][:16]} · 6 条", w.g_lbl_info.text()
    w.close()
    print("PASS gacha banners/time/grouping/export/import")


def test_gacha_empty_states():
    w = new_window()
    with ExitStack() as stack:
        from tasks import gacha
        store = {"hist": {"uid": "", "updated": "", "records": []}}

        def fake_load(path=None):
            return copy.deepcopy(store["hist"])
        stack.enter_context(mock.patch.object(gacha, "load_history", fake_load))
        w.refresh_gacha()

        # 空存档 + 默认近 180 天 + 全部卡池。
        assert w.g_pool == "all" and w.g_range.currentData() == "180"
        assert w.g_table_title.text() == "全部记录（按卡池分区）"
        assert w.g_total.val.text() == "0" and w.g_total.sub.text() == "存档共 0 条 · 近 180 天"
        assert w.g_five.val.text() == "0" and w.g_four.val.text() == "0"
        assert w.g_avg.val.text() == "—" and w.g_avg.sub.text() == "范围内暂无金色记录"
        assert w.g_pity.val.text() == "分池" and w.g_chars.val.text() == "0"
        assert w.g_lbl_info.text() == "更新 — · 0 条"
        assert w.g_table.rowCount() == 0
        assert w._gacha_visible_rows == 0 and w._gacha_visible_sections == []
        assert w.g_gold_charts == []
        assert _gacha_label_texts(w.g_gold_sections) == ["近 180 天没有抽卡记录。"]
        high = _gacha_label_texts(w.g_high_box)
        assert any(t.startswith("当前范围内还没有四/五星记录。") for t in high), high
        for bad in ("近 0 天", "None", "近 all 天", "近 None 天"):
            assert bad not in _gacha_label_texts(w.g_gold_sections)[0]
            assert bad not in w.g_total.sub.text() and bad not in w.g_lbl_info.text()

        # 空数据显示每个单池页签：0 统计、0 行、0 垫抽，文案带具体池名。
        for p in gacha.BANNERS:
            w.g_pool_btns[p].click()
            APP.processEvents()
            assert w.g_pool == p and w.g_pool_btns[p].isChecked()
            assert w.g_table_title.text() == f"「{p}」记录"
            assert w.g_total.val.text() == "0"
            assert w.g_total.sub.text() == "存档共 0 条 · 近 180 天"
            assert w.g_lbl_info.text() == "更新 — · 0 条"
            assert w.g_five.val.text() == "0" and w.g_four.val.text() == "0"
            assert w.g_avg.val.text() == "—" and w.g_avg.sub.text() == "范围内暂无金色记录"
            assert w.g_pity.val.text() == "0" and w.g_chars.val.text() == "0"
            assert w.g_table.rowCount() == 0 and w._gacha_visible_rows == 0
            assert w._gacha_visible_sections == []
            assert w.g_gold_charts == []
            assert _gacha_label_texts(w.g_gold_sections) == [
                f"近 180 天内「{p}」没有抽卡记录。"]

        # 空存档 + 单池 + 至今。
        w.g_range.setCurrentIndex(w.g_range.findData("all"))
        APP.processEvents()
        p = gacha.BANNERS[-1]
        assert w.g_range.currentText() == "至今" and w.g_pool == p
        assert w.g_total.val.text() == "0"
        assert w.g_total.sub.text() == "存档共 0 条 · 至今（全部历史）"
        assert w.g_table.rowCount() == 0 and w.g_pity.val.text() == "0"
        assert _gacha_label_texts(w.g_gold_sections) == [
            f"「{p}」在全部历史中没有抽卡记录。"]
        assert "近" not in w.g_total.sub.text() and "None" not in w.g_total.sub.text()

        # 空存档 + 全部卡池 + 至今。
        w.g_pool_btns["all"].click()
        APP.processEvents()
        assert w.g_pool == "all" and w.g_table_title.text() == "全部记录（按卡池分区）"
        assert w.g_total.val.text() == "0"
        assert w.g_total.sub.text() == "存档共 0 条 · 至今（全部历史）"
        assert w.g_pity.val.text() == "分池" and w.g_table.rowCount() == 0
        assert w._gacha_visible_sections == [] and w.g_gold_charts == []
        assert _gacha_label_texts(w.g_gold_sections) == ["全部历史中还没有抽卡记录。"]
        high = _gacha_label_texts(w.g_high_box)
        assert any(t.startswith("当前范围内还没有四/五星记录。") for t in high), high

        # 只有 180 天前的旧记录：近 180 天页面为空但存档数保留；至今能显示。
        now = datetime.now()
        old_time = (now - timedelta(days=200)).strftime("%Y-%m-%d %H:%M:%S")
        store["hist"] = {"uid": "TESTUID", "updated": "2026-12-26 02:00:00", "records": [
            {"name": "远古记录甲", "type": "角色", "banner": "限时独白", "color": "purple",
             "n": 1, "time": old_time}]}
        w.g_range.setCurrentIndex(w.g_range.findData("180"))
        APP.processEvents()
        assert w.g_pool == "all" and w.g_range.currentData() == "180"
        assert w.g_total.val.text() == "0"
        assert w.g_total.sub.text() == "存档共 1 条 · 近 180 天"
        assert w.g_lbl_info.text() == "更新 2026-12-26 02:00 · 0 条"
        assert w.g_table.rowCount() == 0 and w.g_pity.val.text() == "分池"
        assert _gacha_label_texts(w.g_gold_sections) == ["近 180 天没有抽卡记录。"]

        w.g_pool_btns["限时独白"].click()
        APP.processEvents()
        assert w.g_table_title.text() == "「限时独白」记录"
        assert w.g_total.val.text() == "0" and w.g_table.rowCount() == 0
        # 当前垫抽仍按完整历史算：该池只有一条旧的非五星记录 -> 垫 1。
        assert w.g_pity.val.text() == "1"
        assert w.g_avg.sub.text() == "范围内暂无金色记录"
        assert _gacha_label_texts(w.g_gold_sections) == ["近 180 天内「限时独白」没有抽卡记录。"]
        assert w._gacha_visible_sections == []

        w.g_range.setCurrentIndex(w.g_range.findData("all"))
        APP.processEvents()
        assert w.g_total.val.text() == "1" and w.g_total.sub.text() == "存档共 1 条 · 至今（全部历史）"
        assert w.g_lbl_info.text() == "更新 2026-12-26 02:00 · 1 条"
        assert w.g_table.rowCount() == 1
        assert _gacha_table_sig(w.g_table) == [("远古记录甲", "限时独白", "4★", "垫 1")]
        assert w.g_five.val.text() == "0" and w.g_four.val.text() == "1"
        assert w.g_pity.val.text() == "1"
        assert _gacha_label_texts(w.g_gold_sections) == [
            "限时独白", "1 条 · 5★ 0 · 4★ 1 · 均 — 抽 · 垫 1"]
        assert w._gacha_visible_sections == ["限时独白"]
    w.close()
    print("PASS gacha empty states and all-time copy")


def test_gacha_english_copy():
    i18n.set_language("en")
    w = None
    try:
        w = new_window()
        with ExitStack() as stack:
            from tasks import gacha
            now = datetime.now()

            def rec(name, typ, ban, color, hours, n):
                return {"name": name, "type": typ, "banner": ban, "color": color, "n": n,
                        "time": (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")}
            store = {"hist": {"uid": "TESTUID", "updated": "2026-12-26 03:04:05", "records": [
                rec("Old Gold", "Character", "限时独白", "gold", 24 * 250, 1),
                rec("Old Blue", "Motif", "限时独白", "blue", 24 * 200, 2),
                rec("New Purple", "Motif", "限时独白", "purple", 1, 1),
                rec("Other Blue", "Motif", "固定独白", "blue", 2, 1),
            ]}}

            def fake_load(path=None):
                return copy.deepcopy(store["hist"])
            stack.enter_context(mock.patch.object(gacha, "load_history", fake_load))
            w.refresh_gacha()

            opts = [(w.g_range.itemText(i), w.g_range.itemData(i))
                    for i in range(w.g_range.count())]
            assert opts == [("Last 180 days", "180"), ("All time", "all")], opts
            assert w.g_range.currentText() == "Last 180 days"
            assert w.g_table_title.text() == "All records (grouped by banner)"
            assert w.g_total.val.text() == "2"
            assert w.g_total.sub.text() == "4 records in save · last 180 days"
            static_texts = [lbl.text() for lbl in w.findChildren(QLabel)]
            assert any(t.startswith("Time range can be Last 180 days or All time;")
                       for t in static_texts)
            assert not any("最多显示近 180 天" in t for t in static_texts)

            w.g_pool_btns["限时独白"].click()
            APP.processEvents()
            assert w.g_pool == "限时独白" and w.g_table_title.text() == "Limited Monologue records"
            assert w.g_total.val.text() == "1" and w.g_table.rowCount() == 1
            assert w.g_pity.val.text() == "2", w.g_pity.val.text()
            assert _gacha_label_texts(w.g_gold_sections) == [
                "Limited Monologue",
                "1 records · 5★ 0 · 4★ 1 · avg — pulls · pity 2"]
            assert w.g_avg.val.text() == "—"
            assert w.g_avg.sub.text() == "No 5★ records in range"
            assert w.g_table.item(0, 2).text() == "Limited Monologue"
            assert w.g_table.item(0, 4).text() == "pity 2"

            w.g_range.setCurrentIndex(w.g_range.findData("all"))
            APP.processEvents()
            assert w.g_range.currentText() == "All time"
            assert w.g_table_title.text() == "Limited Monologue records"
            assert w.g_total.val.text() == "3"
            assert w.g_total.sub.text() == "4 records in save · all time (full history)"
            assert w.g_lbl_info.text() == i18n.tr("更新 {t} · {n} 条",
                                                  t="2026-12-26 03:04", n=3)
            assert w.g_lbl_info.text() == "Updated 2026-12-26 03:04 · 3 records"
            assert w.g_table.rowCount() == 3
            assert [w.g_table.item(r, 4).text() for r in range(3)] == [
                "pity 2", "pity 1", "1 pulls"]
            assert _gacha_label_texts(w.g_gold_sections) == [
                "Limited Monologue",
                "3 records · 5★ 1 · 4★ 1 · avg 3.0 pulls · pity 2"]
            for t in [w.g_total.sub.text(), w.g_lbl_info.text(), w.g_table_title.text()]:
                assert t and "None" not in t and "near " not in t.lower()

            # 英文空状态：不残留中文，不出现 None/all 天。
            store["hist"] = {"uid": "", "updated": "", "records": []}
            w.refresh_gacha()
            assert w.g_total.val.text() == "0"
            assert w.g_total.sub.text() == "0 records in save · all time (full history)"
            assert _gacha_label_texts(w.g_gold_sections) == [
                "No pull records for \"Limited Monologue\" in the full history."]
            assert any(t.startswith("No 4★/5★ records in the current range.")
                       for t in _gacha_label_texts(w.g_high_box))
            w.g_range.setCurrentIndex(w.g_range.findData("180"))
            APP.processEvents()
            assert w.g_total.sub.text() == "0 records in save · last 180 days"
            assert _gacha_label_texts(w.g_gold_sections) == [
                "No pull records for \"Limited Monologue\" in the last 180 days."]
            w.g_range.setCurrentIndex(w.g_range.findData("all"))
            APP.processEvents()
            assert _gacha_label_texts(w.g_gold_sections) == [
                "No pull records for \"Limited Monologue\" in the full history."]
            w.g_pool_btns["all"].click()
            APP.processEvents()
            assert w.g_table_title.text() == "All records (grouped by banner)"
            assert w.g_pity.val.text() == "Per banner"
            assert w.g_total.val.text() == "0" and w.g_table.rowCount() == 0
            assert _gacha_label_texts(w.g_gold_sections) == [
                "No pull records in the full history yet."]
            for bad in ("None", "all days", "last None", "near 0"):
                assert bad not in w.g_total.sub.text()
    finally:
        if w is not None:
            w.close()
        i18n.set_language("zh")
    print("PASS gacha English dynamic copy")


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
    test_gacha_empty_states()
    test_gacha_english_copy()
    test_settings_controls()
    APP.quit()
    print("test_gui_actions_offline OK")


if __name__ == "__main__":
    main()
