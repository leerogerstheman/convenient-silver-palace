"""Whitelist QWebChannel bridge for the local "Independent Tasks" HTML page.

Design
------
* The page talks to **one** page-private QWebChannel object, ``cspIndependent``
  (class :class:`IndependentWebBridge`).  Only the explicit slots and the one
  signal declared below are visible; the MainWindow, config, task objects and
  any dynamic dispatch are never exposed.
* The bridge is transport- and business-agnostic: it validates every argument
  against a fixed action registry and delegates execution to a *controller*
  (in production :class:`gui.web_independent_adapter.IndependentControllerAdapter`;
  in tests a fake object).  The controller only needs ``describe()``,
  ``set_route(route_id, selected)``, ``execute(job_id, action_id, args)`` and
  ``stop()``.  Asynchronous worker events arrive through ``handle_event(ev)``.
* Destructive actions (map teleport, route replay) need a single-use,
  time-limited confirmation token issued by this bridge.  Stopping is a safety
  action: it is immediate and idempotent, never delayed by a dialog.
* All state transitions are serialised into plain JSON DTOs and pushed through
  ``state_changed``; stale/unknown worker events are ignored by job id.
* This module depends only on PySide6.QtCore and ``sc.i18n`` so it can be
  unit-tested without QtWebEngine, a game window or real user configuration.
"""
from __future__ import annotations

from gui.web_backdrop import BackdropBridgeMixin

import hashlib
import math
import secrets
import time

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from sc import i18n

APP_VERSION = "v1.5.1"

# --------------------------------------------------------------------------
# Action registry (the single source of truth for what the page may request)
# --------------------------------------------------------------------------
# group: "gather" | "single" | "tool" | "teleport"
# label: button caption; title: console / job title; caption: secondary text.
# admin: mirrors the existing Qt handlers' administrator requirement.
# confirm: destructive / hard-to-reverse actions that need an explicit token.
ACTIONS: dict[str, dict] = {
    "gather": {"group": "gather", "label": "运行选中采集路线", "title": "采集路线",
               "caption": "", "icon": "route", "admin": True, "confirm": False},
    "auto.stamina": {"group": "single", "label": "刷取体力一次", "title": "刷取体力",
                     "caption": "执行整份多副本精力计划", "icon": "bolt", "admin": True, "confirm": False},
    "auto.vine": {"group": "single", "label": "运行红藤秘弈", "title": "红藤秘弈",
                  "caption": "按独立任务页保存的局数与领奖预算执行", "icon": "leaf", "admin": True, "confirm": False},
    "auto.coffee": {"group": "single", "label": "运行咖啡工坊", "title": "咖啡工坊",
                    "caption": "按独立任务页保存的营业次数与领奖预算执行", "icon": "coffee", "admin": True, "confirm": False},
    "gift": {"group": "single", "label": "送礼一次", "title": "送礼",
             "caption": "按送礼偏好送出 1 份礼物", "icon": "gift", "admin": True, "confirm": False},
    "reward.estate": {"group": "single", "label": "领取地产收益", "title": "地产收益",
                      "caption": "领取地产定时收益", "icon": "estate", "admin": True, "confirm": False},
    "hotel": {"group": "single", "label": "希尔伯特旅馆一次", "title": "希尔伯特旅馆",
              "caption": "按每日任务页的旅馆配置执行", "icon": "hotel", "admin": True, "confirm": False},
    "back_world": {"group": "tool", "label": "回世界", "title": "回世界",
                   "caption": "退回游戏世界", "icon": "home", "admin": False, "confirm": False},
    "menu": {"group": "tool", "label": "回主菜单", "title": "回主菜单",
             "caption": "返回标题主菜单", "icon": "window", "admin": True, "confirm": False},
    "shot": {"group": "tool", "label": "截图", "title": "截图",
             "caption": "保存当前画面", "icon": "camera", "admin": False, "confirm": False},
    "ocr": {"group": "tool", "label": "OCR 识别", "title": "OCR 识别",
            "caption": "识别画面文字", "icon": "ocr", "admin": False, "confirm": False},
    "record": {"group": "tool", "label": "录制路线", "title": "录制路线",
               "caption": "F9 结束 · 最长 15 分钟", "icon": "record", "admin": False, "confirm": False},
    "play": {"group": "tool", "label": "回放路线", "title": "回放路线",
             "caption": "回放最近录制 · 需确认", "icon": "play", "admin": True, "confirm": True},
    "teleport": {"group": "teleport", "label": "传送到图钉", "title": "地图传送",
                 "caption": "按思维图钉地点名快速移动", "icon": "pin", "admin": True, "confirm": True},
}
SINGLE_IDS = tuple(k for k, v in ACTIONS.items() if v["group"] == "single")
TOOL_IDS = tuple(k for k, v in ACTIONS.items() if v["group"] == "tool")
TERMINAL_STATUSES = ("ok", "warn", "mismatch", "failed", "cancelled")
ACTIVE_PHASES = ("running", "stopping")
MAX_PIN_CHARS = 40
CONFIRM_TTL_S = 30.0
ACK_TIMEOUT_MS = 8000
STOP_TIMEOUT_MS = 15000

