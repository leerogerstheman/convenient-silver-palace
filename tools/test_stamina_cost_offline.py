"""Offline regression for the 2026-12-27 17:40 stamina-cost misread incident.

No game window, no real input, no user config: OCR items/frames, stamina
readings and the save callback are fakes; evidence files live in a temp dir.

Covers:
  * settlement OCR parsing: perfect 30/60, full-width digits, whitespace,
    digit-split tokens (with boxes, geometry boundary, plain-text fallback),
    missing/ambiguous/invalid readings;
  * reconciliation: anomalous OCR 3 with measured delta 30 -> ok; legal
    multi-round 30/60 totals; natural-recovery tolerance; genuine under/over
    deduction, legal wrong-tier OCR, invalid OCR that matches the measured
    deduction, missing readings;
  * end-to-end Trainer.claim_reward -> Trainer.run -> DailyRunner with the
    actual OCR snapshot cache, provisional-vs-trusted evidence and saved
    frame/JSON evidence (UID strip redacted in the sidecar).
"""
from __future__ import annotations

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

import numpy as np  # noqa: E402

import sc.live as sc_live  # noqa: E402
import sc.vision as vision  # noqa: E402
import tasks.hub as hub  # noqa: E402
import tasks.runner as runner  # noqa: E402
import tasks.training as training  # noqa: E402
from tasks import stamina_cost as scost  # noqa: E402


def _item(text, x, y, w=60, h=30, score=0.99):
    return (text, score, (x, y, w, h))


def _one(parsed):
    assert parsed["candidates"], parsed
    return parsed


# ---------------------------------------------------------------- pure parser
def test_parse_perfect_and_normalization():
    p = scost.parse_settlement_reading("历练成功 获得 1600 消耗：30 退出历练 再来一次")
    assert (p["status"], p["reading"], p["valid_tier"], p["repaired"]) == ("ok", 30, True, False), p
    assert not p["used_geometry"]
    # full-width digits and colon fold via NFKC
    p = scost.parse_settlement_reading("历练成功｜获得1600｜消耗：６０｜退出历练")
    assert p["reading"] == 60 and p["valid_tier"], p
    # whitespace inside/around the number was already stripped by old code too
    p = scost.parse_settlement_reading("历练成功 获得1600 消耗 ： 3 0 退出历练")
    assert p["reading"] == 30 and p["valid_tier"], p
    # a reward number before the label must not be taken as the cost
    p = scost.parse_settlement_reading("历练成功 | 获得 1600 | 消耗：30 | 退出历练 | 再来一次")
    assert p["reading"] == 30 and not p["repaired"], p
    # x-style separator also parses (OCR sometimes reads the colon as x)
    p = scost.parse_settlement_reading("历练成功 | 消耗x60 | 退出历练")
    assert p["reading"] == 60 and p["valid_tier"], p
    print("PASS parser: perfect 30/60, full-width, whitespace, reward 1600 ignored")


def test_parse_digit_split_geometry():
    # Real shape: OCR emitted "消耗：3" and a separate tiny "0" box right next to it.
    items = [
        _item("历练成功", 600, 240, 160, 40),
        _item("获得", 520, 300, 60, 30), _item("1600", 590, 300, 80, 30),
        _item("消耗：3", 500, 360, 100, 30), _item("0", 604, 361, 18, 28),
        _item("退出历练", 700, 600, 140, 34),
    ]
    text = " | ".join(h[0] for h in items)
    p = scost.parse_settlement_reading(text, items)
    assert p["status"] == "ok" and p["reading"] == 30 and p["repaired"] and p["valid_tier"], p
    assert p["used_geometry"] and p["candidates"][0]["continued_tokens"] == 1, p

    # label, colon and each digit in separate adjacent tokens on one line
    items2 = [
        _item("历练成功", 600, 240, 160, 40),
        _item("消耗", 500, 360, 56, 30), _item("：", 558, 360, 12, 30),
        _item("6", 572, 361, 16, 28), _item("0", 590, 361, 16, 28),
        _item("退出历练", 700, 600, 140, 34),
    ]
    p2 = scost.parse_settlement_reading(" | ".join(h[0] for h in items2), items2)
    assert p2["reading"] == 60 and p2["repaired"] and p2["valid_tier"], p2
    # plain text fallback with Live.text()'s " | " boundaries
    p3 = scost.parse_settlement_reading("历练成功 | 获得 1600 | 消耗：3 | 0 | 退出历练 | 再来一次")
    assert p3["reading"] == 30 and p3["repaired"] and p3["valid_tier"], p3
    print("PASS parser: adjacent digit fragments reconstructed (boxes and pipe fallback)")


