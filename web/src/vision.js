/* ============================================================
   No-training card vision, in plain JavaScript.
   find bright card-shaped blobs -> flatten (perspective warp) ->
   compare with the 40 pictures of YOUR deck taken in Teach.
   ============================================================ */
"use strict";

const WARP_W = 200, WARP_H = 300;
const PROC_W = 640;                       // detection runs at this width (warps use full resolution)
const FINDER = { minArea: 0.002, maxArea: 0.25, minFill: 0.8, ratioMin: 1.25, ratioMax: 1.75, threshold: null };

// ---------------------------------------------------------------- small image helpers
function grayU8(d, n) {
  const g = new Uint8Array(n);
  for (let i = 0, j = 0; i < n; i++, j += 4) g[i] = (d[j] * 77 + d[j + 1] * 150 + d[j + 2] * 29) >> 8;
  return g;
}
function boxBlurU8(src, w, h, r) {
  const tmp = new Float32Array(w * h), out = new Uint8Array(w * h), k = 2 * r + 1;
  for (let y = 0; y < h; y++) {
    let s = 0; const row = y * w;
    for (let x = -r; x <= r; x++) s += src[row + Math.min(w - 1, Math.max(0, x))];
    for (let x = 0; x < w; x++) {
      tmp[row + x] = s / k;
      s += src[row + Math.min(w - 1, x + r + 1)] - src[row + Math.max(0, x - r)];
    }
  }
  for (let x = 0; x < w; x++) {
    let s = 0;
    for (let y = -r; y <= r; y++) s += tmp[Math.min(h - 1, Math.max(0, y)) * w + x];
    for (let y = 0; y < h; y++) {
      out[y * w + x] = s / k;
      s += tmp[Math.min(h - 1, y + r + 1) * w + x] - tmp[Math.max(0, y - r) * w + x];
    }
  }
  return out;
}
function otsu(g) {
  const hist = new Float64Array(256); for (let i = 0; i < g.length; i++) hist[g[i]]++;
  const total = g.length; let sum = 0; for (let i = 0; i < 256; i++) sum += i * hist[i];
  let sumB = 0, wB = 0, best = 0, thr = 128;
  for (let t = 0; t < 256; t++) {
    wB += hist[t]; if (!wB) continue; const wF = total - wB; if (!wF) break;
    sumB += t * hist[t]; const mB = sumB / wB, mF = (sum - sumB) / wF;
    const between = wB * wF * (mB - mF) * (mB - mF);
    if (between > best) { best = between; thr = t; }
  }
  return thr;
}
function morph(mask, w, h, r, dilate) {       // square kernel, separable min/max
  const tmp = new Uint8Array(w * h), out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let v = dilate ? 0 : 1;
    for (let k = Math.max(0, x - r), e = Math.min(w - 1, x + r); k <= e; k++) {
      const m = mask[y * w + k]; if (dilate ? m : !m) { v = dilate ? 1 : 0; break; }
    }
    tmp[y * w + x] = v;
  }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let v = dilate ? 0 : 1;
    for (let k = Math.max(0, y - r), e = Math.min(h - 1, y + r); k <= e; k++) {
      const m = tmp[k * w + x]; if (dilate ? m : !m) { v = dilate ? 1 : 0; break; }
    }
    out[y * w + x] = v;
  }
  return out;
}
function fillHoles(mask, w, h) {       // table regions not connected to the image border are holes in a card
  const out = new Uint8Array(w * h).fill(1), stack = new Int32Array(w * h); let sp = 0;
  const push = p => { if (!mask[p] && out[p]) { out[p] = 0; stack[sp++] = p; } };
  for (let x = 0; x < w; x++) { push(x); push((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { push(y * w); push(y * w + w - 1); }
  while (sp) {
    const p = stack[--sp], x = p % w;
    if (x > 0) push(p - 1); if (x < w - 1) push(p + 1); if (p >= w) push(p - w); if (p < w * (h - 1)) push(p + w);
  }
  return out;
}
function components(mask, w, h) {
  const lab = new Int32Array(w * h), stack = new Int32Array(w * h), comps = [];
  let id = 0;
  for (let i = 0; i < w * h; i++) {
    if (!mask[i] || lab[i]) continue;
    id++; let sp = 0; stack[sp++] = i; lab[i] = id;
    let area = 0, minx = w, maxx = 0, miny = h, maxy = 0;
    while (sp) {
      const p = stack[--sp]; area++;
      const x = p % w, y = (p / w) | 0;
      if (x < minx) minx = x; if (x > maxx) maxx = x; if (y < miny) miny = y; if (y > maxy) maxy = y;
      if (x > 0 && mask[p - 1] && !lab[p - 1]) { lab[p - 1] = id; stack[sp++] = p - 1; }
      if (x < w - 1 && mask[p + 1] && !lab[p + 1]) { lab[p + 1] = id; stack[sp++] = p + 1; }
      if (y > 0 && mask[p - w] && !lab[p - w]) { lab[p - w] = id; stack[sp++] = p - w; }
      if (y < h - 1 && mask[p + w] && !lab[p + w]) { lab[p + w] = id; stack[sp++] = p + w; }
    }
    comps.push({ id, area, minx, maxx, miny, maxy });
  }
  return { lab, comps };
}
function convexHull(pts) {
  pts.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = [], upper = [];
  for (const p of pts) { while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop(); lower.push(p); }
  for (let i = pts.length - 1; i >= 0; i--) { const p = pts[i]; while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop(); upper.push(p); }
  upper.pop(); lower.pop(); return lower.concat(upper);
}
function minAreaRect(hull) {
  let best = null;
  for (let i = 0; i < hull.length; i++) {
    const p = hull[i], q = hull[(i + 1) % hull.length];
    let ux = q[0] - p[0], uy = q[1] - p[1]; const L = Math.hypot(ux, uy); if (!L) continue;
    ux /= L; uy /= L; const vx = -uy, vy = ux;
    let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity;
    for (const [x, y] of hull) {
      const a = x * ux + y * uy, b = x * vx + y * vy;
      if (a < a0) a0 = a; if (a > a1) a1 = a; if (b < b0) b0 = b; if (b > b1) b1 = b;
    }
    const area = (a1 - a0) * (b1 - b0);
    if (!best || area < best.area) {
      const pt = (a, b) => [a * ux + b * vx, a * uy + b * vy];
      best = { area, w: a1 - a0, h: b1 - b0, corners: [pt(a0, b0), pt(a1, b0), pt(a1, b1), pt(a0, b1)] };
    }
  }
  return best;
}
function orderQuad(pts) {
  // clockwise from top-left, rotated so that edge 0->1 is a SHORT edge (portrait card)
  const cx = pts.reduce((s, p) => s + p[0], 0) / 4, cy = pts.reduce((s, p) => s + p[1], 0) / 4;
  let q = [...pts].sort((a, b) => Math.atan2(a[1] - cy, a[0] - cx) - Math.atan2(b[1] - cy, b[0] - cx));
  let start = 0; for (let i = 1; i < 4; i++) if (q[i][0] + q[i][1] < q[start][0] + q[start][1]) start = i;
  q = q.slice(start).concat(q.slice(0, start));
  const d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  if (d(q[0], q[1]) > d(q[1], q[2])) q = q.slice(1).concat(q.slice(0, 1));
  return q;
}

// examine one blob (component `id` in `lab`, coordinates offset by ox, oy)
function examineBlob(lab, w, id, c, ox, oy, frameArea, F) {
  const frac = c.area / frameArea;
  if (frac < F.minArea) return { skip: true };
  if (frac > F.maxArea) return { reason: "too big (cards touching? table too light?)" };
  const pts = []; let filled = 0;          // area with holes filled (dark artwork inside a card is not a hole)
  for (let y = c.miny; y <= c.maxy; y++) {
    let xl = -1, xr = -1;
    for (let x = c.minx; x <= c.maxx; x++) if (lab[y * w + x] === id) { if (xl < 0) xl = x; xr = x; }
    if (xl >= 0) { pts.push([xl, y], [xl, y + 1], [xr + 1, y], [xr + 1, y + 1]); filled += xr - xl + 1; }
  }
  const hull = convexHull(pts), rect = minAreaRect(hull);
  if (!rect || rect.w < 4 || rect.h < 4) return { skip: true };
  if (filled / rect.area < F.minFill) return { reason: "not a rectangle (cards touching / a hand?)" };
  const ratio = Math.max(rect.w, rect.h) / Math.min(rect.w, rect.h);
  if (ratio < F.ratioMin || ratio > F.ratioMax) return { reason: "wrong shape (two cards touching?)" };
  // refine each corner: the hull point furthest in that corner's direction (handles a tilted camera)
  const cx = rect.corners.reduce((s, p) => s + p[0], 0) / 4, cy = rect.corners.reduce((s, p) => s + p[1], 0) / 4;
  const corners = rect.corners.map(([x, y]) => {
    const dx = x - cx, dy = y - cy; let best = null, bv = -Infinity;
    for (const p of hull) { const v = (p[0] - cx) * dx + (p[1] - cy) * dy; if (v > bv) { bv = v; best = p; } }
    return [best[0] + ox, best[1] + oy];
  });
  return { quad: orderQuad(corners), box: [c.minx + ox, c.miny + oy, c.maxx + ox + 1, c.maxy + oy + 1] };
}

function splitTouching(lab, w, id, c, frameArea, F, scale) {
  const bw = c.maxx - c.minx + 1, bh = c.maxy - c.miny + 1, sub = new Uint8Array(bw * bh);
  for (let y = 0; y < bh; y++) for (let x = 0; x < bw; x++) sub[y * bw + x] = lab[(y + c.miny) * w + x + c.minx] === id ? 1 : 0;
  for (const r0 of [4, 8, 12, 16, 20, 24, 28]) {
    const r = Math.max(1, Math.round(r0 * scale));
    const er = morph(sub, bw, bh, r, false);
    const { lab: l2, comps } = components(er, bw, bh);
    if (comps.length < 2) continue;
    const found = [];
    for (const pc of comps) {
      const piece = new Uint8Array(bw * bh); for (let i = 0; i < piece.length; i++) piece[i] = l2[i] === pc.id ? 1 : 0;
      const grown = morph(piece, bw, bh, r, true); for (let i = 0; i < grown.length; i++) grown[i] &= sub[i];
      const { lab: l3, comps: c3 } = components(grown, bw, bh);
      if (!c3.length) continue;
      const big = c3.reduce((a, b) => (b.area > a.area ? b : a));
      const res = examineBlob(l3, bw, big.id, big, c.minx, c.miny, frameArea, F);
      if (res.quad) found.push(res);
    }
    if (found.length) return found;
  }
  return [];
}

/** Find cards in a small (processing-size) RGBA image. Returns {cards:[{quad,box}], rejects:[{box,reason}], mask} */
function findCards(img, w, h, F = FINDER) {
  const n = w * h, g = boxBlurU8(grayU8(img, n), w, h, 2);
  const t = F.threshold == null ? otsu(g) : F.threshold;
  let mask = new Uint8Array(n); for (let i = 0; i < n; i++) mask[i] = g[i] > t ? 1 : 0;
  mask = morph(morph(mask, w, h, 2, true), w, h, 2, false);           // close small gaps
  mask = fillHoles(mask, w, h);                                       // face-card artwork, dark pips
  const { lab, comps } = components(mask, w, h);
  const cards = [], rejects = [], frameArea = n, scale = w / 1280;
  for (const c of comps) {
    const res = examineBlob(lab, w, c.id, c, 0, 0, frameArea, F);
    if (res.skip) continue;
    if (res.quad) { cards.push(res); continue; }
    const pieces = c.area / frameArea < 4 * F.maxArea ? splitTouching(lab, w, c.id, c, frameArea, F, scale) : [];
    if (pieces.length) cards.push(...pieces);
    else rejects.push({ box: [c.minx, c.miny, c.maxx + 1, c.maxy + 1], reason: res.reason });
  }
  if (cards.length >= 2) {               // a "card" much smaller than the others is a fragment, not a card
    const areas = cards.map(c => (c.box[2] - c.box[0]) * (c.box[3] - c.box[1])).sort((a, b) => a - b);
    const med = areas[areas.length >> 1];
    for (let i = cards.length - 1; i >= 0; i--) {
      const a = (cards[i].box[2] - cards[i].box[0]) * (cards[i].box[3] - cards[i].box[1]);
      if (a < 0.45 * med) { rejects.push({ box: cards[i].box, reason: "too small (part of a card?)" }); cards.splice(i, 1); }
    }
  }
  return { cards, rejects, mask, threshold: t };
}

// ---------------------------------------------------------------- perspective warp
function solve(A, b) {
  const n = b.length;
  for (let i = 0; i < n; i++) {
    let p = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r;
    [A[i], A[p]] = [A[p], A[i]]; [b[i], b[p]] = [b[p], b[i]];
    for (let r = i + 1; r < n; r++) {
      const f = A[r][i] / A[i][i]; for (let c = i; c < n; c++) A[r][c] -= f * A[i][c]; b[r] -= f * b[i];
    }
  }
  const x = new Array(n).fill(0);
  for (let i = n - 1; i >= 0; i--) { let s = b[i]; for (let c = i + 1; c < n; c++) s -= A[i][c] * x[c]; x[i] = s / A[i][i]; }
  return x;
}
function homography(from, to) {                  // maps `from` points onto `to` points
  const A = [], b = [];
  for (let i = 0; i < 4; i++) {
    const [u, v] = from[i], [x, y] = to[i];
    A.push([u, v, 1, 0, 0, 0, -u * x, -v * x]); b.push(x);
    A.push([0, 0, 0, u, v, 1, -u * y, -v * y]); b.push(y);
  }
  return solve(A, b);
}
/** Flatten the card at `quad` (full-res coordinates) to a 200x300 RGBA image */
function warpCard(src, sw, sh, quad) {
  const H = homography([[0, 0], [WARP_W - 1, 0], [WARP_W - 1, WARP_H - 1], [0, WARP_H - 1]], quad);
  const out = new Uint8ClampedArray(WARP_W * WARP_H * 4);
  for (let v = 0; v < WARP_H; v++) for (let u = 0; u < WARP_W; u++) {
    const den = H[6] * u + H[7] * v + 1;
    let x = (H[0] * u + H[1] * v + H[2]) / den, y = (H[3] * u + H[4] * v + H[5]) / den;
    x = Math.min(sw - 1.001, Math.max(0, x)); y = Math.min(sh - 1.001, Math.max(0, y));
    const x0 = x | 0, y0 = y | 0, fx = x - x0, fy = y - y0;
    const i00 = (y0 * sw + x0) * 4, i10 = i00 + 4, i01 = i00 + sw * 4, i11 = i01 + 4, o = (v * WARP_W + u) * 4;
    for (let k = 0; k < 3; k++)
      out[o + k] = (src[i00 + k] * (1 - fx) + src[i10 + k] * fx) * (1 - fy) + (src[i01 + k] * (1 - fx) + src[i11 + k] * fx) * fy;
    out[o + 3] = 255;
  }
  return out;
}
function rotate180(rgba) {
  const out = new Uint8ClampedArray(rgba.length), n = rgba.length / 4;
  for (let i = 0; i < n; i++) { const j = (n - 1 - i) * 4; out[i * 4] = rgba[j]; out[i * 4 + 1] = rgba[j + 1]; out[i * 4 + 2] = rgba[j + 2]; out[i * 4 + 3] = 255; }
  return out;
}

// ---------------------------------------------------------------- features
function warpGray(rgba) { const g = new Float32Array(WARP_W * WARP_H); for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = 0.299 * rgba[j] + 0.587 * rgba[j + 1] + 0.114 * rgba[j + 2]; return g; }
function gauss(src, w, h, sigma) {
  const r = Math.max(1, Math.ceil(sigma * 3)), k = []; let ks = 0;
  for (let i = -r; i <= r; i++) { const v = Math.exp(-(i * i) / (2 * sigma * sigma)); k.push(v); ks += v; }
  for (let i = 0; i < k.length; i++) k[i] /= ks;
  const tmp = new Float32Array(w * h), out = new Float32Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let s = 0; for (let i = -r; i <= r; i++) s += k[i + r] * src[y * w + Math.min(w - 1, Math.max(0, x + i))]; tmp[y * w + x] = s;
  }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let s = 0; for (let i = -r; i <= r; i++) s += k[i + r] * tmp[Math.min(h - 1, Math.max(0, y + i)) * w + x]; out[y * w + x] = s;
  }
  return out;
}
function resizeArea(src, w, h, nw, nh) {
  const out = new Float32Array(nw * nh);
  for (let ty = 0; ty < nh; ty++) {
    const y0 = Math.floor(ty * h / nh), y1 = Math.max(y0 + 1, Math.floor((ty + 1) * h / nh));
    for (let tx = 0; tx < nw; tx++) {
      const x0 = Math.floor(tx * w / nw), x1 = Math.max(x0 + 1, Math.floor((tx + 1) * w / nw));
      let s = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) s += src[y * w + x];
      out[ty * nw + tx] = s / ((y1 - y0) * (x1 - x0));
    }
  }
  return out;
}
function crop(src, w, x0, y0, cw, ch) {
  const out = new Float32Array(cw * ch);
  for (let y = 0; y < ch; y++) for (let x = 0; x < cw; x++) out[y * cw + x] = src[(y + y0) * w + x + x0];
  return out;
}
function stdNorm(a) {
  let m = 0; for (const v of a) m += v; m /= a.length;
  const out = new Float32Array(a.length); let n = 0;
  for (let i = 0; i < a.length; i++) { out[i] = a[i] - m; n += out[i] * out[i]; }
  n = Math.sqrt(n); if (n > 1e-6) for (let i = 0; i < out.length; i++) out[i] /= n;
  return out;
}
function dot(a, b) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }
function median(arr) { const s = Float32Array.from(arr).sort(); return s[s.length >> 1]; }

