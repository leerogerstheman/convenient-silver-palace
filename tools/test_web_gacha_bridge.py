"""Offline tests for gui/web_gacha_bridge.py (no QtWebEngine / no real data).

Runs with the normal production Python (PySide6.QtCore only):
    python tools/test_web_gacha_bridge.py

Every fixture is synthetic and written to a temporary directory.  The real
``tasks.gacha`` functions (enrich, merge_records, export_csv, load/save) are
exercised; ``data/gacha_history.json`` and ``config.json`` are never touched.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gui.web_gacha_bridge import (  # noqa: E402
    GachaActionError, GachaWebBridge, NativeGachaController, POOL_FILTERS, POOLS,
    RANGE_FILTERS, build_view,
)
from tasks import gacha  # noqa: E402
import gui.web_gacha_bridge as wgb  # noqa: E402

NOW = datetime(2026, 12, 26, 12, 0, 0)


def rec(name, typ, banner, color, hours_ago, n=0, seconds=0):
    when = NOW - timedelta(hours=hours_ago) + timedelta(seconds=seconds)
    return {"name": name, "type": typ, "banner": banner, "color": color, "n": n,
            "time": when.strftime("%Y-%m-%d %H:%M:%S")}


def production_like_store():
    """Same shape as test_gui_actions_offline: 9 records, 5 inside 180 days."""
    return {"uid": "TESTUID", "updated": "2026-12-26 01:02:03", "records": [
        rec("测试角色甲", "角色", "限时剧目", "gold", 1, 1),
        rec("同池新动机", "动机", "限时剧目", "blue", 2, 1),
        rec("旧日角色乙", "角色", "限时独白", "gold", 24 * 250, 1),
        rec("旧日动机丙", "动机", "限时独白", "blue", 24 * 200, 2),
        rec("新辉动机丁", "动机", "限时独白", "purple", 3, 1),
        rec("远古角色戊", "角色", "固定剧目", "gold", 24 * 230, 1),
        rec("远古动机辛", "动机", "固定剧目", "blue", 24 * 220, 2),
        rec("测试动机己", "动机", "固定剧目", "purple", 4, 1),
        rec("常驻动机庚", "动机", "固定独白", "blue", 24 * 40, 2),
    ]}


def rows_of(view, banner=None):
    out = []
    for g in view["groups"]:
        if banner is None or g["banner"] == banner:
            out.extend(g["rows"])
    return out


class ViewModelSemantics(unittest.TestCase):
    def setUp(self):
        self.hist = production_like_store()

    def v(self, pool="all", rng="180", hist=None):
        return build_view(hist or self.hist, pool, rng, now=NOW)

    def test_default_all_180_matches_qt_production(self):
        v = self.v()
        self.assertEqual(v["total"], 5)
        self.assertEqual(v["save_count"], 9)
        self.assertEqual(v["gold"], 1)
        self.assertEqual(v["purple"], 2)
        self.assertEqual(v["chars"], 1)
        self.assertEqual(v["avg_text"], "5.0")
        self.assertEqual(v["updated"], "2026-12-26 01:02:03")
        self.assertEqual(v["counts"], {"all": 5, "限时剧目": 2, "限时独白": 1,
                                       "固定剧目": 1, "固定独白": 1})
        self.assertEqual(v["active"], list(POOLS))
        self.assertEqual(v["pity"], {"限时剧目": 0, "限时独白": 2, "固定剧目": 2, "固定独白": 1})
        # grouped by banner in BANNERS order, descending inside each banner
        self.assertTrue(v["grouped"])
        self.assertEqual([(g["banner"], g["count"], g["gold"], g["purple"]) for g in v["groups"]],
                         [("限时剧目", 2, 1, 0), ("限时独白", 1, 0, 1),
                          ("固定剧目", 1, 0, 1), ("固定独白", 1, 0, 0)])
        self.assertEqual([(r["name"], r["banner"], r["rarity"], r["since"])
                          for r in rows_of(v)],
                         [("测试角色甲", "限时剧目", 5, 2), ("同池新动机", "限时剧目", 3, 1),
                          ("新辉动机丁", "限时独白", 4, 2), ("测试动机己", "固定剧目", 4, 2),
                          ("常驻动机庚", "固定独白", 3, 1)])
        # full-history since: the gold is the 2nd pull of 限时剧目 even though the 1st is outside... it is inside (1h)
        # lanes: every active banner, with within-range avg and full-history pity
        lanes = {l["banner"]: l for l in v["lanes"]}
        self.assertEqual(lanes["限时剧目"]["avg_text"], "2.0")
        self.assertEqual(lanes["限时剧目"]["pity"], 0)
        self.assertEqual([b["since"] for b in lanes["限时剧目"]["bars"]], [2])
        self.assertEqual(lanes["限时独白"]["avg_text"], "")
        self.assertIsNone(lanes["限时独白"]["avg"])
        self.assertEqual(lanes["限时独白"]["pity"], 2)
        self.assertEqual(lanes["固定剧目"]["pity"], 2)
        self.assertEqual(lanes["固定独白"]["pity"], 1)
        self.assertEqual(lanes["固定独白"]["gold"], 0)
        self.assertTrue(0 < lanes["限时剧目"]["avg_pct"] <= 100)
        # high-star: all-pools => recent 1 gold + 2 purple per banner
        high = {h["banner"]: h for h in v["high"]}
        self.assertEqual([i["name"] for i in high["限时剧目"]["items"]], ["测试角色甲"])
        self.assertEqual([i["name"] for i in high["限时独白"]["items"]], ["新辉动机丁"])
        self.assertEqual([i["name"] for i in high["固定剧目"]["items"]], ["测试动机己"])
        self.assertNotIn("固定独白", high)
        self.assertEqual(v["high_total"], 3)

    def test_single_pools_180(self):
        exp = {
            "限时剧目": (2, 1, 0, "2.0", 0, 1),
            "限时独白": (1, 0, 1, "", 2, 0),
            "固定剧目": (1, 0, 1, "", 2, 0),
            "固定独白": (1, 0, 0, "", 1, 0),
        }
        for pool, (total, gold, purple, avg, pity, chars) in exp.items():
            v = self.v(pool)
            self.assertEqual((v["total"], v["gold"], v["purple"], v["avg_text"], v["pity_value"], v["chars"]),
                             (total, gold, purple, avg, pity, chars), pool)
            self.assertFalse(v["grouped"])
            self.assertEqual([g["banner"] for g in v["groups"]], [pool])
            self.assertTrue(all(r["banner"] == pool for r in rows_of(v)))
            # counts on the tabs stay range-wide regardless of the selected pool
            self.assertEqual(v["counts"]["all"], 5)
            self.assertEqual([l["banner"] for l in v["lanes"]], [pool])
        # 固定独白 has no high-star records in range
        self.assertEqual(self.v("固定独白")["high"], [])
        # single pool uses recent 2 gold + 3 purple limits
        v = self.v("限时剧目")
        self.assertEqual([i["name"] for i in v["high"][0]["items"]], ["测试角色甲"])

    def test_narrow_high_limits_single_vs_all(self):
        recs = []
        for i in range(4):
            recs.append(rec(f"金{i}", "角色", "限时独白", "gold", 30 + i, i))
        for i in range(5):
            recs.append(rec(f"紫{i}", "角色", "限时独白", "purple", 60 + i, i))
        hist = {"updated": "", "records": recs}
        v_all = build_view(hist, "all", "180", now=NOW)
        items_all = v_all["high"][0]["items"]
        self.assertEqual([i["name"] for i in items_all], ["金0", "紫0", "紫1"])
        v_one = build_view(hist, "限时独白", "180", now=NOW)
        items_one = v_one["high"][0]["items"]
        self.assertEqual([i["name"] for i in items_one], ["金0", "金1", "紫0", "紫1", "紫2"])
        # since for golds: pulls since previous gold inclusive (入坑第一金 = 1,1,1,...)
        self.assertEqual([i["since"] for i in items_one if i["color"] == "gold"], [1, 1])
        # latest first (recency order preserved inside rarity group)
        self.assertEqual(v_one["high"][0]["gold"], 4)
        self.assertEqual(v_one["high"][0]["purple"], 5)

    def test_all_time_and_cutoff_across_history(self):
        v = self.v("all", "all")
        self.assertEqual((v["total"], v["gold"], v["purple"], v["avg_text"], v["chars"]),
                         (9, 3, 2, "3.0", 3))
        self.assertEqual(v["counts"]["all"], 9)
        for b in POOLS:
            self.assertEqual(v["counts"][b], 3 if b in ("限时独白", "固定剧目") else
                             (2 if b == "限时剧目" else 1))
        self.assertIsNone(v["days"])
        self.assertIsNone(v["cutoff"])
        # single pool + all time
        v = self.v("限时独白", "all")
        self.assertEqual((v["total"], v["gold"], v["purple"], v["avg_text"], v["pity_value"], v["chars"]),
                         (3, 1, 1, "3.0", 2, 1))
        self.assertEqual([(r["name"], r["rarity"], r["since"]) for r in rows_of(v)],
                         [("新辉动机丁", 4, 2), ("旧日动机丙", 3, 1), ("旧日角色乙", 5, 1)])
        # avg line in lane uses range rows / range golds = 3/1 = 3.0
        lane = v["lanes"][0]
        self.assertEqual(lane["avg_text"], "3.0")
        self.assertEqual(lane["pity"], 2)
        self.assertEqual([b["since"] for b in lane["bars"]], [1])
        # switching back to 180 keeps full-history pity
        v180 = self.v("限时独白", "180")
        self.assertEqual(v180["pity_value"], 2)

    def test_cutoff_boundary_exact_second(self):
        cutoff = (NOW - timedelta(days=180)).strftime("%Y-%m-%d %H:%M:%S")
        before = (NOW - timedelta(days=180, seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        at = (NOW - timedelta(days=180)).strftime("%Y-%m-%d %H:%M:%S")
        hist = {"updated": "", "records": [
            {"name": "正中cutoff", "type": "动机", "banner": "限时剧目", "color": "gold", "n": 0, "time": cutoff},
            {"name": "早一秒", "type": "动机", "banner": "限时剧目", "color": "blue", "n": 1, "time": before},
        ]}
        v = build_view(hist, "all", "180", now=NOW)
        self.assertEqual(v["cutoff"], cutoff)
        self.assertEqual([r["name"] for r in rows_of(v)], ["正中cutoff"])
        self.assertEqual(v["pity"]["限时剧目"], 0)
        # The record one second before the cutoff is still part of the full
        # history that drives `since`: the included gold is the 2nd pull.
        self.assertEqual(rows_of(v)[0]["since"], 2)
        self.assertEqual(v["pity"]["限时剧目"], 0)

    def test_pity_comes_from_full_history_not_filtered(self):
        hist = {"updated": "", "records": [
            rec("远古金", "角色", "固定剧目", "gold", 24 * 300, 0),
            rec("旧垫a", "动机", "固定剧目", "blue", 24 * 250, 0),
            rec("旧垫b", "动机", "固定剧目", "blue", 24 * 240, 0),
            rec("近动机", "动机", "固定剧目", "purple", 5, 0),
        ]}
        v = build_view(hist, "all", "180", now=NOW)
        self.assertEqual(v["total"], 1)
        self.assertEqual(v["gold"], 0)
        self.assertEqual(v["pity"]["固定剧目"], 3)  # a, b, 近动机 since the old gold
        self.assertEqual(v["lanes"][0]["pity"], 3)
        self.assertEqual(v["lanes"][0]["avg_text"], "")
        v_all = build_view(hist, "固定剧目", "all", now=NOW)
        self.assertEqual(v_all["pity_value"], 3)
        self.assertEqual(v_all["total"], 4)
        self.assertEqual(v_all["avg_text"], "4.0")  # 4 rows / 1 gold
        # the recent single purple row gets since = 3 from full history
        self.assertEqual(v["groups"][0]["rows"][0]["since"], 3)

    def test_gold_marks_since_inclusive_and_resets(self):
        hist = {"updated": "", "records": [
            rec("甲", "动机", "限时剧目", "blue", 10, 0, 0),
            rec("乙", "动机", "限时剧目", "blue", 10, 1, 1),
            rec("丙金", "角色", "限时剧目", "gold", 10, 2, 2),
            rec("丁", "动机", "限时剧目", "blue", 9, 0),
            rec("戊金", "角色", "限时剧目", "gold", 8, 0),
            rec("己", "动机", "限时剧目", "blue", 7, 0),
        ]}
        v = build_view(hist, "限时剧目", "180", now=NOW)
        got = {r["name"]: (r["rarity"], r["since"]) for r in rows_of(v)}
        self.assertEqual(got, {"己": (3, 1), "戊金": (5, 2), "丁": (3, 1), "丙金": (5, 3),
                               "乙": (3, 2), "甲": (3, 1)})
        self.assertEqual(v["pity_value"], 1)
        lane = v["lanes"][0]
        self.assertEqual([b["since"] for b in lane["bars"]], [2, 3])  # newest gold first
        self.assertAlmostEqual(lane["avg"], 6 / 2)
        self.assertGreaterEqual(lane["rest"], 0)
        self.assertLessEqual(lane["avg_pct"], 100)

    def test_single_gold_and_empty_states(self):
        one = {"updated": "", "records": [rec("独金", "角色", "固定独白", "gold", 5, 0)]}
        v = build_view(one, "all", "180", now=NOW)
        self.assertEqual((v["total"], v["gold"], v["avg_text"]), (1, 1, "1.0"))
        self.assertEqual(v["empty"]["key"], "emptyAll180")
        # empty history
        empty = {"updated": "", "records": []}
        v = build_view(empty, "all", "180", now=NOW)
        self.assertEqual((v["total"], v["gold"], v["purple"], v["chars"], v["avg_text"]), (0, 0, 0, 0, ""))
        self.assertEqual(v["pity"], {b: 0 for b in POOLS})
        self.assertEqual(v["active"], [])
        self.assertEqual(v["lanes"], [])
        self.assertEqual(v["high"], [])
        self.assertEqual(v["groups"], [])
        self.assertEqual(v["empty"], {"key": "emptyAll180", "pool": "", "days": 180})
        self.assertEqual(build_view(empty, "限时独白", "180", now=NOW)["empty"],
                         {"key": "emptyPool180", "pool": "限时独白", "days": 180})
        self.assertEqual(build_view(empty, "all", "all", now=NOW)["empty"],
                         {"key": "emptyAllHistory", "pool": "", "days": None})
        self.assertEqual(build_view(empty, "固定独白", "all", now=NOW)["empty"],
                         {"key": "emptyPoolAllHistory", "pool": "固定独白", "days": None})

    def test_pool_without_rows_in_range(self):
        hist = {"updated": "", "records": [rec("旧金", "角色", "固定独白", "gold", 24 * 400, 0),
                                           rec("旧垫", "动机", "固定独白", "blue", 24 * 390, 0),
                                           rec("新蓝", "动机", "限时剧目", "blue", 1, 0)]}
        v = build_view(hist, "固定独白", "180", now=NOW)
        self.assertEqual(v["total"], 0)
        self.assertEqual(v["pity_value"], 1)  # full history still drives pity
        self.assertEqual(v["lanes"], [])
        self.assertEqual(v["empty"]["key"], "emptyPool180")
        # counts still show what other tabs contain
        self.assertEqual(v["counts"]["all"], 1)

    def test_invalid_pool_and_range_rejected(self):
        for pool, rng in (("7", "180"), ("all", "30"), ("all", "7"), ("x", "all"), (None, "180"), ("all", None)):
            with self.assertRaises(ValueError):
                build_view(self.hist, pool, rng, now=NOW)

    def test_dto_is_json_serialisable_and_xss_is_data(self):
        xss = '<img src=x onerror="alert(1)"> <script>boom</script> & "q"'
        hist = {"updated": "x", "records": [rec(xss, "动机", "限时剧目", "gold", 1, 0)]}
        v = build_view(hist, "all", "180", now=NOW)
        raw = json.dumps(v, ensure_ascii=False)
        back = json.loads(raw)
        self.assertEqual(back["groups"][0]["rows"][0]["name"], xss)
        self.assertEqual(back["lanes"][0]["bars"][0]["name"], xss)

    def test_corrupt_entries_are_skipped_not_fatal(self):
        hist = {"updated": None, "records": [
            None, 5, "str", {"name": "无时间"},
            {"name": "坏n", "type": "动机", "banner": "限时剧目", "color": "gold",
             "time": "2026-12-25 10:00:00", "n": "oops"},
            {"name": "好", "type": "角色", "banner": "限时剧目", "color": "purple",
             "time": "2026-12-25 11:00:00", "n": 0},
        ]}
        v = build_view(hist, "all", "all", now=NOW)
        self.assertEqual(v["total"], 2)
        self.assertEqual(v["gold"], 1)
        self.assertEqual(v["purple"], 1)
        self.assertEqual(v["chars"], 1)
        self.assertEqual(v["updated"], "")


class FakeController:
    def __init__(self, hist=None):
        self.hist = hist if hist is not None else production_like_store()
        self.result = {"ok": True, "dispatched": True}
        self.export_result = None
        self.import_result = None
        self.raise_on = None
        self.calls = []

    def _maybe_raise(self, name):
        if self.raise_on == name:
            raise RuntimeError("boom C:\\secret\\path.json")

    def load_history(self):
        self.calls.append("load_history")
        self._maybe_raise("load")
        return copy.deepcopy(self.hist)

    def refresh_gacha(self):
        self.calls.append("refresh_gacha")
        self._maybe_raise("refresh")
        return self.result

    def export_gacha(self, fmt):
        self.calls.append(("export", fmt))
        self._maybe_raise("export")
        return self.export_result

    def import_gacha(self):
        self.calls.append("import_gacha")
        self._maybe_raise("import")
        return self.import_result


class BridgeContract(unittest.TestCase):
    def test_metaobject_exposes_only_whitelisted_slots(self):
        bridge = GachaWebBridge(FakeController())
        names = set()
        mo = bridge.metaObject()
        for i in range(mo.methodOffset(), mo.methodCount()):
            m = mo.method(i)
            names.add(bytes(m.methodSignature()).decode("ascii").split("(")[0])
        # Qt's own QObject metadata lives below methodOffset and is not listed here.
        self.assertEqual(names, {"get_snapshot", "get_view", "refresh", "export_history",
                                 "import_history", "gacha_updated"})
        self.assertFalse(hasattr(bridge, "notify_updated_slot"))

    def test_snapshot_default_and_shape(self):
        c = FakeController()
        bridge = GachaWebBridge(c, language_getter=lambda: "en")
        snap = bridge.get_snapshot()
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["language"], "en")
        self.assertEqual(snap["version"], "v0.2 Beta")
        self.assertEqual(snap["policy"], {"pools": list(POOL_FILTERS), "ranges": list(RANGE_FILTERS),
                                          "formats": ["json", "csv"]})
        self.assertIn("gacha.view", snap["capabilities"])
        self.assertFalse(snap["busy"])
        self.assertEqual(snap["last_result"], None)
        v = snap["view"]
        self.assertEqual((v["pool"], v["range"]), ("all", "180"))
        json.dumps(snap, ensure_ascii=False)  # serialisable for QWebChannel
        # language fallback
        bridge2 = GachaWebBridge(c, language_getter=lambda: "zh-CN")
        self.assertEqual(bridge2.get_snapshot()["language"], "zh")

    def test_get_view_validates_and_tracks_state(self):
        c = FakeController()
        bridge = GachaWebBridge(c)
        for pool, rng in (("7", "180"), ("all", "30"), ("all", "7"), (None, "180"), ("all", None),
                          ("限时剧目'; DROP", "180")):
            res = bridge.get_view(pool, rng)
            self.assertFalse(res["ok"])
            self.assertEqual(res["error"]["code"], "invalid_argument")
        self.assertNotIn("get_view", " ".join(x for x in c.calls if isinstance(x, str)))
        self.assertEqual(c.calls, [])  # rejected before touching history
        res = bridge.get_view("限时独白", "all")
        self.assertTrue(res["ok"])
        self.assertEqual(res["view"]["total"], 3)
        self.assertEqual(res["view"]["pity_value"], 2)
        # tracked state drives notify_updated payload
        got = []
        bridge.gacha_updated.connect(lambda p: got.append(p))
        class C2(FakeController):
            def refresh_gacha(self):
                return {"ok": True, "new_mode": "pulls", "new_count": 11,
                        "new_kinds": {"single": 1, "ten": 1, "unknown": 0},
                        "new_groups": [
                            {"kind": "single", "banner": "限时剧目", "time": "2026-12-25 12:00:05",
                             "count": 1, "records": [{"name": "测试角色甲"}]},
                            {"kind": "ten", "banner": "固定剧目", "time": "2026-12-25 12:00:00",
                             "count": 10, "records": [{"name": f"测试结果{i}"} for i in range(10)]},
                        ]}
        c2 = C2()
        got = []
        bridge = GachaWebBridge(c2)
        bridge.gacha_updated.connect(lambda p: got.append(p))
        bridge.get_view("限时独白", "all")
        bridge.refresh()
        bridge.notify_updated({"ok": True, "new_mode": "none", "new_count": 0, "new_groups": []})
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0]["ok"])
        self.assertEqual(got[0]["view"]["pool"], "限时独白")
        self.assertEqual(got[0]["view"]["range"], "all")
        self.assertEqual(got[0]["last_result"]["mode"], "none")
        self.assertFalse(got[0]["busy"])

    def test_refresh_sync_first_sync_and_pulls(self):
        c = FakeController()
        bridge = GachaWebBridge(c)
        c.result = {"ok": True, "new_mode": "first_sync", "new_count": 5, "new_records": [{}] * 5}
        res = bridge.refresh()
        self.assertTrue(res["ok"])
        self.assertFalse(res["dispatched"])
        self.assertEqual(res["last_result"]["mode"], "first_sync")
        self.assertEqual(res["last_result"]["count"], 5)
        self.assertEqual(res["last_result"]["groups"], [])
        self.assertIn("view", res)
        self.assertEqual(bridge.get_snapshot()["last_result"]["mode"], "first_sync")
        c.result = {"ok": True, "new_mode": "pulls", "new_count": 11,
                    "new_kinds": {"single": 1, "ten": 1, "unknown": 0},
                    "new_groups": [
                        {"kind": "single", "banner": "限时剧目", "time": "2026-12-25 12:00:05",
                         "count": 1, "records": [{"name": "测试角色甲"}]},
                        {"kind": "ten", "banner": "固定剧目", "time": "2026-12-25 12:00:00",
                         "count": 10, "records": [{"name": f"测试结果{i}"} for i in range(10)]},
                    ]}
        res = bridge.refresh()
        lr = res["last_result"]
        self.assertEqual((lr["mode"], lr["count"], lr["group_total"]), ("pulls", 11, 2))
        self.assertEqual(lr["kinds"], {"single": 1, "ten": 1, "unknown": 0})
        self.assertEqual([g["kind"] for g in lr["groups"]], ["single", "ten"])
        self.assertEqual(lr["groups"][1]["names"], [f"测试结果{i}" for i in range(10)])
        json.dumps(res, ensure_ascii=False)
        c.result = {"ok": True, "new_mode": "none", "new_count": 0, "new_groups": []}
        self.assertEqual(bridge.refresh()["last_result"]["mode"], "none")
        c.result = {"ok": True, "new_mode": "error", "new_count": 0}
        self.assertEqual(bridge.refresh()["last_result"]["mode"], "error")

    def test_refresh_async_busy_and_idempotent(self):
        c = FakeController()
        c.result = {"ok": True, "dispatched": True}
        bridge = GachaWebBridge(c)
        got = []
        bridge.gacha_updated.connect(lambda p: got.append(p))
        res = bridge.refresh()
        self.assertEqual(res, {"ok": True, "dispatched": True, "revision": 0})
        self.assertTrue(bridge.get_snapshot()["busy"])
        again = bridge.refresh()
        self.assertTrue(again["already"])
        self.assertEqual(c.calls.count("refresh_gacha"), 1)
        # worker completes: host notifies with the real scan result
        scan = {"added": 3, "new_mode": "pulls", "new_count": 3,
                "new_groups": [{"kind": "unknown", "banner": "限时剧目", "time": "t",
                                "count": 3, "records": [{"name": "a"}, {"name": "b"}, {"name": "c"}]}],
                "new_kinds": {"single": 0, "ten": 0, "unknown": 1}}
        bridge.notify_updated(scan)
        self.assertEqual(len(got), 1)
        p = got[0]
        self.assertTrue(p["ok"] and p["dispatched"] is False)
        self.assertEqual(p["view"]["pool"], "all")
        self.assertEqual(p["last_result"]["mode"], "pulls")
        self.assertEqual(p["last_result"]["groups"][0]["names"], ["a", "b", "c"])
        snap = bridge.get_snapshot()
        self.assertFalse(snap["busy"])
        self.assertEqual(snap["last_result"]["mode"], "pulls")
        self.assertGreaterEqual(snap["revision"], 1)
        # refresh works again after completion
        c.result = None
        self.assertTrue(bridge.refresh()["dispatched"])

    def test_refresh_errors_are_structured_and_logged(self):
        c = FakeController()
        logs = []
        bridge = GachaWebBridge(c, logger=logs.append)
        c.raise_on = "refresh"
        res = bridge.refresh()
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "refresh_failed")
        self.assertNotIn("secret", json.dumps(res))
        self.assertTrue(any("RuntimeError" in s for s in logs))
        self.assertFalse(bridge.get_snapshot()["busy"])
        c.raise_on = None
        c.result = {"ok": False, "error": {"code": "not_ready", "message": "busy"}}
        res = bridge.refresh()
        self.assertEqual(res["error"]["code"], "not_ready")
        self.assertEqual(res["error"]["message"], "busy")
        c.result = {"ok": False, "error": {"code": "bad code !!!", "message": "<x>" * 500}}
        res = bridge.refresh()
        self.assertEqual(res["error"]["code"], "refresh_failed")
        self.assertLessEqual(len(res["error"]["message"]), 240)

    def test_export_validation_cancel_success_error(self):
        c = FakeController()
        logs = []
        bridge = GachaWebBridge(c, logger=logs.append)
        for bad in ("xml", "", None, 1, "JSON", ["json"]):
            res = bridge.export_history(bad)
            self.assertEqual(res["error"]["code"], "invalid_argument", repr(bad))
        self.assertEqual(c.calls, [])
        c.export_result = {"ok": True, "cancelled": True, "exported": False}
        self.assertEqual(bridge.export_history("json"),
                         {"ok": True, "exported": False, "cancelled": True, "format": "json", "count": 0})
        c.export_result = {"ok": True, "exported": True, "cancelled": False, "count": 9, "path": "C:\\secret"}
        res = bridge.export_history("csv")
        self.assertEqual(res, {"ok": True, "exported": True, "cancelled": False, "format": "csv", "count": 9})
        self.assertNotIn("secret", json.dumps(res))
        c.raise_on = "export"
        res = bridge.export_history("json")
        self.assertEqual(res, {"ok": False, "error": {"code": "export_failed"}})
        self.assertNotIn("secret", json.dumps(res))
        self.assertTrue(any("RuntimeError" in s for s in logs))
        c.raise_on = None
        c.export_result = {"ok": False, "error": {"code": "export_failed"}}
        self.assertFalse(bridge.export_history("json")["ok"])

    def test_import_success_cancel_and_errors(self):
        c = FakeController()
        logs = []
        bridge = GachaWebBridge(c, logger=logs.append)
        c.import_result = {"ok": True, "cancelled": True, "total": 9}
        self.assertEqual(bridge.import_history(),
                         {"ok": True, "cancelled": True, "added": 0, "imported": 0, "total": 9})
        c.import_result = {"ok": True, "added": 3, "imported": 4, "total": 12}
        res = bridge.import_history()
        self.assertEqual((res["added"], res["imported"], res["total"]), (3, 4, 12))
        self.assertEqual(res["view"]["save_count"], 9)  # FakeController history unchanged
        self.assertGreaterEqual(res["revision"], 1)
        c.raise_on = "import"
        res = bridge.import_history()
        self.assertEqual(res, {"ok": False, "error": {"code": "import_failed"}})
        self.assertNotIn("secret", json.dumps(res))
        self.assertTrue(any("RuntimeError" in s for s in logs))
        c.raise_on = None
        c.import_result = {"ok": True, "added": -5, "imported": "x", "total": None}
        res = bridge.import_history()
        self.assertEqual((res["added"], res["imported"], res["total"]), (0, 0, 0))

    def test_history_failure_returns_error_not_exception(self):
        c = FakeController()
        c.raise_on = "load"
        logs = []
        bridge = GachaWebBridge(c, logger=logs.append)
        snap = bridge.get_snapshot()
        self.assertFalse(snap["ok"])
        self.assertEqual(snap["error"]["code"], "history_unavailable")
        res = bridge.get_view("all", "180")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "history_unavailable")
        self.assertTrue(logs)
        c.raise_on = None
        c.load_history = lambda: "not-a-dict"
        self.assertFalse(bridge.get_snapshot()["ok"])


class _FakeDialogs:
    def __init__(self, save_path="", open_path=""):
        self.save_path = save_path
        self.open_path = open_path
        self.calls = []

    def save(self, title, filename, filter_text):
        self.calls.append(("save", title, filename, filter_text))
        return self.save_path

    def open(self, title, filter_text):
        self.calls.append(("open", title, filter_text))
        return self.open_path


class NativeControllerRealGacha(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_web_gacha_")
        self.dir = self.tmp.name
        self.hist_path = os.path.join(self.dir, "gacha_history.json")
        self.bridge = None

    def tearDown(self):
        self.tmp.cleanup()

    def write_history(self, hist):
        with open(self.hist_path, "w", encoding="utf-8") as fh:
            json.dump(hist, fh, ensure_ascii=False, indent=1)

    def read_history(self):
        with open(self.hist_path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_refresh_requires_hook_and_uses_real_hook_result(self):
        dlg = _FakeDialogs()
        ctrl = NativeGachaController(dialogs=dlg, history_path=self.hist_path)
        bridge = GachaWebBridge(ctrl)
        res = bridge.refresh()
        self.assertEqual(res["error"]["code"], "refresh_unavailable")
        # real hook returns None -> dispatched; host later notifies
        ctrl2 = NativeGachaController(dialogs=dlg, history_path=self.hist_path, refresh_hook=lambda: None)
        bridge2 = GachaWebBridge(ctrl2)
        res = bridge2.refresh()
        self.assertTrue(res["ok"] and res["dispatched"])
        bridge2.notify_updated({"new_mode": "none", "new_count": 0})
        self.assertFalse(bridge2.get_snapshot()["busy"])

    def test_export_json_and_csv_use_full_history(self):
        self.write_history(production_like_store())
        out_json = os.path.join(self.dir, "export.json")
        out_csv = os.path.join(self.dir, "export.csv")
        dlg = _FakeDialogs(save_path=out_json)
        ctrl = NativeGachaController(dialogs=dlg, history_path=self.hist_path)
        bridge = GachaWebBridge(ctrl)
        # even after the page selected an old single-pool/narrow view, export is full history
        bridge.get_view("固定独白", "180")
        res = bridge.export_history("json")
        self.assertEqual(res, {"ok": True, "exported": True, "cancelled": False, "format": "json", "count": 9})
        exported = json.load(open(out_json, encoding="utf-8"))
        self.assertEqual(len(exported["records"]), 9)
        self.assertEqual(exported["uid"], "TESTUID")
        self.assertEqual({r["name"] for r in exported["records"]},
                         {"测试角色甲", "旧日角色乙", "远古角色戊", "常驻动机庚", "同池新动机",
                          "旧日动机丙", "新辉动机丁", "远古动机辛", "测试动机己"})
        self.assertFalse(os.path.exists(out_json + ".tmp"))
        dlg.save_path = out_csv
        res = bridge.export_history("csv")
        self.assertEqual(res["ok"], True)
        self.assertEqual(res["count"], 9)
        csv_text = open(out_csv, encoding="utf-8-sig").read()
        self.assertTrue(csv_text.startswith("时间,类型,名称,卡池,名称颜色,推断稀有度,距上次金色抽数,同秒序号"))
        for name in ("测试角色甲", "旧日角色乙", "远古角色戊", "常驻动机庚"):
            self.assertIn(name, csv_text)
        # headers of dialogs carry suggested names only; paths never go back to the page
        self.assertEqual(dlg.calls[-1][2], "gacha_history.csv")
        self.assertNotIn(self.dir, json.dumps(res))

    def test_export_cancel_and_failure(self):
        self.write_history(production_like_store())
        dlg = _FakeDialogs(save_path="")
        ctrl = NativeGachaController(dialogs=dlg, history_path=self.hist_path)
        bridge = GachaWebBridge(ctrl)
        self.assertEqual(bridge.export_history("json")["cancelled"], True)
        self.assertFalse(bridge.export_history("json")["exported"])
        # unwritable destination -> structured error, no exception, no path leak
        dlg.save_path = os.path.join(self.dir, "missing-dir", "x.json")
        res = bridge.export_history("json")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "export_failed")
        self.assertNotIn("missing-dir", json.dumps(res))
        res = bridge.export_history("xml")
        self.assertEqual(res["error"]["code"], "invalid_argument")

    def test_import_valid_dedup_uid_and_refresh(self):
        self.write_history(production_like_store())
        new_rec = rec("导入角色丁", "角色", "限时独白", "purple", 0, 4)
        imp = os.path.join(self.dir, "import.json")
        with open(imp, "w", encoding="utf-8") as fh:
            json.dump({"uid": "IMPORTED-UID", "records": [new_rec]}, fh, ensure_ascii=False)
        dlg = _FakeDialogs(open_path=imp)
        logs = []
        ctrl = NativeGachaController(dialogs=dlg, history_path=self.hist_path, log=logs.append)
        bridge = GachaWebBridge(ctrl)
        res = bridge.import_history()
        self.assertTrue(res["ok"] and not res["cancelled"])
        self.assertEqual((res["imported"], res["added"], res["total"]), (1, 1, 10))
        self.assertEqual(res["view"]["save_count"], 10)
        self.assertEqual(res["view"]["total"], 6)  # new purple is in range
        self.assertEqual(res["view"]["purple"], 3)
        stored = self.read_history()
        self.assertEqual(len(stored["records"]), 10)
        self.assertEqual(stored["uid"], "TESTUID")  # existing uid wins
        self.assertTrue(any("导入角色丁" == r["name"] for r in stored["records"]))
        self.assertTrue(any("已导入" in s for s in logs))
        # importing the same file again adds nothing
        res = bridge.import_history()
        self.assertEqual((res["added"], res["total"]), (0, 10))
        # the page still sits on its previous view; snapshot reflects new totals
        self.assertEqual(bridge.get_snapshot()["view"]["save_count"], 10)

    def test_import_accepts_bare_list_and_sets_uid(self):
        self.write_history({"uid": "", "updated": "", "records": []})
        payload = [rec("甲", "角色", "限时剧目", "gold", 0, 0), rec("乙", "动机", "限时剧目", "blue", 0, 1, 5)]
        imp = os.path.join(self.dir, "bare.json")
        with open(imp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        dlg = _FakeDialogs(open_path=imp)
        ctrl = NativeGachaController(dialogs=dlg, history_path=self.hist_path)
        bridge = GachaWebBridge(ctrl)
        res = bridge.import_history()
        self.assertEqual((res["added"], res["total"]), (2, 2))
        self.assertEqual(len(self.read_history()["records"]), 2)
        # dict import into empty history sets uid
        payload2 = {"uid": "NEWUID", "records": [rec("丙", "动机", "固定剧目", "blue", 1, 0)]}
        with open(imp, "w", encoding="utf-8") as fh:
            json.dump(payload2, fh, ensure_ascii=False)
        bridge.import_history()
        self.assertEqual(self.read_history()["uid"], "NEWUID")

    def test_import_invalid_files_structured_errors(self):
        self.write_history(production_like_store())
        bridge = GachaWebBridge(NativeGachaController(dialogs=_FakeDialogs(), history_path=self.hist_path))
        self.assertEqual(bridge.import_history()["cancelled"], True)
        cases = {
            "bad.json": ("{not json", "import_invalid_json"),
            "shape.json": ('{"records": {"a": 1}}', "import_invalid_shape"),
            "str.json": ('["a", "b"]', "import_invalid_shape"),
            "scalar.json": ('"hello"', "import_invalid_shape"),
            "num.json": ("42", "import_invalid_shape"),
        }
        for name, (content, code) in cases.items():
            path = os.path.join(self.dir, name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
            dlg = _FakeDialogs(open_path=path)
            bridge = GachaWebBridge(NativeGachaController(dialogs=dlg, history_path=self.hist_path))
            res = bridge.import_history()
            self.assertFalse(res["ok"], name)
            self.assertEqual(res["error"]["code"], code, name)
            self.assertNotIn(self.dir, json.dumps(res))
        # binary / non-utf8 file
        path = os.path.join(self.dir, "bin.json")
        with open(path, "wb") as fh:
            fh.write(b"\xff\xfe\x00\x01")
        bridge = GachaWebBridge(NativeGachaController(dialogs=_FakeDialogs(open_path=path),
                                                       history_path=self.hist_path))
        res = bridge.import_history()
        self.assertEqual(res["error"]["code"], "import_invalid_encoding")
        # missing file
        bridge = GachaWebBridge(NativeGachaController(
            dialogs=_FakeDialogs(open_path=os.path.join(self.dir, "nope.json")), history_path=self.hist_path))
        self.assertEqual(bridge.import_history()["error"]["code"], "import_unreadable")
        # untouched history after failures
        self.assertEqual(len(self.read_history()["records"]), 9)
        # size / count limits
        big = os.path.join(self.dir, "big.json")
        with open(big, "w", encoding="utf-8") as fh:
            fh.write(" " * 2048)
        ctrl = NativeGachaController(dialogs=_FakeDialogs(open_path=big), history_path=self.hist_path,
                                     max_import_bytes=1024)
        self.assertEqual(GachaWebBridge(ctrl).import_history()["error"]["code"], "import_too_large")
        many = os.path.join(self.dir, "many.json")
        with open(many, "w", encoding="utf-8") as fh:
            json.dump([rec("x", "动机", "限时剧目", "blue", 1, i) for i in range(6)], fh)
        ctrl = NativeGachaController(dialogs=_FakeDialogs(open_path=many), history_path=self.hist_path,
                                     max_import_records=5)
        self.assertEqual(GachaWebBridge(ctrl).import_history()["error"]["code"], "import_too_many")

    def test_import_into_readonly_destination_reports_save_failure(self):
        self.write_history(production_like_store())
        imp = os.path.join(self.dir, "ok.json")
        with open(imp, "w", encoding="utf-8") as fh:
            json.dump({"records": [rec("新角色", "角色", "固定独白", "gold", 0, 0)]}, fh, ensure_ascii=False)
        ctrl = NativeGachaController(dialogs=_FakeDialogs(open_path=imp), history_path=self.hist_path)
        ctrl._save_history = lambda hist: (_ for _ in ()).throw(OSError("disk full"))
        res = GachaWebBridge(ctrl).import_history()
        self.assertEqual(res["error"]["code"], "import_save_failed")
        self.assertEqual(len(self.read_history()["records"]), 9)


class IconTableContract(unittest.TestCase):
    """Local thumbnails: whitelist + name rules + one data URL per used image."""

    def setUp(self):
        wgb._ICON_CACHE.clear()
        self.hist = {"uid": "ICON-UID", "updated": "2026-12-26 11:55:00", "records": [
            # gold characters (one exact name + one middle-dot alias of the same file)
            rec("馨西亚二世", "角色", "限时剧目", "gold", 1, 1),
            rec("馨西亚二世·千金", "角色", "限时剧目", "gold", 2, 1),
            # gold card art (motive_*) must map to its own image, not a character
            rec("石中流火之谜", "动机", "限时剧目", "gold", 3, 1),
            rec("心跳率之谜", "动机", "限时独白", "gold", 4, 1),
            # purple characters, incl. a space-separated alias
            rec("法索", "角色", "限时剧目", "purple", 5, 1),
            rec("法索", "角色", "限时剧目", "purple", 6, 1),
            rec("阿芙 女仆", "角色", "限时剧目", "purple", 7, 1),
            rec("古科·酒保", "角色", "限时独白", "purple", 8, 1),
            # blue / normal-coloured characters with bundled icons
            rec("蓝舌", "角色", "固定剧目", "blue", 9, 1),
            rec("格林", "角色", "固定独白", "", 10, 1),
            # unknown / deliberately not in data/gacha_icons.json -> letter badge
            rec("不存在的角色", "角色", "固定剧目", "gold", 11, 1),
            rec("白蔷薇的誓约", "动机", "固定独白", "purple", 12, 1),
        ]}

    def tearDown(self):
        wgb._ICON_CACHE.clear()

    def test_name_rules_real_assets_and_shared_icon_table(self):
        import re
        v = build_view(self.hist, "all", "180", now=NOW)
        rows = rows_of(v)
        expected = {
            "馨西亚二世": "char_xinxiya.jpg",
            "馨西亚二世·千金": "char_xinxiya.jpg",
            "石中流火之谜": "motive_shizhongliuhuo.jpg",
            "心跳率之谜": "motive_xintiaolv.jpg",
            "法索": "char_fasuo.jpg",
            "法索": "char_fasuo.jpg",
            "阿芙 女仆": "char_afu.jpg",
            "古科·酒保": "char_guke.jpg",
            "蓝舌": "char_lanshe.jpg",
            "格林": "char_gelin.jpg",
            "不存在的角色": "",
            "白蔷薇的誓约": "",
        }
        self.assertEqual(len(rows), 12)
        self.assertEqual(len(expected), 11)
        for r in rows:
            self.assertEqual(r["icon"], expected[r["name"]], r["name"])
        # Each distinct mapped file appears exactly once, keyed by safe basename.
        want_ids = {"char_xinxiya.jpg", "motive_shizhongliuhuo.jpg", "motive_xintiaolv.jpg",
                    "char_fasuo.jpg", "char_afu.jpg", "char_guke.jpg", "char_lanshe.jpg",
                    "char_gelin.jpg"}
        self.assertEqual(set(v["icons"].keys()), want_ids)
        for icon_id, url in v["icons"].items():
            self.assertRegex(icon_id, r"^[a-z0-9_]+\.jpg$")
            self.assertTrue(url.startswith("data:image/jpeg;base64,"), icon_id)
            blob = base64.b64decode(url.split(",", 1)[1], validate=True)
            with open(os.path.join(ROOT, "gui", "assets", "gacha", icon_id), "rb") as fh:
                self.assertEqual(blob, fh.read(), icon_id)
        # The big base64 payload lives only in the view-level table, never per row.
        self.assertTrue(all(not r["icon"].startswith("data:") for r in rows))
        text = json.dumps(v, ensure_ascii=False)
        self.assertEqual(text.count("data:image/jpeg;base64,"), len(want_ids))
        self.assertLess(len(text), sum(len(u) for u in v["icons"].values()) + 12000)
        # Halo picks reference the same table ids as the detail rows.
        row_ids = {(r["name"], r["time"]): r["icon"] for r in rows}
        seen_high = 0
        for group in v["high"]:
            for item in group["items"]:
                seen_high += 1
                self.assertEqual(item["icon"], row_ids[(item["name"], item["time"])])
                if item["icon"]:
                    self.assertIn(item["icon"], v["icons"])
        self.assertGreaterEqual(seen_high, 5)
        # No thumbnail is exposed for a record outside the active scope.
        single = build_view(self.hist, "固定剧目", "180", now=NOW)
        self.assertEqual(set(single["icons"]), {"char_lanshe.jpg"})
        self.assertTrue(all(r["icon"] in ("", "char_lanshe.jpg") for r in rows_of(single)))
        self.assertTrue(all("icon" not in b for lane in v["lanes"] for b in lane["bars"]))

    def test_repeated_records_do_not_repeat_image_payload(self):
        hist = {"uid": "REPEAT", "updated": "2026-12-26 11:55:00",
                "records": [rec("馨西亚二世", "角色", "限时剧目", "gold", 0.001 * i, i) for i in range(400)]}
        v = build_view(hist, "all", "180", now=NOW)
        rows = rows_of(v)
        self.assertEqual(len(rows), 400)
        self.assertEqual(list(v["icons"]), ["char_xinxiya.jpg"])
        self.assertTrue(all(r["icon"] == "char_xinxiya.jpg" for r in rows))
        text = json.dumps(v, ensure_ascii=False)
        self.assertEqual(text.count("data:image/"), 1)
        self.assertLess(len(text), len(v["icons"]["char_xinxiya.jpg"]) + 100000)

    def test_every_mapped_bundled_file_is_a_valid_whitelisted_jpeg(self):
        icons = gacha.load_icon_map()
        ids = {v for v in icons.values() if isinstance(v, str)}
        self.assertEqual(ids, wgb._icon_whitelist())
        actual = {n for n in os.listdir(gacha.GACHA_ASSET_DIR) if os.path.isfile(os.path.join(gacha.GACHA_ASSET_DIR, n))}
        # Every mapped target is present.  An unreferenced orphan in the asset
        # folder is not in the manifest whitelist and can never be encoded.
        self.assertTrue(ids <= actual, sorted(ids - actual))
        for orphan in actual - ids:
            self.assertEqual(wgb._icon_data_url(orphan), "", orphan)
        for icon_id in sorted(ids):
            url = wgb._icon_data_url(icon_id)
            self.assertTrue(url.startswith("data:image/jpeg;base64,"), icon_id)
            blob = base64.b64decode(url.split(",", 1)[1], validate=True)
            self.assertEqual(wgb._image_mime(blob), "image/jpeg", icon_id)
            with open(os.path.join(gacha.GACHA_ASSET_DIR, icon_id), "rb") as fh:
                self.assertEqual(blob, fh.read(), icon_id)
            self.assertEqual(wgb._icon_id_for_name(next(k for k, v in icons.items() if v == icon_id)), icon_id)

    def test_missing_empty_truncated_and_outside_files_fall_back(self):
        tmp = tempfile.TemporaryDirectory(prefix="csp_icon_security_")
        try:
            assets = os.path.join(tmp.name, "assets")
            os.makedirs(assets)
            good = os.path.join(gacha.GACHA_ASSET_DIR, "char_afu.jpg")
            shutil.copyfile(good, os.path.join(assets, "char_afu.jpg"))
            shutil.copyfile(os.path.join(ROOT, "gui", "assets", "gacha", "char_fasuo.jpg"), os.path.join(tmp.name, "outside.jpg"))
            open(os.path.join(assets, "empty.jpg"), "wb").close()
            with open(os.path.join(assets, "truncated.jpg"), "wb") as fh:
                fh.write(b"\xff\xd8\xff\xe0" + b"not a complete image")
            with open(os.path.join(assets, "notes.txt"), "wb") as fh:
                fh.write(b"plain text is not an image")
            fake_map = {
                "好图": "char_afu.jpg", "空图": "empty.jpg", "截断": "truncated.jpg",
                "文本": "notes.txt", "越界": "../outside.jpg", "绝对": os.path.join(tmp.name, "outside.jpg"),
                "嵌套": "sub/char_afu.jpg", "缺失": "missing.jpg",
                "恶意脚本": "char_afu.jpg\x00.svg",
            }
            hist = {"uid": "", "updated": "", "records": [
                rec(name, "角色", "限时剧目", "gold" if name == "好图" else "purple", i + 1, 1)
                for i, name in enumerate(fake_map)]}
            with mock.patch.object(gacha, "GACHA_ASSET_DIR", assets), \
                 mock.patch.object(gacha, "_ICON_MAP_CACHE", fake_map), \
                 mock.patch.object(wgb, "ICON_ASSET_ROOT", os.path.realpath(assets)):
                v = build_view(hist, "all", "180", now=NOW)
                rows = rows_of(v)
                self.assertEqual(len(rows), len(fake_map))
                self.assertEqual(set(v["icons"]), {"char_afu.jpg"})
                icons = {r["name"]: r["icon"] for r in rows}
                self.assertEqual(icons["好图"], "char_afu.jpg")
                for bad in ("空图", "截断", "文本", "越界", "绝对", "嵌套", "缺失", "恶意脚本"):
                    self.assertEqual(icons[bad], "", bad)
                with open(good, "rb") as fh:
                    want = fh.read()
                got = base64.b64decode(v["icons"]["char_afu.jpg"].split(",", 1)[1], validate=True)
                self.assertEqual(got, want)
                # A corrupted file that is later repaired is picked up on the next view.
                with open(os.path.join(assets, "empty.jpg"), "wb") as fh:
                    fh.write(want)
                hist2 = {"uid": "", "updated": "", "records": [rec("空图", "角色", "限时剧目", "gold", 1, 1)]}
                v2 = build_view(hist2, "all", "180", now=NOW)
                self.assertEqual(rows_of(v2)[0]["icon"], "empty.jpg")
                self.assertIn("empty.jpg", v2["icons"])
        finally:
            wgb._ICON_CACHE.clear()
            tmp.cleanup()

    def test_private_encoder_accepts_only_whitelisted_basenames(self):
        outside = os.path.join(ROOT, "data", "gacha_icons.json")
        for bad in ("", "..", "../outside.jpg", "sub/char_afu.jpg", "sub\\char_afu.jpg", outside,
                    "char_afu.jpg\x00.png", "char_unknown.jpg", "data:image/jpeg;base64,AAAA",
                    "https://example.invalid/a.jpg", None, 7):
            self.assertEqual(wgb._icon_data_url(bad), "", repr(bad))
        for bad in ("", "   ", "不存在", "../char_afu.jpg", "https://example.invalid/char_afu.jpg", None):
            self.assertEqual(wgb._icon_id_for_name(bad), "", repr(bad))
        self.assertEqual(wgb._image_mime(b""), "")
        self.assertEqual(wgb._image_mime(b"<svg xmlns=\"http://www.w3.org/2000/svg\"/>"), "")
        self.assertEqual(wgb._image_mime(b"<html><script>alert(1)</script></html>"), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
