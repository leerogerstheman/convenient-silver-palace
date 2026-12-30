# -*- coding: utf-8 -*-
"""Offline regressions for the 2026-12-29 two-stage 城市地产 → 协助报告 flow.

No game window, virtual pad, OCR engine or real sleep: scripted OCR lines and
fake pad presses exercise the shipped state machine in tasks.rewards.
Covers: actionable new report, exact Y 一键协助, toast+estate confirmation,
late-rendered buttons, unknown labels, recall warnings, click timeout/partial
return, and estate_claim result mapping (including countdown protection stays
covered by test_incident_20261227_offline.py).
"""
from __future__ import annotations

import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks import rewards  # noqa: E402


class Hit:
    def __init__(self, text):
        self.text = text


class FakeActions:
    def __init__(self, lines):
        self.lines = list(lines)
        self.read_script = []
        self.presses = []
        self.clicks = []
        self.logs = []
        self.shots = []
        self.g = self

    def texts(self):
        lines = self.read_script.pop(0) if self.read_script else self.lines
        return [Hit(x) for x in lines]

    def click(self, *a, **k):
        self.clicks.append((a, k))

    def dclick_text(self, *a, **k):
        return True

    def shot(self, name):
        self.shots.append(name)
        return name

    def log(self, *parts):
        self.logs.append(" ".join(str(p) for p in parts))


class FakePad:
    def __init__(self, actions, on_press=None):
        self.a = actions
        self.on_press = on_press

    def press(self, name, duration=0.08):
        self.a.presses.append(name)
        if self.on_press:
            self.on_press(self.a, name)


def run_helpers(initial, on_press):
    a = FakeActions(initial)
    pad = FakePad(a, on_press)
    logs = []
    with mock.patch("sc.gp.Pad", return_value=pad), \
            mock.patch.object(rewards.time, "sleep", lambda *_a, **_k: None):
        out = rewards._claim_assist_helpers(a, lambda *p: logs.append(" ".join(map(str, p))))
    return out, a, logs


# Real native OCR text (RapidOCR, 2026-12-29 16:35-16:36) --------------------
ESTATE_HINT = ["城市地产", "当前可领取", "3,581", "计划阶段", "协助完成，可领取奖励"]
ESTATE_MAIN = ["城市地产", "当前可领取", "3,620", "计划阶段", "教堂南区9号", "200"]
ESTATE_STARTED = ["城市地产", "当前可领取", "3,581", "协助开始", "计划阶段", "教堂南区9号"]
REPORT_FULL = ["协助报告", "M光见教堂", "LS", "2000", "M仲夏夜宴会厅", "2000",
               "M滨河公园", "2000", "B", "关闭", "一键协助", "UID:3600433690", "l83ms"]
REPORT_PARTIAL = ["协助报告", "M光见教堂", "2000", "M仲夏夜宴会厅", "2000", "M滨河公园", "2000"]
REPORT_UNKNOWN_REDISPATCH = ["协助报告", "M光见教堂", "2000", "关闭", "重新派遣"]
REPORT_UNKNOWN_ONEKEY = ["协助报告", "M光见教堂", "2000", "关闭", "一键派遣"]
REPORT_DANGER = ["协助报告", "光见教堂 2000", "关闭", "一键协助",
                 "提示", "召回协助角色将中止协助，无法获得奖励，是否召回？", "B取消", "A确认"]


def test_actionable_report_one_y_then_confirmed():
    def on_press(a, key):
        if key == "x":
            a.read_script = []
            a.lines = REPORT_FULL
        elif key == "y":
            a.lines = ESTATE_STARTED
        elif key == "b":
            a.lines = ESTATE_MAIN

    out, a, logs = run_helpers(ESTATE_HINT, on_press)
    assert out["opened"] and out["report"], out
    assert out["dispatched"] and out["dispatch_confirmed"] and out["report_settled"], out
    assert out["claimed"] == 0 and out["in_progress"], out
    assert "协助开始" in out["detail"] and "城市地产" in out["detail"], out
    # Exactly one Y on the confirmed report; never A (recall probe) or B on it.
    assert a.presses == ["x", "y"], a.presses
    assert a.clicks == [], a.clicks
    assert any("一键协助" in m and "按手柄 Y 一次" in m for m in a.logs), a.logs
    print("PASS report -> one Y on 一键协助 -> toast+estate return confirmed")


def test_toast_may_appear_on_second_returned_frame():
    def on_press(a, key):
        if key == "x":
            a.read_script = []
            a.lines = REPORT_FULL
        elif key == "y":
            # First post-click frame is already estate but toast not drawn yet.
            a.lines = ESTATE_STARTED
            a.read_script = [ESTATE_MAIN, ESTATE_STARTED]

    out, a, _ = run_helpers(ESTATE_HINT, on_press)
    assert out["dispatched"] and out["dispatch_confirmed"], out
    assert a.presses == ["x", "y"], a.presses
    print("PASS transient 协助开始 may be observed on a later returned estate frame")


