"""Offline tests for route presets (no game, no input)."""
from __future__ import annotations

import math
import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sc import routelib, stop as _stop  # noqa: E402
from tasks.gather import map_point_clickable, pan_delta_to_center  # noqa: E402
from tasks.gather_route import RouteRunner, record_route, run_routes  # noqa: E402


def test_site_draft_and_validation():
    d = routelib.draft_route("test_mistletoe", "gather_mistletoe", "桥前区",
                             source="korv.top", radius=120.0)
    assert d["teleport"]["pin_id"] == "TP0202", d["teleport"]
    ids = [t["id"] for t in d["site_targets"]]
    assert "GM0205" in ids and "GM0208" in ids and "GM0211" in ids, ids
    assert d["expected"] == len(d["waypoints"])
    assert d["recorded"] is False and d["verified"] is False
    assert routelib.validate_route(d) == []
    assert d["name"]["en"].endswith("Bridgehead")
    # The route is generated from site data + manual verification, never from
    # straight-line claim alone.
    bad = dict(d, waypoints=[])
    assert routelib.validate_route(bad)
    route = routelib.load_route("mistletoe_bridgehead")
    assert route["schema"] == routelib.SCHEMA
    assert [w["target_id"] for w in route["waypoints"]] == ["GM0205", "GM0208", "GM0211"]
    assert all(w["action"] == "pickup" for w in route["waypoints"])
    assert route["verified"] is True
    assert route["auto_replay_verified"] is False
    assert route["auto_replay_walk_verified"] is True
    assert "跨区传送/走位已回放" in routelib.route_summary(route, "zh")
    assert "拾取待刷新复测" in routelib.route_summary(route, "zh")
    assert "pickup retest pending respawn" in routelib.route_summary(route, "en")
    assert route["teleport"]["pin_id"] == "TP0202"


def test_gucia_source_joins_korv():
    gdir = os.path.join(ROOT, "logs", "gucia")
    if not os.path.isdir(gdir):
        print("SKIP gucia source (local library directory not present)")
        return
    d = routelib.draft_route("test_both", "gather_mistletoe", "桥前区",
                             source="both", radius=120.0, gucia_dir=gdir)
    assert d["source_sites"] == ["gucia", "korv.top"]
    assert "gucia" in {t["source"] for t in d["site_targets"]}
    assert d["teleport"]["pin_id"] == "TP0202"
    ids = [t["id"] for t in d["site_targets"]]
    assert len(ids) == len(set(ids)), "duplicate site ids after merging"
    assert {"GM0205", "GM0208", "GM0211", "GM0207", "GM0209", "GM0210"} <= set(ids)


def test_record_route_from_fake_run():
    d = routelib.draft_route("test_record", "gather_mistletoe", "桥前区",
                             source="korv.top", radius=120.0)
    order = ["GM0205", "GM0208", "GM0211"]
    by = {t["id"]: t for t in d["site_targets"]}
    d["site_targets"] = [by[x] for x in order]
    d["waypoints"] = [{"x": by[x]["pos"][0], "y": by[x]["pos"][1],
                       "action": "pickup", "target_id": x, "tolerance": 4.0} for x in order]
    d["expected"] = 3
    fake = {
        "ok": True, "collected": 3, "picked": order, "attempted": order,
        "elapsed": 12.0, "error": None,
        "waypoints": [{"x": 100.0 + i, "y": 200.0 + i, "action": "pickup",
                       "target_id": tid, "tolerance": 3.0}
                      for i, tid in enumerate(order)],
        "teleport": {"pin_id": "TP0202", "pos": [3304.4, 1823.0]},
    }
    logs = []
    with mock.patch("tasks.gather_route.run_gather", return_value=fake) as m:
        out = record_route(d, log=logs.append, save=False)
    assert m.call_count == 1
    kw = m.call_args.kwargs
    assert kw["target_ids"] == order
    assert kw["region"] == "桥前区"
    assert kw["need"] == 3
    assert out["recorded"] is True and out["verified"] is True
    assert out["waypoints"][0]["x"] == 100.0
    assert out["record_stats"]["collected"] == 3
    assert logs == []  # save=False: no save message, no failure message

    # incomplete recording must not produce a preset when allow_partial=False
    bad = dict(fake, ok=False, collected=1, picked=["GM0205"], waypoints=fake["waypoints"][:1])
    with mock.patch("tasks.gather_route.run_gather", return_value=bad):
        out2 = record_route(d, log=logs.append, save=False)
    assert out2["verified"] is False and out2["recorded"] is True


