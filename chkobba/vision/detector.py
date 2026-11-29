"""YOLO card detector (Ultralytics).

Train on any YOLO-format playing-card dataset whose class names look like
'AH', '7D', 'KS', '10C' (see TRAINING.md). 8s, 9s and 10s are ignored
automatically, so a standard 52-card model works out of the box.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..cards import Card

Box = Tuple[int, int, int, int]


@dataclass
class Detection:
    card: Card
    box: Box
    conf: float


def merge_detections(dets: List[Detection]) -> List[Detection]:
    """Card models usually fire on both corners of a card. The deck has each
    card once, so we keep one detection per card: best confidence, union box."""
    best: Dict[Card, Detection] = {}
    for d in dets:
        if d.card not in best:
            best[d.card] = Detection(d.card, d.box, d.conf)
            continue
        b = best[d.card]
        x1, y1, x2, y2 = b.box
        u1, v1, u2, v2 = d.box
        b.box = (min(x1, u1), min(y1, v1), max(x2, u2), max(y2, v2))
        b.conf = max(b.conf, d.conf)
    return list(best.values())


def in_roi(det: Detection, roi: Optional[Box]) -> bool:
    if roi is None:
        return True
    x, y, w, h = roi
    cx = (det.box[0] + det.box[2]) / 2
    cy = (det.box[1] + det.box[3]) / 2
    return x <= cx <= x + w and y <= cy <= y + h


class CardDetector:
    def __init__(self, weights: str, conf: float = 0.5, imgsz: int = 640, device: Optional[str] = None):
        try:
            from ultralytics import YOLO
        except ImportError as e:  # pragma: no cover
            raise SystemExit("pip install ultralytics  (or run the demo: python -m chkobba.demo)") from e
        self.model = YOLO(weights)
        self.conf = conf
        self.imgsz = imgsz
        self.device = device
        self.class_cards = {i: Card.parse(n) for i, n in self.model.names.items()}

    def __call__(self, frame: np.ndarray) -> List[Detection]:
        res = self.model.predict(frame, conf=self.conf, imgsz=self.imgsz,
                                 device=self.device, verbose=False)[0]
        dets = []
        for xyxy, cls, cf in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.cls.cpu().numpy(),
                                 res.boxes.conf.cpu().numpy()):
            card = self.class_cards.get(int(cls))
            if card is not None:
                dets.append(Detection(card, tuple(int(v) for v in xyxy), float(cf)))
        return merge_detections(dets)
