/* FASHIONFORGE AI — studio3d.js
 * Parametric 3D mannequin + garment builder and interactive studio UI.
 * Uses window.FFThree (pure CPU software renderer; no WebGL, no CDN).
 *
 * SCENE UNITS: 1 unit = 1 cm, floor y = 0, +Z = FRONT (camera azimuth 0).
 * Ankle 8, knee 50, hip 92, waist 106, bust 122, shoulder 138, neck 142..150,
 * head top ~170. Camera target [0,92,0] with halfHeight 105 cm frames head-to-toe.
 *
 * HONESTY: geometry is parametric and linked to 2D pattern measurements; there is
 * NO physics-force cloth simulation and no verified fit.
 */
(function () {
  'use strict';

  var root = typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this);
  var FF = root.FF = root.FF || {};
  var T = root.FFThree;
  var baseMannequinMeshFn = T && T.buildMannequinMesh;

  var HONESTY_TEXT = 'Real-time parametric 3D mesh preview linked to 2D pattern measurements. Geometric drape & material shading — not physics-force cloth simulation or verified fit.';

  var DEFAULT_MEASUREMENTS = {
    height: 168, bust: 92, waist: 74, hip: 98, shoulder_width: 39,
    back_length: 40, sleeve_length: 58, armhole_depth: 22, neck_circ: 37,
    bicep: 32, wrist: 16, torso_length: 60, inseam: 76, outseam: 102,
    thigh: 58, knee: 40, skirt_length: 65, hem_circ: 104
  };

  var BLOCK_CATEGORY = {
    dress_bodice_skirt: 'dresses', shirt: 'shirts', jacket_blazer: 'jackets',
    trousers: 'trousers', skirt: 'skirts', coat: 'outerwear'
  };
  var CATEGORY_BLOCK = {
    dresses: 'dress_bodice_skirt', shirts: 'shirt', blouses: 'shirt',
    jackets: 'jacket_blazer', outerwear: 'coat', trousers: 'trousers',
    skirts: 'skirt', suits: 'jacket_blazer'
  };

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function num(v, fallback) { var n = Number(v); return isFinite(n) ? n : fallback; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function safeColor(hex, fallback) {
    return /^#[0-9a-fA-F]{6}$/.test(String(hex || '')) ? String(hex).toLowerCase() : fallback;
  }
  function rgbOf(hex) { return T ? T.hexToRgb(hex) : [180, 160, 140]; }
  function hexOf(rgb) { return T ? T.rgbToHex(rgb) : '#b4a08c'; }
  function mix(hexA, hexB, t) {
    var a = rgbOf(hexA), b = rgbOf(hexB);
    return hexOf([lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)]);
  }
  function has(str, words) {
    var s = String(str || '').toLowerCase();
    for (var i = 0; i < words.length; i++) if (s.indexOf(words[i]) >= 0) return true;
    return false;
  }
  function esc(s) { return FF && FF.esc ? FF.esc(s) : String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  }); }
  function toast(msg, type) { if (FF && FF.toast) FF.toast(msg, type); }

  // Body circumference (cm) -> elliptical X radius (cm). Elliptical depth rz ~ 0.78*rx.
  // 0.96 factor keeps the mannequin slightly inside the nominal circumference so
  // the garment shell (computed with ease) always sits cleanly outside the body.
  function bodyR(circ) { return clamp(num(circ, 92) / (Math.PI * 2) * 0.96, 4.5, 32); }
  function garmentR(circ, easeCm, factor) {
    return clamp((num(circ, 92) + easeCm) / (Math.PI * 2) * 1.10 * (factor || 1), 5.5, 46);
  }
  function easeFromProfile(profile) {
    return { fitted: 3, standard: 8, relaxed: 15, oversized: 24 }[profile] || 8;
  }
  function fabricProfile(fabricObj, fabricName) {
    var f = fabricObj || {};
    var text = [f.name, f.texture, f.sheen, f.category, f.fiber_composition, fabricName].join(' ').toLowerCase();
    var sheen = 0.16, weave = 'plain', foldAmp = 0.022, roughness = 0.62;
    if (f.sheen === 'high' || has(text, ['silk', 'satin', 'charmeuse', 'lamé', 'lame'])) {
      sheen = 0.72; weave = 'satin'; foldAmp = 0.042; roughness = 0.24;
    } else if (has(text, ['velvet', 'duchess'])) {
      sheen = 0.52; weave = 'satin'; foldAmp = 0.028; roughness = 0.38;
    } else if (has(text, ['denim', 'chambray'])) {
      sheen = 0.08; weave = 'denim'; foldAmp = 0.012; roughness = 0.85;
    } else if (has(text, ['twill', 'gabardine', 'serge', 'trench'])) {
      sheen = 0.12; weave = 'twill'; foldAmp = 0.016; roughness = 0.72;
    } else if (has(text, ['knit', 'jersey', 'rib', 'sweat', 'fleece', 'interlock'])) {
      sheen = 0.13; weave = has(text, ['rib']) ? 'rib' : 'knit'; foldAmp = 0.014; roughness = 0.76;
    } else if (has(text, ['linen', 'slub'])) {
      sheen = 0.14; weave = 'linen'; foldAmp = 0.026; roughness = 0.78;
    } else if (has(text, ['wool', 'tweed', 'flannel', 'melton', 'bouclé', 'boucle'])) {
      sheen = 0.09; weave = 'wool'; foldAmp = 0.018; roughness = 0.88;
    } else if (has(text, ['canvas', 'poplin', 'cotton'])) {
      sheen = 0.14; weave = 'canvas'; foldAmp = 0.020; roughness = 0.74;
    }
    return { sheen: sheen, weave: weave, foldAmp: foldAmp, roughness: roughness };
  }

  function makeEntry(mb, opts) {
    mb.computeNormals();
    return {
      mesh: mb,
      name: opts.name || 'garment',
      component: opts.component || 'bodice',
      garment: opts.garment !== false,
      mannequin: !!opts.mannequin,
      primaryHex: safeColor(opts.primaryHex, '#b86b5e'),
      secondaryHex: safeColor(opts.secondaryHex, '#3b2f2a'),
      accentHex: safeColor(opts.accentHex, '#d8b67a'),
      weave: opts.weave || 'plain',
      pattern: opts.pattern || 'solid',
      pattern_direction: opts.pattern_direction || 'vertical',
      sheen: opts.sheen === undefined ? 0.14 : opts.sheen,
      roughness: opts.roughness === undefined ? 0.65 : opts.roughness,
      alpha: opts.alpha === undefined ? 1 : opts.alpha,
      doubleSided: opts.doubleSided !== false,
      cullBack: !!opts.cullBack,
      ghostWireframe: !!opts.ghostWireframe
    };
  }

  // ---------------------------------------------------------------------------
  // Mannequin (full figure or classic atelier dress form on a stand)
  // ---------------------------------------------------------------------------
  function buildMannequin(opts) {
    opts = opts || {};
    if (opts.mode === 'hidden' || opts.visible === false) return [];
    var m = Object.assign({}, DEFAULT_MEASUREMENTS, opts.measurements || {});
    var ghost = opts.mode === 'ghost';
    var mode = (opts.mode === 'dressform' || ghost) && opts.baseMode !== 'full' ? 'dressform' : 'full';
    // Full mannequin is used for ghost mode so sleeves/trousers have a visible form.
    if (ghost) mode = 'full';
    var skin = safeColor(opts.color, '#d8cfc2');
    var common = {
      primaryHex: skin, secondaryHex: skin, accentHex: skin,
      weave: 'canvas', pattern: 'solid', sheen: 0.05, roughness: 0.9,
      doubleSided: false, cullBack: true,
      alpha: ghost ? 0.34 : 1,
      ghostWireframe: ghost,
      mannequin: true, garment: false,
      component: 'mannequin'
    };
    var out = [];
    if (mode === 'dressform') {
      var bodyR_hip = bodyR(m.hip), bodyR_waist = bodyR(m.waist), bodyR_bust = bodyR(m.bust);
      var shoulder = num(m.shoulder_width, 39) * 0.5;
      var mb = new T.MeshBuilder('dress_form');
      mb.addLathe({
        segments: 32, capBottom: true, capTop: true, piece: 'dress_form_torso',
        radiusFn: function (theta, j) {
          return (j >= 5 && j <= 7) ? (1 + 0.09 * Math.pow(Math.max(0, Math.cos(theta)), 2)) : 1;
        },
        profile: [
          [bodyR_hip * 0.92, 88, bodyR_hip * 0.72],
          [bodyR_hip, 93, bodyR_hip * 0.78],
          [bodyR_hip * 0.90, 100, bodyR_hip * 0.72],
          [bodyR_waist, 106, bodyR_waist * 0.78],
          [bodyR_waist * 1.03, 112, bodyR_waist * 0.8],
          [bodyR_bust * 0.95, 118, bodyR_bust * 0.76],
          [bodyR_bust, 123, bodyR_bust * 0.78],
          [bodyR_bust * 0.96, 130, bodyR_bust * 0.74],
          [(bodyR_bust + shoulder) * 0.52, 136, 8.6],
          [shoulder * 0.98, 139, 8.4],
          [6.6, 143, 6.0],
          [5.9, 147, 5.4]
        ]
      });
      out.push(makeEntry(mb, Object.assign({}, common, { name: 'dress_form' })));
      // Brass/wood neck finial cap
      var finial = new T.MeshBuilder('neck_finial');
      finial.addLathe({
        segments: 20, capBottom: true, capTop: true, piece: 'finial',
        profile: [[5.4, 147, 5.0], [5.8, 149, 5.4], [4.4, 153, 4.2], [2.2, 156, 2.2], [0.4, 157.5, 0.4]]
      });
      out.push(makeEntry(finial, Object.assign({}, common, {
        name: 'neck_finial', primaryHex: '#b08d57', sheen: 0.45, roughness: 0.4, weave: 'satin'
      })));
      // Stand pole + heavy round base
      var stand = new T.MeshBuilder('stand');
      stand.addTube([[0, 88, 0], [0, 46, 0], [0, 6, 0]], [1.8, 1.8, 1.8], 10, true, 'stand_pole');
      out.push(makeEntry(stand, Object.assign({}, common, {
        name: 'stand_pole', primaryHex: '#8b867f', sheen: 0.5, roughness: 0.35, weave: 'plain'
      })));
      var base = new T.MeshBuilder('stand_base');
      base.addLathe({
        segments: 28, capBottom: true, capTop: true, piece: 'stand_base',
        profile: [[21, 0.5, 21], [20.5, 3, 20.5], [17, 5, 17], [3.2, 6.5, 3.2]]
      });
      out.push(makeEntry(base, Object.assign({}, common, {
        name: 'stand_base', primaryHex: '#6d675f', sheen: 0.35, roughness: 0.45
      })));
    } else {
      var full = baseMannequinMeshFn ? baseMannequinMeshFn(m) : new T.MeshBuilder('mannequin');
      out.push(makeEntry(full, Object.assign({}, common, { name: 'full_mannequin' })));
    }
    return out;
  }

  // ---------------------------------------------------------------------------
  // Parametric garment
  // ---------------------------------------------------------------------------
  function necklineDrop(neckline, theta) {
    var front = Math.max(0, Math.cos(theta));
    var n = String(neckline || 'round jewel').toLowerCase();
    if (n.indexOf('v-neck') >= 0 || n.indexOf('vneck') >= 0) return 15 * Math.pow(front, 3);
    if (n.indexOf('square') >= 0) return front > 0.42 ? 7.5 : 2.5;
    if (n.indexOf('sweetheart') >= 0) return 3 + 8 * (1 - Math.abs(Math.sin(theta))) * (0.4 + 0.6 * front);
    if (n.indexOf('cowl') >= 0) return 12 * Math.pow(front, 2);
    if (n.indexOf('boat') >= 0) return 3.2;
    if (n.indexOf('notched') >= 0 || n.indexOf('lapel') >= 0) return 14 * Math.pow(front, 2.2);
    if (n.indexOf('mandarin') >= 0 || n.indexOf('high') >= 0) return 0.6;
    return 4.5 + 3.0 * front * front; // round jewel
  }

  function applyNeckline(profile, neckline) {
    return profile.map(function (p) {
      return [p[0], p[1], p[2], p[3] !== undefined ? p[3] : 0, p[4] !== undefined ? p[4] : 0,
        p[5] !== undefined ? p[5] : 0, p[6] !== undefined ? p[6] : 0];
    });
  }

  function armCenter(side, t, shoulderWidth) {
    var armR = num(shoulderWidth, 39) * 0.5 * 0.94;
    return [side * (armR + 10.5 * t + 1.6 * Math.sin(t * Math.PI)), 136 - 58 * t, 0.5 + 2.5 * t];
  }
  function armBodyRadius(t) { return lerp(5.2, 2.9, t); }

  function bodyLegRadius(y) {
    if (y >= 90) return 8.0;
    if (y >= 72) return lerp(7.0, 8.0, (y - 72) / 18);
    if (y >= 50) return lerp(5.6, 7.0, (y - 50) / 22);
    if (y >= 24) return lerp(4.4, 5.6, (y - 24) / 26);
    return lerp(3.6, 4.4, clamp((y - 8) / 16, 0, 1));
  }

  function buildGarment(spec, patternMeasurements, options) {
    spec = spec || {};
    options = options || {};
    var m = Object.assign({}, DEFAULT_MEASUREMENTS, patternMeasurements || {});
    var cat = String(spec.category || 'dresses').toLowerCase();
    var shape = String(spec.silhouette || 'A-line');
    var neckline = String(spec.neckline || 'round jewel');
    var sleeveStr = String(spec.sleeve_design || '');
    var palette = Array.isArray(spec.color_palette) && spec.color_palette.length ? spec.color_palette : ['#b86b5e', '#3b2f2a', '#d8b67a'];
    var primary = safeColor(palette[0], '#b86b5e');
    var secondary = safeColor(palette[1], mix(primary, '#1e1c1a', 0.55));
    var accent = safeColor(palette[2], mix(primary, '#b08d57', 0.55));
    var pattern = options.pattern || spec.pattern_direction || 'solid';
    if (pattern === 'none') pattern = 'solid';
    var fp = fabricProfile(options.fabricObj, spec.fabric_name);
    var explode = clamp(num(options.explode, 0), 0, 1);
    var vis = options.vis || {};
    var showComp = function (key) { return vis[key] !== false; };
    var lengthFactor = clamp(num(options.length_factor, 1), 0.5, 1.4);
    var sleeveFactor = clamp(num(options.sleeve_length_factor, spec.sleeve_length_factor === undefined ? 1 : spec.sleeve_length_factor), 0, 1.2);
    var easeCm = num(options.easeCm, easeFromProfile(options.ease_profile));
    var entries = [];
    var S = 34; // lathe segments

    var silhouetteScale = shape.toLowerCase().indexOf('oversized') >= 0 ? 1.16 :
      (shape.toLowerCase().indexOf('fitted') >= 0 ? 0.98 : (shape.toLowerCase().indexOf('tailored') >= 0 ? 1.03 : 1.08));
    var shoulderExt = shape.toLowerCase().indexOf('oversized') >= 0 ? 3.2 : 0;
    var shoulderW = num(m.shoulder_width, 39) + shoulderExt * 2;
    var hipR = garmentR(m.hip, easeCm, silhouetteScale);
    var waistR = garmentR(m.waist, easeCm, silhouetteScale * 0.98);
    var bustR = garmentR(m.bust, easeCm, silhouetteScale);
    var shoulderR = shoulderW * 0.5 + 1.2;
    var baseEntry = {
      primaryHex: primary, secondaryHex: secondary, accentHex: accent,
      weave: fp.weave, pattern: pattern,
      pattern_direction: spec.pattern_direction || 'vertical',
      sheen: fp.sheen, roughness: fp.roughness,
      doubleSided: true, cullBack: false, garment: true
    };

    var isOpenFront = cat === 'jackets' || cat === 'outerwear' || cat === 'suits';
    var isTraditional = cat === 'traditional';
    var isStreet = cat === 'streetwear';
    var isSport = cat === 'sportswear';
    var isTrouser = cat === 'trousers';
    var isSkirt = cat === 'skirts';
    var isShirt = cat === 'shirts' || cat === 'blouses';
    var isDress = cat === 'dresses';
    var isAccessory = cat === 'accessories';
    var isHoodie = isStreet && (has(spec.garment_type + ' ' + sleeveStr + ' ' + (options.decorative_details || []).join(' '), ['hoodie', 'hood', 'sweatshirt']) || !has(spec.garment_type, ['cargo', 'jacket']));
    var openGap = isOpenFront ? 0.20 : 0;

    // ---- Torso / bodice -----------------------------------------------------
    var bodiceBottom = isDress || isSkirt ? 95 : (isOpenFront ? (cat === 'outerwear' ? 72 : 86) : 88);
    var bodiceTop = 142;
    var bodiceProfile = [
      [hipR, bodiceBottom, hipR * 0.78],
      [hipR * 0.97, 98, hipR * 0.76],
      [waistR, 106, waistR * 0.78],
      [waistR * 1.03, 112, waistR * 0.80],
      [bustR * 0.96, 118, bustR * 0.76],
      [bustR, 123, bustR * 0.79],
      [bustR * 0.95, 130, bustR * 0.74],
      [(bustR + shoulderR) * 0.52, 136, 9.2],
      [shoulderR, 139, 9.0],
      [7.6, bodiceTop, 6.8]
    ];
    var hasBodice = (isDress || isShirt || isOpenFront || isTraditional || isStreet || isSport) && showComp('bodice');
    if (hasBodice) {
      var mb = new T.MeshBuilder('bodice');
      var foldAmp = isTraditional ? Math.max(0.03, fp.foldAmp * 1.6) : fp.foldAmp;
      mb.addLathe({
        profile: bodiceProfile,
        segments: S,
        thetaStart: openGap,
        thetaEnd: Math.PI * 2 - openGap,
        foldAmp: foldAmp,
        foldCount: isTraditional ? 12 : 8,
        foldPhase: 0.3,
        doubleSided: true,
        radiusFn: function (theta, j) {
          if (j >= 4 && j <= 6) return 1 + 0.08 * Math.pow(Math.max(0, Math.cos(theta)), 2);
          return 1;
        },
        transformFn: function (pos, theta) {
          var drop = necklineDrop(neckline, theta);
          if (pos[1] > 128 && drop > 0.5) {
            var f = clamp(1 - drop / 20, 0.22, 1);
            pos[1] = 128 + (pos[1] - 128) * f;
          }
          return pos;
        },
        piece: isOpenFront ? 'jacket_body' : (isShirt ? 'shirt_body' : 'bodice')
      });
      mb.translate(0, explode * 10, 0);
      entries.push(makeEntry(mb, Object.assign({}, baseEntry, { name: 'bodice', component: 'bodice' })));
      // Front placket for shirts
      if (isShirt && showComp('trim')) {
        var pl = new T.MeshBuilder('placket');
        pl.addGridPatch(2, 8, function (u, v) {
          var y = lerp(90, 138, v);
          var w = (u - 0.5) * 3.2;
          var r = lerp(hipR * 0.8, bustR * 0.82, clamp((y - 90) / 48, 0, 1)) + 0.6;
          return [w, y, r + 0.4];
        }, true, 'placket');
        pl.translate(0, explode * 10, 0);
        entries.push(makeEntry(pl, Object.assign({}, baseEntry, {
          name: 'placket', component: 'trim', primaryHex: mix(primary, '#ffffff', 0.12)
        })));
      }
    }

    // ---- Sleeves ------------------------------------------------------------
    var sleeveLen = clamp(num(m.sleeve_length, 58) * sleeveFactor, 0, 95);
    var sleeveFrac = clamp(sleeveLen / 58, 0, 1.35);
    var wideSleeve = isTraditional || has(sleeveStr + ' ' + spec.garment_type, ['wide', 'kimono', 'boubou', 'butterfly', 'wing', 'flared']) || isHoodie;
    var shortCap = sleeveFactor <= 0.001;
    if (showComp('sleeves') && !isTrouser && !isSkirt && !isAccessory && !shortCap) {
      var tMax = clamp(sleeveFrac, 0.08, 1.15);
      var steps = 8;
      for (var side = -1; side <= 1; side += 2) {
        var sMb = new T.MeshBuilder(side > 0 ? 'sleeve_right' : 'sleeve_left');
        var pts = [], rads = [];
        for (var k = 0; k <= steps; k++) {
          var t = tMax * (k / steps);
          var c = armCenter(side, t, shoulderW);
          // Offset outward so sleeve always encloses the mannequin arm.
          c[0] += side * (1.4 + (wideSleeve ? 2.0 * t : 0));
          c[2] += 0.4;
          pts.push(c);
          var baseR = armBodyRadius(t) + 2.4 + easeCm * 0.09 + shoulderExt * 0.35;
          if (wideSleeve) baseR += 3.5 + 11 * t;
          else if (has(sleeveStr, ['puff', 'balloon'])) baseR += 5 * Math.sin(t * Math.PI);
          rads.push(baseR);
        }
        sMb.addTube(pts, rads, 12, true, side > 0 ? 'sleeve_r' : 'sleeve_l');
        sMb.translate(side * explode * 24, explode * 5, 0);
        var sleeveColor = isSport || (isOpenFront && has(spec.decorative_details || [], ['raglan'])) ? secondary : primary;
        entries.push(makeEntry(sMb, Object.assign({}, baseEntry, {
          name: side > 0 ? 'sleeve_r' : 'sleeve_l', component: 'sleeves', primaryHex: sleeveColor
        })));
        // Cuff / ribbed cuff band
        if (sleeveFactor > 0.45 || isHoodie || isOpenFront) {
          var cuffMb = new T.MeshBuilder(side > 0 ? 'cuff_r' : 'cuff_l');
          var cEnd = pts[pts.length - 1];
          var cPrev = pts[pts.length - 2];
          cuffMb.addTube([cPrev, cEnd, [cEnd[0], cEnd[1] - 2.5, cEnd[2]]],
            [rads[rads.length - 1] + 0.35, rads[rads.length - 1] + 0.5, rads[rads.length - 1] * 0.92],
            12, true, 'cuff');
          cuffMb.translate(side * explode * 24, explode * 5, 0);
          entries.push(makeEntry(cuffMb, Object.assign({}, baseEntry, {
            name: side > 0 ? 'cuff_r' : 'cuff_l', component: 'trim',
            primaryHex: isHoodie || isSport ? secondary : mix(primary, '#ffffff', 0.1),
            weave: isHoodie || isSport ? 'rib' : fp.weave
          })));
        }
      }
    }

    // ---- Skirt (dresses, skirts, traditional) -------------------------------
    var skirtLength = clamp(num(m.skirt_length, 65) * lengthFactor, 22, 125);
    var hemY = Math.max(4, 106 - skirtLength);
    var silLow = shape.toLowerCase();
    var flare = silLow.indexOf('a-line') >= 0 ? 15 :
      (silLow.indexOf('oversized') >= 0 ? 24 :
        (silLow.indexOf('bias') >= 0 ? 9 :
          (silLow.indexOf('fitted') >= 0 || silLow.indexOf('pencil') >= 0 || silLow.indexOf('straight') >= 0 ? 2 : 8)));
    if (isTraditional) flare = 22;
    if ((isDress || isSkirt || isTraditional) && showComp('bottom')) {
      var sk = new T.MeshBuilder(isDress ? 'dress_skirt' : 'skirt');
      var rows = 12;
      var skProfile = [];
      for (var r = 0; r <= rows; r++) {
        var t2 = r / rows;
        var y = lerp(106, hemY, t2);
        var base = lerp(waistR, hipR * 1.02, clamp((106 - y) / 14, 0, 1));
        var rad = base + flare * Math.pow(t2, 1.25);
        skProfile.push([rad, y, rad * 0.79]);
      }
      sk.addLathe({
        profile: skProfile,
        segments: S + 4,
        foldAmp: isTraditional ? 0.045 : (silLow.indexOf('bias') >= 0 ? 0.038 : Math.max(0.016, fp.foldAmp * 1.25)),
        foldCount: silLow.indexOf('pleat') >= 0 ? 16 : 10,
        foldPhase: 0.4,
        doubleSided: true,
        piece: 'skirt'
      });
      sk.translate(0, -explode * 20, 0);
      entries.push(makeEntry(sk, Object.assign({}, baseEntry, {
        name: 'skirt', component: 'bottom',
        primaryHex: isSkirt ? primary : mix(primary, secondary, 0.06)
      })));
      // Waistband / sash
      if (showComp('trim')) {
        var wb = new T.MeshBuilder('waistband');
        wb.addLathe({
          segments: S,
          profile: [[waistR + 0.8, 104, (waistR + 0.8) * 0.78], [waistR + 1.0, 109, (waistR + 1.0) * 0.78]],
          doubleSided: true, piece: 'waistband'
        });
        wb.translate(0, -explode * 20, 0);
        entries.push(makeEntry(wb, Object.assign({}, baseEntry, {
          name: 'waistband', component: 'trim', primaryHex: secondary
        })));
      }
    }

    // ---- Trousers (primary or coordinated bottom) ---------------------------
    var needTrousers = isTrouser || (options.showBottom && (isOpenFront || isShirt || isStreet || isSport)) ||
      (isAccessory && options.showBottom);
    var trouserColor = isTrouser ? primary : (isSport ? mix(primary, '#1e1c1a', 0.35) : secondary);
    if (needTrousers && showComp('bottom')) {
      var outseam = num(m.outseam, 102) * lengthFactor;
      var trouserHem = clamp(106 - outseam, 6, 96);
      var wideLeg = silLow.indexOf('wide') >= 0 || silLow.indexOf('palazzo') >= 0 || isTraditional;
      var skinnyLeg = silLow.indexOf('skinny') >= 0 || silLow.indexOf('legging') >= 0 || isSport;
      var tMb = new T.MeshBuilder('trousers');
      // Pelvis / hip wrap
      var pelvisR = garmentR(m.hip, easeCm * 0.7, skinnyLeg ? 0.96 : 1.02);
      tMb.addLathe({
        segments: 28, capBottom: false,
        profile: [
          [pelvisR * 0.94, 86, pelvisR * 0.76],
          [pelvisR, 93, pelvisR * 0.78],
          [pelvisR * 0.90, 101, pelvisR * 0.76],
          [garmentR(m.waist, easeCm * 0.6, 1.0), 108, garmentR(m.waist, easeCm * 0.6, 1.0) * 0.78]
        ],
        doubleSided: true, piece: 'trouser_pelvis'
      });
      for (var legSide = -1; legSide <= 1; legSide += 2) {
        var ptsL = [], radsL = [];
        var legSteps = 10;
        for (var lk = 0; lk <= legSteps; lk++) {
          var lt = lk / legSteps;
          var ly = lerp(90, trouserHem, lt);
          var lx = legSide * (9.2 + 0.5 * lt + (wideLeg ? 1.8 * lt : 0));
          ptsL.push([lx, ly, 0.5 + 1.2 * lt]);
          var rBody = bodyLegRadius(ly) + 1.6;
          var rStyle = skinnyLeg ? rBody + 0.8 : (wideLeg ? rBody + 2.5 + 5.5 * lt : rBody + 2.2 + 1.0 * lt);
          radsL.push(Math.max(rBody + 0.7, rStyle));
        }
        tMb.addTube(ptsL, radsL, 12, true, legSide > 0 ? 'trouser_leg_r' : 'trouser_leg_l');
        if (isSport || has(spec.decorative_details || [], ['side stripe', 'stripe'])) {
          // Contrast side stripe panel
          tMb.addGridPatch(2, 10, function (u, v, sd) { return function (uu, vv) {
            var y2 = lerp(90, trouserHem, vv);
            return [sd * (9.2 + 0.5 * vv + (radsL[Math.round(vv * legSteps)] || 8) - 0.3), y2, 0.8 + 1.2 * vv + (uu - 0.5) * 2.2];
          }; }(legSide), true, 'side_stripe');
        }
        // Cargo pockets
        if (has((spec.garment_type || '') + ' ' + (spec.decorative_details || []).join(' '), ['cargo', 'utility', 'pocket']) && !isSport) {
          var px = legSide * (9.2 + 9.5);
          tMb.addBox(px, lerp(86, trouserHem, 0.36), 1.0, 3.0, 14, 9, 'cargo_pocket', hexOf(rgbOf(trouserColor)));
        }
      }
      tMb.translate(0, -explode * 20, 0);
      entries.push(makeEntry(tMb, Object.assign({}, baseEntry, {
        name: 'trousers', component: 'bottom', primaryHex: trouserColor,
        pattern: isTrouser || isStreet ? pattern : 'solid'
      })));
      // Waistband for trousers
      if (showComp('trim')) {
        var twb = new T.MeshBuilder('trouser_waistband');
        var twR = garmentR(m.waist, easeCm * 0.6, 1.0);
        twb.addLathe({
          segments: 28, doubleSided: true, piece: 'trouser_waistband',
          profile: [[twR + 0.4, 104, (twR + 0.4) * 0.78], [twR + 0.6, 110, (twR + 0.6) * 0.78]]
        });
        twb.translate(0, -explode * 20, 0);
        entries.push(makeEntry(twb, Object.assign({}, baseEntry, {
          name: 'trouser_waistband', component: 'trim', primaryHex: isTrouser ? secondary : mix(trouserColor, '#1e1c1a', 0.2)
        })));
      }
    }

    // ---- Coordinated skirt for certain tops ---------------------------------
    if (!needTrousers && options.showBottom && showComp('bottom') && (isShirt || isDress === false) && (cat === 'blouses' || cat === 'shirts') && silLow.indexOf('skirt') >= 0) {
      // handled by skirt branch if category is skirts
    }

    // ---- Open-front jacket/coat details: lapels, buttons, pockets, belt -----
    if (isOpenFront) {
      if (showComp('collar')) {
        var lap = new T.MeshBuilder('lapels');
        for (var s2 = -1; s2 <= 1; s2 += 2) {
          lap.addGridPatch(3, 8, function (sd) { return function (u, v) {
            var y = lerp(116, 141, v);
            var inner = sd * lerp(4.0, 2.0, v);
            var outer = sd * lerp(10.5 + u * 4.5, 7.5 + u * 5.0, v);
            var z = lerp(bustR * 0.82 + 1.2, 9.0, v) + 1.2 * Math.sin(v * Math.PI);
            return [lerp(inner, outer, u), y, z - u * 1.8];
          }; }(s2), true, 'lapel');
        }
        lap.translate(0, explode * 18, explode * 6);
        entries.push(makeEntry(lap, Object.assign({}, baseEntry, {
          name: 'lapels', component: 'collar', primaryHex: secondary, weave: fp.weave
        })));
      }
      if (showComp('trim')) {
        var collar = new T.MeshBuilder('collar_band');
        collar.addLathe({
          segments: S, thetaStart: openGap, thetaEnd: Math.PI * 2 - openGap,
          doubleSided: true, piece: 'collar_band',
          profile: [[7.9, 140, 7.2], [8.4, 145, 7.6]]
        });
        collar.translate(0, explode * 18, explode * 6);
        entries.push(makeEntry(collar, Object.assign({}, baseEntry, {
          name: 'collar_band', component: 'collar', primaryHex: secondary
        })));
      }
      var btnDetail = new T.MeshBuilder('buttons');
      var doubleBreasted = has((options.decorative_details || []).join(' '), ['double-breasted', 'double breasted']);
      for (var row = 0; row < 3; row++) {
        var by = 124 - row * 11;
        var cols = doubleBreasted ? [-1, 1] : [1];
        for (var bi = 0; bi < cols.length; bi++) {
          var bx = cols[bi] * (doubleBreasted ? 5.0 : 2.4);
          btnDetail.addEllipsoid(bx, by, bustR * 0.82 + 1.2, 1.05, 1.05, 0.45, 8, 6, 'button', hexOf(rgbOf(accent)));
        }
      }
      btnDetail.translate(0, explode * 10, explode * 3);
      entries.push(makeEntry(btnDetail, Object.assign({}, baseEntry, {
        name: 'buttons', component: 'trim', primaryHex: accent, sheen: 0.45, roughness: 0.35
      })));
      if (showComp('pockets') && !has((options.decorative_details || []).join(' '), ['no pockets'])) {
        var flaps = new T.MeshBuilder('pocket_flaps');
        for (var ps = -1; ps <= 1; ps += 2) {
          flaps.addGridPatch(3, 2, function (sd) { return function (u, v) {
            var x = sd * lerp(8, 16, u);
            var y = lerp(94, 99, v);
            var z2 = Math.sqrt(Math.max(4, (hipR * 0.8) * (hipR * 0.8) - x * x)) + 0.8;
            return [x, y, z2];
          }; }(ps), true, 'pocket_flap');
        }
        flaps.translate(psSide(explode), 0, explode * 9);
        entries.push(makeEntry(flaps, Object.assign({}, baseEntry, {
          name: 'pocket_flaps', component: 'pockets', primaryHex: secondary
        })));
      }
      if (has((options.decorative_details || []).join(' '), ['belt', 'sash'])) {
        var belt = new T.MeshBuilder('belt');
        belt.addLathe({
          segments: S, thetaStart: openGap, thetaEnd: Math.PI * 2 - openGap,
          doubleSided: true, piece: 'belt',
          profile: [[waistR + 1.8, 103, (waistR + 1.8) * 0.8], [waistR + 2.0, 109, (waistR + 2.0) * 0.8]]
        });
        belt.addBox(0, 106, (waistR + 2) * 0.8 + 0.8, 5, 4.5, 1.2, 'buckle', hexOf(rgbOf(accent)));
        belt.translate(0, -explode * 4, explode * 5);
        entries.push(makeEntry(belt, Object.assign({}, baseEntry, {
          name: 'belt', component: 'trim', primaryHex: accent, sheen: 0.3
        })));
      }
    }

    // ---- Shirt / blouse collar ----------------------------------------------
    if (isShirt && showComp('collar')) {
      var cMb = new T.MeshBuilder('shirt_collar');
      cMb.addLathe({
        segments: S, doubleSided: true, piece: 'collar_stand',
        profile: [[7.6, 141, 6.9], [7.9, 146, 7.2]]
      });
      for (var cs = -1; cs <= 1; cs += 2) {
        cMb.addGridPatch(3, 3, function (sd) { return function (u, v) {
          return [sd * (2 + u * (6 + v * 2)), 145 - v * 6 + u * 1.5, 7.2 + u * 2 - v * 3];
        }; }(cs), true, 'collar_leaf');
      }
      cMb.translate(0, explode * 18, explode * 6);
      entries.push(makeEntry(cMb, Object.assign({}, baseEntry, {
        name: 'shirt_collar', component: 'collar', primaryHex: mix(primary, '#ffffff', 0.15)
      })));
      if (showComp('pockets')) {
        var chP = new T.MeshBuilder('chest_pocket');
        chP.addGridPatch(3, 3, function (u, v) {
          return [lerp(6, 13, u), lerp(118, 126, v), bustR * 0.79 + 0.8];
        }, true, 'chest_pocket');
        chP.translate(explode * 8, explode * 10, explode * 9);
        entries.push(makeEntry(chP, Object.assign({}, baseEntry, { name: 'chest_pocket', component: 'pockets' })));
      }
    }

    // ---- Traditional geometric trim bands ----------------------------------
    if (isTraditional && showComp('trim')) {
      var trim = new T.MeshBuilder('traditional_trim');
      var hemTrimR = lerp(waistR, hipR * 1.02, 1) + flare;
      trim.addLathe({
        segments: S + 4, foldAmp: 0.045, foldCount: 12,
        doubleSided: true, piece: 'hem_trim',
        profile: [[hemTrimR + 0.8, hemY + 1.5, (hemTrimR + 0.8) * 0.79], [hemTrimR + 0.9, hemY + 7.5, (hemTrimR + 0.9) * 0.79]]
      });
      trim.addLathe({
        segments: S, doubleSided: true, piece: 'neck_trim',
        profile: [[8.2, 139.5, 7.6], [9.4, 141.2, 8.4]]
      });
      trim.translate(0, -explode * 4, explode * 8);
      entries.push(makeEntry(trim, Object.assign({}, baseEntry, {
        name: 'traditional_trim', component: 'trim', primaryHex: accent,
        pattern: 'geometric', sheen: 0.3
      })));
    }

    // ---- Streetwear hoodie details ------------------------------------------
    if (isHoodie && showComp('collar')) {
      var hood = new T.MeshBuilder('hood');
      hood.addEllipsoid(0, 147, -8.5, 11.5, 11.5, 10.5, 18, 10, 'hood_dome', hexOf(rgbOf(secondary)));
      hood.addGridPatch(8, 5, function (u, v) {
        var ang = lerp(-1.3, 1.3, u);
        var r = lerp(9.5, 15.5, v);
        return [r * Math.sin(ang), 146 + 8 * v - 3 * Math.abs(Math.sin(ang)), -6 - r * Math.cos(ang)];
      }, true, 'hood_opening');
      hood.translate(0, explode * 18, -explode * 4);
      entries.push(makeEntry(hood, Object.assign({}, baseEntry, {
        name: 'hood', component: 'collar', primaryHex: secondary
      })));
      var cord = new T.MeshBuilder('drawstrings');
      for (var sd2 = -1; sd2 <= 1; sd2 += 2) {
        cord.addTube([[sd2 * 3.2, 141, 8.2], [sd2 * 3.6, 132, 9.4], [sd2 * 3.2, 123, 9.6]],
          0.48, 6, true, 'drawstring');
      }
      cord.translate(0, explode * 18, explode * 6);
      entries.push(makeEntry(cord, Object.assign({}, baseEntry, {
        name: 'drawstrings', component: 'trim', primaryHex: accent
      })));
    }
    if (isHoodie && showComp('pockets')) {
      var kang = new T.MeshBuilder('kangaroo_pocket');
      kang.addGridPatch(6, 4, function (u, v) {
        var x = lerp(-12, 12, u);
        var y = lerp(94, 106, v);
        return [x, y, hipR * 0.80 + 1.0 - Math.abs(x) * 0.05];
      }, true, 'kangaroo_pocket');
      kang.translate(0, explode * 10, explode * 9);
      entries.push(makeEntry(kang, Object.assign({}, baseEntry, {
        name: 'kangaroo_pocket', component: 'pockets', primaryHex: mix(primary, secondary, 0.25)
      })));
    }

    // ---- Sportswear raglan color-block + contrast piping --------------------
    if (isSport && showComp('trim')) {
      var piping = new T.MeshBuilder('sport_piping');
      for (var pipS = -1; pipS <= 1; pipS += 2) {
        piping.addGridPatch(2, 8, function (sd3) { return function (u, v) {
          var y = lerp(94, 138, v);
          var frac = clamp((y - 94) / 44, 0, 1);
          var r = lerp(hipR, shoulderR, frac) * 0.9;
          var ang = sd3 * 0.85 + (u - 0.5) * 0.09;
          return [r * Math.sin(ang), y, r * Math.cos(ang) + 0.8];
        }; }(pipS), true, 'side_panel');
      }
      piping.translate(0, explode * 10, 0);
      entries.push(makeEntry(piping, Object.assign({}, baseEntry, {
        name: 'sport_piping', component: 'trim', primaryHex: accent
      })));
    }

    // ---- Accessories: tote bag + draped scarf -------------------------------
    if (isAccessory) {
      var bag = new T.MeshBuilder('tote_bag');
      bag.addBox(29, 77, 2, 20, 28, 9, 'tote_body', hexOf(rgbOf(primary)));
      for (var hs = -1; hs <= 1; hs += 2) {
        bag.addTube([[29 + hs * 6.5, 91, -1], [29 + hs * 6.5, 102, -1], [29 + hs * 6.5, 91, 5]],
          0.85, 7, false, 'tote_handle');
      }
      bag.translate(explode * 12, -explode * 8, explode * 6);
      entries.push(makeEntry(bag, Object.assign({}, baseEntry, {
        name: 'tote_bag', component: 'pockets', primaryHex: primary, weave: 'leather'
      })));
      var scarf = new T.MeshBuilder('scarf');
      scarf.addLathe({
        segments: 26, doubleSided: true, foldAmp: 0.05, foldCount: 7, piece: 'scarf_wrap',
        profile: [[9.4, 138, 8.8], [10.2, 142, 9.2], [9.0, 146, 8.4]]
      });
      scarf.addGridPatch(4, 10, function (u, v) {
        return [lerp(5, 9, u), lerp(140, 106, v), 9.2 + 2 * Math.sin(v * Math.PI) + u * 1.5];
      }, true, 'scarf_tail');
      scarf.translate(0, explode * 18, explode * 6);
      entries.push(makeEntry(scarf, Object.assign({}, baseEntry, {
        name: 'scarf', component: 'trim', primaryHex: accent, pattern: pattern === 'solid' ? 'geometric' : pattern
      })));
    }

    return entries;
  }

  function psSide(e) { return e * 7; }

  function buildScene(spec, measurements, options) {
    options = options || {};
    var mannequinEntries = buildMannequin(Object.assign({}, options, { measurements: measurements }));
    var garmentEntries = buildGarment(spec, measurements, options);
    return mannequinEntries.concat(garmentEntries);
  }

  // ---------------------------------------------------------------------------
  // State & UI
  // ---------------------------------------------------------------------------
  var st = {
    root: null, mounted: false, renderer: null, canvas: null,
    spec: {
      category: 'dresses', garment_type: 'A-line dress', silhouette: 'A-line',
      neckline: 'round jewel', sleeve_design: 'long sleeve', length: 'midi',
      fabric_id: '', fabric_name: 'Silk Satin', color_palette: ['#b86b5e', '#3b2f2a', '#d8b67a'],
      pattern_direction: 'solid', decorative_details: [], occasion: '', measurements: {}
    },
    measurements: Object.assign({}, DEFAULT_MEASUREMENTS),
    options: {
      mannequinMode: 'dressform', explode: 0, wireframe: false, lighting: 'studio',
      showBottom: true, length_factor: 1, sleeve_length_factor: 1, ease_profile: 'standard',
      easeCm: 8, pattern: 'solid',
      vis: { bodice: true, sleeves: true, bottom: true, collar: true, pockets: true, trim: true }
    },
    camera: { azimuth: 0.6, elevation: 0.08, target: [0, 92, 0], distance: 420, zoom: 1, halfHeight: 105 },
    fabrics: [], playing: false, raf: 0, meshes: [], sceneSig: '', dirty: true,
    sceneInfo: null, activeDesign: null, lastPattern: null
  };

  var STYLE = [
    '#studio3d-mount .s3d-root{display:flex;flex-direction:column;gap:10px;height:100%;min-height:0;color:var(--ink,#1e1c1a)}',
    '#studio3d-mount .s3d-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}',
    '#studio3d-mount .s3d-stage{position:relative;flex:1;min-height:400px;background:var(--canvas-bg,#e9e5dc);border:1px solid var(--border,#d9d3c7);border-radius:10px;overflow:hidden;display:flex;align-items:center;justify-content:center}',
    '#studio3d-mount .s3d-canvas{width:100%;height:100%;display:block;cursor:grab;touch-action:none}',
    '#studio3d-mount .s3d-canvas:active{cursor:grabbing}',
    '#studio3d-mount .s3d-overlay{position:absolute;left:10px;bottom:10px;display:flex;flex-direction:column;gap:4px;pointer-events:none}',
    '#studio3d-mount .s3d-hint{font-size:11px;color:var(--muted,#6d675f);background:rgba(255,255,255,.82);padding:3px 8px;border-radius:6px}',
    '#studio3d-mount .s3d-honesty{font-size:11.5px;line-height:1.4;background:#fbf3e6;border:1px solid #e3c999;color:#6b4c16;border-radius:8px;padding:7px 10px}',
    '#studio3d-mount .s3d-chips{display:flex;flex-wrap:wrap;gap:6px}',
    '#studio3d-mount .s3d-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}',
    '#studio3d-mount .s3d-checks{display:flex;flex-wrap:wrap;gap:8px 14px;font-size:12px;align-items:center}',
    '#studio3d-mount .s3d-checks label{display:inline-flex;align-items:center;gap:5px;cursor:pointer}',
    '#studio3d-mount .s3d-color{display:inline-flex;align-items:center;gap:6px;font-size:12px}',
    '#studio3d-mount input[type=color]{width:30px;height:24px;border:1px solid var(--border,#d9d3c7);border-radius:5px;padding:1px;background:#fff;cursor:pointer}',
    '#studio3d-mount .s3d-stat{font-size:11px;color:var(--muted,#6d675f)}'
  ].join('');

  function styleTag() {
    if (document.getElementById('s3d-scoped-style')) return;
    var s = document.createElement('style');
    s.id = 's3d-scoped-style';
    s.textContent = STYLE;
    document.head.appendChild(s);
  }

  function h(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html !== undefined) e.innerHTML = html;
    return e;
  }
  function q(sel) { return st.root ? st.root.querySelector(sel) : null; }
  function qa(sel) { return st.root ? Array.prototype.slice.call(st.root.querySelectorAll(sel)) : []; }

  function mount() {
    if (st.mounted && st.root && st.root.querySelector('.s3d-root')) return;
    var mountEl = document.getElementById('studio3d-mount');
    if (!mountEl) return;
    st.root = mountEl;
    styleTag();
    mountEl.innerHTML = '';
    var wrap = h('div', 's3d-root');
    wrap.appendChild(h('div', 's3d-head',
      '<div class="ff-row" style="gap:8px"><h3 class="ff-h3" style="margin:0">3D Garment Studio</h3>' +
      '<span class="ff-badge info">CPU z-buffer · cm units</span></div>' +
      '<div class="ff-row" style="gap:6px"><button type="button" class="ff-btn ghost sm" data-s3d-cam="front">Front</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-cam="threequarter">3/4</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-cam="side">Side</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-cam="back">Back</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-cam="top">Top-ish</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-cam="reset">Reset</button>' +
      '<button type="button" class="ff-btn sm" data-s3d-turntable="1">▶ Turntable</button></div>'));

    var stage = h('div', 's3d-stage');
    st.canvas = document.createElement('canvas');
    st.canvas.className = 's3d-canvas';
    st.canvas.setAttribute('aria-label', 'Parametric 3D garment preview');
    stage.appendChild(st.canvas);
    var ov = h('div', 's3d-overlay');
    ov.appendChild(h('div', 's3d-hint', 'Drag to orbit · Wheel to zoom · 1 scene unit = 1 cm'));
    ov.appendChild(h('div', 's3d-stat s3d-stats', ''));
    stage.appendChild(ov);
    wrap.appendChild(stage);
    wrap.appendChild(h('div', 's3d-honesty', esc(HONESTY_TEXT)));
    wrap.appendChild(h('div', 's3d-chips s3d-link', ''));

    // Controls
    var controls = h('div', 'ff-card s3d-grid');
    controls.appendChild(field('Lighting', '<select class="ff-select" data-s3d="lighting">' +
      '<option value="studio">Studio</option><option value="warm">Warm atelier</option><option value="dramatic">Dramatic</option></select>'));
    controls.appendChild(field('Mannequin', '<select class="ff-select" data-s3d="mannequinMode">' +
      '<option value="dressform">Dress form (atelier)</option><option value="full">Full mannequin</option>' +
      '<option value="ghost">Ghost mannequin</option><option value="hidden">Hidden</option></select>'));
    controls.appendChild(field('Fabric', '<select class="ff-select" data-s3d="fabric"><option value="">Loading fabrics…</option></select>'));
    controls.appendChild(field('Pattern', '<select class="ff-select" data-s3d="pattern">' +
      '<option value="solid">Solid</option><option value="stripe">Stripe</option><option value="plaid">Plaid</option>' +
      '<option value="dot">Dot</option><option value="geometric">Geometric</option></select>'));
    controls.appendChild(field('Colors',
      '<div class="ff-row" style="gap:8px">' +
      '<label class="s3d-color">Main<input type="color" data-s3d="color0" value="#b86b5e"></label>' +
      '<label class="s3d-color">2nd<input type="color" data-s3d="color1" value="#3b2f2a"></label>' +
      '<label class="s3d-color">Accent<input type="color" data-s3d="color2" value="#d8b67a"></label></div>'));
    var explodeField = field('Component explode', '<div class="ff-slider-row">' +
      '<input type="range" min="0" max="100" step="1" value="0" data-s3d="explode">' +
      '<span class="ff-small s3d-explode-val">0%</span></div>');
    controls.appendChild(explodeField);
    wrap.appendChild(controls);

    var optsCard = h('div', 'ff-card');
    optsCard.appendChild(h('div', 's3d-checks',
      '<label><input type="checkbox" data-s3d-vis="bodice" checked> Top / Bodice</label>' +
      '<label><input type="checkbox" data-s3d-vis="sleeves" checked> Sleeves</label>' +
      '<label><input type="checkbox" data-s3d-vis="bottom" checked> Bottom / Skirt / Trousers</label>' +
      '<label><input type="checkbox" data-s3d-vis="collar" checked> Collar / Lapels</label>' +
      '<label><input type="checkbox" data-s3d-vis="pockets" checked> Pockets / Details</label>' +
      '<label><input type="checkbox" data-s3d-vis="trim" checked> Trim / Accents</label>' +
      '<label><input type="checkbox" data-s3d="showBottom" checked> Show coordinated bottom</label>' +
      '<label><input type="checkbox" data-s3d="wireframe"> Wireframe</label>'));
    wrap.appendChild(optsCard);

    wrap.appendChild(h('div', 'ff-toolbar',
      '<button type="button" class="ff-btn primary sm" data-s3d-act="apply">Apply 3D Look to Active Design</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-act="png">Save 3D Snapshot PNG</button>' +
      '<button type="button" class="ff-btn ghost sm" data-s3d-act="obj">Export 3D Mesh OBJ</button>' +
      '<span class="ff-spacer"></span><span class="ff-small ff-muted s3d-source">No active design</span>'));
    mountEl.appendChild(wrap);
    st.mounted = true;
    st.renderer = new T.SoftwareRenderer(st.canvas);
    bindUI();
  }

  function field(label, controlHtml) {
    return '<label class="ff-field"><span class="ff-label">' + esc(label) + '</span>' + controlHtml + '</label>';
  }

  function bindUI() {
    qa('[data-s3d-cam]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var preset = btn.getAttribute('data-s3d-cam');
        if (preset === 'front') setCamera({ azimuth: 0, elevation: 0.02, zoom: 1 });
        else if (preset === 'threequarter') setCamera({ azimuth: 0.62, elevation: 0.09, zoom: 1 });
        else if (preset === 'side') setCamera({ azimuth: Math.PI / 2, elevation: 0.02, zoom: 1 });
        else if (preset === 'back') setCamera({ azimuth: Math.PI, elevation: 0.02, zoom: 1 });
        else if (preset === 'top') setCamera({ azimuth: 0.5, elevation: 0.85, zoom: 0.95 });
        else setCamera({ azimuth: 0.6, elevation: 0.08, zoom: 1, target: [0, 92, 0] });
        renderNow();
      });
    });
    var tb = q('[data-s3d-turntable]');
    if (tb) tb.addEventListener('click', function () {
      st.playing = !st.playing;
      tb.textContent = st.playing ? '❚❚ Pause' : '▶ Turntable';
      tb.classList.toggle('primary', st.playing);
      if (st.playing) startLoop();
    });
    qa('[data-s3d]').forEach(function (el) {
      var key = el.getAttribute('data-s3d');
      var evt = el.tagName === 'SELECT' || el.type === 'checkbox' || el.type === 'color' ? 'input' : 'input';
      el.addEventListener(evt, function () {
        if (key === 'lighting') st.options.lighting = el.value;
        else if (key === 'mannequinMode') { st.options.mannequinMode = el.value; invalidateScene(); }
        else if (key === 'fabric') {
          var f = st.fabrics.find(function (x) { return String(x.id) === el.value; });
          st.options.fabricObj = f || null;
          st.spec.fabric_id = el.value;
          st.spec.fabric_name = f ? f.name : '';
          invalidateScene();
        } else if (key === 'pattern') { st.options.pattern = el.value; st.spec.pattern_direction = el.value; invalidateScene(); }
        else if (key === 'color0' || key === 'color1' || key === 'color2') {
          var arr = st.spec.color_palette.slice();
          while (arr.length < 3) arr.push('#3b2f2a');
          arr[Number(key.slice(-1))] = el.value;
          st.spec.color_palette = arr;
          invalidateScene();
        } else if (key === 'explode') {
          st.options.explode = Number(el.value) / 100;
          var lab = q('.s3d-explode-val');
          if (lab) lab.textContent = el.value + '%';
          invalidateScene();
        } else if (key === 'showBottom') { st.options.showBottom = el.checked; invalidateScene(); }
        else if (key === 'wireframe') { st.options.wireframe = el.checked; }
        renderNow();
      });
    });
    qa('[data-s3d-vis]').forEach(function (el) {
      el.addEventListener('change', function () {
        st.options.vis[el.getAttribute('data-s3d-vis')] = el.checked;
        invalidateScene();
        renderNow();
      });
    });
    qa('[data-s3d-act]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var act = btn.getAttribute('data-s3d-act');
        if (act === 'apply') applyLookToDesign();
        else if (act === 'png') exportPNG();
        else if (act === 'obj') exportOBJ();
      });
    });
    bindOrbit(st.canvas);
  }

  function bindOrbit(canvas) {
    var drag = null;
    canvas.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 && e.button !== 1) return;
      drag = { id: e.pointerId, x: e.clientX, y: e.clientY, pan: e.button === 1 || e.shiftKey };
      canvas.setPointerCapture(e.pointerId);
      if (st.playing) toggleTurntable(false);
    });
    canvas.addEventListener('pointermove', function (e) {
      if (!drag || drag.id !== e.pointerId) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      drag.x = e.clientX; drag.y = e.clientY;
      if (drag.pan) {
        var scale = st.camera.halfHeight * 2 / Math.max(200, canvas.clientHeight || 520);
        st.camera.target[0] -= dx * scale;
        st.camera.target[1] += dy * scale;
      } else {
        st.camera.azimuth -= dx * 0.009;
        st.camera.elevation = clamp(st.camera.elevation + dy * 0.007, -0.4, 1.3);
      }
      renderNow();
    });
    function end(e) {
      if (!drag || drag.id !== e.pointerId) return;
      drag = null;
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) {}
    }
    canvas.addEventListener('pointerup', end);
    canvas.addEventListener('pointercancel', end);
    canvas.addEventListener('wheel', function (e) {
      e.preventDefault();
      st.camera.zoom = clamp(st.camera.zoom * (e.deltaY > 0 ? 0.92 : 1.08), 0.55, 2.6);
      renderNow();
    }, { passive: false });
  }

  function toggleTurntable(on) {
    st.playing = on;
    var tb = q('[data-s3d-turntable]');
    if (tb) {
      tb.textContent = on ? '❚❚ Pause' : '▶ Turntable';
      tb.classList.toggle('primary', on);
    }
    if (on) startLoop();
  }
  function startLoop() {
    if (st.raf) return;
    function tick() {
      if (!st.playing || (typeof document !== 'undefined' && document.hidden)) { st.raf = 0; return; }
      st.camera.azimuth += 0.012;
      renderNow();
      st.raf = root.requestAnimationFrame ? root.requestAnimationFrame(tick) : 0;
    }
    st.raf = root.requestAnimationFrame ? root.requestAnimationFrame(tick) : 0;
  }

  function setCamera(partial) {
    Object.assign(st.camera, partial);
    if (partial.target) st.camera.target = partial.target.slice();
  }

  function invalidateScene() { st.sceneSig = ''; }

  function sceneSignature() {
    return JSON.stringify({
      spec: [st.spec.category, st.spec.garment_type, st.spec.silhouette, st.spec.neckline,
        st.spec.sleeve_design, st.spec.color_palette, st.spec.decorative_details, st.spec.fabric_name],
      m: st.measurements,
      opt: [st.options.mannequinMode, st.options.explode, st.options.showBottom,
        st.options.length_factor, st.options.sleeve_length_factor, st.options.ease_profile,
        st.options.easeCm, st.options.pattern, st.options.fabricObj && st.options.fabricObj.id, st.options.vis]
    });
  }

  function syncControls() {
    if (!st.root) return;
    var set = function (sel, val) { var e = q(sel); if (e && e.value !== undefined) e.value = val; };
    set('[data-s3d="lighting"]', st.options.lighting);
    set('[data-s3d="mannequinMode"]', st.options.mannequinMode);
    set('[data-s3d="pattern"]', st.options.pattern || 'solid');
    var pal = st.spec.color_palette || ['#b86b5e', '#3b2f2a', '#d8b67a'];
    for (var i = 0; i < 3; i++) {
      var e = q('[data-s3d="color' + i + '"]');
      if (e) e.value = safeColor(pal[i], '#888888');
    }
    var cb = q('[data-s3d="showBottom"]'); if (cb) cb.checked = !!st.options.showBottom;
    var wf = q('[data-s3d="wireframe"]'); if (wf) wf.checked = !!st.options.wireframe;
    var ex = q('[data-s3d="explode"]');
    if (ex) {
      ex.value = String(Math.round(st.options.explode * 100));
      var lab = q('.s3d-explode-val'); if (lab) lab.textContent = ex.value + '%';
    }
    Object.keys(st.options.vis).forEach(function (k) {
      var el = q('[data-s3d-vis="' + k + '"]'); if (el) el.checked = st.options.vis[k] !== false;
    });
    var src = q('.s3d-source');
    if (src) src.textContent = st.activeDesign ? ('Active: ' + (st.activeDesign.name || 'Design #' + st.activeDesign.id)) : 'No active design';
  }

  function updateLinkChips() {
    var el = q('.s3d-link');
    if (!el) return;
    var sleeve = Math.round(num(st.measurements.sleeve_length, 58) * st.options.sleeve_length_factor);
    var skirt = Math.round(num(st.measurements.skirt_length, 65) * st.options.length_factor);
    var ease = st.options.easeCm;
    var chips = [
      'Sleeve ' + sleeve + ' cm',
      'Skirt hem ' + skirt + ' cm',
      'Bust ease +' + ease + ' cm',
      'Waist ' + Math.round(num(st.measurements.waist, 74)) + ' cm',
      'Silhouette: ' + (st.spec.silhouette || 'A-line'),
      'Neckline: ' + (st.spec.neckline || 'round jewel')
    ];
    el.innerHTML = chips.map(function (c) { return '<span class="ff-chip">' + esc(c) + '</span>'; }).join('');
  }

  function renderNow() {
    if (!st.mounted) mount();
    if (!st.renderer || !st.canvas) return null;
    var cw = st.canvas.clientWidth || 460;
    var ch = st.canvas.clientHeight || 520;
    if (cw < 10 || ch < 10) { cw = 460; ch = 520; }
    var bw = clamp(Math.round(cw), 360, 560);
    var bh = clamp(Math.round(bw * ch / cw), 400, 660);
    st.renderer.resize(bw, bh);
    var sig = sceneSignature();
    if (sig !== st.sceneSig) {
      st.meshes = buildScene(st.spec, st.measurements, st.options);
      st.sceneSig = sig;
      var tris = 0;
      st.meshes.forEach(function (e) { tris += e.mesh.tris.length; });
      st.sceneInfo = { tris: tris, meshes: st.meshes.length };
    }
    var stats = st.renderer.render(st.meshes, st.camera, T.lightingPresets[st.options.lighting] || T.lightingPresets.studio, {
      wireframe: st.options.wireframe,
      ghostWireframe: st.options.mannequinMode === 'ghost',
      shadow: true
    });
    var sEl = q('.s3d-stats');
    if (sEl) sEl.textContent = (st.sceneInfo ? st.sceneInfo.tris.toLocaleString() + ' tris · ' : '') +
      bw + '×' + bh + ' · ' + stats.ms.toFixed(1) + ' ms';
    updateLinkChips();
    return stats;
  }

  // ---- Event-driven live link ----------------------------------------------
  function updateFromPattern(patternResult) {
    if (!patternResult) return;
    st.lastPattern = patternResult;
    var pm = patternResult.measurements || {};
    st.measurements = Object.assign({}, st.measurements, pm);
    if (patternResult.block && BLOCK_CATEGORY[patternResult.block]) {
      // Only switch category if current category came from a default or matches the block family.
      var cat = BLOCK_CATEGORY[patternResult.block];
      if (st.spec.category === 'dresses' && cat !== 'dresses' && !st.activeDesign) st.spec.category = cat;
      else if (st.activeDesign && CATEGORY_BLOCK[st.activeDesign.category] === patternResult.block) st.spec.category = cat;
      else if (st._fromPatternBlock) st.spec.category = cat;
      st._fromPatternBlock = true;
    }
    if (patternResult.silhouette) st.spec.silhouette = patternResult.silhouette;
    if (patternResult.neckline) st.spec.neckline = patternResult.neckline;
    if (patternResult.sleeve_length_factor !== undefined) {
      st.options.sleeve_length_factor = clamp(num(patternResult.sleeve_length_factor, 1), 0, 1.2);
    }
    if (patternResult.length_factor !== undefined) {
      st.options.length_factor = clamp(num(patternResult.length_factor, 1), 0.5, 1.4);
    }
    if (patternResult.ease_profile) {
      st.options.ease_profile = patternResult.ease_profile;
      st.options.easeCm = easeFromProfile(patternResult.ease_profile);
    } else if (patternResult.ease_applied_cm) {
      var vals = Object.keys(patternResult.ease_applied_cm).map(function (k) { return num(patternResult.ease_applied_cm[k], 0); });
      if (vals.length) st.options.easeCm = clamp(vals.reduce(function (a, b) { return a + b; }, 0) / vals.length, 2, 24);
    }
    invalidateScene();
    syncControls();
    if (st.mounted) renderNow();
  }

  function updateFromDesign(design) {
    if (!design) { st.activeDesign = null; syncControls(); return; }
    st.activeDesign = design;
    st._fromPatternBlock = false;
    var cat = String(design.category || st.spec.category).toLowerCase();
    st.spec.category = cat;
    if (design.garment_type) st.spec.garment_type = design.garment_type;
    if (design.silhouette) st.spec.silhouette = design.silhouette;
    if (design.neckline) st.spec.neckline = design.neckline;
    if (design.sleeve_design) st.spec.sleeve_design = design.sleeve_design;
    if (design.length) st.spec.length = design.length;
    if (design.color_palette && design.color_palette.length) st.spec.color_palette = design.color_palette.slice(0, 3);
    if (design.fabric_id !== undefined) st.spec.fabric_id = design.fabric_id;
    if (design.fabric_name !== undefined) st.spec.fabric_name = design.fabric_name;
    if (design.pattern_direction) { st.spec.pattern_direction = design.pattern_direction; st.options.pattern = design.pattern_direction; }
    if (design.decorative_details) st.spec.decorative_details = design.decorative_details.slice();
    if (design.occasion) st.spec.occasion = design.occasion;
    if (design.measurements) st.measurements = Object.assign({}, DEFAULT_MEASUREMENTS, design.measurements);
    var sl = String(design.sleeve_design || '').toLowerCase();
    st.options.sleeve_length_factor = sl.indexOf('sleeveless') >= 0 || sl.indexOf('strap') >= 0 ? 0 :
      (sl.indexOf('short') >= 0 ? 0.35 : (sl.indexOf('three-quarter') >= 0 || sl.indexOf('3/4') >= 0 ? 0.7 : 1));
    if (design.fabric_id) {
      var f = st.fabrics.find(function (x) { return String(x.id) === String(design.fabric_id); });
      if (f) st.options.fabricObj = f;
    }
    st.options.fabricObj = fabricProfile(st.options.fabricObj, st.spec.fabric_name)._fabric || st.options.fabricObj;
    invalidateScene();
    syncControls();
    if (st.mounted) renderNow();
  }

  function loadFabrics() {
    if (!FF.api || !FF.api.get) return Promise.resolve([]);
    return FF.api.get('/fabrics').then(function (r) {
      st.fabrics = (r && r.fabrics) || [];
      var sel = q('[data-s3d="fabric"]');
      if (sel) {
        sel.innerHTML = '<option value="">— Select fabric —</option>' + st.fabrics.map(function (f) {
          return '<option value="' + esc(f.id) + '">' + esc(f.name) + '</option>';
        }).join('');
        if (st.spec.fabric_id) sel.value = st.spec.fabric_id;
        if (sel.value && st.fabrics) {
          var f = st.fabrics.find(function (x) { return String(x.id) === sel.value; });
          if (f) { st.options.fabricObj = f; invalidateScene(); renderNow(); }
        }
      }
      return st.fabrics;
    }).catch(function (e) {
      console.warn('[Studio3D] fabrics load failed', e);
      var sel = q('[data-s3d="fabric"]');
      if (sel) sel.innerHTML = '<option value="">— Fabric library unavailable —</option>';
      return [];
    });
  }

  function applyLookToDesign() {
    var design = st.activeDesign || (FF.state && FF.state.activeDesign && FF.state.activeDesign());
    if (!design || !design.id) { toast('Select an active design before applying the 3D look.', 'info'); return; }
    var body = {
      color_palette: st.spec.color_palette.slice(0, 3),
      fabric_id: st.spec.fabric_id || null,
      fabric_name: st.spec.fabric_name || null,
      pattern_direction: st.options.pattern || st.spec.pattern_direction || 'solid'
    };
    if (!FF.api || !FF.api.put) return;
    FF.api.put('/designs/' + design.id, body).then(function (updated) {
      st.activeDesign = updated;
      if (FF.state && FF.state.selectDesign) FF.state.selectDesign(updated);
      if (FF.state && FF.state.emit) FF.state.emit('design:saved', updated);
      toast('3D look applied to ' + (updated.name || 'active design'), 'success');
    }).catch(function (e) { toast('Could not apply 3D look: ' + (e.message || e), 'error'); });
  }

  function exportPNG() {
    renderNow();
    try {
      var url = st.canvas.toDataURL('image/png');
      var name = 'fashionforge-3d-' + (st.activeDesign && st.activeDesign.id ? st.activeDesign.id : 'preview') + '.png';
      if (FF.ui && FF.ui.downloadDataUrl) FF.ui.downloadDataUrl(name, url);
      else {
        var a = document.createElement('a'); a.href = url; a.download = name; a.click();
      }
      toast('3D snapshot PNG saved', 'success');
    } catch (e) { toast('PNG export failed: ' + (e.message || e), 'error'); }
  }

  function exportOBJ() {
    try {
      var obj = T.exportOBJ(st.meshes);
      var name = 'fashionforge-garment-' + (st.activeDesign && st.activeDesign.id ? st.activeDesign.id : 'mesh') + '.obj';
      if (FF.ui && FF.ui.downloadText) FF.ui.downloadText(name, obj, 'text/plain');
      else {
        var blob = new Blob([obj], { type: 'text/plain' });
        var url = URL.createObjectURL(blob);
        var a = document.createElement('a'); a.href = url; a.download = name; a.click();
        setTimeout(function () { URL.revokeObjectURL(url); }, 5000);
      }
      toast('3D mesh OBJ exported', 'success');
    } catch (e) { toast('OBJ export failed: ' + (e.message || e), 'error'); }
  }

  function init() {
    mount();
    syncControls();
    loadFabrics();
    var bus = FF.state;
    if (bus && bus.on) {
      bus.on('design:selected', function (d) { updateFromDesign(d); });
      bus.on('pattern:updated', function (p) { updateFromPattern(p); });
      bus.on('view:changed', function (v) {
        if (v === 'pattern3d') {
          setTimeout(function () { renderNow(); }, 30);
          if (root.requestAnimationFrame) root.requestAnimationFrame(function () { renderNow(); });
        }
      });
    }
    var initial = bus && bus.activeDesign ? bus.activeDesign() : null;
    if (initial) updateFromDesign(initial);
    setTimeout(function () { renderNow(); }, 40);
  }

  FF.Studio3D = {
    init: init,
    mount: mount,
    renderNow: renderNow,
    updateFromPattern: updateFromPattern,
    updateFromDesign: updateFromDesign,
    exportOBJText: function () { return T.exportOBJ(st.meshes); },
    getScene: function () { return st.meshes; },
    getState: function () { return st; },
    // Helpers for deterministic Node/browser testing of the parametric mesh engine.
    _buildScene: buildScene,
    _buildMannequin: buildMannequin,
    _buildGarment: buildGarment,
    _defaults: DEFAULT_MEASUREMENTS,
    _honestyText: HONESTY_TEXT
  };
  // Expose entry-list builders under distinct names; keep FFThree.buildMannequinMesh primitive intact.
  T.buildMannequinEntries = buildMannequin;
  T.buildGarmentMesh = buildGarment;
  T.buildSceneMeshes = buildScene;
})();
