(function () {
  'use strict';

  // Mount prefix published by the template; every request URL is built from it.
  var LIVEFILE_BASE = (function () {
    var meta = document.querySelector('meta[name="livefile-base"]');
    return (meta && meta.getAttribute('content')) || '';
  })();

  var documentId = document.body.getAttribute('data-document-id');
  if (!documentId) { return; }

  var input = document.getElementById('upload-files');
  var subdir = document.getElementById('upload-subdir');
  var button = document.getElementById('upload-go');
  var drop = document.getElementById('upload-drop');
  var status = document.getElementById('upload-status');

  var pending = [];

  function say(text, kind) {
    status.textContent = text || '';
    status.className = 'upload-status' + (kind ? ' is-' + kind : '');
  }

  function mergeFiles(list) {
    pending = pending.concat(Array.prototype.slice.call(list || []));
    if (pending.length) {
      say('待上传 ' + pending.length + ' 个文件');
    }
  }

  input.addEventListener('change', function () {
    pending = [];
    mergeFiles(input.files);
  });

  ['dragenter', 'dragover'].forEach(function (name) {
    drop.addEventListener(name, function (event) {
      event.preventDefault();
      drop.classList.add('is-over');
    });
  });

  ['dragleave', 'drop'].forEach(function (name) {
    drop.addEventListener(name, function (event) {
      event.preventDefault();
      drop.classList.remove('is-over');
    });
  });

  drop.addEventListener('drop', function (event) {
    var files = event.dataTransfer && event.dataTransfer.files;
    if (files && files.length) {
      pending = [];
      mergeFiles(files);
    }
  });


  function humanSize(bytes) {
    if (bytes < 1024) { return bytes + ' B'; }
    if (bytes < 1024 * 1024) { return (bytes / 1024).toFixed(1) + ' KB'; }
    if (bytes < 1024 * 1024 * 1024) { return (bytes / 1024 / 1024).toFixed(1) + ' MB'; }
    return (bytes / 1024 / 1024 / 1024).toFixed(2) + ' GB';
  }

  var progress = document.getElementById('upload-progress');

  button.addEventListener('click', function () {
    if (!pending.length) {
      say('先选择文件，或把文件拖进来', 'warn');
      return;
    }
    if (!window.LFUpload) {
      say('上传模块未加载', 'error');
      return;
    }
    var files = pending.slice();
    var saved = [];
    var errors = [];
    var index = 0;
    button.disabled = true;
    if (progress) { progress.hidden = false; progress.value = 0; }

    function next() {
      if (index >= files.length) {
        var text = '已上传 ' + saved.length + ' 个文件';
        if (errors.length) {
          text += '，' + errors.length + ' 个失败：' + errors.map(function (item) {
            return item.name + '（' + item.error + '）';
          }).join('；');
        }
        say(text, errors.length ? 'warn' : 'ok');
        pending = [];
        input.value = '';
        button.disabled = false;
        if (saved.length) {
          if (progress) { progress.hidden = true; }
          setTimeout(function () { window.location.reload(); }, 600);
        }
        return;
      }
      var file = files[index];
      index += 1;
      say('正在上传 ' + index + '/' + files.length + '：' + file.name + '（' + humanSize(file.size) + '）');
      window.LFUpload.upload(file, {
        target: documentId,
        subdir: subdir.value.trim(),
        type: '',
        onProgress: function (done, total) {
          if (progress) { progress.value = total ? Math.min(100, Math.round(done * 100 / total)) : 0; }
          say('正在上传 ' + index + '/' + files.length + '：' + file.name +
            ' ' + humanSize(done) + ' / ' + humanSize(total));
        },
        onResume: function (bytes) {
          say('已从 ' + humanSize(bytes) + ' 继续上传：' + file.name);
        }
      }).then(function (body) {
        (body.saved || []).forEach(function (item) { saved.push(item); });
        (body.errors || []).forEach(function (item) { errors.push(item); });
        next();
      }, function (error) {
        errors.push({name: file.name, error: error.message});
        say('上传失败：' + file.name + '（' + error.message + '）', 'error');
        next();
      });
    }
    next();
  });
})();
