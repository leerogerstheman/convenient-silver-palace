"""Silver Palace game window driver: attach, capture, click in base coordinates."""
from __future__ import annotations

import os
import time

import cv2
import numpy as np

from . import stop as _stop
from . import w32
from .vision import TemplateBank, imwrite

BASE_W, BASE_H = 1538, 870  # reference client size; all coords/templates use it
EXE = "SilverPalaceClient-Win64-Shipping.exe"
TITLE = "SilverPalace"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT_DIR = os.path.join(ROOT, "shots")


class Game:
    def __init__(self, exe: str = EXE, title: str = TITLE):
        self.exe = exe
        self.title = title
        self.hwnd = 0
        self.bank = TemplateBank()
        self._last_frame: np.ndarray | None = None
        self._last_raw: np.ndarray | None = None

    # ------------------------------------------------------------ attach
    def attach(self, timeout: float = 5.0) -> "Game":
        end = time.time() + timeout
        while time.time() < end:
            self.hwnd = w32.find_window(title_sub=self.title, exe=self.exe)
            if not self.hwnd:
                self.hwnd = w32.find_window(title_sub=self.title)
            if self.hwnd:
                return self
            time.sleep(0.3)
        raise RuntimeError(f"game window not found (exe={self.exe})")

    @property
    def alive(self) -> bool:
        return bool(self.hwnd) and bool(w32.user32.IsWindow(self.hwnd))

    def client(self) -> tuple[int, int, int, int]:
        return w32.client_rect(self.hwnd)

    def focus(self) -> bool:
        if not self.alive:
            self.attach()
        return w32.set_foreground(self.hwnd)

    def is_foreground(self) -> bool:
        return w32.is_foreground(self.hwnd)

    def ensure_foreground(self) -> None:
        """Keep global input aimed at the game, even after a focus-stealing popup.

        SendInput posts to whichever window is foreground.  If the user clicks
        another window mid-task, re-focusing here is much safer than silently
        typing/clicks into that window.  Already-foreground calls are a cheap
        Win32 check and do not steal focus back from anything.
        """
        if not self.alive:
            self.attach()
        if self.is_foreground():
            return
        if not self.focus():
            # set_foreground already retried with AttachThreadInput; do not
            # send any further keystrokes/clicks unless it now verifies.
            if self.is_foreground():
                return
            raise RuntimeError("无法把游戏窗口切到前台，已停止发送输入")

    def is_visible(self) -> bool:
        """True if the game (or an owned game-process window) is on top.

        Checking only ``root == main_hwnd`` produced false "occluded" results
        when the game showed its own popup/owned window over the client centre,
        and raw ctypes defaults truncated handles.  What matters for safety is
        that a different process is not the window receiving input at the
        client centre; windows belonging to the game process are still game UI.
        """
        if not self.alive:
            return False
        try:
            if not w32.user32.IsWindowVisible(self.hwnd) or w32.user32.IsIconic(self.hwnd):
                return False
            x, y, w, h = self.client()
            if w <= 0 or h <= 0:
                return False
            pt = w32.POINT(x + w // 2, y + h // 2)
            hwnd = int(w32.user32.WindowFromPoint(pt) or 0)
            if not hwnd:
                return False
            root = w32.window_root(hwnd)
            if not root:
                return False
            if root == int(self.hwnd):
                return True
            game_pid = w32.window_pid(self.hwnd)
            return bool(game_pid and w32.window_pid(root) == game_pid)
        except Exception:
            return False

    # ------------------------------------------------------------ capture
    def raw(self, focus: bool = True) -> np.ndarray:
        if focus:
            self.focus()
        x, y, w, h = self.client()
        img = w32.capture(x, y, w, h)
        self._last_raw = img
        return img

    def frame(self, focus: bool = True) -> np.ndarray:
        """Capture and normalize to BASE_W x BASE_H (BGR)."""
        img = self.raw(focus)
        if img.shape[1] != BASE_W or img.shape[0] != BASE_H:
            img = cv2.resize(img, (BASE_W, BASE_H), interpolation=cv2.INTER_AREA)
        self._last_frame = img
        return img

    def save(self, name: str, frame: np.ndarray | None = None, jpeg: bool = False,
             scale: float = 1.0, quality: int = 82) -> str:
        os.makedirs(SHOT_DIR, exist_ok=True)
        if jpeg:
            base = name
            for ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                if base.lower().endswith(ext):
                    base = base[:-len(ext)]
                    break
            path = os.path.join(SHOT_DIR, base + ".jpg")
            img = frame if frame is not None else self.frame()
            if scale and float(scale) != 1.0:
                img = cv2.resize(img, None, fx=float(scale), fy=float(scale),
                                 interpolation=cv2.INTER_AREA)
            try:
                from .shots_cleanup import mask_uid, uid_mask_enabled
                if uid_mask_enabled():
                    img = mask_uid(img)
            except Exception:
                pass
            cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
            return path
        path = os.path.join(SHOT_DIR, name if name.lower().endswith(".png") else name + ".png")
        img = frame if frame is not None else self.frame()
        try:
            from .shots_cleanup import mask_uid, uid_mask_enabled
            if uid_mask_enabled():
                img = mask_uid(img)
        except Exception:
            pass
        imwrite(path, img)
        return path

    # ------------------------------------------------------------ coords
    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        cx, cy, w, h = self.client()
        return int(round(cx + x * w / BASE_W)), int(round(cy + y * h / BASE_H))

    # ------------------------------------------------------------ input
    def click(self, x: float, y: float, button: str = "left", settle: float = 0.0) -> None:
        self.ensure_foreground()
        sx, sy = self.to_screen(x, y)
        w32.click(sx, sy, button)
        if settle:
            time.sleep(settle)

    def dclick(self, x: float, y: float, gap: float = 0.12, settle: float = 0.0) -> None:
        """双击（菜单九宫格格子需要双击才能打开）。"""
        self.click(x, y)
        time.sleep(gap)
        self.click(x, y)
        if settle:
            time.sleep(settle)

    def click_match(self, m, settle: float = 0.0) -> None:
        self.click(m.cx, m.cy, settle=settle)

    def move(self, x: float, y: float) -> None:
        self.ensure_foreground()
        sx, sy = self.to_screen(x, y)
        w32.move_mouse(sx, sy)

    def drag(self, x1: float, y1: float, x2: float, y2: float, duration: float = 0.4) -> None:
        self.ensure_foreground()
        sx1, sy1 = self.to_screen(x1, y1)
        sx2, sy2 = self.to_screen(x2, y2)
        w32.drag(sx1, sy1, sx2, sy2, duration)

    def scroll(self, x: float, y: float, notches: int) -> None:
        self.ensure_foreground()
        sx, sy = self.to_screen(x, y)
        w32.scroll(sx, sy, notches)

    def press(self, key: str, delay: float = 0.05) -> None:
        self.ensure_foreground()
        w32.press(key, delay)

    def key_down(self, key: str) -> None:
        self.ensure_foreground()
        w32.key_down(key)

    def key_up(self, key: str) -> None:
        self.ensure_foreground()
        w32.key_up(key)

    def type_text(self, text: str) -> None:
        self.ensure_foreground()
        w32.type_text(text)

    # ------------------------------------------------------------ matching
    def find(self, name: str, threshold: float = 0.82, frame: np.ndarray | None = None,
             region=None, scales=(1.0,)):
        f = frame if frame is not None else self.frame()
        return self.bank.find(f, name, threshold, region=region, scales=scales)

    def wait_for(self, name: str, timeout: float = 10.0, threshold: float = 0.82,
                 interval: float = 0.35, region=None, scales=(1.0,)):
        end = time.time() + timeout
        while time.time() < end:
            _stop.check()
            m = self.find(name, threshold, region=region, scales=scales)
            if m:
                return m
            time.sleep(interval)
        return None

    def wait_gone(self, name: str, timeout: float = 15.0, threshold: float = 0.82,
                  interval: float = 0.4) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            _stop.check()
            if not self.find(name, threshold):
                return True
            time.sleep(interval)
        return False
