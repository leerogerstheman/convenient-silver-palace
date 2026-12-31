# -*- coding: utf-8 -*-
"""Centralised native Qt appearance for Moonlit (dark) and Daylight (light).

``ui.theme`` used to restyle only the local HTML pages; the native Qt shell kept
its dark Moonlit look.  This module is the single source of truth for the
native side:

* ``DARK_QSS`` keeps every original Moonlit rule verbatim (default). It only
  appends named rules for a handful of formerly inline styles, so dark pixels
  stay unchanged while those roles can follow Daylight.
* ``LIGHT_QSS`` is its Daylight counterpart: ivory/warm-white surfaces, dark
  ink, bronze-gold accents and readable input/table/tab/group/scroll styling.
* ``ROLE_COLORS`` maps semantic roles (gold/green/red/amber/text/muted/...) to
  role-aware hex colours, so custom-painted widgets and dynamic labels do not
  hard-code dark-only shades.
* ``apply_app_theme`` swaps the application stylesheet + palette (restoring the
  untouched original palette for dark).
* ``apply_titlebar_theme`` themes a normal Windows top-level non-client frame:
  it sets the DWM immersive dark-mode attribute (20, falling back to 19) and,
  on Windows 11, explicit warm-light caption/text/border colours (34/35/36).
  Dark restores DWM's default colours.  It also asks Windows to repaint the
  non-client frame and never raises.  The real CSP window is frameless, so its
  visible top chrome is the Qt ``TitleBar`` + painted window surface; DWM is a
  compatibility path for a native framed top-level (and is re-applied after an
  asynchronous Qt QPA reset by ``MainWindow``).
* ``WINDOW_SURFACE`` holds the painted-window gradient/border colours used by
  MainWindow.paintEvent (dark values identical to the original code).
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "gui", "assets")
CHECK_ICON = os.path.join(ASSETS, "check.png").replace("\\", "/")
CHEVRON_ICON = os.path.join(ASSETS, "chevron.png").replace("\\", "/")
CHEVRON_LIGHT_ICON = os.path.join(ASSETS, "chevron_light.png").replace("\\", "/")

THEME_DARK = "dark"
THEME_LIGHT = "light"

GOLD = "#C8A25A"
GREEN = "#6FCF97"
RED = "#EB5757"
AMBER = "#F2C94C"
TEXT = "#E8E6E1"
MUTED = "#8A94A6"

# Windows DWM non-client frame attributes.  The immersive dark-mode attribute
# is 20 on Windows 10 2004+/Windows 11 and 19 on earlier Windows 10 builds.
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_LEGACY = 19
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWA_COLOR_DEFAULT = 0xFFFFFFFF

# Explicit Windows 11 caption colours for a native (framed) top-level window.
# ``None`` means "restore the DWM default": dark therefore keeps the user's
# original system/DWM dark frame instead of hard-coding a second dark palette.
# COLORREF is RGB(r, g, b) packed as 0x00BBGGRR by ``_colorref``.
TITLEBAR_COLORS = {
    THEME_DARK: {"caption": None, "text": None, "border": None},
    THEME_LIGHT: {"caption": "#F4F1E9", "text": "#20252D", "border": "#A08855"},
}

# Qt's Windows QPA re-applies the system colour scheme to the native frame
# shortly after a stylesheet/palette swap, which can overwrite the DWM value we
# set synchronously.  MainWindow re-applies the *current* theme at these delays
# after a switch/show so the last write reflects ``ui.theme``, not the OS.
TITLEBAR_REAPPLY_DELAYS_MS = (80, 260, 700)

# Semantic role -> colour per theme.  Dark values are the original constants.
ROLE_COLORS = {
    THEME_DARK: {
        "gold": GOLD, "green": GREEN, "red": RED, "amber": AMBER, "text": TEXT,
        "muted": MUTED, "body": "#D7DCE5", "muted_soft": "#AEB7C7",
        "gold_bright": "#E0B85C", "purple": "#B58BE0", "blue": "#5AC8FA",
        "timestamp": "#6B7280", "disabled": "#5B6472", "on_gold": "#17140D",
        "chart_gold_top": "#8A6A2F", "chart_gold_bottom": "#E0B85C",
    },
    THEME_LIGHT: {
        "gold": "#7A571D", "green": "#17663D", "red": "#B3261E", "amber": "#7A5200",
        "text": "#20252D", "muted": "#566172", "body": "#303844", "muted_soft": "#4C5767",
        "gold_bright": "#7A520F", "purple": "#633B99", "blue": "#0B6583",
        "timestamp": "#57626F", "disabled": "#59616E", "on_gold": "#17140D",
        "chart_gold_top": "#A57C36", "chart_gold_bottom": "#D9B56A",
    },
}

# Legacy dark hex literals used by existing call sites and tests.
_HEX_TO_ROLE = {
    "#c8a25a": "gold", "#6fcf97": "green", "#eb5757": "red", "#f2c94c": "amber",
    "#e8e6e1": "text", "#8a94a6": "muted", "#e0b85c": "gold_bright",
    "#b58be0": "purple", "#5ac8fa": "blue", "#d7dce5": "body", "#aeb7c7": "muted_soft",
}

# Painted top-level window: dark = original constants; light = washed ivory /
# mist blue canvas with a soft bronze frame border.
WINDOW_SURFACE = {
    THEME_DARK: {
        "top": (8, 10, 14, 205), "bottom": (6, 8, 11, 245),
        "border": (200, 162, 90, 55), "chart_average": (200, 162, 90, 120),
    },
    THEME_LIGHT: {
        "top": (247, 244, 236, 238), "bottom": (229, 235, 243, 248),
        "border": (128, 101, 52, 115), "chart_average": (122, 87, 29, 150),
    },
}


def normalize_theme(value):
    return THEME_LIGHT if value == THEME_LIGHT else THEME_DARK


def color(value, theme=THEME_DARK):
    """Resolve a semantic role or legacy dark hex literal for ``theme``."""
    theme = normalize_theme(theme)
    if isinstance(value, str):
        role = _HEX_TO_ROLE.get(value.strip().lower())
        if role is not None:
            return ROLE_COLORS[theme][role]
        if value in ROLE_COLORS[theme]:
            return ROLE_COLORS[theme][value]
    return value


def role_for(value):
    """Return the semantic role for a legacy dark hex literal/role, or None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text in ROLE_COLORS[THEME_DARK]:
        return text
    return _HEX_TO_ROLE.get(text.lower())


