/* ============================================================
   App: camera, Teach / Check / Play views, demo driver.
   ============================================================ */
"use strict";

const $ = id => document.getElementById(id);
const store = {
  get(k, d) { try { const v = localStorage.getItem("chk." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("chk." + k, JSON.stringify(v)); return true; } catch { return false; } },
};
const params = new URLSearchParams(location.search);
const TEST = params.get("test");

const App = {
  view: "play", stream: null, deck: new Map(), deckImgs: {}, reader: null, readerVersion: -1, deckVersion: 0,
  frame: document.createElement("canvas"), session: null,
};
App.fctx = App.frame.getContext("2d", { willReadFrequently: true });
FINDER.threshold = store.get("threshold", null);

function toast(msg, ms = 3500) {
  const t = $("toast"); t.textContent = msg; t.classList.remove("hide");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add("hide"), ms);
}

// ---------------------------------------------------------------- views
function show(view) {
  App.view = view;
  document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b.dataset.view === view));
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("on", v.id === "view-" + view));
  if (view === "teach") teach.enter();
  if (view === "check") check.enter();
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => show(b.dataset.view));

// ---------------------------------------------------------------- camera
const video = $("video");
async function startCamera(deviceId) {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast("This browser can't use the camera here. Open the page over https (e.g. GitHub Pages) in Chrome or Safari.", 7000);
    return false;
  }
  stopCamera();
  const video_c = deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: "environment" } };
  try {
    App.stream = await navigator.mediaDevices.getUserMedia({ video: { ...video_c, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
  } catch (e) {
    const why = e.name === "NotAllowedError" ? "No camera access: allow it in the address bar, or (in an embedded preview) open the page on its own, e.g. GitHub Pages."
      : e.name === "NotFoundError" ? "No camera found."
      : "The camera is blocked in this preview. Open the page on its own (GitHub Pages or the downloaded file) to use the camera. Demo and photo test work here.";
    toast(why, 7000); return false;
  }
  video.srcObject = App.stream; await video.play().catch(() => {});
  await new Promise(r => (video.videoWidth ? r() : (video.onloadedmetadata = r)));
  $("camDot").classList.add("live");
  $("camStatus").textContent = `Camera on · ${video.videoWidth}×${video.videoHeight}`;
  $("camBtn").textContent = "■ Stop camera";
  try {
    const cams = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "videoinput");
    const sel = $("camSelect"); sel.innerHTML = "";
    const cur = App.stream.getVideoTracks()[0].getSettings().deviceId;
    cams.forEach((c, i) => { const o = document.createElement("option"); o.value = c.deviceId; o.textContent = c.label || `Camera ${i + 1}`; o.selected = c.deviceId === cur; sel.appendChild(o); });
    sel.hidden = cams.length < 2;
  } catch {}
  try { App.wake = await navigator.wakeLock?.request("screen"); } catch {}
  return true;
}
function stopCamera() {
  if (App.stream) App.stream.getTracks().forEach(t => t.stop());
  App.stream = null; video.srcObject = null;
  $("camDot").classList.remove("live"); $("camStatus").textContent = "Camera off"; $("camBtn").textContent = "📷 Start camera";
  try { App.wake?.release(); } catch {}
}
$("camBtn").onclick = () => (App.stream ? stopCamera() : startCamera());
$("camSelect").onchange = e => startCamera(e.target.value);
const camReady = () => App.stream && video.readyState >= 2 && video.videoWidth;

/** current camera picture -> {canvas, data, w, h} (max 1280 wide) */
function grabCamera() {
  const vw = video.videoWidth, vh = video.videoHeight, w = Math.min(1280, vw), h = Math.round(vh * w / vw);
  if (App.frame.width !== w || App.frame.height !== h) { App.frame.width = w; App.frame.height = h; }
  App.fctx.drawImage(video, 0, 0, w, h);
  return { canvas: App.frame, data: App.fctx.getImageData(0, 0, w, h).data, w, h };
}
function fitCanvas(cv, w, h) { if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } }

