"""Optional Qt WebEngine host for local CSP HTML pages.

The existing QMainWindow shell (title bar, sidebar, tray, hotkey, status label)
stays native.  A host is created lazily only when a page is explicitly enabled
through ``SP_WEB_UI`` / ``CSP_WEB_UI``; without the flag this module is never
imported and Qt Widgets-only installations keep working unchanged.

One generic :class:`WebPageHost` serves every page that needs the standard
read-only csp:// profile/whitelist/channel boundary.  The gacha and independent
pages keep their own hardened host modules (single-page whitelists, distinct
channel object names); all six hosts share the same security model.

Security boundary:
  * assets are served read-only from ``web/`` through the custom ``csp://app``
    scheme; there is no HTTP server, file:// or remote URL.  Each host instance
    only whitelists the files its own page needs;
  * an off-the-record profile disables persistent cookies/storage;
  * a request interceptor and navigation whitelist reject anything else;
  * pages carry a strict Content-Security-Policy meta tag (no inline/eval/CDN);
  * each page gets its own QWebChannel exposing exactly the page-scoped
    business bridge (``csp`` / ``cspOverview`` / ``cspDaily`` / ``cspSettings``)
    plus the shared, tightly scoped ``cspTheme`` object (theme read/switch
    only); the gacha/independent hosts register ``cspGacha`` /
    ``cspIndependent`` plus the same ``cspTheme``.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, QUrl, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
                                     QWebEngineUrlRequestInterceptor, QWebEngineUrlRequestJob,
                                     QWebEngineUrlScheme, QWebEngineUrlSchemeHandler)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from gui.web_theme import HOST_BACKGROUND, attach_theme, theme_controller_for, theme_files, themed_entry

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_ROOT = os.path.join(ROOT, "web")
SCHEME = b"csp"
HOST = "app"
ENTRY = "logs.html"

# Only these fixed relative paths can ever be read from web/ (logs page).
WEB_FILES = {
    "logs.html": "text/html; charset=utf-8",
    "logs.css": "text/css; charset=utf-8",
    "logs.js": "text/javascript; charset=utf-8",
    "csp_bridge.js": "text/javascript; charset=utf-8",
    "qwebchannel.js": "text/javascript; charset=utf-8",
    "backdrop.css": "text/css; charset=utf-8",
    "backdrop.js": "text/javascript; charset=utf-8",
}

# Per-page asset whitelists for pages served by the generic WebPageHost below.
# Each page only ever sees its own HTML/CSS/JS (+ the shared qwebchannel.js and
# the page-private façade script it actually loads).  Gacha and independent
# hosts keep their own equivalent whitelists in their host modules.
PAGE_FILES = {
    "logs": WEB_FILES,
    "overview": {
        "overview.html": "text/html; charset=utf-8",
        "overview.css": "text/css; charset=utf-8",
        "overview.js": "text/javascript; charset=utf-8",
        "overview_bridge.js": "text/javascript; charset=utf-8",
        "qwebchannel.js": "text/javascript; charset=utf-8",
        "backdrop.css": "text/css; charset=utf-8",
        "backdrop.js": "text/javascript; charset=utf-8",
    },
    "daily": {
        "daily.html": "text/html; charset=utf-8",
        "daily.css": "text/css; charset=utf-8",
        "daily.js": "text/javascript; charset=utf-8",
        "daily_bridge.js": "text/javascript; charset=utf-8",
        "qwebchannel.js": "text/javascript; charset=utf-8",
        "backdrop.css": "text/css; charset=utf-8",
        "backdrop.js": "text/javascript; charset=utf-8",
    },
    "settings": {
        "settings.html": "text/html; charset=utf-8",
        "settings.css": "text/css; charset=utf-8",
        "settings.js": "text/javascript; charset=utf-8",
        "settings_bridge.js": "text/javascript; charset=utf-8",
        "qwebchannel.js": "text/javascript; charset=utf-8",
        "backdrop.css": "text/css; charset=utf-8",
        "backdrop.js": "text/javascript; charset=utf-8",
    },
}
# Daylight / Moonlit Salon appearance assets: the shared theme layer plus each
# page's generated light overrides.  Additive to every page whitelist above.
for _theme_page in list(PAGE_FILES):
    PAGE_FILES[_theme_page].update(theme_files(_theme_page))

PAGE_ENTRIES = {
    "logs": "logs.html",
    "overview": "overview.html",
    "daily": "daily.html",
    "settings": "settings.html",
}
PAGE_OBJECTS = {
    "logs": "csp",
    "overview": "cspOverview",
    "daily": "cspDaily",
    "settings": "cspSettings",
}

_SCHEME_REGISTERED = False


def register_web_scheme() -> None:
    """Register csp:// before QApplication/QWebEngine objects are created."""
    global _SCHEME_REGISTERED
    if _SCHEME_REGISTERED:
        return
    # Release builds never expose a DevTools/remote-debugging endpoint.
    os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.HostAndPort)
    scheme.setDefaultPort(-1)
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.LocalScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
    )
    QWebEngineUrlScheme.registerScheme(scheme)
    _SCHEME_REGISTERED = True


