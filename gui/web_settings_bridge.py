"""Settings slice for the optional CSP HTML UI.

Public surface
--------------
SettingsWebBridge
    The one QObject registered with QWebChannel as ``cspSettings``.  Only five
    explicit slots are exposed to the page; it never exposes the controller,
    MainWindow, the config module or a config dictionary.  Every payload is a
    small JSON-compatible DTO.

MainWindowSettingsController
    Ready-to-wire adapter for the native MainWindow.  It writes the existing
    ``sc.config`` keys, calls the same screenshot cleanup / preview timer /
    legacy-widget sync side effects as the Qt settings handlers, and performs
    native file/folder actions.  It is deliberately not installed by this
    module: wiring belongs to the host integration step.

Pure helpers (``normalize_loaded``, ``validate_patch``) live here as well so
they can be unit-tested without Qt Widgets, WebEngine or a real config file.
"""
from __future__ import annotations

from gui.web_backdrop import (BackdropBridgeMixin, appearance_error_dto,
                              backdrop_service_for)
from sc import ui_backdrop as ub

import math
import os
import re
from typing import Any, Callable

from PySide6.QtCore import QObject, Slot

from sc import i18n

# --------------------------------------------------------------------------- #
# Real settings owned by sc.config.DEFAULTS (ui / launch / shots only)
# --------------------------------------------------------------------------- #

DEFAULTS: dict[str, Any] = {
    "language": "auto",
    "auto_minimize": True,
    "preview_ms": 1200,
    "launcher_exe": "",
    "extra_args": "",
    "auto_cleanup": True,
    "keep_days": 7,
    "mask_uid": True,
}

FIELDS = tuple(DEFAULTS)
BOOL_FIELDS = ("auto_minimize", "auto_cleanup", "mask_uid")
SHOT_FIELDS = ("auto_cleanup", "keep_days", "mask_uid")
LAUNCH_FIELDS = ("launcher_exe", "extra_args")
LANGUAGE_OPTIONS = ("auto", "zh", "en")

PREVIEW_MIN_MS = 300
PREVIEW_MAX_MS = 2_147_483_647          # QTimer takes a signed 32-bit int
KEEP_DAYS_MIN = 1
KEEP_DAYS_MAX = 90                      # native QSpinBox range
MAX_PATH_CHARS = 4096
MAX_ARGS_CHARS = 2048

OPEN_KINDS = ("root", "shots", "logs", "templates")
PATH_KEYS = ("root", "config", "shots", "logs", "templates")

_HEAD = r"^[A-Za-z]:[\\/]"
_UNC = r"^\\\\[^\\/]+[\\/][^\\/]+"
_ABS_RE = re.compile(r"(?:" + _HEAD + r")|(?:" + _UNC + r")")
_INVALID_PATH_CHARS = set('<>"|?*')

# --------------------------------------------------------------------------- #
# Page text.  Chinese source strings are the keys, matching sc/i18n_catalog;
# English fallbacks live here until the keys are merged into the shared catalog.
# --------------------------------------------------------------------------- #

