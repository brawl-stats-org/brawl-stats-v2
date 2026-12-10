"""Combinators with a missing operand: None, never a crash (the token stays unresolved)."""

import pytest

from reference.tokens.combinators import Delta, Div, Loss, Percent, Ratio, Share, value_of
from reference.tokens.walker import Walker


class FakeWalker(Walker):
    def __init__(self):
        super().__init__({})

    def resolve(self, path, roots):
        return {"ten": 10, "zero": 0}.get(path)


@pytest.mark.parametrize("combinator", [Percent, Share, Ratio, Loss, Div, Delta])
@pytest.mark.parametrize(("left", "right"), [("missing", "ten"), ("ten", "missing")])
def test_a_missing_operand_gives_none(combinator, left, right):
    assert value_of(combinator(left, right), {}, FakeWalker()) is None


@pytest.mark.parametrize("combinator", [Share, Ratio, Loss, Div])
def test_dividing_by_zero_gives_none(combinator):
    assert value_of(combinator("ten", "zero"), {}, FakeWalker()) is None
