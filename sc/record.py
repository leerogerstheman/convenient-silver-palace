"""Record a click/key macro against the game window and replay it later.

Recording polls the physical mouse button state (works while the game owns the
foreground), so no global hook is required and it stays reliable even when the
game runs elevated and this tool does too.
"""
from __future__ import annotations

import json
import os
import time

from . import w32
from .game import BASE_H, BASE_W, Game

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02


class Recorder:
    def __init__(self, game: Game, poll: float = 0.02):
        self.g = game
        self.poll = poll
        self.steps: list[dict] = []
        self._last_t = time.time()

    def _state(self) -> tuple[bool, bool]:
        l = bool(w32.user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        r = bool(w32.user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
        return l, r

    def record(self, duration: float = 600.0, stop_key: str = "f9",
               shot_every_click: bool = True, out_dir: str = "records") -> list[dict]:
        print("REC: 开始录制。正常玩你的每日流程，按 F9 结束。", flush=True)
        os.makedirs(out_dir, exist_ok=True)
        t0 = time.time()
        prev_l, prev_r = self._state()
        last_shot = None
        while time.time() - t0 < duration:
            if w32.user32.GetAsyncKeyState(0x78) & 0x8000:  # F9
                break
            l, r = self._state()
            now = time.time()
            if l and not prev_l:
                self._add_click("left", now, shot_every_click, out_dir)
            if r and not prev_r:
                self._add_click("right", now, shot_every_click, out_dir)
            prev_l, prev_r = l, r
            time.sleep(self.poll)
        print(f"REC: 结束，共 {len(self.steps)} 步", flush=True)
        return self.steps

    def _add_click(self, button: str, now: float, do_shot: bool, out_dir: str) -> None:
        x, y, w, h = self.g.client()
        cx, cy = w32.cursor_pos().x, w32.cursor_pos().y
        bx = (cx - x) * BASE_W / max(1, w)
        by = (cy - y) * BASE_H / max(1, h)
        delay = now - self._last_t
        self._last_t = now
        step = {"kind": "click", "button": button,
                "x": round(bx, 1), "y": round(by, 1), "delay": round(min(delay, 5.0), 2)}
        if do_shot:
            name = f"rec_{len(self.steps):03d}"
            path = self.g.save(os.path.join(out_dir, name))
            step["shot"] = os.path.relpath(path, os.getcwd())
        self.steps.append(step)
        print(f"  + click {button} ({bx:.0f},{by:.0f}) delay={step['delay']}", flush=True)


def save_flow(steps: list[dict], path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "steps": steps}, f, ensure_ascii=False, indent=1)
    print(f"已保存流程: {path} ({len(steps)} 步)")


def load_flow(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["steps"]


def replay(game: Game, steps: list[dict], speed: float = 1.0,
           verify: bool = True, verify_threshold: float = 0.86) -> None:
    from .vision import imread, diff_ratio
    import numpy as np

    print(f"REPLAY: {len(steps)} 步, speed={speed}, verify={verify}")
    for i, s in enumerate(steps):
        if s["kind"] == "click":
            delay = s.get("delay", 0.6) / max(0.2, speed)
            time.sleep(min(delay, 8.0))
            if verify and s.get("shot"):
                ref_path = s["shot"]
                if os.path.exists(ref_path):
                    cur = game.frame(focus=False)
                    ref = imread(ref_path)
                    d = diff_ratio(cur, ref)
                    if d > (1 - verify_threshold):
                        print(f"  [{i}] 画面不匹配 (diff={d:.3f}) -> 跳过该步 {ref_path}")
                        continue
            game.click(s["x"], s["y"], s.get("button", "left"))
            print(f"  [{i}] click ({s['x']},{s['y']})", flush=True)
        elif s["kind"] == "wait":
            time.sleep(s.get("seconds", 1.0))
        elif s["kind"] == "key":
            game.press(s["key"])
            print(f"  [{i}] key {s['key']}", flush=True)
    print("REPLAY: 完成")
