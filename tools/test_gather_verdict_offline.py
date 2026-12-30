"""Offline tests for the fail-closed gathering verdict and strict toast reuse.

No game, OCR engine, inventory read, timing loop or file write is involved.
Run: python -B -X utf8 tools/test_gather_verdict_offline.py
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sc.gather_verdict import GatherOutcome, GatherSignals, judge_gather_attempt
from sc.pickup_evidence import (ToastTracker, new_eligible_episode, parse_gain_text,
                                parse_weak_items, weak_relevant)

PASSED = 0


def check(cond: bool, label: str, detail: object = "") -> None:
    global PASSED
    if not cond:
        raise AssertionError(f"{label}: {detail}")
    PASSED += 1
    print(f"  ok  {label}")


def v(**kw):
    return judge_gather_attempt(GatherSignals(**kw))


def test_strict_gain_is_only_positive() -> None:
    for label, kw in (
        ("按住左键期间出现严格新获得，随后模型消失", dict(method="grab_left", strict_new_gain=True,
                                               visible_before=True, visible_after=False)),
        ("模型尚未消失但严格 toast 已到", dict(method="interact", strict_new_gain=True,
                                    visible_before=True, visible_after=True)),
        ("活动期间才到严格 toast（窗口需等满）", dict(method="proximity", input_sent=False,
                                          strict_new_gain=True, visible_after=None)),
        ("严格 toast 与弱文本并存时强证据优先", dict(strict_new_gain=True, weak_completion=True)),
    ):
        j = v(**kw)
        check(j.outcome is GatherOutcome.CONFIRMED_PICKED and j.counted_units_eligible
              and not j.retry_same_node and not j.requires_review, label, j)
    j = v(strict_new_gain=True)
    check(j.stop_reason == "confirmed_new_strict_gain", "确认后的停止原因", j.stop_reason)


def test_weak_and_visual_absence_never_count() -> None:
    j = v(weak_completion=True, visible_before=True, visible_after=False)
    check(j.outcome is GatherOutcome.INCONCLUSIVE_WEAK_EVIDENCE and not j.counted_units_eligible
          and not j.retry_same_node and j.requires_review, "只有弱完成文案：待复核且不重试", j)
    j = v(visible_before=True, visible_after=False)
    check(j.outcome is GatherOutcome.VISUALLY_GONE_UNCONFIRMED and not j.counted_units_eligible
          and not j.retry_same_node and j.requires_review, "看见过→视觉消失但无强获得：不计不重试", j)
    j = v(visible_before=None, visible_after=False)
    check(j.outcome is GatherOutcome.NOT_VISIBLE_UNCONFIRMED and not j.counted_units_eligible
          and not j.retry_same_node and j.requires_review, "从未看见且仍不可见：不计", j)
    j = v(visible_before=False, visible_after=False)
    check(j.outcome is GatherOutcome.NOT_VISIBLE_UNCONFIRMED and not j.counted_units_eligible,
          "已不在画面也不是获得证明", j)
    j = v(visible_before=True, visible_after=True)
    check(j.outcome is GatherOutcome.NO_GAIN_STILL_VISIBLE and not j.counted_units_eligible
          and j.retry_same_node and not j.requires_review, "仍在现场且无获得：仅可有界重试", j)
    j = v(visible_before=True, visible_after=None)
    check(j.outcome is GatherOutcome.NO_GAIN_STILL_VISIBLE and not j.counted_units_eligible
          and j.retry_same_node, "后帧不可见性未知不升级为消失或成功", j)
    j = v(visible_before=None, visible_after=None)
    check(j.outcome is GatherOutcome.NO_GAIN_NO_VISUAL_CONFIRMATION and not j.counted_units_eligible
          and j.retry_same_node, "等待超时无获得无视觉：不算采到", j)
    j = v(method="grab_left", visible_after=False)
    check(not j.counted_units_eligible and not j.retry_same_node, "仅模型消失时连重试都关闭", j)


def test_reuses_strict_pickup_evidence_with_baseline() -> None:
    tracker = ToastTracker(miss_gap_ms=700.0)
    old = [{"text": "金枝槲寄生 x1", "score": 0.98, "box": [1100, 190, 110, 30]}]
    tracker.observe(old, 0.0)
    baseline = set(tracker.active_ids)
    check(len(baseline) == 1, "基线旧 toast 进入 baseline", baseline)
    t0 = 900.0
    tracker.observe(old, 600.0)         # same toast still on screen before the action
    tracker.observe(old, t0 + 100.0)    # still within miss_gap: same episode id
    check(new_eligible_episode(tracker, baseline, "gather_mistletoe", t0, 250.0) is None,
          "动作前已存在的旧 toast 不计为本次获得")
    tracker.observe([], t0 + 900.0)     # 1800 > 1100 + miss_gap: closes the old episode
    check(new_eligible_episode(tracker, baseline, "gather_mistletoe", t0, 250.0) is None,
          "旧 episode 消失后不会补算")
    raw = "金枝栅寄生×1"  # actual OCR variant in 2026-12-28 live gain observation
    parsed = parse_gain_text(raw)
    check(parsed == ("gather_mistletoe", 1), "实际 OCR 误读别名+数量可严格解析", parsed)
    new = [{"text": raw, "score": 0.97, "box": [1100, 190, 110, 30]}]
    tracker.observe(new, 3000.0)
    ep = new_eligible_episode(tracker, baseline, "gather_mistletoe", t0, 250.0)
    check(ep is not None and ep.event_id not in baseline and ep.qty == 1,
          "动作后新出现的严格 item×N 才可作为强证据", ep)
    j = v(method="grab_left", strict_new_gain=ep is not None, visible_before=True, visible_after=False)
    check(j.counted_units_eligible and j.outcome is GatherOutcome.CONFIRMED_PICKED,
          "真实别名处理接入判定：按住时 toast 已到、松键后模型消失仍记账", j)
    # Text without a positive quantity never becomes strong evidence.
    check(parse_gain_text("金枝栅寄生") is None and parse_gain_text("金枝栅寄生x0") is None,
          "仅名称或 x0 不是强获得")
    weak = parse_weak_items([{"text": "金枝槲寄生", "score": 0.9},
                             {"text": "采集完成", "score": 0.9}])
    check(len(weak) == 2 and all(weak_relevant(w, "gather_mistletoe") for w in weak),
          "名称/完成文案被保留为弱证据")
    check(parse_gain_text("小罐螺x1") == ("gather_snail", 1), "小罐螺严格解析路径存在（非实机成功证据）")


def main() -> int:
    for t in (test_strict_gain_is_only_positive, test_weak_and_visual_absence_never_count,
              test_reuses_strict_pickup_evidence_with_baseline):
        print(t.__name__)
        t()
    print(f"GATHER VERDICT OFFLINE TESTS OK ({PASSED} assertions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
