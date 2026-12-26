/* CSP · shared appearance controller (白天 / 黑夜).
 *
 * Loaded synchronously in <head> so data-theme is set before the first paint:
 * the host passes the persisted choice as ?theme=dark|light on the csp:// URL.
 * Without a hint the page boots dark (Moonlit Salon), preserving the old look.
 *
 * Persistence uses the page-private QWebChannel object "cspTheme"
 * (gui/web_theme.py, ThemeBridge).  It rides on the page bridge's single
 * QWebChannel; the façade calls CspTheme.bind(channel.objects.cspTheme):
 *     get_theme()        -> {ok, theme, themes}
 *     set_theme(theme)   -> {ok, theme} | {ok:false, error:{code}}
 *     signal themeChanged(theme)   broadcast when any open page switches
 * Only the two whitelisted themes ever reach the DOM. No eval / inline style /
 * innerHTML; every node is built with createElement(NS).
 */
(function () {
  'use strict';

  var root = document.documentElement;
  var THEMES = ['dark', 'light'];
  var THEME_OBJECT = 'cspTheme';

  function normalize(value) {
    return value === 'light' ? 'light' : 'dark';
  }

  function fromQuery() {
    try {
      var m = /[?&]theme=(dark|light)(?:&|$)/.exec(window.location.search || '');
      return m ? m[1] : null;
    } catch (err) { return null; }
  }

  function initialTheme() {
    var q = fromQuery();
    if (q) return q;
    var attr = root.getAttribute('data-theme');
    if (attr === 'dark' || attr === 'light') return attr;
    return 'dark';
  }

  var state = {
    theme: initialTheme(),
    confirmed: null,       // last value acknowledged by config; null = session only
    raw: null,             // QWebChannel proxy for cspTheme
    connected: false,
    pending: 0,
    buttons: {},
    control: null,
    statusNode: null
  };

  function paint(next) {
    next = normalize(next);
    state.theme = next;
    root.setAttribute('data-theme', next);
    root.setAttribute('data-csp-theme', next);
    Object.keys(state.buttons).forEach(function (key) {
      var on = key === next;
      state.buttons[key].setAttribute('aria-pressed', on ? 'true' : 'false');
      state.buttons[key].setAttribute('tabindex', on ? '0' : '-1');
    });
    try {
      document.dispatchEvent(new CustomEvent('csp:themechange', { detail: { theme: next } }));
    } catch (err) { /* CustomEvent unavailable in very old engines */ }
  }

  /* Apply before first paint. */
  root.setAttribute('data-theme', state.theme);
  root.setAttribute('data-csp-theme', state.theme);

  function icon(kind) {
    var NS = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'csp-theme-icon');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    function add(tag, attrs) {
      var el = document.createElementNS(NS, tag);
      Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
      svg.appendChild(el);
      return el;
    }
    if (kind === 'light') {
      add('circle', { cx: '12', cy: '12', r: '3.7' });
      var rays = [[12, 2.6, 12, 5], [12, 19, 12, 21.4], [2.6, 12, 5, 12], [19, 12, 21.4, 12],
                  [5.35, 5.35, 7.05, 7.05], [16.95, 16.95, 18.65, 18.65], [5.35, 18.65, 7.05, 16.95], [16.95, 7.05, 18.65, 5.35]];
      rays.forEach(function (r) { add('path', { d: 'M' + r[0] + ' ' + r[1] + 'L' + r[2] + ' ' + r[3] }); });
    } else {
      add('path', { d: 'M20.2 14.2A8.4 8.4 0 0 1 9.8 3.8a8.4 8.4 0 1 0 10.4 10.4Z' });
      add('path', { d: 'M17.2 4.2l.55 1.55L19.3 6.3l-1.55.55-.55 1.55-.55-1.55L15.1 6.3l1.55-.55Z' });
    }
    return svg;
  }

  function themeIsEnglish() {
    var lang = String((document.documentElement && document.documentElement.lang) || '').toLowerCase();
    return lang.indexOf('en') === 0;
  }

  function applyThemeLanguage() {
    if (!state.control) return;
    var en = themeIsEnglish();
    state.control.setAttribute('aria-label', en ? 'Interface appearance · Light or dark' : '界面外观 · 白天或黑夜');
    THEMES.forEach(function (key) {
      var btn = state.buttons[key];
      if (!btn) return;
      btn.title = key === 'light'
        ? (en ? 'Light mode · Daylight Salon' : '白天模式 · 银厅晨光')
        : (en ? 'Dark mode · Moonlit Salon' : '黑夜模式 · 月夜银厅');
      var label = btn.querySelector('.csp-theme-label');
      if (label) label.textContent = key === 'light' ? (en ? 'Light' : '白天') : (en ? 'Dark' : '黑夜');
    });
  }

  function buildControl() {
    if (state.control) return state.control;
    var wrap = document.createElement('div');
    wrap.className = 'csp-theme-switch';
    wrap.id = 'cspThemeSwitch';
    wrap.setAttribute('role', 'group');
    wrap.setAttribute('aria-label', '界面外观 · 白天或黑夜');
    wrap.setAttribute('data-csp-theme-switch', '1');

    THEMES.forEach(function (key) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'csp-theme-btn';
      btn.setAttribute('data-theme-choice', key);
      btn.setAttribute('aria-pressed', key === state.theme ? 'true' : 'false');
      btn.setAttribute('tabindex', key === state.theme ? '0' : '-1');
      btn.title = key === 'light' ? '白天模式 · 银厅晨光' : '黑夜模式 · 月夜银厅';
      btn.appendChild(icon(key));
      var label = document.createElement('span');
      label.className = 'csp-theme-label';
      label.textContent = key === 'light' ? '白天' : '黑夜';
      btn.appendChild(label);
      btn.addEventListener('click', function () { choose(key); });
      wrap.appendChild(btn);
      state.buttons[key] = btn;
    });

    wrap.addEventListener('keydown', function (ev) {
      var key = ev.key;
      if (key !== 'ArrowLeft' && key !== 'ArrowRight' && key !== 'Home' && key !== 'End') return;
      ev.preventDefault();
      var order = ['light', 'dark'];
      var idx = order.indexOf(state.theme);
      if (key === 'ArrowLeft' || key === 'ArrowRight') idx = (idx + 1) % order.length;
      if (key === 'Home') idx = 0;
      if (key === 'End') idx = 1;
      choose(order[idx]);
      if (state.buttons[order[idx]]) state.buttons[order[idx]].focus();
    });
    state.control = wrap;
    return wrap;
  }

  function mount() {
    var control = buildControl();
    var host = null;
    var before = false;
    var mast = document.querySelector('.masthead-side');
    var gacha = document.querySelector('.gacha-actions');
    var indep = document.querySelector('.head-status');
    var logs = document.querySelector('.head-actions');
    var side = document.querySelector('.page-head .head-side');
    if (mast) { host = mast; before = true; }
    else if (gacha) { host = gacha; before = true; }
    else if (indep) { host = indep; }
    else if (logs) { host = logs; before = true; }
    else if (side) {
      host = side;
      before = !side.querySelector('.head-keys');   // Daily appends (grid areas order it); Settings prepends.
    }
    if (host) {
      if (before && host.firstChild) host.insertBefore(control, host.firstChild);
      else host.appendChild(control);
    } else {
      control.classList.add('csp-theme-floating');
      document.body.appendChild(control);
    }
  }

  /* ------------------------------------------------------------ transport */
  /* The page's own bridge façade owns the single QWebChannel of this document
     and calls CspTheme.bind(channel.objects.cspTheme) from inside that same
     channel callback.  Creating a second QWebChannel on Qt's shared transport
     would make both instances see each other's responses, so we never do. */
  function bind(raw) {
    if (state.connected) return;
    if (!raw) {
      root.setAttribute('data-csp-theme-persist', 'session');
      return;
    }
    try { delete raw.deleteLater; } catch (e0) { /* ignored */ }
    try {
      if (typeof raw.deleteLater === 'function') Object.defineProperty(raw, 'deleteLater', { value: undefined, configurable: false });
    } catch (e1) { /* ignored */ }
    state.raw = raw;
    state.connected = true;
    root.setAttribute('data-csp-theme-persist', 'connecting');
    try {
      if (raw.themeChanged && typeof raw.themeChanged.connect === 'function') {
        raw.themeChanged.connect(function (theme) { onExternal(theme); });
      }
    } catch (e2) { /* notification is optional; explicit calls still work */ }
    try {
      raw.get_theme(function (res) {
        if (res && res.ok && (res.theme === 'dark' || res.theme === 'light')) {
          state.confirmed = res.theme;
          root.setAttribute('data-csp-theme-persist', 'config');
          if (state.pending === 0 && res.theme !== state.theme) paint(res.theme);
        } else if (state.pending === 0) {
          root.setAttribute('data-csp-theme-persist', 'session');
        }
      });
    } catch (err) {
      root.setAttribute('data-csp-theme-persist', 'session');
    }
  }

  function onExternal(theme) {
    if (theme !== 'dark' && theme !== 'light') return;
    state.confirmed = theme;
    root.setAttribute('data-csp-theme-persist', 'config');
    if (state.theme !== theme) paint(theme);
  }

  function choose(next) {
    next = normalize(next);
    if (next === state.theme) return;
    var previous = state.theme;
    paint(next);                            // immediate, before the round-trip
    if (!state.raw) {
      root.setAttribute('data-csp-theme-persist', 'session');
      return;
    }
    var seq = ++state.pending;
    try {
      state.raw.set_theme(next, function (res) {
        state.pending = Math.max(0, state.pending - 1);
        if (seq !== state.pending && state.pending !== 0) return;   // a newer request is in flight
        if (res && res.ok && (res.theme === 'dark' || res.theme === 'light')) {
          state.confirmed = res.theme;
          root.setAttribute('data-csp-theme-persist', 'config');
          if (res.theme !== state.theme) paint(res.theme);
        } else {
          // Persistence failed (or invalid): never leave the UI claiming an unsaved truth silently.
          var fallback = state.confirmed || previous;
          root.setAttribute('data-csp-theme-persist', 'error');
          if (state.theme !== fallback) paint(fallback);
          try {
            document.dispatchEvent(new CustomEvent('csp:themeerror', { detail: { requested: next, restored: fallback } }));
          } catch (e2) { /* ignore */ }
        }
      });
    } catch (err) {
      state.pending = Math.max(0, state.pending - 1);
      root.setAttribute('data-csp-theme-persist', 'error');
      if (state.theme !== previous) paint(previous);
    }
  }

  function ready() {
    if (document.getElementById('cspThemeSwitch')) return;
    if (!document.body) return;
    mount();
    paint(state.theme);                     // sync pressed / tabindex states
    applyThemeLanguage();
    if (!state.connected) root.setAttribute('data-csp-theme-persist', 'session');
  }

  try {
    new MutationObserver(applyThemeLanguage).observe(root, { attributes: true, attributeFilter: ['lang'] });
  } catch (eObs) { /* static/old engine: labels stay in the boot language */ }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', ready, { once: true });
  } else {
    ready();
  }

  /* Small public surface for tests and for the future background-layer feature. */
  Object.defineProperty(window, 'CspTheme', {
    value: Object.freeze({
      get: function () { return state.theme; },
      apply: function (theme) { paint(normalize(theme)); },
      isPersisted: function () { return state.confirmed !== null; },
      bind: function (raw) { bind(raw || null); }
    }),
    writable: false, configurable: false, enumerable: false
  });
})();
