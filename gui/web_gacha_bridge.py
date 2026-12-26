"""QWebChannel bridge and read-only view model for the optional HTML gacha page.

The page is a thin renderer: every number shown by default is computed here
from ``tasks.gacha`` primitives (``enrich`` / ``BANNERS`` / CSV exporter), so
the production rules stay in one place:

* ``since`` / ``rarity`` come from :func:`tasks.gacha.enrich` over the FULL
  saved history (per banner, chronological).
* The time range ("180" days or "all") only filters which of those enriched
  records are displayed / counted.  ``180`` is the default and the only
  bounded range, matching the Qt page and ``test_gui_actions_offline.py``.
* Current pity per banner is computed from the full history, never from the
  time-filtered list (same rule as ``MainWindow._gacha_pool_pity``).
* The detail table follows the banner tab: ``all`` groups rows by banner in
  ``gacha.BANNERS`` order; a single banner lists only its own rows.
* Export always writes the complete saved history (JSON = same shape as
  ``data/gacha_history.json``; CSV = :func:`tasks.gacha.export_csv`), never
  the filtered view.
* Local thumbnails: the view DTO carries ``icons`` (whitelisted basename ->
  ``data:image/...;base64,`` URL) and each high-rarity item / detail row only
  references it by ``icon`` id.  Only the whitelist derived from
  ``data/gacha_icons.json`` under ``gui/assets/gacha`` can be encoded; no
  path is accepted from the page.  Unmapped/missing/unreadable images give
  ``icon == ""`` so the page keeps its text badge.  Inline data URLs need no
  host route and work with the page's existing ``img-src 'self' data:`` CSP.

Security: only the explicitly decorated ``@Slot`` methods below are visible
to the page.  No file path, ``MainWindow``, config object or dynamic method
name is ever exposed.  Refresh / export / import go through a controller
adapter; the production adapter (:class:`NativeGachaController`) uses native
Qt file dialogs and the existing ``tasks.gacha`` helpers, and the page never
supplies a path.  Every argument is validated and every slot returns a
JSON-serialisable dict; exceptions are converted to stable error codes and
never cross the channel.

i18n: ``get_snapshot()["language"]`` reports the active CSP UI language.  The
page ships its own zh/en dictionary (``web/gacha.js`` -> ``I18N``); moving the
strings into ``sc/i18n_catalog.py`` later only needs the zh source strings as
keys (they are the values of ``I18N.zh``).

This module imports only ``PySide6.QtCore`` + ``tasks.gacha`` so it can be
unit-tested without QtWebEngine.
"""
from __future__ import annotations

from gui.web_backdrop import BackdropBridgeMixin

import base64
import json
import os
import stat
import threading
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Signal, Slot

from tasks import gacha

try:  # language is best-effort; the bridge still works without sc.i18n
    from sc import i18n as _i18n
except Exception:  # pragma: no cover - defensive
    _i18n = None

APP_VERSION = "v0.2 Beta"
POOLS = tuple(gacha.BANNERS)
POOL_FILTERS = ("all",) + POOLS
RANGE_FILTERS = ("180", "all")
EXPORT_FORMATS = ("json", "csv")
CAPABILITIES = ("gacha.view", "gacha.refresh", "gacha.export", "gacha.import")
DEFAULT_POOL = "all"
DEFAULT_RANGE = "180"
MAX_IMPORT_BYTES = 32 * 1024 * 1024
MAX_IMPORT_RECORDS = 50000
_UNSET = object()

# --------------------------------------------------------------------------- local thumbnails
# Only files that are values in data/gacha_icons.json (and direct, real
# children of the bundled assets directory with an image extension) can be
# referenced.  The page never sends a filename or path back to us.
ICON_ASSET_ROOT = os.path.realpath(gacha.GACHA_ASSET_DIR)
ICON_MAX_BYTES = 2 * 1024 * 1024
ICON_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
_ICON_CACHE = {}
_ICON_CACHE_LIMIT = 128
_ICON_CACHE_LOCK = threading.Lock()