DARK_QSS = f"""
* {{ font-family: "Microsoft YaHei UI"; color: {TEXT}; }}
QWidget#Root {{ background: transparent; }}
QFrame#Sidebar {{ background: rgba(12, 15, 20, 0.72); border-radius: 14px; }}
QFrame#Card {{
    background: rgba(22, 27, 34, 0.82);
    border: 1px solid rgba(200, 162, 90, 0.18);
    border-radius: 12px;
}}
QFrame#Card:hover {{ border: 1px solid rgba(200, 162, 90, 0.45); }}
QLabel#H1 {{ font-size: 20px; font-weight: 600; letter-spacing: 1px; }}
QLabel#H2 {{ font-size: 14px; font-weight: 600; color: {GOLD}; }}
QLabel#Muted {{ color: #AEB7C7; font-size: 13px; }}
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
QPushButton#Primary:disabled {{ background: rgba(200,162,90,0.25); color: #5b6472; }}
QPushButton#PoolTab {{
    background: rgba(255,255,255,0.025); border: 1px solid rgba(255,255,255,0.10);
    border-radius: 15px; padding: 6px 14px; color: #AEB7C7; font-size: 13px;
}}
QPushButton#PoolTab:hover {{ background: rgba(255,255,255,0.08); border-color: rgba(200,162,90,0.42); color: {TEXT}; }}
QPushButton#PoolTab:checked {{
    background: rgba(200, 162, 90, 0.18); border-color: rgba(200, 162, 90, 0.72);
    color: {GOLD}; font-weight: 600;
}}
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
QScrollBar:vertical {{
    background: rgba(255,255,255,0.07); width: 10px; margin: 0; border-radius: 5px;
}}
QScrollBar::handle:vertical {{
    background: rgba(214,222,235,0.46); border-radius: 4px; min-height: 28px; margin: 1px;
}}
QScrollBar::handle:vertical:hover {{ background: rgba(214,222,235,0.68); }}
QScrollBar::handle:vertical:pressed {{ background: {GOLD}; }}
QScrollBar:horizontal {{
    background: rgba(255,255,255,0.07); height: 10px; margin: 0; border-radius: 5px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(214,222,235,0.46); border-radius: 4px; min-width: 28px; margin: 1px;
}}
QScrollBar::handle:horizontal:hover {{ background: rgba(214,222,235,0.68); }}
QScrollBar::handle:horizontal:pressed {{ background: {GOLD}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; background: transparent; border: none; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; background: transparent; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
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
QProgressBar {{
    background: rgba(255,255,255,0.06); border: none; border-radius: 5px;
    max-height: 10px; min-height: 10px;
}}
QProgressBar::chunk {{ background: {GOLD}; border-radius: 5px; }}
QTableWidget {{
    background: rgba(6, 8, 11, 0.55); border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 8px; gridline-color: rgba(255, 255, 255, 0.04); font-size: 12px;
    selection-background-color: rgba(200, 162, 90, 0.22); selection-color: {TEXT};
}}
QTableWidget::item {{ padding: 3px 6px; border: none; }}
QHeaderView::section {{
    background-color: #151a21; color: {MUTED}; border: none;
    padding: 5px 6px; font-size: 12px; font-weight: 600;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}
QPushButton#ThemeChoice {{
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.20);
    border-radius: 13px; padding: 4px 13px; font-size: 12px; color: #D7DCE5;
    min-height: 18px;
}}
QPushButton#ThemeChoice:hover {{
    background: rgba(255, 255, 255, 0.12); border-color: rgba(200, 162, 90, 0.65); color: {TEXT};
}}
QPushButton#ThemeChoice:pressed {{ background: rgba(200, 162, 90, 0.30); }}
QPushButton#ThemeChoice:checked {{
    background: rgba(200, 162, 90, 0.26); border-color: {GOLD}; color: #F3D79E; font-weight: 600;
}}
QPushButton#ThemeChoice:checked:hover {{
    background: rgba(200, 162, 90, 0.34); border-color: #E0BF7D; color: #FFF2D2;
}}
QPushButton#ThemeChoice:focus {{ border: 2px solid #F0D9A8; padding: 3px 12px; }}
QLabel#ThemeCaption {{ color: #C7CEDA; font-size: 12px; font-weight: 600; }}
QLabel#ThemeError {{ color: {RED}; font-size: 12px; font-weight: 600; }}
QLabel#TitleDot {{ color: {GOLD}; font-size: 14px; }}
QLabel#SidebarLogo {{ color: {GOLD}; font-size: 24px; font-weight: 800; }}
QLabel#SidebarSub {{ color: #AEB7C7; font-size: 10px; letter-spacing: 2px; }}
QLabel#SidebarVer {{ color: #AEB7C7; font-size: 10px; }}
QLabel#PreviewCanvas {{ background: rgba(0, 0, 0, 0.45); border-radius: 10px; color: #5b6472; }}
"""


