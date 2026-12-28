/* FashionForge AI — Fabric Intelligence Library (educational reference, recommendations, compatibility). */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var state = { root: null, fabrics: [], disclaimer: '', recs: null, filters: { q: '', weight: '', drape: '', stretch: '' } };

  async function loadFabrics() {
    try {
      var r = await FF.api.get('/fabrics', state.filters);
      state.fabrics = r.fabrics || [];
      state.disclaimer = r.disclaimer || '';
      renderGrid();
    } catch (e) { FF.toast('Fabric library error: ' + e.message, 'error'); }
  }

  function renderGrid() {
    var box = state.root.querySelector('#fab-grid');
    var cnt = state.root.querySelector('#fab-count');
    if (!box) return;
    if (cnt) cnt.textContent = state.fabrics.length + ' fabrics';
    if (!state.fabrics.length) {
      box.innerHTML = '<div class="ff-empty">No fabrics match these filters.</div>';
      return;
    }
    box.innerHTML = state.fabrics.map(function (f) {
      return '<article class="ff-card ff-design-card">' +
        '<div class="ff-thumb" style="aspect-ratio:16/9;padding:0" data-sw="' + FF.esc(f.id) + '"></div>' +
        '<div class="ff-design-card-body">' +
          '<div class="ff-row" style="justify-content:space-between;gap:4px"><span class="ff-badge info">' + FF.esc(f.category || 'textile') + '</span><span class="ff-small ff-muted">' + FF.esc(f.sheen || '') + ' sheen</span></div>' +
          '<div class="ff-design-card-title">' + FF.esc(f.name) + '</div>' +
          '<div class="ff-small ff-muted">' + FF.esc(f.fiber_composition || '') + '</div>' +
          '<div class="ff-row" style="gap:4px"><span class="ff-badge">' + FF.esc(f.weight || '') + '</span><span class="ff-badge">' + FF.esc(f.drape || '') + ' drape</span><span class="ff-badge">' + FF.esc(f.stretch || '') + '</span></div>' +
          '<div class="ff-small ff-muted" style="font-size:11px">' + FF.esc(f.weight_gsm_range || '') + '</div>' +
          '<div class="ff-toolbar" style="margin-top:auto;padding-top:6px"><button class="ff-btn ghost sm" data-fdetail="' + FF.esc(f.id) + '">Properties & Compatibility</button></div>' +
        '</div></article>';
    }).join('');
    state.fabrics.forEach(function (f) {
      var el = box.querySelector('[data-sw="' + f.id + '"]');
      if (el) FF.ui.renderSVGInto(el, f.swatch_svg || '');
    });
    box.querySelectorAll('[data-fdetail]').forEach(function (b) {
      b.onclick = function () {
        var f = state.fabrics.find(function (x) { return x.id === b.getAttribute('data-fdetail'); });
        if (f) openDetail(f);
      };
    });
  }

  function openDetail(f) {
    var d = FF.state.activeDesign() || {};
    FF.ui.modal({
      title: f.name,
      width: '820px',
      html: '<div class="ff-split">' +
        '<div><div class="ff-thumb" style="aspect-ratio:16/10" id="fd-sw"></div>' +
          '<div class="mt-12 ff-small"><span class="ff-badge warn">Educational reference · supplier_verified: false</span></div>' +
          '<dl class="ff-kv mt-12" style="grid-template-columns:110px 1fr"><dt>Composition</dt><dd>' + FF.esc(f.fiber_composition) + '</dd><dt>Weight</dt><dd>' + FF.esc(f.weight) + ' (' + FF.esc(f.weight_gsm_range) + ')</dd><dt>Drape</dt><dd>' + FF.esc(f.drape) + '</dd><dt>Stretch</dt><dd>' + FF.esc(f.stretch) + '</dd><dt>Texture</dt><dd>' + FF.esc(f.texture) + '</dd><dt>Sheen</dt><dd>' + FF.esc(f.sheen) + '</dd><dt>Seasons</dt><dd>' + FF.esc((f.seasons || []).join(', ')) + '</dd></dl>' +
        '</div>' +
        '<div><div class="ff-h3">Characteristics</div><ul class="ff-small">' + (f.characteristics || []).map(function (x) { return '<li>' + FF.esc(x) + '</li>'; }).join('') + '</ul>' +
          '<div class="ff-h3 mt-8">Typical Uses</div><div class="ff-small">' + FF.esc((f.typical_uses || []).join(', ')) + '</div>' +
          '<div class="ff-h3 mt-8">Care</div><div class="ff-small">' + FF.esc((f.care || []).join(' · ')) + '</div>' +
          '<div class="ff-h3 mt-8">Avoid For</div><div class="ff-small">' + FF.esc((f.avoid_for || []).join(', ') || '—') + '</div>' +
          '<div class="ff-h3 mt-8">Sustainability Notes</div><div class="ff-small">' + FF.esc(f.sustainability_notes || '') + '</div>' +
        '</div></div>' +
        '<div class="ff-card mt-12" style="background:var(--surface-2);box-shadow:none"><div class="ff-h3">Compatibility Checker</div>' +
          '<div class="ff-toolbar mb-8">' +
            '<input id="fc-cat" class="ff-input" style="max-width:130px" placeholder="Category" value="' + FF.esc(d.category || '') + '" />' +
            '<input id="fc-type" class="ff-input" style="max-width:180px" placeholder="Garment type" value="' + FF.esc(d.garment_type || '') + '" />' +
            '<input id="fc-sil" class="ff-input" style="max-width:130px" placeholder="Silhouette" value="' + FF.esc(d.silhouette || '') + '" />' +
            '<button class="ff-btn primary sm" id="fc-run">Check Compatibility</button>' +
          '</div><div id="fc-result"></div></div>',
      onMount: function (body) {
        FF.ui.renderSVGInto(body.querySelector('#fd-sw'), f.swatch_svg || '');
        body.querySelector('#fc-run').onclick = async function () {
          try {
            var r = await FF.api.post('/fabrics/compatibility', {
              fabric_id: f.id,
              category: body.querySelector('#fc-cat').value || undefined,
              garment_type: body.querySelector('#fc-type').value || undefined,
              silhouette: body.querySelector('#fc-sil').value || undefined
            });
            var box = body.querySelector('#fc-result');
            box.innerHTML = '<div class="ff-row mb-8"><span class="ff-badge ' + (r.score >= 75 ? 'ok' : r.score >= 50 ? 'warn' : 'err') + '" style="font-size:12px">' + FF.esc(r.verdict.toUpperCase()) + ' · ' + r.score + '/100</span></div>' +
              '<ul class="ff-small">' + (r.reasons || []).map(function (x) { return '<li>' + FF.esc(x) + '</li>'; }).join('') + '</ul>' +
              (r.cautions && r.cautions.length ? '<div class="ff-small" style="color:var(--warn)"><strong>Cautions:</strong> ' + FF.esc(r.cautions.join('; ')) + '</div>' : '') +
              (r.alternatives && r.alternatives.length ? '<div class="ff-small mt-8"><strong>Alternatives:</strong> ' + r.alternatives.map(function (a) { return FF.esc(a.name); }).join(', ') + '</div>' : '') +
              '<div class="ff-small ff-muted mt-8">' + FF.esc(r.disclaimer) + '</div>';
          } catch (e) { FF.toast(e.message, 'error'); }
        };
      }
    });
  }

  function useActiveInRec() {
    var d = FF.state.activeDesign();
    if (!d) { FF.toast('Select a design first (click Open on any design card)', 'info'); return; }
    var q = function (id) { return state.root.querySelector('#' + id); };
    q('fr-type').value = d.garment_type || '';
    q('fr-cat').value = d.category || '';
    q('fr-sil').value = d.silhouette || '';
    q('fr-season').value = d.season || '';
    q('fr-occ').value = d.occasion || '';
    FF.toast('Recommendation fields filled from "' + d.name + '"');
  }

  async function runRecommend() {
    var q = function (id) { return state.root.querySelector('#' + id); };
    var body = {
      garment_type: q('fr-type').value || undefined,
      category: q('fr-cat').value || undefined,
      silhouette: q('fr-sil').value || undefined,
      season: q('fr-season').value || undefined,
      occasion: q('fr-occ').value || undefined,
      prompt: q('fr-prompt').value || undefined,
      structure_needed: q('fr-struct').checked || undefined,
      stretch_needed: q('fr-stretch').checked || undefined
    };
    try {
      var r = await FF.api.post('/fabrics/recommend', body);
      state.recs = r.recommendations || [];
      var box = state.root.querySelector('#fr-results');
      box.innerHTML = state.recs.map(function (item, i) {
        var f = item.fabric || {};
        return '<div class="ff-list-item" style="display:flex;gap:12px;align-items:center">' +
          '<div class="ff-thumb" style="width:68px;height:50px;aspect-ratio:auto;flex:0 0 68px;padding:0" data-rsw="' + i + '"></div>' +
          '<div style="flex:1;min-width:0"><div class="ff-row" style="justify-content:space-between"><strong>' + FF.esc(f.name) + '</strong><span class="ff-badge ' + (item.score >= 80 ? 'ok' : 'info') + '">' + item.score + '/100 match</span></div>' +
          '<div class="ff-small ff-muted">' + FF.esc(item.reasons[0] || '') + '</div>' +
          (item.cautions && item.cautions.length ? '<div class="ff-small" style="color:var(--warn)">' + FF.esc(item.cautions[0]) + '</div>' : '') +
          '</div><button class="ff-btn ghost sm" data-rview="' + i + '">Details</button></div>';
      }).join('') || '<div class="ff-muted ff-small">No recommendations returned.</div>';
      box.querySelectorAll('[data-rsw]').forEach(function (el) {
        var f = state.recs[Number(el.getAttribute('data-rsw'))].fabric;
        FF.ui.renderSVGInto(el, f.swatch_svg || '');
      });
      box.querySelectorAll('[data-rview]').forEach(function (b) {
        b.onclick = function () { openDetail(state.recs[Number(b.getAttribute('data-rview'))].fabric); };
      });
    } catch (e) { FF.toast('Recommendation failed: ' + e.message, 'error'); }
  }

  FF.FabricsView = {
    init: function () {
      state.root = document.getElementById('fabrics-root');
      if (!state.root) return;
      state.root.innerHTML =
        '<div class="ff-notice-bar" id="fab-disclaimer">Educational textile reference library — characteristics are general textile knowledge, not verified supplier specifications.</div>' +
        '<div class="ff-card mb-16"><div class="ff-row" style="justify-content:space-between;align-items:flex-start">' +
          '<div><div class="ff-eyebrow">Textile Intelligence</div><h2 class="ff-h2">Fabric Recommender & Compatibility</h2><p class="ff-small ff-muted">Rank fabrics against garment structure, silhouette, season and drape requirements.</p></div>' +
          '<button class="ff-btn ghost sm" id="fr-active">Use Active Design</button></div>' +
          '<div class="ff-toolbar mb-8">' +
            '<input id="fr-type" class="ff-input" style="max-width:190px" placeholder="Garment type (e.g. slip dress)" />' +
            '<input id="fr-cat" class="ff-input" style="max-width:140px" placeholder="Category (dresses)" />' +
            '<input id="fr-sil" class="ff-input" style="max-width:130px" placeholder="Silhouette" />' +
            '<input id="fr-season" class="ff-input" style="max-width:100px" placeholder="Season" />' +
            '<input id="fr-occ" class="ff-input" style="max-width:150px" placeholder="Occasion" />' +
          '</div>' +
          '<div class="ff-toolbar">' +
            '<input id="fr-prompt" class="ff-input" style="flex:1;min-width:220px" placeholder="Additional brief notes (structured, fluid, stretch comfort...)" />' +
            '<label class="ff-switch"><input type="checkbox" id="fr-struct" /> Needs structure</label>' +
            '<label class="ff-switch"><input type="checkbox" id="fr-stretch" /> Needs stretch</label>' +
            '<button class="ff-btn primary" id="fr-run">Recommend Fabrics</button>' +
          '</div>' +
          '<div id="fr-results" class="mt-12"></div></div>' +
        '<div class="ff-card mb-12" style="padding:11px 14px"><div class="ff-toolbar">' +
          '<input id="fab-q" class="ff-input" style="max-width:220px" placeholder="Search fabric, fiber, use..." />' +
          '<select id="fab-w" class="ff-select" style="width:auto"><option value="">All weights</option><option value="lightweight">Lightweight</option><option value="medium">Medium</option><option value="heavy">Heavy</option></select>' +
          '<select id="fab-d" class="ff-select" style="width:auto"><option value="">All drapes</option><option value="fluid">Fluid</option><option value="soft">Soft</option><option value="moderate">Moderate</option><option value="structured">Structured</option></select>' +
          '<select id="fab-s" class="ff-select" style="width:auto"><option value="">All stretch</option><option value="none">None</option><option value="mechanical">Mechanical</option><option value="knit">Knit</option><option value="high">High</option></select>' +
          '<span class="ff-spacer"></span><span id="fab-count" class="ff-muted ff-small"></span>' +
        '</div></div>' +
        '<div id="fab-grid" class="ff-grid"></div>';

      var timer = null;
      ['fab-q', 'fab-w', 'fab-d', 'fab-s'].forEach(function (id) {
        var key = { 'fab-q': 'q', 'fab-w': 'weight', 'fab-d': 'drape', 'fab-s': 'stretch' }[id];
        state.root.querySelector('#' + id).addEventListener('input', function (e) {
          state.filters[key] = e.target.value;
          clearTimeout(timer);
          timer = setTimeout(loadFabrics, 200);
        });
      });
      state.root.querySelector('#fr-run').onclick = runRecommend;
      state.root.querySelector('#fr-active').onclick = useActiveInRec;
      loadFabrics();
    }
  };
})();