def test_parse_geometry_boundaries_and_anomalies():
    anchor = _item("消耗：3", 500, 360, 100, 30)   # right edge x=600, h=30 -> tol 30
    base = [_item("历练成功", 600, 240, 160, 40), anchor]
    # 0 far to the right on the same line: not adjacent -> stays anomalous 3
    far = base + [_item("0", 640, 361, 18, 28), _item("退出历练", 700, 600, 140, 34)]
    p = scost.parse_settlement_reading(" | ".join(h[0] for h in far), far)
    assert p["reading"] == 3 and not p["repaired"] and not p["valid_tier"], p
    # 0 on another visual line: never glued
    below = base + [_item("0", 604, 420, 18, 28), _item("退出历练", 700, 600, 140, 34)]
    p = scost.parse_settlement_reading(" | ".join(h[0] for h in below), below)
    assert p["reading"] == 3 and not p["repaired"], p
    # next token is numeric but not a bare digit fragment (e.g. 0/240): no glue
    mixed = base + [_item("0/240", 604, 361, 60, 28), _item("退出历练", 700, 600, 140, 34)]
    p = scost.parse_settlement_reading(" | ".join(h[0] for h in mixed), mixed)
    assert p["reading"] == 3 and not p["repaired"], p
    # boundary: gap equal to tolerance joins; one pixel beyond does not
    at = [_item("历练成功", 600, 240, 160, 40), _item("消耗：3", 500, 360, 100, 30),
          _item("0", 630, 361, 18, 28)]
    assert scost.parse_settlement_reading(" | ".join(h[0] for h in at), at)["reading"] == 30
    beyond = [_item("历练成功", 600, 240, 160, 30), _item("消耗：3", 500, 360, 100, 30, 0.9),
              _item("0", 631, 361, 18, 28)]
    p = scost.parse_settlement_reading(" | ".join(h[0] for h in beyond), beyond)
    assert p["reading"] == 3 and not p["repaired"], p

    # true misread as a single token: returned as raw 3, never trusted as a tier
    single = [_item("历练成功", 600, 240, 160, 40), _item("消耗：3", 500, 360, 100, 30),
              _item("退出历练", 700, 600, 140, 34)]
    p = scost.parse_settlement_reading(" | ".join(h[0] for h in single), single)
    assert p["status"] == "ok" and p["reading"] == 3 and not p["repaired"] and not p["valid_tier"], p
    # other invalid tier / zero
    for raw, val in (("80", 80), ("0", 0), ("300", 300)):
        p = scost.parse_settlement_reading(f"历练成功 | 消耗：{raw} | 退出历练")
        assert p["reading"] == val and not p["valid_tier"], (raw, p)
    # missing label/number
    p = scost.parse_settlement_reading("历练成功 | 获得 1600 | 退出历练 | 再来一次")
    assert p["status"] == "missing" and p["reading"] is None and not p["valid_tier"], p
    # two different cost numbers are ambiguous -> no guessed reading
    p = scost.parse_settlement_reading("历练成功 | 消耗：30 | 退出历练 | 消耗：60")
    assert p["status"] == "ambiguous" and p["reading"] is None and p["raw_values"] == [30, 60], p
    # an unrelated phrase containing 消耗 without digits is not a cost
    p = scost.parse_settlement_reading("历练成功 | 消耗品已达上限 | 获得 1600")
    assert p["status"] == "missing", p
    print("PASS parser: non-adjacent/different-line/mixed tokens rejected; missing/ambiguous/invalid surfaced")


# ------------------------------------------------------------- pure reconcile
def _ev(expected, reading, trusted=None, repaired=False):
    if trusted is None:
        trusted = reading in (30, 60)
    return {"expected": expected, "reading": reading, "trusted": trusted, "repaired": repaired}


def test_reconcile_legal_and_regen():
    r = scost.reconcile_stamina_cost(30, [30], 30, [_ev(30, 30)])
    assert r["ok"] and r["mode"] == "ocr" and r["total"] == 30 and r["regen"] == 0, r
    # repaired split digits are trusted OCR again
    r = scost.reconcile_stamina_cost(30, [30], 30, [_ev(30, 30, repaired=True)])
    assert r["ok"] and r["repaired"] and r["mode"] == "ocr", r
    # natural recovery lowers observed delta; boundary 15 still accepted
    for delta, regen in ((29, 1), (16, 14), (15, 15)):
        r = scost.reconcile_stamina_cost(30, [30], delta, [_ev(30, 30)])
        assert r["ok"] and r["mode"] == "ocr" and r["regen"] == regen, (delta, r)
    # trusted OCR with unreadable stamina is kept (OCR is direct charge evidence)
    r = scost.reconcile_stamina_cost(30, [30], None, [_ev(30, 30)])
    assert r["ok"] and r["mode"] == "ocr" and r["regen"] is None, r
    # legal multi-round [30, 60, 60] = 150 incl. natural recovery
    ev = [_ev(30, 30), _ev(60, 60), _ev(60, 60)]
    for delta, ok, regen in ((150, True, 0), (148, True, 2), (135, True, 15),
                             (134, False, 16), (151, False, -1)):
        r = scost.reconcile_stamina_cost(150, [30, 60, 60], delta, ev)
        assert r["ok"] is ok, (delta, r)
        if ok:
            assert r["mode"] == "ocr" and r["total"] == 150 and r["regen"] == regen, r
    # multi-round 60-only
    r = scost.reconcile_stamina_cost(120, [60, 60], 118, [_ev(60, 60), _ev(60, 60)])
    assert r["ok"] and r["total"] == 120 and r["regen"] == 2, r
    print("PASS reconcile: legal 30/60 single+multi, repaired OCR, regen tolerance")


