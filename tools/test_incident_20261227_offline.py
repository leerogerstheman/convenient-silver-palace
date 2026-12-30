"""Regression tests for the 2026-12-27 daily-freeze incident (offline).

Covers bounded OCR worker threads, no idle status OCR/capture, single-flight
preview, launch false-failure, safe world recovery, completed-assist report
handling and end-of-run world cleanup.
"""
from __future__ import annotations

import os
import sys
import threading
import time as _time
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ["SP_UI_LANG"] = "zh"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sc import i18n  # noqa: E402

i18n.set_language("zh")

import sc.live as sc_live  # noqa: E402
import sc.vision as sc_vision  # noqa: E402
import tasks.rewards as rewards  # noqa: E402
import tasks.runner as runner  # noqa: E402


def test_ocr_thread_cap():
    assert sc_vision.DEFAULT_OCR_THREADS == 2
    with mock.patch.dict(os.environ, {"CSP_OCR_THREADS": ""}, clear=False):
        assert sc_vision.ocr_threads() == 2
    with mock.patch.dict(os.environ, {"CSP_OCR_THREADS": "3"}, clear=False):
        assert sc_vision.ocr_threads() == 3
    with mock.patch.dict(os.environ, {"CSP_OCR_THREADS": "bad"}, clear=False):
        assert sc_vision.ocr_threads() == 2
    with mock.patch.dict(os.environ, {"CSP_OCR_THREADS": "9999"}, clear=False):
        assert sc_vision.ocr_threads() == (os.cpu_count() or 1)
    made = []

    class FakeRapid:
        def __init__(self, **kw):
            made.append(kw)
            self.kw = kw

    fake_mod = SimpleNamespace(RapidOCR=FakeRapid)
    with mock.patch.dict(os.environ, {"CSP_OCR_THREADS": ""}, clear=False), \
            mock.patch.dict(sys.modules, {"rapidocr_onnxruntime": fake_mod}):
        o = sc_vision.Ocr()
        e1 = o.engine
        e2 = o.engine
    assert e1 is e2 and len(made) == 1, made
    assert made[0] == {"intra_op_num_threads": 2, "inter_op_num_threads": 1}, made
    print("PASS bounded OCR threads (default 2, env override, single engine)")


class FakeGame:
    alive = True
    hwnd = 1

    def __init__(self):
        self.frame_calls = 0
        self.visible = True
        self.release = None
        self.started = None

    def client(self):
        return (0, 0, 1538, 870)

    def is_visible(self):
        return self.visible

    def frame(self, focus=True):
        assert focus is False, "status/preview must never steal focus"
        self.frame_calls += 1
        if self.started is not None:
            self.started.set()
        if self.release is not None:
            self.release.wait(2.0)
        return np.zeros((16, 16, 3), dtype=np.uint8)


