"""Offline regression for the 2027-01-01 "fill the explicit target first" fix.

Pure synthetic fakes + temporary config/ledger only. No game input, no real config,
no real ledger, no real stabilizer. Covers the fixed-target policy matrix at the
240 cap, distinct budget/capacity/unknown/no-target/no-gap reasons, A/B/C arrival
outcomes and effective-credit recomputation, forged reports, report wording, and
a real Trainer.run + DailyRunner._run_stamina simulation of raw 2 -> four items ->
240 with credits 60+60+60+58=238.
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

DAY1 = 1798694400.0


def _e(cost=60, runs=1, mode="fixed", enabled=True, kind="实战锻炼", category="日常筹备"):
    return {"enabled": enabled, "category": category, "kind": kind, "stage": "一阶",
            "cost": cost, "mode": mode, "runs": runs}


def _plan(*entries, reserve=0, on_short="stop", on_fail="stop"):
    return {"version": 1, "entries": list(entries), "reserve": reserve,
            "on_short": on_short, "on_fail": on_fail}


def _cfg(**kw):
    d = {"enabled": True, "max_per_task": 1, "max_per_day": 1}
    d.update(kw)
    return d


class SimDriver:
    """Deterministic fake for A (overflow) / B (cap) / C or bad arrival outcomes.

    Modes per confirmation:
      B               item +60 capped at 240, stock -1   (raw 182 -> 240, gain 58)
      A               item +60 without a cap, stock -1    (raw 182 -> 242, gain 60)
      gain:N          stock -1, stamina increases by N (no 240 cap)
      C_no_stock      click dispatched but stock and stamina unchanged
      C_stock_only    stock -1 but stamina unchanged (bad arrival)
    dispatch_false makes confirm_use report not dispatched. open_overrides maps
    the 1-based open_dialog call to a fresh reading; next_stamina_after maps the
    1-based confirmation to a later natural/external stamina value for the next
    fresh read.
    """

    def __init__(self, stock=20, stamina=2, behavior="B", modes=None, dispatched=True,
                 read_ok=True, open_ok=True, post_inventory=True,
                 open_overrides=None, next_stamina_after=None):
        self.stock = int(stock)
        self.stamina = int(stamina)
        self.behavior = behavior
        self.modes = list(modes) if modes is not None else None
        self.dispatched = bool(dispatched)
        self.read_ok = bool(read_ok)
        self.open_ok = bool(open_ok)
        self.post_inventory = bool(post_inventory)
        self.open_overrides = {int(k): int(v) for k, v in (open_overrides or {}).items()}
        self.next_stamina_after = {int(k): int(v) for k, v in (next_stamina_after or {}).items()}
        self.calls = {"read": 0, "open": 0, "cancel": 0, "confirm": 0}
        self.seen_open = []
        self.confirm_before = []
        self.outcomes = []

    def read_inventory(self):
        self.calls["read"] += 1
        if not self.read_ok:
            return {"ok": False, "stock": None, "reason": "inventory_not_open"}
        return {"ok": True, "stock": self.stock, "reason": ""}

    def open_dialog(self):
        self.calls["open"] += 1
        if not self.open_ok:
            return {"ok": False, "stamina": None, "reason": "map_stamina_unreadable"}
        idx = self.calls["open"]
        if idx in self.open_overrides:
            self.stamina = int(self.open_overrides[idx])
        self.seen_open.append(self.stamina)
        return {"ok": True, "stamina": self.stamina, "reason": ""}

    def cancel_dialog(self):
        self.calls["cancel"] += 1
        return True

    def _mode(self, idx):
        if self.modes is not None and idx <= len(self.modes):
            return self.modes[idx - 1]
        return self.behavior

    def confirm_use(self, before_stock=None, before_stamina=None):
        self.calls["confirm"] += 1
        idx = self.calls["confirm"]
        self.confirm_before.append(before_stamina)
        if not self.dispatched:
            out = {"dispatched": False, "reason": "dialog_not_ready"}
            self.outcomes.append(out)
            return out
        mode = self._mode(idx)
        before = int(before_stamina)
        if mode == "B":
            after, drop = min(sr.STAMINA_CAP, before + sr.RESTORE_PER_USE), 1
        elif mode == "A":
            after, drop = before + sr.RESTORE_PER_USE, 1
        elif str(mode).startswith("gain:"):
            after, drop = before + int(str(mode).split(":", 1)[1]), 1
        elif mode == "C_no_stock":
            after, drop = before, 0
        elif mode == "C_stock_only":
            after, drop = before, 1
        else:
            raise AssertionError("unknown simulated mode: %r" % (mode,))
        self.stamina = int(after)
        if drop:
            self.stock = max(0, self.stock - drop)
        out = {"dispatched": True, "before_stock": before_stock, "before_stamina": before,
               "after_stamina": after,
               "after_stock": self.stock if self.post_inventory else None,
               "reason": "" if self.post_inventory else "post_inventory_failed",
               "confirm_clicks": 2, "secondary_confirmation_seen": True,
               "accepted_hud": True, "reward_obtained_seen": True}
        self.outcomes.append(out)
        if idx in self.next_stamina_after:
            self.stamina = int(self.next_stamina_after[idx])
        return out


def _ctl(tmp, cfg, driver):
    return sr.StaminaRecoveryController(cfg, driver=driver,
                                        ledger_path_override=str(tmp / "ledger.json"),
                                        now_fn=lambda: DAY1)


def _make(before, after, before_stock=20, after_stock=19, dispatched=True, **extra):
    outcome = {"dispatched": dispatched, "before_stock": before_stock,
               "before_stamina": before, "after_stock": after_stock,
               "after_stamina": after, "reason": ""}
    outcome.update(extra)
    return sr.StaminaRecoveryController._make_event(outcome, 1, before_stock, before)


def _report(events, uses=None, total=None):
    if uses is None:
        uses = sum(1 for e in events if isinstance(e, dict) and e.get("confirmed") is True)
    if total is None:
        total = sum(e.get("restored", 0) for e in events
                    if isinstance(e, dict) and e.get("confirmed") is True)
    return {"events": events, "confirmed_uses": uses, "restored_total": total}


P4 = _plan(_e(cost=60, runs=4))


def test_policy_matrix_at_cap(tmp):
    cases = [
        (2, 4, 4, ""), (2, 3, 0, "budget_insufficient"),
        (181, 1, 1, ""), (182, 1, 1, ""), (239, 1, 1, ""), (180, 1, 1, ""),
        (59, 3, 0, "budget_insufficient"), (59, 4, 4, ""),
        (0, 4, 4, ""), (60, 3, 3, ""), (120, 2, 2, ""),
        (120, 1, 0, "budget_insufficient"), (179, 1, 0, "budget_insufficient"),
        (179, 2, 2, ""), (100, 1, 0, "budget_insufficient"), (100, 3, 3, ""),
        (240, 1, 0, "no_gap"), (242, 1, 0, "no_gap"),
        (2, 0, 0, "budget_insufficient"), (2, -1, 0, "budget_insufficient"),
    ]
    for raw, mx, units, reason in cases:
        got = sr.recovery_units_for_progress(P4, raw, mx)
        assert got == {"units": units, "reason": reason}, (raw, mx, got)
    p2 = _plan(_e(cost=60, runs=2))
    assert sr.recovery_units_for_progress(p2, 0, 1) == {"units": 0, "reason": "budget_insufficient"}
    assert sr.recovery_units_for_progress(p2, 0, 2) == {"units": 2, "reason": ""}
    assert sr.recovery_units_for_progress(p2, 0, 3) == {"units": 2, "reason": ""}
    assert sr.recovery_units_for_progress(P4, None, 4)["reason"] == "stamina_unknown"
    assert sr.recovery_units_for_progress(P4, True, 4)["reason"] == "stamina_unknown"
    assert sr.recovery_units_for_progress(P4, "bad", 4)["reason"] == "stamina_unknown"
    print("PASS fill policy matrix: target-priority projection includes the last capped item")


def test_reasons_reserve_multi_and_auto_frozen(tmp):
    # Capacity still insufficient even after projecting to the 240 cap.
    assert sr.recovery_units_for_progress(_plan(_e(cost=60, runs=5)), 0, 4) == {
        "units": 0, "reason": "capacity_insufficient"}
    assert sr.recovery_units_for_progress(_plan(_e(cost=60, runs=5)), 242, 10) == {
        "units": 0, "reason": "capacity_insufficient"}
    assert sr.recovery_units_for_progress(_plan(_e(cost=60, runs=1), reserve=200), 19, 4) == {
        "units": 0, "reason": "capacity_insufficient"}
    assert sr.recovery_units_for_progress(_plan(_e(cost=60, runs=1), reserve=200), 240, 4) == {
        "units": 0, "reason": "capacity_insufficient"}
    assert sr.recovery_units_for_progress(_plan(_e(cost=60, runs=4), reserve=40), 2, 4) == {
        "units": 0, "reason": "capacity_insufficient"}
    # Reserve is protected but still allows a projected-effective fill when reachable.
    assert sr.recovery_units_for_progress(_plan(_e(cost=60, runs=1), reserve=100), 150, 1) == {
        "units": 1, "reason": ""}
    # auto / auto60 never create a usage reason; disabled fixed rows do not count.
    for mode in ("auto", "auto60"):
        only_auto = _plan(_e(mode=mode, runs=8))
        assert sr.recovery_units_for_progress(only_auto, 0, 10) == {
            "units": 0, "reason": "no_fixed_target"}
        d = SimDriver(stamina=0)
        _, rep = _ctl(tmp / ("only_" + mode), _cfg(max_per_task=10, max_per_day=10), d).apply(only_auto, 0)
        assert rep["status"] == "no_fixed_target" and d.calls["confirm"] == 0
        assert d.calls["read"] == 0 and d.calls["open"] == 0
    mixed_disabled = _plan(_e(mode="fixed", enabled=False), _e(mode="auto", runs=8))
    assert sr.recovery_units_for_progress(mixed_disabled, 0, 10) == {
        "units": 0, "reason": "no_fixed_target"}
    # Multiple fixed rows keep allocate() priority/original semantics: the first
    # explicit fixed row is unlocked by the minimal one item here.
    multi = _plan(_e(cost=30, runs=1), _e(cost=60, runs=1, kind="动机分析"))
    assert sr.recovery_units_for_progress(multi, 0, 1) == {"units": 1, "reason": ""}
    alloc60 = sp.allocate(sp.normalize_plan(multi), 60)
    assert [r["planned"] for r in alloc60["entries"]] == [1, 0], alloc60
    # A fixed row plus auto entries: recovery is justified only by the fixed row,
    # and auto/auto60 baselines stay frozen in the merged allocation.
    for mode in ("auto", "auto60"):
        mixed = _plan(_e(cost=30, runs=1), _e(cost=30, runs=8, mode=mode))
        base = sp.allocate(sp.normalize_plan(mixed), 0)
        assert base["entries"][1]["planned"] == 0
        d = SimDriver(stock=20, stamina=0)
        alloc, rep = _ctl(tmp / ("mixed_" + mode), _cfg(max_per_task=1, max_per_day=1), d).apply(mixed, 0, base)
        assert rep["status"] == "used" and rep["confirmed_uses"] == 1, rep
        assert alloc["entries"][0]["planned"] == 1
        assert alloc["entries"][1]["planned"] == base["entries"][1]["planned"] == 0
        assert d.calls["confirm"] == 1
    # Controller statuses distinguish "quota too small" from "even the cap is not enough".
    d = SimDriver(stamina=2)
    alloc, rep = _ctl(tmp / "budget", _cfg(max_per_task=3, max_per_day=3), d).apply(P4, 2)
    assert rep["status"] == "budget_insufficient" and rep["reason"] == "budget_insufficient"
    assert rep["confirmed_uses"] == 0 and rep["events"] == [] and rep["error"] == ""
    assert d.calls == {"read": 0, "open": 0, "cancel": 0, "confirm": 0}, d.calls
    assert not (tmp / "budget" / "ledger.json").exists()
    assert "剩余使用额度不足" in rep["summary"] and "容量上限" not in rep["summary"]
    d = SimDriver(stamina=0)
    alloc, rep = _ctl(tmp / "capacity", _cfg(max_per_task=4, max_per_day=4), d).apply(
        _plan(_e(cost=60, runs=5)), 0)
    assert rep["status"] == "capacity_insufficient" and rep["reason"] == "capacity_insufficient"
    assert rep["confirmed_uses"] == 0 and rep["events"] == [] and rep["error"] == ""
    assert d.calls == {"read": 0, "open": 0, "cancel": 0, "confirm": 0}, d.calls
    assert "即使补到精力容量上限仍不足" in rep["summary"]
    assert "剩余使用额度不足" not in rep["summary"]
    assert "capacity_insufficient" in rep["summary"] and "budget_insufficient" not in rep["summary"]
    assert "overflow_risk" not in rep["summary"] and "溢出风险" not in rep["summary"]
    print("PASS budget vs capacity reasons / reserve / multi-fixed / auto+auto60 frozen")


def test_arrival_credit_matrix_and_report_text(tmp):
    accepted = [
        # before, after, credit, cap_loss, natural_gain
        (19, 79, 60, 0, 0),          # ordinary full +60
        (26, 86, 60, 0, 0),
        (26, 87, 60, 0, 1),          # actually seen low-stamina case + natural 1
        (179, 239, 60, 0, 0),        # below cap, nominal not clipped
        (180, 240, 60, 0, 0),        # lands exactly on cap, full nominal
        (179, 240, 60, 0, 1),        # gap 61 = item 60 + natural 1; item credit stays 60
        (180, 241, 60, 0, 1),        # overflow-style 60 + natural 1
        (182, 240, 58, 2, 0),        # capped B: real gain 58, credit 58
        (181, 240, 59, 1, 0),
        (183, 240, 57, 3, 0),
        (200, 240, 40, 20, 0),
        (220, 240, 20, 40, 0),
        (239, 240, 1, 59, 0),        # target-priority last item only adds 1
        (182, 242, 60, 0, 0),        # overflow A to >240, observed +60
        (239, 299, 60, 0, 0),
        (239, 300, 60, 0, 1),        # overflow A + natural 1
        (240, 300, 60, 0, 0),        # overflow reading above cap, observed +60
    ]
    for before, after, credit, loss, natural in accepted:
        gain = after - before
        ev = _make(before, after)
        assert ev["confirmed"] is True and ev["restored"] == credit, (before, after, ev)
        assert ev["observed_gain"] == gain and ev["nominal"] == 60, ev
        assert ev["cap_loss"] == loss and ev["natural_gain"] == natural, ev
        assert ev["reason"] == "", ev
        v = sr.verified_recovery_credit(_report([ev]))
        assert (v["credit"], v["uses"], v["observed_gain"]) == (credit, 1, gain), v
        txt = sr.report_text({"status": "used", "events": [ev],
                              "confirmed_uses": 1, "restored_total": credit})
        assert "确认成功" in txt and "（库存-1）" in txt and "稳定剂 20→19" in txt, txt
        assert f"精力 {before}→{after}" in txt and f"实增 {gain:+d}" in txt, txt
        assert "名义每枚 +60" in txt and f"有效入账 +{credit}" in txt, txt
        assert f"封顶少入账 {loss}" in txt, txt
        if natural:
            assert f"其中自然恢复 +{natural} 不计道具信用" in txt, txt
        else:
            assert "其中自然恢复" not in txt, txt
    # Rejected observations: C / insufficient arrival / uncapped partial or excess.
    rejected = [(182, 182), (182, 183), (19, 78), (19, 81), (182, 239),
                (178, 240), (170, 240), (239, 241), (182, 241), (200, 242),
                (200, 241), (200, 190), (10, 0), (0, 0)]
    for before, after in rejected:
        rec = sr._recovery_credit_from_raw(before, after)
        assert rec["accepted"] is False and rec["credit"] == 0, (before, after, rec)
        assert rec["observed_gain"] == after - before and rec["reason"], rec
        ev = _make(before, after)
        assert ev["confirmed"] is False and ev["restored"] == 0, (before, after, ev)
        assert ev["observed_gain"] == after - before and ev["nominal"] == 60, ev
        assert ev["cap_loss"] is None and ev["natural_gain"] is None and ev["reason"], ev
    print("PASS A/B/natural arrival matrix; credit is the real effective gain and report shows it")


def test_make_event_fail_closed_shapes(tmp):
    base = dict(dispatched=True, before_stock=20, after_stock=19,
                before_stamina=182, after_stamina=240)
    bad = [
        ("dispatched_false", {**base, "dispatched": False}, "not_dispatched"),
        ("dispatched_truthy_string", {**base, "dispatched": "yes"}, "not_dispatched"),
        ("before_stock_bool", {**base, "before_stock": True}, "stock_or_stamina_after_unreadable"),
        ("after_stock_none", {**base, "after_stock": None}, "stock_or_stamina_after_unreadable"),
        ("after_stock_str", {**base, "after_stock": "19"}, "stock_or_stamina_after_unreadable"),
        ("before_stamina_float", {**base, "before_stamina": 182.0}, "stock_or_stamina_after_unreadable"),
        ("after_stamina_bool", {**base, "after_stamina": True}, "stock_or_stamina_after_unreadable"),
        ("after_stamina_none", {**base, "after_stamina": None}, "stock_or_stamina_after_unreadable"),
    ]
    for name, outcome, reason in bad:
        ev = sr.StaminaRecoveryController._make_event(outcome, 1, 20, 182)
        assert ev["confirmed"] is False and ev["restored"] == 0 and ev["reason"] == reason, (name, ev)
        assert ev["nominal"] == 60 and ev["cap_loss"] is None and ev["natural_gain"] is None
    ev = sr.StaminaRecoveryController._make_event(None, 1, 20, 182)
    assert ev["confirmed"] is False and ev["restored"] == 0 and ev["reason"] == "not_dispatched"
    for after_stock, token in ((20, "+0"), (21, "-1"), (18, "+2"), (22, "-2")):
        ev = _make(182, 240, 20, after_stock)
        assert ev["confirmed"] is False and ev["restored"] == 0, (after_stock, ev)
        assert ev["observed_gain"] == 58
        assert ev["reason"].startswith("stock_delta_" + token + "_not_-1"), ev
    for before, after in ((182, 182), (182, 239), (19, 78), (19, 81)):
        ev = _make(before, after)
        assert ev["confirmed"] is False and ev["restored"] == 0
        assert ev["reason"].startswith("stamina_gain_"), ev
    for bs_neg, as_neg in ((-1, -2), (0, -1)):
        ev = _make(182, 240, bs_neg, as_neg)
        assert ev["confirmed"] is False and ev["restored"] == 0, (bs_neg, as_neg, ev)
        assert ev["observed_gain"] == 58 and ev["reason"] == "stock_out_of_range", ev
    ev = _make(182, 240, 20, None, post_inventory=False, reason="post_inventory_failed")
    assert ev["confirmed"] is False and ev["restored"] == 0
    assert ev["reason"] == "post_inventory_failed"
    print("PASS _make_event rejects non-dispatch / unreadable / wrong stock / bad arrival with zero credit")


def test_verified_credit_recompute_and_forged_reports(tmp):
    normal = _make(19, 79, 20, 19)
    natural = _make(179, 240, 20, 19)
    capped = _make(182, 240, 20, 19)
    overflow = _make(239, 299, 20, 19)
    unconfirmed = _make(182, 182, 20, 19)
    assert normal["restored"] == 60 and natural["restored"] == 60
    assert capped["restored"] == 58 and overflow["restored"] == 60
    assert unconfirmed["confirmed"] is False and unconfirmed["restored"] == 0
    for ev, credit in ((normal, 60), (natural, 60), (capped, 58), (overflow, 60)):
        v = sr.verified_recovery_credit(_report([ev]))
        assert v["credit"] == credit and v["uses"] == 1, v
    # Mixed valid events: sums are recomputed, not forced to 60 per use.
    v = sr.verified_recovery_credit(_report([normal, capped]))
    assert (v["credit"], v["uses"], v["observed_gain"]) == (118, 2, 118), v
    # An unconfirmed event with restored=0 can coexist with earlier genuine credit.
    v = sr.verified_recovery_credit(_report([normal, unconfirmed]))
    assert (v["credit"], v["uses"]) == (60, 1), v
    # Older event shape without the additive fields is still recomputed and accepted.
    legacy = {k: v for k, v in normal.items() if k not in ("nominal", "cap_loss", "natural_gain")}
    v = sr.verified_recovery_credit(_report([legacy]))
    assert v["credit"] == 60 and v["uses"] == 1
    # Forged/inconsistent material must yield zero credit and zero uses.
    forged = []
    for bad in (None, {}, {"events": "x"}, {"events": [normal, "x"]},
                {**_report([normal]), "confirmed_uses": 2},
                {**_report([normal]), "restored_total": 120},
                {**_report([normal]), "confirmed_uses": True},
                {**_report([normal]), "restored_total": 60.0},
                {**_report([normal]), "restored_total": "60"},
                {**_report([normal]), "confirmed_uses": True, "restored_total": 60},
                _report([{**capped, "restored": None}], total=0),
                {**_report([capped]), "restored_total": 60},
                {**_report([normal, capped]), "restored_total": 120},
                {**_report([normal, capped]), "confirmed_uses": 1},
                {**_report([normal, unconfirmed]), "events": [normal, {**unconfirmed, "restored": 1}]},
                _report([{**normal, "restored": 120}]),
                _report([{**normal, "restored": 120}], total=120),
                _report([{**normal, "restored": 60.0}]),
                _report([{**normal, "restored": True}]),
                _report([{**normal, "observed_gain": 61}]),
                _report([{**normal, "natural_gain": 1}]),
                _report([{**normal, "cap_loss": 1}]),
                _report([{**normal, "nominal": 61}]),
                _report([{**normal, "dispatched": False}]),
                _report([{**normal, "confirmed": 1}]),
                _report([{**normal, "confirmed": 1, "restored": 0}], uses=0, total=0),
                _report([{**normal, "before_stock": True}]),
                _report([{**normal, "after_stock": 21}]),
                _report([{**normal, "after_stamina": 78}]),
                _report([{**capped, "restored": 60}]),
                _report([{**capped, "restored": 60, "observed_gain": 60, "cap_loss": 0, "natural_gain": 0}], total=60),
                _report([{**capped, "restored": 58, "cap_loss": 0}]),
                _report([{**capped, "restored": 58, "natural_gain": 1}]),
                _report([{**capped, "restored": 58, "nominal": 61}]),
                _report([{**capped, "restored": 58, "observed_gain": 60}]),
                _report([{**capped, "restored": 58, "after_stamina": 239}]),
                _report([{**capped, "restored": 58, "after_stamina": 240.0}]),
                _report([{**capped, "restored": 58, "after_stock": 20}]),
                _report([{**normal, "before_stock": -1, "after_stock": -2}]),
                _report([{**capped, "restored": 57}]),
                _report([{**capped, "restored": 58, "before_stock": 21}]),
                _report([{**capped, "restored": True}]),):
        v = sr.verified_recovery_credit(bad)
        assert v == {"credit": 0, "uses": 0, "observed_gain": 0, "events": []}, (bad, v)
    # Booleans/strings are never accepted as raw readings even if they coerce.
    ev = _make(182, 240)
    for field, value in (("confirmed", 1), ("restored", True), ("restored", "58"),
                         ("before_stamina", "182"), ("after_stamina", "240"),
                         ("before_stock", "20"), ("after_stock", "19")):
        bad_ev = {**ev, field: value}
        v = sr.verified_recovery_credit({"events": [bad_ev], "confirmed_uses": 1,
                                         "restored_total": 58})
        assert v["credit"] == 0 and v["uses"] == 0, (field, value, v)
    print("PASS verified credit raw recomputation; capped/normal/mixed accepted and forged reports zeroed")


def test_report_text_transparent_and_redacted(tmp):
    capped = _make(182, 240, 20, 19)
    txt = sr.report_text({"status": "used", "events": [capped],
                          "confirmed_uses": 1, "restored_total": 58})
    assert "实增 +58" in txt and "有效入账 +58" in txt and "封顶少入账 2" in txt, txt
    assert "名义每枚 +60" in txt and "确认成功" in txt, txt
    assert "有效入账 +60" not in txt and "恢复 +60" not in txt, txt
    natural = _make(179, 240, 20, 19)
    txt = sr.report_text({"status": "used", "events": [natural],
                          "confirmed_uses": 1, "restored_total": 60})
    assert "实增 +61" in txt and "其中自然恢复 +1 不计道具信用" in txt, txt
    assert "有效入账 +60" in txt and "封顶少入账 0" in txt, txt
    # Unconfirmed C / short arrival / unreadable: never hard-code "restored +60".
    for ev, needles in (
        (_make(182, 182, 20, 19), ("未证实", "实测变化 +0", "未计入信用")),
        (_make(19, 78, 20, 19), ("未证实", "实测变化 +59", "未计入信用")),
        (_make(182, None, 20, 19), ("未证实", "精力后测读不到", "实测变化未知", "未计入信用")),
    ):
        assert ev["confirmed"] is False and ev["restored"] == 0
        txt = sr.report_text({"status": "unverified", "events": [ev],
                              "confirmed_uses": 0, "restored_total": 0,
                              "reason": "some_reason"})
        for needle in needles:
            assert needle in txt, (needles, txt)
        assert "确认成功" not in txt and "恢复 +60" not in txt and "有效入账 +60" not in txt, txt
        assert "道具信用" not in txt or "未计入信用" in txt, txt
    # A forged confirmed event claiming +60 for the capped 58 is displayed as unproven.
    fake = {**capped, "restored": 60}
    txt = sr.report_text({"status": "used", "events": [fake],
                          "confirmed_uses": 1, "restored_total": 60})
    assert "确认记录未通过原始库存/精力与入账重算，未计入信用" in txt, txt
    assert "确认成功" not in txt and "有效入账 +60" not in txt, txt
    assert "已使用并确认" not in txt and "报告状态与原始事件证据不一致" in txt, txt
    # A headline with confirmed uses but no raw event list cannot be verified.
    txt = sr.report_text({"status": "used", "events": [], "confirmed_uses": 1,
                          "restored_total": 60})
    assert "缺少可逐笔重算的原始事件，未计入信用" in txt, txt
    assert "已使用并确认" not in txt and "合计确认" not in txt, txt
    assert "UID" not in txt.upper() and "token" not in txt.lower()
    # Status/reason wording and config summary no longer claim an overflow-risk refusal.
    tb = sr.report_text({"status": "budget_insufficient", "reason": "budget_insufficient"})
    tc = sr.report_text({"status": "capacity_insufficient", "reason": "capacity_insufficient"})
    assert "剩余使用额度不足" in tb and "capacity" not in tb
    assert "即使补到精力容量上限仍不足" in tc and "budget_insufficient" not in tc
    assert "溢出风险" not in tb + tc and "overflow" not in tb + tc
    on = sr.config_summary({"enabled": True, "max_per_task": 4, "max_per_day": 4})
    assert "目标优先" in on and "最多 4 个" in on and "有效入账" in on, on
    assert "溢出风险" not in on and "读不到、库存不足或确认异常时停止" in on
    assert "不会自动使用" in sr.config_summary({})
    print("PASS report wording: capped 58 shown as real credit, unconfirmed/forged not shown as success")


def test_controller_B_raw2_four_confirmations_credit_238(tmp):
    d = SimDriver(stock=20, stamina=2, behavior="B")
    ctl = _ctl(tmp / "b4", _cfg(max_per_task=4, max_per_day=4), d)
    alloc, rep = ctl.apply(copy.deepcopy(P4), 2)
    assert d.calls == {"read": 1, "open": 4, "cancel": 0, "confirm": 4}, (d.calls, rep)
    assert d.confirm_before == [2, 62, 122, 182], d.confirm_before
    assert d.seen_open == [2, 62, 122, 182], d.seen_open
    assert d.stock == 16 and d.stamina == 240
    assert rep["status"] == "used" and rep["error"] == "" and rep["reason"] == "daily_limit", rep
    assert rep["attempted"] == 4 and rep["confirmed_uses"] == 4 and rep["unconfirmed_attempts"] == 0
    assert rep["restored_total"] == 238 and rep["stock_before"] == 20 and rep["stock_after"] == 16
    assert rep["daily_attempts"] == 4 and rep["daily_date"] == "2026-12-31"
    assert sr.read_daily_ledger(tmp / "b4" / "ledger.json", DAY1)["attempts"] == 4
    evs = rep["events"]
    assert [e["before_stamina"] for e in evs] == [2, 62, 122, 182]
    assert [e["after_stamina"] for e in evs] == [62, 122, 182, 240]
    assert [e["observed_gain"] for e in evs] == [60, 60, 60, 58]
    assert [e["restored"] for e in evs] == [60, 60, 60, 58]
    assert [e["nominal"] for e in evs] == [60, 60, 60, 60]
    assert [e["cap_loss"] for e in evs] == [0, 0, 0, 2]
    assert [e["natural_gain"] for e in evs] == [0, 0, 0, 0]
    assert [(e["before_stock"], e["after_stock"]) for e in evs] == [
        (20, 19), (19, 18), (18, 17), (17, 16)]
    assert all(e["confirmed"] is True and e["dispatched"] is True for e in evs)
    assert alloc["planned_runs"] == 4 and alloc["planned_cost"] == 240, alloc
    assert alloc["entries"][0]["planned"] == 4 and alloc["stamina"] == 240
    v = sr.verified_recovery_credit(rep)
    assert (v["credit"], v["uses"], v["observed_gain"]) == (238, 4, 238), v
    assert [e["restored"] for e in v["events"]] == [60, 60, 60, 58]
    txt = rep["summary"]
    assert txt == sr.report_text(rep)
    for needle in ("稳定剂 20→19", "稳定剂 17→16", "精力 2→62", "精力 182→240",
                   "实增 +58", "有效入账 +58", "封顶少入账 2", "名义每枚 +60",
                   "合计确认 4 枚：名义共 +240，有效入账共 +238，封顶少入账共 2"):
        assert needle in txt, (needle, txt)
    assert txt.count("有效入账 +60") == 3 and txt.count("有效入账 +58") == 1, txt
    assert "UID" not in txt.upper() and "token" not in txt.lower()
    json.dumps(rep, ensure_ascii=False)
    # Forging the capped event/total upward is rejected by the independent verifier.
    forged = copy.deepcopy(rep)
    forged["events"][3]["restored"] = 60
    forged["restored_total"] = 240
    assert sr.verified_recovery_credit(forged)["credit"] == 0
    forged2 = copy.deepcopy(rep)
    forged2["restored_total"] = 240
    assert sr.verified_recovery_credit(forged2)["credit"] == 0
    print("PASS controller raw2 B: 4 confirmations -> 240, credit 60+60+60+58=238, stop, no over-use")


def test_controller_A_overflow_and_boundaries(tmp):
    # A: the game lets the last item overflow to 242, every observed gain is 60.
    d = SimDriver(stock=20, stamina=2, behavior="A")
    alloc, rep = _ctl(tmp / "a4", _cfg(max_per_task=4, max_per_day=4), d).apply(copy.deepcopy(P4), 2)
    assert d.confirm_before == [2, 62, 122, 182]
    assert [e["after_stamina"] for e in rep["events"]] == [62, 122, 182, 242]
    assert [e["observed_gain"] for e in rep["events"]] == [60, 60, 60, 60]
    assert [e["restored"] for e in rep["events"]] == [60, 60, 60, 60]
    assert rep["status"] == "used" and rep["restored_total"] == 240 and rep["confirmed_uses"] == 4
    v = sr.verified_recovery_credit(rep)
    assert (v["credit"], v["uses"], v["observed_gain"]) == (240, 4, 240)
    assert alloc["planned_runs"] == 4 and alloc["planned_cost"] == 240
    assert alloc["stamina"] == 242 and alloc["effective"] == 240, alloc
    assert d.calls["confirm"] == 4
    # B single-item boundary matrix: ordinary full credit or capped real gap.
    for raw, gain, credit, loss in ((180, 60, 60, 0), (181, 59, 59, 1), (182, 58, 58, 2),
                                    (183, 57, 57, 3), (200, 40, 40, 20), (239, 1, 1, 59)):
        d = SimDriver(stock=20, stamina=raw, behavior="B")
        alloc, rep = _ctl(tmp / ("b" + str(raw)), _cfg(max_per_task=1, max_per_day=1), d).apply(
            copy.deepcopy(P4), raw)
        assert rep["status"] == "used" and rep["attempted"] == 1 and d.calls["confirm"] == 1, (raw, rep)
        ev = rep["events"][0]
        assert (ev["before_stamina"], ev["after_stamina"]) == (raw, 240)
        assert (ev["observed_gain"], ev["restored"], ev["nominal"], ev["cap_loss"]) == (
            gain, credit, 60, loss), (raw, ev)
        assert rep["restored_total"] == credit and rep["confirmed_uses"] == 1
        v = sr.verified_recovery_credit(rep)
        assert (v["credit"], v["uses"], v["observed_gain"]) == (credit, 1, gain), (raw, v)
        assert f"实增 {gain:+d}" in rep["summary"] and f"有效入账 +{credit}" in rep["summary"], rep["summary"]
        assert alloc["planned_runs"] == 4 and alloc["planned_cost"] == 240
        assert d.stock == 19
    # raw179 with quota 2: first item -> 239 (credit 60), second -> 240 (credit 1); total 61.
    d = SimDriver(stock=20, stamina=179, behavior="B")
    alloc, rep = _ctl(tmp / "b179", _cfg(max_per_task=2, max_per_day=2), d).apply(copy.deepcopy(P4), 179)
    assert d.confirm_before == [179, 239], d.confirm_before
    assert [e["observed_gain"] for e in rep["events"]] == [60, 1]
    assert [e["restored"] for e in rep["events"]] == [60, 1]
    assert [e["after_stamina"] for e in rep["events"]] == [239, 240]
    assert [e["cap_loss"] for e in rep["events"]] == [0, 59]
    assert rep["status"] == "used" and rep["restored_total"] == 61 and rep["confirmed_uses"] == 2
    v = sr.verified_recovery_credit(rep)
    assert (v["credit"], v["uses"], v["observed_gain"]) == (61, 2, 61)
    assert "有效入账共 +61，封顶少入账共 59" in rep["summary"]
    print("PASS controller A overflow -> 242 credits 60x4; B single boundaries and raw179 two-step credits 61")


def test_controller_C_failures_and_no_retry(tmp):
    # First confirmation gives no valid arrival: credit 0, unverified, one click only.
    for mode, reason_prefix, stock_after in (
        ("C_no_stock", "stock_delta_+0_not_-1", 20),
        ("C_stock_only", "stamina_gain_+0_not_verified", 19),
        ("gain:57", "stamina_gain_+57_not_verified", 19),
    ):
        d = SimDriver(stock=20, stamina=2 if mode != "gain:57" else 182, behavior=mode)
        start = 2 if mode != "gain:57" else 182
        alloc, rep = _ctl(tmp / ("c_" + mode.replace(":", "_")), _cfg(max_per_task=4, max_per_day=4), d).apply(
            copy.deepcopy(P4), start)
        assert d.calls == {"read": 1, "open": 1, "cancel": 0, "confirm": 1}, (mode, d.calls)
        assert rep["status"] == "unverified" and rep["error"] == "recovery_confirmation_unverified"
        assert rep["attempted"] == 1 and rep["confirmed_uses"] == 0 and rep["restored_total"] == 0
        assert rep["unconfirmed_attempts"] == 1 and len(rep["events"]) == 1
        ev = rep["events"][0]
        assert ev["confirmed"] is False and ev["restored"] == 0 and ev["dispatched"] is True
        assert ev["reason"].startswith(reason_prefix), (mode, ev)
        assert sr.verified_recovery_credit(rep)["credit"] == 0
        assert sr.read_daily_ledger(tmp / ("c_" + mode.replace(":", "_")) / "ledger.json", DAY1)["attempts"] == 1
        assert d.stock == stock_after
        txt = rep["summary"]
        assert "未证实" in txt and "未计入信用" in txt and "确认成功" not in txt, txt
        assert "恢复 +60" not in txt and "有效入账 +60" not in txt, txt
        assert alloc["planned_runs"] == 0
    # Mid-sequence fourth item has bad arrival: only the three genuine earlier
    # credits remain; the fourth is zero credit and no further confirmation happens.
    d = SimDriver(stock=20, stamina=2, behavior="B", modes=["B", "B", "B", "gain:57"])
    alloc, rep = _ctl(tmp / "fourth_bad", _cfg(max_per_task=4, max_per_day=4), d).apply(
        copy.deepcopy(P4), 2)
    assert d.calls["confirm"] == 4 and d.calls["open"] == 4 and d.calls["read"] == 1
    assert rep["events"][3]["reason"].startswith("stamina_gain_+57_not_verified")
    assert rep["events"][3]["confirmed"] is False and rep["events"][3]["restored"] == 0
    assert rep["status"] == "unverified" and rep["error"] == "recovery_confirmation_unverified"
    assert rep["attempted"] == 4 and rep["confirmed_uses"] == 3 and rep["restored_total"] == 180
    assert rep["unconfirmed_attempts"] == 1
    v = sr.verified_recovery_credit(rep)
    assert (v["credit"], v["uses"], v["observed_gain"]) == (180, 3, 180), v
    assert sr.read_daily_ledger(tmp / "fourth_bad" / "ledger.json", DAY1)["attempts"] == 4
    txt = rep["summary"]
    assert "有效入账共 +180" in txt and "未证实" in txt and "实测变化 +57" in txt, txt
    assert "有效入账 +57" not in txt and "确认成功：精力 182→239" not in txt, txt
    # No dispatch: reserved slot kept, failed status, zero credit, no retry.
    d = SimDriver(stock=20, stamina=2, behavior="B", dispatched=False)
    alloc, rep = _ctl(tmp / "nodispatch", _cfg(max_per_task=4, max_per_day=4), d).apply(
        copy.deepcopy(P4), 2)
    assert d.calls["confirm"] == 1 and d.calls["open"] == 1 and d.calls["read"] == 1
    assert rep["status"] == "failed" and rep["error"] == "recovery_not_dispatched"
    assert rep["confirmed_uses"] == 0 and rep["restored_total"] == 0 and rep["attempted"] == 1
    assert rep["events"][0]["confirmed"] is False and rep["events"][0]["restored"] == 0
    assert sr.verified_recovery_credit(rep)["credit"] == 0
    assert sr.read_daily_ledger(tmp / "nodispatch" / "ledger.json", DAY1)["attempts"] == 1
    print("PASS C/short arrival/no-dispatch fail-closed: zero event credit, single shot, ledger retained")


def test_controller_reads_fresh_stamina_each_round(tmp):
    # Fresh map reading before the first confirm already fills the target: no confirm.
    d = SimDriver(stock=20, stamina=2, behavior="B", open_overrides={1: 240})
    alloc, rep = _ctl(tmp / "fresh_nogap", _cfg(max_per_task=4, max_per_day=4), d).apply(
        copy.deepcopy(P4), 2)
    assert d.calls == {"read": 1, "open": 1, "cancel": 1, "confirm": 0}, d.calls
    assert d.seen_open == [240] and rep["status"] == "no_gap" and rep["attempted"] == 0
    assert rep["events"] == [] and not (tmp / "fresh_nogap" / "ledger.json").exists()
    assert alloc["planned_runs"] == 4
    # Raw value after confirm1 is 62, but the next fresh dialog read is 180; the
    # second confirmation therefore uses the fresh 180 and the task stops at one
    # more item (ax effective cap) instead of blindly consuming the original 4.
    d = SimDriver(stock=20, stamina=2, behavior="B", next_stamina_after={1: 180})
    alloc, rep = _ctl(tmp / "fresh_jump", _cfg(max_per_task=4, max_per_day=4), d).apply(
        copy.deepcopy(P4), 2)
    assert d.calls == {"read": 1, "open": 2, "cancel": 0, "confirm": 2}, d.calls
    assert d.seen_open == [2, 180] and d.confirm_before == [2, 180]
    assert [e["before_stamina"] for e in rep["events"]] == [2, 180]
    assert [e["after_stamina"] for e in rep["events"]] == [62, 240]
    assert [e["restored"] for e in rep["events"]] == [60, 60]
    assert rep["status"] == "used" and rep["confirmed_uses"] == 2 and rep["restored_total"] == 120
    assert alloc["planned_runs"] == 4 and alloc["planned_cost"] == 240
    # Same read failure paths as before remain fail-closed and do not confirm.
    for kw, status in ((dict(read_ok=False), "failed"), (dict(open_ok=False), "failed")):
        d = SimDriver(stock=20, stamina=2, behavior="B", **kw)
        alloc, rep = _ctl(tmp / ("fail_" + status + "_" + str(id(d))), _cfg(max_per_task=4, max_per_day=4), d).apply(
            copy.deepcopy(P4), 2)
        assert rep["status"] == status and rep["confirmed_uses"] == 0 and d.calls["confirm"] == 0, (kw, rep)
        assert alloc["planned_runs"] == 0 and rep["error"].startswith("recovery_")
    print("PASS fresh stamina re-read each round; no-gap cancels; jumped reading re-plans without over-use")


class _FakeLive:
    def __init__(self, state):
        self.g = object()
        self.state = state
        self.log = lambda *a, **k: None

    def text(self):
        st = self.state["stamina"]
        return "召唤马匹 功能轮盘" if st is None else f"召唤马匹 精力 {st}/240"

    def press(self, *a, **k):
        pass

    def click_text(self, *a, **k):
        return True


def _fake_enter(self, **kw):
    self._test_state["entered"].append(dict(kw))
    if kw.get("claim_only"):
        cost = int(kw.get("cost", 0))
        self._test_state["stamina"] -= cost
        self._test_state["claims"].append(cost)
        self.last_settlement = {"valid_tier": True, "reading": cost, "effective_cost": cost,
                                "status": "ok", "double_badges": 0, "converted": False}
        self.last_claim_transition = "exit"
        return "claimed"
    return "battle"


def _real_trainer_run(state, plan, ctl):
    tr = training.Trainer(_FakeLive(state), log=lambda *a: None)
    tr._test_state = state
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(training.time, "sleep", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(training.Trainer, "enter_battle", _fake_enter))
        stack.enter_context(mock.patch.object(training.Trainer, "fight", lambda *a, **k: "finished"))
        stack.enter_context(mock.patch.object(training.Trainer, "leave_battle_to_world", lambda *a, **k: True))
        return tr.run(plan=copy.deepcopy(plan), cost=60, start_stamina=state["stamina"], recovery=ctl)


def test_real_trainer_and_runner_raw2_four_items_credit238(tmp):
    state = {"stamina": 2, "claims": [], "entered": []}
    d = SimDriver(stock=20, stamina=2, behavior="B")
    orig_confirm = d.confirm_use

    def confirm_and_sync(**kw):
        out = orig_confirm(**kw)
        if out.get("dispatched"):
            state["stamina"] = int(out["after_stamina"])
        return out

    d.confirm_use = confirm_and_sync
    ctl = _ctl(tmp / "trainer", _cfg(max_per_task=4, max_per_day=4), d)
    res = _real_trainer_run(state, P4, ctl)
    # Four real confirmations happened before any training/claim.
    assert d.calls == {"read": 1, "open": 4, "cancel": 0, "confirm": 4}, d.calls
    assert d.confirm_before == [2, 62, 122, 182]
    # The real Trainer.run then executed/claimed all four fixed rounds, each cost 60.
    assert state["claims"] == [60, 60, 60, 60] and state["stamina"] == 0, state
    assert res["claims"] == 4 and res["planned_runs"] == 4 and res["planned_cost"] == 240, res
    assert res["claimed_costs"] == [60, 60, 60, 60] and res["stamina_before"] == 2
    assert res["stamina_after_recovery"] == 240 and res["stop_reason"] == ""
    assert "error" not in res or not res["error"]
    rep = res["recovery"]
    assert rep["status"] == "used" and rep["confirmed_uses"] == 4
    assert rep["restored_total"] == 238 and d.stock == 16
    assert [e["restored"] for e in rep["events"]] == [60, 60, 60, 58]
    v = sr.verified_recovery_credit(rep)
    assert (v["credit"], v["uses"], v["observed_gain"]) == (238, 4, 238)
    # Runner-level accounting: opening 2, closing 0 => observed net drop 2.
    # Add only the verified effective item credit 238 => charge-basis drop 240,
    # exactly the four claimed 60-cost rounds. Crediting nominal 240 would wrongly
    # produce 242; crediting natural/cap difference as items is therefore rejected.
    rec = scost.reconcile_stamina_cost(240, [60, 60, 60, 60], 2,
                                       evidence=res.get("claimed_cost_evidence"),
                                       recovery_credit=238)
    assert rec["ok"] is True and rec["recovery_credit"] == 238 and rec["delta"] == 240, rec
    bad_nominal = scost.reconcile_stamina_cost(240, [60, 60, 60, 60], 2,
                                               evidence=res.get("claimed_cost_evidence"),
                                               recovery_credit=240)
    assert bad_nominal["ok"] is False, bad_nominal
    assert scost.reconcile_stamina_cost(240, [60, 60, 60, 60], 2,
                                        evidence=res.get("claimed_cost_evidence"),
                                        recovery_credit=0)["ok"] is False
    # Real DailyRunner._run_stamina with the real Trainer result (run_training mocked
    # only to hand back that result; hub reads opening 2 / closing 0).
    class Ctx:
        def get_game(self):
            return object()

    emit = []
    calls = []
    daily_on = {"auto": True, "auto_sub": {"stamina": True},
                "stamina_plan": copy.deepcopy(P4), "stamina_recovery": _cfg(max_per_task=4, max_per_day=4)}

    def fake_run_training(*a, **k):
        calls.append(k)
        out = copy.deepcopy(res)
        assert out["entries"] and out["entries"][0]["status"] == "ok", out["entries"]
        return out

    r = runner.DailyRunner(Ctx(), daily_on, log=lambda *a: None, emit=emit.append)
    r._ensure_world = lambda *a, **k: True
    with ExitStack() as stack:
        stack.enter_context(mock.patch("sc.live.Live", lambda *a, **k: _FakeLive(state)))
        stack.enter_context(mock.patch.object(training, "run_training", fake_run_training))
        stack.enter_context(mock.patch("tasks.hub.read_stamina", side_effect=[2, 0]))
        r._run_stamina()
    assert calls and calls[0]["recovery"]["enabled"] is True
    out = [e for e in emit if e.get("type") == "result"][-1]
    assert out["status"] == "ok", out
    actual = out["actual"]
    for needle in ("道具确认补充 238", "可核对净减少 240", "实增 +58", "有效入账 +58",
                   "封顶少入账 2", "合计确认 4 枚：名义共 +240，有效入账共 +238，封顶少入账共 2"):
        assert needle in actual, (needle, actual)
    assert "道具确认补充 240" not in actual and "可核对净减少 242" not in actual, actual
    assert r._last_recovery_report["restored_total"] == 238
    assert json.dumps(r._last_recovery_report, ensure_ascii=False)
    # A first-confirm failure stops the real Trainer before any claim/training entry.
    state_c = {"stamina": 2, "claims": [], "entered": []}
    dc = SimDriver(stock=20, stamina=2, behavior="C_stock_only")
    ctl_c = _ctl(tmp / "trainer_c", _cfg(max_per_task=4, max_per_day=4), dc)
    res_c = _real_trainer_run(state_c, P4, ctl_c)
    assert state_c["claims"] == [] and state_c["stamina"] == 2, state_c
    assert dc.calls["confirm"] == 1 and dc.calls["open"] == 1 and dc.calls["read"] == 1
    assert res_c.get("claims", 0) == 0 and res_c.get("claimed_costs") == [], res_c
    assert res_c["results"] == ["recovery_confirmation_unverified"], res_c
    assert str(res_c.get("error", "")).startswith("recovery_confirmation_unverified"), res_c
    assert res_c["recovery"]["status"] == "unverified"
    assert res_c["recovery"]["confirmed_uses"] == 0 and res_c["recovery"]["restored_total"] == 0
    assert sr.verified_recovery_credit(res_c["recovery"])["credit"] == 0
    assert sr.read_daily_ledger(tmp / "trainer_c" / "ledger.json", DAY1)["attempts"] == 1
    print("PASS real Trainer+DailyRunner raw2 four confirms B -> 240: credit 238, claimed 4x60, Runner ok")


def test_source_strings_no_legacy_overflow_refusal(tmp):
    root = Path(ROOT)
    for rel in ("tasks/stamina_recovery.py", "gui/qt_app.py", "sc/i18n_catalog.py",
                "web/daily.js", "web/daily.html"):
        text = (root / rel).read_text(encoding="utf-8")
        assert "溢出风险" not in text, rel
        assert "overflow_risk" not in text, rel
    core = (root / "tasks/stamina_recovery.py").read_text(encoding="utf-8")
    assert "capacity_insufficient" in core and "budget_insufficient" in core
    assert "已封顶仍不足" not in core  # no misleading wording; actual status is capacity_insufficient
    qt = (root / "gui/qt_app.py").read_text(encoding="utf-8")
    assert "目标优先" in qt and "封顶只记实际增量" in qt and "有效入账" in qt
    cat = (root / "sc/i18n_catalog.py").read_text(encoding="utf-8")
    assert "目标优先：最后一枚可补齐显式固定目标" in cat
    assert "Target first: the last item may complete an explicit fixed-run target" in cat
    assert "Stops on insufficient quota or capacity" in cat
    web = (root / "web/daily.js").read_text(encoding="utf-8")
    html = (root / "web/daily.html").read_text(encoding="utf-8")
    for needle in ("目标优先", "封顶时只记实际增量", "自然恢复不计入道具信用"):
        assert needle in html, needle
    for needle in ("Target first:", "only the actual increment", "not credited to the item"):
        assert needle in web, needle
    print("PASS source strings/i18n/web tips use target-priority + actual effective credit, no overflow-risk refusal")


def main():
    with tempfile.TemporaryDirectory(prefix="sp_sr_fill_test_") as d:
        root = Path(d)
        for fn in (test_policy_matrix_at_cap, test_reasons_reserve_multi_and_auto_frozen,
                   test_arrival_credit_matrix_and_report_text, test_make_event_fail_closed_shapes,
                   test_verified_credit_recompute_and_forged_reports,
                   test_report_text_transparent_and_redacted,
                   test_controller_B_raw2_four_confirmations_credit_238,
                   test_controller_A_overflow_and_boundaries,
                   test_controller_C_failures_and_no_retry,
                   test_controller_reads_fresh_stamina_each_round,
                   test_real_trainer_and_runner_raw2_four_items_credit238,
                   test_source_strings_no_legacy_overflow_refusal):
            sub = root / fn.__name__
            sub.mkdir()
            fn(sub)
    print("test_stamina_recovery_fill_20270101_offline OK")


if __name__ == "__main__":
    main()