def _build_light_qss() -> str:
    c = ROLE_COLORS[THEME_LIGHT]
    gold = c["gold"]
    text = c["text"]
    muted = c["muted"]
    body = c["body"]
    disabled = c["disabled"]
    return f"""
* {{ font-family: "Microsoft YaHei UI"; color: {text}; }}
QWidget#Root {{ background: transparent; }}
QFrame#Sidebar {{
    background: rgba(255, 255, 255, 0.80);
    border: 1px solid rgba(128, 101, 52, 0.30);
    border-radius: 14px;
}}
QFrame#Card {{
    background: rgba(255, 253, 248, 0.88);
    border: 1px solid rgba(128, 101, 52, 0.26);
    border-radius: 12px;
}}
QFrame#Card:hover {{ border: 1px solid rgba(128, 101, 52, 0.58); }}
QLabel#H1 {{ font-size: 20px; font-weight: 600; letter-spacing: 1px; color: {text}; }}
QLabel#H2 {{ font-size: 14px; font-weight: 600; color: {gold}; }}
QLabel#Muted {{ color: {muted}; font-size: 13px; }}
QLabel#Body {{ font-size: 13px; color: {body}; }}
QLabel#Big {{ font-size: 18px; font-weight: 600; }}
QPushButton#ThemeChoice {{
    background: rgba(255, 255, 255, 0.80);
    border: 1px solid rgba(90, 98, 112, 0.55);
    border-radius: 13px; padding: 4px 13px; font-size: 12px; color: {text};
    min-height: 18px;
}}
QPushButton#ThemeChoice:hover {{ background: #FFFCF4; border-color: #7A571D; color: {text}; }}
QPushButton#ThemeChoice:pressed {{ background: rgba(200, 162, 90, 0.34); }}
QPushButton#ThemeChoice:checked {{
    background: rgba(200, 162, 90, 0.30); border-color: #806A2F; color: #3B2A0D; font-weight: 600;
}}
QPushButton#ThemeChoice:checked:hover {{
    background: rgba(200, 162, 90, 0.38); border-color: #7A571D; color: #2A1E08;
}}
QPushButton#ThemeChoice:focus {{ border: 2px solid #7A571D; padding: 3px 12px; }}
QLabel#ThemeCaption {{ color: #3E4756; font-size: 12px; font-weight: 600; }}
QLabel#ThemeError {{ color: #B3261E; font-size: 12px; font-weight: 600; }}
QLabel#TitleDot {{ color: {gold}; font-size: 14px; }}
QLabel#SidebarLogo {{ color: {gold}; font-size: 24px; font-weight: 800; }}
QLabel#SidebarSub {{ color: {muted}; font-size: 10px; letter-spacing: 2px; }}
QLabel#SidebarVer {{ color: {muted}; font-size: 10px; }}
QLabel#PreviewCanvas {{
    background: rgba(17, 22, 30, 0.88); border-radius: 10px; color: #CBD5E1;
}}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QPushButton {{
    background: rgba(255, 255, 255, 0.80);
    border: 1px solid rgba(90, 98, 112, 0.55);
    border-radius: 9px; padding: 9px 14px; font-size: 13px; color: {text};
}}
QPushButton:hover {{ background: #FFFCF4; border-color: rgba(122, 87, 29, 0.80); }}
QPushButton:pressed {{ background: rgba(200, 162, 90, 0.34); }}
QPushButton:disabled {{ color: {disabled}; background: rgba(236, 236, 232, 0.72);
    border-color: rgba(120, 126, 136, 0.35); }}
QPushButton#Primary {{ background: #C8A25A; color: #17140d; font-weight: 700;
    border: 1px solid #806A2F; }}
QPushButton#Primary:hover {{ background: #D8B46B; }}
QPushButton#Primary:pressed {{ background: #B8904A; }}
QPushButton#Primary:disabled {{ background: rgba(180, 170, 150, 0.32); color: {disabled};
    border: 1px solid rgba(110, 116, 126, 0.35); }}
QPushButton#PoolTab {{
    background: rgba(255, 255, 255, 0.62); border: 1px solid rgba(90, 98, 112, 0.50);
    border-radius: 15px; padding: 6px 14px; color: {body}; font-size: 13px;
}}
QPushButton#PoolTab:hover {{ background: #FFFFFF; border-color: rgba(122, 87, 29, 0.80); color: {text}; }}
QPushButton#PoolTab:checked {{
    background: rgba(200, 162, 90, 0.30); border-color: #806A2F;
    color: #5A3F14; font-weight: 600;
}}
QPushButton#Ghost {{ background: transparent; border: none; color: #4C5666; padding: 6px 10px; }}
QPushButton#Ghost:hover {{ color: {text}; background: rgba(0, 0, 0, 0.06); }}
QPushButton#Ghost:pressed {{ background: rgba(0, 0, 0, 0.10); }}
QPushButton#Ghost:disabled {{ color: {disabled}; background: transparent; }}
QPushButton#Nav {{
    text-align: left; padding: 11px 14px; border-radius: 10px;
    background: transparent; border: none; color: #3E4756; font-size: 13px;
}}
QPushButton#Nav:hover {{ background: rgba(0, 0, 0, 0.06); color: {text}; }}
QPushButton#Nav:checked {{
    background: rgba(200, 162, 90, 0.28); color: #5A3F14;
    border-left: 3px solid #806A2F; font-weight: 600;
}}
QCheckBox {{ spacing: 8px; font-size: 14px; color: {text}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 4px;
    border: 1px solid #6F7580; background: #FFFFFF; }}
QCheckBox::indicator:hover {{ border-color: #7A571D; }}
QCheckBox::indicator:checked {{ background: #C8A25A; border-color: #806A2F;
    image: url("{CHECK_ICON}"); }}
QCheckBox:disabled {{ color: {disabled}; }}
QPlainTextEdit {{
    background: rgba(255, 255, 255, 0.92); border: 1px solid rgba(90, 98, 112, 0.40);
    border-radius: 10px; padding: 8px; font-family: Consolas; font-size: 12px;
    color: {text}; selection-background-color: #D9C08A; selection-color: #17140d;
}}
QLineEdit, QTimeEdit {{
    background: #FFFFFF; border: 1px solid rgba(90, 98, 112, 0.55);
    border-radius: 8px; padding: 6px 10px; font-size: 13px; color: {text};
    selection-background-color: #D9C08A; selection-color: #17140d;
}}
QLineEdit:focus, QTimeEdit:focus {{ border-color: #7A571D; }}
QLineEdit:disabled, QTimeEdit:disabled {{ color: {disabled}; background: #EFEFEA; }}
QLineEdit:read-only {{ background: #F4F3EE; }}
QTimeEdit::up-button, QTimeEdit::down-button {{ width: 0px; border: none; height: 0px; }}
QTimeEdit::drop-down {{ width: 0px; border: none; }}
QScrollBar:vertical {{
    background: rgba(40,46,56,0.09); width: 10px; margin: 0; border-radius: 5px;
}}
QScrollBar::handle:vertical {{
    background: rgba(40,46,56,0.46); border-radius: 4px; min-height: 28px; margin: 1px;
}}
QScrollBar::handle:vertical:hover {{ background: rgba(40,46,56,0.64); }}
QScrollBar::handle:vertical:pressed {{ background: #806A2F; }}
QScrollBar:horizontal {{
    background: rgba(40,46,56,0.09); height: 10px; margin: 0; border-radius: 5px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(40,46,56,0.46); border-radius: 4px; min-width: 28px; margin: 1px;
}}
QScrollBar::handle:horizontal:hover {{ background: rgba(40,46,56,0.64); }}
QScrollBar::handle:horizontal:pressed {{ background: #806A2F; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; background: transparent; border: none; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; background: transparent; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QPlainTextEdit QScrollBar:vertical, QPlainTextEdit QScrollBar:horizontal {{
    background: rgba(255,255,255,0.08); border-radius: 5px;
}}
QPlainTextEdit QScrollBar::handle:vertical, QPlainTextEdit QScrollBar::handle:horizontal {{
    background: rgba(226,232,240,0.52); border-radius: 4px; margin: 1px;
}}
QPlainTextEdit QScrollBar::handle:vertical:hover, QPlainTextEdit QScrollBar::handle:horizontal:hover {{
    background: rgba(226,232,240,0.74);
}}
QComboBox, QSpinBox {{
    background: #FFFFFF; border: 1px solid rgba(90, 98, 112, 0.55);
    border-radius: 8px; padding: 5px 10px; font-size: 13px; min-height: 20px;
    color: {text}; selection-background-color: #D9C08A; selection-color: #17140d;
}}
QComboBox:hover, QSpinBox:hover {{ border-color: #7A571D; }}
QComboBox:disabled, QSpinBox:disabled {{ color: {disabled}; background: #EFEFEA; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{CHEVRON_LIGHT_ICON}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: #FCFBF7; border: 1px solid #A08855; color: {text};
    selection-background-color: #E7D4AC; selection-color: #17140d; outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}
QProgressBar {{
    background: rgba(0, 0, 0, 0.10); border: none; border-radius: 5px;
    max-height: 10px; min-height: 10px;
}}
QProgressBar::chunk {{ background: #B08A3E; border-radius: 5px; }}
QTableWidget {{
    background: rgba(255, 255, 255, 0.92); border: 1px solid rgba(90, 98, 112, 0.42);
    border-radius: 8px; gridline-color: #E3DED2; font-size: 12px; color: {text};
    selection-background-color: rgba(200, 162, 90, 0.36); selection-color: #17140d;
}}
QTableWidget::item {{ padding: 3px 6px; border: none; }}
QHeaderView::section {{
    background-color: #ECE6D8; color: #4D4433; border: none;
    padding: 5px 6px; font-size: 12px; font-weight: 600;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}
QTabWidget::pane {{ border: 1px solid rgba(90, 98, 112, 0.42); border-radius: 8px;
    background: rgba(255, 253, 248, 0.88); top: -1px; }}
QTabBar::tab {{ background: rgba(255, 255, 255, 0.60); color: {body};
    border: 1px solid rgba(90, 98, 112, 0.45); border-bottom: none;
    border-top-left-radius: 8px; border-top-right-radius: 8px;
    padding: 7px 14px; margin-right: 2px; font-size: 13px; }}
QTabBar::tab:hover {{ background: #FFFCF4; color: {text}; }}
QTabBar::tab:selected {{ background: rgba(200, 162, 90, 0.30); color: #5A3F14;
    border-color: #806A2F; font-weight: 600; }}
QTabBar::tab:disabled {{ color: {disabled}; background: rgba(236, 236, 232, 0.72); }}
QGroupBox {{ border: 1px solid rgba(90, 98, 112, 0.42); border-radius: 8px;
    margin-top: 14px; padding-top: 8px; color: {text}; background: transparent; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left;
    left: 10px; padding: 0 4px; color: {gold}; font-weight: 600; }}
QGroupBox:disabled {{ color: {disabled}; }}
QRadioButton {{ spacing: 8px; color: {text}; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px;
    border: 1px solid #6F7580; background: #FFFFFF; }}
QRadioButton::indicator:hover {{ border-color: #7A571D; }}
QRadioButton::indicator:checked {{ background: #C8A25A; border: 4px solid #FFFFFF;
    width: 12px; height: 12px; }}
QRadioButton:disabled {{ color: {disabled}; }}
QSlider::groove:horizontal {{ height: 6px; background: rgba(0, 0, 0, 0.12); border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: #B08A3E; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #FFFDF8; border: 1px solid #806A2F;
    width: 14px; margin: -5px 0; border-radius: 8px; }}
QSlider::handle:horizontal:hover {{ background: #F5E7C8; }}
QMenu {{ background: #FCFBF7; color: {text}; border: 1px solid #A08855; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: #E7D4AC; color: #17140d; }}
QMenu::item:disabled {{ color: {disabled}; }}
QMenu::separator {{ height: 1px; background: #DCD3C0; margin: 4px 8px; }}
QToolTip {{ background: #FFFDF8; color: {text}; border: 1px solid #A08855; padding: 4px 6px; }}
"""


