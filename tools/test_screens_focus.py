"""回归：GUI 状态轮询 detect(focus=False) 不得再把游戏窗口拉到前台。"""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sc import screens

calls = []


class FakeBank:
    def find(self, *a, **k):
        return False


class FakeGame:
    bank = FakeBank()

    def frame(self, focus=True):
        calls.append(bool(focus))
        return np.zeros((870, 1538, 3), dtype=np.uint8)


g = FakeGame()
s = screens.detect(g, ocr_fallback=False, focus=False)
assert s == "unknown" and calls == [False], (s, calls)
g2 = FakeGame(); calls.clear()
s2 = screens.detect(g2, ocr_fallback=False)
assert s2 == "unknown" and calls == [True], (s2, calls)
print("SCREEN DETECT FOCUS TESTS OK")
