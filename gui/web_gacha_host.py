"""Optional Qt WebEngine host for the local HTML gacha page.

``GachaWebHost`` is the gacha slice of the same security model as
``gui.web_host.LogsWebHost``: an off-the-record QWebEngineProfile, a read-only
``csp://app`` scheme handler that can only serve the gacha whitelist below
(page HTML/CSS/JS + shared backdrop/theme assets), a request interceptor +
navigation whitelist that blocks everything else, and a QWebChannel carrying
only ``cspGacha`` (``GachaWebBridge``) plus the shared ``cspTheme`` object.

Usage in ``gui/qt_app.py`` (only when the optional HTML gacha page is enabled):

    from gui.web_host import register_web_scheme
    register_web_scheme()                       # once, before QApplication

    # lazily, the first time the gacha page is shown:
    from gui.web_gacha_bridge import GachaWebBridge, NativeGachaController
    from gui.web_gacha_host import GachaWebHost
    controller = NativeGachaController(
        self,                                   # parent for native file dialogs
        refresh_hook=self.do_gacha,             # existing OCR refresh entry point
        log=lambda t: self.log(t, "ok"),        # optional: route export/import notes to the native log
    )
    self._gacha_web_bridge = GachaWebBridge(controller, self, logger=self.log)
    self._gacha_web = GachaWebHost(self._gacha_web_bridge, self)
    # put it in the page stack / overlay, then show it when page "gacha" is active.
    ...
    # at the end of MainWindow.refresh_gacha(), after the native page updated:
    if getattr(self, "_gacha_web_bridge", None) is not None:
        self._gacha_web_bridge.notify_updated(getattr(self, "_gacha_last_result", None))

The bridge's ``get_view`` / ``get_snapshot`` / ``export_history`` / ``import_history``
work without any further host calls.  ``refresh()`` only needs
``NativeGachaController(refresh_hook=...)`` and the single
``notify_updated(last_result)`` call above when the existing background OCR
finishes (its ``bridge.gacha`` signal already triggers ``refresh_gacha``).

The module imports QtWebEngine, so keep it out of the default startup path
exactly like ``gui.web_host``.
"""
from __future__ import annotations

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, QUrl, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob, QWebEngineUrlSchemeHandler,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from gui.web_host import register_web_scheme
from gui.web_theme import HOST_BACKGROUND, attach_theme, theme_controller_for, theme_files, themed_entry

SCHEME = b"csp"
HOST = "app"
ENTRY = "gacha.html"
OBJECT_NAME = "cspGacha"

# Only these fixed relative paths under web/ can ever be served to the gacha page.
GACHA_WEB_FILES = {
    "gacha.html": "text/html; charset=utf-8",
    "gacha.css": "text/css; charset=utf-8",
    "gacha.js": "text/javascript; charset=utf-8",
    "qwebchannel.js": "text/javascript; charset=utf-8",
    "backdrop.css": "text/css; charset=utf-8",
    "backdrop.js": "text/javascript; charset=utf-8",
}
# Additive appearance assets (csp_theme.* + this page's Daylight overrides).
GACHA_WEB_FILES.update(theme_files("gacha"))
# Same list for callers that prefer to extend gui.web_host.WEB_FILES instead.
GACHA_PATH_TYPES = dict(GACHA_WEB_FILES)


def _allowed(url: QUrl) -> bool:
    return url.scheme() == "csp" and url.host() == HOST and url.path().lstrip("/") in GACHA_WEB_FILES


