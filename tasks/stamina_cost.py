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
    per-round cost and the observed NET stamina drop (opening - closing).
    Natural recovery is income during the run: closing = opening + recovery -
    consumed, therefore consumed = opening + recovery - closing.  A trusted
    legal-tier OCR reading stays authoritative for the amount actually charged,
    with one explicit display-conversion rule (incidents 2026-12-29/30):
    choosing the x60 double-reward tier makes the settlement page show several
    "双倍" reward badges while its cost line still prints the BASE price
    "消耗：30"; the stamina balance really drops 60 per claim.  When the
    selected tier is 60, the same OCR snapshot cleanly reads 30, and at least
    MIN_DOUBLE_BADGES separate reward tokens read exactly "双倍", the displayed
    30 is converted to the actual 60 (30 x 2) and the basis is carried in the
    evidence.  A page that already prints 60 stays 60; a normal x30 claim stays
    30; missing/ambiguous/invalid/repaired readings and too few badges are
    never converted, so genuine mismatches remain visible.  The measured
    stamina net drop is still cross-checked afterwards; a drop that proves a
    different actual charge keeps the run failed instead of being excused.
    Otherwise a trusted legal-tier OCR reading is authoritative, and the
    non-negative residual total - net_drop is reported as natural recovery,
    never as a smaller deduction.  When OCR is missing, the planned total is
    accepted while that residual is inside the documented recovery allowance;
    a drop too small to be explained by recovery, or larger than the plan,
    still fails.  Real charges are discrete 30/60 tiers, so a legal undercharge
    is at least 30 points and cannot hide inside a <=15 point recovery residual.
    An invalid/anomalous OCR value is never allowed to veto a charge that both
    the plan and the measured net drop clearly confirm, while a value that
    matches the measured net drop can still expose a genuine under/over-charge.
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
BASE_COST_TIER = 30       # single-copy / base price printed by the settlement page
DOUBLE_BONUS_COST_TIER = 60   # x60 "2倍奖励" tier actually charged (30 x 2)
MIN_DOUBLE_BADGES = 2     # real x60 settlements showed 3 (12-30) or 4 (12-29) badges
DOUBLE_BADGE_TEXT = "双倍"
DOUBLE_BASE_DISPLAY = "double_bonus_base_display"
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
    # Reward badges are separate OCR tokens on the settlement page.  Count
    # only tokens that read exactly "双倍" (after NFKC/whitespace folding), so
    # prose containing the word or a lone stray token cannot establish the
    # double-reward display on its own.
    double_tokens = [tok for tok in prepared if tok["text"] == DOUBLE_BADGE_TEXT]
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
        "double_badges": len(double_tokens),
        "double_badge_boxes": [list(tok["box"]) if tok["box"] is not None else None
                               for tok in double_tokens],
    }


