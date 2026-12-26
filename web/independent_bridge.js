/* CSP · Independent Tasks page — page-private QWebChannel façade.
 *
 * Keeps the raw Qt object and channel alive inside this closure, strips the
 * inherited QObject deleteLater helper from the raw proxy, and exposes only the
 * six whitelisted methods as Promises. No eval, no dynamic member access, no
 * direct DOM work. This file only depends on the local qwebchannel.js and the
 * embedder-provided `qt.webChannelTransport`.
 */
(function () {
  'use strict';

  // Strong references so Qt's injected transport wrapper is not collected
  // while the Python QWebChannel is still delivering signals.
  const ACTIVE_CHANNELS = [];
  const OBJECT_NAME = 'cspIndependent';

  function failure(code) {
    return { ok: false, error: { code: code, message: '' } };
  }

  function invoke(raw, name, args, timeoutMs) {
    return new Promise(function (resolve) {
      let done = false;
      let timer = null;
      function finish(value) {
        if (done) return;
        done = true;
        if (timer !== null) clearTimeout(timer);
        resolve(value && typeof value === 'object' ? value : failure('transport_error'));
      }
      if (timeoutMs > 0) {
        timer = setTimeout(function () { finish(failure('timeout')); }, timeoutMs);
      }
      try {
        raw[name].apply(raw, args.concat([finish]));
      } catch (err) {
        finish(failure('transport_error'));
      }
    });
  }

  function sanitize(raw) {
    const report = { deleteLaterBefore: typeof raw.deleteLater, deleteLaterRemoved: false, facadeFrozen: false };
    try { delete raw.deleteLater; } catch (err) { /* handled below */ }
    try { delete raw['deleteLater()']; } catch (err) { /* handled below */ }
    if (typeof raw.deleteLater === 'function') {
      try { Object.defineProperty(raw, 'deleteLater', { value: undefined, writable: false, configurable: false }); } catch (err) { /* reported below */ }
    }
    report.deleteLaterRemoved = typeof raw.deleteLater === 'undefined';
    return report;
  }

  function connect(handlers) {
    return new Promise(function (resolve, reject) {
      if (typeof qt === 'undefined' || !qt.webChannelTransport) {
        reject(new Error('transport_unavailable'));
        return;
      }
      if (typeof QWebChannel === 'undefined') {
        reject(new Error('qwebchannel_unavailable'));
        return;
      }
      let settled = false;
      try {
        new QWebChannel(qt.webChannelTransport, function (channel) {
          if (settled) return;
          const raw = channel.objects && channel.objects[OBJECT_NAME];
          if (!raw) { settled = true; reject(new Error('bridge_object_missing')); return; }
          ACTIVE_CHANNELS.push({ channel: channel, raw: raw, transport: qt.webChannelTransport });
          const report = sanitize(raw);
          if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);
          if (handlers && typeof handlers === 'object' && typeof handlers.onState === 'function'
              && raw.state_changed && typeof raw.state_changed.connect === 'function') {
            raw.state_changed.connect(handlers.onState);
          }
          const facade = Object.freeze({
            getSnapshot: function () { return invoke(raw, 'get_snapshot', [], 6000); },
            getAppearance: function () { return invoke(raw, 'get_appearance', [], 6000); },
            setRoute: function (routeId, selected) { return invoke(raw, 'set_route', [routeId, selected], 6000); },
            requestAction: function (actionId, payload, token) {
              return invoke(raw, 'request_action', [actionId, payload || {}, token || ''], 10000);
            },
            stopAction: function () { return invoke(raw, 'stop_action', [], 6000); },
            cancelConfirm: function (token) { return invoke(raw, 'cancel_confirm', [token], 4000); },
            onState: function (fn) {
              if (typeof fn === 'function' && raw.state_changed && typeof raw.state_changed.connect === 'function') {
                raw.state_changed.connect(fn);
                return true;
              }
              return false;
            },
            report: report
          });
          report.facadeFrozen = Object.isFrozen(facade);
          Object.freeze(report);
          settled = true;
          try {
            if (window.CspBackdrop && typeof window.CspBackdrop.bind === 'function') {
              window.CspBackdrop.bind(raw, invoke);
            }
          } catch (err) { /* optional appearance layer must not break page boot */ }
          resolve(facade);
        });
      } catch (err) {
        if (!settled) { settled = true; reject(new Error('channel_failed')); }
      }
    });
  }

  Object.defineProperty(window, 'CspIndependent', {
    value: Object.freeze({ connect: connect }), writable: false, configurable: false, enumerable: false
  });
})();
