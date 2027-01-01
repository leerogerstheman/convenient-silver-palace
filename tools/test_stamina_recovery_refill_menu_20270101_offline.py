"""Offline replay of the real 2027-01-01 controlled one-item arrival UI.

Token texts/boxes below are copied from the masked OCR evidence of the single
authorized live attempt (run_20270101_190622): after the final confirm and reward
card dismissal, the game returns to the FIRST-LAYER refill dialog with map HUD
18->78 and the stabilizer card quantity 19->18. No game input is sent here.
"""
from __future__ import annotations

import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks import stamina_recovery as sr

BEFORE = [
    ("18/240", .999, [1323, 37, 66, 25]), ("2071", 1.0, [1445, 37, 50, 25]),
    ("精力补充", .992, [384, 218, 107, 35]), ("2PSUH", .678, [487, 218, 146, 45]),
    ("选择精力补充方式", .999, [452, 269, 128, 24]), ("19", .999, [700, 410, 26, 20]),
    ("2071", .999, [803, 409, 49, 21]), ("消耗1稳定剂补充60精力", .999, [663, 463, 209, 23]),
    ("下次恢复00:05:22丨完全恢复22:11:22", .935, [587, 551, 333, 20]),
    ("取消", 1.0, [610, 602, 44, 27]), ("确认", 1.0, [886, 602, 42, 26]),
    ("102ms", .992, [185, 845, 74, 21]),
]
FINAL = [
    ("18/240", 1.0, [1436, 38, 67, 24]), ("精力补充", .992, [459, 253, 107, 34]),
    ("PSUH", .709, [587, 256, 120, 41]), ("1/19", .999, [666, 392, 50, 26]),
    ("60", .997, [881, 395, 20, 17]), ("稳定剂", .999, [642, 423, 62, 25]),
    ("精力", 1.0, [842, 423, 44, 27]), ("兑换次数：1", .999, [723, 467, 94, 21]),
    ("19", 1.0, [908, 506, 24, 22]), ("取消", .999, [610, 567, 44, 26]),
    ("确认", .999, [886, 566, 42, 26]), ("103ms", .995, [185, 845, 74, 21]),
]
REWARD_PARTIAL = [("已获得", .992, [724, 171, 90, 36]), ("103ms", .995, [185, 845, 74, 21])]
REWARD_FULL = [("已获得", .992, [724, 171, 90, 36]), ("60", .999, [756, 521, 26, 20]),
               ("点击空白区域关闭", .990, [698, 787, 145, 24]), ("103ms", .995, [185, 845, 74, 21])]
AFTER = [
    ("78/240", .999, [1322, 37, 67, 25]), ("2071", 1.0, [1445, 37, 50, 25]),
    ("精力补充", .993, [384, 218, 107, 34]), ("PSUH", .708, [487, 218, 146, 45]),
    ("选择精力补充方式", .998, [450, 268, 130, 26]), ("18", .999, [700, 410, 26, 20]),
    ("2071", .999, [803, 409, 49, 21]), ("消耗1稳定剂补充60精力", .999, [663, 463, 209, 23]),
    ("下次恢复00:05:14丨完全恢复16:11:14", .951, [587, 551, 335, 20]),
    ("取消", 1.0, [610, 602, 44, 27]), ("确认", 1.0, [886, 602, 42, 26]),
    ("102ms", .996, [185, 845, 74, 21]),
]
MAP_AFTER_CANCEL = [("78/240", .999, [1323, 37, 66, 25]), ("2071", 1.0, [1445, 37, 50, 25])]
WORLD = [("功能轮盘Tab", .999, [1394, 824, 103, 23]), ("召唤马匹", .999, [1416, 688, 83, 23])]
INVENTORY_AFTER = [
    ("背包", 1.0, [87, 29, 35, 23]), ("贵重物", 1.0, [86, 50, 65, 29]),
    ("稳定剂", 1.0, [1128, 118, 89, 35]), ("消耗品", .993, [1127, 152, 58, 25]),
    ("x18", .966, [1126, 236, 48, 31]), ("使用后可恢复60点精力。", 1.0, [1133, 295, 189, 23]),
    ("使用", 1.0, [1312, 784, 43, 27]),
]


