/* CSP settings page bridge fa\u00e7ade.  The raw QWebChannel object stays private in this
 * closure; the inherited QObject deleteLater slot is stripped and only the five
 * whitelisted settings methods are exposed, each returning a Promise resolved
 * with a small structured DTO.  No eval, no dynamic method access. */
(function () {
  'use strict';

  // Qt's injected transport must stay strongly referenced while the page lives.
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
    const report = {
      deleteLaterBefore: typeof raw.deleteLater,
      deleteLaterRemoved: false,
      facadeFrozen: false
    };
    try { delete raw.deleteLater; } catch (err) { /* handled below */ }
    try { delete raw['deleteLater()']; } catch (err) { /* handled below */ }
    if (typeof raw.deleteLater === 'function') {
      try {
        Object.defineProperty(raw, 'deleteLater', {
          value: undefined, writable: false, configurable: false
        });
      } catch (err) { /* reported below */ }
    }
    report.deleteLaterRemoved = typeof raw.deleteLater === 'undefined';
    return report;
  }

  function connect() {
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
          const raw = channel.objects && channel.objects.cspSettings;
          if (!raw) {
            settled = true;
            reject(new Error('bridge_object_missing'));
            return;
          }
          ACTIVE_CHANNELS.push({ channel: channel, raw: raw, transport: qt.webChannelTransport });
          const report = sanitize(raw);
          if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);
          const facade = Object.freeze({
            getSnapshot: function () { return invoke(raw, 'get_snapshot', [], 8000); },
            getAppearance: function () { return invoke(raw, 'get_appearance', [], 6000); },
            getAppearanceSettings: function () { return invoke(raw, 'get_appearance_settings', [], 8000); },
            previewAppearance: function (draft) { return invoke(raw, 'preview_appearance', [draft], 12000); },
            saveAppearance: function (draft) { return invoke(raw, 'save_appearance', [draft], 20000); },
            chooseBackground: function (initialPath) { return invoke(raw, 'choose_background', [initialPath], 0); },
            saveSettings: function (patch, confirmCleanup) {
              return invoke(raw, 'save_settings', [patch, confirmCleanup], 30000);
            },
            chooseLauncher: function (initialPath) {
              return invoke(raw, 'choose_launcher', [initialPath], 0);
            },
            openDirectory: function (kind) {
              return invoke(raw, 'open_directory', [kind], 12000);
            },
            launchGame: function () {
              return invoke(raw, 'launch_game', [], 12000);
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
        if (!settled) {
          settled = true;
          reject(new Error('channel_failed'));
        }
      }
    });
  }

  Object.defineProperty(window, 'CspSettingsBridge', {
    value: Object.freeze({ connect: connect }),
    writable: false,
    configurable: false,
    enumerable: false
  });
})();
