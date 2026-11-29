// node web/test/engine.test.js  — rules + referee checks for the browser engine
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const ctx = {}; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(__dirname + "/../src/engine.js", "utf8") + "\n;this.X={Game,Referee,TableTracker,simulate,captureOptions,checkCapture,scoreRound,RNG,setKey,DECK};", ctx);
const { Game, Referee, TableTracker, simulate, captureOptions, checkCapture, scoreRound, RNG, DECK } = ctx.X;

assert.strictEqual(DECK.length, 40);
assert.strictEqual(JSON.stringify(captureOptions("5H", ["5D", "2C", "3S"])), JSON.stringify([["5D"]]));                 // single card priority
assert.ok(!checkCapture("5H", ["5D", "2C", "3S"], ["2C", "3S"])[0]);
assert.strictEqual(captureOptions("KH", ["3C", "7S", "4D", "6H"]).length, 2);
let g = new Game(); g.startRound(["2C", "3S", "QD", "AH"]); g.play("6S", ["2C", "3S", "AH"]); g.play("QH", ["QD"]);
assert.strictEqual(g.chkobbas[1], 1); g.endRound(); assert.strictEqual(g.chkobbas[1], 0);       // last-card chkobba
const s = scoreRound([["7D", "7H", "6S"], ["7C", "7S", "6H", "6D"]], [0, 0]);
assert.strictEqual(s[1].bermila, 1);

// whole games through noisy "vision" must give the true score
let ok = 0;
for (let seed = 0; seed < 20; seed++) {
  const truth = new Game(), game = new Game(), ref = new Referee(game), tr = new TableTracker(), rng = new RNG(seed * 77 + 1);
  let table = [];
  const feed = st => { for (let i = 0; i < 30; i++) { const r = tr.update(st.filter(() => rng.random() > 0.15)); if (r) ref.onState(r); } };
  for (const a of simulate(seed)) {
    if (a[0] === "start") { truth.startRound(a[1]); table = [...a[1]]; feed(table); }
    else if (a[0] === "move") {
      const [, p, c, taken] = a; truth.play(c, taken, p); table.push(c); feed(table);
      if (taken.length) { table = table.filter(x => x !== c && !taken.includes(x)); feed(table); }
    } else { truth.endRound(); ref.endRound(tr.voted()); tr.reset(); table = []; }
  }
  if (JSON.stringify(game.scores) === JSON.stringify(truth.scores) && game.over) ok++;
}
assert.strictEqual(ok, 20, `${ok}/20 games scored right`);
console.log("engine tests passed (20/20 noisy games scored exactly right)");
