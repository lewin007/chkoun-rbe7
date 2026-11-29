"""End-of-round scoring (Tunisian rules).

  karta    : most cards (more than 20)                 -> 1 point
  dinari   : most diamonds (more than 5)               -> 1 point
  7aya     : the seven of diamonds                      -> 1 point
  bermila  : most sevens; if tied, most sixes            -> 1 point
  chkobba  : every chkobba made during the round        -> 1 point each
Ties give the point to nobody.
"""
from __future__ import annotations

from typing import Dict, List

from .cards import Card


def _winner(counts: Dict[int, int]):
    best = max(counts.values())
    leaders = [t for t, c in counts.items() if c == best]
    return leaders[0] if len(leaders) == 1 else None


def score_round(piles: Dict[int, List[Card]], chkobbas: Dict[int, int]) -> Dict[int, Dict[str, int]]:
    teams = sorted(piles)
    out = {t: {"karta": 0, "dinari": 0, "7aya": 0, "bermila": 0,
               "chkobba": chkobbas.get(t, 0)} for t in teams}

    w = _winner({t: len(piles[t]) for t in teams})
    if w is not None:
        out[w]["karta"] = 1

    w = _winner({t: sum(c.is_dinari for c in piles[t]) for t in teams})
    if w is not None:
        out[w]["dinari"] = 1

    for t in teams:
        if any(c.is_7aya for c in piles[t]):
            out[t]["7aya"] = 1

    w = _winner({t: sum(c.rank == "7" for c in piles[t]) for t in teams})
    if w is None:
        w = _winner({t: sum(c.rank == "6" for c in piles[t]) for t in teams})
    if w is not None:
        out[w]["bermila"] = 1

    for t in teams:
        out[t]["total"] = sum(out[t].values())
    return out
