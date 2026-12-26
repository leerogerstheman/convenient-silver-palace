"""Offline unit tests for the CSP HTML settings bridge and native adapter.

Uses only a fake controller, a fake MainWindow-shaped host and a temporary
synthetic config directory.  It never imports MainWindow, never starts the GUI
or the game, and never reads or writes the real config.json.
"""
from __future__ import annotations

import copy
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sc import i18n  # noqa: E402
from gui import web_settings_bridge as ws  # noqa: E402


def _json_copy(value):
    return json.loads(json.dumps(value, ensure_ascii=False))


class FakeController:
    """In-memory controller with injectable failures."""

    def __init__(self, values=None):
        self.values = {key: ws.DEFAULTS[key] for key in ws.FIELDS}
        if values:
            self.values.update(values)
        self.calls = []
        self.check_results = {}
        self.check_error = None
        self.choose_results = []
        self.choose_error = None
        self.open_error = None
        self.launch_error = None
        self.commit_error = None
        self.read_error = None
        self.cleanup_result = {"ran": True, "ok": True, "removed_count": 0, "skipped": False}
        self.paths = {
            "root": r"D:\Synthetic\SilverPalace",
            "config": "config.json",
            "shots": "shots\\",
            "logs": "logs\\",
            "templates": "templates\\",
        }

    def read(self):
        if self.read_error:
            raise RuntimeError("synthetic read failure")
        return dict(self.values)

    def commit(self, values, changed):
        self.calls.append(("commit", tuple(changed)))
        if self.commit_error:
            raise ws.SettingsOperationError(self.commit_error)
        self.values = dict(values)
        cleanup = copy.deepcopy(self.cleanup_result) if any(f in changed for f in ws.SHOT_FIELDS) else None
        return {"cleanup": cleanup}

    def check_launcher(self, path):
        self.calls.append(("check_launcher", path))
        if self.check_error:
            raise RuntimeError("synthetic check failure")
        return self.check_results.get(path)

    def choose_launcher(self, initial):
        self.calls.append(("choose_launcher", initial))
        if self.choose_error:
            raise RuntimeError("synthetic dialog failure")
        return self.choose_results.pop(0) if self.choose_results else None

    def open_directory(self, kind):
        self.calls.append(("open_directory", kind))
        if self.open_error:
            raise ws.SettingsOperationError(self.open_error)

    def launch_game(self):
        self.calls.append(("launch_game",))
        if self.launch_error:
            raise ws.SettingsOperationError(self.launch_error)

    def get_paths(self):
        return dict(self.paths)


class IsolatedLanguage(unittest.TestCase):
    def setUp(self):
        self._old_env = os.environ.get("SP_UI_LANG")
        self._old_lang = i18n.LANG
        os.environ["SP_UI_LANG"] = "zh"
        i18n.set_language("zh")

    def tearDown(self):
        if self._old_env is None:
            os.environ.pop("SP_UI_LANG", None)
        else:
            os.environ["SP_UI_LANG"] = self._old_env
        i18n.LANG = self._old_lang

    def use_english(self):
        os.environ["SP_UI_LANG"] = "en"
        i18n.set_language("en")
        self.assertEqual(i18n.current(), "en")


