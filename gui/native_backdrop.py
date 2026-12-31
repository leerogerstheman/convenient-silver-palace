# -*- coding: utf-8 -*-
"""Native Qt backdrop service for the default six-page window.

This is the non-Web sibling of :mod:`gui.web_backdrop`: it reuses the same
``sc.ui_backdrop`` validation, safety bounds, error messages and persisted
``ui.background_*`` keys, but returns raw RGBA decoded off the GUI thread and
handed to a native painter instead of a QWebChannel data URL.

Nothing here logs or returns a filesystem path in an error.  The full path is
only kept in the user's local ``config.json`` / settings form, exactly like
the existing optional HTML frontend.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field, replace
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QImage

from sc import config as _config_module
from sc import i18n
from sc import ui_backdrop as ub

__all__ = [
    "NATIVE_CACHE_MAX_BYTES", "NATIVE_CACHE_MAX_ENTRIES", "target_rect",
    "NativeBackdropRuntime", "NativeBackdropService", "backdrop_service",
]

#: Decoded previews are sized for typical 4K/150%-2x native windows without
#: keeping full 24 MP phone originals resident.  The shared source gates in
#: sc.ui_backdrop still cap input at 20 MiB / 24 MP / 10k px per side.
NATIVE_MAX_EDGE = ub.NATIVE_MAX_EDGE
NATIVE_CACHE_MAX_ENTRIES = 3
NATIVE_CACHE_MAX_BYTES = 96 * 1024 * 1024


def target_rect(src_w: int, src_h: int, view_w: int, view_h: int, *,
                fit: str = "cover", position: str = "center") -> tuple[float, float, float, float]:
    """Return ``(x, y, w, h)`` for drawing a source raster in a viewport.

    Pure geometry shared by painting and offline tests.  ``cover`` scales both
    axes by the larger ratio (crop overflow), ``contain`` by the smaller ratio
    (letterbox); the five anchors match the optional Web frontend's
    ``object-position`` values.  Never upscales beyond what the fit requires.
    """
    try:
        sw, sh, vw, vh = int(src_w), int(src_h), int(view_w), int(view_h)
    except (TypeError, ValueError):
        return (0.0, 0.0, 0.0, 0.0)
    if sw <= 0 or sh <= 0 or vw <= 0 or vh <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    fit = fit if fit in ub.ALLOWED_FITS else "cover"
    position = position if position in ub.ALLOWED_POSITIONS else "center"
    sx, sy = vw / float(sw), vh / float(sh)
    scale = max(sx, sy) if fit == "cover" else min(sx, sy)
    dw, dh = sw * scale, sh * scale
    if position == "left":
        x = 0.0
    elif position == "right":
        x = vw - dw
    else:
        x = (vw - dw) / 2.0
    if position == "top":
        y = 0.0
    elif position == "bottom":
        y = vh - dh
    else:
        y = (vh - dh) / 2.0
    return (x, y, dw, dh)


@dataclass
class _NativeAsset:
    """Decoded, already-downscaled picture kept in bounded memory only."""
    image: QImage = field(repr=False)
    width: int
    height: int
    source_width: int
    source_height: int
    filename: str
    source_format: str
    byte_size: int


@dataclass(frozen=True)
class NativeBackdropRuntime:
    """Immutable view of one visible (or saved) appearance state.

    The QImage itself is intentionally ``repr=False``; callers that only need
    render data use :meth:`as_public`.
    """
    active: bool = False
    status: str = "inactive"          # inactive | loading | ready | error
    settings: dict = field(default_factory=dict)
    asset: _NativeAsset | None = field(default=None, repr=False, compare=False)
    error: dict | None = None
    key: tuple | None = field(default=None, repr=False, compare=False)

    @property
    def filename(self) -> str:
        return self.asset.filename if self.asset is not None else ""

    @property
    def width(self) -> int:
        return self.asset.width if self.asset is not None else 0

    @property
    def height(self) -> int:
        return self.asset.height if self.asset is not None else 0

    @property
    def source_width(self) -> int:
        return self.asset.source_width if self.asset is not None else 0

    @property
    def source_height(self) -> int:
        return self.asset.source_height if self.asset is not None else 0

    @property
    def source_format(self) -> str:
        return self.asset.source_format if self.asset is not None else ""

    def as_public(self) -> dict[str, Any]:
        """Path-free metadata safe for logs/tests/UI labels."""
        a = self.asset
        return {
            "active": bool(self.active and a is not None),
            "status": self.status,
            "filename": a.filename if a else "",
            "width": a.width if a else 0,
            "height": a.height if a else 0,
            "source_width": a.source_width if a else 0,
            "source_height": a.source_height if a else 0,
            "source_format": a.source_format if a else "",
            "encoded_bytes": a.byte_size if a else 0,
            "error": dict(self.error) if self.error else None,
        }


class _TaskSignals(QObject):
    finished = Signal(int, str, object, object, object)


class _RasterTask(QRunnable):
    """Decode one already-normalised candidate on a worker thread."""

    def __init__(self, generation: int, purpose: str, settings: dict, key: tuple):
        super().__init__()
        self.setAutoDelete(True)
        self.generation = generation
        self.purpose = purpose
        self.settings = settings
        self.key = key
        self.signals = _TaskSignals()

    def run(self):  # noqa: D401 - QRunnable API
        raster = None
        error = None
        try:
            raster = ub.prepare_raster(self.settings.get("background_image", ""),
                                       max_edge=NATIVE_MAX_EDGE)
        except ub.BackdropError as exc:
            error = exc
        except Exception:  # noqa: BLE001 - never leak raw exceptions/paths
            error = ub.BackdropError("internal_error")
        try:
            self.signals.finished.emit(self.generation, self.purpose, self.settings, raster, error)
        except RuntimeError:
            pass


def _lang() -> str:
    try:
        return "en" if i18n.current() == "en" else "zh"
    except Exception:
        return "zh"


def _error_dict(exc: ub.BackdropError) -> dict[str, Any]:
    lang = _lang()
    out: dict[str, Any] = {"code": exc.code, "field": "background_image",
                           "message": exc.localized(lang)}
    if exc.filename:
        out["filename"] = exc.filename
    return out


def _validation_error(exc: ub.BackdropValidationError) -> dict[str, Any]:
    lang = _lang()
    field = exc.field or ""
    reason = exc.reason
    if lang == "en":
        if field == "background_image":
            if reason == "too_long":
                msg = "The image path is too long."
            elif reason == "invalid_characters":
                msg = "The image path contains invalid control characters."
            else:
                msg = "Invalid image path."
        elif field in ub.OPACITY_FIELDS:
            msg = "Opacity values must be numbers between 0 and 1."
        elif field in ("background_fit", "background_position"):
            msg = "Invalid background layout option."
        elif reason == "unknown_field":
            msg = "The appearance request contains an unknown field."
        else:
            msg = "Invalid appearance settings."
    else:
        if field == "background_image":
            if reason == "too_long":
                msg = "图片路径过长。"
            elif reason == "invalid_characters":
                msg = "图片路径包含无效的控制字符。"
            else:
                msg = "图片路径格式无效。"
        elif field in ub.OPACITY_FIELDS:
            msg = "不透明度必须是 0–1 之间的数字。"
        elif field in ("background_fit", "background_position"):
            msg = "背景布局选项无效。"
        elif reason == "unknown_field":
            msg = "外观请求包含未知设置项。"
        else:
            msg = "背景外观设置无效。"
    return {"code": "invalid_argument", "field": field or "appearance",
            "reason": reason, "message": msg}


def _persist_error_dict() -> dict[str, Any]:
    if _lang() == "en":
        msg = "Could not save appearance settings. The last saved appearance is still active."
    else:
        msg = "外观设置保存失败，当前仍为上次保存的设置；请检查配置文件是否可写。"
    return {"code": "persist_failed", "field": "appearance", "message": msg}


def backdrop_service(host: Any) -> "NativeBackdropService":
    """Return the one native appearance service attached to *host*."""
    svc = getattr(host, "native_backdrop", None)
    if isinstance(svc, NativeBackdropService):
        return svc
    svc = NativeBackdropService(host, parent=host if isinstance(host, QObject) else None)
    try:
        setattr(host, "native_backdrop", svc)
    except Exception:
        pass
    return svc


class NativeBackdropService(QObject):
    """Per-window native appearance state machine (saved + draft preview).

    * Saved state is read from ``host.cfg["ui"]`` through ``normalize_loaded``.
    * Preview is a non-persistent draft; an invalid preview keeps the last
      valid visible state and reports a safe error.
    * Save validates and decodes before calling ``config.save``; a decode or
      disk failure rolls the visible state back to the last saved runtime.
    * Decode runs in a private one-thread pool; stale generations are ignored.
    """
    changed = Signal()
    save_finished = Signal(object)

    def __init__(self, host: Any, parent: QObject | None = None, *,
                 config_module: Any = None, max_edge: int = NATIVE_MAX_EDGE,
                 cache_max_entries: int = NATIVE_CACHE_MAX_ENTRIES,
                 cache_max_bytes: int = NATIVE_CACHE_MAX_BYTES):
        super().__init__(parent)
        self._host = host
        self._config = config_module or _config_module
        self._max_edge = max(1, min(int(max_edge), NATIVE_MAX_EDGE))
        self._cache_max_entries = max(1, int(cache_max_entries))
        self._cache_max_bytes = max(1, int(cache_max_bytes))
        self._cache: "OrderedDict[tuple, _NativeAsset]" = OrderedDict()
        self._cache_bytes = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._cache_evictions = 0
        self._closed = False
        self._generation = 0
        self._loading = False
        self._pending_purpose: str | None = None
        self._pending_key: tuple | None = None
        self._pending_settings: dict | None = None
        self._pending_task: _RasterTask | None = None
        self._preview_error: dict | None = None
        self._mode = "saved"
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._saved: dict[str, Any] = ub.normalize_loaded(self._host_ui())
        self._saved_runtime = NativeBackdropRuntime(settings=dict(self._saved))
        self._visible = self._saved_runtime
        self.reload_saved(emit=False)

    # ------------------------------------------------------------------ state
    def _host_cfg(self) -> Any:
        return getattr(self._host, "cfg", None)

    def _host_ui(self) -> Any:
        cfg = self._host_cfg()
        return cfg.get("ui") if isinstance(cfg, dict) else None

    def settings(self) -> dict[str, Any]:
        """Saved appearance, safely normalised from ``host.cfg['ui']``."""
        return ub.normalize_loaded(self._host_ui())

    def saved_runtime(self) -> NativeBackdropRuntime:
        return self._saved_runtime

    def visible_runtime(self) -> NativeBackdropRuntime:
        return self._visible

    def visible_settings(self) -> dict[str, Any]:
        return dict(self._visible.settings)

    def visible_image(self) -> QImage | None:
        a = self._visible.asset
        return a.image if (self._visible.active and a is not None) else None

    def is_active(self) -> bool:
        return bool(self._visible.active and self._visible.asset is not None)

    def is_loading(self) -> bool:
        return self._loading

    def mode(self) -> str:
        return self._mode

    def last_error(self) -> dict | None:
        if self._preview_error is not None:
            return dict(self._preview_error)
        if self._visible.error is not None:
            return dict(self._visible.error)
        return None

    def cache_info(self) -> dict[str, int]:
        return {"entries": len(self._cache), "bytes": self._cache_bytes,
                "max_entries": self._cache_max_entries, "max_bytes": self._cache_max_bytes,
                "hits": self._cache_hits, "misses": self._cache_misses,
                "evictions": self._cache_evictions}

    # ------------------------------------------------------------------ cache
    def _key_for(self, path: str) -> tuple:
        return (ub.source_key(path), self._max_edge)

    def _cache_get(self, key: tuple) -> _NativeAsset | None:
        asset = self._cache.get(key)
        if asset is None:
            self._cache_misses += 1
            return None
        self._cache_hits += 1
        self._cache.move_to_end(key)
        return asset

    def _cache_put(self, key: tuple, asset: _NativeAsset) -> None:
        old = self._cache.pop(key, None)
        if old is not None:
            self._cache_bytes -= old.byte_size
        self._cache[key] = asset
        self._cache_bytes += asset.byte_size
        while self._cache and (len(self._cache) > self._cache_max_entries
                               or self._cache_bytes > self._cache_max_bytes):
            _k, dropped = self._cache.popitem(last=False)
            self._cache_bytes -= dropped.byte_size
            self._cache_evictions += 1

    # ------------------------------------------------------------------ load
    def _emit_changed(self) -> None:
        if not self._closed:
            self.changed.emit()

    def _cancel_pending(self) -> None:
        self._generation += 1
        self._loading = False
        self._pending_purpose = None
        self._pending_key = None
        self._pending_settings = None
        self._pending_task = None

    def _start_task(self, settings: dict, purpose: str, key: tuple) -> None:
        self._generation += 1
        gen = self._generation
        self._loading = True
        self._pending_purpose = purpose
        self._pending_key = key
        self._pending_settings = dict(settings)
        task = _RasterTask(gen, purpose, dict(settings), key)
        task.signals.finished.connect(self._on_task_finished)
        self._pending_task = task
        self._pool.start(task)

    def _inactive(self, settings: dict, status: str = "inactive", error: dict | None = None) -> NativeBackdropRuntime:
        return NativeBackdropRuntime(active=False, status=status, settings=dict(settings), error=error)

    def _active(self, settings: dict, asset: _NativeAsset, status: str = "ready",
                key: tuple | None = None) -> NativeBackdropRuntime:
        return NativeBackdropRuntime(active=True, status=status, settings=dict(settings),
                                     asset=asset, key=key)

    def reload_saved(self, *, emit: bool = True) -> None:
        """Re-read saved ``ui.background_*`` (e.g. after a Web-side save)."""
        if self._closed:
            return
        self._cancel_pending()
        self._preview_error = None
        self._mode = "saved"
        saved = self.settings()
        self._saved = dict(saved)
        path = saved["background_image"]
        if not path:
            rt = self._inactive(saved)
            self._saved_runtime = rt
            self._visible = rt
            if emit:
                self._emit_changed()
            return
        try:
            key = self._key_for(path)
        except ub.BackdropError as exc:
            rt = self._inactive(saved, "error", _error_dict(exc))
            self._saved_runtime = rt
            self._visible = rt
            if emit:
                self._emit_changed()
            return
        asset = self._cache_get(key)
        if asset is not None:
            rt = self._active(saved, asset, key=key)
            self._saved_runtime = rt
            self._visible = rt
            if emit:
                self._emit_changed()
            return
        loading = self._inactive(saved, "loading")
        self._saved_runtime = loading
        self._visible = loading
        if emit:
            self._emit_changed()
        self._start_task(saved, "saved", key)

    # ------------------------------------------------------------------ preview
    def preview(self, draft: Any) -> dict | None:
        """Apply a non-persistent draft; return a synchronous error DTO or None.

        Asynchronous outcomes arrive through ``changed`` / ``last_error()``.
        On any failure the previously visible valid picture stays in place.
        """
        if self._closed:
            return {"code": "unavailable", "field": "appearance",
                    "message": "Appearance settings are unavailable."}
        try:
            clean = ub.validate_patch(draft, base=self.settings())
        except ub.BackdropValidationError as exc:
            err = _validation_error(exc)
            self._cancel_pending()
            self._preview_error = err
            self._mode = "preview"
            self._emit_changed()
            return dict(err)
        path = clean["background_image"]
        self._mode = "preview"
        if not path:
            self._cancel_pending()
            self._preview_error = None
            self._visible = self._inactive(clean)
            self._emit_changed()
            return None
        try:
            key = self._key_for(path)
        except ub.BackdropError as exc:
            err = _error_dict(exc)
            self._cancel_pending()
            self._preview_error = err
            self._emit_changed()
            return dict(err)

        # Same source as the currently visible valid picture: only compositing
        # settings changed (opacity / fit / anchor ...) -> no re-read/re-decode.
        if (self._visible.active and self._visible.asset is not None
                and self._visible.key == key):
            self._cancel_pending()
            self._preview_error = None
            self._visible = replace(self._visible, settings=dict(clean), status="ready", error=None)
            self._emit_changed()
            return None

        # Same source already being decoded: keep one task and update the
        # settings that will be applied when it completes.
        if self._loading and self._pending_key == key and self._pending_purpose == "preview":
            self._pending_settings = dict(clean)
            self._preview_error = None
            self._emit_changed()
            return None

        asset = self._cache_get(key)
        if asset is not None:
            self._cancel_pending()
            self._preview_error = None
            self._visible = self._active(clean, asset, key=key)
            self._emit_changed()
            return None
        self._preview_error = None
        self._start_task(clean, "preview", key)
        self._emit_changed()
        return None

    def revert_preview(self) -> None:
        """Cancel a draft/preview and show the last saved runtime again."""
        if self._closed:
            return
        self._cancel_pending()
        self._preview_error = None
        self._mode = "saved"
        if self._saved_runtime.status == "loading":
            # Initial saved decode was superseded by a preview: restart it.
            self.reload_saved(emit=False)
            self._emit_changed()
            return
        self._visible = self._saved_runtime
        self._emit_changed()

    # ------------------------------------------------------------------ save
    def save(self, draft: Any) -> None:
        """Validate/decode then persist; result arrives via ``save_finished``.

        Synchronous validation/key failures and cache hits emit
        ``save_finished`` before this method returns.  A real decode or disk
        write completes asynchronously on the GUI thread.
        """
        if self._closed:
            return
        try:
            clean = ub.validate_patch(draft, base=self.settings())
        except ub.BackdropValidationError as exc:
            err = _validation_error(exc)
            self._cancel_pending()
            self._preview_error = err
            self._emit_changed()
            self.save_finished.emit({"ok": False, "error": dict(err)})
            return
        path = clean["background_image"]
        if not path:
            self._finish_save(clean, None, None)
            return
        try:
            key = self._key_for(path)
        except ub.BackdropError as exc:
            err = _error_dict(exc)
            self._cancel_pending()
            self._rollback_to_saved(err)
            self._emit_changed()
            self.save_finished.emit({"ok": False, "error": dict(err)})
            return
        if (self._visible.active and self._visible.asset is not None
                and self._visible.key == key):
            self._finish_save(clean, self._visible.asset, key)
            return
        asset = self._cache_get(key)
        if asset is not None:
            self._finish_save(clean, asset, key)
            return
        if self._loading and self._pending_key == key and self._pending_purpose in ("preview", "saved", "save"):
            # Upgrade the in-flight load of the same bytes to a save; it will
            # persist only after decoding succeeds.
            self._pending_purpose = "save"
            self._pending_settings = dict(clean)
            self._preview_error = None
            self._emit_changed()
            return
        self._preview_error = None
        self._start_task(clean, "save", key)
        self._emit_changed()

    def _rollback_to_saved(self, error: dict | None) -> None:
        self._mode = "saved"
        self._preview_error = error
        self._visible = self._saved_runtime

    def _finish_save(self, clean: dict, asset: _NativeAsset | None,
                     key: tuple | None = None) -> None:
        """Persist on the GUI thread only after the candidate is known valid."""
        self._cancel_pending()
        try:
            ub.commit_ui_settings(self._host_cfg(), dict(clean), self._config.save)
        except Exception:
            err = _persist_error_dict()
            self._rollback_to_saved(err)
            self._emit_changed()
            self.save_finished.emit({"ok": False, "error": dict(err)})
            return
        runtime = self._active(clean, asset, key=key) if asset is not None else self._inactive(clean)
        self._saved = dict(clean)
        self._saved_runtime = runtime
        self._visible = runtime
        self._mode = "saved"
        self._preview_error = None
        # Already-created optional HTML pages pull fresh data-url DTOs.
        web = getattr(self._host, "_csp_backdrop_service", None)
        if web is not None and hasattr(web, "broadcast"):
            try:
                web.broadcast()
            except Exception:
                pass
        try:
            log = getattr(self._host, "log", None)
            if callable(log):
                log(i18n.tr("界面外观设置已保存并应用。"), "ok")
        except Exception:
            pass
        self._emit_changed()
        self.save_finished.emit({"ok": True, "settings": dict(clean), "active": bool(runtime.active)})

    # ------------------------------------------------------------------ worker result
    @Slot(int, str, object, object, object)
    def _on_task_finished(self, generation: int, purpose: str, settings: dict,
                          raster: Any, exc: Any) -> None:
        if self._closed or generation != self._generation:
            return
        task_key = self._pending_key
        self._loading = False
        self._pending_task = None
        self._pending_purpose = None
        self._pending_key = None
        self._pending_settings = None
        key = None
        error: dict | None = None
        asset: _NativeAsset | None = None
        if exc is None and raster is not None:
            try:
                qimg = QImage(raster.rgba, raster.width, raster.height, raster.width * 4,
                              QImage.Format.Format_RGBA8888)
                if qimg.isNull():
                    raise ValueError("null image")
                owned = qimg.copy()
                if owned.isNull() or owned.width() != raster.width or owned.height() != raster.height:
                    raise ValueError("copy failed")
                asset = _NativeAsset(
                    image=owned, width=int(raster.width), height=int(raster.height),
                    source_width=int(raster.source_width), source_height=int(raster.source_height),
                    filename=str(raster.filename), source_format=str(raster.source_format),
                    byte_size=int(owned.width()) * int(owned.height()) * 4,
                )
            except Exception:
                error = _error_dict(ub.BackdropError("internal_error", filename=str(getattr(raster, "filename", "") or "")))
        else:
            if isinstance(exc, ub.BackdropError):
                error = _error_dict(exc)
            else:
                error = _error_dict(ub.BackdropError("internal_error"))
        if error is not None or asset is None:
            error = error or _error_dict(ub.BackdropError("internal_error"))
            if purpose == "saved":
                self._saved_runtime = self._inactive(settings, "error", error)
                self._visible = self._saved_runtime
                self._emit_changed()
            elif purpose == "preview":
                # Keep the previously visible valid picture/settings.
                self._preview_error = error
                self._emit_changed()
            elif purpose == "save":
                self._rollback_to_saved(error)
                self._emit_changed()
                self.save_finished.emit({"ok": False, "error": dict(error)})
            return
        # Stat again after decoding: cache only when the file identity is
        # unchanged, mirroring the Web BackdropCache rule.  The one request
        # still receives its already-validated, safe image either way.
        try:
            fresh_key = self._key_for(settings.get("background_image", ""))
        except ub.BackdropError:
            fresh_key = None
        key = task_key
        if key is not None and fresh_key == task_key:
            self._cache_put(key, asset)
        if purpose == "saved":
            self._saved_runtime = self._active(settings, asset, key=key)
            self._visible = self._saved_runtime
            self._mode = "saved"
            self._preview_error = None
            self._emit_changed()
        elif purpose == "preview":
            self._visible = self._active(settings, asset, key=key)
            self._mode = "preview"
            self._preview_error = None
            self._emit_changed()
        elif purpose == "save":
            self._finish_save(dict(settings), asset, key)

    # ------------------------------------------------------------------ lifecycle
    def shutdown(self) -> None:
        """Stop accepting results; running Pillow work is bounded by its input caps."""
        if self._closed:
            return
        self._closed = True
        self._cancel_pending()
        try:
            self._pool.clear()
            self._pool.waitForDone(300)
        except Exception:
            pass
