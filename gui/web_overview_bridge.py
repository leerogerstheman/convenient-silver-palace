"""Whitelist QWebChannel bridge for the CSP local HTML Overview page.

Only explicit ``@Slot`` methods and two ``Signal("QVariant")`` signals are
visible to ``web/overview.html`` through the single channel object
``cspOverview``.  The page never sees the MainWindow, the existing ``Bridge``,
the config, frames as Python objects, or any arbitrary method/path.

Integration (core owns ``gui/web_host.py`` and ``gui/qt_app.py``)::

    from gui.web_overview_bridge import OverviewWebBridge
    overview = OverviewWebBridge(main_window, parent=main_window)

The bridge talks to a controller through this small, duck-typed surface, all
of which already exists on today's ``MainWindow`` (see ``qt_app.py``):

* attributes: ``busy`` (bool), ``_last_run`` (str), ``cfg`` (dict, optional)
* existing signals on ``controller.bridge``:
  ``log(str, str)``, ``busy(bool)``, ``frame(object)``, ``progress(object)``,
  ``status(object)``, ``stopped(str)``
* existing actions: ``do_launch_game()``, ``do_daily()``, ``do_dry()``,
  ``do_selftest()``, ``request_stop(reason="停止按钮")``

Nothing else is called.  Tests drive the same surface with a fake controller
and synthetic frames only; no config, gacha data, game process or screenshots
are read or written by this module.

Preview frames: the controller's existing ``frame`` signal carries the numpy
BGR array it already grabs for the native preview.  When (and only when) the
page has asked for preview and is not throttled, the bridge downsamples it to
at most ``PREVIEW_MAX_WIDTH`` px and JPEG-encodes it in memory, then emits
``preview_frame`` with a JSON-safe DTO.  Frames are never written to disk,
never leave the process and are dropped while the page is paused.
"""
from __future__ import annotations

from gui.web_backdrop import BackdropBridgeMixin

import base64
import ntpath
import threading
import time
from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

APP_VERSION = "v0.2 Beta"
EMIT_INTERVAL_MS = 80          # state pushes are coalesced to <= 12.5 Hz
PREVIEW_MAX_WIDTH = 960
PREVIEW_JPEG_QUALITY = 72
PREVIEW_MIN_INTERVAL_MS = 600  # hard ceiling ~1.6 fps even if preview_ms is tiny

try:  # QtGui ships with PySide6-Essentials (production); keep bridge importable without it.
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImage
except Exception:  # pragma: no cover - only on unusual Qt builds
    QImage = None  # type: ignore[assignment]
    QBuffer = QByteArray = QIODevice = None  # type: ignore[assignment]