# --------------------------------------------------------------------------
# Localisable copy.  Chinese source strings are the keys.  Known keys are
# looked up in the production catalog first; page-only strings live in
# EN_EXTRA here so this module never needs to modify sc/i18n_catalog.py.
# --------------------------------------------------------------------------
EN_EXTRA = {
    # --- header / chrome
    "跳到主要内容": "Skip to main content",
    "独立工作台": "Independent Workspace",
    "连接与运行状态": "Connection and run status",
    "管理员": "Administrator",
    "已授权": "Granted",
    "未授权": "Not granted",
    "已连接": "Connected",
    "未检测": "Not detected",
    "正在连接…": "Connecting…",
    "本地界面已连接": "Local interface connected",
    "离线预览 · 未连接本地界面": "Offline preview · local interface not connected",
    "本地优先 · 配置、日志与录制只保存在这台电脑。": "Local first · settings, logs and recordings stay on this PC.",
    "其他任务运行中": "Another task is running",
    "已完成": "Completed",
    "有差异": "Differences found",
    "未通过": "Not passed",
    "已取消": "Cancelled",
    "连接中断": "Disconnected",
    "版本 {v}": "Version {v}",
    # --- routes
    "{n} 条预设": "{n} preset(s)",
    "勾选要运行的路线预设，按路线核对预期与实际拾取。": "Tick the route presets to run, then check expected and actual pickups per route.",
    "材料": "Material",
    "区域": "Region",
    "已录制 · 可运行": "Recorded · runnable",
    "草稿 · 需录制": "Draft · needs recording",
    "站点数据草稿：还需要在游戏中录制一次才能运行。": "Site-data draft: record it once in game before it can run.",
    "正在读取路线预设…": "Reading route presets…",
    "先在上方勾选至少一条可运行的路线。": "Tick at least one runnable route above first.",
    "运行选中采集路线": "Run selected routes",
    "其他采集物 · 研究结论": "Other materials · research notes",
    "保存路线选择失败，请检查 config.json 是否可写。": "Could not save the route selection; check that config.json is writable.",
    "任务运行中，暂不能修改路线选择。": "Routes cannot be changed while a task is running.",
    # --- single
    "{n} 项": "{n} items",
    "只运行所选的一项，不触发启动游戏与收尾动作；参数取自每日任务页当前设置。":
        "Runs only the chosen item, with no launch or finish steps; parameters come from the Daily Tasks page.",
    "参数预览取自每日任务页当前设置；结果会同步到「每日任务」页的运行状态表。":
        "Previews use the current Daily Tasks settings; results also sync to the Daily Tasks status table.",
    "按每日任务页当前的多副本精力计划执行一次。": "Runs the current multi-dungeon stamina plan once.",
    "运行红藤秘弈": "Run Scarlet Gambit",
    "运行咖啡工坊": "Run Coffee House",
    "按独立任务页保存的局数与领奖预算执行": "Uses the rounds and claim budget saved on the Independent Tasks page",
    "按独立任务页保存的营业次数与领奖预算执行": "Uses the business-session count and claim budget saved on the Independent Tasks page",
    "完成 1 局红藤秘弈并按设置领奖": "Plays one Scarlet Gambit match and claims as configured",
    "完成 1 局咖啡工坊并按设置领奖": "Runs one Coffee House session and claims as configured",
    "按送礼偏好送出 1 份礼物": "Sends one gift using the gift preference",
    "领取地产定时收益": "Claims timed property income",
    "领取已完成任务与活跃档位礼包": "Claims completed roaming tasks and activity rewards",
    "按每日任务页的旅馆配置执行": "Uses the hotel configuration from Daily Tasks",
    "执行整份多副本精力计划": "Runs the whole multi-dungeon stamina plan",
    # --- console
    "运行台": "Run Console",
    "待命": "Standing by",
    "等待选择任务": "Waiting for a task",
    "在上方选择路线或单项，运行后这里会显示进度、耗时与结果。":
        "Start a route or a single task above; progress, elapsed time and results appear here.",
    "上次运行": "Last run",
    "已选路线": "Routes selected",
    "可运行单项": "Single tasks ready",
    "耗时": "Elapsed",
    "正在运行": "Running",
    "正在准备任务…": "Preparing task…",
    "停止当前任务": "Stop current task",
    "立即请求停止当前任务（不会回滚已完成的游戏内操作）":
        "Request an immediate stop (completed in-game actions are not rolled back)",
    "F8 可全局停止；停止不会回滚已完成的游戏操作。": "F8 also stops globally; completed in-game actions are not rolled back.",
    "正在安全中止：等待当前步骤让出控制…": "Stopping safely: waiting for the current step to yield control…",
    "最近动态": "Recent activity",
    "步骤 {done} / {total}": "Step {done} / {total}",
    "进度": "Progress",
    "暂无结果": "No result yet",
    "未识别到文字": "No text recognized",
    "上次运行于 {t}": "Last run at {t}",
    "在日志页可以查看本次任务的完整输出。": "The Logs page has the complete output of this run.",
    "「每日任务」或其他任务正在运行，独立任务已暂时锁定；请等待其完成或按 F8 停止。":
        "Daily Tasks or another task is running; independent tasks are locked until it finishes or you press F8.",
    "当前未以管理员身份运行：采集路线、全部单项、回主菜单、回放路线与地图传送已锁定。请在概览页以管理员重启 CSP。":
        "Not running as administrator: routes, all single tasks, back-to-menu, route replay and map teleport are locked. Restart CSP as administrator from Overview.",
    # --- terminal statuses / generic
    "任务完成": "Task completed",
    "任务完成，但需要注意": "Task finished with warnings",
    "结果与预期不符": "Result differs from expectation",
    "任务失败": "Task failed",
    "已停止": "Stopped",
    # --- tools
    "画面、识别、路线录制回放与地图传送。": "Frames, recognition, route recording and replay, and map teleport.",
    "退回游戏世界": "Step back into the game world",
    "返回标题主菜单": "Return to the title main menu",
    "保存当前画面": "Save the current frame",
    "保存当前画面到 shots/": "Save the current frame to shots/",
    "识别当前画面文字并写入日志": "Read on-screen text and write it to the log",
    "录制路线": "Record route",
    "录制操作，按 F9 结束": "Record input; F9 stops (15 min max)",
    "回放路线": "Replay route",
    "回放最近一次录制 · 需确认": "Replay the latest recording · confirmation required",
    "需确认": "Confirm",
    "传送到图钉": "Teleport to pin",
    "思维图钉地点名（留空=当前视野最大锚点）": "Thought-pin place name (empty = largest anchor in view)",
    "只识别当前视野里可见的思维图钉；留空时取面积最大的锚点。传送会移动游戏角色，执行前会请你确认。":
        "Only pins visible in the current view are recognized; empty picks the largest anchor. Teleport moves your character, so you will be asked to confirm.",
    "按思维图钉地点名快速移动": "Quick-move to a thought-pin place",
    # --- notes
    "运行约定": "Operating notes",
    "参数共用": "Shared parameters",
    "红藤/咖啡的次数与领奖预算在原生独立任务页单独保存；其余单项参数与每日任务共用。":
        "Scarlet Gambit/Coffee House rounds and claim budgets are saved on the native Independent Tasks page; other single-task parameters are shared with Daily Tasks.",
    "先进入可操作画面": "Start from a playable scene",
    "采集路线与单项工具依赖游戏画面识别，请确保游戏已登录并停留在可操作的世界场景。":
        "Routes and tools rely on screen recognition. Make sure the game is logged in and standing in a playable world scene.",
    # --- dialog / toasts
    "请确认": "Please confirm",
    "取消": "Cancel",
    "关闭确认对话框": "Close confirmation dialog",
    "确认传送": "Teleport",
    "确认回放": "Replay",
    "确认要传送到图钉吗？": "Teleport to a thought pin?",
    "将打开地图，并传送到思维图钉地点：「{pin}」。": "The map will open and teleport your character to the thought pin “{pin}”.",
    "将打开地图，并传送到当前视野中面积最大的思维图钉（未填写地点名）。":
        "The map will open and teleport your character to the largest thought pin in the current view (no place name entered).",
    "传送会立即移动游戏角色，并可能打断当前操作。请确认角色处于可以离开的状态。":
        "Teleport moves your character immediately and may interrupt what you were doing. Make sure it is safe to leave.",
    "确认要回放这条录制吗？": "Replay this recording?",
    "将回放最近的录制「{name}」，共 {events} 个输入事件。": "Replays the latest recording “{name}” with {events} input events.",
    "回放会向游戏窗口发送真实的键鼠输入。请确认游戏在前台，且角色位于安全位置。回放中可按 F9 或点击停止中断。":
        "Replay sends real keyboard and mouse input to the game. Keep the game in the foreground and your character somewhere safe. Press F9 or Stop to interrupt.",
    "当前视野最大锚点": "Largest anchor in current view",
    "输入事件": "Input events",
    "已发送停止请求，正在等待任务安全退出。": "Stop request sent; waiting for the task to exit safely.",
    "还没有可确认的操作。": "There is nothing to confirm.",
    "确认已过期，请重新发起操作。": "The confirmation expired; please start the action again.",
    "确认无效或已使用，请重新发起操作。": "The confirmation is invalid or already used; please start the action again.",
    "请稍候，当前操作仍在处理中。": "Please wait; the previous request is still being processed.",
    "页面请求已发送，但未在限定时间内收到响应。": "The request was sent but no response arrived in time.",
    # --- error / reason messages
    "任务正在运行，请先等待或停止当前任务。": "A task is running; wait for it or stop the current task first.",
    "其他任务正在运行，独立任务暂时不可用。": "Another task is running; independent tasks are unavailable for now.",
    "需要管理员权限：请以管理员身份重新启动 CSP。": "Administrator rights required: restart CSP as administrator.",
    "先在上方勾选至少一条已录制的路线。": "Tick at least one recorded route above first.",
    "records\\ 目录里还没有录制好的路线。": "No recorded route exists in records\\ yet.",
    "没找到 SilverPalace 窗口，请先把游戏打开并进入可操作画面。":
        "SilverPalace window not found. Start the game and enter a playable scene first.",
    "请求参数无效。": "The request payload is invalid.",
    "未知的操作。": "Unknown action.",
    "未知的路线预设。": "Unknown route preset.",
    "这条路线还是草稿，需要先在游戏中录制一次。": "This route is still a draft; record it once in game first.",
    "参数类型或范围无效。": "Invalid argument type or range.",
    "暂时无法读取运行环境状态。": "The runtime environment could not be read.",
    "该单项任务没有启用（请到每日任务页勾选对应项目）。":
        "That single task is not enabled (tick it on the Daily Tasks page).",
    "后端执行请求时出错，请查看日志。": "The backend failed to execute the request; see the log.",
    "任务启动超时：后端未在限定时间内确认任务开始，请查看日志后重试。":
        "Task start timed out: the backend did not confirm the start in time. Check the log and try again.",
    "停止超时：已发送停止请求，但任务没有在限定时间内结束。请查看日志或按 F8。":
        "Stop timed out: a stop was requested but the task did not finish in time. Check the log or press F8.",
    "发送停止请求失败，请查看日志或按 F8。": "The stop request could not be sent; check the log or press F8.",
    "任务执行失败，详情见日志页。": "The task failed; see the Logs page for details.",
    # --- dynamic result summaries produced by the adapter
    "回放结束": "Replay finished",
    "回放已停止": "Replay stopped",
    "已回到游戏世界": "Back in the game world",
    "没能回到游戏世界（看日志）": "Could not return to the game world (see log)",
    "已回到主菜单": "Back at the main menu",
    "没能回到主菜单（看日志）": "Could not return to the main menu (see log)",
    "截图已保存": "Screenshot saved",
    "路线已保存": "Route saved",
    "OCR 识别完成：共 {n} 条文字": "OCR finished: {n} text lines recognized",
    "OCR 识别完成：未识别到文字": "OCR finished: no text recognized",
    "地图传送成功：{name} {detail}": "Teleport succeeded: {name} {detail}",
    "地图传送失败：{name} {detail}": "Teleport failed: {name} {detail}",
    "任务出错": "Task error",
    "完成 {n} 项": "{n} done",
    "未通过 {n} 项": "{n} not passed",
    "跳过 {n} 项": "{n} skipped",
    "注意 {n} 项": "{n} warnings",
    "采集结束：{n} 条路线，预期拾取 {e}，实际拾取 {a}": "Gathering finished: {n} routes, expected {e}, collected {a}",
    "；{b} 条与预期不符": "; {b} routes differ from expectation",
    "采集未产生结果：{why}": "Gathering produced no result: {why}",
    "少拾取 {n} 个（节点可能未刷新/被阻挡）": "{n} fewer than expected (nodes may not have respawned/be blocked)",
    "用户停止": "Stopped by user",
    "回放已中断（F9 或停止）": "Replay interrupted (F9 or stop)",
    "回放结束，共 {n} 个输入事件": "Replay finished with {n} input events",
    "录制已结束并保存": "Recording finished and saved",
    "共 {n} 个输入事件": "{n} input events",
    "识别到 {n} 条文字": "{n} text lines recognized",
    "目标：{name}": "Target: {name}",
    "已完成，详情见日志": "Finished; see the log for details",
    "没有产生结果": "No result was produced",
    "共 {n} 条路线": "{n} routes",
    "已停止": "Stopped",
}