class RefillMenuReplayLive:
    """Replays the observed two-stage confirm, reward card, first-layer menu return,
    cancel/M world return and patched backpack stock read. Records every input."""

    def __init__(self, after_tokens=None, emit_reward=True, inventory_tokens=None):
        self.phase = "before"
        self.after_tokens = list(after_tokens) if after_tokens is not None else AFTER
        self.emit_reward = bool(emit_reward)
        self.inventory_tokens = list(inventory_tokens) if inventory_tokens is not None else INVENTORY_AFTER
        self.actions = []
        self.counts = {"first_confirm": 0, "final_confirm": 0, "reward_blank": 0,
                       "cancel": 0, "item_select": 0}

    def frame(self):
        return object()

    def texts(self, frame=None):
        p = self.phase
        if p == "before":
            return BEFORE
        if p == "after_first_click":
            self.phase = "final"
            return [("18/240", .999, [1323, 37, 66, 25]), ("102ms", .992, [185, 845, 74, 21])]
        if p == "final":
            return FINAL
        if p == "reward_partial":
            self.phase = "reward_full"
            return REWARD_PARTIAL
        if p == "reward_full":
            return REWARD_FULL
        if p == "refill_after":
            return self.after_tokens
        if p == "map_after_cancel":
            return MAP_AFTER_CANCEL
        if p == "world":
            return WORLD
        if p == "inventory":
            return self.inventory_tokens
        raise AssertionError(p)

    def click(self, x, y, *a, **k):
        x, y = round(float(x), 1), round(float(y), 1)
        self.actions.append(("click", x, y))
        p = self.phase
        if p == "before" and abs(x - 907) < 2 and abs(y - 615) < 2:
            self.phase = "after_first_click"; self.counts["first_confirm"] += 1
        elif p == "final" and abs(x - 907) < 2 and abs(y - 579) < 2:
            self.phase = "reward_partial" if self.emit_reward else "refill_after"
            self.counts["final_confirm"] += 1
        elif p == "reward_full" and abs(x - 300) < 2 and abs(y - 300) < 2:
            self.phase = "refill_after"; self.counts["reward_blank"] += 1
        elif p == "refill_after" and abs(x - 632) < 2 and abs(y - 615.5) < 2:
            self.phase = "map_after_cancel"; self.counts["cancel"] += 1
        elif p == "inventory" and (x, y) == (783.0, 421.0):
            self.counts["item_select"] += 1
        else:
            raise AssertionError(("unexpected click", p, x, y))

    def press(self, key, *a, **k):
        self.actions.append(("press", key))
        p = self.phase
        if key == "m" and p == "map_after_cancel":
            self.phase = "world"
        elif key == "b" and p == "world":
            self.phase = "inventory"
        elif key == "b" and p == "inventory":
            self.phase = "world"
        else:
            raise AssertionError(("unexpected key", p, key))


def test_dialog_quantity_parser_and_decrement_guard():
    before = sr.parse_dialog_state(BEFORE)
    after = sr.parse_dialog_state(AFTER)
    final = sr.parse_dialog_state(FINAL)
    assert before["ready"] and before["offer_quantity"] == 19 and before["stamina"] == 18, before
    assert after["ready"] and after["offer_quantity"] == 18 and after["stamina"] == 78, after
    # Second-layer final confirm is NOT the first-layer offer quantity.
    assert final["present"] and not final["phrase"] and final["offer_quantity"] is None, final
    reward = sr.parse_dialog_state(REWARD_FULL)
    assert reward["offer_quantity"] is None and not reward["present"]
    # Currency card 2071 (x~803) must never be mistaken for the stabilizer quantity.
    assert sr._refill_menu_decrement_verified(18, 19) is True
    for bad_after, bad_before in ((19, 19), (17, 19), (20, 19), (18, 18), (18, None),
                                  (None, 19), (True, 19), (18.0, 19), ("18", 19),
                                  (0, 0), (-1, 0)):
        assert sr._refill_menu_decrement_verified(bad_after, bad_before) is False, (bad_after, bad_before)
    print("PASS first-layer offer quantity 19->18 parsed only at fixed card position; decrement guard rejects spoof/mismatch")


