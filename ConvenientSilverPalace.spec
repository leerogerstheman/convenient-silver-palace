# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller packaging for Convenient Silver Palace (CSP) v1.4.2.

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
# Match the game's elevated token for real input.  Set SP_EXE_ADMIN=0 only for
# non-elevated automated tests of a separate test build.
ADMIN = os.environ.get("SP_EXE_ADMIN", "1") != "0"


def _release_vendor_datas(root):
    """Ship only the vendor files the frozen app needs at runtime.

    The source tree keeps the complete upstream reference copies, but a public
    release has no reason to redistribute vgamepad's setup/test files or the
    ViGEmBus MSI installers (CSP never invokes its installer), nor the ok-sp
    tests, docs and Python modules that are not loaded by tasks.combat_oksp.
    The five ok-sp model files and the vgamepad runtime DLLs remain included.
    """
    out = []
    vg = os.path.join(root, "vendor", "vgamepad-0.2.0")
    for dirpath, dirnames, filenames in os.walk(vg):
        # Importing the bundled source during tests creates bytecode caches;
        # they are build-host artifacts, never part of the vendor payload.
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        filenames = [f for f in filenames if not f.endswith((".pyc", ".pyo"))]
        rel_dir = os.path.relpath(dirpath, vg).replace("\\", "/")
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d == "vgamepad"]
            filenames = [f for f in filenames if f == "LICENSE"]
        if rel_dir.startswith("vgamepad/win/vigem/install"):
            dirnames[:] = []
            filenames = []
        for name in sorted(filenames):
            dest = ("vendor/vgamepad-0.2.0" if rel_dir == "."
                    else "vendor/vgamepad-0.2.0/" + rel_dir)
            out.append((os.path.join(dirpath, name), dest))
    oksp = os.path.join(root, "vendor", "oksp_ref")
    for name in ("combat_hud.npz", "simple_hud.npz", "tutorial_hud.npz",
                 "combat_model.json", "red_model.json"):
        src = os.path.join(oksp, name)
        if not os.path.isfile(src):
            raise FileNotFoundError("missing OK-SP runtime model: " + src)
        out.append((src, "vendor/oksp_ref"))
    return out


datas = [
    # Add data files explicitly so a developer's personal gacha archive never
    # leaks into a public package.
    (os.path.join(DATAS_ROOT, "data", "map.webp"), "data"),
    (os.path.join(DATAS_ROOT, "data", "map_points.json"), "data"),
    (os.path.join(DATAS_ROOT, "data", "gacha_icons.json"), "data"),
    (os.path.join(DATAS_ROOT, "data", "fight_strategy.txt"), "data"),
    (os.path.join(DATAS_ROOT, "templates"), "templates"),
    (os.path.join(DATAS_ROOT, "gui", "assets"), os.path.join("gui", "assets")),
    # Third-party notices and the archived licence texts/verification manifest
    # shipped with the release.  Read-only reference material; no developer
    # research, build logs or credentials are collected here.
    (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), "."),
    (os.path.join(ROOT, "docs", "CREDITS.md"), "docs"),
    (os.path.join(ROOT, "licenses"), "licenses"),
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
datas += _release_vendor_datas(DATAS_ROOT)
binaries = []
hiddenimports = ["psutil", "PIL.Image", "gui.web_bridge",
                   "gui.native_backdrop", "gui.native_appearance"]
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
    "tasks.gather", "tasks.gather_route", "tasks.gather_v2_engine", "tasks.gift", "tasks.gucia",
    "tasks.hotel", "tasks.hotel_strategy", "tasks.hub", "tasks.rewards", "tasks.runner",
    "tasks.launch", "tasks.launch_task", "tasks.roaming", "tasks.teleport",
    "tasks.stamina_cost", "tasks.todo", "tasks.training", "tasks.vine",
    "sc.actions", "sc.config", "sc.fightdsl", "sc.game_lang", "sc.gp",
    "sc.hotkey", "sc.i18n", "sc.i18n_catalog", "sc.live", "sc.logbus",
    "sc.macro", "sc.mapsite", "sc.padnav", "sc.record", "sc.routelib",
    "sc.screens", "sc.shots_cleanup", "sc.stop", "sc.uikit", "sc.vision",
    "sc.w32", "sc.worldmap", "gui.qt_i18n",
    "sc.route_schema", "sc.pickup_evidence", "sc.route_session", "sc.input_lease",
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

