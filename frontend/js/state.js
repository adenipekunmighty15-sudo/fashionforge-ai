/* FashionForge AI — shared state, event bus, modal & UI helpers. */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var store = {};
  var listeners = {};
  var VIEW_TITLES = {
    dashboard: 'Atelier Overview',
    generator: 'AI Fashion Studio',
    vector: '2D Vector Studio',
    pattern3d: 'Pattern & 3D Garment Studio',
    moodboard: 'Moodboard & Styling Studio',
    collections: 'Collections & Designs',
    fabrics: 'Fabric Intelligence Library',
    techpack: 'Technical Documentation & Tech Packs',
    marketplace: 'Sell & Launch',
    projects: 'Projects & Client Briefs',
    quality: 'Platform Modules & Quality Checks'
  };

  FF.state = {
    get: function (key) { return store[key]; },
    set: function (key, val) {
      store[key] = val;
      FF.state.emit('change:' + key, val);
      return val;
    },
    on: function (event, fn) {
      if (typeof fn !== 'function') return function () {};
      if (!listeners[event]) listeners[event] = [];
      listeners[event].push(fn);
      return function () { FF.state.off(event, fn); };
    },
    off: function (event, fn) {
      if (!listeners[event]) return;
      listeners[event] = listeners[event].filter(function (f) { return f !== fn; });
    },
    emit: function (event, payload) {
      var fns = (listeners[event] || []).slice();
      fns.forEach(function (fn) {
        try { fn(payload); } catch (e) { console.error('[FF listener error]', event, e); }
      });
    },
    activeDesign: function () { return store.activeDesign || null; },
    selectDesign: function (designOrNull) {
      store.activeDesign = designOrNull || null;
      FF.state.emit('design:selected', store.activeDesign);
    },
    setView: function (name) {
      if (!VIEW_TITLES[name]) return;
      document.querySelectorAll('.ff-nav[data-view]').forEach(function (b) {
        b.classList.toggle('active', b.getAttribute('data-view') === name);
      });
      document.querySelectorAll('.ff-workspace').forEach(function (s) {
        var active = s.getAttribute('data-view') === name;
        s.classList.toggle('active', active);
      });
      var titleEl = document.getElementById('ff-view-title');
      if (titleEl) titleEl.textContent = VIEW_TITLES[name];
      store.view = name;
      FF.state.emit('view:changed', name);
    }
  };

  function safeHex(c) {
    return /^#[0-9a-fA-F]{6}$/.test(String(c || '')) ? String(c) : '#888888';
  }

  FF.ui = FF.ui || {
    openModalEl: function () {
      var root = document.getElementById('ff-modal-root');
      if (root) root.classList.remove('hidden');
      return root;
    },
    modal: function (opts) {
      opts = opts || {};
      var root = FF.ui.openModalEl();
      if (!root) return null;
      var titleEl = document.getElementById('ff-modal-title');
      var bodyEl = document.getElementById('ff-modal-body');
      var boxEl = document.getElementById('ff-modal-box');
      if (titleEl) titleEl.textContent = opts.title || '';
      if (boxEl) boxEl.style.maxWidth = (opts.width ? (typeof opts.width === 'number' ? opts.width + 'px' : opts.width) : '720px');
      if (bodyEl) {
        if (typeof opts.html === 'string') bodyEl.innerHTML = opts.html;
        else bodyEl.innerHTML = '';
      }
      if (bodyEl && typeof opts.onMount === 'function') {
        try { opts.onMount(bodyEl); } catch (e) { console.error(e); FF.toast('Dialog setup failed: ' + e.message, 'error'); }
      }
      return bodyEl;
    },
    closeModal: function () {
      var root = document.getElementById('ff-modal-root');
      if (root) root.classList.add('hidden');
    },
    downloadText: function (filename, text, mime) {
      var blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      FF.download(url, filename);
      setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
    },
    downloadDataUrl: function (filename, dataUrl) {
      FF.download(dataUrl, filename);
    },
    renderSVGInto: function (el, svgString) {
      if (!el) return;
      if (!svgString) { el.innerHTML = ''; return; }
      el.innerHTML = String(svgString);
      var svg = el.querySelector('svg');
      if (svg) {
        if (!svg.getAttribute('xmlns')) svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
        svg.style.maxWidth = '100%';
        svg.style.height = 'auto';
        svg.style.display = 'block';
      }
    },
    swatchRow: function (colors) {
      var list = Array.isArray(colors) ? colors : [];
      if (!list.length) return '<span class="ff-muted ff-small">No palette</span>';
      return '<span class="ff-swatches">' + list.map(function (c) {
        var hex = safeHex(c);
        return '<span class="ff-swatch" style="background:' + hex + '" title="' + FF.esc(c) + '"></span>';
      }).join('') + '</span>';
    },
    fmtDate: function (iso) {
      if (!iso) return '';
      try {
        var d = new Date(iso);
        if (isNaN(d.getTime())) return String(iso).slice(0, 16);
        return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ' ' +
          d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
      } catch (e) { return String(iso); }
    },
    statusBadge: function (status) {
      var s = String(status || 'Concept');
      var cls = 'info';
      if (/approved|released|active|passed|ready/i.test(s)) cls = 'ok';
      else if (/development|testing|research|draft|review/i.test(s)) cls = 'warn';
      else if (/designed/i.test(s)) cls = 'accent';
      return '<span class="ff-badge ' + cls + '">' + FF.esc(s) + '</span>';
    },
    confirmDialog: function (title, message, onConfirm) {
      FF.ui.modal({
        title: title || 'Please confirm',
        width: '460px',
        html: '<p style="margin-top:0">' + FF.esc(message) + '</p><div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="ff-confirm-ok">Confirm</button></div>',
        onMount: function (body) {
          body.querySelector('#ff-confirm-ok').onclick = function () {
            FF.ui.closeModal();
            if (typeof onConfirm === 'function') onConfirm();
          };
        }
      });
    }
  };

  document.addEventListener('DOMContentLoaded', function () {
    var root = document.getElementById('ff-modal-root');
    if (root && !root.dataset.bound) {
      root.dataset.bound = '1';
      root.addEventListener('click', function (e) {
        if (e.target.closest('[data-close-modal]') || e.target.id === 'ff-modal-backdrop' || e.target.id === 'ff-modal-close') {
          FF.ui.closeModal();
        }
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') FF.ui.closeModal();
      });
    }
  });
})();
