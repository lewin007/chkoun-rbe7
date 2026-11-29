<div align="center">

# 🃏 Chkoun Rbe7? — شكون ربح؟

**A computer-vision referee for Tunisian Chkobba.**
Put a camera (or your phone) over the café table: it reads every card, follows every move,
counts the *karta*, *dinari*, *7aya* and *bermila*, spots every **chkobba**, and roasts the loser in Tounsi.

<img src="docs/demo.gif" width="680" alt="the referee following a game">

**No AI training, no GPU, no dataset.** Show it your own deck once (3 minutes) and play.

</div>

---

## 🌐 Web version: nothing to install

The whole referee also runs **in the browser**: `docs/index.html`, one self-contained file (≈100 KB, no libraries, nothing uploaded anywhere).

1. Push this repo to GitHub → **Settings → Pages → Deploy from branch `main`, folder `/docs`**.
2. Open `https://<you>.github.io/chkoun-rbe7/` **on your phone**, prop the phone above the table.
3. **Teach → Check → Play**, same as below. The deck is saved in the phone's browser; *Export* moves it to another device.

> The camera needs https (GitHub Pages) or `localhost`. Opening the file directly works for the demo and the photo test.
> Edit the sources in `web/src/`, then run `python web/build.py` to rebuild `docs/index.html`. Engine tests: `node web/test/engine.test.js`.

## Setup in 3 steps (Python version)

You need Python 3.9 or newer and a webcam or a phone.

```bash
git clone https://github.com/<you>/chkoun-rbe7
cd chkoun-rbe7
pip install -e .
```

### 1. Teach it your deck (one time, ~3 minutes)

```bash
python -m chkobba teach
```

The screen asks for each card in turn: *"Show: 7 of DIAMONDS (dinari) - el 7aya!"*.
Put that card **alone** under the camera, and it saves automatically after half a second. Swap in the next card and repeat 40 times.
If you quit halfway, run the same command again and it picks up where you stopped.

> Because it learns **your** cards, it works with any deck: Tunisian-printed, French, worn-out café cards.

### 2. Check it reads them

```bash
python -m chkobba check
```

Spread a few cards on the table. Each one should get a **green** label.
**Orange** means unsure, and **red** comes with the reason written on screen (for example "cards touching").

<img src="docs/check.png" width="560" alt="check mode">

### 3. Play

```bash
python -m chkobba play --names "Am Salah" "Khalti Fatma"
```

Deal 4 cards on the table and the round starts by itself. Then play normally, with one house rule:

> 📌 **Put your card down for one second before you sweep.** That's how the referee knows which card took what.

| Key | When |
|---|---|
| `E` | all cards are played → end the round, count the points |
| `U` | undo the last move |
| `P` | the referee got the turn wrong → next player |
| `N` | start a new round with the cards on the table now |
| `Q` | quit |

Options: `--target 21` (play to 21), `--tts` (speak the trash talk, needs `pip install pyttsx3`),
`--record game.mp4`, `--strict` (a missed capture is a foul, not just a taunt), 4 players: give 4 `--names`.

---

## Camera tips (this is 90% of success)

| ✅ Do | ❌ Avoid |
|---|---|
| Camera **above** the table, looking down | filming from the side |
| A **dark or green** tablecloth | a white table: cards disappear |
| Cards big enough on screen (at least the size of your thumb) | camera too high, cards tiny |
| Even light (ceiling lamp, daylight) | a lamp reflecting on the cards |
| Cards spread out, not touching | cards overlapping on the table |

**Phone as camera** (often better than a laptop webcam):
- *Android*: install **IP Webcam**, press "Start server", then
  `python -m chkobba play --source http://192.168.1.20:8080/video` (use the address the app shows).
- *DroidCam / Iriun / Camo* (Android & iPhone): they show up as a normal webcam, so use `--source 1` (or 2).
- Phone holder: clamp it to a desk lamp, or lay a ruler across two stacks of books.

Use the same `--source` for `teach`, `check` and `play`.

## Try it without a camera

