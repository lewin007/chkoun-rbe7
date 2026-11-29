"""Bots playing Chkobba against each other — no camera needed.

    python -m chkobba.sim --seed 7
"""
from __future__ import annotations

import argparse
import random
from typing import Iterator, List, Tuple

from .cards import FULL_DECK, Card
from .commentator import Commentator
from .game import Game
from .rules import best_capture


def bot_move(hand: List[Card], table: List[Card], rng: random.Random, sloppiness: float = 0.1):
    """Greedy cousin who sometimes forgets to look at the table."""
    options = []
    for c in hand:
        cap = best_capture(c, table)
        if cap:
            clears = len(cap) == len(table)
            val = 10 * clears + 4 * any(x.is_7aya for x in (c, *cap)) + \
                sum(x.is_dinari for x in cap) + sum(x.rank == "7" for x in cap) + 0.3 * len(cap)
            options.append((val, c, cap))
    if options and rng.random() > sloppiness:
        _, c, cap = max(options, key=lambda o: o[0])
        return c, cap
    # throw away the least valuable card
    c = min(hand, key=lambda x: (x.is_7aya, x.rank == "7", x.is_dinari, x.value))
    return c, ()


Action = Tuple  # ("start", table) | ("move", player, card, taken) | ("end",)


def simulate(n_players: int = 2, target: int = 11, seed: int = 0, sloppiness: float = 0.1,
             max_rounds: int = 30) -> Iterator[Action]:
    """Yield physical table actions for a whole game. Uses its own Game to know when to stop."""
    rng = random.Random(seed)
    game = Game(n_players, target)
    dealer = 0
    while not game.over and game.round_no < max_rounds:
        deck = FULL_DECK[:]
        rng.shuffle(deck)
        table, deck = deck[:4], deck[4:]
        yield ("start", tuple(table))
        game.start_round(table)
        game.current_player = game.first_player
        while deck:
            hands = [deck[i * 3:(i + 1) * 3] for i in range(n_players)]
            deck = deck[3 * n_players:]
            for _ in range(3):
                for _ in range(n_players):
                    p = game.current_player
                    card, taken = bot_move(hands[p], sorted(game.table), rng, sloppiness)
                    hands[p].remove(card)
                    yield ("move", p, card, tuple(taken))
                    game.play(card, taken, p)
        yield ("end",)
        game.end_round()
        dealer += 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Watch two bots play Chkobba with live commentary")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--players", type=int, default=2, choices=(2, 4))
    ap.add_argument("--target", type=int, default=11)
    ap.add_argument("--quiet", action="store_true", help="only show commentary and scores")
    args = ap.parse_args(argv)

    names = ["Am Salah", "Khalti Fatma", "Sami", "Rim"][: args.players]
    game = Game(args.players, args.target, names=names)
    mc = Commentator(game, seed=args.seed)
    for action in simulate(args.players, args.target, args.seed):
        if action[0] == "start":
            events = game.start_round(action[1])
        elif action[0] == "move":
            _, p, card, taken = action
            events = game.play(card, taken, p)
        else:
            events = game.end_round()
        for e in events:
            if not args.quiet or e.kind in ("round_start", "round_end", "game_end", "chkobba"):
                print(" ", e)
            if e.kind == "round_end":
                for t, b in e.data["breakdown"].items():
                    print(f"     {game.team_name(t):<24} {b}")
        line = mc.react_many(events)
        if line and any(e.kind in ("chkobba", "7aya", "missed", "game_end", "foul") for e in events):
            print(f"  🎙  {line}")
    print("\nFinal:", game.score_line())


if __name__ == "__main__":
    main()