class GachaSchemeHandler(QWebEngineUrlSchemeHandler):
    """Read-only whitelist handler for csp://app/<gacha asset>."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.served: list[dict] = []

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802
        url = job.requestUrl()
        path = url.path().lstrip("/")
        if url.host() != HOST or path not in GACHA_WEB_FILES or "/" in path or "\\" in path or ".." in path:
            if len(self.served) < 300:
                self.served.append({"allowed": False, "path": path})
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        import os
        from gui.web_host import WEB_ROOT
        fs_path = os.path.join(WEB_ROOT, path)
        try:
            with open(fs_path, "rb") as fh:
                data = fh.read()
        except OSError:
            if len(self.served) < 300:
                self.served.append({"allowed": False, "path": path})
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        buf = QBuffer(job)
        buf.setData(QByteArray(data))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(QByteArray(GACHA_WEB_FILES[path].encode("ascii")), buf)
        if len(self.served) < 300:
            self.served.append({"allowed": True, "path": path, "bytes": len(data)})


class GachaRequestInterceptor(QWebEngineUrlRequestInterceptor):
    """Allow only whitelisted local gacha resources; block and record the rest."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.requests: list[dict] = []
        self.blocked: list[dict] = []

    def interceptRequest(self, info) -> None:  # noqa: N802
        url = info.requestUrl()
        ok = _allowed(url)
        rec = {"url": url.toString(), "scheme": url.scheme(), "host": url.host(), "allowed": ok}
        if len(self.requests) < 500:
            self.requests.append(rec)
        if not ok:
            info.block(True)
            if len(self.blocked) < 100:
                self.blocked.append(rec)


class GachaPage(QWebEnginePage):
    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console_messages: list[dict] = []
        self.blocked_navigations: list[str] = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame) -> bool:  # noqa: N802
        ok = _allowed(url)
        if not ok and len(self.blocked_navigations) < 100:
            self.blocked_navigations.append(url.toString())
        return ok

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID) -> None:  # noqa: N802
        # Small bounded diagnostic ring for tests; never printed or sent back to JS.
        if len(self.console_messages) < 200:
            self.console_messages.append({
                "level": str(level), "message": str(message)[:500], "line": int(lineNumber),
            })


class GachaWebHost(QWidget):
    """QWebEngineView + private off-the-record profile bound to one ``GachaWebBridge``."""

    loadFinished = Signal(bool)

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.setObjectName("WebGachaHost")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self._theme_controller = theme_controller_for(parent, owner=self)
        self._theme = self._theme_controller.current()
        self._background = QColor(HOST_BACKGROUND.get(self._theme, "#0a0d12"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.view = QWebEngineView(self)
        self.view.setObjectName("WebGachaView")
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self.view)

        # Ensure the csp:// scheme is registered (no-op when the app already did it).
        register_web_scheme()

        # Parented, unnamed profile => off-the-record: no persistent cache/storage/cookies.
        self.profile = QWebEngineProfile(self)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        try:
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        except Exception:
            pass
        self.handler = GachaSchemeHandler(self)
        self.profile.installUrlSchemeHandler(SCHEME, self.handler)
        self.interceptor = GachaRequestInterceptor(self)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        settings = self.profile.settings()
        for name, value in (
            ("LocalContentCanAccessRemoteUrls", False),
            ("LocalContentCanAccessFileUrls", False),
            ("JavascriptCanOpenWindows", False),
            ("JavascriptCanAccessClipboard", False),
            ("LocalStorageEnabled", False),
            ("PluginsEnabled", False),
            ("FullScreenSupportEnabled", False),
            ("ErrorPageEnabled", False),
        ):
            attr = getattr(QWebEngineSettings.WebAttribute, name, None)
            if attr is not None:
                settings.setAttribute(attr, value)
        self.page = GachaPage(self.profile, self)
        self.page.setBackgroundColor(self._background)
        self.view.setPage(self.page)
        self.page.loadFinished.connect(self._on_load_finished)
        try:
            self.profile.downloadRequested.connect(lambda item: item.cancel())
        except Exception:
            pass
        self.bridge = bridge
        self.channel = QWebChannel(self)
        self.channel.registerObject(OBJECT_NAME, bridge)
        attach_theme(self.channel, self, parent, controller=self._theme_controller)
        self.theme_bridge = self._csp_theme_bridge
        self.page.setWebChannel(self.channel)
        self.view.load(QUrl(f"csp://{HOST}/{themed_entry(ENTRY, self._theme)}"))
        self.view.setMinimumSize(QSize(320, 200))

    def _on_load_finished(self, ok: bool) -> None:
        self.loadFinished.emit(bool(ok))

    def url(self) -> str:
        return self.view.url().toString()


__all__ = [
    "GACHA_WEB_FILES", "GACHA_PATH_TYPES", "GachaSchemeHandler", "GachaRequestInterceptor",
    "GachaPage", "GachaWebHost", "ENTRY", "OBJECT_NAME",
]