LIGHT_QSS = _build_light_qss()
QSS = DARK_QSS


def qss_for(theme):
    return LIGHT_QSS if normalize_theme(theme) == THEME_LIGHT else DARK_QSS


# --------------------------------------------------------------------------- #
# Native custom picture backdrop (opt-in: only when ui.background_image is
# active and decoded).  The base DARK_QSS/LIGHT_QSS above stay byte-identical
# for every no-picture user; these overrides are appended to a window-scoped
# stylesheet only while a valid picture is visible.
# --------------------------------------------------------------------------- #

#: RGB surfaces used by the active-backdrop stylesheet and the window painter.
#: Chrome (title bar / footer status) gets a readability floor independent of
#: the user's panel slider; cards and the sidebar follow panel_opacity directly.
BACKDROP_THEME = {
    THEME_DARK: {
        "canvas": (8, 10, 14),
        "scrim": (4, 8, 16),
        "sidebar": (12, 15, 20),
        "card": (22, 27, 34),
        "titlebar": (12, 15, 20),
        "footer": (12, 15, 20),
    },
    THEME_LIGHT: {
        "canvas": (244, 241, 233),
        "scrim": (250, 246, 238),
        "sidebar": (255, 255, 255),
        "card": (255, 253, 248),
        "titlebar": (255, 252, 245),
        "footer": (255, 252, 245),
    },
}
BACKDROP_CHROME_FLOOR = {THEME_DARK: 0.78, THEME_LIGHT: 0.84}
#: Perceptual curve for panel/card surface alpha.  The stored/Web key stays
#: the familiar 0..1 number (default 0.9); native cards/sidebar square-ish it
#: so the default reads as glass over a photo instead of ~90% paint hiding it.
#: Endpoints are exact (0 -> fully transparent, 1 -> fully opaque).
NATIVE_PANEL_GAMMA = 2.2


