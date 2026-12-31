# -*- coding: utf-8 -*-
"""Offline tests for the native picture-backdrop pure gate and state machine.

Run: python -X utf8 tools/test_native_backdrop_core_offline.py
No real config, picture, game process or network is touched; Pillow/Qt run
offscreen and all files live in per-test TemporaryDirectory instances.
"""
from __future__ import annotations

import io
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import zlib
from types import SimpleNamespace
from unittest import mock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PIL import Image  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from sc import config, i18n  # noqa: E402
from sc import ui_backdrop as ub  # noqa: E402
from gui.native_backdrop import NativeBackdropService, target_rect  # noqa: E402


def _pump(seconds: float = 0.03) -> None:
    end = time.time() + seconds
    while time.time() < end:
        _APP.processEvents()
        time.sleep(0.004)


def _wait_until(predicate, timeout: float = 8.0, msg: str = "condition") -> None:
    end = time.time() + timeout
    while time.time() < end:
        _APP.processEvents()
        if predicate():
            return
        time.sleep(0.005)
    _APP.processEvents()
    if predicate():
        return
    raise AssertionError("timed out waiting for " + msg)


def _wait_idle(svc, timeout: float = 8.0) -> None:
    _wait_until(lambda: not svc.is_loading(), timeout, "native decode")
    _APP.processEvents()
    _pump(0.01)