SETTINGS_EN: dict[str, str] = {
    # shell / header
    "跟随系统": "Follow system",
    "简体中文": "简体中文 (Chinese)",
    "English": "English",
    "设置": "Settings",
    "跳到设置内容": "Skip to settings",
    "设置内容": "Settings content",
    "管理界面行为、启动器与截图留存。所有更改只写入本机配置。": "Manage interface behavior, launcher paths, and screenshot retention. Every change is written to local configuration only.",
    "连接中…": "Connecting…",
    "已连接": "Connected",
    "连接失败": "Connection failed",
    "设置分区导航": "Settings section navigation",
    "设置目录": "Settings index",
    "常规": "General",
    "游戏启动": "Game launch",
    "截图与隐私": "Screenshots & privacy",
    "本地存储": "Local storage",
    "当前生效": "Currently active",
    "界面语言": "Interface language",
    "截图保留": "Screenshot retention",
    "UID 遮挡": "UID masking",
    "摘要只显示已保存的值。": "Summary reflects saved values only.",
    # general
    "界面语言、窗口行为与预览节奏": "Language, window behavior, and preview cadence",
    "重启后生效": "Restart required",
    "CSP 界面文字，不会更改游戏内语言。": "Text shown by CSP; does not change the in-game language.",
    "默认：跟随系统": "Default: Follow system",
    "当前界面：{lang}": "Current interface: {lang}",
    "任务运行时自动最小化": "Minimize while a task runs",
    "执行任务时收起窗口，避免遮挡游戏画面与识图。": "Collapses the window during task runs so it does not cover the game capture or recognition.",
    "默认：开启": "Default: On",
    "已开启": "On",
    "已关闭": "Off",
    "{n} 天": "{n} days",
    "预览刷新间隔": "Preview refresh interval",
    "概览实时画面的刷新频率；过短会增加占用。保存后立即生效。": "How often the Overview preview refreshes; shorter intervals use more resources. Applies immediately after saving.",
    "默认：1200 ms · 最小 300 ms": "Default: 1200 ms · Minimum 300 ms",
    # launch
    "启动器路径、附加参数与立即启动": "Launcher path, extra arguments, and launching the game",
    "启动器可执行文件": "Launcher executable",
    "可选": "Optional",
    "留空则自动检测；或选择 SilverPalaceLauncherGlobal.exe": "Leave empty to auto-detect, or choose SilverPalaceLauncherGlobal.exe",
    "浏览…": "Browse…",
    "默认：自动检测": "Default: Auto-detect",
    "默认自动检测标准安装位置或运行中的启动器。填写后只使用该路径；清空即可恢复自动检测。": "By default, auto-detects the standard install or a running launcher. When set, only this path is used; clear it to restore auto-detection.",
    "附加启动参数": "Extra launch arguments",
    "追加给启动器的命令行参数；一般留空。": "Extra command-line arguments for the launcher; usually empty.",
    "命令行参数（一般留空）": "Command-line arguments (usually empty)",
    "默认：留空": "Default: Empty",
    "游戏窗口与登录由启动器处理；游戏与 CSP 都需要管理员权限。按 F8 可随时停止当前任务。": "The launcher handles the game window and sign-in; both the game and CSP need administrator rights. Press F8 to stop the current task at any time.",
    "立即启动游戏": "Launch game now",
    # capture / privacy
    "截图留存与 UID 遮挡，只作用于本机截图": "Retention and UID masking apply only to screenshots saved on this device",
    "自动清理旧截图": "Auto-clean old screenshots",
    "按保留天数清理 CSP 生成的旧截图；手动放入或文档用图不会删除。": "Removes old CSP-generated screenshots by retention age; manually placed and documentation images are kept.",
    "默认：开启 · 保留 7 天": "Default: On · keep 7 days",
    "保留最近": "Keep the latest",
    "天": "days",
    "截图保留天数（1–90 天）": "Screenshot retention in days (1–90)",
    "遮挡 UID 与延迟": "Mask UID and latency",
    "保存截图时遮住左下角 UID / 延迟条带；日志与报告仍可能包含角色名或界面文字。": "Covers the UID / latency strip at the bottom-left when saving screenshots; logs and reports may still contain character names or interface text.",
    "保存新的截图设置时，CSP 会先请求确认，再按新策略清理旧截图；只删除 shots\\ 内由 CSP 自动生成且已过期的图片，手动图片与其他目录不受影响。": "When new screenshot settings are saved, CSP asks for confirmation before applying the retention policy. Only expired CSP-generated images under shots\\ are removed; manual images and other folders are untouched.",
    # storage
    "配置、截图与运行记录的位置": "Where configuration, screenshots, and runtime records live",
    "所有记录，留在本机。": "Every record stays on this device.",
    "CSP 不需要账号登录，也不会上传账号资料、UID、配置、截图、日志或抽卡记录。": "CSP needs no account and never uploads account details, UID, configuration, screenshots, logs, or gacha history.",
    "项目目录": "Project folder",
    "打开项目目录": "Open project folder",
    "截图": "Screenshot",
    "旧截图按保留策略自动清理。": "Old screenshots are pruned by the retention policy.",
    "日志与报告": "Logs & reports",
    "运行日志、报告与清理记录。": "Run logs, reports, and cleanup records.",
    "模板": "Templates",
    "用于画面识别的本地模板。": "Local templates used for screen recognition.",
    "打开目录": "Open folder",
    "打开截图目录": "Open screenshots folder",
    "打开日志目录": "Open log folder",
    "打开模板目录": "Open templates folder",
    "配置保存在项目目录的 config.json。": "Configuration is stored in config.json inside the project folder.",
    "全局停止当前任务": "Stop the current task globally",
    # footer / status
    "正在读取本地配置…": "Reading local settings…",
    "无法读取本地配置": "Unable to read local settings",
    "无法连接本地配置桥接，请确认页面在 CSP 内打开。": "Unable to reach the local settings bridge. Make sure this page is opened inside CSP.",
    "所有更改已保存": "All changes saved",
    "有 {n} 项未保存的更改": "Unsaved changes: {n}",
    "正在保存…": "Saving…",
    "正在写入本机配置，请稍候。": "Writing to local configuration…",
    "请检查标记的字段。": "Check the highlighted fields.",
    "保存失败": "Save failed",
    "放弃更改": "Discard changes",
    "保存更改": "Save changes",
    "设置已保存": "Settings saved",
    # client transport / generic
    "本地配置响应超时，请重试。": "Local settings timed out. Please try again.",
    "本地配置连接中断，请重试。": "The local settings connection was interrupted. Please try again.",
    "操作失败，请稍后重试。": "Something went wrong. Please try again.",
    # client validation (mirrored by the backend below)
    "请输入整数毫秒值，例如 1200。": "Enter a whole number of milliseconds, for example 1200.",
    "预览刷新间隔须在 {min}–{max} 毫秒之间。": "Preview refresh interval must be between {min} and {max} ms.",
    "请输入整数天数，例如 7。": "Enter a whole number of days, for example 7.",
    "截图保留天数须在 {min}–{max} 天之间。": "Screenshot retention must be between {min} and {max} days.",
    "启动器路径过长（最多 {max} 个字符）。": "The launcher path is too long (maximum {max} characters).",
    "启动器路径包含无效字符。": "The launcher path contains invalid characters.",
    "请填写绝对路径，例如 D:\\Games\\SilverPalaceLauncherGlobal.exe。": "Enter an absolute path, for example D:\\Games\\SilverPalaceLauncherGlobal.exe.",
    "启动器路径必须指向 .exe 文件。": "The launcher path must point to an .exe file.",
    "启动参数过长（最多 {max} 个字符）。": "Launch arguments are too long (maximum {max} characters).",
    "启动参数包含无效的控制字符。": "Launch arguments contain invalid control characters.",
    # backend validation / operation errors
    "值格式无效。": "Invalid value format.",
    "开关值无效。": "Invalid switch value.",
    "界面语言选项无效。": "Invalid interface language option.",
    "包含未知的设置项。": "The request contains an unknown setting.",
    "请求格式无效。": "The request format is invalid.",
    "确认标记无效。": "The confirmation flag is invalid.",
    "找不到该启动器文件，请检查路径是否正确。": "The launcher file was not found. Check the path.",
    "启动器路径指向的不是文件，请选择可执行文件。": "The launcher path is not a file. Choose an executable.",
    "读取设置失败，请稍后重试。": "Could not read settings. Please try again.",
    "写入配置失败，设置未保存。": "Could not write configuration; nothing was saved.",
    "保存设置失败，请稍后重试。": "Could not save settings. Please try again.",
    "当前有任务正在运行，请稍后再启动游戏。": "A task is currently running. Try launching the game again when it finishes.",
    "无法发起启动游戏请求。": "Could not request a game launch.",
    "无法打开原生文件选择器。": "Could not open the native file picker.",
    "找不到要打开的目录。": "The folder to open could not be found.",
    "打开目录失败。": "Could not open the folder.",
    "无法校验启动器路径。": "Could not verify the launcher path.",
    "保存截图设置前需要确认清理旧截图。": "Confirm screenshot cleanup before saving these settings.",
    # save notices
    "界面语言将在重启 CSP 后生效。": "Interface language will take effect after CSP restarts.",
    "预览刷新间隔已立即应用。": "Preview refresh interval applied immediately.",
    "自动最小化将在下次任务运行时生效。": "Auto-minimize will apply on the next task run.",
    "已按新策略清理 {n} 张旧截图。": "Cleanup complete: {n} old screenshots removed.",
    "旧截图已按新策略检查，无需清理。": "Old screenshots checked under the new policy; nothing needed removal.",
    "自动清理已关闭，现有旧截图不会被删除。": "Auto-clean is off; existing old screenshots were not removed.",
    "UID 遮挡设置将用于之后保存的截图。": "UID masking will apply to screenshots saved from now on.",
    "启动器设置将在下次启动游戏时使用。": "Launcher settings will be used the next time the game starts.",
    "截图清理未能完成，请查看日志。": "Screenshot cleanup could not finish; check Logs.",
    # confirmation dialog
    "确认清理旧截图？": "Clean up old screenshots?",
    "保存截图设置后，CSP 会立即按新策略清理旧截图。此操作不可撤销。": "Saving screenshot settings immediately applies the new retention policy. This cannot be undone.",
    "将保留最近 {n} 天内的截图；仅清理 shots\\ 内由 CSP 自动生成且已过期的图片，手动图片与其他目录不受影响。": "Keeps screenshots from the latest {n} days; removes only expired CSP-generated images under shots\\; manual images and other folders are untouched.",
    "取消，暂不保存": "Cancel without saving",
    "确认清理并保存": "Clean up and save",
    # toasts
    "请先保存更改，再启动游戏。": "Save your changes before launching the game.",
    "已请求启动游戏，进度见日志。": "Launch requested; see Logs for progress.",
}

