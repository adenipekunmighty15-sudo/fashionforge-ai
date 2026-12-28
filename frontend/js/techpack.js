/* FashionForge AI — Technical Documentation, Tech Packs, BOM, Specs & Exports. */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var state = { root: null, designs: [], techpack: null, designId: null, tab: 'brief', dirty: false };
  var SIZES = ['XS', 'S', 'M', 'L', 'XL', 'XXL'];

  function escLines(arr) { return (Array.isArray(arr) ? arr : []).map(function (x) { return String(x); }).join('\n'); }
  function fromLines(text) { return String(text || '').split(/\r?\n/).map(function (s) { return s.trim(); }).filter(Boolean); }

  async function loadDesigns(preferredId) {
    try {
      state.designs = await FF.api.get('/designs');
      var sel = state.root.querySelector('#tp-design');
      sel.innerHTML = state.designs.map(function (d) {
        return '<option value="' + d.id + '">' + FF.esc(d.name) + ' (' + FF.esc(d.category || '') + ')</option>';
      }).join('');
      var active = FF.state.activeDesign();
      var id = preferredId || (active && active.id) || (state.designs[0] && state.designs[0].id);
      if (id) {
        state.designId = Number(id);
        sel.value = String(id);
        await loadTechPack(state.designId);
      } else {
        state.techpack = null;
        renderBody();
      }
    } catch (e) { FF.toast('Tech pack load error: ' + e.message, 'error'); }
  }

  async function loadTechPack(id) {
    state.designId = id;
    try {
      state.techpack = await FF.api.get('/designs/' + id + '/techpack');
      state.dirty = false;
      renderBody();
    } catch (e) { FF.toast('Could not load tech pack: ' + e.message, 'error'); }
  }

  function render() {
    state.root.innerHTML =
      '<div class="ff-card mb-12"><div class="ff-row" style="justify-content:space-between">' +
        '<div style="flex:1;min-width:240px"><div class="ff-eyebrow">Technical Documentation</div>' +
        '<div class="ff-toolbar mt-8"><select id="tp-design" class="ff-select" style="max-width:340px"></select>' +
        '<button class="ff-btn primary" id="tp-save">Save Tech Pack</button>' +
        '<button class="ff-btn ghost" id="tp-regen">Regenerate Draft</button></div></div>' +
        '<div id="tp-meta" class="ff-small ff-muted"></div>' +
      '</div></div>' +
      '<div id="tp-body"></div>';

    state.root.querySelector('#tp-design').onchange = function (e) {
      if (state.dirty) {
        FF.ui.confirmDialog('Discard unsaved edits?', 'You have unsaved tech pack edits. Discard them and load another design?', function () {
          loadTechPack(Number(e.target.value));
        });
        e.target.value = String(state.designId || '');
      } else loadTechPack(Number(e.target.value));
    };
    state.root.querySelector('#tp-save').onclick = saveTechPack;
    state.root.querySelector('#tp-regen').onclick = function () {
      if (!state.designId) return;
      FF.ui.confirmDialog('Regenerate draft?', 'Regenerate tech pack sections from the current design spec? Non-null costing values you entered are preserved.', async function () {
        try {
          state.techpack = await FF.api.post('/designs/' + state.designId + '/techpack/regenerate', { preserve_notes: false });
          state.dirty = false;
          renderBody();
          FF.toast('Draft regenerated from current design', 'success');
        } catch (e) { FF.toast(e.message, 'error'); }
      });
    };
    loadDesigns();
  }

  function renderBody() {
    var body = state.root.querySelector('#tp-body');
    var meta = state.root.querySelector('#tp-meta');
    var tp = state.techpack;
    if (!tp) {
      body.innerHTML = '<div class="ff-empty">Create or select a design first to build its tech pack.</div>';
      meta.textContent = '';
      return;
    }
    meta.innerHTML = '<span class="ff-badge accent">Version ' + FF.esc(tp.version || '0.1-draft') + '</span> Updated ' + FF.esc(FF.ui.fmtDate(tp.updated_at || tp.generated_at)) + (state.dirty ? ' · <span class="ff-badge warn">Unsaved changes</span>' : '');
    var tabs = [
      ['brief', 'Design Brief'], ['bom', 'Bill of Materials'], ['measurements', 'Measurement Spec (XS–XXL)'],
      ['construction', 'Construction & Seams'], ['care', 'Care, Labels & QC'], ['costing', 'Costing'], ['exports', 'Exports & Downloads']
    ];
    body.innerHTML = '<div class="ff-tabs">' + tabs.map(function (t) {
      return '<button class="ff-tab' + (state.tab === t[0] ? ' active' : '') + '" data-tptab="' + t[0] + '">' + t[1] + '</button>';
    }).join('') + '</div><div id="tp-tab-body"></div>' +
      '<div class="ff-disclaimer mt-12">' + (tp.disclaimers || []).map(function (d) { return '<div>• ' + FF.esc(d) + '</div>'; }).join('') + '</div>';

    body.querySelectorAll('[data-tptab]').forEach(function (b) {
      b.onclick = function () { collectCurrentTab(); state.tab = b.getAttribute('data-tptab'); renderBody(); };
    });

    var pane = body.querySelector('#tp-tab-body');
    if (state.tab === 'brief') {
      pane.innerHTML = '<div class="ff-card"><div class="ff-split">' +
        field('title', 'Document title', tp.title) +
        '<div class="ff-field"><label class="ff-label">Season</label><input class="ff-input" value="' + FF.esc(tp.season || '') + '" disabled /></div></div>' +
        '<div class="ff-field"><label class="ff-label">Design brief</label><textarea class="ff-textarea" data-tp="design_brief" rows="3">' + FF.esc(tp.design_brief) + '</textarea></div>' +
        '<div class="ff-field"><label class="ff-label">Garment description</label><textarea class="ff-textarea" data-tp="garment_description" rows="3">' + FF.esc(tp.garment_description) + '</textarea></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Target audience</label><input class="ff-input" data-tp="target_audience" value="' + FF.esc(tp.target_audience || '') + '" /></div>' +
        '<div class="ff-field"><label class="ff-label">Occasion</label><input class="ff-input" value="' + FF.esc(tp.occasion || '') + '" disabled /></div></div>' +
        '<div class="ff-field"><label class="ff-label">Technical notes</label><textarea class="ff-textarea" data-tp="tech_notes" rows="3">' + FF.esc(tp.tech_notes || '') + '</textarea></div>' +
        '<div class="ff-field"><label class="ff-label">Production notes</label><textarea class="ff-textarea" data-tp="production_notes" rows="3">' + FF.esc(tp.production_notes || '') + '</textarea></div></div>';
      bindTextFields(pane);
    } else if (state.tab === 'bom') {
      pane.innerHTML = '<div class="ff-card"><div class="ff-toolbar mb-12"><h3 class="ff-h3" style="margin:0">Bill of Materials</h3><span class="ff-spacer"></span><button class="ff-btn ghost sm" id="bom-add">+ Add Material / Trim</button></div>' +
        '<div class="ff-scroll"><table class="ff-table"><thead><tr><th>Component</th><th>Material</th><th>Specification</th><th>Placement</th><th>Qty</th><th>Unit</th><th>Notes</th><th></th></tr></thead><tbody id="bom-rows">' +
        (tp.materials_bom || []).map(function (m, i) {
          return '<tr data-bom="' + i + '">' +
            '<td><input class="ff-input" data-bf="component" value="' + FF.esc(m.component) + '" /></td>' +
            '<td><input class="ff-input" data-bf="material" value="' + FF.esc(m.material) + '" /></td>' +
            '<td><input class="ff-input" data-bf="specification" value="' + FF.esc(m.specification || '') + '" /></td>' +
            '<td><input class="ff-input" data-bf="placement" value="' + FF.esc(m.placement || '') + '" /></td>' +
            '<td><input class="ff-input" type="number" step="0.1" data-bf="qty_estimate" value="' + FF.esc(m.qty_estimate) + '" style="width:70px" /></td>' +
            '<td><input class="ff-input" data-bf="unit" value="' + FF.esc(m.unit || 'm') + '" style="width:56px" /></td>' +
            '<td><input class="ff-input" data-bf="notes" value="' + FF.esc(m.notes || '') + '" /></td>' +
            '<td><button class="ff-btn ghost sm" data-bom-rm="' + i + '">✕</button></td></tr>';
        }).join('') + '</tbody></table></div>' +
        '<p class="ff-small ff-muted mt-8">All BOM items are planning estimates (supplier_verified: false). Confirm composition and consumption with mill certificates and a sample marker.</p></div>';
      bindBom(pane);
    } else if (state.tab === 'measurements') {
      var ms = tp.measurement_spec || { rows: [] };
      var sizes = ms.sizes || SIZES;
      pane.innerHTML = '<div class="ff-card"><div class="ff-toolbar mb-12"><h3 class="ff-h3" style="margin:0">Measurement Specification (Unit: ' + FF.esc(ms.unit || 'cm') + ', Base: ' + FF.esc(ms.base_size || 'M') + ')</h3><span class="ff-spacer"></span>' +
        '<button class="ff-btn ghost sm" id="ms-regrade">Regrade from Base M (planning rule)</button></div>' +
        '<div class="ff-scroll"><table class="ff-table"><thead><tr><th>Point of Measure (POM)</th><th>Base cm</th><th>Tol ±</th>' + sizes.map(function (s) { return '<th>' + s + '</th>'; }).join('') + '</tr></thead><tbody>' +
        (ms.rows || []).map(function (r, i) {
          return '<tr data-msrow="' + i + '"><td><input class="ff-input" data-msf="pom" value="' + FF.esc(r.pom) + '" /></td>' +
            '<td><input class="ff-input" type="number" step="0.1" data-msf="base_cm" value="' + FF.esc(r.base_cm) + '" style="width:70px" /></td>' +
            '<td><input class="ff-input" type="number" step="0.1" data-msf="tolerance_cm" value="' + FF.esc(r.tolerance_cm) + '" style="width:62px" /></td>' +
            sizes.map(function (s) { return '<td><input class="ff-input" type="number" step="0.1" data-msg="' + s + '" value="' + FF.esc(r.graded && r.graded[s] !== undefined ? r.graded[s] : r.base_cm) + '" style="width:66px" /></td>'; }).join('') + '</tr>';
        }).join('') + '</tbody></table></div>' +
        '<div class="ff-disclaimer mt-12">Parametric planning spec from estimated measurements — NOT professionally verified production patterns or graded specs. Fit a toile/muslin and confirm with a professional pattern maker before grading for production.</div></div>';
      pane.querySelector('#ms-regrade').onclick = function () {
        collectMeasurements();
        (tp.measurement_spec.rows || []).forEach(function (r) {
          var label = String(r.pom || '').toLowerCase();
          var step = /length|sleeve|inseam|outseam/.test(label) ? 1.0 : (/neck/.test(label) ? 0.5 : 2.0);
          if (!r.graded) r.graded = {};
          sizes.forEach(function (s, si) { r.graded[s] = Math.round(((r.base_cm || 0) + (si - 2) * step) * 10) / 10; });
        });
        state.dirty = true;
        renderBody();
        FF.toast('Planning grade rules applied (illustrative only — verify with pattern maker)');
      };
    } else if (state.tab === 'construction') {
      pane.innerHTML = '<div class="ff-split"><div class="ff-card"><div class="ff-h3">Construction Sequence (one step per line)</div>' +
        '<textarea class="ff-textarea" id="cs-notes" rows="16">' + FF.esc(escLines(tp.construction_notes)) + '</textarea></div>' +
        '<div class="ff-card"><div class="ff-toolbar mb-8"><h3 class="ff-h3" style="margin:0">Stitching & Seam Schedule</h3><span class="ff-spacer"></span><button class="ff-btn ghost sm" id="st-add">+ Row</button></div>' +
        '<div class="ff-scroll"><table class="ff-table"><thead><tr><th>Area</th><th>Stitch</th><th>Seam</th><th>SPI</th><th>Notes</th><th></th></tr></thead><tbody id="st-rows">' +
        (tp.stitching_and_seams || []).map(function (s, i) {
          return '<tr data-st="' + i + '"><td><input class="ff-input" data-stf="area" value="' + FF.esc(s.area) + '" /></td><td><input class="ff-input" data-stf="stitch" value="' + FF.esc(s.stitch) + '" /></td><td><input class="ff-input" data-stf="seam" value="' + FF.esc(s.seam) + '" /></td><td><input class="ff-input" data-stf="spi" value="' + FF.esc(s.spi) + '" style="width:54px" /></td><td><input class="ff-input" data-stf="notes" value="' + FF.esc(s.notes || '') + '" /></td><td><button class="ff-btn ghost sm" data-st-rm="' + i + '">✕</button></td></tr>';
        }).join('') + '</tbody></table></div></div></div>';
      pane.querySelector('#cs-notes').oninput = function (e) { tp.construction_notes = fromLines(e.target.value); state.dirty = true; };
      bindStitches(pane);
    } else if (state.tab === 'care') {
      pane.innerHTML = '<div class="ff-grid-2" style="grid-template-columns:repeat(auto-fit,minmax(280px,1fr))">' +
        '<div class="ff-card"><div class="ff-h3">Care Instructions (one per line)</div><textarea class="ff-textarea" data-list="care_instructions" rows="6">' + FF.esc(escLines(tp.care_instructions)) + '</textarea></div>' +
        '<div class="ff-card"><div class="ff-h3">Label & Packaging</div><textarea class="ff-textarea" data-list="label_packaging" rows="6">' + FF.esc(escLines(tp.label_packaging)) + '</textarea></div>' +
        '<div class="ff-card"><div class="ff-h3">Quality Checkpoints</div><textarea class="ff-textarea" data-list="quality_checkpoints" rows="6">' + FF.esc(escLines(tp.quality_checkpoints)) + '</textarea></div></div>';
      pane.querySelectorAll('[data-list]').forEach(function (ta) {
        ta.oninput = function () { tp[ta.getAttribute('data-list')] = fromLines(ta.value); state.dirty = true; };
      });
    } else if (state.tab === 'costing') {
      var c = tp.costing || {};
      function nval(v) { return v === null || v === undefined ? '' : v; }
      pane.innerHTML = '<div class="ff-card" style="max-width:680px"><div class="ff-h3">Costing Worksheet</div>' +
        '<p class="ff-small ff-muted">Only enter costs you have actually received from suppliers. Fields are left empty (null) by default — FashionForge never invents prices.</p>' +
        '<div class="ff-toolbar mb-12"><label class="ff-label" style="margin:0">Currency <input class="ff-input" id="co-cur" value="' + FF.esc(c.currency || 'USD') + '" style="width:90px;display:inline-block" /></label></div>' +
        '<div class="ff-grid-3">' +
          '<div class="ff-field"><label class="ff-label">Fabric cost / unit</label><input type="number" step="0.01" class="ff-input" id="co-fab" value="' + nval(c.fabric_cost_per_unit) + '" placeholder="Supplier quote" /></div>' +
          '<div class="ff-field"><label class="ff-label">Trim cost / unit</label><input type="number" step="0.01" class="ff-input" id="co-trm" value="' + nval(c.trim_cost_per_unit) + '" placeholder="Supplier quote" /></div>' +
          '<div class="ff-field"><label class="ff-label">Labor (CMT) / unit</label><input type="number" step="0.01" class="ff-input" id="co-lab" value="' + nval(c.labor_cost_per_unit) + '" placeholder="Workshop quote" /></div>' +
        '</div>' +
        '<div class="ff-field"><label class="ff-label">Costing notes</label><textarea class="ff-textarea" id="co-notes" rows="3">' + FF.esc(c.notes || '') + '</textarea></div>' +
        '<div id="co-sum" class="ff-badge info"></div></div>';
      function calc() {
        var vals = ['co-fab', 'co-trm', 'co-lab'].map(function (id) {
          var v = pane.querySelector('#' + id).value;
          return v === '' ? null : Number(v);
        });
        tp.costing = tp.costing || {};
        tp.costing.fabric_cost_per_unit = vals[0];
        tp.costing.trim_cost_per_unit = vals[1];
        tp.costing.labor_cost_per_unit = vals[2];
        tp.costing.currency = pane.querySelector('#co-cur').value || 'USD';
        tp.costing.notes = pane.querySelector('#co-notes').value;
        var nonNull = vals.filter(function (v) { return v !== null; });
        pane.querySelector('#co-sum').textContent = nonNull.length
          ? 'Sum of entered values: ' + nonNull.reduce(function (a, b) { return a + b; }, 0).toFixed(2) + ' ' + tp.costing.currency + ' (' + nonNull.length + '/3 quote components entered — not a verified costing)'
          : 'No supplier quotes entered yet.';
        state.dirty = true;
      }
      ['co-fab', 'co-trm', 'co-lab', 'co-cur', 'co-notes'].forEach(function (id) { pane.querySelector('#' + id).oninput = calc; });
      calc();
    } else if (state.tab === 'exports') {
      var exts = [
        ['brief.pdf', 'Design Brief PDF (vector flats + spec)'],
        ['techpack.pdf', 'Full Tech Pack PDF (multi-page)'],
        ['spec.json', 'Structured Specification JSON'],
        ['spec.md', 'Markdown Design Spec'],
        ['bom.csv', 'Bill of Materials CSV'],
        ['measurements.csv', 'Graded Measurements CSV'],
        ['pattern.svg', 'Parametric Pattern Sheet SVG'],
        ['techpack.zip', 'Complete Tech Pack ZIP Bundle']
      ];
      pane.innerHTML = '<div class="ff-card"><div class="ff-h3">Export Production Documentation for Design #' + tp.design_id + '</div>' +
        '<p class="ff-small ff-muted">If you edited fields above, click <strong>Save Tech Pack</strong> before exporting so PDFs/ZIPs reflect your latest edits.</p>' +
        '<div class="ff-grid-2" style="grid-template-columns:repeat(auto-fill,minmax(250px,1fr))">' +
        exts.map(function (e) {
          return '<button class="ff-card" style="text-align:left;cursor:pointer;padding:14px" data-exp="' + e[0] + '"><div style="font-weight:700;color:var(--accent)">' + FF.esc(e[1]) + '</div><div class="ff-small ff-muted mt-8 ff-mono">GET /api/export/designs/' + tp.design_id + '/' + e[0] + '</div></button>';
        }).join('') + '</div></div>';
      pane.querySelectorAll('[data-exp]').forEach(function (b) {
        b.onclick = function () { FF.download(FF.api.downloadUrl('/export/designs/' + state.designId + '/' + b.getAttribute('data-exp'))); };
      });
    }
  }

  function field(key, label, value) {
    return '<div class="ff-field"><label class="ff-label">' + FF.esc(label) + '</label><input class="ff-input" data-tp="' + key + '" value="' + FF.esc(value || '') + '" /></div>';
  }

  function bindTextFields(pane) {
    pane.querySelectorAll('[data-tp]').forEach(function (el) {
      el.oninput = function () { state.techpack[el.getAttribute('data-tp')] = el.value; state.dirty = true; };
    });
  }

  function bindBom(pane) {
    pane.querySelectorAll('[data-bom]').forEach(function (tr) {
      var i = Number(tr.getAttribute('data-bom'));
      tr.querySelectorAll('[data-bf]').forEach(function (inp) {
        inp.oninput = function () {
          var k = inp.getAttribute('data-bf');
          state.techpack.materials_bom[i][k] = k === 'qty_estimate' ? (Number(inp.value) || 0) : inp.value;
          state.dirty = true;
        };
      });
    });
    pane.querySelectorAll('[data-bom-rm]').forEach(function (b) {
      b.onclick = function () { state.techpack.materials_bom.splice(Number(b.getAttribute('data-bom-rm')), 1); state.dirty = true; renderBody(); };
    });
    pane.querySelector('#bom-add').onclick = function () {
      state.techpack.materials_bom.push({ id: 'custom-' + Date.now(), component: 'Trim', material: '', specification: '', placement: '', qty_estimate: 1, unit: 'pc', notes: '', supplier_verified: false });
      state.dirty = true;
      renderBody();
    };
  }

  function collectMeasurements() {
    var pane = state.root.querySelector('#tp-tab-body');
    if (!pane || state.tab !== 'measurements' || !state.techpack) return;
    var rows = state.techpack.measurement_spec.rows || [];
    pane.querySelectorAll('[data-msrow]').forEach(function (tr) {
      var r = rows[Number(tr.getAttribute('data-msrow'))];
      if (!r) return;
      tr.querySelectorAll('[data-msf]').forEach(function (inp) {
        var k = inp.getAttribute('data-msf');
        r[k] = k === 'pom' ? inp.value : (Number(inp.value) || 0);
      });
      r.graded = r.graded || {};
      tr.querySelectorAll('[data-msg]').forEach(function (inp) { r.graded[inp.getAttribute('data-msg')] = Number(inp.value) || 0; });
    });
  }

  function bindStitches(pane) {
    pane.querySelectorAll('[data-st]').forEach(function (tr) {
      var i = Number(tr.getAttribute('data-st'));
      tr.querySelectorAll('[data-stf]').forEach(function (inp) {
        inp.oninput = function () { state.techpack.stitching_and_seams[i][inp.getAttribute('data-stf')] = inp.value; state.dirty = true; };
      });
    });
    pane.querySelectorAll('[data-st-rm]').forEach(function (b) {
      b.onclick = function () { state.techpack.stitching_and_seams.splice(Number(b.getAttribute('data-st-rm')), 1); state.dirty = true; renderBody(); };
    });
    pane.querySelector('#st-add').onclick = function () {
      state.techpack.stitching_and_seams = state.techpack.stitching_and_seams || [];
      state.techpack.stitching_and_seams.push({ area: 'New seam', stitch: '301 lockstitch', seam: 'SSa', spi: 12, notes: '' });
      state.dirty = true;
      renderBody();
    };
  }

  function collectCurrentTab() {
    collectMeasurements();
  }

  async function saveTechPack() {
    if (!state.techpack || !state.designId) return;
    collectCurrentTab();
    var tp = state.techpack;
    var payload = {
      version: tp.version,
      design_brief: tp.design_brief,
      garment_description: tp.garment_description,
      target_audience: tp.target_audience,
      materials_bom: tp.materials_bom,
      measurement_spec: tp.measurement_spec,
      construction_notes: tp.construction_notes,
      stitching_and_seams: tp.stitching_and_seams,
      care_instructions: tp.care_instructions,
      label_packaging: tp.label_packaging,
      production_notes: tp.production_notes,
      quality_checkpoints: tp.quality_checkpoints,
      tech_notes: tp.tech_notes,
      costing: tp.costing
    };
    try {
      state.techpack = await FF.api.put('/designs/' + state.designId + '/techpack', payload);
      state.dirty = false;
      renderBody();
      FF.toast('Tech pack saved (version ' + state.techpack.version + ')', 'success');
    } catch (e) { FF.toast('Save failed: ' + e.message, 'error'); }
  }

  FF.TechPackView = {
    init: function () {
      state.root = document.getElementById('techpack-root');
      if (!state.root) return;
      render();
      FF.state.on('design:selected', function (d) {
        if (d && d.id && state.root && FF.state.get('view') === 'techpack' && d.id !== state.designId && !state.dirty) {
          loadTechPack(d.id);
          var sel = state.root.querySelector('#tp-design');
          if (sel) sel.value = String(d.id);
        }
      });
      FF.state.on('design:saved', function () {
        if (state.root) loadDesigns(state.designId);
      });
    },
    loadDesign: function (id) {
      if (!state.root) return;
      var sel = state.root.querySelector('#tp-design');
      if (sel) sel.value = String(id);
      loadTechPack(Number(id));
    },
    saveCurrent: saveTechPack
  };
})();