def test_real_sequence_replay_now_confirms_and_credits_60():
    fake = RefillMenuReplayLive()
    drv = sr.MapStaminaRecoveryUI(fake, sleep=lambda *a: None, evidence_dir="")
    out = drv.confirm_use(before_stock=19, before_stamina=18)
    assert out["dispatched"] is True and out["confirm_clicks"] == 2, out
    assert out["secondary_confirmation_seen"] is True and out["final_confirmation_clicked"] is True
    assert out["reward_obtained_seen"] is True
    assert out["before_offer_quantity"] == 19 and out["after_offer_quantity"] == 18, out
    assert out["accepted_hud"] is True and out["accepted_via_refill_menu"] is True, out
    assert out["accepted_raw_credit"] == 60, out
    assert out["dialog_gone_observed"] is False and out["world"] is True, out
    assert out["before_stamina"] == 18 and out["after_stamina"] == 78, out
    assert out["before_stock"] == 19 and out["after_stock"] == 18 and out["reason"] == "", out
    # Exactly the two authorized confirm clicks, one reward blank, one cancel, one grid select.
    assert fake.counts == {"first_confirm": 1, "final_confirm": 1, "reward_blank": 1,
                           "cancel": 1, "item_select": 1}, fake.counts
    clicks = [a[1:] for a in fake.actions if a[0] == "click"]
    assert clicks == [(907.0, 615.0), (907.0, 579.0), (300.0, 300.0), (632.0, 615.5), (783.0, 421.0)], clicks
    presses = [a[1] for a in fake.actions if a[0] == "press"]
    assert presses == ["m", "b", "b"], presses
    for x, y in clicks:
        assert not (abs(x - 1312) < 2 and abs(y - 784) < 2), "never click 使用"
    # The driver now exposes raw observed effect; controller accounting must credit 60.
    ev = sr.StaminaRecoveryController._make_event(out, 1, 19, 18)
    assert ev["confirmed"] is True and ev["observed_gain"] == 60 and ev["restored"] == 60, ev
    assert ev["nominal"] == 60 and ev["cap_loss"] == 0 and ev["natural_gain"] == 0, ev
    report = {"events": [ev], "confirmed_uses": 1, "restored_total": 60, "status": "used"}
    v = sr.verified_recovery_credit(report)
    assert (v["credit"], v["uses"], v["observed_gain"]) == (60, 1, 60), v
    txt = sr.report_text(report)
    assert "稳定剂 19→18" in txt and "精力 18→78" in txt and "实增 +60" in txt and "有效入账 +60" in txt, txt
    print("PASS real UI replay: reward dismissed -> first-layer refill menu q19->18, HUD 18->78, cancel/world, stock 19->18 => confirmed +60")


def _tokens_with_stamina(stamina_text):
    toks = list(AFTER)
    toks[0] = (stamina_text, .999, [1322, 37, 67, 25])
    return toks


def _tokens_with_stamina_offer(stamina_text, offer_text="18"):
    toks = _tokens_with_stamina(stamina_text)
    out = []
    for tok in toks:
        if tok[0] == "18" and tok[2][0] == 700:
            out.append((offer_text, tok[1], tok[2]))
        else:
            out.append(tok)
    return out


def _tokens_inventory_stock(stock_text):
    return [(stock_text if tok[0] == "x18" else tok[0], tok[1], tok[2]) for tok in INVENTORY_AFTER]


def _gate_out(before_stamina=18, before_q=19):
    return {"final_confirmation_clicked": True, "reward_obtained_seen": True,
            "before_stamina": before_stamina, "before_offer_quantity": before_q}


