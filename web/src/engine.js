/* ============================================================
   Chkobba engine: cards, rules, scoring, game, tracker, referee,
   commentator, bots.  (Port of the Python package.)
   ============================================================ */
"use strict";

// ---------------------------------------------------------------- RNG
function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
class RNG {
  constructor(seed) { this.r = mulberry32(seed >>> 0); }
  random() { return this.r(); }
  uniform(a, b) { return a + (b - a) * this.r(); }
  int(a, b) { return a + Math.floor(this.r() * (b - a + 1)); }
  choice(arr) { return arr[Math.floor(this.r() * arr.length)]; }
  shuffle(a) { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(this.r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
}

// ---------------------------------------------------------------- cards
// Tunisian deck: French deck without 8, 9, 10 -> 40 cards. Labels like "7D".
const RANKS = ["A", "2", "3", "4", "5", "6", "7", "J", "Q", "K"];
const RANK_VALUE = { A: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, J: 8, Q: 9, K: 10 };
const VALUE_RANK = Object.fromEntries(Object.entries(RANK_VALUE).map(([r, v]) => [v, r]));
const SUITS = ["D", "H", "C", "S"];
const SUIT_SYM = { D: "♦\uFE0E", H: "♥\uFE0E", C: "♣\uFE0E", S: "♠\uFE0E", "?": "?" };   // \uFE0E: text glyph, not emoji
const DECK = SUITS.flatMap(s => RANKS.map(r => r + s));

const rankOf = c => c.slice(0, -1);
const suitOf = c => c.slice(-1);
const valueOf = c => RANK_VALUE[rankOf(c)];
const isDinari = c => suitOf(c) === "D";
const is7aya = c => c === "7D";
const pretty = c => rankOf(c) + SUIT_SYM[suitOf(c)];
const sortCards = cs => [...cs].sort((a, b) => valueOf(a) - valueOf(b) || suitOf(a).localeCompare(suitOf(b)));
const cardsStr = cs => (cs.length ? sortCards(cs).map(pretty).join(" ") : "—");
const setKey = cs => [...cs].sort().join(",");

// ---------------------------------------------------------------- rules
function captureOptions(card, table) {
  const t = sortCards(table), v = valueOf(card);
  const singles = t.filter(x => valueOf(x) === v).map(x => [x]);
  if (singles.length) return singles;           // single card of same value has priority
  const out = [], n = t.length;
  for (let m = 1; m < (1 << n); m++) {
    let cnt = 0, sum = 0; const sub = [];
    for (let i = 0; i < n; i++) if (m & (1 << i)) { cnt++; sum += valueOf(t[i]); sub.push(t[i]); }
    if (cnt >= 2 && sum === v) out.push(sub);
  }
  return out;
}
function checkCapture(card, table, taken) {
  if (!taken.length) return [true, ""];
  const missing = taken.filter(c => !table.includes(c));
  if (missing.length) return [false, `took cards that were not on the table: ${cardsStr(missing)}`];
  const total = taken.reduce((s, c) => s + valueOf(c), 0);
  if (taken.length === 1) return total === valueOf(card) ? [true, ""] : [false, `${pretty(card)} cannot take ${pretty(taken[0])}`];
  if (table.some(t => valueOf(t) === valueOf(card))) return [false, `a single ${rankOf(card)} was on the table, it had priority`];
  if (total !== valueOf(card)) return [false, `cards add up to ${total}, not ${valueOf(card)}`];
  return [true, ""];
}
function bestCapture(card, table) {
  const opts = captureOptions(card, table);
  if (!opts.length) return [];
  const score = o => [o.length === table.length ? 1 : 0, o.some(is7aya) ? 1 : 0, o.filter(isDinari).length,
    o.filter(c => rankOf(c) === "7").length, o.length];
  return opts.reduce((best, o) => {
    const a = score(o), b = score(best);
    for (let i = 0; i < a.length; i++) { if (a[i] !== b[i]) return a[i] > b[i] ? o : best; }
    return best;
  });
}

// ---------------------------------------------------------------- scoring
function scoreRound(piles, chkobbas) {
  const out = [0, 1].map(t => ({ karta: 0, dinari: 0, "7aya": 0, bermila: 0, chkobba: chkobbas[t] }));
  const winner = (a, b) => (a > b ? 0 : b > a ? 1 : null);
  let w = winner(piles[0].length, piles[1].length); if (w !== null) out[w].karta = 1;
  const cnt = (t, f) => piles[t].filter(f).length;
  w = winner(cnt(0, isDinari), cnt(1, isDinari)); if (w !== null) out[w].dinari = 1;
  for (const t of [0, 1]) if (piles[t].some(is7aya)) out[t]["7aya"] = 1;
  const r = x => c => rankOf(c) === x;
  w = winner(cnt(0, r("7")), cnt(1, r("7")));
  if (w === null) w = winner(cnt(0, r("6")), cnt(1, r("6")));
  if (w !== null) out[w].bermila = 1;
  for (const o of out) o.total = o.karta + o.dinari + o["7aya"] + o.bermila + o.chkobba;
  return out;
}

// ---------------------------------------------------------------- game
const E = (kind, o = {}) => ({ kind, player: null, card: null, taken: [], detail: "", data: {}, ...o });
function evStr(e, names) {
  const who = e.player !== null && e.player !== undefined ? (names ? names[e.player] : `P${e.player + 1}`) + " " : "";
  let s = `${who}`;
  if (e.card) s += pretty(e.card) + " ";
  if (e.taken && e.taken.length) s += `takes ${cardsStr(e.taken)} `;
  if (e.detail) s += `— ${e.detail}`;
  return s.trim();
}

const GAME_STATE = ["table", "piles", "chkobbas", "lastCapturer", "lastChkobbaTeam", "currentPlayer",
  "roundActive", "scores", "roundNo", "firstPlayer", "over"];

class Game {
  constructor({ nPlayers = 2, target = 11, strict = false, lastCardChkobbaCounts = false, names = null } = {}) {
    this.n = nPlayers; this.target = target; this.strict = strict; this.lastCardCounts = lastCardChkobbaCounts;
    this.names = names || Array.from({ length: nPlayers }, (_, i) => `Player ${i + 1}`);
    this.scores = [0, 0]; this.roundNo = 0; this.firstPlayer = 0; this.over = false; this.history = [];
    this._reset(); this.roundActive = false;
  }
  teamOf(p) { return p % 2; }
  teamName(t) { return this.n === 2 ? this.names[t] : `${this.names[t]} & ${this.names[t + 2]}`; }
  _reset() {
    this.table = []; this.piles = [[], []]; this.chkobbas = [0, 0]; this.lastCapturer = null;
    this.lastChkobbaTeam = null; this.currentPlayer = this.firstPlayer; this.roundActive = true;
  }
  _snap() {
    const s = {}; for (const k of GAME_STATE) s[k] = this[k];
    this.history.push(JSON.stringify(s)); if (this.history.length > 60) this.history.shift();
  }
  undo() { if (!this.history.length) return false; Object.assign(this, JSON.parse(this.history.pop())); return true; }
  get captured() { return new Set(this.roundActive ? [...this.piles[0], ...this.piles[1]] : []); }

  startRound(cards) {
    this._snap(); this._reset(); this.roundNo++; this.table = [...cards];
    return [E("round_start", { detail: `round ${this.roundNo}: table ${cardsStr(this.table)}` })];
  }
  play(card, taken = [], player = null) {
    if (!this.roundActive) return [E("info", { detail: "no round in progress" })];
    this._snap();
    if (player === null || player === undefined) player = this.currentPlayer;
    const team = this.teamOf(player), ev = [], before = [...this.table];
    taken = sortCards(taken);
    this.lastChkobbaTeam = null;
    if (taken.length) {
      const [ok, why] = checkCapture(card, before, taken);
      if (!ok) ev.push(E("foul", { player, card, taken, detail: why }));
      this.table = this.table.filter(c => !taken.includes(c));
      this.piles[team].push(card, ...taken); this.lastCapturer = team;
      let e = E("capture", { player, card, taken });
      if (!this.table.length) { this.chkobbas[team]++; this.lastChkobbaTeam = team; e = E("chkobba", { player, card, taken, data: { team } }); }
      ev.push(e);
      if ([card, ...taken].some(is7aya)) ev.push(E("7aya", { player, card, taken }));
    } else {
      const poss = bestCapture(card, before);
      this.table.push(card); ev.push(E("drop", { player, card }));
      if (poss.length) {
        const clears = poss.length === before.length;
        ev.push(E(this.strict ? "foul" : "missed", { player, card, taken: poss,
          detail: clears ? "could have made a CHKOBBA" : `could have taken ${cardsStr(poss)}`, data: { chkobba: clears } }));
      }
    }
    this.currentPlayer = (player + 1) % this.n;
    return ev;
  }
  endRound() {
    if (!this.roundActive) return [];
    this._snap(); const ev = [];
    if (this.lastChkobbaTeam !== null && !this.lastCardCounts) {   // chkobba with the last card doesn't count
      this.chkobbas[this.lastChkobbaTeam]--; ev.push(E("info", { detail: "last-card chkobba doesn't count" }));
    }
    if (this.table.length && this.lastCapturer !== null) {
      this.piles[this.lastCapturer].push(...this.table);
      ev.push(E("info", { detail: `${this.teamName(this.lastCapturer)} sweeps the leftovers ${cardsStr(this.table)}` }));
      this.table = [];
    }
    const b = scoreRound(this.piles, this.chkobbas);
    this.scores = [this.scores[0] + b[0].total, this.scores[1] + b[1].total];
    this.roundActive = false; this.firstPlayer = (this.firstPlayer + 1) % this.n;
    ev.push(E("round_end", { detail: this.scoreLine(), data: { breakdown: b } }));
    const [a, c] = this.scores;
    if (Math.max(a, c) >= this.target && a !== c) {
      this.over = true; const winner = a > c ? 0 : 1;
      ev.push(E("game_end", { detail: `${this.teamName(winner)} wins ${Math.max(a, c)}-${Math.min(a, c)}`, data: { winner, loser: 1 - winner } }));
    }
    return ev;
  }
  scoreLine() { return `${this.teamName(0)} ${this.scores[0]} – ${this.scores[1]} ${this.teamName(1)}`; }
}

// ---------------------------------------------------------------- tracker + referee
class TableTracker {
  // a card is "on the table" if seen in >= minRatio of the last `window` frames;
  // a new table state is reported once it holds for `hold` frames
  constructor(window = 15, minRatio = 0.4, hold = 8) { Object.assign(this, { window, minRatio, hold }); this.reset(); }
  reset() { this.frames = []; this.stableKey = null; this.candKey = null; this.count = 0; }
  voted() {
    if (!this.frames.length) return [];
    const counts = new Map();
    for (const f of this.frames) for (const c of f) counts.set(c, (counts.get(c) || 0) + 1);
    const need = this.minRatio * this.frames.length;
    return [...counts].filter(([, n]) => n >= need).map(([c]) => c).sort();
  }
  update(cards) {
    this.frames.push([...cards]); if (this.frames.length > this.window) this.frames.shift();
    if (this.frames.length < this.window) return null;
    const v = this.voted(), key = setKey(v);
    if (key === this.candKey) this.count++; else { this.candKey = key; this.count = 1; }
    if (this.count >= this.hold && key !== this.stableKey) { this.stableKey = key; return v; }
    return null;
  }
}

class Referee {
  // house rule: put your card down before sweeping, so we know which card captured
  constructor(game, initial = 4) { this.game = game; this.initial = initial; this.view = []; this.pending = null; this.pendingPlayer = null; }
  _commit() {
    if (this.pending === null) return [];
    const c = this.pending, p = this.pendingPlayer; this.pending = this.pendingPlayer = null;
    return this.game.play(c, [], p);
  }
  onState(state) {
    const g = this.game, ev = [];
    const vs = new Set(this.view), ss = new Set(state);
    const added = state.filter(c => !vs.has(c)), removed = this.view.filter(c => !ss.has(c));
    if (!g.roundActive) {
      if (!g.over && state.length === this.initial) { ev.push(...g.startRound(state)); this.view = [...state]; }
      return ev;
    }
    if (removed.length) {
      if (this.pending !== null && removed.includes(this.pending)) {
        const taken = removed.filter(c => c !== this.pending), c = this.pending, p = this.pendingPlayer;
        this.pending = this.pendingPlayer = null;
        if (taken.length) ev.push(...g.play(c, taken, p));
        else if (added.length === 1) {            // same spot, different card: the first read was wrong
          this.pending = added[0]; this.pendingPlayer = p; this.view = [...state]; return ev;
        } else ev.push(E("foul", { player: p, card: c, detail: "took the card back!" }));
      } else {
        ev.push(...this._commit());
        ev.push(...this._hidden(removed));
      }
    }
    for (const c of sortCards(added)) { ev.push(...this._commit()); this.pending = c; this.pendingPlayer = g.currentPlayer; }
    this.view = [...state];
    return ev;
  }
  _hidden(taken) {
    const total = taken.reduce((s, c) => s + valueOf(c), 0);
    if (total > 10) return [E("foul", { player: this.game.currentPlayer, taken, detail: `cards worth ${total} vanished — hand over the table?` })];
    const card = VALUE_RANK[total] + "?";
    const ev = this.game.play(card, taken);
    ev.unshift(E("info", { detail: `card not shown — guessed a ${VALUE_RANK[total]} (suit unknown)` }));
    return ev;
  }
  endRound(latest) {
    const ev = [];
    if (latest && latest.length && setKey(latest) !== setKey(this.view)) ev.push(...this.onState(latest));
    ev.push(...this._commit());
    ev.push(...this.game.endRound());
    this.view = [];
    return ev;
  }
  reset() { this.view = []; this.pending = this.pendingPlayer = null; }
}

// ---------------------------------------------------------------- commentary (Tounsi + English)
const LINES = {
  chkobba: [
    ["CHKOBBAAA! El tawla fergha kif jibek akher echhar!", "Chkobba! Table's as empty as your pocket at the end of the month!"],
    ["Chkobba ya m3allem! Nadhafha kif el 7ammam!", "Chkobba, boss! Cleaned it like a hammam!"],
    ["Chkobba! Sajjelha, sajjelha!", "Chkobba! Write it down, write it down!"],
    ["Hedhi chkobba mte3 professionnel!", "Now that's a professional chkobba!"]],
  "7aya": [
    ["El 7aya mchet! Rabbi m3ak.", "The seven of diamonds is gone! God be with you."],
    ["Khtaf el 7aya kif el gattous!", "Snatched the 7 of diamonds like a cat!"]],
  capture: [["Barra kol!", "Go on, eat!"], ["Hezz w ekhou!", "Took it, moving on!"],
    ["Behi, behi...", "Nice, nice..."], ["Yelammem fel karta!", "Hoarding cards!"]],
  drop: [["7att w skot.", "Put it down and kept quiet."], ["Mrigel, stanna chwaya...", "Fine, let's wait a bit..."],
    ["Chbik t5ammem barcha?", "Why are you thinking so hard?"]],
  missed: [["Ya 3ami! Kenet 3andek chkobba w ma rithech!", "Uncle! You had a chkobba and didn't see it!"],
    ["Chouf chouf! Kenet tnajjem takhou!", "Look look! You could have taken it!"],
    ["Ennadhara, ya sidi, ennadhara!", "Glasses, sir, get some glasses!"]],
  foul: [["Chnowa hedha?! Ghalta!", "What is this?! Foul!"], ["La la la, hedhi ma tet7sebch!", "No no no, that doesn't count!"],
    ["Ma t5adha3nich, ana camera!", "Don't try to fool me, I'm a camera!"]],
  round_end: [["Nwalliw n7asbou...", "Let's count..."]],
  game_end: [
    ["{loser}: hedhi mouch lo3btek, emchi l'domino.", "{loser}: this isn't your game, go play dominoes."],
    ["Mabrouk {winner}! W {loser}... ghodwa n3awdou.", "Congrats {winner}! And {loser}... rematch tomorrow."],
    ["{winner} 3ammar el café, {loser} ykhallas!", "{winner} enjoys the coffee, {loser} pays the bill!"]],
};
const PRIORITY = ["game_end", "chkobba", "7aya", "foul", "missed", "capture", "drop", "round_end"];
const FLASHES = { chkobba: "CHKOBBA!", "7aya": "EL 7AYA!", game_end: "GAME!", foul: "GHALTA!" };

class Commentator {
  constructor(game, seed = Date.now()) { this.game = game; this.rng = new RNG(seed); }
  react(events) {
    let e = null;
    for (const k of PRIORITY) { e = events.find(x => x.kind === k); if (e) break; }
    if (!e) return null;
    let pool = LINES[e.kind];
    if (e.kind === "missed" && !e.data.chkobba) pool = pool.slice(1);
    let [tn, en] = this.rng.choice(pool);
    if (e.kind === "game_end") {
      const f = s => s.replace("{winner}", this.game.teamName(e.data.winner)).replace("{loser}", this.game.teamName(e.data.loser));
      tn = f(tn); en = f(en);
    }
    return { tn, en, kind: e.kind };
  }
  static flash(events) {
    for (const k of ["game_end", "chkobba", "7aya", "foul"]) if (events.some(e => e.kind === k)) return FLASHES[k];
    return null;
  }
}

// ---------------------------------------------------------------- bots
function botMove(hand, table, rng, sloppiness = 0.1) {
  const options = [];
  for (const c of hand) {
    const cap = bestCapture(c, table);
    if (cap.length) {
      const clears = cap.length === table.length;
      const val = 10 * clears + 4 * ([c, ...cap].some(is7aya) ? 1 : 0) + cap.filter(isDinari).length +
        cap.filter(x => rankOf(x) === "7").length + 0.3 * cap.length;
      options.push([val, c, cap]);
    }
  }
  if (options.length && rng.random() > sloppiness) {
    const [, c, cap] = options.reduce((a, b) => (b[0] > a[0] ? b : a));
    return [c, cap];
  }
  const key = x => [is7aya(x) ? 1 : 0, rankOf(x) === "7" ? 1 : 0, isDinari(x) ? 1 : 0, valueOf(x)];
  const c = hand.reduce((a, b) => { const ka = key(a), kb = key(b); for (let i = 0; i < 4; i++) if (ka[i] !== kb[i]) return kb[i] < ka[i] ? b : a; return a; });
  return [c, []];
}
function* simulate(seed, nPlayers = 2, target = 11, sloppiness = 0.1, maxRounds = 30) {
  const rng = new RNG(seed), g = new Game({ nPlayers, target });
  while (!g.over && g.roundNo < maxRounds) {
    const deck = rng.shuffle([...DECK]);
    const table = deck.slice(0, 4); let rest = deck.slice(4);
    yield ["start", table]; g.startRound(table);
    while (rest.length) {
      const hands = []; for (let i = 0; i < nPlayers; i++) hands.push(rest.slice(i * 3, i * 3 + 3));
      rest = rest.slice(3 * nPlayers);
      for (let k = 0; k < 3; k++) for (let j = 0; j < nPlayers; j++) {
        const p = g.currentPlayer;
        const [card, taken] = botMove(hands[p], sortCards(g.table), rng, sloppiness);
        hands[p].splice(hands[p].indexOf(card), 1);
        yield ["move", p, card, taken];
        g.play(card, taken, p);
      }
    }
    yield ["end"]; g.endRound();
  }
}