def _icon_whitelist() -> set:
    """Basenames that may be encoded, derived from the bundled name map."""
    try:
        mapping = gacha.load_icon_map()
    except Exception:
        return set()
    out = set()
    if not isinstance(mapping, dict):
        return out
    for raw in mapping.values():
        if not isinstance(raw, str) or raw != raw.strip() or not raw:
            continue
        if raw != os.path.basename(raw) or "/" in raw or "\\" in raw or "\x00" in raw:
            continue
        if os.path.splitext(raw)[1].lower() not in ICON_EXTENSIONS:
            continue
        out.add(raw)
    return out


def _icon_id_for_name(name, whitelist=None) -> str:
    """Record name -> whitelisted asset basename (same rules as old Qt)."""
    if not isinstance(name, str) or not name.strip():
        return ""
    try:
        allowed = _icon_whitelist() if whitelist is None else whitelist
        if not allowed:
            return ""
        raw = gacha.icon_path(name)
        if not isinstance(raw, str) or not raw:
            return ""
        icon_id = os.path.basename(raw)
        if icon_id not in allowed:
            return ""
        real = os.path.realpath(raw)
        if os.path.dirname(real) != os.path.realpath(ICON_ASSET_ROOT):
            return ""
        return icon_id if os.path.isfile(real) else ""
    except Exception:
        return ""


def _image_mime(blob: bytes) -> str:
    """Sniff a tiny allowlist of raster images; reject empty/truncated files."""
    if not isinstance(blob, (bytes, bytearray)) or not blob:
        return ""
    if blob.startswith(b"\xff\xd8\xff") and blob.rstrip(b"\x00\x09\x0a\x0d\x20").endswith(b"\xff\xd9"):
        return "image/jpeg"
    if blob.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in blob[-32:]:
        return "image/png"
    if len(blob) >= 12 and blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _icon_data_url(icon_id: str) -> str:
    """Safely encode one whitelisted local asset; '' on any problem."""
    if not isinstance(icon_id, str) or icon_id not in _icon_whitelist():
        return ""
    try:
        root = os.path.realpath(ICON_ASSET_ROOT)
        real = os.path.realpath(os.path.join(root, icon_id))
        if os.path.dirname(real) != root:
            return ""
        st = os.stat(real)
        if not stat.S_ISREG(st.st_mode) or st.st_size <= 0 or st.st_size > ICON_MAX_BYTES:
            return ""
        key = (real, int(st.st_mtime_ns), int(st.st_size))
        with _ICON_CACHE_LOCK:
            if key in _ICON_CACHE:
                return _ICON_CACHE[key]
        with open(real, "rb") as fh:
            blob = fh.read(ICON_MAX_BYTES + 1)
        mime = _image_mime(blob) if len(blob) == st.st_size else ""
        url = ("data:%s;base64,%s" % (mime, base64.b64encode(blob).decode("ascii"))) if mime else ""
        with _ICON_CACHE_LOCK:
            if len(_ICON_CACHE) >= _ICON_CACHE_LIMIT:
                _ICON_CACHE.clear()
            _ICON_CACHE[key] = url
        return url
    except Exception:
        return ""


