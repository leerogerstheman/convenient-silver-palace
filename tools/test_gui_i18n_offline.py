"""Offscreen test: the English UI has no leftover Chinese static text (new 6-page shell)."""
from __future__ import annotations

import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox,  # noqa: E402
                               QLabel, QLineEdit, QSpinBox, QTableWidget, QWidget)

from sc import config, i18n  # noqa: E402

config.PATH = os.path.join(tempfile.mkdtemp(prefix="csp_i18n_"), "config.json")


def _stop_timers(w):
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()


def _chinese_widget_texts(w) -> set[str]:
    out: set[str] = set()

    def add(s):
        if isinstance(s, str) and re.search(r"[\u4e00-\u9fff]", s):
            out.add(s)

    for x in [w] + w.findChildren(QWidget):
        if isinstance(x, (QLabel, QAbstractButton)):
            add(x.text())
        if hasattr(x, "toolTip"):
            add(x.toolTip())
        if isinstance(x, QLineEdit):
            add(x.placeholderText())
        if isinstance(x, QComboBox):
            for i in range(x.count()):
                add(x.itemText(i))
        if isinstance(x, QSpinBox):
            add(x.suffix())
        if isinstance(x, QTableWidget):
            for c in range(x.columnCount()):
                it = x.horizontalHeaderItem(c)
                if it:
                    add(it.text())
    for a in w.findChildren(QAction):
        add(a.text())
    return out


def _allowed(s: str) -> bool:
    if "简体中文" in s:
        return True
    if any(x in s for x in ("永生花束", "及时报亭", "乐元素")):
        return True
    if (s.lstrip().startswith("<span") and "★" in s
            and (" pull</span>" in s or " pulls</span>" in s)):
        return True
    return False


def main():
    app = QApplication([])
    i18n.set_language("en")
    from gui.qt_app import MainWindow
    w = MainWindow()
    _stop_timers(w)
    assert w.windowTitle() == "Convenient Silver Palace · Daily Assistant", w.windowTitle()
    leftovers = sorted(x for x in _chinese_widget_texts(w) if not _allowed(x))
    assert not leftovers, "untranslated UI strings:\n" + "\n".join(repr(x) for x in leftovers)
    navs = [b.text() for b in w.nav_btns]
    assert len(navs) == 6, navs
    assert any("Overview" in n for n in navs) and any("Daily Tasks" in n for n in navs)
    assert any("Gacha" in n for n in navs) and any("Independent Tasks" in n for n in navs)
    assert any("Logs" in n for n in navs) and any("Settings" in n for n in navs)
    assert "Will run" in w.lbl_plan_summary.text(), w.lbl_plan_summary.text()
    assert "Hilbert Hotel" in w.lbl_plan_summary.text(), w.lbl_plan_summary.text()
    assert w.route_boxes and "mistletoe_bridgehead" in w.route_boxes
    assert "Bridgehead" in w.route_boxes["mistletoe_bridgehead"].text()
    from tasks.runner import plan_rows
    rows = plan_rows(w._collect_daily_plan())
    w._begin_status(rows)
    assert w.status_daily.table.item(0, 1).text() == "Pending", w.status_daily.table.item(0, 1).text()
    w.on_progress({"type": "result", "id": rows[0]["id"], "status": "mismatch",
                   "expected": "x", "actual": "y"})
    assert w.status_daily.table.item(0, 1).text() == "Mismatch", w.status_daily.table.item(0, 1).text()
    w.close()

    i18n.set_language("zh")
    w2 = MainWindow()
    _stop_timers(w2)
    assert w2.windowTitle() == "Convenient Silver Palace · 每日助手", w2.windowTitle()
    assert "将执行" in w2.lbl_plan_summary.text(), w2.lbl_plan_summary.text()
    assert "金枝槲寄生" in w2.route_boxes["mistletoe_bridgehead"].text()
    w2.close()
    app.quit()
    print("test_gui_i18n_offline OK")


if __name__ == "__main__":
    main()