def test_reconcile_incident_misread_3():
    # The reported incident: OCR says 3, plan expected 30, actual 59->29 delta 30.
    r = scost.reconcile_stamina_cost(30, [30], 30, [_ev(30, 3, trusted=False)])
    assert r["ok"] and r["mode"] == "delta_bad_ocr" and r["total"] == 30, r
    assert r["raw_values"] == [3] and r["regen"] == 0 and not r["detail"], r
    # still ok when the true deduction was 30 but a little natural recovery occurred
    r = scost.reconcile_stamina_cost(30, [30], 29, [_ev(30, 3, trusted=False)])
    assert r["ok"] and r["mode"] == "delta_bad_ocr" and r["regen"] == 1, r
    # misread an invalid other value (80) with confirmed 30 deduction
    r = scost.reconcile_stamina_cost(30, [30], 30, [_ev(30, 80, trusted=False)])
    assert r["ok"] and r["mode"] == "delta_bad_ocr" and r["raw_values"] == [80], r
    # raw 3 with delta 3/0 matches the anomalous reading but not the plan -> fail
    for delta in (3, 2, 0, 1):
        r = scost.reconcile_stamina_cost(30, [30], delta, [_ev(30, 3, trusted=False)])
        assert not r["ok"] and r["mode"] == "ocr_invalid_plausible" and r["raw_values"] == [3], (delta, r)
        assert "3" in r["detail"], r
    # raw 3 but measured deduction neither confirms plan nor explains raw -> fail
    for delta in (60, 10, 14):
        r = scost.reconcile_stamina_cost(30, [30], delta, [_ev(30, 3, trusted=False)])
        assert not r["ok"] and r["mode"] == "delta_mismatch" and "3" in r["detail"], (delta, r)
    # no measured stamina: anomalous OCR cannot be excused
    r = scost.reconcile_stamina_cost(30, [30], None, [_ev(30, 3, trusted=False)])
    assert not r["ok"] and r["mode"] == "ocr_invalid_unverified" and "3" in r["detail"], r
    # raw 20 / delta 20 is plausible under-charge -> must stay failed (old test too)
    r = scost.reconcile_stamina_cost(30, [30], 20, [_ev(30, 20, trusted=False)])
    assert not r["ok"] and r["mode"] == "ocr_invalid_plausible" and "20" in r["detail"], r
    # raw 20 / delta 30: measured drop proves 30 was really taken -> OCR was wrong
    r = scost.reconcile_stamina_cost(30, [30], 30, [_ev(30, 20, trusted=False)])
    assert r["ok"] and r["mode"] == "delta_bad_ocr" and r["raw_values"] == [20], r
    print("PASS reconcile: misread 3 rescued only when measured delta confirms the plan")


def test_reconcile_true_overcharge_undercharge():
    # Legal OCR matches plan, but stamina dropped 60 instead of 30 -> extra deduction.
    r = scost.reconcile_stamina_cost(30, [30], 60, [_ev(30, 30)])
    assert not r["ok"] and r["mode"] == "delta_over" and "多扣 30" in r["detail"], r
    # OCR itself reports a legal different tier (60) against planned 30 -> over-charge.
    r = scost.reconcile_stamina_cost(30, [60], 60, [_ev(30, 60)])
    assert not r["ok"] and r["mode"] == "ocr_mismatch" and "60" in r["detail"], r
    # Legal OCR says 30 but stamina barely moved (regen can cover at most 15).
    for delta in (0, 14):
        r = scost.reconcile_stamina_cost(30, [30], delta, [_ev(30, 30)])
        assert not r["ok"] and r["mode"] == "delta_under" and "少" in r["detail"], (delta, r)
    # Per-round readings swapped (60,30 instead of 30,60) sum to 90 but are wrong.
    ev = [_ev(30, 60), _ev(60, 30)]
    r = scost.reconcile_stamina_cost(90, [60, 30], 90, ev)
    assert not r["ok"] and r["mode"] == "ocr_mismatch" and "不符" in r["detail"], r
    # multi-round actual short deduction: confirmed 150 on page but only 120 left stamina.
    ev = [_ev(30, 30), _ev(60, 60), _ev(60, 60)]
    r = scost.reconcile_stamina_cost(150, [30, 60, 60], 120, ev)
    assert not r["ok"] and r["mode"] == "delta_under" and "少 30" in r["detail"], r
    print("PASS reconcile: real over-charge, wrong tier, per-round swap and short deduction stay failed")


