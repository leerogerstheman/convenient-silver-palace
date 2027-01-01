# -*- coding: utf-8 -*-
"""Native Qt settings panel for the shared picture backdrop.

The panel is embedded in the default Settings page as a normal ``QWidget``
inside an existing themed card.  It owns only draft controls and presentation;
validation, safe decoding, caching, persistence and rollback live in
:class:`gui.native_backdrop.NativeBackdropService` / ``sc.ui_backdrop``.
"""
from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from sc import ui_backdrop as ub
from sc.i18n import tr as T
from gui.qt_wheel_guard import WheelSafeComboBox, WheelSafeSlider

__all__ = ["NativeAppearancePanel", "IMAGE_FILE_FILTER"]

IMAGE_FILE_FILTER = "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)"


class NativeAppearancePanel(QWidget):
    """Draft/preview/save controls for one native backdrop (six shared keys)."""

    def __init__(self, host: Any, service: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self._host = host
        self._service = service
        self._syncing = True
        self._saving = False
        self._flash_status: str | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._preview_now)
        self._build_ui()
        self._service.changed.connect(self._on_service_changed)
        self._service.save_finished.connect(self._on_save_finished)
        self._saved = dict(self._service.settings())
        self._sync_controls(self._saved)
        self._syncing = False
        self._refresh_labels()

    # ------------------------------------------------------------------ build
    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        hint = QLabel(T("界面外观"))
        hint.setObjectName("H2")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        intro = QLabel(T("从本机选择一张图片作为默认原生六页共用的背景；只读取本机文件，不上传、不写日志，默认不启用。"))
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        # --- image path + browse/clear
        row_path = QHBoxLayout()
        row_path.setSpacing(8)
        lbl_path = QLabel(T("本机图片"))
        row_path.addWidget(lbl_path)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText(T("粘贴本机图片的绝对路径，例如 D:\\Pictures\\background.png"))
        self.path_edit.setAccessibleName(T("界面外观：本机背景图片路径"))
        self.path_edit.setToolTip(T("本机背景图片的绝对路径；也可粘贴带一对引号的路径"))
        self.path_edit.setMinimumWidth(180)
        self.path_edit.setClearButtonEnabled(True)
        lbl_path.setBuddy(self.path_edit)
        row_path.addWidget(self.path_edit, 1)
        self.btn_browse = QPushButton(T("浏览…"))
        self.btn_browse.setAccessibleName(T("浏览本机背景图片"))
        self.btn_browse.setToolTip(T("从本机选择图片并立即预览（尚未保存）"))
        row_path.addWidget(self.btn_browse)
        self.btn_clear = QPushButton(T("清除图片"))
        self.btn_clear.setAccessibleName(T("清除背景图片草稿"))
        self.btn_clear.setToolTip(T("清除草稿中的图片并预览默认主题；保存后才会真正清除"))
        row_path.addWidget(self.btn_clear)
        lay.addLayout(row_path)

        # --- three opacity sliders (integer percent, persisted as 0..1 float)
        self.slider_background = self._add_slider(
            lay, "background_opacity", T("背景图不透明度"),
            T("背景图片的不透明度：0% 完全透明，100% 完全不透明"),
            T("背景图不透明度"))
        self.slider_panel = self._add_slider(
            lay, "panel_opacity", T("面板 / 卡片不透明度"),
            T("面板、卡片与侧栏的表面不透明度；不改变文字颜色和透明度"),
            T("面板或卡片不透明度"))
        self.slider_scrim = self._add_slider(
            lay, "scrim_opacity", T("主题遮罩强度"),
            T("叠在图片上的主题遮罩强度：0% 无遮罩，100% 最强；深色主题压暗，浅色主题提亮"),
            T("主题遮罩强度"))
        self.sliders = {"background_opacity": self.slider_background,
                        "panel_opacity": self.slider_panel,
                        "scrim_opacity": self.slider_scrim}

        # --- layout combos
        row_layout = QHBoxLayout()
        row_layout.setSpacing(8)
        lbl_fit = QLabel(T("铺放方式"))
        row_layout.addWidget(lbl_fit)
        self.combo_fit = WheelSafeComboBox()
        self.combo_fit.addItem(T("铺满窗口（cover）"), "cover")
        self.combo_fit.addItem(T("完整显示（contain）"), "contain")
        self.combo_fit.setAccessibleName(T("图片铺放方式"))
        self.combo_fit.setToolTip(T("铺放方式：cover 铺满并裁切，contain 完整显示；不会拉伸变形"))
        lbl_fit.setBuddy(self.combo_fit)
        row_layout.addWidget(self.combo_fit)
        row_layout.addSpacing(12)
        lbl_pos = QLabel(T("对齐位置"))
        row_layout.addWidget(lbl_pos)
        self.combo_position = WheelSafeComboBox()
        for label, value in (("居中", "center"), ("顶部", "top"), ("底部", "bottom"),
                             ("左侧", "left"), ("右侧", "right")):
            self.combo_position.addItem(T(label), value)
        self.combo_position.setAccessibleName(T("图片对齐位置"))
        self.combo_position.setToolTip(T("图片在窗口中的对齐锚点；铺满裁切时决定保留哪一侧"))
        lbl_pos.setBuddy(self.combo_position)
        row_layout.addWidget(self.combo_position)
        row_layout.addStretch(1)
        lay.addLayout(row_layout)

        # --- status/badge/meta/error
        row_status = QHBoxLayout()
        row_status.setSpacing(8)
        self.badge_label = QLabel(T("默认主题"))
        self.badge_label.setObjectName("Body")
        row_status.addWidget(self.badge_label)
        self.status_label = QLabel(T("未启用背景图片，界面保持当前原生主题。"))
        self.status_label.setObjectName("Muted")
        self.status_label.setWordWrap(True)
        row_status.addWidget(self.status_label, 1)
        lay.addLayout(row_status)
        self.meta_label = QLabel(T("未启用背景图片，界面保持当前原生主题。"))
        self.meta_label.setObjectName("Muted")
        self.meta_label.setWordWrap(True)
        lay.addWidget(self.meta_label)
        self.error_label = QLabel("")
        self.error_label.setObjectName("ThemeError")
        self.error_label.setWordWrap(True)
        self.error_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.error_label.setVisible(False)
        lay.addWidget(self.error_label)

        # --- action buttons
        row_buttons = QHBoxLayout()
        row_buttons.setSpacing(8)
        self.btn_revert = QPushButton(T("还原为已保存"))
        self.btn_revert.setAccessibleName(T("还原为已保存的外观"))
        self.btn_revert.setToolTip(T("丢弃草稿，恢复为上次成功保存的外观"))
        row_buttons.addWidget(self.btn_revert)
        self.btn_defaults = QPushButton(T("填入默认值"))
        self.btn_defaults.setAccessibleName(T("填入默认外观数值"))
        self.btn_defaults.setToolTip(T("把控件恢复为默认外观并预览；尚未保存"))
        row_buttons.addWidget(self.btn_defaults)
        row_buttons.addStretch(1)
        self.btn_save = QPushButton(T("保存外观"))
        self.btn_save.setObjectName("Primary")
        self.btn_save.setAccessibleName(T("保存界面外观"))
        self.btn_save.setToolTip(T("验证并保存当前外观；保存失败会恢复上次已保存的外观"))
        row_buttons.addWidget(self.btn_save)
        lay.addLayout(row_buttons)

        help_label = QLabel(T("仅支持本机 PNG、JPG、JPEG、WebP、BMP，单文件不超过 20 MB、源图不超过 24 MP。选择图片或拖动滑块会实时预览；点击“保存外观”后才会写入配置并在重启后保留。"))
        help_label.setObjectName("Muted")
        help_label.setWordWrap(True)
        lay.addWidget(help_label)
        warn_label = QLabel(T("提示：面板或遮罩不透明度越低，文字越可能受底图干扰；可随时还原为已保存或填入默认值。"))
        warn_label.setObjectName("Muted")
        warn_label.setWordWrap(True)
        lay.addWidget(warn_label)

        # signals last, after widgets exist
        self.path_edit.textEdited.connect(self._on_path_edited)
        self.path_edit.returnPressed.connect(self._on_path_committed)
        self.path_edit.editingFinished.connect(self._on_path_committed)
        self.btn_browse.clicked.connect(self._browse)
        self.btn_clear.clicked.connect(self._clear_draft)
        self.btn_revert.clicked.connect(self._revert_draft)
        self.btn_defaults.clicked.connect(self._fill_defaults)
        self.btn_save.clicked.connect(self._save_now)
        for key, slider in self.sliders.items():
            slider.valueChanged.connect(lambda value, k=key: self._on_slider(k, value))
        self.combo_fit.currentIndexChanged.connect(self._on_combo_changed)
        self.combo_position.currentIndexChanged.connect(self._on_combo_changed)

    def _add_slider(self, parent_layout: QVBoxLayout, key: str, label: str,
                    tooltip: str, accessible: str) -> WheelSafeSlider:
        row = QHBoxLayout()
        row.setSpacing(8)
        lbl = QLabel(label)
        lbl.setMinimumWidth(150)
        row.addWidget(lbl)
        slider = WheelSafeSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setSingleStep(1)
        slider.setPageStep(5)
        slider.setFixedWidth(230)
        slider.setAccessibleName(accessible)
        slider.setToolTip(tooltip)
        lbl.setBuddy(slider)
        row.addWidget(slider)
        value_label = QLabel("")
        value_label.setObjectName("Body")
        value_label.setMinimumWidth(48)
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(value_label)
        row.addStretch(1)
        parent_layout.addLayout(row)
        self.__dict__.setdefault("value_labels", {})[key] = value_label
        return slider

    # ------------------------------------------------------------------ controls
    def _set_slider_text(self, key: str, value: int) -> None:
        labels = self.__dict__.get("value_labels") or {}
        label = labels.get(key)
        if label is not None:
            label.setText("%d%%" % int(value))

    def _read_controls(self) -> dict[str, Any]:
        return {
            "background_image": self.path_edit.text().strip(),
            "background_opacity": int(self.slider_background.value()) / 100.0,
            "panel_opacity": int(self.slider_panel.value()) / 100.0,
            "scrim_opacity": int(self.slider_scrim.value()) / 100.0,
            "background_fit": self.combo_fit.currentData(),
            "background_position": self.combo_position.currentData(),
        }

    def _sync_controls(self, settings: dict[str, Any]) -> None:
        self._syncing = True
        try:
            clean = ub.normalize_loaded(settings)
            self.path_edit.setText(clean["background_image"])
            for key, slider in self.sliders.items():
                value = int(round(float(clean[key]) * 100))
                slider.setValue(max(0, min(100, value)))
                self._set_slider_text(key, slider.value())
            idx = self.combo_fit.findData(clean["background_fit"])
            self.combo_fit.setCurrentIndex(idx if idx >= 0 else 0)
            idx = self.combo_position.findData(clean["background_position"])
            self.combo_position.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self._syncing = False

    def _is_dirty(self) -> bool:
        try:
            return self._read_controls() != self._saved
        except Exception:
            return True

    def _set_controls_enabled(self, enabled: bool) -> None:
        for w in (self.path_edit, self.btn_browse, self.btn_clear, self.btn_revert,
                  self.btn_defaults, self.slider_background, self.slider_panel,
                  self.slider_scrim, self.combo_fit, self.combo_position):
            w.setEnabled(enabled)
        self._update_save_enabled()

    def _update_save_enabled(self) -> None:
        err = self._service.last_error()
        self.btn_save.setEnabled(bool(not self._saving and (self._is_dirty() or err is not None)))
        self.btn_clear.setEnabled(bool(not self._saving and self.path_edit.text().strip()))
        self.btn_revert.setEnabled(not self._saving)

    def _set_error(self, error: dict | None) -> None:
        if error:
            msg = str(error.get("message") or "")
            self.error_label.setText(msg)
            self.error_label.setVisible(bool(msg))
        else:
            self.error_label.setText("")
            self.error_label.setVisible(False)

    # ------------------------------------------------------------------ view refresh
    def _dirty_visual(self) -> bool:
        # The controls may be ahead of the visible runtime while a new path is
        # decoding; compare controls with the last saved settings.
        return self._read_controls() != self._saved

    def _refresh_labels(self) -> None:
        if not hasattr(self, "status_label"):
            return
        svc = self._service
        rt = svc.visible_runtime()
        err = svc.last_error()
        self._set_error(err)
        loading = bool(svc.is_loading())
        mode = svc.mode()
        self._set_slider_text("background_opacity", self.slider_background.value())
        self._set_slider_text("panel_opacity", self.slider_panel.value())
        self._set_slider_text("scrim_opacity", self.slider_scrim.value())

        if self._saving:
            status, badge = T("正在保存外观…"), T("正在保存…")
        elif loading:
            if mode == "preview":
                status, badge = T("正在准备预览…"), T("正在预览…")
            else:
                status, badge = T("正在读取界面外观设置…"), T("正在读取…")
        elif err:
            if err.get("code") == "persist_failed":
                status, badge = T("保存失败 · 当前仍为上次保存的外观。"), T("保存失败")
            elif rt.status == "error":
                status, badge = T("背景图片不可用，当前使用默认主题。"), T("不可用")
            elif mode == "preview":
                status, badge = T("预览失败 · 保留上次有效外观。"), T("预览失败")
            else:
                status, badge = T("背景图片不可用，当前使用默认主题。"), T("不可用")
        elif self._flash_status:
            status = self._flash_status
            badge = T("已应用") if (mode == "saved" and rt.active) else T("默认主题")
        elif mode == "preview" and self._dirty_visual():
            status, badge = T("实时预览 · 更改尚未保存。"), T("实时预览")
        elif rt.active:
            status, badge = T("已保存并应用。"), T("已应用")
        else:
            status, badge = T("未启用背景图片，界面保持当前原生主题。"), T("默认主题")
        self.status_label.setText(status)
        self.badge_label.setText(badge)

        info = rt.as_public()
        if info.get("active"):
            kb = max(1, int(round(info.get("encoded_bytes", 0) / 1024.0)))
            self.meta_label.setText(T("源图 {sw}×{sh} · 原生预览 {w}×{h} · 解码像素 {kb} KB",
                                      sw=info.get("source_width", 0), sh=info.get("source_height", 0),
                                      w=info.get("width", 0), h=info.get("height", 0), kb=kb))
        elif loading and mode == "saved":
            self.meta_label.setText(T("正在读取本机图片并生成安全预览…"))
        else:
            self.meta_label.setText(T("未启用背景图片，界面保持当前原生主题。"))
        self._update_save_enabled()

    def _on_service_changed(self) -> None:
        if not self._syncing and not self._saving and self._service.mode() == "saved":
            # Saved state was (re)loaded: an external Web-side save or a
            # failed save rolled the picture back.  Keep controls honest.
            self._saved = dict(self._service.settings())
            self._sync_controls(self._saved)
        self._refresh_labels()

    def _on_save_finished(self, result: Any) -> None:
        self._saving = False
        self._timer.stop()
        self._set_controls_enabled(True)
        ok = isinstance(result, dict) and result.get("ok") is True
        if ok:
            self._saved = dict(self._service.settings())
            self._sync_controls(self._saved)
            self._flash_status = T("外观已保存并应用。")
        else:
            # Failed save rolled the visible picture back to the last saved
            # one; controls return to that safe state and show the error.
            self._saved = dict(self._service.settings())
            self._sync_controls(self._saved)
            self._flash_status = None
        self._refresh_labels()

    # ------------------------------------------------------------------ events
    def _stop_timer_clear_flash(self) -> None:
        self._timer.stop()
        self._flash_status = None

    def _schedule_preview(self, ms: int) -> None:
        if self._syncing or self._saving:
            return
        self._timer.start(max(0, int(ms)))
        self._update_save_enabled()

    def _on_path_edited(self, _text: str) -> None:
        if self._syncing:
            return
        self._stop_timer_clear_flash()
        self._schedule_preview(550)

    def _on_path_committed(self) -> None:
        if self._syncing or self._saving:
            return
        self._stop_timer_clear_flash()
        self._preview_now()

    def _on_slider(self, key: str, value: int) -> None:
        if self._syncing:
            return
        self._set_slider_text(key, value)
        self._stop_timer_clear_flash()
        self._schedule_preview(70)

    def _on_combo_changed(self, _index: int) -> None:
        if self._syncing:
            return
        self._stop_timer_clear_flash()
        self._schedule_preview(0)

    def _preview_now(self) -> None:
        self._timer.stop()
        if self._saving:
            return
        draft = self._read_controls()
        self._service.preview(draft)
        self._refresh_labels()

    def _browse(self) -> None:
        if self._saving:
            return
        self._timer.stop()
        self._flash_status = None
        initial = ub.strip_quotes(self.path_edit.text()).strip()
        start_dir = os.path.dirname(initial) if initial else ""
        if start_dir and not os.path.isdir(start_dir):
            start_dir = ""
        try:
            path, _selected = QFileDialog.getOpenFileName(
                self.window(), T("选择背景图片"), start_dir, T(IMAGE_FILE_FILTER))
        except Exception:
            path = ""
        if not path:
            self._refresh_labels()
            return
        if not isinstance(path, str):
            self._refresh_labels()
            return
        self.path_edit.setText(path.strip())
        self._preview_now()

    def _clear_draft(self) -> None:
        if self._saving:
            return
        self._timer.stop()
        self._flash_status = None
        self.path_edit.setText("")
        self._preview_now()

    def _revert_draft(self) -> None:
        if self._saving:
            return
        self._timer.stop()
        self._service.revert_preview()
        self._saved = dict(self._service.settings())
        self._sync_controls(self._saved)
        self._flash_status = T("已还原为上次保存的外观。")
        self._refresh_labels()

    def _fill_defaults(self) -> None:
        if self._saving:
            return
        self._timer.stop()
        self._sync_controls(dict(ub.BACKDROP_DEFAULTS))
        self._flash_status = None
        # Synchronous when the default is the empty path; async otherwise is
        # not expected for defaults (which are empty image + base values).
        self._preview_now()
        self._flash_status = T("已填入默认值，保存后才会生效。")
        self._refresh_labels()

    def _save_now(self) -> None:
        if self._saving:
            return
        self._timer.stop()
        draft = self._read_controls()
        self._saving = True
        self._flash_status = None
        self._set_controls_enabled(False)
        self._refresh_labels()
        self._service.save(draft)
        # For a cache hit / empty path / immediate validation error,
        # _on_save_finished already ran synchronously.
        self._refresh_labels()
