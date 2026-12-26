/* CSP · Overview page bridge façade (strict CSP: external script, no eval).
 * Keeps the raw QWebChannel object and channel alive in this closure, strips the
 * inherited QObject deleteLater slot, and exposes only the whitelisted methods
 * of cspOverview as Promises. Signals are forwarded only to the two callbacks
 * given to connect(). */
(function () {
  'use strict';

  var ACTIVE_CHANNELS = [];

  function invoke(raw, name, args, timeoutMs) {
    return new Promise(function (resolve) {
      var done = false;
      var timer = null;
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
        if (!raw || typeof raw[name] !== 'function') {
          finish({ ok: false, error: { code: 'transport_error' } });
          return;
        }
        raw[name].apply(raw, args.concat([finish]));
      } catch (err) {
        finish({ ok: false, error: { code: 'transport_error' } });
      }
    });
  }

  function sanitize(raw) {
    var report = { deleteLaterBefore: typeof raw.deleteLater, deleteLaterRemoved: false };
    try { delete raw.deleteLater; } catch (err) { /* report below */ }
    try { delete raw['deleteLater()']; } catch (err) { /* report below */ }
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
      var settled = false;
      try {
        new QWebChannel(qt.webChannelTransport, function (channel) {
          if (settled) return;
          var raw = channel.objects && channel.objects.cspOverview;
          if (!raw) { settled = true; reject(new Error('bridge_object_missing')); return; }
          settled = true;
          ACTIVE_CHANNELS.push({ channel: channel, raw: raw, transport: qt.webChannelTransport });
          sanitize(raw);
          if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);
          if (handlers && typeof handlers === 'object') {
            if (typeof handlers.onState === 'function' && raw.state && typeof raw.state.connect === 'function') raw.state.connect(handlers.onState);
            if (typeof handlers.onPreviewFrame === 'function' && raw.preview_frame && typeof raw.preview_frame.connect === 'function') raw.preview_frame.connect(handlers.onPreviewFrame);
          }
          var facade = Object.freeze({
            getSnapshot: function () { return invoke(raw, 'get_snapshot', [], 8000); },
            getAppearance: function () { return invoke(raw, 'get_appearance', [], 6000); },
            launchGame: function () { return invoke(raw, 'launch_game', [], 12000); },
            runSelfCheck: function () { return invoke(raw, 'run_self_check', [], 12000); },
            runDaily: function () { return invoke(raw, 'run_daily', [], 12000); },
            dryRun: function () { return invoke(raw, 'dry_run', [], 12000); },
            stopCurrent: function () { return invoke(raw, 'stop_current', [], 6000); },
            setPreviewActive: function (active) { return invoke(raw, 'set_preview_active', [active === true], 6000); }
          });
          try {
            if (window.CspBackdrop && typeof window.CspBackdrop.bind === 'function') {
              window.CspBackdrop.bind(raw, invoke);
            }
          } catch (err) { /* optional appearance layer must not break page boot */ }
          resolve(facade);
        });
      } catch (err) {
        if (!settled) { settled = true; reject(new Error('channel_error')); }
      }
    });
  }

  Object.defineProperty(window, 'CspOverviewBridge', {
    value: Object.freeze({ connect: connect }),
    writable: false,
    configurable: false,
    enumerable: false
  });
})();