class ValidationTests(unittest.TestCase):
    def test_normalize_loaded_defaults_and_bounds(self):
        self.assertEqual(ws.normalize_loaded(None), ws.DEFAULTS)
        self.assertEqual(ws.normalize_loaded({}), ws.DEFAULTS)
        self.assertEqual(ws.normalize_loaded([]), ws.DEFAULTS)
        self.assertEqual(tuple(ws.normalize_loaded({}).keys()), ws.FIELDS)
        raw = {
            "language": "fr",
            "auto_minimize": "yes",
            "preview_ms": 10,
            "launcher_exe": "  D:\\Games\\Launcher.exe  ",
            "extra_args": "  --foo bar  ",
            "auto_cleanup": 0,
            "keep_days": 999,
            "mask_uid": False,
        }
        out = ws.normalize_loaded(raw)
        self.assertEqual(out["language"], "auto")
        self.assertIs(out["auto_minimize"], True)
        self.assertEqual(out["preview_ms"], ws.PREVIEW_MIN_MS)
        self.assertEqual(out["launcher_exe"], "D:\\Games\\Launcher.exe")
        self.assertEqual(out["extra_args"], "--foo bar")
        self.assertIs(out["auto_cleanup"], True)       # non-bool falls back to default
        self.assertEqual(out["keep_days"], ws.KEEP_DAYS_MAX)
        self.assertIs(out["mask_uid"], False)
        # numeric strings from an older/hand-edited file are view-normalized, never written
        out2 = ws.normalize_loaded({"preview_ms": "700", "keep_days": "14"})
        self.assertEqual((out2["preview_ms"], out2["keep_days"]), (700, 14))
        out3 = ws.normalize_loaded({"preview_ms": 1e30, "keep_days": -5})
        self.assertEqual((out3["preview_ms"], out3["keep_days"]), (ws.PREVIEW_MAX_MS, ws.KEEP_DAYS_MIN))
        self.assertEqual(ws.normalize_loaded({"preview_ms": True})["preview_ms"], 1200)
        self.assertEqual(ws.normalize_loaded({"preview_ms": 500.0})["preview_ms"], 500)
        self.assertEqual(ws.normalize_loaded({"preview_ms": 500.5})["preview_ms"], 1200)

    def test_valid_patch_coercions(self):
        self.assertEqual(ws.validate_patch({}), {})
        clean = ws.validate_patch({
            "language": "en",
            "auto_minimize": False,
            "preview_ms": 300.0,
            "launcher_exe": "  D:\\Games\\SilverPalaceLauncherGlobal.EXE  ",
            "extra_args": "  --foo bar  ",
            "auto_cleanup": False,
            "keep_days": 90.0,
            "mask_uid": True,
        })
        self.assertEqual(clean["language"], "en")
        self.assertIs(clean["auto_minimize"], False)
        self.assertEqual(clean["preview_ms"], 300)
        self.assertEqual(clean["launcher_exe"], "D:\\Games\\SilverPalaceLauncherGlobal.EXE")
        self.assertEqual(clean["extra_args"], "--foo bar")
        self.assertEqual(clean["keep_days"], 90)
        self.assertIs(clean["mask_uid"], True)
        self.assertEqual(ws.validate_patch({"preview_ms": ws.PREVIEW_MAX_MS})["preview_ms"], ws.PREVIEW_MAX_MS)
        self.assertEqual(ws.validate_patch({"keep_days": 1})["keep_days"], 1)
        unc = "\\\\server\\share\\Launcher.exe"
        self.assertEqual(ws.validate_patch({"launcher_exe": unc})["launcher_exe"], unc)
        self.assertEqual(ws.validate_patch({"launcher_exe": "C:/Games/Launcher.exe"})["launcher_exe"], "C:/Games/Launcher.exe")
        self.assertEqual(ws.validate_patch({"launcher_exe": "   "})["launcher_exe"], "")

    def test_invalid_patch_is_rejected_strictly(self):
        cases = [
            (None, None, "invalid_request"),
            ("preview", None, "invalid_request"),
            ({"evil": 1}, None, "unknown_field"),
            ({"preview_ms": 299}, "preview_ms", "out_of_range"),
            ({"preview_ms": ws.PREVIEW_MAX_MS + 1}, "preview_ms", "out_of_range"),
            ({"preview_ms": 500.5}, "preview_ms", "not_integer"),
            ({"preview_ms": True}, "preview_ms", "not_integer"),
            ({"preview_ms": "500"}, "preview_ms", "not_integer"),
            ({"preview_ms": float("nan")}, "preview_ms", "not_integer"),
            ({"preview_ms": float("inf")}, "preview_ms", "not_integer"),
            ({"keep_days": 0}, "keep_days", "out_of_range"),
            ({"keep_days": 91}, "keep_days", "out_of_range"),
            ({"keep_days": 7.5}, "keep_days", "not_integer"),
            ({"keep_days": "7"}, "keep_days", "not_integer"),
            ({"keep_days": True}, "keep_days", "not_integer"),
            ({"language": "fr"}, "language", "invalid_option"),
            ({"language": ""}, "language", "invalid_option"),
            ({"language": None}, "language", "invalid_option"),
            ({"language": True}, "language", "invalid_option"),
            ({"auto_minimize": 1}, "auto_minimize", "not_boolean"),
            ({"auto_cleanup": "true"}, "auto_cleanup", "not_boolean"),
            ({"mask_uid": None}, "mask_uid", "not_boolean"),
            ({"launcher_exe": 12}, "launcher_exe", "invalid_type"),
            ({"launcher_exe": "launcher.exe"}, "launcher_exe", "not_absolute"),
            ({"launcher_exe": "C:Games\\launcher.exe"}, "launcher_exe", "not_absolute"),
            ({"launcher_exe": "C:\\Games\\launcher.txt"}, "launcher_exe", "not_exe"),
            ({"launcher_exe": "C:\\Games\\launcher"}, "launcher_exe", "not_exe"),
            ({"launcher_exe": "C:\\Ga<mes\\launcher.exe"}, "launcher_exe", "invalid_characters"),
            ({"launcher_exe": "C:\\Games\\launcher\n.exe"}, "launcher_exe", "invalid_characters"),
            ({"launcher_exe": "C:\\Games\\" + "a" * ws.MAX_PATH_CHARS + ".exe"}, "launcher_exe", "too_long"),
            ({"extra_args": 7}, "extra_args", "invalid_type"),
            ({"extra_args": "a" * (ws.MAX_ARGS_CHARS + 1)}, "extra_args", "too_long"),
            ({"extra_args": "--x\x00y"}, "extra_args", "invalid_characters"),
            ({"extra_args": "--x\x7fy"}, "extra_args", "invalid_characters"),
        ]
        for patch, field, reason in cases:
            with self.subTest(patch=repr(patch)[:60]):
                with self.assertRaises(ws.SettingsValidationError) as ctx:
                    ws.validate_patch(patch)
                self.assertEqual(ctx.exception.field, field)
                self.assertEqual(ctx.exception.reason, reason)

    def test_english_table_is_complete(self):
        han = re.compile(r"[\u4e00-\u9fff]")
        for key, value in ws.SETTINGS_EN.items():
            self.assertIsInstance(key, str)
            self.assertTrue(value, key)
            if value == "简体中文 (Chinese)":
                continue  # native language name shown in the selector, matches sc/i18n_catalog
            self.assertIsNone(han.search(value), (key, value))
        self.assertEqual(ws.SETTINGS_EN["设置"], "Settings")


