import random

from chkobba.cards import Card
from chkobba.game import Game
from chkobba.referee import Referee, TableTracker
from chkobba.sim import simulate

C = Card.parse


def S(*labels):
    return frozenset(C(l) for l in labels)


def test_tracker_ignores_flicker():
    tr = TableTracker(window=6, min_ratio=0.5, hold=3)
    out = [tr.update(S("2C", "3S")) for _ in range(10)]
    assert out.count(S("2C", "3S")) == 1
    # one-frame dropout of a card must not create a new state
    assert tr.update(S("2C")) is None
    assert all(tr.update(S("2C", "3S")) is None for _ in range(10))


def test_referee_place_then_capture():
    g = Game()
    r = Referee(g)
    r.on_table_state(S("2C", "3S", "QD", "AH"))
    assert g.round_active
    r.on_table_state(S("2C", "3S", "QD", "AH", "5H"))     # P1 puts 5H down
    assert r.pending == C("5H")
    ev = r.on_table_state(S("QD", "AH"))                   # ...and takes 2C+3S
    assert ev[-1].kind == "capture" and set(ev[-1].taken) == {C("2C"), C("3S")}
    assert g.current_player == 1


def test_referee_drop_then_next_player():
    g = Game()
    r = Referee(g)
    r.on_table_state(S("2C", "3S", "QD", "AH"))
    r.on_table_state(S("2C", "3S", "QD", "AH", "KH"))     # P1 drops K (nothing to take)
    ev = r.on_table_state(S("2C", "3S", "QD", "AH", "KH", "4C"))  # P2 plays
    assert ev[0].kind == "drop" and ev[0].card == C("KH") and ev[0].player == 0
    assert r.pending == C("4C") and r.pending_player == 1


def test_referee_infers_hidden_card():
    g = Game()
    r = Referee(g)
    r.on_table_state(S("2C", "3S", "QD", "AH"))
    ev = r.on_table_state(S("QD", "AH"))                   # swept without showing
    cap = [e for e in ev if e.kind == "capture"][0]
    assert cap.card.rank == "5" and cap.card.suit == "?"


def _frames_for(action_states, rng, n=30, noise=0.1):
    for state in action_states:
        for _ in range(n):
            yield frozenset(c for c in sorted(state) if rng.random() > noise)


def test_full_game_through_noisy_vision_matches_ground_truth():
    """Simulated games -> noisy per-frame detections -> tracker -> referee.
    The referee's final score must equal the engine fed with perfect moves."""
    for seed in range(10):
        truth = Game()
        g = Game()
        ref = Referee(g)
        tr = TableTracker()
        rng = random.Random(seed)
        table = set()
        for action in simulate(seed=seed):
            states = []
            if action[0] == "start":
                truth.start_round(action[1])
                table = set(action[1])
                states = [frozenset(table)]
            elif action[0] == "move":
                _, p, card, taken = action
                truth.play(card, taken, p)
                table.add(card)
                states.append(frozenset(table))
                if taken:
                    table -= {card, *taken}
                    states.append(frozenset(table))
            else:
                truth.end_round()
                ref.end_round(tr.voted())
                tr.reset()
                table = set()
                continue
            for f in _frames_for(states, rng):
                st = tr.update(f)
                if st is not None:
                    ref.on_table_state(st)
        assert g.scores == truth.scores, f"seed {seed}"
        assert g.over
