"""Offline tests for the UI language catalog and English game-OCR aliases."""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from sc import game_lang, i18n  # noqa: E402


def test_catalog_covers_modular_tr_keys():
    """Every literal tr/T key in the touched modules must have an entry."""
    files = ["gui/qt_app.py", "gui/web_bridge.py", "tasks/gather_route.py", "sc/routelib.py",
             "sc/game_lang.py"]
    missing = []
    for rel in files:
        tree = ast.parse(Path(ROOT, rel).read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id in ("T", "tr") and n.args):
                a = n.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    if a.value and a.value not in i18n.ZH_TO_EN:
                        missing.append((rel, n.lineno, a.value))
    assert not missing, missing


def test_resolve_and_tr():
    old_env = os.environ.pop("SP_UI_LANG", None)
    try:
        assert i18n.resolve_language("en") == "en"
        assert i18n.resolve_language("zh") == "zh"
        assert i18n.resolve_language("zh-CN") == "zh"
        with mock.patch.dict(os.environ, {"SP_UI_LANG": "en"}):
            assert i18n.resolve_language("zh") == "en"   # env override wins
        i18n.set_language("en")
        assert i18n.is_en()
        assert i18n.tr("就绪") == "Ready"
        assert i18n.tr("已选 {ns} 个日常步骤、{nr} 条采集路线。", ns=2, nr=1).startswith("Selected: 2")
        assert i18n.tr("不存在的键") == "不存在的键"
        i18n.set_language("zh")
        assert i18n.tr("就绪") == "就绪"
        assert i18n.tr("已选 {ns} 个日常步骤、{nr} 条采集路线。", ns=2, nr=1) == "已选 2 个日常步骤、1 条采集路线。"
    finally:
        i18n.set_language("zh")
        if old_env is not None:
            os.environ["SP_UI_LANG"] = old_env


def test_english_ocr_aliases():
    c = game_lang.canonicalize_text
    assert c("City Events") == "城中大事"
    assert c("Claim All") == "领取全部"
    assert c("Claim") == "领取"
    assert c("Quick Move") == "快速移动"
    assert c("Opening Sign In") == "开幕签到"
    assert c("Bridgehead") == "桥前区"
    assert c("Golden Mistletoe x1") == "金枝槲寄生 x1"
    assert c("Short-Lived Electro Core") == "短效电激核心"
    assert c("Summon Mount") == "召唤马匹"
    # Chinese passes through unchanged.
    assert c("城中大事 | 领取") == "城中大事 | 领取"
    # No substring replacement inside unrelated English words.
    assert c("Goods") == "Goods"
    assert c("Today") == "Today"


def test_has_pickup_toast_english():
    from tasks.gather import has_pickup_toast
    assert has_pickup_toast("Golden Mistletoe x1")
    assert has_pickup_toast("Reclaimable White Sand x2")
    assert not has_pickup_toast("Claim All")
    assert has_pickup_toast("金枝栅寄生 x1")  # existing OCR-tolerant fallback


def test_actions_english_text_is_clickable():
    from sc.actions import Actions

    class FakeOcr:
        def read(self, img, min_score=0.5):
            return [("Claim All", 0.98, (100, 100, 120, 30)),
                    ("Bridgehead", 0.96, (40, 20, 80, 20))]

    class FakeGame:
        pass

    a = Actions(FakeGame(), verbose=False)
    a.ocr = FakeOcr()
    hits = a.find_text("领取全部", frame=np.zeros((4, 4, 3), dtype=np.uint8))
    assert hits and hits[0].text == "领取全部", hits
    hits2 = a.find_text("桥前区", frame=np.zeros((4, 4, 3), dtype=np.uint8))
    assert hits2 and hits2[0].text == "桥前区", hits2


def test_screen_detection_english_fallback():
    from sc import screens

    class Bank:
        def find(self, *a, **kw):
            return None

    class FakeG:
        bank = Bank()

    f = np.zeros((16, 16, 3), dtype=np.uint8)
    with mock.patch.object(screens, "_ocr_text", return_value="Summon Mount | Observe"):
        assert screens.detect(FakeG(), frame=f, ocr_fallback=True, focus=False) == "world"
    with mock.patch.object(screens, "_ocr_text", return_value="Exploration 10% | Mogo Street"):
        assert screens.detect(FakeG(), frame=f, ocr_fallback=True, focus=False) == "map"
    with mock.patch.object(screens, "_ocr_text", return_value="nothing here"):
        assert screens.detect(FakeG(), frame=f, ocr_fallback=True, focus=False) == "unknown"


def test_live_text_canonicalizes():
    from sc.live import Live

    class FakeOcr:
        def read(self, img, min_score=0.5):
            return [("Sign In", 0.9, (0, 0, 1, 1)), ("Bridgehead", 0.9, (0, 0, 1, 1))]

    class FakeG:
        def focus(self):
            return True

        def attach(self, *a, **k):
            return self

    L = Live(game=FakeG())
    L._ocr = FakeOcr()
    assert L.texts(img=np.zeros((2, 2, 3), dtype=np.uint8))[0][0] == "签到"
    assert L.text(img=np.zeros((2, 2, 3), dtype=np.uint8)) == "签到 | 桥前区"


def test_live_refuses_hidden_game():
    from sc.live import Live

    class Hidden:
        def focus(self):
            return True

        def is_visible(self):
            return False

        def attach(self, *a, **k):
            return self

    try:
        Live(game=Hidden())
    except RuntimeError as e:
        assert "拒绝发送输入" in str(e)
    else:
        raise AssertionError("Live should refuse a covered/hidden game window")


if __name__ == "__main__":
    test_catalog_covers_modular_tr_keys()
    test_resolve_and_tr()
    test_english_ocr_aliases()
    test_has_pickup_toast_english()
    test_actions_english_text_is_clickable()
    test_screen_detection_english_fallback()
    test_live_text_canonicalizes()
    test_live_refuses_hidden_game()
    print("test_i18n_offline OK")