def _allowed_url(url: QUrl, files=None) -> bool:
    allowed = WEB_FILES if files is None else files
    return url.scheme() == "csp" and url.host() == HOST and url.path().lstrip("/") in allowed


class CspSchemeHandler(QWebEngineUrlSchemeHandler):
    """Read-only whitelist handler for csp://app/<file>."""

    def __init__(self, parent=None, files=None):
        super().__init__(parent)
        self.files = dict(WEB_FILES if files is None else files)
        self.served: list[dict] = []

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802
        url = job.requestUrl()
        path = url.path().lstrip("/")
        if url.host() != HOST or path not in self.files or "/" in path or "\\" in path or ".." in path:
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
        job.reply(QByteArray(self.files[path].encode("ascii")), buf)
        if len(self.served) < 500:
            self.served.append({"allowed": True, "path": path, "bytes": len(data)})


class RecordingInterceptor(QWebEngineUrlRequestInterceptor):
    """Allow only whitelisted local csp:// resources; block and record the rest."""

    def __init__(self, parent=None, files=None):
        super().__init__(parent)
        self.files = dict(WEB_FILES if files is None else files)
        self.requests: list[dict] = []
        self.blocked: list[dict] = []

    def interceptRequest(self, info) -> None:  # noqa: N802
        url = info.requestUrl()
        allowed = _allowed_url(url, self.files)
        rec = {"url": url.toString(), "scheme": url.scheme(), "host": url.host(), "allowed": allowed}
        if len(self.requests) < 1000:
            self.requests.append(rec)
        if not allowed:
            info.block(True)
            if len(self.blocked) < 200:
                self.blocked.append(rec)


class CspPage(QWebEnginePage):
    def __init__(self, profile, parent=None, files=None):
        super().__init__(profile, parent)
        self.files = dict(WEB_FILES if files is None else files)
        self.console_messages: list[dict] = []
        self.blocked_navigations: list[str] = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame) -> bool:  # noqa: N802
        ok = _allowed_url(url, self.files)
        if not ok and len(self.blocked_navigations) < 100:
            self.blocked_navigations.append(url.toString())
        return ok

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID) -> None:  # noqa: N802
        # Keep a small bounded diagnostic ring for tests; never print logs/data.
        if len(self.console_messages) < 200:
            self.console_messages.append({"level": int(level.value) if hasattr(level, "value") else str(level),
                                          "message": str(message)[:500], "line": int(lineNumber)})


