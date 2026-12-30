"""Offline regression for the read-only recognition diagnostic.

Uses only synthetic numpy frames and fake OCR for classification; never
attaches to the real game, never reads user config/data, never sends input.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from sc import recognition_doctor as doctor  # noqa: E402
from sc import screens, w32  # noqa: E402
from sc.game import BASE_H, BASE_W, Game  # noqa: E402
from sc.vision import TemplateBank  # noqa: E402


class FakeOcr:
    def __init__(self, hits=None):
        self.hits = list(hits or [])
        self.calls = []

    def read(self, img, min_score=0.5):
        self.calls.append((tuple(img.shape[:2]), float(min_score)))
        return [(t, s, box) for t, s, box in self.hits if s >= min_score]


def world_frame():
    """Deterministic noise + the real world_hud template pasted at a known point."""
    bank = TemplateBank()
    rng = np.random.default_rng(42)
    frame = rng.integers(0, 256, size=(BASE_H, BASE_W, 3), dtype=np.uint8)
    tpl = bank.get("world_hud")
    x, y = 1200, 600
    frame[y:y + tpl.shape[0], x:x + tpl.shape[1]] = tpl
    hits = [("召唤马匹", 0.98, (1200, 600, 80, 20)),
            ("观察", 0.94, (1250, 650, 60, 20)),
            ("功能轮盘", 0.91, (1300, 690, 80, 20))]
    return frame, bank, hits, (x, y, tpl.shape[1], tpl.shape[0])


def input_guards():
    """Fail loudly if a read-only diagnostic invokes any input/focus function."""
    names = ("set_foreground", "move_mouse", "click", "mouse_down", "mouse_up",
             "drag", "scroll", "key_down", "key_up", "press", "type_text")
    for name in names:
        mock.patch.object(w32, name, side_effect=AssertionError("diagnostic sent input via w32." + name)).start()


def main():
    passed = 0
    bank = TemplateBank()

    inv = doctor.template_inventory(bank)
    pngs = [n for n in os.listdir(bank.dir) if n.lower().endswith(".png")]
    assert inv["total"] == len(pngs) >= 40, inv
    assert inv["loaded"] == inv["total"] and inv["invalid"] == [], inv
    passed += 1
    print("PASS template inventory: %d/%d readable PNGs" % (inv["loaded"], inv["total"]))

    frame, bank, hits, expected_box = world_frame()
    fake = FakeOcr(hits)
    dpi_calls = []

    # The diagnostic must not invoke any w32 input/focus function.  We exercise
    # the real Game.frame(focus=False) read-only path with a synthetic capture.
    input_guards()
    try:
        g = Game()
        with mock.patch.object(w32, "set_dpi_aware", side_effect=lambda: dpi_calls.append(1)) as _dpi, \
                mock.patch.object(w32, "client_rect", return_value=(0, 0, BASE_W, BASE_H)), \
                mock.patch.object(w32, "capture", return_value=frame), \
                mock.patch("sc.actions.get_ocr", return_value=fake):
            report = doctor.diagnose_live(g, bank=bank, ocr=fake, expected="world")
    finally:
        mock.patch.stopall()

    assert report["mode"] == "live" and report["read_only"] is True and report["ok"] is True
    assert dpi_calls == [1], "live diagnosis must enable per-monitor DPI before the Win32 capture"
    assert report["screen"] == "world" and report["match"] is True, report
    assert report["template_inventory"]["invalid"] == []
    wh = next(t for t in report["templates"] if t["name"] == "world_hud")
    assert wh["matched"] is True and wh["score"] >= 0.99, wh
    assert tuple(wh["box"]) == expected_box, (wh["box"], expected_box)
    assert report["ocr"]["candidate_count"] == len(hits)
    assert [c["text"] for c in report["ocr"]["candidates"]] == [h[0] for h in hits]
    assert report["ocr"]["candidates"][0]["score"] == 0.98
    assert fake.calls and fake.calls[0][0] == (BASE_H, BASE_W), fake.calls
    passed += 1
    print("PASS live read-only path: real Game.frame(focus=False), no w32 input/focus, world_hud hit at %s" % (expected_box,))

    # Expected mismatch is evidence, not a diagnostic failure.
    bad = doctor.diagnose_frame(frame, expected="menu", bank=bank, ocr=FakeOcr(hits))
    assert bad["screen"] == "world" and bad["match"] is False and bad["ok"] is True
    txt = doctor.format_report(bad, top=2)
    assert "期望 menu → 不匹配" in txt and "HIT  world_hud" in txt, txt
    assert "只读" in txt and "OCR 候选文字" in txt
    passed += 1
    print("PASS expected-screen mismatch reported without crashing; text format includes hit and mismatch")

    # A saved 1920x1080 game screenshot is normalized to the same 1538x870
    # coordinate system as Game.frame(), so template scores stay comparable.
    big = cv2.resize(frame, (1920, 1080), interpolation=cv2.INTER_CUBIC)
    with mock.patch("sc.actions.get_ocr", return_value=FakeOcr(hits)):
        normal = doctor.diagnose_frame(big, expected="world", bank=bank, ocr=FakeOcr(hits))
    assert normal["image"]["source_width"] == 1920 and normal["image"]["source_height"] == 1080
    assert normal["image"]["width"] == BASE_W and normal["image"]["height"] == BASE_H
    assert normal["image"]["normalized"] is True and normal["screen"] == "world", normal
    assert "源 1920x1080 → 规范 1538x870" in doctor.format_report(normal)
    passed += 1
    print("PASS non-base-resolution screenshot: transparently normalised to 1538x870 before matching")

    # Unknown / no OCR hits stays an evidence report, not an exception.
    rng = np.random.default_rng(7)
    noise = rng.integers(0, 256, size=(BASE_H, BASE_W, 3), dtype=np.uint8)
    with mock.patch("sc.actions.get_ocr", return_value=FakeOcr([])):
        blank = doctor.diagnose_frame(noise, expected="unknown", bank=bank, ocr=FakeOcr([]))
    assert blank["screen"] == "unknown" and blank["match"] is True and blank["ok"] is True, blank
    assert blank["ocr"]["candidate_count"] == 0 and not any(t["matched"] for t in blank["templates"])
    passed += 1
    print("PASS unrecognised frame reports unknown/empty OCR without pretending it is a game error")

    # Image-file mode must work with the game closed and keep a JSON-serialisable report.
    with tempfile.TemporaryDirectory(prefix="csp_doctor_") as td:
        p = os.path.join(td, "synthetic_world.png")
        ok, buf = cv2.imencode(".png", frame)
        assert ok
        buf.tofile(p)
        saved = doctor.diagnose_image(p, bank=bank, ocr=FakeOcr(hits), expected="world")
        assert saved["mode"] == "image" and saved["screen"] == "world" and saved["match"] is True
        json.dumps(saved, ensure_ascii=False)  # must remain strict-serialisable
        passed += 1
        print("PASS saved-PNG mode: no Game.attach/capture needed; JSON-serialisable")

        # CLI handler: JSON + human output, exit codes 0/2, missing file 1.
        import main as csp_main

        def run_cli(expect="world", as_json=True, arg=p):
            buf = io.StringIO()
            args = SimpleNamespace(arg=arg, expect=expect, json=as_json, text_top=3)
            with mock.patch("sc.actions.get_ocr", return_value=FakeOcr(hits)), \
                    contextlib.redirect_stdout(buf):
                rc = csp_main.cmd_diagnose(args)
            return rc, buf.getvalue()

        rc, out = run_cli("world", True)
        parsed = json.loads(out)
        assert rc == 0 and parsed["screen"] == "world" and parsed["match"] is True, (rc, out[:500])
        rc, out = run_cli("menu", True)
        assert rc == 2 and json.loads(out)["match"] is False, (rc, out[:500])
        rc, out = run_cli(None, False)
        assert rc == 0 and "识别结果: world" in out and "HIT  world_hud" in out and "只读" in out, out
        rc, out = run_cli("world", True, os.path.join(td, "absent.png"))
        assert rc == 1 and "识别诊断失败" in out, (rc, out)
        rc, out = run_cli("not-a-state", True)
        assert rc == 1 and "识别诊断失败" in out, (rc, out)
        passed += 1
        print("PASS CLI diagnose: JSON/human outputs, 0=ok, 2=expected mismatch, 1=bad input")

    # Guard against the exact regression class this task is about: no silent use
    # of dangerous helpers from the diagnostic module.
    src = Path(doctor.__file__).read_text(encoding="utf-8")
    for forbidden in (".click(", ".press(", ".move(", ".drag(", "ensure_foreground", "_send_inputs"):
        assert forbidden not in src, forbidden
    passed += 1
    print("PASS static read-only contract: diagnostic module contains no input helper calls")
    print("RECOGNITION_DOCTOR_OK checks=%d" % passed)


if __name__ == "__main__":
    main()
