# -*- coding: utf-8 -*-
"""Offline unit tests for the daily page plan logic + DailyWebBridge.

Run (Qt Core only, no WebEngine needed):
    <python> tools/test_web_daily_offline.py
All configuration is synthetic and in memory; save_config is injected, so the
real user config.json is never read or written.  No game / task is run.
"""
from __future__ import annotations

import copy
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QCoreApplication, QMetaMethod, QObject, Signal  # noqa: E402

from gui import web_daily_plan as dp  # noqa: E402
from gui.web_daily_bridge import DailyWebBridge, LOG_BATCH_MAX, LOG_RING_MAX, TERMINAL  # noqa: E402
from sc import config, i18n  # noqa: E402
from tasks import runner, stamina_plan as sp  # noqa: E402


class Signals(QObject):
    progress = Signal("QVariant")
    busy = Signal("QVariant")


class FakeController:
    def __init__(self, auto_busy=True, emit_on_run=True):
        self.cfg = {
            "daily": copy.deepcopy(config.DAILY_DEFAULTS),
            "gift_pref": {"mode": "lowest", "preferred": ""},
        }
        self.busy = False
        self.bridge = Signals()
        self.emit_on_run = emit_on_run
        self.calls = []
        self.saved = []
        self.saved_plans = []
        self.fail_save = False
        self.fail_busy = False
        self.stop_calls = []
        self.cleared = 0
        self.native_loaded = 0
        self._log_buf = []

    def save_config(self, cfg):
        if self.fail_save:
            raise OSError("synthetic C:\\secret\\path failure")
        self.saved.append(copy.deepcopy(cfg))

    def _load_daily_into_widgets(self):
        self.native_loaded += 1

    def _begin(self, name, dry):
        self.calls.append((name, dry))
        if self.emit_on_run:
            self.busy = True
            self.bridge.busy.emit(True)

    def do_daily(self):
        self._begin("do_daily", False)

    def do_dry(self):
        self._begin("do_dry", True)

    def request_stop(self, reason="停止按钮"):
        self.stop_calls.append(reason)

    def _clear_status(self):
        self.cleared += 1


def new_bridge(controller=None, **kw):
    c = controller or FakeController()
    kw.setdefault("timer_ms", 60000)
    kw.setdefault("log_timer_ms", 60000)
    b = DailyWebBridge(c, save_config=c.save_config, **kw)
    events = []
    b.run_state.connect(lambda dto: events.append(dto))
    return c, b, events


def is_error(res, code):
    return isinstance(res, dict) and res.get("ok") is False and res.get("error", {}).get("code") == code


