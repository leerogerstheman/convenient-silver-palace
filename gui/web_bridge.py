"""Whitelist QWebChannel bridge for the optional local HTML UI.

Only explicit ``@Slot`` methods and two signals are visible to the page.  The
bridge is a plain QObject (never the MainWindow, config or task objects); it
serialises small JSON-compatible DTOs and validates every argument.  The only
built-in QObject member that QWebChannel exposes beyond the allow-list is the
inherited ``deleteLater`` slot; the page bootstrap removes it client-side.

This module depends only on PySide6.QtCore so its logic can be unit-tested in
the normal Qt Widgets-only environment.
"""
from __future__ import annotations

from gui.web_backdrop import BackdropBridgeMixin

import threading
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from sc import i18n

APP_VERSION = "v0.2 Beta"
RING_MAX = 3000
BATCH_MAX = 100
BATCHES_PER_TICK = 5      # <= 500 records / 50 ms = 10k records/s drain ceiling
LEVELS = ("info", "ok", "warn", "err")
MAX_MESSAGE_CHARS = 12000

# Visible strings used by web/logs.html + logs.js. Chinese is the source key;
# English lives in sc/i18n_catalog.py and is resolved at snapshot time.
UI_LABELS = (
    "运行日志",
    "连接中…",
    "已连接",
    "加载失败",
    "消息",
    "当前筛选下无日志",
    "暂无日志",
    "任务开始后显示。",
    "查看全部",
    "回到底部",
    "跟随中",
    "已暂停",
    "显示 {shown} / {total} 条",
    "已清空",
    "清空失败",
    "已导出",
    "导出失败",
    "无法打开日志目录",
    "清空",
    "导出日志…",
    "打开日志目录",
    "自动滚动",
    "全部",
    "信息",
    "成功",
    "警告",
    "错误",
    "时间",
    "级别",
    "日志操作",
    "日志内容",
    "按日志级别筛选",
)


