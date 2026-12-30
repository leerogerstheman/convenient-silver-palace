"""只读识别诊断（minimal recognition doctor）。

给游戏更新/改 UI 后先用它看一眼：当前画面被现有 ``sc.screens.detect`` 判成
什么、七个状态模板的峰值相关度、实际 OCR 候选文字。**绝不发送输入**：
不点击、不按键、不移动鼠标、不切前台，也不修改模板、配置或存档。
实机模式只调用 ``Game.frame(focus=False)`` 做一次只读抓帧。

CLI::

    python -X utf8 main.py diagnose shot.png [--expect world] [--json]
    python -X utf8 main.py diagnose            # 只读抓当前游戏画面
"""

from __future__ import annotations

import math
import os
import time

import cv2

from sc.game import BASE_H, BASE_W, Game
from sc.game_lang import canonicalize_text
from sc.vision import TemplateBank, imread

SCHEMA = 1

# Keep this order/thresholds aligned with sc.screens.detect.  These are the
# templates that drive the cheap state checks; the rest of templates/ is for
# task-specific widgets and will be added here only when its module adopts the
# same diagnostic contract.
STATE_TEMPLATES = (
    ("loading", 0.80),
    ("world_minimap", 0.65),
    ("world_hud", 0.85),
    ("menu_city_events", 0.90),
    ("menu_page2_tag", 0.85),
    ("agenda_title", 0.88),
    ("roaming_header", 0.88),
)


def template_inventory(bank: TemplateBank | None = None) -> dict:
    """Load every PNG template once and report unreadable files."""
    bank = bank or TemplateBank()
    try:
        names = sorted(n for n in os.listdir(bank.dir) if n.lower().endswith(".png"))
    except OSError as exc:
        return {"total": 0, "loaded": 0, "invalid": ["<template directory: %s>" % exc]}
    invalid = []
    for fn in names:
        try:
            tpl = bank.get(os.path.splitext(fn)[0])
            if getattr(tpl, "size", 0) == 0:
                invalid.append(fn)
        except Exception as exc:  # noqa: BLE001 - diagnostics must report, not crash
            invalid.append("%s: %s" % (fn, type(exc).__name__))
    return {"total": len(names), "loaded": len(names) - len(invalid), "invalid": invalid}


