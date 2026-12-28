/* FASHIONFORGE AI — moodboard.js
 * Interactive Moodboard & Styling Studio (window.FF.MoodboardStudio).
 * Logical coordinate space: 1200 x 820, scaled to fit container width.
 * Works standalone at / and mounted at /forge/ via FF.api & FF.assetUrl.
 */
(function () {
  'use strict';

  var FF = window.FF = window.FF || {};
  var BOARD_W = 1200;
  var BOARD_H = 820;
  var AESTHETICS = ['Luxury', 'Streetwear', 'Minimalist', 'Avant-Garde', 'Bohemian', 'Vintage', 'Traditional Fusion', 'Sportswear', 'Bridal', 'Resort', 'Workwear'];
  var DEFAULT_PALETTE = ['#c9b48f', '#3b2f2a', '#8c1d2f', '#e8e1d3', '#1e1c1a'];
  var SKIN_DEFAULT = '#c68e6b';

  var state = {
    root: null,
    mounted: false,
    boards: [],
    board: null,
    items: [],
    palette: DEFAULT_PALETTE.slice(),
    selectedId: null,
    dirty: false,
    scale: 1,
    zCounter: 10,
    styling: {
      aesthetic: 'Luxury',
      occasion: 'Gallery opening & dinner',
      season: 'SS27',
      palette: DEFAULT_PALETTE.slice(),
      outfits: []
    },
    _uid: 1
  };

  function esc(v) { return FF.esc ? FF.esc(v == null ? '' : v) : String(v == null ? '' : v); }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function toast(msg, type) { if (FF.toast) FF.toast(msg, type || 'info'); }
  function safeHex(c, fb) { return /^#[0-9a-fA-F]{6}$/.test(String(c || '')) ? String(c).toLowerCase() : (fb || '#888888'); }
  function nextUid() { return 'mbi-' + Date.now().toString(36) + '-' + (state._uid++); }

  function injectStyle() {
    if (document.getElementById('mb-style')) return;
    var st = document.createElement('style');
    st.id = 'mb-style';
    st.textContent = [
      '#moodboard-root .mb-layout { display:grid; grid-template-columns:236px minmax(0,1fr) 304px; gap:12px; align-items:start; }',
      '#moodboard-root .mb-side { position:sticky; top:76px; }',
      '#moodboard-root .mb-tool-btn { width:100%; justify-content:flex-start; margin-bottom:6px; white-space:normal; text-align:left; }',
      '#moodboard-root .mb-stage-wrap { position:relative; width:100%; overflow:hidden; border-radius:10px; border:1px solid var(--border); background:#ded8cc; box-shadow:inset 0 0 24px rgba(0,0,0,0.06); }',
      '#moodboard-root .mb-stage { position:absolute; left:0; top:0; width:1200px; height:820px; transform-origin:0 0; background:#f6f2ea; background-image:radial-gradient(#d5cec1 1px, transparent 1px); background-size:20px 20px; overflow:hidden; }',
      '#moodboard-root .mb-item { position:absolute; background:#fffdf9; border:1px solid rgba(60,52,44,0.22); border-radius:6px; box-shadow:0 4px 14px rgba(30,24,18,0.10); display:flex; flex-direction:column; overflow:visible; box-sizing:border-box; user-select:none; }',
      '#moodboard-root .mb-item.selected { outline:2.5px solid var(--accent); outline-offset:1px; box-shadow:0 8px 24px rgba(126,38,54,0.22); }',
      '#moodboard-root .mb-item-head { height:24px; min-height:24px; display:flex; align-items:center; gap:6px; padding:0 7px; background:rgba(239,236,229,0.95); border-bottom:1px solid rgba(60,52,44,0.14); border-radius:5px 5px 0 0; cursor:grab; font-size:10.5px; font-weight:600; color:#3d3730; overflow:hidden; }',
      '#moodboard-root .mb-item-head:active { cursor:grabbing; }',
      '#moodboard-root .mb-item-head .mb-kind { font-size:9px; text-transform:uppercase; letter-spacing:0.06em; color:#8a8175; margin-left:auto; flex-shrink:0; }',
      '#moodboard-root .mb-item-body { flex:1; min-height:0; position:relative; overflow:hidden; border-radius:0 0 5px 5px; display:flex; align-items:center; justify-content:center; }',
      '#moodboard-root .mb-item-body img { width:100%; height:100%; object-fit:contain; pointer-events:none; display:block; background:#fffdf9; }',
      '#moodboard-root .mb-item-body .mb-svg-wrap { width:100%; height:100%; display:flex; align-items:center; justify-content:center; pointer-events:none; }',
      '#moodboard-root .mb-item-body .mb-svg-wrap svg { width:100%; height:100%; max-height:100%; }',
      '#moodboard-root .mb-swatch-body { width:100%; height:100%; display:flex; flex-direction:column; cursor:pointer; }',
      '#moodboard-root .mb-swatch-color { flex:1; display:flex; align-items:flex-end; justify-content:space-between; padding:6px 8px; font-family:var(--mono); font-size:11px; font-weight:700; }',
      '#moodboard-root .mb-pal-row { display:flex; width:100%; height:100%; }',
      '#moodboard-root .mb-pal-cell { flex:1; display:flex; align-items:flex-end; justify-content:center; padding-bottom:4px; cursor:pointer; }',
      '#moodboard-root .mb-pal-cell span { font-size:9px; font-family:var(--mono); background:rgba(255,255,255,0.82); padding:1px 3px; border-radius:3px; color:#222; }',
      '#moodboard-root .mb-note-text { width:100%; height:100%; border:0; resize:none; background:transparent; padding:7px 9px; font-size:12.5px; line-height:1.4; color:#2d2822; outline:none; font-family:inherit; box-sizing:border-box; user-select:text; }',
      '#moodboard-root .mb-resize { position:absolute; right:-6px; bottom:-6px; width:14px; height:14px; background:var(--accent); border:2px solid #fff; border-radius:50%; cursor:nwse-resize; display:none; z-index:5; }',
      '#moodboard-root .mb-item.selected .mb-resize { display:block; }',
      '#moodboard-root .mb-selbar { display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding:8px 10px; background:var(--surface); border:1px solid var(--border); border-radius:8px; margin-bottom:10px; }',
      '#moodboard-root .mb-chip { font-size:11px; padding:4px 9px; }',
      '#moodboard-root .mb-outfit-card { border:1px solid var(--border); border-radius:8px; background:#fffdf9; padding:9px; margin-top:8px; }',
      '#moodboard-root .mb-outfit-svg { background:#f7f4ee; border-radius:6px; height:250px; display:flex; align-items:center; justify-content:center; margin-bottom:7px; }',
      '#moodboard-root .mb-outfit-svg svg { width:100%; height:100%; }',
      '#moodboard-root .mb-pal-edit { display:flex; gap:4px; flex-wrap:wrap; margin-bottom:8px; }',
      '#moodboard-root .mb-pal-edit input[type=color] { width:38px; height:32px; padding:0; border:1px solid var(--border); border-radius:5px; background:none; cursor:pointer; }',
      '@media (max-width: 1380px) { #moodboard-root .mb-layout { grid-template-columns:210px minmax(0,1fr); } #moodboard-root .mb-styling-col { grid-column:1 / -1; position:static; } }',
      '@media (max-width: 900px) { #moodboard-root .mb-layout { grid-template-columns:1fr; } #moodboard-root .mb-side { position:static; } }'
    ].join('\n');
    document.head.appendChild(st);
  }

  function ensureSvgNs(svg) {
    var s = String(svg || '');
    if (!s) return '';
    if (s.indexOf('<svg') === 0 && s.indexOf('xmlns=') < 0) {
      s = s.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"');
    }
    return s;
  }

  function itemTitle(it) {
    if (it.title) return String(it.title);
    if (it.kind === 'note') return 'Studio Note';
    if (it.kind === 'swatch') return it.color || 'Swatch';
    if (it.kind === 'palette') return 'Palette';
    if (it.kind === 'fabric') return it.fabric_name || 'Fabric';
    return (it.kind || 'item').charAt(0).toUpperCase() + (it.kind || 'item').slice(1);
  }

  function normalizeItems(list) {
    var arr = Array.isArray(list) ? list : [];
    var out = [];
    var maxZ = 10;
    for (var i = 0; i < arr.length && i < 150; i++) {
      var it = Object.assign({}, arr[i]);
      if (!it.kind) it.kind = it.src ? 'image' : (it.palette ? 'palette' : (it.color ? 'swatch' : 'note'));
      if (!it.id) it.id = nextUid();
      it.x = isFinite(Number(it.x)) ? Number(it.x) : 40 + (i % 5) * 30;
      it.y = isFinite(Number(it.y)) ? Number(it.y) : 40 + (i % 5) * 30;
      it.w = Math.max(40, isFinite(Number(it.w)) ? Number(it.w) : 220);
      it.h = Math.max(40, isFinite(Number(it.h)) ? Number(it.h) : 220);
      it.rotation = isFinite(Number(it.rotation)) ? Number(it.rotation) : 0;
      it.z_index = isFinite(Number(it.z_index)) ? Number(it.z_index) : (i + 1);
      if (it.z_index > maxZ) maxZ = it.z_index;
      out.push(it);
    }
    state.zCounter = maxZ + 1;
    return out;
  }

  function bodyHtml(it) {
    var head = '<div class="mb-item-head"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(itemTitle(it)) + '</span><span class="mb-kind">' + esc(it.kind) + '</span></div>';
    var body = '';
    if (it.kind === 'note') {
      body = '<div class="mb-item-body"><textarea class="mb-note-text" maxlength="4000" data-note-id="' + esc(it.id) + '">' + esc(it.text || '') + '</textarea></div>';
    } else if (it.kind === 'swatch') {
      var c = safeHex(it.color || (it.colors && it.colors[0]), '#c9b48f');
      body = '<div class="mb-item-body"><div class="mb-swatch-body" data-swatch-hex="' + c + '" title="Click to copy hex">' +
        '<div class="mb-swatch-color" style="background:' + c + ';color:' + textOn(c) + '"><span>' + c.toUpperCase() + '</span></div>' +
        '</div></div>';
    } else if (it.kind === 'palette') {
      var pal = (it.palette || it.colors || []).map(function (p) { return safeHex(p); });
      if (!pal.length) pal = state.palette;
      var cells = pal.map(function (p) {
        return '<div class="mb-pal-cell" data-swatch-hex="' + p + '" style="background:' + p + '" title="Copy ' + p + '"><span>' + p.toUpperCase() + '</span></div>';
      }).join('');
      body = '<div class="mb-item-body"><div class="mb-pal-row">' + cells + '</div></div>';
    } else if (it.kind === 'fabric') {
      var fabSw = it.swatch_svg || it.swatch || (it.colors && it.colors[0]) || '#c9b48f';
      if (it.svg) {
        body = '<div class="mb-item-body"><div class="mb-svg-wrap">' + ensureSvgNs(it.svg) + '</div></div>';
      } else if (it.fabric_color || (it.swatch && String(it.swatch).charAt(0) === '#')) {
        var fc = safeHex(it.fabric_color || it.swatch);
        body = '<div class="mb-item-body"><div class="mb-swatch-body" data-swatch-hex="' + fc + '"><div class="mb-swatch-color" style="background:' + fc + ';color:' + textOn(fc) + '"><span>' + esc(it.fabric_name || fc) + '</span></div></div></div>';
      } else {
        body = '<div class="mb-item-body" style="background:' + safeHex(fabSw, '#d8cfc2') + ';padding:8px;text-align:center;font-size:11px">' + esc(it.fabric_name || 'Fabric Swatch') + '</div>';
      }
    } else if (it.svg && (it.kind === 'sketch' || it.kind === 'croquis' || it.kind === 'outfit')) {
      body = '<div class="mb-item-body"><div class="mb-svg-wrap">' + ensureSvgNs(it.svg) + '</div></div>';
    } else if (it.src) {
      body = '<div class="mb-item-body"><img src="' + esc(FF.assetUrl(it.src)) + '" alt="' + esc(itemTitle(it)) + '" draggable="false"></div>';
    } else if (it.svg) {
      body = '<div class="mb-item-body"><div class="mb-svg-wrap">' + ensureSvgNs(it.svg) + '</div></div>';
    } else {
      body = '<div class="mb-item-body" style="padding:10px;font-size:12px;color:var(--muted)">' + esc(it.text || it.title || 'Card') + '</div>';
    }
    return head + body + '<div class="mb-resize" data-resize="1" title="Drag to resize"></div>';
  }

  function textOn(hex) {
    var h = hex.replace('#', '');
    var r = parseInt(h.slice(0, 2), 16), g = parseInt(h.slice(2, 4), 16), b = parseInt(h.slice(4, 6), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) > 145 ? '#1e1c1a' : '#ffffff';
  }

  function buildLayout() {
    state.root.innerHTML = '' +
      '<div class="ff-card mb-12" style="padding:12px 14px">' +
        '<div class="ff-toolbar">' +
          '<strong class="ff-h3" style="margin:0;font-size:13px">Moodboard</strong>' +
          '<select id="mb-board-select" class="ff-select" style="width:240px" aria-label="Select moodboard"></select>' +
          '<button class="ff-btn ghost sm" id="mb-new">New Board</button>' +
          '<button class="ff-btn ghost sm" id="mb-rename">Rename</button>' +
          '<button class="ff-btn ghost sm" id="mb-delete" style="color:var(--err)">Delete</button>' +
          '<span class="ff-spacer"></span>' +
          '<span id="mb-dirty-badge" class="ff-badge ok">Saved</span>' +
          '<button class="ff-btn ghost sm" id="mb-export-pdf">Export Summary PDF</button>' +
          '<button class="ff-btn ghost sm" id="mb-export-png">Export Board PNG</button>' +
          '<button class="ff-btn primary sm" id="mb-save">Save Board</button>' +
        '</div>' +
        '<div class="ff-toolbar mt-8" style="gap:10px">' +
          '<label class="ff-small ff-muted">Title <input id="mb-meta-name" class="ff-input" style="display:inline-block;width:240px;margin-left:4px;padding:5px 8px" maxlength="120"></label>' +
          '<label class="ff-small ff-muted">Theme <input id="mb-meta-theme" class="ff-input" style="display:inline-block;width:190px;margin-left:4px;padding:5px 8px" maxlength="200"></label>' +
          '<label class="ff-small ff-muted">Aesthetic <input id="mb-meta-aes" class="ff-input" style="display:inline-block;width:140px;margin-left:4px;padding:5px 8px" maxlength="120"></label>' +
          '<button class="ff-btn gold sm" id="mb-auto-compose">✦ Auto-Compose Moodboard</button>' +
        '</div>' +
      '</div>' +
      '<div id="mb-selbar-wrap"></div>' +
      '<div class="mb-layout">' +
        '<div class="ff-card mb-side" style="padding:11px">' +
          '<div class="ff-h3">Library & Add</div>' +
          '<div id="mb-dropzone" class="ff-dropzone mb-8" style="padding:12px 8px;font-size:12px">Drop inspiration image here<br><span class="ff-muted ff-small">PNG · JPEG · WebP (max 5 MiB)</span></div>' +
          '<input type="file" id="mb-file-input" accept="image/png,image/jpeg,image/webp" style="display:none">' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-upload-btn">＋ Upload Inspiration Image</button>' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-extract-btn">◐ Extract Palette from Selected Image</button>' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-add-palette">▤ Add Color Palette</button>' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-add-fabric">❖ Add Fabric Swatch</button>' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-add-sketch">✎ Add Garment Sketch</button>' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-add-croquis">♙ Add Fashion Model / Croquis</button>' +
          '<button class="ff-btn ghost sm mb-tool-btn" id="mb-add-note">✍ Add Text Note</button>' +
          '<div class="ff-disclaimer mt-8" style="font-size:11px;padding:7px 9px">Tip: drag cards by their title bar to move, use bottom-right dot to resize, and adjust angle in the selection bar. Click any swatch to copy its hex.</div>' +
        '</div>' +
        '<div>' +
          '<div class="mb-stage-wrap" id="mb-stage-wrap"><div class="mb-stage" id="mb-stage"></div></div>' +
          '<div class="ff-small ff-muted mt-8">Logical canvas 1200 × 820 px · <span id="mb-scale-label"></span> · Positions & layers persist in SQLite when you click Save Board.</div>' +
        '</div>' +
        '<div class="ff-card mb-side mb-styling-col" style="padding:12px">' +
          '<div class="ff-eyebrow">Styling Studio</div>' +
          '<div class="ff-h3" style="margin-bottom:6px">Outfit & Look Generator</div>' +
          '<div class="ff-label">Aesthetic direction</div>' +
          '<div id="mb-aes-chips" style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:9px">' +
            AESTHETICS.map(function (a) { return '<button type="button" class="ff-chip mb-chip' + (state.styling.aesthetic === a ? ' active' : '') + '" data-aes="' + esc(a) + '">' + esc(a) + '</button>'; }).join('') +
          '</div>' +
          '<div class="ff-field"><label class="ff-label" for="mb-st-occ">Occasion</label><input id="mb-st-occ" class="ff-input" value="' + esc(state.styling.occasion) + '"></div>' +
          '<div class="ff-field"><label class="ff-label" for="mb-st-season">Season</label><input id="mb-st-season" class="ff-input" value="' + esc(state.styling.season) + '"></div>' +
          '<div class="ff-label">Palette override</div>' +
          '<div class="mb-pal-edit" id="mb-st-pal-inputs"></div>' +
          '<div class="ff-toolbar">' +
            '<button class="ff-btn primary sm" id="mb-gen-outfits" style="flex:1">Generate Styling Alternatives</button>' +
            '<button class="ff-btn ghost sm" id="mb-use-board-pal" title="Copy moodboard palette into styling override">Use Board Palette</button>' +
          '</div>' +
          '<div id="mb-outfits"></div>' +
        '</div>' +
      '</div>';
  }

  function renderPaletteInputs() {
    var wrap = document.getElementById('mb-st-pal-inputs');
    if (!wrap) return;
    wrap.innerHTML = state.styling.palette.slice(0, 6).map(function (c, i) {
      return '<input type="color" value="' + safeHex(c) + '" data-st-pal-idx="' + i + '" title="Palette color ' + (i + 1) + '">';
    }).join('');
    wrap.querySelectorAll('input[type=color]').forEach(function (inp) {
      inp.addEventListener('input', function () {
        var idx = Number(inp.getAttribute('data-st-pal-idx'));
        state.styling.palette[idx] = inp.value;
      });
    });
  }

  function syncMetaInputs() {
    var b = state.board || {};
    var nameEl = document.getElementById('mb-meta-name');
    var themeEl = document.getElementById('mb-meta-theme');
    var aesEl = document.getElementById('mb-meta-aes');
    if (nameEl) nameEl.value = b.name || '';
    if (themeEl) themeEl.value = b.theme || '';
    if (aesEl) aesEl.value = b.aesthetic || '';
    var sel = document.getElementById('mb-board-select');
    if (sel) {
      sel.innerHTML = state.boards.map(function (bb) {
        return '<option value="' + bb.id + '"' + (b.id === bb.id ? ' selected' : '') + '>' + esc(bb.name) + ' (' + (bb.item_count != null ? bb.item_count : (bb.items || []).length) + ')</option>';
      }).join('') || '<option value="">No boards yet — create one</option>';
    }
    renderDirty();
  }

  function renderDirty() {
    var el = document.getElementById('mb-dirty-badge');
    if (!el) return;
    el.className = 'ff-badge ' + (state.dirty ? 'warn' : 'ok');
    el.textContent = state.dirty ? 'Unsaved changes' : (state.board && state.board.id ? 'Saved' : 'Unsaved board');
  }

  function fitStage() {
    var wrap = document.getElementById('mb-stage-wrap');
    var stage = document.getElementById('mb-stage');
    if (!wrap || !stage) return;
    var w = wrap.clientWidth || 900;
    var s = Math.min(1, Math.max(0.25, w / BOARD_W));
    state.scale = s;
    stage.style.transform = 'scale(' + s + ')';
    wrap.style.height = Math.round(BOARD_H * s) + 'px';
    var lbl = document.getElementById('mb-scale-label');
    if (lbl) lbl.textContent = Math.round(s * 100) + '% view';
  }

  function renderBoard() {
    var stage = document.getElementById('mb-stage');
    if (!stage) return;
    var items = state.items.slice().sort(function (a, b) { return (a.z_index || 0) - (b.z_index || 0); });
    stage.innerHTML = '';
    items.forEach(function (it) {
      var el = document.createElement('div');
      el.className = 'mb-item' + (state.selectedId === it.id ? ' selected' : '');
      el.setAttribute('data-item-id', it.id);
      el.style.left = it.x + 'px';
      el.style.top = it.y + 'px';
      el.style.width = it.w + 'px';
      el.style.height = it.h + 'px';
      el.style.zIndex = String(it.z_index || 1);
      el.style.transform = 'rotate(' + (it.rotation || 0) + 'deg)';
      el.innerHTML = bodyHtml(it);
      stage.appendChild(el);
    });
    fitStage();
    renderSelBar();
    renderDirty();
  }

  function selectedItem() {
    for (var i = 0; i < state.items.length; i++) if (state.items[i].id === state.selectedId) return state.items[i];
    return null;
  }

  function selectItem(id) {
    state.selectedId = id;
    var stage = document.getElementById('mb-stage');
    if (stage) {
      stage.querySelectorAll('.mb-item').forEach(function (el) {
        el.classList.toggle('selected', el.getAttribute('data-item-id') === id);
      });
    }
    renderSelBar();
  }

  function renderSelBar() {
    var wrap = document.getElementById('mb-selbar-wrap');
    if (!wrap) return;
    var it = selectedItem();
    if (!it) { wrap.innerHTML = ''; return; }
    var isColor = it.kind === 'swatch';
    wrap.innerHTML = '<div class="mb-selbar">' +
      '<span class="ff-badge accent">' + esc(it.kind) + '</span>' +
      '<strong class="ff-small" style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(itemTitle(it)) + '</strong>' +
      '<span class="ff-small ff-muted">x:' + Math.round(it.x) + ' y:' + Math.round(it.y) + ' · ' + Math.round(it.w) + '×' + Math.round(it.h) + '</span>' +
      '<label class="ff-small ff-muted" style="display:inline-flex;align-items:center;gap:5px">Angle <input type="range" id="mb-sel-rot" min="-180" max="180" step="1" value="' + Math.round(it.rotation || 0) + '" style="width:110px"><span id="mb-sel-rot-val" class="ff-mono">' + Math.round(it.rotation || 0) + '°</span></label>' +
      (isColor ? '<input type="color" id="mb-sel-color" value="' + safeHex(it.color) + '" title="Change swatch color" style="width:32px;height:28px;padding:0;border:1px solid var(--border);border-radius:5px;background:none">' : '') +
      '<span class="ff-spacer"></span>' +
      '<button class="ff-btn ghost sm" data-mb-act="front">Bring Front</button>' +
      '<button class="ff-btn ghost sm" data-mb-act="back">Send Back</button>' +
      '<button class="ff-btn ghost sm" data-mb-act="forward">Forward</button>' +
      '<button class="ff-btn ghost sm" data-mb-act="backward">Backward</button>' +
      '<button class="ff-btn ghost sm" data-mb-act="duplicate">Duplicate</button>' +
      '<button class="ff-btn danger sm" data-mb-act="delete">Delete</button>' +
    '</div>';
    var rot = document.getElementById('mb-sel-rot');
    if (rot) rot.addEventListener('input', function () {
      it.rotation = Number(rot.value);
      document.getElementById('mb-sel-rot-val').textContent = rot.value + '°';
      var el = document.querySelector('#mb-stage .mb-item[data-item-id="' + it.id + '"]');
      if (el) el.style.transform = 'rotate(' + it.rotation + 'deg)';
      markDirty();
    });
    var col = document.getElementById('mb-sel-color');
    if (col) col.addEventListener('input', function () {
      it.color = col.value;
      renderBoard();
      markDirty();
    });
    wrap.querySelectorAll('[data-mb-act]').forEach(function (b) {
      b.onclick = function () { itemAction(b.getAttribute('data-mb-act')); };
    });
  }

  function markDirty() {
    state.dirty = true;
    renderDirty();
  }

  function itemAction(act) {
    var it = selectedItem();
    if (!it) return;
    if (act === 'delete') {
      state.items = state.items.filter(function (x) { return x.id !== it.id; });
      state.selectedId = null;
      markDirty(); renderBoard();
    } else if (act === 'duplicate') {
      var c = clone(it);
      c.id = nextUid();
      c.x = Math.min(BOARD_W - c.w, c.x + 28);
      c.y = Math.min(BOARD_H - c.h, c.y + 28);
      c.z_index = ++state.zCounter;
      state.items.push(c);
      state.selectedId = c.id;
      markDirty(); renderBoard();
    } else if (act === 'front') {
      it.z_index = ++state.zCounter;
      markDirty(); renderBoard();
    } else if (act === 'back') {
      var minZ = state.items.reduce(function (m, x) { return Math.min(m, x.z_index || 1); }, 1);
      it.z_index = minZ - 1;
      normalizeZ();
      markDirty(); renderBoard();
    } else if (act === 'forward') {
      it.z_index = (it.z_index || 1) + 1;
      normalizeZ();
      markDirty(); renderBoard();
    } else if (act === 'backward') {
      it.z_index = Math.max(1, (it.z_index || 1) - 1);
      normalizeZ();
      markDirty(); renderBoard();
    }
  }

  function normalizeZ() {
    var sorted = state.items.slice().sort(function (a, b) { return (a.z_index || 0) - (b.z_index || 0); });
    sorted.forEach(function (x, i) { x.z_index = i + 1; });
    state.zCounter = sorted.length + 1;
  }

  function addItem(partial, opts) {
    var idx = state.items.length;
    var it = Object.assign({
      id: nextUid(),
      kind: 'note',
      x: 60 + (idx % 6) * 34,
      y: 60 + (idx % 6) * 34,
      w: 240,
      h: 240,
      rotation: (idx % 3 - 1) * 2,
      z_index: ++state.zCounter
    }, partial || {});
    if (it.kind === 'note') { it.w = partial.w || 230; it.h = partial.h || 135; it.rotation = 0; }
    if (it.kind === 'palette') { it.w = partial.w || 330; it.h = partial.h || 92; it.rotation = 0; }
    if (it.kind === 'swatch') { it.w = partial.w || 170; it.h = partial.h || 170; }
    it = normalizeItems([it])[0];
    state.items.push(it);
    state.selectedId = it.id;
    markDirty();
    renderBoard();
    if (!opts || opts.toast !== false) toast('Added ' + it.kind + ' to moodboard', 'success');
    return it;
  }

  /* ---------------- Pointer drag, resize, note edit, swatch click ---------------- */

  function onStagePointerDown(e) {
    var target = e.target;
    if (target.closest && target.closest('.mb-note-text')) {
      var nwrap = target.closest('.mb-item');
      if (nwrap) selectItem(nwrap.getAttribute('data-item-id'));
      return;
    }
    var sw = target.closest ? target.closest('[data-swatch-hex]') : null;
    var itemEl = target.closest ? target.closest('.mb-item') : null;
    if (!itemEl) {
      selectItem(null);
      return;
    }
    var id = itemEl.getAttribute('data-item-id');
    selectItem(id);
    if (sw && !(target.closest('.mb-item-head')) && !(target.getAttribute('data-resize'))) {
      // Click on color (without drag) copies hex on pointerup
      state._swatchClick = { hex: sw.getAttribute('data-swatch-hex'), x: e.clientX, y: e.clientY };
      return;
    }
    var it = selectedItem();
    if (!it) return;
    e.preventDefault();
    var isResize = !!(target.getAttribute && target.getAttribute('data-resize'));
    var start = { clientX: e.clientX, clientY: e.clientY, x: it.x, y: it.y, w: it.w, h: it.h };
    state.interaction = { mode: isResize ? 'resize' : 'move', item: it, start: start, pointerId: e.pointerId };
    try { itemEl.setPointerCapture(e.pointerId); } catch (err) {}
  }

  function onStagePointerMove(e) {
    var act = state.interaction;
    if (!act) return;
    var it = act.item;
    var dx = (e.clientX - act.start.clientX) / state.scale;
    var dy = (e.clientY - act.start.clientY) / state.scale;
    if (act.mode === 'move') {
      it.x = Math.round(Math.max(-100, Math.min(BOARD_W - 40, act.start.x + dx)));
      it.y = Math.round(Math.max(-60, Math.min(BOARD_H - 30, act.start.y + dy)));
    } else {
      it.w = Math.round(Math.max(60, Math.min(1200, act.start.w + dx)));
      it.h = Math.round(Math.max(60, Math.min(1000, act.start.h + dy)));
    }
    var el = document.querySelector('#mb-stage .mb-item[data-item-id="' + it.id + '"]');
    if (el) {
      el.style.left = it.x + 'px';
      el.style.top = it.y + 'px';
      el.style.width = it.w + 'px';
      el.style.height = it.h + 'px';
    }
  }

  function onStagePointerUp(e) {
    if (state._swatchClick) {
      var sc = state._swatchClick;
      state._swatchClick = null;
      if (Math.hypot(e.clientX - sc.x, e.clientY - sc.y) < 5) copyHex(sc.hex);
    }
    if (state.interaction) {
      state.interaction = null;
      markDirty();
      renderSelBar();
    }
  }

  function copyHex(hex) {
    hex = safeHex(hex);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(hex).then(function () { toast('Copied ' + hex.toUpperCase() + ' to clipboard', 'success'); }, function () { toast('Color: ' + hex.toUpperCase(), 'info'); });
    } else {
      toast('Color: ' + hex.toUpperCase(), 'info');
    }
    if (state.palette.indexOf(hex) < 0) {
      state.palette = [hex].concat(state.palette).slice(0, 8);
      if (state.board) state.board.palette = state.palette.slice();
      markDirty();
    }
  }

  function onStageInput(e) {
    var t = e.target;
    if (t && t.getAttribute && t.getAttribute('data-note-id')) {
      var id = t.getAttribute('data-note-id');
      for (var i = 0; i < state.items.length; i++) {
        if (state.items[i].id === id) { state.items[i].text = t.value; break; }
      }
      markDirty();
    }
  }

  /* ---------------- Board CRUD & server communication ---------------- */

  function toServerItems() {
    return state.items.map(function (it) {
      var c = clone(it);
      delete c.swatch; // avoid duplicating tiny swatch preview field
      if (c.src && String(c.src).indexOf('blob:') === 0) delete c.src;
      // Keep text sizes sane
      if (c.text && c.text.length > 4000) c.text = c.text.slice(0, 4000);
      return c;
    });
  }

  function boardPayload() {
    return {
      name: (state.board && state.board.name) || (document.getElementById('mb-meta-name') || {}).value || 'Untitled Moodboard',
      theme: (document.getElementById('mb-meta-theme') || {}).value || (state.board && state.board.theme) || '',
      aesthetic: (document.getElementById('mb-meta-aes') || {}).value || (state.board && state.board.aesthetic) || '',
      occasion: state.styling.occasion || (state.board && state.board.occasion) || '',
      palette: state.palette.slice(0, 8),
      items: toServerItems()
    };
  }

  function saveCurrent() {
    state.palette = (state.board && state.board.palette) || state.palette;
    var p = boardPayload();
    p.name = (document.getElementById('mb-meta-name') || {}).value || p.name;
    if (state.board && state.board.id) {
      return FF.api.put('/moodboards/' + state.board.id, p).then(function (saved) {
        state.board = saved;
        state.items = normalizeItems(saved.items || []);
        state.dirty = false;
        FF.state.set('activeMoodboardId', saved.id);
        return loadBoardList(saved.id).then(function () {
          renderBoard();
          toast('Moodboard saved: ' + saved.name, 'success');
          return saved;
        });
      }).catch(function (e) { toast('Save failed: ' + e.message, 'error'); throw e; });
    }
    return FF.api.post('/moodboards', p).then(function (saved) {
      state.board = saved;
      state.items = normalizeItems(saved.items || []);
      state.dirty = false;
      FF.state.set('activeMoodboardId', saved.id);
      return loadBoardList(saved.id).then(function () {
        renderBoard();
        toast('Moodboard created: ' + saved.name, 'success');
        return saved;
      });
    }).catch(function (e) { toast('Save failed: ' + e.message, 'error'); throw e; });
  }

  function loadBoardList(preferId) {
    return FF.api.get('/moodboards').then(function (list) {
      state.boards = Array.isArray(list) ? list : [];
      var wanted = preferId || (state.board && state.board.id) || FF.state.get('activeMoodboardId');
      if (!wanted && state.boards.length) wanted = state.boards[0].id;
      syncMetaInputs();
      return wanted;
    }).catch(function (e) {
      console.warn('[Moodboard] list failed', e);
      state.boards = [];
      syncMetaInputs();
      return null;
    });
  }

  function loadBoard(id) {
    if (!id) return Promise.resolve(null);
    return FF.api.get('/moodboards/' + Number(id)).then(function (b) {
      state.board = b;
      state.items = normalizeItems(b.items || []);
      state.palette = (b.palette && b.palette.length ? b.palette : DEFAULT_PALETTE).slice(0, 8);
      state.styling.palette = state.palette.slice(0, 6);
      state.selectedId = null;
      state.dirty = false;
      FF.state.set('activeMoodboardId', b.id);
      if (b.aesthetic && AESTHETICS.indexOf(b.aesthetic) >= 0) {
        state.styling.aesthetic = b.aesthetic;
        syncAesChips();
      }
      renderPaletteInputs();
      syncMetaInputs();
      renderBoard();
      return b;
    }).catch(function (e) {
      toast('Could not load board: ' + e.message, 'error');
      return null;
    });
  }

  function syncAesChips() {
    if (!state.root) return;
    state.root.querySelectorAll('[data-aes]').forEach(function (b) {
      b.classList.toggle('active', b.getAttribute('data-aes') === state.styling.aesthetic);
    });
    var aesInput = document.getElementById('mb-meta-aes');
    if (aesInput) aesInput.value = state.styling.aesthetic;
    if (state.board) state.board.aesthetic = state.styling.aesthetic;
  }

  /* ---------------- Image upload & palette extraction ---------------- */

  function handleUploadFile(file) {
    if (!file) return;
    if (!/^image\/(png|jpeg|webp)$/.test(file.type)) {
      toast('Only PNG, JPEG or WebP images are allowed (SVG uploads are disabled for security).', 'error');
      return;
    }
    FF.api.upload(file).then(function (asset) {
      var it = addItem({
        kind: 'image',
        title: file.name.slice(0, 60),
        src: asset.url, // relative "api/assets/{id}/file" — persists across reloads
        w: 320,
        h: 340,
        asset_id: asset.id
      }, { toast: false });
      toast('Image uploaded & added to board', 'success');
      extractPaletteFromItem(it, asset.id);
    }).catch(function (e) {
      toast('Upload failed: ' + e.message, 'error');
    });
  }

  function extractPaletteFromItem(it, assetId) {
    if (!it || !it.src) { toast('Select an uploaded image card first', 'info'); return; }
    var img = new Image();
    img.onload = function () {
      try {
        var maxDim = 120;
        var scale = Math.min(1, maxDim / Math.max(img.naturalWidth || img.width, img.naturalHeight || img.height));
        var w = Math.max(1, Math.round((img.naturalWidth || img.width) * scale));
        var h = Math.max(1, Math.round((img.naturalHeight || img.height) * scale));
        var c = document.createElement('canvas');
        c.width = w; c.height = h;
        var ctx = c.getContext('2d');
        ctx.drawImage(img, 0, 0, w, h);
        var data = ctx.getImageData(0, 0, w, h).data;
        var buckets = {};
        var totalLum = 0, warmCount = 0, count = 0;
        for (var p = 0; p < data.length; p += 4) {
          var r = data[p], g = data[p + 1], b = data[p + 2], a = data[p + 3];
          if (a < 128) continue;
          count++;
          var lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
          totalLum += lum;
          if (r > b + 12) warmCount++;
          // 12-level RGB bucket quantization (deterministic, fast)
          var key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4);
          if (!buckets[key]) buckets[key] = { n: 0, r: 0, g: 0, b: 0 };
          buckets[key].n++; buckets[key].r += r; buckets[key].g += g; buckets[key].b += b;
        }
        var list = Object.keys(buckets).map(function (k) {
          var bk = buckets[k];
          return { n: bk.n, hex: rgbHex(bk.r / bk.n, bk.g / bk.n, bk.b / bk.n), rgb: [bk.r / bk.n, bk.g / bk.n, bk.b / bk.n] };
        }).sort(function (a, b) { return b.n - a.n; });
        var chosen = [];
        for (var i = 0; i < list.length && chosen.length < 5; i++) {
          var dup = chosen.some(function (cHex) {
            var cr = parseInt(cHex.slice(1, 3), 16), cg = parseInt(cHex.slice(3, 5), 16), cb = parseInt(cHex.slice(5, 7), 16);
            return Math.hypot(cr - list[i].rgb[0], cg - list[i].rgb[1], cb - list[i].rgb[2]) < 38;
          });
          if (!dup) chosen.push(list[i].hex);
        }
        if (!chosen.length) chosen = DEFAULT_PALETTE.slice(0, 5);
        it.extracted_palette = chosen;
        state.palette = chosen.slice();
        if (state.board) state.board.palette = chosen.slice();
        // Place palette strip right under/next to image without overlapping it when possible
        var px = Math.min(BOARD_W - 340, it.x + it.w + 16);
        if (px + 330 > BOARD_W) px = Math.max(20, it.x);
        addItem({ kind: 'palette', title: 'Extracted Palette', palette: chosen.slice(), colors: chosen.slice(), x: px, y: it.y + it.h + 14 <= BOARD_H - 95 ? it.y + it.h + 14 : Math.max(20, it.y - 105), w: 330, h: 90, rotation: 0 }, { toast: false });
        toast('Extracted ' + chosen.length + ' dominant colors from image', 'success');

        FF.api.post('/assets/analyze-reference', { asset_id: assetId || it.asset_id || undefined, palette: chosen, aesthetic: state.styling.aesthetic }).then(function (an) {
          FF.ui.modal({
            title: 'Reference Palette & Textile Pairings',
            width: '580px',
            html: '<div class="ff-swatches mb-12">' + chosen.map(function (h) { return '<span class="ff-swatch" style="background:' + h + ';width:38px;height:38px" title="' + h + '"></span>'; }).join('') + '</div>' +
              '<dl class="ff-kv">' +
                '<dt>Temperature</dt><dd>' + esc(an.temperature_note || '') + '</dd>' +
                '<dt>Harmony</dt><dd>' + esc(an.harmony_note || '') + '</dd>' +
                '<dt>Contrast</dt><dd>' + esc(an.contrast_note || '') + '</dd>' +
                '<dt>Lightness</dt><dd>' + esc(an.lightness_note || '') + '</dd>' +
              '</dl>' +
              (an.style_notes && an.style_notes.length ? '<ul class="ff-small">' + an.style_notes.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ul>' : '') +
              (an.fabric_pairings && an.fabric_pairings.length ? '<div class="ff-card mt-8" style="padding:10px"><div class="ff-h3">Suggested fabric pairings</div>' + an.fabric_pairings.map(function (f) { return '<div class="ff-small mb-8"><strong>' + esc(f.name) + '</strong> — ' + esc(f.reason) + '</div>'; }).join('') + '</div>' : '') +
              '<p class="ff-muted ff-small">' + esc(an.honesty_note || '') + '</p>',
            onMount: function () {}
          });
          // Apply palette to styling override too
          state.styling.palette = chosen.slice(0, 6);
          renderPaletteInputs();
        }).catch(function () {});
      } catch (err) {
        toast('Palette extraction failed: ' + (err.message || err), 'error');
      }
    };
    img.onerror = function () { toast('Could not load image for palette extraction', 'error'); };
    img.src = FF.assetUrl(it.src);
  }

  function rgbHex(r, g, b) {
    function h(v) { var s = Math.round(Math.max(0, Math.min(255, v))).toString(16); return s.length < 2 ? '0' + s : s; }
    return '#' + h(r) + h(g) + h(b);
  }

  /* ---------------- Modals for library pickers ---------------- */

  function openPaletteModal() {
    FF.ui.modal({
      title: 'Add Color Palette / Harmony',
      width: '620px',
      html: '<div class="ff-row" style="align-items:flex-end">' +
          '<div class="ff-field" style="margin-bottom:0"><label class="ff-label">Base colors (up to 3)</label><div class="ff-row" style="gap:4px">' +
            '<input type="color" id="mb-hc0" value="' + state.palette[0] + '" style="width:38px;height:34px">' +
            '<input type="color" id="mb-hc1" value="' + (state.palette[1] || '#3b2f2a') + '" style="width:38px;height:34px">' +
            '<input type="color" id="mb-hc2" value="' + (state.palette[2] || '#8c1d2f') + '" style="width:38px;height:34px">' +
          '</div></div>' +
          '<div class="ff-field" style="margin-bottom:0"><label class="ff-label">Harmony rule</label><select id="mb-harmony" class="ff-select">' +
            ['auto', 'analogous', 'complementary', 'triadic', 'split_complementary', 'monochrome', 'atelier_neutral'].map(function (h) { return '<option value="' + h + '">' + h.replace('_', ' ') + '</option>'; }).join('') +
          '</select></div>' +
          '<button class="ff-btn primary" id="mb-gen-harm">Generate Harmonies</button>' +
        '</div>' +
        '<div id="mb-harm-results" class="mt-12"></div>',
      onMount: function (body) {
        var results = body.querySelector('#mb-harm-results');
        function run() {
          var base = [body.querySelector('#mb-hc0').value, body.querySelector('#mb-hc1').value, body.querySelector('#mb-hc2').value];
          var harmony = body.querySelector('#mb-harmony').value;
          FF.api.post('/colorways', { base_colors: base, count: 5, harmony: harmony }).then(function (res) {
            results.innerHTML = (res.colorways || []).map(function (cw, idx) {
              return '<div class="ff-list-item" style="cursor:pointer" data-cw="' + idx + '">' +
                '<div class="ff-row" style="justify-content:space-between"><strong class="ff-small">' + esc(cw.name) + '</strong><span class="ff-mono ff-small ff-muted">Click to add to board</span></div>' +
                '<div style="display:flex;height:30px;border-radius:5px;overflow:hidden;margin-top:6px;border:1px solid var(--border)">' +
                  cw.palette.map(function (h) { return '<div style="flex:1;background:' + safeHex(h) + '" title="' + h + '"></div>'; }).join('') +
                '</div></div>';
            }).join('');
            results.querySelectorAll('[data-cw]').forEach(function (el) {
              el.onclick = function () {
                var cw = res.colorways[Number(el.getAttribute('data-cw'))];
                state.palette = cw.palette.slice();
                if (state.board) state.board.palette = state.palette.slice();
                state.styling.palette = cw.palette.slice(0, 6);
                renderPaletteInputs();
                addItem({ kind: 'palette', title: cw.name, palette: cw.palette, colors: cw.palette });
                FF.ui.closeModal();
              };
            });
          }).catch(function (e) { toast(e.message, 'error'); });
        }
        body.querySelector('#mb-gen-harm').onclick = run;
        run();
      }
    });
  }

  function openFabricModal() {
    FF.ui.modal({
      title: 'Add Fabric Swatch to Board',
      width: '680px',
      html: '<input id="mb-fab-q" class="ff-input mb-12" placeholder="Search fabric name, fiber, texture (e.g. silk, gabardine, wool)...">' +
        '<div id="mb-fab-results" style="max-height:420px;overflow:auto"></div>',
      onMount: function (body) {
        var all = [];
        var out = body.querySelector('#mb-fab-results');
        function draw(list) {
          out.innerHTML = '<div class="ff-grid-3">' + list.slice(0, 36).map(function (f) {
            var idx = all.indexOf(f);
            return '<div class="ff-card" data-fab="' + idx + '" style="padding:8px;cursor:pointer">' +
              '<div style="height:86px;display:flex;align-items:center;justify-content:center;overflow:hidden;border-radius:5px;background:#f4f1ea">' +
                '<div style="width:100%;height:100%">' + (f.swatch_svg || '') + '</div></div>' +
              '<div class="ff-small" style="font-weight:700;margin-top:5px">' + esc(f.name) + '</div>' +
              '<div class="ff-muted" style="font-size:10.5px">' + esc(f.weight) + ' · ' + esc(f.drape) + '</div>' +
            '</div>';
          }).join('') + '</div>';
          out.querySelectorAll('[data-fab]').forEach(function (card) {
            card.onclick = function () {
              var f = all[Number(card.getAttribute('data-fab'))];
              if (!f) return;
              addItem({ kind: 'fabric', title: f.name, fabric_id: f.id, fabric_name: f.name, svg: f.swatch_svg, w: 215, h: 235, rotation: 0 });
              FF.ui.closeModal();
            };
          });
        }
        function filter() {
          var q = body.querySelector('#mb-fab-q').value.toLowerCase().trim();
          draw(all.filter(function (f) {
            return !q || (f.name + ' ' + f.fiber_composition + ' ' + (f.texture || '')).toLowerCase().indexOf(q) >= 0;
          }));
        }
        FF.api.get('/fabrics').then(function (res) {
          all = res.fabrics || [];
          draw(all);
          body.querySelector('#mb-fab-q').addEventListener('input', filter);
        }).catch(function (e) { out.innerHTML = '<div class="ff-empty">' + esc(e.message) + '</div>'; });
      }
    });
  }

  function openSketchModal() {
    FF.ui.modal({
      title: 'Add Garment Sketch from Saved Designs',
      width: '760px',
      html: '<input id="mb-sk-q" class="ff-input mb-12" placeholder="Search saved designs by name, category, fabric...">' +
        '<div id="mb-sk-results" style="max-height:440px;overflow:auto"></div>',
      onMount: function (body) {
        var all = [];
        var out = body.querySelector('#mb-sk-results');
        function draw(list) {
          out.innerHTML = '<div class="ff-grid-3">' + list.slice(0, 30).map(function (d) {
            var svg = d.illustrations && d.illustrations.front ? d.illustrations.front : '';
            return '<div class="ff-card" data-sk="' + d.id + '" style="padding:8px;cursor:pointer">' +
              '<div style="height:155px;background:#fdfcf9;border-radius:5px;display:flex;align-items:center;justify-content:center;overflow:hidden">' + svg + '</div>' +
              '<div class="ff-small" style="font-weight:700;margin-top:5px">' + esc(d.name) + '</div>' +
              '<div class="ff-muted" style="font-size:10.5px">' + esc(d.category) + ' · ' + esc(d.garment_type || '') + '</div>' +
            '</div>';
          }).join('') + '</div>';
          out.querySelectorAll('[data-sk]').forEach(function (card) {
            card.onclick = function () {
              var id = Number(card.getAttribute('data-sk'));
              var d = all.filter(function (x) { return x.id === id; })[0];
              if (!d) return;
              addItem({ kind: 'sketch', title: d.name, design_id: d.id, svg: (d.illustrations && d.illustrations.front) || '', w: 235, h: 290, rotation: 0 });
              FF.ui.closeModal();
            };
          });
        }
        FF.api.get('/designs').then(function (designs) {
          all = Array.isArray(designs) ? designs : [];
          draw(all);
          body.querySelector('#mb-sk-q').addEventListener('input', function () {
            var q = body.querySelector('#mb-sk-q').value.toLowerCase().trim();
            draw(all.filter(function (d) {
              return !q || (d.name + ' ' + d.category + ' ' + (d.fabric_name || '') + ' ' + (d.garment_type || '')).toLowerCase().indexOf(q) >= 0;
            }));
          });
        }).catch(function (e) { out.innerHTML = '<div class="ff-empty">' + esc(e.message) + '</div>'; });
      }
    });
  }

  function openCroquisModal() {
    FF.ui.modal({
      title: 'Add Fashion Model / Croquis Illustration',
      width: '520px',
      html: '<div class="ff-split">' +
          '<div class="ff-field"><label class="ff-label">Pose</label><select id="mb-cr-pose" class="ff-select"><option value="contrapposto">Contrapposto (S-curve)</option><option value="front">Front runway</option><option value="profile">Profile 3/4</option><option value="walking">Walking stride</option></select></div>' +
          '<div class="ff-field"><label class="ff-label">Skin tone</label><input type="color" id="mb-cr-skin" value="' + SKIN_DEFAULT + '" style="width:100%;height:38px"></div>' +
          '<div class="ff-field"><label class="ff-label">Hair color</label><input type="color" id="mb-cr-hair" value="#2b211c" style="width:100%;height:38px"></div>' +
          '<div class="ff-field"><label class="ff-label">Garment style hint</label><input id="mb-cr-style" class="ff-input" value="tailored atelier look"></div>' +
          '<div class="ff-field"><label class="ff-label">Top color</label><input type="color" id="mb-cr-top" value="' + safeHex(state.palette[0]) + '" style="width:100%;height:38px"></div>' +
          '<div class="ff-field"><label class="ff-label">Bottom color</label><input type="color" id="mb-cr-bot" value="' + safeHex(state.palette[1] || '#3b2f2a') + '" style="width:100%;height:38px"></div>' +
        '</div>' +
        '<label class="ff-switch mb-12"><input type="checkbox" id="mb-cr-outfit" checked> Include garment blocks on croquis</label>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="mb-cr-add">Generate & Add to Board</button></div>',
      onMount: function (body) {
        body.querySelector('#mb-cr-add').onclick = function () {
          var btn = body.querySelector('#mb-cr-add');
          btn.disabled = true;
          FF.api.post('/styling/croquis', {
            pose: body.querySelector('#mb-cr-pose').value,
            skin_tone: body.querySelector('#mb-cr-skin').value,
            hair_color: body.querySelector('#mb-cr-hair').value,
            garment_style: body.querySelector('#mb-cr-style').value,
            top_color: body.querySelector('#mb-cr-top').value,
            bottom_color: body.querySelector('#mb-cr-bot').value,
            accent_color: safeHex(state.palette[2] || '#8c1d2f'),
            with_outfit: body.querySelector('#mb-cr-outfit').checked
          }).then(function (res) {
            addItem({ kind: 'croquis', title: 'Croquis — ' + res.pose, svg: res.svg, w: 220, h: 480, rotation: 0 });
            FF.ui.closeModal();
          }).catch(function (e) { toast(e.message, 'error'); btn.disabled = false; });
        };
      }
    });
  }

  function openNewBoardModal() {
    FF.ui.modal({
      title: 'Create New Moodboard',
      width: '480px',
      html: '<div class="ff-field"><label class="ff-label">Board name *</label><input id="mb-nb-name" class="ff-input" value="New Atelier Moodboard" maxlength="120"></div>' +
        '<div class="ff-field"><label class="ff-label">Theme</label><input id="mb-nb-theme" class="ff-input" placeholder="e.g. Earth, Ink & Oxblood"></div>' +
        '<div class="ff-field"><label class="ff-label">Aesthetic</label><input id="mb-nb-aes" class="ff-input" value="Modern Atelier"></div>' +
        '<label class="ff-switch mb-12"><input type="checkbox" id="mb-nb-seed" checked> Start with current palette swatches & title note</label>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="mb-nb-create">Create Board</button></div>',
      onMount: function (body) {
        body.querySelector('#mb-nb-create').onclick = function () {
          var name = body.querySelector('#mb-nb-name').value.trim();
          if (!name) { toast('Board name is required', 'error'); return; }
          var seed = body.querySelector('#mb-nb-seed').checked;
          var items = seed ? [
            { kind: 'note', title: name, text: 'Concept direction: ' + name + '\nClick Save Board after arranging your references.', x: 36, y: 30, w: 360, h: 120, rotation: 0, z_index: 2 },
            { kind: 'palette', title: 'Core Palette', palette: state.palette.slice(0, 5), x: 36, y: 165, w: 420, h: 95, rotation: 0, z_index: 3 }
          ] : [];
          FF.api.post('/moodboards', {
            name: name,
            theme: body.querySelector('#mb-nb-theme').value,
            aesthetic: body.querySelector('#mb-nb-aes').value,
            palette: state.palette.slice(0, 5),
            items: items
          }).then(function (b) {
            FF.ui.closeModal();
            loadBoardList(b.id).then(function () { return loadBoard(b.id); });
            toast('Created moodboard: ' + b.name, 'success');
          }).catch(function (e) { toast(e.message, 'error'); });
        };
      }
    });
  }

  function openAutoComposeModal() {
    var cur = state.board || {};
    FF.ui.modal({
      title: 'Auto-Compose Moodboard',
      width: '500px',
      html: '<div class="ff-field"><label class="ff-label">Moodboard name</label><input id="mb-ac-name" class="ff-input" value="' + esc((cur.name ? cur.name + ' — Remix' : 'Atelier Auto Mood')) + '" maxlength="120"></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Aesthetic</label><input id="mb-ac-aes" class="ff-input" value="' + esc(state.styling.aesthetic || cur.aesthetic || 'Luxury') + '"></div>' +
        '<div class="ff-field"><label class="ff-label">Season</label><input id="mb-ac-season" class="ff-input" value="' + esc(state.styling.season || 'SS27') + '"></div></div>' +
        '<div class="ff-field"><label class="ff-label">Occasion</label><input id="mb-ac-occ" class="ff-input" value="' + esc(state.styling.occasion || 'Day to Evening') + '"></div>' +
        '<label class="ff-switch mb-8" style="margin-right:14px"><input type="checkbox" id="mb-ac-croq" checked> Include croquis</label>' +
        '<label class="ff-switch mb-12"><input type="checkbox" id="mb-ac-fab" checked> Include fabric swatches</label>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="mb-ac-run">Compose New Board</button></div>',
      onMount: function (body) {
        body.querySelector('#mb-ac-run').onclick = function () {
          var btn = body.querySelector('#mb-ac-run');
          btn.disabled = true; btn.textContent = 'Composing…';
          FF.api.post('/moodboards/auto-compose', {
            moodboard_name: body.querySelector('#mb-ac-name').value,
            aesthetic: body.querySelector('#mb-ac-aes').value,
            occasion: body.querySelector('#mb-ac-occ').value,
            season: body.querySelector('#mb-ac-season').value,
            palette: state.palette.slice(0, 5),
            include_croquis: body.querySelector('#mb-ac-croq').checked,
            include_fabrics: body.querySelector('#mb-ac-fab').checked,
            save: true
          }).then(function (b) {
            FF.ui.closeModal();
            return loadBoardList(b.id).then(function () { return loadBoard(b.id); }).then(function () {
              toast('Auto-composed moodboard: ' + b.name, 'success');
            });
          }).catch(function (e) { toast('Auto-compose failed: ' + e.message, 'error'); btn.disabled = false; btn.textContent = 'Compose New Board'; });
        };
      }
    });
  }

  /* ---------------- Styling Studio ---------------- */

  function generateOutfits() {
    var btn = document.getElementById('mb-gen-outfits');
    if (btn) { btn.disabled = true; btn.textContent = 'Generating…'; }
    state.styling.occasion = (document.getElementById('mb-st-occ') || {}).value || state.styling.occasion;
    state.styling.season = (document.getElementById('mb-st-season') || {}).value || state.styling.season;
    FF.api.post('/styling/outfits', {
      aesthetic: state.styling.aesthetic,
      occasion: state.styling.occasion,
      season: state.styling.season,
      base_palette: state.styling.palette.slice(0, 6),
      count: 3
    }).then(function (res) {
      state.styling.outfits = res.outfits || [];
      renderOutfits();
    }).catch(function (e) {
      toast('Styling generation failed: ' + e.message, 'error');
    }).finally(function () {
      if (btn) { btn.disabled = false; btn.textContent = 'Generate Styling Alternatives'; }
    });
  }

  function renderOutfits() {
    var out = document.getElementById('mb-outfits');
    if (!out) return;
    if (!state.styling.outfits.length) { out.innerHTML = '<div class="ff-empty mt-12" style="padding:16px 10px;font-size:11.5px">Pick an aesthetic and generate 3 complete outfit directions with croquis illustrations, layering & fabric notes.</div>'; return; }
    out.innerHTML = state.styling.outfits.map(function (o, i) {
      var its = o.items || {};
      var itemText = [its.top, its.bottom, its.outerwear, its.footwear].filter(Boolean).join(' · ');
      var acc = Array.isArray(its.accessories) ? its.accessories.join(', ') : (its.accessories || '');
      return '<div class="mb-outfit-card">' +
        '<div class="ff-small" style="font-weight:700;margin-bottom:4px">' + esc(o.name || ('Outfit ' + (i + 1))) + '</div>' +
        '<div class="mb-outfit-svg">' + (o.outfit_svg || '') + '</div>' +
        '<div class="ff-small ff-muted" style="font-size:11px;line-height:1.4">' + esc(itemText) + (acc ? '<br><em>Accessories:</em> ' + esc(acc) : '') + '</div>' +
        '<div class="ff-swatches mt-8 mb-8">' + (o.palette || []).map(function (h) { return '<span class="ff-swatch" style="background:' + safeHex(h) + '" title="' + h + '"></span>'; }).join('') + '</div>' +
        (o.color_harmony_note ? '<div class="ff-small ff-muted mb-8" style="font-size:10.5px">' + esc(o.color_harmony_note) + '</div>' : '') +
        '<div class="ff-stack" style="gap:5px">' +
          '<button class="ff-btn primary sm" data-outfit-add="' + i + '">Add Outfit Sketch to Board</button>' +
          '<button class="ff-btn ghost sm" data-outfit-gen="' + i + '">Send Palette to Generator</button>' +
        '</div>' +
      '</div>';
    }).join('');
    out.querySelectorAll('[data-outfit-add]').forEach(function (b) {
      b.onclick = function () {
        var o = state.styling.outfits[Number(b.getAttribute('data-outfit-add'))];
        addItem({ kind: 'outfit', title: o.name, svg: o.outfit_svg, w: 240, h: 480, rotation: -1.5, palette: o.palette });
      };
    });
    out.querySelectorAll('[data-outfit-gen]').forEach(function (b) {
      b.onclick = function () {
        var o = state.styling.outfits[Number(b.getAttribute('data-outfit-gen'))];
        var its = o.items || {};
        var seed = {
          prompt: o.name + ' — ' + (its.top || '') + ' with ' + (its.bottom || ''),
          palette: o.palette || [],
          aesthetic: o.aesthetic || state.styling.aesthetic,
          occasion: o.occasion || state.styling.occasion
        };
        FF.state.set('generatorSeed', seed);
        FF.state.emit('generator:seed', seed);
        FF.state.setView('generator');
        toast('Sent outfit palette & prompt to AI Fashion Studio', 'success');
      };
    });
  }

  /* ---------------- Client PNG export (composite at 1200x820) ---------------- */

  function loadImageSafe(src) {
    return new Promise(function (resolve) {
      if (!src) return resolve(null);
      var img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = function () { resolve(null); };
      img.src = src;
      setTimeout(function () { resolve(img.complete && img.naturalWidth ? img : null); }, 6000);
    });
  }

  function wrapCanvasText(ctx, text, maxW) {
    var words = String(text || '').split(/\s+/);
    var lines = [], cur = '';
    words.forEach(function (w) {
      var test = cur ? cur + ' ' + w : w;
      if (ctx.measureText(test).width > maxW && cur) { lines.push(cur); cur = w; }
      else cur = test;
    });
    if (cur) lines.push(cur);
    return lines;
  }

  function drawRoundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  async function exportPng() {
    try {
      toast('Rendering 1200×820 moodboard PNG…', 'info');
      var canvas = document.createElement('canvas');
      canvas.width = BOARD_W; canvas.height = BOARD_H;
      var ctx = canvas.getContext('2d');
      ctx.fillStyle = '#f6f2ea';
      ctx.fillRect(0, 0, BOARD_W, BOARD_H);
      var items = state.items.slice().sort(function (a, b) { return (a.z_index || 0) - (b.z_index || 0); });
      for (var i = 0; i < items.length; i++) {
        var it = items[i];
        ctx.save();
        ctx.translate(it.x + it.w / 2, it.y + it.h / 2);
        ctx.rotate((it.rotation || 0) * Math.PI / 180);
        var x0 = -it.w / 2, y0 = -it.h / 2, w = it.w, h = it.h;
        ctx.fillStyle = '#fffdf9';
        ctx.strokeStyle = 'rgba(60,52,44,0.35)';
        ctx.lineWidth = 1.2;
        drawRoundRect(ctx, x0, y0, w, h, 6);
        ctx.fill(); ctx.stroke();
        // Header bar
        ctx.fillStyle = '#efece5';
        drawRoundRect(ctx, x0, y0, w, Math.min(24, h * 0.25), 5);
        ctx.fill();
        ctx.fillStyle = '#3d3730';
        ctx.font = 'bold 11px sans-serif';
        var title = itemTitle(it);
        while (title.length > 4 && ctx.measureText(title).width > w - 60) title = title.slice(0, -2);
        ctx.fillText(title, x0 + 7, y0 + 16);

        var bx = x0 + 6, by = y0 + 28, bw = Math.max(10, w - 12), bh = Math.max(10, h - 34);
        if (it.kind === 'note') {
          ctx.fillStyle = '#2d2822';
          ctx.font = '13px sans-serif';
          var lines = wrapCanvasText(ctx, it.text || '', bw - 4);
          for (var li = 0; li < lines.length && li * 18 < bh; li++) ctx.fillText(lines[li], bx + 2, by + 14 + li * 18);
        } else if (it.kind === 'swatch') {
          ctx.fillStyle = safeHex(it.color, '#c9b48f');
          ctx.fillRect(bx, by, bw, bh);
          ctx.fillStyle = textOn(safeHex(it.color));
          ctx.font = 'bold 13px monospace';
          ctx.fillText(String(it.color || '').toUpperCase(), bx + 8, by + bh - 10);
        } else if (it.kind === 'palette') {
          var pal = (it.palette || it.colors || []).map(function (p) { return safeHex(p); });
          var cw = pal.length ? bw / pal.length : bw;
          for (var pi = 0; pi < pal.length; pi++) {
            ctx.fillStyle = pal[pi];
            ctx.fillRect(bx + pi * cw, by, cw + 0.5, bh);
          }
        } else if (it.svg && (it.kind === 'sketch' || it.kind === 'croquis' || it.kind === 'outfit' || it.kind === 'fabric' || it.svg)) {
          var svgBlob = new Blob([ensureSvgNs(it.svg)], { type: 'image/svg+xml;charset=utf-8' });
          var su = URL.createObjectURL(svgBlob);
          var simg = await loadImageSafe(su);
          URL.revokeObjectURL(su);
          if (simg) ctx.drawImage(simg, bx, by, bw, bh);
        } else if (it.src) {
          var img = await loadImageSafe(FF.assetUrl(it.src));
          if (img && img.naturalWidth) {
            var ratio = Math.min(bw / img.naturalWidth, bh / img.naturalHeight);
            var dw = img.naturalWidth * ratio, dh = img.naturalHeight * ratio;
            ctx.drawImage(img, bx + (bw - dw) / 2, by + (bh - dh) / 2, dw, dh);
          } else {
            ctx.strokeStyle = '#b8b0a4';
            ctx.strokeRect(bx + 8, by + 8, bw - 16, bh - 16);
            ctx.fillStyle = '#7c7468';
            ctx.font = '11px sans-serif';
            ctx.fillText('Image reference (see board studio)', bx + 14, by + bh / 2);
          }
        } else {
          ctx.fillStyle = '#7c7468';
          ctx.font = '12px sans-serif';
          ctx.fillText(itemTitle(it), bx + 6, by + bh / 2);
        }
        ctx.restore();
      }
      // Board footer watermark
      ctx.fillStyle = 'rgba(80,70,60,0.6)';
      ctx.font = '11px sans-serif';
      ctx.fillText('FashionForge AI · Moodboard' + (state.board && state.board.name ? ' — ' + state.board.name : '') + ' · Educational design reference', 16, BOARD_H - 12);
      if (canvas.toBlob) {
        canvas.toBlob(function (blob) {
          if (!blob) { toast('PNG export failed', 'error'); return; }
          var u = URL.createObjectURL(blob);
          var a = document.createElement('a');
          a.href = u; a.download = 'moodboard-' + (state.board && state.board.id ? state.board.id : 'board') + '.png';
          document.body.appendChild(a); a.click(); a.remove();
          setTimeout(function () { URL.revokeObjectURL(u); }, 8000);
          toast('Moodboard PNG exported', 'success');
        }, 'image/png');
      } else if (FF.ui && FF.ui.downloadDataUrl) {
        FF.ui.downloadDataUrl('moodboard.png', canvas.toDataURL('image/png'));
      }
    } catch (err) {
      toast('PNG export failed: ' + (err.message || err), 'error');
    }
  }

  function exportPdf() {
    var bid = state.board && state.board.id;
    if (!bid) { toast('Save the board first to export its summary PDF', 'info'); return; }
    window.open(FF.api.downloadUrl('/export/moodboards/' + bid + '/moodboard.pdf'), '_blank', 'noopener');
  }

  /* ---------------- Bindings & public API ---------------- */

  function bindEvents() {
    var root = state.root;
    root.querySelector('#mb-board-select').onchange = function (e) {
      var id = Number(e.target.value);
      if (!id || (state.board && id === state.board.id)) return;
      var doLoad = function () { loadBoard(id); };
      if (state.dirty) {
        FF.ui.confirmDialog('Switch board?', 'You have unsaved moodboard changes. Discard them and switch boards?', doLoad);
      } else doLoad();
    };
    root.querySelector('#mb-save').onclick = function () { saveCurrent().catch(function () {}); };
    root.querySelector('#mb-new').onclick = openNewBoardModal;
    root.querySelector('#mb-auto-compose').onclick = openAutoComposeModal;
    root.querySelector('#mb-export-png').onclick = exportPng;
    root.querySelector('#mb-export-pdf').onclick = exportPdf;
    root.querySelector('#mb-rename').onclick = function () {
      if (!state.board) return;
      FF.ui.modal({
        title: 'Rename Moodboard',
        width: '420px',
        html: '<div class="ff-field"><label class="ff-label">Board name</label><input id="mb-rn-inp" class="ff-input" maxlength="120" value="' + esc(state.board.name) + '"></div>' +
          '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="mb-rn-ok">Rename & Save</button></div>',
        onMount: function (body) {
          body.querySelector('#mb-rn-ok').onclick = function () {
            var v = body.querySelector('#mb-rn-inp').value.trim();
            if (!v) return;
            state.board.name = v;
            var nm = document.getElementById('mb-meta-name'); if (nm) nm.value = v;
            FF.ui.closeModal();
            saveCurrent().catch(function () {});
          };
        }
      });
    };
    root.querySelector('#mb-delete').onclick = function () {
      if (!state.board || !state.board.id) return;
      FF.ui.confirmDialog('Delete moodboard?', 'Delete "' + state.board.name + '" permanently? Uploaded image files stay in Assets.', function () {
        FF.api.del('/moodboards/' + state.board.id).then(function () {
          state.board = null; state.items = []; state.selectedId = null; state.dirty = false;
          FF.state.set('activeMoodboardId', null);
          return loadBoardList(null).then(function (nextId) {
            if (nextId) return loadBoard(nextId);
            state.board = { id: null, name: 'Untitled Moodboard', theme: '', aesthetic: state.styling.aesthetic, palette: DEFAULT_PALETTE.slice() };
            state.palette = DEFAULT_PALETTE.slice();
            state.items = [{ id: nextUid(), kind: 'note', text: 'Fresh moodboard — upload inspiration or add swatches to begin.', x: 60, y: 60, w: 320, h: 130, rotation: 0, z_index: 1 }];
            syncMetaInputs(); renderBoard();
          });
        }).catch(function (e) { toast(e.message, 'error'); });
      });
    };
    ['mb-meta-name', 'mb-meta-theme', 'mb-meta-aes'].forEach(function (id) {
      root.querySelector('#' + id).addEventListener('input', function (e) {
        if (!state.board) state.board = { id: null, name: 'Untitled', palette: state.palette };
        if (id === 'mb-meta-name') state.board.name = e.target.value;
        if (id === 'mb-meta-theme') state.board.theme = e.target.value;
        if (id === 'mb-meta-aes') state.board.aesthetic = e.target.value;
        markDirty();
      });
    });

    var drop = root.querySelector('#mb-dropzone');
    var fileInp = root.querySelector('#mb-file-input');
    root.querySelector('#mb-upload-btn').onclick = function () { fileInp.click(); };
    drop.onclick = function () { fileInp.click(); };
    fileInp.onchange = function () {
      if (fileInp.files && fileInp.files[0]) handleUploadFile(fileInp.files[0]);
      fileInp.value = '';
    };
    drop.addEventListener('dragover', function (e) { e.preventDefault(); drop.classList.add('dragover'); });
    drop.addEventListener('dragleave', function () { drop.classList.remove('dragover'); });
    drop.addEventListener('drop', function (e) {
      e.preventDefault(); drop.classList.remove('dragover');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        Array.prototype.slice.call(e.dataTransfer.files).slice(0, 4).forEach(handleUploadFile);
      }
    });

    root.querySelector('#mb-extract-btn').onclick = function () {
      var it = selectedItem();
      if (!it || (it.kind !== 'image' && !it.src)) { toast('Select an uploaded inspiration image card on the board first', 'info'); return; }
      extractPaletteFromItem(it);
    };
    root.querySelector('#mb-add-palette').onclick = openPaletteModal;
    root.querySelector('#mb-add-fabric').onclick = openFabricModal;
    root.querySelector('#mb-add-sketch').onclick = openSketchModal;
    root.querySelector('#mb-add-croquis').onclick = openCroquisModal;
    root.querySelector('#mb-add-note').onclick = function () {
      addItem({ kind: 'note', title: 'Note', text: 'Double-click or type here: fabric handfeel, cut notes, runway references…' });
    };

    var stage = root.querySelector('#mb-stage');
    stage.addEventListener('pointerdown', onStagePointerDown);
    stage.addEventListener('pointermove', onStagePointerMove);
    stage.addEventListener('pointerup', onStagePointerUp);
    stage.addEventListener('pointercancel', onStagePointerUp);
    stage.addEventListener('input', onStageInput);

    root.querySelectorAll('[data-aes]').forEach(function (chip) {
      chip.onclick = function () {
        state.styling.aesthetic = chip.getAttribute('data-aes');
        syncAesChips();
        markDirty();
      };
    });
    root.querySelector('#mb-use-board-pal').onclick = function () {
      state.styling.palette = state.palette.slice(0, 6);
      renderPaletteInputs();
      toast('Copied moodboard palette into styling override', 'success');
    };
    root.querySelector('#mb-gen-outfits').onclick = generateOutfits;

    window.addEventListener('resize', function () { fitStage(); });
    document.addEventListener('keydown', function (e) {
      if (FF.state.get('view') !== 'moodboard') return;
      var modalRoot = document.getElementById('ff-modal-root');
      if (modalRoot && !modalRoot.classList.contains('hidden')) return;
      var t = e.target;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')) return;
      var it = selectedItem();
      if (!it) return;
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); itemAction('delete'); }
      else if (e.key === '[') { it.rotation = Math.max(-180, (it.rotation || 0) - 5); renderBoard(); markDirty(); }
      else if (e.key === ']') { it.rotation = Math.min(180, (it.rotation || 0) + 5); renderBoard(); markDirty(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd') { e.preventDefault(); itemAction('duplicate'); }
    });
  }

  function init() {
    var el = document.getElementById('moodboard-root');
    if (!el) return;
    state.root = el;
    if (!state.mounted) {
      injectStyle();
      buildLayout();
      bindEvents();
      state.mounted = true;
      state.board = { id: null, name: 'Atelier Inspiration Board', theme: 'Initial Direction', aesthetic: state.styling.aesthetic, palette: DEFAULT_PALETTE.slice() };
      renderPaletteInputs();
      renderOutfits();
    }
    return loadBoardList(FF.state.get('activeMoodboardId')).then(function (wanted) {
      if (wanted) return loadBoard(wanted);
      renderBoard();
      return null;
    }).then(function () {
      if (!FF.state.get('moodboardEventsBound')) {
        FF.state.set('moodboardEventsBound', true);
        FF.state.on('moodboard:select', function (id) {
          if (id) { loadBoardList(id).then(function () { loadBoard(id); }); }
        });
        FF.state.on('moodboard:reload', function () {
          var pending = FF.state.get('pendingMoodboardDesign');
          loadBoardList(null).then(function (wanted) {
            return loadBoard(wanted);
          }).then(function () {
            if (pending) {
              addItem({ kind: 'sketch', title: pending.name, design_id: pending.id, svg: (pending.illustrations && pending.illustrations.front) || '', w: 235, h: 290, rotation: 0 });
              FF.state.set('pendingMoodboardDesign', null);
            }
          });
        });
      }
    }).catch(function (e) {
      console.warn('[Moodboard] init load warning', e);
    });
  }

  FF.MoodboardStudio = {
    init: init,
    mount: init,
    loadBoard: function (id) { return loadBoard(id).then(function (b) { return loadBoardList(id).then(function () { return b; }); }); },
    saveCurrent: saveCurrent,
    addItem: addItem,
    getBoard: function () { return state.board; },
    getItems: function () { return clone(state.items); },
    _state: state
  };
})();
