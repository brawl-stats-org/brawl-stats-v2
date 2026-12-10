"""Token substitution in served texts. The texts themselves are checked by test_golden.py."""

from reference.derive.texts import substitute


def test_resolved_tokens_become_numbers_unresolved_ones_stay_as_written():
    text = "Deals <!card.damage> damage for <VALUE1> seconds, <!card.unknown> times"
    assert substitute(text, {"card.damage": 1200.0, "VALUE1": 2.5}) == (
        "Deals 1200 damage for 2.5 seconds, <!card.unknown> times"
    )
