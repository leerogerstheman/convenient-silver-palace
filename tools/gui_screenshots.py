"""Render offscreen screenshots of the main pages in Chinese or English.

Usage: SP_UI_LANG=en python tools/gui_screenshots.py
Outputs shots/ui_<page>_<lang>.png without touching the game or user config.
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtGui import QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sc import i18n  # noqa: E402


def main() -> None:
    lang = os.environ.get("SP_UI_LANG", "zh")
    i18n.set_language(lang)
    app = QApplication([])
    from gui.qt_app import ASSETS, QSS, MainWindow
    app.setStyleSheet(QSS)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    try:
        app.setWindowIcon(QIcon(os.path.join(ASSETS, "app.ico")))
    except Exception:
        pass
    w = MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()
    w.resize(1280, 840)
    w.show()
    app.processEvents()
    os.makedirs(os.path.join(ROOT, "shots"), exist_ok=True)
    pages = [(0, "overview"), (1, "daily"), (2, "tasks"), (3, "gacha"),
             (4, "tools"), (6, "log"), (7, "settings")]
    for idx, name in pages:
        w.goto(idx)
        app.processEvents()
        # Let layout settle without running the background status timers.
        for _ in range(5):
            app.processEvents()
        pm = w.grab()
        path = os.path.join(ROOT, "shots", f"ui_{name}_{lang}.png")
        pm.save(path)
        print("saved", path, pm.width(), pm.height())
        # Second shot at the bottom for scrollable pages (route/run controls).
        page = w.stack.currentWidget()
        sb = getattr(page, "verticalScrollBar", lambda: None)()
        if sb is not None and sb.maximum() > 0:
            sb.setValue(sb.maximum())
            for _ in range(3):
                app.processEvents()
            pm2 = w.grab()
            path2 = os.path.join(ROOT, "shots", f"ui_{name}_{lang}_bottom.png")
            pm2.save(path2)
            print("saved", path2, pm2.width(), pm2.height())
            sb.setValue(0)
            app.processEvents()
    w.close()
    app.quit()


if __name__ == "__main__":
    main()
