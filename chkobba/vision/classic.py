"""No-training card detector: plain OpenCV + your own deck.

1. find_cards():  bright card-shaped rectangles on a darker table
                  (Otsu threshold -> contours -> rectangle check)
2. warp_card():   perspective-correct each card to a flat 200x300 image
3. DeckMatcher:   compare it with the 40 pictures you took of YOUR deck
                  during `python -m chkobba teach` (normalized correlation
                  on the whole card + the corner index + a red/black check)

Works with any deck design, including Tunisian-printed decks, because it
only ever compares your cards with themselves.
Needs: camera roughly above the table, a table darker than the cards
(green felt, wood, a dark cloth), cards not overlapping each other.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..cards import Card
from .detector import Detection

WARP_W, WARP_H = 200, 300
CARD_RATIO_RANGE = (1.25, 1.75)   # long side / short side (real cards ~1.4–1.56)


@dataclass
class FoundCard:
    quad: np.ndarray          # 4x2 corners, ordered so the first edge is a short edge
    box: Tuple[int, int, int, int]
    warp: np.ndarray          # 300x200 BGR, flattened card


@dataclass
class FinderSettings:
    min_area: float = 0.002   # fraction of the frame
    max_area: float = 0.25
    min_fill: float = 0.80    # contour area / its min-area rectangle
    threshold: Optional[int] = None  # None = automatic (Otsu)
    blur: int = 5


def card_mask(frame: np.ndarray, s: FinderSettings) -> np.ndarray:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (s.blur, s.blur), 0)
    if s.threshold is None:
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        _, th = cv2.threshold(gray, s.threshold, 255, cv2.THRESH_BINARY)
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    return th


def _order_quad(pts: np.ndarray) -> np.ndarray:
    """Clockwise from top-left, then rotate so that edge 0->1 is a short edge."""
    pts = pts.reshape(4, 2).astype(np.float32)
    c = pts.mean(axis=0)
    ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    pts = pts[np.argsort(ang)]                       # clockwise in image coords
    start = np.argmin(pts.sum(axis=1))               # top-left-ish
    pts = np.roll(pts, -start, axis=0)
    if np.linalg.norm(pts[0] - pts[1]) > np.linalg.norm(pts[1] - pts[2]):
        pts = np.roll(pts, -1, axis=0)
    return pts


def warp_card(frame: np.ndarray, quad: np.ndarray) -> np.ndarray:
    dst = np.float32([[0, 0], [WARP_W - 1, 0], [WARP_W - 1, WARP_H - 1], [0, WARP_H - 1]])
    M = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    return cv2.warpPerspective(frame, M, (WARP_W, WARP_H))


def _check_blob(cnt, frame_area, s: FinderSettings):
    """Return (quad, None) if the contour looks like one card, else (None, reason)."""
    area = cv2.contourArea(cnt)
    frac = area / frame_area
    if frac < s.min_area:
        return None, ""
    if frac > s.max_area:
        return None, "too big (cards touching? table too bright?)"
    rect = cv2.minAreaRect(cnt)
    rw, rh = rect[1]
    if rw == 0 or rh == 0:
        return None, ""
    if area / (rw * rh) < s.min_fill:
        return None, "not a rectangle (cards touching / hand?)"
    ratio = max(rw, rh) / min(rw, rh)
    if not (CARD_RATIO_RANGE[0] <= ratio <= CARD_RATIO_RANGE[1]):
        return None, "wrong shape (two cards touching?)"
    peri = cv2.arcLength(cnt, True)
    approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
    quad = approx if len(approx) == 4 else cv2.boxPoints(rect)
    return _order_quad(np.asarray(quad)), None


def _split_touching(blob_mask: np.ndarray, frame_area, s: FinderSettings):
    """Cards that touch at a corner or edge: erode until they separate,
    then grow each piece back by the same amount."""
    for r in (4, 8, 12, 16):
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        er = cv2.erode(blob_mask, k)
        n, labels = cv2.connectedComponents(er)
        if n <= 2:
            continue
        quads = []
        for i in range(1, n):
            piece = cv2.dilate((labels == i).astype(np.uint8) * 255, k) & blob_mask
            cnts, _ = cv2.findContours(piece, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts:
                continue
            q, _ = _check_blob(max(cnts, key=cv2.contourArea), frame_area, s)
            if q is not None:
                quads.append((q, max(cnts, key=cv2.contourArea)))
        if quads:
            return quads
    return []


def find_cards(frame: np.ndarray, s: Optional[FinderSettings] = None,
               return_rejects: bool = False):
    s = s or FinderSettings()
    h, w = frame.shape[:2]
    mask = card_mask(frame, s)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found: List[FoundCard] = []
    rejects = []   # (contour, reason) — shown by `check` to explain problems

    def add(quad, cnt):
        x, y, bw, bh = cv2.boundingRect(cnt)
        found.append(FoundCard(quad, (x, y, x + bw, y + bh), warp_card(frame, quad)))

    for cnt in contours:
        quad, reason = _check_blob(cnt, w * h, s)
        if quad is not None:
            add(quad, cnt)
        elif reason and cv2.contourArea(cnt) / (w * h) < 4 * s.max_area:
            blob = np.zeros_like(mask)
            cv2.drawContours(blob, [cnt], -1, 255, -1)
            pieces = _split_touching(blob, w * h, s)
            for q, c in pieces:
                add(q, c)
            if not pieces:
                rejects.append((cnt, reason))
    return (found, rejects, mask) if return_rejects else found


# --------------------------------------------------------------- recognition
def _std(a: np.ndarray) -> np.ndarray:
    a = a.astype(np.float32).ravel()
    a -= a.mean()
    n = np.linalg.norm(a)
    return a / n if n > 1e-6 else a


CORNER = (slice(0, 110), slice(0, 60))     # rank + suit index, top-left of a 200x300 warp


def _red_fraction(warp: np.ndarray) -> float:
    """Share of the corner-index ink that is red (hearts/diamonds) vs black."""
    corner = warp[CORNER]
    hsv = cv2.cvtColor(corner, cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((hue < 12) | (hue > 160)) & (sat > 60) & (val > 50)
    gray = cv2.cvtColor(corner, cv2.COLOR_BGR2GRAY)
    ink = gray < np.median(gray) - 35          # anything clearly darker than the paper
    total = int(ink.sum()) + int((red & ~ink).sum())
    return float(red.sum() / total) if total > 20 else 0.0


def _gray_feat(gray: np.ndarray, size, sigma) -> np.ndarray:
    g = cv2.GaussianBlur(gray, (0, 0), sigma)    # tolerate small misalignment
    return _std(cv2.resize(g, size, interpolation=cv2.INTER_AREA))


def _prep(gray: np.ndarray, sigma=1.0) -> np.ndarray:
    return cv2.GaussianBlur(gray, (0, 0), sigma)


# Fine matching works on half-resolution images (100x150) and lets the card
# shift by a few pixels, which absorbs imperfect corner detection.
FINE_SIZE = (100, 150)
PAD = 6
IDX = (slice(0, 56), slice(0, 32))           # index area at half resolution


def _color_map(warp: np.ndarray) -> np.ndarray:
    """Coarse chroma map (Lab a/b), white-balanced on the card's own paper.
    Tells apart figures that differ by colour (green robe vs purple robe)."""
    lab = cv2.cvtColor(cv2.GaussianBlur(warp, (0, 0), 3), cv2.COLOR_BGR2LAB).astype(np.float32)
    ab = lab[..., 1:] - np.median(lab[..., 1:].reshape(-1, 2), axis=0)
    return cv2.resize(ab, (10, 15), interpolation=cv2.INTER_AREA).ravel()


def _coarse(warp: np.ndarray):
    gray = cv2.cvtColor(warp, cv2.COLOR_BGR2GRAY)
    full = _gray_feat(gray, (40, 60), 4)
    corner = _gray_feat(gray[CORNER], (24, 44), 2)
    red = float(np.clip((_red_fraction(warp) - 0.15) / 0.2, 0, 1))
    return full, corner, red, _color_map(warp)


def _fine_img(warp: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(warp, cv2.COLOR_BGR2GRAY)
    return _prep(cv2.resize(gray, FINE_SIZE, interpolation=cv2.INTER_AREA)).astype(np.float32)


def _ncc_shift(query: np.ndarray, templ: np.ndarray) -> float:
    """Best normalized correlation of templ (cropped by PAD) anywhere within +-PAD in query."""
    t = templ[PAD:-PAD, PAD:-PAD]
    return float(cv2.matchTemplate(query, t, cv2.TM_CCOEFF_NORMED).max())


W_COARSE, W_FINE_FULL, W_FINE_IDX, W_RED, W_COLOR = 0.3, 0.35, 0.35, 0.5, 0.3
COLOR_SCALE = 25.0   # mean a/b difference that counts as "completely different colours"
SHORTLIST = 12


class DeckMatcher:
    """Recognize cards by comparing with pictures of your own deck.

    Stage 1 (fast): blurred whole-card + index correlation against all 80
    templates (40 cards x 2 orientations) -> shortlist.
    Stage 2 (precise): shift-tolerant template matching of the whole card and
    of the index (rank + suit symbol) on the shortlist.
    """

    def __init__(self, templates: Dict[Card, np.ndarray], min_score: float = 0.5):
        if not templates:
            raise ValueError("empty deck — run: python -m chkobba teach")
        self.cards: List[Card] = []
        fulls, corners, reds, fines, colors = [], [], [], [], []
        for card, warp in templates.items():
            for rot in (warp, cv2.rotate(warp, cv2.ROTATE_180)):   # cards can lie either way up
                f, c, r, col = _coarse(rot)
                fulls.append(f)
                corners.append(c)
                reds.append(r)
                colors.append(col)
                fines.append(_fine_img(rot))
                self.cards.append(card)
        self.F, self.C, self.R = np.stack(fulls), np.stack(corners), np.array(reds)
        self.COL = np.stack(colors)
        self.fines = fines
        self.min_score = min_score

    def scores(self, warp: np.ndarray) -> np.ndarray:
        f, c, r, col = _coarse(warp)
        color_sim = 1 - np.minimum(1, np.abs(self.COL - col).mean(axis=1) / COLOR_SCALE)
        coarse = (0.5 * (self.F @ f) + 0.5 * (self.C @ c) - W_RED * np.abs(self.R - r)
                  + W_COLOR * (color_sim - 1))
        out = np.full(len(self.cards), -1.0, np.float32)
        q = _fine_img(warp)
        qi = q[IDX[0].start:IDX[0].stop + PAD, :IDX[1].stop + PAD]
        for i in np.argsort(-coarse)[:SHORTLIST]:
            t = self.fines[i]
            ti = t[IDX[0].start:IDX[0].stop + PAD, :IDX[1].stop + PAD]
            fine_full = _ncc_shift(q, t)
            fine_idx = _ncc_shift(qi, ti)
            out[i] = (W_COARSE * coarse[i] + W_FINE_FULL * fine_full + W_FINE_IDX * fine_idx
                      - W_RED * abs(self.R[i] - r))
        return out

    def ranked(self, warp: np.ndarray) -> List[Tuple[Card, float]]:
        """Candidates, best first, one entry per card."""
        s = self.scores(warp)
        seen, out = set(), []
        for i in np.argsort(-s):
            if s[i] < self.min_score:
                break
            if self.cards[i] not in seen:
                seen.add(self.cards[i])
                out.append((self.cards[i], float(s[i])))
        return out

    def match(self, warp: np.ndarray) -> Tuple[Optional[Card], float]:
        r = self.ranked(warp)
        return r[0] if r else (None, float(self.scores(warp).max()))

    # ---------------------------------------------------------- persistence
    @classmethod
    def load(cls, folder: str, **kw) -> "DeckMatcher":
        return cls(load_deck(folder), **kw)


def load_deck(folder: str) -> Dict[Card, np.ndarray]:
    deck = {}
    if not os.path.isdir(folder):
        return deck
    for fn in os.listdir(folder):
        if fn.lower().endswith(".png"):
            card = Card.parse(os.path.splitext(fn)[0])
            img = cv2.imread(os.path.join(folder, fn))
            if card is not None and img is not None:
                deck[card] = cv2.resize(img, (WARP_W, WARP_H))
    return deck


def save_card(folder: str, card: Card, warp: np.ndarray):
    os.makedirs(folder, exist_ok=True)
    cv2.imwrite(os.path.join(folder, f"{card.label}.png"), warp)
    meta = os.path.join(folder, "deck.json")
    info = {"cards": sorted(c.label for c in load_deck(folder))}
    with open(meta, "w") as f:
        json.dump(info, f, indent=1)


def save_settings(folder: str, s: FinderSettings):
    with open(os.path.join(folder, "settings.json"), "w") as f:
        json.dump({"threshold": s.threshold}, f)


def load_settings(folder: str) -> FinderSettings:
    s = FinderSettings()
    try:
        with open(os.path.join(folder, "settings.json")) as f:
            s.threshold = json.load(f).get("threshold")
    except (OSError, ValueError):
        pass
    return s


class ClassicDetector:
    """Drop-in replacement for the YOLO CardDetector."""

    def __init__(self, deck, settings: Optional[FinderSettings] = None, min_score: float = 0.5):
        """`deck`: folder made by `python -m chkobba teach`, or a {Card: warp} dict."""
        templates = load_deck(deck) if isinstance(deck, str) else deck
        if len(templates) < 40:
            print(f"[deck] warning: {40 - len(templates)} cards not taught yet — they won't be recognized")
        self.matcher = DeckMatcher(templates, min_score=min_score)
        self.settings = settings or (load_settings(deck) if isinstance(deck, str) else FinderSettings())
        self.unknown: List[FoundCard] = []

    def __call__(self, frame: np.ndarray, exclude=()) -> List[Detection]:
        """`exclude`: cards that cannot be on the table (already captured).
        Each card exists once, so when two cards get the same name the better
        match keeps it and the other falls back to its next candidate."""
        found = find_cards(frame, self.settings)
        exclude = set(exclude)
        cands = [[c for c in self.matcher.ranked(fc.warp) if c[0] not in exclude] for fc in found]
        taken: Dict[Card, int] = {}
        choice = [0] * len(found)
        self.unknown = []
        todo = list(range(len(found)))
        while todo:
            i = todo.pop()
            while choice[i] < len(cands[i]):
                card, score = cands[i][choice[i]]
                j = taken.get(card)
                if j is None:
                    taken[card] = i
                    break
                if cands[j][choice[j]][1] < score:   # steal it, the other one tries its next option
                    taken[card] = i
                    choice[j] += 1
                    todo.append(j)
                    break
                choice[i] += 1
        dets = []
        for card, i in taken.items():
            dets.append(Detection(card, found[i].box, cands[i][choice[i]][1]))
        self.unknown = [found[i] for i in range(len(found)) if choice[i] >= len(cands[i])]
        return dets
