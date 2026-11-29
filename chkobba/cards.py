"""The Tunisian Chkobba deck: a French deck without 8, 9 and 10 (40 cards)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# rank -> point value used for captures
RANK_VALUES = {"A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
               "J": 8, "Q": 9, "K": 10}
VALUE_RANKS = {v: r for r, v in RANK_VALUES.items()}
SUITS = ("D", "H", "C", "S")          # D = carreau = "dinari"
SUIT_SYMBOLS = {"D": "♦", "H": "♥", "C": "♣", "S": "♠", "?": "?"}

_ALIASES = {"1": "A", "ACE": "A", "JACK": "J", "QUEEN": "Q", "KING": "K",
            "V": "J", "D": "Q", "R": "K"}   # French: Valet, Dame, Roi
_SUIT_ALIASES = {"DIAMONDS": "D", "HEARTS": "H", "CLUBS": "C", "SPADES": "S",
                 "CARREAU": "D", "COEUR": "H", "TREFLE": "C", "PIQUE": "S",
                 "DINARI": "D"}


@dataclass(frozen=True, order=True)
class Card:
    rank: str
    suit: str  # "D","H","C","S" or "?" when the suit was never seen

    @property
    def value(self) -> int:
        return RANK_VALUES[self.rank]

    @property
    def is_dinari(self) -> bool:
        return self.suit == "D"

    @property
    def is_7aya(self) -> bool:
        """The seven of diamonds — 'el 7aya', worth a point by itself."""
        return self.rank == "7" and self.suit == "D"

    @property
    def label(self) -> str:
        return f"{self.rank}{self.suit}"

    def __str__(self) -> str:
        return f"{self.rank}{SUIT_SYMBOLS[self.suit]}"

    def __repr__(self) -> str:
        return f"Card({self.label})"

    @classmethod
    def from_value(cls, value: int, suit: str = "?") -> "Card":
        return cls(VALUE_RANKS[value], suit)

    @classmethod
    def parse(cls, label: str) -> Optional["Card"]:
        """Parse detector labels like 'AH', '7d', 'KS', '10C', 'Q-diamonds'.

        Returns None for anything that is not in the 40-card Chkobba deck
        (8, 9, 10 are removed), so a model trained on 52 cards still works.
        """
        s = label.strip().upper().replace("_", "").replace("-", "").replace(" ", "")
        if not s:
            return None
        for name, code in _SUIT_ALIASES.items():
            if s.endswith(name):
                s = s[: -len(name)] + code
                break
        rank, suit = s[:-1], s[-1]
        rank = _ALIASES.get(rank, rank)
        if suit not in SUITS or rank not in RANK_VALUES:
            return None
        return cls(rank, suit)


FULL_DECK = [Card(r, s) for s in SUITS for r in RANK_VALUES]
SEVEN_OF_DIAMONDS = Card("7", "D")


def cards_str(cards) -> str:
    return " ".join(str(c) for c in sorted(cards, key=lambda c: (c.value, c.suit))) or "—"
