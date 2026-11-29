"""Fake 'camera photos' of cards on a table, used to test the classic detector
without a camera: rotation, perspective, lamp gradient, blur, noise, JPEG."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import cv2
import numpy as np

from ..cards import Card
from .render import _suit, felt

CW, CH = 250, 360
PIPS = {  # (x, y) in 0..1 of the inner pip area
    1: [(.5, .5)], 2: [(.5, .1), (.5, .9)], 3: [(.5, .1), (.5, .5), (.5, .9)],
    4: [(.2, .1), (.8, .1), (.2, .9), (.8, .9)],
    5: [(.2, .1), (.8, .1), (.5, .5), (.2, .9), (.8, .9)],
    6: [(.2, .1), (.8, .1), (.2, .5), (.8, .5), (.2, .9), (.8, .9)],
    7: [(.2, .1), (.8, .1), (.5, .3), (.2, .5), (.8, .5), (.2, .9), (.8, .9)],
}


def card_image(card: Card) -> np.ndarray:
    img = np.full((CH, CW, 3), (242, 244, 246), np.uint8)
    ink = (40, 30, 200) if card.suit in "DH" else (30, 30, 30)
    cv2.putText(img, card.rank, (10, 42), cv2.FONT_HERSHEY_DUPLEX, 1.3, ink, 3, cv2.LINE_AA)
    _suit(img, card.suit, 26, 66, 12, ink)
    rot = cv2.rotate(img, cv2.ROTATE_180)   # same index in the opposite corner
    img = np.minimum(img, rot)
    if card.value <= 7:
        x0, y0, x1, y1 = 70, 60, 180, 300
        size = 34 if card.value == 1 else 18
        for px, py in PIPS[card.value]:
            _suit(img, card.suit, int(x0 + px * (x1 - x0)), int(y0 + py * (y1 - y0)), size, ink)
    else:  # face card: like real decks, each suit's figure has different artwork
        r = random.Random(f"{card.rank}{card.suit}")
        cv2.rectangle(img, (55, 55), (195, 305), ink, 3)
        bg = [(60, 150, 210), (170, 120, 60), (80, 160, 90), (150, 90, 160)]["DHCS".index(card.suit)]
        cv2.rectangle(img, (65, 65), (185, 295), bg, -1)
        for _ in range(7):   # "robe" pattern
            x, y = r.randint(70, 180), r.randint(70, 290)
            cv2.circle(img, (x, y), r.randint(6, 16), [r.randint(20, 230) for _ in range(3)], -1, cv2.LINE_AA)
        cv2.putText(img, card.rank, (88, 215), cv2.FONT_HERSHEY_TRIPLEX, 3.2, ink, 6, cv2.LINE_AA)
        _suit(img, card.suit, 125, 100, 16, ink)
        _suit(img, card.suit, 125, 265, 16, ink)
    return img


def paste(scene: np.ndarray, card_img: np.ndarray, center, angle_deg: float, scale: float,
          rng: random.Random):
    h, w = card_img.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    a = np.deg2rad(angle_deg)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    half = (src - [w / 2, h / 2]) * scale
    dst = (half @ R.T + center).astype(np.float32)
    dst += np.float32([[rng.uniform(-3, 3), rng.uniform(-3, 3)] for _ in range(4)])
    M = cv2.getPerspectiveTransform(src, dst)
    H, W = scene.shape[:2]
    warped = cv2.warpPerspective(card_img, M, (W, H))
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (W, H))
    mask = cv2.GaussianBlur(mask, (3, 3), 0)[..., None] / 255.0
    shadow = cv2.warpPerspective(np.full((h, w), 255, np.uint8),
                                 np.float32([[1, 0, 4], [0, 1, 6], [0, 0, 1]]) @ M, (W, H))
    scene[:] = (scene * (1 - 0.35 * shadow[..., None] / 255.0)).astype(np.uint8)
    scene[:] = (scene * (1 - mask) + warped * mask).astype(np.uint8)
    return dst


def camera_effects(img: np.ndarray, rng: random.Random, strength: float = 1.0) -> np.ndarray:
    H, W = img.shape[:2]
    out = img.astype(np.float32)
    # lamp: brightness gradient + overall exposure + color cast
    gx, gy = rng.uniform(-1, 1), rng.uniform(-1, 1)
    yy, xx = np.mgrid[0:H, 0:W]
    grad = 1 + strength * 0.25 * (gx * (xx / W - .5) + gy * (yy / H - .5))
    out *= grad[..., None] * rng.uniform(1 - 0.25 * strength, 1 + 0.15 * strength)
    out *= np.array([rng.uniform(.9, 1.1) for _ in range(3)]) ** strength
    out += np.random.default_rng(rng.randrange(1 << 30)).normal(0, 4 * strength, out.shape)
    out = np.clip(out, 0, 255).astype(np.uint8)
    k = rng.choice([1, 3, 3, 5]) if strength > 0.5 else 1
    if k > 1:
        out = cv2.GaussianBlur(out, (k, k), 0)
    # camera not perfectly above the table
    t = 0.06 * strength
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    dst = src + np.float32([[rng.uniform(-t, t) * W, rng.uniform(-t, t) * H] for _ in range(4)])
    out = cv2.warpPerspective(out, cv2.getPerspectiveTransform(src, dst), (W, H),
                              borderMode=cv2.BORDER_REFLECT)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, rng.randint(55, 90)])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def scene(cards: List[Card], rng: random.Random, size=(1280, 720), scale: Optional[float] = None,
          strength: float = 1.0) -> np.ndarray:
    """Cards spread on the table without touching (like a real chkobba table)."""
    W, H = size
    img = felt(W, H, seed=rng.randrange(1000))
    scale = scale or rng.uniform(0.38, 0.5)
    cell_w, cell_h = int(CH * scale * 1.15), int(CH * scale * 1.15)
    cols = max(1, (W - 40) // cell_w)
    slots = [(40 + cell_w // 2 + c * cell_w, 30 + cell_h // 2 + r * cell_h)
             for r in range(max(1, (H - 30) // cell_h)) for c in range(cols)]
    rng.shuffle(slots)
    for card, (cx, cy) in zip(cards, slots):
        paste(img, card_image(card), (cx + rng.uniform(-8, 8), cy + rng.uniform(-8, 8)),
              rng.choice([0, 90, 180, 270]) + rng.uniform(-25, 25), scale, rng)
    return camera_effects(img, rng, strength)


def single_card_shot(card: Card, rng: random.Random, size=(1280, 720)) -> np.ndarray:
    """What the teach wizard sees: one card in the middle, gentle conditions."""
    W, H = size
    img = felt(W, H, seed=7)
    paste(img, card_image(card), (W / 2, H / 2), rng.uniform(-8, 8), 0.6, rng)
    return camera_effects(img, rng, strength=0.3)


class CameraTable:
    """A table that keeps each card where it was put, filmed by a noisy camera.
    Used by `python -m chkobba bench --camera` to replay whole games."""

    def __init__(self, rng: random.Random, size=(1280, 720), strength: float = 1.0):
        self.rng, self.size, self.strength = rng, size, strength
        W, H = size
        self.scale = rng.uniform(0.38, 0.46)
        cell = int(CH * self.scale * 1.18)
        mx, my = int(0.1 * W), int(0.1 * H)    # keep cards inside the camera's view
        self.slots = [(mx + cell // 2 + c * cell, my + cell // 2 + r * cell)
                      for r in range(max(1, (H - 2 * my) // cell)) for c in range(max(1, (W - 2 * mx) // cell))]
        self.poses = {}
        self.bg = felt(W, H, seed=rng.randrange(1000))
        self.light_seed = rng.randrange(1 << 30)
        self._base = None
        self._key = None

    def set_cards(self, cards):
        for c in list(self.poses):
            if c not in cards:
                del self.poses[c]
        used = {p[0] for p in self.poses.values()}
        for c in cards:
            if c not in self.poses:
                slot = next(s for s in self.slots if s not in used)
                used.add(slot)
                self.poses[c] = (slot, self.rng.choice([0, 90, 180, 270]) + self.rng.uniform(-20, 20))

    def frame(self) -> np.ndarray:
        key = tuple(sorted(self.poses))
        if key != self._key:
            img = self.bg.copy()
            r = random.Random(7)
            for c, ((cx, cy), ang) in self.poses.items():
                paste(img, card_image(c), (cx, cy), ang, self.scale, r)
            self._base = camera_effects(img, random.Random(self.light_seed), self.strength)
            self._key = key
        noise = np.random.default_rng(self.rng.randrange(1 << 30)).normal(0, 5, self._base.shape)
        return np.clip(self._base * self.rng.uniform(0.93, 1.07) + noise, 0, 255).astype(np.uint8)
