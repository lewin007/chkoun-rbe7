"""On-screen HUD: boxes around cards, scoreboard, and the commentary banner."""
from __future__ import annotations

import textwrap
from typing import Iterable, Optional

import cv2
import numpy as np

from ..game import Game
from .detector import Box, Detection

RED = (19, 0, 231)        # Tunisian flag red (BGR)
WHITE = (255, 255, 255)
GOLD = (0, 200, 255)
GREEN = (90, 200, 60)
YELLOW = (0, 230, 255)
DARK = (25, 25, 25)
FONT = cv2.FONT_HERSHEY_SIMPLEX


_ASCII = str.maketrans({"♦": "D", "♥": "H", "♣": "C", "♠": "S", "—": "-", "–": "-"})

FLASHES = {"chkobba": "CHKOBBA!", "7aya": "EL 7AYA!", "game_end": "GAME!", "foul": "GHALTA!"}


def flash_for(events):
    for k in ("game_end", "chkobba", "7aya", "foul"):
        if any(e.kind == k for e in events):
            return FLASHES[k]
    return None


def _text(img, txt, org, scale=0.6, color=WHITE, thick=1):
    txt = txt.translate(_ASCII)  # Hershey fonts only know ASCII
    # drop shadow with the same stroke so glyph widths match on every OpenCV version
    cv2.putText(img, txt, (org[0] + 1, org[1] + 2), FONT, scale, (0, 0, 0), thick, cv2.LINE_AA)
    cv2.putText(img, txt, org, FONT, scale, color, thick, cv2.LINE_AA)


def _panel(img, x1, y1, x2, y2, color=DARK, alpha=0.65):
    sub = img[y1:y2, x1:x2]
    sub[:] = (sub * (1 - alpha) + np.array(color) * alpha).astype(np.uint8)


def draw_hud(img: np.ndarray, game: Game, detections: Iterable[Detection] = (),
             pending=None, banner: Optional[str] = None, roi: Optional[Box] = None,
             status: str = "", flash: Optional[str] = None) -> np.ndarray:
    h, w = img.shape[:2]

    if roi is not None:
        x, y, rw, rh = roi
        cv2.rectangle(img, (x, y), (x + rw, y + rh), WHITE, 1, cv2.LINE_AA)

    for d in detections:
        color = GOLD if d.card.is_7aya else YELLOW if d.card == pending else GREEN
        x1, y1, x2, y2 = d.box
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2, cv2.LINE_AA)
        _text(img, f"{d.card.label} {d.conf:.2f}", (x1, max(14, y1 - 6)), 0.5, color)

    # scoreboard
    _panel(img, 0, 0, w, 58, RED, 0.85)
    left = f"{game.team_name(0)}  {game.scores[0]}"
    right = f"{game.scores[1]}  {game.team_name(1)}"
    _text(img, left, (12, 26), 0.75, WHITE, 2)
    (tw, _), _ = cv2.getTextSize(right, FONT, 0.75, 2)
    _text(img, right, (w - tw - 12, 26), 0.75, WHITE, 2)
    mid = f"CHKOUN RBE7?  first to {game.target}"
    (tw, _), _ = cv2.getTextSize(mid, FONT, 0.5, 1)
    _text(img, mid, ((w - tw) // 2, 24), 0.5, WHITE)

    if game.round_active:
        info0 = f"cards {len(game.piles[0])}  chkobba {game.chkobbas[0]}"
        info1 = f"chkobba {game.chkobbas[1]}  cards {len(game.piles[1])}"
        _text(img, info0, (12, 48), 0.45)
        (tw, _), _ = cv2.getTextSize(info1, FONT, 0.45, 1)
        _text(img, info1, (w - tw - 12, 48), 0.45)
        turn = f"turn: {game.names[game.current_player]}"
        (tw, _), _ = cv2.getTextSize(turn, FONT, 0.5, 1)
        _text(img, turn, ((w - tw) // 2, 48), 0.5, WHITE)
    else:
        msg = "GAME OVER" if game.over else "deal 4 cards on the table to start"
        (tw, _), _ = cv2.getTextSize(msg, FONT, 0.5, 1)
        _text(img, msg, ((w - tw) // 2, 48), 0.5, GOLD)

    if status:
        _text(img, status, (12, h - 12 if not banner else h - 78), 0.45, (200, 200, 200))

    if flash:
        scale, thick = 2.6, 6
        (tw, th), _ = cv2.getTextSize(flash, FONT, scale, thick)
        org = ((w - tw) // 2, (h + th) // 2)
        cv2.putText(img, flash, (org[0] + 4, org[1] + 5), FONT, scale, (0, 0, 0), thick, cv2.LINE_AA)
        cv2.putText(img, flash, org, FONT, scale, RED, thick + 4, cv2.LINE_AA)
        cv2.putText(img, flash, org, FONT, scale, WHITE, thick - 2, cv2.LINE_AA)

    if banner:
        lines = textwrap.wrap(banner, width=max(30, w // 11))[:3]
        top = h - 22 * len(lines) - 18
        _panel(img, 0, top, w, h, DARK, 0.75)
        cv2.line(img, (0, top), (w, top), RED, 3)
        for i, ln in enumerate(lines):
            _text(img, ln, (12, top + 26 + 22 * i), 0.6, WHITE if i else GOLD, 1)
    return img