def resolve_settlement_charge(parsed, selected_cost) -> dict:
    """Map the settlement page's displayed cost to the actual per-round charge.

    Observed on 2026-12-29 (4 badges) and 2026-12-30 (3 badges): choosing
    "消耗x60获取2倍奖励" makes the settlement page show several "双倍" reward
    badges next to the rewards, but its cost line still prints the BASE tier
    "消耗：30".  The stamina balance really drops by 60 per claim, so the page
    is displaying the single-copy price next to doubled rewards.

    Conversion is deliberately narrow and applies only when ALL hold:
      * ``selected_cost`` is 60 (claim_reward already clicked the option whose
        OCR text contained "60" and "2倍/双倍/两倍");
      * the same settlement snapshot has a clean, unrepaired, unambiguous
        legal-tier reading of exactly 30 (the base price);
      * at least ``MIN_DOUBLE_BADGES`` separate OCR tokens read exactly "双倍".
    Then effective = 30 x 2 = 60.  A page that already prints 60 stays 60 (it
    is never doubled again); an x30 claim stays 30.  Missing/ambiguous/
    invalid/repaired readings and too few badges keep the raw reading, so
    reconciliation still reports the mismatch instead of hiding it.
    """
    parsed = parsed if isinstance(parsed, dict) else {}
    reading = parsed.get("reading")
    reading = int(reading) if _is_int(reading) else None
    selected_cost = int(selected_cost) if _is_int(selected_cost) else selected_cost
    badges = parsed.get("double_badges")
    badges = int(badges) if _is_int(badges) else 0
    clean = (parsed.get("status") == "ok" and bool(parsed.get("valid_tier"))
             and not bool(parsed.get("repaired")) and reading in LEGAL_COST_TIERS)
    converted = bool(clean and selected_cost == DOUBLE_BONUS_COST_TIER
                     and reading == BASE_COST_TIER and badges >= MIN_DOUBLE_BADGES)
    return {"displayed": reading,
            "effective": DOUBLE_BONUS_COST_TIER if converted else reading,
            "converted": converted,
            "basis": DOUBLE_BASE_DISPLAY if converted else "",
            "double_badges": badges}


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
                           max_regen: int = MAX_REGEN, recovery_credit: int = 0) -> dict:
    """Cross-check settlement readings against the planned and measured cost.

    ``delta`` stays the raw opening-minus-closing net drop.  ``recovery_credit``
    is the effective stamina *proven* to have come from recovery items used
    inside this same accounting window (inventory -1 AND a verifiable raw
    observation, independently recomputed by
    ``stamina_recovery.verified_recovery_credit``): 60 per use for a normal or
    overflow gain of 60 (or 61 with a simultaneous natural tick, which is never
    credited to the item), or the actual capped increment 1..59 when the item
    lands on the 240 cap (e.g. 182->240 credits 58, not 60).  Only then
    is the charge-basis drop ``delta + recovery_credit``; natural recovery
    tolerance, legal-tier OCR authority and over/undercharge guards below are
    all unchanged and still run against that adjusted value.  In particular a
    +60 item cannot hide a missing charge: without verified credit the old
    strict net check applies, and with it the same tier gap is still exposed.

    ``claimed_costs`` are the per-claimed-round effective costs produced by
    Trainer.run.  ``evidence`` (``claimed_cost_evidence``) marks each as a
    trusted legal-tier OCR reading or a provisional expected cost.  Without
    evidence (older callers/mocks) ints in {30,60} are treated as trusted OCR
    readings and other ints as raw anomalous readings.
    """
    exp_cost = int(exp_cost)
    costs = [int(c) for c in (claimed_costs or []) if _is_int(c)]
    observed_delta = int(delta) if _is_int(delta) else None
    credit = int(recovery_credit) if _is_int(recovery_credit) and recovery_credit >= 0 else 0
    delta = observed_delta
    applied_credit = 0
    if observed_delta is not None and credit > 0:
        delta = observed_delta + credit
        applied_credit = credit
    base = {"ok": False, "exp_cost": exp_cost, "delta": delta, "mode": "",
            "observed_delta": observed_delta, "recovery_credit": applied_credit,
            "adjusted_delta": delta,
            "total": None, "trusted_total": None, "regen": None,
            "raw_values": [], "ocr_readings": [], "missing_count": 0,
            "detail": "", "repaired": False,
            "converted": False, "converted_count": 0, "converted_displays": []}
    if not costs:
        # No per-round OCR/claim evidence: apply the same net-value rule to the plan.
        if delta is None:
            base.update(ok=True, mode="none_unverified", detail="")
        else:
            regen = exp_cost - delta
            if 0 <= regen <= max_regen:
                base.update(ok=True, mode="delta_only", total=exp_cost, regen=regen,
                            detail="")
            else:
                base.update(ok=False, mode="delta_only_bad", total=exp_cost, regen=regen,
                            detail=(f"实测精力净减少 {delta}，按自然恢复容差 0–{max_regen} "
                                    f"无法确认预期消耗 {exp_cost}"))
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
            badges = ev.get("double_badges")
            badges = int(badges) if _is_int(badges) else 0
            # x60 double-reward tier: the settlement page may display the base
            # price 30 while 60 is really charged.  Accept only evidence that
            # carries the complete, internally consistent conversion shape
            # produced by Trainer._record_settlement; anything else falls back
            # to the ordinary raw-reading rules (conservative mismatch).
            converted = bool(
                ev.get("trusted") is True and ev.get("converted") is True
                and str(ev.get("conversion") or "") == DOUBLE_BASE_DISPLAY
                and reading == BASE_COST_TIER and expected == DOUBLE_BONUS_COST_TIER
                and ev.get("effective") == DOUBLE_BONUS_COST_TIER
                and badges >= MIN_DOUBLE_BADGES)
            if converted:
                trusted = True
                effective = DOUBLE_BONUS_COST_TIER
            else:
                trusted = bool(ev.get("trusted")) and reading is not None and reading in LEGAL_COST_TIERS
                effective = reading
            recs.append({"trusted": trusted, "value": effective if trusted else None,
                         "raw": None if trusted else reading,
                         "reading": reading,
                         "expected": expected if expected is not None else (effective if trusted else None),
                         "missing": (not trusted) and reading is None,
                         "repaired": bool(ev.get("repaired")),
                         "converted": converted})
    else:
        for c in costs:
            if c in LEGAL_COST_TIERS:
                recs.append({"trusted": True, "value": c, "raw": None, "reading": c,
                             "expected": c, "missing": False, "repaired": False,
                             "converted": False})
            else:
                recs.append({"trusted": False, "value": None, "raw": c, "reading": c,
                             "expected": None, "missing": False, "repaired": False,
                             "converted": False})

    trusted = [r for r in recs if r["trusted"]]
    suspects = [r for r in recs if not r["trusted"]]
    trusted_sum = sum(r["value"] for r in trusted)
    trusted_mismatch = [r for r in trusted if r["expected"] is not None and r["value"] != r["expected"]]
    raw_values = [r["raw"] for r in suspects if r["raw"] is not None]
    missing_count = sum(1 for r in suspects if r["missing"])
    repaired = any(r["repaired"] for r in trusted)
    converted_trusted = [r for r in trusted if r["converted"]]
    base.update(trusted_total=trusted_sum, repaired=repaired,
                raw_values=raw_values, missing_count=missing_count,
                ocr_readings=[r["value"] for r in trusted],
                converted=bool(converted_trusted),
                converted_count=len(converted_trusted),
                converted_displays=[r["reading"] for r in converted_trusted])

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
            if converted_trusted:
                shown = _fmt_values(r["reading"] for r in converted_trusted)
                detail = (f"实测精力净减少 {delta}，超过按双倍档换算的应扣 {total}"
                          f"（至少多扣 {delta - total}；结算页基础显示 {shown}，按 30×2=60/轮 折算）")
            else:
                detail = (f"实测精力净减少 {delta}，超过结算页确认的 {total}（至少多扣 {delta - total}）")
            mode = "delta_over"
        else:
            if converted_trusted:
                shown = _fmt_values(r["reading"] for r in converted_trusted)
                detail = (f"按双倍档换算应扣 {total}（结算页基础显示 {shown}，按 30×2=60/轮 折算），"
                          f"实测精力仅净减少 {delta}，少 {total - delta}"
                          f"（超过自然恢复容差 {max_regen}）")
            else:
                detail = (f"实测精力仅净减少 {delta}，比结算页确认的 {total} 少 {total - delta}"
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
                  f"但与实测精力净减少 {delta}（允许自然恢复 0–{max_regen}）不矛盾，"
                  f"无法确认计划消耗 {exp_cost}")
        base.update(ok=False, mode="ocr_invalid_plausible", regen=raw_regen, detail=detail)
        return base
    if plan_ok:
        # delta is the NET drop. Natural recovery during consumption makes the
        # close higher, so the gross charge can exceed opening-closing:
        #   consumed = opening + recovery - closing = delta + recovery.
        # With no trustworthy OCR, the plan's legal-tier total is confirmed only
        # while the implied recovery (exp_cost - delta) is a real, bounded
        # non-negative inflow.  The total stays the gross charge; only ``regen``
        # explains the difference from the net drop.  A legal undercharge is
        # >=30 points (> max_regen), so it cannot be mistaken for recovery here.
        if has_invalid:
            base.update(ok=True, mode="delta_bad_ocr", regen=plan_regen,
                        total=exp_cost, detail="")
        else:
            base.update(ok=True, mode="delta_missing_ocr", regen=plan_regen,
                        total=exp_cost, detail="")
        return base
    if has_invalid:
        detail = (f"结算页OCR读数 {_fmt_values(raw_values)} 异常（合法档位仅 30/60）；"
                  f"实测精力净减少 {delta}，与预期 {exp_cost} 不符（自然恢复容差 0–{max_regen}）")
    elif delta > exp_cost:
        detail = (f"结算页未读到消耗；实测精力净减少 {delta}，已超过预期消耗 {exp_cost}"
                  f"（至少多扣 {delta - exp_cost}）")
    else:
        detail = (f"结算页未读到消耗；实测精力仅净减少 {delta}，即使全部按自然恢复计算"
                  f"（容差 0–{max_regen}）也不足以确认预期消耗 {exp_cost}"
                  f"（相差 {exp_cost - delta}）")
    base.update(ok=False, mode="delta_mismatch", regen=plan_regen, detail=detail)
    return base