// ---------------------------------------------------------------- deck storage
function rgbaToDataURL(rgba) {
  const c = document.createElement("canvas"); c.width = WARP_W; c.height = WARP_H;
  c.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(rgba), WARP_W, WARP_H), 0, 0);
  return c.toDataURL("image/jpeg", 0.92);
}
async function dataURLToRGBA(url) {
  const img = new Image(); img.src = url; await img.decode();
  const c = document.createElement("canvas"); c.width = WARP_W; c.height = WARP_H;
  const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(img, 0, 0, WARP_W, WARP_H);
  return x.getImageData(0, 0, WARP_W, WARP_H).data;
}
async function loadDeck(obj) {
  App.deck = new Map(); App.deckImgs = {};
  for (const c of DECK) if (obj[c]) { App.deck.set(c, await dataURLToRGBA(obj[c])); App.deckImgs[c] = obj[c]; }
  App.deckVersion++; teach.renderGrid();
}
function saveDeckCard(card, rgba) {
  App.deck.set(card, new Uint8ClampedArray(rgba)); App.deckImgs[card] = rgbaToDataURL(rgba); App.deckVersion++;
  if (!store.set("deck", App.deckImgs)) toast("Couldn't save in this browser (private mode?). Use Export to keep your deck.");
}
function cameraReader() {
  if (App.readerVersion !== App.deckVersion) { App.reader = new CardReader(App.deck); App.readerVersion = App.deckVersion; }
  return App.reader;
}

// ---------------------------------------------------------------- drawing helpers
function poly(ctx, quad, color, width) {
  ctx.beginPath(); quad.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath();
  ctx.lineWidth = width; ctx.strokeStyle = color; ctx.stroke();
}
function tag(ctx, text, x, y, bg, fg = "#fff", size = 16) {
  ctx.font = `700 ${size}px system-ui, sans-serif`;
  const w = ctx.measureText(text).width + 12, h = size + 8;
  x = Math.max(2, Math.min(ctx.canvas.width - w - 2, x)); y = Math.max(h + 2, y);
  ctx.fillStyle = bg; ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x, y - h, w, h, 6) : ctx.rect(x, y - h, w, h); ctx.fill();
  ctx.fillStyle = fg; ctx.textBaseline = "middle"; ctx.fillText(text, x + 6, y - h / 2 + 1);
}
const topOf = quad => [Math.min(...quad.map(p => p[0])), Math.min(...quad.map(p => p[1])) - 6];
const COLORS = { green: "#1fbf5c", orange: "#ff8a1c", red: "#ff3b4e", gold: "#ffc531", pending: "#ffe14d" };

// ---------------------------------------------------------------- PLAY
class Session {
  constructor(mode) {
    this.mode = mode;                                   // "camera" | "demo"
    this.game = new Game({ names: [$("name0").value || "Side 1", $("name1").value || "Side 2"], target: +$("target").value, strict: $("optStrict").checked });
    this.referee = new Referee(this.game); this.tracker = new TableTracker(); this.comm = new Commentator(this.game);
    this.running = true; this.frames = 0; this.t0 = performance.now(); this.fps = 0;
    if (mode === "demo") { this.demo = new DemoDriver(+(params.get("seed") || Math.floor(Math.random() * 1e6))); this.reader = new CardReader(DEMO_DECK()); }
  }
}
let DEMO_DECK_CACHE = null;
const DEMO_DECK = () => (DEMO_DECK_CACHE ||= demoTemplates());