# `tr` resolves through the current runtime language; EN_EXTRA fills keys
# that are private to this page and therefore absent from the shared catalog.
def tr(key: str, **fmt) -> str:
    if not isinstance(key, str):
        key = str(key)
    if i18n.current() == "en":
        out = i18n.ZH_TO_EN.get(key) or EN_EXTRA.get(key) or key
    else:
        out = key
    if fmt:
        try:
            return out.format(**fmt)
        except (KeyError, IndexError, ValueError):
            return out
    return out


# Labels pushed to the page so every visible string (including JS-rendered
# status copy) can switch language without touching the DOM templates.
UI_LABELS = tuple(dict.fromkeys([
    # header / chrome
    "跳到主要内容",  "独立任务", "连接与运行状态", "管理员", "已授权", "未授权",
    "游戏窗口", "已连接", "未检测", "正在连接…",  "离线预览 · 未连接本地界面",
     "空闲", "运行中", "正在停止…",
    "其他任务运行中", "已完成", "有差异", "未通过", "已取消", "失败", "注意", "连接中断",
    "版本 {v}",
    # routes
    "{n} 条预设", "采集路线", 
    "材料", "区域", "已录制 · 可运行", "草稿 · 需录制", "站点数据草稿：还需要在游戏中录制一次才能运行。",
    "正在读取路线预设…", "还没有路线预设。",
    
    "先在上方勾选至少一条可运行的路线。", "运行选中采集路线",
    "任务运行中，暂不能修改路线选择。", "保存路线选择失败，请检查 config.json 是否可写。",
    
    
    # single
    "单项执行", "{n} 项",
    "不启动游戏、不收尾；红藤/咖啡次数在本页对应设置，其余沿用每日任务页参数。",
    "刷取体力一次", "运行红藤秘弈", "运行咖啡工坊", "送礼一次", "领取地产收益",
    "希尔伯特旅馆一次",
    "执行整份多副本精力计划", "按独立任务页保存的局数与领奖预算执行",
    "按独立任务页保存的营业次数与领奖预算执行",
    "按送礼偏好送出 1 份礼物", "领取地产定时收益",
    "按每日任务页的旅馆配置执行",
    # console
    "运行台", "待命", "等待选择任务", 
    "上次运行", "已选路线", "可运行单项", "耗时", "正在运行", "正在准备任务…",
    "停止当前任务", "立即请求停止当前任务（不会回滚已完成的游戏内操作）",
    "F8 可全局停止；停止不会回滚已完成的游戏操作。",
    "正在安全中止：等待当前步骤让出控制…", "最近动态", "步骤 {done} / {total}", "进度",
    "暂无结果", "未识别到文字", "上次运行于 {t}", 
    "「每日任务」或其他任务正在运行，独立任务已暂时锁定；请等待其完成或按 F8 停止。",
    "当前未以管理员身份运行：采集路线、全部单项、回主菜单、回放路线与地图传送已锁定。请在概览页以管理员重启 CSP。",
    "任务完成", "任务完成，但需要注意", "结果与预期不符", "任务失败", "已停止",
    "完成", "计划", "跳过", "警告", "预期", "实际", "备注", "路线", "材料", "结果",
    "预期拾取", "实际拾取", "步骤", "任务执行失败，详情见日志页。",
    # tools
    "其他工具",  "回世界", "退回游戏世界", "回主菜单",
    "返回标题主菜单", "截图", "保存当前画面到 shots/", "OCR 识别", "识别当前画面文字并写入日志",
    "录制路线", "录制操作，按 F9 结束", "回放路线", "回放最近一次录制 · 需确认", "需确认",
    "地图传送", "传送到图钉", "思维图钉地点名（留空=当前视野最大锚点）",
    "只识别当前视野里可见的思维图钉；留空时取面积最大的锚点。传送会移动游戏角色，执行前会请你确认。",
    "按思维图钉地点名快速移动",
    # notes
     
    
    
    
    # dialog + toasts
    "请确认", "取消", "关闭确认对话框", "确认传送", "确认回放", "确认要传送到图钉吗？",
    "还没有可确认的操作。",
    # error / reason messages
    "任务正在运行，请先等待或停止当前任务。", "其他任务正在运行，独立任务暂时不可用。",
    "需要管理员权限：请以管理员身份重新启动 CSP。", "先在上方勾选至少一条已录制的路线。",
    "records\\ 目录里还没有录制好的路线。",
    "没找到 SilverPalace 窗口，请先把游戏打开并进入可操作画面。", "请求参数无效。", "未知的操作。",
    "未知的路线预设。", "这条路线还是草稿，需要先在游戏中录制一次。", "参数类型或范围无效。",
    "确认已过期，请重新发起操作。", "确认无效或已使用，请重新发起操作。",
    "暂时无法读取运行环境状态。", "该单项任务没有启用（请到每日任务页勾选对应项目）。",
    "后端执行请求时出错，请查看日志。",
    "任务启动超时：后端未在限定时间内确认任务开始，请查看日志后重试。",
    "停止超时：已发送停止请求，但任务没有在限定时间内结束。请查看日志或按 F8。",
    "发送停止请求失败，请查看日志或按 F8。", "任务失败，详情见日志页。",
    "当前没有任何运行中的任务。",
]))

