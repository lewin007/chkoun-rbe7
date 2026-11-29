"""How badly can the detector miss cards before the referee gets the score wrong?

Plays N simulated games, drops each card detection with probability p in every
frame, runs the real tracker + referee and checks the final score against the
ground truth.

    python -m chkobba.bench --games 60
"""
from __future__ import annotations

import argparse
import random

from .game import Game
from .referee import Referee, TableTracker
from .sim import simulate


def run_game(seed: int, miss_rate: float, frames_per_state: int = 30) -> bool:
    truth, g = Game(), Game()
    ref, tr = Referee(g), TableTracker()
    rng = random.Random(seed * 7919 + 1)
    table = set()
    for a in simulate(seed=seed):
        states = []
        if a[0] == "start":
            truth.start_round(a[1])
            table = set(a[1])
            states = [frozenset(table)]
        elif a[0] == "move":
            _, p, c, taken = a
            truth.play(c, taken, p)
            table.add(c)
            states.append(frozenset(table))
            if taken:
                table -= {c, *taken}
                states.append(frozenset(table))
        else:
            truth.end_round()
            ref.end_round(tr.voted())
            tr.reset()
            table = set()
            continue
        for s in states:
            for _ in range(frames_per_state):
                st = tr.update(frozenset(c for c in sorted(s) if rng.random() > miss_rate))
                if st is not None:
                    ref.on_table_state(st)
    return g.scores == truth.scores


def run_camera_game(seed: int, strength: float = 1.0, frames_per_state: int = 26, max_rounds: int = 1):
    """Like run_game, but every frame is a synthetic camera image read by the
    real ClassicDetector (contours + your-deck matching)."""
    from .vision.classic import ClassicDetector, find_cards
    from .vision.synth import CameraTable, single_card_shot
    from .cards import FULL_DECK

    rng = random.Random(seed)
    teach = {c: find_cards(single_card_shot(c, rng))[0].warp for c in FULL_DECK}
    det = ClassicDetector(teach)
    truth, g = Game(), Game()
    ref, tr = Referee(g), TableTracker()
    cam = CameraTable(rng, strength=strength)
    table, rounds = set(), 0
    for a in simulate(seed=seed):
        states = []
        if a[0] == "start":
            truth.start_round(a[1])
            table = set(a[1])
            states = [set(table)]
        elif a[0] == "move":
            _, p, c, taken = a
            truth.play(c, taken, p)
            table.add(c)
            states.append(set(table))
            if taken:
                table -= {c, *taken}
                states.append(set(table))
        else:
            truth.end_round()
            ref.end_round(tr.voted())
            tr.reset()
            rounds += 1
            if rounds >= max_rounds:
                break
            continue
        for s in states:
            cam.set_cards(s)
            for _ in range(frames_per_state):
                captured = {c for pile in g.piles.values() for c in pile}
                seen = det(cam.frame(), exclude=captured)
                st = tr.update(d.card for d in seen)
                if st is not None:
                    ref.on_table_state(st)
    return g.scores == truth.scores, g.scores, truth.scores


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", type=int, default=60)
    ap.add_argument("--rates", type=float, nargs="+", default=[0.0, 0.05, 0.1, 0.2, 0.3])
    ap.add_argument("--camera", action="store_true",
                    help="replay full rounds as synthetic camera video through the no-training detector")
    args = ap.parse_args(argv)
    if args.camera:
        n = min(args.games, 10)
        ok = 0
        for s in range(n):
            good, got, want = run_camera_game(s)
            ok += good
            print(f"round {s + 1}: referee {got}  truth {want}  {'OK' if good else 'MISMATCH'}")
        print(f"{ok}/{n} rounds scored exactly right from camera images")
        return
    print(f"{'missed detections':>18} | games scored exactly right")
    for r in args.rates:
        ok = sum(run_game(s, r) for s in range(args.games))
        print(f"{r:>17.0%} | {ok}/{args.games}  {'█' * round(20 * ok / args.games)}")


if __name__ == "__main__":
    main()
