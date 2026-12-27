/* Resumable chunked upload with progress.
 *
 * A single multipart POST for a large file dies on any interruption: a proxy
 * timeout, a flaky link, or the tab being reloaded. The browser then reports
 * only "Failed to fetch", with no indication of what happened. This module
 * splits the file into chunks, sends them with PUT, and asks the server how
 * many bytes it already has after a failure, so a retry resumes from that
 * offset instead of starting over.
 *
 * Server side is /upload-session: POST creates or resumes a session, PUT
 * appends a chunk at ?offset=N (idempotent for a repeated offset), POST
 * /finish moves the file into place.
 *
 * Usage:
 *   LFUpload.upload(file, {
 *     target: '',          // '' = new document under uploads/, else a bundle id
 *     type: '',            // '' = infer from the extension
 *     subdir: '',          // directory bundle only
 *     onProgress(done, total) {},
 *     onResume(bytes) {},  // optional: resumed from this offset
 *   }).then(body => ...)   // { saved: [...] }
 */
(function (global) {
  'use strict';

  var CHUNK = 4 * 1024 * 1024;      // 4 MiB default; the server may lower it
  var MAX_RETRIES = 4;
  var RETRY_BASE_MS = 800;

  var BASE = (function () {
    var meta = document.querySelector('meta[name="livefile-base"]');
    return (meta && meta.getAttribute('content')) || '';
  })();

  function sleep(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  function api(path, options) {
    return fetch(BASE + path, Object.assign({credentials: 'same-origin'}, options || {}));
  }

  function jsonOrThrow(response, fallback) {
    return response.text().then(function (text) {
      var body = {};
      try { body = text ? JSON.parse(text) : {}; } catch (error) { /* keep {} */ }
      if (!response.ok) {
        var detail = (body.errors || []).map(function (item) { return item.error; }).join('; ');
        throw new Error(detail || body.error || fallback || ('HTTP ' + response.status));
      }
      return body;
    });
  }

  function create(file, options) {
    return api('/upload-session', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        name: file.name,
        size: file.size,
        target: options.target || '',
        type: options.type || '',
        subdir: options.subdir || '',
      }),
    }).then(function (response) { return jsonOrThrow(response, '无法创建上传会话'); });
  }

  function status(sessionId) {
    return api('/upload-session/' + encodeURIComponent(sessionId)).then(function (response) {
      return jsonOrThrow(response, '无法读取上传状态');
    });
  }

  function sendChunk(sessionId, offset, blob) {
    return api('/upload-session/' + encodeURIComponent(sessionId) + '?offset=' + offset, {
      method: 'PUT',
      headers: {'Content-Type': 'application/octet-stream'},
      body: blob,
    }).then(function (response) { return jsonOrThrow(response, '分块上传失败'); });
  }

  function finish(sessionId) {
    return api('/upload-session/' + encodeURIComponent(sessionId) + '/finish', {method: 'POST'})
      .then(function (response) { return jsonOrThrow(response, '完成上传失败'); });
  }

  function cancel(sessionId) {
    return api('/upload-session/' + encodeURIComponent(sessionId), {method: 'DELETE'});
  }

  function upload(file, options) {
    options = options || {};
    var onProgress = options.onProgress || function () {};
    var onResume = options.onResume || function () {};
    var sessionId = null;
    var chunk = CHUNK;
    var received = 0;
    var total = file.size;

    function progress(done) {
      received = Math.min(Math.max(0, done), total);
      onProgress(received, total);
    }

    // Send the chunk starting at `received`. Resolves once the server reports
    // how many bytes it now holds, so a short write is picked up next pass.
    function sendOnce() {
      var end = Math.min(received + chunk, total);
      return sendChunk(sessionId, received, file.slice(received, end)).then(function (state) {
        var confirmed = state && typeof state.received === 'number' ? state.received : end;
        if (confirmed <= received) {
          throw new Error('上传进度没有前进');
        }
        progress(confirmed);
      });
    }

    // Retry a failed chunk by first asking the server where it actually got
    // to: a network error can arrive after the bytes were stored, and
    // resending from a stale offset would duplicate that range.
    function sendWithRetry() {
      var attempt = 0;
      function attemptOnce() {
        if (received >= total) { return Promise.resolve(); }
        return sendOnce().catch(function (error) {
          if (!error || error.name === 'AbortError') { throw error; }
          attempt += 1;
          if (attempt > MAX_RETRIES) { throw error; }
          return sleep(RETRY_BASE_MS * attempt).then(function () {
            return status(sessionId).then(function (state) {
              if (state && typeof state.received === 'number' && state.received !== received) {
                var before = received;
                progress(state.received);
                if (state.received > before) { onResume(state.received); }
              }
              return attemptOnce();
            });
          });
        });
      }
      return attemptOnce();
    }

    function drain() {
      if (received >= total) { return Promise.resolve(); }
      return sendWithRetry().then(drain);
    }

    return create(file, options).then(function (setup) {
      sessionId = setup.session_id;
      chunk = setup.chunk_size || CHUNK;
      if (setup.resumed && setup.received) {
        progress(setup.received);
        onResume(setup.received);
      }
      return drain();
    }).then(function () {
      return finish(sessionId);
    });
  }

  global.LFUpload = {
    upload: upload,
    cancel: cancel,
    base: BASE,
  };
})(typeof window !== 'undefined' ? window : this);