ERROR_TEXT = {
    "busy_self": "任务正在运行，请先等待或停止当前任务。",
    "busy_other": "其他任务正在运行，独立任务暂时不可用。",
    "admin_required": "需要管理员权限：请以管理员身份重新启动 CSP。",
    "no_routes": "先在上方勾选至少一条已录制的路线。",
    "no_recording": "records\\ 目录里还没有录制好的路线。",
    "game_missing": "没找到 SilverPalace 窗口，请先把游戏打开并进入可操作画面。",
    "invalid_payload": "请求参数无效。",
    "invalid_action": "未知的操作。",
    "unknown_route": "未知的路线预设。",
    "route_not_recorded": "这条路线还是草稿，需要先在游戏中录制一次。",
    "invalid_argument": "参数类型或范围无效。",
    "save_failed": "保存路线选择失败，请检查 config.json 是否可写。",
    "confirm_expired": "确认已过期，请重新发起操作。",
    "invalid_token": "确认无效或已使用，请重新发起操作。",
    "context_unavailable": "暂时无法读取运行环境状态。",
    "item_disabled": "该单项任务没有启用（请到每日任务页勾选对应项目）。",
    "start_timeout": "任务启动超时：后端未在限定时间内确认任务开始，请查看日志后重试。",
    "stop_timeout": "停止超时：已发送停止请求，但任务没有在限定时间内结束。请查看日志或按 F8。",
    "stop_failed": "发送停止请求失败，请查看日志或按 F8。",
    "task_error": "任务执行失败，详情见日志页。",
    "controller_error": "后端执行请求时出错，请查看日志。",
}

ROUTE_REASON_TEXT = {
    "draft": "站点数据草稿：还需要在游戏中录制一次才能运行。",
    "busy_self": "任务运行中，暂不能修改路线选择。",
    "busy_other": "其他任务正在运行，独立任务暂时不可用。",
}

DEFAULT_SUMMARY = {
    "ok": "任务完成",
    "warn": "任务完成，但需要注意",
    "mismatch": "结果与预期不符",
    "failed": "任务失败",
    "cancelled": "已取消",
}


# --------------------------------------------------------------------------
# Sanitising helpers
# --------------------------------------------------------------------------
def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _clean_text(value, limit: int = 400, *, multiline: bool = False) -> str:
    """Coerce any value to a bounded plain string (never HTML)."""
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    if not multiline:
        text = " ".join(text.split())
    else:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32)
    if len(text) > limit:
        text = text[: max(0, limit - 1)] + "…"
    return text


def _json_safe(value, *, depth: int = 0, str_limit: int = 1200, max_items: int = 160):
    """Convert controller-supplied DTO data to bounded JSON primitives."""
    if depth > 6:
        return ""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else 0.0
    if isinstance(value, str):
        return _clean_text(value, str_limit, multiline=True)
    if isinstance(value, (list, tuple)):
        return [_json_safe(v, depth=depth + 1, str_limit=str_limit, max_items=max_items)
                for v in list(value)[:max_items]]
    if isinstance(value, dict):
        out = {}
        for i, (k, v) in enumerate(value.items()):
            if i >= 60:
                break
            key = _clean_text(k, 80)
            if not key:
                continue
            out[key] = _json_safe(v, depth=depth + 1, str_limit=str_limit, max_items=max_items)
        return out
    return _clean_text(value, 400)