def native_panel_alpha(panel_opacity):
    """Map the shared 0..1 panel key to the native surface alpha."""
    try:
        po = float(panel_opacity)
    except (TypeError, ValueError):
        po = 0.9
    if po != po:  # NaN
        po = 0.9
    po = max(0.0, min(1.0, po))
    return po ** NATIVE_PANEL_GAMMA


def _rgba(rgb, alpha):
    a = max(0.0, min(1.0, float(alpha)))
    return "rgba(%d, %d, %d, %.4f)" % (int(rgb[0]), int(rgb[1]), int(rgb[2]), a)


def qss_for_native_backdrop(theme, panel_opacity):
    """Return the window stylesheet for an active native picture backdrop.

    Only card/sidebar surface alpha changes with ``panel_opacity`` (0..1).
    The title bar and footer status get a fixed theme-appropriate translucent
    surface with a floor so titles/status stay legible even over a white or
    highly detailed photo; all text/role colours remain the untouched theme
    palette.  No blur/filter is attempted here (Qt widgets have no cheap
    backdrop-filter); the existing Web frosted CSS is unrelated.
    """
    theme = normalize_theme(theme)
    try:
        po = float(panel_opacity)
    except (TypeError, ValueError):
        po = 0.9
    if po != po:  # NaN
        po = 0.9
    po = max(0.0, min(1.0, po))
    tok = BACKDROP_THEME[theme]
    floor = BACKDROP_CHROME_FLOOR[theme]
    chrome = max(po, floor)
    surface = native_panel_alpha(po)
    return qss_for(theme) + f"""
/* ---- native custom picture backdrop (active only) ---- */
QFrame#Sidebar {{ background: {_rgba(tok["sidebar"], surface)}; }}
QFrame#Card {{ background: {_rgba(tok["card"], surface)}; }}
QWidget#NativeTitleBar {{ background: {_rgba(tok["titlebar"], chrome)}; border-radius: 12px; }}
QLabel[nativeBackdropFooter="true"] {{
    background: {_rgba(tok["footer"], chrome)};
    border-radius: 8px;
    padding: 4px 10px;
}}
"""