def test_buttons_may_render_late_but_unknown_is_never_clicked():
    # Title/list visible first, exact bottom labels only on the 4th OCR read.
    def on_press_late(a, key):
        if key == "x":
            a.lines = REPORT_FULL
            # opening read, dispatch initial read, render wait read, then ready
            a.read_script = [REPORT_PARTIAL, REPORT_PARTIAL, REPORT_PARTIAL, REPORT_FULL]
        elif key == "y":
            a.read_script = []
            a.lines = ESTATE_STARTED

    out, a, _ = run_helpers(ESTATE_HINT, on_press_late)
    assert out["dispatch_confirmed"], out
    assert a.presses == ["x", "y"], a.presses

    # Buttons never become readable -> wait is bounded, no Y/A, only safe B close.
    def on_press_partial(a, key):
        if key == "x":
            a.read_script = []
            a.lines = REPORT_PARTIAL
        elif key == "b":
            a.lines = ESTATE_MAIN

    out2, a2, _ = run_helpers(ESTATE_HINT, on_press_partial)
    assert out2["opened"] and out2["report"], out2
    assert not out2["dispatched"] and not out2["dispatch_confirmed"], out2
    assert "未确认到" in out2["detail"], out2
    assert "y" not in a2.presses and "a" not in a2.presses, a2.presses
    assert a2.presses == ["x", "b"], a2.presses
    assert a2.clicks == [], a2.clicks

    # The user's remembered labels were not the real ones: both stay unknown.
    for unknown in (REPORT_UNKNOWN_REDISPATCH, REPORT_UNKNOWN_ONEKEY):
        def on_press_unknown(a, key, unknown=unknown):
            if key == "x":
                a.read_script = []
                a.lines = unknown
            elif key == "b":
                a.lines = ESTATE_MAIN

        out3, a3, _ = run_helpers(ESTATE_HINT, on_press_unknown)
        assert out3["report"] and not out3["dispatch_confirmed"], out3
        assert "y" not in a3.presses and "a" not in a3.presses, a3.presses
        assert a3.presses == ["x", "b"], a3.presses
        assert a3.clicks == [], a3.clicks
    print("PASS late-rendered buttons accepted; unknown/partial labels never receive Y/A or a guessed click")


def test_recall_or_abort_warning_forbids_dispatch_even_with_stale_label():
    for warning in (REPORT_DANGER,
                    ["协助报告", "关闭", "一键协助", "提示", "中止协助", "是否召回"]):
        def on_press(a, key, warning=warning):
            if key == "x":
                a.read_script = []
                a.lines = warning
            elif key == "b":
                a.lines = ESTATE_MAIN

        out, a, _ = run_helpers(ESTATE_HINT, on_press)
        assert out["report"] and not out["dispatch_confirmed"], out
        assert not out["dispatched"] and not out["report_settled"], out
        assert any(w in out["detail"] for w in ("召回", "中止")), out
        assert "y" not in a.presses and "a" not in a.presses, a.presses
        assert a.presses == ["x", "b"], a.presses
        assert a.clicks == [], a.clicks
    print("PASS recall/abort warning on report blocks Y even if stale 一键协助 text is read")


def test_timeout_sends_y_at_most_once_and_never_fakes_success():
    def on_press_timeout(a, key):
        if key == "x":
            a.read_script = []
            a.lines = REPORT_FULL
        elif key == "y":
            a.lines = REPORT_FULL          # swallowed click: page never changes
        elif key == "b":
            a.lines = ESTATE_MAIN

    out, a, _ = run_helpers(ESTATE_HINT, on_press_timeout)
    assert out["report"] and not out["dispatched"] and not out["dispatch_confirmed"], out
    assert not out["report_settled"] and out["claimed"] == 0, out
    assert "超时" in out["detail"] and "未重复点击" in out["detail"], out
    assert a.presses == ["x", "y", "b"], a.presses
    assert a.presses.count("y") == 1 and "a" not in a.presses, a.presses
    assert a.read_script == [] and a.clicks == [], a.clicks

    # Returned to estate but the success toast was never observed -> partial only.
    def on_press_no_toast(a, key):
        if key == "x":
            a.read_script = []
            a.lines = REPORT_FULL
        elif key == "y":
            a.lines = ESTATE_MAIN        # city estate, but no 协助开始

    out2, a2, _ = run_helpers(ESTATE_HINT, on_press_no_toast)
    assert not out2["dispatch_confirmed"] and not out2["report_settled"], out2
    assert "未读到『协助开始』" in out2["detail"] and "未确认" in out2["detail"], out2
    assert a2.presses == ["x", "y"], a2.presses
    assert "a" not in a2.presses and a2.clicks == [], a2.clicks

    # A stray toast while the report never closes is also not enough.
    def on_press_stuck_toast(a, key):
        if key == "x":
            a.read_script = []
            a.lines = REPORT_FULL + ["协助开始"]
        elif key == "y":
            a.lines = REPORT_FULL + ["协助开始"]
        elif key == "b":
            a.lines = ESTATE_MAIN

    out3, a3, _ = run_helpers(ESTATE_HINT, on_press_stuck_toast)
    assert not out3["dispatch_confirmed"] and not out3["report_settled"], out3
    assert a3.presses == ["x", "y", "b"], a3.presses
    assert a3.presses.count("y") == 1 and "a" not in a3.presses, a3.presses
    print("PASS timeout / partial return / toast alone never fake success; Y sent at most once")


