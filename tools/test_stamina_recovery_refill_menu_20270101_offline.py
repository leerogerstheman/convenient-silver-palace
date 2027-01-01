"""Offline replay of the real 2027-01-01 controlled one-item arrival UI.

Token texts/boxes below are copied from the masked OCR evidence of the single
authorized live attempt (run_20270101_190622): after the final confirm and reward
card dismissal, the game returns to the FIRST-LAYER refill dialog with map HUD
18->78 and the stabilizer card quantity 19->18. No game input is sent here.
"""
from __future__ import annotations

import os
import sys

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

    def __init__(self):
        self.phase = "before"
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
            return AFTER
        if p == "map_after_cancel":
            return MAP_AFTER_CANCEL
        if p == "world":
            return WORLD
        if p == "inventory":
            return INVENTORY_AFTER
        raise AssertionError(p)

    def click(self, x, y, *a, **k):
        x, y = round(float(x), 1), round(float(y), 1)
        self.actions.append(("click", x, y))
        p = self.phase
        if p == "before" and abs(x - 907) < 2 and abs(y - 615) < 2:
            self.phase = "after_first_click"; self.counts["first_confirm"] += 1
        elif p == "final" and abs(x - 907) < 2 and abs(y - 579) < 2:
            self.phase = "reward_partial"; self.counts["final_confirm"] += 1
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


def main():
    test_dialog_quantity_parser_and_decrement_guard()
    test_real_sequence_replay_now_confirms_and_credits_60()
    print("test_stamina_recovery_refill_menu_20270101_offline OK")


if __name__ == "__main__":
    main()