def _light_palette(base=None):
    from PySide6.QtGui import QColor, QPalette
    pal = QPalette(base) if base is not None else QPalette()
    role = QPalette.ColorRole
    group = QPalette.ColorGroup
    c = ROLE_COLORS[THEME_LIGHT]
    mapping = {
        role.Window: "#F4F1E9", role.WindowText: c["text"], role.Base: "#FFFFFF",
        role.AlternateBase: "#F3F0E8", role.ToolTipBase: "#FFFDF8", role.ToolTipText: c["text"],
        role.Text: c["text"], role.Button: "#FFFDF8", role.ButtonText: c["text"],
        role.BrightText: c["red"], role.Highlight: "#B08A3E", role.HighlightedText: "#17140D",
        role.Link: c["blue"], role.LinkVisited: c["purple"], role.PlaceholderText: "#667080",
        role.Mid: "#A8A294", role.Dark: "#6F6A5E", role.Light: "#FFFFFF",
    }
    for r, value in mapping.items():
        pal.setColor(r, QColor(value))
    # Disabled text keeps >=4.5:1 on its light disabled surfaces too (including
    # Primary:disabled over the warm translucent fill), not only enabled text.
    disabled = {
        role.WindowText: c["disabled"], role.Text: c["disabled"], role.ButtonText: c["disabled"],
        role.Base: "#ECE9E1", role.Button: "#ECE9E1", role.Highlight: "#CFC6B4",
        role.HighlightedText: "#48515E", role.PlaceholderText: "#8A9099",
    }
    for r, value in disabled.items():
        pal.setColor(group.Disabled, r, QColor(value))
    return pal


