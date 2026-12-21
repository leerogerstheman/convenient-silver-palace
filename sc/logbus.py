"""进程内日志总线：脚本/任务把日志发到这里，GUI 轮询显示。"""
from __future__ import annotations

import queue
import time

_bus: "queue.Queue[tuple[float, str, str]]" = queue.Queue(maxsize=4000)


def emit(msg: str, level: str = "info") -> None:
    try:
        _bus.put_nowait((time.time(), level, str(msg)))
    except queue.Full:
        pass


def drain() -> list[tuple[float, str, str]]:
    out = []
    while True:
        try:
            out.append(_bus.get_nowait())
        except queue.Empty:
            break
    return out
