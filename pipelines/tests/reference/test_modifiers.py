"""Modifiers one by one, on a walker that answers from a dict (docs/reference/tokens/modifiers.md).
The golden tests cover them on the real dump; these pin the edges the dump does not reach."""

import pytest

from reference.tokens import modifiers
from reference.tokens.primitives import Unresolved
from reference.tokens.walker import Context


class FakeWalker:
    def __init__(self, values: dict[str, float]):
        self.values = values

    def resolve(self, path, roots):
        return self.values.get(path)


def ctx(values: dict[str, float] | None = None, row=None, card=None) -> Context:
    roots = {} if card is None else {"card": card}
    return Context(roots=roots, walker=FakeWalker(values or {}), row=row)


def test_percent_of_reads_the_first_non_zero_base():
    percent = modifiers.percent_of("a", "b")
    assert percent(50, ctx({"a": 0, "b": 30})) == 15
    assert percent(-50, ctx({"a": 30})) == -15


def test_percent_of_without_a_base_is_unresolved():
    with pytest.raises(Unresolved):
        modifiers.percent_of("a")(50, ctx())


def test_percent_of_truncates_and_takes_the_magnitude_only_when_asked():
    assert modifiers.percent_of("a")(33, ctx({"a": 10})) == 3.3
    assert modifiers.percent_of("a", truncated=True)(33, ctx({"a": 10})) == 3
    assert modifiers.percent_of("a", magnitude=True)(-33, ctx({"a": 10})) == 3.3