def run_estate_claim(initial, on_press, *, income):
    a = FakeActions(initial)
    pad = FakePad(a, on_press)
    logs = []
    with mock.patch.object(rewards, "Actions", return_value=a), \
            mock.patch.object(rewards, "_claim_estate_income", return_value=income), \
            mock.patch("tasks.daily.ensure_menu", return_value=True), \
            mock.patch("sc.gp.Pad", return_value=pad), \
            mock.patch.object(rewards.time, "sleep", lambda *_a, **_k: None):
        out = rewards.estate_claim(object(), log=lambda *p: logs.append(" ".join(map(str, p))))
    return out, a, logs


def _report_success(a, key):
    if key == "x":
        a.read_script = []
        a.lines = REPORT_FULL
    elif key == "y":
        a.lines = ESTATE_STARTED
    elif key == "b":
        a.lines = ESTATE_MAIN


def _report_timeout(a, key):
    if key == "x":
        a.read_script = []
        a.lines = REPORT_FULL
    elif key == "y":
        a.lines = REPORT_FULL
    elif key == "b":
        a.lines = ESTATE_MAIN


def _report_unknown(a, key):
    if key == "x":
        a.read_script = []
        a.lines = REPORT_UNKNOWN_REDISPATCH
    elif key == "b":
        a.lines = ESTATE_MAIN


def test_estate_claim_mapping():
    # Timed income claimed + repair/report flow confirmed -> overall ok.
    out, a, _ = run_estate_claim(ESTATE_HINT, _report_success, income=True)
    assert out["ok"] and out["status"] == "claimed" and out["claimed"] == 1, out
    assert out["assist_dispatched"] and out["assist_report_settled"], out
    assert out["assist_claimed"] == 0, out
    assert "已领取地产收益" in out["detail"] and "一键协助" in out["detail"], out
    assert "协助开始" in out["detail"], out
    assert a.presses == ["x", "y"], a.presses

    # No timed income; confirmed redispatch alone counts as the estate action done,
    # with wording that says dispatch started rather than rewards were claimed.
    out2, a2, _ = run_estate_claim(ESTATE_MAIN, _report_success, income=False)
    assert out2["ok"] and out2["status"] == "claimed", out2
    assert out2["assist_dispatched"] and out2["assist_report_settled"], out2
    assert out2["assist_claimed"] == 0, out2
    assert "一键协助" in out2["detail"] and "协助开始" in out2["detail"], out2
    assert "已领取协助奖励" not in out2["detail"], out2
    assert a2.shots == ["daily_estate", "daily_estate_after"], a2.shots
    assert a2.presses == ["x", "y"], a2.presses

    # Y timeout: the report flow is an error, never "nothing to claim"/success.
    out3, a3, _ = run_estate_claim(ESTATE_MAIN, _report_timeout, income=False)
    assert not out3["ok"] and out3["status"] == "error" and out3["claimed"] == 0, out3
    assert not out3["assist_dispatched"] and not out3["assist_report_settled"], out3
    assert "超时" in out3["detail"] and "未重复点击" in out3["detail"], out3
    assert a3.presses == ["x", "y", "b"], a3.presses

    # Unknown button wording: error, no Y/A, no claim counted.
    out4, a4, _ = run_estate_claim(ESTATE_MAIN, _report_unknown, income=False)
    assert not out4["ok"] and out4["status"] == "error" and out4["claimed"] == 0, out4
    assert not out4["assist_dispatched"] and not out4["assist_report_settled"], out4
    assert "未确认到" in out4["detail"], out4
    assert a4.presses == ["x", "b"], a4.presses

    # Timed income still succeeds if report stage is unconfirmed, but the result
    # must not claim assist success and must surface the unconfirmed detail.
    out5, a5, _ = run_estate_claim(ESTATE_HINT, _report_timeout, income=True)
    assert out5["ok"] and out5["status"] == "claimed" and out5["claimed"] == 1, out5
    assert not out5["assist_dispatched"] and not out5["assist_report_settled"], out5
    assert "已领取地产收益" in out5["detail"] and "超时" in out5["detail"], out5
    assert a5.presses == ["x", "y", "b"], a5.presses
    print("PASS estate_claim status/detail mapping: confirmed redispatch ok; timeout/unknown error; no false assist success")


def main():
    test_actionable_report_one_y_then_confirmed()
    test_toast_may_appear_on_second_returned_frame()
    test_buttons_may_render_late_but_unknown_is_never_clicked()
    test_recall_or_abort_warning_forbids_dispatch_even_with_stale_label()
    test_timeout_sends_y_at_most_once_and_never_fakes_success()
    test_estate_claim_mapping()
    print("test_estate_dispatch_offline OK")


if __name__ == "__main__":
    main()
