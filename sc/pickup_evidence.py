"""Strict pickup evidence parsing and toast lifecycle de-duplication.

Pure module: no OCR engine, no game I/O and no wall-clock access.  The caller
feeds OCR line items and a monotonically increasing timestamp in milliseconds.

Strong evidence is a *newly appearing* OCR line containing a known material
alias immediately followed by a quantity (``物品×N`` / ``物品 x N``).  A line
that only contains the material name, or a generic "采集完成" phrase, is weak
evidence and must never be converted into a confirmed pickup by this module.
"""
from __future__ import annotations

import copy
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

# OCR-confusable Chinese variants are deliberately limited to known variants
# for the four materials.  We do not do fuzzy matching on arbitrary names.
MATERIAL_ALIASES: dict[str, list[str]] = {
    "gather_mistletoe": [
        "金枝槲寄生", "金枝栅寄生", "金枝檞寄生",
        "Golden Mistletoe", "Golden Branch Mistletoe",
    ],
    "gather_whitesand": [
        "可回收白砂", "可回收白沙", "回收白砂",
        "Recyclable White Sand", "Reclaimable White Sand", "White Sand",
    ],
    "gather_snail": ["小罐螺", "Jar Snail"],
    "gather_electrocore": [
        "短效电激核心", "短效电击核心", "短效电激核芯",
        "Short-Lived Electro Core", "Ephemeral Electro Core", "Electro Core",
    ],
}

WEAK_COMPLETION_RE = re.compile(r"(?:已)?采集完成|采集成功|已获得|获得物品|Collection\s+(?:complete|successful)", re.I)


def _compact(text: Any) -> str:
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.replace("×", "x").replace("✕", "x").replace("✖", "x").replace("*", "x")
    s = re.sub(r"\s+", "", s)
    return s


def _alias_key(alias: str) -> str:
    return _compact(alias).casefold()


_ALIAS_LIST: list[tuple[str, str]] = sorted(
    [(_alias_key(a), item_id) for item_id, aliases in MATERIAL_ALIASES.items() for a in aliases],
    key=lambda kv: (-len(kv[0]), kv[0]),
)


@dataclass
class GainObservation:
    item_id: str
    qty: int
    raw: str
    score: float = 0.0
    box: tuple | None = None
    t_ms: float = 0.0
    center: tuple[float, float] | None = None


@dataclass
class WeakObservation:
    raw: str
    item_id: str | None
    kind: str
    score: float = 0.0
    box: tuple | None = None
    t_ms: float = 0.0


def _normalize_items(items: Iterable[Any]) -> list[dict]:
    out: list[dict] = []
    for it in items or []:
        if isinstance(it, dict):
            text = it.get("text", "")
            score = it.get("score", 0.0)
            box = it.get("box")
        elif isinstance(it, (tuple, list)) and it:
            text = it[0]
            score = it[1] if len(it) > 1 else 0.0
            box = it[2] if len(it) > 2 else None
        else:
            text, score, box = str(it), 0.0, None
        try:
            score_f = float(score)
        except Exception:  # noqa: BLE001
            score_f = 0.0
        if not math.isfinite(score_f):
            score_f = 0.0
        b = None
        if isinstance(box, (tuple, list)) and len(box) >= 4:
            try:
                b = tuple(float(x) for x in box[:4])
            except Exception:  # noqa: BLE001
                b = None
        out.append({"text": str(text or ""), "score": score_f, "box": b})
    return out


def _match_alias(compact_text: str) -> tuple[str | None, int, int]:
    """Return (item_id, start, end) of the longest alias at the earliest fit."""
    low = compact_text.casefold()
    best: tuple[str, int, int] | None = None
    for alias, item_id in _ALIAS_LIST:
        pos = low.find(alias)
        if pos < 0:
            continue
        end = pos + len(alias)
        cand = (item_id, pos, end)
        if best is None or (pos, -(end - pos)) < (best[1], -(best[2] - best[1])):
            best = cand
    if best is None:
        return None, -1, -1
    return best


def parse_gain_text(text: str) -> tuple[str, int] | None:
    """Return (item_id, qty) for a strict name+quantity line, else None."""
    compact = _compact(text)
    if not compact:
        return None
    item_id, _start, end = _match_alias(compact)
    if not item_id:
        return None
    tail = compact[end:]
    m = re.match(r"[xX]\s*0*([1-9][0-9]{0,2})(?![0-9])", tail)
    if not m:
        return None
    qty = int(m.group(1))
    if qty <= 0 or qty > 999:
        return None
    return item_id, qty


