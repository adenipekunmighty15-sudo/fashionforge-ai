/* FASHIONFORGE AI — three-lite.js
 * Pure-JavaScript CPU 3D math + software z-buffer renderer. No WebGL, no CDN, no network.
 *
 * SCENE UNIT CONVENTION (shared with studio3d.js):
 *   1 scene unit = 1 centimeter. Floor is y = 0; ankle ~ 8, knee ~ 50, hip ~ 92,
 *   waist ~ 106, bust ~ 122, shoulder ~ 138, neck ~ 142..150, head top ~ 170.
 *   +Z is FRONT (azimuth 0 looks from +Z toward origin), +X is viewer-right.
 *   Camera.target defaults to [0, 92, 0]. `halfHeight` (default 105 cm) is the
 *   vertical half-extent at the target plane, i.e. 210 cm visible height at zoom 1,
 *   framing a 170 cm figure with ~10% margin head-to-toe.
 *   `distance` (default 420 cm) controls gentle perspective; `zoom` scales halfHeight.
 *
 * Mesh layout:
 *   mesh.verts = [{ pos:[x,y,z], normal:[nx,ny,nz], uv:[u,v], hard?:bool }]
 *   mesh.tris  = [{ idx:[a,b,c], piece:string, materialTag?:string,
 *                   color?:[r,g,b]|null, doubleSided?:bool, flat?:bool }]
 *   UVs are expressed in "tile repeats" (about 1 repeat per 24 cm of surface),
 *   so 64x64 precomputed albedo tiles give consistent fabric scale on every primitive.
 */
