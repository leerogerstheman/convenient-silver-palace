"""Convenient Silver Palace (CSP) - PySide6 界面（参考 StarRailAssistant 的风格）。

启动: gui.bat（会请求管理员权限）。CSP 是 PC 版《白银之城》的每日任务与采集助手。
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QObject, QPoint, QPointF, QSize, Qt, QTimer, Signal  # noqa: E402
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QImage, QLinearGradient,  # noqa: E402
                           QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,  # noqa: E402
                               QFileDialog, QFrame, QGraphicsDropShadowEffect,
                               QGraphicsEllipseItem, QGraphicsPathItem, QGraphicsScene,
                               QGraphicsView, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMainWindow, QMenu, QPlainTextEdit, QPushButton,
                               QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
                               QSystemTrayIcon, QTableWidget, QTableWidgetItem, QTimeEdit,
                               QVBoxLayout, QWidget)

from sc import config, i18n, logbus, w32  # noqa: E402
from sc.game import Game  # noqa: E402
from sc.i18n import tr as T  # noqa: E402
from gui.qt_i18n import localize_widget_tree  # noqa: E402

ASSETS = os.path.join(ROOT, "gui", "assets")
CHECK_ICON = os.path.join(ASSETS, "check.png").replace("\\", "/")
CHEVRON_ICON = os.path.join(ASSETS, "chevron.png").replace("\\", "/")
GOLD = "#C8A25A"
GREEN = "#6FCF97"
RED = "#EB5757"
AMBER = "#F2C94C"
TEXT = "#E8E6E1"
MUTED = "#8A94A6"

QSS = f"""
* {{ font-family: "Microsoft YaHei UI"; color: {TEXT}; }}
QWidget#Root {{ background: transparent; }}
QFrame#Sidebar {{ background: rgba(12, 15, 20, 0.72); border-radius: 14px; }}
QFrame#Card {{
    background: rgba(22, 27, 34, 0.82);
    border: 1px solid rgba(200, 162, 90, 0.18);
    border-radius: 12px;
}}
QFrame#Card:hover {{ border: 1px solid rgba(200, 162, 90, 0.45); }}
QFrame#ToolTile {{
    background: rgba(255, 255, 255, 0.025);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 10px;
}}
QLabel#H1 {{ font-size: 20px; font-weight: 600; letter-spacing: 1px; }}
QLabel#H2 {{ font-size: 14px; font-weight: 600; color: {GOLD}; }}
QLabel#Muted {{ color: #AEB7C7; font-size: 13px; }}
QLabel#StepName {{ font-size: 14px; font-weight: 600; color: {TEXT}; }}
QLabel#Body {{ font-size: 13px; color: #D7DCE5; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLabel#Big {{ font-size: 18px; font-weight: 600; }}
QPushButton {{
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 9px; padding: 9px 14px; font-size: 13px;
}}
QPushButton:hover {{ background: rgba(255, 255, 255, 0.12); border-color: rgba(200,162,90,0.5); }}
QPushButton:pressed {{ background: rgba(200, 162, 90, 0.25); }}
QPushButton:disabled {{ color: #5b6472; background: rgba(255,255,255,0.03); }}
QPushButton#Primary {{ background: {GOLD}; color: #17140d; font-weight: 700; border: none; }}
QPushButton#Primary:hover {{ background: #dcb96f; }}
QPushButton#Ghost {{ background: transparent; border: none; color: {MUTED}; padding: 6px 10px; }}
QPushButton#Ghost:hover {{ color: {TEXT}; background: rgba(255,255,255,0.06); }}
QPushButton#Nav {{
    text-align: left; padding: 11px 14px; border-radius: 10px;
    background: transparent; border: none; color: {MUTED}; font-size: 13px;
}}
QPushButton#Nav:hover {{ background: rgba(255,255,255,0.07); color: {TEXT}; }}
QPushButton#Nav:checked {{
    background: rgba(200, 162, 90, 0.18); color: {GOLD};
    border-left: 3px solid {GOLD}; font-weight: 600;
}}
QCheckBox {{ spacing: 8px; font-size: 14px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 4px;
    border: 1px solid rgba(255,255,255,0.38); background: rgba(0,0,0,0.35); }}
QCheckBox::indicator:hover {{ border-color: {GOLD}; }}
QCheckBox::indicator:checked {{ background: {GOLD}; border-color: {GOLD};
    image: url("{CHECK_ICON}"); }}
