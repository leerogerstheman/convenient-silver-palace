"""Offline unit tests for the local HTML UI whitelist bridge (no WebEngine needed).

Run with the normal CSP interpreter / a Qt Widgets-only environment:
    python tools/test_web_bridge_offline.py
Uses only synthetic log strings and a fake controller; never reads config,
gacha history, screenshots or any user data.
"""
from __future__ import annotations

import os
import sys
from collections import deque

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QCoreApplication  # noqa: E402

from gui.web_bridge import RING_MAX, WebUiBridge  # noqa: E402
from sc import i18n  # noqa: E402


class FakeController:
    def __init__(self):
        self.busy = False
        self._log_buf = deque(maxlen=3000)
        self.bridge = None
        self.open_calls = 0
        self.export_result = r"C:\tmp\synthetic-export.txt"
        self.fail_clear = False
        self.fail_export = False
        self.fail_open = False

    def _clear_logs(self):
        if self.fail_clear:
            raise RuntimeError("synthetic clear failure")
        self._log_buf.clear()
        if self.bridge is not None:
            self.bridge.reset_store()

    def export_log(self):
        if self.fail_export:
            raise RuntimeError("synthetic export failure")
        return self.export_result

    def open_logs(self):
        if self.fail_open:
            raise RuntimeError("synthetic open failure")
        self.open_calls += 1


def collect(bridge):
    events = []
    bridge.log_batch.connect(lambda dto: events.append(dto))
    return events


def test_seed_snapshot_and_labels(app):
    c = FakeController()
    c._log_buf.extend([("10:00:01", "info", "合成日志 A"), ("10:00:02", "ok", "合成日志 B")])
    b = WebUiBridge(c, timer_ms=20)
    c.bridge = b
    b.seed_logs(list(c._log_buf))
    i18n.set_language("zh")
    snap = b.get_snapshot()
    assert snap["ok"] and snap["language"] == "zh" and snap["log_seq"] == 2 and snap["ring_size"] == 2, snap
    assert snap["labels"]["运行日志"] == "运行日志"
    assert snap["labels"]["已清空"] == "已清空" and snap["labels"]["无法打开日志目录"] == "无法打开日志目录"
    assert "运行日志 · 实时流" not in snap["labels"] and "只写入本机 logs\\ 目录，不上传网络" not in snap["labels"]
    assert "保留最近 {n} 条" not in snap["labels"] and "实时跟随中" not in snap["labels"]
    assert "synthetic" not in str(snap) and "tmp" not in str(snap).lower()
    i18n.set_language("en")
    snap_en = b.get_snapshot()
    assert snap_en["language"] == "en"
    assert snap_en["labels"]["运行日志"] == "Run log"
    assert snap_en["labels"]["消息"] == "Message"
    assert snap_en["labels"]["当前筛选下无日志"] == "No logs in this filter"
    assert snap_en["labels"]["显示 {shown} / {total} 条"] == "Showing {shown} / {total} entries"
    assert snap_en["labels"]["已清空"] == "Cleared" and snap_en["labels"]["清空失败"] == "Clear failed"
    assert snap_en["labels"]["已导出"] == "Exported" and snap_en["labels"]["导出失败"] == "Export failed"
    assert snap_en["labels"]["无法打开日志目录"] == "Could not open the log folder"
    assert snap_en["labels"]["连接中…"] == "Connecting…" and snap_en["labels"]["加载失败"] == "Load failed"
    assert snap_en["labels"]["跟随中"] == "Following" and snap_en["labels"]["已暂停"] == "Paused"
    assert snap_en["labels"]["自动滚动"] == "Auto-scroll" and snap_en["labels"]["查看全部"] == "View all"
    assert "只写入本机 logs\\ 目录，不上传网络" not in snap_en["labels"] and "保留最近 {n} 条" not in snap_en["labels"]
    assert all((v == k) or not any("\u4e00" <= ch <= "\u9fff" for ch in v) for k, v in snap_en["labels"].items()), snap_en["labels"]
    i18n.set_language("zh")
    events = collect(b)
    b._flush()  # seeded backlog is not re-emitted as live batches
    assert events == [], events
    r = b.get_logs(0, 500)
    assert r["ok"] and len(r["records"]) == 2 and [x[0] for x in r["records"]] == [1, 2]
    assert r["records"][0][1:] == ["10:00:01", "info", "合成日志 A"]
    assert r["has_more"] is False and r["next_seq"] == 3
    b.stop()


def test_validation_and_whitelist_surface(app):
    c = FakeController()
    b = WebUiBridge(c, timer_ms=60000)
    c.bridge = b
    bad = [[-1, 10], [0, 0], [0, 501], [0, 99999], ["abc", 5], [0, "x"], [None, 10], [0, True], [1.5, 10], [0, False]]
    for after, limit in bad:
        r = b.get_logs(after, limit)
        assert r == {"ok": False, "error": {"code": "invalid_argument"}}, (after, limit, r)
    assert b.get_logs(0, 500)["records"] == []
    # No dynamic dispatch/arbitrary file or command API is present on the bridge.
    for name in ("evaluate_js", "run_shell", "exec", "delete_all", "get_config", "set_config", "read_file", "write_file", "open_url"):
        assert not hasattr(b, name), name
    b.stop()


