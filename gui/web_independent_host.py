"""Optional Qt WebEngine host for the local "Independent Tasks" page.

Kept separate from ``gui.web_host`` (logs slice) so neither page has to change
its whitelist.  Integration exposes one page-scoped business bridge per window
(plus the shared ``cspTheme`` object on the same channel)::

    from gui.web_independent_host import IndependentWebHost, register_web_scheme
    register_web_scheme()                      # before QApplication is created
    adapter = IndependentControllerAdapter(win)
    bridge = IndependentWebBridge(adapter, win)
    adapter.bind_emitter(bridge.handle_event)
    host = IndependentWebHost(bridge, win)
    content_layout.addWidget(host, 1)

Security boundary mirrors the production logs host:
  * assets are served read-only from ``web/`` through ``csp://app/<file>``
    using a fixed file whitelist; nothing else is readable;
  * an off-the-record QWebEngineProfile keeps no cookies/cache/storage;
  * a request interceptor and navigation whitelist reject every other URL;
  * one page-private business object named ``cspIndependent`` plus the shared
    ``cspTheme`` object (theme read/switch only);
  * no downloads, popups, clipboard access or DevTools endpoint.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, QUrl, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
                                     QWebEngineUrlRequestInterceptor, QWebEngineUrlRequestJob,
                                     QWebEngineUrlSchemeHandler)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from gui.web_host import HOST, SCHEME, WEB_ROOT, register_web_scheme
from gui.web_theme import HOST_BACKGROUND, attach_theme, theme_controller_for, theme_files, themed_entry

ENTRY = "independent.html"
OBJECT_NAME = "cspIndependent"
WEB_FILES = {
    "independent.html": "text/html; charset=utf-8",
    "independent.css": "text/css; charset=utf-8",
    "independent.js": "text/javascript; charset=utf-8",
    "independent_bridge.js": "text/javascript; charset=utf-8",
    "qwebchannel.js": "text/javascript; charset=utf-8",
    "backdrop.css": "text/css; charset=utf-8",
    "backdrop.js": "text/javascript; charset=utf-8",
}
WEB_FILES.update(theme_files("independent"))
_URL_PREFIX = f"csp://{HOST}/"


def _allowed_file(path: str) -> bool:
    return path in WEB_FILES and "/" not in path and "\\" not in path and ".." not in path


def _allowed_url(url: QUrl) -> bool:
    return (url.scheme() == SCHEME.decode("ascii") and url.host() == HOST
            and _allowed_file(url.path().lstrip("/")))


class IndependentSchemeHandler(QWebEngineUrlSchemeHandler):
    """Read-only whitelist handler for the independent page resources."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.served: list[dict] = []

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802
        url = job.requestUrl()
        path = url.path().lstrip("/")
        ok_host = url.host() == HOST
        if not ok_host or not _allowed_file(path):
            if len(self.served) < 500:
                self.served.append({"allowed": False, "path": path})
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        fs_path = os.path.join(WEB_ROOT, path)
        try:
            with open(fs_path, "rb") as fh:
                data = fh.read()
        except OSError:
            if len(self.served) < 500:
                self.served.append({"allowed": False, "path": path})
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        buf = QBuffer(job)
        buf.setData(QByteArray(data))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(QByteArray(WEB_FILES[path].encode("ascii")), buf)
        if len(self.served) < 500:
            self.served.append({"allowed": True, "path": path, "bytes": len(data)})


class IndependentInterceptor(QWebEngineUrlRequestInterceptor):
    """Allow only whitelisted local csp:// app resources; block and record the rest."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.requests: list[dict] = []
        self.blocked: list[dict] = []

    def interceptRequest(self, info) -> None:  # noqa: N802
        url = info.requestUrl()
        allowed = _allowed_url(url)
        rec = {"url": url.toString(), "scheme": url.scheme(), "host": url.host(), "allowed": allowed}
        if len(self.requests) < 2000:
            self.requests.append(rec)
        if not allowed:
            info.block(True)
            if len(self.blocked) < 300:
                self.blocked.append(rec)


class IndependentPage(QWebEnginePage):
    """Page that keeps a bounded, readable console ring for verification."""

    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console_messages: list[dict] = []
        self.blocked_navigations: list[str] = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame) -> bool:  # noqa: N802
        ok = _allowed_url(url)
        if not ok and len(self.blocked_navigations) < 100:
            self.blocked_navigations.append(url.toString())
        return ok

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID) -> None:  # noqa: N802
        if len(self.console_messages) < 500:
            self.console_messages.append({
                "level": int(level.value) if hasattr(level, "value") else str(level),
                "message": str(message)[:1000], "line": int(lineNumber),
                "source": str(sourceID)[:300],
            })


class IndependentWebHost(QWidget):
    """QWebEngineView plus its private profile/handler for ``independent.html``."""

    loadState = Signal(bool)

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.setObjectName("WebIndependentHost")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self._theme_controller = theme_controller_for(parent, owner=self)
        self._theme = self._theme_controller.current()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.view = QWebEngineView(self)
        self.view.setObjectName("WebIndependentView")
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self.view)

        # Parented, unnamed profile => off-the-record: no persistent cache/storage/cookies.
        self.profile = QWebEngineProfile(self)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        try:
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        except Exception:  # noqa: BLE001
            pass
        self.handler = IndependentSchemeHandler(self)
        self.profile.installUrlSchemeHandler(SCHEME, self.handler)
        self.interceptor = IndependentInterceptor(self)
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
        self.page = IndependentPage(self.profile, self)
        self.page.setBackgroundColor(QColor(HOST_BACKGROUND.get(self._theme, "#0a0d12")))
        self.view.setPage(self.page)
        self.page.loadFinished.connect(self._on_load_finished)
        try:
            self.profile.downloadRequested.connect(lambda item: item.cancel())
        except Exception:  # noqa: BLE001
            pass
        self.bridge = bridge
        self.channel = QWebChannel(self)
        self.channel.registerObject(OBJECT_NAME, bridge)
        attach_theme(self.channel, self, parent, controller=self._theme_controller)
        self.theme_bridge = self._csp_theme_bridge
        self.page.setWebChannel(self.channel)
        self.view.load(QUrl(f"{_URL_PREFIX}{themed_entry(ENTRY, self._theme)}"))
        self.view.setMinimumSize(QSize(320, 200))

    def _on_load_finished(self, ok: bool) -> None:
        self.loadState.emit(bool(ok))

    def url(self) -> str:
        return self.view.url().toString()

    def reload_page(self) -> None:
        self.view.reload()

    def set_zoom(self, factor: float) -> None:
        self.view.setZoomFactor(float(factor))
