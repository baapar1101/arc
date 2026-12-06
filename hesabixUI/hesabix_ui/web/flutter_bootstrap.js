{{flutter_js}}
{{flutter_build_config}}

(function () {
  var startup = window.__hesabixEngineStartup = {
    phase: 'bootstrap', history: [], error: null
  };

  function phase(name) {
    startup.phase = name;
    startup.history.push({ phase: name, elapsedMs: Math.round(performance.now()) });
    var ui = window.__hesabixLoaderUI;
    if (ui && typeof ui.setLoadingPhase === 'function') ui.setLoadingPhase(2);
  }

  function failed(error) {
    if (startup.error) return;
    startup.error = { phase: startup.phase, name: String(error && error.name || 'Error'),
      message: String(error && error.message || error).slice(0, 300) };
    console.error('[Hesabix] Flutter bootstrap failed at ' + startup.phase, error);
    var status = document.getElementById('loading-status');
    if (status) status.textContent = 'راه‌اندازی برنامه ناموفق بود. صفحه را دوباره بارگذاری کنید.';
  }

  function hesabixFlutterConfig() {
    var cfg = window._flutterConfig || {};
    return {
      canvasKitBaseUrl: cfg.canvasKitBaseUrl || 'canvaskit/',
      renderer: cfg.renderer || 'canvaskit',
      useLocalCanvasKit: cfg.useLocalCanvasKit !== false,
      fontFallbackBaseUrl: cfg.fontFallbackBaseUrl ||
        new URL('fonts/gstatic/s/', document.baseURI).href
    };
  }

  async function hesabixStartFlutter() {
    var config = hesabixFlutterConfig();
    // The Flutter loader owns downloads. Fetching the same bundles first
    // duplicates network and memory work when staging uses Cache-Control: no-store.
    phase('loading-entrypoint');
    await _flutter.loader.load({
      config: config,
      onEntrypointLoaded: async function (engineInitializer) {
        try {
          phase('initializing-engine');
          var runner = await engineInitializer.initializeEngine(config);
          phase('running-app');
          await runner.runApp();
          phase('run-app-resolved');
        } catch (error) {
          failed(error);
          throw error;
        }
      }
    });
  }

  // No service worker registration, no remote fallback, no synthetic ready signal.
  hesabixStartFlutter().catch(failed);
})();
