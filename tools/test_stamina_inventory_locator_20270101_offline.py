"""Offline tests for the 2027-01-01 inventory locator follow-up.

Real read-only evidence: the 贵重物 grid shifted right by one column (~115 px),
so the old fixed stock cell (668,421) selected 「历练的秘藏箱」(礼包 x8) while
稳定剂 (x19) was at (783,421). read_inventory now tries conservative candidate
cells, each requiring the exact stableizer title + description again; wrong items
are never accepted and use/confirm is never clicked. Fake Live only, temp files.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks import stamina_recovery as sr

STABLE = {"title": "稳定剂", "type": "消耗品", "stock": 19, "desc": "使用后可恢复60点精力。"}
GIFT = {"title": "历练的秘藏箱", "type": "礼包", "stock": 8,
        "desc": "使用后可以从英雄的历练x1、护卫的历练x1中选择一个。"}
WRONG_ITEM = {"title": "审视弹", "type": "破幕道具", "stock": 1,
              "desc": "仅在思维空间中出现，拥有黄金比例的子弹。"}


class InventoryFakeLive:
    """Minimal B/E/click inventory UI double; records every key/click coordinate."""

    def __init__(self, items, open_category="动机"):
        self.items = {cat: {tuple(cell): dict(item) for cell, item in cells.items()}
                      for cat, cells in items.items()}
        self.open_category = open_category
        self.screen = "world"
        self.category = None
        self.detail = None
        self.keys = []
        self.clicks = []

    def frame(self):
        return object()

    def press(self, key, *a, **k):
        self.keys.append(key)
        if key == "b":
            if self.screen == "world":
                self.screen = "inventory"
                self.category = self.open_category
                self.detail = None
            elif self.screen == "inventory":
                self.screen = "world"
                self.category = None
                self.detail = None
            else:
                raise AssertionError(self.screen)
        elif key == "e" and self.screen == "inventory":
            cats = list(sr.INVENTORY_CATEGORIES)
            idx = cats.index(self.category) if self.category in cats else 0
            self.category = cats[(idx + 1) % len(cats)]
            self.detail = None
        else:
            raise AssertionError(("unexpected key", key, self.screen))

    def click(self, x, y, *a, **k):
        self.clicks.append((x, y))
        assert self.screen == "inventory", "click outside inventory"
        cell = self.items.get(self.category, {}).get((x, y))
        self.detail = dict(cell) if cell is not None else None

    def texts(self, frame=None):
        if self.screen == "world":
            return [("功能轮盘Tab", .99, [1394, 824, 104, 23]), ("召唤马匹", .99, [1416, 688, 83, 23])]
        toks = [("背包", .99, [87, 29, 35, 23]), (self.category, .99, [86, 50, 65, 29])]
        d = self.detail or {}
        if d:
            toks.append((d["title"], .999, [1129, 120, 88, 32]))
            toks.append((d.get("type", "消耗品"), .99, [1127, 152, 57, 25]))
            if d.get("stock") is not None:
                toks.append(("x%d" % int(d["stock"]), .97, [1126, 236, 48, 30]))
            if d.get("desc"):
                toks.append((d["desc"], .999, [1132, 295, 190, 23]))
            # A real 使用 button is present for usable items in the right panel;
            # the locator must never click it.
            toks.append(("使用", .999, [1312, 784, 43, 27]))
        return toks


def _driver(fake, evidence_dir=""):
    return sr.MapStaminaRecoveryUI(fake, sleep=lambda *a: None, evidence_dir=evidence_dir)


def test_current_layout_selects_783_first(tmp):
    assert sr.STOCK_CELL_XY == (783, 421) and sr.LEGACY_STOCK_CELL_XY == (668, 421)
    # Exact observed current row-3 enumeration: eight occupied item cells only;
    # no row-4/unobserved/blank/right-panel coordinates (1013 belongs to rows 1/2).
    assert sr.STOCK_CELL_CANDIDATES == ((783, 421), (668, 421), (898, 421), (553, 421),
                                        (438, 421), (323, 421), (208, 421), (93, 421))
    assert len(sr.STOCK_CELL_CANDIDATES) == 8 and len(set(sr.STOCK_CELL_CANDIDATES)) == 8
    assert all(y == 421 for _x, y in sr.STOCK_CELL_CANDIDATES)
    assert (1013, 421) not in sr.STOCK_CELL_CANDIDATES
    fake = InventoryFakeLive({"贵重物": {(783, 421): STABLE, (668, 421): GIFT}})
    drv = _driver(fake)
    out = drv.read_inventory()
    assert out["ok"] is True and out["stock"] == 19 and out["reason"] == "", out
    assert out["matched_cell"] == [783, 421] and out["evidence"] == ""
    assert out["cell_attempts"] == [{"cell": [783, 421], "identity_ok": True, "stock_known": True}]
    # One read-only selection at the current verified cell; B/E navigation only.
    assert fake.clicks == [(783, 421)], fake.clicks
    assert fake.keys == ["b", "e", "e", "e", "e", "e", "b"], fake.keys
    assert fake.screen == "world" and fake.category is None
    assert (1312, 784) not in fake.clicks
    print("PASS current layout: B -> inherited 动机 -> 5xE -> 贵重物 -> (783,421) 稳定剂 x19, B closes world")


def test_legacy_and_right_neighbour_fallback(tmp):
    # Old 2026-12-31 layout: legacy (668,421) still holds the stableizer. Current
    # first candidate is a wrong item, so the locator must continue and accept 668.
    fake = InventoryFakeLive({"贵重物": {(783, 421): GIFT, (668, 421): STABLE}})
    out = _driver(fake).read_inventory()
    assert out["ok"] is True and out["stock"] == 19 and out["matched_cell"] == [668, 421], out
    assert fake.clicks == [(783, 421), (668, 421)], fake.clicks
    assert out["cell_attempts"] == [
        {"cell": [783, 421], "identity_ok": False, "stock_known": True},
        {"cell": [668, 421], "identity_ok": True, "stock_known": True}]
    assert fake.keys[-1] == "b" and fake.screen == "world"
    # If future items push the stableizer further right, next candidates work too.
    fake2 = InventoryFakeLive({"贵重物": {(783, 421): GIFT, (668, 421): WRONG_ITEM, (898, 421): STABLE}})
    out2 = _driver(fake2).read_inventory()
    assert out2["ok"] is True and out2["matched_cell"] == [898, 421]
    assert fake2.clicks == [(783, 421), (668, 421), (898, 421)], fake2.clicks
    assert (1312, 784) not in fake2.clicks and fake2.screen == "world"
    print("PASS legacy (668,421) and right-neighbour (898,421) fallback with re-verification each cell")


def test_wrong_items_never_accepted_and_no_use_click(tmp):
    # Exact title mismatch with a tantalising desc, and exact-looking title with a
    # wrong desc + x19 count, plus the real gift box at the legacy cell. None is
    # the stableizer, so every candidate is rejected and stock stays unread.
    decoy_desc = {"title": "雪酪", "type": "消耗品", "stock": 19, "desc": "使用后可恢复60点精力。"}
    decoy_title = {"title": "稳定剂", "type": "消耗品", "stock": 19, "desc": "这是另一种道具说明。"}
    gift19 = {"title": "历练的秘藏箱", "type": "礼包", "stock": 19,
              "desc": "使用后可以从英雄的历练x1、护卫的历练x1中选择一个。"}
    fake = InventoryFakeLive({"贵重物": {(783, 421): decoy_title, (668, 421): gift19, (553, 421): decoy_desc}})
    drv = _driver(fake)
    out = drv.read_inventory()
    assert out["ok"] is False and out["stock"] is None, out
    assert out["reason"] == "item_identity_unverified", out
    assert out["matched_cell"] is None and out["evidence"] == ""
    assert len(out["cell_attempts"]) == len(sr.STOCK_CELL_CANDIDATES)
    assert all(a["identity_ok"] is False for a in out["cell_attempts"])
    assert fake.clicks == list(sr.STOCK_CELL_CANDIDATES), fake.clicks
    assert len(fake.clicks) == len(set(fake.clicks))
    # Only grid selection coordinates were clicked: never the 使用/confirm area.
    for x, y in fake.clicks:
        assert y == 421 and x in {c[0] for c in sr.STOCK_CELL_CANDIDATES}, (x, y)
        assert (x, y) != (1312, 784) and y < 500
    assert fake.keys == ["b", "e", "e", "e", "e", "e", "b"] and fake.screen == "world"
    print("PASS decoy title/desc/count rejected on every cell; no 使用 click; returns item_identity_unverified")


def test_identity_seen_but_stock_unreadable_stops_on_that_cell(tmp):
    no_stock = {"title": "稳定剂", "type": "消耗品", "stock": None, "desc": "使用后可恢复60点精力。"}
    fake = InventoryFakeLive({"贵重物": {(898, 421): STABLE, (783, 421): no_stock}})
    out = _driver(fake).read_inventory()
    assert out["ok"] is False and out["stock"] is None, out
    assert out["reason"] == "item_stock_unreadable" and out["matched_cell"] == [783, 421], out
    assert len(out["cell_attempts"]) == 1 and out["cell_attempts"][0]["identity_ok"] is True
    assert out["cell_attempts"][0]["cell"] == [783, 421]
    assert out["cell_attempts"][0]["stock_known"] is False
    # Identity confirmed on the first cell: do NOT wander to other candidate cells.
    assert fake.clicks == [(783, 421)], fake.clicks
    assert fake.keys == ["b", "e", "e", "e", "e", "e", "b"] and fake.screen == "world"
    print("PASS identity confirmed but stock unreadable -> item_stock_unreadable, stops on that cell, closes world")


def test_verified_cell_cache_reused_and_stale_cache_recovers(tmp):
    # First call in a fresh driver falls back to right neighbour (898) and caches it.
    fake = InventoryFakeLive({"贵重物": {(783, 421): GIFT, (668, 421): WRONG_ITEM, (898, 421): STABLE}})
    drv = _driver(fake)
    out1 = drv.read_inventory()
    assert out1["ok"] is True and out1["matched_cell"] == [898, 421], out1
    assert out1["cell_cache_used"] is False
    assert fake.clicks == [(783, 421), (668, 421), (898, 421)], fake.clicks
    assert drv._verified_stock_cell == (898, 421)
    # Second call in the same driver reuses the cached verified cell first; it is
    # still selected and re-verified by OCR identity, giving one click only.
    fake.clicks.clear(); fake.keys.clear()
    out2 = drv.read_inventory()
    assert out2["ok"] is True and out2["stock"] == 19 and out2["matched_cell"] == [898, 421]
    assert out2["cell_cache_used"] is True and drv._verified_stock_cell == (898, 421)
    assert out2["cell_attempts"] == [{"cell": [898, 421], "identity_ok": True, "stock_known": True}]
    assert fake.clicks == [(898, 421)], fake.clicks
    assert fake.keys == ["b", "e", "e", "e", "e", "e", "b"] and fake.screen == "world"
    # Layout changes again mid-session: cached 898 is now a gift box, stableizer
    # moved to 553. Stale cache must fail strict identity, be dropped, and the
    # full enumeration resumes from the top until the real stableizer is found.
    fake.items["贵重物"] = {(898, 421): GIFT, (783, 421): WRONG_ITEM, (668, 421): WRONG_ITEM,
                            (553, 421): STABLE}
    fake.clicks.clear(); fake.keys.clear()
    out3 = drv.read_inventory()
    assert out3["ok"] is True and out3["matched_cell"] == [553, 421], out3
    assert out3["cell_cache_used"] is True
    assert fake.clicks == [(898, 421), (783, 421), (668, 421), (553, 421)], fake.clicks
    assert out3["cell_attempts"][0] == {"cell": [898, 421], "identity_ok": False, "stock_known": True}
    assert all(a["identity_ok"] is False for a in out3["cell_attempts"][:-1])
    assert out3["cell_attempts"][-1] == {"cell": [553, 421], "identity_ok": True, "stock_known": True}
    assert drv._verified_stock_cell == (553, 421)
    # New verified cell now cached in turn.
    fake.clicks.clear()
    out4 = drv.read_inventory()
    assert out4["ok"] is True and out4["cell_cache_used"] is True and out4["matched_cell"] == [553, 421]
    assert fake.clicks == [(553, 421)] and fake.screen == "world"
    # Nothing matches: stale cache and full row are exhausted, cache cleared, no
    # use/confirm/right-panel click ever sent.
    fake.items["贵重物"] = {(553, 421): GIFT, (783, 421): WRONG_ITEM}
    fake.clicks.clear()
    out5 = drv.read_inventory()
    assert out5["ok"] is False and out5["reason"] == "item_identity_unverified"
    assert out5["matched_cell"] is None and drv._verified_stock_cell is None
    assert fake.clicks == [(553, 421), (783, 421), (668, 421), (898, 421),
                           (438, 421), (323, 421), (208, 421), (93, 421)], fake.clicks
    assert (1312, 784) not in fake.clicks and all(y == 421 for _x, y in fake.clicks)
    assert fake.screen == "world" and fake.keys[-1] == "b"
    print("PASS verified-cell cache reused with re-verification; stale cache invalidated; exhaustive miss never clicks use")


def test_inherited_target_category_and_redacted_evidence(tmp):
    # If the backpack is already remembering 贵重物, no E press is needed.
    fake = InventoryFakeLive({"贵重物": {(783, 421): STABLE}}, open_category="贵重物")
    out = _driver(fake).read_inventory()
    assert out["ok"] is True and out["stock"] == 19 and out["matched_cell"] == [783, 421]
    assert fake.keys == ["b", "b"] and fake.clicks == [(783, 421)] and fake.screen == "world"
    # Evidence JSON must drop OCR account-label variants / long digit runs too,
    # while retaining the ordinary game tokens the audit needs. PNG remains masked.
    import numpy as np
    ev = tmp / "evidence"
    drv = sr.MapStaminaRecoveryUI(object(), evidence_dir=str(ev))
    drv._last_frame = np.full((870, 1538, 3), 30, dtype=np.uint8)
    drv._last_items = [("UID:123456789", 1, [0, 800, 200, 30]),
                       ("JID:3600433690", .97, [44, 845, 116, 20]),
                       ("1234567890", .99, [50, 850, 100, 20]),
                       ("U1D:9988776655", .9, [44, 845, 116, 20]),
                       ("2071", 1, [1278, 37, 65, 25]), ("x19", .97, [1126, 236, 48, 30]),
                       ("已获得60", .99, [600, 350, 80, 30])]
    pth = drv._snapshot("redact_jid_test")
    assert pth and Path(pth).exists()
    raw = (ev / "redact_jid_test.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    assert [x["text"] for x in data] == ["2071", "x19", "已获得60"], data
    for bad in ("123456789", "3600433690", "9988776655", "1234567890", "UID:", "JID:", "U1D:"):
        assert bad not in raw, bad
    print("PASS inherited target category skips E; evidence redaction drops UID/JID/U1D and bare long digit tokens")


def main():
    with tempfile.TemporaryDirectory(prefix="sp_sr_locator_test_") as d:
        root = Path(d)
        for fn in (test_current_layout_selects_783_first, test_legacy_and_right_neighbour_fallback,
                   test_wrong_items_never_accepted_and_no_use_click,
                   test_identity_seen_but_stock_unreadable_stops_on_that_cell,
                   test_verified_cell_cache_reused_and_stale_cache_recovers,
                   test_inherited_target_category_and_redacted_evidence):
            sub = root / fn.__name__
            sub.mkdir()
            fn(sub)
    print("test_stamina_inventory_locator_20270101_offline OK")


if __name__ == "__main__":
    main()