def test_pure_defaults_and_migration():
    i18n.set_language("zh")
    p = dp.plan_from_config({})
    assert set(p.keys()) == set(dp.PLAN_KEYS) | set(dp.OPTIONAL_PLAN_KEYS)
    assert p["stamina_recovery"] == {"enabled": False, "max_per_task": 1, "max_per_day": 1}
    assert runner.enabled_items(p) == ["launch", "auto.stamina", "auto.vine", "auto.coffee", "gift",
                                       "reward.estate", "reward.roaming", "hotel"]
    assert p["end_sub"] == {"close_game": False, "close_script": False}
    assert p["stamina_plan"]["entries"] == [{"enabled": True, "category": "日常筹备", "kind": "实战锻炼",
                                             "stage": "一阶", "cost": 30, "mode": "fixed", "runs": 1}]
    assert p["stamina"]["ensure_settings"] is False
    assert p["hotel_cfg"] == {"tier": 1, "tiers": [1], "difficulty": 0, "rooms": 1, "runs": 1,
                              "cap_stop": True, "support_skills": True, "team_mode": "auto", "team": None}
    assert p["schedule"] == {"enabled": False, "time": "08:00"}
    assert p["coffee"] == {"runs": 1, "claims": 1}, p["coffee"]
    # source cfg was not mutated
    assert "daily" not in {}

    # legacy single-dungeon config -> one fixed plan, keep ensure_settings, top gift_pref wins
    legacy = {"daily": {"launch": False, "auto": True, "gift": False,
                        "stamina": {"category": "潜质探索", "kind": "燃烧实验", "stage": "auto",
                                    "runs": 4, "cost": 60, "ensure_settings": True},
                        "hotel_cfg": {"tier": 3, "tiers": [3, 1], "difficulty": 9, "rooms": 3, "runs": 9,
                                      "cap_stop": False, "support_skills": False, "team_mode": "manual",
                                      "team": ["A", "B"]},
                        "vine": {"claims": 99, "role": "unknown-role"}, "coffee": {"claims": -5},
                        "schedule": {"enabled": True, "time": "25:61"}, "gift_pref": {"mode": "bad"}},
              "gift_pref": {"mode": "prefer", "preferred": "  永生花束  "}}
    q = dp.plan_from_config(legacy)
    assert q["launch"] is False and q["gift"] is False and q["auto"] is True
    e = q["stamina_plan"]["entries"]
    assert len(e) == 1 and (e[0]["kind"], e[0]["stage"], e[0]["runs"], e[0]["cost"], e[0]["mode"]) == (
        "燃烧实验", "auto", 4, 60, "fixed"), e
    assert q["stamina"] == {"category": "潜质探索", "kind": "燃烧实验", "stage": "auto", "runs": 4,
                            "cost": 60, "ensure_settings": True}
    assert q["gift_pref"] == {"mode": "prefer", "preferred": "永生花束"}
    assert q["vine"] == {"claims": 10, "role": "红蔷薇"}
    # legacy claims-only daily coffee: the visible count is the number of
    # sessions; 0 was "play one session without claiming".
    assert q["coffee"] == {"runs": 1, "claims": 0}, q["coffee"]
    legacy6 = dp.plan_from_config({"daily": {"coffee": {"claims": 6}}})
    assert legacy6["coffee"] == {"runs": 6, "claims": 6}, legacy6["coffee"]
    legacy3 = dp.plan_from_config({"daily": {"coffee": {"claims": 3}}})
    assert legacy3["coffee"] == {"runs": 3, "claims": 3}, legacy3["coffee"]
    explicit = dp.plan_from_config({"daily": {"coffee": {"runs": 2, "claims": 5}}})
    assert explicit["coffee"] == {"runs": 2, "claims": 5}, explicit["coffee"]
    legacy99 = dp.plan_from_config({"daily": {"coffee": {"claims": 99}}})
    assert legacy99["coffee"] == {"runs": 10, "claims": 10}, legacy99["coffee"]
    # expected text reflects the real number of sessions and the capped budget
    row6 = [r for r in dp.derive(legacy6)["rows"] if r["id"] == "auto.coffee"][0]
    assert "6 次咖啡工坊营业" in row6["expected"] and "最多成功领奖 6 次" in row6["expected"], row6
    row25 = [r for r in dp.derive(explicit)["rows"] if r["id"] == "auto.coffee"][0]
    assert "2 次咖啡工坊营业" in row25["expected"] and "最多成功领奖 2 次" in row25["expected"] \
        and "领奖预算 5 次" in row25["expected"], row25
    assert q["hotel_cfg"]["tiers"] == [1, 3] and q["hotel_cfg"]["tier"] == 1
    assert q["hotel_cfg"]["rooms"] == 12 and q["hotel_cfg"]["difficulty"] == 4 and q["hotel_cfg"]["runs"] == 5
    assert q["hotel_cfg"]["cap_stop"] is False and q["hotel_cfg"]["team_mode"] == "manual"
    assert q["hotel_cfg"]["team"] == ["A", "B"]
    assert q["schedule"] == {"enabled": True, "time": "08:00"}
    # unknown category/kind from a broken config fall back to the first supported choice
    broken = {"daily": {"stamina_plan": {"entries": [{"category": "无此分类", "kind": "无此副本"}],
                                        "reserve": 999, "on_short": "weird", "on_fail": 5}}}
    r = dp.plan_from_config(broken)
    e = r["stamina_plan"]["entries"][0]
    assert e["category"] == "日常筹备" and e["kind"] == "实战锻炼" and e["stage"] == "一阶"
    assert r["stamina_plan"]["reserve"] == 240 and r["stamina_plan"]["on_short"] == "stop"
    # multi-entry plan survives untouched in order; disabled entry kept
    entries = [
        {"enabled": True, "category": "日常筹备", "kind": "实战锻炼", "stage": "一阶", "cost": 30, "mode": "fixed", "runs": 2},
        {"enabled": False, "category": "潜质探索", "kind": "燃烧实验", "stage": "auto", "cost": 60, "mode": "auto", "runs": 8},
    ]
    m = dp.plan_from_config({"daily": {"stamina_plan": {"entries": entries, "reserve": 60, "on_short": "skip", "on_fail": "skip"}}})
    assert m["stamina_plan"]["entries"] == entries and m["stamina_plan"]["reserve"] == 60
    assert m["stamina_plan"]["on_short"] == "skip" and m["stamina_plan"]["on_fail"] == "skip"
    assert dp.derive(m)["stamina_stats"] == {"total": 2, "enabled": 1, "fixed": 1, "auto": 0, "fixed_runs": 2,
                                             "fixed_cost": 60, "reserve": 60, "on_short": "skip", "on_fail": "skip"}
    assert dp.derive(m)["items"][:2] == ["launch", "auto.stamina"]
    assert "保留 60 精力" in dp.derive(m)["rows"][1]["expected"] or "精力计划" in dp.derive(m)["rows"][1]["expected"]