def apply_app_palette(app, theme):
    """Apply the theme's app-wide palette and property without restyling widgets.

    Theme switches in the real main window use a window-scoped stylesheet
    (``apply_window_theme``).  ``QApplication.setStyleSheet`` re-polishes every
    widget in the process and measured about four times slower than setting the
    same QSS on the one top-level window.  The palette is still app-wide and
    cheap, so standalone popups and fallback controls get matching colours.
    """
    theme = normalize_theme(theme)
    if app is None:
        return theme
    try:
        from PySide6.QtGui import QPalette
    except Exception:  # pragma: no cover - QtGui always present with QtWidgets
        QPalette = None
    if QPalette is not None and not hasattr(app, "_csp_dark_palette"):
        # Keep the untouched framework palette so dark stays exactly the original
        # appearance and switching light -> dark restores it unchanged.
        try:
            app._csp_dark_palette = QPalette(app.palette())
        except Exception:
            app._csp_dark_palette = None
    if theme == THEME_LIGHT:
        if QPalette is not None:
            try:
                app.setPalette(_light_palette(getattr(app, "_csp_dark_palette", None)))
            except Exception:
                pass
    else:
        base = getattr(app, "_csp_dark_palette", None)
        if QPalette is not None and base is not None:
            try:
                app.setPalette(base)
            except Exception:
                pass
    try:
        app.setProperty("csp_native_theme", theme)
    except Exception:
        pass
    return theme


def apply_window_theme(window, theme):
    """Apply ``theme``'s native QSS to one top-level window and its children.

    MainWindow owns every native page and popup except the tray menu (which is
    parented to MainWindow).  Scoping the QSS here avoids the process-wide
    re-polish that made a Day/Night click take seconds.
    """
    theme = normalize_theme(theme)
    if window is None:
        return theme
    window.setStyleSheet(qss_for(theme))
    try:
        window.setProperty("csp_native_theme", theme)
    except Exception:
        pass
    return theme


def apply_app_theme(app, theme):
    """Compatibility full app-wide QSS + palette path (standalone tools/tests)."""
    theme = apply_app_palette(app, theme)
    if app is not None:
        app.setStyleSheet(qss_for(theme))
    return theme


def _colorref(value: str) -> int:
    """Pack ``#RRGGBB`` into a Win32 COLORREF (0x00BBGGRR)."""
    h = value.strip().lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return r | (g << 8) | (b << 16)