def test_reconcile_missing_and_multi_anomalies():
    # Settlement text unreadable: rely on measured delta; unreadable stamina stays honest.
    r = scost.reconcile_stamina_cost(30, [30], 30, [_ev(30, None, trusted=False)])
    assert r["ok"] and r["mode"] == "delta_missing_ocr", r
    # Without any OCR reading even a smaller drop is ambiguous (regen vs under-charge):
    # only the exact measured deduction confirms the plan.
    for delta in (0, 10, 20, 29, 60):
        r = scost.reconcile_stamina_cost(30, [30], delta, [_ev(30, None, trusted=False)])
        assert not r["ok"] and r["mode"] == "delta_mismatch" and "未读到" in r["detail"], (delta, r)
    r = scost.reconcile_stamina_cost(30, [30], None, [_ev(30, None, trusted=False)])
    assert r["ok"] and r["mode"] == "missing_unverified", r

    # Multi-round [30,60,60]: only the 30 round was misread as 3; 60/60 trusted.
    ev = [_ev(30, 3, trusted=False), _ev(60, 60), _ev(60, 60)]
    for delta, ok, regen in ((150, True, 0), (148, True, 2), (135, True, 15),
                             (134, False, 16), (90, False, None)):
        r = scost.reconcile_stamina_cost(150, [30, 60, 60], delta, ev)
        assert r["ok"] is ok, (delta, r)
        if ok:
            assert r["mode"] == "delta_bad_ocr" and r["raw_values"] == [3] and r["regen"] == regen, r
    # two invalid readings [3, 6] for planned [30,60]; measured 90 confirms plan.
    ev = [_ev(30, 3, trusted=False), _ev(60, 6, trusted=False)]
    r = scost.reconcile_stamina_cost(90, [30, 60], 90, ev)
    assert r["ok"] and r["mode"] == "delta_bad_ocr" and r["raw_values"] == [3, 6], r
    # measured deduction only reflects the bogus small readings 3+6=9 -> fail
    r = scost.reconcile_stamina_cost(90, [30, 60], 9, ev)
    assert not r["ok"] and r["mode"] == "ocr_invalid_plausible", r
    # multi-round genuine shortfall while one OCR is anomalous -> fail
    ev = [_ev(30, 3, trusted=False), _ev(60, 60)]
    r = scost.reconcile_stamina_cost(90, [30, 60], 60, ev)
    # raw total 63 vs delta 60 is plausible regen3 for a wrong 33 charge -> fail too
    assert not r["ok"] and r["raw_values"] == [3], r

    # Legacy callers without evidence: [20] still fails, [3]+delta30 rescued.
    r = scost.reconcile_stamina_cost(30, [20], 20)
    assert not r["ok"] and "20" in r["detail"], r
    r = scost.reconcile_stamina_cost(30, [3], 30)
    assert r["ok"] and r["mode"] == "delta_bad_ocr", r
    r = scost.reconcile_stamina_cost(30, [30], 29)
    assert r["ok"] and r["regen"] == 1, r
    print("PASS reconcile: missing OCR, mixed multi-round anomalies, legacy inputs")


def test_reconcile_legal_ocr_conflict_resolved_only_by_delta():
    # OCR reads a legal but wrong tier 60 where plan selected 30.
    # Actual delta 30: only planned 30 fits (60 would need regen 30 > 15) -> ok, OCR overridden.
    r = scost.reconcile_stamina_cost(30, [60], 30, [_ev(30, 60)])
    assert r["ok"] and r["mode"] == "delta_overrode_ocr" and r["total"] == 30, r
    assert r["ocr_readings"] == [60] and r["regen"] == 0 and not r["detail"], r
    # Actual delta 60/45 fits the OCR reading 60 -> genuine wrong-tier/over-charge stays failed.
    for delta in (60, 50, 45):
        r = scost.reconcile_stamina_cost(30, [60], delta, [_ev(30, 60)])
        assert not r["ok"] and r["mode"] == "ocr_mismatch", (delta, r)
    # delta 31 fits neither planned 30 nor OCR 60 -> cannot confirm -> failed.
    r = scost.reconcile_stamina_cost(30, [60], 31, [_ev(30, 60)])
    assert not r["ok"] and "60" in r["detail"], r
    # OCR total below plan but actual measured drop matches the OCR total -> real short charge, failed.
    r = scost.reconcile_stamina_cost(60, [30], 30, [_ev(60, 30)])
    assert not r["ok"] and r["mode"] == "ocr_mismatch", r
    # OCR total below plan but actual drop 60 uniquely confirms plan -> legal misread rescued.
    r = scost.reconcile_stamina_cost(60, [30], 60, [_ev(60, 30)])
    assert r["ok"] and r["mode"] == "delta_overrode_ocr" and r["total"] == 60, r
    # multi-round one 30 misread as 60: OCR total 120 vs plan 90. delta90 -> rescues plan;
    # delta110..105 fits OCR total 120 -> stays wrong-charge mismatch.
    ev = [_ev(30, 60), _ev(60, 60)]
    r = scost.reconcile_stamina_cost(90, [60, 60], 90, ev)
    assert r["ok"] and r["mode"] == "delta_overrode_ocr" and r["ocr_readings"] == [60, 60], r
    for delta in (120, 110, 105):
        r = scost.reconcile_stamina_cost(90, [60, 60], delta, ev)
        assert not r["ok"] and r["mode"] == "ocr_mismatch", (delta, r)
    # swapped per-round legal readings sum to the same plan total: delta cannot disambiguate -> fail.
    ev = [_ev(30, 60), _ev(60, 30)]
    r = scost.reconcile_stamina_cost(90, [60, 30], 90, ev)
    assert not r["ok"] and r["mode"] == "ocr_mismatch", r
    print("PASS reconcile: legal-tier OCR misread rescued only when measured delta uniquely confirms plan")


