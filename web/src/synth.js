/* ============================================================
   Drawn cards on a drawn table: the Demo films this with a
   "virtual camera" and runs the real vision pipeline on it.
   ============================================================ */
"use strict";

const CW = 250, CH = 360;
const PIPS = {
  1: [[.5, .5]], 2: [[.5, .1], [.5, .9]], 3: [[.5, .1], [.5, .5], [.5, .9]],
  4: [[.2, .1], [.8, .1], [.2, .9], [.8, .9]],
  5: [[.2, .1], [.8, .1], [.5, .5], [.2, .9], [.8, .9]],
  6: [[.2, .1], [.8, .1], [.2, .5], [.8, .5], [.2, .9], [.8, .9]],
  7: [[.2, .1], [.8, .1], [.5, .3], [.2, .5], [.8, .5], [.2, .9], [.8, .9]],
};
const TEXT = "︎";   // force text (not emoji) glyphs for ♥ ♦ ♣ ♠
const ROBE = { D: ["#d9962c", "#7a3b12"], H: ["#3d6fb0", "#f2d36b"], C: ["#5aa05f", "#c0392b"], S: ["#8e5aa8", "#2f3640"] };

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}

const cardSprites = new Map();
function cardSprite(label) {
  if (cardSprites.has(label)) return cardSprites.get(label);
  const cv = document.createElement("canvas"); cv.width = CW; cv.height = CH;
  const ctx = cv.getContext("2d"), r = rankOf(label), s = suitOf(label), sym = SUIT_SYM[s] + TEXT;
  const ink = "DH".includes(s) ? "#c8102e" : "#1d1d1f";
  roundRect(ctx, 1, 1, CW - 2, CH - 2, 16); ctx.fillStyle = "#f6f4ef"; ctx.fill();
  ctx.strokeStyle = "#cfc8bb"; ctx.lineWidth = 2; ctx.stroke();
  const index = () => {
    ctx.fillStyle = ink; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
    ctx.font = "bold 44px Georgia, 'Times New Roman', serif"; ctx.fillText(r, 30, 50);
    ctx.font = "36px 'Segoe UI Symbol', 'DejaVu Sans', 'Noto Sans Symbols2', sans-serif"; ctx.fillText(sym, 30, 88);
  };
  index(); ctx.save(); ctx.translate(CW, CH); ctx.rotate(Math.PI); index(); ctx.restore();
  ctx.fillStyle = ink; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  if (RANK_VALUE[r] <= 7) {
    const x0 = 72, x1 = 178, y0 = 70, y1 = 290, size = RANK_VALUE[r] === 1 ? 110 : 52;
    ctx.font = `${size}px 'Segoe UI Symbol', 'DejaVu Sans', 'Noto Sans Symbols2', sans-serif`;
    for (const [px, py] of PIPS[RANK_VALUE[r]]) {
      const x = x0 + px * (x1 - x0), y = y0 + py * (y1 - y0);
      ctx.save(); ctx.translate(x, y); if (py > 0.55) ctx.rotate(Math.PI); ctx.fillText(sym, 0, 0); ctx.restore();
    }
  } else {                                   // face card: framed figure, artwork differs per suit
    const rng = new RNG([...label].reduce((a, ch) => a * 31 + ch.charCodeAt(0), 7));
    ctx.fillStyle = ROBE[s][0]; ctx.fillRect(62, 62, 126, 236);
    for (let i = 0; i < 9; i++) {
      ctx.fillStyle = i % 2 ? ROBE[s][1] : `hsl(${rng.int(0, 360)},55%,${rng.int(35, 70)}%)`;
      ctx.beginPath(); ctx.arc(rng.int(70, 180), rng.int(70, 290), rng.int(6, 16), 0, 7); ctx.fill();
    }
    ctx.strokeStyle = ink; ctx.lineWidth = 4; ctx.strokeRect(58, 58, 134, 244);
    ctx.fillStyle = "#fff8"; ctx.fillRect(80, 130, 90, 100);
    ctx.fillStyle = ink; ctx.font = "bold 92px Georgia, serif"; ctx.fillText(r, CW / 2, 182);
    ctx.font = "34px 'Segoe UI Symbol', 'DejaVu Sans', sans-serif"; ctx.fillText(sym, CW / 2, 96); ctx.fillText(sym, CW / 2, 266);
  }
  cardSprites.set(label, cv);
  return cv;
}