class BridgeTests(IsolatedLanguage):
    def setUp(self):
        super().setUp()
        self.ctl = FakeController()
        self.bridge = ws.SettingsWebBridge(self.ctl)

    def test_snapshot_default_shape_and_zh_labels(self):
        snap = self.bridge.get_snapshot()
        self.assertTrue(snap["ok"])
        self.assertEqual(set(snap), {"ok", "language", "labels", "settings", "defaults", "limits", "runtime", "paths"})
        self.assertEqual(snap["language"], "zh")
        self.assertEqual(snap["settings"], ws.DEFAULTS)
        self.assertEqual(snap["defaults"], ws.DEFAULTS)
        self.assertEqual(snap["limits"]["preview_min"], 300)
        self.assertEqual(snap["limits"]["preview_max"], 2147483647)
        self.assertEqual(snap["limits"]["keep_days_min"], 1)
        self.assertEqual(snap["limits"]["keep_days_max"], 90)
        self.assertEqual(snap["limits"]["max_path_chars"], ws.MAX_PATH_CHARS)
        self.assertEqual(snap["limits"]["max_args_chars"], ws.MAX_ARGS_CHARS)
        self.assertEqual(snap["runtime"], {"language": "zh", "language_label": "简体中文"})
        self.assertEqual(snap["paths"]["root"], r"D:\Synthetic\SilverPalace")
        self.assertEqual(snap["labels"]["设置"], "设置")
        self.assertEqual(snap["labels"]["预览刷新间隔"], "预览刷新间隔")
        self.assertEqual(set(snap["labels"]), set(ws.SETTINGS_EN))
        self.assertNotIn("_controller", snap)

    def test_snapshot_english_labels(self):
        self.use_english()
        snap = self.bridge.get_snapshot()
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["language"], "en")
        self.assertEqual(snap["runtime"], {"language": "en", "language_label": "English"})
        self.assertEqual(snap["labels"]["设置"], "Settings")
        self.assertEqual(snap["labels"]["常规"], "General")
        self.assertEqual(snap["labels"]["预览刷新间隔"], "Preview refresh interval")
        self.assertEqual(snap["labels"]["立即启动游戏"], "Launch game now")
        self.assertEqual(snap["labels"]["跟随系统"], "Follow system")
        han = re.compile(r"[\u4e00-\u9fff]")
        for key, value in snap["labels"].items():
            if key == "简体中文":
                self.assertEqual(value, "简体中文 (Chinese)")
            else:
                self.assertIsNone(han.search(value), (key, value))

    def test_snapshot_normalizes_and_bounds(self):
        self.ctl.values.update({"preview_ms": 12, "keep_days": 900, "launcher_exe": "  C:\\x.exe  ",
                                "extra_args": "x" * 5000, "language": "bogus", "mask_uid": "no"})
        snap = self.bridge.get_snapshot()
        st = snap["settings"]
        self.assertEqual(st["preview_ms"], 300)
        self.assertEqual(st["keep_days"], 90)
        self.assertEqual(st["launcher_exe"], "C:\\x.exe")
        self.assertEqual(len(st["extra_args"]), ws.MAX_ARGS_CHARS)
        self.assertEqual(st["language"], "auto")
        self.assertIs(st["mask_uid"], True)
        self.ctl.paths["root"] = "X" * 9000
        self.assertEqual(len(self.bridge.get_snapshot()["paths"]["root"]), ws.MAX_PATH_CHARS)

    def test_snapshot_read_failure_is_small_error(self):
        self.ctl.read_error = True
        snap = self.bridge.get_snapshot()
        self.assertEqual(snap, {"ok": False, "error": {"code": "snapshot_failed", "message": "读取设置失败，请稍后重试。"}})

    def test_save_roundtrip_notices_and_noop(self):
        patch = {"language": "en", "auto_minimize": False, "preview_ms": 500.0, "extra_args": "  --foo bar  "}
        res = self.bridge.save_settings(patch, False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["changed"], ["language", "auto_minimize", "preview_ms", "extra_args"])
        self.assertEqual(self.ctl.values["language"], "en")
        self.assertIs(self.ctl.values["auto_minimize"], False)
        self.assertEqual(self.ctl.values["preview_ms"], 500)
        self.assertEqual(self.ctl.values["extra_args"], "--foo bar")
        self.assertTrue(res["restart_required"])
        self.assertIsNone(res["cleanup"])
        self.assertIn("界面语言将在重启 CSP 后生效。", res["notices"])
        self.assertIn("预览刷新间隔已立即应用。", res["notices"])
        self.assertIn("自动最小化将在下次任务运行时生效。", res["notices"])
        self.assertIn("启动器设置将在下次启动游戏时使用。", res["notices"])
        commits = [c for c in self.ctl.calls if c[0] == "commit"]
        self.assertEqual(len(commits), 1)
        # Runtime language does not switch on save; only after a real restart.
        self.assertEqual(self.bridge.get_snapshot()["language"], "zh")
        self.assertEqual(self.bridge.get_snapshot()["settings"]["language"], "en")
        # Saving identical values is a true no-op (no commit, no notices).
        self.ctl.calls.clear()
        res2 = self.bridge.save_settings(patch, False)
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["changed"], [])
        self.assertEqual(res2["notices"], [])
        self.assertFalse(res2["restart_required"])
        self.assertEqual(self.ctl.calls, [])
        # Empty patch is harmless too.
        self.assertTrue(self.bridge.save_settings({}, False)["ok"])
        self.assertEqual(self.ctl.calls, [])

    def test_invalid_patch_and_flag_never_commit(self):
        res = self.bridge.save_settings({"preview_ms": 250, "auto_minimize": False}, False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "validation_failed")
        self.assertEqual(res["error"]["field"], "preview_ms")
        self.assertEqual(res["error"]["reason"], "out_of_range")
        self.assertIn("300", res["error"]["message"])
        self.assertEqual(self.ctl.calls, [])
        self.assertIs(self.ctl.values["auto_minimize"], True)
        res = self.bridge.save_settings({"evil": True}, False)
        self.assertEqual(res["error"]["code"], "validation_failed")
        self.assertEqual(res["error"]["reason"], "unknown_field")
        self.assertNotIn("field", res["error"])
        self.assertEqual(self.bridge.save_settings(None, False)["error"]["reason"], "invalid_request")
        self.assertEqual(self.bridge.save_settings({"preview_ms": 500}, "yes")["error"]["reason"], "invalid_flag")
        self.assertEqual(self.bridge.save_settings({"preview_ms": 500}, 1)["error"]["reason"], "invalid_flag")
        self.assertEqual(self.ctl.calls, [])

    def test_confirmation_flow_for_screenshot_changes(self):
        self.ctl.cleanup_result = {"ran": True, "ok": True, "removed_count": 3, "skipped": False}
        res = self.bridge.save_settings({"keep_days": 14}, False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "confirmation_required")
        self.assertEqual(res["error"]["field"], "screenshots")
        self.assertEqual(res["pending"], {"keep_days": 14})
        self.assertEqual(self.ctl.calls, [])
        self.assertEqual(self.ctl.values["keep_days"], 7)
        res = self.bridge.save_settings({"keep_days": 14}, True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["changed"], ["keep_days"])
        self.assertEqual(self.ctl.values["keep_days"], 14)
        self.assertEqual(res["cleanup"], {"ran": True, "ok": True, "removed_count": 3, "skipped": False})
        self.assertIn("已按新策略清理 3 张旧截图。", res["notices"])
        self.assertFalse(res["restart_required"])
        # mask-only change also triggers the existing on_shots_cfg cleanup, so it asks too
        self.ctl.calls.clear()
        res = self.bridge.save_settings({"mask_uid": False}, False)
        self.assertEqual(res["error"]["code"], "confirmation_required")
        self.assertEqual(self.ctl.calls, [])
        # turning auto-clean off is not destructive and does not ask
        self.ctl.cleanup_result = {"ran": True, "ok": True, "removed_count": 0, "skipped": True}
        self.ctl.calls.clear()
        res = self.bridge.save_settings({"auto_cleanup": False}, False)
        self.assertTrue(res["ok"], res)
        self.assertIn("自动清理已关闭，现有旧截图不会被删除。", res["notices"])
        self.assertNotIn("旧截图已按新策略检查，无需清理。", res["notices"])
        # a non-shot change never asks
        self.ctl.calls.clear()
        res = self.bridge.save_settings({"language": "zh"}, False)
        self.assertTrue(res["ok"])
        self.assertEqual(res["changed"], ["language"])
        self.assertEqual(len(self.ctl.calls), 1)

    def test_cleanup_zero_and_failure_notices(self):
        self.ctl.cleanup_result = {"ran": True, "ok": True, "removed_count": 0, "skipped": False}
        res = self.bridge.save_settings({"keep_days": 8}, True)
        self.assertTrue(res["ok"])
        self.assertIn("旧截图已按新策略检查，无需清理。", res["notices"])
        self.ctl.cleanup_result = {"ran": True, "ok": False, "removed_count": 0, "skipped": False}
        res = self.bridge.save_settings({"keep_days": 9}, True)
        self.assertTrue(res["ok"])
        self.assertIn("截图清理未能完成，请查看日志。", res["notices"])
        self.assertEqual(res["cleanup"], {"ran": True, "ok": False, "removed_count": 0, "skipped": False})
        # hostile cleanup payload is bounded
        self.ctl.cleanup_result = {"ran": True, "ok": True, "removed_count": "999999999", "skipped": False}
        res = self.bridge.save_settings({"keep_days": 10}, True)
        self.assertEqual(res["cleanup"]["removed_count"], 0)

    def test_launcher_validation_and_existence(self):
        good = r"D:\Games\SilverPalaceLauncherGlobal.exe"
        res = self.bridge.save_settings({"launcher_exe": "  " + good + "  "}, False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.ctl.values["launcher_exe"], good)
        self.assertIn(("check_launcher", good), self.ctl.calls)
        self.assertIn("启动器设置将在下次启动游戏时使用。", res["notices"])
        # clearing restores auto-detection without querying the filesystem
        self.ctl.calls.clear()
        res = self.bridge.save_settings({"launcher_exe": "   "}, False)
        self.assertTrue(res["ok"])
        self.assertEqual(self.ctl.values["launcher_exe"], "")
        self.assertEqual([c for c in self.ctl.calls if c[0] == "check_launcher"], [])
        # missing file / directory are controller-side errors
        missing = r"D:\Games\Missing.exe"
        self.ctl.check_results[missing] = "launcher_not_found"
        self.ctl.calls.clear()
        res = self.bridge.save_settings({"launcher_exe": missing}, False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "launcher_not_found")
        self.assertEqual(res["error"]["field"], "launcher_exe")
        self.assertEqual(res["error"]["reason"], "launcher_not_found")
        self.assertEqual([c for c in self.ctl.calls if c[0] == "commit"], [])
        folder = r"D:\Games\LauncherFolder.exe"
        self.ctl.check_results[folder] = "launcher_not_file"
        self.assertEqual(self.bridge.save_settings({"launcher_exe": folder}, False)["error"]["code"], "launcher_not_file")
        weird = r"D:\Games\Weird.exe"
        self.ctl.check_results[weird] = "<script>alert(1)</script>"
        res = self.bridge.save_settings({"launcher_exe": weird}, False)
        self.assertEqual(res["error"]["code"], "launcher_check_failed")
        self.assertNotIn("<script>", json.dumps(res, ensure_ascii=False))
        # syntax errors are caught before the controller is consulted
        self.ctl.calls.clear()
        res = self.bridge.save_settings({"launcher_exe": "relative.exe"}, False)
        self.assertEqual(res["error"]["code"], "validation_failed")
        self.assertEqual(self.ctl.calls, [])
        self.ctl.check_error = True
        self.assertEqual(self.bridge.save_settings({"launcher_exe": good}, False)["error"]["code"], "launcher_check_failed")

    def test_persist_error_is_structured_and_localized(self):
        self.ctl.commit_error = "persist_failed"
        res = self.bridge.save_settings({"preview_ms": 700}, False)
        self.assertEqual(res["error"]["code"], "persist_failed")
        self.assertEqual(res["error"]["message"], "写入配置失败，设置未保存。")
        self.assertEqual(self.ctl.values["preview_ms"], 1200)
        self.use_english()
        res = self.bridge.save_settings({"preview_ms": 700}, False)
        self.assertEqual(res["error"]["message"], "Could not write configuration; nothing was saved.")
        self.assertEqual(self.bridge.save_settings({"preview_ms": 250}, False)["error"]["message"],
                         "Preview refresh interval must be between 300 and 2147483647 ms.")
        self.assertEqual(self.bridge.save_settings({"keep_days": 91}, False)["error"]["message"],
                         "Screenshot retention must be between 1 and 90 days.")
        self.assertEqual(self.bridge.save_settings({"launcher_exe": "relative.exe"}, False)["error"]["message"],
                         "Enter an absolute path, for example D:\\Games\\SilverPalaceLauncherGlobal.exe.")
        self.ctl.commit_error = "some_internal_detail"
        res = self.bridge.save_settings({"preview_ms": 800}, False)
        self.assertEqual(res["error"]["code"], "save_failed")
        self.assertNotIn("some_internal_detail", json.dumps(res, ensure_ascii=False))
        self.ctl.commit_error = None
        self.assertTrue(self.bridge.save_settings({"preview_ms": 800}, False)["ok"])

    def test_choose_launcher_errors_and_actions(self):
        self.ctl.choose_results = ["D:\\Games\\Chosen.exe", None]
        res = self.bridge.choose_launcher("  D:\\Games\\old.exe  ")
        self.assertEqual(res, {"ok": True, "cancelled": False, "path": "D:\\Games\\Chosen.exe"})
        self.assertIn(("choose_launcher", "D:\\Games\\old.exe"), self.ctl.calls)
        self.assertEqual(self.bridge.choose_launcher(""), {"ok": True, "cancelled": True, "path": None})
        self.assertEqual(self.bridge.choose_launcher(12)["error"]["code"], "invalid_argument")
        self.ctl.calls.clear()
        self.assertEqual(self.bridge.choose_launcher("x" * 5000)["error"]["code"], "invalid_argument")
        self.assertEqual(self.ctl.calls, [])
        self.ctl.choose_error = True
        self.assertEqual(self.bridge.choose_launcher("")["error"]["code"], "dialog_failed")

        for kind in ws.OPEN_KINDS:
            self.assertEqual(self.bridge.open_directory(kind), {"ok": True})
        self.assertEqual([c[1] for c in self.ctl.calls if c[0] == "open_directory"], list(ws.OPEN_KINDS))
        n = len(self.ctl.calls)
        for bad in ("", "..", "C:\\Windows", "root/", None, 4):
            self.assertEqual(self.bridge.open_directory(bad)["error"]["code"], "invalid_argument")
        self.assertEqual(len(self.ctl.calls), n)
        self.ctl.open_error = "path_missing"
        self.assertEqual(self.bridge.open_directory("shots")["error"]["code"], "path_missing")
        self.ctl.open_error = "weird"
        self.assertEqual(self.bridge.open_directory("shots")["error"]["code"], "open_dir_failed")

        self.assertEqual(self.bridge.launch_game(), {"ok": True, "accepted": True})
        self.ctl.launch_error = "busy"
        self.assertEqual(self.bridge.launch_game()["error"]["code"], "busy")
        self.ctl.launch_error = "launch_failed"
        self.assertEqual(self.bridge.launch_game()["error"]["code"], "launch_failed")
        self.ctl.launch_error = "something_else"
        self.assertEqual(self.bridge.launch_game()["error"]["code"], "launch_failed")

    def test_static_assets_reference_only_translated_keys(self):
        with io.open(os.path.join(ROOT, "web", "settings.html"), encoding="utf-8") as fh:
            html = fh.read()
        with io.open(os.path.join(ROOT, "web", "settings.js"), encoding="utf-8") as fh:
            js = fh.read()
        keys = set()
        for attr in ("data-i18n", "data-i18n-placeholder", "data-i18n-aria-label", "data-i18n-title"):
            for match in re.finditer(attr + r'="([^"]*)"', html):
                keys.add(match.group(1))
        for match in re.finditer(r"(?<![A-Za-z0-9_])t\('((?:[^'\\]|\\.)*)'", js):
            raw = match.group(1).replace("\\'", "'").replace("\\\\", "\\")
            keys.add(raw)
        missing = sorted(k for k in keys if k not in ws.SETTINGS_EN)
        self.assertEqual(missing, [])
        self.assertGreater(len(keys), 70, "round-2 copy reduction removed redundant helper strings; key coverage still spans the whole page")
        for key in keys:
            # every referenced key resolves in both languages without falling back to itself
            self.assertIn(key, self.bridge.get_snapshot()["labels"])
            self.use_english()
            self.assertNotEqual(self.bridge.get_snapshot()["labels"][key], "")
            os.environ["SP_UI_LANG"] = "zh"
            i18n.set_language("zh")


