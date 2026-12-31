"""Safe, local-only raster backdrop support for the CSP HTML front end.

This module is deliberately free of Qt and of UI code.  It owns:

* the persisted appearance defaults / strict validation for renderer input;
* bounded local-file reading, format sniffing and Pillow decoding;
* downscaling and re-encoding to a small in-memory data URL;
* a tiny bounded LRU cache keyed by path + mtime_ns + byte size.

The renderer never receives a filesystem path for display: runtime DTOs only
carry a basename, image dimensions and a validated data URL.  The full path is
only exposed back to the local settings form that the user typed it into.

Nothing here logs.  Error messages include only a bounded basename, never the
directory or file contents.
"""
from __future__ import annotations

import base64
import io
import math
import os
import re
import stat
import warnings
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Callable
from pathlib import Path
from typing import Any

try:  # Pillow is already a project dependency; importing here keeps failure local.
    from PIL import Image, ImageFile, ImageOps, UnidentifiedImageError, features as pil_features
except Exception as exc:  # pragma: no cover - exercised only on broken installs
    Image = None  # type: ignore[assignment]
    _PIL_IMPORT_ERROR = exc
else:
    _PIL_IMPORT_ERROR = None

# --------------------------------------------------------------------------- #
# Public limits / persisted defaults
# --------------------------------------------------------------------------- #

MAX_PATH_CHARS = 4096
MAX_FILE_BYTES = 20 * 1024 * 1024          # compressed input on disk
MAX_SOURCE_PIXELS = 24_000_000             # decoded source raster bound (24 MP)
MAX_SOURCE_SIDE = 10_000                   # also blocks pathological skinny images
MAX_OUTPUT_EDGE = 2560                     # longest edge of the cached preview
MAX_DATA_URL_BYTES = 3_000_000             # one image handed to the renderer
MAX_CACHE_ENTRIES = 4
MAX_CACHE_BYTES = 12_000_000               # sum of cached data URL lengths
MIN_OUTPUT_EDGE = 1280
WEBP_QUALITY = 82

ALLOWED_FORMATS = ("PNG", "JPEG", "WEBP", "BMP")
ALLOWED_EXTENSIONS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
    ".bmp": "BMP",
}
ALLOWED_FITS = ("cover", "contain")
ALLOWED_POSITIONS = ("center", "top", "bottom", "left", "right")
OPACITY_FIELDS = ("background_opacity", "panel_opacity", "scrim_opacity")

# The defaults intentionally preserve today's Moonlit Salon look when
# background_image is empty: the CSS runtime is inert unless active.
BACKDROP_DEFAULTS: dict[str, Any] = {
    "background_image": "",
    "background_opacity": 0.9,
    "panel_opacity": 0.9,
    "scrim_opacity": 0.45,
    "background_fit": "cover",
    "background_position": "center",
}
BACKDROP_FIELDS = tuple(BACKDROP_DEFAULTS)

# --------------------------------------------------------------------------- #
# Errors and localization
# --------------------------------------------------------------------------- #

