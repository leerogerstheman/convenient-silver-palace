"""One-shot Qt widget-tree localization for the English UI.

The window is built with Chinese literals (which double as translation keys).
At startup :func:`localize_widget_tree` walks static widgets and replaces
exact catalog matches with English.  Dynamic labels (status, counts, logs)
are translated at their update sites with ``sc.i18n.tr``.  Switching language
in Settings stores the preference and takes effect after restarting the GUI,
so no live source-text restoration is needed.
"""
from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox, QLabel,
                               QLineEdit, QSpinBox, QTableWidget, QWidget)

from sc.i18n import is_en, tr


def localize_widget_tree(root: QWidget) -> None:
    if not is_en():
        return
    widgets = [root] + list(root.findChildren(QWidget))
    for w in widgets:
        try:
            if isinstance(w, (QLabel, QAbstractButton)):
                txt = w.text()
                if txt:
                    new = tr(txt)
                    if new != txt:
                        w.setText(new)
            if isinstance(w, QGroupBox):
                txt = w.title()
                if txt:
                    w.setTitle(tr(txt))
            if hasattr(w, "toolTip"):
                tip = w.toolTip()
                if tip:
                    new = tr(tip)
                    if new != tip:
                        w.setToolTip(new)
            if isinstance(w, QLineEdit):
                ph = w.placeholderText()
                if ph:
                    new = tr(ph)
                    if new != ph:
                        w.setPlaceholderText(new)
            elif isinstance(w, QComboBox):
                for i in range(w.count()):
                    txt = w.itemText(i)
                    new = tr(txt)
                    if new != txt:
                        w.setItemText(i, new)
                    tip = w.itemData(i, 3)  # Qt.ToolTipRole == 3
                    if isinstance(tip, str) and tip:
                        newtip = tr(tip)
                        if newtip != tip:
                            w.setItemData(i, newtip, 3)
            elif isinstance(w, QSpinBox):
                suffix = w.suffix()
                if suffix:
                    new = tr(suffix)
                    if new != suffix:
                        w.setSuffix(new)
            elif isinstance(w, QTableWidget):
                for c in range(w.columnCount()):
                    it = w.horizontalHeaderItem(c)
                    if it is not None and it.text():
                        new = tr(it.text())
                        if new != it.text():
                            it.setText(new)
        except Exception:  # noqa: BLE001 — localisation must never break the UI
            continue
    # Tray/menu actions.
    for act in root.findChildren(QAction):
        try:
            txt = act.text()
            if txt:
                new = tr(txt)
                if new != txt:
                    act.setText(new)
        except Exception:  # noqa: BLE001
            continue