def test_snapshot_save_roundtrip_and_hidden_fields():
    c, b, events = new_bridge()
    c.cfg["daily"] = dp.plan_from_config({"daily": {"hotel_cfg": {"team_mode": "manual", "team": ["A", "B", "C"]}}})
    snap = b.get_snapshot()
    assert snap["ok"] and snap["language"] == "zh" and snap["busy"] is False
    assert snap["plan"]["hotel_cfg"]["team_mode"] == "manual" and snap["plan"]["hotel_cfg"]["team"] == ["A", "B", "C"]
    assert snap["derived"]["items"] == runner.enabled_items(snap["plan"])
    assert len(snap["derived"]["rows"]) == 8 and snap["derived"]["rows"][0]["id"] == "launch"
    assert snap["derived"]["stamina_stats"]["total"] == 1
    assert snap["run"] is None and snap["last_run"] is None and snap["log_next_seq"] == 1
    assert [m["value"] for m in snap["meta"]["roles"]] == ["红蔷薇", "阿芙", "劳伦", "边沁", "尔阁", "库拉蒂"]
    assert [c0["value"] for c0 in snap["meta"]["categories"]] == ["日常筹备", "潜质探索", "行装整顿", "手法积累"]
    assert len(snap["meta"]["categories"][0]["dungeons"]) == 3
    assert snap["meta"]["limits"]["entries_max"] == 24 and snap["meta"]["limits"]["hotel_multi_rooms"] == 12
    # snapshot is a copy
    snap["plan"]["launch"] = "hacked"
    assert c.cfg["daily"]["launch"] is True

    plan = copy.deepcopy(b.get_snapshot()["plan"])
    plan["launch"] = False
    plan["auto_sub"]["vine"] = False
    plan["gift_pref"] = {"mode": "only", "preferred": "  永生花束  "}
    plan["reward_sub"]["estate"] = False
    plan["hotel"] = True
    plan["end_sub"] = {"close_game": True, "close_script": False}
    plan["stamina"]["ensure_settings"] = True
    plan["stamina_plan"]["entries"] = [
        {"enabled": True, "category": "日常筹备", "kind": "动机分析", "stage": "auto", "cost": 60, "mode": "auto", "runs": 8},
        {"enabled": False, "category": "行装整顿", "kind": "狼王的狩猎", "stage": "二阶", "cost": 30, "mode": "fixed", "runs": 3},
    ]
    plan["stamina_plan"]["reserve"] = 240
    plan["stamina_plan"]["on_short"] = "skip"
    plan["stamina_plan"]["on_fail"] = "skip"
    plan["vine"] = {"claims": 0, "role": "尔阁"}
    plan["coffee"] = {"runs": 6, "claims": 10}
    plan["hotel_cfg"].update({"tiers": [3, 2], "tier": 2, "difficulty": 4, "rooms": 5, "runs": 5,
                              "cap_stop": False, "support_skills": False, "team_mode": "auto", "team": ["evil"]})
    plan["schedule"] = {"enabled": True, "time": "23:59"}
    res = b.save_plan(copy.deepcopy(plan))
    assert res["ok"], res
    out = res["plan"]
    # hidden roster fields come from stored config, never from the page
    assert out["hotel_cfg"]["team_mode"] == "manual" and out["hotel_cfg"]["team"] == ["A", "B", "C"], out["hotel_cfg"]
    # multi-tier -> sorted tiers, tier = lowest, rooms forced to 12
    assert out["hotel_cfg"]["tiers"] == [2, 3] and out["hotel_cfg"]["tier"] == 2 and out["hotel_cfg"]["rooms"] == 12
    assert out["gift_pref"] == {"mode": "only", "preferred": "永生花束"}
    assert out["stamina"]["ensure_settings"] is True
    assert out["stamina"]["category"] == "日常筹备" and out["stamina"]["kind"] == "动机分析"
    assert out["stamina"]["runs"] == 8 and out["stamina"]["cost"] == 60 and out["stamina"]["stage"] == "auto"
    assert out["vine"] == {"claims": 0, "role": "尔阁"} and out["coffee"] == {"runs": 6, "claims": 10}
    assert out["schedule"] == {"enabled": True, "time": "23:59"}
    assert out["stamina_plan"]["reserve"] == 240 and out["stamina_plan"]["on_short"] == "skip"
    assert len(c.saved) == 1
    assert c.cfg["daily"] == out and c.cfg["gift_pref"] == out["gift_pref"]
    assert c.native_loaded == 1
    assert res["derived"]["items"] == runner.enabled_items(out)
    assert "auto.vine" not in res["derived"]["items"] and "reward.estate" not in res["derived"]["items"]
    assert "end.close_game" in res["derived"]["items"] and "end.close_script" not in res["derived"]["items"]
    assert b.get_snapshot()["plan"] == out
    # second round-trip from the saved snapshot is identical (stability)
    res2 = b.save_plan(out)
    assert res2["ok"] and res2["plan"] == out
    # errors never expose exception strings/paths and roll back in-memory state
    c.fail_save = True
    before = copy.deepcopy(c.cfg["daily"])
    attempt = copy.deepcopy(out)
    attempt["launch"] = not out["launch"]
    r = b.save_plan(attempt)
    assert r == {"ok": False, "error": {"code": "save_failed"}}, r
    assert c.cfg["daily"] == before and c.cfg["gift_pref"] == out["gift_pref"]
    assert "secret" not in str(r).lower() and "synthetic" not in str(r)
    b.stop()