QCheckBox:disabled {{ color: #7b8494; }}
QPlainTextEdit {{
    background: rgba(6, 8, 11, 0.85); border: 1px solid rgba(255,255,255,0.06);
    border-radius: 10px; padding: 8px; font-family: Consolas; font-size: 12px;
}}
QLineEdit, QTimeEdit {{
    background: rgba(0,0,0,0.35); border: 1px solid rgba(255,255,255,0.12);
    border-radius: 8px; padding: 6px 10px; font-size: 13px;
}}
QTimeEdit::up-button, QTimeEdit::down-button {{ width: 0px; border: none; height: 0px; }}
QTimeEdit::drop-down {{ width: 0px; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.15); border-radius: 4px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QComboBox, QSpinBox {{
    background: rgba(0, 0, 0, 0.35); border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px; padding: 5px 10px; font-size: 13px; min-height: 20px;
}}
QComboBox:hover, QSpinBox:hover {{ border-color: rgba(200, 162, 90, 0.55); }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{CHEVRON_ICON}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: #14181f; border: 1px solid rgba(200, 162, 90, 0.35);
    selection-background-color: rgba(200, 162, 90, 0.28); outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}
QTableWidget {{
    background: rgba(6, 8, 11, 0.55); border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 8px; gridline-color: rgba(255, 255, 255, 0.04); font-size: 12px;
    selection-background-color: rgba(200, 162, 90, 0.22); selection-color: {TEXT};
}}
QTableWidget::item {{ padding: 3px 6px; border: none; }}
QHeaderView::section {{
    background: rgba(255, 255, 255, 0.045); color: {MUTED}; border: none;
    padding: 5px 6px; font-size: 12px; font-weight: 600;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}
"""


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


class Bridge(QObject):
    log = Signal(str, str)
    busy = Signal(bool)
    frame = Signal(object)
    restore = Signal()
    gacha = Signal()
    todo = Signal(object)
    combat_mode = Signal(str)
    stopped = Signal(str)
    status = Signal(object)


class StatCard(QFrame):
    def __init__(self, title: str, value: str = "—", accent: str = GOLD, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(92)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("Muted")
        self.val = QLabel(value)
        self.val.setObjectName("Big")
        self.val.setStyleSheet(f"color: {accent};")
        self.sub = QLabel("")
        self.sub.setObjectName("Muted")
        lay.addWidget(t)
        lay.addWidget(self.val)
        lay.addWidget(self.sub)

    def set(self, value: str, sub: str = "", accent: str | None = None):
        self.val.setText(value)
        if accent:
            self.val.setStyleSheet(f"color: {accent};")
        self.sub.setText(sub)


class GachaChart(QWidget):
    """Starward 风格出金记录图：每位五星一根横条，长度 = 距上次五星的抽数；虚线为平均。"""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.items = []   # 最新在前
        self.avg = 0.0

    def set_data(self, items, avg):
        self.items = list(items or [])
        self.avg = float(avg or 0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self.items:
            p.setPen(QColor(MUTED))
            p.setFont(QFont("Microsoft YaHei UI", 10))
            p.drawText(self.rect(), Qt.AlignCenter, T("还没有金色记录（名字颜色为金色才算 5★）"))
            p.end()
            return
        items = self.items[:12]
        max_n = max([it.get("since", 1) for it in items] + [int(self.avg or 0), 1])
        left, right = 148, 74
        top, bottom = 6, 26
        n = len(items)
        row_h = max(16, min(36, (h - top - bottom) / n))
        bar_x = left
        bar_w = max(40, w - left - right)
        rows_bottom = top + row_h * n
        if self.avg:
            ax = bar_x + bar_w * (self.avg / max_n)
            pen = QPen(QColor(200, 162, 90, 120))
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(int(ax), top - 2, int(ax), int(rows_bottom))
            p.setPen(QColor(MUTED))
            p.setFont(QFont("Microsoft YaHei UI", 8))
            p.drawText(int(ax) - 30, int(rows_bottom + 6), 60, 16, Qt.AlignCenter,
                       T("均 {n}", n=f"{self.avg:.0f}"))
        gold_top, gold_bot = QColor("#8a6a2f"), QColor("#E0B85C")
        for i, it in enumerate(items):
            y = top + i * row_h
            p.setPen(QColor(TEXT))
            p.setFont(QFont("Microsoft YaHei UI", 9))
            p.drawText(6, int(y), left - 14, int(row_h), Qt.AlignVCenter | Qt.AlignLeft,
                       str(it.get("name", ""))[:10])
            bw = max(6, bar_w * (it.get("since", 0) / max_n))
            g = QLinearGradient(bar_x, 0, bar_x + bw, 0)
            g.setColorAt(0, gold_top)
            g.setColorAt(1, gold_bot)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            bh = max(10, int(row_h - 10))
            p.drawRoundedRect(int(bar_x), int(y + (row_h - bh) / 2), int(bw), bh, 4, 4)
            p.setPen(QColor(TEXT))
            p.setFont(QFont("Microsoft YaHei UI", 8))
            p.drawText(int(bar_x + bw + 6), int(y), 70, int(row_h),
                       Qt.AlignVCenter | Qt.AlignLeft,
                       T("抽 {n}", n=it.get("since", 0)))
        p.end()


class TitleBar(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__(win)
        self.win = win
        self._drag = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 10, 12, 6)
        dot = QLabel("◆")
        dot.setStyleSheet(f"color: {GOLD}; font-size: 14px;")
        self.title = QLabel("CSP · CONVENIENT SILVER PALACE")
        self.title.setObjectName("H2")
        lay.addWidget(dot)
        lay.addSpacing(6)
        lay.addWidget(self.title)
        lay.addStretch(1)
        for text, fn in [("—", self.win.showMinimized),
                         ("□", self.win.toggle_max),
                         ("✕", self.win.close)]:
            b = QPushButton(text)
            b.setObjectName("Ghost")
            b.setFixedSize(30, 26)
            b.clicked.connect(fn)
            lay.addWidget(b)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.win.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.win.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(T("Convenient Silver Palace · 每日助手"))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(1280, 840)
        self.setMinimumSize(1040, 680)
        self._status_running = False

        self.cfg = config.load()
        self.game: Game | None = None
        self.busy = False
        self._photo = None
        self._maxed = False
        self._last_run = "—"
        self._bg = QPixmap(os.path.join(ASSETS, "bg.png"))
        self._last_sched = ""

        self.bridge = Bridge()
        self.bridge.log.connect(self.on_log)
        self.bridge.busy.connect(self.on_busy)
        self.bridge.frame.connect(self.on_frame)
        self.bridge.restore.connect(self.restore_window)
        self.bridge.gacha.connect(self.refresh_gacha)
        self.bridge.todo.connect(self.on_todo_data)
        self.bridge.combat_mode.connect(self.on_combat_mode)
        self.bridge.stopped.connect(self.on_hotkey_stop)
        self.bridge.status.connect(self.on_status)

        self._build()
        # NOTE: tests set SP_GUI_TEST=1 to suppress timers/hotkey/auto-cleanup;
        # production windows always start the background status poll below.
        self._make_tray()
        # Static widget text is written in Chinese and translated once here.
        localize_widget_tree(self)
        # The plan summary was composed before step labels were localized.
        self._update_plan_summary()
        self._timers()
        self._start_hotkey()
        if os.environ.get("SP_GUI_TEST") != "1":
            self.tick_status()
        self.log(T("界面就绪 · F5 每日流程 · F6 干跑分析 · F8 停止任务"), "ok")
        if os.environ.get("SP_NO_HOTKEY") != "1" and os.environ.get("SP_GUI_TEST") != "1":
            try:
                from sc.shots_cleanup import auto_cleanup
                auto_cleanup(cfg=self.cfg, log=self._log_any)
            except Exception as e:  # noqa: BLE001
                self.log(f"截图自动清理失败：{e}", "warn")

    def _start_hotkey(self):
        """注册全局 F8（窗口最小化/后台也生效），回调只设置停止开关并发信号。"""
        if os.environ.get("SP_NO_HOTKEY") == "1":
            return
        try:
            from sc import hotkey, stop as _stop

            def cb():
                _stop.request("F8")
                self.bridge.stopped.emit("F8")

            ok = hotkey.start_f8(
                cb,
                on_error=lambda e: self.bridge.log.emit(
                    f"全局 F8 注册失败（可能被其它程序占用，err={e}）；仍可用窗口内 F8/停止按钮",
                    "warn"))
            if not ok:
                pass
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
            menu = QMenu()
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

    # ------------------------------------------------------------ paint
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 16, 16)
        p.setClipPath(path)
        if not self._bg.isNull():
            scaled = self._bg.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                     Qt.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            p.drawPixmap(x, y, scaled)
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0, QColor(8, 10, 14, 205))
        g.setColorAt(1, QColor(6, 8, 11, 245))
        p.fillPath(path, g)
        p.setPen(QColor(200, 162, 90, 55))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 16, 16)

    # ------------------------------------------------------------ UI
    def _build(self):
        root = QWidget(self)
        root.setObjectName("Root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 8, 10, 10)
        outer.setSpacing(6)

        outer.addWidget(TitleBar(self))

        body = QHBoxLayout()
        body.setSpacing(12)
        outer.addLayout(body, 1)

        body.addWidget(self._sidebar(), 0)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.stack.addWidget(self._page_overview())
        self.stack.addWidget(self._page_daily())
        self.stack.addWidget(self._page_todo())
        self.stack.addWidget(self._page_gacha())
        self.stack.addWidget(self._page_tools())
        self.stack.addWidget(self._page_map())
        self.stack.addWidget(self._page_log())
        self.stack.addWidget(self._page_settings())

        self.status = QLabel("就绪")
        self.status.setObjectName("Muted")
        self.status.setContentsMargins(24, 2, 0, 0)
        outer.addWidget(self.status)

        self.setCentralWidget(root)

    def _sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(196)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(10, 16, 10, 14)
        lay.setSpacing(4)

        logo = QLabel("CSP")
        logo.setStyleSheet(f"color:{GOLD}; font-size:24px; font-weight:800;")
        sub = QLabel("CONVENIENT SILVER\nPALACE")
        sub.setObjectName("Muted")
        sub.setStyleSheet("font-size:10px; letter-spacing:2px;")
        lay.addWidget(logo)
        lay.addWidget(sub)
        lay.addSpacing(18)

        self.nav_btns = []
        for i, (name, icon) in enumerate([("概览", "◈"), ("每日", "◇"), ("任务", "☑"), ("抽卡", "✦"),
                                          ("工具", "⛭"), ("地图", "❖"), ("日志", "☰"), ("设置", "⚙")]):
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
        self.lbl_admin.setStyleSheet(f"color:{AMBER}; font-size:11px;")
        lay.addWidget(self.lbl_admin)
        self.btn_admin = QPushButton("以管理员重启")
        self.btn_admin.setObjectName("Ghost")
        self.btn_admin.clicked.connect(self.elevate)
        lay.addWidget(self.btn_admin)
        ver = QLabel("v0.1 Beta · Python + Qt")
        ver.setObjectName("Muted")
        ver.setStyleSheet("font-size:10px;")
        lay.addWidget(ver)
        return side

    def goto(self, idx: int):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self.nav_btns):
            b.setChecked(i == idx)
        if idx == 5 and not self._map_ready:
            self.refresh_map()
        if idx == 3:
            self.refresh_gacha()

    def _card(self, title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        f = QFrame()
        f.setObjectName("Card")
        lay = QVBoxLayout(f)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        if title:
            t = QLabel(title)
            t.setObjectName("H2")
            lay.addWidget(t)
        return f, lay

    def _scroll_page(self, inner: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }")
        area.setWidget(inner)
        return area

    # ------------------------------------------------------------ pages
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
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(560, 300)
        self.preview.setStyleSheet(
            "background: rgba(0,0,0,0.45); border-radius: 10px; color:#5b6472;")
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        pl.addWidget(self.preview, 1)
        body.addWidget(prev_card, 3)

        right = QVBoxLayout()
        right.setSpacing(12)

        act_card, al = self._card("快捷操作")
        self.btn_launch = QPushButton("⏻  启动游戏（计划任务，免 UAC）")
        self.btn_launch.clicked.connect(self.do_launch_game)
        self.btn_onekey = QPushButton("⚡  一键：启动 → 进世界 → 每日流程")
        self.btn_onekey.setObjectName("Primary")
        self.btn_onekey.clicked.connect(self.do_onekey)
        self.btn_daily = QPushButton("▶  立即执行每日流程")
        self.btn_daily.setObjectName("Primary")
        self.btn_daily.clicked.connect(self.do_daily)
        self.btn_dry = QPushButton("◇  干跑分析（不点击）")
        self.btn_dry.clicked.connect(self.do_dry)
        self.btn_check = QPushButton("◈  环境自检")
        self.btn_check.clicked.connect(self.do_selftest)
        self.btn_stop = QPushButton("■  停止当前任务（F8）")
        self.btn_stop.setMinimumHeight(38)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda _=False: self.request_stop("停止按钮"))
        for b in (self.btn_launch, self.btn_onekey, self.btn_daily, self.btn_dry,
                  self.btn_check, self.btn_stop):
            b.setMinimumHeight(38)
            al.addWidget(b)
        right.addWidget(act_card)

        tip_card, tl = self._card("提示")
        tip = QLabel("游戏以管理员运行，点击需要管理员权限。\n"
                     "首次使用建议先「干跑分析」确认识别正确。\n"
                     "「启动游戏」走已注册的计划任务（SilverPalaceAutoLaunch），"
                     "首次需运行 python main.py launch 注册一次。")
        tip.setObjectName("Muted")
        tip.setWordWrap(True)
        tl.addWidget(tip)
        right.addWidget(tip_card)
        right.addStretch(1)
        body.addLayout(right, 2)
        return w

    def _page_daily(self) -> QWidget:
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)

        head_card, hl = self._card("每日执行计划")
        intro = QLabel(
            "在这里勾选今天要执行的项目。点「开始每日」只执行已勾选的日常步骤和采集路线；"
            "想只按预设路线采集，点路线区的「只运行选中的采集路线」。程序不会购买、充值、分解或出售。")
        intro.setObjectName("Body")
        intro.setWordWrap(True)
        hl.addWidget(intro)
        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.lbl_plan_summary = QLabel("")
        self.lbl_plan_summary.setObjectName("Body")
        self.lbl_plan_summary.setWordWrap(True)
        srow.addWidget(self.lbl_plan_summary, 1)
        self.btn_steps_all = QPushButton("全选步骤")
        self.btn_steps_all.clicked.connect(lambda: self._set_all_steps(True))
        self.btn_steps_none = QPushButton("清空步骤")
        self.btn_steps_none.clicked.connect(lambda: self._set_all_steps(False))
        srow.addWidget(self.btn_steps_all)
        srow.addWidget(self.btn_steps_none)
        hl.addLayout(srow)
        v.addWidget(head_card)

        steps_card, sl = self._card("① 日常步骤（可多选）")
        items = [
            ("mail", "领取邮件", "打开邮件页并点「领取全部」。"),
            ("signin", "每日签到", "城中大事 → 开幕签到 → 领取；当前版本开幕签到已结束时自动改领十四日推演。"),
            ("fourteen", "十四日推演签到", "城中大事 → 十四日推演 → 领取。"),
            ("events", "城中大事补领（实验）", "逐个活动页尝试领取；默认关闭，未完整验证。"),
            ("gift", "送礼", "今日待办有送礼任务时送 1 次；角色用同谋上次档案，礼物规则见下方。"),
            ("store", "商店（只看不买）", "打开商店后退出，不进行任何购买。"),
            ("roaming", "城中漫游 · 领取已完成任务", "只领已完成任务奖励与活跃档位礼包，不点「前往」。"),
            ("roaming_auto", "城中漫游 · 快速冲 100", "执行房产证券/送礼/绝技等任务，达到 100 活跃即停；会消耗精力和 1 份礼物。"),
            ("estate", "地产收益", "领取城市地产当前可领取的收益。"),
            ("detective", "侦探行令", "领取行录、纪事中可领取的奖励。"),
            ("gacha", "破幕（抽卡）记录录入", "逐页 OCR 4 个卡池并写入本地记录，约 4 分钟；默认关闭。"),
        ]
        self.step_boxes = {}
        for key, name, desc in items:
            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 3, 0, 3)
            row.setSpacing(14)
            box = QCheckBox(name)
            box.setMinimumWidth(255)
            box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
            box.setChecked(bool(self.cfg["steps"].get(key, True)))
            box.toggled.connect(lambda on, k=key: self.on_step(k, on))
            cap = QLabel(desc)
            cap.setObjectName("Muted")
            cap.setWordWrap(True)
            cap.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            row.addWidget(box, 0, Qt.AlignTop)
            row.addWidget(cap, 1)
            sl.addWidget(row_w)
            self.step_boxes[key] = box
        v.addWidget(steps_card)

        # ---- 送礼偏好（角色走同谋上次档案）
        gp = self.cfg.get("gift_pref", {}) or {}
        pref_card, pl = self._card("送礼偏好（角色走「同谋」上次查看的档案）")
        prow = QHBoxLayout()
        prow.setSpacing(8)
        prow.addWidget(QLabel("礼物"))
        self.cb_gift_mode = QComboBox()
        self.cb_gift_mode.addItem("最低默契（默认 ≤400）", "lowest")
        self.cb_gift_mode.addItem("优先指定礼物（找不到→最低默契）", "prefer")
        self.cb_gift_mode.addItem("只送指定礼物（找不到→跳过不送）", "only")
        idx = self.cb_gift_mode.findData(gp.get("mode", "lowest"))
        self.cb_gift_mode.setCurrentIndex(idx if idx >= 0 else 0)
        prow.addWidget(self.cb_gift_mode)
        self.ed_gift_pref = QLineEdit(str(gp.get("preferred", "") or ""))
        self.ed_gift_pref.setPlaceholderText("指定礼物名，如 永生花束（优先/只送模式生效）")
        prow.addWidget(self.ed_gift_pref, 1)
        pl.addLayout(prow)
        ghint = QLabel("默认自动选默契增量最低且不超过 400 的可用礼物，避免 +1000 的特殊礼；"
                       "「优先指定」或「只送指定」模式下，明确指定的礼物允许超过 400 默契。")
        ghint.setObjectName("Muted")
        ghint.setWordWrap(True)
        pl.addWidget(ghint)
        self.cb_gift_mode.currentIndexChanged.connect(lambda _i=0: self.on_gift_pref())
        self.ed_gift_pref.editingFinished.connect(self.on_gift_pref)
        v.addWidget(pref_card)

        # ---- 采集路线预设
        from sc import routelib
        routes = routelib.list_routes()
        route_card, rl = self._card("② 采集路线（预设 · 可多选）")
        rhint = QLabel(
            "路线由网站点位筛选 + 一次实机录制生成。勾选后按预设顺序自动传送到图钉、"
            "走到采集点并按 F 拾取；不是按网站坐标猜直线。")
        rhint.setObjectName("Muted")
        rhint.setWordWrap(True)
        rl.addWidget(rhint)
        self.route_boxes = {}
        ui_lang = i18n.LANG
        for r in routes:
            rid = str(r.get("id", ""))
            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 3, 0, 3)
            row.setSpacing(14)
            box = QCheckBox(routelib.route_name(r, ui_lang))
            box.setMinimumWidth(255)
            box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
            recorded = bool(r.get("recorded"))
            box.setChecked(bool((self.cfg.get("routes") or {}).get(rid, False)) and recorded)
            box.setEnabled(recorded)
            if not recorded:
                box.setToolTip("站点数据草稿：还需要在游戏中录制一次才能运行。")
            box.toggled.connect(lambda on, k=rid: self.on_route_toggle(k, on))
            cap = QLabel(
                f"{T('材料')}：{routelib.route_material(r, ui_lang)} · "
                f"{T('区域')}：{routelib.route_region(r, ui_lang)} · "
                f"{routelib.route_summary(r, ui_lang)}")
            cap.setObjectName("Muted")
            cap.setWordWrap(True)
            cap.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            row.addWidget(box, 0, Qt.AlignTop)
            row.addWidget(cap, 1)
            rl.addWidget(row_w)
            self.route_boxes[rid] = box
        if not routes:
            empty = QLabel("还没有路线预设。可用命令行 route-plan / route-record 生成 routes/*.json。")
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            rl.addWidget(empty)
        rrow = QHBoxLayout()
        rrow.setSpacing(8)
        self.btn_routes_run = QPushButton("▶  只运行选中的采集路线")
        self.btn_routes_run.setObjectName("Primary")
        self.btn_routes_run.setMinimumHeight(38)
        self.btn_routes_run.clicked.connect(self.do_routes_only)
        self.btn_routes_run.setEnabled(bool(routes))
        rrow.addWidget(self.btn_routes_run)
        r_hint = QLabel("也可以在「开始每日」时连同已勾选的日常步骤一起执行。")
        r_hint.setObjectName("Muted")
        r_hint.setWordWrap(True)
        rrow.addWidget(r_hint, 1)
        rl.addLayout(rrow)
        v.addWidget(route_card)

        run_card, rl2 = self._card("③ 运行")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn_run = QPushButton("▶  开始每日（按勾选）")
        self.btn_run.setObjectName("Primary")
        self.btn_run.setMinimumHeight(40)
        self.btn_run.clicked.connect(self.do_daily)
        self.btn_run2 = QPushButton("干跑（不操作）")
        self.btn_run2.setMinimumHeight(40)
        self.btn_run2.clicked.connect(self.do_dry)
        self.btn_fast100 = QPushButton("只冲100（最快）")
        self.btn_fast100.setMinimumHeight(40)
        self.btn_fast100.setToolTip("不按上方勾选，直接执行城中漫游冲 100：达到 100 活跃即停，会消耗资源。")
        self.btn_fast100.clicked.connect(self.do_fast100)
        row.addWidget(self.btn_run, 2)
        row.addWidget(self.btn_run2, 1)
        row.addWidget(self.btn_fast100, 1)
        rl2.addLayout(row)
        run_hint = QLabel("开始每日 = 已勾选的日常步骤 → 已勾选的采集路线。")
        run_hint.setObjectName("Muted")
        run_hint.setWordWrap(True)
        rl2.addWidget(run_hint)

        sched = QHBoxLayout()
        self.chk_sched = QCheckBox("每天定时执行")
        self.chk_sched.setChecked(bool(self.cfg["schedule"]["enabled"]))
        self.chk_sched.toggled.connect(self.on_sched)
        self.time_edit = QTimeEdit()
        hh, mm = (self.cfg["schedule"]["time"].split(":") + ["0"])[:2]
        from PySide6.QtCore import QTime
        self.time_edit.setTime(QTime(int(hh), int(mm)))
        self.time_edit.timeChanged.connect(lambda _: self.on_sched(self.chk_sched.isChecked()))
        self.time_edit.setDisplayFormat("HH:mm")
        sched.addWidget(self.chk_sched)
        sched.addWidget(self.time_edit)
        sched.addStretch(1)
        rl2.addLayout(sched)
        v.addWidget(run_card)

        note_card, nl = self._card("说明")
        note = QLabel(
            "· 勾选结果会保存，下次打开仍保留；只执行勾选的项目。\n"
            "· 干跑只做识别与计划分析，不点击、不移动；会验证已选路线文件但不会进入游戏执行。\n"
            "· 运行日志、截图和 report_*.md 报告保存在 logs/ 与 shots/。")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        nl.addWidget(note)
        v.addWidget(note_card)
        v.addStretch(1)
        self._update_plan_summary()
        return self._scroll_page(inner)

    def _table(self, headers, stretch_col: int = -1) -> QTableWidget:
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setFocusPolicy(Qt.NoFocus)
        t.setShowGrid(False)
        hh = t.horizontalHeader()
        for i in range(len(headers)):
            hh.setSectionResizeMode(i, QHeaderView.Stretch if i == stretch_col
                                    else QHeaderView.ResizeToContents)
        hh.setHighlightSections(False)
        return t

    # ------------------------------------------------------------ 待办页
    def _page_todo(self) -> QWidget:
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(10)

        intro_card, il = self._card("任务页 · 查看今日任务与单独执行")
        intro = QLabel(
            "① 只读查询：打开游戏里的「待办事项 → 城中漫游」，把今日任务、进度、奖励读成表格。"
            "它只是看板，不会替你完成这些任务，也不会点「领取 / 前往」。\n"
            "② 单独执行：下面的历练、地产、侦探按钮，点哪个就立刻操作哪个。"
            "想按顺序跑多项，或每天自动跑，请回「每日」页勾选。")
        intro.setObjectName("Body")
        intro.setWordWrap(True)
        il.addWidget(intro)
        v.addWidget(intro_card)

        # ---- ① 城中漫游 今日待办（只读）
        card, cl = self._card("① 查看游戏内今日待办（只读）")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn_todo = QPushButton("⟳  读取今日待办（只读）")
        self.btn_todo.setObjectName("Primary")
        self.btn_todo.clicked.connect(self.do_todo_read)
        row.addWidget(self.btn_todo)
        self.lbl_todo = QLabel(
            "点按钮后打开 待办事项 → 城中漫游 并 OCR 任务列表；只读，不会点「领取 / 前往」。")
        self.lbl_todo.setObjectName("Muted")
        self.lbl_todo.setWordWrap(True)
        row.addWidget(self.lbl_todo, 1)
        cl.addLayout(row)
        self.todo_table = self._table(["任务", "进度", "奖励", "状态"], stretch_col=0)
        self.todo_table.setMinimumHeight(170)
        cl.addWidget(self.todo_table, 1)
        v.addWidget(card)

        # ---- ② 单独执行
        solo_card, sol = self._card("② 单独执行某项（立即开始）")
        solo_hint = QLabel(
            "以下按钮不使用上面的任务列表，也不受「每日」页勾选影响。"
            "例如「开始历练」会立刻进入历练并按所选配置开打，开始前请确认资源。")
        solo_hint.setObjectName("Muted")
        solo_hint.setWordWrap(True)
        sol.addWidget(solo_hint)
        v.addWidget(solo_card)

        # ---- 历练 刷精力
        card2, cl2 = self._card("单独执行：历练 · 刷精力")
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(QLabel("分类"))
        self.tr_category = QComboBox()
        self.tr_category.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.tr_category.setMinimumContentsLength(8)
        self.tr_category.setMinimumWidth(120)
        self.tr_category.setMaximumWidth(210)
        try:
            from tasks.training import CATEGORIES, DUNGEONS as _DG
            for _cat in CATEGORIES:
                self.tr_category.addItem(T(_cat), _cat)
        except Exception:
            for _cat in ("日常筹备", "潜质探索", "行装整顿", "手法积累"):
                self.tr_category.addItem(T(_cat), _cat)
        row2.addWidget(self.tr_category)
        row2.addSpacing(6)
        row2.addWidget(QLabel("副本"))
        self.tr_kind = QComboBox()
        self.tr_kind.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.tr_kind.setMinimumContentsLength(14)
        self.tr_kind.setMinimumWidth(170)
        self.tr_kind.setMaximumWidth(360)
        row2.addWidget(self.tr_kind, 1)
        row2.addSpacing(6)
        row2.addWidget(QLabel("阶数"))
        self.tr_stage = QComboBox()
        self.tr_stage.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.tr_stage.setMinimumContentsLength(18)
        self.tr_stage.setMaximumWidth(280)
        self.tr_stage.addItem(T("一阶（已实测）"), "一阶")
        self.tr_stage.addItem(T("自动（最高已解锁）"), "auto")
        for _st in ("二阶", "三阶", "四阶", "五阶", "六阶"):
            self.tr_stage.addItem(T(_st) + T("（未实机验证）"), _st)
        row2.addWidget(self.tr_stage)
        cl2.addLayout(row2)
        self._fill_dungeons()
        self.tr_category.currentIndexChanged.connect(lambda _=0: self._fill_dungeons())

        row2b = QHBoxLayout()
        row2b.setSpacing(8)
        row2b.addWidget(QLabel("轮数"))
        self.tr_runs = QSpinBox()
        self.tr_runs.setRange(1, 8)
        self.tr_runs.setValue(1)
        row2b.addWidget(self.tr_runs)
        row2b.addSpacing(8)
        row2b.addWidget(QLabel("领奖"))
        self.tr_reward = QComboBox()
        self.tr_reward.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.tr_reward.setMinimumContentsLength(12)
        self.tr_reward.setMaximumWidth(330)
        self.tr_reward.addItem("单倍 · 扣 30 精力", 30)
        self.tr_reward.addItem("双倍 · 扣 60 精力（2 倍奖励）", 60)
        row2b.addWidget(self.tr_reward)
        row2b.addSpacing(10)
        self.btn_training = QPushButton("▶  单独开始历练")
        self.btn_training.setObjectName("Primary")
        self.btn_training.clicked.connect(self.do_training)
        row2b.addWidget(self.btn_training)
        row2b.addStretch(1)
        cl2.addLayout(row2b)

        row2c = QHBoxLayout()
        row2c.setSpacing(8)
        self.btn_combat_check = QPushButton("检查并开启简化模式+辅助")
        self.btn_combat_check.clicked.connect(self.do_ensure_simple)
        row2c.addWidget(self.btn_combat_check)
        self.lbl_combat_mode = QLabel("战斗模式：默认沿用当前设置（不自动修改）")
        self.lbl_combat_mode.setObjectName("Muted")
        self.lbl_combat_mode.setWordWrap(True)
        row2c.addWidget(self.lbl_combat_mode, 1)
        cl2.addLayout(row2c)
        row2d = QHBoxLayout()
        self.cb_train_auto_settings = QCheckBox(
            "开始前自动检查并开启简化模式+辅助（默认不调整，沿用当前设置）")
        self.cb_train_auto_settings.setChecked(False)
        row2d.addWidget(self.cb_train_auto_settings)
        row2d.addStretch(1)
        cl2.addLayout(row2d)

        hint2 = QLabel(
            "会执行：待办事项 → 历练 → 选择上面的分类/副本/阶数 → 前往 → 快速移动 → "
            "走近光柱按 F → 进入历练 → 自动战斗 → 原地转视角找沙漏并走位领奖（找不到才回退菜单重进）。\n"
            "支持 4 类 20 个普通副本；已实测 实战锻炼·一阶、燃烧实验·一阶，其它副本/阶数待实机验证。"
            "开始前默认不调整游戏战斗设置（沿用当前设置）；需要自动切换简化模式+辅助时，勾选上方选项或点左侧按钮。\n"
            "每次领奖扣 30 精力，双倍扣 60；进入战斗本身不扣。动机分析/资金筹集若没有快速移动会中止并回世界。")
        hint2.setObjectName("Muted")
        hint2.setWordWrap(True)
        cl2.addWidget(hint2)
        v.addWidget(card2)

        # ---- 地产收益 + 侦探行令
        card3, cl3 = self._card("单独执行：地产收益 · 侦探行令")
        row3 = QHBoxLayout()
        row3.setSpacing(8)
        self.btn_estate_now = QPushButton("◈  单独领取地产收益")
        self.btn_estate_now.clicked.connect(self.do_estate_now)
        self.btn_detective_now = QPushButton("✦  单独领取侦探行令")
        self.btn_detective_now.clicked.connect(self.do_detective_now)
        row3.addWidget(self.btn_estate_now)
        row3.addWidget(self.btn_detective_now)
        row3.addStretch(1)
        cl3.addLayout(row3)
        hint3 = QLabel(
            "地产：ESC → 地产（城市地产）→ 点左上「当前可领取」→ 直接到账。\n"
            "侦探行令：行录 + 纪事（当日/本周/本期）逐个点「领取」，不会点「等级购买」。")
        hint3.setObjectName("Muted")
        hint3.setWordWrap(True)
        cl3.addWidget(hint3)
        v.addWidget(card3)

        foot = QLabel("这里不保存勾选，也不排队执行；按哪个按钮就立刻开始。批量或定时执行请回「每日」页。")
        foot.setObjectName("Muted")
        foot.setWordWrap(True)
        v.addWidget(foot)
        v.addStretch(1)
        return self._scroll_page(inner)

    # ------------------------------------------------------------ 抽卡页
    def _page_gacha(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(8)

        head = QVBoxLayout()
        head.setSpacing(2)
        head_row = QHBoxLayout()
        title = QLabel("破幕记录")
        title.setObjectName("H1")
        head_row.addWidget(title)
        head_row.addStretch(1)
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
        head.addLayout(head_row)
        sub = QLabel("抽卡记录 · 本地存档 data/gacha_history.json")
        sub.setObjectName("Muted")
        head.addWidget(sub)
        v.addLayout(head)

        filt = QHBoxLayout()
        filt.setSpacing(6)
        filt.addWidget(QLabel("卡池"))
        self.g_pool = QComboBox()
        self.g_pool.addItem("全部卡池", "all")
        for _b in ("限时剧目", "限时独白", "固定剧目", "固定独白"):
            self.g_pool.addItem(_b, _b)
        filt.addWidget(self.g_pool)
        filt.addSpacing(8)
        filt.addWidget(QLabel("类型"))
        self.g_type = QComboBox()
        self.g_type.addItem("全部类型", "all")
        self.g_type.addItem("角色", "角色")
        self.g_type.addItem("动机", "动机")
        filt.addWidget(self.g_type)
        filt.addSpacing(8)
        filt.addWidget(QLabel("时间"))
        self.g_range = QComboBox()
        self.g_range.addItem("全部时间", "all")
        self.g_range.addItem("近 7 天", "7")
        self.g_range.addItem("近 30 天", "30")
        filt.addWidget(self.g_range)
        for c in (self.g_pool, self.g_type, self.g_range):
            c.currentIndexChanged.connect(lambda _i=0: self.refresh_gacha())
        filt.addStretch(1)
        self.g_lbl_info = QLabel("")
        self.g_lbl_info.setObjectName("Muted")
        filt.addWidget(self.g_lbl_info)
        v.addLayout(filt)

        cards = QHBoxLayout()
        cards.setSpacing(8)
        self.g_total = StatCard("总抽数", "—")
        self.g_five = StatCard("五星（金）", "—", accent="#E0B85C")
        self.g_four = StatCard("四星（紫）", "—", accent="#B58BE0")
        self.g_avg = StatCard("平均出金", "—")
        self.g_pity = StatCard("当前垫抽", "—")
        self.g_chars = StatCard("角色数量", "—", accent=GOLD)
        for c in (self.g_total, self.g_five, self.g_four, self.g_avg, self.g_pity, self.g_chars):
            cards.addWidget(c, 1)
        v.addLayout(cards)

        mid = QHBoxLayout()
        mid.setSpacing(8)
        chart_card, cl = self._card("出金记录（每根条 = 距上次五星的抽数）")
        self.g_chart = GachaChart()
        cl.addWidget(self.g_chart, 1)
        mid.addWidget(chart_card, 3)

        side_card, sl = self._card("高星记录（5★ / 4★）")
        self.g_gold_box = QVBoxLayout()
        self.g_gold_box.setSpacing(6)
        sl.addLayout(self.g_gold_box)
        sl.addStretch(1)
        mid.addWidget(side_card, 2)
        v.addLayout(mid, 3)

        tbl_card, tl = self._card("全部记录")
        self.g_table = self._table(["时间", "类型", "名称", "卡池", "稀有度", "距上次五星"],
                                   stretch_col=2)
        self.g_table.setIconSize(QSize(30, 30))
        self.g_table.verticalHeader().setDefaultSectionSize(36)
        self.g_table.setMinimumHeight(150)
        tl.addWidget(self.g_table)
        foot = QLabel("星级按游戏内名字颜色推断（金 5★ / 紫 4★ / 蓝 3★ / 普通）；"
                      "「垫 N」= 该卡池内距上一次五星已抽 N 发。来源：游戏内「破幕记录」OCR，约 1 小时延迟。"
                      "四/五星图标为官方立绘/官方卡面（来源见 data/gacha_icons.json），仅本地展示，版权归 Elementa/乐元素 所有。")
        foot.setObjectName("Muted")
        foot.setWordWrap(True)
        tl.addWidget(foot)
        v.addWidget(tbl_card, 3)

        self._gacha_ready = True
        self.refresh_gacha()
        return w

    def _gacha_records(self):
        """→ (history, 过滤后的 enrich 记录列表)"""
        from tasks import gacha
        hist = gacha.load_history()
        recs = gacha.enrich(hist.get("records", []))
        pool = self.g_pool.currentData() or "all"
        typ = self.g_type.currentData() or "all"
        rng = self.g_range.currentData() or "all"
        if pool != "all":
            recs = [r for r in recs if r.get("banner") == pool]
        if typ != "all":
            recs = [r for r in recs if r.get("type") == typ]
        if rng != "all":
            from datetime import datetime, timedelta
            days = int(rng)
            cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
            recs = [r for r in recs if (r.get("time") or "") >= cutoff]
        return hist, recs

    def _gacha_pm(self, name, w, h):
        """取记录对应的官方素材并裁成 w×h 缩略图；人物头顶对齐，动机卡面居中。"""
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
        lab = QLabel()
        lab.setFixedSize(size, size)
        lab.setAlignment(Qt.AlignCenter)
        pm = self._gacha_pm(name, size, size)
        if pm is not None:
            lab.setPixmap(pm)
            lab.setStyleSheet(f"border: 1px solid {color}; border-radius: 6px; background: #111;")
        else:
            lab.setText(fallback)
            lab.setStyleSheet(
                f"border: 1px solid {color}; border-radius: 6px; color: {color}; "
                "font-weight: 700; font-size: 11px; background: rgba(255,255,255,0.04);")
        return lab

    def _gacha_rare_row(self, r, size, color, stars):
        """高星记录一行：官方图标 + 名字 + 星级色 + 抽数/时间。"""
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 2, 2, 2)
        row.setSpacing(8)
        name = r.get("name", "")
        row.addWidget(self._gacha_icon_badge(name, size, color, stars[:2]))
        since = r.get("since", "")
        color_since = "#E0B85C" if r.get("color") == "gold" else "#B58BE0"
        lab = QLabel(
            f"<span style='color:{color};font-weight:600'>{name}</span>"
            f"&nbsp;<span style='color:{color_since}'>{stars}</span>"
            f"&nbsp;&nbsp;<span style='color:{color_since}'>{since} {T('抽')}</span><br>"
            f"<span style='color:#8A94A6;font-size:11px'>{r.get('time', '')} · {T(r.get('banner', ''))}</span>")
        lab.setTextFormat(Qt.RichText)
        row.addWidget(lab, 1)
        return w

    def refresh_gacha(self):
        if not getattr(self, "_gacha_ready", False):
            return
        try:
            from tasks import gacha
            hist, recs = self._gacha_records()
        except Exception as e:  # noqa: BLE001
            self.log(f"读取抽卡记录失败：{e}", "err")
            return
        total = len(recs)
        gold = [r for r in recs if r.get("color") == "gold"]
        purple = [r for r in recs if r.get("color") == "purple"]
        chars = [r for r in recs if r.get("type") == "角色"]
        self.g_total.set(str(total), T("存档共 {n} 条", n=len(hist.get("records", []))))
        self.g_five.set(str(len(gold)), T("按名字颜色推断"))
        self.g_four.set(str(len(purple)), T("按名字颜色推断"))
        if gold:
            self.g_avg.set(f"{total / len(gold):.1f}", T("抽 / 金"))
        else:
            self.g_avg.set("—", T("暂无金色记录"))
        asc = sorted(recs, key=lambda r: (r.get("time", ""), r.get("n", 0)))
        last_gold = None
        for i, r in enumerate(asc):
            if r.get("color") == "gold":
                last_gold = i
        pity = len(asc) if last_gold is None else len(asc) - 1 - last_gold
        self.g_pity.set(str(pity), T("筛选范围内距上次金"))
        self.g_chars.set(str(len(chars)), T("角色记录数"))
        self.g_lbl_info.setText(T("存档更新：{t} · 显示 {n} 条",
                                  t=hist.get("updated") or "—", n=total))
        self.g_chart.set_data(gold, (total / len(gold)) if gold else 0.0)
        # 高星记录（5★ / 4★）：官方立绘/卡面 + 星级 + 抽数
        while self.g_gold_box.count():
            it = self.g_gold_box.takeAt(0)
            wg = it.widget()
            if wg is not None:
                wg.deleteLater()
        gold_sorted = sorted(gold, key=lambda r: r.get("time", ""), reverse=True)
        purple_sorted = sorted(purple, key=lambda r: r.get("time", ""), reverse=True)
        if not gold_sorted and not purple_sorted:
            lab = QLabel(T("还没有四/五星记录。\n金色/紫色按游戏内名字颜色推断。"))
            lab.setObjectName("Muted")
            lab.setWordWrap(True)
            self.g_gold_box.addWidget(lab)
        else:
            if gold_sorted:
                for r in gold_sorted[:2]:
                    self.g_gold_box.addWidget(self._gacha_rare_row(r, 64, "#E0B85C", "★★★★★"))
            else:
                lab = QLabel(T("暂无五星记录"))
                lab.setObjectName("Muted")
                self.g_gold_box.addWidget(lab)
            if purple_sorted:
                head = QLabel(T("最近四星（共 {n} 条）", n=len(purple_sorted)))
                head.setObjectName("Muted")
                self.g_gold_box.addWidget(head)
                for r in purple_sorted[:3]:
                    self.g_gold_box.addWidget(self._gacha_rare_row(r, 36, "#B58BE0", "★★★★"))
                if len(purple_sorted) > 3:
                    more = QLabel(T("其余 {n} 条见图标表格 ↓", n=len(purple_sorted) - 3))
                    more.setObjectName("Muted")
                    self.g_gold_box.addWidget(more)
        # 表格（4/5星等有素材的行前面带官方小图标）
        colors = {"gold": "#E0B85C", "purple": "#B58BE0", "blue": "#5AC8FA"}
        self.g_table.setRowCount(0)
        self.g_table.setRowCount(total)
        for i, r in enumerate(recs):
            color = r.get("color") or ""
            rarity = T(gacha.RARITY_LABEL.get(color, "普通"))
            since = (T("抽 {n}", n=r.get("since", "")) if color == "gold"
                     else T("垫 {n}", n=r.get("since", "")))
            vals = [r.get("time", ""), T(r.get("type", "")), r.get("name", ""),
                    T(r.get("banner", "")), rarity, since]
            pm = self._gacha_pm(r.get("name", ""), 30, 30)
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                if color and c in (2, 4):
                    it.setForeground(QColor(colors.get(color, TEXT)))
                elif color == "gold":
                    it.setForeground(QColor("#E0B85C"))
                if c == 2 and pm is not None:
                    it.setIcon(QIcon(pm))
                self.g_table.setItem(i, c, it)

    def on_todo_data(self, data):
        tasks = (data or {}).get("tasks", [])
        self.todo_table.setRowCount(0)
        self.todo_table.setRowCount(len(tasks))
        state_color = {"领取": GREEN, "前往": GOLD, "进行中": AMBER, "已完成": MUTED}
        for i, t in enumerate(tasks):
            state = t.get("state") or ("已完成" if t.get("cur", 0) >= t.get("total", 1) else "—")
            vals = [t.get("name", ""), f"{t.get('cur', 0)}/{t.get('total', 0)}",
                    t.get("reward", ""), T(state)]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                if c == 3:
                    it.setForeground(QColor(state_color.get(state, TEXT)))
                self.todo_table.setItem(i, c, it)
        cd = (data or {}).get("countdown") or "—"
        self.lbl_todo.setText(T("读到 {n} 条 · 重置倒计时 {cd} · 只读，不点领取/前往",
                                n=len(tasks), cd=cd))

    # ------------------------------------------------------------ 工具页
    def _page_tools(self):
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)
        card, cl = self._card("工具")
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("自动战斗模式"))
        self.cb_combat_mode = QComboBox()
        self.cb_combat_mode.addItem("简化模式（推荐）", True)
        self.cb_combat_mode.addItem("经典模式（旧 DSL）", False)
        self.cb_combat_mode.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_combat_mode.setMinimumContentsLength(20)
        self.cb_combat_mode.setMaximumWidth(560)
        mode_row.addWidget(self.cb_combat_mode, 0)
        mode_row.addStretch(1)
        cl.addLayout(mode_row)
        mode_hint = QLabel(
            "简化模式：在游戏设置里开启「简化+五项辅助」；自动战斗时中键锁定并按住左键，"
            "只响应化解/闪避提示。\n经典模式：旧 DSL 策略脚本，按 data/fight_strategy.txt 循环 E/Q/切人。")
        mode_hint.setObjectName("Muted")
        mode_hint.setWordWrap(True)
        cl.addWidget(mode_hint)

        grid = QGridLayout()
        grid.setSpacing(12)
        tools = [
            ("启动游戏", "计划任务拉起到进世界（免 UAC），进度见 logs/launch_task.log", self.do_launch_game),
            ("回世界", "ESC 退出所有菜单/页面，回到游戏世界", self.do_back_world),
            ("自动战斗", "按上方所选模式战斗（需已在战斗中，不主动开怪；简化模式会中键锁定+按住左键）", self.do_autofight),
            ("抽卡记录", "破幕记录：4 个池子逐页 OCR 存到 data/gacha_history.json（约 4 分钟）", self.do_gacha),
            ("自动采集3个（实验）", "当前区域：传送到图钉→地图SIFT定位→走近附近采集物→按 F 拾取；到 3 个停（不跨区；只按 WASD/F，不点购买/领奖）", self.do_gather),
            ("历练刷精力", "使用任务页所选分类/副本/阶数/轮数/领奖档；支持 4 类 20 个副本；仅领奖扣精力", self.do_training),
            ("探索截图", "打开每个面板并截图，用于补全流程", self.do_explore),
            ("战斗探测", "旧版进副本截战斗界面（进入不扣精力；会留下未领奖励，优先用历练流程）", self.do_probe),
            ("观战采样", "连续截图 60 秒（不点击、不主动开怪）", self.do_watch_combat),
            ("录制路线", "录下你的跑图操作（F9 停止），可回放", self.do_record_route),
            ("回放路线", "回放最近一次录制的路线", self.do_play_route),
            ("回主菜单", "自动翻回菜单第 1 页", self.do_menu),
            ("截图", "保存当前画面到 shots/（启动时会按保留天数清理旧的程序生成截图）", self.do_shot),
            ("OCR 识别", "识别当前画面全部文字", self.do_ocr),
            ("打开日志目录", "查看运行日志与报告", self.open_logs),
        ]
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for i, (name, desc, fn) in enumerate(tools):
            tile = QFrame()
            tile.setObjectName("ToolTile")
            tile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(10, 8, 10, 10)
            tl.setSpacing(5)
            b = QPushButton(T(name))
            b.setStyleSheet("text-align:left; padding:9px 12px; font-size:13px; font-weight:600;")
            b.clicked.connect(fn)
            d = QLabel(T(desc))
            d.setObjectName("Muted")
            d.setWordWrap(True)
            d.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            tl.addWidget(b)
            tl.addWidget(d)
            r, c = divmod(i, 2)
            grid.addWidget(tile, r, c)
        cl.addLayout(grid)

        tp_row = QHBoxLayout()
        tp_row.setSpacing(8)
        tp_row.addWidget(QLabel("地图传送"))
        self.ed_tp = QLineEdit()
        self.ed_tp.setPlaceholderText("思维图钉地点名（留空=当前视野最大锚点），如 及时报亭")
        tp_row.addWidget(self.ed_tp, 1)
        self.btn_tp = QPushButton("传送到图钉")
        self.btn_tp.clicked.connect(self.do_teleport)
        tp_row.addWidget(self.btn_tp)
        cl.addLayout(tp_row)
        tp_hint = QLabel("会打开游戏地图 → 点蓝色四角星（思维图钉）→ 右侧面板「快速移动」→ 落地；只识别当前视野里可见的锚点。")
        tp_hint.setObjectName("Muted")
        tp_hint.setWordWrap(True)
        cl.addWidget(tp_hint)

        vine_row = QHBoxLayout()
        vine_row.setSpacing(8)
        vine_row.addWidget(QLabel("红藤秘弈（实验）"))
        self.sp_vine_claims = QSpinBox()
        self.sp_vine_claims.setRange(0, 10)
        self.sp_vine_claims.setValue(1)
        self.sp_vine_claims.setSuffix(" 次领奖")
        vine_row.addWidget(self.sp_vine_claims)
        self.btn_vine = QPushButton("自动打一局")
        self.btn_vine.clicked.connect(self.do_vine)
        vine_row.addWidget(self.btn_vine)
        cl.addLayout(vine_row)
        vine_hint = QLabel("自动进入红藤→挑战/继续→自动对局→商店自动买「提升XX等级」的牌型升级→结算领奖→退出回世界。"
                           "领奖次数 0=只玩不领；每次领奖消耗=结算道具数×5 空闲行程（实测 10/20/25）。"
                           "一局约 10~15 分钟；商店升级已接入（实测可打到第 8 回合，仍不保证通关，失败结算也能领奖）；"
                           "遇到不认识画面会停下并截图，不盲点。")
        vine_hint.setObjectName("Muted")
        vine_hint.setWordWrap(True)
        cl.addWidget(vine_hint)

        coffee_row = QHBoxLayout()
        coffee_row.setSpacing(8)
        coffee_row.addWidget(QLabel("咖啡工坊（实验）"))
        self.sp_coffee_claims = QSpinBox()
        self.sp_coffee_claims.setRange(0, 10)
        self.sp_coffee_claims.setValue(1)
        self.sp_coffee_claims.setSuffix(" 次领奖")
        coffee_row.addWidget(self.sp_coffee_claims)
        self.btn_coffee = QPushButton("自动跑一局")
        self.btn_coffee.clicked.connect(self.do_coffee)
        coffee_row.addWidget(self.btn_coffee)
        cl.addLayout(coffee_row)
        coffee_hint = QLabel("自动进店（日常营业）→按订单选豆/杯/配料→火候（按住空格看条）→牛奶打发（空格点射）→"
                             "自动出杯到结算→按结算页显示的消耗核对领奖→退出回世界。"
                             "一局约 3~5 分钟、可出 60+ 单；实测早期回目领奖 6→6000，后续回目 20→20000（消耗/奖励均按当次结算显示解析，不写死）；"
                             "次奖预算 0=只玩不领；不认识的图标/页面会停下并截图。")
        coffee_hint.setObjectName("Muted")
        coffee_hint.setWordWrap(True)
        cl.addWidget(coffee_hint)

        v.addWidget(card)
        v.addStretch(1)

        return self._scroll_page(inner)

    def _page_map(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(10)

        card, cl = self._card("全收集地图")
        row = QHBoxLayout()
        self.map_filters = {}
        for key, name in [("chest", "宝箱"), ("explore", "探索"),
                          ("gather", "采集"), ("collect", "收集")]:
            cb = QCheckBox(name)
            cb.setChecked(True)
            cb.toggled.connect(self.refresh_map)
            row.addWidget(cb)
            self.map_filters[key] = cb
        row.addStretch(1)
        self.lbl_map = QLabel("")
        self.lbl_map.setObjectName("Muted")
        row.addWidget(self.lbl_map)
        btn_route = QPushButton("生成路线")
        btn_route.clicked.connect(self.make_route)
        row.addWidget(btn_route)
        cl.addLayout(row)
        hint = QLabel("鼠标拖动画布，滚轮缩放。默认点位：korv.top 白银城全收集地图（玩家整理）。"
                      "可导入本地 Gucia Library（Hyperlayer/五号）解压目录：仅本机读取，不随包分发数据与美术素材；"
                      "Gucia 是手动地图，不提供自动寻路。")
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        cl.addWidget(hint)
        grow = QHBoxLayout()
        grow.setSpacing(8)
        self.ed_gucia = QLineEdit(str((self.cfg.get("gucia_dir") or "")))
        self.ed_gucia.setPlaceholderText("Gucia Library 解压目录（data.js 所在；留空则用默认 korv.top 数据）")
        grow.addWidget(self.ed_gucia, 1)
        btn_gdir = QPushButton("选择目录…")
        btn_gdir.clicked.connect(self.choose_gucia_dir)
        grow.addWidget(btn_gdir)
        btn_gload = QPushButton("导入 Gucia 数据")
        btn_gload.clicked.connect(self.load_gucia_dataset)
        grow.addWidget(btn_gload)
        btn_gplan = QPushButton("图钉附近采集点")
        btn_gplan.setToolTip("列出每个思维图钉附近的采集物小簇（只读数据；不执行寻路/采集）")
        btn_gplan.clicked.connect(self.log_gucia_clusters)
        grow.addWidget(btn_gplan)
        cl.addLayout(grow)
        v.addWidget(card)

        self.map_view = QGraphicsView()
        self.map_view.setScene(QGraphicsScene())
        self.map_view.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.map_view.setDragMode(QGraphicsView.ScrollHandDrag)
        self.map_view.setBackgroundBrush(QBrush(QColor("#0b0e12")))
        self.map_view.setStyleSheet(
            "QGraphicsView { border: 1px solid rgba(200,162,90,0.18); border-radius: 10px; }")
        v.addWidget(self.map_view, 1)
        self._map_ready = False
        self._map_data = None
        self._map_default_data = None
        self._gucia_lib = None
        self._gucia_tried = False
        self._marker_items = []
        self._route_items = []
        return w

    # ---------------------------------------------------------- Gucia Library（本地只读）
    def choose_gucia_dir(self):
        start = self.ed_gucia.text().strip() or ROOT
        p = QFileDialog.getExistingDirectory(self, "选择 Gucia Library 解压目录（含 data.js）", start)
        if not p:
            return
        self.ed_gucia.setText(p)
        self.cfg["gucia_dir"] = p
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(f"保存 gucia_dir 失败：{e}", "warn")
        self.load_gucia_dataset()

    def _gucia_root(self) -> str:
        if hasattr(self, "ed_gucia"):
            return self.ed_gucia.text().strip()
        return str(self.cfg.get("gucia_dir") or "").strip()

    def load_gucia_dataset(self, quiet: bool = False):
        """读取用户本机 Gucia 目录并临时替换地图页点位（不写回 data/，不随包分发）。"""
        root = self._gucia_root()
        from tasks import gucia
        try:
            lib = gucia.load_library(root)
        except Exception as e:  # noqa: BLE001
            if not quiet:
                self.log(f"读取 Gucia Library 失败：{e}", "warn")
            return False
        self._gucia_lib = lib
        self._map_data = gucia.to_map_points(lib)
        if self.cfg.get("gucia_dir") != lib["root"]:
            self.cfg["gucia_dir"] = lib["root"]
        self.refresh_map()
        s = gucia.summary(lib)
        if not quiet:
            self.log(f"已导入 Gucia Library（仅本机读取）：点位 {s['markers']}，采集物 {s['gathers']}，"
                     f"图钉 {s['pins']}，区域 {s['regions']}｜{s['root']}", "ok")
        return True

    def log_gucia_clusters(self, max_dist: float = 120.0):
        from tasks import gucia
        lib = self._gucia_lib
        if lib is None or (self._gucia_root() and
                           os.path.normcase(lib.get("root", "")) !=
                           os.path.normcase(os.path.abspath(os.path.expanduser(self._gucia_root())))):
            if not self.load_gucia_dataset(quiet=True):
                self.log("请先选择 Gucia Library 解压目录（含 data.js）。Gucia 是手动地图，"
                         "本工具只读取本地点位做图钉周边采集规划。", "warn")
                return
            lib = self._gucia_lib
        clusters = gucia.gather_clusters(lib, max_dist=max_dist)
        self.log(f"Gucia 图钉附近采集小簇（≤{max_dist:g}px，共 {len(clusters)} 簇；"
                 "已解锁思维图钉可跨城区移动，助手会自动拖动地图找图钉）：")
        for line in gucia.cluster_lines(clusters, limit=15):
            self.log("  " + line)
        if not clusters:
            self.log(f"  当前阈值内没有采集物；可增大图钉距离阈值。")

    def refresh_map(self):
        from sc import mapsite
        scene = self.map_view.scene()
        if not self._map_ready:
            pm = QPixmap(os.path.join(ROOT, "data", "map.webp"))
            if pm.isNull():
                self.log("地图图片缺失 data/map.webp", "warn")
                return
            scene.addPixmap(pm)
            scene.setSceneRect(0, 0, pm.width(), pm.height())
            self._map_data = mapsite.load()
            self._map_default_data = self._map_data
            # 用户配置过 Gucia 目录则自动读一次（仅本机，不改变打包数据）
            self._gucia_tried = True
            root = str(self.cfg.get("gucia_dir") or "").strip()
            if root and os.path.isdir(root):
                try:
                    from tasks import gucia
                    glib = gucia.load_library(root)
                    self._gucia_lib = glib
                    self._map_data = gucia.to_map_points(glib)
                except Exception as e:  # noqa: BLE001
                    self.log(f"自动读取 gucia_dir 失败：{e}", "warn")
            self._map_ready = True
            self.map_view.fitInView(scene.sceneRect(), Qt.KeepAspectRatio)
        for it in self._marker_items:
            try:
                scene.removeItem(it)
            except Exception:
                pass
        self._marker_items = []
        colors = {"chest": "#E0B85C", "explore": "#5AC8FA",
                  "gather": "#6FCF97", "collect": "#C792EA"}
        n = 0
        pts = self._map_data.get("points", [])
        for p in pts:
            cat = p.get("cat")
            cb = self.map_filters.get(cat)
            if cb is not None and not cb.isChecked():
                continue
            if not p.get("pos"):
                continue
            x, y = p["pos"][0], p["pos"][1]
            r = 7
            it = QGraphicsEllipseItem(x - r, y - r, 2 * r, 2 * r)
            it.setBrush(QBrush(QColor(colors.get(cat, "#ffffff"))))
            it.setPen(QPen(QColor(0, 0, 0, 160), 1))
            it.setToolTip(f"{p.get('name', '')}\n{p['pos']}")
            scene.addItem(it)
            self._marker_items.append(it)
            n += 1
        self.lbl_map.setText(T("显示 {n} / {total} 个点", n=n, total=len(pts)))

    def make_route(self):
        from sc import mapsite
        if not self._map_ready:
            self.refresh_map()
        scene = self.map_view.scene()
        for it in self._route_items:
            try:
                scene.removeItem(it)
            except Exception:
                pass
        self._route_items = []
        cats = {k for k, v in self.map_filters.items() if v.isChecked()}
        pts = [p for p in self._map_data.get("points", [])
               if p.get("cat") in cats and p.get("pos")]
        route = mapsite.nearest_route(pts, limit=60)
        if not route:
            self.log("没有可用的点位", "warn")
            return
        path = QPainterPath()
        for i, p in enumerate(route):
            pt = QPointF(p["pos"][0], p["pos"][1])
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        item = QGraphicsPathItem(path)
        item.setPen(QPen(QColor(200, 162, 90, 230), 3))
        scene.addItem(item)
        self._route_items.append(item)
        self.log(f"贪心最近邻路线：{len(route)} 个点，长度 {mapsite.route_length(route):.0f}px", "ok")

    def _page_log(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        card, cl = self._card("运行日志")
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(4000)
        cl.addWidget(self.console, 1)
        row = QHBoxLayout()
        clear = QPushButton("清空")
        clear.clicked.connect(self.console.clear)
        row.addWidget(clear)
        row.addStretch(1)
        cl.addLayout(row)
        v.addWidget(card)
        return w

    def _page_settings(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 4, 2, 2)
        v.setSpacing(12)
        card, cl = self._card("常规")
        row_lang = QHBoxLayout()
        row_lang.setSpacing(8)
        row_lang.addWidget(QLabel("界面语言（重启后生效）"))
        self.cb_language = QComboBox()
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

        row_l = QHBoxLayout()
        row_l.setSpacing(8)
        row_l.addWidget(QLabel("游戏启动器 exe"))
        self.ed_launcher = QLineEdit(str((self.cfg.get("launch") or {}).get("launcher_exe", "")))
        self.ed_launcher.setPlaceholderText(
            "留空 = 自动检测（默认 F:\\SilverPalaceLauncherGlobal\\…\\SilverPalaceLauncherGlobal.exe / 运行中的启动器）")
        row_l.addWidget(self.ed_launcher, 1)
        self.btn_launcher_browse = QPushButton("浏览…")
        self.btn_launcher_browse.clicked.connect(self.browse_launcher)
        row_l.addWidget(self.btn_launcher_browse)
        self.btn_launcher_save = QPushButton("保存")
        self.btn_launcher_save.clicked.connect(self.on_launcher_path)
        row_l.addWidget(self.btn_launcher_save)
        cl.addLayout(row_l)

        row_s = QHBoxLayout()
        row_s.setSpacing(8)
        self.chk_shots = QCheckBox("自动清理旧截图（只清本程序生成的，保留最近")
        self.chk_shots.setChecked(bool((self.cfg.get("shots") or {}).get("auto_cleanup", True)))
        self.chk_shots.toggled.connect(lambda _=False: self.on_shots_cfg())
        row_s.addWidget(self.chk_shots)
        self.sp_shot_days = QSpinBox()
        self.sp_shot_days.setRange(1, 90)
        self.sp_shot_days.setSuffix(" 天")
        try:
            self.sp_shot_days.setValue(int((self.cfg.get("shots") or {}).get("keep_days", 7) or 7))
        except Exception:
            self.sp_shot_days.setValue(7)
        self.sp_shot_days.valueChanged.connect(lambda _=0: self.on_shots_cfg())
        row_s.addWidget(self.sp_shot_days)
        row_s.addWidget(QLabel("；手动放入/文档图不删）"))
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
            + T("截图与临时文件：shots\\（旧截图按保留天数自动清理）；日志与报告：logs\\；模板：templates\\") + "\n"
            + T("F8：全局停止当前任务；停止按钮在「概览」页。"))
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
            self, "选择游戏启动器（SilverPalaceLauncherGlobal.exe）", start_dir,
            "可执行文件 (*.exe)")
        if path:
            self.ed_launcher.setText(path)
            self.on_launcher_path()

    def on_launcher_path(self):
        p = self.ed_launcher.text().strip()
        self.cfg.setdefault("launch", {})["launcher_exe"] = p
        config.save(self.cfg)
        self.log(f"游戏启动器路径已保存：{p or '自动检测（默认路径 / 运行中的启动器）'}", "ok")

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
        # Status polling is template-only and runs in a worker thread.  Keep it
        # infrequent so it never becomes a CPU sink while the game is open.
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

    def tick_status(self):
        """Kick one background status poll; never block the Qt event loop."""
        if self._status_running:
            return
        self._status_running = True
        threading.Thread(target=self._status_worker, daemon=True).start()

    def _status_worker(self):
        payload = {"admin": is_admin(), "g": None, "wh": None,
                   "screen": None, "occluded": False}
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
                try:
                    if not g.is_visible():
                        payload["occluded"] = True
                    else:
                        from sc.screens import detect, quick_world
                        # Read-only, no focus theft and no multi-second OCR in
                        # the periodic poll.  Template-only result first; on a
                        # localised/rescaled client it can miss the world, so
                        # fall back to a small cropped key-HUD OCR (~0.3 s).
                        f = g.frame(focus=False)
                        scr = detect(g, frame=f, ocr_fallback=False)
                        if scr == "unknown":
                            try:
                                if quick_world(f):
                                    scr = "world"
                            except Exception:
                                pass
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
        self.lbl_admin.setStyleSheet(f"color:{GREEN if admin else AMBER}; font-size:11px;")
        self.btn_admin.setVisible(not admin)
        self.c_run.set(self._last_run, T("本次会话"))
        if not g:
            self.c_screen.set("—", "", MUTED)
            return
        if p.get("occluded"):
            self.c_screen.set(T("窗口被遮挡"), T("移开助手或开启自动最小化"), MUTED)
            return
        s = p.get("screen") or "unknown"
        names = {"menu": T("主菜单"), "menu_page2": T("主菜单·第2页"), "agenda": T("Agenda"),
                 "roaming": T("City Roaming"), "world": T("游戏世界"), "loading": T("加载中"),
                 "map": T("大地图"), "estate": T("地产"), "info": T("说明页"),
                 "unknown": T("未识别")}
        self.c_screen.set(names.get(s, s), s, GOLD if s != "unknown" else MUTED)

    def tick_preview(self):
        g = self.game
        if not g or not g.alive or self.busy:
            return
        if not g.is_visible():
            self.preview.setText(T("画面被窗口遮挡\n（把助手窗口移开，或开启“运行时最小化”）"))
            self.preview.setStyleSheet(
                "background: rgba(0,0,0,0.45); border-radius: 10px; color:#5b6472;")
            return

        def grab():
            try:
                f = g.frame(focus=False)
                self.bridge.frame.emit(f)
            except Exception:
                pass

        threading.Thread(target=grab, daemon=True).start()

    def on_frame(self, f):
        try:
            img = bgr_to_qimage(f)
            pm = QPixmap.fromImage(img).scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.preview.setPixmap(pm)
        except Exception:
            pass

    def tick_schedule(self):
        if not self.chk_sched.isChecked():
            return
        now = self.time_edit.time().toString("HH:mm")
        today = time.strftime("%Y-%m-%d")
        if now == time.strftime("%H:%M") and self._last_sched != today:
            self._last_sched = today
            self.log("定时触发每日流程", "ok")
            self.do_daily()

    # ------------------------------------------------------------ log
    def log(self, msg: str, level: str = "info"):
        self.bridge.log.emit(msg, level)

    def _log_any(self, *parts, **_kw):
        """Adapter for task callbacks that may log several positional parts."""
        self.log(" ".join(str(x) for x in parts))

    def on_log(self, msg: str, level: str):
        color = {"info": TEXT, "ok": GREEN, "warn": AMBER, "err": RED}.get(level, TEXT)
        self.console.appendHtml(
            f'<span style="color:#6b7280">[{time.strftime("%H:%M:%S")}]</span> '
            f'<span style="color:{color}">{msg}</span>')

    def pump_logs(self):
        for _ts, level, msg in logbus.drain():
            self.on_log(msg, level)

    def on_busy(self, busy: bool):
        self.busy = busy
        for name in ("btn_daily", "btn_run", "btn_dry", "btn_run2", "btn_training", "btn_todo",
                     "btn_estate_now", "btn_detective_now", "btn_g_refresh", "btn_g_json",
                     "btn_g_csv", "btn_g_import", "btn_combat_check", "cb_train_auto_settings",
                     "btn_tp", "btn_vine", "btn_coffee", "btn_fast100", "btn_routes_run"):
            wdg = getattr(self, name, None)
            if wdg is not None:
                wdg.setEnabled(not busy)
        if hasattr(self, "btn_stop"):
            self.btn_stop.setEnabled(bool(busy))
        if hasattr(self, "btn_routes_run"):
            has_runnable = any(b.isEnabled() for b in getattr(self, "route_boxes", {}).values())
            self.btn_routes_run.setEnabled((not busy) and has_runnable)
        self.status.setText(T("正在执行…") if busy else T("就绪"))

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
            self.status.setText("正在停止…")
            self.log(f"收到停止请求（{reason}），正在中止当前任务…", "warn")
        else:
            self.log(f"收到 {reason}（当前没有运行中的任务）", "info")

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
            try:
                fn()
            except _stop.StopRequested:
                ok = None
                self.log(f"{name} 已停止", "warn")
            except Exception as e:  # noqa: BLE001
                ok = False
                self.log(f"{name} 出错：{e}", "err")
            finally:
                self._last_run = time.strftime("%H:%M:%S")
                _stop.clear()
                self.bridge.busy.emit(False)
                self.notify(name, ok)
                if auto_min:
                    self.bridge.restore.emit()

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

    def _selected_steps(self) -> set[str]:
        return {k for k, b in getattr(self, "step_boxes", {}).items() if b.isChecked()}

    def _selected_routes(self) -> list[str]:
        return [rid for rid, b in getattr(self, "route_boxes", {}).items()
                if b.isChecked() and b.isEnabled()]

    def _update_plan_summary(self):
        if not hasattr(self, "lbl_plan_summary"):
            return
        steps = [b.text() for k, b in self.step_boxes.items() if b.isChecked()]
        routes = [b.text() for rid, b in self.route_boxes.items()
                  if b.isChecked() and b.isEnabled()]
        if not steps and not routes:
            self.lbl_plan_summary.setText(T("尚未勾选任何项目。请勾选日常步骤或采集路线。"))
            return
        parts = []
        if steps:
            parts.append(T("日常步骤（{n}）：{names}", n=len(steps), names=T("、").join(steps)))
        if routes:
            parts.append(T("采集路线（{n}）：{names}", n=len(routes), names=T("、").join(routes)))
        self.lbl_plan_summary.setText(
            T("已选 {ns} 个日常步骤、{nr} 条采集路线。", ns=len(steps), nr=len(routes))
            + T("将执行：") + T("；").join(parts))

    def _set_all_steps(self, on: bool):
        for key, box in self.step_boxes.items():
            box.blockSignals(True)
            box.setChecked(bool(on))
            box.blockSignals(False)
            self.cfg["steps"][key] = bool(on)
        config.save(self.cfg)
        self._update_plan_summary()

    def _run_selected_routes(self, g, routes, dry: bool = False):
        if not routes:
            return None
        from tasks.gather_route import run_routes
        res = run_routes(g=g, route_ids=routes, dry=dry,
                         log=self._log_any)
        if not dry:
            self.log(T("采集路线结束：完成 {ok}/{n} 条，共拾取 {collected} 个，用时 {sec:.0f}s",
                       ok=sum(1 for r in res.get("routes", []) if r.get("ok")),
                       n=len(routes), collected=res.get("collected", 0),
                       sec=res.get("elapsed", 0.0)),
                     "ok" if res.get("ok") else "warn")
        return res

    def do_routes_only(self):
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
        self.run_bg(T("采集路线"), lambda: self._run_selected_routes(g, routes, dry=False))

    def do_daily(self):
        enabled = self._selected_steps()
        routes = self._selected_routes()
        if not enabled and not routes:
            self.log(T("没有勾选任何日常步骤或采集路线。"), "warn")
            return
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log(T("需要管理员权限：游戏是管理员进程"), "warn")
            self.elevate()
            return
        self.on_gift_pref()
        from tasks.daily import run_daily

        def task():
            if enabled:
                run_daily(g, dry=False, enabled=enabled)
            if routes:
                self._run_selected_routes(g, routes, dry=False)

        if enabled and routes:
            name = T("每日流程 + 采集路线")
        elif enabled:
            name = T("每日流程")
        else:
            name = T("采集路线")
        self.run_bg(name, task)

    def do_fast100(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("快速冲 100 需要管理员权限（游戏以管理员运行），正在请求提权", "warn")
            self.elevate()
            return
        self.on_gift_pref()

        def task():
            from tasks.roaming import run_roaming_fast100
            res = run_roaming_fast100(g, log=self._log_any, target=100,
                                      allow_spend=True)
            self.log(f"快速100结束：活跃 {res.get('points_before')}→{res.get('points_after')}"
                     f"（{'达成' if res.get('target_met') else '未达成'}），"
                     f"训练 {res.get('rounds', 0)} 轮，领奖 {res.get('claimed', 0)} 次，"
                     f"用时 {res.get('elapsed', 0):.0f}s",
                     "ok" if res.get("target_met") else "warn")

        self.run_bg("快速冲100", task)

    def do_dry(self):
        enabled = self._selected_steps()
        routes = self._selected_routes()
        if not enabled and not routes:
            self.log(T("没有勾选任何日常步骤或采集路线。"), "warn")
            return
        g = self._game()
        if not g:
            return
        self.on_gift_pref()
        from tasks.daily import run_daily

        def task():
            if enabled:
                run_daily(g, dry=True, enabled=enabled)
            if routes:
                self._run_selected_routes(g, routes, dry=True)

        self.run_bg(T("干跑分析"), task)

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

    def do_explore(self):
        g = self._game()
        if not g:
            return
        from tasks.daily import run_explore
        self.run_bg("探索截图", lambda: run_explore(g))

    def do_probe(self):
        g = self._game()
        if not g:
            return
        from tasks.daily import run_combat_probe
        self.run_bg("战斗探测", lambda: run_combat_probe(g))

    def do_watch_combat(self):
        g = self._game()
        if not g:
            return
        from tasks.combat import watch_combat
        self.run_bg("观战采样", lambda: watch_combat(g, 60))

    def do_launch_game(self):
        """通过计划任务 SilverPalaceAutoLaunch 拉游戏（管理员上下文、免 UAC）。"""
        def task():
            import subprocess
            nw = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            q = subprocess.run(["schtasks", "/Query", "/TN", "SilverPalaceAutoLaunch"],
                               capture_output=True, text=True, creationflags=nw)
            if q.returncode != 0:
                self.log("计划任务 SilverPalaceAutoLaunch 未注册：先运行 python main.py launch 注册一次", "warn")
                return
            r = subprocess.run(["schtasks", "/Run", "/TN", "SilverPalaceAutoLaunch"],
                               capture_output=True, text=True, creationflags=nw)
            self.log("已请求启动游戏（进度见 logs/launch_task.log）: "
                     + (r.stdout or r.stderr).strip(), "ok")

        self.run_bg("启动游戏", task)

    def do_back_world(self):
        g = self._game()
        if not g:
            return

        def task():
            from sc.uikit import UiKit
            ok = UiKit(g, log=self._log_any).ensure_world()
            self.log("已回到游戏世界" if ok else "没能回到游戏世界（看日志）", "ok" if ok else "warn")

        self.run_bg("回世界", task)

    def do_autofight(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("自动战斗需要管理员权限", "warn")
            self.elevate()
            return

        simple = True
        if hasattr(self, "cb_combat_mode"):
            simple = bool(self.cb_combat_mode.currentData())

        def task():
            from tasks.autofight import AutoFight
            self.log(f"自动战斗模式：{'简化模式（中键锁定+按住左键+提示响应）' if simple else '经典模式（DSL 策略脚本）'}")
            af = AutoFight(g, log=self._log_any, simple_mode=simple)
            res = af.run_simple(120.0) if simple else af.run(120.0)
            self.log(f"自动战斗结束：{res}", "ok" if res == "finished" else "warn")

        self.run_bg("自动战斗", task)

    def do_gacha(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("抽卡记录采集需要管理员权限，正在请求提权", "warn")
            self.elevate()
            return

        def task():
            from tasks.gacha import run_gacha, format_report
            added, hist = run_gacha(g, log=self._log_any)
            self.log(format_report(hist), "ok")
            self.bridge.gacha.emit()   # 刷新「抽卡」页

        self.run_bg("破幕记录", task)

    def do_training(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("历练自动化需要管理员权限，正在请求提权", "warn")
            self.elevate()
            return
        kind = "实战锻炼"
        if hasattr(self, "tr_kind"):
            kind = self.tr_kind.currentData() or self.tr_kind.currentText()
        category = None
        if hasattr(self, "tr_category"):
            category = self.tr_category.currentData() or self.tr_category.currentText()
        stage = "一阶"
        if hasattr(self, "tr_stage"):
            stage = self.tr_stage.currentData() or self.tr_stage.currentText()
        runs = int(self.tr_runs.value()) if hasattr(self, "tr_runs") else 1
        cost = 30
        if hasattr(self, "tr_reward"):
            cost = int(self.tr_reward.currentData() or 30)
        ensure_settings = False
        if hasattr(self, "cb_train_auto_settings"):
            ensure_settings = bool(self.cb_train_auto_settings.isChecked())

        def task():
            from tasks.training import run_training
            res = run_training(g, kind=kind, stage=stage, runs=runs, cost=cost,
                               category=category, log=self._log_any,
                               ensure_settings=ensure_settings)
            mode = res.get("mode") if isinstance(res, dict) else None
            if isinstance(mode, dict):
                self.bridge.combat_mode.emit(
                    ("OK:" if mode.get("ok") else "") + str(mode.get("summary", "")))
            self.log(f"历练结束：{category or ''}·{kind}·{stage} × {runs}（每轮 {cost} 精力） -> {res}",
                     "ok" if not (isinstance(res, dict) and res.get("error")) else "warn")

        self.run_bg("历练", task)

    def _fill_dungeons(self, *_):
        """按所选分类刷新副本下拉；保留当前副本若仍存在。"""
        if not hasattr(self, "tr_category") or not hasattr(self, "tr_kind"):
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
        no_quick = {"动机分析", "资金筹集"} if cat == "日常筹备" else set()
        for name in names:
            if name in no_quick:
                # 玩家没去过所以没有解锁思维图钉的快速移动；手动跑一次后即会出现，届时本助手可直接自动刷
                label = T(name) + T("（快速移动未解锁，需先手动跑一次）")
            elif (cat == "日常筹备" and name == "实战锻炼") or (cat == "潜质探索" and name == "燃烧实验"):
                label = T(name) + T("（已实测）")
            else:
                label = T(name) + T("（未实机验证）")
            self.tr_kind.addItem(label, name)
        if prev:
            i = self.tr_kind.findData(prev)
            if i >= 0:
                self.tr_kind.setCurrentIndex(i)
        self.tr_kind.blockSignals(False)

    def do_ensure_simple(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("检查/修改战斗设置需要管理员权限", "warn")
            self.elevate()
            return

        def task():
            from sc.live import Live
            from tasks.game_settings import ensure_simple_mode
            res = ensure_simple_mode(Live(game=g), enable=True,
                                     log=self._log_any, force=True)
            self.bridge.combat_mode.emit(
                ("OK:" if res.get("ok") else "") + str(res.get("summary", "未知")))
            self.log("战斗设置结果：" + str(res.get("summary", "")),
                     "ok" if res.get("ok") else "warn")

        self.run_bg("检查战斗设置", task)

    def on_combat_mode(self, s: str):
        ok = str(s).startswith("OK:")
        val = str(s)[3:] if ok else str(s)
        if hasattr(self, "lbl_combat_mode"):
            self.lbl_combat_mode.setText("战斗模式：" + (val or "未知"))
            self.lbl_combat_mode.setStyleSheet(
                f"color:{GREEN if ok else AMBER}; font-size:12px;")

    def do_vine(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("红藤秘弈需要管理员权限（游戏以管理员运行），正在请求提权", "warn")
            self.elevate()
            return
        claims = int(self.sp_vine_claims.value()) if hasattr(self, "sp_vine_claims") else 1

        def task():
            from sc.live import Live
            from tasks.vine import run_vine
            res = run_vine(Live(game=g), log=self._log_any, claims=claims,
                           enter=True, exit_world=True)
            self.log(f"红藤秘弈结束：{res.get('stop')}，完成 {len(res.get('runs', []))} 局，"
                     f"领奖 {res.get('claimed', 0)} 次，回世界={res.get('world')}",
                     "ok" if res.get("stop") == "done" else "warn")

        self.run_bg("红藤秘弈", task)

    def do_coffee(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("咖啡工坊需要管理员权限（游戏以管理员运行），正在请求提权", "warn")
            self.elevate()
            return
        claims = int(self.sp_coffee_claims.value()) if hasattr(self, "sp_coffee_claims") else 1

        def task():
            from sc.live import Live
            from tasks.coffee import run_coffee
            res = run_coffee(Live(game=g), log=self._log_any, claims=claims,
                             enter=True, exit_world=True)
            self.log(f"咖啡工坊结束：{res.get('stop')}，完成 {res.get('served', 0)} 单，"
                     f"领奖 {res.get('claimed', 0)} 次，消耗 {res.get('cost')}，"
                     f"奖励预览 {res.get('preview')}，回世界={res.get('world')}",
                     "ok" if res.get("stop") == "done" else "warn")

        self.run_bg("咖啡工坊", task)

    def do_gather(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("自动采集需要管理员权限（游戏以管理员运行），正在请求提权", "warn")
            self.elevate()
            return

        def task():
            from tasks.gather import run_gather
            res = run_gather(g=g, log=self._log_any, need=3, teleport=True)
            self.log(f"自动采集结束：{res.get('collected')}/{res.get('need')}，"
                     f"拾取 {res.get('picked')}，尝试 {res.get('attempted')}，耗时 {res.get('elapsed')}s"
                     + (f"（{res.get('error')}）" if res.get("error") else ""),
                     "ok" if res.get("ok") else "warn")

        self.run_bg("自动采集", task)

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
            res = MapTeleport(Live(game=g), log=self._log_any).teleport(
                name=name, index=0)
            self.log(f"地图传送{'成功' if res.get('ok') else '失败'}："
                     f"{res.get('name') or ''} {str(res.get('text', ''))[:80]}",
                     "ok" if res.get("ok") else "warn")

        self.run_bg("地图传送", task)

    def do_todo_read(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("读取待办需要管理员权限（游戏以管理员运行）", "warn")
            self.elevate()
            return

        def task():
            from tasks.todo import read_roaming
            data = read_roaming(g, log=self._log_any)
            self.bridge.todo.emit(data)

        self.run_bg("读取今日待办", task)

    def do_estate_now(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("领取地产收益需要管理员权限", "warn")
            self.elevate()
            return

        def task():
            from tasks.daily import run_single
            run_single(g, "estate")

        self.run_bg("地产收益", task)

    def do_detective_now(self):
        g = self._game()
        if not g:
            return
        if not is_admin():
            self.log("领取侦探行令需要管理员权限", "warn")
            self.elevate()
            return

        def task():
            from tasks.daily import run_single
            run_single(g, "detective")

        self.run_bg("侦探行令", task)

    def export_gacha_json(self):
        from tasks import gacha
        hist = gacha.load_history()
        path, _ = QFileDialog.getSaveFileName(self, "导出抽卡记录 JSON",
                                              "gacha_history.json", "JSON (*.json)")
        if not path:
            return
        import json
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(hist, fh, ensure_ascii=False, indent=1)
        self.log(f"已导出 {len(hist.get('records', []))} 条 → {path}", "ok")

    def export_gacha_csv(self):
        from tasks import gacha
        hist = gacha.load_history()
        path, _ = QFileDialog.getSaveFileName(self, "导出抽卡记录 CSV",
                                              "gacha_history.csv", "CSV (*.csv)")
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


    def do_onekey(self):
        """一条龙：启动游戏 → 进入世界 → 执行每日流程（参考 SRA StartGameTask）。

        Uses the same checked selection as the Daily page: checked daily steps
        first, then checked gathering routes.  If nothing is checked it must
        not launch/run a default plan behind the user's back.
        """
        enabled = self._selected_steps()
        routes = self._selected_routes()
        if not enabled and not routes:
            self.log(T("没有勾选任何日常步骤或采集路线。"), "warn")
            return
        if not is_admin():
            self.log("需要管理员权限，正在请求提权", "warn")
            self.elevate()
            return
        self.on_gift_pref()

        def task():
            from sc import stop as _stop
            from tasks.launch import main as launch_main
            launch_main()  # 游戏已在世界会直接返回
            if _stop.is_set():
                self.log("一键流程已停止", "warn")
                return
            g = self.ensure_game()
            if not g:
                self.log("启动失败：找不到游戏窗口", "err")
                return
            if enabled:
                from tasks.daily import run_daily
                run_daily(g, dry=False, enabled=enabled)
            if routes:
                self._run_selected_routes(g, routes, dry=False)

        self.run_bg("一条龙", task)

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

    def open_logs(self):
        os.startfile(os.path.join(ROOT, "logs"))

    def elevate(self):
        if getattr(sys, "frozen", False):   # exe: 重新以管理员启动自己（不带 argv[0]）
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            params = " ".join(f'"{a}"' for a in sys.argv)
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, ROOT, 1)
        if r > 32:
            QTimer.singleShot(400, self.close)

    # ------------------------------------------------------------ misc
    def on_step(self, key: str, on: bool):
        self.cfg["steps"][key] = bool(on)
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(T("保存步骤勾选失败：") + str(e), "warn")
        self._update_plan_summary()

    def on_route_toggle(self, route_id: str, on: bool):
        routes = self.cfg.setdefault("routes", {})
        routes[route_id] = bool(on)
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(T("保存路线勾选失败：") + str(e), "warn")
        self._update_plan_summary()

    def on_gift_pref(self, *_):
        gp = self.cfg.setdefault("gift_pref", {"mode": "lowest", "preferred": ""})
        if hasattr(self, "cb_gift_mode"):
            gp["mode"] = self.cb_gift_mode.currentData() or "lowest"
        if hasattr(self, "ed_gift_pref"):
            gp["preferred"] = self.ed_gift_pref.text().strip()
        try:
            config.save(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(f"保存送礼偏好失败：{e}", "warn")

    def on_sched(self, on: bool):
        self.cfg["schedule"]["enabled"] = bool(on)
        self.cfg["schedule"]["time"] = self.time_edit.time().toString("HH:mm")
        config.save(self.cfg)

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
        # The UI is localized once at startup; keep the notice in both
        # languages so it makes sense regardless of the currently shown one.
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

    def toggle_max(self):
        if self._maxed:
            self.showNormal()
        else:
            self.showMaximized()
        self._maxed = not self._maxed

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F5:
            self.do_daily()
        elif e.key() == Qt.Key_F6:
            self.do_dry()
        elif e.key() == Qt.Key_F7:
            self.do_onekey()
        elif e.key() == Qt.Key_F8:
            self.request_stop("F8")
        else:
            super().keyPressEvent(e)


def main():
    w32.set_dpi_aware()
    # Resolve the interface language before any window is built.  SP_UI_LANG
    # overrides config.json, which makes bilingual screenshot tests and
    # first-run demos possible without editing the user's config.
    _pref = ((config.load().get("ui") or {}).get("language") or "auto")
    i18n.set_language(i18n.resolve_language(_pref))
    for d in ("logs", "shots"):
        try:
            os.makedirs(os.path.join(ROOT, d), exist_ok=True)
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    try:
        icon_path = os.path.join(ASSETS, "app.ico")
        if os.path.exists(icon_path):
            app.setWindowIcon(QIcon(icon_path))
    except Exception:
        pass
    win = MainWindow()
    page = None
    if "--page" in sys.argv:  # debug helper: python qt_app.py --page 3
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
