"""Recognition of the monthly-card daily-first-login notice.

Evidence (2026-12-28, saved full-desktop frame): after a real login the game
can show a full-screen illustrated monthly-card notice instead of the title or
world HUD.  Its only two texts are a top-centre remaining-days label
("剩余天数：N", any remaining day count) and a faint bottom-centre claim
prompt ("点击领取").  Per the observed UI any click advances to the world.

The transition is TWO-STAGE (confirmed by the user from the live game):
    monthly-card legend --click 1--> "获得月卡资源" reward/obtained prompt
                        --click 2--> world (wait for the world HUD).
The first click alone never reaches the world.  Both stages therefore have
their own recogniser, safe click and timeout diagnostics.

The detector deliberately keys on the *meaning* of the OCR lines, not on the
sample's day number "29", absolute pixel coordinates, or a bitmap of the whole
notice.  Anchor matching tolerates one OCR character error and a missing/faded
claim prompt; a conservative bright ornate-card check can rescue frames where
the label was missed but the claim prompt was still read.  Unknown text never
produces a notice and therefore never produces a click.
"""
from __future__ import annotations

from dataclasses import dataclass
import difflib
import re
import unicodedata

import cv2
import numpy as np

LABEL_ANCHOR = "剩余天数"
CLAIM_ANCHOR = "点击领取"

# Normalised positions measured on the real 1920x1080 frame.  Zones are wide
# enough for centring differences between one/two-digit remaining days and for
# ordinary resolution scaling, but reject the same words in side panels/logs.
_LABEL_ZONE = (0.20, 0.80, 0.10, 0.56)   # x0, x1, y0, y1 (fractions of frame)
_CLAIM_ZONE = (0.22, 0.78, 0.52, 0.90)
_MIN_ANCHOR_RATIO = 0.75                  # 3 of 4 chars; e.g. 剩佘天数 / 剩余天刴
_MIN_HIT_SCORE = 0.45
_CLAIM_Y_FRACTION = 0.695                 # fallback = the observed prompt band

# Second stage seen immediately after the first click.  No clean screenshot of
# this prompt was supplied, so recognition is text-semantic only (no invented
# bitmap template): the acquisition title is allowed anywhere in the central
# UI, tolerating one OCR error; the shorter resource phrase is a fallback for
# a faded/lost leading "获得".
REWARD_ANCHOR = "获得月卡资源"
REWARD_SHORT_ANCHOR = "月卡资源"
_REWARD_ZONE = (0.06, 0.94, 0.04, 0.96)

_NON_WORD_RE = re.compile(r"[^0-9a-zA-Z\u3400-\u4dbf\u4e00-\u9fff]+")


@dataclass(frozen=True)
class MonthlyCardNotice:
    """Evidence and chosen click point (image coordinates) for the notice."""

    label_text: str
    remaining_days: int | None
    claim_text: str | None
    label_box: tuple[int, int, int, int] | None
    claim_box: tuple[int, int, int, int] | None
    click: tuple[int, int]
    clicked_claim: bool
    label_ratio: float
    claim_ratio: float

    @property
    def click_reason(self) -> str:
        return "点击领取区域" if self.clicked_claim else "安全空白落点"

    def describe(self) -> str:
        days = "?" if self.remaining_days is None else str(self.remaining_days)
        seen = self.label_text or "画面特征"
        return f"{seen}（剩余 {days} 天）"


def normalize_ocr_text(text: object) -> str:
    """NFKC + keep CJK/alphanumerics; strips spaces and :/： punctuation."""
    raw = unicodedata.normalize("NFKC", str(text or ""))
    return _NON_WORD_RE.sub("", raw)


