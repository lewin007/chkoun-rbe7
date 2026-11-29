"""Draw fake cards on a fake table — used by the demo so you can see the
whole referee pipeline without a trained model or a webcam."""
from __future__ import annotations

import cv2
import numpy as np

from ..cards import Card

CARD_W, CARD_H = 90, 130
RED_INK = (40, 30, 200)
BLACK_INK = (30, 30, 30)


def felt(w: int, h: int, seed: int = 0) -> np.ndarray:
    """Green café-table felt with a bit of noise and a vignette."""
    rng = np.random.default_rng(seed)
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (52, 105, 40)
    noise = rng.normal(0, 6, (h, w, 1)).astype(np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2)
    img = (img * np.clip(1.15 - d, 0.55, 1)[..., None]).astype(np.uint8)
    return img


def _suit(img, suit, cx, cy, s, color):
    if suit == "D":
        pts = np.array([[cx, cy - s], [cx + int(s * .7), cy], [cx, cy + s], [cx - int(s * .7), cy]])
        cv2.fillPoly(img, [pts], color, cv2.LINE_AA)
    elif suit == "H":
        r = int(s * .5)
        cv2.circle(img, (cx - r, cy - r // 2), r, color, -1, cv2.LINE_AA)
        cv2.circle(img, (cx + r, cy - r // 2), r, color, -1, cv2.LINE_AA)
        pts = np.array([[cx - 2 * r, cy - r // 4], [cx + 2 * r, cy - r // 4], [cx, cy + s]])
        cv2.fillPoly(img, [pts], color, cv2.LINE_AA)
    elif suit == "S":
        r = int(s * .5)
        cv2.circle(img, (cx - r, cy + r // 3), r, color, -1, cv2.LINE_AA)
        cv2.circle(img, (cx + r, cy + r // 3), r, color, -1, cv2.LINE_AA)
        pts = np.array([[cx - 2 * r, cy + r // 6], [cx + 2 * r, cy + r // 6], [cx, cy - s]])
        cv2.fillPoly(img, [pts], color, cv2.LINE_AA)
        cv2.fillPoly(img, [np.array([[cx, cy], [cx + r, cy + s], [cx - r, cy + s]])], color, cv2.LINE_AA)
    elif suit == "C":
        r = int(s * .42)
        for dx, dy in ((0, -r), (-r, r // 2), (r, r // 2)):
            cv2.circle(img, (cx + dx, cy + dy), r, color, -1, cv2.LINE_AA)
        cv2.fillPoly(img, [np.array([[cx, cy], [cx + r, cy + s], [cx - r, cy + s]])], color, cv2.LINE_AA)


def draw_card(img: np.ndarray, card: Card, x: int, y: int, highlight=None):
    """Draw a card with its top-left corner at (x, y); returns its box."""
    shadow = img[y + 5:y + CARD_H + 5, x + 5:x + CARD_W + 5]
    shadow[:] = (shadow * 0.55).astype(np.uint8)
    cv2.rectangle(img, (x, y), (x + CARD_W, y + CARD_H), (245, 245, 240), -1, cv2.LINE_AA)
    cv2.rectangle(img, (x, y), (x + CARD_W, y + CARD_H), highlight or (180, 180, 180), 2, cv2.LINE_AA)
    ink = RED_INK if card.suit in "DH" else BLACK_INK
    cv2.putText(img, card.rank, (x + 8, y + 28), cv2.FONT_HERSHEY_DUPLEX, 0.9, ink, 2, cv2.LINE_AA)
    _suit(img, card.suit, x + 17, y + 44, 8, ink)
    _suit(img, card.suit, x + CARD_W // 2, y + CARD_H // 2 + 10, 22, ink)
    cv2.putText(img, card.rank, (x + CARD_W - 26, y + CARD_H - 10), cv2.FONT_HERSHEY_DUPLEX, 0.7, ink, 1, cv2.LINE_AA)
    return (x, y, x + CARD_W, y + CARD_H)
