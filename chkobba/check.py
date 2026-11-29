"""Step 2: check that the camera reads your cards before playing.

    python -m chkobba check --source 0
    python -m chkobba check --source table_photo.jpg

Spread some cards on the table. Every card should get a GREEN label.
  green  = recognized          orange = recognized but unsure
  red    = card found but not recognized, or a shape that isn't a single card
           (the reason is written next to it)
Bottom-left: what the computer sees as "card" (white) vs "table" (black).

Keys: S save a screenshot   +/- change the threshold (A = automatic)   Q quit
"""
from __future__ import annotations

import argparse
import time

import cv2
import numpy as np

from .vision.camera import Source
from .vision.classic import ClassicDetector, find_cards, load_deck, save_settings
from .vision.overlay import GOLD, GREEN, RED, WHITE, _panel, _text

ORANGE = (0, 140, 255)


def annotate(frame, det):
    """Draw what the detector sees. Returns (recognized, unsure, problems)."""
    h, w = frame.shape[:2]
    found, rejects, mask = find_cards(frame, det.settings, return_rejects=True)
    n_ok = n_unsure = 0
    for fc in found:
        ranked = det.matcher.ranked(fc.warp)
        pts = fc.quad.astype(np.int32)
        if not ranked:
            cv2.polylines(frame, [pts], True, RED, 3, cv2.LINE_AA)
            _text(frame, "?? not in your deck", tuple(int(v) for v in pts[0]), 0.6, RED, 2)
            continue
        (card, score), margin = ranked[0], ranked[0][1] - (ranked[1][1] if len(ranked) > 1 else 0)
        color = GREEN if margin > 0.01 and score > 0.7 else ORANGE
        n_ok += color == GREEN
        n_unsure += color == ORANGE
        cv2.polylines(frame, [pts], True, color, 3, cv2.LINE_AA)
        label = f"{card.label} {score:.2f}"
        if color == ORANGE and len(ranked) > 1:
            label += f" (or {ranked[1][0].label}?)"
        x, y = int(pts[:, 0].min()), int(pts[:, 1].min()) - 8
        _text(frame, label, (x, max(20, y)), 0.7, color, 2)
    for cnt, reason in rejects:
        cv2.drawContours(frame, [cnt], -1, RED, 2)
        x, y, _, _ = cv2.boundingRect(cnt)
        _text(frame, reason, (x, max(20, y - 8)), 0.55, RED, 1)
    th = cv2.resize(cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR), (w // 5, h // 5))
    frame[h - th.shape[0] - 10:h - 10, 10:10 + th.shape[1]] = th
    cv2.rectangle(frame, (10, h - th.shape[0] - 10), (10 + th.shape[1], h - 10), WHITE, 1)
    return n_ok, n_unsure, len(rejects)


def run(source: str, deck: str):
    if len(load_deck(deck)) == 0:
        raise SystemExit(f"no cards in {deck}/ yet. First run:  python -m chkobba teach")
    det = ClassicDetector(deck)
    cam = Source(source)
    t_last, fps = time.time(), 0.0
    while True:
        frame = cam.read()
        if frame is None:
            break
        h, w = frame.shape[:2]
        n_ok, n_unsure, n_bad = annotate(frame, det)
        now = time.time()
        fps = 0.9 * fps + 0.1 / max(1e-3, now - t_last)
        t_last = now
        _panel(frame, 0, 0, w, 44, (30, 30, 30), 0.8)
        thr = "auto" if det.settings.threshold is None else str(det.settings.threshold)
        msg = f"recognized {n_ok}   unsure {n_unsure}   problems {n_bad}   threshold {thr}   {fps:.0f} fps"
        _text(frame, msg, (12, 29), 0.65, GOLD if (n_unsure or n_bad) else GREEN, 2)
        _text(frame, "S screenshot  +/- threshold  A auto  Q quit", (w - 430, h - 14), 0.5, WHITE)
        cv2.imshow("chkoun rbe7 - check", frame)

        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            break
        if k == ord("s"):
            fn = f"check_{int(now)}.png"
            cv2.imwrite(fn, frame)
            print("saved", fn)
        if k in (ord("+"), ord("=")):
            det.settings.threshold = min(250, (det.settings.threshold or 150) + 10)
        if k == ord("-"):
            det.settings.threshold = max(10, (det.settings.threshold or 150) - 10)
        if k == ord("a"):
            det.settings.threshold = None
    cam.release()
    cv2.destroyAllWindows()
    save_settings(deck, det.settings)
    if det.settings.threshold is not None:
        print(f"threshold {det.settings.threshold} saved for this deck (press A in check to go back to automatic)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0")
    ap.add_argument("--deck", default="my_deck")
    args = ap.parse_args(argv)
    run(args.source, args.deck)


if __name__ == "__main__":
    main()