def test_ring_overflow_batches_and_reconnect_pages(app):
    c = FakeController()
    b = WebUiBridge(c, timer_ms=60000)
    c.bridge = b
    events = collect(b)
    total = 3100
    for i in range(total):
        b.append_log("11:00:00", ("info", "ok", "warn", "err")[i % 4], f"合成训练日志 #{i + 1}")
    snap = b.get_snapshot()
    assert snap["ring_size"] == RING_MAX == 3000 and snap["dropped"] == 100 and snap["next_seq"] == total + 1, snap
    # get_logs is bounded, ordered, unique and reports overflow instead of dumping everything.
    after = 0
    all_rows = []
    pages = 0
    while True:
        r = b.get_logs(after, 500)
        assert r["ok"] and len(r["records"]) <= 500
        pages += 1
        all_rows.extend(r["records"])
        after = r["next_after"]
        if not r["has_more"]:
            break
    seqs = [r[0] for r in all_rows]
    assert pages == 6 and len(seqs) == 3000 and seqs == list(range(101, 3101)), (pages, len(seqs), seqs[:3], seqs[-3:])
    assert len(set(seqs)) == 3000
    first = b.get_logs(0, 1)
    assert first["dropped_before_first"] == 100 and first["records"][0][0] == 101
    assert b.get_logs(100, 1)["dropped_before_first"] == 0
    beyond = b.get_logs(999999, 500)
    assert beyond["ok"] and beyond["records"] == [] and beyond["has_more"] is False and beyond["next_after"] == 999999
    # Live flush: <=100 records per batch, <=5 batches per 50 ms tick, no gaps/dupes.
    b._flush()
    emitted = []
    for ev in events:
        assert ev["reset"] is False and ev["epoch"] == 1
        assert len(ev["records"]) <= 100
        emitted.extend(ev["records"])
    assert len(events) == 5 and len(emitted) == 500 and emitted[0][0] == 1 and emitted[-1][0] == 500
    events.clear()
    guard = 0
    while True:
        before = len(events)
        b._flush()
        guard += 1
        assert guard < 20
        if len(events) == before:
            break
    rest = [r for ev in events for r in ev["records"]]
    assert rest[0][0] == 501 and rest[-1][0] == 3100 and len(rest) == 2600
    assert all(len(ev["records"]) <= 100 for ev in events)
    # Bulk overflow still preserves exact order of the live stream.
    all_live = emitted + rest
    assert [r[0] for r in all_live] == list(range(1, 3101))
    assert all(len(r) == 4 and isinstance(r[3], str) for r in all_live)
    b.stop()


def test_clear_epoch_export_open_and_errors(app):
    c = FakeController()
    c._log_buf.append(("12:00:00", "info", "原生缓冲日志"))
    b = WebUiBridge(c, timer_ms=60000)
    c.bridge = b
    b.seed_logs(list(c._log_buf))
    events = collect(b)
    # Idle/export/open acks.
    ex = b.export_logs()
    assert ex == {"ok": True, "exported": True}, ex
    c.export_result = ""
    assert b.export_logs() == {"ok": True, "exported": False}
    assert b.open_log_dir() == {"ok": True} and c.open_calls == 1
    # Clear via the bridge goes through the existing native handler, bumps epoch and keeps seq monotonic.
    ack = b.clear_logs()
    assert ack == {"ok": True, "epoch": 2, "next_seq": 2}, ack
    assert len(c._log_buf) == 0 and b.get_snapshot()["ring_size"] == 0
    b._flush()
    resets = [e for e in events if e["reset"]]
    assert len(resets) == 1 and resets[0]["epoch"] == 2 and resets[0]["records"] == [] and resets[0]["next_seq"] == 2
    assert b.get_logs(0, 500)["records"] == []
    events.clear()
    b.append_log("12:00:01", "warn", "清空后的新日志")
    b._flush()
    assert len(events) == 1 and events[0]["reset"] is False and events[0]["epoch"] == 2
    rec = events[0]["records"][0]
    assert rec[0] == 2 and rec[2] == "warn" and rec[3] == "清空后的新日志", rec
    assert b.get_snapshot()["log_seq"] == 2 and b.get_snapshot()["epoch"] == 2
    # Structured errors never leak exception strings.
    c.fail_clear = c.fail_export = c.fail_open = True
    for name, call, code in (("clear", b.clear_logs, "clear_failed"), ("export", b.export_logs, "export_failed"), ("open", b.open_log_dir, "open_dir_failed")):
        r = call()
        assert r["ok"] is False and r["error"]["code"] == code, (name, r)
        assert "synthetic" not in str(r), r
    b.stop()


def test_large_message_is_bounded_and_level_normalised(app):
    c = FakeController()
    b = WebUiBridge(c, timer_ms=60000)
    c.bridge = b
    events = collect(b)
    b.append_log("13:00:00", "verbose-custom", "x" * 20000)
    b._flush()
    rec = events[0]["records"][0]
    assert rec[2] == "info" and len(rec[3]) <= 12002 and rec[3].endswith("…"), (rec[2], len(rec[3]))
    b.stop()


def main():
    app = QCoreApplication.instance() or QCoreApplication([])
    i18n.set_language("zh")
    tests = [test_seed_snapshot_and_labels, test_validation_and_whitelist_surface,
             test_ring_overflow_batches_and_reconnect_pages, test_clear_epoch_export_open_and_errors,
             test_large_message_is_bounded_and_level_normalised]
    for t in tests:
        t(app)
        print("PASS", t.__name__)
    print("test_web_bridge_offline OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
