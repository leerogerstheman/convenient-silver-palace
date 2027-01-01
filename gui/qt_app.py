"""Convenient Silver Palace (CSP) - PySide6 界面。

导航：概览 / 每日任务 / 抽卡记录 / 独立任务 / 日志 / 设置。
"""
from __future__ import annotations

import copy
import ctypes
import os
import sys
import threading
import time
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, QTime, QTimer, Qt, Signal  # noqa: E402
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QIcon, QImage,  # noqa: E402
                           QLinearGradient, QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox,  # noqa: E402
                               QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLayout, QLineEdit, QMainWindow, QMenu, QPlainTextEdit,
                               QProgressBar, QPushButton, QScrollArea, QSizeGrip,
                               QSizePolicy, QStackedWidget, QSystemTrayIcon,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from sc import config, i18n, logbus, w32  # noqa: E402
from sc.game import Game  # noqa: E402
from sc.i18n import tr as T  # noqa: E402
from tasks import stamina_plan as stamina_sp  # noqa: E402
from tasks.gacha import BANNERS as GACHA_POOLS  # noqa: E402
from tasks.vine import ROLE_ORDER as VINE_ROLES  # noqa: E402
from gui.qt_i18n import localize_widget_tree  # noqa: E402
from gui import qt_theme  # noqa: E402
from gui.native_backdrop import NativeBackdropService, target_rect  # noqa: E402
from gui.native_appearance import NativeAppearancePanel  # noqa: E402
from gui import win_native_frame  # noqa: E402
from gui.qt_value_dropdown import (NumericDropdown, TimeSelect,  # noqa: E402
                                   coerce_bounded_int)
from gui.qt_wheel_guard import WheelSafeComboBox  # noqa: E402
from gui.web_theme import normalize_theme as _normalize_theme, theme_controller_for  # noqa: E402

ASSETS = os.path.join(ROOT, "gui", "assets")
CHECK_ICON = os.path.join(ASSETS, "check.png").replace("\\", "/")
CHEVRON_ICON = os.path.join(ASSETS, "chevron.png").replace("\\", "/")
# In-product brand mark: the project's adopted app artwork (identical to the
# 256px frame inside app.ico used for the window/taskbar/tray identity).
BRAND_ICON_FILE = os.path.join(ASSETS, "app_256.png")
GOLD = "#C8A25A"
GREEN = "#6FCF97"
RED = "#EB5757"
AMBER = "#F2C94C"
TEXT = "#E8E6E1"
MUTED = "#8A94A6"

STATUS_TEXT = {"pending": "等待", "running": "运行中", "ok": "完成", "skip": "跳过",
               "warn": "注意", "mismatch": "不符", "fail": "失败", "planned": "计划"}
STATUS_COLOR = {"pending": MUTED, "running": GOLD, "ok": GREEN, "skip": MUTED,
                "warn": AMBER, "mismatch": RED, "fail": RED, "planned": MUTED}

QSS = qt_theme.DARK_QSS  # Moonlit dark, unchanged; Daylight lives in gui.qt_theme


# Optional local HTML pages (progressive migration). Empty/unset => legacy Qt
# Widgets only. Example: SP_WEB_UI=logs (comma separated, "all" = every ready page).
WEB_PAGES = {"overview": 0, "daily": 1, "gacha": 2, "independent": 3,
              "logs": 4, "settings": 5}
_WEB_KEY_BY_INDEX = {v: k for k, v in WEB_PAGES.items()}
WEB_PAGE_TITLES = {"overview": "概览", "daily": "每日任务", "gacha": "抽卡记录",
                   "independent": "独立任务", "logs": "日志", "settings": "设置"}


def web_ui_pages() -> set[str]:
    raw = os.environ.get("SP_WEB_UI") or os.environ.get("CSP_WEB_UI") or ""
    pages: set[str] = set()
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        key = part.strip().lower()
        if not key or key in ("0", "off", "none", "false"):
            continue
        if key == "all":
            pages.update(WEB_PAGES)
        elif key in WEB_PAGES:
            pages.add(key)
    return pages


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def bgr_to_qimage(frame) -> QImage:
    import numpy as np
    h, w = frame.shape[:2]
    rgb = np.ascontiguousarray(frame[:, :, ::-1])
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()


# Frameless windows keep their custom Qt chrome, but on real Windows the shell
# also participates in native non-client hit testing so Windows itself owns
# caption drags (Aero Snap, the top Snap layouts bar) and maximizer hover.
RESIZE_BORDER = 6
_HT_CAPTION = win_native_frame.HTCAPTION
_HT_MAXBUTTON = win_native_frame.HTMAXBUTTON
_HT_LEFT, _HT_RIGHT, _HT_TOP, _HT_TOPLEFT, _HT_TOP_RIGHT = 10, 11, 12, 13, 14
_HT_BOTTOM, _HT_BOTTOMLEFT, _HT_BOTTOMRIGHT = 15, 16, 17


