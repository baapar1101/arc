/**
 * Web barcode/QR scanner overlay.
 *
 * Rendered on document.body so Flutter CanvasKit platform views cannot hide
 * the camera preview on iOS Safari (Flutter 3.41.0/3.41.1 HtmlElementView bug).
 * Decoding uses BarcodeDetector when it actually works, otherwise the vendored
 * ZXing library so Safari/iOS can still scan.
 */
(function () {
  var active = null;

  function t(options, key, fallback) {
    var labels = (options && options.labels) || {};
    var value = labels[key];
    return typeof value === 'string' && value ? value : fallback;
  }

  function isAppleMobile() {
    var ua = navigator.userAgent || '';
    if (/iP(hone|ad|od)/.test(ua)) return true;
    return navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;
  }

  function stopStream(stream) {
    if (!stream) return;
    try {
      stream.getTracks().forEach(function (track) {
        try {
          track.stop();
        } catch (_) {}
      });
    } catch (_) {}
  }

  function prepareVideo(video) {
    video.setAttribute('playsinline', 'true');
    video.setAttribute('webkit-playsinline', 'true');
    video.setAttribute('muted', 'true');
    video.setAttribute('autoplay', 'true');
    video.playsInline = true;
    video.muted = true;
    video.autoplay = true;
    video.controls = false;
    video.disablePictureInPicture = true;
  }

  function createNativeDetector() {
    if (typeof BarcodeDetector !== 'function') return null;
    // iOS Safari may expose a broken/flagged detector; prefer ZXing there.
    if (isAppleMobile()) return null;
    try {
      return new BarcodeDetector({
        formats: [
          'aztec',
          'code_128',
          'code_39',
          'code_93',
          'codabar',
          'data_matrix',
          'ean_13',
          'ean_8',
          'itf',
          'pdf417',
          'qr_code',
          'upc_a',
          'upc_e',
        ],
      });
    } catch (_) {
      return null;
    }
  }

  function createZxingDecoder() {
    var Z = window.ZXing;
    if (!Z || !Z.MultiFormatReader || !Z.BinaryBitmap || !Z.HybridBinarizer) {
      return null;
    }
    var reader = new Z.MultiFormatReader();
    var canvas = document.createElement('canvas');
    var ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) return null;
    return function (video) {
      var w = video.videoWidth;
      var h = video.videoHeight;
      if (!w || !h) return null;
      canvas.width = w;
      canvas.height = h;
      ctx.drawImage(video, 0, 0, w, h);
      try {
        var luminance = Z.HTMLCanvasElementLuminanceSource
          ? new Z.HTMLCanvasElementLuminanceSource(canvas)
          : null;
        if (!luminance) return null;
        var bitmap = new Z.BinaryBitmap(new Z.HybridBinarizer(luminance));
        var result = reader.decode(bitmap);
        var text = result && (result.getText ? result.getText() : result.text);
        return text ? String(text).trim() : null;
      } catch (_) {
        try {
          reader.reset();
        } catch (__) {}
        return null;
      }
    };
  }

  function buttonStyle(extra) {
    return (
      'appearance:none;border:0;background:transparent;color:#fff;font:600 14px sans-serif;' +
      'padding:10px 12px;cursor:pointer;' +
      (extra || '')
    );
  }

  function openScanner(options) {
    options = options || {};
    if (active) {
      active.close(null);
    }

    return new Promise(function (resolve) {
      var settled = false;
      var stream = null;
      var scanTimer = null;
      var detector = createNativeDetector();
      var zxingDecode = detector ? null : createZxingDecoder();
      var facingUser = false;
      var torchOn = false;
      var torchTrack = null;

      var root = document.createElement('div');
      root.id = 'hesabix-barcode-scan-overlay';
      root.setAttribute('dir', document.documentElement.getAttribute('dir') || 'rtl');
      root.style.cssText =
        'position:fixed;inset:0;z-index:2147483646;background:#000;color:#fff;' +
        'display:flex;flex-direction:column;font-family:sans-serif;';

      var top = document.createElement('div');
      top.style.cssText =
        'display:flex;align-items:center;gap:4px;padding:8px 8px 8px 4px;' +
        'background:#000;min-height:52px;';

      var closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.setAttribute('aria-label', t(options, 'close', 'Close'));
      closeBtn.textContent = '✕';
      closeBtn.style.cssText = buttonStyle('font-size:20px;');

      var title = document.createElement('div');
      title.textContent = t(options, 'title', 'Scan barcode or QR');
      title.style.cssText = 'flex:1;font-weight:700;font-size:16px;';

      var torchBtn = document.createElement('button');
      torchBtn.type = 'button';
      torchBtn.textContent = t(options, 'flash', 'Flash');
      torchBtn.style.cssText = buttonStyle('opacity:.45;');
      torchBtn.disabled = true;

      var switchBtn = document.createElement('button');
      switchBtn.type = 'button';
      switchBtn.textContent = t(options, 'switchCamera', 'Switch camera');
      switchBtn.style.cssText = buttonStyle();

      top.appendChild(closeBtn);
      top.appendChild(title);
      top.appendChild(torchBtn);
      top.appendChild(switchBtn);

      var stage = document.createElement('div');
      stage.style.cssText = 'position:relative;flex:1;background:#000;overflow:hidden;';

      var video = document.createElement('video');
      prepareVideo(video);
      video.style.cssText = 'width:100%;height:100%;object-fit:cover;background:#000;';

      var hint = document.createElement('div');
      hint.textContent = t(options, 'hint', 'Hold the barcode or QR in front of the camera');
      hint.style.cssText =
        'position:absolute;left:16px;right:16px;bottom:16px;text-align:center;' +
        'color:rgba(255,255,255,.85);text-shadow:0 1px 8px #000;font-size:14px;';

      stage.appendChild(video);
      stage.appendChild(hint);

      var status = document.createElement('div');
      status.style.cssText =
        'display:none;padding:8px 12px;background:#111;color:#ffb74d;text-align:center;font-size:13px;';

      var bottom = document.createElement('div');
      bottom.style.cssText =
        'display:flex;gap:8px;align-items:flex-end;padding:10px 12px calc(12px + env(safe-area-inset-bottom));' +
        'background:#212121;';

      var input = document.createElement('input');
      input.type = 'text';
      input.autocomplete = 'off';
      input.placeholder = t(options, 'manualHint', 'Barcode, QR, or product code');
      input.setAttribute('aria-label', t(options, 'manual', 'Enter code manually'));
      input.style.cssText =
        'flex:1;min-width:0;padding:12px;border-radius:8px;border:1px solid rgba(255,255,255,.4);' +
        'background:#111;color:#fff;font-size:16px;';

      var confirmBtn = document.createElement('button');
      confirmBtn.type = 'button';
      confirmBtn.textContent = t(options, 'confirm', 'Confirm');
      confirmBtn.style.cssText =
        'appearance:none;border:0;border-radius:20px;background:#90caf9;color:#000;' +
        'font:700 14px sans-serif;padding:12px 16px;cursor:pointer;';

      bottom.appendChild(input);
      bottom.appendChild(confirmBtn);

      root.appendChild(top);
      root.appendChild(stage);
      root.appendChild(status);
      root.appendChild(bottom);
      document.body.appendChild(root);

      function setStatus(text) {
        if (!text) {
          status.style.display = 'none';
          status.textContent = '';
          return;
        }
        status.style.display = 'block';
        status.textContent = text;
      }

      function finish(value) {
        if (settled) return;
        settled = true;
        if (scanTimer) {
          clearInterval(scanTimer);
          scanTimer = null;
        }
        stopStream(stream);
        stream = null;
        try {
          video.srcObject = null;
        } catch (_) {}
        if (root.parentNode) root.parentNode.removeChild(root);
        if (active && active.root === root) active = null;
        resolve(value || null);
      }

      function submitManual() {
        var value = (input.value || '').trim();
        if (value) finish(value);
      }

      closeBtn.addEventListener('click', function () {
        finish(null);
      });
      confirmBtn.addEventListener('click', submitManual);
      input.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter') {
          ev.preventDefault();
          submitManual();
        }
      });
      root.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') finish(null);
      });

      function updateTorchUi() {
        var enabled = !!torchTrack;
        torchBtn.disabled = !enabled;
        torchBtn.style.opacity = enabled ? '1' : '.45';
        torchBtn.textContent = torchOn
          ? t(options, 'flashOff', 'Turn flash off')
          : t(options, 'flash', 'Flash');
      }

      async function detectTorch(track) {
        torchTrack = null;
        torchOn = false;
        try {
          var caps = track.getCapabilities ? track.getCapabilities() : {};
          if (caps && caps.torch) torchTrack = track;
        } catch (_) {}
        updateTorchUi();
      }

      torchBtn.addEventListener('click', function () {
        if (!torchTrack) return;
        var next = !torchOn;
        torchTrack
          .applyConstraints({ advanced: [{ torch: next }] })
          .then(function () {
            torchOn = next;
            updateTorchUi();
          })
          .catch(function () {
            torchTrack = null;
            torchOn = false;
            updateTorchUi();
          });
      });

      async function startCamera() {
        stopStream(stream);
        stream = null;
        try {
          video.srcObject = null;
        } catch (_) {}
        setStatus('');

        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          setStatus(
            t(
              options,
              'cameraFailed',
              'Camera access failed. HTTPS or localhost is required, or grant camera permission.'
            )
          );
          return;
        }

        try {
          stream = await navigator.mediaDevices.getUserMedia({
            audio: false,
            video: { facingMode: facingUser ? 'user' : 'environment' },
          });
        } catch (err) {
          try {
            stream = await navigator.mediaDevices.getUserMedia({
              audio: false,
              video: true,
            });
          } catch (err2) {
            var detail = (err2 && err2.message) || (err && err.message) || String(err2 || err);
            setStatus(
              t(
                options,
                'cameraFailed',
                'Camera access failed. HTTPS or localhost is required, or grant camera permission.'
              ) +
                ' ' +
                detail
            );
            return;
          }
        }

        video.srcObject = stream;
        try {
          await video.play();
        } catch (playErr) {
          setStatus(
            t(options, 'previewFailed', 'Camera preview could not start. Enter the code manually.')
          );
        }

        var tracks = stream.getVideoTracks();
        if (tracks && tracks[0]) detectTorch(tracks[0]);

        if (!detector && !zxingDecode) {
          setStatus(
            t(
              options,
              'autoScanUnavailable',
              'Auto-scan is not available in this browser. Enter the code manually.'
            )
          );
          return;
        }

        if (scanTimer) clearInterval(scanTimer);
        scanTimer = setInterval(function () {
          if (settled || video.readyState < 2) return;
          if (detector) {
            detector
              .detect(video)
              .then(function (codes) {
                if (settled || !codes || !codes.length) return;
                var raw = (codes[0].rawValue || '').trim();
                if (raw) finish(raw);
              })
              .catch(function () {
                detector = null;
                zxingDecode = createZxingDecoder();
                if (!zxingDecode) {
                  setStatus(
                    t(
                      options,
                      'autoScanUnavailable',
                      'Auto-scan is not available in this browser. Enter the code manually.'
                    )
                  );
                }
              });
            return;
          }
          if (zxingDecode) {
            var raw = zxingDecode(video);
            if (raw) finish(raw);
          }
        }, 220);
      }

      switchBtn.addEventListener('click', function () {
        facingUser = !facingUser;
        startCamera();
      });

      active = {
        root: root,
        close: finish,
      };

      // Request the camera in the same turn as the tap so iOS Safari can prompt.
      startCamera();
      setTimeout(function () {
        try {
          input.focus();
        } catch (_) {}
      }, 50);
    });
  }

  window.hesabixOpenBarcodeScan = function (optionsJson) {
    var options = {};
    if (typeof optionsJson === 'string' && optionsJson) {
      try {
        options = JSON.parse(optionsJson);
      } catch (_) {
        options = {};
      }
    } else if (optionsJson && typeof optionsJson === 'object') {
      options = optionsJson;
    }
    return openScanner(options);
  };
})();