def test_post_reward_gate_uses_raw_credit_rule_and_accepts_capped_B():
    after = sr.parse_dialog_state(AFTER)
    # Real low-stamina first-layer return: HUD 18->78, card 19->18 accepted via menu.
    assert sr._post_reward_arrival_verified(_gate_out(18), after, 78, True) == (True, True)
    # Also accepts natural +1: 179->240 => item credit 60, natural excluded by raw helper.
    capped61 = _tokens_with_stamina("240/240")
    assert sr._post_reward_arrival_verified(_gate_out(179), sr.parse_dialog_state(capped61), 240, True) == (True, True)
    assert sr._post_reward_arrival_verified(_gate_out(180), sr.parse_dialog_state(capped61), 240, True) == (True, True)
    # Capped B: actual gain 1..59 (<60) must be accepted by the DRIVER too, not timed out.
    for before, expected_credit in ((181, 59), (182, 58), (183, 57), (200, 40), (239, 1)):
        ds_menu = sr.parse_dialog_state(capped61)
        assert ds_menu["offer_quantity"] == 18 and ds_menu["stamina"] == 240
        assert sr._post_reward_arrival_verified(_gate_out(before), ds_menu, 240, True) == (True, True), before
        raw = sr._recovery_credit_from_raw(before, 240)
        assert raw["accepted"] is True and raw["credit"] == expected_credit
        ev = sr.StaminaRecoveryController._make_event(
            {"dispatched": True, "before_stock": 19, "after_stock": 18,
             "before_stamina": before, "after_stamina": 240, "reason": ""}, 1, 19, before)
        assert ev["confirmed"] is True and ev["restored"] == expected_credit and ev["observed_gain"] == 240 - before
        assert ev["cap_loss"] == 60 - expected_credit and ev["natural_gain"] == 0, ev
        v = sr.verified_recovery_credit({"events": [ev], "confirmed_uses": 1, "restored_total": expected_credit})
        assert v["credit"] == expected_credit and v["uses"] == 1
    # Bare map HUD also accepted for normal +60 and capped B +58 after reward dismissal.
    bare78 = sr.parse_dialog_state([("78/240", .999, [1323, 37, 66, 25])])
    bare240 = sr.parse_dialog_state([("240/240", .999, [1323, 37, 66, 25])])
    assert sr._post_reward_arrival_verified(_gate_out(18), bare78, 78, True) == (True, False)
    assert sr._post_reward_arrival_verified(_gate_out(182), bare240, 240, True) == (True, False)
    # Overflow A 242 with observed +60 is accepted (raw helper full credit 60).
    overflow242 = sr.parse_dialog_state(_tokens_with_stamina("242/240"))
    assert sr._post_reward_arrival_verified(_gate_out(182), overflow242, 242, True) == (True, True)
    # Old/unchanged readings, short/excess/C outcomes are rejected.
    for before, now in ((18, 18), (18, 60), (182, 182), (182, 239), (200, 220), (200, 241),
                        (200, 242), (240, 240), (18, None), (True, 78)):
        ds = sr.parse_dialog_state([(("%s/240" % now), .999, [1323, 37, 66, 25])]) if now is not None else {}
        assert sr._post_reward_arrival_verified(_gate_out(before), ds, now, True) == (False, False), (before, now)
    # Missing reward / reward not dismissed / no final confirm / missing or unchanged card count rejected.
    assert sr._post_reward_arrival_verified({**_gate_out(18), "reward_obtained_seen": False}, after, 78, True) == (False, False)
    assert sr._post_reward_arrival_verified(_gate_out(18), after, 78, False) == (False, False)
    assert sr._post_reward_arrival_verified({**_gate_out(18), "final_confirmation_clicked": False}, after, 78, True) == (False, False)
    for bad_q in (19, 17, None, True, 18.0):
        toks = list(AFTER)
        if bad_q is None:
            toks = [x for x in toks if not (x[0] == "18" and x[2][0] == 700)]
        else:
            toks = [((str(bad_q) if x[0] == "18" and x[2][0] == 700 else x[0]), x[1], x[2]) for x in toks]
        ds_bad = sr.parse_dialog_state(toks)
        assert sr._post_reward_arrival_verified(_gate_out(18), ds_bad, 78, True) == (False, False), bad_q
    print("PASS raw arrival gate: capped B gains 1..59 accepted with real credit; short/old/no-reward/bad-quantity rejected")


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        self.t += 0.5
        return self.t