class DemoDriver {
  constructor(seed, framesPerState = 24) {
    this.rng = new RNG(seed); this.gen = simulate(seed); this.F = framesPerState;
    this.table = new DemoTable(960, 540, new RNG(seed + 1)); this.truth = new Game(); this.queue = []; this.done = false;
    this.cv = document.createElement("canvas"); this.cv.width = 960; this.cv.height = 540;
    this.ctx = this.cv.getContext("2d", { willReadFrequently: true });
  }
  /** -> {canvas,data,w,h, endRound?} */
  next() {
    let endRound = false;
    while (!this.queue.length && !this.done) {
      const { value: a, done } = this.gen.next();
      if (done) { this.done = true; break; }
      if (a[0] === "start") { this.truth.startRound(a[1]); this.queue.push({ cards: [...a[1]], n: this.F + 8 }); }
      else if (a[0] === "move") {
        const [, p, c, taken] = a; this.truth.play(c, taken, p);
        const now = [...this.table.cards.keys(), c]; this.queue.push({ cards: now, n: this.F, hand: c });
        if (taken.length) this.queue.push({ cards: now.filter(x => x !== c && !taken.includes(x)), n: this.F });
      } else { this.truth.endRound(); this.queue.push({ cards: [], n: 18, end: true }); }
    }
    const step = this.queue[0];
    if (step) {
      if (step.end && !step.started) endRound = true;
      step.started = true;
      this.table.set(step.cards);
      const hand = step.hand && step.n > this.F * 0.7 ? step.hand : null;
      this.table.draw(this.ctx, hand, this.rng.uniform(-0.05, 0.05));
      if (--step.n <= 0) this.queue.shift();
    }
    return { canvas: this.cv, data: this.ctx.getImageData(0, 0, 960, 540).data, w: 960, h: 540, endRound };
  }
}

