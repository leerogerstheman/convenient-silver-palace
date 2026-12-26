/* CSP · Independent Tasks page controller.
 * Strict CSP: external script only, no eval, no inline handlers, no HTML-string sinks.
 * Every dynamic value (route metadata, task output, OCR text, file names,
 * dialog copy) is written through textContent / DOM nodes. */
(function () {
  'use strict';

  var SVG_NS = document.querySelector('svg').namespaceURI;
  var SINGLE_ORDER = ['auto.stamina', 'auto.vine', 'auto.coffee', 'gift', 'reward.estate', 'reward.roaming', 'hotel'];
  var TOOL_ORDER = ['back_world', 'menu', 'shot', 'ocr', 'record', 'play'];
  var STATUS_KEYS = { ok: '完成', skip: '跳过', warn: '警告', mismatch: '不符', fail: '失败', planned: '计划', pending: '等待', running: '运行中' };
  var STATUS_TONES = { ok: 'ok', skip: 'muted', warn: 'warn', mismatch: 'danger', fail: 'danger', planned: 'muted', pending: 'muted', running: 'running' };
  var FINISH_PILL = { ok: '已完成', warn: '注意', mismatch: '有差异', failed: '失败', cancelled: '已取消' };
  var FINISH_TONE = { ok: 'ok', warn: 'warn', mismatch: 'danger', failed: 'danger', cancelled: 'muted' };
  var FIELD_LABELS = { expected: '预期', actual: '实际', detail: '备注' };

  var doc = document;
  var html = doc.documentElement;

  function byId(id) { return doc.getElementById(id); }

  var els = {
    html: html,
    statePill: byId('statePill'), statePillText: byId('statePillText'),
    envAdmin: byId('envAdmin'), envAdminValue: byId('envAdminValue'),
    envGame: byId('envGame'), envGameValue: byId('envGameValue'),
    gateNote: byId('gateNote'), gateNoteText: byId('gateNoteText'),
    main: byId('main'),
    routeList: byId('routeList'), routeMeta: byId('routeMeta'),
    gatherHint: byId('gatherHint'), routesMark: byId('routesMark'), btnGather: byId('btnGather'),
    singleMeta: byId('singleMeta'), singleGrid: byId('singleGrid'),
    console: byId('console'), jobPill: byId('jobPill'), jobPillText: byId('jobPillText'),
    consoleBody: byId('consoleBody'),
    toolGrid: byId('toolGrid'), pinInput: byId('pinInput'), btnTeleport: byId('btnTeleport'),
    bridgeDot: byId('bridgeDot'), bridgeText: byId('bridgeText'), versionText: byId('versionText'),
    dialog: byId('confirmDialog'), dlgTitle: byId('dlgTitle'), dlgBody: byId('dlgBody'),
    dlgDetail: byId('dlgDetail'), dlgNote: byId('dlgNote'), dlgCancel: byId('dlgCancel'),
    dlgConfirm: byId('dlgConfirm'), dlgClose: byId('dlgClose'),
    toast: byId('toast')
  };

  var state = {
    api: null, labels: {}, lang: 'zh', view: null, seq: -1, booted: false, offline: false,
    pendingRoute: null, pendingAction: null, stopPending: false,
    confirm: null, confirmBusy: false,
    routeRefs: new Map(), routeKey: null, actionRefs: {},
    elapsedNode: null, baseElapsed: 0, baseAt: 0,
    toastTimer: null, tickTimer: null
  };

  // ------------------------------------------------------------------ helpers
  function own(obj, key) { return Object.prototype.hasOwnProperty.call(obj, key); }

  function label(key, fallback) {
    if (own(state.labels, key) && typeof state.labels[key] === 'string') return state.labels[key];
    return typeof fallback === 'string' ? fallback : key;
  }

  function fmt(template, params) {
    var out = String(template);
    if (!params) return out;
    Object.keys(params).forEach(function (k) {
      out = out.split('{' + k + '}').join(String(params[k]));
    });
    return out;
  }

  function el(tag, cls, text) {
    var node = doc.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function icon(name, cls) {
    var svg = doc.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('class', 'icon' + (cls ? ' ' + cls : ''));
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    if (typeof name === 'string' && /^[a-z0-9_-]+$/.test(name)) {
      var use = doc.createElementNS(SVG_NS, 'use');
      use.setAttribute('href', '#i-' + name);
      svg.appendChild(use);
    }
    return svg;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function showToast(text, isError) {
    if (!text) return;
    els.toast.textContent = String(text);
    els.toast.className = 'toast' + (isError ? ' is-error' : '');
    els.toast.hidden = false;
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { els.toast.hidden = true; state.toastTimer = null; }, 4200);
  }

  function errorText(resp) {
    if (resp && resp.error && typeof resp.error.message === 'string' && resp.error.message) return resp.error.message;
    if (resp && resp.error && resp.error.code === 'timeout') return label('页面请求已发送，但未在限定时间内收到响应。');
    if (resp && resp.error && resp.error.code === 'transport_error') return label('连接中断');
    return label('后端执行请求时出错，请查看日志。');
  }

  function showError(resp) { showToast(errorText(resp), true); }

  function fmtElapsed(ms) {
    var total = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
    var h = Math.floor(total / 3600);
    var m = Math.floor((total % 3600) / 60);
    var s = total % 60;
    function two(n) { return n < 10 ? '0' + n : String(n); }
    return h > 0 ? h + ':' + two(m) + ':' + two(s) : two(m) + ':' + two(s);
  }

  // ------------------------------------------------------------------ i18n
  function applyLabels(labels, language) {
    state.labels = labels && typeof labels === 'object' ? labels : {};
    state.lang = language === 'en' ? 'en' : 'zh';
    html.lang = state.lang === 'en' ? 'en' : 'zh-CN';
    var nodes = doc.querySelectorAll('[data-i18n]');
    for (var i = 0; i < nodes.length; i++) {
      var key = nodes[i].getAttribute('data-i18n');
      if (own(state.labels, key) && typeof state.labels[key] === 'string') nodes[i].textContent = state.labels[key];
    }
    nodes = doc.querySelectorAll('[data-i18n-aria]');
    for (i = 0; i < nodes.length; i++) {
      key = nodes[i].getAttribute('data-i18n-aria');
      if (own(state.labels, key) && typeof state.labels[key] === 'string') nodes[i].setAttribute('aria-label', state.labels[key]);
    }
    nodes = doc.querySelectorAll('[data-i18n-placeholder]');
    for (i = 0; i < nodes.length; i++) {
      key = nodes[i].getAttribute('data-i18n-placeholder');
      if (own(state.labels, key) && typeof state.labels[key] === 'string') nodes[i].setAttribute('placeholder', state.labels[key]);
    }
    nodes = doc.querySelectorAll('[data-i18n-title]');
    for (i = 0; i < nodes.length; i++) {
      key = nodes[i].getAttribute('data-i18n-title');
      if (own(state.labels, key) && typeof state.labels[key] === 'string') nodes[i].setAttribute('title', state.labels[key]);
    }
    doc.title = label('独立任务', '独立任务') + ' · Silver Palace';
    if (state.view) renderAll(state.view);
  }

  // ------------------------------------------------------------------ header
  function renderHeader(view) {
    var ctx = view.context || {};
    els.envAdmin.dataset.on = ctx.admin ? 'true' : 'false';
    els.envAdminValue.textContent = label(ctx.admin ? '已授权' : '未授权');
    els.envGame.dataset.on = ctx.game ? 'true' : 'unknown';
    els.envGameValue.textContent = ctx.game ? label('已连接') : label('未检测');

    var job = view.job;
    var tone = 'idle';
    var pill = label('空闲');
    if (view.phase === 'running') { tone = 'running'; pill = label('运行中'); }
    else if (view.phase === 'stopping') { tone = 'warn'; pill = label('正在停止…'); }
    else if (view.phase === 'finished' && job) {
      var st = FINISH_PILL[job.status] ? job.status : 'failed';
      tone = FINISH_TONE[st]; pill = label(FINISH_PILL[st]);
    } else if (ctx.busy_other) { tone = 'warn'; pill = label('其他任务运行中'); }
    els.statePill.dataset.tone = tone;
    els.statePillText.textContent = pill;

    if (typeof view.gate_notice === 'string' && view.gate_notice) {
      els.gateNoteText.textContent = view.gate_notice;
      els.gateNote.hidden = false;
    } else {
      els.gateNoteText.textContent = '';
      els.gateNote.hidden = true;
    }
    els.bridgeDot.dataset.connected = 'true';
    els.bridgeText.textContent = label('已连接');
    els.versionText.textContent = typeof view.version === 'string' && view.version ? view.version : 'v0.2 Beta';
  }

  // ------------------------------------------------------------------ routes
  function buildRoutes(view) {
    var routes = Array.isArray(view.routes) ? view.routes : [];
    clear(els.routeList);
    state.routeRefs.clear();
    state.routeKey = routes.map(function (r) { return r.id; }).join('\u001f');
    if (!routes.length) {
      els.routeList.appendChild(el('p', 'inline-empty', label('还没有路线预设。')));
      return;
    }
    routes.forEach(function (route, index) {
      var row = el('label', 'route-row');
      row.dataset.routeId = route.id;
      var input = el('input', 'route-input');
      input.type = 'checkbox';
      input.setAttribute('aria-describedby', 'route-desc-' + index);
      var box = el('span', 'route-box');
      box.setAttribute('aria-hidden', 'true');
      box.appendChild(icon('check'));
      var glyph = el('span', 'route-glyph');
      glyph.setAttribute('aria-hidden', 'true');
      glyph.appendChild(icon('leaf'));
      var main = el('span', 'route-main');
      var titleLine = el('span', 'route-title-line');
      var name = el('strong', 'route-name');
      var badge = el('span', 'route-badge');
      titleLine.appendChild(name);
      titleLine.appendChild(badge);
      var facts = el('span', 'route-facts');
      var factMat = el('span', 'route-fact');
      factMat.appendChild(el('span', 'fact-k', label('材料')));
      var matVal = el('span', 'fact-v');
      factMat.appendChild(matVal);
      var dot = el('i', 'fact-dot');
      dot.setAttribute('aria-hidden', 'true');
      var factReg = el('span', 'route-fact');
      factReg.appendChild(el('span', 'fact-k', label('区域')));
      var regVal = el('span', 'fact-v');
      factReg.appendChild(regVal);
      facts.appendChild(factMat);
      facts.appendChild(dot);
      facts.appendChild(factReg);
      var summary = el('span', 'route-summary');
      summary.id = 'route-desc-' + index;
      main.appendChild(titleLine);
      main.appendChild(facts);
      main.appendChild(summary);
      row.appendChild(input);
      row.appendChild(box);
      row.appendChild(glyph);
      row.appendChild(main);
      var ref = { id: route.id, row: row, input: input, name: name, badge: badge, matVal: matVal,
                  regVal: regVal, summary: summary, factMat: factMat, factReg: factReg };
      input.addEventListener('change', function () { onRouteToggle(ref, input.checked); });
      state.routeRefs.set(route.id, ref);
      els.routeList.appendChild(row);
    });
  }

  function updateRouteRow(ref, route) {
    var locked = !route.enabled || !!state.pendingRoute;
    ref.row.dataset.selected = route.selected ? 'true' : 'false';
    ref.row.dataset.recorded = route.recorded ? 'true' : 'false';
    ref.row.dataset.enabled = route.enabled ? 'true' : 'false';
    ref.row.title = route.reason_text || '';
    ref.input.checked = !!route.selected;
    ref.input.disabled = locked;
    ref.name.textContent = route.name || route.id;
    ref.name.title = route.name || route.id;
    ref.matVal.textContent = route.material || '—';
    ref.regVal.textContent = route.region || '—';
    ref.factMat.hidden = !route.material;
    ref.factReg.hidden = !route.region;
    ref.summary.textContent = route.summary || '';
    ref.summary.hidden = !route.summary;
    ref.badge.textContent = route.recorded ? label('已录制 · 可运行') : label('草稿 · 需录制');
    ref.badge.dataset.tone = route.recorded ? 'ok' : 'warn';
  }

  function updateRoutes(view) {
    var routes = Array.isArray(view.routes) ? view.routes : [];
    var key = routes.map(function (r) { return r.id; }).join('\u001f');
    if (key !== state.routeKey) buildRoutes(view);
    var meta = fmt(label('{n} 条预设'), { n: routes.length });
    els.routeMeta.textContent = routes.length ? meta : '0';
    routes.forEach(function (route) {
      var ref = state.routeRefs.get(route.id);
      if (ref) updateRouteRow(ref, route);
    });
    var act = view.actions && view.actions.gather;
    var pending = !!state.pendingAction;
    var enabled = !!(act && act.enabled && !pending);
    els.btnGather.disabled = !enabled;
    els.btnGather.dataset.running = act && act.running ? 'true' : 'false';
    els.btnGather.setAttribute('aria-busy', state.pendingAction === 'gather' ? 'true' : 'false');
    var hintTone = 'ready';
    var hint = '';
    // Ready state needs no sentence: the checked route and the gold button say what happens.
    if (act && act.running) { hintTone = 'running'; hint = label('任务正在运行，请先等待或停止当前任务。'); }
    else if (act && act.enabled) { hint = ''; }
    else if (act && act.reason === 'no_routes') { hintTone = 'locked'; hint = label('先在上方勾选至少一条可运行的路线。'); }
    else if (act) { hintTone = 'locked'; hint = act.reason_text || label('任务正在运行，请先等待或停止当前任务。'); }
    else { hintTone = 'locked'; hint = ''; }
    els.gatherHint.textContent = hint;
    els.routesMark.dataset.tone = hintTone;
  }

  function onRouteToggle(ref, checked) {
    if (!state.api || !state.view || state.pendingRoute) { if (state.view) updateRoutes(state.view); return; }
    state.pendingRoute = ref.id;
    // Keep the user's new tick while the request is in flight, but lock every box.
    state.routeRefs.forEach(function (r) { r.input.disabled = true; });
    var token = ref.id;
    state.api.setRoute(token, !!checked).then(function (resp) {
      if (state.pendingRoute !== token) return;
      state.pendingRoute = null;
      if (resp && resp.ok && resp.state) { applyState(resp.state); return; }
      if (state.view) renderAll(state.view);
      if (resp && resp.error) showError(resp);
    }).catch(function () {
      if (state.pendingRoute !== token) return;
      state.pendingRoute = null;
      if (state.view) renderAll(state.view);
      showToast(label('页面请求已发送，但未在限定时间内收到响应。'), true);
    });
  }

  // ------------------------------------------------------------------ actions
  function buildActions(view) {
    var actions = view.actions || {};
    clear(els.singleGrid);
    clear(els.toolGrid);
    state.actionRefs = {};
    SINGLE_ORDER.forEach(function (id) {
      var act = actions[id];
      if (!act) return;
      var btn = el('button', 'single-tile' + (id === 'hotel' ? ' is-wide' : ''));
      btn.type = 'button';
      btn.dataset.action = id;
      var glyph = el('span', 'tile-glyph');
      glyph.setAttribute('aria-hidden', 'true');
      glyph.appendChild(icon(act.icon));
      var copy = el('span', 'tile-copy');
      var labelEl = el('span', 'tile-label');
      var capEl = el('span', 'tile-cap');
      copy.appendChild(labelEl);
      copy.appendChild(capEl);
      var flag = el('span', 'tile-flag');
      flag.hidden = true;
      flag.appendChild(el('i', 'flag-dot'));
      var flagText = el('span', 'flag-text');
      flag.appendChild(flagText);
      var arrow = icon('chevron', 'tile-arrow');
      btn.appendChild(glyph);
      btn.appendChild(copy);
      btn.appendChild(flag);
      btn.appendChild(arrow);
      btn.addEventListener('click', function () { onActionClick(id, btn); });
      state.actionRefs[id] = { btn: btn, label: labelEl, cap: capEl, flag: flag, flagText: flagText, glyph: glyph, kind: 'single' };
      els.singleGrid.appendChild(btn);
    });
    TOOL_ORDER.forEach(function (id) {
      var act = actions[id];
      if (!act) return;
      var btn = el('button', 'tool-btn');
      btn.type = 'button';
      btn.dataset.action = id;
      var glyph = el('span', 'tool-glyph');
      glyph.setAttribute('aria-hidden', 'true');
      glyph.appendChild(icon(act.icon));
      var copy = el('span', 'tool-copy');
      var labelEl = el('span', 'tool-label');
      var capEl = el('span', 'tool-cap');
      copy.appendChild(labelEl);
      copy.appendChild(capEl);
      var flag = el('span', 'tool-flag');
      flag.hidden = true;
      flag.appendChild(el('i', 'flag-dot'));
      var flagText = el('span', 'flag-text');
      flag.appendChild(flagText);
      btn.appendChild(glyph);
      btn.appendChild(copy);
      btn.appendChild(flag);
      btn.addEventListener('click', function () { onActionClick(id, btn); });
      state.actionRefs[id] = { btn: btn, label: labelEl, cap: capEl, flag: flag, flagText: flagText, glyph: glyph, kind: 'tool' };
      els.toolGrid.appendChild(btn);
    });
  }

  function updateActions(view) {
    var actions = view.actions || {};
    var pending = state.pendingAction;
    Object.keys(state.actionRefs).forEach(function (id) {
      var ref = state.actionRefs[id];
      var act = actions[id];
      if (!act) { ref.btn.disabled = true; return; }
      var locked = !act.enabled || !!pending;
      ref.btn.disabled = locked;
      ref.btn.dataset.running = act.running ? 'true' : 'false';
      ref.btn.dataset.tone = act.enabled ? 'ready' : 'locked';
      ref.btn.setAttribute('aria-busy', pending === id ? 'true' : 'false');
      ref.btn.title = act.reason_text || act.caption || act.title || '';
      ref.label.textContent = act.label || act.title || id;
      ref.cap.textContent = act.caption || '';
      ref.cap.hidden = !act.caption;
      if (ref.flag.hidden !== !act.running) ref.flag.hidden = !act.running;
      ref.flagText.textContent = act.running ? label('运行中') : '';
      if (ref.glyph) ref.glyph.dataset.ready = act.enabled ? 'true' : 'false';
    });
    var tele = actions.teleport;
    var telEnabled = !!(tele && tele.enabled && !pending);
    els.btnTeleport.disabled = !telEnabled;
    els.btnTeleport.dataset.running = tele && tele.running ? 'true' : 'false';
    els.btnTeleport.setAttribute('aria-busy', state.pendingAction === 'teleport' ? 'true' : 'false');
    els.btnTeleport.title = (tele && (tele.reason_text || tele.caption)) || '';
    els.btnTeleport.dataset.tone = tele && tele.enabled ? 'ready' : 'locked';
    els.pinInput.disabled = !(tele && tele.enabled);
    if (view.actions && view.actions.teleport && view.actions.teleport.label) {
      var span = els.btnTeleport.querySelector('span');
      if (span) span.textContent = view.actions.teleport.label;
    }
  }

  function onActionClick(actionId, trigger) {
    if (!state.api || !state.view || state.pendingAction) return;
    var act = state.view.actions && state.view.actions[actionId];
    if (!act || !act.enabled) return;
    var payload = {};
    if (actionId === 'teleport') payload = { pin: els.pinInput.value.trim() };
    state.pendingAction = actionId;
    updateActions(state.view);
    updateRoutes(state.view);
    var sent = actionId;
    state.api.requestAction(actionId, payload, '').then(function (resp) {
      if (state.pendingAction !== sent) return;
      state.pendingAction = null;
      if (resp && resp.state) applyState(resp.state);
      else if (state.view) renderAll(state.view);
      if (resp && resp.ok) return;
      if (resp && resp.error && resp.error.code === 'confirm_required' && resp.confirm) {
        openConfirm(resp.confirm, payload, trigger);
        return;
      }
      showError(resp);
      if (state.view) renderAll(state.view);
    }).catch(function () {
      if (state.pendingAction !== sent) return;
      state.pendingAction = null;
      if (state.view) renderAll(state.view);
      showToast(label('页面请求已发送，但未在限定时间内收到响应。'), true);
    });
  }

  // ------------------------------------------------------------------ confirm dialog
  function setDialogBusy(busy) {
    els.dlgConfirm.disabled = !!busy;
    els.dlgCancel.disabled = !!busy;
    els.dlgClose.disabled = !!busy;
    els.dlgConfirm.setAttribute('aria-busy', busy ? 'true' : 'false');
  }

  function closeDialog() {
    if (els.dialog.open) {
      try { els.dialog.close('dismissed'); } catch (err) { els.dialog.removeAttribute('open'); }
    }
  }

  function openConfirm(dto, payload, trigger) {
    if (!dto || typeof dto.token !== 'string' || !dto.token) return;
    state.confirm = { token: dto.token, action_id: dto.action_id, payload: payload || {}, trigger: trigger || null };
    state.confirmBusy = false;
    els.dialog.dataset.tone = dto.tone === 'caution' ? 'caution' : 'danger';
    els.dlgTitle.textContent = typeof dto.title === 'string' && dto.title ? dto.title : label('请确认');
    els.dlgBody.textContent = typeof dto.body === 'string' ? dto.body : '';
    clear(els.dlgDetail);
    var lines = Array.isArray(dto.detail) ? dto.detail.filter(function (s) { return typeof s === 'string' && s; }) : [];
    lines.forEach(function (line) { els.dlgDetail.appendChild(el('li', '', line)); });
    els.dlgDetail.hidden = lines.length === 0;
    els.dlgNote.textContent = typeof dto.note === 'string' ? dto.note : '';
    els.dlgCancel.textContent = typeof dto.cancel_label === 'string' && dto.cancel_label ? dto.cancel_label : label('取消');
    els.dlgConfirm.textContent = typeof dto.confirm_label === 'string' && dto.confirm_label ? dto.confirm_label : label('请确认');
    setDialogBusy(false);
    if (!els.dialog.open) {
      if (typeof els.dialog.showModal === 'function') els.dialog.showModal();
      else els.dialog.setAttribute('open', '');
    }
    try { els.dlgCancel.focus(); } catch (err) { /* focus is best effort */ }
  }

  function restoreFocus(target) {
    try {
      if (target && target.isConnected && !target.disabled && typeof target.focus === 'function') {
        target.focus({ preventScroll: true });
        return;
      }
    } catch (err) { /* fall through */ }
    try { els.consoleBody.focus({ preventScroll: true }); } catch (err2) { /* ignore */ }
  }

  function cancelConfirmFlow() {
    if (!state.confirm || state.confirmBusy) return;
    var c = state.confirm;
    state.confirm = null;
    closeDialog();
    if (state.api) {
      state.api.cancelConfirm(c.token).catch(function () { /* token will expire server-side */ });
    }
    restoreFocus(c.trigger);
  }

  function acceptConfirmFlow() {
    if (!state.api || !state.confirm || state.confirmBusy) return;
    var c = state.confirm;
    state.confirmBusy = true;
    setDialogBusy(true);
    state.api.requestAction(c.action_id, c.payload, c.token).then(function (resp) {
      if (state.confirm !== c) return;
      state.confirmBusy = false;
      setDialogBusy(false);
      state.confirm = null;
      closeDialog();
      if (resp && resp.state) applyState(resp.state);
      else if (state.view) renderAll(state.view);
      if (resp && resp.ok) {
        var stop = byId('btnStop');
        if (stop && !stop.disabled) { try { stop.focus({ preventScroll: true }); } catch (err) { /* ignore */ } }
        else { restoreFocus(null); }
        return;
      }
      if (resp && resp.error && resp.error.code === 'confirm_required' && resp.confirm) {
        openConfirm(resp.confirm, c.payload, c.trigger);
        return;
      }
      showError(resp);
      restoreFocus(c.trigger);
    }).catch(function () {
      if (state.confirm !== c) return;
      state.confirmBusy = false;
      setDialogBusy(false);
      state.confirm = null;
      closeDialog();
      if (state.view) renderAll(state.view);
      showToast(label('页面请求已发送，但未在限定时间内收到响应。'), true);
      restoreFocus(c.trigger);
    });
  }

  // ------------------------------------------------------------------ stop
  function onStopClick() {
    if (!state.api || state.stopPending) return;
    state.stopPending = true;
    var btn = byId('btnStop');
    if (btn) { btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }
    state.api.stopAction().then(function (resp) {
      state.stopPending = false;
      if (resp && resp.state) applyState(resp.state);
      else if (state.view) renderAll(state.view);
      if (!resp || !resp.ok) showError(resp);
    }).catch(function () {
      state.stopPending = false;
      if (state.view) renderAll(state.view);
      showToast(label('页面请求已发送，但未在限定时间内收到响应。'), true);
    });
  }

  // ------------------------------------------------------------------ console rendering
  function buildRunHead(job, kickerText, tone, elapsedId) {
    var head = el('div', 'run-head');
    var lead = el('div', 'run-lead');
    var kicker = el('p', 'run-kicker');
    kicker.dataset.tone = tone;
    kicker.appendChild(el('i', 'run-dot'));
    kicker.appendChild(el('span', '', kickerText));
    lead.appendChild(kicker);
    lead.appendChild(el('h3', 'run-title', job.title || ''));
    head.appendChild(lead);
    var elapsed = el('div', 'run-elapsed');
    elapsed.appendChild(el('span', 'run-elapsed-label', label('耗时')));
    var val = el('span', 'run-elapsed-value', fmtElapsed(job.elapsed_ms));
    if (elapsedId) val.id = elapsedId;
    elapsed.appendChild(val);
    head.appendChild(elapsed);
    return { head: head, value: val };
  }

  function renderRunning(job) {
    var stopping = job.phase === 'stopping';
    var wrap = el('div', 'run is-running');
    var headParts = buildRunHead(job, stopping ? label('正在停止…') : label('正在运行'), stopping ? 'warn' : 'running', 'elapsedTime');
    state.elapsedNode = headParts.value;
    state.baseElapsed = Number(job.elapsed_ms) || 0;
    state.baseAt = performance.now();
    wrap.appendChild(headParts.head);

    var p = job.progress || {};
    var pbox = el('div', 'run-progress-block');
    if (!stopping && p.mode === 'determinate' && Number(p.total) > 0) {
      var row = el('div', 'run-progress-row');
      var prog = doc.createElement('progress');
      prog.className = 'run-progress';
      prog.max = Number(p.total);
      prog.value = Math.max(0, Math.min(Number(p.total), Number(p.done) || 0));
      prog.setAttribute('aria-label', label('进度'));
      row.appendChild(prog);
      row.appendChild(el('span', 'run-progress-meta', fmt(label('步骤 {done} / {total}'), { done: Number(p.done) || 0, total: Number(p.total) || 0 })));
      pbox.appendChild(row);
    } else {
      var track = el('div', 'run-indeterminate');
      track.setAttribute('role', 'progressbar');
      track.setAttribute('aria-label', label('进度'));
      track.setAttribute('aria-valuetext', stopping ? label('正在停止…') : label('正在运行'));
      track.appendChild(el('span', 'run-indeterminate-bar'));
      pbox.appendChild(track);
    }
    pbox.appendChild(el('p', 'run-detail', job.detail || label('正在准备任务…')));
    var trail = Array.isArray(job.trail) ? job.trail.filter(function (t) { return typeof t === 'string' && t && t !== job.detail; }) : [];
    if (trail.length) {
      var tbox = el('div', 'run-trail');
      tbox.appendChild(el('p', 'run-trail-title', label('最近动态')));
      var list = el('ol', 'run-trail-list');
      trail.slice(-3).forEach(function (line) { list.appendChild(el('li', '', line)); });
      tbox.appendChild(list);
      pbox.appendChild(tbox);
    }
    wrap.appendChild(pbox);

    var controls = el('div', 'run-controls');
    var btn = el('button', 'btn btn-danger run-stop');
    btn.type = 'button';
    btn.id = 'btnStop';
    if (stopping) {
      btn.disabled = true;
      btn.appendChild(icon('stop', 'icon-sm'));
      btn.appendChild(el('span', '', label('正在停止…')));
      controls.appendChild(btn);
      controls.appendChild(el('p', 'run-hint', label('正在安全中止：等待当前步骤让出控制…')));
    } else {
      btn.title = label('立即请求停止当前任务（不会回滚已完成的游戏内操作）');
      btn.appendChild(icon('stop', 'icon-sm'));
      btn.appendChild(el('span', '', label('停止当前任务')));
      btn.appendChild(el('kbd', 'kbd', 'F8'));
      btn.addEventListener('click', onStopClick);
      controls.appendChild(btn);
      controls.appendChild(el('p', 'run-hint', label('F8 可全局停止；停止不会回滚已完成的游戏操作。')));
    }
    wrap.appendChild(controls);
    return wrap;
  }

  function renderResult(result, summary) {
    var box = el('div', 'run-result');
    if (!result || typeof result !== 'object') return box;
    var kind = result.kind;
    if (kind === 'gather') {
      var rows = Array.isArray(result.routes) ? result.routes : [];
      if (!rows.length) return box;
      var wrap = el('div', 'table-wrap');
      wrap.tabIndex = 0;
      wrap.setAttribute('role', 'region');
      wrap.setAttribute('aria-label', label('结果'));
      var table = el('table', 'ledger');
      var colgroup = el('colgroup');
      ['c-route', 'c-mat', 'c-exp', 'c-act', 'c-res'].forEach(function (cls) { colgroup.appendChild(el('col', cls)); });
      table.appendChild(colgroup);
      var thead = el('thead');
      var trh = el('tr');
      [['路线', ''], ['材料', ''], ['预期拾取', 'is-num'], ['实际拾取', 'is-num'], ['结果', '']].forEach(function (def) {
        var th = el('th', def[1], label(def[0]));
        th.scope = 'col';
        trh.appendChild(th);
      });
      thead.appendChild(trh);
      table.appendChild(thead);
      var tbody = el('tbody');
      rows.forEach(function (r) {
        if (!r || typeof r !== 'object') return;
        var tr = el('tr');
        tr.dataset.ok = r.ok ? 'true' : 'false';
        tr.appendChild(el('td', 'cell-name', r.name || '—'));
        tr.appendChild(el('td', 'cell-mat', r.material || '—'));
        tr.appendChild(el('td', 'is-num', String(r.expected)));
        tr.appendChild(el('td', 'is-num' + (r.bad_actual ? ' is-bad' : ''), String(r.actual)));
        var tdLast = el('td', 'cell-result');
        tdLast.dataset.ok = r.ok ? 'true' : 'false';
        tdLast.appendChild(el('i', 'cell-dot'));
        tdLast.appendChild(el('span', '', r.result || ''));
        tr.appendChild(tdLast);
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      wrap.appendChild(table);
      box.appendChild(wrap);
      return box;
    }
    if (kind === 'single') {
      var list = Array.isArray(result.rows) ? result.rows : [];
      if (!list.length) return box;
      var rowsBox = el('div', 'result-list');
      list.forEach(function (r) {
        if (!r || typeof r !== 'object') return;
        var st = STATUS_KEYS[r.status] ? r.status : 'fail';
        var item = el('div', 'result-item');
        item.dataset.tone = STATUS_TONES[st];
        var rhead = el('div', 'result-item-head');
        rhead.appendChild(el('span', 'status-tag', r.status_text || label(STATUS_KEYS[st])));
        rhead.appendChild(el('strong', 'result-item-title', r.title || ''));
        item.appendChild(rhead);
        [['expected', r.expected], ['actual', r.actual], ['detail', r.detail]].forEach(function (pair) {
          if (typeof pair[1] === 'string' && pair[1]) {
            var kv = el('div', 'kv');
            kv.appendChild(el('span', 'kv-k', label(FIELD_LABELS[pair[0]])));
            kv.appendChild(el('span', 'kv-v', pair[1]));
            item.appendChild(kv);
          }
        });
        rowsBox.appendChild(item);
      });
      box.appendChild(rowsBox);
      return box;
    }
    if (kind === 'file') {
      var fileBox = el('div', 'file-result');
      var fglyph = el('span', 'file-glyph');
      fglyph.setAttribute('aria-hidden', 'true');
      fglyph.appendChild(icon('file'));
      fileBox.appendChild(fglyph);
      var fcopy = el('div', 'file-copy');
      fcopy.appendChild(el('span', 'file-label', typeof result.label === 'string' ? result.label : ''));
      if (typeof result.file === 'string' && result.file) fcopy.appendChild(el('code', 'path-chip', result.file));
      if (typeof result.detail === 'string' && result.detail) fcopy.appendChild(el('span', 'file-detail', result.detail));
      fileBox.appendChild(fcopy);
      box.appendChild(fileBox);
      return box;
    }
    if (kind === 'ocr') {
      var lines = Array.isArray(result.lines) ? result.lines.filter(function (s) { return typeof s === 'string'; }) : [];
      if (!lines.length) {
        box.appendChild(el('p', 'result-empty', label('未识别到文字')));
        return box;
      }
      box.appendChild(el('p', 'result-note', fmt(label('识别到 {n} 条文字'), { n: Number(result.count) || lines.length })));
      var pre = el('pre', 'ocr-lines', lines.join('\n'));
      pre.tabIndex = 0;
      pre.setAttribute('aria-label', label('OCR 识别'));
      box.appendChild(pre);
      if (result.truncated) box.appendChild(el('p', 'result-note', fmt(label('仅显示前 {n} 条'), { n: lines.length })));
      return box;
    }
    var text = (typeof result.detail === 'string' && result.detail) || (typeof result.text === 'string' && result.text) || '';
    if (text && text !== summary) box.appendChild(el('p', 'result-text', text));
    return box;
  }

  function renderFinished(job) {
    var status = FINISH_PILL[job.status] ? job.status : 'failed';
    var wrap = el('div', 'run is-finished');
    wrap.dataset.status = status;
    var headParts = buildRunHead(job, label(FINISH_PILL[status]), FINISH_TONE[status], null);
    state.elapsedNode = null;
    wrap.appendChild(headParts.head);
    var summary = typeof job.summary === 'string' ? job.summary : '';
    if (summary) wrap.appendChild(el('p', 'run-summary', summary));
    if (job.error && typeof job.error.message === 'string' && job.error.message && job.error.message !== summary) {
      wrap.appendChild(el('p', 'run-error', job.error.message));
    }
    var resultBox = renderResult(job.result, summary);
    if (resultBox.childNodes.length) wrap.appendChild(resultBox);
    var at = job.finished_at || job.started_at || '';
    if (at) wrap.appendChild(el('p', 'run-meta', fmt(label('上次运行于 {t}'), { t: at })));
    return wrap;
  }

  function renderIdle(view) {
    var ctx = view.context || {};
    var wrap = el('div', 'run is-idle');
    var busyOther = !!ctx.busy_other;
    var kicker = el('p', 'run-kicker');
    kicker.dataset.tone = busyOther ? 'warn' : 'idle';
    kicker.appendChild(el('i', 'run-dot'));
    kicker.appendChild(el('span', '', busyOther ? label('其他任务运行中') : label('待命')));
    wrap.appendChild(kicker);
    wrap.appendChild(el('h3', 'run-title idle-title', label('等待选择任务')));
    // Normal idle: the title alone; only a real lock reason is shown.
    var desc = busyOther && view.gate_notice ? view.gate_notice : '';
    if (desc) wrap.appendChild(el('p', 'idle-desc', desc));
    var stats = el('dl', 'idle-stats');
    var defs = [
      [label('已选路线'), String(ctx.routes_selected || 0) + ' / ' + String(ctx.routes_total || 0)],
      [label('可运行单项'), String(ctx.single_ready || 0)],
      [label('上次运行'), '—']
    ];
    defs.forEach(function (d) {
      var cell = el('div', 'idle-stat');
      cell.appendChild(el('dt', '', d[0]));
      cell.appendChild(el('dd', '', d[1]));
      stats.appendChild(cell);
    });
    wrap.appendChild(stats);
    return wrap;
  }

  function renderOfflineConsole() {
    var wrap = el('div', 'run is-offline');
    var kicker = el('p', 'run-kicker');
    kicker.dataset.tone = 'offline';
    kicker.appendChild(el('i', 'run-dot'));
    kicker.appendChild(el('span', '', label('离线预览 · 未连接本地界面')));
    wrap.appendChild(kicker);
    wrap.appendChild(el('h3', 'run-title', label('本地界面暂时不可用')));
    wrap.appendChild(el('p', 'idle-desc', label('当前为离线预览：未连接 CSP 本地界面，所有操作已停用。请在 CSP 桌面程序中打开「独立任务」页。')));
    return wrap;
  }

  function renderConsole(view) {
    state.elapsedNode = null;
    var ctx = view.context || {};
    var job = view.job;
    els.console.dataset.phase = view.phase || 'idle';
    var body = els.consoleBody;
    var hadFocus = body.contains(doc.activeElement);
    clear(body);

    // job pill + header state pill
    var jtone = 'idle';
    var jtext = label('空闲');
    if (view.phase === 'running') { jtone = 'running'; jtext = label('运行中'); }
    else if (view.phase === 'stopping') { jtone = 'warn'; jtext = label('正在停止…'); }
    else if (view.phase === 'finished' && job) {
      var st = FINISH_PILL[job.status] ? job.status : 'failed';
      jtone = FINISH_TONE[st]; jtext = label(FINISH_PILL[st]);
    } else if (ctx.busy_other) { jtone = 'warn'; jtext = label('其他任务运行中'); }
    els.jobPill.dataset.tone = jtone;
    els.jobPillText.textContent = jtext;

    var node;
    if (view.phase === 'running' && job) node = renderRunning(job);
    else if (view.phase === 'stopping' && job) node = renderRunning(job);
    else if (view.phase === 'finished' && job) node = renderFinished(job);
    else node = renderIdle(view);
    body.appendChild(node);
    body.setAttribute('aria-busy', (view.phase === 'running' || view.phase === 'stopping') ? 'true' : 'false');
    if (hadFocus) {
      var focusTarget = byId('btnStop');
      if (focusTarget && !focusTarget.disabled) { try { focusTarget.focus({ preventScroll: true }); } catch (err) { /* ignore */ } }
      else { try { body.focus({ preventScroll: true }); } catch (err2) { /* ignore */ } }
    }
  }

  // ------------------------------------------------------------------ main render
  function renderAll(view) {
    if (!view || typeof view !== 'object' || !view.actions || !view.context) return;
    var hasActions = Object.keys(state.actionRefs).length > 0;
    var labelsChanged = false;
    if (view.labels && typeof view.labels === 'object') {
      if (!state.booted || state.lang !== (view.language === 'en' ? 'en' : 'zh')) labelsChanged = true;
      state.labels = view.labels;
      state.lang = view.language === 'en' ? 'en' : 'zh';
    }
    if (labelsChanged) applyLabels(state.labels, state.lang);
    if (!hasActions || !els.singleGrid.contains(els.singleGrid.firstElementChild)) buildActions(view);
    renderHeader(view);
    updateRoutes(view);
    updateActions(view);
    renderConsole(view);
    els.singleMeta.textContent = fmt(label('{n} 项'), { n: SINGLE_ORDER.length });
  }

  function applyState(view) {
    if (!view || typeof view !== 'object') return;
    if (typeof view.seq === 'number' && view.seq < state.seq) return;
    if (typeof view.seq === 'number') state.seq = view.seq;
    state.view = view;
    state.offline = false;
    state.booted = true;
    html.dataset.boot = 'ready';
    html.dataset.ready = '1';
    renderAll(view);
  }

  function renderOffline(kind) {
    state.offline = true;
    state.view = null;
    state.booted = false;
    html.dataset.boot = 'offline';
    html.dataset.ready = '1';
    state.labels = state.labels || {};
    els.statePill.dataset.tone = 'offline';
    els.statePillText.textContent = label(kind === 'lost' ? '连接中断' : '离线预览 · 未连接本地界面');
    els.envAdmin.dataset.on = 'unknown';
    els.envGame.dataset.on = 'unknown';
    els.envAdminValue.textContent = '—';
    els.envGameValue.textContent = '—';
    els.gateNote.hidden = true;
    clear(els.routeList);
    els.routeList.appendChild(el('p', 'inline-empty', label('本地界面暂时不可用')));
    els.routeMeta.textContent = '—';
    els.btnGather.disabled = true;
    els.gatherHint.textContent = label('当前为离线预览：未连接 CSP 本地界面，所有操作已停用。请在 CSP 桌面程序中打开「独立任务」页。');
    els.routesMark.dataset.tone = 'locked';
    clear(els.singleGrid);
    clear(els.toolGrid);
    state.actionRefs = {};
    state.routeKey = null;
    els.singleMeta.textContent = '—';
    els.btnTeleport.disabled = true;
    els.pinInput.disabled = true;
    els.jobPill.dataset.tone = 'offline';
    els.jobPillText.textContent = label('连接中断');
    els.console.dataset.phase = 'offline';
    clear(els.consoleBody);
    els.consoleBody.appendChild(renderOfflineConsole());
    els.bridgeDot.dataset.connected = 'false';
    els.bridgeText.textContent = kind === 'lost' ? label('连接中断') : label('离线预览 · 未连接本地界面');
  }

  // ------------------------------------------------------------------ elapsed ticker
  function tick() {
    var view = state.view;
    if (!view || !view.job || (view.phase !== 'running' && view.phase !== 'stopping')) return;
    var node = state.elapsedNode;
    if (!node) return;
    var ms = state.baseElapsed + Math.max(0, performance.now() - state.baseAt);
    var text = fmtElapsed(ms);
    if (node.textContent !== text) node.textContent = text;
  }

  // ------------------------------------------------------------------ events / boot
  function bindStaticEvents() {
    els.btnGather.addEventListener('click', function () { onActionClick('gather', els.btnGather); });
    els.btnTeleport.addEventListener('click', function () { onActionClick('teleport', els.btnTeleport); });
    els.pinInput.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        if (!els.btnTeleport.disabled) onActionClick('teleport', els.btnTeleport);
      }
    });
    els.dlgCancel.addEventListener('click', cancelConfirmFlow);
    els.dlgClose.addEventListener('click', cancelConfirmFlow);
    els.dlgConfirm.addEventListener('click', acceptConfirmFlow);
    els.dialog.addEventListener('cancel', function (ev) {
      ev.preventDefault();
      cancelConfirmFlow();
    });
    els.dialog.addEventListener('click', function (ev) {
      if (ev.target === els.dialog && !state.confirmBusy) cancelConfirmFlow();
    });
    els.toast.addEventListener('transitionend', function () { /* no-op: timer owns dismissal */ });
    state.tickTimer = setInterval(tick, 250);
  }

  function boot() {
    bindStaticEvents();
    var api = window.CspIndependent;
    if (!api || typeof api.connect !== 'function') {
      renderOffline('offline');
      return;
    }
    api.connect({ onState: function (view) { applyState(view); } }).then(function (facade) {
      state.api = facade;
      return facade.getSnapshot();
    }).then(function (snap) {
      if (!snap || snap.ok !== true) {
        if (snap && snap.labels) applyLabels(snap.labels, snap.language);
        renderOffline('offline');
        if (snap && snap.error) showError(snap);
        return;
      }
      applyState(snap);
    }).catch(function () {
      renderOffline(state.booted ? 'lost' : 'offline');
    });
  }

  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
