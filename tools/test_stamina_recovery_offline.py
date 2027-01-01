"""Offline tests for optional Stabilizer-based stamina recovery.

No game input, no real config, no real ledger: every driver is a deterministic
fake; config/ledger paths are temporary files.  Covers default-off regression,
fixed-target-only policy, caps, all plan modes, target-priority projection at the cap, reserve, read/confirm
failures, daily ledger fail-closed rules, OCR parsing from observed token
shapes, redacted reports, reconciliation and runner/Trainer integration.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks import stamina_cost as scost
from tasks import stamina_plan as sp
from tasks import stamina_recovery as sr
import tasks.runner as runner
import tasks.training as training
from sc import config as scconfig

DAY1 = 1798694400.0   # fixed timestamp; tests never depend on wall clock


def _plan(*entries, reserve=0, on_short="stop", on_fail="stop"):
    return {"version": 1, "entries": list(entries) or [{
        "enabled": True, "category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
        "cost": 60, "mode": "fixed", "runs": 1}], "reserve": reserve,
        "on_short": on_short, "on_fail": on_fail}


def _e(cost=60, runs=1, mode="fixed", enabled=True, kind="实战锻炼", category="日常筹备"):
    return {"enabled": enabled, "category": category, "kind": kind, "stage": "一阶",
            "cost": cost, "mode": mode, "runs": runs}


def _cfg(**kw):
    d = {"enabled": True, "max_per_task": 1, "max_per_day": 1}
    d.update(kw)
    return d


class FakeDriver:
    """Deterministic M-map dialog + B-backpack stock double."""
    def __init__(self, stock=19, stamina=19, gain=60, stock_after=None, post_gain=None,
                 read_inventory=True, open_dialog=True, dialog_fresh=None,
                 dispatched=True, post_inventory=True, variant=None):
        self.stock = stock
        self.stamina = stamina
        self.gain = gain
        self.stock_after = stock_after
        self.post_gain = post_gain
        self.read_ok = read_inventory
        self.open_ok = open_dialog
        self.dialog_fresh = dialog_fresh
        self.dispatched = dispatched
        self.post_inventory = post_inventory
        self.variant = variant
        self.calls = {"read": 0, "open": 0, "cancel": 0, "confirm": 0}
        self.last_dialog_stamina = None

    def read_inventory(self):
        self.calls["read"] += 1
        if self.variant == "read_raises":
            raise RuntimeError("boom")
        if not self.read_ok:
            return {"ok": False, "reason": "inventory_not_open", "stock": None}
        return {"ok": True, "stock": self.stock, "reason": ""}

    def open_dialog(self):
        self.calls["open"] += 1
        if self.variant == "open_raises":
            raise RuntimeError("boom")
        if not self.open_ok:
            return {"ok": False, "reason": "map_stamina_unreadable", "stamina": None}
        self.last_dialog_stamina = self.stamina if self.dialog_fresh is None else self.dialog_fresh
        return {"ok": True, "stamina": self.last_dialog_stamina}

    def cancel_dialog(self):
        self.calls["cancel"] += 1
        return True

    def confirm_use(self, before_stock=None, before_stamina=None):
        self.calls["confirm"] += 1
        if not self.dispatched:
            return {"dispatched": False, "reason": "dialog_not_ready"}
        # Each call models exactly one confirmation.  A test can inject wrong
        # stock/gain outcomes; a naive driver would keep consuming in a loop,
        # so controller's single-confirm stop is verified by call counts.
        real_gain = self.gain if self.post_gain is None else self.post_gain
        self.stamina = min(sr.STAMINA_CAP, before_stamina + real_gain) if real_gain >= 0 else before_stamina + real_gain
        self.stock = max(0, self.stock - 1) if self.stock_after is None else self.stock_after
        return {"dispatched": True, "before_stock": before_stock, "before_stamina": before_stamina,
                "after_stamina": self.stamina,
                "after_stock": self.stock if self.post_inventory else None,
                "reason": "" if self.post_inventory else "post_inventory_failed"}


def _ctl(tmp, cfg, driver):
    return sr.StaminaRecoveryController(cfg, driver=driver, ledger_path_override=str(tmp / "ledger.json"),
                                        now_fn=lambda: DAY1)


def test_config_and_default_regression(tmp):
    assert sr.normalize_config(None) == {"enabled": False, "max_per_task": 1, "max_per_day": 1}
    assert sr.normalize_config({"enabled": "true"})["enabled"] is False
    assert sr.normalize_config({"enabled": 1})["enabled"] is False
    assert sr.normalize_config({"enabled": True, "max_per_task": -5, "max_per_day": 99}) == {
        "enabled": True, "max_per_task": 0, "max_per_day": 10}
    assert sr.normalize_config({"enabled": True, "max_per_task": "bad", "max_per_day": None}) == {
        "enabled": True, "max_per_task": 1, "max_per_day": 1}
    p = _plan(_e())
    d = FakeDriver()
    alloc, rep = sr.StaminaRecoveryController({}, driver=d, ledger_path_override=str(tmp / "x.json")).apply(p, 0)
    assert rep["status"] == "disabled" and rep["attempted"] == 0 and not rep["events"]
    assert d.calls == {"read": 0, "open": 0, "cancel": 0, "confirm": 0}
    assert alloc["planned_runs"] == sp.allocate(p, 0)["planned_runs"] == 0
    assert not os.path.exists(tmp / "x.json")
    old_plan = {"stamina": {"kind": "实战锻炼", "category": "日常筹备", "stage": "一阶", "runs": 1, "cost": 30}}
    assert "恢复道具" not in runner.stamina_expected(old_plan)
    assert sr.verified_recovery_credit(None)["credit"] == 0
    print("PASS default-off normalization / no driver / legacy expectation unchanged")


def test_pure_policy(tmp):
    for mode in ("auto", "auto60"):
        p = _plan(_e(mode=mode, runs=8))
        assert sr.recovery_units_for_progress(p, 0, 10) == {"units": 0, "reason": "no_fixed_target"}
        alloc, rep = _ctl(tmp, _cfg(max_per_task=10, max_per_day=10), FakeDriver(stamina=0)).apply(p, 0)
        assert rep["status"] == "no_fixed_target" and not rep["events"] and alloc["planned_runs"] == 0
    assert sr.recovery_units_for_progress(_plan(), None, 3)["reason"] == "stamina_unknown"
    assert sr.recovery_units_for_progress(_plan(), True, 3)["reason"] == "stamina_unknown"
    assert sr.recovery_units_for_progress(_plan(_e()), 60, 3) == {"units": 0, "reason": "no_gap"}
    assert sr.recovery_units_for_progress(_plan(_e()), 59, 1) == {"units": 1, "reason": ""}
    # need two whole items for one fixed entry: do not burn a single one if only one allowed
    p2 = _plan(_e(cost=60, runs=2))
    assert sr.recovery_units_for_progress(p2, 0, 1) == {"units": 0, "reason": "budget_insufficient"}
    assert sr.recovery_units_for_progress(p2, 0, 2) == {"units": 2, "reason": ""}
    # 目标优先（2027-01-01 未发布修复）：最后一枚把名义 +60 投影到封顶后的有效值；
    # 181/182/239 都能用 1 枚补齐固定 4×60，不再有 overflow_risk 保守拒绝。
    p4 = _plan(_e(cost=60, runs=4))
    assert sr.recovery_units_for_progress(p4, 181, 3) == {"units": 1, "reason": ""}
    assert sr.recovery_units_for_progress(p4, 180, 1) == {"units": 1, "reason": ""}
    assert sr.recovery_units_for_progress(p4, 182, 1) == {"units": 1, "reason": ""}
    assert sr.recovery_units_for_progress(p4, 239, 1) == {"units": 1, "reason": ""}
    assert sr.recovery_units_for_progress(p4, 200, 1) == {"units": 1, "reason": ""}
    assert sr.recovery_units_for_progress(p4, 2, 4) == {"units": 4, "reason": ""}
    assert sr.recovery_units_for_progress(p4, 2, 3) == {"units": 0, "reason": "budget_insufficient"}
    assert sr.recovery_units_for_progress(p4, 240, 1) == {"units": 0, "reason": "no_gap"}
    assert sr.recovery_units_for_progress(p4, 242, 1) == {"units": 0, "reason": "no_gap"}
    # reserve is protected; impossible even at the effective capacity is a distinct reason
    pres = _plan(_e(cost=60, runs=1), reserve=200)
    assert sr.recovery_units_for_progress(pres, 19, 4) == {"units": 0, "reason": "capacity_insufficient"}
    assert sr.recovery_units_for_progress(_plan(_e(cost=60), reserve=100), 150, 1)["units"] == 1
    # mixed: recovery unlocks fixed target but never inflates auto/auto60 plans
    for mode in ("auto", "auto60"):
        mixed = _plan(_e(cost=30, runs=1), _e(cost=30, runs=8, mode=mode))
        base = sp.allocate(mixed, 19)
        alloc, rep = _ctl(tmp, _cfg(max_per_task=2, max_per_day=2), FakeDriver(stamina=19)).apply(mixed, 19, base)
        assert rep["confirmed_uses"] == 1 and rep["status"] == "used", rep
        assert alloc["entries"][0]["planned"] == 1
        assert alloc["entries"][1]["planned"] == base["entries"][1]["planned"] == 0, alloc
        assert alloc["planned_runs"] == 1 and alloc["planned_cost"] == 30
    # fixed target already affordable: no recovery even when autos get nothing extra
    mixed = _plan(_e(cost=30, runs=1), _e(cost=30, runs=8, mode="auto"))
    d = FakeDriver(stamina=30)
    alloc, rep = _ctl(tmp, _cfg(max_per_task=2, max_per_day=2), d).apply(mixed, 30)
    assert rep["status"] == "no_gap" and not d.calls["read"] and alloc["planned_runs"] == 1
    print("PASS target-priority projection / budget-vs-capacity reasons / reserve / auto+auto60 frozen")


def test_single_use_and_accounting(tmp):
    p = _plan(_e(cost=60, runs=1))
    d = FakeDriver(stock=19, stamina=19)
    alloc, rep = _ctl(tmp, _cfg(), d).apply(p, 19)
    assert rep["status"] == "used" and rep["confirmed_uses"] == 1 and rep["attempted"] == 1
    assert rep["restored_total"] == 60 and rep["stock_before"] == 19 and rep["stock_after"] == 18
    ev = rep["events"][0]
    assert ev["before_stamina"] == 19 and ev["after_stamina"] == 79 and ev["observed_gain"] == 60
    assert d.calls == {"read": 1, "open": 1, "cancel": 0, "confirm": 1}
    assert alloc["planned_runs"] == 1 and alloc["planned_cost"] == 60
    v = sr.verified_recovery_credit(rep)
    assert v["credit"] == 60 and v["uses"] == 1 and len(v["events"]) == 1
    led = sr.read_daily_ledger(tmp / "ledger.json", DAY1)
    assert led["attempts"] == 1
    # A second controller the same local day is stopped by the daily ledger.
    d2 = FakeDriver(stock=18, stamina=10)
    _, rep2 = _ctl(tmp, _cfg(max_per_task=3, max_per_day=1), d2).apply(p, 10)
    assert rep2["status"] == "limit_reached" and rep2["reason"] == "daily_limit"
    assert d2.calls["confirm"] == 0 and d2.calls["open"] == 0 and d2.calls["read"] == 0
    # Next natural day gets a fresh budget; task cap still applies within that day.
    c3 = sr.StaminaRecoveryController(_cfg(max_per_task=2, max_per_day=1), driver=FakeDriver(stamina=19),
                                      ledger_path_override=str(tmp / "ledger.json"), now_fn=lambda: DAY1 + 86400)
    _, rep3 = c3.apply(p, 19)
    assert rep3["confirmed_uses"] == 1 and rep3["daily_attempts"] == 1
    # Accounting: opening 19 -> confirmed +60 -> claim -60 leaves 19; old raw delta 0 would fail.
    old = scost.reconcile_stamina_cost(60, [60], 0, evidence=[{"reading": 60, "trusted": True, "expected": 60}])
    assert not old["ok"]
    rec = scost.reconcile_stamina_cost(60, [60], 0, evidence=[{"reading": 60, "trusted": True, "expected": 60}],
                                       recovery_credit=60)
    assert rec["ok"] and rec["mode"] == "ocr" and rec["delta"] == 60
    assert rec["observed_delta"] == 0 and rec["recovery_credit"] == 60 and rec["regen"] == 0
    # Natural +1 during confirm is accepted, but only the item's 60 is credited.
    # reserve 60, need 150 spendable: 179 alone ->119 insufficient; item + natural tick reaches 240 ->180.
    pnat = _plan(_e(cost=30, runs=5), reserve=60)
    dnat = FakeDriver(stock=19, stamina=179, gain=61)
    _, rnat = _ctl(tmp / "nat", _cfg(), dnat).apply(pnat, 179)
    assert rnat["status"] == "used" and rnat["events"][0]["observed_gain"] == 61
    assert sr.verified_recovery_credit(rnat)["credit"] == 60
    print("PASS single item 19->79 / stock -1 / daily ledger / adjusted accounting")


def test_limits_and_multi(tmp):
    # Two fixed entries each cost 60; only one item allowed: use one, finish exactly one target.
    p = _plan(_e(cost=60), _e(cost=60, kind="动机分析"))
    d = FakeDriver(stamina=30, stock=19)
    alloc, rep = _ctl(tmp, _cfg(max_per_task=1, max_per_day=9), d).apply(p, 30)
    assert rep["confirmed_uses"] == 1 and rep["status"] == "partial" and rep["reason"] == "task_limit"
    assert d.calls["confirm"] == 1 and alloc["planned_runs"] == 1 and alloc["planned_cost"] == 60
    assert [r["planned"] for r in alloc["entries"]] == [1, 0]
    # Two items genuinely required for one 2-round fixed entry; cap 2 proves two real confirmations.
    p2 = _plan(_e(cost=60, runs=2))
    d2 = FakeDriver(stamina=0, stock=19)
    alloc2, rep2 = _ctl(tmp / "two", _cfg(max_per_task=2, max_per_day=2), d2).apply(p2, 0)
    assert rep2["confirmed_uses"] == 2 and rep2["restored_total"] == 120
    assert d2.calls["confirm"] == 2 and d2.stock == 17 and d2.stamina == 120
    assert alloc2["planned_runs"] == 2 and alloc2["planned_cost"] == 120
    # max_per_day is the tighter limit and stops before any click.
    d3 = FakeDriver(stamina=0)
    _, rep3 = _ctl(tmp / "zero", _cfg(max_per_task=2, max_per_day=0), d3).apply(p2, 0)
    assert rep3["status"] == "limit_reached" and not rep3["events"] and d3.calls["confirm"] == 0
    # Day already used one; only one left even though task cap allows two.
    ledp = tmp / "half" / "ledger.json"
    ledp.parent.mkdir()
    sr.reserve_daily_attempt(str(ledp), DAY1)
    d4 = FakeDriver(stamina=0, stock=19)
    ctl = sr.StaminaRecoveryController(_cfg(max_per_task=2, max_per_day=2), driver=d4,
                                       ledger_path_override=str(ledp), now_fn=lambda: DAY1)
    _, rep4 = ctl.apply(p, 0)
    assert rep4["confirmed_uses"] == 1 and rep4["status"] == "partial" and d4.calls["confirm"] == 1
    assert sr.read_daily_ledger(str(ledp), DAY1)["attempts"] == 2
    print("PASS per-task / per-day caps, partial uses, two-item genuine need")


def test_failures_fail_closed(tmp):
    p = _plan(_e(cost=60))
    # insufficient stock / unreadable stock / map entry missing: no confirmation.
    for driver, expect in ((FakeDriver(stock=0), "stock_insufficient"),
                           (FakeDriver(stock=5, read_inventory=False), "failed"),
                           (FakeDriver(stock=5, open_dialog=False), "failed")):
        alloc, rep = _ctl(tmp / "pre" / str(expect) / str(id(driver)), _cfg(), driver).apply(p, 19)
        assert rep["status"] == expect and rep["confirmed_uses"] == 0 and driver.calls["confirm"] == 0
        assert alloc["planned_runs"] == 0
        if expect == "stock_insufficient":
            assert driver.calls["open"] == 0 and not rep["error"]
        else:
            assert rep["error"].startswith("recovery_")
        assert sr.verified_recovery_credit(rep)["credit"] == 0
    # Driver throws before confirm: report failed, never confirms, credit zero.
    for variant in ("read_raises", "open_raises"):
        d = FakeDriver(variant=variant)
        _, rep = _ctl(tmp / "raise" / variant, _cfg(), d).apply(p, 19)
        assert rep["status"] == "failed" and rep["attempted"] == 0 and d.calls["confirm"] == 0
        assert len(rep["events"]) == 0
    # Confirm dispatched but inventory unchanged (or wrong restore): hard stop, no retry/credit.
    cases = [dict(stock_after=19, gain=60),       # no stock -1
             dict(stock_after=17, gain=60),       # >1 drop
             dict(stock_after=18, gain=0),        # no restore
             dict(stock_after=18, gain=59),       # wrong +59
             dict(stock_after=18, gain=62),       # too much to be item60+natural1
             dict(stock_after=18, gain=60, post_inventory=False)]
    for i, kw in enumerate(cases):
        d = FakeDriver(**kw)
        alloc, rep = _ctl(tmp / "bad" / str(i), _cfg(max_per_task=3, max_per_day=3), d).apply(p, 19)
        assert rep["status"] == "unverified" and rep["confirmed_uses"] == 0, (kw, rep)
        assert rep["attempted"] == 1 and len(rep["events"]) == 1 and d.calls["confirm"] == 1, kw
        assert rep["error"] == "recovery_confirmation_unverified"
        assert sr.verified_recovery_credit(rep)["credit"] == 0
        assert sr.read_daily_ledger(tmp / "bad" / str(i) / "ledger.json", DAY1)["attempts"] == 1
    # Dispatch itself failed: reserved slot is conservatively retained; zero credit.
    d = FakeDriver(dispatched=False)
    _, rep = _ctl(tmp / "nodispatch", _cfg(max_per_task=3, max_per_day=3), d).apply(p, 19)
    assert rep["status"] == "failed" and rep["attempted"] == 1 and rep["confirmed_uses"] == 0
    assert d.calls["confirm"] == 1
    assert sr.read_daily_ledger(tmp / "nodispatch" / "ledger.json", DAY1)["attempts"] == 1
    # Ledger corrupt or unwritable: fail closed before inventory/dialog/confirm.
    cp = tmp / "corrupt"; cp.mkdir(); (cp / "ledger.json").write_text("{broken", encoding="utf-8")
    d = FakeDriver(stamina=19)
    _, rep = _ctl(cp, _cfg(), d).apply(p, 19)
    assert rep["status"] == "failed" and rep["error"] == "recovery_ledger_invalid" and d.calls["confirm"] == 0
    # Unwritable ledger reservation: simulated atomically failing before click.
    used = {"count": 0}
    orig = sr.reserve_daily_attempt
    def deny(*a, **k):
        used["count"] += 1
        return {"ok": False, "reason": "ledger_write_failed:PermissionError"}
    with mock.patch.object(sr, "reserve_daily_attempt", deny):
        d = FakeDriver(stamina=19)
        _, rep = sr.StaminaRecoveryController(_cfg(), driver=d, ledger_path_override=str(cp / "new" / "x.json"),
                                              now_fn=lambda: DAY1).apply(p, 19)
        assert rep["status"] == "failed" and rep["error"] == "recovery_ledger_unavailable"
        assert d.calls["confirm"] == 0 and d.calls["cancel"] >= 1 and used["count"] == 1
    # Forged/inconsistent evidence never gets accounting credit.
    _, good = _ctl(tmp / "forge", _cfg(), FakeDriver(stamina=19)).apply(p, 19)
    for bad in (None, {}, {"events": "x"},
                {**good, "confirmed_uses": 2}, {**good, "restored_total": 120},
                {**good, "events": [{**good["events"][0], "before_stock": True}]},
                {**good, "events": [{**good["events"][0], "after_stamina": 78}]},
                {**good, "events": [{**good["events"][0], "after_stock": 19}]},
                {**good, "events": [{**good["events"][0], "restored": 120, "restored_total": 120}]}):
        assert sr.verified_recovery_credit(bad)["credit"] == 0, bad
    # Redacted report/log text: no account ids/tokens.
    txt = sr.report_text(good)
    assert "稳定剂 19→18" in txt and "精力 19→79" in txt and "UID" not in txt.upper() and "token" not in txt.lower()
    print("PASS stock/read/map failures, wrong restore/stock, single-click stop, ledger fail-closed, forged credit rejected")


def test_cost_guards_unchanged(tmp):
    p = _plan(_e(cost=60))
    _, rep = _ctl(tmp, _cfg(), FakeDriver(stamina=19)).apply(p, 19)
    credit = sr.verified_recovery_credit(rep)["credit"]
    assert credit == 60
    # raw 19 -> after 19 => raw delta 0; with proven credit => basis delta60.
    ev_ok = [{"reading": 60, "trusted": True, "expected": 60}]
    assert scost.reconcile_stamina_cost(60, [60], 0, evidence=ev_ok, recovery_credit=credit)["ok"]
    # A +60 cannot excuse a missing charge: one item used, but net balance rose by full 60
    # (i.e. no 60 was deducted). Adjusted drop is only 60-60? raw=-60 + 60 = 0 -> fails.
    r = scost.reconcile_stamina_cost(60, [60], -60, evidence=ev_ok, recovery_credit=credit)
    assert not r["ok"] and r["mode"] == "delta_under", r
    # OCR authoritative mismatch still fails even if adjusted delta fits? Legal OCR60 fits here.
    r = scost.reconcile_stamina_cost(60, [30], 0, evidence=[{"reading": 30, "trusted": True, "expected": 60}], recovery_credit=credit)
    # Existing rule: when adjusted physical delta uniquely fits the chosen 60 tier (not OCR 30), delta may override legal OCR.
    assert r["ok"] and r["mode"] == "delta_overrode_ocr" and r["total"] == 60, r
    # If both OCR and adjusted delta point to the cheaper 30 tier while 60 was selected, genuine OCR mismatch stays failed.
    r = scost.reconcile_stamina_cost(60, [30], -30, evidence=[{"reading": 30, "trusted": True, "expected": 60}], recovery_credit=credit)
    assert not r["ok"] and r["mode"] == "ocr_mismatch", r
    # Raw drop30 after a +60 item means an effective 90 charge-basis drop -> over the confirmed 60 fails.
    r = scost.reconcile_stamina_cost(60, [60], 30, evidence=ev_ok, recovery_credit=credit)
    assert not r["ok"] and r["mode"] == "delta_over" and r["adjusted_delta"] == 90, r
    # Balance rose net30 despite the item: adjusted drop30 is short of confirmed60 -> fails, not excused.
    r = scost.reconcile_stamina_cost(60, [60], -30, evidence=ev_ok, recovery_credit=credit)
    assert not r["ok"] and r["mode"] == "delta_under" and r["adjusted_delta"] == 30, r
    # Missing/anomalous OCR keeps its guard; verified recovery supplies net evidence like natural recovery did.
    for bad in ([], [3]):
        r = scost.reconcile_stamina_cost(60, bad, 0, recovery_credit=credit)
        assert r["ok"] and r["mode"] in ("delta_only", "delta_bad_ocr", "delta_missing_ocr"), r
        r = scost.reconcile_stamina_cost(60, bad, -30, recovery_credit=credit)
        assert not r["ok"], r
        r = scost.reconcile_stamina_cost(60, bad, -120, recovery_credit=credit)
        assert not r["ok"], r
    # No credit: raw delta0 against planned60 remains mismatch exactly as before.
    assert not scost.reconcile_stamina_cost(60, [60], 0, evidence=ev_ok)["ok"]
    # Natural regen tolerance is unchanged on top of the adjusted delta.
    r = scost.reconcile_stamina_cost(60, [60], -1, evidence=ev_ok, recovery_credit=credit)
    assert r["ok"] and r["regen"] == 1
    r = scost.reconcile_stamina_cost(60, [60], 15, evidence=ev_ok, recovery_credit=credit)
    assert not r["ok"] and r["mode"] == "delta_over"
    assert scost.reconcile_stamina_cost(60, [], None, recovery_credit=credit)["mode"] == "none_unverified"
    print("PASS OCR/under-overcharge/natural-regen guards preserved with proof-only credit")


def test_runner_and_trainer_integration(tmp):
    # Real Trainer.run loop over a fake Live/controller with a fake UI driver.
    class Live:
        def __init__(self, state):
            self.g = object(); self.state = state; self.log = lambda *a, **k: None
        def text(self):
            st = self.state["stamina"]
            return "召唤马匹 功能轮盘" if st is None else f"召唤马匹 精力 {st}/240"
        def press(self, *a, **k): pass
        def click_text(self, *a, **k): return True
    state = {"stamina": 19, "claims": [], "entered": []}
    def enter(self, **kw):
        self._test_state["entered"].append(dict(kw))
        if kw.get("claim_only"):
            cost = int(kw.get("cost", 0)); self._test_state["stamina"] -= cost; self._test_state["claims"].append(cost)
            self.last_settlement = {"valid_tier": True, "reading": cost, "effective_cost": cost,
                                    "status": "ok", "double_badges": 0, "converted": False}
            self.last_claim_transition = "exit"
            return "claimed"
        return "battle"
    tr = training.Trainer(Live(state), log=lambda *a: None)
    tr._test_state = state
    p = _plan(_e(cost=60))
    drv = FakeDriver(stock=19, stamina=19)
    _drv_confirm = drv.confirm_use
    def _confirm_and_sync(**kw):
        out = _drv_confirm(**kw)
        if out.get("dispatched"):
            state["stamina"] = int(out["after_stamina"])   # game HUD now really shows the restored stamina
        return out
    drv.confirm_use = _confirm_and_sync
    ctl = sr.StaminaRecoveryController(_cfg(), driver=drv,
                                       ledger_path_override=str(tmp / "trainer_ledger.json"), now_fn=lambda: DAY1)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(training.time, "sleep", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(training.Trainer, "enter_battle", enter))
        stack.enter_context(mock.patch.object(training.Trainer, "fight", lambda *a, **k: "finished"))
        stack.enter_context(mock.patch.object(training.Trainer, "leave_battle_to_world", lambda *a, **k: True))
        res = tr.run(plan=copy.deepcopy(p), cost=60, start_stamina=19, recovery=ctl)
    assert state["claims"] == [60] and state["stamina"] == 19
    assert res["claims"] == 1 and res["planned_runs"] == 1 and res["planned_cost"] == 60
    assert res["claimed_costs"] == [60] and res["recovery"]["confirmed_uses"] == 1
    assert res["stamina_after_recovery"] == 79 and res["stamina_before"] == 19
    # Default-off: no controller, no recovery key, old result shape/behaviour unchanged.
    state2 = {"stamina": 60, "claims": [], "entered": []}
    tr2 = training.Trainer(Live(state2), log=lambda *a: None)
    tr2._test_state = state2
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(training.time, "sleep", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(training.Trainer, "enter_battle", enter))
        stack.enter_context(mock.patch.object(training.Trainer, "fight", lambda *a, **k: "finished"))
        stack.enter_context(mock.patch.object(training.Trainer, "leave_battle_to_world", lambda *a, **k: True))
        res_old = tr2.run(plan=copy.deepcopy(p), cost=60, start_stamina=60)
    assert "recovery" not in res_old and res_old["claims"] == 1 and state2["claims"] == [60]
    # DailyRunner with fake hub reads and a mocked real-shaped Trainer result.
    class Ctx:
        def get_game(self): return object()
    emit = []
    daily_off = {"auto": True, "auto_sub": {"stamina": True}, "stamina_plan": _plan(_e(cost=60))}
    daily_on = dict(daily_off, stamina_recovery=_cfg())
    r = runner.DailyRunner(Ctx(), daily_on, log=lambda *a: None, emit=emit.append)
    r._ensure_world = lambda *a, **k: True
    good = copy.deepcopy(res)
    calls = []
    def fake_run_training(*a, **k):
        calls.append(k)
        out = copy.deepcopy(good); out["entries"][0]["status"] = "ok"
        return out
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", lambda *a, **k: Live(state)))
        stack.enter_context(mock.patch.object(training, "run_training", fake_run_training))
        stack.enter_context(mock.patch("tasks.hub.read_stamina", side_effect=[19, 19]))
        r._run_stamina()
    assert calls and calls[0]["recovery"]["enabled"] is True
    out = [e for e in emit if e.get("type") == "result"][-1]
    assert out["status"] == "ok", out
    assert "稳定剂 19→18" in out["actual"] and "道具确认补充 60" in out["actual"] and "可核对净减少 60" in out["actual"]
    assert r._last_recovery_report["confirmed_uses"] == 1 and json.dumps(r._last_recovery_report, ensure_ascii=False)
    # Enabled on runner but result carries no valid events (e.g. tampered/missing): no credit, old strict mismatch remains.
    emit.clear()
    forged = copy.deepcopy(good); forged["recovery"]["events"][0]["after_stock"] = 19; forged["entries"][0]["status"] = "ok"
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", lambda *a, **k: Live(state)))
        stack.enter_context(mock.patch.object(training, "run_training", lambda *a, **k: copy.deepcopy(forged)))
        stack.enter_context(mock.patch("tasks.hub.read_stamina", side_effect=[19, 19]))
        r._run_stamina()
    out = [e for e in emit if e.get("type") == "result"][-1]
    assert out["status"] == "mismatch" and "不抵扣" in out["actual"], out
    # Disabled config: no recovery kw is added and raw delta0 against charge60 stays mismatch.
    emit.clear(); calls.clear()
    r2 = runner.DailyRunner(Ctx(), daily_off, log=lambda *a: None, emit=emit.append)
    r2._ensure_world = lambda *a, **k: True
    no_recovery = copy.deepcopy(good); no_recovery.pop("recovery"); no_recovery.pop("stamina_after_recovery"); no_recovery["entries"][0]["status"] = "ok"
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", lambda *a, **k: Live(state)))
        stack.enter_context(mock.patch.object(training, "run_training", lambda *a, **k: (calls.append(k) or copy.deepcopy(no_recovery))))
        stack.enter_context(mock.patch("tasks.hub.read_stamina", side_effect=[19, 19]))
        r2._run_stamina()
    assert calls and "recovery" not in calls[0]
    out = [e for e in emit if e.get("type") == "result"][-1]
    assert out["status"] == "mismatch", out
    # Hard recovery failure is a failed report, never presented as success.
    emit.clear()
    r4 = runner.DailyRunner(Ctx(), daily_on, log=lambda *a: None, emit=emit.append)
    r4._ensure_world = lambda *a, **k: True
    failres = {"results": ["recovery_inventory_unavailable"], "planned_runs": 0, "planned_cost": 0,
               "claimed_costs": [], "claimed_cost_evidence": [], "entries": [], "stop_reason": "recovery_inventory_unavailable",
               "error": "recovery_inventory_unavailable: inventory_not_open",
               "recovery": {"status": "failed", "error": "recovery_inventory_unavailable", "reason": "inventory_not_open",
                            "events": [], "attempted": 0, "confirmed_uses": 0, "restored_total": 0}}
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", lambda *a, **k: Live(state)))
        stack.enter_context(mock.patch.object(training, "run_training", lambda *a, **k: failres))
        stack.enter_context(mock.patch("tasks.hub.read_stamina", side_effect=[19, 19]))
        r4._run_stamina()
    out = [e for e in emit if e.get("type") == "result"][-1]
    assert out["status"] == "fail" and "库存" not in out["actual"] and "未使用" in out["actual"], out
    print("PASS Trainer real loop with fake driver, default-off shape, runner credit/no-credit/failure")


def test_ocr_parsers_and_redaction(tmp):
    # Shapes observed in the real 1538x870 frames on 2026-12-31 (text/box only).
    inv = [("背包", .99, [87, 29, 35, 23]), ("贵重物", .99, [86, 50, 65, 29]),
           ("稳定剂", .999, [1129, 120, 88, 32]), ("消耗品", .99, [1127, 152, 57, 25]),
           ("x19", .97, [1126, 236, 48, 30]), ("使用后可恢复60点精力。", .999, [1132, 295, 190, 23])]
    s = sr.parse_inventory_state(inv)
    assert s == {"is_inventory": True, "category": "贵重物", "title_ok": True, "desc_ok": True, "stock": 19}, s
    bad = [(t, sc, b) for t, sc, b in inv if t != "稳定剂"] + [("雪酪", .9, [1129, 120, 80, 32])]
    assert not sr.parse_inventory_state(bad)["title_ok"]
    assert sr.parse_inventory_state([(t.replace("60", "80"), sc, b) for t, sc, b in inv])["desc_ok"] is False
    m = sr.parse_map_state([("丰草区", .99, [92, 27, 78, 31]), ("19/240+", .94, [1271, 38, 88, 24])])
    assert m["stamina"] == 19 and m["box"] == [1271.0, 38.0, 88.0, 24.0]
    dlg = [("19/240", .99, [1323, 37, 66, 25]), ("精力补充", .99, [384, 218, 107, 35]),
           ("选择精力补充方式", .99, [450, 268, 130, 26]), ("19", .99, [700, 410, 26, 19]),
           ("消耗1稳定剂补充60精力", .99, [663, 463, 209, 23]), ("取消", 1, [610, 602, 44, 27]),
           ("确认", 1, [886, 602, 42, 26])]
    ds = sr.parse_dialog_state(dlg)
    assert ds["ready"] and ds["phrase"] and ds["stamina"] == 19 and ds["confirm"]["box"][0] == 886
    # wrong currency / wrong amount / stale dialog without controls never ready.
    for bad_dlg in ([(t.replace("稳定剂", "金币"), sc, b) for t, sc, b in dlg],
                    [(t.replace("60", "30"), sc, b) for t, sc, b in dlg],
                    [x for x in dlg if x[0] != "确认"], [x for x in dlg if x[0] not in ("精力补充", "选择精力补充方式")]):
        assert sr.parse_dialog_state(bad_dlg)["ready"] is False
    # Real snapshot function must mask the UID strip and drop UID OCR token.
    import numpy as np
    os.environ["SP_STAMINA_RECOVERY_EVIDENCE"] = str(tmp / "ev")
    class SnapLive:
        def frame(self): return np.full((870, 1538, 3), 30, dtype=np.uint8)
    drv = sr.MapStaminaRecoveryUI(SnapLive())
    drv._last_frame = SnapLive().frame(); drv._last_items = [("UID:123456789", 1, [0, 800, 200, 30]), ("确认", 1, [886, 602, 42, 26])]
    pth = drv._snapshot("redact_test")
    assert pth and Path(pth).exists()
    data = json.loads((tmp / "ev" / "redact_test.json").read_text(encoding="utf-8"))
    assert [x["text"] for x in data] == ["确认"] and "123456789" not in (tmp / "ev" / "redact_test.json").read_text(encoding="utf-8")
    os.environ.pop("SP_STAMINA_RECOVERY_EVIDENCE", None)
    print("PASS OCR identity/effect/dialog parsers; evidence UID redaction")


def test_config_gui_web_isolation(tmp):
    old_path = scconfig.PATH
    try:
        scconfig.PATH = str(tmp / "cfg.json")
        c = scconfig.load()
        assert c["daily"]["stamina_recovery"] == {"enabled": False, "max_per_task": 1, "max_per_day": 1}
        # legacy on-disk file with no new key stays default-off after load
        (tmp / "cfg.json").write_text(json.dumps({"daily": {"auto_sub": {"stamina": True}}}), encoding="utf-8")
        assert scconfig.load()["daily"]["stamina_recovery"]["enabled"] is False
        # explicit malformed does not enable
        (tmp / "cfg.json").write_text(json.dumps({"daily": {"stamina_recovery": {"enabled": "yes", "max_per_task": 99}}}), encoding="utf-8")
        c = scconfig.load(); assert c["daily"]["stamina_recovery"] == {"enabled": False, "max_per_task": 10, "max_per_day": 1}
        (tmp / "cfg.json").write_text(json.dumps({"daily": {"stamina_recovery": {"enabled": True, "max_per_task": 2, "max_per_day": 3}}}), encoding="utf-8")
        c = scconfig.load(); assert c["daily"]["stamina_recovery"] == {"enabled": True, "max_per_task": 2, "max_per_day": 3}
        scconfig.save(c); assert scconfig.load()["daily"]["stamina_recovery"]["max_per_day"] == 3
    finally:
        scconfig.PATH = old_path
    from gui import web_daily_plan as wdp
    old = wdp.plan_from_config({"daily": {}})
    assert old["stamina_recovery"]["enabled"] is False
    legacy_payload = copy.deepcopy(old); legacy_payload.pop("stamina_recovery")
    assert wdp.validate_plan(legacy_payload)["stamina_recovery"]["enabled"] is False
    on = copy.deepcopy(old); on["stamina_recovery"] = {"enabled": True, "max_per_task": 2, "max_per_day": 3}
    assert wdp.validate_plan(on)["stamina_recovery"] == on["stamina_recovery"]
    for field, val in (("enabled", 1), ("max_per_task", 11), ("max_per_task", True), ("max_per_day", -1), ("extra", 1)):
        bad = copy.deepcopy(on); bad["stamina_recovery"][field] = val
        try:
            wdp.validate_plan(bad); raise AssertionError((field, val))
        except wdp.PlanValidationError:
            pass
    print("PASS config roundtrip/legacy-off; web DTO default + strict validation")


def test_two_stage_confirmation_driver(tmp):
    """Observed 2026-12-31 real UI: first 确认 opens a second 兑换次数/确认 frame.

    Offline replay of that flow: the driver must not cancel during fade frames,
    must click the final confirmation exactly once, wait for HUD increase, and
    only then read stock back (19->18). No game input is sent here.
    """
    world = [("Alt", 1, [10, 10, 30, 20]), ("功能轮盘Tab", .99, [100, 750, 130, 24])]
    old_hud = [("25/240+", .99, [1321, 37, 68, 25]), ("丰草区", .99, [92, 27, 78, 31])]
    new_hud = [("85/240+", .99, [1321, 37, 68, 25]), ("丰草区", .99, [92, 27, 78, 31])]
    initial = old_hud + [("精力补充", .99, [386, 221, 105, 31]), ("选择精力补充方式", .99, [450, 268, 131, 26]),
                         ("19", .99, [700, 410, 26, 19]), ("消耗1稳定剂补充60精力", .99, [663, 463, 209, 23]),
                         ("取消", 1, [610, 602, 44, 27]), ("确认", 1, [886, 602, 42, 26])]
    secondary = [("25/240", .99, [1435, 37, 68, 25]), ("精力补充", .99, [460, 253, 106, 34]),
                 ("1/19", .99, [666, 392, 50, 26]), ("60", .99, [881, 395, 20, 17]), ("稳定剂", .99, [642, 423, 62, 25]),
                 ("精力", .99, [842, 423, 44, 27]), ("兑换次数：1", .99, [723, 467, 94, 21]), ("19", .99, [908, 506, 24, 22]),
                 ("取消", 1, [610, 567, 44, 26]), ("确认", 1, [886, 566, 42, 26])]
    inv = [("背包", .99, [87, 29, 35, 23]), ("贵重物", .99, [86, 50, 65, 29]), ("稳定剂", .999, [1129, 120, 88, 32]),
           ("x18", .97, [1126, 236, 48, 30]), ("使用后可恢复60点精力。", .999, [1132, 295, 190, 23])]

    class Fake:
        def __init__(self):
            self.phase = "initial"; self.actions = []; self.frames = 0
        def frame(self): return object()
        def texts(self, frame=None):
            self.frames += 1
            if self.phase == "fade1":
                self.phase = "secondary"; return old_hud
            if self.phase == "fade2":
                self.phase = "reward"; return old_hud
            if self.phase == "post_reward_fade":
                self.phase = "final_map"; return old_hud
            reward = [("已获得", 1, [600, 350, 80, 30]), ("60", 1, [740, 355, 26, 20]), ("点击空白区域关闭", 1, [640, 430, 170, 24])]
            return {"initial": initial, "secondary": secondary, "reward": reward, "final_map": new_hud, "world": world,
                    "inventory": inv}[self.phase]
        def click(self, x, y, *a, **k):
            self.actions.append(("click", round(float(x), 1), round(float(y), 1)))
            if self.phase == "initial" and abs(x - 907) < 2 and abs(y - 615) < 2:
                self.phase = "fade1"
            elif self.phase == "secondary" and abs(x - 907) < 2 and abs(y - 579) < 2:
                self.phase = "fade2"
            elif self.phase == "reward" and abs(x - 300) < 2 and abs(y - 300) < 2:
                self.phase = "post_reward_fade"
        def press(self, key, *a, **k):
            self.actions.append(("press", key))
            if key == "m" and self.phase == "final_map": self.phase = "world"
            if key == "b" and self.phase == "world": self.phase = "inventory"
            elif key == "b" and self.phase == "inventory": self.phase = "world"
    fake = Fake()
    drv = sr.MapStaminaRecoveryUI(fake, sleep=lambda *a: None, evidence_dir="")
    ds = sr.parse_dialog_state(initial)
    assert ds["ready"] and ds["confirm"]["box"] == [886.0, 602.0, 42.0, 26.0]
    out = drv.confirm_use(before_stock=19, before_stamina=25)
    clicks = [a for a in fake.actions if a[0] == "click"]
    assert out["dispatched"] and out["confirm_clicks"] == 2
    assert out["secondary_confirmation_seen"] and out["final_confirmation_clicked"] and out["accepted_hud"]
    assert out["after_stamina"] == 85 and out["after_stock"] == 18 and out["world"] is True
    assert out["reward_obtained_seen"] is True
    assert clicks[:2] == [("click", 907.0, 615.0), ("click", 907.0, 579.0)], clicks
    assert clicks[2:3] == [("click", 300.0, 300.0)], clicks  # exactly one blank click dismisses the non-interactive reward card
    assert clicks[3:] == [("click", float(sr.STOCK_CELL_XY[0]), float(sr.STOCK_CELL_XY[1]))], clicks
    # 2027-01-01: current verified stock cell is (783,421); legacy (668,421) is now a gift box.
    assert sr.STOCK_CELL_XY == (783, 421) and clicks[3:] == [("click", 783.0, 421.0)], clicks
    # stock cell is selected read-only; never the 使用 button
    # Ordering: first click, observation/fade, final click, observation, then map close and backpack read.
    i1 = fake.actions.index(clicks[0]); i2 = fake.actions.index(clicks[1]); im = fake.actions.index(("press", "m"))
    assert i1 < i2 < im and not any(a[0] == "press" and a[1] == "esc" for a in fake.actions)
    # A final-phase frame without HUD increase / final dialog lacks identity: no extra clicks.
    class NeverReady:
        def __init__(self): self.clicks = 0
        def frame(self): return object()
        def texts(self, frame=None):
            return old_hud if self.clicks == 0 else [("精力补充", 1, [384, 218, 107, 35]), ("取消", 1, [610, 602, 44, 27]), ("确认", 1, [886, 602, 42, 26])]
        def click(self, *a, **k): self.clicks += 1
        def press(self, *a, **k): pass
    nr = NeverReady()
    out2 = sr.MapStaminaRecoveryUI(nr, sleep=lambda *a: None).confirm_use(before_stock=19, before_stamina=25)
    assert nr.clicks == 0 and not out2["dispatched"] and out2["reason"] == "dialog_not_ready"
    print("PASS two-stage confirm: no cancel during fade, final click once, HUD gain, stock 18")


def test_native_gui_controls(tmp):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("SP_GUI_TEST", "1")
    os.environ.setdefault("SP_NO_HOTKEY", "1")
    from PySide6.QtWidgets import QApplication
    from sc import i18n
    old_path = scconfig.PATH
    app = QApplication.instance() or QApplication([])
    try:
        scconfig.PATH = str(tmp / "gui_config.json")
        i18n.set_language("zh")
        from gui.qt_app import MainWindow
        scconfig.save(scconfig.load())
        w = MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w, name, None)
            if t is not None:
                t.stop()
        assert w.ck_stamina_recovery.isChecked() is False       # default off in real control
        assert w.sr_max_task.value() == 1 and w.sr_max_day.value() == 1
        assert w.ck_stamina_recovery.isEnabled()                 # auto + stamina enabled by defaults
        w.ck_stamina_recovery.setChecked(True)
        w.sr_max_task.setValue(2)
        w.sr_max_day.setValue(3)
        app.processEvents()
        saved = scconfig.load()["daily"]["stamina_recovery"]
        assert saved == {"enabled": True, "max_per_task": 2, "max_per_day": 3}, saved
        summary = w.tr_plan_summary.text()
        assert "恢复道具开启" in summary and "目标优先" in summary, summary
        assert "溢出风险" not in summary and "容量不足" in summary, summary
        tip = w.ck_stamina_recovery.toolTip()
        assert "目标优先" in tip and "封顶只记实际增量" in tip and "有效入账" in tip, tip
        assert "溢出风险" not in tip, tip
        w.close()
        w2 = MainWindow()
        for name in ("t_status", "t_preview", "t_sched", "t_logs"):
            t = getattr(w2, name, None)
            if t is not None:
                t.stop()
        assert w2.ck_stamina_recovery.isChecked() and w2.sr_max_task.value() == 2 and w2.sr_max_day.value() == 3
        plan = w2._collect_daily_plan()
        assert plan["stamina_recovery"] == saved
        # Gating: turning off the daily parent or stamina item disables recovery controls.
        w2.ck_stamina.setChecked(False); app.processEvents()
        assert not w2.ck_stamina_recovery.isEnabled()
        w2.ck_stamina.setChecked(True); w2.ck_auto.setChecked(False); app.processEvents()
        assert not w2.sr_max_day.isEnabled()
        w2.close(); app.processEvents()
    finally:
        scconfig.PATH = old_path
        i18n.set_language("zh")
    print("PASS native Qt default-off / enable / limits persist / restore / gating (temp config)")


def main():
    with tempfile.TemporaryDirectory(prefix="sp_sr_test_") as d:
        root = Path(d)
        for fn in (test_config_and_default_regression, test_pure_policy, test_single_use_and_accounting,
                   test_limits_and_multi, test_failures_fail_closed, test_cost_guards_unchanged,
                   test_runner_and_trainer_integration, test_ocr_parsers_and_redaction,
                   test_config_gui_web_isolation, test_two_stage_confirmation_driver, test_native_gui_controls):
            sub = root / fn.__name__
            sub.mkdir()
            fn(sub)
    print("test_stamina_recovery_offline OK")


if __name__ == "__main__":
    main()
