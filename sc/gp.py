"""Virtual Xbox 360 gamepad backend (ViGEmBus) - works without elevation.

Gamepad input is not subject to UIPI, so it reaches the game even when the game
runs elevated and this process does not.
"""
from __future__ import annotations

import os
import sys
import time

_VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "vendor", "vgamepad-0.2.0")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

import vgamepad as vg  # noqa: E402

B = vg.XUSB_BUTTON
BUTTONS = {
    "a": B.XUSB_GAMEPAD_A, "b": B.XUSB_GAMEPAD_B, "x": B.XUSB_GAMEPAD_X, "y": B.XUSB_GAMEPAD_Y,
    "lb": B.XUSB_GAMEPAD_LEFT_SHOULDER, "rb": B.XUSB_GAMEPAD_RIGHT_SHOULDER,
    "start": B.XUSB_GAMEPAD_START, "back": B.XUSB_GAMEPAD_BACK,
    "ls": B.XUSB_GAMEPAD_LEFT_THUMB, "rs": B.XUSB_GAMEPAD_RIGHT_THUMB,
    "up": B.XUSB_GAMEPAD_DPAD_UP, "down": B.XUSB_GAMEPAD_DPAD_DOWN,
    "left": B.XUSB_GAMEPAD_DPAD_LEFT, "right": B.XUSB_GAMEPAD_DPAD_RIGHT,
}


class Pad:
    """进程内单例：ViGEm 每新建一个控制器就占一个新 XInput 槽位，游戏只认第一个。"""

    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            inst = super().__new__(cls)
            inst._initialized = False
            cls._instance = inst
        return cls._instance

    def __init__(self, settle: float = 0.05):
        if getattr(self, "_initialized", False):
            return
        self.pad = vg.VX360Gamepad()
        self.settle = settle
        time.sleep(0.3)
        self._initialized = True

    def press(self, name: str, duration: float = 0.08) -> None:
        btn = BUTTONS[name.lower()]
        self.pad.press_button(button=btn)
        self.pad.update()
        time.sleep(duration)
        self.pad.release_button(button=btn)
        self.pad.update()
        time.sleep(self.settle)

    def tap(self, name: str, times: int = 1, interval: float = 0.18) -> None:
        for _ in range(times):
            self.press(name)
            time.sleep(interval)

    def stick(self, x: float, y: float, duration: float = 0.15) -> None:
        """Left stick, x/y in [-1, 1]."""
        self.pad.left_joystick_float(x_value_float=x, y_value_float=y)
        self.pad.update()
        time.sleep(duration)
        self.pad.left_joystick_float(x_value_float=0.0, y_value_float=0.0)
        self.pad.update()
        time.sleep(self.settle)

    def right_stick(self, x: float, y: float, duration: float = 0.15) -> None:
        self.pad.right_joystick_float(x_value_float=x, y_value_float=y)
        self.pad.update()
        time.sleep(duration)
        self.pad.right_joystick_float(x_value_float=0.0, y_value_float=0.0)
        self.pad.update()
        time.sleep(self.settle)

    def trigger(self, side: str, value: float = 1.0, duration: float = 0.1) -> None:
        if side.lower() in ("lt", "left"):
            self.pad.left_trigger_float(value_float=value)
        else:
            self.pad.right_trigger_float(value_float=value)
        self.pad.update()
        time.sleep(duration)
        self.pad.left_trigger_float(value_float=0.0)
        self.pad.right_trigger_float(value_float=0.0)
        self.pad.update()
        time.sleep(self.settle)

    def reset(self) -> None:
        self.pad.reset()
        self.pad.update()