def _png_header_only(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IEND", b""))


def _make_image(path: Path, fmt: str = "PNG", size=(96, 64), mode="RGB", color=(22, 120, 170)) -> Path:
    img = Image.new(mode, size, color)
    kwargs = {}
    if fmt == "JPEG":
        kwargs.update(quality=92)
    if fmt == "WEBP":
        kwargs.update(quality=92, method=4)
    img.save(path, format=fmt, **kwargs)
    img.close()
    return path


class _Case(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.addCleanup(i18n.set_language, "zh")
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_native_backdrop_core_")
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self._old_path = config.PATH
        config.PATH = str(self.dir / "config.json")
        self.addCleanup(setattr, config, "PATH", self._old_path)

    def _clean_cfg(self, updates=None) -> dict:
        if os.path.exists(config.PATH):
            os.remove(config.PATH)
        cfg = config.load()
        if updates:
            cfg["ui"].update(updates)
        config.save(cfg)
        return config.load()

    def _host(self, cfg):
        logs = []
        host = SimpleNamespace(cfg=cfg, logs=logs)
        host.log = lambda m, l="info": logs.append((l, m))
        return host

    def _service(self, cfg, **kw):
        host = self._host(cfg)
        svc = NativeBackdropService(host, config_module=config, **kw)
        self.addCleanup(svc.shutdown)
        return svc, host

    @staticmethod
    def _draft(path, **over):
        d = dict(ub.BACKDROP_DEFAULTS)
        d["background_image"] = str(path) if path else ""
        d.update(over)
        return d


class SharedGateRasterTests(_Case):
    """sc.ui_backdrop.prepare_raster uses the same gate as the Web data URL."""

    def test_rgba_raster_is_exact_and_keeps_alpha(self):
        p = self.dir / "alpha.png"
        img = Image.new("RGBA", (3, 2))
        px = img.load()
        px[0, 0] = (255, 0, 0, 255)
        px[1, 0] = (0, 255, 0, 128)
        px[2, 0] = (0, 0, 255, 0)
        img.putpixel((0, 1), (10, 20, 30, 77))
        img.save(p, format="PNG")
        img.close()
        r = ub.prepare_raster(str(p))
        self.assertEqual((r.width, r.height, r.source_width, r.source_height), (3, 2, 3, 2))
        self.assertEqual(r.source_format, "PNG")
        self.assertEqual(r.filename, "alpha.png")
        self.assertEqual(len(r.rgba), 3 * 2 * 4)
        self.assertEqual(tuple(r.rgba[0:4]), (255, 0, 0, 255))
        self.assertEqual(tuple(r.rgba[4:8]), (0, 255, 0, 128))
        self.assertEqual(tuple(r.rgba[8:12]), (0, 0, 255, 0))
        self.assertEqual(tuple(r.rgba[12:16]), (10, 20, 30, 77))
        # The Web data-URL path still returns the same dimensions/mode.
        web = ub.prepare_image(str(p))
        self.assertEqual((web.width, web.height), (3, 2))
        self.assertTrue(web.data_url.startswith("data:image/"))

    def test_all_five_extensions_decode_to_rgba(self):
        for ext, fmt in (("png", "PNG"), ("jpg", "JPEG"), ("jpeg", "JPEG"),
                         ("webp", "WEBP"), ("bmp", "BMP")):
            with self.subTest(ext=ext):
                p = _make_image(self.dir / ("pic." + ext), fmt, (40, 24), "RGB", (40, 90, 190))
                r = ub.prepare_raster(str(p))
                self.assertEqual((r.width, r.height), (40, 24))
                self.assertEqual(len(r.rgba), 40 * 24 * 4)
                self.assertEqual(r.source_format, fmt)

    def test_exif_orientation_applied_and_orientation_removed(self):
        p = self.dir / "phone.jpg"
        img = Image.new("RGB", (40, 24), (200, 50, 30))
        exif = Image.Exif()
        exif[0x0112] = 6  # rotate 90 CW on display
        img.save(p, format="JPEG", quality=90, exif=exif)
        img.close()
        r = ub.prepare_raster(str(p))
        self.assertEqual((r.width, r.height), (24, 40))
        self.assertEqual((r.source_width, r.source_height), (24, 40))

    def test_large_raster_is_downscaled_never_upscaled(self):
        big = _make_image(self.dir / "wide.png", "PNG", (1000, 500), "RGB", (170, 110, 60))
        r = ub.prepare_raster(str(big), max_edge=320)
        self.assertEqual((r.width, r.height), (320, 160))
        self.assertEqual((r.source_width, r.source_height), (1000, 500))
        self.assertEqual(len(r.rgba), 320 * 160 * 4)
        small = _make_image(self.dir / "small.png", "PNG", (90, 50), "RGB", (1, 2, 3))
        r2 = ub.prepare_raster(str(small), max_edge=320)
        self.assertEqual((r2.width, r2.height), (90, 50))

    def test_24mp_phone_photo_is_bounded_to_native_edge(self):
        # 4800x3000 = 14.4 MP (valid under the shared 24 MP cap); output longest
        # edge is capped at 4096 and source dimensions remain truthful.
        p = _make_image(self.dir / "large.jpg", "JPEG", (4800, 3000), "RGB", (80, 140, 200))
        r = ub.prepare_raster(str(p))
        self.assertEqual(max(r.width, r.height), ub.NATIVE_MAX_EDGE)
        self.assertEqual((r.width, r.height), (4096, 2560))
        self.assertEqual((r.source_width, r.source_height), (4800, 3000))
        self.assertEqual(len(r.rgba), 4096 * 2560 * 4)

    def test_rejections_match_web_gate_and_never_leak_path(self):
        good_png = _make_image(self.dir / "ok.png", "PNG", (12, 12))
        cases = []
        cases.append((str(self.dir / "absent.png"), "not_found"))
        cases.append(("https://example.com/x.png", "not_local"))
        cases.append(("file:///C:/Windows/x.png", "not_local"))
        cases.append((r"\\server\share\x.png", "not_local"))
        cases.append((str(self.dir), "not_file"))
        svg = self.dir / "x.svg"; svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
        cases.append((str(svg), "unsupported_format"))
        gif = _make_image(self.dir / "anim.gif", "GIF", (12, 12))
        cases.append((str(gif), "unsupported_format"))
        wrong = self.dir / "actually_png.jpg"; wrong.write_bytes(good_png.read_bytes())
        cases.append((str(wrong), "format_mismatch"))
        corrupt = self.dir / "corrupt.png"; corrupt.write_bytes(b"\x89PNG\r\n\x1a\n" + b"broken")
        cases.append((str(corrupt), "decode_failed"))
        cases.append(("relative.png", "invalid_path"))
        for path, code in cases:
            with self.subTest(code=code, path=path):
                with self.assertRaises(ub.BackdropError) as cm:
                    ub.prepare_raster(path)
                self.assertEqual(cm.exception.code, code)
                self.assertNotIn("csp_native_backdrop_core_", str(cm.exception))
                self.assertNotIn(self.tmp.name, str(cm.exception))
                self.assertNotIn(self.tmp.name, cm.exception.localized("zh"))
                self.assertNotIn(self.tmp.name, cm.exception.localized("en"))

    def test_size_pixel_and_missing_pillow_fail_safely(self):
        big = self.dir / "huge.png"
        with open(big, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n")
            fh.seek(ub.MAX_FILE_BYTES + 1)
            fh.write(b"x")
        with self.assertRaises(ub.BackdropError) as cm:
            ub.prepare_raster(str(big))
        self.assertEqual(cm.exception.code, "too_large")
        for name, w, h in (("many.png", 5000, 5000), ("skinny.png", 10001, 10)):
            p = self.dir / name
            p.write_bytes(_png_header_only(w, h))
            with self.subTest(name=name):
                with self.assertRaises(ub.BackdropError) as cm:
                    ub.prepare_raster(str(p))
                self.assertEqual(cm.exception.code, "too_many_pixels")
        img = _make_image(self.dir / "valid.png", "PNG", (20, 20))
        with mock.patch.object(ub, "Image", None):
            with self.assertRaises(ub.BackdropError) as cm:
                ub.prepare_raster(str(img))
            self.assertEqual(cm.exception.code, "internal_error")
            self.assertNotIn(self.tmp.name, cm.exception.localized("zh"))

    def test_source_key_tracks_mtime_and_size(self):
        p = _make_image(self.dir / "key.png", "PNG", (20, 20))
        k1 = ub.source_key(str(p))
        self.assertEqual(len(k1), 3)
        self.assertEqual(os.path.normcase(os.path.realpath(str(p))), k1[0])
        self.assertEqual(k1[2], p.stat().st_size)
        _make_image(p, "PNG", (24, 20))
        k2 = ub.source_key(str(p))
        self.assertNotEqual(k1, k2)
        with self.assertRaises(ub.BackdropError) as cm:
            ub.source_key(str(self.dir / "gone.png"))
        self.assertEqual(cm.exception.code, "not_found")


class GeometryTests(unittest.TestCase):
    def _near(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for a, e in zip(actual, expected):
            self.assertAlmostEqual(a, e, places=7, msg="%r != %r" % (actual, expected))

    def test_cover_math_and_horizontal_anchors(self):
        # 1600x900 into 800x600: scale=max(.5, .6666667)=2/3 => 1066.667x600.
        self._near(target_rect(1600, 900, 800, 600, fit="cover", position="center"),
                   (-133.33333333333334, 0.0, 1066.6666666666667, 600.0))
        self._near(target_rect(1600, 900, 800, 600, fit="cover", position="left"),
                   (0.0, 0.0, 1066.6666666666667, 600.0))
        self._near(target_rect(1600, 900, 800, 600, fit="cover", position="right"),
                   (-266.6666666666667, 0.0, 1066.6666666666667, 600.0))
        for pos in ("center", "top", "bottom", "left", "right"):
            x, y, w, h = target_rect(1600, 900, 800, 600, fit="cover", position=pos)
            self.assertAlmostEqual(w, 1066.6666666666667)
            self.assertAlmostEqual(h, 600.0)
            self.assertGreaterEqual(x, -266.6666666666667 - 1e-6)
            self.assertLessEqual(x, 0.0)
            self.assertEqual(y, 0.0)

    def test_contain_math_and_anchors_for_tall_source(self):
        # 900x1600 into 800x600: scale=min(.8889, .375)=.375 => 337.5x600,
        # horizontal spare 462.5.
        self._near(target_rect(900, 1600, 800, 600, fit="contain", position="center"),
                   (231.25, 0.0, 337.5, 600.0))
        self._near(target_rect(900, 1600, 800, 600, fit="contain", position="left"),
                   (0.0, 0.0, 337.5, 600.0))
        self._near(target_rect(900, 1600, 800, 600, fit="contain", position="right"),
                   (462.5, 0.0, 337.5, 600.0))
        for pos in ("top", "bottom"):
            self._near(target_rect(900, 1600, 800, 600, fit="contain", position=pos),
                       (231.25, 0.0, 337.5, 600.0))

    def test_contain_vertical_anchors_for_wide_source(self):
        # 1600x400 into 800x600: scale=min(.5, 1.5)=.5 => 800x200, spare 400.
        self._near(target_rect(1600, 400, 800, 600, fit="contain", position="center"),
                   (0.0, 200.0, 800.0, 200.0))
        self._near(target_rect(1600, 400, 800, 600, fit="contain", position="top"),
                   (0.0, 0.0, 800.0, 200.0))
        self._near(target_rect(1600, 400, 800, 600, fit="contain", position="bottom"),
                   (0.0, 400.0, 800.0, 200.0))
        for pos in ("left", "right"):
            self._near(target_rect(1600, 400, 800, 600, fit="contain", position=pos),
                       (0.0, 200.0, 800.0, 200.0))

    def test_cover_vertical_overflow_anchors(self):
        # 400x1600 portrait into 800x600: scale=max(2, .375)=2 => 800x3200,
        # vertical overflow 2600; x has no overflow.
        self._near(target_rect(400, 1600, 800, 600, fit="cover", position="top"),
                   (0.0, 0.0, 800.0, 3200.0))
        self._near(target_rect(400, 1600, 800, 600, fit="cover", position="bottom"),
                   (0.0, -2600.0, 800.0, 3200.0))
        self._near(target_rect(400, 1600, 800, 600, fit="cover", position="center"),
                   (0.0, -1300.0, 800.0, 3200.0))
        for pos in ("left", "right"):
            self._near(target_rect(400, 1600, 800, 600, fit="cover", position=pos),
                       (0.0, -1300.0, 800.0, 3200.0))

    def test_invalid_or_empty_dimensions_and_options_are_safe(self):
        self.assertEqual(target_rect(0, 100, 800, 600), (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(target_rect(100, 100, -1, 600), (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(target_rect("bad", 1, 1, 1), (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(target_rect(100, 50, 100, 100, fit="stretch", position="north"),
                         target_rect(100, 50, 100, 100, fit="cover", position="center"))


class ServiceStateTests(_Case):
    def test_default_is_inactive_no_decode_no_disk_write(self):
        cfg = self._clean_cfg()
        disk_before = Path(config.PATH).read_bytes()
        svc, host = self._service(cfg)
        _pump(0.05)
        self.assertFalse(svc.is_active())
        self.assertFalse(svc.is_loading())
        self.assertEqual(svc.mode(), "saved")
        rt = svc.visible_runtime().as_public()
        self.assertEqual((rt["active"], rt["status"], rt["error"]), (False, "inactive", None))
        self.assertEqual(svc.cache_info()["entries"], 0)
        self.assertEqual(host.logs, [])
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)

    def test_preview_valid_png_is_live_only_and_not_persisted(self):
        cfg = self._clean_cfg()
        disk_before = Path(config.PATH).read_bytes()
        p = self.dir / "red.png"
        _make_image(p, "PNG", (320, 200), "RGB", (200, 30, 40))
        svc, host = self._service(cfg)
        self.assertIsNone(svc.preview(self._draft(p)))
        _wait_idle(svc)
        rt = svc.visible_runtime()
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "preview")
        self.assertIsNone(svc.last_error())
        self.assertEqual((rt.filename, rt.width, rt.height), ("red.png", 320, 200))
        img = svc.visible_image()
        self.assertIsNotNone(img)
        self.assertEqual((img.width(), img.height()), (320, 200))
        self.assertEqual(img.pixelColor(10, 10).getRgb(), (200, 30, 40, 255))
        # Draft never changes cfg, disk file or emits a save audit line.
        self.assertEqual(cfg["ui"]["background_image"], "")
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        self.assertEqual(host.logs, [])
        self.assertEqual(svc.saved_runtime().active, False)
        self.assertTrue(rt.as_public()["active"])
        self.assertNotIn(str(p), json.dumps(rt.as_public(), ensure_ascii=False))
        self.assertEqual(svc.cache_info()["entries"], 1)

    def test_compositing_changes_reuse_decoded_asset(self):
        cfg = self._clean_cfg()
        p = _make_image(self.dir / "green.png", "PNG", (300, 180), "RGB", (20, 180, 80))
        svc, _host = self._service(cfg)
        svc.preview(self._draft(p))
        _wait_idle(svc)
        first = svc.visible_image()
        info = svc.cache_info()
        for over in ({"background_opacity": 0.4}, {"panel_opacity": 0.65}, {"scrim_opacity": 0.8},
                     {"background_fit": "contain", "background_position": "bottom"}):
            with self.subTest(over=over):
                self.assertIsNone(svc.preview(self._draft(p, **over)))
                self.assertFalse(svc.is_loading())
                self.assertIs(svc.visible_image(), first)
                for key, value in over.items():
                    self.assertEqual(svc.visible_settings()[key], value)
        after = svc.cache_info()
        self.assertEqual(after["entries"], info["entries"])
        self.assertEqual(after["misses"], info["misses"])
        self.assertEqual(svc.mode(), "preview")

    def test_invalid_previews_keep_last_valid_picture_and_safe_message(self):
        cfg = self._clean_cfg()
        good = _make_image(self.dir / "good.png", "PNG", (300, 180), "RGB", (120, 80, 200))
        svc, _host = self._service(cfg)
        svc.preview(self._draft(good, background_fit="contain", background_position="top", background_opacity=0.7))
        _wait_idle(svc)
        valid = svc.visible_runtime()
        self.assertTrue(valid.active)
        bad_cases = []
        bad_cases.append((self._draft(self.dir / "missing.png"), "not_found"))
        svg = self.dir / "x.svg"; svg.write_text("<svg/>", encoding="utf-8")
        bad_cases.append((self._draft(svg), "unsupported_format"))
        wrong = self.dir / "fake.png"; _make_image(wrong, "JPEG", (20, 20));
        bad_cases.append((self._draft(wrong), "format_mismatch"))
        trunc = self.dir / "trunc.png"; trunc.write_bytes(b"\x89PNG\r\n\x1a\n" + b"broken")
        bad_cases.append((self._draft(trunc), "decode_failed"))
        for draft, code in bad_cases:
            with self.subTest(code=code):
                err = svc.preview(draft)
                _pump(0.03)
                self.assertTrue(svc.is_active())
                self.assertIs(svc.visible_runtime(), valid)
                self.assertEqual(svc.visible_image().width(), 300)
                self.assertEqual(svc.visible_settings()["background_fit"], "contain")
                last = svc.last_error()
                self.assertIsNotNone(last)
                self.assertEqual(last["code"], code)
                self.assertEqual(last["field"], "background_image")
                self.assertIn(last["filename"], ("missing.png", "x.svg", "fake.png", "trunc.png"))
                self.assertNotIn(self.tmp.name, last["message"])
                self.assertNotIn(self.tmp.name, last["filename"])
        # Strict validation rejects malformed patch and keeps old picture too.
        err = svc.preview({"background_opacity": 7, "unknown": 1})
        _pump(0.02)
        self.assertEqual(err["code"], "invalid_argument")
        self.assertTrue(svc.is_active())
        # A later valid preview clears the error and applies new compositing.
        bad_cases = None
        self.assertIsNone(svc.preview(self._draft(good, background_position="right")))
        _pump(0.03)
        self.assertIsNone(svc.last_error())
        self.assertEqual(svc.visible_settings()["background_position"], "right")
        # Empty draft previews the default theme but persists nothing.
        before = Path(config.PATH).read_bytes()
        svc.preview(self._draft(""))
        self.assertFalse(svc.is_active())
        self.assertEqual(svc.mode(), "preview")
        self.assertIsNone(svc.last_error())
        self.assertEqual(Path(config.PATH).read_bytes(), before)
        self.assertEqual(svc.saved_runtime().active, False)

    def test_missing_pillow_is_safe_preview_error_and_keeps_previous(self):
        cfg = self._clean_cfg()
        a = _make_image(self.dir / "a.png", "PNG", (100, 80), "RGB", (50, 60, 70))
        b = _make_image(self.dir / "b.png", "PNG", (100, 80), "RGB", (90, 100, 110))
        svc, _host = self._service(cfg)
        svc.preview(self._draft(a)); _wait_idle(svc)
        good_runtime = svc.visible_runtime()
        with mock.patch.object(ub, "Image", None):
            self.assertIsNone(svc.preview(self._draft(b)))
            _wait_idle(svc)
        self.assertTrue(svc.is_active())
        self.assertIs(svc.visible_runtime(), good_runtime)
        last = svc.last_error()
        self.assertEqual(last["code"], "internal_error")
        self.assertNotIn(self.tmp.name, last["message"])
        # English error is localized too and still path-free.
        i18n.set_language("en")
        with mock.patch.object(ub, "Image", None):
            svc.preview(self._draft(b)); _wait_idle(svc)
        self.assertIn("internal error", svc.last_error()["message"].lower())
        self.assertNotIn(self.tmp.name, svc.last_error()["message"])

    def test_stale_async_result_is_ignored_generation(self):
        cfg = self._clean_cfg()
        a = _make_image(self.dir / "slow_a.png", "PNG", (200, 120), "RGB", (200, 10, 10))
        b = _make_image(self.dir / "fast_b.png", "PNG", (200, 120), "RGB", (10, 10, 200))
        orig = ub.prepare_raster
        started = threading.Event()

        def delaying(path, **kw):
            if os.path.basename(path) == "slow_a.png":
                started.set()
                time.sleep(0.30)
            return orig(path, **kw)

        svc, _host = self._service(cfg)
        with mock.patch.object(ub, "prepare_raster", side_effect=delaying):
            self.assertIsNone(svc.preview(self._draft(a, background_opacity=0.5)))
            self.assertTrue(started.wait(2.0))
            self.assertIsNone(svc.preview(self._draft(b, background_opacity=0.6)))
            _wait_idle(svc, timeout=8.0)
        _pump(0.05)
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.visible_runtime().filename, "fast_b.png")
        self.assertEqual(svc.visible_settings()["background_opacity"], 0.6)
        self.assertEqual(svc.visible_image().pixelColor(5, 5).getRgb(), (10, 10, 200, 255))
        self.assertEqual(svc.mode(), "preview")
        self.assertIsNone(svc.last_error())
        self.assertEqual(svc.cache_info()["entries"], 1)

    def test_cache_hits_file_change_and_missing_preserve_previous(self):
        cfg = self._clean_cfg()
        a = _make_image(self.dir / "a.png", "PNG", (96, 64), "RGB", (220, 30, 30))
        b = _make_image(self.dir / "b.png", "PNG", (96, 64), "RGB", (30, 30, 220))
        svc, _host = self._service(cfg)
        svc.preview(self._draft(a)); _wait_idle(svc)
        self.assertEqual(svc.visible_image().width(), 96)
        info1 = svc.cache_info(); self.assertEqual((info1["entries"], info1["misses"], info1["hits"]), (1, 1, 0))
        # Same identity while another file is previewed -> cache hit, no decode.
        svc.preview(self._draft(b)); _wait_idle(svc)
        svc.preview(self._draft(a))
        self.assertFalse(svc.is_loading())
        self.assertEqual(svc.visible_runtime().filename, "a.png")
        self.assertEqual(svc.visible_image().pixelColor(2, 2).getRgb(), (220, 30, 30, 255))
        info2 = svc.cache_info(); self.assertEqual((info2["entries"], info2["misses"], info2["hits"]), (2, 2, 1))
        # Rewrite A with a different identity: old cache entry must not mask it.
        _make_image(a, "PNG", (128, 72), "RGB", (20, 210, 40))
        svc.preview(self._draft(a)); _wait_idle(svc)
        self.assertEqual((svc.visible_image().width(), svc.visible_image().height()), (128, 72))
        self.assertEqual(svc.visible_image().pixelColor(2, 2).getRgb(), (20, 210, 40, 255))
        info3 = svc.cache_info(); self.assertEqual(info3["misses"], 3)
        # Delete A: preview errors and keeps last valid picture visible.
        last_valid = svc.visible_runtime()
        a.unlink()
        err = svc.preview(self._draft(a, background_opacity=0.3))
        _pump(0.03)
        self.assertEqual(err["code"], "not_found")
        self.assertIs(svc.visible_runtime(), last_valid)
        self.assertEqual(svc.visible_settings()["background_opacity"], 0.9)  # old valid settings kept
        self.assertEqual(svc.visible_image().width(), 128)
        self.assertEqual(svc.cache_info()["entries"], 3)

    def test_cache_is_lru_bounded_by_entries_and_bytes(self):
        cfg = self._clean_cfg()
        paths = []
        for i, color in enumerate(((220, 40, 40), (40, 220, 40), (40, 40, 220), (220, 220, 40))):
            p = _make_image(self.dir / ("lru%d.png" % i), "PNG", (100 + i * 10, 80), "RGB", color)
            paths.append(p)
        svc, _host = self._service(cfg, cache_max_entries=2, cache_max_bytes=10_000_000)
        for p in paths:
            svc.preview(self._draft(p)); _wait_idle(svc)
        info = svc.cache_info()
        self.assertEqual(info["entries"], 2)
        self.assertLessEqual(info["bytes"], info["max_bytes"])
        self.assertGreaterEqual(info["evictions"], 2)
        # LRU of size 2: last two (lru2,lru3) resident; lru0 was evicted.
        before_misses = info["misses"]
        # Last visible is paths[3]; request paths[2] (resident, not visible) -> hit.
        svc.preview(self._draft(paths[2])); self.assertFalse(svc.is_loading())
        self.assertEqual(svc.cache_info()["hits"], 1)
        svc.preview(self._draft(paths[3])); self.assertFalse(svc.is_loading())
        self.assertEqual(svc.cache_info()["hits"], 2)
        svc.preview(self._draft(paths[0])); self.assertTrue(svc.is_loading()); _wait_idle(svc)
        self.assertEqual(svc.cache_info()["misses"], before_misses + 1)
        self.assertEqual(svc.cache_info()["entries"], 2)
        # One oversized image is still servable for the current request but not
        # retained when it alone exceeds the byte budget.
        svc2, _h2 = self._service(self._clean_cfg(), cache_max_entries=2, cache_max_bytes=1024)
        svc2.preview(self._draft(paths[0])); _wait_idle(svc2)
        self.assertTrue(svc2.is_active())
        self.assertEqual(svc2.cache_info()["entries"], 0)
        self.assertGreater(svc2.cache_info()["evictions"], 0)

    def test_saved_startup_normalizes_but_never_rewrites_disk(self):
        raw = {
            "ui": {"background_image": "", "background_opacity": 7, "panel_opacity": "bad",
                   "scrim_opacity": -1, "background_fit": "stretch", "background_position": "north",
                   "theme": "dark", "preview_ms": 999, "custom_future_key": {"keep": True}},
            "custom_root": [1, 2, 3],
            "daily": {"mail": False},
        }
        Path(config.PATH).write_text(json.dumps(raw), encoding="utf-8")
        before = Path(config.PATH).read_bytes()
        cfg = config.load()
        svc, _host = self._service(cfg)
        _pump(0.05)
        s = svc.visible_settings()
        self.assertEqual(s["background_opacity"], 1.0)
        self.assertEqual(s["panel_opacity"], 0.9)
        self.assertEqual(s["scrim_opacity"], 0.0)
        self.assertEqual((s["background_fit"], s["background_position"]), ("cover", "center"))
        self.assertEqual(cfg["ui"]["preview_ms"], 999)
        self.assertEqual(Path(config.PATH).read_bytes(), before)

    def test_saved_picture_loads_at_startup_and_missing_falls_back_keeps_path(self):
        a = _make_image(self.dir / "saved.png", "PNG", (240, 150), "RGB", (160, 90, 30))
        cfg = self._clean_cfg({"background_image": str(a), "background_opacity": 0.7,
                               "panel_opacity": 0.8, "scrim_opacity": 0.3,
                               "background_fit": "contain", "background_position": "right"})
        svc, host = self._service(cfg)
        self.assertTrue(svc.is_loading())
        self.assertFalse(svc.is_active())
        _wait_idle(svc)
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(svc.visible_settings()["background_position"], "right")
        self.assertEqual((svc.visible_runtime().width, svc.visible_runtime().height), (240, 150))
        self.assertEqual(host.logs, [])

        missing = str(self.dir / "moved_or_deleted.png")
        raw = {"ui": {"background_image": missing, "panel_opacity": 0.66, "background_position": "top"}}
        Path(config.PATH).write_text(json.dumps(raw), encoding="utf-8")
        before = Path(config.PATH).read_bytes()
        cfg2 = config.load()
        svc2, host2 = self._service(cfg2)
        _pump(0.06)
        self.assertFalse(svc2.is_active())
        self.assertFalse(svc2.is_loading())
        self.assertEqual(svc2.visible_runtime().status, "error")
        self.assertEqual(svc2.last_error()["code"], "not_found")
        self.assertEqual(svc2.last_error()["filename"], "moved_or_deleted.png")
        self.assertEqual(svc2.settings()["background_image"], missing)
        self.assertEqual(cfg2["ui"]["background_image"], missing)
        self.assertEqual(Path(config.PATH).read_bytes(), before)
        self.assertEqual(host2.logs, [])

    def test_save_success_persists_only_six_keys_logs_neutral_and_broadcasts(self):
        a = _make_image(self.dir / "save_a.png", "PNG", (300, 180), "RGB", (80, 170, 90))
        cfg = self._clean_cfg({"preview_ms": 777, "custom_ui": "keep-me"})
        cfg["custom_root"] = {"keep": [1, 2]}
        config.save(cfg)
        cfg = config.load()
        disk_before = Path(config.PATH).read_bytes()
        host = self._host(cfg)
        calls = []
        host._csp_backdrop_service = SimpleNamespace(broadcast=lambda: calls.append("broadcast"))
        svc = NativeBackdropService(host, config_module=config)
        self.addCleanup(svc.shutdown)
        results = []
        svc.save_finished.connect(results.append)
        draft = self._draft(a, background_opacity=0.75, panel_opacity=0.6,
                            scrim_opacity=0.3, background_fit="contain", background_position="bottom")
        # Direct save without preview exercises the worker decode -> GUI commit path.
        svc.save(draft)
        self.assertTrue(svc.is_loading())
        _wait_until(lambda: bool(results), 8.0, "save_finished")
        _wait_idle(svc)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["ok"], results)
        self.assertTrue(results[0]["active"])
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertFalse(svc.is_loading())
        self.assertEqual(svc.visible_settings(), draft)
        self.assertEqual(svc.settings(), draft)
        expected = json.loads(disk_before.decode("utf-8"))
        expected["ui"].update(draft)
        self.assertEqual(json.loads(Path(config.PATH).read_text(encoding="utf-8")), expected)
        self.assertEqual(cfg["ui"]["preview_ms"], 777)
        self.assertEqual(cfg["ui"]["custom_ui"], "keep-me")
        self.assertEqual(cfg["custom_root"], {"keep": [1, 2]})
        self.assertEqual(calls, ["broadcast"])
        self.assertEqual(len(host.logs), 1)
        level, msg = host.logs[0]
        self.assertEqual(level, "ok")
        self.assertEqual(msg, "界面外观设置已保存并应用。")
        self.assertNotIn(str(a), msg)
        self.assertNotIn("save_a.png", msg)
        self.assertNotIn(self.tmp.name, json.dumps(results, ensure_ascii=False, default=str))

    def test_save_disk_failure_rolls_back_memory_visible_and_returns_error(self):
        a = _make_image(self.dir / "saved_a.png", "PNG", (260, 160), "RGB", (180, 70, 50))
        b = _make_image(self.dir / "draft_b.png", "PNG", (260, 160), "RGB", (50, 70, 180))
        saved = {"background_image": str(a), "background_opacity": 0.9, "panel_opacity": 0.9,
                 "scrim_opacity": 0.45, "background_fit": "cover", "background_position": "center"}
        cfg = self._clean_cfg(saved)
        svc, host = self._service(cfg)
        _wait_idle(svc)
        saved_rt = svc.visible_runtime()
        self.assertTrue(svc.is_active())
        draft = self._draft(b, background_image=str(b), background_opacity=0.4, panel_opacity=0.5,
                            background_fit="contain", background_position="left")
        svc.preview(draft); _wait_idle(svc)
        self.assertEqual(svc.visible_runtime().filename, "draft_b.png")
        disk_before = Path(config.PATH).read_bytes()
        cfg_ui_before = json.loads(json.dumps(cfg["ui"]))
        results = []
        svc.save_finished.connect(results.append)
        with mock.patch.object(config, "save", side_effect=OSError("simulated disk full")):
            # Visible draft B is already cached -> save path is synchronous.
            svc.save(draft)
            _pump(0.05)
        self.assertEqual(len(results), 1)
        res = results[0]
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "persist_failed")
        self.assertEqual(res["error"]["field"], "appearance")
        self.assertNotIn(self.tmp.name, res["error"]["message"])
        self.assertEqual(cfg["ui"], cfg_ui_before)
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        self.assertTrue(svc.is_active())
        self.assertIs(svc.visible_runtime(), saved_rt)
        self.assertEqual(svc.visible_settings(), ub.normalize_loaded(saved))
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(svc.last_error()["code"], "persist_failed")
        self.assertEqual(host.logs, [])  # no success audit on failure

    def test_save_decode_failure_rolls_back_and_never_writes(self):
        a = _make_image(self.dir / "saved_a.png", "PNG", (240, 150), "RGB", (120, 90, 60))
        cfg = self._clean_cfg({"background_image": str(a)})
        svc, host = self._service(cfg); _wait_idle(svc)
        saved_rt = svc.visible_runtime()
        bad = self.dir / "broken_photo.png"; bad.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00broken")
        disk_before = Path(config.PATH).read_bytes()
        results = []
        svc.save_finished.connect(results.append)
        svc.save(self._draft(bad, background_image=str(bad), background_opacity=0.2))
        self.assertTrue(svc.is_loading())
        _wait_until(lambda: bool(results), 8.0, "decode-failed save")
        _wait_idle(svc)
        res = results[0]
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "decode_failed")
        self.assertEqual(res["error"]["filename"], "broken_photo.png")
        self.assertNotIn(self.tmp.name, res["error"]["message"])
        self.assertEqual(Path(config.PATH).read_bytes(), disk_before)
        self.assertEqual(cfg["ui"]["background_image"], str(a))
        self.assertIs(svc.visible_runtime(), saved_rt)
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(svc.last_error()["code"], "decode_failed")
        self.assertEqual(host.logs, [])

    def test_save_invalid_draft_is_rejected_without_any_io(self):
        cfg = self._clean_cfg()
        before = Path(config.PATH).read_bytes()
        svc, _host = self._service(cfg)
        results = []
        svc.save_finished.connect(results.append)
        svc.save({"background_image": "", "background_opacity": True})
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["ok"])
        self.assertEqual(results[0]["error"]["code"], "invalid_argument")
        self.assertEqual(Path(config.PATH).read_bytes(), before)
        self.assertEqual(cfg["ui"]["background_image"], "")
        self.assertFalse(svc.is_active())
        # Missing local path also never reaches config.save.
        results.clear()
        svc.save(self._draft(self.dir / "nope.png"))
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["ok"])
        self.assertEqual(results[0]["error"]["code"], "not_found")
        self.assertEqual(Path(config.PATH).read_bytes(), before)
        self.assertEqual(cfg["ui"]["background_image"], "")

    def test_revert_preview_restores_saved_runtime_and_cancels_drafts(self):
        a = _make_image(self.dir / "saved.png", "PNG", (220, 140), "RGB", (30, 160, 160))
        cfg = self._clean_cfg({"background_image": str(a), "panel_opacity": 0.7, "background_fit": "contain"})
        svc, _host = self._service(cfg); _wait_idle(svc)
        saved_rt = svc.visible_runtime()
        self.assertEqual(svc.mode(), "saved")
        b = _make_image(self.dir / "draft.png", "PNG", (220, 140), "RGB", (200, 80, 30))
        svc.preview(self._draft(b, background_opacity=0.3, panel_opacity=0.4)); _wait_idle(svc)
        self.assertEqual(svc.visible_settings()["background_opacity"], 0.3)
        svc.revert_preview()
        self.assertIs(svc.visible_runtime(), saved_rt)
        self.assertEqual(svc.mode(), "saved")
        self.assertIsNone(svc.last_error())
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.visible_settings()["panel_opacity"], 0.7)
        # Preview of default (empty) then revert restores saved active picture.
        svc.preview(self._draft(""))
        self.assertFalse(svc.is_active())
        svc.revert_preview()
        self.assertIs(svc.visible_runtime(), saved_rt)
        self.assertTrue(svc.is_active())

    def test_web_save_reload_saved_refreshes_native_visible(self):
        cfg = self._clean_cfg()
        a = _make_image(self.dir / "from_web.png", "PNG", (200, 130), "RGB", (10, 190, 170))
        svc, _host = self._service(cfg)
        self.assertFalse(svc.is_active())
        # Simulate the shared commit helper as used by the HTML settings bridge.
        new = dict(ub.BACKDROP_DEFAULTS, background_image=str(a), background_opacity=0.55)
        ub.commit_ui_settings(cfg, new, config.save)
        svc.reload_saved()
        self.assertTrue(svc.is_loading())
        _wait_idle(svc)
        self.assertTrue(svc.is_active())
        self.assertEqual(svc.mode(), "saved")
        self.assertEqual(svc.visible_settings()["background_opacity"], 0.55)
        self.assertEqual(svc.visible_runtime().filename, "from_web.png")

    def test_commit_helper_rolls_back_missing_and_injected_keys(self):
        cfg = {"ui": {"theme": "dark", "background_image": ""}, "other": 1}
        bad = dict(ub.BACKDROP_DEFAULTS, background_image="x.png")
        def fail(c):
            raise OSError("no space")
        before = json.loads(json.dumps(cfg))
        with self.assertRaises(OSError):
            ub.commit_ui_settings(cfg, bad, fail)
        self.assertEqual(cfg, before)
        with self.assertRaises(ub.BackdropValidationError):
            ub.commit_ui_settings(cfg, {"background_image": "x"}, lambda c: None)
        self.assertEqual(cfg, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
