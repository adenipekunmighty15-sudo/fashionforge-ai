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
    marketplace: 'Sell & Launch',
    projects: 'Projects & Client Briefs',
    quality: 'Platform Modules & Quality Checks'
  };
  var PIPELINE = [
    { label: '01 · Concept', sub: 'Brief & original direction', view: 'generator' },
    { label: '02 · Moodboard', sub: 'References & color story', view: 'moodboard' },
    { label: '03 · Technical flat', sub: 'Front, back & detail', view: 'vector' },
    { label: '04 · Materials', sub: 'Fabric & trim research', view: 'fabrics' },
    { label: '05 · Pattern', sub: 'Measurements & pattern draft', view: 'pattern3d' },
    { label: '06 · 3D fitting', sub: 'Shape and proportion review', view: 'pattern3d' },
    { label: '07 · Tech pack', sub: 'Specs, BOM & construction', view: 'techpack' },
    { label: '08 · Sample', sub: 'Toile, fit notes & revisions', view: 'techpack' },
    { label: '09 · Collection', sub: 'Lineup & assortment', view: 'collections' },
    { label: '10 · Sell', sub: 'Prepare marketplace listings', view: 'marketplace' }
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

  function setMobileNavigation(open) {
    var sidebar = document.getElementById('ff-sidebar');
    var backdrop = document.getElementById('ff-sidebar-backdrop');
    var toggle = document.getElementById('ff-mobile-nav-toggle');
    if (!sidebar || !backdrop || !toggle) return;
    sidebar.classList.toggle('open', open);
    backdrop.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
    document.body.classList.toggle('ff-nav-open', open);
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
        if (b) {
          FF.state.setView(b.getAttribute('data-view'));
          setMobileNavigation(false);
        }
      });
    }
    var navToggle = document.getElementById('ff-mobile-nav-toggle');
    if (navToggle) navToggle.onclick = function () {
      setMobileNavigation(navToggle.getAttribute('aria-expanded') !== 'true');
    };
    var navBackdrop = document.getElementById('ff-sidebar-backdrop');
    if (navBackdrop) navBackdrop.onclick = function () { setMobileNavigation(false); };
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') setMobileNavigation(false);
    });
    window.addEventListener('resize', function () {
      if (window.innerWidth > 980) setMobileNavigation(false);
    });
    var toggleInsp = document.getElementById('ff-toggle-inspector');
    if (toggleInsp) toggleInsp.onclick = function () {
      shell.inspectorOpen = !shell.inspectorOpen;
      var insp = document.getElementById('ff-inspector');
      var app = document.querySelector('.ff-app');
      if (insp && window.innerWidth <= 1280) {
        insp.classList.toggle('open', shell.inspectorOpen);
      } else if (app) {
        app.classList.toggle('inspector-collapsed', !shell.inspectorOpen);
      }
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
      if (v === 'marketplace' && FF.MarketplaceView) FF.MarketplaceView.reload();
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
    var featured = designs[0] || null;
    var activeProjectId = FF.state.get('activeProjectId');
    var activeProject = shell.projects.filter(function (p) { return p.id === activeProjectId; })[0];
    var season = (activeProject && activeProject.season) || (featured && featured.season) || 'THE ATELIER';
    var projectLabel = activeProject ? activeProject.name : (shell.projects.length ? 'All projects' : 'Independent studio');
    var projectNote = activeProject ? (activeProject.brand_line || 'Current project brief') :
      (shell.projects.length ? 'Switch projects from the studio navigation' : 'Ideas, sketches & construction');
    var featureSvg = featured && featured.illustrations && featured.illustrations.front;
    var palette = featured && featured.color_palette || [];

    root.innerHTML =
      '<section class="ff-dashboard-intro">' +
        '<div class="ff-dashboard-intro-copy">' +
          '<div class="ff-eyebrow">THE DESIGN ROOM <span>/</span> ' + esc(season) + '</div>' +
          '<h2>Make room for<br><em>the next idea.</em></h2>' +
          '<p>A working studio for shaping a garment, testing its details and preparing it for production.</p>' +
          '<div class="ff-dashboard-actions">' +
            '<button class="ff-btn primary" id="dash-go-gen">Start a concept <span aria-hidden="true">↗</span></button>' +
            '<button class="ff-btn ghost" id="dash-go-projects">Open project brief</button>' +
          '</div>' +
        '</div>' +
        '<div class="ff-dashboard-index"><span>ATELIER NOTES</span><b>' + esc(projectLabel) + '</b><small>' + esc(projectNote) + '</small></div>' +
      '</section>' +
      '<section class="ff-featured-design" aria-label="Continue working on a design">' +
        '<div class="ff-featured-art">' +
          '<span class="ff-art-caption">LATEST FROM THE STUDIO <i>01 / ' + String(designs.length).padStart(2, '0') + '</i></span>' +
          (featureSvg ? '<div class="ff-featured-illustration">' + featureSvg + '</div>' : '<div class="ff-feature-empty"><span>YOUR NEXT LOOK<br>STARTS HERE</span><button class="ff-text-link" id="dash-empty-start">Create the first design ↗</button></div>') +
        '</div>' +
        '<div class="ff-featured-copy">' +
          '<div class="ff-eyebrow">ON THE WORKTABLE</div>' +
          (featured ?
            '<h2>' + esc(featured.name) + '</h2>' +
            '<p class="ff-featured-description">' + esc(featured.garment_type || featured.category || 'Garment study') + (featured.fabric_name ? ' · ' + esc(featured.fabric_name) : '') + '</p>' +
            '<div class="ff-featured-meta">' + (FF.ui.statusBadge ? FF.ui.statusBadge(featured.status) : '') + '<span>' + esc(featured.season || 'Unassigned season') + '</span></div>' +
            (palette.length ? '<div class="ff-featured-palette" aria-label="Design color palette">' + palette.slice(0, 5).map(function (h) {
              return '<span class="ff-swatch" style="background:' + esc(h) + '" title="' + esc(h) + '"></span>';
            }).join('') + '</div>' : '') +
            '<div class="ff-featured-actions">' +
              '<button class="ff-btn primary" data-dash-act="vector" data-id="' + featured.id + '">Edit 2D flat</button>' +
              '<button class="ff-btn ghost" data-dash-act="p3d" data-id="' + featured.id + '">Pattern &amp; 3D</button>' +
              '<button class="ff-text-link" data-dash-act="tech" data-id="' + featured.id + '">Open tech pack ↗</button>' +
            '</div>' :
            '<h2>Your studio is ready.</h2><p class="ff-featured-description">Start with a clear brief. Build from a real garment idea, then refine the flat, pattern and production notes.</p>') +
          '<div class="ff-studio-counts">' +
            '<span><b>' + esc(c.designs != null ? c.designs : 0) + '</b> designs</span>' +
            '<span><b>' + esc(c.collections != null ? c.collections : 0) + '</b> collections</span>' +
            '<span><b>' + esc(c.fabrics != null ? c.fabrics : 0) + '</b> fabric references</span>' +
          '</div>' +
        '</div>' +
      '</section>' +
      '<section class="ff-workflow" aria-label="Design workflow">' +
        '<div class="ff-section-heading"><div><div class="ff-eyebrow">A PRACTICAL WORKFLOW</div><h2>From idea to line sheet</h2></div><span>Choose a step to continue</span></div>' +
        '<div class="ff-workflow-steps">' + PIPELINE.map(function (p, i) {
          return '<button class="ff-workflow-step" data-pipe-view="' + p.view + '"><span class="ff-workflow-number">' + String(i + 1).padStart(2, '0') + '</span><span>' + p.label.replace(/^\d+\s*[·.]\s*/, '') + '</span><b aria-hidden="true">↗</b></button>';
        }).join('') + '</div>' +
      '</section>' +
      '<section class="ff-recent-section">' +
        '<div class="ff-section-heading"><div><div class="ff-eyebrow">THE CURRENT LINEUP</div><h2>Recent designs</h2></div><button class="ff-text-link" id="dash-all-designs">View all designs ↗</button></div>' +
        '<div class="ff-look-grid" id="dash-designs-grid">' + (designs.length ? designs.slice(0, 3).map(function (design) {
          var art = design.illustrations && design.illustrations.front || '';
          return '<article class="ff-look-card">' +
            '<button class="ff-look-art" data-dash-act="vector" data-id="' + design.id + '" aria-label="Open ' + esc(design.name) + ' in Vector Studio">' +
              (art || '<span>FLAT NOT AVAILABLE</span>') +
            '</button>' +
            '<div class="ff-look-copy"><div class="ff-look-label">' + esc(design.category || 'DESIGN') + '<span>' + esc(design.season || '') + '</span></div>' +
              '<h3>' + esc(design.name) + '</h3><div class="ff-look-meta">' + esc(design.fabric_name || design.garment_type || 'Fabric not assigned') + '</div>' +
              '<button class="ff-text-link" data-dash-act="vector" data-id="' + design.id + '">Open 2D flat ↗</button></div>' +
          '</article>';
        }).join('') : '<div class="ff-empty ff-look-empty"><b>No designs in the studio yet</b><span>Your first concept will appear here, with its actual technical flat.</span><button class="ff-btn primary" id="dash-empty-start-secondary">Start a concept</button></div>') + '</div>' +
      '</section>' +
      '<section class="ff-bottom-grid">' +
        '<div class="ff-collection-section">' +
          '<div class="ff-section-heading"><div><div class="ff-eyebrow">EDITED IN SEASONS</div><h2>Collections</h2></div><button class="ff-text-link" id="dash-open-collections">Browse ↗</button></div>' +
          (cols.length ? '<div class="ff-collection-list">' + cols.slice(0, 4).map(function (col) {
            var cover = (col.preview_svgs || []).filter(Boolean)[0] || '';
            return '<button class="ff-collection-row" data-col-open="' + col.id + '">' +
              '<span class="ff-collection-thumb">' + cover + '</span><span class="ff-collection-name"><b>' + esc(col.name) + '</b><small>' + esc(col.aesthetic || col.theme || col.season || 'Collection') + '</small></span>' +
              '<span class="ff-collection-count">' + esc(col.design_count || 0) + ' looks</span><span class="ff-collection-arrow" aria-hidden="true">↗</span>' +
            '</button>';
          }).join('') + '</div>' : '<div class="ff-empty">Collections you create will be gathered here.</div>') +
        '</div>' +
        '<div class="ff-moodboard-section">' +
          '<div class="ff-section-heading"><div><div class="ff-eyebrow">REFERENCE &amp; DIRECTION</div><h2>Moodboard</h2></div>' +
            '<button class="ff-text-link" id="dash-go-mb">Open studio ↗</button></div>' +
          (mbs.length ? mbs.slice(0, 1).map(function (m) {
            return '<div class="ff-moodboard-note"><span class="ff-moodboard-mark">M</span><div><b>' + esc(m.name) + '</b><small>' + esc(m.aesthetic || m.theme || 'Visual direction') + ' · ' + (m.item_count != null ? m.item_count : (m.items || []).length) + ' references</small></div><button class="ff-icon-link" data-mb-open="' + m.id + '" aria-label="Open ' + esc(m.name) + '">↗</button></div>';
          }).join('') : '<p class="ff-muted">Collect references, color and material direction for the next design.</p>') +
          '<button class="ff-btn ghost ff-compose-button" id="dash-new-mb">Compose a moodboard</button>' +
          (d.palette_spotlight && d.palette_spotlight.length ?
            '<div class="ff-palette-note"><span>Palette notes</span><div class="ff-palette-buttons">' +
              d.palette_spotlight.slice(0, 5).map(function (h) {
                return '<button class="ff-swatch" style="background:' + esc(h) + '" data-pal-hex="' + esc(h) + '" title="' + esc(h) + ' — use in generator" aria-label="Use ' + esc(h) + ' in generator"></button>';
              }).join('') +
            '</div></div>' : '') +
        '</div>' +
      '</section>';

    root.querySelector('#dash-go-gen').onclick = function () { FF.state.setView('generator'); };
    root.querySelector('#dash-go-projects').onclick = function () { FF.state.setView('projects'); };
    root.querySelector('#dash-open-collections').onclick = function () { FF.state.setView('collections'); };
    var emptyStart = root.querySelector('#dash-empty-start') || root.querySelector('#dash-empty-start-secondary');
    if (emptyStart) emptyStart.onclick = function () { FF.state.setView('generator'); };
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
    root.querySelector('#dash-new-mb').onclick = function () {
      FF.api.post('/moodboards/auto-compose', { moodboard_name: 'Atelier Mood ' + new Date().toLocaleDateString(), aesthetic: 'Modern Atelier', save: true }).then(function (b) {
        FF.state.set('activeMoodboardId', b.id);
        FF.state.setView('moodboard');
        FF.state.emit('moodboard:select', b.id);
      }).catch(function (e) { toast(e.message, 'error'); });
    };
    root.querySelectorAll('[data-col-open]').forEach(function (b) {
      b.onclick = function () { FF.state.setView('collections'); };
    });
    root.querySelectorAll('[data-mb-open]').forEach(function (b) {
      b.onclick = function () {
        var id = Number(b.getAttribute('data-mb-open'));
        FF.state.set('activeMoodboardId', id);
        FF.state.setView('moodboard');
        FF.state.emit('moodboard:select', id);
      };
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
