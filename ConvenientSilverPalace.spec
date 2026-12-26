# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller packaging for Convenient Silver Palace (CSP) v0.1 Beta.

Usage (project root):
  python -m PyInstaller --noconfirm --clean ConvenientSilverPalace.spec

Environment:
  SP_EXE_CONSOLE=1   build with a console window (debug tracebacks visible)
  SP_EXE_ADMIN=1     add the admin (UAC) manifest; recommended for release

Output: dist/ConvenientSilverPalace/ConvenientSilverPalace.exe (+ _internal/).
The public build deliberately does NOT include data/gacha_history.json: that
file is the local user's personal pull archive.
"""
import os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(SPECPATH)
DATAS_ROOT = os.environ.get("SP_EXE_DATAROOT") or ROOT   # tests may point elsewhere
CONSOLE = os.environ.get("SP_EXE_CONSOLE", "0") == "1"
ADMIN = os.environ.get("SP_EXE_ADMIN", "0") == "1"

datas = [
    # Add data files explicitly so a developer's personal gacha archive never
    # leaks into a public package.
    (os.path.join(DATAS_ROOT, "data", "map.webp"), "data"),
    (os.path.join(DATAS_ROOT, "data", "map_points.json"), "data"),
    (os.path.join(DATAS_ROOT, "data", "gacha_icons.json"), "data"),
    (os.path.join(DATAS_ROOT, "data", "fight_strategy.txt"), "data"),
    (os.path.join(DATAS_ROOT, "templates"), "templates"),
    (os.path.join(DATAS_ROOT, "vendor"), "vendor"),
    (os.path.join(DATAS_ROOT, "gui", "assets"), os.path.join("gui", "assets")),
    # Local HTML front end (optional SP_WEB_UI/CSP_WEB_UI): package ONLY the
    # exact per-page whitelisted assets that the six HTML pages actually load
    # (read-only via csp://).  No stray/unintegrated files, screen captures or
    # research artifacts from web/ are ever collected.
    (os.path.join(DATAS_ROOT, "web", "backdrop.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "backdrop.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme_light_daily.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme_light_gacha.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme_light_independent.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme_light_logs.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme_light_overview.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_theme_light_settings.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "csp_bridge.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "daily.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "daily.html"), "web"),
    (os.path.join(DATAS_ROOT, "web", "daily.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "daily_bridge.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "gacha.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "gacha.html"), "web"),
    (os.path.join(DATAS_ROOT, "web", "gacha.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "independent.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "independent.html"), "web"),
    (os.path.join(DATAS_ROOT, "web", "independent.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "independent_bridge.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "logs.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "logs.html"), "web"),
    (os.path.join(DATAS_ROOT, "web", "logs.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "overview.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "overview.html"), "web"),
    (os.path.join(DATAS_ROOT, "web", "overview.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "overview_bridge.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "qwebchannel.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "settings.css"), "web"),
    (os.path.join(DATAS_ROOT, "web", "settings.html"), "web"),
    (os.path.join(DATAS_ROOT, "web", "settings.js"), "web"),
    (os.path.join(DATAS_ROOT, "web", "settings_bridge.js"), "web"),
    (os.path.join(DATAS_ROOT, "routes"), "routes"),
]
binaries = []
hiddenimports = ["psutil", "PIL.Image", "gui.web_bridge"]
# Optional Qt WebEngine local HTML front end (pyinstaller hooks collect
# QtWebEngineProcess, Qt6WebEngineCore/Widgets, WebChannel, resources and locales).
# Every page module is imported lazily from gui/web_pages.py, so list them here.
hiddenimports += [
    "gui.web_pages", "gui.web_host",
    "gui.web_bridge", "gui.web_overview_bridge",
    "gui.web_gacha_bridge", "gui.web_gacha_host",
    "gui.web_daily_bridge", "gui.web_daily_plan",
    "gui.web_settings_bridge",
    "gui.web_independent_bridge", "gui.web_independent_adapter", "gui.web_independent_host",
    "gui.web_backdrop", "sc.ui_backdrop", "gui.web_theme",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineCore", "PySide6.QtWebChannel",
]

# Do NOT collect_all onnxruntime (would pull in huge extra deps).
for pkg in ("rapidocr_onnxruntime",):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# Dynamically imported modules (functions import these lazily).
hiddenimports += [
    "tasks.autofight", "tasks.coffee", "tasks.combat", "tasks.combat_oksp",
    "tasks.daily", "tasks.estate", "tasks.gacha", "tasks.game_settings",
    "tasks.gather", "tasks.gather_route", "tasks.gift", "tasks.gucia",
    "tasks.hotel", "tasks.hotel_strategy", "tasks.hub", "tasks.rewards", "tasks.runner",
    "tasks.launch", "tasks.launch_task", "tasks.roaming", "tasks.teleport",
    "tasks.todo", "tasks.training", "tasks.vine",
    "sc.actions", "sc.config", "sc.fightdsl", "sc.game_lang", "sc.gp",
    "sc.hotkey", "sc.i18n", "sc.i18n_catalog", "sc.live", "sc.logbus",
    "sc.macro", "sc.mapsite", "sc.padnav", "sc.record", "sc.routelib",
    "sc.screens", "sc.shots_cleanup", "sc.stop", "sc.uikit", "sc.vision",
    "sc.w32", "sc.worldmap", "gui.qt_i18n",
]

a = Analysis(
    [os.path.join(ROOT, "gui_launcher.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "pandas", "scipy", "IPython", "jupyter", "pytest",
        "PyQt5", "PyQt6", "PySide2", "wx",
        "torch", "transformers", "sklearn", "jax", "jaxlib", "tensorflow", "tensorboard",
        "onnx", "sympy", "h5py", "numba", "triton",
    ],
    noarchive=False,
    optimize=0,
)
# Qt WebEngine ships debug symbols, DevTools bundles and 53 Chromium locales.
# The release UI only needs zh-CN + English and never opens DevTools. These
# assets are not loaded by the local HTML pages; drop them before COLLECT
# (verified by the isolated one-folder build + packaged probe).
KEEP_WEBENGINE_LOCALES = {"en-US.pak", "en-GB.pak", "zh-CN.pak"}


def _keep_data(entry):
    dest = entry[0].replace("\\", "/")
    base = dest.rsplit("/", 1)[-1]
    if base.endswith(".debug.pak") or base == "v8_context_snapshot.debug.bin":
        return False
    if base in ("qtwebengine_devtools_resources.pak", "qtwebengine_devtools_resources.debug.pak"):
        return False
    if "/qtwebengine_locales/" in dest and base not in KEEP_WEBENGINE_LOCALES:
        return False
    return True


a.datas = [entry for entry in a.datas if _keep_data(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ConvenientSilverPalace",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=CONSOLE,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=ADMIN,
    icon=os.path.join(DATAS_ROOT, "gui", "assets", "app.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ConvenientSilverPalace",
)