const play = {
  cv: $("playCanvas"),
  start(mode) {
    if (mode === "camera" && App.deck.size < 40) {
      if (!App.deck.size) { toast("First teach it your deck (step 1) — 3 minutes."); show("teach"); return; }
      toast(`${40 - App.deck.size} cards not taught yet: they won't be recognized.`);
    }
    $("log").innerHTML = "";
    App.session = new Session(mode);
    $("playEmpty").hidden = true; $("playPill").hidden = false;
    this.say({ tn: "Ahla w sahla! Ferrech 4 kwaret 3al tawla.", en: "Welcome! Deal 4 cards on the table." }, 5000);
    this.updateBoard();
  },
  stop() {
    if (!App.session) return;
    App.session.running = false; App.session = null;
    $("playEmpty").hidden = false; $("playPill").hidden = true;
  },
  step() {
    const s = App.session; if (!s || !s.running) return;
    let fr;
    if (s.mode === "demo") {
      fr = s.demo.next();
      if (fr.endRound) this.handle(s.referee.endRound(s.tracker.voted()), s), s.tracker.reset();
    } else {
      if (!camReady()) return;
      fr = grabCamera();
    }
    const reader = s.mode === "demo" ? s.reader : cameraReader();
    const r = reader.read(fr.canvas, fr.data, fr.w, fr.h, s.game.captured);
    const state = s.tracker.update(r.dets.map(d => d.card));
    if (state) this.handle(s.referee.onState(state), s);
    // draw
    const ctx = this.cv.getContext("2d"); fitCanvas(this.cv, fr.w, fr.h); ctx.drawImage(fr.canvas, 0, 0);
    const lw = Math.max(2, fr.w / 400), fs = Math.round(Math.max(12, fr.w / 70));
    for (const d of r.dets) {
      const col = d.card === s.referee.pending ? COLORS.pending : is7aya(d.card) ? COLORS.gold : COLORS.green;
      poly(ctx, d.quad, col, lw * 1.5); const [x, y] = topOf(d.quad); tag(ctx, pretty(d.card), x, y, col, "#111", fs);
    }
    for (const u of r.unknown) poly(ctx, u.quad, COLORS.red, lw);
    s.frames++;
    const now = performance.now(); s.fps = 0.9 * s.fps + 0.1 * (1000 / Math.max(1, now - (s.last || now))); s.last = now;
    $("playPill").textContent = `${s.mode === "demo" ? "DEMO · simulated table, real vision" : "LIVE"} · ${r.dets.length} cards · ${s.fps.toFixed(0)} fps`;
    if (s.mode === "demo" && s.demo.done && !s.finished) {
      s.finished = true;
      window.__result = { referee: s.game.scores, truth: s.demo.truth.scores, rounds: s.game.roundNo, over: s.game.over };
      if (!TEST) setTimeout(() => this.stop(), 4000);
    }
  },
  handle(events, s) {
    if (!events.length) return;
    const g = s.game;
    if (TEST) (window.__ev ||= []).push(...events.map(e => `[${e.kind}] ` + evStr(e, g.names)));
    for (const e of events) {
      if (e.kind === "info" && !e.detail) continue;
      const li = document.createElement("li");
      const k = document.createElement("span"); k.className = "k " + (e.kind === "7aya" ? "seven" : e.kind); k.textContent = e.kind.replace("_", " ");
      const t = document.createElement("span");
      if (e.kind === "round_end") {
        const b = e.data.breakdown, part = i => `${g.teamName(i)}: ${["karta", "dinari", "7aya", "bermila"].filter(x => b[i][x]).join(", ") || "—"}${b[i].chkobba ? `, chkobba×${b[i].chkobba}` : ""} (+${b[i].total})`;
        t.textContent = `${part(0)} · ${part(1)}`;
      } else t.textContent = evStr(e, g.names);
      li.append(k, t); $("log").prepend(li);
    }
    while ($("log").children.length > 40) $("log").lastChild.remove();
    const line = s.comm.react(events); if (line) this.say(line);
    const fl = Commentator.flash(events);
    if (fl) { $("flashText").textContent = fl; const f = $("flash"); f.classList.remove("go"); void f.offsetWidth; f.classList.add("go"); }
    this.updateBoard();
  },
  say(line, ms = 4500) {
    $("bannerTn").textContent = line.tn; $("bannerEn").textContent = line.en; $("banner").classList.remove("hide");
    clearTimeout(this.bt); this.bt = setTimeout(() => $("banner").classList.add("hide"), ms);
    if ($("optVoice").checked && window.speechSynthesis) {
      const u = new SpeechSynthesisUtterance(line.tn); u.lang = "fr-FR"; u.rate = 1.05; speechSynthesis.cancel(); speechSynthesis.speak(u);
    }
  },
  updateBoard() {
    const s = App.session; const g = s ? s.game : null;
    for (const t of [0, 1]) {
      $("pts" + t).textContent = g ? g.scores[t] : 0;
      $("meta" + t).textContent = g && g.roundActive ? `${g.piles[t].length} cards · chkobba ×${g.chkobbas[t]}` : "—";
      $("team" + t).classList.toggle("turn", !!(g && g.roundActive && g.teamOf(g.currentPlayer) === t));
    }
    $("roundInfo").textContent = !g ? "No round yet" : g.over ? "Game over" : g.roundActive ? `Round ${g.roundNo} · table: ${cardsStr(g.table)}` : "Deal 4 cards to start a round";
  },
  key(k) {
    const s = App.session; if (!s) return;
    if (k === "e") { this.handle(s.referee.endRound(s.tracker.voted()), s); s.tracker.reset(); }
    if (k === "u" && s.game.undo()) { s.referee.reset(); s.referee.view = [...s.game.table]; this.say({ tn: "Haw rja3na.", en: "Undone." }, 1500); this.updateBoard(); }
    if (k === "p") { s.game.currentPlayer = (s.game.currentPlayer + 1) % s.game.n; this.updateBoard(); }
    if (k === "n") { s.game.roundActive = false; s.referee.reset(); this.handle(s.referee.onState(s.tracker.voted()), s); if (!s.game.roundActive) toast("Put exactly 4 cards on the table, then press N."); }
  },
};
$("playCamBtn").onclick = async () => { if (App.stream || await startCamera()) play.start("camera"); };
$("demoBtn").onclick = () => { $("playPill").textContent = "preparing the demo deck…"; setTimeout(() => play.start("demo"), 30); };
$("btnStop").onclick = () => play.stop();
$("btnEnd").onclick = () => play.key("e"); $("btnUndo").onclick = () => play.key("u");
$("btnNext").onclick = () => play.key("p"); $("btnNew").onclick = () => play.key("n");
for (const t of [0, 1]) $("name" + t).oninput = e => { store.set("name" + t, e.target.value); if (App.session) App.session.game.names[t] = e.target.value; };
$("target").onchange = e => { if (App.session) App.session.game.target = +e.target.value; };
$("optStrict").onchange = e => { if (App.session) App.session.game.strict = e.target.checked; };
$("optVoice").onchange = e => store.set("voice", e.target.checked);