let feltCache = null;
function drawFelt(ctx, w, h) {
  if (!feltCache || feltCache.width !== w || feltCache.height !== h) {
    feltCache = document.createElement("canvas"); feltCache.width = w; feltCache.height = h;
    const c = feltCache.getContext("2d");
    const g = c.createRadialGradient(w / 2, h / 2, 50, w / 2, h / 2, Math.max(w, h) * 0.75);
    g.addColorStop(0, "#1f7a45"); g.addColorStop(1, "#0b3d22"); c.fillStyle = g; c.fillRect(0, 0, w, h);
    const id = c.getImageData(0, 0, w, h), rng = new RNG(5);
    for (let i = 0; i < id.data.length; i += 4) { const n = (rng.random() - 0.5) * 14; id.data[i] += n; id.data[i + 1] += n; id.data[i + 2] += n; }
    c.putImageData(id, 0, 0);
  }
  ctx.drawImage(feltCache, 0, 0);
}
function drawCardAt(ctx, label, x, y, angle, scale) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(angle * Math.PI / 180); ctx.scale(scale, scale);
  ctx.shadowColor = "rgba(0,0,0,.45)"; ctx.shadowBlur = 14; ctx.shadowOffsetX = 4; ctx.shadowOffsetY = 7;
  ctx.drawImage(cardSprite(label), -CW / 2, -CH / 2);
  ctx.restore();
}

/** A table that remembers where every card was put. */
class DemoTable {
  constructor(w, h, rng) {
    this.w = w; this.h = h; this.rng = rng; this.scale = 0.32; this.cards = new Map();
    const cell = CH * this.scale * 1.28, mx = w * 0.05, my = h * 0.04;
    this.slots = [];
    for (let r = 0; r < Math.floor((h - 2 * my) / cell); r++)
      for (let c = 0; c < Math.floor((w - 2 * mx) / cell); c++) this.slots.push([mx + cell / 2 + c * cell, my + cell / 2 + r * cell]);
  }
  set(cards) {
    for (const c of [...this.cards.keys()]) if (!cards.includes(c)) this.cards.delete(c);
    const used = new Set([...this.cards.values()].map(p => p.slot));
    for (const c of cards) if (!this.cards.has(c)) {
      const slot = this.slots.findIndex((_, i) => !used.has(i)); used.add(slot);
      const [x, y] = slot >= 0 ? this.slots[slot] : [this.rng.uniform(100, this.w - 100), this.rng.uniform(100, this.h - 100)];
      this.cards.set(c, { slot, x: x + this.rng.uniform(-8, 8), y: y + this.rng.uniform(-8, 8), a: this.rng.choice([0, 90, 180, 270]) + this.rng.uniform(-18, 18) });
    }
  }
  draw(ctx, hand = null, light = 0) {
    drawFelt(ctx, this.w, this.h);
    for (const [c, p] of this.cards) drawCardAt(ctx, c, p.x, p.y, p.a, this.scale);
    if (hand && this.cards.has(hand)) {               // a cartoon hand putting the card down
      const p = this.cards.get(hand);
      ctx.save(); ctx.translate(p.x + 30, p.y + 55); ctx.rotate(0.5);
      ctx.fillStyle = "#c98f6b"; ctx.beginPath(); ctx.ellipse(0, 0, 46, 34, 0, 0, 7); ctx.fill();
      ctx.fillRect(-20, 20, 40, 120); ctx.restore();
    }
    if (light) { ctx.fillStyle = light > 0 ? `rgba(255,255,255,${light})` : `rgba(0,0,0,${-light})`; ctx.fillRect(0, 0, this.w, this.h); }
  }
}

/** Teach the demo deck exactly like a person would: one card alone under the camera. */
function demoTemplates(w = 960, h = 540) {
  const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
  const ctx = cv.getContext("2d", { willReadFrequently: true });
  const reader = new CardReader(new Map()), out = new Map(), rng = new RNG(1);
  for (const c of DECK) {
    drawFelt(ctx, w, h); drawCardAt(ctx, c, w / 2, h / 2, rng.uniform(-6, 6), 0.6);
    const full = ctx.getImageData(0, 0, w, h).data;
    const r = reader.read(cv, full, w, h);
    if (r.found.length === 1) out.set(c, r.found[0].warp);
  }
  return out;
}
