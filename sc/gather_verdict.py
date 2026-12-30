"""Pure post-attempt verdict for gathering; never equates disappearance with gain.

The authoritative positive evidence is implemented in ``sc.pickup_evidence``:
a *new* OCR episode containing a known material alias followed by a quantity
(``金枝栅寄生x1`` is an allowed OCR variant of 金枝槲寄生), after a pre-action
baseline.  Inventory/daily-progress deltas are independent checks, not inputs
this module can read.

A 3D model vanishing from one view is ambiguous: already collected earlier,
outside the interaction aim/range, occluded or out of frame, wrong elevation,
streaming/rendering delay, or never spawned.  This module therefore keeps
``visible_before/after`` as weak corroboration only.  A node that disappears
without a strict new gain is *not counted* and is not retried indefinitely.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class GatherOutcome(str, Enum):
    CONFIRMED_PICKED = "confirmed_picked"
    INCONCLUSIVE_WEAK_EVIDENCE = "inconclusive_weak_evidence"
    VISUALLY_GONE_UNCONFIRMED = "visually_gone_unconfirmed"
    NOT_VISIBLE_UNCONFIRMED = "not_visible_unconfirmed"
    NO_GAIN_STILL_VISIBLE = "no_gain_still_visible"
    NO_GAIN_NO_VISUAL_CONFIRMATION = "no_gain_no_visual_confirmation"


@dataclass(frozen=True)
class GatherSignals:
    """One completed observation window for one node attempt.

    ``strict_new_gain`` is true only when ``pickup_evidence.new_eligible_episode``
    (or equivalent baseline-aware logic) found a new qualifying strict toast.
    ``weak_completion`` is a new name-only / "采集完成" style line, never strong.
    Visual fields are optional: True=clearly present, False=clearly absent,
    None=not observed/occluded.  Call only after the full delay window closes.
    """

    strict_new_gain: bool = False
    weak_completion: bool = False
    visible_before: bool | None = None
    visible_after: bool | None = None
    input_sent: bool = True
    method: str = "interact"  # interact(F) | hold_left | grab_left | proximity(auto-monitoring)


@dataclass(frozen=True)
class GatherJudgement:
    outcome: GatherOutcome
    counted_units_eligible: bool
    retry_same_node: bool
    requires_review: bool
    stop_reason: str


def judge_gather_attempt(signals: GatherSignals) -> GatherJudgement:
    """Fail closed: only a strict new gain may increment collected units."""
    if signals.strict_new_gain:
        # Toast wins even if the plant is still visible (lag/partial render) or
        # the frame is already clear.  Quantity is carried by the strict event,
        # not inferred from this boolean.
        return GatherJudgement(
            GatherOutcome.CONFIRMED_PICKED, True, False, False, "confirmed_new_strict_gain",
        )
    if signals.weak_completion:
        # Observed completion wording can justify opening inventory/daily panel
        # for a human check; it cannot become a confirmed pickup automatically.
        return GatherJudgement(
            GatherOutcome.INCONCLUSIVE_WEAK_EVIDENCE, False, False, True, "weak_text_only_needs_independent_check",
        )
    if signals.visible_after is False:
        if signals.visible_before is True:
            return GatherJudgement(
                GatherOutcome.VISUALLY_GONE_UNCONFIRMED, False, False, True,
                "model_vanished_without_strict_gain_do_not_count_or_retry",
            )
        return GatherJudgement(
            GatherOutcome.NOT_VISIBLE_UNCONFIRMED, False, False, True,
            "no_model_and_no_strict_gain_do_not_count",
        )
    if signals.visible_after is True or signals.visible_before is True:
        # Present in the final frame or at least clearly seen before.  A small
        # bounded retry may be justified, but no accounting without strict gain.
        return GatherJudgement(
            GatherOutcome.NO_GAIN_STILL_VISIBLE, False, True, False, "bounded_retry_only_no_accounting",
        )
    return GatherJudgement(
        GatherOutcome.NO_GAIN_NO_VISUAL_CONFIRMATION, False, True, False, "bounded_retry_only_no_accounting",
    )


__all__ = ["GatherOutcome", "GatherSignals", "GatherJudgement", "judge_gather_attempt"]