def test_status_and_preview_gating():
    app = QApplication.instance() or QApplication([])
    from gui.qt_app import MainWindow
    w = MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        getattr(w, name).stop()
    got = []
    w.bridge.status.connect(lambda p: got.append(p))
    g = FakeGame()
    w.game = g
    with mock.patch.dict(os.environ, {"SP_GUI_TEST": ""}, clear=False):
        assert not w._status_view_active()
    with mock.patch("sc.screens.detect") as det, \
            mock.patch("sc.screens.quick_world") as qw:
        w._status_worker(allow_screen=False, allow_ocr=False)
        assert got and got[-1].get("skipped") is True, got[-1]
        assert g.frame_calls == 0, "hidden status poll must not capture/OCR"
        det.assert_not_called()
        qw.assert_not_called()
        w.busy = True
        w._status_worker(allow_screen=True, allow_ocr=True)
        assert got[-1].get("busy") is True and got[-1].get("skipped") is True
        assert g.frame_calls == 0
        w.busy = False
    w._status_ocr_result = None
    with mock.patch("sc.screens.detect", return_value="unknown") as det, \
            mock.patch("sc.screens.quick_world", return_value=True) as qw:
        w._status_worker(allow_screen=True, allow_ocr=True)
        assert qw.call_count == 1 and det.call_count == 1
        assert got[-1]["screen"] == "world" and not got[-1]["skipped"]
        assert g.frame_calls == 1
        w._status_worker(allow_screen=True, allow_ocr=False)
        w._status_worker(allow_screen=True, allow_ocr=False)
        assert qw.call_count == 1, "idle status poll must not OCR every tick"
        assert got[-1]["screen"] == "world"
        assert g.frame_calls == 3
    w._status_ocr_result = None
    with mock.patch("sc.screens.detect", return_value="unknown"), \
            mock.patch("sc.screens.quick_world", return_value=False) as qw:
        w._status_worker(allow_screen=True, allow_ocr=True)
        assert qw.call_count == 1 and got[-1]["screen"] == "unknown"
    g2 = FakeGame()
    g2.started = threading.Event()
    g2.release = threading.Event()
    w.game = g2
    w._preview_running = False
    with mock.patch.dict(os.environ, {"SP_GUI_TEST": ""}, clear=False):
        w.tick_preview()
        assert g2.frame_calls == 0, "inactive preview must not capture"
    w.tick_preview()
    assert g2.started.wait(1.0), "first active preview did not start"
    w.tick_preview()
    w.tick_preview()
    assert g2.frame_calls == 1, "overlapping preview grabs must be prevented"
    g2.release.set()
    for _ in range(100):
        if not w._preview_running:
            break
        _time.sleep(0.01)
    assert not w._preview_running
    g2.started.clear()
    g2.release.set()
    w.tick_preview()
    assert g2.started.wait(1.0) and g2.frame_calls == 2
    for _ in range(100):
        if not w._preview_running:
            break
        _time.sleep(0.01)
    g3 = FakeGame()
    g3.visible = False
    w.game = g3
    w.tick_preview()
    assert g3.frame_calls == 0
    w.close()
    print("PASS idle status/preview gating, one-shot OCR cache, single-flight preview")


class FakeCtx:
    def __init__(self, game=None):
        self.game = game or FakeGame()
        self.launched = 0

    def get_game(self):
        return self.game

    def launch(self):
        self.launched += 1
        return True

    def close_game(self):
        self.game.alive = False
        return True


class ScriptedLive:
    def __init__(self, frames, presses=None):
        self.frames = list(frames)
        self.presses = presses if presses is not None else []
        self.i = 0

    def frame(self):
        return np.zeros((4, 4, 3), dtype=np.uint8)

    def texts(self, _frame=None, min_score=0.5):
        idx = min(self.i, len(self.frames) - 1)
        text = self.frames[idx]
        self.i += 1
        return [(text, 0.99, (0, 0, 1, 1))] if text else []

    def text(self):
        return self.frames[min(self.i, len(self.frames) - 1)]

    def press(self, key, delay=0.05):
        self.presses.append(key)


def _plan_only(item="launch"):
    p = {"launch": False, "auto": False, "gift": False, "reward": False,
         "hotel": False, "end": False,
         "stamina": {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
                     "runs": 1, "cost": 30, "ensure_settings": False},
         "auto_sub": {"stamina": True, "vine": False, "coffee": False},
         "reward_sub": {"estate": True, "roaming": True}}
    if item == "launch":
        p["launch"] = True
    elif item == "roaming":
        p["reward"] = True
        p["reward_sub"] = {"estate": False, "roaming": True}
    return p


def test_world_recovery_no_blind_esc():
    r = runner.DailyRunner(FakeCtx(), _plan_only(), log=lambda *a: None, emit=lambda e: None)
    presses = []
    L = ScriptedLive(["", "加载中", "功能轮盘 | 召唤马匹 | 抓取"], presses)
    with mock.patch.object(sc_live, "Live", return_value=L), \
            mock.patch("tasks.runner.time.sleep", lambda *_a, **_k: None):
        assert r._ensure_world(FakeGame(), tries=5) is True
    assert presses == [], presses
    presses2 = []
    L2 = ScriptedLive(["城市地产 | 当前可领取", "城中大事 | 待办事项 | 阶段计划",
                       "功能轮盘 | 抓取"], presses2)
    with mock.patch.object(sc_live, "Live", return_value=L2), \
            mock.patch("tasks.runner.time.sleep", lambda *_a, **_k: None):
        assert r._ensure_world(FakeGame(), tries=5) is True
    assert presses2 == ["esc", "esc"], presses2
    presses3 = []
    L3 = ScriptedLive(["模糊画面", "模糊画面", "模糊画面", "模糊画面"], presses3)
    with mock.patch.object(sc_live, "Live", return_value=L3), \
            mock.patch("tasks.runner.time.sleep", lambda *_a, **_k: None):
        assert r._ensure_world(FakeGame(), tries=4) is False
    assert presses3 == [], presses3
    assert runner.looks_non_world("城市地产 | 当前可领取")
    assert not runner.looks_non_world("功能轮盘 | 召唤马匹 | 抓取")
    print("PASS world recovery: no blind ESC, bounded panel exits, clear failure log")