# ------------------------------------------------------ end-to-end integration
FRAME = np.full((870, 1538, 3), 40, np.uint8)


def _state(items):
    return " | ".join(h[0] for h in items), items, FRAME


def _world_state(energy="240/240"):
    return _state([_item("召唤马匹", 10, 800, 100, 28), _item("精力", 300, 30, 50, 28),
                   _item(energy, 360, 30, 90, 28)])


def _panel_state():
    return _state([
        _item("可消耗精力领取对应奖励", 450, 300, 300, 34),
        _item("消耗x30获取奖励", 500, 500, 200, 30),
        _item("消耗x60获取2倍奖励", 500, 560, 220, 30),
        _item("领取奖励", 850, 600, 100, 40),
        _item("精力", 100, 30, 50, 28), _item("240/240", 160, 30, 90, 28),
    ])


def _settlement_state(spec):
    """spec: '30' | '60' | '3' | '20' | 'split30' single-round OCR shapes."""
    items = [
        _item("历练成功", 600, 240, 160, 40),
        _item("获得", 540, 300, 60, 30), _item("1600", 610, 300, 80, 30),
    ]
    if spec == "split30":
        items += [_item("消耗：3", 500, 360, 100, 30), _item("0", 604, 361, 18, 28)]
    else:
        items += [_item(f"消耗：{spec}", 500, 360, 115 if len(spec) > 1 else 100, 30)]
    items += [
        _item("退出历练", 700, 600, 140, 34),
        _item("再次挑战", 860, 600, 140, 34),
        # PII sentinel in the UID strip that sc.shots_cleanup.mask_uid blacks out
        _item("UID:12345678", 20, 840, 180, 22),
    ]
    return _state(items)


class FakeEvidenceLive:
    """State-driven OCR script that mirrors Live.text()'s ' | ' join + cache."""

    def __init__(self, outdir, energy="240/240"):
        self.g = object()
        self.outdir = outdir
        self.current = _world_state(energy)
        self._pending = []
        self.last_ocr = None
        self.saved = []
        self.clicks = []
        self.presses = []

    def text(self):
        if self._pending:
            self.current = self._pending.pop(0)
        txt, items, frame = self.current
        self.last_ocr = {"frame": frame, "items": items}
        return txt

    def push_claim(self, spec):
        self._pending.extend([_panel_state(), _settlement_state(spec),
                              _settlement_state(spec), _world_state()])

    def frame(self):
        return self.current[2]

    def press(self, *a, **k):
        self.presses.append(a)

    def click(self, *a, **k):
        self.clicks.append(a)

    def click_text(self, word, *a, **k):
        return True

    def save(self, name, img=None):
        path = os.path.join(self.outdir, name if name.endswith(".png") else name + ".png")
        with open(path, "wb") as fh:
            fh.write(b"fake-png:%dx%d" % (img.shape[1], img.shape[0]))
        self.saved.append(path)
        return path


class FakeOcr:
    def __init__(self, script):
        self.script = script
        self.reads = 0

    def read(self, img, min_score=0.3):
        self.reads += 1
        return self.script.pop(0) if self.script else []


def _entry(**kw):
    base = {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
            "cost": 30, "mode": "fixed", "runs": 1, "enabled": True}
    base.update(kw)
    return base


def _train_scripted(specs, entries, energy="240/240", outdir=None):
    """Drive the real claim_reward/run path with scripted OCR screens."""
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    logs = []
    tmp = None
    try:
        if outdir is None:
            tmp = tempfile.TemporaryDirectory(prefix="sp_settle_test_")
            outdir = tmp.name
        live = FakeEvidenceLive(outdir, energy=energy)
        tr = training.Trainer(live, log=lambda *a: logs.append(" ".join(str(x) for x in a)))
        claims = iter(specs)
        optical = []
        for _ in specs:
            optical += [
                [("消耗x30获取奖励", 0.95, (500, 500, 200, 30)),
                 ("消耗x60获取2倍奖励", 0.95, (500, 560, 220, 30))],
                [("领取奖励", 0.95, (850, 600, 100, 40))],
            ]
        fake_ocr = FakeOcr(optical)

        def enter(**kw):
            if not kw.get("claim_only"):
                return "battle"
            live.push_claim(next(claims))
            ok = tr.claim_reward(open_panel=True, cost=kw["cost"])
            return "claimed" if ok else "claim_failed"

        tr.enter_battle = enter
        tr.fight = lambda *a, **k: "finished"
        tr.leave_battle_to_world = lambda *a, **k: True
        with mock.patch.object(vision, "Ocr", lambda: fake_ocr):
            res = tr.run(plan={"entries": entries}, simple_mode=True)
        return res, tr, live, logs, outdir, tmp
    finally:
        training.time.sleep = real_sleep


class _FakeCtx:
    def __init__(self):
        self.game = object()

    def get_game(self):
        return self.game


