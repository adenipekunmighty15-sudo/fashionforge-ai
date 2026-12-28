/* FashionForge AI — AI Fashion Studio (concept generator, reference palettes, variations, colorways, save). */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var CATEGORIES = ['dresses', 'shirts', 'blouses', 'trousers', 'skirts', 'jackets', 'outerwear', 'traditional', 'streetwear', 'sportswear', 'suits', 'footwear', 'accessories'];
  var PROMPT_IDEAS = [
    'A belted silk-crepe trench dress with storm flap, horn buttons and deep pockets for resort evenings',
    'Oversized structured denim-trucker inspired atelier jacket with contrast topstitching and box pleats',
    'Bias-cut champagne satin slip dress with draped cowl neckline and delicate spaghetti straps',
    'Wide-sleeve flowing boubou kaftan in indigo and gold with original geometric neckline embroidery',
    'Retro-modern cropped sportswear track jacket with raglan sleeves and bold contrast piping',
    'High-waisted wide-leg pleated wool trousers with cuffed hem and tailored waistband tabs',
    'Single-breasted peak lapel wool blazer in deep oxblood with satin lining and welt pockets',
    'Heavyweight streetwear hoodie with dropped shoulders, kangaroo pocket and cargo trousers'
  ];

  var state = {
    root: null,
    concepts: [],
    parsed: null,
    imageService: null,
    referenceAnalysis: null,
    refs: [],
    refsPalette: [],
    useRefPalette: true,
    palette: ['#7e2636', '#c9b48f', '#2b2d36'],
    busy: false,
    collections: [],
    projects: []
  };

  function hexSafe(c) { return /^#[0-9a-fA-F]{6}$/.test(String(c || '')) ? c : '#888888'; }

  function applyPaletteToDoc(doc, oldPal, newPal) {
    var copy = JSON.parse(JSON.stringify(doc || {}));
    if (!copy.views) return copy;
    var old = (oldPal || []).map(function (c) { return String(c).toLowerCase(); });
    Object.keys(copy.views).forEach(function (v) {
      var layers = (copy.views[v] && copy.views[v].layers) || [];
      layers.forEach(function (layer) {
        (layer.elements || []).forEach(function (el) {
          if (el.fill && el.fill !== 'none') {
            var idx = old.indexOf(String(el.fill).toLowerCase());
            if (idx >= 0 && newPal[idx]) el.fill = newPal[idx];
          }
        });
      });
    });
    copy.palette = newPal.slice();
    return copy;
  }

  function refreshConceptIllustrations(concept, done) {
    FF.api.post('/vector/render', { vector_doc: concept.vector_doc }).then(function (r) {
      concept.illustrations = r.illustrations;
      renderConcepts();
      if (done) done(true);
    }).catch(function (e) {
      FF.toast('Preview update failed: ' + e.message, 'error');
      if (done) done(false);
    });
  }

  function renderRefs() {
    var el = state.root.querySelector('#gen-ref-list');
    if (!el) return;
    if (!state.refs.length) {
      el.innerHTML = '<div class="ff-muted ff-small">No reference images uploaded yet. Upload PNG/JPEG/WebP — palettes are extracted from actual pixels in your browser.</div>';
      return;
    }
    el.innerHTML = state.refs.map(function (a, i) {
      return '<div class="ff-list-item" style="display:flex;gap:10px;align-items:center;margin-bottom:6px">' +
        '<img src="' + FF.esc(FF.assetUrl(a.url)) + '" alt="Reference" style="width:52px;height:62px;object-fit:cover;border-radius:5px;border:1px solid var(--border)" />' +
        '<div style="flex:1;min-width:0"><div class="ff-small" style="font-weight:600;overflow:hidden;text-overflow:ellipsis">' + FF.esc(a.filename) + '</div>' +
        (a.palette && a.palette.length ? '<div class="mt-8">' + FF.ui.swatchRow(a.palette) + '</div>' : '<div class="ff-small ff-muted">Palette pending</div>') +
        '</div><button class="ff-btn ghost sm" data-ref-analyze="' + i + '">Analyze</button><button class="ff-btn ghost sm" data-ref-del="' + i + '">✕</button></div>';
    }).join('');
    el.querySelectorAll('[data-ref-del]').forEach(function (b) {
      b.onclick = function () {
        state.refs.splice(Number(b.getAttribute('data-ref-del')), 1);
        recomputeRefPalette();
        renderRefs();
      };
    });
    el.querySelectorAll('[data-ref-analyze]').forEach(function (b) {
      b.onclick = function () { analyzeReference(state.refs[Number(b.getAttribute('data-ref-analyze'))]); };
    });
  }

  function recomputeRefPalette() {
    var seen = {};
    state.refsPalette = [];
    state.refs.forEach(function (r) {
      (r.palette || []).forEach(function (c) {
        var k = String(c).toLowerCase();
        if (!seen[k]) { seen[k] = true; state.refsPalette.push(k); }
      });
    });
    var box = state.root.querySelector('#gen-ref-palette');
    if (box) box.innerHTML = state.refsPalette.length
      ? '<div class="ff-row">' + FF.ui.swatchRow(state.refsPalette.slice(0, 10)) + '<span class="ff-small ff-muted">' + (state.useRefPalette ? 'Included in generation' : 'Extracted (not forced)') + '</span></div>'
      : '';
  }

  function extractClientPalette(fileUrl) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () {
        try {
          var c = document.createElement('canvas');
          var w = 90, h = Math.max(1, Math.round(90 * (img.height / img.width)));
          c.width = w; c.height = h;
          var ctx = c.getContext('2d');
          ctx.drawImage(img, 0, 0, w, h);
          var data = ctx.getImageData(0, 0, w, h).data;
          var buckets = {};
          for (var i = 0; i < data.length; i += 4) {
            if (data[i + 3] < 128) continue;
            var r = data[i], g = data[i + 1], b = data[i + 2];
            var key = (r >> 4) + ',' + (g >> 4) + ',' + (b >> 4);
            if (!buckets[key]) buckets[key] = { r: 0, g: 0, b: 0, n: 0 };
            buckets[key].r += r; buckets[key].g += g; buckets[key].b += b; buckets[key].n++;
          }
          var sorted = Object.keys(buckets).map(function (k) {
            var o = buckets[k];
            return { hex: '#' + [Math.round(o.r / o.n), Math.round(o.g / o.n), Math.round(o.b / o.n)].map(function (v) { return ('0' + v.toString(16)).slice(-2); }).join(''), n: o.n };
          }).sort(function (a, b) { return b.n - a.n; });
          var chosen = [];
          sorted.forEach(function (item) {
            if (chosen.length >= 5) return;
            var dup = chosen.some(function (c) {
              var dr = parseInt(c.slice(1, 3), 16) - parseInt(item.hex.slice(1, 3), 16);
              var dg = parseInt(c.slice(3, 5), 16) - parseInt(item.hex.slice(3, 5), 16);
              var db = parseInt(c.slice(5, 7), 16) - parseInt(item.hex.slice(5, 7), 16);
              return Math.sqrt(dr * dr + dg * dg + db * db) < 42;
            });
            if (!dup) chosen.push(item.hex);
          });
          resolve(chosen);
        } catch (e) { reject(e); }
      };
      img.onerror = function () { reject(new Error('Could not decode reference image')); };
      img.src = fileUrl;
    });
  }

  function uploadReferenceFiles(files) {
    var arr = Array.prototype.slice.call(files || []);
    if (!arr.length) return;
    FF.toast('Uploading ' + arr.length + ' reference image(s)...');
    arr.reduce(function (p, file) {
      return p.then(function () {
        return FF.api.upload(file).then(function (asset) {
          return extractClientPalette(FF.assetUrl(asset.url)).then(function (pal) {
            asset.palette = pal;
            state.refs.push(asset);
            renderRefs();
            recomputeRefPalette();
            if (state.refsPalette.length) state.palette = state.refsPalette.slice(0, 5);
            renderPaletteEditor();
          });
        }).catch(function (e) {
          FF.toast('Reference rejected: ' + e.message, 'error');
        });
      });
    }, Promise.resolve());
  }

  function analyzeReference(asset) {
    if (!asset) { FF.toast('Upload or select a reference image first', 'info'); return; }
    var palette = asset.palette || state.refsPalette || [];
    FF.api.post('/assets/analyze-reference', { asset_id: asset.id, palette: palette.slice(0, 8), prompt: state.root.querySelector('#gen-prompt').value }).then(function (r) {
      state.referenceAnalysis = r;
      FF.ui.modal({
        title: 'Reference Color & Style Analysis',
        width: '680px',
        html: '<div class="mb-12">' + FF.ui.swatchRow(r.palette) + '</div>' +
          '<div class="ff-stack">' +
          '<div class="ff-list-item"><strong>Temperature:</strong> ' + FF.esc(r.temperature_note) + '</div>' +
          '<div class="ff-list-item"><strong>Contrast:</strong> ' + FF.esc(r.contrast_note) + '</div>' +
          '<div class="ff-list-item"><strong>Lightness:</strong> ' + FF.esc(r.lightness_note) + '</div>' +
          '<div class="ff-list-item"><strong>Harmony:</strong> ' + FF.esc(r.harmony_note) + '</div>' +
          '</div><div class="ff-h3 mt-16">Style Notes</div><ul>' + (r.style_notes || []).map(function (s) { return '<li>' + FF.esc(s) + '</li>'; }).join('') + '</ul>' +
          '<div class="ff-h3">Suggested Fabric Pairings</div>' + (r.fabric_pairings || []).map(function (f) {
            return '<div class="ff-list-item"><strong>' + FF.esc(f.name) + '</strong> — ' + FF.esc(f.reason) + '</div>';
          }).join('') +
          '<div class="ff-disclaimer mt-12">' + FF.esc(r.honesty_note) + '</div>'
      });
    }).catch(function (e) { FF.toast(e.message, 'error'); });
  }

  function renderPaletteEditor() {
    var el = state.root.querySelector('#gen-palette-editor');
    if (!el) return;
    el.innerHTML = state.palette.map(function (c, i) {
      return '<label style="display:inline-flex;align-items:center;gap:4px;font-size:11px"><input type="color" data-pal-idx="' + i + '" value="' + hexSafe(c) + '" />' + hexSafe(c) + '</label>';
    }).join('') + ' <button type="button" class="ff-btn ghost sm" id="gen-pal-add">+</button> <button type="button" class="ff-btn ghost sm" id="gen-pal-harmony">Harmonies</button>';
    el.querySelectorAll('[data-pal-idx]').forEach(function (inp) {
      inp.onchange = function () {
        state.palette[Number(inp.getAttribute('data-pal-idx'))] = inp.value;
        renderPaletteEditor();
      };
    });
    el.querySelector('#gen-pal-add').onclick = function () {
      if (state.palette.length < 6) state.palette.push('#b08d57');
      renderPaletteEditor();
    };
    el.querySelector('#gen-pal-harmony').onclick = function () {
      FF.api.post('/colorways', { base_colors: state.palette, count: 6, harmony: 'auto' }).then(function (r) {
        var list = r.colorways || [];
        FF.ui.modal({
          title: 'Color Harmonies — click to apply',
          width: '680px',
          html: '<div class="ff-grid-3">' + list.map(function (cw, i) {
            return '<button class="ff-card" style="text-align:left;cursor:pointer" data-hw="' + i + '"><div style="font-weight:600;margin-bottom:6px">' + FF.esc(cw.name) + '</div>' + FF.ui.swatchRow(cw.palette) + '</button>';
          }).join('') + '</div>',
          onMount: function (body) {
            body.querySelectorAll('[data-hw]').forEach(function (btn) {
              btn.onclick = function () {
                state.palette = (list[Number(btn.getAttribute('data-hw'))].palette || []).slice(0, 6);
                renderPaletteEditor();
                FF.ui.closeModal();
                FF.toast('Palette applied to generator', 'success');
              };
            });
          }
        });
      }).catch(function (e) { FF.toast(e.message, 'error'); });
    };
  }

  function readForm() {
    var q = function (id) { return state.root.querySelector('#' + id); };
    return {
      prompt: q('gen-prompt').value.trim(),
      category: q('gen-category').value || undefined,
      garment_type: q('gen-garment-type').value.trim() || undefined,
      occasion: q('gen-occasion').value.trim() || undefined,
      aesthetic: q('gen-aesthetic').value.trim() || undefined,
      season: q('gen-season').value.trim() || 'SS27',
      count: Number(q('gen-count').value || 3),
      collection_id: Number(q('gen-collection').value) || undefined,
      project_id: Number(q('gen-project').value) || undefined
    };
  }

  async function generate() {
    if (state.busy) return;
    var form = readForm();
    if (!form.prompt && !form.garment_type) {
      FF.toast('Describe your fashion idea or specify a garment type first', 'info');
      return;
    }
    state.busy = true;
    var btn = state.root.querySelector('#gen-run');
    btn.disabled = true;
    btn.textContent = 'Designing concepts...';
    try {
      var body = Object.assign({}, form, {
        reference_asset_ids: state.refs.map(function (r) { return r.id; }),
        reference_palette: state.useRefPalette && state.refsPalette.length ? state.refsPalette.slice(0, 6) : undefined,
        palette: state.palette.length ? state.palette : undefined,
        save: false
      });
      var res = await FF.api.post('/generate', body);
      state.concepts = res.concepts || [];
      state.parsed = res.parsed || null;
      state.imageService = res.image_service || null;
      FF.state.set('lastConcepts', state.concepts);
      renderMeta();
      renderConcepts();
      if (form.collection_id) {
        var sel = state.root.querySelector('#gen-collection');
        sel.dataset.lastCollection = String(form.collection_id);
      }
      FF.toast('Generated ' + state.concepts.length + ' distinct editable concept(s)', 'success');
    } catch (e) {
      FF.toast('Generation failed: ' + e.message, 'error');
    } finally {
      state.busy = false;
      btn.disabled = false;
      btn.textContent = 'Generate Collection Concepts';
    }
  }

  function renderMeta() {
    var el = state.root.querySelector('#gen-meta');
    if (!el) return;
    var html = '';
    if (state.imageService && state.imageService.reason) {
      html += '<div class="ff-notice-bar"><strong>Visualization note:</strong> ' + FF.esc(state.imageService.reason) + '</div>';
    }
    if (state.parsed) {
      var p = state.parsed;
      html += '<div class="ff-card mb-12"><div class="ff-h3">Design Brief Interpretation</div><div class="ff-row" style="gap:6px">' +
        ['garment_type', 'category', 'silhouette', 'neckline', 'sleeve_design', 'length', 'pattern_direction', 'aesthetic', 'occasion'].filter(function (k) { return p[k]; })
          .map(function (k) { return '<span class="ff-badge info">' + FF.esc(k.replace('_', ' ')) + ': ' + FF.esc(p[k]) + '</span>'; }).join('') +
        '</div>' + (p.colors && p.colors.length ? '<div class="mt-8">' + FF.ui.swatchRow(p.colors) + '</div>' : '') + '</div>';
    }
    el.innerHTML = html;
  }

  function conceptToDesignLike(concept) {
    return Object.assign({}, concept.spec || {}, {
      name: concept.concept_name,
      description: concept.rationale,
      tech_notes: (concept.construction_notes || []).join('\n'),
      vector_doc: concept.vector_doc,
      illustrations: concept.illustrations,
      id: null,
      status: 'Concept'
    });
  }

  function renderConcepts() {
    var wrap = state.root.querySelector('#gen-concepts');
    if (!wrap) return;
    if (!state.concepts.length) {
      wrap.innerHTML = '<div class="ff-empty"><h3 class="ff-h2">Ready to sketch your next line</h3><p>Describe a garment, upload reference images for palette inspiration, or choose a prompt chip above. FashionForge produces editable front/back/side technical flats, colorways, fabric pairings and full outfit formulas.</p></div>';
      return;
    }
    wrap.innerHTML = state.concepts.map(function (c, idx) {
      var s = c.spec || {};
      var ill = c.illustrations || {};
      var outfit = c.outfit || {};
      return '<article class="ff-card ff-concept-card" data-concept="' + idx + '">' +
        '<div class="ff-row mb-8" style="justify-content:space-between;align-items:flex-start">' +
          '<div><div class="ff-eyebrow">Concept ' + (idx + 1) + ' · ' + FF.esc(s.category || 'garment') + '</div>' +
          '<h3 class="ff-h2" style="margin-bottom:2px">' + FF.esc(c.concept_name) + '</h3>' +
          '<div class="ff-muted ff-small">' + FF.esc(c.tagline || '') + '</div></div>' +
          FF.ui.swatchRow(s.color_palette || []) +
        '</div>' +
        '<p class="ff-small" style="margin:4px 0 10px">' + FF.esc(c.rationale || '') + '</p>' +
        '<div class="ff-tabs" data-concept-tabs="' + idx + '">' +
          '<button class="ff-tab active" data-viewmode="flats">Technical Flats (F/B/S)</button>' +
          '<button class="ff-tab" data-viewmode="outfit">Full Outfit Croquis</button>' +
        '</div>' +
        '<div data-pane="flats" class="ff-concept-views">' +
          '<div class="ff-concept-view-box" data-ill="front">Front</div>' +
          '<div class="ff-concept-view-box" data-ill="back">Back</div>' +
          '<div class="ff-concept-view-box" data-ill="side">Side</div>' +
        '</div>' +
        '<div data-pane="outfit" class="hidden ff-canvas-stage" style="min-height:0;padding:8px"><div style="max-width:280px;margin:0 auto;width:100%" data-outfit-svg></div></div>' +
        '<div class="ff-grid-2" style="grid-template-columns:1fr 1fr;margin:10px 0;gap:10px">' +
          '<div class="ff-card" style="padding:10px;box-shadow:none"><div class="ff-h3">Live Palette Edit</div><div class="ff-row" data-live-colors style="gap:6px"></div>' +
            '<div class="ff-small ff-muted mt-8" style="font-weight:600">Curated Colorways</div>' +
            '<div data-colorways style="display:flex;flex-wrap:wrap;gap:5px;margin-top:4px"></div></div>' +
          '<div class="ff-card" style="padding:10px;box-shadow:none"><div class="ff-h3">Fabric Suggestions</div><div data-fabrics></div></div>' +
        '</div>' +
        '<div class="ff-small mb-8"><strong>Details:</strong> ' + (c.details_and_accessories || []).map(function (d) { return '<span class="ff-badge">' + FF.esc(d) + '</span>'; }).join(' ') + '</div>' +
        '<div class="ff-small mb-8"><strong>Outfit:</strong> Top: ' + FF.esc(outfit.top || s.garment_type || '') + ' · Bottom: ' + FF.esc(outfit.bottom || '—') + ' · Outerwear: ' + FF.esc(outfit.outerwear || '—') + ' · Shoes: ' + FF.esc(outfit.footwear || '—') + '</div>' +
        '<details class="ff-small mb-8"><summary style="cursor:pointer;font-weight:600">Construction & spec notes (' + (c.construction_notes || []).length + ')</summary><ul>' +
          (c.construction_notes || []).map(function (n) { return '<li>' + FF.esc(n) + '</li>'; }).join('') + '</ul>' +
          '<div class="ff-muted">Silhouette: ' + FF.esc(s.silhouette) + ' · Neckline: ' + FF.esc(s.neckline) + ' · Sleeve: ' + FF.esc(s.sleeve_design) + '</div></details>' +
        '<div class="ff-toolbar" style="border-top:1px solid var(--border-soft);padding-top:10px">' +
          '<button class="ff-btn primary sm" data-act="save">Save Design</button>' +
          '<button class="ff-btn ghost sm" data-act="vector">2D Vector Studio</button>' +
          '<button class="ff-btn ghost sm" data-act="pattern3d">Pattern &amp; 3D</button>' +
          '<button class="ff-btn ghost sm" data-act="mood">Add to Moodboard</button>' +
        '</div>' +
      '</article>';
    }).join('');

    wrap.querySelectorAll('[data-concept]').forEach(function (card) {
      var idx = Number(card.getAttribute('data-concept'));
      var c = state.concepts[idx];
      card.querySelector('[data-ill="front"]').insertAdjacentHTML('beforeend', (c.illustrations && c.illustrations.front) || '');
      card.querySelector('[data-ill="back"]').insertAdjacentHTML('beforeend', (c.illustrations && c.illustrations.back) || '');
      card.querySelector('[data-ill="side"]').insertAdjacentHTML('beforeend', (c.illustrations && c.illustrations.side) || '');
      var outBox = card.querySelector('[data-outfit-svg]');
      if (c.outfit_svg) outBox.innerHTML = c.outfit_svg;

      card.querySelectorAll('[data-viewmode]').forEach(function (tab) {
        tab.onclick = function () {
          card.querySelectorAll('[data-viewmode]').forEach(function (t) { t.classList.toggle('active', t === tab); });
          var mode = tab.getAttribute('data-viewmode');
          card.querySelector('[data-pane="flats"]').classList.toggle('hidden', mode !== 'flats');
          card.querySelector('[data-pane="outfit"]').classList.toggle('hidden', mode !== 'outfit');
        };
      });

      // Live colors
      var lc = card.querySelector('[data-live-colors]');
      function paintLiveColors() {
        lc.innerHTML = (c.spec.color_palette || []).map(function (hex, i) {
          return '<label style="font-size:10px;display:inline-flex;align-items:center;gap:3px"><input type="color" data-lc="' + i + '" value="' + hexSafe(hex) + '" />' + (i === 0 ? 'Main' : i === 1 ? 'Sub' : 'Acc') + '</label>';
        }).join('');
        lc.querySelectorAll('[data-lc]').forEach(function (inp) {
          inp.onchange = function () {
            var i = Number(inp.getAttribute('data-lc'));
            var oldPal = (c.spec.color_palette || []).slice();
            var newPal = oldPal.slice();
            newPal[i] = inp.value;
            c.spec.color_palette = newPal;
            c.vector_doc = applyPaletteToDoc(c.vector_doc, oldPal, newPal);
            paintLiveColors();
            refreshConceptIllustrations(c);
          };
        });
      }
      paintLiveColors();

      var cwBox = card.querySelector('[data-colorways]');
      cwBox.innerHTML = (c.colorways || []).map(function (cw, ci) {
        return '<button class="ff-chip" style="padding:3px 7px" data-cw="' + ci + '" title="' + FF.esc(cw.name) + '">' + FF.ui.swatchRow((cw.palette || []).slice(0, 4)) + '</button>';
      }).join('');
      cwBox.querySelectorAll('[data-cw]').forEach(function (b) {
        b.onclick = function () {
          var cw = (c.colorways || [])[Number(b.getAttribute('data-cw'))];
          if (!cw) return;
          var oldPal = (c.spec.color_palette || []).slice();
          var newPal = (cw.palette || []).slice();
          c.spec.color_palette = newPal;
          c.vector_doc = applyPaletteToDoc(c.vector_doc, oldPal, newPal);
          paintLiveColors();
          card.querySelector('.ff-row > .ff-swatches').outerHTML = FF.ui.swatchRow(newPal);
          refreshConceptIllustrations(c);
          FF.toast('Colorway applied: ' + cw.name, 'success');
        };
      });

      var fBox = card.querySelector('[data-fabrics]');
      fBox.innerHTML = (c.fabric_suggestions || []).map(function (f, fi) {
        return '<div class="ff-row" style="justify-content:space-between;gap:6px;padding:3px 0;border-bottom:1px solid var(--border-soft)">' +
          '<div class="ff-small"><strong>' + FF.esc(f.name) + '</strong> <span class="ff-muted">(' + Math.round(f.match_score || 0) + '% match)</span><div class="ff-muted" style="font-size:10.5px">' + FF.esc((f.reasons || [])[0] || '') + '</div></div>' +
          '<button class="ff-btn ghost sm" data-fb="' + fi + '">Use</button></div>';
      }).join('');
      fBox.querySelectorAll('[data-fb]').forEach(function (b) {
        b.onclick = function () {
          var f = (c.fabric_suggestions || [])[Number(b.getAttribute('data-fb'))];
          if (!f) return;
          c.spec.fabric_id = f.fabric_id;
          c.spec.fabric_name = f.name;
          FF.toast('Fabric set to ' + f.name + ' for this concept', 'success');
        };
      });

      card.querySelectorAll('[data-act]').forEach(function (btn) {
        btn.onclick = function () {
          var act = btn.getAttribute('data-act');
          if (act === 'save') return openSaveConceptModal(c, idx);
          if (act === 'vector') {
            if (FF.VectorStudio && FF.VectorStudio.loadConcept) FF.VectorStudio.loadConcept(c);
            FF.state.selectDesign(conceptToDesignLike(c));
            FF.state.setView('vector');
            FF.toast('Concept loaded in 2D Vector Studio — edit paths, layers and details', 'success');
          } else if (act === 'pattern3d') {
            var dLike = conceptToDesignLike(c);
            FF.state.selectDesign(dLike);
            if (FF.Studio3D && FF.Studio3D.updateFromDesign) FF.Studio3D.updateFromDesign(dLike);
            if (FF.PatternStudio && FF.PatternStudio.loadDesign) FF.PatternStudio.loadDesign(dLike);
            FF.state.setView('pattern3d');
          } else if (act === 'mood') {
            sendConceptToMoodboard(c);
          }
        };
      });
    });
  }

  function sendConceptToMoodboard(c) {
    // Add as design sketch once saved, or directly via outfit svg on active board via MoodboardStudio's board flow
    saveConceptPrompt(c, function (saved) {
      FF.api.post('/moodboards/auto-compose', {
        moodboard_name: c.concept_name + ' — Concept Board',
        aesthetic: (c.spec && c.spec.aesthetic) || 'Atelier',
        occasion: (c.spec && c.spec.occasion) || 'Daywear',
        season: (c.spec && c.spec.season) || 'SS27',
        palette: (c.spec && c.spec.color_palette) || [],
        save: true
      }).then(function () {
        FF.state.set('pendingMoodboardDesign', saved);
        FF.toast('Saved design and composed a matching moodboard. Opening Moodboard Studio...', 'success');
        FF.state.setView('moodboard');
        if (FF.MoodboardStudio) FF.state.emit('moodboard:reload');
      }).catch(function (e) { FF.toast('Moodboard compose failed: ' + e.message, 'error'); });
    });
  }

  function saveConceptPrompt(c, cb, fixedName) {
    var collections = state.collections || [];
    FF.ui.modal({
      title: 'Save Concept as Design',
      width: '520px',
      html: '<div class="ff-field"><label class="ff-label">Design name</label><input id="sc-name" class="ff-input" value="' + FF.esc(fixedName || c.concept_name) + '" /></div>' +
        '<div class="ff-split"><div class="ff-field"><label class="ff-label">Collection</label><select id="sc-col" class="ff-select"><option value="">None</option>' +
          collections.map(function (col) { return '<option value="' + col.id + '">' + FF.esc(col.name) + '</option>'; }).join('') + '</select></div>' +
          '<div class="ff-field"><label class="ff-label">Project</label><select id="sc-proj" class="ff-select"><option value="">None</option>' +
          (state.projects || []).map(function (p) { return '<option value="' + p.id + '">' + FF.esc(p.name) + '</option>'; }).join('') + '</select></div></div>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="sc-save-btn">Save Design</button></div>',
      onMount: function (body) {
        var formCol = readForm().collection_id;
        var formProj = readForm().project_id;
        if (formCol) body.querySelector('#sc-col').value = String(formCol);
        if (formProj) body.querySelector('#sc-proj').value = String(formProj);
        body.querySelector('#sc-save-btn').onclick = async function () {
          var btn = body.querySelector('#sc-save-btn');
          btn.disabled = true;
          try {
            var saved = await FF.api.post('/designs/from-concept', {
              concept: c,
              name: undefined,
              collection_id: Number(body.querySelector('#sc-col').value) || null,
              project_id: Number(body.querySelector('#sc-proj').value) || null,
              overrides: { name: body.querySelector('#sc-name').value.trim() || c.concept_name }
            });
            FF.ui.closeModal();
            FF.state.emit('design:saved', saved);
            FF.toast('Saved "' + saved.name + '" to inventory', 'success');
            if (cb) cb(saved);
          } catch (e) {
            btn.disabled = false;
            FF.toast('Save failed: ' + e.message, 'error');
          }
        };
      }
    });
  }

  function openSaveConceptModal(c) { saveConceptPrompt(c, function (saved) {
    FF.ui.modal({
      title: 'Design Saved',
      width: '460px',
      html: '<p><strong>' + FF.esc(saved.name) + '</strong> is now in your collection inventory with vector flats and parametric specs.</p>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Continue designing</button>' +
        '<button class="ff-btn primary" id="sv-tech">Open Tech Pack</button></div>',
      onMount: function (body) {
        body.querySelector('#sv-tech').onclick = function () {
          FF.ui.closeModal();
          FF.state.selectDesign(saved);
          FF.state.setView('techpack');
          if (FF.TechPackView && FF.TechPackView.loadDesign) FF.TechPackView.loadDesign(saved.id);
        };
      }
    });
  }); }

  FF.GeneratorView = {
    init: function () {
      state.root = document.getElementById('generator-root');
      if (!state.root) return;
      var saved = FF.state.get('lastConcepts');
      if (saved && saved.length) state.concepts = saved;

      state.root.innerHTML =
        '<div class="ff-split" style="grid-template-columns:minmax(300px,390px) 1fr;align-items:start">' +
          '<div class="ff-card" style="position:sticky;top:74px">' +
            '<div class="ff-eyebrow">AI Design Generator</div><h2 class="ff-h2">Fashion Studio</h2>' +
            '<p class="ff-small ff-muted">Turn text ideas and reference photos into original technical flats, colorways, fabrics and full outfit concepts.</p>' +
            '<div class="ff-field"><label class="ff-label" for="gen-prompt">Creative brief / prompt</label>' +
              '<textarea id="gen-prompt" class="ff-textarea" rows="4" placeholder="e.g. A belted silk-crepe trench dress with cowl neckline for resort evenings..."></textarea></div>' +
            '<div class="ff-field"><div class="ff-label">Inspiration starters (click to use)</div><div id="gen-chips" style="display:flex;flex-wrap:wrap;gap:5px"></div></div>' +
            '<div class="ff-split" style="gap:8px"><div class="ff-field"><label class="ff-label">Category override</label><select id="gen-category" class="ff-select"><option value="">Auto from prompt</option>' +
              CATEGORIES.map(function (c) { return '<option value="' + c + '">' + FF.esc(c.charAt(0).toUpperCase() + c.slice(1)) + '</option>'; }).join('') + '</select></div>' +
              '<div class="ff-field"><label class="ff-label">Concepts count</label><select id="gen-count" class="ff-select"><option>1</option><option>2</option><option selected>3</option><option>4</option><option>5</option></select></div></div>' +
            '<div class="ff-field"><label class="ff-label">Garment type (optional override)</label><input id="gen-garment-type" class="ff-input" placeholder="e.g. wrap coat, pleated midi skirt" /></div>' +
            '<div class="ff-split" style="gap:8px"><div class="ff-field"><label class="ff-label">Occasion</label><input id="gen-occasion" class="ff-input" placeholder="evening, workwear, resort" /></div>' +
              '<div class="ff-field"><label class="ff-label">Aesthetic</label><input id="gen-aesthetic" class="ff-input" placeholder="tailored minimal, street luxe" /></div></div>' +
            '<div class="ff-split" style="gap:8px"><div class="ff-field"><label class="ff-label">Season</label><input id="gen-season" class="ff-input" value="SS27" /></div>' +
              '<div class="ff-field"><label class="ff-label">Target project</label><select id="gen-project" class="ff-select"><option value="">None</option></select></div></div>' +
            '<div class="ff-field"><label class="ff-label">Save-to collection (when saving)</label><select id="gen-collection" class="ff-select"><option value="">Unassigned</option></select></div>' +
            '<div class="ff-field"><label class="ff-label">Palette direction</label><div id="gen-palette-editor" class="ff-row"></div></div>' +
            '<div class="ff-field"><label class="ff-label">Reference photos (PNG / JPEG / WebP, max 5 MB)</label>' +
              '<div id="gen-dropzone" class="ff-dropzone"><input id="gen-ref-input" type="file" accept="image/png,image/jpeg,image/webp" multiple style="display:none" /><div>Drop reference images here or <strong>browse files</strong></div><div class="ff-small ff-muted">Extracts pixel palettes locally — no external image service needed</div></div>' +
              '<label class="ff-switch mt-8"><input type="checkbox" id="gen-use-ref-pal" checked /> Use extracted reference palette in concepts</label>' +
              '<div id="gen-ref-palette" class="mt-8"></div><div id="gen-ref-list" class="mt-8"></div></div>' +
            '<div class="ff-toolbar"><button id="gen-run" class="ff-btn primary" style="flex:1;padding:11px">Generate Collection Concepts</button></div>' +
          '</div>' +
          '<div style="min-width:0"><div id="gen-meta"></div><div id="gen-concepts" class="ff-stack"></div></div>' +
        '</div>';

      state.root.querySelector('#gen-chips').innerHTML = PROMPT_IDEAS.map(function (p, i) {
        return '<button class="ff-chip" data-pi="' + i + '">' + FF.esc(p.slice(0, 38)) + '…</button>';
      }).join('');
      state.root.querySelectorAll('[data-pi]').forEach(function (b) {
        b.onclick = function () {
          state.root.querySelector('#gen-prompt').value = PROMPT_IDEAS[Number(b.getAttribute('data-pi'))];
        };
      });

      var dz = state.root.querySelector('#gen-dropzone');
      var inp = state.root.querySelector('#gen-ref-input');
      dz.onclick = function () { inp.click(); };
      inp.onchange = function () { uploadReferenceFiles(inp.files); inp.value = ''; };
      dz.ondragover = function (e) { e.preventDefault(); dz.classList.add('dragover'); };
      dz.ondragleave = function () { dz.classList.remove('dragover'); };
      dz.ondrop = function (e) { e.preventDefault(); dz.classList.remove('dragover'); uploadReferenceFiles(e.dataTransfer.files); };
      state.root.querySelector('#gen-use-ref-pal').onchange = function (e) {
        state.useRefPalette = e.target.checked;
        recomputeRefPalette();
      };
      state.root.querySelector('#gen-run').onclick = generate;

      Promise.all([FF.api.get('/collections'), FF.api.get('/projects')]).then(function (r) {
        state.collections = r[0] || [];
        state.projects = r[1] || [];
        state.root.querySelector('#gen-collection').innerHTML = '<option value="">Unassigned</option>' + state.collections.map(function (c) {
          return '<option value="' + c.id + '">' + FF.esc(c.name) + '</option>';
        }).join('');
        state.root.querySelector('#gen-project').innerHTML = '<option value="">None</option>' + state.projects.map(function (p) {
          return '<option value="' + p.id + '">' + FF.esc(p.name) + '</option>';
        }).join('');
        var pid = FF.state.get('activeProjectId');
        if (pid) state.root.querySelector('#gen-project').value = String(pid);
      }).catch(function () {});

      renderPaletteEditor();
      renderRefs();
      renderMeta();
      renderConcepts();

      FF.state.on('generator:seed', function (seed) {
        if (!seed) return;
        if (seed.prompt) state.root.querySelector('#gen-prompt').value = seed.prompt;
        if (seed.aesthetic) state.root.querySelector('#gen-aesthetic').value = seed.aesthetic;
        if (seed.occasion) state.root.querySelector('#gen-occasion').value = seed.occasion;
        if (seed.palette && seed.palette.length) { state.palette = seed.palette.slice(0, 6); renderPaletteEditor(); }
      });

      var seed0 = FF.state.get('generatorSeed');
      if (seed0) {
        FF.state.set('generatorSeed', null);
        setTimeout(function () { FF.state.emit('generator:seed', seed0); }, 50);
      }
    }
  };
})();
