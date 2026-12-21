"""High level UI actions: OCR/text driven clicking, template clicking, waits."""
from __future__ import annotations

import difflib
import re
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .game import BASE_H, BASE_W, Game
from .game_lang import canonicalize_text
from .vision import Match, Ocr

_ocr_singleton: Ocr | None = None


def get_ocr() -> Ocr:
    global _ocr_singleton
    if _ocr_singleton is None:
        _ocr_singleton = Ocr()
    return _ocr_singleton


def norm(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


@dataclass
class TextHit:
    text: str
    score: float
    box: tuple[int, int, int, int]

    @property
    def center(self) -> tuple[int, int]:
        x, y, w, h = self.box
        return x + w // 2, y + h // 2


class Actions:
    def __init__(self, game: Game, verbose: bool = True):
        self.g = game
        self.verbose = verbose
        self.ocr = get_ocr()

    # ------------------------------------------------------------ helpers
    def log(self, *parts) -> None:
        # Some callers (notably GachaScraper) pass several message fragments,
        # while most pass a single already-formatted string.  Accept both.
        msg = " ".join(str(p) for p in parts) if parts else ""
        try:
            from .logbus import emit
            emit(msg)
        except Exception:
            pass
        if self.verbose:
            try:
                print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)
            except UnicodeEncodeError:
                print(f"[{time.strftime('%H:%M:%S')}] " + msg.encode("gbk", "replace").decode("gbk"),
                      flush=True)

    def frame(self, focus: bool = True) -> np.ndarray:
        return self.g.frame(focus=focus)

    def shot(self, name: str) -> str:
        path = self.g.save(name)
        self.log(f"screenshot -> {path}")
        return path

    def shot_jpg(self, name: str, scale: float = 0.75, quality: int = 82) -> str:
        """批量/诊断截图用小 JPG（默认 0.75 倍、质量 82），节省磁盘。"""
        path = self.g.save(name, jpeg=True, scale=scale, quality=quality)
        self.log(f"screenshot -> {path}")
        return path

    # ------------------------------------------------------------ text
    def texts(self, frame: np.ndarray | None = None,
              region: tuple[int, int, int, int] | None = None) -> list[TextHit]:
        f = self.frame() if frame is None else frame
        if region:
            x, y, w, h = region
            crop = f[y:y + h, x:x + w]
            items = self.ocr.read(crop)
            return [TextHit(canonicalize_text(t), s, (x + bx, y + by, bw, bh))
                    for t, s, (bx, by, bw, bh) in items]
        return [TextHit(canonicalize_text(t), s, box)
                for t, s, box in self.ocr.read(f)]

    def find_text(self, text: str, frame: np.ndarray | None = None,
                  region=None, min_score: float = 0.55,
                  fuzzy: float = 0.72) -> list[TextHit]:
        """Return OCR hits whose text matches `text` (substring or fuzzy)."""
        want = norm(text)
        hits: list[TextHit] = []
        for h in self.texts(frame, region):
            got = norm(h.text)
            if not got:
                continue
            if want in got or got in want:
                hits.append(h)
            else:
                ratio = difflib.SequenceMatcher(None, want, got).ratio()
                if ratio >= fuzzy:
                    hits.append(h)
        hits.sort(key=lambda h: -h.score)
        return hits

    def click_text(self, text: str, region=None, index: int = 0,
                   timeout: float = 0.0, settle: float = 0.35,
                   dry: bool = False) -> bool:
        end = time.time() + timeout
        while True:
            hits = self.find_text(text, region=region)
            if len(hits) > index:
                h = hits[index]
                self.log(f"click_text({text!r}) -> {h.text!r} @ {h.center} ({h.score:.2f})")
                if not dry:
                    self.g.click(*h.center)
                    time.sleep(settle)
                return True
            if time.time() >= end:
                self.log(f"click_text({text!r}) NOT FOUND")
                return False
            time.sleep(0.5)

    def dclick_text(self, text: str, region=None, index: int = 0,
                    timeout: float = 0.0, settle: float = 0.4,
                    dry: bool = False) -> bool:
        """双击文字（主菜单九宫格格子单击无效）。"""
        end = time.time() + timeout
        while True:
            hits = self.find_text(text, region=region)
            if len(hits) > index:
                h = hits[index]
                self.log(f"dclick_text({text!r}) -> {h.text!r} @ {h.center} ({h.score:.2f})")
                if not dry:
                    self.g.dclick(*h.center)
                    time.sleep(settle)
                return True
            if time.time() >= end:
                self.log(f"dclick_text({text!r}) NOT FOUND")
                return False
            time.sleep(0.5)

    def click_exact(self, text: str, region=None, settle: float = 0.35,
                    dry: bool = False, index: int = 0) -> bool:
        """只点 OCR 文本完全等于 text 的那一项（避免「本期纪事」误点成「本周纪事」）。"""
        want = norm(text)
        hits = [h for h in self.texts(region=region) if norm(h.text) == want]
        if len(hits) <= index:
            self.log(f"click_exact({text!r}) NOT FOUND")
            return False
        h = hits[index]
        self.log(f"click_exact({text!r}) -> {h.text!r} @ {h.center} ({h.score:.2f})")
        if not dry:
            self.g.click(*h.center)
            time.sleep(settle)
        return True

    def dclick_exact(self, text: str, region=None, settle: float = 0.4,
                     dry: bool = False, index: int = 0) -> bool:
        want = norm(text)
        hits = [h for h in self.texts(region=region) if norm(h.text) == want]
        if len(hits) <= index:
            self.log(f"dclick_exact({text!r}) NOT FOUND")
            return False
        h = hits[index]
        self.log(f"dclick_exact({text!r}) -> {h.text!r} @ {h.center} ({h.score:.2f})")
        if not dry:
            self.g.dclick(*h.center)
            time.sleep(settle)
        return True

    # ------------------------------------------------------------ templates
    def click_template(self, name: str, threshold: float = 0.82, region=None,
                       timeout: float = 0.0, settle: float = 0.35, dry: bool = False) -> bool:
        end = time.time() + timeout
        while True:
            m = self.g.find(name, threshold, region=region)
            if m:
                self.log(f"click_template({name}) -> {m.center} ({m.score:.2f})")
                if not dry:
                    self.g.click(*m.center)
                    time.sleep(settle)
                return True
            if time.time() >= end:
                self.log(f"click_template({name}) NOT FOUND")
                return False
            time.sleep(0.4)

    def wait_template(self, name: str, timeout: float = 15.0, threshold: float = 0.82) -> bool:
        ok = self.g.wait_for(name, timeout=timeout, threshold=threshold) is not None
        self.log(f"wait_template({name}) -> {ok}")
        return ok

    def wait_text(self, text: str, timeout: float = 15.0, region=None) -> bool:
        from . import stop as _stop
        end = time.time() + timeout
        while time.time() < end:
            _stop.check()
            if self.find_text(text, region=region):
                self.log(f"wait_text({text!r}) -> True")
                return True
            time.sleep(0.5)
        self.log(f"wait_text({text!r}) -> False")
        return False

    # ------------------------------------------------------------ misc
    def press(self, key: str, times: int = 1, delay: float = 0.25) -> None:
        for _ in range(times):
            self.g.press(key)
            time.sleep(delay)

    def esc(self, times: int = 1) -> None:
        self.press("esc", times, 0.45)

    def ocr_dump(self, region=None) -> list[str]:
        hits = self.texts(region=region)
        for h in hits:
            print(f"  {h.score:.2f} {h.text!r} @ {h.box}")
        return [h.text for h in hits]