def _runner_plan(entries):
    return {"launch": False, "auto": True,
            "auto_sub": {"stamina": True, "vine": False, "coffee": False},
            "gift": False, "reward": False, "hotel": False, "end": False,
            "stamina_plan": {"entries": entries}}


def _run_runner(res, before, after):
    events = []
    plan = _runner_plan([_entry()])
    r = runner.DailyRunner(_FakeCtx(), plan, log=lambda *a: None, emit=events.append)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(runner, "is_world_text", return_value=True))
        stack.enter_context(mock.patch("sc.live.Live", _live_text("功能轮盘")))
        stack.enter_context(mock.patch.object(hub, "read_stamina", side_effect=[before, after]))
        stack.enter_context(mock.patch.object(training, "run_training", lambda *a, **k: res))
        r._ensure_world = lambda g: None
        report = r.run()
    ev = [e for e in events if e.get("type") == "result" and e.get("id") == "auto.stamina"][0]
    return ev, report


def _live_text(text):
    class FakeLive:
        def __init__(self, *a, **k):
            self.g = object()

        def text(self, *a, **k):
            return text

        def press(self, *a, **k):
            pass
    return FakeLive


def test_end_to_end_incident_misread3_confirmed_by_delta():
    res, tr, live, logs, outdir, tmp = _train_scripted(["3"], [_entry()], energy="59/240")
    try:
        # claim_reward recorded the raw OCR as evidence, not as confirmed cost
        info = tr.last_settlement
        assert tr.last_settlement_cost == 3 and info["reading"] == 3, info
        assert info["valid_tier"] is False and info["suspicious"] is True, info
        assert live.saved and os.path.exists(info["frame"]) and os.path.exists(info["json"]), info
        assert "_suspect_" in os.path.basename(info["frame"]), info["frame"]
        payload = json.load(open(info["json"], encoding="utf-8"))
        assert payload["suspicious"] is True and payload["planned_cost"] == 30, payload
        assert payload["parsed"]["reading"] == 3 and payload["parsed"]["valid_tier"] is False
        # raw OCR text + boxes retained; UID strip redacted in both text and items
        assert "[UID区域已遮挡]" in payload["ocr_text"] and "12345678" not in payload["ocr_text"]
        assert any(it["text"] == "消耗：3" and it["box"] == [500, 360, 100, 30]
                   for it in payload["items"]), payload["items"]
        assert any(it["text"] == "[UID区域已遮挡]" for it in payload["items"])
        assert "12345678" not in json.dumps(payload, ensure_ascii=False)

        # Trainer.run keeps a provisional expected 30 and marks it untrusted.
        assert res["planned_cost"] == 30 and res["claimed_costs"] == [30], res
        ev = res["claimed_cost_evidence"]
        assert len(ev) == 1 and ev[0]["reading"] == 3 and ev[0]["trusted"] is False
        assert ev[0]["expected"] == 30 and ev[0]["frame"] == info["frame"], ev
        assert res["runs_done"] == 1 and res["claims"] == 1, (res["runs_done"], res["claims"])

        # Runner: actual 59 -> 29, delta 30 confirms plan => ok, not mismatch.
        ev_ok, report = _run_runner(res, 59, 29)
        assert ev_ok["status"] == "ok" and ev_ok["detail"] == "", ev_ok
        assert report["ok"] is True, report
        actual = ev_ok["actual"]
        assert "战斗完成 1/1" in actual and "领奖 1/1" in actual, actual
        assert "OCR读数 3 异常" in actual and "实测精力 59→29" in actual and "确认消耗 30（预期 30）" in actual, actual
        assert "结算页确认消耗 3（预期" not in actual and "结算页确认消耗 3，" not in actual, actual

        # Same OCR reading but actual stamina did not drop 30 -> still failed.
        for after in (59, 56, 45):   # delta 0 / raw3 plausible / delta14 (regen16 > tolerance)
            ev_bad, _ = _run_runner(res, 59, after)
            assert ev_bad["status"] == "mismatch", (after, ev_bad)
            assert "OCR读数 3" in ev_bad["detail"] or "OCR读数 3" in ev_bad["actual"], ev_bad
        # delta 15 is still inside the documented natural-recovery tolerance
        ev_edge, _ = _run_runner(res, 59, 44)
        assert ev_edge["status"] == "ok" and "自然恢复约 +15" in ev_edge["actual"], ev_edge
        # Actual deduction 60 while plan was 30 -> failed even though OCR says 3.
        ev_over, _ = _run_runner(res, 89, 29)
        assert ev_over["status"] == "mismatch", ev_over
        assert "OCR读数 3" in ev_over["detail"] and "实测精力扣除 60" in ev_over["detail"], ev_over
    finally:
        if tmp is not None:
            tmp.cleanup()
    print("PASS e2e: misread 3 + actual delta 30 -> ok with truthful actual; evidence saved/redacted; bad deltas fail")


