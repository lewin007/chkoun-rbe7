from chkobba.cards import Card, FULL_DECK
from chkobba.rules import capture_options, check_capture
from chkobba.scoring import score_round
from chkobba.game import Game

C = Card.parse


def T(*labels):
    return [C(l) for l in labels]


def test_deck_is_40_cards_without_8_9_10():
    assert len(FULL_DECK) == 40
    assert C("8H") is None and C("9S") is None and C("10C") is None


def test_parse_aliases():
    assert C("7d") == Card("7", "D")
    assert C("q-diamonds") == Card("Q", "D")
    assert C("Kh").value == 10 and C("JS").value == 8


def test_single_card_has_priority():
    opts = capture_options(C("5H"), T("5D", "2C", "3S"))
    assert opts == [(C("5D"),)]
    ok, why = check_capture(C("5H"), T("5D", "2C", "3S"), T("2C", "3S"))
    assert not ok and "priority" in why


def test_combination_capture():
    opts = capture_options(C("KH"), T("3C", "7S", "4D", "6H"))
    assert {frozenset(o) for o in opts} == {frozenset(T("3C", "7S")), frozenset(T("4D", "6H"))}
    assert check_capture(C("KH"), T("3C", "7S", "4D"), T("3C", "7S"))[0]


def test_chkobba_and_leftovers():
    g = Game()
    g.start_round(T("2C", "3S", "QD", "AH"))
    ev = g.play(C("QH"), T("QD"))              # P1 takes Q
    assert ev[0].kind == "capture"
    g.play(C("6S"), T("2C", "3S", "AH"))       # P2 clears table
    assert g.chkobbas[1] == 1
    g.play(C("4D"))                            # P1 drops
    g.play(C("5C"))                            # P2 drops
    out = g.end_round()
    assert any(e.kind == "round_end" for e in out)
    assert C("4D") in g.piles[1]               # last capturer sweeps leftovers


def test_last_card_chkobba_does_not_count():
    g = Game()
    g.start_round(T("2C", "3S", "QD", "AH"))
    g.play(C("6S"), T("2C", "3S", "AH"))
    g.play(C("QH"), T("QD"))                   # chkobba with the last card
    assert g.chkobbas[1] == 1
    g.end_round()
    assert g.chkobbas[1] == 0


def test_scoring():
    piles = {0: T("7D", "7H", "7S", "AD", "2D", "3D", "4D", "5D", "6D") + T("AC") * 13,
             1: T("7C", "6H", "6S", "QD")}
    s = score_round(piles, {0: 0, 1: 2})
    assert s[0] == {"karta": 1, "dinari": 1, "7aya": 1, "bermila": 1, "chkobba": 0, "total": 4}
    assert s[1]["total"] == 2


def test_bermila_falls_back_to_sixes():
    piles = {0: T("7D", "7H", "6S"), 1: T("7C", "7S", "6H", "6D")}
    s = score_round(piles, {})
    assert s[1]["bermila"] == 1 and s[0]["bermila"] == 0


def test_missed_capture_is_taunted_not_punished():
    g = Game()
    g.start_round(T("2C", "3S", "QD", "AH"))
    ev = g.play(C("5H"))
    assert [e.kind for e in ev] == ["drop", "missed"]
    g2 = Game(strict_capture=True)
    g2.start_round(T("2C", "3S", "QD", "AH"))
    assert g2.play(C("5H"))[-1].kind == "foul"