def test_no_reward_or_stale_value_times_out_without_retry_or_confirm():
    # No reward page observed: even though the HUD later shows 78 and card 18, the
    # post-reward gate stays closed -> timeout, no cancel, no stock credit, no retry.
    fake = RefillMenuReplayLive(emit_reward=False)
    drv = sr.MapStaminaRecoveryUI(fake, sleep=lambda *a: None, evidence_dir="")
    with mock.patch.object(sr.time, "time", side_effect=_Clock()):
        out = drv.confirm_use(before_stock=19, before_stamina=18)
    assert out["dispatched"] is True and out["confirm_clicks"] == 2 and out["final_confirmation_clicked"] is True
    assert out["reward_obtained_seen"] is False and out["accepted_hud"] is False
    assert out["accepted_via_refill_menu"] is False and out["accepted_raw_credit"] is None
    assert out["after_stamina"] == 78 and out["after_offer_quantity"] == 18
    assert out["world"] is False and out["dialog_gone_observed"] is False
    assert out["reason"] == "world_not_confirmed_after_use", out
    assert fake.counts == {"first_confirm": 1, "final_confirm": 1, "reward_blank": 0,
                           "cancel": 0, "item_select": 0}, fake.counts
    clicks = [a[1:] for a in fake.actions if a[0] == "click"]
    assert clicks == [(907.0, 615.0), (907.0, 579.0)], clicks
    assert [a for a in fake.actions if a[0] == "press"] == []
    ev = sr.StaminaRecoveryController._make_event(out, 1, 19, 18)
    assert ev["confirmed"] is False and ev["restored"] == 0 and ev["after_stock"] is None
    assert sr.verified_recovery_credit({"events": [ev], "confirmed_uses": 0, "restored_total": 0})["credit"] == 0

    # Reward seen+dismissed and card 19->18, but map HUD still shows the OLD value 18
    # (no gain). Raw rule rejects; timeout again leaves no cancel/retry/stock result.
    stale = _tokens_with_stamina("18/240")
    fake2 = RefillMenuReplayLive(after_tokens=stale, emit_reward=True)
    drv2 = sr.MapStaminaRecoveryUI(fake2, sleep=lambda *a: None, evidence_dir="")
    with mock.patch.object(sr.time, "time", side_effect=_Clock()):
        out2 = drv2.confirm_use(before_stock=19, before_stamina=18)
    assert out2["dispatched"] is True and out2["confirm_clicks"] == 2 and out2["reward_obtained_seen"] is True
    assert out2["accepted_hud"] is False and out2["accepted_via_refill_menu"] is False
    assert out2["after_stamina"] == 18 and out2["after_offer_quantity"] == 18
    assert out2["after_stock"] is None and out2["world"] is False and out2["accepted_raw_credit"] is None
    assert out2["reason"] == "world_not_confirmed_after_use", out2
    assert fake2.counts == {"first_confirm": 1, "final_confirm": 1, "reward_blank": 1,
                            "cancel": 0, "item_select": 0}, fake2.counts
    clicks2 = [a[1:] for a in fake2.actions if a[0] == "click"]
    assert clicks2 == [(907.0, 615.0), (907.0, 579.0), (300.0, 300.0)], clicks2
    assert [a for a in fake2.actions if a[0] == "press"] == []
    ev2 = sr.StaminaRecoveryController._make_event(out2, 1, 19, 18)
    assert ev2["confirmed"] is False and ev2["restored"] == 0
    print("PASS no-reward and stale-value replays time out unverified: only two confirms once/one blank, no cancel/retry/use/stock credit")