def test_end_to_end_split_digits_and_multi_round():
    # Split OCR tokens "消耗：3" + adjacent "0" are reconstructed to a trusted 30.
    res, tr, live, logs, outdir, tmp = _train_scripted(["split30"], [_entry()], energy="59/240")
    try:
        info = tr.last_settlement
        assert info["reading"] == 30 and info["valid_tier"] and info["repaired"] and info["suspicious"], info
        assert res["claimed_costs"] == [30] and res["claimed_cost_evidence"][0]["trusted"] is True
        assert res["claimed_cost_evidence"][0]["repaired"] is True
        payload = json.load(open(info["json"], encoding="utf-8"))
        assert payload["parsed"]["repaired"] is True
        texts = [it["text"] for it in payload["items"]]
        assert "消耗：3" in texts and "0" in texts, texts
        ev_ok, report = _run_runner(res, 59, 29)
        assert ev_ok["status"] == "ok" and report["ok"], ev_ok
        assert "结算页确认消耗 30（预期 30）" in ev_ok["actual"] and "OCR拆位" in ev_ok["actual"], ev_ok["actual"]
    finally:
        if tmp is not None:
            tmp.cleanup()

    # Three legal rounds: one x30 then two x60, each through real claim_reward.
    entries = [_entry(cost=30, runs=1),
               _entry(category="潜质探索", kind="燃烧实验", stage="二阶", cost=60, runs=2)]
    with tempfile.TemporaryDirectory(prefix="sp_settle_multi_") as d:
        res3, tr3, live3, logs3, outdir, tmp = _train_scripted(
            ["30", "60", "60"], entries, energy="240/240", outdir=d)
        assert res3["planned_runs"] == 3 and res3["planned_cost"] == 150, res3
        assert res3["claimed_costs"] == [30, 60, 60], res3["claimed_costs"]
        ev3 = res3["claimed_cost_evidence"]
        assert [e["reading"] for e in ev3] == [30, 60, 60], ev3
        assert all(e["trusted"] and not e["suspicious"] and e["expected"] == e["reading"] for e in ev3), ev3
        assert [e["entry"] for e in ev3] == [0, 1, 1], ev3
        assert len(live3.saved) == 3 and all(os.path.exists(e["evidence_json"]) for e in ev3), live3.saved
        for e in ev3:
            assert "_ok_" in os.path.basename(e["frame"]), e["frame"]
        ev_ok, report = _run_runner(res3, 240, 90)       # actual delta 150
        assert ev_ok["status"] == "ok" and report["ok"], ev_ok
        assert "结算页确认消耗 150（预期 150）" in ev_ok["actual"], ev_ok["actual"]
        # natural recovery of 2 during the three rounds is still ok
        ev_reg, _ = _run_runner(res3, 240, 92)           # delta 148, regen 2
        assert ev_reg["status"] == "ok" and "自然恢复约 +2" in ev_reg["actual"], ev_reg
        # only 120 actually spent against planned/confirmed 150 -> mismatch
        ev_short, _ = _run_runner(res3, 240, 120)
        assert ev_short["status"] == "mismatch", ev_short
        assert "实测精力仅扣除 120" in ev_short["detail"] and "少 30" in ev_short["detail"], ev_short
        # 160 actually deducted though OCR/page says 150 -> mismatch
        ev_over, _ = _run_runner(res3, 250, 90)
        assert ev_over["status"] == "mismatch" and "超过结算页确认的 150" in ev_over["detail"], ev_over
        assert "多扣 10" in ev_over["detail"], ev_over
    print("PASS e2e: split-digit repair trusted; legal multi-round [30,60,60] ok with regen and fails on short/over deduction")


def _runner_res(costs, evidence=None, planned_cost=30, planned_runs=1):
    out = {"results": ["finished", "claim:claimed"] * planned_runs,
           "planned_runs": planned_runs, "planned_cost": planned_cost,
           "claimed_costs": costs, "stop_reason": "",
           "entries": [{"kind": "实战锻炼", "status": "ok", "planned": planned_runs,
                        "done": planned_runs, "claimed": planned_runs, "reason": ""}]}
    if evidence is not None:
        out["claimed_cost_evidence"] = evidence
    return out