def apply_titlebar_theme(window, theme):
    """Best-effort Windows DWM title-bar/frame theming for ``window``.

    Returns a small diagnostics dict; never raises.  On real Windows this:

    * writes DWMWA_USE_IMMERSIVE_DARK_MODE (20, fallback 19);
    * writes explicit caption/text/border colours (35/36/34, Win11+) for live
      light and restores DWMWA_COLOR_DEFAULT for dark;
    * asks Windows to repaint the non-client frame (SetWindowPos
      SWP_FRAMECHANGED + RedrawWindow RDW_FRAME) so a switch is visible even on
      a window that was already shown.

    The main CSP window is frameless, so its visible top is the custom Qt
    TitleBar that follows the QSS/palette.  This helper is for a native framed
    top-level and as a compatibility fallback; QPA can overwrite the DWM value
    asynchronously after a palette swap, which is why MainWindow also calls it
    again at ``TITLEBAR_REAPPLY_DELAYS_MS`` with the current theme.
    """
    theme = normalize_theme(theme)
    info = {
        "theme": theme, "platform": sys.platform, "applied": False,
        "attribute": None, "error": None, "dark_mode": None,
        "colors": {}, "repaint": False,
    }
    if sys.platform != "win32" or window is None:
        return info
    try:
        hwnd = int(window.winId())
    except Exception:
        info["error"] = "no_window"
        return info
    if not hwnd:
        info["error"] = "no_window"
        return info
    try:
        import ctypes
        from ctypes import wintypes
        dwmapi = ctypes.windll.dwmapi
        fn = dwmapi.DwmSetWindowAttribute
        fn.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        fn.restype = ctypes.c_long
        value = ctypes.c_int(0 if theme == THEME_LIGHT else 1)
        rejected = None
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 2004+/Win11); 19 = earlier Win10.
        for attr in (DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_USE_IMMERSIVE_DARK_MODE_LEGACY):
            try:
                hr = fn(wintypes.HWND(hwnd), wintypes.DWORD(attr), ctypes.byref(value),
                        wintypes.DWORD(ctypes.sizeof(value)))
            except Exception as exc:  # pragma: no cover - depends on host Windows
                rejected = type(exc).__name__
                continue
            if hr == 0:
                info["applied"] = True
                info["attribute"] = attr
                info["dark_mode"] = {"applied": True, "attribute": attr, "value": int(value.value)}
                info["error"] = None
                break
            rejected = int(hr)
        if info["dark_mode"] is None:
            info["dark_mode"] = {"applied": False, "attribute": None, "value": int(value.value)}
            info["error"] = rejected if rejected is not None else "dwm_rejected"

        # Windows 11 caption/text/border colours.  Older Windows returns an
        # error for these attributes; that is recorded and ignored.  Dark
        # restores DWMWA_COLOR_DEFAULT so original DWM dark stays untouched.
        colors_ok = False
        targets = TITLEBAR_COLORS[theme]
        for name, attr in (("caption", DWMWA_CAPTION_COLOR), ("text", DWMWA_TEXT_COLOR),
                           ("border", DWMWA_BORDER_COLOR)):
            color_hex = targets.get(name)
            packed = DWMWA_COLOR_DEFAULT if color_hex is None else _colorref(color_hex)
            cvalue = ctypes.c_uint(packed)
            entry = {"attribute": attr, "value": color_hex or "default", "applied": False,
                     "error": None}
            try:
                hr = fn(wintypes.HWND(hwnd), wintypes.DWORD(attr), ctypes.byref(cvalue),
                        wintypes.DWORD(ctypes.sizeof(cvalue)))
                if hr == 0:
                    entry["applied"] = True
                    colors_ok = True
                else:
                    entry["error"] = int(hr)
            except Exception as exc:  # pragma: no cover - old Windows / host API
                entry["error"] = type(exc).__name__
            info["colors"][name] = entry
        if colors_ok and not info["applied"]:
            info["applied"] = True
            info["error"] = None

        # Ask the non-client frame to repaint after the attribute changes.  The
        # window itself is a frameless layered QWidget; SWP_NOMOVE|NOSIZE|
        # NOZORDER|NOACTIVATE keeps geometry/z-order/activation unchanged.
        repaint_ok = False
        # Do not mutate argtypes on the shared ctypes.windll.user32 functions
        # (other callers pass plain ints); explicit wintypes wrappers keep the
        # 64-bit HWND intact for these calls.
        try:
            user32 = ctypes.windll.user32
            swp_flags = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # NOMOVE|NOSIZE|NOZORDER|NOACTIVATE|FRAMECHANGED
            repaint_ok = bool(user32.SetWindowPos(
                wintypes.HWND(hwnd), wintypes.HWND(0), 0, 0, 0, 0, swp_flags))
        except Exception:
            repaint_ok = False
        try:
            rdw_flags = 0x0400 | 0x0001 | 0x0100 | 0x0020  # FRAME|INVALIDATE|UPDATENOW|NOERASE
            repaint_ok = bool(ctypes.windll.user32.RedrawWindow(
                wintypes.HWND(hwnd), None, None, rdw_flags)) or repaint_ok
        except Exception:
            pass
        info["repaint"] = repaint_ok
    except Exception as exc:  # pragma: no cover - API unavailable
        info["error"] = type(exc).__name__
    return info


__all__ = [
    "GOLD", "GREEN", "RED", "AMBER", "TEXT", "MUTED", "ROLE_COLORS", "WINDOW_SURFACE",
    "TITLEBAR_COLORS", "TITLEBAR_REAPPLY_DELAYS_MS",
    "DARK_QSS", "LIGHT_QSS", "QSS", "qss_for", "qss_for_native_backdrop",
    "BACKDROP_THEME", "BACKDROP_CHROME_FLOOR", "NATIVE_PANEL_GAMMA",
    "native_panel_alpha", "color", "role_for", "normalize_theme",
    "apply_app_palette", "apply_window_theme", "apply_app_theme", "apply_titlebar_theme",
]
