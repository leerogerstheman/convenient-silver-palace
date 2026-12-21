"""全局停止开关：GUI 的「停止」按钮 / 全局 F8 / 命令行 F8 共用。

自动化任务在每次发送输入前会检查这里（sc.w32），长时间循环也会定期检查；
触发后抛 StopRequested（或返回 "stopped"），由 GUI 的 run_bg 统一收尾。
"""
from __future__ import annotations

import threading

_event = threading.Event()
_reason = ""


class StopRequested(Exception):
    """Raised when the user asked to stop the current automation task."""


def request(reason: str = "用户停止") -> None:
    global _reason
    _reason = reason or "用户停止"
    _event.set()


def clear() -> None:
    global _reason
    _reason = ""
    _event.clear()


def is_set() -> bool:
    return _event.is_set()


def reason() -> str:
    return _reason


def check() -> None:
    if _event.is_set():
        raise StopRequested(_reason or "用户停止")
