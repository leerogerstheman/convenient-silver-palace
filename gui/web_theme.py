"""Per-window appearance theme (黑夜 dark / 白天 light) for the local CSP web UI.

This module is an *additive* bridge.  It does not import QtWebEngine or any
page host: ``gui.web_host`` / ``gui.web_gacha_host`` /
``gui.web_independent_host`` opt in with two lines, and the browser side is
``web/csp_theme.js``.

Configuration
-------------
The persisted key is ``config["ui"]["theme"]`` with exactly two values:
``"dark"`` (default, the original Moonlit Salon) and ``"light"`` (Daylight
Salon).  Missing or unrecognised stored values fall back to dark on read and
are never written back implicitly.  A change is written through the same
``sc.config.save`` path the Settings page already uses; only the single key is
touched, so unsaved draft values in the Settings page are never overwritten by
this controller.

Channel contract (registered on each page's existing QWebChannel as the
additional object ``cspTheme``)::

    get_theme() -> {"ok": true, "theme": "dark"|"light", "themes": [...]}
    set_theme(theme) -> {"ok": true, "theme": "..."}
                      | {"ok": false, "error": {"code": "invalid_argument"|"persist_failed"}}
    signal themeChanged(theme: str)   # every open page follows immediately

The object exposes two whitelisted slots and one read-only notification
signal.  No config dict, path, logger or arbitrary Python object crosses the
channel; errors are structured codes only.
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, Signal, Slot

THEME_DARK = "dark"
THEME_LIGHT = "light"
THEMES = (THEME_DARK, THEME_LIGHT)
DEFAULT_THEME = THEME_DARK
THEME_OBJECT_NAME = "cspTheme"
THEME_CONFIG_SECTION = "ui"
THEME_CONFIG_KEY = "theme"

# Background of the native QWebEnginePage until the first paint arrives.
HOST_BACKGROUND = {THEME_DARK: "#0a0d12", THEME_LIGHT: "#f1ede4"}

# Shared, page-independent appearance assets (served by every page host).
THEME_COMMON_FILES = {
    "csp_theme.css": "text/css; charset=utf-8",
    "csp_theme.js": "text/javascript; charset=utf-8",
}

# The six pages that have a generated Daylight override stylesheet.
THEME_PAGES = ("overview", "daily", "gacha", "logs", "settings", "independent")


def theme_files(page: str | None = None) -> dict[str, str]:
    """Return the whitelist entries a page host must add for theming.

    ``page`` adds that page's generated Daylight stylesheet.  Passing None
    returns only the common shared assets.
    """
    out = dict(THEME_COMMON_FILES)
    if page is not None:
        if page not in THEME_PAGES:
            raise ValueError("unknown themed page: %r" % (page,))
        out["csp_theme_light_%s.css" % page] = "text/css; charset=utf-8"
    return out


def normalize_theme(value: Any) -> str:
    """Coerce a stored/foreign value to the safe two-state theme."""
    return value if value in THEMES else DEFAULT_THEME


def theme_from_config(cfg: Any) -> str:
    if not isinstance(cfg, dict):
        return DEFAULT_THEME
    ui = cfg.get(THEME_CONFIG_SECTION)
    if not isinstance(ui, dict):
        return DEFAULT_THEME
    return normalize_theme(ui.get(THEME_CONFIG_KEY))


def _error(code: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code}}


class ThemeController(QObject):
    """Authoritative theme state for one window, persisted through ``save``.

    ``cfg`` is the live MainWindow config dict (mutated in place like the rest
    of CSP).  ``save`` is called with that dict and must raise on failure.  If
    ``save`` is None the controller is session-only (used by isolated demos and
    by hosts constructed without a real window); toggling still works but is
    not written anywhere.
    """

    changed = Signal(str)

    def __init__(self, cfg: dict | None = None, save: Callable[[dict], Any] | None = None, parent: QObject | None = None,
                 *, default: str = DEFAULT_THEME):
        super().__init__(parent)
        self._cfg: dict = cfg if isinstance(cfg, dict) else {}
        self._save = save
        self._theme = normalize_theme(default) if not self._cfg else theme_from_config(self._cfg)

    @property
    def session_only(self) -> bool:
        return self._save is None

    def current(self) -> str:
        return self._theme

    def set_theme(self, theme: Any) -> dict[str, Any]:
        if not isinstance(theme, str) or theme not in THEMES:
            return _error("invalid_argument")
        if theme == self._theme:
            return {"ok": True, "theme": theme}
        if self._save is None:
            # Session-only fallback: keep the live UI usable, never touch disk.
            self._theme = theme
            self.changed.emit(theme)
            return {"ok": True, "theme": theme}

        created_ui = False
        ui = self._cfg.get(THEME_CONFIG_SECTION)
        if not isinstance(ui, dict):
            ui = {}
            self._cfg[THEME_CONFIG_SECTION] = ui
            created_ui = True
        had_key = THEME_CONFIG_KEY in ui
        previous_raw = ui.get(THEME_CONFIG_KEY)
        ui[THEME_CONFIG_KEY] = theme
        try:
            self._save(self._cfg)
        except Exception:
            # In-memory config must never claim a value that did not reach disk.
            if had_key:
                ui[THEME_CONFIG_KEY] = previous_raw
            else:
                ui.pop(THEME_CONFIG_KEY, None)
            if created_ui and not ui:
                self._cfg.pop(THEME_CONFIG_SECTION, None)
            return _error("persist_failed")
        self._theme = theme
        self.changed.emit(theme)
        return {"ok": True, "theme": theme}


class ThemeBridge(QObject):
    """Tiny QWebChannel object exposing the two whitelisted theme slots."""

    themeChanged = Signal(str)

    def __init__(self, controller: ThemeController, parent: QObject | None = None):
        super().__init__(parent)
        self._controller = controller
        controller.changed.connect(self._relay)

    def _relay(self, theme: str) -> None:
        try:
            self.themeChanged.emit(theme)
        except Exception:
            pass

    @Slot(result="QVariant")
    def get_theme(self):
        return {"ok": True, "theme": self._controller.current(), "themes": list(THEMES)}

    @Slot("QVariant", result="QVariant")
    def set_theme(self, theme):
        return self._controller.set_theme(theme)


def theme_controller_for(window: Any, *, config_module: Any = None, owner: QObject | None = None) -> ThemeController:
    """Return (creating once) the shared controller attached to ``window``.

    Real windows expose ``.cfg`` and go through ``sc.config.save``.  Windows
    without a config dict still get a session-only controller so the switch is
    never dead UI in tests/previews.
    """
    context = window if window is not None else owner
    existing = getattr(context, "_csp_theme_controller", None)
    if isinstance(existing, ThemeController):
        return existing
    cfg = getattr(window, "cfg", None) if window is not None else None
    parent = context if isinstance(context, QObject) else None
    if isinstance(cfg, dict):
        if config_module is None:
            from sc import config as config_module  # local import: no I/O at module import
        save = getattr(config_module, "save", None)
        controller = ThemeController(cfg, save if callable(save) else None, parent)
    else:
        controller = ThemeController({}, None, parent)
    if context is not None:
        try:
            setattr(context, "_csp_theme_controller", controller)
        except Exception:
            pass
    return controller


def attach_theme(channel: Any, owner: QObject | None = None, window: Any = None, *,
                 config_module: Any = None, controller: ThemeController | None = None) -> ThemeController:
    """Create the controller/bridge for a host and register ``cspTheme``.

    Call this immediately before registering the page's own bridge on
    ``channel`` (a QWebChannel).  The page bridge stays the only object that
    can touch business state; ``cspTheme`` can only read/switch the theme.
    """
    if controller is None:
        controller = theme_controller_for(window, config_module=config_module, owner=owner)
    bridge = ThemeBridge(controller, owner)
    channel.registerObject(THEME_OBJECT_NAME, bridge)
    if owner is not None:
        try:
            setattr(owner, "_csp_theme_controller_ref", controller)
            setattr(owner, "_csp_theme_bridge", bridge)
        except Exception:
            pass
    return controller


def themed_entry(entry: str, theme: str) -> str:
    """Relative csp:// path with the initial theme hint used for flash-free boot."""
    return "%s?theme=%s" % (entry, normalize_theme(theme))


__all__ = [
    "THEME_DARK", "THEME_LIGHT", "THEMES", "DEFAULT_THEME", "THEME_OBJECT_NAME",
    "THEME_CONFIG_SECTION", "THEME_CONFIG_KEY", "HOST_BACKGROUND", "THEME_COMMON_FILES",
    "THEME_PAGES", "theme_files", "normalize_theme", "theme_from_config", "ThemeController",
    "ThemeBridge", "theme_controller_for", "attach_theme", "themed_entry",
]