def test_validation_matrix_and_whitelist():
    c, b, events = new_bridge()
    good = b.get_snapshot()["plan"]
    saved0 = len(c.saved)

    before_cfg = copy.deepcopy(c.cfg)
    def mutate(fn):
        p = copy.deepcopy(good)
        fn(p)
        return p

    cases = [
        ("not_dict", lambda p: p, "plan", "wrong_type", "RAW_LIST"),
        ("unknown_top", mutate(lambda p: p.update({"evil": 1})), "evil", "unknown_field", None),
        ("missing_top", mutate(lambda p: p.pop("hotel")), "hotel", "missing_field", None),
        ("launch_int", mutate(lambda p: p.update({"launch": 1})), "launch", "wrong_type", None),
        ("auto_sub_unknown", mutate(lambda p: p["auto_sub"].update({"x": True})), "auto_sub.x", "unknown_field", None),
        ("gift_mode_bad", mutate(lambda p: p["gift_pref"].update({"mode": "best"})), "gift_pref.mode", "invalid_value", None),
        ("gift_pref_long", mutate(lambda p: p["gift_pref"].update({"preferred": "x" * 81})), "gift_pref.preferred", "too_long", None),
        ("gift_pref_ctrl", mutate(lambda p: p["gift_pref"].update({"preferred": "a\nb"})), "gift_pref.preferred", "control_chars", None),
        ("gift_pref_type", mutate(lambda p: p["gift_pref"].update({"preferred": 5})), "gift_pref.preferred", "wrong_type", None),
        ("end_sub_bool", mutate(lambda p: p["end_sub"].update({"close_game": "yes"})), "end_sub.close_game", "wrong_type", None),
        ("stamina_ensure", mutate(lambda p: p["stamina"].update({"ensure_settings": 1})), "stamina.ensure_settings", "wrong_type", None),
        ("entries_empty", mutate(lambda p: p["stamina_plan"].update({"entries": []})), "stamina_plan.entries", "too_few_entries", None),
        ("entries_25", mutate(lambda p: p["stamina_plan"].update({"entries": [copy.deepcopy(p["stamina_plan"]["entries"][0]) for _ in range(25)]})), "stamina_plan.entries", "too_many_entries", None),
        ("entry_unknown", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"hack": 1})), "stamina_plan.entries[0].hack", "unknown_field", None),
        ("entry_enabled_int", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"enabled": 0})), "stamina_plan.entries[0].enabled", "wrong_type", None),
        ("entry_category", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"category": "不存在"})), "stamina_plan.entries[0].category", "invalid_value", None),
        ("entry_kind_mismatch", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"kind": "燃烧实验"})), "stamina_plan.entries[0].kind", "invalid_value", None),
        ("entry_stage", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"stage": "七阶"})), "stamina_plan.entries[0].stage", "invalid_value", None),
        ("entry_cost", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"cost": 45})), "stamina_plan.entries[0].cost", "invalid_value", None),
        ("entry_mode", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"mode": "smart"})), "stamina_plan.entries[0].mode", "invalid_value", None),
        ("entry_runs_bool", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"runs": True})), "stamina_plan.entries[0].runs", "wrong_type", None),
        ("entry_runs_low", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"runs": 0})), "stamina_plan.entries[0].runs", "out_of_range", None),
        ("entry_runs_high", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"runs": 9})), "stamina_plan.entries[0].runs", "out_of_range", None),
        ("entry_runs_float", mutate(lambda p: p["stamina_plan"]["entries"][0].update({"runs": 1.5})), "stamina_plan.entries[0].runs", "wrong_type", None),
        ("reserve_low", mutate(lambda p: p["stamina_plan"].update({"reserve": -1})), "stamina_plan.reserve", "out_of_range", None),
        ("reserve_high", mutate(lambda p: p["stamina_plan"].update({"reserve": 241})), "stamina_plan.reserve", "out_of_range", None),
        ("on_short", mutate(lambda p: p["stamina_plan"].update({"on_short": "pause"})), "stamina_plan.on_short", "invalid_value", None),
        ("on_fail", mutate(lambda p: p["stamina_plan"].update({"on_fail": 1})), "stamina_plan.on_fail", "wrong_type", None),
        ("plan_version", mutate(lambda p: p["stamina_plan"].update({"version": 2})), "stamina_plan.version", "invalid_value", None),
        ("vine_claims", mutate(lambda p: p["vine"].update({"claims": 11})), "vine.claims", "out_of_range", None),
        ("vine_role", mutate(lambda p: p["vine"].update({"role": "路人"})), "vine.role", "invalid_value", None),
        ("coffee_claims", mutate(lambda p: p["coffee"].update({"claims": -1})), "coffee.claims", "out_of_range", None),
        ("coffee_claims_high", mutate(lambda p: p["coffee"].update({"claims": 11})), "coffee.claims", "out_of_range", None),
        ("coffee_claims_bool", mutate(lambda p: p["coffee"].update({"claims": True})), "coffee.claims", "wrong_type", None),
        ("coffee_runs_low", mutate(lambda p: p["coffee"].update({"runs": -1})), "coffee.runs", "out_of_range", None),
        ("coffee_runs_high", mutate(lambda p: p["coffee"].update({"runs": 11})), "coffee.runs", "out_of_range", None),
        ("coffee_runs_bool", mutate(lambda p: p["coffee"].update({"runs": True})), "coffee.runs", "wrong_type", None),
        ("coffee_runs_float", mutate(lambda p: p["coffee"].update({"runs": 1.5})), "coffee.runs", "wrong_type", None),
        ("coffee_runs_missing", mutate(lambda p: p["coffee"].pop("runs")), "coffee.runs", "missing_field", None),
        ("coffee_claims_missing", mutate(lambda p: p["coffee"].pop("claims")), "coffee.claims", "missing_field", None),
        ("coffee_unknown", mutate(lambda p: p["coffee"].update({"sessions": 2})), "coffee.sessions", "unknown_field", None),
        ("hotel_tiers_empty", mutate(lambda p: p["hotel_cfg"].update({"tiers": [], "tier": 1})), "hotel_cfg.tiers", "invalid_value", None),
        ("hotel_tiers_dup", mutate(lambda p: p["hotel_cfg"].update({"tiers": [1, 1], "tier": 1})), "hotel_cfg.tiers[1]", "invalid_value", None),
        ("hotel_tiers_val", mutate(lambda p: p["hotel_cfg"].update({"tiers": [1, 4], "tier": 1})), "hotel_cfg.tiers[1]", "invalid_value", None),
        ("hotel_tier_mismatch", mutate(lambda p: p["hotel_cfg"].update({"tiers": [2, 3], "tier": 1})), "hotel_cfg.tier", "invalid_value", None),
        ("hotel_diff", mutate(lambda p: p["hotel_cfg"].update({"difficulty": 5})), "hotel_cfg.difficulty", "out_of_range", None),
        ("hotel_rooms", mutate(lambda p: p["hotel_cfg"].update({"rooms": 13})), "hotel_cfg.rooms", "out_of_range", None),
        ("hotel_runs", mutate(lambda p: p["hotel_cfg"].update({"runs": 0})), "hotel_cfg.runs", "out_of_range", None),
        ("hotel_team_missing", mutate(lambda p: p["hotel_cfg"].pop("team")), "hotel_cfg.team", "missing_field", None),
        ("sched_time_fmt", mutate(lambda p: p["schedule"].update({"time": "8:00"})), "schedule.time", "invalid_time", None),
        ("sched_time_h", mutate(lambda p: p["schedule"].update({"time": "24:00"})), "schedule.time", "invalid_time", None),
        ("sched_enabled", mutate(lambda p: p["schedule"].update({"enabled": "yes"})), "schedule.enabled", "wrong_type", None),
    ]
    for name, payload, field, reason, special in cases:
        if special == "RAW_LIST":
            r = b.save_plan([1, 2, 3])
        else:
            r = b.save_plan(payload)
        assert r.get("ok") is False and r["error"]["code"] == "validation_failed", (name, r)
        assert r["error"]["field"] == field and r["error"]["reason"] == reason, (name, field, reason, r)
    assert len(c.saved) == saved0 and c.cfg["daily"] == before_cfg["daily"] and c.cfg["gift_pref"] == before_cfg["gift_pref"], "invalid payload must never be persisted"
    assert c.native_loaded == 0
    # bad controller args are answered gracefully
    assert b.select_all("yes") == {"ok": False, "error": {"code": "invalid_argument"}}
    assert b.select_all(1) == {"ok": False, "error": {"code": "invalid_argument"}}
    assert is_error(b.start_run("nonsense"), "invalid_argument")
    assert is_error(b.start_run(None), "invalid_argument")

    # metaobject exposure whitelist: only our slots/signals (+ Qt infrastructure)
    mo = b.metaObject()
    slot_names = set()
    signal_names = set()
    for i in range(mo.methodOffset(), mo.methodCount()):
        m = mo.method(i)
        name = bytes(m.methodSignature()).decode("utf-8", "replace").split("(")[0]
        if m.methodType() == QMetaMethod.MethodType.Slot:
            slot_names.add(name)
        elif m.methodType() == QMetaMethod.MethodType.Signal:
            signal_names.add(name)
    assert {"get_snapshot", "save_plan", "select_all", "start_run", "request_stop", "clear_status", "get_logs"} <= slot_names
    for forbidden in ("eval", "exec", "run_shell", "read_file", "write_file", "get_config", "set_config", "deleteLater"):
        assert forbidden not in slot_names, forbidden
    assert {"run_state", "log_batch"} <= signal_names
    # Python-side helpers (_persist, _flush_logs, append_log) are not Qt slots; only the 7 slots + deleteLater exist
    assert slot_names == {"get_snapshot", "save_plan", "select_all", "start_run", "request_stop", "clear_status", "get_logs"}, slot_names
    b.stop()


