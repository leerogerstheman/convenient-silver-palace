"""Stamina settlement OCR parsing and cost reconciliation (pure, offline).

Why this module exists (incident 2026-12-27 17:40):
  The daily stamina run really spent 30 (stamina 59 -> 29) and the plan
  expected 30, but the settlement OCR reading became ``3``.  The old code
  ran a single regex over the pipe-joined OCR text, accepted any 1-3 digit
  number as authoritative and overwrote the planned cost.  The runner then
  failed a correct run because 3 != 30, ignoring the measured delta of 30.

Design:
  * ``parse_settlement_reading`` extracts the cost after the "消耗" label
    from real OCR items (text + score + box).  It repairs digit-split tokens
    only when they are visually adjacent on the same line (or adjacent in a
    plain-text fallback), and reports ambiguity/missing instead of guessing.
  * ``reconcile_stamina_cost`` combines per-round OCR evidence, the planned
    per-round cost and the measured stamina delta.  OCR readings in a legal
    tier (30/60) stay authoritative for the amount actually charged; an
    invalid/anomalous reading is never allowed to veto a deduction that the
    measured stamina delta clearly confirms, while a reading that matches the
    measured deduction can still expose a genuine under/over-charge.
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata

LEGAL_COST_TIERS = (30, 60)
MAX_REGEN = 15            # max natural recovery (stamina points) tolerated over a run
MAX_COST_DIGITS = 3       # same bound the old regex used for a cost number
_COLON_CHARS = ":：﹕"     # NFKC already folds most of these to ':'


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _normalize(text) -> str:
    """Fold full-width digits/punctuation and drop whitespace inside a token."""
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.replace("：", ":").replace("﹕", ":")
    return re.sub(r"\s+", "", s)


def _valid_box(box) -> bool:
    if not isinstance(box, (tuple, list)) or len(box) != 4:
        return False
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box)


def _prepare_items(text, items):
    """Return (prepared_tokens, use_geometry)."""
    prepared = []
    if items:
        for idx, item in enumerate(items):
            try:
                raw_text = item[0]
                score = float(item[1]) if len(item) > 1 else 0.0
                box = item[2] if len(item) > 2 else None
            except Exception:  # noqa: BLE001
                continue
            norm = _normalize(raw_text)
            if not norm:
                continue
            prepared.append({"index": idx, "text": norm, "raw": str(raw_text),
                             "score": score, "box": tuple(box) if _valid_box(box) else None})
        if prepared:
            return prepared, all(tok["box"] is not None for tok in prepared)
    # Plain text fallback (legacy tests / cache unavailable).  Live.text()
    # joins OCR items with " | ", so those boundaries are the token boundaries.
    raw = str(text or "")
    parts = raw.split("|")
    for idx, part in enumerate(parts):
        norm = _normalize(part)
        if norm:
            prepared.append({"index": idx, "text": norm, "raw": str(part),
                             "score": None, "box": None})
    return prepared, False


def _right_candidates(anchor_idx, prepared, use_geometry):
    anchor = prepared[anchor_idx]
    if not use_geometry:
        return prepared[anchor_idx + 1:], None
    ax, ay, aw, ah = anchor["box"]
    acy = ay + ah / 2.0
    out = []
    for j, tok in enumerate(prepared):
        if j == anchor_idx:
            continue
        x, y, w, h = tok["box"]
        cy = y + h / 2.0
        # Same visual line: centre aligned within a fraction of the taller box.
        if abs(cy - acy) <= max(6.0, 0.6 * max(ah, h)):
            if x + w > ax:       # strictly to the right (or overlapping anchor tail)
                out.append(tok)
    out.sort(key=lambda tok: (tok["box"][0], tok["index"]))
    return out, anchor["box"]


def _continue_digits(prepared, anchor_idx, initial_digits, use_geometry, candidates, anchor_box):
    """Collect digit fragments immediately following the anchor on the same line."""
    digits = initial_digits or ""
    used_tokens = 0
    prev_box = anchor_box
    for tok in candidates:
        s = tok["text"]
        if use_geometry:
            x, y, w, h = tok["box"]
            px, py, pw, ph = prev_box
            gap = x - (px + pw)
            ref_h = max(ph, h, 1.0)
            tol = max(6.0, 1.0 * ref_h)
            if gap > tol:
                break
            if gap < -max(3.0, 0.25 * ref_h):
                continue
        if not digits:
            if all(ch in _COLON_CHARS for ch in s):
                if use_geometry:
                    prev_box = tok["box"]
                continue
            m = re.fullmatch(r"[:：xX×]?(\d+)", s)
            if not m:
                break
            add = m.group(1)
            if len(add) > MAX_COST_DIGITS:
                digits = add
                used_tokens += 1
                break
            digits = add
            used_tokens += 1
            if use_geometry:
                prev_box = tok["box"]
            if len(digits) >= 2:
                break
            continue
        # Already have a (single) digit from the anchor; only a pure digit
        # fragment may continue it, and only up to the old 3-digit bound.
        if len(digits) >= 2:
            break
        if not re.fullmatch(r"\d+", s):
            break
        if len(digits) + len(s) > MAX_COST_DIGITS:
            break
        digits += s
        used_tokens += 1
        if use_geometry:
            prev_box = tok["box"]
        if len(digits) >= 2:
            break
    return digits, used_tokens


def parse_settlement_reading(text: str = "", items=None) -> dict:
    """Extract the cost shown after "消耗" on the settlement page.

    Parameters
    ----------
    text: OCR text as returned by ``Live.text()`` (used as fallback / raw record).
    items: optional list of ``(text, score, box)`` from the same OCR call, where
        box is ``(x, y, w, h)`` in frame pixels.

    Returns a JSON-serialisable dict.  ``reading`` is an int only when exactly
    one candidate value was found; ``status`` is ``ok`` / ``missing`` /
    ``ambiguous`` / ``invalid``.  ``valid_tier`` says whether the reading is a
    legally chargeable tier (30 or 60); an OCR reading like 3 is returned as-is
    with ``valid_tier=False`` -- it is evidence, not a trusted cost.
    """
    prepared, use_geometry = _prepare_items(text, items)
    candidates = []
    for idx, tok in enumerate(prepared):
        s = tok["text"]
        start = 0
        while True:
            pos = s.find("消耗", start)
            if pos < 0:
                break
            start = pos + len("消耗")
            after = s[start:]
            m = re.match(r"[:：xX×]?(\d+)", after)
            if m:
                initial = m.group(1)
            elif re.fullmatch(r"[:：]*", after):
                initial = ""
            else:
                # "消耗" followed by unrelated wording, e.g. a description
                # mentioning consumption; not the settlement cost label.
                continue
            # Only tokenize after the anchor when it might continue digits.
            candidates_right, anchor_box = _right_candidates(idx, prepared, use_geometry)
            digits, used = _continue_digits(prepared, idx, initial, use_geometry,
                                             candidates_right, anchor_box)
            if not digits:
                continue
            value = int(digits) if len(digits) <= 6 else None
            candidates.append({
                "value": value,
                "digits": digits[:24],
                "repaired": used > 0,
                "continued_tokens": used,
                "box": list(tok["box"]) if tok["box"] is not None else None,
                "token": tok["raw"],
                "context": after[:40],
            })
            break
    values = [c["value"] for c in candidates if c["value"] is not None]
    distinct = sorted(set(values))
    if not candidates:
        status, reading, reason = "missing", None, "no_cost_after_label"
    elif not values:
        status, reading, reason = "invalid", None, "unparseable_digits"
    elif len(distinct) > 1:
        status, reading, reason = "ambiguous", None, "multiple_cost_values"
    else:
        status, reading, reason = "ok", distinct[0], ""
    repaired = any(c["repaired"] for c in candidates
                   if reading is None or c["value"] == reading)
    return {
        "status": status,
        "reading": reading,
        "digits": (candidates[0]["digits"] if len(distinct) == 1 and candidates else None),
        "valid_tier": bool(reading is not None and reading in LEGAL_COST_TIERS),
        "repaired": bool(repaired),
        "reason": reason,
        "candidates": candidates,
        "raw_values": values,
        "used_geometry": bool(use_geometry and items),
    }


# --------------------------------------------------------------------- evidence
def _box_in_uid_strip(box, frame) -> bool:
    """True when an OCR box overlaps the UID strip that mask_uid blacks out."""
    try:
        height, width = int(frame.shape[0]), int(frame.shape[1])
        x, y, w, h = (float(v) for v in box)
    except Exception:  # noqa: BLE001
        return False
    x1 = width * 400.0 / 1538.0
    y0 = height - height * 38.0 / 870.0
    return x < x1 and (y + h) > y0


def redact_uid_items(items, frame=None) -> list[dict]:
    """Serialise OCR items for a persistent sidecar, redacting the UID strip.

    Mirrors sc.shots_cleanup.mask_uid (bottom-left strip, 1538x870 baseline).
    The PNG itself is saved through Live.save(), which applies the same mask.
    """
    width = height = None
    try:
        if frame is not None:
            height, width = int(frame.shape[0]), int(frame.shape[1])
    except Exception:  # noqa: BLE001
        width = height = None
    out = []
    if not items:
        return out
    for item in items:
        try:
            txt, score, box = item[0], item[1], item[2]
        except Exception:  # noqa: BLE001
            continue
        box_list = list(box) if _valid_box(box) else None
        shown = str(txt)
        if width and height and box_list and _box_in_uid_strip(box_list, frame):
            shown = "[UID区域已遮挡]"
        out.append({"text": shown, "score": float(score) if score is not None else None,
                    "box": box_list})
    return out


def write_settlement_evidence(live, frame, text, items, parsed, planned_cost,
                              suspicious=False, now=None) -> dict:
    """Save the settlement frame (masked by Live.save) plus OCR/box sidecar.

    Returns {"frame": path|None, "json": path|None}.  Never raises: evidence is
    useful but must not abort a claim that already happened.
    """
    out = {"frame": None, "json": None}
    try:
        save = getattr(live, "save", None)
        if frame is None or not callable(save):
            return out
        stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now)) if now is not None \
            else time.strftime("%Y%m%d_%H%M%S")
        ms = int((time.time() % 1.0) * 1000) if now is None else int((float(now) % 1.0) * 1000)
        tag = "suspect" if suspicious else "ok"
        stem = f"settle_cost_{tag}_{stamp}_{ms:03d}"
        path = save(stem, frame)
        if not path:
            return out
        path = str(path)
        out["frame"] = path
        json_path = os.path.splitext(path)[0] + ".json"
        safe_items = redact_uid_items(items, frame)
        if safe_items:
            safe_text = " | ".join(str(it["text"]) for it in safe_items)
        else:
            # No boxes available: redact by matching raw item boxes against the strip.
            safe_text = str(text or "")
            for it in (items or []):
                try:
                    t0, b0 = it[0], it[2]
                except Exception:  # noqa: BLE001
                    continue
                if _box_in_uid_strip(b0, frame):
                    safe_text = safe_text.replace(str(t0), "[UID区域已遮挡]")
        payload = {
            "version": 1,
            "captured_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)) if now is not None
            else time.strftime("%Y-%m-%d %H:%M:%S"),
            "planned_cost": int(planned_cost) if _is_int(planned_cost) else planned_cost,
            "suspicious": bool(suspicious),
            "ocr_text": safe_text,
            "items": safe_items,
            "parsed": parsed,
            "frame": os.path.basename(path),
        }
        try:
            os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
            with open(json_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=1)
            out["json"] = json_path
        except Exception:  # noqa: BLE001
            out["json"] = None
        return out
    except Exception:  # noqa: BLE001
        return out


# ------------------------------------------------------------------ reconcile
def _fmt_values(values) -> str:
    return "/".join(str(v) for v in values)


def _consistent(actual: int, delta: int, max_regen: int) -> bool:
    """Natural recovery only slows the observed drop: actual-max_regen <= delta <= actual."""
    if actual is None or delta is None:
        return False
    regen = actual - delta
    return 0 <= regen <= max_regen


def reconcile_stamina_cost(exp_cost, claimed_costs, delta, evidence=None,
                           max_regen: int = MAX_REGEN) -> dict:
    """Cross-check settlement readings against the planned and measured cost.

    ``claimed_costs`` are the per-claimed-round effective costs produced by
    Trainer.run.  ``evidence`` (``claimed_cost_evidence``) marks each as a
    trusted legal-tier OCR reading or a provisional expected cost.  Without
    evidence (older callers/mocks) ints in {30,60} are treated as trusted OCR
    readings and other ints as raw anomalous readings.
    """
    exp_cost = int(exp_cost)
    costs = [int(c) for c in (claimed_costs or []) if _is_int(c)]
    delta = int(delta) if _is_int(delta) else None
    base = {"ok": False, "exp_cost": exp_cost, "delta": delta, "mode": "",
            "total": None, "trusted_total": None, "regen": None,
            "raw_values": [], "ocr_readings": [], "missing_count": 0,
            "detail": "", "repaired": False}
    if not costs:
        # No OCR evidence at all: keep the historical delta-only semantics.
        if delta is None:
            base.update(ok=True, mode="none_unverified", detail="")
        elif delta == exp_cost:
            base.update(ok=True, mode="delta_only", total=exp_cost, regen=0, detail="")
        else:
            base.update(ok=False, mode="delta_only_bad", total=exp_cost,
                        detail=f"精力消耗 {delta}，预期 {exp_cost}")
        return base

    recs = []
    have_evidence = (isinstance(evidence, (list, tuple)) and len(evidence) == len(costs)
                     and all(isinstance(e, dict) for e in evidence))
    if have_evidence:
        for c, ev in zip(costs, evidence):
            reading = ev.get("reading")
            reading = int(reading) if _is_int(reading) else None
            expected = ev.get("expected")
            expected = int(expected) if _is_int(expected) and expected > 0 else None
            trusted = bool(ev.get("trusted")) and reading is not None and reading in LEGAL_COST_TIERS
            recs.append({"trusted": trusted, "value": reading if trusted else None,
                         "raw": None if trusted else reading,
                         "reading": reading,
                         "expected": expected if expected is not None else (reading if trusted else None),
                         "missing": (not trusted) and reading is None,
                         "repaired": bool(ev.get("repaired"))})
    else:
        for c in costs:
            if c in LEGAL_COST_TIERS:
                recs.append({"trusted": True, "value": c, "raw": None, "reading": c,
                             "expected": c, "missing": False, "repaired": False})
            else:
                recs.append({"trusted": False, "value": None, "raw": c, "reading": c,
                             "expected": None, "missing": False, "repaired": False})

    trusted = [r for r in recs if r["trusted"]]
    suspects = [r for r in recs if not r["trusted"]]
    trusted_sum = sum(r["value"] for r in trusted)
    trusted_mismatch = [r for r in trusted if r["expected"] is not None and r["value"] != r["expected"]]
    raw_values = [r["raw"] for r in suspects if r["raw"] is not None]
    missing_count = sum(1 for r in suspects if r["missing"])
    repaired = any(r["repaired"] for r in trusted)
    base.update(trusted_total=trusted_sum, repaired=repaired,
                raw_values=raw_values, missing_count=missing_count,
                ocr_readings=[r["value"] for r in trusted])

    if not suspects:
        total = trusted_sum
        base["total"] = total
        if trusted_mismatch or total != exp_cost:
            # A legal-tier OCR reading can still be a misread of another legal
            # tier (e.g. 30 shown/read as 60).  If the OCR total differs from
            # the plan AND the measured delta uniquely fits the planned cost
            # (not the OCR total), the measured deduction overrides the OCR.
            # Same-total per-round swaps stay failed: the delta cannot tell
            # which round was charged which tier.
            if total != exp_cost and delta is not None \
                    and not _consistent(total, delta, max_regen) \
                    and _consistent(exp_cost, delta, max_regen):
                base.update(ok=True, mode="delta_overrode_ocr", total=exp_cost,
                            regen=exp_cost - delta, detail="")
                return base
            if trusted_mismatch:
                detail = (f"结算页每轮读数 {'/'.join(str(r['value']) for r in trusted)} "
                          f"与所选档位 {'/'.join(str(r['expected']) for r in trusted)} 不符"
                          f"（合计 {total}，预期 {exp_cost}）")
            else:
                detail = f"结算页确认消耗 {total}，预期 {exp_cost}"
            base.update(ok=False, mode="ocr_mismatch", detail=detail)
            return base
        if delta is None:
            base.update(ok=True, mode="ocr", regen=None, detail="")
            return base
        regen = total - delta
        if 0 <= regen <= max_regen:
            base.update(ok=True, mode="ocr", regen=regen, detail="")
            return base
        if delta > total:
            detail = (f"实测精力扣除 {delta}，超过结算页确认的 {total}（多扣 {delta - total}）")
            mode = "delta_over"
        else:
            detail = (f"实测精力仅扣除 {delta}，比结算页确认的 {total} 少 {total - delta}"
                      f"（超过自然恢复容差 {max_regen}）")
            mode = "delta_under"
        base.update(ok=False, mode=mode, regen=regen, detail=detail)
        return base

    # ---- at least one anomalous/missing settlement reading -----------------
    unknown_expected = any(r["expected"] is None for r in suspects)
    if unknown_expected:
        # Legacy callers without per-round evidence: only the planned total is known.
        planned_total = exp_cost
        effective_total = trusted_sum + max(0, exp_cost - trusted_sum)
    else:
        planned_total = sum(r["expected"] for r in recs if r["expected"] is not None)
        effective_total = trusted_sum + sum(r["expected"] for r in suspects)
    base["total"] = effective_total
    if trusted_mismatch or planned_total != exp_cost:
        if trusted_mismatch:
            detail = (f"结算页每轮读数 {'/'.join(str(r['value']) for r in trusted)} "
                      f"与所选档位 {'/'.join(str(r['expected']) for r in trusted)} 不符"
                      f"（合计 {trusted_sum}，预期 {exp_cost}）")
        else:
            detail = (f"结算/暂估消耗合计 {effective_total}，预期 {exp_cost}"
                      f"（已领奖轮次与计划不一致）")
        base.update(ok=False, mode="ocr_mismatch", detail=detail)
        return base

    has_invalid = bool(raw_values)
    missing_expected = sum((r["expected"] or 0) for r in suspects if r["missing"])
    raw_total = trusted_sum + sum(raw_values) + missing_expected

    if delta is None:
        if has_invalid:
            detail = (f"结算页OCR读数 {_fmt_values(raw_values)} 异常（合法档位仅 30/60），"
                      f"且精力读数不可用，无法确认实际消耗（预期 {exp_cost}）")
            base.update(ok=False, mode="ocr_invalid_unverified", detail=detail)
        else:
            # Only unreadable settlement text; nothing contradicts the claim.
            base.update(ok=True, mode="missing_unverified", regen=None, detail="")
        return base

    plan_regen = exp_cost - delta
    plan_ok = 0 <= plan_regen <= max_regen
    raw_conflict = False
    raw_regen = None
    if has_invalid and raw_total != exp_cost:
        raw_regen = raw_total - delta
        raw_conflict = 0 <= raw_regen <= max_regen
    if raw_conflict:
        detail = (f"结算页OCR读数 {_fmt_values(raw_values)} 异常（合法档位仅 30/60），"
                  f"但与实测精力扣除 {delta}（允许自然恢复 0–{max_regen}）不矛盾，"
                  f"无法确认计划消耗 {exp_cost}")
        base.update(ok=False, mode="ocr_invalid_plausible", regen=raw_regen, detail=detail)
        return base
    if has_invalid and plan_ok:
        base.update(ok=True, mode="delta_bad_ocr", regen=plan_regen, total=exp_cost, detail="")
        return base
    if not has_invalid and delta == exp_cost:
        # No settlement reading at all: only an exact measured drop confirms the
        # planned cost.  A smaller drop could be natural recovery OR a real
        # under-charge, and without OCR there is nothing to tell them apart.
        base.update(ok=True, mode="delta_missing_ocr", regen=0, total=exp_cost, detail="")
        return base
    if has_invalid:
        detail = (f"结算页OCR读数 {_fmt_values(raw_values)} 异常（合法档位仅 30/60）；"
                  f"实测精力扣除 {delta}，与预期 {exp_cost} 不符（自然恢复容差 0–{max_regen}）")
    else:
        detail = (f"结算页未读到消耗；实测精力扣除 {delta} 与预期 {exp_cost} 不符，"
                  f"无结算读数时无法区分自然恢复与少扣，需实测恰好扣 {exp_cost}")
    base.update(ok=False, mode="delta_mismatch", regen=plan_regen, detail=detail)
    return base