def parse_weak_text(text: str) -> tuple[str | None, str] | None:
    """Classify a weak (non-quantified) line; never used as picked evidence."""
    raw = str(text or "")
    compact = _compact(raw)
    if not compact:
        return None
    if parse_gain_text(raw):
        return None
    item_id, _start, _end = _match_alias(compact)
    if item_id:
        return item_id, "item_name_only"
    if WEAK_COMPLETION_RE.search(raw) or WEAK_COMPLETION_RE.search(compact):
        return None, "completion_phrase"
    return None


def parse_gain_items(items: Iterable[Any], *, min_score: float = 0.0) -> list[GainObservation]:
    out: list[GainObservation] = []
    for norm in _normalize_items(items):
        if norm["score"] and norm["score"] < float(min_score):
            continue
        parsed = parse_gain_text(norm["text"])
        if not parsed:
            continue
        item_id, qty = parsed
        center = None
        b = norm["box"]
        if b:
            center = (b[0] + b[2] / 2.0, b[1] + b[3] / 2.0)
        out.append(GainObservation(item_id=item_id, qty=qty, raw=norm["text"],
                                   score=norm["score"], box=b, center=center))
    return out


def parse_weak_items(items: Iterable[Any], *, min_score: float = 0.0) -> list[WeakObservation]:
    out: list[WeakObservation] = []
    for norm in _normalize_items(items):
        if norm["score"] and norm["score"] < float(min_score):
            continue
        parsed = parse_weak_text(norm["text"])
        if not parsed:
            continue
        item_id, kind = parsed
        out.append(WeakObservation(raw=norm["text"], item_id=item_id, kind=kind,
                                   score=norm["score"], box=norm["box"]))
    return out


def weak_relevant(weak: WeakObservation, item_id: str) -> bool:
    """For hold_left only: only count an item-named or completion weak line."""
    if weak.kind == "completion_phrase":
        return True
    return weak.item_id == item_id


@dataclass
class Episode:
    event_id: str
    item_id: str
    first_seen: float
    last_seen: float
    samples: list[tuple[float, str, int | None, float, tuple | None]] = field(default_factory=list)
    closed: bool = False
    close_t: float | None = None

    def add(self, t: float, raw: str, qty: int | None, score: float,
            box: tuple | None) -> None:
        self.samples.append((t, raw, qty, score, box))
        self.last_seen = max(self.last_seen, t)
        self.first_seen = min(self.first_seen, t)

    @property
    def boxes(self) -> list[tuple]:
        return [s[4] for s in self.samples if s[4] is not None]

    def qty_detail(self) -> dict:
        """Majority qty; ties pick the smaller positive value."""
        vals = [s[2] for s in self.samples if isinstance(s[2], int) and s[2] > 0]
        if not vals:
            return {"qty": 0, "confidence": "none", "samples": vals}
        counts: dict[int, int] = {}
        for v in vals:
            counts[v] = counts.get(v, 0) + 1
        top = max(counts.values())
        qty = min(v for v, c in counts.items() if c == top)
        # High confidence requires at least two agreeing frames and the mode
        # being observed at least twice.  A single frame number is low.
        conf = "high" if (len(vals) >= 2 and top >= 2) else "low"
        return {"qty": int(qty), "confidence": conf, "samples": vals}

    @property
    def qty(self) -> int:
        return int(self.qty_detail()["qty"])

    @property
    def qty_confidence(self) -> str:
        return str(self.qty_detail()["confidence"])

    def snapshot(self) -> dict:
        q = self.qty_detail()
        return {"event_id": self.event_id, "item_id": self.item_id,
                "first_seen_ms": self.first_seen, "last_seen_ms": self.last_seen,
                "qty": q["qty"], "qty_confidence": q["confidence"],
                "qty_samples": q["samples"], "frames": len(self.samples),
                "closed": self.closed, "close_ms": self.close_t,
                "raw": [s[1] for s in self.samples[:4]],
                "boxes": [list(s[4]) if s[4] is not None else None for s in self.samples[:4]]}