def test_select_all_matches_native_and_busy_rules():
    c, b, events = new_bridge()
    r = b.select_all(True)
    assert r["ok"], r
    p = r["plan"]
    for k in ("launch", "auto", "gift", "reward", "hotel", "end"):
        assert p[k] is True, k
    assert p["auto_sub"] == {"mail": True, "stamina": True, "vine": True, "coffee": True}
    assert p["reward_sub"] == {"estate": True, "roaming": True}
    # native _set_all_daily(True) also ticks close game / close script (the page warns about it)
    assert p["end_sub"] == {"close_game": True, "close_script": True}
    assert runner.enabled_items(p)[-2:] == ["end.close_game", "end.close_script"]
    assert len(runner.enabled_items(p)) == 11
    # plan rules untouched by select all
    assert p["stamina_plan"] == dp.plan_from_config(c.cfg)["stamina_plan"]
    assert c.cfg["daily"] == p
    assert b.get_snapshot()["derived"]["items"][-2:] == ["end.close_game", "end.close_script"]
    r = b.select_all(False)
    assert r["ok"] and runner.enabled_items(r["plan"]) == []
    assert r["plan"]["auto_sub"] == {"mail": False, "stamina": False, "vine": False, "coffee": False}
    assert r["plan"]["end_sub"] == {"close_game": False, "close_script": False}
    assert r["derived"]["rows"] == [] and r["derived"]["items"] == []
    # start_run with nothing enabled -> no_steps and controller not called
    before = len(c.calls)
    assert b.start_run("run") == {"ok": False, "error": {"code": "no_steps"}}
    assert b.start_run("dry") == {"ok": False, "error": {"code": "no_steps"}}
    assert len(c.calls) == before
    # save callback failure -> save_failed, config rolled back
    c.fail_save = True
    old = copy.deepcopy(c.cfg["daily"])
    r2 = b.save_plan(r["plan"])
    assert r2 == {"ok": False, "error": {"code": "save_failed"}}
    assert c.cfg["daily"] == old
    c.fail_save = False
    # all on again for following tests
    assert b.select_all(True)["ok"]
    b.stop()