(function () {
  'use strict';

  var root = typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this);

  // ---------------------------------------------------------------------------
  // Vector helpers
  // ---------------------------------------------------------------------------
  var V = {
    add: function (a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; },
    sub: function (a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; },
    scale: function (a, s) { return [a[0] * s, a[1] * s, a[2] * s]; },
    dot: function (a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; },
    cross: function (a, b) {
      return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    },
    len: function (a) { return Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); },
    dist: function (a, b) { return V.len(V.sub(a, b)); },
    normalize: function (a) {
      var l = V.len(a);
      return l > 1e-9 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 1];
    },
    lerp: function (a, b, t) {
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
    },
    clone: function (a) { return [a[0], a[1], a[2]]; }
  };

  // Column-major 4x4 matrices (m[col*4 + row]) with translation in m[12..14].
  var Mat = {
    identity: function () {
      return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
    },
    multiply: function (a, b) {
      var o = new Array(16);
      for (var c = 0; c < 4; c++) {
        for (var r = 0; r < 4; r++) {
          o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] +
            a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
        }
      }
      return o;
    },
    rotationY: function (a) {
      var c = Math.cos(a), s = Math.sin(a);
      return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
    },
    rotationX: function (a) {
      var c = Math.cos(a), s = Math.sin(a);
      return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1];
    },
    rotationZ: function (a) {
      var c = Math.cos(a), s = Math.sin(a);
      return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
    },
    translation: function (x, y, z) {
      return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
    },
    scale: function (sx, sy, sz) {
      return [sx, 0, 0, 0, 0, sy, 0, 0, 0, 0, sz, 0, 0, 0, 0, 1];
    },
    euler: function (yaw, pitch, roll) {
      return Mat.multiply(Mat.rotationY(yaw || 0),
        Mat.multiply(Mat.rotationX(pitch || 0), Mat.rotationZ(roll || 0)));
    },
    transformPoint: function (m, p) {
      return [
        m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12],
        m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
        m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14]
      ];
    },
    transformDir: function (m, p) {
      return [
        m[0] * p[0] + m[4] * p[1] + m[8] * p[2],
        m[1] * p[0] + m[5] * p[1] + m[9] * p[2],
        m[2] * p[0] + m[6] * p[1] + m[10] * p[2]
      ];
    }
  };

  // ---------------------------------------------------------------------------
  // Color / texture tiles
  // ---------------------------------------------------------------------------
  function hexToRgb(hex) {
    if (Array.isArray(hex)) {
      return [clamp255(hex[0]), clamp255(hex[1]), clamp255(hex[2])];
    }
    var s = String(hex || '#c8b8a4').replace('#', '').trim();
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    if (!/^[0-9a-fA-F]{6}$/.test(s)) return [200, 184, 164];
    var n = parseInt(s, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  function rgbToHex(c) {
    function h(v) { var s = Math.round(clamp255(v)).toString(16); return s.length < 2 ? '0' + s : s; }
    return '#' + h(c[0]) + h(c[1]) + h(c[2]);
  }

  function clamp255(v) { return v < 0 ? 0 : (v > 255 ? 255 : v); }

  function hash2(x, y) {
    var n = (x * 374761393 + y * 668265263) | 0;
    n = (n ^ (n >> 13)) * 1274126177;
    return ((n ^ (n >> 16)) >>> 0) / 4294967295;
  }

  var tileCache = new Map();

  // Weave kinds: plain, twill, knit, rib, satin, linen, denim, wool, canvas, leather
  // Pattern kinds: solid, stripe, plaid, dot, geometric
  function getTextureTile(entry) {
    entry = entry || {};
    var weave = String(entry.weave || 'plain').toLowerCase();
    var pattern = String(entry.pattern || 'solid').toLowerCase();
    var direction = String(entry.pattern_direction || 'vertical').toLowerCase();
    var primary = hexToRgb(entry.primaryHex || entry.color || '#c9b48f');
    var secondary = hexToRgb(entry.secondaryHex || '#3b2f2a');
    var accent = hexToRgb(entry.accentHex || '#8c1d2f');
    var key = weave + '|' + pattern + '|' + direction + '|' +
      rgbToHex(primary) + '|' + rgbToHex(secondary) + '|' + rgbToHex(accent);
    var cached = tileCache.get(key);
    if (cached) return cached;
    var tile = new Uint8Array(64 * 64 * 3);
    var horiz = direction.indexOf('horizontal') >= 0 || direction.indexOf('cross') >= 0;
    for (var y = 0; y < 64; y++) {
      for (var x = 0; x < 64; x++) {
        var mod = 1;
        switch (weave) {
          case 'twill':
          case 'denim':
            mod = 1 + ((((x + y * 2) & 3) < 2) ? 0.055 : -0.045) + (weave === 'denim' ? (hash2(x >> 1, y >> 1) - 0.5) * 0.05 : 0);
            break;
          case 'knit':
            mod = 1 + 0.055 * Math.sin((x * 0.7 + Math.abs((y & 15) - 8) * 0.9));
            break;
          case 'rib':
            mod = 1 + (((x % 6) < 3) ? 0.075 : -0.055);
            break;
          case 'satin':
          case 'silk':
            mod = 1 + 0.02 * Math.sin(y * 0.6) + 0.012 * ((x & 1) ? 1 : -1);
            break;
          case 'linen':
            mod = 1 + (hash2(x >> 1, y) - 0.5) * 0.09 + (((x + y) & 1) ? 0.025 : -0.025);
            break;
          case 'wool':
          case 'tweed':
            mod = 1 + (hash2(x >> 1, y >> 1) - 0.5) * 0.085;
            break;
          case 'canvas':
            mod = 1 + (((x & 3) === 0 || (y & 3) === 0) ? 0.04 : -0.015);
            break;
          case 'leather':
            mod = 1 + (hash2(x >> 2, y >> 2) - 0.5) * 0.06;
            break;
          default:
            mod = 1 + (((x + y) & 1) ? 0.022 : -0.022);
        }
        var mask = 0, mask2 = 0;
        var a = horiz ? y : x, b = horiz ? x : y;
        if (pattern === 'stripe') {
          if ((a % 32) < 10) mask = 0.88;
          else if ((a % 32) > 26) mask2 = 0.6;
        } else if (pattern === 'plaid') {
          if ((x % 32) < 9 || (y % 32) < 9) mask = 0.72;
          if (((x % 32) < 9) && ((y % 32) < 9)) mask = 0.95;
          if ((x % 32) > 20 && (x % 32) < 24) mask2 = 0.65;
          if ((y % 32) > 20 && (y % 32) < 24) mask2 = Math.max(mask2, 0.65);
        } else if (pattern === 'dot') {
          var dx = (x & 15) - 8, dy = (y & 15) - 8;
          if (dx * dx + dy * dy < 12) mask = 0.9;
        } else if (pattern === 'geometric') {
          var gx = (x >> 4), gy = (y >> 4);
          var lx = x & 15, ly = y & 15;
          if (((gx + gy) & 1) === 0) {
            if (Math.abs(lx - 8) + Math.abs(ly - 8) < 8) mask = 0.85;
          } else if (Math.abs(lx - ly) < 2 || Math.abs(lx + ly - 16) < 2) mask2 = 0.7;
        }
        var idx = (y << 6 | x) * 3;
        var r = primary[0] * (1 - mask) + secondary[0] * mask;
        var g = primary[1] * (1 - mask) + secondary[1] * mask;
        var bl = primary[2] * (1 - mask) + secondary[2] * mask;
        if (mask2 > 0) {
          r = r * (1 - mask2) + accent[0] * mask2;
          g = g * (1 - mask2) + accent[1] * mask2;
          bl = bl * (1 - mask2) + accent[2] * mask2;
        }
        tile[idx] = clamp255(r * mod);
        tile[idx + 1] = clamp255(g * mod);
        tile[idx + 2] = clamp255(bl * mod);
      }
    }
    if (tileCache.size > 160) tileCache.clear();
    tileCache.set(key, tile);
    return tile;
  }

  // ---------------------------------------------------------------------------
  // MeshBuilder
  // ---------------------------------------------------------------------------
  function MeshBuilder(name) {
    this.name = name || 'mesh';
    this.verts = [];
    this.tris = [];
    this._groups = {};
  }

  MeshBuilder.prototype.vertex = function (pos, uv, hard) {
    this.verts.push({
      pos: [pos[0], pos[1], pos[2]],
      normal: [0, 0, 1],
      uv: uv ? [uv[0], uv[1]] : [0, 0],
      hard: !!hard
    });
    return this.verts.length - 1;
  };

  MeshBuilder.prototype.tri = function (a, b, c, opts) {
    opts = opts || {};
    this.tris.push({
      idx: [a, b, c],
      piece: opts.piece || this.name,
      materialTag: opts.materialTag || '',
      color: opts.color ? (Array.isArray(opts.color) ? opts.color.slice() : hexToRgb(opts.color)) : null,
      doubleSided: !!opts.doubleSided,
      flat: !!opts.flat
    });
    return this.tris.length - 1;
  };

  MeshBuilder.prototype.quad = function (a, b, c, d, opts) {
    this.tri(a, b, c, opts);
    this.tri(a, c, d, opts);
  };

  /**
   * Surface of revolution around Y with elliptical radii, folds, and partial wrap.
   * opts:
   *   profile: array of [rx, y, rz] (or [rx, y, rz, thetaStart, thetaEnd]) ordered bottom -> top
   *   segments: angular subdivisions (default 36)
   *   thetaStart, thetaEnd: radians, 0 = +Z (front center), PI/2 = +X.
   *      For an OPEN jacket front facing +Z, use thetaStart = +0.18, thetaEnd = 2*PI - 0.18.
   *   foldAmp, foldCount, foldPhase: harmonic pleats r*(1 + foldAmp*sin(foldCount*theta + phase))
   *   radiusFn(theta, rowIndex, profilePoint): multiplicative radius modulation
   *   transformFn(pos, theta, t): optional final position deformation [x,y,z]
   *   piece, color, materialTag, doubleSided, capBottom, capTop, uvScale
   */
  MeshBuilder.prototype.addLathe = function (opts) {
    if (!opts || !opts.profile || opts.profile.length < 2) return this;
    var profile = opts.profile;
    var segments = Math.max(6, opts.segments || 36);
    var full = opts.full !== false;
    var tStart = opts.thetaStart !== undefined ? opts.thetaStart : (profile[0][3] !== undefined ? profile[0][3] : 0);
    var tEnd = opts.thetaEnd !== undefined ? opts.thetaEnd : (profile[0][4] !== undefined ? profile[0][4] : Math.PI * 2);
    if (Math.abs(tEnd - tStart - Math.PI * 2) < 1e-4) full = true;
    else if (tEnd - tStart < Math.PI * 2 - 1e-4) full = false;
    var foldAmp = opts.foldAmp || 0;
    var foldCount = opts.foldCount || 0;
    var foldPhase = opts.foldPhase || 0;
    var radiusFn = opts.radiusFn || null;
    var transformFn = opts.transformFn || null;
    var uvScale = opts.uvScale || 24; // cm per texture repeat
    var cols = segments + 1;
    var base = this.verts.length;
    var rAvg = 0;
    for (var p = 0; p < profile.length; p++) rAvg += (profile[p][0] + profile[p][2]) * 0.5;
    rAvg /= profile.length;
    for (var j = 0; j < profile.length; j++) {
      var pt = profile[j];
      var rx = pt[0], y = pt[1], rz = pt.length > 2 ? pt[2] : pt[0];
      var rowFold = pt.length > 5 ? (pt[5] || 0) : foldAmp;
      for (var i = 0; i < cols; i++) {
        var t = i / segments;
        var theta = tStart + (tEnd - tStart) * t;
        var mod = 1 + (rowFold && foldCount ? rowFold * Math.sin(foldCount * theta + foldPhase + y * 0.012) : 0);
        if (radiusFn) mod *= radiusFn(theta, j, pt);
        var x = rx * mod * Math.sin(theta);
        var z = rz * mod * Math.cos(theta);
        var pos = [x, y, z];
        if (transformFn) pos = transformFn(pos, theta, t, j) || pos;
        var u = (theta - tStart) * rAvg / uvScale;
        var v = y / uvScale;
        this.vertex(pos, [u, v]);
      }
    }
    for (var j2 = 0; j2 < profile.length - 1; j2++) {
      for (var i2 = 0; i2 < segments; i2++) {
        var a = base + j2 * cols + i2;
        var b = a + 1;
        var c = a + cols + 1;
        var d = a + cols;
        // theta=0 is +Z and increases toward +X; this winding points normals outward.
        this.quad(a, b, c, d, opts);
      }
    }
    if (opts.capBottom) {
      var p0 = profile[0];
      var c0 = this.vertex([0, p0[1], 0], [0, 0]);
      for (var ci = 0; ci < segments; ci++) {
        this.tri(c0, base + ci + 1, base + ci, opts);
      }
    }
    if (opts.capTop) {
      var pN = profile[profile.length - 1];
      var cN = this.vertex([0, pN[1], 0], [0, 0]);
      var rowBase = base + (profile.length - 1) * cols;
      for (var ci2 = 0; ci2 < segments; ci2++) {
        this.tri(cN, rowBase + ci2, rowBase + ci2 + 1, opts);
      }
    }
    return this;
  };

  /** Ellipsoid centered at (cx,cy,cz) with radii (rx,ry,rz). */
  MeshBuilder.prototype.addEllipsoid = function (cx, cy, cz, rx, ry, rz, segU, segV, piece, color, opts) {
    opts = opts || {};
    segU = Math.max(6, segU || 20);
    segV = Math.max(4, segV || 12);
    var base = this.verts.length;
    var uvScale = opts.uvScale || 24;
    for (var v = 0; v <= segV; v++) {
      var phi = -Math.PI / 2 + Math.PI * (v / segV);
      var cp = Math.cos(phi), sp = Math.sin(phi);
      for (var u = 0; u <= segU; u++) {
        var theta = Math.PI * 2 * (u / segU);
        var x = cx + rx * cp * Math.sin(theta);
        var y = cy + ry * sp;
        var z = cz + rz * cp * Math.cos(theta);
        this.vertex([x, y, z], [theta * (rx + rz) * 0.5 / uvScale, y / uvScale]);
      }
    }
    var cols = segU + 1;
    var triOpts = { piece: piece || this.name, color: color || null, doubleSided: !!opts.doubleSided, materialTag: opts.materialTag || '' };
    for (var vv = 0; vv < segV; vv++) {
      for (var uu = 0; uu < segU; uu++) {
        var a = base + vv * cols + uu;
        var b = a + 1;
        var c = a + cols + 1;
        var d = a + cols;
        if (vv !== 0) this.tri(a, b, c, triOpts);
        if (vv !== segV - 1) this.tri(a, c, d, triOpts);
      }
    }
    return this;
  };

  /**
   * Tube along a 3D polyline using parallel-transport frames (no twist artifacts).
   * radiiOrFn: number | array of per-point radii | function(index, t) -> radius
   */
  MeshBuilder.prototype.addTube = function (points, radiiOrFn, segments, capEnds, piece, opts) {
    opts = opts || {};
    if (!points || points.length < 2) return this;
    segments = Math.max(5, segments || 12);
    var n = points.length;
    var tangents = [];
    for (var i = 0; i < n; i++) {
      var pPrev = points[Math.max(0, i - 1)];
      var pNext = points[Math.min(n - 1, i + 1)];
      tangents.push(V.normalize(V.sub(pNext, pPrev)));
    }
    // Initial frame normal perpendicular to first tangent.
    var ref = Math.abs(tangents[0][1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
    var normal = V.normalize(V.cross(ref, tangents[0]));
    if (V.len(normal) < 0.5) normal = [1, 0, 0];
    var arc = 0;
    var base = this.verts.length;
    var uvScale = opts.uvScale || 24;
    var frames = [];
    for (var i2 = 0; i2 < n; i2++) {
      var ti = tangents[i2];
      if (i2 > 0) {
        var prevT = tangents[i2 - 1];
        var axis = V.cross(prevT, ti);
        var sinA = V.len(axis);
        var cosA = Math.max(-1, Math.min(1, V.dot(prevT, ti)));
        if (sinA > 1e-6) {
          var k = V.scale(axis, 1 / sinA);
          var angle = Math.atan2(sinA, cosA);
          // Rodrigues rotation of normal around k by angle
          var c = Math.cos(angle), s = Math.sin(angle);
          normal = V.add(V.add(V.scale(normal, c), V.scale(V.cross(k, normal), s)),
            V.scale(k, V.dot(k, normal) * (1 - c)));
        }
        normal = V.normalize(V.sub(normal, V.scale(ti, V.dot(normal, ti))));
        if (V.len(normal) < 0.5) normal = V.normalize(V.cross(Math.abs(ti[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0], ti));
      }
      var binormal = V.normalize(V.cross(ti, normal));
      frames.push([normal.slice(), binormal.slice()]);
      if (i2 > 0) arc += V.dist(points[i2 - 1], points[i2]);
      var r = typeof radiiOrFn === 'function' ? radiiOrFn(i2, n > 1 ? i2 / (n - 1) : 0) :
        (Array.isArray(radiiOrFn) ? radiiOrFn[Math.min(i2, radiiOrFn.length - 1)] : radiiOrFn);
      r = Math.max(0.05, r || 0.05);
      for (var s2 = 0; s2 <= segments; s2++) {
        var ang = Math.PI * 2 * (s2 / segments);
        var dir = V.add(V.scale(normal, Math.cos(ang)), V.scale(binormal, Math.sin(ang)));
        var pos = V.add(points[i2], V.scale(dir, r));
        this.vertex(pos, [ang * r / uvScale, arc / uvScale]);
      }
    }
    var cols = segments + 1;
    var triOpts = { piece: piece || this.name, color: opts.color || null, doubleSided: !!opts.doubleSided, materialTag: opts.materialTag || '' };
    for (var j = 0; j < n - 1; j++) {
      for (var s3 = 0; s3 < segments; s3++) {
        var a = base + j * cols + s3;
        var b = a + 1;
        var c = a + cols + 1;
        var d = a + cols;
        this.quad(a, b, c, d, triOpts);
      }
    }
    if (capEnds) {
      var cStart = this.vertex(points[0], [0, 0]);
      for (var cs = 0; cs < segments; cs++) this.tri(cStart, base + cs + 1, base + cs, triOpts);
      var cEnd = this.vertex(points[n - 1], [0, 0]);
      var endBase = base + (n - 1) * cols;
      for (var ce = 0; ce < segments; ce++) this.tri(cEnd, endBase + ce, endBase + ce + 1, triOpts);
    }
    return this;
  };

  /** Parametric surface patch: fn(u, v) -> [x,y,z], u,v in [0,1]. */
  MeshBuilder.prototype.addGridPatch = function (nu, nv, fn, doubleSided, piece, opts) {
    opts = opts || {};
    nu = Math.max(1, nu || 4);
    nv = Math.max(1, nv || 4);
    var base = this.verts.length;
    var uvScale = opts.uvScale || 24;
    var sizeU = opts.sizeU || 24, sizeV = opts.sizeV || 24;
    for (var j = 0; j <= nv; j++) {
      var v = j / nv;
      for (var i = 0; i <= nu; i++) {
        var u = i / nu;
        var p = fn(u, v);
        this.vertex(p, [u * sizeU / uvScale, v * sizeV / uvScale]);
      }
    }
    var cols = nu + 1;
    var triOpts = { piece: piece || this.name, color: opts.color || null, doubleSided: doubleSided !== false, materialTag: opts.materialTag || '' };
    for (var j2 = 0; j2 < nv; j2++) {
      for (var i2 = 0; i2 < nu; i2++) {
        var a = base + j2 * cols + i2;
        this.quad(a, a + 1, a + cols + 1, a + cols, triOpts);
      }
    }
    return this;
  };

  /** Axis-aligned box with crisp flat normals (duplicated vertices per face). */
  MeshBuilder.prototype.addBox = function (cx, cy, cz, sx, sy, sz, piece, color, opts) {
    opts = opts || {};
    var hx = sx * 0.5, hy = sy * 0.5, hz = sz * 0.5;
    var faces = [
      [[-hx, -hy, hz], [hx, -hy, hz], [hx, hy, hz], [-hx, hy, hz], [0, 0, 1]],
      [[hx, -hy, -hz], [-hx, -hy, -hz], [-hx, hy, -hz], [hx, hy, -hz], [0, 0, -1]],
      [[hx, -hy, hz], [hx, -hy, -hz], [hx, hy, -hz], [hx, hy, hz], [1, 0, 0]],
      [[-hx, -hy, -hz], [-hx, -hy, hz], [-hx, hy, hz], [-hx, hy, -hz], [-1, 0, 0]],
      [[-hx, hy, hz], [hx, hy, hz], [hx, hy, -hz], [-hx, hy, -hz], [0, 1, 0]],
      [[-hx, -hy, -hz], [hx, -hy, -hz], [hx, -hy, hz], [-hx, -hy, hz], [0, -1, 0]]
    ];
    var triOpts = { piece: piece || this.name, color: color || null, flat: true, doubleSided: !!opts.doubleSided, materialTag: opts.materialTag || '' };
    for (var f = 0; f < faces.length; f++) {
      var fc = faces[f], b = this.verts.length;
      for (var k = 0; k < 4; k++) {
        var p = fc[k];
        this.vertex([cx + p[0], cy + p[1], cz + p[2]], [k === 1 || k === 2 ? sx / 24 : 0, k >= 2 ? sy / 24 : 0], true);
        this.verts[this.verts.length - 1].normal = fc[4].slice();
      }
      this.quad(b, b + 1, b + 2, b + 3, triOpts);
    }
    return this;
  };

  /** Accumulate area-weighted face normals; weld identical positions for smooth seams. */
  MeshBuilder.prototype.computeNormals = function (weld) {
    var verts = this.verts, tris = this.tris, i;
    for (i = 0; i < verts.length; i++) { verts[i].normal[0] = 0; verts[i].normal[1] = 0; verts[i].normal[2] = 0; }
    for (i = 0; i < tris.length; i++) {
      var t = tris[i], ia = t.idx[0], ib = t.idx[1], ic = t.idx[2];
      var pa = verts[ia].pos, pb = verts[ib].pos, pc = verts[ic].pos;
      var ab = [pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]];
      var ac = [pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]];
      var n = V.cross(ab, ac);
      verts[ia].normal[0] += n[0]; verts[ia].normal[1] += n[1]; verts[ia].normal[2] += n[2];
      verts[ib].normal[0] += n[0]; verts[ib].normal[1] += n[1]; verts[ib].normal[2] += n[2];
      verts[ic].normal[0] += n[0]; verts[ic].normal[1] += n[1]; verts[ic].normal[2] += n[2];
    }
    if (weld !== false) {
      var buckets = new Map();
      for (i = 0; i < verts.length; i++) {
        if (verts[i].hard) continue;
        var p = verts[i].pos;
        var key = Math.round(p[0] * 100) + ',' + Math.round(p[1] * 100) + ',' + Math.round(p[2] * 100);
        var b = buckets.get(key);
        if (!b) { b = [0, 0, 0]; buckets.set(key, b); }
        b[0] += verts[i].normal[0]; b[1] += verts[i].normal[1]; b[2] += verts[i].normal[2];
      }
      for (i = 0; i < verts.length; i++) {
        if (verts[i].hard) continue;
        var p2 = verts[i].pos;
        var key2 = Math.round(p2[0] * 100) + ',' + Math.round(p2[1] * 100) + ',' + Math.round(p2[2] * 100);
        var b2 = buckets.get(key2);
        var l = Math.sqrt(b2[0] * b2[0] + b2[1] * b2[1] + b2[2] * b2[2]);
        verts[i].normal = l > 1e-9 ? [b2[0] / l, b2[1] / l, b2[2] / l] : [0, 0, 1];
      }
    } else {
      for (i = 0; i < verts.length; i++) {
        var nn = verts[i].normal;
        var ll = Math.sqrt(nn[0] * nn[0] + nn[1] * nn[1] + nn[2] * nn[2]);
        verts[i].normal = ll > 1e-9 ? [nn[0] / ll, nn[1] / ll, nn[2] / ll] : [0, 0, 1];
      }
    }
    return this;
  };

  MeshBuilder.prototype.translate = function (dx, dy, dz) {
    for (var i = 0; i < this.verts.length; i++) {
      var p = this.verts[i].pos;
      p[0] += dx; p[1] += dy; p[2] += dz;
    }
    return this;
  };

  // ---------------------------------------------------------------------------
  // Camera & lighting
  // ---------------------------------------------------------------------------
  function cameraBasis(camera, W, H) {
    camera = camera || {};
    W = W || 480; H = H || 560;
    var az = camera.azimuth || 0;
    var el = camera.elevation || 0;
    var target = camera.target || [0, 92, 0];
    var zoom = camera.zoom || 1;
    var halfH = (camera.halfHeight || 105) / Math.max(0.25, zoom);
    var distance = camera.distance || 420;
    var dir = [Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)];
    var eye = [target[0] + dir[0] * distance, target[1] + dir[1] * distance, target[2] + dir[2] * distance];
    var forward = V.scale(dir, -1);
    var right = V.normalize(V.cross(forward, [0, 1, 0]));
    if (V.len(right) < 0.5) right = [1, 0, 0];
    var up = V.normalize(V.cross(right, forward));
    return {
      eye: eye, target: target.slice(), forward: forward, right: right, up: up,
      halfH: halfH, distance: distance, focal: (H * 0.5) * distance / halfH,
      ortho: !!camera.ortho, W: W, H: H, cx: W * 0.5, cy: H * 0.5
    };
  }

  function projectPoint(cam, p) {
    var d = V.sub(p, cam.eye);
    var z = V.dot(d, cam.forward);
    var vx = V.dot(d, cam.right), vy = V.dot(d, cam.up);
    var s = cam.ortho ? (cam.H * 0.5) / cam.halfH : cam.focal / Math.max(1, z);
    return { sx: cam.cx + vx * s, sy: cam.cy - vy * s, z: z };
  }

  function normalizeLight(l) {
    var d = V.normalize(l.dir || [0.4, 0.8, 0.6]);
    return {
      dir: d,
      intensity: l.intensity === undefined ? 0.75 : l.intensity,
      color: l.color || [1, 1, 1]
    };
  }

  function normalizeLights(lights) {
    lights = lights || {};
    return {
      ambient: lights.ambient === undefined ? 0.40 : lights.ambient,
      ambientColor: lights.ambientColor || [1, 0.98, 0.95],
      key: normalizeLight(lights.key || { dir: [-0.42, 0.78, 0.62], intensity: 0.76, color: [1, 0.97, 0.92] }),
      fill: normalizeLight(lights.fill || { dir: [0.75, 0.25, -0.35], intensity: 0.28, color: [0.84, 0.89, 1] }),
      rim: lights.rim ? normalizeLight(lights.rim) : null,
      specBoost: lights.specBoost === undefined ? 0.85 : lights.specBoost
    };
  }

  var lightingPresets = {
    studio: {
      ambient: 0.42, ambientColor: [1, 0.98, 0.95],
      key: { dir: [-0.42, 0.78, 0.62], intensity: 0.76, color: [1, 0.97, 0.92] },
      fill: { dir: [0.75, 0.25, -0.35], intensity: 0.28, color: [0.86, 0.9, 1] },
      rim: { dir: [0.1, 0.5, -0.9], intensity: 0.16, color: [1, 0.96, 0.9] },
      specBoost: 0.85
    },
    warm: {
      ambient: 0.44, ambientColor: [1, 0.93, 0.84],
      key: { dir: [-0.6, 0.65, 0.5], intensity: 0.82, color: [1, 0.86, 0.68] },
      fill: { dir: [0.7, 0.2, -0.3], intensity: 0.24, color: [0.9, 0.82, 0.78] },
      specBoost: 0.95
    },
    dramatic: {
      ambient: 0.22, ambientColor: [0.88, 0.9, 1],
      key: { dir: [-0.75, 0.55, 0.4], intensity: 1.05, color: [1, 0.95, 0.88] },
      fill: { dir: [0.8, -0.1, -0.2], intensity: 0.12, color: [0.65, 0.74, 0.92] },
      rim: { dir: [0.2, 0.4, -0.9], intensity: 0.38, color: [0.86, 0.91, 1] },
      specBoost: 1.05
    }
  };

  // ---------------------------------------------------------------------------
  // Pure-JS software rasterizer (zero DOM dependencies)
  // ---------------------------------------------------------------------------
  function drawBackdrop(data, W, H, cam, opts) {
    var top = opts.bgTop || [242, 239, 233];
    var bot = opts.bgBottom || [219, 213, 203];
    for (var y = 0; y < H; y++) {
      var t = y / Math.max(1, H - 1);
      var r = top[0] + (bot[0] - top[0]) * t;
      var g = top[1] + (bot[1] - top[1]) * t;
      var b = top[2] + (bot[2] - top[2]) * t;
      var off = y * W * 4;
      for (var x = 0; x < W; x++) {
        var p = off + x * 4;
        data[p] = r; data[p + 1] = g; data[p + 2] = b; data[p + 3] = 255;
      }
    }
    if (opts.shadow === false) return;
    // Ground contact shadow ellipse projected from floor circle radius ~ 36 cm
    var c = projectPoint(cam, [0, 0, 0]);
    var px = projectPoint(cam, [36, 0, 0]);
    var nx = projectPoint(cam, [-36, 0, 0]);
    var pz = projectPoint(cam, [0, 0, 24]);
    var nz = projectPoint(cam, [0, 0, -24]);
    var rx = Math.max(12, Math.abs(px.sx - nx.sx) * 0.5);
    var ry = Math.max(5, Math.abs(pz.sy - nz.sy) * 0.5);
    var x0 = Math.max(0, Math.floor(c.sx - rx * 1.5));
    var x1 = Math.min(W - 1, Math.ceil(c.sx + rx * 1.5));
    var y0 = Math.max(0, Math.floor(c.sy - ry * 1.8));
    var y1 = Math.min(H - 1, Math.ceil(c.sy + ry * 1.8));
    for (var yy = y0; yy <= y1; yy++) {
      var dy = (yy - c.sy + ry * 0.25) / (ry * 1.35);
      for (var xx = x0; xx <= x1; xx++) {
        var dx = (xx - c.sx) / rx;
        var d2 = dx * dx + dy * dy;
        if (d2 >= 1) continue;
        var a = 0.22 * (1 - d2) * (1 - d2);
        var idx = (yy * W + xx) * 4;
        data[idx] *= (1 - a * 0.72);
        data[idx + 1] *= (1 - a * 0.74);
        data[idx + 2] *= (1 - a * 0.78);
      }
    }
  }

  function lightAt(nx, ny, nz, wx, wy, wz, L, specPow, sheen, out) {
    var amb = L.ambient, ar = L.ambientColor[0] * amb, ag = L.ambientColor[1] * amb, ab = L.ambientColor[2] * amb;
    var lights = [L.key, L.fill];
    if (L.rim) lights.push(L.rim);
    // approx view vector from world point to camera eye
    var vx = L.eye[0] - wx, vy = L.eye[1] - wy, vz = L.eye[2] - wz;
    var vl = Math.sqrt(vx * vx + vy * vy + vz * vz) || 1;
    vx /= vl; vy /= vl; vz /= vl;
    for (var li = 0; li < lights.length; li++) {
      var lt = lights[li];
      var d = lt.dir;
      var ndl = nx * d[0] + ny * d[1] + nz * d[2];
      if (ndl <= 0 && specPow <= 0) continue;
      var diff = ndl > 0 ? ndl : 0;
      var hx = d[0] + vx, hy = d[1] + vy, hz = d[2] + vz;
      var hl = Math.sqrt(hx * hx + hy * hy + hz * hz) || 1;
      var ndh = (nx * hx + ny * hy + nz * hz) / hl;
      var spec = ndh > 0 && diff > 0 ? Math.pow(ndh, specPow) * sheen * L.specBoost : 0;
      var e = lt.intensity;
      ar += e * lt.color[0] * (diff + spec);
      ag += e * lt.color[1] * (diff + spec);
      ab += e * lt.color[2] * (diff + spec);
    }
    out[0] = ar; out[1] = ag; out[2] = ab;
  }

  /**
   * Render mesh entries to a raw RGBA pixel buffer.
   * meshes: [{ mesh | builder, color/primaryHex, secondaryHex, accentHex, weave, pattern,
   *            pattern_direction, sheen, roughness, alpha, doubleSided, cullBack, matrix }]
   * Returns { data: Uint8ClampedArray, width, height, trisDrawn, trisCulled, ms }.
   */
  function renderToPixels(meshes, camera, lights, opts) {
    var t0 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
    opts = opts || {};
    var W = Math.max(32, opts.width || 480);
    var H = Math.max(32, opts.height || 560);
    var data = new Uint8ClampedArray(W * H * 4);
    var depth = new Float32Array(W * H);
    depth.fill(Infinity);
    var cam = cameraBasis(camera, W, H);
    var L = normalizeLights(lights || lightingPresets.studio);
    L.eye = cam.eye;
    drawBackdrop(data, W, H, cam, opts);
    var trisDrawn = 0, trisCulled = 0;
    var shade = [0, 0, 0], shadeFlip = [0, 0, 0];
    for (var mi = 0; mi < (meshes ? meshes.length : 0); mi++) {
      var entry = meshes[mi];
      if (!entry || entry.visible === false) continue;
      var mesh = entry.mesh || entry.builder;
      if (!mesh || !mesh.verts || !mesh.tris) continue;
      var verts = mesh.verts, tris = mesh.tris, nV = verts.length;
      var sx = new Float32Array(nV), sy = new Float32Array(nV), zz = new Float32Array(nV);
      var uvU = new Float32Array(nV), uvV = new Float32Array(nV);
      var l0r = new Float32Array(nV), l0g = new Float32Array(nV), l0b = new Float32Array(nV);
      var l1r = new Float32Array(nV), l1g = new Float32Array(nV), l1b = new Float32Array(nV);
      var mat = entry.matrix || null;
      var sheen = entry.sheen === undefined ? 0.12 : entry.sheen;
      var roughness = entry.roughness === undefined ? 0.65 : entry.roughness;
      var specPow = 6 + (1 - Math.max(0, Math.min(1, roughness))) * 64;
      var hasDouble = !!entry.doubleSided;
      for (var ti0 = 0; ti0 < tris.length; ti0++) if (tris[ti0].doubleSided) { hasDouble = true; break; }
      var alpha = entry.alpha === undefined ? 1 : Math.max(0, Math.min(1, entry.alpha));
      var meshTile = getTextureTile(entry);
      for (var vi = 0; vi < nV; vi++) {
        var v = verts[vi];
        var p = v.pos, wp = mat ? Mat.transformPoint(mat, p) : p;
        var d = [wp[0] - cam.eye[0], wp[1] - cam.eye[1], wp[2] - cam.eye[2]];
        var z = d[0] * cam.forward[0] + d[1] * cam.forward[1] + d[2] * cam.forward[2];
        var vx = d[0] * cam.right[0] + d[1] * cam.right[1] + d[2] * cam.right[2];
        var vy = d[0] * cam.up[0] + d[1] * cam.up[1] + d[2] * cam.up[2];
        var scale = cam.ortho ? (H * 0.5) / cam.halfH : cam.focal / Math.max(1, z);
        sx[vi] = cam.cx + vx * scale;
        sy[vi] = cam.cy - vy * scale;
        zz[vi] = z;
        uvU[vi] = v.uv ? v.uv[0] : 0;
        uvV[vi] = v.uv ? v.uv[1] : 0;
        var n = v.normal || [0, 1, 0];
        if (mat) n = Mat.transformDir(mat, n);
        lightAt(n[0], n[1], n[2], wp[0], wp[1], wp[2], L, specPow, sheen, shade);
        l0r[vi] = shade[0]; l0g[vi] = shade[1]; l0b[vi] = shade[2];
        if (hasDouble) {
          lightAt(-n[0], -n[1], -n[2], wp[0], wp[1], wp[2], L, specPow, sheen, shadeFlip);
          l1r[vi] = shadeFlip[0]; l1g[vi] = shadeFlip[1]; l1b[vi] = shadeFlip[2];
        }
      }
      for (var t = 0; t < tris.length; t++) {
        var tr = tris[t];
        var a = tr.idx[0], b = tr.idx[1], c = tr.idx[2];
        var z0 = zz[a], z1 = zz[b], z2 = zz[c];
        if (z0 <= 1 || z1 <= 1 || z2 <= 1) continue;
        var x0 = sx[a], y0 = sy[a], x1 = sx[b], y1 = sy[b], x2 = sx[c], y2 = sy[c];
        var area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0);
        if (area > -1e-4 && area < 1e-4) continue;
        var back = area > 0;
        var doubleSided = hasDouble || tr.doubleSided || entry.doubleSided;
        if (!doubleSided && entry.cullBack !== false && back) { trisCulled++; continue; }
        var minX = Math.max(0, Math.floor(Math.min(x0, x1, x2)));
        var maxX = Math.min(W - 1, Math.ceil(Math.max(x0, x1, x2)));
        var minY = Math.max(0, Math.floor(Math.min(y0, y1, y2)));
        var maxY = Math.min(H - 1, Math.ceil(Math.max(y0, y1, y2)));
        if (minX > maxX || minY > maxY) continue;
        var invArea = 1 / area;
        var iz0 = 1 / z0, iz1 = 1 / z1, iz2 = 1 / z2;
        var u0 = uvU[a] * iz0, u1 = uvU[b] * iz1, u2 = uvU[c] * iz2;
        var v0 = uvV[a] * iz0, v1 = uvV[b] * iz1, v2 = uvV[c] * iz2;
        var r0 = back ? l1r[a] : l0r[a], r1 = back ? l1r[b] : l0r[b], r2 = back ? l1r[c] : l0r[c];
        var g0 = back ? l1g[a] : l0g[a], g1 = back ? l1g[b] : l0g[b], g2 = back ? l1g[c] : l0g[c];
        var b0 = back ? l1b[a] : l0b[a], b1 = back ? l1b[b] : l0b[b], b2 = back ? l1b[c] : l0b[c];
        var tile = tr.color ? getTextureTile({
          weave: 'plain', pattern: 'solid',
          primaryHex: rgbToHex(tr.color), secondaryHex: rgbToHex(tr.color), accentHex: rgbToHex(tr.color)
        }) : meshTile;
        var drew = false;
        for (var py = minY; py <= maxY; py++) {
          var yp = py + 0.5;
          var rowOff = py * W;
          for (var px = minX; px <= maxX; px++) {
            var xp = px + 0.5;
            var w0 = ((x2 - xp) * (y0 - yp) - (y2 - yp) * (x0 - xp)) * invArea;
            if (w0 < -1e-5) continue;
            var w1 = ((x0 - xp) * (y1 - yp) - (y0 - yp) * (x1 - xp)) * invArea;
            if (w1 < -1e-5) continue;
            var w2 = 1 - w0 - w1;
            if (w2 < -1e-5) continue;
            var iz = w0 * iz0 + w1 * iz1 + w2 * iz2;
            var z = 1 / iz;
            var idx = rowOff + px;
            if (z >= depth[idx]) continue;
            var tu = ((w0 * u0 + w1 * u1 + w2 * u2) / iz * 64 | 0) & 63;
            var tv = ((w0 * v0 + w1 * v1 + w2 * v2) / iz * 64 | 0) & 63;
            var tidx = ((tv << 6) | tu) * 3;
            var lr = w0 * r0 + w1 * r1 + w2 * r2;
            var lg = w0 * g0 + w1 * g1 + w2 * g2;
            var lb = w0 * b0 + w1 * b1 + w2 * b2;
            var p4 = idx * 4;
            var rr = tile[tidx] * lr, gg = tile[tidx + 1] * lg, bb = tile[tidx + 2] * lb;
            if (alpha < 0.999) {
              var invA = 1 - alpha;
              data[p4] = data[p4] * invA + rr * alpha;
              data[p4 + 1] = data[p4 + 1] * invA + gg * alpha;
              data[p4 + 2] = data[p4 + 2] * invA + bb * alpha;
            } else {
              data[p4] = rr; data[p4 + 1] = gg; data[p4 + 2] = bb;
              data[p4 + 3] = 255;
              depth[idx] = z;
            }
            drew = true;
          }
        }
        if (drew) trisDrawn++;
      }
    }
    var t1 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
    return { data: data, width: W, height: H, trisDrawn: trisDrawn, trisCulled: trisCulled, ms: t1 - t0 };
  }

  // ---------------------------------------------------------------------------
  // SoftwareRenderer (DOM canvas wrapper around the pure rasterizer)
  // ---------------------------------------------------------------------------
  function SoftwareRenderer(canvas) {
    this.canvas = canvas || null;
    this.offscreen = null;
    this.ctx = canvas ? canvas.getContext('2d') : null;
    this.width = 480;
    this.height = 560;
    this.lastStats = null;
    if (typeof document !== 'undefined' && document.createElement) {
      this.offscreen = document.createElement('canvas');
      this.offscreen.width = this.width;
      this.offscreen.height = this.height;
      this.offCtx = this.offscreen.getContext('2d');
    }
  }

  SoftwareRenderer.prototype.resize = function (w, h) {
    this.width = Math.max(32, Math.round(w));
    this.height = Math.max(32, Math.round(h));
    if (this.offscreen) {
      this.offscreen.width = this.width;
      this.offscreen.height = this.height;
    }
  };

  SoftwareRenderer.prototype.render = function (meshes, camera, lights, options) {
    options = options || {};
    var res = renderToPixels(meshes, camera, lights, {
      width: this.width, height: this.height,
      bgTop: options.bgTop, bgBottom: options.bgBottom, shadow: options.shadow
    });
    this.lastStats = res;
    if (this.offscreen && this.offCtx) {
      var img = this.offCtx.createImageData(this.width, this.height);
      img.data.set(res.data);
      this.offCtx.putImageData(img, 0, 0);
    }
    if (this.canvas && this.ctx) {
      var cw = this.canvas.clientWidth || this.canvas.width || this.width;
      var ch = this.canvas.clientHeight || this.canvas.height || this.height;
      // Keep backing store crisp on HiDPI while never exceeding ~1.5x internal resolution
      var dpr = Math.min(1.5, (typeof window !== 'undefined' && window.devicePixelRatio) || 1);
      var bw = Math.max(32, Math.round(cw * dpr));
      var bh = Math.max(32, Math.round(ch * dpr));
      if (this.canvas.width !== bw || this.canvas.height !== bh) {
        this.canvas.width = bw; this.canvas.height = bh;
      }
      this.ctx.clearRect(0, 0, bw, bh);
      this.ctx.imageSmoothingEnabled = true;
      if (this.offscreen) this.ctx.drawImage(this.offscreen, 0, 0, bw, bh);
      else {
        var img2 = this.ctx.createImageData(this.width, this.height);
        img2.data.set(res.data);
        this.ctx.putImageData(img2, 0, 0);
      }
      if (options.wireframe || options.ghostWireframe) {
        this._drawWireframe(meshes, camera, options);
      }
    }
    return res;
  };

  SoftwareRenderer.prototype._drawWireframe = function (meshes, camera, options) {
    var cam = cameraBasis(camera, this.canvas.width, this.canvas.height);
    var ctx = this.ctx;
    var scaleX = this.canvas.width / this.width;
    var scaleY = this.canvas.height / this.height;
    ctx.save();
    ctx.lineWidth = Math.max(0.6, scaleX * 0.6);
    for (var mi = 0; mi < meshes.length; mi++) {
      var entry = meshes[mi];
      if (entry.visible === false) continue;
      var isGhost = !!entry.ghostWireframe || (options.ghostWireframe && entry.mannequin);
      if (!options.wireframe && !isGhost) continue;
      var mesh = entry.mesh || entry.builder;
      if (!mesh) continue;
      ctx.strokeStyle = isGhost ? 'rgba(90,80,70,0.22)' : 'rgba(30,26,24,0.22)';
      ctx.setLineDash(isGhost ? [3, 4] : []);
      ctx.beginPath();
      var tris = mesh.tris, verts = mesh.verts;
      var maxEdges = 14000;
      for (var t = 0; t < tris.length && maxEdges-- > 0; t++) {
        var idx = tris[t].idx;
        for (var e = 0; e < 3; e++) {
          var pA = verts[idx[e]].pos, pB = verts[idx[(e + 1) % 3]].pos;
          if (entry.matrix) { pA = Mat.transformPoint(entry.matrix, pA); pB = Mat.transformPoint(entry.matrix, pB); }
          var a = projectPoint(cam, pA), b = projectPoint(cam, pB);
          if (a.z <= 1 || b.z <= 1) continue;
          ctx.moveTo(a.sx * scaleX, a.sy * scaleY);
          ctx.lineTo(b.sx * scaleX, b.sy * scaleY);
        }
      }
      ctx.stroke();
    }
    ctx.restore();
  };

  // ---------------------------------------------------------------------------
  // Wavefront OBJ export (real 1-based geometry groups)
  // ---------------------------------------------------------------------------
  function safeGroupName(s) {
    return String(s || 'piece').replace(/[^A-Za-z0-9_.-]+/g, '_').slice(0, 60) || 'piece';
  }

  function fmt(n) {
    if (!isFinite(n)) return '0';
    return (Math.round(n * 1000) / 1000).toString();
  }

  function exportOBJ(meshes, options) {
    options = options || {};
    var lines = [
      '# FashionForge AI — Parametric 3D garment mesh',
      '# Units: centimeters; geometric drape, not physics simulation',
      '# Generated ' + new Date().toISOString()
    ];
    var vCount = 0, vnCount = 0, fCount = 0;
    for (var mi = 0; mi < (meshes || []).length; mi++) {
      var entry = meshes[mi];
      if (!entry || entry.visible === false || entry.excludeFromOBJ) continue;
      var mesh = entry.mesh || entry.builder;
      if (!mesh || !mesh.tris) continue;
      var groups = {};
      for (var t = 0; t < mesh.tris.length; t++) {
        var tr = mesh.tris[t];
        var key = (entry.name ? entry.name + '_' : '') + (tr.piece || 'piece');
        if (!groups[key]) groups[key] = [];
        groups[key].push(tr);
      }
      for (var key2 in groups) {
        if (!Object.prototype.hasOwnProperty.call(groups, key2)) continue;
        var list = groups[key2];
        var used = new Map();
        var localVerts = [], localNorms = [];
        for (var t2 = 0; t2 < list.length; t2++) {
          var idx = list[t2].idx;
          for (var k = 0; k < 3; k++) {
            var vi = idx[k];
            if (used.has(vi)) continue;
            var v = mesh.verts[vi];
            var pos = entry.matrix ? Mat.transformPoint(entry.matrix, v.pos) : v.pos;
            var nrm = entry.matrix ? Mat.transformDir(entry.matrix, v.normal || [0, 1, 0]) : (v.normal || [0, 1, 0]);
            var nl = Math.sqrt(nrm[0] * nrm[0] + nrm[1] * nrm[1] + nrm[2] * nrm[2]) || 1;
            localVerts.push(pos);
            localNorms.push([nrm[0] / nl, nrm[1] / nl, nrm[2] / nl]);
            used.set(vi, localVerts.length); // 1-based local index
          }
        }
        lines.push('o ' + safeGroupName(key2));
        for (var p = 0; p < localVerts.length; p++) {
          lines.push('v ' + fmt(localVerts[p][0]) + ' ' + fmt(localVerts[p][1]) + ' ' + fmt(localVerts[p][2]));
        }
        for (var q = 0; q < localNorms.length; q++) {
          lines.push('vn ' + fmt(localNorms[q][0]) + ' ' + fmt(localNorms[q][1]) + ' ' + fmt(localNorms[q][2]));
        }
        for (var t3 = 0; t3 < list.length; t3++) {
          var i0 = used.get(list[t3].idx[0]), i1 = used.get(list[t3].idx[1]), i2 = used.get(list[t3].idx[2]);
          lines.push('f ' + (vCount + i0) + '//' + (vnCount + i0) + ' ' +
            (vCount + i1) + '//' + (vnCount + i1) + ' ' +
            (vCount + i2) + '//' + (vnCount + i2));
          fCount++;
        }
        vCount += localVerts.length;
        vnCount += localNorms.length;
      }
    }
    lines.push('# vertices: ' + vCount + ', faces: ' + fCount);
    return lines.join('\n');
  }

  // Generic reusable mannequin mesh (studio3d.js extends this with dress-form mode).
  function buildMannequinMesh(opts) {
    opts = opts || {};
    var mb = new MeshBuilder('mannequin');
    var circle = function (c) { return Math.max(4, c / (Math.PI * 2) * 0.96); };
    var bustR = circle(opts.bust || 92), waistR = circle(opts.waist || 74), hipR = circle(opts.hip || 98);
    var shoulder = (opts.shoulder_width || 39) * 0.5;
    var profile = [
      [hipR * 0.94, 88, hipR * 0.73],
      [hipR, 93, hipR * 0.78],
      [hipR * 0.92, 99, hipR * 0.74],
      [waistR, 106, waistR * 0.78],
      [waistR * 1.02, 112, waistR * 0.8],
      [bustR * 0.95, 118, bustR * 0.76],
      [bustR, 123, bustR * 0.78],
      [bustR * 0.96, 130, bustR * 0.74],
      [(bustR + shoulder) * 0.52, 136, 8.6],
      [shoulder * 0.98, 139, 8.4],
      [6.4, 143, 5.8],
      [5.6, 150, 5.2]
    ];
    mb.addLathe({
      profile: profile, segments: 32, piece: 'mannequin_torso', capBottom: true, capTop: true,
      radiusFn: function (theta, rowIdx) {
        if (rowIdx >= 5 && rowIdx <= 7) return 1 + 0.09 * Math.pow(Math.max(0, Math.cos(theta)), 2);
        return 1;
      }
    });
    mb.addEllipsoid(0, 159, 0.5, 8.2, 10.8, 8.8, 20, 12, 'mannequin_head');
    var armR = shoulder * 0.94;
    mb.addTube([[armR, 136, 0], [armR + 3.5, 118, 0.5], [armR + 7.5, 96, 1.5], [armR + 10.5, 78, 2.5]],
      [5.2, 4.5, 3.7, 2.9], 10, true, 'mannequin_arm_l');
    mb.addTube([[-armR, 136, 0], [-armR - 3.5, 118, 0.5], [-armR - 7.5, 96, 1.5], [-armR - 10.5, 78, 2.5]],
      [5.2, 4.5, 3.7, 2.9], 10, true, 'mannequin_arm_r');
    mb.addEllipsoid(armR + 11, 73, 3, 2.8, 5.2, 2.2, 10, 8, 'mannequin_hand_l');
    mb.addEllipsoid(-armR - 11, 73, 3, 2.8, 5.2, 2.2, 10, 8, 'mannequin_hand_r');
    mb.addTube([[9.2, 94, 0], [9.6, 72, 0.5], [9.8, 50, 0.5], [9.5, 24, 0.6], [9.5, 8, 1]],
      [8.0, 7.0, 5.6, 4.4, 3.6], 12, true, 'mannequin_leg_l');
    mb.addTube([[-9.2, 94, 0], [-9.6, 72, 0.5], [-9.8, 50, 0.5], [-9.5, 24, 0.6], [-9.5, 8, 1]],
      [8.0, 7.0, 5.6, 4.4, 3.6], 12, true, 'mannequin_leg_r');
    mb.addEllipsoid(9.5, 4, 5.5, 4.2, 3.8, 10, 12, 8, 'mannequin_foot_l');
    mb.addEllipsoid(-9.5, 4, 5.5, 4.2, 3.8, 10, 12, 8, 'mannequin_foot_r');
    mb.computeNormals();
    return mb;
  }

  root.FFThree = {
    version: '1.0.0',
    V: V,
    Mat: Mat,
    cameraBasis: cameraBasis,
    projectPoint: projectPoint,
    hexToRgb: hexToRgb,
    rgbToHex: rgbToHex,
    getTextureTile: getTextureTile,
    lightingPresets: lightingPresets,
    MeshBuilder: MeshBuilder,
    renderToPixels: renderToPixels,
    SoftwareRenderer: SoftwareRenderer,
    exportOBJ: exportOBJ,
    buildMannequinMesh: buildMannequinMesh
  };
})();
