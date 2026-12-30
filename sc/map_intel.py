"""Read-only map/OCR admission model for Silver Palace automation.

This module is deliberately *pure*: it never captures a frame, opens a socket,
waits on a clock, or sends input.  A caller supplies OCR text produced elsewhere
(``Live.text()`` already joins OCR boxes with `` | ``).  The model answers two
separate questions:

* what the map currently shows (``read_map_surface``);
* whether a specific, visible label is safe to click for travel
  (``decide_map_action``).

Evidence basis (2026-12-19..26, 1538x870 Chinese client): a blue vertical
four-point star opens a ``思维图钉`` panel with ``快速移动``; blue circular event
badges open ``未知事件`` / event-objective panels with ``前往`` + ``追踪`` but no
``快速移动``; a building-floor map must not be mistaken for the city ground map;
``是否快速移动…并追踪目标`` is a confirmation for a nearest-pin + tracking
fallback, not permission to teleport directly to the selected objective.

The model is intentionally conservative.  Ambiguous OCR, an unexpected target,
a floor/indoor view, or a tracking-only panel never yields permission to click
``快速移动``.  It does not replace ``tasks.teleport.MapTeleport``; it is a small
pre-click gate that existing ``sc`` callers can reuse.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
from typing import Iterable, Sequence

KNOWN_REGIONS: tuple[str, ...] = (
    "首冠区", "金融区", "公司分部", "中心环塔", "哨区", "桥前区", "丰草区",
    "临河区", "福荣区", "教堂北区", "教堂南区", "布客区",
)
# A button must be its own normalized OCR line.  Substring tests are unsafe:
# "前往事件所在地点确认" (objective) contains "前往"; the confirmation sentence
# "是否快速移动…并追踪目标" contains "快速移动".
BUTTON_WORDS: tuple[str, ...] = ("快速移动", "前往", "追踪", "取消追踪", "确认", "确定", "是", "取消")
_WORLD_TOKENS = ("召唤马匹", "功能轮盘")
_MAP_PROGRESS_RE = re.compile(r"(?<!\d)\d+\s*/\s*240(?:\+)?(?!\d)")
_FLOOR_RE = re.compile(r"(?:地下)?[一二三四五六七八九十\d]+层")
_ENTRY_CUES = ("相关活动地点", "可获得奖励", "消耗精力", "奖励预览", "概率获得")
_KNOWN_MAP_LANDMARK = "及时报亭"  # fallback used by the existing real OCR fix


@dataclass(frozen=True)
class MapReading:
    """Structured reading of one OCR snapshot; no game state is mutated."""

    surface: str                 # world | map | confirmation | unknown
    layer: str                   # ground | floor | unknown
    panel_kind: str              # none | pin | event_unknown | event_objective | entry | confirmation | unknown
    panel_title: str = ""
    panel_heading: str = ""
    region: str = ""
    floor_label: str = ""
    buttons: tuple[str, ...] = ()
    quickmove_button: bool = False
    go_button: bool = False
    track_button: bool = False
    # Live 2026-12-31: after clicking 追踪 the same event panel later shows
    # the exact label 取消追踪.  Keep both states out of the teleport path.
    tracking_active: bool = False
    confirmation_tracks: bool = False
    compact_text: str = ""


@dataclass(frozen=True)
class MapDecision:
    """Advisory next step.  Only this module's caller may execute anything."""

    code: str
    next_step: str
    allow_click: bool = False
    allow_confirm: bool = False
    matched_alias: str = ""
    reading: MapReading | None = None


def _nfkc(value: object) -> str:
    return unicodedata.normalize("NFKC", str(value or ""))


def ocr_lines(text: object) -> tuple[str, ...]:
    """Split flattened OCR into display lines without inventing words.

    ``Live.text()`` historically uses `` | `` and some logs use newlines or
    Chinese vertical bars.  Surrounding punctuation/symbol noise from OCR is
    trimmed per line; interior text is preserved so non-buttons stay non-buttons.
    """
    if text is None:
        return ()
    if isinstance(text, str):
        raw: Iterable[object] = re.split(r"[|\r\n]+", _nfkc(text))
    else:
        raw = text  # already-separated OCR boxes/lines
    out: list[str] = []
    for item in raw:
        s = _nfkc(item)
        s = re.sub(r"\s+", "", s)
        s = s.strip("。，、；：！？,.;:!?\"'“”‘’()[]{}<>【】「」『』")
        if s:
            out.append(s)
    return tuple(out)


