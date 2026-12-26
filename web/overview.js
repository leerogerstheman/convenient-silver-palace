/* CSP · Overview page controller.
 * Strict CSP: external script only; no eval, no inline handlers, no innerHTML.
 * Every dynamic string is written with textContent. State comes from the
 * whitelisted cspOverview QWebChannel object; this page never talks to the
 * game, the filesystem or the network. Preview frames live in memory only. */
(function () {
  'use strict';

  function $(id) { return document.getElementById(id); }

  const html = document.documentElement;
  const els = {
    app: $('app'), connPill: $('bridgePill'), bridgeText: $('bridgeText'), bridgeAlert: $('bridgeAlert'), bridgeAlertText: $('bridgeAlertText'),
    tileGame: $('tileGame'), tileScreen: $('tileScreen'), tileAdmin: $('tileAdmin'), tileLast: $('tileLast'),
    valGame: $('valGame'), detGame: $('detGame'), valScreen: $('valScreen'), detScreen: $('detScreen'),
    valAdmin: $('valAdmin'), detAdmin: $('detAdmin'), valLast: $('valLast'), detLast: $('detLast'),
    previewStatus: $('previewStatus'), previewStatusText: $('previewStatusText'), btnPause: $('btnPause'), pauseLabel: $('pauseLabel'), pauseIconUse: $('pauseIconUse'),
    viewer: $('viewer'), img: $('previewImg'), viewerEmpty: $('viewerEmpty'), emptyTitle: $('emptyTitle'), emptyHint: $('emptyHint'),
    viewerBadge: $('viewerBadge'), viewerBadgeText: $('viewerBadgeText'), locText: $('locText'), locRes: $('locRes'),
    focusCard: $('focusCard'), phaseChip: $('phaseChip'), phaseText: $('phaseText'), focusTitle: $('focusTitle'), focusKind: $('focusKind'),
    focusTimer: $('focusTimer'), timerText: $('timerText'), progressMeta: $('progressMeta'), progressPct: $('progressPct'), progressTrack: $('progressTrack'), progressFill: $('progressFill'),
    stepOrb: $('stepOrb'), stepEyebrow: $('stepEyebrow'), stepTitle: $('stepTitle'), stepDetail: $('stepDetail'), btnStop: $('btnStop'), stopLabel: $('stopLabel'),
    ledgerSummary: $('ledgerSummary'), ledgerEmpty: $('ledgerEmpty'), ledgerEmptyTitle: $('ledgerEmptyTitle'), ledgerEmptyDetail: $('ledgerEmptyDetail'), ledgerTable: $('ledgerTable'), ledgerRows: $('ledgerRows'),
    btnDaily: $('btnDaily'), dailyHint: $('dailyHint'), btnLaunch: $('btnLaunch'), btnSelftest: $('btnSelftest'), btnDry: $('btnDry'),
    toast: $('toast')
  };

  const STATUSES = ['pending', 'running', 'ok', 'skip', 'warn', 'mismatch', 'fail', 'planned'];
  const STEP_IDS = ['launch', 'auto.stamina', 'auto.vine', 'auto.coffee', 'gift', 'reward.estate', 'reward.roaming', 'hotel', 'end.close_game', 'end.close_script'];
  const STEP_KEYS = {};
  STEP_IDS.forEach(function (id) { STEP_KEYS[id] = 'step.' + id; });

  const state = {
    api: null,
    labels: {},
    lang: 'zh',
    seq: 0,
    ready: false,
    offline: false,
    snap: null,
    pending: null,
    userPaused: false,
    autoHidden: false,
    hasFrame: false,
    previewSrc: '',
    srcApplied: false,
    lastPreviewAt: 0,
    rowsKey: '',
    elapsedBase: 0,
    elapsedAt: 0,
    elapsedActive: false,
    toastTimer: null
  };

  function has(object, key) { return Object.prototype.hasOwnProperty.call(object, key); }

  function label(key, fallback) {
    if (has(state.labels, key) && typeof state.labels[key] === 'string') return state.labels[key];
    return fallback !== undefined ? fallback : key;
  }

  function fmt(template, vars) {
    return String(template).replace(/\{([a-zA-Z0-9_]+)\}/g, function (match, name) {
      return has(vars, name) ? String(vars[name]) : match;
    });
  }

  function setText(el, text) {
    if (el && el.textContent !== text) el.textContent = text;
  }

  function setTitle(el, text) {
    if (!el) return;
    if (text) el.setAttribute('title', text); else el.removeAttribute('title');
  }

  function pad2(n) { return String(n).padStart(2, '0'); }

  function formatDuration(ms) {
    const total = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    return pad2(h) + ':' + pad2(m) + ':' + pad2(s);
  }

  function showToast(text, kind, duration) {
    if (!text) return;
    els.toast.textContent = text;
    els.toast.className = 'toast' + (kind ? ' is-' + kind : '');
    els.toast.hidden = false;
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { els.toast.hidden = true; state.toastTimer = null; }, duration || 4200);
  }

  function errorText(res) {
    let code = res && res.error && typeof res.error.code === 'string' ? res.error.code : 'action_failed';
    if (code === 'transport_error') code = 'action_failed';
    let text = label('error.' + code, '');
    if (!text) text = label('error.action_failed', '操作失败，请查看运行日志。');
    return text;
  }

  // ------------------------------------------------------------------ labels
  function applyLabels(snapshot) {
    const labels = snapshot && snapshot.labels && typeof snapshot.labels === 'object' ? snapshot.labels : {};
    state.labels = labels;
    state.lang = snapshot && snapshot.language === 'en' ? 'en' : 'zh';
    html.lang = state.lang === 'en' ? 'en' : 'zh-CN';
    const nodes = document.querySelectorAll('[data-i18n]');
    for (let i = 0; i < nodes.length; i++) {
      const node = nodes[i];
      const key = node.getAttribute('data-i18n');
      if (key && has(labels, key) && typeof labels[key] === 'string') node.textContent = labels[key];
    }
    const ariaNodes = document.querySelectorAll('[data-i18n-aria]');
    for (let i = 0; i < ariaNodes.length; i++) {
      const node = ariaNodes[i];
      const key = node.getAttribute('data-i18n-aria');
      if (key && has(labels, key) && typeof labels[key] === 'string') node.setAttribute('aria-label', labels[key]);
    }
    const altNodes = document.querySelectorAll('[data-i18n-alt]');
    for (let i = 0; i < altNodes.length; i++) {
      const node = altNodes[i];
      const key = node.getAttribute('data-i18n-alt');
      if (key && has(labels, key) && typeof labels[key] === 'string') node.setAttribute('alt', labels[key]);
    }
    document.title = label('ov.docTitle', '概览 · Silver Palace');
  }

  function setBridge(mode) {
    html.setAttribute('data-bridge', mode);
    els.connPill.className = 'conn-pill is-' + mode;
    if (mode === 'connected') {
      setText(els.bridgeText, label('ov.conn.connected', '已连接'));
      els.bridgeAlert.hidden = true;
    } else if (mode === 'error') {
      setText(els.bridgeText, label('ov.conn.error', '连接失败'));
      setText(els.bridgeAlertText, label('ov.alert.offline', '无法连接本地界面，所有操作已锁定。请重新打开助手；若问题持续，请回退到原生概览页。'));
      els.bridgeAlert.hidden = false;
    } else {
      setText(els.bridgeText, label('ov.conn.connecting', '连接中…'));
      els.bridgeAlert.hidden = true;
    }
  }

  // ------------------------------------------------------------------ telemetry
  const TONES = ['is-ok', 'is-bad', 'is-warn', 'is-info', 'is-checking', 'is-plain'];
  function setTone(el, tone) {
    for (let i = 0; i < TONES.length; i++) el.classList.remove(TONES[i]);
    if (tone) el.classList.add('is-' + tone);
  }

  function setPair(valueEl, detailEl, value, detail) {
    setText(valueEl, value);
    setText(detailEl, detail);
    setTitle(detailEl, detail);
  }

  function renderTelemetry(s) {
    const st = s.status || {};
    const attached = st.attached;
    if (attached === true) {
      setTone(els.tileGame, 'ok');
      let detail = label('rail.window.detailAttached', '窗口已连接');
      const w = st.window;
      if (w && typeof w.width === 'number' && typeof w.height === 'number') {
        detail = fmt(label('rail.window.detailConnected', '{w} × {h} · 窗口 ({x}, {y})'), { w: w.width, h: w.height, x: w.x, y: w.y });
      }
      setPair(els.valGame, els.detGame, label('rail.window.connected', '已连接'), detail);
    } else if (attached === false) {
      setTone(els.tileGame, 'bad');
      setPair(els.valGame, els.detGame, label('rail.window.detached', '未找到'), label('rail.window.detailDetached', '请先打开 SilverPalace'));
    } else {
      setTone(els.tileGame, 'checking');
      setPair(els.valGame, els.detGame, label('rail.window.checking', '检测中…'), label('rail.window.detailChecking', '正在读取窗口状态'));
    }

    if (attached === true) {
      if (st.occluded === true) {
        setTone(els.tileScreen, 'warn');
        setPair(els.valScreen, els.detScreen, label('rail.screen.occluded', '窗口被遮挡'), label('rail.screen.detailOccluded', '移开助手窗口，或开启运行时最小化'));
      } else {
        const code = typeof st.screen === 'string' && st.screen ? st.screen : 'unknown';
        if (code === 'unknown') {
          setTone(els.tileScreen, 'plain');
          setPair(els.valScreen, els.detScreen, label('screen.unknown', '未识别'), label('rail.screen.detailUnknown', '等待画面变化后重新识别'));
        } else {
          setTone(els.tileScreen, 'info');
          setPair(els.valScreen, els.detScreen, label('screen.' + code, label('screen.unknown', '未识别')), fmt(label('rail.screen.detailCode', '识别码 · {code}'), { code: code }));
        }
      }
    } else if (attached === false) {
      setTone(els.tileScreen, 'plain');
      setPair(els.valScreen, els.detScreen, label('rail.screen.none', '未连接'), label('rail.screen.detailNone', '等待连接游戏窗口'));
    } else {
      setTone(els.tileScreen, 'checking');
      setPair(els.valScreen, els.detScreen, label('rail.screen.checking', '检测中…'), label('rail.screen.detailChecking', '正在识别当前画面'));
    }

    if (st.admin === true) {
      setTone(els.tileAdmin, 'ok');
      setPair(els.valAdmin, els.detAdmin, label('rail.admin.value', '管理员'), label('rail.admin.detailOk', '可向游戏发送鼠标与键盘输入'));
    } else if (st.admin === false) {
      setTone(els.tileAdmin, 'warn');
      setPair(els.valAdmin, els.detAdmin, label('rail.admin.user', '普通权限'), label('rail.admin.detailUser', '鼠标输入可能被系统拦截'));
    } else {
      setTone(els.tileAdmin, 'checking');
      setPair(els.valAdmin, els.detAdmin, label('rail.admin.checking', '检测中…'), label('rail.admin.detailChecking', '正在检查当前进程权限'));
    }

    setTone(els.tileLast, 'plain');
    if (typeof st.last_run === 'string' && st.last_run) {
      setPair(els.valLast, els.detLast, st.last_run, label('rail.last.session', '本次会话'));
    } else {
      setPair(els.valLast, els.detLast, '—', label('rail.last.detailNone', '本次会话尚无运行记录'));
    }
  }

  // ------------------------------------------------------------------ preview
  const EMPTY_TEXT = {
    offline: ['preview.empty.offline', '无法连接到本地界面', 'preview.empty.offlineHint', '请重新打开助手，或回退到原生概览页。'],
    paused: ['preview.empty.paused', '预览已暂停', 'preview.empty.pausedHint', '点击「继续预览」恢复本机取帧。'],
    checking: ['preview.empty.checking', '正在检测游戏窗口…', 'preview.empty.checkingHint', '连接成功后会自动显示画面。'],
    detached: ['preview.empty.detached', '尚未连接游戏窗口', 'preview.empty.detachedHint', '启动 SilverPalace 并进入游戏后，这里会显示实时预览。'],
    occluded: ['preview.empty.occluded', '画面被窗口遮挡', 'preview.empty.occludedHint', '移开助手窗口，或在设置中开启「运行时自动最小化」。'],
    waiting: ['preview.empty.waiting', '正在等待画面…', 'preview.empty.waitingHint', '游戏窗口可见时，预览会按设定间隔自动更新。']
  };

  const CHIP_TEXT = {
    offline: ['is-danger', 'preview.status.offline', '界面离线'],
    paused: ['is-muted', 'preview.status.paused', '已暂停'],
    checking: ['is-idle', 'preview.status.waiting', '等待画面'],
    detached: ['is-idle', 'preview.status.waiting', '等待画面'],
    occluded: ['is-warn', 'preview.status.occluded', '已遮挡'],
    waiting: ['is-idle', 'preview.status.waiting', '等待画面'],
    stale: ['is-warn', 'preview.status.stale', '画面暂挂'],
    live: ['is-live', 'preview.status.live', '实时']
  };

  function clearFrame() {
    if (!state.hasFrame && !state.previewSrc) return;
    state.hasFrame = false;
    state.previewSrc = '';
    state.srcApplied = false;
    state.lastPreviewAt = 0;
    els.img.removeAttribute('src');
    els.img.hidden = true;
  }

  function renderPreview(s) {
    const offline = state.offline || !state.ready || !s;
    const st = s ? s.status || {} : {};
    const pv = s ? s.preview || {} : {};
    const attached = offline ? false : st.attached;
    const occluded = !offline && attached === true && st.occluded === true;

    if (offline || attached !== true || occluded) clearFrame();

    const active = pv.active === true;
    const interval = Math.max(300, Number(pv.interval_ms) || 1200);
    const hasFrame = state.hasFrame && attached === true && !occluded;
    const now = performance.now();
    const freshMs = Math.max(interval * 3.2, 4200);
    const fresh = hasFrame && state.lastPreviewAt > 0 && (now - state.lastPreviewAt) <= freshMs;

    let cat;
    if (offline) cat = 'offline';
    else if (!active) cat = 'paused';
    else if (attached === null || attached === undefined) cat = 'checking';
    else if (attached === false) cat = 'detached';
    else if (occluded) cat = 'occluded';
    else if (hasFrame) cat = fresh ? 'live' : 'stale';
    else cat = 'waiting';

    els.viewer.classList.toggle('has-frame', hasFrame);
    els.viewer.classList.toggle('is-dim', hasFrame && cat !== 'live');

    if (hasFrame) {
      els.img.hidden = false;
      if (!state.srcApplied && state.previewSrc) {
        els.img.src = state.previewSrc;
        state.srcApplied = true;
      }
    } else {
      els.img.hidden = true;
      if (!offline && attached !== true) clearFrame();
    }

    // Empty-state copy (only when no frame is displayed).
    els.viewerEmpty.hidden = hasFrame;
    if (!hasFrame) {
      const info = EMPTY_TEXT[cat] || EMPTY_TEXT.waiting;
      setText(els.emptyTitle, label(info[0], info[1]));
      // Waiting/paused titles already say everything; hints remain only where they give a next step.
      const hint = (cat === 'waiting' || cat === 'paused') ? '' : label(info[2], info[3]);
      setText(els.emptyHint, hint);
      els.emptyHint.hidden = !hint;
    }

    // Floating badge over a held frame.
    if (hasFrame && cat === 'paused') {
      els.viewerBadge.hidden = false;
      els.viewerBadge.className = 'viewer-badge is-muted';
      setText(els.viewerBadgeText, label('preview.heldBadge', '预览已暂停 · 保留上一帧'));
    } else if (hasFrame && cat === 'stale') {
      els.viewerBadge.hidden = false;
      els.viewerBadge.className = 'viewer-badge is-warn';
      setText(els.viewerBadgeText, label('preview.staleBadge', '上次画面 · 实时预览暂挂'));
    } else {
      els.viewerBadge.hidden = true;
    }

    // Header status chip.
    const chip = CHIP_TEXT[cat] || CHIP_TEXT.waiting;
    els.previewStatus.className = 'live-chip ' + chip[0];
    setText(els.previewStatusText, label(chip[1], chip[2]));
    if (cat === 'live') {
      setTitle(els.previewStatus, fmt(label('preview.intervalTitle', '预览刷新间隔约 {s} 秒'), { s: (interval / 1000).toFixed(1) }));
    } else {
      setTitle(els.previewStatus, label(chip[1], chip[2]));
    }

    // Pause / resume is a local-only subscription toggle.
    const paused = active === false;
    els.btnPause.disabled = offline || state.pending !== null;
    els.btnPause.setAttribute('aria-pressed', paused ? 'true' : 'false');
    els.pauseIconUse.setAttribute('href', paused ? '#i-play' : '#i-pause');
    setText(els.pauseLabel, paused ? label('preview.resume', '继续预览') : label('preview.pause', '暂停预览'));
    setTitle(els.btnPause, offline ? label('ov.conn.error', '本地界面不可用') : (paused ? label('preview.resumeTitle', '恢复本机实时取帧') : label('preview.pauseTitle', '仅暂停本机取帧，不写入磁盘')));

    // Caption: current recognised location and expected frame resolution.
    let location = label('rail.screen.none', '未连接');
    let resolution = '—';
    if (!offline && attached === true) {
      const w = st.window;
      if (w && typeof w.width === 'number' && typeof w.height === 'number') resolution = w.width + ' × ' + w.height;
      if (occluded) location = label('preview.status.occluded', '已遮挡');
      else {
        const code = typeof st.screen === 'string' && st.screen ? st.screen : 'unknown';
        location = label('screen.' + code, label('screen.unknown', '未识别'));
      }
    }
    setText(els.locText, location);
    setText(els.locRes, resolution);
    setTitle(els.locText, location);
  }

  function handlePreviewFrame(dto) {
    if (!state.ready || state.offline) return;
    if (!dto || typeof dto !== 'object') return;
    if (dto.mime !== 'image/jpeg') return;
    const b64 = dto.data_b64;
    if (typeof b64 !== 'string' || b64.length < 16 || b64.length > 2500000) return;
    if (!/^[A-Za-z0-9+/]+={0,2}$/.test(b64)) return;
    const st = state.snap ? state.snap.status || {} : {};
    if (st.attached !== true || st.occluded === true) return;
    state.hasFrame = true;
    state.previewSrc = 'data:image/jpeg;base64,' + b64;
    state.srcApplied = false;
    state.lastPreviewAt = performance.now();
    if (state.snap) renderPreview(state.snap);
  }

  // ------------------------------------------------------------------ focus
  function stepTitle(id, fallbackTitle) {
    if (id && has(STEP_KEYS, id)) return label(STEP_KEYS[id], fallbackTitle || id);
    return fallbackTitle || id || '';
  }

  function currentElapsedMs() {
    if (!state.elapsedActive) return state.elapsedBase;
    return state.elapsedBase + Math.max(0, performance.now() - state.elapsedAt);
  }

  function tickElapsed() {
    if (!state.elapsedActive || !state.snap) return;
    const task = state.snap.task || {};
    if (task.phase !== 'running' && task.phase !== 'stopping') return;
    setText(els.timerText, fmt(label('focus.timer.running', '已运行 {t}'), { t: formatDuration(currentElapsedMs()) }));
  }

  function setOrb(text, cls) {
    setText(els.stepOrb, text);
    els.stepOrb.className = 'step-orb' + (cls ? ' ' + cls : '');
  }

  function renderFocus(s) {
    const task = s.task || {};
    const phase = task.phase || 'idle';
    const kind = task.kind || 'idle';
    const outcome = task.outcome || '';
    const counts = task.counts || {};
    const busy = task.busy === true;
    const severe = (Number(counts.mismatch) || 0) + (Number(counts.fail) || 0) > 0;

    // Card tone + phase chip.
    let cardClass = 'card focus-card';
    let chipClass = 'is-idle';
    let chipKey = 'phase.idle';
    let chipFallback = '空闲';
    if (phase === 'running') { cardClass += ' is-running'; chipClass = 'is-running'; chipKey = 'phase.running'; chipFallback = '运行中'; }
    else if (phase === 'stopping') { cardClass += ' is-stopping'; chipClass = 'is-stopping'; chipKey = 'phase.stopping'; chipFallback = '正在停止'; }
    else if (phase === 'done') {
      if (outcome === 'issues') {
        cardClass += severe ? ' is-danger' : ' is-warn';
        chipClass = severe ? 'is-danger' : 'is-warn';
        chipKey = 'phase.issues'; chipFallback = '需留意';
      } else {
        cardClass += ' is-success'; chipClass = 'is-success'; chipKey = 'phase.done'; chipFallback = '已完成';
      }
    } else if (phase === 'stopped') { cardClass += ' is-stopped'; chipClass = 'is-stopped'; chipKey = 'phase.stopped'; chipFallback = '已停止'; }
    else if (phase === 'failed') { cardClass += ' is-danger'; chipClass = 'is-danger'; chipKey = 'phase.failed'; chipFallback = '出错'; }
    els.focusCard.className = cardClass;
    els.phaseChip.className = 'phase-chip ' + chipClass;
    setText(els.phaseText, label(chipKey, chipFallback));

    // Title + kind.
    let title;
    if (phase === 'idle') title = label('focus.title.idle', '静候指令');
    else if (busy && (!kind || kind === 'unknown' || kind === 'idle')) title = label('focus.title.starting', '正在准备任务…');
    else title = task.name || label('focus.title.starting', '正在准备任务…');
    setText(els.focusTitle, title);
    setTitle(els.focusTitle, title);
    let kindText = '';
    if (kind && kind !== 'idle' && kind !== 'unknown') {
      const k = label('focus.kind.' + kind, '');
      if (k) kindText = k;
    }
    setText(els.focusKind, kindText);
    els.focusKind.hidden = !kindText;

    // Timer (live ticker adds local delta while a task is running).
    let timer;
    if (phase === 'idle') timer = label('focus.timer.idle', '未开始');
    else if (phase === 'running' || phase === 'stopping') timer = fmt(label('focus.timer.running', '已运行 {t}'), { t: formatDuration(currentElapsedMs()) });
    else timer = fmt(label('focus.timer.ended', '用时 {t}'), { t: formatDuration(currentElapsedMs()) });
    setText(els.timerText, timer);

    // Progress.
    const total = Math.max(0, Number(task.total) || 0);
    const done = Math.max(0, Number(task.completed) || 0);
    let pct = 0;
    let meta;
    let showPct = true;
    if (phase === 'idle') {
      meta = label('focus.progress.idle', '尚未开始');
    } else if (total > 0) {
      pct = Math.max(0, Math.min(100, Math.round((done / total) * 100)));
      meta = fmt(label('focus.progress.meta', '已完成 {done} / {total} 步'), { done: done, total: total });
    } else {
      showPct = false;
      if (busy && (kind === 'unknown' || kind === 'daily' || kind === 'dry')) meta = label('focus.progress.planning', '正在准备步骤…');
      else meta = label('focus.progress.noSteps', '本次任务没有分步进度');
    }
    setText(els.progressMeta, meta);
    setText(els.progressPct, showPct ? pct + '%' : '—');
    els.progressFill.style.transform = 'scaleX(' + (showPct ? pct / 100 : 0) + ')';
    els.progressTrack.setAttribute('aria-valuenow', showPct ? String(pct) : '0');
    els.progressTrack.setAttribute('aria-valuetext', showPct ? fmt(label('focus.progress.aria', '当前任务进度：{pct}%'), { pct: pct }) : meta);
    els.progressTrack.setAttribute('aria-label', label('focus.progress.label', '当前任务进度'));

    // Step / result panel.
    let eyebrow = label('focus.step.label', '当前步骤');
    let strong = '';
    let detail = '';
    let orb = '—';
    let orbClass = '';

    if (phase === 'idle') {
      strong = label('focus.step.idleTitle', '等待下一步指令');
      detail = '';
    } else if (total === 0 && busy) {
      if (kind === 'unknown' || kind === 'daily' || kind === 'dry') {
        strong = label('focus.step.preparingTitle', '正在准备工作计划');
        detail = label('focus.step.preparingDetail', '正在读取步骤与预期…');
        orb = '…';
      } else {
        strong = label('focus.step.untrackedTitle', '后台任务执行中');
        detail = label('focus.step.untrackedDetail', '这类任务不提供分步进度，完成后会更新上次运行时间。');
        orb = '·';
      }
    } else if (total > 0 && busy) {
      const idx = Number(task.current_index) || 0;
      if (idx > 0) {
        eyebrow = fmt(label('focus.step.counter', '步骤 {i} / {n}'), { i: pad2(idx), n: pad2(total) });
        strong = stepTitle(task.current_id, task.current_title) || label('focus.step.running', '正在执行…');
        if (task.step_detail) detail = task.step_detail;
        else if (phase === 'stopping') detail = label('focus.summary.stopping', '正在等待当前步骤安全收尾…');
        else detail = label('focus.step.waitingResult', '等待实际结果…');
        orb = pad2(idx);
      } else {
        strong = label('focus.step.preparingTitle', '正在准备工作计划');
        detail = label('focus.step.preparingDetail', '正在读取步骤与预期…');
        orb = '…';
      }
    } else {
      // Finished / stopped / failed: the result replaces the current step.
      eyebrow = label('focus.result.label', '本次结果');
      let summary = task.summary || '';
      if (!summary) {
        if (phase === 'failed') summary = label('focus.summary.failed', '任务异常结束，详情请查看运行日志。');
        else if (phase === 'stopped') summary = label('focus.summary.stopped', '已按请求停止；已完成的步骤保留在核对表中。');
        else summary = label('focus.summary.finished', '任务已结束。');
      }
      strong = summary;
      detail = task.report_name ? fmt(label('focus.summary.report', '报告：{name}'), { name: task.report_name }) : label('focus.summary.runLog', '详情已写入运行日志。');
      if (phase === 'done' && outcome === 'ok') { orb = '✓'; orbClass = 'is-ok'; }
      else if (phase === 'done') { orb = '!'; orbClass = severe ? 'is-danger' : 'is-warn'; }
      else if (phase === 'stopped') { orb = '–'; orbClass = 'is-muted'; }
      else { orb = '!'; orbClass = 'is-danger'; }
    }
    setText(els.stepEyebrow, eyebrow);
    setText(els.stepTitle, strong);
    setText(els.stepDetail, detail);
    setTitle(els.stepTitle, strong);
    setTitle(els.stepDetail, detail);
    setOrb(orb, orbClass);
  }

  // ------------------------------------------------------------------ ledger
  function normalizeStatus(st) {
    return STATUSES.indexOf(st) >= 0 ? st : 'pending';
  }

  function rowClass(st) {
    if (st === 'running') return 'is-running';
    if (st === 'warn') return 'is-warn';
    if (st === 'mismatch' || st === 'fail') return 'is-danger';
    if (st === 'planned') return 'is-planned';
    return '';
  }

  function renderSummary(counts) {
    els.ledgerSummary.textContent = '';
    const frag = document.createDocumentFragment();
    const order = ['ok', 'running', 'warn', 'mismatch', 'fail', 'skip', 'planned', 'pending'];
    for (let i = 0; i < order.length; i++) {
      const st = order[i];
      const n = Number(counts[st]) || 0;
      if (n <= 0) continue;
      const item = document.createElement('span');
      item.className = 'sum-item sum-' + st;
      item.appendChild(document.createTextNode(label('status.' + st, st) + ' '));
      const b = document.createElement('b');
      b.textContent = String(n);
      item.appendChild(b);
      frag.appendChild(item);
    }
    els.ledgerSummary.appendChild(frag);
  }

  function buildRows(rows) {
    const frag = document.createDocumentFragment();
    for (let i = 0; i < rows.length; i++) {
      const r = rows[i] || {};
      const st = normalizeStatus(r.status);
      const tr = document.createElement('tr');
      const rc = rowClass(st);
      if (rc) tr.className = rc;

      const tdStep = document.createElement('td');
      tdStep.className = 'cell-step';
      const stepName = stepTitle(r.id, r.title) || '—';
      tdStep.textContent = stepName;
      tdStep.title = stepName;

      const tdStatus = document.createElement('td');
      const pill = document.createElement('span');
      pill.className = 'status status-' + st;
      pill.textContent = label('status.' + st, st);
      tdStatus.appendChild(pill);

      const tdExpected = document.createElement('td');
      tdExpected.className = 'cell-expected';
      const expected = typeof r.expected === 'string' ? r.expected : '';
      tdExpected.textContent = expected || '—';
      if (expected) tdExpected.title = expected;

      const tdActual = document.createElement('td');
      tdActual.className = 'cell-actual';
      const actual = typeof r.actual === 'string' ? r.actual : '';
      const detailText = typeof r.detail === 'string' ? r.detail : '';
      let shown = '';
      if (st === 'running' && !actual && !detailText) shown = label('focus.step.running', '正在执行…');
      else if (actual && detailText) shown = actual === detailText ? actual : actual + ' · ' + detailText;
      else if (actual) shown = actual;
      else if (detailText) shown = detailText;
      else shown = '—';
      tdActual.textContent = shown;
      if (shown !== '—') tdActual.title = shown;

      tr.appendChild(tdStep);
      tr.appendChild(tdStatus);
      tr.appendChild(tdExpected);
      tr.appendChild(tdActual);
      frag.appendChild(tr);
    }
    els.ledgerRows.textContent = '';
    els.ledgerRows.appendChild(frag);
  }

  function renderLedger(s) {
    const task = s.task || {};
    const rows = Array.isArray(task.rows) ? task.rows : [];
    const counts = task.counts || {};
    const phase = task.phase || 'idle';
    const kind = task.kind || 'idle';
    const busy = task.busy === true;
    if (rows.length > 0) {
      els.ledgerEmpty.hidden = true;
      els.ledgerTable.hidden = false;
      renderSummary(counts);
      let key = '';
      for (let i = 0; i < rows.length; i++) {
        const r = rows[i] || {};
        key += [r.id, r.status, r.title, r.expected, r.actual, r.detail].join('\u001f') + '\u001e';
      }
      if (key !== state.rowsKey) {
        state.rowsKey = key;
        buildRows(rows);
      }
      return;
    }
    els.ledgerTable.hidden = true;
    els.ledgerEmpty.hidden = false;
    els.ledgerSummary.textContent = '';
    state.rowsKey = '';
    let titleKey = 'ledger.empty.title';
    let titleFb = '尚无任务记录';
    let detailKey = 'ledger.empty.detail';
    let detailFb = '开始每日任务或干跑分析后，各步骤的预期与实际会逐项列在这里。';
    if (phase !== 'idle') {
      if (busy) {
        if (kind === 'unknown' || kind === 'daily' || kind === 'dry') {
          titleKey = 'ledger.preparing.title'; titleFb = '正在读取任务步骤…';
          detailKey = 'ledger.preparing.detail'; detailFb = '工作线程启动后，预期与实际会逐项出现。';
        } else {
          titleKey = 'ledger.untracked.title'; titleFb = '该任务不提供分步核对';
          detailKey = 'ledger.untracked.detail'; detailFb = '任务状态以上方进度为准，详细输出请查看运行日志。';
        }
      } else if (kind === 'daily' || kind === 'dry') {
        titleKey = 'ledger.endedNoSteps.title'; titleFb = '本次任务没有分步记录';
        detailKey = 'ledger.endedNoSteps.detail'; detailFb = '每日任务与干跑分析会在此逐项核对预期与实际。';
      } else {
        titleKey = 'ledger.untracked.title'; titleFb = '该任务不提供分步核对';
        detailKey = 'ledger.untracked.detail'; detailFb = '任务状态以上方进度为准，详细输出请查看运行日志。';
      }
    }
    setText(els.ledgerEmptyTitle, label(titleKey, titleFb));
    // Idle: the title alone is the empty state; explain only non-idle special cases.
    setText(els.ledgerEmptyDetail, phase === 'idle' ? '' : label(detailKey, detailFb));
  }

  // ------------------------------------------------------------------ actions
  function setDisabled(btn, disabled, title) {
    btn.disabled = !!disabled;
    setTitle(btn, title);
  }

  function setAriaBusy(btn, busy) {
    if (busy) btn.setAttribute('aria-busy', 'true'); else btn.removeAttribute('aria-busy');
  }

  function renderActions(s) {
    const offline = state.offline || !state.ready || !s;
    const actions = (s && s.actions) || {};
    const task = (s && s.task) || {};
    const busy = task.busy === true;
    const stopping = task.phase === 'stopping';
    const pending = state.pending;
    const actionPending = pending && pending !== 'preview' ? pending : null;
    const offTitle = label('ov.conn.error', '本地界面不可用');
    const busyTitle = label('quick.titleBusy', '任务运行中，完成或停止后再试');
    const lockStart = offline || actionPending !== null;

    setDisabled(els.btnDaily, lockStart || !actions.daily,
      offline ? offTitle : (!actions.daily ? busyTitle : label('quick.titleDaily', '按已保存的每日任务勾选开始')));
    setDisabled(els.btnLaunch, lockStart || !actions.launch,
      offline ? offTitle : (!actions.launch ? busyTitle : label('quick.launchTitle', '通过计划任务启动游戏，不弹出 UAC')));
    setDisabled(els.btnSelftest, lockStart || !actions.selftest,
      offline ? offTitle : (!actions.selftest ? busyTitle : label('quick.selftestTitle', '检查窗口、截图、OCR 与画面识别是否正常')));
    setDisabled(els.btnDry, lockStart || !actions.dry,
      offline ? offTitle : (!actions.dry ? busyTitle : label('quick.dryTitle', '只读分析每日计划，不点击、不移动')));

    let stopTitle;
    if (offline) stopTitle = offTitle;
    else if (stopping || pending === 'stop') stopTitle = label('focus.stopStoppingTitle', '停止请求已发送，正在等待收尾');
    else if (busy) stopTitle = label('focus.stopBusyTitle', '请求停止；当前步骤会在安全检查点收尾');
    else stopTitle = label('focus.stopIdleTitle', '当前没有运行中的任务');
    setDisabled(els.btnStop, lockStart || !actions.stop, stopTitle);

    setAriaBusy(els.btnDaily, pending === 'daily');
    setAriaBusy(els.btnLaunch, pending === 'launch');
    setAriaBusy(els.btnSelftest, pending === 'selftest');
    setAriaBusy(els.btnDry, pending === 'dry');
    setAriaBusy(els.btnStop, pending === 'stop');

    setText(els.dailyHint, (busy || !actions.daily) && !offline ? label('quick.dailyBusy', '任务运行中，暂不可开始') : label('quick.dailyHint', '按已保存的勾选执行'));
    setText(els.stopLabel, stopping || pending === 'stop' ? label('focus.stopStopping', '正在停止…') : label('focus.stop', '停止当前任务'));
  }

  // ------------------------------------------------------------------ state pipeline
  function render(s) {
    renderTelemetry(s);
    renderPreview(s);
    renderFocus(s);
    renderLedger(s);
    renderActions(s);
  }

  function applyState(dto) {
    if (!dto || typeof dto !== 'object' || dto.ok === false) return false;
    const seq = Number(dto.seq);
    if (isFinite(seq) && seq <= state.seq) return false;
    if (isFinite(seq)) state.seq = seq;
    state.snap = dto;
    const task = dto.task || {};
    state.elapsedBase = Math.max(0, Number(task.elapsed_ms) || 0);
    state.elapsedAt = performance.now();
    state.elapsedActive = task.busy === true && (task.phase === 'running' || task.phase === 'stopping');
    render(dto);
    return true;
  }

  function handleState(dto) {
    if (!state.ready || state.offline) return;
    applyState(dto);
  }

  function setOffline() {
    state.offline = true;
    state.ready = false;
    state.snap = null;
    state.pending = null;
    clearFrame();
    html.setAttribute('data-ready', '0');
    setBridge('error');
    renderPreview(null);
    renderActions(null);
  }

  // ------------------------------------------------------------------ actions
  async function performAction(action, methodName) {
    if (!state.ready || state.offline || !state.api) return;
    if (state.pending !== null) return;
    const snap = state.snap;
    if (!snap || !snap.actions || snap.actions[action] !== true) return;
    const method = state.api[methodName];
    if (typeof method !== 'function') { showToast(label('error.action_failed', '操作失败，请查看运行日志。'), 'error'); return; }
    state.pending = action;
    renderActions(snap);
    try {
      const res = await method();
      if (res && res.state) applyState(res.state);
      if (!res || res.ok !== true) {
        showToast(errorText(res), 'error');
      } else if (action === 'stop' && res.noop !== true && res.duplicate !== true) {
        showToast(label('toast.stopRequested', '已请求停止，将在当前步骤的安全检查点收尾。'), 'warn', 4000);
      }
    } catch (err) {
      showToast(label('error.action_failed', '操作失败，请查看运行日志。'), 'error');
    } finally {
      state.pending = null;
      if (state.snap) renderActions(state.snap);
      else renderActions(null);
    }
  }

  async function togglePreview() {
    if (!state.ready || state.offline || !state.api || state.pending !== null) return;
    const pv = state.snap && state.snap.preview ? state.snap.preview : {};
    const want = pv.active !== true;
    state.pending = 'preview';
    renderActions(state.snap);
    renderPreview(state.snap);
    try {
      const res = await state.api.setPreviewActive(want === true);
      if (res && res.ok === true) {
        state.userPaused = !want;
        if (res.state) applyState(res.state);
      } else {
        showToast(errorText(res || { error: { code: 'preview' } }), 'error');
      }
    } catch (err) {
      showToast(label('error.preview', '无法切换预览状态，请重试。'), 'error');
    } finally {
      state.pending = null;
      if (state.snap) { renderActions(state.snap); renderPreview(state.snap); }
    }
  }

  function bindUi() {
    els.btnDaily.addEventListener('click', function () { performAction('daily', 'runDaily'); });
    els.btnLaunch.addEventListener('click', function () { performAction('launch', 'launchGame'); });
    els.btnSelftest.addEventListener('click', function () { performAction('selftest', 'runSelfCheck'); });
    els.btnDry.addEventListener('click', function () { performAction('dry', 'dryRun'); });
    els.btnStop.addEventListener('click', function () { performAction('stop', 'stopCurrent'); });
    els.btnPause.addEventListener('click', function () { togglePreview(); });
  }

  // Pause frame delivery while the page is hidden (e.g. minimized assistant).
  function onVisibilityChange() {
    if (!state.ready || state.offline || !state.api) return;
    if (document.hidden) {
      const pv = state.snap && state.snap.preview ? state.snap.preview : {};
      if (pv.active === true && state.userPaused !== true) {
        state.autoHidden = true;
        state.api.setPreviewActive(false).then(function (res) {
          if (res && res.ok && res.state && document.hidden) applyState(res.state);
        }).catch(function () { /* next visible tick resubscribes */ });
      }
    } else if (state.autoHidden) {
      state.autoHidden = false;
      if (state.userPaused !== true) {
        state.api.setPreviewActive(true).then(function (res) {
          if (res && res.ok && res.state && !document.hidden) applyState(res.state);
        }).catch(function () { /* user can press resume */ });
      }
    }
  }

  async function boot() {
    bindUi();
    document.addEventListener('visibilitychange', onVisibilityChange);
    // Preview release for reload/navigation/close is driven by the native host
    // (QWebEnginePage.loadStarted / host close / destruction) instead of a
    // QWebChannel call from this dying document: QWebEngine keeps ONE transport
    // for the whole page lifetime, so a response to an unload-time request would
    // be delivered to the next document's fresh QWebChannel. Visibility changes
    // above still pause and resume normal page switches while this document lives.
    setInterval(function () {
      if (!state.ready || !state.snap) return;
      tickElapsed();
      renderPreview(state.snap);
    }, 250);
    try {
      if (typeof window.CspOverviewBridge === 'undefined' || typeof window.CspOverviewBridge.connect !== 'function') throw new Error('bridge_script_missing');
      const api = await window.CspOverviewBridge.connect({ onState: handleState, onPreviewFrame: handlePreviewFrame });
      state.api = api;
      const snap = await api.getSnapshot();
      if (!snap || snap.ok !== true || !snap.labels) throw new Error('snapshot_failed');
      applyLabels(snap);
      state.ready = true;
      state.offline = false;
      setBridge('connected');
      applyState(snap);
      // Subscribe to preview frames only now; the bridge keeps them paused until asked.
      state.pending = 'preview';
      renderActions(state.snap);
      renderPreview(state.snap);
      try {
        const res = await api.setPreviewActive(true);
        if (res && res.ok === true && res.state) applyState(res.state);
      } catch (err) {
        showToast(label('error.preview', '无法切换预览状态，请重试。'), 'error');
      } finally {
        state.pending = null;
        if (state.snap) { renderActions(state.snap); renderPreview(state.snap); }
      }
      html.setAttribute('data-ready', '1');
    } catch (err) {
      setOffline();
    }
  }

  boot();
})();