def test_run_lifecycle_progress_status_and_stop():
    c, b, events = new_bridge()
    snap = b.get_snapshot()
    r = b.start_run("run")
    assert r["ok"] and r["accepted"] and r["request_id"] == 1, r
    assert r["busy"] is True and r["run"]["phase"] == "running" and r["run"]["total"] == 8
    assert r["run"]["rows"][0]["status"] == "pending" and c.calls == [("do_daily", False)]
    # duplicate submission + editing are blocked while busy/running
    assert b.start_run("run") == {"ok": False, "error": {"code": "busy"}}
    assert b.start_run("dry") == {"ok": False, "error": {"code": "busy"}}
    assert b.save_plan(snap["plan"]) == {"ok": False, "error": {"code": "busy"}}
    assert b.select_all(False) == {"ok": False, "error": {"code": "busy"}}
    assert b.clear_status() == {"ok": False, "error": {"code": "busy"}}

    # events flow
    b._on_progress_signal({"type": "start", "id": "launch", "title": "启动游戏"})
    assert b._run["rows"][0]["status"] == "running" and b._run["current"] == "launch"
    b._on_progress_signal({"type": "result", "id": "launch", "status": "ok", "actual": "游戏已在世界", "detail": ""})
    assert b._run["rows"][0]["status"] == "ok" and b._run["counts"]["ok"] == 1 and b._run["completed"] == 1
    b._on_progress_signal({"type": "start", "id": "hotel", "title": "希尔伯特旅馆"})
    n_before = len(events)
    b._on_progress_signal({"type": "update", "id": "hotel", "detail": "已通关 3/12 间"})
    # update events coalesce (latest-wins) until the throttling timer flushes
    assert b._run["rows"][-1]["actual"] == "已通关 3/12 间"
    assert len(events) == n_before
    b._on_progress_signal({"type": "update", "id": "hotel", "detail": "已通关 5/12 间"})
    b._flush_run_updates()
    assert len(events) == n_before + 1 and events[-1]["run"]["rows"][-1]["actual"] == "已通关 5/12 间"
    b._on_progress_signal({"type": "result", "id": "hotel", "status": "mismatch", "actual": "每周积分 2390→2390",
                           "detail": "结算后每周积分没有增加"})
    assert b._run["rows"][-1]["status"] == "mismatch" and b._run["rows"][-1]["detail"] == "结算后每周积分没有增加"
    # unknown ids/statuses are tolerated without corrupting state
    b._on_progress_signal({"type": "result", "id": "nope", "status": "ok", "actual": "x"})
    b._on_progress_signal({"type": "update", "id": "hotel", "detail": "late update after result ignored"})
    assert b._run["rows"][-1]["actual"] == "每周积分 2390→2390"
    # finish: report path is reduced to a basename, last_run recorded, no directories leak
    b._on_progress_signal({"type": "done", "ok": False, "summary": "1 项不符", "elapsed": 12.34,
                           "report_path": r"C:\Users\secret\silverpalace\logs\daily_20261226_081500.md",
                           "close_script": False})
    run = b._run
    assert run["phase"] == "finished" and run["ok"] is False and run["completed"] == 2
    assert run["counts"]["ok"] == 1 and run["counts"]["mismatch"] == 1
    assert run["report_name"] == "daily_20261226_081500.md" and "Users" not in str(events[-1])
    assert b.get_snapshot()["last_run"]["report_name"] == "daily_20261226_081500.md"
    # busy False after done keeps finished state and unlocks editing
    c.busy = False
    c.bridge.busy.emit(False)
    assert b._run["phase"] == "finished" and b._busy is False
    assert b.get_snapshot()["busy"] is False
    r = b.save_plan(snap["plan"])
    assert r["ok"], r
    # clear_status only clears the table, last run stays
    r = b.clear_status()
    assert r["ok"] and r["run"] is None and c.cleared == 1
    assert b.get_snapshot()["run"] is None and b.get_snapshot()["last_run"]["phase"] == "finished"
    assert is_error(b.request_stop(), "not_running")
    # a fresh run starts cleanly and can be safely stopped
    r = b.start_run("dry")
    assert r["ok"] and r["run"]["mode"] == "dry" and r["run"]["id"] == 2
    assert c.calls[-1] == ("do_dry", True)
    b._on_progress_signal({"type": "start", "id": "launch", "title": "启动游戏"})
    c.busy = True
    c.bridge.busy.emit(True)
    st = b.request_stop()
    assert st["ok"] and st["already"] is False and b._run["phase"] == "stopping" and c.stop_calls == ["停止按钮"]
    assert b.start_run("run") == {"ok": False, "error": {"code": "busy"}}
    again = b.request_stop()
    assert again["ok"] and again["already"] is True and c.stop_calls == ["停止按钮"]
    c.busy = False
    c.bridge.busy.emit(False)
    assert b._run["phase"] == "stopped" and b._run["rows"][0]["status"] == "stopped" and b._run["ok"] is False
    assert b.get_snapshot()["last_run"]["phase"] == "stopped"
    # stopped rows are not counted as completed terminal statuses
    assert b._run["completed"] == 0
    # dry-run planned results flip mode to dry and count under planned
    b.clear_status()
    r = b.start_run("dry")
    c.busy = True
    c.bridge.busy.emit(True)
    for rid in ("launch", "auto.stamina", "hotel"):
        b._on_progress_signal({"type": "result", "id": rid, "status": "planned", "actual": "干跑"})
    b._on_progress_signal({"type": "done", "ok": True, "summary": "干跑 3 项", "elapsed": 0.2, "report_path": "", "close_script": False})
    assert b._run["ok"] is True and b._run["counts"]["planned"] == 3 and b._run["mode"] == "dry" and b._run["dry"] is True
    assert b._run["report_name"] is None and b._run["completed"] == 3
    c.busy = False
    c.bridge.busy.emit(False)
    b.stop()


