"""全局热键（Win32 RegisterHotKey）。目前只用 F8 作为「停止当前自动化任务」。"""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

WM_HOTKEY = 0x0312
VK_F8 = 0x77
_MOD_NOREPEAT = 0x4000
_HOTKEY_ID = 0x5350  # 'SP'

_lock = threading.Lock()
_started = False


def start_f8(callback, on_error=None) -> bool:
    """注册全局 F8。成功返回 True；被其它程序占用或失败返回 False（并调用 on_error）。"""
    global _started
    with _lock:
        if _started:
            return True
        _started = True

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    ready = threading.Event()
    result = {"ok": False, "err": 0}

    def _run() -> None:
        ok = user32.RegisterHotKey(None, _HOTKEY_ID, _MOD_NOREPEAT, VK_F8)
        result["ok"] = bool(ok)
        result["err"] = 0 if ok else ctypes.get_last_error()
        ready.set()
        if not ok:
            global _started
            with _lock:
                _started = False
            return
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and int(msg.wParam) == _HOTKEY_ID:
                    try:
                        callback()
                    except Exception:
                        pass
        finally:
            try:
                user32.UnregisterHotKey(None, _HOTKEY_ID)
            except Exception:
                pass
            with _lock:
                _started = False

    threading.Thread(target=_run, name="sp-hotkey-f8", daemon=True).start()
    ready.wait(2.0)
    if not result["ok"]:
        try:
            if on_error is not None:
                on_error(result["err"])
        except Exception:
            pass
    return bool(result["ok"])
