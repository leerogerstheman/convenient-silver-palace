"""Qt bridge/runtime glue for the local HTML backdrop feature.

Architecture
------------
* ``BackdropService`` lives once per MainWindow instance (attached lazily as
  ``_csp_backdrop_service``).  It owns the bounded Pillow LRU and builds small
  JSON-compatible DTOs for QWebChannel.  No raw ``bytes`` or filesystem
  objects are exposed to JavaScript.
* ``BackdropBridgeMixin`` turns each page's existing private bridge QObject
  into a source of ``get_appearance`` + an ``appearance_changed`` signal while
  preserving the strict "one QWebChannel object per page" rule.
* ``backdrop_service_for`` never writes config.  Persistence stays in
  ``MainWindowSettingsController``/``sc.config``, like the rest of settings.

The image is decoded synchronously on the GUI thread only when first needed.
That is bounded (<=20 MiB file, <=24 MP, <=10k per side) and cached; page
switches, reloads and opacity changes hit the cache and never touch the file.
"""
from __future__ import annotations

import weakref
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

from sc import i18n
from sc import ui_backdrop as ub

__all__ = [
    "BackdropService", "BackdropBridgeMixin", "backdrop_service_for",
    "appearance_validation_message", "appearance_error_dto",
]


def _lang() -> str:
    try:
        return "en" if i18n.current() == "en" else "zh"
    except Exception:
        return "zh"


class BackdropService:
    """One bounded image cache per CSP window; safe to share across pages."""

    def __init__(self, host: Any = None):
        self._host = host
        self.cache = ub.BackdropCache()
        self._subscribers: list[weakref.ref] = []

    # -- state -------------------------------------------------------------
    def settings(self) -> dict[str, Any]:
        host = self._host
        cfg = getattr(host, "cfg", None) if host is not None else None
        ui = cfg.get("ui") if isinstance(cfg, dict) else None
        return ub.normalize_loaded(ui)

    def _state_for(self, settings: dict[str, Any]) -> dict[str, Any]:
        lang = _lang()
        bg = settings["background_image"]
        if not bg:
            return ub.inactive_runtime(settings, lang=lang)
        try:
            image = self.cache.get_or_prepare(bg)
        except ub.BackdropError as exc:
            return ub.inactive_runtime(settings, exc, lang=lang)
        except Exception:
            # Boundary: never expose an exception string/stack or path to JS.
            return ub.inactive_runtime(settings, ub.BackdropError("internal_error"), lang=lang)
        return ub.runtime_from_settings(settings, image)

    def runtime_state(self) -> dict[str, Any]:
        """Saved state. Invalid persisted paths safely become inactive default."""
        return self._state_for(self.settings())

    def prepare_settings(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Resolve a validated preview/save candidate. Raises BackdropError."""
        s = ub.normalize_loaded(settings)
        if not s["background_image"]:
            return ub.inactive_runtime(s, lang=_lang())
        image = self.cache.get_or_prepare(s["background_image"])
        return ub.runtime_from_settings(s, image)

    def validate_candidate(self, patch: Any) -> dict[str, Any]:
        """Strictly validate a candidate merged onto the saved appearance."""
        return ub.validate_patch(patch, base=self.settings())

    # -- change fan-out ----------------------------------------------------
    def subscribe(self, bridge: "BackdropBridgeMixin") -> None:
        self._subscribers = [ref for ref in self._subscribers if ref() is not None]
        if not any(ref() is bridge for ref in self._subscribers):
            try:
                self._subscribers.append(weakref.ref(bridge))
            except TypeError:
                pass

    def broadcast(self) -> None:
        """Tell already-created page bridges to pull the new saved state."""
        alive: list[weakref.ref] = []
        for ref in list(self._subscribers):
            bridge = ref()
            if bridge is None:
                continue
            alive.append(ref)
            try:
                bridge.appearance_changed.emit()
            except RuntimeError:
                # Underlying C++ object was deleted between navigation frames.
                continue
            except Exception:
                continue
        self._subscribers = alive

    def cache_info(self) -> dict[str, int]:
        return self.cache.info()


def backdrop_service_for(host: Any) -> BackdropService:
    """Return the lazy shared service for a MainWindow-like host."""
    if host is None:
        return BackdropService(None)
    service = getattr(host, "_csp_backdrop_service", None)
    if isinstance(service, BackdropService):
        return service
    service = BackdropService(host)
    try:
        setattr(host, "_csp_backdrop_service", service)
    except Exception:
        pass
    return service


class BackdropBridgeMixin(QObject):
    """Mixed into the six page-private QWebChannel objects.

    Subclasses already call ``super().__init__(parent)``.  The only new JS
    surface is the read-only ``get_appearance`` slot plus a no-argument
    ``appearance_changed`` signal.  The DTO contains a basename and a validated
    bounded data URL, never the full path.
    """

    appearance_changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._csp_backdrop_service: BackdropService | None = None

    def _csp_backdrop(self) -> BackdropService:
        if self._csp_backdrop_service is None:
            # Adapter controllers created by web_pages already know their host.
            getter = getattr(getattr(self, "_controller", None), "get_backdrop_service", None)
            service = None
            if callable(getter):
                try:
                    service = getter()
                except Exception:
                    service = None
            if not isinstance(service, BackdropService):
                service = backdrop_service_for(self.parent())
            self._csp_backdrop_service = service
            self._csp_backdrop_service.subscribe(self)
        return self._csp_backdrop_service

    @Slot(result="QVariant")
    def get_appearance(self):
        try:
            return self._csp_backdrop().runtime_state()
        except Exception:
            return ub.inactive_runtime(error=ub.BackdropError("internal_error"), lang=_lang())


def appearance_validation_message(exc: ub.BackdropValidationError) -> str:
    lang = _lang()
    field = exc.field or ""
    reason = exc.reason
    if lang == "en":
        if field == "background_image":
            if reason == "too_long":
                return "The image path is too long."
            if reason == "invalid_characters":
                return "The image path contains invalid control characters."
            return "Invalid image path."
        if field in ub.OPACITY_FIELDS:
            return "Opacity values must be numbers between 0 and 1."
        if field in ("background_fit", "background_position"):
            return "Invalid background layout option."
        if reason == "unknown_field":
            return "The appearance request contains an unknown field."
        return "Invalid appearance settings."
    if field == "background_image":
        if reason == "too_long":
            return "图片路径过长。"
        if reason == "invalid_characters":
            return "图片路径包含无效的控制字符。"
        return "图片路径格式无效。"
    if field in ub.OPACITY_FIELDS:
        return "不透明度必须是 0–1 之间的数字。"
    if field in ("background_fit", "background_position"):
        return "背景布局选项无效。"
    if reason == "unknown_field":
        return "外观请求包含未知设置项。"
    return "背景外观设置无效。"


def appearance_error_dto(exc: BaseException) -> dict[str, Any]:
    """Convert a safe failure to a structured bridge error DTO."""
    lang = _lang()
    if isinstance(exc, ub.BackdropError):
        err: dict[str, Any] = {
            "code": exc.code,
            "field": "background_image",
            "message": exc.localized(lang),
        }
        if exc.filename:
            err["filename"] = exc.filename
        return {"ok": False, "error": err}
    if isinstance(exc, ub.BackdropValidationError):
        err = {
            "code": "invalid_argument",
            "field": exc.field or "appearance",
            "reason": exc.reason,
            "message": appearance_validation_message(exc),
        }
        return {"ok": False, "error": err}
    return {"ok": False, "error": {
        "code": "internal_error", "field": "appearance",
        "message": ub.error_message("internal_error", lang),
    }}