// ---------------------------------------------------------------- TEACH
const SUIT_NAME = { D: "Diamonds (dinari)", H: "Hearts", C: "Clubs", S: "Spades" };
const RANK_NAME = { A: "Ace", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", J: "Jack", Q: "Queen", K: "King" };
const teach = {
  cv: $("teachCanvas"), cur: null, running: false, reader: new CardReader(new Map()),
  prevSig: null, stable: 0, waitSwap: false, empty: 0, lastSig: null,
  enter() { this.renderGrid(); if (this.cur === null) this.pickNext(); this.renderPrompt(); },
  pickNext(from = 0) {
    const order = DECK.slice(from).concat(DECK.slice(0, from));
    this.cur = order.find(c => !App.deck.has(c)) ?? null; this.renderPrompt(); this.renderGrid();
  },
  renderPrompt() {
    const c = this.cur;
    $("tCount").textContent = `${App.deck.size} / 40 cards`; $("tBar").style.width = `${App.deck.size / 40 * 100}%`;
    if (!c) { $("tGlyph").textContent = "✓"; $("tGlyph").className = "glyph"; $("tName").textContent = "All 40 cards taught!"; $("tHint").textContent = "Next: step 2, Check"; $("tNext").textContent = ""; return; }
    $("tGlyph").textContent = pretty(c); $("tGlyph").className = "glyph" + ("DH".includes(suitOf(c)) ? " red" : "");
    $("tName").textContent = `${RANK_NAME[rankOf(c)]} of ${SUIT_NAME[suitOf(c)]}${is7aya(c) ? " — el 7aya!" : ""}`;
    $("tNext").textContent = `now: ${pretty(c)}`;
  },
  renderGrid() {
    const g = $("grid40"); if (!g.children.length) {
      for (const c of DECK) {
        const b = document.createElement("button"); b.className = "slot" + ("DH".includes(suitOf(c)) ? " red" : ""); b.dataset.card = c; b.title = pretty(c);
        b.onclick = () => { this.cur = c; this.waitSwap = false; this.stable = 0; this.renderPrompt(); this.renderGrid(); };
        g.appendChild(b);
      }
    }
    for (const b of g.children) {
      const c = b.dataset.card; b.classList.toggle("cur", c === this.cur);
      if (App.deckImgs[c]) { if (!b.firstChild || b.firstChild.tagName !== "IMG" || b.firstChild.src !== App.deckImgs[c]) { b.innerHTML = ""; const im = new Image(); im.src = App.deckImgs[c]; b.appendChild(im); } }
      else b.textContent = pretty(c);
    }
    $("tCount").textContent = `${App.deck.size} / 40 cards`; $("tBar").style.width = `${App.deck.size / 40 * 100}%`;
  },
  async start() {
    if (!App.stream && !(await startCamera())) return;
    this.running = true; $("teachEmpty").hidden = true; $("teachPrompt").hidden = false; this.enter();
  },
  lookAlike(warp) {      // stops the wizard from saving the same card twice under two names
    if (!App.deck.size) return null;
    const rk = cameraReader().matcher.ranked(warp);
    if (!rk.length || rk[0][0] === this.cur || rk[0][1] < 0.96) return null;
    return rk.length > 1 && rk[0][1] - rk[1][1] < 0.03 ? null : rk[0][0];
  },
  save(warp) {
    const c = this.cur; if (!c) return;
    saveDeckCard(c, warp); this.lastSig = signature(warp); this.waitSwap = true; this.stable = 0;
    $("tSavedText").textContent = `Saved ${pretty(c)} ✓`; const s = $("tSaved"); s.classList.remove("go"); void s.offsetWidth; s.classList.add("go");
    window.__teachCount = App.deck.size;
    this.pickNext(DECK.indexOf(c) + 1);
  },
  step() {
    if (!this.running || !camReady()) return;
    const fr = grabCamera(); this.reader.cache = [];
    const r = this.reader.read(fr.canvas, fr.data, fr.w, fr.h);
    const ctx = this.cv.getContext("2d"); fitCanvas(this.cv, fr.w, fr.h); ctx.drawImage(fr.canvas, 0, 0);
    const n = r.found.length; let hint = "";
    this.empty = n ? 0 : this.empty + 1;
    if (this.waitSwap && (this.empty >= 3 || (n === 1 && dot(signature(r.found[0].warp), this.lastSig) < 0.8))) this.waitSwap = false;
    if (n === 1) {
      const f = r.found[0], sig = signature(f.warp);
      this.stable = this.prevSig && dot(sig, this.prevSig) > 0.95 ? this.stable + 1 : 0; this.prevSig = sig;
      poly(ctx, f.quad, COLORS.green, Math.max(3, fr.w / 300));
      if (this.dupWarn && dot(sig, this.dupWarn.sig) > 0.95) { hint = this.dupWarn.msg; this.stable = 0; }
      else if (this.waitSwap) { this.dupWarn = null; hint = "Saved. Now swap in the next card"; this.stable = 0; }
      else if (this.cur) {
        hint = "Hold still…";
        const cx = f.quad.reduce((s, p) => s + p[0], 0) / 4, cy = f.quad.reduce((s, p) => s + p[1], 0) / 4;
        ctx.beginPath(); ctx.arc(cx, cy, fr.w / 25, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * Math.min(1, this.stable / 10));
        ctx.lineWidth = fr.w / 90; ctx.strokeStyle = COLORS.gold; ctx.stroke();
        if (this.stable >= 10) {
          const dup = this.lookAlike(f.warp);
          if (dup) { this.dupWarn = { sig, msg: `That's ${pretty(dup)}, already taught. Show ${pretty(this.cur)} (or press Save now)` }; hint = this.dupWarn.msg; this.stable = 0; }
          else this.save(f.warp);
        }
      }
    } else {
      this.stable = 0; this.prevSig = null;
      for (const f of r.found) poly(ctx, f.quad, COLORS.orange, Math.max(3, fr.w / 300));
      hint = !this.cur ? "" : n ? `${n} cards seen. Show ONE card at a time` : r.rejects.length ? r.rejects[0].reason : "No card found. Put it on the table under the camera";
    }
    for (const rj of r.rejects) { const [x0, y0, x1, y1] = rj.box; ctx.strokeStyle = COLORS.red; ctx.lineWidth = 2; ctx.strokeRect(x0, y0, x1 - x0, y1 - y0); }
    $("tHint").textContent = hint;
    this.single = n === 1 ? r.found[0].warp : null;
  },
};
$("teachStart").onclick = () => teach.start();
$("tSave").onclick = () => { if (teach.single) teach.save(teach.single); else toast("Show exactly one card first."); };
$("tSkip").onclick = () => teach.cur && teach.pickNext(DECK.indexOf(teach.cur) + 1);
$("tBack").onclick = () => { const i = DECK.indexOf(teach.cur ?? DECK[0]); teach.cur = DECK[(i + 39) % 40]; teach.waitSwap = false; teach.renderPrompt(); teach.renderGrid(); };
$("tClear").onclick = () => {
  const b = $("tClear");
  if (!b.dataset.armed) { b.dataset.armed = 1; b.textContent = "Sure? Click again"; setTimeout(() => { delete b.dataset.armed; b.textContent = "Clear deck"; }, 3000); return; }
  delete b.dataset.armed; b.textContent = "Clear deck";
  App.deck = new Map(); App.deckImgs = {}; App.deckVersion++; store.set("deck", {}); teach.cur = null; teach.pickNext(); teach.renderGrid();
};
$("tExport").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify({ app: "chkoun-rbe7", version: 1, cards: App.deckImgs })], { type: "application/json" }));
  a.download = "my-chkobba-deck.json"; a.click();
};
$("tImport").onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try { const j = JSON.parse(await f.text()); await loadDeck(j.cards || j); store.set("deck", App.deckImgs); teach.pickNext(); toast(`Imported ${App.deck.size} cards.`); }
  catch { toast("That file isn't a deck export."); }
};