# --------------------------------------------------------------------------- #
# Native adapter against a fake host + temp config tree
# --------------------------------------------------------------------------- #

class FakeWidget:
    def __init__(self, value=None):
        self.blocked = False
        self._blocked_stack = []
        self.value = value

    def blockSignals(self, flag):
        old = self.blocked
        self.blocked = bool(flag)
        return old

    def isBlocked(self):
        return self.blocked


class FakeSelect(FakeWidget):
    def __init__(self, values):
        super().__init__(values[0])
        self.values = list(values)

    def findData(self, value):
        try:
            return self.values.index(value)
        except ValueError:
            return -1

    def setCurrentIndex(self, index):
        self.value = self.values[index]

    def currentData(self):
        return self.value


class FakeCheck(FakeWidget):
    def __init__(self, checked):
        super().__init__(bool(checked))

    def checked(self):
        return self.value

    def setChecked(self, flag):
        self.value = bool(flag)

    def isChecked(self):
        return self.value


class FakeText(FakeWidget):
    def setText(self, text):
        self.value = str(text)

    def text(self):
        return self.value


class FakeSpin(FakeWidget):
    def __init__(self, value):
        super().__init__(int(value))

    def setValue(self, value):
        self.value = int(value)

    def value(self):
        return self.value


class FakeTimer:
    def __init__(self, interval=1200):
        self.interval = interval
        self.started = []

    def start(self, ms):
        self.interval = ms
        self.started.append(ms)


