/* FASHIONFORGE AI — pattern-studio.js
 * Interactive 2D parametric pattern studio. Renders inside #pattern-studio-mount.
 * Sheet scale: 1 cm = 10 SVG units (backend unit_scale = 10).
 * All user strings are escaped with FF.esc; SVG nodes are built via DOM APIs.
 */
(function () {
  'use strict';

  var root = typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this);
  var FF = root.FF = root.FF || {};
  var SVG_NS = 'http://www.w3.org/2000/svg';

  var FALLBACK_BLOCKS = [
    { id: 'dress_bodice_skirt', name: 'Dress (Bodice + Skirt)', category: 'dresses' },
    { id: 'shirt', name: 'Shirt / Blouse', category: 'shirts' },
    { id: 'jacket_blazer', name: 'Jacket / Blazer', category: 'jackets' },
    { id: 'trousers', name: 'Trousers', category: 'trousers' },
    { id: 'skirt', name: 'Skirt', category: 'skirts' },
    { id: 'coat', name: 'Coat / Outerwear', category: 'outerwear' }
  ];
  var FALLBACK_DEFAULT_MEASUREMENTS = {
    bust: 92, waist: 74, hip: 98, shoulder_width: 39, back_length: 40,
    sleeve_length: 58, armhole_depth: 22, neck_circ: 37, bicep: 32,
    wrist: 16, torso_length: 60, inseam: 76, outseam: 102, thigh: 58,
    knee: 40, skirt_length: 65, hem_circ: 104, height: 168
  };
  var FIELD_LABELS = {
    bust: 'Bust circumference', waist: 'Waist circumference', hip: 'Hip circumference',
    shoulder_width: 'Shoulder width', back_length: 'Back length', sleeve_length: 'Sleeve length',
    armhole_depth: 'Armhole depth', neck_circ: 'Neck circumference', bicep: 'Bicep circumference',
    wrist: 'Wrist circumference', torso_length: 'Torso length', inseam: 'Inseam',
    outseam: 'Outseam', thigh: 'Thigh circumference', knee: 'Knee circumference',
    skirt_length: 'Skirt length', hem_circ: 'Hem circumference', height: 'Body height'
  };
  var FALLBACK_PRESETS = {
    XS: { bust: -8, waist: -8, hip: -8, shoulder_width: -2, bicep: -2 },
    S: { bust: -4, waist: -4, hip: -4, shoulder_width: -1, bicep: -1 },
    M: {},
    L: { bust: 6, waist: 6, hip: 6, shoulder_width: 1.5, bicep: 2 },
    XL: { bust: 12, waist: 12, hip: 12, shoulder_width: 3, bicep: 4 },
    XXL: { bust: 18, waist: 18, hip: 18, shoulder_width: 4.5, bicep: 6 }
  };
  var BLOCK_CATEGORY = {
    dresses: 'dress_bodice_skirt', shirts: 'shirt', blouses: 'shirt',
    jackets: 'jacket_blazer', outerwear: 'coat', trousers: 'trousers',
    skirts: 'skirt', suits: 'jacket_blazer'
  };
  var NECKLINES = ['round jewel', 'V-neck', 'square', 'sweetheart', 'cowl', 'boat', 'notched lapel', 'high mandarin'];
  var SILHOUETTES = ['fitted', 'tailored', 'straight', 'A-line', 'oversized'];

  function esc(s) {
    return FF && FF.esc ? FF.esc(s) : String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function toast(msg, type) { if (FF && FF.toast) FF.toast(msg, type); }
  function num(v, fallback) { var n = Number(v); return isFinite(n) ? n : fallback; }
  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function h(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html !== undefined) e.innerHTML = html;
    return e;
  }
  function svgEl(tag, attrs) {
    var e = document.createElementNS(SVG_NS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { e.setAttribute(k, String(attrs[k])); });
    return e;
  }
  function pointsStr(arr, scale) {
    return (arr || []).map(function (p) {
      return (num(p[0], 0) * scale).toFixed(2) + ',' + (num(p[1], 0) * scale).toFixed(2);
    }).join(' ');
  }
  function pieceBounds(piece) {
    var xs = (piece.outline || []).map(function (p) { return num(p[0], 0); });
    var ys = (piece.outline || []).map(function (p) { return num(p[1], 0); });
    if (!xs.length) return { minX: 0, minY: 0, maxX: 10, maxY: 10, cx: 5, cy: 5 };
    var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
    var minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
    return { minX: minX, minY: minY, maxX: maxX, maxY: maxY, cx: (minX + maxX) / 2, cy: (minY + maxY) / 2 };
  }

  var ps = {
    root: null, mounted: false,
    blocks: FALLBACK_BLOCKS.slice(),
    meta: { default_measurements: clone(FALLBACK_DEFAULT_MEASUREMENTS), measurement_fields: [], size_presets: clone(FALLBACK_PRESETS) },
    measurements: clone(FALLBACK_DEFAULT_MEASUREMENTS),
    block: 'dress_bodice_skirt',
    silhouette: 'A-line', neckline: 'round jewel', easeProfile: 'standard',
    sleeveFactor: 1, lengthFactor: 1, seamAllowanceMm: 10,
    includeSeamAllowance: true, showGrainlines: true, showMeasurements: true, showNotches: true,
    editMode: false, moveMode: true, panMode: false,
    result: null, lastRequest: null,
    outlineOverrides: {}, piecePositions: {}, hiddenPieces: {},
    selectedPieceId: null, viewBox: { x: 0, y: 0, w: 1800, h: 2400 },
    svg: null, drag: null, activeDesign: null, drafting: false
  };

  var STYLE = [
    '#pattern-studio-mount .ps-root{display:flex;flex-direction:column;gap:10px;height:100%;min-height:0;color:var(--ink,#1e1c1a)}',
    '#pattern-studio-mount .ps-stage-row{display:grid;grid-template-columns:minmax(0,1fr) 210px;gap:10px;flex:1;min-height:430px}',
    '@media(max-width:1180px){#pattern-studio-mount .ps-stage-row{grid-template-columns:1fr}}',
    '#pattern-studio-mount .ps-stage{position:relative;min-height:430px;border:1px solid var(--border,#d9d3c7);border-radius:10px;background:#faf8f3;overflow:hidden}',
    '#pattern-studio-mount .ps-svg{width:100%;height:100%;display:block;touch-action:none;cursor:default}',
    '#pattern-studio-mount .ps-svg.is-pan{cursor:grab}',
    '#pattern-studio-mount .ps-svg.is-move [data-piece-id]{cursor:move}',
    '#pattern-studio-mount .ps-sidebar{overflow:auto;max-height:620px;display:flex;flex-direction:column;gap:6px}',
    '#pattern-studio-mount .ps-piece-row{display:flex;align-items:center;gap:6px;padding:6px 8px;border:1px solid var(--border,#d9d3c7);border-radius:7px;background:var(--surface,#fff);font-size:12px;cursor:pointer}',
    '#pattern-studio-mount .ps-piece-row.active{border-color:var(--accent,#7e2636);background:var(--accent-soft,#f6e8ea)}',
    '#pattern-studio-mount .ps-piece-name{flex:1;font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
    '#pattern-studio-mount .ps-handle{cursor:grab;fill:#fff;stroke:#7e2636;stroke-width:2.2}',
    '#pattern-studio-mount .ps-measures{padding:8px 10px}',
    '#pattern-studio-mount .ps-measure-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:6px 10px;margin-top:8px}',
    '#pattern-studio-mount .ps-measure-grid .ff-field{margin:0}',
    '#pattern-studio-mount .ps-measure-grid input{width:100%}',
    '#pattern-studio-mount .ps-toggle-grid{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;align-items:center}',
    '#pattern-studio-mount .ps-toggle-grid label{display:inline-flex;align-items:center;gap:5px;cursor:pointer}',
    '#pattern-studio-mount .ps-control-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px 10px}',
    '#pattern-studio-mount .ps-control-grid .ff-field{margin:0}',
    '#pattern-studio-mount .ps-disclaimer{font-size:12px;line-height:1.45;background:#fbf3e6;border:1px solid #e3c999;border-radius:8px;padding:9px 11px;color:#5e461b}',
    '#pattern-studio-mount .ps-zoom{position:absolute;right:10px;top:10px;display:flex;gap:4px;background:rgba(255,255,255,.9);padding:4px;border-radius:7px;border:1px solid var(--border,#d9d3c7)}',
    '#pattern-studio-mount .ps-banner{font-size:12px;background:var(--accent-soft,#f6e8ea);border:1px solid #e3c3c8;color:#5d2430;border-radius:7px;padding:6px 9px}',
    '#pattern-studio-mount .ps-detail{font-size:11.5px;color:var(--muted,#6d675f);margin-top:2px}'
  ].join('');

  function q(sel) { return ps.root ? ps.root.querySelector(sel) : null; }
  function qa(sel) { return ps.root ? Array.prototype.slice.call(ps.root.querySelectorAll(sel)) : []; }

  // ---------------------------------------------------------------------------
  // Mount & UI
  // ---------------------------------------------------------------------------
  function mount() {
    if (ps.mounted && ps.root && ps.root.querySelector('.ps-root')) return;
    var mountEl = document.getElementById('pattern-studio-mount');
    if (!mountEl) return;
    ps.root = mountEl;
    if (!document.getElementById('ps-scoped-style')) {
      var st = document.createElement('style');
      st.id = 'ps-scoped-style';
      st.textContent = STYLE;
      document.head.appendChild(st);
    }
    mountEl.innerHTML = '';
    var wrap = h('div', 'ps-root');
    wrap.appendChild(h('div', 'ff-row',
      '<h3 class="ff-h3" style="margin:0">2D Pattern Studio</h3>' +
      '<span class="ff-badge info">1 cm = 10 vector units</span>' +
      '<span class="ff-spacer"></span><span class="ff-small ff-muted ps-status"></span>'));

    var banner = h('div', 'ps-banner');
    banner.style.display = 'none';
    wrap.appendChild(banner);

    var card = h('div', 'ff-card');
    card.appendChild(h('div', 'ps-control-grid'));
    var controls = q('.ps-control-grid');
    controls.appendChild(ctl('Pattern block', '<select class="ff-select" data-ps="block"></select>'));
    controls.appendChild(ctl('Silhouette', '<select class="ff-select" data-ps="silhouette">' +
      SILHOUETTES.map(function (s) { return '<option value="' + esc(s) + '">' + esc(s) + '</option>'; }).join('') + '</select>'));
    controls.appendChild(ctl('Neckline', '<select class="ff-select" data-ps="neckline">' +
      NECKLINES.map(function (s) { return '<option value="' + esc(s) + '">' + esc(s) + '</option>'; }).join('') + '</select>'));
    controls.appendChild(ctl('Ease profile', '<select class="ff-select" data-ps="easeProfile">' +
      ['fitted', 'standard', 'relaxed', 'oversized'].map(function (s) {
        return '<option value="' + s + '">' + s + '</option>';
      }).join('') + '</select>'));
    controls.appendChild(ctl('Sleeve length', '<div class="ff-slider-row"><input type="range" min="0" max="1.2" step="0.05" value="1" data-ps="sleeveFactor">' +
      '<span class="ff-small ps-sleeve-label">long (1.00)</span></div>'));
    controls.appendChild(ctl('Length factor', '<div class="ff-slider-row"><input type="range" min="0.5" max="1.4" step="0.05" value="1" data-ps="lengthFactor">' +
      '<span class="ff-small ps-length-label">1.00</span></div>'));
    controls.appendChild(ctl('Seam allowance (mm)', '<input type="number" class="ff-input" min="0" max="40" step="1" value="10" data-ps="seamAllowanceMm">'));

    card.appendChild(h('div', 'ff-row', '<span class="ff-small ff-muted">Size presets:</span><span class="ps-sizes"></span>'));
    card.appendChild(h('div', 'ps-toggle-grid',
      '<label><input type="checkbox" data-ps="includeSeamAllowance" checked> Show seam allowance</label>' +
      '<label><input type="checkbox" data-ps="showGrainlines" checked> Show grainlines</label>' +
      '<label><input type="checkbox" data-ps="showMeasurements" checked> Show measurements</label>' +
      '<label><input type="checkbox" data-ps="showNotches" checked> Show notches</label>' +
      '<label><input type="checkbox" data-ps="editMode"> Edit Outline Points</label>' +
      '<label><input type="checkbox" data-ps="moveMode" checked> Move Pieces</label>'));
    card.appendChild(h('div', 'ff-toolbar',
      '<button type="button" class="ff-btn primary sm" data-ps-act="draft">Draft / Update Pattern</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="loadDesign">Load from Active Design</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="resetOutlines">Reset Outlines from Measurements</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="exportSvg">Export Pattern SVG</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="exportPdf">Export Pattern PDF</button>'));
    wrap.appendChild(card);

    var details = document.createElement('details');
    details.className = 'ff-card ps-measures';
    details.open = true;
    details.appendChild(h('summary', 'ff-h3', 'Body Measurements (cm)'));
    details.appendChild(h('div', 'ps-measure-grid'));
    wrap.appendChild(details);

    var row = h('div', 'ps-stage-row');
    var stage = h('div', 'ps-stage');
    ps.svg = svgEl('svg', { class: 'ps-svg is-move', viewBox: '0 0 1800 2400', preserveAspectRatio: 'xMidYMid meet' });
    stage.appendChild(ps.svg);
    var zoomBar = h('div', 'ps-zoom',
      '<button type="button" class="ff-btn ghost sm" data-ps-act="zoomIn" title="Zoom in">+</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="zoomOut" title="Zoom out">−</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="fit" title="Fit sheet">Fit</button>' +
      '<button type="button" class="ff-btn ghost sm" data-ps-act="pan" title="Pan mode">Pan</button>');
    stage.appendChild(zoomBar);
    row.appendChild(stage);
    row.appendChild(h('div', 'ff-card ps-sidebar', '<div class="ff-h3">Pattern Pieces</div><div class="ps-pieces"></div><div class="ps-piece-detail"></div>'));
    wrap.appendChild(row);

    wrap.appendChild(h('div', 'ff-card ps-tables', ''));
    wrap.appendChild(h('div', 'ps-disclaimer',
      '<span class="ff-badge warn">Unverified drafting template</span> ' +
      '<span class="ff-muted">Print vector/PDF at 100% scale after checking the 10 cm test square; large sheets require tiling across A4/Letter pages. ' +
      'This parametric template is NOT a verified production pattern — sew a muslin/toile and adjust ease, balance and fit before cutting fabric.</span>'));

    mountEl.appendChild(wrap);
    ps.mounted = true;
    renderBlocks();
    renderMeasureFields();
    bindUI();
    renderEmptySheet();
  }

  function ctl(label, inner) {
    return '<label class="ff-field"><span class="ff-label">' + esc(label) + '</span>' + inner + '</label>';
  }

  function renderBlocks() {
    var sel = q('[data-ps="block"]');
    if (!sel) return;
    sel.innerHTML = ps.blocks.map(function (b) {
      return '<option value="' + esc(b.id) + '">' + esc(b.name || b.id) + '</option>';
    }).join('');
    sel.value = ps.block;
    var sil = q('[data-ps="silhouette"]'); if (sil) sil.value = ps.silhouette;
    var neck = q('[data-ps="neckline"]'); if (neck) neck.value = ps.neckline;
    var ease = q('[data-ps="easeProfile"]'); if (ease) ease.value = ps.easeProfile;
    var sizes = q('.ps-sizes');
    if (sizes) {
      var presets = ps.meta.size_presets || FALLBACK_PRESETS;
      sizes.innerHTML = Object.keys(presets).map(function (k) {
        return '<button type="button" class="ff-chip" data-ps-size="' + esc(k) + '">' + esc(k) + '</button>';
      }).join(' ');
      sizes.querySelectorAll('[data-ps-size]').forEach(function (btn) {
        btn.addEventListener('click', function () { applySizePreset(btn.getAttribute('data-ps-size')); });
      });
    }
    syncControls();
  }

  function resolvedFields() {
    var fields = ps.meta.measurement_fields;
    if (!Array.isArray(fields) || !fields.length) {
      fields = Object.keys(ps.meta.default_measurements || FALLBACK_DEFAULT_MEASUREMENTS).map(function (k) {
        return { key: k, label: FIELD_LABELS[k] || k, unit: 'cm', min: 0, max: 300 };
      });
    }
    return fields;
  }

  function renderMeasureFields() {
    var grid = q('.ps-measure-grid');
    if (!grid) return;
    var fields = resolvedFields();
    grid.innerHTML = fields.map(function (f) {
      var key = f.key;
      var label = f.label || FIELD_LABELS[key] || key;
      var min = f.min === undefined ? 0 : f.min;
      var max = f.max === undefined ? 300 : f.max;
      return '<label class="ff-field"><span class="ff-label">' + esc(label) + ' (' + esc(f.unit || 'cm') + ')</span>' +
        '<input type="number" class="ff-input" step="0.5" min="' + esc(min) + '" max="' + esc(max) + '" value="' +
        esc(ps.measurements[key]) + '" data-ps-measure="' + esc(key) + '"></label>';
    }).join('');
    grid.querySelectorAll('[data-ps-measure]').forEach(function (inp) {
      inp.addEventListener('input', function () {
        var key = inp.getAttribute('data-ps-measure');
        var v = Number(inp.value);
        if (isFinite(v)) ps.measurements[key] = v;
      });
    });
  }

  function applySizePreset(size) {
    var presets = ps.meta.size_presets || FALLBACK_PRESETS;
    var delta = presets[size] || {};
    var base = ps.meta.default_measurements || FALLBACK_DEFAULT_MEASUREMENTS;
    var nums = Object.keys(base);
    nums.forEach(function (k) {
      ps.measurements[k] = num(base[k], 0) + num(delta[k], 0);
    });
    // Preserve unrelated custom keys not in base by applying only their matching deltas.
    Object.keys(delta).forEach(function (k) {
      if (nums.indexOf(k) < 0 && ps.measurements[k] !== undefined) ps.measurements[k] += num(delta[k], 0);
    });
    renderMeasureFields();
    qa('[data-ps-size]').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-ps-size') === size); });
    toast('Applied size ' + size + ' base measurements — click Draft to regenerate.', 'info');
  }

  function sleeveLabel(v) {
    if (v <= 0.001) return 'sleeveless (0.00)';
    if (v <= 0.2) return 'cap (' + v.toFixed(2) + ')';
    if (v <= 0.5) return 'short (' + v.toFixed(2) + ')';
    if (v <= 0.85) return '3/4 (' + v.toFixed(2) + ')';
    if (v <= 1.05) return 'long (' + v.toFixed(2) + ')';
    return 'extra long (' + v.toFixed(2) + ')';
  }

  function syncControls() {
    if (!ps.root) return;
    var setV = function (key, val) { var e = q('[data-ps="' + key + '"]'); if (e && e.value !== undefined) e.value = val; };
    var setC = function (key, val) { var e = q('[data-ps="' + key + '"]'); if (e) e.checked = !!val; };
    setV('block', ps.block); setV('silhouette', ps.silhouette); setV('neckline', ps.neckline);
    setV('easeProfile', ps.easeProfile); setV('sleeveFactor', ps.sleeveFactor);
    setV('lengthFactor', ps.lengthFactor); setV('seamAllowanceMm', ps.seamAllowanceMm);
    setC('includeSeamAllowance', ps.includeSeamAllowance); setC('showGrainlines', ps.showGrainlines);
    setC('showMeasurements', ps.showMeasurements); setC('showNotches', ps.showNotches);
    setC('editMode', ps.editMode); setC('moveMode', ps.moveMode);
    var sl = q('.ps-sleeve-label'); if (sl) sl.textContent = sleeveLabel(ps.sleeveFactor);
    var ll = q('.ps-length-label'); if (ll) ll.textContent = ps.lengthFactor.toFixed(2);
    if (ps.svg) {
      ps.svg.classList.toggle('is-move', ps.moveMode && !ps.editMode && !ps.panMode);
      ps.svg.classList.toggle('is-pan', ps.panMode || ps.editMode);
    }
  }

  // ---------------------------------------------------------------------------
  // UI bindings
  // ---------------------------------------------------------------------------
  function bindUI() {
    qa('[data-ps]').forEach(function (el) {
      var key = el.getAttribute('data-ps');
      var evt = (el.type === 'checkbox' || el.tagName === 'SELECT' || el.type === 'range') ? 'input' : 'change';
      el.addEventListener(evt, function () {
        if (key === 'includeSeamAllowance' || key === 'showGrainlines' || key === 'showMeasurements' || key === 'showNotches') {
          ps[key] = el.checked;
          if (ps.result) renderPattern();
        } else if (key === 'editMode') {
          ps.editMode = el.checked;
          if (el.checked) { ps.moveMode = false; ps.panMode = false; if (!ps.selectedPieceId && ps.result) ps.selectedPieceId = ps.result.pieces[0] && ps.result.pieces[0].id; }
          syncControls(); renderPattern();
        } else if (key === 'moveMode') {
          ps.moveMode = el.checked;
          if (el.checked) { ps.editMode = false; ps.panMode = false; }
          syncControls(); renderPattern();
        } else if (key === 'sleeveFactor') { ps.sleeveFactor = Number(el.value); syncControls(); }
        else if (key === 'lengthFactor') { ps.lengthFactor = Number(el.value); syncControls(); }
        else if (key === 'seamAllowanceMm') { ps.seamAllowanceMm = clamp(num(el.value, 10), 0, 40); }
        else if (key === 'block') { ps.block = el.value; ps.outlineOverrides = {}; }
        else { ps[key] = el.value; }
      });
    });
    qa('[data-ps-act]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var act = btn.getAttribute('data-ps-act');
        if (act === 'draft') draft();
        else if (act === 'loadDesign') loadActiveDesign();
        else if (act === 'resetOutlines') { ps.outlineOverrides = {}; draft(); }
        else if (act === 'exportSvg') exportSVG();
        else if (act === 'exportPdf') exportPDF();
        else if (act === 'zoomIn') zoom(0.8);
        else if (act === 'zoomOut') zoom(1.25);
        else if (act === 'fit') fitSheet();
        else if (act === 'pan') { ps.panMode = !ps.panMode; ps.moveMode = !ps.panMode; syncControls(); }
      });
    });
    bindPointer(ps.svg);
  }

  // ---------------------------------------------------------------------------
  // API workflows
  // ---------------------------------------------------------------------------
  function buildRequestBody(override) {
    return Object.assign({
      block: ps.block,
      measurements: clone(ps.measurements),
      ease_profile: ps.easeProfile,
      sleeve_length_factor: ps.sleeveFactor,
      length_factor: ps.lengthFactor,
      neckline: ps.neckline,
      silhouette: ps.silhouette,
      seam_allowance_mm: ps.seamAllowanceMm,
      include_seam_allowance: ps.includeSeamAllowance,
      piece_positions: clone(ps.piecePositions),
      show_grainlines: ps.showGrainlines,
      show_measurements: ps.showMeasurements
    }, override || {});
  }

  function draft(optionsOverride) {
    if (!FF.api || !FF.api.post) return Promise.resolve(null);
    ps.drafting = true;
    var status = q('.ps-status');
    if (status) status.textContent = 'Drafting…';
    var body = buildRequestBody(optionsOverride);
    ps.lastRequest = body;
    return FF.api.post('/patterns/generate', body).then(function (res) {
      ps.result = res;
      if (res.block) ps.block = res.block;
      // Apply any manual outline edits the user made since the last generate.
      (res.pieces || []).forEach(function (piece) {
        var ov = ps.outlineOverrides[piece.id];
        if (Array.isArray(ov) && ov.length === piece.outline.length) {
          piece.outline = clone(ov);
          if (Array.isArray(piece.seam_allowance_outline) && piece.seam_allowance_outline.length === ov.length) {
            // Keep seam allowance consistent with the edited outline (+1 cm nominal offset).
            piece.seam_allowance_outline = ov.map(function (p, i) {
              var orig = piece.seam_allowance_outline[i] || [0, 0];
              var dx = clamp(orig[0] - (ps._origOutlines && ps._origOutlines[piece.id] ? ps._origOutlines[piece.id][i][0] : p[0]), -4, 4);
              var dy = clamp(orig[1] - (ps._origOutlines && ps._origOutlines[piece.id] ? ps._origOutlines[piece.id][i][1] : p[1]), -4, 4);
              return [Math.max(0, p[0] + dx), Math.max(0, p[1] + dy)];
            });
          }
        }
      });
      ps.piecePositions = {};
      (res.pieces || []).forEach(function (p) { ps.piecePositions[p.id] = { x: p.x, y: p.y }; });
      if (!ps.selectedPieceId || !(res.pieces || []).some(function (p) { return p.id === ps.selectedPieceId; })) {
        ps.selectedPieceId = res.pieces && res.pieces[0] ? res.pieces[0].id : null;
      }
      fitSheet();
      renderPattern();
      emitUpdated();
      if (status) status.textContent = 'Drafted: ' + (res.block_name || res.block);
      return res;
    }).catch(function (e) {
      if (status) status.textContent = 'Draft failed';
      toast('Pattern draft failed: ' + (e.message || e), 'error');
      throw e;
    }).then(function (val) { ps.drafting = false; return val; }, function (err) { ps.drafting = false; throw err; });
  }

  function emitUpdated() {
    if (!ps.result) return;
    if (FF.state && FF.state.emit) FF.state.emit('pattern:updated', ps.result);
    if (FF.Studio3D && FF.Studio3D.updateFromPattern) {
      try { FF.Studio3D.updateFromPattern(ps.result); } catch (e) { console.warn('[PatternStudio] 3D link error', e); }
    }
  }

  function mapCategoryToBlock(cat) {
    return BLOCK_CATEGORY[String(cat || '').toLowerCase()] || ps.block;
  }

  function sleeveFactorFromString(s) {
    var str = String(s || '').toLowerCase();
    if (str.indexOf('sleeveless') >= 0 || str.indexOf('spaghetti') >= 0 || str.indexOf('strap') >= 0 || str.indexOf('halter') >= 0) return 0;
    if (str.indexOf('three-quarter') >= 0 || str.indexOf('3/4') >= 0) return 0.7;
    if (str.indexOf('short') >= 0 || str.indexOf('cap') >= 0) return 0.35;
    return 1;
  }

  function showDesignBanner(design) {
    ps.activeDesign = design || null;
    var b = q('.ps-banner');
    if (!b) return;
    if (design) {
      b.style.display = '';
      b.textContent = 'Active design: ' + (design.name || 'Design #' + design.id) +
        ' — click "Load from Active Design" to draft its pattern.';
    } else {
      b.style.display = 'none';
    }
  }

  function loadActiveDesign() {
    var design = ps.activeDesign || (FF.state && FF.state.activeDesign && FF.state.activeDesign());
    if (!design) { toast('No active design selected.', 'info'); return; }
    loadDesign(design);
  }

  function loadDesign(design) {
    if (!design) return Promise.resolve(null);
    ps.activeDesign = design;
    var cat = String(design.category || '').toLowerCase();
    ps.block = mapCategoryToBlock(cat);
    ps.measurements = Object.assign({}, ps.meta.default_measurements || FALLBACK_DEFAULT_MEASUREMENTS, ps.measurements, design.measurements || {});
    if (design.neckline) {
      var nl = String(design.neckline).toLowerCase();
      var match = NECKLINES.find(function (n) { return nl.indexOf(n.toLowerCase()) >= 0; });
      if (match) ps.neckline = match;
    }
    if (design.silhouette) {
      var sl = String(design.silhouette).toLowerCase();
      var sm = SILHOUETTES.find(function (s) { return sl.indexOf(s.toLowerCase()) >= 0; });
      if (sm) ps.silhouette = sm;
    }
    if (design.sleeve_design !== undefined) ps.sleeveFactor = sleeveFactorFromString(design.sleeve_design);
    if (design.measurements && design.measurements.skirt_length) {
      ps.lengthFactor = clamp(design.measurements.skirt_length / num((ps.meta.default_measurements || FALLBACK_DEFAULT_MEASUREMENTS).skirt_length, 65), 0.5, 1.4);
    }
    ps.outlineOverrides = {};
    ps.piecePositions = {};
    renderBlocks();
    renderMeasureFields();
    syncControls();
    showDesignBanner(design);
    return draft();
  }

  function exportSVG() {
    if (!ps.result) { toast('Draft a pattern before exporting.', 'info'); return; }
    var text;
    var hasEdits = Object.keys(ps.outlineOverrides).length > 0 || qa('[data-piece-id]').some(function (g) {
      var p = (ps.result.pieces || []).find(function (x) { return x.id === g.getAttribute('data-piece-id'); });
      if (!p) return false;
      var t = g.getAttribute('transform') || '';
      var m = t.match(/translate\(([-\d.]+)[, ]+([-\d.]+)\)/);
      return !!m && (Math.abs(Number(m[1]) / 10 - p.x) > 0.01 || Math.abs(Number(m[2]) / 10 - p.y) > 0.01);
    });
    if (!hasEdits && ps.result.svg) {
      text = ps.result.svg;
    } else {
      var cloneSvg = ps.svg.cloneNode(true);
      cloneSvg.setAttribute('xmlns', SVG_NS);
      cloneSvg.setAttribute('viewBox', '0 0 ' + (num(ps.result.sheet_width_cm, 180) * 10) + ' ' + (num(ps.result.sheet_height_cm, 240) * 10));
      cloneSvg.removeAttribute('class');
      var handles = cloneSvg.querySelectorAll('.ps-handle');
      for (var i = 0; i < handles.length; i++) handles[i].parentNode.removeChild(handles[i]);
      text = '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(cloneSvg);
    }
    if (FF.ui && FF.ui.downloadText) FF.ui.downloadText('pattern-' + ps.block + '.svg', text, 'image/svg+xml');
    toast('Pattern SVG exported', 'success');
  }

  function exportPDF() {
    if (!ps.result) { toast('Draft a pattern before exporting PDF.', 'info'); return; }
    if (!FF.api || !FF.api.url) return;
    fetch(FF.api.url('/patterns/export'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pattern: ps.result, format: 'pdf' })
    }).then(function (res) {
      if (!res.ok) return res.text().then(function (t) { throw new Error(t || ('HTTP ' + res.status)); });
      return res.blob();
    }).then(function (blob) {
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'pattern-sheet.pdf';
      document.body.appendChild(a); a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 8000);
      toast('Pattern PDF exported — print at 100% scale', 'success');
    }).catch(function (e) { toast('PDF export failed: ' + (e.message || e), 'error'); });
  }

  // ---------------------------------------------------------------------------
  // SVG canvas rendering
  // ---------------------------------------------------------------------------
  function setViewBox(x, y, w, h) {
    ps.viewBox = { x: x, y: y, w: Math.max(120, w), h: Math.max(120, h) };
    if (ps.svg) ps.svg.setAttribute('viewBox', [ps.viewBox.x, ps.viewBox.y, ps.viewBox.w, ps.viewBox.h].join(' '));
  }
  function fitSheet() {
    var W = num(ps.result && ps.result.sheet_width_cm, 180) * 10;
    var H = num(ps.result && ps.result.sheet_height_cm, 240) * 10;
    setViewBox(0, 0, W, H);
  }
  function zoom(factor) {
    var v = ps.viewBox;
    var nw = v.w * factor, nh = v.h * factor;
    setViewBox(v.x + (v.w - nw) / 2, v.y + (v.h - nh) / 2, nw, nh);
  }
  function focusPiece(piece) {
    var b = pieceBounds(piece);
    var pad = 30;
    setViewBox((piece.x * 10) + b.minX * 10 - pad, (piece.y * 10) + b.minY * 10 - pad,
      (b.maxX - b.minX) * 10 + pad * 2, (b.maxY - b.minY) * 10 + pad * 2);
  }
  function renderEmptySheet() {
    ps.svg.innerHTML = '<rect x="0" y="0" width="1800" height="2400" fill="#faf8f3"/>' +
      '<text x="900" y="1200" text-anchor="middle" font-size="42" fill="#8a8278" font-family="sans-serif">Click “Draft / Update Pattern” to generate a pattern sheet</text>';
  }

  function renderPattern() {
    var res = ps.result;
    if (!res || !Array.isArray(res.pieces)) { renderEmptySheet(); return; }
    var svg = ps.svg;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var SW = num(res.sheet_width_cm, 180) * 10;
    var SH = num(res.sheet_height_cm, 240) * 10;
    ps.viewBox.w = SW; ps.viewBox.h = SH;
    svg.setAttribute('viewBox', [ps.viewBox.x, ps.viewBox.y, ps.viewBox.w, ps.viewBox.h].join(' '));

    // Defs: grid + grainline arrow marker
    var defs = svgEl('defs');
    var pat = svgEl('pattern', { id: 'psGrid', width: '100', height: '100', patternUnits: 'userSpaceOnUse' });
    pat.appendChild(svgEl('path', { d: 'M 10 0 L 10 100 M 20 0 L 20 100 M 30 0 L 30 100 M 40 0 L 40 100 M 50 0 L 50 100 M 60 0 L 60 100 M 70 0 L 70 100 M 80 0 L 80 100 M 90 0 L 90 100 M 0 10 L 100 10 M 0 20 L 100 20 M 0 30 L 100 30 M 0 40 L 100 40 M 0 50 L 100 50 M 0 60 L 100 60 M 0 70 L 100 70 M 0 80 L 100 80 M 0 90 L 100 90',
      stroke: '#ece7dd', 'stroke-width': '0.8', fill: 'none' }));
    pat.appendChild(svgEl('path', { d: 'M 100 0 L 0 0 0 100', stroke: '#dcd4c5', 'stroke-width': '1.2', fill: 'none' }));
    defs.appendChild(pat);
    var marker = svgEl('marker', { id: 'ffGrainArrow', viewBox: '0 0 10 10', refX: '5', refY: '5',
      markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse' });
    marker.appendChild(svgEl('path', { d: 'M 0 0 L 10 5 L 0 10 z', fill: '#5c6b73' }));
    defs.appendChild(marker);
    svg.appendChild(defs);

    svg.appendChild(svgEl('rect', { x: '0', y: '0', width: SW, height: SH, fill: '#faf8f3' }));
    svg.appendChild(svgEl('rect', { x: '0', y: '0', width: SW, height: SH, fill: 'url(#psGrid)' }));
    svg.appendChild(svgEl('rect', { x: '0', y: '0', width: SW, height: SH, fill: 'none', stroke: '#8a8278', 'stroke-width': '2' }));

    // Rulers: 1 cm tick every 10 units, label every 10 cm
    var ticks = svgEl('g', { 'pointer-events': 'none' });
    for (var sx = 0; sx <= SW; sx += 10) {
      var major = sx % 100 === 0;
      ticks.appendChild(svgEl('line', { x1: sx, y1: 0, x2: sx, y2: major ? 13 : 6, stroke: '#8a8278', 'stroke-width': major ? 1.2 : 0.8 }));
      if (major && sx > 0) {
        var tx = svgEl('text', { x: sx + 3, y: 11, 'font-size': '11', fill: '#6d675f', 'font-family': 'sans-serif' });
        tx.textContent = (sx / 10) + ' cm';
        ticks.appendChild(tx);
      }
    }
    for (var sy = 0; sy <= SH; sy += 10) {
      var majorY = sy % 100 === 0;
      ticks.appendChild(svgEl('line', { x1: 0, y1: sy, x2: majorY ? 13 : 6, y2: sy, stroke: '#8a8278', 'stroke-width': majorY ? 1.2 : 0.8 }));
      if (majorY && sy > 0) {
        var ty = svgEl('text', { x: 4, y: sy - 3, 'font-size': '11', fill: '#6d675f', 'font-family': 'sans-serif' });
        ty.textContent = (sy / 10) + ' cm';
        ticks.appendChild(ty);
      }
    }
    svg.appendChild(ticks);

    (res.pieces || []).forEach(function (piece) {
      if (ps.hiddenPieces[piece.id]) return;
      var selected = piece.id === ps.selectedPieceId;
      var g = svgEl('g', {
        transform: 'translate(' + (num(piece.x, 0) * 10).toFixed(2) + ',' + (num(piece.y, 0) * 10).toFixed(2) + ')',
        'data-piece-id': piece.id
      });
      var b = pieceBounds(piece);
      if (ps.includeSeamAllowance && Array.isArray(piece.seam_allowance_outline) && piece.seam_allowance_outline.length > 2) {
        g.appendChild(svgEl('polygon', {
          points: pointsStr(piece.seam_allowance_outline, 10),
          fill: 'rgba(196,123,104,0.10)', stroke: '#c27b68', 'stroke-width': '1.3',
          'stroke-dasharray': '6 4', 'pointer-events': 'none'
        }));
      }
      var outline = svgEl('polygon', {
        points: pointsStr(piece.outline, 10),
        fill: '#fffdf8',
        stroke: selected ? '#7e2636' : '#2a2724',
        'stroke-width': selected ? '3' : '1.8',
        'stroke-linejoin': 'round'
      });
      g.appendChild(outline);
      (piece.darts || []).forEach(function (dart) {
        if (!Array.isArray(dart) || dart.length < 3) return;
        g.appendChild(svgEl('polyline', {
          points: pointsStr(dart, 10), fill: 'none', stroke: '#2a2724',
          'stroke-width': '1.1', 'pointer-events': 'none'
        }));
      });
      if (ps.showNotches) {
        (piece.notches || []).forEach(function (n) {
          var nx = num(n[0], 0) * 10, ny = num(n[1], 0) * 10;
          var dx = nx - b.cx * 10, dy = ny - b.cy * 10;
          var l = Math.sqrt(dx * dx + dy * dy) || 1;
          var px = -dy / l * 5, py = dx / l * 5;
          g.appendChild(svgEl('line', {
            x1: nx - px, y1: ny - py, x2: nx + px, y2: ny + py,
            stroke: '#7e2636', 'stroke-width': '1.5', 'pointer-events': 'none'
          }));
        });
      }
      if (ps.showGrainlines && piece.grainline && piece.grainline.from && piece.grainline.to) {
        g.appendChild(svgEl('line', {
          x1: num(piece.grainline.from[0], 0) * 10, y1: num(piece.grainline.from[1], 0) * 10,
          x2: num(piece.grainline.to[0], 0) * 10, y2: num(piece.grainline.to[1], 0) * 10,
          stroke: '#5c6b73', 'stroke-width': '1.2', 'stroke-dasharray': '10 4',
          'marker-start': 'url(#ffGrainArrow)', 'marker-end': 'url(#ffGrainArrow)', 'pointer-events': 'none'
        }));
      }
      if (piece.fold_edge === 'left') {
        g.appendChild(svgEl('line', {
          x1: '0', y1: b.minY * 10 - 10, x2: '0', y2: b.maxY * 10 + 10,
          stroke: '#7e2636', 'stroke-width': '1.6', 'stroke-dasharray': '14 5 3 5', 'pointer-events': 'none'
        }));
        var foldT = svgEl('text', { x: '-9', y: (b.cy * 10).toFixed(1), transform: 'rotate(-90 -9 ' + (b.cy * 10).toFixed(1) + ')',
          'text-anchor': 'middle', 'font-size': '15', fill: '#7e2636', 'font-family': 'sans-serif', 'pointer-events': 'none' });
        foldT.textContent = 'FOLD';
        g.appendChild(foldT);
      }
      if (ps.showMeasurements && Array.isArray(piece.dimensions)) {
        piece.dimensions.slice(0, 3).forEach(function (d, i) {
          var dt = svgEl('text', {
            x: (b.cx * 10).toFixed(1), y: ((b.maxY * 10) + 22 + i * 15).toFixed(1),
            'text-anchor': 'middle', 'font-size': '12', fill: '#6d675f', 'font-family': 'sans-serif', 'pointer-events': 'none'
          });
          dt.textContent = String(d.label || '') + ': ' + String(d.value_cm || '') + ' cm';
          g.appendChild(dt);
        });
      }
      var labelLines = piece.label_lines || [piece.name || piece.id];
      var lineGap = 24;
      var startY = b.cy * 10 - ((labelLines.length - 1) * lineGap) / 2;
      labelLines.forEach(function (line, li) {
        var t = svgEl('text', {
          x: (b.cx * 10).toFixed(1), y: (startY + li * lineGap).toFixed(1),
          'text-anchor': 'middle', 'font-size': li === 0 ? '20' : '14',
          'font-weight': li === 0 ? '700' : '400',
          fill: '#2a2724', 'font-family': 'sans-serif', 'pointer-events': 'none'
        });
        t.textContent = String(line);
        g.appendChild(t);
      });
      if (ps.editMode && selected) {
        (piece.outline || []).forEach(function (pt, vi) {
          g.appendChild(svgEl('circle', {
            class: 'ps-handle', cx: num(pt[0], 0) * 10, cy: num(pt[1], 0) * 10, r: '6',
            'data-vidx': vi, 'data-piece-id': piece.id
          }));
        });
      }
      svg.appendChild(g);
    });
    renderSidebar();
    renderTables();
  }

  function renderSidebar() {
    var list = q('.ps-pieces');
    var detail = q('.ps-piece-detail');
    if (!list || !ps.result) return;
    var pieces = ps.result.pieces || [];
    list.innerHTML = pieces.map(function (p) {
      var hidden = !!ps.hiddenPieces[p.id];
      var active = p.id === ps.selectedPieceId;
      var dims = (p.dimensions || []).slice(0, 2).map(function (d) { return esc(d.label) + ' ' + esc(d.value_cm); }).join(' · ');
      return '<div class="ps-piece-row' + (active ? ' active' : '') + '" data-ps-piece="' + esc(p.id) + '">' +
        '<button type="button" class="ff-btn ghost sm" data-ps-eye="' + esc(p.id) + '" title="Toggle visibility">' + (hidden ? '○' : '👁') + '</button>' +
        '<span class="ps-piece-name" title="' + esc(p.name || p.id) + '">' + esc(p.name || p.id) + '</span>' +
        '<span class="ff-badge">×' + esc(p.quantity || 1) + '</span>' +
        '<button type="button" class="ff-btn ghost sm" data-ps-focus="' + esc(p.id) + '" title="Focus">⌖</button>' +
        '<div class="ps-detail" style="width:100%">' + dims + '</div></div>';
    }).join('');
    list.querySelectorAll('[data-ps-piece]').forEach(function (row) {
      row.addEventListener('click', function (e) {
        if (e.target.closest('[data-ps-eye]') || e.target.closest('[data-ps-focus]')) return;
        ps.selectedPieceId = row.getAttribute('data-ps-piece');
        renderPattern();
      });
    });
    list.querySelectorAll('[data-ps-eye]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-ps-eye');
        ps.hiddenPieces[id] = !ps.hiddenPieces[id];
        renderPattern();
      });
    });
    list.querySelectorAll('[data-ps-focus]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-ps-focus');
        var p = pieces.find(function (x) { return x.id === id; });
        if (p) { ps.selectedPieceId = id; focusPiece(p); renderPattern(); }
      });
    });
    var selected = pieces.find(function (x) { return x.id === ps.selectedPieceId; });
    if (detail) {
      detail.innerHTML = selected ?
        '<div class="ff-h3" style="font-size:14px;margin-top:8px">Selected: ' + esc(selected.name || selected.id) + '</div>' +
        (selected.dimensions || []).map(function (d) {
          return '<div class="ps-detail">' + esc(d.label) + ': ' + esc(d.value_cm) + ' cm</div>';
        }).join('') +
        '<div class="ps-detail">Fold: ' + esc(selected.fold_edge || 'none') + ' · Vertices: ' + (selected.outline || []).length + '</div>'
        : '';
    }
  }

  function renderTables() {
    var box = q('.ps-tables');
    if (!box || !ps.result) return;
    var res = ps.result;
    var rows = (res.measurement_table || []).map(function (r) {
      return '<tr><td>' + esc(r.label) + '</td><td>' + esc(r.body_cm) + '</td><td>' + esc(r.finished_cm) + '</td><td>' + esc(r.ease_cm) + '</td></tr>';
    }).join('');
    var order = (res.sewing_order || []).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('');
    var disclaimer = esc(res.disclaimer || 'Parametric drafting template — not a professionally verified garment pattern.');
    box.innerHTML =
      '<div class="ff-h3">Finished Measurements &amp; Ease</div>' +
      '<table class="ff-table"><thead><tr><th>Measurement</th><th>Body (cm)</th><th>Finished (cm)</th><th>Ease (cm)</th></tr></thead>' +
      '<tbody>' + (rows || '<tr><td colspan="4" class="ff-muted">No measurement table provided</td></tr>') + '</tbody></table>' +
      '<div class="ff-h3" style="margin-top:12px">Suggested Sewing Order</div>' +
      (order ? '<ol class="ff-small">' + order + '</ol>' : '<p class="ff-small ff-muted">No sewing order provided</p>') +
      '<div class="ps-disclaimer" style="margin-top:10px"><span class="ff-badge warn">Disclaimer</span> ' + disclaimer + '</div>';
  }

  // ---------------------------------------------------------------------------
  // Pointer interactions (Move Pieces / Edit Outline Points / Pan)
  // ---------------------------------------------------------------------------
  function clientToSvg(svg, clientX, clientY) {
    var pt = svg.createSVGPoint();
    pt.x = clientX; pt.y = clientY;
    var ctm = svg.getScreenCTM();
    if (!ctm) return { x: 0, y: 0 };
    var out = pt.matrixTransform(ctm.inverse());
    return { x: out.x, y: out.y };
  }
  function findPiece(id) {
    return (ps.result && ps.result.pieces || []).find(function (p) { return p.id === id; });
  }
  function setPieceTransform(id) {
    var p = findPiece(id);
    if (!p) return;
    var g = ps.svg.querySelector('g[data-piece-id="' + id.replace(/"/g, '') + '"]');
    if (g) g.setAttribute('transform', 'translate(' + (p.x * 10).toFixed(2) + ',' + (p.y * 10).toFixed(2) + ')');
  }
  function setPolyPoints(group, piece, includeSeam) {
    if (includeSeam && Array.isArray(piece.seam_allowance_outline)) {
      var sa = group.querySelector('polygon[stroke-dasharray]');
      if (sa) sa.setAttribute('points', pointsStr(piece.seam_allowance_outline, 10));
    }
    var poly = group.querySelector('polygon[fill="#fffdf8"]');
    if (poly) poly.setAttribute('points', pointsStr(piece.outline, 10));
  }

  function bindPointer(svg) {
    svg.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 && e.button !== 1) return;
      var start = clientToSvg(svg, e.clientX, e.clientY);
      var handle = e.target.closest ? e.target.closest('[data-vidx]') : null;
      var group = e.target.closest ? e.target.closest('[data-piece-id]') : null;
      var drag = { pointerId: e.pointerId, start: start, kind: 'none' };
      if (handle && ps.editMode) {
        drag.kind = 'vertex';
        drag.pieceId = handle.getAttribute('data-piece-id');
        drag.vidx = Number(handle.getAttribute('data-vidx'));
        var p = findPiece(drag.pieceId);
        if (p) {
          drag.vStart = (p.outline[drag.vidx] || [0, 0]).slice();
          drag.saStart = p.seam_allowance_outline && p.seam_allowance_outline[drag.vidx] ? p.seam_allowance_outline[drag.vidx].slice() : null;
          ps.selectedPieceId = drag.pieceId;
        }
      } else if (group && ps.moveMode && !ps.editMode && !ps.panMode && e.button === 0) {
        drag.kind = 'piece';
        drag.pieceId = group.getAttribute('data-piece-id');
        var pp = findPiece(drag.pieceId);
        if (pp) { drag.pStart = [pp.x, pp.y]; ps.selectedPieceId = drag.pieceId; }
      } else if (ps.panMode || e.button === 1 || !group) {
        drag.kind = 'pan';
        drag.vbStart = Object.assign({}, ps.viewBox);
      }
      ps.drag = drag;
      svg.setPointerCapture(e.pointerId);
    });

    svg.addEventListener('pointermove', function (e) {
      var d = ps.drag;
      if (!d || d.pointerId !== e.pointerId) return;
      var cur = clientToSvg(svg, e.clientX, e.clientY);
      var dx = cur.x - d.start.x, dy = cur.y - d.start.y;
      if (d.kind === 'piece') {
        var p = findPiece(d.pieceId);
        if (!p) return;
        p.x = Math.max(0, d.pStart[0] + dx / 10);
        p.y = Math.max(0, d.pStart[1] + dy / 10);
        setPieceTransform(d.pieceId);
        ps.piecePositions[d.pieceId] = { x: p.x, y: p.y };
      } else if (d.kind === 'vertex') {
        var pv = findPiece(d.pieceId);
        if (!pv || !pv.outline[d.vidx]) return;
        var nx = Math.max(0, d.vStart[0] + dx / 10);
        var ny = Math.max(0, d.vStart[1] + dy / 10);
        pv.outline[d.vidx] = [nx, ny];
        if (d.saStart && pv.seam_allowance_outline && pv.seam_allowance_outline[d.vidx]) {
          var ddx = nx - d.vStart[0], ddy = ny - d.vStart[1];
          pv.seam_allowance_outline[d.vidx] = [Math.max(0, d.saStart[0] + ddx), Math.max(0, d.saStart[1] + ddy)];
        }
        var g = svg.querySelector('g[data-piece-id="' + d.pieceId.replace(/"/g, '') + '"]');
        if (g) {
          setPolyPoints(g, pv, true);
          var handle = g.querySelector('[data-vidx="' + d.vidx + '"]');
          if (handle) { handle.setAttribute('cx', nx * 10); handle.setAttribute('cy', ny * 10); }
        }
      } else if (d.kind === 'pan') {
        var scaleX = ps.viewBox.w / Math.max(100, svg.clientWidth || 600);
        var scaleY = ps.viewBox.h / Math.max(100, svg.clientHeight || 600);
        setViewBox(d.vbStart.x - dx * scaleX, d.vbStart.y - dy * scaleY, d.vbStart.w, d.vbStart.h);
      }
    });

    function endPointer(e) {
      var d = ps.drag;
      if (!d || d.pointerId !== e.pointerId) return;
      ps.drag = null;
      try { svg.releasePointerCapture(e.pointerId); } catch (err) {}
      if (d.kind === 'piece') {
        ps._origOutlines = ps._origOutlines || {};
        (ps.result.pieces || []).forEach(function (p) { ps._origOutlines[p.id] = clone(p.outline); });
        renderPattern();
        emitUpdated();
      } else if (d.kind === 'vertex') {
        var p = findPiece(d.pieceId);
        if (p) ps.outlineOverrides[d.pieceId] = clone(p.outline);
        renderPattern();
        emitUpdated();
      }
    }
    svg.addEventListener('pointerup', endPointer);
    svg.addEventListener('pointercancel', endPointer);
  }

  function init() {
    mount();
    if (FF.state && FF.state.on) {
      FF.state.on('design:selected', function (d) { showDesignBanner(d); });
    }
    if (FF.api && FF.api.get) {
      FF.api.get('/patterns/blocks').then(function (meta) {
        if (meta && Array.isArray(meta.blocks) && meta.blocks.length) ps.blocks = meta.blocks;
        ps.meta = Object.assign({}, ps.meta, meta || {});
        ps.measurements = Object.assign({}, ps.meta.default_measurements || FALLBACK_DEFAULT_MEASUREMENTS, ps.measurements);
        renderBlocks();
        renderMeasureFields();
        syncControls();
        return draft();
      }).catch(function (e) {
        console.warn('[PatternStudio] blocks load failed, using defaults', e);
        return draft();
      });
    } else {
      draft();
    }
  }

  FF.PatternStudio = {
    init: init,
    mount: mount,
    draft: draft,
    loadDesign: loadDesign,
    getPattern: function () { return ps.result; },
    renderNow: renderPattern,
    exportSVGText: function () { return ps.result && ps.result.svg ? ps.result.svg : ''; },
    _state: ps
  };
})();
