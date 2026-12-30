"""Offline incident regressions for Coffee House (2026-12-28): yellow must map to yellow.

Observed live symptom: the script had to pick the right-hand option matching a
left-hand order icon; a saturated YELLOW element was answered by the RED item.

Evidence used here is local and real:
  * shots/coffee_tier2_step1.png, coffee_tier2_step2.png, coffee_order_cream.png
    contain the golden-yellow hazelnut order icon on the left orders column.
  * templates/coffee_hazelnut.png is saturated golden (bright mean RGB ~224,178,68,
    OpenCV hue median 18); templates/coffee_caramel.png is red-orange
    (RGB ~217,132,89, hue median 10). The right-picker yellow art has hue 18 and
    its red caramel neighbour hue 10 in coffee_tier2_step2.png.
  * TM_CCOEFF_NORMED does not separate this warm pair by colour alone: on the real
    yellow hazelnut slots the RED caramel template also passes its low 0.66
    threshold (0.796-0.812) while true hazelnut scores 0.93-0.95. When a live
    frame lets the red template outrank yellow, the old decoder clicks the red
    caramel at (1440,405). The controlled decision test below injects exactly
    that ranking on the real captured pixels; the colour-consistency guard must
    keep/choose yellow hazelnut -> click (1324,405), never red caramel.

Also keeps the useful diagnostics from the previous round (reason/traceback/
masked evidence shot + durable task log), but the unrelated occupancy-gating,
ghost-extra and two-frame-confirmation changes were removed.

Run: python -X utf8 tools/test_coffee_incident_20261228_offline.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sc import stop as stop_mod  # noqa: E402
from sc.vision import TemplateBank, imread  # noqa: E402
from tasks import coffee as coffee_mod  # noqa: E402
from tasks import runner as runner_mod  # noqa: E402

SHOTS = os.path.join(ROOT, "shots")
VIS = coffee_mod.CoffeeVision()
BANK = TemplateBank()


def frame(name):
    return imread(os.path.join(SHOTS, name))


def slot_patch(im, ex, ry, hw=35, hh=40):
    return im[ry - hh:ry + hh, ex - hw:ex + hw]


# 2026-12-28 19:43:28 真实线上错误帧（已部署合并修复版在第四单剥出 unknown:153）。
# 保存在 shots/ 下，不改写仓库里旧的历史同名画面；SHA256 防止误拿旧图当回归。
REAL_ERROR_FRAME = "coffee_err_unknown_extra_20261228.png"
REAL_ERROR_FRAME_SHA256 = "d5c6a73270973722952968c1ef061ba4f319ed5e9013c90d4098db893d9e1617"

YELLOW_CASES = [
    # file, expected bean, expected cup, expected extras
    ("coffee_tier2_step1.png", "fruit", None, ["hazelnut"]),
    ("coffee_tier2_step2.png", "fruit", None, ["hazelnut"]),
    ("coffee_order_cream.png", "fruit", "small", ["hazelnut", "cream"]),
]


def test_real_yellow_targets_map_to_yellow_hazelnut_not_red():
    for name, bean, cup, extras in YELLOW_CASES:
        im = frame(name)
        o = VIS.read_active_order(im)
        assert o is not None, name
        assert (o["bean"], o.get("cup"), o["extras"]) == (bean, cup, extras), (name, o)
        assert "hazelnut" in o["extras"] and "caramel" not in o["extras"], (name, o)
        ex = 327 if name == "coffee_order_cream.png" else 245
        hue = coffee_mod.warm_hue_median(slot_patch(im, ex, o["y"]))
        assert hue is not None and hue >= coffee_mod.HAZELNUT_HUE_MIN, (name, hue)
        print(f"OK real yellow target: {name}: {bean} cup={cup} extras={extras} hue_median={hue}")
    im = frame("coffee_tier2_step2.png")
    yellow_pick = coffee_mod.warm_hue_median(im[365:445, 1259:1389])   # around (1324,405)
    red_pick = coffee_mod.warm_hue_median(im[365:445, 1390:1490])      # around (1440,405)
    assert yellow_pick is not None and yellow_pick >= coffee_mod.HAZELNUT_HUE_MIN, yellow_pick
    assert red_pick is not None and red_pick < coffee_mod.HAZELNUT_HUE_MIN, red_pick
    assert coffee_mod.EXTRA_CLICK["hazelnut"] == (1324, 405)
    assert coffee_mod.EXTRA_CLICK["caramel"] == (1440, 405)
    print(f"OK right picker chroma: yellow hazelnut hue={yellow_pick} vs red caramel hue={red_pick}")


def test_real_20261228_error_frame_recovers_hazelnut_not_unknown_or_red():
    """真实第四单（豆=wine 杯=large 位置=(163,216)）此前输出 unknown:153。

    The frame's second slot is golden hazelnut. Its red caramel template score
    (0.8771) beats the true hazelnut score (0.7429), so the warm-colour guard
    correctly reclassifies it -- but 0.7429 is below the ordinary 0.82
    hazelnut gate and used to become unknown:153.  It must now be accepted as
    the colour-confirmed yellow hazelnut and routed to (1324,405), never to
    red caramel (1440,405).
    """
    import hashlib
    path = os.path.join(SHOTS, REAL_ERROR_FRAME)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    assert digest == REAL_ERROR_FRAME_SHA256, digest
    im = frame(REAL_ERROR_FRAME)
    rows = VIS.active_rows(im)
    assert rows and (rows[0]["bean"], rows[0]["x"], rows[0]["y"]) == ("wine", 163, 216), rows
    assert round(rows[0]["score"], 2) == 0.89, rows[0]

    ry, ex = rows[0]["y"], 327
    box = (ex - 45, ry - 42, ex + 45, ry + 42)
    haz = VIS._scan(im, "coffee_hazelnut", box)
    car = VIS._scan(im, "coffee_caramel", box)
    assert haz and car, (haz, car)
    assert car[0] > haz[0], (car, haz)
    assert coffee_mod.HAZELNUT_COLOR_SCORE_MIN <= haz[0] < coffee_mod.EXTRA_THRESHOLD["hazelnut"], haz
    patch = slot_patch(im, ex, ry)
    ring = int(((patch.min(axis=2) > 150) & ((patch.max(axis=2) - patch.min(axis=2)) < 55)).sum())
    hue = coffee_mod.warm_hue_median(patch)
    assert ring == 153, ring
    assert hue is not None and coffee_mod.HAZELNUT_HUE_MIN <= hue <= coffee_mod.HAZELNUT_HUE_MAX, hue
    assert coffee_mod.resolve_warm_extra(car[0], "extra", "caramel", patch, haz[0]) == (
        haz[0], "extra", "hazelnut")

    # Without the colour guard this exact frame is the old red-template trap.
    with mock.patch.object(coffee_mod, "resolve_warm_extra",
                           lambda score, kind, name, p_, h_: (score, kind, name)):
        raw = VIS.read_active_order(im)
    assert (raw["bean"], raw["cup"], raw["extras"]) == ("wine", "large", ["caramel"]), raw

    fixed = VIS.read_active_order(im)
    assert (fixed["bean"], fixed["cup"], fixed["extras"]) == ("wine", "large", ["hazelnut"]), fixed
    assert (fixed["x"], fixed["y"]) == (163, 216), fixed
    assert not any(str(e).startswith("unknown") for e in fixed["extras"]), fixed

    r = object.__new__(coffee_mod.CoffeeRunner)
    r.vision = VIS
    r.g = _ClickSink()
    r.L = None
    r.log = lambda *a, **k: None
    r._click_step1(fixed)
    assert r.g.clicks == [(1324, 210), (1440, 392), (1326, 796)], r.g.clicks
    r.g.clicks.clear()
    r._click_step2(fixed["extras"])
    assert r.g.clicks == [(1324, 405), (1326, 796)], r.g.clicks
    assert (1440, 405) not in r.g.clicks
    print(f"OK real 20261228 error frame: {fixed} | slot2 hue={hue} ring={ring} "
          f"hazelnut={haz[0]:.4f} caramel={car[0]:.4f} -> yellow click (1324,405)")


def test_color_guard_threshold_floor_is_limited_to_confirmed_reclassification():
    # Ordinary hazelnut/red caramel thresholds are unchanged; only the guard's
    # colour-confirmed reclassification may accept the >=0.66 shape score.
    assert coffee_mod.accept_threshold("extra", "hazelnut", "extra", "hazelnut") == coffee_mod.EXTRA_THRESHOLD["hazelnut"]
    assert coffee_mod.accept_threshold("extra", "hazelnut", "extra", "caramel") == coffee_mod.HAZELNUT_COLOR_SCORE_MIN
    assert coffee_mod.accept_threshold("extra", "caramel", "extra", "caramel") == coffee_mod.EXTRA_THRESHOLD["caramel"]
    assert coffee_mod.accept_threshold("extra", "hazelnut", "extra", "vanilla") == coffee_mod.EXTRA_THRESHOLD["hazelnut"]
    assert coffee_mod.accept_threshold("cup", "large", "cup", "large") == 0.0
    # Real red picker pixels in the old yellow scene stay red, not golden.
    red_pick = frame("coffee_tier2_step2.png")[365:445, 1390:1490]
    red_hue = coffee_mod.warm_hue_median(red_pick)
    assert red_hue is not None and red_hue < coffee_mod.HAZELNUT_HUE_MIN, red_hue
    got = coffee_mod.resolve_warm_extra(0.90, "extra", "caramel", red_pick, 0.80)
    assert got == (0.90, "extra", "caramel"), got
    assert coffee_mod.accept_threshold(got[1], got[2], "extra", "caramel") == coffee_mod.EXTRA_THRESHOLD["caramel"]
    print(f"OK threshold floor scoped to colour-confirmed override; real red pixels hue={red_hue} still caramel")


def test_color_guard_only_overrides_red_warm_candidate_on_yellow_pixels():
    yellow = BANK.get("coffee_hazelnut")
    red = BANK.get("coffee_caramel")
    yh = coffee_mod.warm_hue_median(yellow)
    rh = coffee_mod.warm_hue_median(red)
    assert yh is not None and rh is not None and yh >= 16.0 > rh, (yh, rh)
    got_y = coffee_mod.resolve_warm_extra(0.90, "extra", "caramel", yellow, 0.80)
    assert got_y == (0.80, "extra", "hazelnut"), got_y
    got_r = coffee_mod.resolve_warm_extra(0.90, "extra", "caramel", red, 0.80)
    assert got_r == (0.90, "extra", "caramel"), got_r
    for tname in ("coffee_cream", "coffee_cup_medium"):
        tpl = BANK.get(tname)
        h = coffee_mod.warm_hue_median(tpl)
        assert h is not None and h < coffee_mod.HAZELNUT_HUE_MIN, (tname, h)
        assert coffee_mod.resolve_warm_extra(0.90, "extra", "caramel", tpl, 0.80) == (0.90, "extra", "caramel")
    med = BANK.get("coffee_cup_medium")
    assert coffee_mod.resolve_warm_extra(0.90, "cup", "medium", med, 0.80) == (0.90, "cup", "medium")
    vh = coffee_mod.warm_hue_median(BANK.get("coffee_vanilla"))
    assert vh is not None and vh > coffee_mod.HAZELNUT_HUE_MAX, vh
    assert coffee_mod.resolve_warm_extra(0.90, "extra", "caramel", BANK.get("coffee_vanilla"), 0.80) == (0.90, "extra", "caramel")
    print(f"OK chroma guard: yellow template hue={yh} -> hazelnut; red caramel hue={rh} stays caramel")


def test_real_yellow_pixels_survive_red_template_outranking():
    """On real yellow pixels, a higher red template score must not choose red."""
    im = frame("coffee_tier2_step1.png")
    orig_scan = VIS._scan

    def rigged(frame_, name, box):
        b = orig_scan(frame_, name, box)
        if name == "coffee_caramel" and b and box[0] == 200 and box[1] == 184:
            return (0.99,) + b[1:]
        return b

    VIS._scan = rigged
    try:
        fixed = VIS.read_active_order(im)
        assert fixed["extras"] == ["hazelnut"], fixed
        with mock.patch.object(coffee_mod, "resolve_warm_extra",
                               lambda score, kind, name, patch, haz: (score, kind, name)):
            raw = VIS.read_active_order(im)
        assert raw["extras"] == ["caramel"], raw
    finally:
        VIS._scan = orig_scan
    print("OK decision on real yellow pixels: raw red winner ['caramel'] -> guarded ['hazelnut']")


class _ClickSink:
    def __init__(self):
        self.clicks = []

    def is_foreground(self):
        return True

    def click(self, x, y, *a, **k):
        self.clicks.append((x, y))


def _runner_with_frame(name):
    r = object.__new__(coffee_mod.CoffeeRunner)
    r.vision = VIS
    r.g = _ClickSink()
    r.L = None
    r.log = lambda *a, **k: None
    order = r.vision.read_active_order(frame(name))
    assert order is not None
    return r, order


def test_click_routing_yellow_goes_to_yellow_not_red():
    for fname in ("coffee_tier2_step1.png", "coffee_tier2_step2.png"):
        r, order = _runner_with_frame(fname)
        assert order["extras"] == ["hazelnut"], (fname, order)
        r._click_step2(order["extras"])
        assert r.g.clicks == [(1324, 405), (1326, 796)], (fname, r.g.clicks)
        assert (1440, 405) not in r.g.clicks, (fname, r.g.clicks)
        print(f"OK click route {fname}: yellow hazelnut -> (1324,405), not red caramel (1440,405)")
    r, order = _runner_with_frame("coffee_order_cream.png")
    assert order["extras"] == ["hazelnut", "cream"], order
    r._click_step2(order["extras"])
    assert r.g.clicks == [(1324, 405), (1209, 580), (1326, 796)], r.g.clicks
    assert (1440, 405) not in r.g.clicks
    print(f"OK click route advanced order: {r.g.clicks} (no red caramel 1440,405)")
    r, order = _runner_with_frame("coffee_tier2_step1.png")
    assert order["bean"] == "fruit", order
    r._click_step1(order)
    assert r.g.clicks == [(1208, 210), (1440, 392), (1326, 796)], r.g.clicks
    print(f"OK golden bean route: {order['bean']} -> {r.g.clicks[0]}")


# ---------------------------------------------------------------- diagnostics kept
class _ProbeStop(coffee_mod.CoffeeRunner):
    def __init__(self, error):
        self.error = error
        self.logs = []
        self.shots = []
        self.L = type("L", (), {"text": staticmethod(lambda: "功能轮盘")})()
        self.g = type("G", (), {"frame": staticmethod(lambda focus=False: np.zeros((870, 1538, 3), np.uint8))})()
        self.log = lambda *a, **k: self.logs.append(" ".join(str(x) for x in a))
        self.claims_budget = 1
        self.requested_runs = 1
        self.served = 0
        self.claimed = 0
        self.won = False
        self.stop_reason = "done"
        self.world_after = None
        self.shots = []
        self.cost = None
        self.preview = None
        self.rounds = []
        self.exit_world = False
        self.enter = True

    def ensure_ready(self):
        raise self.error

    def _recover_to_lobby(self):
        return "world"

    def _shot(self, name, frame=None):
        path = f"mem://{name}.png"
        self.shots.append(path)
        self._shot_frames = getattr(self, "_shot_frames", []) + [(name, frame is not None)]
        return path


def test_stopped_run_preserves_reason_stack_and_screenshot_without_input():
    stop_mod.clear()
    try:
        r = _ProbeStop(stop_mod.StopRequested("F8"))
        res = r.run()
        assert res["stop"] == "stopped" and res["stop_reason"] == "F8", res
        assert res["error_type"] == "StopRequested", res
        assert "StopRequested" in res["traceback"] and "ensure_ready" in res["traceback"], res["traceback"]
        assert res["evidence_shot"] == "mem://coffee_err_stopped.png", res
        assert res["shot"] == "mem://coffee_err_stopped.png", res
        assert r._shot_frames == [("coffee_err_stopped", True)], r._shot_frames
        assert "error" not in res, res
        joined = "\n".join(r.logs)
        assert "收到停止请求：F8" in joined and "异常栈" in joined and "StopRequested" in joined, joined
        print("OK stopped run records reason=F8, full traceback and evidence screenshot")
    finally:
        stop_mod.clear()


def test_error_run_preserves_error_stack_and_final_screenshot():
    r = _ProbeStop(RuntimeError("识别链路测试异常"))
    res = r.run()
    assert res["stop"] == "error" and res["error"] == "识别链路测试异常", res
    assert res["stop_reason"] == "识别链路测试异常" and res["error_type"] == "RuntimeError", res
    assert "RuntimeError: 识别链路测试异常" in res["traceback"], res["traceback"]
    assert res["evidence_shot"] == "mem://coffee_err_final.png", res
    assert "出错：识别链路测试异常" in "\n".join(r.logs)
    print("OK error run records original exception, traceback and final screenshot")


class _Ctx:
    def get_game(self):
        return object()


def test_runner_report_includes_stop_reason():
    plan = {"auto": True, "auto_sub": {"stamina": False, "vine": False, "coffee": True},
            "coffee": {"claims": 6}}
    r = runner_mod.DailyRunner(_Ctx(), plan, log=lambda *a, **k: None, emit=lambda e: None)
    r._ensure_world = lambda *a, **k: True
    res = {"stop": "stopped", "served": 47, "claimed": 0, "cost": None, "preview": None,
           "world": False, "stop_reason": "F8", "error_type": "StopRequested",
           "traceback": "Traceback ..."}
    with mock.patch.object(coffee_mod, "run_coffee", return_value=res), \
            mock.patch("sc.live.Live", lambda game=None: object()):
        r._run_coffee()
    actual = r.results[0]["actual"]
    assert r.results[0]["status"] == "fail", r.results
    assert "stop=stopped" in actual and "原因=F8" in actual and "出杯 47" in actual, actual
    plan_ok = dict(plan, coffee={"claims": 1})
    r2 = runner_mod.DailyRunner(_Ctx(), plan_ok, log=lambda *a, **k: None, emit=lambda e: None)
    r2._ensure_world = lambda *a, **k: True
    ok_res = {"stop": "done", "won": True, "served": 61, "claimed": 1, "cost": 6,
              "preview": 6000, "world": True, "requested_runs": 1, "completed_runs": 1,
              "runs": [{"run": 1, "won": True, "served": 61, "claimed": 1,
                        "cost": 6, "preview": 6000}]}
    with mock.patch.object(coffee_mod, "run_coffee", return_value=ok_res), \
            mock.patch("sc.live.Live", lambda game=None: object()):
        r2._run_coffee()
    actual2 = r2.results[0]["actual"]
    assert r2.results[0]["status"] == "ok", r2.results
    assert "stop=done" in actual2 and "完成 1/1 次营业" in actual2 and "出杯 61" in actual2, actual2
    print("OK DailyRunner actual carries reason on stop, unchanged on success")


def test_task_log_persists_multiline_traceback_locally():
    old_env = os.environ.get("CSP_NO_TASK_LOG")
    old_root = runner_mod.ROOT
    with tempfile.TemporaryDirectory(prefix="csp_coffee_incident_") as td:
        runner_mod.ROOT = td
        os.environ.pop("CSP_NO_TASK_LOG", None)
        got = []
        try:
            r = runner_mod.DailyRunner(_Ctx(), {"auto": True}, log=lambda *a, **k: got.append(a), emit=lambda e: None)
            path = r._open_task_log()
            assert path and os.path.isfile(path) and os.path.commonpath([path, td]) == td, path
            r.log("开始每日任务：1 项：咖啡工坊")
            r.log("[咖啡] 异常栈：\nTraceback (most recent call last):\n  line A\nStopRequested: F8")
            text = open(path, encoding="utf-8").read()
            assert "开始每日任务" in text and "Traceback (most recent call last):" in text, text
            assert "\n" in text and "[info]" in text, text
            assert any("异常栈" in str(a) for a in got), got
        finally:
            runner_mod.ROOT = old_root
            if old_env is None:
                os.environ.pop("CSP_NO_TASK_LOG", None)
            else:
                os.environ["CSP_NO_TASK_LOG"] = old_env
    print("OK task log mirrors GUI text and persists multi-line traceback")


def main():
    test_real_yellow_targets_map_to_yellow_hazelnut_not_red()
    test_real_20261228_error_frame_recovers_hazelnut_not_unknown_or_red()
    test_color_guard_threshold_floor_is_limited_to_confirmed_reclassification()
    test_color_guard_only_overrides_red_warm_candidate_on_yellow_pixels()
    test_real_yellow_pixels_survive_red_template_outranking()
    test_click_routing_yellow_goes_to_yellow_not_red()
    test_stopped_run_preserves_reason_stack_and_screenshot_without_input()
    test_error_run_preserves_error_stack_and_final_screenshot()
    test_runner_report_includes_stop_reason()
    test_task_log_persists_multiline_traceback_locally()
    print("ALL COFFEE YELLOW-VS-RED INCIDENT OFFLINE REGRESSIONS OK")


if __name__ == "__main__":
    main()
