/* CSP daily page bridge façade.
 * Keeps the raw QWebChannel object (named "cspDaily") and channel alive in this
 * closure, removes the inherited QObject deleteLater slot from the façade and
 * exposes only the whitelisted daily methods as Promises. It never touches
 * config, files, URLs or dynamic member names supplied by data. */
(function () {
  'use strict';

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
        if (typeof raw[name] !== 'function') {
          finish({ ok: false, error: { code: 'method_unavailable' } });
          return;
        }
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
          const raw = channel.objects && channel.objects.cspDaily;
          if (!raw) { settled = true; reject(new Error('bridge_object_missing')); return; }
          ACTIVE_CHANNELS.push({ channel: channel, raw: raw, transport: qt.webChannelTransport });
          const report = sanitize(raw);
          if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);
          if (handlers && typeof handlers === 'object') {
            if (typeof handlers.onRunState === 'function' && raw.run_state && raw.run_state.connect) raw.run_state.connect(handlers.onRunState);
            if (typeof handlers.onLogBatch === 'function' && raw.log_batch && raw.log_batch.connect) raw.log_batch.connect(handlers.onLogBatch);
          }
          const facade = Object.freeze({
            getSnapshot: function () { return invoke(raw, 'get_snapshot', [], 8000); },
            getAppearance: function () { return invoke(raw, 'get_appearance', [], 6000); },
            savePlan: function (plan) { return invoke(raw, 'save_plan', [plan], 10000); },
            selectAll: function (on) { return invoke(raw, 'select_all', [on], 10000); },
            startRun: function (mode) { return invoke(raw, 'start_run', [mode], 15000); },
            requestStop: function () { return invoke(raw, 'request_stop', [], 8000); },
            clearStatus: function () { return invoke(raw, 'clear_status', [], 8000); },
            getLogs: function (afterSeq, limit) { return invoke(raw, 'get_logs', [afterSeq, limit], 8000); },
            // low-level registrations kept for diagnostics/tests if connect() was called without handlers
            onRunState: function (fn) { if (typeof fn === 'function' && raw.run_state && raw.run_state.connect) { raw.run_state.connect(fn); return true; } return false; },
            onLogBatch: function (fn) { if (typeof fn === 'function' && raw.log_batch && raw.log_batch.connect) { raw.log_batch.connect(fn); return true; } return false; },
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

  Object.defineProperty(window, 'CspDailyBridge', { value: Object.freeze({ connect: connect }), writable: false, configurable: false, enumerable: false });
})();
