#!/usr/bin/env python3
"""Packaged-exe acceptance for Convenient Silver Palace (CSP) -- non-intrusive edition.

This tool tests the *built one-folder artifact*, never an in-process/offscreen Qt
window. Every runtime scenario copies the bundle into an isolated staging
directory below --evidence-dir and starts the copied exe on a brand-new,
never-activated WinSta0 desktop of its own (CreateDesktopW + CreateProcessW
lpDesktop). No window of the test app is ever created on the user's desktop;
the user's foreground window, cursor and top-level z-order are only *sampled*
read-only by a monitor thread for the whole run. There is no fallback to the
user's desktop if the isolated desktop cannot be created: the stage fails.

Interaction and capture are deliberately non-intrusive:
* controls are activated only through their own UI Automation patterns
  (Invoke / Toggle / SelectionItem / LegacyIAccessible DoDefaultAction); no
  pointer, keyboard, focus or window-position call is made by this tool;
* pixels come from PrintWindow(PW_RENDERFULLCONTENT=2) into a 32-bit DIB, never
  from the screen. PrintWindow(0) returns an all-black frame for this Qt/
  WebEngine build and is not used. A blank black frame from the full-content
  channel is reported as "app_not_repainted_blank" (the API was already proven
  to work by non-blank frames), an API/GDI failure as "capture_failed";
* F8 is sent only as window-directed PostMessage(WM_KEYDOWN/WM_KEYUP, VK_F8)
  to our own isolated-desktop top-level window. It exercises the app's
  in-window F8 key path (the fallback the app advertises when the global
  RegisterHotKey is unavailable). No system keyboard or mouse input exists in
  this tool. Global-hotkey delivery is therefore not exercised; see docs.

What it does
------------
* static : full SHA-256 inventory, web whitelist, forbidden personal/research
           data, QtWebEngine payload, PE RT_MANIFEST requestedExecutionLevel.
* native : unset SP_WEB_UI; real exe launch on the isolated desktop; UIA tree +
           no QtWebEngineProcess child / no HTML Document / native widgets +
           PrintWindow luminance.
* web    : SP_WEB_UI=all; real exe launch; UIA Invoke on the native shell's six
           nav controls; verify rendered HTML Document/title/markers; toggle
           白天/黑夜 in the packaged WebEngine UI via UIA Invoke and verify
           persisted isolated config + screenshot luminance; window-directed
           F8 (stop only) and its idle-stop log receipt.
           Also proves the live process is the staged copy: psutil reports the
           executable path inside _staging, its SHA-256 equals the source exe,
           mapped modules include the staged Qt6WebEngineCore.dll and the
           renderer child exe is the staged QtWebEngineProcess.exe. No remote
           debugging flag/port is used; those environment keys are stripped.
* game   : read-only process/window inventory for the real game client. It
           never launches, focuses or inputs to the real game. If the client
           is absent the real-game connected path stays UNVERIFIED.
* soak   : long-running packaged SP_WEB_UI=all session; alternates six pages and
           dark/light every cycle, records liveness, RSS/handles/threads,
           child processes, screenshots, page load times, warnings/errors and
           per-hour slopes/bucket means for resource samples.
           A visit is accepted only after two consecutive complete UIA
           snapshots AND a post-screenshot check of the expected page markers
           (plus live warning/error counters on the logs page); stale/transient
           captures are retried (up to 15 attempts) and recorded in per-visit
           ``attempts`` with captureStatus ok / app_not_repainted / capture_failed.
           PrintWindow frames never depend on which window is in front.
           Known warnings are separated: the documented err=1409 global-F8
           contention warning when another CSP already owns the hotkey, and the
           idle-stop warning "当前没有运行中的任务" produced by our own
           window-directed F8. Anything else counts as unexpected.

F5/F6 are deliberately NOT sent: they are task commands (F5 starts daily and
requests UAC elevation at ordinary integrity; F6 starts dry-run work), not page
switches. F8 is a safe stop/idle command. JS console output is not exposed by
this windowed production build; outcome is judged from rendered UIA content,
screenshots, app log counters and absence of fallback warnings.

Requires the project's venv (pywinauto, psutil, Pillow, pywin32, pefile).
Exit codes: 0 PASS, 2 FAIL, 3 BLOCKED (e.g. admin manifest from non-elevated).
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
from collections import Counter
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants / small helpers
# ---------------------------------------------------------------------------
EXE_NAME = "ConvenientSilverPalace.exe"
INTERNAL = "_internal"
WEB_WHITELIST = {
    "backdrop.css", "backdrop.js", "csp_theme.css", "csp_theme.js",
    "csp_theme_light_daily.css", "csp_theme_light_gacha.css",
    "csp_theme_light_independent.css", "csp_theme_light_logs.css",
    "csp_theme_light_overview.css", "csp_theme_light_settings.css",
    "csp_bridge.js", "daily.css", "daily.html", "daily.js", "daily_bridge.js",
    "gacha.css", "gacha.html", "gacha.js", "independent.css",
    "independent.html", "independent.js", "independent_bridge.js",
    "logs.css", "logs.html", "logs.js", "overview.css", "overview.html",
    "overview.js", "overview_bridge.js", "qwebchannel.js", "settings.css",
    "settings.html", "settings.js", "settings_bridge.js",
}
REQUIRED_ENGINE_FILES = [
    r"PySide6\QtWebEngineProcess.exe",
    r"PySide6\Qt6WebEngineCore.dll",
    r"PySide6\Qt6WebEngineWidgets.dll",
    r"PySide6\Qt6WebChannel.dll",
    r"PySide6\resources\icudtl.dat",
    r"PySide6\resources\qtwebengine_resources.pak",
    r"PySide6\resources\v8_context_snapshot.bin",
]
ALLOWED_WEBENGINE_LOCALES = {"en-US.pak", "en-GB.pak", "zh-CN.pak"}
SUSPICIOUS_BASENAMES = {
    "config.json", "config.json.tmp", "gacha_history.json",
    "gacha_history.json.tmp", "exe_selftest.txt", "probe.flag",
    "elev_job.txt",
}
SUSPICIOUS_DIRS = {"logs", "shots", "_research", "research", "evidence"}
GAME_EXE = "SilverPalaceClient-Win64-Shipping.exe"
GAME_TITLE = "SilverPalace"
APP_TITLE = "Convenient Silver Palace · 每日助手"

# ---------------------------------------------------------------------------
# Win32 bindings used by the non-intrusive harness (isolated desktop, pixels,
# window-directed messages, read-only desktop monitor)
# ---------------------------------------------------------------------------
ISOLATED_DESKTOP_ACCESS = 0x000F01FF
CREATE_UNICODE_ENVIRONMENT = 0x00000400
# Numeric Win32 STARTUPINFO flags / show-command values are used for the
# isolated desktop's first window display; no window-state API is invoked.
_STARTF_USEWINDOWFLAGS = 0x0001
STARTF_USESTDHANDLES = 0x0100
_ISOLATED_SHOW_CMD = 4
PW_RENDERFULLCONTENT = 2
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_F8 = 0x77
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
DWMWA_CLOAKED = 14

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
_dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("showCmd", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


_user32.CreateDesktopW.restype = wintypes.HANDLE
_user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
_user32.CloseDesktop.argtypes = [wintypes.HANDLE]
_user32.CloseDesktop.restype = wintypes.BOOL
_user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.LPARAM]
_user32.EnumDesktopWindows.restype = wintypes.BOOL
_user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
_user32.EnumWindows.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
for _fn in ("IsWindow", "IsWindowVisible", "IsIconic"):
    getattr(_user32, _fn).argtypes = [wintypes.HWND]
    getattr(_user32, _fn).restype = wintypes.BOOL
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.GetCursorPos.restype = wintypes.BOOL
_user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostMessageW.restype = wintypes.BOOL
_user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
_user32.MapVirtualKeyW.restype = wintypes.UINT
_user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
_user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
_user32.GetWindowDC.argtypes = [wintypes.HWND]
_user32.GetWindowDC.restype = wintypes.HDC
_user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
_user32.ReleaseDC.restype = ctypes.c_int
_user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
_user32.PrintWindow.restype = wintypes.BOOL
_gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
_gdi32.CreateCompatibleDC.restype = wintypes.HDC
_gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
_gdi32.CreateCompatibleBitmap.restype = wintypes.HANDLE
_gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HANDLE]
_gdi32.SelectObject.restype = wintypes.HANDLE
_gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HANDLE, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
_gdi32.GetDIBits.restype = ctypes.c_int
_gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
_gdi32.DeleteObject.restype = wintypes.BOOL
_gdi32.DeleteDC.argtypes = [wintypes.HDC]
_gdi32.DeleteDC.restype = wintypes.BOOL
_dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
_kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL,
                                    wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
_kernel32.CreateProcessW.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
_kernel32.GetExitCodeProcess.restype = wintypes.BOOL


def window_text(hwnd: int, n: int = 512) -> str:
    buf = ctypes.create_unicode_buffer(n)
    _user32.GetWindowTextW(hwnd, buf, n)
    return buf.value


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def pid_of_window(hwnd: int) -> int:
    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def window_rect(hwnd: int):
    r = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return [int(r.left), int(r.top), int(r.right), int(r.bottom)]


def dwm_cloaked(hwnd: int) -> int:
    v = wintypes.DWORD(0)
    try:
        hr = _dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
        if hr == 0:
            return int(v.value)
    except Exception:
        pass
    return 0


def is_topmost_window(hwnd: int) -> bool:
    try:
        return bool(_user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
    except Exception:
        return False


def enum_desktop_windows(hdesk, visible_only: bool = True) -> list[dict]:
    """Enumerate top-level windows of a desktop handle (or of the caller's desktop if None).

    Read-only. EnumDesktopWindows does not activate a desktop or a window.
    """
    out: list[dict] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        try:
            if visible_only and not _user32.IsWindowVisible(hwnd):
                return True
            pid = pid_of_window(hwnd)
            rect = window_rect(hwnd) or [0, 0, 0, 0]
            out.append({"hwnd": int(hwnd), "pid": pid, "title": window_text(hwnd), "class": window_class(hwnd),
                        "rect": rect, "width": rect[2] - rect[0], "height": rect[3] - rect[1],
                        "visible": bool(_user32.IsWindowVisible(hwnd)), "iconic": bool(_user32.IsIconic(hwnd)),
                        "topmost": is_topmost_window(hwnd), "cloaked": dwm_cloaked(hwnd)})
        except Exception:
            pass
        return True

    if hdesk is not None:
        _user32.EnumDesktopWindows(hdesk, ctypes.cast(_cb, ctypes.c_void_p), 0)
    else:
        _user32.EnumWindows(ctypes.cast(_cb, ctypes.c_void_p), 0)
    return out


def read_foreground_window() -> dict:
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return {"hwnd": None, "pid": None, "title": ""}
    return {"hwnd": int(hwnd), "pid": pid_of_window(hwnd), "title": window_text(hwnd)[:160]}


def read_cursor_pos() -> list[int] | None:
    pt = wintypes.POINT()
    if not _user32.GetCursorPos(ctypes.byref(pt)):
        return None
    return [int(pt.x), int(pt.y)]


class DesktopSafetyMonitor:
    """Read-only sampler of the *user's* desktop, running beside the isolated test desktop.

    It samples GetForegroundWindow, GetCursorPos and the top-level z-order. It never
    sends input, never activates anything and never touches another process.
    """

    def __init__(self, ev_dir: Path, interval: float = 0.2):
        self.out_dir = ev_dir / "safety"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.interval = max(0.05, float(interval))
        self.tracked_roots: set[int] = set()
        self.controller_pid = os.getpid()
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._samples: list[dict] = []
        self._fh = None
        self.started_at = None
        self._t0 = None
        self.baseline = None
        self.baseline_key = None
        self.baseline_error = None
        self._initial_zorder: list[int] | None = None
        self._last_zorder: list[int] | None = None
        self.foreground_changes: list[dict] = []
        self.zorder_changes: list[dict] = []
        self.cursor_positions: list[dict] = []
        self.own_foreground_samples: list[dict] = []
        self.own_window_samples: list[dict] = []
        self.own_topmost_samples: list[dict] = []
        self._own_foreground_total = 0
        self._own_window_total = 0
        self._own_topmost_total = 0
        self.tracked_snapshots: list[dict] = []

    def track_pid(self, pid: int) -> None:
        with self._lock:
            self.tracked_roots.add(int(pid))

    def owned_pids(self) -> set[int]:
        import psutil
        with self._lock:
            roots = set(self.tracked_roots)
        owned = {self.controller_pid} | roots
        for pid in list(roots):
            if pid == self.controller_pid:
                continue
            try:
                p = psutil.Process(pid)
                for c in p.children(recursive=True):
                    owned.add(c.pid)
            except Exception:
                pass
        return owned

    @staticmethod
    def _zorder_key(windows: list[dict]) -> list[int]:
        return [w["hwnd"] for w in windows if w.get("visible") and not w.get("cloaked")][:12]

    def take_baseline(self) -> dict:
        fg = read_foreground_window()
        cursor = read_cursor_pos()
        zorder = enum_desktop_windows(None, visible_only=True)
        owned = self.owned_pids()
        snap = {"at": now_iso(), "controllerPid": self.controller_pid, "foreground": fg, "cursor": cursor,
                "zorderTop": zorder[:12], "trackedRootPids": sorted(self.tracked_roots),
                "foregroundIsHarnessProcess": bool(fg.get("pid") in owned)}
        self.baseline = snap
        self.baseline_key = fg.get("hwnd")
        self._initial_zorder = self._zorder_key(zorder)
        self._last_zorder = list(self._initial_zorder)
        if not fg.get("hwnd"):
            self.baseline_error = "no foreground window on the user's desktop (locked/secure desktop?)"
        elif fg.get("pid") in owned:
            self.baseline_error = f"user-desktop foreground already belongs to a harness-owned process: {fg}"
        write_json(self.out_dir / "desktop_baseline.json", snap)
        return snap

    def start(self) -> bool:
        self.take_baseline()
        self.started_at = now_iso()
        self._t0 = time.monotonic()
        self._fh = open(self.out_dir / "desktop_monitor.jsonl", "w", encoding="utf-8")
        self._thread = threading.Thread(target=self._run, name="csp-desktop-safety-monitor", daemon=True)
        self._thread.start()
        return self.baseline_error is None

    def _run(self) -> None:
        import psutil
        while not self._stop.is_set():
            try:
                owned = self.owned_pids()
                fg = read_foreground_window()
                cursor = read_cursor_pos()
                wins = enum_desktop_windows(None, visible_only=True)
                own_wins = [w for w in wins if w.get("pid") in owned]
                for w in own_wins:
                    w["process"] = self._proc_name(w["pid"], psutil)
                fg = dict(fg, process=self._proc_name(fg["pid"], psutil) if fg.get("pid") else None)
                elapsed = round(time.monotonic() - self._t0, 3)
                top = [{k: w.get(k) for k in ("hwnd", "pid", "process", "title", "class", "topmost", "cloaked", "visible")} for w in wins[:12]]
                sample = {"wall": now_iso(), "elapsedSeconds": elapsed, "foreground": fg, "cursor": cursor,
                          "zorderTop": top, "ownedPids": sorted(owned),
                          "ownWindowsOnUserDesktop": [{k: w.get(k) for k in ("hwnd", "pid", "process", "title", "class", "topmost", "cloaked")} for w in own_wins]}
                with self._lock:
                    self._samples.append(sample)
                self._fh.write(json.dumps(sample, ensure_ascii=False) + "\n")
                self._fh.flush()
                # ---- classify (events are capped, full stream remains in jsonl)
                if fg.get("pid") in owned:
                    self._own_foreground_total += 1
                    if len(self.own_foreground_samples) < 50:
                        self.own_foreground_samples.append({"elapsedSeconds": elapsed, "foreground": fg})
                if own_wins:
                    self._own_window_total += 1
                    if len(self.own_window_samples) < 50:
                        self.own_window_samples.append({"elapsedSeconds": elapsed, "windows": [{k: w.get(k) for k in ("hwnd", "pid", "process", "title", "class", "topmost")} for w in own_wins]})
                    if any(w.get("topmost") for w in own_wins):
                        self._own_topmost_total += 1
                        if len(self.own_topmost_samples) < 50:
                            self.own_topmost_samples.append({"elapsedSeconds": elapsed, "windows": [{k: w.get(k) for k in ("hwnd", "pid", "process", "title", "topmost")} for w in own_wins]})
                if fg.get("hwnd") != self.baseline_key and len(self.foreground_changes) < 200:
                    self.foreground_changes.append({"elapsedSeconds": elapsed, "from": self.baseline_key, "to": fg,
                                                    "returnedToBaseline": False, "toOwnedProcess": fg.get("pid") in owned})
                elif fg.get("hwnd") == self.baseline_key and self.foreground_changes and not self.foreground_changes[-1].get("returnedToBaseline"):
                    self.foreground_changes[-1]["returnedToBaseline"] = True
                    self.foreground_changes[-1]["returnedAtSeconds"] = elapsed
                zkey = self._zorder_key(wins)
                if self._last_zorder is not None and zkey != self._last_zorder and len(self.zorder_changes) < 200:
                    self.zorder_changes.append({"elapsedSeconds": elapsed, "before": self._last_zorder, "after": zkey})
                self._last_zorder = zkey
                if cursor is not None and (not self.cursor_positions or self.cursor_positions[-1]["position"] != cursor):
                    if len(self.cursor_positions) < 200:
                        self.cursor_positions.append({"elapsedSeconds": elapsed, "position": cursor})
            except Exception as exc:  # monitor must never crash the acceptance run
                try:
                    with self._lock:
                        self._samples.append({"wall": now_iso(), "monitorError": repr(exc)})
                except Exception:
                    pass
            self._stop.wait(self.interval)

    @staticmethod
    def _proc_name(pid, psutil_mod) -> str | None:
        if not pid:
            return None
        try:
            return psutil_mod.Process(pid).name()
        except Exception:
            return None

    def finish(self) -> dict:
        """Stop the sampler, write safety_summary.json and return the summary."""
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=5)
            self._thread = None
        try:
            if self._fh is not None:
                self._fh.close()
                self._fh = None
        except Exception:
            pass
        with self._lock:
            samples = list(self._samples)
        valid = [s for s in samples if "foreground" in s]
        first = valid[0] if valid else None
        last = valid[-1] if valid else None
        cursor_set = []
        for s in valid:
            if s.get("cursor") is not None and (not cursor_set or cursor_set[-1] != s["cursor"]):
                cursor_set.append(s["cursor"])
        summary = {
            "schema": 1, "at": now_iso(), "monitorIntervalSeconds": self.interval,
            "startedAt": self.started_at, "durationSeconds": round(time.monotonic() - self._t0, 3) if self._t0 else None,
            "controllerPid": self.controller_pid, "trackedRootPids": sorted(self.tracked_roots),
            "baseline": self.baseline, "baselineError": self.baseline_error,
            "baselineForegroundIsExternal": self.baseline_error is None,
            "sampleCount": len(valid), "monitorErrors": sum(1 for s in samples if "monitorError" in s),
            "baselineForegroundHwnd": self.baseline_key,
            "foregroundStable": self.baseline_error is None and len(self.foreground_changes) == 0 and len(valid) > 0,
            "foregroundChanges": self.foreground_changes[:50],
            "foregroundEverOwnedByHarnessSamples": self._own_foreground_total,
            "foregroundOwnedByHarnessSamples": self.own_foreground_samples[:20],
            "ownWindowsOnUserDesktopSamples": self._own_window_total,
            "ownWindowsOnUserDesktopSeen": self.own_window_samples[:20],
            "ownTopmostWindowSamples": self._own_topmost_total,
            "ownTopmostWindowSeen": self.own_topmost_samples[:10],
            "noOwnWindowOnUserDesktop": self._own_window_total == 0 and self._own_topmost_total == 0,
            "foregroundNeverHarnessOrApp": self._own_foreground_total == 0,
            "cursorStable": len(cursor_set) == 1 and first is not None,
            "cursorPositions": cursor_set[:20],
            "cursorChanges": self.cursor_positions[:50],
            "zorderStable": len(self.zorder_changes) == 0,
            "zorderTopWindowCount": len(self._initial_zorder or []),
            "zorderChangeEvents": self.zorder_changes[:30],
            "firstSample": first, "lastSample": last,
            "note": ("The monitor only reads GetForegroundWindow/GetCursorPos/EnumWindows. The test application runs on a "
                     "separate, never-activated desktop and therefore never appears in these samples."),
        }
        write_json(self.out_dir / "safety_summary.json", summary)
        return summary


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def append_jsonl(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
        fh.flush()


def is_elevated() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class Gate:
    def __init__(self):
        self.checks = []

    def check(self, name: str, ok: bool, detail="") -> bool:
        rec = {"name": name, "ok": bool(ok), "detail": str(detail)[:1500]}
        self.checks.append(rec)
        print(("PASS " if ok else "FAIL ") + name + ((" :: " + rec["detail"]) if detail else ""), flush=True)
        return bool(ok)

    @property
    def failed(self):
        return [c for c in self.checks if not c["ok"]]


def locate_app(app_dir: str) -> tuple[Path, Path]:
    p = Path(app_dir).expanduser().resolve()
    if p.is_file():
        p = p.parent
    exe = p / EXE_NAME
    if not exe.is_file():
        raise FileNotFoundError(f"{exe} not found (pass the one-folder directory or the exe)")
    return p, exe


# ---------------------------------------------------------------------------
# Static audit / PE manifest
# ---------------------------------------------------------------------------
def read_manifest(exe: Path) -> dict:
    import pefile
    pe = pefile.PE(str(exe), fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    raw = None
    for e in getattr(pe, "DIRECTORY_ENTRY_RESOURCE", []).entries:
        if getattr(e, "id", None) == 24:  # RT_MANIFEST
            for n in e.directory.entries:
                for l in n.directory.entries:
                    d = l.data.struct
                    data = pe.get_data(d.OffsetToData, d.Size)
                    raw = data.decode("utf-8", "replace").rstrip("\x00")
                    break
    info = {
        "resource_type": 24,
        "raw": raw,
        "requestedExecutionLevel": None,
        "uiAccess": None,
        "uac_marker_present": False,
        "subsystem": pe.OPTIONAL_HEADER.Subsystem,
        "dll_characteristics": hex(pe.OPTIONAL_HEADER.DllCharacteristics),
        "checksum": hex(pe.OPTIONAL_HEADER.CheckSum),
        "machine": hex(pe.FILE_HEADER.Machine),
        "timestamp": pe.FILE_HEADER.TimeDateStamp,
    }
    pe.close()
    if raw:
        m = re.search(r'<requestedExecutionLevel\s+level="([^"]+)"\s+uiAccess="([^"]+)"', raw)
        if m:
            info["requestedExecutionLevel"], info["uiAccess"] = m.group(1), m.group(2)
            info["uac_marker_present"] = True
    return info


def static_audit(app_dir: Path, exe: Path, ev_dir: Path, gate: Gate) -> dict:
    print(f"[static] hashing {app_dir} -> {ev_dir}", flush=True)
    out = ev_dir / "static"
    out.mkdir(parents=True, exist_ok=True)
    files = sorted([p for p in app_dir.rglob("*") if p.is_file()], key=lambda p: str(p).lower())
    total = 0
    counts = Counter()
    records = []
    inv_lines = []
    for p in files:
        rel = p.relative_to(app_dir).as_posix()
        sz = p.stat().st_size
        digest = sha256_file(p)
        total += sz
        counts[p.suffix.lower()] += 1
        records.append({"path": rel, "size": sz, "sha256": digest})
        inv_lines.append(json.dumps(records[-1], ensure_ascii=False))
    (out / "file_inventory.jsonl").write_text("\n".join(inv_lines) + "\n", encoding="utf-8")
    (out / "hashes.sha256").write_text("".join(f"{r['sha256']} *{r['path']}\n" for r in records), encoding="utf-8")
    bundle_digest = hashlib.sha256(("\n".join(f"{r['sha256']}  {r['path']}" for r in records)).encode()).hexdigest()
    # Package x-ray: the trimmed v1 candidate deliberately ships fewer, larger files
    # (~556) than the 3277-file clean baseline. A raw >1000 file floor is therefore
    # stale; completeness is instead proven against what was written to disk.
    inv_written = [json.loads(x) for x in (out / "file_inventory.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    hashes_written = [x for x in (out / "hashes.sha256").read_text(encoding="utf-8").splitlines() if x.strip()]
    unique_paths = {r["path"] for r in inv_written}
    sha_format_ok = all(isinstance(r.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) for r in inv_written)
    sha_entries_ok = all(line[:64] == r["sha256"] and line[64:66] == " *" and line[66:] == r["path"]
                         for line, r in zip(hashes_written, inv_written))
    digest_recomputed = hashlib.sha256(("\n".join(f"{r['sha256']}  {r['path']}" for r in inv_written)).encode()).hexdigest()
    inventory_proof = {
        "countMatchesFilesOnDisk": len(inv_written) == len(files) == len(records),
        "uniquePathsMatchRecordCount": len(unique_paths) == len(records),
        "hashesFileLineCountMatches": len(hashes_written) == len(records),
        "allSha256WellFormed": sha_format_ok,
        "hashesFileEntriesMatchInventory": sha_entries_ok,
        "inventoryDigestRecomputedMatches": digest_recomputed == bundle_digest,
        "minimumFilesRequired": 500,
        "totalBytes": total,
    }
    inventory_complete = bool(len(records) >= 500 and total > 0 and all(inventory_proof[k] for k in (
        "countMatchesFilesOnDisk", "uniquePathsMatchRecordCount", "hashesFileLineCountMatches", "allSha256WellFormed",
        "hashesFileEntriesMatchInventory", "inventoryDigestRecomputedMatches")))
    by_rel = {r["path"]: r for r in records}
    by_rel_lower = {r["path"].lower(): r for r in records}

    manifest = read_manifest(exe)
    if manifest["raw"]:
        (out / "embedded_manifest.xml").write_text(manifest["raw"], encoding="utf-8")

    # web whitelist ---------------------------------------------------------
    web_dir = app_dir / INTERNAL / "web"
    web_direct = sorted([p.name for p in web_dir.iterdir() if p.is_file()]) if web_dir.is_dir() else []
    web_nested = sorted([p.relative_to(web_dir).as_posix() for p in web_dir.rglob("*") if p.is_file() and p.parent != web_dir]) if web_dir.is_dir() else []
    web_missing = sorted(WEB_WHITELIST - set(web_direct))
    web_extra = sorted(set(web_direct) - WEB_WHITELIST)

    # engine payload --------------------------------------------------------
    engine = {}
    for rel in REQUIRED_ENGINE_FILES:
        key = (INTERNAL + "\\" + rel).replace("\\", "/").lower()
        rec = by_rel_lower.get(key)
        engine[rel.replace("\\", "/")] = {"present": rec is not None, "size": rec["size"] if rec else None}
    locs = sorted([r["path"] for r in records if "/qtwebengine_locales/" in r["path"].lower()])
    loc_names = sorted(Path(x).name for x in locs)
    debug_artifacts = sorted([r["path"] for r in records if r["path"].lower().endswith(".debug.pak")
                              or "qtwebengine_devtools_resources" in r["path"].lower()
                              or r["path"].lower().endswith("v8_context_snapshot.debug.bin")])

    # leak / personal data --------------------------------------------------
    forbidden = []
    for r in records:
        rel = r["path"]
        low = rel.lower()
        name = Path(rel).name.lower()
        parts = low.split("/")
        reason = None
        if name in SUSPICIOUS_BASENAMES:
            reason = "personal/config/runtime filename"
        elif name.endswith(".log"):
            reason = ".log file"
        elif any(part in SUSPICIOUS_DIRS for part in parts[1:]):
            reason = "runtime/research directory"
        elif any(part in {".git", "tools", "_dev"} for part in parts):
            reason = "development directory"
        if reason:
            forbidden.append({"path": rel, "reason": reason})
    exe_rec = by_rel[EXE_NAME]
    top_level = sorted([p.name for p in app_dir.iterdir()])
    internal_top = sorted([p.name for p in (app_dir / INTERNAL).iterdir()]) if (app_dir / INTERNAL).is_dir() else []

    # actual running context / UAC note ------------------------------------
    level = manifest["requestedExecutionLevel"]
    elevated = is_elevated()
    uac_note = None
    actual_uac = "not_applicable_asInvoker"
    if level == "requireAdministrator":
        if elevated:
            actual_uac = "eligible_elevated_session_runtime_not_part_of_static_audit"
            uac_note = "Current controller is elevated; audit alone did not launch the admin candidate."
        else:
            actual_uac = "NOT_TESTED__would_require_interactive_UAC_consent"
            uac_note = ("Current controller is medium integrity and UAC is enabled. Normal ShellExecute would raise a "
                        "secure-desktop consent prompt; no automatic consent/bypass was attempted.")
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System") as k:
            uac_policy = {}
            for name in ("EnableLUA", "ConsentPromptBehaviorAdmin", "PromptOnSecureDesktop", "FilterAdministratorToken"):
                try:
                    uac_policy[name] = winreg.QueryValueEx(k, name)[0]
                except FileNotFoundError:
                    uac_policy[name] = None
    except Exception as exc:
        uac_policy = {"error": repr(exc)}

    report = {
        "generatedAt": now_iso(),
        "appDir": str(app_dir),
        "exe": {"path": str(exe), "name": EXE_NAME, "size": exe_rec["size"], "sha256": exe_rec["sha256"]},
        "bundle": {"totalFiles": len(files), "totalBytes": total, "bundleDigest": bundle_digest,
                   "topLevel": top_level, "internalTop": internal_top, "extensions": dict(counts)},
        "inventory": {"records": "static/file_inventory.jsonl", "sha256sums": "static/hashes.sha256",
                      "proof": inventory_proof, "complete": inventory_complete},
        "web": {"dir": INTERNAL + "/web", "count": len(web_direct), "files": web_direct,
                "missing": web_missing, "extra": web_extra, "nested": web_nested},
        "engine": {"required": engine, "locales": locs, "localeNames": loc_names,
                   "allowedLocales": sorted(ALLOWED_WEBENGINE_LOCALES), "debugOrDevToolsArtifacts": debug_artifacts},
        "forbiddenFound": forbidden,
        "manifest": {k: v for k, v in manifest.items() if k != "raw"},
        "manifestRawFile": "static/embedded_manifest.xml" if manifest["raw"] else None,
        "hostContext": {"controllerElevated": elevated, "uacPolicy": uac_policy},
        "actualAdminRuntime": {"status": actual_uac, "note": uac_note, "byThisStaticAudit": False},
        "note": "Static audit reads the original app-dir only. Runtime stages launch a copy under _staging.",
    }
    write_json(out / "static_audit.json", report)

    gate.check("static.exe_and_internal_present", exe.is_file() and (app_dir / INTERNAL).is_dir())
    gate.check("static.inventory_sha256_complete", inventory_complete,
               f"{len(records)} files, {total} bytes, uniquePaths={len(unique_paths)}, digest={bundle_digest}, proof={inventory_proof}")
    gate.check("static.web_exact_34_whitelist", len(web_direct) == 34 and not web_missing and not web_extra and not web_nested,
               f"count={len(web_direct)} missing={web_missing} extra={web_extra} nested={web_nested}")
    missing_engine = [k for k, v in engine.items() if not v["present"]]
    gate.check("static.webengine_payload_present", not missing_engine, f"missing={missing_engine}")
    gate.check("static.qtwebengineprocess_present", engine.get("PySide6/QtWebEngineProcess.exe", {}).get("present", False))
    gate.check("static.locales_only_allowed", set(loc_names) == ALLOWED_WEBENGINE_LOCALES,
               f"actual={loc_names}")
    gate.check("static.no_debug_devtools_assets", not debug_artifacts, f"found={debug_artifacts}")
    gate.check("static.no_real_config_archive_logs_or_research", not forbidden,
               f"found={forbidden[:10]}")
    gate.check("static.no_runtime_logs_shots_dirs", not (app_dir / INTERNAL / "logs").exists() and not (app_dir / INTERNAL / "shots").exists(),
               "logs/shots dirs must not be shipped")
    gate.check("static.manifest_parsed_uac_marker", manifest["resource_type"] == 24 and manifest["uac_marker_present"],
               f"requestedExecutionLevel={manifest['requestedExecutionLevel']} uiAccess={manifest['uiAccess']}")
    return report


# ---------------------------------------------------------------------------
# Read-only real game inventory (never starts/focuses/inputs the game)
# ---------------------------------------------------------------------------
def game_readonly_probe(ev_dir: Path) -> dict:
    import psutil
    import win32gui
    import win32process
    out_dir = ev_dir / "game"
    out_dir.mkdir(parents=True, exist_ok=True)
    procs = []
    for p in psutil.process_iter(["pid", "name", "exe", "cmdline"]):
        try:
            info = p.info
            nm = (info.get("name") or "")
            if any(k in nm.lower() for k in ("silverpalace", "silver_palace", "genshin", "yuanshen", "starrail")):
                procs.append({"pid": info["pid"], "name": nm,
                              "exe": info.get("exe"), "cmdline": info.get("cmdline")})
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    wins = []
    def _cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            try:
                title = win32gui.GetWindowText(hwnd)
                cls = win32gui.GetClassName(hwnd)
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                wins.append({"hwnd": int(hwnd), "pid": pid, "title": title, "class": cls})
            except Exception:
                pass
        return True
    win32gui.EnumWindows(_cb, None)
    game_procs = [p for p in procs if (p.get("name") or "").lower() == GAME_EXE.lower()
                  or (p.get("exe") and Path(p["exe"]).name.lower() == GAME_EXE.lower())]
    game_wins = [w for w in wins if GAME_TITLE.lower() in (w["title"] or "").lower()]
    similar_wins = [w for w in wins if any(k in (w["title"] or "").lower() for k in ("silver palace", "silverpalace", "白銀", "白银"))]
    running = bool(game_procs or game_wins)
    report = {
        "generatedAt": now_iso(),
        "expectedGameExe": GAME_EXE,
        "expectedTitleSubstring": GAME_TITLE,
        "realGameRunningObserved": running,
        "matchingRealGameProcesses": game_procs,
        "matchingRealGameWindows": game_wins,
        "silverPalaceLikeProcesses": procs,
        "silverPalaceLikeVisibleWindows": similar_wins,
        "method": "psutil process names/exe and Win32 EnumWindows titles only; read-only; no attach/focus/input/screenshot of real game",
    }
    if not running:
        report["conclusion"] = ("Real game client is NOT running in this desktop session. No read-only connected-state "
                                "screenshot of the packaged app recognizing the live game was possible; that path remains UNVERIFIED.")
    else:
        report["conclusion"] = ("Real game client appears present. This probe itself only observed processes/windows; "
                                "it did not focus/input the game. Connected-state recognition was not inferred from presence alone.")
    write_json(out_dir / "readonly_probe.json", report)
    return report


# ---------------------------------------------------------------------------
# Runtime helpers: isolated copy, process tree, UIA, screenshots
# ---------------------------------------------------------------------------
def sanitized_env(mode: str) -> dict:
    env = os.environ.copy()
    for k in ("SP_WEB_UI", "CSP_WEB_UI", "SP_EXE_ADMIN", "SP_EXE_CONSOLE", "SP_GUI_TEST", "SP_NO_HOTKEY",
              "SP_EXE_DATAROOT", "QTWEBENGINE_REMOTE_DEBUGGING", "QTWEBENGINE_CHROMIUM_FLAGS",
              "QTWEBENGINE_DISABLE_SANDBOX", "PYTHONPATH", "PYTHONHOME"):
        env.pop(k, None)
    if mode in ("web", "soak"):
        env["SP_WEB_UI"] = "all"
    return env


def stage_copy(app_dir: Path, ev_dir: Path, label: str) -> tuple[Path, Path]:
    base = ev_dir / "_staging" / label
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    bundle = base / "bundle"
    cwd = base / "cwd"
    cwd.mkdir()
    print(f"[stage] copying app-dir to isolated {bundle}", flush=True)
    shutil.copytree(app_dir, bundle, copy_function=shutil.copy2)
    return bundle, cwd


def rmtree_retry(path: Path) -> None:
    for i in range(10):
        try:
            if not path.exists():
                return
            shutil.rmtree(path)
            return
        except Exception:
            time.sleep(0.3)
    print(f"WARN cleanup could not remove {path}", flush=True)


def collect_runtime_outputs(source_app: Path, bundle: Path, ev_dir: Path) -> dict:
    """Diff the isolated copy against the pristine source and archive generated files."""
    out = ev_dir / "runtime_outputs"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    src_files = {p.relative_to(source_app).as_posix(): p.stat().st_size for p in source_app.rglob("*") if p.is_file()}
    dst_files = {p.relative_to(bundle).as_posix(): p for p in bundle.rglob("*") if p.is_file()}
    created, modified, removed = [], [], sorted(set(src_files) - set(dst_files))
    for rel, p in dst_files.items():
        if rel not in src_files:
            created.append(rel)
        elif src_files[rel] != p.stat().st_size:
            modified.append(rel)
        else:
            continue
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
    src_dirs = {p.relative_to(source_app).as_posix() for p in source_app.rglob("*") if p.is_dir()}
    dst_dirs = {p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_dir()}
    created_dirs = sorted(dst_dirs - src_dirs)
    for rel in created_dirs:
        (out / rel).mkdir(parents=True, exist_ok=True)
    info = {"createdFiles": sorted(created), "modifiedFiles": sorted(modified), "removedFiles": removed,
            "createdDirs": created_dirs, "runtimeDataDir": "runtime_outputs"}
    write_json(ev_dir / "runtime_changes.json", info)
    return info


def build_env_block(env: dict):
    """Build an explicit, sorted, double-NUL-terminated Unicode environment block."""
    items = []
    for k in sorted(env, key=lambda s: s.upper()):
        if not k or k.startswith("=") or "=" in k:
            continue
        v = str(env[k])
        if "\x00" in k or "\x00" in v:
            continue
        items.append(f"{k}={v}")
    return ctypes.create_unicode_buffer("\x00".join(items) + "\x00\x00")


def tail_text(path, limit: int = 1200) -> str:
    try:
        data = Path(path).read_bytes()
        return data[-limit:].decode("utf-8", "replace")
    except Exception:
        return ""


class AppSession:
    """A staged packaged-exe instance running on its own never-activated desktop.

    The controller stays on the user's interactive desktop. CreateDesktopW makes a
    separate desktop inside the same window station; CreateProcessW with
    STARTUPINFO.lpDesktop puts the staged exe there. No user-desktop window is
    created, no desktop is switched, and the child inherits an explicit sanitized
    environment block instead of this process's environment.
    """

    def __init__(self, exe: Path, cwd: Path, mode: str, ev_dir: Path, monitor: "DesktopSafetyMonitor | None" = None):
        self.exe = exe
        self.cwd = cwd
        self.mode = mode
        self.ev_dir = ev_dir
        self.monitor = monitor
        self.pid = None
        self.hwnd = None
        self.ui = None
        self.start_mono = None
        self.start_wall = None
        self.ps = None
        self.hdesk = None
        self.hproc = None
        self.desktop_name = None
        self.stdout_log = None
        self.stderr_log = None
        self.startup_seconds = None
        self._closed = False

    def _close_handles(self) -> dict:
        closed = {"processHandle": False, "desktopHandle": False}
        if self.hproc is not None:
            try:
                _kernel32.CloseHandle(self.hproc)
                closed["processHandle"] = True
            except Exception:
                pass
            self.hproc = None
        if self.hdesk is not None:
            try:
                closed["desktopHandle"] = bool(_user32.CloseDesktop(self.hdesk))
            except Exception:
                pass
            self.hdesk = None
        self._closed = True
        return closed

    def exit_code(self):
        """Exit code of our own process, or None while it is still running."""
        if self.hproc is None:
            return None
        try:
            if _kernel32.WaitForSingleObject(self.hproc, 0) != 0:  # WAIT_TIMEOUT -> still running
                return None
            code = wintypes.DWORD(0)
            if _kernel32.GetExitCodeProcess(self.hproc, ctypes.byref(code)):
                return int(code.value)
        except Exception:
            pass
        return None

    def start(self, timeout: float = 40.0) -> dict:
        import msvcrt
        import psutil
        env = sanitized_env(self.mode)
        self.start_wall = now_iso()
        self.start_mono = time.monotonic()
        self.desktop_name = f"CSPAccept-{os.getpid()}-{self.mode}-{int(time.time() * 1000) % 1000000}"
        hdesk = _user32.CreateDesktopW(self.desktop_name, None, None, 0, ISOLATED_DESKTOP_ACCESS, None)
        if not hdesk:
            raise RuntimeError(f"CreateDesktopW failed (WinError {ctypes.get_last_error()}); no fallback to the user desktop is attempted")
        self.hdesk = hdesk
        log_dir = self.ev_dir / "runtime_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        self.stdout_log = log_dir / "stdout.log"
        self.stderr_log = log_dir / "stderr.log"
        fds = []
        handles = []
        ok = False
        err = 0
        pi = PROCESS_INFORMATION()
        try:
            for pth in (self.stdout_log, self.stderr_log, Path(os.devnull)):
                fd = os.open(str(pth), os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
                fds.append(fd)
                os.set_handle_inheritable(msvcrt.get_osfhandle(fd), True)
                handles.append(wintypes.HANDLE(msvcrt.get_osfhandle(fd)))
            si = STARTUPINFOW()
            si.cb = ctypes.sizeof(si)
            si.lpDesktop = "WinSta0\\" + self.desktop_name
            si.dwFlags = _STARTF_USEWINDOWFLAGS | STARTF_USESTDHANDLES
            si.showCmd = _ISOLATED_SHOW_CMD
            si.hStdInput = handles[2]
            si.hStdOutput = handles[0]
            si.hStdError = handles[1]
            env_block = build_env_block(env)
            cmdline = ctypes.create_unicode_buffer('"' + str(self.exe) + '"')
            ctypes.set_last_error(0)
            ok = bool(_kernel32.CreateProcessW(str(self.exe), cmdline, None, None, True, CREATE_UNICODE_ENVIRONMENT,
                                               ctypes.cast(env_block, ctypes.c_void_p), str(self.cwd),
                                               ctypes.byref(si), ctypes.byref(pi)))
            err = ctypes.get_last_error()
        finally:
            for fd in fds:
                try:
                    os.close(fd)
                except Exception:
                    pass
        if not ok:
            self._close_handles()
            raise RuntimeError(f"CreateProcessW on isolated desktop failed (WinError {err})")
        self.pid = int(pi.dwProcessId)
        self.hproc = pi.hProcess
        _kernel32.CloseHandle(pi.hThread)
        if self.monitor is not None:
            self.monitor.track_pid(self.pid)
        print(f"[launch] pid={self.pid} mode={self.mode} isolatedDesktop={self.desktop_name} exe={self.exe}", flush=True)
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            code = self.exit_code()
            if code is not None:
                raise RuntimeError(f"packaged process exited early on isolated desktop with code {code}; "
                                   f"stdout={tail_text(self.stdout_log)!r} stderr={tail_text(self.stderr_log)!r}")
            try:
                wins = [w for w in enum_desktop_windows(self.hdesk) if w["pid"] == self.pid and w["title"] and w["visible"]]
                if wins:
                    best = max(wins, key=lambda w: max(1, w["width"] * w["height"]))
                    self.hwnd = int(best["hwnd"])
                    self.startup_seconds = round(time.monotonic() - self.start_mono, 3)
                    self.ps = psutil.Process(self.pid)
                    self.ui = UIA(self.pid, self.hwnd)
                    info = {
                        "pid": self.pid, "startedAt": self.start_wall, "mode": self.mode,
                        "envOverrides": {"SP_WEB_UI": "all"} if self.mode in ("web", "soak") else {},
                        "exe": str(self.exe), "cwd": str(self.cwd), "hwnd": self.hwnd,
                        "mainWindowTitle": best["title"], "windowRect": best["rect"],
                        "startupToWindowSeconds": self.startup_seconds, "cmdline": psutil.Process(self.pid).cmdline(),
                        "isolatedDesktop": self.desktop_name, "isolatedDesktopOnly": True,
                        "launchMethod": "CreateDesktopW + CreateProcessW(lpDesktop=WinSta0\\<isolated>)",
                        "stdoutLog": str(self.stdout_log), "stderrLog": str(self.stderr_log),
                        "desktopSwitched": False,
                    }
                    return info
            except Exception as exc:
                last = exc
            time.sleep(0.15)
        raise RuntimeError(f"main window did not appear on the isolated desktop within {timeout}s: {last!r}")

    def alive(self) -> bool:
        try:
            return self.hproc is not None and self.exit_code() is None
        except Exception:
            return False

    def hung(self) -> bool:
        """Ping our own window with WM_NULL + SMTO_ABORTIFHUNG (window-directed liveness probe)."""
        try:
            result = ctypes.c_size_t(0)
            ok = _user32.SendMessageTimeoutW(self.hwnd, 0, 0, 0, 0x0002, 2000, ctypes.byref(result))
            return not bool(ok)
        except Exception:
            return True

    def descendants(self):
        try:
            return self.ps.children(recursive=True)
        except Exception:
            return []

    def process_snapshot(self) -> dict:
        snap = {"timestamp": now_iso(), "alive": self.alive()}
        if not self.alive():
            return snap
        try:
            p = self.ps
            mi = p.memory_info()
            ct = p.cpu_times()
            kids = []
            for c in self.descendants():
                try:
                    kids.append({"pid": c.pid, "name": c.name(), "exe": c.exe(), "rssBytes": c.memory_info().rss})
                except Exception:
                    pass
            snap.update({
                "pid": self.pid, "hung": self.hung(), "status": p.status(),
                "rssBytes": mi.rss, "privateBytes": getattr(mi, "private", None), "vmsBytes": getattr(mi, "vms", None),
                "threads": p.num_threads(), "handles": p.num_handles(),
                "cpuUserSeconds": ct.user, "cpuSystemSeconds": ct.system,
                "childCount": len(kids), "children": kids,
                "childrenRssBytes": sum(k["rssBytes"] for k in kids),
            })
        except Exception as exc:
            snap["sampleError"] = repr(exc)
        return snap

    def stop(self) -> dict:
        import psutil
        result = {"at": now_iso(), "pid": self.pid, "killedOnTimeout": [], "warnings": []}
        if self.pid is None:
            result["handlesClosed"] = self._close_handles()
            return result
        bundle_root = str(self.exe.parent).lower()
        try:
            p = psutil.Process(self.pid)
            kids = p.children(recursive=True)
            result["recursiveChildrenSeen"] = [{"pid": c.pid, "name": c.name()} for c in kids]
            for c in kids:
                try:
                    c.terminate()
                except Exception:
                    pass
            try:
                p.terminate()
            except Exception:
                pass
            gone, alive = psutil.wait_procs(kids + [p], timeout=4)
            for q in alive:
                try:
                    result["killedOnTimeout"].append({"pid": q.pid, "name": q.name()})
                    q.kill()
                except Exception:
                    pass
            if alive:
                try:
                    psutil.wait_procs(alive, timeout=2)
                except Exception:
                    pass
        except psutil.NoSuchProcess:
            pass
        except Exception as exc:
            result["warnings"].append(repr(exc))
        # Only kill stragglers whose executable is inside this exact isolated copy.
        for q in psutil.process_iter(["pid", "name", "exe"]):
            try:
                qexe = q.info.get("exe") or ""
                if qexe.lower().startswith(bundle_root + os.sep) and q.info["pid"] != self.pid:
                    result["warnings"].append(f"straggler pid={q.info['pid']} {q.info.get('name')} exe={qexe}")
                    q.kill()
            except Exception:
                pass
        if self.hproc is not None:
            try:
                _kernel32.WaitForSingleObject(self.hproc, 1500)
            except Exception:
                pass
            code = self.exit_code()
            result["exitCode"] = code
        else:
            result["exitCode"] = None
        result["aliveAfterCleanup"] = bool(self.alive() or psutil.pid_exists(self.pid) and self.exit_code() is None)
        for key, path in (("stdoutLog", self.stdout_log), ("stderrLog", self.stderr_log)):
            try:
                result[f"{key}Path"] = str(path)
                result[f"{key}Bytes"] = Path(path).stat().st_size
                if Path(path).stat().st_size:
                    result[f"{key}Tail"] = tail_text(path)
            except Exception:
                pass
        result["handlesClosed"] = self._close_handles()
        return result


def count_idle_stop_warnings(names) -> int:
    """The app's window F8 key path logs this warning when no task is running."""
    return sum(1 for n in names if n.strip() == "当前没有运行中的任务")


def post_f8_key_to_window(hwnd: int) -> dict:
    """Post WM_KEYDOWN/WM_KEYUP(VK_F8) to our own isolated-desktop top-level window.

    Window-directed only: no global key state, no hardware/system input and no
    other window is targeted. lParam follows the WM_KEYDOWN/WM_KEYUP docs.
    """
    rec = {"at": now_iso(), "method": "PostMessage WM_KEYDOWN/WM_KEYUP VK_F8 to own isolated-desktop top-level window",
           "targetHwnd": int(hwnd), "sent": False}
    scan = int(_user32.MapVirtualKeyW(VK_F8, 0)) & 0xFF
    lp_down = 1 | (scan << 16)
    lp_up = 1 | (scan << 16) | (1 << 30) | (1 << 31)
    rec.update({"scanCode": scan, "lParamDown": lp_down, "lParamUp": lp_up})
    ctypes.set_last_error(0)
    ok_down = bool(_user32.PostMessageW(hwnd, WM_KEYDOWN, VK_F8, lp_down))
    rec["lastErrorKeyDown"] = ctypes.get_last_error()
    time.sleep(0.05)
    ok_up = bool(_user32.PostMessageW(hwnd, WM_KEYUP, VK_F8, lp_up))
    rec["lastErrorKeyUp"] = ctypes.get_last_error()
    rec.update({"keyDownPosted": ok_down, "keyUpPosted": ok_up, "sent": bool(ok_down and ok_up)})
    return rec


def wait_idle_stop_receipt(ui: "UIA", before_idle_count: int, timeout: float = 6.0):
    """Wait until the logs page exposes one more idle-stop warning than before our F8 post."""
    t0 = time.monotonic()
    last = ui.summary()
    while time.monotonic() - t0 < timeout:
        els, names, types, docs = last
        if count_idle_stop_warnings(names) > before_idle_count:
            return True, round(time.monotonic() - t0, 3), last
        time.sleep(0.15)
        last = ui.summary()
    return False, round(time.monotonic() - t0, 3), last


class UIA:
    def __init__(self, pid: int, hwnd: int):
        from pywinauto import Application
        self.pid = pid
        self.hwnd = hwnd
        self.app = Application(backend="uia").connect(process=pid)
        self.window = self.app.window(handle=hwnd)

    def elements(self):
        out = []
        try:
            desc = self.window.descendants()
        except Exception:
            return out
        for d in desc:
            try:
                e = d.element_info
                name = (e.name or "").replace("\r\n", "\n").replace("\r", "\n")
                rect = d.rectangle()
                out.append({"type": e.control_type, "name": name, "rect": [rect.left, rect.top, rect.right, rect.bottom], "wrapper": d})
            except Exception:
                continue
        return out

    def summary(self):
        els = self.elements()
        names = [e["name"] for e in els if e["name"]]
        types = Counter(e["type"] for e in els)
        docs = [e["name"] for e in els if e["type"] == "Document"]
        return els, names, types, docs


def dump_uia(els, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for e in els:
        nm = e["name"].replace("\n", "\\n")
        lines.append(f"{e['type']}\t{nm}\t{tuple(e['rect'])}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class CaptureError(RuntimeError):
    def __init__(self, classification: str, detail: str, meta=None):
        super().__init__(f"{classification}: {detail}")
        self.classification = classification
        self.detail = detail
        self.meta = dict(meta or {})

    @property
    def coarse(self) -> str:
        """Coarse bucket used in reports: API failure vs app-side (not) repaint."""
        return "capture_failed" if self.classification in ("capture_api_failed", "window_unavailable") else "app_not_repainted"


def capture_window_printwindow(hwnd: int):
    """Render our own window into an off-screen DIB with PrintWindow(PW_RENDERFULLCONTENT).

    Read-only pixel capture: no screen grab, no input, no activation. Returns
    (meta, PIL image or None). ``meta['classification']`` distinguishes a
    Win32/GDI failure from a frame that was produced but is blank.
    """
    from PIL import Image
    meta = {"method": "PrintWindow(PW_RENDERFULLCONTENT)", "flags": PW_RENDERFULLCONTENT, "at": now_iso()}
    hwnd = int(hwnd)
    if not _user32.IsWindow(hwnd) or not _user32.IsWindowVisible(hwnd):
        meta.update(captureOk=False, classification="window_unavailable", detail="window missing or not visible")
        return meta, None
    if _user32.IsIconic(hwnd):
        meta.update(captureOk=False, classification="window_unavailable", detail="window is minimized on its isolated desktop")
        return meta, None
    if dwm_cloaked(hwnd):
        meta.update(captureOk=False, classification="window_unavailable", detail="window is cloaked")
        return meta, None
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        meta.update(captureOk=False, classification="window_unavailable", detail="GetWindowRect failed")
        return meta, None
    w, h = int(rect.right - rect.left), int(rect.bottom - rect.top)
    meta.update(rect=[int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)], width=w, height=h)
    if w <= 0 or h <= 0:
        meta.update(captureOk=False, classification="window_unavailable", detail=f"empty window rect {w}x{h}")
        return meta, None
    hdc_win = None
    hdc = None
    bmp = None
    old = None
    try:
        hdc_win = _user32.GetWindowDC(hwnd)
        if not hdc_win:
            raise OSError(f"GetWindowDC failed (WinError {ctypes.get_last_error()})")
        hdc = _gdi32.CreateCompatibleDC(hdc_win)
        if not hdc:
            raise OSError(f"CreateCompatibleDC failed (WinError {ctypes.get_last_error()})")
        bmp = _gdi32.CreateCompatibleBitmap(hdc_win, w, h)
        if not bmp:
            raise OSError(f"CreateCompatibleBitmap failed (WinError {ctypes.get_last_error()})")
        old = _gdi32.SelectObject(hdc, bmp)
        if not old:
            raise OSError(f"SelectObject failed (WinError {ctypes.get_last_error()})")
        ctypes.set_last_error(0)
        ok = bool(_user32.PrintWindow(hwnd, hdc, PW_RENDERFULLCONTENT))
        err = ctypes.get_last_error()
        meta["printWindowReturn"] = int(ok)
        meta["printWindowLastError"] = int(err)
        if not ok:
            meta.update(captureOk=False, classification="capture_api_failed", detail=f"PrintWindow returned 0 (WinError {err})")
            return meta, None
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.biWidth = w
        bi.biHeight = -h          # negative = top-down rows
        bi.biPlanes = 1
        bi.biBitCount = 32
        bi.biCompression = 0      # BI_RGB
        buf = ctypes.create_string_buffer(w * h * 4)
        got = int(_gdi32.GetDIBits(hdc, bmp, 0, h, ctypes.cast(buf, ctypes.c_void_p), ctypes.byref(bi), 0))
        meta["getDIBitsReturn"] = got
        if got != h:
            meta.update(captureOk=False, classification="capture_api_failed", detail=f"GetDIBits returned {got}, expected {h}")
            return meta, None
        img = Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1).copy()
        meta.update(captureOk=True, classification="frame_captured")
        return meta, img
    except Exception as exc:
        meta.update(captureOk=False, classification="capture_api_failed", detail=repr(exc))
        return meta, None
    finally:
        try:
            if hdc is not None and old is not None:
                _gdi32.SelectObject(hdc, old)
        except Exception:
            pass
        try:
            if bmp is not None:
                _gdi32.DeleteObject(bmp)
        except Exception:
            pass
        try:
            if hdc is not None:
                _gdi32.DeleteDC(hdc)
        except Exception:
            pass
        try:
            if hdc_win is not None:
                _user32.ReleaseDC(hwnd, hdc_win)
        except Exception:
            pass


def screenshot_stats(path: Path, img, save: bool = True) -> dict:
    from PIL import ImageStat
    rgb = img.convert("RGB")
    st = ImageStat.Stat(rgb)
    means = [round(x, 3) for x in st.mean]
    stds = [round(x, 3) for x in st.stddev]
    extrema = [[int(a), int(b)] for a, b in rgb.getextrema()]
    mean = round(sum(means) / 3.0, 3)
    max_std = round(max(stds), 3)
    out = {"path": str(path), "width": img.width, "height": img.height,
           "meanRGB": means, "mean": mean, "stdRGB": stds, "maxStd": max_std, "extrema": extrema,
           "allBlack": all(hi == 0 for _lo, hi in extrema), "nonBlank": bool(max_std > 3.0 and mean > 1.0)}
    if save:
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path, "PNG")
        out["sha256"] = sha256_file(path)
    return out