def test_external_run_not_started_and_stop_failure():
    # (1) unsupported / not-started controller
    c, b, events = new_bridge(FakeController(emit_on_run=False))
    r = b.start_run("run")
    assert r == {"ok": False, "error": {"code": "not_started"}}, r
    assert b._run is None and b._busy is False
    # hook return dict accepted keeps "starting" until real events arrive
    c.daily_start = lambda plan, dry: {"accepted": True}
    r = b.start_run("run")
    assert r["ok"] and r["run"]["phase"] == "starting"
    # progress/start events can arrive without an extra busy signal
    b._on_progress_signal({"type": "start", "id": "launch"})
    assert b._run["phase"] == "running"  # first progress/start promotes the optimistic starting state
    c.bridge.busy.emit(True)
    assert b._run["phase"] == "running"
    b._on_progress_signal({"type": "done", "ok": True, "summary": "完成 1 项", "elapsed": 1, "report_path": "", "close_script": False})
    c.bridge.busy.emit(False)
    assert b._run["phase"] == "finished" and b._run["ok"] is True
    # (2) hook raising -> start_failed
    c2, b2, ev2 = new_bridge(FakeController(emit_on_run=False))

    def boom(plan, dry):
        raise RuntimeError("C:\\secret\\should-not-leak")

    c2.daily_start = boom
    r = b2.start_run("dry")
    assert r == {"ok": False, "error": {"code": "start_failed"}} and "secret" not in str(r)
    assert b2._run is None
    # (3) stop failure restores phase and allows retry
    c3, b3, ev3 = new_bridge()
    r = b3.start_run("run")
    c3.bridge.progress.emit({"type": "start", "id": "launch"})

    def bad_stop(reason):
        raise RuntimeError("synthetic stop failure")

    c3.request_stop = bad_stop
    r = b3.request_stop()
    assert r == {"ok": False, "error": {"code": "stop_failed"}}
    assert b3._run["phase"] == "running" and b3._stop_sent is False
    c3.busy = False
    c3.bridge.busy.emit(False)
    assert b3._run["phase"] == "ended" and b3._run["ok"] is False
    b.stop(); b2.stop(); b3.stop()
    # (4) external native F5-like run: progress arrives without start_run
    c4 = FakeController(emit_on_run=False)
    b4 = DailyWebBridge(c4, timer_ms=60000, log_timer_ms=60000, save_config=c4.save_config)
    got = []
    b4.run_state.connect(lambda d: got.append(d))
    c4.bridge.busy.emit(True)
    c4.bridge.progress.emit({"type": "plan", "items": []})
    c4.bridge.progress.emit({"type": "start", "id": "launch", "title": "Launch"})
    assert b4._run is not None and b4._run["id"] == 1 and b4._run["phase"] == "running" and b4._busy is True
    c4.bridge.progress.emit({"type": "result", "id": "launch", "status": "ok", "actual": "ok"})
    c4.bridge.progress.emit({"type": "done", "ok": True, "summary": "done", "elapsed": 0.5, "report_path": "", "close_script": True})
    assert b4._run["phase"] == "finished" and b4._run["close_script"] is True and b4._run["ok"] is True
    c4.bridge.busy.emit(False)
    assert b4._busy is False and b4._run["phase"] == "finished"
    b4.stop()


