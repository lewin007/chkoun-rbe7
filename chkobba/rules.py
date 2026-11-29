"""Capture rules.

A played card can capture either
  * one table card of the same value, or
  * a group of table cards whose values add up to the played card's value.
If a single card of the same value is on the table, it has priority: you may not
take a combination instead.
"""
from __future__ import annotations

from itertools import combinations
from typing import Iterable, List, Tuple

from .cards import Card


def capture_options(card: Card, table: Iterable[Card]) -> List[Tuple[Card, ...]]:
    table = sorted(table)
    singles = [(t,) for t in table if t.value == card.value]
    if singles:
        return singles
    options = []
    for n in range(2, len(table) + 1):
        for combo in combinations(table, n):
            if sum(c.value for c in combo) == card.value:
                options.append(combo)
    return options


def check_capture(card: Card, table: Iterable[Card], taken: Iterable[Card]) -> Tuple[bool, str]:
    """Return (legal, reason). `taken` excludes the played card itself."""
    table = set(table)
    taken = set(taken)
    if not taken:
        return True, ""
    missing = taken - table
    if missing:
        return False, f"took cards that were not on the table: {missing}"
    total = sum(c.value for c in taken)
    if len(taken) == 1:
        if total != card.value:
            return False, f"{card} cannot take {next(iter(taken))}"
        return True, ""
    if any(t.value == card.value for t in table):
        return False, f"a single {card.rank} was on the table, it had priority"
    if total != card.value:
        return False, f"cards add up to {total}, not {card.value}"
    return True, ""


def best_capture(card: Card, table: Iterable[Card]) -> Tuple[Card, ...]:
    """Pick the juiciest legal capture (used by bots and for 'missed it!' taunts)."""
    table = list(table)
    options = capture_options(card, table)
    if not options:
        return ()

    def score(opt):
        clears = len(opt) == len(table)
        return (clears, any(c.is_7aya for c in opt), sum(c.is_dinari for c in opt),
                sum(c.rank == "7" for c in opt), len(opt))
    return max(options, key=score)