def take_screenshot(hwnd: int, path: Path, attempts: int = 4, retry_delay: float = 0.3) -> dict:
    """Capture our own window via PrintWindow only; validate non-black content.

    Raises CaptureError with classification ``capture_api_failed``/``window_unavailable``
    (grab failure) or ``frame_blank_black``/``frame_blank_uniform`` (the full-content
    channel, already proven to return pixels, produced a blank frame: the app has not
    painted/presented content). Callers still validate page identity and theme luminance.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    last_err = None
    for _ in range(max(1, attempts)):
        meta, img = capture_window_printwindow(hwnd)
        if img is None:
            last_err = CaptureError(meta.get("classification", "capture_api_failed"),
                                    meta.get("detail") or "capture failed", meta)
        else:
            st = screenshot_stats(path, img, save=False)
            if st["allBlack"] or not st["nonBlank"]:
                img.save(path, "PNG")  # keep the diagnosed frame for audit (never counted as accepted evidence)
                cls = "frame_blank_black" if st["allBlack"] else "frame_blank_uniform"
                last_err = CaptureError(cls, f"PrintWindow+GDI succeeded ({meta.get('width')}x{meta.get('height')}) "
                                             f"but frame is blank: mean={st['mean']} maxStd={st['maxStd']} extrema={st['extrema']}", meta)
            else:
                stats = screenshot_stats(path, img, save=True)
                stats.update({"captureMethod": meta["method"], "captureOk": True,
                              "printWindowReturn": meta.get("printWindowReturn"),
                              "getDIBitsReturn": meta.get("getDIBitsReturn"), "frameClass": "rendered"})
                return stats
        time.sleep(retry_delay)
    raise last_err or CaptureError("capture_api_failed", "no capture attempt made")


def wait_document(ui: UIA, expected_title: str, timeout: float = 15.0):
    deadline = time.monotonic() + timeout
    t0 = time.monotonic()
    last = None
    while time.monotonic() < deadline:
        try:
            _, names, types, docs = ui.summary()
            if expected_title in docs:
                return True, round(time.monotonic() - t0, 3), docs
            last = docs
        except Exception as exc:
            last = repr(exc)
        time.sleep(0.2)
    return False, round(time.monotonic() - t0, 3), last


def wait_names(ui: UIA, markers, timeout: float = 10.0):
    deadline = time.monotonic() + timeout
    names = []
    while time.monotonic() < deadline:
        els, names, types, docs = ui.summary()
        if all(any(m in n for n in names) for m in markers):
            return True, names
        time.sleep(0.2)
    return False, names


def page_ready_detail(els, names, pg) -> tuple[bool, dict]:
    """Is the visible UIA state a complete, non-fallback render of pg (with live log counters)?"""
    markers_present = all(any(m in n for n in names) for m in pg["markers"])
    theme_ok = find_button(els, "白天") is not None and find_button(els, "黑夜") is not None and any("界面外观 · 白天或黑夜" in n for n in names)
    warn, err = uia_log_counts(names)
    counters_ok = (pg["key"] != "logs") or (warn is not None and err is not None)
    fallback = sorted({p for p in FALLBACK_PHRASES if any(p in n for n in names)})
    detail = {"markers": markers_present, "themeControls": theme_ok, "logCounters": counters_ok, "fallback": fallback,
              "warningCount": warn, "errorCount": err}
    return bool(markers_present and theme_ok and counters_ok and not fallback), detail


def wait_page_stable(ui: UIA, pg, timeout: float = 12.0, interval: float = 0.35, stable_hits: int = 2):
    """Require the expected document + markers + theme controls (+ log counters) in consecutive snapshots."""
    deadline = time.monotonic() + timeout
    consecutive = 0
    els, names, types, docs = ui.summary()
    detail = {}
    while time.monotonic() < deadline:
        els, names, types, docs = ui.summary()
        ok, detail = page_ready_detail(els, names, pg)
        if ok and pg["doc"] in docs:
            consecutive += 1
            if consecutive >= stable_hits:
                return True, els, names, types, docs, detail
        else:
            consecutive = 0
        time.sleep(interval)
    return False, els, names, types, docs, detail


def wait_log_counters(ui: UIA, timeout: float = 8.0):
    """Wait until both live warning and error counters are exposed; returns the latest UIA summary."""
    deadline = time.monotonic() + timeout
    els, names, types, docs = ui.summary()
    while True:
        warn, err = uia_log_counts(names)
        if warn is not None and err is not None:
            return els, names, types, docs
        if time.monotonic() >= deadline:
            return els, names, types, docs
        time.sleep(0.25)
        els, names, types, docs = ui.summary()


def read_theme(bundle: Path) -> str | None:
    cfg = bundle / INTERNAL / "config.json"
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
        return ((data.get("ui") or {}).get("theme")) or "dark"
    except Exception:
        return None


def wait_theme(bundle: Path, expected: str, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if read_theme(bundle) == expected:
            return True
        time.sleep(0.15)
    return read_theme(bundle) == expected


def find_button(els, name: str, ctype: str = "Button"):
    for e in els:
        if e["type"] == ctype and e["name"].strip() == name:
            return e
    return None


UIA_ACTION_PREFERENCE = ("Invoke", "Toggle", "SelectionItem", "LegacyIAccessible")


def supported_uia_patterns(wrapper) -> list[str]:
    """Which non-intrusive UIA patterns does this element itself advertise?"""
    from pywinauto.uia_defines import get_elem_interface
    raw = wrapper.element_info.element
    out = []
    for nm in UIA_ACTION_PREFERENCE:
        try:
            get_elem_interface(raw, nm)
            out.append(nm)
        except Exception:
            pass
    return out


def uia_activate_owned(ui: UIA, element: dict, label: str) -> dict:
    """Activate one of our own controls through its UI Automation pattern only.

    Invoke is preferred: in the isolated probe Qt's checkable nav buttons returned
    success from Toggle without changing the page, while Invoke really navigated.
    Toggle/SelectionItem/LegacyIAccessible DoDefaultAction are fallbacks only.
    No pointer, keyboard, focus or window-position call is involved.
    """
    rec = {"at": now_iso(), "label": label}
    if element is None:
        rec.update(ok=False, error="element not found")
        return rec
    rec["rect"] = element["rect"]
    rec["name"] = element.get("name", "")[:160]
    wrapper = element["wrapper"]
    try:
        from pywinauto.uia_defines import get_elem_interface
        raw = wrapper.element_info.element
        pats = supported_uia_patterns(wrapper)
    except Exception as exc:
        rec.update(ok=False, error="cannot inspect UIA patterns: " + repr(exc))
        return rec
    rec["supportedPatterns"] = pats
    chosen = next((p for p in UIA_ACTION_PREFERENCE if p in pats), None)
    if chosen is None:
        rec.update(ok=False, error="no supported non-intrusive UIA action pattern: " + repr(pats))
        return rec
    try:
        if chosen == "Invoke":
            wrapper.iface_invoke.Invoke()
        elif chosen == "Toggle":
            wrapper.iface_toggle.Toggle()
        elif chosen == "SelectionItem":
            wrapper.iface_selection_item.Select()
        elif chosen == "LegacyIAccessible":
            get_elem_interface(raw, "LegacyIAccessible").DoDefaultAction()
        rec.update(ok=True, patternUsed=chosen)
    except Exception as exc:
        rec.update(ok=False, patternUsed=chosen, error=repr(exc))
    return rec


# ---------------------------------------------------------------------------
# Stage: native / no SP_WEB_UI
# ---------------------------------------------------------------------------
def run_native(app_dir: Path, exe: Path, ev_dir: Path, gate: Gate, app_manifest: dict,
               monitor: "DesktopSafetyMonitor | None" = None) -> dict:
    out = ev_dir / "native"
    out.mkdir(parents=True, exist_ok=True)
    level = app_manifest.get("requestedExecutionLevel")
    if level == "requireAdministrator" and not is_elevated():
        report = {"stage": "native", "status": "BLOCKED_UAC_NOT_TESTED", "reason": "requireAdministrator manifest in non-elevated session"}
        write_json(out / "native_report.json", report)
        return report
    bundle, cwd = stage_copy(app_dir, ev_dir, "native")
    sess = AppSession(bundle / EXE_NAME, cwd, "native", out, monitor=monitor)
    report = {"stage": "native", "sp_web_ui": None, "hostContextElevated": is_elevated(), "safetyModel": "isolated_desktop_uia_printwindow"}
    try:
        start = sess.start()
        if monitor is not None:
            monitor.track_pid(sess.pid)
        report["launch"] = start
        report["isolatedDesktop"] = start.get("isolatedDesktop")
        time.sleep(3.0)
        els, names, types, docs = sess.ui.summary()
        dump_uia(els, out / "uia_native_overview.txt")
        shot = take_screenshot(sess.hwnd, out / "native_overview.png")
        snap = sess.process_snapshot()
        kid_info = []
        for c in sess.descendants():
            try:
                kid_info.append({"pid": c.pid, "name": c.name(), "exe": c.exe(), "rss": c.memory_info().rss})
            except Exception:
                pass
        gate.check("native.main_window_alive_responding", snap.get("alive") and not snap.get("hung"), f"pid={sess.pid} hwnd={hex(sess.hwnd)}")
        gate.check("native.window_title_is_app", APP_TITLE in start["mainWindowTitle"], start["mainWindowTitle"])
        gate.check("native.no_html_document_in_uia", len(docs) == 0, f"documents={docs}")
        gate.check("native.no_qtwebengine_child", not any((k.get("name") or "").lower() == "qtwebengineprocess.exe" for k in kid_info), f"children={kid_info}")
        gate.check("native.uia_has_native_widgets", all(any(m in n for n in names) for m in ["实时画面", "快捷操作", "当前任务"]),
                   f"types={dict(types)}")
        gate.check("native.no_web_theme_controls", not any("界面外观 · 白天或黑夜" in n for n in names) and find_button(els, "白天") is None)
        admin_label_ok = (("管理员：是" in " | ".join(names)) if is_elevated() else ("管理员：否" in " | ".join(names)))
        gate.check("native.runtime_privilege_matches_launcher", admin_label_ok, f"controllerElevated={is_elevated()}")
        gate.check("native.screenshot_nonblank", shot["maxStd"] > 3.0 and shot["mean"] > 1.0, f"mean={shot['mean']} maxStd={shot['maxStd']}")
        cfg = bundle / INTERNAL / "config.json"
        logs_dir = bundle / INTERNAL / "logs"
        shots_dir = bundle / INTERNAL / "shots"
        gate.check("native.no_config_created_by_plain_launch", not cfg.exists(), str(cfg))
        gate.check("native.self_contained_logs_shots_dirs_in_isolated_copy", logs_dir.is_dir() and shots_dir.is_dir(), str(logs_dir))
        report.update({
            "status": "PASS" if not [c for c in gate.checks if c["name"].startswith("native.") and not c["ok"]] else "FAIL",
            "window": {"hwnd": sess.hwnd, "rect": window_rect(sess.hwnd), "isolatedDesktop": start.get("isolatedDesktop")},
            "process": snap, "children": kid_info,
            "uia": {"count": len(els), "types": dict(types), "documents": docs,
                    "markers": {m: any(m in n for n in names) for m in ["实时画面", "快捷操作", "当前任务", "普通权限", "管理员：否", "管理员：是"]}},
            "screenshot": shot, "uiaDump": "uia_native_overview.txt", "configExistsAfter": cfg.exists(),
        })
    except Exception as exc:
        report.update(status="ERROR", error=repr(exc), traceback=traceback.format_exc())
        gate.check("native.stage_completed", False, repr(exc))
        print(report["traceback"], flush=True)
    finally:
        report["cleanup"] = sess.stop()
        try:
            report["runtimeChanges"] = collect_runtime_outputs(app_dir, bundle, out)
        except Exception as exc:
            report["runtimeChangesError"] = repr(exc)
        if not getattr(run_native, "keep", False):
            rmtree_retry(ev_dir / "_staging" / "native")
    write_json(out / "native_report.json", report)
    return report


# ---------------------------------------------------------------------------
# Stage: SP_WEB_UI=all, six real HTML pages + theme + F8
# ---------------------------------------------------------------------------
PAGES = [
    {"key": "overview", "nav": "概览", "doc": "概览 · Silver Palace", "markers": ["实时画面", "快捷操作", "游戏窗口"]},
    {"key": "daily", "nav": "每日任务", "doc": "每日任务 · Silver Palace", "markers": ["今日流程", "预期与实际", "运行日志"]},
    {"key": "gacha", "nav": "抽卡记录", "doc": "抽卡记录 · Silver Palace", "markers": ["出金记录", "抽卡明细", "最近高星"]},
    {"key": "independent", "nav": "独立任务", "doc": "独立任务 · Silver Palace", "markers": ["采集路线", "单项执行", "其他工具"]},
    {"key": "logs", "nav": "日志", "doc": "运行日志 · Silver Palace", "markers": ["打开日志目录", "界面就绪", "运行日志"]},
    {"key": "settings", "nav": "设置", "doc": "设置 · Silver Palace", "markers": ["界面外观", "本地存储", "常规"]},
]
FALLBACK_PHRASES = ("加载失败", "回退原生", "已回退", "本地 HTML 日志页不可用", "不可用，已保留原生")


def uia_log_counts(names):
    warn = err = None
    for n in names:
        m = re.fullmatch(r"警告\s+(\d+)", n.strip())
        if m:
            warn = int(m.group(1))
        m = re.fullmatch(r"错误\s+(\d+)", n.strip())
        if m:
            err = int(m.group(1))
    return warn, err


def classify_log_warnings(names, expected_f8_idle: int = 0):
    """Separate known/expected warnings from everything else.

    Known environment warning: another CSP instance already owns the single global
    F8 RegisterHotKey (err=1409); the app says its in-window F8/stop button still works.
    Expected tool-induced warning: our window-directed F8 hit the app's in-window key
    path while idle, which logs exactly "当前没有运行中的任务". ``expected_f8_idle``
    is the number of such dispatches already confirmed by their own log receipt.
    """
    known = sorted({n.strip() for n in names if "全局 F8 注册失败（可能被其它程序占用" in n})
    idle_lines = sum(1 for n in names if n.strip() == "当前没有运行中的任务")
    warn, err = uia_log_counts(names)
    unexpected = max(0, (warn or 0) - len(known) - expected_f8_idle)
    return {"warningCount": warn, "errorCount": err, "knownEnvironmentWarnings": known,
            "f8IdleStopWarningLines": idle_lines, "expectedF8IdleStopWarnings": expected_f8_idle,
            "unexpectedWarningCount": unexpected}


def process_bundle_evidence(pid: int, bundle: Path) -> dict:
    """Read-only identity proof for a live process of the isolated copy.

    exe/cmdline come from psutil; mapped module names come from psutil memory_maps.
    Nothing is injected, attached or debugged. No remote-debugging port is used.
    """
    import psutil
    root = os.path.normcase(os.path.abspath(str(bundle)))
    out = {"pid": pid, "bundleRoot": str(bundle), "exeUnderStaging": False}
    try:
        p = psutil.Process(pid)
        exe_path = p.exe()
        cmdline = p.cmdline()
        out["exe"] = exe_path
        out["cmdline"] = cmdline
        out["exeUnderStaging"] = os.path.normcase(os.path.abspath(exe_path)).startswith(root + os.sep)
        mods = []
        try:
            for m in p.memory_maps(grouped=False):
                path = m.path or ""
                if path.lower().startswith(root.lower() + os.sep):
                    mods.append(path)
        except Exception as exc:
            out["memoryMapsError"] = repr(exc)
        names = sorted({Path(x).name.lower() for x in mods})
        out["mappedModuleCountInStaging"] = len(set(mods))
        out["mappedStagingModuleNames"] = [x for x in names if x.endswith((".dll", ".pyd", ".exe"))]
        out["mappedEngineCore"] = "qt6webenginecore.dll" in names
        out["mappedQtWebEngineWidgets"] = "qt6webenginewidgets.dll" in names
        out["remoteDebuggingFlagInCmdline"] = any("remote-debugging" in str(a).lower() for a in (cmdline or []))
    except Exception as exc:
        out["error"] = repr(exc)
    return out


def resource_trend(samples, key: str, buckets: int = 10) -> dict | None:
    """Least-squares slope per hour and equal-count bucket means over elapsed time."""
    pts = [(s.get("elapsedSeconds"), s.get(key)) for s in samples
           if isinstance(s.get("elapsedSeconds"), (int, float)) and isinstance(s.get(key), (int, float))]
    if len(pts) < 2:
        return None
    n = len(pts)
    mean_x = sum(x for x, _ in pts) / n
    mean_y = sum(y for _, y in pts) / n
    denom = sum((x - mean_x) ** 2 for x, _ in pts)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in pts) / denom if denom else 0.0
    means = []
    for i in range(buckets):
        a = i * n // buckets
        b = (i + 1) * n // buckets
        chunk = pts[a:b]
        if not chunk:
            continue
        means.append({"fromSeconds": round(chunk[0][0], 2), "toSeconds": round(chunk[-1][0], 2),
                      "samples": len(chunk), "mean": round(sum(y for _, y in chunk) / len(chunk), 2),
                      "min": min(y for _, y in chunk), "max": max(y for _, y in chunk)})
    return {"samples": n, "slopePerHour": round(slope * 3600.0, 4),
            "slopePerHourMB": round(slope * 3600.0 / 1048576.0, 4),
            "bucketMeans": means}


def run_web(app_dir: Path, exe: Path, ev_dir: Path, gate: Gate, app_manifest: dict, dwell: float = 0.0,
            monitor: "DesktopSafetyMonitor | None" = None) -> dict:
    out = ev_dir / "web"
    out.mkdir(parents=True, exist_ok=True)
    level = app_manifest.get("requestedExecutionLevel")
    if level == "requireAdministrator" and not is_elevated():
        report = {"stage": "web", "status": "BLOCKED_UAC_NOT_TESTED", "reason": "requireAdministrator manifest in non-elevated session"}
        write_json(out / "web_report.json", report)
        return report
    bundle, cwd = stage_copy(app_dir, ev_dir, "web")
    sess = AppSession(bundle / EXE_NAME, cwd, "web", out, monitor=monitor)
    report = {"stage": "web", "sp_web_ui": "all", "hostContextElevated": is_elevated(), "pages": [], "themeTest": {}, "f8Test": {},
              "safetyModel": "isolated_desktop_uia_printwindow"}
    try:
        start = sess.start()
        if monitor is not None:
            monitor.track_pid(sess.pid)
        report["launch"] = start
        report["isolatedDesktop"] = start.get("isolatedDesktop")
        t0 = time.monotonic()
        ok, secs, docs = wait_document(sess.ui, PAGES[0]["doc"], timeout=40.0)
        report["firstDocumentSeconds"] = round(time.monotonic() - t0, 3)
        time.sleep(0.8)
        els0, names0, types0, docs0 = sess.ui.summary()
        kids0 = sess.descendants()
        engine_kids0 = []
        for c in kids0:
            if (c.name() or "").lower() == "qtwebengineprocess.exe":
                try:
                    engine_kids0.append({"pid": c.pid, "name": c.name(), "exe": c.exe(), "cmdline": " ".join(c.cmdline() or [])})
                except Exception as exc:
                    engine_kids0.append({"pid": c.pid, "name": c.name(), "error": repr(exc)})
        gate.check("web.initial_overview_html_document", ok and PAGES[0]["doc"] in (docs or []), f"docs={docs} secs={secs}")
        gate.check("web.qtwebengine_renderer_child_spawned", len(engine_kids0) >= 1, f"renderers={[k['pid'] for k in engine_kids0]}")
        report["initialRendererChildren"] = engine_kids0
        # --- identity of the live process: must be the staged frozen copy, never source / another build
        source_exe_sha = sha256_file(exe)
        staged_exe_sha = sha256_file(bundle / EXE_NAME)
        main_identity = process_bundle_evidence(sess.pid, bundle)
        main_identity.update({"sourceExe": str(exe), "stagedExe": str(bundle / EXE_NAME),
                              "sourceExeSha256": source_exe_sha, "stagedExeSha256": staged_exe_sha,
                              "stagedHashEqualsSource": staged_exe_sha == source_exe_sha})
        renderer_identities = [process_bundle_evidence(k["pid"], bundle) for k in engine_kids0 if k.get("pid")]
        remote_debug_env_removed = sorted(k for k in os.environ if "REMOTE_DEBUGGING" in k.upper()
                                          or k.upper() in ("QTWEBENGINE_CHROMIUM_FLAGS", "QTWEBENGINE_DISABLE_SANDBOX"))
        report["processIdentity"] = {
            "main": main_identity, "initialRenderers": renderer_identities,
            "remoteDebuggingEnvInControllerRemovedBySanitizer": remote_debug_env_removed,
            "sanitizerRemoves": ["QTWEBENGINE_REMOTE_DEBUGGING", "QTWEBENGINE_CHROMIUM_FLAGS", "QTWEBENGINE_DISABLE_SANDBOX"],
            "note": "Executable path, SHA-256 equality and mapped modules are read from the live process with psutil (no attach, injection or debug port).",
        }
        exact_staged = bool(main_identity.get("exe") and os.path.normcase(os.path.abspath(main_identity["exe"])) == os.path.normcase(os.path.abspath(str(bundle / EXE_NAME))))
        renderers_staged = len(renderer_identities) >= 1 and all(r.get("exeUnderStaging") for r in renderer_identities)
        gate.check("web.main_process_is_the_staged_copy_with_source_hash", exact_staged and staged_exe_sha == source_exe_sha,
                   f"pid={sess.pid} exe={main_identity.get('exe')} sha256(source==staged)={staged_exe_sha == source_exe_sha} sha={staged_exe_sha[:16]}...")
        gate.check("web.engine_core_and_renderers_loaded_from_staged_bundle", bool(main_identity.get("mappedEngineCore") and renderers_staged),
                   f"mappedEngineCore={main_identity.get('mappedEngineCore')} mappedQtWebEngineWidgets={main_identity.get('mappedQtWebEngineWidgets')} mappedModulesInStaging={main_identity.get('mappedModuleCountInStaging')} renderersStaged={[(r.get('pid'), r.get('exeUnderStaging')) for r in renderer_identities]} rendererExes={[r.get('exe') for r in renderer_identities]}")
        child_remote_flag = any("remote-debugging" in (k.get("cmdline") or "").lower() for k in engine_kids0)
        gate.check("web.no_remote_debugging_env_or_cmdline_flag",
                   not (main_identity.get("remoteDebuggingFlagInCmdline") or any(r.get("remoteDebuggingFlagInCmdline") for r in renderer_identities) or child_remote_flag),
                   f"controllerEnvRemoved={remote_debug_env_removed} flagsInCmdline=False")
        for idx, pg in enumerate(PAGES):
            rec = {"key": pg["key"], "nav": pg["nav"], "expectedDocument": pg["doc"]}
            els, names, types, docs = sess.ui.summary()
            nav_el = next((e for e in els if e["type"] == "CheckBox" and pg["nav"] in e["name"]), None)
            click = uia_activate_owned(sess.ui, nav_el, f"native nav -> {pg['nav']}")
            rec["click"] = click
            if not click.get("ok"):
                rec.update(ok=False, error="nav click not dispatched: " + str(click.get("error")))
                report["pages"].append(rec)
                continue
            got, sec, docs = wait_document(sess.ui, pg["doc"], timeout=20.0)
            rec["documentSeconds"] = sec
            rec["documents"] = docs if isinstance(docs, list) else [str(docs)]
            stable = False
            if got:
                # Two consecutive complete snapshots; a transient logs->settings repaint is not accepted.
                stable, s_els, s_names, s_types, s_docs, s_detail = wait_page_stable(sess.ui, pg, timeout=12.0)
                time.sleep(0.8)
                els, names, types, docs = sess.ui.summary()
                all_markers = all(any(m in n for n in names) for m in pg["markers"])
            else:
                all_markers, names = False, []
                els, names, types, docs = sess.ui.summary()
            rec["stableReady"] = bool(stable)
            dump_uia(els, out / "uia" / f"{idx:02d}_{pg['key']}.txt")
            rec["markerPresence"] = {m: any(m in n for n in names) for m in pg["markers"]}
            rec["themeButtons"] = {"白天": find_button(els, "白天") is not None, "黑夜": find_button(els, "黑夜") is not None}
            rec["themeGroup"] = any("界面外观 · 白天或黑夜" in n for n in names)
            rec["controlTypes"] = dict(types)
            rec["fallbackPhrases"] = sorted({p for p in FALLBACK_PHRASES if any(p in n for n in names)})
            try:
                shot = take_screenshot(sess.hwnd, out / "screenshots" / f"{idx:02d}_{pg['key']}_dark.png")
                rec["screenshot"] = shot
                rec["nonblank"] = shot["maxStd"] > 3.0 and shot["mean"] > 1.0
                rec["captureStatus"] = "ok"
            except Exception as exc:
                rec["screenshotError"] = repr(exc)
                rec["screenshotErrorClass"] = getattr(exc, "classification", type(exc).__name__)
                rec["captureStatus"] = getattr(exc, "coarse", "capture_failed")
                rec["nonblank"] = False
            snap = sess.process_snapshot()
            rec["alive"] = snap.get("alive", False)
            rec["hung"] = snap.get("hung", None)
            rec["ok"] = bool(got and all_markers and rec["themeButtons"]["白天"] and rec["themeButtons"]["黑夜"] and rec["themeGroup"]
                             and not rec["fallbackPhrases"] and rec.get("nonblank") and rec["alive"] and not rec.get("hung"))
            report["pages"].append(rec)
            gate.check(f"web.page_{idx + 1}_{pg['key']}_html_loaded",
                       bool(got and all_markers and rec["themeButtons"]["白天"] and rec["themeButtons"]["黑夜"] and rec["themeGroup"]),
                       f"doc={pg['doc']} load={sec}s markers={rec['markerPresence']} theme={rec['themeButtons']}")
            gate.check(f"web.page_{idx + 1}_{pg['key']}_rendered_not_blank_or_fallback",
                       bool(rec.get("nonblank") and not rec["fallbackPhrases"] and rec["alive"] and not rec.get("hung")),
                       f"mean={rec.get('screenshot', {}).get('mean')} std={rec.get('screenshot', {}).get('maxStd')} fallback={rec['fallbackPhrases']}")
            if dwell and idx != len(PAGES) - 1:
                time.sleep(dwell)
        # ---------------- theme toggle in real WebEngine page (settings) --------
        els, names, types, docs = sess.ui.summary()
        settings_dark = next((p.get("screenshot", {}) for p in report["pages"] if p["key"] == "settings"), {})
        tinfo = {"initialTheme": read_theme(bundle), "configExistedBeforeToggle": (bundle / INTERNAL / "config.json").exists()}
        light_btn = find_button(els, "白天")
        cl = uia_activate_owned(sess.ui, light_btn, "HTML appearance button -> 白天")
        tinfo["clickLight"] = cl
        if cl.get("ok"):
            tinfo["configLightPersisted"] = wait_theme(bundle, "light", timeout=10.0)
            light_shot = None
            light_cap_err = None
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                try:
                    light_shot = take_screenshot(sess.hwnd, out / "screenshots" / "settings_light.png")
                    light_cap_err = None
                except Exception as exc:
                    light_cap_err = repr(exc)
                    tinfo["lightScreenshotErrorClass"] = getattr(exc, "classification", type(exc).__name__)
                    time.sleep(0.35)
                    continue
                if light_shot["mean"] > 100.0:
                    break
                time.sleep(0.35)
            if light_cap_err is not None:
                tinfo["lightScreenshotError"] = light_cap_err
            tinfo["lightScreenshot"] = light_shot
            tinfo["lightCaptureStatus"] = ("ok" if (light_shot is not None and light_shot.get("mean", 0) > 100.0)
                                           else ("app_not_repainted" if light_shot is not None else "capture_failed"))
            tinfo["lightConfigAfter"] = read_theme(bundle)
            els2, names2, _, docs2 = sess.ui.summary()
            dump_uia(els2, out / "uia" / "90_settings_light.txt")
            tinfo["documentsAfterLight"] = [e["name"] for e in els2 if e["type"] == "Document"]
            dark_btn = find_button(els2, "黑夜")
            cd = uia_activate_owned(sess.ui, dark_btn, "HTML appearance button -> 黑夜")
            tinfo["clickDark"] = cd
            if cd.get("ok"):
                tinfo["configDarkRestored"] = wait_theme(bundle, "dark", timeout=10.0)
                dark2 = None
                dark_cap_err = None
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    try:
                        dark2 = take_screenshot(sess.hwnd, out / "screenshots" / "settings_dark_restored.png")
                        dark_cap_err = None
                    except Exception as exc:
                        dark_cap_err = repr(exc)
                        tinfo["darkScreenshotErrorClass"] = getattr(exc, "classification", type(exc).__name__)
                        time.sleep(0.35)
                        continue
                    if dark2["mean"] < 80.0:
                        break
                    time.sleep(0.35)
                if dark_cap_err is not None:
                    tinfo["darkScreenshotError"] = dark_cap_err
                tinfo["darkRestoredScreenshot"] = dark2
                tinfo["darkCaptureStatus"] = ("ok" if (dark2 is not None and dark2.get("mean", 255) < 80.0)
                                              else ("app_not_repainted" if dark2 is not None else "capture_failed"))
                tinfo["darkConfigAfter"] = read_theme(bundle)
        base_mean = settings_dark.get("mean")
        light_mean = (tinfo.get("lightScreenshot") or {}).get("mean")
        dark2_mean = (tinfo.get("darkRestoredScreenshot") or {}).get("mean")
        theme_ok = bool(tinfo.get("clickLight", {}).get("ok") and tinfo.get("configLightPersisted")
                        and isinstance(light_mean, (int, float)) and isinstance(base_mean, (int, float))
                        and light_mean > 100.0 and light_mean > base_mean + 40.0
                        and tinfo.get("clickDark", {}).get("ok") and tinfo.get("configDarkRestored")
                        and isinstance(dark2_mean, (int, float)) and dark2_mean < 80.0 and dark2_mean < light_mean - 40.0)
        tinfo["ok"] = theme_ok
        report["themeTest"] = tinfo
        gate.check("web.appearance_light_and_dark_real_ui", theme_ok,
                   f"settings dark mean={base_mean} -> light mean={light_mean} -> dark mean={dark2_mean}; persisted={tinfo.get('configLightPersisted')}/{tinfo.get('configDarkRestored')}")
        # ---------------- window-directed F8 (safe idle stop), then logs evidence --------
        # F8 is posted ONLY to our own isolated-desktop top-level window; no system key input.
        els, names, types, docs = sess.ui.summary()
        nav_logs = next((e for e in els if e["type"] == "CheckBox" and "日志" in e["name"]), None)
        f8 = {"sent": False, "inputChannel": "window-directed PostMessage only; no system keyboard input"}
        f8["clickLogs"] = uia_activate_owned(sess.ui, nav_logs, "native nav -> 日志 (before F8)")
        got, sec, docs = wait_document(sess.ui, "运行日志 · Silver Palace", timeout=20.0)
        all_markers, names = wait_names(sess.ui, ["界面就绪", "打开日志目录"], timeout=8.0)
        time.sleep(0.8)
        els, names, types, docs = wait_log_counters(sess.ui, timeout=8.0)
        idle_before = count_idle_stop_warnings(names)
        before_info = classify_log_warnings(names, expected_f8_idle=0)
        f8["beforeF8"] = before_info
        f8["idleStopWarningLinesBefore"] = idle_before
        dump_uia(els, out / "uia" / "98_logs_before_f8.txt")
        post = post_f8_key_to_window(sess.hwnd)
        f8.update(post)
        receipt = False
        if post.get("sent"):
            receipt, receipt_secs, (els, names, types, docs) = wait_idle_stop_receipt(sess.ui, idle_before, timeout=6.0)
            f8["receiptSeconds"] = receipt_secs
            time.sleep(0.8)
        els, names, types, docs = wait_log_counters(sess.ui, timeout=8.0)
        dump_uia(els, out / "uia" / "99_logs_after_f8.txt")
        idle_after = count_idle_stop_warnings(names)
        f8["idleStopWarningLinesAfter"] = idle_after
        f8["receivedTextPresent"] = bool(idle_after > idle_before)
        f8["receiptText"] = "当前没有运行中的任务"
        f8["afterF8"] = classify_log_warnings(names, expected_f8_idle=1 if f8["receivedTextPresent"] else 0)
        f8.update(f8["afterF8"])
        f8["logLines"] = [n for n in names if any(k in n for k in ("界面就绪", "当前没有运行中的任务", "收到 ", "全局 F8 注册失败", "显示 ", "警告 ", "错误 ", "加载失败", "回退"))]
        f8["documents"] = [e["name"] for e in els if e["type"] == "Document"]
        shot = take_screenshot(sess.hwnd, out / "screenshots" / "logs_after_f8.png")
        f8["screenshot"] = shot
        f8["ok"] = bool(f8.get("sent") and f8.get("receivedTextPresent") and f8.get("warningCount") is not None
                        and f8.get("errorCount") == 0 and f8.get("unexpectedWarningCount") == 0
                        and "运行日志 · Silver Palace" in f8["documents"])
        report["f8Test"] = f8
        gate.check("web.native_shell_F8_received_idle_stop_logged", bool(f8.get("sent") and f8.get("receivedTextPresent")), f"logLines={f8.get('logLines')}")
        gate.check("web.logs_no_unexpected_warning_or_error",
                   f8.get("warningCount") is not None and f8.get("unexpectedWarningCount") == 0 and f8.get("errorCount") == 0,
                   f"warning={f8.get('warningCount')} expectedF8IdleWarnings={f8.get('expectedF8IdleStopWarnings')} unexpected={f8.get('unexpectedWarningCount')} knownEnv={f8.get('knownEnvironmentWarnings')} error={f8.get('errorCount')}")
        gate.check("web.logs_after_f8_still_html_and_rendered", bool(f8.get("ok") and shot["maxStd"] > 3.0),
                   f"documents={f8.get('documents')} mean={shot['mean']}")
        snap = sess.process_snapshot()
        kids = []
        for c in sess.descendants():
            try:
                kids.append({"pid": c.pid, "ppid": c.ppid(), "name": c.name(), "rssBytes": c.memory_info().rss,
                             "exe": c.exe(), "cmdline": " ".join(c.cmdline() or [])[:600]})
            except Exception:
                pass
        report["finalProcess"] = snap
        report["childrenAfterSixPages"] = kids
        # Own windows are enumerated on OUR isolated desktop, never on the user's desktop.
        own_iso_windows = [w for w in enum_desktop_windows(sess.hdesk) if w["pid"] == sess.pid]
        top_windows = [{k: w.get(k) for k in ("hwnd", "pid", "title", "class", "rect", "width", "height", "topmost", "iconic", "cloaked")}
                       for w in own_iso_windows if w.get("title")]
        overlay_helpers = [{"hwnd": w["hwnd"], "class": w["class"], "rect": w["rect"], "width": w["width"], "height": w["height"]}
                           for w in own_iso_windows if not w.get("title")]
        report["ownVisibleTopLevelWindows"] = top_windows
        report["isolatedDesktopHelperOverlaysIgnored"] = overlay_helpers
        renderers = [k for k in kids if k["name"].lower() == "qtwebengineprocess.exe"]
        gate.check("web.six_visible_pages_have_six_html_pages_all_ok", len([p for p in report["pages"] if p.get("ok")]) == 6,
                   f"ok={[p['key'] for p in report['pages'] if p.get('ok')]}")
        gate.check("web.renderer_processes_alive_after_all_pages", snap.get("alive") and not snap.get("hung") and len(renderers) >= 1,
                   f"renderers={len(renderers)} childCount={snap.get('childCount')} rss={snap.get('rssBytes')}")
        gate.check("web.only_one_visible_top_level_window_no_dialog", len(top_windows) == 1 and APP_TITLE in top_windows[0]["title"],
                   f"windows={[(w['title'], w['class']) for w in top_windows]}")
        report["limitations"] = {
            "jsConsole": "NOT_CAPTURED: windowed production exe exposes no console/CDP; no remote debugging flag was added.",
            "F5": "NOT_PRESSED: starts daily task and attempts UAC elevation at ordinary integrity.",
            "F6": "NOT_PRESSED: starts dry-run task; task buttons are outside read-only smoke authorization.",
            "realGame": "NOT_VERIFIED unless game_readonly_probe observed a running client; none was launched by this tool.",
            "F8": "WINDOW_DIRECTED_ONLY: F8 was posted as WM_KEYDOWN/WM_KEYUP to our isolated-desktop top-level window, which exercises the app's in-window F8 key path. Global RegisterHotKey delivery / a physical keyboard was not exercised. An idle dispatch logs '当前没有运行中的任务' at warn level, which is counted as the expected F8 receipt.",
            "capture": "PrintWindow(PW_RENDERFULLCONTENT) into an off-screen DIB only; no screen grab. Blank frames are classified app_not_repainted; API/GDI failures capture_failed.",
            "isolation": "The app ran on its own never-activated WinSta0 desktop; UIA patterns and window-directed messages target only that window. The user desktop was sampled read-only for foreground/cursor/z-order.",
        }
    except Exception as exc:
        report.update(status="ERROR", error=repr(exc), traceback=traceback.format_exc())
        gate.check("web.stage_completed", False, repr(exc))
        print(report["traceback"], flush=True)
    finally:
        report["cleanup"] = sess.stop()
        try:
            report["runtimeChanges"] = collect_runtime_outputs(app_dir, bundle, out)
        except Exception as exc:
            report["runtimeChangesError"] = repr(exc)
        if not getattr(run_web, "keep", False):
            rmtree_retry(ev_dir / "_staging" / "web")
    web_checks = [c for c in gate.checks if c["name"].startswith("web.")]
    report.setdefault("status", "PASS" if web_checks and all(c["ok"] for c in web_checks) else "FAIL")
    write_json(out / "web_report.json", report)
    return report


# ---------------------------------------------------------------------------
# Stage: long stability / soak
# ---------------------------------------------------------------------------
def run_soak(app_dir: Path, exe: Path, ev_dir: Path, gate: Gate, app_manifest: dict,
             target_seconds: float, dwell_seconds: float, sample_seconds: float = 5.0,
             monitor: "DesktopSafetyMonitor | None" = None) -> dict:
    out = ev_dir / "soak"
    out.mkdir(parents=True, exist_ok=True)
    level = app_manifest.get("requestedExecutionLevel")
    if level == "requireAdministrator" and not is_elevated():
        report = {"stage": "soak", "status": "BLOCKED_UAC_NOT_TESTED", "reason": "requireAdministrator manifest in non-elevated session"}
        write_json(out / "soak_report.json", report)
        return report
    screens = out / "screenshots"
    events_path = out / "soak_events.jsonl"
    samples_path = out / "soak_samples.jsonl"
    for p in (events_path, samples_path):
        if p.exists():
            p.unlink()
    progress_path = out / "progress.json"
    bundle, cwd = stage_copy(app_dir, ev_dir, "soak")
    sess = AppSession(bundle / EXE_NAME, cwd, "soak", out, monitor=monitor)
    report = {"stage": "soak", "plannedSeconds": target_seconds, "dwellSeconds": dwell_seconds,
              "sampleSeconds": sample_seconds, "sp_web_ui": "all", "hostContextElevated": is_elevated(),
              "hostStartedAt": now_iso(), "eventsFile": "soak_events.jsonl", "samplesFile": "soak_samples.jsonl",
              "safetyModel": "isolated_desktop_uia_printwindow"}
    failures, visits, theme_events, samples, f8_events = [], [], [], [], []
    started = time.monotonic()
    final_theme_counts = Counter()
    last_warn = last_err = None
    mid_f8_done = False
    f8_confirmed_idle_warnings = 0
    last_sample_mono = None

    def log_event(ev):
        ev = {"wall": now_iso(), "elapsed": round(time.monotonic() - started, 3), **ev}
        append_jsonl(events_path, ev)
        return ev

    def progress(status):
        write_json(progress_path, {"status": status, "updatedAt": now_iso(), "elapsedSeconds": round(time.monotonic() - started, 2),
                                   "targetSeconds": target_seconds, "cycles": report.get("cyclesCompleted", 0),
                                   "visits": len([v for v in visits if v.get("ok")]), "visitsTotal": len(visits),
                                   "failures": len(failures), "pid": sess.pid})

    def sample(force=False):
        nonlocal last_sample_mono
        nowm = time.monotonic()
        if not force and last_sample_mono is not None and nowm - last_sample_mono < sample_seconds:
            return None
        last_sample_mono = nowm
        snap = sess.process_snapshot()
        snap["elapsedSeconds"] = round(nowm - started, 3)
        samples.append(snap)
        append_jsonl(samples_path, snap)
        return snap

    try:
        start = sess.start(timeout=40.0)
        if monitor is not None:
            monitor.track_pid(sess.pid)
        report["launch"] = start
        report["isolatedDesktop"] = start.get("isolatedDesktop")
        ok, sec, docs = wait_document(sess.ui, PAGES[0]["doc"], timeout=40.0)
        report["firstDocumentSeconds"] = sec
        if not ok:
            raise RuntimeError(f"initial HTML overview did not appear: {docs!r}")
        time.sleep(1.0)
        sample(force=True)
        log_event({"type": "launch", "pid": sess.pid, "firstDocumentSeconds": sec})
        progress("running")
        try:
            report["initialScreenshot"] = take_screenshot(sess.hwnd, screens / "cycle00_overview_dark.png")
        except Exception as exc:
            report["initialScreenshotError"] = repr(exc)
            report["initialScreenshotErrorClass"] = getattr(exc, "classification", type(exc).__name__)
            report["initialCaptureStatus"] = getattr(exc, "coarse", "capture_failed")
        cycle = 0
        while time.monotonic() - started < target_seconds:
            cycle += 1
            target_theme = "light" if cycle % 2 == 1 else "dark"
            current = read_theme(bundle) or "dark"
            if current != target_theme:
                want_label = "白天" if target_theme == "light" else "黑夜"
                tels, tnames, _, _ = sess.ui.summary()
                btn = find_button(tels, want_label)
                cl = uia_activate_owned(sess.ui, btn, f"theme -> {want_label}")
                saved_ok = wait_theme(bundle, target_theme, timeout=10.0) if cl.get("ok") else False
                ev = log_event({"type": "theme", "cycle": cycle, "want": target_theme,
                                "click": {k: v for k, v in cl.items() if k != "wrapper"},
                                "saved": saved_ok, "configNow": read_theme(bundle)})
                theme_events.append(ev)
                if not (cl.get("ok") and saved_ok):
                    failures.append({"kind": "theme_toggle", "cycle": cycle, "detail": ev})
            offset = (cycle - 1) % len(PAGES)
            order = PAGES[offset:] + PAGES[:offset]
            for pg in order:
                if time.monotonic() - started >= target_seconds:
                    break
                rec = {"cycle": cycle, "elapsed": round(time.monotonic() - started, 3), "theme": target_theme, "key": pg["key"]}
                if not sess.alive():
                    rec.update(ok=False, error="main process not alive before visit")
                    visits.append(rec); failures.append({"kind": "process_dead", **rec}); log_event({"type": "visit", **rec}); break
                if sess.hung():
                    rec.update(ok=False, error="main window hung before visit")
                    visits.append(rec); failures.append({"kind": "hung", **rec}); log_event({"type": "visit", **rec}); continue
                accepted = False
                got = False; sec = None; click = None; docs = None
                shot = None; shot_err = None
                attempts = []
                fname = screens / f"cycle{cycle:03d}_{pg['key']}_{target_theme}.png"
                for attempt in range(15):
                    els, names, types, docs = sess.ui.summary()
                    nav_el = next((e for e in els if e["type"] == "CheckBox" and pg["nav"] in e["name"]), None)
                    click = uia_activate_owned(sess.ui, nav_el, f"nav -> {pg['nav']} (cycle {cycle}, attempt {attempt + 1})")
                    if not click.get("ok"):
                        attempts.append({"attempt": attempt + 1, "clickOk": False, "error": click.get("error"),
                                         "actionPattern": click.get("patternUsed")})
                        time.sleep(0.8)
                        continue
                    got, sec, docs = wait_document(sess.ui, pg["doc"], timeout=15.0)
                    if not got:
                        attempts.append({"attempt": attempt + 1, "clickOk": True, "documentSeen": False,
                                         "actionPattern": click.get("patternUsed"),
                                         "documents": docs if isinstance(docs, list) else repr(docs)})
                        time.sleep(0.6)
                        continue
                    # Stable DOM/accessibility state before taking the evidence screenshot.
                    ready, els, names, types, docs, detail = wait_page_stable(sess.ui, pg, timeout=12.0)
                    if not ready:
                        attempts.append({"attempt": attempt + 1, "clickOk": True, "documentSeen": True, "stableReady": False, "detail": detail})
                        time.sleep(0.6)
                        continue
                    time.sleep(0.35)
                    shot = None; shot_err = None
                    capture_status = "not_attempted"; capture_class = None
                    deadline = time.monotonic() + 6.0
                    while time.monotonic() < deadline:
                        try:
                            shot = take_screenshot(sess.hwnd, fname)
                            capture_status = "ok"; capture_class = "frame_rendered"
                        except Exception as exc:
                            shot = None
                            shot_err = repr(exc)
                            capture_class = getattr(exc, "classification", type(exc).__name__)
                            capture_status = getattr(exc, "coarse", "capture_failed")
                            time.sleep(0.3)
                            continue
                        if (target_theme == "light" and shot["mean"] > 100.0) or (target_theme == "dark" and shot["mean"] < 80.0):
                            break
                        capture_status = "app_not_repainted"
                        capture_class = "frame_stale_or_wrong_theme"
                        time.sleep(0.35)
                    # Post-screenshot state must STILL be the expected page. This rejects a stale capture
                    # left over from an in-flight repaint (e.g. logs briefly reverting to settings).
                    els, names, types, docs = sess.ui.summary()
                    final_ok, detail_after = page_ready_detail(els, names, pg)
                    still_doc = pg["doc"] in docs
                    bright_ok = bool(shot is not None and ((target_theme == "light" and shot["mean"] > 100.0) or (target_theme == "dark" and shot["mean"] < 80.0)))
                    if final_ok and still_doc and bright_ok and shot is not None and shot.get("maxStd", 0) > 3.0:
                        attempts.append({"attempt": attempt + 1, "clickOk": True, "documentSeen": True, "stableReady": True,
                                         "actionPattern": click.get("patternUsed"), "captureStatus": "ok",
                                         "postScreenshotPage": True, "postScreenshotDocument": True, "brightnessMatchesTheme": True})
                        accepted = True
                        break
                    if shot is None and capture_status == "ok":
                        capture_status = "app_not_repainted" if final_ok and still_doc else "capture_failed"
                    elif shot is not None and not bright_ok:
                        capture_status = "app_not_repainted"; capture_class = "frame_stale_or_wrong_theme"
                    attempts.append({"attempt": attempt + 1, "clickOk": True, "documentSeen": True, "stableReady": True,
                                     "actionPattern": click.get("patternUsed"),
                                     "captureStatus": capture_status, "captureClass": capture_class,
                                     "postScreenshotPage": bool(final_ok), "postScreenshotDocument": bool(still_doc),
                                     "detailAfterScreenshot": detail_after,
                                     "documentsAfterScreenshot": docs if isinstance(docs, list) else repr(docs),
                                     "screenshotMean": (shot or {}).get("mean"), "screenshotError": shot_err})
                    shot = None
                    shot_err = None
                    time.sleep(0.6)
                rec["loadSeconds"] = sec
                rec["documents"] = docs if isinstance(docs, list) else [str(docs)]
                rec["clickOk"] = bool(click and click.get("ok"))
                rec["attempts"] = attempts
                rec["firstAttemptAccepted"] = bool(accepted and len(attempts) == 1)
                if not accepted or shot is None:
                    rec.update(ok=False, error="page did not remain a stable complete render after retries",
                               markerPresence={m: any(m in n for n in names) for m in pg["markers"]})
                    visits.append(rec)
                    failures.append({"kind": "visit_not_accepted", "cycle": cycle, "key": pg["key"], "theme": target_theme, "attempts": attempts})
                    log_event({"type": "visit", **rec})
                    continue
                if not mid_f8_done and pg["key"] == "logs" and (time.monotonic() - started) >= target_seconds / 2.0:
                    mid_f8_done = True
                    els, names, types, docs = wait_log_counters(sess.ui, timeout=8.0)
                    before_info = classify_log_warnings(names, expected_f8_idle=f8_confirmed_idle_warnings)
                    f = {"cycle": cycle, "elapsed": round(time.monotonic() - started, 3), "sent": False,
                         "inputChannel": "window-directed PostMessage only; no system keyboard input",
                         "beforeF8": before_info, "idleStopWarningLinesBefore": count_idle_stop_warnings(names)}
                    post = post_f8_key_to_window(sess.hwnd)
                    f.update(post)
                    if post.get("sent"):
                        receipt, receipt_secs, (els, names, types, docs) = wait_idle_stop_receipt(sess.ui, f["idleStopWarningLinesBefore"], timeout=6.0)
                        f["receiptSeconds"] = receipt_secs
                        time.sleep(0.8)
                    els, names, types, docs = wait_log_counters(sess.ui, timeout=8.0)
                    idle_after = count_idle_stop_warnings(names)
                    f["idleStopWarningLinesAfter"] = idle_after
                    f["receivedTextPresent"] = bool(idle_after > f["idleStopWarningLinesBefore"])
                    f["receiptText"] = "当前没有运行中的任务"
                    if f["receivedTextPresent"]:
                        f8_confirmed_idle_warnings += 1
                    f["afterF8"] = classify_log_warnings(names, expected_f8_idle=f8_confirmed_idle_warnings)
                    f.update(f["afterF8"])
                    f["ok"] = bool(f.get("sent") and f.get("receivedTextPresent") and f.get("errorCount") == 0 and f.get("unexpectedWarningCount") == 0)
                    f8_events.append(f); log_event({"type": "F8", **f})
                    if not f["ok"]:
                        failures.append({"kind": "F8_not_received", **f})
                rec.update({
                    "ok": bool(accepted and shot is not None and sess.alive() and not sess.hung()),
                    "stableReady": True, "postScreenshotVerified": True,
                    "markersOk": all(any(m in n for n in names) for m in pg["markers"]),
                    "markerPresence": {m: any(m in n for n in names) for m in pg["markers"]},
                    "logCountersObserved": (uia_log_counts(names)[0] is not None and uia_log_counts(names)[1] is not None) if pg["key"] == "logs" else None,
                    "themeButtons": {"白天": find_button(els, "白天") is not None, "黑夜": find_button(els, "黑夜") is not None},
                    "themeGroup": any("界面外观 · 白天或黑夜" in n for n in names),
                    "fallbackPhrases": sorted({p for p in FALLBACK_PHRASES if any(p in n for n in names)}),
                    "screenshot": {k: v for k, v in (shot or {}).items() if k != "path"} | {"file": str(Path(shot["path"]).relative_to(out).as_posix()) if shot else None},
                    "screenshotError": shot_err, "alive": sess.alive(), "hung": sess.hung(),
                    "warningCount": None, "errorCount": None,
                })
                if pg["key"] == "logs":
                    cls = classify_log_warnings(names, expected_f8_idle=f8_confirmed_idle_warnings)
                    rec["warningCount"], rec["errorCount"] = cls["warningCount"], cls["errorCount"]
                    rec["knownEnvironmentWarnings"] = cls["knownEnvironmentWarnings"]
                    rec["f8IdleStopWarningLines"] = cls["f8IdleStopWarningLines"]
                    rec["expectedF8IdleStopWarnings"] = cls["expectedF8IdleStopWarnings"]
                    rec["unexpectedWarningCount"] = cls["unexpectedWarningCount"]
                    last_warn, last_err = cls["warningCount"], cls["errorCount"]
                    report["lastKnownEnvironmentWarnings"] = cls["knownEnvironmentWarnings"]
                    report["lastUnexpectedWarningCount"] = cls["unexpectedWarningCount"]
                    if cls["warningCount"] is None or cls["errorCount"] is None:
                        failures.append({"kind": "log_counters_not_observed", "cycle": cycle, **cls})
                        rec["ok"] = False
                    elif cls["unexpectedWarningCount"] > 0 or cls["errorCount"] not in (0,):
                        failures.append({"kind": "unexpected_log_warning_or_error", "cycle": cycle, **cls})
                        rec["ok"] = False
                if shot:
                    good_bright = (target_theme == "light" and shot["mean"] > 100.0) or (target_theme == "dark" and shot["mean"] < 80.0)
                    rec["brightnessMatchesTheme"] = good_bright
                else:
                    rec["brightnessMatchesTheme"] = False
                rec["ok"] = bool(rec["ok"] and rec["stableReady"] and rec["postScreenshotVerified"] and rec["markersOk"]
                                 and all(rec["themeButtons"].values()) and rec["themeGroup"]
                                 and not rec["fallbackPhrases"] and rec.get("brightnessMatchesTheme") and shot is not None and shot["maxStd"] > 3.0
                                 and (rec["logCountersObserved"] is not False))
                if not rec["ok"]:
                    failures.append({"kind": "visit_validation", "cycle": cycle, "key": pg["key"], "theme": target_theme,
                                     "markersOk": rec["markersOk"], "themeButtons": rec["themeButtons"], "fallback": rec["fallbackPhrases"],
                                     "brightnessMatchesTheme": rec.get("brightnessMatchesTheme"), "mean": (shot or {}).get("mean")})
                final_theme_counts[(target_theme, pg["key"])] += 1
                visits.append(rec)
                append_jsonl(events_path, {"wall": now_iso(), "elapsed": rec["elapsed"], "type": "visit", **rec})
                dwell_end = time.monotonic() + dwell_seconds
                while time.monotonic() < dwell_end and (time.monotonic() - started) < target_seconds:
                    remain = max(0.2, min(sample_seconds, dwell_end - time.monotonic(), target_seconds - (time.monotonic() - started)))
                    time.sleep(remain)
                    snap = sample()
                    if snap and not snap.get("alive"):
                        failures.append({"kind": "process_died", "cycle": cycle, "elapsed": snap["elapsedSeconds"]})
                        break
                sample(force=False)
                progress("running")
                if not sess.alive():
                    break
            if sess.alive():
                report["cyclesCompleted"] = cycle
                log_event({"type": "cycle_completed", "cycle": cycle})
                progress("running")
            else:
                break
        final_elapsed = round(time.monotonic() - started, 3)
        final_snap = sample(force=True)
        report["actualSeconds"] = final_elapsed
        report["targetMet"] = final_elapsed >= target_seconds
        report["finishedAt"] = now_iso()
        report["aliveAtEnd"] = sess.alive()
        report["hungAtEnd"] = sess.hung() if sess.alive() else None
        if not report["targetMet"]:
            failures.append({"kind": "target_not_met", "actual": final_elapsed, "target": target_seconds})
        if not report["aliveAtEnd"]:
            failures.append({"kind": "not_alive_at_end"})
        if report["hungAtEnd"]:
            failures.append({"kind": "hung_at_end"})
        report["finalConfigTheme"] = read_theme(bundle)
        expected_final_theme = "light" if (report.get("cyclesCompleted", 0) % 2 == 1) else "dark"
        report["expectedFinalTheme"] = expected_final_theme
        if report["cyclesCompleted"] and report["finalConfigTheme"] != expected_final_theme:
            failures.append({"kind": "final_theme_mismatch", "actual": report["finalConfigTheme"], "expected": expected_final_theme})
        report["lastObservedLogWarningCount"] = last_warn
        report["lastObservedLogErrorCount"] = last_err
        report["cyclesCompleted"] = report.get("cyclesCompleted", cycle if sess.alive() else cycle - 1)
        report["finalProcess"] = final_snap
        stats = {}
        for key in ("rssBytes", "privateBytes", "vmsBytes", "childrenRssBytes", "handles", "threads", "childCount"):
            vals = [s[key] for s in samples if isinstance(s.get(key), (int, float))]
            if vals:
                stats[key] = {"first": vals[0], "last": vals[-1], "min": min(vals), "max": max(vals),
                              "mean": round(sum(vals) / len(vals), 2), "deltaLastFirst": vals[-1] - vals[0]}
        for key, st in stats.items():
            st["trend"] = resource_trend(samples, key)
        report["resourceStats"] = stats
        def mb(stat, field):
            return round(stats.get(stat, {}).get(field, 0) / 1048576.0, 2)
        report["memoryMB"] = {
            "mainRssFirst": mb("rssBytes", "first"), "mainRssLast": mb("rssBytes", "last"),
            "mainRssMin": mb("rssBytes", "min"), "mainRssMax": mb("rssBytes", "max"), "mainRssMean": mb("rssBytes", "mean"),
            "childrenRssFirst": mb("childrenRssBytes", "first"), "childrenRssLast": mb("childrenRssBytes", "last"),
            "childrenRssMax": mb("childrenRssBytes", "max"),
            "privateFirstMB": mb("privateBytes", "first"), "privateLastMB": mb("privateBytes", "last"), "privateMaxMB": mb("privateBytes", "max"),
            "handlesFirst": stats.get("handles", {}).get("first"), "handlesLast": stats.get("handles", {}).get("last"), "handlesMax": stats.get("handles", {}).get("max"),
            "threadsFirst": stats.get("threads", {}).get("first"), "threadsLast": stats.get("threads", {}).get("last"), "threadsMax": stats.get("threads", {}).get("max"),
            "childCountFirst": stats.get("childCount", {}).get("first"), "childCountLast": stats.get("childCount", {}).get("last"), "childCountMax": stats.get("childCount", {}).get("max"),
        }
        report["sampleCount"] = len(samples)
        report["samplesAlive"] = sum(1 for s in samples if s.get("alive"))
        report["samplesHung"] = sum(1 for s in samples if s.get("hung"))
        good_visits = [v for v in visits if v.get("ok")]
        report["visitsTotal"] = len(visits)
        report["visitsOk"] = len(good_visits)
        report["visitsByThemePage"] = {f"{k[0]}:{k[1]}": v for k, v in sorted(final_theme_counts.items())}
        report["themeToggles"] = [{k: v for k, v in e.items() if k != "click"} | {"clickOk": (e.get("click") or {}).get("ok")} for e in theme_events]
        report["f8Events"] = f8_events
        report["failures"] = failures
        report["allPassed"] = bool(not failures and report["targetMet"] and report["aliveAtEnd"] and not report["hungAtEnd"] and report["visitsTotal"] > 0)
        report["wallDurationSeconds"] = round(time.monotonic() - started, 3)
        report["limitations"] = ["JS console not captured; app log/UIA/screenshot used.",
                                 "Memory trend over finite soak is not a proof of no leaks; raw samples retained for lead review.",
                                 "F8 is window-directed PostMessage only (in-window key path); the idle path logs warning '当前没有运行中的任务', counted as the expected receipt. Global RegisterHotKey delivery was not exercised.",
                                 "Screenshots are PrintWindow(PW_RENDERFULLCONTENT) of the isolated-desktop window only; blank frames are classified app_not_repainted vs capture_failed."]
    except Exception as exc:
        report.update(error=repr(exc), traceback=traceback.format_exc(), failures=failures + [{"kind": "exception", "error": repr(exc)}])
        report["actualSeconds"] = round(time.monotonic() - started, 3)
        print(report["traceback"], flush=True)
    finally:
        try:
            report["runtimeChanges"] = collect_runtime_outputs(app_dir, bundle, out)
        except Exception as exc:
            report["runtimeChangesError"] = repr(exc)
        report["cleanup"] = sess.stop()
        if not getattr(run_soak, "keep", False):
            rmtree_retry(ev_dir / "_staging" / "soak")
        report["status"] = "PASS" if report.get("allPassed") else "FAIL"
        progress(report["status"])
    write_json(out / "soak_report.json", report)
    gate.check("soak.completed_target_without_crash_or_hang", bool(report.get("targetMet") and report.get("aliveAtEnd") and not report.get("hungAtEnd")), f"actual={report.get('actualSeconds')}s planned={target_seconds}s")
    gate.check("soak.all_page_theme_visits_valid", bool(report.get("allPassed")), f"ok visits={report.get('visitsOk')}/{report.get('visitsTotal')} failures={len(report.get('failures', []))}")
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def compact_safety_summary(m: dict) -> dict:
    keys = ("schema", "at", "startedAt", "durationSeconds", "monitorIntervalSeconds", "controllerPid", "trackedRootPids",
            "baselineError", "baselineForegroundIsExternal", "sampleCount", "monitorErrors", "baselineForegroundHwnd",
            "foregroundStable", "foregroundChanges", "foregroundEverOwnedByHarnessSamples", "ownWindowsOnUserDesktopSamples",
            "ownWindowsOnUserDesktopSeen", "ownTopmostWindowSamples", "ownTopmostWindowSeen", "noOwnWindowOnUserDesktop",
            "foregroundNeverHarnessOrApp", "cursorStable", "cursorPositions", "cursorChangeEvents", "zorderStable",
            "zorderTopWindowCount", "note")
    out = {k: m.get(k) for k in keys if k in m}
    base = m.get("baseline") or {}
    last = m.get("lastSample") or {}
    out["baselineForeground"] = base.get("foreground")
    out["baselineCursor"] = base.get("cursor")
    out["finalForeground"] = last.get("foreground")
    out["finalCursor"] = last.get("cursor")
    out["baselineTopZOrder"] = [{k: w.get(k) for k in ("hwnd", "pid", "process", "title", "class", "topmost", "cloaked")} for w in (base.get("zorderTop") or [])[:12]]
    out["finalTopZOrder"] = [{k: w.get(k) for k in ("hwnd", "pid", "process", "title", "class", "topmost", "cloaked")} for w in (last.get("zorderTop") or [])[:12]]
    out["monitorFile"] = "safety/desktop_monitor.jsonl"
    out["summaryFile"] = "safety/safety_summary.json"
    return out


def finalize_desktop_safety(gate: Gate, monitor: "DesktopSafetyMonitor | None", summary: dict, add_checks: bool = True):
    """Stop the read-only user-desktop monitor and (optionally) add its safety gates."""
    if monitor is None:
        return None
    m = monitor.finish()
    summary["desktopSafety"] = compact_safety_summary(m)
    summary["desktopSafety"]["cursorChanges"] = m.get("cursorChanges")
    summary["desktopSafety"]["zorderChangeEvents"] = m.get("zorderChangeEvents")
    if add_checks:
        gate.check("safety.baseline_foreground_is_external_not_harness", bool(m.get("baselineForegroundIsExternal")),
                   str(m.get("baselineError") or (m.get("baseline") or {}).get("foreground")))
        gate.check("safety.user_foreground_never_became_harness_or_app", bool(m.get("foregroundNeverHarnessOrApp")),
                   f"samples={m.get('sampleCount')} ownedForegroundSamples={m.get('foregroundEverOwnedByHarnessSamples', m.get('foregroundOwnedByHarnessSamples'))}")
        gate.check("safety.no_harness_or_app_window_on_user_desktop", bool(m.get("noOwnWindowOnUserDesktop")),
                   f"ownWindowSamples={m.get('ownWindowsOnUserDesktopSamples')} ownTopmostSamples={m.get('ownTopmostWindowSamples')}")
        gate.check("safety.user_foreground_unchanged_throughout", bool(m.get("foregroundStable")),
                   f"baselineHwnd={m.get('baselineForegroundHwnd')} changes={len(m.get('foregroundChanges') or [])} of {m.get('sampleCount')} samples")
        gate.check("safety.desktop_monitor_covered_whole_run", bool((m.get("sampleCount") or 0) > 0 and not m.get("monitorErrors")),
                   f"samples={m.get('sampleCount')} errors={m.get('monitorErrors')} interval={m.get('monitorIntervalSeconds')}s cursorStable={m.get('cursorStable')} zorderStable={m.get('zorderStable')}")
    return m


def main(argv=None) -> int:
    enable_dpi_awareness()
    ap = argparse.ArgumentParser(description="Real packaged-exe acceptance for CSP (isolated copies on a separate never-activated desktop; UI Automation patterns + PrintWindow + window-directed F8; read-only user-desktop monitor).")
    ap.add_argument("--app-dir", required=True, help="one-folder packaged directory containing ConvenientSilverPalace.exe, or the exe path")
    ap.add_argument("--evidence-dir", required=True, help="directory for all evidence/staging (must be outside app-dir)")
    ap.add_argument("--profile", choices=["audit", "short", "long"], default="short",
                    help="audit=static only; short=static+native+web+game probe+brief soak; long=same with extended soak")
    ap.add_argument("--soak-minutes", type=float, default=30.0, help="long profile soak target in minutes (default 30)")
    ap.add_argument("--short-soak-seconds", type=float, default=75.0, help="short profile soak target in seconds (default 75)")
    ap.add_argument("--soak-dwell", type=float, default=10.0, help="seconds to hold each page before next switch (soak)")
    ap.add_argument("--sample-seconds", type=float, default=5.0, help="process resource sampling interval during soak")
    ap.add_argument("--keep-staging", action="store_true", help="keep the copied bundle under evidence/_staging after each stage (large)")
    args = ap.parse_args(argv)
    app_dir, exe = locate_app(args.app_dir)
    ev_dir = Path(args.evidence_dir).expanduser().resolve()
    if ev_dir == app_dir or app_dir in ev_dir.parents or ev_dir in app_dir.parents:
        print("ERROR: --evidence-dir must not contain, equal, or be inside --app-dir", file=sys.stderr)
        return 2
    ev_dir.mkdir(parents=True, exist_ok=True)
    run_native.keep = run_web.keep = run_soak.keep = bool(args.keep_staging)
    gate = Gate()
    started_main = time.monotonic()
    summary = {"tool": "tools/test_packaged_acceptance.py", "schema": 1, "startedAt": now_iso(), "profile": args.profile,
               "appDir": str(app_dir), "exe": str(exe), "evidenceDir": str(ev_dir),
               "python": sys.executable, "controllerElevated": is_elevated(), "platform": sys.platform,
               "arguments": vars(args), "unverified": [], "limitations": [],
               "safetyModel": "isolated_desktop_uia_printwindow",
               "interaction": "UIA Invoke/Toggle patterns only; PrintWindow(PW_RENDERFULLCONTENT) pixels; window-directed PostMessage F8; read-only user-desktop monitor"}
    monitor = None
    monitor_finalized = False
    baseline_ok = True
    if args.profile != "audit":
        monitor = DesktopSafetyMonitor(ev_dir)
        baseline_ok = monitor.start()
        summary["desktopSafetyBaseline"] = monitor.baseline
        print(f"[safety] user desktop foreground at start: {monitor.baseline.get('foreground') if monitor.baseline else None} "
              f"cursor={monitor.baseline.get('cursor') if monitor.baseline else None} ok={baseline_ok}", flush=True)
    exit_code = 2
    try:
        static = static_audit(app_dir, exe, ev_dir, gate)
        summary["static"] = {"report": "static/static_audit.json", "exe": static["exe"], "bundle": static["bundle"],
                             "manifest": static["manifest"], "actualAdminRuntime": static["actualAdminRuntime"],
                             "webCount": static["web"]["count"], "forbiddenFound": static["forbiddenFound"],
                             "inventory": static["inventory"]}
        if static["actualAdminRuntime"]["status"] == "NOT_TESTED__would_require_interactive_UAC_consent":
            summary["unverified"].append("Administrator-context actual runtime launch: manifest verified requireAdministrator, but non-elevated/UAC interactive consent was not safely automatable.")
        if args.profile == "audit":
            summary["runtimeStagesRun"] = []
            exit_code = 0 if not gate.failed else 2
        elif static["manifest"].get("requestedExecutionLevel") == "requireAdministrator" and not is_elevated():
            summary["runtimeStagesRun"] = []
            summary["blocked"] = "Runtime profiles require elevation for requireAdministrator manifest; refusing to trigger/confirm UAC."
            exit_code = 3
        elif not baseline_ok:
            gate.check("safety.baseline_foreground_is_external_not_harness", False, monitor.baseline_error if monitor else "monitor unavailable")
            summary["runtimeStagesRun"] = []
            summary["safetyBlocked"] = (monitor.baseline_error if monitor else "monitor unavailable") + "; refusing to launch the packaged app"
            exit_code = 2
        else:
            gate.check("safety.baseline_foreground_is_external_not_harness", True,
                       f"foreground={monitor.baseline.get('foreground') if monitor else None} cursor={monitor.baseline.get('cursor') if monitor else None}")
            game = game_readonly_probe(ev_dir)
            summary["gameReadonly"] = game
            if not game["realGameRunningObserved"]:
                summary["unverified"].append("Real game connected-state recognition by packaged exe: real client was not running; no task was run.")
            summary["runtimeStagesRun"] = ["native", "web"]
            native = run_native(app_dir, exe, ev_dir, gate, static["manifest"], monitor=monitor)
            summary["native"] = {"status": native.get("status"), "report": "native/native_report.json"}
            web = run_web(app_dir, exe, ev_dir, gate, static["manifest"], monitor=monitor)
            summary["web"] = {"status": web.get("status"), "report": "web/web_report.json"}
            target = args.short_soak_seconds if args.profile == "short" else args.soak_minutes * 60.0
            soak = run_soak(app_dir, exe, ev_dir, gate, static["manifest"], target, args.soak_dwell, args.sample_seconds,
                            monitor=monitor)
            summary["runtimeStagesRun"].append("soak")
            summary["soak"] = {"status": soak.get("status"), "report": "soak/soak_report.json",
                               "actualSeconds": soak.get("actualSeconds"), "plannedSeconds": target,
                               "targetMet": soak.get("targetMet"), "allPassed": soak.get("allPassed"),
                               "cyclesCompleted": soak.get("cyclesCompleted"), "visitsOk": soak.get("visitsOk"),
                               "visitsTotal": soak.get("visitsTotal"), "sampleCount": soak.get("sampleCount"),
                               "samplesAlive": soak.get("samplesAlive"), "samplesHung": soak.get("samplesHung"),
                               "memoryMB": soak.get("memoryMB"), "failures": soak.get("failures")}
            summary["unverified"].extend([
                "Native F5/F6 task hotkeys were not pressed (F5 starts daily and requests UAC; F6 starts dry-run task).",
                "Daily/gacha/battle/account-mutating real-game tasks were not run (not authorized).",
                "JavaScript console errors were not captured (no console/CDP in production packaged run).",
                "Global F8 RegisterHotKey delivery was not exercised; only window-directed F8 to our isolated-desktop window (app's in-window key path) was tested.",
            ])
            if static["manifest"].get("requestedExecutionLevel") == "asInvoker":
                summary["limitations"].append("This packaged artifact is asInvoker; runtime stages exercised ordinary/current-integrity context only, not administrator context.")
            summary["limitations"].append("Long memory trend is evidence over the observed window only, not a formal no-leak proof.")
            summary["limitations"].append("App windows exist only on the harness-created isolated desktop; they never appear on the user's desktop. Pixel capture uses PrintWindow(PW_RENDERFULLCONTENT); plain PrintWindow(0) is all-black for this build and is not used.")
            finalize_desktop_safety(gate, monitor, summary, add_checks=True)
            monitor_finalized = True
            exit_code = 2 if gate.failed else 0
        summary["checks"] = gate.checks
        summary["failedChecks"] = [c for c in gate.checks if not c["ok"]]
        summary["verdict"] = "PASS" if exit_code == 0 else ("BLOCKED" if exit_code == 3 else "FAIL")
    except Exception as exc:
        tb = traceback.format_exc()
        summary["fatalError"] = repr(exc)
        summary["traceback"] = tb
        summary["verdict"] = "FAIL"
        print(tb, file=sys.stderr, flush=True)
        exit_code = 2
    finally:
        if monitor is not None and not monitor_finalized:
            try:
                finalize_desktop_safety(gate, monitor, summary, add_checks=False)
            except Exception as exc:
                summary["desktopSafetyError"] = repr(exc)
        summary["finishedAt"] = now_iso()
        summary["elapsedSeconds"] = round(time.monotonic() - started_main, 2)
        summary["exitCode"] = exit_code
        write_json(ev_dir / "summary.json", summary)
        print(f"VERDICT {summary.get('verdict')} exit={exit_code} evidence={ev_dir}", flush=True)
    return exit_code


if __name__ == "__main__":
    import win32gui
    sys.exit(main())
