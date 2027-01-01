"""Windows native frame helpers for the frameless CSP shell.

The visible CSP window stays a Qt frameless translucent rounded window.  On
real Windows we additionally opt the top-level HWND into the native caption
contract: WS_THICKFRAME + WS_MAXIMIZEBOX + WS_MINIMIZEBOX are present,
draggable Qt regions are reported as HTCAPTION/HTMAXBUTTON from WM_NCHITTEST,
and Windows itself then owns caption moves/snapping (including the top Snap
layouts bar).  No synthetic overlay or synthetic mouse movement is generated
here.

WS_MINIMIZEBOX is required by the Windows taskbar contract, not just by the
native title bar: Explorer only sends WM_SYSCOMMAND/SC_MINIMIZE when the
button of an already-active application is clicked if the target HWND advertises
a minimize box.  Qt clears that bit for FramelessWindowHint; the taskbar can
still restore a minimized window without it, which hides the asymmetry.  None
of these style bits paint native chrome (there is no WS_CAPTION/WS_SYSMENU).
"""
from __future__ import annotations

import ctypes
import sys

GWL_STYLE = -16
WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000
WS_MINIMIZEBOX = 0x00020000
# Exactly the three non-client bits the frameless Qt shell needs: resizable +
# native Snap (already since v1.5.0), plus the taskbar's minimize capability.
NATIVE_FRAME_STYLE_BITS = WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX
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


def native_frame_style(style: int) -> int:
    """Return the GWL_STYLE value with the three required native bits set.

    Pure helper so the exact bit contract is locked by offscreen tests even
    where no real HWND exists.  Unknown/other style bits are preserved.
    """
    return (int(style) | NATIVE_FRAME_STYLE_BITS) & 0xFFFFFFFF


def enable_native_snap_frame(window) -> dict:
    """Best-effort, idempotent: add the native styles required for Snap/taskbar.

    Qt clears WS_THICKFRAME/WS_MAXIMIZEBOX/WS_MINIMIZEBOX for FramelessWindowHint.
    Adding only these three bits keeps WS_POPUP, WA_TranslucentBackground and the
    exact HWND rectangle/DWM extended bounds (no native title bar is drawn),
    while Windows again treats the HWND as a normal movable, snappable window
    and Explorer's taskbar button gives the standard active-click minimize /
    next-click restore toggle.  Never raises; returns diagnostics suitable for
    tests/diagnostics.
    """
    info = {"applied": False, "changed": False, "required_bits": hex(NATIVE_FRAME_STYLE_BITS),
            "style_before": None, "style_after": None, "error": None}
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
        wanted = native_frame_style(before)
        info["style_before"] = hex(before)
        info["applied"] = True
        if wanted != before:
            ctypes.set_last_error(0)
            previous = int(set_style(hwnd, GWL_STYLE, wanted)) & 0xFFFFFFFFFFFFFFFF
            err = ctypes.get_last_error()
            after = int(get_style(hwnd, GWL_STYLE)) & 0xFFFFFFFFFFFFFFFF
            info["style_after"] = hex(after)
            if (after & NATIVE_FRAME_STYLE_BITS) != NATIVE_FRAME_STYLE_BITS:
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
    "GWL_STYLE", "WS_THICKFRAME", "WS_MAXIMIZEBOX", "WS_MINIMIZEBOX",
    "NATIVE_FRAME_STYLE_BITS", "WM_NCHITTEST",
    "WM_NCLBUTTONDOWN", "WM_NCLBUTTONUP", "WM_NCLBUTTONDBLCLK", "HTCAPTION",
    "HTMAXBUTTON", "native_windows_qpa", "native_frame_style",
    "enable_native_snap_frame",
]
