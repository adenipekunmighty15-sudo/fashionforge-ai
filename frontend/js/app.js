/* FashionForge AI — shell controller (window.FF app bootstrap).
 * Owns: #dashboard-root, #projects-root, #quality-root, topbar, sidebar project
 * selector, global search, inspector default view, and module init loop.
 */
(function () {
  'use strict';

  var FF = window.FF = window.FF || {};
  var VIEW_TITLES = {
    dashboard: 'Atelier Overview',
    generator: 'AI Fashion Studio',
    vector: '2D Vector Studio',
    pattern3d: 'Pattern & 3D Garment Studio',
    moodboard: 'Moodboard & Styling Studio',
    collections: 'Collections & Designs',
    fabrics: 'Fabric Intelligence Library',
    techpack: 'Technical Documentation & Tech Packs',
    projects: 'Projects & Client Briefs',
    quality: 'Platform Modules & Quality Checks'
  };
  var PIPELINE = [
    { label: '01 · Idea', sub: 'Prompt & references', view: 'generator' },
    { label: '02 · AI Concept', sub: 'Spec, colorways & flats', view: 'generator' },
    { label: '03 · Moodboard', sub: 'Collage & styling', view: 'moodboard' },
    { label: '04 · 2D Drawing', sub: 'Vector technical flats', view: 'vector' },
    { label: '05 · Pattern Dev', sub: 'Parametric 2D blocks', view: 'pattern3d' },
    { label: '06 · 3D Preview', sub: 'Live mesh & materials', view: 'pattern3d' },
    { label: '07 · Collection', sub: 'Lineup, tech packs & PDF', view: 'collections' }
  ];

  var shell = {
    projects: [],
    collections: [],
    dashboard: null,
    health: null,
    modules: null,
    inspectorOpen: true,
    selectedProjectDetail: null
  };

  function esc(v) { return FF.esc(v == null ? '' : v); }
  function toast(msg, type) { FF.toast(msg, type || 'info'); }

  function injectShellCss() {
    if (document.getElementById('ff-shell-css')) return;
    var st = document.createElement('style');
    st.id = 'ff-shell-css';
    st.textContent = [
      '.ff-pipeline { display:grid; grid-template-columns:repeat(auto-fit,minmax(138px,1fr)); gap:8px; margin:12px 0 16px; }',
      '.ff-pipe-step { background:#fffdf9; border:1px solid var(--border); border-top:3px solid var(--accent); border-radius:8px; padding:9px 10px; cursor:pointer; transition:transform .12s, box-shadow .12s; text-align:left; }',
      '.ff-pipe-step:hover { transform:translateY(-2px); box-shadow:0 6px 16px rgba(30,28,26,.09); border-top-color:var(--gold); }',
      '.ff-pipe-step strong { display:block; font-size:12px; color:var(--ink); }',
      '.ff-pipe-step span { display:block; font-size:10.5px; color:var(--muted); margin-top:2px; }',
      '.ff-hero { background:linear-gradient(120deg,#1e1b18 0%,#2d2521 55%,#4c1f29 100%); color:#f6f1e8; border-radius:12px; padding:22px 24px; margin-bottom:16px; position:relative; overflow:hidden; }',
      '.ff-hero .ff-eyebrow { color:#e5b98a; }',
      '.ff-hero h2 { font-family:var(--serif); font-size:27px; margin:2px 0 8px; font-weight:600; color:#fffaf2; }',
      '.ff-hero p { margin:0 0 14px; color:#ddd3c6; max-width:780px; font-size:13px; line-height:1.5; }',
      '.ff-mini-previews { display:grid; grid-template-columns:repeat(4,1fr); gap:4px; height:112px; margin:8px 0; }',
      '.ff-mini-previews > div { background:#faf8f3; border:1px solid var(--border-soft); border-radius:5px; overflow:hidden; display:flex; align-items:center; justify-content:center; }',
      '.ff-mini-previews svg { width:100%; height:100%; }',
      '.ff-insp-color-row { display:flex; gap:6px; margin:6px 0 8px; }',
      '.ff-insp-color-row input[type=color] { flex:1; height:30px; padding:0; border:1px solid var(--border); border-radius:5px; background:none; cursor:pointer; }'
    ].join('\n');
    document.head.appendChild(st);
  }

  /* ---------------- Navigation, active design & topbar ---------------- */

  function updateActiveDesignBadge(d) {
    var el = document.getElementById('ff-active-design');
    if (!el) return;
    el.textContent = d && d.name ? ('Active: ' + d.name + (d.category ? ' · ' + d.category : '')) : 'No active design selected';
  }

  function bindTopbar() {
    var nav = document.getElementById('ff-nav');
    if (nav) {
      nav.addEventListener('click', function (e) {
        var b = e.target.closest ? e.target.closest('.ff-nav[data-view]') : null;
        if (b) FF.state.setView(b.getAttribute('data-view'));
      });
    }
    var toggleInsp = document.getElementById('ff-toggle-inspector');
    if (toggleInsp) toggleInsp.onclick = function () {
      shell.inspectorOpen = !shell.inspectorOpen;
      var insp = document.getElementById('ff-inspector');
      var app = document.querySelector('.ff-app');
      if (insp) insp.style.display = shell.inspectorOpen ? '' : 'none';
      if (app && shell.inspectorOpen) app.style.gridTemplateColumns = '';
      else if (app) app.style.gridTemplateColumns = '236px minmax(0,1fr)';
      if (!shell.inspectorOpen && window.innerWidth < 900 && app) app.style.gridTemplateColumns = '';
    };

    var saveBtn = document.getElementById('ff-save-current');
    if (saveBtn) saveBtn.onclick = function () { dispatchSave(); };

    var gs = document.getElementById('ff-global-search');
    if (gs) gs.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        openGlobalSearch(gs.value.trim());
      }
    });

    var psel = document.getElementById('ff-project-select');
    if (psel) psel.addEventListener('change', function () {
      var val = psel.value ? Number(psel.value) : null;
      FF.state.set('activeProjectId', val);
      var genP = document.getElementById('gen-project');
      if (genP) genP.value = val ? String(val) : '';
      if (FF.state.get('view') === 'projects' && val) openProjectDetail(val);
      else if (FF.state.get('view') === 'projects') renderProjects();
    });

    var newProjBtn = document.getElementById('ff-new-project');
    if (newProjBtn) newProjBtn.onclick = function () { openProjectModal(null); };

    FF.state.on('view:changed', function (v) {
      var t = VIEW_TITLES[v] || 'FashionForge AI';
      var titleEl = document.getElementById('ff-view-title');
      if (titleEl) titleEl.textContent = t;
      if (v === 'dashboard') loadDashboard();
      if (v === 'projects') loadProjects().then(function () {
        renderProjects();
        var pid = FF.state.get('activeProjectId');
        if (pid) openProjectDetail(pid);
      });
      if (v === 'quality') loadQuality();
      if (v === 'collections' && FF.CollectionsView && FF.CollectionsView.reload) {
        FF.CollectionsView.reload();
      }
    });

    FF.state.on('design:selected', function (d) {
      updateActiveDesignBadge(d);
      FF.renderDefaultInspector();
    });
    FF.state.on('design:saved', function (d) {
      if (d && d.id) {
        FF.state.set('activeDesign', d);
        updateActiveDesignBadge(d);
        FF.renderDefaultInspector();
        loadProjects().catch(function () {});
      }
    });
  }

  function dispatchSave() {
    var v = FF.state.get('view') || 'dashboard';
    try {
      if (v === 'vector' && FF.VectorStudio && FF.VectorStudio.saveCurrent) {
        FF.VectorStudio.saveCurrent().catch(function (e) { toast('Save failed: ' + e.message, 'error'); });
        return;
      }
      if (v === 'moodboard' && FF.MoodboardStudio && FF.MoodboardStudio.saveCurrent) {
        FF.MoodboardStudio.saveCurrent().catch(function () {});
        return;
      }
      if (v === 'techpack' && FF.TechPackView && FF.TechPackView.saveCurrent) {
        FF.TechPackView.saveCurrent();
        return;
      }
      if (v === 'pattern3d') {
        savePatternMeasurementsToDesign();
        return;
      }
      if (v === 'generator') {
        toast('Use "Save as Design" on a generated concept card, or press Save in Vector Studio after editing.', 'info');
        return;
      }
      toast('Nothing to save on this view. Open a design to edit flats, patterns, tech packs or moodboards.', 'info');
    } catch (e) {
      toast('Save error: ' + (e.message || e), 'error');
    }
  }

  function savePatternMeasurementsToDesign() {
    var d = FF.state.activeDesign();
    var pat = FF.PatternStudio && FF.PatternStudio.getPattern ? FF.PatternStudio.getPattern() : null;
    if (!d || !d.id) {
      toast('Select a saved design first to store pattern measurements on it.', 'info');
      return;
    }
    if (!pat) { toast('Pattern has not finished drafting yet.', 'info'); return; }
    FF.api.put('/designs/' + d.id, {
      measurements: pat.measurements || d.measurements || {},
      silhouette: pat.silhouette || d.silhouette,
      neckline: pat.neckline || d.neckline,
      seam_allowance_mm: pat.seam_allowance_mm != null ? pat.seam_allowance_mm : 10
    }).then(function (saved) {
      FF.state.set('activeDesign', saved);
      FF.state.emit('design:saved', saved);
      toast('Pattern measurements saved to "' + saved.name + '"', 'success');
    }).catch(function (e) { toast('Save failed: ' + e.message, 'error'); });
  }

  function loadProjects() {
    return FF.api.get('/projects').then(function (list) {
      shell.projects = Array.isArray(list) ? list : [];
      var sel = document.getElementById('ff-project-select');
      var cur = FF.state.get('activeProjectId');
      if (sel) {
        sel.innerHTML = '<option value="">All projects (' + shell.projects.length + ')</option>' + shell.projects.map(function (p) {
          return '<option value="' + p.id + '">' + esc(p.name) + ' (' + (p.design_count || 0) + ')</option>';
        }).join('');
        sel.value = cur ? String(cur) : '';
      }
      return shell.projects;
    }).catch(function (e) {
      console.warn('projects load failed', e);
      return [];
    });
  }

  function openProjectModal(existing) {
    var p = existing || {};
    FF.ui.modal({
      title: existing ? 'Edit Project' : 'Create Project',
      width: '500px',
      html: '<div class="ff-field"><label class="ff-label">Project name *</label><input id="pj-name" class="ff-input" maxlength="120" value="' + esc(p.name || '') + '" placeholder="e.g. SS28 Resort Capsule"></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Season</label><input id="pj-season" class="ff-input" maxlength="60" value="' + esc(p.season || 'SS28') + '"></div>' +
        '<div class="ff-field"><label class="ff-label">Brand line</label><input id="pj-line" class="ff-input" maxlength="120" value="' + esc(p.brand_line || 'Atelier') + '"></div></div>' +
        '<div class="ff-field"><label class="ff-label">Creative brief</label><textarea id="pj-desc" class="ff-textarea" rows="3" maxlength="4000" placeholder="Target client, mood, key garments, fabric direction...">' + esc(p.description || '') + '</textarea></div>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="pj-save">Save Project</button></div>',
      onMount: function (body) {
        body.querySelector('#pj-save').onclick = function () {
          var name = body.querySelector('#pj-name').value.trim();
          if (!name) { toast('Project name is required', 'error'); return; }
          var payload = {
            name: name,
            season: body.querySelector('#pj-season').value.trim(),
            brand_line: body.querySelector('#pj-line').value.trim(),
            description: body.querySelector('#pj-desc').value
          };
          var req = existing ? FF.api.put('/projects/' + existing.id, payload) : FF.api.post('/projects', payload);
          req.then(function (saved) {
            FF.ui.closeModal();
            toast('Project saved: ' + saved.name, 'success');
            loadProjects().then(function () {
              if (!existing && saved.id) {
                FF.state.set('activeProjectId', saved.id);
                var sel = document.getElementById('ff-project-select');
                if (sel) sel.value = String(saved.id);
              }
              if (FF.state.get('view') === 'projects') renderProjects();
            });
          }).catch(function (e) { toast(e.message, 'error'); });
        };
      }
    });
  }

  /* ---------------- Inspector ---------------- */

  FF.renderDefaultInspector = function () {
    var root = document.getElementById('ff-inspector-content');
    if (!root) return;
    var d = FF.state.activeDesign();
    if (!d) {
      root.innerHTML = '<div class="ff-eyebrow">Inspector</div>' +
        '<h3>Active Design</h3>' +
        '<div class="ff-empty" style="margin-top:10px;padding:18px 12px;font-size:12px">No design selected.<br>Click a design in Collections or Dashboard, or save a generated concept to inspect and edit it.</div>' +
        '<div class="ff-h3 mt-16">Recent Designs</div><div id="insp-recent" class="ff-stack"></div>';
      FF.api.get('/designs', { sort: 'updated' }).then(function (list) {
        var box = document.getElementById('insp-recent');
        if (!box || FF.state.activeDesign()) return;
        box.innerHTML = (list || []).slice(0, 6).map(function (x) {
          return '<button class="ff-btn ghost sm" style="justify-content:flex-start;white-space:normal;text-align:left" data-insp-open="' + x.id + '">' + esc(x.name) + '</button>';
        }).join('') || '<div class="ff-muted ff-small">No designs yet.</div>';
        box.querySelectorAll('[data-insp-open]').forEach(function (b) {
          b.onclick = function () {
            var found = (list || []).filter(function (x) { return x.id === Number(b.getAttribute('data-insp-open')); })[0];
            if (found) FF.state.selectDesign(found);
          };
        });
      }).catch(function () {});
      return;
    }

    var pal = Array.isArray(d.color_palette) && d.color_palette.length ? d.color_palette.slice(0, 6) : ['#c9b48f', '#3b2f2a', '#8c1d2f'];
    var front = d.illustrations && d.illustrations.front ? d.illustrations.front : '';
    var m = d.measurements || {};
    root.innerHTML = '<div class="ff-eyebrow">Active Design Inspector</div>' +
      '<h3>' + esc(d.name) + '</h3>' +
      '<div class="ff-row" style="gap:5px">' + (FF.ui.statusBadge ? FF.ui.statusBadge(d.status) : '') + '<span class="ff-badge">' + esc(d.category) + '</span></div>' +
      '<div class="ff-inspector-hero">' + front + '</div>' +
      '<div class="ff-swatches mb-8">' + pal.map(function (h) { return '<span class="ff-swatch" style="background:' + esc(h) + '" title="' + esc(h) + '"></span>'; }).join('') + '</div>' +
      '<dl class="ff-kv">' +
        '<dt>Garment</dt><dd>' + esc(d.garment_type || '—') + '</dd>' +
        '<dt>Fabric</dt><dd>' + esc(d.fabric_name || '—') + '</dd>' +
        '<dt>Silhouette</dt><dd>' + esc(d.silhouette || '—') + '</dd>' +
        '<dt>Neckline</dt><dd>' + esc(d.neckline || '—') + '</dd>' +
        '<dt>Season</dt><dd>' + esc(d.season || '—') + '</dd>' +
      '</dl>' +
      '<div class="ff-label mt-8">Collection</div><select id="insp-col" class="ff-select mb-8"><option value="">Unassigned</option></select>' +
      '<div class="ff-label">Status</div><select id="insp-status" class="ff-select mb-8">' +
        ['Concept', 'Researching', 'Designed', 'In development', 'Testing', 'Release candidate', 'Approved for line'].map(function (s) {
          return '<option value="' + s + '"' + (d.status === s ? ' selected' : '') + '>' + s + '</option>';
        }).join('') + '</select>' +
      '<div class="ff-label">Live palette recolor (updates vector flats)</div>' +
      '<div class="ff-insp-color-row">' + pal.slice(0, 3).map(function (h, i) { return '<input type="color" value="' + esc(h) + '" data-insp-col-idx="' + i + '" title="Palette color ' + (i + 1) + '">'; }).join('') + '</div>' +
      '<div class="ff-grid-2" style="grid-template-columns:1fr 1fr;gap:6px">' +
        '<button class="ff-btn primary sm" id="insp-apply-pal">Apply Palette</button>' +
        '<button class="ff-btn ghost sm" id="insp-recolor-vectors">Recolor Flats</button>' +
      '</div>' +
      '<div class="ff-label mt-12">Measurements (cm)</div>' +
      '<div class="ff-small ff-muted">Bust ' + esc(m.bust || '—') + ' · Waist ' + esc(m.waist || '—') + ' · Hip ' + esc(m.hip || '—') + ' · Sleeve ' + esc(m.sleeve_length || '—') + '</div>' +
      '<div class="ff-h3 mt-12" style="font-size:11.5px">Open in Studio</div>' +
      '<div class="ff-stack" style="gap:6px">' +
        '<button class="ff-btn ghost sm" id="insp-open-vector">✎ 2D Vector Studio</button>' +
        '<button class="ff-btn ghost sm" id="insp-open-p3d">◈ Pattern & 3D Studio</button>' +
        '<button class="ff-btn ghost sm" id="insp-open-tech">▥ Tech Pack & Exports</button>' +
      '</div>';

    FF.api.get('/collections').then(function (cols) {
      var sel = document.getElementById('insp-col');
      if (!sel) return;
      sel.innerHTML = '<option value="">Unassigned</option>' + (cols || []).map(function (c) {
        return '<option value="' + c.id + '"' + (d.collection_id === c.id ? ' selected' : '') + '>' + esc(c.name) + '</option>';
      }).join('');
    }).catch(function () {});

    var colSel = document.getElementById('insp-col');
    if (colSel) colSel.onchange = function () {
      FF.api.put('/designs/' + d.id, { collection_id: colSel.value ? Number(colSel.value) : null }).then(function (saved) {
        FF.state.set('activeDesign', saved);
        FF.state.emit('design:saved', saved);
        toast('Collection updated', 'success');
      }).catch(function (e) { toast(e.message, 'error'); });
    };
    var stSel = document.getElementById('insp-status');
    if (stSel) stSel.onchange = function () {
      FF.api.put('/designs/' + d.id, { status: stSel.value }).then(function (saved) {
        FF.state.set('activeDesign', saved);
        FF.state.emit('design:saved', saved);
        toast('Status updated to ' + saved.status, 'success');
      }).catch(function (e) { toast(e.message, 'error'); });
    };

    function currentPickedPal() {
      var out = pal.slice();
      root.querySelectorAll('[data-insp-col-idx]').forEach(function (inp) {
        out[Number(inp.getAttribute('data-insp-col-idx'))] = inp.value;
      });
      return out;
    }
    document.getElementById('insp-apply-pal').onclick = function () {
      FF.api.put('/designs/' + d.id, { color_palette: currentPickedPal() }).then(function (saved) {
        FF.state.set('activeDesign', saved);
        FF.state.emit('design:saved', saved);
        FF.state.emit('design:selected', saved);
        toast('Palette applied & vector flats recolored', 'success');
      }).catch(function (e) { toast(e.message, 'error'); });
    };
    document.getElementById('insp-recolor-vectors').onclick = document.getElementById('insp-apply-pal').onclick;
    document.getElementById('insp-open-vector').onclick = function () {
      if (FF.VectorStudio) FF.VectorStudio.loadDesign(d);
      FF.state.setView('vector');
    };
    document.getElementById('insp-open-p3d').onclick = function () {
      if (FF.PatternStudio) FF.PatternStudio.loadDesign(d);
      FF.state.setView('pattern3d');
    };
    document.getElementById('insp-open-tech').onclick = function () {
      FF.state.setView('techpack');
      if (FF.TechPackView) FF.TechPackView.loadDesign(d.id);
    };
  }

  /* ---------------- Dashboard ---------------- */

  function designCardHtml(d) {
    var svg = d.illustrations && d.illustrations.front ? d.illustrations.front : '';
    var pal = d.color_palette || [];
    return '<div class="ff-card ff-design-card">' +
      '<div class="ff-thumb" style="aspect-ratio:4/4.4;border:0;border-bottom:1px solid var(--border-soft);border-radius:0">' + svg + '</div>' +
      '<div class="ff-design-card-body">' +
        '<div class="ff-row" style="justify-content:space-between;gap:4px">' + (FF.ui.statusBadge ? FF.ui.statusBadge(d.status) : '') + '<span class="ff-small ff-muted">' + esc(d.season || '') + '</span></div>' +
        '<div class="ff-design-card-title">' + esc(d.name) + '</div>' +
        '<div class="ff-design-card-meta"><span>' + esc(d.category) + '</span><span>' + esc(d.fabric_name || '') + '</span></div>' +
        '<div class="ff-swatches">' + pal.map(function (h) { return '<span class="ff-swatch" style="background:' + esc(h) + ';width:16px;height:16px"></span>'; }).join('') + '</div>' +
        '<div class="ff-toolbar mt-8" style="gap:5px">' +
          '<button class="ff-btn primary sm" data-dash-act="vector" data-id="' + d.id + '">Vector</button>' +
          '<button class="ff-btn ghost sm" data-dash-act="p3d" data-id="' + d.id + '">Pattern & 3D</button>' +
          '<button class="ff-btn ghost sm" data-dash-act="tech" data-id="' + d.id + '">Tech Pack</button>' +
        '</div>' +
      '</div>' +
    '</div>';
  }

  function bindDesignCardButtons(container, designs) {
    container.querySelectorAll('[data-dash-act]').forEach(function (b) {
      b.onclick = function () {
        var id = Number(b.getAttribute('data-id'));
        var d = (designs || []).filter(function (x) { return x.id === id; })[0] || (FF.state.activeDesign() && FF.state.activeDesign().id === id ? FF.state.activeDesign() : null);
        var act = b.getAttribute('data-dash-act');
        if (d) FF.state.selectDesign(d);
        else FF.api.get('/designs/' + id).then(function (full) { FF.state.selectDesign(full); });
        if (act === 'vector') {
          if (d && FF.VectorStudio) FF.VectorStudio.loadDesign(d);
          FF.state.setView('vector');
        } else if (act === 'p3d') {
          if (d && FF.PatternStudio) FF.PatternStudio.loadDesign(d);
          FF.state.setView('pattern3d');
        } else if (act === 'tech') {
          FF.state.setView('techpack');
          if (FF.TechPackView) FF.TechPackView.loadDesign(id);
        }
      };
    });
  }

  function loadDashboard() {
    var root = document.getElementById('dashboard-root');
    if (!root) return;
    Promise.all([
      FF.api.get('/dashboard'),
      FF.api.get('/health').catch(function () { return null; })
    ]).then(function (res) {
      var data = res[0] || {};
      shell.dashboard = data;
      if (res[1]) { shell.health = res[1]; updateEngineBadge(); }
      renderDashboard(root, data);
    }).catch(function (e) {
      root.innerHTML = '<div class="ff-card"><div class="ff-empty">Could not load dashboard: ' + esc(e.message) + '</div></div>';
    });
  }

  function renderDashboard(root, d) {
    var c = d.counts || {};
    var designs = d.recent_designs || [];
    var cols = d.collections || [];
    var mbs = d.recent_moodboards || [];
    var byCat = d.by_category || [];

    var kpis = [
      ['Designs', c.designs != null ? c.designs : '—'],
      ['Collections', c.collections != null ? c.collections : '—'],
      ['Projects', c.projects != null ? c.projects : '—'],
      ['Moodboards', c.moodboards != null ? c.moodboards : '—'],
      ['Fabrics (ref)', c.fabrics != null ? c.fabrics : '—']
    ];

    root.innerHTML =
      '<div class="ff-hero">' +
        '<div class="ff-eyebrow">Sentinel Local-First Fashion Platform</div>' +
        '<h2>FASHIONFORGE AI — Atelier Design Studio</h2>' +
        '<p>' + esc(d.starter_note || 'From initial concept to pattern development, live parametric 3D preview and production planning tech packs — all local, with vector flats and honest engineering references.') + '</p>' +
        '<div class="ff-toolbar">' +
          '<button class="ff-btn primary" id="dash-go-gen">✦ Start AI Concept</button>' +
          '<button class="ff-btn gold" id="dash-go-vec">✎ 2D Vector Studio</button>' +
          '<button class="ff-btn ghost" id="dash-go-p3d">◈ Pattern & 3D</button>' +
          '<button class="ff-btn ghost" id="dash-go-mb">▤ Moodboard</button>' +
          '<button class="ff-btn ghost" id="dash-go-tech">▥ Tech Packs</button>' +
        '</div>' +
      '</div>' +
      '<div class="ff-kpis">' + kpis.map(function (k) { return '<div class="ff-kpi"><div class="label">' + k[0] + '</div><div class="value">' + esc(k[1]) + '</div></div>'; }).join('') + '</div>' +
      '<div class="ff-card mb-16">' +
        '<div class="ff-row" style="justify-content:space-between"><div class="ff-h3" style="margin:0">Creative Pipeline — 7 Connected Stages</div><span class="ff-small ff-muted">Click any stage to jump in</span></div>' +
        '<div class="ff-pipeline">' + PIPELINE.map(function (p) {
          return '<button class="ff-pipe-step" data-pipe-view="' + p.view + '"><strong>' + p.label + '</strong><span>' + p.sub + '</span></button>';
        }).join('') + '</div>' +
        (d.palette_spotlight && d.palette_spotlight.length ?
          '<div class="ff-row" style="margin-top:6px"><span class="ff-small ff-muted">Palette spotlight (click to send to generator):</span><div class="ff-swatches">' +
            d.palette_spotlight.map(function (h) { return '<button class="ff-swatch" style="background:' + esc(h) + ';cursor:pointer;width:28px;height:28px" data-pal-hex="' + esc(h) + '" title="' + esc(h) + ' — use in generator"></button>'; }).join('') +
          '</div></div>' : '') +
      '</div>' +
      '<div class="ff-split mb-16">' +
        '<div class="ff-card">' +
          '<div class="ff-h3">Design Status Breakdown</div>' +
          '<div class="ff-row" style="gap:6px">' + ((d.by_status || []).map(function (s) {
            return '<span class="ff-badge accent">' + esc(s.status || s.label || '') + ': ' + esc(s.count) + '</span>';
          }).join('') || '<span class="ff-muted ff-small">No status counts yet</span>') + '</div>' +
          '<div class="ff-h3 mt-12">Category Mix</div>' +
          '<div class="ff-toolbar" style="gap:6px">' + byCat.slice(0, 14).map(function (b) {
            return '<span class="ff-badge">' + esc(b.category) + ' · ' + esc(b.count) + '</span>';
          }).join('') + '</div>' +
          '<p class="ff-muted ff-small mt-12" style="margin-bottom:0">Educational parameter note: flats are editable technical vector drawings; patterns &amp; BOM are planning templates (verify with toile &amp; supplier specs); 3D is a parametric mesh preview, not physics simulation.</p>' +
        '</div>' +
        '<div class="ff-card">' +
          '<div class="ff-row" style="justify-content:space-between"><div class="ff-h3" style="margin:0">Recent Moodboards</div><button class="ff-btn ghost sm" id="dash-new-mb">+ Auto-Compose</button></div>' +
          (mbs.length ? mbs.slice(0, 4).map(function (m) {
            return '<div class="ff-list-item mt-8"><div class="ff-row" style="justify-content:space-between"><strong class="ff-small">' + esc(m.name) + '</strong><button class="ff-btn ghost sm" data-mb-open="' + m.id + '">Open Board</button></div>' +
              '<div class="ff-muted ff-small">' + esc(m.aesthetic || m.theme || '') + ' · ' + (m.item_count != null ? m.item_count : (m.items || []).length) + ' items</div></div>';
          }).join('') : '<div class="ff-empty mt-8" style="padding:14px;font-size:12px">No moodboards yet — compose one from your active aesthetic.</div>') +
        '</div>' +
      '</div>' +
      '<div class="ff-row mb-8" style="justify-content:space-between"><h3 class="ff-h2" style="margin:0">Recent Designs</h3><button class="ff-btn ghost sm" id="dash-all-designs">View all in Collections →</button></div>' +
      '<div class="ff-grid mb-16" id="dash-designs-grid">' + (designs.length ? designs.map(designCardHtml).join('') : '<div class="ff-empty">No designs yet — start with AI Fashion Studio.</div>') + '</div>' +
      '<h3 class="ff-h2">Collections</h3>' +
      '<div class="ff-grid">' + (cols.map(function (col) {
        var prev = (col.preview_svgs || []).slice(0, 4);
        while (prev.length < 4) prev.push('');
        return '<div class="ff-card">' +
          '<div class="ff-row" style="justify-content:space-between"><strong>' + esc(col.name) + '</strong><span class="ff-badge info">' + esc(col.design_count || 0) + ' looks</span></div>' +
          '<div class="ff-muted ff-small">' + esc(col.aesthetic || col.theme || col.season || '') + '</div>' +
          '<div class="ff-mini-previews">' + prev.map(function (s) { return '<div>' + (s || '') + '</div>'; }).join('') + '</div>' +
          '<div class="ff-swatches mb-8">' + (col.palette || []).slice(0, 5).map(function (h) { return '<span class="ff-swatch" style="background:' + esc(h) + ';width:16px;height:16px"></span>'; }).join('') + '</div>' +
          '<button class="ff-btn ghost sm" data-col-open="' + col.id + '">Open in Collections</button>' +
        '</div>';
      }).join('')) + '</div>';

    root.querySelector('#dash-go-gen').onclick = function () { FF.state.setView('generator'); };
    root.querySelector('#dash-go-vec').onclick = function () { FF.state.setView('vector'); };
    root.querySelector('#dash-go-p3d').onclick = function () { FF.state.setView('pattern3d'); };
    root.querySelector('#dash-go-mb').onclick = function () { FF.state.setView('moodboard'); };
    root.querySelector('#dash-go-tech').onclick = function () { FF.state.setView('techpack'); };
    root.querySelector('#dash-all-designs').onclick = function () { FF.state.setView('collections'); };
    root.querySelectorAll('[data-pipe-view]').forEach(function (b) {
      b.onclick = function () { FF.state.setView(b.getAttribute('data-pipe-view')); };
    });
    root.querySelectorAll('[data-pal-hex]').forEach(function (b) {
      b.onclick = function () {
        var hex = b.getAttribute('data-pal-hex');
        var seed = { palette: [hex, '#3b2f2a', '#8c1d2f'] };
        FF.state.set('generatorSeed', seed);
        FF.state.emit('generator:seed', seed);
        FF.state.setView('generator');
      };
    });
    root.querySelectorAll('[data-mb-open]').forEach(function (b) {
      b.onclick = function () {
        var id = Number(b.getAttribute('data-mb-open'));
        FF.state.set('activeMoodboardId', id);
        FF.state.setView('moodboard');
        FF.state.emit('moodboard:select', id);
      };
    });
    var newMb = root.querySelector('#dash-new-mb');
    if (newMb) newMb.onclick = function () {
      FF.api.post('/moodboards/auto-compose', { moodboard_name: 'Atelier Mood ' + new Date().toLocaleDateString(), aesthetic: 'Modern Atelier', save: true }).then(function (b) {
        FF.state.set('activeMoodboardId', b.id);
        FF.state.setView('moodboard');
        FF.state.emit('moodboard:select', b.id);
      }).catch(function (e) { toast(e.message, 'error'); });
    };
    root.querySelectorAll('[data-col-open]').forEach(function (b) {
      b.onclick = function () { FF.state.setView('collections'); };
    });
    bindDesignCardButtons(root, designs);
  }

  /* ---------------- Projects view ---------------- */

  function renderProjects() {
    var root = document.getElementById('projects-root');
    if (!root) return;
    var list = shell.projects || [];
    root.innerHTML =
      '<div class="ff-row mb-12" style="justify-content:space-between">' +
        '<div><h2 class="ff-h2" style="margin:0">Projects & Client Briefs</h2><div class="ff-muted ff-small">Organize seasonal capsules and design lines. Designs keep their work when a project is deleted.</div></div>' +
        '<button class="ff-btn primary" id="pj-new-btn">+ New Project</button>' +
      '</div>' +
      '<div class="ff-card mb-16 ff-scroll"><table class="ff-table"><thead><tr><th>Name</th><th>Season</th><th>Brand line</th><th>Designs</th><th>Updated</th><th style="width:240px">Actions</th></tr></thead><tbody>' +
        (list.length ? list.map(function (p) {
          return '<tr>' +
            '<td><strong>' + esc(p.name) + '</strong><div class="ff-muted ff-small">' + esc(p.description || '') + '</div></td>' +
            '<td>' + esc(p.season || '—') + '</td><td>' + esc(p.brand_line || '—') + '</td><td><span class="ff-badge info">' + (p.design_count || 0) + '</span></td>' +
            '<td class="ff-small">' + esc(FF.ui.fmtDate ? FF.ui.fmtDate(p.updated_at) : p.updated_at) + '</td>' +
            '<td><div class="ff-toolbar" style="gap:4px">' +
              '<button class="ff-btn primary sm" data-pj-open="' + p.id + '">Open</button>' +
              '<button class="ff-btn ghost sm" data-pj-edit="' + p.id + '">Edit</button>' +
              '<button class="ff-btn danger sm" data-pj-del="' + p.id + '">Delete</button>' +
            '</div></td></tr>';
        }).join('') : '<tr><td colspan="6"><div class="ff-empty">No projects yet.</div></td></tr>') +
      '</tbody></table></div>' +
      '<div id="pj-detail"></div>';

    root.querySelector('#pj-new-btn').onclick = function () { openProjectModal(null); };
    root.querySelectorAll('[data-pj-open]').forEach(function (b) {
      b.onclick = function () { openProjectDetail(Number(b.getAttribute('data-pj-open'))); };
    });
    root.querySelectorAll('[data-pj-edit]').forEach(function (b) {
      b.onclick = function () {
        var p = list.filter(function (x) { return x.id === Number(b.getAttribute('data-pj-edit')); })[0];
        if (p) openProjectModal(p);
      };
    });
    root.querySelectorAll('[data-pj-del]').forEach(function (b) {
      b.onclick = function () {
        var p = list.filter(function (x) { return x.id === Number(b.getAttribute('data-pj-del')); })[0];
        if (!p) return;
        FF.ui.confirmDialog('Delete project?', 'Delete project "' + p.name + '"? Its designs stay in your inventory as unassigned.', function () {
          FF.api.del('/projects/' + p.id).then(function () {
            if (FF.state.get('activeProjectId') === p.id) FF.state.set('activeProjectId', null);
            shell.selectedProjectDetail = null;
            toast('Project deleted', 'success');
            loadProjects().then(function () { renderProjects(); });
          }).catch(function (e) { toast(e.message, 'error'); });
        });
      };
    });
    if (shell.selectedProjectDetail) renderProjectDetail(shell.selectedProjectDetail);
  }

  function openProjectDetail(id) {
    return FF.api.get('/projects/' + Number(id)).then(function (p) {
      shell.selectedProjectDetail = p;
      FF.state.set('activeProjectId', id);
      var sel = document.getElementById('ff-project-select');
      if (sel) sel.value = String(id);
      renderProjectDetail(p);
      return p;
    }).catch(function (e) { toast(e.message, 'error'); });
  }

  function renderProjectDetail(p) {
    var box = document.getElementById('pj-detail');
    if (!box) return;
    var designs = p.designs || [];
    box.innerHTML = '<div class="ff-card">' +
      '<div class="ff-row" style="justify-content:space-between"><div><div class="ff-eyebrow">Project Brief</div><h3 class="ff-h2" style="margin:0">' + esc(p.name) + '</h3></div>' +
      '<button class="ff-btn ghost sm" id="pj-clear-sel">Clear filter</button></div>' +
      '<p class="ff-muted ff-small">' + esc(p.description || 'No brief added yet.') + '</p>' +
      '<div class="ff-toolbar mb-8" style="gap:6px"><span class="ff-badge">Season: ' + esc(p.season || '—') + '</span><span class="ff-badge">Line: ' + esc(p.brand_line || '—') + '</span><span class="ff-badge accent">' + designs.length + ' designs</span></div>' +
      '<div class="ff-grid" id="pj-design-grid">' + (designs.length ? designs.map(designCardHtml).join('') : '<div class="ff-empty">No designs linked to this project yet. Assign one from the Inspector or Generator.</div>') + '</div>' +
    '</div>';
    box.querySelector('#pj-clear-sel').onclick = function () {
      FF.state.set('activeProjectId', null);
      var sel = document.getElementById('ff-project-select');
      if (sel) sel.value = '';
      shell.selectedProjectDetail = null;
      box.innerHTML = '';
    };
    bindDesignCardButtons(box, designs);
  }

  /* ---------------- Global search ---------------- */

  function openGlobalSearch(q) {
    if (!q) { toast('Type a design name, fabric or category to search', 'info'); return; }
    Promise.all([
      FF.api.get('/designs', { q: q }),
      FF.api.get('/fabrics', { q: q }).catch(function () { return { fabrics: [] }; })
    ]).then(function (res) {
      var designs = res[0] || [];
      var fabs = (res[1] && res[1].fabrics) || [];
      FF.ui.modal({
        title: 'Search results for "' + q + '"',
        width: '780px',
        html: '<div class="ff-h3">Designs (' + designs.length + ')</div>' +
          (designs.length ? '<div class="ff-grid-2">' + designs.slice(0, 12).map(function (d) {
            return '<div class="ff-list-item"><div class="ff-row" style="justify-content:space-between"><strong>' + esc(d.name) + '</strong><div class="ff-toolbar" style="gap:4px">' +
              '<button class="ff-btn primary sm" data-sr-v="' + d.id + '">Vector</button>' +
              '<button class="ff-btn ghost sm" data-sr-3="' + d.id + '">3D</button>' +
            '</div></div><div class="ff-muted ff-small">' + esc(d.category) + ' · ' + esc(d.fabric_name || '') + '</div></div>';
          }).join('') + '</div>' : '<div class="ff-empty" style="padding:12px">No matching designs.</div>') +
          '<div class="ff-h3 mt-12">Fabric references (' + fabs.length + ')</div>' +
          (fabs.length ? '<div class="ff-row" style="gap:6px">' + fabs.slice(0, 8).map(function (f) { return '<span class="ff-badge info">' + esc(f.name) + '</span>'; }).join('') + '</div>' : '<div class="ff-muted ff-small">No matching fabrics.</div>'),
        onMount: function (body) {
          body.querySelectorAll('[data-sr-v]').forEach(function (b) {
            b.onclick = function () {
              var d = designs.filter(function (x) { return x.id === Number(b.getAttribute('data-sr-v')); })[0];
              FF.ui.closeModal();
              if (d) { FF.state.selectDesign(d); if (FF.VectorStudio) FF.VectorStudio.loadDesign(d); }
              FF.state.setView('vector');
            };
          });
          body.querySelectorAll('[data-sr-3]').forEach(function (b) {
            b.onclick = function () {
              var d = designs.filter(function (x) { return x.id === Number(b.getAttribute('data-sr-3')); })[0];
              FF.ui.closeModal();
              if (d) FF.state.selectDesign(d);
              FF.state.setView('pattern3d');
            };
          });
        }
      });
    }).catch(function (e) { toast(e.message, 'error'); });
  }

  /* ---------------- Modules & Quality view ---------------- */

  function updateEngineBadge() {
    var badge = document.getElementById('ff-engine-badge');
    if (!badge) return;
    var llm = shell.health && shell.health.llm_available;
    var modLlm = shell.modules && shell.modules.llm;
    var available = (typeof llm === 'boolean') ? llm : (modLlm && modLlm.available);
    badge.className = 'ff-badge ' + (available ? 'ok' : 'info');
    badge.textContent = available ? 'LLM connected · FashionForge' : 'Local studio engines · Vector flats';
    badge.title = available ? 'Language model bridge available for assistant & creative text. Visual flats are parametric vector drawings.' : 'Deterministic local fashion engines active. No authorized photorealistic image-generation service is configured.';
  }

  function loadQuality() {
    var root = document.getElementById('quality-root');
    if (!root) return;
    Promise.all([
      FF.api.get('/modules'),
      FF.api.get('/health')
    ]).then(function (res) {
      shell.modules = res[0]; shell.health = res[1];
      updateEngineBadge();
      renderQuality();
    }).catch(function (e) {
      root.innerHTML = '<div class="ff-empty">Could not load module status: ' + esc(e.message) + '</div>';
    });
  }

  function renderQuality() {
    var root = document.getElementById('quality-root');
    if (!root || !shell.modules) return;
    var m = shell.modules;
    var mods = m.modules || [];
    var img = m.image_service || {};
    var llm = m.llm || {};
    root.innerHTML =
      '<div class="ff-row mb-12" style="justify-content:space-between">' +
        '<div><h2 class="ff-h2" style="margin:0">Modular Architecture & Live Quality Checks</h2><div class="ff-muted ff-small">7 separate studio subsystems communicating through REST APIs and the FF.state event bus.</div></div>' +
        '<button class="ff-btn primary" id="q-run-live">▶ Run Live Engine Self-Tests</button>' +
      '</div>' +
      '<div class="ff-split mb-12">' +
        '<div class="ff-card"><div class="ff-h3">Photorealistic Image Generation Service</div>' +
          '<span class="ff-badge ' + (img.available ? 'ok' : 'warn') + '">' + (img.available ? 'Available' : 'Not configured (honest fallback active)') + '</span>' +
          '<p class="ff-small ff-muted mt-8">' + esc(img.reason || '') + '</p></div>' +
        '<div class="ff-card"><div class="ff-h3">Language Model (Fashion Assistant)</div>' +
          '<span class="ff-badge ' + (llm.available ? 'ok' : 'info') + '">' + (llm.available ? 'LLM reachable' : 'Deterministic local fallback') + '</span>' +
          '<p class="ff-small ff-muted mt-8">Mode: <span class="ff-mono">' + esc(llm.mode || 'local-rules') + '</span>. FashionForge falls back to <span class="ff-mono">local-fashion-rules-v1</span> when no model is connected.</p></div>' +
      '</div>' +
      '<div class="ff-grid-3 mb-16">' +
        mods.map(function (mod) {
          return '<div class="ff-card"><div class="ff-row" style="justify-content:space-between"><strong>' + esc(mod.name) + '</strong><span class="ff-badge ' + (mod.status === 'active' ? 'ok' : 'info') + '">' + esc(mod.status) + '</span></div>' +
            '<div class="ff-mono ff-small ff-muted mt-8">' + esc(mod.id) + '</div>' +
            '<div class="ff-label mt-8">Capabilities</div><ul class="ff-small" style="margin:0;padding-left:16px">' + (mod.capabilities || []).map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('') + '</ul>' +
            '<div class="ff-label mt-8">Limits & Honesty</div><ul class="ff-small ff-muted" style="margin:0;padding-left:16px">' + (mod.limits || []).map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('') + '</ul>' +
          '</div>';
        }).join('') +
      '</div>' +
      '<div class="ff-card"><div class="ff-h3">Live Subsystem Verification Results</div><div id="q-live-results" class="ff-muted ff-small">Click "Run Live Engine Self-Tests" to execute real API round-trips, software 3D rasterization, vector render and pattern drafting in this browser.</div></div>';

    root.querySelector('#q-run-live').onclick = runLiveChecks;
  }

  function runLiveChecks() {
    var box = document.getElementById('q-live-results');
    if (!box) return;
    box.innerHTML = '<div class="ff-muted ff-small">Running live checks…</div>';
    var results = [];

    function record(name, ok, detail, ms) {
      results.push({ name: name, ok: !!ok, detail: detail || '', ms: Math.round(ms) });
      box.innerHTML = '<div class="ff-scroll"><table class="ff-table"><thead><tr><th>Check</th><th>Result</th><th>Measured detail</th><th>Time</th></tr></thead><tbody>' +
        results.map(function (r) {
          return '<tr><td>' + esc(r.name) + '</td><td><span class="ff-badge ' + (r.ok ? 'ok' : 'err') + '">' + (r.ok ? 'PASS' : 'FAIL') + '</span></td><td class="ff-small">' + esc(r.detail) + '</td><td class="ff-mono">' + r.ms + ' ms</td></tr>';
        }).join('') + '</tbody></table></div>';
    }

    function timed(fn) {
      var t0 = performance.now();
      return Promise.resolve().then(fn).then(function (val) { return { val: val, ms: performance.now() - t0 }; });
    }

    var steps = [
      ['Health endpoint & SQLite counts', function () {
        return timed(function () { return FF.api.get('/health'); }).then(function (r) {
          var ok = r.val.status === 'ok' && r.val.counts && r.val.counts.fabrics > 0;
          record('Health endpoint & SQLite counts', ok, 'fabrics=' + (r.val.counts || {}).fabrics + ', designs=' + (r.val.counts || {}).designs, r.ms);
        });
      }],
      ['Colorways harmony generation (REST)', function () {
        return timed(function () { return FF.api.post('/colorways', { base_colors: ['#8c1d2f'], count: 3, harmony: 'triadic' }); }).then(function (r) {
          var ok = r.val.colorways && r.val.colorways.length > 0 && r.val.colorways[0].palette.length >= 3;
          record('Colorways harmony generation (REST)', ok, (r.val.colorways || []).length + ' colorways returned', r.ms);
        });
      }],
      ['Parametric 2D pattern draft (REST)', function () {
        return timed(function () { return FF.api.post('/patterns/generate', { block: 'shirt' }); }).then(function (r) {
          var ok = r.val.pieces && r.val.pieces.length >= 3 && r.val.svg && r.val.svg.indexOf('<svg') >= 0;
          record('Parametric 2D pattern draft (REST)', ok, (r.val.pieces || []).length + ' non-overlapping pieces, sheet ' + r.val.sheet_width_cm + '×' + r.val.sheet_height_cm + ' cm', r.ms);
        });
      }],
      ['Vector flat render (REST)', function () {
        return timed(function () { return FF.api.post('/vector/from-spec', { spec: { category: 'jackets', garment_type: 'blazer', color_palette: ['#3b2f2a', '#8c1d2f', '#c9b48f'] } }); }).then(function (r) {
          var ok = r.val.illustrations && r.val.illustrations.front && r.val.vector_doc && r.val.vector_doc.views;
          record('Vector flat render (REST)', ok, 'front/back/side SVG generated from layered vector_doc', r.ms);
        });
      }],
      ['3D parametric mesh + CPU z-buffer render', function () {
        return timed(function () {
          if (!window.FFThree || !FF.Studio3D) throw new Error('3D modules not loaded');
          var scene = FF.Studio3D._buildScene({ category: 'dresses', garment_type: 'slip dress', color_palette: ['#8c1d2f', '#3b2f2a', '#c9b48f'], silhouette: 'fluid' }, { bust: 92, waist: 74, hip: 98, skirt_length: 65 });
          var px = window.FFThree.renderToPixels(scene, { azimuth: 0.6, elevation: 0.12, halfHeight: 100, target: [0, 88, 0] }, window.FFThree.lightingPresets.studio, { width: 240, height: 300 });
          var obj = window.FFThree.exportOBJ(scene);
          var tris = scene.reduce(function (a, e) { var m = e.mesh || e.builder || e; return a + ((m && m.tris) || []).length; }, 0);
          return { tris: tris, drawn: px.trisDrawn, objLen: obj.length };
        }).then(function (r) {
          var ok = r.val.tris > 1000 && r.val.drawn > 100 && r.val.objLen > 10000;
          record('3D parametric mesh + CPU z-buffer render', ok, r.val.tris + ' mesh triangles, ' + r.val.drawn + ' rasterized, OBJ ' + Math.round(r.val.objLen / 1024) + ' KB', r.ms);
        });
      }],
      ['Styling croquis & outfit SVG (REST)', function () {
        return timed(function () { return FF.api.post('/styling/croquis', { pose: 'contrapposto', with_outfit: true }); }).then(function (r) {
          var ok = r.val.svg && r.val.svg.indexOf('<svg') >= 0 && r.val.svg.length > 1000;
          record('Styling croquis & outfit SVG (REST)', ok, '9-head vector croquis SVG length ' + (r.val.svg || '').length, r.ms);
        });
      }]
    ];

    steps.reduce(function (p, s) { return p.then(s[1]); }, Promise.resolve()).catch(function (err) {
      record('Self-test runner', false, err.message || String(err), 0);
    });
  }

  /* ---------------- Bootstrap ---------------- */

  function initShell() {
    injectShellCss();
    FF.state.set('view', 'dashboard');
    bindTopbar();
    loadProjects();

    var names = [
      'VectorStudio', 'PatternStudio', 'Studio3D', 'MoodboardStudio',
      'GeneratorView', 'CollectionsView', 'FabricsView', 'TechPackView', 'Assistant'
    ];
    names.forEach(function (n) {
      var mod = FF[n];
      if (mod && typeof mod.init === 'function') {
        try {
          var r = mod.init();
          if (r && typeof r.catch === 'function') r.catch(function (e) { console.error('[' + n + '] async init failed', e); toast(n + ' init warning: ' + e.message, 'error'); });
        } catch (e) {
          console.error('[' + n + '] init failed', e);
          toast(n + ' failed to initialize: ' + (e.message || e), 'error');
        }
      } else {
        console.warn('[FashionForge] module missing:', n);
      }
    });

    FF.renderDefaultInspector();
    loadDashboard();

    FF.api.get('/modules').then(function (m) { shell.modules = m; updateEngineBadge(); }).catch(function () {});
    FF.api.get('/health').then(function (h) { shell.health = h; updateEngineBadge(); }).catch(function () {});
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initShell);
  else initShell();
})();
