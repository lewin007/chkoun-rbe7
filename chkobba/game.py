"""Game engine: keeps the table, the piles, the chkobbas and the score."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .cards import Card, cards_str
from .rules import best_capture, check_capture
from .scoring import score_round


@dataclass
class Event:
    kind: str            # drop | capture | chkobba | 7aya | foul | missed | round_start | round_end | game_end | info
    player: Optional[int] = None
    card: Optional[Card] = None
    taken: Tuple[Card, ...] = ()
    detail: str = ""
    data: dict = field(default_factory=dict)

    def __str__(self) -> str:
        who = f"P{self.player + 1} " if self.player is not None else ""
        bits = [f"[{self.kind}]", who]
        if self.card:
            bits.append(str(self.card))
        if self.taken:
            bits.append(f"takes {cards_str(self.taken)}")
        if self.detail:
            bits.append(f"— {self.detail}")
        return " ".join(b for b in bits if b)


class Game:
    def __init__(self, n_players: int = 2, target: int = 11, strict_capture: bool = False,
                 last_card_chkobba_counts: bool = False, names: Optional[List[str]] = None):
        if n_players not in (2, 4):
            raise ValueError("Chkobba is played with 2 players or 2 teams of 2")
        self.n_players = n_players
        self.target = target
        self.strict_capture = strict_capture
        self.last_card_chkobba_counts = last_card_chkobba_counts
        self.names = names or [f"Player {i + 1}" for i in range(n_players)]
        self.scores: Dict[int, int] = {0: 0, 1: 0}
        self.round_no = 0
        self.first_player = 0
        self.over = False
        self._history: List[dict] = []
        self._reset_round()
        self.round_active = False

    # ---------------------------------------------------------------- helpers
    def team_of(self, player: int) -> int:
        return player % 2

    def team_name(self, team: int) -> str:
        if self.n_players == 2:
            return self.names[team]
        return f"{self.names[team]} & {self.names[team + 2]}"

    def _reset_round(self):
        self.table: set = set()
        self.piles: Dict[int, List[Card]] = {0: [], 1: []}
        self.chkobbas: Dict[int, int] = {0: 0, 1: 0}
        self.last_capturer: Optional[int] = None
        self.current_player = self.first_player
        self.last_event: Optional[Event] = None
        self.round_active = True

    def _snapshot(self):
        state = {k: copy.deepcopy(v) for k, v in self.__dict__.items() if k != "_history"}
        self._history.append(state)
        del self._history[:-50]

    def undo(self) -> bool:
        if not self._history:
            return False
        self.__dict__.update(self._history.pop())
        return True

    # ------------------------------------------------------------------ flow
    def start_round(self, table_cards: Iterable[Card]) -> List[Event]:
        self._snapshot()
        self._reset_round()
        self.round_no += 1
        self.table = set(table_cards)
        return [Event("round_start", detail=f"round {self.round_no}: table {cards_str(self.table)}")]

    def play(self, card: Card, taken: Iterable[Card] = (), player: Optional[int] = None) -> List[Event]:
        """Record a play exactly as it happened on the table and referee it."""
        if not self.round_active:
            return [Event("info", detail="no round in progress")]
        self._snapshot()
        player = self.current_player if player is None else player
        team = self.team_of(player)
        taken = tuple(sorted(taken))
        events: List[Event] = []
        table_before = set(self.table)

        if taken:
            legal, reason = check_capture(card, table_before, taken)
            if not legal:
                events.append(Event("foul", player, card, taken, reason))
            self.table -= set(taken)
            self.piles[team] += [card, *taken]
            self.last_capturer = team
            ev = Event("capture", player, card, taken)
            if not self.table:
                self.chkobbas[team] += 1
                ev = Event("chkobba", player, card, taken, data={"team": team})
            events.append(ev)
            if any(c.is_7aya for c in (card, *taken)):
                events.append(Event("7aya", player, card, taken))
        else:
            possible = best_capture(card, table_before)
            self.table.add(card)
            events.append(Event("drop", player, card))
            if possible:
                kind = "foul" if self.strict_capture else "missed"
                clears = len(possible) == len(table_before)
                events.append(Event(kind, player, card, possible,
                                    "could have made a CHKOBBA" if clears else
                                    f"could have taken {cards_str(possible)}",
                                    data={"chkobba": clears}))

        self.current_player = (player + 1) % self.n_players
        self.last_event = events[-1]
        return events

    def end_round(self) -> List[Event]:
        if not self.round_active:
            return []
        self._snapshot()
        events: List[Event] = []
        # A chkobba made with the very last card of the round doesn't count.
        le = self.last_event
        if (le and le.kind == "chkobba" and not self.last_card_chkobba_counts):
            self.chkobbas[le.data["team"]] -= 1
            events.append(Event("info", le.player, detail="last-card chkobba doesn't count"))
        if self.table and self.last_capturer is not None:
            self.piles[self.last_capturer] += list(self.table)
            events.append(Event("info", detail=f"{self.team_name(self.last_capturer)} sweeps the "
                                               f"leftovers {cards_str(self.table)}"))
            self.table = set()
        breakdown = score_round(self.piles, self.chkobbas)
        for t in (0, 1):
            self.scores[t] += breakdown[t]["total"]
        self.round_active = False
        self.first_player = (self.first_player + 1) % self.n_players
        events.append(Event("round_end", detail=self.score_line(), data={"breakdown": breakdown}))

        a, b = self.scores[0], self.scores[1]
        if max(a, b) >= self.target and a != b:
            self.over = True
            winner = 0 if a > b else 1
            events.append(Event("game_end", detail=f"{self.team_name(winner)} wins {max(a, b)}-{min(a, b)}",
                                data={"winner": winner, "loser": 1 - winner}))
        return events

    def score_line(self) -> str:
        return f"{self.team_name(0)} {self.scores[0]} – {self.scores[1]} {self.team_name(1)}"