def test_fake_route_runner_order():
    _stop.clear()

    class FakeRunner(RouteRunner):
        def __init__(self):
            super().__init__(None, log=lambda *a: None)
            self.loc = {"x": 0.0, "y": 0.0}
            self.picks = []

        def _to_world(self, tries=6):
            return True

        def _teleport_pin(self, hint):
            self.loc = {"x": 0.0, "y": 0.0}
            return {"ok": True, "name": hint.get("pin"), "text": ""}

        def _map_position(self, debug_name=None):
            return dict(self.loc)

        def _calibrate_forward(self, p0):
            return {"vel": (1.0, 0.0), "speed": 1.0, "key": "w",
                    "from": (0.0, 0.0), "to": (0.0, 0.0)}

        def _move(self, delta):
            self.loc = {"x": self.loc["x"] + float(delta[0]),
                        "y": self.loc["y"] + float(delta[1])}
            return {"w_sec": 0.0, "a_sec": 0.0, "w_key": "w", "a_key": "a"}

        def _hop(self, plan):
            return None

        def _pickup(self):
            self.picks.append((self.loc["x"], self.loc["y"]))
            return True

    route = {
        "id": "fake", "name": {"zh": "测试", "en": "Test"},
        "teleport": {"pin_id": "TPX", "pos": [0, 0]}, "expected": 2,
        "waypoints": [
            {"x": 10.0, "y": 0.0, "action": "pickup", "target_id": "A", "tolerance": 2.0},
            {"x": 10.0, "y": 5.0, "action": "pickup", "target_id": "B", "tolerance": 2.0},
        ],
    }
    r = FakeRunner()
    out = r.run_route(route)
    assert out["ok"] is True, out
    assert out["collected"] == 2 and out["picked"] == ["A", "B"], out
    assert out["waypoints_reached"] == 2
    assert r.picks == [(10.0, 0.0), (10.0, 5.0)], r.picks
    assert out["start"] == {"x": 0.0, "y": 0.0}

    # Collecting only one pickup stops at the requested need.
    r2 = FakeRunner()
    out2 = r2.run_route(route, need=1)
    assert out2["collected"] == 1 and out2["picked"] == ["A"], out2


def test_recalibrate_each_step():
    """Long routes drift when the camera turns; each step must re-measure W."""
    _stop.clear()

    class RecalRunner(RouteRunner):
        def __init__(self):
            super().__init__(None, log=lambda *a: None, fast=False, recalibrate=True)
            self.loc = {"x": 0.0, "y": 0.0}
            self.cal_calls = 0

        def _to_world(self, tries=6):
            return True

        def _teleport_pin(self, hint):
            self.loc = {"x": 0.0, "y": 0.0}
            return {"ok": True, "name": hint.get("pin"), "text": ""}

        def _map_position(self, debug_name=None):
            return dict(self.loc)

        def _calibrate_forward(self, p0):
            self.cal_calls += 1
            return {"vel": (1.0, 0.0), "speed": 1.0, "key": "w",
                    "from": (self.loc["x"], self.loc["y"]),
                    "to": (self.loc["x"], self.loc["y"])}

        def _move(self, delta):
            self.loc = {"x": self.loc["x"] + float(delta[0]),
                        "y": self.loc["y"] + float(delta[1])}
            return {"w_sec": 0.0, "a_sec": 0.0, "w_key": "w", "a_key": "a"}

        def _hop(self, plan):
            return None

        def _pickup(self):
            return True

    route = {
        "id": "recal", "name": {"zh": "重标定", "en": "recal"},
        "teleport": {"pin_id": "TPX", "pos": [0, 0]}, "expected": 1,
        "waypoints": [{"x": 10.0, "y": 0.0, "action": "pickup",
                       "target_id": "A", "tolerance": 2.0}],
    }
    r = RecalRunner()
    out = r.run_route(route)
    assert out["ok"] is True and out["collected"] == 1, out
    assert r.cal_calls >= 1, r.cal_calls


def test_map_pan_helpers():
    # A pin far to the right/below must yield a bounded drag toward center.
    dx, dy = pan_delta_to_center((2500.0, 1500.0))
    assert dx < 0 and dy < 0
    assert abs(max(abs(dx), abs(dy)) - 460.0) < 1e-6
    # Projected position after applying the drag moves toward (768, 435).
    before = (2500.0, 1500.0)
    after = (before[0] + dx, before[1] + dy)
    assert abs(after[0] - 768) < abs(before[0] - 768)
    assert abs(after[1] - 435) < abs(before[1] - 435)
    assert not map_point_clickable(before)
    assert map_point_clickable((768, 435))
    assert map_point_clickable((30, 80)) and map_point_clickable((1508, 828))
    assert not map_point_clickable((10, 435))
    assert not map_point_clickable((768, 850))


def test_run_routes_dry():
    _stop.clear()
    logs = []
    res = run_routes(route_ids=["mistletoe_bridgehead"], dry=True, log=logs.append)
    assert res["ok"] is True and res["dry"] is True
    assert res["routes"][0]["id"] == "mistletoe_bridgehead"
    assert any("干跑" in s for s in logs)
    assert run_routes(route_ids=["does_not_exist"], dry=True, log=lambda *a: None)["ok"] is False


if __name__ == "__main__":
    test_site_draft_and_validation()
    test_gucia_source_joins_korv()
    test_record_route_from_fake_run()
    test_fake_route_runner_order()
    test_recalibrate_each_step()
    test_map_pan_helpers()
    test_run_routes_dry()
    print("test_routes_offline OK")
