/* CSP · logs page controller (strict CSP: external script, no eval, no inline handlers).
 *
 * Protocol is intentionally unchanged from the landing slice:
 *   CspBridge.connect({ onLogBatch, onNotice }) → getSnapshot / getLogs /
 *   clearLogs / exportLogs / openLogDir, plus the log_batch & notice signals.
 * Data guarantees kept here: numeric seq de-duplication + gap repair, epoch resets,
 * buffered early signals, level filtering, ring-size trimming, auto-follow.
 *
 * Visual layer: native-height rows (no fixed ROW_H truncation), textContent only,
 * incremental append with bounded DOM (<= ring_max), bottom anchoring that survives
 * wrapped rows and throttled paint frames, and an explicit paused-reading state.
 */
(function () {
  'use strict';

  const LEVELS = ['info', 'ok', 'warn', 'err'];
  const LEVEL_KEY = { info: '信息', ok: '成功', warn: '警告', err: '错误' };
  const PIN_FRAMES = 5;

  /* New UI-only strings live here until the shared catalog / WebUiBridge.labels()
   * adopts them. Existing labels always come from snapshot.labels (zh or en). */
  const EN_EMBEDDED = {
    '日志内容': 'Log content',
    '按日志级别筛选': 'Filter by log level',
    '日志操作': 'Log actions',
    '暂无日志': 'No logs yet',
    '任务开始后显示。': 'Logs appear here once a task starts.',
    '当前筛选下无日志': 'No logs in this filter',
    '查看全部': 'View all'
  };

  const $ = function (id) { return document.getElementById(id); };
  const html = document.documentElement;
  const logScroll = $('logScroll');
  const logList = $('logList');
  const emptyState = $('emptyState');
  const emptyTitle = $('emptyTitle');
  const emptyHint = $('emptyHint');
  const emptyAction = $('emptyAction');
  const btnBottom = $('btnBottom');
  const jumpNew = $('jumpNew');
  const chkFollow = $('chkFollow');
  const btnOpenDir = $('btnOpenDir');
  const btnExport = $('btnExport');
  const btnClear = $('btnClear');
  const pill = $('bridgePill');
  const pillText = $('pillText');
  const liveState = $('liveState');
  const liveText = $('liveText');
  const countsText = $('countsText');
  const toast = $('toast');

  // Input-modality mirror for robust focus rings in Qt WebEngine.
  document.addEventListener('keydown', function () { html.dataset.inputModality = 'keyboard'; }, true);
  document.addEventListener('pointerdown', function () {
    if (html.dataset.inputModality === 'keyboard') html.dataset.inputModality = 'pointer';
  }, true);

  const state = {
    api: null,
    labels: {},
    language: 'zh',
    online: false,

    records: [],
    filtered: [],
    pending: new Map(),
    lastApplied: 0,
    epoch: 0,
    ringMax: 3000,

    filter: 'all',
    filterVersion: 0,
    renderedGeneration: -1,
    renderedLastSeq: 0,

    autoFollow: true,
    pinnedBottom: true,
    unseen: 0,

    initialSyncDone: false,
    buffered: [],
    repairing: false,
    repairTimer: null,
    toastTimer: null,

    pinScheduled: false,
    pinToken: 0,
    pinTimer: null,
    programmatic: false
  };

  /* ---------------------------------------------------------------- i18n */
  function own(obj, key) { return Object.prototype.hasOwnProperty.call(obj, key); }

  function label(key, fallback) {
    const value = state.labels[key];
    if (typeof value === 'string' && value.length > 0) return value;
    if (state.language === 'en' && own(EN_EMBEDDED, key)) return EN_EMBEDDED[key];
    return fallback || key;
  }

  function applyLabels(snapshot) {
    state.labels = (snapshot.labels && typeof snapshot.labels === 'object') ? snapshot.labels : {};
    state.language = snapshot.language === 'en' ? 'en' : 'zh';
    html.lang = state.language === 'en' ? 'en' : 'zh-CN';
    html.dataset.language = state.language;

    const nodes = document.querySelectorAll('[data-i18n]');
    for (let i = 0; i < nodes.length; i++) {
      const node = nodes[i];
      const key = node.getAttribute('data-i18n');
      node.textContent = label(key, key);
    }
    const ariaNodes = document.querySelectorAll('[data-i18n-aria]');
    for (let i = 0; i < ariaNodes.length; i++) {
      const node = ariaNodes[i];
      const key = node.getAttribute('data-i18n-aria');
      node.setAttribute('aria-label', label(key, node.getAttribute('aria-label') || key));
    }
    const titleNodes = document.querySelectorAll('[data-i18n-title]');
    for (let i = 0; i < titleNodes.length; i++) {
      const node = titleNodes[i];
      const key = node.getAttribute('data-i18n-title');
      node.setAttribute('title', label(key, node.getAttribute('title') || key));
    }
    document.title = label('运行日志', '运行日志') + ' · Silver Palace';
  }

  /* ------------------------------------------------------------- feedback */
  function setPill(text, cls) {
    pill.className = 'pill ' + cls;
    pillText.textContent = text;
  }

  function showToast(text, isError) {
    if (!text) return;
    toast.textContent = text;
    toast.className = 'toast' + (isError ? ' is-error' : '');
    toast.hidden = false;
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { toast.hidden = true; state.toastTimer = null; }, 2600);
  }

  function setButtonsEnabled(on) {
    state.online = !!on;
    btnOpenDir.disabled = !state.online;
    btnExport.disabled = !state.online;
    btnClear.disabled = !state.online;
  }

  /* ------------------------------------------------------- protocol layer */
  function resetLocal(epoch, startSeq) {
    state.epoch = epoch || 0;
    state.records = [];
    state.filtered = [];
    state.pending.clear();
    state.lastApplied = Math.max(0, (startSeq || 1) - 1);
    state.filterVersion += 1;
    state.renderedGeneration = -1;
    state.renderedLastSeq = 0;
    state.pinnedBottom = true;
    state.unseen = 0;
    logScroll.scrollTop = 0;
  }

  function trimRecords() {
    const extra = state.records.length - state.ringMax;
    if (extra > 0) state.records.splice(0, extra);
  }

  function appendSequential(rec) {
    state.records.push(rec);
    state.lastApplied = rec[0];
  }

  function ingest(records) {
    if (!Array.isArray(records)) return;
    for (let i = 0; i < records.length; i++) {
      const rec = records[i];
      if (!Array.isArray(rec) || rec.length !== 4) continue;
      const seq = rec[0];
      if (typeof seq !== 'number' || !isFinite(seq) || seq <= state.lastApplied) continue;
      let level = String(rec[2] || 'info').toLowerCase();
      if (LEVELS.indexOf(level) < 0) level = 'info';
      const normalized = [seq, String(rec[1]), level, String(rec[3])];
      if (seq === state.lastApplied + 1) {
        appendSequential(normalized);
        let next;
        while (state.pending.has(state.lastApplied + 1)) {
          next = state.pending.get(state.lastApplied + 1);
          state.pending.delete(next[0]);
          appendSequential(next);
        }
      } else if (seq > state.lastApplied + 1) {
        if (!state.pending.has(seq)) state.pending.set(seq, normalized);
      }
    }
    trimRecords();
  }

  function handleBatch(dto) {
    if (!dto || typeof dto !== 'object') return;
    if (dto.reset) {
      if ((dto.epoch || 0) >= state.epoch) resetLocal(dto.epoch || 0, dto.next_seq || 1);
      updateAll();
      return;
    }
    if ((dto.epoch || 0) > state.epoch) {
      const first = (dto.records && dto.records.length) ? dto.records[0][0] : (dto.next_seq || 1);
      resetLocal(dto.epoch, first);
    }
    if ((dto.epoch || 0) < state.epoch) return;
    if (dto.records) ingest(dto.records);
    if (state.pending.size > 0) scheduleRepair();
    updateAll();
  }

  function onSignal(dto) {
    if (!state.initialSyncDone) { state.buffered.push(dto); return; }
    handleBatch(dto);
  }

  function scheduleRepair() {
    if (state.repairing || state.repairTimer || !state.api || !state.initialSyncDone) return;
    state.repairTimer = setTimeout(runRepair, 90);
  }

  async function runRepair() {
    state.repairTimer = null;
    if (state.repairing) return;
    state.repairing = true;
    try {
      let guard = 0;
      while (state.pending.size > 0 && guard < 8) {
        guard += 1;
        const r = await state.api.getLogs(state.lastApplied, 500);
        if (!r || !r.ok) break;
        if (r.epoch > state.epoch) resetLocal(r.epoch, r.records && r.records.length ? r.records[0][0] : r.next_seq);
        const recs = r.records || [];
        if (recs.length && recs[0][0] > state.lastApplied + 1) {
          // Older entries were evicted from the backend ring while disconnected.
          state.lastApplied = recs[0][0] - 1;
        }
        ingest(recs);
        if (!r.has_more) break;
      }
    } catch (err) { /* keep current data; the next live batch may retry */ }
    finally {
      state.repairing = false;
      if (state.pending.size > 0) scheduleRepair();
      updateAll();
    }
  }

  /* ------------------------------------------------------- render: data */
  function buildFiltered() {
    if (state.filter === 'all') {
      state.filtered = state.records;
    } else {
      const want = state.filter;
      state.filtered = state.records.filter(function (r) { return r[2] === want; });
    }
  }

  function updateCounts() {
    const counts = { info: 0, ok: 0, warn: 0, err: 0 };
    for (let i = 0; i < state.records.length; i++) {
      const lv = state.records[i][2];
      if (own(counts, lv)) counts[lv] += 1;
    }
    $('cnt-all').textContent = String(state.records.length);
    $('cnt-info').textContent = String(counts.info);
    $('cnt-ok').textContent = String(counts.ok);
    $('cnt-warn').textContent = String(counts.warn);
    $('cnt-err').textContent = String(counts.err);
  }

  function updateEmpty(shown) {
    emptyState.hidden = shown > 0;
    if (shown > 0) return;
    if (state.records.length === 0) {
      emptyTitle.textContent = label('暂无日志', '暂无日志');
      emptyHint.textContent = label('任务开始后显示。', '任务开始后显示。');
      emptyHint.hidden = false;
      emptyAction.hidden = true;
    } else {
      emptyTitle.textContent = label('当前筛选下无日志', '当前筛选下无日志');
      emptyHint.textContent = '';
      emptyHint.hidden = true;
      emptyAction.textContent = label('查看全部', '查看全部');
      emptyAction.hidden = false;
    }
  }

  /* ----------------------------------------------- render: native rows */
  function createRow(rec) {
    const row = document.createElement('li');
    row.className = 'log-row';
    row.dataset.seq = String(rec[0]);
    row.dataset.level = rec[2];

    const time = document.createElement('span');
    time.className = 'log-time';
    time.textContent = rec[1];

    const lv = document.createElement('span');
    lv.className = 'log-level lv-' + rec[2];
    const dot = document.createElement('i');
    dot.className = 'level-dot';
    dot.setAttribute('aria-hidden', 'true');
    const lvText = document.createElement('span');
    lvText.textContent = label(LEVEL_KEY[rec[2]] || '信息', rec[2]);
    lv.appendChild(dot);
    lv.appendChild(lvText);

    const msg = document.createElement('span');
    msg.className = 'log-msg';
    msg.textContent = rec[3]; // never innerHTML: log text is untrusted data

    row.appendChild(time);
    row.appendChild(lv);
    row.appendChild(msg);
    return row;
  }

  // First index whose seq is greater than `seq`; the filtered view is ascending.
  function firstSeqAfter(view, seq) {
    let lo = 0;
    let hi = view.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (view[mid][0] <= seq) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }

  /* Append only what is new; evict head rows if the frontend ring wrapped.
   * Returns { appended (new arrivals only), removed, rebuilt }. */
  function syncRows() {
    const view = state.filtered;
    const rebuilt = state.renderedGeneration !== state.filterVersion;
    if (view.length === 0) {
      if (logList.childElementCount) logList.replaceChildren();
      state.renderedGeneration = state.filterVersion;
      state.renderedLastSeq = 0;
      html.dataset.rows = '0';
      return { appended: 0, removed: 0, rebuilt: rebuilt };
    }
    if (rebuilt) {
      logList.replaceChildren();
      state.renderedGeneration = state.filterVersion;
      state.renderedLastSeq = 0;
    }

    let removed = 0;
    const firstSeq = view[0][0];
    while (logList.firstElementChild && Number(logList.firstElementChild.dataset.seq) < firstSeq) {
      logList.removeChild(logList.firstElementChild);
      removed += 1;
    }

    const start = firstSeqAfter(view, state.renderedLastSeq);
    let appended = 0;
    if (start < view.length) {
      const frag = document.createDocumentFragment();
      for (let i = start; i < view.length; i++) frag.appendChild(createRow(view[i]));
      appended = view.length - start;
      logList.appendChild(frag);
      state.renderedLastSeq = view[view.length - 1][0];
    }
    html.dataset.rows = String(logList.childElementCount);
    return { appended: rebuilt ? 0 : appended, removed: removed, rebuilt: rebuilt };
  }

  /* ------------------------------------------------------- follow / pin */
  function isAtBottom() {
    return (logScroll.scrollHeight - logScroll.scrollTop - logScroll.clientHeight) <= 2;
  }

  function updateLiveState() {
    const following = state.autoFollow && state.pinnedBottom;
    html.dataset.autoFollow = state.autoFollow ? '1' : '0';
    html.dataset.pinned = state.pinnedBottom ? '1' : '0';
    html.dataset.unseen = String(state.unseen);
    liveState.className = 'live' + (following ? '' : ' paused');
    liveText.textContent = following
      ? label('跟随中', '跟随中')
      : label('已暂停', '已暂停');

    const showJump = state.filtered.length > 0 && !state.pinnedBottom;
    btnBottom.hidden = !showJump;
    const badge = showJump && state.unseen > 0;
    jumpNew.hidden = !badge;
    jumpNew.textContent = badge ? '+' + state.unseen : '';
    if (showJump) {
      const text = label('回到底部', '回到底部') + (badge ? ' +' + state.unseen : '');
      btnBottom.setAttribute('aria-label', text);
    } else {
      btnBottom.removeAttribute('aria-label');
    }
  }

  function cancelPin() {
    state.pinToken += 1;
    if (state.pinTimer !== null) {
      clearTimeout(state.pinTimer);
      state.pinTimer = null;
    }
    state.pinScheduled = false;
    state.programmatic = false;
  }

  function syncPinnedToViewport() {
    if (state.programmatic) return;
    if (state.filtered.length === 0) {
      if (!state.pinnedBottom) { state.pinnedBottom = true; updateLiveState(); }
      return;
    }
    const atBottom = isAtBottom();
    if (atBottom) {
      if (!state.pinnedBottom || state.unseen !== 0) {
        state.pinnedBottom = true;
        state.unseen = 0;
        updateLiveState();
      }
    } else if (state.pinnedBottom) {
      state.pinnedBottom = false;
      updateLiveState();
    }
  }

  /* Pin synchronously first, then settle for a few short ticks so the newest
   * wrapped row is never left partly below the real bottom. Short timers are
   * deliberate: auto-follow is behavior, not an animation, and must still work
   * when the window is occluded or when paint frames are throttled. */
  function pinToBottom() {
    if (!state.autoFollow || !state.pinnedBottom || state.filtered.length === 0) return;
    state.programmatic = true;
    logScroll.scrollTop = logScroll.scrollHeight;
    if (state.pinScheduled) return;
    state.pinScheduled = true;
    const token = ++state.pinToken;
    let remaining = PIN_FRAMES;
    function step() {
      if (token !== state.pinToken) return;
      if (!state.autoFollow || !state.pinnedBottom) {
        state.pinTimer = null;
        state.pinScheduled = false;
        state.programmatic = false;
        return;
      }
      logScroll.scrollTop = logScroll.scrollHeight;
      remaining -= 1;
      if (remaining > 0) {
        state.pinTimer = setTimeout(step, 16);
        return;
      }
      state.pinTimer = null;
      state.pinScheduled = false;
      state.programmatic = false;
      logScroll.scrollTop = logScroll.scrollHeight;
      syncPinnedToViewport();
    }
    state.pinTimer = setTimeout(step, 16);
  }

  function updateAll() {
    buildFiltered();
    updateCounts();
    const shown = state.filtered.length;
    const total = state.records.length;
    countsText.textContent = label('显示 {shown} / {total} 条', '显示 {shown} / {total} 条')
      .replace('{shown}', String(shown)).replace('{total}', String(total));
    html.dataset.count = String(total);
    html.dataset.visibleCount = String(shown);
    html.dataset.lastSeq = String(state.lastApplied);
    html.dataset.epoch = String(state.epoch);
    html.dataset.filter = state.filter;
    html.dataset.autoFollow = state.autoFollow ? '1' : '0';
    html.dataset.pinned = state.pinnedBottom ? '1' : '0';

    const result = syncRows();
    updateEmpty(shown);

    if (result.appended > 0) {
      if (state.autoFollow && state.pinnedBottom) {
        state.unseen = 0;
      } else {
        // Not following (toggle off at bottom, or reading older rows): count arrivals.
        if (state.pinnedBottom) state.pinnedBottom = false;
        state.unseen += result.appended;
      }
    }
    if (state.autoFollow && state.pinnedBottom && (result.rebuilt || result.appended > 0 || result.removed > 0)) {
      pinToBottom();
    }
    updateLiveState();
  }

  /* ------------------------------------------------------------ scrolling */
  let scrollTimer = null;
  logScroll.addEventListener('scroll', function () {
    if (state.programmatic || scrollTimer !== null) return;
    scrollTimer = setTimeout(function () {
      scrollTimer = null;
      syncPinnedToViewport();
    }, 16);
  }, { passive: true });

  // Give control back immediately when the reader wheels upward during a pin.
  logScroll.addEventListener('wheel', function (ev) {
    if (ev.deltaY < 0 && state.pinScheduled) {
      cancelPin();
      state.pinnedBottom = false;
      updateLiveState();
    }
  }, { passive: true });

  chkFollow.addEventListener('change', function () {
    state.autoFollow = !!chkFollow.checked;
    if (state.autoFollow) {
      state.pinnedBottom = true;
      state.unseen = 0;
      updateLiveState();
      pinToBottom();
    } else {
      cancelPin();
      syncPinnedToViewport();
      updateLiveState();
    }
  });

  btnBottom.addEventListener('click', function () {
    state.pinnedBottom = true;
    state.unseen = 0;
    if (!chkFollow.checked) { chkFollow.checked = true; state.autoFollow = true; }
    updateLiveState();
    pinToBottom();
    logScroll.focus({ preventScroll: true });
  });

  /* ---------------------------------------------------------------- chips */
  const chips = Array.prototype.slice.call(document.querySelectorAll('.chip'));

  function selectFilter(level) {
    if (LEVELS.indexOf(level) < 0 && level !== 'all') return;
    if (level === state.filter) return;
    state.filter = level;
    for (let i = 0; i < chips.length; i++) {
      const on = chips[i].getAttribute('data-level') === level;
      chips[i].classList.toggle('is-active', on);
      chips[i].setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    state.filterVersion += 1;
    state.pinnedBottom = state.autoFollow;
    state.unseen = 0;
    logScroll.scrollTop = 0;
    updateAll();
  }

  chips.forEach(function (chip) {
    chip.addEventListener('click', function () { selectFilter(chip.getAttribute('data-level')); });
  });

  emptyAction.addEventListener('click', function () {
    selectFilter('all');
    logScroll.focus({ preventScroll: true });
  });

  /* -------------------------------------------------------------- actions */
  btnClear.addEventListener('click', async function () {
    if (!state.api || btnClear.disabled) return;
    btnClear.disabled = true;
    btnClear.setAttribute('aria-busy', 'true');
    let ok = false;
    try {
      const r = await state.api.clearLogs();
      ok = !!(r && r.ok);
    } catch (err) { ok = false; }
    finally {
      btnClear.disabled = !state.online;
      btnClear.removeAttribute('aria-busy');
      showToast(ok ? label('已清空', '已清空') : label('清空失败', '清空失败'), !ok);
    }
  });

  btnExport.addEventListener('click', async function () {
    if (!state.api || btnExport.disabled) return;
    btnExport.disabled = true;
    btnExport.setAttribute('aria-busy', 'true');
    let ok = false;
    let canceled = false;
    try {
      const r = await state.api.exportLogs();
      if (r && r.ok) { ok = true; canceled = !r.exported; }
    } catch (err) { ok = false; }
    finally {
      btnExport.disabled = !state.online;
      btnExport.removeAttribute('aria-busy');
      if (ok) { if (!canceled) showToast(label('已导出', '已导出'), false); }
      else showToast(label('导出失败', '导出失败'), true);
    }
  });

  btnOpenDir.addEventListener('click', async function () {
    if (!state.api || btnOpenDir.disabled) return;
    btnOpenDir.disabled = true;
    btnOpenDir.setAttribute('aria-busy', 'true');
    let ok = false;
    try {
      const r = await state.api.openLogDir();
      ok = !!(r && r.ok);
    } catch (err) { ok = false; }
    finally {
      btnOpenDir.disabled = !state.online;
      btnOpenDir.removeAttribute('aria-busy');
      if (!ok) showToast(label('无法打开日志目录', '无法打开日志目录'), true);
    }
  });

  /* ----------------------------------------------------------------- boot */
  async function boot() {
    try {
      const noticeHandler = function (dto) {
        if (dto && typeof dto === 'object' && typeof dto.labelKey === 'string') {
          showToast(label(dto.labelKey, label('已导出', '')), dto.level === 'err');
        }
      };
      // Subscribe inside the QWebChannel init callback so no early live batch is missed.
      const api = await CspBridge.connect({ onLogBatch: onSignal, onNotice: noticeHandler });
      state.api = api;
      html.dataset.facadeFrozen = String(Object.isFrozen(api));
      html.dataset.apiKeys = Object.keys(api).sort().join(',');
      html.dataset.deleteLaterRemoved = String(!!(api.report && api.report.deleteLaterRemoved === true));
      const snapshot = await api.getSnapshot();
      if (!snapshot || !snapshot.ok) throw new Error('snapshot_failed');
      const ring = Number(snapshot.ring_max);
      state.ringMax = (isFinite(ring) && ring >= 1) ? Math.floor(ring) : 3000;
      state.ringMax = Math.min(state.ringMax, 100000);
      applyLabels(snapshot);
      state.epoch = snapshot.epoch || 0;
      setPill(label('已连接', '已连接'), 'connected');
      html.dataset.bridge = 'connected';

      let after = 0;
      let firstPage = true;
      let guard = 0;
      while (guard < 20) {
        guard += 1;
        const r = await api.getLogs(after, 500);
        if (!r || !r.ok) break;
        if (firstPage) {
          state.epoch = r.epoch || state.epoch;
          if (r.records && r.records.length) state.lastApplied = r.records[0][0] - 1;
          else state.lastApplied = Math.max(0, (r.next_seq || 1) - 1);
          firstPage = false;
        } else if (r.epoch > state.epoch) {
          resetLocal(r.epoch, r.records && r.records.length ? r.records[0][0] : r.next_seq);
        }
        ingest(r.records || []);
        after = r.next_after;
        if (!r.has_more) break;
      }
      state.initialSyncDone = true;
      const buffered = state.buffered;
      state.buffered = [];
      for (let i = 0; i < buffered.length; i++) handleBatch(buffered[i]);
      if (state.pending.size > 0) scheduleRepair();
      setButtonsEnabled(true);
      updateAll();
      html.dataset.ready = '1';
    } catch (err) {
      html.dataset.bridge = 'error';
      html.dataset.ready = 'error';
      setPill(label('加载失败', '加载失败'), 'error');
      setButtonsEnabled(false);
    }
  }

  boot();
})();
