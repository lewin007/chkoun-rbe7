"""Step 1: show your deck to the camera, one card at a time (about 3 minutes).

    python -m chkobba teach --source 0

Put each card ALONE on the table under the camera. When the card is still for
half a second it's saved automatically and the next card is asked for.
Progress is saved after every card: quit any time and run again to continue.

Keys: SPACE save now   B back one card   S skip   Q quit
"""
from __future__ import annotations

import argparse
import os
import time

import cv2
import numpy as np

from .cards import FULL_DECK, Card
from .vision.camera import Source
from .vision.classic import FinderSettings, DeckMatcher, find_cards, load_deck, save_card
from .vision.overlay import GOLD, GREEN, RED, WHITE, _panel, _text

SUIT_NAMES = {"D": "DIAMONDS (dinari)", "H": "HEARTS", "C": "CLUBS", "S": "SPADES"}
RANK_NAMES = {"A": "Ace", "J": "Jack", "Q": "Queen", "K": "King"}
STABLE_FRAMES = 12


def card_name(c: Card) -> str:
    extra = "  - el 7aya!" if c.is_7aya else ""
    return f"{RANK_NAMES.get(c.rank, c.rank)} of {SUIT_NAMES[c.suit]}{extra}"


def _sim(a: np.ndarray, b: np.ndarray) -> float:
    a = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (50, 75)).astype(np.float32).ravel()
    b = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (50, 75)).astype(np.float32).ravel()
    a -= a.mean()
    b -= b.mean()
    d = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / d) if d else 0.0


def confusable_pairs(deck_folder: str, threshold: float = 0.05):
    """Pairs of your cards the camera could mix up (small score margin)."""
    deck = load_deck(deck_folder)
    if len(deck) < 2:
        return []
    m = DeckMatcher(deck)
    pairs = set()
    for card, warp in deck.items():
        ranked = m.ranked(warp)
        if len(ranked) > 1 and ranked[0][0] == card and ranked[0][1] - ranked[1][1] < threshold:
            pairs.add(tuple(sorted((str(card), str(ranked[1][0])))))
        elif ranked and ranked[0][0] != card:
            pairs.add(tuple(sorted((str(card), str(ranked[0][0])))))
    return sorted(pairs)


def run(source: str, deck: str, redo: bool = False):
    os.makedirs(deck, exist_ok=True)
    cam = Source(source)
    done = set() if redo else set(load_deck(deck))
    todo = [c for c in FULL_DECK if c not in done]
    i = 0
    prev_warp, stable, last_saved, flash_until, flash_txt = None, 0, None, 0.0, ""
    waiting_swap, empty_frames = False, 0   # after a save, wait until the card is changed
    settings = FinderSettings()
    print(f"Teaching {len(todo)} cards into {deck}/  (already have {len(done)})")

    while i < len(todo):
        frame = cam.read()
        if frame is None:
            break
        card = todo[i]
        found = find_cards(frame, settings)
        h, w = frame.shape[:2]
        hint = ""
        empty_frames = empty_frames + 1 if not found else 0
        if waiting_swap and (empty_frames >= 3 or (len(found) == 1 and _sim(found[0].warp, last_saved) < 0.8)):
            waiting_swap = False
        if len(found) == 1:
            fc = found[0]
            cv2.polylines(frame, [fc.quad.astype(np.int32)], True, GREEN, 3, cv2.LINE_AA)
            same_as_prev = prev_warp is not None and _sim(fc.warp, prev_warp) > 0.95
            stable = stable + 1 if same_as_prev else 0
            prev_warp = fc.warp
            if waiting_swap:
                hint = "now swap in the next card"
                stable = 0
            else:
                hint = "hold still..." if stable < STABLE_FRAMES else ""
                # progress ring
                cx, cy = int(fc.quad[:, 0].mean()), int(fc.quad[:, 1].mean())
                cv2.ellipse(frame, (cx, cy), (40, 40), -90, 0, 360 * min(1, stable / STABLE_FRAMES), GOLD, 6)
        else:
            stable, prev_warp = 0, None
            hint = "no card found - put it on the table under the camera" if not found else \
                f"{len(found)} cards seen - show ONE card at a time"

        key = cv2.waitKey(1) & 0xFF
        save_now = (len(found) == 1 and stable >= STABLE_FRAMES) or (key == ord(" ") and len(found) == 1)
        if save_now:
            save_card(deck, card, found[0].warp)
            last_saved = found[0].warp
            waiting_swap = True
            flash_txt, flash_until = f"saved {card.label}  OK", time.time() + 0.8
            print(f"  [{len(done) + i + 1:2d}/40] {card_name(card)}")
            i += 1
            stable = 0
            continue
        if key == ord("q"):
            break
        if key == ord("s"):
            i += 1
        if key == ord("b") and i > 0:
            i -= 1
            waiting_swap = False

        # HUD
        _panel(frame, 0, 0, w, 90, RED, 0.85)
        _text(frame, f"Show: {card_name(card)}", (16, 38), 1.0, WHITE, 2)
        n = len(done) + i
        _text(frame, f"{n}/40 cards taught", (16, 74), 0.6, WHITE)
        cv2.rectangle(frame, (230, 62), (w - 20, 76), WHITE, 1)
        cv2.rectangle(frame, (230, 62), (230 + int((w - 250) * n / 40), 76), GOLD, -1)
        if time.time() < flash_until:
            _text(frame, flash_txt, (w // 2 - 120, h // 2), 1.4, GREEN, 3)
        elif hint:
            _text(frame, hint, (16, h - 50), 0.8, GOLD, 2)
        _text(frame, "SPACE save now   B back   S skip   Q quit", (16, h - 16), 0.55, WHITE)
        if last_saved is not None:
            th = cv2.resize(last_saved, (80, 120))
            frame[h - 135:h - 15, w - 95:w - 15] = th
        cv2.imshow("chkoun rbe7 - teach your deck", frame)

    cam.release()
    cv2.destroyAllWindows()
    have = load_deck(deck)
    print(f"\n{len(have)}/40 cards taught in {deck}/")
    pairs = confusable_pairs(deck)
    if pairs:
        print("These cards look very similar to the camera - check them with `python -m chkobba check`:")
        for a, b in pairs:
            print(f"   {a}  <->  {b}")
        print("If they get mixed up: move the camera closer, add light, or re-teach them with --redo.")
    if len(have) == 40:
        print("All set! Next:  python -m chkobba check   then   python -m chkobba play")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="camera index (0, 1...) or phone stream URL")
    ap.add_argument("--deck", default="my_deck", help="folder to save the card pictures in")
    ap.add_argument("--redo", action="store_true", help="re-teach every card")
    args = ap.parse_args(argv)
    run(args.source, args.deck, args.redo)


if __name__ == "__main__":
    main()
