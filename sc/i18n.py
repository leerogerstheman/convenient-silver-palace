"""Runtime language helpers shared by the GUI, CLI and tasks.

Chinese is the source language.  Visible UI text is written in Chinese and
translated with :func:`tr`; English mode is selected at startup.  The
catalog lives in this module so code outside the Qt process (tasks, route
runner, CLI) can emit the same language as the window that started it.
"""
from __future__ import annotations

import locale
import os
from typing import Any

LANG = "zh"

# Chinese source text -> English.  Keys are exact strings (including newlines
# when the widget uses a multiline literal).  Dynamic strings are translated at
# the call site with tr("... {n} ...").format(n=...).
from .i18n_catalog import EN as _CATALOG  # noqa: E402

ZH_TO_EN: dict[str, str] = dict(_CATALOG)


def resolve_language(pref: str | None = None) -> str:
    """Return 'zh' or 'en'.

    precedence: SP_UI_LANG env override > explicit preference > system locale.
    ``pref`` accepts auto/zh/zh-CN/en/en-US (case-insensitive).
    """
    raw = (os.environ.get("SP_UI_LANG") or pref or "auto").strip().lower()
    if raw in ("zh", "zh-cn", "zh_cn", "chinese", "cn"):
        return "zh"
    if raw in ("en", "en-us", "en_us", "english"):
        return "en"
    try:
        loc = (locale.getlocale()[0] or "").lower()
    except Exception:  # noqa: BLE001
        loc = ""
    if not loc:
        loc = (os.environ.get("LANG") or "").lower()
    return "en" if loc.startswith("en") else "zh"


def set_language(lang: str | None) -> str:
    global LANG
    LANG = resolve_language(lang) if lang not in (None, "") else "zh"
    return LANG


def is_en() -> bool:
    return LANG == "en"


def current() -> str:
    return LANG


def tr(text: str, **fmt: Any) -> str:
    """Translate a Chinese source string; format placeholders when given."""
    out = ZH_TO_EN.get(text, text) if LANG == "en" else text
    if fmt:
        try:
            return out.format(**fmt)
        except (KeyError, IndexError, ValueError):
            return out
    return out


def lang_of(value: Any, lang: str | None = None) -> str:
    """Pick a localized value from {'zh': ..., 'en': ...} or a plain string."""
    which = lang or LANG
    if isinstance(value, dict):
        return str(value.get(which) or value.get("en") or value.get("zh") or "")
    return "" if value is None else str(value)
