"""Small helpers the token engine leans on everywhere."""

from reference.tokens.primitives import as_number
from reference.tokens.virtual_reads import tick_count


def test_booleans_and_text_are_not_numbers():
    assert [as_number(value) for value in (True, False, "40", None, 40, 0.5)] == [
        None,
        None,
        None,
        None,
        40,
        0.5,
    ]


def test_tick_count_adds_the_first_tick_only_when_it_triggers():
    row = {"TriggerRate": 20, "DurationTicks": 100}
    assert tick_count(row) == 5
    assert tick_count({**row, "TriggerOnFirstTick": True}) == 6
    assert tick_count({"DurationTicks": 100}) == 1
