"""Lazy page registry/factories for the optional local HTML front end.

This module is imported only when a page is actually enabled and entered, so
the default native Qt Widgets start-up never touches Qt WebEngine.  Each page
gets its own bridge/controller/host and its own single-object QWebChannel.  The
bridge objects are plain QObjects owned by the MainWindow; the host owns the
off-the-record profile, read-only csp:// handler, interceptor and page.

Pages (sidebar index -> key -> channel object):

    0 overview    -> cspOverview
    1 daily       -> cspDaily
    2 gacha       -> cspGacha
    3 independent -> cspIndependent
    4 logs        -> csp
    5 settings    -> cspSettings
"""
from __future__ import annotations

PAGE_INDEX = {
    "overview": 0,
    "daily": 1,
    "gacha": 2,
    "independent": 3,
    "logs": 4,
    "settings": 5,
}
PAGE_ORDER = ("overview", "daily", "gacha", "independent", "logs", "settings")
INDEX_PAGE = {index: key for key, index in PAGE_INDEX.items()}
PAGE_LABELS = {
    "overview": "概览",
    "daily": "每日任务",
    "gacha": "抽卡记录",
    "independent": "独立任务",
    "logs": "日志",
    "settings": "设置",
}


def _overview(win):
    from gui.web_host import WebPageHost
    from gui.web_overview_bridge import OverviewWebBridge
    bridge = OverviewWebBridge(win, win)
    try:
        host = WebPageHost(bridge, win, page="overview")
    except Exception:
        bridge.stop()
        raise
    return {"bridge": bridge, "host": host}


def _daily(win):
    from gui.web_host import WebPageHost
    from gui.web_daily_bridge import DailyWebBridge
    bridge = DailyWebBridge(win, win)
    try:
        host = WebPageHost(bridge, win, page="daily")
    except Exception:
        bridge.stop()
        raise
    return {"bridge": bridge, "host": host}


def _gacha(win):
    from gui.web_gacha_host import GachaWebHost
    from gui.web_gacha_bridge import GachaWebBridge, NativeGachaController
    controller = NativeGachaController(
        win,
        refresh_hook=win.do_gacha,
        log=lambda text: win.log(text, "ok"),
    )
    bridge = GachaWebBridge(controller, win, logger=win.log)
    host = GachaWebHost(bridge, win)
    return {"bridge": bridge, "host": host, "controller": controller}


def _independent(win):
    from gui.web_independent_host import IndependentWebHost
    from gui.web_independent_bridge import IndependentWebBridge
    from gui.web_independent_adapter import IndependentControllerAdapter
    adapter = IndependentControllerAdapter(win, win)
    bridge = IndependentWebBridge(adapter, win)
    adapter.bind_emitter(bridge.handle_event)
    host = IndependentWebHost(bridge, win)
    return {"bridge": bridge, "host": host, "adapter": adapter}


def _logs(win):
    from gui.web_host import LogsWebHost
    from gui.web_bridge import WebUiBridge
    bridge = WebUiBridge(win, win)
    bridge.seed_logs(list(win._log_buf))
    try:
        host = LogsWebHost(bridge, win)
    except Exception:
        bridge.stop()
        raise
    return {"bridge": bridge, "host": host}


def _settings(win):
    from gui.web_host import WebPageHost
    from gui.web_settings_bridge import MainWindowSettingsController, SettingsWebBridge
    controller = MainWindowSettingsController(win)
    bridge = SettingsWebBridge(controller, win)
    host = WebPageHost(bridge, win, page="settings")
    return {"bridge": bridge, "host": host, "controller": controller}


_BUILDERS = {
    "overview": _overview,
    "daily": _daily,
    "gacha": _gacha,
    "independent": _independent,
    "logs": _logs,
    "settings": _settings,
}


def build_web_page(key: str, win) -> dict:
    """Construct the real bridge/controller/host pair for one page.

    Raises on any missing dependency/bridge error; the caller (MainWindow)
    catches it and keeps the native page.  Nothing here is constructed at
    import time.
    """
    if key not in _BUILDERS:
        raise KeyError("unknown web page: %r" % (key,))
    binding = _BUILDERS[key](win)
    binding["key"] = key
    binding["index"] = PAGE_INDEX[key]
    return binding