def best_template(frame, bank: TemplateBank, name: str) -> dict:
    """Peak TM_CCOEFF_NORMED score for *name* over the whole frame."""
    tpl = bank.get(name)
    h, w = tpl.shape[:2]
    if h > frame.shape[0] or w > frame.shape[1]:
        return {"name": name, "score": None, "box": None, "status": "template_larger_than_frame"}
    res = cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED)
    _min_v, max_v, _min_l, max_l = cv2.minMaxLoc(res)
    score = float(max_v)
    if not math.isfinite(score):
        score = None
    x, y = int(max_l[0]), int(max_l[1])
    return {"name": name, "score": score, "box": [x, y, w, h],
            "center": [x + w // 2, y + h // 2], "status": "ok"}


def diagnose_frame(frame, *, expected: str | None = None, bank: TemplateBank | None = None,
                   ocr=None, min_score: float = 0.5, mode: str = "frame",
                   source: str = "") -> dict:
    """Inspect one normalised BGR frame without any input or persistent writes.

    ``expected`` is one of ``sc.screens.SCREENS``. A mismatch is not an error
    in the diagnostic itself: the report says ``match=False`` so the CLI can
    return 2 for scripts while still showing the full evidence.  ``ocr`` is
    injectable for tests; production uses the same singleton OCR as the app.
    """
    if not hasattr(frame, "shape") or getattr(frame, "ndim", 0) not in (2, 3):
        raise TypeError("diagnose_frame requires a numpy image")
    if getattr(frame, "ndim", 0) == 2:
        frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
    source_h, source_w = int(frame.shape[0]), int(frame.shape[1])
    normalized = (source_w != BASE_W or source_h != BASE_H)
    if normalized:
        # Same normalisation as Game.frame(): saved 1920x1080 / other-size
        # screenshots must be compared on the base coordinate system the
        # template thresholds were recorded at.
        frame = cv2.resize(frame, (BASE_W, BASE_H), interpolation=cv2.INTER_AREA)

    from sc import screens
    if expected is not None and expected not in screens.SCREENS:
        raise ValueError("unknown expected screen %r (valid: %s)" % (expected, ", ".join(screens.SCREENS)))

    bank = bank or TemplateBank()
    t0 = time.perf_counter()
    inventory = template_inventory(bank)
    tpl_report = []
    for name, threshold in STATE_TEMPLATES:
        try:
            item = best_template(frame, bank, name)
        except Exception as exc:  # noqa: BLE001 - one missing asset must not hide the others
            item = {"name": name, "score": None, "box": None,
                    "status": "unreadable: %s: %s" % (type(exc).__name__, exc)}
        item["threshold"] = float(threshold)
        item["matched"] = (item.get("score") is not None
                           and item["status"] == "ok" and item["score"] >= threshold)
        tpl_report.append(item)
    tpl_ms = (time.perf_counter() - t0) * 1000.0

    report: dict = {
        "schema": SCHEMA,
        "read_only": True,
        "mode": mode,
        "source": source,
        "image": {"width": int(frame.shape[1]), "height": int(frame.shape[0]),
                  "source_width": source_w, "source_height": source_h,
                  "normalized": normalized},
        "template_inventory": inventory,
        "templates": tpl_report,
        "expected": expected,
        "screen": None,
        "match": None,
        "ocr": {"min_score": float(min_score), "candidate_count": 0, "candidates": []},
        "warnings": [],
    }
    if inventory.get("invalid"):
        report["warnings"].append("部分模板无法读取：" + ", ".join(inventory["invalid"]))

    # Run the real production classifier on this exact frame.  focus=False is
    # explicit: a diagnostic must never pull the game window to the foreground.
    detect0 = time.perf_counter()
    try:
        game = Game()
        game.bank = bank
        report["screen"] = screens.detect(game, frame=frame, ocr_fallback=True, focus=False)
    except Exception as exc:  # noqa: BLE001
        report["detect_error"] = "%s: %s" % (type(exc).__name__, exc)
        report["warnings"].append("状态分类器执行失败；无法给出屏幕结论。")
    report["detect_ms"] = round((time.perf_counter() - detect0) * 1000.0, 1)

    ocr0 = time.perf_counter()
    try:
        if ocr is None:
            from sc.actions import get_ocr
            ocr = get_ocr()
        hits = ocr.read(frame, min_score=min_score)
        candidates = []
        for text, score, box in hits:
            candidates.append({
                "text": str(text),
                "canonical": canonicalize_text(str(text)),
                "score": round(float(score), 4),
                "box": [int(v) for v in box],
            })
        report["ocr"] = {"min_score": float(min_score), "candidate_count": len(candidates),
                         "candidates": candidates}
    except Exception as exc:  # noqa: BLE001 - template/classifier evidence is still useful
        report["ocr_error"] = "%s: %s" % (type(exc).__name__, exc)
        report["warnings"].append("OCR 候选文字读取失败；模板与屏幕分类仍可参考。")
    report["ocr_ms"] = round((time.perf_counter() - ocr0) * 1000.0, 1)
    report["template_ms"] = round(tpl_ms, 1)

    report["ok"] = "detect_error" not in report and "ocr_error" not in report
    if expected is not None:
        report["match"] = (report["screen"] == expected)
    report["notes"] = [
        "只读诊断：未点击、未按键、未移动鼠标、未切换前台，也未修改模板/配置/存档。",
        "模板 score 是整帧 TM_CCOEFF_NORMED 峰值（1.0 最像），matched 按 sc.screens.detect 的阈值判定。",
        "screen 来自当前 sc.screens.detect；unknown 可能是过渡/遮挡帧，也可能意味着 UI 或尺寸发生了变化。",
        "本报告只给证据，不自动重录或改写模板。",
    ]
    return report


def diagnose_image(path: str, **kw) -> dict:
    """Diagnose a saved screenshot; safe with the game closed."""
    frame = imread(path)
    return diagnose_frame(frame, mode="image", source=os.path.abspath(path), **kw)


def diagnose_live(game: Game, **kw) -> dict:
    """Capture one read-only frame (no focus change) and diagnose it."""
    # Non-admin helper processes start virtual-DPI-unaware.  Without this the
    # Win32 client rect is reported in 1536x864 virtual pixels while BitBlt
    # uses physical pixels, so the capture includes desktop strips and OCR /
    # template scores describe the wrong image.  Setting awareness is local
    # to this process and sends no game input (2026-12-31 live evidence).
    from sc import w32
    w32.set_dpi_aware()
    frame = game.frame(focus=False)
    return diagnose_frame(frame, mode="live", source="game", **kw)


def format_report(report: dict, *, top: int = 20) -> str:
    """Compact human-readable report for the CLI."""
    img = report.get("image") or {}
    lines = ["CSP 识别诊断（只读，不点击/不聚焦/不改模板）"]
    size = "%sx%s" % (img.get("width", "?"), img.get("height", "?"))
    if img.get("normalized"):
        size = "源 %sx%s → 规范 %s" % (img.get("source_width", "?"), img.get("source_height", "?"), size)
    lines.append("画面: %s  来源: %s" % (size, report.get("source") or report.get("mode", "")))
    screen = report.get("screen")
    expected = report.get("expected")
    if report.get("detect_error"):
        lines.append("状态分类器: 执行失败 — %s" % report["detect_error"])
    else:
        verdict = "识别结果: %s" % screen
        if expected is not None:
            verdict += "（期望 %s → %s）" % (expected, "匹配" if report.get("match") else "不匹配")
        lines.append(verdict)
    inv = report.get("template_inventory") or {}
    lines.append("模板资产: %s/%s 可读" % (inv.get("loaded", "?"), inv.get("total", "?")))
    lines.append("关键模板（峰值相关度 / 判定阈值）:")
    for item in report.get("templates", []):
        score = item.get("score")
        score_s = "  n/a " if score is None else "%6.3f" % score
        mark = "HIT " if item.get("matched") else "miss"
        box = item.get("box")
        at = " @ (%d,%d)" % (box[0], box[1]) if box else ""
        status = "" if item.get("status") == "ok" else " [%s]" % item.get("status")
        lines.append("  %s %-20s %s / %.2f%s%s" % (mark, item.get("name", "?"), score_s,
                                                   float(item.get("threshold", 0.0)), at, status))
    ocr_report = report.get("ocr") or {}
    cands = ocr_report.get("candidates") or []
    lines.append("OCR 候选文字（显示前 %d / 共 %d 条，分数最低阈值 %.2f）:" % (
        min(top, len(cands)), int(ocr_report.get("candidate_count", len(cands))),
        float(ocr_report.get("min_score", 0.5))))
    if report.get("ocr_error"):
        lines.append("  OCR 失败: %s" % report["ocr_error"])
    elif not cands:
        lines.append("  （无候选文字）")
    else:
        for c in cands[:max(0, int(top))]:
            box = c.get("box") or [0, 0, 0, 0]
            canonical = c.get("canonical") or c.get("text", "")
            lines.append("  %.3f (%d,%d,%d,%d) %r%s" % (
                float(c.get("score", 0.0)), box[0], box[1], box[2], box[3],
                c.get("text", ""),
                "" if canonical == c.get("text") else " → %r" % canonical))
    for warning in report.get("warnings", []):
        lines.append("警告: " + warning)
    tms = report.get("template_ms")
    dms = report.get("detect_ms")
    oms = report.get("ocr_ms")
    if tms is not None and dms is not None and oms is not None:
        lines.append("耗时: 模板 %.0fms · 分类器 %.0fms · OCR %.0fms" % (tms, dms, oms))
    from sc import screens
    lines.append("结论词表: " + ", ".join(screens.SCREENS))
    return "\n".join(lines)


__all__ = ["STATE_TEMPLATES", "best_template", "template_inventory", "diagnose_frame",
           "diagnose_image", "diagnose_live", "format_report"]