_ERROR_TEXT: dict[str, dict[str, str]] = {
    "invalid_path": {
        "zh": "图片路径格式无效。请输入本机图片的绝对路径，例如 D:\\Pictures\\background.png。",
        "en": "Invalid image path. Enter an absolute path to a local image, for example D:\\Pictures\\background.png.",
    },
    "not_local": {
        "zh": "只支持本机图片的绝对路径，不接受网址、网络共享或 file:// 地址。",
        "en": "Only absolute paths to local images are supported; URLs, network shares and file:// addresses are not accepted.",
    },
    "not_found": {
        "zh": "找不到背景图片：{name}。请检查文件是否被移动或重命名。",
        "en": "Background image not found: {name}. Check whether the file was moved or renamed.",
    },
    "not_file": {
        "zh": "所选路径不是普通文件：{name}。",
        "en": "The selected path is not a regular file: {name}.",
    },
    "unreadable": {
        "zh": "无法读取背景图片：{name}。请检查文件权限。",
        "en": "Cannot read the background image: {name}. Check the file permissions.",
    },
    "empty_file": {
        "zh": "背景图片文件为空：{name}。",
        "en": "The background image is empty: {name}.",
    },
    "too_large": {
        "zh": "图片文件过大：{name}（{mb} MB），上限为 {limit} MB。",
        "en": "Background image is too large: {name} ({mb} MB). The limit is {limit} MB.",
    },
    "unsupported_format": {
        "zh": "不支持的图片格式：{name}。请选择 PNG、JPG、JPEG、WebP 或 BMP 光栅图片。",
        "en": "Unsupported image format: {name}. Choose a PNG, JPG, JPEG, WebP or BMP raster image.",
    },
    "format_mismatch": {
        "zh": "图片内容与扩展名不一致：{name}。为安全起见已拒绝载入。",
        "en": "The image content does not match its extension: {name}. It was rejected for safety.",
    },
    "too_many_pixels": {
        "zh": "图片像素尺寸过大：{name}。上限为 {mp} 百万像素、单边不超过 {side} 像素。",
        "en": "The image dimensions are too large: {name}. The limit is {mp} megapixels and {side} pixels per side.",
    },
    "decode_failed": {
        "zh": "背景图片已损坏或无法解码：{name}，已回退默认主题。",
        "en": "The background image is damaged or cannot be decoded: {name}. The default theme was restored.",
    },
    "encode_failed": {
        "zh": "无法为背景图片生成安全的预览图：{name}。",
        "en": "Could not create a safe preview for the background image: {name}.",
    },
    "too_large_output": {
        "zh": "处理后的背景图仍超过传输上限：{name}。请换用分辨率更低的图片。",
        "en": "The processed background still exceeds the transfer limit: {name}. Try a lower-resolution image.",
    },
    "internal_error": {
        "zh": "读取背景图片时发生内部错误，已保持默认主题。",
        "en": "An internal error occurred while reading the background image; the default theme is unchanged.",
    },
}


class BackdropError(ValueError):
    """A safe, user-presentable failure. ``str(exc)`` never contains a path."""

    def __init__(self, code: str, *, filename: str = ""):
        self.code = code if code in _ERROR_TEXT else "internal_error"
        self.filename = _safe_basename(filename) if filename else ""
        super().__init__(self.code)

    def localized(self, lang: str = "zh") -> str:
        lang = "en" if str(lang).lower().startswith("en") else "zh"
        template = _ERROR_TEXT[self.code][lang]
        return template.format(
            name=self.filename or ("image" if lang == "en" else "图片"),
            mb=round(MAX_FILE_BYTES / (1024 * 1024), 1),
            limit=round(MAX_FILE_BYTES / (1024 * 1024)),
            mp=MAX_SOURCE_PIXELS // 1_000_000,
            side=MAX_SOURCE_SIDE,
        )


class BackdropValidationError(ValueError):
    """Strict validation failure for a renderer-supplied appearance patch."""

    def __init__(self, field: str | None, reason: str):
        self.field = field
        self.reason = reason
        super().__init__(reason)


def error_message(code: str, lang: str = "zh", *, filename: str = "") -> str:
    return BackdropError(code, filename=filename).localized(lang)


def _safe_basename(path: str, *, limit: int = 96) -> str:
    try:
        name = os.path.basename(str(path).replace("\\", "/").rstrip("/"))
    except Exception:
        name = ""
    name = "".join(ch if (ord(ch) >= 32 and ord(ch) != 127) else "?" for ch in name)
    if len(name) > limit:
        stem, dot, ext = name.rpartition(".")
        keep = max(1, limit - len(ext) - 4)
        name = (stem[:keep] + "…" + ("." + ext if dot else ""))[:limit]
    return name


# --------------------------------------------------------------------------- #
# Config normalization / validation
# --------------------------------------------------------------------------- #

def strip_quotes(text: str) -> str:
    """Match SRA's pasted-path convenience, but only strip one outer pair."""
    value = text.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1].strip()
    return value


