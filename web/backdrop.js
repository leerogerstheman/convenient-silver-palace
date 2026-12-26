/* CSP · local backdrop runtime + "界面外观" settings panel.
 * Strict CSP: external self-hosted script only; no eval, no inline handlers,
 * no remote requests. The only image bytes accepted are bounded data URLs
 * produced by the local Python bridge. Runtime pages receive only a basename
 * and decoded pixels; the full path stays in the settings form.
 */
(function () {
  'use strict';

  var root = document.documentElement;
  var MAX_DATA_URL = 3000000;
  var DATA_RE = /^data:image\/(?:webp|png|jpeg);base64,[A-Za-z0-9+/]+={0,2}$/;
  var FITS = ['cover', 'contain'];
  var POSITIONS = ['center', 'top', 'bottom', 'left', 'right'];
  var STYLE_VARS = ['--csp-backdrop-opacity', '--csp-backdrop-panel-opacity', '--csp-backdrop-scrim-opacity'];
  var current = emptyState();
  var generation = 0;
  var panel = null;

  function emptyState() {
    return { active: false, name: '', dataUrlBytes: 0, width: 0, height: 0,
             backgroundOpacity: 0, panelOpacity: 0, scrimOpacity: 0, fit: 'cover', position: 'center', error: null };
  }

  function isObject(value) { return !!value && typeof value === 'object'; }
  function has(obj, key) { return Object.prototype.hasOwnProperty.call(obj, key); }
  function clampUnit(value, fallback) {
    var n = typeof value === 'number' && isFinite(value) ? value : fallback;
    if (n < 0) n = 0; if (n > 1) n = 1;
    return Math.round(n * 10000) / 10000;
  }
  function validDataUrl(value) {
    return typeof value === 'string' && value.length <= MAX_DATA_URL && DATA_RE.test(value);
  }
  function safeName(value) {
    if (typeof value !== 'string') return '';
    return value.replace(/[\u0000-\u001f\u007f]/g, '').slice(0, 96);
  }

  function emitState() {
    try {
      document.dispatchEvent(new CustomEvent('csp:backdrop-changed', { detail: getState() }));
    } catch (err) { /* Event/CustomEvent unavailable must not break applying. */ }
  }

  function removeLayer() {
    var layer = document.getElementById('csp-backdrop');
    if (layer && layer.parentNode) layer.parentNode.removeChild(layer);
  }

  function reset() {
    generation += 1;
    removeLayer();
    if (root.hasAttribute('data-csp-backdrop')) root.removeAttribute('data-csp-backdrop');
    root.removeAttribute('data-csp-bg-fit');
    root.removeAttribute('data-csp-bg-position');
    for (var i = 0; i < STYLE_VARS.length; i += 1) root.style.removeProperty(STYLE_VARS[i]);
    current = emptyState();
    emitState();
    return false;
  }

  function apply(state) {
    if (!isObject(state) || state.active !== true || !validDataUrl(state.data_url)) {
      reset();
      return false;
    }
    if (!document.body) return false;
    var view = {
      active: true,
      name: safeName(state.filename),
      dataUrlBytes: 0,
      width: Math.max(0, Math.min(20000, Number(state.width) || 0)),
      height: Math.max(0, Math.min(20000, Number(state.height) || 0)),
      backgroundOpacity: clampUnit(state.background_opacity, 0.9),
      panelOpacity: clampUnit(state.panel_opacity, 0.9),
      scrimOpacity: clampUnit(state.scrim_opacity, 0.45),
      fit: FITS.indexOf(state.fit) >= 0 ? state.fit : 'cover',
      position: POSITIONS.indexOf(state.position) >= 0 ? state.position : 'center',
      error: null
    };
    generation += 1;
    var token = generation;
    var layer = document.getElementById('csp-backdrop');
    var img = document.getElementById('csp-backdrop-image');
    if (!layer) {
      layer = document.createElement('div');
      layer.id = 'csp-backdrop';
      layer.setAttribute('aria-hidden', 'true');
      img = document.createElement('img');
      img.id = 'csp-backdrop-image';
      img.alt = '';
      img.draggable = false;
      img.decoding = 'async';
      layer.appendChild(img);
      document.body.insertBefore(layer, document.body.firstChild);
    }
    if (!img) {
      img = layer.querySelector('img');
      if (!img) { reset(); return false; }
    }
    img.onload = function () {
      if (token !== generation) return;
      current.dataUrlBytes = state.data_url.length;
      emitState();
    };
    img.onerror = function () {
      if (token !== generation) return;
      reset();
      current.error = { code: 'render_failed' };
      emitState();
    };
    img.src = state.data_url;
    root.setAttribute('data-csp-backdrop', 'active');
    root.setAttribute('data-csp-bg-fit', view.fit);
    root.setAttribute('data-csp-bg-position', view.position);
    root.style.setProperty('--csp-backdrop-opacity', String(view.backgroundOpacity));
    root.style.setProperty('--csp-backdrop-panel-opacity', String(view.panelOpacity));
    root.style.setProperty('--csp-backdrop-scrim-opacity', String(view.scrimOpacity));
    view.dataUrlBytes = state.data_url.length;
    current = view;
    emitState();
    return true;
  }

  function getState() {
    return {
      active: current.active, filename: current.name, dataUrlBytes: current.dataUrlBytes,
      width: current.width, height: current.height,
      backgroundOpacity: current.backgroundOpacity, panelOpacity: current.panelOpacity,
      scrimOpacity: current.scrimOpacity, fit: current.fit, position: current.position,
      error: current.error || null
    };
  }

  /* Called by each page's existing private bridge facade. No new channel
   * object is registered: the page keeps its single whitelisted bridge. */
  function bindBridge(raw, invoke) {
    if (!raw || typeof invoke !== 'function' || !raw.appearance_changed ||
        typeof raw.appearance_changed.connect !== 'function') return;
    var refresh = function () {
      try {
        var pending = invoke(raw, 'get_appearance', [], 6000);
        if (pending && typeof pending.then === 'function') {
          pending.then(function (state) { if (isObject(state)) apply(state); }, function () {});
        }
      } catch (err) { /* appearance is independent of page business logic */ }
    };
    try { raw.appearance_changed.connect(refresh); } catch (err) { /* handled by refresh */ }
    refresh();
  }

  // ------------------------------------------------------------------ settings UI
  var I18N = {
    en: {
      sectionTitle: 'Interface appearance', sectionSub: 'Local backdrop image, opacity and theme-aware scrim',
      navLabel: 'Interface appearance',
      previewKicker: 'Live preview', defaultName: 'Moonlit Salon (default)',
      defaultMeta: 'No backdrop image is active. The interface stays exactly as it was.',
      meta: 'Source {sw}×{sh} · Preview {w}×{h} · {kb} KB',
      metaSmall: '{name} · {w}×{h} · {kb} KB',
      fieldImage: 'Local image', placeholder: 'Paste an absolute local path, e.g. D:\\Pictures\\background.png',
      browse: 'Browse…', clear: 'Clear image', revert: 'Revert to saved', defaults: 'Insert default values', save: 'Save appearance',
      help: 'Read only from this computer: PNG, JPG, JPEG, WebP or BMP. Nothing is uploaded or logged. Use the controls for a live preview; save to persist it across restarts.',
      opacity: 'Background image opacity', panelOpacity: 'Panel / card opacity', scrim: 'Theme scrim strength',
      opacityDesc: '0% is fully transparent; 100% is fully opaque. The default is 90%, similar to SRA.',
      panelDesc: 'Controls the surface behind text, not the text itself. 90% keeps cards readable while the image remains visible.',
      scrimDesc: 'Colours come from the active theme: a dark veil on the dark theme, a light veil on the light theme. 0–100%.',
      fit: 'Placement', fitCover: 'Fill the viewport (cover)', fitContain: 'Show the whole image (contain)',
      position: 'Anchor position', posCenter: 'Center', posTop: 'Top', posBottom: 'Bottom', posLeft: 'Left', posRight: 'Right',
      badgeDefault: 'Default theme', badgeActive: 'Applied', badgePreview: 'Live preview', badgeError: 'Unavailable', badgePending: 'Default · unsaved',
      statusLoading: 'Reading appearance settings…', statusClean: 'Saved and applied to the open pages.',
      statusDirty: 'Live preview only · changes are not saved yet.', statusSaving: 'Saving and applying…',
      statusPreviewing: 'Preparing preview…', statusInvalid: 'Not saved · the preview fell back to the default theme.',
      statusSaved: 'Appearance saved and applied.', statusUnavailable: 'Appearance settings are unavailable.', statusReverted: 'Reverted to the saved appearance.',
      statusDefaults: 'Default values inserted. Save to persist them.',
      errTransport: 'The local appearance bridge did not respond. Please try again.',
      errRender: 'The preview could not be rendered; the default theme was restored.',
      errMissing: 'Background image not found. Check the path or choose another file.',
      errUnsupported: 'Unsupported image format. Choose a PNG, JPG, JPEG, WebP or BMP file.',
      errGeneric: 'Could not apply this background. The default theme was restored.',
      imageAlt: 'Selected local backdrop preview'
    },
    zh: {
      sectionTitle: '界面外观', sectionSub: '本机底层图片、透明度与随主题变化的遮罩',
      navLabel: '界面外观',
      previewKicker: '实时预览', defaultName: '月夜银厅（默认）',
      defaultMeta: '未启用底层图片，界面保持原样。',
      meta: '源图 {sw}×{sh} · 预览 {w}×{h} · {kb} KB',
      metaSmall: '{name} · {w}×{h} · {kb} KB',
      fieldImage: '本机图片', placeholder: '粘贴本机图片的绝对路径，例如 D:\\Pictures\\background.png',
      browse: '浏览…', clear: '清除背景', revert: '还原为已保存', defaults: '填入默认值', save: '保存外观',
      help: '只从本机读取 PNG、JPG、JPEG、WebP 或 BMP；不上传、不写日志。拖动滑块可实时预览，点击“保存外观”后持久化，重启后仍然生效。',
      opacity: '背景图不透明度', panelOpacity: '面板 / 控制卡不透明度', scrim: '主题遮罩强度',
      opacityDesc: '0% 完全透明，100% 完全不透；默认 90%，与 SRA 的默认观感相近。',
      panelDesc: '只调面板表面，不淡化文字；默认 90%，既透出底图又保持卡片可读。',
      scrimDesc: '遮罩颜色由当前主题决定：黑夜主题叠暗色，白天主题叠亮色，强度 0–100%。',
      fit: '铺放方式', fitCover: '铺满窗口（cover）', fitContain: '完整显示（contain）',
      position: '对齐位置', posCenter: '居中', posTop: '顶部', posBottom: '底部', posLeft: '左侧', posRight: '右侧',
      badgeDefault: '默认主题', badgeActive: '已应用', badgePreview: '实时预览', badgeError: '不可用', badgePending: '默认 · 未保存',
      statusLoading: '正在读取外观设置…', statusClean: '已保存并应用到已打开的页面。',
      statusDirty: '仅实时预览 · 更改尚未保存。', statusSaving: '正在保存并应用…',
      statusPreviewing: '正在生成预览…', statusInvalid: '未保存 · 预览已回退到默认主题。',
      statusSaved: '外观已保存并应用。', statusUnavailable: '外观设置服务当前不可用。', statusReverted: '已还原为上次保存的设置。',
      statusDefaults: '已填入默认值，保存后生效。',
      errTransport: '本地外观桥接没有响应，请重试。',
      errRender: '预览渲染失败，已恢复默认主题。', errMissing: '找不到背景图片，请检查路径或重新选择。',
      errUnsupported: '不支持的图片格式，请选择 PNG、JPG、JPEG、WebP 或 BMP。',
      errGeneric: '无法应用这张背景图，已恢复默认主题。', imageAlt: '所选本机底层图片预览'
    }
  };

  var LANG_ATTRS = ['data-bg-i18n', 'data-bg-placeholder', 'data-bg-aria', 'data-bg-alt'];
  var FIELD_KEYS = ['background_image', 'background_opacity', 'panel_opacity', 'scrim_opacity', 'background_fit', 'background_position'];
  var ERROR_FALLBACK = {
    not_found: 'errMissing', unsupported_format: 'errUnsupported', format_mismatch: 'errUnsupported',
    decode_failed: 'errGeneric', too_large: 'errGeneric', too_many_pixels: 'errGeneric',
    render_failed: 'errRender', transport_error: 'errTransport', timeout: 'errTransport'
  };

  function copy(obj) {
    var out = {};
    for (var i = 0; i < FIELD_KEYS.length; i += 1) out[FIELD_KEYS[i]] = obj[FIELD_KEYS[i]];
    return out;
  }
  function normalizeClient(raw, fallback) {
    var src = isObject(raw) ? raw : {};
    var base = isObject(fallback) ? fallback : {};
    function unit(v, fb) {
      var n = typeof v === 'number' && isFinite(v) ? v : fb;
      return Math.round(Math.max(0, Math.min(1, n)) * 10000) / 10000;
    }
    return {
      background_image: typeof src.background_image === 'string' ? src.background_image : String(base.background_image || ''),
      background_opacity: unit(src.background_opacity, unit(base.background_opacity, 0.9)),
      panel_opacity: unit(src.panel_opacity, unit(base.panel_opacity, 0.9)),
      scrim_opacity: unit(src.scrim_opacity, unit(base.scrim_opacity, 0.45)),
      background_fit: FITS.indexOf(src.background_fit) >= 0 ? src.background_fit : (FITS.indexOf(base.background_fit) >= 0 ? base.background_fit : 'cover'),
      background_position: POSITIONS.indexOf(src.background_position) >= 0 ? src.background_position : (POSITIONS.indexOf(base.background_position) >= 0 ? base.background_position : 'center')
    };
  }
  function equalDraft(a, b) {
    for (var i = 0; i < FIELD_KEYS.length; i += 1) {
      var k = FIELD_KEYS[i];
      if (typeof a[k] === 'number' || typeof b[k] === 'number') {
        if (Math.abs(Number(a[k]) - Number(b[k])) > 0.000001) return false;
      } else if (String(a[k]) !== String(b[k])) return false;
    }
    return true;
  }
  function formatKb(bytes) {
    var kb = Math.max(0, Number(bytes) || 0) / 1024;
    return kb >= 1024 ? (kb / 1024).toFixed(2) + ' MB' : Math.max(1, Math.round(kb)) + ' KB';
  }

  async function mountSettings(api) {
    if (panel || !api || typeof api.getAppearanceSettings !== 'function') return;
    var form = document.getElementById('settingsForm');
    var pathInput = document.getElementById('bgImagePath');
    if (!form || !pathInput) return;
    var refs = {
      fields: document.getElementById('fields'), path: pathInput,
      browse: document.getElementById('bgBrowse'), clear: document.getElementById('bgClear'),
      revert: document.getElementById('bgRevert'), defaults: document.getElementById('bgDefaults'), save: document.getElementById('bgSave'),
      opacity: document.getElementById('bgOpacity'), opacityValue: document.getElementById('bgOpacityValue'),
      panelOpacity: document.getElementById('bgPanelOpacity'), panelValue: document.getElementById('bgPanelValue'),
      scrim: document.getElementById('bgScrim'), scrimValue: document.getElementById('bgScrimValue'),
      fit: document.getElementById('bgFit'), position: document.getElementById('bgPosition'),
      thumb: document.getElementById('bgThumb'), thumbWrap: document.getElementById('bgThumbWrap'), thumbEmpty: document.getElementById('bgThumbEmpty'),
      name: document.getElementById('bgCurrentName'), meta: document.getElementById('bgCurrentMeta'), badge: document.getElementById('bgBadge'),
      error: document.getElementById('bgError'), status: document.getElementById('bgStatus'), kicker: document.getElementById('bgKicker')
    };
    if (!refs.browse || !refs.save || !refs.opacity || !refs.fit) return;
    panel = {
      api: api, refs: refs, lang: 'zh', connected: false, busy: false, previewing: false, browsing: false,
      dirty: false, invalid: false, error: null, timer: null, previewSeq: 0,
      saved: null, draft: null, defaults: null, savedRuntime: null, runtime: null
    };
    bindSettingsEvents();
    setControlsBusy(true);
    t('statusLoading');
    try {
      var res = await api.getAppearanceSettings();
      if (!res || res.ok !== true) {
        panel.error = isObject(res && res.error) ? res.error : { code: 'unavailable' };
        setError(errorText(panel.error)); setStatus(t('statusUnavailable'), true); setBadge('error'); return;
      }
      panel.connected = true;
      panel.lang = res.language === 'en' ? 'en' : 'zh';
      applyLanguage();
      var defaults = normalizeClient(res.defaults, {});
      panel.defaults = defaults;
      panel.saved = normalizeClient(res.settings, defaults);
      panel.draft = copy(panel.saved);
      panel.savedRuntime = res.runtime || null;
      panel.runtime = res.runtime || null;
      panel.invalid = !!(panel.runtime && panel.runtime.error && panel.saved.background_image);
      panel.error = panel.invalid ? panel.runtime.error : null;
      syncControls();
      applyRuntime(panel.invalid ? { active: false } : panel.runtime);
      renderRuntime(panel.invalid ? null : panel.runtime, false);
      if (panel.invalid) { setError(errorText(panel.error)); setStatus(t('statusInvalid'), true); }
      setControlsBusy(false);
      updateUi();
    } catch (err) {
      panel.error = { code: 'transport_error' };
      setError(t('errTransport')); setStatus(t('statusUnavailable'), true); setBadge('error');
    }
  }

  function t(key, vars) {
    var lang = panel && panel.lang === 'en' ? 'en' : 'zh';
    var bank = I18N[lang] || I18N.zh;
    var out = typeof bank[key] === 'string' ? bank[key] : key;
    if (vars && typeof vars === 'object') {
      var names = Object.keys(vars);
      for (var i = 0; i < names.length; i += 1) out = out.split('{' + names[i] + '}').join(String(vars[names[i]]));
    }
    return out;
  }

  function applyLanguage() {
    if (!panel) return;
    var refs = panel.refs;
    for (var a = 0; a < LANG_ATTRS.length; a += 1) {
      var attr = LANG_ATTRS[a];
      var nodes = document.querySelectorAll('[' + attr + ']');
      for (var i = 0; i < nodes.length; i += 1) {
        var node = nodes[i];
        var key = node.getAttribute(attr);
        var val = t(key);
        if (val === key) continue;
        if (attr === 'data-bg-i18n') node.textContent = val;
        else if (attr === 'data-bg-placeholder') node.setAttribute('placeholder', val);
        else if (attr === 'data-bg-aria') node.setAttribute('aria-label', val);
        else if (attr === 'data-bg-alt') refs.thumb.setAttribute('alt', val);
      }
    }
  }

  function setControlsBusy(busy) {
    if (!panel) return;
    var r = panel.refs;
    var disabled = busy || !panel.connected;
    [r.path, r.browse, r.clear, r.opacity, r.panelOpacity, r.scrim, r.fit, r.position, r.defaults].forEach(function (el) { if (el) el.disabled = disabled; });
    r.revert.disabled = disabled || !panel.dirty;
    r.save.disabled = disabled || !panel.dirty || panel.invalid || panel.previewing;
    r.save.setAttribute('aria-busy', panel.busy ? 'true' : 'false');
    if (r.browse) r.browse.disabled = disabled || panel.browsing;
  }

  function updateUi() {
    if (!panel) return;
    var dirty = !equalDraft(panel.draft, panel.saved);
    panel.dirty = dirty;
    setControlsBusy(panel.busy);
    if (panel.busy) return;
    if (panel.error && panel.invalid) {
      setStatus(panel.previewing ? t('statusPreviewing') : t('statusInvalid'), true);
      setBadge('error');
    } else if (panel.previewing) {
      setStatus(t('statusPreviewing'), false);
    } else if (dirty) {
      setStatus(t('statusDirty'), false);
      setBadge(panel.runtime && panel.runtime.active ? 'preview' : 'pending');
    } else {
      setStatus(t('statusClean'), false);
      setBadge(panel.runtime && panel.runtime.active ? 'active' : 'default');
    }
  }

  function setStatus(text, isError) {
    if (!panel || !panel.refs.status) return;
    panel.refs.status.textContent = text;
    panel.refs.status.dataset.tone = isError ? 'error' : 'info';
  }
  function setError(text) {
    if (!panel) return;
    var el = panel.refs.error;
    if (!el) return;
    if (text) { el.textContent = text; el.hidden = false; if (panel.refs.path) panel.refs.path.setAttribute('aria-invalid', 'true'); }
    else { el.textContent = ''; el.hidden = true; if (panel.refs.path) panel.refs.path.removeAttribute('aria-invalid'); }
  }
  function setBadge(kind) {
    if (!panel) return;
    var badge = panel.refs.badge;
    if (!badge) return;
    badge.dataset.tone = kind;
    if (kind === 'error') badge.textContent = t('badgeError');
    else if (kind === 'preview') badge.textContent = t('badgePreview');
    else if (kind === 'pending') badge.textContent = t('badgePending');
    else if (kind === 'active') badge.textContent = t('badgeActive');
    else badge.textContent = t('badgeDefault');
  }
  function errorText(err) {
    if (err && typeof err.message === 'string' && err.message) return err.message;
    var code = err && typeof err.code === 'string' ? err.code : '';
    return t(ERROR_FALLBACK[code] || 'errGeneric');
  }

  function copyError(err) {
    if (!isObject(err)) return null;
    return {
      code: typeof err.code === 'string' ? err.code : 'error',
      message: typeof err.message === 'string' ? err.message.slice(0, 1000) : '',
      filename: safeName(err.filename || '')
    };
  }

  function syncControls() {
    if (!panel) return;
    var r = panel.refs, d = panel.draft;
    r.path.value = d.background_image;
    r.opacity.value = String(Math.round(d.background_opacity * 100));
    r.panelOpacity.value = String(Math.round(d.panel_opacity * 100));
    r.scrim.value = String(Math.round(d.scrim_opacity * 100));
    r.opacityValue.textContent = r.opacity.value + '%';
    r.panelValue.textContent = r.panelOpacity.value + '%';
    r.scrimValue.textContent = r.scrim.value + '%';
    r.fit.value = d.background_fit;
    r.position.value = d.background_position;
  }

  function readControls() {
    var r = panel.refs;
    return normalizeClient({
      background_image: r.path.value.trim(),
      background_opacity: Number(r.opacity.value) / 100,
      panel_opacity: Number(r.panelOpacity.value) / 100,
      scrim_opacity: Number(r.scrim.value) / 100,
      background_fit: r.fit.value, background_position: r.position.value
    }, panel.draft || {});
  }

  function applyRuntime(runtime) {
    if (runtime && runtime.active === true) {
      // Reuse the same state validator as runtime pages; no second decoder.
      return apply(runtime);
    }
    reset();
    return false;
  }

  function renderRuntime(runtime, dirty) {
    if (!panel) return;
    var r = panel.refs, valid = runtime && runtime.active === true && validDataUrl(runtime.data_url);
    var err = runtime && runtime.error ? copyError(runtime.error) : null;
    if (valid) {
      r.thumb.src = runtime.data_url;
      r.thumb.alt = t('imageAlt');
      r.thumb.hidden = false;
      if (r.thumbEmpty) r.thumbEmpty.hidden = true;
      r.thumbWrap.dataset.state = 'ready';
      r.name.textContent = safeName(runtime.filename) || t('defaultName');
      r.meta.textContent = t('meta', {
        sw: runtime.source_width || runtime.width || 0, sh: runtime.source_height || runtime.height || 0,
        w: runtime.width || 0, h: runtime.height || 0, kb: formatKb(runtime.encoded_bytes || 0)
      });
      return;
    }
    r.thumb.hidden = true;
    r.thumb.removeAttribute('src');
    r.thumb.alt = '';
    if (r.thumbEmpty) r.thumbEmpty.hidden = false;
    if (err) {
      r.thumbWrap.dataset.state = 'error';
      r.name.textContent = err.filename || t('defaultName');
      r.meta.textContent = errorText(err);
    } else {
      r.thumbWrap.dataset.state = 'empty';
      r.name.textContent = t('defaultName');
      r.meta.textContent = t('defaultMeta');
    }
  }

  function schedulePreview(delay) {
    if (!panel || !panel.connected || panel.busy) return;
    if (panel.timer !== null) { clearTimeout(panel.timer); panel.timer = null; }
    panel.timer = setTimeout(function () { panel.timer = null; previewNow(); }, Math.max(0, Number(delay) || 0));
  }

  async function previewNow() {
    if (!panel || !panel.connected || panel.busy) return;
    if (panel.timer !== null) { clearTimeout(panel.timer); panel.timer = null; }
    panel.draft = readControls();
    panel.error = null;
    setError('');
    panel.invalid = false;
    panel.previewing = true;
    var seq = ++panel.previewSeq;
    updateUi();
    var res;
    try { res = await panel.api.previewAppearance(copy(panel.draft)); }
    catch (err) { res = { ok: false, error: { code: 'transport_error' } }; }
    if (!panel || seq !== panel.previewSeq) return;
    panel.previewing = false;
    if (res && res.ok === true && isObject(res.appearance)) {
      panel.invalid = false; panel.error = null;
      panel.runtime = res.appearance;
      applyRuntime(res.appearance);
      renderRuntime(res.appearance, panel.dirty);
      setError('');
    } else {
      var err = copyError(res && res.error) || { code: 'error' };
      panel.invalid = true; panel.error = err;
      panel.runtime = { active: false, error: err };
      reset();
      renderRuntime(panel.runtime, true);
      setError(errorText(err));
    }
    updateUi();
  }

  async function saveCurrent() {
    if (!panel || !panel.connected || panel.busy) return;
    if (panel.timer !== null) { clearTimeout(panel.timer); panel.timer = null; }
    panel.draft = readControls();
    if (panel.previewing) return;
    panel.busy = true;
    panel.error = null;
    setError('');
    setControlsBusy(true);
    setBadge('active'); setStatus(t('statusSaving'), false);
    var res;
    try { res = await panel.api.saveAppearance(copy(panel.draft)); }
    catch (err) { res = { ok: false, error: { code: 'transport_error' } }; }
    panel.busy = false;
    if (!panel) return;
    if (res && res.ok === true) {
      panel.invalid = false; panel.error = null;
      panel.saved = normalizeClient(res.settings || panel.draft, panel.defaults || {});
      panel.draft = copy(panel.saved);
      panel.runtime = res.appearance || null;
      panel.savedRuntime = panel.runtime;
      syncControls();
      applyRuntime(panel.runtime);
      renderRuntime(panel.runtime, false);
      updateUi();
      var notices = Array.isArray(res.notices) ? res.notices.filter(function (n) { return typeof n === 'string' && n; }) : [];
      setStatus(t('statusSaved') + (notices.length ? ' ' + notices.join(' · ') : ''), false);
      setBadge(panel.runtime && panel.runtime.active ? 'active' : 'default');
      return;
    }
    var err = copyError(res && res.error) || { code: 'error' };
    panel.invalid = true; panel.error = err;
    panel.runtime = { active: false, error: err };
    reset();
    renderRuntime(panel.runtime, true);
    setError(errorText(err));
    updateUi();
    if (panel.refs.status) panel.refs.status.textContent = t('statusInvalid');
  }

  function revertDraft() {
    if (!panel || !panel.connected || panel.busy) return;
    if (panel.timer !== null) { clearTimeout(panel.timer); panel.timer = null; }
    panel.draft = copy(panel.saved);
    syncControls();
    // Preview the saved candidate so a file changed/deleted on disk is noticed.
    panel.previewSeq += 1;
    panel.previewing = true;
    setError('');
    updateUi();
    (async function () {
      var seq = panel.previewSeq;
      var res;
      try { res = await panel.api.previewAppearance(copy(panel.draft)); }
      catch (err) { res = { ok: false, error: { code: 'transport_error' } }; }
      if (!panel || seq !== panel.previewSeq) return;
      panel.previewing = false;
      if (res && res.ok === true) {
        panel.invalid = false; panel.error = null; panel.runtime = res.appearance;
        applyRuntime(res.appearance); renderRuntime(res.appearance, false);
        setError(''); if (panel.refs.status) panel.refs.status.textContent = t('statusReverted');
      } else {
        var err = copyError(res && res.error) || { code: 'error' };
        panel.invalid = true; panel.error = err; panel.runtime = { active: false, error: err };
        reset(); renderRuntime(panel.runtime, true); setError(errorText(err));
      }
      updateUi();
    })();
  }

  function fillDefaults() {
    if (!panel || !panel.connected || panel.busy) return;
    panel.draft = normalizeClient(panel.defaults || {}, {});
    syncControls();
    panel.previewSeq += 1;
    panel.previewing = true;
    panel.error = null; setError('');
    updateUi();
    (async function () {
      var seq = panel.previewSeq;
      var res;
      try { res = await panel.api.previewAppearance(copy(panel.draft)); }
      catch (err) { res = { ok: false, error: { code: 'transport_error' } }; }
      if (!panel || seq !== panel.previewSeq) return;
      panel.previewing = false;
      if (res && res.ok === true) {
        panel.invalid = false; panel.error = null; panel.runtime = res.appearance;
        applyRuntime(res.appearance); renderRuntime(res.appearance, true);
        setError(''); if (panel.refs.status) panel.refs.status.textContent = t('statusDefaults');
      }
      updateUi();
    })();
  }

  function bindSettingsEvents() {
    var r = panel.refs;
    r.opacity.addEventListener('input', function () {
      r.opacityValue.textContent = r.opacity.value + '%'; panel.draft = readControls(); schedulePreview(70);
    });
    r.panelOpacity.addEventListener('input', function () {
      r.panelValue.textContent = r.panelOpacity.value + '%'; panel.draft = readControls(); schedulePreview(70);
    });
    r.scrim.addEventListener('input', function () {
      r.scrimValue.textContent = r.scrim.value + '%'; panel.draft = readControls(); schedulePreview(70);
    });
    r.fit.addEventListener('change', function () { panel.draft = readControls(); schedulePreview(0); });
    r.position.addEventListener('change', function () { panel.draft = readControls(); schedulePreview(0); });
    r.path.addEventListener('input', function () { panel.draft = readControls(); schedulePreview(550); });
    r.path.addEventListener('change', function () { if (panel.timer !== null) { clearTimeout(panel.timer); panel.timer = null; } previewNow(); });
    r.path.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); previewNow(); }
    });
    r.browse.addEventListener('click', async function () {
      if (!panel || !panel.connected || panel.busy || panel.browsing) return;
      panel.browsing = true; setControlsBusy(false);
      var result;
      try { result = await panel.api.chooseBackground(r.path.value.trim()); }
      catch (err) { result = { ok: false, error: { code: 'transport_error' } }; }
      if (!panel) return;
      panel.browsing = false;
      if (result && result.ok === true && !result.cancelled && typeof result.path === 'string') {
        r.path.value = result.path; panel.draft = readControls(); previewNow();
      } else if (!result || result.ok !== true) {
        panel.error = copyError(result && result.error); setError(errorText(panel.error)); updateUi();
      } else { updateUi(); }
    });
    r.clear.addEventListener('click', function () {
      if (!panel || panel.busy) return;
      r.path.value = ''; panel.draft = readControls(); previewNow();
    });
    r.revert.addEventListener('click', revertDraft);
    r.defaults.addEventListener('click', fillDefaults);
    r.save.addEventListener('click', saveCurrent);
  }

  Object.defineProperty(window, 'CspBackdrop', {
    value: Object.freeze({
      apply: apply, reset: reset, getState: getState,
      bind: bindBridge, mountSettings: mountSettings
    }),
    writable: false, configurable: false, enumerable: false
  });
})();