def _compact(lines: Sequence[str]) -> str:
    return "".join(lines).casefold()


def _infer_region(lines: Sequence[str]) -> str:
    if not lines:
        return ""
    first = lines[0]
    for name in sorted(KNOWN_REGIONS, key=len, reverse=True):
        if first.startswith(name):
            return name
    return ""


def read_map_surface(text: object) -> MapReading:
    """Classify OCR text without claiming that an unknown page is a map.

    ``surface == 'map'`` includes activity/dungeon detail panels drawn over the
    map, because their ``快速移动`` button is the same travel interaction.
    ``panel_kind`` says which kind of panel was actually evidenced.
    """
    lines = ocr_lines(text)
    compact = _compact(lines)
    buttons = tuple(b for b in BUTTON_WORDS if b in lines)
    quickmove = "快速移动" in buttons
    go_btn = "前往" in buttons
    tracking_active = "取消追踪" in buttons
    track_btn = "追踪" in buttons or tracking_active
    floor_match = _FLOOR_RE.search(compact)
    floor_label = floor_match.group(0) if floor_match else ""
    progress = bool(_MAP_PROGRESS_RE.search(compact) or "探索度" in compact)
    ground_label = "地面" in lines
    # The confirmation must be recognized before treating its substring
    # 快速移动 as a button.  Both observed variants are handled.
    if "是否快速移动" in compact:
        tracks = "追踪目标" in compact
        return MapReading(
            surface="confirmation", layer="unknown", panel_kind="confirmation",
            buttons=buttons, go_button=go_btn, track_button=track_btn,
            tracking_active=tracking_active,
            confirmation_tracks=tracks, compact_text=compact,
        )
    pin = "思维图钉" in compact
    unknown_event = "未知事件" in lines or "未知事件" in compact
    objective = "事件目标" in compact
    entry_cue = any(c in compact for c in _ENTRY_CUES)
    map_evidence = progress or ground_label or bool(floor_label) or _KNOWN_MAP_LANDMARK in compact
    world = (any(t in compact for t in _WORLD_TOKENS) and not map_evidence
             and not pin and not objective and not quickmove)
    if world:
        return MapReading(surface="world", layer="unknown", panel_kind="none", compact_text=compact)

    panel_evidence = pin or unknown_event or objective or entry_cue or quickmove or go_btn or track_btn
    layer = "floor" if floor_label else ("ground" if (ground_label or progress or panel_evidence) else "unknown")
    region = _infer_region(lines)
    panel_kind = "none"
    surface = "unknown"
    title = ""
    heading = ""
    if pin:
        panel_kind, surface, title = "pin", "map", "思维图钉"
        try:
            idx = next(i for i, line in enumerate(lines) if "思维图钉" in line)
            heading = lines[idx + 1] if idx + 1 < len(lines) else ""
        except StopIteration:
            heading = ""
    elif unknown_event or objective:
        panel_kind = "event_unknown" if unknown_event else "event_objective"
        surface = "map" if (map_evidence or quickmove or go_btn or track_btn or objective) else "unknown"
        title = "未知事件" if unknown_event else (lines[0] if lines else "")
    elif map_evidence or quickmove or entry_cue or go_btn or track_btn:
        # Activity/dungeon detail with a real Quick Move button, or a plain map.
        surface = "map"
        # Real 12/31 generic events (下水道出入口 / 饮食之间) have no
        # 未知事件/事件目标 header: their 前往 + 追踪 (or 取消追踪) buttons are
        # the only evidence.  Classify them as track-only, never as an entry.
        panel_kind = ("entry" if (quickmove or entry_cue)
                      else ("event_track_only" if (go_btn or track_btn or tracking_active)
                            else "none"))
        title = lines[0] if lines else ""
    elif not lines:
        return MapReading(surface="unknown", layer="unknown", panel_kind="none", compact_text="")
    return MapReading(
        surface=surface, layer=layer, panel_kind=panel_kind,
        panel_title=title, panel_heading=heading, region=region,
        floor_label=floor_label, buttons=buttons, quickmove_button=quickmove,
        go_button=go_btn, track_button=track_btn, tracking_active=tracking_active,
        compact_text=compact,
    )


