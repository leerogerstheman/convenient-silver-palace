"""Regression for the real 2026-12-31 '跳过并退出' coffee settlement button."""
from __future__ import annotations

import os
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks.coffee import CoffeeRunner  # noqa: E402


class FakeLive:
    def __init__(self, hits):
        self.hits = hits

    def texts(self):
        return self.hits


def runner(hits):
    r = CoffeeRunner.__new__(CoffeeRunner)
    r.L = FakeLive(hits)
    r._guard_focus = lambda: None
    r.log = lambda *a: None
    r.clicks = []
    r.g = SimpleNamespace(click=lambda x, y, *a, **k: r.clicks.append((x, y)))
    return r


def main():
    hits = [("跳过并退出", .9999, [452, 785, 93, 25]),
            ("重新挑战", .999, [733, 784, 75, 26]),
            ("领取奖励", .999, [1003, 784, 75, 26])]
    r = runner(hits)
    assert r._click_skip_exit() == "跳过并退出"
    assert r.clicks == [(498, 797)], r.clicks
    # Old layout still recognized, exact matches only.
    r = runner([("跳过", .99, [100, 200, 20, 20])])
    assert r._click_skip_exit() == "跳过" and r.clicks == [(110, 210)]
    # Explanatory copy must not click, nor should claim / replay.
    for label in ("跳过并退出可获得奖励", "有营业奖励", "重新挑战", "退出经营"):
        r = runner([(label, .99, [100, 200, 20, 20])])
        assert r._click_skip_exit() == "" and not r.clicks, label
    print("COFFEE_SKIP_EXIT_OFFLINE_OK")


if __name__ == "__main__":
    main()