def test_launch_confirmed_is_not_false_fail():
    events = []
    ctx = FakeCtx()
    plan = _plan_only("launch")
    r = runner.DailyRunner(ctx, plan, log=lambda *a: None, emit=events.append)
    L = ScriptedLive(["主菜单? | 无法识别"], [])
    with mock.patch.object(sc_live, "Live", return_value=L), \
            mock.patch("tasks.runner.time.sleep", lambda *_a, **_k: None):
        assert r._run_launch() is True
    res = events[-1]
    assert res["status"] == "ok" and ctx.launched == 1, res
    assert "已确认进入游戏世界" in res["actual"] or "已启动游戏并进入世界" in res["actual"], res
    events.clear()
    ctx2 = FakeCtx()
    ctx2.launch = lambda: False
    r2 = runner.DailyRunner(ctx2, plan, log=lambda *a: None, emit=events.append)
    with mock.patch.object(sc_live, "Live", return_value=ScriptedLive(["无法识别"], [])), \
            mock.patch("tasks.runner.time.sleep", lambda *_a, **_k: None):
        assert r2._run_launch() is False
    assert events[-1]["status"] == "fail", events[-1]
    print("PASS launch confirmed-world contract prevents false 'launch failed'")


def test_runner_cleanup_after_failed_last_step():
    events = []
    ctx = FakeCtx()
    plan = _plan_only("roaming")
    r = runner.DailyRunner(ctx, plan, log=lambda *a: None, emit=events.append)
    calls = []

    def ensure(g=None, tries=8):
        calls.append(tries)
        return True

    with mock.patch.object(r, "_ensure_world", side_effect=ensure), \
            mock.patch.object(rewards, "roaming_claim_f2",
                              side_effect=RuntimeError("无法把游戏窗口切到前台")):
        report = r.run()
    assert report["ok"] is False and report["cleanup_world"] is True, report
    assert len(calls) == 2, calls
    done = [e for e in events if e.get("type") == "done"][-1]
    assert done["cleanup_world"] is True
    assert "收尾画面：已回到游戏世界" in open(report["report_path"], encoding="utf-8").read()
    try:
        os.remove(report["report_path"])
        os.remove(report["report_path"].replace(".md", ".json"))
    except OSError:
        pass
    print("PASS runner end-of-run world cleanup recorded after failed last step")


class FakeHit:
    def __init__(self, text):
        self.text = text


class FakePad:
    def __init__(self, table):
        self.table = table
        self.presses = []

    def press(self, name, duration=0.08):
        self.presses.append(name)
        nxt = self.table.get(name)
        if callable(nxt):
            nxt()


class FakeActions:
    def __init__(self, state, clicks):
        self.state = state
        self.clicks = clicks
        self.g = self

    def log(self, *_a):
        pass

    def texts(self):
        return [FakeHit(x) for x in self.state["lines"]]

    def click(self, *a, **k):
        self.clicks.append(a)


def _run_assist(states, table):
    state = {"lines": states["start"]}
    clicks = []
    pad = FakePad({k: (lambda k=k: state.update(lines=states[k])) for k in table})
    a = FakeActions(state, clicks)
    with mock.patch("sc.gp.Pad", return_value=pad), \
            mock.patch("tasks.rewards.time.sleep", lambda *_a, **_k: None):
        out = rewards._claim_assist_helpers(a, lambda *_a: None)
    return out, pad.presses, clicks, state["lines"]