def test_log_ring_batches_truncation_and_i18n():
    c, b, events = new_bridge()
    b.seed_logs([("09:00:00", "ok", "seed one"), ("09:00:01", "weird", "seed two")])
    assert b.get_logs(0, 10)["records"] == [[1, "09:00:00", "ok", "seed one"], [2, "09:00:01", "info", "seed two"]]
    b._flush_logs()
    assert events == []  # seeded history is not re-emitted as live
    batches = []
    b.log_batch.connect(lambda d: batches.append(d))
    for i in range(260):
        b.append_log("09:10:00", ("info", "ok", "warn", "err", "custom")[i % 5], f"line {i}" + ("x" * 5000 if i == 7 else ""))
    b._flush_logs()
    assert len(batches) == 3 and all(len(x["records"]) <= LOG_BATCH_MAX for x in batches)
    flat = [r for x in batches for r in x["records"]]
    assert len(flat) == 260 and flat[0][0] == 3 and flat[-1][0] == 262
    assert flat[4][2] == "info"  # unknown level normalised
    long_rec = next(r for r in flat if r[0] == 10)
    assert len(long_rec[3]) == 4002 and long_rec[3].endswith(" …")
    page = b.get_logs(0, 500)
    assert page["ok"] and len(page["records"]) == 262 and page["records"][0][0] == 1 and page["records"][-1][0] == 262
    assert page["has_more"] is False and page["next_seq"] == 263
    # fill beyond ring max
    for i in range(400):
        b.append_log("09:11:00", "info", f"overflow {i}")
    b._flush_logs()
    page = b.get_logs(0, 500)
    assert len(page["records"]) == LOG_RING_MAX and page["records"][-1][0] == 662 and page["records"][0][0] == 163
    assert page["dropped_before_first"] == 162
    p1 = b.get_logs(0, 100)
    assert len(p1["records"]) == 100 and p1["has_more"] is True and p1["records"][-1][0] == 262
    p2 = b.get_logs(p1["next_after"], 100)
    assert p2["records"][0][0] == 263
    assert b.get_logs(9999, 10)["records"] == []
    for bad in ([-1, 10], [0, 0], [0, 501], ["a", 10], [0, True], [1.5, 10], [None, 10]):
        assert b.get_logs(*bad) == {"ok": False, "error": {"code": "invalid_argument"}}, bad
    # i18n: language + labels resolved through sc.i18n (catalog); restore zh afterwards
    old = i18n.current()
    try:
        i18n.set_language("en")
        snap = b.get_snapshot()
        assert snap["language"] == "en"
        labels = {r["value"]: r["label"] for r in snap["meta"]["roles"]}
        assert labels["红蔷薇"] == "Red Rose" and labels["尔阁"] == "Argos", labels
        assert snap["derived"]["rows"][0]["title"] not in ("", None)
    finally:
        i18n.set_language(old)
    assert b.get_snapshot()["language"] == "zh"
    b.stop()


def main():
    app = QCoreApplication.instance() or QCoreApplication([])
    i18n.set_language("zh")
    tests = [test_pure_defaults_and_migration, test_snapshot_save_roundtrip_and_hidden_fields,
             test_validation_matrix_and_whitelist, test_select_all_matches_native_and_busy_rules,
             test_run_lifecycle_progress_status_and_stop, test_external_run_not_started_and_stop_failure,
             test_log_ring_batches_truncation_and_i18n]
    for fn in tests:
        fn()
        print("PASS", fn.__name__)
    print("test_web_daily_offline OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