def _best_anchor(text: str, anchor: str) -> tuple[float, tuple[int, int] | None]:
    """Best similarity of ``anchor`` to a substring of normalised OCR text.

    Exact substring wins immediately.  Otherwise a sliding window of length
    len(anchor)-1 .. len(anchor)+1 tolerates one substituted, dropped or
    inserted OCR character (4-char anchor: at least 3 must match).
    """
    if not text or not anchor:
        return 0.0, None
    pos = text.find(anchor)
    if pos >= 0:
        return 1.0, (pos, pos + len(anchor))
    n = len(anchor)
    if len(text) < n - 1:
        return 0.0, None
    best = 0.0
    span: tuple[int, int] | None = None
    lengths = [L for L in (n - 1, n, n + 1) if 0 < L <= len(text)]
    for L in lengths:
        for start in range(0, len(text) - L + 1):
            window = text[start:start + L]
            ratio = difflib.SequenceMatcher(None, anchor, window).ratio()
            if ratio > best:
                best, span = ratio, (start, start + L)
                if best >= 0.999:
                    return best, span
    return best, span


def _parse_days(norm: str, span: tuple[int, int] | None) -> int | None:
    if not norm or not span:
        return None
    tail = norm[span[1]:span[1] + 8]
    m = re.search(r"\d{1,3}", tail)
    if not m:
        return None
    try:
        return int(m.group(0))
    except ValueError:
        return None


def _coerce_hits(hits):
    out = []
    for hit in hits or ():
        try:
            if hasattr(hit, "text"):
                text, score, box = hit.text, hit.score, hit.box
            else:
                text, score, box = hit[0], hit[1], hit[2]
            x, y, w, h = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
            score = float(score)
        except Exception:
            continue
        if not text or w <= 0 or h <= 0:
            continue
        norm = normalize_ocr_text(text)
        if not norm:
            continue
        out.append({
            "text": str(text), "score": score, "box": (x, y, w, h),
            "norm": norm, "cx": x + w / 2.0, "cy": y + h / 2.0,
        })
    return out


def _in_zone(cx: float, cy: float, width: int, height: int, zone) -> bool:
    x0, x1, y0, y1 = zone
    return (x0 * width <= cx <= x1 * width
            and y0 * height <= cy <= y1 * height)


def _find_label(parsed, width: int, height: int, min_score: float):
    best = None
    best_key = None
    for item in parsed:
        if item["score"] + 1e-9 < min_score:
            continue
        if not _in_zone(item["cx"], item["cy"], width, height, _LABEL_ZONE):
            continue
        ratio, span = _best_anchor(item["norm"], LABEL_ANCHOR)
        if ratio + 1e-9 < _MIN_ANCHOR_RATIO:
            continue
        key = (round(ratio, 6), item["score"])
        if best_key is None or key > best_key:
            best_key = key
            best = dict(item, ratio=ratio, span=span)
    return best


def _find_claim(parsed, width: int, height: int, min_score: float):
    best = None
    best_key = None
    for item in parsed:
        if item["score"] + 1e-9 < min_score:
            continue
        if not _in_zone(item["cx"], item["cy"], width, height, _CLAIM_ZONE):
            continue
        ratio, span = _best_anchor(item["norm"], CLAIM_ANCHOR)
        if ratio + 1e-9 < _MIN_ANCHOR_RATIO:
            continue
        key = (round(ratio, 6), item["score"])
        if best_key is None or key > best_key:
            best_key = key
            best = dict(item, ratio=ratio, span=span)
    return best


def _days_from_neighbour(label, parsed, width: int, height: int, min_score: int):
    """Handle OCR that splits "剩余天数：29" into a label hit and a digits hit."""
    lx, ly, lw, lh = label["box"]
    lcy = ly + lh / 2.0
    tol_y = max(lh * 0.9, height * 0.022)
    for item in parsed:
        if item["box"] == label["box"] or item["score"] + 1e-9 < min_score:
            continue
        ox, oy, ow, oh = item["box"]
        if abs((oy + oh / 2.0) - lcy) > tol_y:
            continue
        if not (lx + lw * 0.45 <= item["cx"] <= lx + lw + width * 0.14):
            continue
        m = re.search(r"\d{1,3}", item["norm"])
        if m:
            try:
                return int(m.group(0))
            except ValueError:
                pass
    return None


def fallback_click_point(width: int, height: int) -> tuple[int, int]:
    """Bottom-centre prompt band: the safe non-card area used when text is faint."""
    return int(width) // 2, int(round(int(height) * _CLAIM_Y_FRACTION))


