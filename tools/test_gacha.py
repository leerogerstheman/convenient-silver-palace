"""离线测试抽卡记录提前停止（不打开游戏、不读写真实存档）。

运行：
    python tools/test_gacha.py

用真实形状的合成页面（每页 5 行、第 1 页最新、页内按时间升序、十连同秒可重复）
和假的 read_table / next_page 驱动 GachaScraper；每条都核对提前停止的合并结果
与原来的全量扫描合并结果一致。
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tasks import gacha  # noqa: E402

FMT = "%Y-%m-%d %H:%M:%S"
BASE = datetime(2026, 12, 10, 8, 0, 0)
MOTIVES = ["宝匣之谜", "断尾之谜", "馥郁之谜", "重金之谜", "狂速之谜", "守护之谜",
           "婉歌之谜", "铅弹之谜", "螯肢之谜", "硬币之谜", "糊涂之谜", "醇厚之谜"]
BAN = "限时剧目"


def mkrow(name, typ, banner, tm, color=""):
    return {"type": typ, "name": name, "banner": banner, "time": tm, "color": color}


def ts(seconds):
    return (BASE + timedelta(seconds=seconds)).strftime(FMT)


def chrono_unique(banner=BAN, n=20, offset=0):
    """按时间升序生成 n 条时间各不相同的记录（最早 → 最新）。"""
    return [mkrow(MOTIVES[(i + offset * 3) % len(MOTIVES)], "动机", banner, ts(offset + i))
            for i in range(n)]


def new_role(name, banner, tm, color="gold"):
    return mkrow(name, "角色", banner, tm, color)


def pages_from_chrono(chrono, size=5):
    """真实页序：第 1 页最新；页内按时间升序；每页 5 行，末页可不足。"""
    pages = []
    end = len(chrono)
    while end > 0:
        start = max(0, end - size)
        pages.append([dict(r) for r in chrono[start:end]])
        end = start
    return pages


def flatten(pages):
    return [dict(r) for p in pages for r in p]


def history_from(rows_page_order):
    h = {"uid": "", "updated": "", "records": []}
    gacha.merge_records_ex(h, [dict(r) for r in rows_page_order])
    return h


def norm_history(h):
    return sorted((r.get("key"), r.get("type"), r.get("name"), r.get("banner"), r.get("time"),
                   r.get("color"), r.get("n")) for r in h.get("records", []))


def merge_with(history, rows):
    h = copy.deepcopy(history)
    h, added, new_records = gacha.merge_records_ex(h, [dict(r) for r in rows])
    return h, added, new_records


class FakeScraper(gacha.GachaScraper):
    """内存假页面：不碰 Live/OCR，只替换选池、读页和翻页。"""

    def __init__(self, pages_by_banner, history, log=None):
        super().__init__(live=None, log=log, history=history)
        self.pages_by_banner = {
            k: [[dict(r) for r in p] for p in pages] for k, pages in pages_by_banner.items()
        }
        self.calls = []
        self.current = None
        self.cursor = 0

    def in_dialog(self):
        return True

    def close_dialog(self):
        return True

    def select_banner(self, name, timeout=30.0):
        self.current = name
        self.cursor = 0
        self.calls.append(("select", name, 0))
        return True

    def read_table(self, expected_page=None, timeout=18.0, prev_rows=None, expected_banner=None):
        name = expected_banner or self.current
        pages = self.pages_by_banner.get(name, [])
        self.cursor += 1
        self.calls.append(("read", name, self.cursor))
        if not pages:
            return [], None, None, None, None
        if self.cursor > len(pages):
            return [], len(pages), len(pages), None, None
        return [dict(r) for r in pages[self.cursor - 1]], self.cursor, len(pages), None, None

    def next_page(self, prev_page, timeout=9.0, attempts=2):
        name = self.current
        self.calls.append(("next", name, prev_page))
        pages = self.pages_by_banner.get(name, [])
        return prev_page < len(pages)

    def scrape(self, banners=gacha.BANNERS, max_pages=80):
        self.scrape_stats = []
        self.last_banner_stats = None
        all_rows = []
        for i, name in enumerate(banners):
            self.current = name
            self.cursor = 0
            all_rows.extend(self.scrape_banner(name, max_pages=max_pages, already_selected=(i == 0)))
        return all_rows


class EarlyStopTests(unittest.TestCase):
    maxDiff = None

    def run_banner(self, pages, history, name=BAN, log=None):
        def sink(*args):
            if log is not None:
                log(" ".join(str(x) for x in args))
        scraper = FakeScraper({name: pages}, history, log=sink)
        rows = scraper.scrape_banner(name)
        return scraper, rows

    def reads(self, scraper, name=BAN):
        return [c[2] for c in scraper.calls if c[0] == "read" and c[1] == name]

    def nexts(self, scraper, name=BAN):
        return [c[2] for c in scraper.calls if c[0] == "next" and c[1] == name]

    # ------------------------------------------------------------ 无新增
    def test_no_new_stops_on_page_1_for_every_banner(self):
        game = {
            "限时剧目": pages_from_chrono(chrono_unique("限时剧目", 23, 0)),
            "限时独白": pages_from_chrono(chrono_unique("限时独白", 34, 1)),
            "固定剧目": pages_from_chrono(chrono_unique("固定剧目", 12, 2)),
            "固定独白": [[]],  # 该池没有记录：只有 1 页空表
        }
        history = history_from([r for b in ("限时剧目", "限时独白", "固定剧目")
                                for r in flatten(game[b])])
        self.assertEqual(len(history["records"]), 69)
        for banner in gacha.BANNERS:
            with self.subTest(banner=banner):
                logs = []
                scraper, rows = self.run_banner(copy.deepcopy(game[banner]),
                                                copy.deepcopy(history), banner, logs.append)
                stats = scraper.last_banner_stats
                self.assertEqual(scraper.scrape_stats[-1], stats)
                self.assertEqual(stats["banner"], banner)
                self.assertEqual(stats["pages_read"], 1)
                self.assertEqual(self.reads(scraper, banner), [1])
                self.assertEqual(self.nexts(scraper, banner), [])
                if banner == "固定独白":
                    self.assertFalse(stats["early_stopped"])
                    self.assertEqual(stats["stop_reason"], "last_page")
                    self.assertEqual(rows, [])
                    continue
                self.assertTrue(stats["early_stopped"])
                self.assertEqual(stats["stop_page"], 1)
                self.assertEqual(stats["stop_reason"], "matched_history")
                self.assertEqual(stats["total_pages"], len(game[banner]))
                self.assertEqual(len(rows), 5)
                self.assertTrue(all(r["banner_query"] == banner for r in rows))
                self.assertEqual(rows, [dict(r, banner_query=banner) for r in game[banner][0]])
                text = "\n".join(logs)
                self.assertIn(banner, text)
                self.assertIn("提前停止", text)
                self.assertIn("第 1 页", text)
                self.assertIn("实读 1 页", text)
                merged, added, new_records = merge_with(history, rows)
                self.assertEqual(added, 0)
                self.assertEqual(new_records, [])
                self.assertEqual(norm_history(merged), norm_history(history))

    # ------------------------------------------------------------ 有新增
    def test_new_records_read_to_first_all_old_page_and_match_full_scan(self):
        old_chrono = chrono_unique(BAN, 20)
        old_history = history_from(flatten(pages_from_chrono(old_chrono)))
        new_rows = [new_role("新星甲", BAN, ts(30)), new_role("新星乙", BAN, ts(31), "purple"),
                    new_role("新星丙", BAN, ts(32))]
        all_pages = pages_from_chrono(old_chrono + new_rows)
        self.assertEqual(len(all_pages), 5)
        logs = []
        scraper, rows = self.run_banner(copy.deepcopy(all_pages), copy.deepcopy(old_history), BAN, logs.append)
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["stop_page"], 2)
        self.assertEqual(stats["pages_read"], 2)
        self.assertEqual(self.reads(scraper), [1, 2])
        self.assertEqual(self.nexts(scraper), [1])
        self.assertEqual(len(rows), 10)
        text = "\n".join(logs)
        self.assertIn("提前停止：第 2 页", text)
        self.assertIn("实读 2 页", text)

        base_hist, base_added, base_new = merge_with(old_history, flatten(all_pages))
        early_hist, early_added, early_new = merge_with(old_history, rows)
        self.assertEqual(base_added, 3)
        self.assertEqual(early_added, base_added)
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual(sorted(r["key"] for r in early_new), sorted(r["key"] for r in base_new))
        self.assertEqual(sorted(r["n"] for r in early_new), [0, 0, 0])
        self.assertEqual({r["color"] for r in early_new}, {"gold", "purple"})

    def test_new_records_spanning_pages_read_until_all_old_page(self):
        old_chrono = chrono_unique(BAN, 20)
        old_history = history_from(flatten(pages_from_chrono(old_chrono)))
        new_rows = [new_role(f"新星{chr(0x7532 + i)}", BAN, ts(30 + i), "gold" if i == 0 else "")
                    for i in range(7)]
        all_pages = pages_from_chrono(old_chrono + new_rows)
        self.assertEqual(len(all_pages), 6)
        scraper, rows = self.run_banner(copy.deepcopy(all_pages), copy.deepcopy(old_history))
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["stop_page"], 3)
        self.assertEqual(stats["pages_read"], 3)
        self.assertEqual(self.reads(scraper), [1, 2, 3])
        self.assertEqual(len(rows), 15)
        base_hist, base_added, base_new = merge_with(old_history, flatten(all_pages))
        early_hist, early_added, early_new = merge_with(old_history, rows)
        self.assertEqual(base_added, 7)
        self.assertEqual(early_added, 7)
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual([r["key"] for r in early_new], [r["key"] for r in base_new])

    def test_boundary_page_half_new_half_old_is_not_a_stop_page(self):
        old_chrono = chrono_unique(BAN, 20)
        old_history = history_from(flatten(pages_from_chrono(old_chrono)))
        new_rows = [new_role("新星甲", BAN, ts(30)), new_role("新星乙", BAN, ts(31), "purple")]
        all_pages = pages_from_chrono(old_chrono + new_rows)
        self.assertEqual(len(all_pages), 5)
        # 第 1 页：3 条旧 + 2 条新；第 2 页才全旧。
        old_on_first = sum(1 for r in all_pages[0] if r["time"] < ts(30))
        self.assertEqual((old_on_first, len(all_pages[0]) - old_on_first), (3, 2))
        scraper, rows = self.run_banner(copy.deepcopy(all_pages), copy.deepcopy(old_history))
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["stop_page"], 2)
        self.assertEqual(stats["pages_read"], 2)
        self.assertEqual(len(rows), 10)
        base_hist, base_added, base_new = merge_with(old_history, flatten(all_pages))
        early_hist, early_added, early_new = merge_with(old_history, rows)
        self.assertEqual((base_added, early_added), (2, 2))
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual(sorted(r["key"] for r in early_new), sorted(r["key"] for r in base_new))

    # ------------------------------------------------------------ 同秒/跨页
    BATCH_TIME = ts(100)
    BATCH = [
        ("重金之谜", "动机", ""), ("汀思黎", "角色", "gold"), ("断尾之谜", "动机", ""),
        ("咯队长", "角色", "purple"), ("炮声之谜", "动机", ""), ("炮声之谜", "动机", ""),
        ("狂速之谜", "动机", ""), ("宝匣之谜", "动机", ""), ("馥郁之谜", "动机", ""),
        ("守护之谜", "动机", ""),
    ]

    def batch_rows(self, banner="固定剧目"):
        return [mkrow(n, t, banner, self.BATCH_TIME, c) for n, t, c in self.BATCH]

    def test_old_same_second_batch_spanning_pages_waits_until_whole_batch(self):
        banner = "固定剧目"
        old_chrono = chrono_unique(banner, 20, 3)
        chrono = old_chrono + self.batch_rows(banner)
        pages = pages_from_chrono(chrono)
        self.assertEqual(len(pages), 6)
        # 十连同一秒跨第 1、2 页；第 1 页含重复同名中的第一条，第 2 页含第二条。
        self.assertEqual([r["time"] for r in pages[0]], [self.BATCH_TIME] * 5)
        self.assertEqual([r["name"] for r in pages[0]][:1], ["炮声之谜"])
        self.assertEqual([r["name"] for r in pages[1]][-1], "炮声之谜")
        history = history_from(flatten(pages))
        same_second = [r for r in history["records"] if r["time"] == self.BATCH_TIME]
        self.assertEqual(len(same_second), 10)
        cannon_ns = sorted(r["n"] for r in same_second if r["name"] == "炮声之谜")
        self.assertEqual(cannon_ns, [0, 1])

        scraper, rows = self.run_banner(copy.deepcopy(pages), copy.deepcopy(history), banner)
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["stop_page"], 2)   # 第 1 页只覆盖半批，不能停
        self.assertEqual(stats["pages_read"], 2)
        self.assertEqual(self.reads(scraper, banner), [1, 2])
        self.assertEqual(len(rows), 10)
        merged, added, new_records = merge_with(history, rows)
        self.assertEqual(added, 0)
        self.assertEqual(new_records, [])
        self.assertEqual(norm_history(merged), norm_history(history))

    def test_new_same_second_batch_spanning_pages_is_fully_kept(self):
        banner = "固定剧目"
        old_chrono = chrono_unique(banner, 20, 3)
        old_history = history_from(flatten(pages_from_chrono(old_chrono)))
        pages = pages_from_chrono(old_chrono + self.batch_rows(banner))
        self.assertEqual(len(pages), 6)
        scraper, rows = self.run_banner(copy.deepcopy(pages), copy.deepcopy(old_history), banner)
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["stop_page"], 3)
        self.assertEqual(stats["pages_read"], 3)
        self.assertEqual(len(rows), 15)
        base_hist, base_added, base_new = merge_with(old_history, flatten(pages))
        early_hist, early_added, early_new = merge_with(old_history, rows)
        self.assertEqual((base_added, early_added), (10, 10))
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual(sorted(r["key"] for r in early_new), sorted(r["key"] for r in base_new))
        # 跨页的同名同秒两条都必须入库，n 序号 0/1 保留且 key 不冲突。
        cannons = [r for r in early_new if r["name"] == "炮声之谜" and r["time"] == self.BATCH_TIME]
        self.assertEqual(sorted(r["n"] for r in cannons), [0, 1])
        self.assertEqual(len({r["key"] for r in cannons}), 2)

    def test_incomplete_history_still_catches_missing_duplicate_in_same_second_batch(self):
        banner = "固定剧目"
        old_chrono = chrono_unique(banner, 20, 3)
        pages = pages_from_chrono(old_chrono + self.batch_rows(banner))
        full_history = history_from(flatten(pages))
        partial = copy.deepcopy(full_history)
        dropped = [r for r in partial["records"]
                   if r["name"] == "炮声之谜" and r["time"] == self.BATCH_TIME and r["n"] == 1]
        self.assertEqual(len(dropped), 1)
        partial["records"] = [r for r in partial["records"] if r is not dropped[0]]
        self.assertEqual(len(partial["records"]), 29)
        # 29 条仍落在 6 页可容纳的 26–30 条内，结构校验通过；靠同秒 n 重数与整批闭合兜住。
        scraper, rows = self.run_banner(copy.deepcopy(pages), copy.deepcopy(partial), banner)
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["stop_page"], 3)   # 第 1 页只覆盖旧档中的半批，继续；第 2 页遇到缺的 n=1
        self.assertEqual(stats["pages_read"], 3)
        self.assertEqual(len(rows), 15)
        base_hist, base_added, base_new = merge_with(partial, flatten(pages))
        early_hist, early_added, early_new = merge_with(partial, rows)
        self.assertEqual((base_added, early_added), (1, 1))
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual([r["key"] for r in early_new], [r["key"] for r in base_new])
        self.assertEqual(early_new[0]["name"], "炮声之谜")
        self.assertEqual(early_new[0]["n"], 1)

    # ------------------------------------------------------------ 回退全量
    def test_empty_unreadable_or_structurally_bad_history_falls_back_to_full_scan(self):
        pages = pages_from_chrono(chrono_unique(BAN, 12))
        full_rows = flatten(pages)
        good = history_from(full_rows)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            fh.write("{not valid json")
            broken_path = fh.name
        try:
            unreadable = gacha.load_history(broken_path)
        finally:
            os.unlink(broken_path)
        self.assertEqual(unreadable.get("records"), [])
        cases = {
            "empty": {"uid": "", "updated": "", "records": []},
            "unreadable": unreadable,
            "not_dict": [],
            "records_not_list": {"records": "bad"},
            "missing_records": {"uid": "x"},
            "bad_entry_fields": {"records": [{"banner": BAN}]},
            "tampered_key": None,
            "n_not_contiguous": None,
        }
        tampered = copy.deepcopy(good)
        tampered["records"][0]["key"] = "0" * 16
        cases["tampered_key"] = tampered
        noncontig = copy.deepcopy(good)
        sample = copy.deepcopy(good["records"][0])
        sample["n"] = 2
        sample["key"] = gacha.record_key(sample)
        noncontig["records"].append(sample)
        cases["n_not_contiguous"] = noncontig
        for label, hist in cases.items():
            with self.subTest(case=label):
                logs = []
                scraper, rows = self.run_banner(copy.deepcopy(pages), hist, BAN, logs.append)
                stats = scraper.last_banner_stats
                self.assertFalse(stats["early_stopped"])
                self.assertEqual(stats["pages_read"], len(pages))
                self.assertEqual(self.reads(scraper), [1, 2, 3])
                self.assertEqual(len(rows), 12)
                self.assertTrue(stats["early_stop_blocked"])
                self.assertIn("不提前停止", "\n".join(logs))
                if label in ("empty", "unreadable"):
                    hist_m, added, _ = merge_with(hist, rows)
                    base_m, base_added, _ = merge_with(hist, full_rows)
                    self.assertEqual(added, base_added)
                    self.assertEqual(norm_history(hist_m), norm_history(base_m))

    def test_incomplete_older_history_never_stops_early_and_merges_like_full_scan(self):
        # 真实游戏共 30 条（6 页），旧档只有较新的 20 条，缺的 10 条在最旧的页。
        all_pages = pages_from_chrono(chrono_unique(BAN, 30))
        history = history_from(flatten(pages_from_chrono(chrono_unique(BAN, 30)[10:])))
        self.assertEqual(len(history["records"]), 20)
        scraper, rows = self.run_banner(copy.deepcopy(all_pages), history)
        stats = scraper.last_banner_stats
        self.assertFalse(stats["early_stopped"])
        self.assertEqual(stats["pages_read"], 6)
        self.assertEqual(self.reads(scraper), [1, 2, 3, 4, 5, 6])
        self.assertEqual(stats["stop_reason"], "last_page")
        # 前 4 页全旧，但旧档 20 条 + 已见新增 0 条装不进 6 页（26–30），不早停；
        # 读到第 5 页遇到缺的记录后新增候选仍不够，直到末页读完；合并结果与全量一致。
        base_hist, base_added, base_new = merge_with(history, flatten(all_pages))
        early_hist, early_added, early_new = merge_with(history, rows)
        self.assertEqual((base_added, early_added), (10, 10))
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual(sorted(r["key"] for r in early_new), sorted(r["key"] for r in base_new))

    def test_history_with_more_records_than_current_pages_blocks_early_stop(self):
        history = history_from(chrono_unique(BAN, 40))
        pages = pages_from_chrono(chrono_unique(BAN, 12))
        self.assertEqual(len(pages), 3)
        scraper, rows = self.run_banner(copy.deepcopy(pages), history)
        stats = scraper.last_banner_stats
        self.assertFalse(stats["early_stopped"])
        self.assertEqual(stats["pages_read"], 3)
        self.assertEqual(self.reads(scraper), [1, 2, 3])
        self.assertIn("超过", stats["early_stop_blocked"])

    def test_first_page_all_unmatched_reads_full_round(self):
        old_history = history_from(flatten(pages_from_chrono(
            [mkrow(MOTIVES[i % len(MOTIVES)], "动机", BAN, ts(-1000 + i)) for i in range(12)])))
        pages = pages_from_chrono(chrono_unique(BAN, 12))
        scraper, rows = self.run_banner(copy.deepcopy(pages), old_history)
        stats = scraper.last_banner_stats
        self.assertFalse(stats["early_stopped"])
        self.assertEqual(stats["pages_read"], 3)
        self.assertEqual(self.reads(scraper), [1, 2, 3])
        self.assertEqual(stats["stop_reason"], "last_page")
        base_hist, base_added, base_new = merge_with(old_history, flatten(pages))
        early_hist, early_added, early_new = merge_with(old_history, rows)
        self.assertEqual(early_added, base_added)
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        self.assertEqual([r["key"] for r in early_new], [r["key"] for r in base_new])

    def test_short_page_and_bad_rows_only_disable_early_stop(self):
        old_chrono = chrono_unique(BAN, 12)
        good_pages = pages_from_chrono(old_chrono)
        history = history_from(flatten(good_pages))
        # 1) 第 1 页 OCR 漏读一行（只剩 4 行）
        short_pages = copy.deepcopy(good_pages)
        short_pages[0] = short_pages[0][:4]
        scraper, rows = self.run_banner(short_pages, copy.deepcopy(history))
        stats = scraper.last_banner_stats
        self.assertFalse(stats["early_stopped"])
        self.assertEqual(stats["pages_read"], 3)
        self.assertEqual(self.reads(scraper), [1, 2, 3])
        self.assertIn("只读到 4 行", stats["early_stop_blocked"])
        base_hist, base_added, _ = merge_with(history, flatten(short_pages))
        early_hist, early_added, _ = merge_with(history, rows)
        self.assertEqual(early_added, base_added)
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))

        # 2) 第 2 页有字段/时间/卡池异常的行：关闭该池提前停止读全量。
        bad_variants = {
            "empty_name": lambda r: dict(r, name=""),
            "bad_time": lambda r: dict(r, time="2026-13-40 99:99:99"),
            "missing_type": lambda r: dict(r, type=""),
            "other_banner": lambda r: dict(r, banner="固定独白"),
        }
        old20 = chrono_unique(BAN, 20)
        pages20 = pages_from_chrono(old20 + [new_role("新星甲", BAN, ts(30))])
        hist20 = history_from(flatten(pages_from_chrono(old20)))
        for label, mutate in bad_variants.items():
            with self.subTest(case=label):
                bad = copy.deepcopy(pages20)
                bad[1][0] = mutate(bad[1][0])
                scraper, rows = self.run_banner(bad, copy.deepcopy(hist20))
                stats = scraper.last_banner_stats
                self.assertFalse(stats["early_stopped"])
                self.assertEqual(stats["pages_read"], len(pages20))
                self.assertEqual(self.reads(scraper), list(range(1, len(pages20) + 1)))
                self.assertTrue(stats["early_stop_blocked"])

    def test_anomalous_page_numbers_never_trigger_early_stop(self):
        pages = pages_from_chrono(chrono_unique(BAN, 12))
        history = history_from(flatten(pages))
        rows = pages[0]
        for page, total in [(None, 3), (0, 3), (-1, 3), (1, 0), (1, -3),
                            (True, 3), (1, True), (1.0, 3), ("1", 3)]:
            with self.subTest(page=page, total=total):
                tracker = gacha._EarlyStopTracker(copy.deepcopy(history), BAN)
                self.assertTrue(tracker.enabled)
                stop, _detail = tracker.evaluate(copy.deepcopy(rows), page, total)
                self.assertFalse(stop)
                self.assertFalse(tracker.enabled)
                self.assertIn("页码异常", tracker.blocked_reason)
        # 起始页不是 1
        tracker = gacha._EarlyStopTracker(copy.deepcopy(history), BAN)
        stop, _ = tracker.evaluate(copy.deepcopy(rows), 2, 3)
        self.assertFalse(stop)
        self.assertIn("起始页不是第 1 页", tracker.blocked_reason)
        # 页数明显容不下旧档条数（12 条 > 2 页 10 条）也不信
        tracker = gacha._EarlyStopTracker(copy.deepcopy(history), BAN)
        stop, _ = tracker.evaluate(copy.deepcopy(rows), 1, 2)
        self.assertFalse(stop)
        self.assertIn("超过", tracker.blocked_reason)

        # 正在跨页的同秒整批（第 1 页不能停）之后，页码跳号或总页数变化都要关闭。
        banner = "固定剧目"
        batch_pages = pages_from_chrono(chrono_unique(banner, 20, 3) + self.batch_rows(banner))
        batch_hist = history_from(flatten(batch_pages))
        tracker = gacha._EarlyStopTracker(copy.deepcopy(batch_hist), banner)
        stop, _ = tracker.evaluate(copy.deepcopy(batch_pages[0]), 1, 6)
        self.assertFalse(stop)
        self.assertTrue(tracker.enabled)          # 只是整批未闭合，不是异常
        stop, _ = tracker.evaluate(copy.deepcopy(batch_pages[2]), 3, 6)
        self.assertFalse(stop)
        self.assertIn("页码不连续", tracker.blocked_reason)
        tracker = gacha._EarlyStopTracker(copy.deepcopy(batch_hist), banner)
        self.assertEqual(tracker.evaluate(copy.deepcopy(batch_pages[0]), 1, 6), (False, ""))
        self.assertTrue(tracker.enabled)
        stop, _ = tracker.evaluate(copy.deepcopy(batch_pages[1]), 2, 7)
        self.assertFalse(stop)
        self.assertIn("页码不连续", tracker.blocked_reason)

    def test_other_banner_corruption_does_not_affect_current_banner(self):
        b1, b2 = "限时剧目", "固定剧目"
        pages1 = pages_from_chrono(chrono_unique(b1, 17, 0))
        pages2 = pages_from_chrono(chrono_unique(b2, 13, 1))
        history = history_from(flatten(pages1) + flatten(pages2))
        corrupt = copy.deepcopy(history)
        for r in corrupt["records"]:
            if r["banner"] == b2:
                r["key"] = "0" * 16
                break
        logs = []
        sink = lambda *a: logs.append(" ".join(str(x) for x in a))  # noqa: E731
        scraper = FakeScraper({b1: pages1, b2: pages2}, corrupt, sink)
        rows1 = scraper.scrape_banner(b1)
        rows2 = scraper.scrape_banner(b2)
        s1, s2 = scraper.scrape_stats
        self.assertTrue(s1["early_stopped"])
        self.assertEqual((s1["banner"], s1["pages_read"], s1["stop_page"]), (b1, 1, 1))
        self.assertFalse(s2["early_stopped"])
        self.assertEqual(s2["pages_read"], len(pages2))
        self.assertTrue(s2["early_stop_blocked"])
        self.assertEqual(len(rows1), 5)
        self.assertEqual(len(rows2), 13)

        # 反过来只坏 b1，b2 仍可提前停止
        corrupt2 = copy.deepcopy(history)
        for r in corrupt2["records"]:
            if r["banner"] == b1:
                r["key"] = "0" * 16
                break
        scraper = FakeScraper({b1: pages1, b2: pages2}, corrupt2)
        scraper.scrape_banner(b1)
        scraper.scrape_banner(b2)
        s1, s2 = scraper.scrape_stats
        self.assertFalse(s1["early_stopped"])
        self.assertEqual(s1["pages_read"], len(pages1))
        self.assertTrue(s2["early_stopped"])
        self.assertEqual((s2["pages_read"], s2["stop_page"]), (1, 1))

    # ------------------------------------------------------------ 合并不变量
    def test_early_stop_merge_still_backfills_color(self):
        chrono = chrono_unique(BAN, 9)
        chrono[-1] = dict(chrono[-1], color="")  # 旧档里最新一条颜色缺失
        full_pages = pages_from_chrono(chrono)
        history = history_from(flatten(full_pages))
        newest_key = gacha.record_key(dict(chrono[-1], n=0))
        target = [r for r in history["records"] if r["key"] == newest_key][0]
        target["color"] = ""
        # 游戏里这次读到了颜色（身份字段不变）
        game_pages = copy.deepcopy(full_pages)
        game_pages[0][-1]["color"] = "purple"
        scraper, rows = self.run_banner(game_pages, copy.deepcopy(history))
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["pages_read"], 1)
        early_hist, added, _ = merge_with(history, rows)
        base_hist, base_added, _ = merge_with(history, flatten(game_pages))
        self.assertEqual((added, base_added), (0, 0))
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        got = [r for r in early_hist["records"] if r["key"] == newest_key][0]
        self.assertEqual(got["color"], "purple")

    def test_early_stop_merge_still_runs_fix_names_and_rekeys(self):
        chrono = chrono_unique(BAN, 12)
        # 让「宝匣之谜」在旧档里出现多次（common），其中一条是 OCR 错字「宝匣之迷」。
        for i, r in enumerate(chrono):
            if i % 3 == 0:
                r["name"] = "宝匣之谜"
        typo_idx = next(i for i, r in enumerate(chrono) if r["name"] == "宝匣之谜")
        chrono[typo_idx]["name"] = "宝匣之迷"
        # 先不自动修正，构建一份“旧档”（含错字、key 与错字自洽）。
        with mock.patch.object(gacha, "fix_names", lambda h: 0):
            history = history_from(flatten(pages_from_chrono(chrono)))
        typo_rec = [r for r in history["records"] if r["name"] == "宝匣之迷"]
        self.assertEqual(len(typo_rec), 1)
        game_pages = pages_from_chrono(chrono)
        scraper, rows = self.run_banner(copy.deepcopy(game_pages), copy.deepcopy(history))
        stats = scraper.last_banner_stats
        self.assertTrue(stats["early_stopped"])
        self.assertEqual(stats["pages_read"], 1)
        early_hist, added, new_records = merge_with(history, rows)
        base_hist, base_added, _ = merge_with(history, flatten(game_pages))
        self.assertEqual((added, base_added), (0, 0))
        self.assertEqual(norm_history(early_hist), norm_history(base_hist))
        names = Counter(r["name"] for r in early_hist["records"])
        self.assertNotIn("宝匣之迷", names)
        self.assertGreaterEqual(names["宝匣之谜"], 2)
        self.assertEqual(new_records, [])
        self.assertTrue(all(r["key"] == gacha.record_key(r) for r in early_hist["records"]))


class ScanGachaIntegrationTests(unittest.TestCase):
    def test_scan_gacha_exposes_diagnostics_without_changing_result_contract(self):
        b1, b2 = "限时剧目", "固定剧目"
        old20 = chrono_unique(b1, 20)
        old_history = history_from(flatten(pages_from_chrono(old20)))
        new_rows = [new_role("新星甲", b1, ts(30)), new_role("新星乙", b1, ts(31), "purple")]
        pages_by_banner = {
            b1: pages_from_chrono(old20 + new_rows),
            b2: pages_from_chrono(chrono_unique(b2, 13, 1)),
        }
        # b2 的旧档
        h_b2 = history_from(flatten(pages_by_banner[b2]))
        seeded = copy.deepcopy(old_history)
        seeded["records"].extend(copy.deepcopy(h_b2["records"]))
        seeded["records"].sort(key=lambda r: r.get("time", ""), reverse=True)

        class DummyLive:
            def text(self):
                return "UID：123456789"

        fake = FakeScraper(copy.deepcopy(pages_by_banner), copy.deepcopy(seeded))
        saved = {}

        def fake_save(history, path=gacha.DATA_PATH):
            saved["history"] = copy.deepcopy(history)
            saved["path"] = path

        logs = []

        def log(*args):
            logs.append(" ".join(str(x) for x in args))

        def make_fake(L, log=None, history=None):
            fake.log = log or (lambda *a: None)
            return fake

        with mock.patch.object(gacha, "load_history", side_effect=lambda *a, **k: copy.deepcopy(seeded)), \
                mock.patch.object(gacha, "save_history", side_effect=fake_save), \
                mock.patch.object(gacha, "GachaScraper", side_effect=make_fake), \
                mock.patch("sc.live.Live", side_effect=lambda *a, **k: DummyLive()):
            res = gacha.scan_gacha(banners=(b1, b2), log=log)
        self.assertEqual(res["error"], "")
        self.assertEqual(res["old_count"], 20 + 13)
        self.assertEqual(res["added"], 2)
        self.assertEqual(res["new_mode"], "pulls")
        self.assertEqual(res["new_count"], 2)
        for key in ("added", "history", "new_records", "new_groups", "new_mode", "new_report",
                    "new_count", "new_kinds", "old_count", "error", "scrape_stats"):
            self.assertIn(key, res)
        stats = res["scrape_stats"]
        self.assertEqual([s["banner"] for s in stats], [b1, b2])
        self.assertTrue(stats[0]["early_stopped"])
        self.assertEqual((stats[0]["pages_read"], stats[0]["stop_page"]), (2, 2))
        self.assertTrue(stats[1]["early_stopped"])
        self.assertEqual(stats[1]["pages_read"], 1)
        self.assertIn("history", saved)
        self.assertEqual(saved["path"], gacha.DATA_PATH)  # 单测里已用 mock 拦截，不会真写盘
        self.assertIn("提前停止", "\n".join(str(x) for x in logs))

        # 合并后与“旧档 + 本次全量扫描”完全一致
        full_rows = flatten(pages_by_banner[b1]) + flatten(pages_by_banner[b2])
        base_hist, base_added, _ = merge_with(seeded, full_rows)
        self.assertEqual(base_added, res["added"])
        self.assertEqual(norm_history(saved["history"]), norm_history(base_hist))


if __name__ == "__main__":
    unittest.main(verbosity=2)
