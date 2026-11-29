"""Step 3: play! Camera over the table, live referee.

    python -m chkobba play --source 0 --names "Am Salah" "Khalti Fatma"

Keys:  E end the round (when all cards are played)   N new round with the cards on the table now
       U undo   P it's the next player's turn (fix the turn)   Q quit
"""
from __future__ import annotations

import argparse
import time

import cv2

from .commentator import Commentator
from .game import Game
from .referee import Referee, TableTracker
from .vision.camera import Source
from .vision.detector import in_roi
from .vision.overlay import draw_hud, flash_for


def make_detector(args):
    if args.weights:
        from .vision.detector import CardDetector
        return CardDetector(args.weights, conf=args.conf), False
    from .vision.classic import ClassicDetector, load_deck
    n = len(load_deck(args.deck))
    if n == 0:
        raise SystemExit(f"No cards taught yet in '{args.deck}/'.\n"
                         f"First run:   python -m chkobba teach --source {args.source}")
    return ClassicDetector(args.deck), True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="camera index (0, 1...), phone stream URL or video file")
    ap.add_argument("--deck", default="my_deck", help="folder made by `python -m chkobba teach`")
    ap.add_argument("--names", nargs="+", help="player names in turn order")
    ap.add_argument("--players", type=int, choices=(2, 4))
    ap.add_argument("--target", type=int, default=11, help="points to win (11 or 21)")
    ap.add_argument("--strict", action="store_true", help="a missed capture is a foul, not just a taunt")
    ap.add_argument("--tts", action="store_true", help="speak the trash talk (pip install pyttsx3)")
    ap.add_argument("--zone", action="store_true", help="draw the table zone first (ignore cards outside it)")
    ap.add_argument("--record", help="save the annotated video to this .mp4")
    ap.add_argument("--weights", help="optional: use a trained YOLO model instead of your taught deck")
    ap.add_argument("--conf", type=float, default=0.5, help="YOLO confidence (only with --weights)")
    args = ap.parse_args(argv)

    names = args.names or ["Player 1", "Player 2"]
    n_players = args.players or (4 if len(names) == 4 else 2)
    names = (names + [f"Player {i + 1}" for i in range(4)])[:n_players]

    detector, classic = make_detector(args)
    cam = Source(args.source)
    frame = cam.read()
    if frame is None:
        raise SystemExit("camera gives no picture")
    roi = None
    if args.zone:
        r = cv2.selectROI("drag a box around the table, then ENTER", frame, showCrosshair=False)
        cv2.destroyAllWindows()
        roi = tuple(int(v) for v in r) if r[2] and r[3] else None

    game = Game(n_players, args.target, strict_capture=args.strict, names=names)
    ref = Referee(game)
    tracker = TableTracker()
    mc = Commentator(game, tts=args.tts)
    writer = None
    if args.record:
        h, w = frame.shape[:2]
        writer = cv2.VideoWriter(args.record, cv2.VideoWriter_fourcc(*"mp4v"), 20, (w, h))

    banner, banner_until = "Ahla w sahla! Deal 4 cards on the table.", time.time() + 5
    flash, flash_until = None, 0.0
    print(__doc__)

    def handle(events):
        nonlocal banner, banner_until, flash, flash_until
        for e in events:
            print(" ", e)
            if e.kind == "round_end":
                for t, b in e.data["breakdown"].items():
                    print(f"     {game.team_name(t):<24} {b}")
        line = mc.react_many(events)
        if line:
            banner, banner_until = line, time.time() + 4
        if flash_for(events):
            flash, flash_until = flash_for(events), time.time() + 1.5

    while True:
        frame = cam.read()
        if frame is None:
            break
        if classic:   # a captured card can't be back on the table: helps with look-alike cards
            captured = {c for pile in game.piles.values() for c in pile} if game.round_active else set()
            dets = detector(frame, exclude=captured)
        else:
            dets = detector(frame)
        dets = [d for d in dets if in_roi(d, roi)]
        state = tracker.update(d.card for d in dets)
        if state is not None:
            handle(ref.on_table_state(state))

        draw_hud(frame, game, dets, ref.pending,
                 banner if time.time() < banner_until else None, roi, ref.status(),
                 flash if time.time() < flash_until else None)
        if writer:
            writer.write(frame)
        cv2.imshow("chkoun rbe7?", frame)

        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        elif k == ord("e"):
            handle(ref.end_round(tracker.voted()))
            tracker.reset()
        elif k == ord("n"):
            ref.view = frozenset()
            ref.pending = None
            game.round_active = False
            handle(ref.on_table_state(tracker.voted()))
        elif k == ord("u"):
            if game.undo():
                ref.pending = None
                ref.view = frozenset(game.table)
                banner, banner_until = "Undo. Haw rja3na.", time.time() + 2
        elif k == ord("p"):
            game.current_player = (game.current_player + 1) % game.n_players

    cam.release()
    if writer:
        writer.release()
    cv2.destroyAllWindows()
    print("Final:", game.score_line())
    return game


if __name__ == "__main__":
    main()