def _opacity(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BackdropValidationError(field, "not_number")
    number = float(value)
    if not math.isfinite(number):
        raise BackdropValidationError(field, "not_finite")
    if number < 0.0 or number > 1.0:
        raise BackdropValidationError(field, "out_of_range")
    # A tiny rounding keeps JSON/config readable without defeating 1% UI steps.
    return round(number, 4)


def normalize_loaded(ui: Any) -> dict[str, Any]:
    """Return a safe, fully populated appearance view of an untrusted ui dict.

    Never raises and never mutates its input.  Out-of-range legacy numbers are
    clamped to the same 0..1 range the UI enforces; malformed values fall back
    to their documented default.
    """
    src = ui if isinstance(ui, dict) else {}
    out: dict[str, Any] = {}
    raw_path = src.get("background_image", BACKDROP_DEFAULTS["background_image"])
    if isinstance(raw_path, str):
        path = strip_quotes(raw_path)
        if len(path) > MAX_PATH_CHARS or any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
            path = ""
        out["background_image"] = path
    else:
        out["background_image"] = ""
    for field in OPACITY_FIELDS:
        value = src.get(field, BACKDROP_DEFAULTS[field])
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            out[field] = float(BACKDROP_DEFAULTS[field])
        else:
            out[field] = round(max(0.0, min(1.0, float(value))), 4)
    fit = src.get("background_fit", BACKDROP_DEFAULTS["background_fit"])
    out["background_fit"] = fit if isinstance(fit, str) and fit in ALLOWED_FITS else BACKDROP_DEFAULTS["background_fit"]
    pos = src.get("background_position", BACKDROP_DEFAULTS["background_position"])
    out["background_position"] = pos if isinstance(pos, str) and pos in ALLOWED_POSITIONS else BACKDROP_DEFAULTS["background_position"]
    return {key: out[key] for key in BACKDROP_FIELDS}


def validate_patch(patch: Any, *, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Strictly validate a settings patch and return all six fields.

    Only known appearance keys are accepted; unknown keys and wrong scalar
    types are rejected instead of silently ignored.  ``base`` supplies values
    for omitted fields (defaults: the persisted default state).
    """
    if not isinstance(patch, dict):
        raise BackdropValidationError(None, "invalid_type")
    for key in patch:
        if not isinstance(key, str) or key not in BACKDROP_FIELDS:
            raise BackdropValidationError(None, "unknown_field")
    merged: dict[str, Any] = dict(BACKDROP_DEFAULTS if base is None else normalize_loaded(base))
    merged.update(patch)
    clean: dict[str, Any] = {}
    raw_path = merged.get("background_image")
    if not isinstance(raw_path, str):
        raise BackdropValidationError("background_image", "not_string")
    path = strip_quotes(raw_path)
    if len(path) > MAX_PATH_CHARS:
        raise BackdropValidationError("background_image", "too_long")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        raise BackdropValidationError("background_image", "invalid_characters")
    clean["background_image"] = path
    for field in OPACITY_FIELDS:
        clean[field] = _opacity(merged.get(field), field)
    fit = merged.get("background_fit")
    if not isinstance(fit, str) or fit not in ALLOWED_FITS:
        raise BackdropValidationError("background_fit", "invalid_option")
    clean["background_fit"] = fit
    pos = merged.get("background_position")
    if not isinstance(pos, str) or pos not in ALLOWED_POSITIONS:
        raise BackdropValidationError("background_position", "invalid_option")
    clean["background_position"] = pos
    return {key: clean[key] for key in BACKDROP_FIELDS}


# --------------------------------------------------------------------------- #
# Local raster loading / decoding / encoding
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class PreparedImage:
    data_url: str
    mime: str
    width: int
    height: int
    source_width: int
    source_height: int
    encoded_bytes: int
    source_bytes: int
    filename: str
    source_format: str


@dataclass(frozen=True)
class PreparedRaster:
    """A bounded, safely decoded RGBA raster for in-process native drawing.

    ``rgba`` is raw 8-bit RGBA in top-left row order.  It deliberately has no
    ``repr`` so an accidental log call can never dump picture bytes.
    """
    rgba: bytes = field(repr=False)
    width: int
    height: int
    source_width: int
    source_height: int
    source_bytes: int
    filename: str
    source_format: str


NATIVE_MAX_EDGE = 4096


def sniff_format(head: bytes) -> str | None:
    """Recognise only the supported safe raster signatures by content."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if head.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WEBP"
    if head.startswith(b"BM"):
        return "BMP"
    return None


def _validate_local_text(raw_path: str) -> str:
    text = strip_quotes(str(raw_path))
    if not text:
        return ""
    name = _safe_basename(text)
    if len(text) > MAX_PATH_CHARS or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise BackdropError("invalid_path", filename=name)
    lowered = text.casefold()
    if ("://" in text or lowered.startswith(("http:", "https:", "file:", "data:", "ftp:", "javascript:"))):
        raise BackdropError("not_local", filename=name)
    if os.name == "nt":
        # Drive-absolute local paths only.  UNC, device namespaces and rooted
        # drive-relative paths are refused: they are network/device I/O.
        if text.startswith(("\\\\", "//", "\\?\\", "\\\\.\\")):
            raise BackdropError("not_local", filename=name)
        if not re.match(r"^[A-Za-z]:[\\/]", text):
            raise BackdropError("invalid_path", filename=name)
    else:
        if text.startswith("//") or not text.startswith("/"):
            raise BackdropError("not_local" if text.startswith("//") else "invalid_path", filename=name)
    return text


def _read_bounded(path: str) -> bytes:
    name = _safe_basename(path)
    try:
        st = os.stat(path)
    except FileNotFoundError:
        raise BackdropError("not_found", filename=name) from None
    except PermissionError:
        raise BackdropError("unreadable", filename=name) from None
    except OSError:
        raise BackdropError("unreadable", filename=name) from None
    if not stat.S_ISREG(st.st_mode):
        raise BackdropError("not_file", filename=name)
    if st.st_size > MAX_FILE_BYTES:
        raise BackdropError("too_large", filename=name)
    if st.st_size == 0:
        raise BackdropError("empty_file", filename=name)
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_FILE_BYTES + 1)
    except FileNotFoundError:
        raise BackdropError("not_found", filename=name) from None
    except PermissionError:
        raise BackdropError("unreadable", filename=name) from None
    except OSError:
        raise BackdropError("unreadable", filename=name) from None
    if len(data) > MAX_FILE_BYTES:
        raise BackdropError("too_large", filename=name)
    if not data:
        raise BackdropError("empty_file", filename=name)
    return data


def _encode_webp(image: "Image.Image", quality: int) -> tuple[bytes, str]:
    buf = io.BytesIO()
    if Image is not None and pil_features.check("webp"):
        image.save(buf, format="WEBP", quality=int(quality), method=4)
        return buf.getvalue(), "webp"
    buf = io.BytesIO()
    if image.mode == "RGBA":
        image.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "png"
    image.save(buf, format="JPEG", quality=int(quality), optimize=True, progressive=False)
    return buf.getvalue(), "jpeg"


def _load_working(path: str):
    """Validate, bound, decode and normalise one local raster.

    Returns ``(working_pil_image, safe_basename, actual_format, source_bytes)``.
    The caller owns ``working`` and must close it.  All failures are mapped to
    :class:`BackdropError` with a safe basename only.  This is the single
    decode gate shared by the HTML data-URL path and the native RGBA path, so
    both obey exactly the same allowlist, byte/pixel limits and fallbacks.
    """
    local = _validate_local_text(path)
    if not local:
        raise BackdropError("invalid_path")
    name = _safe_basename(local)
    raw = _read_bounded(local)
    ext_format = ALLOWED_EXTENSIONS.get(Path(local).suffix.casefold())
    if ext_format is None:
        raise BackdropError("unsupported_format", filename=name)
    actual = sniff_format(raw[:16])
    if actual is None:
        raise BackdropError("unsupported_format", filename=name)
    if actual != ext_format:
        raise BackdropError("format_mismatch", filename=name)
    if Image is None or _PIL_IMPORT_ERROR is not None:
        raise BackdropError("internal_error", filename=name)

    previous_truncated = ImageFile.LOAD_TRUNCATED_IMAGES
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("error", category=Image.DecompressionBombWarning)
            try:
                with Image.open(io.BytesIO(raw), formats=[actual]) as opened:
                    if getattr(opened, "format", None) != actual:
                        raise BackdropError("format_mismatch", filename=name)
                    width, height = int(opened.width), int(opened.height)
                    if width <= 0 or height <= 0:
                        raise BackdropError("decode_failed", filename=name)
                    if (width > MAX_SOURCE_SIDE or height > MAX_SOURCE_SIDE
                            or width * height > MAX_SOURCE_PIXELS):
                        raise BackdropError("too_many_pixels", filename=name)
                    # Pillow decodes lazily: load() is where truncation/corruption
                    # and real allocation happen, after the header bounds above.
                    opened.load()
                    try:
                        oriented = ImageOps.exif_transpose(opened)
                    except Exception:
                        oriented = opened
                    working = None
                    try:
                        if oriented.mode in ("RGBA", "LA", "PA", "P"):
                            converted = oriented.convert("RGBA")
                            if converted.getchannel("A").getextrema() == (255, 255):
                                working = converted.convert("RGB")
                                converted.close()
                            else:
                                working = converted
                        elif oriented.mode in ("RGB", "L"):
                            working = oriented.convert("RGB")
                        else:
                            # CMYK / YCbCr / 16-bit etc. are outside the allowed
                            # raster profiles; treat them as non-portable input.
                            raise BackdropError("unsupported_format", filename=name)
                        src_w, src_h = int(working.width), int(working.height)
                        if src_w <= 0 or src_h <= 0:
                            raise BackdropError("decode_failed", filename=name)
                    except BaseException:
                        if working is not None:
                            try:
                                working.close()
                            except Exception:
                                pass
                        raise
                return working, name, actual, len(raw)
            except BackdropError:
                raise
            except (Image.DecompressionBombError, Image.DecompressionBombWarning):
                raise BackdropError("too_many_pixels", filename=name) from None
            except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError):
                raise BackdropError("decode_failed", filename=name) from None
    finally:
        ImageFile.LOAD_TRUNCATED_IMAGES = previous_truncated