class WebPageHost(QWidget):
    """One off-the-record WebEngine view bound to one page-scoped business bridge.

    The only other channel object is the shared ``cspTheme`` (theme read /
    switch only); it never exposes business state, config or window objects.

    ``page`` selects the default entry/object/whitelist (logs, overview, daily,
    settings).  The instance keeps its own scheme handler, interceptor, page,
    profile and QWebChannel, so two open pages never share a channel or expose
    each other's objects.
    """

    loadState = Signal(bool)

    def __init__(self, bridge, parent=None, *, page="logs", files=None, entry=None,
                 object_name=None, widget_name=None, view_name=None):
        super().__init__(parent)
        if page not in PAGE_FILES:
            raise ValueError("unknown web page: %r" % (page,))
        self.page_key = str(page)
        self.files = dict(PAGE_FILES[self.page_key] if files is None else files)
        self.entry = entry or PAGE_ENTRIES[self.page_key]
        self.object_name = object_name or PAGE_OBJECTS[self.page_key]
        base = self.page_key.capitalize()
        self.setObjectName(widget_name or f"Web{base}Host")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        # Shared per-window appearance controller (persisted ui.theme).  The
        # controller is created before the first paint so the native page
        # background and the csp:// boot hint already match the saved theme.
        self._theme_controller = theme_controller_for(parent, owner=self)
        self._theme = self._theme_controller.current()
        self._background = QColor(HOST_BACKGROUND.get(self._theme, "#0a0d12"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.view = QWebEngineView(self)
        self.view.setObjectName(view_name or f"Web{base}View")
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self.view)

        # Ensure the csp:// scheme is registered (no-op when main() already did it).
        register_web_scheme()

        # Parented, unnamed profile => off-the-record: no persistent cache/storage/cookies.
        self.profile = QWebEngineProfile(self)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        try:
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        except Exception:
            pass
        self.handler = CspSchemeHandler(self, files=self.files)
        self.profile.installUrlSchemeHandler(SCHEME, self.handler)
        self.interceptor = RecordingInterceptor(self, files=self.files)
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
        self.page = CspPage(self.profile, self, files=self.files)
        self.page.setBackgroundColor(self._background)
        self.view.setPage(self.page)
        self.page.loadFinished.connect(self._on_load_finished)
        # Reload/navigation tears down the old document while this QWebEnginePage
        # (and its WebChannel transport) survives.  Release page preview delivery
        # synchronously here instead of relying on an unload-time JS RPC; see
        # OverviewWebBridge.pause_preview and docs/WEB_UI.md.
        self.page.loadStarted.connect(self._on_page_load_started)
        try:
            self.profile.downloadRequested.connect(lambda item: item.cancel())
        except Exception:
            pass
        self.bridge = bridge
        self._bind_preview_release(bridge)
        self.channel = QWebChannel(self)
        self.channel.registerObject(self.object_name, bridge)
        # Second tightly scoped object on the same channel: cspTheme only.
        attach_theme(self.channel, self, parent, controller=self._theme_controller)
        self.theme_bridge = self._csp_theme_bridge
        self.page.setWebChannel(self.channel)
        self.view.load(QUrl(f"csp://{HOST}/{themed_entry(self.entry, self._theme)}"))
        self.view.setMinimumSize(QSize(320, 200))

    def _bind_preview_release(self, bridge) -> None:
        # Bridges without preview (logs/daily/settings) simply opt out.
        self._pause_preview = None
        release = getattr(bridge, "pause_preview", None)
        if not callable(release):
            return

        def _safe(reason: str) -> None:
            try:
                release(reason)
            except Exception:
                pass

        self._pause_preview = _safe
        # QWidget.destroyed fires after the C++ host died; only the still-living
        # bridge is touched through the closure, never the deleted widget/page.
        self.destroyed.connect(lambda *_args, _safe=_safe: _safe("destroyed"))

    def _on_page_load_started(self) -> None:
        callback = getattr(self, "_pause_preview", None)
        if callback is not None:
            callback("navigation")

    def closeEvent(self, event) -> None:  # noqa: N802
        callback = getattr(self, "_pause_preview", None)
        if callback is not None:
            callback("close")
        super().closeEvent(event)

    def _on_load_finished(self, ok: bool) -> None:
        self.loadState.emit(bool(ok))

    def url(self) -> str:
        return self.view.url().toString()


class LogsWebHost(WebPageHost):
    """QWebEngineView plus its private profile/handler for the local logs page."""

    def __init__(self, bridge, parent=None):
        super().__init__(bridge, parent, page="logs", files=WEB_FILES, entry=ENTRY,
                         object_name="csp", widget_name="WebLogsHost", view_name="WebLogsView")