def test_driver_level_negative_timeouts_and_wrong_stock_zero_credit():
    # Driver-level timeout replays: reward seen+dismissed, but the settled reading
    # must still pass the raw rule and card decrement. All must time out unverified
    # with only the two confirm clicks once, no retry/cancel/use, zero stock credit.
    variants = [
        ("quantity_not_decremented", _tokens_with_stamina_offer("78/240", "19"), 18, 78, 19),
        ("uncapped_short_gain_42", _tokens_with_stamina_offer("60/240", "18"), 18, 60, 18),
        ("near_cap_182_to_239_gain_57", _tokens_with_stamina_offer("239/240", "18"), 182, 239, 18),
    ]
    for label, toks, before, expected_hud, expected_offer in variants:
        fake = RefillMenuReplayLive(after_tokens=toks, emit_reward=True)
        drv = sr.MapStaminaRecoveryUI(fake, sleep=lambda *a: None, evidence_dir="")
        with mock.patch.object(sr.time, "time", side_effect=_Clock()):
            out = drv.confirm_use(before_stock=19, before_stamina=before)
        assert out["dispatched"] is True and out["confirm_clicks"] == 2 and out["reward_obtained_seen"] is True, (label, out)
        assert out["accepted_hud"] is False and out["accepted_via_refill_menu"] is False, (label, out)
        assert out["accepted_raw_credit"] is None and out["after_stock"] is None and out["world"] is False, (label, out)
        assert out["after_stamina"] == expected_hud and out["after_offer_quantity"] == expected_offer, (label, out)
        assert out["reason"] == "world_not_confirmed_after_use", (label, out)
        # A reward blank was clicked once; NO cancel/grid click and NO M/B press.
        assert fake.counts == {"first_confirm": 1, "final_confirm": 1, "reward_blank": 1,
                               "cancel": 0, "item_select": 0}, (label, fake.counts)
        clicks = [a[1:] for a in fake.actions if a[0] == "click"]
        assert clicks == [(907.0, 615.0), (907.0, 579.0), (300.0, 300.0)], (label, clicks)
        assert [a for a in fake.actions if a[0] == "press"] == [], label
        ev = sr.StaminaRecoveryController._make_event(out, 1, 19, before)
        assert ev["confirmed"] is False and ev["restored"] == 0 and ev["after_stock"] is None, (label, ev)
        assert sr.verified_recovery_credit({"events": [ev], "confirmed_uses": 0, "restored_total": 0})["credit"] == 0

    # UI arrival is credible and accepted, but post inventory read returns WRONG
    # stock (unchanged x19 or deducted twice x17). Driver does not retry; accounting
    # _make_event must reject stock delta != -1 with zero credit -> controller
    # unverified, no further confirm.
    for stock_text, expected_token in (("x19", "stock_delta_+0_not_-1"), ("x17", "stock_delta_+2_not_-1")):
        fake = RefillMenuReplayLive(inventory_tokens=_tokens_inventory_stock(stock_text))
        drv = sr.MapStaminaRecoveryUI(fake, sleep=lambda *a: None, evidence_dir="")
        out = drv.confirm_use(before_stock=19, before_stamina=18)
        assert out["accepted_hud"] is True and out["accepted_via_refill_menu"] is True
        assert out["accepted_raw_credit"] == 60 and out["world"] is True
        assert out["after_stamina"] == 78 and out["after_stock"] == int(stock_text[1:])
        assert fake.counts == {"first_confirm": 1, "final_confirm": 1, "reward_blank": 1,
                               "cancel": 1, "item_select": 1}, (stock_text, fake.counts)
        ev = sr.StaminaRecoveryController._make_event(out, 1, 19, 18)
        assert ev["dispatched"] is True and ev["confirmed"] is False and ev["restored"] == 0, (stock_text, ev)
        assert ev["before_stock"] == 19 and ev["after_stock"] == int(stock_text[1:])
        assert ev["observed_gain"] == 60 and ev["reason"] == expected_token, (stock_text, ev)
        assert sr.verified_recovery_credit({"events": [ev], "confirmed_uses": 0, "restored_total": 0})["credit"] == 0
        clicks = [a[1:] for a in fake.actions if a[0] == "click"]
        assert clicks == [(907.0, 615.0), (907.0, 579.0), (300.0, 300.0), (632.0, 615.5), (783.0, 421.0)], clicks
    print("PASS driver-level negatives: no-decrement/short/near-cap time out unverified; wrong stock delta -> confirmed false/credit0 no retry")


def main():
    test_dialog_quantity_parser_and_decrement_guard()
    test_real_sequence_replay_now_confirms_and_credits_60()
    test_post_reward_gate_uses_raw_credit_rule_and_accepts_capped_B()
    test_no_reward_or_stale_value_times_out_without_retry_or_confirm()
    test_driver_level_negative_timeouts_and_wrong_stock_zero_credit()
    print("test_stamina_recovery_refill_menu_20270101_offline OK")


if __name__ == "__main__":
    main()