# ---------------------------------------------------------------------------
# Release footprint trimming: explicit PySide6 allowlist
# ---------------------------------------------------------------------------
# Measured on an isolated one-folder build produced by the clean release venv
# (Python 3.12.10, PyInstaller 6.22.3, PySide6/PySide6-Addons 6.12.1,
# PySide6-WebEngine 6.12.1.140, opencv-python 4.14.0.94).  The
# upstream PySide6 hook sweeps almost the whole wheel into the bundle: Qt
# modules the app never imports (Designer, Quick3D, Charts, Multimedia,
# VirtualKeyboard, ...), QML demo/control assets, QML debugger plugins and
# 160+ Qt translation catalogs.
#
# What the app actually imports:
#   * native UI and web bridges/hosts use only PySide6 QtCore, QtGui,
#     QtWidgets, QtWebChannel, QtWebEngineCore and QtWebEngineWidgets;
#   * the six local HTML pages are QWidget + QWebEngineView pages and declare
#     no QML/QtQuick UI;
#   * QtWebEngine itself maps the QtQml/QtQuick DLLs and the QML worker
#     runtime, so those DLLs stay even though no .qml file is shipped.
#
# A packaged profiler run (SP_WEB_UI=all visiting all six pages, with the
# native UI widgets created) recorded the mapped modules under _internal.
# Keep the mapped PySide6 top-level binaries plus two deliberate fallbacks
# and one plugin dependency (see below); this is a release allowlist, not a
# claim that the remaining files are unused in every possible future feature.
# OCR does not use Qt modules beyond these; it is exercised separately by
# the packaged --selftest.
# If a new Qt feature is imported later, add its runtime DLL and .pyd here and
# re-run the packaged native/web/OCR checks.
KEEP_PYSIDE6_TOP = frozenset({
    # Qt runtime + Qt Widgets / QML runtime required by QtWebEngine
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Network.dll", "Qt6OpenGL.dll",
    "Qt6Positioning.dll", "Qt6PrintSupport.dll", "Qt6Widgets.dll",
    "Qt6Qml.dll", "Qt6QmlMeta.dll", "Qt6QmlModels.dll", "Qt6QmlWorkerScript.dll",
    "Qt6Quick.dll", "Qt6QuickWidgets.dll",
    # QtWebEngine / QtWebChannel stack
    "Qt6WebEngineCore.dll", "Qt6WebEngineWidgets.dll", "Qt6WebChannel.dll",
    "QtWebEngineProcess.exe",
    # Shiboken/PySide6 bindings and MSVC runtime mapped at run time
    "pyside6.abi3.dll",
    "QtCore.pyd", "QtGui.pyd", "QtNetwork.pyd", "QtPrintSupport.pyd",
    "QtWidgets.pyd", "QtWebChannel.pyd", "QtWebEngineCore.pyd",
    "QtWebEngineWidgets.pyd",
    "MSVCP140.dll", "MSVCP140_1.dll", "MSVCP140_2.dll",
    "VCRUNTIME140.dll", "VCRUNTIME140_1.dll",
    # Not mapped during the profiled run: optional fallbacks plus one runtime
    # dependency of a deliberately kept plugin:
    "opengl32sw.dll",   # software OpenGL for machines without a usable GPU driver
    "Qt6Svg.dll",       # imported by the kept qsvg image/icon format plugins
    "Qt6SerialPort.dll",  # imported by the kept position/qtposition_nmea plugin
})
# Keep Chinese/English Qt catalogs only (app languages); Chromium locale paks
# are governed separately by KEEP_WEBENGINE_LOCALES above.
def _keep_qt_translation(base):
    return base.endswith("_zh_CN.qm") or base.endswith("_en.qm")


def _drop_unused_qt_asset(dest):
    d = dest.replace("\\", "/")
    if not d.startswith("PySide6/"):
        return False
    rest = d[len("PySide6/"):]
    if "/" not in rest and rest.rsplit(".", 1)[-1].lower() in ("dll", "pyd", "exe"):
        return rest not in KEEP_PYSIDE6_TOP
    # No QML/QtQuick UI is used; Qt6Qml*/Qt6Quick*.dll themselves stay
    # because QtWebEngine links them.  Drop QML demo/control assets, QML
    # debugger/profiler plugins and the virtual-keyboard plugin (both it and
    # its Qt module are removed; the app has no on-screen keyboard feature).
    if rest.startswith("qml/") or rest.startswith("plugins/qmltooling/"):
        return True
    if rest == "plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll":
        return True
    if rest.startswith("translations/") and rest.endswith(".qm"):
        return not _keep_qt_translation(rest.rsplit("/", 1)[-1])
    return False


a.binaries = [entry for entry in a.binaries if not _drop_unused_qt_asset(entry[0])]
a.datas = [entry for entry in a.datas if not _drop_unused_qt_asset(entry[0])]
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
