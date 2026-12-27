"""Offline regression suite for gather route v2 (no game, desktop or real key input).

Run:  python -X utf8 tools/test_gather_v2_offline.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sc import stop as _stop
from sc import routelib, route_schema, pickup_evidence
from sc.input_lease import OwnedInput, sleep_interruptible
from sc.pickup_evidence import ToastTracker, parse_gain_text, parse_weak_text, new_eligible_episode
from sc.route_session import RunSession, read_journal, inspect_run
from sc.route_schema import RouteValidationError, compile_route
from tasks.gather_v2_engine import RouteEngine


FAST_POLICY = {
    "baseline_ms": 100, "poll_ms": 50, "event_settle_ms": 300, "miss_gap_ms": 250,
    "move_settle_ms": 30, "max_pulse_ms": 300, "key_interval_ms": 20,
    "pickup_wait_ms": 800, "hold_wait_ms": 1000, "target_timeout_ms": 30000,
}


def make_route(targets, *, rid="test_route", item="gather_mistletoe", policy=None,
               start=None, **extra):
    r = {
        "schema": 2, "id": rid,
        "name": {"zh": "离线测试路线", "en": "Offline test route"},
        "material": {"id": item, "zh": "金枝槲寄生" if item == "gather_mistletoe" else "小罐螺",
                     "en": "test material"},
        "region": {"zh": "桥前区", "en": "Bridgehead"},
        "origin": "manual", "recorded": False,
        "policy": dict(FAST_POLICY, **(policy or {})),
        "targets": targets,
        "verification": {"auto": {"status": "untested"}},
    }
    if start is not None:
        r["start"] = start
    r.update(extra)
    return r


def pickup_target(tid="T1", at=(25.0, 0.0), *, item="gather_mistletoe",
                  tol=1.0, attempts=1, wait_ms=800, method="interact",
                  extra_steps=None, expected=1, on_fail=None):
    steps = []
    if at is not None:
        steps.append({"op": "move", "to": [float(at[0]), float(at[1])], "tol": tol,
                      "mode": "walk", "max_sec": 20})
    if extra_steps:
        steps.extend(extra_steps)
    steps.append({"op": "pickup", "method": method, "attempts": attempts,
                  "wait_ms": wait_ms})
    t = {"target_id": tid, "item_id": item, "expected_units": expected, "steps": steps}
    if on_fail:
        t["on_fail"] = on_fail
    return t


class FakeIO:
    """Minimal virtual-time game IO.

    Keys w/a/s/d move the fake character at 10 units/second according to the
    world basis W=(+x), A=(−y).  OCR returns world HUD + currently active
    scheduled toast lines.  No real key/mouse is ever touched.
    """

    _virtual_clock = True

    def __init__(self, *, world=True):
        self.t = 0.0
        self.world = bool(world)
        self.pos = [0.0, 0.0]
        self.speed = 10.0
        self.locked = False
        self.keys_down = set()
        self.buttons_down = set()
        self.vel = {"w": (1.0, 0.0), "a": (0.0, -1.0), "s": (-1.0, 0.0), "d": (0.0, 1.0)}
        self.hooks = {}
        self.timers = []
        self.down_counts = {}
        self.up_counts = {}
        self.moves = []
        self.frame_obj = None
        self.locator_fail = False
        self.events = []

    def now(self):
        return self.t

    def _move_held(self, ms):
        if self.locked:
            return
        dt = ms / 1000.0
        for k in list(self.keys_down):
            v = self.vel.get(k)
            if v:
                self.pos[0] += v[0] * self.speed * dt
                self.pos[1] += v[1] * self.speed * dt

    def sleep_slice(self, ms):
        self._move_held(ms)
        self.t += float(ms)
        h = self.hooks.get("sleep")
        if h:
            h(self, ms)

    def schedule_toast(self, delay_ms, duration_ms, text, box=None):
        self.timers.append({"appear": self.t + float(delay_ms),
                            "until": self.t + float(delay_ms) + float(duration_ms),
                            "text": str(text), "box": box})

    def texts(self):
        if not self.world:
            return [("探索度 18.00% | 快速移动 | 游览手册", 0.99, (0, 0, 300, 30))]
        out = [("召唤马匹 V | 功能轮盘 Tab | 抓取 | 观察", 0.99, (0, 0, 400, 24))]
        for i, tb in enumerate(self.timers):
            if tb["appear"] <= self.t < tb["until"]:
                out.append((tb["text"], 0.98, tb["box"] or (900, 500 + i * 30, 130, 26)))
        return out

    def frame(self):
        return self.frame_obj

    def _call_hook(self, name, arg):
        h = self.hooks.get(name)
        if h:
            h(self, arg)

    def key_down(self, key):
        if _stop.is_set():
            raise AssertionError(f"new key_down({key}) after stop")
        self.down_counts[key] = self.down_counts.get(key, 0) + 1
        self.events.append(("down", key, self.t))
        self._call_hook("key_down", key)
        self.keys_down.add(key)

    def release_key(self, key):
        self.up_counts[key] = self.up_counts.get(key, 0) + 1
        self.events.append(("up", key, self.t))
        self.keys_down.discard(key)
        self._call_hook("key_up", key)

    def mouse_down(self, button):
        if _stop.is_set():
            raise AssertionError(f"new mouse_down({button}) after stop")
        self.down_counts[button] = self.down_counts.get(button, 0) + 1
        self.events.append(("down", button, self.t))
        self._call_hook("mouse_down", button)
        self.buttons_down.add(button)

    def release_mouse(self, button):
        self.up_counts[button] = self.up_counts.get(button, 0) + 1
        self.events.append(("up", button, self.t))
        self.buttons_down.discard(button)
        self._call_hook("mouse_up", button)

    def move_rel(self, dx, dy):
        if _stop.is_set():
            raise AssertionError("new move_rel after stop")
        self.moves.append((dx, dy))
        self.events.append(("move_rel", (dx, dy), self.t))


class FakeLocator:
    def __init__(self, io):
        self.io = io
        self.calls = []
        self.fail = False

    def locate(self, hint=None, fast=True, big=False):
        self.calls.append({"hint": hint, "fast": fast, "big": big})
        if self.fail or self.io.locator_fail:
            return None
        return {"x": self.io.pos[0], "y": self.io.pos[1],
                "source": "worldmap" if big else "minimap", "inliers": 30}


class Base(unittest.TestCase):
    def setUp(self):
        _stop.clear()
        self.tmp = tempfile.TemporaryDirectory(prefix="gather_v2_test_")
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(_stop.clear)
        self.io = FakeIO()
        self.loc = FakeLocator(self.io)

    def run_engine(self, route, *, io=None, locator=None, initial_heading=(1.0, 0.0),
                   **kwargs):
        io = io or self.io
        locator = locator or self.loc
        eng = RouteEngine(io, route, locator=locator,
                          session_root=os.path.join(self.tmp.name, "runs"),
                          initial_heading=initial_heading, **kwargs)
        return eng.run(), eng

    def hook_f(self, delay=200, duration=900, text="金枝槲寄生 x1", only_nth=None):
        count = {"n": 0}

        def hook(io, key):
            if key != "f":
                return
            count["n"] += 1
            if only_nth is not None and count["n"] != only_nth:
                return
            io.schedule_toast(delay, duration, text)
        self.io.hooks["key_down"] = hook
        return count

    def hook_hold(self, delay=300, duration=1000, text="小罐螺 x1"):
        def hook(io, button):
            if button == "left":
                io.schedule_toast(delay, duration, text)
        self.io.hooks["mouse_down"] = hook


# ==========================================================================
class SchemaTests(unittest.TestCase):
    def test_legacy_compile_keeps_order_and_original_file(self):
        path = os.path.join(ROOT, "routes", "mistletoe_bridgehead.json")
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        before = copy.deepcopy(raw)
        c = compile_route(raw)
        self.assertEqual(c["source_schema"], 1)
        self.assertEqual(raw, before)
        plan = c["route"]
        self.assertEqual(plan["schema"], 2)
        self.assertEqual([t["target_id"] for t in plan["targets"]],
                         ["GM0205", "GM0208", "GM0211"])
        self.assertEqual(plan["start"]["teleport"]["pin_id"], "TP0202")
        for t in plan["targets"]:
            self.assertEqual([s["op"] for s in t["steps"]], ["move", "pickup"])
            self.assertEqual(t["steps"][0]["tol"], 4.0)
            self.assertEqual(t["steps"][1]["method"], "interact")
            self.assertEqual(t["expected_units"], 1)
        self.assertEqual(c["route"]["verification"]["auto"]["status"], "untested")
        self.assertEqual(c["digest"], compile_route(raw)["digest"])
        self.assertEqual(c["digest"], compile_route(copy.deepcopy(raw))["digest"])
        bad = copy.deepcopy(raw)
        bad["waypoints"][1]["x"] += 0.5
        self.assertNotEqual(c["digest"], compile_route(bad)["digest"])

    def test_goto_group_and_trailing_goto(self):
        raw = {
            "schema": 1, "id": "g", "name": {"zh": "g"}, "material": {"id": "gather_snail", "zh": "小罐螺"},
            "region": {"zh": "x"}, "teleport": {"pin_id": "TP1", "pos": [1, 2]},
            "waypoints": [
                {"x": 10, "y": 10, "action": "goto"},
                {"x": 12, "y": 10, "action": "goto", "tolerance": 2.0},
                {"x": 13, "y": 10, "action": "pickup", "target_id": "A", "tolerance": 1.5},
                {"x": 15, "y": 10, "action": "goto"},
                {"x": 16, "y": 10, "action": "pickup", "target_id": "B"},
                {"x": 20, "y": 10, "action": "goto"},
            ],
        }
        plan = compile_route(raw)["route"]
        self.assertEqual([t["target_id"] for t in plan["targets"]], ["A", "B", "__walk"])
        self.assertEqual([s["op"] for s in plan["targets"][0]["steps"]],
                         ["move", "move", "move", "pickup"])
        self.assertEqual([s["to"] for s in plan["targets"][0]["steps"][:3]],
                         [[10, 10], [12, 10], [13, 10]])
        self.assertEqual(plan["targets"][1]["steps"][0]["tol"], 3.0)
        self.assertEqual(plan["targets"][2]["expected_units"], 0)
        self.assertEqual([s["op"] for s in plan["targets"][2]["steps"]], ["move"])

    def test_v2_variants_validation_and_optional_fields(self):
        look = {"op": "look", "dx": 12, "dy": -4, "anchor": "aim_1", "min_score": 0.91}
        hold_target = {"target_id": "H", "item_id": "gather_snail", "expected_units": 1,
                       "steps": [{"op": "move", "to": [1, 2], "tol": 1.0}, look,
                                 {"op": "pickup", "method": "hold_left", "hold_ms": 500,
                                  "attempts": 1, "wait_ms": 1000}]}
        r = make_route([hold_target], item="gather_snail", camera_note="future optional")
        r["targets"][0]["custom_tag"] = {"anything": 1}
        r["targets"][0]["steps"][0]["comment"] = "future optional"
        c = compile_route(r)
        self.assertEqual(c["source_schema"], 2)
        self.assertTrue(any("camera_note" in w for w in c["warnings"]))
        self.assertTrue(any("custom_tag" in w for w in c["warnings"]))
        plan = c["route"]
        self.assertEqual(plan["targets"][0]["steps"][1]["anchor"], "aim_1")
        self.assertEqual(plan["targets"][0]["steps"][2]["hold_ms"], 500)
        self.assertEqual(plan["policy"]["pickup_wait_ms"], 800)  # test policy preserved
        self.assertEqual(plan["targets"][0]["_extra"]["custom_tag"], {"anything": 1})
        # no-anchor look is editable/runnable; it is observed, not verified
        r2 = make_route([{"target_id": "L", "item_id": "gather_mistletoe",
                          "expected_units": 0,
                          "steps": [{"op": "look", "dx": 3, "dy": 4},
                                    {"op": "raw_key", "key": "space", "hold_ms": 80},
                                    {"op": "wait", "ms": 20},
                                    {"op": "raw_key", "key": "shift", "hold_ms": 30}]}])
        self.assertEqual(compile_route(r2)["route"]["targets"][0]["expected_units"], 0)

    def test_hard_errors(self):
        good = make_route([pickup_target()])
        base = compile_route(good)
        self.assertEqual(base["source_schema"], 2)

        def bad(mut):
            r = copy.deepcopy(good)
            mut(r)
            with self.assertRaises(RouteValidationError) as cm:
                compile_route(r)
            return cm.exception

        # schema and executable enums
        e = bad(lambda r: r.update(schema=3)); self.assertTrue(any("schema" in x for x in e.errors))
        e = bad(lambda r: r["targets"][0]["steps"][0].update(mode="fly")); self.assertTrue(any("mode" in x for x in e.errors))
        e = bad(lambda r: r["targets"][0]["steps"].insert(1, {"op": "teleport"})); self.assertTrue(any("op" in x for x in e.errors))
        e = bad(lambda r: r["targets"][0]["steps"][1].update(method="F")); self.assertTrue(any("method" in x for x in e.errors))
        # hold without anchor look
        r = copy.deepcopy(good)
        r["targets"][0]["steps"][-1].update(method="hold_left", hold_ms=300)
        with self.assertRaises(RouteValidationError) as cm:
            compile_route(r)
        self.assertTrue(any("hold_left" in x for x in cm.exception.errors))
        # steps after pickup are never executed -> reject
        e = bad(lambda r: r["targets"][0]["steps"].append({"op": "wait", "ms": 10}))
        self.assertTrue(any("pickup 之后" in x for x in e.errors))
        # expected >0 needs pickup; expected 0 forbids it
        r = copy.deepcopy(good); r["targets"][0]["steps"] = [r["targets"][0]["steps"][0]]
        with self.assertRaises(RouteValidationError) as cm:
            compile_route(r)
        self.assertTrue(any("pickup" in x for x in cm.exception.errors))
        r = copy.deepcopy(good); r["targets"][0]["expected_units"] = 0
        with self.assertRaises(RouteValidationError) as cm:
            compile_route(r)
        # raw key allowlist and numeric validation
        r = copy.deepcopy(good)
        r["targets"][0] = {"target_id": "K", "item_id": "gather_mistletoe", "expected_units": 0,
                          "steps": [{"op": "raw_key", "key": "esc", "hold_ms": 50}]}
        with self.assertRaises(RouteValidationError) as cm:
            compile_route(r)
        self.assertTrue(any("key" in x for x in cm.exception.errors))
        e = bad(lambda r: r["targets"][0]["steps"][0].update(to=[float("nan"), 1]))
        self.assertTrue(any("to" in x for x in e.errors))
        e = bad(lambda r: r["policy"].update(pickup_attempts=5))
        self.assertTrue(any("pickup_attempts" in x for x in e.errors))
        e = bad(lambda r: r["targets"][0]["steps"][0].update(max_sec=True))
        self.assertTrue(any("max_sec" in x for x in e.errors))
        # hold_left with a prior anchor look passes
        r = copy.deepcopy(good)
        r["targets"][0]["steps"].insert(1, {"op": "look", "dx": 0, "dy": 0, "anchor": "anchor_ok"})
        r["targets"][0]["steps"][-1].update(method="hold_left", hold_ms=300)
        self.assertEqual(compile_route(r)["route"]["targets"][0]["steps"][-1]["method"], "hold_left")

    def test_proximity_pickup_schema(self):
        t = {"target_id": "P1", "item_id": "gather_mistletoe", "expected_units": 1, "steps": [
            {"op": "move", "to": [10, 0], "tol": 1.0},
            {"op": "pickup", "method": "proximity", "wait_ms": 500},
        ]}
        plan = compile_route(make_route([t]))["route"]
        st = plan["targets"][0]["steps"][-1]
        self.assertEqual(st["method"], "proximity")
        self.assertEqual(st["attempts"], 1)
        self.assertEqual(st["wait_ms"], 500)
        self.assertNotIn("hold_ms", st)
        t2 = copy.deepcopy(t); t2["steps"][-1]["attempts"] = 2
        with self.assertRaises(RouteValidationError) as cm:
            compile_route(make_route([t2]))
        self.assertTrue(any("proximity" in x for x in cm.exception.errors))

    def test_v1_summary_and_save_route_accepts_v2(self):
        old = routelib.load_route("mistletoe_bridgehead")
        self.assertIn("拾取待刷新复测", routelib.route_summary(old, "zh"))
        new = make_route([pickup_target()])
        self.assertEqual(routelib.validate_route(new), [])
        self.assertIn("尚未自动验证", routelib.route_summary(new, "zh"))
        new["verification"]["auto"] = {"status": "passed", "run_id": "r1"}
        self.assertIn("自动回放已验证", routelib.route_summary(new, "zh"))


# ==========================================================================
class EvidenceTests(unittest.TestCase):
    def test_strict_parser(self):
        self.assertEqual(parse_gain_text("金枝栅寄生X1"), ("gather_mistletoe", 1))
        self.assertEqual(parse_gain_text("金枝槲寄生 x 2"), ("gather_mistletoe", 2))
        self.assertEqual(parse_gain_text("小罐螺 x 12"), ("gather_snail", 12))
        self.assertEqual(parse_gain_text("可回收白砂×3"), ("gather_whitesand", 3))
        self.assertEqual(parse_gain_text("短效电击核心 * 2"), ("gather_electrocore", 2))
        self.assertEqual(parse_gain_text("Golden Mistletoe x1"), ("gather_mistletoe", 1))
        for bad in ("金枝槲寄生", "金枝槲寄生 | 抓取 | 观察", "小罐螺 x0", "小罐螺 x1000",
                    "mistletoe x1", "任务完成 金枝槲寄生", "金枝槲寄生x"):
            self.assertIsNone(parse_gain_text(bad), bad)
        self.assertEqual(parse_weak_text("金枝槲寄生"), ("gather_mistletoe", "item_name_only"))
        self.assertEqual(parse_weak_text("已采集完成"), (None, "completion_phrase"))
        self.assertIsNone(parse_weak_text("金枝槲寄生 x1"))
        self.assertIsNone(parse_weak_text("召唤马匹 | 功能轮盘"))
        # English aliases resolve
        self.assertEqual(parse_gain_text("Jar Snail ×4"), ("gather_snail", 4))

    def test_tracker_baseline_old_toast_never_counts(self):
        tr = ToastTracker(prefix="t0", miss_gap_ms=700)
        old = [("金枝槲寄生 x1", 0.99, (900, 500, 100, 30))]
        tr.observe(old, 0); tr.observe(old, 250)
        baseline = set(tr.active_ids)
        t0 = 500.0
        tr.observe(old, t0)
        self.assertIsNone(new_eligible_episode(tr, baseline, "gather_mistletoe", t0, 250))
        # keep seeing the old toast during the window; never becomes a new event
        for t in (700, 900, 1100):
            tr.observe(old, t)
            self.assertIsNone(new_eligible_episode(tr, baseline, "gather_mistletoe", t0, 250))
        # disappears long enough to close (>700ms)
        for t in (1300, 1500, 1700, 1900):
            tr.observe([], t)
        self.assertFalse(tr.active)
        # reappears later: new episode, counts for a *later* input only
        tr.observe(old, 2100)
        ep = new_eligible_episode(tr, baseline, "gather_mistletoe", t0, 250)
        self.assertIsNotNone(ep)
        self.assertNotIn(ep.event_id, baseline)
        self.assertEqual(ep.qty, 1)

    def test_tracker_dedupe_missed_frames_and_new_lifecycle(self):
        tr = ToastTracker(prefix="t1", miss_gap_ms=700)
        box = (900, 500, 110, 30)
        # input at 1000; event appears at 1100
        seen = []
        for t, text in ((1000, None), (1100, "金枝栅寄生 x1"), (1250, "金枝栅寄生 x1"),
                        (1400, "金枝栅寄生 x1"), (1500, None), (1600, "金枝栅寄生 x1"),
                        (1750, "金枝栅寄生 x1")):
            items = [(text, 0.99, box)] if text else []
            tr.observe(items, t)
        active = tr.active
        self.assertEqual(len(active), 1)
        ep = active[0]
        self.assertEqual(ep.first_seen, 1100)
        self.assertEqual(ep.qty, 1)
        self.assertEqual(ep.qty_confidence, "high")
        self.assertGreaterEqual(len(ep.samples), 4)  # 1 missed frame merged
        # disappear > gap to close
        for t in (2000, 2250, 2500):
            tr.observe([], t)
        self.assertFalse(tr.active)
        self.assertTrue(ep.closed)
        # reappear -> new event_id (a real second pickup)
        tr.observe([("金枝栅寄生 x1", 0.99, box)], 2700)
        ids = [e.event_id for e in tr.all_episodes]
        self.assertEqual(len(set(ids)), 2)
        self.assertNotEqual(ids[0], ids[1])
        # baseline id shields the first event; second is eligible for input at 2600
        self.assertEqual(ids[0], ep.event_id)
        ep2 = new_eligible_episode(tr, {ids[0]}, "gather_mistletoe", 2600, 250)
        self.assertIsNotNone(ep2); self.assertEqual(ep2.event_id, ids[1])
        self.assertEqual(parse_weak_text("已采集完成")[1], "completion_phrase")
        # a miss gap >700ms splits even without explicit missing frames
        tr2 = ToastTracker(prefix="x", miss_gap_ms=700)
        tr2.observe([("小罐螺 x1", .99, box)], 0)
        tr2.observe([("小罐螺 x1", .99, box)], 900)
        self.assertEqual(len(tr2.all_episodes), 2)

    def test_qty_mode_and_low_confidence(self):
        box = (900, 500, 110, 30)
        tr = ToastTracker(prefix="q", miss_gap_ms=700)
        for t, text in ((0, "金枝槲寄生 x1"), (100, "金枝槲寄生 x1"), (200, "金枝槲寄生 x8"),
                        (300, "金枝槲寄生 x1"), (400, "金枝槲寄生 x1")):
            tr.observe([(text, .99, box)], t)
        ep = tr.active[0]
        self.assertEqual(ep.qty, 1)
        self.assertEqual(ep.qty_confidence, "high")
        self.assertEqual(ep.qty_detail()["samples"], [1, 1, 8, 1, 1])
        tr2 = ToastTracker(prefix="one", miss_gap_ms=700)
        tr2.observe([("小罐螺 x8", .99, box)], 0)
        self.assertEqual(tr2.active[0].qty, 8)
        self.assertEqual(tr2.active[0].qty_confidence, "low")
        # non-target item does not qualify, two far boxes same frame are two episodes
        tr3 = ToastTracker(prefix="multi", miss_gap_ms=700)
        obs = [("小罐螺 x1", .99, (100, 100, 100, 30)),
               ("小罐螺 x1", .99, (500, 500, 100, 30)),
               ("可回收白砂 x2", .99, (800, 500, 100, 30))]
        tr3.observe(obs, 1000)
        self.assertEqual(len(tr3.active), 3)
        self.assertIsNone(new_eligible_episode(tr3, set(), "gather_mistletoe", 1000, 250))
        ep_s = new_eligible_episode(tr3, set(), "gather_snail", 1000, 250)
        self.assertIsNotNone(ep_s); self.assertEqual(ep_s.qty, 1)


# ==========================================================================
class EngineTests(Base):
    def test_f_interact_success_journal_and_strict_units(self):
        self.hook_f(delay=200, duration=900, text="金枝槲寄生 x1")
        route = make_route([pickup_target()])
        res, eng = self.run_engine(route)
        self.assertEqual(res["status"], "completed", {k: res[k] for k in
                                                      ("status","error","reason","warnings")})
        self.assertTrue(res["ok"])
        self.assertEqual(res["collected"], 1)
        self.assertEqual(res["picked"], ["T1"])
        self.assertEqual(res["targets"][0]["status"], "picked")
        self.assertEqual(res["targets"][0]["units_confirmed"], 1)
        self.assertEqual(res["targets"][0]["qty_confidence"], "high")
        self.assertTrue(res["targets"][0]["event_ids"])
        self.assertTrue(res["held_inputs_released"])
        self.assertEqual(self.io.down_counts.get("f"), 1)
        self.assertEqual(self.io.up_counts.get("f"), 1)
        self.assertFalse(self.io.keys_down); self.assertFalse(self.io.buttons_down)
        self.assertEqual(self.io.down_counts.get("w", 0), self.io.up_counts.get("w", 0))
        rd = res["evidence_dir"]
        self.assertTrue(os.path.isdir(rd))
        for name in ("manifest.json", "journal.jsonl", "state.json", "result.json"):
            self.assertTrue(os.path.isfile(os.path.join(rd, name)), name)
        self.assertTrue(os.path.isdir(os.path.join(rd, "ocr")))
        journal = read_journal(rd)
        kinds = [e["kind"] for e in journal]
        self.assertIn("run_started", kinds); self.assertIn("target_committed", kinds)
        self.assertIn("run_finished", kinds)
        self.assertEqual([e["seq"] for e in journal], sorted(e["seq"] for e in journal))
        self.assertIn("input_down", kinds); self.assertIn("input_up", kinds)
        c = journal.index(next(e for e in journal if e["kind"] == "target_committed"))
        f_down = next(i for i, e in enumerate(journal)
                      if e["kind"] == "input_down" and e.get("key") == "f")
        self.assertLess(f_down, c)
        self.assertTrue(any(e["kind"] == "gain_observation" for e in journal))
        self.assertTrue(any(e["kind"] == "position" for e in journal))
        with open(os.path.join(rd, "result.json"), encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved["status"], "completed")
        self.assertEqual(saved["run_id"], res["run_id"])
        state = inspect_run(rd)["state"]
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["targets"]["T1"]["status"], "picked")
        ocr_files = os.listdir(os.path.join(rd, "ocr"))
        self.assertTrue(ocr_files)

    def test_quantity_x2_counts_units_but_one_event(self):
        self.hook_f(delay=200, duration=900, text="可回收白砂 x2")
        t = pickup_target(item="gather_whitesand", expected=1)
        c = copy.deepcopy(make_route([t]))
        c["material"]["id"] = "gather_whitesand"
        # Force a non-1 expected for accurate semantics check
        c["targets"][0]["expected_units"] = 2
        res, _ = self.run_engine(c)
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["collected"], 2)
        self.assertEqual(len(res["targets"][0]["event_ids"]), 1)
        self.assertEqual(res["targets"][0]["units_confirmed"], 2)

    def test_f_no_toast_is_no_gain_and_next_target_can_succeed(self):
        self.hook_f(delay=150, duration=500, text="金枝槲寄生 x1", only_nth=2)
        targets = [
            pickup_target("T1", at=(15, 0), attempts=1, wait_ms=400),
            pickup_target("T2", at=(30, 0), attempts=1, wait_ms=500),
        ]
        res, _ = self.run_engine(make_route(targets), need=1)
        self.assertEqual(res["collected"], 1)
        self.assertEqual(res["targets"][0]["status"], "no_gain")
        self.assertEqual(res["targets"][1]["status"], "picked")
        self.assertEqual(res["picked"], ["T2"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "completed")
        self.assertEqual(self.io.down_counts.get("f"), 2)
        self.assertEqual(res["missed"], ["T1"])

    def test_f_no_toast_partial_never_says_picked(self):
        route = make_route([pickup_target(attempts=1, wait_ms=350)])
        res, _ = self.run_engine(route)
        self.assertEqual(res["status"], "partial")
        self.assertFalse(res["ok"])
        self.assertEqual(res["collected"], 0)
        self.assertEqual(res["targets"][0]["status"], "no_gain")
        self.assertEqual(res["targets"][0]["reason"], "unclassified")
        self.assertEqual(res["missed"], ["T1"])
        self.assertEqual(res["picked"], [])
        # weak item name only is not strong evidence for F either
        self.hook_f(delay=100, duration=400, text="金枝槲寄生 | 已采集完成")
        res2, _ = self.run_engine(route)
        self.assertEqual(res2["targets"][0]["status"], "no_gain")
        self.assertEqual(res2["collected"], 0)

    def test_f_retry_second_attempt_finds_gain(self):
        count = self.hook_f(delay=100, duration=400, text="金枝槲寄生 x1", only_nth=2)
        route = make_route([pickup_target(at=None, attempts=2, wait_ms=350)])
        res, _ = self.run_engine(route)
        self.assertEqual(count["n"], 2)
        self.assertEqual(res["targets"][0]["status"], "picked")
        self.assertEqual(len(res["targets"][0]["steps"][0]["attempts"]), 2)
        self.assertEqual(res["targets"][0]["steps"][0]["attempts"][0]["outcome"], "no_gain")
        self.assertEqual(res["targets"][0]["steps"][0]["attempts"][1]["outcome"], "picked")

    def test_hold_left_requires_anchor_and_never_presses_without_it(self):
        t = {"target_id": "H1", "item_id": "gather_snail", "expected_units": 1, "steps": [
            {"op": "move", "to": [15.0, 0.0], "tol": 1.0, "max_sec": 20},
            {"op": "look", "dx": 0, "dy": 0, "anchor": "anch", "min_score": 0.9,
             "retries": 0, "settle_ms": 0},
            {"op": "pickup", "method": "hold_left", "attempts": 1, "wait_ms": 500},
        ]}
        route = make_route([t], item="gather_snail")
        assets = os.path.join(self.tmp.name, "assets")
        os.makedirs(assets)
        res, _ = self.run_engine(route, assets_dir=assets)
        self.assertEqual(res["targets"][0]["status"], "aim_unverified")
        self.assertEqual(res["targets"][0]["reason"], "anchor_missing")
        self.assertEqual(self.io.down_counts.get("left", 0), 0)
        self.assertEqual(self.io.buttons_down, set())
        self.assertFalse(res["ok"])

    def test_hold_left_with_valid_anchor_and_delayed_gain(self):
        import numpy as np
        import cv2
        img = np.zeros((120, 160, 3), dtype=np.uint8)
        cv2.rectangle(img, (35, 35), (95, 80), (255, 255, 255), 3)
        cv2.circle(img, (65, 58), 14, (120, 200, 255), -1)
        self.io.frame_obj = img
        assets = os.path.join(self.tmp.name, "assets")
        os.makedirs(assets)
        cv2.imwrite(os.path.join(assets, "anch.png"), img[20:100, 20:120])
        t = {"target_id": "H1", "item_id": "gather_snail", "expected_units": 1, "steps": [
            {"op": "move", "to": [15.0, 0.0], "tol": 1.0, "max_sec": 20},
            {"op": "look", "dx": 0, "dy": 0, "anchor": "anch", "min_score": 0.9,
             "retries": 0, "settle_ms": 0},
            {"op": "pickup", "method": "hold_left", "hold_ms": 300,
             "attempts": 1, "wait_ms": 500},
        ]}
        self.hook_hold(delay=300, duration=1000, text="小罐螺 x1")
        route = make_route([t], item="gather_snail")
        res, _ = self.run_engine(route, assets_dir=assets)
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        self.assertEqual(res["targets"][0]["status"], "picked")
        self.assertEqual(self.io.down_counts.get("left"), 1)
        self.assertEqual(self.io.up_counts.get("left"), 1)
        self.assertFalse(self.io.buttons_down)
        journal = read_journal(res["evidence_dir"])
        kinds = [(e["kind"], e.get("key"), e.get("input")) for e in journal]
        self.assertIn(("input_down", "left", "mouse"), kinds)
        self.assertIn(("input_up", "left", "mouse"), kinds)
        self.assertLess(kinds.index(("input_down", "left", "mouse")),
                        kinds.index(("input_up", "left", "mouse")))
        look = res["targets"][0]["steps"][1]
        self.assertEqual(look["status"], "ok"); self.assertTrue(look["aim_verified"])

    def test_hold_left_weak_completion_is_inconclusive_not_picked(self):
        import numpy as np
        import cv2
        img = np.zeros((120, 160, 3), dtype=np.uint8)
        cv2.rectangle(img, (35, 35), (95, 80), (255, 255, 255), 3)
        cv2.circle(img, (65, 58), 14, (120, 200, 255), -1)
        self.io.frame_obj = img
        assets = os.path.join(self.tmp.name, "assets"); os.makedirs(assets)
        cv2.imwrite(os.path.join(assets, "anch.png"), img[20:100, 20:120])
        t = {"target_id": "H1", "item_id": "gather_snail", "expected_units": 1, "steps": [
            {"op": "look", "dx": 0, "dy": 0, "anchor": "anch", "min_score": 0.9,
             "retries": 0, "settle_ms": 0},
            {"op": "pickup", "method": "hold_left", "hold_ms": 300, "attempts": 1,
             "wait_ms": 500},
        ]}
        self.hook_hold(delay=200, duration=1000, text="已采集完成")
        res, _ = self.run_engine(make_route([t], item="gather_snail"), assets_dir=assets)
        self.assertEqual(res["targets"][0]["status"], "inconclusive")
        self.assertEqual(res["status"], "needs_review")
        self.assertFalse(res["ok"])
        self.assertEqual(res["collected"], 0)
        self.assertEqual(res["targets"][0]["units_confirmed"], 0)
        self.assertEqual(self.io.down_counts.get("left"), 1)

    def test_look_observed_without_anchor_and_raw_key_evidence_after_release(self):
        import numpy as np
        self.io.frame_obj = np.zeros((80, 100, 3), dtype=np.uint8)
        t = {"target_id": "K", "item_id": "gather_mistletoe", "expected_units": 0, "steps": [
            {"op": "look", "dx": 5, "dy": -3},
            {"op": "raw_key", "key": "space", "hold_ms": 100, "wait_ms": 50, "settle_ms": 50},
            {"op": "wait", "ms": 20},
        ]}
        res, _ = self.run_engine(make_route([t]))
        self.assertEqual(res["status"], "completed")
        self.assertTrue(res["ok"])
        self.assertEqual(res["collected"], 0)
        self.assertEqual(res["targets"][0]["status"], "reached_walk_only")
        steps = res["targets"][0]["steps"]
        self.assertEqual(steps[0]["status"], "observed")
        self.assertFalse(steps[0]["aim_verified"])
        self.assertTrue(steps[0]["experimental"])
        self.assertEqual(steps[1]["status"], "ok")
        self.assertTrue(steps[1]["ok"])
        self.assertEqual(self.io.moves, [(5, -3)])
        ev = steps[1]["evidence_frame"]
        self.assertTrue(ev and os.path.isfile(os.path.join(res["evidence_dir"], ev)))
        journal = read_journal(res["evidence_dir"])
        seq_down = next(e["seq"] for e in journal if e["kind"] == "input_down" and e.get("key") == "space")
        seq_up = next(e["seq"] for e in journal if e["kind"] == "input_up" and e.get("key") == "space")
        seq_done = next(e["seq"] for e in journal if e["kind"] == "raw_key_done" and e.get("key") == "space")
        self.assertLess(seq_down, seq_up)
        self.assertLess(seq_up, seq_done)
        # evidence capture (frame read) happens after release: journal order encodes it
        self.assertIn("post_release_ocr_recorded", steps[1])

    def test_move_blocked_is_not_reached_and_no_pickup(self):
        self.io.locked = True
        res, _ = self.run_engine(make_route([pickup_target()]))
        self.assertEqual(res["status"], "partial")
        self.assertFalse(res["ok"])
        self.assertEqual(res["targets"][0]["status"], "not_reached")
        self.assertIn(res["targets"][0]["reason"], ("blocked", "step_limit", "budget"))
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        self.assertEqual(res["failed"], ["T1"])

    def test_heading_calibration_without_injection(self):
        self.hook_f(delay=100, duration=500, text="金枝槲寄生 x1")
        res, _ = self.run_engine(make_route([pickup_target(at=(25, 0))]),
                                 initial_heading=None)
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        self.assertEqual(res["collected"], 1)
        journal = read_journal(res["evidence_dir"])
        hi = [e for e in journal if e["kind"] == "heading_initial"]
        self.assertTrue(hi); self.assertEqual(hi[0]["method"], "w")
        self.assertAlmostEqual(hi[0]["vector"][0], 1.0, places=2)
        self.assertEqual(self.io.down_counts.get("w", 0), self.io.up_counts.get("w", 0))
        self.assertEqual(self.io.down_counts.get("w"), 1 + res["targets"][0]["steps"][0]["result"]["pulses"])

    def test_localization_lost_fails_run(self):
        self.loc.fail = True
        res, _ = self.run_engine(make_route([pickup_target(at=(20, 0))]))
        self.assertEqual(res["status"], "failed")
        self.assertTrue(str(res["error"]).startswith("localization_lost"))
        self.assertEqual(res["targets"][0]["status"], "not_reached")
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        self.assertEqual(self.io.down_counts.get("w", 0), 0)

    def test_not_world_fails_without_dangerous_input(self):
        self.io.world = False
        res, _ = self.run_engine(make_route([pickup_target()]))
        self.assertEqual(res["status"], "failed")
        self.assertTrue(str(res["error"]).startswith("not_world"))
        for k in ("w", "a", "s", "d", "f", "space", "shift"):
            self.assertEqual(self.io.down_counts.get(k, 0), 0, k)
        self.assertEqual(self.io.down_counts.get("left", 0), 0)
        self.assertEqual(res["collected"], 0)
        self.assertTrue(os.path.isfile(os.path.join(res["evidence_dir"], "result.json")))

    # -------------------- proximity / passive auto pickup (new live evidence)
    def test_passive_gain_during_move_without_any_pickup_input(self):
        # Golden Mistletoe may be auto-collected by walking into the flowerbed:
        # no F prompt, no key press.  The engine must attribute the toast seen
        # while moving and must never press F/mouse.
        scheduled = {"done": False}

        def sleep_hook(io, ms):
            if not scheduled["done"] and io.pos[0] >= 8.0:
                scheduled["done"] = True
                io.schedule_toast(0, 900, "金枝槲寄生 x1")
        self.io.hooks["sleep"] = sleep_hook
        # Even though the route step is an explicit interact pickup, the gain
        # already happened passively while moving -> no F is allowed.
        route = make_route([pickup_target("T1", at=(25, 0), method="interact", wait_ms=600)])
        res, _ = self.run_engine(route)
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["why"] if "why" in res else res["reason"]))
        self.assertEqual(res["collected"], 1)
        self.assertEqual(res["picked"], ["T1"])
        t = res["targets"][0]
        self.assertEqual(t["status"], "picked")
        self.assertEqual(t["trigger"], "passive_auto")
        self.assertIn("passive_auto", t["methods"])
        self.assertEqual(t["units_confirmed"], 1)
        self.assertTrue(t["event_ids"])
        self.assertEqual(t["qty_confidence"], "high")
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        self.assertEqual(self.io.down_counts.get("left", 0), 0)
        self.assertTrue(self.io.up_counts.get("w", 0) == self.io.down_counts.get("w", 0))
        self.assertFalse(self.io.keys_down); self.assertFalse(self.io.buttons_down)
        self.assertTrue(any(s.get("status") == "interrupted" and s.get("reason") == "passive_pickup"
                            for s in t["steps"]))
        # The pickup step itself was never executed.
        self.assertFalse(any(s.get("op") == "pickup" and s.get("status") != "interrupted"
                             and s.get("attempts") for s in t["steps"]))
        journal = read_journal(res["evidence_dir"])
        kinds = [e["kind"] for e in journal]
        self.assertIn("passive_gain_observation", kinds)
        self.assertIn("passive_target_picked", kinds)
        self.assertFalse(any(e["kind"] == "input_down" and e.get("key") in ("f", "left")
                             for e in journal))

    def test_proximity_pickup_wait_zero_input_strict_toast(self):
        self.io.schedule_toast(400, 700, "金枝槲寄生 x1")
        route = make_route([pickup_target("P1", at=None, method="proximity", wait_ms=900)])
        res, _ = self.run_engine(route)
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        t = res["targets"][0]
        self.assertEqual(t["status"], "picked")
        self.assertEqual(t["trigger"], "proximity")
        self.assertEqual(t["units_confirmed"], 1)
        self.assertEqual(t["methods"], ["proximity"])
        self.assertEqual(t["qty_confidence"], "high")
        self.assertEqual(self.io.down_counts, {})  # not even F / W / ESC was sent
        self.assertFalse(self.io.moves)
        att = t["steps"][0]["attempts"]
        self.assertEqual(len(att), 1)
        self.assertTrue(att[0]["input_sent"] is False)
        self.assertEqual(att[0]["outcome"], "picked")
        journal = read_journal(res["evidence_dir"])
        self.assertTrue(any(e["kind"] == "passive_gain_observation" for e in journal))
        self.assertFalse(any(e["kind"] in ("input_down", "input_up") for e in journal[2:]))

    def test_proximity_pickup_timeout_never_presses_and_never_picks(self):
        route = make_route([pickup_target("P1", at=None, method="proximity", wait_ms=350)])
        res, _ = self.run_engine(route)
        self.assertEqual(res["status"], "partial")
        self.assertFalse(res["ok"])
        t = res["targets"][0]
        self.assertEqual(t["status"], "no_gain")
        self.assertEqual(t["reason"], "proximity_timeout")
        self.assertEqual(res["collected"], 0)
        self.assertEqual(self.io.down_counts, {})
        self.assertFalse(self.io.moves)
        self.assertEqual(res["missed"], ["P1"])
        # weak text alone never satisfies proximity
        self.io.schedule_toast(100, 900, "金枝槲寄生 | 已采集完成")
        res2, _ = self.run_engine(route)
        self.assertEqual(res2["targets"][0]["status"], "no_gain")
        self.assertEqual(res2["collected"], 0)
        self.assertEqual(self.io.down_counts, {})

    def test_grab_left_uses_only_mouse_and_requires_strict_gain(self):
        # 2026-12-28 live finding: a vivid cyan-white bud is actually visible
        # in the Boutique flowerbed, but walking to its 2-D node alone did
        # not collect it.  HUD names the left mouse button "抓取"; grab_left
        # must not send F, always release, and only a new item×N toast counts.
        t = pickup_target("G1", at=None, method="grab_left", attempts=1, wait_ms=1200)
        t["steps"][-1]["hold_ms"] = 180
        self.hook_hold(delay=250, duration=1000, text="金枝槲寄生 x1")
        res, _ = self.run_engine(make_route([t]), initial_heading=(1.0, 0.0))
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        tr = res["targets"][0]
        self.assertEqual((tr["status"], tr["trigger"], tr["units_confirmed"]),
                         ("picked", "grab_left", 1))
        self.assertEqual(self.io.down_counts.get("left"), 1)
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        self.assertFalse(self.io.buttons_down)
        self.assertFalse(self.io.keys_down)

        # Same input with no gain is an honest no_gain (never inferred from a
        # visible plant or from merely pressing the button).
        self.io = FakeIO(); self.loc = FakeLocator(self.io)
        res2, _ = self.run_engine(make_route([t]), initial_heading=(1.0, 0.0))
        self.assertEqual(res2["status"], "partial")
        self.assertEqual(res2["targets"][0]["status"], "no_gain")
        self.assertEqual(res2["collected"], 0)
        self.assertEqual(self.io.down_counts.get("left"), 1)
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        self.assertFalse(self.io.buttons_down)

    def test_grab_left_observes_toast_that_appears_during_a_long_hold(self):
        # A banner may appear and expire while the mouse is still held.  The
        # executor must OCR during the hold, keep the actual frame as evidence,
        # and still release the button exactly once.  This does not assert
        # which in-game animation a long press triggers; only the evidence
        # timing contract is tested.
        t = pickup_target("G1", at=None, method="grab_left", attempts=1, wait_ms=500)
        t["steps"][-1]["hold_ms"] = 1800
        self.hook_hold(delay=250, duration=700, text="金枝槲寄生 x1")
        res, _ = self.run_engine(make_route([t]), initial_heading=(1.0, 0.0))
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        tr = res["targets"][0]
        self.assertEqual((tr["status"], tr["trigger"], tr["units_confirmed"]),
                         ("picked", "grab_left", 1))
        self.assertEqual(self.io.down_counts.get("left"), 1)
        self.assertFalse(self.io.buttons_down)
        gains = [e for e in read_journal(res["evidence_dir"]) if e.get("kind") == "gain_observation"
                 and e.get("phase") == "during_hold"]
        self.assertEqual(len(gains), 1)
        down = next(e["seq"] for e in read_journal(res["evidence_dir"])
                    if e["kind"] == "input_down" and e.get("key") == "left")
        up = next(e["seq"] for e in read_journal(res["evidence_dir"])
                  if e["kind"] == "input_up" and e.get("key") == "left")
        self.assertTrue(down < gains[0]["seq"] < up)

    def test_passive_gain_during_wait_and_look(self):
        # wait step: gain appears while waiting, before the proximity action.
        self.io.schedule_toast(250, 900, "金枝槲寄生 x1")
        t = {"target_id": "W1", "item_id": "gather_mistletoe", "expected_units": 1, "steps": [
            {"op": "wait", "ms": 600},
            {"op": "pickup", "method": "proximity", "wait_ms": 300},
        ]}
        res, _ = self.run_engine(make_route([t]))
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        tr = res["targets"][0]
        self.assertEqual(tr["status"], "picked"); self.assertEqual(tr["trigger"], "passive_auto")
        self.assertEqual(self.io.down_counts, {})
        self.assertEqual(tr["steps"][0]["status"], "interrupted")
        self.assertFalse(any(s.get("op") == "pickup" for s in tr["steps"]))
        # look step: gain appears during camera settle.
        self.io = FakeIO(); self.loc = FakeLocator(self.io)
        self.io.schedule_toast(250, 900, "金枝槲寄生 x1")
        t2 = {"target_id": "L1", "item_id": "gather_mistletoe", "expected_units": 1, "steps": [
            {"op": "look", "dx": 2, "dy": 0, "settle_ms": 300},
            {"op": "pickup", "method": "proximity", "wait_ms": 300},
        ]}
        res2, _ = self.run_engine(make_route([t2]))
        self.assertEqual(res2["status"], "completed", (res2["status"], res2["error"], res2["reason"]))
        tr2 = res2["targets"][0]
        self.assertEqual(tr2["status"], "picked"); self.assertEqual(tr2["trigger"], "passive_auto")
        self.assertEqual(self.io.moves, [(2, 0)])
        self.assertEqual(self.io.down_counts, {})
        self.assertEqual(tr2["steps"][0]["status"], "interrupted")

    def test_heading_feedback_does_not_decay_speed_on_diagonal_pulse(self):
        # Regression from the first live run (2026-12-28 06:08): sequential
        # W+D pulses move a sensible net distance, but moved/sum(hold) looks
        # slower than walking.  The old EMA shrank speed every pulse; the
        # calibrated speed must survive when movement matches the plan.
        eng = object.__new__(RouteEngine)
        eng._w_dir = (-0.8126624329486734, -0.5827347338832163)
        eng._speed = 13.71
        eng.session = None
        actual = (-2.236, -6.487)
        eng._update_heading(
            (-0.813, -0.583), actual, 6.862, 0.98, planned_distance=6.862)
        self.assertAlmostEqual(eng._speed, 13.71, places=6)
        self.assertAlmostEqual(sum(v * v for v in eng._w_dir), 1.0, places=6)

    def test_plan_pulse_keeps_small_lateral_correction(self):
        # Regression from the third live attempt (2026-12-28 06:19): heading
        # was near parallel to a long north path, a ~25 ms sideways correction
        # was dropped by a 60 ms dead-band, and x error accumulated until the
        # character rubbed the street-side wall at (1949,3613).
        eng = object.__new__(RouteEngine)
        eng._w_dir = (-0.0673, -0.9977)
        eng._speed = 13.0
        dx, dy = -9.0, -78.0
        plan = eng._plan_pulse(dx, dy, (dx * dx + dy * dy) ** 0.5, 1.5, 0.7)
        keys = dict(plan["keys"])
        self.assertIn("w", keys)
        self.assertIn("a", keys)
        self.assertGreaterEqual(keys["a"], 18.0)
        self.assertLess(keys["a"], 60.0)


# ==========================================================================
class SafetyAndResumeTests(Base):
    def test_owned_input_releases_on_stop_and_refuses_new_input(self):
        def sleep_fn(ms):
            sleep_interruptible(self.io, ms, stop_mod=_stop, slice_ms=50)

        def hook(io, ms):
            if "w" in io.keys_down:
                _stop.request("test-stop")
        self.io.hooks["sleep"] = hook
        owned = OwnedInput(self.io, sleep_fn)
        with self.assertRaises(_stop.StopRequested):
            owned.tap("w", 500)
        self.assertNotIn("w", self.io.keys_down)
        self.assertEqual(self.io.down_counts["w"], 1)
        self.assertEqual(self.io.up_counts["w"], 1)
        self.assertFalse(owned.has_held)
        with self.assertRaises(_stop.StopRequested):
            owned.tap("f", 50)
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        with self.assertRaises(_stop.StopRequested):
            owned.mouse_hold("left", 50)
        self.assertEqual(self.io.down_counts.get("left", 0), 0)

    def test_stop_during_hold_releases_mouse_and_blocks_after_stop_inputs(self):
        # Stop while waiting for the (delayed) pickup toast after F was released.
        def hook(io, key):
            if key == "f":
                io._stop_at = io.now() + 150.0
                def stop_soon(io2, ms):
                    if getattr(io2, "_stop_at", None) is not None and io2.now() >= io2._stop_at:
                        io2._stop_at = None
                        _stop.request("wait-stop")
                io.hooks["sleep"] = stop_soon
        self.io.hooks["key_down"] = hook
        res2, _ = self.run_engine(make_route([pickup_target(at=None, attempts=1, wait_ms=500)]))
        self.assertEqual(res2["status"], "stopped")
        self.assertEqual(res2["error"], "stopped")
        self.assertTrue(res2["held_inputs_released"])
        self.assertEqual(self.io.down_counts.get("f", 1), self.io.up_counts.get("f"))
        self.assertFalse(self.io.keys_down); self.assertFalse(self.io.buttons_down)
        # result finalized on disk
        st = inspect_run(res2["evidence_dir"])
        self.assertEqual(st["state"]["status"], "stopped")
        self.assertEqual(st["result"]["status"], "stopped")
        self.assertEqual(res2["targets"][0]["status"], "not_attempted")

        # direct held mouse: OwnedInput.mouse_hold must release in finally even on stop
        self.io.hooks.clear()
        self.io.keys_down.clear(); self.io.buttons_down.clear()
        _stop.clear()
        def mouse_hook(io, ms):
            if "left" in io.buttons_down:
                _stop.request("mouse-stop")
        self.io.hooks["sleep"] = mouse_hook
        owned = OwnedInput(self.io, lambda ms: sleep_interruptible(self.io, ms, slice_ms=50))
        with self.assertRaises(_stop.StopRequested):
            owned.mouse_hold("left", 500)
        self.assertNotIn("left", self.io.buttons_down)
        self.assertEqual(self.io.up_counts.get("left", 0), self.io.down_counts.get("left", 0))
        self.assertFalse(owned.has_held)

    def test_stop_before_start_and_during_move(self):
        _stop.request("already")
        res, _ = self.run_engine(make_route([pickup_target()]))
        self.assertEqual(res["status"], "stopped")
        self.assertEqual(self.io.down_counts, {})
        _stop.clear()
        self.io = FakeIO()
        self.loc = FakeLocator(self.io)
        # stop during first W movement pulse of the target move
        def sleep_hook(io, ms):
            if "w" in io.keys_down and io.t > 0:
                _stop.request("move-stop")
        self.io.hooks["sleep"] = sleep_hook
        res2, _ = self.run_engine(make_route([pickup_target()]))
        self.assertEqual(res2["status"], "stopped")
        self.assertEqual(self.io.down_counts.get("w", 0), self.io.up_counts.get("w", 0))
        self.assertFalse(self.io.keys_down); self.assertFalse(self.io.buttons_down)
        self.assertEqual(self.io.down_counts.get("f", 0), 0)
        self.assertEqual(res2["targets"][0]["status"], "not_attempted")
        self.assertTrue(os.path.isfile(os.path.join(res2["evidence_dir"], "result.json")))

    def test_resume_same_digest_replays_moves_skips_committed_action(self):
        route = make_route([pickup_target("T1", at=(15, 0), wait_ms=500),
                            pickup_target("T2", at=(30, 0), wait_ms=500)])
        plan = compile_route(route)
        norm = plan["route"]
        root = os.path.join(self.tmp.name, "runs")
        sess = RunSession.create(root, norm, plan["digest"], source_schema=2)
        # Pretend T1 was picked just before a crash; T2 is still pending.
        sess.append("target_committed", durable=True, target_index=0, target_id="T1",
                    units_confirmed=1, event_ids=["old-evt-1"])
        state = {
            "run_id": sess.run_id, "route_id": "test_route", "route_digest": plan["digest"],
            "status": "running", "current_target_index": 1, "confirmed_units": 1,
            "committed_event_ids": ["old-evt-1"], "need": 2, "expected_units": 2,
            "targets": {
                "T1": {"status": "picked", "reason": None, "units_confirmed": 1,
                       "qty_confidence": "high", "event_ids": ["old-evt-1"],
                       "attempts": 1, "methods": ["interact"], "evidence": [], "steps": []},
                "T2": {"status": "pending", "reason": None, "units_confirmed": 0,
                       "event_ids": [], "attempts": 0, "methods": [], "evidence": [], "steps": []},
            },
        }
        sess.write_state(state)
        sess.close()
        run_dir = sess.run_dir
        self.hook_f(delay=150, duration=500, text="金枝槲寄生 x1", only_nth=1)
        res, _ = self.run_engine(route, restore_dir=run_dir)
        self.assertTrue(res["resumed"])
        self.assertEqual(res["run_id"], sess.run_id)
        self.assertEqual(res["status"], "completed", (res["status"], res["error"], res["reason"]))
        self.assertEqual(res["collected"], 2)
        self.assertEqual(res["picked"], ["T1", "T2"])
        self.assertEqual(res["targets"][0]["event_ids"], ["old-evt-1"])
        self.assertEqual(res["targets"][1]["status"], "picked")
        self.assertEqual(self.io.down_counts.get("f"), 1)  # only T2's action
        journal = read_journal(run_dir)
        self.assertTrue(any(e["kind"] == "run_resumed" for e in journal))
        self.assertEqual(len([e for e in journal if e["kind"] == "target_committed"]), 2)
        self.assertEqual(self.io.down_counts.get("w", 0), self.io.up_counts.get("w", 0))

    def test_resume_rejected_leaves_existing_run_untouched(self):
        self.hook_f(delay=100, duration=400, text="金枝槲寄生 x1")
        route = make_route([pickup_target()])
        res, _ = self.run_engine(route)
        self.assertEqual(res["status"], "completed")
        rd = res["evidence_dir"]
        with open(os.path.join(rd, "result.json"), "rb") as f:
            before = f.read()
        # finished run cannot be resumed / overwritten
        res2, _ = self.run_engine(route, restore_dir=rd)
        self.assertEqual(res2["status"], "failed")
        self.assertTrue(str(res2["error"]).startswith("resume_rejected"))
        self.assertIn("not_unfinished", res2["error"])
        with open(os.path.join(rd, "result.json"), "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(self.io.down_counts.get("f"), 1)  # no new F input

        # digest mismatch on an unfinished run is rejected before any new input
        plan = compile_route(route); norm = plan["route"]
        sess = RunSession.create(os.path.join(self.tmp.name, "runs"), norm, plan["digest"],
                                 source_schema=2)
        sess.write_state({"run_id": sess.run_id, "route_id": "test_route",
                          "route_digest": plan["digest"], "status": "running",
                          "confirmed_units": 0, "need": 1, "targets": {}})
        sess.close()
        changed = copy.deepcopy(route)
        changed["targets"][0]["steps"][0]["tol"] = 1.5
        self.io2 = FakeIO()
        self.loc2 = FakeLocator(self.io2)
        res3, _ = self.run_engine(changed, io=self.io2, locator=self.loc2, restore_dir=sess.run_dir)
        self.assertEqual(res3["status"], "failed")
        self.assertIn("digest_mismatch", res3["error"])
        self.assertEqual(self.io2.down_counts, {})
        self.assertEqual(inspect_run(sess.run_dir)["state"]["status"], "running")


if __name__ == "__main__":
    unittest.main(verbosity=2)
