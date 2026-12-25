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
    (os.path.join(DATAS_ROOT, "routes"), "routes"),
]
binaries = []
hiddenimports = ["psutil", "PIL.Image"]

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
