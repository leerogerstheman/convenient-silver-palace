"""管理员作业里用的「实时操作」helper：截图、OCR、点击、按键、手柄。

所有作业脚本（tools/job_*.py）都通过 sys.path 引入本项目，再 `from sc.live import Live`。
"""
from __future__ import annotations

import os
import time

import cv2

from sc import stop as _stop
from sc import w32
from sc.game import BASE_H, BASE_W, Game

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.path.join(ROOT, "shots")
SHOT = os.path.join(ROOT, "shots")


class Live:
    def __init__(self, focus: bool = True, game=None):
        self.g = game if game is not None else Game().attach()
        self._auto_focus = bool(focus)
        if focus:
            # Focus can be transiently stolen by launcher monitors/overlays.
            # set_foreground already retries; give visibility one short second
            # chance too before refusing input.
            ok = False
            visible = False
            for attempt in range(2):
                ok = bool(self.g.focus())
                # Never send global input if the game is covered by another
                # topmost window: SendInput/keys would go to that window.
                try:
                    visible = bool(self.g.is_visible()) if hasattr(self.g, "is_visible") else True
                except Exception:  # noqa: BLE001
                    visible = True
                if ok and visible:
                    break
                if attempt == 0:
                    time.sleep(0.15)
            if not ok or not visible:
                raise RuntimeError("游戏窗口不在前台或不可见，拒绝发送输入（请把游戏切到前台后再试）")
        self._ocr = None
        self.last_ocr = None

    # ------------------------------------------------------------ 基础
    def log(self, *args) -> None:
        print(time.strftime("[%H:%M:%S]"), *args, flush=True)

    def raw(self):
        return self.g.raw(focus=False)

    def frame(self):
        # Automation reads must not capture whatever popup happened to steal
        # focus.  Read-only probes can construct Live(focus=False).
        if self._auto_focus and hasattr(self.g, "ensure_foreground"):
            self.g.ensure_foreground()
        img = self.raw()
        if img.shape[1] != BASE_W or img.shape[0] != BASE_H:
            img = cv2.resize(img, (BASE_W, BASE_H), interpolation=cv2.INTER_AREA)
        return img

    def save(self, name: str, img=None) -> str:
        os.makedirs(SHOT, exist_ok=True)
        p = os.path.join(SHOT, name if name.endswith(".png") else name + ".png")
        frame = img if img is not None else self.frame()
        try:
            from sc.shots_cleanup import mask_uid, uid_mask_enabled
            if uid_mask_enabled():
                frame = mask_uid(frame)
        except Exception:
            pass
        cv2.imwrite(p, frame)
        return p

    @property
    def ocr(self):
        if self._ocr is None:
            from sc.vision import Ocr
            self._ocr = Ocr()
        return self._ocr

    def texts(self, img=None, min_score: float = 0.5):
        from sc.game_lang import canonicalize_text
        used = img if img is not None else self.frame()
        raw = self.ocr.read(used, min_score=min_score)
        # English client OCR is normalised to the canonical Chinese labels the
        # task code already understands; Chinese results are unchanged.
        items = [(canonicalize_text(t), s, box) for t, s, box in raw]
        # Evidence cache: the exact frame + text + boxes of the latest OCR call.
        # ``Trainer.claim_reward`` uses this to parse the settlement cost from
        # the same snapshot and to persist the original frame when suspect.
        self.last_ocr = {"frame": used, "items": items, "ts": time.time()}
        return items

    def text(self, img=None, min_score: float = 0.5) -> str:
        return " | ".join(h[0] for h in self.texts(img, min_score))

    # ------------------------------------------------------------ 输入
    def click(self, x: float, y: float, button: str = "left", settle: float = 0.0):
        self.g.click(x, y, button, settle=settle)

    def click_text(self, word: str, region=None, button: str = "left") -> bool:
        for t, _s, box in self.texts():
            if word in t:
                cx, cy = box[0] + box[2] // 2, box[1] + box[3] // 2
                if region and not (region[0] <= cx <= region[0] + region[2]
                                   and region[1] <= cy <= region[1] + region[3]):
                    continue
                self.log(f"点击文字「{t}」@ ({cx},{cy})")
                self.click(cx, cy, button)
                return True
        return False

    def dclick_text(self, word: str, region=None, gap: float = 0.12) -> bool:
        for t, _s, box in self.texts():
            if word in t:
                cx, cy = box[0] + box[2] // 2, box[1] + box[3] // 2
                if region and not (region[0] <= cx <= region[0] + region[2]
                                   and region[1] <= cy <= region[1] + region[3]):
                    continue
                self.log(f"双击文字「{t}」@ ({cx},{cy})")
                self.g.dclick(cx, cy, gap=gap)
                return True
        return False

    def press(self, key: str, delay: float = 0.05):
        self.g.press(key, delay)

    def move(self, x: float, y: float):
        self.g.move(x, y)

    def drag(self, x1, y1, x2, y2, duration=0.35):
        self.g.drag(x1, y1, x2, y2, duration)

    def scroll(self, x, y, notches):
        self.g.scroll(x, y, notches)

    def pad(self):
        from sc.gp import Pad
        if not hasattr(self, "_pad"):
            self._pad = Pad()
        return self._pad

    def wait(self, seconds: float):
        time.sleep(seconds)
        _stop.check()

    def wait_text(self, word: str, timeout: float = 8.0, interval: float = 0.5,
                  region=None) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            _stop.check()
            for t, _s, box in self.texts():
                if word in t:
                    if region and not (region[0] <= box[0] <= region[0] + region[2]
                                       and region[1] <= box[1] <= region[1] + region[3]):
                        continue
                    return True
            time.sleep(interval)
        return False

    # ------------------------------------------------------ 通用状态兜底
    def close_to_world(self, max_tries: int = 6) -> bool:
        """把地图/菜单/子页面都 B 掉，回到世界（用世界按键提示词判定）。"""
        for _ in range(max_tries):
            t = self.text()
            if "召唤马匹" in t or "功能轮盘" in t:
                return True
            self.pad().tap("b", times=1, interval=0.18)
            time.sleep(1.3)
        t = self.text()
        return ("召唤马匹" in t) or ("功能轮盘" in t)

    def map_open(self) -> bool:
        return "探索度" in self.text()

