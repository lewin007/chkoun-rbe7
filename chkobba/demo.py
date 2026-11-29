"""Full vision pipeline on a simulated table — no webcam, no trained model.

Bots play; their moves are drawn as cards on a felt table; a fake detector
reports those cards with realistic noise (missed frames, hands covering
cards); the real TableTracker + Referee + HUD do the rest.

    python -m chkobba.demo --out demo.mp4
    python -m chkobba.demo --gif docs/demo.gif --max-moves 14
    python -m chkobba.demo --show            # live window
"""
from __future__ import annotations

import argparse
import random
from typing import Dict, List, Tuple

import cv2
import numpy as np

from .cards import Card
from .commentator import Commentator
from .game import Game
from .referee import Referee, TableTracker
from .sim import simulate
from .vision.detector import Detection
from .vision.overlay import draw_hud, flash_for
from .vision.render import CARD_H, CARD_W, draw_card, felt

W, H = 960, 600
COLS, ROWS = 6, 2
X0, Y0, GAP = 150, 140, 22
SLOTS = [(X0 + c * (CARD_W + GAP), Y0 + r * (CARD_H + 40)) for r in range(ROWS) for c in range(COLS)]
ROI = (X0 - 20, Y0 - 20, COLS * (CARD_W + GAP) + 20, ROWS * (CARD_H + 40) + 10)


class FakeTable:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.pos: Dict[Card, Tuple[int, int]] = {}
        self.slot: Dict[Card, Tuple[int, int]] = {}
        self.bg = felt(W, H, seed=rng.randrange(1000))

    def place(self, card: Card):
        used = set(self.slot.values())
        free = [s for s in SLOTS if s not in used]
        x, y = free[0] if free else (self.rng.randrange(X0, X0 + 500), self.rng.randrange(Y0, Y0 + 200))
        self.slot[card] = (x, y)
        self.pos[card] = (x + self.rng.randint(-6, 6), y + self.rng.randint(-6, 6))

    def remove(self, cards):
        for c in cards:
            self.pos.pop(c, None)
            self.slot.pop(c, None)

    def frame(self, noise: float, hand_over=None):
        img = self.bg.copy()
        dets: List[Detection] = []
        for card, (x, y) in self.pos.items():
            box = draw_card(img, card, x, y)
            covered = hand_over is not None and hand_over == card
            if not covered and self.rng.random() > noise:
                dets.append(Detection(card, box, round(self.rng.uniform(0.82, 0.99), 2)))
        if hand_over is not None and hand_over in self.pos:
            x, y = self.pos[hand_over]
            cv2.ellipse(img, (x + CARD_W // 2, y + CARD_H // 2 + 20), (70, 55), 15, 0, 360,
                        (120, 160, 215), -1, cv2.LINE_AA)   # a very cartoon hand
        return img, dets


def save_gif(path, frames, fps):
    """Shared palette + frame diffs keeps the GIF README-sized."""
    from PIL import Image
    imgs = [Image.fromarray(f) for f in frames]
    import numpy as np
    sample = np.concatenate([frames[i] for i in range(0, len(frames), max(1, len(frames) // 12))], axis=0)
    palette = Image.fromarray(sample).quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    imgs = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in imgs]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=int(1000 / fps),
                 loop=0, optimize=True, disposal=1)


def run(out=None, gif=None, show=False, seed=4, max_moves=None, fps=15, hold_frames=30, gif_scale=0.7):
    rng = random.Random(seed)
    game = Game(2, 11, names=["Am Salah", "Khalti Fatma"])
    ref = Referee(game)
    tracker = TableTracker()
    mc = Commentator(game, seed=seed)
    table = FakeTable(rng)

    writer = None
    if out:
        writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    gif_frames = []
    banner, banner_ttl = "Ahla w sahla! Deal 4 cards, the referee is watching.  (Welcome!)", 40
    moves = 0
    flash, flash_ttl = None, 0

    def emit(n, hand_over=None):
        nonlocal banner, banner_ttl, flash, flash_ttl
        for i in range(n):
            ho = hand_over if i < n // 3 else None
            img, dets = table.frame(noise=0.08, hand_over=ho)
            state = tracker.update(d.card for d in dets)
            if state is not None:
                events = ref.on_table_state(state)
                for e in events:
                    print(" ", e)
                line = mc.react_many(events)
                if line:
                    banner, banner_ttl = line, 45
                if flash_for(events):
                    flash, flash_ttl = flash_for(events), 18
            if banner_ttl <= 0:
                banner = None
            banner_ttl -= 1
            flash_ttl -= 1
            draw_hud(img, game, dets, ref.pending, banner, ROI, ref.status(),
                     flash if flash_ttl > 0 else None)
            if writer:
                writer.write(img)
            if gif is not None and i % 2 == 0:
                small = cv2.resize(img, None, fx=gif_scale, fy=gif_scale, interpolation=cv2.INTER_AREA)
                gif_frames.append(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
            if show:
                cv2.imshow("chkoun rbe7 — demo", img)
                if cv2.waitKey(1000 // fps) & 0xFF == ord("q"):
                    raise KeyboardInterrupt

    try:
        for action in simulate(2, 11, seed):
            if action[0] == "start":
                for c in action[1]:
                    table.place(c)
                emit(hold_frames + 10)
            elif action[0] == "move":
                _, p, card, taken = action
                table.place(card)
                emit(hold_frames, hand_over=card)
                if taken:
                    table.remove((card, *taken))
                    emit(hold_frames)
                moves += 1
                if max_moves and moves >= max_moves:
                    emit(30)
                    break
            else:
                events = ref.end_round(tracker.voted())
                for e in events:
                    print(" ", e)
                    if e.kind == "round_end":
                        for t, b in e.data["breakdown"].items():
                            print(f"     {game.team_name(t):<14} {b}")
                line = mc.react_many(events) if game.over else None
                banner = line or f"Round over! {game.score_line()}"
                banner_ttl = 60
                table.remove(list(table.pos))
                tracker.reset()
                emit(40)
    except KeyboardInterrupt:
        pass
    finally:
        if writer:
            writer.release()
        if show:
            cv2.destroyAllWindows()
    if gif is not None and gif_frames:
        save_gif(gif, gif_frames, fps / 2)
    print("\nFinal:", game.score_line())
    return game


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="write an .mp4")
    ap.add_argument("--gif", help="write a .gif (use with --max-moves to keep it small)")
    ap.add_argument("--show", action="store_true", help="open a window")
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--max-moves", type=int)
    args = ap.parse_args(argv)
    if not (args.out or args.gif or args.show):
        args.out = "demo.mp4"
    run(args.out, args.gif, args.show, args.seed, args.max_moves)


if __name__ == "__main__":
    main()
