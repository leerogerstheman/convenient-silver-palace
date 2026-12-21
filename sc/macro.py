"""Keyboard/mouse macro recorder & player — used for 锄大地 style routes.

Records key state changes and mouse deltas against the game, then replays them
with the original timing. Far more reliable than guessing a 3D route.
"""
from __future__ import annotations

import json
import os
import time

from . import stop as _stop
from . import w32

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC_DIR = os.path.join(ROOT, "records")

TRACK_KEYS = ["w", "a", "s", "d", "shift", "space", "ctrl", "tab", "v", "f", "e", "q", "r", "alt"]
VK = {"w": 0x57, "a": 0x41, "s": 0x53, "d": 0x44, "shift": 0x10, "space": 0x20,
      "ctrl": 0x11, "tab": 0x09, "v": 0x56, "f": 0x46, "e": 0x45, "q": 0x51,
      "r": 0x52, "alt": 0x12}
VK_LBUTTON, VK_RBUTTON = 0x01, 0x02


def _down(vk: int) -> bool:
    return bool(w32.user32.GetAsyncKeyState(vk) & 0x8000)


class Recorder:
    def __init__(self, poll: float = 0.02):
        self.poll = poll
        self.events: list[dict] = []
        self.t0 = 0.0

    def record(self, duration: float = 300.0, stop_vk: int = 0x78) -> list[dict]:  # F9
        print("REC: 开始录制（F9 停止）。正常跑你的路线。", flush=True)
        self.t0 = time.time()
        last_pos = w32.cursor_pos()
        state = {k: False for k in TRACK_KEYS}
        state["lmb"] = state["rmb"] = False
        acc_dx = acc_dy = 0
        last_flush = time.time()
        while time.time() - self.t0 < duration:
            if _down(stop_vk):
                break
            if _stop.is_set():
                print("REC: 收到停止请求，结束录制", flush=True)
                break
            now = time.time() - self.t0
            for k, vk in VK.items():
                cur = _down(vk)
                if cur != state[k]:
                    state[k] = cur
                    self.events.append({"t": round(now, 3), "k": k, "down": cur})
            for name, vk in (("lmb", VK_LBUTTON), ("rmb", VK_RBUTTON)):
                cur = _down(vk)
                if cur != state[name]:
                    state[name] = cur
                    self.events.append({"t": round(now, 3), "b": name, "down": cur})
            p = w32.cursor_pos()
            acc_dx += p.x - last_pos.x
            acc_dy += p.y - last_pos.y
            last_pos = p
            if (acc_dx or acc_dy) and time.time() - last_flush >= 0.05:
                self.events.append({"t": round(now, 3), "m": [acc_dx, acc_dy]})
                acc_dx = acc_dy = 0
                last_flush = time.time()
            time.sleep(self.poll)
        # release everything at the end
        for k, cur in state.items():
            if cur:
                if k in ("lmb", "rmb"):
                    self.events.append({"t": round(time.time() - self.t0, 3), "b": k, "down": False})
                else:
                    self.events.append({"t": round(time.time() - self.t0, 3), "k": k, "down": False})
        print(f"REC: 结束，{len(self.events)} 个事件，{time.time()-self.t0:.1f}s", flush=True)
        return self.events

    def save(self, name: str | None = None) -> str:
        os.makedirs(REC_DIR, exist_ok=True)
        name = name or time.strftime("route_%Y%m%d_%H%M%S")
        path = os.path.join(REC_DIR, name + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "events": self.events}, f)
        return path


def load(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["events"]


def play(events: list[dict], speed: float = 1.0, stop_vk: int = 0x78) -> None:
    print(f"PLAY: {len(events)} 个事件，speed={speed}", flush=True)
    t0 = time.time()
    held: set[str] = set()
    for ev in events:
        if _stop.is_set():
            print("PLAY: 收到停止请求，中断回放", flush=True)
            break
        target = ev["t"] / max(0.2, speed)
        wait = target - (time.time() - t0)
        if wait > 0:
            time.sleep(wait)
        if _down(stop_vk):
            print("PLAY: 被 F9 中断", flush=True)
            break
        if "k" in ev:
            k = ev["k"]
            if ev["down"]:
                w32.key_down(k)
                held.add(k)
            else:
                w32.key_up(k)
                held.discard(k)
        elif "b" in ev:
            if ev["down"]:
                w32.mouse_down("left" if ev["b"] == "lmb" else "right")
            else:
                w32.mouse_up("left" if ev["b"] == "lmb" else "right")
        elif "m" in ev:
            w32.move_rel(int(ev["m"][0]), int(ev["m"][1]))
    for k in list(held):
        w32.key_up(k)
    print("PLAY: 完成", flush=True)


def latest() -> str | None:
    if not os.path.isdir(REC_DIR):
        return None
    files = [os.path.join(REC_DIR, f) for f in os.listdir(REC_DIR) if f.endswith(".json")]
    return max(files, key=os.path.getmtime) if files else None