def _is_int(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and float(value).is_integer()


class WebUiBridge(BackdropBridgeMixin):
    """One registered QWebChannel object named ``csp`` for the logs slice."""

    log_batch = Signal("QVariant")
    notice = Signal("QVariant")

    def __init__(self, controller, parent=None, *, timer_ms: int = 50):
        super().__init__(parent)
        self._controller = controller
        self._lock = threading.Lock()
        self._ring: deque[tuple[int, str, str, str]] = deque(maxlen=RING_MAX)
        self._pending: deque[tuple[int, str, str, str]] = deque()
        self._next_seq = 1
        self._dropped = 0
        self._epoch = 1
        self._reset_pending = False
        self._timer = QTimer(self)
        self._timer.setInterval(int(timer_ms))
        self._timer.timeout.connect(self._flush)
        self._timer.start()

    # ------------------------------------------------------------ producer side
    def seed_logs(self, rows) -> None:
        """Seed the ring from MainWindow._log_buf without emitting live batches."""
        with self._lock:
            for row in rows:
                try:
                    ts, level, msg = row[0], row[1], row[2]
                except Exception:
                    continue
                self._store_locked(str(ts), str(level), str(msg), emit=False)

    def append_log(self, ts: str, level: str, msg: str) -> None:
        with self._lock:
            self._store_locked(str(ts), str(level), str(msg), emit=True)

    def _store_locked(self, ts: str, level: str, msg: str, *, emit: bool) -> None:
        lv = str(level or "info").lower()
        if lv not in LEVELS:
            lv = "info"
        text = str(msg if msg is not None else "")
        if len(text) > MAX_MESSAGE_CHARS:
            text = text[:MAX_MESSAGE_CHARS] + " …"
        rec = (self._next_seq, ts, lv, text)
        self._next_seq += 1
        if len(self._ring) == self._ring.maxlen:
            self._dropped += 1
        self._ring.append(rec)
        if emit:
            self._pending.append(rec)

    # ------------------------------------------------------------ UI-thread pump
    def _flush(self) -> None:
        reset = None
        batches = []
        with self._lock:
            if self._reset_pending:
                self._reset_pending = False
                reset = {"ok": True, "epoch": self._epoch, "reset": True, "records": [],
                         "next_seq": self._next_seq, "ring_size": len(self._ring)}
            for _ in range(BATCHES_PER_TICK):
                if not self._pending:
                    break
                recs = []
                while self._pending and len(recs) < BATCH_MAX:
                    rec = self._pending.popleft()
                    recs.append([rec[0], rec[1], rec[2], rec[3]])
                batches.append({"ok": True, "epoch": self._epoch, "reset": False, "records": recs,
                                "next_seq": self._next_seq, "ring_size": len(self._ring)})
        if reset is not None:
            self.log_batch.emit(reset)
        for batch in batches:
            self.log_batch.emit(batch)

    def stop(self) -> None:
        try:
            self._timer.stop()
        except Exception:
            pass

    def reset_store(self) -> tuple[int, int]:
        """Clear view/ring after user clear; monotonic seq continues, epoch bumps."""
        with self._lock:
            self._ring.clear()
            self._pending.clear()
            self._dropped = 0
            self._epoch += 1
            self._reset_pending = True
            return self._epoch, self._next_seq

    def labels(self) -> dict:
        return {key: i18n.tr(key) for key in UI_LABELS}

    # ------------------------------------------------------------ QWebChannel slots
    @Slot(result="QVariant")
    def get_snapshot(self):
        try:
            with self._lock:
                ring_size = len(self._ring)
                dropped = self._dropped
                epoch = self._epoch
                next_seq = self._next_seq
                highest = next_seq - 1
            return {
                "ok": True,
                "version": APP_VERSION,
                "language": i18n.current(),
                "busy": bool(getattr(self._controller, "busy", False)),
                "epoch": epoch,
                "next_seq": next_seq,
                "log_seq": highest,
                "log_total": ring_size,
                "ring_size": ring_size,
                "ring_max": RING_MAX,
                "dropped": dropped,
                "capabilities": ["logs.read", "logs.clear", "logs.export", "logs.open_dir"],
                "labels": self.labels(),
            }
        except Exception:
            return {"ok": False, "error": {"code": "snapshot_failed"}}

    @Slot("QVariant", "QVariant", result="QVariant")
    def get_logs(self, after_seq, limit):
        if not _is_int(after_seq) or not _is_int(limit):
            return {"ok": False, "error": {"code": "invalid_argument"}}
        after = int(after_seq)
        cap = int(limit)
        if after < 0 or cap < 1 or cap > 500:
            return {"ok": False, "error": {"code": "invalid_argument"}}
        with self._lock:
            first = self._ring[0][0] if self._ring else None
            last = self._ring[-1][0] if self._ring else None
            picked = [list(r) for r in self._ring if r[0] > after][:cap]
            has_more = bool(picked) and last is not None and picked[-1][0] < last
            next_after = picked[-1][0] if picked else after
            dropped_before = (first - 1 - after) if (first is not None and first > after + 1) else 0
            return {
                "ok": True,
                "epoch": self._epoch,
                "records": picked,
                "next_after": next_after,
                "has_more": bool(has_more),
                "first_seq": first,
                "last_seq": last,
                "next_seq": self._next_seq,
                "ring_size": len(self._ring),
                "dropped": self._dropped,
                "dropped_before_first": dropped_before,
            }

    @Slot(result="QVariant")
    def clear_logs(self):
        try:
            self._controller._clear_logs()
            with self._lock:
                return {"ok": True, "epoch": self._epoch, "next_seq": self._next_seq}
        except Exception:
            return {"ok": False, "error": {"code": "clear_failed"}}

    @Slot(result="QVariant")
    def export_logs(self):
        try:
            result = self._controller.export_log()
            return {"ok": True, "exported": bool(result)}
        except Exception:
            return {"ok": False, "error": {"code": "export_failed"}}

    @Slot(result="QVariant")
    def open_log_dir(self):
        try:
            self._controller.open_logs()
            return {"ok": True}
        except Exception:
            return {"ok": False, "error": {"code": "open_dir_failed"}}
