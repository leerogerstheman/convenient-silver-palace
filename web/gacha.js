/* CSP · 月夜银厅 / Moonlit Salon — 抽卡记录 (gacha) page controller.
 * Strict CSP: external file only; DOM is built with createElement/textContent only.
 * The page is a renderer: statistics, `since`, per-banner pity, lanes, high-star
 * picks and the detail grouping are aggregated by gui/web_gacha_bridge.py from
 * production tasks.gacha logic.  JavaScript only renders that DTO, switches
 * the banner / time range through the bridge, and applies the optional local
 * quick filter on the already-returned rows. */
(function () {
  'use strict';

  /* ------------------------------------------------------------------ i18n
   * Local zh/en dictionary. Chinese source strings are the keys for a later
   * move into sc/i18n_catalog.py; the bridge reports the active UI language. */
  var I18N = {
    zh: {
      skip: '跳到主要内容',
      title: '抽卡记录',
      chipIdle: '尚未刷新',
      defaultHint: '刷新后对比旧存档识别新增单抽/十连，不判断是否首次获得。',
      refresh: '刷新记录',
      refreshBusy: '刷新中…',
      exportJson: '导出 JSON',
      exportCsv: '导出 CSV',
      importJson: '导入 JSON',
      actionsAria: '抽卡记录操作',
      poolsAria: '卡池筛选',
      poolAll: '全部卡池',
      poolLimitedPlay: '限时剧目',
      poolLimitedMonologue: '限时独白',
      poolStandardPlay: '固定剧目',
      poolStandardMonologue: '固定独白',
      timeRange: '时间范围',
      range180: '近 180 天',
      rangeAll: '至今',
      statsAria: '抽卡统计',
      statTotal: '总抽数',
      statGold: '五星（金）',
      statPurple: '四星（紫）',
      statAvg: '平均出金',
      statPity: '当前垫抽',
      statChars: '角色数量',
      ledgerTitle: '出金记录',
      ledgerSub: '横条 = 距上次五星的抽数',
      legendBar: '抽数',
      legendAvg: '均值线',
      lanesAria: '各卡池出金记录',
      haloTitle: '最近高星',
      recordsTitle: '抽卡明细',
      quickAria: '快速筛选明细',
      quickAll: '全部',
      quickHigh: '仅高星',
      quickGold: '仅出金',
      tableAria: '抽卡明细表',
      colTime: '时间',
      colName: '名称',
      colPool: '卡池',
      colRarity: '稀有度',
      colSince: '距上次五星',
      tableFoot: '稀有度按名字颜色推断',
      updatedAt: '更新于 {t}',
      updatedTitle: '记录约 1 小时延迟；数据仅保存在本机。',
      splitPity: '分池',
      laneCount: '{n} 条 · 5★ {g} · 4★ {p}',
      laneAvg: '均 {v}',
      laneAvgNone: '均 —',
      lanePity: '垫 {n}',
      laneAria: '「{pool}」出金泳道：每条横条代表距上次五星的抽数',
      laneNoGold: '该范围暂无金色记录',
      barTitle: '{name} · {time} · 距上次五星 {n} 抽',
      barAria: '{name}，{time}，距上次五星 {n} 抽',
      tipLine: '距上次五星 {n} 抽',
      emptyAll180: '近 {d} 天没有抽卡记录。',
      emptyAllHistory: '全部历史中还没有抽卡记录。',
      emptyPool180: '近 {d} 天内「{pool}」没有抽卡记录。',
      emptyPoolAllHistory: '「{pool}」在全部历史中没有抽卡记录。',
      emptyHint180: '切换到「至今」可查看更早记录，或刷新记录。',
      emptyHintAll: '刷新记录可读取游戏内抽卡记录。',
      haloCount: '5★ {g} · 4★ {p}',
      haloGroupCount: '5★ {g} · 4★ {p}',
      haloEmpty: '范围内暂无五星或四星记录。',
      fiveStarsAria: '五星',
      fourStarsAria: '四星',
      haloRowTitle: '{name} · {pool} · {time} · 距上次五星 {n} 抽',
      rarityGold: '5★ 金',
      rarityPurple: '4★ 紫',
      rarityBlue: '3★ 蓝',
      rarityNormal: '普通',
      sincePullUnit: '抽',
      sincePityUnit: '垫',
      orderGrouped: '按卡池分组',
      orderTime: '按时间倒序',
      groupMeta: '{n} 条 · 5★ {g} · 4★ {p}',
      footCounts: '存档 {save} 条 · 显示 {shown} 条',
      emptyStarFilter: '当前筛选下没有记录。',
      emptyStarHint: '切换到「全部」查看当前卡池和时间范围内的记录。',
      chipNone: '本次无新增',
      chipFirstSync: '首次同步 · {n} 条',
      chipPulls: '新增 {n} 条',
      chipTen: '十连 ×{n}',
      chipSingle: '单抽 ×{n}',
      chipUnknown: '未识别 ×{n}',
      chipError: '刷新失败',
      reportNone: '本次刷新没有新增记录。',
      reportFirstSync: '首次同步：存入 {n} 条；不判断单抽/十连。',
      reportPulls: '本次新增：{n} 条 / {g} 组（单抽 {s}、十连 {t}、未识别 {u}）。',
      reportGroupLine: '{label}: {names} ({pool} {time})',
      reportMore: '另有 {n} 组见日志',
      kindSingle: '单抽',
      kindTen: '十连',
      kindUnknown: '未识别',
      refreshing: '刷新中…',
      refreshStarted: '',
      refreshDone: '刷新完成',
      refreshAlready: '正在刷新，请稍候。',
      exportDone: '已导出 {fmt} · {n} 条记录',
      exportCancelled: '已取消导出',
      importDone: '已导入 {added} 条，存档共 {total} 条。',
      importCancelled: '已取消导入',
      connectFail: '无法连接本地服务，请从 CSP 应用打开本页。',
      err_invalid_argument: '请求参数无效。',
      err_history_unavailable: '读取抽卡记录失败，请重试。',
      err_history_invalid: '抽卡存档格式无效。',
      err_refresh_unavailable: '当前无法刷新，请在 CSP 主窗口点「刷新记录」。',
      err_refresh_failed: '刷新失败，请重试或查看运行日志。',
      err_export_failed: '导出失败，请检查保存位置是否可写。',
      err_import_failed: '导入失败，请重试。',
      err_import_invalid_json: '导入失败：文件不是有效的 JSON。',
      err_import_invalid_encoding: '导入失败：文件不是 UTF-8 编码的 JSON。',
      err_import_unreadable: '导入失败：无法读取所选文件。',
      err_import_invalid_shape: '导入失败：文件不是抽卡记录列表。',
      err_import_too_large: '导入失败：文件过大。',
      err_import_too_many: '导入失败：记录数量过多。',
      err_import_save_failed: '导入失败：无法写入本地存档。',
      err_timeout: '本地界面超时，请重试。',
      err_transport_error: '本地界面通信失败，请重试。',
      err_internal_error: '内部错误，请查看运行日志。',
      err_generic: '操作失败，请重试或查看运行日志。'
    },
    en: {
      skip: 'Skip to main content',
      title: 'Gacha History',
      chipIdle: 'Not refreshed yet',
      defaultHint: 'Infers new single/ten-pulls by comparing the previous local save; first-time ownership is not judged.',
      refresh: 'Refresh records',
      refreshBusy: 'Refreshing…',
      exportJson: 'Export JSON',
      exportCsv: 'Export CSV',
      importJson: 'Import JSON',
      actionsAria: 'Gacha history actions',
      poolsAria: 'Filter by banner',
      poolAll: 'All banners',
      poolLimitedPlay: 'Limited Play',
      poolLimitedMonologue: 'Limited Monologue',
      poolStandardPlay: 'Standard Play',
      poolStandardMonologue: 'Standard Monologue',
      timeRange: 'Time range',
      range180: 'Last 180 days',
      rangeAll: 'All time',
      statsAria: 'Gacha statistics',
      statTotal: 'Total pulls',
      statGold: '5★ (gold)',
      statPurple: '4★ (purple)',
      statAvg: 'Avg. per 5★',
      statPity: 'Current pity',
      statChars: 'Characters',
      ledgerTitle: '5★ ledger',
      ledgerSub: 'Bar = pulls since last 5★',
      legendBar: 'Pulls',
      legendAvg: 'Average',
      lanesAria: '5★ history per banner',
      haloTitle: 'Recent 4★ & 5★',
      recordsTitle: 'Pull history',
      quickAria: 'Quick-filter records',
      quickAll: 'All',
      quickHigh: '4★ & 5★',
      quickGold: '5★ only',
      tableAria: 'Pull history table',
      colTime: 'Time',
      colName: 'Name',
      colPool: 'Banner',
      colRarity: 'Rarity',
      colSince: 'Since last 5★',
      tableFoot: 'Rarity inferred from name colour',
      updatedAt: 'Updated {t}',
      updatedTitle: 'Records lag about 1 hour; data is stored on this PC only.',
      splitPity: 'Per banner',
      laneCount: '{n} records · 5★ {g} · 4★ {p}',
      laneAvg: 'Avg {v}',
      laneAvgNone: 'Avg —',
      lanePity: 'Pity {n}',
      laneAria: '{pool} 5★ lane: each bar is the pulls since the previous 5★',
      laneNoGold: 'No 5★ in this range',
      barTitle: '{name} · {time} · {n} pulls since last 5★',
      barAria: '{name}, {time}, {n} pulls since last 5★',
      tipLine: '{n} pulls since last 5★',
      emptyAll180: 'No pull records in the last {d} days.',
      emptyAllHistory: 'No pull records in the full history yet.',
      emptyPool180: 'No {pool} pull records in the last {d} days.',
      emptyPoolAllHistory: '{pool} has no pull records in the full history yet.',
      emptyHint180: 'Switch to All time for earlier records, or refresh.',
      emptyHintAll: 'Refresh records to read the in-game pull history.',
      haloCount: '5★ {g} · 4★ {p}',
      haloGroupCount: '5★ {g} · 4★ {p}',
      haloEmpty: 'No 5★ or 4★ records in this range.',
      fiveStarsAria: 'five stars',
      fourStarsAria: 'four stars',
      haloRowTitle: '{name} · {pool} · {time} · {n} pulls since last 5★',
      rarityGold: '5★ Gold',
      rarityPurple: '4★ Purple',
      rarityBlue: '3★ Blue',
      rarityNormal: 'Normal',
      sincePullUnit: 'pulls',
      sincePityUnit: 'pity',
      orderGrouped: 'Grouped by banner',
      orderTime: 'Newest first',
      groupMeta: '{n} records · 5★ {g} · 4★ {p}',
      footCounts: '{save} in save · {shown} shown',
      emptyStarFilter: 'No records match this filter.',
      emptyStarHint: 'Switch to All to see every record in this banner and range.',
      chipNone: 'No new pulls',
      chipFirstSync: 'First sync · {n} records',
      chipPulls: '{n} new',
      chipTen: 'ten-pull ×{n}',
      chipSingle: 'single ×{n}',
      chipUnknown: 'unrecognized ×{n}',
      chipError: 'Refresh failed',
      reportNone: 'No new pulls found.',
      reportFirstSync: 'First sync: {n} records stored; single/ten-pull not inferred.',
      reportPulls: '{n} new records / {g} groups (single {s}, ten-pull {t}, unrecognized {u}).',
      reportGroupLine: '{label}: {names} ({pool} {time})',
      reportMore: '{n} more groups are in the run log',
      kindSingle: 'Single',
      kindTen: 'Ten-pull',
      kindUnknown: 'Unrecognized',
      refreshing: 'Refreshing…',
      refreshStarted: '',
      refreshDone: 'Refreshed',
      refreshAlready: 'Refresh already in progress.',
      exportDone: 'Exported {fmt} · {n} records',
      exportCancelled: 'Export cancelled',
      importDone: 'Imported {added} records; {total} in save.',
      importCancelled: 'Import cancelled',
      connectFail: 'Local service unavailable. Open this page from the CSP app.',
      err_invalid_argument: 'Invalid request.',
      err_history_unavailable: 'Could not read pull history. Try again.',
      err_history_invalid: 'The pull history format is invalid.',
      err_refresh_unavailable: 'Cannot refresh here; use Refresh records in the main CSP window.',
      err_refresh_failed: 'Refresh failed. Retry or check the run log.',
      err_export_failed: 'Export failed. Check that the destination is writable.',
      err_import_failed: 'Import failed. Try again.',
      err_import_invalid_json: 'Import failed: the file is not valid JSON.',
      err_import_invalid_encoding: 'Import failed: the file is not UTF-8 JSON.',
      err_import_unreadable: 'Import failed: the file could not be read.',
      err_import_invalid_shape: 'Import failed: the file is not a list of pull records.',
      err_import_too_large: 'Import failed: the file is too large.',
      err_import_too_many: 'Import failed: too many records.',
      err_import_save_failed: 'Import failed: the local save could not be written.',
      err_timeout: 'The local UI timed out. Try again.',
      err_transport_error: 'Local UI communication failed. Please retry.',
      err_internal_error: 'Internal error. Check the run log.',
      err_generic: 'Action failed. Retry or check the run log.'
    }
  };

  var POOLS = ['all', '限时剧目', '限时独白', '固定剧目', '固定独白'];
  var RANGES = ['180', 'all'];
  var STARS = ['all', 'high', 'gold'];
  var POOL_KEYS = {
    'all': 'poolAll',
    '限时剧目': 'poolLimitedPlay',
    '限时独白': 'poolLimitedMonologue',
    '固定剧目': 'poolStandardPlay',
    '固定独白': 'poolStandardMonologue'
  };
  var STARS_GLYPH = { gold: '★★★★★', purple: '★★★★', blue: '★★★', normal: '★' };
  var REFRESH_GUARD_MS = 300000;
  var ACTIVE = [];

  /* ------------------------------------------------------------------ state + DOM */
  var state = {
    lang: 'zh', api: null, view: null, viewKey: '', lastShown: 0, lastResult: null,
    pool: 'all', range: '180', star: 'all', busy: false, actionRefresh: false,
    actionExport: false, actionImport: false, connected: false, ready: false,
    seq: 0, revision: 0, toastTimer: null, refreshTimer: null, tipTarget: null
  };

  function $(id) { return document.getElementById(id); }
  var html = document.documentElement;
  var newChip = $('newChip');
  var newChipText = $('newChipText');
  var updatedText = $('updatedText');
  var notice = $('notice');
  var poolTabs = $('poolTabs');
  var rangeGroup = $('rangeGroup');
  var quickFilter = $('quickFilter');
  var goldLanes = $('goldLanes');
  var haloCard = $('haloCard');
  var haloList = $('haloList');
  var haloCount = $('haloCount');
  var recordsCaption = $('recordsCaption');
  var recordsScroll = $('recordsScroll');
  var recordsBody = $('recordsBody');
  var footCounts = $('footCounts');
  var toast = $('toast');
  var barTip = $('barTip');
  var tipName = $('tipName');
  var tipMeta = $('tipMeta');
  var tipLine = $('tipLine');
  var btnRefresh = $('btnRefresh');
  var refreshLabel = $('refreshLabel');
  var btnExportJson = $('btnExportJson');
  var btnExportCsv = $('btnExportCsv');
  var btnImport = $('btnImport');

  /* ------------------------------------------------------------------ helpers */
  function t(key, vars) {
    var table = I18N[state.lang] || I18N.zh;
    var s = Object.prototype.hasOwnProperty.call(table, key) ? table[key]
      : (Object.prototype.hasOwnProperty.call(I18N.zh, key) ? I18N.zh[key] : key);
    if (vars) {
      s = s.replace(/\{(\w+)\}/g, function (m, k) {
        return vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : m;
      });
    }
    return s;
  }

  function hasKey(obj, key) { return !!obj && Object.prototype.hasOwnProperty.call(obj, key); }

  function errText(code) {
    var key = 'err_' + String(code || 'internal_error');
    if (code === 'import_invalid_encoding' || code === 'import_too_large' || code === 'import_too_many' || code === 'import_save_failed') {
      return t(key);
    }
    return hasKey(I18N.zh, key) ? t(key) : t('err_generic');
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function setText(node, text) { if (node) node.textContent = String(text === undefined || text === null ? '' : text); }

  function poolLabel(pool) {
    return hasKey(POOL_KEYS, pool) ? t(POOL_KEYS[pool]) : String(pool || '');
  }

  function shortTime(value) {
    var s = String(value || '');
    if (s.length >= 16) return s.slice(5, 16);
    return s;
  }

  function glyph(name) {
    var chars = Array.from(String(name || '').trim());
    return chars.length ? chars[0] : '·';
  }

  /* Local thumbnails: rows only carry a whitelisted id; the data URL lives in
     the bridge-provided view.icons table. Anything unexpected falls back to
     the original letter badge, and a decoded image that fails to load resets
     to that same badge (same box, no layout shift). */
  function iconUrlFor(iconId) {
    var icons = state.view && state.view.icons;
    if (typeof iconId !== 'string' || !iconId || !icons || typeof icons !== 'object') return '';
    if (!Object.prototype.hasOwnProperty.call(icons, iconId)) return '';
    var url = icons[iconId];
    if (typeof url !== 'string' || url.length > 4194304) return '';
    if (!/^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+=*$/.test(url)) return '';
    return url;
  }

  function resetAvatar(av, name) {
    av.classList.remove('has-art', 'is-top');
    av.removeAttribute('data-icon');
    av.textContent = glyph(name);
  }

  function paintAvatar(av, name, iconId) {
    resetAvatar(av, name);
    var url = iconUrlFor(iconId);
    if (!url) return;
    var img = document.createElement('img');
    img.className = 'avatar-art';
    img.alt = '';
    img.draggable = false;
    img.decoding = 'sync';
    img.addEventListener('error', function () {
      if (img.parentNode !== av) return;
      resetAvatar(av, name);
    });
    av.textContent = '';
    av.appendChild(img);
    av.classList.add('has-art');
    if (iconId.indexOf('char_') === 0) av.classList.add('is-top');
    av.setAttribute('data-icon', iconId);
    img.src = url;
  }

  function colorClass(color) {
    return (color === 'gold' || color === 'purple' || color === 'blue') ? color : 'normal';
  }

  function starsFor(color) { return STARS_GLYPH[color] || STARS_GLYPH.normal; }

  function rarityLabel(color) {
    if (color === 'gold') return t('rarityGold');
    if (color === 'purple') return t('rarityPurple');
    if (color === 'blue') return t('rarityBlue');
    return t('rarityNormal');
  }

  function isInt(n) { return typeof n === 'number' && isFinite(n) && Math.floor(n) === n; }

  /* ------------------------------------------------------------------ bootstrap */
  function boot() {
    if (typeof QWebChannel !== 'function' || !window.qt || !window.qt.webChannelTransport) {
      failBoot();
      return;
    }
    try {
      new QWebChannel(window.qt.webChannelTransport, function (channel) {
        ACTIVE.push(channel);
        var raw = channel.objects && channel.objects.cspGacha;
        if (!raw) { failBoot(); return; }
        ACTIVE.push(raw);
        stripDeleteLater(raw);
        if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);
        try {
          raw.gacha_updated.connect(function (payload) { onUpdated(payload); });
        } catch (err) { /* a failed signal hookup must not hide the page */ }
        try {
          if (window.CspBackdrop && typeof window.CspBackdrop.bind === 'function') {
            window.CspBackdrop.bind(raw, invoke);
          }
        } catch (err) { /* optional appearance layer must not break page boot */ }
        var api = {
          get_snapshot: function () { return invoke(raw, 'get_snapshot', [], 12000); },
          get_view: function (pool, range) { return invoke(raw, 'get_view', [pool, range], 12000); },
          refresh: function () { return invoke(raw, 'refresh', [], 0); },
          export_history: function (fmt) { return invoke(raw, 'export_history', [fmt], 0); },
          import_history: function () { return invoke(raw, 'import_history', [], 0); }
        };
        state.api = api;
        api.get_snapshot().then(onSnapshot, function () { failBoot(); });
      });
    } catch (err) {
      failBoot();
    }
  }

  function stripDeleteLater(raw) {
    try { delete raw.deleteLater; } catch (err) { /* ignore */ }
    try { delete raw['deleteLater()']; } catch (err) { /* ignore */ }
    if (typeof raw.deleteLater === 'function') {
      try { Object.defineProperty(raw, 'deleteLater', { value: undefined, writable: false, configurable: false }); } catch (err) { /* ignore */ }
    }
  }

  function invoke(raw, name, args, timeoutMs) {
    return new Promise(function (resolve) {
      var done = false;
      var timer = null;
      function finish(value) {
        if (done) return;
        done = true;
        if (timer !== null) { clearTimeout(timer); timer = null; }
        if (value && typeof value === 'object') resolve(value);
        else resolve({ ok: false, error: { code: 'transport_error' } });
      }
      if (timeoutMs > 0) {
        timer = setTimeout(function () { finish({ ok: false, error: { code: 'timeout' } }); }, timeoutMs);
      }
      try {
        raw[name].apply(raw, args.concat([finish]));
      } catch (err) {
        finish({ ok: false, error: { code: 'transport_error' } });
      }
    });
  }

  function failBoot() {
    state.connected = false; state.ready = false; state.busy = false;
    html.dataset.ready = 'error';
    html.dataset.bridge = 'unavailable';
    showNotice(t('connectFail'));
    renderChip();
    updateBusy();
    updateDataset();
  }

  function showNotice(text) { setText(notice, text); notice.hidden = !text; }
  function clearNotice() { notice.hidden = true; setText(notice, ''); }

  function showToast(text, kind) {
    if (!text) return;
    setText(toast, text);
    toast.className = 'toast' + (kind === 'error' ? ' is-error' : kind === 'ok' ? ' is-ok' : ' is-info');
    toast.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    toast.setAttribute('aria-live', kind === 'error' ? 'assertive' : 'polite');
    toast.hidden = false;
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { toast.hidden = true; state.toastTimer = null; }, kind === 'error' ? 7000 : 3600);
  }

  /* ------------------------------------------------------------------ language */
  function applyLanguage(lang) {
    state.lang = (lang === 'en') ? 'en' : 'zh';
    html.lang = state.lang === 'en' ? 'en' : 'zh-CN';
    html.dataset.language = state.lang;
    var nodes = document.querySelectorAll('[data-i18n]');
    for (var i = 0; i < nodes.length; i++) {
      var key = nodes[i].getAttribute('data-i18n');
      if (key) nodes[i].textContent = t(key);
    }
    var ariaNodes = document.querySelectorAll('[data-i18n-aria]');
    for (var j = 0; j < ariaNodes.length; j++) {
      var akey = ariaNodes[j].getAttribute('data-i18n-aria');
      if (akey) ariaNodes[j].setAttribute('aria-label', t(akey));
    }
    document.title = t('title') + ' · Silver Palace';
  }

  /* ------------------------------------------------------------------ snapshot / view flow */
  function onSnapshot(snap) {
    if (!snap || !snap.ok || !snap.view) {
      state.connected = false; state.ready = false;
      html.dataset.ready = 'error';
      html.dataset.bridge = 'connected';
      showNotice(errText(snap && snap.error && snap.error.code || 'history_unavailable'));
      renderChip(); updateBusy(); updateDataset();
      return;
    }
    state.revision = isInt(snap.revision) ? snap.revision : 0;
    state.lastResult = snap.last_result || null;
    state.busy = !!snap.busy;
    state.actionRefresh = state.busy;
    state.connected = true;
    applyLanguage(snap.language);
    clearNotice();
    applyView(snap.view);
    state.ready = true;
    html.dataset.ready = '1';
    html.dataset.bridge = 'connected';
    if (state.busy) armRefreshGuard();
    updateBusy();
    updateDataset();
    if (state.lastResult) {
      if (state.lastResult.mode === 'error') showToast(t('chipError'), 'error');
      else if (state.lastResult.mode === 'none') showToast(t('reportNone'), 'info');
      else if (state.lastResult.mode === 'first_sync') showToast(t('reportFirstSync', { n: state.lastResult.count }), 'ok');
      else showToast(t('refreshDone'), 'ok');
    }
  }

  function applyView(view) {
    if (!view || typeof view !== 'object') return;
    state.view = view;
    state.pool = view.pool;
    state.range = view.range;
    state.viewKey = view.pool + '|' + view.range;
    hideTip();
    renderAll();
    recordsScroll.scrollTop = 0;
  }

  function loadView(pool, range) {
    if (!state.api) return Promise.resolve(false);
    var seq = ++state.seq;
    return state.api.get_view(pool, range).then(function (res) {
      if (seq !== state.seq) return false;
      if (!res || !res.ok || !res.view) {
        if (state.view) { state.pool = state.view.pool; state.range = state.view.range; }
        syncTabs(); syncRange();
        showToast(errText(res && res.error && res.error.code || 'history_unavailable'), 'error');
        return false;
      }
      if (isInt(res.revision)) state.revision = Math.max(state.revision, res.revision);
      clearNotice();
      applyView(res.view);
      updateBusy();
      updateDataset();
      return true;
    }, function () {
      if (seq !== state.seq) return false;
      if (state.view) { state.pool = state.view.pool; state.range = state.view.range; }
      syncTabs(); syncRange();
      showToast(t('err_generic'), 'error');
      return false;
    });
  }

  function onUpdated(payload) {
    var wasBusy = state.busy;
    stopRefreshGuard();
    state.busy = false;
    state.actionRefresh = false;
    if (!payload || typeof payload !== 'object') {
      renderChip(); updateBusy(); updateDataset();
      return;
    }
    if (!payload.ok) {
      if (payload.error) showNotice(errText(payload.error.code));
      renderChip(); updateBusy(); syncTabs(); syncRange(); updateDataset();
      return;
    }
    if (isInt(payload.revision)) state.revision = Math.max(state.revision, payload.revision);
    if (payload.last_result) state.lastResult = payload.last_result;
    clearNotice();
    if (payload.view && payload.view.pool === state.pool && payload.view.range === state.range) {
      applyView(payload.view);
      updateBusy(); updateDataset();
    } else {
      renderChip(); updateBusy();
      loadView(state.pool, state.range);
    }
    if (wasBusy) {
      var mode = state.lastResult && state.lastResult.mode;
      if (mode === 'error') showToast(t('chipError'), 'error');
      else if (mode === 'first_sync') showToast(t('reportFirstSync', { n: state.lastResult.count }), 'ok');
      else showToast(t('refreshDone'), 'ok');
    }
    updateDataset();
  }

  /* ------------------------------------------------------------------ actions */
  function armRefreshGuard() {
    stopRefreshGuard();
    state.refreshTimer = setTimeout(function () {
      state.refreshTimer = null;
      if (!state.busy) return;
      state.busy = false; state.actionRefresh = false;
      renderChip(); updateBusy(); updateDataset();
      showToast(t('err_timeout'), 'error');
    }, REFRESH_GUARD_MS);
  }

  function stopRefreshGuard() {
    if (state.refreshTimer !== null) { clearTimeout(state.refreshTimer); state.refreshTimer = null; }
  }

  function doRefresh() {
    if (!state.api || !state.connected) return;
    if (state.busy || state.actionRefresh) { showToast(t('refreshAlready'), 'info'); return; }
    state.busy = true; state.actionRefresh = true;
    clearNotice(); renderChip(); updateBusy(); updateDataset();
    armRefreshGuard();
    state.api.refresh().then(function (res) {
      if (!res || !res.ok) {
        state.busy = false; state.actionRefresh = false; stopRefreshGuard();
        renderChip(); updateBusy(); updateDataset();
        showToast(errText(res && res.error && res.error.code || 'refresh_failed'), 'error');
        return;
      }
      if (res.dispatched) {
        showToast(t('refreshStarted'), 'info');
        if (res.already) showToast(t('refreshAlready'), 'info');
        return;
      }
      state.busy = false; state.actionRefresh = false; stopRefreshGuard();
      if (res.last_result) state.lastResult = res.last_result;
      if (isInt(res.revision)) state.revision = Math.max(state.revision, res.revision);
      if (res.view) applyView(res.view);
      renderChip(); updateBusy(); updateDataset();
      if (res.last_result && res.last_result.mode === 'error') showToast(t('chipError'), 'error');
      else showToast(t('refreshDone'), 'ok');
      if (!res.view) loadView(state.pool, state.range);
    }, function () {
      state.busy = false; state.actionRefresh = false; stopRefreshGuard();
      renderChip(); updateBusy(); updateDataset();
      showToast(t('err_generic'), 'error');
    });
  }

  function doExport(fmt) {
    if (!state.api || !state.connected || state.actionExport) return;
    if (fmt !== 'json' && fmt !== 'csv') return;
    state.actionExport = fmt; updateBusy();
    state.api.export_history(fmt).then(function (res) {
      state.actionExport = false; updateBusy();
      if (!res || !res.ok) { showToast(errText(res && res.error && res.error.code || 'export_failed'), 'error'); return; }
      if (res.cancelled || !res.exported) { showToast(t('exportCancelled'), 'info'); return; }
      showToast(t('exportDone', { fmt: String(res.format || fmt).toUpperCase(), n: res.count || 0 }), 'ok');
    }, function () {
      state.actionExport = false; updateBusy();
      showToast(t('err_generic'), 'error');
    });
  }

  function doImport() {
    if (!state.api || !state.connected || state.actionImport) return;
    state.actionImport = true; updateBusy();
    state.api.import_history().then(function (res) {
      state.actionImport = false;
      if (!res || !res.ok) {
        updateBusy();
        showToast(errText(res && res.error && res.error.code || 'import_failed'), 'error');
        return;
      }
      if (res.cancelled) { updateBusy(); showToast(t('importCancelled'), 'info'); return; }
      if (isInt(res.revision)) state.revision = Math.max(state.revision, res.revision);
      if (res.view) applyView(res.view);
      updateBusy(); updateDataset();
      showToast(t('importDone', { added: res.added || 0, total: res.total || 0 }), 'ok');
      if (!res.view) loadView(state.pool, state.range);
    }, function () {
      state.actionImport = false; updateBusy();
      showToast(t('err_generic'), 'error');
    });
  }

  function selectPool(pool) {
    if (POOLS.indexOf(pool) === -1 || !state.connected || !state.view) return;
    if (state.pool === pool && state.view.pool === pool) return;
    state.pool = pool;
    syncTabs();
    loadView(pool, state.range).then(function (ok) { if (ok) focusActiveTab(); });
  }

  function selectRange(range) {
    if (RANGES.indexOf(range) === -1 || !state.connected || !state.view) return;
    if (state.range === range && state.view.range === range) return;
    state.range = range;
    syncRange();
    loadView(state.pool, range).then(function (ok) { if (ok) focusActiveTab(); });
  }

  function selectStar(star) {
    if (STARS.indexOf(star) === -1) return;
    if (state.star === star) return;
    state.star = star;
    syncStar();
    if (state.view) { renderTable(state.view); }
    updateDataset();
  }

  function focusActiveTab() {
    var active = poolTabs.querySelector('.pool-tab.is-active');
    if (active && document.activeElement && document.activeElement.classList && document.activeElement.classList.contains('pool-tab')
        && document.activeElement !== active) {
      active.focus();
    }
  }

  /* ------------------------------------------------------------------ controls state */
  function syncTabs() {
    var tabs = poolTabs.querySelectorAll('.pool-tab');
    for (var i = 0; i < tabs.length; i++) {
      var active = tabs[i].getAttribute('data-pool') === state.pool;
      tabs[i].classList.toggle('is-active', active);
      tabs[i].setAttribute('aria-selected', active ? 'true' : 'false');
      tabs[i].tabIndex = active ? 0 : -1;
    }
    var panel = $('tabPanel');
    if (panel) panel.setAttribute('aria-labelledby', activeTabId(state.pool));
  }

  function activeTabId(pool) {
    return {
      'all': 'tab-all',
      '限时剧目': 'tab-limited-play',
      '限时独白': 'tab-limited-monologue',
      '固定剧目': 'tab-standard-play',
      '固定独白': 'tab-standard-monologue'
    }[pool] || 'tab-all';
  }

  function syncRange() {
    var btns = rangeGroup.querySelectorAll('.seg-btn[data-range]');
    for (var i = 0; i < btns.length; i++) {
      var active = btns[i].getAttribute('data-range') === state.range;
      btns[i].classList.toggle('is-active', active);
      btns[i].setAttribute('aria-pressed', active ? 'true' : 'false');
    }
  }

  function syncStar() {
    var btns = quickFilter.querySelectorAll('[data-star]');
    for (var i = 0; i < btns.length; i++) {
      var active = btns[i].getAttribute('data-star') === state.star;
      btns[i].classList.toggle('is-active', active);
      btns[i].setAttribute('aria-pressed', active ? 'true' : 'false');
    }
  }

  function updateBusy() {
    var on = state.connected && state.ready;
    var busy = !!state.busy;
    btnRefresh.disabled = !on || busy;
    btnRefresh.classList.toggle('is-busy', busy);
    btnRefresh.setAttribute('aria-busy', busy ? 'true' : 'false');
    setText(refreshLabel, t(busy ? 'refreshBusy' : 'refresh'));
    btnExportJson.disabled = !on || !!state.actionExport || !!state.actionImport;
    btnExportCsv.disabled = !on || !!state.actionExport || !!state.actionImport;
    btnImport.disabled = !on || !!state.actionExport || !!state.actionImport;
    btnExportJson.setAttribute('aria-busy', state.actionExport === 'json' ? 'true' : 'false');
    btnExportCsv.setAttribute('aria-busy', state.actionExport === 'csv' ? 'true' : 'false');
    btnImport.setAttribute('aria-busy', state.actionImport ? 'true' : 'false');
    newChip.classList.toggle('is-busy', busy);
  }

  function updateDataset() {
    var ds = html.dataset;
    ds.language = state.lang;
    ds.pool = state.pool;
    ds.range = state.range;
    ds.star = state.star;
    ds.view = state.viewKey;
    ds.rows = String(state.lastShown || 0);
    ds.total = String(state.view ? state.view.total : 0);
    ds.save = String(state.view ? state.view.save_count : 0);
    ds.busy = state.busy ? '1' : '0';
    ds.revision = String(state.revision || 0);
    ds.lastMode = state.lastResult ? String(state.lastResult.mode) : '';
  }

  /* ------------------------------------------------------------------ render: all */
  function renderAll() {
    if (!state.view) return;
    renderTabs();
    syncRange();
    syncStar();
    renderHeader();
    renderStats();
    renderLanes();
    renderHalo();
    renderTable(state.view);
    renderChip();
    updateBusy();
    updateDataset();
  }

  function renderTabs() {
    var counts = (state.view && state.view.counts) || {};
    var tabs = poolTabs.querySelectorAll('.pool-tab');
    for (var i = 0; i < tabs.length; i++) {
      var pool = tabs[i].getAttribute('data-pool');
      var badge = tabs[i].querySelector('.count');
      if (badge) setText(badge, isInt(counts[pool]) ? counts[pool] : 0);
    }
    syncTabs();
  }

  function renderHeader() {
    var v = state.view;
    var up = v.updated ? String(v.updated).slice(0, 16) : '—';
    setText(updatedText, t('updatedAt', { t: up }));
    updatedText.title = t('updatedTitle');
  }

  function renderStats() {
    var v = state.view;
    var all = v.pool === 'all';
    setText($('statTotalValue'), v.total);
    setText($('statGoldValue'), v.gold);
    setText($('statPurpleValue'), v.purple);
    setText($('statAvgValue'), v.avg_text ? v.avg_text : '—');
    var pityEl = $('statPityValue');
    if (all) {
      setText(pityEl, t('splitPity'));
      pityEl.classList.add('textual');
    } else {
      setText(pityEl, (v.pity && isInt(v.pity[v.pool])) ? v.pity[v.pool] : 0);
      pityEl.classList.remove('textual');
    }
    setText($('statCharsValue'), v.chars);
  }

  function renderChip() {
    var cls = 'chip-soft';
    var text, title;
    var lr = state.lastResult;
    if (state.busy) {
      text = t('refreshing'); title = text; cls += ' is-idle is-busy';
    } else if (!lr) {
      text = t('chipIdle'); title = t('defaultHint'); cls += ' is-idle';
    } else if (lr.mode === 'error') {
      text = t('chipError'); title = t('chipError'); cls += ' is-error';
    } else if (lr.mode === 'none') {
      text = t('chipNone'); title = t('reportNone'); cls += ' is-new';
    } else if (lr.mode === 'first_sync') {
      text = t('chipFirstSync', { n: lr.count || 0 });
      title = t('reportFirstSync', { n: lr.count || 0 }); cls += ' is-new';
    } else {
      var k = lr.kinds || {};
      var parts = [t('chipPulls', { n: lr.count || 0 })];
      if (k.ten) parts.push(t('chipTen', { n: k.ten }));
      if (k.single) parts.push(t('chipSingle', { n: k.single }));
      if (k.unknown) parts.push(t('chipUnknown', { n: k.unknown }));
      text = parts.join(' · ');
      title = reportText(lr); cls += ' is-new';
    }
    newChip.className = cls;
    setText(newChipText, text);
    newChip.title = title || text;
  }

  function sepList() { return state.lang === 'en' ? ', ' : '、'; }

  function reportText(lr) {
    var k = lr.kinds || {};
    var groups = Array.isArray(lr.groups) ? lr.groups : [];
    var totalGroups = isInt(lr.group_total) ? lr.group_total : groups.length;
    var lines = [t('reportPulls', {
      n: lr.count || 0, g: totalGroups, s: k.single || 0, t: k.ten || 0, u: k.unknown || 0
    })];
    var shown = Math.min(2, groups.length);
    for (var i = 0; i < shown; i++) {
      var g = groups[i];
      var label = g.kind === 'single' ? t('kindSingle') : (g.kind === 'ten' ? t('kindTen') : t('kindUnknown'));
      var names = Array.isArray(g.names) ? g.names.join(sepList()) : '';
      lines.push(t('reportGroupLine', {
        label: label, names: names || '—', pool: poolLabel(g.banner), time: shortTime(g.time)
      }));
    }
    var rest = totalGroups - shown;
    if (rest > 0) lines.push(t('reportMore', { n: rest }));
    return lines.join('\n');
  }

  /* ------------------------------------------------------------------ render: 5★ ledger */
  function emptyText(v) {
    var info = v.empty || {};
    var key = hasKey(I18N.zh, info.key) ? info.key : (v.range === 'all' ? 'emptyAllHistory' : 'emptyAll180');
    return t(key, { pool: poolLabel(info.pool), d: v.days || info.days || 180 });
  }

  function emptyHint(v) { return v.range === 'all' ? t('emptyHintAll') : t('emptyHint180'); }

  function renderLanes() {
    var v = state.view;
    goldLanes.textContent = '';
    if (!Array.isArray(v.lanes) || !v.lanes.length) {
      var box = el('div', 'lane-empty-state');
      box.appendChild(el('span', 'empty-mark'));
      var copy = el('div', 'lane-empty-copy');
      copy.appendChild(el('div', 'lane-empty-main', emptyText(v)));
      copy.appendChild(el('div', 'lane-empty-hint', emptyHint(v)));
      box.appendChild(copy);
      goldLanes.appendChild(box);
      return;
    }
    var frag = document.createDocumentFragment();
    v.lanes.forEach(function (lane) {
      var baron = lane.bars || [];
      var row = el('div', 'gold-lane');
      row.setAttribute('data-lane', lane.banner);
      row.setAttribute('role', 'listitem');
      var poolBox = el('div', 'lane-pool');
      poolBox.appendChild(el('span', 'lane-name', poolLabel(lane.banner)));
      var countText = t('laneCount', { n: lane.count, g: lane.gold, p: lane.purple });
      var countEl = el('span', 'lane-count', countText);
      countEl.title = countText;
      poolBox.appendChild(countEl);

      var track = el('div', 'lane-track');
      track.setAttribute('role', 'group');
      track.setAttribute('aria-label', t('laneAria', { pool: poolLabel(lane.banner) }));
      var rail = el('div', 'lane-rail');
      rail.style.setProperty('--n', String(Math.max(1, baron.length)));
      if (baron.length) {
        baron.forEach(function (bar, idx) {
          var since = isInt(bar.since) ? bar.since : 0;
          var b = el('span', 'gold-bar' + (idx % 2 ? ' alt' : ''), String(since));
          b.tabIndex = 0;
          b.setAttribute('role', 'img');
          b.setAttribute('aria-label', t('barAria', { name: bar.name, time: shortTime(bar.time), n: since }));
          b.style.setProperty('--grow', String(Math.max(1, since)));
          b._bar = { name: String(bar.name || ''), time: String(bar.time || ''), since: since, pool: poolLabel(lane.banner) };
          rail.appendChild(b);
        });
        var rest = Number(lane.rest);
        if (rest > 0.01) {
          var gap = el('span', 'lane-rest');
          gap.setAttribute('aria-hidden', 'true');
          gap.style.setProperty('--grow', String(rest));
          rail.appendChild(gap);
        }
        var avg = el('span', 'lane-avg');
        avg.setAttribute('aria-hidden', 'true');
        avg.style.setProperty('--avg-pct', String(Number(lane.avg_pct) || 0));
        rail.appendChild(avg);
      } else {
        rail.appendChild(el('span', 'lane-empty-inline', t('laneNoGold')));
      }
      track.appendChild(rail);

      var metrics = el('div', 'lane-metrics');
      metrics.appendChild(el('span', 'lane-avg-text', lane.avg_text ? t('laneAvg', { v: lane.avg_text }) : t('laneAvgNone')));
      metrics.appendChild(el('span', 'lane-pity', t('lanePity', { n: lane.pity || 0 })));
      row.appendChild(poolBox);
      row.appendChild(track);
      row.appendChild(metrics);
      frag.appendChild(row);
    });
    goldLanes.appendChild(frag);
  }

  /* ------------------------------------------------------------------ render: high-rarity focus */
  function renderHalo() {
    var v = state.view;
    haloList.textContent = '';
    var high = Array.isArray(v.high) ? v.high : [];
    haloCard.classList.toggle('is-multi', v.pool === 'all' && high.length > 1);
    setText(haloCount, t('haloCount', { g: v.gold || 0, p: v.purple || 0 }));
    if (!high.length) {
      var box = el('div', 'halo-empty-state');
      box.appendChild(el('span', 'empty-mark'));
      box.appendChild(el('span', 'halo-empty-main', t('haloEmpty')));
      haloList.appendChild(box);
      return;
    }
    var frag = document.createDocumentFragment();
    high.forEach(function (group) {
      var g = el('div', 'halo-group');
      g.setAttribute('data-halo', group.banner);
      var head = el('div', 'halo-group-head');
      head.appendChild(el('span', 'halo-group-name', poolLabel(group.banner)));
      head.appendChild(el('span', 'halo-group-count', t('haloGroupCount', { g: group.gold || 0, p: group.purple || 0 })));
      g.appendChild(head);
      (group.items || []).forEach(function (item) {
        var color = colorClass(item.color);
        var row = el('div', 'halo-row');
        row.title = t('haloRowTitle', { name: item.name, pool: poolLabel(item.banner), time: shortTime(item.time), n: item.since });
        var av = el('span', 'halo-avatar ' + color);
        av.setAttribute('aria-hidden', 'true');
        paintAvatar(av, item.name, item.icon);
        var copy = el('div', 'halo-copy');
        var nm = el('div', 'halo-name ' + color);
        nm.appendChild(el('span', '', item.name));
        copy.appendChild(nm);
        copy.appendChild(el('div', 'halo-meta', poolLabel(item.banner) + ' · ' + shortTime(item.time)));
        var stars = el('span', 'halo-stars ' + color, starsFor(color));
        stars.setAttribute('aria-hidden', 'true');
        var sr = el('span', 'sr-only', color === 'purple' ? t('fourStarsAria') : t('fiveStarsAria'));
        row.appendChild(av); row.appendChild(copy); row.appendChild(stars); row.appendChild(sr);
        g.appendChild(row);
      });
      frag.appendChild(g);
    });
    haloList.appendChild(frag);
  }

  /* ------------------------------------------------------------------ render: detail table */
  function buildRow(r) {
    var color = colorClass(r.color);
    var tr = el('tr');
    var tdTime = el('td', 'time', r.time);
    tdTime.title = r.time;
    var tdName = el('td', 'td-name');
    var wrap = el('span', 'record-name ' + color);
    var av = el('span', 'mini-avatar');
    av.setAttribute('aria-hidden', 'true');
    paintAvatar(av, r.name, r.icon);
    wrap.appendChild(av);
    wrap.appendChild(el('span', 'record-label', r.name));
    wrap.title = r.name + (r.type ? ' · ' + r.type : '');
    tdName.appendChild(wrap);
    var tdPool = el('td', 'td-pool', poolLabel(r.banner));
    tdPool.title = poolLabel(r.banner);
    var tdRarity = el('td', 'td-rarity');
    var tag = el('span', 'rarity-tag ' + color);
    tag.appendChild(el('i', '', ''));
    tag.appendChild(el('span', '', rarityLabel(color)));
    tdRarity.appendChild(tag);
    var tdSince = el('td', 'td-since');
    var sv = el('span', 'since-value' + (color === 'gold' ? ' is-gold' : ''));
    sv.appendChild(el('span', 'since-label', color === 'gold' ? t('sincePullUnit') : t('sincePityUnit')));
    sv.appendChild(el('span', 'since-num', String(r.since)));
    sv.title = t('tipLine', { n: r.since });
    tdSince.appendChild(sv);
    tr.appendChild(tdTime); tr.appendChild(tdName); tr.appendChild(tdPool); tr.appendChild(tdRarity); tr.appendChild(tdSince);
    return tr;
  }

  function renderTable(v) {
    recordsBody.textContent = '';
    var star = state.star;
    var groups = [];
    var shown = 0;
    (v.groups || []).forEach(function (g) {
      var picked = [];
      (g.rows || []).forEach(function (r) {
        if (star === 'high' && r.rarity < 4) return;
        if (star === 'gold' && r.rarity !== 5) return;
        picked.push(r);
      });
      if (picked.length) { groups.push({ banner: g.banner, rows: picked }); shown += picked.length; }
    });
    var frag = document.createDocumentFragment();
    if (!shown) {
      var tr = el('tr', 'empty-row');
      var td = el('td');
      td.colSpan = 5;
      var box = el('div', 'records-empty');
      box.appendChild(el('span', 'empty-mark'));
      var main, sub;
      if (star !== 'all' && v.total > 0) { main = t('emptyStarFilter'); sub = t('emptyStarHint'); }
      else { main = emptyText(v); sub = emptyHint(v); }
      box.appendChild(el('div', 'empty-main', main));
      box.appendChild(el('div', 'empty-sub', sub));
      td.appendChild(box);
      tr.appendChild(td);
      frag.appendChild(tr);
    } else {
      groups.forEach(function (g) {
        if (v.grouped) {
          var headTr = el('tr', 'group-row');
          var th = el('th');
          th.colSpan = 5;
          th.scope = 'colgroup';
          var gGold = 0, gPurple = 0;
          g.rows.forEach(function (r) { if (r.color === 'gold') gGold++; else if (r.color === 'purple') gPurple++; });
          th.appendChild(el('span', 'group-mark', ''));
          th.appendChild(el('span', 'group-name', poolLabel(g.banner)));
          var meta = t('groupMeta', { n: g.rows.length, g: gGold, p: gPurple });
          th.appendChild(el('span', 'group-meta', '· ' + meta));
          th.title = poolLabel(g.banner) + ' · ' + meta;
          headTr.appendChild(th);
          frag.appendChild(headTr);
        }
        g.rows.forEach(function (r) { frag.appendChild(buildRow(r)); });
      });
    }
    recordsBody.appendChild(frag);
    state.lastShown = shown;

    setText(recordsCaption, v.grouped ? t('orderGrouped') : t('orderTime'));
    setText(footCounts, t('footCounts', { save: v.save_count, shown: shown }));
    recordsScroll.scrollTop = 0;
  }

  /* ------------------------------------------------------------------ bar tooltip */
  function barFromEvent(ev) {
    var target = ev.target;
    if (!target || !target.closest) return null;
    var bar = target.closest('.gold-bar');
    return bar && goldLanes.contains(bar) ? bar : null;
  }

  function showTip(bar) {
    var data = bar._bar;
    if (!data) return;
    state.tipTarget = bar;
    setText(tipName, data.name);
    setText(tipMeta, data.pool + ' · ' + shortTime(data.time));
    setText(tipLine, t('tipLine', { n: data.since }));
    barTip.hidden = false;
    var rect = bar.getBoundingClientRect();
    var tipRect = barTip.getBoundingClientRect();
    var vw = window.innerWidth || 1440;
    var left = rect.left + rect.width / 2 - tipRect.width / 2;
    left = Math.max(8, Math.min(vw - tipRect.width - 8, left));
    var top = rect.top - tipRect.height - 9;
    if (top < 8) top = rect.bottom + 9;
    barTip.style.left = left + 'px';
    barTip.style.top = top + 'px';
  }

  function hideTip() {
    state.tipTarget = null;
    barTip.hidden = true;
  }

  /* ------------------------------------------------------------------ events */
  poolTabs.addEventListener('click', function (ev) {
    var btn = ev.target.closest ? ev.target.closest('.pool-tab') : null;
    if (btn) selectPool(btn.getAttribute('data-pool'));
  });

  poolTabs.addEventListener('keydown', function (ev) {
    var key = ev.key;
    if (key !== 'ArrowLeft' && key !== 'ArrowRight' && key !== 'Home' && key !== 'End') return;
    var tabs = Array.prototype.slice.call(poolTabs.querySelectorAll('.pool-tab'));
    var current = tabs.indexOf(document.activeElement);
    if (current < 0) return;
    var next = current;
    if (key === 'ArrowLeft') next = (current - 1 + tabs.length) % tabs.length;
    else if (key === 'ArrowRight') next = (current + 1) % tabs.length;
    else if (key === 'Home') next = 0;
    else next = tabs.length - 1;
    ev.preventDefault();
    var target = tabs[next];
    target.focus();
    selectPool(target.getAttribute('data-pool'));
  });

  rangeGroup.addEventListener('click', function (ev) {
    var btn = ev.target.closest ? ev.target.closest('.seg-btn[data-range]') : null;
    if (btn) selectRange(btn.getAttribute('data-range'));
  });

  rangeGroup.addEventListener('keydown', function (ev) {
    if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
    var idx = RANGES.indexOf(state.range);
    if (idx < 0) return;
    ev.preventDefault();
    var next = RANGES[(idx + (ev.key === 'ArrowRight' ? 1 : RANGES.length - 1)) % RANGES.length];
    var target = rangeGroup.querySelector('.seg-btn[data-range="' + next + '"]');
    if (target) target.focus();
    selectRange(next);
  });

  quickFilter.addEventListener('click', function (ev) {
    var btn = ev.target.closest ? ev.target.closest('[data-star]') : null;
    if (btn) selectStar(btn.getAttribute('data-star'));
  });

  btnRefresh.addEventListener('click', doRefresh);
  $('btnExportJson').addEventListener('click', function () { doExport('json'); });
  $('btnExportCsv').addEventListener('click', function () { doExport('csv'); });
  btnImport.addEventListener('click', doImport);

  goldLanes.addEventListener('mouseover', function (ev) {
    var bar = barFromEvent(ev);
    if (bar && bar !== state.tipTarget) showTip(bar);
  });
  goldLanes.addEventListener('mouseout', function (ev) {
    var bar = barFromEvent(ev);
    if (!bar) return;
    var to = ev.relatedTarget;
    if (to && bar.contains(to)) return;
    hideTip();
  });
  goldLanes.addEventListener('focusin', function (ev) {
    var bar = barFromEvent(ev);
    if (bar) showTip(bar);
  });
  goldLanes.addEventListener('focusout', function (ev) {
    var bar = barFromEvent(ev);
    if (bar) hideTip();
  });
  goldLanes.addEventListener('scroll', hideTip, true);
  recordsScroll.addEventListener('scroll', hideTip, true);
  window.addEventListener('scroll', hideTip, true);
  window.addEventListener('resize', hideTip);
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') hideTip(); });

  applyLanguage('zh');
  updateBusy();
  updateDataset();
  boot();
})();
