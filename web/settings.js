/* CSP · Moonlit Salon settings page controller.
 * Strict CSP: external script only, no eval, no inline handlers.  All dynamic
 * text (paths, backend errors, notices) is written with textContent / value.
 * The only privileged object is the frozen CspSettingsBridge facade. */
(function () {
  'use strict';

  const root = document.documentElement;
  const $ = function (id) { return document.getElementById(id); };

  const form = $('settingsForm');
  const fields = $('fields');
  const savebar = $('savebar');
  const saveStateTitle = $('saveStateTitle');
  const saveStateDetail = $('saveStateDetail');
  const saveBtn = $('saveChanges');
  const resetBtn = $('resetChanges');
  const saveLabel = $('saveLabel');
  const bridgePill = $('bridgePill');
  const pillText = $('pillText');
  const language = $('language');
  const autoMinimize = $('autoMinimize');
  const minimizeState = $('minimizeState');
  const previewMs = $('previewMs');
  const previewError = $('previewError');
  const launcherPath = $('launcherPath');
  const launcherError = $('launcherError');
  const launchArgs = $('launchArgs');
  const launcherArgsError = $('launcherArgsError');
  const browseBtn = $('browseLauncher');
  const launchBtn = $('launchNow');
  const autoCleanup = $('autoCleanup');
  const cleanupState = $('cleanupState');
  const keepField = $('keepField');
  const keepDays = $('keepDays');
  const keepDaysError = $('keepDaysError');
  const maskUid = $('maskUid');
  const maskState = $('maskState');
  const runtimeInline = $('runtimeInline');
  const rootPath = $('rootPath');
  const summaryLanguage = $('summaryLanguage');
  const summaryRetention = $('summaryRetention');
  const summaryMask = $('summaryMask');
  const dialog = $('cleanupDialog');
  const dialogDetail = $('cleanupDialogDetail');
  const dialogCancel = $('dialogCancel');
  const dialogConfirm = $('dialogConfirm');
  const toast = $('toast');

  const FIELD_ORDER = [
    'language', 'auto_minimize', 'preview_ms', 'launcher_exe',
    'extra_args', 'auto_cleanup', 'keep_days', 'mask_uid'
  ];
  const INPUT_FIELDS = {
    preview_ms: { input: previewMs, error: previewError },
    keep_days: { input: keepDays, error: keepDaysError },
    launcher_exe: { input: launcherPath, error: launcherError },
    extra_args: { input: launchArgs, error: launcherArgsError }
  };
  const NUMBER_FIELDS = ['preview_ms', 'keep_days'];

  const state = {
    api: null,
    labels: {},
    language: 'zh',
    runtimeLabel: '',
    defaults: {},
    limits: {},
    paths: {},
    baseline: null,
    dirtyCount: 0,
    connected: false,
    saving: false,
    launching: false,
    browsing: false,
    opening: false,
    toastTimer: null,
    activeSection: 'section-general'
  };

  // ------------------------------------------------------------------ text
  function has(obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
  }

  function t(key, params) {
    let text = has(state.labels, key) && typeof state.labels[key] === 'string' ? state.labels[key] : key;
    if (params && typeof params === 'object') {
      const names = Object.keys(params);
      for (let i = 0; i < names.length; i++) {
        text = text.split('{' + names[i] + '}').join(String(params[names[i]]));
      }
    }
    return text;
  }

  function applyLabels() {
    const textNodes = document.querySelectorAll('[data-i18n]');
    for (let i = 0; i < textNodes.length; i++) {
      const node = textNodes[i];
      const key = node.getAttribute('data-i18n');
      if (has(state.labels, key)) node.textContent = state.labels[key];
    }
    const placeholders = document.querySelectorAll('[data-i18n-placeholder]');
    for (let i = 0; i < placeholders.length; i++) {
      const node = placeholders[i];
      const key = node.getAttribute('data-i18n-placeholder');
      if (has(state.labels, key)) node.setAttribute('placeholder', state.labels[key]);
    }
    const ariaNodes = document.querySelectorAll('[data-i18n-aria-label]');
    for (let i = 0; i < ariaNodes.length; i++) {
      const node = ariaNodes[i];
      const key = node.getAttribute('data-i18n-aria-label');
      if (has(state.labels, key)) node.setAttribute('aria-label', state.labels[key]);
    }
    const titleNodes = document.querySelectorAll('[data-i18n-title]');
    for (let i = 0; i < titleNodes.length; i++) {
      const node = titleNodes[i];
      const key = node.getAttribute('data-i18n-title');
      if (has(state.labels, key)) node.setAttribute('title', state.labels[key]);
    }
    document.title = t('设置') + ' · Silver Palace';
  }

  function setPill(kind, key) {
    bridgePill.className = 'pill ' + kind;
    pillText.textContent = t(key);
  }

  function showToast(message, isError) {
    if (!message) return;
    toast.textContent = message;
    toast.className = 'toast' + (isError ? ' is-error' : '');
    toast.setAttribute('role', isError ? 'alert' : 'status');
    toast.hidden = false;
    if (state.toastTimer !== null) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () {
      toast.hidden = true;
      state.toastTimer = null;
    }, 3400);
  }

  function errorText(error) {
    if (error && typeof error.message === 'string' && error.message) return error.message;
    const code = error && typeof error.code === 'string' ? error.code : '';
    if (code === 'timeout') return t('本地配置响应超时，请重试。');
    if (code === 'transport_error' || code === 'channel_failed') return t('本地配置连接中断，请重试。');
    return t('操作失败，请稍后重试。');
  }

  // ------------------------------------------------------------------ limits
  function limits() {
    const raw = state.limits || {};
    function pick(value, fallback) {
      return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
    }
    return {
      preview_min: pick(raw.preview_min, 300),
      preview_max: pick(raw.preview_max, 2147483647),
      keep_min: pick(raw.keep_days_min, 1),
      keep_max: pick(raw.keep_days_max, 90),
      max_path: pick(raw.max_path_chars, 4096),
      max_args: pick(raw.max_args_chars, 2048)
    };
  }

  // ------------------------------------------------------------------ fields
  function setFieldError(field, message) {
    const ref = INPUT_FIELDS[field];
    if (!ref) return;
    ref.error.textContent = message;
    ref.error.hidden = false;
    ref.input.classList.add('is-invalid');
    ref.input.setAttribute('aria-invalid', 'true');
  }

  function clearFieldError(field) {
    const ref = INPUT_FIELDS[field];
    if (!ref) return;
    ref.error.textContent = '';
    ref.error.hidden = true;
    ref.input.classList.remove('is-invalid');
    ref.input.removeAttribute('aria-invalid');
  }

  function clearAllErrors() {
    for (let i = 0; i < Object.keys(INPUT_FIELDS).length; i++) {
      clearFieldError(Object.keys(INPUT_FIELDS)[i]);
    }
  }

  function validateField(field) {
    const lim = limits();
    const canon = canonicalForm();
    if (field === 'preview_ms') {
      const raw = canon.preview_ms;
      if (raw === '' || !/^[0-9]+$/.test(raw)) {
        return { field: field, message: t('请输入整数毫秒值，例如 1200。') };
      }
      const n = Number(raw);
      if (!Number.isFinite(n) || n < lim.preview_min || n > lim.preview_max) {
        return { field: field, message: t('预览刷新间隔须在 {min}–{max} 毫秒之间。', { min: lim.preview_min, max: lim.preview_max }) };
      }
      return null;
    }
    if (field === 'keep_days') {
      const raw = canon.keep_days;
      if (raw === '' || !/^[0-9]+$/.test(raw)) {
        return { field: field, message: t('请输入整数天数，例如 7。') };
      }
      const n = Number(raw);
      if (!Number.isFinite(n) || n < lim.keep_min || n > lim.keep_max) {
        return { field: field, message: t('截图保留天数须在 {min}–{max} 天之间。', { min: lim.keep_min, max: lim.keep_max }) };
      }
      return null;
    }
    if (field === 'launcher_exe') {
      const raw = canon.launcher_exe;
      if (raw === '') return null;
      if (raw.length > lim.max_path) {
        return { field: field, message: t('启动器路径过长（最多 {max} 个字符）。', { max: lim.max_path }) };
      }
      if (/[\u0000-\u001f\u007f<>"|?*]/.test(raw)) {
        return { field: field, message: t('启动器路径包含无效字符。') };
      }
      const driveAbsolute = /^[A-Za-z]:[\\/]/.test(raw);
      const uncAbsolute = /^\\\\[^\\/]+[\\/][^\\/]+/.test(raw);
      if (!driveAbsolute && !uncAbsolute) {
        return { field: field, message: t('请填写绝对路径，例如 D:\\Games\\SilverPalaceLauncherGlobal.exe。') };
      }
      if (!/\.exe$/i.test(raw)) {
        return { field: field, message: t('启动器路径必须指向 .exe 文件。') };
      }
      return null;
    }
    if (field === 'extra_args') {
      const raw = canon.extra_args;
      if (raw.length > lim.max_args) {
        return { field: field, message: t('启动参数过长（最多 {max} 个字符）。', { max: lim.max_args }) };
      }
      if (/[\u0000-\u001f\u007f]/.test(raw)) {
        return { field: field, message: t('启动参数包含无效的控制字符。') };
      }
      return null;
    }
    return null;
  }

  function validateAll() {
    let first = null;
    let firstField = null;
    for (let i = 0; i < Object.keys(INPUT_FIELDS).length; i++) {
      clearFieldError(Object.keys(INPUT_FIELDS)[i]);
    }
    // Visual/DOM order for focus: general preview, launcher path, launch args, retention.
    const order = ['preview_ms', 'launcher_exe', 'extra_args', 'keep_days'];
    for (let i = 0; i < order.length; i++) {
      const err = validateField(order[i]);
      if (err) {
        setFieldError(err.field, err.message);
        if (!first) { first = err; firstField = err.field; }
      }
    }
    return { ok: first === null, first: first, firstField: firstField };
  }

  function controlsFromSettings(s) {
    language.value = s.language;
    autoMinimize.checked = s.auto_minimize === true;
    previewMs.value = String(s.preview_ms);
    launcherPath.value = s.launcher_exe;
    launchArgs.value = s.extra_args;
    autoCleanup.checked = s.auto_cleanup === true;
    keepDays.value = String(s.keep_days);
    maskUid.checked = s.mask_uid === true;
  }

  function copySettings(s) {
    return {
      language: s.language,
      auto_minimize: s.auto_minimize,
      preview_ms: s.preview_ms,
      launcher_exe: s.launcher_exe,
      extra_args: s.extra_args,
      auto_cleanup: s.auto_cleanup,
      keep_days: s.keep_days,
      mask_uid: s.mask_uid
    };
  }

  function isValidSettings(s) {
    return !!s && typeof s === 'object' &&
      typeof s.language === 'string' && ['auto', 'zh', 'en'].indexOf(s.language) >= 0 &&
      typeof s.auto_minimize === 'boolean' &&
      typeof s.preview_ms === 'number' && Number.isFinite(s.preview_ms) &&
      typeof s.launcher_exe === 'string' && typeof s.extra_args === 'string' &&
      typeof s.auto_cleanup === 'boolean' &&
      typeof s.keep_days === 'number' && Number.isFinite(s.keep_days) &&
      typeof s.mask_uid === 'boolean';
  }

  function canonicalForm() {
    return {
      language: String(language.value),
      auto_minimize: autoMinimize.checked === true,
      preview_ms: previewMs.value.trim(),
      launcher_exe: launcherPath.value.trim(),
      extra_args: launchArgs.value.trim(),
      auto_cleanup: autoCleanup.checked === true,
      keep_days: keepDays.value.trim(),
      mask_uid: maskUid.checked === true
    };
  }

  function baselineCanonical() {
    const b = state.baseline;
    return {
      language: b.language,
      auto_minimize: b.auto_minimize === true,
      preview_ms: String(b.preview_ms),
      launcher_exe: b.launcher_exe,
      extra_args: b.extra_args,
      auto_cleanup: b.auto_cleanup === true,
      keep_days: String(b.keep_days),
      mask_uid: b.mask_uid === true
    };
  }

  function dirtyFields() {
    if (!state.baseline) return [];
    const form = canonicalForm();
    const base = baselineCanonical();
    const out = [];
    for (let i = 0; i < FIELD_ORDER.length; i++) {
      const key = FIELD_ORDER[i];
      if (form[key] !== base[key]) out.push(key);
    }
    return out;
  }

  function buildPatch() {
    const form = canonicalForm();
    const dirty = dirtyFields();
    const patch = {};
    for (let i = 0; i < dirty.length; i++) {
      const key = dirty[i];
      patch[key] = NUMBER_FIELDS.indexOf(key) >= 0 ? Number(form[key]) : form[key];
    }
    return patch;
  }

  function updateControlLabels() {
    minimizeState.textContent = autoMinimize.checked ? t('已开启') : t('已关闭');
    cleanupState.textContent = autoCleanup.checked ? t('已开启') : t('已关闭');
    maskState.textContent = maskUid.checked ? t('已开启') : t('已关闭');
    keepField.classList.toggle('is-dormant', !autoCleanup.checked);
  }

  function updateSummary() {
    if (!state.baseline) return;
    const b = state.baseline;
    runtimeInline.textContent = t('当前界面：{lang}', { lang: state.runtimeLabel || '—' });
    summaryLanguage.textContent = state.runtimeLabel || '—';
    summaryRetention.textContent = b.auto_cleanup ? t('{n} 天', { n: b.keep_days }) : t('已关闭');
    summaryMask.textContent = b.mask_uid ? t('已开启') : t('已关闭');
    rootPath.textContent = state.paths && typeof state.paths.root === 'string' && state.paths.root ? state.paths.root : '—';
  }

  function applySavedSettings(settings) {
    state.baseline = copySettings(settings);
    controlsFromSettings(state.baseline);
    updateControlLabels();
    updateSummary();
  }

  function renderStatus(kind, title, detail) {
    savebar.dataset.state = kind;
    root.dataset.status = kind;
    saveStateTitle.textContent = title;
    if (typeof detail === 'string' && detail.length > 0) {
      saveStateDetail.textContent = detail;
      saveStateDetail.hidden = false;
    } else {
      saveStateDetail.textContent = '';
      saveStateDetail.hidden = true;
    }
    const editable = state.connected && !state.saving;
    saveBtn.disabled = !editable || state.dirtyCount === 0;
    resetBtn.disabled = !editable || state.dirtyCount === 0;
    fields.disabled = !editable;
    saveLabel.textContent = state.saving ? t('正在保存…') : t('保存更改');
    form.setAttribute('aria-busy', state.saving ? 'true' : 'false');
    root.dataset.dirty = String(state.dirtyCount);
    root.dataset.saving = state.saving ? '1' : '0';
  }

  function handleControlEdited(field) {
    if (field && INPUT_FIELDS[field]) clearFieldError(field);
    if (field === 'auto_minimize' || field === 'auto_cleanup' || field === 'mask_uid' || !field) {
      updateControlLabels();
    }
    if (state.saving || !state.connected) return;
    state.dirtyCount = dirtyFields().length;
    if (state.dirtyCount > 0) {
      renderStatus('dirty', t('有 {n} 项未保存的更改', { n: state.dirtyCount }), '');
    } else {
      renderStatus('clean', t('所有更改已保存'), '');
    }
  }

  // ------------------------------------------------------------------ dialog
  function setDialogBusy(busy) {
    dialog.setAttribute('aria-busy', busy ? 'true' : 'false');
    dialogCancel.disabled = busy;
    dialogConfirm.disabled = busy;
  }

  function openCleanupDialog(pending) {
    let n = pending && typeof pending.keep_days === 'number' && Number.isFinite(pending.keep_days)
      ? pending.keep_days : NaN;
    if (!Number.isFinite(n)) {
      const parsed = parseInt(keepDays.value.trim(), 10);
      n = Number.isFinite(parsed) ? parsed : 7;
    }
    dialogDetail.textContent = t('将保留最近 {n} 天内的截图；仅清理 shots\\ 内由 CSP 自动生成且已过期的图片，手动图片与其他目录不受影响。', { n: n });
    setDialogBusy(false);
    if (dialog.open) return;
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
    dialogCancel.focus();
  }

  function closeDialogIfOpen() {
    setDialogBusy(false);
    if (dialog.open) {
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    }
  }

  // ------------------------------------------------------------------ save
  async function handleSave(confirmed) {
    if (!state.connected || state.saving) return;
    if (dialog.open && confirmed !== true) return;

    const check = validateAll();
    if (!check.ok) {
      closeDialogIfOpen();
      renderStatus('error', t('保存失败'), t('请检查标记的字段。'));
      const firstRef = check.firstField ? INPUT_FIELDS[check.firstField] : null;
      if (firstRef) firstRef.input.focus();
      return;
    }

    const patch = buildPatch();
    if (Object.keys(patch).length === 0) {
      state.dirtyCount = 0;
      closeDialogIfOpen();
      applySavedSettings(state.baseline);
      clearAllErrors();
      renderStatus('clean', t('所有更改已保存'), '');
      return;
    }

    state.saving = true;
    state.dirtyCount = dirtyFields().length;
    renderStatus('saving', t('正在保存…'), t('正在写入本机配置，请稍候。'));

    let result;
    try {
      result = await state.api.saveSettings(patch, confirmed === true);
    } catch (err) {
      result = { ok: false, error: { code: 'transport_error' } };
    }
    state.saving = false;

    if (result && result.ok === true) {
      if (!isValidSettings(result.settings)) {
        closeDialogIfOpen();
        renderStatus('error', t('保存失败'), t('操作失败，请稍后重试。'));
        return;
      }
      clearAllErrors();
      applySavedSettings(result.settings);
      state.dirtyCount = dirtyFields().length;
      closeDialogIfOpen();
      const notices = Array.isArray(result.notices)
        ? result.notices.filter(function (item) { return typeof item === 'string' && item.length > 0; })
        : [];
      renderStatus('saved', t('设置已保存'), notices.join(' · '));
      return;
    }

    const error = result && result.error && typeof result.error === 'object'
      ? result.error : { code: 'unknown' };
    if (error.code === 'confirmation_required' && confirmed !== true) {
      state.dirtyCount = dirtyFields().length;
      closeDialogIfOpen();
      renderStatus('dirty', t('有 {n} 项未保存的更改', { n: state.dirtyCount }), '');
      openCleanupDialog(result.pending);
      return;
    }

    closeDialogIfOpen();
    const message = errorText(error);
    if (typeof error.field === 'string' && INPUT_FIELDS[error.field]) {
      setFieldError(error.field, message);
    }
    renderStatus('error', t('保存失败'), message);
    if (typeof error.field === 'string' && INPUT_FIELDS[error.field]) {
      INPUT_FIELDS[error.field].input.focus();
    }
  }

  async function handleBrowse() {
    if (state.browsing || state.saving || !state.connected) return;
    state.browsing = true;
    browseBtn.disabled = true;
    let result;
    try {
      result = await state.api.chooseLauncher(launcherPath.value.trim());
    } catch (err) {
      result = { ok: false, error: { code: 'transport_error' } };
    }
    state.browsing = false;
    browseBtn.disabled = false;
    if (!result || result.ok !== true) {
      showToast(errorText(result && result.error), true);
      return;
    }
    if (result.cancelled || typeof result.path !== 'string' || !result.path) return;
    launcherPath.value = result.path;
    handleControlEdited('launcher_exe');
    launcherPath.focus();
    try { launcherPath.setSelectionRange(result.path.length, result.path.length); } catch (err) { /* noop */ }
  }

  async function handleLaunch() {
    if (state.launching || state.saving || !state.connected) return;
    if (state.dirtyCount > 0) {
      showToast(t('请先保存更改，再启动游戏。'), true);
      return;
    }
    state.launching = true;
    launchBtn.disabled = true;
    let result;
    try {
      result = await state.api.launchGame();
    } catch (err) {
      result = { ok: false, error: { code: 'transport_error' } };
    }
    state.launching = false;
    launchBtn.disabled = !state.connected || state.saving;
    if (result && result.ok === true) {
      showToast(t('已请求启动游戏，进度见日志。'), false);
    } else {
      showToast(errorText(result && result.error), true);
    }
  }

  async function handleOpenDir(button) {
    if (state.opening || state.saving || !state.connected) return;
    const kind = button.getAttribute('data-open-dir');
    state.opening = true;
    button.disabled = true;
    let result;
    try {
      result = await state.api.openDirectory(kind);
    } catch (err) {
      result = { ok: false, error: { code: 'transport_error' } };
    }
    state.opening = false;
    button.disabled = false;
    if (!result || result.ok !== true) showToast(errorText(result && result.error), true);
  }

  // ------------------------------------------------------------------ boot
  function applySnapshot(snap) {
    if (!snap || snap.ok !== true || !isValidSettings(snap.settings)) {
      throw new Error('invalid_snapshot');
    }
    state.labels = snap.labels && typeof snap.labels === 'object' ? snap.labels : {};
    state.language = snap.language === 'en' ? 'en' : 'zh';
    state.runtimeLabel = snap.runtime && typeof snap.runtime.language_label === 'string'
      ? snap.runtime.language_label : '';
    state.defaults = snap.defaults && typeof snap.defaults === 'object' ? snap.defaults : {};
    state.limits = snap.limits && typeof snap.limits === 'object' ? snap.limits : {};
    state.paths = snap.paths && typeof snap.paths === 'object' ? snap.paths : {};
    root.lang = state.language === 'en' ? 'en' : 'zh-CN';
    root.dataset.language = state.language;
    applyLabels();
    state.connected = true;
    state.saving = false;
    state.dirtyCount = 0;
    clearAllErrors();
    applySavedSettings(snap.settings);
    if (window.CspBackdrop && typeof window.CspBackdrop.mountSettings === 'function') {
      Promise.resolve(window.CspBackdrop.mountSettings(state.api)).catch(function () {});
    }
    setPill('connected', '已连接');
    renderStatus('clean', t('所有更改已保存'), '');
    root.dataset.ready = '1';
    root.dataset.bridge = 'connected';
  }

  function handleBootError(error) {
    state.connected = false;
    state.saving = false;
    root.dataset.ready = 'error';
    root.dataset.bridge = 'error';
    setPill('error', '连接失败');
    let detail = '';
    if (error && error.dto && error.dto.error && typeof error.dto.error.message === 'string') {
      detail = error.dto.error.message;
    } else if (error && typeof error.message === 'string' && error.message.indexOf('unavailable') < 0 &&
               error.message.indexOf('missing') < 0 && error.message.indexOf('failed') < 0 && error.message !== 'invalid_snapshot') {
      detail = '';
    }
    if (!detail) detail = t('无法连接本地配置桥接，请确认页面在 CSP 内打开。');
    renderStatus('error', t('无法读取本地配置'), detail);
  }

  async function boot() {
    if (!window.CspSettingsBridge || typeof window.CspSettingsBridge.connect !== 'function') {
      throw new Error('bridge_script_missing');
    }
    state.api = await window.CspSettingsBridge.connect();
    const snap = await state.api.getSnapshot();
    if (!snap || snap.ok !== true) {
      const err = new Error('snapshot_failed');
      err.dto = snap;
      throw err;
    }
    applySnapshot(snap);
  }

  // ------------------------------------------------------------------ navigation
  function updateActiveSection() {
    const sections = Array.prototype.slice.call(document.querySelectorAll('.section'));
    if (!sections.length) return;
    const links = document.querySelectorAll('.rail-link');
    let current = sections[0].id;
    const scroller = fields;
    const atBottom = scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 2;
    if (atBottom) {
      current = sections[sections.length - 1].id;
    } else {
      const baseTop = scroller.getBoundingClientRect().top;
      const marker = scroller.scrollTop + Math.min(scroller.clientHeight * 0.34, 290);
      for (let i = 0; i < sections.length; i++) {
        const top = sections[i].getBoundingClientRect().top - baseTop + scroller.scrollTop;
        if (top <= marker) current = sections[i].id;
      }
    }
    if (current === state.activeSection) return;
    state.activeSection = current;
    for (let i = 0; i < links.length; i++) {
      const link = links[i];
      const on = link.getAttribute('data-target') === current;
      link.classList.toggle('is-active', on);
      if (on) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }

  // ------------------------------------------------------------------ wiring
  function init() {
    root.dataset.script = 'settings';
    fields.disabled = true;

    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      handleSave(false);
    });
    form.addEventListener('input', function (ev) {
      const name = ev.target && ev.target.name;
      if (FIELD_ORDER.indexOf(name) >= 0) handleControlEdited(name);
    });
    form.addEventListener('change', function (ev) {
      const name = ev.target && ev.target.name;
      if (FIELD_ORDER.indexOf(name) >= 0) handleControlEdited(name);
    });
    form.addEventListener('focusout', function (ev) {
      const name = ev.target && ev.target.name;
      if (name && INPUT_FIELDS[name]) {
        const err = validateField(name);
        if (err) setFieldError(name, err.message);
      }
    });

    resetBtn.addEventListener('click', function () {
      if (state.saving || !state.connected || !state.baseline) return;
      clearAllErrors();
      controlsFromSettings(state.baseline);
      updateControlLabels();
      state.dirtyCount = 0;
      renderStatus('clean', t('所有更改已保存'), '');
    });

    document.addEventListener('keydown', function (ev) {
      const key = typeof ev.key === 'string' ? ev.key.toLowerCase() : '';
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && key === 's') {
        ev.preventDefault();
        if (!dialog.open && state.connected && !state.saving && state.dirtyCount > 0) handleSave(false);
      }
    });

    browseBtn.addEventListener('click', handleBrowse);
    launchBtn.addEventListener('click', handleLaunch);

    const openButtons = document.querySelectorAll('[data-open-dir]');
    for (let i = 0; i < openButtons.length; i++) {
      (function (button) {
        button.addEventListener('click', function () { handleOpenDir(button); });
      })(openButtons[i]);
    }

    dialogCancel.addEventListener('click', function () {
      if (state.saving) return;
      setDialogBusy(false);
      if (dialog.open) {
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      }
    });
    dialogConfirm.addEventListener('click', function () {
      if (state.saving) return;
      setDialogBusy(true);
      handleSave(true);
    });
    dialog.addEventListener('cancel', function (ev) {
      if (state.saving) {
        ev.preventDefault();
        return;
      }
      setDialogBusy(false);
    });
    dialog.addEventListener('click', function (ev) {
      if (ev.target === dialog && !state.saving) {
        setDialogBusy(false);
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      }
    });
    dialog.addEventListener('close', function () {
      setDialogBusy(false);
      if (!state.saving && state.connected && state.dirtyCount > 0) saveBtn.focus();
    });

    fields.addEventListener('scroll', function () {
      window.requestAnimationFrame(updateActiveSection);
    }, { passive: true });
    window.addEventListener('resize', function () {
      window.requestAnimationFrame(updateActiveSection);
    }, { passive: true });

    boot().catch(handleBootError);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