# --------------------------------------------------------------------------- text
# Chinese is the source language; English is kept beside it so the Overview can
# be reviewed and extended without touching sc/i18n_catalog.py (not owned here).
STRINGS: dict[str, tuple[str, str]] = {
    # masthead / connection
    "ov.docTitle": ("概览 · Silver Palace", "Overview · Silver Palace"),
    "ov.title": ("概览", "Overview"),
    "ov.subtitle": (
        "月夜静候。值守状态、实时画面与每一步核对，尽在此处。",
        "The salon is quiet tonight. Live status, the game view and every verified step, in one place.",
    ),
    "ov.conn.connecting": ("连接中…", "Connecting…"),
    "ov.conn.connected": ("已连接", "Connected"),
    "ov.conn.error": ("连接失败", "Connection failed"),
    "ov.alert.offline": (
        "无法连接本地界面，所有操作已锁定。请重新打开助手；若问题持续，请回退到原生概览页。",
        "Cannot reach the local interface, so every action is locked. Reopen the assistant; if this persists, fall back to the native Overview.",
    ),
    # telemetry rail
    "rail.aria": ("运行环境概况", "Runtime environment"),
    "rail.window": ("游戏窗口", "Game window"),
    "rail.window.connected": ("已连接", "Connected"),
    "rail.window.detached": ("未找到", "Not found"),
    "rail.window.checking": ("检测中…", "Checking…"),
    "rail.window.detailConnected": ("{w} × {h} · 窗口 ({x}, {y})", "{w} × {h} · window ({x}, {y})"),
    "rail.window.detailAttached": ("窗口已连接", "Window attached"),
    "rail.window.detailDetached": ("请先打开 SilverPalace", "Open SilverPalace first"),
    "rail.window.detailChecking": ("正在读取窗口状态", "Reading window status"),
    "rail.screen": ("当前画面", "Current screen"),
    "rail.screen.none": ("未连接", "Not connected"),
    "rail.screen.checking": ("检测中…", "Checking…"),
    "rail.screen.occluded": ("窗口被遮挡", "Window occluded"),
    "rail.screen.detailOccluded": (
        "移开助手窗口，或开启运行时最小化",
        "Move the assistant aside or enable minimize while running",
    ),
    "rail.screen.detailCode": ("识别码 · {code}", "Detected · {code}"),
    "rail.screen.detailUnknown": ("等待画面变化后重新识别", "Will retry as the screen changes"),
    "rail.screen.detailNone": ("等待连接游戏窗口", "Waiting for the game window"),
    "rail.screen.detailChecking": ("正在识别当前画面", "Identifying the current screen"),
    "screen.menu": ("主菜单", "Main menu"),
    "screen.menu_page2": ("主菜单 · 第 2 页", "Main menu · page 2"),
    "screen.agenda": ("日程", "Agenda"),
    "screen.roaming": ("城中漫游", "City Roaming"),
    "screen.world": ("游戏世界", "Game world"),
    "screen.loading": ("加载中", "Loading"),
    "screen.map": ("大地图", "World map"),
    "screen.estate": ("地产", "Estate"),
    "screen.info": ("说明页", "Info page"),
    "screen.unknown": ("未识别", "Not recognized"),
    "rail.admin": ("权限", "Privileges"),
    "rail.admin.value": ("管理员", "Administrator"),
    "rail.admin.user": ("普通权限", "Standard user"),
    "rail.admin.checking": ("检测中…", "Checking…"),
    "rail.admin.detailOk": ("可向游戏发送鼠标与键盘输入", "Can send mouse and keyboard input"),
    "rail.admin.detailUser": ("鼠标输入可能被系统拦截", "Mouse input may be blocked by Windows"),
    "rail.admin.detailChecking": ("正在检查当前进程权限", "Checking process privileges"),
    "rail.last": ("上次运行", "Last run"),
    "rail.last.session": ("本次会话", "This session"),
    "rail.last.detailNone": ("本次会话尚无运行记录", "No runs in this session yet"),
    # preview
    "preview.aria": ("游戏实时画面预览", "Live preview of the game window"),
    "preview.imgAlt": ("游戏窗口画面预览（仅本机）", "Preview of the game window (local only)"),
    "preview.title": ("实时画面", "Live view"),
    "preview.sub": ("游戏窗口预览", "Game window preview"),
    "preview.status.live": ("实时", "Live"),
    "preview.status.waiting": ("等待画面", "Waiting for frame"),
    "preview.status.occluded": ("已遮挡", "Occluded"),
    "preview.status.stale": ("画面暂挂", "Preview held"),
    "preview.status.paused": ("已暂停", "Paused"),
    "preview.status.offline": ("界面离线", "Offline"),
    "preview.intervalTitle": ("预览刷新间隔约 {s} 秒", "Preview refreshes about every {s} s"),
    "preview.pause": ("暂停预览", "Pause preview"),
    "preview.resume": ("继续预览", "Resume preview"),
    "preview.pauseTitle": ("仅暂停本机取帧，不写入磁盘", "Only pauses local frames; nothing is saved"),
    "preview.resumeTitle": ("恢复本机实时取帧", "Resume local live frames"),
    "preview.empty.waiting": ("正在等待画面…", "Waiting for the game frame…"),
    "preview.empty.waitingHint": (
        "游戏窗口可见时，预览会按设定间隔自动更新。",
        "While the game window is visible, the preview refreshes at the configured interval.",
    ),
    "preview.empty.detached": ("尚未连接游戏窗口", "No game window connected"),
    "preview.empty.detachedHint": (
        "启动 SilverPalace 并进入游戏后，这里会显示实时预览。",
        "Launch SilverPalace and enter the game to see the live preview here.",
    ),
    "preview.empty.checking": ("正在检测游戏窗口…", "Looking for the game window…"),
    "preview.empty.checkingHint": ("连接成功后会自动显示画面。", "The preview appears as soon as the window is found."),
    "preview.empty.occluded": ("画面被窗口遮挡", "The game view is covered"),
    "preview.empty.occludedHint": (
        "移开助手窗口，或在设置中开启「运行时自动最小化」。",
        "Move the assistant aside, or enable minimize while running in Settings.",
    ),
    "preview.empty.paused": ("预览已暂停", "Preview paused"),
    "preview.empty.pausedHint": ("点击「继续预览」恢复本机取帧。", "Choose Resume preview to receive frames again."),
    "preview.empty.offline": ("无法连接到本地界面", "Cannot reach the local interface"),
    "preview.empty.offlineHint": ("请重新打开助手，或回退到原生概览页。", "Reopen the assistant, or fall back to the native Overview."),
    "preview.caption.privacy": (
        "仅在本机内存中显示，不外发、不落盘",
        "Shown in local memory only — never uploaded or saved",
    ),
    "preview.staleBadge": ("上次画面 · 实时预览暂挂", "Last frame · live preview held"),
    "preview.heldBadge": ("预览已暂停 · 保留上一帧", "Paused · showing the last frame"),
    # focus / current task
    "focus.label": ("当前任务", "Current task"),
    "focus.title.idle": ("静候指令", "Standing by"),
    "focus.title.starting": ("正在准备任务…", "Preparing task…"),
    "focus.kind.daily": ("自动日程", "Daily routine"),
    "focus.kind.dry": ("只读预演", "Read-only rehearsal"),
    "focus.kind.launch": ("计划任务", "Scheduled launch"),
    "focus.kind.selftest": ("诊断检查", "Diagnostics"),
    "focus.kind.generic": ("后台任务", "Background task"),
    "phase.idle": ("空闲", "Idle"),
    "phase.running": ("运行中", "Running"),
    "phase.stopping": ("正在停止", "Stopping"),
    "phase.done": ("已完成", "Completed"),
    "phase.issues": ("需留意", "Review"),
    "phase.stopped": ("已停止", "Stopped"),
    "phase.failed": ("出错", "Error"),
    "focus.timer.idle": ("未开始", "Not started"),
    "focus.timer.running": ("已运行 {t}", "Elapsed {t}"),
    "focus.timer.ended": ("用时 {t}", "Took {t}"),
    "focus.progress.idle": ("尚未开始", "Not started yet"),
    "focus.progress.planning": ("正在准备步骤…", "Preparing steps…"),
    "focus.progress.noSteps": ("本次任务没有分步进度", "This task has no step progress"),
    "focus.progress.meta": ("已完成 {done} / {total} 步", "{done} of {total} steps done"),
    "focus.progress.label": ("当前任务进度", "Current task progress"),
    "focus.progress.aria": ("当前任务进度：{pct}%", "Current task progress: {pct}%"),
    "focus.step.label": ("当前步骤", "Current step"),
    "focus.step.counter": ("步骤 {i} / {n}", "Step {i} of {n}"),
    "focus.step.running": ("正在执行…", "Running…"),
    "focus.step.waitingResult": ("等待实际结果…", "Waiting for the actual result…"),
    "focus.step.idleTitle": ("等待下一步指令", "Awaiting your command"),
    "focus.step.idleDetail": (
        "启动游戏或开始每日任务；每一步的预期与实际都会记录在左侧核对表中。",
        "Launch the game or start the daily routine; each step’s expectation and result is recorded in the ledger.",
    ),
    "focus.step.preparingTitle": ("正在准备工作计划", "Preparing the plan"),
    "focus.step.preparingDetail": ("正在读取步骤与预期…", "Reading steps and expectations…"),
    "focus.step.untrackedTitle": ("后台任务执行中", "Background task running"),
    "focus.step.untrackedDetail": ("这类任务不提供分步进度，完成后会更新上次运行时间。", "This task has no step progress; the last run time updates when it ends."),
    "focus.result.label": ("本次结果", "Result"),
    "focus.summary.stopping": ("正在等待当前步骤安全收尾…", "Waiting for the current step to wind down safely…"),
    "focus.summary.stopped": ("已按请求停止；已完成的步骤保留在核对表中。", "Stopped as requested; completed steps remain in the ledger."),
    "focus.summary.failed": ("任务异常结束，详情请查看运行日志。", "The task ended with an error. See the run log for details."),
    "focus.summary.finished": ("任务已结束。", "Task finished."),
    "focus.summary.report": ("报告：{name}", "Report: {name}"),
    "focus.summary.runLog": ("详情已写入运行日志。", "Details are in the run log."),
    "focus.stop": ("停止当前任务", "Stop current task"),
    "focus.stopStopping": ("正在停止…", "Stopping…"),
    "focus.stopIdleTitle": ("当前没有运行中的任务", "No task is running right now"),
    "focus.stopBusyTitle": ("请求停止；当前步骤会在安全检查点收尾", "Requests stop; the current step winds down at a safe checkpoint"),
    "focus.stopStoppingTitle": ("停止请求已发送，正在等待收尾", "Stop already requested; waiting for the task to end"),
    # quick actions
    "quick.title": ("快捷操作", "Quick actions"),
    "quick.sub": ("常用入口", "Common commands"),
    "quick.aria.list": ("辅助操作", "Secondary commands"),
    "quick.daily": ("开始每日任务", "Start daily routine"),
    "quick.dailyHint": ("按已保存的勾选执行", "Runs the saved selection"),
    "quick.dailyBusy": ("任务运行中，暂不可开始", "A task is running"),
    "quick.titleDaily": ("按已保存的每日任务勾选开始", "Start using the saved daily selection"),
    "quick.titleBusy": ("任务运行中，完成或停止后再试", "A task is running; wait for it to finish or stop it"),
    "quick.launch": ("启动游戏", "Launch game"),
    "quick.launchHint": ("计划任务 · 免 UAC", "Scheduled task · no UAC prompt"),
    "quick.launchTitle": ("通过计划任务启动游戏，不弹出 UAC", "Launch the game through a scheduled task without a UAC prompt"),
    "quick.selftest": ("环境自检", "Self-check"),
    "quick.selftestHint": ("窗口 · 截图 · OCR · 画面识别", "Window · capture · OCR · screen detect"),
    "quick.selftestTitle": ("检查窗口、截图、OCR 与画面识别是否正常", "Check the window, capture, OCR and screen detection"),
    "quick.dry": ("干跑分析", "Dry run"),
    "quick.dryHint": ("只读 · 不点击、不移动", "Read-only · no clicks or movement"),
    "quick.dryTitle": ("只读分析每日计划，不点击、不移动", "Analyse the daily plan read-only, without clicking or moving"),
    "quick.footer": ("运行时开始类操作自动锁定，停止快捷键始终有效", "Start actions lock while running; the stop hotkey always stays live"),
    # ledger
    "ledger.aria": ("任务状态：预期与实际", "Task status: expected and actual"),
    "ledger.title": ("任务状态", "Task status"),
    "ledger.sub": ("预期 / 实际", "Expected / Actual"),
    "ledger.col.step": ("步骤", "Step"),
    "ledger.col.status": ("状态", "Status"),
    "ledger.col.expected": ("预期", "Expected"),
    "ledger.col.actual": ("实际 / 说明", "Actual / Notes"),
    "ledger.caption": ("任务步骤、状态、预期与实际结果", "Task steps, status, expected and actual results"),
    "ledger.empty.title": ("尚无任务记录", "No task records yet"),
    "ledger.empty.detail": (
        "开始每日任务或干跑分析后，各步骤的预期与实际会逐项列在这里。",
        "Start a daily routine or dry run and each step’s expectation and result will be listed here, one by one.",
    ),
    "ledger.preparing.title": ("正在读取任务步骤…", "Reading the task plan…"),
    "ledger.preparing.detail": ("工作线程启动后，预期与实际会逐项出现。", "Expectations and actual results appear as the worker starts."),
    "ledger.untracked.title": ("该任务不提供分步核对", "No step ledger for this task"),
    "ledger.untracked.detail": ("任务状态以上方进度为准，详细输出请查看运行日志。", "See the task status above and the run log for detailed output."),
    "ledger.endedNoSteps.title": ("本次任务没有分步记录", "This run has no step records"),
    "ledger.endedNoSteps.detail": ("每日任务与干跑分析会在此逐项核对预期与实际。", "Daily routines and dry runs are verified step by step here."),
    "status.pending": ("等待", "Pending"),
    "status.running": ("运行中", "Running"),
    "status.ok": ("完成", "Done"),
    "status.skip": ("跳过", "Skipped"),
    "status.warn": ("注意", "Warning"),
    "status.mismatch": ("不符", "Mismatch"),
    "status.fail": ("失败", "Failed"),
    "status.planned": ("计划", "Planned"),
    # steps
    "step.launch": ("启动游戏", "Launch game"),
    "step.auto.stamina": ("刷取体力", "Spend stamina"),
    "step.auto.vine": ("红藤秘弈", "Scarlet Gambit"),
    "step.auto.coffee": ("咖啡工坊", "Coffee House"),
    "step.gift": ("送礼", "Gift"),
    "step.reward.estate": ("地产收益", "Property income"),
    "step.reward.roaming": ("城中漫游（F2）", "City Roaming (F2)"),
    "step.hotel": ("希尔伯特旅馆", "Hilbert Hotel"),
    "step.end.close_game": ("关闭游戏", "Close game"),
    "step.end.close_script": ("关闭脚本", "Close script"),
    # task names
    "task.daily": ("每日任务", "Daily Tasks"),
    "task.dry": ("干跑分析", "Dry run analysis"),
    "task.launch": ("启动游戏", "Launch game"),
    "task.selftest": ("环境自检", "Self-check"),
    "task.unknown": ("正在准备任务…", "Preparing task…"),
    # toasts and errors
    "toast.stopRequested": ("已请求停止，将在当前步骤的安全检查点收尾。", "Stop requested; the task will end at the next safe checkpoint."),
    "error.busy": ("上一个任务仍在运行，请稍候。", "Another task is still running. Please wait."),
    "error.no_steps": ("没有启用任何步骤，请先在「每日任务」中勾选项目。", "No steps are enabled. Choose tasks on the Daily Tasks page first."),
    "error.needs_admin": ("需要管理员权限，已请求以管理员身份重新启动。", "Administrator privileges are required; requesting elevation."),
    "error.game_not_found": ("未找到游戏窗口，请先启动 SilverPalace。", "Game window not found. Start SilverPalace first."),
    "error.not_started": ("任务没有启动，请查看运行日志。", "The task did not start. Check the run log."),
    "error.stop_failed": ("停止请求发送失败，请再试一次或按 F8。", "Could not send the stop request. Try again or press F8."),
    "error.action_failed": ("操作失败，请查看运行日志。", "The action failed. Check the run log."),
    "error.preview": ("无法切换预览状态，请重试。", "Could not change the preview state. Try again."),
    "error.timeout": ("本地界面响应超时，请稍后重试。", "The local interface timed out. Try again shortly."),
    "error.offline": ("本地界面未连接。", "The local interface is not connected."),
    "error.invalid_argument": ("请求参数无效。", "Invalid request."),
}