def _translate(key: str, **fmt: Any) -> str:
    """Translate one settings source string using the runtime UI language."""
    if i18n.current() == "en":
        text = i18n.ZH_TO_EN.get(key) or SETTINGS_EN.get(key) or key
    else:
        text = key
    if fmt:
        try:
            return text.format(**fmt)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def settings_labels() -> dict[str, str]:
    """All page strings for the current runtime language (never raises)."""
    return {key: _translate(key) for key in SETTINGS_EN}


# --------------------------------------------------------------------------- #
# Errors raised by controllers
# --------------------------------------------------------------------------- #

class SettingsValidationError(ValueError):
    """A patch value is missing/invalid; the bridge turns this into a DTO."""

    def __init__(self, field: str | None, reason: str):
        super().__init__(reason)
        self.field = field
        self.reason = reason


class SettingsOperationError(Exception):
    """A controller-side failure with a safe, enumerable error code."""

    def __init__(self, code: str, field: str | None = None):
        super().__init__(code)
        self.code = code
        self.field = field


# --------------------------------------------------------------------------- #
# Pure normalization / validation
# --------------------------------------------------------------------------- #

def _is_integral(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value) and value.is_integer()


def _bounded_int(value: Any, default: int, low: int, high: int) -> int:
    """View-model normalization for values already present in config.json."""
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        n = value
    elif isinstance(value, float) and math.isfinite(value) and value.is_integer():
        n = int(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text or not text.isdigit():
            return default
        try:
            n = int(text, 10)
        except ValueError:
            return default
    else:
        return default
    return max(low, min(high, n))


def normalize_loaded(raw: Any) -> dict[str, Any]:
    """Return a safe, bounded view of the eight scalar settings.

    This never mutates config and never writes.  Out-of-range legacy values are
    displayed clamped to the same ranges the native widgets enforce.
    """
    src = raw if isinstance(raw, dict) else {}
    lang = src.get("language")
    if not isinstance(lang, str) or lang not in LANGUAGE_OPTIONS:
        lang = DEFAULTS["language"]
    out: dict[str, Any] = {"language": lang}
    for key in BOOL_FIELDS:
        value = src.get(key)
        out[key] = value if isinstance(value, bool) else DEFAULTS[key]
    out["preview_ms"] = _bounded_int(src.get("preview_ms"), DEFAULTS["preview_ms"],
                                     PREVIEW_MIN_MS, PREVIEW_MAX_MS)
    out["keep_days"] = _bounded_int(src.get("keep_days"), DEFAULTS["keep_days"],
                                    KEEP_DAYS_MIN, KEEP_DAYS_MAX)
    for key, limit in (("launcher_exe", MAX_PATH_CHARS), ("extra_args", MAX_ARGS_CHARS)):
        value = src.get(key)
        out[key] = value.strip()[:limit] if isinstance(value, str) else ""
    # Keep a stable key order for JSON consumers and diffs.
    return {key: out[key] for key in FIELDS}


def _has_control(text: str, *, del_char: bool = False) -> bool:
    for ch in text:
        code = ord(ch)
        if code < 32 or (del_char and code == 127):
            return True
    return False


def _validate_path_text(text: str) -> None:
    if len(text) > MAX_PATH_CHARS:
        raise SettingsValidationError("launcher_exe", "too_long")
    if _has_control(text, del_char=True) or any(ch in _INVALID_PATH_CHARS for ch in text):
        raise SettingsValidationError("launcher_exe", "invalid_characters")
    if not _ABS_RE.match(text):
        raise SettingsValidationError("launcher_exe", "not_absolute")
    if not text.lower().endswith(".exe"):
        raise SettingsValidationError("launcher_exe", "not_exe")


def validate_patch(patch: Any) -> dict[str, Any]:
    """Strictly validate a renderer patch; return only accepted fields.

    Unknown keys are rejected instead of ignored.  Numeric strings are rejected
    here (the page converts validated input to a Number); integer-valued JSON
    floats such as 500.0 are accepted because QWebChannel may deliver them so.
    """
    if not isinstance(patch, dict):
        raise SettingsValidationError(None, "invalid_request")
    for key in patch:
        if not isinstance(key, str) or key not in FIELDS:
            raise SettingsValidationError(None, "unknown_field")

    clean: dict[str, Any] = {}
    for field in FIELDS:
        if field not in patch:
            continue
        value = patch[field]
        if field == "language":
            if not isinstance(value, str) or value not in LANGUAGE_OPTIONS:
                raise SettingsValidationError(field, "invalid_option")
            clean[field] = value
        elif field in BOOL_FIELDS:
            if not isinstance(value, bool):
                raise SettingsValidationError(field, "not_boolean")
            clean[field] = value
        elif field in ("preview_ms", "keep_days"):
            if not _is_integral(value):
                raise SettingsValidationError(field, "not_integer")
            n = int(value)
            low, high = ((PREVIEW_MIN_MS, PREVIEW_MAX_MS) if field == "preview_ms"
                         else (KEEP_DAYS_MIN, KEEP_DAYS_MAX))
            if n < low or n > high:
                raise SettingsValidationError(field, "out_of_range")
            clean[field] = n
        elif field == "launcher_exe":
            if not isinstance(value, str):
                raise SettingsValidationError(field, "invalid_type")
            text = value.strip()
            if text:
                _validate_path_text(text)
            clean[field] = text
        elif field == "extra_args":
            if not isinstance(value, str):
                raise SettingsValidationError(field, "invalid_type")
            text = value.strip()
            if len(text) > MAX_ARGS_CHARS:
                raise SettingsValidationError(field, "too_long")
            if _has_control(text, del_char=True):
                raise SettingsValidationError(field, "invalid_characters")
            clean[field] = text
    return clean


# --------------------------------------------------------------------------- #
# Structured errors
# --------------------------------------------------------------------------- #

_REASON_MESSAGES: dict[tuple[str | None, str], str] = {
    ("preview_ms", "not_integer"): "请输入整数毫秒值，例如 1200。",
    ("preview_ms", "out_of_range"): "预览刷新间隔须在 {min}–{max} 毫秒之间。",
    ("keep_days", "not_integer"): "请输入整数天数，例如 7。",
    ("keep_days", "out_of_range"): "截图保留天数须在 {min}–{max} 天之间。",
    ("launcher_exe", "too_long"): "启动器路径过长（最多 {max} 个字符）。",
    ("launcher_exe", "invalid_characters"): "启动器路径包含无效字符。",
    ("launcher_exe", "not_absolute"): "请填写绝对路径，例如 D:\\Games\\SilverPalaceLauncherGlobal.exe。",
    ("launcher_exe", "not_exe"): "启动器路径必须指向 .exe 文件。",
    ("extra_args", "too_long"): "启动参数过长（最多 {max} 个字符）。",
    ("extra_args", "invalid_characters"): "启动参数包含无效的控制字符。",
    (None, "invalid_request"): "请求格式无效。",
    (None, "unknown_field"): "包含未知的设置项。",
    (None, "invalid_flag"): "确认标记无效。",
    (None, "invalid_type"): "值格式无效。",
    (None, "not_boolean"): "开关值无效。",
    (None, "invalid_option"): "界面语言选项无效。",
}

_GENERAL_MESSAGES: dict[str, str] = {
    "snapshot_failed": "读取设置失败，请稍后重试。",
    "invalid_argument": "请求格式无效。",
    "validation_failed": "值格式无效。",
    "save_failed": "保存设置失败，请稍后重试。",
    "persist_failed": "写入配置失败，设置未保存。",
    "launcher_not_found": "找不到该启动器文件，请检查路径是否正确。",
    "launcher_not_file": "启动器路径指向的不是文件，请选择可执行文件。",
    "launcher_check_failed": "无法校验启动器路径。",
    "busy": "当前有任务正在运行，请稍后再启动游戏。",
    "launch_unavailable": "无法发起启动游戏请求。",
    "launch_failed": "无法发起启动游戏请求。",
    "dialog_failed": "无法打开原生文件选择器。",
    "path_missing": "找不到要打开的目录。",
    "open_dir_failed": "打开目录失败。",
    "confirmation_required": "保存截图设置前需要确认清理旧截图。",
    "default": "操作失败，请稍后重试。",
}


def _error(code: str, *, field: str | None = None, reason: str | None = None,
           message_key: str | None = None, **fmt: Any) -> dict[str, Any]:
    key = message_key or _GENERAL_MESSAGES.get(code) or _GENERAL_MESSAGES["default"]
    err: dict[str, Any] = {"code": code, "message": _translate(key, **fmt)}
    if field:
        err["field"] = field
    if reason:
        err["reason"] = reason
    return {"ok": False, "error": err}


def _validation_error(exc: SettingsValidationError) -> dict[str, Any]:
    field, reason = exc.field, exc.reason
    key = _REASON_MESSAGES.get((field, reason))
    if key is None:
        key = _REASON_MESSAGES.get((None, reason), "值格式无效。")
    fmt: dict[str, Any] = {}
    if field == "preview_ms":
        fmt = {"min": PREVIEW_MIN_MS, "max": PREVIEW_MAX_MS}
    elif field == "keep_days":
        fmt = {"min": KEEP_DAYS_MIN, "max": KEEP_DAYS_MAX}
    elif field == "launcher_exe" and reason == "too_long":
        fmt = {"max": MAX_PATH_CHARS}
    elif field == "extra_args" and reason == "too_long":
        fmt = {"max": MAX_ARGS_CHARS}
    field_out = field if field in FIELDS else None
    return _error("validation_failed", field=field_out, reason=reason, message_key=key, **fmt)


# --------------------------------------------------------------------------- #
# QWebChannel object
# --------------------------------------------------------------------------- #

class SettingsWebBridge(BackdropBridgeMixin):
    """Whitelisted, validating bridge registered as ``cspSettings``.

    Controller protocol (duck-typed, only these methods are ever called):
      * read() -> dict of the eight scalar settings
      * commit(values, changed) -> {"cleanup": {...}} | {}   (may raise)
      * check_launcher(path) -> None | "launcher_not_found" | "launcher_not_file"
      * choose_launcher(initial_path) -> str | None
      * open_directory(kind) -> None   (kind is one of OPEN_KINDS)
      * launch_game() -> None
      * get_paths() -> {"root","config","shots","logs","templates": str}
    All controller exceptions are converted to small structured errors; no
    exception text, stack trace or arbitrary object ever crosses the channel.
    """

    def __init__(self, controller: Any, parent: QObject | None = None):
        super().__init__(parent)
        self._controller = controller

    # -- helpers ----------------------------------------------------------- #
    def _paths_dto(self) -> dict[str, str]:
        try:
            raw = self._controller.get_paths()
        except Exception:
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        out: dict[str, str] = {}
        for key in PATH_KEYS:
            value = raw.get(key)
            out[key] = value[:MAX_PATH_CHARS] if isinstance(value, str) else ""
        return out

    # -- slots ------------------------------------------------------------- #
    @Slot(result="QVariant")
    def get_snapshot(self):
        try:
            raw = self._controller.read()
        except Exception:
            return _error("snapshot_failed")
        try:
            settings = normalize_loaded(raw)
            lang = i18n.current()
            if lang not in ("zh", "en"):
                lang = "zh"
            labels = settings_labels()
            return {
                "ok": True,
                "language": lang,
                "labels": labels,
                "settings": settings,
                "defaults": {key: DEFAULTS[key] for key in FIELDS},
                "limits": {
                    "preview_min": PREVIEW_MIN_MS,
                    "preview_max": PREVIEW_MAX_MS,
                    "keep_days_min": KEEP_DAYS_MIN,
                    "keep_days_max": KEEP_DAYS_MAX,
                    "max_path_chars": MAX_PATH_CHARS,
                    "max_args_chars": MAX_ARGS_CHARS,
                },
                "runtime": {
                    "language": lang,
                    "language_label": "English" if lang == "en" else "简体中文",
                },
                "paths": self._paths_dto(),
            }
        except Exception:
            return _error("snapshot_failed")

    @Slot("QVariant", "QVariant", result="QVariant")
    def save_settings(self, patch, confirm_cleanup):
        if not isinstance(patch, dict):
            return _error("invalid_argument", reason="invalid_request",
                          message_key="请求格式无效。")
        if not isinstance(confirm_cleanup, bool):
            return _error("invalid_argument", reason="invalid_flag",
                          message_key="确认标记无效。")
        try:
            clean = validate_patch(patch)
        except SettingsValidationError as exc:
            return _validation_error(exc)

        # File existence is a controller concern (native filesystem).  Syntax
        # and ranges were already checked above.
        if clean.get("launcher_exe"):
            checker = getattr(self._controller, "check_launcher", None)
            if not callable(checker):
                return _error("launcher_check_failed", field="launcher_exe")
            try:
                code = checker(clean["launcher_exe"])
            except Exception:
                code = "launcher_check_failed"
            if code:
                if code not in ("launcher_not_found", "launcher_not_file", "launcher_check_failed"):
                    code = "launcher_check_failed"
                return _error(code, field="launcher_exe", reason=code)

        try:
            current = normalize_loaded(self._controller.read())
        except Exception:
            return _error("snapshot_failed")
        changed = [f for f in FIELDS if f in clean and clean[f] != current[f]]
        if not changed:
            return {"ok": True, "changed": [], "settings": current, "notices": [],
                    "cleanup": None, "restart_required": False}
        target = dict(current)
        target.update(clean)

        shots_changed = any(f in changed for f in SHOT_FIELDS)
        if shots_changed and target["auto_cleanup"] and not confirm_cleanup:
            return {
                "ok": False,
                "error": {
                    "code": "confirmation_required",
                    "field": "screenshots",
                    "message": _translate("保存截图设置前需要确认清理旧截图。"),
                },
                "pending": {"keep_days": target["keep_days"]},
            }

        try:
            result = self._controller.commit(target, tuple(changed))
        except SettingsOperationError as exc:
            code = exc.code if isinstance(exc.code, str) else "save_failed"
            if code not in ("persist_failed", "save_failed", "launcher_not_found", "launcher_not_file"):
                code = "save_failed"
            return _error(code, field="launcher_exe" if code.startswith("launcher_") else None)
        except Exception:
            return _error("save_failed")

        cleanup_out = None
        cleanup_notices: list[str] = []
        if isinstance(result, dict) and isinstance(result.get("cleanup"), dict):
            raw_cleanup = result["cleanup"]
            ran = bool(raw_cleanup.get("ran", True))
            ok = bool(raw_cleanup.get("ok", True))
            skipped = bool(raw_cleanup.get("skipped", False))
            removed = raw_cleanup.get("removed_count", 0)
            if isinstance(removed, bool) or not isinstance(removed, int) or removed < 0:
                removed = 0
            cleanup_out = {"ran": ran, "ok": ok, "removed_count": removed, "skipped": skipped}
            if ran and not ok:
                cleanup_notices.append(_translate("截图清理未能完成，请查看日志。"))
            elif ran and ok and not skipped:
                if removed > 0:
                    cleanup_notices.append(_translate("已按新策略清理 {n} 张旧截图。", n=removed))
                else:
                    cleanup_notices.append(_translate("旧截图已按新策略检查，无需清理。"))

        try:
            actual = normalize_loaded(self._controller.read())
        except Exception:
            actual = target

        notices: list[str] = []
        if "language" in changed:
            notices.append(_translate("界面语言将在重启 CSP 后生效。"))
        if "preview_ms" in changed:
            notices.append(_translate("预览刷新间隔已立即应用。"))
        if "auto_minimize" in changed:
            notices.append(_translate("自动最小化将在下次任务运行时生效。"))
        notices.extend(cleanup_notices)
        if "auto_cleanup" in changed and not target["auto_cleanup"]:
            notices.append(_translate("自动清理已关闭，现有旧截图不会被删除。"))
        if "mask_uid" in changed:
            notices.append(_translate("UID 遮挡设置将用于之后保存的截图。"))
        if any(f in changed for f in LAUNCH_FIELDS):
            notices.append(_translate("启动器设置将在下次启动游戏时使用。"))

        return {
            "ok": True,
            "changed": changed,
            "settings": actual,
            "notices": notices,
            "cleanup": cleanup_out,
            "restart_required": "language" in changed,
        }

    # -- interface appearance (local raster backdrop) ----------------------- #
    def _appearance_service(self):
        getter = getattr(self._controller, "get_backdrop_service", None)
        if not callable(getter):
            return None
        try:
            service = getter()
        except Exception:
            return None
        return service if hasattr(service, "settings") else None

    @Slot(result="QVariant")
    def get_appearance_settings(self):
        """Settings form DTO. The full path is only returned to this trusted local page."""
        service = self._appearance_service()
        if service is None:
            return _error("appearance_unavailable", field="appearance",
                          message_key="界面外观服务当前不可用。")
        try:
            lang = "en" if i18n.current() == "en" else "zh"
            return {
                "ok": True,
                "language": lang,
                "settings": service.settings(),
                "defaults": {key: ub.BACKDROP_DEFAULTS[key] for key in ub.BACKDROP_FIELDS},
                "runtime": service.runtime_state(),
                "limits": {
                    "max_path_chars": ub.MAX_PATH_CHARS,
                    "max_file_bytes": ub.MAX_FILE_BYTES,
                    "max_file_mb": ub.MAX_FILE_BYTES // (1024 * 1024),
                    "max_pixels": ub.MAX_SOURCE_PIXELS,
                    "max_side": ub.MAX_SOURCE_SIDE,
                    "max_output_edge": ub.MAX_OUTPUT_EDGE,
                    "max_data_url_bytes": ub.MAX_DATA_URL_BYTES,
                    "formats": list(ub.ALLOWED_FORMATS),
                    "fits": list(ub.ALLOWED_FITS),
                    "positions": list(ub.ALLOWED_POSITIONS),
                },
            }
        except Exception:
            return _error("snapshot_failed")

    @Slot("QVariant", result="QVariant")
    def preview_appearance(self, draft):
        """Validate/decode a renderer draft; never persists or broadcasts it."""
        if not isinstance(draft, dict):
            return _error("invalid_argument", field="appearance", reason="invalid_request",
                          message_key="背景外观设置无效。")
        service = self._appearance_service()
        if service is None:
            return _error("appearance_unavailable", field="appearance",
                          message_key="界面外观服务当前不可用。")
        try:
            clean = service.validate_candidate(draft)
            runtime = service.prepare_settings(clean)
            return {"ok": True, "appearance": runtime}
        except (ub.BackdropError, ub.BackdropValidationError) as exc:
            return appearance_error_dto(exc)
        except Exception:
            return appearance_error_dto(ub.BackdropError("internal_error"))

    @Slot("QVariant", result="QVariant")
    def save_appearance(self, draft):
        """Validate, persist to ui.background_* and broadcast to open pages."""
        if not isinstance(draft, dict):
            return _error("invalid_argument", field="appearance", reason="invalid_request",
                          message_key="背景外观设置无效。")
        service = self._appearance_service()
        committer = getattr(self._controller, "commit_appearance", None)
        if service is None or not callable(committer):
            return _error("appearance_unavailable", field="appearance",
                          message_key="界面外观服务当前不可用。")
        try:
            clean = service.validate_candidate(draft)
            # Decode and cache BEFORE touching config: invalid paths never persist.
            service.prepare_settings(clean)
        except (ub.BackdropError, ub.BackdropValidationError) as exc:
            return appearance_error_dto(exc)
        except Exception:
            return appearance_error_dto(ub.BackdropError("internal_error"))
        try:
            committer(clean)
        except SettingsOperationError as exc:
            code = exc.code if exc.code in ("persist_failed", "save_failed") else "save_failed"
            return _error(code, field="appearance")
        except Exception:
            return _error("save_failed", field="appearance")
        try:
            runtime = service.runtime_state()
            actual = service.settings()
            lang = "en" if i18n.current() == "en" else "zh"
            notice = ("Appearance saved and applied to the open pages."
                      if lang == "en" else "外观已保存，并应用到已打开的页面。")
            return {"ok": True, "appearance": runtime, "settings": actual, "notices": [notice]}
        except Exception:
            return {"ok": True, "notices": []}

    @Slot("QVariant", result="QVariant")
    def choose_background(self, initial_path):
        if not isinstance(initial_path, str) or len(initial_path) > ub.MAX_PATH_CHARS:
            return _error("invalid_argument", reason="invalid_type", message_key="值格式无效。")
        chooser = getattr(self._controller, "choose_background", None)
        if not callable(chooser):
            return _error("dialog_failed")
        try:
            path = chooser(initial_path.strip())
        except Exception:
            return _error("dialog_failed")
        if path is None or path == "":
            return {"ok": True, "cancelled": True, "path": None}
        if not isinstance(path, str) or len(path) > ub.MAX_PATH_CHARS:
            return _error("dialog_failed")
        return {"ok": True, "cancelled": False, "path": path}

    @Slot("QVariant", result="QVariant")
    def choose_launcher(self, initial_path):
        if not isinstance(initial_path, str) or len(initial_path) > MAX_PATH_CHARS:
            return _error("invalid_argument", reason="invalid_type", message_key="值格式无效。")
        chooser = getattr(self._controller, "choose_launcher", None)
        if not callable(chooser):
            return _error("dialog_failed")
        try:
            path = chooser(initial_path.strip())
        except Exception:
            return _error("dialog_failed")
        if path is None or path == "":
            return {"ok": True, "cancelled": True, "path": None}
        if not isinstance(path, str) or len(path) > MAX_PATH_CHARS:
            return _error("dialog_failed")
        return {"ok": True, "cancelled": False, "path": path}

    @Slot("QVariant", result="QVariant")
    def open_directory(self, kind):
        if not isinstance(kind, str) or kind not in OPEN_KINDS:
            return _error("invalid_argument", reason="invalid_type", message_key="值格式无效。")
        opener = getattr(self._controller, "open_directory", None)
        if not callable(opener):
            return _error("open_dir_failed")
        try:
            opener(kind)
        except SettingsOperationError as exc:
            code = exc.code if exc.code in ("path_missing", "open_dir_failed") else "open_dir_failed"
            return _error(code)
        except Exception:
            return _error("open_dir_failed")
        return {"ok": True}

    @Slot(result="QVariant")
    def launch_game(self):
        launcher = getattr(self._controller, "launch_game", None)
        if not callable(launcher):
            return _error("launch_unavailable")
        try:
            launcher()
        except SettingsOperationError as exc:
            code = exc.code if exc.code in ("busy", "launch_unavailable", "launch_failed") else "launch_failed"
            return _error(code)
        except Exception:
            return _error("launch_failed")
        return {"ok": True, "accepted": True}


# --------------------------------------------------------------------------- #
# Native adapter (not installed automatically; see integration notes)
# --------------------------------------------------------------------------- #

def _read_host_cfg(cfg: dict) -> dict[str, Any]:
    ui = cfg.get("ui") if isinstance(cfg.get("ui"), dict) else {}
    launch = cfg.get("launch") if isinstance(cfg.get("launch"), dict) else {}
    shots = cfg.get("shots") if isinstance(cfg.get("shots"), dict) else {}
    return {
        "language": ui.get("language", DEFAULTS["language"]),
        "auto_minimize": ui.get("auto_minimize", DEFAULTS["auto_minimize"]),
        "preview_ms": ui.get("preview_ms", DEFAULTS["preview_ms"]),
        "launcher_exe": launch.get("launcher_exe", DEFAULTS["launcher_exe"]),
        "extra_args": launch.get("extra_args", DEFAULTS["extra_args"]),
        "auto_cleanup": shots.get("auto_cleanup", DEFAULTS["auto_cleanup"]),
        "keep_days": shots.get("keep_days", DEFAULTS["keep_days"]),
        "mask_uid": shots.get("mask_uid", DEFAULTS["mask_uid"]),
    }


def _write_host_cfg(cfg: dict, values: dict[str, Any]) -> None:
    for name in ("ui", "launch", "shots"):
        if not isinstance(cfg.get(name), dict):
            cfg[name] = {}
    cfg["ui"]["language"] = values["language"]
    cfg["ui"]["auto_minimize"] = bool(values["auto_minimize"])
    cfg["ui"]["preview_ms"] = int(values["preview_ms"])
    cfg["launch"]["launcher_exe"] = values["launcher_exe"]
    cfg["launch"]["extra_args"] = values["extra_args"]
    cfg["shots"]["auto_cleanup"] = bool(values["auto_cleanup"])
    cfg["shots"]["keep_days"] = int(values["keep_days"])
    cfg["shots"]["mask_uid"] = bool(values["mask_uid"])


class MainWindowSettingsController:
    """Adapter over the existing MainWindow + sc.config + sc.shots_cleanup.

    Integration: ``controller = MainWindowSettingsController(main_window)`` and
    register ``SettingsWebBridge(controller)`` as ``cspSettings`` in the host's
    QWebChannel.  Every write still goes through the existing config.json and
    the native widgets/timer are synchronised when they exist, so the legacy
    Qt settings page and task runner stay in agreement.
    """

    def __init__(self, host: Any, *, config_module: Any = None,
                 cleanup: Callable[..., dict] | None = None,
                 open_path: Callable[[str], Any] | None = None):
        self._host = host
        if config_module is None:
            from sc import config as config_module  # local import: no I/O at import time
        self._config = config_module
        self._cleanup = cleanup
        self._open_path = open_path

    # -- data ------------------------------------------------------------- #
    def read(self) -> dict[str, Any]:
        cfg = getattr(self._host, "cfg", None)
        return _read_host_cfg(cfg if isinstance(cfg, dict) else {})

    def get_paths(self) -> dict[str, str]:
        root = str(getattr(self._config, "ROOT", "") or "")
        return {
            "root": root,
            "config": "config.json",
            "shots": "shots\\",
            "logs": "logs\\",
            "templates": "templates\\",
        }

    # -- interface appearance --------------------------------------------- #
    def get_backdrop_service(self):
        return backdrop_service_for(self._host)

    def commit_appearance(self, values: dict[str, Any]) -> None:
        """Persist the six ui.* appearance keys, rollback on failure and notify.

        The key-by-key rollback lives in the shared pure helper so the native
        settings panel and this optional HTML bridge cannot drift.  No path or
        image bytes are logged; only a neutral audit line is emitted.  After a
        successful save, already-created HTML pages refresh through the Web
        service and the native backdrop (if any) reloads the saved picture.
        """
        cfg = getattr(self._host, "cfg", None)
        try:
            ub.commit_ui_settings(cfg, values, self._config.save)
        except Exception:
            raise SettingsOperationError("persist_failed") from None
        service = backdrop_service_for(self._host)
        service.broadcast()
        native = getattr(self._host, "native_backdrop", None)
        reload_native = getattr(native, "reload_saved", None)
        if callable(reload_native):
            try:
                reload_native()
            except Exception:
                pass
        self._log("界面外观设置已保存并应用。", "ok")

    def choose_background(self, initial_path: str) -> str | None:
        from PySide6.QtWidgets import QFileDialog

        start_dir = ""
        cleaned = ub.strip_quotes(initial_path)
        if cleaned:
            parent = os.path.dirname(cleaned)
            if parent and os.path.isdir(parent):
                start_dir = parent
        title = i18n.tr("选择背景图片")
        name_filter = i18n.tr("图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)")
        path, _selected = QFileDialog.getOpenFileName(self._host, title, start_dir, name_filter)
        return path or None

    def check_launcher(self, path: str) -> str | None:
        try:
            if os.path.isdir(path):
                return "launcher_not_file"
            if os.path.isfile(path):
                return None
            return "launcher_not_found"
        except OSError:
            return "launcher_check_failed"

    # -- helpers ---------------------------------------------------------- #
    def _log(self, message: str, level: str = "info") -> None:
        logger = getattr(self._host, "log", None)
        if callable(logger):
            try:
                logger(message, level)
            except Exception:
                pass

    def _sync_widgets(self, values: dict[str, Any]) -> None:
        host = self._host

        def _set(attr: str, apply: Callable[[Any], None]) -> None:
            widget = getattr(host, attr, None)
            if widget is None:
                return
            try:
                old = widget.blockSignals(True)
                try:
                    apply(widget)
                finally:
                    widget.blockSignals(old)
            except Exception:
                pass

        _set("cb_language", lambda w: w.setCurrentIndex(w.findData(values["language"]))
             if w.findData(values["language"]) >= 0 else None)
        _set("chk_min", lambda w: w.setChecked(values["auto_minimize"]))
        _set("ed_preview", lambda w: w.setText(str(values["preview_ms"])))
        _set("ed_launcher", lambda w: w.setText(values["launcher_exe"]))
        _set("ed_launch_args", lambda w: w.setText(values["extra_args"]))
        _set("chk_shots", lambda w: w.setChecked(values["auto_cleanup"]))
        _set("sp_shot_days", lambda w: w.setValue(values["keep_days"]))
        _set("chk_mask_uid", lambda w: w.setChecked(values["mask_uid"]))

    def _run_cleanup(self) -> dict[str, Any]:
        cleanup = self._cleanup
        if cleanup is None:
            from sc.shots_cleanup import auto_cleanup as cleanup
        logfn = getattr(self._host, "_log_any", None)
        try:
            if callable(logfn):
                res = cleanup(cfg=self._host.cfg, log=logfn)
            else:
                res = cleanup(cfg=self._host.cfg)
            ran, ok, skipped, removed = True, True, False, 0
            if isinstance(res, dict):
                skipped = bool(res.get("skip", False))
                raw_removed = res.get("removed_count", 0)
                if isinstance(raw_removed, int) and not isinstance(raw_removed, bool) and raw_removed > 0:
                    removed = raw_removed
            if removed:
                self._log(f"已清理 {removed} 张旧截图", "ok")
            return {"ran": ran, "ok": ok, "removed_count": removed, "skipped": skipped}
        except Exception as exc:  # cleanup is best-effort, same as on_shots_cfg
            self._log(f"截图清理执行失败：{exc}", "warn")
            return {"ran": True, "ok": False, "removed_count": 0, "skipped": False}

    # -- writes / actions ------------------------------------------------- #
    def commit(self, values: dict[str, Any], changed: tuple[str, ...]) -> dict[str, Any]:
        cfg = getattr(self._host, "cfg", None)
        if not isinstance(cfg, dict):
            raise SettingsOperationError("persist_failed")
        old = self.read()
        try:
            _write_host_cfg(cfg, values)
        except Exception:
            try:
                _write_host_cfg(cfg, old)
            except Exception:
                pass
            raise SettingsOperationError("persist_failed") from None
        try:
            self._config.save(cfg)
        except Exception:
            # In-memory config must not claim a value that never reached disk.
            try:
                _write_host_cfg(cfg, old)
            except Exception:
                pass
            raise SettingsOperationError("persist_failed") from None

        changed_set = set(changed)
        self._sync_widgets(values)

        if "language" in changed_set:
            self._log("界面语言已保存，重启助手后生效。 / Interface language saved. Restart the assistant to apply.", "ok")
            status = getattr(self._host, "status", None)
            if status is not None:
                try:
                    status.setText("重启后生效 / Restart to apply")
                except Exception:
                    pass
        if "preview_ms" in changed_set:
            timer = getattr(self._host, "t_preview", None)
            if timer is not None:
                try:
                    timer.start(int(values["preview_ms"]))
                except Exception:
                    pass
        cleanup_result = None
        if any(f in changed_set for f in SHOT_FIELDS):
            cleanup_result = self._run_cleanup()
        if changed_set & set(LAUNCH_FIELDS):
            exe = values["launcher_exe"]
            args = values["extra_args"]
            self._log(f"游戏启动器路径已保存：{exe or '自动检测'}"
                      + (f"（参数：{args}）" if args else ""), "ok")
        return {"cleanup": cleanup_result}

    def choose_launcher(self, initial_path: str) -> str | None:
        from PySide6.QtWidgets import QFileDialog

        start_dir = ""
        if initial_path:
            parent = os.path.dirname(initial_path)
            if parent and os.path.isdir(parent):
                start_dir = parent
        title = i18n.tr("选择游戏启动器（SilverPalaceLauncherGlobal.exe）")
        name_filter = i18n.tr("可执行文件 (*.exe)")
        path, _selected = QFileDialog.getOpenFileName(self._host, title, start_dir, name_filter)
        return path or None

    def open_directory(self, kind: str) -> None:
        root = str(getattr(self._config, "ROOT", "") or "")
        targets = {
            "root": root,
            "shots": os.path.join(root, "shots"),
            "logs": os.path.join(root, "logs"),
            "templates": os.path.join(root, "templates"),
        }
        path = targets.get(kind)
        if not path or not os.path.isdir(path):
            raise SettingsOperationError("path_missing")
        try:
            if self._open_path is not None:
                self._open_path(path)
            else:
                opener = getattr(os, "startfile", None)
                if not callable(opener):
                    raise OSError("os.startfile unavailable")
                opener(path)
        except Exception:
            raise SettingsOperationError("open_dir_failed") from None

    def launch_game(self) -> None:
        host = self._host
        if bool(getattr(host, "busy", False)):
            raise SettingsOperationError("busy")
        launcher = getattr(host, "do_launch_game", None)
        if not callable(launcher):
            raise SettingsOperationError("launch_unavailable")
        try:
            launcher()
        except Exception:
            raise SettingsOperationError("launch_failed") from None


__all__ = [
    "DEFAULTS", "FIELDS", "SETTINGS_EN", "SettingsWebBridge", "SettingsValidationError",
    "SettingsOperationError", "MainWindowSettingsController", "normalize_loaded",
    "validate_patch", "settings_labels", "PREVIEW_MIN_MS", "PREVIEW_MAX_MS",
    "KEEP_DAYS_MIN", "KEEP_DAYS_MAX", "MAX_PATH_CHARS", "MAX_ARGS_CHARS", "OPEN_KINDS",
]
