"""Screen-capture + template matching + OCR helpers."""
from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")


@dataclass
class Match:
    name: str
    score: float
    x: int
    y: int
    w: int
    h: int

    @property
    def cx(self) -> int:
        return self.x + self.w // 2

    @property
    def cy(self) -> int:
        return self.y + self.h // 2

    @property
    def center(self) -> tuple[int, int]:
        return self.cx, self.cy


def imread(path: str) -> np.ndarray:
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise IOError(f"cannot read image: {path}")
    return img


def imwrite(path: str, img: np.ndarray) -> None:
    ext = os.path.splitext(path)[1] or ".png"
    ok, buf = cv2.imencode(ext, img)
    if ok:
        buf.tofile(path)


class TemplateBank:
    def __init__(self, directory: str = TEMPLATE_DIR):
        self.dir = directory
        self.cache: dict[str, np.ndarray] = {}

    def get(self, name: str) -> np.ndarray:
        if name not in self.cache:
            path = name if os.path.isabs(name) else os.path.join(self.dir, name + ".png")
            self.cache[name] = imread(path)
        return self.cache[name]

    def match(self, frame: np.ndarray, name: str, threshold: float = 0.82,
              region: tuple[int, int, int, int] | None = None,
              scales: tuple[float, ...] = (1.0,), mask: np.ndarray | None = None) -> list[Match]:
        """Multi-scale template match; returns matches sorted by score."""
        tpl0 = self.get(name)
        ox, oy = 0, 0
        search = frame
        if region:
            ox, oy, rw, rh = region
            search = frame[oy:oy + rh, ox:ox + rw]
        out: list[Match] = []
        for s in scales:
            if s == 1.0:
                tpl = tpl0
            else:
                tpl = cv2.resize(tpl0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            th, tw = tpl.shape[:2]
            if th > search.shape[0] or tw > search.shape[1]:
                continue
            if mask is not None:
                res = cv2.matchTemplate(search, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
            else:
                res = cv2.matchTemplate(search, tpl, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(res >= threshold)
            for y, x in zip(ys, xs):
                out.append(Match(name, float(res[y, x]), x + ox, y + oy, tw, th))
        out.sort(key=lambda m: -m.score)
        return out

    def find(self, frame: np.ndarray, name: str, threshold: float = 0.82, **kw) -> Match | None:
        ms = self.match(frame, name, threshold, **kw)
        return ms[0] if ms else None

    def has(self, frame: np.ndarray, name: str, threshold: float = 0.82, **kw) -> bool:
        return self.find(frame, name, threshold, **kw) is not None


# RapidOCR/onnxruntime's CPU default uses every physical core per session.
# Profiled on 2026-12-27 against the shipped 1.31 runtime: one 358x350 HUD crop
# cost ~8.4 CPU-seconds on 8 worker threads (1.1 s wall), and a full 1538x870
# frame ~10.7 CPU-seconds.  That is what saturated all 16 logical CPUs while
# the status poll repeated it, and it left no headroom for the game during
# tasks.  Two intra-op threads cut the CPU cost roughly 3x while keeping small
# crop latency similar (~1.26 s vs ~1.23 s) and full-frame latency acceptable
# (~2.0 s vs ~1.5 s).  It is intentionally an env-overridable cap, not a hard
# assumption about the host's core count.
DEFAULT_OCR_THREADS = 2


def ocr_threads() -> int:
    """Intra-op worker cap for RapidOCR ONNX sessions (default 2)."""
    raw = (os.environ.get("CSP_OCR_THREADS") or "").strip()
    try:
        n = int(raw) if raw else DEFAULT_OCR_THREADS
    except ValueError:
        n = DEFAULT_OCR_THREADS
    cpu = os.cpu_count() or 1
    return max(1, min(n, cpu))


class Ocr:
    """Lazy RapidOCR wrapper (onnxruntime CPU, bounded worker threads)."""

    def __init__(self):
        self._engine = None
        self._threads = None

    @property
    def engine(self):
        if self._engine is None:
            from rapidocr_onnxruntime import RapidOCR
            threads = ocr_threads()
            self._threads = threads
            self._engine = RapidOCR(intra_op_num_threads=threads,
                                    inter_op_num_threads=1)
        return self._engine

    def read(self, img: np.ndarray, min_score: float = 0.5) -> list[tuple[str, float, tuple[int, int, int, int]]]:
        """Return [(text, score, (x, y, w, h))] in image coordinates."""
        result, _ = self.engine(img)
        out = []
        if not result:
            return out
        for box, text, score in result:
            if score < min_score:
                continue
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            x, y = int(min(xs)), int(min(ys))
            w, h = int(max(xs)) - x, int(max(ys)) - y
            out.append((text, float(score), (x, y, w, h)))
        return out

    def text_at(self, img: np.ndarray, region: tuple[int, int, int, int]) -> str:
        x, y, w, h = region
        crop = img[y:y + h, x:x + w]
        items = self.read(crop)
        return " ".join(t for t, _, _ in items)


def diff_ratio(a: np.ndarray, b: np.ndarray) -> float:
    """Fraction of pixels that differ noticeably (for loading-screen detection)."""
    if a.shape != b.shape:
        return 1.0
    d = cv2.absdiff(a, b).max(axis=2)
    return float((d > 24).mean())
