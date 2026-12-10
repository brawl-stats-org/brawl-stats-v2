"""Price cells of the dump. The price artifacts themselves are checked by test_golden.py."""

import pytest

from reference.derive.prices import parse_price


@pytest.mark.parametrize(
    ("raw", "parsed"),
    [
        ("GEMS#30", {"gems": 30}),
        ("POWER_POINTS#2000", {"powerPoints": 2000}),
        ("CLUB_COIN_BUNDLE#5", {"clubCoinBundle": 5}),
    ],
)
def test_parse_price_camel_cases_the_currency(raw, parsed):
    assert parse_price(raw) == parsed


def test_parse_price_refuses_an_unknown_format():
    with pytest.raises(ValueError, match="unknown price format"):
        parse_price("30 gems")
