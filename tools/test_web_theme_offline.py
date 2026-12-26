# -*- coding: utf-8 -*-
"""Offline unit tests for the Daylight / Moonlit theme controller (no WebEngine).

Only synthetic dicts/temp files are used; the real user config is never touched.
Run from the CSP root with any PySide6 (QtCore-only) interpreter:
    python -X utf8 tools/test_web_theme_offline.py
"""
import copy
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject  # noqa: E402

from gui.web_theme import (  # noqa: E402
    DEFAULT_THEME, HOST_BACKGROUND, THEME_COMMON_FILES, THEME_DARK, THEME_LIGHT, THEME_OBJECT_NAME,
    THEME_PAGES, THEMES, ThemeBridge, ThemeController, attach_theme, normalize_theme, theme_controller_for,
    theme_files, theme_from_config, themed_entry,
)


def _app():
    return QCoreApplication.instance() or QCoreApplication([])


class ThemeFilesAndReading(unittest.TestCase):
    def test_theme_files_are_exact_per_page_whitelists(self):
        self.assertEqual(theme_files(), dict(THEME_COMMON_FILES))
        self.assertEqual(set(theme_files()), {"csp_theme.css", "csp_theme.js"})
        for page in THEME_PAGES:
            files = theme_files(page)
            self.assertEqual(set(files), {"csp_theme.css", "csp_theme.js", "csp_theme_light_%s.css" % page})
            self.assertEqual(files["csp_theme.css"], "text/css; charset=utf-8")
            self.assertEqual(files["csp_theme.js"], "text/javascript; charset=utf-8")
        self.assertEqual(THEME_PAGES, ("overview", "daily", "gacha", "logs", "settings", "independent"))
        with self.assertRaises(ValueError):
            theme_files("unknown_page")
        with self.assertRaises(ValueError):
            theme_files("../logs")

    def test_normalize_and_config_read_never_raise_or_write(self):
        self.assertEqual(THEMES, ("dark", "light"))
        self.assertEqual(DEFAULT_THEME, "dark")
        self.assertEqual(normalize_theme("light"), "light")
        self.assertEqual(normalize_theme("dark"), "dark")
        for bad in (None, "", "system", "LIGHT", 0, [], {}, "auto"):
            self.assertEqual(normalize_theme(bad), "dark", repr(bad))
        self.assertEqual(theme_from_config(None), "dark")
        self.assertEqual(theme_from_config({}), "dark")
        self.assertEqual(theme_from_config({"ui": None}), "dark")
        self.assertEqual(theme_from_config({"ui": ["light"]}), "dark")
        cfg = {"ui": {"theme": "neon", "language": "en"}}
        before = copy.deepcopy(cfg)
        self.assertEqual(theme_from_config(cfg), "dark")
        self.assertEqual(cfg, before, "reading an unknown stored value must not rewrite the config")
        self.assertEqual(theme_from_config({"ui": {"theme": "light"}}), "light")

    def test_host_background_and_boot_hint(self):
        self.assertEqual(HOST_BACKGROUND, {"dark": "#0a0d12", "light": "#f1ede4"})
        self.assertEqual(THEME_OBJECT_NAME, "cspTheme")
        self.assertEqual(themed_entry("overview.html", "light"), "overview.html?theme=light")
        self.assertEqual(themed_entry("daily.html", "dark"), "daily.html?theme=dark")
        self.assertEqual(themed_entry("logs.html", "bogus"), "logs.html?theme=dark")
        self.assertEqual(themed_entry("gacha.html", None), "gacha.html?theme=dark")


