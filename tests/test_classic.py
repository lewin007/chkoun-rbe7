"""The no-training detector on synthetic camera photos (rotation, perspective,
lamp gradient, blur, JPEG noise)."""
import random

import numpy as np

from chkobba.cards import FULL_DECK, Card
from chkobba.vision.classic import ClassicDetector, _order_quad, find_cards
from chkobba.vision.synth import scene, single_card_shot


def _teach(rng):
    deck = {}
    for c in FULL_DECK:
        found = find_cards(single_card_shot(c, rng))
        assert len(found) == 1, f"teach shot of {c} should show exactly one card"
        deck[c] = found[0].warp
    return deck


def test_quad_order_starts_with_short_edge():
    pts = np.array([[0, 0], [300, 0], [300, 200], [0, 200]])   # landscape card
    q = _order_quad(pts)
    assert np.linalg.norm(q[0] - q[1]) < np.linalg.norm(q[1] - q[2])


def test_recognition_on_synthetic_photos():
    rng = random.Random(5)
    det = ClassicDetector(_teach(rng))
    tp = fp = total = 0
    for _ in range(25):
        cards = rng.sample(FULL_DECK, rng.randint(3, 9))
        got = {d.card for d in det(scene(cards, rng, strength=1.0))}
        tp += len(got & set(cards))
        fp += len(got - set(cards))
        total += len(cards)
    assert tp / total > 0.93, f"recall {tp / total:.1%}"
    assert fp / max(1, tp + fp) < 0.04, f"wrong labels {fp}"


def test_exclude_captured_cards():
    rng = random.Random(6)
    det = ClassicDetector(_teach(rng))
    img = scene([Card.parse("7D")], rng, strength=0.3)
    assert [d.card for d in det(img)] == [Card.parse("7D")]
    # if 7D is known to be captured already, it can't be what we see
    assert Card.parse("7D") not in [d.card for d in det(img, exclude={Card.parse("7D")})]