function redFraction(rgba) {      // share of the corner-index ink that is red (hearts/diamonds)
  const reds = [], ink = []; const grays = [];
  for (let y = 0; y < 110; y++) for (let x = 0; x < 60; x++) { const j = (y * WARP_W + x) * 4; grays.push(0.299 * rgba[j] + 0.587 * rgba[j + 1] + 0.114 * rgba[j + 2]); }
  const med = median(grays); let nRed = 0, nTot = 0, idx = 0;
  for (let y = 0; y < 110; y++) for (let x = 0; x < 60; x++, idx++) {
    const j = (y * WARP_W + x) * 4, r = rgba[j], g = rgba[j + 1], b = rgba[j + 2];
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b), s = mx ? (mx - mn) / mx * 255 : 0;
    let hue = 0; if (mx !== mn) { if (mx === r) hue = 60 * (((g - b) / (mx - mn)) % 6); else if (mx === g) hue = 60 * ((b - r) / (mx - mn) + 2); else hue = 60 * ((r - g) / (mx - mn) + 4); }
    if (hue < 0) hue += 360; const h2 = hue / 2;
    const isRed = (h2 < 12 || h2 > 160) && s > 60 && mx > 50;
    const isInk = grays[idx] < med - 35;
    if (isRed) nRed++; if (isInk || isRed) nTot++;
  }
  return nTot > 20 ? nRed / nTot : 0;
}
function colorMap(rgba) {        // coarse chroma map, white-balanced on the card's own paper
  const w = 50, h = 75, n = WARP_W * WARP_H;
  const R = new Float32Array(n), G = new Float32Array(n), B = new Float32Array(n);
  for (let i = 0, j = 0; i < n; i++, j += 4) { R[i] = rgba[j]; G[i] = rgba[j + 1]; B[i] = rgba[j + 2]; }
  const r = gauss(resizeArea(R, WARP_W, WARP_H, w, h), w, h, 0.8), g = gauss(resizeArea(G, WARP_W, WARP_H, w, h), w, h, 0.8), b = gauss(resizeArea(B, WARP_W, WARP_H, w, h), w, h, 0.8);
  const A = new Float32Array(w * h), Bc = new Float32Array(w * h);
  for (let i = 0; i < w * h; i++) { A[i] = r[i] - g[i]; Bc[i] = (r[i] + g[i]) / 2 - b[i]; }
  const ma = median(A), mb = median(Bc);
  const a2 = resizeArea(A, w, h, 10, 15), b2 = resizeArea(Bc, w, h, 10, 15), out = new Float32Array(300);
  for (let i = 0; i < 150; i++) { out[2 * i] = a2[i] - ma; out[2 * i + 1] = b2[i] - mb; }
  return out;
}
const FINE_W = 100, FINE_H = 150, FPAD = 6;          // whole card at half resolution, shift tolerant +-6 px
const IDX_W = 32, IDX_H = 56, IPAD = 6;              // corner index at 100x150, shift tolerant +-6 px
function features(rgba) {
  const gray = warpGray(rgba);
  const full = stdNorm(resizeArea(gauss(gray, WARP_W, WARP_H, 4), WARP_W, WARP_H, 40, 60));
  const corner = stdNorm(resizeArea(gauss(crop(gray, WARP_W, 0, 0, 60, 110), 60, 110, 2), 60, 110, 24, 44));
  const red = Math.min(1, Math.max(0, (redFraction(rgba) - 0.15) / 0.2));
  const half = resizeArea(gray, WARP_W, WARP_H, 100, 150);
  const fine = gauss(half, FINE_W, FINE_H, 1.5);
  const idx = crop(gauss(half, 100, 150, 1.0), 100, 0, 0, IDX_W + IPAD, IDX_H + IPAD);
  return { full, corner, red, color: colorMap(rgba), fine, idx };
}
function templPrep(src, w, h, pad) {                 // crop by pad, centre, norm
  const tw = w - 2 * pad, th = h - 2 * pad, t = crop(src, w, pad, pad, tw, th);
  let m = 0; for (const v of t) m += v; m /= t.length; let n = 0;
  for (let i = 0; i < t.length; i++) { t[i] -= m; n += t[i] * t[i]; }
  return { t, tw, th, norm: Math.sqrt(n) || 1 };
}
function nccAt(q, qw, T, dx, dy) {
  const { t, tw, th, norm } = T, N = tw * th; let s = 0, s2 = 0, st = 0;
  for (let y = 0; y < th; y++) {
    const qo = (y + dy) * qw + dx, to = y * tw;
    for (let x = 0; x < tw; x++) { const v = q[qo + x]; s += v; s2 += v * v; st += v * t[to + x]; }
  }
  const varq = s2 - s * s / N; return varq <= 1e-6 ? -1 : st / (Math.sqrt(varq) * norm);
}
function nccMax(q, qw, qh, T) {          // best correlation over small shifts: coarse grid, then refine
  const mx = qw - T.tw, my = qh - T.th; let best = -1, bx = 0, by = 0;
  for (let dy = 0; dy <= my; dy += 2) for (let dx = 0; dx <= mx; dx += 2) { const c = nccAt(q, qw, T, dx, dy); if (c > best) { best = c; bx = dx; by = dy; } }
  const cx = bx, cy = by;
  for (let dy = Math.max(0, cy - 1); dy <= Math.min(my, cy + 1); dy++) for (let dx = Math.max(0, cx - 1); dx <= Math.min(mx, cx + 1); dx++) {
    if (dx === cx && dy === cy) continue; const c = nccAt(q, qw, T, dx, dy); if (c > best) best = c;
  }
  return best;
}

