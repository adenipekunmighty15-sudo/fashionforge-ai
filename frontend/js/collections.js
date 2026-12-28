/* FashionForge AI — Collection & Design Inventory, variations comparison, seasonal boards. */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var CATEGORIES = ['dresses', 'shirts', 'blouses', 'trousers', 'skirts', 'jackets', 'outerwear', 'traditional', 'streetwear', 'sportswear', 'suits', 'footwear', 'accessories'];
  var STATUSES = ['Concept', 'Researching', 'Designed', 'In development', 'Testing', 'Release candidate', 'Approved for line'];
  var NAMED_ORDER = ['Streetwear', 'Luxury', 'Sportswear', 'Casual Wear', 'Formal Wear', 'Footwear', 'Accessories', 'Traditional & Heritage'];

  var state = {
    root: null,
    tab: 'designs',
    designs: [],
    collections: [],
    projects: [],
    compareIds: [],
    viewMode: 'grid',
    filters: { q: '', category: '', collection_id: '', status: '', season: '', sort: 'newest' },
    loading: false
  };

  function colName(id) {
    var c = state.collections.find(function (x) { return x.id === id; });
    return c ? c.name : 'Unassigned';
  }

  async function loadAll() {
    state.loading = true;
    try {
      var params = Object.assign({}, state.filters);
      var res = await Promise.all([
        FF.api.get('/designs', params),
        FF.api.get('/collections'),
        FF.api.get('/projects')
      ]);
      state.designs = res[0] || [];
      state.collections = res[1] || [];
      state.projects = res[2] || [];
      render();
    } catch (e) {
      state.root.innerHTML = '<div class="ff-empty">Could not load inventory: ' + FF.esc(e.message) + '</div>';
    } finally {
      state.loading = false;
    }
  }

  function render() {
    var r = state.root;
    r.innerHTML =
      '<div class="ff-toolbar mb-12" style="justify-content:space-between">' +
        '<div class="ff-tabs" style="margin:0;border:none">' +
          '<button class="ff-tab' + (state.tab === 'designs' ? ' active' : '') + '" data-tab="designs">Design Inventory (' + state.designs.length + ')</button>' +
          '<button class="ff-tab' + (state.tab === 'collections' ? ' active' : '') + '" data-tab="collections">Named Collections (' + state.collections.length + ')</button>' +
        '</div>' +
        '<div class="ff-toolbar">' +
          (state.tab === 'designs' ? '<button class="ff-btn ghost sm" id="col-compare-btn">Compare (' + state.compareIds.length + ')</button><div class="ff-btn-group" style="display:inline-flex;gap:4px"><button class="ff-btn ghost sm' + (state.viewMode === 'grid' ? ' active' : '') + '" id="col-mode-grid">Grid</button><button class="ff-btn ghost sm' + (state.viewMode === 'list' ? ' active' : '') + '" id="col-mode-list">List</button></div>' : '<button class="ff-btn ghost sm" id="col-compose-board">Auto-Compose Collection Moodboard</button>') +
          '<button class="ff-btn primary" id="col-new-btn">+ ' + (state.tab === 'designs' ? 'New Design' : 'New Collection') + '</button>' +
        '</div>' +
      '</div>' +
      (state.tab === 'designs' ? renderFilterBar() : '') +
      '<div id="col-content"></div>';

    r.querySelectorAll('[data-tab]').forEach(function (b) {
      b.onclick = function () { state.tab = b.getAttribute('data-tab'); render(); };
    });
    r.querySelector('#col-new-btn').onclick = function () {
      if (state.tab === 'designs') openNewDesignModal();
      else openCollectionModal();
    };
    var cmp = r.querySelector('#col-compare-btn');
    if (cmp) cmp.onclick = runCompare;
    var cg = r.querySelector('#col-mode-grid');
    if (cg) cg.onclick = function () { state.viewMode = 'grid'; render(); };
    var cl = r.querySelector('#col-mode-list');
    if (cl) cl.onclick = function () { state.viewMode = 'list'; render(); };
    var cmb = r.querySelector('#col-compose-board');
    if (cmb) cmb.onclick = openAutoBoardModal;

    bindFilterBar();
    if (state.tab === 'designs') renderDesignsContent();
    else renderCollectionsContent();
  }

  function renderFilterBar() {
    var f = state.filters;
    return '<div class="ff-card mb-12" style="padding:10px 12px"><div class="ff-toolbar" style="gap:8px">' +
      '<input id="flt-q" class="ff-input" style="max-width:200px" placeholder="Search name, type, fabric..." value="' + FF.esc(f.q) + '" />' +
      '<select id="flt-cat" class="ff-select" style="width:auto"><option value="">All categories</option>' + CATEGORIES.map(function (c) { return '<option value="' + c + '"' + (f.category === c ? ' selected' : '') + '>' + FF.esc(c) + '</option>'; }).join('') + '</select>' +
      '<select id="flt-col" class="ff-select" style="width:auto"><option value="">All collections</option>' + state.collections.map(function (c) { return '<option value="' + c.id + '"' + (String(f.collection_id) === String(c.id) ? ' selected' : '') + '>' + FF.esc(c.name) + '</option>'; }).join('') + '</select>' +
      '<select id="flt-status" class="ff-select" style="width:auto"><option value="">All statuses</option>' + STATUSES.map(function (s) { return '<option value="' + s + '"' + (f.status === s ? ' selected' : '') + '>' + FF.esc(s) + '</option>'; }).join('') + '</select>' +
      '<input id="flt-season" class="ff-input" style="max-width:100px" placeholder="Season" value="' + FF.esc(f.season) + '" />' +
      '<select id="flt-sort" class="ff-select" style="width:auto">' +
        [['newest', 'Newest'], ['updated', 'Recently updated'], ['name', 'Name A–Z'], ['oldest', 'Oldest']].map(function (o) {
          return '<option value="' + o[0] + '"' + (f.sort === o[0] ? ' selected' : '') + '>' + o[1] + '</option>';
        }).join('') + '</select>' +
      '<button class="ff-btn ghost sm" id="flt-reset">Reset</button>' +
    '</div></div>';
  }

  function bindFilterBar() {
    var q = function (id) { return state.root.querySelector('#' + id); };
    if (!q('flt-q')) return;
    var timer = null;
    q('flt-q').oninput = function (e) {
      state.filters.q = e.target.value;
      clearTimeout(timer);
      timer = setTimeout(reloadDesignsOnly, 280);
    };
    q('flt-cat').onchange = function (e) { state.filters.category = e.target.value; reloadDesignsOnly(); };
    q('flt-col').onchange = function (e) { state.filters.collection_id = e.target.value; reloadDesignsOnly(); };
    q('flt-status').onchange = function (e) { state.filters.status = e.target.value; reloadDesignsOnly(); };
    q('flt-season').onchange = function (e) { state.filters.season = e.target.value; reloadDesignsOnly(); };
    q('flt-sort').onchange = function (e) { state.filters.sort = e.target.value; reloadDesignsOnly(); };
    q('flt-reset').onclick = function () { state.filters = { q: '', category: '', collection_id: '', status: '', season: '', sort: 'newest' }; loadAll(); };
  }

  async function reloadDesignsOnly() {
    try {
      state.designs = await FF.api.get('/designs', state.filters);
      var tabs = state.root.querySelectorAll('[data-tab="designs"]');
      if (tabs[0]) tabs[0].textContent = 'Design Inventory (' + state.designs.length + ')';
      renderDesignsContent();
    } catch (e) { FF.toast(e.message, 'error'); }
  }

  function renderDesignsContent() {
    var box = state.root.querySelector('#col-content');
    if (!box) return;
    if (!state.designs.length) {
      box.innerHTML = '<div class="ff-empty"><h3 class="ff-h2">No designs match these filters</h3><p>Try resetting filters, generate new looks in AI Fashion Studio, or create a manual design.</p></div>';
      return;
    }
    var active = FF.state.activeDesign();
    if (state.viewMode === 'list') {
      box.innerHTML = '<div class="ff-card" style="padding:0;overflow-x:auto"><table class="ff-table"><thead><tr><th></th><th>Preview</th><th>Name</th><th>Category</th><th>Color Variants</th><th>Collection</th><th>Status</th><th>Season</th><th>Date</th><th>Actions</th></tr></thead><tbody>' +
        state.designs.map(function (d) {
          return '<tr><td><input type="checkbox" data-cmp="' + d.id + '"' + (state.compareIds.indexOf(d.id) >= 0 ? ' checked' : '') + ' /></td>' +
            '<td style="width:64px"><div class="ff-thumb" style="width:54px;height:66px;aspect-ratio:auto;padding:2px" data-thumb="' + d.id + '"></div></td>' +
            '<td><strong>' + FF.esc(d.name) + '</strong><div class="ff-small ff-muted">' + FF.esc(d.garment_type || '') + '</div></td>' +
            '<td><span class="ff-badge info">' + FF.esc(d.category) + '</span></td>' +
            '<td>' + FF.ui.swatchRow(d.color_palette) + '</td>' +
            '<td>' + FF.esc(colName(d.collection_id)) + '</td>' +
            '<td>' + FF.ui.statusBadge(d.status) + '</td>' +
            '<td>' + FF.esc(d.season || '—') + '</td>' +
            '<td class="ff-small ff-muted">' + FF.esc(FF.ui.fmtDate(d.created_at)) + '</td>' +
            '<td><div class="ff-toolbar" style="gap:4px"><button class="ff-btn ghost sm" data-open="' + d.id + '">Open</button><button class="ff-btn ghost sm" data-dup="' + d.id + '">Duplicate</button><button class="ff-btn ghost sm" data-del="' + d.id + '">✕</button></div></td></tr>';
        }).join('') + '</tbody></table></div>';
      bindDesignCards(box);
      return;
    }
    box.innerHTML = '<div class="ff-grid">' + state.designs.map(function (d) {
      var isActive = active && active.id === d.id;
      return '<article class="ff-card ff-design-card" style="' + (isActive ? 'outline:2px solid var(--accent)' : '') + '">' +
        '<div class="ff-thumb" style="aspect-ratio:4/4.4;border:none;border-bottom:1px solid var(--border-soft);border-radius:0" data-thumb="' + d.id + '"></div>' +
        '<div class="ff-design-card-body">' +
          '<div class="ff-row" style="justify-content:space-between;gap:4px;flex-wrap:nowrap"><span class="ff-badge info">' + FF.esc(d.category || '') + '</span><label class="ff-small ff-muted" style="cursor:pointer"><input type="checkbox" data-cmp="' + d.id + '"' + (state.compareIds.indexOf(d.id) >= 0 ? ' checked' : '') + ' /> Compare</label></div>' +
          '<div class="ff-design-card-title">' + FF.esc(d.name) + '</div>' +
          '<div class="ff-design-card-meta"><span>' + FF.esc(colName(d.collection_id)) + '</span><span>·</span><span>' + FF.esc(d.season || '—') + '</span></div>' +
          '<div>' + FF.ui.swatchRow(d.color_palette) + '</div>' +
          '<div class="ff-row" style="justify-content:space-between"><span>' + FF.ui.statusBadge(d.status) + '</span><span class="ff-small ff-muted">' + FF.esc(FF.ui.fmtDate(d.created_at || d.updated_at)) + '</span></div>' +
          '<div class="ff-toolbar" style="gap:4px;margin-top:4px">' +
            '<button class="ff-btn primary sm" data-open="' + d.id + '">Open</button>' +
            '<button class="ff-btn ghost sm" data-vec="' + d.id + '" title="Edit in 2D Vector Studio">2D</button>' +
            '<button class="ff-btn ghost sm" data-3d="' + d.id + '" title="Open in Pattern & 3D">3D</button>' +
            '<button class="ff-btn ghost sm" data-dup="' + d.id + '" title="Save variation">Duplicate</button>' +
            '<button class="ff-btn ghost sm" data-del="' + d.id + '" title="Delete">✕</button>' +
          '</div>' +
        '</div></article>';
    }).join('') + '</div>';
    bindDesignCards(box);
  }

  function bindDesignCards(box) {
    state.designs.forEach(function (d) {
      var holder = box.querySelector('[data-thumb="' + d.id + '"]');
      if (holder) FF.ui.renderSVGInto(holder, (d.illustrations && d.illustrations.front) || '');
    });
    box.querySelectorAll('[data-cmp]').forEach(function (cb) {
      cb.onchange = function () {
        var id = Number(cb.getAttribute('data-cmp'));
        var i = state.compareIds.indexOf(id);
        if (cb.checked && i < 0) {
          if (state.compareIds.length >= 4) { cb.checked = false; FF.toast('Compare up to 4 designs at a time', 'info'); return; }
          state.compareIds.push(id);
        } else if (!cb.checked && i >= 0) state.compareIds.splice(i, 1);
        state.root.querySelector('#col-compare-btn').textContent = 'Compare (' + state.compareIds.length + ')';
      };
    });
    box.querySelectorAll('[data-open]').forEach(function (b) { b.onclick = function () { openDesignDetail(findDesign(Number(b.getAttribute('data-open')))); }; });
    box.querySelectorAll('[data-vec]').forEach(function (b) {
      b.onclick = function () {
        var d = findDesign(Number(b.getAttribute('data-vec')));
        FF.state.selectDesign(d);
        if (FF.VectorStudio && FF.VectorStudio.loadDesign) FF.VectorStudio.loadDesign(d);
        FF.state.setView('vector');
      };
    });
    box.querySelectorAll('[data-3d]').forEach(function (b) {
      b.onclick = function () {
        var d = findDesign(Number(b.getAttribute('data-3d')));
        FF.state.selectDesign(d);
        if (FF.PatternStudio && FF.PatternStudio.loadDesign) FF.PatternStudio.loadDesign(d);
        if (FF.Studio3D && FF.Studio3D.updateFromDesign) FF.Studio3D.updateFromDesign(d);
        FF.state.setView('pattern3d');
      };
    });
    box.querySelectorAll('[data-dup]').forEach(function (b) {
      b.onclick = function () { duplicateDesign(Number(b.getAttribute('data-dup'))); };
    });
    box.querySelectorAll('[data-del]').forEach(function (b) {
      b.onclick = function () {
        var id = Number(b.getAttribute('data-del'));
        var d = findDesign(id);
        FF.ui.confirmDialog('Delete design?', 'Delete "' + (d ? d.name : id) + '" permanently from inventory? This cannot be undone.', async function () {
          try {
            await FF.api.del('/designs/' + id);
            if (FF.state.activeDesign() && FF.state.activeDesign().id === id) FF.state.selectDesign(null);
            FF.toast('Design deleted', 'success');
            loadAll();
          } catch (e) { FF.toast(e.message, 'error'); }
        });
      };
    });
  }

  function findDesign(id) {
    return state.designs.find(function (d) { return d.id === id; });
  }

  function openDesignDetail(d) {
    if (!d) return;
    FF.state.selectDesign(d);
    var ill = d.illustrations || {};
    FF.ui.modal({
      title: d.name,
      width: '900px',
      html: '<div class="ff-row mb-12"><span class="ff-badge info">' + FF.esc(d.category) + '</span>' + FF.ui.statusBadge(d.status) + '<span class="ff-badge">' + FF.esc(colName(d.collection_id)) + '</span><span class="ff-badge">' + FF.esc(d.season || '') + '</span></div>' +
        '<div class="ff-concept-views" style="max-width:640px">' +
          '<div class="ff-concept-view-box" id="dd-front">Front</div><div class="ff-concept-view-box" id="dd-back">Back</div><div class="ff-concept-view-box" id="dd-side">Side</div>' +
        '</div>' +
        '<p>' + FF.esc(d.description || '') + '</p>' +
        '<dl class="ff-kv" style="grid-template-columns:140px 1fr"><dt>Garment type</dt><dd>' + FF.esc(d.garment_type) + '</dd><dt>Silhouette</dt><dd>' + FF.esc(d.silhouette) + '</dd><dt>Neckline</dt><dd>' + FF.esc(d.neckline) + '</dd><dt>Sleeve</dt><dd>' + FF.esc(d.sleeve_design) + '</dd><dt>Fabric</dt><dd>' + FF.esc(d.fabric_name) + '</dd><dt>Pattern</dt><dd>' + FF.esc(d.pattern_direction) + '</dd><dt>Occasion</dt><dd>' + FF.esc(d.occasion) + '</dd></dl>' +
        '<div class="mb-12">' + FF.ui.swatchRow(d.color_palette) + '</div>' +
        '<div class="ff-field" style="max-width:240px"><label class="ff-label">Collection</label><select id="dd-col" class="ff-select"><option value="">Unassigned</option>' +
          state.collections.map(function (c) { return '<option value="' + c.id + '"' + (d.collection_id === c.id ? ' selected' : '') + '>' + FF.esc(c.name) + '</option>'; }).join('') + '</select></div>' +
        '<div class="ff-field" style="max-width:240px"><label class="ff-label">Status</label><select id="dd-status" class="ff-select">' +
          STATUSES.map(function (s) { return '<option value="' + s + '"' + (d.status === s ? ' selected' : '') + '>' + FF.esc(s) + '</option>'; }).join('') + '</select></div>' +
        '<div class="ff-toolbar mt-12"><button class="ff-btn primary sm" id="dd-save-meta">Save Changes</button>' +
          '<button class="ff-btn ghost sm" id="dd-vec">Edit in Vector Studio</button><button class="ff-btn ghost sm" id="dd-3d">Pattern &amp; 3D</button>' +
          '<button class="ff-btn ghost sm" id="dd-tech">Tech Pack &amp; Exports</button><button class="ff-btn ghost sm" id="dd-dup">Save as Variation</button>' +
          '<button class="ff-btn ghost sm" id="dd-pdf">Download Brief PDF</button></div>',
      onMount: function (body) {
        FF.ui.renderSVGInto(body.querySelector('#dd-front'), ill.front);
        FF.ui.renderSVGInto(body.querySelector('#dd-back'), ill.back);
        FF.ui.renderSVGInto(body.querySelector('#dd-side'), ill.side);
        body.querySelector('#dd-save-meta').onclick = async function () {
          try {
            var updated = await FF.api.put('/designs/' + d.id, {
              collection_id: Number(body.querySelector('#dd-col').value) || null,
              status: body.querySelector('#dd-status').value
            });
            FF.state.selectDesign(updated);
            FF.state.emit('design:saved', updated);
            FF.toast('Design updated', 'success');
            FF.ui.closeModal();
            loadAll();
          } catch (e) { FF.toast(e.message, 'error'); }
        };
        body.querySelector('#dd-vec').onclick = function () {
          FF.ui.closeModal();
          if (FF.VectorStudio && FF.VectorStudio.loadDesign) FF.VectorStudio.loadDesign(d);
          FF.state.setView('vector');
        };
        body.querySelector('#dd-3d').onclick = function () {
          FF.ui.closeModal();
          if (FF.PatternStudio && FF.PatternStudio.loadDesign) FF.PatternStudio.loadDesign(d);
          if (FF.Studio3D && FF.Studio3D.updateFromDesign) FF.Studio3D.updateFromDesign(d);
          FF.state.setView('pattern3d');
        };
        body.querySelector('#dd-tech').onclick = function () {
          FF.ui.closeModal();
          FF.state.setView('techpack');
          if (FF.TechPackView && FF.TechPackView.loadDesign) FF.TechPackView.loadDesign(d.id);
        };
        body.querySelector('#dd-dup').onclick = function () { FF.ui.closeModal(); duplicateDesign(d.id); };
        body.querySelector('#dd-pdf').onclick = function () { FF.download(FF.api.downloadUrl('/export/designs/' + d.id + '/brief.pdf'), 'design-brief-' + d.id + '.pdf'); };
      }
    });
  }

  async function duplicateDesign(id) {
    try {
      var created = await FF.api.post('/designs/' + id + '/duplicate', {});
      FF.toast('Created variation: ' + created.name, 'success');
      FF.state.emit('design:saved', created);
      loadAll();
    } catch (e) { FF.toast(e.message, 'error'); }
  }

  async function runCompare() {
    if (state.compareIds.length < 2 || state.compareIds.length > 4) {
      FF.toast('Select 2 to 4 designs using the Compare checkboxes first', 'info');
      return;
    }
    try {
      var r = await FF.api.post('/designs/compare', { ids: state.compareIds });
      FF.ui.modal({
        title: 'Design Variation Comparison',
        width: '960px',
        html: '<div style="overflow-x:auto"><table class="ff-table"><thead><tr><th>Attribute</th>' + r.designs.map(function (d) {
          return '<th>' + FF.esc(d.name) + '<div class="cmp-ill" data-cid="' + d.id + '" style="max-width:130px;margin-top:6px"></div></th>';
        }).join('') + '</tr></thead><tbody>' +
          r.rows.map(function (row) {
            return '<tr><td><strong>' + FF.esc(row.label) + '</strong></td>' + row.values.map(function (v) {
              if (Array.isArray(v)) return '<td>' + FF.ui.swatchRow(v) + '</td>';
              return '<td>' + FF.esc(v == null ? '—' : v) + '</td>';
            }).join('') + '</tr>';
          }).join('') + '</tbody></table></div>',
        onMount: function (body) {
          body.querySelectorAll('.cmp-ill').forEach(function (el) {
            var d = r.designs.find(function (x) { return x.id === Number(el.getAttribute('data-cid')); });
            if (d && d.illustrations) FF.ui.renderSVGInto(el, d.illustrations.front);
          });
        }
      });
    } catch (e) { FF.toast(e.message, 'error'); }
  }

  function renderCollectionsContent() {
    var box = state.root.querySelector('#col-content');
    if (!box) return;
    var sorted = state.collections.slice().sort(function (a, b) {
      var ia = NAMED_ORDER.indexOf(a.name), ib = NAMED_ORDER.indexOf(b.name);
      ia = ia < 0 ? 99 : ia; ib = ib < 0 ? 99 : ib;
      return ia !== ib ? ia - ib : a.id - b.id;
    });
    box.innerHTML = '<div class="ff-grid">' + sorted.map(function (c) {
      var previews = (c.preview_svgs || []).slice(0, 4);
      return '<article class="ff-card" style="padding:14px">' +
        '<div class="ff-row" style="justify-content:space-between"><div class="ff-eyebrow">' + FF.esc(c.season || 'All seasons') + '</div><span class="ff-badge accent">' + c.design_count + ' looks</span></div>' +
        '<h3 class="ff-h2">' + FF.esc(c.name) + '</h3>' +
        '<div class="ff-small ff-muted" style="min-height:34px">' + FF.esc(c.theme || c.description || c.aesthetic || '') + '</div>' +
        '<div class="ff-grid" style="grid-template-columns:1fr 1fr;gap:6px;margin:10px 0;background:var(--surface-2);padding:6px;border-radius:8px">' +
          [0, 1, 2, 3].map(function (i) { return '<div class="ff-thumb" style="aspect-ratio:4/4.5;background:#fff" data-cprev="' + c.id + '-' + i + '"></div>'; }).join('') +
        '</div>' +
        '<div class="mb-8">' + FF.ui.swatchRow(c.palette || []) + '</div>' +
        '<div class="ff-toolbar" style="gap:5px"><button class="ff-btn primary sm" data-col-open="' + c.id + '">Open Collection</button>' +
        '<button class="ff-btn ghost sm" data-col-pdf="' + c.id + '">PDF Summary</button>' +
        '<button class="ff-btn ghost sm" data-col-edit="' + c.id + '">Edit</button></div>' +
      '</article>';
    }).join('') + '</div>';
    sorted.forEach(function (c) {
      (c.preview_svgs || []).slice(0, 4).forEach(function (svg, i) {
        var el = box.querySelector('[data-cprev="' + c.id + '-' + i + '"]');
        if (el) FF.ui.renderSVGInto(el, svg);
      });
      for (var i = (c.preview_svgs || []).length; i < 4; i++) {
        var ph = box.querySelector('[data-cprev="' + c.id + '-' + i + '"]');
        if (ph) ph.innerHTML = '<span class="ff-muted ff-small">—</span>';
      }
    });
    box.querySelectorAll('[data-col-open]').forEach(function (b) { b.onclick = function () { openCollectionDetail(Number(b.getAttribute('data-col-open'))); }; });
    box.querySelectorAll('[data-col-pdf]').forEach(function (b) { b.onclick = function () { FF.download(FF.api.downloadUrl('/export/collections/' + b.getAttribute('data-col-pdf') + '/summary.pdf')); }; });
    box.querySelectorAll('[data-col-edit]').forEach(function (b) { b.onclick = function () { openCollectionModal(findCol(Number(b.getAttribute('data-col-edit')))); }; });
  }

  function findCol(id) { return state.collections.find(function (c) { return c.id === id; }); }

  function openCollectionDetail(id) {
    Promise.all([FF.api.get('/collections/' + id), FF.api.get('/collections/' + id + '/summary')]).then(function (r) {
      var c = r[0], s = r[1];
      FF.ui.modal({
        title: c.name + ' — Collection Board',
        width: '960px',
        html: '<div class="ff-split mb-12"><div class="ff-field"><label class="ff-label">Season</label><input id="cse" class="ff-input" value="' + FF.esc(c.season || '') + '" /></div>' +
          '<div class="ff-field"><label class="ff-label">Theme</label><input id="cth" class="ff-input" value="' + FF.esc(c.theme || '') + '" /></div></div>' +
          '<div class="ff-field"><label class="ff-label">Aesthetic / Direction</label><input id="cae" class="ff-input" value="' + FF.esc(c.aesthetic || '') + '" /></div>' +
          '<div class="ff-row mb-12" style="justify-content:space-between"><div>' + FF.ui.swatchRow(c.palette || []) + '</div><span class="ff-badge accent">' + c.design_count + ' designs</span></div>' +
          '<div class="ff-h3">Lineup</div>' +
          '<div class="ff-grid">' + (c.designs || []).map(function (d) {
            return '<div class="ff-card" style="padding:8px"><div class="ff-thumb" style="aspect-ratio:4/4.2" data-cd="' + d.id + '"></div><div class="ff-small mt-8" style="font-weight:700">' + FF.esc(d.name) + '</div><div class="ff-row" style="justify-content:space-between;margin-top:4px"><button class="ff-btn ghost sm" data-cd-open="' + d.id + '">Inspect</button><button class="ff-btn ghost sm" data-cd-rm="' + d.id + '">Remove</button></div></div>';
          }).join('') + '</div>' +
          '<div class="ff-h3 mt-16">Add Existing Designs to Collection</div><div class="ff-row" style="max-height:110px;overflow:auto;align-items:flex-start">' +
          state.designs.filter(function (d) { return d.collection_id !== id; }).map(function (d) {
            return '<label class="ff-chip" style="font-size:11px"><input type="checkbox" value="' + d.id + '" class="cadd-cb" />' + FF.esc(d.name) + '</label>';
          }).join('') + '</div>' +
          '<div class="ff-toolbar mt-16"><button class="ff-btn primary sm" id="c-save">Save Collection</button>' +
          '<button class="ff-btn ghost sm" id="c-pdf">Summary PDF</button><button class="ff-btn ghost sm" id="c-md">Summary Markdown</button>' +
          '<button class="ff-btn ghost sm" id="c-mood">Generate Moodboard</button>' +
          '<button class="ff-btn danger sm" style="margin-left:auto" id="c-del">Delete Collection</button></div>',
        onMount: function (body) {
          (c.designs || []).forEach(function (d) {
            var el = body.querySelector('[data-cd="' + d.id + '"]');
            if (el && d.illustrations) FF.ui.renderSVGInto(el, d.illustrations.front);
          });
          body.querySelectorAll('[data-cd-open]').forEach(function (b) {
            b.onclick = function () {
              FF.ui.closeModal();
              openDesignDetail(state.designs.find(function (x) { return x.id === Number(b.getAttribute('data-cd-open')); }));
            };
          });
          body.querySelectorAll('[data-cd-rm]').forEach(function (b) {
            b.onclick = async function () {
              try {
                await FF.api.put('/collections/' + id, { remove_design_ids: [Number(b.getAttribute('data-cd-rm'))] });
                FF.toast('Removed from collection', 'success');
                FF.ui.closeModal();
                await loadAll();
                openCollectionDetail(id);
              } catch (e) { FF.toast(e.message, 'error'); }
            };
          });
          body.querySelector('#c-save').onclick = async function () {
            var addIds = Array.prototype.slice.call(body.querySelectorAll('.cadd-cb:checked')).map(function (x) { return Number(x.value); });
            try {
              await FF.api.put('/collections/' + id, {
                season: body.querySelector('#cse').value,
                theme: body.querySelector('#cth').value,
                aesthetic: body.querySelector('#cae').value,
                assign_design_ids: addIds
              });
              FF.toast('Collection saved', 'success');
              FF.ui.closeModal();
              loadAll();
            } catch (e) { FF.toast(e.message, 'error'); }
          };
          body.querySelector('#c-pdf').onclick = function () { FF.download(FF.api.downloadUrl('/export/collections/' + id + '/summary.pdf')); };
          body.querySelector('#c-md').onclick = function () { FF.download(FF.api.downloadUrl('/export/collections/' + id + '/summary.md')); };
          body.querySelector('#c-mood').onclick = async function () {
            try {
              var board = await FF.api.post('/moodboards/auto-compose', {
                moodboard_name: c.name + ' — Season Mood',
                aesthetic: c.aesthetic || c.theme || c.name,
                season: c.season || 'SS27',
                palette: (c.palette && c.palette.length ? c.palette : (s.palettes && s.palettes[0]) || undefined),
                save: true
              });
              FF.ui.closeModal();
              FF.state.set('activeMoodboardId', board.id);
              FF.toast('Moodboard "' + board.name + '" created — opening Moodboard Studio', 'success');
              FF.state.setView('moodboard');
              FF.state.emit('moodboard:select', board.id);
            } catch (e) { FF.toast(e.message, 'error'); }
          };
          body.querySelector('#c-del').onclick = function () {
            FF.ui.confirmDialog('Delete collection?', 'Delete "' + c.name + '"? Designs inside remain in your inventory as unassigned.', async function () {
              try {
                await FF.api.del('/collections/' + id);
                FF.toast('Collection deleted', 'success');
                loadAll();
              } catch (e) { FF.toast(e.message, 'error'); }
            });
          };
        }
      });
    }).catch(function (e) { FF.toast(e.message, 'error'); });
  }

  function openCollectionModal(existing) {
    FF.ui.modal({
      title: existing ? 'Edit Collection' : 'Create Collection',
      width: '540px',
      html: '<div class="ff-field"><label class="ff-label">Name *</label><input id="nc-name" class="ff-input" value="' + FF.esc(existing ? existing.name : '') + '" /></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Season</label><input id="nc-season" class="ff-input" value="' + FF.esc(existing ? existing.season : 'AW27') + '" /></div>' +
        '<div class="ff-field"><label class="ff-label">Aesthetic</label><input id="nc-aes" class="ff-input" value="' + FF.esc(existing ? existing.aesthetic : '') + '" /></div></div>' +
        '<div class="ff-field"><label class="ff-label">Theme</label><input id="nc-theme" class="ff-input" value="' + FF.esc(existing ? existing.theme : '') + '" /></div>' +
        '<div class="ff-field"><label class="ff-label">Description</label><textarea id="nc-desc" class="ff-textarea" rows="2">' + FF.esc(existing ? existing.description : '') + '</textarea></div>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="nc-save">Save</button></div>',
      onMount: function (body) {
        body.querySelector('#nc-save').onclick = async function () {
          var payload = {
            name: body.querySelector('#nc-name').value.trim(),
            season: body.querySelector('#nc-season').value.trim(),
            aesthetic: body.querySelector('#nc-aes').value.trim(),
            theme: body.querySelector('#nc-theme').value.trim(),
            description: body.querySelector('#nc-desc').value.trim()
          };
          if (!payload.name) { FF.toast('Collection name is required', 'error'); return; }
          try {
            if (existing) await FF.api.put('/collections/' + existing.id, payload);
            else await FF.api.post('/collections', payload);
            FF.ui.closeModal();
            FF.toast('Collection saved', 'success');
            loadAll();
          } catch (e) { FF.toast(e.message, 'error'); }
        };
      }
    });
  }

  function openAutoBoardModal() {
    FF.ui.modal({
      title: 'Auto-Compose Seasonal Moodboard',
      width: '500px',
      html: '<div class="ff-field"><label class="ff-label">Board name</label><input id="ab-name" class="ff-input" value="Capsule Inspiration Board" /></div>' +
        '<div class="ff-field"><label class="ff-label">Aesthetic</label><input id="ab-aes" class="ff-input" value="Modern Atelier" /></div>' +
        '<div class="ff-field"><label class="ff-label">Occasion</label><input id="ab-occ" class="ff-input" value="Day to Evening" /></div>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="ab-run">Compose</button></div>',
      onMount: function (body) {
        body.querySelector('#ab-run').onclick = async function () {
          try {
            var b = await FF.api.post('/moodboards/auto-compose', {
              moodboard_name: body.querySelector('#ab-name').value,
              aesthetic: body.querySelector('#ab-aes').value,
              occasion: body.querySelector('#ab-occ').value,
              save: true
            });
            FF.ui.closeModal();
            FF.state.set('activeMoodboardId', b.id);
            FF.state.setView('moodboard');
            FF.state.emit('moodboard:select', b.id);
            FF.toast('Moodboard composed', 'success');
          } catch (e) { FF.toast(e.message, 'error'); }
        };
      }
    });
  }

  function openNewDesignModal() {
    FF.ui.modal({
      title: 'Create New Design',
      width: '640px',
      html: '<div class="ff-split"><div class="ff-field"><label class="ff-label">Design name *</label><input id="nd-name" class="ff-input" placeholder="e.g. Atelier Wrap Coat" /></div>' +
        '<div class="ff-field"><label class="ff-label">Category</label><select id="nd-cat" class="ff-select">' + CATEGORIES.map(function (c) { return '<option value="' + c + '">' + c + '</option>'; }).join('') + '</select></div></div>' +
        '<div class="ff-field"><label class="ff-label">Garment type</label><input id="nd-type" class="ff-input" placeholder="belted wrap coat" /></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Silhouette</label><select id="nd-sil" class="ff-select"><option>tailored</option><option>fitted</option><option>A-line</option><option>straight</option><option>fluid</option><option>oversized</option></select></div>' +
        '<div class="ff-field"><label class="ff-label">Neckline / Collar</label><input id="nd-neck" class="ff-input" value="round jewel" /></div></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Sleeve design</label><input id="nd-slv" class="ff-input" value="long set-in sleeve" /></div>' +
        '<div class="ff-field"><label class="ff-label">Fabric name</label><input id="nd-fab" class="ff-input" value="Cotton Gabardine" /></div></div>' +
        '<div class="ff-row mb-12"><label class="ff-small">Primary <input type="color" id="nd-c0" value="#7e2636" /></label><label class="ff-small">Secondary <input type="color" id="nd-c1" value="#2b2d36" /></label><label class="ff-small">Accent <input type="color" id="nd-c2" value="#c9b48f" /></label></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Collection</label><select id="nd-col" class="ff-select"><option value="">Unassigned</option>' + state.collections.map(function (c) { return '<option value="' + c.id + '">' + FF.esc(c.name) + '</option>'; }).join('') + '</select></div>' +
        '<div class="ff-field"><label class="ff-label">Season</label><input id="nd-season" class="ff-input" value="AW27" /></div></div>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="nd-save">Create Design</button></div>',
      onMount: function (body) {
        body.querySelector('#nd-save').onclick = async function () {
          var name = body.querySelector('#nd-name').value.trim();
          if (!name) { FF.toast('Design name is required', 'error'); return; }
          try {
            var d = await FF.api.post('/designs', {
              name: name,
              category: body.querySelector('#nd-cat').value,
              garment_type: body.querySelector('#nd-type').value || name,
              silhouette: body.querySelector('#nd-sil').value,
              neckline: body.querySelector('#nd-neck').value,
              sleeve_design: body.querySelector('#nd-slv').value,
              fabric_name: body.querySelector('#nd-fab').value,
              color_palette: [body.querySelector('#nd-c0').value, body.querySelector('#nd-c1').value, body.querySelector('#nd-c2').value],
              collection_id: Number(body.querySelector('#nd-col').value) || null,
              season: body.querySelector('#nd-season').value,
              status: 'Concept',
              source: 'manual'
            });
            FF.ui.closeModal();
            FF.state.selectDesign(d);
            FF.toast('Created design: ' + d.name, 'success');
            loadAll();
          } catch (e) { FF.toast(e.message, 'error'); }
        };
      }
    });
  }

  FF.CollectionsView = {
    init: function () {
      state.root = document.getElementById('collections-root');
      if (!state.root) return;
      loadAll();
      FF.state.on('design:saved', function () {
        if (state.root) loadAll();
      });
      FF.state.on('view:changed', function (v) {
        if (v === 'collections') {
          var gs = document.getElementById('ff-global-search');
          if (gs && gs.value !== state.filters.q) {
            state.filters.q = gs.value;
            if (state.root) reloadDesignsOnly();
          }
        }
      });
      var gs = document.getElementById('ff-global-search');
      if (gs) gs.addEventListener('input', function () {
        if (FF.state.get('view') === 'collections' && state.filters.q !== gs.value) {
          state.filters.q = gs.value;
          reloadDesignsOnly();
        }
      });
    },
    reload: loadAll
  };
})();
