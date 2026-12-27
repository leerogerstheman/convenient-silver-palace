"""Thin ctypes wrapper over the Win32 APIs we need (no pywin32 dependency).

All coordinates are *screen* pixels unless the function says "client".
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time
from dataclasses import dataclass

from . import stop as _stop

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# Explicit prototypes for the window-state calls: without them ctypes treats
# HWND as a signed 32-bit int and silently truncates handles on 64-bit Python.
user32.GetForegroundWindow.restype = wt.HWND
user32.GetForegroundWindow.argtypes = []
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.BringWindowToTop.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.AttachThreadInput.restype = wt.BOOL
user32.SetFocus.argtypes = [wt.HWND]
user32.SetFocus.restype = wt.HWND
user32.SetActiveWindow.argtypes = [wt.HWND]
user32.SetActiveWindow.restype = wt.HWND
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_void_p]
user32.keybd_event.restype = None
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wt.DWORD

# ---------------------------------------------------------------- DPI
try:
    user32.SetProcessDpiAwarenessContext
    _HAVE_CTX = True
except AttributeError:  # pragma: no cover
    _HAVE_CTX = False


def set_dpi_aware() -> None:
    """Make this process per-monitor DPI aware so window rects are physical px."""
    if _HAVE_CTX:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == -4
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        user32.SetProcessDPIAware()


# ---------------------------------------------------------------- structs
class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32.WindowFromPoint.argtypes = [POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, ctypes.c_uint]
user32.GetAncestor.restype = wt.HWND


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTunion)]


# ---------------------------------------------------------------- window
def enum_windows() -> list[tuple[int, str, str]]:
    """Return [(hwnd, title, class_name)] for visible top-level windows."""
    out: list[tuple[int, str, str]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def _cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                cbuf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cbuf, 256)
                out.append((hwnd, buf.value, cbuf.value))
        return True

    user32.EnumWindows(_cb, 0)
    return out


def find_window(title_sub: str = "", class_sub: str = "", exe: str = "") -> int:
    """Find first visible window whose title/class contains the substring."""
    if exe:
        import psutil
        pids = {p.pid for p in psutil.process_iter(["name"])
                if (p.info.get("name") or "").lower() == exe.lower()}
        if not pids:
            return 0
        for hwnd, title, cls in enum_windows():
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids and (not title_sub or title_sub.lower() in title.lower()):
                return hwnd
        return 0
    for hwnd, title, cls in enum_windows():
        if title_sub and title_sub.lower() not in title.lower():
            continue
        if class_sub and class_sub.lower() not in cls.lower():
            continue
        return hwnd
    return 0


def window_title(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_rect(hwnd: int) -> RECT:
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r


def client_rect(hwnd: int) -> tuple[int, int, int, int]:
    """(x, y, w, h) of the client area in screen coordinates."""
    r = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


def is_foreground(hwnd: int) -> bool:
    try:
        hwnd = int(hwnd or 0)
    except Exception:
        return False
    if not hwnd:
        return False
    return int(user32.GetForegroundWindow() or 0) == hwnd


def window_pid(hwnd: int) -> int:
    """Process id owning a top-level window (0 when unknown)."""
    try:
        hwnd = int(hwnd or 0)
        if not hwnd:
            return 0
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def window_root(hwnd: int) -> int:
    try:
        hwnd = int(hwnd or 0)
        if not hwnd:
            return 0
        return int(user32.GetAncestor(hwnd, 2) or 0)  # GA_ROOT
    except Exception:
        return 0


def _alt_tap() -> None:
    """A lone ALT tap is the traditional foreground-lock unlock hint."""
    try:
        user32.keybd_event(0x12, 0, 0, None)
        time.sleep(0.01)
        user32.keybd_event(0x12, 0, 2, None)
    except Exception:
        pass


def set_foreground(hwnd: int, settle: float = 0.25, attempts: int = 3) -> bool:
    """Bring *hwnd* to the foreground; verify with GetForegroundWindow.

    SetForegroundWindow is subject to the Windows foreground lock and may
    return before another window (a launcher monitor, tray helper or overlay)
    has finished its own activation.  The old single-shot version tapped ALT
    and gave up if one check 250 ms later still saw the other window.  Here we
    briefly retry, attaching our input queue to both the foreground and target
    threads while activating.  We never pretend success: the return value is
    always the observed foreground state.
    """
    try:
        hwnd = int(hwnd or 0)
    except Exception:
        return False
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            time.sleep(0.2)
        if not user32.IsWindowVisible(hwnd):
            # A hidden/tray window cannot be activated meaningfully; do not
            # force-show unrelated windows behind the user's back.
            return False
    except Exception:
        pass
    if is_foreground(hwnd):
        return True
    attempts = max(1, int(attempts))
    pause = max(0.08, float(settle) / attempts)
    cur_tid = int(kernel32.GetCurrentThreadId())
    for attempt in range(attempts):
        fg = int(user32.GetForegroundWindow() or 0)
        tids = []
        for h in (fg, hwnd):
            if not h:
                continue
            tid = int(user32.GetWindowThreadProcessId(h, None) or 0)
            if tid and tid != cur_tid and tid not in tids:
                tids.append(tid)
        attached = []
        try:
            for tid in tids:
                if user32.AttachThreadInput(cur_tid, tid, True):
                    attached.append(tid)
            user32.ShowWindow(hwnd, 5)  # SW_SHOW; harmless when already shown
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            try:
                user32.SetActiveWindow(hwnd)
                user32.SetFocus(hwnd)
            except Exception:
                pass
        finally:
            for tid in reversed(attached):
                user32.AttachThreadInput(cur_tid, tid, False)
        if is_foreground(hwnd):
            return True
        if attempt + 1 < attempts:
            _alt_tap()
            time.sleep(pause)
    return is_foreground(hwnd)


def window_style(hwnd: int) -> int:
    return user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF


def is_borderless(hwnd: int) -> bool:
    style = window_style(hwnd)
    return not (style & 0x00C00000)  # WS_CAPTION


# ---------------------------------------------------------------- capture
def capture(x: int, y: int, w: int, h: int):
    """Grab a screen region as BGR numpy array (H, W, 3)."""
    import numpy as np
    hdc_screen = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    bmp = gdi32.CreateCompatibleBitmap(hdc_screen, w, h)
    gdi32.SelectObject(hdc_mem, bmp)
    SRCCOPY = 0x00CC0020
    CAPTUREBLT = 0x40000000
    ok = gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, x, y, SRCCOPY | CAPTUREBLT)
    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h  # top-down
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    bi.bmiHeader.biCompression = 0
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(0, hdc_screen)
    if not ok:
        raise OSError("BitBlt failed")
    arr = np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)
    return arr[:, :, :3].copy()


# ---------------------------------------------------------------- input
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


def virtual_screen() -> tuple[int, int, int, int]:
    return (user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))


def _gate_input() -> None:
    """停止请求生效后禁止“新”输入；key_up/mouse_up 不拦，留给清理逻辑松键。"""
    if _stop.is_set():
        raise _stop.StopRequested(_stop.reason())


def _send_inputs(inputs) -> None:
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    if sent != n:
        raise OSError(f"SendInput sent {sent}/{n} err={ctypes.get_last_error()}")


def _abs_norm(x: int, y: int) -> tuple[int, int]:
    vx, vy, vw, vh = virtual_screen()
    nx = int(round((x - vx) * 65535 / max(1, vw - 1)))
    ny = int(round((y - vy) * 65535 / max(1, vh - 1)))
    return nx, ny


def move_mouse(x: int, y: int) -> None:
    _gate_input()
    nx, ny = _abs_norm(x, y)
    inp = INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(
        nx, ny, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, 0, None)))
    _send_inputs([inp])


def move_rel(dx: int, dy: int) -> None:
    """Relative mouse move (raw input style; used for camera control)."""
    _gate_input()
    inp = INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(int(dx), int(dy), 0, MOUSEEVENTF_MOVE, 0, None)))
    _send_inputs([inp])


def _mouse_button(down_flag: int, up_flag: int) -> None:
    _send_inputs([INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(0, 0, 0, down_flag, 0, None)))])
    time.sleep(0.03)
    _send_inputs([INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(0, 0, 0, up_flag, 0, None)))])


def click(x: int, y: int, button: str = "left", delay: float = 0.06) -> None:
    _gate_input()
    move_mouse(x, y)
    time.sleep(delay)
    if button == "left":
        _mouse_button(MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP)
    elif button == "right":
        _mouse_button(MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)
    elif button == "middle":
        _mouse_button(MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP)
    else:
        raise ValueError(button)


def mouse_down(button: str = "left") -> None:
    _gate_input()
    flag = {"left": MOUSEEVENTF_LEFTDOWN, "right": MOUSEEVENTF_RIGHTDOWN,
            "middle": MOUSEEVENTF_MIDDLEDOWN}[button]
    _send_inputs([INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(0, 0, 0, flag, 0, None)))])


def mouse_up(button: str = "left") -> None:
    flag = {"left": MOUSEEVENTF_LEFTUP, "right": MOUSEEVENTF_RIGHTUP,
            "middle": MOUSEEVENTF_MIDDLEUP}[button]
    _send_inputs([INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(0, 0, 0, flag, 0, None)))])


def drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.4, steps: int = 20) -> None:
    _gate_input()
    move_mouse(x1, y1)
    time.sleep(0.08)
    mouse_down()
    try:
        time.sleep(0.08)
        for i in range(1, steps + 1):
            t = i / steps
            move_mouse(int(x1 + (x2 - x1) * t), int(y1 + (y2 - y1) * t))
            time.sleep(duration / steps)
        time.sleep(0.08)
    finally:
        mouse_up()


def scroll(x: int, y: int, notches: int) -> None:
    _gate_input()
    move_mouse(x, y)
    time.sleep(0.05)
    data = ctypes.c_ulong(notches * 120).value & 0xFFFFFFFF
    _send_inputs([INPUT(type=0, u=_INPUTunion(mi=MOUSEINPUT(0, 0, data, MOUSEEVENTF_WHEEL, 0, None)))])


_VK = {
    "esc": 0x1B, "enter": 0x0D, "space": 0x20, "tab": 0x09, "backspace": 0x08,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "f1": 0x70, "f2": 0x71, "f3": 0x72,
    "f4": 0x73, "f5": 0x74, "f11": 0x7A, "f12": 0x7B, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28, "home": 0x24, "end": 0x23, "delete": 0x2E,
    "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C, "capslock": 0x14, "numlock": 0x90,
}


# extended keys (arrows, ins/del/home/end/pgup/pgdn, right ctrl/alt, numlock, divide)
_VK_EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E,
                0x2F, 0x5B, 0x5C, 0x5D, 0x90, 0xA3, 0xA5}
KEYEVENTF_EXTENDEDKEY = 0x0001


def _kb_input(key: str, up: bool = False) -> "INPUT":
    """Keyboard INPUT with a proper scancode (raw-input games ignore wScan=0).

    Unreal Engine titles in particular read the scancode, so fill both
    wVk and wScan (MapVirtualKey) like a real keyboard would.
    """
    vk = _VK.get(key.lower(), ord(key.upper()) if len(key) == 1 else 0)
    if not vk:
        raise ValueError(key)
    scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in _VK_EXTENDED else 0)
    return INPUT(type=1, u=_INPUTunion(ki=KEYBDINPUT(vk, scan, flags, 0, None)))


def key_down(key: str) -> None:
    _gate_input()
    _send_inputs([_kb_input(key, up=False)])


def key_up(key: str) -> None:
    _send_inputs([_kb_input(key, up=True)])


def press(key: str, delay: float = 0.05) -> None:
    key_down(key)
    time.sleep(delay)
    key_up(key)


def type_text(text: str) -> None:
    _gate_input()
    for ch in text:
        code = ord(ch)
        _send_inputs([INPUT(type=1, u=_INPUTunion(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, None)))])
        _send_inputs([INPUT(type=1, u=_INPUTunion(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)))])
        time.sleep(0.01)


@dataclass
class CursorPos:
    x: int
    y: int


def cursor_pos() -> CursorPos:
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return CursorPos(pt.x, pt.y)
