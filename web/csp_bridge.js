/* CSP local UI bridge façade. Keeps the raw QWebChannel object and channel alive in
 * this closure, strips the inherited QObject deleteLater slot, and exposes only the
 * whitelisted methods used by the logs page (as Promises). No eval / dynamic member access. */
(function () {
  'use strict';

  // Strong references: Qt's injected transport wrapper must not be garbage-collected
  // while the Python QWebChannel is still delivering signals.
  const ACTIVE_CHANNELS = [];

  function invoke(raw, name, args, timeoutMs) {
    return new Promise(function (resolve) {
      let done = false;
      let timer = null;
      function finish(value) {
        if (done) return;
        done = true;
        if (timer !== null) clearTimeout(timer);
        resolve(value);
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

  function sanitize(raw) {
    const report = { deleteLaterBefore: typeof raw.deleteLater, deleteLaterRemoved: false, facadeFrozen: false };
    try { delete raw.deleteLater; } catch (err) { /* handled below */ }
    try { delete raw['deleteLater()']; } catch (err) { /* handled below */ }
    if (typeof raw.deleteLater === 'function') {
      try { Object.defineProperty(raw, 'deleteLater', { value: undefined, writable: false, configurable: false }); } catch (err) { /* report below */ }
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
          const raw = channel.objects && channel.objects.csp;
          if (!raw) { settled = true; reject(new Error('bridge_object_missing')); return; }
          ACTIVE_CHANNELS.push({ channel: channel, raw: raw, transport: qt.webChannelTransport });
          const report = sanitize(raw);
          if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);
          if (handlers && typeof handlers === 'object') {
            if (typeof handlers.onLogBatch === 'function' && raw.log_batch && raw.log_batch.connect) raw.log_batch.connect(handlers.onLogBatch);
            if (typeof handlers.onNotice === 'function' && raw.notice && raw.notice.connect) raw.notice.connect(handlers.onNotice);
          }
          const facade = Object.freeze({
            getSnapshot: function () { return invoke(raw, 'get_snapshot', [], 5000); },
            getAppearance: function () { return invoke(raw, 'get_appearance', [], 6000); },
            getLogs: function (afterSeq, limit) { return invoke(raw, 'get_logs', [afterSeq, limit], 8000); },
            clearLogs: function () { return invoke(raw, 'clear_logs', [], 5000); },
            exportLogs: function () { return invoke(raw, 'export_logs', [], 0); },
            openLogDir: function () { return invoke(raw, 'open_log_dir', [], 10000); },
            onLogBatch: function (fn) { if (typeof fn === 'function' && raw.log_batch && raw.log_batch.connect) { raw.log_batch.connect(fn); return true; } return false; },
            onNotice: function (fn) { if (typeof fn === 'function' && raw.notice && raw.notice.connect) { raw.notice.connect(fn); return true; } return false; },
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

  Object.defineProperty(window, 'CspBridge', { value: Object.freeze({ connect: connect }), writable: false, configurable: false, enumerable: false });
})();