def test_runner_counterexamples_and_wrong_tier():
    # Legal OCR 30, actual stamina dropped 60 instead of 30 -> extra deduction caught.
    res = _runner_res([30], [_ev(30, 30)])
    ev, _ = _run_runner(res, 120, 60)          # delta 60
    assert ev["status"] == "mismatch", ev
    assert "多扣 30" in ev["detail"] and "实测精力扣除 60" in ev["detail"], ev
    # Legal OCR says 60 although plan selected 30, actual delta 60 -> mismatch (over-charge).
    res = _runner_res([60], [_ev(30, 60)])
    ev, _ = _run_runner(res, 90, 30)
    assert ev["status"] == "mismatch", ev
    assert "结算页每轮读数 60 与所选档位 30 不符" in ev["detail"] and "预期 30" in ev["detail"], ev
    # OCR misreads legal 60 where plan selected 30, but measured drop is exactly 30:
    # ok via measured override, and actual text says OCR did not match / was overridden.
    res = _runner_res([60], [_ev(30, 60)])
    ev, _ = _run_runner(res, 90, 60)          # delta 30
    assert ev["status"] == "ok" and "OCR读数 60 与实测不符" in ev["actual"], ev
    assert "实测精力 90→60（扣除 30）确认消耗 30" in ev["actual"], ev
    # same OCR 60 with actual drop 45..60 still fails as wrong/over charge.
    for before, after in ((105, 60), (105, 45)):   # delta45 / delta60
        ev, _ = _run_runner(res, before, after)
        assert ev["status"] == "mismatch", (before, after, ev)
    # OCR 30 matches plan, but stamina did not drop at all -> genuine no-deduction flagged.
    res = _runner_res([30], [_ev(30, 30)])
    ev, _ = _run_runner(res, 59, 59)
    assert ev["status"] == "mismatch" and "实测精力仅扣除 0" in ev["detail"], ev
    # Invalid OCR 20 and measured drop 20: consistent with under-charge -> mismatch, detail names 20.
    res = _runner_res([20], [_ev(30, 20, trusted=False)])
    ev, _ = _run_runner(res, 100, 80)
    assert ev["status"] == "mismatch" and "20" in ev["detail"] and "无法确认计划消耗 30" in ev["detail"], ev
    # OCR unreadable + actual delta 20 (< planned 30) -> mismatch, not silently accepted.
    res = _runner_res([30], [_ev(30, None, trusted=False)])
    ev, _ = _run_runner(res, 100, 80)
    assert ev["status"] == "mismatch" and "未读到" in ev["detail"] and "实测精力扣除 20" in ev["detail"], ev
    # OCR unreadable but actual delta exactly confirms 30 -> ok, says so honestly.
    res = _runner_res([30], [_ev(30, None, trusted=False)])
    ev, _ = _run_runner(res, 100, 70)
    assert ev["status"] == "ok" and "结算页未读到消耗" in ev["actual"] and "确认消耗 30" in ev["actual"], ev
    # Existing legacy mocked result without evidence: [20] still mismatch.
    res = _runner_res([20], None)
    ev, _ = _run_runner(res, 100, 80)
    assert ev["status"] == "mismatch" and "20" in ev["detail"], ev
    print("PASS runner: true over/under deduction, wrong legal tier, invalid OCR matching delta all fail")


def test_evidence_failure_is_nonfatal_and_redaction_mirrors_mask():
    # Save errors must never break a claim that already happened.
    class BadSave:
        def save(self, *a, **k):
            raise OSError("disk full")
    out = scost.write_settlement_evidence(BadSave(), FRAME, "x", [], {"status": "missing"}, 30, True)
    assert out == {"frame": None, "json": None}, out
    # UID strip box redacted; non-UID bottom/right boxes preserved
    items = [_item("UID:12345678", 20, 840, 180, 22), _item("消耗：30", 500, 360, 115, 30),
             _item("战力 123", 1300, 10, 100, 22)]
    red = scost.redact_uid_items(items, FRAME)
    assert red[0]["text"] == "[UID区域已遮挡]" and red[1]["text"] == "消耗：30"
    assert red[2]["text"] == "战力 123", red
    assert "12345678" not in json.dumps(red, ensure_ascii=False)
    print("PASS evidence: save failures swallowed; UID strip redacted, other OCR boxes kept")


def test_live_ocr_snapshot_cache():
    # The real Live.texts()/text() caches the exact frame + canonical items used.
    class Reader:
        def read(self, img, min_score=0.5):
            assert img is FRAME and min_score == 0.5
            return [("历练成功", 0.99, (600, 240, 160, 40)),
                    ("消耗：3", 0.98, (500, 360, 100, 30)),
                    ("0", 0.97, (604, 361, 18, 28))]
    live = object.__new__(sc_live.Live)
    live._ocr = Reader()
    live._auto_focus = False
    live.last_ocr = None
    live.frame = lambda: FRAME
    text = live.text()
    assert text == "历练成功 | 消耗：3 | 0", text
    snap = live.last_ocr
    assert snap["frame"] is FRAME and len(snap["items"]) == 3, snap
    assert snap["items"][1][2] == (500, 360, 100, 30), snap
    # Feeding that cached snapshot to the parser uses real geometry (30 repaired).
    parsed = scost.parse_settlement_reading(text, snap["items"])
    assert parsed["reading"] == 30 and parsed["repaired"] and parsed["used_geometry"], parsed
    print("PASS live: texts()/text() exposes same-frame OCR items and boxes")


def main():
    test_parse_perfect_and_normalization()
    test_parse_digit_split_geometry()
    test_parse_geometry_boundaries_and_anomalies()
    test_reconcile_legal_and_regen()
    test_reconcile_incident_misread_3()
    test_reconcile_true_overcharge_undercharge()
    test_reconcile_missing_and_multi_anomalies()
    test_reconcile_legal_ocr_conflict_resolved_only_by_delta()
    test_end_to_end_incident_misread3_confirmed_by_delta()
    test_end_to_end_split_digits_and_multi_round()
    test_runner_counterexamples_and_wrong_tier()
    test_evidence_failure_is_nonfatal_and_redaction_mirrors_mask()
    test_live_ocr_snapshot_cache()
    print("test_stamina_cost_offline OK")


if __name__ == "__main__":
    main()
