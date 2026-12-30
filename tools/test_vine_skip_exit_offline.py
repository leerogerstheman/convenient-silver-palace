"""Offline regression: successful Scarlet result with only 跳过/领取奖励 exits via 跳过."""
from __future__ import annotations

import os
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["CSP_NO_TASK_LOG"] = "1"

from tasks.vine import VineAuto  # noqa: E402


class FakeLive:
    def __init__(self):
        self.state = "result"
        self.clicks = []

    def text(self):
        return {
            "result": "1/300+ | 竞秘成功 | 获得道具 | 1/15 | 有竞秘奖励需要耗费空闲行程领取，可能获得 | 5000 | 消耗： | 跳过 | 领取奖励",
            "world": "抓取 | 观察 | 召唤马匹 | 跳跃 | 冲刺 | 功能轮盘",
        }[self.state]

    def frame(self):
        return None

    def click(self, x, y, *a, **k):
        self.clicks.append((x, y))
        # Real frame showed the top-right activity close at (1470,45).
        if (x, y) == (1470, 45):
            self.state = "world"


def main():
    L = FakeLive()
    v = SimpleNamespace(L=L, log=lambda *a: None)
    v.is_world = lambda t: VineAuto.is_world(t)

    def click_exact(frame, words):
        assert L.state == "result" and frame is None
        assert words == ("跳过",), words
        assert L.text().count("跳过") == 1 and "领取奖励" in L.text()
        # Clicking skip leaves result for lobby; simplify to the activity
        # page which then closes through the observed top-right control.
        L.state = "world"
        L.clicks.append(("skip", words[0]))
        return words[0]

    v._click_exact = click_exact
    assert VineAuto.exit_activity(v) is True
    assert L.clicks == [("skip", "跳过")], L.clicks
    print("VINE_SKIP_EXIT_OFFLINE_OK")


if __name__ == "__main__":
    main()