def prepare_image(path: str) -> PreparedImage:
    """Read, validate and decode one local image; return a bounded data URL.

    Raises :class:`BackdropError` with a safe localized-ready code for every
    expected failure.  No exception message from Pillow/OS is propagated.
    """
    working, name, actual, source_bytes = _load_working(path)
    try:
        src_w, src_h = int(working.width), int(working.height)
        longest = max(src_w, src_h)
        target_edge = min(MAX_OUTPUT_EDGE, longest)
        encoded = b""
        mime = "webp"
        out_w, out_h = src_w, src_h
        quality_steps = (WEBP_QUALITY, 72, 62)
        # Shrink only when needed to satisfy the data-URL cap.
        for edge in (target_edge, 2048, 1600, MIN_OUTPUT_EDGE):
            if edge > target_edge:
                continue
            candidate = working.copy()
            if longest > edge:
                ratio = edge / float(longest)
                size = (max(1, int(round(src_w * ratio))),
                        max(1, int(round(src_h * ratio))))
                candidate = candidate.resize(size, Image.Resampling.LANCZOS)
            for quality in quality_steps:
                encoded, mime = _encode_webp(candidate, quality)
                out_w, out_h = int(candidate.width), int(candidate.height)
                if len(encoded) * 4 // 3 + 32 <= MAX_DATA_URL_BYTES:
                    break
            candidate.close()
            if encoded and len(encoded) * 4 // 3 + 32 <= MAX_DATA_URL_BYTES:
                break
        else:
            raise BackdropError("too_large_output", filename=name)
        payload = base64.b64encode(encoded).decode("ascii")
        data_url = f"data:image/{mime};base64,{payload}"
        if len(data_url) > MAX_DATA_URL_BYTES:
            raise BackdropError("too_large_output", filename=name)
        return PreparedImage(
            data_url=data_url, mime=mime, width=out_w, height=out_h,
            source_width=src_w, source_height=src_h,
            encoded_bytes=len(encoded), source_bytes=source_bytes,
            filename=name, source_format=actual,
        )
    finally:
        try:
            working.close()
        except Exception:
            pass