KNOWN_KINDS = ("daily", "dry", "launch", "selftest", "generic")
STATUS_KEYS = ("pending", "running", "ok", "skip", "warn", "mismatch", "fail", "planned")
ROW_FINAL = ("ok", "skip", "warn", "mismatch", "fail", "planned")
SCREEN_CODES = ("menu", "menu_page2", "agenda", "roaming", "world", "loading", "map", "estate", "info", "unknown")
MAX_ROWS = 64
MAX_TEXT = 600


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    """Make untrusted/surprising text safe for a single-line text node."""
    if value is None:
        return ""
    text = str(value)
    out = []
    for ch in text:
        if ch in ("\n", "\r", "\t"):
            out.append(" ")
        elif ch.isprintable():
            out.append(ch)
    text = "".join(out).strip()
    if len(text) > limit:
        text = text[: max(0, limit - 1)].rstrip() + "…"
    return text


def _i18n_language() -> str:
    try:
        from sc import i18n
        return "en" if i18n.current() == "en" else "zh"
    except Exception:
        return "zh"


def localized_strings(language: str) -> dict[str, str]:
    lang = "en" if language == "en" else "zh"
    return {key: pair[1 if lang == "en" else 0] for key, pair in STRINGS.items()}


class OverviewWebBridge(BackdropBridgeMixin):
    """The single QWebChannel object registered as ``cspOverview``."""

    state = Signal("QVariant")
    preview_frame = Signal("QVariant")

    def __init__(self, controller, parent=None, *, emit_ms: int = EMIT_INTERVAL_MS):
        super().__init__(parent)
        self._controller = controller
        self._lock = threading.RLock()
        self._timer_ms = max(20, min(1000, int(emit_ms)))
        self._seq = 0
        self._dirty = False
        self._stopped = False
        self._dispatching: str | None = None
        self._capture: list[tuple[str, str]] | None = None

        # --- task model -----------------------------------------------------
        self._busy = bool(getattr(controller, "busy", False))
        self._run_counter = 0
        self._started_at: float | None = time.time() if self._busy else None
        self._finished_at: float | None = None
        self._stopping = False
        self._saw_err = False
        self._saw_stopped = False
        self._done_event = False
        self._done_ok = False
        self._final_phase = "running" if self._busy else "idle"
        self._outcome = "ok" if self._busy else None
        self._kind = "unknown" if self._busy else "idle"
        self._raw_name = ""
        self._summary = ""
        self._report_name = ""
        self._rows: list[dict] = []
        self._counts = {k: 0 for k in STATUS_KEYS}
        self._total = 0
        self._completed = 0
        self._current_id = ""
        self._current_title = ""
        self._current_index = 0
        self._step_detail = ""
        self._last_run = self._read_last_run()

        # --- environment status --------------------------------------------
        self._attached: bool | None = None
        self._occluded = False
        self._screen: str | None = None
        self._window: dict | None = None
        self._admin: bool | None = None
        self._status_at: float | None = None

        # --- preview --------------------------------------------------------
        self._preview_active = False
        self._last_frame_emit = 0.0
        self._last_frame_at: float | None = None
        self._frame_count = 0

        self._attach_controller()
        self._timer = QTimer(self)
        self._timer.setInterval(self._timer_ms)
        self._timer.timeout.connect(lambda: self._flush_state())
        self._timer.start()

    # ------------------------------------------------------------ controller
    def _attach_controller(self) -> None:
        sig = getattr(self._controller, "bridge", None)
        if sig is None:
            return
        wires = (
            ("log", self._on_log),
            ("busy", self._on_busy),
            ("progress", self._on_progress),
            ("status", self._on_status),
            ("frame", self._on_frame),
            ("stopped", self._on_stopped),
        )
        for name, slot in wires:
            signal = getattr(sig, name, None)
            if signal is not None and hasattr(signal, "connect"):
                try:
                    # Connect through a plain lambda so PySide does not publish the
                    # private handler as an extra dynamic slot in the meta-object.
                    signal.connect(lambda *args, _slot=slot: _slot(*args))
                except Exception:
                    pass

    def _read_last_run(self) -> str | None:
        try:
            raw = getattr(self._controller, "_last_run", None)
        except Exception:
            raw = None
        text = _clean(raw, 24)
        if not text or text in ("—", "-"):
            return None
        return text

    def _interval_ms(self) -> int:
        try:
            cfg = getattr(self._controller, "cfg", None)
            raw = ((cfg or {}).get("ui") or {}).get("preview_ms", 1200)
            value = int(raw)
        except Exception:
            value = 1200
        return max(300, min(10000, value))

    # ------------------------------------------------------------ producers
    def _mark_dirty(self) -> None:
        self._dirty = True

    def _on_log(self, msg, level="info") -> None:
        text = str(msg if msg is not None else "")
        lv = str(level or "info").lower()
        with self._lock:
            if self._capture is not None and len(self._capture) < 24:
                self._capture.append((lv, text[:400]))
            if text.startswith("=== ") and text.endswith(" ==="):
                raw = _clean(text[4:-4], 80)
                if raw:
                    self._raw_name = raw
                    self._kind = self._classify_kind(raw)
                    if self._busy:
                        self._mark_dirty()
                return
            if not self._busy:
                return
            if "收到停止请求" in text or "stop requested" in text.lower():
                self._stopping = True
                self._mark_dirty()
            if lv == "err":
                self._saw_err = True
            if text.endswith("已停止") or " stopped" in text.lower():
                self._saw_stopped = True

    @staticmethod
    def _classify_kind(name: str) -> str:
        n = name.strip().lower()
        if n in ("每日任务", "daily tasks", "daily task"):
            return "daily"
        if n in ("干跑分析", "dry run analysis", "dry run"):
            return "dry"
        if n in ("启动游戏", "launch game"):
            return "launch"
        if n in ("环境自检", "self-check", "self check"):
            return "selftest"
        return "generic" if n else "unknown"

    def _on_busy(self, busy) -> None:
        flag = bool(busy)
        with self._lock:
            now = time.time()
            if flag:
                if self._busy:
                    return
                self._run_counter += 1
                self._busy = True
                self._started_at = now
                self._finished_at = None
                self._stopping = False
                self._saw_err = False
                self._saw_stopped = False
                self._done_event = False
                self._done_ok = False
                self._final_phase = "running"
                self._outcome = None
                self._kind = "unknown"
                self._raw_name = ""
                self._summary = ""
                self._report_name = ""
                self._rows = []
                self._counts = {k: 0 for k in STATUS_KEYS}
                self._total = 0
                self._completed = 0
                self._current_id = ""
                self._current_title = ""
                self._current_index = 0
                self._step_detail = ""
            else:
                if not self._busy:
                    return
                self._busy = False
                self._finished_at = now
                if self._done_event:
                    self._final_phase = "done"
                    self._outcome = "ok" if self._done_ok else "issues"
                elif self._stopping or self._saw_stopped:
                    self._final_phase = "stopped"
                    self._outcome = "stopped"
                elif self._saw_err:
                    self._final_phase = "failed"
                    self._outcome = "failed"
                else:
                    self._final_phase = "done"
                    self._outcome = "ok"
                self._stopping = False
                self._last_run = self._read_last_run() or time.strftime("%H:%M:%S")
            self._mark_dirty()

    def _on_stopped(self, reason="") -> None:
        with self._lock:
            if self._busy and not self._stopping:
                self._stopping = True
                self._mark_dirty()

    def _on_status(self, payload) -> None:
        if not isinstance(payload, dict):
            return
        with self._lock:
            attached = payload.get("g") is not None
            admin = payload.get("admin")
            self._admin = admin if isinstance(admin, bool) else bool(admin)
            self._attached = attached
            self._occluded = bool(payload.get("occluded")) if attached else False
            raw_screen = str(payload.get("screen") or "unknown").strip().lower()
            screen = raw_screen if raw_screen in SCREEN_CODES else "unknown"
            if attached and not self._occluded:
                self._screen = screen
            elif attached:
                self._screen = screen if raw_screen in SCREEN_CODES else None
            else:
                self._screen = None
            window = None
            wh = payload.get("wh")
            if attached and isinstance(wh, (tuple, list)) and len(wh) == 4:
                try:
                    x, y, w, h = (int(round(float(v))) for v in wh)
                    if -100000 <= x <= 100000 and -100000 <= y <= 100000 and 0 <= w <= 100000 and 0 <= h <= 100000:
                        if w > 0 and h > 0:
                            window = {"x": x, "y": y, "width": w, "height": h}
                except Exception:
                    window = None
            self._window = window
            self._status_at = time.time()
            self._mark_dirty()

    # ------------------------------------------------------------ progress
    def _recount_locked(self) -> None:
        counts = {k: 0 for k in STATUS_KEYS}
        for row in self._rows:
            st = row.get("status", "pending")
            counts[st if st in counts else "fail"] += 1
        self._counts = counts
        self._total = len(self._rows)
        self._completed = sum(counts[k] for k in ROW_FINAL)

    def _expected_for(self, item_id: str) -> str:
        try:
            cfg = getattr(self._controller, "cfg", None)
            plan = ((cfg or {}).get("daily")) if isinstance(cfg, dict) else None
            if not isinstance(plan, dict):
                return ""
            from tasks import runner
            return _clean(runner.expected_text(item_id, plan), 900)
        except Exception:
            return ""

    def _ensure_row_locked(self, item_id: str, title: str = "", group: str = "", expected: str = "") -> dict | None:
        if not item_id or len(item_id) > 80:
            return None
        for row in self._rows:
            if row["id"] == item_id:
                if title and not row.get("title"):
                    row["title"] = title
                if expected and not row.get("expected"):
                    row["expected"] = expected
                return row
        if len(self._rows) >= MAX_ROWS:
            return None
        row = {
            "id": item_id,
            "group": _clean(group, 40),
            "title": _clean(title or item_id, 120),
            "expected": _clean(expected, 900) or self._expected_for(item_id),
            "status": "pending",
            "actual": "",
            "detail": "",
        }
        self._rows.append(row)
        return row

    def _on_progress(self, ev) -> None:
        if not isinstance(ev, dict):
            return
        with self._lock:
            typ = str(ev.get("type") or "")
            if not self._busy:
                return
            if typ == "plan":
                items = ev.get("items")
                if not isinstance(items, list):
                    return
                self._rows = []
                for item in items[:MAX_ROWS]:
                    if not isinstance(item, dict):
                        continue
                    iid = _clean(item.get("id"), 80)
                    if not iid or any(r["id"] == iid for r in self._rows):
                        continue
                    title = _clean(item.get("title"), 120) or iid
                    self._rows.append({
                        "id": iid, "group": _clean(item.get("group"), 40), "title": title,
                        "expected": self._expected_for(iid), "status": "pending",
                        "actual": "", "detail": "",
                    })
                self._recount_locked()
                self._current_id = ""
                self._current_title = ""
                self._current_index = 0
                self._step_detail = ""
                self._mark_dirty()
                return
            if typ == "start":
                iid = _clean(ev.get("id"), 80)
                title = _clean(ev.get("title"), 120)
                expected = _clean(ev.get("expected"), 900)
                row = self._ensure_row_locked(iid, title, _clean(ev.get("group"), 40), expected)
                if row is None:
                    return
                if title:
                    row["title"] = title
                if expected:
                    row["expected"] = expected
                row["status"] = "running"
                row["detail"] = _clean(ev.get("detail"), 900)
                idx = self._rows.index(row) + 1
                self._current_id = row["id"]
                self._current_title = row["title"]
                self._current_index = idx
                self._step_detail = expected or row["expected"] or _clean(ev.get("detail"), 900)
                self._recount_locked()
                self._mark_dirty()
                return
            if typ == "update":
                iid = _clean(ev.get("id"), 80)
                detail = _clean(ev.get("detail"), 900)
                row = next((r for r in self._rows if r["id"] == iid), None)
                if row is not None:
                    row["detail"] = detail
                if iid and iid == self._current_id:
                    self._step_detail = detail
                self._mark_dirty()
                return
            if typ == "result":
                iid = _clean(ev.get("id"), 80)
                row = self._ensure_row_locked(iid, _clean(ev.get("title"), 120), _clean(ev.get("group"), 40), _clean(ev.get("expected"), 900))
                if row is None:
                    return
                st = str(ev.get("status") or "fail").strip().lower()
                if st not in ROW_FINAL:
                    st = "fail"
                row["status"] = st
                row["actual"] = _clean(ev.get("actual"), 900)
                row["detail"] = _clean(ev.get("detail"), 900)
                idx = self._rows.index(row) + 1
                self._current_id = row["id"]
                self._current_title = row["title"]
                self._current_index = idx
                self._step_detail = row["actual"] or row["detail"]
                self._recount_locked()
                self._mark_dirty()
                return
            if typ == "done":
                self._done_event = True
                self._done_ok = bool(ev.get("ok"))
                self._summary = _clean(ev.get("summary"), 400)
                path = ev.get("report_path")
                name = _clean(ntpath.basename(str(path)), 120) if isinstance(path, str) and path else ""
                self._report_name = name
                self._mark_dirty()
                return

    # ------------------------------------------------------------ preview frame
    def _encode_frame(self, frame) -> dict | None:
        if QImage is None or frame is None:
            return None
        try:
            import numpy as np  # local import: only needed when real frames arrive
            arr = np.asarray(frame)
            if arr.ndim != 3 or arr.shape[2] != 3 or arr.shape[0] < 8 or arr.shape[1] < 8:
                return None
            h, w = int(arr.shape[0]), int(arr.shape[1])
            rgb = np.ascontiguousarray(arr[:, :, ::-1])
            fmt = getattr(getattr(QImage, "Format", QImage), "Format_RGB888", None)
            if fmt is None:
                return None
            image = QImage(rgb.data, w, h, 3 * w, fmt).copy()
            if image.isNull():
                return None
            if w > PREVIEW_MAX_WIDTH:
                image = image.scaledToWidth(PREVIEW_MAX_WIDTH, Qt.TransformationMode.SmoothTransformation)
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if not image.save(buf, "JPEG", PREVIEW_JPEG_QUALITY):
                return None
            data = bytes(buf.data())
            buf.close()
            if not data:
                return None
            return {
                "mime": "image/jpeg",
                "data_b64": base64.b64encode(data).decode("ascii"),
                "width": int(image.width()),
                "height": int(image.height()),
                "bytes": len(data),
            }
        except Exception:
            return None

    def _on_frame(self, frame) -> None:
        with self._lock:
            if not self._preview_active or self._busy:
                return
            now = time.monotonic()
            min_gap = max(PREVIEW_MIN_INTERVAL_MS, int(self._interval_ms() * 0.85)) / 1000.0
            if self._last_frame_emit and (now - self._last_frame_emit) < min_gap:
                return
            dto = self._encode_frame(frame)
            if dto is None:
                return
            self._last_frame_emit = now
            self._last_frame_at = time.time()
            self._frame_count += 1
            dto["ts"] = self._last_frame_at
        self.preview_frame.emit(dto)

    # ------------------------------------------------------------ state DTO
    def _phase_locked(self) -> str:
        if self._busy:
            return "stopping" if self._stopping else "running"
        return self._final_phase

    def _elapsed_ms_locked(self, now: float) -> int:
        if self._started_at is None:
            return 0
        end = now if self._busy or self._finished_at is None else self._finished_at
        return int(max(0.0, (end - self._started_at) * 1000.0))

    def _task_name_locked(self, language: str) -> str:
        labels = localized_strings(language)
        kind = self._kind
        if kind in ("daily", "dry", "launch", "selftest"):
            return labels["task." + kind]
        if kind == "generic" and self._raw_name:
            return _clean(self._raw_name, 80)
        return labels["task.unknown"] if self._busy else ""

    def _build_state_locked(self) -> dict:
        now = time.time()
        lang = _i18n_language()
        phase = self._phase_locked()
        busy = bool(self._busy)
        name = self._task_name_locked(lang) if phase != "idle" else ""
        kind = self._kind if phase != "idle" else "idle"
        elapsed = self._elapsed_ms_locked(now)
        actions = {
            "launch": not busy,
            "selftest": not busy,
            "daily": not busy,
            "dry": not busy,
            "stop": bool(busy and not self._stopping),
            "preview": True,
        }
        status = {
            "attached": self._attached,
            "window": dict(self._window) if self._window else None,
            "screen": self._screen,
            "occluded": bool(self._occluded),
            "admin": self._admin,
            "last_run": self._last_run,
            "updated_at": self._status_at,
        }
        task = {
            "busy": busy,
            "phase": phase,
            "kind": kind,
            "name": name,
            "started_at": self._started_at,
            "elapsed_ms": elapsed,
            "total": self._total,
            "completed": self._completed,
            "current_id": self._current_id,
            "current_title": self._current_title,
            "current_index": self._current_index,
            "step_detail": self._step_detail,
            "summary": self._summary,
            "report_name": self._report_name,
            "outcome": self._outcome,
            "counts": dict(self._counts),
            "rows": [dict(r) for r in self._rows],
        }
        preview = {
            "active": bool(self._preview_active),
            "interval_ms": self._interval_ms(),
            "last_frame_at": self._last_frame_at,
            "supported": QImage is not None,
        }
        return {
            "ok": True,
            "server_time": now,
            "status": status,
            "task": task,
            "rows": task["rows"],
            "actions": actions,
            "preview": preview,
        }

    def _next_state_locked(self) -> dict:
        self._seq += 1
        self._dirty = False
        dto = self._build_state_locked()
        dto["seq"] = self._seq
        return dto

    def _flush_state(self) -> None:
        if self._stopped:
            return
        dto = None
        with self._lock:
            if self._dirty:
                dto = self._next_state_locked()
        if dto is not None:
            self.state.emit(dto)

    def pause_preview(self, reason: str = "navigation") -> bool:
        """Idempotently release preview frame delivery from the native side.

        Called synchronously by the host lifecycle (loadStarted, close, destroy)
        and by stop().  Reload/navigation must not depend on a QWebChannel call
        from the tearing-down document: the transport survives navigations and
        its late response would land in the next document's channel.  Normal
        page switches / user pause keep using the ``set_preview_active`` slot.
        Returns True when an active preview was actually released.
        """
        with self._lock:
            was_active = self._preview_active
            if was_active:
                self._preview_active = False
                self._last_frame_emit = 0.0
                # Deliberately no state broadcast/dirty flag here: during a
                # reload/navigation the next document is not listening yet; it
                # reads the fresh snapshot once its own channel is ready.
            return was_active

    def stop(self) -> None:
        """Stop timers and preview delivery (page teardown / tests)."""
        self._stopped = True
        try:
            self._timer.stop()
        except Exception:
            pass
        with self._lock:
            self._preview_active = False
            self._last_frame_emit = 0.0

    # ------------------------------------------------------------ actions
    def _error(self, code: str, *, state: dict | None = None, **extra) -> dict:
        out = {"ok": False, "error": {"code": code}}
        out.update(extra)
        if state is not None:
            out["state"] = state
        return out

    def _classify_rejection(self, captured: list[tuple[str, str]]) -> str:
        joined = "\n".join(msg for _lv, msg in captured).lower()
        checks = (
            ("no_steps", ("没有启用任何步骤", "no steps enabled")),
            ("needs_admin", ("需要管理员权限", "administrator rights required", "requesting elevation")),
            ("game_not_found", ("没找到 silverpalace", "open silverpalace first", "先把游戏打开")),
            ("busy", ("上一个任务还在跑", "another task is still running")),
        )
        for code, needles in checks:
            if any(n in joined for n in needles):
                return code
        return "not_started"

    def _run_action(self, action: str, method_name: str) -> dict:
        with self._lock:
            controller_busy = bool(getattr(self._controller, "busy", False))
            if self._dispatching is not None or self._busy or controller_busy:
                return self._error("busy", state=self._next_state_locked(), action=action)
            method = getattr(self._controller, method_name, None)
            if not callable(method):
                return self._error("action_failed", state=self._next_state_locked(), action=action)
            self._dispatching = action
            self._capture = []
            before = self._run_counter
            try:
                method()
            except Exception:
                self._capture = None
                self._dispatching = None
                return self._error("action_failed", state=self._next_state_locked(), action=action)
            captured = self._capture or []
            self._capture = None
            self._dispatching = None
            accepted = self._run_counter > before or (self._busy and bool(getattr(self._controller, "busy", False)))
            if accepted:
                out = {"ok": True, "accepted": True, "action": action}
                out["state"] = self._next_state_locked()
                return out
            code = self._classify_rejection(captured)
            return self._error(code, state=self._next_state_locked(), action=action, accepted=False)

    # ------------------------------------------------------------ QWebChannel API
    @Slot(result="QVariant")
    def get_snapshot(self):
        lang = _i18n_language()
        with self._lock:
            dto = self._next_state_locked()
            dto["language"] = lang
            dto["labels"] = localized_strings(lang)
            dto["version"] = APP_VERSION
            dto["capabilities"] = ["overview.read", "overview.preview", "actions.launch", "actions.selftest",
                                   "actions.daily", "actions.dry", "actions.stop"]
            return dto

    @Slot(result="QVariant")
    def launch_game(self):
        return self._run_action("launch", "do_launch_game")

    @Slot(result="QVariant")
    def run_self_check(self):
        return self._run_action("selftest", "do_selftest")

    @Slot(result="QVariant")
    def run_daily(self):
        return self._run_action("daily", "do_daily")

    @Slot(result="QVariant")
    def dry_run(self):
        return self._run_action("dry", "do_dry")

    @Slot(result="QVariant")
    def stop_current(self):
        with self._lock:
            if self._dispatching is not None:
                return self._error("busy", state=self._next_state_locked(), action="stop")
            controller_busy = bool(getattr(self._controller, "busy", False))
            if not self._busy and not controller_busy:
                return {"ok": True, "stopping": False, "noop": True, "state": self._next_state_locked()}
            if self._stopping:
                return {"ok": True, "stopping": True, "duplicate": True, "state": self._next_state_locked()}
            before = self._run_counter
            self._capture = []
            try:
                self._controller.request_stop("停止按钮")
            except Exception:
                self._capture = None
                return self._error("stop_failed", state=self._next_state_locked())
            captured = self._capture or []
            self._capture = None
            text = "\n".join(m for _lv, m in captured).lower()
            if "当前没有运行中的任务" in text or "no task is currently running" in text:
                self._mark_dirty()
                return {"ok": True, "stopping": False, "noop": True, "state": self._next_state_locked()}
            if self._busy and self._run_counter == before:
                self._stopping = True
                self._mark_dirty()
                return {"ok": True, "stopping": True, "duplicate": False, "state": self._next_state_locked()}
            # The short task may already have emitted busy(False) synchronously.
            return {"ok": True, "stopping": False, "noop": True, "state": self._next_state_locked()}

    @Slot("QVariant", result="QVariant")
    def set_preview_active(self, active):
        if not isinstance(active, bool):
            return self._error("invalid_argument", state=None, active=None)
        with self._lock:
            if self._preview_active != active:
                self._preview_active = active
                if not active:
                    self._last_frame_emit = 0.0
                self._mark_dirty()
            return {"ok": True, "active": active, "state": self._next_state_locked()}