# --------------------------------------------------------------------------- errors
class GachaActionError(Exception):
    """Controlled failure with a stable code and a safe, user-presentable text."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = str(code or "failed")
        self.message = str(message or "")


def _error(code: str, message: str = "") -> dict:
    err = {"code": str(code)}
    if message:
        err["message"] = str(message)[:240]
    return {"ok": False, "error": err}


def _valid_choice(value, allowed) -> bool:
    return isinstance(value, str) and value in allowed


def _to_int(value, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    try:
        if isinstance(value, float) and not value.is_integer():
            return default
        return int(value)
    except Exception:
        return default


def _nonneg(value) -> int:
    return max(0, _to_int(value, 0))


def _text(value, limit: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        try:
            value = str(value)
        except Exception:
            return ""
    return value[:limit]


# --------------------------------------------------------------------------- view model
def _color_class(raw) -> str:
    return raw if raw in ("gold", "purple", "blue") else ""


def _sanitize_records(history) -> list:
    """Keep only the fields used by the production aggregation, coerced safely.

    Corrupt entries in a hand-edited/imported save must never crash the page or
    reach the DOM as objects.  Valid production records pass through unchanged
    (apart from defensive length bounds).
    """
    raw = history.get("records") if isinstance(history, dict) else None
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        time_s = item.get("time")
        if not isinstance(time_s, str):
            continue
        out.append({
            "type": _text(item.get("type"), 64),
            "name": _text(item.get("name"), 500),
            "banner": _text(item.get("banner"), 64),
            "time": time_s[:32],
            "color": _text(item.get("color"), 16),
            "n": _nonneg(item.get("n")),
        })
    return out


def _pool_pity(records, banner) -> int:
    """Mirror of ``MainWindow._gacha_pool_pity`` for one banner, full history."""
    rows = sorted((r for r in records if r.get("time") and r.get("banner") == banner),
                  key=lambda r: (r.get("time", ""), r.get("n", 0)))
    last = -1
    for i, r in enumerate(rows):
        if r.get("color") == "gold":
            last = i
    return len(rows) if last < 0 else len(rows) - 1 - last


def _row(r, icon: str = "") -> dict:
    return {
        "banner": _text(r.get("banner"), 64),
        "name": _text(r.get("name"), 120),
        "type": _text(r.get("type"), 24),
        "time": _text(r.get("time"), 32),
        "color": _color_class(r.get("color")),
        "rarity": _to_int(r.get("rarity"), 0),
        "since": _nonneg(r.get("since")),
        "icon": icon if isinstance(icon, str) else "",
    }


def empty_message_key(pool: str, range_key: str) -> dict:
    """Return the i18n key + placeholders for the production empty-state copy."""
    all_time = range_key == "all"
    if pool == "all":
        key = "emptyAllHistory" if all_time else "emptyAll180"
        return {"key": key, "pool": "", "days": None if all_time else 180}
    key = "emptyPoolAllHistory" if all_time else "emptyPool180"
    return {"key": key, "pool": pool, "days": None if all_time else 180}


def build_view(history, pool: str = DEFAULT_POOL, range_key: str = DEFAULT_RANGE, now=None) -> dict:
    """Aggregate the page DTO for one banner tab + time range.

    Pure function over a history dict; mirrors ``MainWindow.refresh_gacha`` and
    ``_gacha_records`` exactly for the default/unfiltered view.
    """
    if not _valid_choice(pool, POOL_FILTERS):
        raise ValueError("invalid_pool")
    if not _valid_choice(range_key, RANGE_FILTERS):
        raise ValueError("invalid_range")
    records = _sanitize_records(history)
    updated = _text(history.get("updated"), 32) if isinstance(history, dict) else ""
    save_count = len(records)
    moment = now if isinstance(now, datetime) else datetime.now()
    days = None if range_key == "all" else int(range_key)
    cutoff = None
    if days is not None:
        cutoff = (moment - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")

    try:
        enriched = gacha.enrich(records)
    except Exception:
        # enrich only fails on files it cannot order; fall back to a stable
        # chronological replay of the same rule so the page still opens.
        enriched = _fallback_enrich(records)

    in_range = [r for r in enriched if cutoff is None or (r.get("time") or "") >= cutoff]

    counts = {"all": len(in_range)}
    for b in POOLS:
        counts[b] = 0
    for r in in_range:
        b = r.get("banner")
        if b in POOLS:
            counts[b] += 1

    scoped = in_range if pool == "all" else [r for r in in_range if r.get("banner") == pool]

    # Resolve thumbnails once per distinct asset for this view.  Rows only
    # carry the whitelisted basename; data URLs live in the ``icons`` table.
    icon_whitelist = _icon_whitelist()
    scoped_icons = {}
    icon_urls = {}
    if scoped and icon_whitelist:
        for r in scoped:
            icon_id = _icon_id_for_name(r.get("name"), icon_whitelist)
            if icon_id:
                if icon_id not in icon_urls:
                    url = _icon_data_url(icon_id)
                    if url:
                        icon_urls[icon_id] = url
                if icon_id in icon_urls:
                    scoped_icons[id(r)] = icon_id
    icons = {icon_id: icon_urls[icon_id] for icon_id in sorted(icon_urls)}

    def row(r):
        return _row(r, scoped_icons.get(id(r), ""))

    total = len(scoped)
    golds_all = [r for r in scoped if r.get("color") == "gold"]
    purples_all = [r for r in scoped if r.get("color") == "purple"]
    chars = sum(1 for r in scoped if r.get("type") == "角色")
    avg = (total / len(golds_all)) if golds_all else None

    pity = {b: _pool_pity(records, b) for b in POOLS}
    by_pool = {b: [r for r in scoped if r.get("banner") == b] for b in POOLS}
    active = [b for b in POOLS if by_pool[b]]

    lanes = []
    for b in active:
        rows = by_pool[b]
        golds = [r for r in rows if r.get("color") == "gold"]
        purples = [r for r in rows if r.get("color") == "purple"]
        lane_avg = (len(rows) / len(golds)) if golds else None
        bars = [{
            "name": _row(r)["name"],
            "time": _row(r)["time"],
            "since": _to_int(r.get("since"), 0),
            "color": "gold",
        } for r in golds]
        total_since = sum(bar["since"] for bar in bars)
        scale = float(max(total_since, lane_avg or 0.0, 1.0))
        lanes.append({
            "banner": b,
            "count": len(rows),
            "gold": len(golds),
            "purple": len(purples),
            "avg": lane_avg,
            "avg_text": (f"{lane_avg:.1f}" if lane_avg is not None else ""),
            "pity": pity[b],
            "bars": bars,
            "scale": scale,
            "avg_pct": ((lane_avg or 0.0) / scale * 100.0) if lane_avg is not None else 0.0,
            "rest": max(0.0, scale - total_since),
        })

    high = []
    gold_limit = 1 if pool == "all" else 2
    purple_limit = 2 if pool == "all" else 3
    for b in active:
        rows = by_pool[b]
        golds = [r for r in rows if r.get("color") == "gold"]
        purples = [r for r in rows if r.get("color") == "purple"]
        if not golds and not purples:
            continue
        high.append({
            "banner": b,
            "gold": len(golds),
            "purple": len(purples),
            "items": [row(r) for r in (golds[:gold_limit] + purples[:purple_limit])],
        })

    groups = []
    for b in active:
        rows = by_pool[b]
        groups.append({
            "banner": b,
            "count": len(rows),
            "gold": sum(1 for r in rows if r.get("color") == "gold"),
            "purple": sum(1 for r in rows if r.get("color") == "purple"),
            "rows": [row(r) for r in rows],
        })

    return {
        "pool": pool,
        "range": range_key,
        "days": days,
        "cutoff": cutoff,
        "updated": updated,
        "save_count": save_count,
        "total": total,
        "gold": len(golds_all),
        "purple": len(purples_all),
        "chars": chars,
        "avg": avg,
        "avg_text": (f"{avg:.1f}" if avg is not None else ""),
        "pity": pity,
        "pity_value": (pity.get(pool, 0) if pool != "all" else None),
        "counts": counts,
        "active": list(active),
        "high_total": len(golds_all) + len(purples_all),
        "grouped": pool == "all",
        "lanes": lanes,
        "high": high,
        "groups": groups,
        "icons": icons,
        "empty": empty_message_key(pool, range_key),
    }


def _fallback_enrich(records) -> list:
    """Last-resort equivalent of ``gacha.enrich`` for unorderable corrupt files."""
    by = {}
    for r in sorted([r for r in records if r.get("time")],
                    key=lambda r: (r.get("time", ""), _to_int(r.get("n"), 0))):
        by.setdefault(r.get("banner", "") or "?", []).append(r)
    out = []
    for _banner, sub in by.items():
        since = 0
        for r in sub:
            since += 1
            rr = dict(r)
            rr["since"] = since
            rr["rarity"] = gacha.RARITY_ORDER.get(r.get("color") or "", 0)
            if r.get("color") == "gold":
                since = 0
            out.append(rr)
    out.sort(key=lambda r: (r.get("time", ""), r.get("n", 0)), reverse=True)
    return out


# --------------------------------------------------------------------------- bridge payloads
def _normalize_last_result(res):
    """Reduce a scan result to the small, serialisable refresh summary."""
    if not isinstance(res, dict):
        return None
    mode = res.get("new_mode")
    if mode not in ("none", "first_sync", "pulls", "error"):
        return None
    raw_groups = res.get("new_groups")
    if not isinstance(raw_groups, list):
        raw_groups = []
    kinds_in = res.get("new_kinds") if isinstance(res.get("new_kinds"), dict) else {}
    groups = []
    for g in raw_groups[:40]:
        if not isinstance(g, dict):
            continue
        kind = g.get("kind")
        if kind not in ("single", "ten", "unknown"):
            kind = "unknown"
        recs = g.get("records") if isinstance(g.get("records"), list) else []
        names = []
        for r in recs[:12]:
            if isinstance(r, dict) and r.get("name") is not None:
                names.append(_text(r.get("name"), 60))
        groups.append({
            "kind": kind,
            "banner": _text(g.get("banner"), 64),
            "time": _text(g.get("time"), 32),
            "count": _nonneg(g.get("count", len(recs))),
            "names": names,
        })
    kinds = {
        "single": _nonneg(kinds_in.get("single", sum(1 for g in groups if g["kind"] == "single"))),
        "ten": _nonneg(kinds_in.get("ten", sum(1 for g in groups if g["kind"] == "ten"))),
        "unknown": _nonneg(kinds_in.get("unknown", sum(1 for g in groups if g["kind"] == "unknown"))),
    }
    count = res.get("new_count")
    if count is None:
        count = len(res.get("new_records") or []) if isinstance(res.get("new_records"), list) else 0
    return {
        "mode": mode,
        "count": _nonneg(count),
        "groups": groups,
        "group_total": len(raw_groups),
        "kinds": kinds,
    }


class GachaWebBridge(BackdropBridgeMixin):
    """The single QWebChannel object registered as ``cspGacha``."""

    gacha_updated = Signal("QVariant")

    def __init__(self, controller, parent=None, *, language_getter=None, logger=None):
        super().__init__(parent)
        self._controller = controller
        self._language_getter = language_getter
        self._logger = logger
        self._lock = threading.RLock()
        self._revision = 0
        self._busy = False
        self._last_result = None
        self._pool = DEFAULT_POOL
        self._range = DEFAULT_RANGE

    # ------------------------------------------------------------ internals (not slots)
    def _log(self, text: str) -> None:
        if callable(self._logger):
            try:
                self._logger(str(text)[:240])
            except Exception:
                pass

    def _language(self) -> str:
        try:
            getter = self._language_getter
            if getter is None:
                getter = getattr(_i18n, "current", None)
            raw = str(getter() if callable(getter) else "zh").lower()
            return "en" if raw.startswith("en") else "zh"
        except Exception:
            return "zh"

    def _load_history(self):
        hist = self._controller.load_history()
        if not isinstance(hist, dict):
            raise GachaActionError("history_invalid", "抽卡存档格式无效。")
        return hist

    def _view_for(self, pool: str, range_key: str) -> dict:
        return build_view(self._load_history(), pool, range_key)

    def _snapshot_locked(self) -> dict:
        with self._lock:
            pool, range_key = self._pool, self._range
            busy, revision = self._busy, self._revision
            last = self._last_result
        base = {
            "ok": True,
            "version": APP_VERSION,
            "language": self._language(),
            "capabilities": list(CAPABILITIES),
            "policy": {"pools": list(POOL_FILTERS), "ranges": list(RANGE_FILTERS),
                       "formats": list(EXPORT_FORMATS)},
            "busy": bool(busy),
            "revision": revision,
            "last_result": last,
        }
        try:
            base["view"] = self._view_for(pool, range_key)
        except GachaActionError as exc:
            return _error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            self._log(f"get_snapshot failed: {type(exc).__name__}")
            return _error("history_unavailable")
        return base

    @staticmethod
    def _controller_error(res, fallback: str):
        err = res.get("error") if isinstance(res, dict) else None
        code = fallback
        message = ""
        if isinstance(err, dict):
            raw_code = err.get("code")
            if isinstance(raw_code, str) and raw_code.replace("_", "").isalnum() and 0 < len(raw_code) <= 48:
                code = raw_code
            message = _text(err.get("message"), 200)
        return _error(code, message)

    # ------------------------------------------------------------ QWebChannel slots
    @Slot(result="QVariant")
    def get_snapshot(self):
        try:
            return self._snapshot_locked()
        except Exception as exc:  # noqa: BLE001
            self._log(f"get_snapshot failed: {type(exc).__name__}")
            return _error("internal_error")

    @Slot("QVariant", "QVariant", result="QVariant")
    def get_view(self, pool, range_key):
        if not _valid_choice(pool, POOL_FILTERS) or not _valid_choice(range_key, RANGE_FILTERS):
            return _error("invalid_argument")
        try:
            view = self._view_for(pool, range_key)
        except GachaActionError as exc:
            return _error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            self._log(f"get_view failed: {type(exc).__name__}")
            return _error("history_unavailable")
        with self._lock:
            self._pool, self._range = pool, range_key
            revision = self._revision
        return {"ok": True, "view": view, "revision": revision}

    @Slot(result="QVariant")
    def refresh(self):
        with self._lock:
            if self._busy:
                return {"ok": True, "dispatched": True, "already": True}
        try:
            res = self._controller.refresh_gacha()
        except GachaActionError as exc:
            return _error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            self._log(f"refresh failed: {type(exc).__name__}")
            return _error("refresh_failed")
        if res is None:
            res = {"ok": True, "dispatched": True}
        if not isinstance(res, dict):
            return _error("refresh_failed")
        if res.get("ok") is False:
            return self._controller_error(res, "refresh_failed")
        dto = _normalize_last_result(res)
        if dto is not None and not res.get("dispatched"):
            with self._lock:
                self._last_result = dto
                self._busy = False
                self._revision += 1
                revision = self._revision
                pool, range_key = self._pool, self._range
            payload = {"ok": True, "dispatched": False, "last_result": dto, "revision": revision}
            try:
                payload["view"] = self._view_for(pool, range_key)
            except Exception as exc:  # noqa: BLE001
                self._log(f"refresh result view failed: {type(exc).__name__}")
            return payload
        with self._lock:
            self._busy = True
            revision = self._revision
        return {"ok": True, "dispatched": True, "revision": revision}

    @Slot("QVariant", result="QVariant")
    def export_history(self, fmt):
        if not _valid_choice(fmt, EXPORT_FORMATS):
            return _error("invalid_argument")
        try:
            res = self._controller.export_gacha(fmt)
        except GachaActionError as exc:
            return _error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            self._log(f"export failed: {type(exc).__name__}")
            return _error("export_failed")
        if not isinstance(res, dict):
            return _error("export_failed")
        if res.get("ok") is False:
            return self._controller_error(res, "export_failed")
        if res.get("cancelled"):
            return {"ok": True, "exported": False, "cancelled": True, "format": fmt, "count": 0}
        if not res.get("exported"):
            return _error("export_failed")
        return {"ok": True, "exported": True, "cancelled": False, "format": fmt,
                "count": _nonneg(res.get("count"))}

    @Slot(result="QVariant")
    def import_history(self):
        try:
            res = self._controller.import_gacha()
        except GachaActionError as exc:
            return _error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            self._log(f"import failed: {type(exc).__name__}")
            return _error("import_failed")
        if not isinstance(res, dict):
            return _error("import_failed")
        if res.get("ok") is False:
            return self._controller_error(res, "import_failed")
        if res.get("cancelled"):
            return {"ok": True, "cancelled": True, "added": 0, "imported": 0,
                    "total": _nonneg(res.get("total"))}
        with self._lock:
            self._revision += 1
            revision = self._revision
            pool, range_key = self._pool, self._range
        payload = {
            "ok": True,
            "cancelled": False,
            "added": _nonneg(res.get("added")),
            "imported": _nonneg(res.get("imported")),
            "total": _nonneg(res.get("total")),
            "revision": revision,
        }
        try:
            payload["view"] = self._view_for(pool, range_key)
        except Exception as exc:  # noqa: BLE001
            self._log(f"import refresh view failed: {type(exc).__name__}")
        return payload

    # ------------------------------------------------------------ producer side (not exposed)
    def notify_updated(self, last_result=_UNSET) -> None:
        """Called by the native host when history changed outside the page.

        Emits ``gacha_updated`` with a fresh view for the banner/range the page
        last requested.  Safe to call from the GUI thread; exceptions in a
        receiver must never break the native refresh path.
        """
        dto = None
        if last_result is not _UNSET and last_result is not None:
            dto = _normalize_last_result(last_result)
        with self._lock:
            if dto is not None:
                self._last_result = dto
            self._busy = False
            self._revision += 1
            revision = self._revision
            pool, range_key = self._pool, self._range
            last = self._last_result
        try:
            view = self._view_for(pool, range_key)
            payload = {"ok": True, "dispatched": False, "view": view,
                       "last_result": last, "busy": False, "revision": revision}
        except Exception as exc:  # noqa: BLE001
            self._log(f"notify view failed: {type(exc).__name__}")
            payload = {"ok": False, "error": {"code": "history_unavailable"},
                       "busy": False, "revision": revision}
        try:
            self.gacha_updated.emit(payload)
        except Exception as exc:  # noqa: BLE001
            self._log(f"notify emit failed: {type(exc).__name__}")


# --------------------------------------------------------------------------- production adapter
class NativeDialogs:
    """Thin wrapper over the native Qt save/open dialogs (no path from the page)."""

    def __init__(self, parent=None):
        self._parent = parent

    def save(self, title: str, filename: str, filter_text: str) -> str:
        from PySide6.QtWidgets import QFileDialog
        path, _selected = QFileDialog.getSaveFileName(self._parent, title, filename, filter_text)
        return path or ""

    def open(self, title: str, filter_text: str) -> str:
        from PySide6.QtWidgets import QFileDialog
        path, _selected = QFileDialog.getOpenFileName(self._parent, title, "", filter_text)
        return path or ""


class NativeGachaController:
    """Adapter implementing the controller contract with real native services.

    ``refresh_hook`` is the only thing the host must inject for refresh; it
    should start the existing ``MainWindow.do_gacha`` flow.  When that flow
    finishes (``refresh_gacha`` / the existing ``bridge.gacha`` signal), the
    host calls ``GachaWebBridge.notify_updated(last_result)``.

    Export/import use the production ``tasks.gacha`` serializers against paths
    picked in native dialogs; pass ``dialogs`` in tests to avoid real dialogs.
    ``history_path`` is for isolated tests only (default: production save path
    via ``tasks.gacha.load_history()/save_history()``).
    """

    def __init__(self, parent=None, *, refresh_hook=None, dialogs=None, history_path=None,
                 log=None, max_import_bytes: int = MAX_IMPORT_BYTES,
                 max_import_records: int = MAX_IMPORT_RECORDS):
        self._parent = parent
        self._refresh_hook = refresh_hook
        self._dialogs = dialogs if dialogs is not None else NativeDialogs(parent)
        self._history_path = history_path
        self._log = log if callable(log) else None
        self._max_import_bytes = int(max_import_bytes)
        self._max_import_records = int(max_import_records)

    def _emit_log(self, text: str) -> None:
        if self._log is not None:
            try:
                self._log(text)
            except Exception:
                pass

    def load_history(self):
        if self._history_path is None:
            return gacha.load_history()
        return gacha.load_history(self._history_path)

    def _save_history(self, hist) -> None:
        if self._history_path is None:
            gacha.save_history(hist)
        else:
            gacha.save_history(hist, self._history_path)

    # -------------------------------------------------------- controller contract
    def refresh_gacha(self):
        if not callable(self._refresh_hook):
            raise GachaActionError("refresh_unavailable",
                                   "当前环境无法刷新记录，请在 CSP 主窗口中使用「刷新记录」。")
        res = self._refresh_hook()
        if res is None:
            return {"ok": True, "dispatched": True}
        if isinstance(res, dict) and res.get("ok") is False:
            return res
        if isinstance(res, dict) and ("new_mode" in res or res.get("dispatched")):
            return res
        return {"ok": True, "dispatched": True}

    def export_gacha(self, fmt: str):
        if fmt not in EXPORT_FORMATS:
            raise GachaActionError("invalid_argument", "不支持的导出格式。")
        hist = self.load_history()
        if not isinstance(hist, dict):
            raise GachaActionError("history_invalid", "抽卡存档格式无效。")
        records = hist.get("records") if isinstance(hist.get("records"), list) else []
        is_json = fmt == "json"
        path = self._dialogs.save(
            "导出抽卡记录 JSON" if is_json else "导出抽卡记录 CSV",
            "gacha_history.json" if is_json else "gacha_history.csv",
            "JSON (*.json)" if is_json else "CSV (*.csv)")
        if not path:
            return {"ok": True, "cancelled": True, "exported": False, "format": fmt, "count": 0}
        if is_json:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(hist, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        else:
            gacha.export_csv(records, path)
        self._emit_log(f"已导出抽卡记录 {fmt.upper()}（{len(records)} 条）")
        return {"ok": True, "exported": True, "cancelled": False, "format": fmt,
                "count": len(records)}

    def import_gacha(self):
        path = self._dialogs.open("导入抽卡记录 JSON", "JSON (*.json)")
        if not path:
            return {"ok": True, "cancelled": True, "imported": 0, "added": 0, "total": 0}
        try:
            size = os.path.getsize(path)
        except OSError as exc:
            raise GachaActionError("import_unreadable", "导入失败：无法读取所选文件。") from exc
        if size > self._max_import_bytes:
            raise GachaActionError("import_too_large", "导入失败：文件过大。")
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise GachaActionError("import_invalid_json", "导入失败：文件不是有效的 JSON。") from exc
        except UnicodeDecodeError as exc:
            raise GachaActionError("import_invalid_encoding", "导入失败：文件不是 UTF-8 编码的 JSON。") from exc
        except OSError as exc:
            raise GachaActionError("import_unreadable", "导入失败：无法读取所选文件。") from exc
        recs = data.get("records", []) if isinstance(data, dict) else data
        if not isinstance(recs, list):
            raise GachaActionError("import_invalid_shape", "导入失败：不是记录列表。")
        if len(recs) > self._max_import_records:
            raise GachaActionError("import_too_many", "导入失败：记录数量过多。")
        if any(not isinstance(r, dict) for r in recs):
            raise GachaActionError("import_invalid_shape", "导入失败：记录必须是 JSON 对象。")
        hist = self.load_history()
        if not isinstance(hist, dict) or not isinstance(hist.get("records"), list):
            hist = {"uid": "", "updated": "", "records": []}
        hist, added = gacha.merge_records(hist, recs)
        if isinstance(data, dict) and data.get("uid") and not hist.get("uid"):
            hist["uid"] = _text(data["uid"], 128)
        try:
            self._save_history(hist)
        except OSError as exc:
            raise GachaActionError("import_save_failed", "导入失败：无法写入本地存档。") from exc
        total = len(hist.get("records") or [])
        self._emit_log(f"已导入 {len(recs)} 条（新增 {int(added)} 条），存档共 {total} 条")
        return {"ok": True, "cancelled": False, "imported": len(recs), "added": int(added),
                "total": total}


__all__ = [
    "APP_VERSION", "POOLS", "POOL_FILTERS", "RANGE_FILTERS", "EXPORT_FORMATS", "CAPABILITIES",
    "DEFAULT_POOL", "DEFAULT_RANGE", "MAX_IMPORT_BYTES", "MAX_IMPORT_RECORDS",
    "GachaActionError", "GachaWebBridge", "NativeDialogs", "NativeGachaController",
    "build_view", "empty_message_key",
]