def _picked(value, lang: str, limit: int = 240) -> str:
    """Localised text from {'zh': ..., 'en': ...} or a plain value."""
    picked = (value.get(lang) or value.get("en") or value.get("zh") or "") if isinstance(value, dict) else value
    return _clean_text(picked if picked is not None else "", limit)


def _same_secret(a: str, b: str) -> bool:
    try:
        return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
    except Exception:
        return False


class IndependentWebBridge(BackdropBridgeMixin):
    """Page-private bridge registered as ``cspIndependent``.

    Controller protocol (all called on the GUI thread)::

        describe() -> {
            "busy": bool, "admin": bool, "game": bool,
            "recording": {"available": bool, "name": str, "events": int},
            "routes": [{"id", "name", "material", "region", "summary",
                        "recorded", "selected"}],
            "captions": {"auto.stamina": str, ...},       # optional
        }
        set_route(route_id, selected) -> None | {"ok": bool, "code": str}
        execute(job_id, action_id, args) -> {"ok": bool, "code": str}
        stop() -> None | {"ok": bool, "code": str}

    Worker events are delivered through :meth:`handle_event` on the GUI thread::

        {"type": "started", "job_id": n, "detail": str, "progress": {...}}
        {"type": "progress", "job_id": n, "detail": str,
         "progress": {"mode": "determinate"|"indeterminate", "done": int, "total": int}}
        {"type": "finished", "job_id": n, "status": "ok"|"warn"|"mismatch"|
         "failed"|"cancelled", "summary": str, "elapsed_s": float,
         "result": {...}, "error": {"code": str}}
        {"type": "context"}      # controller state changed (busy, admin, ...)
    """

    state_changed = Signal("QVariant")

    def __init__(self, controller, parent=None, *, clock=time.monotonic,
                 monotonic_ms=lambda: int(time.monotonic() * 1000),
                 ack_timeout_ms: int = ACK_TIMEOUT_MS,
                 stop_timeout_ms: int = STOP_TIMEOUT_MS,
                 confirm_ttl_s: float = CONFIRM_TTL_S):
        super().__init__(parent)
        self._controller = controller
        self._clock = clock
        self._monotonic_ms = monotonic_ms
        self._ack_timeout_ms = max(1, int(ack_timeout_ms))
        self._stop_timeout_ms = max(1, int(stop_timeout_ms))
        self._confirm_ttl_s = max(1.0, float(confirm_ttl_s))
        self._seq = 0
        self._job_seq = 0
        self._job: dict | None = None
        self._pending_confirm: dict | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self._on_deadline())
        self._deadline_kind = ""

    # ------------------------------------------------------------- utilities
    def _error_obj(self, code: str) -> dict:
        key = ERROR_TEXT.get(code, ERROR_TEXT["controller_error"])
        return {"code": code, "message": tr(key)}

    def _err(self, code: str, state: dict | None = None) -> dict:
        out = {"ok": False, "error": self._error_obj(code)}
        if state is not None:
            out["state"] = state
        return out

    def _labels(self) -> dict:
        return {key: tr(key) for key in UI_LABELS}

    def _describe(self) -> dict:
        raw = self._controller.describe()
        if not isinstance(raw, dict):
            raise TypeError("controller.describe() must return a dict")
        return self._normalize_ctx(raw)

    @staticmethod
    def _normalize_ctx(raw: dict) -> dict:
        rec_raw = raw.get("recording") if isinstance(raw.get("recording"), dict) else {}
        events = rec_raw.get("events")
        rec = {
            "available": bool(rec_raw.get("available", False)),
            "name": _clean_text(rec_raw.get("name") or "", 120),
            "events": max(0, min(1000000, int(events))) if _is_number(events) else 0,
        }
        routes = []
        seen = set()
        raw_routes = raw.get("routes") if isinstance(raw.get("routes"), list) else []
        for r in raw_routes:
            if not isinstance(r, dict):
                continue
            rid = r.get("id")
            if not isinstance(rid, str) or not rid or len(rid) > 128 or rid in seen:
                continue
            if any(ch.isspace() or ord(ch) < 32 for ch in rid):
                continue
            seen.add(rid)
            recorded = bool(r.get("recorded", False))
            routes.append({
                "id": rid,
                "name": r.get("name"), "material": r.get("material"),
                "region": r.get("region"), "summary": r.get("summary"),
                "recorded": recorded,
                "selected": bool(r.get("selected", False)) and recorded,
            })
        captions = {}
        raw_caps = raw.get("captions") if isinstance(raw.get("captions"), dict) else {}
        for k in SINGLE_IDS:
            val = raw_caps.get(k)
            if isinstance(val, str) and val.strip():
                captions[k] = _clean_text(val, 240)
        return {
            "admin": bool(raw.get("admin", False)),
            "busy": bool(raw.get("busy", False)),
            "game": bool(raw.get("game", False)),
            "recording": rec,
            "routes": routes,
            "captions": captions,
        }

    def _active(self) -> bool:
        return bool(self._job and self._job["phase"] in ACTIVE_PHASES)

    # ------------------------------------------------------------- view
    def _availability(self, action_id: str, ctx: dict) -> str | None:
        meta = ACTIONS[action_id]
        if self._active():
            return "busy_self"
        if ctx["busy"]:
            return "busy_other"
        if meta["admin"] and not ctx["admin"]:
            return "admin_required"
        if action_id == "gather":
            if not any(r["recorded"] and r["selected"] for r in ctx["routes"]):
                return "no_routes"
        if action_id == "play" and not ctx["recording"]["available"]:
            return "no_recording"
        return None

    def _job_view(self, *, now_ms: int) -> dict | None:
        job = self._job
        if job is None:
            return None
        if job["phase"] in ACTIVE_PHASES:
            elapsed_ms = max(0, int(job["elapsed_base_ms"]) + (now_ms - job["started_ms"]))
        else:
            elapsed_ms = int(job["elapsed_ms"])
        prog = job["progress"]
        percent = None
        if prog["mode"] == "determinate" and prog["total"] > 0:
            percent = max(0, min(100, int(round(prog["done"] * 100.0 / prog["total"]))))
        return {
            "id": job["id"], "action_id": job["action_id"], "title": tr(job["title_key"]),
            "group": ACTIONS[job["action_id"]]["group"], "phase": job["phase"],
            "status": job.get("status"),
            "started_at": job["started_at"], "elapsed_ms": elapsed_ms,
            "progress": {"mode": prog["mode"], "done": prog["done"], "total": prog["total"],
                         "percent": percent},
            "detail": job["detail"], "trail": list(job["trail"]),
            "summary": job.get("summary") or "",
            "finished_at": job.get("finished_at") or "",
            "result": _json_safe(job.get("result")) if job.get("result") is not None else None,
            "error": _json_safe(job.get("error")) if job.get("error") is not None else None,
        }

    def _view(self, ctx: dict | None = None) -> dict:
        if ctx is None:
            ctx = self._describe()
        lang = i18n.current()
        active = self._active()
        busy_other = bool(ctx["busy"]) and not active
        routes = []
        for r in ctx["routes"]:
            if active:
                reason = "busy_self"
            elif ctx["busy"]:
                reason = "busy_other"
            elif not r["recorded"]:
                reason = "draft"
            else:
                reason = None
            routes.append({
                "id": r["id"], "name": _picked(r["name"], lang, 160) or r["id"],
                "material": _picked(r["material"], lang, 120),
                "region": _picked(r["region"], lang, 120),
                "summary": _picked(r["summary"], lang, 320),
                "recorded": r["recorded"], "selected": bool(r["recorded"] and r["selected"]),
                "enabled": reason is None, "reason": reason,
                "reason_text": tr(ROUTE_REASON_TEXT[reason]) if reason else "",
            })
        actions = {}
        for aid, meta in ACTIONS.items():
            reason = self._availability(aid, ctx)
            caption = ctx["captions"].get(aid) if meta["group"] == "single" else None
            actions[aid] = {
                "id": aid, "group": meta["group"], "label": tr(meta["label"]),
                "title": tr(meta["title"]),
                "caption": caption or (tr(meta["caption"]) if meta["caption"] else ""),
                "icon": meta["icon"], "admin": meta["admin"], "confirm": meta["confirm"],
                "enabled": reason is None, "reason": reason,
                "reason_text": tr(ERROR_TEXT[reason]) if reason else "",
                "running": bool(active and self._job and self._job["action_id"] == aid),
            }
        selected = sum(1 for r in routes if r["selected"])
        ready_single = sum(1 for k in SINGLE_IDS if actions[k]["enabled"])
        notice = ""
        if busy_other:
            notice = tr("「每日任务」或其他任务正在运行，独立任务已暂时锁定；请等待其完成或按 F8 停止。")
        elif not ctx["admin"]:
            notice = tr("当前未以管理员身份运行：采集路线、全部单项、回主菜单、回放路线与地图传送已锁定。请在概览页以管理员重启 CSP。")
        phase = self._job["phase"] if self._job else "idle"
        return {
            "seq": self._seq,
            "version": APP_VERSION,
            "language": "en" if lang == "en" else "zh",
            "labels": self._labels(),
            "phase": phase,
            "job": self._job_view(now_ms=int(self._monotonic_ms())),
            "routes": routes,
            "actions": actions,
            "context": {
                "admin": ctx["admin"], "busy": ctx["busy"], "busy_other": busy_other,
                "game": ctx["game"], "recording": ctx["recording"],
                "routes_total": len(routes), "routes_selected": selected,
                "single_ready": ready_single,
            },
            "gate_notice": notice,
        }

    def _publish(self) -> dict:
        self._seq += 1
        view = self._view()
        view["seq"] = self._seq
        try:
            self.state_changed.emit(view)
        except Exception:  # noqa: BLE001 — a dead channel must not break a job
            pass
        return view

    def _current(self) -> dict | None:
        try:
            return self._view()
        except Exception:  # noqa: BLE001
            return None

    # ------------------------------------------------------------- timers
    def _arm(self, kind: str, ms: int) -> None:
        self._deadline_kind = kind
        self._timer.start(int(ms))

    def _disarm(self) -> None:
        self._deadline_kind = ""
        try:
            self._timer.stop()
        except Exception:  # noqa: BLE001
            pass

    def _on_deadline(self) -> None:
        kind = self._deadline_kind
        job = self._job
        if kind == "ack" and job and job["phase"] == "running" and not job["started"]:
            try:
                self._controller.stop()
            except Exception:  # noqa: BLE001
                pass
            msg = self._error_obj("start_timeout")["message"]
            self._finish(job, "failed", msg, None, {"kind": "notice", "text": msg},
                         {"code": "start_timeout", "message": msg})
        elif kind == "stop" and job and job["phase"] == "stopping":
            msg = self._error_obj("stop_timeout")["message"]
            self._finish(job, "failed", msg, None, {"kind": "notice", "text": msg},
                         {"code": "stop_timeout", "message": msg})
        self._deadline_kind = ""

    @staticmethod
    def _wall_clock() -> str:
        return time.strftime("%H:%M:%S")

    # ------------------------------------------------------------- job lifecycle
    def _new_job(self, action_id: str) -> dict:
        self._job_seq += 1
        return {
            "id": self._job_seq, "action_id": action_id, "title_key": ACTIONS[action_id]["title"],
            "phase": "running", "started": False, "started_at": self._wall_clock(),
            "started_ms": int(self._monotonic_ms()), "elapsed_base_ms": 0, "elapsed_ms": 0,
            "progress": {"mode": "indeterminate", "done": 0, "total": 0, "percent": None},
            "detail": tr("正在准备任务…"), "trail": [],
            "status": None, "summary": "", "finished_at": "", "result": None, "error": None,
        }

    def _set_progress(self, job: dict, raw) -> None:
        if not isinstance(raw, dict):
            return
        prog = job["progress"]
        mode = raw.get("mode")
        if mode in ("determinate", "indeterminate"):
            prog["mode"] = mode
        total = raw.get("total")
        if _is_number(total):
            prog["total"] = max(0, min(100000, int(total)))
        done = raw.get("done")
        if _is_number(done):
            cap = prog["total"] if prog["total"] else 100000
            prog["done"] = max(0, min(cap, int(done)))

    def _push_detail(self, job: dict, text: str, limit: int = 160) -> None:
        text = _clean_text(text, limit)
        if not text:
            return
        job["detail"] = text
        if job["trail"] and job["trail"][-1] == text:
            return
        job["trail"].append(text)
        if len(job["trail"]) > 4:
            del job["trail"][0 : len(job["trail"]) - 4]

    def _finish(self, job: dict, status: str, summary: str, elapsed_s, result, error: dict | None) -> None:
        if job is not self._job or job["phase"] == "finished":
            return
        job["phase"] = "finished"
        job["status"] = status
        job["summary"] = _clean_text(summary, 600, multiline=True) or tr(DEFAULT_SUMMARY[status])
        if _is_number(elapsed_s) and float(elapsed_s) >= 0:
            job["elapsed_ms"] = int(float(elapsed_s) * 1000)
        else:
            job["elapsed_ms"] = max(0, int(job["elapsed_base_ms"]) + (int(self._monotonic_ms()) - job["started_ms"]))
        job["finished_at"] = self._wall_clock()
        job["result"] = result if isinstance(result, dict) else {"kind": "notice", "text": job["summary"]}
        job["error"] = error
        job["started"] = True
        self._disarm()
        self._pending_confirm = None
        self._seq += 1
        try:
            view = self._view()
            view["seq"] = self._seq
            self.state_changed.emit(view)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------- public slots
    @Slot(result="QVariant")
    def get_snapshot(self):
        try:
            ctx = self._describe()
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": self._error_obj("context_unavailable"),
                    "seq": self._seq, "version": APP_VERSION,
                    "language": "en" if i18n.current() == "en" else "zh", "labels": self._labels()}
        view = self._view(ctx)
        view["seq"] = self._seq
        view["ok"] = True
        return view

    @Slot("QVariant", "QVariant", result="QVariant")
    def set_route(self, route_id, selected):
        if not isinstance(route_id, str) or not isinstance(selected, bool) or not route_id or len(route_id) > 128:
            return self._err("invalid_argument", self._current())
        try:
            ctx = self._describe()
        except Exception:  # noqa: BLE001
            return self._err("context_unavailable")
        if self._active():
            return self._err("busy_self", self._view(ctx))
        if ctx["busy"]:
            return self._err("busy_other", self._view(ctx))
        route = next((r for r in ctx["routes"] if r["id"] == route_id), None)
        if route is None:
            return self._err("unknown_route", self._view(ctx))
        if not route["recorded"]:
            return self._err("route_not_recorded", self._view(ctx))
        try:
            res = self._controller.set_route(route_id, selected)
        except Exception:  # noqa: BLE001
            return self._err("save_failed", self._current())
        if isinstance(res, dict) and res.get("ok") is False:
            code = res.get("code") if isinstance(res.get("code"), str) and res.get("code") in ERROR_TEXT else "save_failed"
            return self._err(code, self._current())
        try:
            view = self._publish()
        except Exception:  # noqa: BLE001
            return self._err("context_unavailable")
        return {"ok": True, "state": view}

    @Slot("QVariant", "QVariant", "QVariant", result="QVariant")
    def request_action(self, action_id, payload=None, token=""):
        if not isinstance(action_id, str) or action_id not in ACTIONS:
            return self._err("invalid_action")
        args, problem = self._validate_payload(action_id, payload)
        if problem:
            return self._err(problem)
        if token is None:
            token = ""
        if not isinstance(token, str) or len(token) > 128:
            return self._err("invalid_argument")
        meta = ACTIONS[action_id]
        try:
            ctx = self._describe()
        except Exception:  # noqa: BLE001
            return self._err("context_unavailable")
        try:
            view = self._view(ctx)
        except Exception:  # noqa: BLE001
            view = None
        reason = self._availability(action_id, ctx)
        if reason:
            return self._err(reason, view)

        if meta["confirm"]:
            pending = self._pending_confirm
            now = self._clock()
            if not token:
                self._pending_confirm = None
                confirm = self._build_confirm(action_id, args, ctx)
                self._pending_confirm = {
                    "token": confirm["token"], "action_id": action_id,
                    "digest": self._payload_digest(args), "expires_at": now + self._confirm_ttl_s,
                }
                out = {"ok": False, "error": self._error_obj("confirm_required"), "confirm": confirm}
                if view is not None:
                    out["state"] = view
                return out
            if pending is None or not _same_secret(pending["token"], token):
                return self._err("invalid_token", view)
            if now > pending["expires_at"]:
                self._pending_confirm = None
                return self._err("confirm_expired", view)
            if pending["action_id"] != action_id or pending["digest"] != self._payload_digest(args):
                return self._err("invalid_token", view)
            self._pending_confirm = None
        elif token:
            return self._err("invalid_token", view)

        # ---- start a job ------------------------------------------------
        prev_job = self._job
        job = self._new_job(action_id)
        self._job = job
        self._pending_confirm = None
        ok = False
        code = "controller_error"
        try:
            resp = self._controller.execute(job["id"], action_id, args)
            if isinstance(resp, dict) and resp.get("ok") is True:
                ok = True
            elif isinstance(resp, dict) and isinstance(resp.get("code"), str) and resp.get("code") in ERROR_TEXT:
                code = resp["code"]
        except Exception:  # noqa: BLE001
            ok = False
            code = "controller_error"
        if not ok:
            self._job = prev_job
            self._disarm()
            try:
                state = self._publish()
            except Exception:  # noqa: BLE001
                state = self._current()
            return self._err(code, state)
        # A synchronous controller may already have finished the job.
        if self._job is job and job["phase"] == "running" and not job["started"]:
            self._arm("ack", self._ack_timeout_ms)
        try:
            state = self._publish()
        except Exception:  # noqa: BLE001
            state = self._current()
        return {"ok": True, "job_id": job["id"], "state": state}

    @Slot(result="QVariant")
    def stop_action(self):
        job = self._job
        state = self._current()
        if job is None or job["phase"] not in ACTIVE_PHASES:
            return {"ok": True, "already": True, "stopping": False, "state": state}
        if job["phase"] == "stopping":
            return {"ok": True, "already": True, "stopping": True, "state": state}
        try:
            res = self._controller.stop()
        except Exception:  # noqa: BLE001
            return self._err("stop_failed", state)
        if isinstance(res, dict) and res.get("ok") is False:
            code = res.get("code") if isinstance(res.get("code"), str) and res.get("code") in ERROR_TEXT else "stop_failed"
            return self._err(code, state)
        if self._job is not job or job["phase"] == "finished":
            # Controller emitted a terminal event synchronously while stopping.
            return {"ok": True, "stopping": False, "state": self._current()}
        job["phase"] = "stopping"
        self._push_detail(job, tr("正在安全中止：等待当前步骤让出控制…"))
        self._arm("stop", self._stop_timeout_ms)
        state = self._publish()
        return {"ok": True, "stopping": True, "state": state}

    @Slot("QVariant", result="QVariant")
    def cancel_confirm(self, token):
        if not isinstance(token, str) or not token:
            return self._err("invalid_token")
        pending = self._pending_confirm
        if pending is None or not _same_secret(pending["token"], token):
            return self._err("invalid_token")
        self._pending_confirm = None
        return {"ok": True}

    # ------------------------------------------------------------- internal validation
    @staticmethod
    def _payload_digest(args: dict) -> str:
        raw = "\x1f".join(f"{k}={args[k]!r}" for k in sorted(args)).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _validate_payload(action_id: str, payload):
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return None, "invalid_payload"
        allowed = ("pin",) if action_id == "teleport" else ()
        for key in payload:
            if not isinstance(key, str) or key not in allowed:
                return None, "invalid_payload"
        if action_id == "teleport":
            pin = payload.get("pin", "")
            if pin is None:
                pin = ""
            if not isinstance(pin, str) or len(pin) > 200:
                return None, "invalid_payload"
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in pin):
                return None, "invalid_payload"
            pin = pin.strip()
            if len(pin) > MAX_PIN_CHARS:
                return None, "invalid_payload"
            return {"pin": pin}, None
        return {}, None

    def _build_confirm(self, action_id: str, args: dict, ctx: dict) -> dict:
        token = secrets.token_urlsafe(18)
        if action_id == "teleport":
            pin = args.get("pin", "")
            title = tr("确认要传送到图钉吗？")
            if pin:
                body = tr("将打开地图，并传送到思维图钉地点：「{pin}」。", pin=pin)
            else:
                body = tr("将打开地图，并传送到当前视野中面积最大的思维图钉（未填写地点名）。")
            note = tr("传送会立即移动游戏角色，并可能打断当前操作。请确认角色处于可以离开的状态。")
            confirm_label = tr("确认传送")
            detail = ["{}: {}".format(tr("地图传送"), pin or tr("当前视野最大锚点"))]
            tone = "danger"
        else:  # play
            rec = ctx["recording"]
            name = rec["name"] or "records\\*.json"
            title = tr("确认要回放这条录制吗？")
            body = tr("将回放最近的录制「{name}」，共 {events} 个输入事件。", name=name, events=rec["events"])
            note = tr("回放会向游戏窗口发送真实的键鼠输入。请确认游戏在前台，且角色位于安全位置。回放中可按 F9 或点击停止中断。")
            confirm_label = tr("确认回放")
            detail = ["{}: {}".format(tr("回放路线"), name),
                      "{}: {}".format(tr("输入事件"), rec["events"])]
            tone = "caution"
        return {
            "token": token, "action_id": action_id, "title": title, "body": body,
            "detail": detail, "note": note, "confirm_label": confirm_label,
            "cancel_label": tr("取消"), "tone": tone,
            "expires_in_ms": int(self._confirm_ttl_s * 1000),
        }

    # ------------------------------------------------------------- controller events
    def handle_event(self, ev) -> None:
        """Process an asynchronous worker event (GUI thread)."""
        if not isinstance(ev, dict):
            return
        typ = ev.get("type")
        if typ == "context":
            try:
                self._publish()
            except Exception:  # noqa: BLE001
                pass
            return
        job = self._job
        if job is None:
            return
        jid = ev.get("job_id")
        if not _is_number(jid) or int(jid) != job["id"] or job["phase"] == "finished":
            return
        changed = False
        if typ == "started":
            if job["phase"] != "running":
                return
            job["started"] = True
            if self._deadline_kind == "ack":
                self._disarm()
            detail = ev.get("detail")
            if isinstance(detail, str) and detail.strip():
                self._push_detail(job, detail)
            self._set_progress(job, ev.get("progress"))
            changed = True
        elif typ in ("progress", "detail", "log"):
            if job["phase"] == "stopping":
                return
            if not job["started"]:
                job["started"] = True
                if self._deadline_kind == "ack":
                    self._disarm()
            if typ == "progress":
                self._set_progress(job, ev.get("progress"))
                detail = ev.get("detail")
                if isinstance(detail, str) and detail.strip():
                    self._push_detail(job, detail)
                changed = True
            else:
                line = ev.get("detail") if typ == "detail" else (ev.get("text") or ev.get("message"))
                if isinstance(line, str) and line.strip():
                    self._push_detail(job, line, limit=140)
                    changed = True
        elif typ == "finished":
            self._handle_finished(job, ev)
            return
        if changed:
            try:
                self._publish()
            except Exception:  # noqa: BLE001
                pass

    def _handle_finished(self, job: dict, ev: dict) -> None:
        status = ev.get("status")
        if status not in TERMINAL_STATUSES:
            status = "failed"
        summary = ev.get("summary") if isinstance(ev.get("summary"), str) else ""
        elapsed = ev.get("elapsed_s", ev.get("elapsed"))
        result = ev.get("result") if isinstance(ev.get("result"), dict) else None
        err = None
        raw_err = ev.get("error")
        if isinstance(raw_err, dict) and isinstance(raw_err.get("code"), str):
            code = raw_err["code"] if raw_err["code"] in ERROR_TEXT else "task_error"
            err = {"code": code, "message": tr(ERROR_TEXT[code])}
        self._finish(job, status, summary, elapsed, result, err)