def test_assist_report_and_overview_safety():
    st = rewards.parse_assist_overview(
        "协助报告 | 仲夏夜宴会厅 2000 | 滨河公园 2000 | 光见教堂 2000 | 关闭 | 一键协助")
    assert st["assist"] and st["report"] and not st["overview"] and not st["in_progress"], st
    assert st["rows"] == ["滨河公园", "仲夏夜宴会厅", "光见教堂"], st
    assert st["dispatch_label"] and st["close_label"] and st["dispatch_ready"], st
    assert not st["abort_warning"] and not st["recall_or_abort"], st
    estate_hint = ["城市地产", "当前可领取", "协助完成，可领取奖励"]
    estate_done = ["城市地产", "04:59后可领取收益"]
    estate_started = ["城市地产", "当前可领取", "协助开始"]
    report = ["协助报告", "光见教堂 2000", "仲夏夜宴会厅 2000", "滨河公园 2000",
              "关闭", "一键协助"]

    # 2026-12-29: the report is stage one; one Y on 一键协助 starts the dispatch
    # and must be confirmed by BOTH the 协助开始 toast and return to 城市地产.
    states = {"start": estate_hint, "x": report, "y": estate_started}
    out, presses, clicks, _ = _run_assist(states, {"x": states["x"], "y": states["y"]})
    assert out["opened"] and out["report"] and out["dispatched"] and out["dispatch_confirmed"], out
    assert out["report_settled"] and out["in_progress"], out
    assert presses == ["x", "y"], presses
    assert "a" not in presses and "b" not in presses and clicks == [], (presses, clicks)

    # Clicked but no observable success -> never count as claimed/settled.
    states = {"start": estate_hint, "x": report, "y": estate_hint}
    out2, presses2, clicks2, _ = _run_assist(states, {"x": states["x"], "y": states["y"]})
    assert out2["opened"] and out2["report"] and not out2["report_settled"], out2
    assert not out2["dispatched"] and not out2["dispatch_confirmed"], out2
    assert out2["claimed"] == 0 and "未确认" in out2["detail"], out2
    assert presses2 == ["x", "y"] and clicks2 == [], (presses2, clicks2)

    # Existing countdown protection is unchanged: A probe -> warning -> B cancel,
    # then B leaves the still-running overview; no Y/dispatch/recall is issued.
    overview = ["协助总览", "滨河公园 10:12:52", "仲夏夜宴会厅 10:12:48", "A召回", "B返回"]
    warning = ["提示", "召回协助角色将中止协助，无法获得奖励，是否召回？", "B取消", "A确认"]
    out_state = {"lines": estate_hint}
    calls = {"b": 0}

    def on_b():
        calls["b"] += 1
        out_state["lines"] = overview if calls["b"] == 1 else estate_done

    clicks = []
    pad = FakePad({"x": lambda: out_state.update(lines=overview),
                   "a": lambda: out_state.update(lines=warning),
                   "b": on_b})
    a = FakeActions(out_state, clicks)
    with mock.patch("sc.gp.Pad", return_value=pad), \
            mock.patch("tasks.rewards.time.sleep", lambda *_a, **_k: None):
        out3 = rewards._claim_assist_helpers(a, lambda *_a: None)
    assert out3["opened"] and out3["in_progress"] and not out3["report_settled"], out3
    assert not out3["dispatched"] and not out3["dispatch_confirmed"], out3
    assert out3["claimed"] == 0 and "未放弃奖励" in out3["detail"], out3
    assert pad.presses == ["x", "a", "b", "b"], pad.presses

    # Completed overview: A claims -> report appears -> now Y redispatches and
    # is confirmed.  Still never clicks recall/A on the report itself.
    done_overview = ["协助总览", "滨河公园 已完成", "仲夏夜宴会厅 已完成", "A领取"]
    states = {"start": estate_hint, "x": done_overview, "a": report, "y": estate_started}
    out4, presses4, clicks4, _ = _run_assist(
        states, {"x": states["x"], "a": states["a"], "y": states["y"]})
    assert out4["dispatched"] and out4["dispatch_confirmed"] and out4["report_settled"], out4
    assert presses4 == ["x", "a", "y"] and clicks4 == [], (presses4, clicks4)
    print("PASS two-stage 协助报告 (Y 一键协助 confirmed by 协助开始 + estate return), warning/countdown path intact")


def main():
    test_ocr_thread_cap()
    test_status_and_preview_gating()
    test_world_recovery_no_blind_esc()
    test_launch_confirmed_is_not_false_fail()
    test_runner_cleanup_after_failed_last_step()
    test_assist_report_and_overview_safety()
    print("test_incident_20261227_offline OK")


if __name__ == "__main__":
    main()