// ---------------------------------------------------------------- matcher
const DPAD = 8;
function detailImage(rgba) { return gauss(warpGray(rgba), WARP_W, WARP_H, 1.0); }
const W = { detail: 0.0, detailBand: 0.06, coarse: 0.0, fineFull: 0.5, fineIdx: 0.5, red: 0.5, color: 0.3, colorScale: 40, shortlist: 12, minScore: 0.5 };
class Matcher {
  /** templates: Map(label -> 200x300 RGBA) */
  constructor(templates) {
    this.entries = [];
    for (const [card, rgba] of templates) for (const rot of [rgba, rotate180(rgba)]) {
      const f = features(rot);
      this.entries.push({ card, rgba: rot, full: f.full, corner: f.corner, red: f.red, color: f.color,
        fineT: templPrep(f.fine, FINE_W, FINE_H, FPAD), idxT: templPrep(f.idx, IDX_W + IPAD, IDX_H + IPAD, IPAD) });
    }
    this.size = templates.size;
  }
  scores(rgba) {
    const f = features(rgba), n = this.entries.length, coarse = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const e = this.entries[i];
      let cd = 0; for (let k = 0; k < 300; k++) cd += Math.abs(e.color[k] - f.color[k]);
      const colorSim = 1 - Math.min(1, cd / 300 / W.colorScale);
      coarse[i] = 0.5 * dot(e.full, f.full) + 0.5 * dot(e.corner, f.corner) - W.red * Math.abs(e.red - f.red) + W.color * (colorSim - 1);
    }
    const order = [...coarse.keys()].sort((a, b) => coarse[b] - coarse[a]).slice(0, W.shortlist);
    const out = [];
    for (const i of order) {
      const e = this.entries[i];
      const s = W.coarse * coarse[i] + W.fineFull * nccMax(f.fine, FINE_W, FINE_H, e.fineT) +
        W.fineIdx * nccMax(f.idx, IDX_W + IPAD, IDX_H + IPAD, e.idxT) - W.red * Math.abs(e.red - f.red);
      out.push([e.card, s, e]);
    }
    out.sort((a, b) => b[1] - a[1]);
    // look-alikes (3 of clubs vs 3 of spades...): decide on the sharp full-resolution picture
    const close = out.filter(o => o[1] > out[0][1] - W.detailBand).slice(0, 4);
    if (close.length > 1 && W.detail > 0) {
      const q = detailImage(rgba);
      for (const o of close) { const e = o[2]; e.detailT ||= templPrep(detailImage(e.rgba), WARP_W, WARP_H, DPAD); o[1] += W.detail * (nccMax(q, WARP_W, WARP_H, e.detailT) - 1); }
      out.sort((a, b) => b[1] - a[1]);
    }
    return out.map(([c, s2]) => [c, s2]);
  }
  ranked(rgba) {                     // [[card, score], ...] best first, one per card
    const seen = new Set(), out = [];
    for (const [c, s] of this.scores(rgba)) { if (s < W.minScore) break; if (!seen.has(c)) { seen.add(c); out.push([c, s]); } }
    return out;
  }
}