def prepare_raster(path: str, *, max_edge: int = NATIVE_MAX_EDGE) -> PreparedRaster:
    """Decode one local raster through the same gate as the HTML frontend.

    Returns bounded raw RGBA for a native Qt painter instead of a browser data
    URL.  Downscale-only (never upscales the source), LANCZOS, EXIF orientation
    applied by the shared gate.  The source pixel cap and byte cap are those
    already enforced by :func:`_load_working`.
    """
    try:
        edge_limit = max(1, min(int(max_edge), NATIVE_MAX_EDGE))
    except (TypeError, ValueError):
        edge_limit = NATIVE_MAX_EDGE
    working, name, actual, source_bytes = _load_working(path)
    try:
        src_w, src_h = int(working.width), int(working.height)
        longest = max(src_w, src_h)
        candidate = working
        if longest > edge_limit:
            ratio = edge_limit / float(longest)
            size = (max(1, int(round(src_w * ratio))),
                    max(1, int(round(src_h * ratio))))
            candidate = working.resize(size, Image.Resampling.LANCZOS)
        try:
            rgba = candidate.convert("RGBA")
            try:
                out_w, out_h = int(rgba.width), int(rgba.height)
                payload = rgba.tobytes("raw", "RGBA")
            finally:
                rgba.close()
        finally:
            if candidate is not working:
                candidate.close()
        if not payload or len(payload) != out_w * out_h * 4:
            raise BackdropError("decode_failed", filename=name)
        return PreparedRaster(
            rgba=payload, width=out_w, height=out_h,
            source_width=src_w, source_height=src_h,
            source_bytes=source_bytes, filename=name, source_format=actual,
        )
    finally:
        try:
            working.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Bounded in-memory LRU cache