def resize_hit_code(width: int, height: int, x: int, y: int,
                    border: int = RESIZE_BORDER, *, maximized: bool = False) -> int:
    """Return the Win32 HT* code for a window-local point, or 0 for client area.

    Kept as a pure function so the edge/corner mapping is covered by the
    offscreen regression; the real pointer drag is a thin nativeEvent wrapper.
    """
    if maximized or width <= 0 or height <= 0:
        return 0
    b = max(1, min(int(border), width // 3, height // 3))
    left, right = x < b, x >= width - b
    top, bottom = y < b, y >= height - b
    if not (left or right or top or bottom):
        return 0
    if left and top:
        return _HT_TOPLEFT
    if right and top:
        return _HT_TOP_RIGHT
    if left and bottom:
        return _HT_BOTTOMLEFT
    if right and bottom:
        return _HT_BOTTOMRIGHT
    if left:
        return _HT_LEFT
    if right:
        return _HT_RIGHT
    if top:
        return _HT_TOP
    return _HT_BOTTOM


class FlowLayout(QLayout):
    """Left-to-right layout that wraps whole controls onto the next line.

    Unlike blindly shrinking a row, every button/field keeps its preferred
    width (nothing becomes unreadable); the row only grows taller.  The
    parent QVBoxLayout sees hasHeightForWidth()/heightForWidth(), so the page
    scroll area gets the real content height.  Items are vertically centred
    inside each line so short labels align with combo boxes/spin boxes.
    """

    def __init__(self, parent=None, hspacing: int = 6, vspacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._hspacing = max(0, int(hspacing))
        self._vspacing = max(0, int(vspacing))
        self.setContentsMargins(0, 0, 0, 0)

    def __del__(self):
        while self.count():
            self.takeAt(0)

    def addItem(self, item):  # noqa: N802 - Qt API
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        return self._arrange(QRect(0, 0, int(width), 0), True)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._arrange(rect, False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        size = QSize(0, 0)
        for item in self._items:
            size = size.expandedTo(item.sizeHint())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _lines(self, available: int):
        lines = []
        line = []
        x = 0
        line_h = 0
        for item in self._items:
            hint = item.sizeHint()
            iw, ih = max(0, hint.width()), max(0, hint.height())
            if line and x + iw > available:
                lines.append((line, line_h))
                line, x, line_h = [], 0, 0
            line.append((item, x, iw, ih))
            x += iw + self._hspacing
            line_h = max(line_h, ih)
        if line:
            lines.append((line, line_h))
        return lines

    def _arrange(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        available = max(0, eff.width())
        y = 0
        lines = self._lines(available)
        for line, line_h in lines:
            for item, ix, iw, ih in line:
                if not test_only:
                    item.setGeometry(QRect(eff.x() + ix, eff.y() + y + (line_h - ih) // 2,
                                           iw, ih))
            y += line_h + self._vspacing
        if lines:
            y -= self._vspacing
        return y + m.top() + m.bottom()


class WrappingTable(QTableWidget):
    """Table whose wrapped cells always get enough row height.

    Qt wraps item text but does not recompute row heights when the viewport
    or a stretched column changes width.  Refitting on resize and on header
    section changes keeps every cell fully readable instead of clipping the
    second line of a long status/result/detail.  A minimum row height keeps
    the original compact rhythm for one-line rows.
    """

    def __init__(self, rows: int, cols: int, parent=None):
        super().__init__(rows, cols, parent)
        self._refitting = False
        self._min_row_height = 0
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.horizontalHeader().sectionResized.connect(lambda *_: self.refit_rows())

    def set_min_row_height(self, height: int) -> None:
        self._min_row_height = max(0, int(height))

    def refit_rows(self) -> None:
        if getattr(self, "_refitting", False):
            return
        self._refitting = True
        try:
            self.resizeRowsToContents()
            floor = getattr(self, "_min_row_height", 0)
            if floor:
                for r in range(self.rowCount()):
                    if self.rowHeight(r) < floor:
                        self.setRowHeight(r, floor)
        finally:
            self._refitting = False

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.refit_rows()

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        self.refit_rows()


class Bridge(QObject):
    log = Signal(str, str)
    busy = Signal(bool)
    frame = Signal(object)
    restore = Signal()
    gacha = Signal()
    combat_mode = Signal(str)
    stopped = Signal(str)
    status = Signal(object)
    progress = Signal(object)
    gather = Signal(object)
    close_app = Signal()


class StatCard(QFrame):
    def __init__(self, title: str, value: str = "—", accent: str = "gold", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(92)
        self._theme = "dark"
        self._accent = qt_theme.role_for(accent) or accent
        self._accent_text = self._resolve_accent()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("Muted")
        t.setWordWrap(True)
        self.val = QLabel(value)
        self.val.setObjectName("Big")
        self.val.setStyleSheet(f"color: {self._accent_text};")
        self.sub = QLabel("")
        self.sub.setObjectName("Muted")
        self.sub.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(self.val)
        lay.addWidget(self.sub)

    def _resolve_accent(self) -> str:
        return qt_theme.color(self._accent, self._theme)

    def set_theme(self, theme: str) -> None:
        self._theme = _normalize_theme(theme)
        self._accent_text = self._resolve_accent()
        self.val.setStyleSheet(f"color: {self._accent_text};")

    def set(self, value: str, sub: str = "", accent: str | None = None):
        self.val.setText(value)
        if accent:
            self._accent = qt_theme.role_for(accent) or accent
            self._accent_text = self._resolve_accent()
            self.val.setStyleSheet(f"color: {self._accent_text};")
        self.sub.setText(sub)


class GachaChart(QWidget):
    """单卡池出金时间线：每根横条 = 距上次五星的抽数，并标注每次出金的时间。"""

    ROW_H = 38
    TOP = 4
    BOTTOM = 24
    LEFT = 196
    RIGHT = 74

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.items = []
        self.avg = 0.0
        self._theme = "dark"

    def set_theme(self, theme: str) -> None:
        theme = _normalize_theme(theme)
        if theme != self._theme:
            self._theme = theme
            self.update()

    def set_data(self, items, avg):
        self.items = list(items or [])
        self.avg = float(avg or 0)
        h = 90 if not self.items else self.TOP + len(self.items) * self.ROW_H + self.BOTTOM
        self.setFixedHeight(max(90, h))
        self.update()

    def paintEvent(self, e):
        theme = self._theme
        surface = qt_theme.WINDOW_SURFACE[theme]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self.items:
            p.setPen(QColor(qt_theme.color("muted", theme)))
            p.setFont(QFont("Microsoft YaHei UI", 10))
            p.drawText(self.rect(), Qt.AlignCenter, T("本卡池范围内还没有金色记录（名字颜色为金色才算 5★）"))
            p.end()
            return
        items = self.items
        max_n = max([int(it.get("since") or 0) for it in items] + [int(self.avg or 0), 1])
        left, right = self.LEFT, self.RIGHT
        top, bottom = self.TOP, self.BOTTOM
        n = len(items)
        row_h = self.ROW_H
        bar_x = left
        bar_w = max(40, w - left - right)
        rows_bottom = top + row_h * n
        if self.avg:
            ax = bar_x + bar_w * (self.avg / max_n)
            pen = QPen(QColor(*surface["chart_average"]))
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(int(ax), top - 2, int(ax), int(rows_bottom))
            p.setPen(QColor(qt_theme.color("muted", theme)))
            p.setFont(QFont("Microsoft YaHei UI", 8))
            p.drawText(int(ax) - 30, int(rows_bottom + 2), 60, 16, Qt.AlignCenter,
                       T("均 {n}", n=f"{self.avg:.0f}"))
        gold_top = QColor(qt_theme.color("chart_gold_top", theme))
        gold_bot = QColor(qt_theme.color("chart_gold_bottom", theme))
        for i, it in enumerate(items):
            y = top + i * row_h
            name = str(it.get("name", ""))
            p.setPen(QColor(qt_theme.color("text", theme)))
            p.setFont(QFont("Microsoft YaHei UI", 9))
            p.drawText(6, int(y + 1), left - 14, 20, Qt.AlignVCenter | Qt.AlignLeft, name[:14])
            when = str(it.get("time", ""))
            if when:
                p.setPen(QColor(qt_theme.color("muted", theme)))
                p.setFont(QFont("Microsoft YaHei UI", 8))
                p.drawText(6, int(y + 18), left - 14, 16, Qt.AlignVCenter | Qt.AlignLeft, when)
            since = int(it.get("since") or 0)
            bw = max(6, bar_w * (since / max_n))
            g = QLinearGradient(bar_x, 0, bar_x + bw, 0)
            g.setColorAt(0, gold_top)
            g.setColorAt(1, gold_bot)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            bh = max(10, row_h - 18)
            p.drawRoundedRect(int(bar_x), int(y + (row_h - bh) / 2), int(bw), bh, 4, 4)
            p.setPen(QColor(qt_theme.color("text", theme)))
            p.setFont(QFont("Microsoft YaHei UI", 8))
            p.drawText(int(bar_x + bw + 6), int(y), 70, int(row_h),
                       Qt.AlignVCenter | Qt.AlignLeft,
                       T("抽 {n}", n=since))
        p.end()


class ThemeSwitch(QWidget):
    """Visible day/night control bound to the window's shared ThemeController.

    Both instances (title bar and native Settings page) are views over the same
    controller.  A click asks the controller to persist the new value; the
    checked state follows only the controller's authoritative ``current()`` and
    ``changed`` signal, so a failed save rolls the buttons back to the theme
    that is actually active and never pretends the choice was stored.  The
    pair is kept mutually exclusive by ``_sync`` rather than Qt's
    autoExclusive flag, which drops TabFocus from the checked button.
    """

    saveFailed = Signal(str)
    _CHOICES = (
        ("light", "☀ 日间", "外观主题：日间（浅色）",
         "日间（浅色主题）：明亮暖白，适合白天使用"),
        ("dark", "☾ 夜间", "外观主题：夜间（深色）",
         "夜间（深色主题）：月夜银厅，默认外观，适合夜间使用"),
    )

    def __init__(self, controller, parent=None, *, with_caption: bool = True):
        super().__init__(parent)
        self.setObjectName("ThemeSwitch")
        self._controller = controller
        self._buttons: dict[str, QPushButton] = {}
        # One horizontal row (caption + Day + Night); a save failure is shown
        # on its own line underneath instead of squeezing the caption or
        # pushing the window buttons out of the title bar.
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        lay.addLayout(row)
        self.caption: QLabel | None = None
        if with_caption:
            self.caption = QLabel(T("外观主题："))
            self.caption.setObjectName("ThemeCaption")
            row.addWidget(self.caption)
        for theme, label, accessible, tip in self._CHOICES:
            b = QPushButton(T(label))
            b.setObjectName("ThemeChoice")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.StrongFocus)
            b.setMinimumHeight(26)
            b.setAccessibleName(T(accessible))
            b.setToolTip(T(tip))
            b.clicked.connect(lambda _checked=False, value=theme: self._choose(value))
            row.addWidget(b)
            self._buttons[theme] = b
        self.btn_light = self._buttons["light"]
        self.btn_dark = self._buttons["dark"]
        self.error = QLabel("")
        self.error.setObjectName("ThemeError")
        self.error.setMinimumHeight(18)
        self.error.setVisible(False)
        lay.addWidget(self.error)
        self._on_controller_changed(_normalize_theme(self._controller.current()))
        self._controller.changed.connect(self._on_controller_changed)

    def buttons(self) -> dict[str, QPushButton]:
        return dict(self._buttons)

    def _theme_word(self, theme: str) -> str:
        return T("日间") if theme == "light" else T("夜间")

    def _on_controller_changed(self, theme: str) -> None:
        self._sync()
        self._set_error("")

    def _sync(self) -> None:
        current = _normalize_theme(self._controller.current())
        target = self._buttons.get(current)
        if target is not None:
            target.setChecked(True)
        for name, button in self._buttons.items():
            if name != current:
                button.setChecked(False)

    def _set_error(self, message: str) -> None:
        self.error.setText(message)
        self.error.setVisible(bool(message))
        parent = self.parentWidget()
        if parent is not None and hasattr(parent, "_schedule_fit"):
            parent._schedule_fit()

    def _choose(self, theme: str) -> None:
        result = self._controller.set_theme(theme)
        if isinstance(result, dict) and result.get("ok"):
            self._sync()
            self._set_error("")
            return
        # The controller rolled its in-memory value back; mirror the real state
        # and surface the failure in place instead of showing a false success.
        current = _normalize_theme(self._controller.current())
        self._sync()
        message = T("保存失败，当前仍为{theme}", theme=self._theme_word(current))
        self._set_error(message)
        self.saveFailed.emit(message)


class BrandIcon(QWidget):
    """Native-painted brand mark backed by the shipped application artwork.

    The artwork is the project's own adopted app icon (``app_256.png``, the
    same 256px frame as ``app.ico``), so the in-window mark, the taskbar icon
    and the executable icon share one identity.  Painting from the 256px
    source at paint time keeps it sharp at any logical size / device pixel
    ratio.  A thin theme-aware hairline frames the warm tile on both the
    Moonlit (dark) and Daylight (light) title-bar/sidebar surfaces.
    """
    THEME_RING = {qt_theme.THEME_DARK: (200, 162, 90, 170),
                  qt_theme.THEME_LIGHT: (128, 101, 52, 165)}

    def __init__(self, size: int = 24, parent: QWidget | None = None):
        super().__init__(parent)
        self._size = max(16, int(size))
        self._theme = qt_theme.THEME_DARK
        self._source = QPixmap(BRAND_ICON_FILE)
        if self._source.isNull():
            # Future-proofing if only the multi-size ICO is ever packaged.
            self._source = QIcon(os.path.join(ASSETS, "app.ico")).pixmap(
                self._size * 2, self._size * 2)
        self.setObjectName("BrandIcon")
        self.setFixedSize(self._size, self._size)
        self.setFocusPolicy(Qt.NoFocus)
        # Decorative: never steal title-bar drag / clicks from the window.
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAccessibleName("Convenient Silver Palace")

    def sourceAvailable(self) -> bool:
        return not self._source.isNull()

    def theme(self) -> str:
        return self._theme

    def set_theme(self, theme: str) -> None:
        theme = qt_theme.normalize_theme(theme)
        if theme != self._theme:
            self._theme = theme
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    def minimumSizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rect = QRectF(self.rect())
        radius = rect.width() * 0.22
        frame = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        if not self._source.isNull():
            p.drawPixmap(rect.toRect(), self._source)
        else:
            # Never leave an empty hole if an asset is missing; keep the tile
            # in the same brand gold so layout/readability still hold.
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(qt_theme.color("gold", self._theme)))
            p.drawRoundedRect(frame, radius, radius)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(*self.THEME_RING[self._theme]), 1))
        p.drawRoundedRect(frame, radius, radius)
        p.end()


class TitleBar(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__(win)
        self.setObjectName("NativeTitleBar")
        # Needed so the active-backdrop window stylesheet can give the chrome
        # a readable translucent surface over a user picture.  With no
        # picture no QSS rule targets it, so the default look is unchanged.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.win = win
        self._drag = None
        self._fitting = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 10, 12, 6)
        self.brand_icon = BrandIcon(24, self)
        self.brand_icon.setProperty("brandRole", "title")
        lay.addWidget(self.brand_icon, 0, Qt.AlignVCenter)
        dot = QLabel("◆")
        dot.setObjectName("TitleDot")
        self.dot = dot
        self.title = QLabel("CSP · CONVENIENT SILVER PALACE")
        self.title.setObjectName("H2")
        lay.addWidget(dot)
        lay.addSpacing(6)
        lay.addWidget(self.title)
        lay.addStretch(1)
        # Always visible on every page and window size (outside the page stack).
        self.theme_switch = ThemeSwitch(self.win._theme_controller, self)
        lay.addWidget(self.theme_switch)
        lay.addSpacing(10)
        self.window_buttons = []
        for text, fn in [("—", self.win.showMinimized),
                         ("□", self.win.toggle_max),
                         ("✕", self.win.close)]:
            b = QPushButton(text)
            b.setObjectName("Ghost")
            b.setFixedSize(30, 26)
            b.clicked.connect(fn)
            lay.addWidget(b)
            self.window_buttons.append(b)
        # Native WM_NCHITTEST maps this custom glyph to HTMAXBUTTON so Windows
        # shows Snap layouts on hover; clicks are forwarded from NC messages.
        self.maximize_button = self.window_buttons[1]
        self._fitting = False

    def _schedule_fit(self):
        # Synchronous: a deferred timer could outlive a closed window.
        if getattr(self, "_fitting", False):
            return
        self._fit_compact()

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self._fit_compact()

    def _fit_compact(self):
        """Keep the theme switch and window buttons whole at narrow widths.

        At normal sizes the brand title and theme caption stay untouched.  Only
        when the row would otherwise squeeze its controls do we drop the purely
        decorative brand first, then the caption; the theme buttons, their
        tooltips/accessible names and all three window buttons always remain.
        """
        if getattr(self, "_fitting", False):
            return
        lay = self.layout()
        if lay is None or not self.isVisible():
            return
        self._fitting = True
        try:
            caption = self.theme_switch.caption
            # Preferred state first; measure, then shed decoration only if needed.
            self.dot.setVisible(True)
            self.title.setVisible(True)
            if caption is not None:
                caption.setVisible(True)
            for _ in range(3):
                lay.invalidate()
                lay.activate()
                if lay.sizeHint().width() <= self.width():
                    break
                if self.title.isVisible():
                    self.title.setVisible(False)
                    self.dot.setVisible(False)
                elif caption is not None and caption.isVisible():
                    caption.setVisible(False)
                else:
                    break
        finally:
            self._fitting = False

    def draggable_at(self, pos: QPoint) -> bool:
        """Whether a TitleBar-local point is real caption surface.

        Blank title-bar area and the purely decorative brand/dot/title widgets
        pass through to the native caption.  Interactive children (theme pill,
        its buttons, and the three window buttons) stay client-area controls.
        """
        if not self.rect().contains(pos):
            return False
        child = self.childAt(pos)
        pass_through = (self.brand_icon, self.dot, self.title)
        while child is not None and child is not self:
            if child not in pass_through:
                return False
            child = child.parentWidget()
        return True

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            # On the real Windows QPA, WM_NCHITTEST returns HTCAPTION for this
            # region: Windows runs the native move loop (and its Snap UI), so
            # no Qt mouse-move emulation may also run.  The delta fallback is
            # kept for offscreen tests and non-Windows platforms.
            if win_native_frame.native_windows_qpa(self.win):
                self._drag = None
                return
            self._drag = e.globalPosition().toPoint() - self.win.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.win.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


STATUS_ROLE = {"pending": "muted", "running": "gold", "ok": "green", "skip": "muted",
               "warn": "amber", "mismatch": "red", "fail": "red", "planned": "muted"}


class StatusPanel(QFrame):
    """任务状态表：每行 = 步骤 / 状态 / 预期 / 实际说明；不符或失败标红。"""

    def __init__(self, compact: bool = False):
        super().__init__()
        self.setObjectName("Card")
        self._theme = "dark"
        self._roles: dict[tuple[int, int], str] = {}
        self._statuses: dict[int, str] = {}
        self.compact = compact
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        self.table = WrappingTable(0, 4)
        self.table.setHorizontalHeaderLabels([T("步骤"), T("状态"), T("预期"), T("实际 / 说明")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.ElideNone)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(30 if compact else 38)
        self.table.set_min_row_height(30)
        self.table.setMinimumHeight(8 if compact else 60)
        lay.addWidget(self.table)
        self.rows: dict[str, int] = {}
        self.order: list[str] = []
        self.results: dict[str, dict] = {}

    def set_plan(self, rows):
        self.order = [r.get("id") for r in rows]
        self.rows = {rid: i for i, rid in enumerate(self.order)}
        self.results = {}
        self._roles = {}
        self._statuses = {}
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self._set_cell(i, 0, r.get("title", ""), "text")
            self._set_status(i, "pending")
            self._set_cell(i, 2, r.get("expected", ""), "muted")
            self._set_cell(i, 3, "", "muted")
        if not rows:
            self.table.setMinimumHeight(8 if self.compact else 60)
        else:
            self.table.setMinimumHeight(min(360, max(90 if self.compact else 140,
                                                     42 + 32 * len(rows))))
        self.table.refit_rows()

    def _set_cell(self, row, col, text, role):
        self._roles[(row, col)] = role
        it = self.table.item(row, col)
        if it is None:
            it = QTableWidgetItem()
            self.table.setItem(row, col, it)
        it.setText(str(text or ""))
        it.setForeground(QColor(qt_theme.color(role, self._theme)))
        it.setToolTip(str(text or ""))

    def _row_tint(self, status):
        if status in ("mismatch", "fail"):
            rgb = qt_theme.color("red", self._theme)
            alpha = (42 if status == "mismatch" else 34) if self._theme == "light" else (46 if status == "mismatch" else 36)
        elif status == "warn":
            rgb = qt_theme.color("amber", self._theme)
            alpha = 30 if self._theme == "light" else 26
        else:
            return None
        c = QColor(rgb)
        c.setAlpha(alpha)
        return c

    def _apply_row_bg(self, row, status):
        bg = self._row_tint(status)
        for c in range(4):
            it = self.table.item(row, c)
            if it is not None:
                it.setBackground(QBrush(bg) if bg is not None else QBrush(Qt.NoBrush))

    def apply_theme(self, theme):
        theme = _normalize_theme(theme)
        self._theme = theme
        for (row, col), role in list(self._roles.items()):
            it = self.table.item(row, col)
            if it is not None:
                it.setForeground(QColor(qt_theme.color(role, theme)))
        for row, status in list(self._statuses.items()):
            self._apply_row_bg(row, status)

    def _set_status(self, row, status):
        role = STATUS_ROLE.get(status, "text")
        self._statuses[row] = status
        self._set_cell(row, 1, T(STATUS_TEXT.get(status, status)), role)
        self._apply_row_bg(row, status)

    def update_event(self, ev):
        iid = ev.get("id")
        if iid not in self.rows:
            return
        i = self.rows[iid]
        typ = ev.get("type")
        if typ == "start":
            self._set_status(i, "running")
            self._set_cell(i, 3, ev.get("detail", "") or T("正在执行…"), "gold")
        elif typ == "update":
            self._set_cell(i, 3, ev.get("detail", ""), "text")
        elif typ == "result":
            st = ev.get("status", "fail")
            self.results[iid] = ev
            self._set_status(i, st)
            actual = ev.get("actual", "")
            if ev.get("detail"):
                actual = f"{actual}（{ev['detail']}）"
            self._set_cell(i, 3, actual, STATUS_ROLE.get(st, "text"))
        # Result/detail text may be longer than the single-line default row;
        # grow the row so the whole wrapped text stays readable.
        self.table.refit_rows()



class _RunnerCtx:
    """DailyRunner 与 GUI 之间的桥：获取/启动/关闭游戏。"""

    def __init__(self, win: "MainWindow"):
        self.win = win

    def get_game(self):
        return self.win.ensure_game()

    def launch(self):
        from tasks.launch import main as launch_main
        confirmed = bool(launch_main())
        g = self.win.ensure_game()
        # True only when the launch script itself confirmed the world HUD.
        return bool(confirmed and g)

    def close_game(self):
        return self.win.close_game_process()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(T("Convenient Silver Palace · 每日助手"))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(1300, 880)
        # Explicit, reachable bounds: fits 1366x768 / 1024-class non-fullscreen
        # desktops; content never needs to shrink below readable type because
        # pages scroll (both axes as needed) inside this window minimum.
        self.setMinimumSize(900, 600)
        self._status_running = False
        self._status_ocr_result = None
        self._preview_running = False
        self.cfg = config.load()
        # One shared ThemeController per window (also reused by every Web host):
        # pure native mode honours the saved ui.theme; web pages broadcast into
        # the same controller, so the native shell follows live switches too.
        self._theme_controller = theme_controller_for(self, owner=self)
        self._native_theme = _normalize_theme(self._theme_controller.current())
        self._native_titlebar: dict | None = None
        self._native_frame: dict | None = None
        self._titlebar: TitleBar | None = None
        self._sidebar_frame: QFrame | None = None
        self._status_role: str | None = None
        self._gather_role: str | None = None
        self._admin_role: str = "amber"
        self._combat_role: str | None = None
        self._gacha_last_view = None
        app = QApplication.instance()
        if app is not None:
            qt_theme.apply_app_palette(app, self._native_theme)
            # MainWindow owns its theme QSS (window-scoped restyle is much
            # faster than resetting QApplication's stylesheet).  Drop a legacy
            # app-wide stylesheet if an embedding script installed one.
            if app.styleSheet():
                app.setStyleSheet("")
        self.game: Game | None = None
        self.busy = False
        self._photo = None
        self._maxed = False
        self._last_run = "—"
        self._bg = QPixmap(os.path.join(ASSETS, "bg.png"))
        self._native_backdrop_style_on = False
        # Native picture backdrop: same six ui.background_* keys as the
        # optional HTML pages, loaded off-thread from the user's local file.
        self.native_backdrop = NativeBackdropService(self, parent=self)
        self._last_sched = ""
        self._plan_loading = False
        self._status_order: list[str] = []
        self._log_buf = deque(maxlen=3000)
        self._log_filter = "all"
        self._web_pages = {WEB_PAGES[k] for k in web_ui_pages() if k in WEB_PAGES}
        self._web_bridge = None
        self.web_host = None
        self._web_active = False
        self._web_available = True
        self._web_bindings = {}       # sidebar index -> live {bridge, host, ...}
        self.web_hosts = {}           # page key -> WebEngine host
        self.web_bridges = {}         # page key -> bridge (plain QObject, never MainWindow)
        self._overview_bridge = None
        self.overview_web_host = None
        self._web_daily_bridge = None
        self.daily_web_host = None
        self._gacha_web_bridge = None
        self._gacha_web_controller = None
        self.gacha_web_host = None
        self._web_settings_bridge = None
        self._settings_web_controller = None
        self.settings_web_host = None
        self._independent_bridge = None
        self._independent_adapter = None
        self.independent_host = None

        self.bridge = Bridge()
        self.bridge.log.connect(self.on_log)
        self.bridge.busy.connect(self.on_busy)
        self.bridge.frame.connect(self.on_frame)
        self.bridge.restore.connect(self.restore_window)
        self.bridge.gacha.connect(self.refresh_gacha)
        self.bridge.combat_mode.connect(self.on_combat_mode)
        self.bridge.stopped.connect(self.on_hotkey_stop)
        self.bridge.status.connect(self.on_status)
        self.bridge.progress.connect(self.on_progress)
        self.bridge.gather.connect(self.on_gather_result)
        self.bridge.close_app.connect(self._close_after_run)

        self._build()
        for _switch in self.findChildren(ThemeSwitch):
            _switch.saveFailed.connect(self._on_theme_save_failed)
        self._apply_native_theme(self._native_theme, initial=True)
        try:
            self._theme_controller.changed.connect(self._on_theme_controller_changed)
        except Exception:
            pass
        try:
            self.native_backdrop.changed.connect(self._on_native_backdrop_changed)
        except Exception:
            pass
        self._on_native_backdrop_changed()
        self._make_tray()
        localize_widget_tree(self)
        self._update_plan_summary()
        self._timers()
        self._start_hotkey()
        if os.environ.get("SP_GUI_TEST") != "1":
            self.tick_status()
        self.log(T("界面就绪 · F5 开始每日任务 · F6 干跑 · F8 停止任务"), "ok")
        if os.environ.get("SP_NO_HOTKEY") != "1" and os.environ.get("SP_GUI_TEST") != "1":
            try:
                from sc.shots_cleanup import auto_cleanup
                auto_cleanup(cfg=self.cfg, log=self._log_any)
            except Exception as e:  # noqa: BLE001
                self.log(f"截图自动清理失败：{e}", "warn")
        if 0 in self._web_pages:
            # Overview is the initial page: enter it through goto() so the
            # enabled local HTML page (not the native one) is what the user sees.
            self.goto(0)

    # ------------------------------------------------------------ hotkey/tray
    def _start_hotkey(self):
        if os.environ.get("SP_NO_HOTKEY") == "1":
            return
        try:
            from sc import hotkey, stop as _stop

            def cb():
                _stop.request("F8")
                self.bridge.stopped.emit("F8")

            hotkey.start_f8(
                cb,
                on_error=lambda e: self.bridge.log.emit(
                    f"全局 F8 注册失败（可能被其它程序占用，err={e}）；仍可用窗口内 F8/停止按钮",
                    "warn"))
        except Exception as e:  # noqa: BLE001
            self.log(f"F8 热键初始化失败：{e}", "warn")

    def _make_tray(self):
        self.tray = None
        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            pm = QPixmap(64, 64)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor(GOLD))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(0, 0, 64, 64, 14, 14)
            p.setPen(QColor("#17140d"))
            p.setFont(QFont("Microsoft YaHei UI", 16, QFont.Bold))
            p.drawText(pm.rect(), Qt.AlignCenter, "CSP")
            p.end()
            tray = QSystemTrayIcon(QIcon(pm), self)
            # Parent the tray menu to MainWindow so it inherits the same
            # window-scoped Day/Night stylesheet as every native page.
            menu = QMenu(self)
            menu.addAction("显示窗口").triggered.connect(self.restore_window)
            menu.addAction("立即每日").triggered.connect(self.do_daily)
            menu.addSeparator()
            menu.addAction("退出").triggered.connect(self.close)
            tray.setContextMenu(menu)
            tray.setToolTip("Convenient Silver Palace · CSP")
            tray.activated.connect(lambda reason: self.restore_window()
                                   if reason == QSystemTrayIcon.Trigger else None)
            tray.show()
            self.tray = tray
        except Exception:
            self.tray = None

    # ------------------------------------------------------------ native theme
    def _on_theme_controller_changed(self, theme: str) -> None:
        self._apply_native_theme(theme)

    def _on_theme_save_failed(self, _message: str) -> None:
        """Log a failed native theme save; the UI already shows the real state."""
        theme = self._theme_controller.current()
        word = T("日间") if theme == "light" else T("夜间")
        self.log(T("外观主题保存失败，当前仍为{theme}；请检查配置文件是否可写。", theme=word), "warn")

    def _style_role(self, widget, role: str | None, extra: str = "") -> None:
        if widget is None:
            return
        if role is None:
            widget.setStyleSheet(extra)
        else:
            widget.setStyleSheet("color:%s;%s" % (qt_theme.color(role, self._native_theme), extra))

    def _set_status_style(self, role: str | None) -> None:
        self._status_role = role
        self._style_role(getattr(self, "status", None), role)

    def _style_gacha_header(self) -> None:
        if not hasattr(self, "g_table"):
            return
        if self._native_theme == qt_theme.THEME_LIGHT:
            css = ("QHeaderView::section { background-color: #ECE6D8; color: #4D4433;"
                   " border: none; padding: 6px 8px; font-size: 12px; font-weight: 600; }")
        else:
            css = ("QHeaderView::section { background-color: #151a21; color: #AEB7C7;"
                   " border: none; padding: 6px 8px; font-size: 12px; font-weight: 600; }")
        self.g_table.horizontalHeader().setStyleSheet(css)

    def _reapply_dynamic_roles(self) -> None:
        self._style_role(getattr(self, "status", None), self._status_role)
        if hasattr(self, "lbl_admin"):
            self._style_role(self.lbl_admin, self._admin_role, "font-size:11px;")
        self._style_role(getattr(self, "lbl_gather_status", None), self._gather_role)
        self._style_role(getattr(self, "lbl_combat_mode", None), self._combat_role, "font-size:12px;")

    def _refresh_native_chrome(self) -> None:
        """Repaint the always-visible top TitleBar and left Sidebar after a theme swap.

        The page area is a child QWebEngineView (or the QStackedWidget) and gets
        its own theme update.  The custom top chrome and the native sidebar sit
        above/left of it in the same MainWindow, so they are repolished and
        invalidated explicitly instead of relying only on app-wide stylesheet
        propagation.  This does not touch geometry, child state or data.
        """
        widgets = [getattr(self, "_titlebar", None), getattr(self, "_sidebar_frame", None)]
        widgets.extend(getattr(self, "nav_btns", []))
        # Brand marks are custom-painted (source artwork + theme-aware ring),
        # so push the active theme to them alongside the QSS repolish.
        for mark in self.findChildren(BrandIcon):
            mark.set_theme(self._native_theme)
        for widget in widgets:
            if widget is None:
                continue
            try:
                style = widget.style()
                style.unpolish(widget)
                style.polish(widget)
                widget.update()
            except Exception:
                pass
        try:
            self.update()
        except Exception:
            pass

    def _ensure_native_snap_frame(self) -> dict | None:
        """Re-assert real Win32 caption/Snap/minimize-box style bits after Qt sync."""
        try:
            self._native_frame = win_native_frame.enable_native_snap_frame(self)
        except Exception as exc:  # noqa: BLE001 - best effort; never break the shell
            self._native_frame = {"applied": False, "error": type(exc).__name__}
        return self._native_frame

    def _reapply_titlebar(self) -> None:
        """Re-assert DWM attributes after Qt QPA's deferred style sync."""
        try:
            if not self.isVisible():
                return
            self._ensure_native_snap_frame()
            self._native_titlebar = qt_theme.apply_titlebar_theme(self, self._native_theme)
        except Exception:  # noqa: BLE001 - best effort; never break the Qt shell
            pass

    def _schedule_titlebar_reapply(self) -> None:
        for delay in qt_theme.TITLEBAR_REAPPLY_DELAYS_MS:
            QTimer.singleShot(int(delay), self._reapply_titlebar)

    def _apply_native_theme(self, theme: str, *, initial: bool = False) -> None:
        """Apply dark/light to the whole native Qt shell (idempotent)."""
        theme = _normalize_theme(theme)
        self._native_theme = theme
        app = QApplication.instance()
        if app is not None:
            qt_theme.apply_app_palette(app, theme)
        qt_theme.apply_window_theme(self, theme)
        self._native_backdrop_style_on = False
        for card in self.findChildren(StatCard):
            card.set_theme(theme)
        for panel in self.findChildren(StatusPanel):
            panel.apply_theme(theme)
        self._style_gacha_header()
        self._reapply_dynamic_roles()
        if hasattr(self, "console") and not self._web_active:
            self._render_logs()
        if not initial and getattr(self, "_gacha_ready", False):
            self.refresh_gacha(_retheme=True)
        self._refresh_native_chrome()
        self._sync_native_backdrop_style()
        try:
            self._native_titlebar = qt_theme.apply_titlebar_theme(self, theme)
        except Exception:  # noqa: BLE001 - DWM is best effort; custom title bar is QSS themed
            self._native_titlebar = None
        self._schedule_titlebar_reapply()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._ensure_native_snap_frame()
        try:
            self._native_titlebar = qt_theme.apply_titlebar_theme(self, self._native_theme)
        except Exception:  # noqa: BLE001
            pass
        self._schedule_titlebar_reapply()

    def closeEvent(self, event):  # noqa: N802 - Qt API
        svc = getattr(self, "native_backdrop", None)
        if svc is not None:
            try:
                svc.shutdown()
            except Exception:
                pass
        super().closeEvent(event)

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            # Native caption drag/Win+Arrow/Snap can maximize or restore without
            # going through toggle_max; keep the Qt button state in sync.
            self._maxed = bool(self.isMaximized())
            if sys.platform == "win32" and self.isVisible():
                QTimer.singleShot(0, self._ensure_native_snap_frame)

    # ------------------------------------------------------------ native frame
    def _native_hit_code(self, global_pos: QPoint) -> int:
        """Map a screen point to our native non-client hit code (0 = client).

        Edges/corners keep the existing invisible resize border.  The caption
        band of our custom TitleBar (only blank/decorative areas, never its
        buttons or theme switch) and the footer status text are real caption
        surface.  The custom maximize glyph is HTMAXBUTTON, which opts into
        Windows 11's Snap layouts hover without drawing native buttons.
        """
        pos = self.mapFromGlobal(global_pos)
        if not self.rect().contains(pos):
            return 0
        if not self.isMaximized() and not self.isFullScreen():
            code = resize_hit_code(self.width(), self.height(), pos.x(), pos.y())
            if code:
                return code
        tb = self._titlebar
        if tb is not None and tb.isVisible():
            if not self.isFullScreen():
                max_button = getattr(tb, "maximize_button", None)
                if (max_button is not None and max_button.isVisible()
                        and max_button.isEnabled()):
                    max_rect = QRect(max_button.mapTo(self, QPoint(0, 0)),
                                     max_button.size())
                    if max_rect.contains(pos):
                        return _HT_MAXBUTTON
            local = tb.mapFrom(self, pos)
            if tb.rect().contains(local) and tb.draggable_at(local):
                return _HT_CAPTION
        status = getattr(self, "status", None)
        if status is not None and status.isVisible():
            status_rect = QRect(status.mapTo(self, QPoint(0, 0)), status.size())
            if status_rect.contains(pos):
                return _HT_CAPTION
        return 0

    def _handle_max_button_nc(self, message: int) -> bool:
        """Forward non-client max-button mouse messages to the Qt button."""
        tb = self._titlebar
        button = getattr(tb, "maximize_button", None) if tb is not None else None
        if button is None or not button.isEnabled():
            return False
        if message in (win_native_frame.WM_NCLBUTTONDOWN,
                       win_native_frame.WM_NCLBUTTONDBLCLK):
            button.setDown(True)
            return True
        if message == win_native_frame.WM_NCLBUTTONUP:
            was_down = button.isDown()
            button.setDown(False)
            if was_down and self._native_hit_code(QCursor.pos()) == _HT_MAXBUTTON:
                button.click()
            return True
        return False

    def nativeEvent(self, eventType, message):  # noqa: N802 - Qt API
        """Real Windows caption hit-testing for the frameless Qt shell.

        Qt's FramelessWindowHint normally clears the caption/thick-frame bits,
        leaving mouse input as pure client events.  We add WS_THICKFRAME,
        WS_MAXIMIZEBOX and WS_MINIMIZEBOX after show (see win_native_frame) and
        classify points in WM_NCHITTEST: resize edges as before, draggable
        TitleBar/status regions as HTCAPTION, and the custom maximize glyph as
        HTMAXBUTTON.  Returning HTCAPTION lets USER32/DefWindowProc run the
        authentic caption drag loop, so Windows -- not Qt mouseMove -- decides
        to show its top Snap layouts bar, edge snapping, and maximize/restore
        gestures.  WS_MINIMIZEBOX does not add native chrome; it keeps Explorer's
        taskbar button contract so clicking the active app's button really
        delivers WM_SYSCOMMAND/SC_MINIMIZE instead of being ignored.
        """
        if sys.platform == "win32" and eventType in (b"windows_generic_MSG",
                                                     b"windows_dispatcher_MSG"):
            try:
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == win_native_frame.WM_NCHITTEST:
                    code = self._native_hit_code(QCursor.pos())
                    if code:
                        return True, code
                elif int(msg.wParam) == _HT_MAXBUTTON and msg.message in (
                        win_native_frame.WM_NCLBUTTONDOWN,
                        win_native_frame.WM_NCLBUTTONUP,
                        win_native_frame.WM_NCLBUTTONDBLCLK):
                    if self._handle_max_button_nc(int(msg.message)):
                        return True, 0
            except Exception:  # noqa: BLE001 - never break normal widget messages
                pass
        return super().nativeEvent(eventType, message)

    # ------------------------------------------------------------ native backdrop
    def _on_native_backdrop_changed(self):
        """Service signal (GUI thread): sync active window QSS and repaint."""
        self._sync_native_backdrop_style()
        self.update()

    def _sync_native_backdrop_style(self):
        """Use the themed translucent surface QSS only while a picture shows.

        Inactive/empty/invalid paths keep the untouched base theme stylesheet
        (and therefore every existing native-theme pixel/QSS regression).
        Opacity of the picture/scrim alone needs only a repaint; the stylesheet
        is changed only on activation/deactivation or panel_opacity changes.
        """
        svc = getattr(self, "native_backdrop", None)
        if svc is None:
            return
        theme = getattr(self, "_native_theme", qt_theme.THEME_DARK)
        if svc.is_active():
            panel = float(svc.visible_settings().get("panel_opacity", 0.9))
            wanted = qt_theme.qss_for_native_backdrop(theme, panel)
            if wanted != self.styleSheet():
                self.setStyleSheet(wanted)
            self._native_backdrop_style_on = True
        elif getattr(self, "_native_backdrop_style_on", False):
            base = qt_theme.qss_for(theme)
            if base != self.styleSheet():
                self.setStyleSheet(base)
            self._native_backdrop_style_on = False

    # ------------------------------------------------------------ paint
    def paintEvent(self, e):
        theme = getattr(self, "_native_theme", qt_theme.THEME_DARK)
        surface = qt_theme.WINDOW_SURFACE[theme]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 16, 16)
        p.setClipPath(path)
        svc = getattr(self, "native_backdrop", None)
        pic = svc.visible_image() if svc is not None else None
        if pic is not None and not pic.isNull():
            # User picture path: themed canvas -> picture (alpha = background
            # opacity) -> theme scrim (dark veil / light veil).  Child panels
            # then draw on top with the active window QSS surface alpha.
            settings = svc.visible_settings()
            tok = qt_theme.BACKDROP_THEME.get(theme, qt_theme.BACKDROP_THEME[qt_theme.THEME_DARK])
            p.fillPath(path, QColor(*tok["canvas"]))
            rect = target_rect(pic.width(), pic.height(), self.width(), self.height(),
                               fit=settings.get("background_fit", "cover"),
                               position=settings.get("background_position", "center"))
            if rect[2] > 0 and rect[3] > 0:
                p.save()
                try:
                    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                    try:
                        op = max(0.0, min(1.0, float(settings.get("background_opacity", 0.9))))
                    except (TypeError, ValueError):
                        op = 0.9
                    p.setOpacity(op)
                    p.drawImage(QRectF(*rect), pic)
                finally:
                    p.restore()
            try:
                sc = max(0.0, min(1.0, float(settings.get("scrim_opacity", 0.45))))
            except (TypeError, ValueError):
                sc = 0.45
            if sc > 0.0:
                p.fillPath(path, QColor(tok["scrim"][0], tok["scrim"][1], tok["scrim"][2],
                                        int(round(sc * 255))))
        else:
            # Untouched default Moonlit Salon / Daylight painting.
            if theme != qt_theme.THEME_LIGHT and not self._bg.isNull():
                scaled = self._bg.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                         Qt.SmoothTransformation)
                x = (self.width() - scaled.width()) // 2
                y = (self.height() - scaled.height()) // 2
                p.drawPixmap(x, y, scaled)
            g = QLinearGradient(0, 0, 0, self.height())
            g.setColorAt(0, QColor(*surface["top"]))
            g.setColorAt(1, QColor(*surface["bottom"]))
            p.fillPath(path, g)
        p.setPen(QColor(*surface["border"]))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 16, 16)

    # ------------------------------------------------------------ build
    def _build(self):
        root = QWidget(self)
        root.setObjectName("Root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(6)
        self._titlebar = TitleBar(self)
        outer.addWidget(self._titlebar)
        body = QHBoxLayout()
        body.setSpacing(12)
        outer.addLayout(body, 1)
        self._sidebar_frame = self._sidebar()
        body.addWidget(self._sidebar_frame, 0)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self._content_layout = body
        # Order MUST match NAV_ITEMS / sidebar indices.
        self.stack.addWidget(self._page_overview())     # 0
        self.stack.addWidget(self._page_daily())         # 1
        self.stack.addWidget(self._page_gacha())         # 2
        self.stack.addWidget(self._page_independent())   # 3
        self.stack.addWidget(self._page_log())           # 4
        self.stack.addWidget(self._page_settings())      # 5
        self.status = QLabel("就绪")
        self.status.setObjectName("Muted")
        self.status.setProperty("nativeBackdropFooter", "true")
        self.status.setContentsMargins(24, 2, 0, 0)
        self.status.setWordWrap(True)
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 2, 0)
        footer.setSpacing(4)
        footer.addWidget(self.status, 1)
        # A visible corner grip complements the invisible edge-drag borders,
        # so users can discover that the frameless window is resizable.
        self.size_grip = QSizeGrip(root)
        self.size_grip.setFixedSize(18, 18)
        self.size_grip.setToolTip(T("拖动此处或窗口边缘可调整大小"))
        self.size_grip.setAccessibleName(T("调整窗口大小"))
        footer.addWidget(self.size_grip, 0, Qt.AlignRight | Qt.AlignBottom)
        outer.addLayout(footer)
        self.setCentralWidget(root)

    NAV_ITEMS = [("概览", "◈"), ("每日任务", "◇"), ("抽卡记录", "✦"),
                 ("独立任务", "⛭"), ("日志", "☰"), ("设置", "⚙")]

    def _sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(196)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(10, 16, 10, 14)
        lay.setSpacing(4)
        self._sidebar_brand_icon = BrandIcon(44, side)
        self._sidebar_brand_icon.setProperty("brandRole", "sidebar")
        logo = QLabel("CSP")
        logo.setObjectName("SidebarLogo")
        sub = QLabel("CONVENIENT SILVER\nPALACE")
        sub.setObjectName("SidebarSub")
        lay.addWidget(self._sidebar_brand_icon, 0, Qt.AlignLeft)
        lay.addWidget(logo)
        lay.addWidget(sub)
        lay.addSpacing(18)
        self.nav_btns = []
        for i, (name, icon) in enumerate(self.NAV_ITEMS):
            b = QPushButton(f"  {icon}   {T(name)}")
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.goto(idx))
            lay.addWidget(b)
            self.nav_btns.append(b)
        self.nav_btns[0].setChecked(True)
        lay.addStretch(1)
        self.lbl_admin = QLabel("● 管理员：否")
        self._admin_role = "amber"
        self._style_role(self.lbl_admin, self._admin_role, "font-size:11px;")
        lay.addWidget(self.lbl_admin)
        self.btn_admin = QPushButton("以管理员重启")
        self.btn_admin.setObjectName("Ghost")
        self.btn_admin.clicked.connect(self.elevate)
        lay.addWidget(self.btn_admin)
        ver = QLabel("v1.5.1 · Python + Qt")
        ver.setObjectName("SidebarVer")
        lay.addWidget(ver)
        return side

    def goto(self, idx: int):
        idx = max(0, min(self.stack.count() - 1, int(idx)))
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self.nav_btns):
            b.setChecked(i == idx)
        want_web = idx in self._web_pages and self._ensure_web_page(idx)
        for other_idx, other_binding in self._web_bindings.items():
            if other_idx != idx:
                other_binding["host"].hide()
        if want_web:
            key = _WEB_KEY_BY_INDEX.get(idx)
            self._web_active = key == "logs"
            self.stack.hide()
            self._web_bindings[idx]["host"].show()
        else:
            was_active = self._web_active
            self._web_active = False
            self.stack.show()
            if was_active and idx == 4:
                self._render_logs()
        if idx == 2:
            self.refresh_gacha()

    def _ensure_web_page(self, idx: int) -> bool:
        """Lazily create the local WebEngine host for one enabled page."""
        if self._web_bindings.get(idx) is not None:
            return True
        key = _WEB_KEY_BY_INDEX.get(idx)
        if key is None or idx not in self._web_pages:
            return False
        if key == "logs" and not self._web_available:
            return False
        label = WEB_PAGE_TITLES.get(key, str(key))
        try:
            from gui.web_pages import build_web_page
            binding = build_web_page(key, self)
            host = binding["host"]
            if key == "gacha":
                host.loadFinished.connect(lambda ok, i=idx: self._on_web_page_load_state(i, ok))
            else:
                host.loadState.connect(lambda ok, i=idx: self._on_web_page_load_state(i, ok))
            self._content_layout.addWidget(host, 1)
            host.hide()
        except Exception as e:  # noqa: BLE001
            self._web_pages.discard(idx)
            if key == "logs":
                self._web_available = False
            self.log(f"本地 HTML {label}页不可用，已保留原生页面：{e}", "warn")
            if idx == 4:
                self._render_logs()
            return False
        # Register only after successful construction; a failed page leaves the
        # native widget in place and never occupies the content layout.
        self._web_bindings[idx] = binding
        self.web_hosts[key] = host
        self.web_bridges[key] = binding["bridge"]
        if key == "logs":
            self._web_bridge = binding["bridge"]
            self.web_host = host
        elif key == "overview":
            self._overview_bridge = binding["bridge"]
            self.overview_web_host = host
        elif key == "daily":
            self._web_daily_bridge = binding["bridge"]
            self.daily_web_host = host
        elif key == "gacha":
            self._gacha_web_bridge = binding["bridge"]
            self._gacha_web_controller = binding["controller"]
            self.gacha_web_host = host
        elif key == "settings":
            self._web_settings_bridge = binding["bridge"]
            self._settings_web_controller = binding["controller"]
            self.settings_web_host = host
        elif key == "independent":
            self._independent_bridge = binding["bridge"]
            self._independent_adapter = binding["adapter"]
            self.independent_host = host
        return True

    def _ensure_web_host(self) -> bool:
        """Backward-compatible alias for the logs slice."""
        return self._ensure_web_page(4)

    def _on_web_page_load_state(self, idx: int, ok: bool):
        if ok:
            return
        # Blank page is never acceptable: revert that page to native immediately.
        key = _WEB_KEY_BY_INDEX.get(idx)
        binding = self._web_bindings.pop(idx, None)
        if binding is None:
            return
        self._web_pages.discard(idx)
        host = binding["host"]
        try:
            host.hide()
        except Exception:
            pass
        bridge = binding.get("bridge")
        if key == "logs":
            # Legacy logs behaviour: keep the hidden host/bridge references for
            # diagnostics and fallback re-render; only the active binding is dropped.
            self._web_available = False
        else:
            stop = getattr(bridge, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    pass
        if key is not None:
            self.web_hosts.pop(key, None)
            self.web_bridges.pop(key, None)
        if idx == self.stack.currentIndex():
            if key == "logs":
                self._web_active = False
            self.stack.show()
            if key == "logs":
                self._render_logs()
        self.log(f"本地 HTML {WEB_PAGE_TITLES.get(key, str(key))}页加载失败，已回退原生页面", "warn")

    def _on_web_load_state(self, ok: bool):
        """Backward-compatible alias for the logs slice."""
        self._on_web_page_load_state(4, ok)

    def _card(self, title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        f = QFrame()
        f.setObjectName("Card")
        lay = QVBoxLayout(f)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        if title:
            t = QLabel(title)
            t.setObjectName("H2")
            t.setWordWrap(True)
            lay.addWidget(t)
        return f, lay

    def _scroll_page(self, inner: QWidget) -> QScrollArea:
        """Put a page in a transparent scroll area with both axes reachable.

        Pages normally reflow/wrap and only scroll vertically.  If a page
        still has a wider/taller minimum than the viewport (very narrow
        window, long English copy, dense table), the horizontal and vertical
        scrollbars appear as needed instead of silently clipping the right or
        bottom edge.  widgetResizable keeps content at its natural size
        rather than scaling the whole UI down.
        """
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        area.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }")
        area.setWidget(inner)
        return area

    # ------------------------------------------------------------ overview
    def _page_overview(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.c_win = StatCard("游戏窗口", "检测中…")
        self.c_screen = StatCard("当前画面", "—")
        self.c_admin = StatCard("权限", "—")
        self.c_run = StatCard("上次运行", "—")
        for c in (self.c_win, self.c_screen, self.c_admin, self.c_run):
            cards.addWidget(c, 1)
        v.addLayout(cards)

        body = QHBoxLayout()
        body.setSpacing(12)
        v.addLayout(body, 1)
        prev_card, pl = self._card("实时画面")
        self.preview = QLabel("等待画面…")
        self.preview.setObjectName("PreviewCanvas")
        self.preview.setAlignment(Qt.AlignCenter)
        # Was 560x300: wider than the card at the old 1080px window minimum,
        # so the canvas spilled over its card and overlapped the action
        # column.  It now shrinks with the card while still expanding into
        # spare room on large windows.
        self.preview.setMinimumSize(260, 150)
        self.preview.setStyleSheet("")
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        pl.addWidget(self.preview, 1)
        body.addWidget(prev_card, 3)

        right = QVBoxLayout()
        right.setSpacing(12)
        act_card, al = self._card("快捷操作")
        self.btn_launch = QPushButton("⏻  启动游戏（计划任务，免 UAC）")
        self.btn_launch.clicked.connect(self.do_launch_game)
        self.btn_daily_ov = QPushButton("▶  开始每日任务（按勾选）")
        self.btn_daily_ov.setObjectName("Primary")
        self.btn_daily_ov.clicked.connect(self.do_daily)
        self.btn_dry_ov = QPushButton("◇  干跑分析（不点击）")
        self.btn_dry_ov.clicked.connect(self.do_dry)
        self.btn_check = QPushButton("◈  环境自检")
        self.btn_check.clicked.connect(self.do_selftest)
        self.btn_stop = QPushButton("■  停止当前任务（F8）")
        self.btn_stop.setMinimumHeight(38)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda _=False: self.request_stop("停止按钮"))
        for b in (self.btn_launch, self.btn_daily_ov, self.btn_dry_ov,
                  self.btn_check, self.btn_stop):
            b.setMinimumHeight(38)
            al.addWidget(b)
        right.addWidget(act_card)

        cur_card, cl = self._card("当前任务进度")
        self.ov_cur_title = QLabel("空闲")
        self.ov_cur_title.setObjectName("Body")
        self.ov_cur_title.setWordWrap(True)
        self.ov_progress = QProgressBar()
        self.ov_progress.setRange(0, 1)
        self.ov_progress.setValue(0)
        self.ov_progress.setTextVisible(False)
        self.ov_cur_detail = QLabel("勾选「每日任务」后点「开始每日任务」。")
        self.ov_cur_detail.setObjectName("Muted")
        self.ov_cur_detail.setWordWrap(True)
        cl.addWidget(self.ov_cur_title)
        cl.addWidget(self.ov_progress)
        cl.addWidget(self.ov_cur_detail)
        right.addWidget(cur_card)

        stat_card, stl = self._card("任务状态（预期 / 实际）")
        self.status_overview = StatusPanel(compact=True)
        stl.addWidget(self.status_overview)
        right.addWidget(stat_card, 1)
        body.addLayout(right, 2)
        return self._scroll_page(w)

    # ------------------------------------------------------------ daily page
    def _page_daily(self) -> QWidget:
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)

        head_card, hl = self._card("每日任务流程")
        intro = QLabel(
            "勾选要执行的步骤；没有勾选的不会执行。顺序固定为：启动游戏 → 自动日常 → 送礼 → "
            "奖励领取 → 希尔伯特旅馆 → 结束。每项完成后核对预期与实际，不符或失败会标红。")
        intro.setObjectName("Body")
        intro.setWordWrap(True)
        hl.addWidget(intro)
        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.lbl_plan_summary = QLabel("")
        self.lbl_plan_summary.setObjectName("Body")
        self.lbl_plan_summary.setWordWrap(True)
        srow.addWidget(self.lbl_plan_summary, 1)
        self.btn_daily_all = QPushButton("全选")
        self.btn_daily_all.clicked.connect(lambda: self._set_all_daily(True))
        self.btn_daily_none = QPushButton("清空")
        self.btn_daily_none.clicked.connect(lambda: self._set_all_daily(False))
        srow.addWidget(self.btn_daily_all)
        srow.addWidget(self.btn_daily_none)
        hl.addLayout(srow)
        brow = QHBoxLayout()
        brow.setSpacing(8)
        self.btn_run = QPushButton("▶  开始每日任务")
        self.btn_run.setObjectName("Primary")
        self.btn_run.setMinimumHeight(40)
        self.btn_run.clicked.connect(self.do_daily)
        self.btn_dry = QPushButton("干跑分析（不操作）")
        self.btn_dry.setMinimumHeight(40)
        self.btn_dry.clicked.connect(self.do_dry)
        self.btn_stop_daily = QPushButton("■  停止")
        self.btn_stop_daily.setMinimumHeight(40)
        self.btn_stop_daily.clicked.connect(lambda _=False: self.request_stop("停止按钮"))
        self.btn_stop_daily.setEnabled(False)
        brow.addWidget(self.btn_run, 2)
        brow.addWidget(self.btn_dry, 1)
        brow.addWidget(self.btn_stop_daily, 1)
        hl.addLayout(brow)
        sch = QHBoxLayout()
        self.chk_sched = QCheckBox("每天定时执行")
        self.chk_sched.toggled.connect(self.on_sched)
        _daily_cfg = self.cfg.get("daily")
        _sched = _daily_cfg.get("schedule") if isinstance(_daily_cfg, dict) else None
        if not isinstance(_sched, dict):
            _sched = {}
        # Schedule is two visible dropdowns (hours 00–23, minutes 00–59);
        # invalid legacy text falls back to 08:00 instead of raising.
        self.time_edit = TimeSelect(_sched.get("time", "08:00"))
        self.time_hour_combo = self.time_edit.hour_combo
        self.time_minute_combo = self.time_edit.minute_combo
        self.time_edit.timeChanged.connect(lambda _=None: self.on_sched(self.chk_sched.isChecked()))
        self.chk_sched.setChecked(bool(_sched.get("enabled", False)))
        sch.addWidget(self.chk_sched)
        sch.addWidget(self.time_edit)
        sch.addStretch(1)
        hl.addLayout(sch)
        v.addWidget(head_card)

        status_card, sl = self._card("运行状态（预期 / 实际）")
        self.status_daily = StatusPanel()
        sl.addWidget(self.status_daily)
        h = QHBoxLayout()
        btn_clear = QPushButton("清空状态")
        btn_clear.clicked.connect(self._clear_status)
        h.addWidget(btn_clear)
        hint = QLabel("状态颜色：绿=完成，灰=跳过，黄=注意，红=与预期不符/失败。")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        h.addWidget(hint, 1)
        sl.addLayout(h)
        v.addWidget(status_card)

        # ① 启动游戏
        card, lay = self._card("① 启动游戏")
        self.ck_launch = QCheckBox("启动游戏")
        row = QHBoxLayout()
        row.addWidget(self.ck_launch)
        cap = QLabel("游戏已在世界时跳过启动；否则调用游戏启动/登录流程并等待进入世界。")
        cap.setObjectName("Muted")
        cap.setWordWrap(True)
        row.addWidget(cap, 1)
        lay.addLayout(row)
        v.addWidget(card)

        # ② 自动日常
        card, lay = self._card("② 自动日常")
        self.ck_auto = QCheckBox("自动日常（领取邮件 / 刷取体力 / 红藤秘弈 / 咖啡工坊）")
        lay.addWidget(self.ck_auto)
        self.ck_mail = QCheckBox("领取邮件")
        self.ck_mail.setToolTip("打开游戏邮箱并点击一次「领取全部」；只领取，不删除邮件")
        lay.addWidget(self.ck_mail)
        # 刷取体力（多副本精力计划：上方控件编辑当前条目，顺序=优先级）
        # This row has thirteen controls: it used to demand 1213px and was
        # clipped even at the default window width.  FlowLayout wraps whole
        # label/field pairs onto further lines without cutting their text.
        row = FlowLayout(hspacing=6, vspacing=6)
        self.ck_stamina = QCheckBox("刷取体力")
        row.addWidget(self.ck_stamina)
        row.addWidget(QLabel("分类"))
        self.tr_category = WheelSafeComboBox()
        self.tr_category.setMinimumContentsLength(7)
        try:
            from tasks.training import CATEGORIES
            for _cat in CATEGORIES:
                self.tr_category.addItem(T(_cat), _cat)
        except Exception:
            for _cat in ("日常筹备", "潜质探索", "行装整顿", "手法积累"):
                self.tr_category.addItem(T(_cat), _cat)
        row.addWidget(self.tr_category)
        row.addWidget(QLabel("副本"))
        self.tr_kind = WheelSafeComboBox()
        self.tr_kind.setMinimumContentsLength(12)
        row.addWidget(self.tr_kind)
        row.addWidget(QLabel("阶数"))
        self.tr_stage = WheelSafeComboBox()
        self.tr_stage.addItem(T("一阶（已实测）"), "一阶")
        self.tr_stage.addItem(T("自动阶位（最高已解锁）"), "auto")
        for _st in ("二阶", "三阶", "四阶", "五阶", "六阶"):
            self.tr_stage.addItem(T(_st) + T("（未实机验证）"), _st)
        self.tr_stage.setToolTip(T("阶数决定进入哪一个阶位；只有选「自动阶位（最高已解锁）」才会在运行时按画面解锁情况选择最高可用阶位。"))
        row.addWidget(self.tr_stage)
        row.addWidget(QLabel("次数"))
        self.tr_mode = WheelSafeComboBox()
        self.tr_mode.addItem(T("固定次数"), "fixed")
        self.tr_mode.addItem(T("按精力自动"), "auto")
        self.tr_mode.addItem(T("自动最高次数（60精力/轮，不改阶位）"), "auto60")
        self.tr_mode.setToolTip(T("仅决定次数，不改变「阶数」。固定次数：按「轮数」执行。按精力自动：用当前精力 ÷ 所选领奖档（30/60）计算轮数，「轮数」为上限（1–8）。自动最高次数（60精力/轮，不改阶位）：不看「轮数」，用当前精力 ÷ 60 取最高轮次，实际领奖仍按所选 30/60 档扣精力；都先扣除保留精力，余数保留"))
        row.addWidget(self.tr_mode)
        row.addWidget(QLabel("轮数"))
        self.tr_runs = NumericDropdown(1, 8, 1)   # complete 1–8 choices
        row.addWidget(self.tr_runs)
        row.addWidget(QLabel("领奖"))
        self.tr_reward = WheelSafeComboBox()
        self.tr_reward.addItem("单倍 · 扣 30 精力", 30)
        self.tr_reward.addItem("双倍 · 扣 60 精力", 60)
        row.addWidget(self.tr_reward)
        lay.addLayout(row)

        brow = FlowLayout(hspacing=6, vspacing=6)
        self.btn_tr_add = QPushButton("＋ 添加条目")
        self.btn_tr_add.clicked.connect(self._on_tr_add)
        self.btn_tr_remove = QPushButton("删除选中")
        self.btn_tr_remove.clicked.connect(self._on_tr_remove)
        self.btn_tr_up = QPushButton("上移")
        self.btn_tr_up.clicked.connect(lambda: self._on_tr_move(-1))
        self.btn_tr_down = QPushButton("下移")
        self.btn_tr_down.clicked.connect(lambda: self._on_tr_move(1))
        for _b in (self.btn_tr_add, self.btn_tr_remove, self.btn_tr_up, self.btn_tr_down):
            brow.addWidget(_b)
        brow.addWidget(QLabel("保留精力"))
        self.tr_reserve = NumericDropdown(0, 240, 0)   # complete 0–240 choices
        self.tr_reserve.setToolTip(T("不参与分配/守卫的精力；自动次数会先扣除它，固定条目也不能把它花掉"))
        brow.addWidget(self.tr_reserve)
        brow.addWidget(QLabel("精力不足时"))
        self.tr_on_short = WheelSafeComboBox()
        self.tr_on_short.addItem(T("停止整个计划"), "stop")
        self.tr_on_short.addItem(T("跳过该条目"), "skip")
        brow.addWidget(self.tr_on_short)
        brow.addWidget(QLabel("条目失败时"))
        self.tr_on_fail = WheelSafeComboBox()
        self.tr_on_fail.addItem(T("停止整个计划"), "stop")
        self.tr_on_fail.addItem(T("跳过该条目"), "skip")
        brow.addWidget(self.tr_on_fail)
        lay.addLayout(brow)

        # 恢复体力道具：默认关闭；开启才在固定次数目标缺精力时经地图确认使用稳定剂。
        rrow = FlowLayout(hspacing=6, vspacing=6)
        self.ck_stamina_recovery = QCheckBox(T("精力不足时自动使用稳定剂"))
        self.ck_stamina_recovery.setToolTip(T("默认关闭。开启后仅在固定次数目标缺精力时，经 M 地图补充弹窗确认消耗 1 个稳定剂（名义 +60 精力，上限 240）；目标优先：最后一枚可补齐显式固定目标，规划按封顶后的有效值 min(240, 当前精力+60×枚数) 估算，实际以确认到账为准。按精力自动/自动最高不会因道具增加轮次。有效入账按库存恰好-1与实测到账计算：普通/溢出实增60记60、封顶只记实际增量（如182→240记58），自然恢复不计道具信用。库存/读数/确认异常立即停止；背包只用于只读核对库存。"))
        rrow.addWidget(self.ck_stamina_recovery)
        rrow.addWidget(QLabel(T("每次任务最多使用")))
        self.sr_max_task = NumericDropdown(0, 10, 1)
        self.sr_max_task.setToolTip(T("一次自动任务（例如一次每日刷取体力）最多自动确认几个稳定剂；0 表示不自动使用。"))
        rrow.addWidget(self.sr_max_task)
        rrow.addWidget(QLabel(T("每日最多使用")))
        self.sr_max_day = NumericDropdown(0, 10, 1)
        self.sr_max_day.setToolTip(T("本地自然日内所有自动任务合计最多确认几个稳定剂；确认前即占用名额，未证实的尝试也计入，避免重复消耗。"))
        rrow.addWidget(self.sr_max_day)
        lay.addLayout(rrow)

        self.tr_table = WrappingTable(0, 7)
        self.tr_table.set_min_row_height(30)
        self.tr_table.setHorizontalHeaderLabels(
            [T("#"), T("分类"), T("副本"), T("阶数"), T("领奖"), T("次数"), T("预计消耗")])
        self.tr_table.verticalHeader().setVisible(False)
        self.tr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tr_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tr_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tr_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tr_table.setMinimumHeight(110)
        self.tr_table.setWordWrap(True)
        self.tr_table.itemSelectionChanged.connect(self._on_tr_row_selected)
        lay.addWidget(self.tr_table)

        self.tr_stage_mode_hint = QLabel(T("「阶数」决定进哪个阶位；「次数」只决定刷几轮。「自动阶位（最高已解锁）」才会按当前账号解锁情况选最高阶位；「自动最高次数（60精力/轮，不改阶位）」只计算轮数，不会把阶位改成最高。"))
        self.tr_stage_mode_hint.setObjectName("Muted")
        self.tr_stage_mode_hint.setWordWrap(True)
        lay.addWidget(self.tr_stage_mode_hint)

        self.tr_plan_summary = QLabel("")
        self.tr_plan_summary.setObjectName("Muted")
        self.tr_plan_summary.setWordWrap(True)
        lay.addWidget(self.tr_plan_summary)

        shint = QLabel("计划按表格顺序逐条执行（上移/下移或选中改参数）：固定次数先占预算，"
                       "自动次数只花满足固定条目后的剩余精力（扣除保留精力）；「自动最高次数（60精力/轮，不改阶位）」"
                       "只按每轮 60 精力预算计算最高轮次，忽略「轮数」，不改变所选阶位，实际领奖仍按所选 30/60 档扣费。"
                       "读不到精力时所有自动条目按 0 次处理，不再盲刷。每轮打完立刻领奖；"
                       "精力不足 / 条目失败按上面的规则停止或跳过，避免继续白耗。"
                       "领奖面板消耗 30（双倍 60）；战斗设置默认不调整。")
        shint.setObjectName("Muted")
        shint.setWordWrap(True)
        lay.addWidget(shint)
        self.tr_category.currentIndexChanged.connect(lambda _=0: self._fill_dungeons())
        # 红藤
        row = QHBoxLayout()
        row.setSpacing(6)
        self.ck_vine = QCheckBox("红藤秘弈")
        row.addWidget(self.ck_vine)
        row.addWidget(QLabel("角色"))
        self.cb_vine_role = WheelSafeComboBox()
        for _rn in VINE_ROLES:
            self.cb_vine_role.addItem(_rn, _rn)
        self.cb_vine_role.setToolTip("自动在大厅切换到所选角色，并按角色机制调整出牌与商店策略")
        row.addWidget(self.cb_vine_role)
        row.addWidget(QLabel("领奖次数"))
        self.sp_vine_claims = NumericDropdown(0, 10, 1, suffix=" 次")
        row.addWidget(self.sp_vine_claims)
        vhint = QLabel("自动打一局（约 10–15 分钟）；每次领奖消耗结算道具数×5 空闲行程。0=只玩不领。")
        vhint.setObjectName("Muted")
        vhint.setWordWrap(True)
        row.addWidget(vhint, 1)
        lay.addLayout(row)
        # 咖啡工坊：营业次数（实际要完成的日常营业局数）与全部营业合计的领奖预算分开。
        row = FlowLayout(hspacing=6, vspacing=6)
        self.ck_coffee = QCheckBox("咖啡工坊")
        row.addWidget(self.ck_coffee)
        row.addWidget(QLabel("营业次数"))
        self.sp_coffee_runs = NumericDropdown(0, 10, 1, suffix=" 次")
        self.sp_coffee_runs.setToolTip("本次要完成的日常营业局数（0–10）；1 次=1 局营业（多单/杯），不是 1 杯。0=不执行。")
        row.addWidget(self.sp_coffee_runs)
        row.addWidget(QLabel("领奖预算"))
        self.sp_coffee_claims = NumericDropdown(0, 10, 1, suffix=" 次")
        self.sp_coffee_claims.setToolTip("全部营业合计最多成功领奖几次（每局结算最多 1 次；0=只营业不领）。")
        row.addWidget(self.sp_coffee_claims)
        chint = QLabel("每次=一局日常营业（约 3–5 分钟，可完成 60+ 单/杯，不是单杯）。营业次数=实际要完成的营业局数；领奖预算=全部营业合计最多成功领奖次数（每局结算最多 1 次，实际上限不超过营业次数）；消耗按结算页显示。营业次数 0=不执行；预算 0=只营业不领；营业失败即停不重试。")
        chint.setObjectName("Muted")
        chint.setWordWrap(True)
        row.addWidget(chint)
        lay.addLayout(row)
        v.addWidget(card)

        # ③ 送礼
        card, lay = self._card("③ 送礼")
        row = QHBoxLayout()
        self.ck_gift = QCheckBox("送礼")
        row.addWidget(self.ck_gift)
        row.addWidget(QLabel("礼物"))
        self.cb_gift_mode = WheelSafeComboBox()
        self.cb_gift_mode.addItem("最低默契（默认 ≤400）", "lowest")
        self.cb_gift_mode.addItem("优先指定礼物（找不到→最低默契）", "prefer")
        self.cb_gift_mode.addItem("只送指定礼物（找不到→跳过不送）", "only")
        row.addWidget(self.cb_gift_mode)
        self.ed_gift_pref = QLineEdit()
        self.ed_gift_pref.setPlaceholderText("指定礼物名，如 永生花束（优先/只送模式生效）")
        row.addWidget(self.ed_gift_pref, 1)
        lay.addLayout(row)
        ghint = QLabel("今日待办有送礼任务时送 1 次；角色走「同谋」上次查看的档案。"
                       "默认自动选默契增量最低且 ≤400 的礼物；明确指定的礼物允许超过 400。"
                       "未完成任务/送礼次数用完会跳过，不会重复送。")
        ghint.setObjectName("Muted")
        ghint.setWordWrap(True)
        lay.addWidget(ghint)
        v.addWidget(card)

        # ④ 奖励领取
        card, lay = self._card("④ 奖励领取")
        row = FlowLayout(hspacing=8, vspacing=6)
        self.ck_reward = QCheckBox("奖励领取")
        row.addWidget(self.ck_reward)
        self.ck_estate = QCheckBox("地产收益（左上角「当前可领取」）")
        row.addWidget(self.ck_estate)
        self.ck_roaming = QCheckBox("城中漫游（F2 → 待办事项 → 城中漫游）")
        row.addWidget(self.ck_roaming)
        lay.addLayout(row)
        rhint = QLabel("地产：ESC → 地产 → 点左上角「当前可领取」，点后徽标消失才算领到。"
                       "城中漫游：按 F2 打开待办事项 → 城中漫游，领取已完成任务与 20/40/60/80/100 活跃档位礼包（只点领取，不点前往）。")
        rhint.setObjectName("Muted")
        rhint.setWordWrap(True)
        lay.addWidget(rhint)
        v.addWidget(card)

        # ⑤ 希尔伯特旅馆
        card, lay = self._card("⑤ 希尔伯特旅馆")
        row = FlowLayout(hspacing=6, vspacing=6)
        self.ck_hotel = QCheckBox("希尔伯特旅馆")
        row.addWidget(self.ck_hotel)
        row.addWidget(QLabel("层级"))
        self.ck_hotel_t1 = QCheckBox("摩登时代")
        self.ck_hotel_t2 = QCheckBox("窃语与秘辛")
        self.ck_hotel_t3 = QCheckBox("辉煌岁月")
        for cb in (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3):
            row.addWidget(cb)
        self.ck_hotel_all = QCheckBox("全选")
        row.addWidget(self.ck_hotel_all)
        lay.addLayout(row)
        row = FlowLayout(hspacing=6, vspacing=6)
        row.addWidget(QLabel("难度"))
        self.cb_hotel_diff = WheelSafeComboBox()
        self.cb_hotel_diff.addItem("自动（最高可用）", 0)
        for i in range(1, 5):
            self.cb_hotel_diff.addItem(("难度 I", "难度 II", "难度 III", "难度 IV")[i - 1], i)
        row.addWidget(self.cb_hotel_diff)
        row.addWidget(QLabel("每次房间数"))
        self.sp_hotel_rooms = NumericDropdown(1, 12, 1)   # complete 1–12 choices
        row.addWidget(self.sp_hotel_rooms)
        row.addWidget(QLabel("次数"))
        self.sp_hotel_runs = NumericDropdown(1, 5, 1)     # complete 1–5 choices
        row.addWidget(self.sp_hotel_runs)
        self.ck_hotel_cap = QCheckBox("周积分满 3000 即停")
        row.addWidget(self.ck_hotel_cap)
        self.ck_hotel_support = QCheckBox("协战自动奇袭（2/3/4）")
        self.ck_hotel_support.setToolTip(
            "旅馆简化战斗里，按 2/3/4 号位循环按协战奇袭键；小怪先聚怪，BOSS 先破韧再增伤。")
        row.addWidget(self.ck_hotel_support)
        lay.addLayout(row)
        hhint = QLabel("F2 → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → 大厅 → 选层级/难度 → 登记入住。"
                       "三个层级可分别勾选或全选：多选时按周功绩从高到低排序（摩登 II 优先），"
                       "每层固定打满 12 间，周积分到 3000 即停；单层仍按「每次房间数/次数」执行。"
                       "难度「自动」会选择最高已解锁且无需「自选启示」的档位，点到未解锁档位会自动回退；"
                       "手动选到需要自选奖励的 III/IV 档会停止并提示。"
                       "阵容默认按账号现有图鉴自动择优：主控 灰姑娘（厄什栗）/侦探等，"
                       "2/3/4 号位优先 馨西亚二世（聚怪）+ 考狄莱（破韧）+ 尔阁（增伤）；"
                       "已有进行中的进度会继续而不会终止。每间房战斗后按主控流派选催化剂/礼宾卡；"
                       "流程结束重新读取 F2 旅馆页核对周积分。")
        hhint.setObjectName("Muted")
        hhint.setWordWrap(True)
        lay.addWidget(hhint)
        v.addWidget(card)

        # ⑥ 结束
        card, lay = self._card("⑥ 结束")
        row = QHBoxLayout()
        self.ck_end = QCheckBox("结束")
        row.addWidget(self.ck_end)
        self.ck_close_game = QCheckBox("关闭游戏")
        row.addWidget(self.ck_close_game)
        self.ck_close_script = QCheckBox("关闭脚本（CSP）")
        row.addWidget(self.ck_close_script)
        row.addStretch(1)
        lay.addLayout(row)
        ehint = QLabel("流程全部结束后的收尾动作；可单独选、同时选或都不选。关闭游戏先于关闭脚本执行。")
        ehint.setObjectName("Muted")
        ehint.setWordWrap(True)
        lay.addWidget(ehint)
        v.addWidget(card)

        # connect signals
        for ck in (self.ck_launch, self.ck_auto, self.ck_mail, self.ck_stamina, self.ck_vine,
                   self.ck_coffee, self.ck_gift, self.ck_reward, self.ck_estate,
                   self.ck_roaming, self.ck_hotel, self.ck_end, self.ck_close_game,
                   self.ck_close_script, self.ck_hotel_cap, self.ck_hotel_support,
                   self.ck_stamina_recovery):
            ck.toggled.connect(self._on_daily_changed)
        for cb in (self.tr_kind, self.tr_stage, self.tr_reward, self.tr_mode,
                   self.tr_on_short, self.tr_on_fail, self.cb_gift_mode,
                   self.cb_hotel_diff, self.cb_vine_role):
            cb.currentIndexChanged.connect(self._on_daily_changed)
        for ck in (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3):
            ck.toggled.connect(self._on_hotel_tier_toggled)
        self.ck_hotel_all.toggled.connect(self._on_hotel_all_toggled)
        for sp in (self.tr_runs, self.tr_reserve, self.sp_vine_claims,
                   self.sp_coffee_runs, self.sp_coffee_claims,
                   self.sp_hotel_rooms, self.sp_hotel_runs,
                   self.sr_max_task, self.sr_max_day):
            sp.valueChanged.connect(self._on_daily_changed)
        self.ed_gift_pref.editingFinished.connect(self._on_daily_changed)
        self._load_daily_into_widgets()
        v.addStretch(1)
        return self._scroll_page(inner)

    def _fill_dungeons(self, *_):
        if not hasattr(self, "tr_kind"):
            return
        cat = self.tr_category.currentData() or self.tr_category.currentText()
        try:
            from tasks.training import DUNGEONS
            names = DUNGEONS.get(cat, ())
        except Exception:
            names = ()
        prev = self.tr_kind.currentData()
        self.tr_kind.blockSignals(True)
        self.tr_kind.clear()
        for name in names:
            # 快速移动是否解锁取决于账号进度（首次手动到入口后解锁），
            # 不能写死成固定副本；未解锁时由运行时 no_quickmove 提示并跳过。
            self.tr_kind.addItem(T(name), name)
        if prev:
            i = self.tr_kind.findData(prev)
            if i >= 0:
                self.tr_kind.setCurrentIndex(i)
        self.tr_kind.blockSignals(False)
        if not getattr(self, "_plan_loading", False) and hasattr(self, "_tr_entries"):
            self._on_daily_changed()

    def _tr_entry_from_controls(self) -> dict:
        return stamina_sp.normalize_entry({
            "enabled": True,
            "category": self.tr_category.currentData() or self.tr_category.currentText(),
            "kind": self.tr_kind.currentData() or "实战锻炼",
            "stage": self.tr_stage.currentData() or "一阶",
            "cost": int(self.tr_reward.currentData() or 30),
            "mode": self.tr_mode.currentData() or "fixed",
            "runs": int(self.tr_runs.value()),
        })

    def _tr_refresh_table(self):
        if not hasattr(self, "tr_table"):
            return
        entries = getattr(self, "_tr_entries", []) or []
        self.tr_table.blockSignals(True)
        try:
            self.tr_table.setRowCount(len(entries))
            for r, e in enumerate(entries):
                cat = str(e.get("category", ""))
                kind = str(e.get("kind", ""))
                stage = e.get("stage", "一阶")
                stage_txt = T("自动（最高已解锁）") if stage == "auto" else T(str(stage))
                cost = 60 if int(e.get("cost", 30) or 30) == 60 else 30
                cost_txt = T("双倍 60") if cost == 60 else T("单倍 30")
                runs = int(e.get("runs", 1) or 1)
                if e.get("mode") == "auto60":
                    mode_txt = T("自动最高次数(60/轮)")
                    spend = T("≤{n}", n=stamina_sp.AUTO60_MAX_RUNS * cost)
                elif e.get("mode") == "auto":
                    mode_txt = T("自动≤{n}", n=runs)
                    spend = T("≤{n}", n=runs * cost)
                else:
                    mode_txt = T("固定 {n}", n=runs)
                    spend = T("-{n}", n=runs * cost)
                if not e.get("enabled", True):
                    mode_txt = T("停用") + " · " + mode_txt
                vals = [str(r + 1), T(cat), T(kind), stage_txt, cost_txt,
                        mode_txt, spend]
                for c, v in enumerate(vals):
                    it = QTableWidgetItem(v)
                    if c in (0, 3, 4, 5, 6):
                        it.setTextAlignment(Qt.AlignCenter)
                    it.setToolTip(v)
                    self.tr_table.setItem(r, c, it)
            sel = max(0, min(getattr(self, "_tr_sel", 0), max(0, len(entries) - 1)))
            if entries:
                self.tr_table.selectRow(sel)
            self.tr_table.resizeColumnsToContents()
            self.tr_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
            self.tr_table.refit_rows()
        finally:
            self.tr_table.blockSignals(False)

    def _tr_load_entry(self, idx: int):
        entries = getattr(self, "_tr_entries", []) or []
        if not entries:
            return
        idx = max(0, min(int(idx), len(entries) - 1))
        self._tr_sel = idx
        e = entries[idx]
        prev_loading = getattr(self, "_plan_loading", False)
        self._plan_loading = True
        try:
            i = self.tr_category.findData(e.get("category", "日常筹备"))
            self.tr_category.setCurrentIndex(i if i >= 0 else 0)
            self._fill_dungeons()
            i = self.tr_kind.findData(e.get("kind", "实战锻炼"))
            self.tr_kind.setCurrentIndex(i if i >= 0 else 0)
            i = self.tr_stage.findData(e.get("stage", "一阶"))
            self.tr_stage.setCurrentIndex(i if i >= 0 else 0)
            self.tr_runs.setValue(coerce_bounded_int(e.get("runs", 1), 1, 1, 8))
            i = self.tr_reward.findData(int(e.get("cost", 30) or 30))
            self.tr_reward.setCurrentIndex(i if i >= 0 else 0)
            i = self.tr_mode.findData(e.get("mode", "fixed"))
            self.tr_mode.setCurrentIndex(i if i >= 0 else 0)
        finally:
            self._plan_loading = prev_loading
        self._sync_tr_mode_controls()
        self._update_stamina_plan_summary()

    def _sync_tr_mode_controls(self):
        """auto60 derives the highest run count itself; runs is not an input."""
        if not hasattr(self, "tr_runs") or not hasattr(self, "tr_mode"):
            return
        mode = self.tr_mode.currentData() or "fixed"
        if mode == "auto60":
            self.tr_runs.setEnabled(False)
            self.tr_runs.setToolTip(T("自动最高次数模式不使用「轮数」：按可用精力 ÷ 60 计算最高轮次；只决定次数，不改变阶位"))
        else:
            self.tr_runs.setEnabled(self.ck_auto.isChecked())
            self.tr_runs.setToolTip(T("固定次数为执行轮数；按精力自动时作为上限（1–8）"))

    def _on_tr_row_selected(self):
        if getattr(self, "_plan_loading", False):
            return
        try:
            rows = self.tr_table.selectionModel().selectedRows()
        except Exception:
            rows = []
        idx = rows[0].row() if rows else self.tr_table.currentRow()
        if idx is None or idx < 0 or idx == getattr(self, "_tr_sel", 0):
            return
        self._tr_load_entry(idx)

    def _on_tr_add(self):
        entries = getattr(self, "_tr_entries", [])
        if len(entries) >= 24:
            self.log(T("精力计划最多 24 个条目"), "warn")
            return
        cur = self._tr_entry_from_controls()
        entries.append(dict(cur))
        self._tr_sel = len(entries) - 1
        self._tr_refresh_table()
        self._tr_load_entry(self._tr_sel)
        self._on_daily_changed()

    def _on_tr_remove(self):
        entries = getattr(self, "_tr_entries", [])
        if len(entries) <= 1:
            self.log(T("精力计划至少保留一个条目"), "warn")
            return
        idx = max(0, min(getattr(self, "_tr_sel", 0), len(entries) - 1))
        entries.pop(idx)
        self._tr_sel = min(idx, len(entries) - 1)
        self._tr_refresh_table()
        self._tr_load_entry(self._tr_sel)
        self._on_daily_changed()

    def _on_tr_move(self, delta: int):
        entries = getattr(self, "_tr_entries", [])
        if len(entries) < 2:
            return
        i = max(0, min(getattr(self, "_tr_sel", 0), len(entries) - 1))
        j = i + int(delta)
        if j < 0 or j >= len(entries):
            return
        entries[i], entries[j] = entries[j], entries[i]
        self._tr_sel = j
        self._tr_refresh_table()
        self._tr_load_entry(self._tr_sel)
        self._on_daily_changed()

    def _update_stamina_plan_summary(self):
        if not hasattr(self, "tr_plan_summary"):
            return
        try:
            plan = stamina_sp.normalize_plan({
                "entries": list(getattr(self, "_tr_entries", []) or []),
                "reserve": int(self.tr_reserve.value()),
                "on_short": self.tr_on_short.currentData() or "stop",
                "on_fail": self.tr_on_fail.currentData() or "stop",
            })
            st = stamina_sp.stats(plan)
        except Exception:
            self.tr_plan_summary.setText("")
            return
        if not st["enabled"]:
            self.tr_plan_summary.setText(T("精力计划：没有启用的条目。"))
            return
        auto_total = st["auto"] + st.get("auto60", 0)
        txt = T("共 {n} 条：固定 {f} 条 / 自动 {a} 条；固定预计消耗 {c} 精力（自动条目运行时按当前精力计算）。",
                n=st["total"], f=st["fixed"], a=auto_total, c=st["fixed_cost"])
        if st.get("auto60"):
            txt += T(" 其中自动最高 {m} 条（次数模式，不改阶位）：按 60 精力/轮预算取最高轮次（忽略「轮数」），实际领奖仍按所选 30/60 档扣精力，余数保留。",
                     m=st["auto60"])
        if st["reserve"]:
            txt += T(" 保留 {r} 精力。", r=st["reserve"])
        if hasattr(self, "ck_stamina_recovery") and self.ck_stamina_recovery.isChecked():
            txt += " " + T("恢复道具开启：仅固定目标有缺口时自动使用稳定剂（每次任务≤{a}、每日≤{b}；目标优先，最后一枚可补齐显式固定目标，按封顶后的有效值规划，有效入账以实测到账为准；额度或容量不足/库存不足/读不到/确认异常即停）。",
                           a=int(self.sr_max_task.value()), b=int(self.sr_max_day.value()))
        self.tr_plan_summary.setText(txt)

    def _load_daily_into_widgets(self):
        self._plan_loading = True
        try:
            d = self.cfg.get("daily") or {}
            self.ck_launch.setChecked(bool(d.get("launch", True)))
            self.ck_auto.setChecked(bool(d.get("auto", True)))
            sub = d.get("auto_sub") or {}
            self.ck_mail.setChecked(bool(sub.get("mail", False)))
            self.ck_stamina.setChecked(bool(sub.get("stamina", True)))
            self.ck_vine.setChecked(bool(sub.get("vine", True)))
            self.ck_coffee.setChecked(bool(sub.get("coffee", True)))
            st = d.get("stamina") or {}
            self._tr_ensure_settings = bool(st.get("ensure_settings", False))
            plan = stamina_sp.plan_from_config(d)
            self._tr_entries = [dict(e) for e in plan["entries"]]
            self._tr_sel = 0
            self.tr_reserve.setValue(coerce_bounded_int(plan.get("reserve", 0), 0, 0, 240))
            i = self.tr_on_short.findData(plan.get("on_short", "stop"))
            self.tr_on_short.setCurrentIndex(i if i >= 0 else 0)
            i = self.tr_on_fail.findData(plan.get("on_fail", "stop"))
            self.tr_on_fail.setCurrentIndex(i if i >= 0 else 0)
            from tasks.stamina_recovery import normalize_config as _norm_rec
            rc = _norm_rec(d.get("stamina_recovery"))
            self.ck_stamina_recovery.setChecked(bool(rc["enabled"]))
            self.sr_max_task.setValue(int(rc["max_per_task"]))
            self.sr_max_day.setValue(int(rc["max_per_day"]))
            self._tr_refresh_table()
            self._tr_load_entry(0)
            vine_cfg = d.get("vine") if isinstance(d.get("vine"), dict) else {}
            coffee_cfg = d.get("coffee") if isinstance(d.get("coffee"), dict) else {}
            self.sp_vine_claims.setValue(coerce_bounded_int(vine_cfg.get("claims", 1), 1, 0, 10))
            i = self.cb_vine_role.findData(str(vine_cfg.get("role") or "红蔷薇"))
            self.cb_vine_role.setCurrentIndex(i if i >= 0 else 0)
            from tasks.runner import normalize_coffee_cfg
            cc = normalize_coffee_cfg({"coffee": coffee_cfg})
            self.sp_coffee_runs.setValue(int(cc["runs"]))
            self.sp_coffee_claims.setValue(int(cc["claims"]))
            self.ck_gift.setChecked(bool(d.get("gift", True)))
            gp = self.cfg.get("gift_pref") or d.get("gift_pref") or {}
            i = self.cb_gift_mode.findData(gp.get("mode", "lowest"))
            self.cb_gift_mode.setCurrentIndex(i if i >= 0 else 0)
            self.ed_gift_pref.setText(str(gp.get("preferred", "") or ""))
            self.ck_reward.setChecked(bool(d.get("reward", True)))
            rsub = d.get("reward_sub") or {}
            self.ck_estate.setChecked(bool(rsub.get("estate", True)))
            self.ck_roaming.setChecked(bool(rsub.get("roaming", True)))
            self.ck_hotel.setChecked(bool(d.get("hotel", True)))
            hc = d.get("hotel_cfg") if isinstance(d.get("hotel_cfg"), dict) else {}
            tiers = hc.get("tiers")
            if not tiers:
                tiers = [hc.get("tier", 1)]
            tiers = [int(t) for t in tiers if str(t).isdigit() and 1 <= int(t) <= 3] or [1]
            for cb, num in ((self.ck_hotel_t1, 1), (self.ck_hotel_t2, 2),
                            (self.ck_hotel_t3, 3)):
                cb.setChecked(num in tiers)
            self.ck_hotel_all.setChecked(all(
                cb.isChecked() for cb in (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3)))
            i = self.cb_hotel_diff.findData(max(0, min(4, int(hc.get("difficulty", 0) or 0))))
            self.cb_hotel_diff.setCurrentIndex(i if i >= 0 else 0)
            self.sp_hotel_rooms.setValue(coerce_bounded_int(
                12 if len(tiers) > 1 else hc.get("rooms", 1), 1, 1, 12))
            self.sp_hotel_runs.setValue(coerce_bounded_int(hc.get("runs", 1), 1, 1, 5))
            self.ck_hotel_cap.setChecked(bool(hc.get("cap_stop", True)))
            self.ck_hotel_support.setChecked(bool(hc.get("support_skills", True)))
            self.ck_end.setChecked(bool(d.get("end", True)))
            esub = d.get("end_sub") or {}
            self.ck_close_game.setChecked(bool(esub.get("close_game", False)))
            self.ck_close_script.setChecked(bool(esub.get("close_script", False)))
            sched = d.get("schedule")
            if isinstance(sched, dict) and hasattr(self, "chk_sched") and hasattr(self, "time_edit"):
                # Schedule widgets drive the existing tick_schedule timer; keep
                # them in sync with plans saved by the local HTML page (and with
                # reloads) without firing on_sched's disk write per widget.
                from PySide6.QtCore import QSignalBlocker
                blk_sched = QSignalBlocker(self.chk_sched)
                blk_time = QSignalBlocker(self.time_edit)
                try:
                    self.chk_sched.setChecked(bool(sched.get("enabled", False)))
                    # TimeSelect normalises legacy HH:mm (or falls back to 08:00).
                    self.time_edit.setTime(sched.get("time", "08:00"))
                finally:
                    del blk_time
                    del blk_sched
        finally:
            self._plan_loading = False
        self._sync_daily_enable()
        self._update_plan_summary()

    def _sync_daily_enable(self):
        auto = self.ck_auto.isChecked()
        for w in (self.ck_mail, self.ck_stamina, self.ck_vine, self.ck_coffee, self.tr_category,
                  self.tr_kind, self.tr_stage, self.tr_runs, self.tr_reward,
                  self.tr_mode, self.tr_table, self.btn_tr_add, self.btn_tr_remove,
                  self.btn_tr_up, self.btn_tr_down, self.tr_reserve,
                  self.tr_on_short, self.tr_on_fail, self.sp_vine_claims,
                  self.cb_vine_role, self.sp_coffee_runs, self.sp_coffee_claims):
            w.setEnabled(auto)
        rec_on = auto and self.ck_stamina.isChecked()
        for w in (self.ck_stamina_recovery, self.sr_max_task, self.sr_max_day):
            w.setEnabled(rec_on)
        for w in (self.cb_gift_mode, self.ed_gift_pref):
            w.setEnabled(self.ck_gift.isChecked())
        for w in (self.ck_estate, self.ck_roaming):
            w.setEnabled(self.ck_reward.isChecked())
        hotel_on = self.ck_hotel.isChecked()
        multi = sum(cb.isChecked() for cb in
                    (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3)) > 1
        for w in (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3,
                  self.ck_hotel_all, self.cb_hotel_diff, self.sp_hotel_runs,
                  self.ck_hotel_cap, self.ck_hotel_support):
            w.setEnabled(hotel_on)
        if hotel_on and multi:
            self.sp_hotel_rooms.setValue(12)
        self.sp_hotel_rooms.setEnabled(hotel_on and not multi)
        self._sync_tr_mode_controls()
        for w in (self.ck_close_game, self.ck_close_script):
            w.setEnabled(self.ck_end.isChecked())

    def _hotel_tiers(self) -> list[int]:
        out = [num for cb, num in ((self.ck_hotel_t1, 1), (self.ck_hotel_t2, 2),
                                   (self.ck_hotel_t3, 3)) if cb.isChecked()]
        return out or [1]

    def _on_hotel_tier_toggled(self, *_):
        if getattr(self, "_plan_loading", False):
            return
        if not any(cb.isChecked() for cb in
                   (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3)):
            self.ck_hotel_t1.blockSignals(True)
            self.ck_hotel_t1.setChecked(True)
            self.ck_hotel_t1.blockSignals(False)
        all_on = all(cb.isChecked() for cb in
                     (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3))
        self.ck_hotel_all.blockSignals(True)
        self.ck_hotel_all.setChecked(all_on)
        self.ck_hotel_all.blockSignals(False)
        self._on_daily_changed()

    def _on_hotel_all_toggled(self, checked):
        if getattr(self, "_plan_loading", False):
            return
        for cb in (self.ck_hotel_t1, self.ck_hotel_t2, self.ck_hotel_t3):
            cb.blockSignals(True)
            cb.setChecked(bool(checked))
            cb.blockSignals(False)
        if not checked:
            self.ck_hotel_t1.blockSignals(True)
            self.ck_hotel_t1.setChecked(True)
            self.ck_hotel_t1.blockSignals(False)
        self._on_daily_changed()

    def _collect_daily_plan(self) -> dict:
        kind = self.tr_kind.currentData() or "实战锻炼"
        gp = {"mode": self.cb_gift_mode.currentData() or "lowest",
              "preferred": self.ed_gift_pref.text().strip()}
        plan_stamina = stamina_sp.normalize_plan({
            "entries": copy.deepcopy(getattr(self, "_tr_entries", []) or []),
            "reserve": int(self.tr_reserve.value()) if hasattr(self, "tr_reserve") else 0,
            "on_short": (self.tr_on_short.currentData()
                         if hasattr(self, "tr_on_short") else "stop"),
            "on_fail": (self.tr_on_fail.currentData()
                        if hasattr(self, "tr_on_fail") else "stop"),
        })
        legacy_stamina = stamina_sp.legacy_mirror(
            plan_stamina,
            ensure_settings=bool((self.cfg.get("daily", {}).get("stamina") or {})
                                 .get("ensure_settings", False)))
        return {
            "launch": self.ck_launch.isChecked(),
            "auto": self.ck_auto.isChecked(),
            "auto_sub": {"mail": self.ck_mail.isChecked(),
                         "stamina": self.ck_stamina.isChecked(),
                         "vine": self.ck_vine.isChecked(),
                         "coffee": self.ck_coffee.isChecked()},
            "gift": self.ck_gift.isChecked(),
            "gift_pref": gp,
            "reward": self.ck_reward.isChecked(),
            "reward_sub": {"estate": self.ck_estate.isChecked(),
                           "roaming": self.ck_roaming.isChecked()},
            "hotel": self.ck_hotel.isChecked(),
            "end": self.ck_end.isChecked(),
            "end_sub": {"close_game": self.ck_close_game.isChecked(),
                        "close_script": self.ck_close_script.isChecked()},
            "stamina": legacy_stamina,
            "stamina_plan": plan_stamina,
            "stamina_recovery": {"enabled": bool(self.ck_stamina_recovery.isChecked()),
                                 "max_per_task": int(self.sr_max_task.value()),
                                 "max_per_day": int(self.sr_max_day.value())},
            "vine": {"claims": int(self.sp_vine_claims.value()),
                     "role": self.cb_vine_role.currentData() or "红蔷薇"},
            "coffee": {"runs": int(self.sp_coffee_runs.value()),
                       "claims": int(self.sp_coffee_claims.value())},
            "hotel_cfg": {"tier": int(self._hotel_tiers()[0]),
                          "tiers": self._hotel_tiers(),
                          "difficulty": int(self.cb_hotel_diff.currentData() or 0),
                          "rooms": int(self.sp_hotel_rooms.value()),
                          "runs": int(self.sp_hotel_runs.value()),
                          "cap_stop": bool(self.ck_hotel_cap.isChecked()),
                          "support_skills": bool(self.ck_hotel_support.isChecked())},
            "schedule": {"enabled": self.chk_sched.isChecked(),
                         "time": self.time_edit.time().toString("HH:mm")},
        }

    def _save_daily_plan(self):
        plan = self._collect_daily_plan()
        self.cfg["daily"] = plan
        self.cfg["gift_pref"] = dict(plan["gift_pref"])
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(T("保存失败：") + str(e), "warn")
        return plan

    def _on_daily_changed(self, *_):
        if self._plan_loading:
            return
        entries = getattr(self, "_tr_entries", None)
        if entries and hasattr(self, "tr_table"):
            idx = getattr(self, "_tr_sel", 0)
            if 0 <= idx < len(entries):
                entries[idx] = self._tr_entry_from_controls()
                self._tr_refresh_table()
        self._save_daily_plan()
        self._sync_daily_enable()
        self._update_plan_summary()

    def _set_all_daily(self, on: bool):
        self._plan_loading = True
        try:
            for ck in (self.ck_launch, self.ck_auto, self.ck_mail, self.ck_stamina, self.ck_vine,
                       self.ck_coffee, self.ck_gift, self.ck_reward, self.ck_estate,
                       self.ck_roaming, self.ck_hotel, self.ck_end, self.ck_close_game,
                       self.ck_close_script):
                ck.setChecked(bool(on))
            if on:
                # 「结束」项的关闭游戏/脚本默认关闭，避免全选后意外退出
                pass
        finally:
            self._plan_loading = False
        self._save_daily_plan()
        self._sync_daily_enable()
        self._update_plan_summary()

    def _update_plan_summary(self):
        self._update_stamina_plan_summary()
        if not hasattr(self, "lbl_plan_summary"):
            return
        try:
            from tasks.runner import enabled_items, ITEM_TITLES
            ids = enabled_items(self._collect_daily_plan())
        except Exception:
            ids = []
        if not ids:
            self.lbl_plan_summary.setText(T("尚未启用任何步骤。勾选后点「开始每日任务」。"))
            return
        names = " → ".join(T(ITEM_TITLES.get(i, i)) for i in ids)
        self.lbl_plan_summary.setText(T("将执行 {n} 项：", n=len(ids)) + names)

    def _clear_status(self):
        for pnl in (getattr(self, "status_daily", None), getattr(self, "status_overview", None)):
            if pnl is not None:
                pnl.set_plan([])
        self._status_order = []
        if hasattr(self, "ov_progress"):
            self.ov_progress.setRange(0, 1)
            self.ov_progress.setValue(0)
        if hasattr(self, "ov_cur_title"):
            self.ov_cur_title.setText(T("空闲"))
            self.ov_cur_detail.setText("")
        if not self.busy:
            self.status.setText(T("就绪"))
            self._set_status_style(None)

    # ------------------------------------------------------------ gacha page
    def _page_gacha(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(8)
        head_row = FlowLayout(hspacing=8, vspacing=6)
        title = QLabel(T("抽卡记录 · 破幕"))
        title.setObjectName("H1")
        head_row.addWidget(title)
        self.btn_g_refresh = QPushButton("⟳  刷新记录（游戏内读取）")
        self.btn_g_refresh.setObjectName("Primary")
        self.btn_g_refresh.clicked.connect(self.do_gacha)
        head_row.addWidget(self.btn_g_refresh)
        self.btn_g_json = QPushButton("导出 JSON")
        self.btn_g_json.clicked.connect(self.export_gacha_json)
        head_row.addWidget(self.btn_g_json)
        self.btn_g_csv = QPushButton("导出 CSV")
        self.btn_g_csv.clicked.connect(self.export_gacha_csv)
        head_row.addWidget(self.btn_g_csv)
        self.btn_g_import = QPushButton("导入 JSON")
        self.btn_g_import.clicked.connect(self.import_gacha_json)
        head_row.addWidget(self.btn_g_import)
        v.addLayout(head_row)
        sub = QLabel(T("抽卡记录仅保存在本机 data/gacha_history.json；布局参考 Starward（统计卡片 / 按卡池分区的出金记录 / 高星记录 / 明细表）。"))
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        v.addWidget(sub)
        self.g_new = QLabel(T("本次新增：刷新后按本地旧存档差异判断单抽/十连（记录页约 1 小时延迟，不判断是否首次获得）。"))
        self.g_new.setObjectName("Muted")
        self.g_new.setWordWrap(True)
        v.addWidget(self.g_new)
        self._gacha_last_result = None

        # Pool buttons + time filter + update info: wraps as whole pills.
        tabs = FlowLayout(hspacing=6, vspacing=6)
        self.g_pool_btns: dict[str, QPushButton] = {}
        self.g_pool = "all"
        for _p in ("all",) + GACHA_POOLS:
            label = T("全部卡池") if _p == "all" else T(_p)
            b = QPushButton(label)
            b.setObjectName("PoolTab")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, p=_p: self._set_gacha_pool(p))
            tabs.addWidget(b)
            self.g_pool_btns[_p] = b
        self.g_pool_btns["all"].setChecked(True)
        tabs.addWidget(QLabel(T("时间")))
        self.g_range = WheelSafeComboBox()
        self.g_range.addItem(T("近 180 天"), "180")
        self.g_range.addItem(T("至今"), "all")
        self.g_range.setCurrentIndex(self.g_range.findData("180"))
        tabs.addWidget(self.g_range)
        self.g_lbl_info = QLabel("")
        self.g_lbl_info.setObjectName("Muted")
        tabs.addWidget(self.g_lbl_info)
        self.g_range.currentIndexChanged.connect(lambda _i=0: self.refresh_gacha())
        v.addLayout(tabs)

        cards = QHBoxLayout()
        cards.setSpacing(8)
        self.g_total = StatCard("总抽数", "—")
        self.g_five = StatCard("五星（金）", "—", accent="gold_bright")
        self.g_four = StatCard("四星（紫）", "—", accent="purple")
        self.g_avg = StatCard("平均出金", "—")
        self.g_pity = StatCard("当前垫抽", "—")
        self.g_chars = StatCard("角色数量", "—", accent="gold")
        for c in (self.g_total, self.g_five, self.g_four, self.g_avg, self.g_pity, self.g_chars):
            cards.addWidget(c, 1)
        v.addLayout(cards)

        mid = QHBoxLayout()
        mid.setSpacing(8)
        chart_card, cl = self._card(T("出金记录（每根条 = 距上次五星的抽数）"))
        self.g_gold_sections = QVBoxLayout()
        self.g_gold_sections.setSpacing(10)
        cl.addLayout(self.g_gold_sections)
        cl.addStretch(1)
        mid.addWidget(chart_card, 3)
        side_card, sl = self._card(T("高星记录（5★ / 4★）"))
        self.g_high_hint = QLabel(T("按卡池分区；全部卡池时每池显示最近 1 次 5★ 与 2 次 4★，全部高星见下表。"))
        self.g_high_hint.setObjectName("Muted")
        self.g_high_hint.setWordWrap(True)
        sl.addWidget(self.g_high_hint)
        self.g_high_box = QVBoxLayout()
        self.g_high_box.setSpacing(6)
        sl.addLayout(self.g_high_box)
        sl.addStretch(1)
        mid.addWidget(side_card, 2)
        v.addLayout(mid)

        tbl_card, tl = self._card()
        self.g_table_title = QLabel(T("全部记录（按卡池分区）"))
        self.g_table_title.setObjectName("H2")
        tl.addWidget(self.g_table_title)
        self.g_table = self._table(["时间", "名称", "卡池", "稀有度", "距上次五星"], stretch_col=1)
        self.g_table.setIconSize(QSize(30, 30))
        self.g_table.verticalHeader().setDefaultSectionSize(36)
        self._style_gacha_header()
        self.g_table.setFixedHeight(330)
        self.g_table.setWordWrap(True)
        self.g_table.set_min_row_height(36)
        tl.addWidget(self.g_table)
        foot = QLabel(T("时间范围可选「近 180 天」或「至今」；「至今」显示本地存档中的全部历史记录，不设时间下限。星级按游戏内名字颜色推断（金 5★ / 紫 4★ / 蓝 3★ / 普通）；「垫 N」= 该卡池内距上一次五星已抽 N 发，按各池完整历史计算，不受时间筛选影响。来源：游戏内「破幕记录」OCR，约 1 小时延迟。四/五星图标部分沿用原有来源（官方性未核实），动机图另取自第三方社区 wiki nod.wiki（非官方；来源见 data/gacha_icons.json）；仅本地展示，权利归原权利人（游戏美术版权归 Elementa/乐元素 所有），未取得再分发授权。"))
        foot.setObjectName("Muted")
        foot.setWordWrap(True)
        tl.addWidget(foot)
        v.addWidget(tbl_card)
        v.addStretch(1)
        self._gacha_ready = True
        self.refresh_gacha()
        return self._scroll_page(w)

    def _set_gacha_pool(self, pool: str):
        if pool not in self.g_pool_btns:
            return
        self.g_pool = pool
        for key, btn in self.g_pool_btns.items():
            btn.setChecked(key == pool)
        self.refresh_gacha()

    def _table(self, headers, stretch_col: int = -1) -> QTableWidget:
        t = WrappingTable(0, len(headers))
        t.set_min_row_height(30)
        t.setHorizontalHeaderLabels([T(h) for h in headers])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setFocusPolicy(Qt.NoFocus)
        t.setShowGrid(False)
        t.setWordWrap(True)
        t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        hh = t.horizontalHeader()
        for i in range(len(headers)):
            hh.setSectionResizeMode(i, QHeaderView.Stretch if i == stretch_col
                                    else QHeaderView.ResizeToContents)
        hh.setHighlightSections(False)
        return t

    def _gacha_records(self):
        """按当前卡池页签 + 时间范围取记录；since 始终按完整历史、分卡池计算。

        返回 (hist, recs, days)：days 为 None 表示「至今」（不设时间下限，返回全部历史），
        否则为近 N 天。时间筛选只截取展示/统计用的 recs，不修改存档，也不影响各池垫抽。
        """
        from datetime import datetime, timedelta
        from tasks import gacha
        hist = gacha.load_history()
        recs = gacha.enrich(hist.get("records", []))
        pool = self.g_pool or "all"
        rng = str(self.g_range.currentData() or "180")
        days = None if rng == "all" else int(rng)
        if days is not None:
            cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
            recs = [r for r in recs if (r.get("time") or "") >= cutoff]
        if pool != "all":
            recs = [r for r in recs if r.get("banner") == pool]
        return hist, recs, days

    @staticmethod
    def _gacha_pool_pity(rows):
        """单卡池当前垫抽：必须传入该池的完整历史，不能传时间筛选后的记录。

        返回该池距最后一次五星之后已抽的记录数；从未出金则为该池全部记录数，
        最新一条为五星则为 0。
        """
        asc = sorted((r for r in rows if r.get("time")),
                     key=lambda r: (r.get("time", ""), r.get("n", 0)))
        last = -1
        for i, r in enumerate(asc):
            if r.get("color") == "gold":
                last = i
        return len(asc) if last < 0 else len(asc) - 1 - last

    def _clear_gacha_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            wg = item.widget()
            if wg is not None:
                wg.setParent(None)
                wg.deleteLater()
            else:
                sub = item.layout()
                if sub is not None:
                    self._clear_gacha_layout(sub)

    def _gacha_group_head(self, pool, summary):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 2, 0, 0)
        h.setSpacing(8)
        name = QLabel(T(pool))
        name.setStyleSheet(f"color:{qt_theme.color('gold', self._native_theme)}; font-size:13px; font-weight:600;")
        name.setWordWrap(True)
        info = QLabel(summary)
        info.setObjectName("Muted")
        info.setStyleSheet("font-size:11px;")
        info.setWordWrap(True)
        h.addWidget(name)
        h.addStretch(1)
        h.addWidget(info)
        return w

    def _gacha_pm(self, name, w, h):
        try:
            from tasks import gacha
            p = gacha.icon_path(name)
            if not p:
                return None
            pm = QPixmap(p)
            if pm.isNull():
                return None
            pm = pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = max(0, (pm.width() - w) // 2)
            y = 0 if os.path.basename(p).startswith("char_") else max(0, (pm.height() - h) // 2)
            return pm.copy(x, y, w, h)
        except Exception:
            return None

    def _gacha_icon_badge(self, name, size, color, fallback):
        theme = self._native_theme
        color = qt_theme.color(color, theme)
        lab = QLabel()
        lab.setFixedSize(size, size)
        lab.setAlignment(Qt.AlignCenter)
        pm = self._gacha_pm(name, size, size)
        if pm is not None:
            lab.setPixmap(pm)
            bg = "#111" if theme != "light" else "#F2EEE4"
            lab.setStyleSheet(f"border: 1px solid {color}; border-radius: 6px; background: {bg};")
        else:
            lab.setText(fallback)
            bg = "rgba(255,255,255,0.04)" if theme != "light" else "rgba(0,0,0,0.04)"
            lab.setStyleSheet(
                f"border: 1px solid {color}; border-radius: 6px; color: {color}; "
                f"font-weight: 700; font-size: 11px; background: {bg};")
        return lab

    def _gacha_rare_row(self, r, size, color, stars):
        theme = self._native_theme
        color = qt_theme.color(color, theme)
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 2, 2, 2)
        row.setSpacing(8)
        name = r.get("name", "")
        row.addWidget(self._gacha_icon_badge(name, size, color, stars[:2]))
        since = r.get("since", "")
        color_since = qt_theme.color("gold_bright" if r.get("color") == "gold" else "purple", theme)
        muted = qt_theme.color("muted", theme)
        lab = QLabel(
            f"<span style='color:{color};font-weight:600'>{name}</span>"
            f"&nbsp;<span style='color:{color_since}'>{stars}</span>"
            f"&nbsp;&nbsp;<span style='color:{color_since}'>{since} {T('抽')}</span><br>"
            f"<span style='color:{muted};font-size:11px'>{r.get('time', '')} · {T(r.get('banner', ''))}</span>")
        lab.setTextFormat(Qt.RichText)
        lab.setWordWrap(True)
        row.addWidget(lab, 1)
        return w

    def _gacha_table_row(self, row, r, colors, gacha):
        color = r.get("color") or ""
        rarity = T(gacha.RARITY_LABEL.get(color, "普通"))
        since = (T("抽 {n}", n=r.get("since", "")) if color == "gold"
                 else T("垫 {n}", n=r.get("since", "")))
        vals = [r.get("time", ""), r.get("name", ""), T(r.get("banner", "")), rarity, since]
        pm = self._gacha_pm(r.get("name", ""), 30, 30)
        for c, val in enumerate(vals):
            it = QTableWidgetItem(str(val))
            it.setToolTip(str(val))
            if color and c in (1, 3):
                it.setForeground(QColor(colors.get(color, qt_theme.color("text", self._native_theme))))
            elif color == "gold":
                it.setForeground(QColor(qt_theme.color("gold_bright", self._native_theme)))
            if c == 1 and pm is not None:
                it.setIcon(QIcon(pm))
            self.g_table.setItem(row, c, it)

    def refresh_gacha(self, _retheme: bool = False):
        if not getattr(self, "_gacha_ready", False):
            return
        theme = self._native_theme
        try:
            from tasks import gacha
            if _retheme and self._gacha_last_view is not None:
                # Theme flip only: re-colour the view already on screen without
                # touching the archive again.
                hist, recs, days = self._gacha_last_view
            else:
                hist, recs, days = self._gacha_records()
                self._gacha_last_view = (hist, recs, days)
        except Exception as e:  # noqa: BLE001
            self.log(f"读取抽卡记录失败：{e}", "err")
            return
        pool = self.g_pool or "all"
        save_records = hist.get("records", [])
        save_count = len(save_records)
        all_time = days is None
        # 当前垫抽始终按该池完整历史算，不随时间窗截断（统计卡与出金段头共用）。
        full_pity = {
            b: self._gacha_pool_pity([r for r in save_records if r.get("banner") == b])
            for b in GACHA_POOLS
        }
        by_pool = {b: [r for r in recs if r.get("banner") == b] for b in GACHA_POOLS}
        active = ([b for b in GACHA_POOLS if by_pool[b]] if pool == "all"
                  else ([pool] if by_pool.get(pool) else []))
        total = len(recs)
        self._gacha_visible_rows = total
        self._gacha_visible_sections = active
        self.g_table_title.setText(
            T("全部记录（按卡池分区）") if pool == "all"
            else T("「{pool}」记录", pool=T(pool)))
        gold = [r for r in recs if r.get("color") == "gold"]
        purple = [r for r in recs if r.get("color") == "purple"]
        chars = [r for r in recs if r.get("type") == "角色"]
        self.g_total.set(
            str(total),
            T("存档共 {n} 条 · 至今（全部历史）", n=save_count) if all_time
            else T("存档共 {n} 条 · 近 {d} 天", n=save_count, d=days))
        self.g_five.set(str(len(gold)), T("按名字颜色推断"))
        self.g_four.set(str(len(purple)), T("按名字颜色推断"))
        if gold:
            self.g_avg.set(f"{total / len(gold):.1f}", T("抽 / 金"))
        else:
            self.g_avg.set("—", T("范围内暂无金色记录"))
        if pool == "all":
            self.g_pity.set(T("分池"), T("各池独立计算，见出金记录"))
        else:
            self.g_pity.set(str(full_pity.get(pool, 0)), T("本卡池距上次五星"))
        self.g_chars.set(str(len(chars)), T("角色记录数"))
        self.g_lbl_info.setText(T("更新 {t} · {n} 条",
                                  t=(hist.get("updated") or "—")[:16], n=total))
        self.g_high_hint.setText(
            T("按卡池分区；全部卡池时每池显示最近 1 次 5★ 与 2 次 4★，全部高星见下表。")
            if pool == "all" else
            T("本池显示最近 2 次 5★ 与 3 次 4★，全部高星见下表。"))

        # 出金记录：按卡池分段，每段独立平均线；每行标出金日期。
        self._clear_gacha_layout(self.g_gold_sections)
        charts = []
        if not recs:
            if pool == "all":
                msg = (T("全部历史中还没有抽卡记录。") if all_time
                       else T("近 {d} 天没有抽卡记录。", d=days))
            else:
                msg = (T("「{pool}」在全部历史中没有抽卡记录。", pool=T(pool)) if all_time
                       else T("近 {d} 天内「{pool}」没有抽卡记录。", pool=T(pool), d=days))
            lab = QLabel(msg)
            lab.setObjectName("Muted")
            lab.setWordWrap(True)
            self.g_gold_sections.addWidget(lab)
        else:
            for b in active:
                rows = by_pool[b]
                golds = [r for r in rows if r.get("color") == "gold"]
                purples = [r for r in rows if r.get("color") == "purple"]
                avg = (len(rows) / len(golds)) if golds else 0.0
                summary = T("{n} 条 · 5★ {g} · 4★ {p} · 均 {avg} 抽 · 垫 {pity}",
                            n=len(rows), g=len(golds), p=len(purples),
                            avg=(f"{avg:.1f}" if golds else "—"),
                            pity=full_pity.get(b, 0))
                self.g_gold_sections.addWidget(self._gacha_group_head(b, summary))
                chart = GachaChart()
                chart.set_theme(theme)
                chart.set_data(golds, avg)
                self.g_gold_sections.addWidget(chart)
                charts.append(chart)
        self.g_gold_charts = charts

        # 高星记录：同样按卡池分段，避免不同池的五星/四星混排。
        self._clear_gacha_layout(self.g_high_box)
        if not gold and not purple:
            lab = QLabel(T("当前范围内还没有四/五星记录。\n金色/紫色按游戏内名字颜色推断。"))
            lab.setObjectName("Muted")
            lab.setWordWrap(True)
            self.g_high_box.addWidget(lab)
        else:
            gold_limit = 1 if pool == "all" else 2
            purple_limit = 2 if pool == "all" else 3
            for b in active:
                rows = by_pool[b]
                golds = [r for r in rows if r.get("color") == "gold"]
                purples = [r for r in rows if r.get("color") == "purple"]
                if not golds and not purples:
                    continue
                summary = T("5★ {g} · 4★ {p}", g=len(golds), p=len(purples))
                self.g_high_box.addWidget(self._gacha_group_head(b, summary))
                for r in golds[:gold_limit]:
                    self.g_high_box.addWidget(self._gacha_rare_row(r, 64, "gold_bright", "★★★★★"))
                for r in purples[:purple_limit]:
                    self.g_high_box.addWidget(self._gacha_rare_row(r, 36, "purple", "★★★★"))

        # 明细表：全部卡池时先插入卡池分区标题行；单池页签只列该池。
        colors = {"gold": qt_theme.color("gold_bright", theme),
                  "purple": qt_theme.color("purple", theme),
                  "blue": qt_theme.color("blue", theme)}
        self.g_table.clearSpans()
        self.g_table.setRowCount(0)
        if pool == "all":
            sections = [b for b in active if by_pool[b]]
            n_rows = sum(len(by_pool[b]) for b in sections) + len(sections)
            self.g_table.setRowCount(n_rows)
            row = 0
            for b in sections:
                rows = by_pool[b]
                golds = [r for r in rows if r.get("color") == "gold"]
                purples = [r for r in rows if r.get("color") == "purple"]
                label = (f"{T(b)}  ·  {T('{n} 条', n=len(rows))}"
                         f"  ·  5★ {len(golds)}  ·  4★ {len(purples)}")
                head = QTableWidgetItem(label)
                head.setFlags(Qt.ItemIsEnabled)
                head.setForeground(QColor(qt_theme.color("gold", theme)))
                head.setBackground(QColor(200, 162, 90, 42 if theme == "light" else 30))
                font = head.font()
                font.setBold(True)
                head.setFont(font)
                self.g_table.setItem(row, 0, head)
                self.g_table.setSpan(row, 0, 1, self.g_table.columnCount())
                self.g_table.setRowHeight(row, 36)
                row += 1
                for r in rows:
                    self._gacha_table_row(row, r, colors, gacha)
                    row += 1
        else:
            self.g_table.setRowCount(len(recs))
            for i, r in enumerate(recs):
                self._gacha_table_row(i, r, colors, gacha)
        self._fit_gacha_rows()
        self._render_gacha_new()
        if not _retheme and self._gacha_web_bridge is not None:
            # Existing OCR / import paths refresh the native page; forward the
            # same fresh view to the web page when it is connected.
            try:
                self._gacha_web_bridge.notify_updated(getattr(self, "_gacha_last_result", None))
            except Exception:  # noqa: BLE001
                pass

    def _fit_gacha_rows(self):
        """Keep the intended 36px rows, growing only when a name wraps."""
        table = getattr(self, "g_table", None)
        if table is not None:
            table.refit_rows()

    def _render_gacha_new(self):
        """把最近一次「刷新记录」识别出的新增抽卡显示在抽卡页顶部。"""
        res = getattr(self, "_gacha_last_result", None)
        if not res:
            self.g_new.setText(T("本次新增：刷新后按本地旧存档差异判断单抽/十连（记录页约 1 小时延迟，不判断是否首次获得）。"))
            return
        mode = res.get("new_mode")
        if mode == "error":
            self.g_new.setText(T("本次刷新未完成，没有识别新增记录。"))
            return
        count = int(res.get("new_count") or len(res.get("new_records") or []))
        if mode == "none":
            self.g_new.setText(T("本次刷新没有发现新增抽卡记录。"))
            return
        if mode == "first_sync":
            self.g_new.setText(T("首次建立抽卡存档：本次入库 {n} 条；不判断单抽/十连。", n=count))
            return
        groups = res.get("new_groups") or []
        kinds = res.get("new_kinds") or {}
        if not kinds:
            kinds = {"single": sum(1 for g in groups if g.get("kind") == "single"),
                     "ten": sum(1 for g in groups if g.get("kind") == "ten"),
                     "unknown": sum(1 for g in groups if g.get("kind") not in ("single", "ten"))}
        total = int(res.get("new_count") or count)
        line = T("本次新增：{n} 条 / {g} 组（单抽 {s}、十连 {t}、未识别 {u}）。",
                 n=total, g=len(groups), s=kinds.get("single", 0),
                 t=kinds.get("ten", 0), u=kinds.get("unknown", 0))
        recent = []
        for g in groups[:2]:
            label = {"single": T("单抽"), "ten": T("十连")}.get(g.get("kind"), T("未识别"))
            names = "、".join(str(r.get("name") or "?") for r in g.get("records", []))
            ambient = f"{T(g.get('banner') or '')} {str(g.get('time') or '')[5:16]}".strip()
            recent.append(f"{label}: {names} ({ambient})")
        if recent:
            line += "\n" + "；".join(recent)
        if len(groups) > 2:
            line += T("；另有 {n} 组见日志", n=len(groups) - 2)
        self.g_new.setText(line)

    def do_gacha(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("抽卡记录采集需要管理员权限，正在请求提权", "warn")
            self.elevate()
            return

        def task():
            from tasks.gacha import format_report, scan_gacha
            res = scan_gacha(g, log=self._log_any)
            self._gacha_last_result = res
            self.log(format_report(res["history"]), "ok")
            self.bridge.gacha.emit()

        self.run_bg("破幕记录", task)

    def export_gacha_json(self):
        from tasks import gacha
        hist = gacha.load_history()
        path, _ = QFileDialog.getSaveFileName(self, "导出抽卡记录 JSON", "gacha_history.json", "JSON (*.json)")
        if not path:
            return
        import json
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(hist, fh, ensure_ascii=False, indent=1)
        self.log(f"已导出 {len(hist.get('records', []))} 条 → {path}", "ok")

    def export_gacha_csv(self):
        from tasks import gacha
        hist = gacha.load_history()
        path, _ = QFileDialog.getSaveFileName(self, "导出抽卡记录 CSV", "gacha_history.csv", "CSV (*.csv)")
        if not path:
            return
        gacha.export_csv(hist.get("records", []), path)
        self.log(f"已导出 CSV（{len(hist.get('records', []))} 条）→ {path}", "ok")

    def import_gacha_json(self):
        from tasks import gacha
        path, _ = QFileDialog.getOpenFileName(self, "导入抽卡记录 JSON", "", "JSON (*.json)")
        if not path:
            return
        import json
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            recs = data.get("records", []) if isinstance(data, dict) else data
            if not isinstance(recs, list):
                raise ValueError("不是记录列表")
        except Exception as e:  # noqa: BLE001
            self.log(f"导入失败：{e}", "err")
            return
        hist = gacha.load_history()
        hist, added = gacha.merge_records(hist, recs)
        if isinstance(data, dict) and data.get("uid") and not hist.get("uid"):
            hist["uid"] = data["uid"]
        gacha.save_history(hist)
        self.refresh_gacha()
        self.log(f"导入 {len(recs)} 条（新增 {added} 条），存档共 {len(hist['records'])} 条", "ok")

    # ------------------------------------------------------------ independent page
    def _page_independent(self) -> QWidget:
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)

        intro_card, il = self._card("独立任务")
        intro = QLabel("单独运行的采集与单项任务。这里不改变「每日任务」的勾选；红藤、咖啡的局数/营业次数与领奖预算在本页单独设置并保存，其余参数沿用每日任务页。运行结束后同样核对预期与实际。")
        intro.setObjectName("Body")
        intro.setWordWrap(True)
        il.addWidget(intro)
        v.addWidget(intro_card)

        # 采集材料（路线）
        from sc import routelib
        routes = routelib.list_routes()
        card, lay = self._card("采集材料（路线预设）")
        self.route_boxes = {}
        ui_lang = i18n.LANG
        for r in routes:
            rid = str(r.get("id", ""))
            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 2, 0, 2)
            row.setSpacing(12)
            box = QCheckBox(routelib.route_name(r, ui_lang))
            box.setMinimumWidth(240)
            box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
            recorded = bool(r.get("recorded"))
            box.setChecked(bool((self.cfg.get("routes") or {}).get(rid, False)) and recorded)
            box.setEnabled(recorded)
            if not recorded:
                box.setToolTip("站点数据草稿：还需要在游戏中录制一次才能运行。")
            box.toggled.connect(lambda on, k=rid: self.on_route_toggle(k, on))
            cap = QLabel(f"{T('材料')}：{routelib.route_material(r, ui_lang)} · "
                         f"{T('区域')}：{routelib.route_region(r, ui_lang)} · "
                         f"{routelib.route_summary(r, ui_lang)}")
            cap.setObjectName("Muted")
            cap.setWordWrap(True)
            row.addWidget(box, 0, Qt.AlignTop)
            row.addWidget(cap, 1)
            lay.addWidget(row_w)
            self.route_boxes[rid] = box
        if not routes:
            lay.addWidget(QLabel(T("还没有路线预设。")))
        rrow = QHBoxLayout()
        self.btn_gather_run = QPushButton("▶  运行选中采集路线")
        self.btn_gather_run.setObjectName("Primary")
        self.btn_gather_run.setMinimumHeight(38)
        self.btn_gather_run.clicked.connect(self.do_gather_routes)
        rrow.addWidget(self.btn_gather_run)
        self.lbl_gather_status = QLabel("选择路线后运行；完成后按路线列出预期拾取与实际拾取数量。")
        self.lbl_gather_status.setObjectName("Muted")
        self.lbl_gather_status.setWordWrap(True)
        rrow.addWidget(self.lbl_gather_status, 1)
        lay.addLayout(rrow)
        self.gather_table = self._table(["路线", "材料", "预期拾取", "实际拾取", "结果"], stretch_col=4)
        self.gather_table.setMinimumHeight(110)
        self.gather_table.setWordWrap(True)
        self.gather_table.set_min_row_height(30)
        lay.addWidget(self.gather_table)
        note = QLabel("其他采集物研究结论（2026-12-22~23）：小罐螺 / 可回收白砂 / 短效电激核心 的大量节点位于屋顶、"
                      "屋顶花园、平台或檐口，现有地面 2D 路线器无法到达；未把未拾取成功的路线写入预设。"
                      "金枝槲寄生 · 桥前区 已有 3 点实采路线，节点未刷新时预期会有缺口并在结果中标红。")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        v.addWidget(card)

        # 单项任务
        from tasks.runner import VINE_MAX_RUNS, COFFEE_MAX_RUNS, MAX_CLAIMS
        card, lay = self._card("单项执行")
        quick_row = FlowLayout(hspacing=8, vspacing=6)
        self.btn_standalone_stamina = QPushButton("刷取体力一次")
        self.btn_standalone_stamina.clicked.connect(lambda: self._run_single_item("auto.stamina"))
        self.btn_standalone_gift = QPushButton("送礼一次")
        self.btn_standalone_gift.clicked.connect(lambda: self._run_single_item("gift"))
        self.btn_standalone_estate = QPushButton("领取地产收益")
        self.btn_standalone_estate.clicked.connect(lambda: self._run_single_item("reward.estate"))
        self.btn_standalone_hotel = QPushButton("希尔伯特旅馆一次")
        self.btn_standalone_hotel.clicked.connect(lambda: self._run_single_item("hotel"))
        for b in (self.btn_standalone_stamina, self.btn_standalone_gift,
                  self.btn_standalone_estate, self.btn_standalone_hotel):
            b.setMinimumHeight(36)
            quick_row.addWidget(b)
        lay.addLayout(quick_row)

        # 红藤秘弈：局数与领奖预算（合计成功领奖上限）分开保存并真正传给执行器。
        vine_row = FlowLayout(hspacing=8, vspacing=6)
        vine_title = QLabel("红藤秘弈")
        vine_title.setObjectName("Body")
        vine_row.addWidget(vine_title)
        vine_row.addWidget(QLabel("局数"))
        self.sp_ind_vine_runs = NumericDropdown(0, int(VINE_MAX_RUNS), 1, suffix=" 局")
        self.sp_ind_vine_runs.setMinimumWidth(72)
        self.sp_ind_vine_runs.setToolTip("本次要打的完整对局数（0–10）；0=不执行。")
        vine_row.addWidget(self.sp_ind_vine_runs)
        vine_row.addWidget(QLabel("领奖预算"))
        self.sp_ind_vine_claims = NumericDropdown(0, int(MAX_CLAIMS), 1, suffix=" 次")
        self.sp_ind_vine_claims.setMinimumWidth(72)
        self.sp_ind_vine_claims.setToolTip("全部对局合计最多成功领奖几次（0=只打不领；实际上限不超过局数）。")
        vine_row.addWidget(self.sp_ind_vine_claims)
        self.btn_standalone_vine = QPushButton("▶ 运行红藤秘弈")
        self.btn_standalone_vine.setMinimumHeight(36)
        self.btn_standalone_vine.clicked.connect(lambda: self._run_single_item("auto.vine"))
        vine_row.addWidget(self.btn_standalone_vine)
        lay.addLayout(vine_row)
        vine_hint = QLabel("每局约 10–15 分钟；每次领奖消耗结算道具数×5 空闲行程（实测 10/20/25）。"
                           "0 局=不执行；领奖预算 0=只打不领，预算/行程不足后不再领奖，剩余局不会多耗领奖资源。"
                           "角色沿用每日任务页当前选择。")
        vine_hint.setObjectName("Muted")
        vine_hint.setWordWrap(True)
        lay.addWidget(vine_hint)

        # 咖啡工坊：营业次数（每局日常营业可出 60+ 单/杯）与合计领奖预算。
        coffee_row = FlowLayout(hspacing=8, vspacing=6)
        coffee_title = QLabel("咖啡工坊")
        coffee_title.setObjectName("Body")
        coffee_row.addWidget(coffee_title)
        coffee_row.addWidget(QLabel("营业次数"))
        self.sp_ind_coffee_runs = NumericDropdown(0, int(COFFEE_MAX_RUNS), 1, suffix=" 次")
        self.sp_ind_coffee_runs.setMinimumWidth(72)
        self.sp_ind_coffee_runs.setToolTip("本次要完成的日常营业局数（0–10）；1 次=1 局营业（多单/杯），不是 1 杯。0=不执行。")
        coffee_row.addWidget(self.sp_ind_coffee_runs)
        coffee_row.addWidget(QLabel("领奖预算"))
        self.sp_ind_coffee_claims = NumericDropdown(0, int(MAX_CLAIMS), 1, suffix=" 次")
        self.sp_ind_coffee_claims.setMinimumWidth(72)
        self.sp_ind_coffee_claims.setToolTip("全部营业合计最多成功领奖几次（每局结算最多 1 次；0=只营业不领）。")
        coffee_row.addWidget(self.sp_ind_coffee_claims)
        self.btn_standalone_coffee = QPushButton("▶ 运行咖啡工坊")
        self.btn_standalone_coffee.setMinimumHeight(36)
        self.btn_standalone_coffee.clicked.connect(lambda: self._run_single_item("auto.coffee"))
        coffee_row.addWidget(self.btn_standalone_coffee)
        lay.addLayout(coffee_row)
        coffee_hint = QLabel("每次=一局日常营业（约 3–5 分钟，可完成 60+ 单/杯，不是单杯）。"
                             "领奖预算为全部营业合计成功领奖次数（每次营业最多领 1 次），消耗按结算页显示；"
                             "0 次=不执行；预算 0=只营业不领；营业失败即停不重试。")
        coffee_hint.setObjectName("Muted")
        coffee_hint.setWordWrap(True)
        lay.addWidget(coffee_hint)

        tip = QLabel("单项执行只运行所选的一项（不执行启动游戏/结束等）；红藤/咖啡的次数与领奖预算在本页单独设置并保存，其余参数沿用每日任务页。结果会显示在「每日任务」页的运行状态表中。")
        tip.setObjectName("Muted")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        v.addWidget(card)

        # 恢复本页独立保存的次数（不改动 daily.* 配置）。
        self._ind_loading = True
        try:
            from tasks.runner import normalize_independent_cfg
            ind = normalize_independent_cfg(self.cfg.get("independent") or {})
            self.sp_ind_vine_runs.setValue(int(ind["vine"]["runs"]))
            self.sp_ind_vine_claims.setValue(int(ind["vine"]["claims"]))
            self.sp_ind_coffee_runs.setValue(int(ind["coffee"]["runs"]))
            self.sp_ind_coffee_claims.setValue(int(ind["coffee"]["claims"]))
        finally:
            self._ind_loading = False
        for sp in (self.sp_ind_vine_runs, self.sp_ind_vine_claims,
                   self.sp_ind_coffee_runs, self.sp_ind_coffee_claims):
            sp.valueChanged.connect(self._on_independent_changed)

        # 其他工具
        card, lay = self._card("其他工具")
        trow = FlowLayout(hspacing=8, vspacing=6)
        self.btn_back_world = QPushButton("回世界")
        self.btn_back_world.clicked.connect(self.do_back_world)
        self.btn_menu = QPushButton("回主菜单")
        self.btn_menu.clicked.connect(self.do_menu)
        self.btn_shot = QPushButton("截图")
        self.btn_shot.clicked.connect(self.do_shot)
        self.btn_ocr = QPushButton("OCR 识别")
        self.btn_ocr.clicked.connect(self.do_ocr)
        self.btn_record_route = QPushButton("录制路线")
        self.btn_record_route.clicked.connect(self.do_record_route)
        self.btn_play_route = QPushButton("回放路线")
        self.btn_play_route.clicked.connect(self.do_play_route)
        for b in (self.btn_back_world, self.btn_menu, self.btn_shot, self.btn_ocr,
                  self.btn_record_route, self.btn_play_route):
            trow.addWidget(b)
        lay.addLayout(trow)
        tp_row = QHBoxLayout()
        tp_row.setSpacing(8)
        tp_row.addWidget(QLabel("地图传送"))
        self.ed_tp = QLineEdit()
        self.ed_tp.setPlaceholderText("思维图钉地点名（留空=当前视野最大锚点）")
        tp_row.addWidget(self.ed_tp, 1)
        self.btn_tp = QPushButton("传送到图钉")
        self.btn_tp.clicked.connect(self.do_teleport)
        tp_row.addWidget(self.btn_tp)
        lay.addLayout(tp_row)
        v.addWidget(card)
        v.addStretch(1)
        return self._scroll_page(inner)

    def _collect_independent_cfg(self) -> dict:
        from tasks.runner import normalize_independent_cfg
        return normalize_independent_cfg({
            "vine": {"runs": int(self.sp_ind_vine_runs.value()),
                     "claims": int(self.sp_ind_vine_claims.value())},
            "coffee": {"runs": int(self.sp_ind_coffee_runs.value()),
                       "claims": int(self.sp_ind_coffee_claims.value())},
        })

    def _on_independent_changed(self, *_):
        if getattr(self, "_ind_loading", False):
            return
        self.cfg["independent"] = self._collect_independent_cfg()
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(T("保存失败：") + str(e), "warn")

    def on_route_toggle(self, route_id: str, on: bool):
        routes = self.cfg.setdefault("routes", {})
        routes[route_id] = bool(on)
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(T("保存路线勾选失败：") + str(e), "warn")

    def _selected_routes(self) -> list[str]:
        return [rid for rid, b in getattr(self, "route_boxes", {}).items()
                if b.isChecked() and b.isEnabled()]

    def do_gather_routes(self):
        routes = self._selected_routes()
        if not routes:
            self.log(T("没有勾选任何采集路线。"), "warn")
            return
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log(T("需要管理员权限：游戏是管理员进程"), "warn")
            self.elevate()
            return
        if self.busy:
            self.log("上一个任务还在跑", "warn")
            return

        def task():
            from tasks.gather_route import run_routes
            res = run_routes(g=g, route_ids=routes, dry=False, log=self._log_any)
            self.bridge.gather.emit(res)
            return res

        self.lbl_gather_status.setText(T("正在运行采集路线…"))
        self.run_bg(T("采集路线"), task)

    def on_gather_result(self, res):
        routes = (res or {}).get("routes", []) or []
        self.gather_table.setRowCount(len(routes))
        bad = 0
        exp_total = act_total = 0
        for i, r in enumerate(routes):
            name = r.get("route_name") or {}
            if isinstance(name, dict):
                name = name.get("zh") or name.get("en") or r.get("id", "")
            mat = ""
            try:
                from sc import routelib as _rl
                mat = _rl.route_material(_rl.load_route(r.get("id", "")), i18n.LANG)
            except Exception:
                pass
            expected = int(r.get("expected", r.get("need", 0)) or 0)
            actual = int(r.get("collected", 0) or 0)
            exp_total += expected
            act_total += actual
            ok = bool(r.get("ok")) and actual >= expected
            if not ok:
                bad += 1
            err = r.get("error") or ""
            if expected and actual < expected and not err:
                err = T("少拾取 {n} 个（节点可能未刷新/被阻挡）", n=expected - actual)
            vals = [str(name), str(mat), str(expected), str(actual),
                    (T("完成") if ok else T("不符") + (f"：{err}" if err else ""))]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c == 4 or (c == 3 and actual < expected):
                    it.setForeground(QColor(qt_theme.color("green" if ok else "red", self._native_theme)))
                it.setToolTip(str(val))
                self.gather_table.setItem(i, c, it)
        ok_all = bad == 0 and bool(routes)
        self.gather_table.refit_rows()
        txt = T("采集结束：{n} 条路线，预期拾取 {e}，实际拾取 {a}", n=len(routes),
                e=exp_total, a=act_total)
        if bad:
            txt += T("；{b} 条与预期不符（标红）", b=bad)
        if not routes:
            txt = T("采集未产生结果：") + str((res or {}).get("error") or "")
        self.lbl_gather_status.setText(txt)
        self._gather_role = "green" if ok_all else "red"
        self._style_role(self.lbl_gather_status, self._gather_role)
        self.status.setText(txt)
        self._set_status_style("green" if ok_all else "red")

    # ------------------------------------------------------------ log page
    def _page_log(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(8)
        card, cl = self._card("运行日志")
        head = FlowLayout(hspacing=8, vspacing=6)
        head.addWidget(QLabel("级别"))
        self.cb_log_level = WheelSafeComboBox()
        for name, key in (("全部", "all"), ("信息", "info"), ("成功", "ok"),
                          ("警告", "warn"), ("错误", "err")):
            self.cb_log_level.addItem(T(name), key)
        self.cb_log_level.currentIndexChanged.connect(lambda _=0: self.on_log_filter())
        head.addWidget(self.cb_log_level)
        self.chk_log_scroll = QCheckBox("自动滚动到最新")
        self.chk_log_scroll.setChecked(True)
        head.addWidget(self.chk_log_scroll)
        btn_clear = QPushButton("清空")
        btn_clear.clicked.connect(self._clear_logs)
        btn_open = QPushButton("打开日志目录")
        btn_open.clicked.connect(self.open_logs)
        btn_save = QPushButton("导出日志…")
        btn_save.clicked.connect(self.export_log)
        for b in (btn_clear, btn_open, btn_save):
            head.addWidget(b)
        cl.addLayout(head)
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(4000)
        cl.addWidget(self.console, 1)
        v.addWidget(card)
        return self._scroll_page(w)

    def _clear_logs(self):
        self._log_buf.clear()
        self.console.clear()
        if self._web_bridge is not None:
            self._web_bridge.reset_store()

    def on_log_filter(self):
        self._log_filter = self.cb_log_level.currentData() or "all"
        self._render_logs()

    def _render_logs(self):
        self.console.clear()
        for ts, level, msg in self._log_buf:
            if self._log_filter != "all" and level != self._log_filter:
                continue
            self.console.appendHtml(self._log_html(ts, level, msg))
        if getattr(self, "chk_log_scroll", None) and self.chk_log_scroll.isChecked():
            sb = self.console.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _log_html(self, ts, level, msg):
        theme = self._native_theme
        color = qt_theme.color({"info": "text", "ok": "green", "warn": "amber", "err": "red"}.get(level, "text"), theme)
        ts_color = qt_theme.color("timestamp", theme)
        return (f'<span style="color:{ts_color}">[{ts}]</span> '
                f'<span style="color:{color}">{msg}</span>')

    def export_log(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出日志", "csp_log.txt", "Text (*.txt)")
        if not path:
            return ""
        try:
            with open(path, "w", encoding="utf-8") as fh:
                for ts, level, msg in self._log_buf:
                    fh.write(f"[{ts}] [{level}] {msg}\n")
            self.log(f"日志已导出：{path}", "ok")
            return path
        except Exception as e:  # noqa: BLE001
            self.log(f"导出日志失败：{e}", "err")
            return ""

    # ------------------------------------------------------------ settings page
    def _page_settings(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)
        card, cl = self._card("外观主题")
        theme_hint = QLabel(T("选择后立即切换整个界面并自动保存；窗口顶部右侧也始终可以切换。"))
        theme_hint.setObjectName("Muted")
        theme_hint.setWordWrap(True)
        cl.addWidget(theme_hint)
        self.settings_theme_switch = ThemeSwitch(self._theme_controller, with_caption=False)
        cl.addWidget(self.settings_theme_switch, 0, Qt.AlignLeft)
        v.addWidget(card)

        appearance_card, appearance_lay = self._card()
        self.native_appearance_panel = NativeAppearancePanel(self, self.native_backdrop)
        appearance_lay.addWidget(self.native_appearance_panel)
        v.addWidget(appearance_card)

        card, cl = self._card("常规")
        row_lang = QHBoxLayout()
        row_lang.setSpacing(8)
        row_lang.addWidget(QLabel("界面语言（重启后生效）"))
        self.cb_language = WheelSafeComboBox()
        self.cb_language.addItem("跟随系统", "auto")
        self.cb_language.addItem("简体中文", "zh")
        self.cb_language.addItem("English", "en")
        _pref = str((self.cfg.get("ui") or {}).get("language", "auto") or "auto")
        _li = self.cb_language.findData(_pref)
        self.cb_language.setCurrentIndex(_li if _li >= 0 else 0)
        self.cb_language.currentIndexChanged.connect(lambda _i=0: self.on_language())
        row_lang.addWidget(self.cb_language)
        row_lang.addStretch(1)
        cl.addLayout(row_lang)
        self.chk_min = QCheckBox("执行任务时自动最小化窗口（避免挡住游戏截图）")
        self.chk_min.setChecked(bool(self.cfg["ui"].get("auto_minimize", True)))
        self.chk_min.toggled.connect(self.on_minimize)
        cl.addWidget(self.chk_min)
        row = QHBoxLayout()
        row.addWidget(QLabel("预览刷新间隔(ms)"))
        self.ed_preview = QLineEdit(str(self.cfg["ui"].get("preview_ms", 1200)))
        self.ed_preview.setFixedWidth(90)
        self.ed_preview.editingFinished.connect(self.on_preview_ms)
        row.addWidget(self.ed_preview)
        row.addStretch(1)
        cl.addLayout(row)
        v.addWidget(card)

        card, cl = self._card("游戏启动")
        row_l = QHBoxLayout()
        row_l.setSpacing(8)
        row_l.addWidget(QLabel("游戏启动器 exe"))
        self.ed_launcher = QLineEdit(str((self.cfg.get("launch") or {}).get("launcher_exe", "")))
        self.ed_launcher.setPlaceholderText(
            "留空 = 自动检测（默认 F:\\SilverPalaceLauncherGlobal\\…\\SilverPalaceLauncherGlobal.exe）")
        row_l.addWidget(self.ed_launcher, 1)
        self.btn_launcher_browse = QPushButton("浏览…")
        self.btn_launcher_browse.clicked.connect(self.browse_launcher)
        row_l.addWidget(self.btn_launcher_browse)
        cl.addLayout(row_l)
        row_a = QHBoxLayout()
        row_a.setSpacing(8)
        row_a.addWidget(QLabel("启动参数（可选）"))
        self.ed_launch_args = QLineEdit(str((self.cfg.get("launch") or {}).get("extra_args", "")))
        self.ed_launch_args.setPlaceholderText("追加给启动器的命令行参数；一般留空")
        row_a.addWidget(self.ed_launch_args, 1)
        self.btn_launcher_save = QPushButton("保存")
        self.btn_launcher_save.clicked.connect(self.on_launcher_path)
        row_a.addWidget(self.btn_launcher_save)
        cl.addLayout(row_a)
        lhint = QLabel("启动游戏时优先使用这里的启动器路径；留空则自动检测默认安装位置或正在运行的启动器。"
                       "游戏窗口/登录由游戏启动器自行处理（参考 BetterGI / Star Rail Assistant 的路径设置）。"
                       "游戏与助手都需要管理员权限；按 F8 可随时停止。")
        lhint.setObjectName("Muted")
        lhint.setWordWrap(True)
        cl.addWidget(lhint)
        self.btn_launch_now = QPushButton("立即启动游戏")
        self.btn_launch_now.clicked.connect(self.do_launch_game)
        cl.addWidget(self.btn_launch_now)
        v.addWidget(card)

        card, cl = self._card("截图与日志")
        row_s = QHBoxLayout()
        row_s.setSpacing(8)
        self.chk_shots = QCheckBox("自动清理旧截图（保留最近")
        self.chk_shots.setChecked(bool((self.cfg.get("shots") or {}).get("auto_cleanup", True)))
        self.chk_shots.toggled.connect(lambda _=False: self.on_shots_cfg())
        row_s.addWidget(self.chk_shots)
        self.sp_shot_days = NumericDropdown(1, 90, 7, suffix=" 天")
        _shots_cfg = self.cfg.get("shots") if isinstance(self.cfg.get("shots"), dict) else {}
        self.sp_shot_days.setValue(coerce_bounded_int(
            _shots_cfg.get("keep_days", 7), 7, 1, 90))
        self.sp_shot_days.valueChanged.connect(lambda _=0: self.on_shots_cfg())
        row_s.addWidget(self.sp_shot_days)
        row_s.addWidget(QLabel("；只清理本程序生成的截图）"))
        row_s.addStretch(1)
        cl.addLayout(row_s)
        row_m = QHBoxLayout()
        self.chk_mask_uid = QCheckBox("保存截图时遮住左下角 UID / 延迟（隐私遮挡）")
        self.chk_mask_uid.setChecked(bool((self.cfg.get("shots") or {}).get("mask_uid", True)))
        self.chk_mask_uid.toggled.connect(lambda _=False: self.on_shots_cfg())
        row_m.addWidget(self.chk_mask_uid)
        row_m.addStretch(1)
        cl.addLayout(row_m)
        info = QLabel(
            T("项目目录：") + ROOT + "\n"
            + T("截图：shots\\；日志与报告：logs\\；模板：templates\\；配置：config.json") + "\n"
            + T("全局停止快捷键：F8。"))
        info.setObjectName("Muted")
        info.setWordWrap(True)
        cl.addWidget(info)
        v.addWidget(card)
        v.addStretch(1)
        return self._scroll_page(w)

    def browse_launcher(self):
        start = self.ed_launcher.text().strip()
        start_dir = os.path.dirname(start) if start else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择游戏启动器", start_dir, "可执行文件 (*.exe)")
        if path:
            self.ed_launcher.setText(path)
            self.on_launcher_path()

    def on_launcher_path(self):
        p = self.ed_launcher.text().strip()
        args = self.ed_launch_args.text().strip() if hasattr(self, "ed_launch_args") else ""
        self.cfg.setdefault("launch", {}).update(launcher_exe=p, extra_args=args)
        config.save(self.cfg)
        self.log(f"游戏启动器路径已保存：{p or '自动检测'}"
                 + (f"（参数：{args}）" if args else ""), "ok")

    def on_shots_cfg(self, *_):
        s = self.cfg.setdefault("shots", {})
        s["auto_cleanup"] = bool(self.chk_shots.isChecked())
        s["keep_days"] = int(self.sp_shot_days.value())
        if hasattr(self, "chk_mask_uid"):
            s["mask_uid"] = bool(self.chk_mask_uid.isChecked())
        config.save(self.cfg)
        try:
            from sc.shots_cleanup import auto_cleanup
            res = auto_cleanup(cfg=self.cfg, log=self._log_any)
            if res.get("removed_count"):
                self.log(f"已清理 {res['removed_count']} 张旧截图", "ok")
        except Exception as e:  # noqa: BLE001
            self.log(f"截图清理执行失败：{e}", "warn")

    # ------------------------------------------------------------ timers/status
    def _timers(self):
        self.t_status = QTimer(self)
        self.t_status.timeout.connect(self.tick_status)
        self.t_status.start(2500)
        self.t_preview = QTimer(self)
        self.t_preview.timeout.connect(self.tick_preview)
        self.t_preview.start(int(self.cfg["ui"].get("preview_ms", 1200)))
        self.t_sched = QTimer(self)
        self.t_sched.timeout.connect(self.tick_schedule)
        self.t_sched.start(15000)
        self.t_logs = QTimer(self)
        self.t_logs.timeout.connect(self.pump_logs)
        self.t_logs.start(150)

    def ensure_game(self):
        if self.game and self.game.alive:
            return self.game
        try:
            self.game = Game().attach(timeout=1.5)
        except Exception:
            self.game = None
        return self.game

    def _status_view_active(self) -> bool:
        """True only when someone can actually see the status/preview output.

        The timers used to OCR/capture even while the game covered the
        assistant or the assistant sat minimised in the tray.  The 2.5 s HUD
        OCR then ran for the whole idle day and burned multiple cores.  Tests
        (SP_GUI_TEST=1) exercise the timer offscreen without a real desktop.
        """
        if os.environ.get("SP_GUI_TEST") == "1":
            return True
        try:
            return bool(self.isVisible() and not self.isMinimized()
                        and self.isActiveWindow())
        except Exception:
            return False

    def tick_status(self):
        if self._status_running:
            return
        active = (not self.busy) and self._status_view_active()
        if not active:
            # A new viewing session may OCR the localised HUD once again.
            self._status_ocr_result = None
        allow_ocr = bool(active and self._status_ocr_result is None)
        self._status_running = True
        threading.Thread(target=self._status_worker,
                         args=(active, allow_ocr), daemon=True).start()

    def _status_worker(self, allow_screen: bool = True, allow_ocr: bool = True):
        payload = {"admin": is_admin(), "g": None, "wh": None, "screen": None,
                   "occluded": False, "busy": bool(self.busy), "skipped": False}
        try:
            g = self.game
            if not (g and g.alive):
                try:
                    g = Game().attach(timeout=0.8)
                    self.game = g
                except Exception:
                    g = None
                    self.game = None
            if g:
                try:
                    payload["wh"] = g.client()
                except Exception:
                    payload["wh"] = (0, 0, 0, 0)
                payload["g"] = g
                if self.busy or not allow_screen:
                    # Never compete with the task worker for CPU/OCR.
                    payload["skipped"] = True
                else:
                    try:
                        if not g.is_visible():
                            payload["occluded"] = True
                        else:
                            from sc.screens import detect, quick_world
                            f = g.frame(focus=False)
                            scr = detect(g, frame=f, ocr_fallback=False)
                            if scr == "unknown":
                                if allow_ocr:
                                    # Localised HUD check: once per viewing
                                    # session, never on every idle timer tick.
                                    try:
                                        if quick_world(f):
                                            scr = "world"
                                    except Exception:
                                        pass
                                    self._status_ocr_result = scr
                                elif self._status_ocr_result == "world":
                                    scr = "world"
                            payload["screen"] = scr
                    except Exception:
                        payload["screen"] = "unknown"
        except Exception:
            pass
        finally:
            self._status_running = False
            try:
                self.bridge.status.emit(payload)
            except Exception:
                pass

    def on_status(self, p):
        g = p.get("g")
        admin = bool(p.get("admin"))
        if g:
            x, y, w, h = p.get("wh") or (0, 0, 0, 0)
            self.c_win.set(T("已连接"), f"{w}×{h}  ({x},{y})", GREEN)
        else:
            self.c_win.set(T("未找到"), T("先打开 SilverPalace"), RED)
        self.c_admin.set(T("管理员") if admin else T("普通权限"),
                         T("可以点击") if admin else T("鼠标会被拦截"),
                         GREEN if admin else AMBER)
        self.lbl_admin.setText(T("● 管理员：是") if admin else T("● 管理员：否"))
        self._admin_role = "green" if admin else "amber"
        self._style_role(self.lbl_admin, self._admin_role, "font-size:11px;")
        self.btn_admin.setVisible(not admin)
        self.c_run.set(self._last_run, T("本次会话"))
        if not g:
            self.c_screen.set("—", "", MUTED)
            return
        if p.get("busy"):
            self.c_screen.set(T("正在执行…"), "busy", GOLD)
            return
        if p.get("skipped"):
            self.c_screen.set("—", "", MUTED)
            return
        if p.get("occluded"):
            self.c_screen.set(T("窗口被遮挡"), T("移开助手或开启自动最小化"), MUTED)
            return
        s = p.get("screen") or "unknown"
        names = {"menu": T("主菜单"), "menu_page2": T("主菜单·第2页"), "agenda": T("Agenda"),
                 "roaming": T("City Roaming"), "world": T("游戏世界"), "loading": T("加载中"),
                 "map": T("大地图"), "estate": T("地产"), "info": T("说明页"),
                 "monthly_card": T("月卡登录图例"), "monthly_reward": T("月卡奖励提示"),
                 "unknown": T("未识别")}
        self.c_screen.set(names.get(s, s), s, GOLD if s != "unknown" else MUTED)

    def tick_preview(self):
        g = self.game
        if not g or not g.alive or self.busy:
            return
        # One in-flight grab only; and none at all while the game covers the
        # assistant/minimised window (nobody can see the image).
        if getattr(self, "_preview_running", False):
            return
        if not self._status_view_active():
            return
        if not g.is_visible():
            self.preview.setText(T("画面被窗口遮挡\n（把助手窗口移开，或开启“运行时最小化”）"))
            return
        self._preview_running = True

        def grab():
            try:
                f = g.frame(focus=False)
                self.bridge.frame.emit(f)
            except Exception:
                pass
            finally:
                self._preview_running = False

        try:
            threading.Thread(target=grab, daemon=True).start()
        except Exception:
            self._preview_running = False

    def on_frame(self, f):
        try:
            img = bgr_to_qimage(f)
            pm = QPixmap.fromImage(img).scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.preview.setPixmap(pm)
        except Exception:
            pass

    def tick_schedule(self):
        if not hasattr(self, "chk_sched") or not self.chk_sched.isChecked():
            return
        now = self.time_edit.time().toString("HH:mm")
        today = time.strftime("%Y-%m-%d")
        if now == time.strftime("%H:%M") and self._last_sched != today:
            self._last_sched = today
            self.log("定时触发每日任务", "ok")
            self.do_daily()

    # ------------------------------------------------------------ log
    def log(self, msg: str, level: str = "info"):
        self.bridge.log.emit(msg, level)

    def _log_any(self, *parts, **_kw):
        self.log(" ".join(str(x) for x in parts))

    def on_log(self, msg: str, level: str):
        ts = time.strftime("%H:%M:%S")
        self._log_buf.append((ts, level, msg))
        if self._web_bridge is not None:
            self._web_bridge.append_log(ts, level, msg)
        if self._web_daily_bridge is not None:
            self._web_daily_bridge.append_log(ts, level, msg)
        if self._web_active or 4 in self._web_pages:
            # HTML logs page is enabled for this session: keep the native QPlainTextEdit
            # untouched and let the bridge/ring serve it (fallback re-renders from _log_buf).
            return
        if self._log_filter == "all" or level == self._log_filter:
            self.console.appendHtml(self._log_html(ts, level, msg))
            if hasattr(self, "chk_log_scroll") and self.chk_log_scroll.isChecked():
                sb = self.console.verticalScrollBar()
                sb.setValue(sb.maximum())

    def pump_logs(self):
        for _ts, level, msg in logbus.drain():
            self.on_log(msg, level)

    def on_busy(self, busy: bool):
        self.busy = busy
        names = ("btn_daily_ov", "btn_dry_ov", "btn_run", "btn_dry", "btn_stop_daily",
                 "btn_training", "btn_g_refresh", "btn_g_json", "btn_g_csv", "btn_g_import",
                 "btn_tp", "btn_standalone_stamina", "btn_standalone_vine",
                 "btn_standalone_coffee", "btn_standalone_gift", "btn_standalone_estate",
                 "btn_standalone_hotel", "btn_gather_run",
                 "btn_back_world", "btn_menu", "btn_shot", "btn_ocr", "btn_record_route",
                 "btn_play_route", "btn_launch", "btn_check")
        for name in names:
            wdg = getattr(self, name, None)
            if wdg is not None:
                wdg.setEnabled(not busy)
        for name in ("btn_stop", "btn_stop_daily"):
            wdg = getattr(self, name, None)
            if wdg is not None:
                wdg.setEnabled(bool(busy))
        if not busy and hasattr(self, "btn_gather_run"):
            self.btn_gather_run.setEnabled(True)
        if hasattr(self, "status"):
            if busy:
                self.status.setText(T("正在执行…"))
            elif not getattr(self, "_status_done", False):
                self.status.setText(T("就绪"))

    def request_stop(self, reason: str = "停止按钮"):
        if not self.busy:
            self.log(T("当前没有运行中的任务"), "warn")
            return
        from sc import stop as _stop
        _stop.request(reason)
        self.status.setText(T("正在停止…"))
        self.log(f"收到停止请求（{reason}），正在中止当前任务…", "warn")

    def on_hotkey_stop(self, reason: str):
        if self.busy:
            self.status.setText(T("正在停止…"))
            self.log(f"收到停止请求（{reason}），正在中止当前任务…", "warn")
        else:
            self.log(f"收到 {reason}（当前没有运行中的任务）", "info")

    # ------------------------------------------------------------ progress
    def _begin_status(self, rows):
        from tasks.runner import ITEM_TITLES
        self._status_order = [r["id"] for r in rows]
        for pnl in (getattr(self, "status_daily", None), getattr(self, "status_overview", None)):
            if pnl is not None:
                pnl.set_plan(rows)
        self._status_done = False
        self._status_counts = {"ok": 0, "skip": 0, "warn": 0, "mismatch": 0, "fail": 0}
        n = max(1, len(rows))
        self.ov_progress.setRange(0, n)
        self.ov_progress.setValue(0)
        self.ov_cur_title.setText(T("准备执行：{n} 项", n=len(rows)))
        self.ov_cur_detail.setText("")
        self._set_status_style(None)
        self.status.setText(T("准备执行…"))

    def on_progress(self, ev):
        if not isinstance(ev, dict):
            return
        typ = ev.get("type")
        for pnl in (getattr(self, "status_daily", None), getattr(self, "status_overview", None)):
            if pnl is not None:
                pnl.update_event(ev)
        iid = ev.get("id")
        total = len(self._status_order)
        idx = (self._status_order.index(iid) + 1) if iid in self._status_order else 0
        if typ == "start":
            self.ov_progress.setRange(0, max(1, total))
            self.ov_progress.setValue(max(0, idx - 1))
            title = ev.get("title", "")
            self.ov_cur_title.setText(T("正在执行：{t}（{i}/{n}）", t=T(title), i=idx, n=total))
            self.ov_cur_detail.setText(ev.get("expected", ""))
            self.status.setText(T("正在执行：{t}（{i}/{n}）", t=T(title), i=idx, n=total))
        elif typ == "update":
            self.ov_cur_detail.setText(str(ev.get("detail", "")))
            self.status.setText(T("正在执行：{t}（{i}/{n}）· {d}",
                                  t=T(ev.get("title", "")), i=idx, n=total,
                                  d=ev.get("detail", "")))
        elif typ == "result":
            st = ev.get("status", "fail")
            if st in ("ok", "skip", "warn", "mismatch", "fail"):
                self._status_counts[st] = self._status_counts.get(st, 0) + 1
            self.ov_progress.setValue(idx)
            self.ov_cur_detail.setText(str(ev.get("actual", "")))
            self.status.setText(T("{t}：{s} · {a}", t=T(ev.get("title", "")),
                                  s=T(STATUS_TEXT.get(st, st)), a=ev.get("actual", "")))
            role = {"ok": "green", "skip": "muted", "warn": "amber"}.get(st, "red")
            self._set_status_style(role)
        elif typ == "done":
            self._status_done = True
            ok = bool(ev.get("ok"))
            self.ov_progress.setRange(0, max(1, total))
            self.ov_progress.setValue(max(1, total))
            self.ov_cur_title.setText(T("本次结束：") + str(ev.get("summary", "")))
            self.ov_cur_detail.setText(ev.get("report_path", "") and
                                       T("报告：{p}", p=ev.get("report_path", "")) or "")
            self.status.setText(T("每日任务结束：") + str(ev.get("summary", "")))
            c = self._status_counts
            has_red = c.get("mismatch", 0) + c.get("fail", 0) > 0
            self._set_status_style("red" if has_red else ("amber" if c.get("warn") else "green"))

    def _close_after_run(self):
        self.log("收尾：关闭脚本（CSP）", "ok")
        from PySide6.QtCore import QTimer as _QT
        _QT.singleShot(1200, self.close)

    # ------------------------------------------------------------ actions
    def _game(self):
        g = self.ensure_game()
        if not g:
            self.log("没找到 SilverPalace 窗口，先把游戏打开", "err")
        return g

    def run_bg(self, name: str, fn):
        if self.busy:
            self.log("上一个任务还在跑", "warn")
            return
        from sc import stop as _stop
        _stop.clear()
        self.bridge.busy.emit(True)
        self.log(f"=== {name} ===", "ok")
        auto_min = bool(self.cfg["ui"].get("auto_minimize", True))
        if auto_min:
            self.showMinimized()

        def worker():
            ok = True
            ret = None
            try:
                ret = fn()
            except _stop.StopRequested:
                ok = None
                self.log(f"{name} 已停止", "warn")
            except Exception as e:  # noqa: BLE001
                ok = False
                self.log(f"{name} 出错：{e}", "err")
                self.log(traceback_text())
            finally:
                pending_close = bool(isinstance(ret, dict) and ret.get("close_script"))
                self._last_run = time.strftime("%H:%M:%S")
                _stop.clear()
                self.bridge.busy.emit(False)
                self.notify(name, ok)
                if auto_min and not pending_close:
                    self.bridge.restore.emit()
                if pending_close:
                    self.bridge.close_app.emit()

        threading.Thread(target=worker, daemon=True).start()

    def notify(self, name: str, ok):
        state = "完成" if ok is True else ("已停止" if ok is None else "出错")
        try:
            if getattr(self, "tray", None):
                self.tray.showMessage(
                    "Convenient Silver Palace",
                    f"{name} {state}  {time.strftime('%H:%M:%S')}",
                    QSystemTrayIcon.Information if ok is not False else QSystemTrayIcon.Warning, 4000)
        except Exception:
            pass

    def restore_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _single_plan(self, item: str) -> dict:
        """Build a one-item plan from live widgets.

        Only items in ``INDEPENDENT_ITEM_IDS`` are accepted; City Roaming stays a
        daily-only item and is never dispatched from the Independent page.
        Scarlet Gambit / Coffee House counts come from this page's controls and
        are persisted independently from ``daily.*``.
        """
        from tasks.runner import INDEPENDENT_ITEM_IDS
        p = copy.deepcopy(self._collect_daily_plan())
        p.update({"launch": False, "auto": False, "gift": False, "reward": False,
                  "hotel": False, "end": False})
        if item not in INDEPENDENT_ITEM_IDS:
            p["auto_sub"] = {"stamina": False, "vine": False, "coffee": False}
            p["reward_sub"] = {"estate": False, "roaming": False}
            return p
        if item == "launch":
            p["launch"] = True
        elif item == "gift":
            p["gift"] = True
        elif item == "hotel":
            p["hotel"] = True
        elif item.startswith("auto."):
            sub = item.split(".", 1)[1]
            p["auto"] = True
            p["auto_sub"] = {k: (k == sub) for k in ("stamina", "vine", "coffee")}
            ind = self._collect_independent_cfg()
            if sub == "vine":
                role = str((p.get("vine") or {}).get("role") or "红蔷薇")
                p["vine"] = {"runs": int(ind["vine"]["runs"]),
                             "claims": int(ind["vine"]["claims"]), "role": role}
            elif sub == "coffee":
                p["coffee"] = {"runs": int(ind["coffee"]["runs"]),
                               "claims": int(ind["coffee"]["claims"])}
        elif item == "reward.estate":
            p["reward"] = True
            p["reward_sub"] = {"estate": True, "roaming": False}
        return p

    def _run_plan_worker(self, plan):
        from tasks.runner import DailyRunner
        ctx = _RunnerCtx(self)
        runner = DailyRunner(ctx, plan, log=self._log_any,
                             emit=lambda ev: self.bridge.progress.emit(ev))
        return runner.run()

    def _start_plan(self, plan, name: str):
        from tasks.runner import plan_rows, ITEM_TITLES
        rows = plan_rows(plan)
        if not rows:
            self.log(T("没有启用任何步骤。请先勾选要执行的项目。"), "warn")
            return
        if not is_admin():
            self.log(T("需要管理员权限：游戏以管理员运行，正在请求提权"), "warn")
            self.elevate()
            return
        self._begin_status(rows)
        self.run_bg(name, lambda: self._run_plan_worker(plan))

    def daily_on_saved(self, plan=None):
        """Mirror a plan saved by the local HTML daily page into native widgets."""
        self._load_daily_into_widgets()

    def daily_start(self, plan, dry=False):
        """Start a validated plan delivered by the daily web bridge.

        Unlike do_daily/do_dry this does not re-collect the plan from native
        widgets (which would drop read-only fields such as the hotel team).
        """
        from tasks.runner import enabled_items, plan_rows
        if not enabled_items(plan):
            self.log(T("没有启用任何步骤。请先勾选要执行的项目。"), "warn")
            return {"ok": False, "error": {"code": "no_steps"}}
        if dry:
            rows = plan_rows(plan)
            self._begin_status(rows)
            self.log(T("干跑分析：只读，不点击、不移动。"))
            self.run_bg(T("干跑分析"), lambda: self._run_dry_worker(plan))
        else:
            self._start_plan(plan, T("每日任务"))
        if not self.busy:
            return {"ok": False, "error": {"code": "not_started"}}
        return {"accepted": True}

    def do_daily(self):
        plan = self._save_daily_plan()
        from tasks.runner import enabled_items
        if not enabled_items(plan):
            self.log(T("没有启用任何步骤。请先勾选要执行的项目。"), "warn")
            return
        self._start_plan(plan, T("每日任务"))

    def do_dry(self):
        plan = self._save_daily_plan()
        from tasks.runner import plan_rows, enabled_items
        if not enabled_items(plan):
            self.log(T("没有启用任何步骤。请先勾选要执行的项目。"), "warn")
            return
        rows = plan_rows(plan)
        self._begin_status(rows)
        self.log(T("干跑分析：只读，不点击、不移动。"))
        self.run_bg(T("干跑分析"), lambda: self._run_dry_worker(plan))

    def _run_dry_worker(self, plan):
        from tasks.runner import DailyRunner
        ctx = _RunnerCtx(self)
        runner = DailyRunner(ctx, plan, log=self._log_any, emit=lambda ev: self.bridge.progress.emit(ev),
                             dry=True)
        return runner.run()

    def _run_single_item(self, item: str):
        from tasks.runner import enabled_items, ITEM_TITLES, INDEPENDENT_ITEM_IDS
        if item not in INDEPENDENT_ITEM_IDS:
            self.log(T("该任务不属于独立单项（城中漫游只在每日任务的奖励领取中执行）。"), "warn")
            return
        plan = self._single_plan(item)
        if not enabled_items(plan):
            self.log(T("该单项任务没有启用（请到每日任务页勾选对应项目）。"), "warn")
            return
        if item in ("auto.vine", "auto.coffee"):
            cfg = plan.get("vine" if item == "auto.vine" else "coffee") or {}
            if int(cfg.get("runs", 1) or 0) <= 0:
                label = T("红藤秘弈局数" if item == "auto.vine" else "咖啡工坊营业次数")
                self.log(T("{label}为 0，未执行，也不会启动或操作游戏。", label=label), "info")
                return
        self._start_plan(plan, T(ITEM_TITLES.get(item, item)))

    def close_game_process(self):
        """关闭游戏窗口（WM_CLOSE），不强制杀进程。"""
        g = self.ensure_game()
        if not g or not g.alive:
            return True
        try:
            ctypes.windll.user32.PostMessageW(int(g.hwnd), 0x0010, 0, 0)
            return True
        except Exception as e:  # noqa: BLE001
            self.log(f"发送关闭游戏请求失败：{e}", "warn")
            return False

    def do_launch_game(self):
        def task():
            from tasks import launch
            ok = bool(launch.launch_game_via_task(self._log_any))
            return ok
        if self.busy:
            self.log("上一个任务还在跑", "warn")
            return
        self.run_bg("启动游戏", task)

    def do_selftest(self):
        g = self._game()
        if not g:
            return

        def task():
            from sc.actions import Actions
            from sc.screens import detect
            a = Actions(g)
            x, y, w, h = g.client()
            self.log(f"窗口 {w}×{h} @ ({x},{y})  管理员={is_admin()}")
            f = g.frame()
            self.log(f"截图 {f.shape} mean={f.mean():.1f}")
            hits = a.texts(f)
            self.log(f"OCR {len(hits)} 条")
            for hit in hits[:10]:
                self.log(f"  {hit.score:.2f} {hit.text!r} @ {hit.box}")
            self.log(f"画面识别：{detect(g, f)}")

        self.run_bg("环境自检", task)

    def do_back_world(self):
        g = self._game()
        if not g:
            return

        def task():
            from sc.uikit import UiKit
            ok = UiKit(g, log=self._log_any).ensure_world()
            self.log("已回到游戏世界" if ok else "没能回到游戏世界（看日志）", "ok" if ok else "warn")

        self.run_bg("回世界", task)

    def do_menu(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("回主菜单需要管理员权限（游戏以管理员运行），正在请求提权", "warn")
            self.elevate()
            return

        def task():
            from sc.actions import Actions
            from tasks.daily import ensure_menu
            ok = ensure_menu(Actions(g))
            self.log("已回到主菜单" if ok else "没能回到主菜单", "ok" if ok else "warn")

        self.run_bg("回主菜单", task)

    def do_shot(self):
        g = self._game()
        if not g:
            return
        p = g.save(time.strftime("shot_%H%M%S"))
        self.log(f"已保存 {p}", "ok")

    def do_ocr(self):
        g = self._game()
        if not g:
            return

        def task():
            from sc.actions import Actions
            for hit in Actions(g).texts():
                self.log(f"  {hit.score:.2f} {hit.text!r} @ {hit.box}")

        self.run_bg("OCR", task)

    def do_teleport(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("地图传送需要管理员权限，正在请求提权", "warn")
            self.elevate()
            return
        name = self.ed_tp.text().strip() if hasattr(self, "ed_tp") else ""
        name = name or None

        def task():
            from sc.live import Live
            from tasks.teleport import MapTeleport
            res = MapTeleport(Live(game=g), log=self._log_any).teleport(name=name, index=0)
            self.log(f"地图传送{'成功' if res.get('ok') else '失败'}："
                     f"{res.get('name') or ''} {str(res.get('text', ''))[:80]}",
                     "ok" if res.get("ok") else "warn")

        self.run_bg("地图传送", task)

    def do_record_route(self):
        g = self._game()
        if not g:
            return
        from sc.macro import Recorder

        def task():
            rec = Recorder()
            rec.record(duration=900)
            p = rec.save()
            self.log(f"路线已保存：{p}", "ok")

        self.run_bg("录制路线", task)

    def do_play_route(self):
        if not is_admin():
            self.log("回放路线需要管理员权限（游戏以管理员运行），正在请求提权", "warn")
            self.elevate()
            return
        from sc import macro
        path = macro.latest()
        if not path:
            self.log("records/ 里还没有录制的路线", "warn")
            return
        self.log(f"回放 {os.path.basename(path)}")
        self.run_bg("回放路线", lambda: macro.play(macro.load(path)))

    def open_logs(self):
        os.startfile(os.path.join(ROOT, "logs"))

    def elevate(self):
        if getattr(sys, "frozen", False):
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            params = " ".join(f'"{a}"' for a in sys.argv)
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, ROOT, 1)
        if r > 32:
            QTimer.singleShot(400, self.close)

    # ------------------------------------------------------------ settings handlers
    def on_combat_mode(self, s: str):
        ok = str(s).startswith("OK:")
        val = str(s)[3:] if ok else str(s)
        if hasattr(self, "lbl_combat_mode"):
            self.lbl_combat_mode.setText("战斗模式：" + (val or "未知"))
            self._combat_role = "green" if ok else "amber"
            self._style_role(self.lbl_combat_mode, self._combat_role, "font-size:12px;")

    def on_minimize(self, on: bool):
        self.cfg["ui"]["auto_minimize"] = bool(on)
        config.save(self.cfg)

    def on_language(self):
        pref = "auto"
        if hasattr(self, "cb_language"):
            pref = str(self.cb_language.currentData() or "auto")
        self.cfg.setdefault("ui", {})["language"] = pref
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log("保存语言设置失败：" + str(e), "warn")
        self.log("界面语言已保存，重启助手后生效。 / Interface language saved. Restart the assistant to apply.", "ok")
        if hasattr(self, "status"):
            self.status.setText("重启后生效 / Restart to apply")

    def on_preview_ms(self):
        try:
            ms = max(300, int(self.ed_preview.text()))
        except ValueError:
            return
        self.cfg["ui"]["preview_ms"] = ms
        config.save(self.cfg)
        self.t_preview.start(ms)

    def on_sched(self, on: bool):
        d = self.cfg.setdefault("daily", {})
        d["schedule"] = {"enabled": bool(on),
                         "time": self.time_edit.time().toString("HH:mm")}
        config.save(self.cfg)

    def toggle_max(self):
        # Native Snap/maximize gestures update the real Qt state and _maxed is
        # synchronized in changeEvent; never consult a stale private flag here.
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self._maxed = bool(self.isMaximized())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F5:
            self.do_daily()
        elif e.key() == Qt.Key_F6:
            self.do_dry()
        elif e.key() == Qt.Key_F8:
            self.request_stop("F8")
        else:
            super().keyPressEvent(e)


def traceback_text() -> str:
    import traceback
    return traceback.format_exc()


def main():
    w32.set_dpi_aware()
    _pref = ((config.load().get("ui") or {}).get("language") or "auto")
    i18n.set_language(i18n.resolve_language(_pref))
    for d in ("logs", "shots"):
        try:
            os.makedirs(os.path.join(ROOT, d), exist_ok=True)
        except Exception:
            pass
    if web_ui_pages():
        try:
            from gui.web_host import register_web_scheme
            register_web_scheme()
        except Exception:
            pass
    app = QApplication(sys.argv)
    qt_theme.apply_app_palette(app, ((config.load().get("ui") or {}).get("theme")))
    app.setFont(QFont("Microsoft YaHei UI", 9))
    try:
        icon_path = os.path.join(ASSETS, "app.ico")
        if os.path.exists(icon_path):
            app.setWindowIcon(QIcon(icon_path))
    except Exception:
        pass
    win = MainWindow()
    page = None
    if "--page" in sys.argv:
        try:
            page = int(sys.argv[sys.argv.index("--page") + 1])
        except Exception:
            page = None
    win.show()
    if page is not None:
        QTimer.singleShot(400, lambda: win.goto(page))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
