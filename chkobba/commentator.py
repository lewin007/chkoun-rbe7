"""Trash talk in Tounsi (Arabizi), with English subtitles for the GitHub crowd.

Lines are (tounsi, english). Add your own — PRs with spicier lines welcome,
but keep it family-friendly: grandma might be at the table.
"""
from __future__ import annotations

import queue
import random
import threading
from typing import Optional

from .game import Event, Game

LINES = {
    "chkobba": [
        ("CHKOBBAAA! El tawla fergha kif jibek akher echhar!", "Chkobba! Table's as empty as your pocket at the end of the month!"),
        ("Chkobba ya m3allem! Nadhafha kif el 7ammam!", "Chkobba, boss! Cleaned it like a hammam!"),
        ("Chkobba! Sajjelha, sajjelha!", "Chkobba! Write it down, write it down!"),
        ("Hedhi chkobba mte3 professionnel!", "Now that's a professional chkobba!"),
    ],
    "7aya": [
        ("El 7aya mchet! Rabbi m3ak.", "The seven of diamonds is gone! God be with you."),
        ("Khtaf el 7aya kif el gattous!", "Snatched the 7 of diamonds like a cat!"),
    ],
    "capture": [
        ("Barra kol!", "Go on, eat!"),
        ("Hezz w ekhou!", "Took it, moving on!"),
        ("Behi, behi...", "Nice, nice..."),
        ("Yelammem fel karta!", "Hoarding cards!"),
    ],
    "drop": [
        ("7att w skot.", "Put it down and kept quiet."),
        ("Mrigel, stanna chwaya...", "Fine, let's wait a bit..."),
        ("Chbik t5ammem barcha?", "Why are you thinking so hard?"),
    ],
    "missed": [
        ("Ya 3ami! Kenet 3andek chkobba w ma rithech!", "Uncle! You had a chkobba and didn't see it!"),
        ("Chouf chouf! Kenet tnajjem takhou!", "Look look! You could have taken it!"),
        ("Ennadhara, ya sidi, ennadhara!", "Glasses, sir, get some glasses!"),
    ],
    "foul": [
        ("Chnowa hedha?! Ghalta!", "What is this?! Foul!"),
        ("La la la, hedhi ma tet7sebch!", "No no no, that doesn't count!"),
        ("Ma t5adha3nich, ana camera!", "Don't try to fool me, I'm a camera!"),
    ],
    "round_end": [
        ("Nwalliw n7asbou...", "Let's count..."),
        ("Lmouhim, el karta w el dinari w el bermila...", "Okay: the cards, the diamonds, the bermila..."),
    ],
    "game_end": [
        ("{loser}: hedhi mouch lo3btek, emchi l'domino.", "{loser}: this isn't your game, go play dominoes."),
        ("Mabrouk {winner}! W {loser}... ghodwa n3awdou.", "Congrats {winner}! And {loser}... rematch tomorrow."),
        ("{winner} 3ammar el café, {loser} ykhallas!", "{winner} enjoys the coffee, {loser} pays the bill!"),
    ],
}


class Commentator:
    def __init__(self, game: Game, tts: bool = False, english: bool = True, seed: Optional[int] = None):
        self.game = game
        self.english = english
        self.rng = random.Random(seed)
        self._q: Optional[queue.Queue] = None
        if tts:
            self._start_tts()

    def _start_tts(self):
        try:
            import pyttsx3  # noqa: F401
        except ImportError:
            print("[commentator] pyttsx3 not installed — commentary stays on screen")
            return
        self._q = queue.Queue()

        def worker():
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 165)
            while True:
                text = self._q.get()
                engine.say(text)  # an English voice reading Tounsi is half the fun
                engine.runAndWait()

        threading.Thread(target=worker, daemon=True).start()

    PRIORITY = ["game_end", "chkobba", "7aya", "foul", "missed", "capture", "drop", "round_end"]

    def react_many(self, events) -> Optional[str]:
        """Say one line for a batch of events — the most dramatic one wins."""
        ranked = [e for k in self.PRIORITY for e in events if e.kind == k]
        return self.react(ranked[0]) if ranked else None

    def react(self, event: Event) -> Optional[str]:
        pool = LINES.get(event.kind)
        if not pool:
            return None
        if event.kind == "missed" and not event.data.get("chkobba"):
            pool = pool[1:]   # the "you had a chkobba" line only when it's true
        tn, en = self.rng.choice(pool)
        fmt = {}
        if event.kind == "game_end":
            fmt = {"winner": self.game.team_name(event.data["winner"]),
                   "loser": self.game.team_name(event.data["loser"])}
        tn, en = tn.format(**fmt), en.format(**fmt)
        if self._q is not None:
            self._q.put(tn)
        return f"{tn}  ({en})" if self.english else tn