class ThemePersistence(unittest.TestCase):
    def setUp(self):
        _app()
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_theme_unit_")
        self.path = os.path.join(self.tmp.name, "config.json")
        self.writes = []
        self.fail = {"on": False}

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, cfg):
        if self.fail["on"]:
            raise OSError("synthetic disk full")
        self.writes.append(copy.deepcopy(cfg))
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def disk(self):
        with open(self.path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_invalid_idempotent_and_valid_switches(self):
        cfg = {"ui": {"theme": "dark", "language": "en"}, "shots": {"auto_cleanup": False}, "extra": [1, 2]}
        ctrl = ThemeController(cfg, self.save, None)
        seen = []
        ctrl.changed.connect(seen.append)
        self.assertEqual(ctrl.current(), "dark")
        self.assertFalse(ctrl.session_only)

        for bad in ("system", "auto", "", "LIGHT", None, 1, [], {}):
            self.assertEqual(ctrl.set_theme(bad), {"ok": False, "error": {"code": "invalid_argument"}}, repr(bad))
        self.assertEqual(self.writes, [], "invalid values must never reach save()")
        self.assertEqual(seen, [])
        self.assertEqual(ctrl.current(), "dark")
        self.assertEqual(cfg["ui"]["theme"], "dark")

        self.assertEqual(ctrl.set_theme("dark"), {"ok": True, "theme": "dark"})
        self.assertEqual(self.writes, [], "setting the already-active theme is a no-op")
        self.assertEqual(seen, [])

        self.assertEqual(ctrl.set_theme("light"), {"ok": True, "theme": "light"})
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(seen, ["light"])
        self.assertEqual(ctrl.current(), "light")
        self.assertEqual(cfg["ui"], {"theme": "light", "language": "en"})
        self.assertEqual(cfg["shots"], {"auto_cleanup": False})
        self.assertEqual(cfg["extra"], [1, 2])
        self.assertEqual(self.disk(), cfg)

        self.assertEqual(ctrl.set_theme("dark"), {"ok": True, "theme": "dark"})
        self.assertEqual(len(self.writes), 2)
        self.assertEqual(seen, ["light", "dark"])
        self.assertEqual(self.disk()["ui"]["theme"], "dark")
        self.assertEqual(self.disk()["shots"], {"auto_cleanup": False})

    def test_persist_failure_rolls_back_memory_and_emits_nothing(self):
        cfg = {"ui": {"theme": "dark", "language": "zh"}, "x": {"y": 1}}
        before = copy.deepcopy(cfg)
        ctrl = ThemeController(cfg, self.save, None)
        seen = []
        ctrl.changed.connect(seen.append)
        self.fail["on"] = True
        self.assertEqual(ctrl.set_theme("light"), {"ok": False, "error": {"code": "persist_failed"}})
        self.assertEqual(ctrl.current(), "dark")
        self.assertEqual(cfg, before)
        self.assertEqual(seen, [])
        self.assertFalse(os.path.exists(self.path))
        # Recovery afterwards still works through the same controller.
        self.fail["on"] = False
        self.assertEqual(ctrl.set_theme("light"), {"ok": True, "theme": "light"})
        self.assertEqual(self.disk()["ui"]["theme"], "light")
        self.assertEqual(seen, ["light"])

    def test_failure_when_key_and_section_were_absent_leaves_config_untouched(self):
        cfg = {"other": {"keep": True}}
        before = copy.deepcopy(cfg)
        ctrl = ThemeController(cfg, self.save, None)
        self.fail["on"] = True
        self.assertEqual(ctrl.set_theme("light"), {"ok": False, "error": {"code": "persist_failed"}})
        self.assertEqual(cfg, before, "a newly created ui/theme must be removed again on failure")
        self.assertNotIn("ui", cfg)
        self.assertEqual(ctrl.current(), "dark")

        cfg2 = {"ui": {"language": "en"}}
        ctrl2 = ThemeController(cfg2, self.save, None)
        self.fail["on"] = True
        self.assertEqual(ctrl2.set_theme("light"), {"ok": False, "error": {"code": "persist_failed"}})
        self.assertEqual(cfg2, {"ui": {"language": "en"}})
        self.assertNotIn("theme", cfg2["ui"])
        self.assertEqual(ctrl2.current(), "dark")

    def test_session_only_fallback_never_writes_disk(self):
        cfg = {"ui": {}}
        before = copy.deepcopy(cfg)
        ctrl = ThemeController(cfg, None, None)
        self.assertTrue(ctrl.session_only)
        seen = []
        ctrl.changed.connect(seen.append)
        self.assertEqual(ctrl.set_theme("light"), {"ok": True, "theme": "light"})
        self.assertEqual(ctrl.current(), "light")
        self.assertEqual(seen, ["light"])
        self.assertEqual(cfg, before)
        self.assertEqual(ctrl.set_theme("nope"), {"ok": False, "error": {"code": "invalid_argument"}})


class ThemeBridgeAndWindowWiring(unittest.TestCase):
    def setUp(self):
        _app()
        self.tmp = tempfile.TemporaryDirectory(prefix="csp_theme_bridge_")
        self.path = os.path.join(self.tmp.name, "config.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_bridge_exposes_only_get_set_and_relays_changes(self):
        cfg = {"ui": {"theme": "dark"}}
        ctrl = ThemeController(cfg, None, None)
        bridge = ThemeBridge(ctrl)
        public = {n for n in dir(bridge) if not n.startswith("_") and n not in dir(object)}
        self.assertTrue({"get_theme", "set_theme", "themeChanged"}.issubset(public))
        for forbidden in ("cfg", "config", "save", "current", "setTheme", "run", "window"):
            self.assertNotIn(forbidden, public)
        got = bridge.get_theme()
        self.assertEqual(got, {"ok": True, "theme": "dark", "themes": ["dark", "light"]})
        relayed = []
        bridge.themeChanged.connect(relayed.append)
        self.assertEqual(bridge.set_theme("system"), {"ok": False, "error": {"code": "invalid_argument"}})
        self.assertEqual(relayed, [])
        self.assertEqual(bridge.set_theme("light"), {"ok": True, "theme": "light"})
        self.assertEqual(bridge.get_theme()["theme"], "light")
        self.assertEqual(relayed, ["light"])

    def test_window_shares_one_controller_and_attach_registers_cspTheme(self):
        class FakeWindow:
            pass

        w = FakeWindow()
        w.cfg = {"ui": {"theme": "light"}}
        fake_config = types.SimpleNamespace(save=lambda cfg: None)
        c1 = theme_controller_for(w, config_module=fake_config)
        c2 = theme_controller_for(w, config_module=fake_config)
        self.assertIs(c1, c2)
        self.assertIsInstance(c1, ThemeController)
        self.assertEqual(c1.current(), "light")
        self.assertIs(getattr(w, "_csp_theme_controller", None), c1)
        self.assertFalse(c1.session_only)

        class FakeChannel:
            def __init__(self):
                self.registered = {}

            def registerObject(self, name, obj):
                self.registered[name] = obj

        channel = FakeChannel()
        owner = QObject()  # real owners are host QObjects
        ctrl = ThemeController({"ui": {}}, None, None)
        returned = attach_theme(channel, owner, w, controller=ctrl)
        self.assertIs(returned, ctrl)
        self.assertEqual(list(channel.registered), ["cspTheme"])
        self.assertIsInstance(channel.registered["cspTheme"], ThemeBridge)
        self.assertIs(channel.registered["cspTheme"]._controller, ctrl)
        self.assertIs(getattr(owner, "_csp_theme_bridge", None), channel.registered["cspTheme"])

        # No window/cfg => session-only controller; never dead UI and never disk I/O.
        orphan = theme_controller_for(None)
        self.assertTrue(orphan.session_only)
        self.assertEqual(orphan.current(), "dark")


if __name__ == "__main__":
    unittest.main(verbosity=2)