# --------------------------------------------------------------------------- #

class BackdropCache:
    """Bounded LRU of prepared data URLs, reusable across page switches."""

    def __init__(self, *, max_entries: int = MAX_CACHE_ENTRIES, max_bytes: int = MAX_CACHE_BYTES):
        self._max_entries = int(max_entries)
        self._max_bytes = int(max_bytes)
        self._entries: "OrderedDict[tuple[str, int, int], PreparedImage]" = OrderedDict()
        self._bytes = 0
        self.hits = 0
        self.misses = 0

    def clear(self) -> None:
        self._entries.clear()
        self._bytes = 0

    def info(self) -> dict[str, int]:
        return {"entries": len(self._entries), "bytes": self._bytes,
                "max_entries": self._max_entries, "max_bytes": self._max_bytes,
                "hits": self.hits, "misses": self.misses}

    def _drop(self, key: tuple[str, int, int]) -> None:
        old = self._entries.pop(key, None)
        if old is not None:
            self._bytes -= len(old.data_url)

    def _evict(self) -> None:
        while self._entries and (len(self._entries) > self._max_entries or self._bytes > self._max_bytes):
            _key, old = self._entries.popitem(last=False)
            self._bytes -= len(old.data_url)

    def get_or_prepare(self, path: str) -> PreparedImage:
        local = _validate_local_text(path)
        if not local:
            raise BackdropError("invalid_path")
        name = _safe_basename(local)
        try:
            st = os.stat(local)
        except FileNotFoundError:
            self._invalidate_path(os.path.normcase(os.path.realpath(local)))
            raise BackdropError("not_found", filename=name) from None
        except OSError:
            raise BackdropError("unreadable", filename=name) from None
        if not stat.S_ISREG(st.st_mode):
            raise BackdropError("not_file", filename=name)
        normalized = os.path.normcase(os.path.realpath(local))
        key = (normalized, int(st.st_mtime_ns), int(st.st_size))
        existing = self._entries.get(key)
        if existing is not None:
            self.hits += 1
            self._entries.move_to_end(key)
            return existing
        self.misses += 1
        try:
            prepared = prepare_image(local)
        except BackdropError:
            # A cached earlier version must never mask a now-broken file.
            self._invalidate_path(normalized)
            raise
        # The file may have changed while decoding; stat again and skip cache
        # insertion if the identity changed.  The validated bytes returned are
        # still safe to display for this one request.
        try:
            st2 = os.stat(local)
            key2 = (normalized, int(st2.st_mtime_ns), int(st2.st_size))
        except OSError:
            return prepared
        if key2 == key:
            self._drop(key)
            self._entries[key] = prepared
            self._bytes += len(prepared.data_url)
            self._evict()
        return prepared

    def _invalidate_path(self, normalized: str) -> None:
        for key in [k for k in self._entries if k[0] == normalized]:
            self._drop(key)


