"""Turns a noisy stream of 'cards I can see on the table' into game moves.

Pipeline:  detections per frame --> TableTracker (stable snapshots) --> Referee (moves) --> Game

House rule for the camera (same as a strict uncle): put your card down on the
table before you sweep. Then the referee knows exactly which card captured.
If a player sweeps without showing the card, the referee still infers the
card's *value* from what was taken and records it with an unknown suit.
"""
from __future__ import annotations

from collections import deque
from typing import Deque, FrozenSet, Iterable, List, Optional

from .cards import Card, cards_str
from .game import Event, Game


class TableTracker:
    """Majority vote over a sliding window, then require the result to hold.

    A card counts as 'on the table' if it was detected in at least `min_ratio`
    of the last `window` frames. A new table state is only emitted once that
    voted set stays unchanged for `hold` consecutive frames (so a hand moving
    over the table doesn't create fake moves).
    """

    def __init__(self, window: int = 15, min_ratio: float = 0.4, hold: int = 8):
        self.window = window
        self.min_ratio = min_ratio
        self.hold = hold
        self.frames: Deque[FrozenSet[Card]] = deque(maxlen=window)
        self.stable: Optional[FrozenSet[Card]] = None
        self._candidate: Optional[FrozenSet[Card]] = None
        self._count = 0

    def voted(self) -> FrozenSet[Card]:
        if not self.frames:
            return frozenset()
        counts = {}
        for f in self.frames:
            for c in f:
                counts[c] = counts.get(c, 0) + 1
        need = self.min_ratio * len(self.frames)
        return frozenset(c for c, n in counts.items() if n >= need)

    def update(self, cards: Iterable[Card]) -> Optional[FrozenSet[Card]]:
        self.frames.append(frozenset(cards))
        if len(self.frames) < self.window:
            return None
        v = self.voted()
        if v == self._candidate:
            self._count += 1
        else:
            self._candidate, self._count = v, 1
        if self._count >= self.hold and v != self.stable:
            self.stable = v
            return v
        return None

    def reset(self):
        self.frames.clear()
        self.stable = self._candidate = None
        self._count = 0


class Referee:
    def __init__(self, game: Game, initial_table_size: int = 4):
        self.game = game
        self.initial_table_size = initial_table_size
        self.view: FrozenSet[Card] = frozenset()   # last table state we accepted
        self.pending: Optional[Card] = None          # card put down, not yet resolved
        self.pending_player: Optional[int] = None

    # A card just dropped stays 'pending' until we know whether it captures.
    def _commit_pending_as_drop(self) -> List[Event]:
        if self.pending is None:
            return []
        card, player = self.pending, self.pending_player
        self.pending = self.pending_player = None
        return self.game.play(card, (), player)

    def on_table_state(self, state: FrozenSet[Card]) -> List[Event]:
        g = self.game
        events: List[Event] = []
        added, removed = state - self.view, self.view - state

        if not g.round_active:
            if not g.over and len(state) == self.initial_table_size:
                events += g.start_round(state)
                self.view = state
            return events

        # 1) cards disappeared -> somebody captured
        if removed:
            if self.pending is not None and self.pending in removed:
                taken = tuple(removed - {self.pending})
                card, player = self.pending, self.pending_player
                self.pending = self.pending_player = None
                if taken:
                    events += g.play(card, taken, player)
                elif len(added) == 1:  # same moment, another card: the first read was wrong
                    self.pending, self.pending_player = next(iter(added)), player
                    self.view = state
                    return events
                else:  # picked their card back up... take-backs are not allowed, ya m3allem
                    events.append(Event("foul", player, card, detail="took the card back!"))
            else:
                events += self._commit_pending_as_drop()
                events += self._capture_by_unseen_card(tuple(removed))

        # 2) a new card appeared -> previous pending was a plain drop; this one is pending
        for card in sorted(added):
            events += self._commit_pending_as_drop()
            self.pending, self.pending_player = card, g.current_player

        self.view = state
        return events

    def _capture_by_unseen_card(self, taken) -> List[Event]:
        total = sum(c.value for c in taken)
        if len(taken) == 1:
            total = taken[0].value
        if total > 10:
            return [Event("foul", self.game.current_player, taken=taken,
                          detail=f"cards vanished worth {total} — nobody can take that! (hand over the table?)")]
        card = Card.from_value(total)
        ev = self.game.play(card, taken)
        ev.insert(0, Event("info", detail=f"capturing card not shown, guessed a {card.rank} (suit unknown)"))
        return ev

    def end_round(self, latest: Optional[FrozenSet[Card]] = None) -> List[Event]:
        """`latest`: what the camera sees right now (tracker.voted()). Lets the
        referee catch a final card that was put down just before 'end round'."""
        events: List[Event] = []
        if latest is not None and latest and latest != self.view:
            events += self.on_table_state(frozenset(latest))
        events += self._commit_pending_as_drop()
        events += self.game.end_round()
        self.view = frozenset()
        return events

    def status(self) -> str:
        p = f" | pending: {self.pending}" if self.pending else ""
        return f"table: {cards_str(self.view)}{p}"