class FakeStatus(FakeText):
    def __init__(self):
        super().__init__("")


class FakeConfigModule:
    """Temp-dir config writer with optional failure injection."""

    def __init__(self, root):
        self.ROOT = root
        self.path = os.path.join(root, "config.json")
        self.fail = False
        self.save_calls = 0

    def save(self, cfg):
        self.save_calls += 1
        if self.fail:
            raise OSError("synthetic disk full")
        with io.open(self.path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)

    def written(self):
        with io.open(self.path, encoding="utf-8") as fh:
            return json.load(fh)


class FakeHost:
    def __init__(self, root):
        self.cfg = {
            "ui": {"language": "auto", "auto_minimize": True, "preview_ms": 1200},
            "launch": {"launcher_exe": "", "extra_args": ""},
            "shots": {"auto_cleanup": True, "keep_days": 7, "mask_uid": True},
            "daily": {"untouched": True},
            "other": [1, 2, 3],
        }
        self.cb_language = FakeSelect(["auto", "zh", "en"])
        self.chk_min = FakeCheck(True)
        self.ed_preview = FakeText("1200")
        self.ed_launcher = FakeText("")
        self.ed_launch_args = FakeText("")
        self.chk_shots = FakeCheck(True)
        self.sp_shot_days = FakeSpin(7)
        self.chk_mask_uid = FakeCheck(True)
        self.t_preview = FakeTimer(1200)
        self.status = FakeStatus()
        self.logs = []
        self.busy = False
        self.launched = 0
        self.root = root

    def log(self, message, level="info"):
        self.logs.append((level, message))

    def _log_any(self, *parts, **_kwargs):
        self.logs.append(("info", " ".join(str(p) for p in parts)))

    def do_launch_game(self):
        self.launched += 1