def match_monthly_card(hits, width: int, height: int,
                       art_present: bool = False,
                       min_score: float = _MIN_HIT_SCORE) -> MonthlyCardNotice | None:
    """Pure OCR/layout decision.  ``hits``: iterable of (text, score, (x,y,w,h))."""
    width, height = int(width), int(height)
    if width <= 0 or height <= 0:
        return None
    parsed = _coerce_hits(hits)
    if not parsed:
        return None
    label = _find_label(parsed, width, height, min_score)
    claim = _find_claim(parsed, width, height, min_score)
    label_ok = label is not None
    claim_ok = claim is not None

    if label_ok:
        days = _parse_days(label["norm"], label["span"])
        if days is None:
            days = _days_from_neighbour(label, parsed, width, height, min_score)
        # An exact anchor is self-sufficient.  A fuzzy (typo) anchor needs one
        # independent corroboration: day digits, the claim prompt, or the art.
        confident = (label["ratio"] >= 0.999 or days is not None
                     or claim_ok or bool(art_present))
        if not confident:
            return None
        lx, ly, lw, lh = label["box"]
        if claim_ok:
            cx, cy, cw, ch = claim["box"]
            click = (int(cx + cw // 2), int(cy + ch // 2))
            clicked_claim = True
        else:
            click = fallback_click_point(width, height)
            clicked_claim = False
        return MonthlyCardNotice(
            label_text=label["text"], remaining_days=days,
            claim_text=claim["text"] if claim_ok else None,
            label_box=tuple(label["box"]),
            claim_box=tuple(claim["box"]) if claim_ok else None,
            click=click, clicked_claim=clicked_claim,
            label_ratio=float(label["ratio"]),
            claim_ratio=float(claim["ratio"]) if claim_ok else 0.0,
        )

    # Label faded/missed by OCR, but the explicit claim prompt is there AND the
    # frame contains the ornate bright card art.  Never click on text alone.
    if claim_ok and art_present:
        cx, cy, cw, ch = claim["box"]
        return MonthlyCardNotice(
            label_text="", remaining_days=None,
            claim_text=claim["text"], label_box=None,
            claim_box=tuple(claim["box"]),
            click=(int(cx + cw // 2), int(cy + ch // 2)),
            clicked_claim=True, label_ratio=0.0,
            claim_ratio=float(claim["ratio"]),
        )
    return None


@dataclass(frozen=True)
class MonthlyCardRewardNotice:
    """Evidence and second-click point for the "获得月卡资源" prompt."""

    title_text: str
    click: tuple[int, int]
    click_reason: str
    title_ratio: float
    from_joined_hits: bool = False

    def describe(self) -> str:
        return self.title_text or REWARD_ANCHOR


def _score_reward_text(norm: str) -> tuple[float, bool]:
    """Return (best similarity, matched_full_anchor)."""
    full_ratio, _full_span = _best_anchor(norm, REWARD_ANCHOR)
    if full_ratio + 1e-9 >= _MIN_ANCHOR_RATIO:
        return float(full_ratio), True
    short_ratio, _short_span = _best_anchor(norm, REWARD_SHORT_ANCHOR)
    if short_ratio >= 0.999:
        return float(short_ratio), False
    return 0.0, False


def match_monthly_reward(hits, width: int, height: int,
                         min_score: float = _MIN_HIT_SCORE) -> MonthlyCardRewardNotice | None:
    """Recognise the post-first-click reward/obtained prompt.

    The second click deliberately targets the centre of the recognised reward
    title text (a non-button part of the prompt the game asks us to click
    again) rather than any guessed "confirm" control.  If OCR split the title
    across adjacent hits, the first title fragment is the safe target.
    """
    width, height = int(width), int(height)
    if width <= 0 or height <= 0:
        return None
    parsed = _coerce_hits(hits)
    if not parsed:
        return None
    zone = _REWARD_ZONE
    best = None
    best_key = None
    for item in parsed:
        if item["score"] + 1e-9 < min_score:
            continue
        if not _in_zone(item["cx"], item["cy"], width, height, zone):
            continue
        ratio, full = _score_reward_text(item["norm"])
        if ratio <= 0.0:
            continue
        key = (1 if full else 0, round(ratio, 6), item["score"])
        if best_key is None or key > best_key:
            best_key = key
            best = (item, ratio)
    if best is not None:
        item, ratio = best
        bx, by, bw, bh = item["box"]
        return MonthlyCardRewardNotice(
            title_text=item["text"], click=(int(bx + bw // 2), int(by + bh // 2)),
            click_reason="奖励提示文字", title_ratio=float(ratio),
        )
    # The title may be split into neighbouring OCR hits on one line.
    usable = [it for it in parsed if it["score"] + 1e-9 >= min_score]
    if not usable:
        return None
    usable.sort(key=lambda it: (it["box"][1], it["box"][0]))
    joined = "".join(it["norm"] for it in usable)
    ratio, _full = _score_reward_text(joined)
    if ratio > 0.0:
        first = usable[0]
        bx, by, bw, bh = first["box"]
        text = " ".join(it["text"] for it in usable)[:80]
        return MonthlyCardRewardNotice(
            title_text=text, click=(int(bx + bw // 2), int(by + bh // 2)),
            click_reason="奖励提示文字", title_ratio=float(ratio),
            from_joined_hits=True,
        )
    return None


def detect_monthly_reward(img, hits=None, ocr=None,
                          min_score: float = _MIN_HIT_SCORE) -> MonthlyCardRewardNotice | None:
    """Detect the second-stage "获得月卡资源" prompt on one BGR frame."""
    try:
        height, width = int(img.shape[0]), int(img.shape[1])
    except Exception:
        return None
    if hits is None:
        try:
            if ocr is None:
                from .vision import Ocr
                ocr = Ocr()
            hits = ocr.read(img, min_score=min_score)
        except Exception:
            return None
    return match_monthly_reward(list(hits or ()), width, height, min_score=min_score)


def looks_like_monthly_reward_text(text: object) -> bool:
    """Screen-classification helper for the reward prompt on joined OCR text."""
    norm = normalize_ocr_text(text)
    if not norm:
        return False
    ratio, _full = _score_reward_text(norm)
    return ratio > 0.0


class MonthlyCardFlow:
    """State/counter/diagnostic helper for the two required clicks.

    Shared by launch, runner recovery and UiKit.  It never assumes one click
    reaches the world: the legend and the reward prompt are counted
    separately, each has its own cooldown/retry budget, and ``timeout_detail``
    names the exact stage that was last seen if the world never appears.
    """

    def __init__(self, click_interval: float = 2.0, max_clicks_per_stage: int = 4):
        self.click_interval = float(click_interval)
        self.max_clicks_per_stage = int(max_clicks_per_stage)
        self.legend_seen = False
        self.reward_seen = False
        self.legend_clicks = 0
        self.reward_clicks = 0
        self.last_click_at: float | None = None
        self.last_stage = "none"

    @property
    def total_clicks(self) -> int:
        return self.legend_clicks + self.reward_clicks

    def note(self, stage: str) -> None:
        if stage == "legend":
            self.legend_seen = True
            self.last_stage = "legend"
        elif stage == "reward":
            self.reward_seen = True
            self.last_stage = "reward"

    def take_click(self, stage: str, now: float) -> bool:
        """Return True when this observation should send a click now."""
        self.note(stage)
        done = self.legend_clicks if stage == "legend" else self.reward_clicks
        if done >= self.max_clicks_per_stage:
            return False
        if self.last_click_at is not None and now - self.last_click_at < self.click_interval:
            return False
        self.last_click_at = float(now)
        if stage == "legend":
            self.legend_clicks += 1
        elif stage == "reward":
            self.reward_clicks += 1
        else:
            return False
        return True

    def timeout_detail(self) -> str:
        if not self.legend_seen and not self.reward_seen:
            return ("未识别到月卡图例或「获得月卡资源」提示（可能仍在标题/登录/"
                    "公告/加载，或 OCR 未命中）")
        if self.reward_seen:
            tail = (f"已点击奖励提示 {self.reward_clicks} 次" if self.reward_clicks
                    else "尚未完成第二次点击")
            return (f"已看到「获得月卡资源」提示（{tail}），但未确认进入游戏世界；"
                    f"月卡图例点击 {self.legend_clicks} 次，最后识别阶段={self.last_stage}")
        tail = (f"已点击图例 {self.legend_clicks} 次" if self.legend_clicks
                else "图例尚未成功点击")
        return (f"已看到月卡每日登录图例（{tail}），但未识别到「获得月卡资源」提示；"
                f"最后识别阶段={self.last_stage}")


def _has_monthly_card_art(img) -> bool:
    """Conservative check for the large bright cream ornate card in mid-frame.

    This is a fallback corroborator only (not a fixed template).  Geometry is
    measured relative to frame height so a centre crop of the real frame works
    as well as the complete client frame.
    """
    try:
        arr = np.asarray(img)
        if arr.ndim < 2:
            return False
        height, width = int(arr.shape[0]), int(arr.shape[1])
        if height < 240 or width < 240:
            return False
        if arr.ndim == 2:
            gray = arr.astype(np.uint8)
            sat = np.zeros_like(gray)
        else:
            channels = arr.shape[2]
            if channels < 3:
                return False
            bgr = arr[:, :, :3]
            if bgr.dtype != np.uint8:
                bgr = np.clip(bgr, 0, 255).astype(np.uint8)
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            sat = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[:, :, 1]
        x0, x1 = int(width * 0.06), int(width * 0.94)
        y0, y1 = int(height * 0.24), int(height * 0.70)
        if x1 - x0 < 16 or y1 - y0 < 16:
            return False
        g = gray[y0:y1, x0:x1]
        s = sat[y0:y1, x0:x1]
        mask = ((g > 150) & (s < 105)).astype(np.uint8) * 255
        k_close = max(3, int(round(height * 0.014))) | 1
        k_open = max(3, int(round(height * 0.0046))) | 1
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                                cv2.getStructuringElement(cv2.MORPH_RECT, (k_close, k_close)))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
                                cv2.getStructuringElement(cv2.MORPH_RECT, (k_open, k_open)))
        n, _labels, stats, _cent = cv2.connectedComponentsWithStats(mask, 8)
        hh = float(height * height)
        for i in range(1, n):
            area = float(stats[i, cv2.CC_STAT_AREA])
            bx = int(stats[i, cv2.CC_STAT_LEFT]) + x0
            by = int(stats[i, cv2.CC_STAT_TOP]) + y0
            bw = int(stats[i, cv2.CC_STAT_WIDTH])
            bh = int(stats[i, cv2.CC_STAT_HEIGHT])
            if bw <= 0 or bh <= 0:
                continue
            if not (0.04 <= area / hh <= 0.25):
                continue
            if not (0.28 <= bw / height <= 0.80):
                continue
            if not (0.16 <= bh / height <= 0.48):
                continue
            if not (1.25 <= bw / float(bh) <= 2.6):
                continue
            bcx = (bx + bw / 2.0) / width
            bcy = (by + bh / 2.0) / height
            if not (0.15 <= bcx <= 0.85 and 0.26 <= bcy <= 0.70):
                continue
            return True
    except Exception:
        return False
    return False


def detect_monthly_card(img, hits=None, ocr=None,
                        min_score: float = _MIN_HIT_SCORE) -> MonthlyCardNotice | None:
    """Detect the notice on one BGR frame; returns evidence + click target."""
    try:
        height, width = int(img.shape[0]), int(img.shape[1])
    except Exception:
        return None
    if hits is None:
        try:
            if ocr is None:
                from .vision import Ocr
                ocr = Ocr()
            hits = ocr.read(img, min_score=min_score)
        except Exception:
            return None
    hits = list(hits or ())
    first = match_monthly_card(hits, width, height, art_present=False,
                               min_score=min_score)
    if first is not None:
        return first
    # Only inspect pixels when OCR alone left an ambiguous but plausible clue.
    hypothetical = match_monthly_card(hits, width, height, art_present=True,
                                      min_score=min_score)
    if hypothetical is not None and _has_monthly_card_art(img):
        return hypothetical
    return None


def looks_like_monthly_card_text(text: object) -> bool:
    """Screen-classification helper on joined OCR text (no boxes available)."""
    norm = normalize_ocr_text(text)
    if not norm:
        return False
    ratio, _span = _best_anchor(norm, LABEL_ANCHOR)
    return ratio + 1e-9 >= _MIN_ANCHOR_RATIO