// ---------------------------------------------------------------- the reader used by Play / Check
class CardReader {
  constructor(templates, finder = FINDER) { this.matcher = templates.size ? new Matcher(templates) : null; this.finder = finder; this.cache = []; this.proc = null; }
  _procImage(source, sw, sh) {
    const pw = Math.min(PROC_W, sw), ph = Math.round(sh * pw / sw);
    if (!this.proc) { this.proc = document.createElement("canvas"); this.pctx = this.proc.getContext("2d", { willReadFrequently: true }); }
    if (this.proc.width !== pw || this.proc.height !== ph) { this.proc.width = pw; this.proc.height = ph; }
    this.pctx.drawImage(source, 0, 0, pw, ph);
    return { img: this.pctx.getImageData(0, 0, pw, ph).data, pw, ph, s: sw / pw };
  }
  /** source: canvas/video/image of size sw x sh; full: its RGBA (for sharp warps). exclude: Set of captured cards */
  read(source, full, sw, sh, exclude = new Set(), { withMask = false } = {}) {
    const { img, pw, ph, s } = this._procImage(source, sw, sh);
    const res = findCards(img, pw, ph, this.finder);
    const found = res.cards.map(c => ({ quad: c.quad.map(([x, y]) => [x * s, y * s]), box: c.box.map(v => v * s) }));
    const newCache = [];
    for (const f of found) {
      // matching is the slow part: reuse the last result if the same picture is still there
      f.warp = warpCard(full, sw, sh, f.quad);
      const sig = signature(f.warp);
      const hit = this.cache.find(c => c.age < 30 && dot(c.sig, sig) > 0.985);
      if (hit) { f.ranked = hit.ranked; newCache.push({ ...hit, age: hit.age + 1 }); }
      else {
        f.ranked = this.matcher ? this.matcher.ranked(f.warp) : [];
        newCache.push({ sig, ranked: f.ranked, age: 0 });
      }
    }
    this.cache = newCache;
    // each card exists once: best match keeps a name, the other falls back to its next candidate
    const cands = found.map(f => f.ranked.filter(([c]) => !exclude.has(c)));
    const choice = found.map(() => 0), taken = new Map(), todo = found.map((_, i) => i);
    while (todo.length) {
      const i = todo.pop();
      while (choice[i] < cands[i].length) {
        const [card, score] = cands[i][choice[i]], j = taken.get(card);
        if (j === undefined) { taken.set(card, i); break; }
        if (cands[j][choice[j]][1] < score) { taken.set(card, i); choice[j]++; todo.push(j); break; }
        choice[i]++;
      }
    }
    const dets = [];
    for (const [card, i] of taken) dets.push({ card, score: cands[i][choice[i]][1], quad: found[i].quad, box: found[i].box, ranked: cands[i] });
    const unknown = found.filter((_, i) => choice[i] >= cands[i].length);
    const rejects = res.rejects.map(r => ({ reason: r.reason, box: r.box.map(v => v * s) }));
    return { dets, unknown, rejects, mask: withMask ? { data: res.mask, w: pw, h: ph } : null, threshold: res.threshold, found };
  }
}

// small grayscale signature used by Teach to know when the card is still / was swapped
function signature(rgba) { return stdNorm(resizeArea(warpGray(rgba), WARP_W, WARP_H, 50, 75)); }