# --------------------------------------------------------------------------
# Late additions kept beside the registry for easy review when the page copy
# evolves.  (Appending here avoids touching the shared i18n catalog.)
# --------------------------------------------------------------------------
EN_EXTRA.update({
    "任务失败，详情见日志页。": "The task failed; see the Logs page for details.",
    "当前没有任何运行中的任务。": "No task is currently running.",
    "实际": "Actual",
    "备注": "Note",
    "仅显示前 {n} 条": "Showing the first {n} lines",
    "当前为离线预览：未连接 CSP 本地界面，所有操作已停用。请在 CSP 桌面程序中打开「独立任务」页。":
        "Offline preview: the local CSP interface is not connected and all actions are disabled. Open Independent Tasks inside the CSP desktop app.",
    "本地界面暂时不可用": "Local interface unavailable",
})

UI_LABELS = UI_LABELS + (
    
    
    "识别到 {n} 条文字", "仅显示前 {n} 条", "本地界面暂时不可用",
    "当前为离线预览：未连接 CSP 本地界面，所有操作已停用。请在 CSP 桌面程序中打开「独立任务」页。",
    "页面请求已发送，但未在限定时间内收到响应。",
    "不符", "等待", "任务失败，详情见日志页。",
)
EN_EXTRA.update({
    "识别画面文字": "Recognize on-screen text",
    "F9 结束 · 最长 15 分钟": "F9 stops · up to 15 min",
    "回放最近录制 · 需确认": "Replay latest · confirm",
})


EN_EXTRA.update({
    "地点名（留空 = 最大锚点）": "Place name (empty = largest anchor)",
})

EN_EXTRA.update({
    "不启动游戏、不收尾；红藤/咖啡次数在本页对应设置，其余沿用每日任务页参数。": "No game launch or cleanup; Scarlet Gambit/Coffee House counts use the settings saved on the native Independent page, other parameters follow Daily Tasks.",
})
UI_LABELS = UI_LABELS + ("地点名（留空 = 最大锚点）",)