// ---------------------------------------------------------------- CHECK
const check = {
  cv: $("checkCanvas"), running: false, photo: null,
  enter() { this.syncThr(); },
  async start() {
    if (!App.deck.size) { toast("Teach your deck first (step 1)."); show("teach"); return; }
    if (!App.stream && !(await startCamera())) return;
    this.photo = null; this.running = true; $("checkEmpty").hidden = true;
  },
  async loadPhoto(file) {
    if (!App.deck.size) { toast("Teach your deck first (step 1)."); show("teach"); return; }
    const img = new Image(); img.src = URL.createObjectURL(file); await img.decode();
    const w = Math.min(1600, img.naturalWidth), h = Math.round(img.naturalHeight * w / img.naturalWidth);
    const c = document.createElement("canvas"); c.width = w; c.height = h; const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(img, 0, 0, w, h);
    this.photo = { canvas: c, data: x.getImageData(0, 0, w, h).data, w, h }; this.running = true; $("checkEmpty").hidden = true; this.dirty = true;
  },
  syncThr() { $("thrAuto").checked = FINDER.threshold == null; $("thr").disabled = FINDER.threshold == null; if (FINDER.threshold != null) $("thr").value = FINDER.threshold; },
  step() {
    if (!this.running) return;
    let fr;
    if (this.photo) { if (!this.dirty) return; this.dirty = false; fr = this.photo; }
    else { if (!camReady()) return; fr = grabCamera(); }
    const reader = cameraReader();
    const r = reader.read(fr.canvas, fr.data, fr.w, fr.h, new Set(), { withMask: true });
    const ctx = this.cv.getContext("2d"); fitCanvas(this.cv, fr.w, fr.h); ctx.drawImage(fr.canvas, 0, 0);
    const lw = Math.max(3, fr.w / 300), fs = Math.round(Math.max(13, fr.w / 60));
    let ok = 0, unsure = 0;
    for (const f of r.found) {
      const rk = f.ranked;
      if (!rk.length) { poly(ctx, f.quad, COLORS.red, lw); const [x, y] = topOf(f.quad); tag(ctx, "?? not in your deck", x, y, COLORS.red, "#fff", fs); continue; }
      const margin = rk[0][1] - (rk[1] ? rk[1][1] : 0), good = margin > 0.01 && rk[0][1] > 0.7;
      good ? ok++ : unsure++;
      const col = good ? COLORS.green : COLORS.orange;
      poly(ctx, f.quad, col, lw);
      const [x, y] = topOf(f.quad);
      tag(ctx, `${pretty(rk[0][0])} ${rk[0][1].toFixed(2)}${good || !rk[1] ? "" : ` (or ${pretty(rk[1][0])}?)`}`, x, y, col, "#111", fs);
    }
    for (const rj of r.rejects) {
      const [x0, y0, x1, y1] = rj.box; ctx.strokeStyle = COLORS.red; ctx.lineWidth = lw; ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
      tag(ctx, rj.reason, x0, y0 - 4, COLORS.red, "#fff", Math.round(fs * 0.8));
    }
    // mask thumbnail
    const m = r.mask, tw = Math.round(fr.w / 5), th = Math.round(fr.h / 5);
    const mc = document.createElement("canvas"); mc.width = m.w; mc.height = m.h; const mx = mc.getContext("2d"), id = mx.createImageData(m.w, m.h);
    for (let i = 0; i < m.data.length; i++) { const v = m.data[i] ? 255 : 0; id.data[i * 4] = id.data[i * 4 + 1] = id.data[i * 4 + 2] = v; id.data[i * 4 + 3] = 255; }
    mx.putImageData(id, 0, 0); ctx.drawImage(mc, 10, fr.h - th - 10, tw, th); ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.strokeRect(10, fr.h - th - 10, tw, th);
    $("cOk").textContent = ok; $("cUnsure").textContent = unsure; $("cBad").textContent = r.rejects.length;
    if (FINDER.threshold == null) $("thr").value = r.threshold;
    window.__check = { ok, unsure, bad: r.rejects.length, cards: r.found.map(f => f.ranked[0] && f.ranked[0][0]) };
  },
};
$("checkStart").onclick = () => check.start();
$("checkPhoto").onchange = e => e.target.files[0] && check.loadPhoto(e.target.files[0]);
$("thrAuto").onchange = e => { FINDER.threshold = e.target.checked ? null : +$("thr").value; store.set("threshold", FINDER.threshold); check.syncThr(); check.dirty = true; };
$("thr").oninput = e => { FINDER.threshold = +e.target.value; store.set("threshold", FINDER.threshold); check.dirty = true; };