def source_key(path: str) -> tuple[str, int, int]:
    """Return the stable cache identity (normcase realpath, mtime_ns, size).

    Raises the same safe :class:`BackdropError` codes as the reader.  No path
    is included in any error text; callers keep the tuple private.
    """
    local = _validate_local_text(path)
    if not local:
        raise BackdropError("invalid_path")
    name = _safe_basename(local)
    try:
        st = os.stat(local)
    except FileNotFoundError:
        raise BackdropError("not_found", filename=name) from None
    except PermissionError:
        raise BackdropError("unreadable", filename=name) from None
    except OSError:
        raise BackdropError("unreadable", filename=name) from None
    if not stat.S_ISREG(st.st_mode):
        raise BackdropError("not_file", filename=name)
    normalized = os.path.normcase(os.path.realpath(local))
    return normalized, int(st.st_mtime_ns), int(st.st_size)


def commit_ui_settings(cfg: Any, values: dict[str, Any], save: Callable[[Any], Any]) -> None:
    """Persist exactly the six validated appearance keys, rolling back on error.

    Shared by the optional HTML settings bridge and the native appearance
    service.  ``save(cfg)`` may raise; on failure the in-memory ``ui`` mapping
    is restored key-by-key (keys that did not exist are removed again) and the
    original exception is re-raised to the caller's own error boundary.
    """
    if not isinstance(cfg, dict):
        raise TypeError("config is not a mapping")
    for key in BACKDROP_FIELDS:
        if key not in values:
            raise BackdropValidationError(key, "missing")
    ui = cfg.get("ui")
    if not isinstance(ui, dict):
        ui = {}
        cfg["ui"] = ui
    missing = object()
    old = {key: ui.get(key, missing) for key in BACKDROP_FIELDS}
    try:
        for key in BACKDROP_FIELDS:
            ui[key] = values[key]
        save(cfg)
    except Exception:
        for key, previous in old.items():
            if previous is missing:
                ui.pop(key, None)
            else:
                ui[key] = previous
        raise


# --------------------------------------------------------------------------- #
# DTO helpers; no Qt imports here
# --------------------------------------------------------------------------- #

def runtime_from_settings(settings: dict[str, Any], image: PreparedImage) -> dict[str, Any]:
    return {
        "active": True,
        "background_opacity": float(settings["background_opacity"]),
        "panel_opacity": float(settings["panel_opacity"]),
        "scrim_opacity": float(settings["scrim_opacity"]),
        "fit": settings["background_fit"],
        "position": settings["background_position"],
        "filename": image.filename,
        "data_url": image.data_url,
        "width": image.width,
        "height": image.height,
        "source_width": image.source_width,
        "source_height": image.source_height,
        "encoded_bytes": image.encoded_bytes,
        "error": None,
    }


def inactive_runtime(settings: dict[str, Any] | None = None, error: BackdropError | None = None,
                     *, lang: str = "zh") -> dict[str, Any]:
    s = normalize_loaded(settings or {})
    return {
        "active": False,
        "background_opacity": float(s["background_opacity"]),
        "panel_opacity": float(s["panel_opacity"]),
        "scrim_opacity": float(s["scrim_opacity"]),
        "fit": s["background_fit"],
        "position": s["background_position"],
        "filename": "",
        "data_url": "",
        "width": 0,
        "height": 0,
        "source_width": 0,
        "source_height": 0,
        "encoded_bytes": 0,
        "error": ({"code": error.code, "message": error.localized(lang), "filename": error.filename}
                  if error is not None else None),
    }


__all__ = [
    "BACKDROP_DEFAULTS", "BACKDROP_FIELDS", "ALLOWED_FITS", "ALLOWED_POSITIONS",
    "ALLOWED_EXTENSIONS", "MAX_PATH_CHARS", "MAX_FILE_BYTES", "MAX_SOURCE_PIXELS",
    "MAX_SOURCE_SIDE", "MAX_OUTPUT_EDGE", "MAX_DATA_URL_BYTES", "MAX_CACHE_ENTRIES",
    "MAX_CACHE_BYTES", "NATIVE_MAX_EDGE", "BackdropError", "BackdropValidationError",
    "PreparedImage", "PreparedRaster",
    "BackdropCache", "normalize_loaded", "validate_patch", "strip_quotes",
    "sniff_format", "prepare_image", "prepare_raster", "source_key",
    "commit_ui_settings", "runtime_from_settings", "inactive_runtime",
    "error_message",
]