def _aliases(requested: str | Iterable[str] | None) -> tuple[str, ...]:
    if requested is None:
        return ()
    raw: Iterable[object] = (requested,) if isinstance(requested, str) else requested
    out: list[str] = []
    for alias in raw:
        c = "".join(ocr_lines(str(alias))).casefold()
        if c and c not in out:
            out.append(c)
    return tuple(out)


def decide_map_action(
    reading: MapReading,
    requested: str | Iterable[str] | None,
    *,
    already_at_goal: bool = False,
    quickmove_already_authorized: bool = False,
) -> MapDecision:
    """Return a fail-closed travel recommendation for one OCR snapshot.

    ``requested`` must be visible text expected on the panel (Chinese location
    fragment, activity or dungeon name).  Gucia IDs such as ``TP0202`` never
    occur in game OCR and therefore intentionally do not match.

    A direct confirmation is allowed only when the caller states that it already
    obtained ``TELEPORT_READY`` and clicked that authorized Quick Move.  A
    nearest-pin-and-track confirmation never gets automatic approval here.
    """
    aliases = _aliases(requested)
    base = dict(reading=reading)
    if already_at_goal:
        return MapDecision("NOOP_ALREADY_AT_GOAL", "none", **base)
    if reading.surface == "world":
        return MapDecision("WORLD_READY", "none", **base)
    if reading.surface == "confirmation":
        if reading.confirmation_tracks:
            return MapDecision("TRACK_FALLBACK_CONFIRMATION", "manual_review_only", **base)
        if not aliases:
            return MapDecision("TARGET_REQUIRED", "none", **base)
        if not quickmove_already_authorized:
            return MapDecision("CONFIRMATION_NOT_AUTHORIZED", "manual_review_only", **base)
        return MapDecision("TELEPORT_CONFIRMATION_READY", "click_confirm", allow_confirm=True, **base)
    if reading.surface != "map":
        return MapDecision("NOT_A_MAP", "none", **base)
    if reading.layer == "floor":
        # Closing an event panel can reveal an indoor floor map; clicking a
        # star there is not the validated city-ground teleport operation.
        return MapDecision("WRONG_LAYER_FLOOR", "switch_to_ground_and_reobserve", **base)
    if not aliases:
        return MapDecision("TARGET_REQUIRED", "none", **base)
    kind = reading.panel_kind
    if kind == "none":
        return MapDecision("MAP_PLAIN_NO_PANEL", "inspect_markers_only", **base)
    if kind in ("event_unknown", "event_objective", "event_track_only"):
        return MapDecision("TRACK_ONLY_EVENT", "do_not_teleport", **base)
    if kind not in ("pin", "entry"):
        return MapDecision("INSUFFICIENT_EVIDENCE", "none", **base)
    if not reading.quickmove_button:
        if kind == "pin":
            return MapDecision("PIN_ACTION_NOT_CONFIRMED", "none", **base)
        if reading.track_button or reading.go_button:
            return MapDecision("TRACK_ONLY_OR_WALK_ENTRY", "do_not_teleport", **base)
        return MapDecision("INSUFFICIENT_EVIDENCE", "none", **base)
    if kind == "pin":
        visible = "".join(ocr_lines(reading.panel_heading))
    else:
        visible = "".join(ocr_lines(reading.panel_title))
    hay = visible.casefold()
    if not hay:
        return MapDecision("INSUFFICIENT_EVIDENCE", "none", **base)
    matched = next((a for a in aliases if a in hay), "")
    if not matched:
        return MapDecision("TARGET_MISMATCH", "close_or_inspect_other_marker_only", **base)
    # Pin on a ground city map, or a recognised activity/dungeon entry panel.
    # The caller still has to decide whether the business action is wanted.
    return MapDecision("TELEPORT_READY", "click_quickmove", allow_click=True,
                       matched_alias=matched, **base)


def evaluate_map_text(text: object, requested: str | Iterable[str] | None, **kwargs) -> MapDecision:
    """Convenience wrapper: OCR text -> reading -> decision (still no I/O)."""
    return decide_map_action(read_map_surface(text), requested, **kwargs)


__all__ = [
    "KNOWN_REGIONS", "BUTTON_WORDS", "MapReading", "MapDecision", "ocr_lines",
    "read_map_surface", "decide_map_action", "evaluate_map_text",
]