// ---------------------------------------------------------------- main loop + keys
function loop() {
  try {
    if (App.view === "play") play.step();
    else if (App.view === "teach") teach.step();
    else if (App.view === "check") check.step();
  } catch (e) { console.error(e); }
  requestAnimationFrame(loop);
}
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  const k = e.key.toLowerCase();
  if (App.view === "play" && "eupn".includes(k) && k.length === 1) { play.key(k); e.preventDefault(); }
  if (App.view === "teach" && k === " ") { $("tSave").click(); e.preventDefault(); }
});

// ---------------------------------------------------------------- boot
(async function boot() {
  for (const t of [0, 1]) { const n = store.get("name" + t, null); if (n) $("name" + t).value = n; }
  $("optVoice").checked = store.get("voice", false);
  await loadDeck(store.get("deck", {}));
  teach.pickNext();
  $("playHint").textContent = App.deck.size >= 40 ? `Your deck is ready (${App.deck.size} cards).`
    : App.deck.size ? `${App.deck.size}/40 cards taught. Finish teaching in step 1.` : "First time? Teach it your deck (step 1). It takes 3 minutes.";
  if (TEST === "demo") {                    // headless test: run the demo as fast as possible
    show("play"); play.start("demo");
    const s = App.session; const maxRounds = +(params.get("rounds") || 99);
    const tick = () => {
      for (let i = 0; i < 40 && App.session; i++) { play.step(); if (s.game.roundNo >= maxRounds && !s.game.roundActive && !s.finished) { s.finished = true; window.__result = { referee: s.game.scores, truth: s.demo.truth.scores, rounds: s.game.roundNo, partial: true }; } }
      if (!s.finished) setTimeout(tick, 0);
    };
    tick(); return;
  }
  if (TEST === "teach") { show("teach"); teach.start(); }
  requestAnimationFrame(loop);
})();