class ToastTracker:
    """Track strict gain lines over frames, merging same-toast OCR repeats.

    An episode gets a new event_id only if no active same-item episode is
    spatially near it.  Missing OCR in some frames is tolerated for
    ``miss_gap_ms`` (default 700 ms).  If a toast disappears for longer and
    later reappears, that is a new episode (a new pickup).
    """

    def __init__(self, *, prefix: str = "evt", miss_gap_ms: float = 700.0,
                 merge_px: float = 80.0, min_score: float = 0.0):
        self.prefix = prefix
        self.miss_gap_ms = float(miss_gap_ms)
        self.merge_px = float(merge_px)
        self.min_score = float(min_score)
        self._next = 0
        self._active: list[Episode] = []
        self._closed: list[Episode] = []
        self._last_t: float | None = None

    def _new_episode(self, obs: GainObservation) -> Episode:
        self._next += 1
        ep = Episode(f"{self.prefix}-evt-{self._next:04d}", obs.item_id,
                     obs.t_ms, obs.t_ms)
        ep.add(obs.t_ms, obs.raw, obs.qty, obs.score, obs.box)
        self._active.append(ep)
        return ep

    def _close_stale(self, t: float) -> None:
        still: list[Episode] = []
        for ep in self._active:
            if t - ep.last_seen > self.miss_gap_ms:
                ep.closed = True
                ep.close_t = t
                self._closed.append(ep)
            else:
                still.append(ep)
        self._active = still

    def _distance(self, obs: GainObservation, ep: Episode) -> float:
        centers = []
        for s in ep.samples:
            b = s[4]
            if b is not None:
                centers.append((b[0] + b[2] / 2.0, b[1] + b[3] / 2.0))
        if obs.center is None or not centers:
            return 0.0
        c = centers[-1]
        return math.hypot(obs.center[0] - c[0], obs.center[1] - c[1])

    def observe(self, items: Iterable[Any], t_ms: float) -> list[Episode]:
        """Feed one OCR frame; return active/closed episodes updated this call.

        The returned list can contain newly created or updated episodes.  Use
        :meth:`episode` to query them later.  Call with an empty item list to
        let stale episodes close.
        """
        t = float(t_ms)
        if self._last_t is not None and t < self._last_t - 1e-6:
            # Callers may use different monotonic origins; never let time run
            # backwards silently.
            raise ValueError("ToastTracker.observe: t_ms must be non-decreasing")
        self._last_t = t
        self._close_stale(t)
        # Work on a snapshot of parsed observations.  For the same frame, try
        # to match active episodes nearest first; create new if none fits.
        obs_list = parse_gain_items(items, min_score=self.min_score)
        for obs in obs_list:
            obs.t_ms = t
        touched: list[Episode] = []
        for obs in obs_list:
            candidates = [ep for ep in self._active if ep.item_id == obs.item_id]
            chosen = None
            best_d = None
            for ep in candidates:
                d = self._distance(obs, ep)
                if d <= self.merge_px and (best_d is None or d < best_d):
                    chosen, best_d = ep, d
            if chosen is not None and chosen.last_seen == t and chosen in touched:
                # Multiple identical parsed boxes in one frame for the same
                # toast: merge them into the already-touched episode.
                chosen.add(t, obs.raw, obs.qty, obs.score, obs.box)
            elif chosen is not None:
                chosen.add(t, obs.raw, obs.qty, obs.score, obs.box)
                touched.append(chosen)
            else:
                ep = self._new_episode(obs)
                touched.append(ep)
        # Unseen active episodes stay alive until miss_gap_ms passes.
        return touched

    @property
    def active(self) -> list[Episode]:
        return list(self._active)

    @property
    def active_ids(self) -> set[str]:
        return {ep.event_id for ep in self._active}

    @property
    def all_episodes(self) -> list[Episode]:
        return list(self._closed) + list(self._active)

    def episode(self, event_id: str) -> Episode | None:
        for ep in self._closed:
            if ep.event_id == event_id:
                return ep
        for ep in self._active:
            if ep.event_id == event_id:
                return ep
        return None


def new_eligible_episode(tracker: ToastTracker, baseline_ids: set[str], item_id: str,
                         t0_ms: float, clock_grace_ms: float = 250.0) -> Episode | None:
    """Return the earliest qualifying new strong episode, if any.

    A pre-existing baseline episode never qualifies.  Only episodes whose
    first appearance is at/after input time minus a small clock grace count.
    """
    cands = []
    for ep in tracker.all_episodes:
        if ep.event_id in baseline_ids:
            continue
        if ep.item_id != item_id:
            continue
        if ep.first_seen + 1e-6 < t0_ms - float(clock_grace_ms):
            continue
        if ep.qty <= 0:
            continue
        cands.append(ep)
    if not cands:
        return None
    cands.sort(key=lambda e: (e.first_seen, e.event_id))
    return cands[0]
