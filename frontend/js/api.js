/* FashionForge AI — API client & shared helpers (works standalone at / and mounted at /forge/). */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var pathname = (window.location && window.location.pathname) || '/';
  var base = pathname.endsWith('/') ? pathname : pathname.slice(0, pathname.lastIndexOf('/') + 1);
  FF.BASE = base || '/';

  function resolveUrl(path, queryObj) {
    var p = String(path || '');
    if (/^https?:\/\//i.test(p)) return p;
    if (p.indexOf('/static/') === 0 || p.indexOf('static/') === 0) {
      p = p.replace(/^\/?static\//, '');
      return FF.BASE + 'static/' + p;
    }
    p = p.replace(/^\/+/, '');
    if (p.indexOf('api/') !== 0) p = 'api/' + p;
    var url = FF.BASE + p;
    if (queryObj) {
      var params = new URLSearchParams();
      Object.keys(queryObj).forEach(function (k) {
        var v = queryObj[k];
        if (v !== undefined && v !== null && v !== '') params.append(k, String(v));
      });
      var qs = params.toString();
      if (qs) url += '?' + qs;
    }
    return url;
  }

  async function parseResponse(res) {
    var text = await res.text();
    var data = null;
    if (text) {
      try { data = JSON.parse(text); } catch (e) { data = text; }
    }
    if (!res.ok) {
      var detail = 'HTTP ' + res.status;
      if (data && typeof data === 'object') {
        if (typeof data.detail === 'string') detail = data.detail;
        else if (data.detail !== undefined) detail = JSON.stringify(data.detail);
        else if (data.message) detail = String(data.message);
      } else if (typeof data === 'string' && data.length < 300) {
        detail = data;
      }
      var err = new Error(detail);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function jsonFetch(method) {
    return async function (path, bodyOrQuery) {
      var opts = { method: method, headers: { 'Accept': 'application/json' }, credentials: 'same-origin' };
      var url;
      if (method === 'GET') {
        url = resolveUrl(path, bodyOrQuery);
      } else {
        url = resolveUrl(path);
        if (bodyOrQuery !== undefined || method === 'POST' || method === 'PUT') {
          opts.headers['Content-Type'] = 'application/json';
          opts.body = JSON.stringify(bodyOrQuery === undefined ? {} : bodyOrQuery);
        }
      }
      var res = await fetch(url, opts);
      return parseResponse(res);
    };
  }

  FF.api = {
    url: function (path, queryObj) { return resolveUrl(path, queryObj); },
    get: jsonFetch('GET'),
    post: jsonFetch('POST'),
    put: jsonFetch('PUT'),
    del: function (path) {
      return fetch(resolveUrl(path), { method: 'DELETE', headers: { 'Accept': 'application/json' }, credentials: 'same-origin' }).then(parseResponse);
    },
    upload: async function (file) {
      var fd = new FormData();
      fd.append('file', file);
      var res = await fetch(resolveUrl('/assets/upload'), { method: 'POST', body: fd, credentials: 'same-origin' });
      return parseResponse(res);
    },
    downloadUrl: function (path) { return resolveUrl(path); }
  };

  FF.assetUrl = function (u) {
    if (!u) return '';
    var s = String(u);
    if (/^(https?:|data:|blob:)/i.test(s)) return s;
    return resolveUrl(s);
  };

  FF.download = function (url, filename) {
    var a = document.createElement('a');
    a.href = url;
    if (filename) a.setAttribute('download', filename);
    a.rel = 'noopener';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { if (a.parentNode) a.parentNode.removeChild(a); }, 1000);
  };

  FF.esc = function (value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  };

  FF.toast = function (msg, type) {
    var root = document.getElementById('ff-toast-root');
    if (!root) return;
    var el = document.createElement('div');
    var kind = type || 'info';
    el.className = 'ff-toast ' + kind;
    el.setAttribute('role', 'status');
    el.textContent = String(msg == null ? '' : msg);
    el.title = 'Click to dismiss';
    el.onclick = function () { if (el.parentNode) el.parentNode.removeChild(el); };
    root.appendChild(el);
    while (root.children.length > 5) root.removeChild(root.firstChild);
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, kind === 'error' ? 7000 : 4200);
  };
})();
