"""Drive the real `teach` and `play` commands with a fake camera (no window, no webcam):
synthetic frames in, keyboard presses simulated, final score checked against the truth."""
import os
import random

import cv2
import numpy as np
import pytest

import chkobba.app as app
import chkobba.teach as teach
from chkobba.cards import FULL_DECK
from chkobba.game import Game
from chkobba.sim import simulate
from chkobba.vision.synth import CameraTable, card_image, camera_effects, paste
from chkobba.vision.render import felt

SIZE = (960, 540)


class FakeKeys:
    def __init__(self):
        self.queue = []

    def __call__(self, *_):
        return self.queue.pop(0) if self.queue else 255


@pytest.fixture
def headless(monkeypatch):
    keys = FakeKeys()
    monkeypatch.setattr(cv2, "imshow", lambda *a: None)
    monkeypatch.setattr(cv2, "destroyAllWindows", lambda *a: None)
    monkeypatch.setattr(cv2, "destroyWindow", lambda *a: None)
    monkeypatch.setattr(cv2, "waitKey", keys)
    return keys


class TeachCamera:
    """Hands each card to the camera in the order the wizard asks, then lifts it."""

    def __init__(self, *_a, **_k):
        self.rng = random.Random(3)
        self.frames = []
        for c in FULL_DECK:
            img = felt(*SIZE, seed=1)
            paste(img, card_image(c), (SIZE[0] / 2, SIZE[1] / 2), self.rng.uniform(-10, 10), 0.55, self.rng)
            img = camera_effects(img, self.rng, 0.3)
            self.frames += [img] * 18 + [felt(*SIZE, seed=1)] * 4

    def read(self):
        if not self.frames:
            return None
        f = self.frames.pop(0)
        noise = np.random.default_rng(len(self.frames)).normal(0, 3, f.shape)
        return np.clip(f + noise, 0, 255).astype(np.uint8)

    def release(self):
        pass


@pytest.mark.slow
def test_teach_then_play_a_full_round(tmp_path, headless, monkeypatch):
    deck = str(tmp_path / "deck")
    monkeypatch.setattr(teach, "Source", TeachCamera)
    teach.run("0", deck)
    assert len([f for f in os.listdir(deck) if f.endswith(".png")]) == 40

    # --- play one simulated round through the real app loop
    rng = random.Random(11)
    truth = Game()
    frames = []
    table = set()
    cam = CameraTable(rng, size=SIZE, strength=0.7)
    for a in simulate(seed=11):
        if a[0] == "end":
            truth.end_round()
            break
        states = []
        if a[0] == "start":
            truth.start_round(a[1])
            table = set(a[1])
            states = [set(table)]
        else:
            _, p, c, taken = a
            truth.play(c, taken, p)
            table.add(c)
            states.append(set(table))
            if taken:
                table -= {c, *taken}
                states.append(set(table))
        for s in states:
            frames.append((frozenset(s), 28))

    class PlayCamera:
        def __init__(self, *_a, **_k):
            self.plan = list(frames)
            self.left = 0
            self.done = False

        def read(self):
            if self.left == 0:
                if not self.plan:
                    if not self.done:            # all cards played: press E, then Q
                        self.done = True
                        headless.queue += [ord("e"), ord("q")]
                    return cam.frame()
                state, self.left = self.plan.pop(0)
                cam.set_cards(state)
            self.left -= 1
            return cam.frame()

        def release(self):
            pass

    monkeypatch.setattr(app, "Source", PlayCamera)
    game = app.main(["--deck", deck])
    assert game.scores == truth.scores