class AdapterTests(IsolatedLanguage):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_settings_unit_")
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        for name in ("shots", "logs", "templates"):
            os.makedirs(os.path.join(self.root, name), exist_ok=True)
        self.host = FakeHost(self.root)
        self.cfgmod = FakeConfigModule(self.root)
        self.cleanup_calls = []
        self.cleanup_result = {"removed_count": 2}

        def cleanup(cfg=None, log=None):
            self.cleanup_calls.append({"cfg": _json_copy(cfg), "log": callable(log)})
            if not (cfg or {}).get("shots", {}).get("auto_cleanup", True):
                return {"skip": True, "removed_count": 0}
            return dict(self.cleanup_result)

        self.opened = []
        self.ctl = ws.MainWindowSettingsController(
            self.host, config_module=self.cfgmod, cleanup=cleanup,
            open_path=self.opened.append)
        self.bridge = ws.SettingsWebBridge(self.ctl)

    def test_adapter_snapshot(self):
        snap = self.bridge.get_snapshot()
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["settings"], ws.DEFAULTS)
        self.assertEqual(snap["paths"]["root"], self.root)
        self.assertEqual(snap["paths"]["config"], "config.json")
        self.assertEqual(snap["paths"]["shots"], "shots\\")
        self.assertEqual(snap["paths"]["logs"], "logs\\")
        self.assertEqual(snap["paths"]["templates"], "templates\\")

    def test_full_save_persists_side_effects_and_syncs_widgets(self):
        patch = {
            "language": "en", "auto_minimize": False, "preview_ms": 500,
            "keep_days": 14, "mask_uid": False, "extra_args": "  --foo bar  ",
        }
        self.assertFalse(self.bridge.save_settings(patch, False)["ok"])
        self.assertEqual(self.cfgmod.save_calls, 0)
        self.assertEqual(self.cleanup_calls, [])
        self.assertEqual(self.host.t_preview.started, [])
        self.assertEqual(self.host.status.value, "")

        res = self.bridge.save_settings(patch, True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["changed"], ["language", "auto_minimize", "preview_ms", "extra_args", "keep_days", "mask_uid"])
        self.assertTrue(res["restart_required"])
        self.assertEqual(res["cleanup"], {"ran": True, "ok": True, "removed_count": 2, "skipped": False})
        self.assertIn("已按新策略清理 2 张旧截图。", res["notices"])
        self.assertEqual(self.cfgmod.save_calls, 1)
        on_disk = self.cfgmod.written()
        self.assertEqual(on_disk, self.host.cfg)
        self.assertEqual(on_disk["ui"], {"language": "en", "auto_minimize": False, "preview_ms": 500})
        self.assertEqual(on_disk["launch"], {"launcher_exe": "", "extra_args": "--foo bar"})
        self.assertEqual(on_disk["shots"], {"auto_cleanup": True, "keep_days": 14, "mask_uid": False})
        self.assertEqual(on_disk["daily"], {"untouched": True})
        self.assertEqual(on_disk["other"], [1, 2, 3])
        # side effects
        self.assertEqual(self.host.t_preview.started, [500])
        self.assertEqual(len(self.cleanup_calls), 1)
        self.assertTrue(self.cleanup_calls[0]["log"])
        self.assertEqual(self.cleanup_calls[0]["cfg"]["shots"]["keep_days"], 14)
        self.assertIn(("ok", "已清理 2 张旧截图"), self.host.logs)
        self.assertIn("重启后生效 / Restart to apply", self.host.status.value)
        self.assertTrue(any("重启助手后生效" in msg for _lv, msg in self.host.logs))
        self.assertTrue(any("--foo bar" in msg for _lv, msg in self.host.logs))
        # legacy widgets reflect saved values and their signals are restored
        self.assertEqual(self.host.cb_language.currentData(), "en")
        self.assertIs(self.host.chk_min.checked(), False)
        self.assertEqual(self.host.ed_preview.text(), "500")
        self.assertEqual(self.host.ed_launcher.text(), "")
        self.assertEqual(self.host.ed_launch_args.text(), "--foo bar")
        self.assertIs(self.host.chk_shots.checked(), True)
        self.assertEqual(self.host.sp_shot_days.value, 14)
        self.assertIs(self.host.chk_mask_uid.checked(), False)
        for widget in (self.host.cb_language, self.host.chk_min, self.host.ed_preview,
                       self.host.ed_launcher, self.host.ed_launch_args, self.host.chk_shots,
                       self.host.sp_shot_days, self.host.chk_mask_uid):
            self.assertFalse(widget.blocked)
        # snapshot is read back from the real cfg shape
        snap = self.bridge.get_snapshot()["settings"]
        self.assertEqual(snap["preview_ms"], 500)
        self.assertEqual(snap["keep_days"], 14)
        self.assertIs(snap["mask_uid"], False)
        # runtime labels stay Chinese until a real restart
        self.assertEqual(self.bridge.get_snapshot()["language"], "zh")

    def test_persist_failure_rolls_back_memory_widgets_timer_and_cleanup(self):
        before = _json_copy(self.host.cfg)
        self.cfgmod.fail = True
        res = self.bridge.save_settings({"preview_ms": 700, "keep_days": 21, "launcher_exe": ""}, True)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "persist_failed")
        self.assertEqual(self.host.cfg, before)
        self.assertEqual(self.host.ed_preview.text(), "1200")
        self.assertEqual(self.host.sp_shot_days.value, 7)
        self.assertEqual(self.host.t_preview.started, [])
        self.assertEqual(self.cleanup_calls, [])
        self.assertEqual(self.bridge.get_snapshot()["settings"]["preview_ms"], 1200)
        self.assertFalse(os.path.exists(self.cfgmod.path))
        # recover
        self.cfgmod.fail = False
        res = self.bridge.save_settings({"preview_ms": 700}, False)
        self.assertTrue(res["ok"])
        self.assertEqual(self.cfgmod.written()["ui"]["preview_ms"], 700)
        self.assertEqual(self.host.t_preview.started, [700])

    def test_auto_cleanup_off_skips_deletion_and_reports_scope(self):
        res = self.bridge.save_settings({"auto_cleanup": False}, False)
        self.assertTrue(res["ok"], res)
        self.assertIn("自动清理已关闭，现有旧截图不会被删除。", res["notices"])
        self.assertNotIn("旧截图已按新策略检查，无需清理。", res["notices"])
        # existing on_shots_cfg still calls auto_cleanup; the module returns skip when off
        self.assertEqual(len(self.cleanup_calls), 1)
        self.assertIs(self.cfgmod.written()["shots"]["auto_cleanup"], False)
        self.assertIs(self.host.chk_shots.checked(), False)

    def test_cleanup_exception_still_saves_and_warns(self):
        def boom(cfg=None, log=None):
            raise RuntimeError("synthetic cleanup failure")
        self.ctl._cleanup = boom
        res = self.bridge.save_settings({"keep_days": 10}, True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["cleanup"], {"ran": True, "ok": False, "removed_count": 0, "skipped": False})
        self.assertIn("截图清理未能完成，请查看日志。", res["notices"])
        self.assertEqual(self.cfgmod.written()["shots"]["keep_days"], 10)
        self.assertTrue(any(lv == "warn" and "截图清理执行失败" in msg for lv, msg in self.host.logs))

    def test_launcher_path_file_checks_and_browse_mediator(self):
        exe = os.path.join(self.root, "SilverPalaceLauncherGlobal.exe")
        with open(exe, "wb") as fh:
            fh.write(b"MZ")
        # relative / non-exe rejected before touching the filesystem
        res = self.bridge.save_settings({"launcher_exe": "SilverPalaceLauncherGlobal.exe"}, False)
        self.assertEqual(res["error"]["reason"], "not_absolute")
        res = self.bridge.save_settings({"launcher_exe": os.path.join(self.root, "missing.exe")}, False)
        self.assertEqual(res["error"]["code"], "launcher_not_found")
        res = self.bridge.save_settings({"launcher_exe": self.root + ".exe"}, False)
        self.assertEqual(res["error"]["code"], "launcher_not_found")
        folder_exe = os.path.join(self.root, "folder.exe")
        os.makedirs(folder_exe, exist_ok=True)
        res = self.bridge.save_settings({"launcher_exe": folder_exe}, False)
        self.assertEqual(res["error"]["code"], "launcher_not_file")
        self.assertEqual(self.cfgmod.save_calls, 0)
        # real temp file accepted, normalized and written
        res = self.bridge.save_settings({"launcher_exe": "  " + exe + "  "}, False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.cfgmod.written()["launch"]["launcher_exe"], exe)
        self.assertEqual(self.host.ed_launcher.text(), exe)
        self.assertIn("启动器设置将在下次启动游戏时使用。", res["notices"])
        # native dialog is a mediator; choosing only returns a path, does not save
        chosen = os.path.join(self.root, "Chosen.exe")
        with open(chosen, "wb") as fh:
            fh.write(b"MZ")
        saves_before = self.cfgmod.save_calls
        with mock.patch("PySide6.QtWidgets.QFileDialog.getOpenFileName",
                        return_value=(chosen, "Executable (*.exe)")) as picker:
            res = self.bridge.choose_launcher(exe)
        self.assertEqual(res, {"ok": True, "cancelled": False, "path": chosen})
        self.assertEqual(self.cfgmod.save_calls, saves_before)
        args, _kwargs = picker.call_args
        self.assertIs(args[0], self.host)
        self.assertEqual(args[2], self.root)
        self.assertIn("SilverPalaceLauncherGlobal.exe", args[1])
        with mock.patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=("", "")):
            self.assertEqual(self.bridge.choose_launcher(""), {"ok": True, "cancelled": True, "path": None})
        self.assertEqual(self.cfgmod.save_calls, saves_before)
        # clearing back to auto-detect is allowed and saved
        res = self.bridge.save_settings({"launcher_exe": ""}, False)
        self.assertTrue(res["ok"])
        self.assertEqual(self.cfgmod.written()["launch"]["launcher_exe"], "")

    def test_open_directories_are_fixed_whitelist(self):
        for kind, leaf in (("root", ""), ("shots", "shots"), ("logs", "logs"), ("templates", "templates")):
            self.assertEqual(self.bridge.open_directory(kind), {"ok": True})
            self.assertEqual(os.path.normcase(self.opened[-1]), os.path.normcase(os.path.normpath(os.path.join(self.root, leaf))))
        self.assertEqual(len(self.opened), 4)
        self.assertEqual(self.bridge.open_directory(r"C:\Windows")["error"]["code"], "invalid_argument")
        self.assertEqual(len(self.opened), 4)
        os.rmdir(os.path.join(self.root, "templates"))
        self.assertEqual(self.bridge.open_directory("templates")["error"]["code"], "path_missing")
        self.ctl._open_path = mock.Mock(side_effect=OSError("no shell"))
        self.assertEqual(self.bridge.open_directory("root")["error"]["code"], "open_dir_failed")

    def test_launch_game_delegates_and_reports_busy(self):
        self.host.busy = True
        res = self.bridge.launch_game()
        self.assertEqual(res["error"]["code"], "busy")
        self.assertEqual(self.host.launched, 0)
        self.host.busy = False
        self.assertEqual(self.bridge.launch_game(), {"ok": True, "accepted": True})
        self.assertEqual(self.host.launched, 1)

        def explode():
            raise RuntimeError("synthetic launch failure")
        self.host.do_launch_game = explode
        self.assertEqual(self.bridge.launch_game()["error"]["code"], "launch_failed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