```bash
python -m chkobba demo          # watch a simulated game with the full HUD
python -m chkobba sim           # two bots play in the terminal, with commentary
python -m chkobba bench         # robustness numbers (see below)
pytest -m "not slow"            # quick tests (~25 s);  pytest  runs everything (~3 min)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `cannot open camera` | try `--source 1`, or close other apps using the camera (Zoom, Teams…) |
| check shows "too big" / "not a rectangle" | cards are touching, or the table is too light. Use a darker cloth |
| check finds nothing | press `-` / `+` in check to change the threshold (it's saved), `A` = automatic |
| a card is orange / mixed up with another | move the camera closer, add light, re-teach it: `teach --redo` |
| the referee missed a move | press `U` to undo, or `P` to fix whose turn it is |

---

## How it works

```mermaid
flowchart LR
    A[camera frame] --> B[find bright rectangles<br/>Otsu + contours]
    B --> C[flatten each card<br/>perspective warp]
    C --> D[compare with YOUR 40 cards<br/>shape + corner index + colour]
    D --> E[TableTracker<br/>vote over 15 frames]
    E -->|table changed| F[Referee<br/>what move was that?]
    F --> G[Game engine<br/>rules + scoring]
    G --> H[HUD + Tounsi commentary]
```

**Card recognition (no training):** each card is found as a bright rectangle on the darker table,
flattened to 200×300 px and compared with the photos taken during `teach`. It checks both
orientations, the whole card and the rank+suit corner (shift-tolerant matching), and the colours.
Cards that are already captured can't be on the table, so that is used to settle look-alikes.
It handles cards touching at a corner and runs at about 25 fps on a laptop CPU.

**Move inference:** the camera only sees *what is on the table*, so moves come from the differences between stable states:

| Table change | Meaning |
|---|---|
| one card appears | it's *pending*: will it capture? |
| that card + others disappear | it captured them (legality checked) |
| another card appears | the previous card was just dropped |
| cards vanish without the card being shown | captured by a hidden card; the value is inferred from the sum |
| table empty after a capture | **CHKOBBA!** |

**Tested without a real table:** synthetic camera photos with rotation, perspective, lamp gradients,
blur and JPEG noise. They're used for unit tests, and also to replay whole rounds through the real
`teach` → `play` code with a fake camera and simulated key presses. The final score has to match the truth.

```
python -m chkobba bench            # detector misses some frames: referee still right
 missed detections | games scored exactly right
              10% | 60/60  ████████████████████
              20% | 60/60  ████████████████████
python -m chkobba bench --camera   # full rounds from synthetic camera video
5/5 rounds scored exactly right from camera images
```

## Rules implemented

| Point | Rule |
|---|---|
| **Karta** | most cards (more than 20 of 40) |
| **Dinari** | most diamonds (more than 5 of 10) |
| **7aya** | the seven of diamonds |
| **Bermila** | most sevens; if tied, most sixes |
| **Chkobba** | +1 each time you clear the table, except with the very last card |

Capture one card of the same value, **or** several adding up to it (K=10, Q=9, J=8).
A single card of the same value has priority over a combination. Leftovers go to the last player who captured.
House rules differ between cafés: see `Game(target=..., strict_capture=..., last_card_chkobba_counts=...)`.

## Project layout

```
chkobba/
  __main__.py     teach / check / play / demo / sim / bench
  teach.py        deck-teaching wizard
  check.py        live diagnostics
  app.py          the referee app (play)
  cards.py rules.py scoring.py game.py   the game
  referee.py      vision -> moves (TableTracker + Referee)
  commentator.py  Tounsi trash talk
  vision/
    classic.py    no-training detector (find, flatten, match)
    camera.py     webcam / phone URL / video / photo
    overlay.py    HUD
    synth.py      synthetic camera photos for testing
    detector.py   optional YOLO backend (TRAINING.md)
tests/
```

## Roadmap

- [ ] Hand tracking (MediaPipe) to know *who* swept
- [ ] Phone-only version (the camera and referee both on the phone)
- [ ] Dialect packs: Sfaxi, Sousse, Djerba commentary
- [ ] Rami mode

## Contributing

PRs welcome, especially **spicier commentary lines** in `commentator.py`
(family-friendly, grandma might be at the table), and house-rule variants.

## License

MIT. Yezzi m'el 7ke, ijew nal3bou.
