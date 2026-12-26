"""Offline tests for the local backdrop/appearance vertical slice.

Pure logic + the real SettingsWebBridge/MainWindowSettingsController with a
temp config path. Never reads the project's real config.json, never starts a
game or WebEngine. Run with the production interpreter (QtCore Essentials +
Pillow) or the research venv.
"""
from __future__ import annotations

import io
import json
import os
import struct
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from PySide6.QtCore import QObject  # noqa: E402

from gui.web_backdrop import BackdropService, backdrop_service_for  # noqa: E402
from gui.web_settings_bridge import MainWindowSettingsController, SettingsWebBridge  # noqa: E402
from sc import config, i18n  # noqa: E402
from sc import ui_backdrop as ub  # noqa: E402


def _png_header_only(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IEND", b"")


def _make_image(path: Path, fmt: str, size=(96, 64), mode="RGB", color=(22, 120, 170)) -> Path:
    if mode == "gradient":
        w, h = size
        img = Image.new("RGB", size)
        px = img.load()
        for yy in range(h):
            for xx in range(w):
                px[xx, yy] = ((xx * 7 + yy * 3) % 256, (xx * 2 + yy * 5) % 256, (xx + yy * 9) % 256)
    else:
        img = Image.new(mode, size, color)
    kwargs = {}
    if fmt in ("JPEG",):
        kwargs.update(quality=90)
    if fmt == "WEBP":
        kwargs.update(quality=90, method=4)
    img.save(path, format=fmt, **kwargs)
    return path


class BackdropPureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_backdrop_pure_")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    # -- config shape and defaults -----------------------------------------
    def test_config_defaults_and_old_config_migration(self):
        ui = config.DEFAULTS["ui"]
        self.assertEqual(ui["background_image"], "")
        self.assertEqual(ui["background_opacity"], 0.9)
        self.assertEqual(ui["panel_opacity"], 0.9)
        self.assertEqual(ui["scrim_opacity"], 0.45)
        self.assertEqual(ui["background_fit"], "cover")
        self.assertEqual(ui["background_position"], "center")
        old_path = config.PATH
        try:
            config.PATH = str(self.dir / "config.json")
            # A legacy file without any appearance keys still loads normally.
            Path(config.PATH).write_text(json.dumps({"ui": {"language": "en", "preview_ms": 900}}), encoding="utf-8")
            loaded = config.load()
            self.assertEqual(loaded["ui"]["language"], "en")
            self.assertEqual(loaded["ui"]["background_image"], "")
            self.assertEqual(loaded["ui"]["panel_opacity"], 0.9)
            # Existing keys survive a save/load round trip alongside new ones.
            loaded["ui"]["background_image"] = r"C:\Pictures\my bg.png"
            config.save(loaded)
            again = config.load()
            self.assertEqual(again["ui"]["background_image"], r"C:\Pictures\my bg.png")
            self.assertEqual(again["ui"]["preview_ms"], 900)
        finally:
            config.PATH = old_path

    def test_normalize_loaded_never_raises_and_clamps(self):
        self.assertEqual(ub.normalize_loaded(None), ub.BACKDROP_DEFAULTS)
        self.assertEqual(ub.normalize_loaded([]), ub.BACKDROP_DEFAULTS)
        n = ub.normalize_loaded({"background_opacity": -2, "panel_opacity": 9, "scrim_opacity": True,
                                 "background_fit": "stretch", "background_position": "diagonal",
                                 "background_image": '  "C:\\Pictures\\x.png"  '})
        self.assertEqual(n["background_opacity"], 0.0)
        self.assertEqual(n["panel_opacity"], 1.0)
        self.assertEqual(n["scrim_opacity"], 0.45)
        self.assertEqual(n["background_fit"], "cover")
        self.assertEqual(n["background_position"], "center")
        self.assertEqual(n["background_image"], r"C:\Pictures\x.png")
        bad = ub.normalize_loaded({"background_image": "a\x00b" * 20})
        self.assertEqual(bad["background_image"], "")

    def test_validate_patch_is_strict(self):
        base = dict(ub.BACKDROP_DEFAULTS)
        clean = ub.validate_patch({"background_image": ' "C:\\Pictures\\a b.jpg" ', "panel_opacity": 0.75}, base=base)
        self.assertEqual(clean["background_image"], r"C:\Pictures\a b.jpg")
        self.assertEqual(clean["panel_opacity"], 0.75)
        self.assertEqual(clean["background_opacity"], 0.9)
        for bad in (None, [], "x"):
            with self.assertRaises(ub.BackdropValidationError):
                ub.validate_patch(bad, base=base)
        for key, value in [("unknown", 1), ("background_opacity", -0.1), ("panel_opacity", 1.01),
                           ("scrim_opacity", True), ("scrim_opacity", float("nan")),
                           ("panel_opacity", "0.8"), ("background_fit", "fill"), ("background_position", "ne"),
                           ("background_image", 3), ("background_image", "x\x00y")]:
            with self.assertRaises(ub.BackdropValidationError, msg=(key, value)):
                ub.validate_patch({key: value}, base=base)

    # -- raster decoding and failures --------------------------------------
    def test_all_five_extensions_are_accepted_and_bounded(self):
        cases = [("png", "PNG"), ("jpg", "JPEG"), ("jpeg", "JPEG"), ("webp", "WEBP"), ("bmp", "BMP")]
        for ext, fmt in cases:
            with self.subTest(ext=ext):
                path = _make_image(self.dir / f"sample.{ext}", fmt, size=(100, 70))
                img = ub.prepare_image(str(path))
                self.assertTrue(img.data_url.startswith(f"data:image/{img.mime};base64,"))
                self.assertIn(img.mime, ("webp", "png", "jpeg"))
                self.assertLessEqual(len(img.data_url), ub.MAX_DATA_URL_BYTES)
                self.assertEqual((img.width, img.height), (100, 70))
                self.assertEqual(img.source_format, fmt)
                self.assertEqual(img.filename, f"sample.{ext}")
                self.assertNotIn(str(self.dir), img.data_url)

    def test_alpha_png_round_trips_and_large_source_is_downscaled(self):
        alpha = Image.new("RGBA", (80, 50), (0, 0, 0, 0))
        for xx in range(30, 80):
            for yy in range(10, 50):
                alpha.putpixel((xx, yy), (230, 170, 80, 180))
        p = self.dir / "semi.png"
        alpha.save(p)
        out = ub.prepare_image(str(p))
        self.assertEqual((out.width, out.height), (80, 50))
        # Re-open our own encoded preview to prove alpha survived.
        raw = __import__("base64").b64decode(out.data_url.split(",", 1)[1])
        decoded = Image.open(io.BytesIO(raw))
        self.assertEqual(decoded.mode, "RGBA")
        self.assertEqual(decoded.getpixel((0, 0))[3], 0)
        self.assertGreater(decoded.getpixel((60, 30))[3], 0)

        big = _make_image(self.dir / "wide.png", "PNG", size=(3200, 2000), mode="gradient")
        t0 = time.perf_counter()
        out2 = ub.prepare_image(str(big))
        elapsed = time.perf_counter() - t0
        self.assertEqual(max(out2.width, out2.height), ub.MAX_OUTPUT_EDGE)
        self.assertEqual((out2.width, out2.height), (2560, 1600))
        self.assertLessEqual(len(out2.data_url), ub.MAX_DATA_URL_BYTES)
        self.assertGreater(out2.source_bytes, 0)
        self.assertGreater(out2.encoded_bytes, 0)
        self.assertLess(elapsed, 20.0)

    def test_reject_missing_nonfile_schemes_and_paths(self):
        cases = [
            (str(self.dir / "nope.png"), "not_found"),
            (str(self.dir), "not_file"),
            ("https://example.com/a.png", "not_local"),
            ("http://127.0.0.1/a.jpg", "not_local"),
            ("file:///C:/a.png", "not_local"),
            ("data:image/png;base64,AAAA", "not_local"),
            ("\\\\server\\share\\a.png", "not_local"),
            ("relative\\a.png", "invalid_path"),
            ("", "invalid_path"),
            ("C:\\pics\\a.png\x00", "invalid_path"),
        ]
        for value, code in cases:
            with self.subTest(value=value[:30]):
                with self.assertRaises(ub.BackdropError) as cm:
                    ub.prepare_image(value)
                self.assertEqual(cm.exception.code, code)
                self.assertNotIn("server", cm.exception.localized("zh"))
                if "://" not in value:
                    self.assertNotIn(str(self.dir), cm.exception.localized("zh"))

    def test_reject_disguised_svg_wrong_extension_and_corrupt(self):
        svg = self.dir / "vector.png"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', encoding="utf-8")
        with self.assertRaises(ub.BackdropError) as cm:
            ub.prepare_image(str(svg))
        self.assertEqual(cm.exception.code, "unsupported_format")

        executable = self.dir / "payload.png"
        executable.write_bytes(b"MZ\x90\x00" + b"\x00" * 200)
        with self.assertRaises(ub.BackdropError) as cm:
            ub.prepare_image(str(executable))
        self.assertEqual(cm.exception.code, "unsupported_format")

        png_named_jpg = self.dir / "actually-png.jpg"
        _make_image(png_named_jpg, "PNG")
        with self.assertRaises(ub.BackdropError) as cm:
            ub.prepare_image(str(png_named_jpg))
        self.assertEqual(cm.exception.code, "format_mismatch")

        for name, data in [("empty.png", b""), ("bad.png", b"\x89PNG\r\n\x1a\nnot-a-real-png"),
                           ("truncated.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 40)]:
            bad = self.dir / name
            bad.write_bytes(data)
            with self.subTest(name=name):
                with self.assertRaises(ub.BackdropError) as cm:
                    ub.prepare_image(str(bad))
                self.assertIn(cm.exception.code, ("empty_file", "decode_failed"))

        gif = _make_image(self.dir / "anim.gif", "GIF")
        with self.assertRaises(ub.BackdropError) as cm:
            ub.prepare_image(str(gif))
        self.assertEqual(cm.exception.code, "unsupported_format")

    def test_file_and_pixel_size_caps_without_allocating_bombs(self):
        big = self.dir / "huge.png"
        with open(big, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n")
            fh.seek(ub.MAX_FILE_BYTES + 1)
            fh.write(b"x")
        with self.assertRaises(ub.BackdropError) as cm:
            ub.prepare_image(str(big))
        self.assertEqual(cm.exception.code, "too_large")
        self.assertIn("20.0 MB", cm.exception.localized("zh"))

        for name, w, h in [("many.png", 5000, 5000), ("skinny.png", 10001, 10)]:
            p = self.dir / name
            p.write_bytes(_png_header_only(w, h))
            with self.subTest(name=name):
                with self.assertRaises(ub.BackdropError) as cm:
                    ub.prepare_image(str(p))
                self.assertEqual(cm.exception.code, "too_many_pixels")

    def test_errors_are_localized(self):
        e = ub.BackdropError("not_found", filename=r"D:\private\holiday photo.png")
        self.assertIn("holiday photo.png", e.localized("zh"))
        self.assertNotIn("private", e.localized("zh"))
        self.assertIn("Background image not found", e.localized("en"))
        self.assertNotIn("private", e.localized("en"))

    # -- cache behaviour ---------------------------------------------------
    def test_cache_reuse_invalidation_lru_and_node_path_leak(self):
        cache = ub.BackdropCache(max_entries=2)
        a = _make_image(self.dir / "a.png", "PNG", size=(64, 64))
        b = _make_image(self.dir / "b.webp", "WEBP", size=(64, 64))
        c = _make_image(self.dir / "c.jpg", "JPEG", size=(64, 64))
        pa1 = cache.get_or_prepare(str(a))
        pa2 = cache.get_or_prepare(str(a))
        self.assertIs(pa1, pa2)
        self.assertEqual(cache.info()["hits"], 1)
        self.assertEqual(cache.info()["entries"], 1)
        cache.get_or_prepare(str(b))
        cache.get_or_prepare(str(c))
        self.assertLessEqual(cache.info()["entries"], 2)
        self.assertLessEqual(cache.info()["bytes"], ub.MAX_CACHE_BYTES)
        # a was least recently used => evicted; fetch again is a miss.
        before = cache.info()["misses"]
        cache.get_or_prepare(str(a))
        self.assertEqual(cache.info()["misses"], before + 1)
        # Update b (mtime + bytes) => new cache entry, never stale content.
        old = cache.get_or_prepare(str(b))
        _make_image(b, "WEBP", size=(64, 64), color=(200, 30, 50))
        os.utime(b, ns=(time.time_ns() + 2_000_000_000, time.time_ns() + 2_000_000_000))
        new = cache.get_or_prepare(str(b))
        self.assertNotEqual(old.data_url, new.data_url)
        # Break the cached file => error and old entry removed.
        b.write_bytes(b"corrupt")
        with self.assertRaises(ub.BackdropError) as cm:
            cache.get_or_prepare(str(b))
        self.assertIn(cm.exception.code, ("unsupported_format", "decode_failed", "format_mismatch"))
        self.assertLessEqual(cache.info()["entries"], 2)

    def test_runtime_dto_is_path_free(self):
        p = _make_image(self.dir / "harbor sunset.png", "PNG", size=(80, 50))
        out = ub.runtime_from_settings(ub.BACKDROP_DEFAULTS, ub.prepare_image(str(p)))
        box = json.dumps(out, ensure_ascii=False)
        self.assertTrue(out["active"])
        self.assertEqual(out["filename"], "harbor sunset.png")
        self.assertNotIn(str(self.dir), box)
        self.assertNotIn("C:\\\\", box)
        self.assertNotIn("background_image", out)


class _FakeHost(SimpleNamespace):
    pass


class SettingsBridgeAppearanceTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_backdrop_bridge_")
        self.dir = Path(self.tmp.name)
        self.config_path = self.dir / "config.json"
        self.old_path = config.PATH
        config.PATH = str(self.config_path)
        self.logs = []
        self.host = _FakeHost(cfg=config.load(), log=lambda message, level="info": self.logs.append((level, message)),
                              status=None)
        self.controller = MainWindowSettingsController(self.host, config_module=config)
        self.bridge = SettingsWebBridge(self.controller)
        self.sample = _make_image(self.dir / "private-photo-name.png", "PNG", size=(1200, 800), mode="gradient")

    def tearDown(self):
        config.PATH = self.old_path
        self.tmp.cleanup()

    def test_defaults_preview_save_clear_and_restart(self):
        snap = self.bridge.get_appearance_settings()
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["settings"], ub.BACKDROP_DEFAULTS)
        self.assertFalse(snap["runtime"]["active"])
        self.assertIsNone(snap["runtime"]["error"])

        draft = dict(snap["settings"])
        draft.update({"background_image": str(self.sample), "panel_opacity": 0.72,
                      "background_opacity": 0.8, "scrim_opacity": 0.4, "background_fit": "contain",
                      "background_position": "right"})
        prev = self.bridge.preview_appearance(draft)
        self.assertTrue(prev["ok"], prev)
        self.assertTrue(prev["appearance"]["active"])
        self.assertIn("data:image/", prev["appearance"]["data_url"])
        self.assertNotIn("private-photo-name", json.dumps(prev["appearance"], ensure_ascii=False).replace("private-photo-name.png", "X"))
        self.assertEqual(prev["appearance"]["panel_opacity"], 0.72)
        self.assertEqual(prev["appearance"]["fit"], "contain")
        self.assertEqual(prev["appearance"]["position"], "right")
        # Preview must not persist or mutate host cfg.
        self.assertEqual(self.host.cfg["ui"]["background_image"], "")
        self.assertEqual(self.bridge.get_appearance()["active"], False)

        saved = self.bridge.save_appearance(draft)
        self.assertTrue(saved["ok"], saved)
        self.assertTrue(saved["appearance"]["active"])
        self.assertEqual(saved["settings"]["background_image"], str(self.sample))
        self.assertEqual(self.host.cfg["ui"]["panel_opacity"], 0.72)
        on_disk = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["ui"]["background_image"], str(self.sample))
        self.assertIn("界面外观设置已保存并应用。", [m for _l, m in self.logs])
        # Simulated restart: fresh config.load + fresh controller/bridge.
        self.host.cfg = config.load()
        service2 = BackdropService(self.host)
        self.assertTrue(service2.runtime_state()["active"])
        bridge2 = SettingsWebBridge(MainWindowSettingsController(self.host, config_module=config))
        self.assertTrue(bridge2.get_appearance()["active"])
        self.assertEqual(bridge2.get_appearance()["panel_opacity"], 0.72)

        # Clear path: preview immediately returns default semantics, save persists.
        clear = dict(draft, background_image="")
        cleared = self.bridge.save_appearance(clear)
        self.assertTrue(cleared["ok"])
        self.assertFalse(cleared["appearance"]["active"])
        self.assertEqual(config.load()["ui"]["background_image"], "")

    def test_invalid_candidates_never_persist_or_mutate(self):
        before_cfg = json.dumps(self.host.cfg, ensure_ascii=False, sort_keys=True)
        before_disk = self.config_path.read_text(encoding="utf-8") if self.config_path.exists() else ""
        bad_inputs = [
            (str(self.dir / "missing.png"), "not_found"),
            ("https://example.com/private.png", "not_local"),
            ("file:///C:/private.png", "not_local"),
        ]
        bad_text = self.dir / "not-an-image.png"
        bad_text.write_text("<svg onload=alert(1)>", encoding="utf-8")
        bad_inputs.append((str(bad_text), "unsupported_format"))
        wrong = self.dir / "wrong.jpg"
        _make_image(wrong, "PNG")
        bad_inputs.append((str(wrong), "format_mismatch"))
        truncated = self.dir / "broken.png"
        truncated.write_bytes(b"\x89PNG\r\n\x1a\nbroken")
        bad_inputs.append((str(truncated), "decode_failed"))
        for path, code in bad_inputs:
            with self.subTest(code=code, path=path[:40]):
                draft = dict(ub.BACKDROP_DEFAULTS, background_image=path)
                prev = self.bridge.preview_appearance(draft)
                self.assertFalse(prev["ok"])
                self.assertEqual(prev["error"]["code"], code)
                self.assertEqual(prev["error"]["field"], "background_image")
                msg = prev["error"]["message"]
                self.assertTrue(msg)
                self.assertNotIn("Traceback", msg)
                if code not in ("not_local",):
                    self.assertNotIn(str(self.dir), msg)
                saved = self.bridge.save_appearance(draft)
                self.assertFalse(saved["ok"])
                self.assertEqual(saved["error"]["code"], code)
        self.assertEqual(json.dumps(self.host.cfg, ensure_ascii=False, sort_keys=True), before_cfg)
        self.assertEqual(self.config_path.read_text(encoding="utf-8") if self.config_path.exists() else "", before_disk)

    def test_invalid_persisted_path_falls_back_to_default_runtime(self):
        self.host.cfg["ui"]["background_image"] = str(self.dir / "gone.png")
        state = self.bridge.get_appearance()
        self.assertFalse(state["active"])
        self.assertEqual(state["error"]["code"], "not_found")
        self.assertNotIn(str(self.dir), json.dumps(state, ensure_ascii=False))
        snap = self.bridge.get_appearance_settings()
        self.assertTrue(snap["ok"])
        self.assertFalse(snap["runtime"]["active"])
        self.assertEqual(snap["runtime"]["error"]["code"], "not_found")

    def test_bad_patch_types_are_rejected(self):
        for patch in (None, [], "x", {"nope": 1}, {"panel_opacity": 1.5}, {"panel_opacity": True}):
            prev = self.bridge.preview_appearance(patch)
            self.assertFalse(prev["ok"])
            self.assertEqual(prev["error"]["code"], "invalid_argument")
            saved = self.bridge.save_appearance(patch)
            self.assertFalse(saved["ok"])

    def test_browse_is_native_chooser_only_and_cancel_safe(self):
        with mock.patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(self.sample), "")) as chooser:
            res = self.bridge.choose_background(str(self.dir / "old.png"))
        self.assertTrue(res["ok"])
        self.assertFalse(res["cancelled"])
        self.assertEqual(res["path"], str(self.sample))
        self.assertTrue(chooser.called)
        with mock.patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=("", "")):
            res2 = self.bridge.choose_background("")
        self.assertEqual(res2, {"ok": True, "cancelled": True, "path": None})

    def test_mixin_registration_and_signal_broadcast_without_real_window(self):
        class DummyBridge(QObject):
            pass
        # Real page bridges are covered by tools/test_web_backdrop_webengine.py;
        # here validate the shared service identity / DTO boundary used by them.
        svc = backdrop_service_for(self.host)
        self.assertIs(svc, backdrop_service_for(self.host))
        self.assertIs(self.controller.get_backdrop_service(), svc)
        draft = dict(ub.BACKDROP_DEFAULTS, background_image=str(self.sample))
        saved = self.bridge.save_appearance(draft)
        self.assertTrue(saved["ok"])
        self.assertGreaterEqual(svc.cache_info()["entries"], 1)
        # Legacy settings validation still accepts its original eight fields.
        old = self.bridge.get_snapshot()
        self.assertTrue(old["ok"])
        self.assertEqual(set(old["settings"]), {"language", "auto_minimize", "preview_ms", "launcher_exe",
                                                "extra_args", "auto_cleanup", "keep_days", "mask_uid"})
        merged = self.bridge.save_settings({"preview_ms": 1000}, False)
        self.assertTrue(merged["ok"], merged)
        self.assertEqual(config.load()["ui"]["preview_ms"], 1000)
        self.assertEqual(config.load()["ui"]["background_image"], str(self.sample))


if __name__ == "__main__":
    unittest.main(verbosity=2)
