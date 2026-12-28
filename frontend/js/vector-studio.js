/* FASHIONFORGE AI — Vector Technical Flat Studio (classic script, no ES modules) */
(function () {
  'use strict';

  var FF = (window.FF = window.FF || {});
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var VIEW_W = 600;
  var VIEW_H = 760;
  var PATH_D_RE = /^[0-9eE.,\-\sMmLlCcQqZzHhVvAaSsTt]*$/;
  var HEX_RE = /^#[0-9a-fA-F]{6}$/;
  var NUM_RE = /[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?/g;
  var CMD_RE = /^[MmLlCcQqZzHhVvAaSsTt]$/;
  var VALID_TYPES = { path: 1, rect: 1, circle: 1, ellipse: 1, line: 1, polyline: 1 };
  var DASH_PRESETS = ['', '6 4', '2 3', '1 2'];
  var PATTERNS = ['none', 'stripe', 'plaid', 'dot', 'herringbone', 'floral', 'houndstooth'];
  var DEFAULT_PALETTE = ['#c9b48f', '#3b2f2a', '#8c1d2f'];
  var STANDARD_LAYERS = [
    { id: 'base', name: 'Base Silhouette', keywords: /base|silhouette|body/i },
    { id: 'outline', name: 'Outline & Seams', keywords: /outline|seam|contour/i },
    { id: 'stitch', name: 'Topstitch', keywords: /stitch|seam_line|topstitch/i },
    { id: 'detail', name: 'Details & Hardware', keywords: /detail|hardware|trim|button|accent/i }
  ];
  var VIEWS = ['front', 'back', 'side'];

  /* ------------------------------------------------------------------ *
   * Defensive shared-helper wrappers                                    *
   * ------------------------------------------------------------------ */
  function esc(v) {
    if (FF.esc) return FF.esc(v == null ? '' : String(v));
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function toast(msg, type) {
    if (FF.toast) { FF.toast(msg, type); return; }
    if (typeof console !== 'undefined') console.log('[VectorStudio] ' + msg);
  }
  function closeModal() {
    if (FF.ui && FF.ui.closeModal) { FF.ui.closeModal(); return; }
    var r = document.getElementById('ff-modal-root');
    if (r) r.classList.add('hidden');
  }
  function modal(opts) {
    if (FF.ui && FF.ui.modal) return FF.ui.modal(opts);
    var root = document.getElementById('ff-modal-root');
    if (!root) return null;
    var title = document.getElementById('ff-modal-title');
    var body = document.getElementById('ff-modal-body');
    if (title) title.textContent = opts.title || '';
    if (body) {
      body.innerHTML = opts.html || '';
      if (typeof opts.onMount === 'function') opts.onMount(body);
    }
    root.classList.remove('hidden');
    return body;
  }
  function downloadText(filename, text, mime) {
    if (FF.ui && FF.ui.downloadText) { FF.ui.downloadText(filename, text, mime); return; }
    var blob = new Blob([text], { type: mime || 'text/plain' });
    var url = URL.createObjectURL(blob);
    triggerDownload(url, filename);
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }
  function downloadDataUrl(filename, dataUrl) {
    if (FF.ui && FF.ui.downloadDataUrl) { FF.ui.downloadDataUrl(filename, dataUrl); return; }
    triggerDownload(dataUrl, filename);
  }
  function triggerDownload(url, filename) {
    var a = document.createElement('a');
    a.href = url;
    a.download = filename || 'download';
    document.body.appendChild(a);
    a.click();
    if (a.parentNode) a.parentNode.removeChild(a);
  }
  function stateOn(ev, fn) {
    if (FF.state && FF.state.on) return FF.state.on(ev, fn);
    return function () {};
  }
  function stateEmit(ev, payload) {
    if (FF.state && FF.state.emit) FF.state.emit(ev, payload);
  }
  function stateActiveDesign() {
    return FF.state && FF.state.activeDesign ? FF.state.activeDesign() : null;
  }
  function stateSelectDesign(d) {
    if (FF.state && FF.state.selectDesign) FF.state.selectDesign(d);
  }
  function apiUrl(path) {
    return FF.api && FF.api.url ? FF.api.url(path) : path;
  }
  function apiDownloadUrl(path) {
    return FF.api && FF.api.downloadUrl ? FF.api.downloadUrl(path) : apiUrl(path);
  }
  function apiGet(path, q) {
    if (!FF.api || !FF.api.get) return Promise.reject(new Error('FF.api.get unavailable'));
    return FF.api.get(path, q);
  }
  function apiPost(path, body) {
    if (!FF.api || !FF.api.post) return Promise.reject(new Error('FF.api.post unavailable'));
    return FF.api.post(path, body);
  }
  function apiPut(path, body) {
    if (!FF.api || !FF.api.put) return Promise.reject(new Error('FF.api.put unavailable'));
    return FF.api.put(path, body);
  }
  function callFetch(url, opts) {
    if (typeof fetch === 'function') return fetch(url, opts);
    return Promise.reject(new Error('fetch unavailable'));
  }

  /* ------------------------------------------------------------------ *
   * Pure math / path helpers (also exposed for tests)                   *
   * ------------------------------------------------------------------ */
  function num(v, def) {
    var n = parseFloat(v);
    return isFinite(n) ? n : (def === undefined ? 0 : def);
  }
  function clamp(v, lo, hi) {
    return Math.min(hi, Math.max(lo, v));
  }
  function round(v) {
    var n = Math.round(num(v, 0) * 100) / 100;
    return Object.is ? (Object.is(n, -0) ? 0 : n) : (n === 0 ? 0 : n);
  }
  function fmt(v) {
    var n = round(v);
    return String(n);
  }
  function safeHex(c, fallback) {
    return HEX_RE.test(String(c || '')) ? String(c).toLowerCase() : (fallback || '');
  }
  function safeId(s) {
    return String(s == null ? '' : s).replace(/[^A-Za-z0-9_-]/g, '_');
  }
  function clone(o) {
    return JSON.parse(JSON.stringify(o));
  }
  function uid(prefix) {
    return (prefix || 'el') + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 7);
  }

  /* Parse an SVG path d string into canonical absolute subpaths of M/L/C/Z anchors. */
  function parsePathD(d) {
    var result = { subpaths: [] };
    if (typeof d !== 'string' || !PATH_D_RE.test(d)) return result;
    var toks = d.match(NUM_RE) || [];
    // Re-tokenize including command letters in original order.
    toks = d.match(/[MmLlCcQqZzHhVvAaSsTt]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?/g) || [];
    var i = 0, cmd = '', cx = 0, cy = 0, sx = 0, sy = 0;
    var lastCtrl = null, lastQCtrl = null, prevCmd = '';
    var cur = null;

    function startSub(x, y) {
      cur = { nodes: [{ x: round(x), y: round(y), in: null, out: null }], closed: false };
      result.subpaths.push(cur);
    }
    function addAnchor(x, y, inCtrl) {
      if (!cur) startSub(cx, cy);
      var a = { x: round(x), y: round(y), in: null, out: null };
      if (inCtrl) a.in = [round(inCtrl[0]), round(inCtrl[1])];
      var prev = cur.nodes[cur.nodes.length - 1];
      if (prev) {
        if (round(prev.x) === a.x && round(prev.y) === a.y && !a.in && !prev.out) return;
      }
      cur.nodes.push(a);
    }
    function n() { return parseFloat(toks[i++]); }
    function addCubic(c1x, c1y, c2x, c2y, ex, ey) {
      if (!cur) startSub(cx, cy);
      var prev = cur.nodes[cur.nodes.length - 1];
      if (prev) prev.out = [round(c1x), round(c1y)];
      var a = { x: round(ex), y: round(ey), in: [round(c2x), round(c2y)], out: null };
      cur.nodes.push(a);
      lastCtrl = [round(c2x), round(c2y)];
      cx = ex; cy = ey;
    }
    function convertQuad(qx, qy, ex, ey) {
      var c1x = cx + (2 / 3) * (qx - cx), c1y = cy + (2 / 3) * (qy - cy);
      var c2x = ex + (2 / 3) * (qx - ex), c2y = ey + (2 / 3) * (qy - ey);
      addCubic(c1x, c1y, c2x, c2y, ex, ey);
    }

    var guard = 0;
    while (i < toks.length && guard++ < 16000) {
      if (CMD_RE.test(toks[i])) cmd = toks[i++];
      else if (!cmd) break;
      var rel = cmd === cmd.toLowerCase();
      var up = cmd.toUpperCase();
      if (up === 'Z') {
        if (cur) cur.closed = true;
        cx = sx; cy = sy;
        prevCmd = 'Z'; lastCtrl = null; lastQCtrl = null;
        cmd = ''; cur = null;
        continue;
      }
      if (up === 'M') {
        if (i + 1 >= toks.length) break;
        var mx = n(), my = n();
        if (rel) { mx += cx; my += cy; }
        cx = mx; cy = my; sx = mx; sy = my;
        startSub(mx, my);
        cmd = rel ? 'l' : 'L';
        prevCmd = 'M'; lastCtrl = null; lastQCtrl = null;
        continue;
      }
      if (up === 'L') {
        while (i + 1 < toks.length && !CMD_RE.test(toks[i])) {
          var lx = n(), ly = n();
          if (rel) { lx += cx; ly += cy; }
          addAnchor(lx, ly, null);
          cx = lx; cy = ly;
        }
        prevCmd = 'L'; lastCtrl = null; lastQCtrl = null;
        continue;
      }
      if (up === 'H') {
        while (i < toks.length && !CMD_RE.test(toks[i])) {
          var hx = n();
          if (rel) hx += cx;
          addAnchor(hx, cy, null);
          cx = hx;
        }
        prevCmd = 'H'; lastCtrl = null; lastQCtrl = null;
        continue;
      }
      if (up === 'V') {
        while (i < toks.length && !CMD_RE.test(toks[i])) {
          var vy = n();
          if (rel) vy += cy;
          addAnchor(cx, vy, null);
          cy = vy;
        }
        prevCmd = 'V'; lastCtrl = null; lastQCtrl = null;
        continue;
      }
      if (up === 'C') {
        while (i + 5 < toks.length && !CMD_RE.test(toks[i])) {
          var c1x = n(), c1y = n(), c2x = n(), c2y = n(), ex = n(), ey = n();
          if (rel) { c1x += cx; c1y += cy; c2x += cx; c2y += cy; ex += cx; ey += cy; }
          addCubic(c1x, c1y, c2x, c2y, ex, ey);
        }
        prevCmd = 'C'; lastQCtrl = null;
        continue;
      }
      if (up === 'S') {
        while (i + 3 < toks.length && !CMD_RE.test(toks[i])) {
          var s2x = n(), s2y = n(), sex = n(), sey = n();
          if (rel) { s2x += cx; s2y += cy; sex += cx; sey += cy; }
          var s1x = cx, s1y = cy;
          if ((prevCmd === 'C' || prevCmd === 'S') && lastCtrl) {
            s1x = 2 * cx - lastCtrl[0]; s1y = 2 * cy - lastCtrl[1];
          }
          addCubic(s1x, s1y, s2x, s2y, sex, sey);
          prevCmd = 'S';
        }
        lastQCtrl = null;
        continue;
      }
      if (up === 'Q') {
        while (i + 3 < toks.length && !CMD_RE.test(toks[i])) {
          var qx = n(), qy = n(), qex = n(), qey = n();
          if (rel) { qx += cx; qy += cy; qex += cx; qey += cy; }
          convertQuad(qx, qy, qex, qey);
          lastQCtrl = [round(qx), round(qy)];
          prevCmd = 'Q';
        }
        continue;
      }
      if (up === 'T') {
        while (i + 1 < toks.length && !CMD_RE.test(toks[i])) {
          var tex = n(), tey = n();
          if (rel) { tex += cx; tey += cy; }
          var tqx = cx, tqy = cy;
          if ((prevCmd === 'Q' || prevCmd === 'T') && lastQCtrl) {
            tqx = 2 * cx - lastQCtrl[0]; tqy = 2 * cy - lastQCtrl[1];
          }
          convertQuad(tqx, tqy, tex, tey);
          lastQCtrl = [round(tqx), round(tqy)];
          prevCmd = 'T';
        }
        continue;
      }
      if (up === 'A') {
        // Arc approximated by its endpoint (keeps editor geometry editable & valid).
        while (i + 6 < toks.length && !CMD_RE.test(toks[i])) {
          n(); n(); n(); n(); n();
          var aex = n(), aey = n();
          if (rel) { aex += cx; aey += cy; }
          addAnchor(aex, aey, null);
          cx = aex; cy = aey;
        }
        prevCmd = 'A'; lastCtrl = null; lastQCtrl = null;
        continue;
      }
      break;
    }
    return result;
  }

  function dFromNodes(nodes, closed) {
    if (!nodes || !nodes.length) return '';
    var out = 'M ' + fmt(nodes[0].x) + ' ' + fmt(nodes[0].y);
    for (var i = 1; i < nodes.length; i++) {
      var a = nodes[i - 1], b = nodes[i];
      var c1 = a.out, c2 = b.in;
      if (c1 || c2) {
        c1 = c1 || [a.x, a.y];
        c2 = c2 || [b.x, b.y];
        out += ' C ' + fmt(c1[0]) + ' ' + fmt(c1[1]) + ' ' + fmt(c2[0]) + ' ' + fmt(c2[1]) +
          ' ' + fmt(b.x) + ' ' + fmt(b.y);
      } else {
        out += ' L ' + fmt(b.x) + ' ' + fmt(b.y);
      }
    }
    if (closed) out += ' Z';
    return out;
  }
  function dFromSubpaths(subpaths) {
    if (!subpaths || !subpaths.length) return '';
    var parts = [];
    for (var i = 0; i < subpaths.length; i++) {
      if (subpaths[i].nodes && subpaths[i].nodes.length) {
        parts.push(dFromNodes(subpaths[i].nodes, !!subpaths[i].closed));
      }
    }
    return parts.join(' ');
  }
  function normalizePathD(d) {
    return dFromSubpaths(parsePathD(d).subpaths);
  }
  function flattenAnchors(subpaths) {
    var list = [];
    for (var s = 0; s < subpaths.length; s++) {
      for (var i = 0; i < subpaths[s].nodes.length; i++) {
        list.push({ sp: s, ni: i, node: subpaths[s].nodes[i], closed: !!subpaths[s].closed });
      }
    }
    return list;
  }
  function parsePoints(points) {
    var list = [];
    var str = Array.isArray(points) ? points.map(function (p) {
      return Array.isArray(p) ? p.join(',') : String(p);
    }).join(' ') : String(points || '');
    var nums = str.match(NUM_RE) || [];
    for (var i = 0; i + 1 < nums.length; i += 2) {
      list.push({ x: round(clamp(num(nums[i], 0), -2000, 5000)), y: round(clamp(num(nums[i + 1], 0), -2000, 5000)) });
    }
    return list;
  }
  function pointsFromNodes(nodes) {
    return nodes.map(function (n) { return fmt(n.x) + ',' + fmt(n.y); }).join(' ');
  }
  function nodesFromPoints(points) {
    return parsePoints(points).map(function (p) {
      return { x: p.x, y: p.y, in: null, out: null };
    });
  }

  function normalizeColor(c, fallback) {
    if (c === 'none' || c === 'transparent') return 'none';
    return safeHex(c, fallback || 'none');
  }
  function normalizeDash(d) {
    var s = String(d == null ? '' : d).trim();
    if (!s) return '';
    var parts = s.split(/[\s,]+/);
    var out = [];
    for (var i = 0; i < parts.length && i < 8; i++) {
      var n = num(parts[i], 0);
      if (isFinite(n) && n >= 0 && n <= 100) out.push(fmt(n));
    }
    return out.join(' ');
  }
  function normalizeElement(raw, idx) {
    var e = raw && typeof raw === 'object' ? raw : {};
    var type = VALID_TYPES[e.type] ? e.type : 'path';
    var el = {
      id: e.id != null && String(e.id) ? String(e.id) : uid('el'),
      type: type,
      name: typeof e.name === 'string' && e.name ? e.name.slice(0, 120) : (type.charAt(0).toUpperCase() + type.slice(1)),
      visible: e.visible !== false,
      locked: !!e.locked,
      opacity: round(clamp(num(e.opacity, 1), 0, 1)),
      fill_opacity: round(clamp(num(e.fill_opacity, 1), 0, 1)),
      fill: normalizeColor(e.fill, '#c9b48f'),
      stroke: normalizeColor(e.stroke, '#2b2623'),
      stroke_width: round(clamp(num(e.stroke_width != null ? e.stroke_width : e.strokeWidth, 1.5), 0, 40)),
      stroke_dash: normalizeDash(e.stroke_dash != null ? e.stroke_dash : e.strokeDasharray),
      pattern: PATTERNS.indexOf(e.pattern) >= 0 ? e.pattern : 'none'
    };
    if (e.group) el.group = String(e.group).slice(0, 80);
    function coord(v, def) { return round(clamp(num(v, def), -2000, 5000)); }
    if (type === 'path') {
      el.d = normalizePathD(e.d);
    } else if (type === 'polyline') {
      el.points = pointsFromNodes(nodesFromPoints(e.points));
    } else if (type === 'rect') {
      el.x = coord(e.x, 0); el.y = coord(e.y, 0);
      el.width = round(clamp(num(e.width, 80), 0, 5000));
      el.height = round(clamp(num(e.height, 100), 0, 5000));
      if (e.rx != null) el.rx = round(clamp(num(e.rx, 0), 0, 500));
    } else if (type === 'circle') {
      el.cx = coord(e.cx, VIEW_W / 2); el.cy = coord(e.cy, VIEW_H / 2);
      el.r = round(clamp(num(e.r, 20), 0, 2500));
    } else if (type === 'ellipse') {
      el.cx = coord(e.cx, VIEW_W / 2); el.cy = coord(e.cy, VIEW_H / 2);
      el.rx = round(clamp(num(e.rx, 40), 0, 2500));
      el.ry = round(clamp(num(e.ry, 60), 0, 2500));
    } else if (type === 'line') {
      el.x1 = coord(e.x1, 100); el.y1 = coord(e.y1, 100);
      el.x2 = coord(e.x2, 200); el.y2 = coord(e.y2, 200);
    }
    if (idx !== undefined) el._idx = idx;
    return el;
  }

  function layerRole(layer) {
    var s = String((layer && (layer.id || '')) + ' ' + (layer && (layer.name || '')));
    for (var i = 0; i < STANDARD_LAYERS.length; i++) {
      if (STANDARD_LAYERS[i].keywords.test(s)) return STANDARD_LAYERS[i].id;
    }
    return '';
  }
  function normalizeLayer(raw, i) {
    var l = raw && typeof raw === 'object' ? raw : {};
    var id = l.id != null && String(l.id) ? String(l.id) : uid('layer');
    var els = Array.isArray(l.elements) ? l.elements : [];
    return {
      id: id,
      name: typeof l.name === 'string' && l.name ? l.name.slice(0, 120) : ('Layer ' + (i + 1)),
      visible: l.visible !== false,
      opacity: round(clamp(num(l.opacity, 1), 0, 1)),
      locked: !!l.locked,
      role: l.role || layerRole(l),
      elements: els.map(function (el, idx) { return normalizeElement(el, idx); })
    };
  }
  function normalizeDoc(raw) {
    var doc = raw && typeof raw === 'object' ? raw : {};
    var out = {
      active_view: VIEWS.indexOf(doc.active_view) >= 0 ? doc.active_view : 'front',
      views: {},
      palette: Array.isArray(doc.palette) && doc.palette.length ? doc.palette.map(function (c) { return safeHex(c, DEFAULT_PALETTE[0]); }) : DEFAULT_PALETTE.slice()
    };
    if (doc.meta && typeof doc.meta === 'object') out.meta = clone(doc.meta);
    if (doc.canvas && typeof doc.canvas === 'object') out.canvas = { width: VIEW_W, height: VIEW_H, viewBox: '0 0 ' + VIEW_W + ' ' + VIEW_H };
    for (var v = 0; v < VIEWS.length; v++) {
      var name = VIEWS[v];
      var src = doc.views && doc.views[name] ? doc.views[name] : {};
      var layers = (Array.isArray(src.layers) ? src.layers : []).map(normalizeLayer);
      // Ensure at least base / outline / stitch / detail layers exist (empty if missing).
      for (var s = 0; s < STANDARD_LAYERS.length; s++) {
        var std = STANDARD_LAYERS[s];
        var found = false;
        for (var k = 0; k < layers.length; k++) {
          if (layers[k].id === std.id || layers[k].role === std.id) { found = true; break; }
        }
        if (!found) {
          layers.push({
            id: std.id, name: std.name, visible: true, opacity: 1,
            locked: false, role: std.id, elements: []
          });
        }
      }
      if (!layers.length) {
        layers.push({ id: 'base', name: 'Base Silhouette', visible: true, opacity: 1, locked: false, role: 'base', elements: [] });
      }
      out.views[name] = { layers: layers };
    }
    return out;
  }

  function scaleStarterRaw(raw) {
    var sx = VIEW_W / 440, sy = VIEW_H / 560;
    var rawStr = JSON.stringify(raw);
    var obj = JSON.parse(rawStr);
    Object.keys(obj.views || {}).forEach(function (vk) {
      (obj.views[vk].layers || []).forEach(function (ly) {
        (ly.elements || []).forEach(function (el) {
          ['x', 'x1', 'x2', 'cx'].forEach(function (k) { if (el[k] !== undefined) el[k] = Math.round(num(el[k], 0) * sx * 100) / 100; });
          ['y', 'y1', 'y2', 'cy'].forEach(function (k) { if (el[k] !== undefined) el[k] = Math.round(num(el[k], 0) * sy * 100) / 100; });
          ['width', 'r', 'rx'].forEach(function (k) { if (el[k] !== undefined) el[k] = Math.round(num(el[k], 0) * sx * 100) / 100; });
          ['height', 'ry'].forEach(function (k) { if (el[k] !== undefined) el[k] = Math.round(num(el[k], 0) * sy * 100) / 100; });
          if (el.d) {
            var coords = String(el.d).match(/-?\d+(?:\.\d+)?/g) || [];
            var ci = 0;
            el.d = String(el.d).replace(/-?\d+(?:\.\d+)?/g, function (m) {
              var isX = (ci++ % 2 === 0);
              return String(Math.round(parseFloat(m) * (isX ? sx : sy) * 100) / 100);
            });
          }
          if (el.points) {
            var nums = String(el.points).match(/-?\d+(?:\.\d+)?/g) || [];
            var out = [];
            for (var pi = 0; pi + 1 < nums.length; pi += 2) {
              out.push((Math.round(parseFloat(nums[pi]) * sx * 100) / 100) + ',' + (Math.round(parseFloat(nums[pi + 1]) * sy * 100) / 100));
            }
            el.points = out.join(' ');
          }
        });
      });
    });
    return obj;
  }
  function starterDoc() {
    return normalizeDoc(scaleStarterRaw({
      active_view: 'front',
      palette: DEFAULT_PALETTE.slice(),
      views: {
        front: { layers: [
          { id: 'base', name: 'Base Silhouette', role: 'base', elements: [
            { id: 'base_body', type: 'path', name: 'Bodice & Skirt', fill: '#c9b48f', stroke: '#3b2f2a',
              stroke_width: 1.8, d: 'M 165 105 C 140 112 128 130 126 158 L 112 272 L 132 276 L 146 196 L 138 390 L 302 390 L 294 196 L 308 276 L 328 272 L 314 158 C 312 130 300 112 275 105 L 255 100 C 242 118 198 118 185 100 Z' },
            { id: 'base_neck', type: 'path', name: 'Neckline', fill: '#efe6d6', stroke: '#3b2f2a',
              stroke_width: 1.5, d: 'M 185 100 C 198 128 242 128 255 100' }
          ] },
          { id: 'outline', name: 'Outline & Seams', role: 'outline', elements: [
            { id: 'seam_waist', type: 'line', name: 'Waist Seam', x1: 146, y1: 205, x2: 294, y2: 205, fill: 'none', stroke: '#3b2f2a', stroke_width: 1.4 },
            { id: 'seam_center', type: 'line', name: 'Center Front', x1: 220, y1: 120, x2: 220, y2: 390, fill: 'none', stroke: '#3b2f2a', stroke_width: 0.9, stroke_dash: '6 4' }
          ] },
          { id: 'stitch', name: 'Topstitch', role: 'stitch', elements: [
            { id: 'stitch_hem', type: 'polyline', name: 'Hem Topstitch', points: '140,382 300,382', fill: 'none', stroke: '#8c1d2f', stroke_width: 1, stroke_dash: '2 3' }
          ] },
          { id: 'detail', name: 'Details & Hardware', role: 'detail', elements: [
            { id: 'detail_belt', type: 'rect', name: 'Belt', x: 145, y: 198, width: 150, height: 14, rx: 2, fill: '#8c1d2f', stroke: '#3b2f2a', stroke_width: 1 }
          ] }
        ] }
      }
    }));
  }
  /* ------------------------------------------------------------------ *
   * State                                                               *
   * ------------------------------------------------------------------ */
  var S = {
    root: null,
    doc: starterDoc(),
    design: null,
    concept: null,
    activeView: 'front',
    tool: 'select',
    activeLayerId: 'base',
    selected: null,
    nodesMode: true,
    undo: [],
    redo: [],
    zoom: 1,
    panX: 0,
    panY: 0,
    snap: false,
    snapSize: 10,
    ink: '#2b2623',
    fabric: '#c9b48f',
    drawing: null,
    interaction: null,
    dirty: false,
    _lastEmittedDocJson: null,
    _focusUndo: null,
    _bound: false,
    refs: {}
  };
  var MAX_UNDO = 80;

  function q(sel) { return S.root ? S.root.querySelector(sel) : null; }
  function qa(sel) { return S.root ? Array.prototype.slice.call(S.root.querySelectorAll(sel)) : []; }
  function activeLayer() {
    var view = S.doc.views[S.activeView];
    if (!view || !view.layers.length) return null;
    for (var i = 0; i < view.layers.length; i++) {
      if (view.layers[i].id === S.activeLayerId) return view.layers[i];
    }
    return view.layers[0];
  }
  function findElement(layerId, elId) {
    var view = S.doc.views[S.activeView];
    if (!view) return null;
    for (var i = 0; i < view.layers.length; i++) {
      if (view.layers[i].id === layerId) {
        var layers = view.layers[i].elements;
        for (var j = 0; j < layers.length; j++) {
          if (layers[j].id === elId) return { layer: view.layers[i], element: layers[j], index: j };
        }
      }
    }
    return null;
  }
  function selectedElement() {
    return S.selected ? findElement(S.selected.layerId, S.selected.elementId) : null;
  }
  function docJson() { return JSON.stringify(S.doc); }

  function pushUndo(snapshot) {
    S.dirty = true;
    var snap = snapshot || docJson();
    if (S.undo.length && S.undo[S.undo.length - 1] === snap) return;
    S.undo.push(snap);
    if (S.undo.length > MAX_UNDO) S.undo.shift();
    S.redo = [];
    S.dirty = true;
    updateStatus();
  }
  function commitUndo(before) {
    if (!before || before === docJson()) return;
    pushUndo(before);
  }
  function undo() {
    if (!S.undo.length) { toast('Nothing to undo', 'info'); return; }
    S.redo.push(docJson());
    S.doc = JSON.parse(S.undo.pop());
    S.dirty = true;
    normalizeSelection();
    renderAll();
  }
  function redo() {
    if (!S.redo.length) { toast('Nothing to redo', 'info'); return; }
    S.undo.push(docJson());
    S.doc = JSON.parse(S.redo.pop());
    S.dirty = true;
    normalizeSelection();
    renderAll();
  }
  function normalizeSelection() {
    S.activeView = VIEWS.indexOf(S.activeView) >= 0 ? S.activeView : 'front';
    var l = activeLayer();
    S.activeLayerId = l ? l.id : '';
    if (S.selected && !findElement(S.selected.layerId, S.selected.elementId)) S.selected = null;
  }

  /* ------------------------------------------------------------------ *
   * Scoped styles                                                       *
   * ------------------------------------------------------------------ */
  function injectStyle() {
    if (document.getElementById('ff-vector-studio-style')) return;
    var st = document.createElement('style');
    st.id = 'ff-vector-studio-style';
    st.textContent = [
      '#vector-root .vst-shell{display:flex;flex-direction:column;gap:10px;min-height:calc(100vh - 130px);box-sizing:border-box}',
      '#vector-root .vst-topbar{gap:6px;padding:8px 10px;border-bottom:1px solid var(--border,#d9d3c7)}',
      '#vector-root .vst-sep{width:1px;height:24px;background:var(--border,#d9d3c7);margin:0 3px;flex:0 0 auto}',
      '#vector-root .vst-btn.active{background:var(--accent,#7e2636);color:#fff;border-color:var(--accent,#7e2636)}',
      '#vector-root .vst-tabs{display:inline-flex;gap:3px;padding:2px;background:var(--surface-2,#efece5);border-radius:8px}',
      '#vector-root .vst-body{display:grid;grid-template-columns:236px minmax(360px,1fr) 278px;gap:10px;flex:1;min-height:620px}',
      '#vector-root .vst-side{background:var(--surface,#fff);border:1px solid var(--border,#d9d3c7);border-radius:10px;display:flex;flex-direction:column;overflow:hidden}',
      '#vector-root .vst-side-head{padding:9px 11px;border-bottom:1px solid var(--border,#d9d3c7);font-weight:600;font-size:13px;display:flex;align-items:center;justify-content:space-between;gap:6px}',
      '#vector-root .vst-side-body{padding:9px;overflow:auto;flex:1;display:flex;flex-direction:column;gap:8px}',
      '#vector-root .vst-layer{display:flex;flex-direction:column;gap:5px;border:1px solid var(--border,#d9d3c7);border-radius:8px;padding:7px;background:var(--surface-2,#efece5);cursor:pointer}',
      '#vector-root .vst-layer.active{border-color:var(--accent,#7e2636);box-shadow:0 0 0 1px var(--accent,#7e2636) inset}',
      '#vector-root .vst-layer-top{display:flex;align-items:center;gap:4px}',
      '#vector-root .vst-layer-name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;font-weight:600}',
      '#vector-root .vst-ico{border:1px solid var(--border,#d9d3c7);background:var(--surface,#fff);border-radius:5px;cursor:pointer;line-height:1;padding:3px 5px;font-size:12px;color:var(--ink,#1e1c1a)}',
      '#vector-root .vst-ico.on{background:var(--accent-soft,#f6e8ea);border-color:var(--accent,#7e2636);color:var(--accent,#7e2636)}',
      '#vector-root .vst-stage-wrap{position:relative;display:flex;align-items:center;justify-content:center;overflow:hidden;min-height:600px;background-color:var(--canvas-bg,#e9e5dc);background-image:radial-gradient(var(--border,#d9d3c7) 1px,transparent 1px);background-size:16px 16px;border:1px solid var(--border,#d9d3c7);border-radius:10px}',
      '#vector-root #vst-svg{width:100%;height:100%;max-height:calc(100vh - 220px);touch-action:none;cursor:crosshair;display:block}',
      '#vector-root .vst-zoombar{position:absolute;right:10px;bottom:10px;display:flex;align-items:center;gap:5px;background:rgba(255,255,255,.94);border:1px solid var(--border,#d9d3c7);border-radius:8px;padding:4px 7px;box-shadow:var(--shadow,0 2px 8px rgba(0,0,0,.08))}',
      '#vector-root .vst-hint{position:absolute;left:10px;bottom:10px;max-width:62%;font-size:11px;color:var(--muted,#6d675f);background:rgba(255,255,255,.9);border:1px solid var(--border,#d9d3c7);border-radius:6px;padding:4px 8px;pointer-events:none}',
      '#vector-root .vst-field{display:flex;flex-direction:column;gap:3px;margin-bottom:7px}',
      '#vector-root .vst-field label{font-size:11px;color:var(--muted,#6d675f);font-weight:600}',
      '#vector-root .vst-field input[type=color]{width:38px;height:26px;padding:0;border:1px solid var(--border,#d9d3c7);border-radius:5px;background:none;cursor:pointer}',
      '#vector-root .vst-grid2{display:grid;grid-template-columns:1fr 1fr;gap:6px}',
      '#vector-root .vst-inline{display:flex;align-items:center;gap:6px;flex-wrap:wrap}',
      '#vector-root .vst-inline input[type=text],#vector-root .vst-inline input[type=number],#vector-root .vst-field input[type=text],#vector-root .vst-field input[type=number],#vector-root .vst-field select{width:100%;box-sizing:border-box;min-width:0}',
      '#vector-root .vst-colorrow{display:flex;align-items:center;gap:5px}',
      '#vector-root .vst-colorrow input[type=text]{flex:1;min-width:0}',
      '#vector-root .vst-small{font-size:11px;color:var(--muted,#6d675f);line-height:1.4}',
      '#vector-root .vst-section{border-top:1px solid var(--border,#d9d3c7);padding-top:8px;margin-top:4px}',
      '#vector-root .vst-palette{display:flex;gap:4px;flex-wrap:wrap}',
      '#vector-root .vst-palette input[type=color]{width:24px;height:22px;padding:0;border:1px solid var(--border,#d9d3c7);border-radius:4px}',
      '@media(max-width:1100px){#vector-root .vst-body{grid-template-columns:200px minmax(300px,1fr)}#vector-root .vst-props{grid-column:1 / -1;max-height:420px}}',
      '@media(max-width:760px){#vector-root .vst-body{grid-template-columns:1fr}}'
    ].join('\n');
    document.head.appendChild(st);
  }

  /* ------------------------------------------------------------------ *
   * UI construction                                                     *
   * ------------------------------------------------------------------ */
  var TOOLS = [
    ['select', '↖', 'Select / Move'], ['pan', '✋', 'Pan'], ['pen', '✒', 'Pen / Bezier'],
    ['line', '╱', 'Line'], ['rect', '▭', 'Rectangle'], ['ellipse', '◯', 'Ellipse'],
    ['stitch', '┄', 'Stitch / Seam'], ['freehand', '〰', 'Freehand / Polyline'],
    ['erase', '⌫', 'Erase']
  ];
  var STAMPS = [
    ['stamp-button', '◉', 'Button'], ['stamp-zipper', '⇕', 'Zipper'],
    ['stamp-welt', '▬', 'Welt pocket'], ['stamp-patch', '▤', 'Patch pocket'],
    ['stamp-collar', '◊', 'Collar'], ['stamp-dart', '△', 'Dart']
  ];

  function buildUI() {
    var root = S.root;
    root.innerHTML =
      '<div class="ff-panel vst-shell">' +
        '<div class="ff-toolbar vst-topbar" id="vst-toolbar">' +
          '<div class="vst-tabs" id="vst-view-tabs">' +
            '<button type="button" class="ff-btn ghost sm active" data-view="front">Front</button>' +
            '<button type="button" class="ff-btn ghost sm" data-view="back">Back</button>' +
            '<button type="button" class="ff-btn ghost sm" data-view="side">Side</button>' +
          '</div>' +
          '<span class="vst-sep"></span>' +
          '<span id="vst-tools"></span>' +
          '<span class="vst-sep"></span>' +
          '<span id="vst-stamps"></span>' +
          '<span class="ff-spacer"></span>' +
          '<button type="button" class="ff-btn ghost sm" data-act="undo" title="Undo (Ctrl+Z)">↶ Undo</button>' +
          '<button type="button" class="ff-btn ghost sm" data-act="redo" title="Redo (Ctrl+Shift+Z)">↷ Redo</button>' +
        '</div>' +
        '<div class="vst-body">' +
          '<aside class="vst-side vst-layers">' +
            '<div class="vst-side-head"><span>Layers</span><span class="ff-row" style="gap:4px">' +
              '<button type="button" class="vst-ico" data-act="add-layer" title="Add layer">＋</button>' +
            '</span></div>' +
            '<div class="vst-side-body" id="vst-layer-list"></div>' +
            '<div class="vst-side-head" style="border-top:1px solid var(--border,#d9d3c7)"><span>Palette</span></div>' +
            '<div class="vst-side-body" style="flex:0 0 auto"><div class="vst-palette" id="vst-palette"></div>' +
              '<div class="vst-inline" style="margin-top:6px"><span class="vst-small">Ink</span><input type="color" id="vst-ink" value="' + esc(S.ink) + '">' +
              '<span class="vst-small">Fabric</span><input type="color" id="vst-fabric" value="' + esc(S.fabric) + '"></div>' +
            '</div>' +
          '</aside>' +
          '<div class="vst-stage-wrap ff-canvas-stage" id="vst-stage">' +
            '<svg id="vst-svg" viewBox="0 0 600 760" preserveAspectRatio="xMidYMid meet" xmlns="' + SVG_NS + '"></svg>' +
            '<div class="vst-hint" id="vst-hint"></div>' +
            '<div class="vst-zoombar">' +
              '<button type="button" class="ff-btn ghost sm" data-act="zoom-out" title="Zoom out">－</button>' +
              '<span class="ff-small mono" id="vst-zoom-label" style="min-width:44px;text-align:center">100%</span>' +
              '<button type="button" class="ff-btn ghost sm" data-act="zoom-in" title="Zoom in">＋</button>' +
              '<button type="button" class="ff-btn ghost sm" data-act="zoom-fit">Fit</button>' +
              '<span class="vst-sep"></span>' +
              '<label class="vst-small" style="display:flex;align-items:center;gap:3px"><input type="checkbox" id="vst-snap"> Snap</label>' +
              '<select id="vst-snap-size" class="ff-select sm" style="width:56px;padding:2px"><option value="5">5</option><option value="10" selected>10</option></select>' +
              '<button type="button" class="ff-btn ghost sm" data-act="nodes-toggle" title="Toggle anchor node editing">Nodes</button>' +
            '</div>' +
          '</div>' +
          '<aside class="vst-side vst-props">' +
            '<div class="vst-side-head"><span>Properties</span><span class="ff-small" id="vst-sel-tag">None</span></div>' +
            '<div class="vst-side-body" id="vst-props"></div>' +
          '</aside>' +
        '</div>' +
        '<div class="ff-toolbar" style="padding:8px 10px;border-top:1px solid var(--border,#d9d3c7)">' +
          '<button type="button" class="ff-btn primary sm" data-act="save-current">Save to Design</button>' +
          '<button type="button" class="ff-btn ghost sm" data-act="save-as-new">Save as New Design</button>' +
          '<span class="vst-sep"></span>' +
          '<button type="button" class="ff-btn ghost sm" data-act="export-svg">Export SVG</button>' +
          '<button type="button" class="ff-btn ghost sm" data-act="export-png">Export PNG</button>' +
          '<button type="button" class="ff-btn ghost sm" data-act="export-pdf">Export PDF</button>' +
          '<span class="ff-spacer"></span>' +
          '<span class="ff-badge" id="vst-status">Ready</span>' +
        '</div>' +
      '</div>';

    document.getElementById('vst-tools').innerHTML = TOOLS.map(function (t) {
      return '<button type="button" class="ff-btn ghost sm" data-tool="' + t[0] + '" title="' + esc(t[2]) + '">' + t[1] + ' <span class="vst-tool-label">' + esc(t[2].split(' / ')[0]) + '</span></button>';
    }).join(' ');
    document.getElementById('vst-stamps').innerHTML = STAMPS.map(function (t) {
      return '<button type="button" class="ff-btn ghost sm" data-tool="' + t[0] + '" title="Stamp: ' + esc(t[2]) + '">' + t[1] + ' <span class="vst-tool-label">' + esc(t[2].split(' ')[0]) + '</span></button>';
    }).join(' ');

    S.refs.svg = document.getElementById('vst-svg');
    S.refs.layers = document.getElementById('vst-layer-list');
    S.refs.props = document.getElementById('vst-props');
    S.refs.palette = document.getElementById('vst-palette');
    S.refs.hint = document.getElementById('vst-hint');
    S.refs.status = document.getElementById('vst-status');
    S.refs.zoomLabel = document.getElementById('vst-zoom-label');
    S.refs.snap = document.getElementById('vst-snap');
    S.refs.snapSize = document.getElementById('vst-snap-size');
    S.refs.ink = document.getElementById('vst-ink');
    S.refs.fabric = document.getElementById('vst-fabric');
    S.refs.selTag = document.getElementById('vst-sel-tag');

    if (!S._bound) {
      S._bound = true;
      root.addEventListener('click', onRootClick);
      root.addEventListener('input', onRootInput);
      root.addEventListener('change', onRootChange);
      root.addEventListener('focusin', onRootFocusIn);
      S.refs.svg.addEventListener('pointerdown', onSvgPointerDown);
      S.refs.svg.addEventListener('pointermove', onSvgPointerMove);
      S.refs.svg.addEventListener('pointerup', onSvgPointerUp);
      S.refs.svg.addEventListener('pointercancel', onSvgPointerUp);
      S.refs.svg.addEventListener('dblclick', onSvgDblClick);
      S.refs.svg.addEventListener('wheel', onSvgWheel, { passive: false });
      document.addEventListener('keydown', onKeyDown);
      document.addEventListener('keyup', onKeyUp);
    }
    renderAll();
  }

  /* ------------------------------------------------------------------ *
   * SVG building (all user geometry via createElementNS/setAttribute)   *
   * ------------------------------------------------------------------ */
  function svgEl(tag, attrs) {
    var el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (var k in attrs) {
        if (attrs.hasOwnProperty(k) && attrs[k] !== undefined && attrs[k] !== null && attrs[k] !== '') {
          el.setAttribute(k, String(attrs[k]));
        }
      }
    }
    return el;
  }
  function geomAttrs(el) {
    switch (el.type) {
      case 'path': return { d: PATH_D_RE.test(el.d || '') ? el.d : '' };
      case 'rect': return { x: fmt(el.x), y: fmt(el.y), width: fmt(el.width), height: fmt(el.height), rx: el.rx != null ? fmt(el.rx) : undefined };
      case 'circle': return { cx: fmt(el.cx), cy: fmt(el.cy), r: fmt(el.r) };
      case 'ellipse': return { cx: fmt(el.cx), cy: fmt(el.cy), rx: fmt(el.rx), ry: fmt(el.ry) };
      case 'line': return { x1: fmt(el.x1), y1: fmt(el.y1), x2: fmt(el.x2), y2: fmt(el.y2) };
      case 'polyline': return { points: el.points || '' };
      default: return {};
    }
  }
  function styleAttrs(el, overrides) {
    var o = overrides || {};
    return {
      fill: o.fill !== undefined ? o.fill : (el.fill || 'none'),
      'fill-opacity': o.fillOpacity !== undefined ? o.fillOpacity : (el.fill !== 'none' ? fmt(el.fill_opacity) : undefined),
      stroke: o.stroke !== undefined ? o.stroke : (el.stroke !== 'none' ? el.stroke : undefined),
      'stroke-width': o.strokeWidth !== undefined ? o.strokeWidth : (el.stroke !== 'none' ? fmt(el.stroke_width) : undefined),
      'stroke-dasharray': o.dash !== undefined ? o.dash : (el.stroke_dash || undefined),
      opacity: fmt(el.opacity)
    };
  }
  function isOpenType(el) { return el.type === 'line' || el.type === 'polyline'; }

  function appendPatternDef(defs, view, el) {
    var id = patternId(view, el.id);
    var p = svgEl('pattern', { id: id, patternUnits: 'userSpaceOnUse', width: 18, height: 18 });
    var pal = S.doc.palette && S.doc.palette.length ? S.doc.palette : DEFAULT_PALETTE;
    var sec = safeHex(pal[1], '#3b2f2a');
    var acc = safeHex(pal[2], '#8c1d2f');
    var kind = el.pattern;
    if (kind === 'stripe') {
      p.appendChild(svgEl('path', { d: 'M -4 18 L 18 -4 M 0 22 L 22 0', stroke: sec, 'stroke-width': 3, 'stroke-opacity': .32 }));
    } else if (kind === 'plaid') {
      p.appendChild(svgEl('rect', { x: 0, y: 0, width: 5, height: 18, fill: sec, 'fill-opacity': .24 }));
      p.appendChild(svgEl('rect', { x: 0, y: 0, width: 18, height: 5, fill: sec, 'fill-opacity': .24 }));
      p.appendChild(svgEl('rect', { x: 11, y: 11, width: 2, height: 2, fill: acc, 'fill-opacity': .5 }));
    } else if (kind === 'dot') {
      p.appendChild(svgEl('circle', { cx: 5, cy: 5, r: 1.8, fill: sec, 'fill-opacity': .4 }));
      p.appendChild(svgEl('circle', { cx: 14, cy: 14, r: 1.8, fill: sec, 'fill-opacity': .4 }));
    } else if (kind === 'herringbone') {
      p.appendChild(svgEl('path', { d: 'M 0 0 L 9 9 L 18 0 M 0 9 L 9 18 L 18 9', fill: 'none', stroke: sec, 'stroke-width': 1.6, 'stroke-opacity': .38 }));
    } else if (kind === 'floral') {
      var g = svgEl('g', { fill: sec, 'fill-opacity': .32 });
      for (var a = 0; a < 4; a++) {
        var ang = a * Math.PI / 2;
        g.appendChild(svgEl('circle', { cx: fmt(9 + 3.4 * Math.cos(ang)), cy: fmt(9 + 3.4 * Math.sin(ang)), r: 2.1 }));
      }
      g.appendChild(svgEl('circle', { cx: 9, cy: 9, r: 1.5, fill: acc, 'fill-opacity': .6 }));
      p.appendChild(g);
    } else if (kind === 'houndstooth') {
      p.appendChild(svgEl('path', { d: 'M 0 0 L 9 0 L 9 9 L 4 9 L 4 13 L 0 13 Z M 9 9 L 18 9 L 18 18 L 13 18 L 13 13 L 9 13 Z', fill: sec, 'fill-opacity': .34 }));
    }
    defs.appendChild(p);
    return id;
  }
  function patternId(view, elId) {
    return 'pat_' + safeId(view) + '_' + safeId(elId);
  }
  function appendElementNodes(parent, view, el, interactive) {
    var g = svgEl('g', { 'data-el-id': el.id, 'data-el-type': el.type });
    if (interactive) {
      g.setAttribute('data-interactive', '1');
      g.setAttribute('data-pointer', el.visible ? 'auto' : 'none');
    }
    var base = svgEl(el.type, geomAttrs(el));
    var st = styleAttrs(el);
    var hasPattern = el.pattern && el.pattern !== 'none' && !isOpenType(el) && el.fill !== 'none';
    if (hasPattern) {
      for (var k in st) {
        if (k === 'fill' || k === 'stroke' || k === 'stroke-width' || k === 'stroke-dasharray') delete st[k];
      }
    }
    for (var k2 in st) {
      if (st.hasOwnProperty(k2)) base.setAttribute(k2, String(st[k2]));
    }
    g.appendChild(base);
    if (hasPattern) {
      var defs = parent.ownerDocument && parent.ownerDocument.getElementById
        ? parent.ownerDocument.getElementById('vst-defs') : null;
      var patId = patternId(view, el.id);
      var overlay = svgEl(el.type, geomAttrs(el));
      overlay.setAttribute('fill', 'url(#' + patId + ')');
      overlay.setAttribute('fill-opacity', fmt(clamp(el.fill_opacity * 0.9, 0, 1)));
      overlay.setAttribute('stroke', 'none');
      overlay.setAttribute('pointer-events', 'none');
      g.appendChild(overlay);
      if (el.stroke !== 'none') {
        var outline = svgEl(el.type, geomAttrs(el));
        outline.setAttribute('fill', 'none');
        outline.setAttribute('stroke', el.stroke);
        outline.setAttribute('stroke-width', fmt(el.stroke_width));
        if (el.stroke_dash) outline.setAttribute('stroke-dasharray', el.stroke_dash);
        outline.setAttribute('pointer-events', 'none');
        g.appendChild(outline);
      }
    }
    parent.appendChild(g);
    return g;
  }

  /* Exportable clean SVG DOM (no editor grid/rulers/selection). */
  function buildExportSvg(viewName, withWhiteBg) {
    var svg = svgEl('svg', {
      xmlns: SVG_NS, viewBox: '0 0 ' + VIEW_W + ' ' + VIEW_H,
      width: VIEW_W, height: VIEW_H
    });
    var defs = svgEl('defs');
    defs.id = 'vst-defs';
    svg.appendChild(defs);
    if (withWhiteBg) svg.appendChild(svgEl('rect', { x: 0, y: 0, width: VIEW_W, height: VIEW_H, fill: '#ffffff' }));
    var view = S.doc.views[viewName || S.activeView];
    if (view) {
      for (var i = 0; i < view.layers.length; i++) {
        var layer = view.layers[i];
        if (layer.visible === false) continue;
        var g = svgEl('g', { 'data-layer': layer.id, opacity: fmt(layer.opacity) });
        for (var j = 0; j < layer.elements.length; j++) {
          var el = layer.elements[j];
          if (el.visible === false) continue;
          if (el.pattern && el.pattern !== 'none' && !isOpenType(el) && el.fill !== 'none') appendPatternDef(defs, viewName || S.activeView, el);
          appendElementNodes(g, viewName || S.activeView, el, false);
        }
        svg.appendChild(g);
      }
    }
    return svg;
  }
  function serializeSvg(svgNode) {
    if (typeof XMLSerializer === 'function') return new XMLSerializer().serializeToString(svgNode);
    return svgNode.outerHTML;
  }

  function renderEditorSvg() {
    var svg = S.refs.svg;
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var defs = svgEl('defs');
    defs.id = 'vst-defs';
    var grid = svgEl('pattern', { id: 'vst_dot_grid', patternUnits: 'userSpaceOnUse', width: 20, height: 20 });
    grid.appendChild(svgEl('circle', { cx: 1, cy: 1, r: 0.85, fill: '#c9c2b4' }));
    defs.appendChild(grid);
    svg.appendChild(defs);
    svg.appendChild(svgEl('rect', { x: 0, y: 0, width: VIEW_W, height: VIEW_H, fill: 'url(#vst_dot_grid)' }));

    // Guides and rulers (editor only)
    var guides = svgEl('g', { 'pointer-events': 'none' });
    for (var x = 0; x <= VIEW_W; x += 40) {
      guides.appendChild(svgEl('line', { x1: x, y1: 0, x2: x, y2: VIEW_H, stroke: '#d9d3c7', 'stroke-width': x === VIEW_W / 2 ? 0.9 : 0.4, 'stroke-dasharray': x === VIEW_W / 2 ? '4 4' : undefined, 'stroke-opacity': 0.7 }));
      if (x % 80 === 0) {
        var tx = svgEl('text', { x: x + 2, y: 10, fill: '#9a9286', 'font-size': 7, 'font-family': 'monospace' });
        tx.textContent = String(x);
        guides.appendChild(tx);
      }
    }
    for (var y = 0; y <= VIEW_H; y += 40) {
      guides.appendChild(svgEl('line', { x1: 0, y1: y, x2: VIEW_W, y2: y, stroke: '#d9d3c7', 'stroke-width': 0.4, 'stroke-opacity': 0.7 }));
      if (y % 80 === 0) {
        var ty = svgEl('text', { x: 2, y: y - 2, fill: '#9a9286', 'font-size': 7, 'font-family': 'monospace' });
        ty.textContent = String(y);
        guides.appendChild(ty);
      }
    }
    svg.appendChild(guides);

    var vp = svgEl('g', { id: 'vst-viewport', transform: 'translate(' + fmt(S.panX) + ' ' + fmt(S.panY) + ') scale(' + fmt(S.zoom) + ')' });
    svg.appendChild(vp);
    var view = S.doc.views[S.activeView];
    for (var v = 0; v < view.layers.length; v++) {
      var layer = view.layers[v];
      var lg = svgEl('g', { 'data-layer': layer.id, display: layer.visible === false ? 'none' : undefined, opacity: fmt(layer.opacity) });
      for (var e = 0; e < layer.elements.length; e++) {
        var el = layer.elements[e];
        if (el.visible === false) continue;
        if (el.pattern && el.pattern !== 'none' && !isOpenType(el) && el.fill !== 'none') appendPatternDef(defs, S.activeView, el);
        appendElementNodes(lg, S.activeView, el, !layer.locked);
      }
      vp.appendChild(lg);
    }
    var overlay = svgEl('g', { id: 'vst-overlay', 'pointer-events': 'none' });
    vp.appendChild(overlay);
    renderOverlay(overlay);
  }

  function elementBBox(el) {
    if (el.type === 'path') {
      var subs = parsePathD(el.d).subpaths;
      var pts = [];
      for (var s = 0; s < subs.length; s++) {
        for (var i = 0; i < subs[s].nodes.length; i++) {
          var n = subs[s].nodes[i];
          pts.push([n.x, n.y]);
          if (n.out) pts.push(n.out);
          if (n.in) pts.push(n.in);
        }
      }
      return bboxFromPoints(pts);
    }
    if (el.type === 'polyline') return bboxFromPoints(parsePoints(el.points).map(function (p) { return [p.x, p.y]; }));
    if (el.type === 'rect') return { x: el.x, y: el.y, w: el.width, h: el.height };
    if (el.type === 'circle') return { x: el.cx - el.r, y: el.cy - el.r, w: el.r * 2, h: el.r * 2 };
    if (el.type === 'ellipse') return { x: el.cx - el.rx, y: el.cy - el.ry, w: el.rx * 2, h: el.ry * 2 };
    if (el.type === 'line') return { x: Math.min(el.x1, el.x2), y: Math.min(el.y1, el.y2), w: Math.abs(el.x2 - el.x1), h: Math.abs(el.y2 - el.y1) };
    return { x: 0, y: 0, w: 0, h: 0 };
  }
  function bboxFromPoints(pts) {
    if (!pts.length) return { x: 0, y: 0, w: 0, h: 0 };
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (var i = 0; i < pts.length; i++) {
      x0 = Math.min(x0, pts[i][0]); y0 = Math.min(y0, pts[i][1]);
      x1 = Math.max(x1, pts[i][0]); y1 = Math.max(y1, pts[i][1]);
    }
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
  }

  function renderOverlay(g) {
    while (g.firstChild) g.removeChild(g.firstChild);
    var sel = selectedElement();
    if (sel && sel.element.visible !== false) {
      var bb = elementBBox(sel.element);
      var pad = 3;
      g.appendChild(svgEl('rect', {
        x: fmt(bb.x - pad), y: fmt(bb.y - pad), width: fmt(bb.w + pad * 2), height: fmt(bb.h + pad * 2),
        fill: 'none', stroke: '#7e2636', 'stroke-width': fmt(1.3 / S.zoom), 'stroke-dasharray': '4 3', 'pointer-events': 'none'
      }));
      if (S.nodesMode && (sel.element.type === 'path' || sel.element.type === 'polyline')) {
        var anchors = sel.element.type === 'path'
          ? flattenAnchors(parsePathD(sel.element.d).subpaths)
          : nodesFromPoints(sel.element.points).map(function (n, i) { return { sp: 0, ni: i, node: n, closed: false }; });
        for (var i = 0; i < anchors.length; i++) {
          var a = anchors[i].node;
          if (a.in) {
            g.appendChild(svgEl('line', { x1: fmt(a.x), y1: fmt(a.y), x2: fmt(a.in[0]), y2: fmt(a.in[1]), stroke: '#b08d57', 'stroke-width': fmt(1 / S.zoom), 'pointer-events': 'none' }));
            g.appendChild(svgEl('rect', {
              x: fmt(a.in[0] - 3.2 / S.zoom), y: fmt(a.in[1] - 3.2 / S.zoom),
              width: fmt(6.4 / S.zoom), height: fmt(6.4 / S.zoom),
              transform: 'rotate(45 ' + fmt(a.in[0]) + ' ' + fmt(a.in[1]) + ')',
              fill: '#fffdf8', stroke: '#b08d57', 'stroke-width': fmt(1.2 / S.zoom),
              'data-handle': 'in', 'data-hi': i, 'pointer-events': 'all', style: 'cursor:move'
            }));
          }
          if (a.out) {
            g.appendChild(svgEl('line', { x1: fmt(a.x), y1: fmt(a.y), x2: fmt(a.out[0]), y2: fmt(a.out[1]), stroke: '#b08d57', 'stroke-width': fmt(1 / S.zoom), 'pointer-events': 'none' }));
            g.appendChild(svgEl('rect', {
              x: fmt(a.out[0] - 3.2 / S.zoom), y: fmt(a.out[1] - 3.2 / S.zoom),
              width: fmt(6.4 / S.zoom), height: fmt(6.4 / S.zoom),
              transform: 'rotate(45 ' + fmt(a.out[0]) + ' ' + fmt(a.out[1]) + ')',
              fill: '#fffdf8', stroke: '#b08d57', 'stroke-width': fmt(1.2 / S.zoom),
              'data-handle': 'out', 'data-hi': i, 'pointer-events': 'all', style: 'cursor:move'
            }));
          }
          g.appendChild(svgEl('circle', {
            cx: fmt(a.x), cy: fmt(a.y), r: fmt(4 / S.zoom),
            fill: '#fffdf8', stroke: '#7e2636', 'stroke-width': fmt(1.4 / S.zoom),
            'data-handle': 'anchor', 'data-hi': i, 'pointer-events': 'all', style: 'cursor:move'
          }));
        }
      }
    }
    var d = S.drawing;
    if (d && d.preview) {
      var pv = d.preview;
      if (pv.type === 'polyline') {
        g.appendChild(svgEl('polyline', { points: pv.points, fill: 'none', stroke: '#7e2636', 'stroke-width': 1.8, 'stroke-dasharray': pv.dash || '6 4' }));
      } else if (pv.type === 'path') {
        g.appendChild(svgEl('path', { d: pv.d, fill: 'none', stroke: '#7e2636', 'stroke-width': 1.8 }));
      } else {
        var attrs = geomAttrs(pv);
        attrs.fill = pv.fill || 'none';
        attrs.stroke = '#7e2636';
        attrs['stroke-width'] = 1.8;
        attrs['stroke-dasharray'] = pv.dash || undefined;
        g.appendChild(svgEl(pv.type, attrs));
      }
      if (pv.anchors) {
        for (var p = 0; p < pv.anchors.length; p++) {
          g.appendChild(svgEl('circle', { cx: fmt(pv.anchors[p].x), cy: fmt(pv.anchors[p].y), r: fmt(3 / S.zoom), fill: '#fff', stroke: '#7e2636', 'stroke-width': 1.2 }));
        }
      }
    }
  }

  function renderToolbar() {
    qa('[data-view]').forEach(function (b) {
      b.classList.toggle('active', b.getAttribute('data-view') === S.activeView);
    });
    qa('[data-tool]').forEach(function (b) {
      b.classList.toggle('active', b.getAttribute('data-tool') === S.tool);
    });
    if (S.refs.zoomLabel) S.refs.zoomLabel.textContent = Math.round(S.zoom * 100) + '%';
    if (S.refs.snap) S.refs.snap.checked = !!S.snap;
    if (S.refs.snapSize) S.refs.snapSize.value = String(S.snapSize);
    var nb = q('[data-act="nodes-toggle"]');
    if (nb) nb.classList.toggle('active', !!S.nodesMode);
    if (S.refs.hint) {
      var hints = {
        select: 'Select: click element to edit, drag to move (respects layer lock). Delete key removes it.',
        pan: 'Pan: drag canvas (or hold Space / middle mouse in any tool). Wheel to zoom.',
        pen: 'Pen: click to add anchors, drag for curve handles; click near first point or double-click/Enter to close; Escape for open path.',
        line: 'Line: drag to draw (Shift constrains angle).',
        rect: 'Rectangle: drag to draw.',
        ellipse: 'Ellipse: drag to draw.',
        stitch: 'Stitch: drag for a dashed seam line, or click vertices then double-click/Enter for a dashed polyline.',
        freehand: 'Freehand: drag to sketch a simplified editable polyline.',
        erase: 'Erase: click an element to delete it.'
      };
      S.refs.hint.textContent = (hints[S.tool] || 'Click to place stamp on the active layer.') +
        (S.snap ? ' [Snap ' + S.snapSize + ']' : '');
    }
  }

  function renderLayers() {
    if (!S.refs.layers) return;
    var view = S.doc.views[S.activeView];
    var layers = view ? view.layers : [];
    var html = '';
    for (var i = layers.length - 1; i >= 0; i--) {
      var l = layers[i];
      var active = l.id === S.activeLayerId;
      html += '<div class="vst-layer' + (active ? ' active' : '') + '" data-select-layer="' + esc(l.id) + '">' +
        '<div class="vst-layer-top">' +
          '<button type="button" class="vst-ico' + (l.visible !== false ? ' on' : '') + '" data-act="layer-vis" data-layer="' + esc(l.id) + '" title="Toggle visibility">' + (l.visible !== false ? '◉' : '○') + '</button>' +
          '<button type="button" class="vst-ico' + (l.locked ? ' on' : '') + '" data-act="layer-lock" data-layer="' + esc(l.id) + '" title="Toggle lock">' + (l.locked ? '🔒' : '🔓') + '</button>' +
          '<span class="vst-layer-name" title="' + esc(l.name) + '">' + esc(l.name) + '</span>' +
          '<span class="ff-small mono">' + l.elements.length + '</span>' +
        '</div>' +
        '<div class="vst-inline">' +
          '<input type="range" min="0" max="1" step="0.05" value="' + fmt(l.opacity) + '" data-layer-opacity="' + esc(l.id) + '" style="flex:1;min-width:70px" title="Layer opacity">' +
          '<span class="ff-small mono">' + Math.round(l.opacity * 100) + '%</span>' +
        '</div>' +
        '<div class="vst-inline" style="gap:3px">' +
          '<button type="button" class="vst-ico" data-act="layer-rename" data-layer="' + esc(l.id) + '" title="Rename layer">✎</button>' +
          '<button type="button" class="vst-ico" data-act="layer-up" data-layer="' + esc(l.id) + '" title="Move layer up">↑</button>' +
          '<button type="button" class="vst-ico" data-act="layer-down" data-layer="' + esc(l.id) + '" title="Move layer down">↓</button>' +
          '<button type="button" class="vst-ico" data-act="layer-del" data-layer="' + esc(l.id) + '" title="Delete layer">✕</button>' +
        '</div>' +
      '</div>';
    }
    S.refs.layers.innerHTML = html;
  }

  function renderPalette() {
    if (!S.refs.palette) return;
    var pal = S.doc.palette || DEFAULT_PALETTE;
    var html = '';
    for (var i = 0; i < Math.min(pal.length, 6); i++) {
      html += '<input type="color" value="' + esc(safeHex(pal[i], '#888888')) + '" data-pal="' + i + '" title="Palette color ' + (i + 1) + '">';
    }
    S.refs.palette.innerHTML = html;
  }

  function renderStatus() {
    if (S.refs.status) {
      S.refs.status.textContent = S.dirty ? 'Unsaved edits' : (S.design && S.design.id ? 'Saved · ' + S.design.name : 'Draft');
      S.refs.status.className = 'ff-badge ' + (S.dirty ? 'warn' : 'ok');
    }
    if (S.refs.selTag) {
      var sel = selectedElement();
      S.refs.selTag.textContent = sel ? sel.element.name : 'None';
    }
  }

  function renderInspector() {
    if (!S.refs.props) return;
    var sel = selectedElement();
    if (!sel) {
      S.refs.props.innerHTML = '<div class="ff-empty">Select an element on the canvas to edit its properties. Anchor handles appear on paths and polylines when <b>Nodes</b> is active.</div>';
      renderStatus();
      return;
    }
    var el = sel.element;
    var dashOpts = [['', 'Solid'], ['6 4', 'Stitch — 6 4'], ['2 3', 'Fine stitch — 2 3'], ['1 2', 'Micro stitch — 1 2']];
    var patOpts = PATTERNS.map(function (p) { return [p, p === 'none' ? 'None' : p.charAt(0).toUpperCase() + p.slice(1)]; });
    function opts(list, cur) {
      return list.map(function (o) {
        return '<option value="' + esc(o[0]) + '"' + (cur === o[0] ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
      }).join('');
    }
    var html = '';
    html += '<div class="vst-field"><label>Element name</label><input type="text" data-prop="name" value="' + esc(el.name) + '" maxlength="120"></div>';
    html += '<div class="vst-section"><div class="ff-h3" style="margin:0 0 6px">Fill</div>';
    html += '<div class="vst-field"><div class="vst-colorrow">' +
      '<input type="color" data-prop="fill" value="' + esc(safeHex(el.fill, '#c9b48f')) + '">' +
      '<input type="text" data-prop="fillHex" value="' + esc(el.fill) + '" placeholder="#rrggbb or none">' +
      '<button type="button" class="ff-btn ghost sm' + (el.fill === 'none' ? ' active' : '') + '" data-act="fill-none">None</button>' +
      '</div></div>';
    html += '<div class="vst-field"><label>Fill opacity <span class="mono" data-val="fill_opacity">' + Math.round(el.fill_opacity * 100) + '%</span></label>' +
      '<input type="range" min="0" max="1" step="0.05" value="' + fmt(el.fill_opacity) + '" data-prop="fill_opacity"></div>';
    html += '<div class="vst-field"><label>Pattern fill</label><select data-prop="pattern">' + opts(patOpts, el.pattern) + '</select></div>';
    html += '</div>';
    html += '<div class="vst-section"><div class="ff-h3" style="margin:0 0 6px">Stroke</div>';
    html += '<div class="vst-field"><div class="vst-colorrow">' +
      '<input type="color" data-prop="stroke" value="' + esc(safeHex(el.stroke, '#2b2623')) + '">' +
      '<input type="text" data-prop="strokeHex" value="' + esc(el.stroke) + '" placeholder="#rrggbb or none">' +
      '<button type="button" class="ff-btn ghost sm' + (el.stroke === 'none' ? ' active' : '') + '" data-act="stroke-none">None</button>' +
      '</div></div>';
    html += '<div class="vst-grid2">' +
      '<div class="vst-field"><label>Stroke width</label><input type="number" min="0" max="40" step="0.5" value="' + fmt(el.stroke_width) + '" data-prop="stroke_width"></div>' +
      '<div class="vst-field"><label>Dash preset</label><select data-prop="stroke_dash">' + opts(dashOpts, el.stroke_dash) + '</select></div>' +
      '</div>';
    html += '<div class="vst-field"><label>Element opacity <span class="mono" data-val="opacity">' + Math.round(el.opacity * 100) + '%</span></label>' +
      '<input type="range" min="0" max="1" step="0.05" value="' + fmt(el.opacity) + '" data-prop="opacity"></div>';
    html += '</div>';

    html += '<div class="vst-section"><div class="ff-h3" style="margin:0 0 6px">Geometry</div>';
    var geomFields = {
      rect: [['x', 'X'], ['y', 'Y'], ['width', 'Width'], ['height', 'Height'], ['rx', 'Corner radius']],
      circle: [['cx', 'Center X'], ['cy', 'Center Y'], ['r', 'Radius']],
      ellipse: [['cx', 'Center X'], ['cy', 'Center Y'], ['rx', 'Radius X'], ['ry', 'Radius Y']],
      line: [['x1', 'X1'], ['y1', 'Y1'], ['x2', 'X2'], ['y2', 'Y2']]
    }[el.type];
    if (geomFields) {
      html += '<div class="vst-grid2">';
      for (var g = 0; g < geomFields.length; g++) {
        var key = geomFields[g][0];
        html += '<div class="vst-field"><label>' + esc(geomFields[g][1]) + '</label><input type="number" step="1" value="' + fmt(el[key] != null ? el[key] : 0) + '" data-geom="' + key + '"></div>';
      }
      html += '</div>';
    } else {
      var cnt = el.type === 'path' ? flattenAnchors(parsePathD(el.d).subpaths).length : parsePoints(el.points).length;
      html += '<div class="vst-small" style="margin-bottom:6px">' + cnt + ' anchor node' + (cnt === 1 ? '' : 's') + '. Drag the square anchors and diamond Bezier handles directly on the canvas.' +
        (el.type === 'path' ? ' Canonical path: <span class="mono">' + esc(el.d.slice(0, 48)) + (el.d.length > 48 ? '…' : '') + '</span>' : '') + '</div>';
      html += '<button type="button" class="ff-btn ghost sm' + (S.nodesMode ? ' active' : '') + '" data-act="nodes-toggle">' + (S.nodesMode ? 'Hide' : 'Show') + ' Anchor Nodes</button>';
    }
    html += '</div>';
    html += '<div class="vst-section vst-inline">' +
      '<button type="button" class="ff-btn ghost sm" data-act="duplicate">Duplicate</button>' +
      '<button type="button" class="ff-btn ghost sm" data-act="forward">Forward</button>' +
      '<button type="button" class="ff-btn ghost sm" data-act="backward">Backward</button>' +
      '<button type="button" class="ff-btn danger sm" data-act="delete-el">Delete</button>' +
      '</div>';
    S.refs.props.innerHTML = html;
    renderStatus();
  }

  function renderAll() {
    if (!S.root || !S.refs.svg) return;
    renderToolbar();
    renderLayers();
    renderPalette();
    renderEditorSvg();
    renderInspector();
    renderStatus();
  }

  /* ------------------------------------------------------------------ *
   * UI event handlers                                                   *
   * ------------------------------------------------------------------ */
  function setTool(tool) {
    if (S.drawing) S.drawing = null;
    S.tool = tool;
    S.refs.svg.style.cursor = tool === 'pan' ? 'grab' : (tool === 'select' ? 'default' : 'crosshair');
    renderToolbar();
    renderOverlay(document.getElementById('vst-overlay') || svgEl('g'));
  }

  function onRootClick(e) {
    var t = e.target;
    var actEl = t.closest ? t.closest('[data-act]') : null;
    var toolEl = t.closest ? t.closest('[data-tool]') : null;
    var viewEl = t.closest ? t.closest('[data-view]') : null;
    var layerEl = t.closest ? t.closest('[data-select-layer]') : null;
    if (viewEl) { setView(viewEl.getAttribute('data-view')); return; }
    if (toolEl) { setTool(toolEl.getAttribute('data-tool')); return; }
    if (actEl) { handleAction(actEl.getAttribute('data-act'), actEl); return; }
    if (layerEl) {
      var id = layerEl.getAttribute('data-select-layer');
      if (S.activeLayerId !== id) {
        S.activeLayerId = id;
        S.selected = null;
        renderLayers();
        renderInspector();
      }
    }
  }

  function handleAction(act, btn) {
    var view = S.doc.views[S.activeView];
    var layer = activeLayer();
    var lid = btn && btn.getAttribute ? btn.getAttribute('data-layer') : null;
    var targetLayer = null;
    for (var i = 0; i < view.layers.length; i++) {
      if (view.layers[i].id === lid) { targetLayer = view.layers[i]; break; }
    }
    switch (act) {
      case 'undo': undo(); return;
      case 'redo': redo(); return;
      case 'zoom-in': zoomBy(1.2); return;
      case 'zoom-out': zoomBy(1 / 1.2); return;
      case 'zoom-fit': fitView(); return;
      case 'nodes-toggle': S.nodesMode = !S.nodesMode; renderToolbar(); renderEditorSvg(); return;
      case 'add-layer': {
        pushUndo();
        var nl = {
          id: uid('layer'), name: 'Layer ' + (view.layers.length + 1),
          visible: true, opacity: 1, locked: false, role: '', elements: []
        };
        view.layers.push(nl);
        S.activeLayerId = nl.id;
        renderAll();
        return;
      }
      case 'layer-vis': if (targetLayer) { pushUndo(); targetLayer.visible = targetLayer.visible === false; renderAll(); } return;
      case 'layer-lock': if (targetLayer) { pushUndo(); targetLayer.locked = !targetLayer.locked; renderAll(); } return;
      case 'layer-rename': if (targetLayer) renameLayer(targetLayer); return;
      case 'layer-up':
      case 'layer-down': {
        if (!targetLayer) return;
        var idx = view.layers.indexOf(targetLayer);
        var to = act === 'layer-up' ? idx + 1 : idx - 1;
        if (to < 0 || to >= view.layers.length) return;
        pushUndo();
        view.layers.splice(idx, 1);
        view.layers.splice(to, 0, targetLayer);
        renderAll();
        return;
      }
      case 'layer-del': {
        if (!targetLayer) return;
        if (view.layers.length <= 1) { toast('Cannot delete the last layer', 'error'); return; }
        pushUndo();
        view.layers.splice(view.layers.indexOf(targetLayer), 1);
        if (S.activeLayerId === targetLayer.id) S.activeLayerId = view.layers[0].id;
        if (S.selected && S.selected.layerId === targetLayer.id) S.selected = null;
        renderAll();
        return;
      }
      case 'fill-none':
      case 'stroke-none': {
        var sel0 = selectedElement();
        if (!sel0 || sel0.layer.locked) return;
        pushUndo();
        sel0.element[act === 'fill-none' ? 'fill' : 'stroke'] = 'none';
        if (act === 'fill-none') sel0.element.pattern = 'none';
        renderAll();
        return;
      }
      case 'duplicate': duplicateSelected(); return;
      case 'forward': reorderSelected(1); return;
      case 'backward': reorderSelected(-1); return;
      case 'delete-el': deleteSelected(); return;
      case 'save-current': saveCurrent().catch(function (err) { toast('Save failed: ' + err.message, 'error'); }); return;
      case 'save-as-new': promptSaveAsNew(); return;
      case 'export-svg': exportSvg(); return;
      case 'export-png': exportPng(); return;
      case 'export-pdf': exportPdf(); return;
      default: return;
    }
  }

  function renameLayer(layer) {
    modal({
      title: 'Rename Layer',
      html: '<div class="ff-field"><label class="ff-label">Layer name</label>' +
        '<input class="ff-input" id="vst-layer-name-input" value="' + esc(layer.name) + '" maxlength="120"></div>' +
        '<div class="ff-row"><button type="button" class="ff-btn primary" id="vst-layer-name-ok">Rename</button>' +
        '<button type="button" class="ff-btn ghost" data-close-modal="1">Cancel</button></div>',
      onMount: function (body) {
        var inp = body.querySelector('#vst-layer-name-input');
        if (inp) { inp.focus(); inp.select(); }
        var ok = body.querySelector('#vst-layer-name-ok');
        if (ok) ok.addEventListener('click', function () {
          var v = inp ? inp.value.trim() : '';
          if (v) {
            pushUndo();
            layer.name = v.slice(0, 120);
            renderAll();
          }
          closeModal();
        });
      }
    });
  }

  function onRootFocusIn(e) {
    if (e.target && (e.target.hasAttribute('data-prop') || e.target.hasAttribute('data-geom') || e.target.hasAttribute('data-layer-opacity') || e.target.hasAttribute('data-pal'))) {
      S._focusUndo = docJson();
    }
  }
  function onRootInput(e) {
    var t = e.target;
    if (!t) return;
    if (t.id === 'vst-ink') { S.ink = safeHex(t.value, '#2b2623'); return; }
    if (t.id === 'vst-fabric') { S.fabric = safeHex(t.value, '#c9b48f'); S.doc.palette[0] = S.fabric; renderPalette(); S.dirty = true; renderStatus(); return; }
    if (t.id === 'vst-snap') { S.snap = !!t.checked; renderToolbar(); return; }
    if (t.id === 'vst-snap-size') { S.snapSize = num(t.value, 10) === 5 ? 5 : 10; renderToolbar(); return; }
    var lop = t.getAttribute && t.getAttribute('data-layer-opacity');
    if (lop) {
      var view = S.doc.views[S.activeView];
      for (var i = 0; i < view.layers.length; i++) {
        if (view.layers[i].id === lop) {
          view.layers[i].opacity = clamp(num(t.value, 1), 0, 1);
          var sib = t.parentNode ? t.parentNode.querySelector('.mono') : null;
          if (sib) sib.textContent = Math.round(view.layers[i].opacity * 100) + '%';
          S.dirty = true;
          renderEditorSvg();
          renderStatus();
          break;
        }
      }
      return;
    }
    var pi = t.getAttribute && t.getAttribute('data-pal');
    if (pi !== null && pi !== undefined && pi !== '') {
      var idx = parseInt(pi, 10);
      if (idx >= 0 && idx < S.doc.palette.length) {
        S.doc.palette[idx] = safeHex(t.value, '#888888');
        S.dirty = true;
        renderEditorSvg();
        renderStatus();
      }
      return;
    }
    var prop = t.getAttribute && t.getAttribute('data-prop');
    var geom = t.getAttribute && t.getAttribute('data-geom');
    if (!prop && !geom) return;
    var sel = selectedElement();
    if (!sel || sel.layer.locked) return;
    var el = sel.element;
    if (geom) {
      el[geom] = round(clamp(num(t.value, 0), geom === 'width' || geom === 'height' || geom === 'r' || geom === 'rx' || geom === 'ry' ? 0 : -2000, 5000));
    } else if (prop === 'name') {
      el.name = String(t.value || '').slice(0, 120);
    } else if (prop === 'fill' || prop === 'stroke') {
      el[prop] = safeHex(t.value, '#888888');
      var hexField = q('[data-prop="' + prop + 'Hex"]');
      if (hexField) hexField.value = el[prop];
      if (prop === 'fill' && el.pattern === 'none') el.pattern = 'none';
    } else if (prop === 'fillHex' || prop === 'strokeHex') {
      var isNone = String(t.value).trim().toLowerCase() === 'none';
      var key = prop === 'fillHex' ? 'fill' : 'stroke';
      var val = isNone ? 'none' : safeHex(t.value, el[key] === 'none' ? '#888888' : el[key]);
      if (val) {
        el[key] = val;
        var col = q('[data-prop="' + key + '"]');
        if (col && val !== 'none') col.value = val;
      }
    } else if (prop === 'opacity' || prop === 'fill_opacity') {
      el[prop] = round(clamp(num(t.value, 1), 0, 1));
      var lbl = q('[data-val="' + prop + '"]');
      if (lbl) lbl.textContent = Math.round(el[prop] * 100) + '%';
    } else if (prop === 'stroke_width') {
      el.stroke_width = round(clamp(num(t.value, 1), 0, 40));
    } else if (prop === 'stroke_dash') {
      el.stroke_dash = DASH_PRESETS.indexOf(t.value) >= 0 ? t.value : '';
    } else if (prop === 'pattern') {
      el.pattern = PATTERNS.indexOf(t.value) >= 0 ? t.value : 'none';
    }
    S.dirty = true;
    renderEditorSvg();
    renderStatus();
  }
  function onRootChange(e) {
    var t = e.target;
    if (!t) return;
    if (S._focusUndo) {
      commitUndo(S._focusUndo);
      S._focusUndo = null;
    }
    if (t.hasAttribute && (t.hasAttribute('data-prop') || t.hasAttribute('data-geom'))) {
      var sel = selectedElement();
      if (sel) {
        if (S.refs.selTag) S.refs.selTag.textContent = sel.element.name;
        if (t.getAttribute('data-prop') === 'stroke_dash' || t.getAttribute('data-prop') === 'pattern' || t.getAttribute('data-prop') === 'fillHex' || t.getAttribute('data-prop') === 'strokeHex') {
          renderInspector();
        }
      }
    }
  }

  function zoomBy(factor) {
    S.zoom = clamp(S.zoom * factor, 0.25, 4);
    renderToolbar();
    renderEditorSvg();
  }
  function fitView() {
    S.zoom = 1; S.panX = 0; S.panY = 0;
    renderToolbar();
    renderEditorSvg();
  }
  function snapVal(v) {
    return S.snap ? Math.round(v / S.snapSize) * S.snapSize : round(v);
  }
  function svgPointFromEvent(e) {
    var svg = S.refs.svg;
    var r = svg.getBoundingClientRect();
    var w = r.width || VIEW_W, h = r.height || VIEW_H;
    var fit = Math.min(w / VIEW_W, h / VIEW_H);
    var ox = (w - VIEW_W * fit) / 2, oy = (h - VIEW_H * fit) / 2;
    var sx = (e.clientX - r.left - ox) / fit;
    var sy = (e.clientY - r.top - oy) / fit;
    return {
      x: (sx - S.panX) / S.zoom,
      y: (sy - S.panY) / S.zoom,
      sx: sx, sy: sy
    };
  }

  /* ------------------------------------------------------------------ *
   * Pointer interactions                                                *
   * ------------------------------------------------------------------ */
  function capturePointer(e) {
    try { if (S.refs.svg.setPointerCapture) S.refs.svg.setPointerCapture(e.pointerId); } catch (err) {}
  }
  function releasePointer(e) {
    try { if (S.refs.svg.releasePointerCapture && e && e.pointerId != null) S.refs.svg.releasePointerCapture(e.pointerId); } catch (err) {}
  }
  function fitScale() {
    var r = S.refs.svg.getBoundingClientRect();
    return Math.min((r.width || VIEW_W) / VIEW_W, (r.height || VIEW_H) / VIEW_H) || 1;
  }
  function translateElement(el, dx, dy, base) {
    var b = base || el;
    if (el.type === 'path') {
      var subs = parsePathD(b.d).subpaths;
      for (var s = 0; s < subs.length; s++) {
        for (var i = 0; i < subs[s].nodes.length; i++) {
          var n = subs[s].nodes[i];
          n.x = round(n.x + dx); n.y = round(n.y + dy);
          if (n.in) { n.in[0] = round(n.in[0] + dx); n.in[1] = round(n.in[1] + dy); }
          if (n.out) { n.out[0] = round(n.out[0] + dx); n.out[1] = round(n.out[1] + dy); }
        }
      }
      el.d = dFromSubpaths(subs);
    } else if (el.type === 'polyline') {
      el.points = pointsFromNodes(nodesFromPoints(b.points).map(function (n) {
        return { x: n.x + dx, y: n.y + dy, in: null, out: null };
      }));
    } else {
      var pairs = {
        rect: ['x', 'y'], circle: ['cx', 'cy'], ellipse: ['cx', 'cy'], line: ['x1', 'y1']
      }[el.type] || [];
      for (var k = 0; k < pairs.length; k++) el[pairs[k]] = round(num(b[pairs[k]], 0) + (k === 0 ? dx : dy));
    }
  }
  function elementGeometrySnapshot(el) {
    return normalizeElement(el);
  }
  function hitElement(target) {
    var g = target && target.closest ? target.closest('[data-el-id]') : null;
    if (!g) return null;
    return findElement(g.getAttribute('data-layer-id'), g.getAttribute('data-el-id'));
  }
  function selectedHandle(target) {
    var h = target && target.closest ? target.closest('[data-handle]') : null;
    if (!h) return null;
    return { type: h.getAttribute('data-handle'), hi: parseInt(h.getAttribute('data-hi'), 10) };
  }

  function simplifyPoints(pts, minDist) {
    if (pts.length < 3) return pts;
    var md = minDist || 3.5;
    var out = [pts[0]];
    for (var i = 1; i < pts.length - 1; i++) {
      var last = out[out.length - 1];
      if (Math.hypot(pts[i].x - last.x, pts[i].y - last.y) >= md) out.push(pts[i]);
    }
    out.push(pts[pts.length - 1]);
    return out;
  }

  function onSvgPointerDown(e) {
    if (e.button === 2) return;
    var p = svgPointFromEvent(e);
    var isPan = e.button === 1 || S.spaceDown || S.tool === 'pan';
    if (isPan) {
      S.interaction = {
        mode: 'pan', before: docJson(),
        startClient: [e.clientX, e.clientY], startPan: [S.panX, S.panY]
      };
      capturePointer(e);
      e.preventDefault();
      return;
    }
    if (S.tool === 'erase') {
      var eh = hitElement(e.target);
      if (eh && !eh.layer.locked) {
        pushUndo();
        eh.layer.elements.splice(eh.index, 1);
        if (S.selected && S.selected.elementId === eh.element.id) S.selected = null;
        renderAll();
      } else if (eh) toast('Layer is locked', 'warn');
      return;
    }
    if (S.tool.indexOf('stamp-') === 0) {
      placeStamp(S.tool, snapVal(p.x), snapVal(p.y));
      return;
    }
    if (S.tool === 'pen') {
      var pt = { x: round(snapVal(p.x)), y: round(snapVal(p.y)), in: null, out: null };
      if (!S.drawing || S.drawing.tool !== 'pen') {
        S.drawing = { tool: 'pen', anchors: [pt], down: [p.x, p.y], dragging: false, startClient: [e.clientX, e.clientY] };
      } else {
        var first = S.drawing.anchors[0];
        if (S.drawing.anchors.length >= 2 && Math.hypot(pt.x - first.x, pt.y - first.y) < 9) {
          finishPen(true); return;
        }
        S.drawing.down = [p.x, p.y];
        S.drawing.dragging = false;
        S.drawing.startClient = [e.clientX, e.clientY];
      }
      updateDrawingPreview();
      capturePointer(e);
      return;
    }
    if (S.tool === 'stitch') {
      var sp = { x: round(snapVal(p.x)), y: round(snapVal(p.y)) };
      if (!S.drawing || S.drawing.tool !== 'stitch') {
        S.drawing = { tool: 'stitch', points: [sp], down: [p.x, p.y], startClient: [e.clientX, e.clientY], dragged: false };
      } else {
        S.drawing.down = [p.x, p.y];
        S.drawing.startClient = [e.clientX, e.clientY];
        S.drawing.dragged = false;
      }
      updateDrawingPreview();
      capturePointer(e);
      return;
    }
    if (S.tool === 'freehand') {
      S.drawing = { tool: 'freehand', points: [{ x: round(p.x), y: round(p.y) }] };
      updateDrawingPreview();
      capturePointer(e);
      return;
    }
    if (S.tool === 'line' || S.tool === 'rect' || S.tool === 'ellipse') {
      S.drawing = { tool: S.tool, start: [snapVal(p.x), snapVal(p.y)], current: [snapVal(p.x), snapVal(p.y)] };
      updateDrawingPreview();
      capturePointer(e);
      return;
    }
    // Select tool
    var handle = selectedHandle(e.target);
    if (handle && S.selected && S.nodesMode) {
      var selNode = selectedElement();
      if (!selNode || selNode.layer.locked) return;
      S.interaction = {
        mode: 'anchor', before: docJson(), handle: handle.type, hi: handle.hi,
        start: [p.x, p.y], layerId: selNode.layer.id, elementId: selNode.element.id,
        orig: elementGeometrySnapshot(selNode.element)
      };
      capturePointer(e);
      return;
    }
    var hit = hitElement(e.target);
    if (hit) {
      S.selected = { layerId: hit.layer.id, elementId: hit.element.id };
      renderEditorSvg();
      renderInspector();
      if (hit.layer.locked) { toast('Layer "' + hit.layer.name + '" is locked', 'info'); return; }
      var ids = [hit.element.id];
      if (hit.element.group) {
        for (var i = 0; i < hit.layer.elements.length; i++) {
          var sib = hit.layer.elements[i];
          if (sib.group === hit.element.group && sib.id !== hit.element.id) ids.push(sib.id);
        }
      }
      var origs = {};
      for (var j = 0; j < ids.length; j++) {
        var found = findElement(hit.layer.id, ids[j]);
        if (found) origs[ids[j]] = elementGeometrySnapshot(found.element);
      }
      S.interaction = {
        mode: 'move', before: docJson(), start: [p.x, p.y], layerId: hit.layer.id,
        origs: origs
      };
      capturePointer(e);
    } else {
      S.selected = null;
      renderEditorSvg();
      renderInspector();
    }
  }

  function onSvgPointerMove(e) {
    var p = svgPointFromEvent(e);
    var act = S.interaction;
    if (act) {
      if (act.mode === 'pan') {
        var sc = fitScale();
        S.panX = act.startPan[0] + (e.clientX - act.startClient[0]) / sc;
        S.panY = act.startPan[1] + (e.clientY - act.startClient[1]) / sc;
        renderEditorSvg();
      } else if (act.mode === 'move') {
        var dx = p.x - act.start[0], dy = p.y - act.start[1];
        if (S.snap) { dx = Math.round(dx / S.snapSize) * S.snapSize; dy = Math.round(dy / S.snapSize) * S.snapSize; }
        for (var id in act.origs) {
          if (act.origs.hasOwnProperty(id)) {
            var found = findElement(act.layerId, id);
            if (found) translateElement(found.element, dx, dy, act.origs[id]);
          }
        }
        S.dirty = true;
        renderEditorSvg();
      } else if (act.mode === 'anchor') {
        var dxa = p.x - act.start[0], dya = p.y - act.start[1];
        if (S.snap) { dxa = Math.round(dxa / S.snapSize) * S.snapSize; dya = Math.round(dya / S.snapSize) * S.snapSize; }
        var foundA = findElement(act.layerId, act.elementId);
        if (foundA) {
          var el = foundA.element, orig = act.orig, anchors;
          if (el.type === 'path') {
            var subs = parsePathD(orig.d).subpaths;
            anchors = flattenAnchors(subs);
          } else {
            anchors = nodesFromPoints(orig.points).map(function (n, i) { return { sp: 0, ni: i, node: n }; });
          }
          var target = anchors[act.hi];
          if (target) {
            var n2 = target.node;
            if (act.handle === 'anchor') {
              n2.x = round(n2.x + dxa); n2.y = round(n2.y + dya);
              if (n2.in) { n2.in[0] = round(n2.in[0] + dxa); n2.in[1] = round(n2.in[1] + dya); }
              if (n2.out) { n2.out[0] = round(n2.out[0] + dxa); n2.out[1] = round(n2.out[1] + dya); }
            } else if (act.handle === 'in' && n2.in) {
              n2.in = [round(n2.in[0] + dxa), round(n2.in[1] + dya)];
            } else if (act.handle === 'out' && n2.out) {
              n2.out = [round(n2.out[0] + dxa), round(n2.out[1] + dya)];
            }
            if (el.type === 'path') el.d = dFromSubpaths(subs);
            else el.points = pointsFromNodes(anchors.map(function (a) { return a.node; }));
            S.dirty = true;
            renderEditorSvg();
          }
        }
      }
      return;
    }
    var d = S.drawing;
    if (!d) return;
    if (d.tool === 'pen') {
      var dist = Math.hypot(p.x - d.down[0], p.y - d.down[1]);
      if (dist > 6 && d.anchors.length) {
        d.dragging = true;
        var last = d.anchors[d.anchors.length - 1];
        last.out = [round((last.x + snapVal(p.x)) / 2), round((last.y + snapVal(p.y)) / 2)];
      }
      updateDrawingPreview();
    } else if (d.tool === 'stitch') {
      var sdist = Math.hypot(p.x - d.down[0], p.y - d.down[1]);
      if (sdist > 8) {
        d.dragged = true;
        d.current = [snapVal(p.x), snapVal(p.y)];
      }
      updateDrawingPreview();
    } else if (d.tool === 'freehand') {
      d.points.push({ x: round(p.x), y: round(p.y) });
      updateDrawingPreview();
    } else if (d.start) {
      var cx = snapVal(p.x), cy = snapVal(p.y);
      if (e.shiftKey && d.tool !== 'rect') {
        var ax = Math.abs(cx - d.start[0]), ay = Math.abs(cy - d.start[1]);
        if (ax > ay) cy = d.start[1]; else cx = d.start[0];
      }
      d.current = [cx, cy];
      updateDrawingPreview();
    }
  }

  function onSvgPointerUp(e) {
    releasePointer(e);
    var act = S.interaction;
    if (act) {
      S.interaction = null;
      if (act.mode !== 'pan') {
        commitUndo(act.before);
        renderAll();
      }
      return;
    }
    var d = S.drawing;
    if (!d) return;
    if (d.tool === 'pen') {
      if (!d.dragging) {
        var pt = { x: round(snapVal(svgPointFromEvent(e).x)), y: round(snapVal(svgPointFromEvent(e).y)), in: null, out: null };
        d.anchors.push(pt);
        updateDrawingPreview();
      }
      return;
    }
    if (d.tool === 'stitch') {
      if (d.dragged) {
        var st = d.points[d.points.length - 1];
        var en = { x: snapVal(svgPointFromEvent(e).x), y: snapVal(svgPointFromEvent(e).y) };
        S.drawing = null;
        addElement({ id: uid('stitch'), type: 'line', name: 'Stitch seam',
          x1: st.x, y1: st.y, x2: en.x, y2: en.y,
          fill: 'none', stroke: S.ink, stroke_width: 1.2, stroke_dash: '6 4' });
      } else {
        updateDrawingPreview();
      }
      return;
    }
    if (d.tool === 'freehand') {
      var pts = simplifyPoints(d.points, 3.5);
      S.drawing = null;
      if (pts.length >= 2) {
        addElement({ id: uid('free'), type: 'polyline', name: 'Freehand line',
          points: pointsFromNodes(pts), fill: 'none', stroke: S.ink, stroke_width: 1.8 });
      } else renderEditorSvg();
      return;
    }
    if (d.start) {
      var a = d.start, b = d.current || a;
      S.drawing = null;
      var common = { fill: 'none', stroke: S.ink, stroke_width: 1.8 };
      if (d.tool === 'line') {
        if (Math.hypot(b[0] - a[0], b[1] - a[1]) < 2) { renderEditorSvg(); return; }
        addElement(Object.assign({ id: uid('line'), type: 'line', name: 'Line', x1: a[0], y1: a[1], x2: b[0], y2: b[1] }, common));
      } else if (d.tool === 'rect') {
        var w = Math.abs(b[0] - a[0]), h = Math.abs(b[1] - a[1]);
        if (w < 2 || h < 2) { renderEditorSvg(); return; }
        addElement(Object.assign({ id: uid('rect'), type: 'rect', name: 'Rectangle',
          x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), width: w, height: h,
          fill: S.fabric, stroke: S.ink, stroke_width: 1.6 }));
      } else if (d.tool === 'ellipse') {
        var rx = Math.abs(b[0] - a[0]) / 2, ry = Math.abs(b[1] - a[1]) / 2;
        if (rx < 1 || ry < 1) { renderEditorSvg(); return; }
        addElement(Object.assign({ id: uid('ellipse'), type: 'ellipse', name: 'Ellipse',
          cx: (a[0] + b[0]) / 2, cy: (a[1] + b[1]) / 2, rx: rx, ry: ry,
          fill: S.fabric, stroke: S.ink, stroke_width: 1.6 }));
      }
    }
  }

  function updateDrawingPreview() {
    var d = S.drawing;
    var pv = null;
    if (d && d.tool === 'pen') {
      var nodes = d.anchors;
      pv = { type: 'path', d: dFromNodes(nodes, false), anchors: nodes };
    } else if (d && d.tool === 'stitch') {
      if (d.dragged) {
        pv = { type: 'line', x1: d.points[0].x, y1: d.points[0].y, x2: d.current[0], y2: d.current[1], dash: '6 4' };
      } else {
        var pts = d.points.slice();
        if (pts.length === 1) pts.push({ x: pts[0].x + 0.01, y: pts[0].y + 0.01 });
        pv = { type: 'polyline', points: pointsFromNodes(pts), dash: '6 4' };
      }
    } else if (d && d.tool === 'freehand') {
      pv = { type: 'polyline', points: pointsFromNodes(d.points) };
    } else if (d && d.start) {
      var a = d.start, b = d.current || a;
      if (d.tool === 'line') pv = { type: 'line', x1: a[0], y1: a[1], x2: b[0], y2: b[1], dash: '6 4' };
      else if (d.tool === 'rect') pv = { type: 'rect', x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), width: Math.abs(b[0] - a[0]), height: Math.abs(b[1] - a[1]), fill: 'none' };
      else if (d.tool === 'ellipse') pv = { type: 'ellipse', cx: (a[0] + b[0]) / 2, cy: (a[1] + b[1]) / 2, rx: Math.abs(b[0] - a[0]) / 2, ry: Math.abs(b[1] - a[1]) / 2, fill: 'none' };
    }
    if (d) d.preview = pv;
    renderEditorSvg();
  }

  function finishPen(close) {
    var d = S.drawing;
    S.drawing = null;
    if (!d || !d.anchors || d.anchors.length < 2) { renderEditorSvg(); return; }
    if (close && d.anchors.length > 2 &&
        Math.hypot(d.anchors[0].x - d.anchors[d.anchors.length - 1].x, d.anchors[0].y - d.anchors[d.anchors.length - 1].y) < 2) {
      d.anchors.pop();
    }
    addElement({ id: uid('path'), type: 'path', name: 'Bezier path',
      d: dFromNodes(d.anchors, !!close), fill: close ? S.fabric : 'none',
      stroke: S.ink, stroke_width: 1.8 });
    setTool('select');
  }
  function finishStitchPolyline() {
    var d = S.drawing;
    S.drawing = null;
    if (!d || !d.points || d.points.length < 2) { renderEditorSvg(); return; }
    addElement({ id: uid('stitch'), type: 'polyline', name: 'Stitch polyline',
      points: pointsFromNodes(d.points), fill: 'none', stroke: S.ink, stroke_width: 1.2, stroke_dash: '6 4' });
    setTool('select');
  }

  function onSvgDblClick(e) {
    e.preventDefault();
    if (S.drawing && S.drawing.tool === 'pen') finishPen(true);
    else if (S.drawing && S.drawing.tool === 'stitch') finishStitchPolyline();
  }
  function onSvgWheel(e) {
    e.preventDefault();
    var p = svgPointFromEvent(e);
    var factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
    var nz = clamp(S.zoom * factor, 0.25, 4);
    S.panX = p.sx - nz * p.x;
    S.panY = p.sy - nz * p.y;
    S.zoom = nz;
    renderToolbar();
    renderEditorSvg();
  }
  function onKeyDown(e) {
    var ws = document.getElementById('ws-vector');
    if (ws && ws.offsetParent === null && !ws.classList.contains('active')) return;
    if (FF.state && FF.state.get && FF.state.get('view') && FF.state.get('view') !== 'vector') return;
    var mr = document.getElementById('ff-modal-root');
    if (mr && !mr.classList.contains('hidden')) return;
    var t = e.target;
    var inField = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
    if (inField) return;
    if (e.code === 'Space') {
      S.spaceDown = true;
      if (S.refs.svg) S.refs.svg.style.cursor = 'grab';
      e.preventDefault();
      return;
    }
    var mod = e.ctrlKey || e.metaKey;
    if (mod && String(e.key).toLowerCase() === 'z') {
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
      return;
    }
    if (mod && String(e.key).toLowerCase() === 'y') { e.preventDefault(); redo(); return; }
    if (mod && String(e.key).toLowerCase() === 'd') { e.preventDefault(); duplicateSelected(); return; }
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); deleteSelected(); return; }
    if (e.key === 'Escape') {
      if (S.drawing) { S.drawing = null; renderEditorSvg(); toast('Drawing cancelled', 'info'); }
      else { S.selected = null; renderEditorSvg(); renderInspector(); }
      return;
    }
    if (e.key === 'Enter') {
      if (S.drawing && S.drawing.tool === 'pen') finishPen(false);
      else if (S.drawing && S.drawing.tool === 'stitch') finishStitchPolyline();
    }
  }
  function onKeyUp(e) {
    if (e.code === 'Space') {
      S.spaceDown = false;
      if (S.refs.svg) S.refs.svg.style.cursor = S.tool === 'pan' ? 'grab' : (S.tool === 'select' ? 'default' : 'crosshair');
    }
  }

  /* ------------------------------------------------------------------ *
   * Element & stamp operations                                          *
   * ------------------------------------------------------------------ */
  function addElement(raw) {
    if (!raw || !raw.id) raw.id = uid('el');
    pushUndo();
    var layer = activeLayer();
    if (!layer) return null;
    if (layer.locked) { toast('Active layer is locked', 'warn'); return null; }
    var el = normalizeElement(raw);
    layer.elements.push(el);
    S.selected = { layerId: layer.id, elementId: el.id };
    renderAll();
    return el;
  }
  function deleteSelected() {
    var sel = selectedElement();
    if (!sel) return;
    if (sel.layer.locked) { toast('Layer is locked', 'warn'); return; }
    pushUndo();
    sel.layer.elements.splice(sel.index, 1);
    S.selected = null;
    renderAll();
  }
  function duplicateSelected() {
    var sel = selectedElement();
    if (!sel) return;
    pushUndo();
    var copy = normalizeElement(clone(sel.element));
    copy.id = uid('el');
    copy.name = (copy.name || 'Element') + ' copy';
    copy.group = undefined;
    translateElement(copy, 10, 10, copy);
    sel.layer.elements.splice(sel.index + 1, 0, copy);
    S.selected = { layerId: sel.layer.id, elementId: copy.id };
    renderAll();
  }
  function reorderSelected(dir) {
    var sel = selectedElement();
    if (!sel) return;
    var to = sel.index + dir;
    if (to < 0 || to >= sel.layer.elements.length) return;
    pushUndo();
    sel.layer.elements.splice(sel.index, 1);
    sel.layer.elements.splice(to, 0, sel.element);
    renderAll();
  }

  function makeStamp(kind, x, y) {
    var ink = S.ink || '#2b2623';
    var fab = S.fabric || '#c9b48f';
    var pal = S.doc.palette && S.doc.palette.length ? S.doc.palette : DEFAULT_PALETTE;
    var acc = safeHex(pal[2], '#8c1d2f');
    var gid = uid('grp');
    var out = [];
    function item(type, name, extra) {
      var o = { id: uid('st'), type: type, name: name, group: gid, visible: true, locked: false,
        opacity: 1, fill_opacity: 1, fill: 'none', stroke: ink, stroke_width: 1.3, stroke_dash: '', pattern: 'none' };
      for (var k in extra) o[k] = extra[k];
      out.push(normalizeElement(o));
    }
    if (kind === 'stamp-button') {
      item('circle', 'Button rim', { cx: x, cy: y, r: 6.5, fill: fab, stroke_width: 1.4 });
      var holes = [[-2.2, -2.2], [2.2, -2.2], [-2.2, 2.2], [2.2, 2.2]];
      for (var h = 0; h < holes.length; h++) {
        item('circle', 'Button hole ' + (h + 1), { cx: x + holes[h][0], cy: y + holes[h][1], r: 1.1, fill: ink, stroke: 'none' });
      }
    } else if (kind === 'stamp-zipper') {
      item('line', 'Zipper tape left', { x1: x - 6, y1: y - 42, x2: x - 6, y2: y + 42, stroke_width: 1.2 });
      item('line', 'Zipper tape right', { x1: x + 6, y1: y - 42, x2: x + 6, y2: y + 42, stroke_width: 1.2 });
      var teeth = '';
      for (var t = -38; t <= 38; t += 5) {
        teeth += fmt(x - 5) + ',' + fmt(y + t) + ' ' + fmt(x + 5) + ',' + fmt(y + t + 2.5) + ' ';
      }
      item('polyline', 'Zipper teeth', { points: teeth.trim(), stroke: ink, stroke_width: 1.1 });
      item('rect', 'Zipper pull', { x: x - 3.5, y: y - 48, width: 7, height: 11, rx: 2, fill: acc, stroke_width: 1.1 });
    } else if (kind === 'stamp-welt') {
      item('rect', 'Welt pocket opening', { x: x - 36, y: y - 7, width: 72, height: 14, rx: 1, fill: fab, stroke_width: 1.4 });
      item('line', 'Welt lip', { x1: x - 36, y1: y, x2: x + 36, y2: y, stroke_width: 1.2 });
      item('line', 'Welt bar tack left', { x1: x - 36, y1: y - 7, x2: x - 36, y2: y + 7, stroke_width: 2 });
      item('line', 'Welt bar tack right', { x1: x + 36, y1: y - 7, x2: x + 36, y2: y + 7, stroke_width: 2 });
      item('polyline', 'Welt topstitch', { points: fmt(x - 33) + ',' + fmt(y - 10) + ' ' + fmt(x + 33) + ',' + fmt(y - 10), stroke: acc, stroke_width: 1, stroke_dash: '2 3' });
    } else if (kind === 'stamp-patch') {
      item('path', 'Patch pocket body', { d: 'M ' + fmt(x - 30) + ' ' + fmt(y - 26) + ' L ' + fmt(x + 30) + ' ' + fmt(y - 26) + ' L ' + fmt(x + 30) + ' ' + fmt(y + 28) + ' L ' + fmt(x) + ' ' + fmt(y + 34) + ' L ' + fmt(x - 30) + ' ' + fmt(y + 28) + ' Z', fill: fab, stroke_width: 1.5 });
      item('polyline', 'Patch pocket topstitch', { points: fmt(x - 26) + ',' + fmt(y - 22) + ' ' + fmt(x + 26) + ',' + fmt(y - 22) + ' ' + fmt(x + 26) + ',' + fmt(y + 24) + ' ' + fmt(x) + ',' + fmt(y + 29) + ' ' + fmt(x - 26) + ',' + fmt(y + 24) + ' ' + fmt(x - 26) + ',' + fmt(y - 22), stroke: acc, stroke_width: 1, stroke_dash: '2 3' });
      item('line', 'Patch pocket hem fold', { x1: x - 30, y1: y - 18, x2: x + 30, y2: y - 18, stroke_width: 0.9 });
    } else if (kind === 'stamp-collar') {
      item('path', 'Collar left wing', { d: 'M ' + fmt(x) + ' ' + fmt(y - 12) + ' C ' + fmt(x - 20) + ' ' + fmt(y - 24) + ' ' + fmt(x - 44) + ' ' + fmt(y - 10) + ' ' + fmt(x - 48) + ' ' + fmt(y + 12) + ' L ' + fmt(x - 14) + ' ' + fmt(y + 22) + ' Z', fill: fab, stroke_width: 1.5 });
      item('path', 'Collar right wing', { d: 'M ' + fmt(x) + ' ' + fmt(y - 12) + ' C ' + fmt(x + 20) + ' ' + fmt(y - 24) + ' ' + fmt(x + 44) + ' ' + fmt(y - 10) + ' ' + fmt(x + 48) + ' ' + fmt(y + 12) + ' L ' + fmt(x + 14) + ' ' + fmt(y + 22) + ' Z', fill: fab, stroke_width: 1.5 });
      item('line', 'Collar center front', { x1: x, y1: y - 12, x2: x, y2: y + 42, stroke_width: 1.1, stroke_dash: '6 4' });
    } else if (kind === 'stamp-dart') {
      item('polyline', 'Dart', { points: fmt(x - 14) + ',' + fmt(y - 22) + ' ' + fmt(x) + ',' + fmt(y + 24) + ' ' + fmt(x + 14) + ',' + fmt(y - 22), stroke_width: 1.2, stroke_dash: '6 4' });
      item('line', 'Dart center line', { x1: x, y1: y - 22, x2: x, y2: y + 24, stroke_width: 0.8, stroke_dash: '2 3' });
    }
    return out;
  }
  function placeStamp(kind, x, y) {
    var layer = activeLayer();
    if (!layer) return;
    if (layer.locked) { toast('Active layer is locked', 'warn'); return; }
    var items = makeStamp(kind, x, y);
    if (!items.length) return;
    pushUndo();
    for (var i = 0; i < items.length; i++) layer.elements.push(items[i]);
    S.selected = { layerId: layer.id, elementId: items[0].id };
    renderAll();
    toast('Added ' + kind.replace('stamp-', '') + ' (' + items.length + ' editable elements)', 'success');
  }

  /* ------------------------------------------------------------------ *
   * Chunk 5: View switching, public API, persistence & exports          *
   * ------------------------------------------------------------------ */
  function setView(viewName) {
    if (VIEWS.indexOf(viewName) < 0) return;
    if (S.drawing) S.drawing = null;
    S.activeView = viewName;
    S.doc.active_view = viewName;
    S.selected = null;
    var view = S.doc.views[viewName];
    var hasLayer = false;
    if (view) {
      for (var i = 0; i < view.layers.length; i++) {
        if (view.layers[i].id === S.activeLayerId) { hasLayer = true; break; }
      }
      if (!hasLayer && view.layers.length) S.activeLayerId = view.layers[0].id;
    }
    renderAll();
  }

  function getVectorDoc() {
    var out = clone(S.doc);
    out.version = out.version || '1.0';
    out.active_view = S.activeView;
    out.canvas = { width: VIEW_W, height: VIEW_H, viewBox: '0 0 ' + VIEW_W + ' ' + VIEW_H };
    return out;
  }

  function resetEditorState(keepSelection) {
    S.undo = [];
    S.redo = [];
    S.drawing = null;
    S.interaction = null;
    S.zoom = 1;
    S.panX = 0;
    S.panY = 0;
    S.dirty = false;
    if (!keepSelection) S.selected = null;
    S._lastEmittedDocJson = docJson();
    var view = S.doc.views[S.activeView];
    if (view && view.layers.length) {
      var found = false;
      for (var i = 0; i < view.layers.length; i++) {
        if (view.layers[i].id === S.activeLayerId) { found = true; break; }
      }
      if (!found) S.activeLayerId = view.layers[0].id;
    }
    S._built = true;
    if (!S.root || !document.getElementById('vst-svg')) buildUI();
    else renderAll();
  }

  function loadDesign(design) {
    if (!S.root) init();
    S.concept = null;
    S.design = design && typeof design === 'object' ? design : null;
    if (S.design && S.design.color_palette && S.design.color_palette.length) {
      S.doc && (S.fabric = safeHex(S.design.color_palette[0], S.fabric));
    }
    if (S.design && S.design.vector_doc && typeof S.design.vector_doc === 'object') {
      S.doc = normalizeDoc(S.design.vector_doc);
      if (S.design.color_palette && S.design.color_palette.length) S.doc.palette = S.design.color_palette.slice(0, 8);
      S.activeView = VIEWS.indexOf(S.doc.active_view) >= 0 ? S.doc.active_view : 'front';
      S.doc.active_view = S.activeView;
      resetEditorState(false);
    } else if (S.design && (S.design.garment_type || S.design.category) && FF.api && FF.api.post) {
      // Keep current geometry visible immediately; fetch matching parametric flats for this design.
      resetEditorState(false);
      var wantedId = S.design.id;
      apiPost('/vector/from-spec', { spec: S.design }).then(function (res) {
        if (S.design && S.design.id === wantedId && res && res.vector_doc && !S.dirty) {
          S.doc = normalizeDoc(res.vector_doc);
          S.activeView = 'front';
          resetEditorState(false);
        }
      }).catch(function () { /* keep current geometry */ });
    } else {
      if (!S.doc || !S.doc.views) S.doc = starterDoc();
      resetEditorState(false);
    }
    return S.design;
  }

  function loadConcept(concept) {
    if (!S.root) init();
    S.concept = concept && typeof concept === 'object' ? concept : null;
    S.design = null;
    S.doc = S.concept && S.concept.vector_doc ? normalizeDoc(S.concept.vector_doc) : starterDoc();
    if (S.concept && S.concept.spec && Array.isArray(S.concept.spec.color_palette) && S.concept.spec.color_palette.length) {
      S.doc.palette = S.concept.spec.color_palette.slice(0, 8);
      S.fabric = S.doc.palette[0];
    }
    S.activeView = 'front';
    S.doc.active_view = 'front';
    resetEditorState(false);
    return S.doc;
  }

  function designSpecPayload() {
    var base = {};
    if (S.concept && S.concept.spec) base = clone(S.concept.spec);
    if (S.design) {
      var keys = ['category', 'garment_type', 'silhouette', 'neckline', 'sleeve_design', 'length',
        'fabric_id', 'fabric_name', 'color_palette', 'pattern_direction', 'decorative_details',
        'occasion', 'season', 'style_tags', 'measurements', 'description', 'inspiration',
        'project_id', 'collection_id', 'seam_allowance_mm'];
      for (var i = 0; i < keys.length; i++) {
        var k = keys[i];
        if (S.design[k] !== undefined && S.design[k] !== null) base[k] = clone(S.design[k]);
      }
    }
    base.name = (S.concept && S.concept.concept_name) || (S.design && S.design.name) || 'Vector Studio Study';
    if (S.concept && S.concept.rationale && !base.description) base.description = S.concept.rationale;
    base.vector_doc = getVectorDoc();
    base.source = (S.design && S.design.id) ? 'variation' : (S.concept ? 'generator' : 'manual');
    return base;
  }

  function saveCurrent() {
    if (S.design && S.design.id) {
      return apiPut('/designs/' + S.design.id, { vector_doc: getVectorDoc() }).then(function (saved) {
        S.design = saved;
        S.dirty = false;
        S._lastEmittedDocJson = docJson();
        renderStatus();
        stateEmit('design:saved', saved);
        toast('Vector flats saved to "' + saved.name + '"', 'success');
        return saved;
      });
    }
    return promptSaveAsNew();
  }

  function saveAsNew(nameOverride, extraOverrides) {
    var payload = designSpecPayload();
    if (nameOverride && String(nameOverride).trim()) payload.name = String(nameOverride).trim();
    if (extraOverrides && typeof extraOverrides === 'object') {
      Object.keys(extraOverrides).forEach(function (k) {
        if (extraOverrides[k] !== undefined) payload[k] = extraOverrides[k];
      });
    }
    return apiPost('/designs', payload).then(function (saved) {
      S.design = saved;
      S.concept = null;
      S.dirty = false;
      S._lastEmittedDocJson = docJson();
      renderStatus();
      stateEmit('design:saved', saved);
      return saved;
    });
  }

  function promptSaveAsNew() {
    return new Promise(function (resolve) {
      var defaultName = (S.design && S.design.name ? S.design.name + ' — Custom' : (S.concept && S.concept.concept_name) || 'Vector Study ' + new Date().toLocaleTimeString().slice(0, 5));
      modal({
        title: 'Save Vector Design as New',
        width: '520px',
        html: '<div class="ff-field"><label class="ff-label">Design name</label>' +
          '<input class="ff-input" id="vst-save-name" maxlength="120" value="' + esc(defaultName) + '"></div>' +
          '<div class="ff-grid-2">' +
            '<div class="ff-field"><label class="ff-label">Collection</label><select class="ff-select" id="vst-save-col"><option value="">Unassigned</option></select></div>' +
            '<div class="ff-field"><label class="ff-label">Project</label><select class="ff-select" id="vst-save-proj"><option value="">None</option></select></div>' +
          '</div>' +
          '<div class="ff-row" style="justify-content:flex-end;margin-top:12px">' +
            '<button type="button" class="ff-btn ghost" data-close-modal="1">Cancel</button>' +
            '<button type="button" class="ff-btn primary" id="vst-save-ok">Save new design</button>' +
          '</div>',
        onMount: function (body) {
          var nameInp = body.querySelector('#vst-save-name');
          var colSel = body.querySelector('#vst-save-col');
          var projSel = body.querySelector('#vst-save-proj');
          apiGet('/collections').then(function (cols) {
            (cols || []).forEach(function (c) {
              var o = document.createElement('option'); o.value = c.id; o.textContent = c.name; colSel.appendChild(o);
            });
            if (S.design && S.design.collection_id) colSel.value = String(S.design.collection_id);
          }).catch(function () {});
          apiGet('/projects').then(function (projs) {
            (projs || []).forEach(function (p) {
              var o = document.createElement('option'); o.value = p.id; o.textContent = p.name; projSel.appendChild(o);
            });
            if (S.design && S.design.project_id) projSel.value = String(S.design.project_id);
          }).catch(function () {});
          body.querySelector('#vst-save-ok').onclick = function () {
            var nm = (nameInp.value || '').trim();
            if (!nm) { toast('Enter a design name', 'error'); nameInp.focus(); return; }
            var ov = { collection_id: colSel.value ? Number(colSel.value) : null, project_id: projSel.value ? Number(projSel.value) : null };
            saveAsNew(nm, ov).then(function (saved) {
              closeModal();
              toast('Saved as new design: ' + saved.name, 'success');
              stateSelectDesign(saved);
              resolve(saved);
            }).catch(function (err) {
              toast('Save failed: ' + err.message, 'error');
            });
          };
        }
      });
    });
  }

  function svgTextForView(viewName) {
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + serializeSvg(buildExportSvg(viewName || S.activeView, true));
  }

  function exportSvg(viewName) {
    var v = viewName || S.activeView;
    downloadText('fashionforge-flat-' + v + '.svg', svgTextForView(v), 'image/svg+xml;charset=utf-8');
    toast('Exported ' + v + ' technical flat SVG', 'success');
  }

  function exportPng(viewName) {
    var v = viewName || S.activeView;
    var svgText = svgTextForView(v);
    var w = VIEW_W * 2, h = VIEW_H * 2;
    var svgBlob = new Blob([svgText], { type: 'image/svg+xml;charset=utf-8' });
    var url = URL.createObjectURL(svgBlob);
    var img = new Image();
    img.onload = function () {
      try {
        var canvas = document.createElement('canvas');
        canvas.width = w; canvas.height = h;
        var ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, w, h);
        ctx.drawImage(img, 0, 0, w, h);
        URL.revokeObjectURL(url);
        if (canvas.toBlob) {
          canvas.toBlob(function (blob) {
            if (!blob) { toast('PNG export failed', 'error'); return; }
            var u = URL.createObjectURL(blob);
            triggerDownload(u, 'fashionforge-flat-' + v + '.png');
            setTimeout(function () { URL.revokeObjectURL(u); }, 8000);
            toast('Exported ' + v + ' flat PNG (1200×1520)', 'success');
          }, 'image/png');
        } else {
          downloadDataUrl('fashionforge-flat-' + v + '.png', canvas.toDataURL('image/png'));
        }
      } catch (err) {
        toast('PNG export failed: ' + (err.message || err), 'error');
      }
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      toast('Could not rasterize SVG for PNG export', 'error');
    };
    img.src = url;
  }

  function triggerBriefPdf(designId) {
    var url = apiDownloadUrl('/export/designs/' + designId + '/brief.pdf');
    triggerDownload(url, 'design-brief-' + designId + '.pdf');
    toast('Downloading vector PDF brief…', 'info');
  }

  function exportPdf() {
    if (S.design && S.design.id && !S.dirty) {
      triggerBriefPdf(S.design.id);
      return;
    }
    var needsSave = !(S.design && S.design.id);
    modal({
      title: 'Export Vector Design PDF',
      width: '540px',
      html: '<p class="ff-small" style="margin-top:0">' +
        (needsSave ? 'PDF briefs are rendered server-side from your vector geometry and require a saved design. ' : 'You have unsaved vector edits. ') +
        'Save to generate a multi-page PDF brief with real vector flats (front/back/side), BOM and measurement summary — or export the current view as print-ready SVG now.</p>' +
        '<div class="ff-field" id="vst-pdf-name-wrap"><label class="ff-label">' + (needsSave ? 'New design name' : 'Save current edits to "' + esc(S.design ? S.design.name : '') + '" first') + '</label>' +
        (needsSave ? '<input class="ff-input" id="vst-pdf-name" maxlength="120" value="' + esc((S.concept && S.concept.concept_name) || 'Vector Study') + '">' : '<div class="ff-notice-bar">Edits will be saved to design #' + S.design.id + ' before generating the PDF.</div>') + '</div>' +
        '<div class="ff-toolbar" style="justify-content:flex-end;margin-top:12px">' +
          '<button type="button" class="ff-btn ghost" id="vst-pdf-svg-only">Download Print SVG</button>' +
          '<button type="button" class="ff-btn primary" id="vst-pdf-save-go">' + (needsSave ? 'Save & Export PDF' : 'Save & Export PDF') + '</button>' +
        '</div>',
      onMount: function (body) {
        body.querySelector('#vst-pdf-svg-only').onclick = function () {
          exportSvg(S.activeView);
          closeModal();
        };
        body.querySelector('#vst-pdf-save-go').onclick = function () {
          var p;
          if (needsSave) {
            var nm = (body.querySelector('#vst-pdf-name').value || '').trim() || 'Vector Study';
            p = saveAsNew(nm);
          } else {
            p = saveCurrent();
          }
          p.then(function (saved) {
            closeModal();
            if (saved && saved.id) triggerBriefPdf(saved.id);
          }).catch(function (err) { toast('Save failed: ' + err.message, 'error'); });
        };
      }
    });
  }

  function init() {
    var el = document.getElementById('vector-root');
    if (!el) return;
    S.root = el;
    S.root.style.width = S.root.style.width || '';
    if (!document.getElementById('vst-svg')) buildUI();
    S._built = true;
    if (!S._eventsBound) {
      S._eventsBound = true;
      stateOn('design:selected', function (d) {
        if (d && d.id) loadDesign(d);
        else if (d === null) { /* keep current geometry when deselected */ }
      });
      stateOn('design:saved', function (saved) {
        if (saved && S.design && saved.id === S.design.id) {
          S.design = saved;
          renderStatus();
        }
      });
      stateOn('view:changed', function (v) {
        if (v === 'vector' && S.refs.svg) {
          setTimeout(function () { if (S.refs.svg) renderEditorSvg(); }, 20);
        }
      });
    }
    var active = stateActiveDesign();
    if (active && active.vector_doc) loadDesign(active);
    else renderAll();
  }

  FF.VectorStudio = {
    init: init,
    mount: init,
    loadDesign: loadDesign,
    loadConcept: loadConcept,
    getVectorDoc: getVectorDoc,
    saveCurrent: saveCurrent,
    saveAsNew: saveAsNew,
    exportSvg: exportSvg,
    exportPng: exportPng,
    exportPdf: exportPdf,
    setActiveView: setView,
    getDesign: function () { return S.design; },
    _state: S,
    _helpers: {
      parsePathD: parsePathD,
      normalizePathD: normalizePathD,
      normalizeDoc: normalizeDoc,
      starterDoc: starterDoc,
      buildExportSvg: buildExportSvg
    }
  };
})();
