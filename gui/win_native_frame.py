"""Windows native frame helpers for the frameless CSP shell.

The visible CSP window stays a Qt frameless translucent rounded window.  On
real Windows we additionally opt the top-level HWND into the native caption
contract: WS_THICKFRAME + WS_MAXIMIZEBOX are present, draggable Qt regions are
reported as HTCAPTION/HTMAXBUTTON from WM_NCHITTEST, and Windows itself then
owns caption moves/snapping (including the top Snap layouts bar).  No synthetic
overlay or synthetic mouse movement is generated here.
"""
from __future__ import annotations

import ctypes
import sys

GWL_STYLE = -16
WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

WM_NCHITTEST = 0x0084
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
WM_NCLBUTTONDBLCLK = 0x00A3
HTCAPTION = 2
HTMAXBUTTON = 9


def native_windows_qpa(window) -> bool:
    """True only for a visible real Windows QPA top-level (not offscreen)."""
    if sys.platform != "win32" or window is None:
        return False
    try:
        from PySide6.QtGui import QGuiApplication
        return QGuiApplication.platformName() == "windows" and bool(window.isVisible())
    except Exception:
        return False


def enable_native_snap_frame(window) -> dict:
    """Best-effort, idempotent: add the native styles required for Aero Snap.

    Qt clears WS_THICKFRAME/WS_MAXIMIZEBOX for FramelessWindowHint.  Adding only
    these two bits keeps WS_POPUP, WA_TranslucentBackground and the exact HWND
    rectangle/DWM extended bounds (no native title bar is drawn), while Windows
    again treats the HWND as a normal movable, maximizable, snappable window.
    Never raises; returns diagnostics suitable for tests/diagnostics.
    """
    info = {"applied": False, "changed": False, "style_before": None,
            "style_after": None, "error": None}
    if not native_windows_qpa(window):
        return info
    try:
        from ctypes import wintypes
        hwnd = int(window.winId())
        if not hwnd:
            return info
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_style = user32.GetWindowLongPtrW
        get_style.argtypes = [wintypes.HWND, ctypes.c_int]
        get_style.restype = ctypes.c_ssize_t
        set_style = user32.SetWindowLongPtrW
        set_style.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_style.restype = ctypes.c_ssize_t
        set_pos = user32.SetWindowPos
        set_pos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
        set_pos.restype = wintypes.BOOL
        before = int(get_style(hwnd, GWL_STYLE)) & 0xFFFFFFFFFFFFFFFF
        wanted = before | WS_THICKFRAME | WS_MAXIMIZEBOX
        info["style_before"] = hex(before)
        info["applied"] = True
        if wanted != before:
            ctypes.set_last_error(0)
            previous = int(set_style(hwnd, GWL_STYLE, wanted)) & 0xFFFFFFFFFFFFFFFF
            err = ctypes.get_last_error()
            after = int(get_style(hwnd, GWL_STYLE)) & 0xFFFFFFFFFFFFFFFF
            info["style_after"] = hex(after)
            if (after & (WS_THICKFRAME | WS_MAXIMIZEBOX)) != (WS_THICKFRAME | WS_MAXIMIZEBOX):
                info["error"] = "SetWindowLongPtrW style did not stick (previous=%s gle=%s)" % (hex(previous), err)
                info["applied"] = False
                return info
            info["changed"] = True
            set_pos(hwnd, None, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        else:
            info["style_after"] = hex(before)
        return info
    except Exception as exc:  # noqa: BLE001 - cosmetic native enhancement must not break shell
        info["error"] = type(exc).__name__
        info["applied"] = False
        return info


__all__ = [
    "GWL_STYLE", "WS_THICKFRAME", "WS_MAXIMIZEBOX", "WM_NCHITTEST",
    "WM_NCLBUTTONDOWN", "WM_NCLBUTTONUP", "WM_NCLBUTTONDBLCLK", "HTCAPTION",
    "HTMAXBUTTON", "native_windows_qpa", "enable_native_snap_frame",
]
